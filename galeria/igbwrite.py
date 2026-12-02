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


def add_static_meshes(data: bytes, meshes: list[dict]) -> bytes:
    """Acrescenta malhas paradas (sem ossos) ao grupo principal da skin, cada uma com a sua textura."""
    if not meshes:
        return data
    app = Appender(data)
    r, s = app.r, app.r.shift
    T = _templates(r)
    parent, parent_kids = _parent_of_skin(r)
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
                 if not ((r.is_(a, "igTextureBindAttr") or r.is_(a, "igTextureStateAttr")) and r.f(a, 5) != 0)]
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
