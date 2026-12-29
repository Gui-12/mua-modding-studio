"""Boltons (armas, acessórios, criaturas): posição real no arquivo, mover e girar no lugar, e criar um novo no lugar de outro. Sem tkinter.

Convenção: vetores-linha (p @ M), como na Galeria. "Espaço da peça" = o que o arquivo guarda; no jogo ele é multiplicado pelo osso."""
from __future__ import annotations

import copy
import os
import struct
import tempfile
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from galeria import anim, igb
from galeria.igbwrite import Appender, _set_list

from . import dependencias as dep
from . import leitores
from . import texturas as tx
from .modelo import Modelo, need

FORMATOS = (".psk", ".pskx", ".xps", ".mesh", ".ascii", ".fbx", ".obj", ".glb", ".gltf", ".igb")
# criatura presa em osso (Spine2, Pelvis): cima +X, frente +Y  ->  solta no mundo: cima +Z, frente +X
OSSO_PARA_MUNDO = np.array([[0, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1.]])


def aplicar(P, M):
    return np.asarray(P, float) @ M[:3, :3] + M[3, :3]


# ------------------------------------------------------------------ cena do arquivo
class Cena:
    """Árvore do igSceneInfo: onde está cada malha e quais nós podem ser movidos."""

    def __init__(self, dados: bytes):
        self.dados, self.r = dados, igb.Reader(dados)
        r = self.r
        si = r.of_type("igSceneInfo")
        self.raiz = next((c for x in si for c in r.refs(x) if r.is_(c, "igNode")), None)
        need(self.raiz is not None, "Este arquivo não tem cena (igSceneInfo): não é um bolton nem um modelo solto.")
        self.geo: dict[int, np.ndarray] = {}      # id do igGeometryAttr -> matriz
        self.ator: np.ndarray | None = None
        self.pontos: list[tuple[str, np.ndarray]] = []
        self._anda(self.raiz, np.eye(4), 0)

    def lista(self, n):
        return next(((k, r_) for k, r_ in self._refs(n) if self.r.is_(r_, "igNodeList")), (None, None))

    def _refs(self, n):
        for k, fd in n.type.fields.items():
            if fd.kind == igb.OBJREF_KIND and fd.size >= 4:
                x = self.r.ref(self.r.f(n, k))
                if x is not None:
                    yield k, x

    def filhos(self, n):
        L = self.lista(n)[1]
        return self.r.list_(L) if L is not None else []

    def lugar(self, n):
        """Posição da matriz do igTransform no arquivo."""
        k = next((k for k, fd in n.type.fields.items() if fd.size == 64), None)
        need(k is not None, "Nó de posição num formato que não conheço.")
        return self.r.pos(n, k, 64)

    def matriz(self, n):
        return np.frombuffer(self.dados, "<f4", 16, self.lugar(n)).reshape(4, 4).astype(float)

    def animado(self, n):
        return any("Sequence" in x.type.name for _, x in self._refs(n))

    def _anda(self, n, M, d):
        if d > 40:
            return
        r = self.r
        if r.is_(n, "igTransform"):
            M = self.matriz(n) @ M
            if not self.filhos(n):
                self.pontos.append((r.node_name(n), M))
        if r.is_(n, "igActor") and self.ator is None:
            self.ator = M
        if r.is_(n, "igGeometry"):
            for _, L in self._refs(n):
                if r.is_(L, "igAttrList"):
                    for a in r.list_(L):
                        self.geo.setdefault(a.id, M)
        for c in self.filhos(n):
            self._anda(c, M, d + 1)

    def tem(self, n, tipos, d=0):
        return d < 40 and (any(self.r.is_(n, t) for t in tipos) or any(self.tem(c, tipos, d + 1) for c in self.filhos(n)))


class Bolton:
    """Um bolton aberto: malhas já no espaço da peça, com a animação embutida quando houver."""

    def __init__(self, dados: bytes):
        self.dados, self.cena, self.model = dados, Cena(dados), igb.load_model(dados)
        need(self.model.meshes, "Este arquivo não tem malha.")
        self.skel = self.anim = None
        if anim.animatable(self.model) and self.cena.r.of_type("igSkeleton"):
            self.skel = anim.Skeleton.from_reader(self.cena.r)
            A = anim.load_animations(dados)
            self.anim = next(iter(A.values()), None)
        self.duracao = float(self.anim.duration) if self.anim else 0.0

    @property
    def animado(self):
        return self.anim is not None or any(self.cena.animado(x) for x in self.cena.r.of_type("igTransform"))

    def matriz(self, m):
        if m.weights is None and m.src and m.src[1] in self.cena.geo:
            return self.cena.geo[m.src[1]]
        return self.cena.ator if self.cena.ator is not None else np.eye(4)

    def malhas(self, t=0.0, M=None):
        mod = self.model
        if self.skel is not None:
            mod = anim.posed_model(mod, self.skel, anim.pose(self.skel, self.anim, t))
        out = []
        for m0, m in zip(self.model.meshes, mod.meshes):
            y = copy.copy(m)
            X = self.matriz(m0) if M is None else self.matriz(m0) @ M
            y.pos = aplicar(m.pos, X).astype(np.float32)
            y.weights = y.palette = None
            out.append(y)
        return out

    def pontos(self, t=0.0):
        return np.vstack([m.pos for m in self.malhas(t)]).astype(float)

    def caixa(self, passos=8):
        """Menor e maior ponto, contando a animação toda."""
        P = [self.pontos(self.duracao * k / passos) for k in range(passos if self.duracao else 1)]
        P = np.vstack(P)
        return P.min(0), P.max(0)


def normal(M):
    return np.allclose(M, np.eye(4), atol=1e-6)


def mover(dados: bytes, M: np.ndarray) -> bytes:
    """O mesmo arquivo com tudo multiplicado por M (malha, animação e pontos de efeito). Só muda a cena, nunca a malha
    nem os quadros; quando não existe um nó que dê para mudar, cria um ou grava nos vértices."""
    need(np.isfinite(M).all() and np.linalg.det(M[:3, :3]) > 1e-9, "Posição inválida.")
    if normal(M):
        return dados
    antes = Bolton(dados)
    c = antes.cena
    r, s = c.r, c.r.shift
    TIPOS = ("igGeometry", "igActor", "igTransform")
    diretos, resto = [], []
    if r.is_(c.raiz, "igTransform"):
        need(not c.animado(c.raiz), "A raiz deste arquivo é animada; não dá para mudar a posição.")
        diretos = [c.raiz]
    else:
        for n in c.filhos(c.raiz):
            if c.tem(n, TIPOS):
                (diretos if r.is_(n, "igTransform") and not c.animado(n) else resto).append(n)
    need(diretos or resto or r.is_(c.raiz, "igGeometry"), "Não achei a peça dentro da cena deste arquivo.")
    app = Appender(dados)
    for n in {x.id: x for x in diretos}.values():
        app.patches.append((c.lugar(n), (c.matriz(n) @ M).astype("<f4").tobytes()))
    vert = False
    if resto or not diretos:
        T = next((x for x in sorted(r.of_type("igTransform"), key=c.animado)), None)
        k, L = c.lista(c.raiz)
        if T is not None and L is not None:
            mem = r.f(L, 4 + s)
            novos = app.add_list(L, [x.id for x in resto], mem)
            b = bytearray(app.src[T.start:T.end])
            for q, fd in T.type.fields.items():
                if fd.kind == igb.OBJREF_KIND and fd.size >= 4:
                    o = app.off(T, q)
                    b[o:o + 4] = struct.pack("<i", novos if q == k else -1)
            o = c.lugar(T) - T.start
            b[o:o + 64] = M.astype("<f4").tobytes()
            no = app.clone_obj_bytes(T, bytes(b))
            ids, posto = [], False
            for n in c.filhos(c.raiz):
                if any(n.id == x.id for x in resto):
                    if not posto:
                        ids.append(no)
                        posto = True
                else:
                    ids.append(n.id)
            _set_list(app, L, ids)
        else:
            need(c.ator is None, "Este modelo animado não tem um nó de posição que dê para mudar.")
            vert = True
    d = bytearray(app.build() if app.patches or app.payloads else dados)
    if vert:                                     # sem nenhum igTransform no arquivo: grava direto nos vértices
        feito = set()
        need(all(m.loc for m in antes.model.meshes), "Não achei onde os vértices deste arquivo estão gravados.")
        G = np.linalg.inv(M[:3, :3]).T
        for m in antes.model.meshes:
            for chave in ("pos", "nrm"):
                if not m.loc.get(chave) or m.loc[chave][0] in feito:
                    continue
                ini, passo = m.loc[chave]
                feito.add(ini)
                a = np.frombuffer(d, np.uint8, len(m.pos) * passo, ini).reshape(-1, passo)
                v = a[:, :12].copy().view("<f4").reshape(-1, 3).astype(float)
                v = aplicar(v, M) if chave == "pos" else v @ G
                if chave == "nrm":
                    v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
                a[:, :12] = np.ascontiguousarray(v.astype("<f4")).view(np.uint8).reshape(-1, 12)
    # caixas dos nós mexidos e da raiz (o jogo não desenha o que acha que está fora da tela)
    r2, vistos = igb.Reader(bytes(d)), set()
    for n in ([x for x in r.of_type("igAABox")] if vert else [x for q in [c.raiz, *diretos] for _, x in c._refs(q) if r.is_(x, "igAABox")]):
        if n.id in vistos:
            continue
        vistos.add(n.id)
        n = r2.records[n.id]
        a, b = r2.pos(n, 2 + s, 12), r2.pos(n, 3 + s, 12)
        lo, hi = (np.frombuffer(d, "<f4", 3, x).astype(float) for x in (a, b))
        if np.isfinite([lo, hi]).all() and (lo <= hi).all() and abs(np.array([lo, hi])).max() < 1e6:
            q = aplicar([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], M)
            d[a:a + 12], d[b:b + 12] = q.min(0).astype("<f4").tobytes(), q.max(0).astype("<f4").tobytes()
    d = bytes(d)
    depois = Bolton(d)                           # confere no arquivo pronto
    t = antes.duracao * .4
    A, B = aplicar(antes.pontos(t), M), depois.pontos(t)
    need(A.shape == B.shape and abs(A - B).max() < 1e-2 + 1e-4 * abs(A).max(), "A posição gravada não bateu com a pedida; nada foi salvo.")
    return d


def soltar(b: Bolton, onde: str) -> np.ndarray:
    """Matriz que tira uma criatura dos eixos do osso: 'chao' = em pé, pés no zero (sentinela, invocação); 'centro' = projétil."""
    lo, hi = b.caixa()
    q = aplicar([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], OSSO_PARA_MUNDO)
    lo, hi = q.min(0), q.max(0)
    M = OSSO_PARA_MUNDO.copy()
    M[3, :3] = -(lo + hi) / 2
    if onde == "chao":
        M[3, 2] = -lo[2]
    return M


# ------------------------------------------------------------------ peça nova
@dataclass
class Parte:
    nome: str
    pos: np.ndarray
    uv: np.ndarray
    tris: np.ndarray
    textura: str | None = None
    rgba: np.ndarray | None = None            # imagem pronta (uint8), quando veio de um IGB
    cor: tuple = (200, 200, 200, 255)
    usar: bool = True
    candidatas: list = field(default_factory=list)


def _partes(nome, P, pi, uv, F, fm, mats):
    out = []
    for k in np.unique(fm):
        c, t = np.unique(F[fm == k], return_inverse=True)
        out.append(Parte(mats[k] if k < len(mats) and mats[k] else nome, P[pi[c]], uv[c], t.reshape(-1, 3)))
    return out


def ler_peca(arq: str) -> list[Parte]:
    """Peças de um arquivo de arma ou acessório; não precisa ter esqueleto."""
    need(os.path.isfile(arq), "Arquivo não encontrado.")
    e, nome = os.path.splitext(arq)[1].lower(), os.path.splitext(os.path.basename(arq))[0]
    need(e in FORMATOS, "Formato não aceito. Use " + ", ".join(FORMATOS) + ".")
    pasta = os.path.dirname(os.path.abspath(arq))
    imgs = tx.imagens([pasta] if e not in (".psk", ".pskx") else leitores._pastas_perto(arq))
    por = {os.path.basename(f).lower(): f for f in imgs}
    L: list[Parte] = []
    if e == ".igb":
        with open(arq, "rb") as f:
            b = Bolton(f.read())
        for m in b.malhas():
            t = None if m.tex is None else np.asarray(m.tex)
            c = tuple(int(round(float(x) * 255)) if max(m.color) <= 1 else int(x) for x in m.color) if m.color is not None else (200, 200, 200, 255)
            L.append(Parte(m.part or nome, m.pos.astype(float), np.asarray(m.uv, float) if m.uv is not None else np.zeros((len(m.pos), 2)),
                           np.asarray(m.tris, int), rgba=t, cor=c))
    elif e in (".psk", ".pskx"):
        c = leitores.psk_malha(arq)
        L = _partes(nome, c["P"], c["pi"], c["uv"], c["F"], c["fm"], c["mats"])
        MT = tx.materiais_umodel(leitores._pastas_perto(arq))
        for p in L:
            q = MT.get(p.nome.upper())
            p.textura = tx.por_nome(imgs, q) if q else None
    elif e in (".xps", ".mesh", ".ascii"):
        for x in leitores.xps_cru(arq)[1]:
            P = np.array([v[0] for v in x["v"]], float).reshape(-1, 3)
            if not len(x["f"]):
                continue
            t = por.get(os.path.basename(x["tex"][0].replace("\\", "/")).lower()) if x["tex"] else None
            L.append(Parte(x["nome"], np.stack([P[:, 0], -P[:, 2], P[:, 1]], 1) * 100, np.array([v[1] for v in x["v"]], float).reshape(-1, 2),
                           np.array(x["f"], int), t))
    else:
        for q in dep.rodar_blender("peca", dict(arquivo=os.path.abspath(arq)))["malhas"]:
            F = np.array(q["F"], int)
            W = np.array(q["W"], float)
            for p, k in zip(_partes(q["n"], np.asarray(q["P"], float), W[:, 0].astype(int), W[:, 1:], F[:, :3], F[:, 3], []), np.unique(F[:, 3])):
                t = q["tx"][k] if k < len(q["tx"]) else ("", [])
                p.nome = q["n"] + (f" [{t[0]}]" if len(q["tx"]) > 1 else "")
                p.textura = next((por[i.lower()] for i in t[1] if i.lower() in por), None)
                L.append(p)
    need(L, "O arquivo não tem malha.")
    cores = None
    for p in L:
        p.candidatas = [p.textura] if p.textura else []
        if p.textura is None and p.rgba is None and imgs:
            cores = tx.abrir_cores(imgs) if cores is None else cores
            m = Modelo(nome, arq)
            m.P, m.pi, m.uv, m.F, m.fm = p.pos, np.arange(len(p.pos)), p.uv, p.tris, np.zeros(len(p.tris), int)
            p.candidatas = [f for _, f in tx.ordenar(m, 0, cores, p.nome + " " + nome)]
            p.textura = p.candidatas[0] if p.candidatas else None
        p.candidatas += [f for f in imgs if f not in p.candidatas]
    return L


# ------------------------------------------------------------------ encaixe
def _amostra(P, F, n=600):
    a, b, c = (P[F[:, i]] for i in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    g = np.random.default_rng(1)
    k = g.choice(len(F), n, p=area / area.sum()) if area.sum() > 0 else g.integers(0, len(F), n)
    u, v = g.random((2, n))
    q = u + v > 1
    u[q], v[q] = 1 - u[q], 1 - v[q]
    return a[k] + (b[k] - a[k]) * u[:, None] + (c[k] - a[k]) * v[:, None]


def _eixos(Q):
    w, v = np.linalg.eigh(np.cov((Q - Q.mean(0)).T))
    v = v[:, ::-1]
    return v if np.linalg.det(v) > 0 else v * [1, 1, -1]


def encaixar(Pe, Fe, Pn, Fn) -> np.ndarray:
    """Matriz (tamanho, giro e posição) que põe a peça nova no lugar da peça de exemplo, comparando as formas."""
    A, B = _amostra(Pe, Fe), _amostra(Pn, Fn)
    Ea, Eb = _eixos(A), _eixos(B)
    a, b = A @ Ea, B @ Eb
    la, lb = (a.min(0), a.max(0)), (b.min(0), b.max(0))
    e = float((la[1] - la[0]).max() / max((lb[1] - lb[0]).max(), 1e-9))
    ma, mb = (la[0] + la[1]) / 2, (lb[0] + lb[1]) / 2
    alvo = a - ma
    melhor = None
    for i in ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0)):
        for sx in (1, -1):
            for sy in (1, -1):
                S = np.zeros((3, 3))
                S[i[0], 0], S[i[1], 1], S[i[2], 2] = sx, sy, 1
                S[i[2], 2] *= np.sign(np.linalg.det(S))
                q = (b - mb) * e @ S
                D = ((q[:, None] - alvo[None]) ** 2).sum(-1)
                nota = np.sqrt(D.min(0)).mean() + np.sqrt(D.min(1)).mean()
                if melhor is None or nota < melhor[0] - 1e-9:
                    melhor = (nota, S)
    M = np.eye(4)
    M[:3, :3] = Eb @ melhor[1] @ Ea.T * e
    M[3, :3] = ma @ Ea.T - mb @ Eb.T @ M[:3, :3]
    return M


def juntar(partes):
    """Pontos e triângulos das peças ligadas, para o encaixe."""
    P, F, n = [], [], 0
    for p in partes:
        P.append(np.asarray(p.pos, float))
        F.append(np.asarray(p.tris, int) + n)
        n += len(p.pos)
    need(n, "Ligue pelo menos uma peça.")
    return np.vstack(P), np.vstack(F)


def _normais(P, F):
    _, j = np.unique(np.round(P, 4), axis=0, return_inverse=True)
    j = j.ravel()
    c = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
    N = np.zeros((j.max() + 1, 3))
    for k in range(3):
        np.add.at(N, j[F[:, k]], c)
    N = N[j]
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)


def criar(exemplo: bytes, partes: list[Parte], M: np.ndarray, nome: str, energia: bool = False) -> bytes:
    """Bolton novo: a malha das peças ligadas multiplicada por M, com os pontos de efeito do exemplo.
    energia=True usa o material do exemplo (cor, brilho e transparência) em vez da textura da peça."""
    usa = [p for p in partes if p.usar and len(p.tris)]
    need(usa, "Ligue pelo menos uma peça.")
    ec, mm = dep.addon("export_core"), dep.addon("mua_model")
    with tempfile.TemporaryDirectory(prefix="muaconv_") as tmp:
        f = os.path.join(tmp, "e.igb")
        with open(f, "wb") as fh:
            fh.write(exemplo)
        ex = mm.load_model(f, "NONE")
        vol = sum(np.einsum("ij,ij->i", m.positions[m.faces[:, 0]], np.cross(m.positions[m.faces[:, 1]], m.positions[m.faces[:, 2]])).sum() for m in ex.meshes)
        s = ec.XStatic(nome)
        vazios = {n for n, _ in Cena(exemplo).pontos}        # só os pontos de efeito, não o nó que segurava a malha antiga
        s.helpers = [dict(name=h["name"], flags=h["flags"], matrix=np.asarray(h["matrix"], float)) for h in ex.helpers if h["name"] in vazios] if not ex.bones else []
        P, F = juntar(usa)
        P = aplicar(P, M)
        v = np.einsum("ij,ij->i", P[F[:, 0]], np.cross(P[F[:, 1]], P[F[:, 2]])).sum()
        vira = v * (vol or 1) < 0
        for k, p in enumerate(usa):
            pos, t = aplicar(p.pos, M), np.asarray(p.tris, int)
            nrm = _normais(pos, t) * (1 if v >= 0 else -1)
            mt = ec.XMat(f"{nome}_mat{k or ''}")
            mt.shininess, mt.ambient = 12.8, (.588, .588, .588, 1.)
            if energia:
                x = ex.meshes[0]
                for c in ("diffuse", "ambient", "emission", "specular", "shininess"):
                    if c in (x.material or {}):
                        setattr(mt, c, x.material[c])
                if x.blend:
                    mt.blend = {(4, 5): 1, (4, 1): 2, (1, 5): 3}.get(tuple(x.blend_func or (4, 5)), 1)
                    mt.transparent = True
                mt.lighting = x.lighting is not False
            elif p.textura or p.rgba is not None:
                im = Image.open(p.textura).convert("RGBA") if p.textura else Image.fromarray(np.asarray(p.rgba, np.uint8)).convert("RGBA")
                w, h = (max(4, min(1024, 2 ** int(round(np.log2(q))))) for q in im.size)
                im = im.resize((w, h), Image.LANCZOS) if (w, h) != im.size else im
                im.putalpha(255)
                mt.diffuse_tex = ec.XTex(os.path.splitext(os.path.basename(p.textura or p.nome))[0], np.asarray(im, np.float32) / 255, "dxt1")
            else:
                mt.diffuse = mt.ambient = tuple(x / 255 for x in p.cor)
            m = ec.XMesh(nome + (str(k) if k else ""), mt, pos.astype(np.float32), nrm.astype(np.float32), np.asarray(p.uv, np.float32),
                         t[:, ::-1].copy() if vira else t, None, None)
            m.cull = "DISABLE"
            s.meshes.append(m)
        g = os.path.join(tmp, "s.igb")
        ec.build_static_file(g, s, swap_rb=True)
        with open(g, "rb") as fh:
            d = fh.read()
    B = Bolton(d).pontos()                       # confere no arquivo pronto
    need(abs(B.min(0) - P.min(0)).max() < .01 + 1e-4 * abs(P).max() and abs(B.max(0) - P.max(0)).max() < .01 + 1e-4 * abs(P).max(),
         "O arquivo gravado não ficou na posição pedida.")
    return d
