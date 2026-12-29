"""Prende no chão o pé que está apoiado. Sem tkinter.

Copiar só os giros dos ossos faz o pé escorregar: a coxa e a canela do outro jogo têm outra proporção. Aqui se acha quando a
ponta do pé está apoiada, trava-se o lugar dela e a perna é recalculada (coxa, canela e pé) com a medida das skins do jogo.
Pé no ar (voo, salto, passo) fica como veio."""
import numpy as np

PONTA = .5              # altura da ponta do pé no chão, igual à dos conjuntos do jogo
LENTO = 18.             # unidades/s: abaixo disso o pé está apoiado, acima está dando um passo
ALTO = 1.8              # altura máxima da ponta do pé (no original) para contar como apoiado
# distância de cada osso ao pai nas skins do jogo (294 das 912 do mod; os conjuntos originais foram feitos para ela)
SKIN = {"Bip01 Pelvis": (0, 0, 0), "Bip01 Spine": (.3123, .1548, 0)}
for _s, _z in (("L", 3.3299), ("R", -3.3299)):
    SKIN.update({f"Bip01 {_s} Thigh": (-.3086, -.1621, _z), f"Bip01 {_s} Calf": (18.7918, 0, 0), f"Bip01 {_s} Foot": (18.4001, 0, 0),
                 f"Bip01 {_s} Toe0": (5.1935, 5.6301, 0)})


def q2r(q):
    """Quaternion do jogo (x, y, z, w com o giro invertido) -> matriz."""
    x, y, z, w = np.moveaxis(q / np.linalg.norm(q, axis=-1, keepdims=True), -1, 0)
    x, y, z = -x, -y, -z
    return np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
                     2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                     2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1).reshape(q.shape[:-1] + (3, 3))


def r2q(m):
    """Matriz -> quaternion do jogo (o sinal pode vir trocado)."""
    def lin(*v):
        return np.stack(v, -1)
    a, b, c = m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]
    xy, xz, yz = m[..., 0, 1] + m[..., 1, 0], m[..., 0, 2] + m[..., 2, 0], m[..., 1, 2] + m[..., 2, 1]
    xw, yw, zw = m[..., 2, 1] - m[..., 1, 2], m[..., 0, 2] - m[..., 2, 0], m[..., 1, 0] - m[..., 0, 1]
    k = np.stack([lin(a - b - c, xy, xz, xw), lin(xy, b - a - c, yz, yw), lin(xz, yz, c - a - b, zw), lin(xw, yw, zw, a + b + c)], -2)
    return np.linalg.eigh(k)[1][..., -1] * [-1, -1, -1, 1]


def _t(m):
    return np.swapaxes(m, -1, -2)


def _mv(m, v):
    return np.einsum("...ij,...j->...i", m, v)


def _un(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def _gira(a, b):
    """O menor giro que leva a direção a até b."""
    a, b = _un(a), _un(b)
    v, c = np.cross(a, b), (a * b).sum(-1)
    k = np.zeros(a.shape[:-1] + (3, 3))
    k[..., 0, 1], k[..., 0, 2], k[..., 1, 2] = -v[..., 2], v[..., 1], -v[..., 0]
    k -= _t(k)
    return np.eye(3) + k + k @ k / (1 + c)[..., None, None]


def _media(r):
    u, _, v = np.linalg.svd(r.mean(0))
    u[:, 2] *= np.sign(np.linalg.det(u @ v))
    return u @ v


def _faixas(m):
    b = np.flatnonzero(np.diff(np.r_[0, m.astype(int), 0]))
    return list(zip(b[::2], b[1::2]))


def _trechos(m, mini=4, furo=2):
    """Trechos [a, z) em que m vale: tampa furos curtos e joga fora apoios curtos."""
    m = m.copy()
    for alvo, n in ((False, furo), (True, mini - 1)):
        for a, z in _faixas(m == alvo):
            if z - a <= n and a > 0 and z < len(m):
                m[a:z] = not alvo
    return _faixas(m)


def _suave(x, s):
    k = np.exp(-.5 * (np.arange(-3 * s, 3 * s + 1) / s) ** 2)
    return np.convolve(np.pad(x, 3 * s, "edge"), k / k.sum(), "valid")


def _velocidade(p, taxa):
    f = np.stack([np.convolve(np.pad(c, 1, "edge"), [.25, .5, .25], "valid") for c in p.T], 1)
    return np.linalg.norm(np.gradient(f, axis=0), axis=1) * taxa


def _beiras(a, z, n, passagem):
    """Quadros logo antes e depois do trecho: (quadro, quadro da beira, peso que vai sumindo)."""
    for k in range(1, passagem + 1):
        x = .5 + .5 * np.cos(np.pi * k / (passagem + 1))
        if a - k >= 0:
            yield a - k, a, x
        if z - 1 + k < n:
            yield z - 1 + k, z - 1, x


def _apoio(F, A, ponta, alt, quadril, taxa, passagem):
    """Um pé. F, A = giro e lugar do tornozelo. Devolve (lugar da ponta, correção, peso, giro corrigido, quadros apoiados)."""
    n = len(A)
    t = A + _mv(F, ponta)
    d, w, G, g = np.zeros((n, 3)), np.zeros(n), F.copy(), np.zeros(n)
    tr = _trechos((alt < ALTO) & (_velocidade(t, taxa) < LENTO) & (quadril > 16))
    i = 0
    while i + 1 < len(tr):                               # tremida rápida entre dois apoios no mesmo lugar: é um apoio só
        (a, z), (c, e) = tr[i:i + 2]
        if c - z <= 6 and alt[z:c].max() < ALTO and np.linalg.norm(np.median(t[a:z, :2], 0) - np.median(t[c:e, :2], 0)) < 1.5:
            tr[i:i + 2] = [(a, e)]
        else:
            i += 1
    for a, z in tr:
        e = np.r_[np.median(t[a:z, :2], 0), PONTA] - t[a:z]
        h = np.linalg.norm(e[:, :2], axis=1)
        e[:, :2] *= np.minimum(1, 5 / np.maximum(h, 1e-9))[:, None]
        e[:, 2] = e[:, 2].clip(-4, 4)
        d[a:z], w[a:z] = e, 1
    ap = w == 1
    for a, z in tr:
        for i, o, x in _beiras(a, z, n, passagem):
            if not ap[i] and x > w[i]:
                d[i], w[i] = d[o] * x, x
    chato = [(a, z, _media(F[a:z])) for a, z in _trechos(ap & (_velocidade(A, taxa) < LENTO))]      # o pé inteiro parado: o giro também trava
    for a, z, m in chato:
        G[a:z], g[a:z] = m, 1
    fixo = g == 1
    for a, z, m in chato:
        for i, _, x in _beiras(a, z, n, passagem):
            if not fixo[i] and x > g[i]:
                u, v = r2q(F[i]), r2q(m)
                G[i], g[i] = q2r(u * (1 - x) + (v if u @ v > 0 else -v) * x), x
    return t, d, w, G, ap


def prende(Q, pos, alt, NM, PA, taxa, ciclo, passagem=5):
    """Q (quadros, ossos, 4) giros locais; pos do Bip01; alt {"L", "R"} altura da ponta do pé no original; taxa em quadros/s;
    ciclo = a animação repete. Devolve Q e pos novos e a fração do tempo com cada pé apoiado (média dos dois)."""
    n0, ix = len(Q), {b: i for i, b in enumerate(NM)}
    off = {b: np.array(v, float) for b, v in SKIN.items()}
    if ciclo and n0 > 8:
        giro = np.degrees(2 * np.arccos(np.abs((Q[0] * Q[-1]).sum(-1)).clip(0, 1))).max()
        ciclo = giro < 4 and np.abs(pos[0] - pos[-1]).max() < 1
    else:
        ciclo = False
    Q0, p0 = Q, pos
    if ciclo:                                            # três voltas seguidas; no fim fica a do meio, sem emenda
        v = np.tile(np.arange(n0 - 1), 3)
        Q, pos, alt = Q[v], pos[v], {s: a[v] for s, a in alt.items()}
    n = len(Q)
    W, P = {}, {}
    for b in NM:                                         # pais vêm antes dos filhos
        if b == "Bip01":
            W[b], P[b] = q2r(Q[:, ix[b]]), pos
        elif b in off:
            a = PA[b]
            W[b], P[b] = W[a] @ q2r(Q[:, ix[b]]), P[a] + _mv(W[a], off[b])

    pe = {s: _apoio(W[f"Bip01 {s} Foot"], P[f"Bip01 {s} Foot"], off[f"Bip01 {s} Toe0"], alt[s], pos[:, 2], taxa, passagem) for s in "LR"}
    ps = sum(p[4].astype(float) for p in pe.values())
    m = ps > 0
    if not m.any():
        return Q0, p0, 0.
    # o quadril acompanha a correção de altura dos pés; deitado, não mexe
    dz = sum(p[1][:, 2] * p[4] for p in pe.values())
    dz = _suave(np.interp(np.arange(n), np.flatnonzero(m), dz[m] / ps[m]), 3).clip(-4, 4) * ((pos[:, 2] - 16) / 8).clip(0, 1)
    alvo, baixa = {}, np.zeros(n)
    for s, (t, d, w, G, _) in pe.items():
        e = d.copy()
        e[:, 2] += (1 - w) * dz                          # pé solto vai com o quadril, sem afundar no chão
        e[:, 2] = np.maximum(e[:, 2], np.minimum(t[:, 2], PONTA) - t[:, 2])
        al = t + e - _mv(G, off[f"Bip01 {s} Toe0"])
        H = P[f"Bip01 {s} Thigh"] + np.c_[0 * dz, 0 * dz, dz]
        mx = .9985 * (off[f"Bip01 {s} Calf"][0] + off[f"Bip01 {s} Foot"][0])
        r = np.linalg.norm((al - H)[:, :2], axis=1)
        falta = H[:, 2] - al[:, 2] - np.sqrt(np.maximum(mx * mx - r * r, 0))
        baixa = np.maximum(baixa, np.where((H[:, 2] > al[:, 2] + 5) & (w > 0), falta, 0))      # a perna não alcança: o quadril desce
        alvo[s] = al, mx
    baixa = baixa.clip(0, 4)
    if baixa.max() > 0:
        baixa = np.maximum(_suave(np.array([baixa[max(0, i - 4):i + 5].max() for i in range(n)]), 2), 0)
    sobe = np.c_[0 * dz, 0 * dz, dz - baixa]
    Q, pos = Q.copy(), pos + sobe
    for s, (al, mx) in alvo.items():
        th, ca, fo = (f"Bip01 {s} {x}" for x in ("Thigh", "Calf", "Foot"))
        c1, c2 = off[ca][0], off[fo][0]
        H, K, A = P[th] + sobe, P[ca] + sobe, P[fo] + sobe
        v = al - H
        r = np.linalg.norm(v, axis=1)
        u, r2 = v / r[:, None], np.clip(r, abs(c1 - c2) + .5, mx)
        al = H + u * r2[:, None]
        jo = _mv(_gira(A - H, al - H), K - H)
        jo = _un(jo - (jo * u).sum(-1, keepdims=True) * u)      # o joelho continua para o mesmo lado
        co = (c1 * c1 + r2 * r2 - c2 * c2) / (2 * c1 * r2)
        K2 = H + c1 * (co[:, None] * u + np.sqrt(np.maximum(1 - co ** 2, 0))[:, None] * jo)
        Rt, Rc = _gira(K - H, K2 - H) @ W[th], _gira(A - K, al - K2) @ W[ca]
        for b, L in ((th, _t(W[PA[th]]) @ Rt), (ca, _t(Rt) @ Rc), (fo, _t(Rc) @ pe[s][3])):
            q = r2q(L)
            q[(q * Q[:, ix[b]]).sum(-1) < 0] *= -1
            for k in range(1, n):
                if q[k] @ q[k - 1] < 0:
                    q[k] = -q[k]
            Q[:, ix[b]] = q
    if ciclo:
        k = n0 - 1
        Q, pos = np.concatenate([Q[k:2 * k], Q[k:k + 1]]), np.concatenate([pos[k:2 * k], pos[k:k + 1]])
        Q[-1] *= np.where((Q[-1] * Q[-2]).sum(-1, keepdims=True) < 0, -1, 1)
    return Q, pos, float(ps.mean() / 2)
