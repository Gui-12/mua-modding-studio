"""Catálogo de poderes: mapeia todos os talentos com poder (e o powerstyle de cada um) de uma pasta de jogo,
normalmente o MUA original, para buscar por nome, descrição, tipo, tier e personagem.

O resultado fica em cache (creator/cache/*.json) e só é refeito quando talentos, powerstyles ou herostat mudam.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, asdict

import ops
from project import Project, Character

from . import powers as P

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(HERE, "cache")
CACHE_VERSION = 3
DEFAULT_BASE = r"D:\Program Files\Activision\Marvel"

# níveis de liberação do jogo original -> tier
POWER_TIERS = {1: 1, 5: 2, 10: 3, 17: 4, 20: 5}
BOOST_TIERS = {1: 1, 2: 1, 14: 2}

DMG_LABEL = dict(P.DAMAGE_TYPES)


@dataclass
class Entry:
    char: str  # nome interno do personagem
    display: str  # nome exibido do personagem
    talent: str
    name: str  # descname
    kind: str  # power | boost | xtreme
    short: str  # descshort (Melee, Projectile...)
    tier: str  # "T1".."T5", "Boost T1", "Xtreme"
    level: int  # nível de liberação (99 = desconhecido)
    description: str
    damage: str  # tipos de dano, ex.: "Físico, Fogo"
    dmg_range: str  # dano no nível 1 -> máximo
    energy: str  # custo de energia no nível 1 -> máximo
    moves: str
    animenum: str
    source: str  # rótulo da pasta

    def text(self) -> str:
        return " ".join([self.name, self.talent, self.display, self.char, self.short, self.tier, self.description,
                         self.damage, self.kind]).lower()


def clean_desc(s: str) -> str:
    """Tira os códigos do jogo da descrição ($PT_CHARGE, %variavel, \\n)."""
    s = (s or "").replace("\\n", " ")
    s = re.sub(r"\$DMG_([A-Z]+)", lambda m: "dano " + m.group(1).lower(), s)
    s = re.sub(r"\$[A-Z_0-9]+", "", s)
    s = re.sub(r"%[A-Za-z0-9_]+", "#", s)
    return re.sub(r"\s+", " ", s).strip()


def _tier(kind: str, level: int, rank: int) -> str:
    if kind == "xtreme":
        return "Xtreme"
    if kind == "boost":
        return f"Boost T{BOOST_TIERS.get(level, rank)}"
    return f"T{POWER_TIERS.get(level, rank)}"


def _range(vals) -> str:
    if not vals:
        return ""
    a, b = vals[0][1], vals[-1][1]
    return a if a == b else f"{a} → {b}"


def _signature(proj: Project) -> str:
    h = hashlib.sha1(str(CACHE_VERSION).encode())
    for sub in ("data/talents", "data/powerstyles"):
        d = os.path.join(proj.root, *sub.split("/"))
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                st = os.stat(os.path.join(d, f))
                h.update(f"{f}:{st.st_mtime_ns}:{st.st_size}".encode())
    if proj.herostat_path and os.path.isfile(proj.herostat_path):
        h.update(str(os.stat(proj.herostat_path).st_mtime_ns).encode())
    return h.hexdigest()


def character_entries(ch: Character, source: str) -> list[Entry]:
    out = []
    try:
        pts = ops.power_talents(ch)
    except Exception:
        return out
    by_kind: dict[str, list[tuple[int, str]]] = {}
    for t, _, k, req in pts:
        lv = int(req) if str(req).isdigit() else 99
        by_kind.setdefault(k, []).append((lv, t))
    rank = {t: i + 1 for k, items in by_kind.items() for i, (_, t) in enumerate(sorted(items))}
    for t, _, k, req in pts:
        try:
            d = P.PowerData(ch, t)
        except Exception:
            continue
        lv = int(req) if str(req).isdigit() else 99
        dmg = energy = ""
        for _, _, lab, _, vals in d.variables():
            if lab == "Dano" and not dmg:
                dmg = _range(vals)
            elif lab == "Custo de energia" and not energy:
                energy = _range(vals)
        types = sorted(set(d.fields().get("damagetype", [])))
        out.append(Entry(char=ch.name, display=ch.display, talent=t, name=d.descname or t, kind=k, short=d.kind(),
                         tier=_tier(k, lv, rank.get(t, 0)), level=lv, description=clean_desc(d.description),
                         damage=", ".join(DMG_LABEL.get(x, x) for x in types), dmg_range=dmg, energy=energy,
                         moves=", ".join(m.get("name") or "" for m in d.moves), animenum=d.animenum, source=source))
    return out


class Catalog:
    def __init__(self, proj: Project, source: str):
        self.proj, self.source = proj, source
        self.entries: list[Entry] = []

    def chars(self) -> list[Character]:
        return [c for c in self.proj.characters if c.talents_path and c.powerstyle_path and not getattr(c, "is_npc", False)]

    def character(self, name: str) -> Character | None:
        return next((c for c in self.proj.characters if c.name.lower() == name.lower()), None)

    def load(self, progress=None) -> "Catalog":
        os.makedirs(CACHE_DIR, exist_ok=True)
        key = hashlib.sha1(os.path.normcase(os.path.abspath(self.proj.root)).encode()).hexdigest()[:12]
        path = os.path.join(CACHE_DIR, f"catalog_{key}.json")
        sig = _signature(self.proj)
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if data.get("sig") == sig:
                self.entries = [Entry(**e) for e in data["entries"]]
                return self
        except Exception:
            pass
        chars = self.chars()
        self.entries = []
        for i, c in enumerate(chars):
            if progress:
                progress(i, len(chars), c.display)
            self.entries += character_entries(c, self.source)
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"sig": sig, "root": self.proj.root, "entries": [asdict(e) for e in self.entries]}, f, indent=0)
        except OSError:
            pass
        return self

    def search(self, text: str = "", kind: str = "", tier: str = "", char: str = "", short: str = "") -> list[Entry]:
        words = [w for w in text.lower().split() if w]
        res = []
        for e in self.entries:
            if kind and e.kind != kind:
                continue
            if tier and e.tier != tier:
                continue
            if char and e.char != char:
                continue
            if short and e.short.lower() != short.lower():
                continue
            blob = e.text()
            if all(w in blob for w in words):
                res.append(e)
        order = {"power": 0, "boost": 1, "xtreme": 2}
        return sorted(res, key=lambda e: (order.get(e.kind, 3), e.level, e.display.lower(), e.name.lower()))
