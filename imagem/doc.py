"""Documento com camadas: modelo, composição (modos de mesclagem do Photoshop) e histórico.

Pixels: numpy uint8 HxWx4, alfa reto (não pré-multiplicado). Cada camada tem a própria posição (x, y) e
tamanho, como no Photoshop (mover não corta o que sai da tela).

As fórmulas de mesclagem seguem a referência W3C/PDF; Luz Intensa (Vivid Light), Mistura Sólida (Hard Mix),
Subexposição/Superexposição de Cores usam as variantes "iguais ao Photoshop" do PhotoCraft
(crates/compose/src/psblend.rs, Apache-2.0/MIT, storytold/photocraft).
"""
from __future__ import annotations

import itertools

import numpy as np

_ids = itertools.count(1)

# chave do PSD -> nome em português (ordem do menu do Photoshop)
BLEND_MODES = [
    ("norm", "Normal"), ("diss", "Dissolver"),
    (None, None),
    ("dark", "Escurecer"), ("mul ", "Multiplicação"), ("idiv", "Superexposição de cores"), ("lbrn", "Superexposição linear"),
    ("dkCl", "Cor mais escura"),
    (None, None),
    ("lite", "Clarear"), ("scrn", "Divisão (Screen)"), ("div ", "Subexposição de cores"), ("lddg", "Subexposição linear (Adicionar)"),
    ("lgCl", "Cor mais clara"),
    (None, None),
    ("over", "Sobrepor"), ("sLit", "Luz suave"), ("hLit", "Luz direta"), ("vLit", "Luz brilhante"), ("lLit", "Luz linear"),
    ("pLit", "Luz do pino"), ("hMix", "Mistura sólida"),
    (None, None),
    ("diff", "Diferença"), ("smud", "Exclusão"), ("fsub", "Subtrair"), ("fdiv", "Dividir"),
    (None, None),
    ("hue ", "Matiz"), ("sat ", "Saturação"), ("colr", "Cor"), ("lum ", "Luminosidade"),
]
BLEND_NAMES = {k: v for k, v in BLEND_MODES if k}
GROUP_BLENDS = [("pass", "Passagem")] + [(k, v) for k, v in BLEND_MODES if k]


class Layer:
    def __init__(self, name: str, img: np.ndarray | None, x: int = 0, y: int = 0):
        self.id = next(_ids)
        self.name = name
        self.img = img if img is not None else np.zeros((0, 0, 4), np.uint8)
        self.x, self.y = int(x), int(y)
        self.kind = "pixel"          # pixel | group
        self.children: list[Layer] = []
        self.expanded = True
        self.visible = True
        self.opacity = 255
        self.fill = 255              # "Preenchimento" (afeta só os pixels, não efeitos — aqui igual à opacidade)
        self.blend = "norm"
        self.clip = False
        self.lock_alpha = False
        self.locked = False
        self.mask: np.ndarray | None = None
        self.mask_x = self.mask_y = 0
        self.mask_default = 0
        self.mask_enabled = True
        self.text: dict | None = None   # parâmetros de texto editável (camada de texto deste editor)
        self.note = ""

    # ------------------------------------------------------------ geometria
    @property
    def w(self):
        return self.img.shape[1]

    @property
    def h(self):
        return self.img.shape[0]

    def bounds(self):
        return self.x, self.y, self.x + self.w, self.y + self.h

    def expand_to(self, x0: int, y0: int, x1: int, y1: int):
        """Aumenta a área da camada para incluir o retângulo (transparente onde é novo). Gera novo array."""
        if self.w == 0 or self.h == 0:
            self.img = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
            self.x, self.y = x0, y0
            return
        nx0, ny0 = min(x0, self.x), min(y0, self.y)
        nx1, ny1 = max(x1, self.x + self.w), max(y1, self.y + self.h)
        if (nx0, ny0, nx1, ny1) == self.bounds():
            return
        new = np.zeros((ny1 - ny0, nx1 - nx0, 4), np.uint8)
        new[self.y - ny0:self.y - ny0 + self.h, self.x - nx0:self.x - nx0 + self.w] = self.img
        self.img, self.x, self.y = new, nx0, ny0

    def trim(self):
        """Corta as bordas totalmente transparentes."""
        if self.kind != "pixel" or self.img.size == 0:
            return
        a = self.img[..., 3]
        ys, xs = np.nonzero(a)
        if len(xs) == 0:
            self.img = np.zeros((0, 0, 4), np.uint8)
            return
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        if (x0, y0, x1, y1) != (0, 0, self.w, self.h):
            self.img = self.img[y0:y1, x0:x1].copy()
            self.x += int(x0)
            self.y += int(y0)

    def canvas_rgba(self, w: int, h: int) -> np.ndarray:
        """Pixels da camada no tamanho da tela (o que sai da tela fica de fora)."""
        out = np.zeros((h, w, 4), np.uint8)
        x0, y0 = max(0, self.x), max(0, self.y)
        x1, y1 = min(w, self.x + self.w), min(h, self.y + self.h)
        if x1 > x0 and y1 > y0:
            out[y0:y1, x0:x1] = self.img[y0 - self.y:y1 - self.y, x0 - self.x:x1 - self.x]
        return out

    def set_canvas_rgba(self, arr: np.ndarray):
        self.img = arr
        self.x = self.y = 0

    def mask_canvas(self, w: int, h: int, force: bool = False) -> np.ndarray | None:
        """Máscara no tamanho da tela. force=True devolve mesmo desligada (ou vazia: cor padrão)."""
        if self.mask is None or self.mask.size == 0:
            return np.full((h, w), self.mask_default, np.uint8) if force else None
        if not self.mask_enabled and not force:
            return None
        out = np.full((h, w), self.mask_default, np.uint8)
        mh, mw = self.mask.shape
        x0, y0 = max(0, self.mask_x), max(0, self.mask_y)
        x1, y1 = min(w, self.mask_x + mw), min(h, self.mask_y + mh)
        if x1 > x0 and y1 > y0:
            out[y0:y1, x0:x1] = self.mask[y0 - self.mask_y:y1 - self.mask_y, x0 - self.mask_x:x1 - self.mask_x]
        return out

    # ------------------------------------------------------------ cópia
    def clone(self, deep_pixels: bool = True) -> "Layer":
        n = Layer.__new__(Layer)
        n.__dict__.update(self.__dict__)
        n.id = next(_ids)
        n.img = self.img.copy() if deep_pixels else self.img
        n.mask = None if self.mask is None else (self.mask.copy() if deep_pixels else self.mask)
        n.children = [c.clone(deep_pixels) for c in self.children]
        n.text = dict(self.text) if self.text else None
        return n

    def snapshot(self) -> "Layer":
        """Cópia barata para o histórico: compartilha os arrays (quem edita troca o array em vez de alterar)."""
        n = Layer.__new__(Layer)
        n.__dict__.update(self.__dict__)
        n.children = [c.snapshot() for c in self.children]
        n.text = dict(self.text) if self.text else None
        return n


class Document:
    def __init__(self, width: int, height: int):
        self.width, self.height = int(width), int(height)
        self.layers: list[Layer] = []   # de baixo para cima
        self.dpi = 72.0
        self.warnings: list[str] = []
        self.source_info = ""
        self.resources = b""

    # ------------------------------------------------------------ árvore
    def walk(self, items=None, depth=0, parent=None):
        """(camada, profundidade, lista-mãe) de cima para baixo, como no painel de camadas."""
        items = self.layers if items is None else items
        for lay in reversed(items):
            yield lay, depth, items
            if lay.kind == "group" and lay.expanded:
                yield from self.walk(lay.children, depth + 1, lay)

    def all_layers(self, items=None):
        items = self.layers if items is None else items
        for lay in items:
            yield lay
            if lay.kind == "group":
                yield from self.all_layers(lay.children)

    def find(self, lid: int):
        for lay in self.all_layers():
            if lay.id == lid:
                return lay
        return None

    def parent_list(self, lay: Layer, items=None):
        items = self.layers if items is None else items
        if lay in items:
            return items
        for it in items:
            if it.kind == "group":
                p = self.parent_list(lay, it.children)
                if p is not None:
                    return p
        return None

    def parent_group(self, lay: Layer, items=None, owner=None):
        items = self.layers if items is None else items
        if lay in items:
            return owner
        for it in items:
            if it.kind == "group":
                p = self.parent_group(lay, it.children, it)
                if p is not None or lay in it.children:
                    return p if p is not None else it
        return None

    # ------------------------------------------------------------ histórico
    def snapshot(self):
        return (self.width, self.height, [lay.snapshot() for lay in self.layers])

    def restore(self, snap):
        self.width, self.height, layers = snap
        self.layers = [lay.snapshot() for lay in layers]

    # ------------------------------------------------------------ composição
    def composite(self, skip: Layer | None = None, region=None) -> np.ndarray:
        """Imagem final RGBA uint8. region=(x0, y0, x1, y1) compõe só esse pedaço da tela."""
        x0, y0, x1, y1 = region or (0, 0, self.width, self.height)
        buf = np.zeros((y1 - y0, x1 - x0, 4), np.float32)
        _composite_list(self.layers, buf, x0, y0, skip)
        return to_u8(buf)

    def flatten_rgba(self) -> np.ndarray:
        return self.composite()


# ====================================================================== mesclagem
def to_u8(buf: np.ndarray) -> np.ndarray:
    return (np.clip(buf, 0, 1) * 255 + 0.5).astype(np.uint8)


def _layer_region(lay: Layer, x0, y0, x1, y1):
    """Fatia (float 0..1) da camada dentro da região + posição dentro do buffer."""
    lx0, ly0 = max(x0, lay.x), max(y0, lay.y)
    lx1, ly1 = min(x1, lay.x + lay.w), min(y1, lay.y + lay.h)
    if lx1 <= lx0 or ly1 <= ly0:
        return None
    src = lay.img[ly0 - lay.y:ly1 - lay.y, lx0 - lay.x:lx1 - lay.x].astype(np.float32) / 255
    return src, (ly0 - y0, ly1 - y0, lx0 - x0, lx1 - x0), (lx0, ly0, lx1, ly1)


def _apply_mask(lay: Layer, src: np.ndarray, rect) -> np.ndarray:
    if lay.mask is None or not lay.mask_enabled or lay.mask.size == 0:
        return src
    lx0, ly0, lx1, ly1 = rect
    m = np.full((ly1 - ly0, lx1 - lx0), lay.mask_default, np.uint8)
    mh, mw = lay.mask.shape
    a0, b0 = max(lx0, lay.mask_x), max(ly0, lay.mask_y)
    a1, b1 = min(lx1, lay.mask_x + mw), min(ly1, lay.mask_y + mh)
    if a1 > a0 and b1 > b0:
        m[b0 - ly0:b1 - ly0, a0 - lx0:a1 - lx0] = lay.mask[b0 - lay.mask_y:b1 - lay.mask_y, a0 - lay.mask_x:a1 - lay.mask_x]
    src = src.copy()
    src[..., 3] *= m.astype(np.float32) / 255
    return src


def _composite_list(items, buf, x0, y0, skip=None):
    h, w = buf.shape[:2]
    x1, y1 = x0 + w, y0 + h
    i = 0
    n = len(items)
    while i < n:
        lay = items[i]
        # camadas com recorte (clip) logo acima formam um grupo de recorte com esta como base
        j = i + 1
        clipped = []
        while j < n and items[j].clip:
            clipped.append(items[j])
            j += 1
        if not lay.visible or lay is skip:
            i = j
            continue
        if lay.kind == "group":
            _composite_group(lay, buf, x0, y0, skip)
            for c in clipped:  # recorte em grupo: aproximação, aplica direto
                if c.visible and c is not skip:
                    _composite_layer(c, buf, x0, y0)
        elif clipped:
            # base isolada + camadas recortadas "dentro" do alfa da base
            reg = _layer_region(lay, x0, y0, x1, y1)
            if reg is not None:
                src, (a, b, c_, d), rect = reg
                src = _apply_mask(lay, src, rect)
                base = np.zeros((h, w, 4), np.float32)
                base[a:b, c_:d] = src
                for c in clipped:
                    if not c.visible or c is skip:
                        continue
                    r2 = _layer_region(c, x0, y0, x1, y1)
                    if r2 is None:
                        continue
                    s2, (a2, b2, c2, d2), rect2 = r2
                    s2 = _apply_mask(c, s2, rect2)
                    dst = base[a2:b2, c2:d2]
                    _atop(dst, s2, c.opacity * c.fill / 65025, c.blend)
                _blend_into(buf, base, lay.opacity * lay.fill / 65025, lay.blend)
        else:
            _composite_layer(lay, buf, x0, y0)
        i = j


def _composite_layer(lay, buf, x0, y0):
    h, w = buf.shape[:2]
    reg = _layer_region(lay, x0, y0, x0 + w, y0 + h)
    if reg is None:
        return
    src, (a, b, c, d), rect = reg
    src = _apply_mask(lay, src, rect)
    _blend_into(buf[a:b, c:d], src, lay.opacity * lay.fill / 65025, lay.blend)


def _composite_group(g: Layer, buf, x0, y0, skip):
    op = g.opacity / 255
    h, w = buf.shape[:2]
    gm = None
    if g.mask is not None and g.mask_enabled and g.mask.size:
        full = np.full((h, w), g.mask_default, np.uint8)
        mh, mw = g.mask.shape
        a0, b0 = max(x0, g.mask_x), max(y0, g.mask_y)
        a1, b1 = min(x0 + w, g.mask_x + mw), min(y0 + h, g.mask_y + mh)
        if a1 > a0 and b1 > b0:
            full[b0 - y0:b1 - y0, a0 - x0:a1 - x0] = g.mask[b0 - g.mask_y:b1 - g.mask_y, a0 - g.mask_x:a1 - g.mask_x]
        gm = full.astype(np.float32) / 255
    if g.blend == "pass":
        before = buf.copy()
        _composite_list(g.children, buf, x0, y0, skip)
        k = np.float32(op)
        if gm is not None:
            k = (gm * op)[..., None]
        if gm is not None or op < 1:
            buf[:] = before + (buf - before) * k
    else:
        iso = np.zeros_like(buf)
        _composite_list(g.children, iso, x0, y0, skip)
        if gm is not None:
            iso[..., 3] *= gm
        _blend_into(buf, iso, op, g.blend)


def _atop(dst, src, opacity, mode):
    """Fonte sobre destino sem mudar o alfa do destino (camada recortada)."""
    a_s = src[..., 3:4] * opacity
    cb, cs = dst[..., :3], src[..., :3]
    bm = blend_rgb(mode, cb, cs)
    dst[..., :3] = cb * (1 - a_s) + bm * a_s


def _blend_into(dst: np.ndarray, src: np.ndarray, opacity: float, mode: str):
    """Composição com alfa reto (fórmula geral W3C/PDF, a mesma do PhotoCraft)."""
    a_s = src[..., 3:4] * opacity
    if mode == "diss":  # dissolver: alfa vira 0/1 aleatório
        rnd = np.random.default_rng(1234).random(a_s.shape, dtype=np.float32)
        a_s = (rnd < a_s).astype(np.float32)
        mode = "norm"
    a_b = dst[..., 3:4]
    a_o = a_s + a_b * (1 - a_s)
    cb, cs = dst[..., :3], src[..., :3]
    with np.errstate(divide="ignore", invalid="ignore"):
        if mode == "norm":
            col = (cs * a_s + cb * a_b * (1 - a_s)) / a_o
        else:
            bm = blend_rgb(mode, cb, cs)
            col = ((1 - a_s) * a_b * cb + (1 - a_b) * a_s * cs + a_s * a_b * bm) / a_o
    col = np.where(a_o > 0, col, 0)
    dst[..., :3] = col
    dst[..., 3:4] = a_o


def _lum(c):
    return 0.3 * c[..., 0:1] + 0.59 * c[..., 1:2] + 0.11 * c[..., 2:3]


def _clip_color(c):
    l = _lum(c)
    n = c.min(axis=-1, keepdims=True)
    x = c.max(axis=-1, keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        c = np.where(n < 0, l + (c - l) * l / (l - n), c)
        c = np.where(x > 1, l + (c - l) * (1 - l) / (x - l), c)
    return np.nan_to_num(c)


def _set_lum(c, l):
    return _clip_color(c + (l - _lum(c)))


def _sat(c):
    return c.max(axis=-1, keepdims=True) - c.min(axis=-1, keepdims=True)


def _set_sat(c, s):
    mx = c.max(axis=-1, keepdims=True)
    mn = c.min(axis=-1, keepdims=True)
    rng = mx - mn
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(rng > 0, (c - mn) * s / rng, 0)
    return np.nan_to_num(out)


def blend_rgb(mode: str, cb: np.ndarray, cs: np.ndarray) -> np.ndarray:
    e = 1e-4
    with np.errstate(divide="ignore", invalid="ignore"):
        if mode in ("norm", "pass", "diss"):
            return cs
        if mode == "mul ":
            return cb * cs
        if mode == "scrn":
            return cb + cs - cb * cs
        if mode == "over":
            return blend_rgb("hLit", cs, cb)
        if mode == "dark":
            return np.minimum(cb, cs)
        if mode == "lite":
            return np.maximum(cb, cs)
        if mode == "idiv":  # color burn (Photoshop)
            r = 1 - np.minimum(1, (1 - cb) / np.where(cs > 0, cs, 1))
            r = np.where(cs <= 0, 0, r)
            return np.where(cb >= 1 - e, 1, r)
        if mode == "div ":  # color dodge (Photoshop)
            r = np.minimum(1, cb / np.where(cs < 1, 1 - cs, 1))
            r = np.where(cs >= 1, 1, r)
            return np.where(cb <= e, 0, r)
        if mode == "lbrn":
            return np.maximum(cb + cs - 1, 0)
        if mode == "lddg":
            return np.minimum(cb + cs, 1)
        if mode == "hLit":
            return np.where(cs <= 0.5, cb * 2 * cs, blend_rgb("scrn", cb, 2 * cs - 1))
        if mode == "sLit":
            d = np.where(cb <= 0.25, ((16 * cb - 12) * cb + 4) * cb, np.sqrt(cb))
            return np.where(cs <= 0.5, cb - (1 - 2 * cs) * cb * (1 - cb), cb + (2 * cs - 1) * (d - cb))
        if mode == "vLit":  # vivid light (Photoshop: extremos da fonte vencem)
            lo = np.where(cs <= 0, 0, 1 - np.minimum(1, (1 - cb) / np.where(cs > 0, 2 * cs, 1)))
            hi = np.where(cs >= 1, 1, np.minimum(1, cb / np.where(cs < 1, 2 * (1 - cs), 1)))
            return np.where(cs <= 0.5, lo, hi)
        if mode == "lLit":
            return np.clip(cb + 2 * cs - 1, 0, 1)
        if mode == "pLit":
            return np.where(cs < 0.5, np.minimum(cb, 2 * cs), np.maximum(cb, 2 * cs - 1))
        if mode == "hMix":  # vivid light genérico com limiar (bordas do Photoshop)
            lo = np.where(cb >= 1 - e, 1, np.where(cs <= 0, 0, 1 - np.minimum(1, (1 - cb) / np.where(cs > 0, 2 * cs, 1))))
            hi = np.where(cb <= e, 0, np.where(cs >= 1, 1, np.minimum(1, cb / np.where(cs < 1, 2 * (1 - cs), 1))))
            vl = np.where(cs <= 0.5, lo, hi)
            return (vl >= 0.5 - 1e-6).astype(np.float32)
        if mode == "diff":
            return np.abs(cb - cs)
        if mode == "smud":
            return cb + cs - 2 * cb * cs
        if mode == "fsub":
            return np.maximum(cb - cs, 0)
        if mode == "fdiv":
            r = np.minimum(1, cb / np.where(cs > 0, cs, 1))
            return np.where(cs <= 0, np.where(cb > 0, 1, 0), r)
        if mode == "dkCl":
            return np.where(_lum(cs) < _lum(cb), cs, cb)
        if mode == "lgCl":
            return np.where(_lum(cs) > _lum(cb), cs, cb)
        if mode == "hue ":
            return _set_lum(_set_sat(cs, _sat(cb)), _lum(cb))
        if mode == "sat ":
            return _set_lum(_set_sat(cb, _sat(cs)), _lum(cb))
        if mode == "colr":
            return _set_lum(cs, _lum(cb))
        if mode == "lum ":
            return _set_lum(cb, _lum(cs))
    return cs
