"""Templates de ossos salvos por quem usa: {nome: {osso do arquivo: osso do MUA}}. Ficam em conversor/settings.json. Sem tkinter."""
from __future__ import annotations

from . import dependencias as dep
from .modelo import need


def lista() -> dict[str, dict[str, str]]:
    d = dep.ler_ajustes().get("bases_ossos", {})
    return {n: dict(m) for n, m in d.items() if isinstance(m, dict) and m} if isinstance(d, dict) else {}


def salvar(nome: str, mapa: dict[str, str]):
    nome = nome.strip()
    need(nome, "Dê um nome para o template.")
    need(mapa, "Ligue pelo menos um osso antes de salvar.")
    dep.gravar_ajustes(bases_ossos={**lista(), nome: dict(mapa)})


def apagar(nome: str):
    dep.gravar_ajustes(bases_ossos={n: m for n, m in lista().items() if n != nome})


def _chave(n: str) -> str:
    return "".join(c for c in n.split(":")[-1].lower() if c.isalnum())


def aplicar(base: dict[str, str], ossos: list[str]) -> dict[str, str]:
    """A parte da base que serve neste modelo (nomes comparados sem maiúsculas, espaços nem prefixo "xxx:")."""
    por = {_chave(k): v for k, v in base.items()}
    return {n: por[_chave(n)] for n in ossos if n and _chave(n) in por}


def completo(mapa: dict[str, str]) -> bool:
    """Liga o corpo inteiro (serve de template de um esqueleto novo), e não só a capa ou um enfeite."""
    a = set(mapa.values())
    return {"Bip01 Head", "Bip01 L UpperArm", "Bip01 R UpperArm", "Bip01 L Thigh", "Bip01 R Thigh"} <= a


def reconhecer(ossos: list[str], minimo: float = .8, completos: bool = False) -> str | None:
    """Nome do template que combina: pelo menos 'minimo' dos ossos dele existem aqui; empate fica com o que liga mais ossos."""
    L = [(len(aplicar(b, ossos)) / len({_chave(k) for k in b}), len(b), n) for n, b in lista().items()
         if completo(b) or not completos]
    L = [x for x in L if x[0] >= minimo]
    return max(L)[2] if L else None
