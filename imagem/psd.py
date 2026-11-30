"""Leitura e gravação de .psd / .psb (formato público da Adobe) em Python puro + numpy.

Lê: RGB, tons de cinza, CMYK, indexado e bitmap; 8, 16 e 32 bits; camadas com nome Unicode, opacidade,
modo de mesclagem, visibilidade, máscara de recorte (clipping), máscara de camada e grupos (pastas).
Compressões: sem compressão (0) e RLE/PackBits (1). ZIP (2 e 3) também, via zlib.
Grava: PSD versão 1, RGB 8 bits com camadas, grupos, máscaras e a imagem mesclada (abre no Photoshop,
GIMP, Photopea e no PhotoCraft).

Não renderiza: efeitos de camada (sombra, traço...), camadas de ajuste e objetos inteligentes — o que
o arquivo traz já rasterizado nos pixels da camada aparece; o resto é avisado em Document.warnings.

A organização (estrutura do arquivo, chaves de modo de mesclagem, lsct dos grupos) segue a especificação
pública, a mesma que o craft-psd do PhotoCraft (Apache-2.0/MIT, storytold) implementa.
"""
from __future__ import annotations

import struct
import zlib

import numpy as np

from .doc import Document, Layer


class PsdError(Exception):
    pass


# chaves que, num PSB, têm comprimento de 8 bytes
_PSB_LONG = {b"LMsk", b"Lr16", b"Lr32", b"Layr", b"Mt16", b"Mt32", b"Mtrn", b"Alph", b"FMsk", b"lnk2",
             b"FEid", b"FXid", b"PxSD", b"lnkE", b"lnk3", b"cinf"}

# chaves que indicam coisas que este editor não desenha (para avisar)
_UNRENDERED = {
    b"lfx2": "efeitos de camada", b"lrFX": "efeitos de camada", b"lmfx": "efeitos de camada",
    b"SoLd": "objeto inteligente", b"PlLd": "objeto inteligente", b"SoLE": "objeto inteligente",
    b"levl": "ajuste", b"curv": "ajuste", b"hue2": "ajuste", b"brit": "ajuste", b"blnc": "ajuste",
    b"selc": "ajuste", b"mixr": "ajuste", b"grdm": "ajuste", b"thrs": "ajuste", b"post": "ajuste",
    b"nvrt": "ajuste", b"vibA": "ajuste", b"expA": "ajuste", b"phfl": "ajuste", b"clrL": "ajuste",
    b"SoCo": "preenchimento", b"GdFl": "preenchimento", b"PtFl": "preenchimento",
    b"TySh": "texto", b"tySh": "texto", b"vmsk": "forma vetorial", b"vsms": "forma vetorial",
}


class _R:
    def __init__(self, data: bytes, pos: int = 0):
        self.d = data
        self.p = pos

    def take(self, n: int) -> bytes:
        if n < 0 or self.p + n > len(self.d):
            raise PsdError("Arquivo PSD cortado ou corrompido.")
        b = self.d[self.p:self.p + n]
        self.p += n
        return b

    def u8(self):
        return self.take(1)[0]

    def u16(self):
        return struct.unpack(">H", self.take(2))[0]

    def i16(self):
        return struct.unpack(">h", self.take(2))[0]

    def u32(self):
        return struct.unpack(">I", self.take(4))[0]

    def i32(self):
        return struct.unpack(">i", self.take(4))[0]

    def u64(self):
        return struct.unpack(">Q", self.take(8))[0]


# ------------------------------------------------------------------ PackBits
def unpackbits(data: bytes, size: int) -> bytes:
    """Decodifica PackBits (RLE do PSD) até 'size' bytes."""
    try:  # decodificador em C do Pillow (bem mais rápido)
        from PIL import Image
        if size > 0:
            im = Image.frombytes("L", (size, 1), bytes(data), "packbits", "L")
            return im.tobytes()
    except Exception:
        pass
    out = bytearray()
    i, n = 0, len(data)
    while i < n and len(out) < size:
        h = data[i]
        i += 1
        if h < 128:
            out += data[i:i + h + 1]
            i += h + 1
        elif h > 128:
            out += bytes([data[i]]) * (257 - h)
            i += 1
    if len(out) < size:
        out += bytes(size - len(out))
    return bytes(out[:size])


def packbits_row(row: bytes) -> bytes:
    """Codifica uma linha em PackBits."""
    n = len(row)
    if n == 0:
        return b""
    out = bytearray()
    i = 0
    lit_start = 0
    while i < n:
        j = i + 1
        b = row[i]
        while j < n and j - i < 128 and row[j] == b:
            j += 1
        run = j - i
        if run >= 3:
            while lit_start < i:
                k = min(128, i - lit_start)
                out.append(k - 1)
                out += row[lit_start:lit_start + k]
                lit_start += k
            out.append(257 - run)
            out.append(b)
            i = j
            lit_start = i
        else:
            i = j
    while lit_start < n:
        k = min(128, n - lit_start)
        out.append(k - 1)
        out += row[lit_start:lit_start + k]
        lit_start += k
    return bytes(out)


# ------------------------------------------------------------------ canais
def _depth_to_u8(raw: bytes, count: int, depth: int) -> np.ndarray:
    if depth == 8:
        a = np.frombuffer(raw, np.uint8, count)
    elif depth == 16:
        a = (np.frombuffer(raw, ">u2", count) >> 8).astype(np.uint8)
    elif depth == 32:
        f = np.frombuffer(raw, ">f4", count).astype(np.float32)
        a = (np.clip(f, 0, 1) ** (1 / 2.2) * 255 + 0.5).astype(np.uint8)
    elif depth == 1:
        a = np.unpackbits(np.frombuffer(raw, np.uint8))
        a = ((1 - a) * 255).astype(np.uint8)  # 1 = preto
    else:
        raise PsdError(f"Profundidade de cor não suportada: {depth} bits.")
    return a


def _row_bytes(w: int, depth: int) -> int:
    return (w + 7) // 8 if depth == 1 else w * depth // 8


def _zip_predict(raw: bytes, w: int, h: int, depth: int) -> bytes:
    if depth == 8:
        a = np.frombuffer(raw, np.uint8).reshape(h, w)
        return np.cumsum(a, axis=1, dtype=np.uint8).tobytes()
    if depth == 16:
        a = np.frombuffer(raw, ">u2").reshape(h, w).astype(np.uint16)
        return np.cumsum(a, axis=1, dtype=np.uint16).astype(">u2").tobytes()
    if depth == 32:  # bytes separados por plano e com delta
        a = np.frombuffer(raw, np.uint8).reshape(h, w * 4)
        a = np.cumsum(a, axis=1, dtype=np.uint8)
        a = a.reshape(h, 4, w).transpose(0, 2, 1)
        return a.tobytes()
    return raw


def _read_channel(r: _R, end: int, w: int, h: int, depth: int, psb: bool) -> np.ndarray:
    """Um canal de camada: compressão (u16) + dados. Devolve HxW uint8."""
    if w <= 0 or h <= 0:
        r.p = end
        return np.zeros((max(h, 0), max(w, 0)), np.uint8)
    comp = r.u16()
    rb = _row_bytes(w, depth)
    if comp == 0:
        raw = r.take(rb * h)
    elif comp == 1:
        counts = [r.u32() if psb else r.u16() for _ in range(h)]
        raw = b"".join(unpackbits(r.take(c), rb) for c in counts)
    elif comp in (2, 3):
        raw = zlib.decompress(r.take(end - r.p))
        if comp == 3:
            raw = _zip_predict(raw, w, h, depth)
    else:
        raise PsdError(f"Compressão desconhecida ({comp}).")
    r.p = end
    if depth == 1:
        a = np.unpackbits(np.frombuffer(raw, np.uint8).reshape(h, rb), axis=1)[:, :w]
        return ((1 - a) * 255).astype(np.uint8)
    return _depth_to_u8(raw, w * h, depth).reshape(h, w)


# ------------------------------------------------------------------ cor
def _to_rgb(chans: dict, mode: int, w: int, h: int, palette=None) -> np.ndarray:
    z = np.zeros((h, w), np.uint8)
    if mode == 3:  # RGB
        rgb = np.dstack([chans.get(0, z), chans.get(1, z), chans.get(2, z)])
    elif mode in (1, 8, 0):  # tons de cinza / duotone / bitmap
        g = chans.get(0, z)
        rgb = np.dstack([g, g, g])
    elif mode == 4:  # CMYK (o PSD grava invertido: 255 = sem tinta)
        c, m, y, k = (chans.get(i, z).astype(np.float32) / 255 for i in range(4))
        rgb = np.dstack([c * k, m * k, y * k]) * 255
        rgb = (rgb + 0.5).astype(np.uint8)
    elif mode == 2 and palette is not None:  # indexado
        rgb = palette[chans.get(0, z)]
    elif mode == 9:  # Lab
        L = chans.get(0, z).astype(np.float32) * 100 / 255
        a = chans.get(1, z).astype(np.float32) - 128
        b = chans.get(2, z).astype(np.float32) - 128
        rgb = _lab_to_rgb(L, a, b)
    else:
        raise PsdError(f"Modo de cor não suportado ({mode}).")
    return rgb


def _lab_to_rgb(L, a, b):
    fy = (L + 16) / 116
    fx = fy + a / 500
    fz = fy - b / 200

    def finv(t):
        return np.where(t > 6 / 29, t ** 3, 3 * (6 / 29) ** 2 * (t - 4 / 29))
    X, Y, Z = 0.95047 * finv(fx), finv(fy), 1.08883 * finv(fz)
    r = 3.2406 * X - 1.5372 * Y - 0.4986 * Z
    g = -0.9689 * X + 1.8758 * Y + 0.0415 * Z
    bb = 0.0557 * X - 0.2040 * Y + 1.0570 * Z

    def enc(c):
        c = np.clip(c, 0, 1)
        return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)
    return (np.dstack([enc(r), enc(g), enc(bb)]) * 255 + 0.5).astype(np.uint8)


# ------------------------------------------------------------------ leitura
def read_psd(data: bytes) -> Document:
    r = _R(data)
    if r.take(4) != b"8BPS":
        raise PsdError("Não é um arquivo PSD (assinatura 8BPS ausente).")
    ver = r.u16()
    if ver not in (1, 2):
        raise PsdError(f"Versão de PSD desconhecida ({ver}).")
    psb = ver == 2
    r.take(6)
    nchan, h, w, depth, mode = r.u16(), r.u32(), r.u32(), r.u16(), r.u16()
    if not (0 < w <= 300000 and 0 < h <= 300000):
        raise PsdError("Tamanho de imagem inválido.")
    doc = Document(w, h)
    doc.source_info = f"{'PSB' if psb else 'PSD'} {w}x{h} · {depth} bits · " + \
        {0: "bitmap", 1: "tons de cinza", 2: "indexado", 3: "RGB", 4: "CMYK", 7: "multicanal", 8: "duotone", 9: "Lab"}.get(mode, str(mode))
    cm = r.u32()
    cmdata = r.take(cm)
    palette = None
    if mode == 2 and len(cmdata) >= 768:
        p = np.frombuffer(cmdata[:768], np.uint8)
        palette = np.stack([p[0:256], p[256:512], p[512:768]], axis=1)
    rl = r.u32()
    res = r.take(rl)
    doc.resources = res  # guardado só para informação
    transparent_index = None
    q = 0
    while q + 12 <= len(res):
        if res[q:q + 4] != b"8BIM":
            break
        rid = struct.unpack(">H", res[q + 4:q + 6])[0]
        nl = res[q + 6]
        q += 6 + ((nl + 2) & ~1)
        sz = struct.unpack(">I", res[q:q + 4])[0]
        body = res[q + 4:q + 4 + sz]
        q += 4 + ((sz + 1) & ~1)
        if rid == 1047 and len(body) >= 2:
            transparent_index = struct.unpack(">H", body[:2])[0]
        if rid == 1005 and len(body) >= 16:
            doc.dpi = struct.unpack(">I", body[:4])[0] / 65536

    lm_len = r.u64() if psb else r.u32()
    lm_end = r.p + lm_len
    layers_flat: list[tuple[Layer, int]] = []
    merged_alpha_first = False
    if lm_len:
        li_len = r.u64() if psb else r.u32()
        li_end = r.p + li_len
        if li_len:
            layers_flat, merged_alpha_first = _read_layer_info(r, li_end, depth, mode, psb, palette, doc)
        r.p = li_end
        # máscara global
        if r.p + 4 <= lm_end:
            gm = r.u32()
            r.p += gm
        # blocos adicionais globais (camadas 16/32 bits ficam em Lr16/Lr32)
        while r.p + 12 <= lm_end:
            sig = r.take(4)
            if sig not in (b"8BIM", b"8B64"):
                break
            key = r.take(4)
            ln = r.u64() if (psb and key in _PSB_LONG) else r.u32()
            body_end = r.p + ln
            if key in (b"Lr16", b"Lr32", b"Layr") and not layers_flat:
                layers_flat, merged_alpha_first = _read_layer_info(r, body_end, depth, mode, psb, palette, doc)
            r.p = body_end
    r.p = lm_end

    if layers_flat:
        doc.layers = _build_tree(layers_flat)
    else:  # sem camadas: usa a imagem mesclada como "Fundo"
        img = _read_merged(r, w, h, nchan, depth, mode, psb, palette, mode != 3 and False)
        if img is None:
            raise PsdError("O PSD não tem camadas nem imagem mesclada legível.")
        lay = Layer("Fundo", img)
        doc.layers = [lay]
    if mode == 2 and transparent_index is not None:
        pass
    return doc


def _read_layer_info(r: _R, end: int, depth: int, mode: int, psb: bool, palette, doc) -> tuple[list, bool]:
    count = r.i16()
    merged_alpha_first = count < 0
    count = abs(count)
    recs = []
    for _ in range(count):
        t, l, b, rr = r.i32(), r.i32(), r.i32(), r.i32()
        nc = r.u16()
        chans = []
        for _ in range(nc):
            cid = r.i16()
            ln = r.u64() if psb else r.u32()
            chans.append((cid, ln))
        sig = r.take(4)
        if sig != b"8BIM":
            raise PsdError("Registro de camada inválido.")
        blend = r.take(4).decode("latin1")
        opacity, clip, flags, _ = r.u8(), r.u8(), r.u8(), r.u8()
        ex_len = r.u32()
        ex_end = r.p + ex_len
        # máscara
        mask = None
        ml = r.u32()
        m_end = r.p + ml
        if ml >= 20:
            mt, mlft, mb, mr = r.i32(), r.i32(), r.i32(), r.i32()
            mdef, mflags = r.u8(), r.u8()
            # se houver máscara "real" (ml >= 36), a primeira é a vetorial; usamos a do usuário (-2) primeiro
            mask = dict(top=mt, left=mlft, bottom=mb, right=mr, default=mdef, flags=mflags)
        r.p = m_end
        br = r.u32()
        r.p += br
        nl = r.u8()
        name = r.take(nl).decode("latin1", "replace")
        pad = (nl + 1) % 4
        if pad:
            r.p += 4 - pad
        info = {"lsct": None, "keys": []}
        while r.p + 12 <= ex_end:
            s = r.take(4)
            if s not in (b"8BIM", b"8B64"):
                break
            key = r.take(4)
            ln = r.u64() if (psb and key in _PSB_LONG) else r.u32()
            body = r.take(min(ln, ex_end - r.p))
            info["keys"].append(key)
            if key == b"luni" and len(body) >= 4:
                n = struct.unpack(">I", body[:4])[0]
                try:
                    name = body[4:4 + 2 * n].decode("utf-16-be").rstrip("\x00")
                except UnicodeDecodeError:
                    pass
            elif key in (b"lsct", b"lsdk") and len(body) >= 4:
                info["lsct"] = struct.unpack(">I", body[:4])[0]
                if len(body) >= 12 and body[4:8] == b"8BIM":
                    info["group_blend"] = body[8:12].decode("latin1")
        r.p = ex_end
        recs.append(dict(rect=(l, t, rr, b), chans=chans, blend=blend, opacity=opacity, clip=clip,
                         flags=flags, mask=mask, name=name, info=info))
    # dados dos canais, na mesma ordem
    out = []
    warned = set()
    for rec in recs:
        l, t, rr, b = rec["rect"]
        w, h = rr - l, b - t
        cd = {}
        mask_arr = None
        for cid, ln in rec["chans"]:
            ch_end = r.p + ln
            if cid == -2 and rec["mask"]:
                m = rec["mask"]
                mw, mh = m["right"] - m["left"], m["bottom"] - m["top"]
                mask_arr = _read_channel(r, ch_end, mw, mh, depth, psb) if ln >= 2 else None
            elif cid == -3:
                r.p = ch_end
            elif ln >= 2:
                cd[cid] = _read_channel(r, ch_end, w, h, depth, psb)
            else:
                r.p = ch_end
        lsct = rec["info"]["lsct"]
        for k in rec["info"]["keys"]:
            what = _UNRENDERED.get(k)
            if what and what not in warned and lsct not in (1, 2, 3):
                warned.add(what)
        if lsct in (1, 2, 3):
            lay = Layer(rec["name"], None)
            lay.kind = "group" if lsct in (1, 2) else "end"
            lay.expanded = lsct == 1
            lay.blend = rec["info"].get("group_blend", rec["blend"])
        else:
            if w > 0 and h > 0:
                rgb = _to_rgb(cd, mode, w, h, palette)
                a = cd.get(-1)
                if a is None:
                    a = np.full((h, w), 255, np.uint8)
                img = np.dstack([rgb, a])
            else:
                img = np.zeros((0, 0, 4), np.uint8)
            lay = Layer(rec["name"], img, l, t)
            lay.blend = rec["blend"]
            if lay.blend == "pass":
                lay.blend = "norm"
            if rec["info"]["keys"] and any(k in (b"TySh", b"tySh") for k in rec["info"]["keys"]):
                lay.note = "texto do Photoshop (aqui vira pixels)"
        lay.opacity = rec["opacity"]
        lay.clip = bool(rec["clip"])
        lay.visible = not (rec["flags"] & 2)
        lay.lock_alpha = bool(rec["flags"] & 1)
        if mask_arr is not None and rec["mask"] is not None and mask_arr.size:
            m = rec["mask"]
            lay.mask = mask_arr
            lay.mask_x, lay.mask_y = m["left"], m["top"]
            lay.mask_default = m["default"]
            lay.mask_enabled = not (m["flags"] & 2)
        out.append((lay, lsct or 0))
    if warned:
        doc.warnings.append("Este PSD usa " + ", ".join(sorted(warned)) +
                            ": aparece só o que já está gravado nos pixels de cada camada.")
    return out, merged_alpha_first


def _build_tree(flat: list) -> list:
    """Registros do PSD (de baixo para cima, grupos fechados por divisor) -> árvore de camadas."""
    root: list = []
    stack = [root]
    for lay, lsct in flat:
        if lsct == 3:  # divisor: abre um grupo (o cabeçalho vem depois, no topo)
            g = []
            stack.append(g)
        elif lsct in (1, 2):
            children = stack.pop() if len(stack) > 1 else []
            lay.children = children
            stack[-1].append(lay)
        else:
            stack[-1].append(lay)
    while len(stack) > 1:  # divisor sem cabeçalho: solta as camadas
        ch = stack.pop()
        stack[-1].extend(ch)
    return root


def _read_merged(r: _R, w, h, nchan, depth, mode, psb, palette, _unused) -> np.ndarray | None:
    try:
        comp = r.u16()
        rb = _row_bytes(w, depth)
        chans = {}
        if comp == 0:
            for c in range(nchan):
                chans[c] = _depth_to_u8(r.take(rb * h), w * h, depth).reshape(h, w) if depth != 1 else \
                    _read_bits(r.take(rb * h), w, h)
        elif comp == 1:
            counts = [r.u32() if psb else r.u16() for _ in range(nchan * h)]
            for c in range(nchan):
                raw = b"".join(unpackbits(r.take(n), rb) for n in counts[c * h:(c + 1) * h])
                chans[c] = _depth_to_u8(raw, w * h, depth).reshape(h, w) if depth != 1 else _read_bits(raw, w, h)
        else:
            return None
    except PsdError:
        return None
    rgb = _to_rgb(chans, mode, w, h, palette)
    base = {3: 3, 1: 1, 4: 4, 2: 1, 9: 3, 8: 1, 0: 1}.get(mode, 3)
    a = chans.get(base) if nchan > base else None
    if a is None:
        a = np.full((h, w), 255, np.uint8)
    return np.dstack([rgb, a])


def _read_bits(raw, w, h):
    rb = (w + 7) // 8
    a = np.unpackbits(np.frombuffer(raw, np.uint8).reshape(h, rb), axis=1)[:, :w]
    return ((1 - a) * 255).astype(np.uint8)


# ------------------------------------------------------------------ gravação
def _pascal(name: str) -> bytes:
    b = name.encode("latin1", "replace")[:255]
    out = bytes([len(b)]) + b
    while len(out) % 4:
        out += b"\0"
    return out


def _block(key: bytes, body: bytes) -> bytes:
    if len(body) % 2:
        body += b"\0"
    return b"8BIM" + key + struct.pack(">I", len(body)) + body


def _luni(name: str) -> bytes:
    u = name.encode("utf-16-be")
    body = struct.pack(">I", len(u) // 2) + u
    while len(body) % 4:
        body += b"\0"
    return _block(b"luni", body)


def _encode_channel(a: np.ndarray, rle: bool) -> bytes:
    h, w = a.shape
    if w == 0 or h == 0:
        return struct.pack(">H", 0)
    if not rle:
        return struct.pack(">H", 0) + np.ascontiguousarray(a).tobytes()
    rows = [packbits_row(a[y].tobytes()) for y in range(h)]
    return struct.pack(">H", 1) + b"".join(struct.pack(">H", len(x)) for x in rows) + b"".join(rows)


def write_psd(doc: Document, composite: np.ndarray | None = None) -> bytes:
    """Documento -> bytes de um .psd (versão 1, RGB 8 bits)."""
    w, h = doc.width, doc.height
    if w > 30000 or h > 30000:
        raise PsdError("PSD comum vai até 30000 px de lado.")
    if composite is None:
        composite = doc.composite()
    big = w * h > 1_500_000
    recs: list[tuple] = []  # (lay, lsct)

    def walk(items):
        for lay in items:  # de baixo para cima
            if lay.kind == "group":
                recs.append((lay, 3))
                walk(lay.children)
                recs.append((lay, 1 if lay.expanded else 2))
            else:
                recs.append((lay, 0))
    walk(doc.layers)

    head = bytearray()
    chan_data = bytearray()
    for lay, lsct in recs:
        if lsct:
            l = t = b = rr = 0
            chans = [(-1, np.zeros((0, 0), np.uint8)), (0, np.zeros((0, 0), np.uint8)),
                     (1, np.zeros((0, 0), np.uint8)), (2, np.zeros((0, 0), np.uint8))]
        else:
            img = lay.img
            hh, ww = img.shape[:2]
            l, t, rr, b = lay.x, lay.y, lay.x + ww, lay.y + hh
            chans = [(-1, img[..., 3]), (0, img[..., 0]), (1, img[..., 1]), (2, img[..., 2])]
        has_mask = lsct in (0, 1, 2) and lay.mask is not None and lay.mask.size and lsct != 3
        if has_mask:
            chans.append((-2, lay.mask))
        encoded = [(cid, _encode_channel(np.ascontiguousarray(a), not big and a.size < 1_500_000)) for cid, a in chans]
        head += struct.pack(">iiiiH", t, l, b, rr, len(encoded))
        for cid, e in encoded:
            head += struct.pack(">hI", cid, len(e))
        blend = "norm" if lsct == 3 else (lay.blend if lsct == 0 else (lay.blend or "pass"))
        flags = 8 | (0 if lay.visible else 2) | (1 if (lay.lock_alpha and not lsct) else 0)
        if lsct == 3:
            flags |= 16 | 8
        head += b"8BIM" + blend.encode("latin1")[:4].ljust(4) + struct.pack(">BBBB", lay.opacity if lsct != 3 else 255,
                                                                           1 if (lay.clip and not lsct) else 0, flags, 0)
        extra = bytearray()
        if has_mask:
            mh, mw = lay.mask.shape
            extra += struct.pack(">IiiiiBBH", 20, lay.mask_y, lay.mask_x, lay.mask_y + mh, lay.mask_x + mw,
                                 lay.mask_default, 0 if lay.mask_enabled else 2, 0)
        else:
            extra += struct.pack(">I", 0)
        extra += struct.pack(">I", 0)  # faixas de mesclagem
        nm = "</Layer group>" if lsct == 3 else lay.name
        extra += _pascal(nm)
        extra += _luni(nm)
        if lsct:
            body = struct.pack(">I", lsct)
            if lsct in (1, 2):
                body += b"8BIM" + (lay.blend or "pass").encode("latin1")[:4].ljust(4)
            extra += _block(b"lsct", body)
        head += struct.pack(">I", len(extra)) + extra
        for _cid, e in encoded:
            chan_data += e

    li = struct.pack(">h", -len(recs)) + bytes(head) + bytes(chan_data)
    if len(li) % 2:
        li += b"\0"
    li_sec = struct.pack(">I", len(li)) + li
    lm = li_sec + struct.pack(">I", 0)  # sem máscara global
    out = bytearray()
    out += b"8BPS" + struct.pack(">H", 1) + bytes(6) + struct.pack(">HIIHH", 4, h, w, 8, 3)
    out += struct.pack(">I", 0)  # modo de cor
    res = bytearray()
    dpi = int(round((doc.dpi or 72) * 65536))
    body = struct.pack(">IHHIHH", dpi, 1, 1, dpi, 1, 1)
    res += b"8BIM" + struct.pack(">H", 1005) + b"\0\0" + struct.pack(">I", len(body)) + body
    out += struct.pack(">I", len(res)) + res
    out += struct.pack(">I", len(lm)) + lm
    # imagem mesclada (RGBA)
    comp = composite
    rle = not big
    if rle:
        rows = []
        for c in range(4):
            ch = np.ascontiguousarray(comp[..., c])
            rows.extend(packbits_row(ch[y].tobytes()) for y in range(h))
        out += struct.pack(">H", 1) + b"".join(struct.pack(">H", len(x)) for x in rows) + b"".join(rows)
    else:
        out += struct.pack(">H", 0)
        for c in range(4):
            out += np.ascontiguousarray(comp[..., c]).tobytes()
    return bytes(out)
