"""Motor: Modelo (malha + pesos com nomes de junta) + Molde (esqueleto do MUA) -> skin .igb. Sem tkinter.

Resumo do método: o corpo é escalado para a altura do molde sem deformar; as juntas do modelo dão a posição dos ossos e o
molde dá a orientação deles (é a orientação que faz as animações do jogo servirem)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from . import dependencias as dep
from . import moldes as md
from .modelo import Modelo, need
from .texturas import preparar

DEDOS = ("INDEX", "MIDDLE", "RING", "PINKY")
BRACO = ("SHOULDER", "ELBOW", "WRIST", "HAND")
PERNA = ("HIP", "KNEE", "ANKLE", "FOOT", "PELVIS")

# junta do modelo -> osso do Bip01
MAPA = {"ROOT": "Pelvis", "HIPS": "Pelvis", "PELVIS": "Pelvis", "SPINE1": "Spine", "SPINE2": "Spine1", "SPINE3": "Spine2",
        "NECK": "Neck", "HEAD": "Head", "BROW": "Head", "MOUTH": "Head"}
for _a, _b in (("LEFT", "L "), ("RIGHT", "R ")):
    MAPA.update({_a + k: _b + v for k, v in dict(
        HIP="Thigh", KNEE="Calf", ANKLE="Foot", FOOT="Toe0", CLAVICLE="Clavicle", SHOULDER="UpperArm", SHOULDERTWIST="UpperArm",
        ELBOW="Forearm", ELBOWTWIST="Forearm", WRIST="Hand", HOLD="Hand", HANDTHUMB1="Finger0", HANDTHUMB2="Finger01",
        HANDTHUMB3="Finger01").items()})
    for _f in DEDOS:
        MAPA.update({f"{_a}HAND{_f}1": _b + "Finger1", f"{_a}HAND{_f}2": _b + "Finger11", f"{_a}HAND{_f}3": _b + "Finger11"})
MAPA = {k: "Bip01 " + v for k, v in MAPA.items()}
MINIMO = ("HIPS", "SPINE1", "SPINE2", "SPINE3", "NECK", "HEAD") + tuple(
    s + j for s in ("LEFT", "RIGHT") for j in ("HIP", "KNEE", "ANKLE", "CLAVICLE", "SHOULDER", "ELBOW", "WRIST"))


@dataclass
class Opcoes:
    altura: str = ""            # skin .igb cuja altura (cabeça e quadril) o resultado deve ter; vazio = a do molde
    perna: float = 0.0          # alonga a perna para a sola descer isso (pé flutuando)
    capa: bool = True           # dobra a capa para cair como a do Superman do jogo


@dataclass
class Resultado:
    dados: bytes = b""
    tris: int = 0
    partes: int = 0
    escala: float = 1.0
    log: list = field(default_factory=list)


def unit(v):
    return v / np.linalg.norm(v)


def volume(v, f):
    return np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum() / 6


def _tem(nome, partes):
    return any(x in nome for x in partes)


# ------------------------------------------------------------------ recorte por máscara
def cortar_mascara(m: Modelo, k: int):
    """Corta a malha da peça k na borda da máscara (preto = furo); perto da borda os triângulos são divididos antes."""
    mk = np.asarray(Image.open(m.pecas[k].mascara).convert("L")) > 127
    h, w = mk.shape
    ed = np.argwhere(mk[1:, 1:] != mk[:-1, :-1])[::2] + 1.
    sel = m.fm == k
    if not len(ed) or not sel.any():
        return
    P, W, C, O = [*m.P], [*m.W], [*m.cw], [*m.fora_chao]
    pi, uv = [*m.pi], [*m.uv]

    def sd(u, v):
        x, y = (u - np.floor(u)) * w, (v - np.floor(v)) * h
        return (1 if mk[min(int(y), h - 1), min(int(x), w - 1)] else -1) * max(np.hypot(ed[:, 0] - y, ed[:, 1] - x).min(), .01)

    def mix(a, b, t):
        ia, ib = pi[a], pi[b]
        P.append(P[ia] * (1 - t) + P[ib] * t)
        W.append(W[ia] * (1 - t) + W[ib] * t)
        C.append(C[ia] * (1 - t) + C[ib] * t)
        O.append(O[ia])
        pi.append(len(P) - 1)
        uv.append(uv[a] * (1 - t) + uv[b] * t)
        return len(pi) - 1

    D: dict[int, float] = {}

    def dist(i):
        if i not in D:
            D[i] = sd(*uv[i])
        return D[i]
    tr = [tuple(int(x) for x in f) for f in m.F[sel]]
    for _ in range(2):
        mid: dict = {}
        nt = []

        def meio(a, b):
            c = (min(a, b), max(a, b))
            if c not in mid:
                mid[c] = mix(*c, .5)
            return mid[c]
        for a, b, d in tr:
            q = [dist(i) for i in (a, b, d)]
            L = max(np.hypot((uv[i][0] - uv[j][0]) * w, (uv[i][1] - uv[j][1]) * h) for i, j in ((a, b), (b, d), (d, a)))
            if min(q) > L or max(q) < -L:
                nt.append((a, b, d))
                continue
            x, y, z = meio(a, b), meio(b, d), meio(d, a)
            nt += [(a, x, z), (x, b, y), (z, y, d), (x, y, z)]
        tr = nt
    cut: dict = {}

    def corte(a, b):
        c = (min(a, b), max(a, b))
        if c not in cut:
            cut[c] = mix(*c, dist(c[0]) / (dist(c[0]) - dist(c[1])))
        return cut[c]
    nt = []
    for f in tr:
        o = []
        for a, b in zip(f, f[1:] + f[:1]):
            if dist(a) > 0:
                o.append(a)
            if dist(a) * dist(b) < 0:
                o.append(corte(a, b))
        nt += [(o[0], o[i], o[i + 1]) for i in range(1, len(o) - 1)]
    m.log.append(f"{m.pecas[k].nome}: recorte {int(sel.sum())} -> {len(nt)} triângulos")
    m.F = np.vstack([m.F[~sel], np.array(nt, int).reshape(-1, 3)])
    m.fm = np.r_[m.fm[~sel], np.full(len(nt), k)]
    m.P, m.W, m.cw, m.fora_chao, m.pi, m.uv = np.array(P), np.array(W), np.array(C), np.array(O, bool), np.array(pi), np.array(uv)


def reduzir(m: Modelo, limite: int, taxas: dict | None = None):
    """Reduz a malha no Blender quando as peças ligadas passam do limite (ou quando uma peça tem fração própria)."""
    usa = m.usadas()
    total = sum(m.pecas[i].tris for i in usa)
    geral = min(1.0, limite / total) if limite and total > limite else 1.0
    tx = [None] * len(m.pecas)
    for i in usa:
        p = m.pecas[i]
        r = p.reducao if p.reducao is not None else (geral if p.tris > 300 else 1.0)
        tx[i] = float(max(.02, min(1.0, r)))
    if all(tx[i] >= 1 for i in usa):
        return
    r = dep.rodar_blender("reduz", dict(P=m.P, W=m.W, pi=m.pi, uv=m.uv, F=m.F, fm=m.fm, taxa=tx, capa=m.cw))
    fora = {tuple(np.round(x, 3)) for x in m.P[m.fora_chao]}
    m.P, m.W, m.pi, m.uv, m.F, m.fm, m.cw = (r[k] for k in ("P", "W", "pi", "uv", "F", "fm", "capa"))
    m.fora_chao = np.array([tuple(np.round(x, 3)) in fora for x in m.P], bool) if fora else np.zeros(len(m.P), bool)
    m.log.append(f"malha reduzida de {total} para {len(m.F)} triângulos")


# ------------------------------------------------------------------ juntas que faltam
def _completar_juntas(m: Modelo):
    ix = {n: i for i, n in enumerate(m.juntas)}
    J, P0 = [*np.asarray(m.J, float)], list(m.pais)
    nomes = list(m.juntas)
    criadas = []

    def nova(n, p):
        if n not in ix:
            ix[n] = len(nomes)
            nomes.append(n)
            J.append(p)
            P0.append(0)
            criadas.append(n)
    for a in ("LEFT", "RIGHT"):
        w = J[ix[a + "WRIST"]]
        d = w - J[ix[a + "ELBOW"]]
        L = np.linalg.norm(d)
        d = d / L
        fr = np.array([0, -1., 0])
        fr -= d * (fr @ d)
        fr /= np.linalg.norm(fr)
        nova(a + "FOOT", J[ix[a + "ANKLE"]] * [1, 1, .3] + [0, -.45 * L, 0])
        for f in DEDOS + ("THUMB",):
            g = a + "HAND" + f
            c = .6 * d + .8 * fr if f == "THUMB" else d
            nova(g + "1", w + c * L * (.15 if f == "THUMB" else .38))
            nova(g + "2", J[ix[g + "1"]] + c * L * .15)
            nova(g + "3", 2 * J[ix[g + "2"]] - J[ix[g + "1"]])
    W = np.zeros((len(m.P), len(nomes)))
    W[:, :m.W.shape[1]] = m.W
    if criadas:
        m.log.append("juntas calculadas (o modelo não tem): " + (", ".join(criadas) if len(criadas) < 5 else f"{len(criadas)}, a maioria dos dedos" if sum("HAND" in x for x in criadas) * 2 > len(criadas) else str(len(criadas))))
    return nomes, P0, np.array(J), W


def _mapa(nomes, pais):
    M = dict(MAPA)
    M.update({n: n[n.index("Bip01"):] for n in nomes if n[0] == "="})     # escolhido por quem usa (Modelo.ligar_ossos)
    for i, n in enumerate(nomes):          # osso extra: segue o pai conhecido
        if n not in M:
            p = i
            while nomes[p] not in M and pais[p] != p:
                p = pais[p]
            M[n] = M.get(nomes[p], MAPA["HIPS"])
    return M


# ------------------------------------------------------------------ molde
def _preparar_molde(mol: md.Molde, op: Opcoes, log):
    ossos = [o for o in mol.ossos if o[0].startswith("Bip01") and not o[0].endswith(".001")]
    RF, RP = {o[0]: o[3] for o in ossos}, {o[0]: o[2] for o in ossos}
    d = RP["Bip01 L Thigh"] - RP["Bip01 R Thigh"]      # skin modelada de lado: vira para a frente
    gz = -np.arctan2(d[1], d[0])
    gz = np.round(gz / (np.pi / 2)) * np.pi / 2
    if gz:
        Q = np.round(np.array([[np.cos(gz), -np.sin(gz), 0], [np.sin(gz), np.cos(gz), 0], [0, 0, 1]]))
        RF, RP = {k: Q @ v for k, v in RF.items()}, {k: Q @ v for k, v in RP.items()}
        log.append(f"molde girado {np.degrees(gz):.0f} graus para ficar de frente")
    dv = {}
    for s in "LR":                                      # clavícula torta de um lado: espelha a do lado bom
        d = RP[f"Bip01 {s} UpperArm"] - RP[f"Bip01 {s} Clavicle"]
        dv[s] = np.degrees(np.arccos(np.clip(RF[f"Bip01 {s} Clavicle"][:, 0] @ d / np.linalg.norm(d), -1, 1)))
    for s, o in ("LR", "RL"):
        if dv[s] > 40 and dv[o] < 15:
            f = RF[f"Bip01 {o} Clavicle"] * np.array([[-1], [1], [1]])
            RF[f"Bip01 {s} Clavicle"] = np.stack([f[:, 0], f[:, 1], np.cross(f[:, 0], f[:, 1])], 1)
            log.append(f"clavícula {s} do molde estava {dv[s]:.0f} graus fora; copiada do outro lado")
    if op.altura:
        a = {o[0]: o[2] for o in md.ler_igb(op.altura)[0]}
        e = a["Bip01 Head"][2] / RP["Bip01 Head"][2]
        RP = {k: v * e for k, v in RP.items()}
        qz = (a["Bip01 L Thigh"][2] + a["Bip01 R Thigh"][2]) / 2
        RP["Bip01"] = np.array([*RP["Bip01"][:2], qz])
        log.append(f"altura copiada de {os.path.basename(op.altura)}: molde x{e:.3f}")
    return [(o[0], o[1]) for o in ossos], RF, RP


def _dobrar_capa(V, CW, RP, log):
    """Dobra a capa para o perfil da capa do Superman do jogo, mantendo comprimento e pregas."""
    pf = md.capa_padrao()
    e = RP["Bip01 Head"][2] / pf["cabeca"]
    zt, yt = np.array(pf["z"]) * e, np.array(pf["y"]) * e
    st = np.r_[0, np.cumsum(np.hypot(np.diff(zt), np.diff(yt)))]
    an = np.arctan2(np.gradient(yt, st), -np.gradient(zt, st))        # ângulo para trás em cada comprimento
    c = V[np.where(CW > .5)[0]]
    ztop, zb = c[:, 2].max(), c[:, 2].min()
    zs = np.linspace(ztop, zb, 25)
    h2 = (ztop - zb) / 24
    lim = np.percentile(c[:, 1], 3)
    ys = np.array([(lambda a: (a.min() + a.max()) / 2 if len(a) else np.nan)(c[(abs(c[:, 2] - z) < h2) & (c[:, 1] > lim), 1]) for z in zs])
    ok = ~np.isnan(ys)
    if ok.sum() < 3 or ztop - zb < 1:
        return np.zeros(len(V))
    ys = np.interp(-zs, -zs[ok], ys[ok])
    ys = np.convolve(np.r_[ys[0], ys[0], ys, ys[-1], ys[-1]], np.ones(5) / 5, "valid")
    i0 = np.argmin(abs(zs - min(ztop, RP["Bip01 Neck"][2] * .965)))
    zs, ys = zs[i0:], ys[i0:]
    if len(zs) < 3:
        return np.zeros(len(V))
    ss = np.r_[0, np.cumsum(np.hypot(np.diff(zs), np.diff(ys)))]
    a0 = np.arctan2(np.gradient(ys, ss), -np.gradient(zs, ss))
    at = np.maximum(np.interp(ss, st, an), a0)
    bl = np.clip(ss / (.12 * ss[-1]), 0, 1)
    ag = a0 * (1 - bl) + at * bl
    Cy = ys[0] + np.r_[0, np.cumsum(np.diff(ss) * np.sin((ag[1:] + ag[:-1]) / 2))]
    Cz = zs[0] - np.r_[0, np.cumsum(np.diff(ss) * np.cos((ag[1:] + ag[:-1]) / 2))]
    q = (CW > 0) & (V[:, 2] < zs[0])
    v = V[q]
    sv = np.interp(-v[:, 2], -zs, ss)
    dy, dz, rt = v[:, 1] - np.interp(sv, ss, ys), np.minimum(0, v[:, 2] - zs[-1]), np.interp(sv, ss, ag - a0)
    nv = v.copy()
    nv[:, 1] = np.interp(sv, ss, Cy) + dy * np.cos(rt) - dz * np.sin(rt)
    nv[:, 2] = np.interp(sv, ss, Cz) + dy * np.sin(rt) + dz * np.cos(rt)
    if nv[:, 2].min() < 1:
        f = (zs[0] - 1) / (zs[0] - nv[:, 2].min())
        nv[:, 2] = zs[0] - (zs[0] - nv[:, 2]) * f
        log.append(f"capa encurtada x{f:.2f} para não entrar no chão")
    V[q] = v + (nv - v) * CW[q][:, None]
    cs = np.zeros(len(V))
    cs[q] = np.clip(sv / (.15 * ss[-1]), 0, 1)
    return cs


# ------------------------------------------------------------------ conversão
def converter(m: Modelo, mol: md.Molde, nome: str, op: Opcoes | None = None, pecas=None, cache_tex: dict | None = None) -> Resultado:
    """Converte as peças ligadas (ou só as de 'pecas'). Não mexe em 'm'."""
    op = op or Opcoes()
    ec, swing = dep.addon("export_core"), dep.addon("bind_axes")._swing
    raiz = dep.addon("root_motion").normalize_actor_root
    res = Resultado()
    log = res.log
    falta = [j for j in MINIMO if j not in m.juntas]
    need(not falta, "O modelo não tem um esqueleto de pessoa que eu reconheça. Faltam: " + ", ".join(falta[:8]) + ".")
    usa = m.usadas(pecas)
    need(usa, "Nenhuma peça ligada para converter.")
    sel = np.isin(m.fm, usa)
    faces, fm = m.F[sel], m.fm[sel]
    nomes, pais, T, W = _completar_juntas(m)
    ix = {n: i for i, n in enumerate(nomes)}
    M = _mapa(nomes, pais)
    ossos, RF, RP = _preparar_molde(mol, op, log)
    P = m.P.copy()
    # ---- escala e altura do quadril iguais às do molde
    vu = np.unique(m.pi[faces])
    chao = vu[~m.fora_chao[vu]]
    sola = P[chao if len(chao) else vu, 2].min()
    P[:, 2] -= sola
    T[:, 2] -= sola
    hip = (T[ix["LEFTHIP"]] + T[ix["RIGHTHIP"]]) / 2
    alvo = RP["Bip01"][2]                                  # a animação guia o Bip01: o quadril fica na altura dele
    res.escala = ESC = RP["Bip01 Head"][2] / T[ix["HEAD"]][2]
    log.append(f"escala {ESC:.4f}, junta do quadril movida {alvo - hip[2] * ESC:.2f}")
    W = W / np.maximum(W.sum(1, keepdims=True), 1e-9)
    braco = W[:, [i for i, n in enumerate(nomes) if _tem(n, BRACO) or (n[0] == "=" and _tem(M[n], ("UpperArm", "Forearm", "Hand", "Finger")))]].sum(1) > .5

    def ajusta(p):
        return (p - [0, hip[1], 0]) * ESC
    V = ajusta(P)
    J = ajusta(T)
    if op.perna:
        e = 1 + float(op.perna) / alvo
        lo = (V[:, 2] < alvo) & ~braco
        V[lo, 2] = alvo - (alvo - V[lo, 2]) * e
        for i, n in enumerate(nomes):
            if _tem(n, PERNA):
                J[i, 2] = min(J[i, 2], alvo - (alvo - J[i, 2]) * e)
    CW = m.cw.copy()
    for i in usa:
        if m.pecas[i].papel == "capa":
            q = np.unique(m.pi[faces[fm == i]])
            if CW[q].max(initial=0) <= 0:
                CW[q] = 1.0
    CW = CW if op.capa and any(m.pecas[i].papel == "capa" for i in usa) and CW.max(initial=0) > .5 else None
    CS = _dobrar_capa(V, CW, RP, log) if CW is not None else None

    def j(n):
        return J[ix[n]]
    # ---- ossos novos: posição do modelo, orientação do molde
    H, F = {}, {n: f.copy() for n, f in RF.items()}
    J[ix["LEFTHIP"], 2] = J[ix["RIGHTHIP"], 2] = alvo
    mid = (j("LEFTHIP") + j("RIGHTHIP")) / 2
    mid[0] = 0
    H["Bip01"] = H["Bip01 Pelvis"] = mid
    H["Bip01 Spine"] = mid + [0, 0, .22]
    cad = np.array([mid, j("SPINE1"), j("SPINE2"), j("SPINE3"), j("NECK")])

    def na_altura(z):
        return np.array([0, np.interp(z, cad[:, 2], cad[:, 1]), z])
    H["Bip01 Spine1"], H["Bip01 Spine2"] = na_altura(RP["Bip01 Spine1"][2]), na_altura(RP["Bip01 Spine2"][2])
    H["Bip01 Neck"], H["Bip01 Head"] = j("NECK"), j("HEAD")

    def base(a, b):
        a = unit(a)
        b = unit(b - a * (a @ b))
        return np.stack([a, b, np.cross(a, b)], 1)
    for a, s in (("LEFT", "Bip01 L "), ("RIGHT", "Bip01 R ")):
        for k, v in dict(HIP="Thigh", KNEE="Calf", ANKLE="Foot", FOOT="Toe0", CLAVICLE="Clavicle", SHOULDER="UpperArm",
                         ELBOW="Forearm", WRIST="Hand", HANDTHUMB1="Finger0", HANDTHUMB2="Finger01").items():
            H[s + v] = j(a + k)

        def media(q, a=a):
            return np.mean([j(a + "HAND" + f + q) for f in DEDOS], 0)
        H[s + "Finger1"], H[s + "Finger11"] = media("1"), media("2")
        for b, c in (("Thigh", "Calf"), ("Calf", "Foot"), ("UpperArm", "Forearm"), ("Forearm", "Hand")):
            F[s + b] = swing(RF[s + b][:, 0], H[s + c] - H[s + b]) @ RF[s + b]
        D = base(H[s + "Finger1"] - H[s + "Hand"], H[s + "Finger0"] - H[s + "Hand"]) @ base(
            RP[s + "Finger1"] - RP[s + "Hand"], RP[s + "Finger0"] - RP[s + "Hand"]).T
        F[s + "Hand"] = D @ RF[s + "Hand"]
        for b, d in (("Finger0", H[s + "Finger01"] - H[s + "Finger0"]), ("Finger01", j(a + "HANDTHUMB3") - H[s + "Finger01"]),
                     ("Finger1", H[s + "Finger11"] - H[s + "Finger1"]), ("Finger11", media("3") - H[s + "Finger11"])):
            f = D @ RF[s + b]
            F[s + b] = swing(f[:, 0], d) @ f if np.linalg.norm(d) > 1e-9 else f
        y = np.subtract(*(np.arctan2(d[1], d[0]) for d in (H[s + "Toe0"] - H[s + "Foot"], RP[s + "Toe0"] - RP[s + "Foot"])))
        c, n = np.cos(y), np.sin(y)
        Z = np.array([[c, -n, 0], [n, c, 0], [0, 0, 1]])
        F[s + "Foot"], F[s + "Toe0"] = Z @ RF[s + "Foot"], Z @ RF[s + "Toe0"]
    if mol.tipo != "F":                                    # clavícula perto do pescoço e apontada para o braço, como nas skins do jogo;
        for a, s, lado in (("LEFT", "Bip01 L ", 1), ("RIGHT", "Bip01 R ", -1)):    # torta, a animação puxa os ombros para dentro
            c = H["Bip01 Neck"] + F["Bip01 Neck"] @ np.array([-2.42, .84, lado * .3])
            F[s + "Clavicle"] = swing(RF[s + "Clavicle"][:, 0], H[s + "UpperArm"] - c) @ RF[s + "Clavicle"]
            H[s + "Clavicle"] = c
    skin = ec.XSkin(nome)
    bi: dict[str, int] = {}
    for b, pn in ossos:
        pn = pn if pn in H else None
        if b not in H:                                    # pontas e pegadas: mesmo deslocamento em relação ao pai
            if pn is None:
                continue
            H[b] = H[pn] + F[pn] @ (RF[pn].T @ (RP[b] - RP[pn]))
            F[b] = F[pn] @ RF[pn].T @ RF[b]
        bi[b] = len(skin.bones)
        skin.bones.append(ec.XBone(b, bi[pn] if pn else -1, H[b], F[b]))
    # ---- malha: lado dos triângulos, normais
    pi, uv = m.pi, m.uv
    pf = pi[faces]
    if mol.volume * volume(V, pf) < 0:
        faces = faces[:, ::-1].copy()
        pf = pi[faces]
    fn = np.cross(V[pf[:, 1]] - V[pf[:, 0]], V[pf[:, 2]] - V[pf[:, 0]]) * (1 if volume(V, pf) > 0 else -1)
    _, junto = np.unique(np.round(V, 3), axis=0, return_inverse=True)
    junto = junto.ravel()
    N = np.zeros((junto.max() + 1, 3))
    for c in range(3):
        e1, e2 = V[pf[:, (c + 1) % 3]] - V[pf[:, c]], V[pf[:, (c + 2) % 3]] - V[pf[:, c]]
        ang = np.arccos(np.clip((e1 * e2).sum(1) / np.maximum(np.linalg.norm(e1, axis=1) * np.linalg.norm(e2, axis=1), 1e-12), -1, 1))
        np.add.at(N, junto[pf[:, c]], fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12) * ang[:, None])
    N = N[junto]
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    # ---- pesos: tronco dividido como nas skins do jogo (do meio do peito para cima é Spine2)
    W2 = np.zeros((len(P), len(skin.bones)))
    escolha = [i for i, n in enumerate(nomes) if n[0] == "="]      # quem usa escolheu o osso: entra no fim, sem redistribuir
    for i in escolha:
        need(M[nomes[i]] in bi, f"O esqueleto base não tem o osso {M[nomes[i]]}.")
    for i, n in enumerate(nomes):
        if i not in escolha:
            W2[:, bi[M[n]]] += W[:, i]

    def tronco(*a):
        return sum(W[:, i] for i, n in enumerate(nomes) if n[0] != "=" and M[n][6:] in a)
    sp1, cima = tronco("Spine"), tronco("Spine1", "Spine2")
    za, zb = H["Bip01 Spine"][2], H["Bip01 Spine2"][2]
    f = np.clip((V[:, 2] - (za + .35 * (zb - za))) / (.55 * (zb - za)), 0, 1)
    f = f * f * (3 - 2 * f)
    g = np.clip((V[:, 2] - (za + .55 * (zb - za))) / (.6 * (zb - za)), 0, 1)
    g = g * g * (3 - 2 * g)
    s2 = cima * np.maximum(g, .0) + sp1 * g * .5
    resto = sp1 + cima - s2
    W2[:, bi["Bip01 Spine2"]], W2[:, bi["Bip01 Spine1"]], W2[:, bi["Bip01 Spine"]] = s2, resto * f, resto * (1 - f)
    if CW is not None:
        fx, fc = W[:, escolha].sum(1), W[:, [i for i in escolha if nomes[i][1] == "c"]].sum(1)
        cp = np.clip(CW - fc, 0, np.maximum(1 - fx, 0))            # parte da capa em que ninguém mexeu
        W2 *= np.where(1 - fx > 1e-6, 1 - cp / np.maximum(1 - fx, 1e-6), 0)[:, None]
        W2[:, bi["Bip01 Spine2"]] += cp * (1 - .3 * CS)
        W2[:, bi["Bip01 Spine1"]] += cp * .3 * CS
    for i in escolha:
        W2[:, bi[M[nomes[i]]]] += W[:, i]
    o = np.argsort(-W2, 1)[:, :4]
    w4 = np.take_along_axis(W2, o, 1)
    o[w4 <= 1e-4] = -1
    w4[w4 <= 1e-4] = 0
    w4 /= np.maximum(w4.sum(1, keepdims=True), 1e-12)
    # ---- peças -> malhas do IGB (translúcidas por último)
    grupos: dict = {}
    for i in usa:
        grupos.setdefault(m.pecas[i].grupo(), []).append(i)
    ordem = sorted(grupos.items(), key=lambda x: x[1][0] if m.pecas[x[1][0]].alfa != "translucido" else 10 ** 6 + x[1][0])
    solto = np.zeros(0)
    for k, (_, ids) in enumerate(ordem):
        p = m.pecas[ids[0]]
        ff = faces[np.isin(fm, ids)]
        need(p.textura and os.path.isfile(p.textura), f"A peça \"{p.nome}\" está sem textura.")
        px = preparar(p, cache_tex)
        mt = ec.XMat("Body_mat" + (str(k) if k else ""))
        mt.shininess, mt.ambient = 12.8, (.588, .588, .588, 1.)
        mt.diffuse_tex = ec.XTex(os.path.splitext(os.path.basename(p.textura))[0], px, "dxt1" if p.alfa == "opaco" else "dxt5")
        u, inv = np.unique(ff, return_inverse=True)
        osso = "Bip01 " + p.osso
        if p.papel in ("rigida", "segment"):
            need(osso in bi, f"O molde não tem o osso {p.osso} pedido pela peça \"{p.nome}\".")
            jt = np.full((len(u), 4), -1, o.dtype)
            jt[:, 0] = bi[osso]
            wt = np.zeros((len(u), 4), np.float32)
            wt[:, 0] = 1
        else:
            jt, wt = o[pi[u]], w4[pi[u]].astype(np.float32)
            solto = np.r_[solto, wt.sum(1)]
        nome_m = p.segment if p.papel == "segment" and p.segment else "Body" + (str(k) if k else "")
        q = ec.XMesh(nome_m, mt, V[pi[u]], N[pi[u]], uv[u], inv.reshape(-1, 3), jt, wt)
        q.indexed = True
        if p.papel == "segment":
            need(p.segment, f"Dê um nome de segment para a peça \"{p.nome}\".")
            q.segment, q.segment_name = True, p.segment
        if p.dupla or p.papel == "capa":
            q.cull = "DISABLE"
        if p.alfa == "recorte":
            mt.alpha_test, mt.alpha_func, mt.alpha_ref = True, 6, .5
        elif p.alfa == "translucido":
            mt.blend, mt.transparent = 1, True
        skin.meshes.append(q)
        res.tris += len(ff)
    need(not len(solto) or solto.min() > .99, "Há pontos da malha sem peso em osso nenhum; não dá para converter assim.")
    segs = [q.segment_name for q in skin.meshes if getattr(q, "segment", False)]
    need(len(set(segs)) == len(segs), "Dois segments com o mesmo nome e texturas diferentes; dê nomes diferentes.")
    raiz(skin)
    res.dados = _gravar(ec, skin)
    res.partes = len(skin.meshes)
    res.log = m.log + log
    return res


def _gravar(ec, skin) -> bytes:
    import tempfile
    with tempfile.TemporaryDirectory(prefix="muaconv_") as tmp:
        f = os.path.join(tmp, skin.name + ".igb")
        ec.build_skin_file(f, skin, swap_rb=True)
        with open(f, "rb") as fh:
            return limpar_bolts(fh.read())


def limpar_bolts(dados: bytes) -> bytes:
    """O jogo só aceita o osso como ponto de efeito se a 4a coluna da matriz for exatamente 0,0,0,1."""
    from galeria.igb import Reader
    b = bytearray(dados)
    r = Reader(dados)
    s = r.shift
    k = next(iter(r.of_type("igSkeleton")))
    mm, n = r.ref(r.f(k, 5 + s)), r.f(k, 6 + s)
    M = np.frombuffer(dados, "<f4", 16 * n, mm.start).reshape(n, 4, 4).copy()
    need(np.abs(M[:, :, 3] - [0, 0, 0, 1]).max() < 1e-6, "O esqueleto gravado saiu com matriz inválida.")
    M[:, :, 3] = [0, 0, 0, 1]
    b[mm.start:mm.start + 64 * n] = M.tobytes()
    return bytes(b)
