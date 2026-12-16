"""Personagens padrão do jogo (o elenco do 50 Roster Hack: MUA, XML1 e XML2).

Os arquivos deles (skin, HUD, pacotes, poderes) já costumam estar na pasta do jogo, mesmo quando o herostat da pessoa só
tem alguns. Aqui a lista oficial (`padrao.json`, o herostat do 50 Roster Hack sem o `default` e o `team_character`) é
conferida contra a pasta: quem tem tudo fica disponível no Criador (origem "Padrão") para copiar poderes e servir de base.
"""
from __future__ import annotations

import json
import os

import project as pj
from xmlb import Node

ORIGEM = "Padrão"
_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "padrao.json")
_cache: list | None = None


def lista() -> list[dict]:
    """[{'attrs': [[chave, valor], ...], 'children': [{'tag', 'attrs'}]}] dos 50 personagens."""
    global _cache
    if _cache is None:
        with open(_FILE, encoding="utf-8") as f:
            _cache = json.load(f)["personagens"]
    return _cache


def _stats(entry: dict) -> Node:
    n = Node("stats", [list(a) for a in entry["attrs"]])
    for k in entry.get("children", []):
        n.children.append(Node(k["tag"], [list(a) for a in k["attrs"]]))
    return n


def names() -> set[str]:
    """Nomes internos (minúsculas) dos personagens padrão."""
    return {dict(e["attrs"]).get("name", "").lower() for e in lista()}


def _why_missing(c: "pj.Character") -> str:
    """Motivo de o personagem não estar utilizável nesta pasta, ou '' se tem tudo."""
    falta = []
    for skin, _ in c.skins:
        if not os.path.isfile(os.path.join(c.proj.root, "actors", f"{skin}.igb")):
            falta.append(f"actors/{skin}.igb")
    if not c.powerstyle_path:
        falta.append("powerstyle")
    if not c.talents_path:
        falta.append("talentos")
    return ("falta " + ", ".join(falta)) if falta else ""


def characters(proj: "pj.Project") -> tuple[list["pj.Character"], list[tuple[str, str]]]:
    """(disponíveis, faltando): disponíveis são `Character` desta pasta (o do herostat dela, se existir; senão um montado
    com os dados padrão) com skins, powerstyle e talentos presentes; faltando = [(nome, motivo)]."""
    own = {c.name.lower(): c for c in proj.characters}
    ok, missing = [], []
    for e in lista():
        stats = _stats(e)
        name = stats.get("name", "")
        c = own.get(name.lower()) or pj.Character(proj, stats)
        c.fora_do_herostat = name.lower() not in own   # os arquivos estão na pasta, mas o herostat dela não lista o personagem
        why = _why_missing(c)
        if why and c is not None and name.lower() in own:   # o herostat da pessoa lista skins que não existem: vale o oficial
            c = pj.Character(proj, stats)
            c.fora_do_herostat = False
            why = _why_missing(c)
        if why:
            missing.append((c.display, why))
        else:
            ok.append(c)
    return ok, missing
