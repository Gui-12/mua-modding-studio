"""Modelo com esqueleto que ainda não tem template: abre com os ossos crus, sugere ligações pelos nomes, e monta as juntas
a partir do que quem usa ligou (osso do arquivo -> osso do MUA). Sem tkinter.

montar() também desfaz a pose do arquivo (luta, sentado, braço dobrado): cada parte é girada para a pose do molde."""
from __future__ import annotations

import os
import re

import numpy as np

from . import texturas as tx
from .modelo import Modelo, Peca, need

DEDOS = ("INDEX", "MIDDLE", "RING", "PINKY")
TRONCO = ("Pelvis", "Spine", "Spine1", "Spine2", "Neck", "Head")
JUNTA = dict(zip(TRONCO, ("HIPS", "SPINE1", "SPINE2", "SPINE3", "NECK", "HEAD")))
for _s, _a in (("L ", "LEFT"), ("R ", "RIGHT")):
    JUNTA.update({_s + k: _a + v for k, v in dict(Clavicle="CLAVICLE", UpperArm="SHOULDER", Forearm="ELBOW", Hand="WRIST", Thigh="HIP", Calf="KNEE",
                                                  Foot="ANKLE", Toe0="FOOT", Finger0="HANDTHUMB1", Finger01="HANDTHUMB2",
                                                  Finger1="HANDMIDDLE1", Finger11="HANDMIDDLE2").items()})
PRINCIPAIS = ("Pelvis", "Spine2", "Head") + tuple(f"{s} {o}" for s in "LR" for o in ("UpperArm", "Forearm", "Hand", "Thigh", "Calf", "Foot"))
CADEIA = (("Clavicle", "UpperArm", "Forearm", "Hand"), ("Thigh", "Calf", "Foot", "Toe0"))


# ------------------------------------------------------------------ abrir
def generico(m: Modelo, OJ) -> Modelo:
    """Marca o modelo como "sem template" e já deixa ligados os ossos que dá para adivinhar pelo nome."""
    m.generico, m.OJ = True, np.asarray(OJ, float).reshape(-1, 3)
    if len(m.ossos) < 2 or not len(m.PO):
        _sem_ossos(m)
    m.mapa = sugerir(m.ossos, m.ossos_pai) if not m.sem_ossos else {n: "Bip01 " + n for n in m.ossos}
    marcar_armas(m)
    return m


def de_blender(d: dict, arq: str) -> Modelo:
    """Resultado do extrai.py com qualquer esqueleto (ou nenhum)."""
    from .leitores import _texturas_fbx
    m = Modelo(os.path.splitext(os.path.basename(arq))[0], arq)
    num = {b: i for i, b in enumerate(d["ossos"])}
    P, pi, uv, F, fm, w = [], [], [], [], [], []
    for q in [*d["malhas"], *d.get("sem_uv", [])]:
        n0, w0, k0 = len(P), len(pi), len(m.pecas)
        P += list(q["P"])
        pi += [n0 + x[0] for x in q["W"]]
        uv += [x[1:] for x in q["W"]]
        for i, g in enumerate(q["w"]):
            g = [(b, v) for b, v in g if b in num] or ([(q["pb"], 1.)] if q.get("pb") in num else [])
            s = sum(v for _, v in g)
            w += [(v / s, n0 + i, num[b]) for b, v in g if s > 0]
        nm = max(1, len(q["tx"]))
        for i in range(nm):
            t = q["tx"][i] if i < len(q["tx"]) and q["tx"][i] else ["", []]
            m.pecas.append(Peca(q["n"] + (f" [{t[0]}]" if nm > 1 else ""), candidatas=[*t[1][:1]]))
            m.materiais.append(f"{q['n']} {t[0]}")
        for a, b, c, t in q["F"]:
            F.append((a + w0, b + w0, c + w0))
            fm.append(k0 + min(t, nm - 1))
    m.juntas, m.J = ["HIPS"], np.zeros((1, 3))
    m.P, m.pi, m.uv, m.F, m.fm = P, pi, uv, F, fm
    m.fechar()
    m.pesos_ossos(d["ossos"], [num.get(b, -1) for b in d["pai"]], [0] * len(num), w)
    _texturas_fbx(m, arq, [d["embutidas"]] if d.get("embutidas") else [])
    if d.get("sem_uv"):
        m.log.append("peças sem coordenadas de textura: " + ", ".join(q["n"] for q in d["sem_uv"][:5]))
    return generico(m, np.asarray(d["rep"], float)[:, :3, 3] if num else [])


def _sem_ossos(m: Modelo):
    """Arquivo sem esqueleto: cria os ossos do MUA no tamanho do corpo e dá peso pela distância. É só um começo."""
    from .moldes import carregar
    R = {n[6:]: np.array(p, float) for n, _, p, _ in carregar("masculino").ossos if n[6:] in JUNTA}
    a, b = m.P.min(0), m.P.max(0)
    e = max(b[2] - a[2], 1e-6) / (R["Head"][2] * 1.14)
    c = np.array([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, a[2]])
    R = {n: p * e + c for n, p in R.items()}
    alt = b[2] - a[2]
    for s, sg in (("L ", 1), ("R ", -1)):           # a mão fica perto do ponto mais afastado do corpo (serve para T e para A)
        x = (m.P[:, 0] - c[0]) * sg
        q = m.P[x > x.max() - .03 * alt].mean(0)
        o = R[s + "UpperArm"]
        if (q[0] - o[0]) * sg > .1 * alt:
            n = {"Forearm": .43, "Hand": .82, "Finger0": .86, "Finger01": .9, "Finger1": .92, "Finger11": .96}
            R.update({s + k: o + (q - o) * t for k, t in n.items()})
    ossos = [n for n in JUNTA if n in R]
    pai = {"Spine": "Pelvis", "Spine1": "Spine", "Spine2": "Spine1", "Neck": "Spine2", "Head": "Neck"}
    for s in ("L ", "R "):
        pai.update({s + "Clavicle": "Neck", s + "UpperArm": s + "Clavicle", s + "Forearm": s + "UpperArm", s + "Hand": s + "Forearm",
                    s + "Finger0": s + "Hand", s + "Finger01": s + "Finger0", s + "Finger1": s + "Hand", s + "Finger11": s + "Finger1",
                    s + "Thigh": "Pelvis", s + "Calf": s + "Thigh", s + "Foot": s + "Calf", s + "Toe0": s + "Foot"})
    D = np.full((len(m.P), len(ossos)), 1e9)
    for i, n in enumerate(ossos):
        fi = [k for k, v in pai.items() if v == n and k[:2] == n[:2]] or [k for k, v in pai.items() if v == n and k in TRONCO]
        p = R[n]
        for f in fi or [None]:
            v = (R[f] if f else p + (p - R[pai[n]]) * .6) - p
            t = np.clip((m.P - p) @ v / max(v @ v, 1e-9), 0, 1)
            D[:, i] = np.minimum(D[:, i], np.linalg.norm(m.P - p - t[:, None] * v, axis=1))
    k = np.argsort(D, 1)[:, :3]
    d = np.take_along_axis(D, k, 1) + .004 * alt
    w = (d[:, :1] / d) ** 5
    w /= w.sum(1, keepdims=True)
    w[w < .01] = 0
    w /= w.sum(1, keepdims=True)
    lista = np.stack([w.ravel(), np.repeat(np.arange(len(m.P)), 3), k.ravel()], 1)
    m.pesos_ossos(ossos, [ossos.index(pai[n]) if n in pai else -1 for n in ossos], [0] * len(ossos), lista[lista[:, 0] > 0])
    m.OJ, m.sem_ossos = np.array([R[n] for n in ossos]), True
    m.log.append("o arquivo não tem esqueleto: criei os ossos no tamanho do corpo e os pesos pela distância; confira na aba Ajustar pesos")


# ------------------------------------------------------------------ sugestão pelos nomes
_LADO = {"l": "L", "left": "L", "lft": "L", "lf": "L", "esq": "L", "r": "R", "right": "R", "rgt": "R", "rt": "R", "dir": "R"}
_FORA = re.compile(r"twist|roll|help|pole|target|effector|nub|cape|hair|belt|skirt|cloth|weapon|jaw|eye|brow|mouth|lip|tongue|breast|bust|butt|prop|"
                   r"footstep|tail|wing|ctrl|control|adj|dummy|attach|socket|camera|ponytail|muscle|pad|ik$|^ik|end$|slot|scarf|coat|tie$|sleeve")
_NOMES = [("Finger0", r"thumb|polegar"), ("Finger1", r"index|middle|mid|ring|pinky|pinkie|little|finger|fing|digit|dedo"),
          ("Forearm", r"forearm|foarm|farm|lowerarm|lowarm|loarm|lwarm|armlower|elbow|ulna|radius|antebraco"),
          ("UpperArm", r"upperarm|uparm|uarm|armupper|humerus|bicep|biceps|arm|braco"), ("Hand", r"hand|wrist|palm|mao"),
          ("Clavicle", r"clavicle|clav|collar|collarbone|scapula|clavicula"), ("ombro", r"shoulder|ombro|should"),
          ("Thigh", r"thigh|femur|upleg|upperleg|uleg|legupper|hip|coxa"), ("Calf", r"calf|tibia|shin|knee|lowerleg|lowleg|loleg|lleg|leglower|joelho|canela"),
          ("perna", r"leg|perna"), ("Toe0", r"toe|toes|toebase|ball|dedope"), ("Foot", r"foot|ankle|feet|pe")]
_MEIO = [("Pelvis", r"pelvis|hips?|roothips?|cog|quadril"), ("Neck", r"neck|pescoco"), ("Head", r"head|skull|cabeca"),
         ("tronco", r"(upper|lower|mid)?(spine|waist|abdomen|chest|torso|ribcage|ribs|thorax|belly|stomach|body|back|trunk|tronco|peito|coluna)(upper|lower|middle|mid)?")]


def _pedacos(n: str) -> list[str]:
    n = re.sub(r"^(LEFT|RIGHT|left|right)(?=[A-Za-z])", r"\1 ", n.split(":")[-1].split("|")[-1])
    return [x.lower() for x in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", n)]


def lado(nome: str) -> str:
    return next((_LADO[t] for t in _pedacos(nome) if t in _LADO), "")


def _tipo(ped: list[str], tabela, comuns) -> tuple[str, str]:
    """(tipo, números do nome)"""
    p = [t for t in ped if t not in _LADO and t not in comuns and t not in ("bone", "jnt", "joint", "bip", "bind", "def", "skin", "sk") and (len(t) > 1 or t.isdigit())]
    num = "".join(t for t in p if t.isdigit())
    txt = "".join(t for t in p if not t.isdigit())
    for k, r in tabela:
        if re.fullmatch(f"(?:{r})(bend|base|bone|joint|jnt|proximal|[a-d])?", txt):
            return k, num
    return "", num


def _antepassados(pais, i):
    L = []
    while 0 <= pais[i] < len(pais) and pais[i] != i and pais[i] not in L:
        i = pais[i]
        L.append(i)
    return L


def sugerir(ossos: list[str], pais: list[int]) -> dict[str, str]:
    """{osso do arquivo: "Bip01 X"} do que dá para reconhecer pelo nome e pela ordem da corrente; na dúvida não liga."""
    ped = [_pedacos(n) for n in ossos]
    n = max(len(ossos), 1)
    comuns = {t for t in {t for p in ped for t in p} - set(_LADO) if sum(t in p for p in ped) > max(.6 * n, 3)}
    acima = [_antepassados(pais, i) for i in range(len(ossos))]
    achou: dict[str, list[int]] = {}
    numero = {}
    for i, p in enumerate(ped):
        if not p or _FORA.search("".join(t for t in p if t not in _LADO and t not in comuns and not t.isdigit())):
            continue
        s = next((_LADO[t] for t in p if t in _LADO), "")
        k, numero[i] = _tipo(p, _NOMES if s else _MEIO, comuns)
        if k:
            achou.setdefault((s + " " if s else "") + k, []).append(i)
    out: dict[str, int] = {}

    def topo(L, abaixo=None):
        L = [i for i in L if abaixo is None or abaixo in acima[i]] or L
        return min(L, key=lambda i: (len(acima[i]), -sum(i in a for a in acima))) if L else None
    for s in ("L ", "R "):
        ombro, perna = achou.get(s + "ombro", []), achou.get(s + "perna", [])
        ua = achou.get(s + "UpperArm", [])
        if ua:
            out[s + "UpperArm"] = topo(ua)
            cl = achou.get(s + "Clavicle", []) or [i for i in ombro if i in acima[out[s + "UpperArm"]]]
        else:
            cl = achou.get(s + "Clavicle", [])
            out[s + "UpperArm"] = topo(ombro)
        out[s + "Clavicle"] = topo(cl)
        outros = [i for i in ua if out[s + "UpperArm"] in acima[i]]           # arm1 > arm2 > hand
        out[s + "Forearm"] = topo(achou.get(s + "Forearm", []) or outros, out[s + "UpperArm"])
        out[s + "Hand"] = topo(achou.get(s + "Hand", []), out[s + "Forearm"])
        cx = achou.get(s + "Thigh", [])
        cf = achou.get(s + "Calf", [])
        out[s + "Thigh"] = topo(cx or perna)
        resto = [i for i in perna if out[s + "Thigh"] in acima[i]]
        out[s + "Calf"] = topo(cf or resto, out[s + "Thigh"])
        out[s + "Foot"] = topo(achou.get(s + "Foot", []), out[s + "Calf"])
        out[s + "Toe0"] = topo(achou.get(s + "Toe0", []), out[s + "Foot"])
    meio = {k: topo(achou.get(k, [])) for k in ("Pelvis", "Neck", "Head")}
    out.update(meio)
    if out["Pelvis"] is None and out["L Thigh"] is not None and out["R Thigh"] is not None:
        c = [i for i in acima[out["L Thigh"]] if i in acima[out["R Thigh"]]]
        out["Pelvis"] = c[0] if c else None
    alvo = next((out[k] for k in ("Neck", "Head", "L UpperArm", "R UpperArm") if out[k] is not None), None)
    tr = [i for i in reversed(acima[alvo]) if i in achou.get("tronco", [])] if alvo is not None else achou.get("tronco", [])[:3]
    m = {i: k for k, i in out.items() if i is not None}
    tr = [i for i in tr if i not in m]
    nomes = {0: [], 1: ["Spine2"], 2: ["Spine", "Spine2"]}.get(len(tr), ["Spine", *["Spine1"] * (len(tr) - 2), "Spine2"])
    m.update(zip(tr, nomes))
    for s in ("L ", "R "):
        mao = out[s + "Hand"]
        pol, ded = achou.get(s + "Finger0", []), achou.get(s + "Finger1", [])
        if not pol and ded:                       # dedos só numerados: o primeiro número é o polegar
            g = {i: int(numero[i][0]) for i in ded if numero[i]}
            if g and min(g.values()) < 2:
                pol = [i for i in g if g[i] == min(g.values())]
                ded = [i for i in ded if i not in pol]
        for L, a, b in ((pol, "Finger0", "Finger01"), (ded, "Finger1", "Finger11")):
            L = [i for i in L if i not in m and (mao is None or mao in acima[i])]
            for i in L:
                m[i] = s + (b if any(j in L for j in acima[i]) else a)
    return {ossos[i]: "Bip01 " + k for i, k in sorted(m.items())}


def espelhar(mapa: dict[str, str], ossos: list[str], OJ) -> dict[str, str]:
    """Liga o outro lado igual: primeiro pelo nome (l_/r_, Left/Right), depois pela posição espelhada."""
    troca = {"l": "r", "r": "l", "left": "right", "right": "left", "lft": "rgt", "rgt": "lft", "lf": "rt", "rt": "lf", "esq": "dir", "dir": "esq"}
    por = {tuple(_pedacos(n)): n for n in ossos}
    OJ = np.asarray(OJ, float)
    ix = {n: i for i, n in enumerate(ossos)}
    tam = float(np.ptp(OJ, 0).max()) if len(OJ) else 1.0
    meio = [OJ[ix[n], 0] for n, a in mapa.items() if n in ix and a[6:] in TRONCO]
    eixo = float(np.mean(meio)) if meio else 0.0
    novo = dict(mapa)
    for n, a in mapa.items():
        if n not in ix or a[6:8] not in ("L ", "R "):
            continue
        p = _pedacos(n)
        o = por.get(tuple(troca.get(t, t) for t in p)) if any(t in troca for t in p) else None
        if o is None:
            q = OJ[ix[n]] * [-1, 1, 1] + [2 * eixo, 0, 0]
            d = np.linalg.norm(OJ - q, axis=1)
            d[ix[n]] = 1e9
            k = int(d.argmin())
            o = ossos[k] if d[k] < .03 * tam else None
        if o and o != n and o not in mapa:
            novo[o] = "Bip01 " + ("R " if a[6] == "L" else "L ") + a[8:]
    return novo


def faltam(mapa: dict[str, str]) -> list[str]:
    """Ossos principais do MUA em que nada foi ligado ainda."""
    tem = {a[6:] for a in mapa.values()}
    return [x for x in PRINCIPAIS if x not in tem and not (x == "Spine2" and tem & {"Spine", "Spine1"})]


def seguir(ossos, pais, mapa) -> list[str]:
    """Osso do MUA de cada osso do arquivo: o ligado, ou o do antepassado ligado mais próximo; "" = solto."""
    out = []
    for i, n in enumerate(ossos):
        out.append(next((mapa[ossos[j]] for j in (i, *_antepassados(pais, i)) if ossos[j] in mapa), ""))
    return out


def marcar_armas(m: Modelo):
    """Peça que segue ossos pendurados na mão (ou fora do corpo) é arma: fica separada e desligada."""
    if m.sem_ossos or not len(m.PO):
        return
    seg = seguir(m.ossos, m.ossos_pai, m.mapa)
    if not any(x[8:] == "Hand" for x in seg):
        return
    extra = np.array([n not in m.mapa and (not a or a[8:] == "Hand") for n, a in zip(m.ossos, seg)])
    v, b, w = m.PO[:, 1].astype(int), m.PO[:, 2].astype(int), m.PO[:, 0]
    fora = np.bincount(v, w * extra[b], len(m.P))
    for i, p in enumerate(m.pecas):
        if p.arma or not p.tris:
            continue
        u = np.unique(m.pi[m.F[m.fm == i]])
        if fora[u].mean() <= .5:
            continue
        q = np.isin(v, u) & extra[b]
        t = {}
        for x, y in zip(b[q], w[q]):
            t[seg[x]] = t.get(seg[x], 0) + y
        a = max(t, key=t.get)
        p.arma, p.usar, p.papel, p.osso = True, False, "rigida", a[6:] or "R Hand"
        m.log.append(f"{p.nome}: parece arma, separada e desligada")


# ------------------------------------------------------------------ montar as juntas
def _molde_reto(mol):
    from .motor import Opcoes, _preparar_molde
    _, RF, RP = _preparar_molde(mol, Opcoes(), [])
    return {k[6:]: v for k, v in RF.items()}, {k[6:]: np.array(v, float) for k, v in RP.items()}


def _orientar(K, PP):
    """Rotação de 90 em 90 graus que deixa o modelo de pé e de frente (Z para cima, frente -Y)."""
    def meio(*n):
        L = [K[x] for x in n if x in K]
        return np.mean(L, 0) if L else None
    cima = None
    a, b = meio("L Foot", "R Foot", "L Calf", "R Calf"), meio("Head", "Neck", "Spine2")
    if a is None:
        a = meio("Pelvis", "L Thigh", "R Thigh")
    if a is not None and b is not None and np.linalg.norm(b - a) > 1e-9:
        cima = b - a
    lad = [K["L " + o] - K["R " + o] for o in ("Thigh", "UpperArm", "Clavicle") if "L " + o in K and "R " + o in K]
    if cima is None or not lad:
        return np.eye(3)
    z = np.zeros(3)
    z[abs(cima).argmax()] = np.sign(cima[abs(cima).argmax()])
    x = np.sum([v / max(np.linalg.norm(v), 1e-9) for v in lad], 0)
    x = x - z * (x @ z)
    e = np.zeros(3)
    e[abs(x).argmax()] = np.sign(x[abs(x).argmax()]) or 1
    return np.stack([e, np.cross(z, e), z])


def _completar(K, RP, P):
    """Posição dos ossos que ninguém ligou, pela proporção do molde em volta dos que existem."""
    n = [x for x in K if x in RP]
    r = [np.linalg.norm(K[a] - K[b]) / np.linalg.norm(RP[a] - RP[b]) for i, a in enumerate(n) for b in n[:i] if np.linalg.norm(RP[a] - RP[b]) > 5]
    e = float(np.median(r)) if r else 0.0
    if e <= 1e-9:
        e = max(np.ptp(P[:, 2]), 1e-6) / (RP["Head"][2] * 1.14)
    J = dict(K)

    def por(x, ref):
        J[x] = J[ref] + e * (RP[x] - RP[ref])
    if not any(x in J for x in TRONCO):
        ref = next((x for x in ("L UpperArm", "R UpperArm", "L Thigh", "R Thigh", *n) if x in J), None)
        if ref:
            por("Spine2" if ref[2:] in CADEIA[0] else "Pelvis", ref)
        else:
            a, b = P.min(0), P.max(0)
            J["Pelvis"] = np.array([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, a[2]]) + e * RP["Pelvis"]
    if "Pelvis" not in J and "L Thigh" in J and "R Thigh" in J:
        J["Pelvis"] = (J["L Thigh"] + J["R Thigh"]) / 2 + e * (RP["Pelvis"] - (RP["L Thigh"] + RP["R Thigh"]) / 2)
    tem = [x for x in TRONCO if x in J]
    alt = {x: RP[x][2] for x in TRONCO}
    for x in TRONCO:
        if x not in J:
            i = TRONCO.index(x)
            a = [y for y in tem if TRONCO.index(y) < i]
            b = [y for y in tem if TRONCO.index(y) > i]
            if a and b:
                t = (alt[x] - alt[a[-1]]) / max(alt[b[0]] - alt[a[-1]], 1e-6)
                J[x] = J[a[-1]] + (J[b[0]] - J[a[-1]]) * t
            else:
                por(x, a[-1] if a else b[0])
    for s in ("L ", "R "):
        for cad, raiz in ((CADEIA[0], "Neck"), (CADEIA[1], "Pelvis")):
            for i, o in enumerate(cad):
                if s + o in J:
                    continue
                dep = next((s + q for q in cad[i + 1:] if s + q in J), None)
                ant = s + cad[i - 1] if i else raiz
                if dep and o == "Clavicle":
                    J[s + o] = J["Neck"] + (J[dep] - J["Neck"]) * .22
                elif dep and i:
                    c = [ant, *(s + q for q in cad[i:cad.index(dep[2:]) + 1])]
                    q = np.r_[0, np.cumsum([np.linalg.norm(RP[b] - RP[a]) for a, b in zip(c, c[1:])])]
                    J[s + o] = J[ant] + (J[dep] - J[ant]) * (q[1] / q[-1])
                elif dep:
                    por(s + o, dep)
                else:
                    por(s + o, ant)
    return J


def _u(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else v * 0


def _base(a, b):
    a = _u(a)
    b = _u(b - a * (a @ b))
    return np.stack([a, b, np.cross(a, b)], 1)


def _parte(R, t):
    """Fração t da rotação R."""
    an = np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))
    if an < 1e-6 or np.pi - an < 1e-3:
        return R if t >= 1 or an < 1e-6 else np.eye(3)
    k = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]]) / (2 * np.sin(an))
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(an * t) * K + (1 - np.cos(an * t)) * K @ K


def _giros(J, RF, RP, dedos):
    """Rotação de cada osso para sair da pose do arquivo e chegar na do molde."""
    from . import dependencias as dep
    sw = dep.addon("bind_axes")._swing

    def swing(a, b):
        return sw(_u(a), _u(b)) if np.linalg.norm(a) > 1e-6 and np.linalg.norm(b) > 1e-6 else np.eye(3)
    X, Z = np.array([1., 0, 0]), np.array([0, 0, 1.])
    G = {}
    G["Pelvis"] = _base(X, Z) @ _base(J["L Thigh"] - J["R Thigh"], Z).T
    ob, tr = _u(J["L UpperArm"] - J["R UpperArm"]), _u(J["Neck"] - J["Spine"])
    tm = _u(RP["Neck"] - RP["Spine"])
    fr = _u(np.cross([ob[0], ob[1], 0], Z))                            # frente do peito
    inc = np.arctan2(-(tr @ fr), tr[2])
    if abs(inc) < np.radians(18):                                      # tronco em pé: a inclinação é do próprio corpo, fica como está
        tm = np.array([0, np.sin(inc), np.cos(inc)])
    pe = _base(X, tm) @ _base(ob, tr).T
    dif = pe @ G["Pelvis"].T
    for o, t in (("Spine", 1 / 3), ("Spine1", 2 / 3), ("Spine2", 1)):
        G[o] = _parte(dif, t) @ G["Pelvis"]
    G["Neck"], G["Head"] = _parte(pe, .5), np.eye(3)                  # a cabeça já olha para a frente na pose de origem
    for s in ("L ", "R "):
        def d(a, b, Q=J, s=s):
            return Q[s + b] - Q[s + a]
        G[s + "Clavicle"] = swing(pe @ d("Clavicle", "UpperArm"), d("Clavicle", "UpperArm", RP)) @ pe
        for a, b, c, pai in (("UpperArm", "Forearm", "Hand", G[s + "Clavicle"]), ("Thigh", "Calf", "Foot", G["Pelvis"])):
            v1, v2 = _u(d(a, b)), _u(d(b, c))
            f1, f2 = RF[s + a], RF[s + b]
            t1, t2 = _u(d(a, b, RP)), _u(d(b, c, RP))
            if v1 @ v2 < np.cos(np.radians(20)):                       # bem dobrado: a dobra diz o giro (no jogo ela vai para -Y do osso)
                n = np.cross(v1, v2)
                G[s + a] = _base(t1, f1[:, 2] - t1 * (t1 @ f1[:, 2])) @ _base(v1, -n).T
                G[s + b] = _base(t2, f2[:, 2] - t2 * (t2 @ f2[:, 2])) @ _base(v2, -n).T
            else:
                G[s + a] = swing(pai @ v1, t1) @ pai
                G[s + b] = swing(G[s + a] @ v2, t2) @ G[s + a]
        # pé: aponta para onde o do molde aponta; numa perna reta o giro vem da coxa
        p, q = d("Foot", "Toe0"), d("Foot", "Toe0", RP)
        h = G[s + "Calf"] @ p
        if np.linalg.norm(h[:2]) > 1e-6:
            a = np.arctan2(q[1], q[0]) - np.arctan2(h[1], h[0])
            a = (a + np.pi) % (2 * np.pi) - np.pi
            Q = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
            if _u(d("Thigh", "Calf")) @ _u(d("Calf", "Foot")) >= np.cos(np.radians(20)):
                for o in ("Thigh", "Calf"):
                    t = _u(d("Thigh" if o == "Thigh" else "Calf", "Calf" if o == "Thigh" else "Foot", RP))
                    G[s + o] = swing(Q @ t, t) @ Q @ G[s + o]
        pl = _base([p[0], p[1], 0], Z)                                 # a sola continua no plano em que estava em relação ao chão
        G[s + "Foot"] = G[s + "Toe0"] = _base([q[0], q[1], 0], Z) @ pl.T if np.linalg.norm(p[:2]) > 1e-6 else G[s + "Calf"]
        m = G[s + "Forearm"]
        f, t = dedos.get(s + "Finger1"), dedos.get(s + "Finger0")
        if f is not None:
            a, b = f - J[s + "Hand"], RP[s + "Finger1"] - RP[s + "Hand"]
            m = swing(m @ a, b) @ m
            if t is not None and np.linalg.norm(np.cross(_u(a), _u(t - J[s + "Hand"]))) > .2:
                m = _base(b, RP[s + "Finger0"] - RP[s + "Hand"]) @ _base(a, t - J[s + "Hand"]).T
        G[s + "Hand"] = m
    return G


def montar(m: Modelo, mol) -> Modelo:
    """Preenche juntas, posições e pesos de 'm' (uma cópia) a partir de m.mapa; muda a pose da malha quando m.endireitar."""
    mapa = {n: a for n, a in m.mapa.items() if n in m.ossos and a[6:] in JUNTA}
    need(mapa, "Ligue pelo menos um osso do modelo a um osso do MUA.")
    RF, RP = _molde_reto(mol)
    O, pais, OJ = m.ossos, m.ossos_pai, np.array(m.OJ, float)
    if len(OJ) < len(O):                           # ossos que vieram de peças separadas: posição da junta em que ficam
        OJ = np.vstack([OJ, m.J[np.array(m.casa[len(OJ):], int)]])
    acima = [_antepassados(pais, i) for i in range(len(O))]
    ix: dict[str, list[int]] = {}
    for i, n in enumerate(O):
        if n in mapa:
            ix.setdefault(mapa[n][6:], []).append(i)
    ligados = [i for L in ix.values() for i in L]
    peso = np.bincount(m.PO[:, 2].astype(int), m.PO[:, 0], len(O))
    K, dono = {}, {}
    for a, L in ix.items():
        T = [i for i in L if not any(j in L for j in acima[i])]
        dono[a] = max(T, key=lambda i: (sum(i in acima[j] for j in ligados), peso[i]))
        K[a] = OJ[T].mean(0) if "Finger" in a else OJ[dono[a]]
    # ---- de pé, de frente e com a altura do molde
    G = _orientar(K, m.P)
    P = m.P @ G.T
    K = {a: G @ p for a, p in K.items()}
    usa = [i for i, p in enumerate(m.pecas) if p.usar and p.tris and not p.arma] or [i for i, p in enumerate(m.pecas) if p.usar and p.tris]
    vu = np.unique(m.pi[m.F[np.isin(m.fm, usa)]]) if usa else np.arange(len(P))
    dedos = {a: K.pop(a) for a in [x for x in K if "Finger" in x]}
    J = _completar(K, RP, P[vu])
    calc = [x for x in JUNTA if x not in K and "Finger" not in x and x not in ("Neck", "Spine", "Spine1", "Spine2")]
    if calc:
        m.log.append("ossos que ninguém ligou, calculados pelo tamanho do corpo: " + ", ".join(calc))
    sola = P[vu, 2].min()
    esc = RP["Head"][2] / max(J["Head"][2] - sola, 1e-6) if J["Head"][2] > sola else 1.0
    P = (P - [0, 0, sola]) * esc
    J, dedos = ({a: (p - [0, 0, sola]) * esc for a, p in Q.items()} for Q in (J, dedos))
    # ---- em que junta cada osso fica
    nomes = [JUNTA[x] for x in JUNTA if x in J or x in dedos]
    seg = seguir(O, pais, mapa)
    eixo = {i for a in ("Head", "Neck", "L UpperArm", "R UpperArm", "L Clavicle", "R Clavicle") if a in dono for i in acima[dono[a]]}
    casa, extra = [], []
    for i, n in enumerate(O):
        a = seg[i][6:]
        j = JUNTA.get(a, "HIPS")
        # ligado à mão no tronco sem ser da coluna (capa, enfeite): fica só nesse osso, sem dividir pela altura
        k = next((x for x in (i, *acima[i]) if O[x] in mapa), None)
        if k is not None and a in ("Spine", "Spine1", "Spine2") and k != dono[a] and k not in eixo and not m.sem_ossos:
            j = "=Bip01 " + a
            if j not in nomes:
                nomes.append(j)
                extra.append(a)
        casa.append(nomes.index(j))
    # ---- pose
    pos = {**J, **dedos}
    novo = dict(pos)
    if m.endireitar:
        R = _giros(J, RF, RP, dedos)
        pai = {"Spine": "Pelvis", "Spine1": "Spine", "Spine2": "Spine1", "Neck": "Spine2", "Head": "Neck"}
        for s in ("L ", "R "):
            pai.update({s + "Clavicle": "Spine2", s + "UpperArm": s + "Clavicle", s + "Forearm": s + "UpperArm", s + "Hand": s + "Forearm",
                        s + "Thigh": "Pelvis", s + "Calf": s + "Thigh", s + "Foot": s + "Calf", s + "Toe0": s + "Foot"})
            pai.update({s + f: s + "Hand" for f in ("Finger0", "Finger01", "Finger1", "Finger11")})
            R.update({s + f: R[s + "Hand"] for f in ("Finger0", "Finger01", "Finger1", "Finger11")})
        for a in JUNTA:
            if a in pos and a in pai:
                novo[a] = novo[pai[a]] + R[pai[a]] @ (pos[a] - pos[pai[a]])
        W = np.zeros((len(P), len(nomes)))
        np.add.at(W, (m.PO[:, 1].astype(int), np.array(casa)[m.PO[:, 2].astype(int)]), m.PO[:, 0])
        s_ = W.sum(1)
        W[s_ <= 1e-6, nomes.index("HIPS")] = 1
        W /= W.sum(1, keepdims=True)
        V = np.zeros_like(P)
        inv = {v: k for k, v in JUNTA.items()}
        for k, n in enumerate(nomes):
            a = n[7:] if n[0] == "=" else inv[n]
            V += W[:, k:k + 1] * ((P - pos[a]) @ R[a].T + novo[a])
        P = V
        q = P[vu, 2].min()
        P = P - [0, 0, q]
        novo = {a: p - [0, 0, q] for a, p in novo.items()}
    m.P = P
    m.juntas = nomes
    m.J = np.array([novo[n[7:]] if n[0] == "=" else novo[next(a for a, b in JUNTA.items() if b == n)] for n in nomes])
    m.pais = [0] * len(nomes)
    m.casa = casa
    lista = np.column_stack([m.PO[:, 0], m.PO[:, 1], np.array(casa)[m.PO[:, 2].astype(int)]]) if len(m.PO) else []
    m.pesos(lista)
    m.W[m.W.sum(1) <= 1e-6, nomes.index("HIPS")] = 1
    for s, A in (("L ", "LEFT"), ("R ", "RIGHT")):                     # o motor usa a média dos quatro dedos
        for f, q in (("Finger1", "1"), ("Finger11", "2")):
            if s + f in novo:
                for d in DEDOS:
                    if d != "MIDDLE":
                        m.juntas.append(f"{A}HAND{d}{q}")
                        m.pais.append(0)
                        m.J = np.vstack([m.J, novo[s + f]])
                        m.W = np.hstack([m.W, np.zeros((len(P), 1))])
    m.generico, m.mapa = False, {}
    return m
