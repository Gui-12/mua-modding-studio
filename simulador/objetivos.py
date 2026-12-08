"""Objetivos das simulations e regras presas a um herói/vilão nos scripts das arenas.

Fatos (conferidos neste mod, 2026-12-02):
  - O objetivo vem de três lugares:
      COURSE  bossname + MUSTDIE (derrotar), MUSTSURVIVE (proteger um NPC), killlimit (derrotar N), protectlimit
              (proteger N objetos do ARENA), destroylimit (destruir/desarmar), useexternalobjective (o placar é
              contado por script), weapons (armas no chão), timelimit.
      ARENA   protectent / destroyent + disarment + enttitle (o objeto e o nome que aparece no placar).
      scripts da arena (scripts/sim/...) com cenas e regras para UM herói ou UM vilão:
              hero = getComicMissionHero()   ->  if hero == "Spiderman" / CaptainAmerica = strcatstr("CaptainAmerica", "")
              villain = getComicMissionVillain() -> if villain == "Kurse"
              e nomes montados do herói: strcatstr(hero, "room") / strcatstr(hero, "script") = entidades
              '<herói>room' (onde o herói vai na sala do chefe) e '<herói>script' (actionent que roda a cena dele).
  - Trocar o herói de uma missão sem trocar esses nomes faz a missão perder o objetivo (ex.: Capitão América ->
    Batman: o script de zona do Helicarrier tira as bombas 'if hero != CaptainAmerica').
Não depende de tkinter.
"""
from __future__ import annotations

import os
import re

import xmlb
from xmlb import Node

from . import core

# ------------------------------------------------------------------ catálogo (escrito à mão a partir dos scripts)
NOTES = {
    "CMBLACKPANTHER": "Murderworld: carrinhos de palhaço com a vida igual à do herói; derrotar o Capitão América "
                      "sombrio. Armas no chão.",
    "CMBLADE": "Mephisto's Realm: a Tempestade (StormSimple) fica presa em correntes no ponto 'captive' e tem que "
               "sobreviver; derrotar o Homem-Aranha sombrio. A cena da prisioneira só roda com hero == \"Blade\".",
    "CMCAPTAINAMERICA": "Helicarrier: desarmar as 3 bombas (bomb_blinking_lights_sim_a01..03) e impedir o lançamento "
                        "do míssil do Soldado Invernal. As bombas só ficam no mapa para o herói CaptainAmerica "
                        "(script de zona); a sala do chefe roda a cena 'CaptainAmericascript' (actionent) e a "
                        "conversa 6_CAPMISSION_110 se ainda houver bomba. Placar por script (useexternalobjective).",
    "CMDAREDEVIL": "Originalmente no Helicarrier_2 (sala 'daredevilroom', Elektra presa no escuro, script de zona "
                   "com hero == Daredevil). Neste mod está no Asgard com a Elektra (ElektraSimple) para proteger "
                   "e o Mercenário como chefe.",
    "CMDEADPOOL": "Murderworld: carrinhos de palhaço e armas no chão; derrotar o Homem-Aranha sombrio.",
    "CMDRSTRANGE": "Mephisto's Realm: a Clea fica presa em correntes ('captive') e tem que sobreviver; derrotar o "
                   "Barão Mordo. Cena só com hero == \"DrStrange\".",
    "CMELEKTRA": "Omega Base: luta contra o Mercenário com oito grupos desligados que os scripts ligam aos poucos.",
    "CMGHOSTRIDER": "Mephisto's Realm: o Wolverine (WolverineSimple) preso em correntes tem que sobreviver; derrotar o "
                    "Barão Mordo. Cena só com hero == \"GhostRider\"; sala do chefe 'GhostRiderroom'.",
    "CMHULK": "Omega Base_3: sem chefe; derrotar 100 inimigos (killlimit) que nascem em 14 áreas. O script de zona "
              "esconde o Bruce Banner e faz a transformação do Hulk.",
    "CMHUMANTORCH": "Skrull Homeworld: derrotar 30 inimigos (killlimit) e o Paibok (chefe solto por script). Ao "
                    "entrar na sala do chefe, villainroom liga os slots 28 e 29 para hero == \"HumanTorch\".",
    "CMICEMAN": "Mephisto's Realm sem prisioneiro (as correntes são tiradas); derrotar o Mysterio.",
    "CMINVISIBLEWOMAN": "Helicarrier: derrotar o Homem Radioativo; as bombas são tiradas (não é o CaptainAmerica).",
    "CMIRONMAN": "Helicarrier: derrotar o Ultimo; bombas tiradas.",
    "CMLUKECAGE": "Omega Base: derrotar o Ultron.",
    "CMMRFANTASTIC": "Murderworld: carrinhos de palhaço e armas no chão; derrotar o Bulldozer; sala do chefe "
                     "'mrfantasticroom'.",
    "CMWARBIRD": "Skrull Homeworld: derrotar o Super-Skrull; na sala do chefe liga os slots 28/29 para hero == "
                 "\"Warbird\".",
    "CMSPIDERMAN": "Omega Base_2: resgatar o Dum Dum Dugan (tem que sobreviver), corrida do Escorpião pelos consoles "
                   "e teleportes, fios de teia. Quase tudo só roda com hero == \"Spiderman\"; com outro herói roda o "
                   "caminho alternativo (activatespawners2: hero != \"SpiderMan\").",
    "CMSPIDERWOMAN": "Helicarrier: derrotar o Destruidor (Wrecker); bombas tiradas.",
    "CMSTORM": "Murderworld: Wolverine e Homem de Gelo presos nos tanques de afogamento (os dois têm que sobreviver), "
               "bolas do jogo guardadas; derrotar o Hussardo. Cena só com hero == Storm.",
    "CMTHING": "Omega Base: proteger o Senhor Fantástico congelado (ARENA protectent mr_fantasticicle_sim_e, "
               "protectlimit 1) e derrotar o Rino.",
    "CMTHOR": "Asgard: só 9 spawners; o Kurse só enfraquece apanhando de ARMA do chão (kurse_pain: "
              "setCombatNode power_weaken); weaponspawn repõe as armas para villain == \"Kurse\".",
    "CMWOLVERINE": "Omega Base_4: proteger os núcleos de energia (ARENA protectent beam, 8 alvos, targetrelay; placar "
                   "por script) e derrotar o Warstar. Sala do chefe 'Wolverineroom'.",
    "CMCRIMSON": "Missão de vilão (joga o time) no Asgard: derrotar o Dínamo Escarlate.",
    "CMDRAGONMAN": "Missão de vilão no Skrull Homeworld: derrotar o Homem-Dragão; villainroom liga os slots 28/29 "
                   "para villain == \"DragonMan\".",
    "CMKURSE": "Missão de vilão no Asgard: o Kurse só enfraquece com arma do chão (mesma regra da do Thor).",
    "CMLIZARD": "Missão de vilão no Helicarrier: derrotar o Byrrah.",
    "CMMYSTERIO": "Missão de vilão no Murderworld: carrinhos e armas; derrotar o Mysterio.",
    "CMPAIBOK": "Missão de vilão no Skrull Homeworld: derrotar o Paibok; villainroom liga os slots 28/29.",
    "CMPILEDRIVER": "Missão de vilão no Asgard: derrotar o Bate-Estaca.",
    "CMSCORPION": "Missão de vilão na Omega Base: derrotar o Escorpião.",
    "CMSHOCKER": "Missão de vilão no Helicarrier: derrotar o Shocker.",
    "CMSUPERSKRULL": "Missão de vilão no Skrull Homeworld: derrotar o Super-Skrull; villainroom liga os slots 28/29.",
    "CMTHUNDERBALL": "Missão de vilão no Asgard: derrotar o Bola de Ferro.",
    "CMULIK": "Missão de vilão no Asgard: derrotar o Ulik.",
    "CMULTRON": "Missão de vilão no Helicarrier: derrotar o Ultron.",
}

KINDS = [("boss", "Derrotar o chefe"), ("protect_npc", "Proteger um personagem"), ("protect_obj", "Proteger objetos"),
         ("disarm", "Desarmar/destruir objetos"), ("kills", "Derrotar N inimigos"), ("weapons", "Armas no chão"),
         ("script", "Placar por script"), ("hero_scene", "Cena presa a um herói"), ("team", "Missão de vilão (time)")]


def objective(proj, sim_root: Node, c: Node) -> dict:
    """{'tags': [(tipo, texto)], 'note': str, 'gates': [...]} da missão."""
    a = core.arena_of(sim_root, c.get("arena") or "")
    tags = []
    boss = c.get("bossname")
    if not c.get("hero"):
        tags.append(("team", "Joga o time do jogador (missão de vilão)"))
    for k in c.children:
        if k.name == "MUSTDIE":
            tags.append(("boss", f"Derrotar {k.get('character')}"))
        elif k.name == "MUSTSURVIVE":
            tags.append(("protect_npc", f"Proteger {k.get('character')} (não pode morrer)"))
    if c.get("killlimit"):
        tags.append(("kills", f"Derrotar {c.get('killlimit')} inimigos"))
    title = a.get("enttitle") if a is not None else None
    if c.get("protectlimit") and a is not None and a.get("protectent"):
        tags.append(("protect_obj", f"Proteger: {title or a.get('protectent')} ({c.get('protectlimit')} alvo(s), "
                                    f"entidade {a.get('protectent')})"))
    if c.get("destroylimit") and a is not None and a.get("destroyent"):
        verb = "Desarmar" if a.get("disarment") == "true" else "Destruir"
        tags.append(("disarm", f"{verb}: {title or a.get('destroyent')} (entidade {a.get('destroyent')}*)"))
    if c.get("useexternalobjective") == "true":
        tags.append(("script", "Placar contado pelos scripts da arena"))
    if c.get("weapons") == "true":
        tags.append(("weapons", "Armas no chão"))
    if c.get("timelimit"):
        tags.append(("time", f"Tempo: {int(float(c.get('timelimit'))) // 60} min"))
    gates = arena_gates(proj, a.get("zone")) if a is not None else []
    hero, cname = (c.get("hero") or "").lower(), (c.get("name") or "")[2:].lower()
    if any(g["who"].lower() in (hero, cname, (boss or "").lower()) for g in gates):
        tags.append(("hero_scene", "Tem cena ou regra presa a um herói ou vilão (aba Objetivo)"))
    return {"tags": tags, "note": NOTES.get((c.get("name") or "").upper(), ""), "gates": gates}


# ------------------------------------------------------------------ scripts da arena
def _script_file(proj, rel: str) -> str | None:
    parts = rel.replace("\\", "/").strip("/").split("/")
    return core._ci_file(os.path.join(proj.root, "scripts", *parts[:-1]), parts[-1] + ".py")


def arena_script_files(proj, zone: str) -> list[str]:
    """Scripts que a arena usa: os citados no .engb (zonescript, actscript, deathscript...)."""
    p = core.arena_map(proj, zone)
    if not p:
        return []
    root = proj.load(p)
    out = {}
    for e in root.walk():
        for k, v in e.attrs:
            if k.lower().endswith("script") and "/" in v:
                f = _script_file(proj, v)
                if f:
                    out[os.path.normcase(f)] = f
    return sorted(out.values())


def _read(p):
    with open(p, "rb") as f:
        return f.read().decode("latin-1")


STR_RE = re.compile(r"""^\s*(\w+)\s*=\s*strcatstr\(\s*"([^"]*)"\s*,\s*""\s*\)""")
WHO_RE = re.compile(r"""^\s*(\w+)\s*=\s*getComicMission(Hero|Villain)\s*\(""")
IF_RE = re.compile(r"""^(\s*)(if|elif)\s+(\w+)\s*(==|!=)\s*("([^"]*)"|\w+)\s*$""")
SKIP = {"none", "0", ""}


def _block(lines, i):
    """Linhas do bloco do if/elif da linha i (até o próximo elif/else/endif do mesmo nível)."""
    ind = len(lines[i]) - len(lines[i].lstrip())
    out = []
    for ln in lines[i + 1:]:
        s = ln.strip()
        lind = len(ln) - len(ln.lstrip())
        if s and lind <= ind and re.match(r"(elif|else|endif)\b", s):
            break
        out.append(ln)
    return out


def describe(block: list[str]) -> str:
    """Resumo em português do que o bloco faz."""
    acts = []

    def add(t):
        if t not in acts:
            acts.append(t)
    rem = []
    for ln in block:
        s = ln.strip()
        if s.startswith("#"):
            continue
        m = re.match(r'remove\s*\(\s*"([^"]+)"', s)
        if m:
            rem.append(m.group(1))
            continue
        m = re.match(r'startConversation\(\s*"([^"]+)"', s)
        if m:
            add(f"conversa {m.group(1)}")
            continue
        m = re.match(r'setSimulatorSpawnSlotEnabled\(\s*(\d+)\s*,\s*"TRUE"', s)
        if m:
            add(f"liga o slot {m.group(1)}")
            continue
        m = re.match(r'copyOriginAndAngles\(\s*"?([^",]+)"?\s*,\s*"?([^",)]+)"?', s)
        if m:
            add(f"põe {m.group(1).strip()} em {m.group(2).strip()}")
            continue
        m = re.match(r'setInvulnerable\(\s*"([^"]+)"\s*,\s*"TRUE"', s)
        if m:
            add(f"{m.group(1)} invulnerável")
            continue
        m = re.match(r'setHintType\(\s*"([^"]+)"\s*,\s*"(\w+)"', s)
        if m:
            add(("marca como objetivo: " if m.group(2) == "objective" else "tira a marca: ") +
                re.sub(r"\d+$", "*", m.group(1)))
            continue
        m = re.match(r'act\(\s*(\w+|"[^"]+")', s)
        if m:
            add(f"aciona {m.group(1).strip(chr(34))}")
            continue
        m = re.match(r'setWaypointPath\(\s*"?([^",]+)"?\s*,\s*"([^"]+)"', s)
        if m:
            add(f"{m.group(1)} anda pelo caminho {m.group(2)}")
            continue
        if s.startswith(("startCutScene", "camera")):
            add("cena com câmera")
        elif s.startswith("playanim"):
            add("animação")
        elif s.startswith("sound"):
            add("som")
        elif s.startswith("spawn"):
            add("faz nascer inimigos")
        elif s.startswith("setCombatNode"):
            add("muda o golpe/estado do personagem")
    if rem:
        groups = {}
        for r_ in rem:
            groups.setdefault(re.sub(r"\d+$", "*", r_), 0)
            groups[re.sub(r"\d+$", "*", r_)] += 1
        acts.insert(0, "tira do mapa: " + ", ".join(f"{k} x{v}" if v > 1 else k for k, v in groups.items()))
    return "; ".join(acts) or "(sem ação visível)"


_GATES: dict = {}


def arena_gates(proj, zone: str) -> list[dict]:
    """Regras presas a um herói/vilão nos scripts da arena e nas entidades <nome>room/<nome>script.
    [{who, role (hero|villain), op (==, !=, nome), file, line, text, what, kind (script|entity)}]."""
    files = arena_script_files(proj, zone)
    key = (zone, tuple((f, os.path.getmtime(f)) for f in files))
    if key in _GATES:
        return _GATES[key]
    out = []
    for f in files:
        lines = _read(f).splitlines()
        vars_ = {}
        role_of = {}
        for i, ln in enumerate(lines):
            m = STR_RE.match(ln)
            if m:
                vars_[m.group(1)] = m.group(2)
            m = WHO_RE.match(ln)
            if m:
                role_of[m.group(1)] = "hero" if m.group(2) == "Hero" else "villain"
            m = IF_RE.match(ln)
            if not m or m.group(3) not in role_of:
                continue
            who = m.group(6) if m.group(6) is not None else vars_.get(m.group(5))
            if who is None or who.lower() in SKIP:
                continue
            out.append({"who": who, "role": role_of[m.group(3)], "op": m.group(4), "file": f, "line": i + 1,
                        "text": ln.strip(), "what": describe(_block(lines, i)), "kind": "script"})
    p = core.arena_map(proj, zone)
    if p:
        root = proj.load(p)
        for e in root.children:
            n = e.get("name") or ""
            if e.name != "entity":
                continue
            m = re.match(r"(.+?)(room|script)$", n, re.I)
            if m and m.group(1).lower() not in SKIP:
                what = "lugar onde o herói vai na sala do chefe (villainroom)" if m.group(2).lower() == "room" else \
                    f"cena do herói na sala do chefe -> {e.get('actscript') or '?'}"
                out.append({"who": m.group(1), "role": "hero", "op": "nome", "file": p, "line": 0, "text": n,
                            "what": what, "kind": "entity"})
    _GATES[key] = out
    return out


# ------------------------------------------------------------------ trocar o herói/vilão das regras
def _sub_script(text: str, old: str, new: str) -> tuple[str, int]:
    """Troca "old" só onde ele é comparado com o herói/vilão (strcatstr("old", "") e == / != "old")."""
    n = 0

    def rep(m):
        nonlocal n
        n += 1
        return m.group(1) + new + m.group(3)
    pat1 = re.compile(r'(strcatstr\(\s*")(' + re.escape(old) + r')("\s*,\s*""\s*\))', re.I)
    pat2 = re.compile(r'(\b(?:if|elif)\s+\w+\s*(?:==|!=)\s*")(' + re.escape(old) + r')(")', re.I)
    text = pat1.sub(rep, text)
    text = pat2.sub(rep, text)
    return text, n


def rebind_plan(proj, zone: str, old: str, new: str) -> tuple[dict, list[str]]:
    """Faz as regras de 'old' valerem para 'new' na arena. Devolve ({caminho: bytes | Node}, linhas do resumo)."""
    changes, lines = {}, []
    gates = [g for g in arena_gates(proj, zone) if g["who"].lower() == old.lower()]
    for f in sorted({g["file"] for g in gates if g["kind"] == "script"}):
        raw = _read(f)
        txt, n = _sub_script(raw, old, new)
        if n:
            changes[f] = txt.encode("latin-1")
            lines.append(f"  script {proj.rel(f)}: {n} comparação(ões) '{old}' -> '{new}'")
    ents = [g["text"] for g in gates if g["kind"] == "entity"]
    if ents:
        from . import arena
        roots = arena.load_roots(proj, zone)
        for p, r in roots.items():
            added = []
            for name in ents:
                suffix = name[len(old):]
                new_name = new + suffix
                if any(e.name == "entity" and (e.get("name") or "").lower() == new_name.lower() for e in r.children):
                    continue
                e = next(x for x in r.children if x.name == "entity" and x.get("name") == name)
                ne = e.clone()
                ne.set("name", new_name)
                core.sort_attrs(ne)
                r.children.insert(r.children.index(e) + 1, ne)
                ei = next((x for x in r.children if x.name == "entinst" and x.get("type") == name), None)
                if ei is not None:
                    nei = ei.clone()
                    nei.set("type", new_name)
                    for inst in nei.children:
                        inst.set("name", new_name)
                        core.sort_attrs(inst)
                    r.children.insert(r.children.index(ei) + 1, nei)
                added.append(new_name)
            if added:
                changes[p] = r
                lines.append(f"  mapa {proj.rel(p)}: entidade(s) nova(s) {', '.join(added)} (cópia das de {old}; "
                             "as antigas ficam)")
    return changes, lines


def course_conversation_files(proj, c: Node, gates: list[dict] | None = None) -> list[str]:
    """Arquivos .engb das conversas da missão: as do COURSE, as das pastas delas e as que os scripts da arena
    chamam (startConversation) nessas pastas."""
    folders, files = set(), {}
    for _r, f in core.conversations_of(c):
        p = core.conv_path(proj, f)
        if p:
            files.setdefault(os.path.normcase(p), p)
            folders.add(os.path.dirname(p))
    for d in folders:
        for f in os.listdir(d):
            if f.lower().endswith(".engb"):
                p = os.path.join(d, f)
                files.setdefault(os.path.normcase(p), p)
    return sorted(files.values())


def speakers_in(proj, files: list[str]) -> dict[str, int]:
    from dialogos import roteiro
    out: dict[str, int] = {}
    for p in files:
        for s, n in roteiro.speakers(xmlb.load_file(p)).items():
            if s.upper() not in ("BLANK", "END"):
                out[s] = out.get(s, 0) + n
    return out


def speaker_plan(proj, files: list[str], old: str, new: str, drop_voice: bool) -> tuple[dict, list[str]]:
    """Troca quem fala (%old% -> %new%) nas conversas (.engb, .xmlb, .itab). drop_voice: tira a voz das falas
    trocadas (era a voz do personagem antigo)."""
    from dialogos import roteiro
    changes, lines = {}, []
    for p in files:
        base = p[:-5]
        for ext in core.SIM_EXTS:
            q = base + "." + ext
            if not os.path.isfile(q):
                continue
            r = xmlb.load_file(q)
            n = roteiro.rename_speaker(r, old, new)
            if not n:
                continue
            nv = 0
            if drop_voice:
                for ln in r.walk():
                    if ln.name == "line" and (roteiro.speaker_of(ln.get("text")) or "").lower() == new.lower() \
                            and ln.get("soundtoplay"):
                        ln.attrs[:] = [a for a in ln.attrs if a[0] != "soundtoplay"]
                        nv += 1
            changes[q] = r
            if ext == "engb":
                lines.append(f"  {proj.rel(q)}: {n} fala(s) {old} -> {new}" + (f", {nv} voz(es) tirada(s)" if nv else ""))
    return changes, lines


def apply_raw(proj, changes: dict, label: str) -> dict:
    """core.apply aceitando bytes (scripts .py) além de Node."""
    return core.apply(proj, changes, [], label)
