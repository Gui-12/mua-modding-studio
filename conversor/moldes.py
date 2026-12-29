"""Esqueletos base ("moldes"). Os de fábrica guardam só os números do esqueleto (moldes/*.json); quem usa pode somar os
seus a partir de qualquer skin .igb do MUA e escolher o padrão de cada tipo de corpo."""
from __future__ import annotations

import glob
import json
import os

import numpy as np

from . import dependencias as dep
from .modelo import need

PASTA = os.path.join(dep.HERE, "moldes")
TIPOS = {"M": "Masculino", "F": "Feminino", "G": "Grande"}
PADRAO = {"M": "masculino", "F": "feminino", "G": "grande"}
JUNTAS_MIN = ["Bip01", "Bip01 Pelvis", "Bip01 Spine", "Bip01 Spine1", "Bip01 Spine2", "Bip01 Neck", "Bip01 Head"] + [
    f"Bip01 {s} {o}" for s in "LR" for o in ("Thigh", "Calf", "Foot", "Toe0", "Clavicle", "UpperArm", "Forearm", "Hand",
                                              "Finger0", "Finger01", "Finger1", "Finger11")]


class Molde:
    def __init__(self, id_, nome, tipo, ossos, volume, conjunto="", arquivo="", fabrica=False):
        self.id, self.nome, self.tipo, self.volume = id_, nome, tipo, volume
        self.ossos = ossos                 # [(nome, pai ou None, posição, rotação)]
        self.conjunto, self.arquivo, self.fabrica = conjunto, arquivo, fabrica

    @property
    def titulo(self):
        return f"{self.nome} ({TIPOS.get(self.tipo, self.tipo)})"


def ler_igb(caminho: str) -> tuple[list, float]:
    """Ossos e lado da malha de uma skin do MUA; recusa a que não serve de base e diz o que falta."""
    need(os.path.isfile(caminho), f"Não achei a skin {caminho}.")
    m = dep.addon("mua_model").load_model(caminho, "NONE")
    por = {b.index: b.name for b in m.bones}
    ossos = [(b.name, por.get(b.parent), np.array(b.pos_world, float), np.array(b.rot_world, float)) for b in m.bones]
    nomes = {o[0] for o in ossos}
    falta = [n for n in JUNTAS_MIN if n not in nomes]
    need(not falta, "Esta skin não serve de molde: faltam ossos (" + ", ".join(falta[:6]) + ("..." if len(falta) > 6 else "") + ").")
    need(m.meshes, "Esta skin não tem malha.")
    r = max(m.meshes, key=lambda q: len(q.faces))
    v = np.einsum("ij,ij->i", r.positions[r.faces[:, 0]], np.cross(r.positions[r.faces[:, 1]], r.positions[r.faces[:, 2]])).sum()
    return ossos, float(np.sign(v) or 1)


def de_fabrica() -> list[Molde]:
    out = []
    for f in sorted(glob.glob(os.path.join(glob.escape(PASTA), "*.json"))):
        with open(f, encoding="utf-8") as fh:
            d = json.load(fh)
        if "tipo" not in d:
            continue
        out.append(Molde(os.path.splitext(os.path.basename(f))[0], d["nome"], d["tipo"],
                         [(o["n"], o["pai"], np.array(o["pos"]), np.array(o["rot"])) for o in d["ossos"]],
                         d["volume"], d["conjunto"], fabrica=True))
    return out


def meus() -> list[dict]:
    return [m for m in dep.ler_ajustes().get("moldes", []) if isinstance(m, dict) and m.get("arquivo")]


def adicionar(caminho: str, nome: str, tipo: str, conjunto: str = "") -> str:
    ler_igb(caminho)
    need(nome.strip(), "Dê um nome para o molde.")
    need(tipo in TIPOS, "Escolha o tipo de corpo do molde.")
    L = meus()
    n = 1
    while any(m["id"] == f"meu{n}" for m in L):
        n += 1
    L.append(dict(id=f"meu{n}", nome=nome.strip(), tipo=tipo, arquivo=os.path.abspath(caminho), conjunto=conjunto))
    dep.gravar_ajustes(moldes=L)
    return f"meu{n}"


def remover(id_: str):
    pad = {t: v for t, v in dep.ler_ajustes().get("padrao", {}).items() if v != id_}
    dep.gravar_ajustes(moldes=[m for m in meus() if m["id"] != id_], padrao=pad)


def lista() -> list[tuple[str, str, str, bool]]:
    """(id, título, tipo, de fábrica) sem abrir as skins."""
    return [(m.id, m.titulo, m.tipo, True) for m in de_fabrica()] + [
        (m["id"], f"{m['nome']} ({TIPOS.get(m['tipo'], '?')})", m["tipo"], False) for m in meus()]


def padrao(tipo: str) -> str:
    v = dep.ler_ajustes().get("padrao", {}).get(tipo)
    return v if v in {x[0] for x in lista()} else PADRAO[tipo]


def definir_padrao(tipo: str, id_: str):
    d = dict(dep.ler_ajustes().get("padrao", {}))
    d[tipo] = id_
    dep.gravar_ajustes(padrao=d)


def carregar(id_: str) -> Molde:
    for m in de_fabrica():
        if m.id == id_:
            return m
    for m in meus():
        if m["id"] == id_:
            o, v = ler_igb(m["arquivo"])
            return Molde(id_, m["nome"], m["tipo"], o, v, m.get("conjunto", ""), m["arquivo"])
    need(False, "Este molde não existe mais.")


def capa_padrao() -> dict:
    with open(os.path.join(PASTA, "capa.json"), encoding="utf-8") as f:
        return json.load(f)
