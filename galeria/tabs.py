"""Abas dentro de uma janela (usado pelo testador de golpes).

Qualquer tela do Studio que seja uma janela própria (Toplevel) pode virar aba sem ser reescrita: basta ela ser
criada como filha da janela que tem as abas (parâmetro `parent` das ferramentas). `TabHost.adopt` tira a moldura
de janela (`wm forget`) e encaixa a tela na área das abas. "Destacar" devolve a moldura (`wm manage`).

Enquanto está numa aba, as chamadas de janela (title, geometry, state, protocol...) não valem para um quadro comum:
a instância ganha versões próprias (o title vira o nome da aba; o protocolo de fechar é guardado e chamado pelo x da
aba, assim o aviso de 'alterações não salvas' de cada ferramenta continua funcionando).
"""
from __future__ import annotations

import tkinter as tk

import theme as th

# métodos de janela que não valem para um quadro dentro da aba
_WM_NOOP = ("geometry", "wm_geometry", "minsize", "wm_minsize", "maxsize", "wm_maxsize", "transient", "wm_transient",
            "resizable", "wm_resizable", "attributes", "wm_attributes", "iconify", "wm_iconify", "withdraw",
            "wm_withdraw", "overrideredirect", "wm_overrideredirect", "iconbitmap", "wm_iconbitmap", "iconphoto",
            "wm_iconphoto", "grab_set", "focusmodel", "wm_focusmodel", "positionfrom", "sizefrom", "aspect")


def _ctk_guard():
    """customtkinter mede o DPI de cada janela pelo HWND; numa aba ele vem 0 e as medidas dividem por zero.
    Dentro de uma aba a escala fica a que era quando a tela foi adotada."""
    import sys
    st = sys.modules.get("customtkinter.windows.widgets.scaling.scaling_tracker")
    tr = getattr(st, "ScalingTracker", None)
    if tr is None or getattr(tr, "_tabs_guard", False):
        return
    orig = tr.get_window_dpi_scaling.__func__

    def get(cls, window):
        if getattr(window, "_tab_embedded", False):
            return cls.window_dpi_scaling_dict.get(window) or th.SCALE
        v = orig(cls, window)
        return v if v and v > 0 else (cls.window_dpi_scaling_dict.get(window, 1) or 1)
    tr.get_window_dpi_scaling = classmethod(get)
    tr._tabs_guard = True


class _Page:
    def __init__(self, widget, title, closable, adopted):
        self.widget, self.title, self.closable, self.adopted = widget, title, closable, adopted
        self.btn = None
        self.close_cmd = None   # comando Tcl do WM_DELETE_WINDOW da ferramenta (ou um callable)


class TabHost:
    """Barra de abas + área. `add(widget, title)` para uma página fixa; `adopt(toplevel)` para uma tela adotada."""

    def __init__(self, win, bar_parent=None):
        self.win = win
        self.bar = tk.Frame(bar_parent or win, bg=th.PANEL)
        self.area = tk.Frame(win, bg=th.BG)
        self.pages: list[_Page] = []
        self.cur: _Page | None = None
        self.on_select = None   # callback(page) ao trocar de aba
        # widgets criados depois dentro de uma tela adotada nascem com a tag da janela do testador: corrige no foco
        win.bind("<FocusIn>", self._focus_fix, add="+")

    # ---- páginas ------------------------------------------------------------------------
    def add(self, widget, title, closable=False):
        pg = _Page(widget, title, closable, adopted=False)
        self._add(pg)
        return pg

    def adopt(self, top: tk.Toplevel, title: str | None = None, select=True):
        """Põe uma Toplevel (filha de self.win) numa aba. Devolve a página."""
        pg = _Page(top, title or self._wm_title(top), True, adopted=True)
        try:
            pg.close_cmd = top.protocol("WM_DELETE_WINDOW") or None
        except tk.TclError:
            pg.close_cmd = None
        _ctk_guard()
        top._tab_embedded = True
        top.tk.call("wm", "forget", top._w)
        self._patch(top, pg)
        self._retag(top, top)
        top.bind("<Destroy>", lambda e, pg=pg: self._gone(pg) if e.widget is pg.widget else None, add="+")
        self._add(pg, select=select)
        return pg

    def _add(self, pg, select=True):
        self.pages.append(pg)
        self._draw_bar()
        if select or self.cur is None:
            self.select(pg)

    def find(self, widget):
        return next((p for p in self.pages if p.widget is widget), None)

    def select(self, pg):
        if pg not in self.pages:
            return
        if self.cur is not None and self.cur is not pg and self.cur.widget.winfo_exists():
            self.cur.widget.tk.call("place", "forget", self.cur.widget._w)
        self.cur = pg
        pg.widget.tk.call("place", pg.widget._w, "-in", self.area._w, "-x", 0, "-y", 0, "-relwidth", 1,
                          "-relheight", 1)
        try:
            pg.widget.tk.call("raise", pg.widget._w)
        except tk.TclError:
            pass
        if pg.adopted:
            self._retag(pg.widget, pg.widget)
            try:
                pg.widget.focus_set()
            except tk.TclError:
                pass
        self._draw_bar()
        if self.on_select:
            self.on_select(pg)

    def close(self, pg):
        """O x da aba: igual ao x da janela (a ferramenta pode perguntar se grava antes)."""
        if not pg.closable:
            return
        self.select(pg)
        cmd = pg.close_cmd
        if callable(cmd):
            cmd()
        elif cmd:
            pg.widget.tk.call(cmd)
        else:
            pg.widget.destroy()

    def detach(self, pg):
        """Volta a ser uma janela separada."""
        if not pg.adopted or pg not in self.pages:
            return
        w = pg.widget
        self._remove(pg)
        w.tk.call("place", "forget", w._w)
        for k in list(vars(w)):
            if k in _WM_NOOP or k in ("title", "wm_title", "state", "wm_state", "protocol", "wm_protocol",
                                      "deiconify", "wm_deiconify", "lift", "tkraise"):
                delattr(w, k)
        w._tab_embedded = False
        w.tk.call("wm", "manage", w._w)
        self._retag(w, None)
        w.title(pg.title)
        w.geometry(f"{max(w.winfo_width(), 700)}x{max(w.winfo_height(), 500)}")
        if pg.close_cmd:
            w.protocol("WM_DELETE_WINDOW", pg.close_cmd if callable(pg.close_cmd)
                       else (lambda c=pg.close_cmd: w.tk.call(c)))
        try:
            th.dark_titlebar(w)
        except Exception:  # noqa: BLE001
            pass
        w.lift()

    def _gone(self, pg):
        if pg in self.pages:
            self._remove(pg)

    def _remove(self, pg):
        i = self.pages.index(pg)
        self.pages.remove(pg)
        if self.cur is pg:
            self.cur = None
            if self.pages:
                self.select(self.pages[max(i - 1, 0)])
        if self.win.winfo_exists():
            self._draw_bar()

    def adopted(self):
        return [p for p in self.pages if p.adopted]

    # ---- barra --------------------------------------------------------------------------
    def _draw_bar(self):
        if not self.bar.winfo_exists():
            return
        for w in self.bar.winfo_children():
            w.destroy()
        for pg in self.pages:
            on = pg is self.cur
            bg = th.BG if on else th.PANEL
            f = tk.Frame(self.bar, bg=bg, highlightthickness=1, highlightbackground=th.ACCENT if on else th.LINE)
            f.pack(side="left", padx=(0, 2), pady=(4, 0))
            t = pg.title if len(pg.title) <= 38 else pg.title[:36] + "…"
            lb = tk.Label(f, text=t, bg=bg, fg=th.STRONG if on else th.DIM, font=th.UI_SB if on else th.UI_S,
                          padx=10, pady=3, cursor="hand2")
            lb.pack(side="left")
            lb.bind("<Button-1>", lambda e, pg=pg: self.select(pg))
            lb.bind("<Button-2>", lambda e, pg=pg: self.close(pg))
            if pg.title != t:
                th.tooltip(lb, pg.title)
            if pg.adopted:
                d = tk.Label(f, text="⧉", bg=bg, fg=th.DIM, font=th.UI_S, padx=2, cursor="hand2")
                d.pack(side="left")
                d.bind("<Button-1>", lambda e, pg=pg: self.detach(pg))
                th.tooltip(d, "Destacar: abrir esta aba numa janela separada")
            if pg.closable:
                x = tk.Label(f, text="✕", bg=bg, fg=th.DIM, font=th.UI_S, padx=6, cursor="hand2")
                x.pack(side="left")
                x.bind("<Button-1>", lambda e, pg=pg: self.close(pg))
                th.tooltip(x, "Fechar a aba (clique do meio também fecha)")

    # ---- tela adotada: chamadas de janela e teclas ----------------------------------------
    @staticmethod
    def _wm_title(top):
        try:
            return top.title() or "Ferramenta"
        except tk.TclError:
            return "Ferramenta"

    def _patch(self, top, pg):
        def title(text=None):
            if text is None:
                return pg.title
            pg.title = str(text)
            self._draw_bar()

        def protocol(name=None, func=None):
            if name == "WM_DELETE_WINDOW":
                if func is None:
                    return pg.close_cmd or ""
                pg.close_cmd = func
            return ""

        def show(*a, **k):
            self.select(pg)

        top.title = top.wm_title = title
        top.protocol = top.wm_protocol = protocol
        top.state = top.wm_state = lambda *a: "embedded"   # extras.fit não grava tamanho de aba
        top.deiconify = top.wm_deiconify = show
        top.lift = top.tkraise = show
        for name in _WM_NOOP:
            setattr(top, name, lambda *a, **k: "")
        # customtkinter (editor de áudio) acompanha o DPI de cada janela e chama isto quando ele "muda" (muda ao virar aba)
        for name in ("block_update_dimensions_event", "unblock_update_dimensions_event"):
            if not hasattr(top, name):
                setattr(top, name, lambda *a, **k: None)

    def _retag(self, w, top):
        """Tag da 'janela' de cada widget: com a tela adotada as teclas (Esc, Enter...) continuam indo para ela e
        não para os atalhos do testador; top=None devolve o padrão do Tk."""
        host = str(self.win)
        for c in [w] + self._desc(w):
            try:
                tags = list(c.bindtags())
            except tk.TclError:
                continue
            try:
                if top is None:   # volta ao padrão do Tk (a tag da janela passa a ser ela mesma)
                    c.tk.call("bindtags", c._w, "")
                else:
                    c.bindtags(tuple(dict.fromkeys(str(top) if t == host else t for t in tags)))
            except tk.TclError:
                pass

    def _desc(self, w):
        out = []
        for c in w.winfo_children():
            out.append(c)
            out += self._desc(c)
        return out

    def _focus_fix(self, e):
        w = e.widget
        if not isinstance(w, tk.Misc):
            return
        for pg in self.pages:
            if pg.adopted and str(w).startswith(str(pg.widget) + "."):
                if str(self.win) in w.bindtags():
                    self._retag(pg.widget, pg.widget)
                return

    def owns(self, widget) -> bool:
        """O widget está dentro de uma tela adotada? (atalhos do testador não valem lá)"""
        s = str(widget)
        return any(pg.adopted and (s == str(pg.widget) or s.startswith(str(pg.widget) + ".")) for pg in self.pages)
