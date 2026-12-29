"""Freedom Force: animações .kf com o esqueleto do character.nif, sem Blender nem tkinter.

Duas versões do formato: 4.0.0.2 (Freedom Force) e 10.1.0.0 (Freedom Force vs The 3rd Reich).
`ler(arquivo)` devolve o mesmo dicionário que o Blender devolve para um FBX: ossos, rep e poses (matrizes no mundo)."""
from __future__ import annotations

import os
import re
import struct

import numpy as np

from .modelo import ErroConversao, need

FF1, FF2 = 0x04000002, 0x0A010000
_NZ = re.compile(rb"[^\0]")
_NOS = {"NiNode", "NiBillboardNode", "NiLODNode", "NiSwitchNode"}


def _versao(d: bytes, arq: str) -> tuple[int, int]:
    p = d.find(b"\n", 0, 80) + 1
    need(p and len(d) > p + 20 and b"File Format" in d[:p], f"{os.path.basename(arq)} não é um arquivo do Freedom Force.")
    v, = struct.unpack_from("<I", d, p)
    need(v in (FF1, FF2), f"{os.path.basename(arq)} é de uma versão que não conheço ({'.'.join(map(str, v.to_bytes(4, 'big')))}).")
    return v, p + 4


def _tipos(d: bytes, p: int) -> tuple[list[str], int]:
    """Cabeçalho da 10.1.0.0: o tipo de cada bloco."""
    for q in (p, p + 1):                        # alguns têm um byte a mais aqui
        nb, nt = struct.unpack_from("<IH", d, q + 4)
        if 0 < nb < 60000 and 0 < nt < 200:
            break
    else:
        raise ErroConversao("O cabeçalho do arquivo está estragado.")
    p, ts = q + 10, []
    for _ in range(nt):
        n, = struct.unpack_from("<I", d, p)
        ts.append(d[p + 4:p + 4 + n].decode("latin1"))
        p += 4 + n
    return [ts[i & 0x7fff] for i in struct.unpack_from("<%dH" % nb, d, p)], p + 2 * nb + 4


class KF:
    """Sequências de um .kf: {nome: dict(trilhas={osso: dado}, textos=[(segundos, marca)], ini, fim)}."""

    def __init__(self, arq: str):
        with open(arq, "rb") as f:
            self.d = f.read()
        self.v, self.p = _versao(self.d, arq)
        self.b: list[tuple[str, dict]] = []
        try:
            if self.v == FF1:
                tipos = [None] * self._u("I")[0]
            else:
                tipos, self.p = _tipos(self.d, self.p)
            for t in tipos:
                if t is None:
                    t = self._txt()
                else:
                    self.p += 4
                le = {"NiSequenceStreamHelper": self._helper, "NiControllerSequence": self._seq, "NiStringExtraData": self._string,
                      "NiTextKeyExtraData": self._textos, "NiKeyframeController": self._ctl, "NiKeyframeData": self._dado}.get(t)
                need(le, f"{os.path.basename(arq)} tem uma parte que não conheço ({t}).")
                self.b.append((t, le()))
            self._u("%dI" % self._u("I")[0])
            need(self.p == len(self.d), f"{os.path.basename(arq)} não foi lido até o fim.")
            self.seq = self._sequencias()
        except (struct.error, IndexError, KeyError, TypeError, OverflowError):
            raise ErroConversao(f"{os.path.basename(arq)} está incompleto ou estragado.") from None

    def _u(self, f):
        r = struct.unpack_from("<" + f, self.d, self.p)
        self.p += struct.calcsize("<" + f)
        return r

    def _txt(self):
        n, = self._u("I")
        need(n < 4000 and self.p + n <= len(self.d), "O arquivo .kf está incompleto ou estragado.")
        self.p += n
        return self.d[self.p - n:self.p].decode("latin1")

    def _helper(self):
        return dict(nome=self._txt(), extra=self._u("i")[0], ctl=self._u("i")[0])

    def _seq(self):
        n = self._txt()
        self._txt()
        t, k = self._u("iI")
        return dict(nome=n, textos=t, ctl=[(self._txt(), self._u("i")[0]) for _ in range(k)])

    def _string(self):
        return dict(prox=self._u("iI")[0], txt=self._txt())

    def _textos(self):
        prox = self._u("iI")[0] if self.v == FF1 else (self._txt(), -1)[1]
        return dict(prox=prox, chaves=[(self._u("f")[0], self._txt().strip().lower()) for _ in range(self._u("I")[0])])

    def _ctl(self):
        prox, _, _, _, ini, fim, _, dado = self._u("iHffffii")
        return dict(prox=prox, ini=ini, fim=fim, dado=dado)

    def _grupo(self, c, giro=False):
        """(tipo, chaves: tempo + valores). Giro por eixos (tipo 4) = três grupos."""
        n, = self._u("I")
        if not n:
            return None
        t, = self._u("I")
        if giro and t == 4:
            self._u("f")
            return 4, [self._grupo(1) for _ in range(3)]
        w = 1 + c + {1: 0, 2: 0 if giro else 2 * c, 3: 3, 5: 0}[t]
        need(self.p + 4 * n * w <= len(self.d), "O arquivo .kf está incompleto ou estragado.")
        a = np.frombuffer(self.d, "<f4", n * w, self.p).reshape(n, w).astype(float)
        self.p += 4 * n * w
        return t, a

    def _dado(self):
        return dict(rot=self._grupo(4, True), pos=self._grupo(3), esc=self._grupo(1))

    def _sequencias(self):
        R: dict = {}
        for t, b in self.b:
            if t == "NiControllerSequence":
                tx = self.b[b["textos"]][1]["chaves"] if b["textos"] >= 0 else []
                L = b["ctl"]
            elif t == "NiSequenceStreamHelper":         # nomes e controles em duas filas paralelas
                e, c, tx, L = b["extra"], b["ctl"], [], []
                if e >= 0 and self.b[e][0] == "NiTextKeyExtraData":
                    tx, e = self.b[e][1]["chaves"], self.b[e][1]["prox"]
                while c >= 0 and e >= 0:
                    L.append((self.b[e][1]["txt"], c))
                    e, c = self.b[e][1]["prox"], self.b[c][1]["prox"]
            else:
                continue
            tr, ini, fim = {}, [], []
            for n, c in L:
                k = self.b[c][1] if c >= 0 else None
                if k and k["dado"] >= 0:
                    tr[n] = self.b[k["dado"]][1]
                    ini.append(k["ini"])
                    fim.append(k["fim"])
            if tr:
                R.setdefault(b["nome"], dict(trilhas=tr, textos=tx, ini=min(ini), fim=max(fim)))
        return R


class Nif:
    """Só os nós (ossos) de um .nif: nome, T, R e pai."""

    def __init__(self, arq: str):
        with open(arq, "rb") as f:
            self.d = f.read()
        self.v, p = _versao(self.d, arq)
        self.nos: dict[int, dict] = {}
        try:
            self._ler1(p) if self.v == FF1 else self._ler2(p)
        except (struct.error, IndexError):
            pass
        need(any(b["nome"] == "Bip01" for b in self.nos.values()), f"Não achei o esqueleto (Bip01) em {os.path.basename(arq)}.")
        self.pai = {c: i for i, b in self.nos.items() for c in b["filhos"] if c in self.nos}

    def _ler1(self, p):
        """4.0.0.2: o nome do tipo vem escrito antes de cada bloco."""
        nb, = struct.unpack_from("<I", self.d, p)
        L = []
        for m in re.finditer(rb"([\x06-\x28])\0\0\0(?=[A-Z][a-zA-Z]{3})", self.d[p + 4:]):
            a, k = p + 4 + m.end(), m.group(1)[0]
            w = self.d[a:a + k]
            if re.fullmatch(rb"(Ni|RootC|Avoid|FF|Bip)[A-Za-z0-9]+", w) and not w.startswith(b"Bip"):
                L.append((w.decode(), a + k))
        need(len(L) == nb, "Não consegui separar as partes do .nif.")
        self.n = nb
        for i, (t, q) in enumerate(L):
            r = self._no(q) if t in _NOS else None
            if r:
                self.nos[i] = r

    def _ler2(self, p):
        """10.1.0.0: sem tamanho dos blocos; procura o próximo nó que faz sentido."""
        tipos, p = _tipos(self.d, p)
        self.n = len(tipos)
        for i, t in enumerate(tipos):
            if t not in _NOS:
                continue
            q = p - 1
            while (q := self.d.find(b"\0\0\0\0", q + 1)) >= 0:
                if not self.d.count(0, q, q + 64) < 64:         # trecho zerado: pula até perto do fim dele
                    m = _NZ.search(self.d, q)
                    q = max(q, (m.start() if m else len(self.d)) - 20)
                try:
                    r = self._no(q + 4)
                except struct.error:
                    r = None
                if r:
                    self.nos[i], p = r, r["fim"]
                    break

    def _refs(self, p):
        k, = struct.unpack_from("<I", self.d, p)
        if k > 2000:
            return None
        r = struct.unpack_from("<%di" % k, self.d, p + 4)
        return (r, p + 4 + 4 * k) if all(-1 <= x < self.n for x in r) else None

    def _no(self, p):
        d, u = self.d, struct.unpack_from
        n, = u("<I", d, p)
        if n > 120 or any(c < 32 and c != 9 for c in d[p + 4:p + 4 + n]):
            return None
        nome, p = d[p + 4:p + 4 + n].decode("latin1"), p + 4 + n
        if self.v == FF1:
            p += 8
        else:
            r = self._refs(p)
            if not r or len(r[0]) > 40 or not -1 <= u("<i", d, r[1])[0] < self.n:
                return None
            p = r[1] + 4
        T, R = np.array(u("<3f", d, p + 2)), np.array(u("<9f", d, p + 14)).reshape(3, 3)
        e, = u("<f", d, p + 50)
        if self.v == FF1 and 1e-6 < (k := abs(np.linalg.det(R))) < 1e6:     # alguns trazem a escala dentro da rotação
            R = R / k ** (1 / 3)
        if not ((1e-4 < e < 1e4 or e == 0 and n) and np.isfinite(T).all() and np.isfinite(R).all() and abs(R @ R.T - np.eye(3)).max() < .02):
            return None                                         # escala 0 com nome vale: é peça escondida
        r = self._refs(p + 54 + 12 * (self.v == FF1))
        if not r or self.v == FF1 and u("<I", d, r[1])[0]:      # caixa de colisão: não usada nestes arquivos
            return None
        f = self._refs(r[1] + 4)
        g = f and self._refs(f[1])
        return dict(nome=nome, T=T, R=R, filhos=f[0], fim=g[1]) if g else None


def achar_par(arq: str) -> tuple[str, str]:
    """(kf, nif) a partir de qualquer um dos dois. O esqueleto fica em character.nif, na mesma pasta ou numa skin."""
    arq = os.path.abspath(arq)
    d, e = os.path.dirname(arq), os.path.splitext(arq)[1].lower()

    def perto(pasta, ext, nome):
        L = [os.path.join(pasta, x) for x in sorted(os.listdir(pasta)) if x.lower().endswith(ext)]
        return next((x for x in L if os.path.basename(x).lower() == nome), L[0] if len(L) == 1 else None)
    cima = [d]
    while len(cima) < 4 and os.path.basename(cima[-1]).lower() != "skins" and os.path.dirname(cima[-1]) != cima[-1]:
        cima.append(os.path.dirname(cima[-1]))
    if os.path.basename(cima[-1]).lower() == "skins":
        cima.append(os.path.dirname(cima[-1]))
    else:
        cima = [d]                                              # fora de uma pasta de personagem: não procura acima
    if e == ".nif":
        r = next((x for p in cima if (x := perto(p, ".kf", "keyframes.kf"))), None)
        need(r, "Não achei o keyframes.kf deste personagem. Ele fica na mesma pasta do character.nif.")
        return r, arq
    r = next((x for p in cima if (x := perto(p, ".nif", "character.nif"))), None)
    if not r:
        sk = next((os.path.join(d, x) for x in os.listdir(d) if x.lower() == "skins" and os.path.isdir(os.path.join(d, x))), None)
        ps = sorted((x for x in os.listdir(sk) if os.path.isdir(os.path.join(sk, x))), key=lambda x: (x.lower() != "standard", x.lower())) if sk else []
        r = next((x for p in ps if (x := perto(os.path.join(sk, p), ".nif", "character.nif"))), None)
    need(r, "Não achei o character.nif deste personagem. O .kf só tem os movimentos; o esqueleto está no .nif, na mesma pasta ou em skins.")
    return arq, r


def _giros(q):
    w, x, y, z = (q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-12)).T
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 2 * (x * y + z * w), 1 - 2 * (x * x + z * z),
                     2 * (y * z - x * w), 2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], 1).reshape(-1, 3, 3)


def _amostra(a, ts):
    """Quaternions (tempo, w, x, y, z) nos tempos pedidos, pelo caminho mais curto."""
    t, q = a[:, 0], a[:, 1:5] / np.maximum(np.linalg.norm(a[:, 1:5], axis=1, keepdims=True), 1e-12)
    if len(q) == 1:
        return np.repeat(q, len(ts), 0)
    s = np.sign((q[1:] * q[:-1]).sum(1))
    q = q * np.r_[1., np.cumprod(np.where(s < 0, -1., 1.))][:, None]
    j = np.clip(np.searchsorted(t, ts, "right") - 1, 0, len(t) - 2)
    u = np.clip((ts - t[j]) / np.maximum(t[j + 1] - t[j], 1e-9), 0, 1)[:, None]
    w = np.arccos(np.clip((q[j] * q[j + 1]).sum(1, keepdims=True), -1, 1))
    n = np.sin(w)
    ok = n > 1e-4
    n = np.where(ok, n, 1)
    return np.where(ok, np.sin((1 - u) * w) / n, 1 - u) * q[j] + np.where(ok, np.sin(u * w) / n, u) * q[j + 1]


def _eixos(g, ts):
    """Giro guardado como três ângulos (X, depois Y, depois Z)."""
    a = [np.interp(ts, k[1][:, 0], k[1][:, 1]) if k else np.zeros(len(ts)) for k in g]
    M = np.tile(np.eye(3), (len(ts), 1, 1))
    for e, (i, j) in enumerate(((1, 2), (2, 0), (0, 1))):
        r = np.tile(np.eye(3), (len(ts), 1, 1))
        r[:, i, i] = r[:, j, j] = np.cos(a[e])
        r[:, j, i], r[:, i, j] = np.sin(a[e]), -np.sin(a[e])
        M = r @ M
    return M


def ler(arq: str, fps: int = 30) -> dict:
    kf, nif = achar_par(arq)
    n, S = Nif(nif), KF(kf).seq
    need(S, "Este .kf não tem animações.")
    vis, L = [], [i for i in n.nos if i not in n.pai]           # pais antes dos filhos
    while L:
        i = L.pop(0)
        vis.append(i)
        L += [c for c in n.nos[i]["filhos"] if n.pai.get(c) == i and c not in vis]
    ossos = [i for i in vis if n.nos[i]["nome"].startswith("Bip01") and "Footsteps" not in n.nos[i]["nome"]]
    vistos = set()
    ossos = [i for i in ossos if not (n.nos[i]["nome"] in vistos or vistos.add(n.nos[i]["nome"]))]
    precisa = set(ossos)
    for i in ossos:
        while (i := n.pai.get(i)) is not None:
            precisa.add(i)
    vis = [i for i in vis if i in precisa]
    ix = {i: j for j, i in enumerate(vis)}
    sai = [ix[i] for i in ossos]

    def mundo(q, ts):
        W = np.tile(np.eye(4), (len(ts), len(vis), 1, 1))
        for j, i in enumerate(vis):
            b, t = n.nos[i], q and q["trilhas"].get(n.nos[i]["nome"])
            R, T = b["R"][None], b["T"][None]
            if t and t["rot"]:
                R = _eixos(t["rot"][1], ts) if t["rot"][0] == 4 else _giros(_amostra(t["rot"][1], ts))
            if t and t["pos"]:
                a = t["pos"][1]
                T = np.stack([np.interp(ts, a[:, 0], a[:, c]) for c in (1, 2, 3)], 1)
            if i in n.pai:
                P = W[:, ix[n.pai[i]]]
                R, T = P[:, :3, :3] @ R, (P[:, :3, :3] @ T[..., None])[..., 0] + P[:, :3, 3]
            W[:, j, :3, :3], W[:, j, :3, 3] = R, T
        return W[:, sai]
    poses, marcas = {}, {}
    for k, q in S.items():
        if "Bip01" not in q["trilhas"] or q["fim"] <= q["ini"]:
            continue
        k = re.sub(r"[^a-z0-9_]+", "_", k.strip().lower())
        ts = np.linspace(q["ini"], q["fim"], max(2, int(round((q["fim"] - q["ini"]) * fps)) + 1))
        poses[k] = mundo(q, ts)
        marcas[k] = [((t - q["ini"]) / (q["fim"] - q["ini"]), x) for t, x in q["textos"]]
    return dict(ossos=[n.nos[i]["nome"] for i in ossos], rep=mundo(None, np.zeros(1))[0], poses=poses, marcas=marcas, fps=fps)
