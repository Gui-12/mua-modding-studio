"""Ícones das ferramentas desenhados com o Pillow (não dependem de fonte de ícones instalada)."""
from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageTk

K = 4  # supersample


def _new(n):
    return Image.new("RGBA", (n * K, n * K), (0, 0, 0, 0))


def _line(d, pts, c, w=1.6):
    d.line([(x * K, y * K) for x, y in pts], fill=c, width=int(w * K), joint="curve")


def _draw(name: str, n: int, c, acc):
    im = _new(n)
    d = ImageDraw.Draw(im)
    s = n / 20

    def P(*xy):
        return [(xy[i] * s, xy[i + 1] * s) for i in range(0, len(xy), 2)]

    def box(x0, y0, x1, y1):
        return [x0 * s * K, y0 * s * K, x1 * s * K, y1 * s * K]
    w = 1.5 * s
    if name == "move":
        _line(d, P(10, 2, 10, 18), c, w)
        _line(d, P(2, 10, 18, 10), c, w)
        for a, b in (((10, 2), (0, 1)), ((10, 18), (0, -1)), ((2, 10), (1, 0)), ((18, 10), (-1, 0))):
            x, y = a
            dx, dy = b
            _line(d, P(x - 3 * dy + 3 * dx, y - 3 * dx + 3 * dy, x, y, x + 3 * dy + 3 * dx, y + 3 * dx + 3 * dy), c, w)
    elif name == "marquee":
        for i in range(4):
            _line(d, P(3 + i * 4, 4, 5 + i * 4, 4), c, w)
            _line(d, P(3 + i * 4, 16, 5 + i * 4, 16), c, w)
            _line(d, P(3, 4 + i * 3.4, 3, 6 + i * 3.4), c, w)
            _line(d, P(17, 4 + i * 3.4, 17, 6 + i * 3.4), c, w)
    elif name == "lasso":
        d.ellipse(box(3, 3, 17, 12), outline=c, width=int(w * K))
        _line(d, P(6, 11, 5, 15, 8, 18), c, w)
    elif name == "wand":
        _line(d, P(3, 17, 12, 8), c, w * 1.4)
        for a in range(0, 360, 45):
            r = 3.2 if a % 90 == 0 else 2
            _line(d, P(14, 6, 14 + r * math.cos(math.radians(a)), 6 + r * math.sin(math.radians(a))), acc, w)
    elif name == "crop":
        _line(d, P(5, 1, 5, 15, 19, 15), c, w)
        _line(d, P(1, 5, 15, 5, 15, 19), c, w)
    elif name == "eyedropper":
        _line(d, P(3, 17, 12, 8), c, w * 1.3)
        d.ellipse(box(11, 3, 17, 9), fill=c)
        _line(d, P(10, 6, 14, 10), c, w * 1.6)
    elif name == "brush":
        _line(d, P(17, 2, 9, 11), c, w * 1.3)
        d.ellipse(box(4, 10, 10, 16), fill=c)
        _line(d, P(5, 15, 2, 18), c, w * 1.8)
    elif name == "pencil":
        d.polygon([(x * K, y * K) for x, y in P(15, 2, 18, 5, 7, 16, 3, 17, 4, 13)], outline=c, width=int(w * K))
    elif name == "eraser":
        d.polygon([(x * K, y * K) for x, y in P(11, 3, 18, 10, 10, 18, 3, 11)], outline=c, width=int(w * K))
        d.polygon([(x * K, y * K) for x, y in P(6.5, 7.5, 13.5, 14.5, 10, 18, 3, 11)], fill=c)
    elif name == "bucket":
        d.polygon([(x * K, y * K) for x, y in P(9, 2, 16, 9, 9, 16, 2, 9)], outline=c, width=int(w * K))
        d.ellipse(box(15, 12, 19, 18), fill=acc)
    elif name == "gradient":
        for i in range(14):
            v = int(40 + 200 * i / 13)
            d.rectangle(box(3 + i, 4, 4 + i, 16), fill=(v, v, v, 255))
        d.rectangle(box(3, 4, 17, 16), outline=c, width=int(K * 0.8))
    elif name == "text":
        _line(d, P(4, 4, 16, 4), c, w * 1.4)
        _line(d, P(10, 4, 10, 17), c, w * 1.4)
        _line(d, P(7, 17, 13, 17), c, w)
    elif name == "shape":
        d.rectangle(box(2, 3, 12, 13), outline=c, width=int(w * K))
        d.ellipse(box(8, 8, 18, 18), fill=acc)
    elif name == "clone":
        d.rounded_rectangle(box(3, 12, 17, 17), radius=K * 2, outline=c, width=int(w * K))
        _line(d, P(10, 12, 10, 7), c, w * 1.4)
        d.ellipse(box(6, 2, 14, 8), outline=c, width=int(w * K))
    elif name == "hand":
        for i, x in enumerate((5, 8, 11, 14)):
            top = (6, 3, 3, 5)[i]
            d.rounded_rectangle(box(x - 1.2, top, x + 1.2, 12), radius=K * 1.2, fill=c)
        d.rounded_rectangle(box(4, 9, 16, 18), radius=K * 3, fill=c)
        _line(d, P(4, 13, 2, 9), c, w * 1.4)
    elif name == "zoom":
        d.ellipse(box(2, 2, 13, 13), outline=c, width=int(w * K))
        _line(d, P(12, 12, 18, 18), c, w * 1.6)
    elif name == "swap":
        _line(d, P(4, 6, 14, 6, 14, 14), c, w)
        _line(d, P(12, 12, 14, 14, 16, 12), c, w)
        _line(d, P(6, 4, 4, 6, 6, 8), c, w)
    elif name == "eye":
        d.ellipse(box(2, 6, 18, 14), outline=c, width=int(w * K))
        d.ellipse(box(7.5, 7.5, 12.5, 12.5), fill=c)
    elif name == "folder":
        d.polygon([(x * K, y * K) for x, y in P(2, 5, 8, 5, 10, 7, 18, 7, 18, 16, 2, 16)], outline=c, width=int(w * K))
    elif name == "link":
        _line(d, P(4, 15, 4, 18, 16, 18, 16, 15), c, w)
    elif name == "plus":
        _line(d, P(10, 3, 10, 17), c, w)
        _line(d, P(3, 10, 17, 10), c, w)
    elif name == "trash":
        _line(d, P(3, 5, 17, 5), c, w)
        _line(d, P(8, 5, 8, 3, 12, 3, 12, 5), c, w)
        d.polygon([(x * K, y * K) for x, y in P(5, 5, 15, 5, 14, 18, 6, 18)], outline=c, width=int(w * K))
    elif name == "mask":
        d.rectangle(box(3, 4, 17, 16), outline=c, width=int(w * K))
        d.ellipse(box(6.5, 6.5, 13.5, 13.5), fill=c)
    elif name == "fx":
        _line(d, P(4, 16, 7, 4, 11, 4), c, w)
        _line(d, P(4, 10, 9, 10), c, w)
        _line(d, P(11, 9, 17, 17), acc, w)
        _line(d, P(17, 9, 11, 17), acc, w)
    elif name == "group":
        d.polygon([(x * K, y * K) for x, y in P(2, 5, 8, 5, 10, 7, 18, 7, 18, 16, 2, 16)], fill=c)
    elif name == "adjust":
        d.ellipse(box(3, 3, 17, 17), outline=c, width=int(w * K))
        d.pieslice(box(3, 3, 17, 17), 90, 270, fill=c)
    elif name == "up":
        _line(d, P(4, 13, 10, 7, 16, 13), c, w)
    elif name == "down":
        _line(d, P(4, 7, 10, 13, 16, 7), c, w)
    return im.resize((n, n), Image.LANCZOS)


_cache: dict = {}


def icon(name: str, size: int, color: str, accent: str | None = None):
    key = (name, size, color, accent)
    ph = _cache.get(key)
    if ph is None:
        c = _rgba(color)
        a = _rgba(accent or color)
        ph = ImageTk.PhotoImage(_draw(name, size, c, a))
        _cache[key] = ph
    return ph


def _rgba(h):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255
