"""Composição rápida para a tela do editor de imagem. O resultado é o mesmo de Document.composite(), pixel a pixel.

- Composto: guarda a imagem final e, quando algo muda, refaz só o retângulo das camadas que mudaram.
- compor(): divide a área em faixas e usa mais de um núcleo (o numpy solta a trava do Python nas contas).
- Arrasto: os quadros mostrados ENQUANTO se arrasta, com o documento reduzido ao tamanho em que aparece na tela; ao
  soltar, a tela volta a usar o documento inteiro. Nada daqui é gravado em arquivo.

Regra do editor de que isto depende: quem edita uma camada troca o array em vez de alterá-lo por dentro. A exceção é o
traço do pincel, que avisa a área com tocar()."""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

from .doc import Document, Layer, _composite_list, to_u8

_POOL = None
FAIXA = 160_000   # pixels por faixa: cabe no cache do processador


def _pool():
    global _POOL
    if _POOL is None:
        _POOL = ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2)), thread_name_prefix="compor")
    return _POOL


def _dissolve(doc) -> bool:
    return any(lay.blend == "diss" for lay in doc.all_layers())   # o ruído depende da área: não dá para dividir


def compor(doc: Document, region=None, exato=False) -> np.ndarray:
    """exato=True: sem arredondar para 8 bits (0..255 em float32), para servir de base de outra composição."""
    x0, y0, x1, y1 = region or (0, 0, doc.width, doc.height)
    w, h = x1 - x0, y1 - y0
    out = np.empty((h, w, 4), np.float32 if exato else np.uint8)

    def parte(a, b):
        buf = np.zeros((b - a, w, 4), np.float32)
        _composite_list(doc.layers, buf, x0, a)
        out[a - y0:b - y0] = buf * 255 if exato else to_u8(buf)
    if w * h <= FAIXA or _dissolve(doc):
        parte(y0, y1)
        return out
    n = max(16, FAIXA // w)
    list(_pool().map(lambda y: parte(y, min(y1, y + n)), range(y0, y1, n)))
    return out


def juntar(a, b):
    if a is None or b is None:
        return a or b
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def cortar(a, b):
    if a is None or b is None:
        return None
    r = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    return r if r[2] > r[0] and r[3] > r[1] else None


def _valores(lay, pai):
    return (pai, lay.kind, lay.x, lay.y, lay.opacity, lay.fill, lay.blend, lay.clip, lay.visible, lay.mask_x,
            lay.mask_y, lay.mask_default, lay.mask_enabled)


def _retrato(doc):
    """{id: (valores, img, máscara, retângulo)} na ordem de composição."""
    out = {}

    def anda(items, pai):
        total = None
        for lay in items:
            val = _valores(lay, pai)
            out[lay.id] = None   # guarda o lugar na ordem
            r = anda(lay.children, lay.id) if lay.kind == "group" else (lay.bounds() if lay.img.size else None)
            out[lay.id] = (val, lay.img, lay.mask, r)
            total = juntar(total, r)
        return total
    anda(doc.layers, 0)
    return out


def _mudou(a, b):
    """Retângulo que cobre a diferença entre dois retratos; None = nada; "tudo" = não dá para saber."""
    comuns = [k for k in b if k in a]
    if comuns != [k for k in a if k in b]:
        return "tudo"
    r, corte = None, len(a) != len(b) or len(comuns) != len(b)
    for k in comuns:
        p, q = a[k], b[k]
        if p[0] != q[0] or p[1] is not q[1] or p[2] is not q[2]:
            r = juntar(r, juntar(p[3], q[3]))
            corte = corte or p[0][0] != q[0][0] or p[0][7:9] != q[0][7:9]
    for s, t in ((a, b), (b, a)):
        for k in s:
            if k not in t:
                r = juntar(r, s[k][3])
    if corte:   # mudou quem serve de base de recorte: as camadas recortadas também mudam
        for s in (a, b):
            for v in s.values():
                if v[0][7]:
                    r = juntar(r, v[3])
    return r


class Composto:
    def __init__(self):
        self.arr: np.ndarray | None = None
        self.versao = 0
        self._ret = None
        self._falta = None   # área ainda velha (fora do pedaço visível)
        self.sujo = None     # área refeita desde a última vez que a tela foi pintada (quem pinta zera)

    def pegar(self, doc: Document, vista=None) -> np.ndarray:
        """Imagem final em dia. vista=(x0, y0, x1, y1): basta esse pedaço (o resto fica para depois)."""
        tela = (0, 0, doc.width, doc.height)
        ret = _retrato(doc)
        if self.arr is None or self.arr.shape[:2] != (doc.height, doc.width):
            self.arr = np.zeros((doc.height, doc.width, 4), np.uint8)
            self._falta = tela
            self.versao += 1
        else:
            m = _mudou(self._ret, ret)
            if m == "tudo" or (m and _dissolve(doc)):
                m = tela
            m = cortar(m, tela)
            if m:
                self._falta = juntar(self._falta, m)
                self.versao += 1
        self._ret = ret
        if self._falta:
            f = self._falta
            r = cortar(f, vista) if vista and not _dissolve(doc) else f
            if r:
                self.arr[r[1]:r[3], r[0]:r[2]] = compor(doc, r)
                self.sujo = juntar(self.sujo, r)
                if r == f:
                    self._falta = None
        return self.arr

    def tocar(self, doc: Document, lay: Layer, r):
        """Os pixels de lay mudaram por dentro, só no retângulo r (traço do pincel)."""
        velho = (self._ret or {}).get(lay.id)
        if self.arr is None or velho is None:
            return
        val, novo = velho[0], _valores(lay, velho[0][0])
        if val[:2] + val[4:9] == novo[:2] + novo[4:9]:
            val = novo   # a camada pode ter crescido para caber o traço: a parte nova é transparente
        self._ret[lay.id] = (val, lay.img, lay.mask, lay.bounds())   # o resto da camada continua igual
        r = cortar(tuple(int(v) for v in r), (0, 0, doc.width, doc.height))
        if r:
            self._falta = juntar(self._falta, r)
            self.versao += 1


def reduzir(arr: np.ndarray, k: int) -> np.ndarray:
    if k <= 1 or arr.size == 0:
        return arr
    if arr.ndim == 2:
        return np.asarray(Image.fromarray(arr, "L").reduce(k))
    return np.asarray(Image.fromarray(arr, "RGBA").convert("RGBa").reduce(k).convert("RGBA"))


def caixa(lay):
    """Retângulo de tudo que a camada (ou grupo) desenha."""
    if lay.kind != "group":
        return lay.bounds() if lay.img.size else None
    r = None
    for c in lay.children:
        r = juntar(r, caixa(c))
    return r


def _solta(lay) -> bool:
    """Dá para achatar sozinha e pôr por cima com mesclagem normal sem mudar o resultado?"""
    if lay.blend == "pass":
        return lay.opacity == 255 and lay.fill == 255 and (lay.mask is None or not lay.mask_enabled) and \
            all(_solta(c) and not c.clip for c in lay.children)
    return lay.blend == "norm"


class Arrasto:
    """Quadros da tela enquanto uma camada é arrastada, transformada ou muda de opacidade. O que está abaixo e o que
    está acima dela vira uma imagem pronta; a cada quadro só a camada é refeita. k = redução do documento."""

    def __init__(self, doc: Document, lay: Layer, k: int, reduzidos: dict):
        self.doc, self.lay, self.k = doc, lay, k
        self._red = reduzidos   # {id do array: (array, reduzido)}: serve para o próximo arrasto também
        tops = doc.layers
        i = next(i for i, t in enumerate(tops) if t is lay or (t.kind == "group" and any(c is lay for c in doc.all_layers(t.children))))
        lo, hi = i, i + 1
        while lo > 0 and tops[lo].clip:
            lo -= 1
        while hi < len(tops) and tops[hi].clip:
            hi += 1
        self.abaixo, self.meio, self.acima = tops[:lo], tops[lo:hi], tops[hi:]
        self.junta_acima = all(_solta(t) and (not t.clip or t.blend == "norm") for t in self.acima)
        self.simples = self.junta_acima and len(self.meio) == 1 and self.meio[0] is lay and _solta(lay) and lay.visible
        self.inicio = (lay.x, lay.y)
        self._caixa0 = caixa(lay)
        self._iso = None
        self._vista = None
        self._geral = Composto()
        self.w, self.h = -(-doc.width // k), -(-doc.height // k)

    def reduz(self, arr):
        if self.k == 1:
            return arr
        g = self._red.get(id(arr))
        if g is None or g[0] is not arr:
            g = self._red[id(arr)] = (arr, reduzir(arr, self.k))
        return g[1]

    def aquecer(self):
        """Reduz as camadas em paralelo (só o primeiro quadro paga isso)."""
        if self.k > 1:
            arrs = {id(a): a for c in self.doc.all_layers() if c is not self.lay for a in (c.img, c.mask) if a is not None}
            vivos = set(arrs)
            for i in [i for i in self._red if i not in vivos]:
                del self._red[i]
            list(_pool().map(self.reduz, arrs.values()))

    def _copia(self, items, troca=None):
        k, out = self.k, []
        for lay in items:
            n = Layer.__new__(Layer)
            n.__dict__.update(lay.__dict__)
            if lay is self.lay and troca is not None:
                n.img, n.x, n.y = troca
            else:
                n.img, n.x, n.y = self.reduz(lay.img), round(lay.x / k), round(lay.y / k)
            if lay.mask is not None:
                n.mask, n.mask_x, n.mask_y = self.reduz(lay.mask), round(lay.mask_x / k), round(lay.mask_y / k)
            n.children = self._copia(lay.children, troca)
            out.append(n)
        return out

    def _achata(self, items, vista):
        d = Document(self.w, self.h)
        d.layers = self._copia(items)
        return compor(d, vista, exato=not self.simples)

    def quadro(self, vista, troca=None) -> Image.Image:
        """Pedaço vista=(x0, y0, x1, y1) da tela (em pixels reduzidos). troca=(imagem, x, y): pixels novos da camada,
        também já reduzidos (transformação); sem ela vale a posição atual da camada."""
        x0, y0, x1, y1 = vista
        if self._vista != vista:
            if self._vista is None:
                self.aquecer()
            self._vista = vista
            self._baixo = self._achata(self.abaixo, vista) if self.abaixo else np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
            self._cima = self._achata(self.acima, vista) if self.acima and self.junta_acima else None
            if self.simples:
                self._pil = [None if a is None else Image.fromarray(to_u8(a / 255) if a.dtype != np.uint8 else a, "RGBA")
                             for a in (self._baixo, self._cima)]
            self._camada_baixo = Layer("", self._baixo, x0, y0)
            self._camada_cima = None if self._cima is None else Layer("", self._cima, x0, y0)
        lay = self.lay
        tem_mascara = lay.mask is not None and lay.mask_enabled
        if self.simples and not (troca is not None and tem_mascara):
            im = self._pil[0].copy()
            if troca is not None:
                img, x, y = troca
                m = Image.fromarray(np.ascontiguousarray(img), "RGBA") if img.size else None
            else:
                m, x, y = self._sozinha()
            if m is not None:
                op = lay.opacity * lay.fill / 65025
                if op < 1 and lay.kind != "group":
                    m = m.copy()
                    m.putalpha(m.getchannel("A").point([round(v * op) for v in range(256)]))
                por(im, m, x - x0, y - y0)
            if self._pil[1] is not None:
                im.alpha_composite(self._pil[1])
            return im
        d = Document(self.w, self.h)
        d.layers = [self._camada_baixo, *self._copia(self.meio, troca)]
        d.layers += [self._camada_cima] if self._camada_cima is not None else [] if self.junta_acima else self._copia(self.acima)
        arr = self._geral.pegar(d, vista)
        return Image.fromarray(np.ascontiguousarray(arr[y0:y1, x0:x1]), "RGBA")

    def _sozinha(self):
        """(camada achatada com a máscara dela, x, y na posição de agora)."""
        lay, k = self.lay, self.k
        if self._iso is None:
            c = self._caixa0
            if c is None:
                self._iso = (None, 0, 0)
            elif lay.kind != "group" and (lay.mask is None or not lay.mask_enabled):
                self._iso = (Image.fromarray(np.ascontiguousarray(self.reduz(lay.img)), "RGBA"), c[0], c[1])
            else:
                n = lay.snapshot()   # na posição do começo do arrasto; máscaras andam junto com a camada
                dx, dy = self._andou()
                for it in [n, *self.doc.all_layers(n.children)]:
                    it.x, it.y, it.mask_x, it.mask_y = it.x - dx, it.y - dy, it.mask_x - dx, it.mask_y - dy
                if lay.kind != "group":
                    n.opacity = n.fill = 255   # a opacidade entra a cada quadro
                n.clip = False
                d = Document(1, 1)
                d.layers = [n]
                self._iso = (Image.fromarray(reduzir(compor(d, c), k), "RGBA"), c[0], c[1])
        m, x, y = self._iso
        dx, dy = self._andou()
        return m, round((x + dx) / k), round((y + dy) / k)

    def _andou(self):
        return self.lay.x - self.inicio[0], self.lay.y - self.inicio[1]


def por(im, m, x, y):
    """alpha_composite que aceita posição negativa."""
    a, b = max(0, -x), max(0, -y)
    c, d = min(m.width, im.width - x), min(m.height, im.height - y)
    if c > a and d > b:
        im.alpha_composite(m, (x + a, y + b), (a, b, c, d))


class Transformada:
    """Prévia da transformação livre: uma conta só, direto no tamanho da tela (o custo não cresce com a escala)."""

    def __init__(self, img: np.ndarray):
        self.img, self._r, self._src = img, 0, None

    def quadro(self, t: dict, k: int, vista) -> np.ndarray:
        h, w = self.img.shape[:2]
        r = max(1, min(int(k / max(t["sx"], t["sy"])), w, h))
        if r != self._r:
            self._r, self._src = r, Image.fromarray(np.ascontiguousarray(self.img), "RGBA").convert("RGBa").reduce(r)
        a = np.deg2rad(t["a"])
        c, s = float(np.cos(a)), float(np.sin(a))
        fx = (-1 if t["fh"] else 1) / t["sx"] / r
        fy = (-1 if t["fv"] else 1) / t["sy"] / r
        px, py = vista[0] * k - t["cx"], vista[1] * k - t["cy"]   # canto da vista em volta do centro
        m = (c * k * fx, -s * k * fx, (px * c - py * s) * fx + w / 2 / r,
             s * k * fy, c * k * fy, (px * s + py * c) * fy + h / 2 / r)
        out = self._src.transform((vista[2] - vista[0], vista[3] - vista[1]), Image.AFFINE, m, Image.BILINEAR)
        return np.asarray(out.convert("RGBA"))
