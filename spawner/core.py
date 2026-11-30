"""Lógica do Trocador de NPCs: lê os spawners de um mapa, monta o plano de troca e grava.

Guia técnico: tools/functions/trocar_npc_spawner.md. Resumo:
  - o NPC de uma luta é o atributo 'character' de uma entidade monsterspawnerent no mapa (.engb/.xmlb/.itab);
  - os scripts só ativam o spawner pelo nome, então nenhum script muda;
  - a lista de personagens do mapa (.chrb) e o pacote do mapa (.pkgb) precisam conhecer o NPC novo.

Não depende de tkinter: dá para usar em testes e em linha de comando.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import time
from dataclasses import dataclass, field

import xmlb
from xmlb import Node

HERE = os.path.dirname(os.path.abspath(__file__))
HISTORY_DIR = os.path.join(HERE, "historico")
SCENARIO_DIR = os.path.join(HERE, "cenarios")

WORLD_EXTS = ("engb", "xmlb", "itab")  # os três têm o mesmo mundo; o jogo usa o .engb
SPAWNER, TREASURE = "monsterspawnerent", "treasureent"
MAX_CHRB = 13  # máximo de NPCs na lista de personagens de um mapa (.chrb)
SCRIPT_KEYS = ("firstspawnscript", "monster_spawnscript", "monster_actscript", "monster_painscript", "monster_deathscript")
KEEP_KEYS = ("monster_name", "monster_team", "monster_deathspawn", "monster_deathtargets", "monster_leader")
# nomes de som comuns de NPC (char/<sounddir>/<nome>), usados só para descobrir em que banco o som está
SOUND_NAMES = ("pain", "death", "attack", "grunt", "jump", "land", "taunt", "lift", "throw", "alert", "block",
               "p1_power", "p1_impact", "p2_power", "p2_impact", "p3_power", "p3_impact", "p4_power", "p4_impact",
               "p5_power", "p5_impact")
# gritos de combate (banco de voz do mapa, char/<base>_v/<nome>)
VOICE_NAMES = ("iseeyou", "taunt", "tauntkd", "laugh_long", "laugh_med", "laugh_short", "victory", "epitaph", "struggle")


# ------------------------------------------------------------------ utilidades
def _ci_file(folder: str, name: str) -> str | None:
    """Arquivo dentro da pasta com o nome dado, sem diferenciar maiúsculas."""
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


def _atomic_write(path: str, data: bytes):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp~"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def checked_bytes(root: Node) -> bytes:
    """Binário XMLB conferido: reler e regravar tem que dar exatamente o mesmo arquivo."""
    data = xmlb.write_binary(root)
    if xmlb.write_binary(xmlb.read_binary(data)) != data:
        raise ValueError("o XMLB gerado não faz o caminho de volta igual (nada foi gravado)")
    return data


def _num(v) -> float | None:
    try:
        return float(str(v).strip())
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ mapas
@dataclass
class MapRef:
    rel: str            # act1/mandarin/mandarin1
    world: dict         # ext -> caminho (.engb/.xmlb/.itab que existirem)
    chrb: str | None
    pkg: str | None
    scripts: str        # pasta scripts/<rel>
    spawners: int = 0
    characters: tuple = ()

    @property
    def name(self) -> str:
        return self.rel.rsplit("/", 1)[-1]

    @property
    def act(self) -> str:
        return self.rel.split("/", 1)[0]

    @property
    def zone(self) -> str:
        parts = self.rel.split("/")
        return parts[1] if len(parts) > 2 else ""

    @property
    def main(self) -> str:
        return self.world.get("engb") or self.world.get("xmlb") or next(iter(self.world.values()))

    def files(self) -> list[str]:
        out = list(self.world.values())
        if self.chrb:
            out.append(self.chrb)
        if self.pkg:
            out.append(self.pkg)
        return out


_INDEX: dict = {}


def map_ref(proj, rel: str) -> MapRef | None:
    rel = rel.replace("\\", "/").strip("/")
    if rel.lower().startswith("maps/"):
        rel = rel[5:]
    rel = re.sub(r"\.(engb|xmlb|itab|chrb)$", "", rel, flags=re.I)
    folder = os.path.join(proj.root, "maps", *rel.split("/")[:-1])
    name = rel.split("/")[-1]
    world = {}
    for ext in WORLD_EXTS:
        p = _ci_file(folder, f"{name}.{ext}")
        if p:
            world[ext] = p
    if not world:
        return None
    pkg_folder = os.path.join(proj.root, "packages", "generated", "maps", *rel.split("/")[:-1])
    return MapRef(rel, world, _ci_file(folder, f"{name}.chrb"), _ci_file(pkg_folder, f"{name}.pkgb"),
                  os.path.join(proj.root, "scripts", *rel.split("/")))


def list_maps(proj, only_with_spawners: bool = True) -> list[MapRef]:
    """Todos os mapas de maps/ (com quantos spawners e quais NPCs). Fica em cache pela data dos arquivos."""
    base = os.path.join(proj.root, "maps")
    out = []
    for dirpath, _dirs, files in os.walk(base):
        for f in files:
            if not f.lower().endswith(".engb"):
                continue
            rel = os.path.relpath(os.path.join(dirpath, f[:-5]), base).replace("\\", "/")
            ref = map_ref(proj, rel)
            if not ref:
                continue
            key = (proj.root, ref.main)
            mt = os.path.getmtime(ref.main)
            c = _INDEX.get(key)
            if not c or c[0] != mt:
                try:
                    root = proj.load(ref.main)
                    sp = [e for e in root.walk() if e.name == "entity" and e.get("classname") == SPAWNER]
                    chars = tuple(sorted({e.get("character") or "" for e in sp} - {""}, key=str.lower))
                    c = _INDEX[key] = (mt, len(sp), chars)
                except Exception:
                    c = _INDEX[key] = (mt, 0, ())
            ref.spawners, ref.characters = c[1], c[2]
            if ref.spawners or not only_with_spawners:
                out.append(ref)
    out.sort(key=lambda r: r.rel.lower())
    return out


def where_used(proj, npc: str) -> list[tuple[MapRef, list[str]]]:
    """Mapas (e spawners) em que um NPC aparece."""
    low = npc.lower()
    out = []
    for ref in list_maps(proj):
        if any(c.lower() == low for c in ref.characters):
            root = proj.load(ref.main)
            names = [e.get("name") for e in root.walk()
                     if e.name == "entity" and e.get("classname") == SPAWNER and (e.get("character") or "").lower() == low]
            out.append((ref, names))
    return out


# ------------------------------------------------------------------ spawners de um mapa
@dataclass
class Spawner:
    name: str
    character: str
    node: Node
    insts: int = 0
    refs: list = field(default_factory=list)  # scripts da pasta do mapa que citam o nome

    def get(self, k, d=""):
        return self.node.get(k, d)

    @property
    def scripts(self) -> list[tuple[str, str]]:
        return [(k, self.node.get(k)) for k in SCRIPT_KEYS if self.node.get(k)]


@dataclass
class MapData:
    ref: MapRef
    root: Node
    spawners: list
    soundfile: str
    chrb_names: list
    pkg_keys: set

    def spawner(self, name: str) -> Spawner | None:
        return next((s for s in self.spawners if s.name == name), None)

    def groups(self) -> dict[str, list[Spawner]]:
        g: dict[str, list] = {}
        for s in self.spawners:
            g.setdefault(s.character, []).append(s)
        return g


def _script_texts(folder: str) -> dict[str, str]:
    out = {}
    if os.path.isdir(folder):
        for f in sorted(os.listdir(folder)):
            if f.lower().endswith(".py"):
                try:
                    with open(os.path.join(folder, f), encoding="latin-1") as fh:
                        out[f] = fh.read()
                except OSError:
                    pass
    return out


def read_map(proj, ref: MapRef) -> MapData:
    root = proj.load(ref.main)
    insts: dict[str, int] = {}
    for e in root.children:
        if e.name == "entinst" and e.get("type"):
            insts[e.get("type")] = insts.get(e.get("type"), 0) + sum(1 for c in e.children if c.name == "inst")
    texts = _script_texts(ref.scripts)
    sp = []
    for e in root.walk():
        if e.name == "entity" and e.get("classname") == SPAWNER and e.get("name"):
            n = e.get("name")
            pat = re.compile(r"""["']%s["']""" % re.escape(n), re.I)
            mn = e.get("monster_name")
            pat2 = re.compile(r"""["']%s["']""" % re.escape(mn), re.I) if mn else None
            refs = [f for f, t in texts.items() if pat.search(t) or (pat2 and pat2.search(t))]
            sp.append(Spawner(n, e.get("character") or "", e, insts.get(n, 0), refs))
    sp.sort(key=lambda s: (s.character.lower(), s.name.lower()))
    soundfile = next((e.get("soundfile") for e in root.walk() if e.get("soundfile")), "")
    chrb = []
    if ref.chrb:
        try:
            chrb = [c.get("name") for c in xmlb.load_file(ref.chrb).children if c.get("name")]
        except Exception:
            pass
    keys = set()
    if ref.pkg:
        try:
            keys = {(c.name, (c.get("filename") or "").lower()) for c in xmlb.load_file(ref.pkg).children}
        except Exception:
            pass
    return MapData(ref, root, sp, soundfile, chrb, keys)


# ------------------------------------------------------------------ NPCs
def npc_nodes(proj) -> dict[str, Node]:
    """Todas as entradas do data/npcstat (nome em minúsculas -> stats)."""
    p = proj.resolve("data/npcstat")
    if not p:
        return {}
    return {s.get("name").lower(): s for s in proj.load(p).children if s.name == "stats" and s.get("name")}


def npc_package(proj, npc: Node) -> tuple[str | None, list[str]]:
    """Pacote do personagem (packages/generated/characters/<nome>_<skin>.pkgb) e as alternativas com a mesma skin."""
    folder = os.path.join(proj.root, "packages", "generated", "characters")
    skin = (npc.get("skin") or "").strip()
    if not skin or not os.path.isdir(folder):
        return None, []
    exact = _ci_file(folder, f"{npc.get('name')}_{skin}.pkgb")
    rx = re.compile(r"_%s\.pkgb$" % re.escape(skin), re.I)
    cands = sorted(os.path.join(folder, f) for f in os.listdir(folder) if rx.search(f))
    if exact:
        return exact, cands
    pref = (npc.get("name") or "").lower().split("_")[0]
    cands.sort(key=lambda p: (not os.path.basename(p).lower().startswith(pref), p.lower()))
    return (cands[0] if cands else None), cands


def asset_path(proj, tag: str, filename: str) -> str | None:
    """Arquivo no disco que uma entrada de pacote carrega (None = tipo que não sabemos conferir)."""
    f = filename.replace("\\", "/").strip("/")
    rel = {"actorskin": f"actors/{f}.igb", "actoranimdb": f"actors/{f}.igb", "model": f"{f}.igb",
           "texture": f"{f}.igb", "effect": f"effects/{f}.xmlb", "fightstyle": f"{f}.xmlb", "script": f"scripts/{f}.py",
           "xml": f"{f}.xmlb"}.get(tag)
    return os.path.join(proj.root, *rel.split("/")) if rel else None


def asset_exists(proj, tag: str, filename: str) -> bool | None:
    p = asset_path(proj, tag, filename)
    if p is None:
        return None
    if os.path.isfile(p):
        return True
    if tag in ("effect", "fightstyle", "xml"):  # às vezes só existe o .engb
        return os.path.isfile(p[:-5] + ".engb")
    return False


def npc_summary(n: Node | None) -> str:
    if n is None:
        return "?"
    vida = n.get("specific_health") or "-"
    return (f"nível {n.get('level', '?')}  vida {vida}  vida x{n.get('npchealthscale', '1')}  "
            f"dano x{n.get('npcdamagescale', '1')}  combo {n.get('combolevel', '-')}")


def flies(n: Node | None) -> bool:
    if n is None:
        return False
    return (n.get("moveset1") or "").lower() == "moveset_flying" or (n.get("alwaysflying") or "").lower() == "true"


# ------------------------------------------------------------------ som
_BANKS: dict = {}


def _bank(path: str):
    import zsnd
    mt = os.path.getmtime(path)
    c = _BANKS.get(path)
    if not c or c[0] != mt:
        c = _BANKS[path] = (mt, zsnd.Bank(path))
    return c[1]


def sound_hits(path: str, sounddir: str) -> int:
    try:
        b = _bank(path)
    except Exception:
        return 0
    return sum(1 for n in SOUND_NAMES if b.find(f"char/{sounddir}/{n}"))


def map_bank(proj, soundfile: str) -> str | None:
    if not soundfile:
        return None
    import zsnd
    p = zsnd.bank_path(proj.root, soundfile + "_m")
    return p if p and p.lower().endswith(".zsm") else None


def voice_bank(proj, soundfile: str) -> str | None:
    """Banco de vozes do mapa (<soundfile>_v.zss): falas dos diálogos e gritos de combate dos vilões."""
    if not soundfile:
        return None
    import zsnd
    p = zsnd.bank_path(proj.root, soundfile + "_v")
    return p if p and p.lower().endswith(".zss") else None


def voice_base(sounddir: str) -> str:
    """greyg_m -> greyg (os gritos ficam em char/greyg_v/...)."""
    return re.sub(r"_m$", "", (sounddir or "").lower())


def voice_names(sounddir: str) -> list[str]:
    b = voice_base(sounddir)
    return [f"char/{b}_v/{n}" for n in VOICE_NAMES] if b else []


def has_sound(path: str | None, name: str) -> bool:
    if not path:
        return False
    try:
        return bool(_bank(path).find(name))
    except Exception:
        return False


def npc_sound_refs(proj, st: Node) -> list[str]:
    """Sons citados pelo powerstyle e pelas entidades do NPC (inclui os de poderes copiados de outro personagem)."""
    import project as pj
    try:
        c = pj.Character(proj, st)
        return [v for v in c.referenced(pj.SOUND_KEYS) if "/" in v]
    except Exception:
        return []


def script_sounds(proj, script: str) -> list[str]:
    """Sons tocados por um script de fase: sound("PLAY_SOUND", "<nome>", ...) e playBossSound("<nome>", ...)."""
    p = os.path.join(proj.root, "scripts", *script.replace("\\", "/").split("/")) + ".py"
    try:
        with open(p, encoding="latin-1") as fh:
            t = fh.read()
    except OSError:
        return []
    out = re.findall(r"""\bsound\s*\(\s*["']PLAY_SOUND["']\s*,\s*["']([^"']+)["']""", t, re.I)
    out += re.findall(r"""\bplayBossSound\s*\(\s*["']([^"']+)["']""", t, re.I)
    return list(dict.fromkeys(out))


def find_sound_banks(proj, sounddir: str, names=(), limit: int = 8) -> list[tuple[str, int]]:
    """Bancos (.zsm e .zss) com sons do NPC: char/<sounddir>/<comuns>, gritos char/<base>_v/... e os nomes dados
    (sons do powerstyle). Devolve [(banco, quantos achou)]. Demora alguns segundos: lê todos os bancos."""
    want = [f"char/{sounddir}/{n}" for n in SOUND_NAMES] + voice_names(sounddir) + list(names)
    want = list(dict.fromkeys(w for w in want if w))
    base = os.path.join(proj.root, "sounds")
    found = []
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if f.lower().endswith((".zsm", ".zss")):
                p = os.path.join(dirpath, f)
                try:
                    b = _bank(p)
                except Exception:
                    continue
                n = sum(1 for w in want if b.find(w))
                if n:
                    found.append((p, n))
    found.sort(key=lambda x: -x[1])
    return found[:limit]


# ------------------------------------------------------------------ plano
@dataclass
class Plan:
    md: MapData
    assign: dict          # spawner -> NPC novo
    counts: dict          # spawner -> quantos pontos (inst) deve ter
    changes: dict = field(default_factory=dict)   # caminho -> Node novo
    lines: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    added: list = field(default_factory=list)     # (tag, filename, existe?)

    @property
    def ok(self) -> bool:
        return not self.errors and bool(self.changes)

    def text(self) -> str:
        L = list(self.lines)
        if self.errors:
            L += ["", "NÃO DÁ PARA APLICAR:"] + [f"  ! {e}" for e in self.errors]
        if self.warnings:
            L += ["", "PONTOS DE ATENÇÃO:"] + [f"  * {w}" for w in self.warnings]
        return "\n".join(L)


def _merge_pkg(proj, plan: "Plan", pkg_path: str, stats: list):
    """Acrescenta ao pacote do mapa o que falta dos NPCs (pacote do personagem + skins extras, animações, powerstyle).
    O pacote do personagem já inclui o que 'Converter/Copiar poder' acrescentou nele (efeitos, models, entidades)."""
    L, W, E = plan.lines, plan.warnings, plan.errors
    pkg = xmlb.load_file(pkg_path)
    have = {(c.name, (c.get("filename") or "").lower()) for c in pkg.children}
    added0 = len(plan.added)
    for st in stats:
        n = st.get("name")
        src, _cands = npc_package(proj, st)
        if not src:
            E.append(f"{n}: não achei o pacote do personagem (packages/generated/characters/*_{st.get('skin')}.pkgb).")
            continue
        if not os.path.basename(src).lower().startswith(n.lower() + "_"):
            W.append(f"{n}: não existe {n.lower()}_{st.get('skin')}.pkgb; usei {os.path.basename(src)} (mesma skin).")
        try:
            entries = [c.clone() for c in xmlb.load_file(src).children]
        except Exception as ex:
            E.append(f"{n}: pacote {os.path.basename(src)} ilegível ({ex}).")
            continue
        extra = []
        for sk in {st.get("leaderskin"), st.get("mutantskin")} - {None, "", st.get("skin")}:
            extra.append(Node("actorskin", [["filename", sk]]))
        if st.get("characteranims"):
            extra.append(Node("actoranimdb", [["filename", st.get("characteranims")]]))
        if st.get("powerstyle"):
            extra.append(Node("fightstyle", [["filename", "data/powerstyles/" + st.get("powerstyle")]]))
        for c in entries + extra:
            key = (c.name, (c.get("filename") or "").lower())
            if key in have or not key[1]:
                continue
            have.add(key)
            pkg.children.append(c)
            plan.added.append((c.name, c.get("filename"), asset_exists(proj, c.name, c.get("filename")), n))
    new = plan.added[added0:]
    if new:
        plan.changes[pkg_path] = pkg
    L.append("")
    L.append(f"PACOTE DO MAPA ({os.path.basename(pkg_path)}): {len(new)} entrada(s) nova(s)")
    for tag, fn, ex, n in new:
        mark = "" if ex in (True, None) else "   * não está no mod (pode estar no jogo base)"
        L.append(f"  + {tag:<12} {fn}{mark}")
    miss = [a for a in new if a[2] is False]
    if miss:
        W.append(f"{len(miss)} arquivo(s) do pacote não estão no mod. Se também não estiverem no jogo base, "
                 "o NPC pode aparecer invisível ou o jogo pode travar ao carregar o mapa.")


def _sound_warnings(proj, md: "MapData", st: Node, W: list, old: Node | None = None):
    """Som do NPC no mapa: sons comuns, sons do powerstyle (inclusive de poderes copiados) e gritos de combate."""
    n, sd = st.get("name"), (st.get("sounddir") or "")
    bm, bv = map_bank(proj, md.soundfile), voice_bank(proj, md.soundfile)
    if not bm:
        W.append(f"Som: não achei o banco do mapa (soundfile = {md.soundfile or '?'}).")
        return
    refs = npc_sound_refs(proj, st)
    miss = [r for r in refs if not has_sound(bm, r) and not has_sound(bv, r)]
    own = [r for r in miss if sd and r.lower().startswith(f"char/{sd.lower()}/")]
    foreign = [r for r in miss if r not in own]
    if sd and not sound_hits(bm, sd) and (not refs or own):
        W.append(f"Som: o banco do mapa ({os.path.basename(bm)}) não tem os sons de {sd}; {n} vai lutar sem som "
                 f"(faltam {len(own)} de {len(refs)} sons dos poderes). Use 'Onde está o som' e copie no Editor de áudio.")
    elif own:
        W.append(f"Som: faltam {len(own)} som(ns) dos poderes de {n} no banco do mapa: " + ", ".join(own[:6]) +
                 (" ..." if len(own) > 6 else ""))
    if foreign:
        banks = sorted({r.split("/")[1] for r in foreign if r.count("/") >= 2})
        W.append(f"Som de poder copiado: {n} usa {len(foreign)} som(ns) de outro banco ({', '.join(banks)}) que não estão "
                 "no banco do mapa: " + ", ".join(foreign[:5]) + (" ..." if len(foreign) > 5 else "") +
                 ". Esses golpes ficam mudos aqui; copie os sons para o banco do mapa no Editor de áudio.")
    if bv and sd:
        mine = sum(1 for v in voice_names(sd) if has_sound(bv, v))
        theirs = sum(1 for v in voice_names(old.get("sounddir") or "") if has_sound(bv, v)) if old is not None else 0
        if not mine and theirs:
            W.append(f"Gritos de combate: o banco de voz do mapa ({os.path.basename(bv)}) tem {theirs} grito(s) de "
                     f"{old.get('name')} (char/{voice_base(old.get('sounddir'))}_v/...) e nenhum de {n}: ele luta calado "
                     "(sem 'I see you', provocações, vitória).")


def _set_inst_count(world: Node, name: str, n: int) -> int:
    """Duplica (deslocando 64 unidades) ou remove pontos 'inst' do spawner. Devolve quantos ficaram."""
    ei = [e for e in world.children if e.name == "entinst" and e.get("type") == name]
    insts = [(e, c) for e in ei for c in e.children if c.name == "inst"]
    if not insts:
        return 0
    n = max(1, n)
    while len(insts) > n:
        e, c = insts.pop()
        e.children.remove(c)
    originals = list(insts)
    k = 0
    while len(insts) < n:
        k += 1
        e, src = originals[(k - 1) % len(originals)]
        c = src.clone()
        pos = (c.get("pos") or "0 0 0").split()
        try:
            ang = k * 2.39996  # ângulo áureo: espalha as cópias em volta do ponto original
            pos[0] = f"{float(pos[0]) + 64 * math.cos(ang) * (1 + k // 6):g}"
            pos[1] = f"{float(pos[1]) + 64 * math.sin(ang) * (1 + k // 6):g}"
            c.set("pos", " ".join(pos))
        except (ValueError, IndexError):
            pass
        e.children.insert(e.children.index(src) + 1, c)
        insts.append((e, c))
    return len(insts)


def build_plan(proj, md: MapData, assign: dict, counts: dict | None = None, check_sound: bool = True) -> Plan:
    """assign: {nome do spawner: NPC novo}; counts: {nome do spawner: quantidade de pontos} (experimental)."""
    counts = {k: v for k, v in (counts or {}).items() if md.spawner(k) and v != md.spawner(k).insts}
    assign = {k: v for k, v in assign.items() if v and md.spawner(k) and md.spawner(k).character != v}
    plan = Plan(md, assign, counts)
    L, W, E = plan.lines, plan.warnings, plan.errors
    ref = md.ref
    npcs = npc_nodes(proj)
    if not assign and not counts:
        L.append("Nada para mudar: escolha um NPC novo para algum spawner.")
        return plan
    news = sorted(set(assign.values()), key=str.lower)
    for n in news:
        if n.lower() not in npcs:
            E.append(f"{n} não existe no data/npcstat.")
    if E:
        return plan
    news = [npcs[n.lower()].get("name") for n in news]  # grafia do npcstat
    assign = plan.assign = {k: npcs[v.lower()].get("name") for k, v in assign.items()}

    L.append(f"MAPA maps/{ref.rel}")
    L.append("")
    if assign:
        L.append("SPAWNERS TROCADOS:")
        for k, v in sorted(assign.items(), key=lambda kv: kv[0].lower()):
            s = md.spawner(k)
            L.append(f"  {k}:  {s.character} -> {v}" + (f"   ({s.insts} ponto(s))" if s.insts else "   (sem ponto no mapa: modelo)"))
    if counts:
        L.append("")
        L.append("QUANTIDADE DE PONTOS (EXPERIMENTAL):")
        for k, v in counts.items():
            L.append(f"  {k}: {md.spawner(k).insts} -> {v}")
        W.append("Mudar a quantidade de pontos ainda não foi testado no jogo. Cada ponto 'inst' com o mesmo nome deve "
                 "nascer quando o script ativa o spawner; scripts que contam mortes podem esperar o número antigo.")

    # ---- mundo (.engb/.xmlb/.itab)
    after_chars: list[str] = []
    for ext, path in ref.world.items():
        root = xmlb.load_file(path)
        ents = {e.get("name"): e for e in root.walk() if e.name == "entity" and e.get("name")}
        changed = False
        for k, v in assign.items():
            e = ents.get(k)
            if e is None or e.get("classname") != SPAWNER:
                W.append(f"{os.path.basename(path)}: não tem o spawner {k} (o arquivo difere do .engb) - pulado nele.")
                continue
            old = e.get("character")
            e.set("character", v)
            changed = True
            t = ents.get(e.get("monster_deathspawn") or "")
            if t is not None and t.get("classname") == TREASURE and t.get("from_enemy") == old:
                t.set("from_enemy", v)
        # tesouros soltos do NPC antigo: só se TODOS os spawners dele foram para o mesmo NPC novo
        for old in {md.spawner(k).character for k in assign}:
            ours = [s.name for s in md.spawners if s.character == old]
            targets = {assign.get(n) for n in ours}
            if len(targets) == 1 and None not in targets:
                for e in ents.values():
                    if e.get("classname") == TREASURE and e.get("from_enemy") == old:
                        e.set("from_enemy", assign[ours[0]])
                        changed = True
        for k, n in counts.items():
            got = _set_inst_count(root, k, n)
            if got:
                changed = True
            elif ext == "engb":
                W.append(f"{k} não tem nenhum ponto no mapa; não dá para duplicar.")
        if changed:
            plan.changes[path] = root
        if path == ref.main:
            after_chars = [e.get("character") for e in root.walk()
                           if e.name == "entity" and e.get("classname") == SPAWNER and e.get("character")]
    used_after = {c.lower() for c in after_chars}
    olds = sorted({md.spawner(k).character for k in assign}, key=str.lower)
    L.append("")
    L.append("ARQUIVOS DO MUNDO: " + ", ".join(os.path.basename(p) for p in ref.world.values()))

    # ---- lista de personagens (.chrb)
    if assign:
        if not ref.chrb:
            W.append(f"maps/{ref.rel}.chrb não existe: a lista de personagens do mapa não foi atualizada.")
        else:
            chrb = xmlb.load_file(ref.chrb)
            have = {c.get("name", "").lower(): c for c in chrb.children}
            msgs = []
            for old in olds:
                if old.lower() not in used_after and old.lower() in have:
                    tgt = {assign[s.name] for s in md.spawners if s.character == old and s.name in assign}
                    if len(tgt) == 1 and next(iter(tgt)).lower() not in have:
                        nw = next(iter(tgt))
                        have[old.lower()].set("name", nw)
                        have[nw.lower()] = have.pop(old.lower())
                        msgs.append(f"{old} -> {nw}")
            for n in news:
                if n.lower() not in have:
                    node = Node("character", [["name", n]])
                    chrb.children.append(node)
                    have[n.lower()] = node
                    msgs.append(f"+ {n}")
            if msgs:
                plan.changes[ref.chrb] = chrb
                L.append(f"LISTA DE PERSONAGENS ({os.path.basename(ref.chrb)}): " + ", ".join(msgs))
            n_chars = len([c for c in chrb.children if c.get("name")])
            if n_chars > MAX_CHRB:
                W.append(f"A lista de personagens do mapa fica com {n_chars} NPCs; o limite do jogo é {MAX_CHRB} "
                         "(tutorial de NPC do MarvelMods). Troque um NPC por outro que já está no mapa em vez de somar um novo.")

    # ---- pacote do mapa (.pkgb)
    if assign:
        if not ref.pkg:
            E.append(f"packages/generated/maps/{ref.rel}.pkgb não existe: sem ele o NPC novo não carrega.")
        else:
            _merge_pkg(proj, plan, ref.pkg, [npcs[n.lower()] for n in news])
            L.append("  (as entradas do NPC antigo ficam: não atrapalham e protegem quem ainda usa ele)")

    # ---- avisos (seção 6 do guia)
    for n in news:
        st = npcs[n.lower()]
        olds_n = sorted({md.spawner(k).character for k, v in assign.items() if v == n}, key=str.lower)
        for old in olds_n:
            o = npcs.get(old.lower())
            L.append("")
            L.append(f"{old} -> {n}:")
            L.append(f"  antes:  {npc_summary(o)}")
            L.append(f"  depois: {npc_summary(st)}")
            ho, hn = _num(o.get("specific_health")) if o is not None else None, _num(st.get("specific_health"))
            lo, ln = _num(o.get("level")) if o is not None else None, _num(st.get("level"))
            if (ho and hn and (hn > ho * 2 or hn < ho / 2)) or (lo and ln and abs(ln - lo) >= 8):
                W.append(f"Balanceamento: {n} é bem {'mais forte' if (hn or 0) > (ho or 0) or (ln or 0) > (lo or 0) else 'mais fraco'} "
                         f"que {old} (vida/nível). Ajuste no NPCStat (Vida x / Dano x) se precisar.")
            if flies(o) and not flies(st):
                W.append(f"{old} voa e {n} não: em arenas com voo ou caminhos aéreos (setWaypointPath) ele pode ficar preso.")
        if not st.get("powerstyle"):
            W.append(f"{n} não tem powerstyle no npcstat: ele não luta.")
        if (st.get("team") or "enemy").lower() != "enemy":
            W.append(f"{n} é do time '{st.get('team')}' no npcstat (o spawner pode forçar com monster_team).")
        if check_sound:
            old1 = npcs.get(olds_n[0].lower()) if olds_n else None
            _sound_warnings(proj, md, st, W, old1)
    anims = set()
    mech = []
    snd: dict[str, list[str]] = {}
    for k in assign:
        s = md.spawner(k)
        for key, val in s.scripts:
            p = os.path.join(proj.root, "scripts", *val.replace("\\", "/").split("/")) + ".py"
            try:
                with open(p, encoding="latin-1") as fh:
                    anims |= set(re.findall(r"""playanim\s*\(\s*["'](EA_\w+)""", fh.read(), re.I))
            except OSError:
                pass
            for x in script_sounds(proj, val):
                lst = snd.setdefault(x, [])
                if os.path.basename(val) not in lst:
                    lst.append(os.path.basename(val))
            if key in ("monster_painscript", "monster_actscript"):
                mech.append(f"{k}.{key} = {val}")
    if snd:
        W.append("Sons feitos para o NPC antigo nos scripts destes spawners (continuam tocando com o novo): " +
                 "; ".join(f"{x} ({', '.join(f)}.py)" for x, f in snd.items()) +
                 ". Para mudar, troque o nome no script ou o áudio no banco do mapa.")
    if anims:
        W.append("Os scripts destes spawners tocam " + ", ".join(sorted(anims)) +
                 ". Se o set de animações do NPC novo não tiver, a animação só não toca.")
    if mech:
        W.append("Mecânicas feitas para o NPC antigo continuam: " + "; ".join(mech))
    if assign:
        W.append("Falas e cutscenes que citam o NPC antigo pelo nome continuam iguais. monster_name foi mantido para os scripts acharem o NPC.")
    if not plan.changes and not E:
        E.append("Nenhum arquivo mudaria.")
    return plan


def swapped_in(proj, rel: str) -> list[str]:
    """NPCs que o trocador colocou neste mapa (trocas do histórico que não foram desfeitas)."""
    out = set()
    for r in history(proj.root):
        if r.get("map") == rel and not r.get("undone"):
            out |= {v[1] for v in r.get("assign", {}).values()}
    return sorted(out, key=str.lower)


def build_refresh_plan(proj, md: MapData, names=None) -> Plan:
    """Atualiza o pacote do mapa com o que os NPCs ganharam depois da troca (poder copiado/convertido: efeitos, models,
    entidades no pacote do personagem). names = só estes NPCs; None = todos os NPCs dos spawners do mapa."""
    plan = Plan(md, {}, {})
    npcs = npc_nodes(proj)
    used = sorted({s.character for s in md.spawners if s.character}, key=str.lower)
    if names:
        low = {x.lower() for x in names}
        used = [u for u in used if u.lower() in low]
    stats = [npcs[u.lower()] for u in used if u.lower() in npcs]
    plan.lines.append(f"MAPA maps/{md.ref.rel}  -  ATUALIZAR PACOTE")
    plan.lines.append("NPCs: " + (", ".join(used) or "(nenhum)"))
    if not md.ref.pkg:
        plan.errors.append(f"packages/generated/maps/{md.ref.rel}.pkgb não existe.")
        return plan
    if stats:
        _merge_pkg(proj, plan, md.ref.pkg, stats)
        for st in stats:
            _sound_warnings(proj, md, st, plan.warnings)
    if not plan.changes and not plan.errors:
        plan.lines.append("")
        plan.lines.append("O pacote do mapa já tem tudo dos NPCs.")
    return plan


# ------------------------------------------------------------------ gravar / desfazer
def apply_plan(proj, plan: Plan, label: str = "") -> dict:
    """Backup (pasta de backups do MUA Studio + histórico do módulo), grava e confere. Devolve o registro."""
    if not plan.ok:
        raise ValueError("o plano tem erros")
    blobs = {p: checked_bytes(root) for p, root in plan.changes.items()}  # gera tudo antes de gravar qualquer coisa
    rid = time.strftime("%Y-%m-%d_%H%M%S") + "_" + re.sub(r"[^A-Za-z0-9_]+", "_", plan.md.ref.name)
    rdir = os.path.join(HISTORY_DIR, rid)
    rec = {"id": rid, "date": time.strftime("%Y-%m-%d %H:%M"), "map": plan.md.ref.rel, "root": proj.root,
           "assign": {k: [plan.md.spawner(k).character, v] for k, v in plan.assign.items()},
           "counts": {k: [plan.md.spawner(k).insts, v] for k, v in plan.counts.items()},
           "label": label, "files": [], "undone": False}
    for p in blobs:
        for q in (p, p + ".txt"):
            if os.path.isfile(q):
                dst = os.path.join(rdir, "files", proj.rel(q).replace("/", os.sep))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(q, dst)
                rec["files"].append(proj.rel(q))
                proj.backup(q)
    os.makedirs(rdir, exist_ok=True)
    with open(os.path.join(rdir, "info.json"), "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1, ensure_ascii=False)
    for p, data in blobs.items():
        _atomic_write(p, data)
        if os.path.isfile(p + ".txt"):  # o .txt ao lado existe: deixa igual ao binário
            xmlb.write_text_file(p + ".txt", xmlb.format_text(plan.changes[p]))
        proj._cache.pop(p, None)
    _INDEX.pop((proj.root, plan.md.ref.main), None)
    # conferência
    root = xmlb.load_file(plan.md.ref.main)
    ents = {e.get("name"): e for e in root.walk() if e.name == "entity"}
    bad = [k for k, v in plan.assign.items() if ents.get(k) is not None and ents[k].get("character") != v]
    rec["verified"] = not bad
    if bad:
        rec["problems"] = bad
    return rec


def history(root: str | None = None) -> list[dict]:
    out = []
    if os.path.isdir(HISTORY_DIR):
        for d in sorted(os.listdir(HISTORY_DIR), reverse=True):
            try:
                with open(os.path.join(HISTORY_DIR, d, "info.json"), encoding="utf-8") as f:
                    r = json.load(f)
            except Exception:
                continue
            if root is None or os.path.normcase(r.get("root", "")) == os.path.normcase(root):
                out.append(r)
    return out


def undo(proj, rec: dict) -> list[str]:
    """Volta os arquivos de uma troca. Trocas feitas depois no mesmo mapa somem junto (os arquivos voltam inteiros)."""
    later = sorted(later_changes(rec), key=lambda r: r["id"])
    src_of: dict[str, str] = {}  # arquivo -> cópia mais antiga (desta troca ou da primeira troca seguinte que mexeu nele)
    for r in [rec] + later:
        for rel in r.get("files", []):
            src_of.setdefault(rel, os.path.join(HISTORY_DIR, r["id"], "files", rel.replace("/", os.sep)))
    done = []
    for rel, src in src_of.items():
        dst = os.path.join(proj.root, rel.replace("/", os.sep))
        if os.path.isfile(src):
            proj.backup(dst)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            proj._cache.pop(dst, None)
            done.append(rel)
    _INDEX.clear()
    for r in [rec] + later:  # as trocas de depois somem junto, porque os arquivos voltam inteiros
        r["undone"] = True
        try:
            with open(os.path.join(HISTORY_DIR, r["id"], "info.json"), "w", encoding="utf-8") as f:
                json.dump(r, f, indent=1, ensure_ascii=False)
        except OSError:
            pass
    return done


def later_changes(rec: dict) -> list[dict]:
    """Trocas feitas depois desta no mesmo mapa e ainda não desfeitas."""
    return [r for r in history(rec.get("root")) if r["map"] == rec["map"] and r["id"] > rec["id"] and not r.get("undone")]


# ------------------------------------------------------------------ cenários (conjuntos de trocas salvos)
def scenario_list() -> list[str]:
    if not os.path.isdir(SCENARIO_DIR):
        return []
    return sorted(f[:-5] for f in os.listdir(SCENARIO_DIR) if f.lower().endswith(".json"))


def scenario_load(name: str) -> dict:
    with open(os.path.join(SCENARIO_DIR, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def scenario_save(name: str, data: dict) -> str:
    os.makedirs(SCENARIO_DIR, exist_ok=True)
    p = os.path.join(SCENARIO_DIR, re.sub(r'[\\/:*?"<>|]+', "_", name) + ".json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    return p


def scenario_add(data: dict, rel: str, assign: dict, counts: dict):
    """Cenário = {"name", "maps": {rel: {"assign": {...}, "counts": {...}}}}."""
    m = data.setdefault("maps", {}).setdefault(rel, {"assign": {}, "counts": {}})
    m["assign"].update(assign)
    m["counts"].update(counts)
