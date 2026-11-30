"""Lógica do editor de diálogos: arquivos de conversa, mapa onde rodam, elenco (quem fala + HUD), voz e scripts.

Guia: tools/functions/dialogos_e_sons_de_nivel.md. Fatos usados aqui:
  - conversations/<id>.engb tem o texto em inglês (o jogo em inglês lê esse); .itab é o italiano; .xmlb só tem chaves
    de tradução (@AUTOGEN...@). O editor grava o .engb; o .itab só se pedido.
  - o mapa carrega a conversa por 'precache type=conversation' no .engb do mapa e 'xml conversations/<id>' no pacote.
  - o retrato de quem fala é o HUD (model HUD/hud_head_<skin>) que precisa estar no pacote do mapa.
  - a voz é um som do banco de voz do mapa (<soundfile>_v.zss) com o hash do nome em 'soundtoplay'.
Não depende de tkinter.
"""
from __future__ import annotations

import os
import re
import shutil
import time

import xmlb
from xmlb import Node

from . import roteiro

# nomes que não são personagens (%PLAYER% é o herói que está jogando)
SPECIAL = {"player", "blank", "end", "continue", "more", "yes", "no", "menu", "consol", "back", "next"}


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


def _write(proj, path: str, data: bytes):
    proj.backup(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp~"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    proj._cache.pop(path, None)


# ------------------------------------------------------------------ conversas
def conv_root(proj) -> str:
    return os.path.join(proj.root, "conversations")


def list_conversations(proj) -> list[str]:
    """Ids das conversas (caminho sem extensão dentro de conversations/, com /)."""
    base = conv_root(proj)
    out = set()
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if f.lower().endswith(".engb"):
                out.add(os.path.relpath(os.path.join(dirpath, f[:-5]), base).replace("\\", "/"))
    return sorted(out, key=str.lower)


def conv_path(proj, cid: str, ext: str = "engb") -> str | None:
    parts = cid.replace("\\", "/").split("/")
    return _ci_file(os.path.join(conv_root(proj), *parts[:-1]), f"{parts[-1]}.{ext}")


def load_conversation(proj, cid: str) -> Node:
    p = conv_path(proj, cid)
    if not p:
        raise FileNotFoundError(f"conversations/{cid}.engb não existe")
    return xmlb.load_file(p)


_TEXTS: dict = {}


def conversation_texts(proj) -> dict[str, str]:
    """{id: roteiro} de todas as conversas (para buscar fala ou personagem). Fica em cache pela data do arquivo."""
    out = {}
    for cid in list_conversations(proj):
        p = conv_path(proj, cid)
        mt = os.path.getmtime(p)
        c = _TEXTS.get(p)
        if not c or c[0] != mt:
            try:
                c = _TEXTS[p] = (mt, roteiro.format_script(xmlb.load_file(p)))
            except Exception as e:
                c = _TEXTS[p] = (mt, f"# erro: {e}")
        out[cid] = c[1]
    return out


def save_conversation(proj, cid: str, root: Node, also_itab: bool = False, new: bool = False) -> list[str]:
    """Grava o .engb (e o .itab se pedido; numa conversa nova também .xmlb e .itab). Devolve os arquivos gravados."""
    data = checked_bytes(root)
    parts = cid.split("/")
    folder = os.path.join(conv_root(proj), *parts[:-1])
    out = []
    exts = ["engb"] + (["itab", "xmlb"] if new else (["itab"] if also_itab else []))
    for ext in exts:
        p = conv_path(proj, cid, ext) or os.path.join(folder, f"{parts[-1]}.{ext}")
        _write(proj, p, data)
        out.append(p)
    return out


def template(speaker: str = "NickFuryNPC") -> Node:
    return roteiro.parse_script(f"CENA 1\n(uma vez)\n\n{speaker.upper()}\nEscreva a primeira fala aqui.\n\n"
                                "> PLAYER\nResposta do jogador.\n\nFIM\n", [speaker, "PLAYER"])


# ------------------------------------------------------------------ mapas
_PKG_INDEX: dict = {}


def _pkg_index(proj) -> dict[str, list[str]]:
    """conversa (minúsculas) -> mapas (rel, ex. act1/mandarin/mandarin1) cujo pacote a carrega.
    Missões do simulador têm pacote próprio: aparecem como 'simulations/<missão>' (ex.: simulations/cmspiderman)."""
    gen = os.path.join(proj.root, "packages", "generated")
    base = os.path.join(gen, "maps")
    sig = []
    files = []
    for top in (base, os.path.join(gen, "simulations")):
        for dirpath, _d, fs in os.walk(top):
            for f in fs:
                if f.lower().endswith(".pkgb"):
                    p = os.path.join(dirpath, f)
                    files.append(p)
                    sig.append((p, os.path.getmtime(p)))
    key = proj.root
    c = _PKG_INDEX.get(key)
    if c and c[0] == sig:
        return c[1]
    idx: dict[str, list[str]] = {}
    for p in files:
        rel = os.path.relpath(p[:-5], base).replace("\\", "/")
        if rel.startswith("../simulations/"):
            rel = rel[3:]
        try:
            for n in xmlb.load_file(p).children:
                fn = (n.get("filename") or "").replace("\\", "/").lower()
                if n.name == "xml" and fn.startswith("conversations/"):
                    idx.setdefault(fn[len("conversations/"):], []).append(rel)
        except Exception:
            pass
    _PKG_INDEX[key] = (sig, idx)
    return idx


def maps_of(proj, cid: str) -> list[str]:
    """Mapas que carregam a conversa. Se nenhum pacote a cita, tenta o mapa da própria pasta."""
    got = list(_pkg_index(proj).get(cid.lower(), []))
    # missão do simulador que lista a conversa em 'precache' (ex.: CMSPIDERMAN -> conversations/sim/spiderman/trap):
    # quando ela roda, a voz vem do SOUNDFILE da missão
    sp = proj.resolve("data/simulator")
    if sp:
        want = "conversations/" + cid.lower()
        for c in proj.load(sp).children:
            if c.name == "COURSE" and any(k.name == "precache" and (k.get("file") or "").lower() == want for k in c.children):
                rel = "simulations/" + (c.get("name") or "").lower()
                if rel not in got:
                    got.insert(0, rel)
    if got:
        return got
    guess = cid.rsplit("/", 1)[0]
    if os.path.isfile(os.path.join(proj.root, "packages", "generated", "maps", *guess.split("/")) + ".pkgb"):
        return [guess]
    return []


def is_sim(rel: str) -> bool:
    return rel.lower().startswith("simulations/")


def map_files(proj, rel: str) -> dict:
    if is_sim(rel):  # missão do simulador: só o pacote próprio (o mapa da arena é de todas as missões dela)
        name = rel.split("/", 1)[1]
        return {"world": {}, "pkg": _ci_file(os.path.join(proj.root, "packages", "generated", "simulations"), f"{name}.pkgb")}
    folder = os.path.join(proj.root, "maps", *rel.split("/")[:-1])
    name = rel.split("/")[-1]
    world = {e: _ci_file(folder, f"{name}.{e}") for e in ("engb", "xmlb", "itab")}
    pkg = _ci_file(os.path.join(proj.root, "packages", "generated", "maps", *rel.split("/")[:-1]), f"{name}.pkgb")
    return {"world": {k: v for k, v in world.items() if v}, "pkg": pkg}


def sim_course(proj, rel: str):
    """COURSE do data/simulator para 'simulations/<missão>'."""
    p = proj.resolve("data/simulator")
    if not p:
        return None
    name = rel.split("/", 1)[1].lower()
    return next((c for c in proj.load(p).children if c.name == "COURSE" and (c.get("name") or "").lower() == name), None)


def soundfile_of(proj, rel: str) -> str:
    if is_sim(rel):  # o banco de som da missão vem do SOUNDFILE dela (ex.: SPSIM -> spsim_m.zsm / spsim_v.zss)
        c = sim_course(proj, rel)
        sf = next((k.get("file") for k in (c.children if c is not None else []) if k.name == "SOUNDFILE"), "")
        return (sf or "").lower()
    w = map_files(proj, rel)["world"]
    p = w.get("engb") or w.get("xmlb")
    if not p:
        return ""
    try:
        return next((e.get("soundfile") for e in proj.load(p).walk() if e.get("soundfile")), "")
    except Exception:
        return ""


def voice_bank_of(proj, rel: str) -> str | None:
    import zsnd
    sf = soundfile_of(proj, rel)
    p = zsnd.bank_path(proj.root, sf + "_v") if sf else None
    return p if p and p.lower().endswith(".zss") else None


# ------------------------------------------------------------------ elenco (quem fala) e HUD
def _stats(proj) -> dict[str, tuple[str, Node]]:
    out = {}
    for kind, base in (("herói", "data/herostat"), ("NPC", "data/npcstat")):
        p = proj.resolve(base)
        if not p:
            continue
        try:
            for s in proj.load(p).children:
                if s.name == "stats" and s.get("name"):
                    out.setdefault(s.get("name").lower(), (kind, s))
        except Exception:
            pass
    return out


def characters(proj) -> list[tuple[str, str, str]]:
    """[(nome interno, nome exibido, 'herói'/'NPC')] para escolher quem fala."""
    return sorted(((s.get("name"), s.get("charactername") or s.get("name"), k) for k, s in _stats(proj).values()),
                  key=lambda x: (x[1].lower(), x[0].lower()))


def hud_model(skin: str) -> str:
    return f"HUD/hud_head_{skin}"


def cast(proj, root: Node, rel_maps: list[str]) -> list[dict]:
    """Quem fala na conversa e se o retrato (HUD) dele está carregado nos mapas."""
    st = _stats(proj)
    pk = {}
    for rel in rel_maps:
        p = map_files(proj, rel)["pkg"]
        try:
            pk[rel] = {(n.name, (n.get("filename") or "").lower()) for n in xmlb.load_file(p).children} if p else set()
        except Exception:
            pk[rel] = set()
    out = []
    for tok, n in sorted(roteiro.speakers(root).items(), key=lambda kv: -kv[1]):
        d = {"token": tok, "count": n, "kind": "", "name": "", "display": "", "skin": "", "hud_file": None,
             "missing_in": [], "special": tok.lower() in SPECIAL}
        hit = st.get(tok.lower())
        if hit:
            kind, s = hit
            skin = s.get("skin") or ""
            d.update(kind=kind, name=s.get("name"), display=s.get("charactername") or s.get("name"), skin=skin)
            if skin:
                f = os.path.join(proj.root, "hud", f"hud_head_{skin}.igb")
                d["hud_file"] = f if os.path.isfile(f) else None
                d["missing_in"] = [rel for rel in rel_maps if ("model", hud_model(skin).lower()) not in pk.get(rel, set())]
        out.append(d)
    return out


def add_huds(proj, rel: str, skins: list[str]) -> list[str]:
    """Põe model HUD/hud_head_<skin> no pacote do mapa (sem duplicar). Devolve os que entraram."""
    p = map_files(proj, rel)["pkg"]
    if not p:
        raise FileNotFoundError(f"packages/generated/maps/{rel}.pkgb não existe")
    root = xmlb.load_file(p)
    have = {(n.name, (n.get("filename") or "").lower()) for n in root.children}
    added = []
    for sk in skins:
        m = hud_model(sk)
        if sk and ("model", m.lower()) not in have:
            root.children.append(Node("model", [["filename", m]]))
            have.add(("model", m.lower()))
            added.append(m)
    if added:
        _write(proj, p, checked_bytes(root))
    return added


# ------------------------------------------------------------------ conversa nova
def create_conversation(proj, rel_map: str, name: str, root: Node | None = None) -> tuple[str, list[str]]:
    """Cria conversations/<mapa>/<name> e liga ao mapa (precache no .engb/.xmlb/.itab do mapa + xml no pacote).
    Devolve (id, arquivos gravados)."""
    name = re.sub(r"[^A-Za-z0-9_]+", "_", name.strip()).strip("_")
    if not name:
        raise ValueError("nome vazio")
    cid = f"{rel_map}/{name}"
    if conv_path(proj, cid):
        raise FileExistsError(f"conversations/{cid} já existe")
    mf = map_files(proj, rel_map)
    if not mf["pkg"]:
        raise FileNotFoundError(f"packages/generated/maps/{rel_map}.pkgb não existe")
    written = save_conversation(proj, cid, root or template(), new=True)
    for ext, p in mf["world"].items():
        w = xmlb.load_file(p)
        if not any(n.name == "precache" and (n.get("filename") or "").lower() == cid.lower() for n in w.children):
            pos = max([i for i, n in enumerate(w.children) if n.name == "precache"] or [len(w.children) - 1]) + 1
            w.children.insert(pos, Node("precache", [["filename", cid], ["type", "conversation"]]))
            _write(proj, p, checked_bytes(w))
            written.append(p)
    pk = xmlb.load_file(mf["pkg"])
    ref = "conversations/" + cid
    if not any(n.name == "xml" and (n.get("filename") or "").lower() == ref.lower() for n in pk.children):
        pk.children.append(Node("xml", [["filename", ref]]))
        _write(proj, mf["pkg"], checked_bytes(pk))
        written.append(mf["pkg"])
    _PKG_INDEX.clear()
    return cid, written


# ------------------------------------------------------------------ scripts que chamam a conversa
_SCRIPTS: dict = {}
CALL_RE = re.compile(r"""(startConversation|startCharConversation)\s*\(([^)]*)\)""", re.I)


def _script_texts(proj) -> dict[str, str]:
    c = _SCRIPTS.get(proj.root)
    if c is not None:
        return c
    out = {}
    base = os.path.join(proj.root, "scripts")
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if f.lower().endswith(".py"):
                p = os.path.join(dirpath, f)
                try:
                    with open(p, encoding="latin-1") as fh:
                        t = fh.read()
                except OSError:
                    continue
                if "onversation" in t:
                    out[p] = t
    _SCRIPTS.setdefault(proj.root, out)
    return _SCRIPTS[proj.root]


def scripts_index(proj):
    """Carrega o índice dos scripts (para chamar numa thread ao abrir a janela)."""
    _script_texts(proj)


def scripts_ready(proj) -> bool:
    return proj.root in _SCRIPTS


def forget_scripts(proj):
    _SCRIPTS.pop(proj.root, None)


def callers(proj, cid: str) -> list[dict]:
    """Onde os scripts chamam a conversa: [{file, line, func, args, role}] (role: unica/generica/especial)."""
    low = cid.lower()
    out = []
    for p, t in _script_texts(proj).items():
        if low not in t.lower():
            continue
        for no, line in enumerate(t.split("\n"), 1):
            for m in CALL_RE.finditer(line):
                args = re.findall(r'"([^"]*)"', m.group(2))
                if not any(a.lower() == low for a in args):
                    continue
                role = "única"
                if m.group(1).lower() == "startcharconversation" and len(args) >= 3:
                    role = "especial" if args[2].lower() == low else "genérica"
                out.append({"file": p, "line": no, "func": m.group(1), "args": args, "role": role, "text": line.strip()})
    return out


_MAPCALLS: dict = {}


def map_callers(proj, cid: str) -> list[dict]:
    """Conversas disparadas direto pelo mapa: atributos de entidades no .engb com startConversation('<id>')
    (ex.: actscript = startConversation('act1/heli/heli1/1_heli1_020')). [{file, entity, key, value}]"""
    c = _MAPCALLS.get(proj.root)
    if c is None:
        c = []
        base = os.path.join(proj.root, "maps")
        for dirpath, _d, files in os.walk(base):
            for f in files:
                if not f.lower().endswith(".engb"):
                    continue
                p = os.path.join(dirpath, f)
                try:
                    for e in xmlb.load_file(p).walk():
                        for k, v in e.attrs:
                            if "onversation" in v:
                                c.append({"file": p, "entity": e.get("name") or e.name, "key": k, "value": v})
                except Exception:
                    pass
        _MAPCALLS[proj.root] = c
    low = cid.lower()
    return [x for x in c if re.search(r"""["']""" + re.escape(low) + r"""["']""", x["value"].lower())]


def conversations_in_map(proj, rel: str) -> int:
    p = map_files(proj, rel)["pkg"]
    try:
        return sum(1 for n in xmlb.load_file(p).children
                   if n.name == "xml" and (n.get("filename") or "").lower().startswith("conversations/")) if p else 0
    except Exception:
        return 0


MEMORY_NOTE = ("Cada conversa a mais ocupa memória do mapa: em mapas cheios o jogo pode bater no limite de memória "
               "(tutorial de conversas do MarvelMods). Teste no jogo logo depois de criar.")


def hero_suffix(hero: str) -> str:
    return re.sub(r"[^a-z0-9]", "", hero.lower())[:8] or "heroi"


def duplicate_for_hero(proj, cid: str, hero: str, rel_map: str) -> tuple[str, list[str]]:
    """Cópia da conversa para um herói (<id>_<herói>), ligada ao mesmo mapa. Devolve (id novo, arquivos)."""
    root = load_conversation(proj, cid)
    return create_conversation(proj, rel_map, f"{cid.rsplit('/', 1)[-1]}_{hero_suffix(hero)}", root)


def hero_branch(caller: dict, new_cid: str, hero: str) -> tuple[str, list[str]]:
    """(linha antiga, linhas novas): a chamada vira um if/else com isActorOnTeam, como no tutorial do MarvelMods."""
    with open(caller["file"], encoding="latin-1", newline="") as fh:
        lines = fh.read().split("\n")
    old = lines[caller["line"] - 1]
    ind = re.match(r"^[ \t]*", old).group(0)
    var = "team_" + hero_suffix(hero)
    body = old.strip().rstrip("\r")
    cr = "\r" if old.endswith("\r") else ""
    new = [f'{ind}{var} = isActorOnTeam("{hero}" ){cr}', f"{ind}if {var} == 1{cr}",
           f'{ind}     startConversation("{new_cid}" ){cr}', f"{ind}else{cr}", f"{ind}     {body}{cr}", f"{ind}endif{cr}"]
    return old, new


def insert_hero_branch(proj, caller: dict, new_cid: str, hero: str) -> list[str]:
    """Troca a linha que chama a conversa pelo if/else do herói (com backup). Devolve as linhas novas."""
    with open(caller["file"], encoding="latin-1", newline="") as fh:
        lines = fh.read().split("\n")
    old, new = hero_branch(caller, new_cid, hero)
    if lines[caller["line"] - 1] != old:
        raise ValueError("o script mudou; abra de novo")
    lines[caller["line"] - 1:caller["line"]] = new
    proj.backup(caller["file"])
    with open(caller["file"], "w", encoding="latin-1", newline="") as fh:
        fh.write("\n".join(lines))
    forget_scripts(proj)
    return new


def set_char_hero(proj, file: str, line: int, cid: str, new_hero: str) -> str:
    """Troca o herói (2º argumento) de startCharConversation numa linha de script. Devolve a linha nova."""
    with open(file, encoding="latin-1", newline="") as fh:
        t = fh.read()
    lines = t.split("\n")
    old = lines[line - 1]
    m = re.search(r"""(startCharConversation\s*\(\s*"[^"]*"\s*,\s*")([^"]*)(")""", old, re.I)
    if not m or cid.lower() not in old.lower():
        raise ValueError("a linha do script mudou; abra de novo")
    lines[line - 1] = old[:m.start(2)] + new_hero + old[m.end(2):]
    proj.backup(file)
    with open(file, "w", encoding="latin-1", newline="") as fh:
        fh.write("\n".join(lines))
    forget_scripts(proj)
    return lines[line - 1].strip()


# ------------------------------------------------------------------ voz
_BANKS: dict = {}


def bank(path: str):
    import zsnd
    mt = os.path.getmtime(path)
    c = _BANKS.get(path)
    if not c or c[0] != mt:
        c = _BANKS[path] = (mt, zsnd.Bank(path))
    return c[1]


def has_voice(bank_path: str | None, name: str) -> bool:
    if not bank_path or not name:
        return False
    try:
        return bool(bank(bank_path).find(name))
    except Exception:
        return False


def voice_wav(bank_path: str, name: str) -> bytes | None:
    b = bank(bank_path)
    idx = b.find(name)
    return b.wav_bytes(idx[0]) if idx else None


def suggest_voice(cid: str, speaker: str, n: int, prefix: str = "") -> str:
    return (prefix or f"voice/{(speaker or 'npc').lower()}/") + f"{cid.rsplit('/', 1)[-1].lower()}_{n:03d}"


def _bank_of_name(proj, name: str) -> str | None:
    """'char/spgirl_v/1_heli4_020_010' -> sounds/.../spgirl_v.zss (o banco de voz do próprio personagem)."""
    import zsnd
    m = re.match(r"^char/([^/]+_v)/", (name or "").replace("\\", "/"), re.I)
    if not m:
        return None
    p = zsnd.bank_path(proj.root, m.group(1).lower())
    return p if p and p.lower().endswith(".zss") else None


def find_voice(proj, name: str, rel_maps: list[str]) -> str | None:
    """Banco onde a voz está: banco de voz dos mapas da conversa ou, para char/<x>_v/..., o banco <x>_v do personagem."""
    cands = [voice_bank_of(proj, r) for r in rel_maps] + [_bank_of_name(proj, name)]
    for b in cands:
        if b and has_voice(b, name):
            return b
    return None


def voice_target(proj, speaker: str, rel_maps: list[str]) -> tuple[str | None, str, str]:
    """Onde gravar a voz nova de um falante: (banco, prefixo do nome, explicação).
    Herói com sounddir: banco de voz dele (<base>_v.zss) com 'char/<base>_v/' - jeito recomendado no tutorial de
    conversas do MarvelMods; toca quando ele está no time. NPC: banco de voz do mapa (o NPC não tem banco próprio)."""
    st = _stats(proj).get((speaker or "").lower())
    mapb = next((b for b in (voice_bank_of(proj, r) for r in rel_maps) if b), None)
    if st:
        kind, s = st
        base = re.sub(r"_m$", "", (s.get("sounddir") or "").lower())
        if kind == "herói" and base:
            hb = _bank_of_name(proj, f"char/{base}_v/x")
            if hb:
                return hb, f"char/{base}_v/", f"banco de voz do herói ({os.path.basename(hb)}): toca quando ele está no time"
        if base:
            return mapb, f"char/{base}_v/", "banco de voz do mapa (NPC não tem banco próprio)"
    return mapb, f"voice/{(speaker or 'npc').lower()}/", "banco de voz do mapa"


def wav_peak(path: str) -> tuple[float, int, str]:
    """(pico de 0 a 1, taxa, aviso) de um .wav."""
    import zsnd
    samples, rate, note = zsnd.read_wav(path)
    return (max((abs(x) for x in samples), default=0) / 32767.0), rate, note


def import_voice(proj, bank_path: str, name: str, wav_path: str, gain: float = 1.0) -> str:
    """Põe o .wav no banco de voz com o hash de 'name' (substitui se já existir). gain multiplica o volume (sem
    estourar). Devolve um aviso ('' se nada)."""
    import zsnd
    b = zsnd.Bank(bank_path)
    if not b.roundtrips():
        raise zsnd.ZsndError(f"{os.path.basename(bank_path)} não faz o caminho de volta idêntico: o editor não grava nele")
    samples, rate, note = zsnd.read_wav(wav_path)
    if gain and abs(gain - 1.0) > 1e-3:
        samples = [max(-32768, min(32767, int(round(x * gain)))) for x in samples]
    h = zsnd.pjw_hash(name)
    old = b.find(name)
    if old:
        b = b.rebuilt([i for i in range(len(b.sounds)) if i not in set(old)])
    b.add_pcm(h, samples, rate, os.path.basename(wav_path))
    b.sort_tables()
    data = b.to_bytes()
    tmp = bank_path + ".novo~"
    with open(tmp, "wb") as f:
        f.write(data)
    try:
        chk = zsnd.Bank(tmp)
        if len(chk.sounds) != len(b.sounds) or not chk.find(name):
            raise zsnd.ZsndError("o banco gerado não confere")
        proj.backup(bank_path)
        os.replace(tmp, bank_path)
    finally:
        if os.path.isfile(tmp):
            os.remove(tmp)
    _BANKS.pop(bank_path, None)
    return ("substituiu a voz que já existia; " if old else "") + (note or "")


# ------------------------------------------------------------------ conferência
def check(proj, cid: str, root: Node, rel_maps: list[str]) -> list[str]:
    """Avisos do roteiro: falante desconhecido, HUD fora do mapa, voz que não existe, marca sem destino."""
    W = []
    for d in cast(proj, root, rel_maps):
        if d["special"]:
            continue
        if not d["name"]:
            W.append(f"{d['token']}: não é nenhum personagem do herostat/npcstat (o nome e o retrato podem não aparecer)")
        elif d["missing_in"]:
            W.append(f"{d['token']}: o retrato (HUD/hud_head_{d['skin']}) não está no pacote de " + ", ".join(d["missing_in"]))
        if d["name"] and d["skin"] and not d["hud_file"]:
            W.append(f"{d['token']}: hud/hud_head_{d['skin']}.igb não existe no mod")
    missing = []
    for n in root.walk():
        v = n.get("soundtoplay")
        if v and not find_voice(proj, v, rel_maps):
            missing.append(v)
    if missing:
        W.append(f"{len(missing)} voz(es) não estão no banco de voz do mapa nem no do personagem (a fala aparece sem som): "
                 + ", ".join(missing[:4]) + (" ..." if len(missing) > 4 else ""))
    tags = {n.get("tagindex") for n in root.walk() if n.get("tagindex")}
    jumps = {n.get("tagjump") for n in root.walk() if n.get("tagjump")}
    if jumps - tags:
        W.append("'ir para' sem a 'marca' correspondente: " + ", ".join(sorted(jumps - tags)))
    if not rel_maps:
        W.append("nenhum mapa carrega esta conversa (falta 'xml conversations/...' no pacote de algum mapa)")
    return W


def history_note() -> str:
    return time.strftime("%Y-%m-%d %H:%M")
