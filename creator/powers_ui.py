"""Painel de poderes: lista "Poder 1..N" + editor (técnica, nome, ajuste fino) sem mexer em código.

Inspirado no Z Warriors (BT3): cada slot aprende a técnica de qualquer lutador, renomeia e faz ajuste fino
com barras mostrando "% do original"; e no criador de poderes do Freedom Force: escolhas por magnitude
(tipo de dano, empurrão) em vez de números soltos.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox

import theme as th
import extras

from . import powers as P

SHORT_TYPES = ("Melee", "Projectile", "Radial", "Special", "Boost", "Xtreme", "Summon", "Trap")


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "accent": th.ACCENT,
          "faint": th.FAINT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


class ScaleRow(tk.Frame):
    """Barra de 25% a 300% do original, com o valor e a prévia ao lado (ajuste fino estilo BT3)."""

    def __init__(self, parent, label, explain, value: float, on_change, preview=None, lo=25, hi=300, compact=False):
        super().__init__(parent, bg=th.PANEL)
        self.on_change, self.preview = on_change, preview
        top = tk.Frame(self, bg=th.PANEL)
        top.pack(fill="x")
        _lbl(top, label, "strong", th.UI_B, **({} if compact else {"width": 22})).pack(side="left")
        bar = top
        if compact:   # coluna estreita (inspetor da Ficha): a barra vai para a linha de baixo
            bar = tk.Frame(self, bg=th.PANEL)
            bar.pack(fill="x", pady=(2, 0))
        self.slider = th.ctk.CTkSlider(bar, from_=lo, to=hi, number_of_steps=(hi - lo) // 5, width=th.px(260) / th.SCALE,
                                       button_color=th.C("ACCENT"), button_hover_color=th.C("ACCENT_HOVER"),
                                       progress_color=th.C("ACCENT"), fg_color=th.C("SURFACE"), bg_color=th.T(th.PANEL),
                                       command=self._moved)
        self.slider.set(round(value * 100))
        self.pct = _lbl(top, "", "accent", th.UI_B, width=6)
        back = th.Button(bar, text="100%", command=lambda: (self.slider.set(100), self._moved(100)))
        if compact:
            self.pct.configure(anchor="e")
            self.pct.pack(side="right")
            back.pack(side="right", padx=(6, 0))
            self.slider.pack(side="left", fill="x", expand=True)
        else:
            self.slider.pack(side="left", padx=(0, 10))
            self.pct.pack(side="left")
            back.pack(side="left", padx=6)
        self.prev = _lbl(self, "", "dim", th.MONO_S)
        self.prev.pack(fill="x", padx=(4, 0))
        ex = _lbl(self, explain, "faint", th.UI_XS)
        ex.pack(fill="x", padx=(4, 0))
        self.bind("<Configure>", lambda e: [x.configure(wraplength=max(120, e.width - 8)) for x in (ex, self.prev)])
        self._show(value)

    def _show(self, k):
        self.pct.configure(text=f"{round(k * 100)}%", fg=th.ACCENT if abs(k - 1) > 1e-6 else th.DIM)
        if self.preview:
            self.prev.configure(text=self.preview(k))

    def _moved(self, v):
        k = round(float(v)) / 100
        self._show(k)
        self.on_change(k)


def _opt_label(opts, v):
    return next((b for a, b in opts if a == v), v)


def fine_rows(inner, d, s, set_scale, set_field, reset=None, compact=False):
    """Monta as barras de ajuste fino de um poder em 'inner' (Criador e Ficha do personagem).
    d = PowerData, s = PowerSlot com os ajustes; set_scale(dict, chave, k) e set_field(chave, valor ou None).
    compact=True: coluna estreita (rótulo em cima, controle embaixo)."""
    th.section_title(inner, "Valores por nível (talento)", bg=th.PANEL, pady=(8, 6))
    any_var = False
    for i, var, lab, exp, vals in d.variables():
        if lab == "Nível para liberar":
            continue
        any_var = True
        ScaleRow(inner, lab, exp + f"   ({var})", s.var_scale.get(i, 1.0),
                 lambda k, i=i: set_scale(s.var_scale, i, k),
                 preview=lambda k, vals=vals: P.preview_values(vals, k), compact=compact).pack(fill="x", pady=(0, 10), padx=4)
    if not any_var:
        _lbl(inner, "Este poder não tem valores por nível.", "dim").pack(fill="x", padx=4)
    fields = d.fields()
    th.section_title(inner, "Golpe e projétil (powerstyle e entidades)", bg=th.PANEL, pady=(12, 6))
    if not fields:
        _lbl(inner, "Nada simples para ajustar aqui (o poder não tem golpe, área ou projétil com valores fixos).",
             "dim", wraplength=th.px(330 if compact else 560)).pack(fill="x", padx=4)
    for key in P.FIELDS:
        if key not in fields:
            continue
        lab, exp, kind = P.FIELDS[key]
        cur = sorted(set(fields[key]))
        if kind in ("choice_dmg", "choice_kb"):
            opts = P.DAMAGE_TYPES if kind == "choice_dmg" else P.KNOCKBACK
            row = tk.Frame(inner, bg=th.PANEL)
            row.pack(fill="x", pady=(0, 10), padx=4)
            _lbl(row, lab, "strong", th.UI_B, width=22).pack(side="top" if compact else "left", anchor="w")
            labels = ["(manter: " + ", ".join(_opt_label(opts, v) for v in cur) + ")"] + [b for _, b in opts]
            cb = ttk.Combobox(row, values=labels, state="readonly", width=28)
            val = s.fields.get(key)
            cb.current(1 + [a for a, _ in opts].index(val) if val in [a for a, _ in opts] else 0)
            cb.pack(side="left")
            cb.bind("<<ComboboxSelected>>", lambda e, cb=cb, key=key, opts=opts: set_field(key, None if cb.current() == 0 else opts[cb.current() - 1][0]))
            _lbl(inner, exp, "faint", th.UI_XS, wraplength=th.px(330 if compact else 560)).pack(fill="x", padx=8, pady=(0, 10))
            row.pack_configure(pady=(0, 2))
        elif kind == "scale":
            ScaleRow(inner, lab, exp, s.field_scale.get(key, 1.0), lambda k, key=key: set_scale(s.field_scale, key, k),
                     preview=lambda k, cur=cur, key=key: "atual: " + ", ".join(P.scale_value(v, k, key in ("maxrange", "speed"))
                                                                             if abs(k - 1) > 1e-6 else v for v in cur), compact=compact).pack(fill="x", pady=(0, 10), padx=4)
        elif kind == "bool":
            v = tk.BooleanVar(value=(s.fields.get(key, "true" if "true" in cur else "false") == "true"))
            th.Check(inner, text=f"{lab}   (atual: {', '.join(cur)})", variable=v,
                     command=lambda v=v, key=key: set_field(key, "true" if v.get() else "false")).pack(anchor="w", padx=4, pady=(0, 10))
        elif kind == "int":
            row = tk.Frame(inner, bg=th.PANEL)
            row.pack(fill="x", pady=(0, 10), padx=4)
            _lbl(row, lab, "strong", th.UI_B, width=22).pack(side="left")
            v = tk.StringVar(value=s.fields.get(key, cur[0] if len(cur) == 1 else ""))
            ttk.Spinbox(row, from_=1, to=30, textvariable=v, width=6).pack(side="left")
            _lbl(row, f"atual: {', '.join(cur)}", "dim", th.UI_S).pack(side="left", padx=10)
            _lbl(inner, exp, "faint", th.UI_XS, wraplength=th.px(330 if compact else 560)).pack(fill="x", padx=8, pady=(0, 10))
            row.pack_configure(pady=(0, 2))
            v.trace_add("write", lambda *a, v=v, key=key, cur=cur: set_field(
                key, v.get().strip() if v.get().strip().isdigit() and v.get().strip() not in (cur if len(cur) == 1 else []) else None))
    if reset is not None:
        th.Button(inner, text="Voltar todos os ajustes ao original", command=reset).pack(anchor="w", padx=4, pady=(6, 12))


class PowersPanel(tk.Frame):
    """owner: personagem dono dos poderes (para saber o que é 'mantido'); chars: de quem dá para aprender."""

    def __init__(self, parent, chars, on_change=None, main_proj=None, on_catalog=None, host=None, checked=False):
        """checked=True: 'chars' já vem só com quem tem talentos e powerstyle (não relê os pacotes de novo)."""
        super().__init__(parent, bg=th.PANEL)
        self.main_proj = main_proj
        self.host = host
        self.preview = None   # prévia 3D do golpe (criada na primeira vez que a aba Técnica mostra um poder)
        self.body_fn = None   # () -> (skin .igb, rótulo): o corpo da prévia (a skin escolhida do personagem atual)
        self._shown = None
        self.chars = [c for c in chars if not getattr(c, "is_npc", False)
                      and (checked or (c.talents_path and c.powerstyle_path))]
        self.on_change = on_change
        self.owner = None
        self.slots: list[P.PowerSlot] = []
        self.cur: P.PowerSlot | None = None
        self.data: P.PowerData | None = None
        self._busy = False

        left = tk.Frame(self, bg=th.PANEL, width=th.px(330))
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        bar = th.Flow(left)  # a coluna tem 330 px fixos: se os botões não couberem, quebram para a linha de baixo
        bar.pack(fill="x", pady=(0, 6))
        bar.add(th.Button(bar, text="+ Poder", command=self.add))
        bar.add(th.Button(bar, text="Remover", command=self.remove))
        bar.add(th.Button(bar, text="↑", command=lambda: self.move(-1)))
        bar.add(th.Button(bar, text="↓", command=lambda: self.move(1)))
        if on_catalog:
            bar.add(th.Button(bar, text="Catálogo...", command=on_catalog))
        self.tree = ttk.Treeview(left, columns=("info",), show="tree", selectmode="browse")
        self.tree.column("#0", width=th.px(190))
        self.tree.column("info", width=th.px(120))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._select())
        th.tree_tooltips(self.tree)
        self.count_lbl = _lbl(left, "", "dim", th.UI_XS, wraplength=th.px(310))
        self.count_lbl.pack(fill="x", pady=(4, 0))

        right = tk.Frame(self, bg=th.PANEL)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.head = _lbl(right, "", "strong", th.H3)
        self.head.pack(fill="x")
        self.sub = _lbl(right, "", "dim", th.UI_S)
        self.sub.pack(fill="x", pady=(0, 6))
        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True)
        self._tab_tech()
        self._tab_name()
        self.fine = th.ScrollFrame(self.nb, bg=th.PANEL)
        self.nb.add(self.fine, text="  Ajuste fino  ")

    # ---------------------------------------------------------------- dados
    def load(self, owner, slots: list[P.PowerSlot]):
        self.owner = owner
        self.slots = list(slots)
        self.refresh_list(select=0)

    def refresh_list(self, select: int | None = None):
        t = self.tree
        keep = select if select is not None else (self.slots.index(self.cur) if self.cur in self.slots else 0)
        t.delete(*t.get_children())
        for i, s in enumerate(self.slots):
            try:
                d = P.PowerData(s.src, s.talent)
                nm, kind = s.name or d.descname or s.talent, d.kind()
            except Exception:
                nm, kind = s.talent or "(vazio)", "?"
            own = self._is_own(s)
            info = ("" if own else f"de {s.src.display}") + (f"  ✎{s.changes()}" if s.changes() else "")
            t.insert("", "end", iid=str(i), text=f"Poder {i + 1}: {nm}", values=(info or kind,))
        self.count_lbl.configure(text=f"{len(self.slots)} poder(es). O jogo mostra até 7 poderes, 3 boosts e 1 Xtreme "
                                      "na tela de poderes.")
        if self.slots:
            keep = max(0, min(keep, len(self.slots) - 1))
            t.selection_set(str(keep))
            t.see(str(keep))
        else:
            self.cur = None
            self._fill()
        if self.on_change:
            self.on_change()

    def _is_own(self, s: P.PowerSlot) -> bool:
        o = self.owner
        if o is None or s.src is None or s.orig < 0:
            return False
        try:
            return s.src.name.lower() == o.name.lower() and s.src.proj.root == o.proj.root and s.talent == o.powers()[s.orig][0]
        except IndexError:
            return False

    def _select(self):
        sel = self.tree.selection()
        if not sel:
            return
        self.cur = self.slots[int(sel[0])]
        self._fill()

    def _changed(self, relist=False):
        if self._busy:
            return
        if relist:
            self.refresh_list()
        else:
            if self.cur in self.slots:
                i = self.slots.index(self.cur)
                info = ("" if self._is_own(self.cur) else f"de {self.cur.src.display}") + \
                       (f"  ✎{self.cur.changes()}" if self.cur.changes() else "")
                nm = self.cur.name or (self.data.descname if self.data else self.cur.talent)
                self.tree.item(str(i), text=f"Poder {i + 1}: {nm}", values=(info,))
            if self.on_change:
                self.on_change()

    # ---------------------------------------------------------------- lista
    def add(self):
        src = self.owner if self.owner is not None else (self.chars[0] if self.chars else None)
        if src is None:
            return
        pw = src.powers()
        s = P.PowerSlot(src=src, talent=pw[0][0] if pw else "", orig=-1)
        self.slots.append(s)
        self.refresh_list(select=len(self.slots) - 1)
        self.nb.select(0)

    def _char_labels(self):
        return [f"{c.display}   ({c.name})" + ("" if (c.proj is self.main_proj if self.main_proj is not None
                                                       else getattr(c.proj, "kind", "jogo") == "jogo") else f"   [{c.proj.label}]")
                for c in self.chars]

    def add_chars(self, chars):
        """Personagens de outra pasta (ex.: catálogo do jogo base) passam a valer como fonte de técnica."""
        new = [c for c in chars if not any(x is c for x in self.chars)]
        if new:
            self.chars += new
            self.src_cb.set_values(self._char_labels())

    def remove(self):
        if self.cur in self.slots:
            i = self.slots.index(self.cur)
            self.slots.remove(self.cur)
            self.cur = None
            self.refresh_list(select=max(0, i - 1))

    def move(self, d):
        if self.cur not in self.slots:
            return
        i = self.slots.index(self.cur)
        j = i + d
        if 0 <= j < len(self.slots):
            self.slots[i], self.slots[j] = self.slots[j], self.slots[i]
            self.refresh_list(select=j)

    # ---------------------------------------------------------------- abas
    def _tab_tech(self):
        f = ttk.Frame(self.nb, padding=12)
        self.nb.add(f, text="  Técnica  ")
        _lbl(f, "De quem é a técnica?", "strong", th.UI_B).pack(fill="x")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=(6, 4))
        _lbl(row, "Personagem:", width=12).pack(side="left")
        self.src_cb = extras.SearchCombo(row, values=self._char_labels(), width=44)
        self.src_cb.pack(side="left", padx=6)
        self.src_cb.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self._src_picked), add="+")
        row = ttk.Frame(f)
        row.pack(fill="x", pady=4)
        _lbl(row, "Poder:", width=12).pack(side="left")
        self.tal_cb = ttk.Combobox(row, state="readonly", width=60)
        self.tal_cb.pack(side="left", padx=6)
        self.tal_cb.bind("<<ComboboxSelected>>", lambda e: self._tal_picked())
        self.tal_names: list[str] = []
        self.anim_var = tk.BooleanVar(value=True)
        self.snd_var = tk.BooleanVar(value=True)
        # embaixo, duas colunas: opções e descrição | prévia 3D (o golpe sendo executado) com a altura toda
        cols = tk.Frame(f, bg=th.PANEL)
        cols.pack(fill="both", expand=True, pady=(8, 0))
        lc = tk.Frame(cols, bg=th.PANEL)
        lc.pack(side="left", fill="y")
        self.anim_chk = th.Check(lc, text="Trazer as animações junto", variable=self.anim_var, command=self._opts)
        self.anim_chk.pack(anchor="w", pady=(2, 2))
        th.tooltip(self.anim_chk, "Importa as animações do golpe para o set do personagem (se ele não tiver as mesmas)")
        self.snd_chk = th.Check(lc, text="Copiar os sons", variable=self.snd_var, command=self._opts)
        self.snd_chk.pack(anchor="w")
        th.tooltip(self.snd_chk, "Copia os sons do poder para o banco de som do personagem")
        self.tech_info = extras._text(lc, height=12, width=34)
        self.tech_info.pack(fill="both", expand=True, pady=(8, 0))
        self.tech_info.configure(font=th.UI_S)
        self.prev_box = tk.Frame(cols, bg=th.PANEL)   # prévia 3D: o golpe executado (no corpo do personagem, se animar)
        self.prev_box.pack(side="left", fill="both", expand=True, padx=(10, 0))
        self.tech_tab = f
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self._preview_now(), add="+")

    def _tab_name(self):
        f = ttk.Frame(self.nb, padding=12)
        self.nb.add(f, text="  Nome  ")
        self.nv = {k: tk.StringVar() for k in ("name", "short")}
        g = ttk.Frame(f)
        g.pack(fill="x")
        _lbl(g, "Nome do poder:").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(g, textvariable=self.nv["name"], width=40).grid(row=0, column=1, sticky="w", padx=8)
        _lbl(g, "Tipo (aparece embaixo do nome):").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Combobox(g, textvariable=self.nv["short"], values=SHORT_TYPES, width=20).grid(row=1, column=1, sticky="w", padx=8)
        self.orig_name = _lbl(g, "", "faint", th.UI_XS)
        self.orig_name.grid(row=2, column=1, sticky="w", padx=8)
        _lbl(f, "Descrição (texto da tela de poderes):").pack(fill="x", pady=(12, 4))
        self.desc = tk.Text(f, height=6, bg=th.BG, fg=th.FG, insertbackground=th.FG, font=th.UI, wrap="word",
                            relief="flat", padx=8, pady=6)
        self.desc.pack(fill="x")
        _lbl(f, "Códigos como $PT_CHARGE, %variável e $DMG_PHYSICAL o jogo troca sozinho; pode deixar como estão.",
             "faint", th.UI_XS).pack(fill="x", pady=(4, 0))
        th.Button(f, text="Voltar ao nome e descrição originais", command=self._reset_name).pack(anchor="w", pady=(10, 0))
        for k, v in self.nv.items():
            v.trace_add("write", lambda *a, k=k: self._name_edit(k))
        self.desc.bind("<KeyRelease>", lambda e: self._name_edit("desc"))

    # ---------------------------------------------------------------- preencher
    def _fill(self):
        s = self.cur
        self._busy = True
        try:
            if s is None:
                self.head.configure(text="Nenhum poder")
                self.sub.configure(text="Use '+ Poder' para adicionar.")
                self.data = None
                return
            try:
                self.data = P.PowerData(s.src, s.talent)
            except Exception as e:
                self.data = None
                self.head.configure(text=s.talent or "(escolha um poder)")
                self.sub.configure(text=f"não consegui ler: {e}", fg=th.WARN_SOFT)
            d = self.data
            i = self.slots.index(s) + 1
            if d:
                self.head.configure(text=f"Poder {i}: {s.name or d.descname}")
                self.sub.configure(text=f"{d.kind()}   ·   técnica de {s.src.display} ({d.descname})   ·   animação {d.animenum or '-'}",
                                   fg=th.DIM)
            # técnica
            idx = next((k for k, c in enumerate(self.chars) if s.src is not None and c.name.lower() == s.src.name.lower()
                        and c.proj.root == s.src.proj.root), -1)
            if idx >= 0:
                self.src_cb.current(idx)
            self._fill_talents(s.src)
            if s.talent in self.tal_names:
                self.tal_cb.current(self.tal_names.index(s.talent))
            self.anim_var.set(s.anims)
            self.snd_var.set(s.sounds)
            own = self._is_own(s)
            for w in (self.anim_chk, self.snd_chk):
                w.state(["disabled"] if own else ["!disabled"])
            L = []
            if d:
                L += [d.descname + (f"  ({d.descshort})" if d.descshort else ""), "", d.description, "",
                      f"Moves deste poder no powerstyle: {', '.join(m.get('name') for m in d.moves)}"]
                L.append("Este é um poder do próprio personagem: fica como está (só os ajustes são aplicados)." if own else
                         f"Vai ser copiado de {s.src.display} com efeitos, entidades" + (", animações" if s.anims else "")
                         + (" e sons." if s.sounds else ".") + (" Substitui o poder original desta posição." if s.orig >= 0 else ""))
            extras.show_plan(self.tech_info, "\n".join(L))
            self._preview_now()
            # nome
            self.nv["name"].set(s.name)
            self.nv["short"].set(s.short)
            self.desc.delete("1.0", "end")
            self.desc.insert("1.0", s.desc or (d.description if d else ""))
            self.orig_name.configure(text=f"original: {d.descname} ({d.descshort})" if d else "")
            self._fill_fine()
        finally:
            self._busy = False

    def _preview_now(self):
        """Mostra o golpe do poder escolhido na prévia, só quando a aba Técnica está à vista."""
        if self.host is None or self.data is None or self.cur is None:
            return
        try:
            if str(self.nb.select()) != str(self.tech_tab) or not self.winfo_viewable():
                return
        except tk.TclError:
            return
        if self.preview is None:
            from .preview import PowerPreview
            self.preview = PowerPreview(self.prev_box, self.host)
            self.preview.pack(fill="both", expand=True)
        self.preview.prefer = self.owner   # o golpe aparece no corpo do personagem que está sendo montado, se ele animar
        d = self.data
        move = d.info.main or (d.moves[0].get("name") if d.moves else "")
        body = self.body_fn() if self.body_fn else None
        want = (self.cur.src, move, body[0] if body else None)
        if move and want != self._shown:
            self._shown = want
            self.preview.show(self.cur.src, move, f"{d.descname}  ·  {self.cur.src.display}", body=body)

    def _fill_talents(self, ch):
        pw = ch.powers() if ch is not None else []
        self.tal_names = [t for t, _, _ in pw]
        vals = []
        for t, nm, mv in pw:
            vals.append(f"{nm or t}   ({t})")
        self.tal_cb.configure(values=vals)

    def _fill_fine(self):
        inner = self.fine.inner
        for w in inner.winfo_children():
            w.destroy()
        s, d = self.cur, self.data
        if not d:
            return
        fine_rows(inner, d, s, self._set_scale, self._set_field, self._reset_fine)
        self.fine.top()

    @staticmethod
    def _opt_label(opts, v):
        return next((b for a, b in opts if a == v), v)

    # ---------------------------------------------------------------- eventos
    def _src_picked(self):
        i = self.src_cb.current()
        if i < 0 or self.cur is None:
            return
        c = self.chars[i]
        self._fill_talents(c)
        if self.tal_names:
            self.tal_cb.current(0)
            self._tal_picked(c)

    def _tal_picked(self, ch=None):
        s = self.cur
        i = self.tal_cb.current()
        if s is None or i < 0:
            return
        ch = ch or self.chars[self.src_cb.current()]
        s.src, s.talent = ch, self.tal_names[i]
        s.var_scale, s.fields, s.field_scale = {}, {}, {}  # ajustes valiam para a técnica anterior
        s.name = s.short = s.desc = ""
        self._fill()
        self._changed(relist=True)

    def _opts(self):
        if self.cur:
            self.cur.anims, self.cur.sounds = self.anim_var.get(), self.snd_var.get()
            self._changed()

    def _name_edit(self, key):
        s, d = self.cur, self.data
        if self._busy or s is None:
            return
        if key == "desc":
            txt = self.desc.get("1.0", "end").strip()
            s.desc = "" if d and txt == d.description.strip() else txt
        else:
            setattr(s, key, self.nv[key].get().strip())
        self._changed()

    def _reset_name(self):
        if self.cur:
            self.cur.name = self.cur.short = self.cur.desc = ""
            self._fill()
            self._changed()

    def _set_scale(self, d: dict, key, k):
        if abs(k - 1) < 1e-6:
            d.pop(key, None)
        else:
            d[key] = k
        self._changed()

    def _set_field(self, key, val):
        if self.cur is None:
            return
        if val is None:
            self.cur.fields.pop(key, None)
        else:
            self.cur.fields[key] = val
        self._changed()

    def _reset_fine(self):
        if self.cur:
            self.cur.var_scale, self.cur.fields, self.cur.field_scale = {}, {}, {}
            self._fill_fine()
            self._changed()


class FinePanel(tk.Frame):
    """Ajuste fino de um poder de um personagem que já existe: barras + 'Aplicar'. 100% = como o poder está agora;
    'Aplicar' grava talento/powerstyle/entidades (com backup) usando a mesma regra do Criador.
    slot: ajustes ainda não gravados que a Ficha guarda ao trocar de poder; inline=True: sem rolagem própria."""

    def __init__(self, parent, app, char, talent: str, on_done=None, slot=None, on_change=None, inline=False):
        super().__init__(parent, bg=th.PANEL)
        self.app, self.char, self.talent, self.on_done, self.on_change = app, char, talent, on_done, on_change
        self.inline = inline
        self.data = P.PowerData(char, talent)
        self.slot = slot if slot is not None else P.PowerSlot(src=char, talent=talent)
        self.bar = bar = tk.Frame(self, bg=th.PANEL)
        bar.pack(side="top" if inline else "bottom", fill="x", padx=0 if inline else 14, pady=10)   # na Ficha fica em cima, sempre à vista
        self.count = _lbl(bar, "", "dim", th.UI_S)
        self.count.pack(side="top" if inline else "left", anchor="w", pady=(0, 6) if inline else 0)
        self.apply_b = th.Button(bar, text="Aplicar (com backup)", style="Accent.TButton", command=self.apply)
        self.apply_b.pack(side="right")
        if inline:
            self.back_b = th.Button(bar, text="Voltar ao original", command=self._reset)
            self.back_b.pack(side="left")
            self.rows = tk.Frame(self, bg=th.PANEL)
            self.rows.pack(fill="both", expand=True)
        else:
            sf = th.ScrollFrame(self, bg=th.PANEL)
            sf.pack(fill="both", expand=True, padx=10)
            self.rows = sf.inner
        self._fill()

    def _fill(self):
        for w in self.rows.winfo_children():
            w.destroy()
        fine_rows(self.rows, self.data, self.slot, self._set_scale, self._set_field, None if self.inline else self._reset,
                  compact=self.inline)
        self._changed()

    def _set_scale(self, d: dict, key, k):
        if abs(k - 1) < 1e-6:
            d.pop(key, None)
        else:
            d[key] = k
        self._changed()

    def _set_field(self, key, val):
        if val is None:
            self.slot.fields.pop(key, None)
        else:
            self.slot.fields[key] = val
        self._changed()

    def _reset(self):
        self.slot.var_scale, self.slot.fields, self.slot.field_scale = {}, {}, {}
        self._fill()

    def _changed(self):
        n = self.slot.changes()
        self.count.configure(text=f"{n} ajuste(s)" if n else "Nenhum ajuste ainda", fg=th.ACCENT if n else th.DIM)
        self.apply_b.state(["!disabled"] if n else ["disabled"])
        if self.inline:
            self.back_b.state(["!disabled"] if n else ["disabled"])
        if self.on_change:
            self.on_change(self.slot)

    def apply(self):
        import os
        c, top = self.char, self.winfo_toplevel()
        files = [p for p in [c.talents_path, c.powerstyle_path, *c.entity_paths] if p]
        bad = [t for t in getattr(self.app, "editors", lambda: [])()
               if t.modified and os.path.normcase(t.path) in {os.path.normcase(p) for p in files}]
        if bad:
            return messagebox.showwarning("Salve antes", "Estes arquivos estão abertos com alterações não salvas:\n\n"
                                          + "\n".join(os.path.basename(t.path) for t in bad), parent=top)
        try:
            written = P._apply_to_power(c, self.talent, self.slot)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Ajuste fino", f"Nada foi alterado.\n\n{e}", parent=top)
        if not written:
            return messagebox.showinfo("Ajuste fino", "Nada mudou nos arquivos (os campos escolhidos usam variáveis "
                                       "ou não existem neste poder).", parent=top)
        if self.on_done:
            self.on_done(written)


class FineTuneDialog:
    """O mesmo ajuste fino numa janela, para quando a Ficha do personagem não está aberta."""

    def __init__(self, app, char, talent: str, on_done=None):
        import extras
        self.win = win = tk.Toplevel(app)
        win.configure(bg=th.PANEL)
        win.transient(app)
        extras.fit(win, 660, 640, key="ajuste_fino")

        def done(written):
            win.destroy()
            if on_done:
                on_done(written)
        try:
            self.panel = FinePanel(win, app, char, talent, on_done=done)
        except Exception:
            win.destroy()
            raise
        name = self.panel.data.descname or talent
        win.title(f"Ajuste fino - {name}")
        _lbl(win, f"AJUSTE FINO  ·  {name}", "accent", th.UI_SB).pack(fill="x", padx=14, pady=(12, 0))
        _lbl(win, f"{char.display} · {talent}.  100% = como o poder está agora. As barras multiplicam os valores "
                  "atuais (dano, custo, duração, alcance...). O nível para liberar não muda aqui.",
             "dim", th.UI_S, wraplength=th.px(600)).pack(fill="x", padx=14, pady=(2, 8))
        th.Button(self.panel.bar, text="Cancelar", command=win.destroy).pack(side="right", padx=(0, 8))
        self.panel.pack(fill="both", expand=True)
