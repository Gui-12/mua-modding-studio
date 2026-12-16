"""Leitura de arquivos .igb do PC (Alchemy, versões 4 a 8) sem carregar nada do jogo.

Portado das ferramentas do Folv (Folv's MUA Mod Manager 2.0: CharacterModel, PortraitImage,
HudPortraitImport e FeatureIgbNames), com a mesma estrutura de leitura:
  - Model: geometria em pose de repouso + texturas difusas (para o visualizador 3D)
  - Images: imagens embutidas (HUD, tela de loading, ícones) decodificadas para RGBA
  - replace_hud_image: troca os pixels de um HUD existente por um PNG/JPG (mantém formato, tamanho e mipmaps)
  - rename_skin / rename_hud / skin_identity: muda só os nomes internos (igSkin, esqueleto, imagens)

Nada aqui grava arquivo; quem chama decide onde salvar (com backup).
"""
from __future__ import annotations

import re
import struct

import numpy as np

STRING_KIND = "igStringMetaField"
OBJREF_KIND = "igObjectRefMetaField"


class IgbError(Exception):
    pass


def need(ok, msg):
    if not ok:
        raise IgbError(msg)


def align(n: int) -> int:
    return (n + 3) & ~3


class _Field:
    __slots__ = ("offset", "size", "kind")

    def __init__(self, offset, size, kind):
        self.offset, self.size, self.kind = offset, size, kind


class _Type:
    __slots__ = ("name", "parent", "fields")

    def __init__(self, name, parent):
        self.name, self.parent, self.fields = name, parent, {}


class _Record:
    __slots__ = ("id", "start", "end", "type")

    def __init__(self, id_, start, end, type_=None):
        self.id, self.start, self.end, self.type = id_, start, end, type_


class Reader:
    """Lê o esquema (tipos e campos), o diretório e os objetos/blocos de memória de um IGB."""

    def __init__(self, data: bytes, limit: int = 96 * 1024 * 1024):
        need(data is not None and 48 <= len(data) <= limit, "Arquivo IGB vazio ou grande demais.")
        self.b = bytes(data)
        b = self.b
        need(self.word(40) == 0xFADA, "Não é um IGB do PC (little-endian).")
        flags = self.u32(44)
        self.flags = flags
        self.version = flags & 0xFFFF
        need(4 <= self.version <= 9, f"Versão de IGB não suportada ({self.version}); o PC usa 4 a 9.")
        self.real_version = self.version
        if self.version == 9:  # mesma estrutura da 8 (alguns HUDs exportados por ferramentas novas)
            self.version = 8
        self.shift = 1 if self.version <= 5 else 0
        self.types: list[_Type] = []
        self.records: list[_Record] = []
        self.pool: list[str] = []
        if self.version == 8:
            pool_end = self.end(48)
            count = self.word(52)
            at = 56
            need(0 <= count <= 100000, "Tabela de nomes inválida.")
            for _ in range(count):
                n = self.word(at)
                at += 4
                need(0 <= n <= pool_end - at, "Nome inválido na tabela.")
                self.pool.append(b[at:at + n].decode("utf-8", "replace").rstrip("\0"))
                at += n
        p = self.end(48) if self.version == 8 else 48
        mf_end = self.rng(p, self.word(32))
        mf_count = self.word(36)
        need(0 < mf_count <= 2048, "Esquema de campos inválido.")
        names = self.rng(p, mf_count * 12)
        field_names = []
        for i in range(mf_count):
            n = self.word(p + i * 12)
            need(0 < n <= 2048 and names <= mf_end - n, "Nome de campo inválido.")
            field_names.append(self.cname(names, n))
            names += n
        self.mf_names = field_names
        p = self.end(mf_end)
        end = self.rng(p, self.word(8))
        count = self.word(12)
        need(0 < count <= 8192, "Quantidade de tipos inválida.")
        desc = self.rng(p, count * 24)
        for i in range(count):
            n = self.word(p + i * 24)
            f = self.word(p + i * 24 + 12)
            need(0 < n <= 2048 and 0 <= f <= 2048, "Esquema inválido.")
            table = self.rng(desc, n)
            nxt = self.rng(table, f * 6)
            need(nxt <= end, "Esquema truncado.")
            t = _Type(self.cname(desc, n), self.word(p + i * 24 + 16))
            need(-1 <= t.parent < count, "Tipo pai inválido.")
            off = 0
            for j in range(f):
                kind, slot, size = struct.unpack_from("<HHH", b, table + j * 6)
                need(kind < len(field_names), "Tipo de campo inválido.")
                if size:
                    t.fields[slot] = _Field(off, size, field_names[kind])
                off += align(size)
            self.types.append(t)
            desc = nxt
        p = end
        if flags & 0x40000000:
            p = self.end(p)
        if flags & 0x10000000:
            p = self.end(p)
        entry_end = self.rng(p, self.word(0))
        self.dir_start, self.dir_end = p, entry_end   # para quem grava (igbwrite)
        self.index_start = self.index_end = entry_end
        lengths = []
        while p < entry_end:
            t, n = self.word(p), self.word(p + 4)
            need(8 <= n <= entry_end - p and 0 <= t < count and len(lengths) < 100000, "Diretório do IGB inválido.")
            if self.types[t].name == "igMemoryDirEntry":
                lengths.append(self.f(_Record(-1, p, p + n, self.types[t]), 7 + self.shift))
            else:
                lengths.append(-1)
            p += n
        ids = p
        num = len(lengths)
        if self.version >= 6:
            num = self.word(p + 4)
            p = self.end(p)
            self.index_end = p
            need(0 <= num <= 100000 and 8 + num * 2 <= p - ids, "Índice de referências inválido.")
            if flags & 0x80000000:
                p = self.rng(p, 4)
        self.objects_start = p
        self.entry_of: list[int] = []  # registro -> entrada do diretório
        obj = p
        obj_end = self.rng(p, self.word(16))
        self.objects_end = obj_end
        mem = obj_end
        mem_end = self.rng(mem, self.word(24))
        for i in range(num):
            j = struct.unpack_from("<H", b, ids + 8 + i * 2)[0] if self.version >= 6 else i
            need(j < len(lengths), "Referência de diretório inválida.")
            self.entry_of.append(j)
            n = lengths[j]
            if n >= 0:
                r = _Record(i, mem, self.rng(mem, n))
                mem = self.rng(mem, align(n))
                need(mem <= mem_end, "Bloco de memória truncado.")
            else:
                t, n = self.word(obj), self.word(obj + 4)
                need(0 <= t < count and n >= 8, "Objeto inválido.")
                r = _Record(i, obj, self.rng(obj, n), self.types[t])
                obj = r.end
                need(obj <= obj_end, "Objetos truncados.")
            self.records.append(r)

    # ---- primitivas -------------------------------------------------------
    def rng(self, p, n):
        need(p >= 0 and n >= 0 and p + n <= len(self.b), "Faixa de dados inválida no IGB.")
        return p + n

    def word(self, p):
        self.rng(p, 4)
        return struct.unpack_from("<i", self.b, p)[0]

    def u32(self, p):
        self.rng(p, 4)
        return struct.unpack_from("<I", self.b, p)[0]

    def end(self, p):
        n = self.word(p)
        need(n >= 4, "Seção inválida no IGB.")
        return self.rng(p, n)

    def cname(self, p, n):
        self.rng(p, n)
        z = self.b.find(b"\0", p, p + n)
        need(z >= p, "Nome sem terminador no esquema.")
        return self.b[p:z].decode("ascii", "replace")

    def pos(self, r: _Record, slot: int, size: int = 4) -> int:
        need(r is not None and r.type is not None and slot in r.type.fields, "Campo de IGB não suportado.")
        f = r.type.fields[slot]
        p = r.start + 8 + f.offset
        if self.version < 8:  # strings inline deslocam os campos seguintes
            for pre in sorted((x for x in r.type.fields.values() if x.offset < f.offset), key=lambda x: x.offset):
                if pre.kind == STRING_KIND:
                    at = r.start + 8 + pre.offset + (p - r.start - 8 - f.offset)
                    length = self.word(at)
                    need(0 <= length <= r.end - at - 4, "String de objeto inválida.")
                    p += align(pre.size + length) - align(pre.size)
        need(size <= f.size and r.start <= p <= r.end - size, "Objeto truncado.")
        return p

    def f(self, r, slot):
        return self.word(self.pos(r, slot))

    def opt(self, r, slot, fallback):
        return self.f(r, slot) if slot in r.type.fields else fallback

    def flt(self, p):
        self.rng(p, 4)
        return struct.unpack_from("<f", self.b, p)[0]

    def ref(self, i) -> _Record | None:
        if i == -1:
            return None
        need(0 <= i < len(self.records), "Referência de objeto inválida.")
        return self.records[i]

    def mem(self, i) -> _Record:
        r = self.ref(i)
        need(r is not None and r.type is None, "O arquivo aponta para dados externos (geometria/imagem fora dele).")
        return r

    def is_(self, r, name) -> bool:
        if r is None or r.type is None:
            return False
        t = r.type
        for _ in range(len(self.types) + 1):
            if t.name == name:
                return True
            if t.parent < 0:
                return False
            t = self.types[t.parent]
        raise IgbError("Herança de classes cíclica no IGB.")

    def refs(self, r):
        for slot, fd in r.type.fields.items():
            if fd.kind == OBJREF_KIND and fd.size >= 4:
                x = self.ref(self.f(r, slot))
                if x is not None:
                    yield x

    def list_(self, r) -> list[_Record]:
        out = []
        if r is None:
            return out
        need(self.is_(r, "igObjectList"), "Lista de cena não suportada.")
        n = self.f(r, 2 + self.shift)
        need(0 <= n <= 100000, "Lista de cena grande demais.")
        if n == 0:
            return out
        data = self.mem(self.f(r, 4 + self.shift))
        need(n * 4 <= data.end - data.start, "Lista de cena truncada.")
        for i in range(n):
            x = self.ref(self.word(data.start + i * 4))
            if x is not None:
                out.append(x)
        return out

    def of_type(self, name) -> list[_Record]:
        return [r for r in self.records if r.type is not None and r.type.name == name]

    def node_name(self, r) -> str:
        slot = 2 + self.shift
        fd = r.type.fields.get(slot)
        if fd is None or fd.kind != STRING_KIND:
            return ""
        p = self.pos(r, slot)
        n = self.word(p)
        if self.version == 8:
            return self.pool[n] if 0 <= n < len(self.pool) else ""
        need(0 <= n <= r.end - p - 4, "Nome de nó inválido.")
        return "" if n == 0 else self.b[p + 4:p + 4 + n].split(b"\0")[0].decode("utf-8", "replace")

    # ---- imagens ------------------------------------------------------------
    def image_info(self, img) -> dict:
        s = self.shift
        return {"w": self.f(img, 2 + s), "h": self.f(img, 3 + s), "fmt": self.f(img, 11 + s), "order": self.f(img, 6 + s)}

    def decode_image(self, img, max_side: int = 4096) -> np.ndarray:
        """igImage -> matriz (h, w, 4) uint8 RGBA, na ordem em que está gravada (o HUD fica de cabeça para baixo)."""
        s = self.shift
        info = self.image_info(img)
        w, h, fmt, order = info["w"], info["h"], info["fmt"], info["order"]
        need(0 < w <= 4096 and 0 < h <= 4096, "Dimensões de textura inválidas.")
        raw = self.mem(self.f(img, 13 + s))
        data = self.b[raw.start:raw.end]
        palette = None
        if fmt in (65536, 65537):
            clut = self.ref(self.f(img, 17 + s))
            need(self.is_(clut, "igClut") and self.f(clut, 2 + s) == 7, "Paleta de textura não suportada.")
            pr = self.mem(self.f(clut, 5 + s))
            palette = self.b[pr.start:pr.end]
        rgba = decode_pixels(data, w, h, fmt, order, palette)
        if max(w, h) > max_side:
            step = -(-max(w, h) // max_side)
            rgba = rgba[::step, ::step]
        return rgba


# =================================================================== pixels
def _c565(c):
    c = c.astype(np.int32)
    return (c >> 11) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31


def decode_pixels(data: bytes, w: int, h: int, fmt: int, order: int = 0, palette: bytes | None = None) -> np.ndarray:
    """Decodifica os formatos de imagem do Alchemy PC (DXT1/3/5, RGBA, RGB, paleta, 16 bits)."""
    if 13 <= fmt <= 16:
        short = fmt <= 14
        bs = 8 if short else 16
        bw, bh = (w + 3) // 4, (h + 3) // 4
        need(len(data) >= bw * bh * bs, "Textura comprimida truncada.")
        blk = np.frombuffer(data, np.uint8, bw * bh * bs).reshape(bh * bw, bs)
        col = blk[:, 0:8] if short else blk[:, 8:16]
        c0 = col[:, 0].astype(np.int32) | (col[:, 1].astype(np.int32) << 8)
        c1 = col[:, 2].astype(np.int32) | (col[:, 3].astype(np.int32) << 8)
        r0, g0, b0 = _c565(c0)
        r1, g1, b1 = _c565(c1)
        three = (c0 <= c1) if short else np.zeros(len(c0), bool)
        pal = np.zeros((len(c0), 4, 4), np.int32)
        for k, (a, b_) in enumerate(((r0, r1), (g0, g1), (b0, b1))):
            pal[:, 0, k] = a
            pal[:, 1, k] = b_
            pal[:, 2, k] = np.where(three, (a + b_) // 2, (2 * a + b_) // 3)
            pal[:, 3, k] = np.where(three, 0, (a + 2 * b_) // 3)
        pal[:, :, 3] = 255
        pal[:, 3, 3] = np.where(three, 0, 255)
        bits = col[:, 4:8].astype(np.uint32)
        idx = np.zeros((len(c0), 16), np.int32)
        for n in range(16):
            idx[:, n] = (bits[:, n // 4] >> (2 * (n % 4))) & 3
        px = np.take_along_axis(pal, idx[:, :, None].repeat(4, 2), 1)  # (blocks, 16, 4)
        if fmt == 15:
            a = blk[:, 0:8]
            al = np.zeros((len(c0), 16), np.int32)
            for n in range(16):
                al[:, n] = ((a[:, n // 2] >> (4 * (n % 2))) & 15).astype(np.int32) * 17
            px[:, :, 3] = al
        elif fmt == 16:
            aa = blk[:, 0].astype(np.int32)
            ab = blk[:, 1].astype(np.int32)
            ab48 = np.zeros(len(c0), np.uint64)
            for i in range(6):
                ab48 |= blk[:, 2 + i].astype(np.uint64) << np.uint64(8 * i)
            lv = np.zeros((len(c0), 8), np.int32)
            lv[:, 0], lv[:, 1] = aa, ab
            for i in range(2, 8):
                lv[:, i] = np.where(aa > ab, ((8 - i) * aa + (i - 1) * ab) // 7,
                                    ((6 - i) * aa + (i - 1) * ab) // 5 if i < 6 else (0 if i == 6 else 255))
            codes = np.zeros((len(c0), 16), np.int64)
            for n in range(16):
                codes[:, n] = ((ab48 >> np.uint64(3 * n)) & np.uint64(7)).astype(np.int64)
            px[:, :, 3] = np.take_along_axis(lv, codes, 1)
        img = px.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)[:h, :w]
        if order == 100:
            img = img[:, :, [2, 1, 0, 3]]
        return img.astype(np.uint8)
    n = w * h
    a8 = np.frombuffer(data, np.uint8)
    if fmt == 7:
        need(len(a8) >= n * 4, "Textura truncada.")
        return a8[:n * 4].reshape(h, w, 4).copy()
    if fmt == 5:
        need(len(a8) >= n * 3, "Textura truncada.")
        out = np.full((h, w, 4), 255, np.uint8)
        out[:, :, :3] = a8[:n * 3].reshape(h, w, 3)
        return out
    if fmt in (0, 1, 3):
        stride = 2 if fmt == 3 else 1
        need(len(a8) >= n * stride, "Textura truncada.")
        v = a8[:n * stride].reshape(h, w, stride)
        out = np.full((h, w, 4), 255, np.uint8)
        if fmt == 1:
            out[:, :, 3] = v[:, :, 0]
        else:
            out[:, :, 0] = out[:, :, 1] = out[:, :, 2] = v[:, :, 0]
            if fmt == 3:
                out[:, :, 3] = v[:, :, 1]
        return out
    if fmt in (8, 9, 10):
        need(len(a8) >= n * 2, "Textura truncada.")
        q = np.frombuffer(data, "<u2", n).astype(np.int32).reshape(h, w)
        out = np.full((h, w, 4), 255, np.int32)
        if fmt == 8:
            out[..., 0], out[..., 1], out[..., 2], out[..., 3] = (q >> 11) * 255 // 31, ((q >> 6) & 31) * 255 // 31, ((q >> 1) & 31) * 255 // 31, (q & 1) * 255
        elif fmt == 9:
            out[..., 0], out[..., 1], out[..., 2], out[..., 3] = (q >> 12) * 17, ((q >> 8) & 15) * 17, ((q >> 4) & 15) * 17, (q & 15) * 17
        else:
            out[..., 0], out[..., 1], out[..., 2] = (q >> 11) * 255 // 31, ((q >> 5) & 63) * 255 // 63, (q & 31) * 255 // 31
        return out.astype(np.uint8)
    if fmt in (65536, 65537):
        need(palette is not None, "Textura de paleta sem paleta.")
        pal = np.frombuffer(palette, np.uint8)
        pal = pal[:len(pal) // 4 * 4].reshape(-1, 4)
        if fmt == 65536:
            need(len(a8) >= n, "Textura truncada.")
            ix = a8[:n].astype(np.int32)
        else:
            need(len(a8) >= (n + 1) // 2, "Textura truncada.")
            bb = a8[:(n + 1) // 2].astype(np.int32)
            ix = np.empty(len(bb) * 2, np.int32)
            ix[0::2] = bb & 15
            ix[1::2] = bb >> 4
            ix = ix[:n]
        need(ix.max(initial=0) < len(pal), "Paleta de textura inválida.")
        return pal[ix].reshape(h, w, 4).copy()
    raise IgbError(f"Formato de cor de textura não suportado ({fmt}).")


# ==================================================================== modelo 3D
MAX_PREVIEW = 400000  # limite de vértices/triângulos de load_model (maptex aumenta para achar superfícies de mapas)


class Mesh:
    __slots__ = ("pos", "uv", "tris", "tex", "color", "part", "src", "weights", "bidx", "palette", "loc", "bone")

    def __init__(self, pos, uv, tris, tex, color, part=""):
        self.pos, self.uv, self.tris, self.tex, self.color, self.part = pos, uv, tris, tex, color, part
        self.src = None  # (id da lista de atributos, id do igGeometryAttr): onde a malha está pendurada
        self.weights = self.bidx = self.palette = None  # pesos de osso, índices locais e paleta (para animar)
        self.loc = None   # onde estão gravadas: {"pos": (byte, passo), "nrm": (byte, passo) ou None} (para gravar pose)
        self.bone = None  # nome do osso quando a malha é rígida, presa a um igModelViewMatrixBoneSelect


class Model:
    """Geometria em pose de repouso (bind pose) de uma skin, mannequin, HUD ou acessório."""

    def __init__(self):
        self.meshes: list[Mesh] = []
        self.version = 0
        self.vertices = self.triangles = self.textures = 0
        self.warnings: list[str] = []
        self.center = np.zeros(3, np.float32)
        self.radius = 1.0
        self.front_yaw = 0.0

    @property
    def summary(self) -> str:
        return f"{self.vertices:,} vértices · {self.triangles:,} triângulos · {self.textures} texturas · IGB v{self.version}".replace(",", ".")


def load_model(data: bytes) -> Model:
    return _ModelReader(data).read()


class _ModelReader(Reader):
    def read(self) -> Model:
        m = Model()
        m.version = self.real_version
        self.added, self.surfaces, self.walks = set(), {}, 0
        self._bones: list[str] = []
        self._loc = None
        self.warns: list[str] = []
        roots = []
        for r in self.records:
            if self.is_(r, "igSkin"):
                for c in self.refs(r):
                    if self.is_(c, "igNode"):
                        roots.append(c)
                        break
        if not roots:
            for r in self.records:
                if self.is_(r, "igSceneInfo"):
                    for c in self.refs(r):
                        if self.is_(c, "igNode"):
                            roots.append(c)
                            break
        if not roots:
            nodes = [r for r in self.records if self.is_(r, "igNode")]
            kids = {c.id for n in nodes for c in self.children(n)}
            roots = [n for n in nodes if n.id not in kids]
        for root in roots:
            self.walk(root, None, (220, 217, 211, 255), m, set(), 0, "", None)
        need(m.meshes, "Nenhuma geometria de PC encontrada (arquivos só de animação ou de console não têm o que mostrar).")
        allp = np.concatenate([x.pos for x in m.meshes])
        lo, hi = allp.min(0), allp.max(0)
        m.front_yaw = 0.0 if (hi[0] - lo[0]) > (hi[1] - lo[1]) else -90.0
        m.center = (lo + hi) / 2
        m.radius = float(np.linalg.norm(hi - lo) / 2)
        need(m.radius > 1e-5, "O modelo não tem tamanho visível.")
        m.textures = len(self.surfaces)
        m.warnings = list(dict.fromkeys(self.warns))[:4]
        return m

    def children(self, n):
        for r in self.refs(n):
            if self.is_(r, "igNode"):
                yield r
            elif self.is_(r, "igObjectList"):
                for x in self.list_(r):
                    if self.is_(x, "igNode"):
                        yield x

    def walk(self, node, texture, color, m: Model, anc: set, depth: int, part: str, palette=None):
        self.walks += 1
        if self.is_(node, "igBlendMatrixSelect"):  # paleta de ossos das malhas abaixo deste nó
            for k, fd in sorted(node.type.fields.items()):
                if fd.kind == OBJREF_KIND:
                    try:
                        lst = self.ref(self.f(node, k))
                    except IgbError:
                        continue
                    if lst is not None and self.is_(lst, "igIntList"):
                        cnt = self.f(lst, 2 + self.shift)
                        if cnt > 0:
                            mm = self.mem(self.f(lst, 4 + self.shift))
                            palette = np.frombuffer(self.b, "<i4", cnt, mm.start).astype(np.int64)
                        break
        try:
            nm = self.node_name(node)
        except IgbError:
            nm = ""
        if nm and nm.lower() not in ("scene root", "root") and not nm.lower().startswith("igactor"):
            part = nm
        need(depth <= 128 and self.walks <= 100000, "Cena complexa demais.")
        need(node.id not in anc, "Cena cíclica.")
        anc.add(node.id)
        boned = self.is_(node, "igModelViewMatrixBoneSelect")
        if boned:
            self._bones.append(nm)
        if self.is_(node, "igAttrSet"):
            if "_outline" in nm.lower():
                anc.discard(node.id)
                return
            attrs = []
            holder = {}
            for r in self.refs(node):
                if self.is_(r, "igAttr"):
                    attrs.append(r)
                elif self.is_(r, "igObjectList"):
                    for x in self.list_(r):
                        if self.is_(x, "igAttr"):
                            attrs.append(x)
                            holder[x.id] = r.id
            for a in attrs:
                if self.is_(a, "igTextureBindAttr") and self.f(a, 5) == 0:
                    texture = self.ref(self.f(a, 4))
                if self.is_(a, "igMaterialAttr"):
                    p = self.pos(a, 5, 16)
                    color = tuple(int(max(0.0, min(1.0, self.flt(p + 4 * k))) * 255) for k in range(3)) + (255,)
            for a in attrs:
                if (self.is_(a, "igGeometryAttr") or self.is_(a, "igGeometryAttr2")) and a.id not in self.added:
                    self.added.add(a.id)
                    try:
                        mesh = self.geometry(a)
                    except IgbError as e:  # uma parte estranha não impede de ver o resto
                        self.warns.append("Uma parte do modelo foi pulada: " + str(e))
                        continue
                    mesh.color = color
                    mesh.part = part or "corpo"
                    if mesh.weights is not None and palette is not None:
                        mesh.palette = palette
                    mesh.src = (holder.get(a.id), a.id)
                    mesh.bone = self._bones[-1] if self._bones else None
                    if texture is not None:
                        try:
                            mesh.tex = self.texture(texture)
                        except IgbError as e:
                            self.warns.append("Uma textura embutida não pôde ser lida: " + str(e))
                    else:
                        self.warns.append("Algumas partes não têm textura embutida e aparecem na cor do material.")
                    m.meshes.append(mesh)
                    m.vertices += len(mesh.pos)
                    m.triangles += len(mesh.tris)
                    need(m.vertices <= MAX_PREVIEW and m.triangles <= MAX_PREVIEW, "Modelo grande demais para a pré-visualização.")
        for c in list(self.children(node)):
            self.walk(c, texture, color, m, anc, depth + 1, part, palette)
        if boned:
            self._bones.pop()
        anc.discard(node.id)

    def geometry(self, attr) -> Mesh:
        va = ia = pla = None
        for r in self.refs(attr):
            if self.is_(r, "igVertexArray") or self.is_(r, "igVertexArray2"):
                va = r
            elif self.is_(r, "igIndexArray"):
                ia = r
            elif self.is_(r, "igPrimLengthArray"):
                pla = r
        need(va is not None, "Uma malha não tem vértices.")
        pos, uv = self.vertices2(va) if self.is_(va, "igVertexArray2") else self.vertices1(va)
        nv = len(pos)
        need(0 < nv <= 200000, "Quantidade de vértices inválida.")
        s = self.shift
        if ia is not None:
            n = self.f(ia, 3 + s)
            need(0 < n <= 1200000, "Quantidade de índices inválida.")
            raw = self.mem(self.f(ia, 2 + s))
            need(n * 2 <= raw.end - raw.start, "Índices truncados.")
            ids = np.frombuffer(self.b, "<u2", n, raw.start).astype(np.int64)
            need(ids.max(initial=0) < nv, "Triângulo aponta para vértice inexistente.")
        else:
            ids = np.arange(nv, dtype=np.int64)
        prim = self.f(attr, 7 if self.is_(attr, "igGeometryAttr2") else 6)
        if prim == 3:
            need(len(ids) % 3 == 0, "Lista de triângulos incompleta.")
            tris = ids.reshape(-1, 3)
        elif prim == 4:
            strips = []
            if pla is not None:
                n = self.f(pla, 3 + s)
                bits = self.opt(pla, 4 + s, 32)
                need(0 <= n <= 100000 and bits in (16, 32), "Formato de tiras não suportado.")
                raw = self.mem(self.f(pla, 2 + s))
                size = bits // 8
                need(n * size <= raw.end - raw.start, "Tiras truncadas.")
                strips = list(np.frombuffer(self.b, "<u2" if size == 2 else "<i4", n, raw.start))
            else:
                strips = [len(ids)]
            out = []
            at = 0
            for ln in strips:
                ln = int(ln)
                need(0 <= ln <= len(ids) - at, "Tamanho de tira inválido.")
                if ln >= 3:
                    seg = ids[at:at + ln]
                    j = np.arange(2, ln)
                    a, d, c = seg[j - 2], seg[j - 1], seg[j]
                    ok = (a != c) & (a != d) & (c != d)
                    even = (j & 1) == 0
                    t0 = np.where(even, a, d)
                    t1 = np.where(even, d, a)
                    out.append(np.stack([t0, t1, c], 1)[ok])
                at += ln
            need(at == len(ids), "As tiras não cobrem os índices.")
            tris = np.concatenate(out) if out else np.zeros((0, 3), np.int64)
        else:
            raise IgbError("Tipo de primitiva da malha não suportado.")
        mesh = Mesh(pos, uv, tris.astype(np.int32), None, (200, 200, 200, 255))
        mesh.weights, mesh.bidx = getattr(self, "_skin", (None, None))
        self._skin = (None, None)
        mesh.loc, self._loc = self._loc, None
        return mesh

    def _floats(self, raw, n, stride, start, comps):
        need(n * stride <= raw.end - raw.start, "Dados de vértice truncados.")
        arr = np.frombuffer(self.b, np.uint8, n * stride, raw.start).reshape(n, stride)
        v = arr[:, start:start + 4 * comps].copy().view("<f4").reshape(n, comps).astype(np.float32)
        need(np.all(np.isfinite(v)) and np.all(np.abs(v) < 1e7), "Coordenadas de vértice inválidas.")
        return v

    def vertices1(self, va):
        s = self.shift
        n = self.f(va, 3 + s)
        need(0 < n <= 200000, "Quantidade de vértices inválida.")
        raw = self.mem(self.f(va, 2 + s))
        length = raw.end - raw.start
        external = length == (76 if self.version <= 5 else 80)
        if external:
            for i in range(length // 4):
                rid = self.word(raw.start + i * 4)
                if rid != -1 and (rid < 0 or rid >= len(self.records) or self.records[rid].type is not None):
                    external = False
                    break
        uv = None
        self._skin = (None, None)
        fmt0 = self.opt(va, 6 + s, 0)
        if external:
            pr = self.mem(self.word(raw.start))
            pos = self._floats(pr, n, 12, 0, 3)
            nr = self.word(raw.start + 4)
            nloc = None
            if nr != -1:
                nm_ = self.mem(nr)
                if nm_.end - nm_.start >= n * 12:
                    nloc = (nm_.start, 12)
            self._loc = {"pos": (pr.start, 12), "nrm": nloc}
            u = self.word(raw.start + 11 * 4)
            if u != -1:
                uv = self._floats(self.mem(u), n, 8, 0, 2)
            nw, ni = (fmt0 >> 4) & 15, (fmt0 >> 8) & 15
            if nw and ni:  # pesos e índices de osso ficam em blocos próprios
                try:
                    wr, ir = self.mem(self.f(va, 7 + s)), self.mem(self.f(va, 8 + s))
                    if wr.end - wr.start >= n * nw * 4 and ir.end - ir.start >= n * ni:
                        w = np.frombuffer(self.b, "<f4", n * nw, wr.start).reshape(n, nw).astype(np.float64)
                        ix = np.frombuffer(self.b, np.uint8, n * ni, ir.start).reshape(n, ni).astype(np.int64)
                        k = min(nw, ni)
                        self._skin = (w[:, :k], ix[:, :k])
                except IgbError:
                    pass
        else:
            fmt = self.f(va, 6 + s)
            need((fmt & 1) != 0 and length % n == 0, "Vértices compactados não suportados.")
            stride = length // n
            weights, indices, sets = (fmt >> 4) & 15, (fmt >> 8) & 15, (fmt >> 16) & 15
            off = 12 + (12 if fmt & 2 else 0) + (4 if fmt & 4 else 0) + weights * 4 + indices
            need(off + sets * 8 <= stride <= 512, "Passo de vértice não suportado.")
            pos = self._floats(raw, n, stride, 0, 3)
            self._loc = {"pos": (raw.start, stride), "nrm": (raw.start + 12, stride) if fmt & 2 else None}
            if sets > 0:
                uv = self._floats(raw, n, stride, off, 2)
            if weights and indices:
                wo = 12 + (12 if fmt & 2 else 0) + (4 if fmt & 4 else 0)
                arr = np.frombuffer(self.b, np.uint8, n * stride, raw.start).reshape(n, stride)
                w = arr[:, wo:wo + 4 * weights].copy().view("<f4").reshape(n, weights).astype(np.float64)
                ix = arr[:, wo + 4 * weights:wo + 4 * weights + indices].astype(np.int64)
                k = min(weights, indices)
                self._skin = (w[:, :k], ix[:, :k])
        if uv is None:
            self.warns.append("Algumas partes não têm coordenadas de textura.")
            uv = np.zeros((n, 2), np.float32)
        return pos, uv

    def vertices2(self, va):
        s = self.shift
        comps = self.list_(self.ref(self.f(va, 3 + s)))
        posr = uvr = None
        for c in comps:
            if self.is_(c, "igVertexData"):
                k = self.f(c, 4 + s)
                if k == 1:
                    posr = c
                elif k == 4 and uvr is None:
                    uvr = c
        need(posr is not None, "Vértices compactados de console não são suportados.")
        lst = self.ref(self.f(posr, 3 + s))
        need(self.is_(lst, "igVec3fList"), "Formato de posição não suportado.")
        n = self.f(lst, 2 + s)
        need(0 < n <= 200000, "Quantidade de vértices inválida.")
        pm = self.mem(self.f(lst, 4 + s))
        pos = self._floats(pm, n, 12, 0, 3)
        nloc = None
        for c in comps:  # normais: tipo 2 ou 3 conforme o exportador (as de comprimento 1)
            if self.is_(c, "igVertexData") and self.f(c, 4 + s) in (2, 3):
                nl = self.ref(self.f(c, 3 + s))
                if self.is_(nl, "igVec3fList") and self.f(nl, 2 + s) == n:
                    st = self.mem(self.f(nl, 4 + s)).start
                    smp = np.frombuffer(self.b, "<f4", min(n, 256) * 3, st).reshape(-1, 3)
                    if abs(float(np.linalg.norm(smp, axis=1).mean()) - 1.0) < 0.05:
                        nloc = (st, 12)
                        break
        self._loc = {"pos": (pm.start, 12), "nrm": nloc}
        self._skin = self._skin2(comps, n)
        if uvr is not None:
            lst = self.ref(self.f(uvr, 3 + s))
            need(self.is_(lst, "igVec2fList") and self.f(lst, 2 + s) == n, "Formato de UV não suportado.")
            uv = self._floats(self.mem(self.f(lst, 4 + s)), n, 8, 0, 2)
        else:
            self.warns.append("Algumas partes não têm coordenadas de textura.")
            uv = np.zeros((n, 2), np.float32)
        return pos, uv

    def _skin2(self, comps, n):
        """Pesos e índices de osso no formato novo (igVertexArray2): cada um num igVertexData próprio,
        tipo 5 = pesos (igFloatList) e tipo 6 = índices (igUnsignedCharList), 'k' valores por vértice."""
        s = self.shift
        got = {}
        for c in comps:
            if not self.is_(c, "igVertexData"):
                continue
            kind = self.f(c, 4 + s)
            if kind not in (5, 6) or kind in got:
                continue
            try:
                lst = self.ref(self.f(c, 3 + s))
                if lst is None:
                    continue
                total = self.f(lst, 2 + s)
                k = self.opt(c, 6 + s, 0) or (total // n if n else 0)
                if not (1 <= k <= 8) or total != n * k:
                    continue
                m = self.mem(self.f(lst, 4 + s))
                if kind == 5 and self.is_(lst, "igFloatList") and m.end - m.start >= total * 4:
                    got[5] = np.frombuffer(self.b, "<f4", total, m.start).reshape(n, k).astype(np.float64)
                elif kind == 6 and m.end - m.start >= total:
                    got[6] = np.frombuffer(self.b, np.uint8, total, m.start).reshape(n, k).astype(np.int64)
            except IgbError:
                continue
        if 5 in got and 6 in got:
            k = min(got[5].shape[1], got[6].shape[1])
            return got[5][:, :k], got[6][:, :k]
        return None, None

    def texture(self, tex):
        need(self.is_(tex, "igTextureAttr"), "Ligação de textura não suportada.")
        img = self.ref(self.f(tex, 12))
        need(self.is_(img, "igImage"), "Sem imagem difusa embutida.")
        if img.id not in self.surfaces:
            self.surfaces[img.id] = self.decode_image(img, 1024)
        return self.surfaces[img.id]


# ====================================================================== imagens
def images(data: bytes) -> list[tuple[str, np.ndarray]]:
    """Todas as imagens principais do arquivo (sem os mipmaps), como RGBA na orientação de exibição."""
    r = Reader(data)
    mips = set()
    for t in r.of_type("igTextureAttr"):
        try:
            mid = r.f(t, 16)
        except IgbError:
            continue
        if mid != -1:
            try:
                ml = r.ref(mid)
                n = r.f(ml, 2 + r.shift)
                if n > 0:
                    lst = r.mem(r.f(ml, 4 + r.shift))
                    for i in range(n):
                        mips.add(r.word(lst.start + i * 4))
            except IgbError:
                pass
    out = []
    for img in r.of_type("igImage"):
        if img.id in mips:
            continue
        try:
            rgba = r.decode_image(img, 2048)
        except IgbError:
            continue
        info = r.image_info(img)
        out.append((f"{info['w']}x{info['h']} formato {info['fmt']}", rgba[::-1].copy()))
    return out


def is_skin(data: bytes) -> bool:
    try:
        return bool(Reader(data).of_type("igSkin"))
    except IgbError:
        return False


def hud_portrait(data: bytes) -> np.ndarray:
    """Imagem difusa de um HUD (hud_head_XXXX.igb) na orientação certa, RGBA."""
    r = Reader(data)
    bind = next((x for x in r.of_type("igTextureBindAttr") if r.f(x, 5) == 0), None)
    if bind is not None:
        tex = r.ref(r.f(bind, 4))
        need(r.is_(tex, "igTextureAttr"), "Referência de HUD inválida.")
        img = r.ref(r.f(tex, 12))
    else:
        img = next(iter(r.of_type("igImage")), None)
    need(img is not None and r.is_(img, "igImage"), "Este IGB não tem imagem.")
    return r.decode_image(img)[::-1].copy()


def card_crop(rgba: np.ndarray, width: int = 144, height: int = 118) -> np.ndarray:
    """Recorte do HUD do jeito que o jogo mostra no cartão do personagem (centro um pouco abaixo do meio)."""
    h, w = rgba.shape[:2]
    aspect = width * h / (height * w)
    vs = min(0.71, 0.79 / aspect)
    us = vs * aspect
    xs = np.clip(((0.5 + ((np.arange(width) + 0.5) / width - 0.5) * us) * w).astype(int), 0, w - 1)
    # a imagem já está na orientação de exibição: o centro do Folv (0.53 de baixo para cima) vira 0.47 daqui
    ys = np.clip(((0.47 + ((np.arange(height) + 0.5) / height - 0.5) * vs) * h).astype(int), 0, h - 1)
    return rgba[ys][:, xs]


# ============================================================ trocar imagem do HUD
def _hud_images(r: Reader) -> list[dict]:
    need(r.of_type("igSceneInfo") and any(t.type.name.startswith("igGeometryAttr") for t in r.records if t.type)
         and not r.of_type("igSkin"), "Escolha um HUD pronto para o jogo (não uma skin nem uma textura solta).")
    s = r.shift
    binds = [x for x in r.of_type("igTextureBindAttr") if r.f(x, 5) == 0]
    need(binds, "O HUD não tem textura difusa.")
    texs = list({r.f(b, 4) for b in binds})
    need(len(texs) == 1, "Este HUD tem várias texturas; use um HUD comum.")
    tex = r.ref(texs[0])
    need(r.is_(tex, "igTextureAttr"), "Referência de HUD inválida.")
    return _texture_levels(r, tex, 1024)


def _texture_levels(r: Reader, tex, max_side: int = 4096, only: bool = True) -> list[dict]:
    """A imagem de uma igTextureAttr e os mipmaps dela, com onde ficam os pixels (para regravar no lugar)."""
    s = r.shift
    imgs = [r.ref(r.f(tex, 12))]
    mid = r.f(tex, 16)
    if mid != -1:
        ml = r.ref(mid)
        n = r.f(ml, 2 + s)
        need(0 <= n <= 12, "Quantidade de mipmaps inválida.")
        if n:
            lst = r.mem(r.f(ml, 4 + s))
            need(n * 4 <= lst.end - lst.start, "Lista de mipmaps truncada.")
            imgs += [r.ref(r.word(lst.start + i * 4)) for i in range(n)]
    need(len({i.id for i in imgs}) == len(imgs) and (not only or len(r.of_type("igImage")) == len(imgs)),
         "O arquivo tem camadas de imagem extras; use um arquivo comum do jogo.")
    need(r.f(tex, 15) == len(imgs), "A textura e os mipmaps não batem.")
    out, used = [], set()
    for img in imgs:
        need(r.is_(img, "igImage"), "Referência de imagem inválida.")
        w, h, fmt, order = r.f(img, 2 + s), r.f(img, 3 + s), r.f(img, 11 + s), r.f(img, 6 + s)
        need(0 < w <= max_side and 0 < h <= max_side and order in (0, 100, 101), "Tamanho ou ordem de imagem não suportados.")
        need(fmt in (5, 7, 13, 14, 15, 16, 65536, 65537), f"Este formato de pixel ({fmt}) não pode ser convertido.")
        px = r.mem(r.f(img, 13 + s))
        if 13 <= fmt <= 16:
            expected = ((w + 3) // 4) * ((h + 3) // 4) * (8 if fmt <= 14 else 16)
        elif fmt == 65536:
            expected = w * h
        elif fmt == 65537:
            expected = (w * h + 1) // 2
        else:
            expected = w * h * (4 if fmt == 7 else 3)
        need(px.end - px.start == expected and r.f(img, 12 + s) == expected and px.start not in used,
             "O arquivo guarda a imagem de um jeito não suportado.")
        used.add(px.start)
        pal = None
        if fmt in (65536, 65537):
            clut = r.ref(r.f(img, 17 + s))
            need(r.is_(clut, "igClut") and r.f(clut, 2 + s) == 7, "Paleta de HUD não suportada.")
            pal = r.mem(r.f(clut, 5 + s))
            cnt = 256 if fmt == 65536 else 16
            need(pal.end - pal.start == cnt * 4 and pal.start not in used, "Paleta compartilhada entre imagens.")
            used.add(pal.start)
        out.append({"w": w, "h": h, "fmt": fmt, "order": order, "px": px, "pal": pal})
    return out


def hud_check(data: bytes) -> None:
    """Valida que é um HUD que o jogo (e esta ferramenta) entende."""
    _hud_images(Reader(data))
    hud_portrait(data)


def replace_hud_image(template: bytes, image) -> bytes:
    """Troca a imagem de um HUD existente por outra (PIL.Image). Mantém cena, nomes, formato e tamanhos."""
    from PIL import Image, ImageOps
    r = Reader(template)
    out = _encode_levels(template, _hud_images(r), image, True)
    hud_check(out)
    return out


def _encode_levels(template: bytes, targets: list[dict], image, crop: bool, flip: bool = True, old=None) -> bytes:
    """Grava a imagem (orientação de exibição) em cada nível, no formato e tamanho que já estavam no arquivo.
    crop=True recorta para preencher (como o Folv faz no HUD); False estica para o tamanho exato.
    old = imagem principal atual (ordem gravada): no nível principal em DXT, os blocos 4x4 que não mudaram ficam
    com os bytes originais (regravar comprimido de novo estraga um pouco a cor de quem nem foi mexido)."""
    from PIL import Image, ImageOps
    out = bytearray(template)
    src = image.convert("RGBA")
    for t in targets:
        w, h = t["w"], t["h"]
        fit = ImageOps.fit(src, (w, h), Image.LANCZOS, centering=(0.5, 0.5)) if crop else src.resize((w, h), Image.LANCZOS)
        if flip:  # HUD, loading e ícones são gravados de baixo para cima (as texturas de skin não)
            fit = fit.transpose(Image.FLIP_TOP_BOTTOM)
        px = np.asarray(fit, np.uint8)
        fmt = t["fmt"]
        if fmt in (5, 7):
            body = px if fmt == 7 else px[:, :, :3]
            out[t["px"].start:t["px"].end] = body.tobytes()
        elif fmt in (65536, 65537):
            n = 256 if fmt == 65536 else 16
            q = fit.quantize(colors=n, method=Image.FASTOCTREE)
            pal = q.getpalette("RGBA") if hasattr(q, "getpalette") else None
            pal = list(pal or [])[: n * 4]
            pal += [0] * (n * 4 - len(pal))
            out[t["pal"].start:t["pal"].end] = bytes(pal)
            ix = np.asarray(q, np.uint8).reshape(-1)
            if fmt == 65536:
                out[t["px"].start:t["px"].end] = ix.tobytes()
            else:
                if len(ix) % 2:
                    ix = np.append(ix, 0)
                out[t["px"].start:t["px"].end] = ((ix[0::2] & 15) | ((ix[1::2] & 15) << 4)).astype(np.uint8).tobytes()
        else:
            enc = encode_dxt(px, fmt, t["order"] == 100)
            if old is not None and old.shape[:2] == (h, w) and h % 4 == 0 and w % 4 == 0:
                enc = _keep_blocks(enc, template[t["px"].start:t["px"].end], px, old, 8 if fmt in (13, 14) else 16)
            out[t["px"].start:t["px"].end] = enc
    return bytes(out)


def _keep_blocks(new: bytes, orig: bytes, px: np.ndarray, old: np.ndarray, bs: int) -> bytes:
    """Blocos 4x4 iguais aos de antes voltam a ter os bytes originais (blocos em ordem de linha)."""
    h, w = px.shape[:2]
    if len(new) != len(orig) or len(new) != (h // 4) * (w // 4) * bs:
        return new
    a = np.asarray(px, np.uint8)[..., :4]
    b = np.asarray(old, np.uint8)[..., :4]
    same = (a == b).all(-1).reshape(h // 4, 4, w // 4, 4).all(axis=(1, 3)).reshape(-1)
    if not same.any():
        return new
    n = np.frombuffer(new, np.uint8).reshape(-1, bs).copy()
    n[same] = np.frombuffer(orig, np.uint8).reshape(-1, bs)[same]
    return n.tobytes()


# ============================================== texturas soltas (loading, ícones)
def _single_texture(r: Reader):
    texs = r.of_type("igTextureAttr")
    need(texs, "O arquivo não tem textura.")
    need(len(texs) == 1, "O arquivo tem várias texturas; esta ferramenta troca arquivos de uma imagem só.")
    return texs[0]


def texture_rgba(data: bytes) -> np.ndarray:
    """Imagem principal de uma textura .igb (tela de loading, folha de ícones), na orientação de exibição."""
    r = Reader(data)
    img = r.ref(r.f(_single_texture(r), 12))
    need(r.is_(img, "igImage"), "Textura sem imagem.")
    return r.decode_image(img)[::-1].copy()


def texture_size(data: bytes) -> tuple[int, int]:
    r = Reader(data)
    lv = _texture_levels(r, _single_texture(r))
    return lv[0]["w"], lv[0]["h"]


def replace_texture(template: bytes, image, crop: bool = True) -> bytes:
    """Troca a imagem de uma textura .igb (loading, ícones) mantendo formato, tamanho, mipmaps e o resto do arquivo."""
    r = Reader(template)
    out = _encode_levels(template, _texture_levels(r, _single_texture(r)), image, crop)
    texture_rgba(out)
    return out


def _pack565(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return ((r * 31 + 127) // 255 << 11) | ((g * 63 + 127) // 255 << 5) | ((b * 31 + 127) // 255)


def encode_dxt(px: np.ndarray, fmt: int, swap: bool) -> bytes:
    """Codificador DXT1/3/5 simples (mesma ideia do Folv: par de cores mais distante dentro do bloco)."""
    h, w = px.shape[:2]
    if h > 256 and w * h > 256 * 1024:  # em faixas (a ordem dos blocos é linha a linha), para não gastar memória
        return b"".join(encode_dxt(px[y:y + 256], fmt, swap) for y in range(0, h, 256))
    bw, bh = (w + 3) // 4, (h + 3) // 4
    pad = np.zeros((bh * 4, bw * 4, 4), np.int32)
    pad[:h, :w] = px
    if h < bh * 4:
        pad[h:, :w] = px[-1:, :]
    if w < bw * 4:
        pad[:, w:] = pad[:, w - 1:w]
    blocks = pad.reshape(bh, 4, bw, 4, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4)
    nb = len(blocks)
    rgb = blocks[:, :, :3].copy()
    if swap:
        rgb = rgb[:, :, ::-1]
    alpha = blocks[:, :, 3]
    transparent = (alpha < 128).any(1) if fmt == 14 else np.zeros(nb, bool)
    valid = ~((alpha < 128) & transparent[:, None])
    # par de cores do bloco: extremos ao longo do canal de maior variação (rápido mesmo em 2048x1024)
    big = np.int64(1) << 40
    spread = np.where(valid[:, :, None], rgb, 0).max(1) - np.where(valid[:, :, None], rgb, 255).min(1)
    axis = spread.argmax(1)
    proj = np.take_along_axis(rgb, axis[:, None, None].repeat(16, 1), 2)[:, :, 0] * 1024 + rgb.sum(2)
    i0 = np.where(valid, proj, -big).argmax(1)
    i1 = np.where(valid, proj, big).argmin(1)
    c0 = _pack565(rgb[np.arange(nb), i0])
    c1 = _pack565(rgb[np.arange(nb), i1])
    lo, hi = np.minimum(c0, c1), np.maximum(c0, c1)
    c0 = np.where(transparent, lo, hi)
    c1 = np.where(transparent, hi, lo)
    same = (c0 == c1) & ~transparent
    c0 = np.where(same & (c0 < 65535), c0 + 1, c0)
    c1 = np.where(same & (c0 == 65535) & (c1 == 65535), c1 - 1, c1)

    def dec(c):
        return np.stack([(c >> 11) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31], -1)
    e0, e1 = dec(c0), dec(c1)
    pal = np.stack([e0, e1,
                    np.where(transparent[:, None], (e0 + e1) // 2, (2 * e0 + e1) // 3),
                    np.where(transparent[:, None], 0, (e0 + 2 * e1) // 3)], 1)  # (nb,4,3)
    dist = ((rgb[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)  # (nb,16,4)
    dist[:, :, 3] = np.where(transparent[:, None], 1 << 40, dist[:, :, 3])
    idx = dist.argmin(2)
    idx = np.where(~valid, 3, idx)
    bits = np.zeros(nb, np.int64)
    for i in range(16):
        bits |= idx[:, i].astype(np.int64) << (2 * i)
    color = np.zeros((nb, 8), np.uint8)
    color[:, 0], color[:, 1] = c0 & 255, c0 >> 8
    color[:, 2], color[:, 3] = c1 & 255, c1 >> 8
    for i in range(4):
        color[:, 4 + i] = (bits >> (8 * i)) & 255
    if fmt <= 14:
        return color.tobytes()
    ab = np.zeros((nb, 8), np.uint8)
    if fmt == 15:
        q = (alpha + 8) // 17
        for i in range(8):
            ab[:, i] = q[:, 2 * i] | (q[:, 2 * i + 1] << 4)
    else:
        a_hi, a_lo = alpha.max(1), alpha.min(1)
        lv = np.zeros((nb, 8), np.int64)
        lv[:, 0], lv[:, 1] = a_hi, a_lo
        for i in range(2, 8):
            lv[:, i] = np.where(a_hi > a_lo, ((8 - i) * a_hi + (i - 1) * a_lo) // 7,
                                ((6 - i) * a_hi + (i - 1) * a_lo) // 5 if i < 6 else (0 if i == 6 else 255))
        code = np.abs(alpha[:, :, None] - lv[:, None, :]).argmin(2).astype(np.uint64)
        ab48 = np.zeros(nb, np.uint64)
        for i in range(16):
            ab48 |= code[:, i] << np.uint64(3 * i)
        ab[:, 0], ab[:, 1] = a_hi, a_lo
        for i in range(6):
            ab[:, 2 + i] = ((ab48 >> np.uint64(8 * i)) & np.uint64(255)).astype(np.uint8)
    return np.concatenate([ab, color], 1).tobytes()


# ============================================================== nomes internos
class _NameParser:
    """Percorre os objetos e anota cada campo string (para reescrever nomes sem tocar no resto)."""

    def __init__(self, data: bytes):
        self.r = r = Reader(data)
        self.data = r.b
        self.items = []  # (start, end, typename, [names])
        p = r.objects_start
        while p < r.objects_end:
            t, n = r.word(p), r.word(p + 4)
            need(0 <= t < len(r.types) and n >= 8 and p <= r.objects_end - n, "Objeto de IGB inválido.")
            typ = r.types[t]
            names = []
            at = p + 8  # campos na ordem do esquema; os de tamanho 0 não ocupam espaço
            for slot, kind, size in self._layout(t):
                if size == 0:
                    continue
                need(at <= p + n - size, "Campo de IGB truncado.")
                if kind == STRING_KIND:
                    need(size == 4, "Formato de string não suportado.")
                    v = r.word(at)
                    if r.version == 8:
                        need(v == -1 or 0 <= v < len(r.pool), "Índice de nome inválido.")
                        text = "" if v < 0 else r.pool[v]
                        ln = 4
                    else:
                        need(0 <= v <= 65536 and at + 4 <= p + n - v, "Nome inline inválido.")
                        text = "" if v == 0 else r.b[at + 4:at + 4 + v].split(b"\0")[0].decode("utf-8", "replace")
                        ln = 4 + align(v)
                    names.append({"at": at, "len": ln, "slot": slot, "value": text, "next": None})
                    at += ln
                else:
                    at += align(size)
            need(at <= p + n, "Campos do objeto inválidos.")
            self.items.append((p, p + n, typ.name, names))
            p += n
        need(p == r.objects_end, "Fim dos objetos inválido.")

    def _layout(self, t):
        cache = getattr(self, "_lay", None)
        if cache is None:
            cache = self._lay = {}
            # relê a tabela de campos de cada tipo na ordem original
            r = self.r
            b = r.b
            p0 = r.end(48) if r.version == 8 else 48
            mf_end = r.rng(p0, r.word(32))
            mf_count = r.word(36)
            names = p0 + mf_count * 12
            kinds = []
            for i in range(mf_count):
                n = r.word(p0 + i * 12)
                kinds.append(r.cname(names, n))
                names += n
            p = r.end(mf_end)
            count = r.word(12)
            desc = p + count * 24
            for i in range(count):
                n = r.word(p + i * 24)
                f = r.word(p + i * 24 + 12)
                table = desc + n
                rows = []
                for j in range(f):
                    kind, slot, size = struct.unpack_from("<HHH", b, table + j * 6)
                    rows.append((slot, kinds[kind], size))
                cache[i] = rows
                desc = table + f * 6
        return cache[t]

    def write(self) -> bytes:
        r = self.r
        data = self.data
        pool_bytes = None
        if r.version == 8:
            # mantém a tabela original byte a byte e só acrescenta os nomes novos
            pool_bytes = []
            at = 56
            for _ in range(r.word(52)):
                n = r.word(at)
                pool_bytes.append(data[at + 4:at + 4 + n])
                at += 4 + n
        objs = bytearray()
        for start, end, _t, names in self.items:
            rec = bytearray()
            at = start
            for nm in sorted((x for x in names if x["next"] is not None and x["next"] != x["value"]), key=lambda x: x["at"]):
                rec += data[at:nm["at"]]
                value = nm["next"].encode("utf-8") + b"\0"
                if r.version == 8:
                    rec += struct.pack("<i", len(pool_bytes))
                    pool_bytes.append(value)
                else:
                    rec += struct.pack("<i", len(value)) + value + b"\0" * (align(len(value)) - len(value))
                at = nm["at"] + nm["len"]
            rec += data[at:end]
            struct.pack_into("<i", rec, 4, len(rec))
            objs += rec
        header = bytearray(data[:48])
        struct.pack_into("<i", header, 16, len(objs))
        out = bytearray(header)
        if r.version == 8:
            pool_end = r.end(48)
            size = 8 + sum(4 + len(x) for x in pool_bytes)
            out += struct.pack("<ii", size, len(pool_bytes))
            for x in pool_bytes:
                out += struct.pack("<i", len(x)) + x
            out += data[pool_end:r.objects_start]
        else:
            out += data[48:r.objects_start]
        out += objs
        out += data[r.objects_end:]
        return bytes(out)


_NUM = re.compile(r"^[0-9]{3,7}$")


def skin_identity(data: bytes) -> str:
    """Número interno da skin (nome do igSkin). Ex.: '2402'."""
    p = _NameParser(data)
    slot = 3 if p.r.version <= 5 else 2
    names = {n["value"] for s, e, t, ns in p.items if t == "igSkin" for n in ns if n["slot"] == slot}
    need(len(names) == 1, "Este arquivo precisa ter exatamente uma skin com nome.")
    return names.pop()


def _rename(data: bytes, target: str, skin: bool) -> bytes:
    need(bool(_NUM.match(target or "")), "Número de skin de destino inválido (3 a 7 dígitos).")
    p = _NameParser(data)
    slot = 3 if p.r.version <= 5 else 2
    skins = [n for s, e, t, ns in p.items if t == "igSkin" for n in ns if n["slot"] == slot]
    if skin:
        need(skins and len({n["value"] for n in skins}) == 1,
             "Este arquivo precisa ter uma skin de personagem com nome (mannequins e acessórios não são skins).")
    else:
        need(not skins and any(t == "igImage" for s, e, t, ns in p.items), "Escolha um HUD, não um modelo de personagem.")
    old = skins[0]["value"] if skin else ""
    image = 0
    for s, e, t, ns in p.items:
        for n in ns:
            if skin and t == "igSkin" and n["slot"] == slot:
                n["next"] = target
            elif skin and n["slot"] == slot and ((t == "igAnimationDatabase" and n["value"] == old) or (t == "igSkeleton" and n["value"] == old + "_skel")):
                n["next"] = target + ("_skel" if t == "igSkeleton" else "")
            elif t == "igImage" and n["value"]:
                n["next"] = f"muastudio/{'skins' if skin else 'hud'}/{target}/image_{image:02d}"
                image += 1
            elif not skin and n["slot"] == slot and re.match(r"^[0-9]{3,7}(?=[_. -]|$)", n["value"]):
                n["next"] = re.sub(r"^[0-9]{3,7}", target, n["value"])
    out = p.write()
    v = _NameParser(out)
    if skin:
        need(all(n["value"] == target for s, e, t, ns in v.items if t == "igSkin" for n in ns if n["slot"] == slot),
             "Não consegui confirmar o novo nome da skin.")
    need(p.data[p.r.objects_end:] == out[v.r.objects_end:], "Os dados do modelo mudaram ao trocar o nome interno (cancelado).")
    return out


def rename_skin(data: bytes, target: str) -> bytes:
    """Muda o nome interno da skin (igSkin, esqueleto, animação) para o número de destino."""
    return _rename(data, target, True)


def rename_hud(data: bytes, target: str) -> bytes:
    """Muda os nomes internos de um HUD para o número de destino."""
    return _rename(data, target, False)


# ================================================================ texturas da skin
def stored_upside_down(data: bytes, path: str = "") -> bool:
    """HUDs, telas de loading, ícones e outras imagens soltas são gravadas de baixo para cima; texturas de modelo não."""
    low = (path or "").replace("\\", "/").lower()
    if "/hud/" in low or low.startswith("hud/"):
        return True
    try:
        r = Reader(data)
    except IgbError:
        return False
    return not any(t.type is not None and t.type.name.startswith("igGeometryAttr") for t in r.records)


def image_file(r: Reader, img) -> str:
    """Arquivo de origem da imagem (campo texto do igImage, ex.: u:/art/final_textures/.../bi_floor_1.png); '' se não tiver."""
    for slot, fd in img.type.fields.items():
        if fd.kind == STRING_KIND and slot > 2 + r.shift:
            p = r.pos(img, slot)
            n = r.word(p)
            if r.version == 8:
                return r.pool[n] if 0 <= n < len(r.pool) else ""
            if 0 < n <= img.end - p - 4:
                return r.b[p + 4:p + 4 + n].split(bytes(1))[0].decode("utf-8", "replace")
    return ""


def texture_names(data: bytes) -> list[dict]:
    """Só os nomes e tamanhos das texturas (mesma ordem/índices de skin_textures), sem decodificar pixels."""
    r = Reader(data)
    out, seen = [], set()
    for t in r.of_type("igTextureAttr"):
        try:
            img = r.ref(r.f(t, 12))
        except IgbError:
            continue
        if not r.is_(img, "igImage") or img.id in seen:
            continue
        seen.add(img.id)
        info = r.image_info(img)
        name = ""
        try:
            name = r.node_name(img) or image_file(r, img)
        except IgbError:
            pass
        name = name.replace(chr(92), "/")
        out.append({"n": len(out), "w": info["w"], "h": info["h"], "fmt": info["fmt"], "file": name,
                    "label": name.split("/")[-1] if name else f"textura {len(out)}"})
    return out


def skin_textures(data: bytes, flip: bool = False) -> list[dict]:
    """Texturas difusas de uma skin/modelo/acessório: [{n, w, h, fmt, label, rgba}] na mesma ordem de replace_skin_texture.
    A imagem sai como o modelo usa (flip=True vira as imagens soltas para a orientação de ver), pronta para editar."""
    r = Reader(data)
    out = []
    seen = set()
    for t in r.of_type("igTextureAttr"):
        try:
            img = r.ref(r.f(t, 12))
        except IgbError:
            continue
        if not r.is_(img, "igImage") or img.id in seen:
            continue
        seen.add(img.id)
        info = r.image_info(img)
        try:
            rgba = r.decode_image(img)
            if flip:
                rgba = rgba[::-1].copy()
        except IgbError as e:
            rgba, info["erro"] = None, str(e)
        name = ""
        try:
            name = r.node_name(img) or image_file(r, img)
        except IgbError:
            pass
        name = name.replace(chr(92), "/")
        out.append({"n": len(out), "w": info["w"], "h": info["h"], "fmt": info["fmt"], "rgba": rgba, "file": name,
                    "label": (name.split("/")[-1] if name else f"textura {len(out)}"), "err": info.get("erro", "")})
    return out


def replace_skin_texture(data: bytes, index: int, image, flip: bool = False) -> bytes:
    """Troca a textura número 'index' (ordem de skin_textures) por uma imagem, no mesmo tamanho/formato e com mipmaps."""
    r = Reader(data)
    seen, tex_of = set(), []
    for t in r.of_type("igTextureAttr"):
        try:
            img = r.ref(r.f(t, 12))
        except IgbError:
            continue
        if r.is_(img, "igImage") and img.id not in seen:
            seen.add(img.id)
            tex_of.append(t)
    need(0 <= index < len(tex_of), "Textura inexistente.")
    try:
        old = r.decode_image(r.ref(r.f(tex_of[index], 12)))
    except Exception:  # noqa: BLE001
        old = None
    out = _encode_levels(data, _texture_levels(r, tex_of[index], 4096, only=False), image, False, flip=flip, old=old)
    if any(t.type is not None and t.type.name.startswith("igGeometryAttr") for t in r.records):
        load_model(out)  # confere que o modelo continua abrindo
    else:
        skin_textures(out)
    return out


# ================================================================ excluir partes
def remove_parts(data: bytes, names) -> bytes:
    """Exclui partes do modelo: a malha (igGeometryAttr) sai da lista de atributos de quem a desenha.
    Ossos, nós, texturas e o resto ficam como estão; os dados da malha continuam no arquivo, só não são mais usados."""
    want = {n.lower() for n in names}
    need(want, "Escolha as partes a excluir.")
    mr = _ModelReader(data)
    m = mr.read()
    hits = [x for x in m.meshes if x.part.lower() in want]
    need(hits, "Não achei essas partes no arquivo.")
    need(len(hits) < len(m.meshes), "Não dá para excluir todas as partes do modelo.")
    by_list: dict[int, set] = {}
    for x in hits:
        lst, attr = x.src
        need(lst is not None, f"A parte '{x.part}' não está numa lista de atributos (não dá para tirar com segurança).")
        by_list.setdefault(lst, set()).add(attr)
    out = bytearray(data)
    s = mr.shift
    for lid, attrs in by_list.items():
        lst = mr.records[lid]
        n = mr.f(lst, 2 + s)
        mem = mr.mem(mr.f(lst, 4 + s))
        ids = [mr.word(mem.start + i * 4) for i in range(n)]
        keep = [i for i in ids if i not in attrs]
        for i in range(n):  # compacta a lista; as sobras viram -1 (fora da contagem)
            struct.pack_into("<i", out, mem.start + i * 4, keep[i] if i < len(keep) else -1)
        struct.pack_into("<i", out, mr.pos(lst, 2 + s), len(keep))
    out = bytes(out)
    left = load_model(out)
    need(not any(x.part.lower() in want for x in left.meshes), "Não consegui confirmar a exclusão.")
    return out
