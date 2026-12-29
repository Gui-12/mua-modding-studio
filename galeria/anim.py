"""Animação de skins (pré-visualização): esqueleto + pesos da skin + animações do conjunto .igb.

  Skeleton.load(dados da skin)       ossos (nome, pai, índice da matriz de blend), translações e binds inversos
  AnimSet.load(dados do conjunto)    animações (nome, duração) com as trilhas; Enbaya é decodificado (enbaya.py)
  pose(skel, anim, t) -> matrizes    matriz de cada índice de blend no tempo t (convenção do Alchemy: v' = v @ M)
  skin_mesh(...)                     posições deformadas de uma malha

Só leitura; nada aqui grava arquivo.
"""
from __future__ import annotations

import re
import struct

import numpy as np

from . import enbaya
from .igb import Reader, IgbError, need


# ------------------------------------------------------------------ matemática
def quat_matrix(q) -> np.ndarray:
    """Quaternion (x, y, z, w) -> matriz 3x3 para vetores-linha (v @ M)."""
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)],
        [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)],
        [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)],
    ])


def slerp(a, b, t):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    d = float(np.dot(a, b))
    if d < 0:
        b, d = -b, -d
    if d > 0.9995:
        r = a + (b - a) * t
    else:
        th = np.arccos(min(d, 1.0))
        r = (np.sin((1 - t) * th) * a + np.sin(t * th) * b) / np.sin(th)
    return r / max(np.linalg.norm(r), 1e-12)


def _mat(q, t) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = quat_matrix(q).T  # convenção das animações do Alchemy (conferida contra as matrizes de bind)
    m[3, :3] = t
    return m


# ------------------------------------------------------------------ esqueleto
class Skeleton:
    def __init__(self):
        self.name = ""
        self.bones: list[tuple[str, int, int]] = []   # (nome, pai, índice de blend)
        self.trans = np.zeros((0, 3))
        self.inv = np.zeros((0, 4, 4))
        self.bind_local: list[np.ndarray] = []

    @staticmethod
    def from_reader(r: Reader, rec=None) -> "Skeleton":
        s = r.shift
        sk = rec or next(iter(r.of_type("igSkeleton")), None)
        need(sk is not None, "A skin não tem esqueleto (não é animável).")
        out = Skeleton()
        out.name = r.node_name(sk)
        infos = r.list_(r.ref(r.f(sk, 4 + s)))
        n = len(infos)
        tm = r.mem(r.f(sk, 3 + s))
        out.trans = np.frombuffer(r.b, "<f4", n * 3, tm.start).reshape(n, 3).astype(float)
        out.trans[~(np.abs(out.trans) < 1e6).all(1)] = 0.0   # a raiz sem nome de muitas skins vem com lixo de memória (0xCDCDCDCD)
        jc = r.f(sk, 6 + s)
        im = r.ref(r.f(sk, 5 + s))
        out.inv = np.frombuffer(r.b, "<f4", jc * 16, im.start).reshape(jc, 4, 4).astype(float) if (jc and im is not None) \
            else np.zeros((0, 4, 4))
        out.bones = [(r.node_name(b), r.f(b, 3 + s), r.f(b, 4 + s)) for b in infos]
        # rotação local de bind (vem das matrizes de bind) para ossos sem trilha na animação
        world = [None] * n
        out.bind_local = [np.eye(4)] * n
        for i, (nm, par, bm) in enumerate(out.bones):  # pais vêm antes dos filhos
            pw = world[par] if 0 <= par < n else np.eye(4)
            if 0 <= bm < len(out.inv):
                world[i] = np.linalg.inv(out.inv[bm])
                out.bind_local[i] = world[i] @ np.linalg.inv(pw)
            else:  # osso sem matriz de bind: só a translação
                m = np.eye(4)
                m[3, :3] = out.trans[i]
                out.bind_local[i] = m
                world[i] = m @ pw
        return out


# ------------------------------------------------------------------ animações
class Track:
    __slots__ = ("name", "kind", "frames", "rate", "times", "quats", "trans", "const_q", "const_t", "tid", "moves")

    def sample(self, t: float):
        """(quaternion xyzw ou None, translação ou None) no tempo t (segundos)."""
        if self.kind == "enbaya":
            fr = self.frames
            x = max(0.0, t * self.rate)
            i = min(int(x), len(fr) - 1)
            j = min(i + 1, len(fr) - 1)
            f = min(max(x - i, 0.0), 1.0)
            a, b = fr[i, self.tid], fr[j, self.tid]
            return slerp(a[:4], b[:4], f), (a[4:] + (b[4:] - a[4:]) * f) if self.moves else None
        if self.kind == "seq":
            ts = self.times
            if not len(ts):
                return None, None
            i = int(np.searchsorted(ts, t, side="right")) - 1
            i = min(max(i, 0), len(ts) - 1)
            j = min(i + 1, len(ts) - 1)
            f = 0.0 if j == i or ts[j] == ts[i] else min(max((t - ts[i]) / (ts[j] - ts[i]), 0.0), 1.0)
            q = slerp(self.quats[i], self.quats[j], f) if self.quats is not None else None
            v = (self.trans[i] + (self.trans[j] - self.trans[i]) * f) if self.trans is not None else None
            return q, v
        q = self.const_q if self.const_q is not None and np.linalg.norm(self.const_q) > 0.5 else None
        return q, None


class Animation:
    def __init__(self, name, duration):
        self.name, self.duration = name, duration
        self.tracks: dict[str, Track] = {}


def _string_slot(rec):
    return next((k for k, f in sorted(rec.type.fields.items()) if f.kind == "igStringMetaField"), None)


def _refs_of(r: Reader, rec, type_name):
    for k, f in sorted(rec.type.fields.items()):
        if f.kind == "igObjectRefMetaField":
            x = r.ref(r.f(rec, k))
            if x is not None and r.is_(x, type_name):
                yield x


def _list_floats(r: Reader, lst, comps):
    s = r.shift
    n = r.f(lst, 2 + s)
    if n <= 0:
        return np.zeros((0, comps))
    m = r.mem(r.f(lst, 4 + s))
    return np.frombuffer(r.b, "<f4", n * comps, m.start).reshape(n, comps).astype(float)


def load_animations(data: bytes) -> dict[str, Animation]:
    r = Reader(data)
    s = r.shift
    cache: dict[int, dict] = {}
    out: dict[str, Animation] = {}
    listed: set[int] = set()   # só as que estão numa igAnimationList (cópias soltas, de edições antigas, ficam de fora)
    for L in r.of_type("igAnimationList"):
        try:
            listed.update(x.id for x in r.list_(L))
        except IgbError:
            pass
    for a in r.of_type("igAnimation"):
        if listed and a.id not in listed:
            continue
        name = r.node_name(a)
        longs = [struct.unpack_from("<q", r.b, r.pos(a, k, 8))[0] for k, f in sorted(a.type.fields.items())
                 if f.kind == "igLongMetaField"]
        dur = (longs[-1] if longs else 0) / 1e9
        anim = Animation(name, max(dur, 0.0))
        tl = next(_refs_of(r, a, "igAnimationTrackList"), None)
        for t in (r.list_(tl) if tl is not None else []):
            tr = Track()
            tr.name = r.node_name(t)
            tr.kind = "const"
            tr.frames = tr.times = tr.quats = tr.trans = None
            tr.rate = 30
            tr.tid = 0
            tr.moves = False
            try:
                tr.const_q = np.frombuffer(r.b, "<f4", 4, r.pos(t, 4 + s, 16)).astype(float)
                tr.const_t = np.frombuffer(r.b, "<f4", 3, r.pos(t, 5 + s, 12)).astype(float)
            except IgbError:
                tr.const_q = tr.const_t = None
            src = r.ref(r.f(t, 3 + s))
            try:
                if src is not None and r.is_(src, "igEnbayaTransformSource"):
                    tid = r.f(src, 2)
                    es = r.ref(r.f(src, 3))
                    if es.id not in cache:
                        slot = next(k for k, f in es.type.fields.items() if f.kind == "igMemoryRefMetaField")
                        m = r.mem(r.f(es, slot))
                        cache[es.id] = enbaya.decode(r.b[m.start:m.end])
                    d = cache[es.id]
                    if 0 <= tid < d["tracks"]:
                        tr.kind, tr.frames, tr.rate, tr.tid = "enbaya", d["frames"], d["rate"], tid
                        # translação toda zero = a trilha não mexe na posição (vale a do esqueleto)
                        tr.moves = bool(np.any(np.abs(d["frames"][:, tid, 4:]) > 1e-6))
                elif src is not None and r.is_(src, "igTransformSequence"):
                    times = next(_refs_of(r, src, "igLongList"), None)
                    quats = next(_refs_of(r, src, "igQuaternionfList"), None)
                    vecs = list(_refs_of(r, src, "igVec3fList"))
                    if times is not None:
                        n = r.f(times, 2 + s)
                        m = r.mem(r.f(times, 4 + s))
                        tr.times = np.frombuffer(r.b, "<i8", n, m.start).astype(float) / 1e9
                        tr.quats = _list_floats(r, quats, 4) if quats is not None else None
                        tv = _list_floats(r, vecs[0], 3) if vecs else None
                        tr.trans = tv if tv is not None and len(tv) == n and np.any(np.abs(tv) > 1e-6) else None
                        if tr.quats is not None and len(tr.quats) != n:
                            tr.quats = None
                        tr.kind = "seq"
            except (IgbError, enbaya.EnbayaError, StopIteration):
                pass
            anim.tracks[tr.name] = tr
        out[name] = anim
    return out


# ------------------------------------------------------------------ pose e skin
_MX = np.diag([-1.0, 1.0, 1.0, 1.0])  # espelho esquerda/direita (na pose de repouso o corpo olha para -Y: o lado é X)


def mirror_map(skel: Skeleton) -> list[int]:
    """Para cada osso, o do outro lado (Bip01 L Hand <-> Bip01 R Hand); os do meio apontam para si mesmos."""
    import re
    if getattr(skel, "_mirror", None) is not None:
        return skel._mirror
    idx = {nm.lower(): i for i, (nm, par, bm) in enumerate(skel.bones)}
    swap = {"l": "r", "r": "l", "left": "right", "right": "left"}

    def other(nm):
        return re.sub(r"(?i)(?<![a-z0-9])(l|r|left|right)(?![a-z0-9])", lambda m: swap[m.group(1).lower()], nm)
    skel._mirror = [idx.get(other(nm).lower(), i) for i, (nm, par, bm) in enumerate(skel.bones)]
    return skel._mirror


def body_axes(skel: Skeleton) -> tuple[np.ndarray, np.ndarray]:
    """(lado esquerdo, frente) do corpo na pose de repouso, pelos pares de ossos L/R (cada skin pode estar virada
    para um lado diferente). Vetores unitários no plano do chão."""
    if getattr(skel, "_axes", None) is not None:
        return skel._axes
    mm = mirror_map(skel)
    pos = {}
    for i, (nm, par, bm) in enumerate(skel.bones):
        if 0 <= bm < len(skel.inv):
            pos[i] = np.linalg.inv(skel.inv[bm])[3, :3]
    lat = np.zeros(3)
    for i, (nm, par, bm) in enumerate(skel.bones):
        j = mm[i]
        if j != i and i in pos and j in pos and re.search(r"(?i)(?<![a-z0-9])(l|left)(?![a-z0-9])", nm):
            lat += pos[i] - pos[j]
    lat[2] = 0.0
    if np.linalg.norm(lat) < 1e-6:
        lat = np.array([1.0, 0.0, 0.0])
    lat /= np.linalg.norm(lat)
    fwd = np.cross(lat, [0.0, 0.0, 1.0])
    skel._axes = (lat, fwd / max(np.linalg.norm(fwd), 1e-9))
    return skel._axes


def mirror_matrix(skel: Skeleton) -> np.ndarray:
    lat = body_axes(skel)[0]
    m = np.eye(4)
    m[:3, :3] -= 2.0 * np.outer(lat, lat)   # reflexão pelo plano do meio do corpo
    return m


def pose(skel: Skeleton, anim: Animation | None, t: float, use_trans: bool = True, lock_root: bool = False,
         mirror: bool = False, lock_z: bool = False, freeze: dict | None = None) -> np.ndarray:
    """Matrizes de blend (uma por índice de blend do esqueleto) no tempo t.
    lock_root: o osso raiz que anda (ex.: Bip01) fica parado no chão (x, y), só sobe e desce.
    freeze: {osso: 'pos' | 'rot' | 'both'}: o osso fica na pose de repouso (posição, giro ou os dois).
    lock_z: com lock_root, a raiz também não sobe nem desce (fica na altura de repouso).
    mirror: a animação espelhada (o que o lado direito faz, o esquerdo faz, e vice-versa)."""
    n = len(skel.bones)
    world = [None] * n
    animated = set()
    for i, (nm, par, bm) in enumerate(skel.bones):
        tr = anim.tracks.get(nm) if anim is not None else None
        q = v = None
        if tr is not None:
            q, v = tr.sample(t)
            animated.add(i)
            fz = freeze.get(nm) if freeze else None
            if fz in ("rot", "both"):
                q = None
                if v is None:
                    v = skel.trans[i]
            if fz in ("pos", "both"):
                v = None
            if fz == "both":
                q = v = None
        if lock_root and v is not None and par not in animated:
            v = np.array([skel.trans[i][0], skel.trans[i][1], skel.trans[i][2] if lock_z else v[2]])
        if q is None:
            local = skel.bind_local[i].copy()
            if v is not None and use_trans:
                local[3, :3] = v
        else:
            local = _mat(q, v if (v is not None and use_trans) else skel.trans[i])
        pw = world[par] if 0 <= par < n else np.eye(4)
        world[i] = local @ pw
    mats = np.tile(np.eye(4), (max(len(skel.inv), 1), 1, 1))
    for i, (nm, par, bm) in enumerate(skel.bones):
        if 0 <= bm < len(skel.inv):
            mats[bm] = skel.inv[bm] @ world[i]
    if mirror and anim is not None:
        mm = mirror_map(skel)
        MX = mirror_matrix(skel)
        skin = [None] * n  # deformação de cada osso (bind -> pose): a do osso do outro lado, refletida
        bind = [None] * n
        for i, (nm, par, bm) in enumerate(skel.bones):
            bind[i] = np.linalg.inv(skel.inv[bm]) if 0 <= bm < len(skel.inv) else None
        for i in range(n):
            j = mm[i]
            if bind[j] is not None:
                skin[i] = MX @ (np.linalg.inv(bind[j]) @ world[j]) @ MX
        mats = np.tile(np.eye(4), (max(len(skel.inv), 1), 1, 1))
        new_world = list(world)
        for i, (nm, par, bm) in enumerate(skel.bones):
            if skin[i] is None:
                continue
            if 0 <= bm < len(skel.inv):
                mats[bm] = skin[i]
            if bind[i] is not None:
                new_world[i] = bind[i] @ skin[i]
        world = new_world
    ex = getattr(skel, "extra_rot", None)
    if ex:
        world = _apply_extra(skel, world, ex, mats)
    skel.last_world = world  # matrizes de mundo de cada osso no último quadro (para prender efeitos)
    return mats


def _apply_extra(skel: Skeleton, world: list, ex: dict, mats: np.ndarray) -> list:
    """Giro extra por osso (skel.extra_rot = {nome: matriz 3x3 no espaço do osso}), por cima da animação:
    o osso gira na própria junta e os filhos acompanham. Atualiza mats no lugar."""
    n = len(world)
    new = list(world)
    eye = np.eye(4)
    for i, (nm, par, bm) in enumerate(skel.bones):
        R = ex.get(nm)
        pw_old = world[par] if 0 <= par < n else eye
        pw_new = new[par] if 0 <= par < n else eye
        if R is None and pw_new is pw_old:
            continue
        local = world[i] @ np.linalg.inv(pw_old)
        if R is not None:
            M = np.eye(4)
            M[:3, :3] = np.asarray(R, float).reshape(3, 3)
            local = M @ local
        new[i] = local @ pw_new
        if 0 <= bm < len(mats):
            mats[bm] = mats[bm] @ np.linalg.inv(world[i]) @ new[i]
    return new


def bone_world(skel: Skeleton, name: str) -> np.ndarray | None:
    """Matriz de mundo do osso (pelo nome, sem diferenciar maiúsculas) no último pose() calculado."""
    world = getattr(skel, "last_world", None)
    if world is None:
        return None
    idx = getattr(skel, "_by_name", None)
    if idx is None:
        idx = skel._by_name = {}
        for i, (nm, par, bm) in enumerate(skel.bones):
            idx.setdefault(nm.lower(), i)
    i = idx.get((name or "").strip().lower())
    return None if i is None else world[i]


def skin_positions(pos: np.ndarray, weights: np.ndarray, idx: np.ndarray, palette: np.ndarray, mats: np.ndarray) -> np.ndarray:
    """Deforma posições: soma dos pesos x (v @ matriz do osso). idx são índices locais na paleta da parte."""
    h = np.concatenate([pos, np.ones((len(pos), 1))], 1)
    out = np.zeros((len(pos), 3))
    for k in range(weights.shape[1]):
        w = weights[:, k]
        if not np.any(w):
            continue
        bm = palette[np.clip(idx[:, k], 0, len(palette) - 1)]
        bm = np.clip(bm, 0, len(mats) - 1)
        m = mats[bm]                                       # (n, 4, 4)
        out += w[:, None] * np.einsum("ni,nij->nj", h, m)[:, :3]
    return out


def posed_model(model, skel: Skeleton, mats: np.ndarray):
    """Cópia rasa do modelo com as malhas animáveis deformadas (as outras ficam como estão)."""
    import copy
    out = copy.copy(model)
    out.meshes = []
    for x in model.meshes:
        y = copy.copy(x)
        if x.weights is not None and x.palette is not None:
            y.pos = skin_positions(x.pos.astype(np.float64), x.weights, x.bidx, x.palette, mats).astype(np.float32)
        out.meshes.append(y)
    return out


def animatable(model) -> bool:
    return any(m.weights is not None and m.palette is not None for m in model.meshes)
