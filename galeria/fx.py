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


def effect_length(d: EffectDef) -> float:
    """Quanto um efeito (sem looptime) dura: o maior atraso + intervalos + vida entre as primitivas."""
    best = 0.0
    for pr in d.prims:
        if pr.type in ("model", "empty", "vector"):
            continue
        n = max(pr.pair("count", (1, 1)))
        dl = max(pr.pair("delay", (0, 0)))
        lf = max(pr.pair("life", (1, 1)))
        iv = pr.pair("interval", (0, 0))[0]
        best = max(best, dl + max(n - 1, 0) * max(iv, 0) + lf)
    return max(best, 0.05)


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
    """Um pedaço desenhável. Sem quad = sprite virado para a câmera (girado rot radianos na tela).
    Com quad = placa no mundo (4 cantos) com uv (4x2): placas orientadas e faixas de anéis/cilindros."""
    __slots__ = ("pos", "size", "rgb", "a", "tex", "blend", "rot", "quad", "uv", "mesh", "strip")

    def __init__(self, pos, size, rgb, a, tex, blend, rot=0.0, quad=None, uv=None, mesh=None):
        self.pos, self.size, self.rgb, self.a, self.tex, self.blend = pos, size, rgb, a, tex, blend
        self.rot, self.quad, self.uv = rot, quad, uv
        self.mesh = mesh  # (Model, matriz 4x4 de mundo): modelo 3D (peça "model" do efeito)
        self.strip = None  # (pontos, alfas ou None): faixa contínua, vira placas em expand_strips()


# ------------------------------------------------------------------ qualidade (Ajustes > Prévia 3D)
DEFAULTS = {"cpu": {"ribbons": True, "max_particles": 128, "max_cycles": 60},
            "gpu": {"ribbons": True, "max_particles": 1024, "max_cycles": 240}}
_CFG = {"mtime": None, "data": None}


def config(mode: str) -> dict:
    """Opções dos efeitos para 'cpu' ou 'gpu' (settings.json 'preview_fx', com os padrões acima)."""
    import theme as th
    try:
        mt = os.path.getmtime(th.SETTINGS)
    except OSError:
        mt = None
    if _CFG["data"] is None or _CFG["mtime"] != mt:
        _CFG["data"] = th.read_settings().get("preview_fx") or {}
        _CFG["mtime"] = mt
    out = dict(DEFAULTS.get(mode, DEFAULTS["cpu"]))
    saved = _CFG["data"].get(mode) if isinstance(_CFG["data"], dict) else None
    if isinstance(saved, dict):
        for k, v in saved.items():
            if k in out:
                out[k] = type(out[k])(v)
    out["max_particles"] = max(1, min(int(out["max_particles"]), 5000))
    out["max_cycles"] = max(1, min(int(out["max_cycles"]), 2000))
    return out


def ribbon(points, width, rgb, a, tex, blend, alphas=None):
    """Faixa contínua (rastro, linha, raio): os pontos viram uma tira virada para a câmera na hora de desenhar."""
    pts = np.asarray(points, np.float64)
    p = Particle(pts.mean(0), max(width, 0.1), rgb, a, tex, blend)
    p.strip = (pts, None if alphas is None else np.asarray(alphas, np.float64))
    return p


def expand_strips(parts, view_dir):
    """Troca as faixas por placas (2 cantos por ponto, de frente para a câmera). view_dir = para onde a câmera olha."""
    out = []
    vd = np.asarray(view_dir, np.float64)
    for p in parts:
        st = p.strip
        if st is None:
            out.append(p)
            continue
        pts, al = st
        n = len(pts)
        if n < 2:
            continue
        tan = np.gradient(pts, axis=0)
        side = np.cross(tan, vd)
        ln = np.linalg.norm(side, axis=1, keepdims=True)
        side = np.where(ln > 1e-9, side / np.maximum(ln, 1e-9), 0.0) * (p.size * 0.5)
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        u = np.concatenate([[0.0], np.cumsum(seg)])
        u = u / u[-1] if u[-1] > 1e-9 else np.linspace(0, 1, n)
        for i in range(n - 1):
            q = np.stack([pts[i] - side[i], pts[i + 1] - side[i + 1], pts[i + 1] + side[i + 1], pts[i] + side[i]])
            uv = np.array([[u[i], 0.0], [u[i + 1], 0.0], [u[i + 1], 1.0], [u[i], 1.0]])
            a = p.a if al is None else p.a * 0.5 * (al[i] + al[i + 1])
            if a > 0.003:
                out.append(Particle(q.mean(0), p.size, p.rgb, a, p.tex, p.blend, 0.0, q, uv))
    return out


_MODELS: dict = {}


def load_model(proj, name: str):
    """Modelo .igb (armas, pedaços, modelos de efeito e de entidades). None se não achar."""
    nm = (name or "").strip().replace("\\", "/")
    if not nm:
        return None
    if nm.lower().endswith(".igb"):
        nm = nm[:-4]
    key = (proj.root, nm.lower())
    if key in _MODELS:
        return _MODELS[key]
    m = None
    for cand in (nm, "models/" + nm):
        p = proj.resolve(cand, (".igb",))
        if p:
            try:
                with open(p, "rb") as f:
                    m = igb.load_model(f.read())
            except Exception:  # noqa: BLE001
                m = None
            if m is not None:
                break
    _MODELS[key] = m
    return m


def placed_meshes(model, M, part="extra"):
    """Cópias das malhas do modelo levadas para o mundo pela matriz M (v' = v @ M)."""
    import copy
    out = []
    for x in model.meshes:
        if not len(x.tris):
            continue
        y = copy.copy(x)
        h = np.concatenate([x.pos.astype(np.float64), np.ones((len(x.pos), 1))], 1)
        y.pos = (h @ M)[:, :3].astype(np.float32)
        y.weights = y.palette = y.bone = None
        y.part = part
        out.append(y)
    return out


_TEXF: dict = {}


def mesh_particles(model, M, rgb, alpha, blend="additive", limit=3000):
    """Modelo de brilho (efeito) como triângulos com textura: mistura aditiva como as partículas."""
    out = []
    left = limit
    for x in model.meshes:
        if not len(x.tris) or left <= 0:
            continue
        if x.tex is not None:
            tf = _TEXF.get(id(x.tex))
            if tf is None or tf[0] is not x.tex:
                tf = (x.tex, x.tex.astype(np.float64) / 255.0)
                _TEXF[id(x.tex)] = tf
            tex = tf[1]
        else:
            c = np.array(x.color[:4], np.float64) / 255.0
            tex = np.ones((2, 2, 4)) * c
        h = np.concatenate([x.pos.astype(np.float64), np.ones((len(x.pos), 1))], 1)
        wp = (h @ M)[:, :3]
        tris = x.tris[:left]
        left -= len(tris)
        uv = x.uv if x.uv is not None and len(x.uv) == len(x.pos) else np.zeros((len(x.pos), 2))
        for a, b, c in tris.tolist():
            q = np.stack([wp[a], wp[b], wp[c], wp[c]])
            u = np.stack([uv[a], uv[b], uv[c], uv[c]]).astype(np.float64)
            out.append(Particle(q[:3].mean(0), 1.0, rgb, alpha, tex, blend, 0.0, q, u))
    return out


_FADE: dict = {}


def needs_fade(tex: np.ndarray) -> bool:
    """A borda da textura aparece? (só então o sprite ganha borda arredondada; texturas que já somem na borda,
    como rastros e riscos, ficam como são)."""
    key = id(tex)
    hit = _FADE.get(key)
    if hit is not None and hit[0] is tex:
        return hit[1]
    a = np.asarray(tex)
    edge = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    energy = float(np.mean(edge[:, 3] * edge[:, :3].max(1))) if a.shape[2] >= 4 else 1.0
    res = energy > 0.08
    if len(_FADE) > 2000:
        _FADE.clear()
    _FADE[key] = (tex, res)
    return res


def _basis(n):
    """Dois vetores perpendiculares a n (e entre si)."""
    n = n / max(np.linalg.norm(n), 1e-9)
    ref = np.array([0.0, 0.0, 1.0]) if abs(n[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(n, ref)
    e1 /= max(np.linalg.norm(e1), 1e-9)
    return e1, np.cross(n, e1)


def _rotate(v, axis, ang):
    """Gira vetores (n, 3) em volta de um eixo (Rodrigues)."""
    k = axis / max(np.linalg.norm(axis), 1e-9)
    c, s_ = math.cos(ang), math.sin(ang)
    return v * c + np.cross(k, v) * s_ + np.outer(v @ k, k) * (1 - c)


_QUAD_UV = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float64)


def _curve_at(c, u):
    return c[0] * u * u + c[1] * u + c[2]


def _lerp(a, b, f):
    return a + (b - a) * f


def _motion(org, vel, acc, grav, drag, tt):
    """Posição depois de tt segundos: velocidade, aceleração, gravidade (para baixo) e arrasto (freia a velocidade)."""
    A = acc + np.array([0.0, 0.0, -grav])
    if drag > 1e-6:
        e = (1.0 - math.exp(-drag * tt)) / drag
        return org + (A / drag) * tt + (vel - A / drag) * e
    return org + vel * tt + 0.5 * A * tt * tt


MOVING_TYPES = ("sprite", "orientedsprite", "quad", "spark", "particlecloud", "floorcrack", "model")


def particles(proj, inst: Instance, t: float, frame_of, frame_at=None, cfg=None) -> tuple[list[Particle], float, np.ndarray | None]:
    """Partículas vivas no tempo t. frame_of(bone) -> matriz 4x4 de mundo agora (v' = v @ M).
    frame_at(bone, tempo) -> a mesma matriz em outro tempo (opcional): partículas que se movem nascem no osso
    e depois ficam soltas no mundo (não acompanham o osso), e o rastro segue o caminho real do osso.
    Devolve (partículas, tremor de câmera, cor de flash ou None)."""
    out: list[Particle] = []
    shake = 0.0
    flash = None
    d = inst.defn
    if d is None or t < inst.t0:
        return out, shake, flash
    cfg = cfg or DEFAULTS["cpu"]
    ribbons = bool(cfg.get("ribbons", True))
    W = frame_of(inst.bone) if inst.bone else None
    if W is None:
        W = np.eye(4)
    W = W.copy()
    W[3, :3] = W[3, :3] + inst.offset

    def frame(tt):
        """Matriz do emissor no tempo tt (cai na de agora se não houver como saber)."""
        if frame_at is None or not inst.bone:
            return W
        M = frame_at(inst.bone, tt)
        if M is None:
            return W
        M = M.copy()
        M[3, :3] = M[3, :3] + inst.offset
        return M
    loop = d.looptime if d.looptime > 0.01 else 0.0
    end = inst.t_end if loop else inst.t0 + 0.001
    cycles = []
    c = inst.t0
    while c <= max(end, inst.t0) and len(cycles) < cfg.get("max_cycles", 60):
        cycles.append(c)
        if not loop:
            break
        c += loop
    for pi, pr in enumerate(d.prims):
        ty = pr.type
        if ty in ("empty", "vector") or pr.blend == "source" or "distort" in pr.texture.lower():
            continue  # vazios e distorção de calor (shader, sem cor própria)
        mdl = load_model(proj, pr.p.get("modelname", "")) if ty == "model" else None
        if ty == "model" and mdl is None:
            continue
        n0, n1 = pr.pair("count", (1, 1))
        dl0, dl1 = pr.pair("delay", (0, 0))
        lf0, lf1 = pr.pair("life", (1, 1))
        interval = pr.pair("interval", (0, 0))[0]
        o0, o1 = pr.box("origin")
        v0, v1 = pr.box("velocity")
        a0, a1 = pr.box("acceleration")
        g0, g1 = pr.pair("gravity", (0, 0))
        dr0, dr1 = pr.pair("drag", (0, 0))
        s0, s1 = pr.curve("size", 10.0)
        al0, al1 = pr.curve("alpha", 1.0)
        r0c, r1c = pr.curve("rotation", 0.0)
        ra0, ra1 = pr.box("rotationaxis")
        rr0, rr1 = pr.curve("rotationradius", 0.0)
        oa0, oa1 = pr.box("orientaxis")
        sc = [_color(pr.p.get("startcolor1", 0)), _color(pr.p.get("startcolor2", pr.p.get("startcolor1", 0)))]
        mc = [_color(pr.p.get("midcolor1", 0xFFFFFF)), _color(pr.p.get("midcolor2", pr.p.get("midcolor1", 0xFFFFFF)))]
        ec = [_color(pr.p.get("endcolor1", 0)), _color(pr.p.get("endcolor2", pr.p.get("endcolor1", 0)))]
        sprite_like = ty in ("sprite", "orientedsprite", "quad", "spark", "particlecloud", "floorcrack")
        if ty == "model":
            s0, s1 = pr.curve("size", 1.0)  # no modelo o tamanho é escala (1 = tamanho do arquivo)
        stripy = ribbons and ty in ("trail", "line", "lightning", "beziercurve")
        tex = (texture(proj, pr.texture if (sprite_like or stripy) else "")
               if ty not in ("camerashake", "screenflash") else None)
        for ci, cyc in enumerate(cycles):
            rng = np.random.default_rng((inst.seed * 7919 + pi * 104729 + ci * 15485863) & 0xFFFFFFFF)
            n = int(round(rng.uniform(min(n0, n1), max(n0, n1))))
            n = max(0, min(n, cfg.get("max_particles", 64)))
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
                if alpha <= 0.003 or (size <= 0.01 and ty != "cylinder"):
                    continue
                org = o0 + (o1 - o0) * rng.random(3)
                vel = v0 + (v1 - v0) * rng.random(3)
                acc = a0 + (a1 - a0) * rng.random(3)
                grav = rng.uniform(min(g0, g1), max(g0, g1))
                drag = max(rng.uniform(min(dr0, dr1), max(dr0, dr1)), 0.0)
                fr = rng.random(4)
                ang = float(_curve_at(_lerp(r0c, r1c, fr[0]), u))           # giro (radianos) ao longo da vida
                rax = ra0 + (ra1 - ra0) * fr[1]
                rrad = float(_curve_at(_lerp(rr0, rr1, fr[2]), u))
                oax = oa0 + (oa1 - oa0) * fr[3]

                def at(tt):
                    return _motion(org, vel, acc, grav, drag, tt)
                local = at(tau)
                Wp = W  # partícula que se move: fica no mundo, presa ao lugar onde o osso estava quando ela nasceu
                if ty in MOVING_TYPES and (np.any(vel) or np.any(acc) or grav):
                    Wp = frame(birth)
                if abs(rrad) > 1e-4 and np.linalg.norm(rax) > 1e-6:  # órbita em volta do eixo de giro
                    e1, e2 = _basis(rax)
                    local = local + (e1 * math.cos(ang) + e2 * math.sin(ang)) * rrad
                pts = []
                if ty == "trail":  # rastro: o caminho que o osso fez nos últimos instantes
                    n_tr = 16 if ribbons else 12
                    for j in range(n_tr):
                        back = min(j * 0.02, tau)
                        pts.append(_xf(at(tau - back), frame(t - back)))
                    if ribbons:  # faixa que vai sumindo para trás
                        out.append(ribbon(pts, max(size, 1.5), col, alpha, tex, pr.blend,
                                          [1.0 - j / (n_tr - 1) for j in range(n_tr)]))
                        continue
                    size = max(size * 0.35, 1.5)
                elif ty in ("line", "lightning", "beziercurve") or (inst.path is not None and ty in ("cylinder",)):
                    end_local = _end2(pr, rng, tau)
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
                        seg = 16 if ty == "lightning" else 10
                        chaos = (_floats(pr.p.get("chaos", "0")) or [0])[0]
                        for j in range(seg + 1):
                            q = local + (end_local - local) * (j / seg)
                            if chaos and 0 < j < seg:
                                q = q + (rng.random(3) - 0.5) * chaos * 2
                            pts.append(_xf(q, W))
                    if ribbons:  # tira contínua com a textura esticada do começo ao fim
                        out.append(ribbon(pts, max(size, 1.5), col, alpha, tex, pr.blend))
                        continue
                    size = max(size * 0.6, 1.5)
                elif ty == "cylinder":
                    out += _cylinder(pr, rng, u, tau, local, size, ang, rax, W, col, alpha, proj)
                    continue
                elif ty == "model":  # modelo 3D: escala = size, giro em volta do eixo de giro, no lugar da partícula
                    R = np.eye(3)
                    if ang and np.linalg.norm(rax) > 1e-6:
                        R = _rotate(np.eye(3), rax, ang)
                    M = np.eye(4)
                    M[:3, :3] = R * size
                    M[3, :3] = local
                    out.append(Particle(_xf(local, Wp), size, col, alpha, None, pr.blend, 0.0, None, None, (mdl, M @ Wp)))
                    continue
                elif ty == "orientedsprite" and np.linalg.norm(oax) > 1e-6:  # placa com direção fixa
                    e1, e2 = _basis(oax)
                    if ang:
                        e1, e2 = _rotate(np.stack([e1, e2]), oax, ang)
                    h = size * 0.5
                    cn = np.stack([local - e1 * h - e2 * h, local + e1 * h - e2 * h, local + e1 * h + e2 * h,
                                   local - e1 * h + e2 * h])
                    q = np.array([_xf(x, Wp) for x in cn])
                    out.append(Particle(q.mean(0), size, col, alpha, tex, pr.blend, 0.0, q, _QUAD_UV + _scroll(pr, rng, tau)))
                    continue
                elif ty == "particlecloud":
                    rr = max(abs(pr.pair("radius", (10, 10))[0]), 1.0)
                    for j in range(6):
                        dvec = rng.normal(size=3)
                        dvec = dvec / max(np.linalg.norm(dvec), 1e-6) * rr * rng.random()
                        pts.append(_xf(local + dvec, Wp))
                elif ty == "light":
                    rr = max(abs(pr.pair("radius", (40, 40))[0]), size)
                    pts.append(_xf(local, W))
                    size = rr
                    alpha *= 0.35
                else:  # sprite, quad, spark, floorcrack... (e orientedsprite sem eixo)
                    pts.append(_xf(local, Wp))
                spin = ang if ty in ("sprite", "orientedsprite", "quad", "spark", "floorcrack") else 0.0
                for q in pts:
                    out.append(Particle(q, size, col, alpha, tex, pr.blend, spin))
    return out, shake, flash


def _end2(pr, rng, tau):
    """Segundo ponto (linhas, cilindros): origin2 com velocity2, acceleration2, gravity2 e drag2."""
    p2a, p2b = pr.box("origin2")
    v2a, v2b = pr.box("velocity2")
    c2a, c2b = pr.box("acceleration2")
    g2 = pr.pair("gravity2", (0, 0))
    d2 = pr.pair("drag2", (0, 0))
    f = rng.random(5)
    return _motion(p2a + (p2b - p2a) * f[0], v2a + (v2b - v2a) * f[1], c2a + (c2b - c2a) * f[2],
                   _lerp(g2[0], g2[1], f[3]), max(_lerp(d2[0], d2[1], f[4]), 0.0), tau)


def _scroll(pr, rng, tau):
    """Deslocamento da textura (uvscroll = velocidade u, v por segundo; mín e máx)."""
    a, b = pr.box("uvscroll")
    if not (np.any(a) or np.any(b)):
        return np.zeros(2)
    sp = a + (b - a) * rng.random()
    return np.array([sp[0], sp[1]]) * tau


def _cylinder(pr, rng, u, tau, local, size, ang, rax, W, col, alpha, proj):
    """Anel / cone / tubo: círculo 1 no origin (raio = size) ligado ao círculo 2 no origin2 (raio = size2),
    só entre startarc e endarc (radianos, curvas como size). A textura dá a volta (uvscale vezes) e vai de
    um círculo ao outro."""
    f = rng.random(6)
    c1 = local
    c2 = _end2(pr, rng, tau)
    scr = _scroll(pr, rng, tau)
    z0, z1 = pr.curve("size2", 0.0)
    r1 = size + abs(pr.pair("radius", (0, 0))[0])
    r2 = max(float(_curve_at(_lerp(z0, z1, f[2]), u)), 0.0) + abs(pr.pair("radius2", (0, 0))[0])
    if r1 < 1e-3 and r2 < 1e-3:
        return []
    sa0, sa1 = pr.curve("startarc", 0.0)
    ea0, ea1 = pr.curve("endarc", 2 * math.pi)
    a0 = float(_curve_at(_lerp(sa0, sa1, f[3]), u))
    a1 = float(_curve_at(_lerp(ea0, ea1, f[3]), u))
    if abs(a1 - a0) < 1e-3:
        return []
    us0, us1 = pr.curve("uvscale", 1.0)
    uvs = float(_curve_at(_lerp(us0, us1, f[4]), u)) or 1.0
    axis = c2 - c1
    if np.linalg.norm(axis) < 1e-6:  # os dois círculos no mesmo ponto: anel achatado no chão
        axis = np.array([0.0, 0.0, 1.0])
    e1, e2 = _basis(axis)
    nseg = int((_floats(pr.p.get("numsegments", "0")) or [0])[0])
    if nseg <= 0:
        nseg = int(32 * min(abs(a1 - a0), 2 * math.pi) / (2 * math.pi)) + 4
    nseg = max(3, min(nseg, 64))
    ts = np.linspace(a0, a1, nseg + 1)
    ring = np.cos(ts)[:, None] * e1[None, :] + np.sin(ts)[:, None] * e2[None, :]
    p1 = c1[None, :] + ring * r1
    p2 = c2[None, :] + ring * r2
    if ang:  # giro de todo o anel em volta do eixo de giro (ou do próprio eixo do anel)
        ax = rax if np.linalg.norm(rax) > 1e-6 else axis
        p1 = c1 + _rotate(p1 - c1, ax, ang)
        p2 = c1 + _rotate(p2 - c1, ax, ang)
    hom = np.concatenate([np.concatenate([p1, p2]), np.ones((2 * len(ts), 1))], 1)
    wp = hom @ W[:, :3]
    q1, q2 = wp[:len(ts)], wp[len(ts):]
    tex = texture(proj, pr.texture)
    out = []
    span = max(a1 - a0, 1e-6)
    sz = max(r1, r2) * 0.3
    for j in range(nseg):
        ua = (ts[j] - a0) / span * uvs
        ub = (ts[j + 1] - a0) / span * uvs
        quad = np.stack([q1[j], q1[j + 1], q2[j + 1], q2[j]])
        uv = np.array([[ua, 0.0], [ub, 0.0], [ub, 1.0], [ua, 1.0]]) + scr
        out.append(Particle(quad.mean(0), sz, col, alpha, tex, pr.blend, 0.0, quad, uv))
    return out


def _xf(p, W):
    return np.append(p, 1.0) @ W[:, :3] if W.shape == (4, 4) else p


# ------------------------------------------------------------------ desenho
_MASKS: dict = {}


def _sprite(tex: np.ndarray, d: int, rot: float = 0.0) -> np.ndarray:
    step = int(round((math.degrees(rot) % 360) / 15.0)) % 24 if rot else 0  # giro em passos de 15 graus
    key = (id(tex), d, step)
    m = _MASKS.get(key)
    if m is None:
        im = Image.fromarray((tex * 255).astype(np.uint8), "RGBA").resize((d, d), Image.BILINEAR)
        if step:
            im = im.rotate(step * 15.0, Image.BILINEAR)
        m = np.asarray(im, np.float64) / 255.0
        m = m.copy()
        if needs_fade(tex):  # some com a borda quadrada da textura (só se ela aparece)
            y, x = np.mgrid[-1:1:complex(0, d), -1:1:complex(0, d)]
            m[:, :, 3] *= np.clip((1.0 - np.sqrt(x * x + y * y)) * 2.5, 0, 1)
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
    if any(getattr(p, "strip", None) is not None for p in parts):
        vd = np.array([cam.b * cam.c, cam.a * cam.c, cam.d])  # para onde a câmera da CPU olha (espaço do modelo)
        parts = expand_strips(parts, vd)
    if parts:
        pos = np.array([p.pos for p in parts])
        sx, sy, sz = cam.project(pos)
        order = np.argsort(sz)
        for i in order:
            p = parts[i]
            if p.quad is not None:
                _draw_quad(buf, zbuf, cam, p)
                continue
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
            spr = _sprite(p.tex, d, p.rot)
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


def _draw_quad(buf, zbuf, cam, p):
    """Placa com textura (2 triângulos). A projeção da CPU é ortográfica, então o uv é linear na tela."""
    sx, sy, sz = cam.project(p.quad)
    H, W_ = buf.shape[:2]
    tex = p.tex
    th_, tw = tex.shape[:2]
    for a, b, c in ((0, 1, 2), (0, 2, 3)):
        xs, ys = sx[[a, b, c]], sy[[a, b, c]]
        x0, x1 = max(int(math.floor(xs.min())), 0), min(int(math.ceil(xs.max())) + 1, W_)
        y0, y1 = max(int(math.floor(ys.min())), 0), min(int(math.ceil(ys.max())) + 1, H)
        if x1 <= x0 or y1 <= y0:
            continue
        area = (xs[1] - xs[0]) * (ys[2] - ys[0]) - (ys[1] - ys[0]) * (xs[2] - xs[0])
        if abs(area) < 1e-6:
            continue
        gy, gx = np.mgrid[y0:y1, x0:x1]
        fx_, fy_ = gx + 0.5, gy + 0.5
        w1 = ((fx_ - xs[0]) * (ys[2] - ys[0]) - (fy_ - ys[0]) * (xs[2] - xs[0])) / area
        w2 = ((xs[1] - xs[0]) * (fy_ - ys[0]) - (ys[1] - ys[0]) * (fx_ - xs[0])) / area
        w0 = 1 - w1 - w2
        inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        depth = w0 * sz[a] + w1 * sz[b] + w2 * sz[c]
        inside &= ~(zbuf[y0:y1, x0:x1] > depth + 1.5)  # atrás do personagem
        iy_, ix_ = np.nonzero(inside)
        if not len(iy_):
            continue
        # só os pixels cobertos (placas finas e inclinadas cobrem pouco da caixa em volta)
        w0, w1, w2 = w0[iy_, ix_], w1[iy_, ix_], w2[iy_, ix_]
        uu = w0 * p.uv[a, 0] + w1 * p.uv[b, 0] + w2 * p.uv[c, 0]
        vv = w0 * p.uv[a, 1] + w1 * p.uv[b, 1] + w2 * p.uv[c, 1]
        # amostra bilinear (a textura do efeito é pequena e costuma ser bem ampliada)
        fu = (uu - np.floor(uu)) * tw - 0.5
        fv = (vv - np.floor(vv)) * th_ - 0.5
        ix, iy = np.floor(fu).astype(np.int64), np.floor(fv).astype(np.int64)
        ax, ay = (fu - ix)[:, None], (fv - iy)[:, None]
        x0_, x1_ = ix % tw, (ix + 1) % tw
        y0_, y1_ = iy % th_, (iy + 1) % th_
        smp = ((tex[y0_, x0_] * (1 - ax) + tex[y0_, x1_] * ax) * (1 - ay)
               + (tex[y1_, x0_] * (1 - ax) + tex[y1_, x1_] * ax) * ay)
        m = smp[:, 3:4] * p.a
        col = smp[:, :3] * p.rgb
        py, px_ = iy_ + y0, ix_ + x0
        reg = buf[py, px_]
        if p.blend in ("additive", "alphaadditive"):
            reg += col * m
        elif p.blend == "subtractive":
            reg -= col * m
        else:
            reg = reg * (1 - m) + col * m
        buf[py, px_] = np.clip(reg, 0, 1)
