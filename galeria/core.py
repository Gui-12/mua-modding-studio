"""Lógica da Galeria (sem interface): trajes, HUDs, roster (posições no menu), banco, instalar e verificar.

Ideias e regras portadas do Folv's MUA Mod Manager 2.0 (Roster, FeatureEdits, FeatureRename, FeatureRemoval,
CharacterFeatureAssets, CharacterCheck, NumberClash). Tudo grava com backup pelo Project do MUA Studio
(tools/MUAStudio/backups/<sessão>/...). Não importa app.py nem tkinter.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import zipfile

import project as pj
import xmlb
from xmlb import Node

from . import igb

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(HERE)
BENCH_DIR = os.path.join(STUDIO, "herostat_guardados")      # mesmo lugar do 'Tirar' do editor de herostat
WARDROBE_DIR = os.path.join(HERE, "guarda_roupa")            # trajes tirados do herostat (podem voltar)

# Ordem dos lugares do roster de 50/80 (catálogo do Folv / 50 Roster Hack + 80RPG): número do slot -> pad do palco
PAD_ORDER = [55, 54, 53, 52, 51, 37, 35, 48, 25, 44, 1, 47, 2, 45, 3, 13, 46, 4, 21, 5, 14, 15, 16, 6, 18, 23, 7, 17, 24,
             8, 40, 9, 22, 19, 41, 10, 42, 20, 43, 11, 12, 49, 50, 56, 57, 58, 59, 60, 61, 62, 66, 67, 68, 69, 70, 71, 72,
             73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95]
RESERVED = {"default", "team_character"}

# Posição de cada lugar (menulocation) na tela do menu do 50 Roster Hack, tirada do mapa "Menu Locations"
# (imagem de 2000x568: metade esquerda do palco x < 990, metade direita x > 1010). O 0 é escondido (banco).
MENU_XY = {
    51: (300, 50), 54: (155, 102), 48: (375, 82), 45: (570, 85), 46: (680, 83), 16: (873, 48), 1: (477, 135), 5: (836, 130),
    53: (178, 220), 37: (340, 215), 25: (425, 237), 47: (543, 212), 3: (625, 226), 4: (705, 230), 14: (810, 222), 6: (920, 230),
    55: (37, 347), 52: (247, 382), 35: (357, 414), 44: (470, 347), 2: (557, 365), 13: (643, 402), 21: (737, 393), 15: (822, 374),
    18: (915, 487),
    17: (1110, 112), 40: (1207, 80), 19: (1337, 120), 42: (1437, 97), 11: (1535, 65), 50: (1613, 48), 58: (1718, 30),
    61: (1845, 135), 7: (1083, 213), 8: (1200, 222), 22: (1287, 232), 10: (1390, 230), 43: (1488, 225), 49: (1583, 222),
    57: (1716, 223), 60: (1800, 252), 24: (1185, 352), 9: (1275, 350), 41: (1373, 380), 12: (1548, 360), 56: (1657, 398),
    59: (1793, 392), 62: (1895, 372), 23: (1083, 432), 20: (1452, 435),
}
MENU_SIZE = (2000, 568)
MENU_SPLIT = 992  # entre as duas metades do palco
NAME_RE = re.compile(r"^[A-Za-z0-9_. -]{1,64}$")


class GalleryError(Exception):
    pass


def need(ok, msg):
    if not ok:
        raise GalleryError(msg)


def digest(data: bytes | None) -> str:
    return "-" if data is None else hashlib.sha256(data).hexdigest()


def read(path: str | None, limit: int = 128 * 1024 * 1024) -> bytes | None:
    if not path or not os.path.isfile(path):
        return None
    need(os.path.getsize(path) <= limit, f"Arquivo grande demais: {path}")
    with open(path, "rb") as f:
        return f.read()


def write_file(proj, path: str, data: bytes):
    """Grava com backup (o backup guarda o estado do começo da sessão) e troca atômica."""
    proj.backup(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp~"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    proj._cache.pop(path, None)


def gpath(proj, rel: str) -> str:
    return os.path.join(proj.root, *rel.replace("\\", "/").strip("/").split("/"))


# ================================================================ herostat
def herostat(proj) -> Node:
    need(proj.herostat_path, "Esta pasta não tem data/herostat.")
    return proj.load(proj.herostat_path).clone()


def heroes(root: Node) -> list[Node]:
    return [s for s in root.children if s.name == "stats" and s.get("name") and s.get("name").lower() not in RESERVED]


def hero(root: Node, name: str) -> Node | None:
    return next((s for s in heroes(root) if s.get("name", "").lower() == name.lower()), None)


def save_herostat(proj, root: Node):
    names = [h.get("name").lower() for h in heroes(root)]
    need(len(set(names)) == len(names), "Há nomes internos repetidos no herostat.")
    pads = [h.get("menulocation") for h in heroes(root) if (h.get("menulocation") or "0") not in ("", "0")]
    dup = {p for p in pads if pads.count(p) > 1}
    need(not dup, f"Dois personagens no mesmo lugar do menu: {', '.join(sorted(dup))}.")
    proj.save(proj.herostat_path, root)


class Book:
    """De onde vem (e para onde volta) o bloco 'stats' de um personagem, em qualquer categoria:
      herostat  heróis do jogo selecionado ou de outro jogo   (data/herostat da pasta)
      npcstat   NPCs e vilões                                   (data/npcstat da pasta)
      snippet   criados e avulsos com herostat próprio em .txt  (o .txt guardado / do mod)
      fixo      avulso sem herostat (deduzido dos pacotes) ou herostat em .xml/.json: só leitura
    Os arquivos (actors, hud, packages...) sempre ficam em proj.root."""

    def __init__(self, proj, kind: str, path: str | None = None, fixed: Node | None = None):
        self.proj, self.kind, self.path, self.fixed = proj, kind, path, fixed

    @property
    def label(self) -> str:
        k = getattr(self.proj, "kind", "jogo")
        base = {"herostat": "herostat", "npcstat": "npcstat", "snippet": "herostat do personagem", "fixo": "deduzido"}[self.kind]
        where = {"avulso": "avulso", "criado": "criados"}.get(k, "jogo")
        return f"{base} ({where}: {self.proj.label})"

    @property
    def writable(self) -> bool:
        if self.kind in ("herostat", "npcstat"):
            return bool(self.path or self.proj.herostat_path)
        if self.kind == "snippet":
            return bool(self.path) and self.path.lower().endswith((".txt", ".xml")) and pj.binary_of(self.path) == self.path
        return False

    def why_readonly(self) -> str:
        if self.kind == "fixo":
            return "Este personagem não tem herostat próprio (foi deduzido dos pacotes): dá para trocar skin, HUD e texturas, " \
                   "mas não para renomear ou adicionar/tirar trajes."
        return f"O herostat deste personagem está em {os.path.basename(self.path or '')}, que não é .txt nem .xml (não dá para editar aqui)."

    def root(self) -> Node:
        if self.kind == "herostat":
            return herostat(self.proj)
        if self.kind == "npcstat":
            return self.proj.load(self.path).clone()
        if self.kind == "snippet":
            return Node("characters", None, [x.clone() for x in pj.read_herostat_snippet(self.path)])
        return Node("characters", None, [self.fixed.clone()])

    def save(self, root: Node):
        need(self.writable, self.why_readonly())
        if self.kind == "herostat":
            save_herostat(self.proj, root)
        elif self.kind == "npcstat":
            names = [h.get("name").lower() for h in root.children if h.name == "stats" and h.get("name")]
            need(len(set(names)) == len(names), "Há nomes internos repetidos no npcstat.")
            self.proj.save(self.path, root)
        else:
            bak = self.path + ".bak"
            if not os.path.exists(bak):
                shutil.copy2(self.path, bak)
            if xmlb.read_text_file(self.path).lstrip("\ufeff \t\r\n").startswith("<"):
                self._save_xml(root)  # XML de verdade (estilo OpenHeroSelect)
            else:  # texto do herostat (mesmo com extensão .xml, como muitos mods)
                text = "\n".join(xmlb.format_text(x).replace("XMLB stats {", "   stats {", 1) for x in root.children if x.name == "stats")
                xmlb.write_text_file(self.path, text)
            try:
                self.proj.reload_characters()
            except Exception:
                pass
        self.proj._cache.clear()

    def _save_xml(self, root: Node):
        """Atualiza os atributos de cada <stats> (pelo nome) no XML do mod; o resto do arquivo fica igual."""
        import xml.etree.ElementTree as ET
        text = xmlb.read_text_file(self.path).lstrip("\ufeff")
        wrapped = False
        try:
            tree_root = ET.fromstring(text)
        except ET.ParseError:
            tree_root = ET.fromstring("<r>" + re.sub(r"<\?xml[^>]*\?>", "", text) + "</r>")
            wrapped = True
        by_name = {(e.get("name") or "").lower(): e for e in tree_root.iter("stats")}
        for st in root.children:
            e = by_name.get((st.get("name") or "").lower())
            need(e is not None, f"Não achei <stats name={st.get('name')}> no XML.")
            e.attrib.clear()
            for k, v in st.attrs:
                e.set(k, v)
        out = "".join(ET.tostring(c, encoding="unicode") for c in tree_root) if wrapped else ET.tostring(tree_root, encoding="unicode")
        xmlb.write_text_file(self.path, out)

    def character(self, name: str):
        pool = self.proj.npcs() if self.kind == "npcstat" else self.proj.characters
        return next((c for c in pool if c.name.lower() == name.lower()), None)


def book_for(char) -> Book:
    proj = char.proj
    if getattr(char, "is_npc", False):
        return Book(proj, "npcstat", proj.resolve("data/npcstat"))
    sn = getattr(proj, "snippets", {}).get(char.name.lower())
    if sn:
        return Book(proj, "snippet", sn)
    if getattr(proj, "kind", "jogo") == "jogo" and proj.herostat_path:
        return Book(proj, "herostat")
    return Book(proj, "fixo", fixed=char.stats)


def as_book(x) -> Book:
    return x if isinstance(x, Book) else Book(x, "herostat")


def costumes(stats: Node) -> list[tuple[int, str, str]]:
    """[(índice do traje, número da skin, nome)] - mesma regra do jogo/Folv (skin, skin_02..skin_XX)."""
    first = stats.get("skin", "")
    if not re.match(r"^[0-9]{3,7}$", first):
        return []
    out = [(1, first, stats.get("skin_01_name", ""))]
    seen = {first}
    keys = sorted((k for k, _ in stats.attrs if re.match(r"^skin_[0-9]{2}$", k, re.I)), key=str.lower)
    for k in keys:
        v = stats.get(k, "")
        if not re.match(r"^[0-9]{1,7}$", v):
            continue
        i = int(k[5:7])
        sid = v if len(v) > 2 else first[:-2] + v.zfill(2)
        if sid not in seen:
            seen.add(sid)
            out.append((i, sid, stats.get(f"skin_{i:02d}_name", "")))
    out.sort()
    return out


def costume_label(c) -> str:
    i, sid, name = c
    return f"Traje {i} - {name or ('Original' if i == 1 else f'Alternativo {i}')} ({sid})"


# =============================================================== arquivos do traje
_LISTING: dict = {}


def _listing(d: str) -> dict:
    """{nome em minúsculas: nome no disco} da pasta; só relê se ela mudou (são centenas de consultas ao abrir a lista)."""
    mt = os.stat(d).st_mtime_ns
    hit = _LISTING.get(d)
    if hit is None or hit[0] != mt:
        names: dict = {}
        for f in os.listdir(d):
            names.setdefault(f.lower(), f)
        hit = _LISTING[d] = (mt, names)
    return hit[1]


def package_file(proj, name: str, skin: str, suf: str = "") -> str | None:
    """Pacote do traje com o nome como está no disco (os mods costumam usar minúsculas)."""
    d = gpath(proj, "packages/generated/characters")
    want = f"{name}_{skin}{suf}.pkgb".lower()
    try:
        f = _listing(d).get(want)
        return os.path.join(d, f) if f else None
    except OSError:
        return None


def package_paths(proj, name: str, skin: str) -> list[str]:
    return [p for p in (package_file(proj, name, skin, s) for s in ("", "_nc", "_c")) if p]


def _hud_refs(proj, name: str, skin: str) -> set[str]:
    refs = set()
    for p in package_paths(proj, name, skin):
        if p.lower().endswith("_c.pkgb"):
            continue
        try:
            root = proj.load(p)
        except Exception:
            continue
        for n in root.walk():
            if n.name == "model":
                fn = n.get("filename", "").replace("\\", "/")
                if re.match(r"^(?:hud/)?hud_head_[^/]+?(?:\.igb)?$", fn, re.I):
                    if not fn.lower().startswith("hud/"):
                        fn = "hud/" + fn
                    if not fn.lower().endswith(".igb"):
                        fn += ".igb"
                    refs.add(fn.lower())
    return refs


def hud_path(proj, name: str, skin: str) -> str:
    """HUD que o jogo usa para o traje: o que o pacote do traje carrega; sem pacote, hud/hud_head_<skin>.igb."""
    refs = _hud_refs(proj, name, skin)
    for r in sorted(refs):
        p = gpath(proj, r)
        if os.path.isfile(p):
            return p
    return gpath(proj, f"hud/hud_head_{skin}.igb")


def skin_path(proj, skin: str) -> str:
    return gpath(proj, f"actors/{skin}.igb")


def mannequin_id(skin: str) -> str:
    """Um mannequin por personagem: o número do personagem + 01 (Superman 3511 -> 3501, Lanterna 25401 -> 25401)."""
    return skin[:-2] + "01" if re.match(r"^[0-9]{3,7}$", skin or "") else ""


def mannequin_path(proj, stats: Node) -> str:
    m = (stats.get("mannequin") or "").replace("\\", "/")
    if not m:
        m = mannequin_id(stats.get("skin", ""))
    if not m:
        return ""
    m = pj.strip_ext(m)
    if not re.match(r"^(actors|ui|models)/", m, re.I):
        m = "ui/models/mannequin/" + m
    return gpath(proj, m + ".igb")


def loading_path(proj, ident: str) -> str | None:
    """Arquivo da tela de loading textures/loading/<ident> (.igb, ou .png/.jpg em alguns mods)."""
    for ext in (".igb", ".png", ".jpg"):
        p = gpath(proj, f"textures/loading/{ident}{ext}")
        if os.path.isfile(p):
            return p
    return None


def char_number(stats: Node) -> str:
    """Número do personagem (a skin principal sem os 2 últimos dígitos): 25501 -> 255."""
    sk = stats.get("skin", "")
    return sk[:-2] if re.match(r"^[0-9]{3,7}$", sk or "") else ""


def loading_ids(stats: Node) -> list[str]:
    """As telas de loading são do NÚMERO do personagem, não do traje: <número>01, 02 e 03
    (Hal 255 e outro personagem 255 dividem 25501-25503 e o mannequin 25501)."""
    n = char_number(stats)
    return [f"{n}{k:02d}" for k in (1, 2, 3)] if n else []


def number_sharers(proj, stats: Node) -> list[str]:
    """Outros personagens (herostat, banco, npcstat) com o mesmo número: dividem mannequin e loadings."""
    n, me = char_number(stats), (stats.get("name") or "").lower()
    if not n:
        return []
    out = []
    try:
        pool = heroes(herostat(proj)) + bench(proj)
    except GalleryError:
        pool = [c.stats for c in getattr(proj, "characters", [])]
    for h in pool:
        if (h.get("name") or "").lower() != me and char_number(h) == n:
            label = f"{h.get('charactername', h.get('name'))} ({h.get('name')})"
            if label not in out:
                out.append(label)
    return out


def used_skins(proj, except_name: str = "") -> dict[str, list[str]]:
    """número da skin -> personagens que usam (herostat + banco + npcstat)."""
    out: dict[str, list[str]] = {}
    try:
        pool = heroes(herostat(proj)) + bench(proj)
    except GalleryError:
        pool = [c.stats for c in getattr(proj, "characters", [])]
    for s in pool:
        if s.get("name", "").lower() == except_name.lower():
            continue
        for _, sid, _ in costumes(s):
            out.setdefault(sid, []).append(f"{s.get('charactername', s.get('name'))} ({s.get('name')})")
    try:
        for c in proj.npcs():
            if c.name.lower() == except_name.lower():
                continue
            for sid, _ in c.skins:
                out.setdefault(sid, []).append(f"{c.display} ({c.name}, NPC)")
    except Exception:
        pass
    return out


def free_skin(proj, stats: Node) -> str:
    """Primeiro número livre na faixa do personagem (ex.: 24xx) sem skin, HUD nem pacote no disco."""
    first = stats.get("skin", "")
    need(re.match(r"^[0-9]{3,7}$", first), "O personagem não tem um número de skin válido.")
    prefix, name = first[:-2], stats.get("name")
    used = set(used_skins(proj)) | {sid for _, sid, _ in costumes(stats)}
    for suf in range(1, 100):
        cand = f"{prefix}{suf:02d}"
        if cand in used or os.path.isfile(skin_path(proj, cand)) or os.path.isfile(gpath(proj, f"hud/hud_head_{cand}.igb")):
            continue
        if any(os.path.isfile(gpath(proj, f"packages/generated/characters/{name}_{cand}{s}.pkgb")) for s in ("", "_nc", "_c")):
            continue
        return cand
    return ""


def next_costume_index(stats: Node) -> int:
    cs = costumes(stats)
    have = {i for i, _, _ in cs}
    for i in range(2, 7):
        if i not in have and not stats.get(f"skin_{i:02d}"):
            return i
    return 0


def _retarget_package(data_root: Node, old_skin: str, new_skin: str, need_skin: bool, need_hud: bool) -> Node:
    root = data_root.clone()
    sk = hd = 0
    for n in root.walk():
        for a in n.attrs:
            if a[0].lower() != "filename":
                continue
            v = a[1].replace("\\", "/")
            stem = re.sub(r"\.igb$", "", v, flags=re.I)
            if n.name == "actorskin" and stem.lower() in (old_skin.lower(), "actors/" + old_skin.lower()):
                at = a[1].lower().rfind(old_skin.lower())
                a[1] = a[1][:at] + new_skin + a[1][at + len(old_skin):]
                sk += 1
            elif n.name == "model":
                m = re.match(r"^(?:hud/)?(hud_head_[^/]+?)(\.igb)?$", v, re.I)
                if m:
                    at = a[1].lower().rfind(m.group(1).lower())
                    a[1] = a[1][:at] + "hud_head_" + new_skin + a[1][at + len(m.group(1)):]
                    hd += 1
    need(not need_skin or sk, "O pacote do traje modelo não aponta para a skin dele; escolha outro traje como modelo.")
    need(not need_hud or hd, "O pacote do traje não tem referência de HUD reconhecível (precisa de ajuste manual).")
    return root


def _save_pkg(proj, path: str, root: Node):
    proj.save(path, root)


# ------------------------------------------------------------- ações de traje
def reorder_costumes(proj, name: str, order: list[str]) -> bool:
    """Muda a ordem dos trajes no jogo. 'order' = números de skin na ordem nova (todos os trajes atuais).
    A ordem do jogo é a dos slots (skin = traje 1, skin_02..skin_06): os slots que existem continuam os mesmos e
    recebem a skin e o nome na ordem nova. Pacotes, HUDs e skin_filter usam o número da skin, então não mudam."""
    book = as_book(proj)
    need(book.writable, book.why_readonly())
    root = book.root()
    s = hero(root, name)
    need(s is not None, f"{name} não está no {book.label}.")
    cs = costumes(s)
    need(sorted(order) == sorted(c[1] for c in cs), "A ordem nova precisa ter os mesmos trajes.")
    if [c[1] for c in cs] == list(order):
        return False
    by_skin = {c[1]: c for c in cs}
    slots = [c[0] for c in cs]
    first = order[0]
    for slot, sid in zip(slots, order):
        nm = by_skin[sid][2]
        if slot == 1:
            s.set("skin", sid)
            if s.get("skin_01"):   # alguns herostats repetem o traje 1 em skin_01
                s.set("skin_01", sid[-2:])
        else:
            s.set(f"skin_{slot:02d}", sid[-2:] if sid[:-2] == first[:-2] else sid)
        if nm:
            s.set(f"skin_{slot:02d}_name", nm)
        else:
            s.attrs = [a for a in s.attrs if a[0].lower() != f"skin_{slot:02d}_name"]
    need([c[1] for c in costumes(s)] == list(order), "A ordem nova não conferiu.")
    book.save(root)
    return True


def rename_costume(proj, name: str, index: int, new_name: str) -> bool:
    book = as_book(proj)
    proj = book.proj
    need(book.writable, book.why_readonly())
    new_name = (new_name or "").strip()
    need(0 < len(new_name) <= 48 and all(32 <= ord(c) <= 255 for c in new_name),
         "Dê um nome curto ao traje (1 a 48 letras, sem emoji).")
    root = book.root()
    s = hero(root, name)
    need(s is not None, f"{name} não está no {book.label}.")
    need(any(i == index for i, _, _ in costumes(s)), "Traje inexistente.")
    if s.get(f"skin_{index:02d}_name") == new_name:
        return False
    s.set(f"skin_{index:02d}_name", new_name)
    book.save(root)
    return True


def prepare_skin(data: bytes, skin: str) -> bytes:
    """Ajusta o nome interno da skin para o número do traje e confirma que dá para ler o modelo."""
    need(data and len(data) <= 96 * 1024 * 1024, "Escolha uma skin .igb do PC (até 96 MB).")
    try:
        out = igb.rename_skin(data, skin)
    except igb.IgbError as e:
        raise GalleryError(f"Não é uma skin de personagem utilizável: {e}")
    igb.load_model(out)
    return out


def prepare_hud(data_or_image, skin: str, template: bytes | None) -> bytes:
    """HUD .igb pronto (renomeado para o número) ou imagem PNG/JPG aplicada sobre o HUD atual."""
    if isinstance(data_or_image, (bytes, bytearray)):
        try:
            out = igb.rename_hud(bytes(data_or_image), skin)
            igb.hud_check(out)
        except igb.IgbError as e:
            raise GalleryError(f"Não é um HUD utilizável: {e}")
        return out
    need(template is not None, "Para usar uma imagem é preciso um HUD existente como base (o traje não tem HUD).")
    try:
        return igb.replace_hud_image(template, data_or_image)
    except igb.IgbError as e:
        raise GalleryError(f"O HUD atual não aceita troca de imagem: {e}")


def replace_skin(proj, name: str, index: int, data: bytes) -> str:
    book = as_book(proj)
    proj = book.proj
    s = hero(book.root(), name)
    need(s is not None, f"{name} não está no {book.label}.")
    c = next((c for c in costumes(s) if c[0] == index), None)
    need(c is not None, "Traje inexistente.")
    out = prepare_skin(data, c[1])
    dst = skin_path(proj, c[1])
    write_file(proj, dst, out)
    return dst


def replace_hud(proj, name: str, index: int, source) -> str:
    """Troca o HUD do traje e faz os pacotes do traje apontarem para hud/hud_head_<skin>.igb."""
    book = as_book(proj)
    proj = book.proj
    s = hero(book.root(), name)
    need(s is not None, f"{name} não está no {book.label}.")
    c = next((c for c in costumes(s) if c[0] == index), None)
    need(c is not None, "Traje inexistente.")
    skin = c[1]
    cur = hud_path(proj, name, skin)
    out = prepare_hud(source, skin, read(cur))
    dst = gpath(proj, f"hud/hud_head_{skin}.igb")
    for p in package_paths(proj, name, skin):
        root = proj.load(p)
        if not p.lower().endswith("_c.pkgb"):
            nr = _retarget_package(root, skin, skin, False, False)
            if not nr.same_as(root):
                _save_pkg(proj, p, nr)
    write_file(proj, dst, out)
    return dst


def add_costume(proj, name: str, from_index: int, new_name: str, skin_data: bytes, hud_source=None,
                mannequin: bytes | None = None) -> tuple[int, str]:
    """Novo traje copiando os pacotes do traje modelo (efeitos, acessórios) com skin e HUD novos.
    mannequin: modelo da tela de seleção. Só existe um por personagem (<número>01.igb, ou o 'mannequin' do herostat):
    ele é substituído, com backup."""
    book = as_book(proj)
    proj = book.proj
    need(book.writable, book.why_readonly())
    root = book.root()
    s = hero(root, name)
    need(s is not None, f"{name} não está no {book.label}.")
    tpl = next((c for c in costumes(s) if c[0] == from_index), None)
    need(tpl is not None, "Escolha um traje modelo deste personagem.")
    idx = next_costume_index(s)
    need(idx > 0, "O personagem já tem 6 trajes. Troque um traje existente em vez de adicionar.")
    target = free_skin(proj, s)
    need(target, "Não sobrou número de skin livre na faixa deste personagem.")
    new_name = (new_name or "").strip()
    need(0 < len(new_name) <= 48 and all(32 <= ord(ch) <= 255 for ch in new_name), "Dê um nome curto ao traje (1 a 48 letras).")
    skin_bytes = prepare_skin(skin_data, target)
    tpl_hud = read(hud_path(proj, name, tpl[1]))
    if hud_source is None:
        need(tpl_hud is not None, "O traje modelo não tem HUD; escolha um HUD para o traje novo.")
        hud_bytes = prepare_hud(tpl_hud, target, None)
    else:
        hud_bytes = prepare_hud(hud_source, target, tpl_hud)
    pkgs = []
    for suf in ("", "_nc", "_c"):
        old = package_file(proj, name, tpl[1], suf)
        if not old:
            need(suf == "_c", f"Falta o pacote do traje modelo: packages/generated/characters/{name}_{tpl[1]}{suf}.pkgb")
            continue
        base = os.path.basename(old)
        at = base.lower().rfind(f"_{tpl[1]}{suf}.pkgb".lower())
        new = os.path.join(os.path.dirname(old), base[:at] + f"_{target}{suf}.pkgb")
        pkgs.append((new, _retarget_package(proj.load(old), tpl[1], target, suf != "_c", suf != "_c")))
    if mannequin is not None:
        try:
            igb.load_model(mannequin)
        except igb.IgbError as e:
            raise GalleryError(f"O mannequin do pacote não abre: {e}")
    write_file(proj, skin_path(proj, target), skin_bytes)
    write_file(proj, gpath(proj, f"hud/hud_head_{target}.igb"), hud_bytes)
    for p, r in pkgs:
        _save_pkg(proj, p, r)
    if mannequin is not None:  # um por personagem: substitui o dele (o anterior vai para os backups)
        mp = mannequin_path(proj, s)
        need(mp, "Não consegui descobrir o arquivo de mannequin do personagem.")
        write_file(proj, mp, mannequin)
    s.set(f"skin_{idx:02d}", target[-2:])
    s.set(f"skin_{idx:02d}_name", new_name)
    book.save(root)
    return idx, target


# ------------------------------------------------------- trocar número das skins
_REF_DIRS = ("packages", "maps")
_REF_EXTS = (".pkgb", ".chrb")


def _sub_refs(root: Node, pats) -> int:
    """Troca referências (hud_head_X, actors/X, nome_X) nos valores de atributo. Devolve quantas trocou."""
    n = 0
    for node in root.walk():
        for a in node.attrs:
            v = a[1]
            for rx, rep in pats:
                v = rx.sub(rep, v)
            if v != a[1]:
                a[1] = v
                n += 1
    return n


def renumber_plan(proj, name: str, stats: Node, mapping: dict[int, str]) -> list[str]:
    """Checa a troca {índice do traje: número novo} e devolve o que vai acontecer (texto)."""
    cs = costumes(stats)
    olds = {i: sid for i, sid, _ in cs}
    new = {i: (mapping.get(i) or olds[i]).strip() for i in olds}
    for i, v in new.items():
        need(re.match(r"^[0-9]{3,7}$", v), f"Traje {i}: número inválido '{v}' (3 a 7 dígitos).")
    need(len(set(new.values())) == len(new), "Dois trajes ficariam com o mesmo número.")
    prefixes = {v[:-2] for v in new.values()}
    need(len(prefixes) == 1, "Todos os trajes precisam começar igual (só os 2 últimos dígitos mudam entre trajes). "
                             "Para mudar o número do personagem, troque todos.")
    changed = {i: (olds[i], new[i]) for i in olds if olds[i] != new[i]}
    need(changed, "Nenhum número mudou.")
    others = used_skins(proj, except_name=name)
    mine_old = set(olds.values())
    for i, (o, n) in changed.items():
        if n in others:
            raise GalleryError(f"O número {n} já é usado por: {', '.join(others[n])}.")
        if n in mine_old:
            continue  # troca entre trajes do mesmo personagem
        need(not os.path.isfile(skin_path(proj, n)), f"Já existe actors/{n}.igb no disco.")
        need(not package_paths(proj, name, n), f"Já existe pacote {name}_{n}.pkgb no disco.")
    out = [f"Traje {i}: {o} → {n}" for i, (o, n) in sorted(changed.items())]
    if cs[0][1][:-2] != prefixes.pop():
        out.append("Atenção: o prefixo mudou. Animações e mannequin NÃO são renomeados "
                   f"(o arquivo continua {cs[0][1][:-2]}01.igb, mas o jogo vai procurar {sorted(new.values())[0][:-2]}01.igb).")
    return out


def renumber_costumes(proj, name: str, mapping: dict[int, str]) -> list[str]:
    """Troca o número das skins de um personagem e tudo que depende dele: actors/<n>.igb (nome interno incluído),
    hud/hud_head_<n>.igb, textures/loading/<n>, pacotes <nome>_<n>[_nc|_c].pkgb,
    referências em outros pacotes/mapas (packages/, maps/) e o herostat. Tudo com backup."""
    book = as_book(proj)
    proj = book.proj
    need(book.writable, book.why_readonly())
    root = book.root()
    s = hero(root, name)
    need(s is not None, f"{name} não está no {book.label}.")
    renumber_plan(proj, name, s, mapping)
    cs = costumes(s)
    changed = [(i, sid, mapping[i].strip()) for i, sid, _ in cs if mapping.get(i) and mapping[i].strip() != sid]
    writes: dict = {}   # caminho novo -> bytes ou Node
    removes: list[str] = []
    log = []
    for i, o, n in changed:
        sp = skin_path(proj, o)
        d = read(sp)
        if d is not None:
            try:
                writes[skin_path(proj, n)] = igb.rename_skin(d, n)
            except igb.IgbError:
                writes[skin_path(proj, n)] = d
                log.append(f"Aviso: actors/{o}.igb sem nome interno reconhecível (só o arquivo foi renomeado).")
            removes.append(sp)
        else:
            log.append(f"Aviso: actors/{o}.igb não existe.")
        hp = gpath(proj, f"hud/hud_head_{o}.igb")
        d = read(hp)
        if d is not None:
            try:
                d = igb.rename_hud(d, n)
            except igb.IgbError:
                pass
            writes[gpath(proj, f"hud/hud_head_{n}.igb")] = d
            removes.append(hp)
        for suf in ("", "_nc", "_c"):
            p = package_file(proj, name, o, suf)
            if not p:
                continue
            base = os.path.basename(p)
            at = base.lower().rfind(f"_{o}{suf}.pkgb")
            writes[os.path.join(os.path.dirname(p), base[:at] + f"_{n}{suf}.pkgb")] = proj.load(p).clone()
            removes += [p, p + ".txt"]
    # mannequin e telas de loading são do NÚMERO do personagem (<n>01, <n>01-03), não do traje: só mudam se o
    # número do personagem mudar, e aí são COPIADOS (os antigos ficam: outro personagem pode dividir o número)
    old_num = char_number(s)
    new_first = next((n for i, o, n in changed if i == 1), None)
    if new_first and new_first[:-2] != old_num:
        nn = new_first[:-2]
        pairs = [(mannequin_path(proj, s), gpath(proj, f"ui/models/mannequin/{nn}01.igb"))]
        for k in ("01", "02", "03"):
            lp = loading_path(proj, old_num + k)
            if lp:
                pairs.append((lp, gpath(proj, f"textures/loading/{nn}{k}{os.path.splitext(lp)[1]}")))
        for src, dst in pairs:
            if not src or not os.path.isfile(src):
                continue
            if os.path.isfile(dst):
                log.append(f"{proj.rel(dst)} já existe (é de quem tem o número {nn}); o de {old_num} não foi copiado.")
            else:
                writes[dst] = read(src)
                log.append(f"{proj.rel(src)} copiado para {proj.rel(dst)} (o original fica: pode ser de outro personagem {old_num}).")
        if s.get("mannequin"):
            log.append("O herostat aponta 'mannequin' para um arquivo próprio; confira se ainda é o certo.")
    # referências (marcadores temporários evitam que A→B e B→A se atropelem)
    pats1, pats2 = [], []
    for k, (i, o, n) in enumerate(changed):
        tok = f"\x01{k}\x01"
        pats1 += [(re.compile(rf"(?i)(hud_head_){o}(?![0-9])"), rf"\g<1>{tok}"),
                  (re.compile(rf"(?i)((?:^|[/\\])actors[/\\]){o}(?![0-9])"), rf"\g<1>{tok}"),
                  (re.compile(rf"(?i)^{o}(\.igb)?$"), rf"{tok}\g<1>"),
                  (re.compile(rf"(?i)(\b{re.escape(name)}_){o}(?![0-9])"), rf"\g<1>{tok}")]
        pats2.append((re.compile(re.escape(tok)), n))
    pats = pats1 + pats2
    olds_b = [o.encode() for _, o, _ in changed]
    for p, v in list(writes.items()):
        if isinstance(v, Node) and not p.lower().endswith("_c.pkgb"):
            _sub_refs(v, pats)
    refs = 0
    seen = {os.path.normcase(r) for r in removes}
    for top in _REF_DIRS:
        for dp, _, fs in os.walk(gpath(proj, top)):
            for f in fs:
                if not f.lower().endswith(_REF_EXTS):
                    continue
                p = os.path.join(dp, f)
                if os.path.normcase(p) in seen:
                    continue
                try:
                    raw = read(p)
                    if not any(b in raw for b in olds_b):
                        continue
                    r = proj.load(p).clone()
                except Exception:
                    continue
                if _sub_refs(r, pats):
                    writes[p] = r
                    refs += 1
    if refs:
        log.append(f"{refs} pacote(s)/lista(s) de mapa fora do personagem com referência atualizada.")
    # powerstyle: triggers e eventos que valem só para uma skin (skin_filter / skinfilter / skin = número)
    try:
        ch = proj.character(name)
    except Exception:  # noqa: BLE001
        ch = None
    pps = getattr(ch, "powerstyle_path", None)
    if pps and os.path.isfile(pps) and pps not in writes:
        swap = {o: n for _, o, n in changed}
        rx = re.compile(r"(?<![0-9])(" + "|".join(re.escape(o) for o in sorted(swap, key=len, reverse=True)) + r")(?![0-9])")
        ps = proj.load(pps).clone()
        hits = 0
        for node in ps.walk():
            for a in node.attrs:
                if a[0].lower() in ("skin_filter", "skinfilter", "skin") and rx.search(a[1]):
                    a[1] = rx.sub(lambda m: swap[m.group(1)], a[1])
                    hits += 1
        if hits:
            writes[pps] = ps
            log.append(f"Powerstyle: {hits} skin_filter/skin atualizado(s) em {proj.rel(pps)}.")
    # herostat
    for i, o, n in changed:
        if i == 1:
            s.set("skin", n)
        else:
            cur = s.get(f"skin_{i:02d}", "")
            s.set(f"skin_{i:02d}", n if len(cur) > 2 else n[-2:])
    # grava: primeiro remove os antigos (com backup), depois escreve os novos
    for p in removes:
        if os.path.isfile(p):
            proj.backup(p)
            os.remove(p)
            proj._cache.pop(p, None)
    for p, v in writes.items():
        if isinstance(v, Node):
            proj.save(p, v)
        else:
            write_file(proj, p, v)
    book.save(root)
    return [f"Traje {i}: {o} → {n}" for i, o, n in changed] + log


# ------------------------------------------------------- trocar nome interno
_MAP_EXTS = (".pkgb", ".chrb", ".engb", ".xmlb")


def rename_internal(proj, name: str, new: str) -> list[str]:
    """Troca o nome interno (stats 'name') e o que o jogo procura por ele: os pacotes
    packages/generated/characters/<nome>_<skin>[_nc|_c].pkgb, referências <nome>_<skin> em outros pacotes,
    listas de personagens dos mapas (.chrb) e spawners (character = <nome>). Powerstyle, talentos, entidades,
    ícones e animações continuam com os nomes de arquivo atuais (os pacotes apontam para eles). Com backup."""
    book = as_book(proj)
    proj = book.proj
    need(book.writable, book.why_readonly())
    new = (new or "").strip()
    need(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{1,31}", new),
         "Nome interno: letras, números e _ (2 a 32, começando por letra; sem espaços).")
    need(new.lower() != name.lower() or new != name, "O nome não mudou.")
    root = book.root()
    s = hero(root, name)
    need(s is not None, f"{name} não está no {book.label}.")
    if new.lower() != name.lower():
        pools = [root]
        try:
            pools.append(herostat(proj))
        except GalleryError:
            pass
        for r in pools:
            need(not any(h.get("name", "").lower() == new.lower() for h in r.children if h.name == "stats"),
                 f"Já existe um personagem chamado '{new}'.")
        try:
            need(not any(c.name.lower() == new.lower() for c in proj.npcs()), f"Já existe um NPC chamado '{new}'.")
        except GalleryError:
            raise
        except Exception:
            pass
    writes: dict = {}
    removes: list[str] = []
    for _, sid, _ in costumes(s):
        for suf in ("", "_nc", "_c"):
            p = package_file(proj, name, sid, suf)
            if p:
                np_ = os.path.join(os.path.dirname(p), f"{new.lower()}_{sid}{suf}.pkgb")
                writes[np_] = proj.load(p).clone()
                if os.path.normcase(np_) != os.path.normcase(p):
                    removes += [p, p + ".txt"]
    log = [f"{len(writes)} pacote(s) do personagem renomeado(s)."]
    pkg_rx = re.compile(rf"(?i)(^|[/\\]){re.escape(name)}(_[0-9]{{3,7}}(?:_nc|_c)?(?:\.pkgb)?)$")
    nb = name.lower().encode()
    seen = {os.path.normcase(r) for r in removes}
    refs = 0
    for top in ("packages", "maps"):
        for dp, _, fs in os.walk(gpath(proj, top)):
            for f in fs:
                if not f.lower().endswith(_MAP_EXTS):
                    continue
                p = os.path.join(dp, f)
                if os.path.normcase(p) in seen:
                    continue
                try:
                    raw = read(p)
                    if nb not in raw.lower():
                        continue
                    r = proj.load(p).clone()
                except Exception:
                    continue
                n = 0
                for node in r.walk():
                    for a in node.attrs:
                        k = a[0].lower()
                        if k == "filename" and pkg_rx.search(a[1].replace("\\", "/")):
                            a[1] = pkg_rx.sub(lambda m: m.group(1) + new.lower() + m.group(2), a[1])
                            n += 1
                        elif ((k == "name" and node.name == "character") or k == "character") and a[1].lower() == name.lower():
                            a[1] = new
                            n += 1
                if n:
                    writes[p] = r
                    refs += 1
    if refs:
        log.append(f"{refs} arquivo(s) de mapa/pacote com referência atualizada (.chrb, spawners, pacotes).")
    s.set("name", new)
    for p in removes:
        if os.path.isfile(p):
            proj.backup(p)
            os.remove(p)
            proj._cache.pop(p, None)
    for p, v in writes.items():
        proj.save(p, v)
    book.save(root)
    return [f"Nome interno: {name} → {new}"] + log


# ------------------------------------------------- telas de loading e ícones
def loading_image(path: str):
    """Tela de loading (.igb, .png ou .jpg) como RGBA na orientação de exibição."""
    import numpy as np
    from PIL import Image
    if path.lower().endswith(".igb"):
        return igb.texture_rgba(read(path))
    with Image.open(path) as im:
        return np.asarray(im.convert("RGBA")).copy()


def _loading_template(proj, stats: Node) -> str | None:
    """Um loading .igb que sirva de molde para criar um novo (do próprio personagem, senão qualquer 2048x1024)."""
    for sid in loading_ids(stats):
        p = loading_path(proj, sid)
        if p and p.lower().endswith(".igb"):
            return p
    d = gpath(proj, "textures/loading")
    best = None
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if re.match(r"^[0-9]{3,7}\.igb$", f, re.I):
                try:
                    w, h = igb.texture_size(read(os.path.join(d, f)))
                except Exception:
                    continue
                if (w, h) == (2048, 1024):
                    return os.path.join(d, f)
                best = best or os.path.join(d, f)
    return best


def replace_loading(proj, name: str, skin: str, image) -> str:
    """Troca (ou cria) uma tela de loading do personagem: textures/loading/<número>01..03.igb, no formato do arquivo.
    'skin' é o identificador da tela (ex.: 25502); as telas são do número do personagem, não do traje."""
    book = as_book(proj)
    proj = book.proj
    s = hero(book.root(), name)
    need(s is not None, f"{name} não está no {book.label}.")
    need(skin in loading_ids(s), f"Tela de loading inválida: {skin} (as do personagem são {', '.join(loading_ids(s))}).")
    cur = loading_path(proj, skin)
    if cur and not cur.lower().endswith(".igb"):  # o mod usa PNG/JPG: mantém o tipo e o tamanho
        from PIL import Image, ImageOps
        with Image.open(cur) as im:
            size = im.size
        out = ImageOps.fit(image.convert("RGB"), size, Image.LANCZOS)
        import io
        buf = io.BytesIO()
        out.save(buf, "PNG" if cur.lower().endswith(".png") else "JPEG", quality=95)
        write_file(proj, cur, buf.getvalue())
        return cur
    tpl = cur or _loading_template(proj, s)
    need(tpl, "Não há nenhuma tela de loading .igb no jogo para servir de molde.")
    try:
        data = igb.replace_texture(read(tpl), image, True)
    except igb.IgbError as e:
        raise GalleryError(f"Não consegui gravar a tela de loading: {e}")
    dst = gpath(proj, f"textures/loading/{skin}.igb")
    write_file(proj, dst, data)
    return dst


ICON_CELL = 64


def icon_sheet(proj, stats: Node) -> str | None:
    """Folha de ícones dos poderes (iconfile do powerstyle; o jogo carrega o .igb com esse nome)."""
    ps = stats.get("powerstyle")
    pp = proj.resolve(f"data/powerstyles/{ps}") if ps else None
    if not pp:
        return None
    try:
        icons = proj.load(pp).get("iconfile", "")
    except Exception:
        return None
    if not icons:
        return None
    base = pj.strip_ext(icons.replace("\\", "/"))
    if not base.lower().startswith("textures/"):
        base = "textures/" + base
    for ext in (".igb", ".png", ".dds"):
        if os.path.isfile(gpath(proj, base + ext)):
            return gpath(proj, base + ext)
    return gpath(proj, base + ".igb")


def icon_uses(proj, stats: Node, sheet: str | None) -> dict[int, list[str]]:
    """Qual poder usa cada ícone (talentos com icon/icon_texture e FightMoves do powerstyle com icon)."""
    out: dict[int, list[str]] = {}
    sheet_stem = os.path.splitext(os.path.basename(sheet or ""))[0].lower()

    def same_sheet(n):
        t = n.get("icon_texture", "")
        return not t or os.path.splitext(os.path.basename(t.replace("\\", "/")))[0].lower() == sheet_stem
    c = proj.character(stats.get("name")) if hasattr(proj, "character") else None
    tp = c.talents_path if c is not None else proj.resolve(f"data/talents/{stats.get('name', '').lower()}")
    if tp:
        try:
            for n in proj.load(tp).walk():
                v = n.get("icon")
                if v is not None and v.strip().isdigit() and same_sheet(n):
                    out.setdefault(int(v), []).append("talento " + (n.get("descname") or n.get("name") or "?"))
        except Exception:
            pass
    ps = stats.get("powerstyle")
    pp = proj.resolve(f"data/powerstyles/{ps}") if ps else None
    if pp:
        try:
            for n in proj.load(pp).walk():
                v = n.get("icon")
                if n.name == "FightMove" and v is not None and v.strip().isdigit():
                    out.setdefault(int(v), []).append("move " + (n.get("name") or "?"))
        except Exception:
            pass
    return out


def icon_grid(w: int, h: int) -> tuple[int, int, int]:
    cell = ICON_CELL if w >= ICON_CELL and h >= ICON_CELL else min(w, h)
    return cell, max(1, w // cell), max(1, h // cell)


def banner_cells(cols: int, rows: int) -> list[int]:
    """Células do banner do personagem: a última linha da folha padrão 4x4 (ícones 12 a 15), tratada como uma imagem só."""
    if cols == 4 and rows == 4:
        return list(range((rows - 1) * cols, rows * cols))
    return []


def banner_box(cell: int, cols: int, rows: int) -> tuple[int, int, int, int]:
    return 0, (rows - 1) * cell, cols * cell, rows * cell


def replace_banner(proj, sheet: str, image) -> str:
    """Troca o banner (última linha da folha de ícones) por uma imagem, ajustada a esse tamanho (ex.: 256x64)."""
    from PIL import Image, ImageOps
    need(sheet and os.path.isfile(sheet), "Este personagem não tem folha de ícones no jogo.")
    need(sheet.lower().endswith(".igb"), "A folha de ícones não é .igb.")
    data = read(sheet)
    try:
        cur = Image.fromarray(igb.texture_rgba(data), "RGBA")
    except igb.IgbError as e:
        raise GalleryError(f"Não consegui ler a folha de ícones: {e}")
    cell, cols, rows = icon_grid(*cur.size)
    need(banner_cells(cols, rows), "Esta folha não tem o banner no lugar de sempre (folha 4x4).")
    x0, y0, x1, y1 = banner_box(cell, cols, rows)
    strip = ImageOps.fit(image.convert("RGBA"), (x1 - x0, y1 - y0), Image.LANCZOS)
    new = cur.copy()
    new.paste(strip, (x0, y0))
    try:
        out = igb.replace_texture(data, new, False)
    except igb.IgbError as e:
        raise GalleryError(f"Não consegui gravar a folha de ícones: {e}")
    write_file(proj, sheet, out)
    return sheet


def replace_icon(proj, sheet: str, index: int | None, image, circle: bool = False) -> str:
    """Troca um ícone (index = posição na grade, da esquerda para a direita e de cima para baixo) ou a folha inteira."""
    from PIL import Image, ImageOps
    need(sheet and os.path.isfile(sheet), "Este personagem não tem folha de ícones no jogo.")
    need(sheet.lower().endswith(".igb"), "A folha de ícones não é .igb.")
    data = read(sheet)
    try:
        cur = Image.fromarray(igb.texture_rgba(data), "RGBA")
    except igb.IgbError as e:
        raise GalleryError(f"Não consegui ler a folha de ícones: {e}")
    w, h = cur.size
    if index is None:
        new = ImageOps.fit(image.convert("RGBA"), (w, h), Image.LANCZOS)
    else:
        cell, cols, rows = icon_grid(w, h)
        need(0 <= index < cols * rows, "Ícone fora da folha.")
        y, x = divmod(index, cols)
        tile = ImageOps.fit(image.convert("RGBA"), (cell, cell), Image.LANCZOS)
        if circle:  # os ícones do jogo são redondos: fora do círculo fica transparente
            from PIL import ImageChops, ImageDraw
            big = Image.new("L", (cell * 4, cell * 4), 0)
            ImageDraw.Draw(big).ellipse((2, 2, cell * 4 - 3, cell * 4 - 3), fill=255)
            tile.putalpha(ImageChops.multiply(tile.getchannel("A"), big.resize((cell, cell), Image.LANCZOS)))
        new = cur.copy()
        new.paste(tile, (x * cell, y * cell))
    try:
        out = igb.replace_texture(data, new, False)
    except igb.IgbError as e:
        raise GalleryError(f"Não consegui gravar a folha de ícones: {e}")
    write_file(proj, sheet, out)
    return sheet


# ------------------------------------------------------------ pacote de skins
class SkinCandidate:
    __slots__ = ("name", "skin", "path", "root", "huds", "mannequins")

    def __init__(self, name, skin, path, root):
        self.name, self.skin, self.path, self.root = name, skin, path, root
        self.huds: list[str] = []
        self.mannequins: list[str] = []


def _igb_ref(ref: str, prefix: str) -> str:
    ref = ref.replace("\\", "/")
    if not ref.lower().startswith(prefix):
        ref = prefix + ref
    if not ref.lower().endswith(".igb"):
        ref += ".igb"
    return ref


class SkinPack:
    """Pasta ou .zip com skins (de um ou vários personagens). Só leitura: dele saem apenas a skin escolhida,
    o HUD dela e (se você quiser) o mannequin. Poderes, talentos e herostat do pacote nunca são copiados.
    Mesmas regras de associação do Folv (FeatureSkinPack)."""

    def __init__(self, path: str):
        self.path = path
        self.zip = None
        self.entries: dict[str, str] = {}  # caminho relativo (com /) -> caminho no disco ou nome no zip
        if os.path.isfile(path):
            need(path.lower().endswith(".zip"), "Escolha uma pasta ou um .zip (para .7z/.rar, extraia antes).")
            self.zip = zipfile.ZipFile(path)
            for info in self.zip.infolist():
                nm = info.filename.replace("\\", "/")
                if info.is_dir() or info.flag_bits & 1 or nm.startswith("/") or ".." in nm.split("/"):
                    continue
                self.entries[nm] = info.filename
        else:
            for dp, dn, fn in os.walk(path):
                for f in fn:
                    full = os.path.join(dp, f)
                    self.entries[os.path.relpath(full, path).replace("\\", "/")] = full
        self.lower = {k.lower(): k for k in self.entries}
        self.candidates: list[SkinCandidate] = []
        try:
            self._discover()
        except Exception:
            self.close()
            raise

    def close(self):
        if self.zip:
            self.zip.close()
            self.zip = None

    def size(self, rel):
        if self.zip:
            return self.zip.getinfo(self.entries[rel]).file_size
        return os.path.getsize(self.entries[rel])

    def bytes(self, rel, limit=96 * 1024 * 1024) -> bytes:
        need(self.size(rel) <= limit, f"Arquivo grande demais no pacote: {rel}")
        if self.zip:
            return self.zip.read(self.entries[rel])
        with open(self.entries[rel], "rb") as f:
            return f.read()

    def _find(self, root, rel):
        return self.lower.get((root + rel).lower())

    def _discover(self):
        inspected = 0
        for path in sorted(self.entries, key=str.lower):
            low = path.lower()
            if not low.endswith(".igb"):
                continue
            m = re.match(r"^(?P<root>(?:.*/)?)actors/[^/]+\.igb$", path, re.I)
            if not m and re.search(r"(?:^|/)(?:ui|models|hud|effects|textures|animations)/", low):
                continue
            stem = os.path.splitext(os.path.basename(path))[0]
            sid = stem if re.match(r"^[0-9]{3,7}$", stem) else ""
            if not sid:  # arquivo sem número no nome: só entra se for uma skin numerada por dentro
                if self.size(path) > 64 * 1024 * 1024:
                    continue
                inspected += self.size(path)
                need(inspected <= 256 * 1024 * 1024, "Modelos sem número demais para conferir; escolha um pacote menor.")
                try:
                    sid = igb.skin_identity(self.bytes(path))
                except igb.IgbError:
                    continue
                if not re.match(r"^[0-9]{3,7}$", sid):
                    continue
            root = m.group("root") if m else path[:len(path) - len(os.path.basename(path))]
            self.candidates.append(SkinCandidate(f"Skin {sid}", sid, path, root))
        need(self.candidates, "Nenhuma skin de personagem do PC encontrada (use o pacote com a pasta actors, ou escolha a skin .igb direto).")
        need(len(self.candidates) <= 256, "Skins demais para revisar de uma vez; escolha um pacote menor.")
        # herostat do pacote: só para dar nome ao traje e achar o mannequin (nada dele é copiado)
        defs = []
        for path in self.entries:
            low = path.lower()
            if low.endswith((".txt", ".xml", ".json", ".engb", ".xmlb")) and \
                    ("herostat" in low or low.endswith((".txt", ".xml", ".json"))) and self.size(path) <= 4 * 1024 * 1024:
                fd, tmp = tempfile.mkstemp(suffix=os.path.splitext(low)[1])
                try:
                    with os.fdopen(fd, "wb") as f:
                        f.write(self.bytes(path))
                    for st in pj.read_herostat_snippet(tmp):
                        if st.get("name") and st.get("skin"):
                            defs.append((path, st))
                except Exception:
                    pass
                finally:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
        for c in self.candidates:
            matches = [(p, st) for p, st in defs if p.lower().startswith(c.root.lower()) and any(x[1] == c.skin for x in costumes(st))]
            names = {x[2] for _, st in matches for x in costumes(st) if x[1] == c.skin and x[2].strip()}
            if len(names) == 1:
                c.name = names.pop()
            huds = []
            pk_dir = (c.root + "packages/generated/characters/").lower()
            for path in self.entries:
                if path.lower().startswith(pk_dir) and re.search(r"_" + re.escape(c.skin) + r"(?:_nc|_c)?\.pkgb$", path, re.I) \
                        and self.size(path) <= 4 * 1024 * 1024:
                    try:
                        tree = xmlb.read_binary(self.bytes(path))
                    except Exception:
                        continue
                    for n in tree.walk():
                        ref = n.get("filename", "").replace("\\", "/")
                        if n.name == "model" and re.match(r"^(?:hud/)?hud_head_[^/]+(?:\.igb)?$", ref, re.I):
                            huds.append(_igb_ref(ref, "hud/"))
            for ref in (huds or [f"hud/hud_head_{c.skin}.igb"]):
                f = self._find(c.root, ref)
                if f and f not in c.huds:
                    c.huds.append(f)
            # mannequin: o do herostat do pacote, senão <número>01 (um por personagem), senão um com o número da skin
            refs = [st.get("mannequin") or mannequin_id(st.get("skin", "")) for _, st in matches]
            refs += [mannequin_id(c.skin), c.skin]
            for mq in refs:
                if mq:
                    f = self._find(c.root, _igb_ref(mq, "ui/models/mannequin/"))
                    if f and f not in c.mannequins:
                        c.mannequins.append(f)


# --------------------------------------------------- partes e texturas da skin
def _costume_skin(proj, name: str, index: int) -> str:
    book = as_book(proj)
    proj = book.proj
    s = hero(book.root(), name)
    need(s is not None, f"{name} não está no {book.label}.")
    c = next((c for c in costumes(s) if c[0] == index), None)
    need(c is not None, "Traje inexistente.")
    p = skin_path(proj, c[1])
    need(os.path.isfile(p), f"Skin não encontrada: actors/{c[1]}.igb")
    return p


def remove_skin_parts(proj, name: str, index: int, parts) -> str:
    """Exclui partes da skin do traje (só a malha delas; com backup)."""
    book = as_book(proj)
    proj = book.proj
    p = _costume_skin(book, name, index)
    try:
        out = igb.remove_parts(read(p), parts)
    except igb.IgbError as e:
        raise GalleryError(str(e))
    write_file(proj, p, out)
    return p


def replace_skin_texture(proj, name: str, index: int, tex: int, image) -> str:
    """Troca uma textura embutida na skin do traje (mesmo tamanho/formato, mipmaps refeitos; com backup)."""
    book = as_book(proj)
    proj = book.proj
    p = _costume_skin(book, name, index)
    try:
        out = igb.replace_skin_texture(read(p), tex, image)
    except igb.IgbError as e:
        raise GalleryError(f"Não consegui gravar a textura: {e}")
    write_file(proj, p, out)
    return p


# --------------------------------------------------------------- guarda-roupa
def wardrobe(name: str) -> list[dict]:
    d = os.path.join(WARDROBE_DIR, name.lower())
    out = []
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            if f.endswith(".json"):
                try:
                    with open(os.path.join(d, f), encoding="utf-8") as fh:
                        e = json.load(fh)
                    e["_file"] = os.path.join(d, f)
                    out.append(e)
                except Exception:
                    pass
    return out


def remove_costume(proj, name: str, index: int) -> dict:
    """Tira o traje do herostat (o 1º não pode sair) e guarda no guarda-roupa. Os arquivos ficam no lugar
    e também são copiados para o guarda-roupa, para poder voltar mesmo se forem apagados."""
    book = as_book(proj)
    proj = book.proj
    need(book.writable, book.why_readonly())
    need(index != 1, "O traje principal não pode ir para o guarda-roupa (troque a skin dele em vez disso).")
    root = book.root()
    s = hero(root, name)
    need(s is not None, f"{name} não está no {book.label}.")
    c = next((c for c in costumes(s) if c[0] == index), None)
    need(c is not None, "Traje inexistente.")
    sid = c[1]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    d = os.path.join(WARDROBE_DIR, name.lower(), f"{sid}_{stamp}")
    files = {}
    for p in [skin_path(proj, sid), hud_path(proj, name, sid)] + package_paths(proj, name, sid):
        if os.path.isfile(p):
            rel = proj.rel(p)
            dst = os.path.join(d, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(p, dst)
            files[rel] = digest(read(p))
    entry = {"name": c[2] or f"Alternativo {index}", "skin": sid, "index": index, "hero": name, "when": stamp,
             "files": files, "folder": os.path.basename(d)}
    os.makedirs(os.path.dirname(d), exist_ok=True)
    with open(d + ".json", "w", encoding="utf-8") as fh:
        json.dump(entry, fh, ensure_ascii=False, indent=1)
    for k in (f"skin_{index:02d}", f"skin_{index:02d}_name"):
        s.attrs = [a for a in s.attrs if a[0].lower() != k]
    book.save(root)
    return entry


def restore_costume(proj, name: str, entry: dict) -> int:
    """Devolve um traje do guarda-roupa para um lugar livre (2 a 6). Recoloca arquivos que tenham sumido."""
    book = as_book(proj)
    proj = book.proj
    need(book.writable, book.why_readonly())
    root = book.root()
    s = hero(root, name)
    need(s is not None, f"{name} não está no {book.label}.")
    sid = entry["skin"]
    need(sid[:-2] == s.get("skin", "")[:-2], "O número dessa skin não é da faixa atual do personagem.")
    need(all(c[1] != sid for c in costumes(s)), "Esse traje já está no personagem.")
    idx = entry.get("index", 0)
    if not (2 <= idx <= 6) or s.get(f"skin_{idx:02d}"):
        idx = next_costume_index(s)
    need(idx > 0, "O personagem já tem 6 trajes; tire um antes.")
    base = os.path.join(os.path.dirname(entry["_file"]), entry["folder"])
    for rel in entry.get("files", {}):
        dst = gpath(proj, rel)
        if not os.path.isfile(dst):
            src = os.path.join(base, *rel.split("/"))
            if os.path.isfile(src):
                write_file(proj, dst, read(src))
    s.set(f"skin_{idx:02d}", sid[-2:])
    s.set(f"skin_{idx:02d}_name", entry.get("name", ""))
    book.save(root)
    os.replace(entry["_file"], entry["_file"] + ".usado")
    return idx


# ================================================================== roster
def stage_pads(proj) -> list[int]:
    p = proj.resolve("ui/menus/team_back", (".xmlb", ".engb"))
    if not p:
        return []
    pads = set()
    for n in proj.load(p).walk():
        m = re.match(r"^pad(\d+)_model$", n.get("name") or "", re.I)
        if m and int(m.group(1)) > 0:
            pads.add(int(m.group(1)))
    return sorted(pads)


class Slot:
    __slots__ = ("number", "pad", "hero")

    def __init__(self, number, pad, hero_=None):
        self.number, self.pad, self.hero = number, pad, hero_

    @property
    def name(self):
        return self.hero.get("charactername", self.hero.get("name")) if self.hero is not None else "Vazio"


def slots(proj, root: Node | None = None) -> tuple[list[Slot], list[Node]]:
    """Lugares do palco (na ordem do seletor) e os heróis do herostat que estão fora deles (posição 0 ou inexistente)."""
    root = root or herostat(proj)
    stage = stage_pads(proj)
    order = [p for p in PAD_ORDER if p in stage] + [p for p in stage if p not in PAD_ORDER]
    by_pad: dict[int, Node] = {}
    off = []
    for h in heroes(root):
        try:
            pad = int(h.get("menulocation") or 0)
        except ValueError:
            pad = 0
        if pad in order and pad not in by_pad:
            by_pad[pad] = h
        else:
            off.append(h)
    return [Slot(i + 1, p, by_pad.get(p)) for i, p in enumerate(order)], off


def move(proj, name: str, pad: int) -> str | None:
    """Põe o personagem no pad; se tiver alguém lá, os dois trocam de lugar. Devolve quem trocou."""
    root = herostat(proj)
    s = hero(root, name)
    need(s is not None, f"{name} não está no herostat.")
    other = next((h for h in heroes(root) if h is not s and h.get("menulocation") == str(pad)), None)
    if other is not None:
        other.set("menulocation", s.get("menulocation") or "0")
    s.set("menulocation", str(pad))
    save_herostat(proj, root)
    return other.get("name") if other is not None else None


def charinfo_path(proj) -> str | None:
    return proj.resolve("data/charinfo", (".xmlb", ".engb"))


def starter_modes(proj, name: str) -> str:
    p = charinfo_path(proj)
    if not p:
        return ""
    for h in proj.load(p).children:
        if h.name == "hero" and (h.get("name") or "").lower() == name.lower() and not h.get("platform"):
            return h.get("start_game", "")
    return ""


def _modes(v: str) -> list[str]:
    return [m for m in re.split(r"[,\s]+", v or "") if m]


def bench(proj) -> list[Node]:
    """Personagens guardados fora do herostat (pasta herostat_guardados, a mesma do editor de herostat)."""
    have = {h.get("name", "").lower() for h in heroes(herostat(proj))} if proj.herostat_path else set()
    out = []
    if os.path.isdir(BENCH_DIR):
        for f in sorted(os.listdir(BENCH_DIR)):
            if f.lower().endswith(".txt"):
                for s in pj.read_herostat_snippet(os.path.join(BENCH_DIR, f)):
                    if s.get("name", "").lower() not in have:
                        out.append(s)
    return out


def _stash(s: Node):
    """Guarda o bloco fora do jogo; a versão anterior guardada vai para herostat_guardados/historico (nada é apagado)."""
    pj.reserve_stats(s, store=BENCH_DIR)


def send_to_bench(proj, name: str, new_starter: str | None = None):
    """Tira do herostat e guarda no banco. Se ele for do time inicial, o papel passa para new_starter (charinfo)."""
    modes = starter_modes(proj, name)
    root = herostat(proj)
    s = hero(root, name)
    need(s is not None, f"{name} não está no herostat.")
    if _modes(modes):
        need(new_starter and hero(root, new_starter) is not None,
             f"{name} faz parte do time inicial ({modes}). Escolha quem assume o lugar dele.")
        p = charinfo_path(proj)
        ci = proj.load(p).clone()
        rows = [h for h in ci.children if h.name == "hero" and not h.get("platform")]
        out = next(h for h in rows if (h.get("name") or "").lower() == name.lower())
        inn = next((h for h in rows if (h.get("name") or "").lower() == new_starter.lower()), None)
        if inn is None:
            inn = Node("hero", [["name", new_starter]])
            ci.children.insert(ci.children.index(out), inn)
        for key in ("start_game", "unlocked"):
            cur = _modes(inn.get(key, ""))
            for m in _modes(modes):
                if m.lower() not in (x.lower() for x in cur):
                    cur.append(m)
            inn.set(key, ",".join(cur))
        out.attrs = [a for a in out.attrs if a[0].lower() != "start_game"]
        proj.save(p, ci)
    _stash(s)
    root.children.remove(s)
    save_herostat(proj, root)


def place_from_bench(proj, stats: Node, pad: int) -> str | None:
    """Volta um personagem do banco para o pad (quem estiver lá vai para o banco)."""
    root = herostat(proj)
    need(hero(root, stats.get("name")) is None, f"{stats.get('name')} já está no herostat.")
    other = next((h for h in heroes(root) if h.get("menulocation") == str(pad)), None)
    s = stats.clone()
    s.set("menulocation", str(pad))
    if other is not None:
        need(not _modes(starter_modes(proj, other.get("name"))),
             f"{other.get('name')} é do time inicial; tire-o com 'Mandar para o banco' antes.")
        _stash(other)
        root.children[root.children.index(other)] = s
    else:
        team = next((i for i, h in enumerate(root.children) if (h.get("name") or "").lower() == "team_character"), len(root.children))
        root.children.insert(team, s)
    save_herostat(proj, root)
    return other.get("name") if other is not None else None


# ============================================================ retrato do roster
def portrait(proj, stats: Node, size=(144, 118)):
    """Recorte do HUD do 1º traje como aparece no cartão (numpy RGBA) ou None."""
    cs = costumes(stats)
    if not cs:
        return None
    data = read(hud_path(proj, stats.get("name"), cs[0][1]), 32 * 1024 * 1024)
    if data is None:
        return None
    try:
        return igb.card_crop(igb.hud_portrait(data), *size)
    except Exception:
        return None


# =================================================================== instalar
ASSET_ROOTS = {"actors", "hud", "models", "effects", "textures", "texs", "sounds", "animations", "motionpaths"}
DATA_ROOTS = ("data/powerstyles/", "data/talents/", "data/fightstyles/", "data/entities/", "packages/generated/characters/",
              "packages/generated/entities/", "ui/models/mannequin/", "textures/", "effects/", "hud/")
ASSET_EXTS = {".igb", ".engb", ".xmlb", ".pkgb", ".zss", ".zsm", ".dds", ".wav", ".fb", ".anm"}


def is_asset(rel: str, name: str) -> bool:
    """Mesmo filtro do Folv: só arquivos de personagem; nada de herostat, charinfo, common.igb ou bancos de voz gerais."""
    rel = rel.replace("\\", "/")
    parts = rel.split("/")
    if len(parts) < 2:
        return False
    low = rel.lower()
    ext = os.path.splitext(low)[1]
    if ext == ".py":
        return low.startswith(f"scripts/{name.lower()}/")
    if ext not in ASSET_EXTS:
        return False
    if low in ("actors/common.igb", "actors/team_character.igb"):
        return False
    if re.search(r"(^|/)(x_voice|voice|common)\.(zss|zsm)$", low):
        return False
    if re.search(r"herostat|charinfo|npcstat", os.path.basename(low)):
        return False
    return parts[0].lower() in ASSET_ROOTS or any(low.startswith(r) for r in DATA_ROOTS)


class Source:
    """Pasta ou .zip de um mod de personagem, aberto como LooseProject (zip é extraído numa pasta temporária)."""

    def __init__(self, path: str):
        self.path = path
        self.tmp = None
        folder = path
        if os.path.isfile(path):
            need(path.lower().endswith(".zip"), "Escolha uma pasta ou um arquivo .zip (para .7z/.rar, extraia antes).")
            self.tmp = tempfile.mkdtemp(prefix="muastudio_instalar_")
            with zipfile.ZipFile(path) as z:
                total = 0
                for info in z.infolist():
                    nm = info.filename.replace("\\", "/")
                    need(not nm.startswith("/") and ".." not in nm.split("/"), f"Caminho perigoso dentro do zip: {nm}")
                    need(not info.flag_bits & 1, "O zip tem senha.")
                    total += info.file_size
                    need(total <= 1536 * 1024 * 1024 and info.file_size <= 256 * 1024 * 1024, "O zip é grande demais.")
                z.extractall(self.tmp)
            folder = self.tmp
        self.loose = pj.LooseProject(folder)
        self.root = self.loose.root

    def close(self):
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)
            self.tmp = None

    def characters(self):
        return [c for c in self.loose.characters if c.stats.get("powerstyle") and c.stats.get("skin")]

    def files(self, name: str) -> list[str]:
        out = []
        for dp, dn, fn in os.walk(self.root):
            for f in fn:
                rel = os.path.relpath(os.path.join(dp, f), self.root).replace("\\", "/")
                if is_asset(rel, name):
                    out.append(rel)
        return sorted(out, key=str.lower)


class CharSource:
    """Personagem de outra pasta já carregada (outro jogo / avulso) como origem da instalação.

    Os arquivos vêm de ops.bring_files_plan (segue as referências: skins, HUD, pacotes, powerstyle, talentos, efeitos,
    models, sons). Arquivos COMUNS do jogo (textures/, models/...) que já existem diferentes no destino ficam de fora:
    trocar esses mexeria em outros personagens."""

    def __init__(self, char, dst_proj):
        import ops
        self.char = char
        self.loose = char.proj
        self.root = char.proj.root
        self.path = char.proj.root
        bp = ops.bring_files_plan(char, dst_proj)
        self.list = sorted(set(bp.new) | set(bp.same) | {r for r, _ in bp.owned_diff}, key=str.lower)
        self.kept_shared = list(bp.shared_diff)
        self.missing = list(bp.missing)

    def characters(self):
        return [self.char]

    def files(self, name: str) -> list[str]:
        return list(self.list) if name.lower() == self.char.name.lower() else []

    def close(self):
        pass


class InstallPlan:
    def __init__(self):
        self.new: list[str] = []
        self.overwrite: list[str] = []
        self.same: list[str] = []
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.replacing: str | None = None   # nome de quem sai do pad
        self.updating = False               # personagem já estava no herostat


def plan_install(proj, src: Source, char, pad: int) -> InstallPlan:
    plan = InstallPlan()
    st = char.stats
    name = st.get("name", "")
    if not NAME_RE.match(name):
        plan.errors.append(f"Nome interno inválido: {name!r}")
    cs = costumes(st)
    if not cs:
        plan.errors.append("O herostat do personagem não tem um número de skin válido.")
    root = herostat(proj)
    cur = hero(root, name)
    plan.updating = cur is not None
    other = next((h for h in heroes(root) if h.get("menulocation") == str(pad) and h is not cur), None)
    if other is not None:
        plan.replacing = other.get("name")
        if _modes(starter_modes(proj, other.get("name"))):
            plan.errors.append(f"{other.get('name')} (no lugar escolhido) é do time inicial; escolha outro lugar ou tire-o antes.")
    files = src.files(name)
    owners = used_skins(proj, except_name=name)
    touched_other = set()
    for rel in files:
        dst = gpath(proj, rel)
        if not os.path.isfile(dst):
            plan.new.append(rel)
            continue
        if digest(read(os.path.join(src.root, *rel.split("/")))) == digest(read(dst)):
            plan.same.append(rel)
            continue
        plan.overwrite.append(rel)
        m = re.match(r"^(?:actors/|hud/hud_head_)([0-9]{3,7})\.igb$", rel, re.I)
        if m and m.group(1) in owners:
            touched_other.update(owners[m.group(1)])
    have = set(f.lower() for f in files)

    def has(rel):
        return rel.lower() in have or os.path.isfile(gpath(proj, rel))
    for _, sid, _ in cs:
        if not has(f"actors/{sid}.igb"):
            (plan.errors if sid == cs[0][1] else plan.warnings).append(f"Falta a skin actors/{sid}.igb.")
        if not has(f"hud/hud_head_{sid}.igb") and not _hud_refs(src.loose, name, sid):
            plan.warnings.append(f"Falta o HUD hud/hud_head_{sid}.igb (o retrato fica vazio).")
        if not has(f"packages/generated/characters/{name}_{sid}.pkgb"):
            plan.warnings.append(f"Falta o pacote packages/generated/characters/{name}_{sid}.pkgb (confira as instruções do autor).")
    ps = st.get("powerstyle", "")
    if ps and not (has(f"data/powerstyles/{ps}.engb") or has(f"data/powerstyles/{ps}.xmlb")):
        plan.errors.append(f"Falta o powerstyle data/powerstyles/{ps} (instale o personagem completo).")
    clash = sorted({who for sid in (c[1] for c in cs) for who in owners.get(sid, [])})
    if clash:
        plan.warnings.append("Número de skin igual ao de: " + ", ".join(clash)
                             + ". Os dois vão usar os mesmos arquivos de skin/HUD; troque o número de um deles se não for de propósito.")
    if touched_other:
        plan.warnings.append("Arquivos de outros personagens serão substituídos: " + ", ".join(sorted(touched_other)))
    if not files:
        plan.errors.append("Nenhum arquivo de personagem encontrado na pasta (actors, data, packages...).")
    return plan


def install(proj, src: Source, char, pad: int, plan: InstallPlan) -> int:
    need(not plan.errors, "Corrija os erros antes de instalar.")
    name = char.stats.get("name")
    n = 0
    for rel in plan.new + plan.overwrite:
        write_file(proj, gpath(proj, rel), read(os.path.join(src.root, *rel.split("/"))))
        n += 1
    root = herostat(proj)
    new = char.stats.clone()
    new.set("menulocation", str(pad))
    cur = hero(root, name)
    other = next((h for h in heroes(root) if h.get("menulocation") == str(pad) and h is not cur), None)
    if cur is not None:
        _stash(cur)  # instalando por cima dele mesmo: a versão que estava no jogo fica guardada
        if other is not None:
            other.set("menulocation", cur.get("menulocation") or "0")
        root.children[root.children.index(cur)] = new
    elif other is not None:
        _stash(other)
        root.children[root.children.index(other)] = new
    else:
        team = next((i for i, h in enumerate(root.children) if (h.get("name") or "").lower() == "team_character"), len(root.children))
        root.children.insert(team, new)
    save_herostat(proj, root)
    return n


# ================================================================ verificação
class Row:
    __slots__ = ("state", "area", "title", "detail", "path")

    def __init__(self, state, area, title, detail="", path=None):
        self.state, self.area, self.title, self.detail, self.path = state, area, title, detail, path


ATTENTION, REVIEW, GOOD, INFO = "atenção", "revisar", "ok", "info"


def features(proj, stats: Node) -> list[dict]:
    """Arquivos que o personagem usa (como o 'Character Features' do Folv): categoria, rótulo, caminho, existe, obrigatório."""
    rows: dict[str, dict] = {}
    name = stats.get("name", "")

    def add(cat, label, rel, ref, required, exts=None):
        rel = rel.replace("\\", "/").lstrip("/")
        cands = [rel] if not exts else [pj.strip_ext(rel) + e for e in exts]
        found = next((c for c in cands if os.path.isfile(gpath(proj, c))), cands[0])
        key = found.lower()
        if key in rows:
            rows[key]["required"] |= required
            if ref not in rows[key]["ref"]:
                rows[key]["ref"] += "; " + ref
            return rows[key]
        r = {"cat": cat, "label": label, "rel": found, "path": gpath(proj, found), "exists": os.path.isfile(gpath(proj, found)),
             "required": required, "ref": ref}
        rows[key] = r
        return r

    def rooted(v, prefix):
        v = v.replace("\\", "/").strip()
        if not re.match(r"^(actors|hud|models|textures|ui|data|effects|packages)/", v, re.I) and not v.lower().startswith(prefix):
            v = prefix + v
        return v
    for i, sid, nm in costumes(stats):
        lab = costume_label((i, sid, nm))
        add("Skins", lab, f"actors/{sid}.igb", f"herostat traje {i}", True)
        add("Retratos", "HUD - " + lab, proj.rel(hud_path(proj, name, sid)), f"HUD do traje {i} (pelo pacote)", False)
        lp = loading_path(proj, sid)
        if lp:
            add("Retratos", "Tela de loading - " + lab, proj.rel(lp), "loading pelo número da skin", False)
        for suf in ("", "_nc"):
            add("Arquivos", f"Pacote{' fora de combate' if suf else ''} - {lab}",
                f"packages/generated/characters/{name}_{sid}{suf}.pkgb", "pacote pelo nome e número", not suf)
    mp = mannequin_path(proj, stats)
    if mp:
        add("Modelos", "Mannequin (tela de seleção)", proj.rel(mp), "herostat mannequin" if stats.get("mannequin") else
            "um por personagem: número + 01", False)
    for b in stats.walk():
        if b.name.lower() == "bolton" and b.get("model"):
            add("Modelos", "Acessório - " + os.path.basename(b.get("model")), rooted(b.get("model"), "models/"),
                f"BoltOn em {b.get('bolt', '?')}", True, (".igb",))
    ps = stats.get("powerstyle")
    if ps:
        add("Arquivos", "Powerstyle", f"data/powerstyles/{ps}", "herostat powerstyle", True, (".engb", ".xmlb"))
    an = stats.get("characteranims")
    if an:
        add("Arquivos", "Animações", rooted(an, "actors/"), "herostat characteranims", True, (".igb",))
    talents = False
    for _, sid, _ in costumes(stats):
        p = gpath(proj, f"packages/generated/characters/{name}_{sid}.pkgb")
        if not os.path.isfile(p):
            continue
        try:
            pk = proj.load(p)
        except Exception:
            continue
        ref = "pacote " + os.path.basename(p)
        for e in pk.children:
            fn = e.get("filename", "")
            if not fn:
                continue
            t = e.name.lower()
            if t == "xml_talents":
                talents = True
                add("Arquivos", "Talentos - " + os.path.basename(fn), rooted(fn, "data/talents/"), ref, True, (".engb", ".xmlb"))
            elif t == "model":
                hud = fn.replace("\\", "/").lower().startswith(("hud/", "hud_head"))
                add("Retratos" if hud else "Modelos", ("HUD - " if hud else "Modelo - ") + os.path.basename(fn),
                    rooted(fn, "hud/" if hud else "models/"), ref, True, (".igb",))
            elif t == "texture":
                add("Arquivos", "Textura - " + os.path.basename(fn), rooted(fn, "textures/"), ref, False, (".igb", ".png", ".dds"))
            elif t == "actorskin":
                add("Skins", "Skin do pacote - " + fn, rooted(fn, "actors/"), ref, True, (".igb",))
            elif t == "actoranimdb":
                add("Arquivos", "Animações - " + fn, rooted(fn, "actors/"), ref, False, (".igb",))
            elif t == "fightstyle":
                pref = "data/powerstyles/" if fn.lower().startswith("data/powerstyles/") else "data/fightstyles/"
                add("Arquivos", "Moves - " + os.path.basename(fn), rooted(fn, pref), ref, False, (".engb", ".xmlb"))
            elif t == "effect":
                add("Efeitos", "Efeito - " + fn, rooted(fn, "effects/"), ref, False, (".xmlb", ".engb"))
            elif t == "xml" and fn.replace("\\", "/").lower().startswith("data/"):
                add("Arquivos", "Dados - " + os.path.basename(fn), fn, ref, False, (".engb", ".xmlb"))
    if not talents:
        add("Arquivos", "Talentos (pelo nome)", f"data/talents/{name.lower()}", "procura pelo nome interno", False, (".engb", ".xmlb"))
    if ps:
        pp = proj.resolve(f"data/powerstyles/{ps}")
        if pp:
            try:
                tree = proj.load(pp)
                icons = tree.get("iconfile", "")
                if icons:
                    add("Retratos", "Ícones dos poderes", rooted(icons, "textures/"), "iconfile do powerstyle", True, (".igb", ".png", ".dds"))
            except Exception:
                pass
    order = {"Skins": 0, "Retratos": 1, "Modelos": 2, "Arquivos": 3, "Efeitos": 4}
    return sorted(rows.values(), key=lambda r: (order.get(r["cat"], 9), r["label"].lower()))


def check(proj, stats: Node) -> list[Row]:
    """proj pode ser o Project (herostat do jogo) ou a ficha (Book) de qualquer categoria."""
    """Verificação só de arquivos e referências (não roda o jogo)."""
    name = stats.get("name", "")
    out = [Row(INFO, "Escopo", "Só arquivos e referências",
               "Confere o herostat e os arquivos que o jogo vai carregar. Não prova animação, combate nem save.")]
    ok = bool(NAME_RE.match(name)) and name.lower() not in RESERVED and bool(costumes(stats))
    out.append(Row(GOOD if ok else ATTENTION, "Definição", "Herostat legível" if ok else "Herostat precisa de atenção",
                   f"Nome interno: {name}\nPosição no menu: {stats.get('menulocation', '-')}" if ok else
                   "Precisa de nome interno válido e número de skin (3 a 7 dígitos)."))
    book = as_book(proj)
    proj = book.proj
    root = book.root()
    n = sum(1 for h in root.children if (h.get("name") or "").lower() == name.lower())
    out.append(Row(GOOD if n == 1 else ATTENTION, "Identidade", "Nome interno único" if n == 1 else "Nome interno repetido",
                   f"{n} definição(ões) com o nome '{name}' no herostat."))
    owners = used_skins(proj, except_name=name)
    shared = sorted({w for _, sid, _ in costumes(stats) for w in owners.get(sid, [])})
    out.append(Row(GOOD if not shared else REVIEW, "Identidade",
                   "Nenhum número de skin repetido" if not shared else "Número de skin usado por outro personagem",
                   "Conferidos herostat, banco e npcstat." if not shared else
                   "Eles leem os mesmos arquivos de skin/HUD (pode ser de propósito):\n" + "\n".join(shared)))
    pads = stage_pads(proj)
    loc = stats.get("menulocation") or "0"
    if loc != "0" and pads and int(loc) not in pads:
        out.append(Row(REVIEW, "Roster", "Posição fora do palco", f"menulocation {loc} não existe no team_back (ele não aparece no menu)."))
    for f in ("powerstyle", "characteranims"):
        if not stats.get(f):
            out.append(Row(REVIEW, "Definição", f"Sem {f}", "O campo não está no herostat; confira o setup do autor."))
    budget = 64 * 1024 * 1024
    for r in features(proj, stats):
        detail = f"{r['ref']}\nArquivo: {r['rel']}"
        if not r["exists"]:
            out.append(Row(ATTENTION if r["required"] else REVIEW, r["cat"], r["label"] + " - não encontrado",
                           detail + ("\nArquivo obrigatório que não está na pasta do jogo." if r["required"] else
                                     "\nOpcional/deduzido: pode não ser usado ou ter outro nome."), None))
            continue
        ext = os.path.splitext(r["rel"])[1].lower()
        if ext in (".engb", ".xmlb", ".pkgb") and budget > 0:
            try:
                budget -= os.path.getsize(r["path"])
                xmlb.load_file(r["path"])
                out.append(Row(GOOD, r["cat"], r["label"] + " - legível", detail, r["path"]))
            except Exception as e:
                out.append(Row(REVIEW, r["cat"], r["label"] + " - não consegui ler", f"{detail}\n{e}", r["path"]))
        elif ext == ".igb" and r["cat"] in ("Skins", "Retratos", "Modelos") and budget > 0:
            try:
                data = read(r["path"])
                budget -= len(data)
                if r["cat"] == "Retratos":
                    igb.hud_portrait(data)
                else:
                    igb.load_model(data)
                out.append(Row(GOOD, r["cat"], r["label"] + " - abre", detail, r["path"]))
            except Exception as e:
                out.append(Row(REVIEW, r["cat"], r["label"] + " - a prévia não abriu", f"{detail}\n{e}\n(Não prova erro no jogo.)", r["path"]))
        else:
            out.append(Row(GOOD, r["cat"], r["label"] + " - encontrado", detail, r["path"]))
    out.append(Row(INFO, "Som", "Sons não conferidos", "Use o Editor de áudio para ver o banco de sons do personagem."))
    return out


# ------------------------------------------------------------- animações
def anim_sets(proj, name: str) -> list[str]:
    """Conjuntos de animação do personagem (actors/<set>.igb): o do herostat, depois os dos pacotes."""
    book = as_book(proj)
    proj = book.proj
    c = book.character(name)
    if c is None:
        return []
    names = [c.anims] if c.anims else []
    try:
        for v in c.package_entries("actoranimdb"):
            if v.lower() not in [n.lower() for n in names]:
                names.append(v)
    except Exception:
        pass
    out = []
    for n in names:
        p = gpath(proj, f"actors/{n.replace(chr(92), '/').split('/')[-1]}.igb")
        if os.path.isfile(p):
            out.append(p)
    return out


def anim_labels(proj, name: str) -> dict[str, str]:
    """animação -> descrição (ex.: power_3 -> 'Water Vortex (power3)'), pelo animenum dos FightMoves do powerstyle."""
    book = as_book(proj)
    proj = book.proj
    c = book.character(name)
    if c is None or not c.powerstyle_path:
        return {}
    enums = {}
    sp = proj.resolve("data/shared_anims")
    if sp:
        try:
            for n in proj.load(sp).walk():
                for k, v in n.attrs:
                    if k.lower().startswith("ea_"):
                        enums[k.lower()] = v.strip().lower()
        except Exception:
            pass
    talents = []
    try:
        talents = [(mv.lower(), desc or tn) for tn, desc, mv in c.powers() if mv]
    except Exception:
        pass
    out: dict[str, list[str]] = {}
    try:
        for fm in proj.load(c.powerstyle_path).walk():
            if fm.name != "FightMove":
                continue
            en = (fm.get("animenum") or "").strip().lower()
            an = enums.get(en) or (en[3:] if en.startswith("ea_") else en)
            if not an:
                continue
            mv = (fm.get("name") or "").lower()
            desc = next((d for p, d in sorted(talents, key=lambda x: -len(x[0])) if mv == p or (mv.startswith(p) and not mv[len(p):len(p) + 1].isdigit())), "")
            lab = f"{desc} ({mv})" if desc else mv
            if lab not in out.setdefault(an, []):
                out[an].append(lab)
    except Exception:
        pass
    return {k: ", ".join(v[:3]) for k, v in out.items()}



# --------------------------------------------------------- texturas de qualquer IGB
def replace_igb_texture(proj, path: str, tex: int, image) -> str:
    """Troca a textura 'tex' de qualquer .igb (acessório, model, mannequin, efeito...). Dentro de uma pasta conhecida
    vai com backup dos Backups do MUA Studio; fora dela guarda uma cópia .bak ao lado na primeira vez."""
    data = read(path)
    need(data is not None, f"Arquivo não encontrado: {path}")
    flip = igb.stored_upside_down(data, path)
    try:
        out = igb.replace_skin_texture(data, tex, image, flip=flip)
    except igb.IgbError as e:
        raise GalleryError(f"Não consegui gravar a textura: {e}")
    if proj is not None and proj.owns(path):
        write_file(proj, path, out)
    else:
        if not os.path.exists(path + ".bak"):
            shutil.copy2(path, path + ".bak")
        with open(path + ".tmp~", "wb") as f:
            f.write(out)
        os.replace(path + ".tmp~", path)
    return path


def models_of(proj, stats) -> list[dict]:
    """Modelos ligados ao personagem que têm textura editável: mannequin, acessórios (BoltOn), models dos pacotes e do powerstyle."""
    out = []
    for r in features(proj, stats):
        if r["rel"].lower().endswith(".igb") and r["cat"] in ("Modelos",):
            out.append(r)
    return out


# ============================================================ boltons (armas/acessórios) do personagem
def boltons(book, name: str) -> list[dict]:
    """Acessórios que o personagem prende em ossos: os fixos do herostat (bloco bolton) e os dos golpes/eventos do
    powerstyle (inherit = bolton, bolt = osso, model = models/...). [{model, path, bone, where}] sem repetir."""
    from . import moves
    book = as_book(book)
    proj = book.proj
    out, seen = [], set()

    def add(model, bone, where):
        model = (model or "").strip().replace("\\", "/")
        if model.lower().endswith(".igb"):
            model = model[:-4]
        bone = (bone or "").strip()
        if not model or not bone:
            return
        key = (model.lower(), bone.lower())
        p = proj.resolve(model, (".igb",))
        if key in seen:
            for x in out:
                if (x["model"].lower(), x["bone"].lower()) == key and where not in x["where"]:
                    x["where"].append(where)
            return
        seen.add(key)
        out.append({"model": model, "path": p, "bone": bone, "where": [where]})
    stats = hero(book.root(), name)
    if stats is not None:
        for b in stats.walk():
            if b.name.lower() == "bolton" and b.get("model"):
                add(b.get("model"), b.get("bolt") or b.get("bone"), "herostat (fixo)")
    ch = book.character(name)
    if ch is not None and getattr(ch, "powerstyle_path", None):
        try:
            lib = moves.MoveLib.load(proj, ch, {})
        except Exception:  # noqa: BLE001
            lib = None
        if lib is not None:
            nodes = list(lib.ps.walk()) if hasattr(lib, "ps") else []
            if not nodes:
                try:
                    nodes = list(proj.load(ch.powerstyle_path).walk())
                except Exception:  # noqa: BLE001
                    nodes = []
            owner = {}
            for n in nodes:
                for c in n.children:
                    owner[id(c)] = n
            for n in nodes:
                if n.name not in ("event", "trigger"):
                    continue
                a = lib.resolve(n)
                if a.get("removebolton", "").lower() == "true" or not a.get("model"):
                    continue
                if not (a.get("bolt") and ("bolton" in (n.get("inherit") or "").lower() or a.get("boltslot") or n.name == "event")):
                    continue
                par = owner.get(id(n))
                where = (f"golpe {par.get('name')}" if par is not None and par.name.lower() == "fightmove"
                         else f"evento {n.get('name') or '?'}")
                add(a.get("model"), a.get("bolt"), where)
    return out
