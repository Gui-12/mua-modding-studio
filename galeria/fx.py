"""Simulação aproximada dos efeitos (effects/*.xmlb) para o ambiente de teste de golpes.

Cada efeito tem primitivas (Sprite, OrientedSprite, quad, Spark, ParticleCloud, Cylinder, Line, Lightning, Trail,
BezierCurve, Light, CameraShake, ScreenFlash, Model...). Para cada uma:
  count/delay/interval/life (mín máx)   quantas partículas, quando nascem e quanto duram
  origin/velocity/acceleration (6 nº)    caixa mín..máx no espaço do osso
  size/alpha (6 nº)                      curva a·u² + b·u + c ao longo da vida (u = 0..1), mín e máx
  start/mid/endcolor (int 0xAABBGGRR)    cor no começo, meio e fim
  texture, blend (additive, alphaadditive, alpha, source, subtractive)
Não é o motor do jogo: forma, tempo e cor batem; detalhes de shader, flags e física não.
"""
from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image

from . import igb


def _floats(v) -> list[float]:
    out = []
    for x in str(v).replace(",", " ").split():
        try:
            out.append(float(x))
        except ValueError:
            pass
    return out


def _color(v) -> np.ndarray:
    try:
        c = int(float(v)) & 0xFFFFFFFF
    except (TypeError, ValueError):
        c = 0xFFFFFF
    return np.array([c & 255, (c >> 8) & 255, (c >> 16) & 255], np.float64) / 255.0


class Prim:
    def __init__(self, node):
        self.type = node.name.lower()
        self.p = {k.lower(): v for k, v in node.attrs}
        self.name = self.p.get("name", self.type)
        self.blend = self.p.get("blend", "additive").lower()
        self.texture = self.p.get("texture", "") or self.p.get("shadertexture0", "")

    def pair(self, k, default=(0.0, 0.0)):
        f = _floats(self.p.get(k, ""))
        if not f:
            return default
        return (f[0], f[1] if len(f) > 1 else f[0])

    def box(self, k):
        f = _floats(self.p.get(k, ""))
        if len(f) >= 6:
            return np.array(f[:3]), np.array(f[3:6])
        if len(f) >= 3:
            return np.array(f[:3]), np.array(f[:3])
        return np.zeros(3), np.zeros(3)

    def curve(self, k, default):
        f = _floats(self.p.get(k, ""))
        if len(f) >= 6:
            return np.array(f[:3]), np.array(f[3:6])
        if len(f) >= 3:
            return np.array(f[:3]), np.array(f[:3])
        if len(f) == 2:
            return np.array([0, 0, f[0]]), np.array([0, 0, f[1]])
        if len(f) == 1:
            return np.array([0, 0, f[0]]), np.array([0, 0, f[0]])
        return np.array([0, 0, default]), np.array([0, 0, default])


class EffectDef:
    def __init__(self, name, node):
        self.name = name
        p = {k.lower(): v for k, v in node.attrs}
        self.looptime = _floats(p.get("looptime", "0"))[:1] or [0.0]
        self.looptime = self.looptime[0]
        self.prims = [Prim(c) for c in node.children]


_DEFS: dict = {}
_TEX: dict = {}


def load_effect(proj, name: str) -> EffectDef | None:
    key = (proj.root, (name or "").lower())
    if key in _DEFS:
        return _DEFS[key]
    d = None
    path = proj.resolve("effects/" + (name or "").strip().replace("\\", "/"), (".xmlb", ".engb", ".XMLB"))
    if path:
        try:
            d = EffectDef(name, proj.load(path))
        except Exception:
            d = None
    _DEFS[key] = d
    return d


def texture(proj, name: str) -> np.ndarray:
    """Textura do efeito como float RGBA 0..1 (o .png do efeito é o .igb no jogo). Sem textura: brilho redondo."""
    key = (proj.root, (name or "").lower())
    if key in _TEX:
        return _TEX[key]
    arr = None
    if name:
        base = os.path.splitext(name.strip().replace("\\", "/"))[0]
        for ext in (".igb", ".png", ".tga", ".dds"):
            p = os.path.join(proj.root, *(base + ext).split("/"))
            if os.path.isfile(p):
                try:
                    if ext == ".igb":
                        with open(p, "rb") as f:
                            arr = igb.texture_rgba(f.read()).astype(np.float64) / 255.0
                    else:
                        arr = np.asarray(Image.open(p).convert("RGBA"), np.float64) / 255.0
                    break
                except Exception:
                    arr = None
    if arr is None:
        y, x = np.mgrid[-1:1:32j, -1:1:32j]
        g = np.clip(1 - np.sqrt(x * x + y * y), 0, 1) ** 1.6
        arr = np.dstack([np.ones_like(g), np.ones_like(g), np.ones_like(g), g])
    if max(arr.shape[:2]) > 128:  # só precisamos de algo pequeno para os sprites
        im = Image.fromarray((arr * 255).astype(np.uint8), "RGBA").resize((128, 128), Image.BILINEAR)
        arr = np.asarray(im, np.float64) / 255.0
    _TEX[key] = arr
    return arr


# ------------------------------------------------------------------ instâncias
class Instance:
    """Um efeito tocando: preso a um osso (ou a um ponto), do tempo t0 até t_end (repete se tiver looptime)."""

    def __init__(self, defn: EffectDef, t0: float, t_end: float, bone: str = "", seed: int = 0, offset=(0, 0, 0),
                 path=None, label=""):
        self.defn, self.t0, self.t_end, self.bone, self.seed = defn, t0, t_end, bone, seed
        self.offset = np.asarray(offset, np.float64)
        self.path = path   # (início, fim) no mundo para raios: as linhas viram o raio inteiro
        self.label = label


class Particle:
    __slots__ = ("pos", "size", "rgb", "a", "tex", "blend")

    def __init__(self, pos, size, rgb, a, tex, blend):
        self.pos, self.size, self.rgb, self.a, self.tex, self.blend = pos, size, rgb, a, tex, blend


def _curve_at(c, u):
    return c[0] * u * u + c[1] * u + c[2]


def _lerp(a, b, f):
    return a + (b - a) * f


def particles(proj, inst: Instance, t: float, frame_of) -> tuple[list[Particle], float, np.ndarray | None]:
    """Partículas vivas no tempo t. frame_of(bone) -> matriz 4x4 de mundo (v' = v @ M).
    Devolve (partículas, tremor de câmera, cor de flash ou None)."""
    out: list[Particle] = []
    shake = 0.0
    flash = None
    d = inst.defn
    if d is None or t < inst.t0:
        return out, shake, flash
    W = frame_of(inst.bone) if inst.bone else None
    if W is None:
        W = np.eye(4)
    W = W.copy()
    W[3, :3] = W[3, :3] + inst.offset
    loop = d.looptime if d.looptime > 0.01 else 0.0
    end = inst.t_end if loop else inst.t0 + 0.001
    cycles = []
    c = inst.t0
    while c <= max(end, inst.t0) and len(cycles) < 60:
        cycles.append(c)
        if not loop:
            break
        c += loop
    for pi, pr in enumerate(d.prims):
        ty = pr.type
        if ty in ("model", "empty", "vector") or pr.blend == "source" or "distort" in pr.texture.lower():
            continue  # modelos, vazios e distorção de calor (shader, sem cor própria)
        n0, n1 = pr.pair("count", (1, 1))
        dl0, dl1 = pr.pair("delay", (0, 0))
        lf0, lf1 = pr.pair("life", (1, 1))
        interval = pr.pair("interval", (0, 0))[0]
        o0, o1 = pr.box("origin")
        v0, v1 = pr.box("velocity")
        a0, a1 = pr.box("acceleration")
        g0, g1 = pr.pair("gravity", (0, 0))
        s0, s1 = pr.curve("size", 10.0)
        al0, al1 = pr.curve("alpha", 1.0)
        sc = [_color(pr.p.get("startcolor1", 0)), _color(pr.p.get("startcolor2", pr.p.get("startcolor1", 0)))]
        mc = [_color(pr.p.get("midcolor1", 0xFFFFFF)), _color(pr.p.get("midcolor2", pr.p.get("midcolor1", 0xFFFFFF)))]
        ec = [_color(pr.p.get("endcolor1", 0)), _color(pr.p.get("endcolor2", pr.p.get("endcolor1", 0)))]
        sprite_like = ty in ("sprite", "orientedsprite", "quad", "spark", "particlecloud", "floorcrack")
        tex = texture(proj, pr.texture if sprite_like else "") if ty not in ("camerashake", "screenflash") else None
        for ci, cyc in enumerate(cycles):
            rng = np.random.default_rng((inst.seed * 7919 + pi * 104729 + ci * 15485863) & 0xFFFFFFFF)
            n = int(round(rng.uniform(min(n0, n1), max(n0, n1))))
            n = max(0, min(n, 64))
            for k in range(n):
                birth = cyc + rng.uniform(min(dl0, dl1), max(dl0, dl1)) + k * interval
                life = max(rng.uniform(min(lf0, lf1), max(lf0, lf1)), 0.02)
                tau = t - birth
                if tau < 0 or tau > life:
                    continue
                u = tau / life
                f = rng.random(8)
                if ty == "camerashake":
                    shake = max(shake, float(_floats(pr.p.get("shakescale", "1"))[0] if pr.p.get("shakescale") else 1.0) * (1 - u))
                    continue
                cs, cm, ce = _lerp(sc[0], sc[1], f[0]), _lerp(mc[0], mc[1], f[0]), _lerp(ec[0], ec[1], f[0])
                col = _lerp(cs, cm, u * 2) if u < 0.5 else _lerp(cm, ce, (u - 0.5) * 2)
                alpha = float(np.clip(_curve_at(_lerp(al0, al1, f[1]), u), 0, 1))
                size = float(max(_curve_at(_lerp(s0, s1, f[2]), u), 0.0))
                if ty == "screenflash":
                    flash = np.append(col, alpha)
                    continue
                if alpha <= 0.003 or size <= 0.01:
                    continue
                org = o0 + (o1 - o0) * rng.random(3)
                vel = v0 + (v1 - v0) * rng.random(3)
                acc = a0 + (a1 - a0) * rng.random(3)
                grav = rng.uniform(min(g0, g1), max(g0, g1))
                def at(tt):
                    return org + vel * tt + 0.5 * (acc + np.array([0, 0, -grav])) * tt * tt
                local = at(tau)
                pts = []
                if ty == "trail":  # rastro do movimento: alguns pontos do caminho recente
                    for j in range(6):
                        pts.append(_xf(at(max(tau - j * 0.025, 0.0)), W))
                    size = max(size * 0.35, 1.5)
                elif ty in ("line", "lightning", "beziercurve") or (inst.path is not None and ty in ("cylinder",)):
                    p2a, p2b = pr.box("origin2")
                    v2a, v2b = pr.box("velocity2")
                    end_local = p2a + (p2b - p2a) * rng.random(3) + (v2a + (v2b - v2a) * rng.random(3)) * tau
                    if inst.path is not None:  # raio: a linha vai do osso até o fim do raio
                        A, B = inst.path
                        seg = 18
                        chaos = (_floats(pr.p.get("chaos", "0")) or [0])[0]
                        for j in range(seg + 1):
                            q = A + (B - A) * (j / seg)
                            if chaos and 0 < j < seg:
                                q = q + (rng.random(3) - 0.5) * chaos * 2
                            pts.append(q)
                    else:
                        seg = 10
                        chaos = (_floats(pr.p.get("chaos", "0")) or [0])[0]
                        for j in range(seg + 1):
                            q = local + (end_local - local) * (j / seg)
                            if chaos and 0 < j < seg:
                                q = q + (rng.random(3) - 0.5) * chaos * 2
                            pts.append(_xf(q, W))
                    size = max(size * 0.6, 1.5)
                elif ty == "cylinder":  # anel/cilindro: o tamanho é o raio
                    r1 = max(abs(pr.pair("radius", (0, 0))[0]), size, 0.5)
                    r2 = max(abs(pr.pair("radius2", (0, 0))[0]), r1)
                    h = pr.pair("height", (0, 0))[0]
                    m = 16
                    for j in range(m):
                        ang = 2 * math.pi * j / m
                        pts.append(_xf(local + np.array([math.cos(ang) * r1, math.sin(ang) * r1, 0]), W))
                        if h:
                            pts.append(_xf(local + np.array([math.cos(ang) * r2, math.sin(ang) * r2, h]), W))
                    size = max(r1 * 0.3, 3.0)
                    alpha *= 0.6
                elif ty == "particlecloud":
                    rr = max(abs(pr.pair("radius", (10, 10))[0]), 1.0)
                    for j in range(6):
                        dvec = rng.normal(size=3)
                        dvec = dvec / max(np.linalg.norm(dvec), 1e-6) * rr * rng.random()
                        pts.append(_xf(local + dvec, W))
                elif ty == "light":
                    rr = max(abs(pr.pair("radius", (40, 40))[0]), size)
                    pts.append(_xf(local, W))
                    size = rr
                    alpha *= 0.35
                else:  # sprite, orientedsprite, quad, spark, floorcrack...
                    pts.append(_xf(local, W))
                for q in pts:
                    out.append(Particle(q, size, col, alpha, tex, pr.blend))
    return out, shake, flash


def _xf(p, W):
    return np.append(p, 1.0) @ W[:, :3] if W.shape == (4, 4) else p


# ------------------------------------------------------------------ desenho
_MASKS: dict = {}


def _sprite(tex: np.ndarray, d: int) -> np.ndarray:
    key = (id(tex), d)
    m = _MASKS.get(key)
    if m is None:
        im = Image.fromarray((tex * 255).astype(np.uint8), "RGBA").resize((d, d), Image.BILINEAR)
        m = np.asarray(im, np.float64) / 255.0
        y, x = np.mgrid[-1:1:complex(0, d), -1:1:complex(0, d)]
        m = m.copy()
        m[:, :, 3] *= np.clip((1.0 - np.sqrt(x * x + y * y)) * 2.5, 0, 1)  # some com a borda quadrada da textura
        if len(_MASKS) > 4000:
            _MASKS.clear()
        _MASKS[key] = m
    return m


def composite(img: Image.Image, zbuf: np.ndarray, cam, parts: list[Particle], shake: float = 0.0, flash=None) -> Image.Image:
    """Desenha as partículas por cima do quadro (aditivo/alpha), escondendo o que está atrás do modelo."""
    if not parts and not shake and flash is None:
        return img
    buf = np.asarray(img, np.float64) / 255.0
    H, W_ = buf.shape[:2]
    if parts:
        pos = np.array([p.pos for p in parts])
        sx, sy, sz = cam.project(pos)
        order = np.argsort(sz)
        for i in order:
            p = parts[i]
            r = p.size * cam.scale * 0.5
            if r < 0.6:
                r = 0.6
            d = int(min(max(2 * r, 2), 512))
            x0, y0 = int(sx[i] - d / 2), int(sy[i] - d / 2)
            if x0 >= W_ or y0 >= H or x0 + d <= 0 or y0 + d <= 0:
                continue
            cx, cy = int(sx[i]), int(sy[i])
            if 0 <= cx < W_ and 0 <= cy < H and sz[i] < zbuf[cy, cx] - 1.5:
                continue  # atrás do personagem
            spr = _sprite(p.tex, d)
            xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0 + d, W_), min(y0 + d, H)
            s = spr[ya - y0:yb - y0, xa - x0:xb - x0]
            m = s[:, :, 3:4] * p.a
            col = s[:, :, :3] * p.rgb
            reg = buf[ya:yb, xa:xb]
            if p.blend in ("additive", "alphaadditive"):
                reg += col * m
            elif p.blend == "subtractive":
                reg -= col * m
            else:
                reg[:] = reg * (1 - m) + col * m
            np.clip(reg, 0, 1, out=reg)
    if flash is not None:
        buf = buf * (1 - flash[3] * 0.5) + flash[:3] * flash[3] * 0.5
    out = Image.fromarray((np.clip(buf, 0, 1) * 255).astype(np.uint8))
    if shake > 0.01:
        dx = int(math.sin(shake * 97) * 6 * min(shake, 2))
        dy = int(math.cos(shake * 71) * 4 * min(shake, 2))
        out = Image.fromarray(np.roll(np.roll(np.asarray(out), dy, 0), dx, 1))
    return out
