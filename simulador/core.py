"""Lógica do módulo Simulations: missões do simulador (comic missions) do data/simulator.

Guia: tools/functions/simulations.md. Resumo:
  disco no mapa da história (rememberent, actscript loadSimulatorComicMission('CMX'))
    -> COURSE CMX em data/simulator.engb (hero, arena, bossname, SPAWNER por slot, CONVERSATION, SOUNDFILE, REWARD)
    -> packages/generated/simulations/cmx.pkgb + maps/sim/simchars/cmx.chrb + conversations/sim/<pasta>/...
Não depende de tkinter.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import time
from dataclasses import dataclass, field

import xmlb
from xmlb import Node

HERE = os.path.dirname(os.path.abspath(__file__))
HISTORY_DIR = os.path.join(HERE, "historico")
SIM_EXTS = ("engb", "xmlb", "itab")  # .engb = inglês (o jogo em inglês lê esse); .xmlb = chaves; .itab = italiano
MAX_CHRB = 13
SPAWNER_FLAGS = ("villain", "disabled", "neutral", "smart", "removewhensmart", "nograb", "noaidisable", "script",
                 "undying", "levelset", "damagereduction25", "damagereduction50", "damagereduction75",
                 "damageresistance50", "damageresistance75")
SPAWNER_NUMS = ("slot", "count", "delaymin", "delaymax", "aggressionlevel", "level")
DISC_RE = re.compile(r"""loadSimulatorComicMission\(\s*['"]([A-Za-z0-9_]+)['"]\s*\)""")


def _ci_file(folder: str, name: str) -> str | None:
    p = os.path.join(folder, name)
    if os.path.isfile(p):
        return p
    try:
        low = name.lower()
        for f in os.listdir(folder):
            if f.lower() == low:
                return os.path.join(folder, f)
    except OSError:
        pass
    return None


def checked_bytes(root: Node) -> bytes:
    data = xmlb.write_binary(root)
    if not xmlb.read_binary(data).same_as(root):
        raise ValueError("o XMLB gerado não confere (nada foi gravado)")
    return data


def sort_attrs(n: Node):
    n.attrs.sort(key=lambda a: a[0])


# ------------------------------------------------------------------ simulator
def sim_paths(proj) -> dict:
    base = os.path.join(proj.root, "data")
    return {e: p for e in SIM_EXTS if (p := _ci_file(base, f"simulator.{e}"))}


def load_sim(proj) -> Node:
    p = sim_paths(proj).get("engb")
    if not p:
        raise FileNotFoundError("data/simulator.engb não existe")
    return xmlb.load_file(p)


def courses(root: Node) -> list[Node]:
    return [c for c in root.children if c.name == "COURSE"]


def arenas(root: Node) -> list[Node]:
    return [c for c in root.children if c.name == "ARENA"]


def course(root: Node, name: str) -> Node | None:
    return next((c for c in courses(root) if (c.get("name") or "").lower() == name.lower()), None)


def arena_of(root: Node, title: str) -> Node | None:
    return next((a for a in arenas(root) if (a.get("title") or "") == title), None)


def pkg_path(proj, name: str) -> str:
    return _ci_file(os.path.join(proj.root, "packages", "generated", "simulations"), f"{name.lower()}.pkgb") or \
        os.path.join(proj.root, "packages", "generated", "simulations", f"{name.lower()}.pkgb")


def chrb_path(proj, name: str) -> str:
    return _ci_file(os.path.join(proj.root, "maps", "sim", "simchars"), f"{name.lower()}.chrb") or \
        os.path.join(proj.root, "maps", "sim", "simchars", f"{name.lower()}.chrb")


def conv_path(proj, file: str, ext: str = "engb") -> str | None:
    """'sim/spiderman/intro' (como no CONVERSATION) ou 'conversations/sim/...' (precache) -> arquivo."""
    f = file.replace("\\", "/").strip("/")
    if f.lower().startswith("conversations/"):
        f = f[len("conversations/"):]
    parts = f.split("/")
    return _ci_file(os.path.join(proj.root, "conversations", *parts[:-1]), f"{parts[-1]}.{ext}")


def conversations_of(c: Node) -> list[tuple[str, str]]:
    """[(papel, id da conversa sem 'conversations/')]: intro/villain/epilogue e as de precache."""
    out = []
    for k in c.children:
        if k.name == "CONVERSATION" and k.get("file"):
            out.append((k.get("name") or "?", k.get("file")))
        elif k.name == "precache" and (k.get("type") or "").lower() == "conversation" and k.get("file"):
            f = k.get("file")
            out.append(("extra", f[len("conversations/"):] if f.lower().startswith("conversations/") else f))
    return out


def soundfile(c: Node) -> str:
    return next((k.get("file") or "" for k in c.children if k.name == "SOUNDFILE"), "")


def spawners(c: Node) -> list[Node]:
    return [k for k in c.children if k.name == "SPAWNER"]


# ------------------------------------------------------------------ personagens
def herostat(proj) -> dict[str, Node]:
    p = proj.resolve("data/herostat")
    return {s.get("name").lower(): s for s in proj.load(p).children if s.name == "stats" and s.get("name")} if p else {}


def npcstat(proj) -> dict[str, Node]:
    p = proj.resolve("data/npcstat")
    return {s.get("name").lower(): s for s in proj.load(p).children if s.name == "stats" and s.get("name")} if p else {}


# ------------------------------------------------------------------ arena
def arena_map(proj, zone: str) -> str | None:
    parts = (zone or "").replace("\\", "/").split("/")
    return _ci_file(os.path.join(proj.root, "maps", *parts[:-1]), f"{parts[-1]}.engb") if zone else None


_ARENA: dict = {}


def arena_info(proj, zone: str, root: Node | None = None) -> dict:
    """{'slots': {n: nome do ponto}, 'pos': {n: [(x, y)]}, 'starts': [(nome, x, y)] (início do jogador),
    'hero_scripts': [(script, herói)], 'map': caminho ou None}. root: .engb da arena ainda não gravado (edição)."""
    p = arena_map(proj, zone)
    if root is None:
        if not p:
            return {"slots": {}, "pos": {}, "starts": [], "hero_scripts": [], "map": None}
        mt = os.path.getmtime(p)
        c = _ARENA.get(p)
        if c and c[0] == mt:
            return c[1]
        root = proj.load(p)
    else:
        mt = None
        p = p or "(nova)"
    slots = {}
    for e in root.walk():
        if e.get("slot"):
            try:
                slots[int(e.get("slot"))] = e.get("name") or ""
            except ValueError:
                pass
    # posição: a entidade (definição) não tem pos; cada 'inst' dentro de 'entinst type=<nome>' tem
    slot_of = {e.get("name"): e.get("slot") for e in root.children if e.name == "entity" and e.get("name")
               and (e.get("classname") or "").lower() == "playerstartent"}
    pos, starts = {}, []
    for ei in root.children:
        if ei.name != "entinst" or ei.get("type") not in slot_of:
            continue
        for inst in ei.children:
            try:
                x, y = (float(t) for t in (inst.get("pos") or "").split()[:2])
            except ValueError:
                continue
            sl = slot_of[ei.get("type")]
            if sl and sl.lstrip("-").isdigit():
                pos.setdefault(int(sl), []).append((x, y))
            else:
                starts.append((ei.get("type"), x, y))
    scripts = sorted({v for e in root.walk() for k, v in e.attrs if k.lower().endswith("script") and "/" in v})
    hero = []
    for s in scripts:
        sp = os.path.join(proj.root, "scripts", *s.split("/")) + ".py"
        try:
            with open(sp, encoding="latin-1") as fh:
                t = fh.read()
        except OSError:
            continue
        for m in re.finditer(r"""hero\s*==\s*["']([^"']+)["']""", t):
            hero.append((s, m.group(1)))
    info = {"slots": slots, "pos": pos, "starts": starts, "hero_scripts": sorted(set(hero)), "map": p}
    if mt is not None:
        _ARENA[p] = (mt, info)
    return info


def slot_names_of(root: Node) -> dict:
    out = {}
    for e in root.children:
        if e.name == "entity" and (e.get("classname") or "").lower() == "playerstartent" and e.get("slot"):
            out[e.get("slot")] = e.get("name")
    return out


# ------------------------------------------------------------------ discos
_DISCS: dict = {}


def discs(proj, refresh: bool = False) -> list[dict]:
    """Discos de simulador nos mapas: [{map (rel), file, entity, course, idnum}]."""
    if not refresh and proj.root in _DISCS:
        return _DISCS[proj.root]
    out = []
    base = os.path.join(proj.root, "maps")
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if not f.lower().endswith(".engb"):
                continue
            p = os.path.join(dirpath, f)
            try:
                root = xmlb.load_file(p)
            except Exception:
                continue
            for e in root.children:
                if e.name == "entity":
                    m = DISC_RE.search(e.get("actscript") or "")
                    if m:
                        out.append({"map": os.path.relpath(p[:-5], base).replace("\\", "/"), "file": p,
                                    "entity": e.get("name"), "course": m.group(1), "idnum": e.get("idnum")})
    _DISCS[proj.root] = out
    return out


def disc_world_files(proj, map_rel: str) -> list[str]:
    folder = os.path.join(proj.root, "maps", *map_rel.split("/")[:-1])
    name = map_rel.split("/")[-1]
    return [p for e in SIM_EXTS if (p := _ci_file(folder, f"{name}.{e}"))]


# ------------------------------------------------------------------ conferência
def check(proj, root: Node, c: Node, pending: dict | None = None) -> tuple[list[str], list[str]]:
    """(erros, avisos) de uma missão. pending: {'arena': Node ARENA nova, 'roots': {zona: Node .engb editado}}."""
    pending = pending or {}
    if pending.get("arena") is not None and arena_of(root, c.get("arena") or "") is None:
        root = Node(root.name, list(root.attrs), list(root.children) + [pending["arena"]])
    E, W = [], []
    heroes, npcs = herostat(proj), npcstat(proj)
    name = c.get("name") or "?"
    hero = c.get("hero")
    if hero and hero.lower() not in heroes:
        W.append(f"herói '{hero}' não está no herostat do mod: a missão de herói não tem quem jogar (testar no jogo)")
    a = arena_of(root, c.get("arena") or "")
    slots = {}
    if a is None:
        E.append(f"arena '{c.get('arena')}' não existe (ARENA com esse title)")
    else:
        z = a.get("zone") or ""
        info = arena_info(proj, z, (pending.get("roots") or {}).get(z))
        slots = info["slots"]
        if not info["map"]:
            W.append(f"o mapa da arena (maps/{a.get('zone')}.engb) não está no mod: não dá para conferir os slots")
        others = sorted({h for _s, h in info["hero_scripts"] if not hero or h.lower() != hero.lower()})
        if others:
            W.append(f"a arena tem scripts feitos para {', '.join(others)} (if hero == ...): cenas especiais deles não "
                     "rodam com outro herói")
    boss = c.get("bossname")
    sps = spawners(c)
    chars = []
    used_slots: dict[int, int] = {}
    for s in sps:
        ch = s.get("character") or ""
        if ch.lower() not in npcs:
            E.append(f"SPAWNER slot {s.get('slot')}: '{ch}' não está no npcstat")
        chars.append(ch)
        try:
            sl = int(s.get("slot") or -1)
        except ValueError:
            sl = -1
        used_slots[sl] = used_slots.get(sl, 0) + 1
        if slots and sl not in slots:
            W.append(f"SPAWNER de {ch}: slot {s.get('slot')} não existe na arena")
    if boss:
        if boss.lower() not in npcs:
            E.append(f"chefe '{boss}' não está no npcstat")
        if not any((s.get("character") or "").lower() == boss.lower() and s.get("villain") == "true" for s in sps):
            W.append(f"nenhum SPAWNER do chefe {boss} com 'villain' marcado")
        if not any(k.name == "MUSTDIE" and (k.get("character") or "").lower() == boss.lower() for k in c.children):
            W.append(f"o chefe {boss} não está em MUSTDIE: a missão pode não terminar ao derrotá-lo")
    uniq = sorted({x.lower() for x in chars if x})
    if len(uniq) > MAX_CHRB:
        W.append(f"{len(uniq)} NPCs diferentes; o limite da lista de personagens é {MAX_CHRB}")
    for role, f in conversations_of(c):
        if not conv_path(proj, f):
            W.append(f"conversa {role} '{f}' não existe em conversations/")
    sf = soundfile(c)
    if sf:
        import zsnd
        if not zsnd.bank_path(proj.root, sf.lower() + "_v") and not zsnd.bank_path(proj.root, sf.lower() + "_m"):
            W.append(f"banco de som '{sf}' não está em sounds/ (falas e sons ficam mudos)")
    if not os.path.isfile(pkg_path(proj, name)):
        E.append(f"falta packages/generated/simulations/{name.lower()}.pkgb")
    if not os.path.isfile(chrb_path(proj, name)):
        W.append(f"falta maps/sim/simchars/{name.lower()}.chrb")
    if not any(d["course"].lower() == name.lower() for d in discs(proj)):
        W.append("nenhum disco nos mapas libera esta missão (veja a aba Disco)")
    return E, W


# ------------------------------------------------------------------ plano: missão editada -> arquivos
@dataclass
class Plan:
    name: str
    changes: dict = field(default_factory=dict)  # caminho -> Node
    copies: list = field(default_factory=list)   # (origem, destino) arquivos copiados como estão
    lines: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.errors and bool(self.changes or self.copies)

    def text(self) -> str:
        L = list(self.lines)
        if self.errors:
            L += ["", "NÃO DÁ PARA APLICAR:"] + [f"  ! {e}" for e in self.errors]
        if self.warnings:
            L += ["", "PONTOS DE ATENÇÃO:"] + [f"  * {w}" for w in self.warnings]
        return "\n".join(L)


def _npc_entries(proj, st: Node) -> list[Node]:
    """Entradas de pacote de um NPC (mesma regra do Trocar NPC do mapa)."""
    from spawner import core as sc
    src, _ = sc.npc_package(proj, st)
    out = []
    if src:
        try:
            out = [n.clone() for n in xmlb.load_file(src).children]
        except Exception:
            out = []
    for sk in {st.get("leaderskin"), st.get("mutantskin")} - {None, "", st.get("skin")}:
        out.append(Node("actorskin", [["filename", sk]]))
    if st.get("characteranims"):
        out.append(Node("actoranimdb", [["filename", st.get("characteranims")]]))
    if st.get("powerstyle"):
        out.append(Node("fightstyle", [["filename", "data/powerstyles/" + st.get("powerstyle")]]))
    if st.get("skin"):
        out.append(Node("model", [["filename", f"HUD/hud_head_{st.get('skin')}"]]))
    return out


def _sync_course_in(root: Node, new: Node, old_name: str, keep_title: bool):
    """Põe 'new' no lugar do COURSE old_name (ou no fim). keep_title: mantém o title que o arquivo já tinha."""
    cur = course(root, old_name)
    n = new.clone()
    if cur is not None:
        if keep_title and cur.get("title") is not None:
            n.set("title", cur.get("title"))
            sort_attrs(n)
        root.children[root.children.index(cur)] = n
    else:
        root.children.append(n)


def build_plan(proj, sim_root: Node, c: Node, original_name: str | None, new_files: dict | None = None,
               pending: dict | None = None) -> Plan:
    """c = COURSE editado. original_name = nome antes (None = missão nova). new_files: cópias de conversas.
    pending: {'arena': dict de arena.new_arena (arena nova), 'roots': {zona: {caminho: Node}} (pontos editados)}."""
    name = c.get("name")
    plan = Plan(name)
    L, W, E = plan.lines, plan.warnings, plan.errors
    is_new = original_name is None
    pending = pending or {}
    na = pending.get("arena")
    roots = pending.get("roots") or {}
    for k in c.walk():
        sort_attrs(k)
    first_roots = {z: next(iter(rs.values())) for z, rs in roots.items() if rs}
    E0, W0 = check(proj, sim_root, c, {"arena": na["arena"] if na else None, "roots": first_roots})
    arena_lines = []
    if na:
        arena_lines.extend(na["lines"])
        for p, r in na["changes"].items():
            if p not in roots.get(na["zone"], {}):
                plan.changes[p] = r
        plan.copies.extend(na["copies"])
        W0 = [w for w in W0 if "não está no mod: não dá para conferir" not in w]
    for z, rs in roots.items():
        for p, r in rs.items():
            plan.changes[p] = r
        if rs:
            n = len(slot_names_of(next(iter(rs.values()))))
            arena_lines.append(f"  mapa da arena maps/{z}: pontos (slots) editados, {n} no total")
    # na conferência o pacote/chrb de missão nova ainda não existe: o plano cria
    E += [e for e in E0 if not (is_new and "packages/generated/simulations" in e)]
    creating = set((new_files or {}).get("conv_map", {}).values())
    W += [w for w in W0 if not (is_new and ("simchars" in w or "nenhum disco" in w))
          and not any(f"'{x}'" in w for x in creating)]
    L.append(f"MISSÃO {name}" + ("  (NOVA)" if is_new else ""))
    L.append(f"  herói: {c.get('hero') or '(time do jogador: missão de vilão)'}   arena: {c.get('arena')}   chefe: "
             f"{c.get('bossname')}   tempo: {c.get('timelimit')} s")
    # data/simulator.engb/.xmlb/.itab
    for ext, p in sim_paths(proj).items():
        r = xmlb.load_file(p)
        if not is_new and course(r, original_name) is None:
            W.append(f"{os.path.basename(p)} não tem {original_name}: a missão é acrescentada nele")
        _sync_course_in(r, c, original_name or name, keep_title=(ext != "engb" and not is_new))
        if na and arena_of(r, na["arena"].get("title")) is None:
            r.children.insert(max([i for i, k in enumerate(r.children) if k.name == "ARENA"] or [-1]) + 1,
                              na["arena"].clone())
        plan.changes[p] = r
    L.append("  data/simulator: " + ", ".join(os.path.basename(p) for p in sim_paths(proj).values()))
    # pacote da missão
    npcs, heroes = npcstat(proj), herostat(proj)
    pp = pkg_path(proj, name)
    if os.path.isfile(pp):
        pkg = xmlb.load_file(pp)
    elif new_files and new_files.get("pkg_from") and os.path.isfile(new_files["pkg_from"]):
        pkg = xmlb.load_file(new_files["pkg_from"])
        for n in pkg.children:
            if n.name == "characters":
                n.set("filename", f"maps/sim/simchars/{name.lower()}")
    else:
        pkg = Node("packagedef")
    for old, new in (new_files or {}).get("conv_map", {}).items():
        for n in pkg.children:
            if n.name == "xml" and (n.get("filename") or "").lower() == ("conversations/" + old).lower():
                n.set("filename", "conversations/" + new)
    have = {(n.name, (n.get("filename") or "").lower()) for n in pkg.children}
    added = []

    def add(n: Node, who: str):
        key = (n.name, (n.get("filename") or "").lower())
        if key[1] and key not in have:
            have.add(key)
            pkg.children.append(n)
            added.append(f"{n.name} {n.get('filename')}  ({who})")

    hero = c.get("hero")
    if hero and hero.lower() in heroes and heroes[hero.lower()].get("skin"):
        add(Node("model", [["filename", f"HUD/hud_head_{heroes[hero.lower()].get('skin')}"]]), f"retrato de {hero}")
    for ch in sorted({(s.get("character") or "").lower() for s in spawners(c)} - {""}):
        st = npcs.get(ch)
        if st is not None:
            for n in _npc_entries(proj, st):
                add(n, st.get("name"))
    for _role, f in conversations_of(c):
        add(Node("xml", [["filename", "conversations/" + f]]), "conversa")
    add(Node("characters", [["filename", f"maps/sim/simchars/{name.lower()}"]]), "lista de personagens")
    if added or not os.path.isfile(pp) or (new_files or {}).get("conv_map"):
        plan.changes[pp] = pkg
    L.append(f"  pacote {os.path.relpath(pp, proj.root)}: {len(added)} entrada(s) nova(s)")
    L += ["    + " + a for a in added[:40]] + (["    ..."] if len(added) > 40 else [])
    # lista de personagens
    cp = chrb_path(proj, name)
    want = []
    for s in spawners(c):
        ch = s.get("character") or ""
        st = npcs.get(ch.lower())
        nm = st.get("name") if st is not None else ch
        if nm and nm.lower() not in {x.lower() for x in want}:
            want.append(nm)
    chrb = Node("characters", [], [Node("character", [["name", n]]) for n in want])
    old = xmlb.load_file(cp) if os.path.isfile(cp) else None
    if old is None or not old.same_as(chrb):
        plan.changes[cp] = chrb
        L.append(f"  lista de personagens {os.path.relpath(cp, proj.root)}: " + ", ".join(want))
    # conversas copiadas (missão nova)
    conv = (new_files or {}).get("conv_files", [])
    plan.copies.extend(conv)
    if conv:
        L.append(f"  {len(conv)} arquivo(s) de conversa copiados para a pasta nova (edite no Diálogos)")
    if arena_lines:
        L += [""] + arena_lines
    return plan


# ------------------------------------------------------------------ missão nova a partir de outra
def new_from(proj, sim_root: Node, src: Node, name: str, conv_folder: str) -> tuple[Node, dict]:
    """Copia a missão 'src' com outro nome. As conversas vão para conversations/sim/<conv_folder>/."""
    name = re.sub(r"[^A-Za-z0-9_]", "", name).upper()
    if not name:
        raise ValueError("nome vazio")
    if not name.startswith("CM"):
        name = "CM" + name
    if course(sim_root, name) is not None:
        raise FileExistsError(f"já existe a missão {name}")
    conv_folder = re.sub(r"[^A-Za-z0-9_]", "", conv_folder).lower() or name[2:].lower()
    c = src.clone()
    c.set("name", name)
    conv_map, conv_files = {}, []
    for k in c.children:
        is_conv = k.name == "CONVERSATION" and k.get("file")
        is_pre = k.name == "precache" and (k.get("type") or "").lower() == "conversation" and k.get("file")
        if not (is_conv or is_pre):
            continue
        f = k.get("file")
        rel = f[len("conversations/"):] if f.lower().startswith("conversations/") else f
        new_rel = f"sim/{conv_folder}/{rel.rsplit('/', 1)[-1]}"
        if conv_path(proj, new_rel):
            raise FileExistsError(f"conversations/{new_rel} já existe: escolha outra pasta de conversas")
        conv_map[rel] = new_rel
        k.set("file", ("conversations/" + new_rel) if is_pre else new_rel)
        for ext in SIM_EXTS:
            sp = conv_path(proj, rel, ext)
            if sp:
                conv_files.append((sp, os.path.join(proj.root, "conversations", *new_rel.split("/")) + "." + ext))
    return c, {"conv_map": conv_map, "conv_files": conv_files, "pkg_from": pkg_path(proj, src.get("name"))}


def set_boss(c: Node, new: str):
    """Troca o chefe: bossname, SPAWNER com villain e MUSTDIE."""
    old = (c.get("bossname") or "").lower()
    c.set("bossname", new)
    for k in c.children:
        if k.name == "SPAWNER" and k.get("villain") == "true" and (k.get("character") or "").lower() == old:
            k.set("character", new)
        if k.name == "MUSTDIE" and (k.get("character") or "").lower() == old:
            k.set("character", new)
    for k in c.walk():
        sort_attrs(k)


# ------------------------------------------------------------------ discos: trocar alvo / duplicar
def retarget_disc(proj, disc: dict, new_course: str) -> dict:
    """O disco passa a liberar outra missão. Devolve {caminho: Node}."""
    out = {}
    for p in disc_world_files(proj, disc["map"]):
        r = xmlb.load_file(p)
        e = next((x for x in r.children if x.name == "entity" and x.get("name") == disc["entity"]), None)
        if e is None:
            continue
        e.set("actscript", DISC_RE.sub(f"loadSimulatorComicMission('{new_course}')", e.get("actscript")))
        out[p] = r
    return out


def duplicate_disc(proj, disc: dict, new_course: str) -> tuple[str, dict]:
    """Disco novo ao lado de um que já existe (mesmo mapa = modelo e efeitos já carregados). EXPERIMENTAL."""
    new_name = f"comic_{new_course.lower()[2:] or new_course.lower()}"
    idn = max([int(d["idnum"]) for d in discs(proj) if (d["idnum"] or "").isdigit()] or [0]) + 1
    out = {}
    for p in disc_world_files(proj, disc["map"]):
        r = xmlb.load_file(p)
        if any(x.name == "entity" and x.get("name") == new_name for x in r.children):
            raise FileExistsError(f"{os.path.basename(p)} já tem {new_name}")
        e = next((x for x in r.children if x.name == "entity" and x.get("name") == disc["entity"]), None)
        ei = next((x for x in r.children if x.name == "entinst" and x.get("type") == disc["entity"]), None)
        if e is None or ei is None:
            continue
        ne = e.clone()
        ne.set("name", new_name)
        ne.set("idnum", str(idn))
        ne.set("actscript", DISC_RE.sub(f"loadSimulatorComicMission('{new_course}')", e.get("actscript")))
        sort_attrs(ne)
        nei = ei.clone()
        nei.set("type", new_name)
        for inst in nei.children:
            inst.set("name", new_name)
            pos = (inst.get("pos") or "0 0 0").split()
            try:
                pos[0] = f"{float(pos[0]) + 80:g}"
                inst.set("pos", " ".join(pos))
            except (ValueError, IndexError):
                pass
            sort_attrs(inst)
        r.children.insert(r.children.index(e) + 1, ne)
        r.children.insert(r.children.index(ei) + 1, nei)
        out[p] = r
    return new_name, out


# ------------------------------------------------------------------ gravar / desfazer
def apply(proj, changes: dict, copies: list, label: str) -> dict:
    """Grava com backup (pasta de backups do MUA Studio + histórico do módulo). Devolve o registro."""
    blobs = {p: (bytes(r) if isinstance(r, (bytes, bytearray)) else checked_bytes(r)) for p, r in changes.items()}
    rid = time.strftime("%Y-%m-%d_%H%M%S") + "_" + re.sub(r"[^A-Za-z0-9_]+", "_", label)[:40]
    rdir = os.path.join(HISTORY_DIR, rid)
    rec = {"id": rid, "date": time.strftime("%Y-%m-%d %H:%M"), "label": label, "root": proj.root,
           "files": [], "created": [], "undone": False}
    targets = list(blobs) + [d for _s, d in copies]
    for p in targets:
        if os.path.isfile(p):
            dst = os.path.join(rdir, "files", proj.rel(p).replace("/", os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(p, dst)
            rec["files"].append(proj.rel(p))
            proj.backup(p)
        else:
            rec["created"].append(proj.rel(p))
    os.makedirs(rdir, exist_ok=True)
    with open(os.path.join(rdir, "info.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, ensure_ascii=False)
    for p, data in blobs.items():
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp~"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, p)
        proj._cache.pop(p, None)
    for s, d in copies:
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copy2(s, d)
    _DISCS.pop(proj.root, None)
    return rec


def history(root: str) -> list[dict]:
    out = []
    if os.path.isdir(HISTORY_DIR):
        for d in sorted(os.listdir(HISTORY_DIR), reverse=True):
            try:
                with open(os.path.join(HISTORY_DIR, d, "info.json"), encoding="utf-8") as f:
                    r = json.load(f)
            except Exception:
                continue
            if os.path.normcase(r.get("root", "")) == os.path.normcase(root):
                out.append(r)
    return out


def undo(proj, rec: dict) -> list[str]:
    """Volta os arquivos e apaga os que a operação criou (vão antes para a pasta de backups)."""
    done = []
    for rel in rec.get("files", []):
        src = os.path.join(HISTORY_DIR, rec["id"], "files", rel.replace("/", os.sep))
        dst = os.path.join(proj.root, rel.replace("/", os.sep))
        if os.path.isfile(src):
            proj.backup(dst)
            shutil.copy2(src, dst)
            proj._cache.pop(dst, None)
            done.append(rel)
    for rel in rec.get("created", []):
        p = os.path.join(proj.root, rel.replace("/", os.sep))
        if os.path.isfile(p):
            proj.backup(p)
            os.remove(p)
            done.append("- " + rel)
    rec["undone"] = True
    with open(os.path.join(HISTORY_DIR, rec["id"], "info.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, ensure_ascii=False)
    _DISCS.pop(proj.root, None)
    _ARENA.clear()
    return done
