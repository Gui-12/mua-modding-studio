"""FBX com esqueleto Biped (DC Unchained e DC Justice League): separa capa e armas, e põe cada arma na mão certa.

As armas desses jogos ficam soltas em repouso; a posição boa vem das animações (a pose em que a arma encosta na mão).
Personagens difíceis têm ajuste próprio em ajustes/*.json (o que descobrimos convertendo os dois jogos inteiros)."""
from __future__ import annotations

import json
import os
import re

import numpy as np

from . import dependencias as dep
from . import texturas as tx
from .modelo import Modelo, Peca, SemTemplate, need

N = {"Pelvis": "HIPS", "Spine": "SPINE1", "Spine1": "SPINE3", "Neck": "NECK", "Head": "HEAD"}
for _a, _A in (("L ", "LEFT"), ("R ", "RIGHT")):
    N.update({_a + x: _A + y for x, y in dict(Thigh="HIP", Calf="KNEE", Foot="ANKLE", Toe0="FOOT", Clavicle="CLAVICLE", UpperArm="SHOULDER",
                                              Forearm="ELBOW", Hand="WRIST").items()})
    for _i, _f in enumerate(("THUMB", "INDEX", "MIDDLE", "RING", "PINKY")):
        N.update({f"{_a}Finger{_i}": f"{_A}HAND{_f}1", f"{_a}Finger{_i}1": f"{_A}HAND{_f}2", f"{_a}Finger{_i}2": f"{_A}HAND{_f}3"})
HUMANO = {"Hips": "Pelvis", "Spine": "Spine", "Spine1": "Spine1", "Neck": "Neck", "Head": "Head"}
for _a, _A in (("L ", "Left"), ("R ", "Right")):
    HUMANO.update({_A + x: _a + y for x, y in dict(Shoulder="Clavicle", Arm="UpperArm", ForeArm="Forearm", Hand="Hand", UpLeg="Thigh", Leg="Calf",
                                                   Foot="Foot", ToeBase="Toe0").items()})
    for _i, _f in enumerate(("Thumb", "Index", "Middle", "Ring", "Pinky")):
        HUMANO.update({f"{_A}Hand{_f}{k}": f"{_a}Finger{_i}{k - 1 or ''}" for k in (1, 2, 3)})
FORA = re.compile(r"^(GameObject|UI_moto|ganggu|dc_hero_lvjianxia_002|Effect_Plan$|Plane00[23]$|Helmet$)")
COSTAS = {"SPINE3": "Spine2", "SPINE1": "Spine", "HIPS": "Pelvis", "LEFTHIP": "L Thigh", "RIGHTHIP": "R Thigh"}


def ajustes(jogo: str) -> dict:
    try:
        with open(os.path.join(dep.HERE, "ajustes", jogo + ".json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"tipos": {}, "ajustes": {}}


def nome_osso(b, modelo=""):
    """Nomes dos dois jogos no mesmo padrão "Bip001 ..."."""
    if b is None:
        return b
    if modelo == "h_MartianManhunter":
        b = {"Bone015": "Bip01 R Hand", "Bone015(mirrored)": "Bip01 L Hand"}.get(b, b)
    if b == "Base_Reference":
        return "Bip001"
    if b.startswith("Base_") and b[5:] in HUMANO:
        return "Bip001 " + HUMANO[b[5:]]
    return re.sub("^Bip01", "Bip001", b)


def limpa(b):
    return re.sub(r"^Bip00[12] ?", "", b)


def _v(m, p):
    return p @ m[:3, :3].T + m[:3, 3]


def _centrar(d, nome):
    """Alguns modelos vêm longe do centro (repouso e poses em lugares diferentes)."""
    O = d["ossos"]
    pv = next((i for i, b in enumerate(O) if b.endswith(("Pelvis", "Hips"))), None)
    P = np.vstack([m["P"] for m in d["malhas"]])
    c = ((P.min(0) + P.max(0))[:2] / 2 if pv is None or (abs(d["rep"][pv][0, 3]) > 20 and nome.startswith("m_jx"))
         else d["rep"][pv][:2, 3].copy())
    if np.abs(c).max() > 20:
        for m in d["malhas"]:
            m["P"] = np.asarray(m["P"], float)
            m["P"][:, :2] -= c
        d["rep"][:, :2, 3] -= c
    A = d["amostras"]
    a = next((a for a in A if a.lower() == "idle"), next(iter(A), None))
    if a and pv is not None:
        q = A[a][0][pv][:2, 3] - d["rep"][pv][:2, 3]
        if np.abs(q).max() > 40:
            for x in A.values():
                x[..., :2, 3] -= q


def ler_bip(d: dict, arq: str, jogo: str) -> Modelo:
    nome = os.path.splitext(os.path.basename(arq))[0].replace(" ", "_")
    TB = ajustes(jogo)
    aj = TB["ajustes"].get(nome, {})
    if d.get("nomes_arma"):
        aj = dict(aj, nome={**d["nomes_arma"], **aj.get("nome", {})})
    m = Modelo(nome, arq)
    m.tipo = TB["tipos"].get(nome) or ("M" if nome in TB["ajustes"] else None)
    log = m.log
    if nome in TB["ajustes"]:
        log.append("usando o ajuste que já fizemos para este modelo")
    O = [nome_osso(b, nome) for b in d["ossos"]]
    pai = [nome_osso(b, nome) for b in d["pai"]]
    d = dict(d, ossos=O, pai=pai, rep=np.array(d["rep"], float))
    ML = [q for q in d["malhas"] if not FORA.match(q["n"])]
    com = [q for q in ML if any(t and t[1] for t in q["tx"])]
    d["malhas"] = ML = com or ML
    need(ML, "O FBX não tem malha com textura.", SemTemplate)
    for q in ML:
        q["w"] = [[(nome_osso(b, nome), v) for b, v in g] for g in q["w"]]
    if jogo == "liga":
        _centrar(d, nome)
    rep = d["rep"]
    ix = {b: i for i, b in enumerate(O)}
    K = {b: N[limpa(b)] for b in O if b.startswith("Bip00") and limpa(b) in N}

    def cad(b):
        L = []
        while b:
            L.append(b)
            b = pai[ix[b]]
        return L
    if aj.get("deitado"):                    # repouso deitado de costas: levanta (x,y,z) -> (x,z,-y)
        G = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1.]])
        for b in O:
            q = next((x for x in cad(b) if limpa(x) == "Pelvis"), None)
            if q and rep[ix[b]][2, 3] < 60:
                rep[ix[b]] = G @ rep[ix[b]]
        for q in ML:
            q["P"] = np.asarray(q["P"], float) @ G[:3, :3].T
    if aj.get("sobe"):
        rep[:, 2, 3] += aj["sobe"]
        for q in ML:
            q["P"] = np.asarray(q["P"], float) + [0, 0, aj["sobe"]]
    sint = {}

    def g_(b):
        return rep[ix["Bip001 " + b]][:3, 3]
    for s, A in (("L ", "LEFT"), ("R ", "RIGHT")):
        if "Bip001 " + s + "Hand" not in ix and "Bip001 " + s + "Forearm" in ix and "Bip001 " + s + "UpperArm" in ix:
            sint[A + "WRIST"] = g_(s + "Forearm") + (g_(s + "Forearm") - g_(s + "UpperArm")) * .95
            log.append("mão calculada (o modelo não tem o osso): " + s)
        if "Bip001 " + s + "Thigh" not in ix and "Bip001 Pelvis" in ix and "Bip001 Head" in ix:
            p, h = g_("Pelvis"), (1 if A == "LEFT" else -1) * .055 * g_("Head")[2]
            sint.update({A + "HIP": p + [h, 0, -.02 * p[2]], A + "KNEE": p * [1, 1, .53] + [h, -2, 0],
                         A + "ANKLE": p * [1, 1, .09] + [h, 3, 0], A + "FOOT": p * [1, 1, .02] + [h, -10, 0]})
            log.append("perna calculada (o modelo não tem os ossos): " + s)
    for s, pt in aj.get("mao", {}).items():
        sint[s] = np.array(pt, float)
    J = {v: rep[ix[b]][:3, 3] for b, v in K.items()}
    J.update(sint)
    falta = [x for x in ("HIPS", "SPINE1", "SPINE3", "NECK", "HEAD", "LEFTWRIST", "RIGHTWRIST", "LEFTANKLE", "LEFTSHOULDER", "RIGHTSHOULDER",
                         "LEFTCLAVICLE", "RIGHTCLAVICLE", "LEFTELBOW", "RIGHTELBOW") if x not in J]
    need(not falta, "O esqueleto deste FBX não é de uma pessoa completa. Faltam: " + ", ".join(falta) + ".", SemTemplate)
    J["SPINE2"] = (J["SPINE1"] + J["SPINE3"]) / 2
    H = J["HEAD"][2]

    def anc(b):
        while b and b not in K:
            b = pai[ix[b]]
        return b
    SE = {k.upper(): v for k, v in d["amostras"].items()}
    Q = [(a, k, x) for a in sorted(SE, key=lambda a: (not a.startswith("IDLE002"), not a.startswith("IDLE"), a)) for k, x in enumerate(SE[a])]
    Q = Q or [("REPOUSO", 0, rep)]
    P = np.vstack([q["P"] for q in ML]).astype(float)
    w = [x for q in ML for x in q["w"]]
    dom = [max(x, key=lambda g: g[1])[0] if x else None for x in w]
    nb: dict = {}
    for b in dom:
        nb[b] = nb.get(b, 0) + 1
    filhos = {r: [] for r in O}
    for b in O:
        for q in cad(b):
            filhos[q].append(b)

    def casa(chave, b):
        return any(re.fullmatch(p, b) for p in aj.get(chave, []))
    tira = {b for b in O if casa("tira", b)}
    # ---- capa: cadeias presas ao tronco que descem por trás das costas
    capa = set()
    if "capa" in aj:
        capa = {b for b in O if casa("capa", b)}
    else:
        onde = ("SPINE3", "LEFTCLAVICLE", "RIGHTCLAVICLE") if jogo == "liga" else ("SPINE3",)
        for r in O:
            p = pai[ix[r]]
            if not p or r in K or anc(r) != anc(p) or K.get(anc(p) if jogo == "liga" else p) not in onde or re.search(r"[Ww]ing|Xtra|arm", r):
                continue
            t = set(filhos[r])
            v = P[[i for i, b in enumerate(dom) if b in t]]
            if len(v) <= (20 if jogo == "liga" else 40) or len(t) < (3 if jogo == "liga" else 4):
                continue
            if ((jogo != "liga" or np.abs(v[:, 0]).max() < .5 * H) and v[:, 2].min() < .62 * H and v[:, 1].mean() > J["SPINE3"][1] + .02 * H
                    and np.percentile(v[:, 1], 10) > J["SPINE3"][1] - .03 * H):
                capa |= t
    # ---- armas: ossos sob a mão ou soltos do corpo
    AR, n0 = [], 0
    for q in ML:
        for f in q["F"]:
            a, b, c = (q["W"][x][0] + n0 for x in f[:3])
            AR += [(a, b), (b, c), (c, a)]
        n0 += len(q["P"])
    AR = np.array(AR)
    fixo, gruda, corpo = aj.get("fixo", {}), aj.get("gruda", {}), set(aj.get("corpo", []))
    fx: dict = {}
    if aj.get("peca"):                       # arma fundida na mão: pedaços soltos da malha presos só na mão
        ch: dict = {}
        rv = np.array([ch.setdefault(tuple(np.round(x, 2)), len(ch)) for x in P])
        pr = list(range(len(ch)))

        def ac(x):
            while pr[x] != x:
                pr[x] = pr[pr[x]]
                x = pr[x]
            return x
        for a, b in AR:
            pr[ac(rv[a])] = ac(rv[b])
        co = np.array([ac(x) for x in rv])
        for c in set(co):
            vi = np.where(co == c)[0]
            s = [K.get(anc(dom[i])) or "" for i in vi]
            l_ = [x for x in ("LEFT", "RIGHT") if np.mean([y.startswith((x + "WRIST", x + "HAND")) for y in s]) > .95]
            if l_ and np.ptp(P[vi], axis=0).max() / H > aj["peca"]:
                fx.setdefault(l_[0] + "WRIST", []).extend(vi.tolist())
    arma: dict = {}
    for r in O:
        if r in K or r in capa or r in tira or r in gruda or r in fixo or set(cad(r)) & corpo:
            continue
        p, a, forcada = pai[ix[r]], anc(r), r in aj.get("arma", [])
        solto = a is None or p in ("Bip001", "Bip002") or limpa(p or "").startswith("Prop")
        if limpa(r).startswith(("Prop", "Footsteps")) or r in ("Bip001", "Bip002", "Movement", nome, "jiaodidian01") or p is None:
            if not limpa(r).startswith("Prop") or not nb.get(r):
                continue
        elif not (solto or K.get(p) in ("LEFTWRIST", "RIGHTWRIST")) and not forcada:
            continue
        t = [b for b in filhos[r] if b not in K and b not in tira]
        if sum(nb.get(b, 0) for b in t) >= 60 or forcada:
            arma[r] = t
    for r in list(arma):                     # só a raiz de cada cadeia
        if any(r != q and r in arma[q] for q in arma):
            del arma[r]
    novo, mat, nomes = P.copy(), np.zeros(len(P), int), []       # nomes: [(osso, onde fica)]
    hand = {s: next(b for b in K if K[b] == s) for s in ("LEFTWRIST", "RIGHTWRIST") if s not in sint}
    pega = {s: J.get(s[:-5] + "HANDMIDDLE1", J.get(s[:-5] + "HANDINDEX1", J[s])) * .7 + J[s] * .3 for s in hand}
    fr = np.linspace(0, 1, 9)[None, :, None]
    for r, t in arma.items():
        vi = np.array([i for i, b in enumerate(dom) if b in t])
        if not len(vi):
            continue
        melhor, pos = None, np.full(len(P), -1)
        pos[vi] = range(len(vi))
        ar = pos[AR]
        ar = ar[(ar >= 0).all(1)]
        for a, k, x in Q if len(ar) else []:
            q = np.zeros((len(vi), 3))
            for b in set(dom[i] for i in vi):
                s = np.array([dom[i] == b for i in vi])
                q[s] = _v(x[ix[b]] @ np.linalg.inv(rep[ix[b]]), P[vi[s]])
            if np.ptp(q, axis=0).max() < .25 * np.ptp(P[vi], axis=0).max():
                continue                     # escondida nesta pose
            for s, hb in hand.items():
                z = _v(rep[ix[hb]] @ np.linalg.inv(x[ix[hb]]), q)
                di = np.linalg.norm((z[ar[:, 0]][:, None] * (1 - fr) + z[ar[:, 1]][:, None] * fr).reshape(-1, 3) - pega[s], axis=1).min() / H
                c = di + (0 if a.startswith("IDLE") else .02) + (0 if K.get(anc(r), s) == s else .03) + (
                    .015 if s == "LEFTWRIST" and K.get(anc(r)) != s else 0)
                if melhor is None or c < melhor[0] - 1e-3:
                    melhor = (c, di, s, a, z)
        if melhor is None:
            continue
        _, di, s, a, z = melhor
        novo[vi], mat[vi] = z, 2 + len(nomes)
        nomes.append((r, s))
        for i in vi:
            w[i] = [(hand[s], 1.)]
        log.append(f"arma {r}: mão {'esquerda' if s[0] == 'L' else 'direita'} (a {di * 100:.0f}% da altura, pose {a})")
    for s, vi in fx.items():
        mat[vi] = 2 + len(nomes)
        nomes.append(("arma", s))
        for i in vi:
            w[i] = [(hand[s], 1.)]
    for r, (osso, bn) in fixo.items():       # peça presa como está
        if r not in filhos:
            continue
        t = set(filhos[r])
        vi = [i for i, b in enumerate(dom) if b in t]
        mat[vi] = 2 + len(nomes)
        nomes.append((r, bn))
        for i in vi:
            w[i] = [(osso, 1.)]
        tira -= t
    R0 = next((x for a, k, x in Q if a.startswith("IDLE")), Q[0][2])
    da_arma = {b for t in arma.values() for b in t}
    for b in O:                              # acessório longe do corpo em repouso: usa o lugar da pose parada
        a = anc(b)
        if b in K or not a or not nb.get(b) or b in da_arma or b in capa or b in tira or set(fixo) & set(cad(b)):
            continue
        gr = gruda.get(b)
        a = gr or a
        X = rep[ix[a]] @ np.linalg.inv(R0[ix[a]]) @ R0[ix[b]] @ np.linalg.inv(rep[ix[b]])
        vi = [i for i, q in enumerate(dom) if q == b]
        z = _v(X, P[vi])
        dl = np.linalg.norm(z.mean(0) - P[vi].mean(0)) / H
        if (re.search("_Back$|^W_|^Weapon2$|^Leg_Gun$|Quiver", b) or gr or b in aj.get("costas", [])) and K[a] in COSTAS and len(vi) >= 60:
            if dl > .05:
                novo[vi] = z
            mat[vi] = 2 + len(nomes)
            nomes.append((b, COSTAS[K[a]]))
            for i in vi:
                w[i] = [(a, 1.)]
            log.append(f"{b}: presa em {COSTAS[K[a]]}")
        elif dl > .22 and pai[ix[b]] in K and not any(pai[ix[q]] == b for q in O):
            novo[vi] = z
            log.append(f"acessório {b} trazido para perto do corpo")
    # ---- montar
    m.juntas, m.J = list(J), np.array(list(J.values()))
    ni = {n: i for i, n in enumerate(m.juntas)}
    W, cw = [], np.zeros(len(P))
    num = {b: i for i, b in enumerate([*O, ""])}            # "" = ponto sem peso no arquivo
    for i, x in enumerate(w):
        t = sum(q for _, q in x) or 1
        if not x:
            W.append((1., i, num[""]))
        for b, q in x:
            if b in capa:
                cw[i] += q / t
            W.append((q / t, i, num[b]))
    cw[mat > 1] = 0
    TX: list = []
    TI = {}
    for q in ML:
        for i, t in enumerate(q["tx"] or [None]):
            y = t[1][0] if t and t[1] else (TX[0] if TX else None)
            if y not in TX:
                TX.append(y)
            TI[(q["n"], i)] = TX.index(y)
    pi, uv, F, fm, nv, nw, CT = [], [], [], [], 0, 0, {}
    for q in ML:
        pi += [a + nv for a, _, _ in q["W"]]
        uv += [(u, v) for _, u, v in q["W"]]
        for a, b, c, mt in q["F"]:
            vv = [q["W"][x][0] + nv for x in (a, b, c)]
            if any(dom[x] in tira for x in vv):
                continue
            k = int(mat[vv].max())
            if k < 2 and cw[vv].max() > .5:
                k = 1
            mt = TI.get((q["n"], mt), 0)
            F.append((a + nw, b + nw, c + nw))
            fm.append(k if not (mt and k == 0) else 1 + len(nomes) + mt)
            CT.setdefault(k, {}).setdefault(mt, []).append(1)
        nv += len(q["P"])
        nw += len(q["W"])
    m.P, m.pi, m.uv, m.F, m.fm, m.cw = novo, pi, uv, F, fm, cw
    m.fora_chao = (mat > 1) | (cw > .3) | np.array([b in tira for b in dom])
    imgs = tx.imagens([os.path.dirname(os.path.abspath(arq))])
    por = {os.path.basename(f).lower(): f for f in imgs}
    arqs = [por.get((y or "").lower()) for y in TX]
    if jogo == "unchained":
        arqs = [_desvirar(a, d["malhas"], y, por, log) for a, y in zip(arqs, TX)]

    def tex_de(k):
        return arqs[max(CT.get(k, {0: [1]}).items(), key=lambda x: len(x[1]))[0]]
    m.pecas = [Peca("Corpo", textura=arqs[0]), Peca("Capa", papel="capa", dupla=True, textura=tex_de(1))]
    segs: list = []
    for i, (r, s) in enumerate(nomes):
        a = aj.get("nome", {}).get(r) or re.sub("[^A-Za-z0-9]+", "_", limpa(r)).strip("_").lower() or "arma"
        if r not in aj.get("nome", {}):
            a = re.sub(r"^(bone|dummy|prop)_?\d*(_mirrored)?$", "arma", a) + ("_" + s[0].lower() if "WRIST" in s else "")
        while a in segs:
            a += "2"
        segs.append(a)
        m.pecas.append(Peca(f"Arma: {a}" if "WRIST" in s or r in fixo else f"Preso: {r}", papel="segment" if "WRIST" in s or r in fixo else "corpo",
                            osso=s[0] + " Hand" if "WRIST" in s else s, segment=a, textura=tex_de(i + 2), arma="WRIST" in s or r in fixo))
    m.pecas += [Peca(f"Corpo ({os.path.basename(TX[i] or '') or i})", textura=arqs[i]) for i in range(1, len(TX))]
    m.fechar()
    m.pesos_ossos(num, [num.get(pai[ix[b]], -1) if b else -1 for b in num], [ni[K[anc(b)] if anc(b) else "HIPS"] if b else ni["SPINE3"] for b in num], W)
    m.ossos_capa = capa
    for k, p in enumerate(m.pecas):
        p.candidatas = [x for x in dict.fromkeys([p.textura, *arqs]) if x]
        if not p.textura and p.tris:
            rank = tx.ordenar(m, k, tx.abrir_cores(imgs), p.nome)
            p.candidatas = [f for _, f in rank]
            p.textura = p.candidatas[0] if rank else None
    m.materiais = [p.nome for p in m.pecas]
    m.imagens = imgs
    return m


def _desvirar(arq, malhas, nome, por, log):
    """No Unchained algumas texturas de cor vêm de cabeça para baixo: o mapa normal do mesmo material diz qual lado é o certo."""
    if not arq:
        return arq
    nf = next((por.get(y[1].lower()) for q in malhas for t in q["tx"] if t and len(t[1]) > 1 and t[1][0] == nome for y in [t[1]]), None)
    if not nf:
        return arq
    from PIL import Image
    im = Image.open(arq).convert("RGB")

    def g(x):
        return np.hypot(*np.gradient(np.asarray(x.convert("L").resize((256, 256)), float)))
    A, B = g(im), g(Image.open(nf).convert("RGB"))
    c0, c1 = np.corrcoef(A.ravel(), B.ravel())[0, 1], np.corrcoef(A[::-1].ravel(), B.ravel())[0, 1]
    if not c1 > c0 + .08:
        return arq
    f = os.path.join(dep.pasta_temp(), os.path.splitext(os.path.basename(arq))[0] + "_desvirada.png")
    im.transpose(Image.FLIP_TOP_BOTTOM).save(f)
    log.append(f"textura {os.path.basename(arq)} estava de cabeça para baixo; corrigida")
    return f
