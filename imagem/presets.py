"""Presets dos ajustes, filtros e efeitos (valores dos controles por nome), em imagem/presets.json."""
from __future__ import annotations

import json
import os

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets.json")


def _mix(r, g, b, mono=False) -> dict:
    """Valores do Misturador de canais: cada saída = % de (R, G, B)."""
    out = {"mono": mono}
    for o, row in zip("rgb", (r, g, b)):
        out.update({o + c: v for c, v in zip("rgbk", (*row, 0))})
    return out


_R, _G, _B = (100, 0, 0), (0, 100, 0), (0, 0, 100)
BUILTIN = {
    "mixer": {
        "Trocar vermelho e verde": _mix(_G, _R, _B),
        "Trocar vermelho e azul": _mix(_B, _G, _R),
        "Trocar verde e azul": _mix(_R, _B, _G),
        "Girar canais (vermelho vira verde)": _mix(_B, _R, _G),
        "Girar canais (vermelho vira azul)": _mix(_G, _B, _R),
        "Preto e branco": _mix((30, 59, 11), _G, _B, mono=True),
    },
}


def _load() -> dict:
    try:
        with open(PATH, encoding="utf-8") as f:
            d = json.load(f)
        if not isinstance(d, dict):
            raise ValueError("formato inesperado")
        return d
    except FileNotFoundError:
        return {}


def _write(d: dict):
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(tmp, PATH)


def _load_to_edit() -> dict:
    """Como _load, mas guarda uma cópia do arquivo estragado antes de ele ser regravado."""
    try:
        return _load()
    except ValueError:
        os.replace(PATH, PATH + ".bak")
        return {}


def user(key: str) -> dict:
    """{nome: valores} salvos pelo usuário para um ajuste."""
    try:
        d = _load().get(key)
    except (OSError, ValueError):
        return {}
    return {n: v for n, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}


def save(key: str, name: str, values: dict):
    d = _load_to_edit()
    if not isinstance(d.get(key), dict):
        d[key] = {}
    d[key][name] = values
    _write(d)


def delete(key: str, name: str):
    d = _load_to_edit()
    if isinstance(d.get(key), dict) and d[key].pop(name, None) is not None:
        _write(d)
