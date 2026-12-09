"""Linha do tempo do Move tester: régua em segundos, trilhas (Golpes, Dano, Efeitos, Sons, Outros) e a agulha.

  tl = Timeline(pai, on_seek=lambda t: ..., on_pick=lambda item: ...)
  tl.set_data(duração, [(nome, tipo_cor, [(t0, t1, rótulo, dica, dado), ...]), ...])
  tl.set_time(t, follow=True)
  tl.zoom_by(1.5) / tl.zoom_fit()

Clique numa barra: seleciona e pula para o começo dela. Clique/arraste no vazio ou na régua: muda o tempo.
Barras com evento (6º elemento da linha, dentro do golpe) podem ser ARRASTADAS para os lados: on_move(item, novo_t0).
Botão direito: on_menu(item ou None, tempo, x_root, y_root).
Ctrl+roda: zoom no ponto do mouse. Roda: anda para os lados (com zoom).
"""
from __future__ import annotations

import math
import tkinter as tk
import tkinter.font as tkfont

import theme as th

KIND_COLORS = {"step": "ERR", "atk": "AMBER", "fx": "OK", "wpn": "PINK", "snd": "PURPLE", "mov": "SYN_KEY"}


def _color(kind: str) -> str:
    return getattr(th, KIND_COLORS.get(kind, "ACCENT"), th.ACCENT)


def _lum(hexc: str) -> float:
    h = hexc.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


class Item:
    __slots__ = ("t0", "t1", "label", "tip", "data", "kind", "lane", "track", "ev")

    def __init__(self, t0, t1, label, tip, data, kind, track, ev=None):
        self.t0, self.t1, self.label, self.tip, self.data, self.kind, self.track = t0, t1, label, tip, data, kind, track
        self.lane = 0
        self.ev = ev  # evento (trigger) que gerou a barra: arrastável


class Timeline(tk.Canvas):
    MAX_LANES = 6
    MIN_H, MAX_H = 120, 700

    def __init__(self, parent, on_seek=None, on_pick=None, bg=None, on_move=None, on_menu=None):
        bg = bg or th.PANEL
        # altura escolhida pelo usuário (puxador em cima); trocar de golpe não mexe no layout da janela.
        # Muitas trilhas: as linhas encolhem até um mínimo legível e o resto rola (roda do mouse)
        self.fixed_h = th.px(196)
        self.vofs = 0            # rolagem vertical das trilhas (pixels)
        super().__init__(parent, bg=bg, highlightthickness=0, borderwidth=0, height=self.fixed_h)
        self.bgc = bg
        self.on_seek, self.on_pick = on_seek, on_pick
        self.on_move, self.on_menu = on_move, on_menu
        self._mv = None          # arrasto de barra: [item, x inicial, t0, t1, mexeu?]
        self.snap = 1 / 60       # arrasto anda de 1/60 s (Shift = livre)
        self.duration = 1.0
        self.tracks: list[tuple[str, str, list[Item]]] = []
        self.items: list[Item] = []
        self.t = 0.0
        self.zoom = 1.0          # 1 = cabe tudo
        self.offset = 0.0        # tempo no começo da área visível
        self.sel: Item | None = None
        self._ids: dict[int, Item] = {}
        self._drag = False
        self._tip_job = None
        self._tip_item = None
        self.gutter = th.px(78)
        self.ruler = th.px(22)
        self.row = th.px(20)
        self._row = self.row     # altura de cada linha de barras (encolhe para caber na altura fixa)
        self.font = tkfont.Font(font=th.UI_XS)
        self.font_b = tkfont.Font(font=th.UI_SB)
        self.bind("<Configure>", lambda e: (self._fit_rows(), self.redraw()))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Button-3>", self._menu)
        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Shift-MouseWheel>", self._hwheel)
        self.bind("<Motion>", self._hover)
        self.bind("<Leave>", lambda e: self._hide_tip())

    # ---- dados ------------------------------------------------------------------
    def set_data(self, duration: float, tracks, keep_view: bool = False):
        view = (self.zoom, self.offset)
        self.duration = max(float(duration), 0.01)
        self.tracks, self.items = [], []
        for name, kind, rows in tracks:
            its = [Item(max(0.0, r[0]), max(r[0], r[1]), r[2], r[3], r[4], kind, name, r[5] if len(r) > 5 else None)
                   for r in rows]
            its.sort(key=lambda i: (i.t0, i.t1))
            self._lanes(its)
            self.tracks.append((name, kind, its))
            self.items += its
        self.sel = None
        self.zoom, self.offset = view if keep_view else (1.0, 0.0)
        if not keep_view:
            self.vofs = 0
        self._clamp()
        self._fit_rows()
        self.redraw()

    def _fit_rows(self):
        lanes = sum(max((i.lane for i in tr[2]), default=0) + 1 for tr in self.tracks)
        h = max(self.winfo_height(), self.fixed_h) if self.winfo_ismapped() else self.fixed_h
        avail = h - self.ruler - th.px(10) - th.px(6) * len(self.tracks)
        self._row = max(th.px(15), min(self.row, avail / max(lanes, 1)))   # nunca fino demais: o resto rola

    def set_height(self, h: int):
        """Nova altura (puxador): as linhas voltam a crescer até o normal."""
        self.fixed_h = int(min(max(h, th.px(self.MIN_H)), th.px(self.MAX_H)))
        self.configure(height=self.fixed_h)
        self._fit_rows()
        self._vclamp()
        self.redraw()

    def content_h(self) -> int:
        return int(sum(self._track_h(tr) for tr in self.tracks))

    def _vclamp(self):
        h = max(self.winfo_height(), 40)
        self.vofs = int(min(max(self.vofs, 0), max(self.content_h() - (h - self.ruler - th.px(6)), 0)))

    def _lanes(self, its):
        """Barras que se sobrepõem vão para linhas de baixo; marcadores (instantes) ficam todos na primeira."""
        ends: list[float] = []
        eps = self.duration * 1e-4
        for it in its:
            if it.t1 - it.t0 <= eps:
                it.lane = 0
                continue
            for k, e in enumerate(ends):
                if it.t0 >= e - eps:
                    it.lane = k
                    ends[k] = it.t1
                    break
            else:
                if len(ends) < self.MAX_LANES:
                    it.lane = len(ends)
                    ends.append(it.t1)
                else:
                    k = min(range(len(ends)), key=lambda j: ends[j])
                    it.lane = k
                    ends[k] = max(ends[k], it.t1)

    def _track_h(self, tr) -> int:
        lanes = max((i.lane for i in tr[2]), default=0) + 1
        return self._row * lanes + th.px(6)

    # ---- geometria ---------------------------------------------------------------
    def _area(self):
        w = max(self.winfo_width(), 100)
        x0 = self.gutter + th.px(10)
        return x0, max(w - th.px(12), x0 + 40)  # janela ainda sem tamanho: área mínima (evita régua sem fim)

    def pps(self) -> float:
        x0, x1 = self._area()
        return (x1 - x0) * self.zoom / self.duration

    def x_of(self, t: float) -> float:
        return self._area()[0] + (t - self.offset) * self.pps()

    def t_of(self, x: float) -> float:
        return min(max(self.offset + (x - self._area()[0]) / self.pps(), 0.0), self.duration)

    def _clamp(self):
        vis = self.duration / self.zoom
        self.offset = min(max(self.offset, 0.0), max(self.duration - vis, 0.0))

    def zoom_by(self, f: float, around: float | None = None):
        around = self.t if around is None else around
        ax = self.x_of(around)
        self.zoom = min(max(self.zoom * f, 1.0), 64.0)
        self.offset = around - (ax - self._area()[0]) / self.pps()
        self._clamp()
        self.redraw()

    def zoom_fit(self):
        self.zoom, self.offset = 1.0, 0.0
        self.redraw()

    # ---- desenho -----------------------------------------------------------------
    def redraw(self):
        self.delete("all")
        self._ids = {}
        w, h = max(self.winfo_width(), 100), max(self.winfo_height(), 40)
        x0, x1 = self._area()
        self._vclamp()
        # trilhas (roladas na vertical; a régua e os nomes ficam por cima)
        y = self.ruler - self.vofs
        for tr in self.tracks:
            name, kind, its = tr
            th_ = self._track_h(tr)
            if y + th_ >= self.ruler and y <= h:
                self.create_line(0, y, w, y, fill=th.LINE)
                if not its:
                    self.create_text(x0 + th.px(4), y + th_ / 2, text="—", anchor="w", fill=th.LINE, font=self.font)
                col = _color(kind)
                for it in its:
                    self._draw_item(it, y + th.px(3) + it.lane * self._row, col, x0, x1)
            y += th_
        self.create_line(0, y, w, y, fill=th.LINE)
        # cobre o que passou da área (barras cortadas à esquerda ficam sob a calha dos nomes)
        self.create_rectangle(0, self.ruler + 1, self.gutter, h, fill=self.bgc, outline="")
        yy = self.ruler - self.vofs
        for tr in self.tracks:
            if yy + th.px(4) >= self.ruler - th.px(2) and yy <= h:
                self.create_text(th.px(8), yy + th.px(4), text=tr[0], anchor="nw",
                                 fill=th.mix(_color(tr[1]), th.FG, 0.25), font=self.font_b)
            yy += self._track_h(tr)
        self.create_line(self.gutter, 0, self.gutter, h, fill=th.LINE)
        # régua
        self.create_rectangle(0, 0, w, self.ruler, fill=th.SURFACE, outline="")
        pps = self.pps()
        step = 0.01
        for s in (0.01, 0.02, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10):
            step = s
            if s * pps >= th.px(64):
                break
        k = math.floor(self.offset / step)
        while True:
            t = k * step
            x = self.x_of(t)
            if x > x1 + 1:
                break
            if x >= x0 - 1 and t <= self.duration + 1e-9:
                self.tag_lower(self.create_line(x, self.ruler - th.px(8), x, h, fill=th.LINE))
                lab = f"{t:g}s"
                self.create_text(x + 3, th.px(4), text=lab, anchor="nw", fill=th.DIM, font=self.font)
            # traço menor no meio
            xm = self.x_of(t + step / 2)
            if x0 <= xm <= x1 and t + step / 2 <= self.duration:
                self.create_line(xm, self.ruler - th.px(4), xm, self.ruler, fill=th.LINE)
            k += 1
        xe = self.x_of(self.duration)
        if x0 <= xe <= x1:
            self.create_line(xe, 0, xe, h, fill=th.DIM, dash=(2, 3))
        # barrinha de rolagem vertical (quando as trilhas não cabem)
        ch_ = self.content_h()
        vis = h - self.ruler - th.px(6)
        if ch_ > vis + 1:
            a = self.ruler + vis * self.vofs / ch_
            b = self.ruler + vis * min(self.vofs + vis, ch_) / ch_
            self.create_rectangle(w - th.px(5), a, w - 1, b, fill=th.SCROLL, outline="")
        # agulha
        self._needle()
        if self.zoom > 1.001:  # barrinha de rolagem
            vis = self.duration / self.zoom
            a = x0 + (x1 - x0) * self.offset / self.duration
            b = x0 + (x1 - x0) * (self.offset + vis) / self.duration
            self.create_rectangle(a, h - th.px(4), b, h - 1, fill=th.SCROLL, outline="")

    def _draw_item(self, it: Item, y, col, x0, x1):
        a, b = self.x_of(it.t0), self.x_of(it.t1)
        hh = max(self._row - th.px(4), th.px(6))
        if b < x0 - 20 or a > x1 + 20:
            return
        sel = it is self.sel
        out = th.STRONG if sel else ""
        if b - a < th.px(5):  # marcador (losango)
            cx, cy, r = a, y + hh / 2, hh / 2
            iid = self.create_polygon(cx, cy - r, cx + r * 0.8, cy, cx, cy + r, cx - r * 0.8, cy, fill=col,
                                      outline=out or th.mix(col, self.bgc, 0.3), width=2 if sel else 1)
            self._ids[iid] = it
            return
        fill = col if it.kind == "step" and not sel else th.mix(col, self.bgc, 0.15 if sel else 0.0)
        if it.kind == "step" and self.tracks and self.tracks[0][2].index(it) % 2 == 1:
            fill = th.mix(col, self.bgc, 0.3)
        iid = self.create_rectangle(a, y, b, y + hh, fill=fill, outline=out or th.mix(fill, "#000000", 0.25),
                                    width=2 if sel else 1)
        self._ids[iid] = it
        room = min(b, x1) - max(a, x0) - th.px(8)
        if room > th.px(14):
            txt = self._fit(it.label, room)
            fg = "#0b0d10" if _lum(fill) > 0.45 else "#fffffe"
            tid = self.create_text(max(a, x0) + th.px(4), y + hh / 2, text=txt, anchor="w", fill=fg, font=self.font)
            self._ids[tid] = it

    def _fit(self, s: str, room: float) -> str:
        if self.font.measure(s) <= room:
            return s
        while s and self.font.measure(s + "…") > room:
            s = s[:-1]
        return s + "…" if s else ""

    def _needle(self):
        self.delete("needle")
        x0, x1 = self._area()
        x = self.x_of(self.t)
        if not (x0 - 2 <= x <= x1 + 2):
            return
        h = max(self.winfo_height(), 40)
        self.create_line(x, th.px(10), x, h, fill=th.STRONG, width=2, tags="needle")
        r = th.px(6)
        self.create_polygon(x - r, th.px(4), x + r, th.px(4), x, th.px(4) + r * 1.4, fill=th.STRONG, outline="", tags="needle")

    def set_time(self, t: float, follow: bool = False):
        self.t = min(max(t, 0.0), self.duration)
        if follow and self.zoom > 1.001:
            x0, x1 = self._area()
            x = self.x_of(self.t)
            if x < x0 or x > x1 - th.px(20):
                self.offset = self.t - (self.duration / self.zoom) * 0.1
                self._clamp()
                self.redraw()
                return
        self._needle()

    def select(self, data):
        """Seleciona a barra do dado (ex.: um Step ou uma instância de efeito)."""
        self.sel = next((i for i in self.items if i.data is data), None)
        self.redraw()

    # ---- mouse --------------------------------------------------------------------
    def _item_at(self, x, y):
        for iid in reversed(self.find_overlapping(x - 2, y - 2, x + 2, y + 2)):
            it = self._ids.get(iid)
            if it is not None:
                return it
        return None

    def _press(self, e):
        self._hide_tip()
        if e.x < self.gutter:
            return
        it = self._item_at(e.x, e.y) if e.y > self.ruler else None
        if it is not None:
            if it.ev is not None and self.on_move:
                self._mv = [it, e.x, it.t0, it.t1, False]
            self.sel = it
            self.t = it.t0
            self.redraw()
            if self.on_seek:
                self.on_seek(it.t0)
            if self.on_pick:
                self.on_pick(it)
            return
        self._drag = True
        self._seek(e.x)

    def _motion(self, e):
        if self._mv is not None:
            it, x0, t0, t1, moved = self._mv
            if not moved and abs(e.x - x0) < th.px(4):
                return
            self._mv[4] = True
            nt = self.clamp_move(it, t0 + (e.x - x0) / self.pps(), free=bool(e.state & 0x1))
            it.t0, it.t1 = nt, nt + (t1 - t0)
            self.t = nt
            self.redraw()
            self._drag_label(it)
            if self.on_seek:
                self.on_seek(nt)
            return
        if self._drag:
            self._seek(e.x)

    def clamp_move(self, it: Item, t: float, free: bool = False) -> float:
        """Novo começo da barra: preso ao golpe do evento (um trigger vive dentro do seu FightMove)."""
        st = getattr(it.ev, "step", None)
        lo, hi = (st.start, st.start + st.duration) if st is not None else (0.0, self.duration)
        if not free and self.snap > 0:
            t = lo + round((t - lo) / self.snap) * self.snap
        return min(max(t, lo), hi)

    def _drag_label(self, it: Item):
        st = getattr(it.ev, "step", None)
        x = self.x_of(it.t0)
        txt = f"{it.t0:.2f}s"
        if st is not None and st.duration > 0:
            txt += f"  ·  time = {(it.t0 - st.start) / st.duration:.3f}"
        tid = self.create_text(x + th.px(6), self.ruler + th.px(2), text=txt, anchor="nw", fill=th.STRONG, font=self.font_b)
        bb = self.bbox(tid)
        if bb:
            r = self.create_rectangle(bb[0] - 3, bb[1] - 1, bb[2] + 3, bb[3] + 1, fill=th.SURFACE, outline=th.STRONG)
            self.tag_raise(tid, r)

    def _release(self, e):
        self._drag = False
        mv, self._mv = self._mv, None
        if mv is None or not mv[4]:
            return
        it = mv[0]
        if abs(it.t0 - mv[2]) < 1e-6:
            it.t0, it.t1 = mv[2], mv[3]
            self.redraw()
            return
        if self.on_move:
            self.on_move(it, it.t0)

    def _menu(self, e):
        self._hide_tip()
        if e.x < self.gutter or not self.on_menu:
            return
        it = self._item_at(e.x, e.y) if e.y > self.ruler else None
        if it is not None:
            self.sel = it
            self.redraw()
        self.on_menu(it, self.t_of(e.x), e.x_root, e.y_root)

    def _seek(self, x):
        self.t = self.t_of(x)
        self._needle()
        if self.on_seek:
            self.on_seek(self.t)

    def _wheel(self, e):
        if e.state & 0x4:  # Ctrl: zoom no ponto do mouse
            self.zoom_by(1.25 if e.delta > 0 else 1 / 1.25, self.t_of(e.x))
            return
        if e.state & 0x1:
            return self._hwheel(e)
        if self.content_h() > max(self.winfo_height(), 40) - self.ruler - th.px(6) + 1:
            self.vofs -= int(self._row * 2 * (1 if e.delta > 0 else -1))
            self._vclamp()
            self.redraw()
            return
        self._hwheel(e)

    def _hwheel(self, e):
        if self.zoom > 1.001:
            self.offset -= (self.duration / self.zoom) * 0.12 * (1 if e.delta > 0 else -1)
            self._clamp()
            self.redraw()

    def _hover(self, e):
        it = self._item_at(e.x, e.y) if e.y > self.ruler and e.x > self.gutter else None
        if it is self._tip_item:
            return
        self._hide_tip()
        self._tip_item = it
        if it is not None:
            self.configure(cursor="sb_h_double_arrow" if (it.ev is not None and self.on_move) else "hand2")
            txt = f"{it.tip}\n{it.t0:.2f}s" + (f" – {it.t1:.2f}s" if it.t1 - it.t0 > 1e-3 else "")
            if it.ev is not None and self.on_move:
                txt += "\n(arraste para mudar o tempo · botão direito: editar)"
            self._tip_job = self.after(350, lambda: th.show_tip(self, txt, e.x_root, e.y_root))
        else:
            self.configure(cursor="")

    def _hide_tip(self):
        if self._tip_job:
            self.after_cancel(self._tip_job)
            self._tip_job = None
        self._tip_item = None
        th.hide_tip()
