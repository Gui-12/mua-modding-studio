"""Widget de mapa: desenha um minimapa do jogo (automap.py) e marcadores clicáveis por cima.

Uso:
    m = MapCanvas(parent, on_click=f, on_menu=g)
    m.load("automaps/sim/sim_omega2.zam")
    m.set_markers([{"key": "35", "x": 7645.6, "y": 4619.2, "kind": "boss", "text": "35", "label": "Scorpion",
                    "tip": "slot 35: Scorpion"}, ...])
kind: boss | enemy | neutral | off | empty | start | npc. Roda = zoom, arrastar = mover, duplo clique no fundo = enquadrar.
Marcador com "drag": True pode ser arrastado se houver on_drop(marcador, x_mundo, y_mundo).
to_world(x_tela, y_tela) dá a coordenada do mundo de um clique (para criar pontos novos).
"""
from __future__ import annotations

import tkinter as tk

import theme as th
import automap


def _colors():
    return {
        "floor": th.mix(th.BG, "#8ea9cf", .55), "wall": th.mix(th.BG, th.FG, .78), "bg": th.BG,
        "boss": th.AMBER, "enemy": th.ERR_SOFT, "neutral": th.OK, "off": th.FAINT, "empty": th.DIM,
        "start": th.ACCENT, "npc": th.PURPLE, "link": th.SYN_KEY, "sel": th.STRONG,
    }


class MapCanvas(tk.Frame):
    def __init__(self, parent, on_click=None, on_menu=None, on_double=None, on_drop=None):
        super().__init__(parent, bg=th.BG)
        self.on_drop = on_drop
        self.cv = tk.Canvas(self, bg=th.BG, highlightthickness=0, borderwidth=0, cursor="fleur")
        self.cv.pack(fill="both", expand=True)
        self.on_click, self.on_menu, self.on_double = on_click, on_menu, on_double
        self.map: automap.Automap | None = None
        self.markers: list[dict] = []
        self.selected: set = set()
        self.show_labels = False  # False: só os nomes de chefe/aliado/início; os outros aparecem ao passar o mouse
        self.scale, self.ox, self.oy = 1.0, 0.0, 0.0
        self._drag = None
        self._fit_pending = True
        self.msg = ""
        cv = self.cv
        cv.bind("<Configure>", lambda e: self._on_resize())
        cv.bind("<MouseWheel>", self._wheel)
        cv.bind("<ButtonPress-1>", self._press)
        cv.bind("<B1-Motion>", self._move)
        cv.bind("<ButtonRelease-1>", self._release)
        cv.bind("<Double-Button-1>", self._double)
        cv.bind("<Button-3>", self._menu)
        cv.bind("<Motion>", self._hover)
        cv.bind("<Leave>", lambda e: (th.hide_tip(), setattr(self, "_tip", None)))
        self._tip = None

    # ---- dados ----------------------------------------------------------------------------------
    def load(self, zam_path: str | None, message: str = ""):
        self.map = None
        self.msg = message
        if zam_path:
            try:
                self.map = automap.Automap(zam_path)
            except Exception as e:
                self.msg = f"Não consegui ler o minimapa: {e}"
        self._fit_pending = True
        self.redraw()

    def set_markers(self, markers: list[dict], keep_view: bool = True):
        self.markers = markers
        if not keep_view:
            self._fit_pending = True
        self.redraw()

    def select(self, keys):
        self.selected = set(keys)
        self.redraw()

    # ---- coordenadas ------------------------------------------------------------------------------
    def _extent(self):
        xs, ys = [], []
        if self.map is not None:
            x0, y0, x1, y1 = self.map.bounds
            xs += [x0, x1]
            ys += [y0, y1]
        for m in self.markers:
            xs.append(m["x"])
            ys.append(m["y"])
        if not xs:
            return 0, 0, 1, 1
        return min(xs), min(ys), max(xs), max(ys)

    def fit(self):
        w, h = max(self.cv.winfo_width(), 50), max(self.cv.winfo_height(), 50)
        x0, y0, x1, y1 = self._extent()
        pad = th.px(24)
        self.scale = min((w - 2 * pad) / max(x1 - x0, 1), (h - 2 * pad) / max(y1 - y0, 1))
        self.ox = pad + ((w - 2 * pad) - (x1 - x0) * self.scale) / 2 - x0 * self.scale
        self.oy = pad + ((h - 2 * pad) - (y1 - y0) * self.scale) / 2 + y1 * self.scale  # y do mundo cresce para cima
        self._fit_pending = False

    def to_screen(self, x, y):
        return self.ox + x * self.scale, self.oy - y * self.scale

    def to_world(self, sx, sy):
        return (sx - self.ox) / self.scale, (self.oy - sy) / self.scale

    # ---- desenho -----------------------------------------------------------------------------------
    def _on_resize(self):
        self._fit_pending = True
        self.redraw()

    def redraw(self):
        cv = self.cv
        cv.delete("all")
        if self._fit_pending:
            self.fit()
        c = _colors()
        if self.map is not None:
            v = self.map.verts
            for wall in (False, True):
                col = c["wall"] if wall else c["floor"]
                for a, b, e, w in self.map.triangles():
                    if w != wall:
                        continue
                    pts = [*self.to_screen(*v[a][:2]), *self.to_screen(*v[b][:2]), *self.to_screen(*v[e][:2])]
                    cv.create_polygon(pts, fill=col, outline=col, width=1)
        elif self.msg or not self.markers:
            cv.create_text(self.cv.winfo_width() / 2, 30, text=self.msg or "Sem minimapa.", fill=th.DIM, font=th.UI)
        r = th.px(9)
        for m in self.markers:
            x, y = self.to_screen(m["x"], m["y"])
            kind = m.get("kind", "enemy")
            col = m.get("color") or c.get(kind, c["enemy"])
            sel = m.get("key") in self.selected
            tag = ("mk", "k:" + str(m.get("key")))
            if kind == "start":
                cv.create_polygon(x, y - r, x + r, y + r * .8, x - r, y + r * .8, fill=col, outline=c["bg"], tags=tag)
            elif kind == "link":
                cv.create_rectangle(x - r, y - r, x + r, y + r, fill=col, outline=c["bg"], width=2, tags=tag)
            elif kind == "empty":
                cv.create_oval(x - r * .7, y - r * .7, x + r * .7, y + r * .7, outline=col, width=2, tags=tag)
            elif kind == "off":
                cv.create_oval(x - r, y - r, x + r, y + r, outline=col, width=2, dash=(3, 2), fill=c["bg"], tags=tag)
            else:
                cv.create_oval(x - r, y - r, x + r, y + r, fill=col, outline=c["bg"], width=2, tags=tag)
            if sel:
                cv.create_oval(x - r - 5, y - r - 5, x + r + 5, y + r + 5, outline=c["sel"], width=2, tags=tag)
            if m.get("text") and kind not in ("start",):
                cv.create_text(x, y, text=m["text"], fill=th.BG if kind not in ("empty", "off") else th.FG,
                               font=th.UI_XS, tags=tag)
            if m.get("label") and (self.show_labels or kind in ("boss", "neutral", "start", "npc", "link")):
                cv.create_text(x + r + 4, y, text=m["label"], anchor="w", fill=col if kind != "off" else th.DIM,
                               font=th.UI_XS, tags=tag)

    # ---- mouse ------------------------------------------------------------------------------------
    def _marker_at(self, ev):
        for item in reversed(self.cv.find_overlapping(ev.x - 2, ev.y - 2, ev.x + 2, ev.y + 2)):
            for t in self.cv.gettags(item):
                if t.startswith("k:"):
                    return next((m for m in self.markers if "k:" + str(m.get("key")) == t), None)
        return None

    def _hover(self, ev):
        if self._drag:
            return
        m = self._marker_at(ev)
        key = m.get("key") if m else None
        if key == self._tip:
            return
        self._tip = key
        th.hide_tip()
        if m and (m.get("tip") or m.get("label")):
            th.show_tip(self.cv, m.get("tip") or m.get("label"), ev.x_root, ev.y_root)

    def _wheel(self, ev):
        f = 1.2 if ev.delta > 0 else 1 / 1.2
        self.ox = ev.x - (ev.x - self.ox) * f
        self.oy = ev.y - (ev.y - self.oy) * f
        self.scale *= f
        self.redraw()

    def _press(self, ev):
        m = self._marker_at(ev) if self.on_drop else None
        self._drag = (ev.x, ev.y, self.ox, self.oy, False, m if m and m.get("drag") else None)

    def _move(self, ev):
        if not self._drag:
            return
        x, y, ox, oy, _, m = self._drag
        if abs(ev.x - x) + abs(ev.y - y) > 3:
            self._drag = (x, y, ox, oy, True, m)
            if m is not None:  # arrastando um ponto: mostra onde vai cair
                self.cv.delete("ghost")
                r = th.px(10)
                self.cv.create_oval(ev.x - r, ev.y - r, ev.x + r, ev.y + r, outline=_colors()["sel"], width=2,
                                    dash=(3, 2), tags="ghost")
                self.cv.create_line(x, y, ev.x, ev.y, fill=_colors()["sel"], dash=(2, 3), tags="ghost")
                self.cv.configure(cursor="crosshair")
                return
            self.ox, self.oy = ox + ev.x - x, oy + ev.y - y
            self.redraw()

    def _release(self, ev):
        d = self._drag
        self._drag = None
        self.cv.configure(cursor="fleur")
        if d and d[4]:
            if d[5] is not None:
                self.cv.delete("ghost")
                wx, wy = self.to_world(ev.x, ev.y)
                self.on_drop(d[5], wx, wy)
            return
        m = self._marker_at(ev)
        if self.on_click:
            self.on_click(m, ev)

    def _double(self, ev):
        m = self._marker_at(ev)
        if m is None:
            self.fit()
            self.redraw()
        elif self.on_double:
            self.on_double(m)

    def _menu(self, ev):
        m = self._marker_at(ev)
        if self.on_menu:
            self.on_menu(m, ev)
