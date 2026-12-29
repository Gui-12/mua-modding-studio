"""Seleção de vértices no estilo do 3ds Max, sem tkinter: regiões na tela, o que está na frente, crescer/encolher,
elemento, borda suave. Trabalha com os pontos de pesos.Skin (máscaras do tamanho de todos os pontos)."""
from __future__ import annotations

import numpy as np

CEL = 3        # pixels por célula do mapa de profundidade


# ---- regiões (x, y = pontos já projetados na tela)
def retangulo(x, y, a, b):
    (x0, x1), (y0, y1) = sorted((a[0], b[0])), sorted((a[1], b[1]))
    return (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)


def circulo(x, y, c, raio):
    return (x - c[0]) ** 2 + (y - c[1]) ** 2 <= raio * raio


def laco(x, y, pts):
    """Dentro do polígono desenhado (par/ímpar)."""
    dentro = np.zeros(len(x), bool)
    if len(pts) < 3:
        return dentro
    p = np.asarray(pts, float)
    for (xa, ya), (xb, yb) in zip(p, np.roll(p, -1, 0)):
        if ya == yb:
            continue
        cruza = (ya > y) != (yb > y)
        dentro ^= cruza & (x < (xb - xa) * (y - ya) / (yb - ya) + xa)
    return dentro


def mais_perto(x, y, c, mascara, raio):
    """O ponto permitido mais perto do mouse, ou None."""
    d = np.where(mascara, (x - c[0]) ** 2 + (y - c[1]) ** 2, np.inf)
    i = int(np.argmin(d)) if len(d) else 0
    return i if len(d) and d[i] <= raio * raio else None


# ---- o que está na frente
def na_frente(cam, P, tris, w, h, folga):
    """Pontos que nenhum triângulo cobre, vistos por esta câmera. folga: em unidades do modelo."""
    x, y, z = cam.project(P)
    nw, nh = w // CEL + 1, h // CEL + 1
    prof = np.full(nw * nh, -np.inf)
    if len(tris):
        X, Y, Z = x[tris], y[tris], z[tris]
        ok = (X.max(1) >= 0) & (X.min(1) < w) & (Y.max(1) >= 0) & (Y.min(1) < h)
        X, Y, Z = X[ok], Y[ok], Z[ok]
        lado = np.maximum.reduce([np.hypot(X[:, i] - X[:, j], Y[:, i] - Y[:, j]) for i, j in ((0, 1), (1, 2), (2, 0))])
        # cada triângulo vira uma grade de amostras com menos de uma célula de distância
        n = np.clip(np.ceil(lado / (CEL * .8)), 1, 300)
        n = (2 ** np.ceil(np.log2(n))).astype(int)
        for k in np.unique(n):
            i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1), indexing="ij")
            q = i + j <= k
            B = np.stack([i[q], j[q], k - i[q] - j[q]], 1) / k
            T = np.where(n == k)[0]
            passo = max(1, 1_000_000 // len(B))
            for a in range(0, len(T), passo):
                t = T[a:a + passo]
                cx, cy, cz = ((V[t] @ B.T).ravel() for V in (X, Y, Z))
                d = (cx >= 0) & (cx < w) & (cy >= 0) & (cy < h)
                np.maximum.at(prof, (cy[d] // CEL).astype(int) * nw + (cx[d] // CEL).astype(int), cz[d])
    out = np.zeros(len(P), bool)
    d = (x >= 0) & (x < w) & (y >= 0) & (y < h)
    out[d] = z[d] >= prof[(y[d] // CEL).astype(int) * nw + (x[d] // CEL).astype(int)] - folga
    return out


# ---- vizinhança (s = pesos.Skin; pontos na mesma posição andam juntos)
def _nos(s, m):
    f = np.zeros(s.nj, bool)
    f[s.junto[m & s.editavel]] = True
    return f


def _pontos(s, f):
    return f[s.junto] & s.editavel


def crescer(s, m):
    f = _nos(s, m)
    g = f.copy()
    g[s.arestas[f[s.arestas[:, 0]], 1]] = True
    return _pontos(s, g)


def encolher(s, m):
    f = _nos(s, m)
    g = f.copy()
    g[s.arestas[~f[s.arestas[:, 0]], 1]] = False
    return _pontos(s, g)


def elementos(s):
    """Número da peça solta (malha ligada por arestas) de cada nó."""
    r = np.arange(s.nj)
    a, b = s.arestas[:, 0], s.arestas[:, 1]
    while True:
        n = r.copy()
        np.minimum.at(n, a, r[b])
        n = n[n]
        if np.array_equal(n, r):
            return r
        r = n


def elemento(s, m, rotulos):
    """Estende a marca às peças inteiras que ela toca."""
    f = _nos(s, m)
    return _pontos(s, np.isin(rotulos, np.unique(rotulos[f])))


def suave(s, m, raio):
    """Força de 0 a 1: 1 no que está marcado, caindo até zero a `raio` de distância pela superfície."""
    f = _nos(s, m)
    if raio <= 0 or not f.any():
        return _pontos(s, f).astype(float)
    P = np.zeros((s.nj, 3))
    P[s.junto] = s.P
    a, b = s.arestas[:, 0], s.arestas[:, 1]
    comp = np.linalg.norm(P[a] - P[b], axis=1)
    d = np.where(f, 0., np.inf)
    while True:
        cand = d[a] + comp
        q = (cand < d[b] - 1e-9) & (cand < raio)
        if not q.any():
            break
        np.minimum.at(d, b[q], cand[q])
    t = np.clip(1 - d / raio, 0, 1)
    return (t * t * (3 - 2 * t))[s.junto] * s.editavel


def outro_lado(s, m):
    """Os pontos no lugar espelhado do que está marcado."""
    from .pesos import _mais_perto
    e, meio = s.lateral()
    i = np.where(m & s.editavel)[0]
    out = np.zeros(len(s.P), bool)
    if len(i):
        Q = s.P[i].copy()
        Q[:, e] = 2 * meio - Q[:, e]
        alvo = np.where(s.editavel)[0]
        d, j = _mais_perto(s.P[alvo], Q)
        out[alvo[j[d < max(.3, .02 * float(np.ptp(s.P[:, 2])))]]] = True
    return _pontos(s, _nos(s, out))
