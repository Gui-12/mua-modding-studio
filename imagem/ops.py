"""Operações de imagem: ajustes, filtros, efeitos de camada (rasterizados), seleção, pincel, balde, degradê, texto.

Tudo trabalha em numpy uint8 RGBA (alfa reto) e devolve arrays NOVOS (o histórico compartilha os antigos).
"""
from __future__ import annotations

import glob
import os

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


# ====================================================================== cor
def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_hex(c) -> str:
    return "#%02x%02x%02x" % tuple(int(v) for v in c[:3])


def _rgb_to_hsv(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = np.max(rgb, axis=-1)
    mn = np.min(rgb, axis=-1)
    d = mx - mn
    h = np.zeros_like(mx)
    with np.errstate(divide="ignore", invalid="ignore"):
        m = d > 0
        rc = np.where(m, (mx - r) / d, 0)
        gc = np.where(m, (mx - g) / d, 0)
        bc = np.where(m, (mx - b) / d, 0)
        h = np.where(r == mx, bc - gc, np.where(g == mx, 2 + rc - bc, 4 + gc - rc))
        h = np.where(m, (h / 6) % 1, 0)
        s = np.where(mx > 0, d / mx, 0)
    return h, s, mx


def _hsv_to_rgb(h, s, v):
    i = np.floor(h * 6).astype(int) % 6
    f = h * 6 - np.floor(h * 6)
    p, q, t = v * (1 - s), v * (1 - s * f), v * (1 - s * (1 - f))
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1)


def _rgb_to_hsl(rgb):
    mx = rgb.max(-1)
    mn = rgb.min(-1)
    l = (mx + mn) / 2
    d = mx - mn
    with np.errstate(divide="ignore", invalid="ignore"):
        s = np.where(d == 0, 0, d / (1 - np.abs(2 * l - 1)))
    h, _, _ = _rgb_to_hsv(rgb)
    return h, np.nan_to_num(s), l


def _hsl_to_rgb(h, s, l):
    c = (1 - np.abs(2 * l - 1)) * s
    hp = h * 6
    x = c * (1 - np.abs(hp % 2 - 1))
    i = np.floor(hp).astype(int) % 6
    z = np.zeros_like(c)
    r = np.choose(i, [c, x, z, z, x, c])
    g = np.choose(i, [x, c, c, x, z, z])
    b = np.choose(i, [z, z, x, c, c, x])
    m = l - c / 2
    return np.stack([r + m, g + m, b + m], axis=-1)


# ====================================================================== ajustes
def _f(img):
    return img[..., :3].astype(np.float32) / 255


def _out(img, rgb):
    o = img.copy()
    o[..., :3] = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)
    return o


def brightness_contrast(img, brightness=0, contrast=0):
    """brightness/contrast em -100..100 (como o Photoshop "não legado")."""
    c = _f(img)
    c = c + brightness / 200
    k = (100 + contrast) / 100
    k = k ** 2 if contrast > 0 else k
    c = (c - 0.5) * k + 0.5
    return _out(img, c)


def hue_saturation(img, hue=0, sat=0, light=0, colorize=False):
    """hue -180..180, sat -100..100, light -100..100."""
    c = _f(img)
    h, s, l = _rgb_to_hsl(c)
    if colorize:
        h = np.full_like(h, ((hue % 360) / 360))
        s = np.full_like(s, max(0, (sat + 100) / 200))
    else:
        h = (h + hue / 360) % 1
        s = np.clip(s * (1 + sat / 100) if sat <= 0 else s + (1 - s) * sat / 100, 0, 1)
    rgb = _hsl_to_rgb(h, s, l)
    if light > 0:
        rgb = rgb + (1 - rgb) * light / 100
    elif light < 0:
        rgb = rgb * (1 + light / 100)
    return _out(img, rgb)


def levels(img, in_black=0, in_white=255, gamma=1.0, out_black=0, out_white=255):
    c = img[..., :3].astype(np.float32)
    c = np.clip((c - in_black) / max(1, in_white - in_black), 0, 1)
    c = c ** (1 / max(0.01, gamma))
    c = out_black / 255 + c * (out_white - out_black) / 255
    return _out(img, c)


def color_balance(img, r=0, g=0, b=0):
    c = _f(img) + np.array([r, g, b], np.float32) / 255
    return _out(img, c)


def invert(img):
    o = img.copy()
    o[..., :3] = 255 - o[..., :3]
    return o


def desaturate(img):
    c = _f(img)
    l = (c.max(-1, keepdims=True) + c.min(-1, keepdims=True)) / 2
    return _out(img, np.repeat(l, 3, -1))


def threshold(img, level=128):
    c = img[..., :3].astype(np.float32)
    l = 0.299 * c[..., 0] + 0.587 * c[..., 1] + 0.114 * c[..., 2]
    v = np.where(l >= level, 1.0, 0.0)[..., None]
    return _out(img, np.repeat(v, 3, -1))


def posterize(img, levels_n=4):
    n = max(2, int(levels_n))
    c = _f(img)
    return _out(img, np.round(c * (n - 1)) / (n - 1))


def vibrance(img, amount=0):
    c = _f(img)
    mx = c.max(-1, keepdims=True)
    avg = c.mean(-1, keepdims=True)
    k = (mx - avg) * (-amount / 100) * 3
    return _out(img, c + (mx - c) * k)


def exposure(img, ev=0.0, gamma=1.0):
    lin = _f(img) ** 2.2 * (2 ** ev)
    return _out(img, np.clip(lin, 0, 1) ** (1 / 2.2 / max(0.05, gamma)))


def gradient_map(img, c1, c2):
    c = _f(img)
    l = (0.299 * c[..., 0] + 0.587 * c[..., 1] + 0.114 * c[..., 2])[..., None]
    a = np.array(c1, np.float32) / 255
    b = np.array(c2, np.float32) / 255
    return _out(img, a + (b - a) * l)


def channel_mixer_swap(img, order="rgb"):
    idx = ["rgb".index(ch) for ch in order]
    o = img.copy()
    o[..., :3] = img[..., idx]
    return o


def channel_mixer(img, rows, mono=False):
    """rows: 3 linhas (saída R, G, B) de (% de R, % de G, % de B, constante %). mono: a 1ª linha vale para os três."""
    m = np.array(rows, np.float32) / 100
    if mono:
        m = np.repeat(m[:1], 3, 0)
    return _out(img, _f(img) @ m[:, :3].T + m[:, 3])


# ------------------------------------------------------------------ corresponder cor (média e desvio em Lab, D65)
_XYZ = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]], np.float32)
_WHITE = _XYZ.sum(1)
_XYZ_INV = np.linalg.inv(_XYZ)
_LIN = np.array([v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in np.arange(256) / 255], np.float32)


def rgb_to_lab(img) -> np.ndarray:
    """Pixels uint8 RGB(A) -> Lab float32."""
    xyz = _LIN[img[..., :3]] @ _XYZ.T / _WHITE
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab_to_rgb(lab) -> np.ndarray:
    """Lab -> RGB 0..1 (o que sai da faixa é cortado)."""
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f > 0.206893, f ** 3, (f - 16 / 116) / 7.787) * _WHITE
    lin = np.clip(xyz @ _XYZ_INV.T, 0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)


def lab_hex(lab) -> str:
    return rgb_hex(lab_to_rgb(np.array(lab, np.float32)) * 255 + 0.5)


def color_stats(img, sel=None, lab=None) -> dict | None:
    """Média e desvio das cores em Lab. Transparência (e o que está fora de sel) não conta; None se não sobrar nada."""
    w = img[..., 3].astype(np.float64)
    if sel is not None:
        w = w * sel / 255
    total = w.sum()
    if total <= 0:
        return None
    lab = rgb_to_lab(img) if lab is None else lab
    mean = np.einsum("yx,yxc->c", w, lab) / total
    var = np.einsum("yx,yxc->c", w, (lab - mean) ** 2) / total
    return {"mean": [round(float(v), 4) for v in mean], "std": [round(float(v), 4) for v in np.sqrt(var)]}


def match_color(img, src: dict, dst: dict, lum=100, color=100, fade=0, neutralize=False, lab=None):
    """Leva o tom de src (color_stats da origem) para img, cujas cores atuais são dst. lum/color em %, fade 0..100."""
    lab = rgb_to_lab(img) if lab is None else lab
    ms, md = np.array(src["mean"], np.float32), np.array(dst["mean"], np.float32)
    # imagem quase lisa: limita o ganho para não transformar ruído em manchas
    k = np.minimum(np.array(src["std"], np.float32) / np.maximum(np.array(dst["std"], np.float32), 1e-3), 4)
    if neutralize:
        ms[1:] = 0
    out = ((lab - md) * k + ms) * np.array([lum, color, color], np.float32) / 100
    f = fade / 100
    return _out(img, lab_to_rgb(out) * (1 - f) + _f(img) * f)


# ====================================================================== filtros (PIL, cuidando do alfa)
def _premul_filter(img, flt):
    """Aplica um filtro PIL em RGBA sem "sangrar" cor de pixels transparentes."""
    if img.size == 0:
        return img
    a = img[..., 3:4].astype(np.float32) / 255
    pm = np.concatenate([img[..., :3].astype(np.float32) * a, a * 255], -1)
    pm8 = np.clip(pm + 0.5, 0, 255).astype(np.uint8)
    im = Image.fromarray(pm8, "RGBA").filter(flt)
    r = np.asarray(im).astype(np.float32)
    na = r[..., 3:4] / 255
    with np.errstate(divide="ignore", invalid="ignore"):
        rgb = np.where(na > 0, r[..., :3] / na, 0)
    return np.dstack([np.clip(rgb + 0.5, 0, 255).astype(np.uint8), r[..., 3].astype(np.uint8)])


def gaussian_blur(img, radius=2.0):
    return _premul_filter(img, ImageFilter.GaussianBlur(radius))


def box_blur(img, radius=2):
    return _premul_filter(img, ImageFilter.BoxBlur(radius))


def motion_blur(img, length=10, angle=0.0):
    n = max(1, int(length))
    acc = np.zeros(img.shape, np.float32)
    rad = np.deg2rad(angle)
    from PIL import ImageChops as _c  # noqa: F401
    for i in range(n):
        t = i - (n - 1) / 2
        dx, dy = int(round(np.cos(rad) * t)), int(round(-np.sin(rad) * t))
        acc += np.roll(np.roll(img.astype(np.float32), dy, 0), dx, 1)
    return np.clip(acc / n + 0.5, 0, 255).astype(np.uint8)


def unsharp(img, radius=2.0, percent=100, threshold_=0):
    im = Image.fromarray(img, "RGBA")
    rgb = im.convert("RGB").filter(ImageFilter.UnsharpMask(radius, int(percent), int(threshold_)))
    o = img.copy()
    o[..., :3] = np.asarray(rgb)
    return o


def median(img, size=3):
    size = max(3, int(size) | 1)
    return _premul_filter(img, ImageFilter.MedianFilter(size))


def add_noise(img, amount=10, mono=True, seed=7):
    rng = np.random.default_rng(seed)
    shape = img.shape[:2] + ((1,) if mono else (3,))
    n = rng.normal(0, amount * 2.55, shape).astype(np.float32)
    c = img[..., :3].astype(np.float32) + n
    o = img.copy()
    o[..., :3] = np.clip(c, 0, 255).astype(np.uint8)
    return o


def pixelate(img, cell=8):
    cell = max(1, int(cell))
    h, w = img.shape[:2]
    im = Image.fromarray(img, "RGBA")
    sm = im.resize((max(1, w // cell), max(1, h // cell)), Image.BOX)
    return np.asarray(sm.resize((w, h), Image.NEAREST)).copy()


def emboss(img):
    im = Image.fromarray(img, "RGBA")
    rgb = im.convert("RGB").filter(ImageFilter.EMBOSS)
    o = img.copy()
    o[..., :3] = np.asarray(rgb)
    return o


def find_edges(img):
    im = Image.fromarray(img, "RGBA")
    rgb = ImageChops.invert(im.convert("RGB").filter(ImageFilter.FIND_EDGES))
    o = img.copy()
    o[..., :3] = np.asarray(rgb)
    return o


# ====================================================================== efeitos de camada (viram camadas/pixels)
def _dilate(alpha: np.ndarray, r: int) -> np.ndarray:
    """Dilata o alfa num raio r (disco), com borda suave."""
    if r <= 0:
        return alpha
    im = Image.fromarray(alpha, "L")
    # distância aproximada: aplica MaxFilter em passos (quadrado+cruz alternados ≈ disco)
    left = r
    while left > 0:
        s = min(left, 6)
        im = im.filter(ImageFilter.MaxFilter(2 * s + 1))
        left -= s
    return np.asarray(im.filter(ImageFilter.GaussianBlur(0.6))).copy()


def _erode(alpha, r):
    return 255 - _dilate(255 - alpha, r)


def pad(img: np.ndarray, n: int) -> np.ndarray:
    if n <= 0:
        return img
    return np.pad(img, ((n, n), (n, n), (0, 0)))


def stroke(img, size=3, color=(0, 0, 0), position="outside", opacity=255):
    """Contorno (traço). Devolve (pixels, deslocamento) — a camada cresce 'size' px para cada lado."""
    n = int(size) + 2
    p = pad(img, n)
    a = p[..., 3]
    if position == "outside":
        ring = np.clip(_dilate(a, int(size)).astype(np.int16) - a, 0, 255).astype(np.uint8)
        under = True
    elif position == "inside":
        ring = np.clip(a.astype(np.int16) - _erode(a, int(size)), 0, 255).astype(np.uint8)
        under = False
    else:
        half = max(1, int(size) // 2)
        ring = np.clip(_dilate(a, half).astype(np.int16) - _erode(a, half), 0, 255).astype(np.uint8)
        under = False
    ring = (ring.astype(np.float32) * opacity / 255).astype(np.uint8)
    st = np.zeros_like(p)
    st[..., :3] = color
    st[..., 3] = ring
    if under:
        out = over(st, p)
    else:
        out = over(p, st)
    return out, n


def drop_shadow(img, dx=4, dy=4, blur=4, color=(0, 0, 0), opacity=180, spread=0):
    """Sombra projetada como imagem separada (mesmo tamanho que a camada + margem). Devolve (pixels, margem)."""
    n = int(abs(dx) + abs(dy) + blur * 3 + spread + 2)
    p = pad(img, n)
    a = p[..., 3]
    if spread:
        a = _dilate(a, int(spread))
    a = np.roll(np.roll(a, int(dy), 0), int(dx), 1)
    im = Image.fromarray(a, "L")
    if blur > 0:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    a = (np.asarray(im).astype(np.float32) * opacity / 255).astype(np.uint8)
    sh = np.zeros_like(p)
    sh[..., :3] = color
    sh[..., 3] = a
    return sh, n


def outer_glow(img, size=8, color=(255, 255, 160), opacity=200, spread=0):
    return drop_shadow(img, 0, 0, size, color, opacity, spread)


def inner_shadow(img, dx=3, dy=3, blur=4, color=(0, 0, 0), opacity=160):
    a = img[..., 3]
    inv = 255 - a
    inv = np.roll(np.roll(inv, int(dy), 0), int(dx), 1)
    im = Image.fromarray(inv, "L").filter(ImageFilter.GaussianBlur(blur))
    sa = np.asarray(im).astype(np.float32) / 255 * (a.astype(np.float32) / 255) * opacity / 255
    sh = np.zeros_like(img)
    sh[..., :3] = color
    sh[..., 3] = (sa * 255).astype(np.uint8)
    out = over(img, sh)
    out[..., 3] = img[..., 3]
    return out


def color_overlay(img, color, opacity=255):
    o = img.copy()
    k = opacity / 255
    o[..., :3] = (img[..., :3] * (1 - k) + np.array(color, np.float32) * k + 0.5).astype(np.uint8)
    return o


def bevel(img, depth=3, angle=120, highlight=(255, 255, 255), shadow=(0, 0, 0), opacity=180):
    """Chanfro simples: relevo pelo gradiente do alfa desfocado."""
    a = Image.fromarray(img[..., 3], "L").filter(ImageFilter.GaussianBlur(max(1, depth)))
    a = np.asarray(a).astype(np.float32) / 255
    gy, gx = np.gradient(a)
    rad = np.deg2rad(angle)
    lx, ly = np.cos(rad), -np.sin(rad)
    shade = -(gx * lx + gy * ly) * depth * 6
    shade = np.clip(shade, -1, 1)
    hl = np.clip(shade, 0, 1)[..., None] * opacity / 255
    sd = np.clip(-shade, 0, 1)[..., None] * opacity / 255
    c = img[..., :3].astype(np.float32)
    c = c * (1 - hl) + np.array(highlight, np.float32) * hl
    c = c * (1 - sd) + np.array(shadow, np.float32) * sd
    o = img.copy()
    o[..., :3] = np.clip(c + 0.5, 0, 255).astype(np.uint8)
    return o


def over(top: np.ndarray, bottom: np.ndarray) -> np.ndarray:
    """top sobre bottom (mesmo tamanho), alfa reto."""
    ta = top[..., 3:4].astype(np.float32) / 255
    ba = bottom[..., 3:4].astype(np.float32) / 255
    oa = ta + ba * (1 - ta)
    with np.errstate(divide="ignore", invalid="ignore"):
        c = (top[..., :3] * ta + bottom[..., :3] * ba * (1 - ta)) / oa
    c = np.where(oa > 0, c, 0)
    return np.dstack([np.clip(c + 0.5, 0, 255).astype(np.uint8), (oa[..., 0] * 255 + 0.5).astype(np.uint8)])


# ====================================================================== transformação
def resample_name(name: str):
    return {"Vizinho mais próximo": Image.NEAREST, "Bilinear": Image.BILINEAR, "Bicúbico": Image.BICUBIC,
            "Lanczos": Image.LANCZOS}.get(name, Image.LANCZOS)


def resize(img, w, h, method=Image.LANCZOS):
    if img.size == 0:
        return img
    return _premul_pil(img, lambda im: im.resize((max(1, int(w)), max(1, int(h))), method))


def _premul_pil(img, fn):
    a = img[..., 3:4].astype(np.float32) / 255
    pm = np.concatenate([img[..., :3].astype(np.float32) * a, a * 255], -1)
    im = Image.fromarray(np.clip(pm + 0.5, 0, 255).astype(np.uint8), "RGBA")
    r = np.asarray(fn(im)).astype(np.float32)
    na = r[..., 3:4] / 255
    with np.errstate(divide="ignore", invalid="ignore"):
        rgb = np.where(na > 0, r[..., :3] / na, 0)
    return np.dstack([np.clip(rgb + 0.5, 0, 255).astype(np.uint8), r[..., 3].astype(np.uint8)])


def transform(img, sx=1.0, sy=1.0, angle=0.0, flip_h=False, flip_v=False, method=Image.BICUBIC):
    """Escala, gira (graus, anti-horário) e espelha em volta do centro. Devolve (pixels, dx, dy) do novo canto."""
    if img.size == 0:
        return img, 0, 0
    h, w = img.shape[:2]
    nw, nh = max(1, int(round(w * abs(sx)))), max(1, int(round(h * abs(sy))))
    out = resize(img, nw, nh, method) if (nw, nh) != (w, h) else img
    if flip_h:
        out = out[:, ::-1]
    if flip_v:
        out = out[::-1]
    if angle % 360:
        out = _premul_pil(np.ascontiguousarray(out), lambda im: im.rotate(angle, method if method != Image.LANCZOS else Image.BICUBIC, expand=True))
    oh, ow = out.shape[:2]
    return np.ascontiguousarray(out), (w - ow) / 2, (h - oh) / 2


# ====================================================================== seleção
def sel_rect(w, h, x0, y0, x1, y1):
    m = np.zeros((h, w), np.uint8)
    x0, x1 = sorted((int(x0), int(x1)))
    y0, y1 = sorted((int(y0), int(y1)))
    m[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = 255
    return m


def sel_ellipse(w, h, x0, y0, x1, y1):
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    k = 4
    im = Image.new("L", (w * k, h * k), 0)
    ImageDraw.Draw(im).ellipse((x0 * k, y0 * k, x1 * k - 1, y1 * k - 1), fill=255)
    return np.asarray(im.resize((w, h), Image.BOX)).copy()


def sel_polygon(w, h, pts):
    if len(pts) < 3:
        return np.zeros((h, w), np.uint8)
    k = 4
    im = Image.new("L", (w * k, h * k), 0)
    ImageDraw.Draw(im).polygon([(x * k, y * k) for x, y in pts], fill=255)
    return np.asarray(im.resize((w, h), Image.BOX)).copy()


def combine(old, new, how):
    if old is None or how == "new":
        return new
    if how == "add":
        return np.maximum(old, new)
    if how == "sub":
        return np.minimum(old, 255 - new)
    if how == "and":
        return np.minimum(old, new)
    return new


def sel_grow(m, r):
    return _dilate(m, int(r)) if r > 0 else _erode(m, int(-r))


def sel_feather(m, r):
    return np.asarray(Image.fromarray(m, "L").filter(ImageFilter.GaussianBlur(r))).copy()


def sel_bbox(m):
    if m is None:
        return None
    ys = np.flatnonzero(m.any(axis=1))
    if len(ys) == 0:
        return None
    xs = np.flatnonzero(m[ys[0]:ys[-1] + 1].any(axis=0))
    return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1


def sel_from_alpha(img_canvas):
    return img_canvas[..., 3].copy()


def region_mask(img: np.ndarray, x: int, y: int, tol: int = 32, contiguous: bool = True, use_alpha: bool = True) -> np.ndarray:
    """Região com cor parecida com a do ponto (x, y): varinha mágica e balde de tinta."""
    h, w = img.shape[:2]
    if not (0 <= x < w and 0 <= y < h):
        return np.zeros((h, w), np.uint8)
    seed = img[y, x].astype(np.int16)
    ch = 4 if use_alpha else 3
    diff = np.abs(img[..., :ch].astype(np.int16) - seed[:ch]).max(-1)
    inside = (diff <= tol).astype(np.uint8) * 255
    if not contiguous:
        return inside
    im = Image.fromarray(inside, "L").copy()  # Pillow 13: fromarray é só leitura; floodfill precisa de cópia
    ImageDraw.floodfill(im, (x, y), 128, thresh=0)
    return (np.asarray(im) == 128).astype(np.uint8) * 255


# ====================================================================== pincel
def brush_stamp(diameter: float, hardness: float) -> np.ndarray:
    """Máscara float (0..1) de um carimbo redondo; hardness 0..1."""
    d = max(1.0, float(diameter))
    r = d / 2
    n = int(np.ceil(d)) + 2
    c = (n - 1) / 2
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    dist = np.sqrt((xx - c) ** 2 + (yy - c) ** 2)
    hard = min(0.999, max(0.0, hardness))
    inner = r * hard
    if r <= 1.0:
        a = np.clip(r + 0.5 - dist, 0, 1)
    else:
        a = np.clip((r - dist) / max(0.75, r - inner), 0, 1)
        if hard < 1:
            a = a * a * (3 - 2 * a)  # suave
    return a.astype(np.float32)


class Stroke:
    """Um traço do pincel/borracha: acumula cobertura (máximo) e recalcula a camada a partir do original."""

    def __init__(self, base: np.ndarray, color, diameter, hardness, opacity, flow=1.0, erase=False,
                 sel: np.ndarray | None = None, lock_alpha=False, ox=0, oy=0, mode="norm", src: np.ndarray | None = None):
        self.base = base
        self.src = src  # carimbo: pixels de origem (mesmo tamanho que base) no lugar da cor
        self.h, self.w = base.shape[:2]
        self.cov = np.zeros((self.h, self.w), np.float32)
        self.color = np.array(color[:3], np.float32)
        self.stamp = brush_stamp(diameter, hardness) * flow
        self.opacity = opacity
        self.erase = erase
        self.sel = sel
        self.lock_alpha = lock_alpha
        self.ox, self.oy = ox, oy   # posição da camada na tela (seleção está em coordenadas da tela)
        self.spacing = max(0.5, diameter * 0.15)
        self.last = None
        self.out = base.copy()

    def dab(self, x: float, y: float):
        s = self.stamp
        n = s.shape[0]
        x0 = int(round(x - (n - 1) / 2))
        y0 = int(round(y - (n - 1) / 2))
        a0, b0 = max(0, x0), max(0, y0)
        a1, b1 = min(self.w, x0 + n), min(self.h, y0 + n)
        if a1 <= a0 or b1 <= b0:
            return None
        sub = s[b0 - y0:b1 - y0, a0 - x0:a1 - x0]
        np.maximum(self.cov[b0:b1, a0:a1], sub, out=self.cov[b0:b1, a0:a1])
        return a0, b0, a1, b1

    def to(self, x: float, y: float):
        """Continua o traço até (x, y) (coordenadas da camada). Devolve a caixa alterada."""
        boxes = []
        if self.last is None:
            boxes.append(self.dab(x, y))
        else:
            lx, ly = self.last
            d = float(np.hypot(x - lx, y - ly))
            steps = max(1, int(d / self.spacing))
            for i in range(1, steps + 1):
                t = i / steps
                boxes.append(self.dab(lx + (x - lx) * t, ly + (y - ly) * t))
        self.last = (x, y)
        boxes = [b for b in boxes if b]
        if not boxes:
            return None
        bx = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
        self._render(bx)
        return bx

    def _render(self, box):
        a0, b0, a1, b1 = box
        cov = self.cov[b0:b1, a0:a1] * self.opacity
        if self.sel is not None:
            sh, sw = self.sel.shape
            s = np.zeros_like(cov)
            sx0, sy0 = a0 + self.ox, b0 + self.oy
            c0, d0 = max(0, sx0), max(0, sy0)
            c1, d1 = min(sw, sx0 + (a1 - a0)), min(sh, sy0 + (b1 - b0))
            if c1 > c0 and d1 > d0:
                s[d0 - sy0:d1 - sy0, c0 - sx0:c1 - sx0] = self.sel[d0:d1, c0:c1].astype(np.float32) / 255
            cov = cov * s
        base = self.base[b0:b1, a0:a1].astype(np.float32)
        k = cov[..., None]
        color = self.color
        if self.src is not None:
            sp = self.src[b0:b1, a0:a1].astype(np.float32)
            color = sp[..., :3]
            k = k * sp[..., 3:4] / 255
        if self.erase:
            out = base.copy()
            out[..., 3:4] = base[..., 3:4] * (1 - k)
        else:
            ba = base[..., 3:4] / 255
            if self.lock_alpha:
                out = base.copy()
                out[..., :3] = base[..., :3] * (1 - k) + color * k
            else:
                oa = k + ba * (1 - k)
                with np.errstate(divide="ignore", invalid="ignore"):
                    col = (color * k + base[..., :3] * ba * (1 - k)) / oa
                col = np.where(oa > 0, col, 0)
                out = np.concatenate([col, oa * 255], -1)
        self.out[b0:b1, a0:a1] = np.clip(out + 0.5, 0, 255).astype(np.uint8)


# ====================================================================== preencher / degradê
def fill_mask(img, mask: np.ndarray, color, opacity=1.0, lock_alpha=False):
    """Pinta 'color' em img onde mask (0..255) indica. img e mask do mesmo tamanho."""
    k = mask.astype(np.float32)[..., None] / 255 * opacity
    base = img.astype(np.float32)
    col = np.array(color[:3], np.float32)
    if lock_alpha:
        out = base.copy()
        out[..., :3] = base[..., :3] * (1 - k) + col * k
    else:
        ba = base[..., 3:4] / 255
        oa = k + ba * (1 - k)
        with np.errstate(divide="ignore", invalid="ignore"):
            c = (col * k + base[..., :3] * ba * (1 - k)) / oa
        c = np.where(oa > 0, c, 0)
        out = np.concatenate([c, oa * 255], -1)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def gradient(w, h, x0, y0, x1, y1, c0, c1, kind="linear", a0=255, a1=255, reverse=False):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) + 0.5
    dx, dy = x1 - x0, y1 - y0
    L = max(1e-6, float(np.hypot(dx, dy)))
    if kind == "radial":
        t = np.sqrt((xx - x0) ** 2 + (yy - y0) ** 2) / L
    elif kind == "reflected":
        t = np.abs(((xx - x0) * dx + (yy - y0) * dy) / (L * L))
    elif kind == "angle":
        t = ((np.arctan2(yy - y0, xx - x0) - np.arctan2(dy, dx)) / (2 * np.pi)) % 1
    elif kind == "diamond":
        ux, uy = dx / L, dy / L
        t = (np.abs((xx - x0) * ux + (yy - y0) * uy) + np.abs(-(xx - x0) * uy + (yy - y0) * ux)) / L
    else:
        t = ((xx - x0) * dx + (yy - y0) * dy) / (L * L)
    t = np.clip(t, 0, 1)
    if reverse:
        t = 1 - t
    t = t[..., None]
    c0 = np.array(list(c0[:3]) + [a0], np.float32)
    c1 = np.array(list(c1[:3]) + [a1], np.float32)
    return np.clip(c0 + (c1 - c0) * t + 0.5, 0, 255).astype(np.uint8)


# ====================================================================== formas
def shape_layer(w, h, kind, x0, y0, x1, y1, fill=None, outline=None, width=0, radius=0):
    """Desenha uma forma com anti-alias (supersample 4x). Devolve RGBA do tamanho da tela."""
    k = 4
    im = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if kind != "line":
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
    box = [x0 * k, y0 * k, x1 * k - 1, y1 * k - 1]
    f = tuple(fill) + (255,) if fill is not None else None
    o = tuple(outline) + (255,) if outline is not None and width > 0 else None
    wd = int(width * k)
    if kind == "rect":
        d.rectangle(box, fill=f, outline=o, width=wd)
    elif kind == "round":
        d.rounded_rectangle(box, radius=radius * k, fill=f, outline=o, width=wd)
    elif kind == "ellipse":
        d.ellipse(box, fill=f, outline=o, width=wd)
    elif kind == "line":
        d.line([x0 * k, y0 * k, x1 * k, y1 * k], fill=(o or f or (0, 0, 0, 255)), width=max(k, wd))
    return np.asarray(im.resize((w, h), Image.BOX)).copy()


# ====================================================================== texto
_FONT_CACHE: dict | None = None


def font_list() -> dict[str, str]:
    """Nome da fonte -> arquivo (fontes do Windows e do usuário)."""
    global _FONT_CACHE
    if _FONT_CACHE is not None:
        return _FONT_CACHE
    dirs = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
    out = {}
    for d in dirs:
        for p in glob.glob(os.path.join(d, "*.tt[fc]")) + glob.glob(os.path.join(d, "*.otf")):
            try:
                f = ImageFont.truetype(p, 12)
                fam, style = f.getname()
                name = fam if style in ("Regular", "Normal", "Book", "Roman") else f"{fam} {style}"
                out.setdefault(name, p)
            except Exception:
                continue
    _FONT_CACHE = dict(sorted(out.items(), key=lambda kv: kv[0].lower()))
    return _FONT_CACHE


def render_text(t: dict) -> np.ndarray:
    """Camada de texto: t = text, font, size, color, stroke, stroke_color, align, spacing, tracking."""
    fonts = font_list()
    path = fonts.get(t.get("font", "Arial")) or fonts.get("Arial") or next(iter(fonts.values()), None)
    size = max(1, int(t.get("size", 32)))
    try:
        font = ImageFont.truetype(path, size) if path else ImageFont.load_default()
    except Exception:
        font = ImageFont.load_default()
    text = t.get("text", "") or " "
    sw = int(t.get("stroke", 0))
    spacing = int(t.get("spacing", 4))
    dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    bb = dummy.multiline_textbbox((0, 0), text, font=font, spacing=spacing, stroke_width=sw, align=t.get("align", "left"))
    w, h = bb[2] - bb[0] + 4, bb[3] - bb[1] + 4
    im = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = tuple(t.get("color", (255, 255, 255)))[:3] + (255,)
    scol = tuple(t.get("stroke_color", (0, 0, 0)))[:3] + (255,)
    d.multiline_text((2 - bb[0], 2 - bb[1]), text, font=font, fill=col, spacing=spacing, stroke_width=sw,
                     stroke_fill=scol, align=t.get("align", "left"))
    arr = np.asarray(im).copy()
    if t.get("shadow"):
        sh, n = drop_shadow(arr, 2, 2, 2, (0, 0, 0), 200)
        arr = over(pad(arr, n), sh)
    return arr


# ====================================================================== máscara HUD
def circle_mask(w, h, inset=0.0, soft=1.0):
    k = 4
    im = Image.new("L", (w * k, h * k), 0)
    i = inset * k
    ImageDraw.Draw(im).ellipse((i, i, w * k - 1 - i, h * k - 1 - i), fill=255)
    im = im.resize((w, h), Image.BOX)
    if soft > 1:
        im = im.filter(ImageFilter.GaussianBlur(soft / 2))
    return np.asarray(im).copy()
