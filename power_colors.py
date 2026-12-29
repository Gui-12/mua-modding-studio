"""Janela "Cores do poder": todas as cores de todos os efeitos (e do powerstyle) que um poder usa, numa tela só.

Troca uma cor em todos os arquivos do poder de uma vez, ou recolore o poder inteiro para um tom.
Nada é gravado antes de "Aplicar e compilar" (com backup, igual às outras ferramentas)."""
from __future__ import annotations

import colorsys
import tkinter as tk
from tkinter import colorchooser, messagebox, ttk

import extras
import power_fx
import project as pj
import theme as th
import transfer

ROW = 40


class PowerColorsDialog(tk.Toplevel):
    def __init__(self, app, char: pj.Character, talent: str | None = None, parent=None):
        super().__init__(parent or app)  # parent: abrir dentro de outra tela (aba do testador de golpes)
        self.app, self.char = app, char
        self.title("Cores do poder")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1180, 760)
        self.transient(app)
        th.dialog_header(self, f"Cores do poder  ·  {char.display}", "palette", th.PINK)
        self.powers = power_fx.char_powers(char)
        self.refs: power_fx.PowerRefs | None = None
        self.sources: list[power_fx.ColorSource] = []
        self.on: dict[int, bool] = {}          # índice da fonte -> entra na troca?
        self.mapping: dict[int, int] = {}      # cor original -> cor nova (pendente)
        self.rows: list[int] = []
        self.selected: int | None = None

        bot = ttk.Frame(self, padding=12)
        bot.pack(fill="x", side="bottom")
        top = ttk.Frame(self, padding=(12, 10, 12, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Poder:").pack(side="left")
        self.pow_cb = ttk.Combobox(top, state="readonly", width=46,
                                   values=[f"{p.display}   ({p.talent} → {p.main})" for p in self.powers])
        self.pow_cb.pack(side="left", padx=8)
        self.pow_cb.bind("<<ComboboxSelected>>", lambda e: self.load(self.powers[self.pow_cb.current()]))
        self.summary = ttk.Label(top, style="Dim.TLabel")
        self.summary.pack(side="left", padx=8)

        mid = ttk.Panedwindow(self, orient="horizontal")
        mid.pack(fill="both", expand=True, padx=12, pady=6)
        lf = ttk.Frame(mid)
        ttk.Label(lf, text="Arquivos do poder (clique na caixa para incluir ou deixar de fora; duplo clique abre)",
                  style="Dim.TLabel").pack(anchor="w")
        self.tv = ttk.Treeview(lf, columns=("cores", "uso"), show="tree headings", selectmode="browse")
        self.tv.heading("#0", text="Efeito / arquivo")
        self.tv.heading("cores", text="Cores")
        self.tv.heading("uso", text="Usado em")
        self.tv.column("#0", width=th.px(300))
        self.tv.column("cores", width=th.px(56), anchor="center", stretch=False)
        self.tv.column("uso", width=th.px(240))
        self.tv.tag_configure("off", foreground=th.FAINT)
        self.tv.tag_configure("shared", foreground=th.WARN_SOFT)
        self.tv.tag_configure("missing", foreground=th.ERR_SOFT)
        self.tv.pack(fill="both", expand=True, pady=4)
        self.tv.bind("<Button-1>", self._toggle)
        self.tv.bind("<space>", lambda e: (self._toggle_iid(self.tv.focus()), "break")[1])
        self.tv.bind("<Double-1>", self._open)
        th.tree_tooltips(self.tv)  # texto inteiro de "Usado em" quando não cabe
        self.legend = ttk.Label(lf, style="Dim.TLabel", wraplength=th.px(560), justify="left", text=(
            "Em amarelo: efeito que outro poder também usa (a troca vale para os dois). "
            "No powerstyle só mudam as linhas dos FightMoves e eventos deste poder."))
        self.legend.pack(anchor="w")
        mid.add(lf, weight=1)

        rf = ttk.Frame(mid)
        ttk.Label(rf, text="Cores do poder (antes → depois). Clique para escolher; duplo clique troca.",
                  style="Dim.TLabel").pack(anchor="w")
        cf = tk.Frame(rf, bg=th.PANEL)
        cf.pack(fill="both", expand=True, pady=4)
        self.canvas = tk.Canvas(cf, bg=th.PANEL, highlightthickness=0, takefocus=1)
        sc = ttk.Scrollbar(cf, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sc.set)
        sc.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Double-1>", lambda e: (self._click(e), self.change()))
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-e.delta // 120, "units"))
        self.canvas.bind("<Configure>", lambda e: self.fill_colors())
        self.canvas.bind("<Up>", lambda e: self._step(-1))
        self.canvas.bind("<Down>", lambda e: self._step(1))
        self.canvas.bind("<Return>", lambda e: self.change())
        mid.add(rf, weight=1)

        th.Button(bot, text="Trocar a cor selecionada...", command=self.change).pack(side="left")
        th.Button(bot, text="Recolorir o poder para um tom...", command=self.recolor).pack(side="left", padx=8)
        self.undo_btn = th.Button(bot, text="Desfazer tudo", command=self.undo)
        self.undo_btn.pack(side="left")
        th.Button(bot, text="Fechar", command=self.destroy).pack(side="right")
        self.apply_btn = th.Button(bot, text="Aplicar e compilar", style="Accent.TButton", command=self.apply)
        self.apply_btn.pack(side="right", padx=8)
        self.bind("<Escape>", lambda e: self.destroy())

        if not self.powers:
            self.summary.configure(text="Este personagem não tem poderes com talento e powerstyle.")
            self._buttons()
            return
        idx = next((i for i, p in enumerate(self.powers) if talent and p.talent.lower() == talent.lower()), 0)
        self.pow_cb.current(idx)
        self.load(self.powers[idx])

    # ---------------------------------------------------------------- dados
    def load(self, refs: power_fx.PowerRefs):
        if self.mapping and self.refs is not refs and not messagebox.askyesno(
                "Cores do poder", "As cores trocadas neste poder ainda não foram aplicadas. Trocar de poder e descartar?",
                parent=self):
            self.pow_cb.current(self.powers.index(self.refs))
            return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            self.refs = refs
            self.sources = power_fx.color_sources(self.char, refs)
        finally:
            self.configure(cursor="")
        self.on = {i: bool(s.colors) and not s.error for i, s in enumerate(self.sources)}
        self.mapping, self.selected = {}, None
        self.fill_tree()
        self.fill_colors()

    def _usage(self) -> dict[int, list[int]]:
        """cor original -> índices das fontes marcadas que a usam."""
        out: dict[int, list[int]] = {}
        for i, s in enumerate(self.sources):
            if self.on.get(i):
                for v in s.colors:
                    out.setdefault(v, []).append(i)
        return out

    def cur(self, v: int) -> int:
        return self.mapping.get(v, v)

    # ---------------------------------------------------------------- lista de arquivos
    def fill_tree(self):
        tv = self.tv
        tv.delete(*tv.get_children())
        for i, s in enumerate(self.sources):
            box = "☑ " if self.on.get(i) else "☐ "
            uso = ", ".join(s.used_by[:4]) + ("..." if len(s.used_by) > 4 else "")
            if s.other_powers:
                uso += "   |   também: " + ", ".join(s.other_powers)
            tags = ("missing",) if s.error else ("off",) if not self.on.get(i) else ("shared",) if s.other_powers else ()
            tv.insert("", "end", iid=str(i), text=box + s.label,
                      values=(len(s.colors) if not s.error else "-", s.error or uso), tags=tags)
        n = sum(1 for s in self.sources if not s.is_ps)
        miss = sum(1 for s in self.sources if s.error)
        self.summary.configure(text=f"{n} efeito(s), {len(self.refs.moves)} FightMove(s)"
                               + (f"   ·   {miss} não encontrado(s) na pasta effects" if miss else ""))

    def _toggle(self, e):
        iid = self.tv.identify_row(e.y)
        if iid and self.tv.identify("element", e.x, e.y) in ("text", "image", "padding", "") and e.x < th.px(60) + \
                (self.tv.bbox(iid, "#0") or (0,))[0]:
            self._toggle_iid(iid)
            return "break"

    def _toggle_iid(self, iid):
        if not iid:
            return
        i = int(iid)
        s = self.sources[i]
        if s.error or not s.colors:
            return
        self.on[i] = not self.on.get(i)
        self.fill_tree()
        self.tv.selection_set(iid)
        self.tv.focus(iid)
        self.fill_colors()

    def _open(self, e):
        iid = self.tv.identify_row(e.y)
        if iid:
            s = self.sources[int(iid)]
            if s.path:
                self.app.open_file(s.path)

    # ---------------------------------------------------------------- lista de cores
    def fill_colors(self):
        c = self.canvas
        c.delete("all")
        use = self._usage()
        self.rows = sorted(use, key=lambda v: (-sum(self.sources[i].colors[v] for i in use[v]), v))
        if self.selected not in use:
            self.selected = self.rows[0] if self.rows else None
        w = max(c.winfo_width(), th.px(420)) - 6
        r_ = th.px(ROW)
        for n, v in enumerate(self.rows):
            y = th.px(6) + n * r_
            sel = v == self.selected
            nv = self.cur(v)
            changed = nv != v
            c.create_rectangle(4, y, w, y + r_ - th.px(4), fill=th.SEL if sel else th.PANEL,
                               outline=th.ACCENT if sel else th.LINE)
            sx = th.px(12)
            sw_, sh_ = th.px(34), th.px(22)
            yy = y + th.px(6)
            c.create_rectangle(sx, yy, sx + sw_, yy + sh_, fill=pj.color_hex(v), outline="#000000")
            if changed:
                c.create_text(sx + sw_ + th.px(10), yy + sh_ // 2, text="→", fill=th.FG, font=th.UI_B)
                c.create_rectangle(sx + sw_ + th.px(22), yy, sx + 2 * sw_ + th.px(22), yy + sh_, fill=pj.color_hex(nv),
                                   outline="#000000")
            tx = sx + 2 * sw_ + th.px(34)
            r, g, b, a = pj.color_to_rgb(nv)
            c.create_text(tx, yy + th.px(4), anchor="w", fill=th.STRONG if sel else th.FG, font=th.MONO + ("bold",),
                          text=(f"{v} → {nv}" if changed else str(v)))
            total = sum(self.sources[i].colors[v] for i in use[v])
            c.create_text(tx, yy + th.px(18), anchor="w", fill=th.DIM, font=th.UI_XS,
                          text=f"RGB {r}, {g}, {b}  ·  alfa {a}  ·  {total}x em {len(use[v])} arquivo(s)")
        if not self.rows:
            c.create_text(th.px(14), th.px(20), anchor="w", fill=th.DIM, font=th.UI_S, width=w - th.px(20),
                          text="Nenhuma cor nos arquivos marcados. Marque arquivos à esquerda (os que faltam na pasta effects não entram).")
        c.configure(scrollregion=(0, 0, w, th.px(12) + len(self.rows) * r_))
        self._buttons()
        self._mark_sources()

    def _mark_sources(self):
        """Destaca na lista da esquerda os arquivos que têm a cor selecionada."""
        if self.selected is None:
            return
        have = [str(i) for i in self._usage().get(self.selected, [])]
        try:
            self.tv.selection_set(have)
        except tk.TclError:
            pass

    def _buttons(self):
        self.mapping = {a: b for a, b in self.mapping.items() if a != b}  # voltar à cor original não conta como troca
        st = ["!disabled"] if self.mapping else ["disabled"]
        self.apply_btn.state(st)
        self.undo_btn.state(st)

    def _click(self, e):
        self.canvas.focus_set()
        i = int((self.canvas.canvasy(e.y) - th.px(6)) // th.px(ROW))
        if 0 <= i < len(self.rows):
            self.selected = self.rows[i]
            self.fill_colors()

    def _step(self, d):
        if not self.rows:
            return
        i = self.rows.index(self.selected) if self.selected in self.rows else 0
        self.selected = self.rows[max(0, min(len(self.rows) - 1, i + d))]
        self.fill_colors()
        return "break"

    # ---------------------------------------------------------------- trocas (só na memória)
    def change(self):
        if self.selected is None:
            return
        r, g, b, a = pj.color_to_rgb(self.cur(self.selected))
        res = colorchooser.askcolor(color=(r, g, b), parent=self, title="Nova cor")
        if res and res[0]:
            nr, ng, nb = (int(round(x)) for x in res[0])
            self.mapping[self.selected] = pj.rgb_to_color(nr, ng, nb, a)
            self.fill_colors()

    def recolor(self):
        res = colorchooser.askcolor(parent=self, title="Tom de destino (cinzas, branco e preto são mantidos)")
        if not (res and res[0]):
            return
        hue, ts, _ = colorsys.rgb_to_hsv(*(x / 255 for x in res[0]))
        for v in self.rows:
            r, g, b, a = pj.color_to_rgb(self.cur(v))
            h, s, val = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            if s < 0.12 or val < 0.05:
                continue
            nr, ng, nb = colorsys.hsv_to_rgb(hue, min(1.0, s * (ts / max(s, 0.01)) ** 0.5), val)
            self.mapping[v] = pj.rgb_to_color(round(nr * 255), round(ng * 255), round(nb * 255), a)
        self.fill_colors()

    def undo(self):
        self.mapping = {}
        self.fill_colors()

    # ---------------------------------------------------------------- gravar
    def apply(self):
        if not self.mapping or self.refs is None:
            return
        chosen = [s for i, s in enumerate(self.sources) if self.on.get(i)]
        plan = power_fx.colors_plan(self.char, self.refs, chosen, self.mapping)
        if plan.errors:
            return messagebox.showinfo("Cores do poder", "\n".join(plan.errors), parent=self)
        bad = extras.dirty_tabs(self.app, [c.path for c in plan.changes])
        if bad:
            return messagebox.showwarning("Salve antes", "Arquivos abertos com alterações não salvas:\n\n"
                                          + "\n".join(t.path for t in bad), parent=self)
        files = "\n".join(f"  {self.char.proj.rel(c.path)}   ({c.notes[0]})" for c in plan.changes)
        warn = ("\n\n" + "\n".join("* " + w for w in plan.warnings)) if plan.warnings else ""
        if not messagebox.askyesno("Cores do poder", f"Gravar as cores novas de {self.refs.display}?\n\n{files}{warn}\n\n"
                                   "Os originais vão para os backups.", parent=self):
            return
        written = transfer.apply_plan(self.char.proj, plan)
        extras.reload_tabs(self.app, written)
        self.app.status(f"Cores do poder {self.refs.display}: {len(written)} arquivo(s) gravados, com backup")
        self.mapping = {}
        refs = self.refs
        self.refs = None
        self.load(refs)
