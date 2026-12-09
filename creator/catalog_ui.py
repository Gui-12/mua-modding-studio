"""Aba "Catálogo de poderes": busca geral nos poderes do jogo base (e, se quiser, do mod), com tier, tipo e dano,
para escolher e mandar direto para a lista de poderes do assistente ou de 'Editar poderes'."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import theme as th
import extras
import project as pj

from . import catalog as C
from . import powers as P

KINDS = [("", "Todos"), ("power", "Poderes"), ("boost", "Boosts"), ("xtreme", "Xtreme")]
TIERS = ["", "T1", "T2", "T3", "T4", "T5", "Boost T1", "Boost T2", "Xtreme"]
TIER_HELP = ("Tier = em que ponto da progressão o poder libera no jogo original: T1 nível 1, T2 nível 5, T3 nível 10, "
             "T4 nível 17, T5 nível 20; Boost T1 nível 2, Boost T2 nível 14; Xtreme nível 10. Ao criar, os níveis são "
             "refeitos pela ordem da sua lista.")


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "faint": th.FAINT, "ok": th.OK, "warn": th.WARN_SOFT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


class CatalogTab(ttk.Frame):
    def __init__(self, parent, win):
        super().__init__(parent, padding=(16, 12))
        self.win = win
        self.cats: list[C.Catalog] = []
        self.rows: dict[str, tuple[C.Catalog, C.Entry]] = {}

        row = ttk.Frame(self)
        row.pack(fill="x")
        _lbl(row, "Jogo base:").pack(side="left")
        self.root_var = tk.StringVar(value=win.catalog_root)
        ttk.Entry(row, textvariable=self.root_var, width=48).pack(side="left", padx=8)
        th.Button(row, text="Escolher pasta...", command=self.pick_root).pack(side="left")
        self.mod_var = tk.BooleanVar(value=bool(win.settings.get("catalog_mod", False)))
        th.Check(row, text="Incluir os personagens do mod atual", variable=self.mod_var, command=self.reload).pack(side="left", padx=12)
        self.count = _lbl(row, "", "dim", th.UI_S)
        self.count.pack(side="right")

        row = ttk.Frame(self)
        row.pack(fill="x", pady=(10, 6))
        self.q = tk.StringVar()
        th.SearchEntry(row, self.q, "Buscar por nome, descrição, personagem, tipo... (ex.: fire, shield, stun, Thor)",
                       bg=th.PANEL).pack(side="left", fill="x", expand=True)
        self.f_kind = ttk.Combobox(row, state="readonly", width=10, values=[b for _, b in KINDS])
        self.f_kind.current(0)
        self.f_tier = ttk.Combobox(row, state="readonly", width=14, values=["Todos os tiers"] + TIERS[1:])
        self.f_tier.current(0)
        self.f_short = ttk.Combobox(row, state="readonly", width=16, values=["Todas categorias"])
        self.f_short.current(0)
        self.f_char = ttk.Combobox(row, state="readonly", width=18, values=["Todos personagens"])
        self.f_char.current(0)
        for w in (self.f_kind, self.f_tier, self.f_short, self.f_char):
            w.pack(side="left", padx=(6, 0))
            w.bind("<<ComboboxSelected>>", lambda e: self.fill())
        self.q.trace_add("write", lambda *a: self.fill())

        pw = ttk.Panedwindow(self, orient="vertical")
        pw.pack(fill="both", expand=True)
        split = ttk.Panedwindow(pw, orient="horizontal")   # lista | prévia 3D do golpe
        top = ttk.Frame(split)
        cols = ("char", "tier", "lvl", "short", "dmgtype", "dmg", "ep")
        self.tree = ttk.Treeview(top, columns=cols, show="tree headings", selectmode="extended")
        for c, t, w, a in (("#0", "Poder", 210, "w"), ("char", "Personagem", 150, "w"), ("tier", "Tier", 80, "center"),
                           ("lvl", "Nível", 50, "center"), ("short", "Categoria", 95, "w"), ("dmgtype", "Tipo de dano", 110, "w"),
                           ("dmg", "Dano (nv.1 → máx)", 150, "w"), ("ep", "Energia", 80, "w")):
            self.tree.heading(c, text=t, command=lambda c=c: self.sort(c))
            self.tree.column(c, width=th.px(w), anchor=a, stretch=c in ("#0",))
        vsb = ttk.Scrollbar(top, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        th.tree_tooltips(self.tree)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show())
        self.tree.bind("<Double-1>", lambda e: self.send("wizard"))
        split.add(top, weight=3)
        self.prev_box = tk.Frame(split, bg=th.PANEL)
        split.add(self.prev_box, weight=2)
        self.preview = None
        self._lbl_prev = _lbl(self.prev_box, "Clique num poder para ver o herói de origem executando o golpe.", "dim", th.UI_S,
                              wraplength=th.px(360))
        self._lbl_prev.pack(fill="x", padx=10, pady=10)
        pw.add(split, weight=4)
        bottom = ttk.Frame(pw)
        self.detail = extras._text(bottom, height=4)
        self.detail.configure(font=th.UI_S)
        self.detail.pack(fill="both", expand=True)
        pw.add(bottom, weight=1)

        b = ttk.Frame(self)
        b.pack(fill="x", pady=(8, 0), side="bottom", before=pw)
        th.Button(b, text="+ Adicionar ao personagem novo (Assistente)", style="Accent.TButton",
                  command=lambda: self.send("wizard")).pack(side="left")
        th.Button(b, text="Trocar o poder selecionado no Assistente", command=lambda: self.send("replace")).pack(side="left", padx=6)
        th.Button(b, text="+ Adicionar em Editar poderes", command=lambda: self.send("edit")).pack(side="left")
        self.msg = _lbl(b, "Duplo clique adiciona ao Assistente. Dá para selecionar vários com Ctrl/Shift.", "dim", th.UI_S)
        self.msg.pack(side="left", padx=12)
        _lbl(self, TIER_HELP, "faint", th.UI_XS, wraplength=th.px(1100)).pack(fill="x", pady=(6, 0), side="bottom", before=b)
        self._sort = None
        self.after_idle(self.reload)

    # ---------------------------------------------------------------- dados
    def pick_root(self):
        d = filedialog.askdirectory(parent=self.win, title="Pasta do MUA original (a que contém data e packages)",
                                    initialdir=self.root_var.get() or None)
        if d:
            root = pj.find_game_root(d)
            if not root:
                return messagebox.showwarning("Catálogo", "Essa pasta não tem data e packages de um MUA.", parent=self.win)
            self.root_var.set(os.path.normpath(root))
            self.win.set_catalog_root(self.root_var.get())
            self.reload()

    def reload(self):
        self.win.settings["catalog_mod"] = self.mod_var.get()
        self.cats = []
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            if self.win.cat_proj is not None:
                self.cats.append(C.Catalog(self.win.cat_proj, "MUA original").load(self._progress))
            if self.mod_var.get():
                self.cats.append(C.Catalog(self.win.host.proj, "Mod atual").load(self._progress))
        except Exception as e:
            messagebox.showerror("Catálogo", f"Não consegui mapear os poderes: {e}", parent=self.win)
        finally:
            self.configure(cursor="")
        shorts = sorted({e.short for c in self.cats for e in c.entries if e.short})
        self.f_short.configure(values=["Todas categorias"] + shorts)
        self.f_short.current(0)
        self.char_list = sorted({(e.display, e.char) for c in self.cats for e in c.entries})
        self.f_char.configure(values=["Todos personagens"] + [d for d, _ in self.char_list])
        self.f_char.current(0)
        if not self.cats:
            self.count.configure(text="Escolha a pasta do MUA original para mapear os poderes.", fg=th.WARN_SOFT)
        self.fill()

    def _progress(self, i, n, name):
        self.count.configure(text=f"mapeando {i + 1}/{n}: {name}...", fg=th.DIM)
        self.update_idletasks()

    def fill(self):
        kind = KINDS[self.f_kind.current()][0] if self.f_kind.current() > 0 else ""
        tier = self.f_tier.get() if self.f_tier.current() > 0 else ""
        short = self.f_short.get() if self.f_short.current() > 0 else ""
        char = self.char_list[self.f_char.current() - 1][1] if self.f_char.current() > 0 else ""
        t = self.tree
        t.delete(*t.get_children())
        self.rows = {}
        total = 0
        for cat in self.cats:
            res = cat.search(self.q.get(), kind=kind, tier=tier, char=char, short=short)
            total += len(cat.entries)
            for e in res:
                iid = t.insert("", "end", text=e.name, values=(e.display + ("" if len(self.cats) == 1 else f"  [{e.source}]"),
                                                               e.tier, e.level if e.level < 99 else "?", e.short, e.damage or "-",
                                                               e.dmg_range or "-", e.energy or "-"))
                self.rows[iid] = (cat, e)
        if self.cats:
            self.count.configure(text=f"{len(self.rows)} de {total} poderes", fg=th.DIM)
        if self._sort:
            self.sort(self._sort, keep=True)

    def sort(self, col, keep=False):
        if not keep:
            self._sort = col if self._sort != col else None
        if not self._sort:
            return
        items = list(self.tree.get_children())

        def key(i):
            v = self.tree.item(i, "text") if col == "#0" else self.tree.set(i, col)
            try:
                return (0, float(str(v).split()[0]))
            except (ValueError, IndexError):
                return (1, str(v).lower())
        for n, i in enumerate(sorted(items, key=key)):
            self.tree.move(i, "", n)

    def show(self):
        sel = [s for s in self.tree.selection() if s in self.rows]
        if not sel:
            return
        cat, e = self.rows[sel[0]]
        L = [f"{e.name}   —   {e.display}   ({e.tier}, libera no nível {e.level if e.level < 99 else '?'}, {e.short})", "",
             e.description or "(sem descrição)", "",
             f"Dano: {e.dmg_range or '-'}   ·   tipo: {e.damage or '-'}   ·   energia: {e.energy or '-'}",
             f"Talento: {e.talent}   ·   moves no powerstyle: {e.moves or '-'}   ·   animação: {e.animenum or '-'}"]
        if len(sel) > 1:
            L += ["", f"{len(sel)} poderes selecionados."]
        extras.show_plan(self.detail, "\n".join(L))
        ch = cat.character(e.char)
        move = next((m for t, _, m in ch.powers() if t == e.talent), "") if ch is not None else ""
        if ch is not None and move:
            if self.preview is None:
                from .preview import PowerPreview
                self._lbl_prev.destroy()
                self.preview = PowerPreview(self.prev_box, self.win.host)
                self.preview.pack(fill="both", expand=True)
            self.preview.prefer = self.win.base   # corpo do personagem do Assistente, se houver e animar
            body = self.win.current_body() if hasattr(self.win, "current_body") else None
            self.preview.show(ch, move, f"{e.name}  ·  {e.display}", body=body)

    # ---------------------------------------------------------------- mandar para as listas
    def selected(self):
        out = []
        for s in self.tree.selection():
            if s in self.rows:
                cat, e = self.rows[s]
                ch = cat.character(e.char)
                if ch is not None:
                    out.append((ch, e))
        return out

    def send(self, where):
        items = self.selected()
        if not items:
            return self._msg("Selecione um poder na lista.", "warn")
        w = self.win
        if where == "replace":
            pp = w.pp
            if w.base is None or pp.cur is None:
                return self._msg("Escolha o personagem-base no Assistente e selecione um poder na etapa Poderes.", "warn")
            ch, e = items[0]
            pp.cur.src, pp.cur.talent = ch, e.talent
            pp.cur.var_scale, pp.cur.fields, pp.cur.field_scale = {}, {}, {}
            pp.cur.name = pp.cur.short = pp.cur.desc = ""
            pp.add_chars([ch])
            pp.refresh_list()
            return self._msg(f"Poder {pp.slots.index(pp.cur) + 1} do Assistente agora é {e.name} ({e.display}).", "ok")
        if where == "edit":
            w._ensure_tab("edit")   # a aba Editar poderes é montada na primeira vez que é usada
        pp = w.pp if where == "wizard" else w.ed_pp
        if where == "wizard" and w.base is None:
            return self._msg("Escolha primeiro o personagem-base no Assistente (etapa 1).", "warn")
        if where == "edit" and w.ed_owner is None:
            return self._msg("Escolha primeiro o personagem na aba Editar poderes.", "warn")
        for ch, e in items:
            pp.add_chars([ch])
            pp.slots.append(P.PowerSlot(src=ch, talent=e.talent, orig=-1))
        pp.refresh_list(select=len(pp.slots) - 1)
        names = ", ".join(e.name for _, e in items)
        self._msg(f"Adicionado{'s' if len(items) > 1 else ''} em {'Assistente › Poderes' if where == 'wizard' else 'Editar poderes'}: {names}", "ok")

    def _msg(self, text, kind):
        self.msg.configure(text=text, fg={"ok": th.OK, "warn": th.WARN_SOFT}.get(kind, th.DIM))
