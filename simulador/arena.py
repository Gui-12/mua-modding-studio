"""Arenas do simulador: criar uma arena nova a partir de QUALQUER mapa que tenha minimapa, e pôr/mover pontos (slots).

Fatos (conferidos neste mod):
  - ARENA em data/simulator.engb: title (o COURSE aponta por ele), info, zone (sim/sim_heli1).
  - Os arquivos binários do mapa (maps/<zona>.igb, .navb, .boyb, .shd) não guardam o nome do mapa: copiar com outro
    nome funciona. O minimapa é automaps/<zona>.zam; o 'ator da zona' é actors/zone_<nome>.igb.
  - O .engb da arena é um .engb de mapa comum: os inimigos nascem em 'playerstartent' com slot=N; o time nasce no
    playerstartent 'allinone' (o com default=true). A posição fica no 'inst pos' do 'entinst type=<nome>'.
  - Um mapa da história traz coisas da história: spawners, saídas (zonelinkent), discos/pontos de save
    (rememberent), gatilhos de script, conversas, tela preta no começo (startblack), combate travado (combatlocked).
    A arena nova tira tudo isso e transforma o lugar de cada spawner da história num slot.
Não depende de tkinter.
"""
from __future__ import annotations

import os
import re

import xmlb
from xmlb import Node

from . import core

REMOVE_CLASSES = {"monsterspawnerent", "zonelinkent", "rememberent", "scripttriggerent", "interactent", "treasureent",
                  "scripted_observerent"}
WORLD_DROP = ("startblack", "nosave", "combatlocked", "zonescript", "level")
PRECACHE_DROP = {"conversation", "dialog", "script"}
MAP_BIN = ("igb", "navb", "boyb", "shd")
SLOT_PREFIX = "sim_slot"
MIN_GAP = 48.0  # pontos mais perto que isso viram um só


def _ci(folder, name):
    return core._ci_file(folder, name)


def map_file(proj, zone: str, ext: str) -> str | None:
    parts = zone.replace("\\", "/").strip("/").split("/")
    return _ci(os.path.join(proj.root, "maps", *parts[:-1]), f"{parts[-1]}.{ext}")


# ------------------------------------------------------------------ mapas que podem virar arena
def minimap_maps(proj) -> list[dict]:
    """Todo mapa com minimapa (.zam) e com o mapa em si (.engb e .igb) no mod: [{zone, title, group, is_sim}]."""
    base = os.path.join(proj.root, "automaps")
    names = {}
    try:
        import lugares.core as lc
        for z in lc.zones(proj):
            names[z.get("name").lower()] = z.get("savename") or ""
    except Exception:
        pass
    out = []
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if not f.lower().endswith(".zam"):
                continue
            zone = os.path.relpath(os.path.join(dirpath, f[:-4]), base).replace("\\", "/")
            if not (map_file(proj, zone, "engb") and map_file(proj, zone, "igb")):
                continue
            group = zone.split("/")[0] if "/" in zone else "outros"
            place = names.get(zone.lower(), "")
            out.append({"zone": zone, "group": group, "is_sim": group.lower() == "sim",
                        "title": f"{zone.split('/')[-1]}" + (f"  ·  {place}" if place else "")})
    order = {"act1": 1, "act2": 2, "act3": 3, "act4": 4, "act5": 5, "sim": 6}
    out.sort(key=lambda d: (order.get(d["group"].lower(), 9), d["zone"].lower()))
    return out


# ------------------------------------------------------------------ altura do chão
FLOOR_CLASSES = ("playerstartent", "monsterspawnerent", "waypointent")


def nearby_z(root: Node, x: float, y: float) -> float:
    """Altura para um ponto novo: a do ponto de chão mais perto (início, spawner, waypoint; senão qualquer entidade).
    O z do minimapa não serve: é só uma camada de desenho (ex.: 50 num mapa cujo chão está em 360-480)."""
    cls = {e.get("name"): (e.get("classname") or "").lower() for e in root.children if e.name == "entity"}
    best, best_any = None, None
    for ei in root.children:
        if ei.name != "entinst":
            continue
        for inst in ei.children:
            try:
                px, py, pz = (float(t) for t in (inst.get("pos") or "").split()[:3])
            except ValueError:
                continue
            d = (px - x) ** 2 + (py - y) ** 2
            if cls.get(ei.get("type")) in FLOOR_CLASSES and (best is None or d < best[0]):
                best = (d, pz)
            if cls.get(ei.get("type")) != "lightent" and (best_any is None or d < best_any[0]):
                best_any = (d, pz)
    pick = best if best is not None and (best_any is None or best[0] < best_any[0] * 9 + 300 ** 2) else best_any
    return pick[1] if pick else 0.0


def on_floor(zam, x: float, y: float) -> bool:
    if zam is None:
        return True
    v = zam.verts
    for a, b, c, wall in zam.triangles():
        if wall:
            continue
        (x1, y1, _), (x2, y2, _), (x3, y3, _) = v[a], v[b], v[c]
        den = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
        if not den:
            continue
        l1 = ((y2 - y3) * (x - x3) + (x3 - x2) * (y - y3)) / den
        l2 = ((y3 - y1) * (x - x3) + (x1 - x3) * (y - y3)) / den
        if l1 >= 0 and l2 >= 0 and l1 + l2 <= 1:
            return True
    return False


def _fmt(*vals) -> str:
    return " ".join(f"{round(v, 2):g}" for v in vals)


# ------------------------------------------------------------------ pontos (slots) num .engb de arena
def _ent(root, name):
    return next((e for e in root.children if e.name == "entity" and e.get("name") == name), None)


def _inst(root, name):
    return next((e for e in root.children if e.name == "entinst" and e.get("type") == name), None)


def slot_names(root) -> dict[int, str]:
    out = {}
    for e in root.children:
        if e.name == "entity" and (e.get("classname") or "").lower() == "playerstartent" and e.get("slot"):
            try:
                out[int(e.get("slot"))] = e.get("name")
            except ValueError:
                pass
    return out


def team_start(root) -> str | None:
    """Nome do ponto onde o time começa: o 'default', senão o primeiro allinone, senão o primeiro sem slot."""
    st = [e for e in root.children if e.name == "entity" and (e.get("classname") or "").lower() == "playerstartent"
          and not e.get("slot")]
    for cond in (lambda e: e.get("default") == "true", lambda e: e.get("allinone") == "true", lambda e: True):
        for e in st:
            if cond(e) and _inst(root, e.get("name")) is not None:
                return e.get("name")
    return None


def _insert_entity(root, ent: Node, inst: Node):
    last_e = max([i for i, c in enumerate(root.children) if c.name == "entity"] or [-1])
    root.children.insert(last_e + 1, ent)
    last_i = max([i for i, c in enumerate(root.children) if c.name == "entinst"] or [len(root.children) - 1])
    root.children.insert(last_i + 1, inst)


def _slot_nodes(name: str, n: int, x, y, z, orient="0 0 0") -> tuple[Node, Node]:
    ent = Node("entity", [["classname", "playerstartent"], ["name", name], ["nocollide", "true"], ["slot", str(n)]])
    inst = Node("entinst", [["type", name]],
                [Node("inst", [["name", name], ["orient", orient], ["pos", _fmt(x, y, z)]])])
    return ent, inst


def add_slot(roots: dict, x: float, y: float, z: float, orient: str = "0 0 0") -> int:
    """Ponto novo em todas as variantes (.engb/.xmlb/.itab) do mapa da arena. Devolve o número do slot."""
    first = next(iter(roots.values()))
    n = max(list(slot_names(first)) + [0]) + 1
    name = f"{SLOT_PREFIX}{n:02d}"
    k = 2
    while any(_ent(r, name) is not None for r in roots.values()):
        name = f"{SLOT_PREFIX}{n:02d}_{k}"
        k += 1
    for r in roots.values():
        ent, inst = _slot_nodes(name, n, x, y, z, orient)
        _insert_entity(r, ent, inst)
    return n


def move_point(roots: dict, ent_name: str, x: float, y: float, z: float) -> bool:
    ok = False
    for r in roots.values():
        ei = _inst(r, ent_name)
        if ei is None or not ei.children:
            continue
        inst = ei.children[0]
        inst.set("pos", _fmt(x, y, z))
        ok = True
    return ok


def remove_slot(roots: dict, n: int) -> bool:
    ok = False
    for r in roots.values():
        name = slot_names(r).get(n)
        if not name:
            continue
        r.children[:] = [c for c in r.children if not ((c.name == "entity" and c.get("name") == name) or
                                                       (c.name == "entinst" and c.get("type") == name))]
        ok = True
    return ok


def point_pos(root, ent_name: str):
    ei = _inst(root, ent_name)
    if ei is None or not ei.children:
        return None
    try:
        return tuple(float(t) for t in (ei.children[0].get("pos") or "").split()[:3])
    except ValueError:
        return None


# ------------------------------------------------------------------ mapa da história -> .engb de arena
def strip_story(root: Node) -> tuple[Node, dict]:
    """Cópia sem as coisas da história; cada spawner da história vira um slot. Devolve (raiz, resumo)."""
    r = root.clone()
    removed = {}
    spawn_pts = []
    gone = set()
    for e in r.children:
        if e.name != "entity":
            continue
        cls = (e.get("classname") or "").lower()
        if cls in REMOVE_CLASSES:
            gone.add(e.get("name"))
            removed[cls] = removed.get(cls, 0) + 1
            if cls == "monsterspawnerent":
                spawn_pts.append(e.get("name"))
    pts = []
    for name in spawn_pts:
        ei = _inst(r, name)
        for inst in (ei.children if ei is not None else []):
            try:
                x, y, z = (float(t) for t in (inst.get("pos") or "").split()[:3])
            except ValueError:
                continue
            if all((x - a) ** 2 + (y - b) ** 2 > MIN_GAP ** 2 for a, b, _c, _o in pts):
                pts.append((x, y, z, inst.get("orient") or "0 0 0"))
    stripped_scripts = 0
    start0 = team_start(r)
    kept = []
    for c in r.children:
        if c.name == "entity" and c.get("name") in gone:
            continue
        if c.name == "entinst" and c.get("type") in gone:
            continue
        if c.name == "precache" and (c.get("type") or "").lower() in PRECACHE_DROP:
            continue
        if c.name == "entity":
            cls = (c.get("classname") or "").lower()
            if not cls:  # world
                c.attrs[:] = [a for a in c.attrs if a[0] not in WORLD_DROP]
            n0 = len(c.attrs)
            c.attrs[:] = [a for a in c.attrs if not a[0].lower().endswith("script") and a[0].lower() != "conversation"]
            stripped_scripts += n0 - len(c.attrs)
            if cls == "playerstartent":
                c.attrs[:] = [a for a in c.attrs if a[0] not in ("prevzone", "prevlink", "default")]
        kept.append(c)
    r.children[:] = kept
    start = start0 if start0 and _ent(r, start0) is not None else team_start(r)
    if start:  # um só início do time (os outros eram chegadas de outras zonas)
        extra = {e.get("name") for e in r.children if e.name == "entity" and e.get("name") != start and
                 (e.get("classname") or "").lower() == "playerstartent" and not e.get("slot")}
        r.children[:] = [c for c in r.children if not ((c.name == "entity" and c.get("name") in extra) or
                                                       (c.name == "entinst" and c.get("type") in extra))]
        e = _ent(r, start)
        e.set("default", "true")
        e.attrs.sort(key=lambda a: a[0])
    for i, (x, y, z, o) in enumerate(pts, 1):
        ent, inst = _slot_nodes(f"{SLOT_PREFIX}{i:02d}", i, x, y, z, o)
        _insert_entity(r, ent, inst)
    return r, {"removed": removed, "slots": len(pts), "scripts": stripped_scripts, "start": start}


def _rewrite_pkg(pkg: Node, src_zone: str, new_zone: str, src_base: str, new_base: str) -> Node:
    p = pkg.clone()
    low_src = src_zone.lower()
    keep = []
    for n in p.children:
        f = n.get("filename") or ""
        fl = f.lower().replace("\\", "/")
        if fl.startswith(("scripts/", "conversations/", "dialogs/")) or fl.startswith("hud/hud_head"):
            continue
        if fl in (f"maps/{low_src}", f"automaps/{low_src}"):
            n.set("filename", f[: f.lower().index(low_src)] + new_zone)
        elif fl == f"zone_{src_base.lower()}":
            n.set("filename", f"zone_{new_base}")
        keep.append(n)
    p.children[:] = keep
    return p


def _base(key: str) -> str:
    key = re.sub(r"[^a-z0-9_]", "", key.lower())
    return key if key.startswith("sim_") else "sim_" + key


def free_key(proj, src_zone: str) -> str:
    """Nome de arquivo livre para uma arena feita de src_zone (sim_stark1, sim_stark1_2...)."""
    b = _base(src_zone.split("/")[-1])
    k, n = b, 2
    while map_file(proj, f"sim/{k}", "engb") or map_file(proj, f"sim/{k}", "igb"):
        k, n = f"{b}_{n}", n + 1
    return k


def free_title(sim_root: Node, title: str) -> str:
    have = {(a.get("title") or "").lower() for a in core.arenas(sim_root)}
    t, n = title, 2
    while t.lower() in have:
        t, n = f"{title} {n}", n + 1
    return t


def name_problem(proj, sim_root: Node, key: str, title: str) -> str:
    """'' se nome de arquivo e título servem; senão o motivo."""
    if not re.sub(r"[^a-z0-9_]", "", key.lower()):
        return "Escolha um nome de arquivo (letras, números e _)."
    b = _base(key)
    if map_file(proj, f"sim/{b}", "engb") or map_file(proj, f"sim/{b}", "igb"):
        return f"maps/sim/{b} já existe: escolha outro nome de arquivo."
    if any((a.get("title") or "").lower() == title.strip().lower() for a in core.arenas(sim_root)):
        return f"Já existe uma arena chamada '{title.strip()}'."
    return ""


def new_arena(proj, sim_root: Node, src_zone: str, key: str, title: str) -> dict:
    """Monta (sem gravar) uma arena nova a partir do mapa src_zone.
    Devolve {arena: Node ARENA, zone, changes: {caminho: Node}, copies: [(origem, destino)], lines, summary}."""
    if not re.sub(r"[^a-z0-9_]", "", key.lower()):
        raise ValueError("nome da arena vazio")
    base = _base(key)
    zone = f"sim/{base}"
    title = title.strip() or base
    if any((a.get("title") or "").lower() == title.lower() for a in core.arenas(sim_root)):
        raise FileExistsError(f"já existe uma arena chamada '{title}'")
    if map_file(proj, zone, "engb") or map_file(proj, zone, "igb"):
        raise FileExistsError(f"maps/{zone} já existe: escolha outro nome")
    src_engb = map_file(proj, src_zone, "engb")
    if not src_engb or not map_file(proj, src_zone, "igb"):
        raise FileNotFoundError(f"o mapa {src_zone} não está completo no mod (.engb e .igb)")
    src_base = src_zone.split("/")[-1]
    dst_dir = os.path.join(proj.root, "maps", "sim")
    changes, copies, lines = {}, [], []
    summary = None
    for ext in core.SIM_EXTS:
        sp = map_file(proj, src_zone, ext)
        if not sp:
            continue
        r, s = strip_story(xmlb.load_file(sp))
        changes[os.path.join(dst_dir, f"{base}.{ext}")] = r
        if ext == "engb":
            summary = s
    changes[os.path.join(dst_dir, f"{base}.chrb")] = Node("characters", [])
    for ext in MAP_BIN:
        sp = map_file(proj, src_zone, ext)
        if sp:
            copies.append((sp, os.path.join(dst_dir, f"{base}.{ext}")))
    import automap
    zp = automap.find(proj.root, src_zone)
    if zp:
        copies.append((zp, os.path.join(proj.root, "automaps", "sim", f"{base}.zam")))
    za = _ci(os.path.join(proj.root, "actors"), f"zone_{src_base}.igb")
    if za:
        copies.append((za, os.path.join(proj.root, "actors", f"zone_{base}.igb")))
    parts = src_zone.split("/")
    pp = _ci(os.path.join(proj.root, "packages", "generated", "maps", *parts[:-1]), f"{parts[-1]}.pkgb")
    if pp:
        pkg = _rewrite_pkg(xmlb.load_file(pp), src_zone, zone, src_base, base)
    else:
        pkg = Node("packagedef", [], [Node("zone", [["filename", f"maps/{zone}"]])])
    changes[os.path.join(proj.root, "packages", "generated", "maps", "sim", f"{base}.pkgb")] = pkg
    arena = Node("ARENA", [["info", title], ["title", title], ["zone", zone]])
    rm = ", ".join(f"{v} {k}" for k, v in sorted(summary["removed"].items())) if summary else "-"
    lines += [f"ARENA NOVA '{title}'  ->  maps/{zone}  (a partir de {src_zone})",
              f"  tirado do mapa: {rm}; {summary['scripts'] if summary else 0} ligação(ões) de script",
              f"  {summary['slots'] if summary else 0} slot(s) criados onde a história punha inimigos; "
              f"o time começa em {summary.get('start') if summary else '?'}",
              f"  copiados: {', '.join(os.path.basename(d) for _s, d in copies)}",
              f"  criados: {', '.join(os.path.relpath(p, proj.root).replace(os.sep, '/') for p in changes)}"]
    map_roots = [os.path.join(dst_dir, f"{base}.{ext}") for ext in core.SIM_EXTS
                 if os.path.join(dst_dir, f"{base}.{ext}") in changes]
    return {"arena": arena, "zone": zone, "changes": changes, "copies": copies, "lines": lines, "summary": summary,
            "zam": zp, "src_zone": src_zone, "map_roots": map_roots}


def load_roots(proj, zone: str) -> dict:
    """{caminho: Node} das variantes do .engb da arena (cópias para editar)."""
    out = {}
    for ext in core.SIM_EXTS:
        p = map_file(proj, zone, ext)
        if p:
            out[p] = xmlb.load_file(p)
    return out


def courses_using_slot(sim_root: Node, arena_title: str, n: int, skip: str | None = None) -> list[str]:
    return [c.get("name") for c in core.courses(sim_root) if c.get("arena") == arena_title and c.get("name") != skip
            and any(s.get("slot") == str(n) for s in core.spawners(c))]
