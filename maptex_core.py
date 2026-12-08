"""Lógica das texturas de mapa (sem tkinter): quem usa cada textura, aplicar em vários mapas e textura móvel.

Fatos (conferidos 2026-12-02):
  - A geometria do mapa NÃO tem textura animada no MUA. O movimento vem de um EFEITO (effects/*.xmlb) com
    'uvscroll' (velocidade da textura em u/v por segundo), posto no mapa por uma entidade
    actionent loopfx=<efeito> loopfxstarton=true, e listado no pacote do mapa (effect + texture).
  - Efeito com persistloop=1 recomeça a cada 'life' segundos: velocidade × life inteira = a volta fecha sem pulo.
  - A textura que o efeito usa é um .igb em textures/ (o efeito escreve 'textures/x.png', o jogo lê x.igb).
  - Muitas texturas se repetem entre mapas com o mesmo nome (star_skybox_bi em asgard1, sim_asgard1, valhalla1).
"""
from __future__ import annotations

import json
import os
import re

import numpy as np

import xmlb
from xmlb import Node

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX_FILE = os.path.join(HERE, "cache", "maptex_index.json")
FX_FOLDER = "map/movel"          # effects/map/movel/<nome>.xmlb
TEX_FOLDER = "textures/movel"    # textures/movel/<nome>.igb
TEMPLATE = "textures/ripplewater.igb"  # 256x256 RGBA: molde das texturas de efeito
EXTS = ("engb", "xmlb", "itab")


# ------------------------------------------------------------------ índice: quais mapas usam cada textura
def map_igbs(root: str) -> list[str]:
    out = []
    base = os.path.join(root, "maps")
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if f.lower().endswith(".igb"):
                out.append(os.path.join(dirpath, f))
    return sorted(out)


def index(root: str, progress=None) -> dict:
    """{caminho do .igb: [{n, label, w, h, fmt}]} de todos os mapas (cache por data/tamanho do arquivo)."""
    from galeria import igb
    try:
        with open(INDEX_FILE, encoding="utf-8") as f:
            cache = json.load(f)
    except Exception:  # noqa: BLE001
        cache = {}
    out, changed = {}, False
    files = map_igbs(root)
    for i, p in enumerate(files):
        st = os.stat(p)
        key = os.path.normcase(os.path.abspath(p))
        c = cache.get(key)
        if c and c.get("mt") == st.st_mtime and c.get("sz") == st.st_size:
            out[p] = c["t"]
            continue
        if progress:
            progress(i, len(files), os.path.basename(p))
        try:
            with open(p, "rb") as f:
                t = [{k: x[k] for k in ("n", "label", "w", "h", "fmt")} for x in igb.texture_names(f.read())]
        except Exception:  # noqa: BLE001
            t = []
        cache[key] = {"mt": st.st_mtime, "sz": st.st_size, "t": t}
        out[p] = t
        changed = True
    if changed:
        os.makedirs(os.path.dirname(INDEX_FILE), exist_ok=True)
        with open(INDEX_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    return out


def users_of(root: str, label: str, idx: dict | None = None) -> list[tuple[str, int, int, int]]:
    """[(caminho .igb, índice, largura, altura)] de todos os mapas que têm uma textura com esse nome."""
    idx = idx if idx is not None else index(root)
    lab = label.lower()
    return [(p, t["n"], t["w"], t["h"]) for p, ts in idx.items() for t in ts if t["label"].lower() == lab]


def zone_of(root: str, igb_path: str) -> str:
    rel = os.path.relpath(os.path.splitext(igb_path)[0], os.path.join(root, "maps"))
    return rel.replace("\\", "/")


def replace_in(path: str, n: int, image) -> bytes:
    """Bytes do .igb com a textura n trocada pela imagem (ajustada ao tamanho dela)."""
    from galeria import igb
    from PIL import Image
    with open(path, "rb") as f:
        data = f.read()
    flip = igb.stored_upside_down(data, path)
    info = igb.texture_names(data)[n]
    img = image.convert("RGBA")
    if img.size != (info["w"], info["h"]):
        img = img.resize((info["w"], info["h"]), Image.LANCZOS)
    return igb.replace_skin_texture(data, n, img, flip=flip)


# ------------------------------------------------------------------ onde a textura aparece no mapa
def surface(path: str, n: int) -> dict:
    """Malhas do mapa que usam a textura n: {'center', 'size', 'normal' (None = curva), 'bmin', 'bmax', 'tris'}."""
    from galeria import igb
    with open(path, "rb") as f:
        data = f.read()
    r = igb.Reader(data)
    seen, img_id = set(), None
    for t in r.of_type("igTextureAttr"):
        try:
            img = r.ref(r.f(t, 12))
        except igb.IgbError:
            continue
        if not r.is_(img, "igImage") or img.id in seen:
            continue
        if len(seen) == n:
            img_id = img.id
            break
        seen.add(img.id)
    if img_id is None:
        raise ValueError("textura não encontrada no arquivo")
    old = igb.MAX_PREVIEW
    igb.MAX_PREVIEW = 5_000_000
    try:
        rd = igb._ModelReader(data)
        model = rd.read()
    finally:
        igb.MAX_PREVIEW = old
    arr = rd.surfaces.get(img_id)
    meshes = [m for m in model.meshes if arr is not None and m.tex is arr]
    if not meshes:
        raise ValueError("nenhuma parte do mapa usa essa textura (pode estar num objeto à parte)")
    pts = np.concatenate([np.asarray(m.pos, np.float64) for m in meshes])
    bmin, bmax = pts.min(0), pts.max(0)
    nsum, area = np.zeros(3), 0.0
    for m in meshes:
        p = np.asarray(m.pos, np.float64)
        tr = np.asarray(m.tris)
        c = np.cross(p[tr[:, 1]] - p[tr[:, 0]], p[tr[:, 2]] - p[tr[:, 0]])
        nsum += c.sum(0)
        area += np.linalg.norm(c, axis=1).sum()
    flat = area > 0 and np.linalg.norm(nsum) / area > 0.9
    normal = nsum / np.linalg.norm(nsum) if flat else None
    return {"center": (bmin + bmax) / 2, "size": float((bmax - bmin).max()), "normal": normal, "bmin": bmin,
            "bmax": bmax, "tris": int(sum(len(m.tris) for m in meshes))}


def world_extent(engb_path: str, root: str | None = None, zone: str | None = None):
    """(mínimo, máximo) da área jogável: extent_min/max do mundo; sem isso, o minimapa (x, y)."""
    try:
        r = xmlb.load_file(engb_path)
        w = next((e for e in r.children if e.name == "entity" and not e.get("classname")), None)
        lo = np.array([float(x) for x in w.get("extent_min").split()])
        hi = np.array([float(x) for x in w.get("extent_max").split()])
        return lo, hi
    except Exception:  # noqa: BLE001
        pass
    if root and zone:
        try:
            import automap
            z = automap.Automap(automap.find(root, zone))
            x0, y0, x1, y1 = z.bounds
            return np.array([x0, y0, -1000.0]), np.array([x1, y1, 3000.0])
        except Exception:  # noqa: BLE001
            pass
    return None


def placement(surf: dict, extent) -> dict:
    """Como pôr o efeito: {'kind': 'sprite'|'oriented'|'envolve', 'pos', 'axis', 'size', 'why'}."""
    c, size = surf["center"], surf["size"]
    if extent is not None:
        lo, hi = extent
        if (surf["bmin"][:2] <= lo[:2]).all() and (surf["bmax"][:2] >= hi[:2]).all():
            return {"kind": "envolve", "pos": c, "axis": None, "size": size,
                    "why": "a superfície envolve o mapa inteiro (céu/cúpula): um efeito não cobre isso. Troque só a "
                           "imagem; o movimento funciona em superfícies planas (quadros, telas, água, cachoeira)."}
        mid = (lo + hi) / 2
    else:
        mid = c
    if surf["normal"] is not None:
        nrm = surf["normal"]
        if np.dot(mid - c, nrm) < 0:   # vira para o lado do mapa jogável
            nrm = -nrm
        far = extent is not None and np.linalg.norm((c - mid)[:2]) > np.linalg.norm((hi - lo)[:2]) * 0.9
        pos = c + nrm * (max(8.0, size * 0.02) if not far else max(50.0, size * 0.08))
        return {"kind": "sprite" if far else "oriented", "pos": pos, "axis": nrm, "size": size / 2,
                "why": ("longe do mapa jogável: uma placa sempre de frente para a câmera" if far else
                        "superfície plana: uma placa deitada sobre ela")}
    return {"kind": "sprite", "pos": c, "axis": None, "size": size / 2,
            "why": "superfície curva: uma placa de frente para a câmera no meio dela"}


# ------------------------------------------------------------------ efeito de textura móvel
def _color(r, g, b, a):  # 0xAABBGGRR
    return str((int(a) << 24) | (int(b) << 16) | (int(g) << 8) | int(r))


def safe_name(s: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", s.lower()).strip("_")[:40] or "textura"


def moving_plan(proj, zone: str, name: str, image, place: dict, speed=(0.25, 0.0), opacity: float = 0.7,
                tint=(255, 255, 255), repeat: float = 2.0, blend: str = "alphaadditive") -> tuple[dict, list[str]]:
    """Arquivos para pôr uma textura móvel no mapa 'zone'. Devolve ({caminho: Node | bytes}, linhas)."""
    from galeria import igb
    root = proj.root
    key = safe_name(name)
    fx = f"{FX_FOLDER}/{key}"
    tex = f"{TEX_FOLDER}/{key}"
    fxp = os.path.join(root, "effects", *fx.split("/")) + ".xmlb"
    texp = os.path.join(root, *tex.split("/")) + ".igb"
    if os.path.isfile(fxp) or os.path.isfile(texp):
        raise FileExistsError(f"já existe um efeito/textura '{key}': escolha outro nome")
    tpl = os.path.join(root, *TEMPLATE.split("/"))
    if not os.path.isfile(tpl):
        raise FileNotFoundError(f"{TEMPLATE} (molde da textura) não está no mod")
    with open(tpl, "rb") as f:
        tex_bytes = igb.replace_texture(f.read(), image.convert("RGBA"), False)
    su, sv = speed
    fastest = max(abs(su), abs(sv)) or 0.25
    life = max(1.0, round(1.0 / fastest, 2))           # uma volta por ciclo: sem pulo ao recomeçar
    su, sv = round(round(su * life) / life, 4), round(round(sv * life) / life, 4)
    col = _color(*tint, max(1, min(255, int(opacity * 255))))
    attrs = [["acceleration", "0 0 0 0 0 0"], ["alpha", "0 0 1 0 0 1"], ["blend", blend], ["count", "1 1"],
             ["delay", "0 0"], ["drag", "0 0"], ["endcolor1", col], ["endcolor2", col], ["gravity", "0 0"],
             ["height", "0 0"], ["interval", "0"], ["life", f"{life:g} {life:g}"], ["midcolor1", col], ["midcolor2", col],
             ["name", key], ["origin", "0 0 0 0 0 0"], ["origin2", "0 0 0 0 0 0"], ["primitiveflags", "256"],
             ["primitiveflags2", "0"], ["radius", "0 0"], ["radius2", "0 0"], ["rotation", "0 0 0 0 0 0"],
             ["rotationaxis", "1 0 0 1 0 0"], ["rotationradius", "0 0 0 0 0 0"],
             ["size", f"0 0 {place['size']:.0f} 0 0 {place['size']:.0f}"], ["spawnflags", "0"],
             ["startcolor1", col], ["startcolor2", col], ["texture", tex + ".png"],
             ["uvscale", f"0 0 {repeat:g} 0 0 {repeat:g}"], ["uvscroll", f"{su:g} {sv:g} 0 {su:g} {sv:g} 0"],
             ["velocity", "0 0 0 0 0 0"], ["viewoffset", "0"]]
    kind = "OrientedSprite" if place["kind"] == "oriented" else "Sprite"
    if kind == "OrientedSprite":
        ax = place["axis"]
        attrs.append(["orientaxis", f"{ax[0]:.3f} {ax[1]:.3f} {ax[2]:.3f} {ax[0]:.3f} {ax[1]:.3f} {ax[2]:.3f}"])
    attrs.sort(key=lambda a: a[0])
    effect = Node("Effect", [["persistloop", "1"]], [Node(kind, attrs)])
    changes = {fxp: effect, texp: tex_bytes}
    lines = [f"effects/{fx}.xmlb: novo ({kind}, uvscroll {su:g}/{sv:g} por s, ciclo {life:g} s, opacidade "
             f"{int(opacity * 100)}%)", f"{tex}.igb: imagem da textura móvel (256x256)"]
    ent = f"movel_{key}"
    pos = " ".join(f"{v:.1f}" for v in place["pos"])
    parts = zone.split("/")
    for ext in EXTS:
        p = os.path.join(root, "maps", *parts) + "." + ext
        if not os.path.isfile(p):
            continue
        r = xmlb.load_file(p)
        if any(e.name == "entity" and e.get("name") == ent for e in r.children):
            raise FileExistsError(f"{os.path.basename(p)} já tem {ent}")
        e = Node("entity", [["alwaysvisible", "true"], ["classname", "actionent"], ["loopfx", fx],
                            ["loopfxstarton", "true"], ["name", ent], ["nocollide", "true"], ["smartent", "false"]])
        inst = Node("entinst", [["type", ent]], [Node("inst", [["extents", "-6 -6 -6 6 6 6"], ["name", ent],
                                                               ["pos", pos]])])
        last_e = max(i for i, c in enumerate(r.children) if c.name == "entity")
        r.children.insert(last_e + 1, e)
        r.children.append(inst)
        changes[p] = r
        lines.append(f"maps/{zone}.{ext}: entidade {ent} em {pos}")
    pp = os.path.join(root, "packages", "generated", "maps", *parts[:-1], parts[-1] + ".pkgb")
    if os.path.isfile(pp):
        pk = xmlb.load_file(pp)
        have = {(c.name, (c.get("filename") or "").lower()) for c in pk.children}
        for nm, fn in (("effect", fx), ("texture", tex)):
            if (nm, fn.lower()) not in have:
                pk.children.append(Node(nm, [["filename", fn]]))
        changes[pp] = pk
        lines.append(f"packages/generated/maps/{zone}.pkgb: + effect {fx}, + texture {tex}")
    else:
        lines.append(f"ATENÇÃO: o mapa não tem pacote em packages/generated/maps/{zone}.pkgb")
    return changes, lines


def apply(proj, changes: dict, label: str) -> dict:
    """Grava com backup e histórico (o mesmo Histórico do Simulations, que aceita bytes e XMLB)."""
    from simulador import core
    return core.apply(proj, changes, [], label)
