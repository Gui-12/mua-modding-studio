"""Animações com esqueleto Biped (FBX do DC Unchained e do Justice League Superhero, KF do Freedom Force) -> MUA. Sem tkinter.

Sai um .igb por animação (para usar em Animações do Studio) e, se quiser, um conjunto só com todas.
Regras do jogo respeitadas: parado/andar repetem e golpe toca uma vez; andar/correr levam a velocidade no chão."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile

import numpy as np

from . import dependencias as dep
from . import leitor_kf, pes
from .leitor_bip import nome_osso
from .modelo import ErroConversao, need

FPS = 30
TORNOZELO = 10.3                    # altura do tornozelo no chão, igual à dos conjuntos do jogo
Z = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.]])
CORRER, SPRINT, ANDAR = 160.0, 245.58, 40.0
REPETE = re.compile(r"(^|_)(idle\d*|inui\d*|stand\d*|rest\d*|run\d*|walk\d*|move\d*|fly|jog|stun\d*|ing|loop|sprint)(_|$)|^menu_idle|^bored")
INI = ("[OPTIMIZE]\noptimizationCount = 1\nhierarchyCheck = true\n\n[OPTIMIZATION1]\nname = igEnbayaCompressAnimations\n"
       "quantizationError = 0.0001\nsampleRate = -1\nforceTrackCount = -1\nprintStatistics = true\nignoreBones =\n"
       "specialCaseIniFilename =\nseparator = :\nsortColumn = -1\n")
SLOTS = ("idle", "menu_idle", "menu_action", "bored_loop_1", "walk", "run", "run_sprint", "attack_light1", "attack_light2",
         "attack_light3", "attack_heavy1", *(f"power_{i}" for i in range(1, 11)), "power_1_loop", "power_1_end", "fly_idle", "fly_slow", "fly_fast", "pain_high", "pain_low",
         "stun", "death_gen", "levelup")


GOLPE = re.compile(r"attack_(light|heavy)\d")
ANDA = re.compile(r"(^|_)(walk|run|move|fly|jog|dash|sprint)")      # aqui o pé tem que deslizar


def repete(n: str) -> bool:
    n = n.lower()
    if re.search(r"^(orig_)?attack|_end$|_start$", n) or re.search(r"idle0*(01_1|02_1|03_1)$", n):
        return False
    return bool(REPETE.search(n))


def orto(m):
    u, _, v = np.linalg.svd(m)
    u = u.copy()
    u[..., :, 2] *= np.sign(np.linalg.det(u @ v))[..., None]
    return u @ v


def _t(m):
    return np.swapaxes(m, -1, -2)


def _perna(P):
    return (np.linalg.norm(P["Bip01 L Thigh"] - P["Bip01 L Calf"]) + np.linalg.norm(P["Bip01 L Calf"] - P["Bip01 L Foot"]))


# Freedom Force: que clipe serve para cada animação do MUA (o primeiro que existir)
KF_SLOTS = dict(
    idle=["idle"], menu_idle=["idle_1", "idle_2", "idle"], menu_action=["power"], bored_loop_1=["melee_idle"], walk=["walk"], run=["run"],
    run_sprint=["run"], attack_light1=["melee"], attack_light2=["melee_a", "melee_b", "melee_2"], attack_light3=["melee_g", "melee_c", "melee_b", "melee_3"],
    attack_heavy1=["melee_d", "melee_4", "melee_5"], attack_knockback1=["melee_5", "melee_6"], attack_popup1=["melee_5_a", "melee_7"],
    fly_idle=["hover"], fly_slow=["fly"], fly_fast=["fly"], pain_high=["pain"], stun=["stunned"], death_gen=["fall"])
KF_PODER = re.compile(r"(ranged|area|direct|active_defence|melee_[2-9])(_|$)")


class Clipes:
    """As animações de um arquivo, já passadas para o esqueleto do MUA."""
    copias: frozenset = frozenset()      # clipes repetidos (versão para a câmera): só aparecem em "Todas do arquivo"

    def __new__(cls, arquivo: str = "", perfil: str = "", bruto: dict | None = None):
        if perfil == "mff" and cls is Clipes:            # Marvel Future Fight tem regras próprias
            from .mff import ClipesMff
            cls = ClipesMff
        return object.__new__(cls)

    def __init__(self, arquivo: str, perfil: str, bruto: dict | None = None):
        need(perfil in ("unchained", "liga", "freedom"), "Só sei converter animações do DC Unchained, do Justice League Superhero, do Marvel Future Fight e do Freedom Force.")
        with open(os.path.join(dep.HERE, "moldes", "animacao.json"), encoding="utf-8") as f:
            b = json.load(f)
        self.NM = [o["n"] for o in b["ossos"]]
        self.PA = {o["n"]: o["pai"] for o in b["ossos"]}
        self.RW = {o["n"]: (np.array(o["rot"]), np.array(o["pos"])) for o in b["ossos"]}
        self.DED = {k: np.array(v) for k, v in b["dedos"].items()}      # mão fechada, para quem não tem ossos de dedo
        self.PUN = {k: np.array(v) for k, v in b["punho"].items()}      # punho de duas juntas, para mão de um osso só (ver _maos)
        self.prender = True                  # trava no chão o pé apoiado (ver pes.py)
        self.nome, self.perfil = os.path.splitext(os.path.basename(arquivo))[0].replace(" ", "_"), perfil
        if perfil == "freedom":
            d = bruto or leitor_kf.ler(arquivo)
            if self.nome.lower() in ("keyframes", "character"):      # todos se chamam assim: quem diz o nome é a pasta
                self.nome = os.path.basename(os.path.dirname(leitor_kf.achar_par(arquivo)[0])).replace(" ", "_")
        else:
            d = bruto or dep.rodar_blender("extrai", dict(arquivo=os.path.abspath(arquivo), malhas=False, poses="tudo"))
        need(d["poses"], "Este arquivo não tem animações.")
        ix = {nome_osso(x, self.nome).replace("Bip001", "Bip01").replace("Bip002", "Bip01"): i for i, x in enumerate(d["ossos"])}
        falta = [x for x in ("Bip01", "Bip01 Pelvis", "Bip01 Spine", "Bip01 Spine1", "Bip01 Head", "Bip01 L Thigh", "Bip01 L Calf",
                             "Bip01 L Foot", "Bip01 R Foot") if x not in ix]
        need(not falta, "O esqueleto não é um Biped completo. Faltam: " + ", ".join(falta) + ".")
        rep = np.array(d["rep"], float)
        self.escala = _perna({k: v[1] for k, v in self.RW.items()}) / _perna(
            {k: rep[ix[k]][:3, 3] for k in ("Bip01 L Thigh", "Bip01 L Calf", "Bip01 L Foot")})
        self.dz = TORNOZELO - min(rep[ix[f"Bip01 {s} Foot"]][2, 3] for s in "LR") * self.escala
        self.ponta = {s: next(ix[b] for b in (f"Bip01 {s} Toe0", f"Bip01 {s} Foot") if b in ix) for s in "LR"}
        self.piso = {s: rep[i][2, 3] for s, i in self.ponta.items()}
        self.fps = float(d.get("fps", FPS)) if perfil == "unchained" else FPS
        P = {re.sub(r"[^a-z0-9_]+", "_", a.split("|")[-1].lower()): p for a, p in d["poses"].items() if len(p) >= 2}
        need(P, "Este arquivo só tem poses de um quadro, nenhuma animação.")
        o = np.zeros(2)
        if perfil == "unchained":            # cenas e entradas gravadas longe do centro
            q = P.get("idle002", P.get("idle001"))
            if q is not None:
                o = q[:, ix["Bip01"], :2, 3].mean(0)
                o = o if np.abs(o).max() * self.escala > 8 else np.zeros(2)
        self.impacto = {}
        if perfil == "liga":                 # quadro do impacto marcado à mão, onde o cálculo errava
            with open(os.path.join(dep.HERE, "ajustes", "liga.json"), encoding="utf-8") as f:
                self.impacto = json.load(f).get("impacto", {}).get(self.nome, {})
        self.marcas, self.vel = d.get("marcas", {}), {}      # do Freedom Force: instante do golpe e velocidade do passo
        for k, m in self.marcas.items():
            t = next((t for t, x in m if x.startswith("contact")), 0)
            if t and k in P:
                self.impacto[k] = int(round(t * (len(P[k]) - 1)))
        if perfil == "freedom":
            for k in ("walk", "run"):
                if k in P:
                    self.vel[k] = self._passo(P[k])
        self.mao = self._mitene(P, rep, ix)
        self.C = {}
        for k, p in P.items():
            o1 = o
            if perfil == "unchained" and re.match("cutscene|tagskill|titlescene", k):
                i0 = p[0, ix["Bip01"], :2, 3]
                o1 = i0 if np.abs(i0 - o).max() * self.escala > 30 else o
            p = p.astype(float).copy()
            p[:, :, :2, 3] -= o1
            self.C[k] = self._converte(p, ix)

    def duracao(self, k) -> float:
        return (len(self.C[k]["pos"]) - 1) / self.fps

    def _passo(self, p) -> float:
        """Velocidade do pé apoiado de quem anda no lugar, na escala do MUA."""
        v = []
        for i in self.ponta.values():
            z = (p[1:, i, 2, 3] + p[:-1, i, 2, 3]) / 2
            v.append(np.median(np.diff(p[:, i, 1, 3])[z < z.min() + .44 / self.escala]))
        return float(np.mean(v) * self.fps * self.escala)

    def acerto(self, slot: str, ks: list[str]) -> list[tuple[int, str]]:
        """[(% da animação, "golpe" | "solta")]: quando o golpe acerta e quando o projétil sai da mão."""
        L = [len(self.C[k]["pos"]) - 1 for k in ks]
        r, a = [], 0
        for k, n in zip(ks, L):
            r += [(round(100 * (a + t * n) / sum(L)), "golpe" if x.startswith("contact") else "solta") for t, x in self.marcas.get(k, [])
                  if x.startswith(("contact", "leave_hand"))]
            a += n
        if r and GOLPE.fullmatch(slot):
            r = [(36, r[0][1])]
        return r

    @staticmethod
    def _dobra(p, ix, s, f, rep):
        """Quanto o dedo está dobrado em relação ao repouso, em graus, quadro a quadro."""
        h, k = ix[f"Bip01 {s} Hand"], ix[f"Bip01 {s} {f}"]
        r = orto(rep[[h], :3, :3])[0].T @ orto(rep[[k], :3, :3])[0]
        d = _t(orto(p[:, h, :3, :3])) @ orto(p[:, k, :3, :3])
        return np.degrees(np.arccos(np.clip((np.einsum("nij,ij->n", d, r) - 1) / 2, -1, 1)))

    def _mitene(self, P, rep, ix):
        """Mão com um osso só para os quatro dedos, que fecha o punho dobrando mais de 120 graus numa junta. Nas skins do MUA
        (duas juntas) esse giro vira os dedos para trás. Devolve o repouso, ou None quando a mão é normal."""
        if "Bip01 L Hand" not in ix or "Bip01 L Finger1" not in ix or "Bip01 L Finger11" in ix:
            return None
        a = np.concatenate([self._dobra(p.astype(float), ix, "L", "Finger1", rep) for p in P.values()])
        return rep if np.percentile(a, 75) > 120 else None

    def _maos(self, p, ix):
        """Para a mão de um osso só: do repouso do MUA ao punho, conforme o quanto o dedo original está dobrado."""
        if self.mao is None:
            return {}
        rq, qr, D = dep.addon("export_core").rot_to_quat, pes.q2r, {}
        for s in "LR":
            for f, cheio in (("Finger0", 110.0), ("Finger1", 138.0)):
                if f"Bip01 {s} {f}" not in ix:
                    continue
                t = np.clip(self._dobra(p, ix, s, f, self.mao) / cheio, 0, 1)[:, None]
                if f == "Finger0":               # com os dedos fechados, o polegar fecha junto
                    t = np.maximum(t, np.clip(self._dobra(p, ix, s, "Finger1", self.mao) / 138.0, 0, 1)[:, None])
                for b in (f"Bip01 {s} {f}", f"Bip01 {s} {f}1"):
                    a = self.PA[b]
                    u, v = np.array(rq(self.RW[a][0].T @ self.RW[b][0])), np.array(rq(self.PUN[b]))
                    v = -v if u @ v < 0 else v
                    w = np.arccos(np.clip(u @ v, -1, 1))
                    q = u * (1 - t) + v * t if w < 1e-3 else (u * np.sin((1 - t) * w) + v * np.sin(t * w)) / np.sin(w)
                    D[b] = qr(q / np.linalg.norm(q, axis=1, keepdims=True))
        return D

    def _converte(self, p, ix):
        R, n = {}, len(p)
        tem2 = "Bip01 Spine2" in ix

        def W(b):
            return Z @ orto(p[:, ix[b], :3, :3])
        dedo = self._maos(p, ix)
        for b in self.NM:
            if b == "Bip01 Spine1" and not tem2:         # duas vértebras viram três
                R[b] = orto(W("Bip01 Spine") + W("Bip01 Spine1"))
            elif b == "Bip01 Spine2" and not tem2:
                R[b] = W("Bip01 Spine1")
            elif b in dedo:
                R[b] = R[self.PA[b]] @ dedo[b]
            elif b in ix:
                R[b] = W(b)
            else:
                a = self.PA[b]
                R[b] = R[a] @ (self.DED[b] if b in self.DED else self.RW[a][0].T @ self.RW[b][0])
        pos = p[:, ix["Bip01"], :3, 3] @ Z.T * self.escala + [0, 0, self.dz]
        quats = dep.addon("export_core").P.mats_to_quat_wxyz
        Q = np.zeros((n, len(self.NM), 4))
        for j, b in enumerate(self.NM):
            L = R[b] if b == "Bip01" else _t(R[self.PA[b]]) @ R[b]
            q = quats(_t(L))[:, [1, 2, 3, 0]]
            for k in range(1, n):
                if q[k] @ q[k - 1] < 0:
                    q[k] = -q[k]
            Q[:, j] = q
        P = {}
        for b in self.NM:
            a = self.PA[b]
            P[b] = pos if b == "Bip01" else P[a] + np.einsum("nij,j->ni", R[a], self.RW[a][0].T @ (self.RW[b][1] - self.RW[a][1]))
        P = {b: P[b] for b in ("Bip01 L Hand", "Bip01 R Hand", "Bip01 L Foot", "Bip01 R Foot")}
        for s, i in self.ponta.items():                  # "chao L"/"chao R": altura da ponta do pé no original
            P["chao " + s] = np.c_[np.zeros((n, 2)), (p[:, i, 2, 3] - self.piso[s]) * self.escala]
        return dict(Q=Q, pos=pos, P=P)

    # ---- sugestão: que clipe vira cada animação do MUA
    def sugestao(self) -> dict[str, list[str]]:
        C, S = self.C, {}

        def poe(slot, *n):
            k = next((x for x in n if x in C), None)
            if k:
                S[slot] = [k]
        if self.perfil == "unchained":
            for s, n in dict(idle=["idle002"], menu_idle=["idle001"], menu_action=["idle001_1"], bored_loop_1=["idle003"], pain_high=["damage001"],
                             pain_low=["damage002"], stun=["stun001"], death_gen=["die002", "die001"], run=["move001"], run_sprint=["move001"]).items():
                poe(s, *n)
            for i, sl in ((1, "attack_light1"), (2, "attack_light2"), (3, "attack_light3"), (4, "attack_heavy1")):
                v = self._serie("attack").get(i)
                if v:
                    S[sl] = [v[0][1]] if v[0][0] == 0 else [k for _, k in v]
            for i, v in self._serie("skill").items():
                S[f"power_{i}"] = [k for _, k in ([q for q in v if q[0]] or v)]
        elif self.perfil == "freedom":
            for s, n in KF_SLOTS.items():
                poe(s, *n)
            usados = {k for v in S.values() for k in v}
            pod = sorted((k for k in C if KF_PODER.match(k) and k not in usados),
                         key=lambda k: (["ranged", "direct", "area", "active", "melee"].index(k.split("_")[0]), k.count("_"), len(k), k))
            for i, k in enumerate(pod[:10]):
                S[f"power_{i + 1}"] = [k]
        else:
            for s, n in dict(idle=["idle"], menu_idle=["idleinui", "idieinui", "idleinui0", "standidle"], menu_action=["showinui", "skowinui", "show"],
                             bored_loop_1=["rest", "rest01"], pain_high=["beat", "bead", "beatback"], stun=["coma", "come"], death_gen=["deading"],
                             levelup=["victory_1", "victory_01", "victory"], run=["run", "run0"], run_sprint=["run", "run0"], walk=["walk"]).items():
                poe(s, *n)
            for i, sl in ((1, "attack_light1"), (2, "attack_light2"), (3, "attack_light3"), (4, "attack_heavy1")):
                poe(sl, f"attack_{i}", f"attack_{i}0", f"attack01_{i}", *(["attack"] if i == 1 else []))
            fam: dict = {}
            for k in C:
                q = re.fullmatch(r"(?:skill|jineng)0*(\d)(?:_0*(\d))?", k)
                if q:
                    fam.setdefault(int(q[1]), []).append((int(q[2] or 0), k))
            for i, v in fam.items():
                v = sorted(v)
                S[f"power_{i}"] = [k for _, k in ([q for q in v if q[0]] or v)]
        return S

    def _serie(self, pre):
        r: dict = {}
        O = dict(start=1, ing=2, end=8)
        for k in self.C:
            q = re.fullmatch(pre + r"0*(\d)(?:_0*(\d)|_(start|ing|end))?", k)
            if q:
                r.setdefault(int(q[1]), []).append((int(q[2]) if q[2] else O[q[3]] if q[3] else 0, k))
        return {i: sorted(v) for i, v in r.items()}

    # ---- montar uma animação
    def _junta(self, ks):
        L = [self.C[k] for k in ks]
        Q = np.concatenate([c["Q"] if i == 0 else c["Q"][1:] for i, c in enumerate(L)]).copy()
        for k in range(1, len(Q)):
            s = (Q[k] * Q[k - 1]).sum(-1) < 0
            Q[k][s] *= -1
        ap = lambda f: np.concatenate([f(c) if i == 0 else f(c)[1:] for i, c in enumerate(L)])  # noqa: E731
        return dict(Q=Q, pos=ap(lambda c: c["pos"]), P={b: ap(lambda c, b=b: c["P"][b]) for b in L[0]["P"]})

    def _avanco(self, c, k, livre=False):
        """O deslocamento para a frente vira movimento do personagem no mapa."""
        x = c["pos"][:, 0]
        net = x[-1] - x[0]
        if self.perfil == "unchained":
            vale = livre or re.match("attack|skill|x|approach|avoid|tag", k)
        else:
            vale = livre or not re.search("idle|inui|show|victory|dead|born|rest|stand|story|come|coma|^run|^walk", k)
        return ("passo", np.maximum.accumulate(np.clip(x - x[0], 0, net)), 1) if net > 8 and vale else None

    def montar(self, slot: str, ks: list[str], laco: bool | None = None):
        """(clipe, duração, movimento) para um nome de animação do MUA, com o pé apoiado preso no chão. laco: None = pelo nome."""
        c, dur, mov = self._montar(slot, ks)
        if not self.prender or (mov and mov[0] == "vel") or ANDA.search(slot) or len(c["pos"]) < 4:
            return c, dur, mov
        n = len(c["pos"])
        Q, pos, _ = pes.prende(c["Q"], c["pos"], {s: c["P"]["chao " + s][:, 2] for s in "LR"}, self.NM, self.PA, (n - 1) / dur,
                              repete(slot) if laco is None else laco)
        return dict(c, Q=Q, pos=pos), dur, mov

    def _montar(self, slot: str, ks: list[str]):
        need(all(k in self.C for k in ks) and ks, f"Clipe não encontrado para {slot}.")
        c = self._junta(ks) if len(ks) > 1 else self.C[ks[0]]
        if slot == "menu_action" and self.perfil == "liga":
            c = self._corta_fora(c)
        n = len(c["pos"])
        D = (n - 1) / self.fps
        anda = re.search(r"(^|_)(walk\d*)(_|$)", slot)
        if anda or re.search(r"(^|_)(run\d*|move\d*|sprint)(_|$)", slot):        # no lugar + velocidade constante
            c = dict(c, pos=c["pos"].copy())
            c["pos"][:, 0] -= np.linspace(0, 1, n) * (c["pos"][-1, 0] - c["pos"][0, 0])
            v = self.vel.get(ks[0], 0)
            alvo = SPRINT if slot == "run_sprint" else ANDAR if anda else CORRER
            if v > .3 * alvo:                    # sabendo a velocidade do passo, o ritmo casa com a do jogo e o pé não escorrega
                return c, float(D * np.clip(v / alvo, .45, 1.8)), ("vel", alvo)
            if slot == "run_sprint":
                return c, D * .85, ("vel", SPRINT)
            return c, D, ("vel", ANDAR if anda else CORRER)
        if GOLPE.fullmatch(slot):                         # golpe no ritmo do jogo, impacto a 36%
            al = np.max([v[:, 0] for b, v in c["P"].items() if b.startswith("Bip01")], 0)
            L = n - 1
            a, b = max(1, int(L * .12)), max(2, int(L * .7))
            hit = self.impacto.get(ks[0]) or a + int(np.argmax(al[a:b + 1]))
            dur = float(np.clip(L / self.fps * .7, .55, 1.1 if self.perfil == "unchained" else .95))
            m = int(round(dur * FPS)) + 1
            x = np.linspace(0, 1, m)
            q = self._reamostra(c, np.interp(x, [0, .36, 1], [0, hit, L]))
            return q, dur, self._avanco(q, ks[0], self.perfil == "unchained") or ("passo", np.interp(x, [0, .08, .36, 1], [0, 0, 25, 25]), 0)
        if slot.startswith("power_"):
            return c, D, self._avanco(c, ks[0], True)
        return c, D, self._avanco(c, ks[0])

    def _corta_fora(self, c):
        """Tira o começo e o fim da entrada do menu em que o personagem está fora da tela."""
        r = c["pos"] - [0, 0, self.dz]
        fora = (np.abs(r[:, :2]).max(1) > 90) | (r[:, 2] < -5) | (r[:, 2] > 130)
        a, b = 0, len(r)
        while a < len(r) and fora[a]:
            a += 1
        while b > a and fora[b - 1]:
            b -= 1
        a = max(0, a - 3) if a else 0
        if b - a < max(10, .35 * len(r)):
            return c
        return dict(Q=c["Q"][a:b], pos=c["pos"][a:b], P={k: v[a:b] for k, v in c["P"].items()})

    @staticmethod
    def _reamostra(c, f):
        f = np.clip(f, 0, len(c["pos"]) - 1)
        i = np.floor(f).astype(int)
        j = np.minimum(i + 1, len(c["pos"]) - 1)
        t = (f - i)[:, None]
        a, b = c["Q"][i], c["Q"][j]
        b = np.where((a * b).sum(-1, keepdims=True) < 0, -b, b)
        q = a * (1 - t[..., None]) + b * t[..., None]
        return dict(Q=q / np.linalg.norm(q, axis=-1, keepdims=True), pos=c["pos"][i] * (1 - t) + c["pos"][j] * t,
                    P={b: v[i] * (1 - t) + v[j] * t for b, v in c["P"].items()})

    def gravar(self, pasta: str, slot: str, ks: list[str], sg: str, laco: bool | None = None) -> str:
        """Um .igb com uma animação. sg = pasta do sgOptimizer. laco: repete ou toca uma vez (None = pelo nome)."""
        laco = repete(slot) if laco is None else laco
        ec = dep.addon("export_core")
        c, dur, mov = self.montar(slot, ks, laco)
        n = len(c["pos"])
        A = ec.XAnim(slot, (n - 1) / dur, n)
        pos = c["pos"].copy()
        bones = [ec.XBone(b, -1 if b == "Bip01" else self.NM.index(self.PA[b]), self.RW[b][1], self.RW[b][0]) for b in self.NM]
        if mov and mov[0] == "passo":
            pos[:, 0] -= mov[1] * mov[2]
        for j, b in enumerate(self.NM):
            A.tracks[b] = (c["Q"][:, j], pos if b == "Bip01" else None)
        if mov:
            if mov[0] == "vel":
                x, v = np.linspace(0, 1, n) * dur * mov[1], (float(mov[1]), 0., 0., 999.)
            else:
                x, v = mov[1], (float(mov[1][-1] / dur), 0., 0., -999.)
            bones.append(ec.XBone("Motion", -1, [0, 0, 0], np.eye(3)))
            A.tracks["Motion"] = (np.tile([0, 0, 0, 1.], (n, 1)), np.c_[x, 0 * x, 0 * x])
            A.motion_velocity, A.motion_offset = v, (0., 0., 0.)
        A.playback_type = "REPEAT" if laco else "CLAMP"
        with tempfile.TemporaryDirectory(prefix="muaconv_") as tmp:
            ec.build_anim_file(os.path.join(tmp, "e.igb"), A, bones, slot, "ENBAYA")
            with open(os.path.join(tmp, "l.ini"), "w", newline="\r\n") as f:
                f.write(INI)
            try:
                subprocess.run([os.path.join(sg, "sgOptimizer.exe"), "e.igb", "s.igb", "l.ini"], cwd=tmp, capture_output=True, timeout=60,
                               creationflags=dep._NW)
            except subprocess.TimeoutExpired:
                pass
            s = os.path.join(tmp, "s.igb")
            if not os.path.isfile(s) or os.path.getsize(s) < 2000:
                raise ErroConversao(f"A ferramenta de animação não conseguiu preparar {slot}.")
            os.makedirs(pasta, exist_ok=True)
            f = os.path.join(pasta, slot + ".igb")
            shutil.copyfile(s, f)
        return f


def converter(cl: Clipes, itens: list[tuple], pasta: str, tools, conjunto: str = "", passo=lambda i, n, t: None) -> dict:
    """itens = [(nome no MUA, [clipes])] ou [(nome, [clipes], repete)]. tools = anims.AnimTools. conjunto = nome do .igb com todas (vazio = só os soltos)."""
    need(tools is not None and tools.bin, "Não achei as ferramentas de animação (sgOptimizer) do Studio.")
    nomes = [x[0] for x in itens]
    need(itens, "Marque pelo menos uma animação.")
    need(len(set(nomes)) == len(nomes), "Duas animações com o mesmo nome.")
    for s in nomes:
        need(re.fullmatch(r"[a-z0-9_]{1,40}", s), f"Nome de animação inválido: {s}. Use letras minúsculas, números e _.")
    from galeria import anim
    feitos, erros = [], []
    with tempfile.TemporaryDirectory(prefix="muaconv_") as tmp:
        for i, (s, ks, *laco) in enumerate(itens):
            passo(i, len(itens), s)
            try:
                f = cl.gravar(tmp, s, ks, tools.bin, *laco)
                with open(f, "rb") as fh:
                    need(s in anim.load_animations(fh.read()), f"{s} não foi lida de volta.")
                feitos.append((s, f))
            except ErroConversao as e:
                erros.append(str(e))
        need(feitos, "Nenhuma animação foi convertida. " + " ".join(erros[:3]))
        from .core import gravar
        saida = []
        for s, f in feitos:
            with open(f, "rb") as fh:
                gravar(os.path.join(pasta, s + ".igb"), fh.read())
            saida.append(os.path.join(pasta, s + ".igb"))
        cj = ""
        if conjunto:
            need(re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", conjunto), "Nome do conjunto inválido.")
            passo(len(itens), len(itens), conjunto)
            base = _base(tools)
            try:
                o = tools.assemble(base, set(tools.names(base)), [(f, s, s) for s, f in feitos], conjunto)
                with open(o, "rb") as fh:
                    dados = fh.read()
            finally:
                tools.cleanup()
            need(set(anim.load_animations(dados)) == {s for s, _ in feitos}, "O conjunto montado não tem todas as animações.")
            cj = os.path.join(os.path.dirname(pasta), conjunto + ".igb")
            gravar(cj, dados)
    return dict(soltas=saida, conjunto=cj, erros=erros)


def _base(tools) -> str:
    """Qualquer conjunto de herói do jogo aberto serve de caixa (as animações dele saem todas)."""
    p = os.path.join(tools.proj.root, "actors")
    for n in ("35_sprmn", "07_cptamerica", "32_flash"):
        f = os.path.join(p, n + ".igb")
        if os.path.isfile(f):
            return f
    for f in sorted(os.listdir(p)):
        if re.fullmatch(r"\d+_[a-z0-9]+\.igb", f.lower()):
            try:
                if len(tools.names(os.path.join(p, f))) > 5:
                    return os.path.join(p, f)
            except Exception:  # noqa: BLE001
                continue
    raise ErroConversao("Não achei um conjunto de animações do jogo para usar de base.")
