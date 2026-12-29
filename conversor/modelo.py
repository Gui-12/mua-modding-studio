"""O modelo lido de outro jogo, num formato só (PSK, XPS e FBX viram isto antes de converter). Sem tkinter.

Unidades e eixos: Z para cima, frente para -Y (como o PSK do umodel). Os ossos já vêm com os nomes de JUNTAS
(HIPS, SPINE1, LEFTELBOW...); osso que não existe no Bip01 segue o pai conhecido."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

PAPEIS = {"corpo": "Corpo (deforma)", "capa": "Capa (cai como a do Superman)", "rigida": "Presa a um osso",
          "segment": "Segment (arma/peça que o jogo mostra e esconde)"}
ALFAS = {"opaco": "Opaca", "recorte": "Recortada pelo alfa", "translucido": "Translúcida"}
OSSOS_PRENDER = ("R Hand", "L Hand", "Spine2", "Spine1", "Spine", "Pelvis", "Head", "R Forearm", "L Forearm",
                 "R UpperArm", "L UpperArm", "R Thigh", "L Thigh", "R Calf", "L Calf", "R Foot", "L Foot")


class ErroConversao(Exception):
    """Problema explicado em português para quem usa (vira aviso na tela, não falha do programa)."""


class SemTemplate(ErroConversao):
    """O esqueleto não é um dos conhecidos: o modelo abre assim mesmo, para quem usa ligar os ossos."""


def need(ok, msg: str, erro=ErroConversao):
    if not ok:
        raise erro(msg)


@dataclass
class Peca:
    nome: str
    tris: int = 0
    usar: bool = True
    papel: str = "corpo"
    osso: str = "Spine2"
    segment: str = ""
    textura: str | None = None
    emissao: str | None = None
    mascara: str | None = None      # preto = furo; a malha é cortada na borda (capas do DCUO)
    alfa: str = "opaco"
    limiar: int = 128               # alfa a partir do qual é opaco
    dupla: bool = False             # aparece dos dois lados
    reducao: float | None = None    # fração dos triângulos que fica; None = calculada pelo limite geral
    candidatas: list = field(default_factory=list)   # texturas sugeridas, da melhor para a pior
    arma: bool = False              # veio reconhecida como arma (versão "_armas")

    def grupo(self):
        """Peças com a mesma chave viram uma malha só no IGB."""
        return (self.textura, self.emissao, self.alfa, self.limiar if self.alfa == "recorte" else 0, self.dupla or self.papel == "capa",
                self.papel, self.osso if self.papel in ("rigida", "segment") else "", self.segment if self.papel == "segment" else "")


class Modelo:
    def __init__(self, nome: str, arquivo: str):
        self.perfil = ""
        self.nome, self.arquivo = nome, arquivo
        self.juntas: list[str] = []
        self.pais: list[int] = []
        self.J = np.zeros((0, 3))          # posição de cada junta
        self.P = np.zeros((0, 3))          # posições
        self.W = np.zeros((0, 0))          # pesos (vértices x juntas)
        self.pi = np.zeros(0, int)         # canto -> posição
        self.uv = np.zeros((0, 2))
        self.F = np.zeros((0, 3), int)     # triângulos (cantos)
        self.fm = np.zeros(0, int)         # peça de cada triângulo
        self.pecas: list[Peca] = []
        self.cw = np.zeros(0)              # quanto de cada vértice é capa (0..1)
        self.fora_chao = np.zeros(0, bool) # armas e capa não contam para achar a sola
        self.tipo: str | None = None       # M / F / G quando o ajuste do modelo já diz
        self.materiais: list[str] = []
        self.imagens: list[str] = []       # imagens achadas perto do modelo
        self.log: list[str] = []
        # ossos como vieram no arquivo, para quem quiser escolher onde cada um fica preso
        self.ossos: list[str] = []
        self.ossos_pai: list[int] = []
        self.casa: list[int] = []          # junta que cada osso segue sozinho
        self.PO = np.zeros((0, 3))         # (peso, vértice, osso)
        self.ossos_capa: set = set()       # nomes dos ossos reconhecidos como capa
        self.mapa: dict[str, str] = {}     # escolha de quem usa: osso do arquivo -> osso do MUA ("Bip01 Spine2")
        # esqueleto sem template (esqueleto.py): as juntas só nascem na conversão, a partir de self.mapa
        self.generico = False
        self.sem_ossos = False             # o arquivo não tinha esqueleto; os ossos foram criados aqui
        self.OJ = np.zeros((0, 3))         # posição de cada osso do arquivo
        self.endireitar = True             # leva a pose do arquivo para a do molde
        self.confirmado = False            # quem usa já conferiu as ligações
        self.template = ""                 # nome do template reconhecido

    def pesos_ossos(self, ossos, pais, casa, lista):
        """Como pesos(), mas guardando também de que osso do arquivo veio cada peso. lista de (peso, vértice, osso)"""
        self.ossos, self.ossos_pai, self.casa = list(ossos), [int(p) for p in pais], [int(c) for c in casa]
        self.PO = np.asarray(lista, float).reshape(-1, 3)
        self.pesos([(w, v, self.casa[int(b)]) for w, v, b in self.PO])

    def ligar_ossos(self):
        """Aplica self.mapa: o peso dos ossos escolhidos sai da junta automática e vai para uma junta "=Bip01 ...", que o motor
        respeita como está ("=c Bip01 ..." quando era osso de capa)."""
        mapa = {i: self.mapa[n] for i, n in enumerate(self.ossos) if self.mapa.get(n)}
        if not mapa or not len(self.PO):
            return 0
        W, J, nomes, pais = self.W.copy(), [*self.J], list(self.juntas), list(self.pais)
        w, v, b = self.PO[:, 0], self.PO[:, 1].astype(int), self.PO[:, 2].astype(int)
        for i, alvo in mapa.items():
            n = ("=c " if self.ossos[i] in self.ossos_capa else "=") + alvo
            if n not in nomes:
                nomes.append(n)
                pais.append(self.casa[i])
                J.append(self.J[self.casa[i]])
                W = np.hstack([W, np.zeros((len(W), 1))])
            q = b == i
            np.add.at(W, (v[q], self.casa[i]), -w[q])
            np.add.at(W, (v[q], nomes.index(n)), w[q])
        W[abs(W) < 1e-9] = 0
        self.W, self.J, self.juntas, self.pais = W, np.array(J, float), nomes, pais
        return len(mapa)

    def pesos(self, lista):
        """lista de (peso, vértice, junta)"""
        self.W = np.zeros((len(self.P), len(self.juntas)))
        if len(lista):
            a = np.array(lista, float)
            np.add.at(self.W, (a[:, 1].astype(int), a[:, 2].astype(int)), a[:, 0])

    def fechar(self):
        """Confere tamanhos e preenche o que o leitor não deu."""
        n = len(self.P)
        self.J, self.P, self.uv = np.asarray(self.J, float), np.asarray(self.P, float), np.asarray(self.uv, float).reshape(-1, 2)
        self.F, self.fm, self.pi = np.asarray(self.F, int).reshape(-1, 3), np.asarray(self.fm, int), np.asarray(self.pi, int)
        if len(self.cw) != n:
            self.cw = np.zeros(n)
        if len(self.fora_chao) != n:
            self.fora_chao = np.zeros(n, bool)
        if len(self.pais) != len(self.juntas):
            self.pais = [0] * len(self.juntas)
        need(len(self.F) and n, "O arquivo não tem malha.")
        for i, p in enumerate(self.pecas):
            p.tris = int((self.fm == i).sum())
        return self

    def junta(self, nome: str):
        return self.J[self.juntas.index(nome)]

    def usadas(self, pecas=None) -> list[int]:
        return [i for i, p in enumerate(self.pecas) if p.usar and p.tris and (pecas is None or i in pecas)]

    def tris_usados(self) -> int:
        return sum(self.pecas[i].tris for i in self.usadas())

    def medidas(self) -> dict:
        """Largura do ombro e do quadril em relação à altura: serve para escolher o molde."""
        g = lambda n: self.junta(n)  # noqa: E731
        pe = min(g("LEFTFOOT")[2] if "LEFTFOOT" in self.juntas else 1e9, g("LEFTANKLE")[2])
        h = max(g("HEAD")[2] - pe, 1e-6)
        return dict(ombro=float(np.linalg.norm(g("LEFTSHOULDER") - g("RIGHTSHOULDER")) / h),
                    quadril=float(np.linalg.norm(g("LEFTHIP") - g("RIGHTHIP")) / h))

    def tipo_provavel(self) -> str:
        if self.tipo:
            return self.tipo
        if self.generico:
            from . import core, esqueleto, moldes
            if not self.mapa:
                return "M"
            return esqueleto.montar(core.copiar(self), moldes.carregar("masculino")).tipo_provavel()
        o = self.medidas()["ombro"]
        return "F" if o < .205 else "G" if o > (.42 if self.perfil == "liga" else .292) else "M"      # medido em ~700 modelos já convertidos
