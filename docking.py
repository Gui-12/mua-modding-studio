"""Módulos como abas da janela principal.

Cada módulo do Studio continua sendo uma janela própria (Toplevel) no código dele. Quando ela é filha da janela
principal, este arquivo a encaixa numa aba do centro ou no painel da direita ("ao lado"), sem tocar no módulo.
O ponto de entrada é extras.fit(janela, ..., key=...): toda janela de módulo passa por lá.

A técnica (wm forget / wm manage) e o tratamento das chamadas de janela são os de galeria/tabs.py.
O lugar preferido de cada módulo (aba, ao lado ou janela) fica no settings.json, em "dock".
"""
from __future__ import annotations

import tkinter as tk

import theme as th
from galeria.tabs import _WM_NOOP, TabHost, _ctk_guard, _Page

CENTER, SIDE, WINDOW = "tab", "side", "window"

# chave usada em extras.fit -> (nome da aba, ícone). Só quem está aqui vira aba; diálogos continuam janelas.
MODULES = {
    "audio": ("Sons", "audio_lines"), "conversor": ("Conversor", "swap"), "creator": ("Criar personagem", "user_plus"),
    "dialogos": ("Diálogos", "message_circle"), "mixer": ("Comparar animações", "film"),
    "loadscreens": ("Telas de loading", "monitor"), "logomenu": ("Logo do menu", "picture"), "lugares": ("Lugares", "map"),
    "maptex": ("Texturas de mapa", "picture"), "musicas": ("Músicas", "music"), "restaurar": ("Backups", "history"),
    "simulador": ("Simulations", "target"), "spawner": ("NPCs do mapa", "map_pin"), "videos": ("Vídeos", "video"),
    "imagem": ("Editor de Imagem", "edit"),
    "galeria:Editar animação": ("Editar animação", "film"), "galeria:Visualizador de IGB": ("Visualizador", "box"),
    "galeria:Skins e HUDs": ("Skins e HUDs", "shirt"), "galeria:Ícones dos poderes": ("Ícones dos poderes", "picture"),
    "galeria:Testar golpe": ("Testar golpe", "crosshair"), "galeria:Roster (lugares do menu)": ("Roster do menu", "layout_grid"),
    "galeria:Palco do menu (prévia 3D)": ("Palco do menu", "box"), "galeria:Instalar personagem": ("Instalar personagem", "download"),
}
_PREFIXES = (("galeria:Verificar - ", ("Verificar", "shield")), ("galeria:Criar mannequin", ("Criar mannequin", "user")),
             ("galeria:Roster", ("Roster do menu", "layout_grid")), ("galeria:Palco do menu", ("Palco do menu", "box")))


def module_info(key: str | None):
    if not key:
        return None
    if key in MODULES:
        return MODULES[key]
    return next((v for p, v in _PREFIXES if key.startswith(p)), None)


def offer(win, key: str | None) -> bool:
    """Chamado por extras.fit: se `win` é um módulo aberto pela janela principal, encaixa assim que ele terminar de montar."""
    dock = getattr(getattr(win, "master", None), "dock", None)
    if not isinstance(dock, Dock) or module_info(key) is None:
        return False
    if dock.place_of(key) == WINDOW:
        dock.loose[win] = key
        return False
    win.withdraw()
    # o Tk precisa criar a moldura da janela antes do 'wm forget', senão a aba fica em branco. Tem que ser agora, com ela
    # vazia: depois de montada e ainda escondida, os textos que quebram pela largura ficam se reajustando sem parar.
    win.update_idletasks()
    win._dock_pending = True
    # after_idle: o Tk deixa para a hora ociosa o ajuste de tamanho que o módulo pediu ao montar. Tirar a moldura antes
    # disso faz o Tk usar dados que já não existem, e o programa inteiro fecha sozinho (era o que derrubava o de áudio).
    win.after(1, lambda: win.after_idle(lambda: dock.adopt_module(win, key)))
    return True


class Dock(TabHost):
    """Abas de módulos dentro dos dois Notebooks da janela principal (centro e lateral)."""

    def __init__(self, app, center, side):
        self.win, self.app = app, app
        self.center, self.side = center, side
        self.pages: list[_Page] = []
        self.loose: dict = {}           # módulos em janela separada -> chave (para trazer de volta)
        self.cur = None
        self.on_select = None
        self.on_change = lambda: None   # a janela principal mostra ou esconde o painel da direita
        app.bind("<FocusIn>", self._focus_fix, add="+")

    # ---- onde cada módulo abre ------------------------------------------------------------
    @staticmethod
    def place_of(key) -> str:
        v = (th.read_settings().get("dock") or {}).get(key.split(" - ")[0])
        return v if v in (CENTER, SIDE, WINDOW) else CENTER

    @staticmethod
    def remember(key, place):
        d = dict(th.read_settings().get("dock") or {})
        d[key.split(" - ")[0]] = place
        th.set_setting("dock", d)

    # ---- encaixar -------------------------------------------------------------------------
    def adopt_module(self, win, key):
        try:
            if not win.winfo_exists() or getattr(win, "_tab_embedded", False):
                return
        except tk.TclError:
            return
        win._dock_pending = False
        name, icon = module_info(key)
        pg = _Page(win, self._wm_title(win), True, adopted=True)
        pg.key, pg.name, pg.icon = key, name, icon
        pg.nb = self.side if self.place_of(key) == SIDE else self.center
        try:
            pg.close_cmd = win.protocol("WM_DELETE_WINDOW") or None
        except tk.TclError:
            pg.close_cmd = None
        self._embed(pg)

    def _embed(self, pg):
        win = pg.widget
        _ctk_guard()
        win._tab_embedded = win._docked = True
        win.tk.call("wm", "forget", win._w)
        self._patch(win, pg)
        self._retag(win, win)
        if not getattr(win, "_dock_bound", False):
            win._dock_bound = True
            win.bind("<Destroy>", lambda e, w=win: self._destroyed(w) if e.widget is w else None, add="+")
        self.pages.append(pg)
        self._put(pg)

    def _put(self, pg):
        pg.nb.add(pg.widget, text=self.label(pg), image=th.icon_photo(pg.icon, 14, th.ACCENT), compound="left")
        pg.widget.tk.call("raise", pg.widget._w)
        self.on_change()
        self.select(pg)

    def label(self, pg) -> str:
        """Nome curto da aba; o que o módulo põe no título (arquivo, personagem) aparece junto quando ajuda."""
        t = pg.title or ""
        extra = t.split(" - ", 1)[1] if " - " in t else ""
        mark = "● " if t.startswith(("●", "*")) or t.endswith("*") else ""
        return mark + (f"{pg.name}: {extra[:22]}" if extra else pg.name)

    def page_of(self, widget):
        return self.find(widget)

    # ---- TabHost ---------------------------------------------------------------------------
    def select(self, pg):
        if pg not in self.pages:
            return
        self.cur = pg
        try:
            if pg.nb.select() != str(pg.widget):
                pg.nb.select(pg.widget)
            self._retag(pg.widget, pg.widget)
            pg.widget.focus_set()
        except tk.TclError:
            pass

    def _draw_bar(self):
        for pg in self.pages:
            try:
                pg.nb.tab(pg.widget, text=self.label(pg))
            except tk.TclError:
                pass

    def close(self, pg) -> bool:
        """Fecha como o x da janela: o módulo pergunta se grava. Devolve False se o usuário cancelou."""
        self.select(pg)
        super().close(pg)
        try:
            return not pg.widget.winfo_exists()
        except tk.TclError:
            return True

    def _destroyed(self, win):
        pg = self.find(win)
        if pg is not None:
            self.pages.remove(pg)
            if self.cur is pg:
                self.cur = None
        try:
            self.app.after_idle(self.on_change)
        except tk.TclError:
            pass

    # ---- mudar de lugar --------------------------------------------------------------------
    def move(self, pg, place):
        if place == WINDOW:
            self.remember(pg.key, WINDOW)
            return self.detach(pg)
        nb = self.side if place == SIDE else self.center
        if pg.nb is nb:
            return
        pg.nb.forget(pg.widget)
        pg.nb = nb
        self.remember(pg.key, place)
        self._put(pg)

    def detach(self, pg):
        w = pg.widget
        self.pages.remove(pg)
        pg.nb.forget(w)
        for k in list(vars(w)):
            if k in _WM_NOOP or k in ("title", "wm_title", "state", "wm_state", "protocol", "wm_protocol",
                                      "deiconify", "wm_deiconify", "lift", "tkraise"):
                delattr(w, k)
        w._tab_embedded = w._docked = False
        w._mua_dark = False
        w.tk.call("wm", "manage", w._w)
        self._retag(w, None)
        w.title(pg.title)
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        ww, hh = min(th.px(1320), sw - th.px(80)), min(th.px(840), sh - th.px(120))
        w.geometry(f"{ww}x{hh}+{(sw - ww) // 2}+{max((sh - hh) // 2 - 30, 0)}")
        w.minsize(min(th.px(900), ww), min(th.px(560), hh))
        if pg.close_cmd:
            w.protocol("WM_DELETE_WINDOW", pg.close_cmd if callable(pg.close_cmd) else (lambda c=pg.close_cmd: w.tk.call(c)))
        th.dark_titlebar(w)
        w.lift()
        self.loose[w] = pg.key
        self.on_change()

    def attach_all(self) -> int:
        """Traz as janelas soltas de volta para abas; daqui em diante todo módulo abre como aba."""
        th.set_setting("dock", {k: v for k, v in (th.read_settings().get("dock") or {}).items() if v != WINDOW})
        wins, self.loose, n = self.loose, {}, 0
        for w, key in wins.items():
            try:
                if w.winfo_exists():
                    self.adopt_module(w, key)
                    n += 1
            except tk.TclError:
                pass
        return n


class Floats:
    """Fichas, arquivos, Herostat e NPCStat em janela própria (os módulos já fazem isso pelo Dock).

    O quadro da aba vira uma janela de verdade (wm manage) e volta (wm forget): é o mesmo widget, com tudo o que estava
    aberto ou por salvar. Os atalhos da janela principal (Ctrl+S, Ctrl+F...) valem nela, para o que está nela."""

    def __init__(self, app):
        self.app = app
        self.items: dict = {}    # widget -> {"text", "image", "bar"}
        self.front = None        # a janela solta em que o usuário está (None = janela principal)
        app.bind("<FocusIn>", self._focus, add="+")

    def __contains__(self, w):
        return w in self.items

    def __iter__(self):
        return iter(list(self.items))

    def _focus(self, e):
        p = str(e.widget)
        self.front = next((w for w in self.items if p == str(w) or p.startswith(str(w) + ".")), None)

    def detach(self, w, nb):
        app = self.app
        it = {"text": nb.tab(w, "text"), "image": nb.tab(w, "image")}
        if isinstance(it["image"], (tuple, list)):
            it["image"] = it["image"][0] if it["image"] else ""
        nb.forget(w)
        first = next(iter(w.pack_slaves()), None)
        bar = it["bar"] = tk.Frame(w, bg=th.CHROME)
        th.ToolButton(bar, "Trazer de volta para a aba", "undo_2", lambda: app.move_tab(w, CENTER), bg=th.CHROME).pack(
            side="right", padx=th.px(8), pady=th.px(5))
        if hasattr(w, "text") and hasattr(w, "modified"):   # arquivo: o rodapé com o Salvar ficou na janela principal
            th.ToolButton(bar, "Salvar e compilar", "save", w.save, kind="primary", bg=th.CHROME).pack(
                side="left", padx=th.px(8), pady=th.px(5))
        bar.pack(side="top", fill="x", **({"before": first} if first is not None else {}))
        self.items[w] = it
        w.tk.call("wm", "manage", w._w)
        w.wm_frame = lambda: tk.Wm.wm_frame(w)
        self.title(w, it["text"])
        sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
        ww, hh = min(th.px(1180), sw - th.px(80)), min(th.px(800), sh - th.px(120))
        off = th.px(28) * ((len(self.items) - 1) % 6)
        tk.Wm.wm_geometry(w, f"{ww}x{hh}+{(sw - ww) // 2 + off}+{max((sh - hh) // 2 - 30, 0) + off}")
        tk.Wm.wm_minsize(w, min(th.px(640), ww), min(th.px(420), hh))
        tk.Wm.wm_protocol(w, "WM_DELETE_WINDOW", lambda: app._close_widget(w))
        w._mua_dark = False
        th.dark_titlebar(w)
        app.dock.on_change()
        w.after(60, lambda: self.show(w))

    def show(self, w):
        try:
            if w in self.items and w.winfo_exists():
                if tk.Wm.wm_state(w) == "iconic":
                    tk.Wm.wm_deiconify(w)
                w.tkraise()
                w.focus_force()
                self.front = w
        except tk.TclError:
            pass

    def title(self, w, text):
        self.items[w]["text"] = text
        tk.Wm.wm_title(w, f"{text} - MUA Studio")

    def forget(self, w):
        """Tira da lista; quem chamou fecha o widget."""
        self.items.pop(w, None)
        if self.front is w:
            self.front = None

    def attach(self, w, nb):
        it = self.items[w]
        self.forget(w)
        it["bar"].destroy()
        w.tk.call("wm", "forget", w._w)
        w.__dict__.pop("wm_frame", None)
        nb.add(w, text=it["text"], image=it["image"], compound="left")
        w.tk.call("raise", w._w)
        nb.select(w)
        self.app.dock.on_change()
        self.app.lift()
