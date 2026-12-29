"""Ajuste de pesos de uma skin pronta, gravando SÓ os pesos dentro do próprio arquivo (sem tkinter).

Malha, texturas, segments, efeitos e esqueleto ficam byte a byte iguais. Quando um ponto passa a usar um osso que a parte
dele ainda não usava, a lista de ossos daquela parte cresce (bloco novo no fim do arquivo).

Regras: até 4 ossos por ponto, soma 1; pontos na mesma posição (costura de UV) recebem o mesmo peso; peças rígidas
(1 osso por ponto) não são editadas."""
from __future__ import annotations

import struct

import numpy as np

from galeria import anim, igb
from galeria.igbwrite import Appender

from .modelo import need


class _Leitor(igb._ModelReader):
    """O leitor da Galeria, guardando também ONDE estão os pesos e a paleta de cada malha."""

    def read(self):
        self.locais, self.paletas, self._pal = {}, {}, None
        return super().read()

    def walk(self, node, texture, color, m, anc, depth, part, palette=None):
        antes = self._pal
        if self.is_(node, "igBlendMatrixSelect"):
            for k, fd in sorted(node.type.fields.items()):
                if fd.kind == igb.OBJREF_KIND:
                    lst = self.ref(self.f(node, k))
                    if lst is not None and self.is_(lst, "igIntList"):
                        if self.f(lst, 2 + self.shift) > 0:
                            self._pal = lst
                        break
        super().walk(node, texture, color, m, anc, depth, part, palette)
        self._pal = antes

    def geometry(self, attr):
        va = next((r for r in self.refs(attr) if self.is_(r, "igVertexArray") or self.is_(r, "igVertexArray2")), None)
        mesh = super().geometry(attr)
        self.paletas[attr.id] = self._pal
        if mesh.weights is not None and va is not None:
            self.locais[attr.id] = self._onde(va, len(mesh.pos))
        return mesh

    def _onde(self, va, n):
        """(posição do 1º peso, passo, posição do 1º índice, passo, pesos por ponto, índices por ponto)"""
        s = self.shift
        if self.is_(va, "igVertexArray2"):
            got = {}
            for c in self.list_(self.ref(self.f(va, 3 + s))):
                k = self.f(c, 4 + s) if self.is_(c, "igVertexData") else 0
                if k in (5, 6) and k not in got:
                    lst = self.ref(self.f(c, 3 + s))
                    got[k] = (self.mem(self.f(lst, 4 + s)).start, self.f(lst, 2 + s) // n)
            (w, kw), (i, ki) = got[5], got[6]
            return w, kw * 4, i, ki, kw, ki
        raw = self.mem(self.f(va, 2 + s))
        fmt = self.opt(va, 6 + s, 0)
        kw, ki = (fmt >> 4) & 15, (fmt >> 8) & 15
        wr, ir = self.opt(va, 7 + s, -1), self.opt(va, 8 + s, -1)
        if raw.end - raw.start == (76 if self.version <= 5 else 80) and wr >= 0 and ir >= 0:
            return self.mem(wr).start, kw * 4, self.mem(ir).start, ki, kw, ki
        passo = (raw.end - raw.start) // n
        o = raw.start + 12 + (12 if fmt & 2 else 0) + (4 if fmt & 4 else 0)
        return o, passo, o + 4 * kw, passo, kw, ki


class Skin:
    """Skin aberta para mexer nos pesos. W = pesos por osso de TODOS os pontos (pontos x ossos com matriz)."""

    def __init__(self, dados: bytes):
        self.dados = bytes(dados)
        self.r = _Leitor(self.dados)
        self.modelo = self.r.read()
        self.sk = anim.Skeleton.from_reader(igb.Reader(self.dados))
        self.ossos = {b[2]: b[0] for b in self.sk.bones if b[2] >= 0}
        self.indice = {n: i for i, n in self.ossos.items()}
        nb = max(self.ossos) + 1
        self.partes = []                    # (malha, início, fim, editável)
        W, P, parte, n0 = [], [], [], 0
        for i, x in enumerate(self.modelo.meshes):
            loc = self.r.locais.get(x.src[1]) if x.src else None
            n = len(x.pos)
            w = np.zeros((n, nb))
            ed = False
            if loc and x.palette is not None:
                pw = np.maximum(x.weights, 0)
                for c in range(pw.shape[1]):
                    np.add.at(w, (np.arange(n), x.palette[np.clip(x.bidx[:, c], 0, len(x.palette) - 1)]), pw[:, c])
                ed = min(loc[4], loc[5]) > 1
            self.partes.append((i, n0, n0 + n, ed))
            W.append(w)
            P.append(x.pos)
            parte.append(np.full(n, i))
            n0 += n
        self.W, self.P, self.parte = np.vstack(W), np.vstack(P).astype(float), np.concatenate(parte)
        self.W0 = self.W.copy()
        self.editavel = np.concatenate([np.full(b - a, e) for _, a, b, e in self.partes])
        need(self.editavel.any(), "Esta skin não tem malha com pesos que dê para editar.")
        _, self.junto = np.unique(np.round(self.P, 3), axis=0, return_inverse=True)     # pontos na mesma posição
        self.junto = self.junto.ravel()
        self.nj = self.junto.max() + 1
        A = []
        for (_, a, _b, e), x in zip(self.partes, self.modelo.meshes):
            if e and len(x.tris):
                t = self.junto[x.tris + a]
                A += [t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]
        A = np.vstack(A)
        A = A[A[:, 0] != A[:, 1]]
        self.arestas = np.unique(np.vstack([A, A[:, ::-1]]), axis=0)
        self._desfazer: list = []
        self._base = None                   # W do começo da pincelada em andamento
        self._ki = None

    # ---- consulta
    def lista_ossos(self) -> list[tuple[str, float]]:
        """(osso, quanto da malha ele puxa) dos ossos que servem para prender, na ordem do esqueleto."""
        s = self.W[self.editavel].sum(0)
        return [(b[0], float(s[b[2]])) for b in self.sk.bones if b[2] >= 0 and not b[0].endswith(("Nub", "Footsteps"))]

    def peso(self, osso: str) -> np.ndarray:
        return self.W[:, self.indice[osso]]

    def mudou(self) -> bool:
        return not np.array_equal(self.W, self.W0)

    def lateral(self) -> tuple[int, float]:
        """(eixo esquerda/direita, posição do meio) pelas coxas ou braços do esqueleto em repouso."""
        inv = {n: np.linalg.inv(self.sk.inv[i])[3, :3] for n, i in self.indice.items()}
        for o in ("Thigh", "UpperArm", "Hand"):
            a, b = inv.get(f"Bip01 L {o}"), inv.get(f"Bip01 R {o}")
            if a is not None and b is not None:
                e = int(np.argmax(np.abs((a - b)[:2])))
                return e, float((a[e] + b[e]) / 2)
        need(False, "O esqueleto não tem os dois lados.")

    # ---- edição (sel = pontos marcados; força de 0 a 1 por ponto)
    def desfazer(self) -> bool:
        if not self._desfazer:
            return False
        self.W = self._desfazer.pop()
        self._aplicar()
        return True

    def _selecao(self, sel):
        """Estende a marca às costuras (mesma posição) e tira o que não se edita."""
        f = np.zeros(self.nj)
        np.maximum.at(f, self.junto, np.where(self.editavel, np.asarray(sel, float), 0))
        return f[self.junto] * self.editavel

    def definir(self, osso: str, valor: float, sel) -> int:
        """Peso do osso = valor nos pontos marcados; os outros ossos dividem o resto na mesma proporção."""
        s, w = self._selecao(sel), self.peso(osso)
        return self._por(osso, w + (float(valor) - w) * s, s > 0)

    def somar(self, osso: str, quanto: float, sel) -> int:
        """Soma (ou tira, se negativo) peso do osso."""
        s = self._selecao(sel)
        return self._por(osso, self.peso(osso) + float(quanto) * s, s > 0)

    def media(self, sel) -> np.ndarray:
        """Peso médio de cada osso nos pontos marcados."""
        q = np.asarray(sel) > 0
        return self.W[q].mean(0) if q.any() else np.zeros(self.W.shape[1])

    def colar(self, pesos, sel) -> int:
        """Põe os pesos copiados (um valor por osso) nos pontos marcados."""
        s, antes = self._selecao(sel), self.W.copy()
        self.W = self.W + (np.asarray(pesos) - self.W) * s[:, None]
        return self._fim(antes, s > 0)

    def _reserva(self, osso: str) -> int | None:
        """Quem recebe o peso tirado de um ponto que só tinha este osso: o pai dele no esqueleto (ou o 1º filho)."""
        B = self.sk.bones
        i = next(k for k, b in enumerate(B) if b[0] == osso)
        serve = {n for n, _ in self.lista_ossos()} - {"Bip01", "Motion", osso}
        p = B[i][1]
        while 0 <= p < len(B):
            if B[p][0] in serve:
                return self.indice[B[p][0]]
            p = B[p][1] if B[p][1] != p else -1
        return next((self.indice[b[0]] for b in B if b[1] == i and b[0] in serve), None)

    def _por(self, osso, novo, q) -> int:
        antes, b = self.W.copy(), self.indice[osso]
        q = np.where(q & self.editavel)[0]
        v = np.clip(novo[q], 0, 1)
        O = self.W[q]
        O[:, b] = 0
        so = O.sum(1) < 1e-6
        res = self._reserva(osso)
        if res is None:
            v[so] = 1
        else:
            O[so, res] = 1
        # o osso escolhido tem lugar garantido entre os que o ponto guarda; quem sai é o outro mais fraco
        ki = self._limite()[self.junto[q]] - (v > 1e-3)
        o = np.argsort(-O, 1, kind="stable")
        r = np.empty_like(o)
        np.put_along_axis(r, o, np.arange(o.shape[1])[None], 1)
        O = np.where(r < ki[:, None], O, 0)
        soma = O.sum(1)
        v[soma < 1e-9] = 1                  # a parte só guarda um osso por ponto
        O *= ((1 - v) / np.maximum(soma, 1e-9))[:, None]
        O[:, b] = v
        self.W[q] = O
        m = np.zeros(len(self.W), bool)
        m[q] = True
        return self._fim(antes, m)

    # ---- pincelada: cada movimento parte do começo dela, e o desfazer volta tudo de uma vez
    def comecar(self):
        self._base = self.W.copy()

    def pincelar(self, f):
        """f() refaz a edição a partir do começo da pincelada."""
        self.W = self._base.copy()
        return f()

    def terminar(self) -> bool:
        base, self._base = self._base, None
        if base is None or np.abs(self.W - base).max() <= 1e-6:
            return False
        self._guardar(base)
        return True

    def _guardar(self, antes):
        self._desfazer.append(antes)
        del self._desfazer[:-50]

    def passar(self, de: str | None, para: str, sel, forca: float = 1.0) -> int:
        """Passa peso de um osso (ou de todos, com de=None) para outro nos pontos marcados. Devolve quantos mudaram."""
        s = self._selecao(sel) * forca
        b = self.indice[para]
        need(de != para, "Escolha dois ossos diferentes.")
        antes = self.W.copy()
        if de is None:
            q = 1 - self.W[:, b]
            self.W = self.W * (1 - s[:, None])
            self.W[:, b] = antes[:, b] + q * s
        else:
            v = self.W[:, self.indice[de]] * s
            self.W[:, self.indice[de]] -= v
            self.W[:, b] += v
        return self._fim(antes, s > 0)

    def suavizar(self, sel, forca: float = 1.0, vezes: int = 3) -> int:
        """Mistura cada ponto marcado com os vizinhos."""
        s = self._selecao(sel) * forca
        antes = self.W.copy()
        cont = np.bincount(self.junto[self.editavel], minlength=self.nj)
        U = np.zeros((self.nj, self.W.shape[1]))
        np.add.at(U, self.junto[self.editavel], self.W[self.editavel])
        U /= np.maximum(cont, 1)[:, None]
        su = np.zeros(self.nj)
        np.maximum.at(su, self.junto, s)
        a, b = self.arestas[su[self.arestas[:, 0]] > 0].T      # só o que muda (o pincel chama isto a cada movimento)
        viz = np.bincount(a, minlength=self.nj)
        for _ in range(vezes):
            M = np.zeros_like(U)
            np.add.at(M, a, U[b])
            M = np.where(viz[:, None] > 0, M / np.maximum(viz, 1)[:, None], U)
            U = U + (M - U) * (su * .6)[:, None]
        q = s > 0
        self.W[q] = U[self.junto[q]]
        return self._fim(antes, q)

    def espelhar(self, de: str = "L", sel=None) -> int:
        """Copia os pesos de um lado do corpo para o outro (L = esquerdo do personagem), trocando os ossos L/R."""
        e, meio = self.lateral()
        inv = np.linalg.inv(self.sk.inv[self.indice["Bip01 L Thigh" if "Bip01 L Thigh" in self.indice else "Bip01 L Hand"]])[3, e]
        lado = (1 if inv > meio else -1) * (1 if de == "L" else -1)
        x = (self.P[:, e] - meio) * lado
        tol = max(.05, .004 * float(np.ptp(self.P[:, 2])))
        fonte = np.where(self.editavel & (x > tol))[0]
        alvo = np.where(self.editavel & (x < -tol) & (self._selecao(sel) > 0 if sel is not None else True))[0]
        need(len(fonte) and len(alvo), "Não há pontos dos dois lados para espelhar.")
        Q = self.P[alvo].copy()
        Q[:, e] = 2 * meio - Q[:, e]
        d, i = _mais_perto(self.P[fonte], Q)
        ok = d < 6 * tol
        troca = np.arange(self.W.shape[1])
        for n, k in self.indice.items():
            o = n.replace(" L ", " \0 ").replace(" R ", " L ").replace(" \0 ", " R ")
            if o in self.indice:
                troca[k] = self.indice[o]
        antes = self.W.copy()
        self.W[alvo[ok]] = self.W[fonte[i[ok]]][:, troca]
        q = np.zeros(len(self.W), bool)
        q[alvo[ok]] = True
        return self._fim(antes, q)

    def _fim(self, antes, q) -> int:
        """Até 4 ossos por ponto (ou o que a parte guarda), soma 1, costura igual; guarda para o desfazer."""
        ki = self._limite()
        q = q & self.editavel
        U = self.W[q]
        o = np.argsort(-U, 1, kind="stable")
        r = np.empty_like(o)
        np.put_along_axis(r, o, np.arange(o.shape[1])[None], 1)
        U = np.where((r < ki[self.junto[q]][:, None]) & (U > 1e-3), U, 0)
        U /= np.maximum(U.sum(1, keepdims=True), 1e-9)
        self.W[q] = U
        mud = np.abs(self.W - antes).max(1) > 1e-6
        if self._base is not None:
            self._aplicar()
        elif mud.any():
            self._guardar(antes)
            self._aplicar()
        return int(mud.sum())

    def _limite(self):
        """Quantos ossos cada nó pode guardar."""
        if self._ki is None:
            k = np.full(len(self.W), 4)
            for (_, a, b, e), x in zip(self.partes, self.modelo.meshes):
                if e:
                    loc = self.r.locais[x.src[1]]
                    k[a:b] = min(4, loc[4], loc[5])
            self._ki = np.full(self.nj, 4)
            np.minimum.at(self._ki, self.junto[self.editavel], k[self.editavel])      # costura entre partes: vale a menor
        return self._ki

    def _aplicar(self):
        """Leva W para as malhas em memória (para a prévia animar com os pesos novos)."""
        for (_, a, b, e), x in zip(self.partes, self.modelo.meshes):
            if e:
                x.weights, x.bidx, x.palette = self._montar(a, b, x)

    def _montar(self, a, b, x):
        loc = self.r.locais[x.src[1]]
        k = min(4, loc[4], loc[5])
        W = self.W[a:b]
        o = np.argsort(-W, 1, kind="stable")[:, :k]
        w = np.take_along_axis(W, o, 1)
        w = w / np.maximum(w.sum(1, keepdims=True), 1e-9)
        pal = [int(v) for v in self._pal0(x)]
        pos = {v: i for i, v in reversed(list(enumerate(pal)))}
        for v in np.unique(o[w > 0]):
            if int(v) not in pos:
                pos[int(v)] = len(pal)
                pal.append(int(v))
        lk = np.zeros(self.W.shape[1], int)
        for v, i in pos.items():
            lk[v] = i
        return w, np.where(w > 0, lk[o], 0), np.array(pal, np.int64)

    def _pal0(self, x):
        lst = self.r.paletas[x.src[1]]
        s = self.r.shift
        return np.frombuffer(self.dados, "<i4", self.r.f(lst, 2 + s), self.r.mem(self.r.f(lst, 4 + s)).start)

    # ---- gravar
    def salvar(self) -> bytes:
        """Bytes novos do arquivo. Só pontos que mudaram são regravados."""
        if not self.mudou():
            return self.dados
        out = bytearray(self.dados)
        s = self.r.shift
        cresce: dict = {}                   # paleta (registro) -> ossos
        mud = np.abs(self.W - self.W0).max(1) > 1e-6
        trab = []
        for (_, a, b, e), x in zip(self.partes, self.modelo.meshes):
            if not e or not mud[a:b].any():
                continue
            lst = self.r.paletas[x.src[1]]
            pal = cresce.setdefault(lst.id, [int(v) for v in self._pal0(x)])
            w, _, _ = self._montar(a, b, x)
            o = np.argsort(-self.W[a:b], 1, kind="stable")[:, :w.shape[1]]
            for v in np.unique(o[(w > 0) & mud[a:b][:, None]]):
                if int(v) not in pal:
                    pal.append(int(v))
            need(len(pal) <= 255, "Ossos demais numa parte só.")
            trab.append((x, a, w, o, lst.id))
        for x, a, w, o, lid in trab:
            pal = cresce[lid]
            lk = {v: i for i, v in reversed(list(enumerate(pal)))}
            pw, sw, pi, si, kw, ki = self.r.locais[x.src[1]]
            for i in np.where(mud[a:a + len(w)])[0]:
                vw, vi = np.zeros(kw), np.zeros(ki, int)
                vw[:w.shape[1]] = w[i]
                vi[:w.shape[1]] = [lk[int(v)] if p > 0 else 0 for v, p in zip(o[i], w[i])]
                struct.pack_into(f"<{kw}f", out, pw + int(i) * sw, *vw)
                struct.pack_into(f"<{ki}B", out, pi + int(i) * si, *vi)
        novos = {k: v for k, v in cresce.items() if len(v) > self.r.f(self.r.records[k], 2 + s)}
        out = bytes(out)
        if novos:
            ap = Appender(out)
            for k, v in novos.items():
                lst = ap.rec(k)
                mem = ap.add_mem(ap.r.f(lst, 4 + s), struct.pack(f"<{len(v)}i", *v))
                ap.patch_int(lst, 2 + s, len(v))
                ap.patch_int(lst, 3 + s, len(v))
                ap.patch_int(lst, 4 + s, mem)
            out = ap.build()
        self._conferir(out)
        return out

    def _conferir(self, novo: bytes):
        """Relê o que vai ser gravado: os pesos têm de ser os da tela e o resto não pode ter mudado."""
        n = Skin(novo)
        need(len(n.W) == len(self.W) and np.array_equal(n.P, self.P), "A conferência falhou: a malha mudou. Nada foi gravado.")
        need(np.abs(n.W - self.W).max() < 2e-3, "A conferência falhou: os pesos lidos de volta são outros. Nada foi gravado.")


def _mais_perto(A, B, bloco=512):
    """Para cada ponto de B, distância e índice do mais perto em A."""
    d, i = np.empty(len(B)), np.empty(len(B), int)
    for k in range(0, len(B), bloco):
        q = ((B[k:k + bloco, None] - A[None]) ** 2).sum(2)
        i[k:k + bloco] = q.argmin(1)
        d[k:k + bloco] = np.sqrt(q.min(1))
    return d, i
