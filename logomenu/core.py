"""Logo do menu principal: uma imagem vira a placa que o jogo mostra no menu (sem interface).

O menu do PC é ui/menus/main_beenox.* com o layout ui/menus/mlm_main_beenox.igb. O logo original são quatro modelos
(ui/models/m_logo_top_bar, _ultimate, _alliance, _bottom_bar), cada um entrando na tela com a sua animação.
Aqui o _ultimate vira uma placa com a imagem inteira e os outros três viram o modelo invisível do jogo.

  * Molde da placa: ui/models/m_gamespy_logo.igb (uma placa só, DXT5, com transparência), lido do próprio jogo.
  * O nome interno da textura precisa ser único: o jogo guarda texturas pelo nome e reaproveita a primeira que
    carregou (visto no jogo: duas placas do mesmo molde mostravam a mesma imagem).
  * A malha só tem as células com desenho: o vazio da imagem não existe, então não tapa a moldura que passa atrás.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import struct

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(HERE, "guardado")
CACHE = os.path.join(os.path.dirname(HERE), "cache", "logomenu")

PIECES = ("top_bar", "ultimate", "alliance", "bottom_bar")
MODELS = {n: f"ui/models/m_logo_{n}.igb" for n in PIECES}
LAYOUT = "ui/menus/mlm_main_beenox.igb"
MOLD = "ui/models/m_gamespy_logo.igb"
BLANK = "ui/models/m_invis.igb"
FILES = tuple(MODELS.values()) + (LAYOUT,)
TEX_PREFIX = "logo_menu_"

SLOT = (150.0, -207.8, 309.92)      # onde o menu para a peça "ultimate"
REST = {"top_bar": (150.0, -208.9, 345.0), "ultimate": SLOT, "alliance": (150.0, -207.8, 249.92),
        "bottom_bar": (150.0, -208.9, 215.0), "left_frame": (-8.0, -100.0, 200.0),
        "frame": (256.0, -200.0, 192.0)}   # molduras: posição que dá o mesmo desenho da captura do jogo

VIEW = (1280, 720)                  # a prévia é o menu em 16:9
CAM = (256.0, -1000.0, 192.0)
FOCAL = 1488.0                      # medido numa captura do jogo em 1920x1080: 1 unidade do logo = 1,88 px de 1280
PX = FOCAL / (SLOT[1] - CAM[1])     # pixels (de 1280x720) por unidade, no plano do logo
W_MIN, W_MAX = 60.0, 620.0


class Place:
    """Largura e centro da placa, em unidades do menu."""

    def __init__(self, width: float = 310.0, x: float = 150.0, z: float = 283.0, still: bool = True):
        self.width = float(min(W_MAX, max(W_MIN, width)))
        self.x, self.z, self.still = float(x), float(z), bool(still)

    def as_dict(self):
        return {"width": self.width, "x": self.x, "z": self.z, "still": self.still}


def to_px(x, z, y: float = SLOT[1]):
    k = FOCAL / (np.asarray(y) - CAM[1])
    return VIEW[0] / 2 + (np.asarray(x) - CAM[0]) * k, VIEW[1] / 2 - (np.asarray(z) - CAM[2]) * k


def box_px(size, place: Place):
    """Retângulo da imagem na prévia de 1280x720: (esquerda, topo, largura, altura)."""
    h = place.width * size[1] / size[0]
    x, y = to_px(place.x - place.width / 2, place.z + h / 2)
    return float(x), float(y), place.width * PX, h * PX


# ------------------------------------------------------------------ imagem
def trim(im):
    """RGBA sem as margens vazias."""
    im = im.convert("RGBA")
    box = im.getchannel("A").getbbox()
    if not box:
        raise ValueError("A imagem está toda transparente.")
    im = im.crop(box)
    if im.width < 8 or im.height < 8:
        raise ValueError("A imagem é pequena demais para virar logo.")
    if max(im.size) > 12 * min(im.size):
        raise ValueError("A imagem é comprida demais para virar logo (máximo 12 para 1).")
    return im


def advice(im, place: Place) -> list[str]:
    """Avisos que não impedem de gravar."""
    out = []
    if im.getchannel("A").getextrema()[0] == 255:
        out.append("A imagem não tem fundo transparente: no menu ela aparece como um retângulo inteiro.")
    if im.width < place.width * PX * 1.5 * 0.7:   # 1.5: de 1280 para 1920
        out.append(f"A imagem tem só {im.width} pixels de largura: em 1920x1080 ela vai aparecer ampliada e pode ficar serrilhada.")
    x, y, w, h = box_px(im.size, place)
    if x < 0 or y < 0 or x + w > VIEW[0] or y + h > VIEW[1]:
        out.append("Uma parte do logo está fora da tela.")
    return out


def _pow2(n, lo, hi):
    v = lo
    while v < n and v < hi:
        v *= 2
    return v


def texture(im) -> np.ndarray:
    """A imagem no tamanho da textura. A cor é ampliada já multiplicada pelo alfa: a borda não puxa a cor do vazio."""
    from PIL import Image
    big = max(im.size)
    side = 1024 if big <= 1024 else 2048
    tw = side if im.width >= im.height else _pow2(im.width * side / big, 128, side)
    th = side if im.height > im.width else _pow2(im.height * side / big, 128, side)
    a = np.asarray(im, np.float32)
    al = a[..., 3:] / 255
    q = np.concatenate([a[..., :3] * al, a[..., 3:]], 2)
    q = np.stack([np.asarray(Image.fromarray(q[..., k]).resize((tw, th), Image.BICUBIC)) for k in range(4)], 2)
    A = np.clip(q[..., 3:], 0, 255)
    rgb = np.where(A > 2, q[..., :3] * 255 / np.maximum(A, 1), 0)
    return np.concatenate([np.clip(rgb, 0, 255), A], 2).round().astype(np.uint8)


# ------------------------------------------------------------------ placa
def _mesh(px: np.ndarray):
    """Faixa de triângulos só com as células desenhadas. Devolve (cantos 0..1 com y para baixo, índices)."""
    h, w = px.shape[:2]
    c = max(4, max(w, h) // 128)
    cel = (px[..., 3] > 0).reshape(h // c, c, w // c, c).any((1, 3))
    ny, nx = cel.shape
    ids, pts, idx = {}, [], []

    def v(i, j):
        if (i, j) not in ids:
            ids[i, j] = len(pts)
            pts.append((i / nx, j / ny))
        return ids[i, j]
    for j in range(ny):
        i = 0
        while i < nx:
            if not cel[j, i]:
                i += 1
                continue
            k = i
            while k < nx and cel[j, k]:
                k += 1
            run = [n for g in range(i, k + 1) for n in (v(g, j), v(g, j + 1))]
            if idx:
                idx += [idx[-1], run[0]]   # emenda sem área (mantém o lado dos triângulos: sempre número par)
            idx += run
            i = k
    return np.array(pts, np.float64), np.array(idx, "<u2")


def _mold_scale(r):
    for t in r.of_type("igTransform"):
        if r.node_name(t) == "Line01":
            m = _matrix(r, t)
            return float(m[0, 0]), float(m[3, 2])
    raise ValueError("O molde da placa (m_gamespy_logo.igb) não é o do jogo.")


def build(mold: bytes, im, place: Place) -> bytes:
    """O .igb da placa com esta imagem, para o lugar da peça "ultimate"."""
    from galeria import igb, igbwrite
    im = trim(im)
    px = texture(im)
    th, tw = px.shape[:2]
    pts, idx = _mesh(px)
    ap = igbwrite.Appender(mold)
    r = ap.r

    def one(name):
        got = r.of_type(name)
        if len(got) != 1:
            raise ValueError("O molde da placa (m_gamespy_logo.igb) não é o do jogo.")
        return got[0]
    s, t0 = _mold_scale(r)
    ph = place.width * im.height / im.width
    X = place.x - place.width / 2 + pts[:, 0] * place.width - SLOT[0]
    Z = place.z + ph / 2 - pts[:, 1] * ph - SLOT[2]
    pos = np.stack([X / s, (Z - t0) / s, np.zeros(len(X))], 1).astype("<f4")
    uv = np.stack([pts[:, 0], 1 - pts[:, 1]], 1).astype("<f4")
    for lst, arr in ((one("igVec3fList"), pos), (one("igVec2fList"), uv)):
        m = ap.add_mem(r.f(lst, 4), arr.tobytes())
        for slot, val in ((2, len(arr)), (3, len(arr)), (4, m)):
            ap.patch_int(lst, slot, val)
    ia, pl, img = one("igIndexArray"), one("igPrimLengthArray1_1"), one("igImage")
    ap.patch_int(ia, 2, ap.add_mem(r.f(ia, 2), idx.tobytes()))
    ap.patch_int(ia, 3, len(idx))
    ap.patch_int(pl, 2, ap.add_mem(r.f(pl, 2), struct.pack("<i", len(idx))))
    if r.f(img, 11) != 16:
        raise ValueError("O molde da placa (m_gamespy_logo.igb) não é o do jogo.")
    raw = igb.encode_dxt(np.ascontiguousarray(px[::-1]), 16, r.f(img, 6) == 100)   # a linha 0 é a de baixo
    name = TEX_PREFIX + hashlib.md5(raw).hexdigest()[:10] + ".png"
    for slot, val in ((2, tw), (3, th), (12, len(raw)), (13, ap.add_mem(r.f(img, 13), raw)), (19, tw // 4 * 16),
                      (22, ap.string_index(name))):
        ap.patch_int(img, slot, val)
    # caixas: geometria no espaço dela (x, y, 0); as de cima já no espaço do modelo (x, 0, z)
    lo, hi = pos.min(0).astype(float), pos.max(0).astype(float)
    geo = r.f(one("igGeometry"), 3)
    world = ((lo[0] * s - 1, -1.0, lo[1] * s + t0 - 1), (hi[0] * s + 1, 1.0, hi[1] * s + t0 + 1))
    loc = ((lo[0] - 1, -1.0, lo[1] - 1), (hi[0] + 1, 1.0, hi[1] + 1))
    for b in r.of_type("igAABox"):
        if b.id == geo:
            box = ((lo[0], lo[1], -0.1), (hi[0], hi[1], 0.1))
        else:   # não custa nada a caixa ser a união dos dois espaços: ela só serve para não desenhar fora da tela
            box = tuple(tuple(f(p, q) for p, q in zip(world[k], loc[k])) for k, f in ((0, min), (1, max)))
        for slot, val in zip((2, 3), box):
            ap.patches.append((r.pos(b, slot, 12), struct.pack("<3f", *val)))
    out = ap.build()
    igb.load_model(out)     # confere que abre
    return out


def lock_layout(data: bytes) -> bytes:
    """O layout do menu com a peça "ultimate" parada no lugar final (sem entrar nem sair voando)."""
    from galeria import igb
    b = bytearray(data)
    r = igb.Reader(data)
    t = next((x for x in r.of_type("igTransform") if r.node_name(x) == "logo_ultimate"), None)
    seq = next((x for x in r.refs(t) if "Sequence" in x.type.name), None) if t is not None else None
    if seq is None:
        raise ValueError("O layout do menu (mlm_main_beenox.igb) não é o do jogo.")
    struct.pack_into("<3f", b, r.pos(t, _matrix_slot(t), 64) + 48, *SLOT)
    lst = r.ref(r.f(seq, 2))
    mem = r.f(lst, 4)
    users = [x for x in r.of_type(lst.type.name) if r.f(x, 4) == mem]
    seqs = [x for x in r.of_type(seq.type.name) if r.f(x, 2) == lst.id]
    if len(users) != 1 or len(seqs) != 1:
        raise ValueError("O layout do menu divide a animação do logo com outra peça.")
    for i in range(r.f(lst, 2)):
        struct.pack_into("<3f", b, r.mem(mem).start + 12 * i, *SLOT)
    igb.Reader(bytes(b))
    return bytes(b)


# ------------------------------------------------------------------ arquivos do jogo
def _path(root, rel):
    return os.path.join(root, *rel.split("/"))


def _read(p) -> bytes:
    with open(p, "rb") as f:
        return f.read()


def _write(p, data: bytes):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp~", "wb") as f:
        f.write(data)
    os.replace(p + ".tmp~", p)


def missing(root) -> list[str]:
    return [f for f in FILES + (MOLD, BLANK) if not os.path.isfile(_path(root, f))]


def texture_name(data: bytes) -> str:
    from galeria import igb
    r = igb.Reader(data)
    imgs = r.of_type("igImage")
    k = r.f(imgs[0], 22) if len(imgs) == 1 and r.version == 8 and 22 in imgs[0].type.fields else -1
    return r.pool[k] if 0 <= k < len(r.pool) else ""


def is_ours(root) -> bool:
    """O logo que está no jogo foi feito por esta ferramenta?"""
    try:
        return texture_name(_read(_path(root, MODELS["ultimate"]))).startswith(TEX_PREFIX)
    except Exception:
        return False


def store_dir(root) -> str:
    full = os.path.normcase(os.path.abspath(root))
    return os.path.join(STORE, hashlib.md5(full.encode("utf-8")).hexdigest()[:12])


def _orig(root, rel):
    return os.path.join(store_dir(root), "original", *rel.split("/"))


def has_originals(root) -> bool:
    return all(os.path.isfile(_orig(root, f)) for f in FILES)


def keep_originals(root):
    """Guarda os cinco arquivos como estavam antes da primeira troca (uma vez só)."""
    if has_originals(root):
        return
    if is_ours(root):
        raise ValueError("O logo deste jogo já foi trocado, mas não achei os arquivos originais guardados. "
                         "Ponha os originais de volta (Backups e restauração) e tente de novo.")
    for f in FILES:
        dst = _orig(root, f)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(_path(root, f), dst)


def outputs(root, im, place: Place) -> dict[str, bytes]:
    """{caminho no jogo: bytes} dos cinco arquivos."""
    miss = missing(root)
    if miss:
        raise ValueError("Faltam arquivos do menu nesta pasta de jogo: " + ", ".join(miss))
    layout = _read(_orig(root, LAYOUT) if has_originals(root) else _path(root, LAYOUT))
    out = {MODELS[n]: _read(_path(root, BLANK)) for n in PIECES}
    out[MODELS["ultimate"]] = build(_read(_path(root, MOLD)), im, place)
    out[LAYOUT] = lock_layout(layout) if place.still else layout
    return out


def _put(proj, files: dict[str, bytes]):
    """Grava todos ou nenhum: se um falhar, os que já entraram voltam."""
    before = {}
    try:
        for rel, data in files.items():
            p = _path(proj.root, rel)
            proj.backup(p)
            before[p] = _read(p) if os.path.isfile(p) else None
            _write(p, data)
    except Exception:
        for p, old in before.items():
            if old is not None:
                try:
                    _write(p, old)
                except OSError:
                    pass
        raise


def install(proj, im, place: Place):
    files = outputs(proj.root, im, place)      # se algo não der certo, para aqui: nada foi gravado
    keep_originals(proj.root)
    _put(proj, files)
    save_state(proj.root, im, place)


def export(root, im, place: Place, folder: str) -> list[str]:
    done = []
    for rel, data in outputs(root, im, place).items():
        _write(_path(folder, rel), data)
        done.append(_path(folder, rel))
    return done


def restore(proj):
    if not has_originals(proj.root):
        raise ValueError("Não há logo original guardado: ele ainda não foi trocado por aqui.")
    _put(proj, {f: _read(_orig(proj.root, f)) for f in FILES})


# ------------------------------------------------------------------ último logo usado
def save_state(root, im, place: Place):
    d = store_dir(root)
    os.makedirs(d, exist_ok=True)
    im.save(os.path.join(d, "logo.png"))
    with open(os.path.join(d, "estado.json"), "w", encoding="utf-8") as f:
        json.dump({"jogo": os.path.abspath(root), **place.as_dict()}, f, ensure_ascii=False, indent=1)


def load_state(root):
    """(imagem, Place) da última troca neste jogo, ou None."""
    from PIL import Image
    d = store_dir(root)
    try:
        with open(os.path.join(d, "estado.json"), encoding="utf-8") as f:
            j = json.load(f)
        with Image.open(os.path.join(d, "logo.png")) as im:
            return im.convert("RGBA"), Place(j["width"], j["x"], j["z"], j["still"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


# ------------------------------------------------------------------ prévia do menu
def _matrix_slot(t):
    return next(k for k, f in t.type.fields.items() if f.size == 64)


def _matrix(r, t) -> np.ndarray:
    return np.frombuffer(r.b, "<f4", 16, r.pos(t, _matrix_slot(t), 64)).reshape(4, 4).astype(np.float64)


def scene(data: bytes) -> list[tuple]:
    """[(nome, posições no espaço do modelo, uv ou None, triângulos, textura ou None, cor RGBA 0..1 por vértice)], com os
    igTransform aplicados (galeria.igb.load_model não aplica: nas skins eles não existem)."""
    from galeria import igb
    r = igb._ModelReader(data)
    r.read()        # prepara o leitor (e recusa o que não tem geometria)
    out = []

    def paint(attr, n):
        """(cor por vértice, tem uv?) dos componentes do igVertexArray2."""
        col, has_uv = np.ones((n, 4), np.float32), False
        for va in (x for x in r.refs(attr) if r.is_(x, "igVertexArray2")):
            for c in r.list_(r.ref(r.f(va, 3))):
                lst = r.ref(r.f(c, 3))
                if lst is not None and lst.type.name == "igVec4ucList" and r.f(lst, 2) == n:
                    col = np.frombuffer(r.b, np.uint8, n * 4, r.mem(r.f(lst, 4)).start).reshape(n, 4).astype(np.float32) / 255
                has_uv = has_uv or (lst is not None and lst.type.name == "igVec2fList")
        return col, has_uv

    def walk(node, mat, tex):
        if r.is_(node, "igTransform"):
            mat = _matrix(r, node) @ mat
        kids = [x for c in r.refs(node) for x in (r.list_(c) if r.is_(c, "igObjectList") else [c])]
        for a in kids:
            if r.is_(a, "igTextureBindAttr") and r.f(a, 5) == 0:
                tex = r.texture(r.ref(r.f(a, 4)))
        for a in kids:
            if r.is_(a, "igGeometryAttr2"):
                me = r.geometry(a)
                col, has_uv = paint(a, len(me.pos))
                p = np.c_[me.pos, np.ones(len(me.pos))] @ mat
                out.append((r.node_name(node), p[:, :3], me.uv if has_uv else None, me.tris, tex if has_uv else None, col))
            elif r.is_(a, "igNode"):
                walk(a, mat, tex)
    info = r.of_type("igSceneInfo")
    if info:
        walk(r.ref(r.f(info[0], 5)), np.eye(4), None)
    return out


def draw(canvas: np.ndarray, meshes, at):
    """Desenha as malhas com textura (longe -> perto) sobre 'canvas' (float, 1280x720)."""
    H, W = canvas.shape[:2]
    for _n, pos, uv, tris, tex, col in sorted(meshes, key=lambda m: -float(m[1][:, 1].mean())):
        p = pos + np.asarray(at)
        sx, sy = to_px(p[:, 0], p[:, 2], p[:, 1])
        th, tw = tex.shape[:2] if tex is not None else (0, 0)
        for t in tris[np.argsort(-p[tris, 1].mean(1), kind="stable")]:
            x, y = sx[t], sy[t]
            ar = (x[1] - x[0]) * (y[2] - y[0]) - (y[1] - y[0]) * (x[2] - x[0])
            if abs(ar) < 1e-6:
                continue
            x0, x1, y0, y1 = max(0, int(x.min())), min(W, int(x.max()) + 2), max(0, int(y.min())), min(H, int(y.max()) + 2)
            if x0 >= x1 or y0 >= y1:
                continue
            gx, gy = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
            w1 = ((gx + .5 - x[0]) * (y[2] - y[0]) - (gy + .5 - y[0]) * (x[2] - x[0])) / ar
            w2 = ((x[1] - x[0]) * (gy + .5 - y[0]) - (y[1] - y[0]) * (gx + .5 - x[0])) / ar
            k = (w1 >= -1e-6) & (w2 >= -1e-6) & (w1 + w2 <= 1 + 1e-6)
            w1, w2, gx, gy = w1[k], w2[k], gx[k], gy[k]
            w0, w1, w2 = (1 - w1 - w2)[:, None], w1[:, None], w2[:, None]
            c = (w0 * col[t[0]] + w1 * col[t[1]] + w2 * col[t[2]]).astype(np.float32)
            if tex is None:
                c *= 255
            else:
                q = w0 * uv[t[0]] + w1 * uv[t[1]] + w2 * uv[t[2]]
                c *= tex[np.floor(q[:, 1] * th).astype(int) % th, np.floor(q[:, 0] * tw).astype(int) % tw]
            al = c[:, 3:] / 255
            canvas[gy, gx] = canvas[gy, gx] * (1 - al) + c[:, :3] * al


def menu_image(root, light: bool = False, original_logo: bool = False):
    """O menu sem o logo (ou com o original), feito com os modelos do jogo. Fica em cache/logomenu."""
    from PIL import Image
    parts = [("left_frame", "ui/models/m_main_left_frame.igb"), ("frame", "ui/models/m_common_frame.igb")]
    files = [(n, _path(root, f)) for n, f in parts]
    if original_logo:
        files += [(n, _orig(root, MODELS[n]) if has_originals(root) else _path(root, MODELS[n])) for n in PIECES]
    files = [(n, p) for n, p in files if os.path.isfile(p)]
    key = hashlib.md5("|".join(["1", str(light)] + [f"{p}:{os.path.getmtime(p)}:{os.path.getsize(p)}"
                                                   for _n, p in files]).encode("utf-8")).hexdigest()
    cp = os.path.join(CACHE, key + ".png")
    if os.path.isfile(cp):
        try:
            with Image.open(cp) as im:
                return im.convert("RGB")
        except Exception:
            pass
    a, b = ((236, 238, 240), (196, 170, 130)) if light else ((26, 32, 44), (8, 9, 12))
    t = np.linspace(0, 1, VIEW[1])[:, None, None]
    can = np.broadcast_to(np.array(a) * (1 - t) + np.array(b) * t, (VIEW[1], VIEW[0], 3)).astype(np.float32).copy()
    for n, p in files:
        try:
            ms = [m for m in scene(_read(p)) if "glint" not in m[0].lower()]   # o brilho é somado à cor no jogo
        except Exception:
            continue    # a prévia continua sem essa peça
        draw(can, ms, REST[n])
    im = Image.fromarray(can.clip(0, 255).astype(np.uint8))
    os.makedirs(CACHE, exist_ok=True)
    try:
        im.save(cp)
    except OSError:
        pass
    return im
