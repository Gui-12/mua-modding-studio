"""Onde estão as ferramentas opcionais (Insight do Alchemy, jogo base). `get(nome)` devolve o caminho se existir ou None.

Só lê: quem escolhe o caminho é a janela de Ajustes (Insight) e a aba Catálogo (jogo base), que gravam em
creator/settings.json. Os caminhos "de fábrica" abaixo são apenas lugares onde procurar; se nada existir, devolve None
e o recurso fica desligado com uma explicação (nunca um erro)."""
from __future__ import annotations

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CREATOR_SETTINGS = os.path.join(HERE, "creator", "settings.json")
_DEFAULTS = {"insight": r"C:\Alchemy\ArtistPack\insight\DX9\insight.exe",
             "jogo_base": r"D:\Program Files\Activision\Marvel"}


def _read_json(path: str = CREATOR_SETTINGS) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def get(nome: str) -> str | None:
    if nome == "insight":
        cands = [_read_json().get("insight", ""), os.environ.get("MUA_INSIGHT", ""), _DEFAULTS["insight"]]
        root = os.environ.get("IG_ROOT")
        if root:
            cands += [os.path.join(root, "ArtistPack", "insight", "DX9", "insight.exe"),
                      os.path.join(root, "ArtistPack", "insight", "insight.exe")]
        return next((c for c in cands if c and os.path.isfile(c)), None)
    if nome == "jogo_base":
        cands = [_read_json().get("catalog_root", ""), _DEFAULTS["jogo_base"]]
        return next((c for c in cands if c and os.path.isdir(c)), None)
    return None
