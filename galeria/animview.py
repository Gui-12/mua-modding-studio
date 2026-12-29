"""Aba "Visualizador" da janela Animações: toca qualquer animação de qualquer conjunto, em qualquer corpo, sem abrir
outra janela. A lista fica ao lado da prévia: clicar numa animação já toca."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk

import theme as th

from . import core, igb
from .ui import ModelView, _btn_text, _lbl


class AnimViewer(tk.Frame):
    """`ctl` é a janela Animações (extras.AnimMixer): chars, labels, loaded, sets_of(), ask_external(), set_focus()."""

    def __init__(self, parent, ctl):
        super().__init__(parent, bg=th.BG)
        from extras import SearchCombo
        self.ctl = ctl
        self.owner = self.body = None
        self.groups: list[list[str]] = []   # cada item da lista 'Conjunto': os arquivos dele
        self.paths: list[str] = []
        self.costumes = []
        self.data = None
        self.names: list[str] = []          # nomes mostrados (na ordem da prévia)
        self._stamp = None
        self._quiet = False
        ab = tk.Frame(self, bg=th.BG)               # A e B do Mixer: um clique troca, nenhum dos dois se perde
        ab.pack(fill="x", padx=12, pady=(8, 2))
        self.side_btn = {}
        for k in ("A", "B"):
            self.side_btn[k] = b = th.Button(ab, text=k, command=lambda k=k: ctl.view_side(k))
            b.pack(side="left", padx=(0, 6))
        th.tooltip(self.side_btn["A"], "Mostra o personagem A (o que você abriu primeiro)")
        th.tooltip(self.side_btn["B"], "Mostra o B: o outro personagem ou conjunto que você escolheu depois")
        self.send_btn = th.Button(ab, text="Enviar para B", command=self.send)
        self.send_btn.pack(side="right")
        th.tooltip(self.send_btn, "Copia a animação que está tocando para o conjunto do outro lado")
        top = tk.Frame(self, bg=th.BG)
        top.pack(fill="x", padx=12, pady=(2, 2))
        _lbl(top, "Animações de:", bg=th.BG).pack(side="left")
        self.char_cb = SearchCombo(top, values=ctl.labels, width=34)
        self.char_cb.pack(side="left", padx=(6, 12))
        self.char_cb.bind("<<ComboboxSelected>>", lambda e: self._pick_char(), add="+")
        _lbl(top, "Conjunto:", bg=th.BG).pack(side="left")
        self.set_cb = ttk.Combobox(top, state="readonly", width=30)
        self.set_cb.pack(side="left", padx=6)
        self.set_cb.bind("<<ComboboxSelected>>", lambda e: self._pick_set())
        b = th.Button(top, text="Carregar conjunto...", command=self.load_external)
        b.pack(side="left")
        th.tooltip(b, "Abre um conjunto (.igb) de qualquer pasta, ou vários .igb de animação solta de uma vez")
        row = tk.Frame(self, bg=th.BG)
        row.pack(fill="x", padx=12, pady=(2, 4))
        _lbl(row, "Corpo:", bg=th.BG).pack(side="left")
        self.body_cb = SearchCombo(row, values=ctl.labels, width=34)
        self.body_cb.pack(side="left", padx=(6, 12))
        self.body_cb.bind("<<ComboboxSelected>>", lambda e: self._pick_body(), add="+")
        _lbl(row, "Traje:", bg=th.BG).pack(side="left")
        self.skin_cb = ttk.Combobox(row, state="readonly", width=30)
        self.skin_cb.pack(side="left", padx=6)
        self.skin_cb.bind("<<ComboboxSelected>>", lambda e: self._load_skin())
        self.edit_btn = th.Button(row, text="Editar esta animação", command=lambda: ctl.edit_current())
        self.edit_btn.pack(side="right")
        self.info = _lbl(self, "", "dim", th.UI_S, bg=th.BG)
        self.info.pack(fill="x", padx=12)
        pw = tk.PanedWindow(self, orient="horizontal", bg=th.BG, sashwidth=6, borderwidth=0)
        pw.pack(fill="both", expand=True, padx=12, pady=8)
        left = tk.Frame(pw, bg=th.PANEL)
        pw.add(left, minsize=th.px(180), width=th.px(250))
        f = tk.Frame(left, bg=th.PANEL)
        f.pack(fill="x", padx=6, pady=6)
        _lbl(f, "Filtrar:").pack(side="left")
        self.filter = tk.StringVar()
        ttk.Entry(f, textvariable=self.filter).pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.filter.trace_add("write", lambda *a: self._fill_list())
        self.tv = ttk.Treeview(left, show="tree", selectmode="browse")
        self.tv.column("#0", width=th.px(200), stretch=True)
        sb = ttk.Scrollbar(left, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._picked())
        self.tv.bind("<Double-1>", lambda e: ctl.edit_current() if self.tv.identify_row(e.y) else None)
        self.view = ModelView(pw, allow_gpu=True)
        pw.add(self.view, minsize=th.px(420))
        self.view.anim_cb.bind("<<ComboboxSelected>>", lambda e: self._from_view(), add="+")
        self.view.set_model(None, "Escolha um personagem.")
        self.show_sides()

    # ---- A e B ----------------------------------------------------------------------------
    def show_sides(self):
        """Atualiza os botões A e B e o Enviar com o que está em cada lado."""
        cur = self.ctl._lado
        for k, b in self.side_btn.items():
            t = self.ctl.side_label(k)
            _btn_text(b, f"{k}:  {t}" if t else f"{k}:  vazio", accent=k == cur and bool(t))
            b.configure(state="normal" if t else "disabled")
            b.set_accent(k == cur and bool(t))
        o = "B" if cur == "A" else "A"
        self.send_btn.configure(text=f"Enviar esta animação para {o}",
                                state="normal" if self.ctl.side_label(o) and not self.ctl.side[o]["ext"] else "disabled")

    def send(self):
        """Envia a animação que está na prévia para o personagem do outro lado."""
        self.view.stop()
        self.info.configure(text=self.ctl.send())

    # ---- o que mostrar ------------------------------------------------------------------
    def open(self, paths, name=None, owner=None, body=None, skin=None):
        """Mostra a animação `name` dos arquivos `paths`; owner = dono do conjunto (None: carregado do computador);
        skin = número do traje."""
        paths = [os.path.abspath(p) for p in paths]
        self.owner = owner
        self.char_cb.set("")
        if owner is not None:
            self._show_char(self.char_cb, owner)
        self._fill_sets(paths)
        body = body or owner or self.body
        with self.view.quiet():
            if body is not self.body or self.data is None or skin not in (None, self.cur_skin()):
                self._set_body(body, skin)
            self._load_set(paths, name)

    def _show_char(self, cb, c):
        i = self.ctl.char_pos(c)
        cb.set(self.ctl.labels[i] if i >= 0 else c.display)

    def _fill_sets(self, paths):
        own = [[p] for p in (self.ctl.sets_of(self.owner) if self.owner is not None else [])]
        self.groups = own + [list(x["paths"]) for x in self.ctl.loaded]
        labels = [os.path.basename(g[0]) for g in own] + ["[do computador] " + x["label"] for x in self.ctl.loaded]
        key = [_norm(p) for p in paths]
        i = next((i for i, g in enumerate(self.groups) if [_norm(p) for p in g] == key), -1)
        if i < 0 and paths:
            self.groups.append(list(paths))
            labels.append(os.path.basename(paths[0]))
            i = len(labels) - 1
        self.set_cb.configure(values=labels)
        self.set_cb.set("")
        if i >= 0:
            self.set_cb.current(i)

    def _pick_char(self):
        i = self.char_cb.current()
        if i < 0:
            return
        c = self.ctl.chars[i]
        own = self.body is None or self.body is self.owner   # corpo escolhido à parte continua o mesmo
        self.open(self.ctl.best_set(c), self.cur_name(), c, c if own else self.body)

    def _pick_set(self):
        i = self.set_cb.current()
        if 0 <= i < len(self.groups):
            self._load_set(self.groups[i], self.cur_name())

    def _pick_body(self):
        i = self.body_cb.current()
        if i >= 0:
            keep = self.cur_name()
            with self.view.quiet():
                self._set_body(self.ctl.chars[i])
                self._load_set(self.paths, keep)

    def load_external(self):
        got = self.ctl.ask_external()
        if got:
            self.open(got["paths"], self.cur_name(), None, self.body)

    # ---- corpo ----------------------------------------------------------------------------
    def _set_body(self, ch, skin=None):
        self.body = ch
        self.costumes = []
        if ch is not None:
            self._show_char(self.body_cb, ch)
            try:
                self.costumes = core.costumes(core.hero(core.book_for(ch).root(), ch.name) or ch.stats)
            except Exception:  # noqa: BLE001
                self.costumes = []
        self.skin_cb["values"] = [core.costume_label(c) for c in self.costumes] or ["(sem skin)"]
        self.skin_cb.current(next((i for i, c in enumerate(self.costumes) if c[1] == skin), 0))
        self._load_skin(reload=False)

    def cur_skin(self):
        """Número do traje escolhido."""
        i = self.skin_cb.current()
        return self.costumes[i][1] if 0 <= i < len(self.costumes) else None

    def _load_skin(self, reload=True):
        keep = self.cur_name()
        self.data = None
        c = self.costumes[self.skin_cb.current()] if self.costumes else None
        p = core.skin_path(self.body.proj, c[1]) if c else None
        msg = ("Escolha em 'Corpo' o personagem que vai mostrar a animação." if self.body is None
               else "Skin não encontrada para este personagem.")
        if p and os.path.isfile(p):
            try:
                data = core.read(p)
                self.view.set_model(igb.load_model(data))
                self.data = data
            except Exception as e:  # noqa: BLE001
                msg = f"Não consegui abrir a skin: {e}"
        if self.data is None:
            self.view.set_model(None, msg)
        if reload:
            self._load_set(self.paths, keep)

    # ---- animações --------------------------------------------------------------------------
    def _load_set(self, paths, want=None):
        self.paths = list(paths)
        self._stamp = _mtimes(self.paths)
        self.names = []
        if self.data is not None:
            # vários .igb soltos podem repetir o nome: o repetido aparece com o nome do arquivo ao lado
            if self.view.set_animations(self.data, self.paths, whole=self.paths):
                self.names = [n for n in self.view._anim_names if n]
            else:
                self.view.set_model(None, "Esta skin não tem esqueleto (não dá para animar).")
                self.data = None
        self._fill_list()
        self.info.configure(text="")
        if self.names:
            self.play(want if want in self.names else "idle" if "idle" in self.names else self.names[0])
        elif self.data is not None and self.paths:
            self.info.configure(text=f"Nenhuma animação lida de {os.path.basename(self.paths[0])}.")

    def _fill_list(self):
        words = self.filter.get().lower().split()
        cur = self.cur_name()
        self._quiet = True
        self.tv.delete(*self.tv.get_children())
        for i, n in enumerate(self.names):
            if all(w in n.lower() for w in words):
                self.tv.insert("", "end", iid=str(i), text=n)
        self._mark(cur)

    def _mark(self, name):
        """Marca na lista sem tocar de novo (o aviso de seleção do Tk chega depois: _picked compara com a atual)."""
        self._quiet = True
        iid = str(self.names.index(name)) if name in self.names else ""
        if iid and self.tv.exists(iid):
            self.tv.selection_set(iid)
            self.tv.see(iid)
        else:
            self.tv.selection_set(())
        self._quiet = False

    def cur_name(self):
        """Nome mostrado da animação que está na prévia."""
        c = self.view.cur
        return next((n for n in self.names if self.view.anims.get(n) is c), None) if c is not None else None

    def _picked(self):
        sel = self.tv.selection()
        if self._quiet or not sel:
            return
        name = self.names[int(sel[0])]
        if name != self.cur_name():
            self.play(name)

    def _from_view(self):
        """Escolhida na lista embaixo da prévia."""
        name = self.cur_name()
        if name:
            self.play(name)
        else:
            self._mark(None)

    def play(self, name):
        v = self.view
        with v.quiet():
            v.stop()
            v.anim_cb.current(v._anim_names.index(name))
            v._pick_anim()
            v.toggle_play()
        self._mark(name)
        a = v.cur
        bones = {b[0] for b in v.skel.bones if b[0]}
        hit = sum(n in bones for n in a.tracks)
        self.info.configure(text=f"{a.name} de {a.source}  ·  {a.duration:.2f} s  ·  {hit} de {len(a.tracks)} trilhas casam "
                                 "com os ossos deste corpo" + ("" if hit else "  (esqueleto diferente: não vai mexer)"))
        src = next((p for p in self.paths if os.path.splitext(os.path.basename(p))[0] == a.source), None)
        if src:   # animação que veio dentro da própria skin não tem conjunto para editar
            self.ctl.set_focus(self.paths, src, a.name, self.owner, self.body, self.cur_skin())

    def refresh(self):
        """Relê se o conjunto mudou no disco (copiou, renomeou, gravou uma editada)."""
        if self.paths and _mtimes(self.paths) != self._stamp:
            self._load_set(self.paths, self.cur_name())


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def _mtimes(paths):
    return [os.path.getmtime(p) if os.path.isfile(p) else None for p in paths]
