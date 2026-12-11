"""Criar mannequin: congelar a skin numa pose (um quadro de animação), virar para um lado e gravar.

O mannequin é um só por personagem (ui/models/mannequin/<número>01.igb). Os do jogo original têm a pose "assada"
na malha e olham para +X; os deste mod que têm esqueleto são a skin parada na pose de repouso (olhando para -Y). Aqui a pose
escolhida e o giro são gravados direto nos vértices (e normais) de uma cópia da skin: o esqueleto continua lá na
pose de repouso, que não mexe em nada, então o jogo mostra a malha como ela foi gravada.

    adjust(bind, posed, yaw, floor, scale) -> Model  a mesma correção (chão + giro + tamanho) que vai para o arquivo
    bake(skin, anim, t, yaw, ...) -> (bytes, info)    a skin com a pose gravada
"""
from __future__ import annotations

import copy

import numpy as np

from . import anim as A
from . import igb
from .igb import need


def _rot(yaw: float) -> np.ndarray:
    """Giro em volta do eixo vertical (Z) para vetores-linha; positivo = anti-horário visto de cima."""
    a = np.radians(yaw)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]])


def _kind(m) -> str:
    if m.weights is not None and m.palette is not None:
        return "skin"
    return "rigid" if m.bone else "static"


def _floor_shift(bind, posed) -> float:
    lo_b = [m.pos[:, 2].min() for m in bind.meshes if _kind(m) == "skin" and len(m.pos)]
    lo_p = [m.pos[:, 2].min() for m in posed.meshes if _kind(m) == "skin" and len(m.pos)]
    return float(min(lo_b) - min(lo_p)) if lo_b and lo_p else 0.0


def adjust(bind, posed, yaw: float = 0.0, floor: bool = True, scale: float = 1.0, offset=(0.0, 0.0, 0.0)):
    """Cópia de 'posed' com os pés no chão (opcional), girada e no tamanho pedido (o mannequin não usa o
    scale_factor do herostat: o tamanho tem que estar gravado nele). Malhas rígidas presas a ossos ficam como estão."""
    R = _rot(yaw) * float(scale)
    dz = _floor_shift(bind, posed) if floor else 0.0
    out = copy.copy(posed)
    out.meshes = []
    for m in posed.meshes:
        y = copy.copy(m)
        if _kind(m) != "rigid":
            p = m.pos.astype(np.float64)
            p[:, 2] += dz
            y.pos = (p @ R + np.asarray(offset, np.float64)).astype(np.float32)
        out.meshes.append(y)
    out.front_yaw = FRONT_YAW
    out.view_scale = float(scale)  # a prévia enquadra pelo tamanho
    return out


def _heading(world: np.ndarray, k: int, sign: float) -> float:
    v = world[k, :3] * sign
    return float(np.degrees(np.arctan2(v[1], v[0])))


FRONT_YAW = -90.0  # para a prévia: a "frente" do mannequin no jogo é +X (como os originais e as animações)


def front_turn(skel, animation, t: float, lock_root: bool = True, bone: str = "Bip01 Pelvis", mirror: bool = False) -> float:
    """Quantos graus girar a pose para ela olhar para +X, como os mannequins originais e os personagens nas
    animações. A frente da pose de repouso vem do próprio esqueleto (cada skin pode estar virada para um lado)."""
    ex = getattr(skel, "extra_rot", None)   # a frente vem da pose da animação, sem os giros feitos à mão
    skel.extra_rot = None
    try:
        return _front_turn(skel, animation, t, lock_root, bone, mirror)
    finally:
        skel.extra_rot = ex


def _front_turn(skel, animation, t, lock_root, bone, mirror) -> float:
    fb = A.body_axes(skel)[1]
    rest = -float(np.degrees(np.arctan2(fb[1], fb[0])))
    rest = (rest + 180.0) % 360.0 - 180.0
    A.pose(skel, None, 0.0)
    b = A.bone_world(skel, bone)
    if b is None or animation is None:
        return rest
    A.pose(skel, animation, t, lock_root=lock_root, mirror=mirror)
    p = A.bone_world(skel, bone)
    if p is None:
        return rest
    # eixo do osso que na pose de repouso aponta mais para a frente do corpo (no plano do chão)
    k = max(range(3), key=lambda i: abs(float(np.dot(b[i, :3], fb))) / max(np.linalg.norm(b[i, :3]), 1e-9))
    sign = 1.0 if float(np.dot(b[k, :3], fb)) >= 0 else -1.0
    if np.hypot(p[k, 0], p[k, 1]) < 1e-3:
        return rest
    d = 0.0 - _heading(p, k, sign)
    return float((d + 180.0) % 360.0 - 180.0)


def _blend_normals(n, weights, idx, palette, mats) -> np.ndarray:
    out = np.zeros_like(n)
    for k in range(weights.shape[1]):
        w = weights[:, k]
        if not np.any(w):
            continue
        bm = np.clip(palette[np.clip(idx[:, k], 0, len(palette) - 1)], 0, len(mats) - 1)
        out += w[:, None] * np.einsum("ni,nij->nj", n, mats[bm][:, :3, :3])
    return out


def bake(data: bytes, animation, t: float, yaw: float = 0.0, lock_root: bool = True, floor: bool = True,
         face_front: bool = True, scale: float = 1.0, mirror: bool = False, boltons: list | None = None,
         offset=(0.0, 0.0, 0.0), bone_rot: dict | None = None) -> tuple[bytes, dict]:
    """Grava na cópia da skin a pose de 'animation' no tempo t (None = pose de repouso), girada 'yaw' graus
    (depois de virar de frente, se face_front)."""
    model = igb.load_model(data)
    need(A.animatable(model), "Esta skin não tem pesos de osso: não dá para mudar a pose.")
    r = igb.Reader(data)
    skel = A.Skeleton.from_reader(r)
    skel.extra_rot = dict(bone_rot) if bone_rot else None   # giros de osso feitos à mão ("Mexer os ossos")
    if face_front:
        yaw = yaw + front_turn(skel, animation, t, lock_root, mirror=mirror)
    mats = A.pose(skel, animation, t, lock_root=lock_root, mirror=mirror)
    posed = A.posed_model(model, skel, mats)
    need(0.05 <= scale <= 20, "Tamanho fora do normal (use entre 0,05 e 20).")
    final = adjust(model, posed, yaw, floor, scale, offset)
    R = _rot(yaw)
    out = bytearray(data)
    done: set[int] = set()
    info = {"meshes": 0, "vertices": 0, "normals": 0, "rigid": 0, "yaw": yaw, "scale": scale}
    for src, m in zip(model.meshes, final.meshes):
        kind = _kind(src)
        if kind == "rigid":
            info["rigid"] += 1
            continue
        if src.loc is None:
            continue
        start, stride = src.loc["pos"]
        if start in done:
            continue
        done.add(start)
        n = len(m.pos)
        need(start + n * stride <= len(out), "Vértices fora do arquivo.")
        arr = np.frombuffer(out, np.uint8, n * stride, start).reshape(n, stride)
        arr[:, :12] = np.ascontiguousarray(m.pos.astype("<f4")).view(np.uint8).reshape(n, 12)
        info["meshes"] += 1
        info["vertices"] += n
        nl = src.loc.get("nrm")
        if nl is not None and nl[0] not in done:
            done.add(nl[0])
            ns, nst = nl
            need(ns + n * nst <= len(out), "Normais fora do arquivo.")
            na = np.frombuffer(out, np.uint8, n * nst, ns).reshape(n, nst)
            nv = na[:, :12].copy().view("<f4").reshape(n, 3).astype(np.float64)
            if kind == "skin":
                nv = _blend_normals(nv, src.weights, src.bidx, src.palette, mats)
            nv = nv @ R
            ln = np.linalg.norm(nv, axis=1, keepdims=True)
            nv = np.where(ln > 1e-9, nv / np.maximum(ln, 1e-9), nv)
            na[:, :12] = np.ascontiguousarray(nv.astype("<f4")).view(np.uint8).reshape(n, 12)
            info["normals"] += n
    need(info["meshes"], "Não achei onde os vértices desta skin estão gravados.")
    extra = []
    if boltons:
        dz = _floor_shift(model, posed) if floor else 0.0
        extra = place_boltons(skel, animation, t, lock_root, mirror, boltons, dz, yaw, scale, offset)
    # caixas de recorte: crescem para caber a pose nova (o jogo não some com o boneco por engano)
    allp = np.concatenate([m.pos for m in final.meshes] + [m.pos for m in extra]).astype(np.float64)
    lo, hi = allp.min(0), allp.max(0)
    s = r.shift
    for box in r.of_type("igAABox"):
        try:
            a, b = r.pos(box, 2 + s, 12), r.pos(box, 3 + s, 12)
        except igb.IgbError:
            continue
        mn = np.frombuffer(out, "<f4", 3, a).astype(np.float64)
        mx = np.frombuffer(out, "<f4", 3, b).astype(np.float64)
        if not (np.all(np.isfinite(mn)) and np.all(np.isfinite(mx))) or np.any(mn > mx):
            continue
        out[a:a + 12] = np.minimum(mn, lo).astype("<f4").tobytes()
        out[b:b + 12] = np.maximum(mx, hi).astype("<f4").tobytes()
    res = bytes(out)
    if extra:
        from . import igbwrite
        try:
            res = igbwrite.add_static_meshes(res, bolton_entries(extra, skel, model))
            info["boltons"] = len(extra)
        except igb.IgbError as e:   # skins do formato novo (igGeometryAttr2): ainda sem como prender peças
            info["bolton_error"] = str(e)
    igb.load_model(res)  # confere que continua abrindo
    return res, info


def height(model) -> float:
    allp = np.concatenate([m.pos for m in model.meshes if _kind(m) != "rigid"])
    return float(allp[:, 2].max() - allp[:, 2].min())


def side_by_side(model, other, gap: float = 12.0, offset=(0.0, 0.0, 0.0)):
    """Junta 'other' (outro mannequin, como está no arquivo) ao lado de 'model', no mesmo chão, para comparar
    o tamanho. Fica em +Y: à direita na vista Frente (de +X). Devolve (modelo junto, altura do outro).
    offset = quanto 'model' foi deslocado: o outro fica ao lado da posição original (no lugar fixo do chão),
    não segue o personagem quando ele é movido."""
    out = copy.copy(model)
    mine = np.concatenate([m.pos for m in model.meshes if _kind(m) != "rigid"]).astype(np.float64)
    mine = mine - np.asarray(offset, np.float64)
    theirs = np.concatenate([m.pos for m in other.meshes]).astype(np.float64)
    dy = mine[:, 1].max() + gap - theirs[:, 1].min()
    dz = mine[:, 2].min() - theirs[:, 2].min()
    dx = (mine[:, 0].min() + mine[:, 0].max()) / 2 - (theirs[:, 0].min() + theirs[:, 0].max()) / 2
    out.meshes = list(model.meshes)
    for m in other.meshes:
        y = copy.copy(m)
        y.pos = (m.pos.astype(np.float64) + [dx, dy, dz]).astype(np.float32)
        y.part = "comparação"
        y.weights = y.palette = y.bone = None
        out.meshes.append(y)
    allp = np.concatenate([x.pos for x in out.meshes]).astype(np.float64)
    lo, hi = allp.min(0), allp.max(0)
    out.view_frame = ((lo + hi) / 2, float(np.linalg.norm(hi - lo) / 2))
    h2 = float(theirs[:, 2].max() - theirs[:, 2].min())
    return out, h2


# ============================================================ boltons (armas/acessórios presos em ossos)
def _normals(pos: np.ndarray, tris: np.ndarray) -> np.ndarray:
    n = np.zeros_like(pos)
    if len(tris):
        a, b, c = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
        f = np.cross(b - a, c - a)
        for k in range(3):
            np.add.at(n, tris[:, k], f)
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    return np.where(ln > 1e-12, n / np.maximum(ln, 1e-12), [0.0, 0.0, 1.0])


ADJ0 = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)   # x, y, z, giro x, y, z (graus), tamanho


def _axis_rot(a, i, j) -> np.ndarray:
    r = np.eye(3)
    c, sn = np.cos(np.radians(a)), np.sin(np.radians(a))
    r[i, i] = r[j, j] = c
    r[i, j], r[j, i] = sn, -sn
    return r


def _euler_rot(rx, ry, rz) -> np.ndarray:
    return _axis_rot(rx, 1, 2) @ _axis_rot(ry, 2, 0) @ _axis_rot(rz, 0, 1)


def adjust_matrix(adj) -> np.ndarray:
    """Ajuste da peça no espaço do osso (vetores-linha): tamanho, giro (x, y, z) e depois deslocamento."""
    tx, ty, tz, rx, ry, rz, s = [float(v) for v in adj]
    m = np.eye(4)
    m[:3, :3] = (np.eye(3) * (s if s else 1.0)) @ _euler_rot(rx, ry, rz)
    m[3, :3] = (tx, ty, tz)
    return m


def euler_from(Rm: np.ndarray, guess=(0.0, 0.0, 0.0)) -> list[float]:
    """Giro X/Y/Z (graus, a convenção de adjust_matrix) que dá a rotação Rm. Parte do palpite (os valores de antes)."""
    x = np.array(guess, float)
    target = np.asarray(Rm, float).ravel()

    def f(a):
        return _euler_rot(*a).ravel()
    for _ in range(40):
        r = f(x) - target
        if float(np.abs(r).max()) < 1e-10:
            break
        J = np.zeros((9, 3))
        for k in range(3):
            d = np.zeros(3)
            d[k] = 1e-3
            J[:, k] = (f(x + d) - f(x - d)) / 2e-3
        dx, *_ = np.linalg.lstsq(J, -r, rcond=None)
        x += dx
    return [float((v + 180.0) % 360.0 - 180.0) for v in x]


def bolton_frames(skel, animation, t: float, lock_root: bool, mirror: bool, boltons: list[dict],
                  dz: float, yaw: float, scale: float, offset=(0.0, 0.0, 0.0)) -> list[dict | None]:
    """Para arrastar a peça na tela: por bolton, o giro do osso (W3), o centro da peça no espaço do osso e na tela."""
    A.pose(skel, animation, t, lock_root=lock_root, mirror=mirror)
    R = _rot(yaw) * float(scale)
    out = []
    for b in boltons:
        W = A.bone_world(skel, b["bone"])
        if W is None or b.get("model") is None or not b["model"].meshes:
            out.append(None)
            continue
        cm = np.concatenate([m.pos for m in b["model"].meshes]).astype(np.float64).mean(0)
        L = adjust_matrix(b.get("adj") or ADJ0)
        c_bone = (np.append(cm, 1.0) @ L)[:3]
        w = (np.append(c_bone, 1.0) @ W)[:3]
        w[2] += dz
        out.append({"W3": W[:3, :3].copy(), "c_bone": c_bone, "center": w @ R + np.asarray(offset, np.float64),
                    "R": R})
    return out


def move_adj(adj, frame: dict, d_screen) -> list[float]:
    """Deslocamento na tela (espaço do mannequin) -> deslocamento da peça no espaço do osso."""
    dt = np.asarray(d_screen, float) @ np.linalg.inv(frame["R"]) @ np.linalg.inv(frame["W3"])
    out = list(adj)
    for k in range(3):
        out[k] = round(float(adj[k]) + float(dt[k]), 2)
    return out


_RING_IJ = {"x": (1, 2), "y": (2, 0), "z": (0, 1)}


def rotate_adj(adj, frame: dict, deg: float, axis: str = "z") -> list[float]:
    """Gira a peça em volta de um eixo da tela (x, y ou z = vertical), pelo centro dela; devolve o ajuste novo
    (x, y, z, giros, tamanho)."""
    W3 = frame["W3"]
    R = frame.get("R")
    Rd = _axis_rot(deg, *_RING_IJ[axis])
    if R is not None:   # eixo da tela -> eixo do mundo (a tela tem o giro/tamanho do mannequin)
        Rd = R @ Rd @ np.linalg.inv(R)
    Rb = W3 @ Rd @ np.linalg.inv(W3)
    s = float(adj[6]) or 1.0
    L = adjust_matrix(adj)
    M = L[:3, :3] @ Rb
    c = frame["c_bone"]
    t = (L[3, :3] - c) @ Rb + c
    ang = euler_from(M / s, adj[3:6])
    return [round(float(t[0]), 2), round(float(t[1]), 2), round(float(t[2]), 2)] + [round(a, 1) for a in ang] + [s]


def place_boltons(skel, animation, t: float, lock_root: bool, mirror: bool, boltons: list[dict],
                  dz: float, yaw: float, scale: float, offset=(0.0, 0.0, 0.0)) -> list:
    """Malhas dos boltons ({'model': Model, 'bone', 'name'}) no lugar do osso na pose, com o mesmo chão/giro/tamanho
    do corpo. Devolve cópias de Mesh (part = 'bolton: nome')."""
    A.pose(skel, animation, t, lock_root=lock_root, mirror=mirror)
    R = _rot(yaw) * float(scale)
    out = []
    for b in boltons:
        W = A.bone_world(skel, b["bone"])
        if W is None or b.get("model") is None:
            continue
        adj = b.get("adj")
        L = adjust_matrix(adj) if adj and list(adj) != list(ADJ0) else None
        for m in b["model"].meshes:
            h = np.concatenate([m.pos.astype(np.float64), np.ones((len(m.pos), 1))], 1)
            p = (h @ (L @ W if L is not None else W))[:, :3]
            p[:, 2] += dz
            y = copy.copy(m)
            y.pos = (p @ R + np.asarray(offset, np.float64)).astype(np.float32)
            y.part = "bolton: " + b.get("name", "")
            y.bone = b["bone"]
            y.weights = y.palette = None
            out.append(y)
    return out


def bolton_entries(meshes, skel=None, model=None) -> list[dict]:
    """Malhas posadas -> o que o igbwrite precisa (posição, normal, uv, triângulos, textura, osso na paleta)."""
    pal = next((x.palette for x in (model.meshes if model is not None else []) if x.palette is not None), None)
    out = []
    for m in meshes:
        pos = m.pos.astype(np.float64)
        out.append({"name": (m.part or "bolton").replace("bolton: ", "bolton_").replace(" ", "_")[:40],
                    "pos": pos, "nrm": _normals(pos, m.tris.astype(np.int64)), "uv": m.uv, "tris": m.tris,
                    "rgba": m.tex, "color": m.color, "blend_local": _blend_local(skel, pal, getattr(m, "bone", None))})
    return out


def _blend_local(skel, pal, bone) -> int:
    """Índice local (na paleta do igBlendMatrixSelect) do osso onde a peça está presa; 0 se não achar."""
    if skel is None or pal is None or not bone:
        return 0
    for nm, par, bm in skel.bones:
        if nm.lower() == bone.lower() and bm >= 0:
            hit = np.nonzero(np.asarray(pal) == bm)[0]
            return int(hit[0]) if len(hit) else 0
    return 0


# ============================================================ transformar qualquer IGB (tamanho, giro, posição)
def transform_matrix(scale: float = 1.0, yaw: float = 0.0, offset=(0.0, 0.0, 0.0)) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = _rot(yaw) * float(scale)
    m[3, :3] = offset
    return m


def transform_model(model, scale: float = 1.0, yaw: float = 0.0, offset=(0.0, 0.0, 0.0)):
    """Cópia do modelo transformado (para a prévia). Peças rígidas presas a ossos só mudam de tamanho."""
    M = transform_matrix(scale, yaw, offset)
    out = copy.copy(model)
    out.meshes = []
    for m in model.meshes:
        y = copy.copy(m)
        p = m.pos.astype(np.float64)
        if _kind(m) == "rigid":
            y.pos = (p * scale).astype(np.float32)
        else:
            y.pos = (np.concatenate([p, np.ones((len(p), 1))], 1) @ M)[:, :3].astype(np.float32)
        out.meshes.append(y)
    return out


def transform_igb(data: bytes, scale: float = 1.0, yaw: float = 0.0, offset=(0.0, 0.0, 0.0),
                  static: bool = False) -> tuple[bytes, dict]:
    """Muda tamanho/giro/posição de um IGB no lugar (vértices, normais, caixas; numa skin também o esqueleto).
    Skin (com esqueleto): só o tamanho — o giro e a posição de uma skin vêm das animações.
    static=True: o arquivo é um mannequin (fica parado na pose de repouso): tudo vale e o esqueleto não muda."""
    need(0.05 <= scale <= 20, "Tamanho fora do normal (use entre 0,05 e 20).")
    model = igb.load_model(data)
    r = igb.Reader(data)
    skinned = A.animatable(model) and bool(r.of_type("igSkeleton")) and not static
    if skinned:
        need(abs(yaw) < 1e-6 and not any(abs(v) > 1e-6 for v in offset),
             "Numa skin só dá para mudar o tamanho (o giro e a posição vêm das animações).")
    M = transform_matrix(scale, yaw, offset)
    R = _rot(yaw)
    out = bytearray(data)
    done: set[int] = set()
    info = {"meshes": 0, "vertices": 0, "skeleton": False}
    for m in model.meshes:
        if m.loc is None or m.loc["pos"][0] in done:
            continue
        start, stride = m.loc["pos"]
        done.add(start)
        n = len(m.pos)
        arr = np.frombuffer(out, np.uint8, n * stride, start).reshape(n, stride)
        p = arr[:, :12].copy().view("<f4").reshape(n, 3).astype(np.float64)
        if _kind(m) == "rigid":
            p = p * scale
        else:
            p = (np.concatenate([p, np.ones((n, 1))], 1) @ M)[:, :3]
        arr[:, :12] = np.ascontiguousarray(p.astype("<f4")).view(np.uint8).reshape(n, 12)
        nl = m.loc.get("nrm")
        if nl is not None and nl[0] not in done and abs(yaw) > 1e-6 and _kind(m) != "rigid":
            done.add(nl[0])
            na = np.frombuffer(out, np.uint8, n * nl[1], nl[0]).reshape(n, nl[1])
            nv = na[:, :12].copy().view("<f4").reshape(n, 3).astype(np.float64) @ R
            na[:, :12] = np.ascontiguousarray(nv.astype("<f4")).view(np.uint8).reshape(n, 12)
        info["meshes"] += 1
        info["vertices"] += n
    s = r.shift
    if skinned:  # ossos: distâncias e binds no novo tamanho (a rotação fica igual)
        for sk in r.of_type("igSkeleton"):
            infos = r.list_(r.ref(r.f(sk, 4 + s)))
            tm = r.mem(r.f(sk, 3 + s))
            nb = len(infos)
            if tm.end - tm.start >= nb * 12:
                t = np.frombuffer(out, "<f4", nb * 3, tm.start).astype(np.float64) * scale
                out[tm.start:tm.start + nb * 12] = t.astype("<f4").tobytes()
            jc = r.f(sk, 6 + s)
            im = r.ref(r.f(sk, 5 + s))
            if jc and im is not None and im.type is None and im.end - im.start >= jc * 64:
                inv = np.frombuffer(out, "<f4", jc * 16, im.start).reshape(jc, 4, 4).astype(np.float64).copy()
                inv[:, 3, :3] *= scale
                out[im.start:im.start + jc * 64] = inv.astype("<f4").tobytes()
            info["skeleton"] = True
    for box in r.of_type("igAABox"):
        try:
            a, b = r.pos(box, 2 + s, 12), r.pos(box, 3 + s, 12)
        except igb.IgbError:
            continue
        mn = np.frombuffer(out, "<f4", 3, a).astype(np.float64)
        mx = np.frombuffer(out, "<f4", 3, b).astype(np.float64)
        if not (np.all(np.isfinite(mn)) and np.all(np.isfinite(mx))) or np.any(mn > mx):
            continue
        c = np.array([[x, y, z, 1.0] for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])]) @ M
        out[a:a + 12] = c[:, :3].min(0).astype("<f4").tobytes()
        out[b:b + 12] = c[:, :3].max(0).astype("<f4").tobytes()
    need(info["meshes"], "Não achei onde os vértices deste IGB estão gravados.")
    res = bytes(out)
    igb.load_model(res)
    return res, info


# ============================================================ movimento animado (chaves de posição no loop)
def path_offsets(keys, times, base=(0.0, 0.0, 0.0)) -> np.ndarray:
    """Deslocamento (x, y, z) em cada tempo, a partir de chaves [(t, (x, y, z)), ...]: entre duas chaves a posição
    sai devagar de uma e chega devagar na outra (sem tranco); antes da primeira e depois da última fica parada nela.
    Sem chaves: 'base' o tempo todo. Para um loop sem pulo, a última chave deve ser igual à primeira."""
    times = np.atleast_1d(np.asarray(times, np.float64))
    if not keys:
        return np.repeat(np.asarray(base, np.float64)[None], len(times), 0)
    ks = sorted((float(t), np.asarray(p, np.float64)) for t, p in keys)
    kt = np.array([k[0] for k in ks])
    kp = np.array([k[1] for k in ks])
    out = np.empty((len(times), 3))
    for j, t in enumerate(times):
        if t <= kt[0]:
            out[j] = kp[0]
        elif t >= kt[-1]:
            out[j] = kp[-1]
        else:
            i = int(np.searchsorted(kt, t, side="right")) - 1
            span = max(kt[i + 1] - kt[i], 1e-9)
            u = (t - kt[i]) / span
            u = u * u * (3 - 2 * u)
            out[j] = kp[i] * (1 - u) + kp[i + 1] * u
    return out


_SCENES: dict[int, bytes] = {}   # versão do IGB -> um arquivo do jogo com cena, para servir de modelo


def ensure_scene(data: bytes, roots) -> bytes:
    """O menu só desenha o igSceneInfo do arquivo, e muita skin de actors/ não tem um: sem isto o mannequin sai
    invisível. Já tendo cena, devolve o arquivo igual. 'roots' = pastas de jogo onde procurar um arquivo modelo."""
    import glob
    import os
    from . import igbwrite
    if igbwrite.has_scene(data):
        return data
    ver = igb.Reader(data).version
    for d in _scene_files(roots, ver, glob, os):
        try:
            out = igbwrite.scene_from_skin(data, d)
            igb.load_model(out)
        except igb.IgbError:
            continue   # este modelo não serve (cena diferente): tenta o próximo
        _SCENES[ver] = d
        return out
    raise igb.IgbError("Esta skin não tem cena (igSceneInfo) e o mannequin ficaria invisível no jogo. Não achei nenhum "
                       "mannequin da mesma versão de IGB para copiar a estrutura.")


def _scene_files(roots, ver: int, glob, os):
    if ver in _SCENES:
        yield _SCENES[ver]
    for sub in ("ui/models/mannequin", "models/*", "actors"):
        for root in dict.fromkeys(x for x in roots if x):
            for p in sorted(glob.glob(os.path.join(glob.escape(root), *sub.split("/"), "*.igb"))):
                try:
                    with open(p, "rb") as f:
                        head = f.read(48)
                        v = int.from_bytes(head[44:46], "little") if len(head) == 48 else 0
                        if (8 if v == 9 else v) != ver:
                            continue
                        head += f.read(1 << 16)
                        if b"igSceneInfo" not in head:   # o esquema fica no começo: não precisa ler o arquivo todo
                            continue
                        d = head + f.read()
                    if igb.Reader(d).of_type("igSceneInfo"):
                        yield d
                except (OSError, igb.IgbError):
                    continue
