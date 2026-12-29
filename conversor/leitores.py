"""Leitores: PSK (umodel), XPS/XNALara e FBX (pelo Blender) -> Modelo. Sem tkinter."""
from __future__ import annotations

import glob
import os
import re
import struct

import numpy as np

from . import texturas as tx
from .modelo import ErroConversao, Modelo, Peca, SemTemplate, need

DEDOS = ("THUMB", "INDEX", "MIDDLE", "RING", "PINKY")


# ================================================================== PSK
def _psk_blocos(p):
    with open(p, "rb") as f:
        d = f.read()
    o, c = 0, {}
    while o + 32 <= len(d):
        n = d[o:o + 20].split(b"\0")[0].decode("latin1")
        _, s, k = struct.unpack_from("<iii", d, o + 20)
        o += 32
        if s < 0 or k < 0 or o + s * k > len(d):
            break
        c[n] = (s, k, d[o:o + s * k])
        o += s * k
    return c


def _txt(b):
    return b.split(b"\0")[0].decode("latin1").strip()


def psk_malha(p, c=None) -> dict:
    """Só a malha de um PSK/PSKX (arma e peça parada não têm esqueleto)."""
    c = c or _psk_blocos(p)
    need("PNTS0000" in c and "VTXW0000" in c, f"{os.path.basename(p)} não é um PSK.")
    a = c["PNTS0000"]
    r = dict(P=np.frombuffer(a[2], "<f4").reshape(-1, a[0] // 4)[:, :3].astype(float))
    a = c["VTXW0000"]
    w = [struct.unpack_from("<Iff", a[2], i * a[0]) for i in range(a[1])]
    r["pi"] = np.array([x[0] if a[1] > 65536 else x[0] & 0xffff for x in w], int)
    r["uv"] = np.array([x[1:] for x in w], float).reshape(-1, 2)
    a, fm = (c["FACE0000"], "<HHHB") if "FACE0000" in c else (c["FACE3200"], "<IIIB")
    F = np.array([struct.unpack_from(fm, a[2], i * a[0]) for i in range(a[1])], int).reshape(-1, 4)
    r["F"], r["fm"] = F[:, :3], F[:, 3]
    a = c.get("MATT0000", (0, 0, b""))
    r["mats"] = [_txt(a[2][i * a[0]:i * a[0] + 64]) for i in range(a[1])]
    return r


def psk_cru(p, sem=False) -> dict:
    """sem: aceita arquivo sem esqueleto (cria um osso só)."""
    c = _psk_blocos(p)
    if sem and not ("REFSKELT" in c or "REFSKEL0" in c):
        return dict(psk_malha(p, c), ossos=[("ROOT", 0)], w=[], T=np.zeros((1, 3)))
    need("REFSKELT" in c or "REFSKEL0" in c, f"{os.path.basename(p)} não é um PSK com esqueleto.")
    r = psk_malha(p, c)
    a = c.get("REFSKELT") or c["REFSKEL0"]
    r["ossos"] = []
    for i in range(a[1]):
        x = a[2][i * a[0]:(i + 1) * a[0]]
        f = struct.unpack_from("<Iii7f", x, 64)
        r["ossos"].append((_txt(x[:64]).upper(), max(0, f[2]), f[3:7], f[7:10]))
    a = c.get("RAWWEIGHTS") or c.get("RAWW0000") or (0, 0, b"")
    r["w"] = [struct.unpack_from("<fii", a[2], i * a[0]) for i in range(a[1])]
    R, T = [], []
    for i, (_n, pa, q, t) in enumerate(r["ossos"]):
        x, y, z, w_ = np.array(q) * ([1, 1, 1, 1] if i == 0 else [-1, -1, -1, 1])
        m = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w_), 2 * (x * z + y * w_)],
                      [2 * (x * y + z * w_), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w_)],
                      [2 * (x * z - y * w_), 2 * (y * z + x * w_), 1 - 2 * (x * x + y * y)]])
        R.append(m if i == 0 else R[pa] @ m)
        T.append(np.array(t, float) if i == 0 else R[pa] @ np.array(t) + T[pa])
    r["T"] = np.array(T)
    return r


def _pastas_perto(arquivo):
    """Pasta do modelo e as vizinhas que o umodel cria (Texture2D, MaterialInstanceConstant...)."""
    d = os.path.dirname(os.path.abspath(arquivo))
    out = [d] + [x for x in glob.glob(os.path.join(glob.escape(d), "*")) if os.path.isdir(x)][:12]
    if re.match(r"skeletalmesh", os.path.basename(d), re.I):
        out += [x for x in glob.glob(os.path.join(glob.escape(os.path.dirname(d)), "*")) if os.path.isdir(x) and x != d][:12]
    return out


def _corpo_inteiro(arq: str) -> bool:
    c = psk_cru(arq)
    n = {b[0] for b in c["ossos"]}
    z = c["P"][:, 2]
    return bool({"HEAD", "LEFTANKLE", "LEFTWRIST"} <= n and len(c["F"]) > 2300 and z.max() - z.min() > 85)


def _juntar_psk(m: Modelo, arq: str) -> list[int]:
    """Soma a malha de outro PSK (capa, pano, arma) e devolve os números das peças novas."""
    c = psk_cru(arq)
    nc = [b[0] for b in c["ossos"]]
    P = c["P"].copy()
    if nc[0] != "ROOT":                     # peça presa num osso (asa, mochila): vai rígida para o lugar dele
        need(nc[0] in m.juntas, f"{os.path.basename(arq)}: o osso {nc[0]} não existe no corpo.")
        k = m.juntas.index(nc[0])
        P = P - c["T"][0] + m.J[k]
        mapa = [k] * len(nc)
    else:
        mapa = []
        for i in range(len(nc)):
            while nc[i] not in m.juntas and c["ossos"][i][1] != i:
                i = c["ossos"][i][1]
            mapa.append(m.juntas.index(nc[i]) if nc[i] in m.juntas else 0)
    n0, w0, k0 = len(m.P), len(m.pi), len(m.pecas)
    W = np.zeros((len(P), len(m.juntas)))
    for w, i, b in c["w"]:
        W[i, mapa[int(b)]] += w
    num = {n: i for i, n in enumerate(m.ossos)}
    rig = nc[0] != "ROOT"
    novos = []
    for i, n in enumerate(nc):              # ossos que só existem nesta peça (os da capa, por exemplo)
        n = nc[0] if rig else n
        if n not in num:
            num[n] = len(m.ossos)
            m.ossos.append(n)
            m.ossos_pai.append(num.get(nc[c["ossos"][i][1]], 0))
            m.casa.append(mapa[i])
        novos.append(num[n])
    m.PO = np.vstack([m.PO, [(w, n0 + i, novos[int(b)]) for w, i, b in c["w"]]])
    base = re.sub(r"_SKMESH$", "", os.path.splitext(os.path.basename(arq))[0], flags=re.I)
    mats = sorted(set(c["fm"].tolist()))
    for q in mats:
        nm = c["mats"][q] if q < len(c["mats"]) else ""
        m.pecas.append(Peca(base + (f" [{nm}]" if len(mats) > 1 else ""), dupla=True))
        m.materiais.append(nm)
    m.P, m.W = np.vstack([m.P, P]), np.vstack([m.W, W])
    m.pi, m.uv = np.r_[m.pi, c["pi"] + n0], np.vstack([m.uv, c["uv"]])
    m.F = np.vstack([m.F, c["F"] + w0])
    m.fm = np.r_[m.fm, k0 + np.searchsorted(mats, c["fm"])]
    m.cw = np.r_[m.cw, np.zeros(len(P))]
    m.fora_chao = np.r_[m.fora_chao, np.ones(len(P), bool)]
    m.fechar()
    return list(range(k0, len(m.pecas)))


def ler_psk(arq: str, temp: str) -> Modelo:
    r = psk_cru(arq, True)
    m = Modelo(re.sub(r"_SKMESH$", "", os.path.splitext(os.path.basename(arq))[0], flags=re.I), arq)
    m.juntas, m.pais, m.J = [b[0] for b in r["ossos"]], [b[1] for b in r["ossos"]], r["T"]
    m.P, m.pi, m.uv, m.F = r["P"], r["pi"], r["uv"], r["F"]
    m.pesos_ossos(m.juntas, m.pais, range(len(m.juntas)), r["w"])
    mats = sorted(set(r["fm"].tolist()))
    m.fm = np.searchsorted(mats, r["fm"])
    m.materiais = [r["mats"][k] if k < len(r["mats"]) else f"material {k}" for k in mats]
    m.pecas = [Peca(x) for x in m.materiais]
    m.fechar()
    for p, x in zip(m.pecas, m.materiais):   # casca de aura/brilho em volta do corpo não é roupa
        if p.tris == 2496 or "AURA" in x.upper() or x.upper().endswith("_FX"):
            p.usar = False
            m.log.append(f"{x}: brilho em volta do corpo, desligado")
    d, base = os.path.dirname(os.path.abspath(arq)), m.nome.upper()
    vizinhos = [f for f in sorted(glob.glob(os.path.join(glob.escape(d), "*.psk"))) if os.path.normcase(f) != os.path.normcase(os.path.abspath(arq))]
    if len(vizinhos) <= 12 or any(os.path.basename(f).upper().startswith(base + "_") for f in vizinhos):
        for f in vizinhos:
            n = os.path.basename(f).upper()
            meu = n.startswith(base + "_")
            if not meu and (len(vizinhos) > 12 or not re.search(r"CAPE|CLOTH|EQPBCK|EQPSHR|ACC\d|SKIRT|HAIR|WING", n)):
                continue
            if re.search(r"HOLO|GHOST|STATUE|ILLUS", n) and not re.search(r"HOLO|GHOST|STATUE|ILLUS", base):
                continue
            if _corpo_inteiro(f):            # outra versão do personagem, não uma peça
                m.log.append(f"{os.path.basename(f)} é outra versão do corpo: abra separado")
                continue
            try:
                novas = _juntar_psk(m, f)
            except ErroConversao as e:
                m.log.append(f"{os.path.basename(f)} ficou de fora: {e}")
                continue
            # CORPO_CAPE é deste corpo; CORPO_VARIANTE_CAPE é de outra versão: entra desligada
            certa = not meu or re.match(r"(BATMAN_REBIRTH_)?(CAPE|CLOTH|SWORD|HAIR|LOIN|SKIRT|WING|HELMET|MASK|HOOD|WEAPON|STAFF|SHIELD)", n[len(base) + 1:])
            for i in novas:
                m.pecas[i].usar = bool(certa)
            m.log.append(f"peça separada: {os.path.basename(f)} ({sum(m.pecas[i].tris for i in novas)} triângulos)" + ("" if certa else ", desligada"))
    imgs = tx.imagens(_pastas_perto(arq))
    MT = tx.materiais_umodel(_pastas_perto(arq))
    cores = None
    for k, p in enumerate(m.pecas):
        nome = MT.get(m.materiais[k].upper())
        certa = tx.por_nome(imgs, nome) if nome else None
        if cores is None:
            cores = tx.abrir_cores(imgs)
        rank = tx.ordenar(m, k, cores, m.materiais[k] + " " + p.nome)
        p.candidatas = ([certa] if certa else []) + [f for _, f in rank if f != certa]
        if p.candidatas:
            p.textura = p.candidatas[0]
            if not certa and len(rank) > 1 and rank[1][0] - rank[0][0] < .08:
                m.log.append(f"{p.nome}: duas texturas parecem servir, confira ({os.path.basename(rank[0][1])} ou {os.path.basename(rank[1][1])})")
        if p.dupla and p.textura:
            q = tx.mascara_de(p.textura, imgs)
            if q:
                p.mascara = tx.mascara_cinza(q, temp)
    m.imagens = imgs
    return m


# ================================================================== XPS
XPS = {"root hips 2": "HIPS", "root hips": "HIPS", "spine lower": "SPINE1", "spine middle": "SPINE2", "spine upper": "SPINE3",
       "spine 1": "SPINE1", "spine 2": "SPINE2", "spine 3": "SPINE3", "head neck lower": "NECK", "head neck upper": "HEAD"}
for _s in ("left", "right"):
    _A = _s.upper()
    XPS.update({f"arm {_s} shoulder 1": _A + "CLAVICLE", f"arm {_s} shoulder 2": _A + "SHOULDER", f"arm {_s} elbow": _A + "ELBOW",
                f"arm {_s} wrist": _A + "WRIST", f"leg {_s} thigh": _A + "HIP", f"leg {_s} knee": _A + "KNEE",
                f"leg {_s} ankle": _A + "ANKLE", f"leg {_s} toe": _A + "FOOT", f"leg {_s} toes": _A + "FOOT", f"leg {_s} toes x": _A + "FOOT"})
    for _i, _d in enumerate(DEDOS, 1):
        for _q, _l in zip("123", "abc"):
            XPS[f"arm {_s} finger {_i} {_q}"] = XPS[f"arm {_s} finger {_i}{_l}"] = _A + "HAND" + _d + _q


def xps_cru(f):
    return _xps_texto(f) if f.lower().endswith(".ascii") else _xps_bin(f)


def _xps_bin(f):
    with open(f, "rb") as fh:
        d = fh.read()
    er = []
    for tang in (0, 1):                     # versões antigas guardam tangentes; só vale a leitura que fecha no fim do arquivo
        try:
            o = 0

            def u(k):
                nonlocal o
                v = struct.unpack_from("<" + k, d, o)
                o += struct.calcsize("<" + k)
                return v if len(v) > 1 else v[0]

            def st():
                nonlocal o
                n = u("B")
                if n >= 128:
                    n = n % 128 + u("B") * 128
                s = d[o:o + n]
                if len(s) != n:
                    raise ValueError("texto cortado")
                o += n
                return s.decode("utf-8", "replace")
            var = False
            if u("I") == 323232:
                a, _b = u("HH")
                st()
                k = u("I")
                st(), st(), st()
                o += 4 * k
                var = a >= 3
            else:
                o = 0
            B = []
            for _ in range(u("I")):
                n = st()
                p = u("h")
                B.append((n, p, u("3f")))
            M = []
            for _ in range(u("I")):
                n = st()
                L = u("I")
                T = []
                for _ in range(u("I")):
                    T.append(st())
                    u("I")
                V = []
                for _ in range(u("I")):
                    p = u("3f")
                    o += 16
                    uv = [u("2f") for _ in range(L)]
                    if tang:
                        o += 16 * L
                    k = (u("H") if var else 4) if B else 0
                    V.append((list(p), list(uv[0]) if uv else [0, 0], [u("h") for _ in range(k)], [u("f") for _ in range(k)]))
                F = [u("3I") for _ in range(u("I"))]
                if F and max(map(max, F)) >= len(V):
                    raise ValueError("índice fora da malha")
                M.append(dict(nome=n, tex=T, v=V, f=F))
            if not M or len(d) - o >= 4096:
                raise ValueError(f"sobraram {len(d) - o} bytes")
            return B, M
        except (struct.error, ValueError, IndexError) as e:
            er.append(str(e))
    raise ErroConversao(f"Não consegui ler {os.path.basename(f)} como XPS ({'; '.join(er)}).")


def _xps_texto(f):
    with open(f, encoding="utf-8-sig", errors="replace") as fh:
        L = [x.split("#")[0].strip() for x in fh]
    i = 0

    def nx():
        nonlocal i
        v = L[i]
        i += 1
        return v
    try:
        B = []
        for _ in range(int(nx())):
            n = nx()
            p = int(nx())
            B.append((n, p, tuple(float(x) for x in nx().split()[:3])))
        M = []
        for _ in range(int(nx())):
            n = nx()
            nuv = int(nx())
            T = []
            for _ in range(int(nx())):
                T.append(nx())
                nx()
            V = []
            for _ in range(int(nx())):
                p = [float(x) for x in nx().split()]
                nx(), nx()
                uv = [[float(x) for x in nx().split()] for _ in range(nuv)]
                b = [int(x) for x in nx().split()] if B else []
                w = [float(x) for x in nx().split()] if B else []
                V.append((p[:3], uv[0][:2] if uv else [0, 0], b, w))
            M.append(dict(nome=n, tex=T, v=V, f=[tuple(int(x) for x in nx().split()[:3]) for _ in range(int(nx()))]))
        return B, M
    except (ValueError, IndexError) as e:
        raise ErroConversao(f"Não consegui ler {os.path.basename(f)} como XPS em texto (linha {i}: {e}).") from None


def xps_ligada(n):
    """"5_-mão 0_..." = opcional desligada pelo autor."""
    return not re.match(r"\d+_-", n)


def ler_xps(arq: str, temp: str = "", cru: bool = False, lido=None) -> Modelo:
    """cru: sem procurar nomes conhecidos; os ossos ficam como vieram, para quem usa ligar. lido: o que xps_cru já devolveu."""
    B, M = lido or xps_cru(arq)
    need(B or cru, "Este XPS não tem esqueleto.", SemTemplate)
    m = Modelo(os.path.basename(os.path.dirname(os.path.abspath(arq))) or "xps", arq)
    R = lambda p: (p[0] * 100., -p[2] * 100., p[1] * 100.)  # noqa: E731  Y para cima, frente +Z -> Z para cima, frente -Y
    J = {XPS[n.lower()]: R(p) for n, _, p in B if n.lower() in XPS} if not cru else {"HIPS": (0., 0., 0.)}
    ordem = DEDOS[1:]
    for A in ("LEFT", "RIGHT"):             # mão com menos dedos: os que faltam copiam o vizinho
        tem = [d for d in ordem if A + "HAND" + d + "1" in J]
        for d in ordem:
            if tem and d not in tem:
                v = min((x for x in tem if x != "INDEX" or len(tem) == 1), key=lambda x: abs(ordem.index(x) - ordem.index(d)))
                for q in "123":
                    if A + "HAND" + v + q in J:
                        J[A + "HAND" + d + q] = J[A + "HAND" + v + q]
    if "SPINE2" not in J and "SPINE1" in J and "SPINE3" in J:
        J["SPINE2"] = tuple((a + b) / 2 for a, b in zip(J["SPINE1"], J["SPINE3"]))
    falta = {v for k, v in XPS.items() if "finger" not in k} - set(J)
    need(cru or not falta - {"LEFTFOOT", "RIGHTFOOT"}, "Os ossos deste XPS têm nomes que eu não conheço. Não achei: " + ", ".join(sorted(falta)[:8]) + ".",
         SemTemplate)
    m.juntas, m.J = list(J), np.array(list(J.values()))
    ix = {n: i for i, n in enumerate(m.juntas)}
    alvo = []
    for i in range(len(B)):                 # osso extra (arma, enfeite): segue o ancestral conhecido
        q = i
        while q >= 0 and B[q][0].lower() not in XPS:
            q = B[q][1]
        alvo.append(ix[XPS[B[q][0].lower()]] if q >= 0 and not cru else ix["HIPS"])
    P, uv, F, fm, w = [], [], [], [], []
    d = os.path.dirname(os.path.abspath(arq))
    imgs = tx.imagens([d])
    por = {os.path.basename(f).lower(): f for f in imgs}
    for k, x in enumerate(M):
        n0 = len(P)
        for i, (p, u, b, wt) in enumerate(x["v"]):
            P.append(R(p))
            uv.append(u)
            s = sum(q for q in wt if q > 0)
            w += [(q / s, n0 + i, g) for g, q in zip(b, wt) if q > 0] if s > 0 else [(1., n0 + i, max(0, alvo.index(ix["HIPS"]) if ix["HIPS"] in alvo else 0))]
        F += [[n0 + g for g in f] for f in x["f"]]
        fm += [k] * len(x["f"])
        t = por.get(re.split(r"[\\/]", x["tex"][0])[-1].lower()) if x["tex"] else None
        p = Peca(x["nome"], usar=xps_ligada(x["nome"]), textura=t, candidatas=[t] if t else [])
        if re.search(r"teeth|tongue|eyelash|lashes|eyeshadow|(?-i:REF)(?=[._]|$)", x["nome"], re.I):
            p.usar = False
        elif t:
            _alfa_da_textura(p)
        m.pecas.append(p)
    m.P, m.uv, m.F, m.fm, m.pi = P, uv, F, fm, np.arange(len(P))
    m.fechar()
    m.pesos_ossos([b[0] for b in B], [b[1] for b in B], alvo, w)
    for i, p in enumerate(m.pecas):
        if p.alfa == "recorte" and _some_com_recorte(m, i):
            p.alfa, p.dupla = "opaco", False
    _alfa_do_grupo(m)
    m.materiais = [p.nome for p in m.pecas]
    m.imagens = imgs
    off = [p.nome for p in m.pecas if not p.usar]
    if off:
        m.log.append(f"{len(off)} peças opcionais desligadas: " + ", ".join(off[:8]) + ("..." if len(off) > 8 else ""))
    return m


# Grupos de material do XNALara que usam o alfa da textura (o número no começo do nome da peça: "27_Hair_0.2_0_0").
# Nos outros o alfa é ignorado: costuma ser brilho, e recortar por ele apagaria a peça.
XPS_COM_ALFA = {6, 7, 8, 9, 12, 15, 18, 19, 20, 21, 23, 25, 27, 29, 31, 33, 37, 39, 41, 43}


def _alfa_usado(m: Modelo, i: int, cache: dict | None = None):
    """O alfa da textura só nos pontos por onde a malha da peça passa (o resto da imagem não conta). None = sem malha ou sem alfa."""
    from PIL import Image
    f, t = m.F[m.fm == i], m.pecas[i].textura
    if not len(f) or not t:
        return None
    a = cache.get(t, 0) if cache is not None else 0
    if isinstance(a, int):
        try:
            with Image.open(t) as im:
                a = np.asarray(im.convert("RGBA").getchannel("A")) if im.mode in ("RGBA", "LA", "PA", "P") else None
        except Exception:  # noqa: BLE001  imagem que o Pillow não lê: fica como estava
            a = None
        if cache is not None:
            cache[t] = a
    if a is None:
        return None
    c = m.uv[f]
    uv = np.concatenate([c.mean(1), *((c.mean(1) + c[:, k]) / 2 for k in range(3))])
    uv = uv - np.floor(uv)
    return a[(uv[:, 1] * (a.shape[0] - 1)).astype(int), (uv[:, 0] * (a.shape[1] - 1)).astype(int)]


def _some_com_recorte(m: Modelo, i: int) -> bool:
    """O alfa desta textura não é transparência (é brilho): recortar faria a peça quase toda sumir."""
    a = _alfa_usado(m, i)
    return a is not None and (a[:len(a) // 4] < 64).mean() > .75


def _alfa_do_grupo(m: Modelo):
    """Transparência que o próprio XPS declara, pelo grupo de material da peça."""
    cache: dict = {}
    for i, p in enumerate(m.pecas):
        g = re.match(r"(\d+)_", p.nome)
        if p.alfa != "opaco" or not g or int(g[1]) not in XPS_COM_ALFA:
            continue
        a = _alfa_usado(m, i, cache)
        if a is None or (a < 250).mean() < .02:
            continue
        cabelo = "hair" in (p.nome + os.path.basename(p.textura)).lower()
        if (a > 200).mean() < .05:              # nada opaco: vidro, reflexo, sombra, fio solto
            p.alfa, p.dupla = "translucido", cabelo
        elif (a < 128).mean() >= .01:
            p.alfa, p.limiar, p.dupla = "recorte", 90 if cabelo else 128, True


def _alfa_da_textura(p: Peca):
    """Cabelo, renda e afins: liga o recorte quando boa parte da textura é transparente e o nome combina."""
    from PIL import Image
    try:
        with Image.open(p.textura) as im:
            if im.mode not in ("RGBA", "LA", "PA", "P"):
                return
            a = np.asarray(im.convert("RGBA").getchannel("A").resize((256, 256)))
    except Exception:  # noqa: BLE001
        return
    n = (p.nome + " " + os.path.basename(p.textura)).lower()
    if (a < 64).mean() > .05 and re.search(r"hair|frill|lace|cape|cloth|skirt|feather|fur|lash|beard", n):
        p.alfa, p.limiar = "recorte", 90 if "hair" in n else 128
        p.dupla = True


# ================================================================== FBX com nomes de gente (DC Legends, DCUO, Mixamo)
def _limpo(n):
    return n.split(":")[-1].replace("Base_", "")


def familia(ossos) -> str:
    L = {_limpo(b) for b in ossos}
    if any(re.match(r"Bip0\d", b) for b in ossos):
        return "bip"
    if any(b.upper() == "LEFTHIP" for b in L):
        return "dcuo"
    if {"Hips", "LeftUpLeg", "RightUpLeg", "LeftArm", "Head"} <= L:
        return "nomes"
    return ""


def fbx_nomes(d: dict, arq: str) -> Modelo:
    """Ossos Hips/LeftArm/... (DC Legends) ou LEFTHIP/... (DCUO)."""
    m = Modelo(os.path.splitext(os.path.basename(arq))[0], arq)
    O = [_limpo(b) for b in d["ossos"]]
    pai = [_limpo(b) if b else None for b in d["pai"]]
    pos = {b: d["rep"][i][:3, 3] for i, b in enumerate(O)}
    dcuo = familia(d["ossos"]) == "dcuo"
    if dcuo:
        N = {b: b.upper() for b in pos if not b.endswith("_end")}
    else:
        N = {"Reference": "ROOT", "Hips": "HIPS", "Spine": "SPINE1", "Spine1": "SPINE3", "Neck": "NECK", "Head": "HEAD", "AuxLeft": "PELVIS"}
        if "Spine2" in pos:
            N.update(Spine1="SPINE2", Spine2="SPINE3")
        for a in ("Left", "Right"):
            A = a.upper()
            N.update({a + x: A + y for x, y in dict(UpLeg="HIP", Leg="KNEE", Foot="ANKLE", ToeBase="FOOT", Shoulder="CLAVICLE", Arm="SHOULDER",
                                                    ForeArm="ELBOW", Hand="WRIST").items()})
            N.update({f"{a}Hand{f.title()}{q}": f"{A}HAND{f}{q}" for f in DEDOS for q in "123"})
        if not {"LeftHandMiddle1", "LeftHandPinky1"} & set(pos):       # Legends: 2 dedos + polegar, sem a 3a falange
            for a in ("Left", "Right"):
                for f in ("Index", "Ring"):
                    N.pop(f"{a}Hand{f}3", None)
    EX = {}
    PAI = dict(zip(O, pai))
    for b in pos:                            # osso extra (enfeite, tanga, cauda): segue o ancestral conhecido
        if b not in N and re.search(r"Cape|Wing", b):
            EX[b] = "SPINE3"
            continue
        q = b
        while q and q not in N:
            q = PAI.get(q)
        if q and q != b:
            EX[b] = N[q]
    J = {N[b]: p for b, p in pos.items() if b in N}

    def ad(a, b, t):
        return a + (b - a) * t
    falta = [x for x in ("SPINE1", "SPINE3", "NECK", "HEAD", "LEFTHIP", "RIGHTHIP") if x not in J]
    need(not falta, "O esqueleto deste FBX não tem os ossos: " + ", ".join(falta) + ".", SemTemplate)
    if "SPINE2" not in J:
        J["SPINE2"] = ad(J["SPINE1"], J["SPINE3"], .5)
    if not dcuo:
        for A in ("LEFT", "RIGHT"):
            for q in "12":
                for f in ("MIDDLE", "PINKY"):
                    if A + "HAND" + f + q not in J and A + "HANDRING" + q in J:
                        J[A + "HAND" + f + q] = J[A + "HANDRING" + q]
            for f in DEDOS[1:]:
                if A + "HAND" + f + "2" in J and A + "HAND" + f + "3" not in J:
                    J[A + "HAND" + f + "3"] = ad(J[A + "HAND" + f + "1"], J[A + "HAND" + f + "2"], 2)
    m.juntas, m.J = list(J), np.array(list(J.values()))
    ix = {n: i for i, n in enumerate(m.juntas)}
    # arma: cadeia de ossos extras pendurada na mão, ou Aux*/Whip*/Weapon*
    arma = set()
    for b in EX:
        q, topo = b, b
        while q and q not in N:
            topo, q = q, PAI.get(q)
        if re.search(r"Whip|Weapon|Prop|Gun|Sword", topo) or (q and EX[b].endswith("WRIST")) or re.match(r"Aux", topo):
            arma.add(b)
    num = {b: i for i, b in enumerate([*O, ""])}
    m.materiais = []
    P, pi, uv, F, fm, w = [], [], [], [], [], []
    ranks = sorted({x for q in d["malhas"] for x in re.findall(r"rankMask_(\d+)", q["n"])})
    for q in d["malhas"]:
        n0, w0, k0 = len(P), len(pi), len(m.pecas)
        P += list(q["P"])
        pi += [n0 + x[0] for x in q["W"]]
        uv += [x[1:] for x in q["W"]]
        dom = []
        for i, g in enumerate(q["w"]):
            g = [(_limpo(b), v) for b, v in g]
            g = [(b, v) for b, v in g if b in N or b in EX] or [("", 1.)]              # "" = ponto sem osso conhecido
            dom.append(max(g, key=lambda x: x[1])[0])
            w += [(v, n0 + i, num[b]) for b, v in g]
        nm = max(1, len(q["tx"]))
        mats = [t[0] if t else "" for t in q["tx"]] or [""]
        rk = re.search(r"rankMask_(\d+)", q["n"])
        for i in range(nm):
            im = q["tx"][i][1] if i < len(q["tx"]) and q["tx"][i] else []
            m.pecas.append(Peca(q["n"] + (f" [{mats[i]}]" if nm > 1 else ""), usar=not rk or rk[1] == ranks[0], candidatas=[*im[:1]]))
            m.materiais.append(f"{q['n']} {mats[i]}")
        ka = None
        for a, b, c, t in q["F"]:
            t = min(t, nm - 1)
            if any(dom[q["W"][x][0]] in arma for x in (a, b, c)):
                if ka is None:
                    ka = len(m.pecas)
                    m.pecas.append(Peca(q["n"] + " (arma)", usar=False, arma=True, papel="rigida", osso="R Hand", candidatas=list(m.pecas[k0].candidatas)))
                    m.materiais.append(q["n"])
                fm.append(ka)
            else:
                fm.append(k0 + t)
            F.append((a + w0, b + w0, c + w0))
    m.P, m.pi, m.uv, m.F, m.fm = P, pi, uv, F, fm
    m.fechar()
    m.pesos_ossos(num, [num.get(PAI.get(b), -1) for b in num], [ix[N.get(b) or EX.get(b, "SPINE3")] for b in num], w)
    for i, p in enumerate(m.pecas):
        if p.arma and p.tris:                # arma: mão que mais aparece nos pesos
            v = np.unique(m.pi[m.F[m.fm == i]])
            e, r = (m.W[v][:, [k for n, k in ix.items() if n.startswith(s)]].sum() for s in ("LEFT", "RIGHT"))
            p.osso = "L Hand" if e > r else "R Hand"
            m.log.append(f"arma separada em \"{p.nome}\" ({p.tris} triângulos), desligada")
    _texturas_fbx(m, arq)
    return m


def _texturas_fbx(m: Modelo, arq: str, mais=()):
    d = os.path.dirname(os.path.abspath(arq))
    imgs = tx.imagens([d] + [x for x in glob.glob(os.path.join(glob.escape(d), "*")) if os.path.isdir(x)][:8] + [*mais])
    por = {os.path.basename(f).lower(): f for f in imgs}
    cores = None
    for k, p in enumerate(m.pecas):
        if not p.tris:
            continue
        ja = [por[x.lower()] for x in p.candidatas if x.lower() in por]
        if cores is None:
            cores = tx.abrir_cores(imgs)
        rank = [f for _, f in tx.ordenar(m, k, cores, m.materiais[k])]
        p.candidatas = ja + [f for f in rank if f not in ja]
        p.textura = p.candidatas[0] if p.candidatas else None
        p.emissao = tx.emissao_de(p.textura, imgs) if p.textura else None
    m.imagens = imgs
