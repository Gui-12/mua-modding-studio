"""Simulação aproximada dos efeitos (effects/*.xmlb) para o ambiente de teste de golpes.

Cada efeito tem primitivas (Sprite, OrientedSprite, quad, Spark, ParticleCloud, Cylinder, Line, Lightning, Trail,
BezierCurve, Light, CameraShake, ScreenFlash, Model...). Para cada uma:
  count/delay/life (mín máx)             quantas partículas, quando nascem e quanto duram
  origin/velocity/acceleration (6 nº)    caixa mín..máx nos eixos do osso (ou do mundo, conforme spawnflags)
  gravity (mín máx)                      somada ao Z da aceleração (negativa = cai)
  deathfxfile / intervalfxfile           efeito filho onde a partícula morre / a cada Interval segundos
  size/alpha (6 nº)                      curva a·u² + b·u + c ao longo da vida (u = 0..1), mín e máx
  start/mid/endcolor (int 0xAABBGGRR)    cor no começo, meio e fim
  texture, blend (additive, alphaadditive, alpha, source, subtractive)
As regras de emissão, eixos, gravidade e os bits de spawnflags / primitiveflags / primitiveflags2 seguem o
código do jogo (Game.exe, veja EFEITOS_FLAGS.md). O desenho (shader, mistura exata) continua aproximado.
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

    def flag(self, k) -> int:
        """Campo de bits (primitiveflags, primitiveflags2, spawnflags, shaderflags) como inteiro sem sinal."""
        try:
            return int(float(str(self.p.get(k, "0")).split()[0])) & 0xFFFFFFFF
        except (ValueError, IndexError):
            return 0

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

    def clamp(self, k):
        """Limites opcionais da curva (7º e 8º números; o jogo usa ±10000 se faltarem)."""
        f = _floats(self.p.get(k, ""))
        if len(f) >= 8:
            return min(f[6], f[7]), max(f[6], f[7])
        return -10000.0, 10000.0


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
        arr = np.dstack([g, g, g, g])  # brilho já multiplicado (no aditivo do jogo o alfa não entra)
    if max(arr.shape[:2]) > 128:  # só precisamos de algo pequeno para os sprites
        im = Image.fromarray((arr * 255).astype(np.uint8), "RGBA").resize((128, 128), Image.BILINEAR)
        arr = np.asarray(im, np.float64) / 255.0
    _TEX[key] = arr
    return arr


def effect_length(d: EffectDef) -> float:
    """Quanto um efeito (sem looptime) dura: o maior atraso + vida entre as primitivas."""
    best = 0.0
    for pr in d.prims:
        if pr.type in ("model", "empty", "vector"):
            continue
        dl = max(pr.pair("delay", (0, 0)))
        lf = max(pr.pair("life", (1, 1)))
        best = max(best, dl + lf)
    return max(best, 0.05)


# ------------------------------------------------------------------ instâncias
class Instance:
    """Um efeito tocando: preso a um osso (ou a um ponto), do tempo t0 até t_end (repete se tiver looptime)."""

    def __init__(self, defn: EffectDef, t0: float, t_end: float, bone: str = "", seed: int = 0, offset=(0, 0, 0),
                 path=None, label="", base=None, fxlevel=0):
        self.defn, self.t0, self.t_end, self.bone, self.seed = defn, t0, t_end, bone, seed
        # fxlevel do evento (1..8): o mesmo arquivo guarda várias partes e cada evento escolhe as suas.
        # A peça some se o bit 24+fxlevel-1 de primitiveflags estiver ligado. 0 = mostra todas.
        self.fxlevel = int(fxlevel or 0)
        self.base = base   # matriz 4x4 do emissor quando não há osso (efeito filho parado onde a partícula morreu)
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


def _color_curve(s, m, e):
    """Cor como no jogo (0x433c10): parábola que passa por start (u=0), mid (u=0,5) e end (u=1)."""
    return np.stack([2 * s - 4 * m + 2 * e, 4 * m - 3 * s - e, s])  # linhas a, b, c; colunas r, g, b


SF_SPHERE, SF_CIRCLE, SF_RADIAL = 0x10 | 0x80, 0x20, 0x40


def _shape(pr, sf, rv, loc):
    """Forma de nascimento (círculo / esfera com radius e height). Devolve (deslocamento local, eixos ou None).
    Com SF 0x40 os eixos da velocidade passam a ser: X = direção para fora, Z = normal, Y = o que sobra."""
    if not sf & (SF_SPHERE | SF_CIRCLE):
        return np.zeros(3), None
    ra0, ra1 = pr.pair("radius", (0, 0))
    h0, h1 = pr.pair("height", (0, 0))
    r = ra0 + rv[25] * (ra1 - ra0)
    h = h0 + rv[26] * (h1 - h0)
    th = rv[27] * 2 * math.pi
    if sf & SF_CIRCLE:
        X, Y, Z = np.eye(3)
        if sf & 0x1:
            nrm, a2, a3 = loc(Z, True), loc(X, True), loc(Y, True)
        elif sf & 0x20000:
            nrm, a2, a3 = Y, X, Z
        elif sf & 0x8:
            nrm, a2, a3 = Z, X, Y
        else:
            nrm, a2, a3 = X, Y, Z
        d = a2 * math.cos(th) + a3 * math.sin(th)
        off = d * r
        ax = None
        if sf & SF_RADIAL:
            ax = np.stack([d, np.cross(nrm, d), nrm])
        return off, ax
    ph = rv[28] * math.pi
    d = np.array([math.sin(ph) * math.cos(th), math.sin(ph) * math.sin(th), math.cos(ph)])
    hh = r if sf & 0x80 else h
    off = d * np.array([r, r, hh])
    ax = None
    if sf & SF_RADIAL:
        e1, e2 = _basis(d)
        ax = np.stack([d, e1, e2])
    return off, ax


def _motion(org, vel, acc, drag, tt):
    """Posição depois de tt segundos: velocidade, aceleração (gravidade já somada) e arrasto (freia a velocidade)."""
    if drag > 1e-6:
        e = (1.0 - math.exp(-drag * tt)) / drag
        return org + (acc / drag) * tt + (vel - acc / drag) * e
    return org + vel * tt + 0.5 * acc * tt * tt


# Bits dos campos de flags, tirados do código do jogo (Game.exe: leitura em 0x437900, nascimento das partículas
# em 0x423440, emissão em 0x426900). spawnflags:
SF_ORG_WORLD, SF_VEL_WORLD, SF_ACC_WORLD = 0x1, 0x2, 0x4            # origin/velocity/acceleration nos eixos do mundo
SF_ORG2_WORLD, SF_VEL2_WORLD, SF_ACC2_WORLD = 0x100, 0x200, 0x400   # o mesmo para origin2/velocity2/acceleration2
SF_FLOOR = 0x8000                 # gruda no chão (raio para baixo)
SF_EVEN_DELAY = 0x10000           # atrasos espaçados por igual (delay / count) em vez de sorteados
SF_FOLLOW = 0x01000000 | 0x20000000   # presa ao dono: as partículas andam junto com o osso
SF_ROTAXIS_WORLD = 0x80000000     # rotationaxis nos eixos do mundo
# primitiveflags (o byte de cima, bits 24..31, só esconde a peça nas qualidades gráficas mais baixas):
PF_PERSIST_ONLY = 0x2             # só em efeito contínuo (que fica tocando até ser tirado)
# primitiveflags2:
PF2_ROTAXIS_WORLD, PF2_ROTAXIS_RANDOM = 0x100, 0x1000
PF2_ORIENT_WORLD, PF2_ORIENT_RANDOM = 0x2000 | 0x10000, 0x8000
FLOOR_Z = 0.0                     # altura do chão na cena de teste

MOVING_TYPES = ("sprite", "orientedsprite", "quad", "spark", "particlecloud", "floorcrack", "model")


def _inv3(W):
    try:
        return np.linalg.inv(W[:3, :3])
    except np.linalg.LinAlgError:
        return np.eye(3)


def _rand_dir(rng):
    """Direção ao acaso (como o jogo: cada eixo de -1 a 1, de novo se sair quase zero)."""
    for _ in range(8):
        v = rng.random(3) * 2.0 - 1.0
        n = np.linalg.norm(v)
        if n > 1e-4:
            return v / n
    return np.array([0.0, 0.0, 1.0])


def _fxname(v) -> str:
    """Nome de efeito filho (deathfxfile / intervalfxfile) como load_effect espera."""
    s = str(v or "").strip().replace("\\", "/")
    if s.lower().startswith("effects/"):
        s = s[8:]
    return os.path.splitext(s)[0] if s.lower().endswith((".xmlb", ".engb")) else s


def particles(proj, inst: Instance, t: float, frame_of, frame_at=None, cfg=None,
              _depth: int = 0) -> tuple[list[Particle], float, np.ndarray | None]:
    """Partículas vivas no tempo t. frame_of(bone) -> matriz 4x4 de mundo agora (v' = v @ M).
    frame_at(bone, tempo) -> a mesma matriz em outro tempo (opcional).
    Como no jogo: a partícula nasce no emissor (osso) e fica no mundo onde nasceu, a não ser que a peça seja
    presa ao dono (spawnflags 0x01000000 / 0x20000000), aí anda junto com o osso. Cada vetor usa os eixos do
    osso ou os do mundo conforme os bits de spawnflags; a gravidade é sempre no Z (negativa = para baixo).
    Peças com deathfxfile / intervalfxfile soltam o efeito filho onde a partícula morre / a cada Interval.
    Devolve (partículas, tremor de câmera, cor de flash ou None)."""
    out: list[Particle] = []
    kids: list[Particle] = []
    shake = 0.0
    flash = None
    d = inst.defn
    if d is None or t < inst.t0:
        return out, shake, flash
    cfg = cfg or DEFAULTS["cpu"]
    ribbons = bool(cfg.get("ribbons", True))
    W = frame_of(inst.bone) if inst.bone else None
    if W is None:
        W = inst.base if inst.base is not None else _flip_y(np.eye(4))  # sem osso: o jogo usa o Y invertido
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

    budget = [int(cfg.get("max_children", 24)) if _depth == 0 else 6]

    def child(name, t0, M, seed):
        """Efeito filho (deathfxfile / intervalfxfile) parado no ponto M a partir de t0."""
        nonlocal shake, flash
        if _depth >= 3 or budget[0] <= 0 or t < t0:
            return
        cd = load_effect(proj, name)
        if cd is None:
            return
        budget[0] -= 1
        lp = cd.looptime if cd.looptime > 0.01 else 0.0
        ci = Instance(cd, t0, t0 + (2.0 if lp else 0.001), "", seed, base=M, label=name)
        ps, sh, fl = particles(proj, ci, t, frame_of, None, cfg, _depth + 1)
        kids.extend(ps)
        shake = max(shake, sh)
        if fl is not None:
            flash = fl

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
        sf, pf, pf2 = pr.flag("spawnflags"), pr.flag("primitiveflags"), pr.flag("primitiveflags2")
        if pf & PF_PERSIST_ONLY and not loop:
            continue
        if 1 <= inst.fxlevel <= 8 and pf & (1 << (23 + inst.fxlevel)):
            continue
        dfx = _fxname(pr.p.get("deathfxfile"))
        ifx = _fxname(pr.p.get("intervalfxfile"))
        ivl = abs(pr.pair("interval", (0, 0))[0])
        if ifx and ivl < 0.02:
            ifx = ""
        # vazios e distorção de calor (shader, sem cor própria) não desenham, mas podem soltar efeitos filhos
        hidden = ty in ("empty", "vector") or pr.blend == "source" or "distort" in pr.texture.lower()
        if hidden and not (dfx or ifx):
            continue
        mdl = load_model(proj, pr.p.get("modelname", "")) if ty == "model" else None
        if ty == "model" and mdl is None:
            hidden = True
            if not (dfx or ifx):
                continue
        follow = bool(sf & SF_FOLLOW)
        flip = bool(pf & 0x80) and bool(inst.bone)  # primitiveflags 0x80: eixos como sem osso (Y invertido)
        n0, n1 = pr.pair("count", (1, 1))
        dl0, dl1 = pr.pair("delay", (0, 0))
        lf0, lf1 = pr.pair("life", (1, 1))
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
        a_lo, a_hi = pr.clamp("alpha")
        s_lo, s_hi = pr.clamp("size")
        sc = [_color(pr.p.get("startcolor1", 0)), _color(pr.p.get("startcolor2", pr.p.get("startcolor1", 0)))]
        mc = [_color(pr.p.get("midcolor1", 0xFFFFFF)), _color(pr.p.get("midcolor2", pr.p.get("midcolor1", 0xFFFFFF)))]
        ec = [_color(pr.p.get("endcolor1", 0)), _color(pr.p.get("endcolor2", pr.p.get("endcolor1", 0)))]
        sprite_like = ty in ("sprite", "orientedsprite", "quad", "spark", "particlecloud", "floorcrack")
        if ty == "model":
            s0, s1 = pr.curve("size", 1.0)  # no modelo o tamanho é escala (1 = tamanho do arquivo)
        stripy = ribbons and ty in ("trail", "line", "lightning", "beziercurve")
        tex = (texture(proj, pr.texture if (sprite_like or stripy) else "")
               if ty not in ("camerashake", "screenflash") and not hidden else None)
        p_first = len(out)
        for ci, cyc in enumerate(cycles):
            rng = np.random.default_rng((inst.seed * 7919 + pi * 104729 + ci * 15485863) & 0xFFFFFFFF)
            n = int(math.floor(n0 + rng.random() * (n1 - n0) + 0.5))  # como o jogo: mín + sorteio·(máx-mín), arredonda
            n = max(0, min(n, cfg.get("max_particles", 64)))
            for k in range(n):
                # sorteios fixos por partícula: o resultado não muda conforme o tempo mostrado
                r = np.random.default_rng((inst.seed * 7919 + pi * 104729 + ci * 15485863 + (k + 1) * 2654435761)
                                          & 0xFFFFFFFF)
                rv = r.random(32)
                if sf & SF_EVEN_DELAY:
                    dly = dl0 + k * abs(dl1 - dl0) / n
                else:
                    dly = dl0 + rv[0] * (dl1 - dl0)
                birth = cyc + max(dly, 0.0)
                life = max(lf0 + rv[1] * (lf1 - lf0), 0.02)
                if t < birth:
                    continue
                tau = t - birth
                Wp = W if follow else frame(birth)  # solta: fica onde o osso estava quando ela nasceu
                if flip:
                    Wp = _flip_y(Wp)
                inv = _inv3(Wp)

                def loc(v, world, inv=inv):
                    return v @ inv if world else v
                org = loc(o0 + (o1 - o0) * rv[2:5], sf & SF_ORG_WORLD)
                vel = loc(v0 + (v1 - v0) * rv[5:8], sf & SF_VEL_WORLD)
                sax = None
                if ty != "particlecloud":
                    soff, sax = _shape(pr, sf, rv, loc)
                    org = org + soff
                    if sax is not None:
                        vel = vel @ sax
                acc = loc(a0 + (a1 - a0) * rv[8:11], sf & SF_ACC_WORLD)
                grav = g0 + (g1 - g0) * rv[11]
                drag = max(dr0 + (dr1 - dr0) * rv[12], 0.0)
                gv = np.array([0.0, 0.0, grav])
                acc = acc + (gv if follow else loc(gv, True))

                def at(tt, org=org, vel=vel, acc=acc, drag=drag):
                    return _motion(org, vel, acc, drag, tt)
                if dfx and t >= birth + life:  # morreu: solta o efeito filho onde ela estava
                    Wd = frame(birth + life) if follow else Wp
                    M = Wd.copy()
                    M[3, :3] = _xf(at(life), Wd)
                    child(dfx, birth + life, M, inst.seed * 131 + pi * 17 + ci * 7 + k)
                if ifx:
                    j = 1
                    while j <= 12 and birth + j * ivl <= min(t, birth + life):
                        tj = birth + j * ivl
                        Wd = frame(tj) if follow else Wp
                        M = Wd.copy()
                        M[3, :3] = _xf(at(j * ivl), Wd)
                        child(ifx, tj, M, inst.seed * 137 + pi * 19 + ci * 11 + k * 3 + j)
                        j += 1
                if hidden or tau > life:
                    continue
                u = tau / life
                f = rv[13:21]
                if ty == "camerashake":
                    shake = max(shake, float(_floats(pr.p.get("shakescale", "1"))[0] if pr.p.get("shakescale") else 1.0) * (1 - u))
                    continue
                cs, cm, ce = _lerp(sc[0], sc[1], f[0]), _lerp(mc[0], mc[1], f[0]), _lerp(ec[0], ec[1], f[0])
                col = np.clip(_curve_at(_color_curve(cs, cm, ce), u), 0, 1)
                alpha = float(np.clip(np.clip(_curve_at(_lerp(al0, al1, f[1]), u), a_lo, a_hi), 0, 1))
                size = float(max(np.clip(_curve_at(_lerp(s0, s1, f[2]), u), s_lo, s_hi), 0.0))
                if pf & 0x100:  # primitiveflags 0x100: a cor já sai multiplicada pelo alfa (0x428d81)
                    col = col * alpha
                if ty == "screenflash":
                    flash = np.append(col, alpha)
                    continue
                faded = alpha <= 0.003 and not (pr.blend == "additive" and not pf & 0x100)  # aditivo puro ignora alfa
                if ty != "particlecloud" and (faded or (size <= 0.01 and ty != "cylinder")):
                    continue
                fr = rv[21:25]
                ang = float(_curve_at(_lerp(r0c, r1c, fr[0]), u))           # giro (radianos) ao longo da vida
                rax = ra0 + (ra1 - ra0) * fr[1]
                if pf2 & PF2_ROTAXIS_RANDOM:
                    rax = _rand_dir(r)
                elif sf & SF_ROTAXIS_WORLD or pf2 & PF2_ROTAXIS_WORLD:
                    rax = loc(rax, True)
                rrad = float(_curve_at(_lerp(rr0, rr1, fr[2]), u))
                oax = oa0 + (oa1 - oa0) * fr[3]
                if pf2 & PF2_ORIENT_RANDOM:
                    oax = _rand_dir(r)
                elif pf2 & PF2_ORIENT_WORLD:
                    oax = loc(oax, True)
                local = at(tau)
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
                    end_local = _end2(pr, r, tau, loc, sf, follow, sax)
                    if inst.path is not None:  # raio: a linha vai do osso até o fim do raio
                        A, B = inst.path
                        seg = 18
                        chaos = (_floats(pr.p.get("chaos", "0")) or [0])[0]
                        for j in range(seg + 1):
                            q = A + (B - A) * (j / seg)
                            if chaos and 0 < j < seg:
                                q = q + (r.random(3) - 0.5) * chaos * 2
                            pts.append(q)
                    else:
                        seg = 16 if ty == "lightning" else 10
                        chaos = (_floats(pr.p.get("chaos", "0")) or [0])[0]
                        for j in range(seg + 1):
                            q = local + (end_local - local) * (j / seg)
                            if chaos and 0 < j < seg:
                                q = q + (r.random(3) - 0.5) * chaos * 2
                            pts.append(_xf(q, Wp))
                    if ribbons:  # tira contínua com a textura esticada do começo ao fim
                        out.append(ribbon(pts, max(size, 1.5), col, alpha, tex, pr.blend))
                        continue
                    size = max(size * 0.6, 1.5)
                elif ty == "cylinder":
                    out += _cylinder(pr, r, u, tau, local, size, ang, rax, Wp, col, alpha, proj, loc, sf, follow)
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
                    out.append(Particle(q.mean(0), size, col, alpha, tex, pr.blend, 0.0, q, _QUAD_UV + _scroll(pr, r, tau)))
                    continue
                elif ty == "particlecloud":
                    out += _cloud(pr, sf, pf2, rv, tau, life, org, loc, Wp, tex, sc, mc, ec, al0, al1, s0, s1, r0c, r1c,
                                  (a_lo, a_hi), (s_lo, s_hi), cfg)
                    continue
                elif ty == "light":
                    rr = max(abs(pr.pair("radius", (40, 40))[0]), size)
                    pts.append(_xf(local, Wp))
                    size = rr
                    alpha *= 0.35
                else:  # sprite, quad, spark, floorcrack... (e orientedsprite sem eixo)
                    pts.append(_xf(local, Wp))
                spin = ang if ty in ("sprite", "orientedsprite", "quad", "spark", "floorcrack") else 0.0
                for q in pts:
                    out.append(Particle(q, size, col, alpha, tex, pr.blend, spin))
        if sf & SF_FLOOR:  # gruda no chão: a peça fica na altura do piso (um pouco acima, para não sumir nele)
            for p in out[p_first:]:
                _shift_z(p, FLOOR_Z + 0.5 - float(p.pos[2]))
    out.extend(kids)
    return out, shake, flash


def _cloud(pr, sf, pf2, rv, tau, life, org, loc, Wp, tex, sc, mc, ec, al0, al1, s0, s1, r0c, r1c, aclip, sclip,
           cfg):
    """ParticleCloud (igParticle do Alchemy, 0x655000..0x658000). A nuvem não anda: ela solta numsegments
    partículas menores (padrão 40) do ponto de origem. Cada uma sorteia a própria velocity/acceleration dentro da
    caixa mín..máx (por componente), e as curvas e cores também por componente.
    Vida de cada uma: com primitiveflags2 0x2000000 é ptravel e os nascimentos se espalham por pspawn
    (por igual se spawnflags 0x40000000, senão sorteados); sem ele é pLife, sorteado ao longo da vida."""
    out = []
    nsub = int((_floats(pr.p.get("numsegments", "0")) or [0])[0]) or 40
    nsub = max(1, min(nsub, cfg.get("cloud_sub", 24)))
    v0, v1 = pr.box("velocity")
    a0, a1 = pr.box("acceleration")
    rad0, rad1 = pr.pair("radius", (0, 0))
    g0, g1 = pr.pair("gravity", (0, 0))
    if pf2 & 0x2000000:
        sl0, sl1 = pr.pair("ptravel", (0, 0))
        sp0, sp1 = pr.pair("pspawn", (0, 0))
        sub = sl0 + rv[29] * (sl1 - sl0)
        win = max(sp0 + rv[30] * (sp1 - sp0), 0.0)
        even = bool(sf & 0x40000000)
    else:
        sub = (_floats(pr.p.get("plife", "0")) or [0])[0]
        win = life
        even = not sf & 0x40000000
    sub = life * 0.5 if sub <= 0 else min(sub, life)
    win = min(win, max(life - sub, 0.0))
    rs = np.random.default_rng(int(rv[31] * 0xFFFFFFF))
    for j in range(nsub):
        rj = rs.random(24)
        b0 = (j / nsub if even else rj[0]) * win
        aj = tau - b0
        if aj < 0 or aj > sub:
            continue
        uj = aj / sub
        vel = loc(v0 + (v1 - v0) * rj[1:4], sf & 0x2)
        acc = loc(a0 + (a1 - a0) * rj[4:7], sf & 0x4) + np.array([0.0, 0.0, g0 + (g1 - g0) * rj[7]])
        q = org + vel * aj + 0.5 * acc * aj * aj
        if rad1 or rad0:
            th, ph = rj[8] * 2 * math.pi, rj[9] * math.pi
            q = q + np.array([math.sin(ph) * math.cos(th), math.sin(ph) * math.sin(th), math.cos(ph)]) * (
                rad0 + rj[10] * (rad1 - rad0))
        cf = rj[11:14]
        col = np.clip(_curve_at(_color_curve(_lerp(sc[0], sc[1], cf), _lerp(mc[0], mc[1], cf),
                                             _lerp(ec[0], ec[1], cf)), uj), 0, 1)
        al = float(np.clip(np.clip(_curve_at(al0 + (al1 - al0) * rj[14:17], uj), *aclip), 0, 1))
        sz = float(max(np.clip(_curve_at(s0 + (s1 - s0) * rj[17:20], uj), *sclip), 0.0))
        if al <= 0.003 or sz <= 0.01:
            continue
        spin = float(_curve_at(r0c + (r1c - r0c) * rj[20:23], uj))
        out.append(Particle(_xf(q, Wp), sz, col, al, tex, pr.blend, spin))
    return out


def _shift_z(p, dz):
    off = np.array([0.0, 0.0, dz])
    p.pos = np.asarray(p.pos, np.float64) + off
    if p.quad is not None:
        p.quad = p.quad + off
    if p.strip is not None:
        pts, al = p.strip
        p.strip = (np.asarray(pts, np.float64) + off, al)


def _end2(pr, rng, tau, loc=None, sf=0, follow=True, ax=None):
    """Segundo ponto (linhas, cilindros): origin2 com velocity2, acceleration2, gravity2 e drag2
    (eixos do osso ou do mundo conforme spawnflags 0x100 / 0x200 / 0x400)."""
    p2a, p2b = pr.box("origin2")
    v2a, v2b = pr.box("velocity2")
    c2a, c2b = pr.box("acceleration2")
    g2 = pr.pair("gravity2", (0, 0))
    d2 = pr.pair("drag2", (0, 0))
    f = rng.random(5)
    o2 = p2a + (p2b - p2a) * f[0]
    v2 = v2a + (v2b - v2a) * f[1]
    a2 = c2a + (c2b - c2a) * f[2]
    gv = np.array([0.0, 0.0, _lerp(g2[0], g2[1], f[3])])
    if loc is not None:
        o2, v2, a2 = loc(o2, sf & SF_ORG2_WORLD), loc(v2, sf & SF_VEL2_WORLD), loc(a2, sf & SF_ACC2_WORLD)
    if ax is not None:  # spawnflags 0x40: o segundo ponto também usa os eixos da forma (sai para fora)
        v2, a2 = v2 @ ax, a2 @ ax
        if not follow:
            gv = loc(gv, True)
    return _motion(o2, v2, a2 + gv, max(_lerp(d2[0], d2[1], f[4]), 0.0), tau)


def _scroll(pr, rng, tau):
    """Deslocamento da textura (uvscroll = velocidade u, v por segundo; mín e máx)."""
    a, b = pr.box("uvscroll")
    if not (np.any(a) or np.any(b)):
        return np.zeros(2)
    sp = a + (b - a) * rng.random()
    return np.array([sp[0], sp[1]]) * tau


def _cylinder(pr, rng, u, tau, local, size, ang, rax, W, col, alpha, proj, loc=None, sf=0, follow=True):
    """Anel / cone / tubo: círculo 1 no origin (raio = size) ligado ao círculo 2 no origin2 (raio = size2),
    só entre startarc e endarc (radianos, curvas como size). A textura dá a volta (uvscale vezes) e vai de
    um círculo ao outro."""
    f = rng.random(6)
    c1 = local
    c2 = _end2(pr, rng, tau, loc, sf, follow)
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
    if np.linalg.norm(axis) < 1e-2:  # os dois círculos no mesmo ponto: anel achatado no chão
        axis = np.array([0.0, 0.0, 1.0])
    axis = axis / np.linalg.norm(axis)
    # base do anel como no jogo (0x425808 / 0x431110): referência R = eixo Y do emissor (ou -X se o eixo do
    # cilindro estiver quase em Y); e1 = R × eixo, e2 = eixo × e1; ponto = cos(a)·e1 + sin(a)·e2
    ref = np.array([-1.0, 0.0, 0.0]) if abs(axis[1]) > 0.85 else np.array([0.0, 1.0, 0.0])
    e1 = np.cross(ref, axis)
    e2 = np.cross(axis, e1)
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


def _flip_y(M):
    M = np.array(M, np.float64, copy=True)
    M[1, :3] = -M[1, :3]
    return M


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
    base = buf.copy() if parts else None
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
            reg = buf[ya:yb, xa:xb]
            reg[:] = _blend(reg, s, p)
    if base is not None:
        buf = _bloom(buf, base)
    if flash is not None:
        buf = buf * (1 - flash[3] * 0.5) + flash[:3] * flash[3] * 0.5
    out = Image.fromarray((np.clip(buf, 0, 1) * 255).astype(np.uint8))
    if shake > 0.01:
        dx = int(math.sin(shake * 97) * 6 * min(shake, 2))
        dy = int(math.cos(shake * 71) * 4 * min(shake, 2))
        out = Image.fromarray(np.roll(np.roll(np.asarray(out), dy, 0), dx, 1))
    return out


def _bloom(buf, base):
    """Brilho do jogo (shaders downsample → sepgauss → add2tex): a luz dos efeitos é reduzida a 1/4, desfocada
    e somada de volta como 'screen' (out = cena + brilho·(1 − max(cena)))."""
    from PIL import ImageFilter
    glow = np.clip(buf - base, 0, 1)
    if glow.max() < 0.02:
        return buf
    H, W_ = glow.shape[:2]
    sm = Image.fromarray((glow * 255).astype(np.uint8)).resize((max(W_ // 4, 1), max(H // 4, 1)), Image.BILINEAR)
    sm = sm.filter(ImageFilter.GaussianBlur(2.5))
    g = np.asarray(sm.resize((W_, H), Image.BILINEAR), np.float64) / 255.0
    return np.clip(buf + g * (1 - buf.max(2, keepdims=True)) * 1.6, 0, 1)


def _blend(dst, tex, p):
    """Mistura como o jogo (0x654bf0). Pixel = textura × cor do vértice (shader particle/cheap):
    alpha = SRC_ALPHA, 1−SRC_ALPHA · additive = ONE, ONE (o alfa não entra) · alphaadditive = SRC_ALPHA, ONE
    · subtractive = ZERO, 1−SRC_COLOR (escurece) · source = ONE, ZERO."""
    rgb = tex[..., :3] * p.rgb
    a = tex[..., 3:4] * p.a
    b = p.blend
    if b == "additive":
        out = dst + rgb
    elif b == "alphaadditive":
        out = dst + rgb * a
    elif b == "subtractive":
        out = dst * (1 - rgb)
    elif b == "source":
        out = np.broadcast_to(rgb, dst.shape)
    else:
        out = dst * (1 - a) + rgb * a
    return np.clip(out, 0, 1)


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
        py, px_ = iy_ + y0, ix_ + x0
        buf[py, px_] = _blend(buf[py, px_], smp, p)
