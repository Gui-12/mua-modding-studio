"""Texturas: escolher a certa para cada peça e preparar (tamanho, brilho, emissão, alfa). Sem tkinter."""
from __future__ import annotations

import os
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

LIMITE = 1024                       # maior lado de uma textura no jogo
EXT = (".dds", ".tga", ".png", ".jpg", ".jpeg", ".bmp")
NAO_COR = ("SPEC", "_FX", "MASK", "_N.", "NORMAL", "NORM.", "GLOW", "EMIS", "_M.", "_C.", "SPATTER", "CLOUD", "ELECTRIC", "WATER",
           "NOISE", "_SG.", "_E.", "_EI.", "_NI.", "_O.", "OPACITY", "_ALPHA", "_S.", "_R.", "_L.")
TOKENS = ("HAIR", "HEAD", "HELMET", "CLOTH", "SKIN", "BODY", "EMBLEM", "LOGO", "GLASS", "HEART", "CROWN", "CAPE", "EYE", "SHIRT",
          "BACK", "GUN", "TUBE", "TOP", "BOTTOM", "MOON", "MOUTH", "FACE", "CRYSTAL", "BOLTS", "ACCESS", "ARMOR", "PROPS")
VARIANTES = ("LANTERN", "DESAT", "ULTRAVIOLET", "HOLO", "ILLUSION", "NIGHTMARE", "STATUE", "GOLD", "PURPLE", "ALT")


def imagens(pastas) -> list[str]:
    out, vis = [], set()
    for p in pastas:
        try:
            fs = sorted(os.listdir(p))
        except OSError:
            continue
        for f in fs:
            c = os.path.join(p, f)
            if f.lower().endswith(EXT) and os.path.normcase(c) not in vis:
                vis.add(os.path.normcase(c))
                out.append(c)
    return out


def _normal(a):
    m = a.mean((0, 1))
    return a[..., 2].mean() > 150 and m[2] > m[0] + 25 and abs(m[0] - m[1]) < 30 and np.median(a[..., 2]) > 200


def abrir_cores(arquivos, limite=120) -> dict:
    """Imagens em 512x512 (só as que podem ser de cor) para comparar com as costuras da malha."""
    C = {}
    for f in arquivos[:limite]:
        try:
            a = np.asarray(Image.open(f).convert("RGB").resize((512, 512)), np.float32)
        except Exception:  # noqa: BLE001  formato de imagem que o Pillow não lê
            continue
        s = a.std((0, 1)).mean()
        if s < 8 or _normal(a):
            continue
        C[f] = (a, s, os.path.basename(f).upper(), float(np.abs(a - a.mean(2, keepdims=True)).mean()))
    return C


def ordenar(m, k: int, cores: dict, nome_material: str = "") -> list[tuple[float, str]]:
    """Notas (menor = melhor) de cada imagem para a peça k: a textura certa tem a mesma cor dos dois lados da costura."""
    w = np.unique(m.F[m.fm == k])
    if not len(w):
        return []
    P = np.round(m.P[m.pi[w]], 2)
    _, g = np.unique(P, axis=0, return_inverse=True)
    o = np.argsort(g.ravel(), kind="stable")
    g, uv = g.ravel()[o], m.uv[w][o]
    i = np.where(g[1:] == g[:-1])[0]
    uv = uv - np.floor(uv)
    mn, L = nome_material.upper(), []
    for f, (a, _s, n, cor) in cores.items():
        c = a[(uv[:, 1] * 511).astype(int), (uv[:, 0] * 511).astype(int)]
        e = np.abs(c[i] - c[i + 1]).mean() / max(c.std(0).mean(), 6) if len(i) > 20 else 1.
        b = ((-.35 if "DIFF" in n or "_D." in n else 0) + (.5 if any(x in n for x in NAO_COR) else 0) + (.25 if cor < 4 else 0)
             + (.4 if c.max(1).mean() < 12 else 0))
        b += sum(-.25 if t in mn and t in n else .2 if t in n else 0 for t in TOKENS)
        b += .8 if any(t in n and t not in mn for t in ("CAPE", "CLOTH", "ACCESSORY")) else .4 if n.startswith("WORLD") else 0   # capa não veste o corpo
        b += .12 if any(t in n and t not in mn for t in VARIANTES) else 0
        b += .5 * (((c > 235) | (c < 20)).all(1).mean() > .7) + .5 * (((c.max(1) > 200) & (c.min(1) < 25)).mean() > .35)
        L.append((float(e + b), f))
    return sorted(L)


# ------------------------------------------------------------------ materiais do umodel (.mat)
def materiais_umodel(pastas) -> dict:
    """{material: nome da textura Diffuse} dos arquivos .mat que o umodel exporta ao lado do modelo."""
    M = {}
    for p in pastas:
        try:
            fs = os.listdir(p)
        except OSError:
            continue
        for f in fs:
            if f.lower().endswith(".mat"):
                with open(os.path.join(p, f), encoding="latin-1") as fh:
                    d = dict(x.strip().split("=", 1) for x in fh if "=" in x)
                if d.get("Diffuse") and not re.search(r"_N$|_NORM|_NORMAL$|_FX$", d["Diffuse"].upper()):
                    M[os.path.splitext(f)[0].upper()] = d["Diffuse"].upper()
    return M


def por_nome(arquivos, nome: str) -> str | None:
    """A maior imagem com este nome (sem extensão)."""
    v = [f for f in arquivos if os.path.splitext(os.path.basename(f))[0].upper() == nome.upper()]

    def tam(f):
        try:
            with Image.open(f) as im:
                return im.size[0]
        except Exception:  # noqa: BLE001
            return 0
    return max(v, key=lambda f: (tam(f), f.lower().endswith(".dds"))) if v else None


def mascara_de(textura: str, arquivos) -> str | None:
    """Recorte que acompanha uma textura: ..._CAPE_D -> ..._CAPE_O / _OPACITY."""
    b = os.path.splitext(os.path.basename(textura))[0].upper()
    r = re.sub(r"(_D|_DIFFUSE|_DIFF|_DIFUSE)$", "", b)
    for s in ("_O", "_OPACITY", "OPACITY", "_ALPHA", "_OP"):
        f = por_nome(arquivos, r + s)
        if f:
            return f
    return None


def mascara_cinza(arquivo: str, destino: str) -> str:
    """Grava a máscara em cinza: o DCUO guarda o recorte no canal azul (às vezes no vermelho)."""
    im = Image.open(arquivo).convert("RGB")
    a = np.asarray(im, float)
    c = 2 if a[..., 2].std() > 5 else int(np.argmax(a.std((0, 1))))
    os.makedirs(destino, exist_ok=True)
    f = os.path.join(destino, os.path.splitext(os.path.basename(arquivo))[0] + "_recorte.png")
    im.getchannel(c).save(f)
    return f


def emissao_de(textura: str, arquivos) -> str | None:
    b, _ = os.path.splitext(os.path.basename(textura))
    m = re.fullmatch(r"(.*)_d(i?)", b, re.I)
    if not m:
        return None
    return por_nome(arquivos, m[1] + "_E") or por_nome(arquivos, m[1] + "_EI")


# ------------------------------------------------------------------ preparar para o jogo
def _esticar(z, u, n=24):
    """Continua a cor para fora das ilhas de UV (evita risco escuro na costura)."""
    z, u = z.copy(), u.copy()
    for _ in range(n):
        s, c = np.zeros_like(z), np.zeros(u.shape)
        for ax, d in ((0, 1), (0, -1), (1, 1), (1, -1)):
            k = np.roll(u, d, ax)
            s += np.roll(z, d, ax) * k[..., None]
            c += k
        q = ~u & (c > 0)
        z[q] = s[q] / c[q][:, None]
        u |= q
    return z


def clarear(m, destino: str, alvo: float = 60.0) -> dict:
    """DC Legends: a cor vem escura porque o jogo soma luz própria. Uma gama só para o modelo todo + a emissão (_E).
    Devolve {peça: textura nova}; os originais não mudam."""
    S, A, I = [], [], []
    for k in m.usadas():
        p = m.pecas[k]
        if not p.textura:
            continue
        im = Image.open(p.textura).convert("RGB")
        if max(im.size) > LIMITE:                       # o jogo vai receber neste tamanho mesmo
            im = im.resize([max(4, x * LIMITE // max(im.size)) for x in im.size], Image.LANCZOS)
        d = np.asarray(im, float) / 255
        h, w = d.shape[:2]
        q = m.F[m.fm == k]
        uv, t = m.uv[q], m.P[m.pi[q]]
        a = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
        c = uv.mean(1)
        c = c - np.floor(c)
        S.append(d[(c[:, 1] * (h - 1)).astype(int), (c[:, 0] * (w - 1)).astype(int)])
        A.append(a)
        mk = Image.new("L", (w, h))
        g = ImageDraw.Draw(mk)
        for x in uv - np.floor(uv.mean(1, keepdims=True)):
            g.polygon([(float(u) * w, float(v) * h) for u, v in x], fill=1, outline=1)
        I.append((k, d, np.asarray(mk) > 0))
    if not I:
        return {}
    s, a = np.vstack(S), np.hstack(A)

    def media(g):
        return (((s ** g).mean(1) * a).sum() / a.sum()) * 255
    g = next((g for g in np.arange(1, .68, -.02) if media(g) >= alvo), .7)
    m.log.append(f"brilho médio {media(1):.0f} -> {media(g):.0f} (gama {g:.2f})")
    os.makedirs(destino, exist_ok=True)
    out, juntas = {}, {}
    for k, d, u in I:                                   # peças com a mesma textura: uma imagem só, com as ilhas das duas
        ch = (m.pecas[k].textura, m.pecas[k].emissao)
        juntas.setdefault(ch, [d, np.zeros(u.shape, bool), []])
        juntas[ch][1] |= u
        juntas[ch][2].append(k)
    for (tx, em), (d, u, ks) in juntas.items():
        z = d ** g
        if em and os.path.isfile(em):
            e = np.asarray(Image.open(em).convert("RGBA").resize(d.shape[1::-1], Image.LANCZOS), float) / 255
            z = 1 - (1 - z) * (1 - e[..., :3] * e[..., 3:])
        f = os.path.join(destino, os.path.splitext(os.path.basename(tx))[0] + "_clara.png")
        Image.fromarray((_esticar(z, u) * 255).round().astype(np.uint8)).save(f)
        out.update({k: f for k in ks})
    return out


def preparar(p, cache: dict | None = None) -> np.ndarray:
    """RGBA float da textura da peça, no tamanho e com o alfa que o jogo espera."""
    ch = (p.textura, p.alfa, p.limiar)
    if cache is not None and ch in cache:
        return cache[ch]
    im = Image.open(p.textura).convert("RGBA")
    w, h = im.size
    pot = lambda n: max(4, min(LIMITE, 2 ** int(round(np.log2(n)))))  # noqa: E731  potência de 2
    d = (pot(w), pot(h)) if (w, h) != (pot(w), pot(h)) else (w, h)
    A0 = im.getchannel("A")
    cor, A = im.convert("RGB"), A0
    if d != (w, h):                                     # cor e alfa separados: juntos, o transparente vira preto
        cor, A = cor.resize(d, Image.LANCZOS), A0.resize(d, Image.LANCZOS)
    z = np.dstack([np.asarray(cor), np.asarray(A)]).astype(np.float32)
    if p.alfa == "opaco":
        z[..., 3] = 255
    elif p.alfa == "recorte":
        if "HAIR" in (p.nome + os.path.basename(p.textura)).upper():   # cabelo: borda suave antes de cortar
            v = np.asarray(A0.filter(ImageFilter.GaussianBlur(3)).resize(d, Image.LANCZOS), float)
            z[..., 3] = np.clip(128 + (v - p.limiar) * 2.5, 0, 255)
        else:
            z[..., 3] = np.clip(z[..., 3] * (128 / max(p.limiar, 1)), 0, 255)
        z[..., 3] = np.floor(z[..., 3])
    z = z / 255
    if cache is not None:
        cache[ch] = z
    return z
