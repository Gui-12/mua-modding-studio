"""Editar animações: cortar, mudar a velocidade, emendar o loop, espelhar e girar o esqueleto inteiro.

O resultado é sempre "por quadros-chave" (igTransformSequence1_5: lista de tempos, rotações e posições por osso),
que é um dos dois formatos que o próprio jogo usa nos conjuntos de animação (o outro, Enbaya, só é lido).

  Edit(...)                                   o que fazer com a animação
  bake(skel, animação, edit) -> Baked         amostra quadro a quadro (precisa do esqueleto de uma skin do personagem)
  Baked.animation()                           anim.Animation para a prévia (toca igual ao que vai ser gravado)
  write(dados_do_conjunto, original, novo_nome, baked, substituir) -> dados novos do conjunto (.igb)
  write_mannequin(dados_da_skin, baked, ...) -> skin com a animação dentro (manequim animado)
"""
from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field

import numpy as np

from . import anim, chao
from .igb import Reader, IgbError, need, align
from .igbwrite import Appender, _rename


@dataclass
class Edit:
    start: float = 0.0        # segundos na animação original
    end: float | None = None  # None = até o fim
    speed: float = 1.0        # 2 = duas vezes mais rápida
    mirror: bool = False      # o lado direito faz o que o esquerdo fazia
    yaw: float = 0.0          # graus: gira o esqueleto inteiro em volta do eixo vertical (a raiz junto)
    loop_blend: float = 0.0   # segundos no fim que se misturam com o começo (o loop não dá tranco)
    lock_root: bool = False   # a raiz que anda fica parada no lugar (x, y), como 'Parado no lugar' da prévia
    lock_z: bool = False      # junto com lock_root: a raiz também não sobe nem desce
    frozen: dict = field(default_factory=dict)   # {osso: 'pos' | 'rot' | 'both'}: fica na pose de repouso
    fps: float = 30.0


class Baked:
    """Animação pronta: tempos (s) e, por trilha, rotações (n,4 xyzw) e posições (n,3 ou None)."""

    def __init__(self, name, times, tracks, order):
        self.name = name
        self.times = times
        self.tracks = tracks      # nome -> (quats, trans|None)
        self.order = order        # nomes das trilhas da original, na ordem

    @property
    def duration(self) -> float:
        return float(self.times[-1]) if len(self.times) else 0.0

    def animation(self) -> anim.Animation:
        a = anim.Animation(self.name, self.duration)
        for nm, (q, v) in self.tracks.items():
            tr = anim.Track()
            tr.name, tr.kind = nm, "seq"
            tr.frames = None
            tr.rate, tr.tid, tr.moves = 30, 0, v is not None
            tr.times, tr.quats, tr.trans = self.times, q, v
            tr.const_q = tr.const_t = None
            a.tracks[nm] = tr
        return a


# ------------------------------------------------------------------ matemática
def _quat(m3: np.ndarray) -> np.ndarray:
    """Matriz de rotação (a 'local' do esqueleto, convenção de anim._mat) -> quaternion xyzw."""
    u, _, vt = np.linalg.svd(m3)  # tira escala/ruído (e o espelho, se sobrar algum)
    R = u @ vt
    if np.linalg.det(R) < 0:
        u[:, -1] *= -1
        R = u @ vt
    # anim._mat põe quat_matrix(q).T na matriz local; quat_matrix(q) é R(q) transposta -> local = R(q) padrão
    tr = R[0, 0] + R[1, 1] + R[2, 2]
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        w, x, y, z = 0.25 * s, (R[2, 1] - R[1, 2]) / s, (R[0, 2] - R[2, 0]) / s, (R[1, 0] - R[0, 1]) / s
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = math.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        w, x, y, z = (R[2, 1] - R[1, 2]) / s, 0.25 * s, (R[0, 1] + R[1, 0]) / s, (R[0, 2] + R[2, 0]) / s
    elif R[1, 1] > R[2, 2]:
        s = math.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        w, x, y, z = (R[0, 2] - R[2, 0]) / s, (R[0, 1] + R[1, 0]) / s, 0.25 * s, (R[1, 2] + R[2, 1]) / s
    else:
        s = math.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        w, x, y, z = (R[1, 0] - R[0, 1]) / s, (R[0, 2] + R[2, 0]) / s, (R[1, 2] + R[2, 1]) / s, 0.25 * s
    q = np.array([x, y, z, w])
    return q / max(np.linalg.norm(q), 1e-12)


def _yaw(deg: float) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4)
    m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, s, -s, c   # v' = v @ m: gira em volta de Z
    return m


# ------------------------------------------------------------------ amostrar
def _sample(skel: anim.Skeleton, src: anim.Animation, edit: Edit, names: list[str] | None = None):
    """Quadros do trecho: (tempos, Q {osso: (n,4)}, V {osso: (n,3)}, nomes). 'names' = as trilhas a gerar (osso que
    a animação não mexe sai na pose de repouso, como o jogo tocaria)."""
    need(src is not None, "Escolha uma animação.")
    dur = max(src.duration, 0.0)
    a = min(max(edit.start, 0.0), dur)
    b = dur if edit.end is None else min(max(edit.end, a), dur)
    need(b - a > 1e-3, "O trecho escolhido está vazio (início e fim iguais).")
    speed = min(max(edit.speed, 0.05), 20.0)
    out_dur = (b - a) / speed
    n = max(2, int(round(out_dur * edit.fps)) + 1)
    times = np.linspace(0.0, out_dur, n)
    R = _yaw(edit.yaw)
    bones = skel.bones
    idx = {nm: i for i, (nm, par, bm) in enumerate(bones)}
    if names is None:
        names = [nm for nm in src.tracks if nm in idx]
        # osso girado à mão ("Mexer os ossos" do mannequin) sem trilha na animação: ganha uma, senão o giro some
        names += [nm for nm in (getattr(skel, "extra_rot", None) or {}) if nm in idx and nm not in names]
    need(names, "Nenhuma trilha da animação casa com os ossos deste esqueleto (esqueleto de outro personagem?).")
    Q = {nm: np.zeros((n, 4)) for nm in names}
    V = {nm: np.zeros((n, 3)) for nm in names}
    keep_world = getattr(skel, "last_world", None)
    try:
        for k, t in enumerate(times):
            anim.pose(skel, src, a + t * speed, use_trans=True, lock_root=edit.lock_root, mirror=edit.mirror,
                      lock_z=edit.lock_z, freeze=edit.frozen)
            W = [w @ R for w in skel.last_world]
            # cada trilha é relativa ao pai COMO ELE FICA AO TOCAR: osso sem trilha (ex.: a raiz) não gira nem
            # espelha sozinho, então quem gira é o primeiro osso com trilha
            play = [None] * len(bones)
            for i, (nm, par, bm) in enumerate(bones):
                pw = play[par] if 0 <= par < len(bones) else np.eye(4)
                if nm not in Q:
                    play[i] = skel.bind_local[i] @ pw
                    continue
                L = W[i] @ np.linalg.inv(pw)
                q = _quat(L[:3, :3])
                if k and float(np.dot(q, Q[nm][k - 1])) < 0:
                    q = -q  # mesmo hemisfério do quadro anterior (o slerp não dá a volta longa)
                Q[nm][k] = q
                V[nm][k] = L[3, :3]
                play[i] = anim._mat(q, L[3, :3]) @ pw
    finally:
        skel.last_world = keep_world
    return times, Q, V, names


def _loop_blend(Q, V, n, blend, fps):
    """Emenda do loop: os últimos quadros vão até a pose do primeiro."""
    if blend <= 1e-3:
        return
    m = min(n - 1, max(1, int(round(blend * fps))))
    for j in range(m + 1):
        k = n - 1 - m + j
        w = j / m   # 0 no começo da emenda, 1 no último quadro (= primeiro)
        w = w * w * (3 - 2 * w)
        for nm in Q:
            Q[nm][k] = anim.slerp(Q[nm][k], Q[nm][0], w)
            V[nm][k] = V[nm][k] * (1 - w) + V[nm][0] * w


def _finish(skel, srcs, times, Q, V, name, order) -> Baked:
    """Posição só nas trilhas que precisam (já tinham, se movem, ou são a raiz)."""
    bones = skel.bones
    idx = {nm: i for i, (nm, par, bm) in enumerate(bones)}
    tracks = {}
    for nm in Q:
        i = idx[nm]
        par = bones[i][1]
        had_t = False
        for src in srcs:
            orig = src.tracks.get(nm)
            if orig is not None and ((orig.kind == "enbaya" and orig.moves) or (orig.kind == "seq" and orig.trans is not None)):
                had_t = True
        moved = float(np.abs(V[nm] - skel.trans[i]).max()) > 0.01
        root = not (0 <= par < len(bones)) or bones[par][0] not in Q
        tracks[nm] = (Q[nm].astype(np.float32), V[nm].astype(np.float32) if (had_t or moved or root) else None)
    return Baked(name, times, tracks, order)


def bone_motion(skel: anim.Skeleton, a: anim.Animation, n: int = 36):
    """Posição de TODOS os ossos no mundo ao longo da animação: (tempos, P[n, ossos, 3]). Sem travas: é o movimento real."""
    times = np.linspace(0.0, max(a.duration, 1e-3), n)
    keep = getattr(skel, "last_world", None)
    P = np.zeros((n, len(skel.bones), 3))
    try:
        for k, t in enumerate(times):
            anim.pose(skel, a, float(t))
            for i, w in enumerate(skel.last_world):
                P[k, i] = w[3, :3]
    finally:
        skel.last_world = keep
    return times, P


def motion_stats(P: np.ndarray):
    """Por osso: (percurso = quanto ele se afasta do próprio ponto médio, deriva = distância entre o 1º e o último quadro)."""
    spread = np.linalg.norm(P.max(0) - P.min(0), axis=1)
    drift = np.linalg.norm(P[-1] - P[0], axis=1)
    return spread, drift


def bake(skel: anim.Skeleton, src: anim.Animation, edit: Edit, name: str | None = None) -> Baked:
    times, Q, V, names = _sample(skel, src, edit)
    _loop_blend(Q, V, len(times), edit.loop_blend, edit.fps)
    return _finish(skel, [src], times, Q, V, name or src.name, list(src.tracks))


@dataclass
class Clip:
    """Um trecho da sequência: animação (de qualquer conjunto do personagem), início/fim na original, velocidade."""
    anim: anim.Animation
    start: float = 0.0
    end: float | None = None
    speed: float = 1.0
    blend: float = 0.15       # segundos de mistura com o trecho ANTERIOR (o primeiro ignora)


def bake_sequence(skel: anim.Skeleton, clips: list[Clip], edit: Edit, name: str = "nova",
                  follow_path: bool = True) -> Baked:
    """Junta trechos numa animação só. Entre um trecho e o próximo, 'blend' segundos se misturam (o fim de um vira o
    começo do outro, sem tranco). follow_path: o personagem continua de onde o trecho anterior parou (sem pular de volta
    para o lugar de origem; a altura fica a de cada trecho). Espelho, giro, parado no lugar e emenda do loop vêm de
    'edit' e valem para tudo."""
    need(clips, "Ponha pelo menos um trecho.")
    bones = skel.bones
    idx = {nm: i for i, (nm, par, bm) in enumerate(bones)}
    names = []
    for c in clips:
        for nm in c.anim.tracks:
            if nm in idx and nm not in names:
                names.append(nm)
    need(names, "Nenhuma trilha casa com os ossos deste esqueleto.")
    # pais fixos (sem trilha) de cada osso de cima: para mexer só no chão (x, y do mundo)
    fixed = [None] * len(bones)
    for i, (nm, par, bm) in enumerate(bones):
        P = fixed[par] if 0 <= par < len(bones) and fixed[par] is not None else np.eye(4)
        fixed[i] = skel.bind_local[i] @ P
    tops = [nm for nm in names if not (0 <= bones[idx[nm]][1] < len(bones) and bones[bones[idx[nm]][1]][0] in names)]
    fps = edit.fps
    T, Qa, Va = None, None, None
    for c in clips:
        e = Edit(start=c.start, end=c.end, speed=c.speed, mirror=edit.mirror, yaw=edit.yaw, lock_root=edit.lock_root,
                 lock_z=edit.lock_z, frozen=edit.frozen, fps=fps)
        t, Q, V, _ = _sample(skel, c.anim, e, names)
        if T is None:
            T, Qa, Va = t, Q, V
            continue
        n_prev, n = len(T), len(t)
        m = min(int(round(max(c.blend, 0.0) * fps)), n_prev - 1, n - 1)
        at = n_prev - m if m > 0 else n_prev - 1   # o quadro do anterior que coincide com o começo deste
        if follow_path:
            for nm in tops:
                par = bones[idx[nm]][1]
                Rp = fixed[par][:3, :3] if 0 <= par < len(bones) else np.eye(3)
                dw = (Va[nm][at] - V[nm][0]) @ Rp
                dw[2] = 0.0
                V[nm] = V[nm] + dw @ np.linalg.inv(Rp)
        for nm in names:   # mesmo hemisfério do trecho anterior
            if float(np.dot(Q[nm][0], Qa[nm][at])) < 0:
                Q[nm] = -Q[nm]
        for j in range(m):   # mistura: o fim do anterior vira o começo deste
            w = (j + 1) / (m + 1)
            w = w * w * (3 - 2 * w)
            k = n_prev - m + j
            for nm in names:
                Q[nm][j] = anim.slerp(Qa[nm][k], Q[nm][j], w)
                V[nm][j] = Va[nm][k] * (1 - w) + V[nm][j] * w
        keep = n_prev - m
        T = np.arange(keep + n) / fps   # um quadro a cada 1/fps, sem buracos
        for nm in names:
            Qa[nm] = np.concatenate([Qa[nm][:keep], Q[nm]])
            Va[nm] = np.concatenate([Va[nm][:keep], V[nm]])
        if m == 0:   # sem mistura: o último do anterior e o primeiro deste são o mesmo instante; tira o repetido
            T = T[:-1]
            for nm in names:
                Qa[nm] = np.delete(Qa[nm], keep, 0)
                Va[nm] = np.delete(Va[nm], keep, 0)
    _loop_blend(Qa, Va, len(T), edit.loop_blend, fps)
    return _finish(skel, [c.anim for c in clips], T, Qa, Va, name, names)


# ------------------------------------------------------------------ gravar
def _ref_slots(rec, r: Reader, type_name: str):
    for k, f in sorted(rec.type.fields.items()):
        if f.kind == "igObjectRefMetaField":
            x = r.ref(r.f(rec, k))
            if x is not None and r.is_(x, type_name):
                yield k, x


def _long_slots(rec):
    return [k for k, f in sorted(rec.type.fields.items()) if f.kind == "igLongMetaField"]


class _Seq:
    """Modelos para clonar: uma sequência com posição e uma sem, e as listas delas."""

    def __init__(self, r: Reader):
        s = r.shift
        self.with_t = self.no_t = None
        for q in r.of_type("igTransformSequence1_5"):
            has_t, has_q = r.f(q, 2 + s) >= 0, r.f(q, 3 + s) >= 0
            if not has_q or r.f(q, 4 + s) >= 0 or r.f(q, 11 + s) < 0:
                continue
            if has_t and self.with_t is None:
                self.with_t = q
            elif not has_t and self.no_t is None:
                self.no_t = q
            if self.with_t is not None and self.no_t is not None:
                break
        need(self.with_t is not None or self.no_t is not None,
             "Este arquivo não tem nenhuma animação por quadros-chave para servir de modelo.")
        base = self.with_t if self.with_t is not None else self.no_t
        self.times = r.ref(r.f(base, 11 + s))
        self.quats = r.ref(r.f(base, 3 + s))
        self.vecs = r.ref(r.f(self.with_t, 2 + s)) if self.with_t is not None else None
        if self.vecs is None:  # sem modelo de posição: qualquer igVec3fList serve
            self.vecs = next(iter(r.of_type("igVec3fList")), None)
        self.vec_slot_ok = self.with_t is not None


def _add_seq(app: Appender, T: _Seq, times_ns, q, v, dur_ns, src: Reader | None = None, mode: int | None = None) -> int:
    """Sequência nova clonada dos modelos T. src = o IGB de onde vieram os modelos, quando não é este (manequim)."""
    r = src or app.r
    s = r.shift
    n = len(times_ns)

    def emit(tmpl, body):
        return app.clone_obj_bytes(tmpl, body) if src is None else app.add_foreign_bytes(src, tmpl, body)

    def lst(tmpl, payload):
        m = r.f(tmpl, 4 + s)
        mem = app.add_mem(m, payload) if src is None else app.add_mem_like(src, m, payload)
        body = bytearray(r.b[tmpl.start:tmpl.end])
        for slot, val in ((2 + s, n), (3 + s, n), (4 + s, mem)):
            o = r.pos(tmpl, slot) - tmpl.start
            body[o:o + 4] = struct.pack("<i", val)
        return emit(tmpl, bytes(body))
    lt = lst(T.times, np.asarray(times_ns, "<i8").tobytes())
    lq = lst(T.quats, np.asarray(q, "<f4").tobytes())
    tmpl = T.with_t if (v is not None and T.with_t is not None) else (T.no_t if T.no_t is not None else T.with_t)
    lv = -1
    if v is not None:
        need(T.vecs is not None, "Sem modelo de lista de posições.")
        lv = lst(T.vecs, np.asarray(v, "<f4").tobytes())
    body = bytearray(r.b[tmpl.start:tmpl.end])
    for slot, val in ((2 + s, lv), (3 + s, lq), (11 + s, lt)):
        o = r.pos(tmpl, slot) - tmpl.start
        body[o:o + 4] = struct.pack("<i", val)
    # componentes presentes (1 = posição, 2 = rotação) e duração
    o = r.pos(tmpl, 15 + s, 1) - tmpl.start
    body[o] = (body[o] & ~3) | 2 | (1 if lv >= 0 else 0)
    if mode is not None:   # 3 = o dos manequins do jogo
        o = r.pos(tmpl, 8 + s) - tmpl.start
        body[o:o + 4] = struct.pack("<i", mode)
    ls = _long_slots(tmpl)
    if len(ls) >= 2:
        o = r.pos(tmpl, ls[0], 8) - tmpl.start
        body[o:o + 8] = struct.pack("<q", 0)
        o = r.pos(tmpl, ls[1], 8) - tmpl.start
        body[o:o + 8] = struct.pack("<q", int(dur_ns))
    return emit(tmpl, bytes(body))


def _bitmask_slot(r: Reader):
    """(campo do igAnimation que aponta para o igBitMask, um igBitMask de modelo) ou (None, None)."""
    for a in r.of_type("igAnimation"):
        for k, x in _ref_slots(a, r, "igBitMask"):
            return k, x
    return None, None


def _bits(r: Reader, bm, n: int) -> list[bool]:
    if bm is None:
        return [False] * n
    s = r.shift
    m = r.mem(r.f(bm, 4 + s))
    w = np.frombuffer(r.b, "<u4", (m.end - m.start) // 4, m.start)
    return [bool(w[i // 32] >> (i % 32) & 1) if i // 32 < len(w) else False for i in range(n)]


def _add_bitmask(app: Appender, tmpl, bits: list[bool], src: Reader | None = None) -> int:
    """igBitMask novo: um bit por trilha, ligado nas que têm posição (é assim nos arquivos do jogo)."""
    r = src or app.r
    s = r.shift
    n = len(bits)
    words = max(1, (n + 31) // 32)
    arr = np.zeros(words, "<u4")
    for i, b in enumerate(bits):
        if b:
            arr[i // 32] |= np.uint32(1 << (i % 32))
    m = r.f(tmpl, 4 + s)
    mem = app.add_mem(m, arr.tobytes()) if src is None else app.add_mem_like(src, m, arr.tobytes())
    body = bytearray(r.b[tmpl.start:tmpl.end])
    for slot, val in ((2 + s, words), (3 + s, words), (4 + s, mem), (5 + s, n)):
        o = r.pos(tmpl, slot) - tmpl.start
        body[o:o + 4] = struct.pack("<i", val)
    return app.clone_obj_bytes(tmpl, bytes(body)) if src is None else app.add_foreign_bytes(src, tmpl, bytes(body))


def _set_list(app: Appender, lst, ids):
    s = app.r.shift
    mem = app.add_mem(app.r.f(lst, 4 + s), struct.pack(f"<{len(ids)}i", *ids))
    app.patch_int(lst, 2 + s, len(ids))
    app.patch_int(lst, 3 + s, len(ids))
    app.patch_int(lst, 4 + s, mem)


def _add_animation(app: Appender, A, baked: Baked, new_name: str, fresh: bool = False, mode: int | None = None) -> int:
    """Clona a animação A (mesmas trilhas, mesma ordem) com as sequências novas; devolve o id da nova.
    mode: 0 = repete, 1 = toca uma vez (None = o da sequência que serviu de modelo)."""
    r = app.r
    s = r.shift
    T = _Seq(r)
    tl_slot, TL = next(_ref_slots(A, r, "igAnimationTrackList"))
    times_ns = np.round(baked.times * 1e9).astype(np.int64)
    dur_ns = int(times_ns[-1])
    ids = []
    old = r.list_(TL)
    bm_slot, _ = _bitmask_slot(r)
    old_bm = r.ref(r.f(A, bm_slot)) if bm_slot is not None and bm_slot in A.type.fields else None
    bits = _bits(r, old_bm, len(old))
    if fresh:   # só as trilhas do resultado (ex.: trechos juntados de várias animações), clonadas de uma trilha modelo
        tmpl = next((t for t in old if r.f(t, 3 + s) >= 0), old[0])
        old, bits = [], []
        for nm in baked.order:
            if nm in baked.tracks:
                q, v = baked.tracks[nm]
                seq = _add_seq(app, T, times_ns, q, v, dur_ns, mode=mode)
                body = bytearray(app.src[tmpl.start:tmpl.end])
                o = app.off(tmpl, 3 + s)
                body[o:o + 4] = struct.pack("<i", seq)
                ids.append(app.clone_obj_bytes(tmpl, _rename(app, tmpl, bytes(body), nm)))
                bits.append(v is not None)
    for k, tr in enumerate(old):
        nm = r.node_name(tr)
        if nm in baked.tracks:
            q, v = baked.tracks[nm]
            seq = _add_seq(app, T, times_ns, q, v, dur_ns, mode=mode)
            ids.append(app.clone_obj(tr, {3 + s: seq}))
            bits[k] = v is not None
        else:
            ids.append(tr.id)   # osso que este esqueleto não tem: fica como estava
    new_tl = app.add_list(TL, ids, r.f(TL, 4 + s))
    body = bytearray(app.src[A.start:A.end])
    o = app.off(A, tl_slot)
    body[o:o + 4] = struct.pack("<i", new_tl)
    if old_bm is not None:   # bits de "tem posição" das trilhas novas
        o = app.off(A, bm_slot)
        body[o:o + 4] = struct.pack("<i", _add_bitmask(app, old_bm, bits))
    ls = _long_slots(A)
    if ls:
        o = app.off(A, ls[-1])
        body[o:o + 8] = struct.pack("<q", dur_ns)
    body = _rename(app, A, bytes(body), new_name)
    return app.clone_obj_bytes(A, body)


def anim_names(data: bytes) -> list[str]:
    r = Reader(data)
    return [r.node_name(a) for a in r.of_type("igAnimation")]


def write(data: bytes, original: str, new_name: str, baked: Baked, replace: bool = False, fresh: bool = False) -> bytes:
    """Grava 'baked' no conjunto: como animação nova (new_name) ou no lugar da original (replace)."""
    app = Appender(data)
    r = app.r
    anims = {r.node_name(a): a for a in r.of_type("igAnimation")}
    if fresh and original not in anims and not replace:
        original = next(iter(anims), original)   # trechos de outro conjunto: qualquer animação daqui serve de modelo
    need(original in anims, f"'{original}' não está neste arquivo.")
    new_name = (new_name or "").strip()
    need(new_name and all(31 < ord(c) < 127 for c in new_name) and len(new_name) <= 60,
         "Nome inválido (use letras sem acento, números e _).")
    if not replace:
        need(new_name not in anims, f"Já existe uma animação '{new_name}' neste arquivo.")
    A = M = anims[original]
    if fresh:   # o modelo precisa ter quadros-chave (não Enbaya)
        M = next((x for x in [A] + list(anims.values()) if any(
            r.f(t, 3 + r.shift) >= 0 and r.is_(r.ref(r.f(t, 3 + r.shift)), "igTransformSequence1_5")
            for t in r.list_(next(_ref_slots(x, r, "igAnimationTrackList"))[1]))), A)
    db = next(iter(r.of_type("igAnimationDatabase")), None)
    need(db is not None, "O arquivo não tem banco de animações (igAnimationDatabase).")
    _, L = next(_ref_slots(db, r, "igAnimationList"))
    # sem isto a sequência herda o modo da que serviu de modelo, e uma corrida congelaria no fim do primeiro ciclo
    mode = chao.mode(r, A)
    if not replace and chao.mode_for(new_name) is not None:
        mode = chao.mode_for(new_name)
    new_id = _add_animation(app, M, baked, new_name if not replace else original, fresh, mode)
    ids = [x.id for x in r.list_(L)]
    if replace:
        ids = [new_id if i == A.id else i for i in ids]
    else:
        ids.append(new_id)
    _set_list(app, L, ids)
    out = app.build()
    got = anim.load_animations(out)
    need((new_name if not replace else original) in got, "Não consegui confirmar a animação gravada.")
    return out


# ------------------------------------------------------------------ manequim animado
SEQ_TYPES = ["igTransformSequence1_5", "igLongList", "igQuaternionfList", "igVec3fList", "igBitMask"]
MANNEQUIN_ANIM = "igActor01_Animation01"   # nome da animação em todos os manequins animados do jogo

# igAnimationState "limpo", como nos manequins do jogo (campo na v6+ -> valor; na v4/v5 o campo é +1). O da skin é
# um retrato de uma transição em andamento (modo 5, tempos negativos, 0,133 s de fade) e o menu não toca.
_STATE = {3: ("i", 0), 4: ("i", 4), 5: ("i", 0), 7: ("B", 0), 8: ("f", 0.0), 9: ("q", 0), 10: ("q", 0), 11: ("f", 1.0),
          12: ("q", 0), 13: ("q", 0), 14: ("f", 0.0), 15: ("f", 0.0), 16: ("q", 0), 17: ("q", 0)}


def _mem_kind(r: Reader, mem_id: int) -> str:
    from .igbwrite import src_entries
    e = src_entries(r)[r.entry_of[mem_id]]
    return r.mf_names[struct.unpack_from("<i", e, 16)[0]]


def donor_ok(data: bytes, version: int) -> bool:
    """Serve de modelo de sequências para um IGB desta versão?"""
    if b"igTransformSequence1_5" not in data:
        return False
    try:
        r = Reader(data)
        if r.version != version:
            return False
        _Seq(r)
        return _bitmask_slot(r)[1] is not None
    except Exception:  # noqa: BLE001
        return False


def _shift_roots(skel, baked: Baked, scale: float, offset) -> dict:
    """Trilhas no novo tamanho e com o deslocamento 'offset' (no mundo) aplicado aos ossos de cima."""
    bones = skel.bones
    idx = {b[0]: i for i, b in enumerate(bones)}
    play = [None] * len(bones)
    for i, b in enumerate(bones):   # pais sem trilha: ficam no bind
        par = b[1]
        P = play[par] if 0 <= par < len(bones) and play[par] is not None else np.eye(4)
        play[i] = skel.bind_local[i] @ P
    off = np.asarray(offset, np.float64)
    n = len(baked.times)
    out = {}
    for nm, (q, v) in baked.tracks.items():
        i = idx.get(nm)
        par = bones[i][1] if i is not None else -1
        top = i is not None and not (0 <= par < len(bones) and bones[par][0] in baked.tracks)
        if v is not None:
            v = v.astype(np.float64) * scale
        if top and np.any(np.abs(off) > 1e-9):
            if v is None:
                v = np.repeat(np.asarray(skel.trans[i], np.float64)[None] * scale, n, 0)
            P = play[par] if 0 <= par < len(bones) else np.eye(4)
            v = v + off @ np.linalg.inv(P[:3, :3])
        out[nm] = (q, None if v is None else v.astype(np.float32))
    return out


def write_mannequin(skin: bytes, donor: bytes, baked: Baked, skel=None, scale: float = 1.0,
                    offset=(0.0, 0.0, 0.0)) -> bytes:
    """Manequim animado: a skin (já no tamanho certo) com a animação que ela toca sozinha (a do igAnimationState)
    trocada pelas trilhas de 'baked'. Os tipos de sequência que a skin não tem vêm do esquema de 'donor' (um IGB da
    mesma versão com animação por quadros-chave, ex.: o próprio conjunto)."""
    from .igbwrite import graft_types, _rename
    D = Reader(donor)
    T = _Seq(D)
    bm_slot, BM = _bitmask_slot(D)
    need(BM is not None, "O modelo de sequências não tem igBitMask.")
    kinds = sorted({_mem_kind(D, D.f(x, 4 + D.shift)) for x in (T.times, T.quats, T.vecs, BM) if x is not None})
    data = graft_types(skin, donor, SEQ_TYPES, kinds)
    app = Appender(data)
    r = app.r
    s = r.shift
    st = next(iter(r.of_type("igAnimationState")), None)
    need(st is not None, "Esta skin não tem estado de animação (igAnimationState).")
    a_slot, A = next(_ref_slots(st, r, "igAnimation"), (None, None))
    need(A is not None, "O estado de animação da skin não aponta para nenhuma animação.")
    tl_slot, TL = next(_ref_slots(A, r, "igAnimationTrackList"))
    tracks = _shift_roots(skel, baked, scale, offset) if skel is not None else baked.tracks
    times_ns = np.round(baked.times * 1e9).astype(np.int64)
    dur_ns = int(times_ns[-1])
    old = r.list_(TL)
    need(old, "A animação da skin não tem trilhas para servir de modelo.")
    ids, done, bits = [], set(), []
    seq_of: dict[str, int] = {}   # osso -> sequência nova (o combinador precisa apontar para ela)

    def track(tr, seq, name=None):
        body = bytearray(app.src[tr.start:tr.end])
        o = app.off(tr, 3 + s)
        body[o:o + 4] = struct.pack("<i", seq)
        for slot, f in tr.type.fields.items():   # valores constantes zerados, como nas trilhas por quadros
            if f.kind in ("igQuaternionfMetaField", "igVec4fMetaField", "igVec3fMetaField"):
                o = r.pos(tr, slot, f.size) - tr.start
                body[o:o + f.size] = bytes(f.size)
        b = bytes(body)
        if name is not None:
            b = _rename(app, tr, b, name)
        return app.clone_obj_bytes(tr, b)
    bone_idx = {b[0]: i for i, b in enumerate(skel.bones)} if skel is not None else {}

    def rest(tr, i):
        """Osso fora da animação: fica na pose de repouso do esqueleto (a mesma da prévia), não na da skin."""
        fd = tr.type.fields.get(4 + s)
        if fd is None or fd.size != 16:
            return tr.id
        body = bytearray(app.src[tr.start:tr.end])
        o = r.pos(tr, 4 + s, 16) - tr.start
        body[o:o + 16] = np.asarray(_quat(skel.bind_local[i][:3, :3]), "<f4").tobytes()
        return app.clone_obj_bytes(tr, bytes(body))
    for tr in old:
        nm = r.node_name(tr)
        if nm in tracks and nm not in done:
            q, v = tracks[nm]
            seq_of[nm] = _add_seq(app, T, times_ns, q, v, dur_ns, src=D, mode=3)
            ids.append(track(tr, seq_of[nm]))
            bits.append(v is not None)
            done.add(nm)
        elif skel is not None and nm in bone_idx:
            ids.append(rest(tr, bone_idx[nm]))
            bits.append(False)
        else:
            ids.append(tr.id)
            bits.append(False)
    for nm in baked.order:   # ossos que a animação da skin não tinha
        if nm in tracks and nm not in done:
            q, v = tracks[nm]
            seq_of[nm] = _add_seq(app, T, times_ns, q, v, dur_ns, src=D, mode=3)
            ids.append(track(old[0], seq_of[nm], nm))
            bits.append(v is not None)
            done.add(nm)
    need(done, "Nenhuma trilha da animação casou com os ossos desta skin.")
    new_tl = app.add_list(TL, ids, r.f(TL, 4 + s))
    # a animação nova: trilhas, duração, máscara de posição e o nome dos manequins do jogo
    body = bytearray(app.src[A.start:A.end])
    o = app.off(A, tl_slot)
    body[o:o + 4] = struct.pack("<i", new_tl)
    ls = _long_slots(A)
    if ls:
        o = r.pos(A, ls[-1], 8) - A.start
        body[o:o + 8] = struct.pack("<q", dur_ns)
    if bm_slot in A.type.fields:
        o = app.off(A, bm_slot)
        body[o:o + 4] = struct.pack("<i", _add_bitmask(app, BM, bits, src=D))
    new_a = app.clone_obj_bytes(A, _rename(app, A, bytes(body), MANNEQUIN_ANIM))
    for x in r.records:   # quem apontava para a animação antiga passa a apontar para a nova
        if x.type is None or x.id == A.id:
            continue
        for k, f in x.type.fields.items():
            if f.kind == "igObjectRefMetaField" and f.size == 4 and r.f(x, k) == A.id:
                app.patch_int(x, k, new_a)
        if r.is_(x, "igObjectList"):
            lst = r.list_(x)
            if any(y.id == A.id for y in lst):
                _set_list(app, x, [new_a if y.id == A.id else y.id for y in lst])
    for x in r.of_type("igAnimationState"):   # estado limpo: toca do começo, em loop, sem transição
        for slot, (fmt, val) in _STATE.items():
            f = x.type.fields.get(slot + s)
            if f is None or f.size < struct.calcsize(fmt):
                continue
            app.patches.append((r.pos(x, slot + s, f.size), struct.pack("<" + fmt, val)))
    out = link_combiner(app.build())
    got = anim.load_animations(out)
    need(MANNEQUIN_ANIM in got and abs(got[MANNEQUIN_ANIM].duration - baked.duration) < 1e-3,
         "Não consegui confirmar a animação gravada.")
    return out


_DONORS: dict = {}


def find_donor(proj_roots, version: int, first: bytes | None = None) -> bytes:
    """Um IGB com sequências por quadros-chave da versão pedida: 'first' (ex.: o conjunto da animação) se servir,
    senão o primeiro conjunto em actors/ das pastas dadas."""
    if first is not None and donor_ok(first, version):
        return first
    if version in _DONORS:
        return _DONORS[version]
    import glob
    import os
    for root in proj_roots:
        for p in sorted(glob.glob(os.path.join(root, "actors", "*.igb"))):
            try:
                with open(p, "rb") as f:
                    head = f.read(48)
                    if len(head) < 48 or (struct.unpack_from("<I", head, 44)[0] & 0xFFFF) not in (version, 9 if version == 8 else version):
                        continue
                    d = head + f.read()
            except OSError:
                continue
            if donor_ok(d, version):
                _DONORS[version] = d
                return d
    raise IgbError("Não achei nenhum conjunto de animações desta versão de IGB para servir de modelo.")


def link_combiner(data: bytes) -> bytes:
    """Liga o combinador à animação que o igAnimationState toca.

    O igAnimationCombiner guarda, por osso (lista i = osso i do esqueleto), um igAnimationCombinerBoneInfo que aponta
    DIRETO para a fonte de movimento do osso (a igTransformSequence1_5 da trilha) e uma rotação em cache. Nos
    manequins do jogo (ex.: Storm 0401) ele aponta para a sequência; vindo da skin ele aponta para nada e o jogo mostra a
    pose parada do cache. Edita no lugar (só números): devolve os bytes corrigidos."""
    r = Reader(data)
    s = r.shift
    out = bytearray(data)
    skel = anim.Skeleton.from_reader(r)
    n = 0
    for comb in r.of_type("igAnimationCombiner"):
        LL = next((x for x in r.refs(comb) if r.is_(x, "igAnimationCombinerBoneInfoListList")), None)
        if LL is None:
            continue
        for i, lst in enumerate(r.list_(LL)):
            if i >= len(skel.bones):
                break
            nm = skel.bones[i][0]
            for bi in r.list_(lst):
                if not r.is_(bi, "igAnimationCombinerBoneInfo") or 3 + s not in bi.type.fields:
                    continue
                st = r.ref(r.f(bi, 2 + s))
                A = next((x for _, x in _ref_slots(st, r, "igAnimation")), None) if st is not None else None
                if A is None:
                    continue
                _, TL = next(_ref_slots(A, r, "igAnimationTrackList"), (None, None))
                tr = next((t for t in r.list_(TL) if r.node_name(t) == nm), None) if TL is not None else None
                src = r.f(tr, 3 + s) if tr is not None else -1
                if r.f(bi, 3 + s) == src:   # já certo (ex.: os do jogo): não mexe
                    continue
                struct.pack_into("<i", out, r.pos(bi, 3 + s), src)
                f4 = bi.type.fields.get(4 + s)
                if f4 is not None and f4.size == 16 and tr is not None:   # rotação em cache = 1º quadro (ou a constante)
                    q0 = None
                    x = r.ref(src)
                    if x is not None and r.is_(x, "igTransformSequence1_5"):
                        ql = r.ref(r.f(x, 3 + s))
                        if ql is not None and r.f(ql, 2 + s) > 0:
                            m = r.mem(r.f(ql, 4 + s))
                            q0 = r.b[m.start:m.start + 16]
                    elif 4 + s in tr.type.fields:
                        q0 = r.b[r.pos(tr, 4 + s, 16):r.pos(tr, 4 + s, 16) + 16]
                    if q0 is not None and len(q0) == 16:
                        p = r.pos(bi, 4 + s, 16)
                        out[p:p + 16] = q0
                n += src >= 0
    res = bytes(out)
    Reader(res)
    return res
