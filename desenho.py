"""Cantos arredondados rápidos para o CustomTkinter.

O CustomTkinter monta cada botão, cartão e rótulo com até 18 itens de Canvas (círculos feitos de letras + retângulos) e
refaz a conta de todos a cada mudança de tamanho ou de cor. Numa tela com dezenas de botões isso é o que mais demora.
Aqui o fundo de cada widget vira UMA imagem pronta (Pillow), guardada por tamanho e cores: botões iguais usam a mesma.

Só o caso comum é trocado (retângulo arredondado com borda). Barras, seletores divididos e áreas muito grandes seguem no
desenho original. Sem Pillow nada muda. Os arquivos da biblioteca em vendor/ não são alterados."""
from __future__ import annotations

import math
import tkinter as tk
from collections import OrderedDict

MAX_AREA = 90_000     # px²: acima disto a imagem custaria mais que os itens do Canvas
MAX_CACHE = 500
SS = 4                # os cantos são desenhados 4x maiores e reduzidos (antisserrilhado)
TAG = "mua_fundo"


def _corner(r, bw, bg, inner, border):
    """Quadrado r x r do canto superior esquerdo, já misturado com as cores de verdade."""
    from PIL import Image, ImageDraw
    n = r * SS
    im = Image.new("RGB", (n, n), bg)
    d = ImageDraw.Draw(im)
    d.ellipse((0, 0, 2 * n - 1, 2 * n - 1), fill=border if bw else inner)
    if bw:
        b, ri = bw * SS, max(0, r - bw) * SS
        if ri:
            d.ellipse((b, b, b + 2 * ri - 1, b + 2 * ri - 1), fill=inner)
    return im.resize((r, r), Image.BOX)


def _render(w, h, r, bw, bg, inner, border):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), border if bw else inner)
    if bw and w > 2 * bw and h > 2 * bw:
        ImageDraw.Draw(im).rectangle((bw, bw, w - bw - 1, h - bw - 1), fill=inner)
    if r:
        c = _corner(r, bw, bg, inner, border)
        im.paste(c, (0, 0))
        m = c.transpose(Image.FLIP_LEFT_RIGHT)
        im.paste(m, (w - r, 0))
        im.paste(c.transpose(Image.FLIP_TOP_BOTTOM), (0, h - r))
        im.paste(m.transpose(Image.FLIP_TOP_BOTTOM), (w - r, h - r))
    return im


def _image(root, key):
    cache = root.__dict__.setdefault("_mua_fundos", OrderedDict())
    img = cache.get(key)
    if img is None:
        from PIL import ImageTk
        try:
            pic = _render(*key)
        except ValueError:   # nome de cor que só o Tk conhece
            pic = _render(*key[:4], *("#%02x%02x%02x" % tuple(v >> 8 for v in root.winfo_rgb(c)) for c in key[4:]))
        img = cache[key] = ImageTk.PhotoImage(pic, master=root)
        if len(cache) > MAX_CACHE:   # quem ainda usa guarda a própria referência
            cache.popitem(last=False)
    else:
        cache.move_to_end(key)
    return img


def _later(cv):
    """Junta as mudanças (borda, miolo, fundo, tamanho) e pinta uma vez só, antes do próximo desenho da tela."""
    root = cv._mua_root
    todo = root.__dict__.setdefault("_mua_pintar", {})
    if not todo:
        root.after_idle(lambda: _flush(root))
    todo[cv] = True


def _flush(root):
    todo, root._mua_pintar = root.__dict__.get("_mua_pintar") or {}, {}
    for cv in todo:
        try:
            _paint(root, cv)
        except tk.TclError:   # fechado antes de pintar
            pass


def _paint(root, cv):
    s = cv._mua
    if s is None or s["inner"] is None:
        return
    w, h, r, bw = s["geo"]
    bg = str(cv.cget("bg"))
    border = s["border"] if bw else None
    if w < 1 or h < 1 or (not bw and s["inner"] == bg):   # da cor do fundo: não há o que desenhar
        key = None
    else:
        key = (w, h, r, bw, bg, s["inner"], border or s["inner"])
    if key == s["key"]:
        return
    s["key"] = key
    if key is None:
        s["img"] = None
        return tk.Canvas.itemconfigure(cv, s["item"], image="")
    s["img"] = _image(root, key)
    tk.Canvas.itemconfigure(cv, s["item"], image=s["img"])


def install():
    try:
        import PIL.ImageTk  # noqa: F401
        from customtkinter.windows.widgets.core_rendering.ctk_canvas import CTkCanvas
        from customtkinter.windows.widgets.core_rendering.draw_engine import DrawEngine
    except Exception:  # noqa: BLE001
        return
    if getattr(DrawEngine, "_mua_rapido", False):
        return
    DrawEngine._mua_rapido = True
    CTkCanvas._mua = None
    CTkCanvas._mua_cantos = False
    slow, corners, itemconfig = DrawEngine.draw_rounded_rect_with_border, DrawEngine.draw_background_corners, CTkCanvas.itemconfig

    def draw(self, width, height, corner_radius, border_width, overwrite_preferred_drawing_method=None):
        cv = self._canvas
        if cv._mua_cantos or width * height > MAX_AREA:
            if cv._mua is not None:
                tk.Canvas.delete(cv, TAG)
                cv._mua = None
                slow(self, width, height, corner_radius, border_width, overwrite_preferred_drawing_method)
                return True
            return slow(self, width, height, corner_radius, border_width, overwrite_preferred_drawing_method)
        w = math.floor(width / 2) * 2 if self._round_width_to_even_numbers else round(width)
        h = math.floor(height / 2) * 2 if self._round_height_to_even_numbers else round(height)
        r = max(0, round(min(corner_radius, w / 2, h / 2)))
        geo = (w, h, r, max(0, round(border_width)))
        s = cv._mua
        if s is None:
            cv._mua_root = cv._root()
            tk.Canvas.delete(cv, "inner_parts", "border_parts")   # sobras do desenho original
            item = tk.Canvas.create_image(cv, 0, 0, anchor="nw", tags=(TAG,))
            tk.Canvas.tag_lower(cv, item)
            cv._mua = {"geo": geo, "inner": None, "border": None, "key": 0, "img": None, "item": item}
            return True
        if s["geo"] != geo:
            s["geo"] = geo
            _later(cv)
        return False

    def color(self, tag_or_id, *args, **kw):
        s = self._mua
        if s is not None and tag_or_id in ("inner_parts", "border_parts"):
            c = kw.get("fill")
            if c:
                s["inner" if tag_or_id == "inner_parts" else "border"] = str(c)
            return _later(self)
        return itemconfig(self, tag_or_id, *args, **kw)

    def background_corners(self, *a, **k):
        self._canvas._mua_cantos = True
        return corners(self, *a, **k)

    DrawEngine.draw_rounded_rect_with_border = draw
    DrawEngine.draw_background_corners = background_corners
    CTkCanvas.itemconfig = color
