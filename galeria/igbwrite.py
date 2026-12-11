"""Acrescentar objetos a um IGB do PC (v4/v5): malhas paradas (ex.: bolton dentro do mannequin).

Tudo o que é novo é CLONADO de objetos que o próprio arquivo já tem (atributos, geometria, vértices, textura),
então o esquema de tipos não muda: só entram registros novos no fim do diretório, dos objetos e da memória,
e o cabeçalho é atualizado. Os objetos antigos continuam com os mesmos índices.

    add_static_meshes(dados, malhas) -> dados novos
      malha = {"name", "pos" (n,3), "nrm" (n,3), "uv" (n,2), "tris" (m,3), "rgba" (h,w,4) ou None, "color" (r,g,b,a)}
"""
from __future__ import annotations

import struct

import numpy as np

from .igb import Reader, IgbError, need, align, encode_dxt, OBJREF_KIND


class Appender:
    """Objetos e memória novos no fim de um IGB do PC (v4 a v9).

    v4/v5: uma entrada de diretório por registro. v6+: o diretório só tem os "tipos" de entrada e uma tabela de
    índices diz a entrada de cada registro; os nomes ficam numa tabela de strings (v8)."""

    def __init__(self, data: bytes):
        self.r = r = Reader(data)
        self.src = bytes(data)
        self.hdr = list(struct.unpack_from("<12i", data, 0))
        self.v8 = r.version == 8
        self.indexed = r.version >= 6
        need(r.dir_start > 48 and r.dir_end - r.dir_start == self.hdr[0], "Diretório do IGB em lugar inesperado.")
        self.obj_end = r.objects_end
        self.mem_end = self.obj_end + self.hdr[6]
        need(self.mem_end <= len(data), "Memória do IGB truncada.")
        self.entries = []
        p = r.dir_start
        while p < r.dir_end:
            n = struct.unpack_from("<i", data, p + 4)[0]
            self.entries.append(self.src[p:p + n])
            p += n
        self.n_entries0 = len(self.entries)
        if not self.indexed:
            need(len(self.entries) == len(r.records), "Diretório e registros não batem.")
        self.base = len(r.records)
        self.ids = list(r.entry_of)                     # entrada do diretório de cada registro
        self.kinds: list[str] = []                      # obj|mem dos registros novos
        self.payloads: list[bytes] = []
        self.patches: list[tuple[int, bytes]] = []      # (posição absoluta no arquivo antigo, bytes)
        self.pool_add: list[str] = []

    # ---- registros existentes -------------------------------------------------------
    def rec(self, i):
        return self.r.records[i]

    def off(self, rec, slot) -> int:
        """Posição do campo dentro do objeto (a partir do início do registro)."""
        return self.r.pos(rec, slot) - rec.start

    def patch_int(self, rec, slot, value: int):
        self.patches.append((self.r.pos(rec, slot), struct.pack("<i", int(value))))

    # ---- nomes (v8: tabela de strings) ---------------------------------------------------
    def string_index(self, text: str) -> int:
        pool = self.r.pool + self.pool_add
        if text in pool:
            return pool.index(text)
        self.pool_add.append(text)
        return len(pool)

    # ---- registros novos ------------------------------------------------------------
    def next_id(self) -> int:
        return self.base + len(self.payloads)

    def _entry_for(self, entry: bytes) -> int:
        """Índice da entrada do diretório (v6+: reaproveita uma igual; v4: sempre uma nova)."""
        if self.indexed:
            for k, e in enumerate(self.entries):
                if e == entry:
                    return k
        self.entries.append(entry)
        return len(self.entries) - 1

    def _push(self, kind: str, entry_idx: int, payload: bytes) -> int:
        self.kinds.append(kind)
        self.payloads.append(bytes(payload))
        self.ids.append(entry_idx)
        return self.next_id() - 1

    def clone_obj_bytes(self, template, body: bytes) -> int:
        j = self.r.entry_of[template.id]
        if not self.indexed:  # v4: cada registro tem a sua entrada
            j = self._entry_for(self.entries[j])
        return self._push("obj", j, body)

    def clone_obj(self, template, ints: dict | None = None) -> int:
        """Objeto novo igual ao 'template' com alguns campos inteiros trocados ({slot: valor})."""
        b = bytearray(self.src[template.start:template.end])
        for slot, v in (ints or {}).items():
            o = self.off(template, slot)
            b[o:o + 4] = struct.pack("<i" if v < 0 else "<I", int(v))
        return self.clone_obj_bytes(template, bytes(b))

    def add_mem(self, template_id: int, payload: bytes) -> int:
        e = bytearray(self.entries[self.r.entry_of[template_id]])
        need(len(e) >= 16, "Entrada de memória inesperada.")
        e[12:16] = struct.pack("<i", len(payload))   # tamanho do bloco
        return self._push("mem", self._entry_for(bytes(e)), payload)

    def add_list(self, template, ids: list[int], mem_template: int) -> int:
        """igObjectList (igNodeList, igAttrList...) nova com estes objetos."""
        s = self.r.shift
        mem = self.add_mem(mem_template, struct.pack(f"<{len(ids)}i", *ids)) if ids else -1
        return self.clone_obj(template, {2 + s: len(ids), 3 + s: len(ids), 4 + s: mem})

    def grow_list(self, lst, add_ids: list[int], mem_template: int):
        """Põe objetos no fim de uma lista que já existe (os itens vão para um bloco de memória novo)."""
        s = self.r.shift
        old = self.r.list_(lst)
        ids = [x.id for x in old] + list(add_ids)
        mem = self.add_mem(mem_template, struct.pack(f"<{len(ids)}i", *ids))
        self.patch_int(lst, 2 + s, len(ids))
        self.patch_int(lst, 3 + s, len(ids))
        self.patch_int(lst, 4 + s, mem)

    # ---- objetos vindos de outro arquivo (tipos enxertados com graft_types) ------------------
    def type_index(self, name: str) -> int:
        for i, t in enumerate(self.r.types):
            if t.name == name:
                return i
        raise IgbError(f"O esquema deste arquivo não tem o tipo {name}.")

    def mf_index(self, name: str) -> int:
        need(name in self.r.mf_names, f"O esquema deste arquivo não tem o campo {name}.")
        return self.r.mf_names.index(name)

    def add_foreign_bytes(self, src: Reader, template, body: bytes) -> int:
        """Objeto de outro IGB (mesma versão) com o tipo trocado pelo índice deste arquivo. Referências dentro de
        'body' já precisam apontar para registros DESTE arquivo."""
        ti = self.type_index(template.type.name)
        for f in template.type.fields.values():
            need(f.kind != "igStringMetaField", "Objeto com nome não pode vir de outro arquivo.")
        b = bytearray(body)
        b[0:4] = struct.pack("<i", ti)
        like = next(x for x in self.r.records if x.type is not None)
        e = bytearray(self.entries[self.r.entry_of[like.id]])
        e[12:16] = struct.pack("<i", ti)
        return self._push("obj", self._entry_for(bytes(e)), bytes(b))

    def add_mem_like(self, src: Reader, src_mem_id: int, payload: bytes) -> int:
        """Bloco de memória com o mesmo tipo de elemento de um bloco de outro IGB (o índice do tipo de campo muda
        de arquivo para arquivo na v4)."""
        se = src_entries(src)[src.entry_of[src_mem_id]]
        kind = src.mf_names[struct.unpack_from("<i", se, 16)[0]]
        mine = self.mf_index(kind)
        like = None
        for rec in self.r.records:   # um bloco de lista daqui serve de modelo (mesmo pool de memória)
            if rec.type is not None and self.r.is_(rec, "igDataList"):
                m = self.r.f(rec, 4 + self.r.shift)
                if m >= 0:
                    like = m
                    break
        need(like is not None, "Sem bloco de memória para servir de modelo.")
        e = bytearray(self.entries[self.r.entry_of[like]])
        e[12:16] = struct.pack("<i", len(payload))
        e[16:20] = struct.pack("<i", mine)
        return self._push("mem", self._entry_for(bytes(e)), payload)

    # ---- montar -----------------------------------------------------------------------
    def build(self) -> bytes:
        r = self.r
        old = bytearray(self.src)
        for at, b in self.patches:
            old[at:at + len(b)] = b
        h = list(self.hdr)
        head = bytes(old[48:r.dir_start])
        if self.v8 and self.pool_add:
            pool_end = struct.unpack_from("<i", old, 48)[0] + 48
            extra = b""
            for t in self.pool_add:
                raw = t.encode("ascii", "replace") + b"\0"
                raw += b"\0" * (align(len(raw)) - len(raw))
                extra += struct.pack("<i", len(raw)) + raw
            pool = bytearray(old[48:pool_end]) + extra
            pool[0:4] = struct.pack("<i", len(pool))
            pool[4:8] = struct.pack("<i", len(r.pool) + len(self.pool_add))
            head = bytes(pool) + bytes(old[pool_end:r.dir_start])
        ents = b"".join(self.entries)
        new_ents = len(self.entries) - self.n_entries0
        if self.indexed:
            idx = struct.pack("<ii", 0, len(self.ids)) + struct.pack(f"<{len(self.ids)}H", *self.ids)
            idx += b"\0" * (align(len(idx)) - len(idx))
            idx = struct.pack("<i", len(idx)) + idx[4:]
            mid = idx + bytes(old[r.index_end:r.objects_start])   # (os 4 bytes depois do índice, quando há)
        else:
            mid = bytes(old[r.dir_end:r.objects_start])
        objs = b"".join(p for k, p in zip(self.kinds, self.payloads) if k == "obj")
        mems = b"".join(p + b"\0" * (align(len(p)) - len(p)) for k, p in zip(self.kinds, self.payloads) if k == "mem")
        h[0] = len(ents)
        h[1] += new_ents
        h[4] += len(objs)
        h[5] += self.kinds.count("obj")
        h[6] += len(mems)
        h[7] += self.kinds.count("mem")
        out = (struct.pack("<12i", *h) + head + ents + mid + bytes(old[r.objects_start:self.obj_end]) + objs
               + bytes(old[self.obj_end:self.mem_end]) + mems + bytes(old[self.mem_end:]))
        Reader(out)  # confere que continua lendo
        return out


def src_entries(r: Reader) -> list[bytes]:
    out, p = [], r.dir_start
    while p < r.dir_end:
        n = struct.unpack_from("<i", r.b, p + 4)[0]
        out.append(r.b[p:p + n])
        p += n
    return out


def _schema(r: Reader):
    """Posições do esquema: (início dos campos, fim, início dos tipos, fim) e os pedaços de cada tipo/campo."""
    b = r.b
    h = struct.unpack_from("<12i", b, 0)
    p = 48 + (struct.unpack_from("<i", b, 48)[0] if r.version == 8 else 0)
    mf_end = p + h[8]
    mo = mf_end + struct.unpack_from("<i", b, mf_end)[0]
    mo_end = mo + h[2]
    mfn, mfd, at = h[9], [], p + h[9] * 12
    mf_names = []
    for i in range(mfn):
        n = struct.unpack_from("<i", b, p + i * 12)[0]
        mfd.append((b[p + i * 12:p + i * 12 + 12], b[at:at + n]))
        at += n
    mon, mod, at = h[3], [], mo + h[3] * 24
    for i in range(mon):
        d = b[mo + i * 24:mo + i * 24 + 24]
        n, f = struct.unpack_from("<i", d, 0)[0], struct.unpack_from("<i", d, 12)[0]
        mod.append((d, b[at:at + n], b[at + n:at + n + f * 6]))
        at += n + f * 6
    need(at == mo_end, "Esquema de tipos inesperado.")
    return (p, mf_end, mo, mo_end), mfd, mod


def graft_types(data: bytes, donor: bytes, names: list[str], fields: list[str] = ()) -> bytes:
    """Copia para 'data' os tipos 'names' (e os pais deles) do esquema de 'donor' (mesma versão do IGB). Tipos e
    campos novos entram no FIM das tabelas: tudo o que já existe mantém o índice."""
    r, d = Reader(data), Reader(donor)
    need(r.version == d.version, "O modelo de tipos precisa ser da mesma versão do IGB.")
    (mf0, mf1, mo0, mo1), mfd, mod = _schema(r)
    _, dmfd, dmod = _schema(d)
    have = [t.name for t in r.types]
    dnames = [t.name for t in d.types]
    mf_names = list(r.mf_names)
    add_mf, add_mo = [], []

    def want(name):
        if name in have:
            return have.index(name)
        need(name in dnames, f"O modelo também não tem o tipo {name}.")
        k = dnames.index(name)
        par = d.types[k].parent
        pi = want(dnames[par]) if par >= 0 else -1
        desc, nm, table = dmod[k]
        tb = bytearray(table)
        for j in range(len(tb) // 6):
            kind = struct.unpack_from("<H", tb, j * 6)[0]
            kname = d.mf_names[kind]
            if kname not in mf_names:
                mf_names.append(kname)
                add_mf.append(dmfd[kind])
            struct.pack_into("<H", tb, j * 6, mf_names.index(kname))
        dd = bytearray(desc)
        struct.pack_into("<i", dd, 16, pi)
        have.append(name)
        add_mo.append((bytes(dd), nm, bytes(tb)))
        return len(have) - 1
    for n in names:
        want(n)
    for kname in fields:   # tipos de campo usados só nos blocos de memória (elementos das listas)
        if kname not in mf_names:
            need(kname in d.mf_names, f"O modelo também não tem o campo {kname}.")
            mf_names.append(kname)
            add_mf.append(dmfd[d.mf_names.index(kname)])
    if not add_mo and not add_mf:
        return bytes(data)
    b = r.b
    h = list(struct.unpack_from("<12i", b, 0))
    mf = (b"".join(x[0] for x in mfd) + b"".join(x[0] for x in add_mf)
          + b"".join(x[1] for x in mfd) + b"".join(x[1] for x in add_mf))
    mo = (b"".join(x[0] for x in mod) + b"".join(x[0] for x in add_mo)
          + b"".join(x[1] + x[2] for x in mod) + b"".join(x[1] + x[2] for x in add_mo))
    h[8], h[9] = len(mf), len(mfd) + len(add_mf)
    h[2], h[3] = len(mo), len(mod) + len(add_mo)
    out = struct.pack("<12i", *h) + b[48:mf0] + mf + b[mf1:mo0] + mo + b[mo1:]
    got = Reader(out)
    need([t.name for t in got.types] == have and got.mf_names == mf_names and len(got.records) == len(r.records),
         "O enxerto de tipos não conferiu.")
    return out


def _rename(app: Appender, rec, body: bytes, name: str) -> bytes:
    """Troca o nome do nó (v8: índice na tabela de strings; v4/v5: string embutida no começo do objeto)."""
    r = app.r
    slot = 2 + r.shift
    fd = rec.type.fields.get(slot)
    if fd is None or fd.kind != "igStringMetaField" or fd.offset != 0:
        return body
    if app.v8:
        b = bytearray(body)
        b[8:12] = struct.pack("<i", app.string_index(name))
        return bytes(b)
    n = struct.unpack_from("<i", body, 8)[0]
    old_len = align(fd.size + n)
    raw = name.encode("ascii", "replace")[:60] + b"\0"
    blk = struct.pack("<i", len(raw)) + raw
    blk += b"\0" * (align(len(blk)) - len(blk))
    out = bytearray(body[:8] + blk + body[8 + old_len:])
    out[4:8] = struct.pack("<i", len(out))
    return bytes(out)


# ============================================================ malha parada a partir de modelos da skin
def _kids(r: Reader, n):
    for x in r.refs(n):
        if r.is_(x, "igNode"):
            yield x
        elif r.is_(x, "igObjectList"):
            for y in r.list_(x):
                if r.is_(y, "igNode"):
                    yield y


def _templates2(r: Reader, aset, attrs_l, kids_l, attrs, bind, geo, g_attrs, g_kids):
    """Modelo de peça para skins do formato novo (igGeometryAttr2 + igVertexArray2: um igVertexData por dado)."""
    s = r.shift
    ga = next((a for a in r.list_(g_attrs) if r.is_(a, "igGeometryAttr2")), None)
    if ga is None:
        return None
    va, ia = r.ref(r.f(ga, 4)), r.ref(r.f(ga, 5))
    if not r.is_(va, "igVertexArray2") or (ia is not None and not r.is_(ia, "igIndexArray")):
        return None
    clist = r.ref(r.f(va, 3 + s))
    if clist is None or not r.is_(clist, "igObjectList"):
        return None
    comps = {}
    for c in r.list_(clist):
        if not r.is_(c, "igVertexData"):
            continue
        k = r.f(c, 4 + s)
        lst = r.ref(r.f(c, 3 + s))
        if lst is None:
            continue
        want = {1: "igVec3fList", 2: "igVec3fList", 3: "igVec3fList", 4: "igVec2fList",
                5: "igFloatList", 6: "igUnsignedCharList"}.get(k)
        if want and r.is_(lst, want):
            key = {1: "pos", 2: "nrm", 3: "nrm", 4: "uv", 5: "w", 6: "i"}[k]
            comps.setdefault(key, (c, lst))
    if not all(k in comps for k in ("pos", "nrm", "uv")):
        return None
    tex = r.ref(r.f(bind, 4))
    if not r.is_(tex, "igTextureAttr"):
        return None
    img = r.ref(r.f(tex, 12))
    mip = r.f(tex, 16)
    if not r.is_(img, "igImage") or r.f(img, 11 + s) not in (5, 7, 13, 14, 15, 16, 65536, 65537):
        return None
    return {"aset": aset, "attrs_l": attrs_l, "kids_l": kids_l, "attrs": attrs, "bind": bind, "geo": geo,
            "g_attrs": g_attrs, "g_kids": g_kids, "ga": ga, "va": va, "ia": ia, "tab": None, "streams": None,
            "tex": tex, "img": img, "mip": r.ref(mip) if mip != -1 else None, "list_mem": r.f(attrs_l, 4 + s),
            "idx_mem": r.f(ia, 2 + s) if ia is not None else None, "px_mem": r.f(img, 13 + s),
            "v2": {"clist": clist, "clist_mem": r.f(clist, 4 + s), "comps": comps}}


def _templates(r: Reader) -> dict:
    """Um conjunto completo de objetos de exemplo: attrset com textura -> geometria -> vértices/índices -> imagem."""
    s = r.shift
    for aset in r.of_type("igAttrSet"):
        attrs_l = next((x for x in r.refs(aset) if r.is_(x, "igAttrList")), None)
        kids_l = next((x for x in r.refs(aset) if r.is_(x, "igNodeList")), None)
        if attrs_l is None or kids_l is None:
            continue
        attrs = r.list_(attrs_l)
        bind = next((a for a in attrs if r.is_(a, "igTextureBindAttr") and r.f(a, 5) == 0), None)  # unidade 0 = cor
        geo = next((g for g in r.list_(kids_l) if r.is_(g, "igGeometry")), None)
        if bind is None or geo is None:
            continue
        g_attrs = next((x for x in r.refs(geo) if r.is_(x, "igAttrList")), None)
        g_kids = next((x for x in r.refs(geo) if r.is_(x, "igNodeList")), None)
        if g_attrs is None or g_kids is None:
            continue
        ga = next((a for a in r.list_(g_attrs) if r.is_(a, "igGeometryAttr1_5")), None)
        if ga is None:
            t2 = _templates2(r, aset, attrs_l, kids_l, attrs, bind, geo, g_attrs, g_kids)
            if t2 is not None:
                return t2
            continue
        va, ia = r.ref(r.f(ga, 4)), r.ref(r.f(ga, 5))  # campos 4 e 5 em todas as versões
        if not r.is_(va, "igVertexArray1_1") or (ia is not None and not r.is_(ia, "igIndexArray")):
            continue
        if ia is None and any(r.is_(x, "igIndexArray") for x in r.of_type("igIndexArray")):
            continue  # prefere um modelo com índices quando a skin tem
        tab = r.mem(r.f(va, 2 + s))
        if tab.end - tab.start not in (76, 80):   # tabela de streams externos (v4: 19, v8: 20)
            continue
        streams = [r.word(tab.start + 4 * i) for i in range((tab.end - tab.start) // 4)]
        if streams[0] == -1 or streams[11] == -1:
            continue
        tex = r.ref(r.f(bind, 4))
        if not r.is_(tex, "igTextureAttr"):
            continue
        img = r.ref(r.f(tex, 12))
        mip = r.f(tex, 16)
        if not r.is_(img, "igImage") or r.f(img, 11 + s) not in (5, 7, 13, 14, 15, 16, 65536, 65537):
            continue
        list_mem = r.f(attrs_l, 4 + s)
        return {"aset": aset, "attrs_l": attrs_l, "kids_l": kids_l, "attrs": attrs, "bind": bind, "geo": geo,
                "g_attrs": g_attrs, "g_kids": g_kids, "ga": ga, "va": va, "ia": ia, "tab": tab.id, "streams": streams,
                "tex": tex, "img": img, "mip": r.ref(mip) if mip != -1 else None, "list_mem": list_mem,
                "idx_mem": r.f(ia, 2 + s) if ia is not None else None, "px_mem": r.f(img, 13 + s)}
    raise IgbError("Não achei na skin uma malha com textura para servir de modelo.")


def _parent_of_skin(r: Reader):
    """Grupo onde pendurar peças paradas: o pai do igBlendMatrixSelect (fora da deformação por ossos)."""
    bms = {x.id for x in r.of_type("igBlendMatrixSelect")}
    for n in r.records:
        if n.type is None or not r.is_(n, "igGroup") or n.id in bms:
            continue
        kl = next((x for x in r.refs(n) if r.is_(x, "igNodeList")), None)
        if kl is not None and any(c.id in bms for c in r.list_(kl)):
            return n, kl
    for sk in r.of_type("igSkin"):
        for c in r.refs(sk):
            if r.is_(c, "igGroup"):
                kl = next((x for x in r.refs(c) if r.is_(x, "igNodeList")), None)
                if kl is not None:
                    return c, kl
    raise IgbError("Não achei o grupo principal da skin para pendurar a peça.")


def _pow2(n: int, lo: int = 4, hi: int = 512) -> int:
    v = lo
    while v < n and v < hi:
        v *= 2
    return v


def _texture_bytes(rgba: np.ndarray | None, color, fmt: int, swap: bool):
    """Pixels no mesmo formato da textura de modelo da skin: (largura, altura, pixels, paleta ou None, passo da linha)."""
    from PIL import Image
    if rgba is None:
        rgba = np.zeros((4, 4, 4), np.uint8)
        rgba[:] = color
    h, w = rgba.shape[:2]
    W, H = _pow2(w), _pow2(h)
    im = Image.fromarray(np.ascontiguousarray(rgba, np.uint8), "RGBA")
    if (W, H) != (w, h):
        im = im.resize((W, H), Image.LANCZOS)
    px = np.asarray(im, np.uint8)
    if fmt in (13, 14, 15, 16):
        bpb = 8 if fmt <= 14 else 16
        return W, H, encode_dxt(px, fmt, swap), None, (W // 4) * bpb
    if fmt == 7:
        return W, H, px.tobytes(), None, W * 4
    if fmt == 5:
        return W, H, px[:, :, :3].tobytes(), None, W * 3
    n = 256 if fmt == 65536 else 16
    q = im.quantize(colors=n, method=Image.FASTOCTREE)
    pal = list(q.getpalette("RGBA") or [])[: n * 4]
    pal += [0] * (n * 4 - len(pal))
    ix = np.asarray(q, np.uint8).reshape(-1)
    if fmt == 65536:
        return W, H, ix.tobytes(), bytes(pal), W
    if len(ix) % 2:
        ix = np.append(ix, 0)
    return W, H, ((ix[0::2] & 15) | ((ix[1::2] & 15) << 4)).astype(np.uint8).tobytes(), bytes(pal), max(W // 2, 1)


def add_static_meshes(data: bytes, meshes: list[dict], skinned_in_bms: bool = False) -> bytes:
    """Acrescenta malhas paradas (sem ossos) ao grupo principal da skin, cada uma com a sua textura.
    Igual aos mannequins com bolton que funcionam no jogo (ex.: Aquaman, 23201.igb): a peça fica parada, ao lado do
    igBlendMatrixSelect, no mesmo grupo. skinned_in_bms=True põe dentro dele com peso 1 no osso (alternativa)."""
    if not meshes:
        return data
    app = Appender(data)
    r, s = app.r, app.r.shift
    T = _templates(r)
    parent, parent_kids = _parent_of_skin(r)
    skinned = None
    if skinned_in_bms and T.get("v2") and "w" in T["v2"]["comps"] and "i" in T["v2"]["comps"]:
        for bms in r.of_type("igBlendMatrixSelect"):
            kl = next((x for x in r.refs(bms) if r.is_(x, "igNodeList")), None)
            if kl is not None and any(c.id == T["aset"].id for c in r.list_(kl)):
                parent, parent_kids, skinned = bms, kl, True
                break
    fmt = r.f(T["img"], 11 + s)
    order = r.f(T["img"], 6 + s)
    new_nodes = []
    for m in meshes:
        pos = np.asarray(m["pos"], np.float32).reshape(-1, 3)
        n = len(pos)
        need(0 < n <= 65535, "Peça com vértices demais (máximo 65.535).")
        nrm = np.asarray(m.get("nrm") if m.get("nrm") is not None else np.zeros((n, 3)), np.float32).reshape(n, 3)
        uv = np.asarray(m.get("uv") if m.get("uv") is not None else np.zeros((n, 2)), np.float32).reshape(n, 2)
        tris = np.asarray(m["tris"], np.int64).reshape(-1, 3)
        need(len(tris) and tris.max() < n and tris.min() >= 0, "Triângulos inválidos na peça.")
        if T["ia"] is None:  # a skin desenha sem índices: cada triângulo com os seus 3 vértices
            flat = tris.reshape(-1)
            pos, nrm, uv = pos[flat], nrm[flat], uv[flat]
            n = len(pos)
            need(n <= 65535, "Peça com vértices demais (máximo 65.535).")
        if T.get("v2"):
            # formato novo: um igVertexData (com a sua lista) para posição, normal e uv; sem pesos nem índices de osso
            V = T["v2"]
            made = []
            for key, data in (("pos", pos), ("nrm", nrm), ("uv", uv)):
                comp, lst = V["comps"][key]
                l_mem = app.add_mem(r.f(lst, 4 + s), data.astype("<f4").tobytes())
                new_l = app.clone_obj(lst, {2 + s: n, 3 + s: n, 4 + s: l_mem})
                made.append(app.clone_obj(comp, {3 + s: new_l}))
            if skinned:
                # peso 1 no osso da peça (índice local da paleta do igBlendMatrixSelect): fica presa na mão
                k = max(1, r.f(V["comps"]["w"][0], 6 + s))
                wv = np.zeros((n, k), "<f4")
                wv[:, 0] = 1.0
                iv = np.zeros((n, k), np.uint8)
                iv[:, 0] = int(m.get("blend_local") or 0)
                for key, raw in (("w", wv.tobytes()), ("i", iv.tobytes())):
                    comp, lst = V["comps"][key]
                    l_mem = app.add_mem(r.f(lst, 4 + s), raw)
                    new_l = app.clone_obj(lst, {2 + s: n * k, 3 + s: n * k, 4 + s: l_mem})
                    made.append(app.clone_obj(comp, {3 + s: new_l}))
            c_list = app.add_list(V["clist"], made, V["clist_mem"])
            va_ints = {3 + s: c_list}
            stream_t = r.ref(r.f(T["va"], 4 + s))
            if stream_t is not None and r.is_(stream_t, "igVertexStream"):
                # cada malha tem o seu igVertexStream (como nas skins do jogo): compartilhar com o corpo faz o jogo
                # usar o buffer de vértices do corpo e a peça some
                va_ints[4 + s] = app.clone_obj(stream_t)
            va = app.clone_obj(T["va"], va_ints)
            if T["ia"] is not None:
                i_mem = app.add_mem(T["idx_mem"], tris.astype("<u2").tobytes())
                ia = app.clone_obj(T["ia"], {2 + s: i_mem, 3 + s: tris.size})
            else:
                ia = -1
            ga = app.clone_obj(T["ga"], {4 + s: va, 5 + s: ia, 8 + s: len(tris)})
        else:
            st = T["streams"]
            # vértices: tabela de streams (posição, normal, uv) -> igVertexArray1_1 sem pesos de osso
            p_mem = app.add_mem(st[0], pos.astype("<f4").tobytes())
            n_mem = app.add_mem(st[1] if st[1] != -1 else st[0], nrm.astype("<f4").tobytes())
            u_mem = app.add_mem(st[11], uv.astype("<f4").tobytes())
            table = [-1] * len(st)
            table[0], table[1], table[11] = p_mem, n_mem, u_mem
            t_mem = app.add_mem(T["tab"], struct.pack(f"<{len(table)}i", *table))
            old_fmt = r.f(T["va"], 6 + s)
            new_fmt = (old_fmt & ~0xFF0) | 0x3                  # posição + normal, sem pesos/índices de osso
            va_ints = {2 + s: t_mem, 3 + s: n, 6 + s: new_fmt}
            for slot in (7 + s, 8 + s, 10 + s):                  # blocos de pesos/índices (e o que mais houver) = nada
                fd = T["va"].type.fields.get(slot)
                if fd is not None and fd.kind == "igMemoryRefMetaField":
                    va_ints[slot] = -1
            va = app.clone_obj(T["va"], va_ints)
            if T["ia"] is not None:
                i_mem = app.add_mem(T["idx_mem"], tris.astype("<u2").tobytes())
                ia = app.clone_obj(T["ia"], {2 + s: i_mem, 3 + s: tris.size})
            else:
                ia = -1
            ga = app.clone_obj(T["ga"], {4: va, 5: ia, 6: 3, 7: len(tris)})
        # textura
        W, H, px, pal, row = _texture_bytes(m.get("rgba"), m.get("color", (200, 200, 200, 255)), fmt, order == 100)
        x_mem = app.add_mem(T["px_mem"], px)
        img_ints = {2 + s: W, 3 + s: H, 12 + s: len(px), 13 + s: x_mem}
        pitch = T["img"].type.fields.get(19 + s)
        if pitch is not None and pitch.size == 4:
            img_ints[19 + s] = row
        if pal is not None:  # textura com paleta: a paleta (igClut) também é nova
            clut_t = r.ref(r.f(T["img"], 17 + s))
            need(r.is_(clut_t, "igClut"), "Paleta da textura de modelo não encontrada.")
            pal_mem = app.add_mem(r.f(clut_t, 5 + s), pal)
            img_ints[17 + s] = app.clone_obj(clut_t, {5 + s: pal_mem})
        img = app.clone_obj(T["img"], img_ints)
        tex_ints = {12: img}
        if T["mip"] is not None:
            tex_ints[16] = app.clone_obj(T["mip"], {2 + s: 0, 3 + s: 0, 4 + s: -1})
        tex = app.clone_obj(T["tex"], tex_ints)
        bind = app.clone_obj(T["bind"], {4: tex})
        # geometria e attrset (com os mesmos atributos do modelo, trocando só a textura)
        g_attrs = app.add_list(T["g_attrs"], [ga], T["list_mem"])
        g_kids = app.add_list(T["g_kids"], [], T["list_mem"])
        geo_t = T["geo"]
        geo_ints = {}
        for k, fd in geo_t.type.fields.items():
            if fd.kind == OBJREF_KIND:
                x = r.ref(r.f(geo_t, k))
                if x is not None and x.id == T["g_attrs"].id:
                    geo_ints[k] = g_attrs
                elif x is not None and x.id == T["g_kids"].id:
                    geo_ints[k] = g_kids
        gbody = bytearray(app.src[geo_t.start:geo_t.end])
        for slot, v in geo_ints.items():
            o = app.off(geo_t, slot)
            gbody[o:o + 4] = struct.pack("<i", v)
        geo = app.clone_obj_bytes(geo_t, _rename(app, geo_t, bytes(gbody), m.get("name") or "bolton"))
        # só a textura de cor (unidade 0): as outras unidades (mapas extras da skin) não servem para a peça
        attrs = [bind if a.id == T["bind"].id else a.id for a in T["attrs"]
                 if not ((r.is_(a, "igTextureBindAttr") or r.is_(a, "igTextureStateAttr")) and r.f(a, 5) != 0)
                 # peça parada: sem o liga-pesos de osso do corpo (com ele ligado e sem pesos o jogo não desenha a malha;
                 # no bolton do Aquaman ele não existe)
                 and not (not skinned and r.is_(a, "igVertexBlendStateAttr"))]
        a_list = app.add_list(T["attrs_l"], attrs, T["list_mem"])
        k_list = app.add_list(T["kids_l"], [geo], T["list_mem"])
        aset_t = T["aset"]
        a_ints = {}
        for k, fd in aset_t.type.fields.items():
            if fd.kind == OBJREF_KIND:
                x = r.ref(r.f(aset_t, k))
                if x is not None and x.id == T["attrs_l"].id:
                    a_ints[k] = a_list
                elif x is not None and x.id == T["kids_l"].id:
                    a_ints[k] = k_list
        body = bytearray(app.src[aset_t.start:aset_t.end])
        for slot, v in a_ints.items():
            o = app.off(aset_t, slot)
            body[o:o + 4] = struct.pack("<i", v)
        new_nodes.append(app.clone_obj_bytes(aset_t, _rename(app, aset_t, bytes(body), m.get("name") or "bolton")))
    app.grow_list(parent_kids, new_nodes, T["list_mem"])
    return app.build()


# ============================================================ cena de mannequin (igSceneInfo)
def has_scene(data: bytes) -> bool:
    """O arquivo tem a cena (igSceneInfo) que o jogo desenha em mannequins, armas e outros modelos?"""
    return bool(Reader(data).of_type("igSceneInfo"))


def _foreign(app: Appender, src: Reader, rec, refs: dict, name: str | None = None) -> int:
    """Cópia de um objeto de outro IGB da mesma versão (tipo já enxertado). Toda referência do original vira -1,
    menos as de 'refs' {slot: registro deste arquivo}; o nome vai para a tabela de strings daqui (v8)."""
    mine = app.r.types[app.type_index(rec.type.name)].fields
    theirs = rec.type.fields
    need({k: (f.offset, f.size, f.kind) for k, f in mine.items()} == {k: (f.offset, f.size, f.kind) for k, f in theirs.items()},
         f"O tipo {rec.type.name} é diferente no arquivo modelo.")
    body = bytearray(src.b[rec.start:rec.end])
    for slot, f in theirs.items():
        o = src.pos(rec, slot, 0) - rec.start
        if f.kind in (OBJREF_KIND, "igMemoryRefMetaField"):
            body[o:o + 4] = struct.pack("<i", refs.get(slot, -1))
        elif f.kind == "igStringMetaField" and app.v8:
            body[o:o + 4] = struct.pack("<i", app.string_index(name if name is not None else src.node_name(rec)))
    for slot, v in refs.items():
        if theirs[slot].kind not in (OBJREF_KIND, "igMemoryRefMetaField"):
            o = src.pos(rec, slot) - rec.start
            body[o:o + 4] = struct.pack("<i", v)
    ti = app.type_index(rec.type.name)
    body[0:4] = struct.pack("<i", ti)
    like = next(x for x in app.r.records if x.type is not None)
    e = bytearray(app.entries[app.r.entry_of[like.id]])
    e[12:16] = struct.pack("<i", ti)
    return app._push("obj", app._entry_for(bytes(e)), bytes(body))


def _unskin_geometry(app: Appender, attr, done: set):
    """Tira os pesos e índices de osso de uma malha (no lugar): ela passa a ser uma malha parada comum."""
    r, s = app.r, app.r.shift
    for va in r.refs(attr):
        if va.id in done:
            continue
        if r.is_(va, "igVertexArray2"):
            done.add(va.id)
            for lst in r.refs(va):
                if r.is_(lst, "igObjectList"):
                    comps = r.list_(lst)
                    keep = [c for c in comps if not (r.is_(c, "igVertexData") and r.f(c, 4 + s) in (5, 6))]
                    if len(keep) < len(comps):
                        _set_list(app, lst, [c.id for c in keep])
        elif r.is_(va, "igVertexArray"):
            done.add(va.id)
            fmt = r.f(va, 6 + s) & 0xFFFFFFFF
            if fmt & 0xFF0:                        # 0x10443 (4 pesos + 4 índices) -> 0x10003, como nos mannequins do jogo
                app.patch_int(va, 6 + s, struct.unpack("<i", struct.pack("<I", fmt & ~0xFF0))[0])
                app.patch_int(va, 7 + s, -1)
                app.patch_int(va, 8 + s, -1)


def _set_list(app: Appender, lst, ids: list[int]):
    """Troca o conteúdo de uma lista que já existe por outro igual ou menor (no mesmo bloco de memória)."""
    r, s = app.r, app.r.shift
    need(len(ids) <= r.f(lst, 2 + s), "A lista nova não cabe na antiga.")
    m = r.mem(r.f(lst, 4 + s))
    app.patches.append((m.start, struct.pack(f"<{len(ids)}i", *ids)))
    app.patch_int(lst, 2 + s, len(ids))


def scene_from_skin(data: bytes, donor: bytes) -> bytes:
    """Skin sem cena -> mannequin parado que o jogo desenha.

    O menu mostra o igSceneInfo do arquivo. Muitas skins de actors/ só têm o igAnimationDatabase (o jogo usa o igSkin
    delas): servem como skin, mas viram um mannequin invisível. Aqui a malha, já na pose final, perde os pesos de osso e
    entra numa cena igual à dos mannequins do jogo. 'donor' = qualquer IGB da mesma versão com igSceneInfo."""
    if has_scene(data):
        return bytes(data)
    D = Reader(donor)
    info = next(iter(D.of_type("igSceneInfo")), None)
    need(info is not None, "O arquivo modelo não tem cena.")
    root_d = next((x for x in D.refs(info) if D.is_(x, "igAttrSet")), None)
    need(root_d is not None, "A cena do arquivo modelo é diferente do esperado.")
    lists = {}
    for x in list(D.refs(info)) + list(D.refs(root_d)):
        if x.type is not None and D.is_(x, "igObjectList"):
            lists.setdefault(x.type.name, x)
    need({"igNodeList", "igAttrList"} <= set(lists), "A cena do arquivo modelo está incompleta.")
    app = Appender(graft_types(data, donor, ["igSceneInfo", "igAttrSet", *lists]))
    r, s = app.r, app.r.shift
    skin = next(iter(r.of_type("igSkin")), None)
    need(skin is not None, "O arquivo não tem cena nem skin: não há o que mostrar.")
    top = next((x for x in r.refs(skin) if r.is_(x, "igNode")), None)
    infos = next(iter(r.of_type("igInfoList")), None)
    need(top is not None and infos is not None and r.f(infos, 2 + s) > 0, "A skin está incompleta (sem grafo ou lista de informações).")
    mem_t = r.f(infos, 4 + s)

    def new_list(kind: str, ids: list[int]) -> int:
        mem = app.add_mem(mem_t, struct.pack(f"<{len(ids)}i", *ids)) if ids else -1
        return _foreign(app, D, lists[kind], {2 + s: len(ids), 3 + s: len(ids), 4 + s: mem})

    def aset(name: str, kids: list[int], attrs: list[int]) -> int:
        k, a = new_list("igNodeList", kids), new_list("igAttrList", attrs)
        refs = {}
        for slot, f in root_d.type.fields.items():
            if f.kind == OBJREF_KIND:
                x = D.ref(D.f(root_d, slot))
                if x is not None and D.is_(x, "igNodeList"):
                    refs[slot] = k
                elif x is not None and D.is_(x, "igAttrList"):
                    refs[slot] = a
        need(len(refs) == 2, "A cena do arquivo modelo está incompleta.")
        return _foreign(app, D, root_d, refs, name)

    done: set[int] = set()
    textures: list[int] = []

    def attrs_of(node) -> list:
        out = []
        for x in r.refs(node):
            if r.is_(x, "igAttr"):
                out.append(x)
            elif r.is_(x, "igAttrList"):
                out += r.list_(x)
        return out

    def clean(node):
        """Nó que continua igual: só perde os pesos da malha e o liga-pesos, aqui e nos filhos."""
        for lst in [x for x in r.refs(node) if r.is_(x, "igAttrList")]:
            items = r.list_(lst)
            keep = [a.id for a in items if not r.is_(a, "igVertexBlendStateAttr")]
            if len(keep) < len(items):
                _set_list(app, lst, keep)
        for a in attrs_of(node):
            note(a)
        for c in kids_of(node):
            clean(c)

    def note(a):
        if r.is_(a, "igGeometryAttr") or r.is_(a, "igGeometryAttr2"):
            _unskin_geometry(app, a, done)
        elif r.is_(a, "igTextureBindAttr"):
            t = r.f(a, 4)
            if t >= 0 and t not in textures:
                textures.append(t)

    def kids_of(node) -> list:
        out = []
        for x in r.refs(node):
            if r.is_(x, "igNode"):
                out.append(x)
            elif r.is_(x, "igNodeList"):
                out += r.list_(x)
        return out

    def has_bones(node) -> bool:
        return (r.is_(node, "igBlendMatrixSelect") or r.is_(node, "igModelViewMatrixBoneSelect")
                or any(has_bones(c) for c in kids_of(node)))

    def convert(node) -> list[int]:
        if r.is_(node, "igModelViewMatrixBoneSelect"):
            return []                              # esqueleto e marcadores presos em osso: não fazem parte da malha
        if not has_bones(node):
            clean(node)
            return [node.id]
        kids = [i for c in kids_of(node) for i in convert(c)]
        attrs = attrs_of(node)
        for a in attrs:
            note(a)
        keep = [a.id for a in attrs if not r.is_(a, "igVertexBlendStateAttr")]
        if not kids and not any(r.is_(a, "igGeometryAttr") or r.is_(a, "igGeometryAttr2") for a in attrs):
            return []
        return [aset(r.node_name(node), kids, keep)] if keep else kids

    body = convert(top)
    need(body, "A skin não tem malha para pôr na cena.")
    root = aset("Scene Root", body, [])
    refs = {}
    for slot, f in info.type.fields.items():
        x = D.ref(D.f(info, slot)) if f.kind == OBJREF_KIND else None
        if x is None:
            continue
        if x.id == root_d.id:
            refs[slot] = root
        elif D.is_(x, "igTextureList"):
            refs[slot] = new_list(x.type.name, textures)
        elif x.type.name in lists:
            refs[slot] = new_list(x.type.name, [])
    sc = _foreign(app, D, info, refs, "Scene Graph")
    _set_list(app, infos, [sc])                    # como nos mannequins do jogo: só a cena na lista do arquivo
    return app.build()
