"""Grau de maturidade de cada recurso: 'testado_no_jogo' ou 'experimental' (ainda não confirmado no jogo).

Fonte única: maturidade.json. docs/MATURIDADE.md é gerado daqui (python -m maturidade) e o selfcheck confere
que está em dia. Chave desconhecida conta como experimental."""
from __future__ import annotations

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, "maturidade.json")
DOC = os.path.join(HERE, "docs", "MATURIDADE.md")
ESTADOS = ("testado_no_jogo", "experimental")
_ROTULO = {"testado_no_jogo": "Testado no jogo", "experimental": "Experimental"}


def _itens() -> dict:
    try:
        with open(PATH, encoding="utf-8") as f:
            return json.load(f).get("itens", {})
    except (OSError, ValueError):
        return {}


def estado(chave: str) -> str:
    return _itens().get(chave, {}).get("estado", "experimental")


def nota(chave: str) -> str:
    return _itens().get(chave, {}).get("nota", "")


def render_doc() -> str:
    linhas = ["# Maturidade dos recursos", "",
              "Gerado de `maturidade.json` (`python -m maturidade`). **Testado no jogo** = confirmado jogando; "
              "**Experimental** = funciona nos testes e em cópias, mas ainda não foi confirmado no jogo.", "",
              "| Recurso | Estado | Desde | Nota |", "|---|---|---|---|"]
    for chave, it in sorted(_itens().items()):
        linhas.append(f"| `{chave}` | {_ROTULO[it['estado']]} | {it['data']} | {it.get('nota', '')} |")
    return "\n".join(linhas) + "\n"


if __name__ == "__main__":
    with open(DOC, "w", encoding="utf-8", newline="\n") as f:
        f.write(render_doc())
    print("gravado", DOC)
