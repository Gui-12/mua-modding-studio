"""Animações do Marvel Future Fight -> MUA (perfil "mff"). Abre sozinho por animacoes.Clipes(arquivo, "mff"). Sem tkinter.

O esqueleto é o mesmo Biped do DC Unchained. O que muda: o nome dos clipes, golpes gravados longe do centro ou voando para fora da
tela, e principalmente as mãos. Os dedos do MFF vêm de três jeitos, e copiar o giro virava os dedos para trás nas skins do MUA:
  - duas juntas por dedo, que passam do punho completo ou abrem demais para trás -> limites de `_dedos2`;
  - um osso só para os quatro dedos, que fecha dobrando de 106 a 219 graus numa junta (no MUA essa junta vai até uns 90);
  - ossos sem nome de Biped (Bone_L_Finger_ori, no Iron Man).
Nos dois últimos a mão vai da aberta ao punho conforme o quanto o dedo original dobrou."""
from __future__ import annotations

import re

import numpy as np

from . import dependencias as dep
from . import pes
from .animacoes import Clipes, _t, orto

ABRE, FECHA = -20.0, 92.0           # quanto a primeira junta dos dedos abre e fecha
PONTA = (-5.0, 123.0)
LADO, POLEGAR = 20.0, 45.0          # folga para o lado, e do polegar em volta da pose esperada
LONGE, ALTO = 150.0, 190.0          # até onde o corpo pode ir (o original voa para fora da tela)
ESCONDIDO = -20.0                   # quadril abaixo disso: fora da tela, numa cena
JUNTAS = ("Finger0", "Finger01", "Finger1", "Finger11")
ESPELHO = np.array([[1, 1, -1], [1, 1, -1], [-1, -1, 1.]])
# mão aberta: a do disparo do Iron Man. A direita é a esquerda espelhada em Z
ABERTA = {"Finger0": np.array([[0.5634, 0.36, 0.7436], [0.4822, 0.5876, -0.6498], [-0.6708, 0.7247, 0.1575]]),
          "Finger01": np.array([[0.9394, -0.3429, 0], [0.3429, 0.9394, 0], [0, 0, 1]]),
          "Finger1": np.array([[0.9659, 0.225, 0.128], [-0.2103, 0.9704, -0.1186], [-0.1509, 0.0877, 0.9847]]),
          "Finger11": np.array([[0.9394, -0.3429, 0], [0.3429, 0.9394, 0], [0, 0, 1]])}


def _eixo(e, a):
    """Giro de a (radianos) em volta de e, quadro a quadro."""
    K = np.zeros((len(e), 3, 3))
    K[:, 0, 1], K[:, 0, 2], K[:, 1, 2] = -e[:, 2], e[:, 1], -e[:, 0]
    K -= _t(K)
    return np.eye(3) + np.sin(a)[:, None, None] * K + (1 - np.cos(a))[:, None, None] * K @ K


def _rz(graus):
    return _eixo(np.tile([0, 0, 1.], (len(graus), 1)), np.radians(graus))


def _dobra(M):
    """Dobra do dedo em graus, sem pular de 180 para -180 no meio do clipe."""
    z = np.degrees(np.unwrap(np.arctan2(M[:, 1, 0], M[:, 0, 0])))
    return z - 360 * np.floor((np.median(z) + 90) / 360)


def _mistura(A, B, t):
    """De A (t=0) a B (t=1) pelo caminho mais curto. A e B: uma matriz ou uma por quadro."""
    rq, n = dep.addon("export_core").rot_to_quat, len(t)
    u, v = (np.broadcast_to([rq(x) for x in (m if m.ndim == 3 else m[None])], (n, 4)).astype(float) for m in (A, B))
    v = np.where((u * v).sum(1, keepdims=True) < 0, -v, v)
    w = np.arccos(np.clip((u * v).sum(1, keepdims=True), -1, 1))
    t, s = np.asarray(t, float)[:, None], np.where(w < 1e-3, 1, np.sin(w))
    q = np.where(w < 1e-3, u * (1 - t) + v * t, (u * np.sin((1 - t) * w) + v * np.sin(t * w)) / s)
    return pes.q2r(q / np.linalg.norm(q, axis=1, keepdims=True))


def _so_dobra(M, novo):
    """O mesmo dedo com a dobra trocada por `novo` e o desvio para o lado limitado."""
    m = M[:, :, 2]
    e = np.c_[-m[:, 1], m[:, 0], np.zeros(len(m))]
    n = np.linalg.norm(e, axis=1)
    e = np.where(n[:, None] < 1e-6, [1., 0, 0], e / np.maximum(n, 1e-6)[:, None])
    return _eixo(e, np.minimum(np.arccos(np.clip(m[:, 2], -1, 1)), np.radians(LADO))) @ _rz(novo)


def _perto(M, G, lim):
    """M sem se afastar de G mais que `lim` graus."""
    D = _t(G) @ M
    a = np.degrees(np.arccos(np.clip((np.trace(D, axis1=1, axis2=2) - 1) / 2, -1, 1)))
    k = np.where(a > lim, lim * np.clip((180 - a) / 60, 0, 1) / np.maximum(a, 1e-6), 1)
    return np.where((a > lim)[:, None, None], _mistura(G, M, k), M)


def _freio(u, lim):
    """Igual até 60% do limite; depois desacelera até ele."""
    k = .6 * lim
    return np.where(u <= k, u, k + (lim - k) * np.tanh((u - k) / (lim - k)))


def nomes(P: dict) -> dict:
    """"hero_punisher@skill07-01" -> "skill07_01"."""
    r = {}
    for k, p in P.items():
        n = re.sub(r"[^a-z0-9]+", "_", k.split("|")[-1].split("@")[-1].lower()).strip("_")
        r[n if n not in r else re.sub(r"[^a-z0-9]+", "_", k.lower())] = p
    return r


def preparar_modelo(d: dict) -> dict:
    """O modelo com cada arma ligada ao seu osso. No MFF a arma é uma malha sem peso nenhum, parada onde o osso dela
    (Bone_weapon01, filho da mão) está em repouso; é essa posição que diz qual é de qual."""
    poses = {}
    for k, p in nomes(d["amostras"]).items():            # a pose de combate, com a arma na mão, vale mais que as outras
        poses[{"wait": "idle002"}.get(k, k)] = p
    d = dict(d, amostras=poses, malhas=[dict(q) for q in d["malhas"]], nomes_arma={})
    rep, ix = np.asarray(d["rep"], float), {b: i for i, b in enumerate(d["ossos"])}
    com = {b for q in d["malhas"] for g in q["w"] for b, v in g if v > 0}
    mao = {b for b, a in zip(d["ossos"], d["pai"]) if a and re.fullmatch(r"Bip001 [LR] Hand", a)}
    vagos = [b for b in d["ossos"] if b not in com and not b.startswith("Bip00") and (b in mao or re.search("weapon|_wp|^prop", b, re.I))]
    alto = max(np.ptp(np.vstack([q["P"] for q in d["malhas"] if any(q["w"])] or [[[0, 0, 0]]]), axis=0)[2], 1e-6)
    for q in d["malhas"]:
        if any(q["w"]) or not len(q["P"]):
            continue
        c = np.asarray(q.get("org", np.mean(q["P"], 0)), float)
        b = min(vagos, key=lambda b: np.linalg.norm(rep[ix[b]][:3, 3] - c), default=None)
        if b is None or np.linalg.norm(rep[ix[b]][:3, 3] - c) > .2 * alto:
            continue
        q["w"] = [[(b, 1.0)]] * len(q["P"])
        d["nomes_arma"].setdefault(b, re.sub(r"[^a-z0-9]+", "_", q["n"].lower()).strip("_"))
    return d


class ClipesMff(Clipes):
    def __init__(self, arquivo: str, perfil: str = "mff", bruto: dict | None = None):
        import os
        d = bruto or dep.rodar_blender("extrai", dict(arquivo=os.path.abspath(arquivo), malhas=False, poses="tudo"))
        # segundo corpo no mesmo arquivo (Darkchild da Magik): fica só o principal
        i = [i for i, b in enumerate(d["ossos"]) if not (b.startswith("Bip002") and "Bip001" in d["ossos"])]
        self._pai = {d["ossos"][k]: d["pai"][k] for k in i}
        d = dict(d, ossos=[d["ossos"][k] for k in i], rep=np.asarray(d["rep"])[i], poses={k: p[:, i] for k, p in nomes(d["poses"]).items() if len(p) >= 4})
        super().__init__(arquivo, "unchained", d)       # daqui para a frente segue as regras do Unchained
        C = self.C
        self.copias = frozenset(k for k in C if k.endswith("_cam") and k[:-4] in C)
        self.alto = next((C[k]["pos"][0, 2] for k in ("wait", "idle", "walk") if k in C), next(iter(C.values()))["pos"][0, 2])
        for k in C:
            C[k] = self._enquadra(k, C[k])

    # ---- mãos
    def _mitene(self, P, rep, ix):
        """Descobre o tipo de mão: self.tipo = "dois", "um", "ori" ou "" (sem dedos, fica o punho de fábrica)."""
        self.tipo, self.cheio, self.osso = "", 130.0, {}
        if any(f"Bip01 {s} Hand" not in ix for s in "LR"):
            return None
        if all(f"Bip01 {s} Finger1" in ix for s in "LR"):
            self.tipo = "dois" if all(f"Bip01 {s} Finger11" in ix for s in "LR") else "um"
            self.osso = {s: ix[f"Bip01 {s} Finger1"] for s in "LR"}
        else:
            for s in "LR":                       # dos ossos soltos na mão, o dos quatro dedos é o menos afastado para o lado
                h = ix[f"Bip01 {s} Hand"]
                c = [ix[b] for b, a in self._pai.items() if a in (f"Bip001 {s} Hand", f"Bip01 {s} Hand") and "finger" in b.lower() and b in ix]
                if c:
                    self.osso[s] = min(c, key=lambda i: abs((rep[i][:3, 3] - rep[h][:3, 3]) @ orto(rep[[h], :3, :3])[0][:, 2]))
            self.tipo = "ori" if len(self.osso) == 2 else ""
        self.zero = {}
        for s, i in self.osso.items():
            h = ix[f"Bip01 {s} Hand"]
            self.zero[s] = (orto(rep[[h], :3, :3])[0].T @ orto(rep[[i], :3, :3])[0]).T if self.tipo == "ori" else np.eye(3)
        if self.tipo in ("um", "ori"):           # cada modelo fecha o punho num ângulo: vale o que ele mais usa
            z = np.concatenate([self._fecho(p.astype(float), ix, s) for p in P.values() for s in "LR"])
            self.cheio = float(np.clip(np.percentile(z, 90), 105, 145))
        return None

    def _fecho(self, p, ix, s):
        return _dobra(_t(orto(p[:, ix[f"Bip01 {s} Hand"], :3, :3])) @ orto(p[:, self.osso[s], :3, :3]) @ self.zero[s])

    def _pose(self, s, f, t):
        """Da mão aberta (0) ao punho (1)."""
        return _mistura(ABERTA[f] * (ESPELHO if s == "R" else 1), self.PUN[f"Bip01 {s} {f}"], t)

    def _maos(self, p, ix):
        if not self.tipo:
            return {}
        D = {}
        for s in "LR":
            z = self._fecho(p, ix, s)
            D.update({f"Bip01 {s} {f}": m for f, m in (self._dedos2(p, ix, s, z) if self.tipo == "dois" else
                      {f: self._pose(s, f, np.clip(z / self.cheio, 0, 1)) for f in JUNTAS}).items()})
            self._recolhida(p, ix, s, D)
        return D

    def _dedos2(self, p, ix, s, z):
        def L(f):
            a, b = self.PA[f"Bip01 {s} {f}"], f"Bip01 {s} {f}"
            return _t(orto(p[:, ix[a], :3, :3])) @ orto(p[:, ix[b], :3, :3]) if a in ix and b in ix else None
        t, r = np.clip(z / 85, 0, 1), {}
        r["Finger1"] = _so_dobra(L("Finger1"), np.clip(z, ABRE, FECHA))
        pt = L("Finger11")                       # o que passou da primeira junta vai para a ponta, e punho não fica com a ponta reta
        r["Finger11"] = _rz(np.clip(np.maximum(_dobra(pt) + np.maximum(z - FECHA, 0), np.clip((z - 45) * 1.2, 0, 70)), *PONTA))
        for f in ("Finger0", "Finger01"):
            m, g = L(f), self._pose(s, f, t)
            r[f] = g if m is None else _perto(m, g, POLEGAR) if f == "Finger0" else _rz(np.clip(_dobra(m), -10, 105))
        return r

    def _recolhida(self, p, ix, s, D):
        """Braço que vira canhão (Iron Man): a mão dobra até sumir dentro dele. No MUA ela aparece, então nesse trecho fica reta, em punho."""
        a = f"Bip01 {s} Forearm"
        if a not in ix:
            return
        M = _t(orto(p[:, ix[a], :3, :3])) @ orto(p[:, ix[f"Bip01 {s} Hand"], :3, :3])
        b, n = np.degrees(np.arccos(np.clip(M[:, 0, 0], -1, 1))), len(M)
        d = np.flatnonzero(b > 100)
        if b.max() < 125:
            return

        def reta(m):                             # tira a dobra e mantém o giro no eixo do antebraço
            e = np.cross(m[:, 0], [1., 0, 0])
            k = np.linalg.norm(e)
            return m if k < 1e-6 else _eixo((e / k)[None], np.arccos(np.clip(m[:1, 0], -1, 1)))[0] @ m
        for g in np.split(d, np.flatnonzero(np.diff(d) > 12) + 1):
            if b[g].max() < 125:
                continue
            i, j = max(g[0] - 5, 0), min(g[-1] + 5, n - 1)
            i, j = (i if b[i] < 100 else j), (j if b[j] < 100 else i)
            x = np.arange(n)
            w = np.clip(1 - np.maximum(g[0] - x, x - g[-1]) / 5, 0, 1)
            w = w * w * (3 - 2 * w)
            M = _mistura(M, _mistura(reta(M[i]), reta(M[j]), np.clip((x - i) / max(j - i, 1), 0, 1)), w)
            for f in JUNTAS:
                D[f"Bip01 {s} {f}"] = _mistura(D[f"Bip01 {s} {f}"], self.PUN[f"Bip01 {s} {f}"], w)
        D[f"Bip01 {s} Hand"] = M

    # ---- lugar do corpo
    def _escondida(self, c) -> bool:
        return bool(np.median(c["pos"][:, 2]) < ESCONDIDO)

    @staticmethod
    def _trecho(c, a, b):
        return dict(Q=c["Q"][a:b], pos=c["pos"][a:b], P={k: v[a:b] for k, v in c["P"].items()})

    def _enquadra(self, k, c):
        """Traz para o centro o que foi gravado longe, tira mergulho sob o chão e segura voo que sairia da tela."""
        if re.match("succ|appear|phasechange|skillup", k):
            c = self._corta_fora(c)
        v = c["pos"][:, 2] > 0
        if self._escondida(c) and v.sum() >= 6:          # quase toda escondida: fica o maior pedaço visível
            b = np.flatnonzero(np.diff(np.r_[0, v.astype(int), 0]))
            u = max(zip(b[::2], b[1::2]), key=lambda t: t[1] - t[0])
            c = self._trecho(c, *u) if u[1] - u[0] >= 6 else c
        p, x = c["pos"].copy(), np.arange(len(c["pos"]))
        z = np.minimum(c["P"]["Bip01 L Foot"][:, 2], c["P"]["Bip01 R Foot"][:, 2])
        if self._escondida(c) or np.abs(np.median(p[:, :2], 0)).max() > 200:
            p += [-p[0, 0], -p[0, 1], self.alto - p[0, 2]]
        elif (z < 0).any() and not (z < 0).all():
            m = z < 0
            p[m, 2] = np.maximum(np.interp(x, x[~m], p[~m, 2]), p[:, 2] - z + 4)[m]
        h = np.linalg.norm(p[:, :2], axis=1)
        p[:, :2] *= (_freio(h, LONGE) / np.maximum(h, 1e-6))[:, None]
        p[:, 2] = np.maximum(self.alto + _freio(p[:, 2] - self.alto, ALTO - self.alto), 9)
        d = p - c["pos"]
        d[:, 2] = np.where(np.abs(d[:, 2]) < 1e-9, 0, d[:, 2])
        return dict(c, pos=p, P={b: v + (np.c_[0 * d[:, :2], d[:, 2]] if b.startswith("chao") else d) for b, v in c["P"].items()})

    def _junta(self, ks):
        """Partes de um poder em sequência; emenda que salta vira passagem de 6 quadros (12 se o corpo vem de longe)."""
        L = []
        for k in ks:
            c = dict(self.C[k])
            if L:
                u, v = L[-1]["Q"][-1], L[-1]["pos"][-1]
                Q, p, P = c["Q"].copy(), c["pos"].copy(), c["P"]
                d = v - p[0]
                if self._graus(u, Q[0]) > 3 or np.abs(d).max() > 4:
                    n, m = len(p), min(6, len(p) - 1)
                    t = np.clip(np.arange(n) / (min(n - 1, 12) if np.abs(d).max() > 40 else m), 0, 1)
                    e = d * (1 - t ** 2 * (3 - 2 * t))[:, None]
                    p = p + e
                    P = {b: x + (np.c_[0 * e[:, :2], e[:, 2]] if b.startswith("chao") else e) for b, x in P.items()}
                    for i in range(m):
                        b = np.where((u * Q[i]).sum(-1, keepdims=True) < 0, -u, u)
                        q = b * (1 - i / m) + Q[i] * i / m
                        Q[i] = q / np.linalg.norm(q, axis=-1, keepdims=True)
                c = self._trecho(dict(Q=Q, pos=p, P=P), 1, None)
            L.append(c)
        Q = np.concatenate([c["Q"] for c in L])
        for k in range(1, len(Q)):
            s = (Q[k] * Q[k - 1]).sum(-1) < 0
            Q[k][s] *= -1
        return dict(Q=Q, pos=np.concatenate([c["pos"] for c in L]), P={b: np.concatenate([c["P"][b] for c in L]) for b in L[0]["P"]})

    # ---- que clipe vira cada animação do MUA
    @staticmethod
    def _graus(a, b) -> float:
        return float(np.degrees(2 * np.arccos(np.abs((a * b).sum(-1)).clip(0, 1))).mean())

    def sugestao(self) -> dict[str, list[str]]:
        C, S = self.C, {}
        volta = lambda k: "wait" not in C or self._graus(C[k]["Q"][-1], C["wait"]["Q"][0]) < 8  # noqa: E731
        liga = lambda a, b: self._graus(C[a]["Q"][-1], C[b]["Q"][0]) < 10  # noqa: E731

        def poe(slot, *n):
            k = next((x for x in n if x in C), None)
            if k:
                S[slot] = [k]
        # no MFF "wait" é o parado em combate, "idle" é a pose da tela do herói e "walk" é corrida
        for s, n in dict(idle=["wait", "idle"], menu_idle=["idle"], run=["walk"], run_sprint=["dash", "walk"], pain_high=["hit"], pain_low=["hit"],
                         stun=["stun", "stun02"], death_gen=["die"], levelup=["succ02", "succ_cam", "succ"],
                         menu_action=["idle02", "idle03", "succ_appear", "succ_cam", "succ"], attack_light1=["atk_01", "atk01", "atk01_01", "atk"],
                         attack_light2=["atk_02", "atk02", "atk01_02"], attack_light3=["atk_03", "atk03", "atk01_03"],
                         attack_heavy1=["atk_04", "atk04", "atk"]).items():
            poe(s, *n)
        if S.get("attack_heavy1") == S.get("attack_light1"):
            S.pop("attack_heavy1", None)
        if S.get("attack_heavy1") == ["atk_04"] and "atk_05" in C and liga("atk_04", "atk_05"):
            S["attack_heavy1"].append("atk_05")
        for i in range(1, 11):
            b = f"skill{i:02d}"
            pt = [k for k in sorted(C) if re.fullmatch(b + r"_\d\d(_cam)?", k)] or [k for k in sorted(C) if re.fullmatch(b + r"_\d\d_t1", k)]
            pt = [k for k in pt if k not in self.copias and not self._escondida(C[k])]
            if b in C and (not pt or volta(b) or not liga(b, pt[0])):
                S[f"power_{i}"] = [b]
                continue
            L = [b] if b in C else []
            for k in pt:                         # as partes seguem até o corpo voltar à pose de combate
                L.append(k)
                if volta(k):
                    break
            if L:
                S[f"power_{i}"] = L
        return S
