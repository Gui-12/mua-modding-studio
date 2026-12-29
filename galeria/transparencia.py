"""Transparência de modelos .igb (acessórios, construtos, projéteis), do jeito que os modelos do Lanterna Verde fazem.

O que deixa um modelo translúcido no jogo (verificado nos modelos do mod, 2026-12-21):
  * igBlendStateAttr (liga a mistura) + igBlendFunctionAttr (src/dst) na MESMA igAttrList do igMaterialAttr da parte;
  * o alpha do igColorAttr e do diffuse/ambient do igMaterialAttr (a textura pode continuar opaca).
  Ex.: models/HalJordan/greenbubble = SRC_ALPHA + ONE_MINUS_SRC_ALPHA com alpha 0.5;
       models/weapons/a_gl_sword_r (espada do Alan Scott) = SRC_ALPHA + ONE_MINUS_SRC_COLOR com alpha 1 ("brilho").

Quando o arquivo não tem esses tipos no esquema (ex.: models/safiraestrela/predator), eles são enxertados de um
modelo doador da mesma versão do IGB (igbwrite.graft_types) e os objetos novos vêm clonados do doador.

    info(dados)                       -> lista de partes {name, mode, alpha, has_blend}
    apply(dados, modo, alpha, doador) -> dados novos      (modo: MODES; doador: bytes ou None se não precisar)
    find_donor(dados, raízes)         -> caminho de um .igb com os tipos, mesma versão (ou None)
"""
from __future__ import annotations

import os
import struct

from .igb import Reader, need
from . import igbwrite

# enum IG_GFX_BLENDING_FUNCTION (igGfx.h): 0 ZERO, 1 ONE, 2 SRC_COLOR, 3 ONE_MINUS_SRC_COLOR, 4 SRC_ALPHA, 5 ONE_MINUS_SRC_ALPHA
MODES = {
    "normal": (4, 5),    # transparência comum, controlada pelo alpha (bolha do Hal Jordan)
    "brilho": (4, 3),    # o escuro some e o claro fica (espada do Alan Scott)
    "aditivo": (4, 1),   # soma luz ao que está atrás (fica sempre mais claro)
}
LABELS = {
    "opaco": "Opaco (sem transparência)",
    "normal": "Translúcido (como a bolha do Hal Jordan)",
    "brilho": "Brilho (como a espada do Alan Scott)",
    "aditivo": "Luz aditiva (soma luz ao fundo)",
}
BLEND_TYPES = ["igBlendStateAttr", "igBlendFunctionAttr"]


def _slots(rec, kind):
    return [s for s, f in sorted(rec.type.fields.items()) if f.kind == kind]


def _vec4(r: Reader, rec, slot):
    p = r.pos(rec, slot, 16)
    return list(struct.unpack_from("<4f", r.b, p)), p


def _parts(r: Reader):
    """Cada igAttrList que tem um igMaterialAttr = uma parte que pode ficar translúcida."""
    s = r.shift
    owner = {}
    for rec in r.records:
        if rec.type is not None and r.is_(rec, "igAttrSet"):
            for slot, f in rec.type.fields.items():
                if f.kind == "igObjectRefMetaField":
                    x = r.ref(r.f(rec, slot))
                    if x is not None and r.is_(x, "igAttrList"):
                        owner[x.id] = rec
    out = []
    for rec in r.records:
        if rec.type is None or not r.is_(rec, "igAttrList"):
            continue
        items = [x for x in r.list_(rec) if x is not None]
        names = [x.type.name for x in items]
        if "igMaterialAttr" not in names:
            continue
        get = lambda n: next((x for x in items if x.type.name == n), None)  # noqa: E731
        aset = owner.get(rec.id)
        out.append({"list": rec, "set": aset, "name": r.node_name(aset) if aset is not None else f"parte {len(out) + 1}",
                    "material": get("igMaterialAttr"), "color": get("igColorAttr"),
                    "state": get("igBlendStateAttr"), "func": get("igBlendFunctionAttr"),
                    "mem": r.f(rec, 4 + s)})
    return out


def info(data: bytes) -> list[dict]:
    r = Reader(data)
    res = []
    for p in _parts(r):
        mode = "opaco"
        if p["state"] is not None and p["func"] is not None:
            on = r.b[r.pos(p["state"], _slots(p["state"], "igBoolMetaField")[0], 1)]
            src, dst = (r.f(p["func"], k) for k in _slots(p["func"], "igEnumMetaField")[:2])
            if on:
                mode = next((m for m, v in MODES.items() if v == (src, dst)), f"outro ({src}/{dst})")
        dif, _ = _vec4(r, p["material"], _slots(p["material"], "igVec4fMetaField")[0])
        alpha = dif[3]
        if p["color"] is not None:
            alpha = min(alpha, _vec4(r, p["color"], _slots(p["color"], "igVec4fMetaField")[0])[0][3])
        res.append({"name": p["name"], "mode": mode, "alpha": round(alpha, 3),
                    "has_blend": p["state"] is not None and p["func"] is not None})
    return res


def needs_donor(data: bytes) -> bool:
    """True se alguma parte ainda não tem os atributos de blend e o esquema não tem os tipos."""
    r = Reader(data)
    have = {t.name for t in r.types}
    missing = any(p["state"] is None or p["func"] is None for p in _parts(r))
    return missing and not all(t in have for t in BLEND_TYPES)


def _donor_objs(d: Reader):
    st = next((x for x in d.records if x.type is not None and x.type.name == "igBlendStateAttr"), None)
    fn = next((x for x in d.records if x.type is not None and x.type.name == "igBlendFunctionAttr"), None)
    need(st is not None and fn is not None, "O modelo doador não tem igBlendStateAttr e igBlendFunctionAttr.")
    return st, fn


def has_blend_objects(data: bytes) -> bool:
    try:
        r = Reader(data)
    except Exception:  # noqa: BLE001
        return False
    names = {x.type.name for x in r.records if x.type is not None}
    return all(t in names for t in BLEND_TYPES)


def find_donor(data: bytes, roots: list[str], skip: str | None = None) -> str | None:
    """Um .igb (mesma versão) que já tenha os dois atributos de blend, para servir de doador dos tipos."""
    ver = Reader(data).version
    pref = ["models/haljordan/greenbubble.igb", "models/weapons/a_gl_sword_r.igb", "models/effects/greensheild.igb"]
    seen = []
    for root in roots:
        for rel in pref:
            p = os.path.join(root, *rel.split("/"))
            for cand in (p, p[:-4] + ".IGB"):
                if os.path.isfile(cand):
                    seen.append(cand)
    for root in roots:
        for sub in ("models", "effects"):
            base = os.path.join(root, sub)
            for dp, _, fs in os.walk(base):
                for f in fs:
                    if f.lower().endswith(".igb"):
                        seen.append(os.path.join(dp, f))
    done = set()
    for p in seen:
        k = os.path.normcase(os.path.abspath(p))
        if k in done or (skip and k == os.path.normcase(os.path.abspath(skip))):
            continue
        done.add(k)
        try:
            with open(p, "rb") as fh:
                b = fh.read()
            if b"igBlendFunctionAttr" not in b:
                continue
            if Reader(b).version == ver and has_blend_objects(b):
                return p
        except Exception:  # noqa: BLE001
            continue
    return None


def _patch_alpha(buf: bytearray, r: Reader, p, alpha: float):
    for rec, which in ((p["material"], (0, 1)), (p["color"], (0,))):
        if rec is None:
            continue
        slots = _slots(rec, "igVec4fMetaField")
        for k in which:
            if k < len(slots):
                _, at = _vec4(r, rec, slots[k])
                struct.pack_into("<f", buf, at + 12, float(alpha))


def apply(data: bytes, mode: str, alpha: float = 1.0, donor: bytes | None = None, parts: list[int] | None = None) -> bytes:
    """Deixa as partes (todas, ou os índices de 'parts' na ordem de info()) com este modo e alpha (0..1)."""
    need(mode == "opaco" or mode in MODES, f"Modo desconhecido: {mode}")
    alpha = max(0.0, min(1.0, float(alpha)))
    r = Reader(data)
    sel = [p for i, p in enumerate(_parts(r)) if parts is None or i in parts]
    need(sel, "Este modelo não tem partes com material (igMaterialAttr).")
    add = [p for p in sel if mode != "opaco" and (p["state"] is None or p["func"] is None)]
    if add:
        have = {t.name for t in r.types}
        if not all(t in have for t in BLEND_TYPES):
            need(donor is not None, "Este modelo não tem os tipos de transparência: escolha um modelo doador.")
            data = igbwrite.graft_types(data, donor, BLEND_TYPES)
        app = igbwrite.Appender(data)
        r = app.r
        src_r = Reader(donor) if donor is not None else r
        st_t, fn_t = _donor_objs(src_r if donor is not None else r)
        sel = [p for i, p in enumerate(_parts(r)) if parts is None or i in parts]
        for p in sel:
            if p["state"] is not None and p["func"] is not None:
                continue
            new = []
            for t, attr in ((st_t, "state"), (fn_t, "func")):
                if p[attr] is not None:
                    continue
                body = bytearray(src_r.b[t.start:t.end])
                for slot, f in t.type.fields.items():   # referências (extensão de equação) ficam vazias
                    if f.kind == "igObjectRefMetaField":
                        o = src_r.pos(t, slot) - t.start
                        body[o:o + 4] = struct.pack("<i", -1)
                if donor is not None:
                    new.append(app.add_foreign_bytes(src_r, t, bytes(body)))
                else:
                    new.append(app.clone_obj_bytes(t, bytes(body)))
            need(p["mem"] >= 0, "Lista de atributos sem bloco de memória.")
            app.grow_list(p["list"], new, p["mem"])
        data = app.build()
        r = Reader(data)
        sel = [p for i, p in enumerate(_parts(r)) if parts is None or i in parts]
    buf = bytearray(data)
    for p in sel:
        if p["state"] is not None:
            buf[r.pos(p["state"], _slots(p["state"], "igBoolMetaField")[0], 1)] = 0 if mode == "opaco" else 1
        if p["func"] is not None and mode != "opaco":
            src, dst = MODES[mode]
            e = _slots(p["func"], "igEnumMetaField")
            struct.pack_into("<i", buf, r.pos(p["func"], e[0]), src)
            struct.pack_into("<i", buf, r.pos(p["func"], e[1]), dst)
        _patch_alpha(buf, r, p, 1.0 if mode == "opaco" else alpha)
    out = bytes(buf)
    Reader(out)
    return out
