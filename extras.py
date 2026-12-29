"""Telas extras do MUA Studio: remover poder, editor de herostat, compilar personagem,
mixer de animações e clonar personagem. (Não importa app.py: recebe o objeto da janela.)"""
from __future__ import annotations

import os
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

import xmlb
import ops
import transfer
import anims
import project as pj

import theme as th  # noqa: E402
from theme import BG, PANEL, FG, DIM, SEL, WARN, ERR, ERR_SOFT, SYN_KEY, SYN_NUM  # noqa: E402  cores do tema (theme.py)


def maturity_badge(parent, chave: str):
    """Selo "Experimental" (um tk.Label) para o cabeçalho de um recurso ainda não testado no jogo; None se já foi testado."""
    import maturidade
    if maturidade.estado(chave) != "experimental":
        return None
    lab = tk.Label(parent, text="Experimental", font=th.UI_S, bg=th.WARN_SOFT, fg=th.BG, padx=8, pady=1)
    th.tooltip(lab, maturidade.nota(chave) or "Ainda não confirmado no jogo.")
    return lab


def _mark_maturity(win, chave: str):
    """Janela de recurso experimental: '· Experimental' no título e um aviso (uma vez por sessão) com o que falta confirmar."""
    import maturidade
    if maturidade.estado(chave) != "experimental":
        return
    try:
        win.title(f"{win.title()} · Experimental")
    except tk.TclError:
        return
    if chave in _WARNED:
        return
    _WARNED.add(chave)
    text = "Experimental: " + (maturidade.nota(chave) or "ainda não confirmado no jogo.")
    win.after(600, lambda: th.toast(win, text, "warn", ms=9000) if win.winfo_exists() else None)


_WARNED: set[str] = set()


def fit(win, w: int, h: int, key: str | None = None, esc: bool = True, maturity: str | None = None):
    """Abre a janela no tamanho pedido, mas nunca maior que a tela (com folga para a barra de tarefas).

    Com `key` (janelas de módulo): lembra tamanho e posição entre aberturas (settings.json › windows), define um
    tamanho mínimo e Esc fecha a janela (respeitando o aviso de 'alterações não salvas' do próprio módulo)."""
    import theme  # escala da tela (com DPI 125% o mesmo conteúdo ocupa 25% mais pixels)
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    w, h = int(w * theme.SCALE), int(h * theme.SCALE)
    w, h = min(w, sw - theme.px(60)), min(h, sh - theme.px(110))
    geo = f"{w}x{h}+{max((sw - w) // 2, 0)}+{max((sh - h) // 2 - 30, 0)}"
    if key:
        saved = (theme.read_settings().get("windows") or {}).get(key)
        if isinstance(saved, str):
            try:
                size, _, pos = saved.partition("+")
                sw_, sh_ = (int(v) for v in size.split("x"))
                x, y = (int(v) for v in pos.split("+"))
                if 400 <= sw_ <= sw and 300 <= sh_ <= sh and -50 <= x < sw - 100 and -50 <= y < sh - 100:
                    geo = f"{sw_}x{sh_}+{max(x, 0)}+{max(y, 0)}"
            except ValueError:
                pass
    win.geometry(geo)
    if maturity:
        _mark_maturity(win, maturity)
    import docking
    docking.offer(win, key)   # módulo aberto pela janela principal: vira aba dela
    if key:
        win.minsize(min(theme.px(900), w), min(theme.px(560), h))
        state = {"job": None}

        def save():
            state["job"] = None
            try:
                if getattr(win, "_docked", False) or win.state() != "normal":
                    return
                cur = theme.read_settings().get("windows") or {}
                cur[key] = f"{win.winfo_width()}x{win.winfo_height()}+{win.winfo_x()}+{win.winfo_y()}"
                theme.set_setting("windows", cur)
            except Exception:  # noqa: BLE001  guardar o tamanho nunca pode atrapalhar o módulo
                pass

        def moved(e):
            if e.widget is win:
                if state["job"]:
                    win.after_cancel(state["job"])
                state["job"] = win.after(800, save)
        win.bind("<Configure>", moved, add="+")
        if esc:
            def close(_e=None):
                if getattr(win, "_docked", False):   # numa aba, Esc não fecha: use o x (ou Ctrl+W)
                    return None
                try:
                    name = win.wm_protocol("WM_DELETE_WINDOW")
                    win.tk.call(name) if name else win.destroy()
                except tk.TclError:
                    pass
                return "break"
            win.bind("<Escape>", close, add="+")


class SearchCombo(ttk.Combobox):
    """Lista de escolha com busca: clicar (ou começar a digitar) abre uma janelinha com um campo de busca e a lista
    filtrada enquanto se digita (todas as palavras digitadas precisam aparecer, em qualquer ordem). Enter ou duplo
    clique escolhe; Esc fecha. current() continua devolvendo a posição na lista completa."""

    def __init__(self, parent, values=(), **kw):
        kw.pop("state", None)
        super().__init__(parent, values=list(values), state="readonly", **kw)
        self.all_values = list(values)
        self._last = ""
        self._pop = None
        self.bind("<Button-1>", lambda e: (self.open_popup(), "break")[1])
        self.bind("<Down>", lambda e: (self.open_popup(), "break")[1])
        self.bind("<Return>", lambda e: (self.open_popup(), "break")[1])
        self.bind("<Key>", self._key)
        self.bind("<<ComboboxSelected>>", lambda e: setattr(self, "_last", self.get()), True)

    # compatibilidade com o Combobox normal -------------------------------------------
    def configure(self, cnf=None, **kw):
        if "values" in kw:
            self.all_values = list(kw["values"])
        if kw.get("state") == "normal":
            kw["state"] = "readonly"  # o texto não é digitado aqui: a busca é na janelinha
        return super().configure(cnf, **kw)

    config = configure

    def set_values(self, values):
        self.configure(values=values)

    def current(self, newindex=None):
        if newindex is None:
            v = self.get()
            return self.all_values.index(v) if v in self.all_values else -1
        self.set(self.all_values[newindex])
        self._last = self.get()
        return newindex

    # janelinha de busca -------------------------------------------------------------
    def _key(self, e):
        if e.char and e.char.isprintable() and not (e.state & 0x4):
            self.open_popup(e.char)
            return "break"

    def open_popup(self, initial: str = ""):
        if str(self.cget("state")) == "disabled" or not self.all_values or self._pop is not None:
            return
        import theme as th_
        top = tk.Toplevel(self)
        top.overrideredirect(True)
        top.configure(bg=th_.ACCENT)
        top.attributes("-topmost", True)  # por cima da janela de onde foi aberto
        self._pop = top
        w = max(self.winfo_width(), th_.px(420))
        h = th_.px(330)
        x, y = self.winfo_rootx(), self.winfo_rooty() + self.winfo_height() + 2
        if y + h > self.winfo_screenheight() - th_.px(50):
            y = max(0, self.winfo_rooty() - h - 2)
        top.geometry(f"{w}x{h}+{x}+{y}")
        inner = tk.Frame(top, bg=th_.PANEL)
        inner.pack(fill="both", expand=True, padx=1, pady=1)
        var = tk.StringVar(value=initial)
        ent = tk.Entry(inner, textvariable=var, bg=th_.BG, fg=th_.FG, insertbackground=th_.FG, relief="flat",
                       highlightthickness=1, highlightbackground=th_.LINE, highlightcolor=th_.ACCENT, font=th_.UI)
        ent.pack(fill="x", padx=6, pady=(6, 4), ipady=3)
        info = tk.Label(inner, text="", bg=th_.PANEL, fg=th_.DIM, font=th_.UI_XS, anchor="w")
        info.pack(fill="x", padx=8)
        lf = tk.Frame(inner, bg=th_.PANEL)
        lf.pack(fill="both", expand=True, padx=6, pady=(2, 6))
        lb = tk.Listbox(lf, bg=th_.BG, fg=th_.FG, selectbackground=th_.SEL, selectforeground=th_.SEL_FG, font=th_.UI,
                        borderwidth=0, highlightthickness=0, activestyle="none", exportselection=False)
        sb = ttk.Scrollbar(lf, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        lb.pack(side="left", fill="both", expand=True)
        shown: list[int] = []

        def refill(*_a):
            words = var.get().lower().split()
            shown[:] = [i for i, v in enumerate(self.all_values) if all(wd in v.lower() for wd in words)]
            lb.delete(0, "end")
            for i in shown:
                lb.insert("end", self.all_values[i])
            info.configure(text=f"{len(shown)} de {len(self.all_values)}   ·   Enter escolhe   ·   Esc fecha")
            cur = self.all_values.index(self.get()) if self.get() in self.all_values else -1
            pick = shown.index(cur) if cur in shown and not words else 0
            if shown:
                lb.selection_set(pick)
                lb.see(pick)

        def move(d):
            sel = lb.curselection()
            n = (sel[0] if sel else -1) + d
            if 0 <= n < lb.size():
                lb.selection_clear(0, "end")
                lb.selection_set(n)
                lb.see(n)
            return "break"

        def choose(_e=None):
            sel = lb.curselection()
            if not sel:
                return "break"
            v = self.all_values[shown[sel[0]]]
            close()
            changed = v != self.get()
            self.set(v)
            self._last = v
            if changed or True:
                self.event_generate("<<ComboboxSelected>>")
            return "break"

        def close(_e=None):
            if self._pop is not None:
                self._pop = None
                try:
                    top.destroy()
                except tk.TclError:
                    pass
            try:
                self.focus_set()
            except tk.TclError:
                pass
            return "break"

        def focus_out(_e=None):
            def check():
                if self._pop is None:
                    return
                f = top.focus_get()
                if f is None or not str(f).startswith(str(top)):
                    close()
            top.after(120, check)

        var.trace_add("write", refill)
        ent.bind("<Down>", lambda e: move(1))
        ent.bind("<Up>", lambda e: move(-1))
        ent.bind("<Next>", lambda e: move(10))
        ent.bind("<Prior>", lambda e: move(-10))
        ent.bind("<Return>", choose)
        ent.bind("<Escape>", close)
        lb.bind("<Double-1>", choose)
        lb.bind("<Return>", choose)
        lb.bind("<Escape>", close)
        for wdg in (ent, lb):
            wdg.bind("<FocusOut>", focus_out, True)
        refill()
        top.lift()
        ent.focus_force()
        ent.icursor("end")


def pick_many(parent, title: str, labels: list[str], hint: str = "") -> list[int]:
    """Janela com busca e lista em que cada clique marca/desmarca um item (sem precisar de Ctrl). Devolve os índices."""
    import theme as th_
    d = tk.Toplevel(parent)
    d.title(title)
    d.configure(bg=PANEL)
    fit(d, 640, 620)
    d.transient(parent)
    marked: set[int] = set()
    var = tk.StringVar()
    top = ttk.Frame(d, padding=(12, 12, 12, 4))
    top.pack(fill="x")
    if hint:
        ttk.Label(top, text=hint, style="Dim.TLabel", wraplength=600, justify="left").pack(anchor="w", pady=(0, 6))
    ent = ttk.Entry(top, textvariable=var)
    ent.pack(fill="x")
    cnt = ttk.Label(top, style="Dim.TLabel")
    cnt.pack(anchor="w", pady=(4, 0))
    bot = ttk.Frame(d, padding=12)
    bot.pack(fill="x", side="bottom")
    lf = ttk.Frame(d, padding=(12, 0))
    lf.pack(fill="both", expand=True)
    lb = tk.Listbox(lf, bg=BG, fg=FG, selectbackground=SEL, font=th_.UI, borderwidth=0, highlightthickness=0,
                    activestyle="none", selectmode="multiple", exportselection=False)
    sb = ttk.Scrollbar(lf, orient="vertical", command=lb.yview)
    lb.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    lb.pack(fill="both", expand=True)
    shown: list[int] = []

    def refill(*_a):
        words = var.get().lower().split()
        shown[:] = [i for i, v in enumerate(labels) if all(w in v.lower() for w in words)]
        lb.delete(0, "end")
        for k, i in enumerate(shown):
            lb.insert("end", ("\u2611  " if i in marked else "\u2610  ") + labels[i])
            if i in marked:
                lb.selection_set(k)
        cnt.configure(text=f"{len(marked)} marcado(s)   ·   mostrando {len(shown)} de {len(labels)}")

    def click(e):
        k = lb.nearest(e.y)
        if 0 <= k < len(shown):
            marked.symmetric_difference_update({shown[k]})
            y = lb.yview()[0]
            refill()
            lb.yview_moveto(y)
        return "break"

    def all_shown(on: bool):
        (marked.update if on else marked.difference_update)(shown)
        refill()

    lb.bind("<Button-1>", click)
    lb.bind("<B1-Motion>", lambda e: "break")
    var.trace_add("write", refill)
    res = {"ok": False}
    th_.Button(bot, text="Marcar os mostrados", command=lambda: all_shown(True)).pack(side="left")
    th_.Button(bot, text="Desmarcar", command=lambda: all_shown(False)).pack(side="left", padx=6)
    th_.Button(bot, text="Cancelar", command=d.destroy).pack(side="right")
    th_.Button(bot, text="Continuar", style="Accent.TButton", command=lambda: (res.update(ok=True), d.destroy())).pack(side="right", padx=8)
    refill()
    ent.focus_set()
    d.grab_set()
    parent.wait_window(d)
    return sorted(marked) if res["ok"] else []


def _text(parent, **kw) -> tk.Text:
    t = tk.Text(parent, bg=BG, fg=FG, font=("Consolas", 10), wrap="word", borderwidth=0, highlightthickness=0, padx=8, pady=6, **kw)
    t._i18n = True  # saída do programa (prévias/mensagens): traduzida conforme o idioma
    t.tag_configure("warn", foreground=WARN)
    t.tag_configure("err", foreground=ERR_SOFT)
    t.tag_configure("head", foreground=SYN_KEY)
    return t


def show_plan(t: tk.Text, text: str):
    t.configure(state="normal")
    t.delete("1.0", "end")
    for line in text.split("\n"):
        s = line.lstrip()
        tag = "err" if s.startswith("!") or line.startswith("NÃO") else "warn" if s.startswith("*") or line.startswith("PONTOS") \
            else "head" if (line.isupper() or line.endswith(":")) and line.strip() else ""
        t.insert("end", line + "\n", tag)
    t.configure(state="disabled")


def char_index(chars, c) -> int:
    """Posição do personagem na lista, mesmo que a lista tenha sido recarregada depois (objeto novo, mesmo personagem)."""
    if c is None:
        return -1
    for i, x in enumerate(chars):
        if x is c:
            return i
    for i, x in enumerate(chars):
        if x.name.lower() == c.name.lower() and x.proj.kind == c.proj.kind and x.proj.root == c.proj.root:
            return i
    return -1


def dirty_tabs(app, paths) -> list:
    ps = {os.path.normcase(p) for p in paths}
    return [t for t in app.editors() if t.modified and os.path.normcase(t.path) in ps]


def reload_tabs(app, paths):
    ps = {os.path.normcase(p) for p in paths}
    for t in app.editors():
        if os.path.normcase(t.path) in ps:
            t.load()


def confirm_plan(app, title: str, text: str, ok_label: str = "Aplicar") -> bool:
    d = tk.Toplevel(app)
    d.title(title)
    d.configure(bg=PANEL)
    fit(d, 860, 560)
    d.transient(app)
    t = _text(d)
    t.pack(fill="both", expand=True, padx=12, pady=12)
    show_plan(t, text)
    res = {"ok": False}
    b = ttk.Frame(d, padding=(12, 0, 12, 12))
    b.pack(fill="x", side="bottom", before=t)
    th.Button(b, text="Cancelar", command=d.destroy).pack(side="right")
    th.Button(b, text=ok_label, style="Accent.TButton", command=lambda: (res.update(ok=True), d.destroy())).pack(side="right", padx=8)
    d.grab_set()
    app.wait_window(d)
    return res["ok"]


# ================================================================ remover poder
def remove_power(app, char: pj.Character, talent_name: str, ask: bool = True) -> bool:
    plan = ops.remove_power_plan(char, talent_name)
    if plan.errors:
        messagebox.showerror("Remover poder", "\n".join(plan.errors), parent=app)
        return False
    bad = dirty_tabs(app, [c.path for c in plan.changes])
    if bad:
        messagebox.showwarning("Salve antes", "Arquivos abertos com alterações não salvas:\n\n" + "\n".join(os.path.basename(t.path) for t in bad), parent=app)
        return False
    if ask and not confirm_plan(app, "Remover poder", plan.describe(char.proj), "Remover"):
        return False
    written = transfer.apply_plan(char.proj, plan)
    char.proj._vars = None
    reload_tabs(app, written)
    app.fill_characters()
    app.status(f"Poder removido de {char.display}: {talent_name}  ({len(written)} arquivo(s), com backup)")
    return True


# ========================================================= excluir personagem criado
def delete_created(app, char: pj.Character) -> bool:
    files, kept = ops.created_files(char)
    in_game = app.proj.character(char.name) is not None
    d = tk.Toplevel(app)
    d.title("Excluir personagem criado")
    d.configure(bg=PANEL)
    fit(d, 820, 600)
    d.transient(app)
    ttk.Label(d, text=f"Excluir {char.display}  ({char.name})", font=(th.UI[0], 13, "bold"), padding=(12, 12, 12, 4)).pack(anchor="w")
    b = ttk.Frame(d, padding=12)
    b.pack(fill="x", side="bottom")
    t = _text(d)
    t.pack(fill="both", expand=True, padx=12)
    show_plan(t, "\n".join(
        [f"ARQUIVOS DO PERSONAGEM NO JOGO ({len(files)}):"] + [f"  {f}" for f in files]
        + (["", "MANTIDOS (outro personagem do herostat usa):"] + [f"  * {k}" for k in kept] if kept else [])
        + ["", "ESCOLHA:", "  'Só tirar da lista' apenas some com ele da aba Criados; os arquivos e o herostat ficam como estão.",
           "  'Excluir também os arquivos' primeiro compila o personagem numa pasta e manda essa pasta para a Lixeira do Windows "
           "(dá para restaurar de lá e instalar de novo), depois apaga os arquivos acima (cada um também fica na pasta de backups)"
           + (" e tira o personagem do herostat do jogo." if in_game else ".")]))
    res = {"mode": None}
    th.Button(b, text="Cancelar", command=d.destroy).pack(side="right")
    th.Button(b, text=f"Excluir também os {len(files)} arquivos", style="Accent.TButton",
               command=lambda: (res.update(mode="files"), d.destroy())).pack(side="right", padx=8)
    th.Button(b, text="Só tirar da lista", command=lambda: (res.update(mode="list"), d.destroy())).pack(side="right")
    d.grab_set()
    app.wait_window(d)
    if not res["mode"]:
        return False
    if res["mode"] == "files":
        paths = [os.path.join(char.proj.root, *f.split("/")) for f in files] + ([app.proj.herostat_path] if in_game else [])
        bad = dirty_tabs(app, paths)
        if bad:
            messagebox.showwarning("Salve antes", "Arquivos abertos com alterações não salvas:\n\n" + "\n".join(os.path.basename(x.path) for x in bad), parent=app)
            return False
        if not messagebox.askyesno("Confirmar exclusão", f"Apagar {len(files)} arquivo(s) de {char.display}"
                                   + (" e tirá-lo do herostat" if in_game else "") + "?\n\nCópias ficam na pasta de backups.\n\nConfirmar isso?",
                                   icon="warning", default="no", parent=app):
            return False
        for tab in list(app.editors()):
            if any(os.path.normcase(tab.path) == os.path.normcase(p) for p in paths[:len(files)]):
                app.drop_tab(tab)
    try:
        out = ops.delete_created(char, res["mode"] == "files")
    except Exception as e:
        messagebox.showerror("Excluir", str(e), parent=app)
        return False
    app.created.reload_characters()
    if out["herostat"]:
        app.reload_project()
    app._after_projects_changed("created")
    if out.get("compiled"):
        where = ("está na Lixeira do Windows: " + os.path.basename(out["compiled"]) if out.get("recycled")
                 else "não consegui mandar para a Lixeira; ficou em " + out["compiled"])
        messagebox.showinfo("Excluir personagem", f"{char.display} foi compilado antes de ser apagado.\n\nA pasta compilada {where}\n\n"
                            "Para trazer de volta: restaure a pasta da Lixeira e use 'Compilar' ao contrário: copie as pastas dela "
                            "para o jogo (ou carregue-a como Avulso).", parent=app)
    app.status(f"{char.display} excluído dos Criados" + (f"; {out['files']} arquivo(s) apagados (cópias nos backups)" if out["files"] else "")
               + ("; pasta compilada na Lixeira" if out.get("recycled") else "")
               + ("; tirado do herostat" if out["herostat"] else ""))
    return True


# ============================================================= compilar personagem
def export_character(app, char: pj.Character, parent_dir: str | None = None):
    """Abre a janela de compilar (pasta de destino, só os alterados, pastas escolhidas e LEIAME editável)."""
    return CompileDialog(app, char, parent_dir)


def _safe_folder(char) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", f"{char.display} ({char.name})" + (" NPC" if char.is_npc else ""))


class CompileDialog(tk.Toplevel):
    ON, OFF, PART = "☑", "☐", "◩"
    ROOT = "(raiz)"

    def __init__(self, app, char: pj.Character, parent_dir: str | None = None):
        super().__init__(app)
        self.app, self.char = app, char
        self.title(f"Compilar personagem: {char.display}")
        self.configure(bg=PANEL)
        fit(self, 1080, 760)
        self.minsize(820, 560)
        self.transient(app)
        th.dialog_header(self, f"Compilar {char.display}  ({char.name})", "package", th.ACCENT)
        self.rec = ops.load_compile_record(char)
        try:
            self.files, self.missing = ops.character_files(char)
        except Exception as e:  # noqa: BLE001
            self.after(10, self.destroy)
            messagebox.showerror("Compilar personagem", str(e), parent=app)
            return
        self.stat_rel = ops.stat_file_name(char)
        self.changed: set[str] = set()
        self.changed_why = ""
        self.off_dirs: set[str] = {d.lower() for d in self.rec.get("off_dirs", [])}
        self.off_files: set[str] = {f.lower() for f in self.rec.get("off_files", [])}  # arquivos desmarcados um a um

        top = ttk.Frame(self, padding=(14, 10, 14, 4))
        top.pack(fill="x")
        top.columnconfigure(1, weight=1)
        ttk.Label(top, text="Pasta de destino:").grid(row=0, column=0, sticky="w")
        out = os.path.join(parent_dir, _safe_folder(char)) if parent_dir else self.rec.get("out", "")
        self.out_var = tk.StringVar(value=out)
        ttk.Entry(top, textvariable=self.out_var).grid(row=0, column=1, sticky="ew", padx=8)
        th.Button(top, text="Escolher...", command=self.browse).grid(row=0, column=2)
        self.out_var.trace_add("write", lambda *a: self._schedule())
        self.mode = tk.StringVar(value=self.rec.get("mode", "all") if self.rec else "all")
        mf = ttk.Frame(top)
        mf.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        th.Radio(mf, text="Todos os arquivos", variable=self.mode, value="all", command=self.refresh).pack(side="left")
        th.Radio(mf, text="Só os arquivos alterados", variable=self.mode, value="changed",
                 command=self.refresh).pack(side="left", padx=(18, 0))
        self.why = ttk.Label(top, style="Dim.TLabel", text="")
        self.why.grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))

        body = tk.PanedWindow(self, orient="horizontal", bg=PANEL, sashwidth=6, borderwidth=0)
        body.pack(fill="both", expand=True, padx=14, pady=(6, 0))
        # --- pastas
        left = tk.Frame(body, bg=PANEL)
        hl = tk.Frame(left, bg=PANEL)
        hl.pack(fill="x")
        tk.Label(hl, text="Pastas e arquivos a compilar (clique em uma pasta ou em um arquivo)", font=th.UI_SB, bg=PANEL,
                 fg=DIM).pack(side="left")
        th.Button(hl, text="Nenhuma", command=lambda: self.set_all(False)).pack(side="right")
        th.Button(hl, text="Todas", command=lambda: self.set_all(True)).pack(side="right", padx=6)
        tf = tk.Frame(left, bg=PANEL)
        tf.pack(fill="both", expand=True, pady=(6, 0))
        tv = ttk.Treeview(tf, columns=("n", "ch"), selectmode="browse")
        sb = ttk.Scrollbar(tf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        tv.heading("#0", text="Pasta / arquivo")
        tv.heading("n", text="Arquivos")
        tv.heading("ch", text="Alterados")
        tv.column("#0", width=th.px(330), stretch=True)
        tv.column("n", width=th.px(70), stretch=False, anchor="center")
        tv.column("ch", width=th.px(80), stretch=False, anchor="center")
        tv.tag_configure("changed", foreground=th.WARN_SOFT)
        tv.tag_configure("off", foreground=th.FAINT)
        tv.bind("<Button-1>", self._click)
        tv.bind("<space>", lambda e: (self.toggle(tv.focus()), "break")[1])
        self.tv = tv
        body.add(left, minsize=th.px(380), stretch="always")
        # --- LEIAME
        right = tk.Frame(body, bg=PANEL)
        hr = tk.Frame(right, bg=PANEL)
        hr.pack(fill="x")
        tk.Label(hr, text="LEIAME (escreva o que quiser)", font=th.UI_SB, bg=PANEL, fg=DIM).pack(side="left")
        th.Button(hr, text="Texto padrão", command=self.default_readme).pack(side="right")
        ip = th.Button(hr, text="Inserir poderes", command=self.insert_powers)
        ip.pack(side="right", padx=(0, 6))
        th.tooltip(ip, "Põe no cursor a lista dos poderes (nome, tipo, nível e descrição) gerada dos talentos")
        nr = tk.Frame(right, bg=PANEL)
        nr.pack(fill="x", pady=(6, 0))
        self.readme_on = tk.BooleanVar(value=self.rec.get("readme_on", True))
        th.Check(nr, text="Gravar o arquivo", variable=self.readme_on, command=self.refresh).pack(side="left")
        self.readme_name = tk.StringVar(value=self.rec.get("readme_name", "LEIAME.txt"))
        ttk.Entry(nr, textvariable=self.readme_name, width=18).pack(side="left", padx=(8, 0))
        self.list_on = tk.BooleanVar(value=self.rec.get("file_list", True))
        th.Check(nr, text="Lista de arquivos no fim", variable=self.list_on).pack(side="left", padx=(12, 0))
        self.readme = tk.Text(right, wrap="word", undo=True, font=th.UI_S, bg=BG, fg=FG, insertbackground=FG,
                              relief="flat", borderwidth=0, highlightthickness=1, highlightbackground=th.LINE,
                              highlightcolor=th.ACCENT, padx=8, pady=6)
        self.readme.pack(fill="both", expand=True, pady=(6, 0))
        self.readme.insert("1.0", self.rec.get("readme") or ops.default_readme(char))
        self.readme.edit_reset()
        body.add(right, minsize=th.px(300), stretch="always")

        bot = ttk.Frame(self, padding=(14, 10))
        bot.pack(fill="x", side="bottom", before=body)
        self.stat_var = tk.BooleanVar(value=True)
        self.stat_chk = th.Check(bot, text=f"Gravar {self.stat_rel}", variable=self.stat_var, command=self.refresh)
        self.stat_chk.pack(side="left")
        self.summary = ttk.Label(bot, text="")
        self.summary.pack(side="left", padx=(14, 0))
        th.Button(bot, text="Fechar", command=self.destroy).pack(side="right")
        self.go = th.Button(bot, text="Compilar", style="Accent.TButton", command=self.compile)
        self.go.pack(side="right", padx=8)
        self.bind("<Escape>", lambda e: self.destroy())
        self._job = None
        self.recompute()

    # ------------------------------------------------------------ dados
    def _dir(self, rel: str) -> str:
        return rel.rsplit("/", 1)[0] if "/" in rel else self.ROOT

    def browse(self):
        start = os.path.dirname(self.out_var.get()) if self.out_var.get() else ""
        d = filedialog.askdirectory(parent=self, title=f"Onde criar a pasta de {self.char.display}?", initialdir=start or None)
        if d:
            d = os.path.normpath(d)
            # escolheu a própria pasta do personagem (ex.: a da compilação anterior): usa ela; senão cria a subpasta
            self.out_var.set(d if os.path.basename(d) == _safe_folder(self.char) else os.path.join(d, _safe_folder(self.char)))

    def _schedule(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(500, self.recompute)

    def recompute(self):
        self._job = None
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            self.changed, self.changed_why = ops.changed_files(self.char, self.files, self.rec, self.out_var.get().strip())
        except Exception as e:  # noqa: BLE001
            self.changed, self.changed_why = {f.lower() for f in self.files}, f"não foi possível comparar: {e}"
        finally:
            self.configure(cursor="")
        self.refresh()

    def _file_on(self, f: str) -> bool:
        return self._dir(f).lower() not in self.off_dirs and f.lower() not in self.off_files

    def selected(self) -> list[str]:
        only_changed = self.mode.get() == "changed"
        return [f for f in self.files if self._file_on(f) and (not only_changed or f.lower() in self.changed)]

    def stat_selected(self) -> bool:
        return bool(self.stat_var.get()) and self._file_on(self.stat_rel) and (
            self.mode.get() != "changed" or self.stat_rel.lower() in self.changed)

    def refresh(self):
        tv = self.tv
        open_ = {iid for iid in tv.get_children() if tv.item(iid, "open")}
        tv.delete(*tv.get_children())
        groups: dict[str, list[str]] = {}
        for f in self.files:
            groups.setdefault(self._dir(f), []).append(f)
        groups.setdefault(self.ROOT, []).insert(0, self.stat_rel)
        only_changed = self.mode.get() == "changed"
        for d in sorted(groups, key=lambda d: (d != self.ROOT, d.lower())):
            fs = groups[d]
            ch = sum(1 for f in fs if f.lower() in self.changed)
            off = d.lower() in self.off_dirs
            empty = only_changed and not ch
            n_on = sum(1 for f in fs if self._file_on(f))
            mark = self.OFF if off or empty or not n_on else self.PART if n_on < len(fs) else self.ON
            iid = "d:" + d
            tv.insert("", "end", iid=iid, text=f"{mark}  {d}", values=(f"{n_on}/{len(fs)}" if n_on < len(fs) else len(fs), ch or "-"),
                      open=iid in open_, tags=("off",) if off or empty or not n_on else ("changed",) if ch else ())
            for f in fs:
                is_ch = f.lower() in self.changed
                f_on = self._file_on(f)
                fm = self.ON if f_on and (not only_changed or is_ch) else self.OFF
                tv.insert(iid, "end", iid="f:" + f, text=f"{fm}  {f.rsplit('/', 1)[-1]}", values=("", "alterado" if is_ch else ""),
                          tags=("off",) if not f_on or (only_changed and not is_ch) else ("changed",) if is_ch else ())
        n = len(self.selected()) + (1 if self.stat_selected() else 0)
        why = f"Alterados: {len(self.changed)} de {len(self.files) + 1} — {self.changed_why}."
        if self.missing:
            why += f"  {len(self.missing)} referência(s) não estão na pasta (vão listadas no LEIAME)."
        self.why.configure(text=why)
        rd = " + " + (self.readme_name.get().strip() or "LEIAME") if self.readme_on.get() else ""
        self.summary.configure(text=f"Vai gravar {n} arquivo(s){rd}.")
        if n or self.readme_on.get():
            self.go.state(["!disabled"])
        else:
            self.go.state(["disabled"])

    # ------------------------------------------------------------ marcar pastas
    def _click(self, e):
        iid = self.tv.identify_row(e.y)
        if not iid:
            return
        if self.tv.identify_element(e.x, e.y) in ("Treeitem.indicator", "indicator"):
            return  # setinha: só abre/fecha
        self.toggle(iid)
        return "break"

    def toggle(self, iid: str):
        if not iid:
            return
        if iid.startswith("f:"):  # um arquivo só
            f = iid[2:]
            d = self._dir(f).lower()
            if d in self.off_dirs:  # pasta toda desmarcada: liga a pasta e deixa só este arquivo marcado
                self.off_dirs.discard(d)
                self.off_files |= {x.lower() for x in self.files + [self.stat_rel] if self._dir(x).lower() == d}
                self.off_files.discard(f.lower())
            elif f.lower() in self.off_files:
                self.off_files.discard(f.lower())
            else:
                self.off_files.add(f.lower())
        else:  # pasta: marca/desmarca tudo dentro dela
            d = iid[2:].lower()
            inside = {x.lower() for x in self.files + [self.stat_rel] if self._dir(x).lower() == d}
            if d in self.off_dirs or inside & self.off_files:
                self.off_dirs.discard(d)
                self.off_files -= inside
            else:
                self.off_dirs.add(d)
        self.refresh()
        if self.tv.exists(iid):
            self.tv.focus(iid)
            self.tv.selection_set(iid)

    def set_all(self, on: bool):
        if on:
            self.off_dirs.clear()
            self.off_files.clear()
        else:
            self.off_dirs = {self._dir(f).lower() for f in self.files} | {self.ROOT.lower()}
        self.refresh()

    def insert_powers(self):
        txt = ops.powers_readme(self.char)
        if not txt:
            return messagebox.showinfo("Compilar personagem", "Este personagem não tem poderes no arquivo de talentos.", parent=self)
        self.readme.insert("insert", (chr(10) if self.readme.get("insert linestart", "insert") else "") + txt)
        self.readme.see("insert")
        self.readme.focus_set()

    def default_readme(self):
        self.readme.delete("1.0", "end")
        self.readme.insert("1.0", ops.default_readme(self.char))

    # ------------------------------------------------------------ gravar
    def compile(self):
        out = self.out_var.get().strip()
        if not out:
            self.browse()
            out = self.out_var.get().strip()
            if not out:
                return
        out = os.path.normpath(out)
        only = self.selected()
        stat = self.stat_selected()
        text = self.readme.get("1.0", "end-1c")
        readme_on = bool(self.readme_on.get()) and bool(text.strip())
        if not only and not stat and not readme_on:
            return messagebox.showinfo("Compilar personagem", "Nada marcado para compilar.", parent=self)
        if os.path.isdir(out) and os.listdir(out) and os.path.normcase(out) != os.path.normcase(self.rec.get("out", "")):
            if not messagebox.askyesno("Compilar personagem", f"A pasta já existe e tem arquivos:\n{out}\n\nCopiar por cima?", parent=self):
                return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            files, missing = ops.export_character(self.char, out, only=only, readme=text if readme_on else "",
                                                  readme_name=self.readme_name.get().strip() or "LEIAME.txt",
                                                  file_list=bool(self.list_on.get()), stat=stat)
            self.rec = ops.record_compile(self.char, files, stat, out, extra={
                "readme": text, "readme_on": bool(self.readme_on.get()), "readme_name": self.readme_name.get().strip(),
                "file_list": bool(self.list_on.get()), "mode": self.mode.get(), "off_dirs": sorted(self.off_dirs),
                "off_files": sorted(self.off_files)})
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Compilar personagem", str(e), parent=self)
        finally:
            self.configure(cursor="")
        n = len(files) + (1 if stat else 0)
        self.app.status(f"{self.char.display} compilado: {n} arquivo(s) em {out}")
        if messagebox.askyesno("Compilar personagem", f"{n} arquivo(s) gravados em:\n{out}\n\n"
                               + (f"{len(missing)} itens referenciados não estavam na pasta; costumam ser arquivos do jogo original.\n\n"
                                  if missing else "") + "Abrir a pasta?", parent=self):
            try:
                os.startfile(out)
            except OSError:
                pass
        self.destroy()


# ================================================================ editor de herostat
class HerostatTab(tk.Frame):
    """Lista do herostat do jogo: trocar posições, substituir, adicionar e remover personagens."""

    def __init__(self, app):
        super().__init__(app, bg=BG)   # tk.Frame: só ele pode virar janela própria (docking.Floats)
        self.app, self.proj = app, app.proj
        self.store = os.path.join(os.path.dirname(os.path.abspath(__file__)), "herostat_guardados")
        self.dirty = False
        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        self.save_btn = th.Button(top, text="Salvar herostat", style="Accent.TButton", command=self.save)
        self.save_btn.pack(side="right")  # empacotado primeiro: nunca fica escondido numa janela estreita
        for text, cmd in (("Trocar os 2 selecionados", self.swap), ("Mudar posição...", self.set_pos),
                          ("Substituir por...", self.replace), ("Adicionar...", self.add),
                          ("Tirar", self.remove), ("Abrir como texto", self.open_text),
                          ("Reserva (blocos guardados)...", self.open_reserve)):
            flow = getattr(self, "_flow", None) or th.Flow(top)
            if not hasattr(self, "_flow"):
                self._flow = flow
                flow.pack(side="left", fill="x", expand=True)
            flow.add(th.Button(flow, text=text, command=cmd))
        self.info = ttk.Label(self, style="Dim.TLabel", padding=(10, 0))
        self.info.pack(anchor="w")
        fr = ttk.Frame(self)
        fr.pack(fill="both", expand=True, padx=10, pady=8)
        cols = ("pos", "nome", "interno", "skin", "ps", "jog")
        self.tv = ttk.Treeview(fr, columns=cols, show="headings", selectmode="extended")
        for c, title, w in zip(cols, ("Posição no menu", "Nome", "Nome interno", "Skin", "Powerstyle", "Jogável"), (120, 240, 180, 100, 200, 80)):
            self.tv.heading(c, text=title)
            self.tv.column(c, width=w, stretch=c in ("nome", "ps"))
        sb = ttk.Scrollbar(fr, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<Double-1>", lambda e: self.set_pos())
        self.load()

    # ---- dados ---------------------------------------------------------------
    def load(self):
        self.root = self.proj.load(self.proj.herostat_path).clone() if self.proj.herostat_path else xmlb.Node("characters")
        self.dirty = False
        self.fill()

    def heroes(self) -> list[xmlb.Node]:
        return [s for s in self.root.children if s.name == "stats" and s.get("name")]

    @staticmethod
    def pos(s: xmlb.Node) -> int:
        try:
            return int(s.get("menulocation", "") or -1)
        except ValueError:
            return -1

    def fill(self, select: list[str] = ()):
        self.tv.delete(*self.tv.get_children())
        hs = sorted(self.heroes(), key=lambda s: (self.pos(s) < 0, self.pos(s), s.get("name").lower()))
        seen: dict[int, int] = {}
        for s in hs:
            seen[self.pos(s)] = seen.get(self.pos(s), 0) + 1
        for s in hs:
            p = self.pos(s)
            self.tv.insert("", "end", iid=s.get("name"), values=(
                (str(p) if p >= 0 else "-") + ("   (repetida!)" if p >= 0 and seen[p] > 1 else ""), s.get("charactername", ""),
                s.get("name"), s.get("skin", ""), s.get("powerstyle", ""), s.get("playable", "")))
        for n in select:
            if self.tv.exists(n):
                self.tv.selection_add(n)
                self.tv.see(n)
        self.info.configure(text=f"{len(hs)} personagens em {self.proj.rel(self.proj.herostat_path or '')}"
                            + ("     ALTERAÇÕES NÃO SALVAS: clique em 'Salvar herostat'" if self.dirty else ""))

    def node(self, name: str) -> xmlb.Node | None:
        return next((s for s in self.heroes() if s.get("name") == name), None)

    def changed(self, select=()):
        """Cada alteração é gravada e compilada na hora (data/herostat.engb + .txt, com backup)."""
        self.dirty = True
        self.fill(select)
        if self.save():
            self.fill(select)

    def selected(self, n: int | None = None) -> list[xmlb.Node] | None:
        sel = [self.node(i) for i in self.tv.selection()]
        if n is not None and len(sel) != n:
            self.app.status(f"Selecione {n} personagem(ns) na lista" + (" (Ctrl+clique para o segundo)" if n == 2 else ""))
            return None
        return sel

    # ---- ações ----------------------------------------------------------------
    def swap(self, names: tuple[str, str] | None = None):
        sel = [self.node(n) for n in names] if names else self.selected(2)
        if not sel:
            return
        a, b = sel
        pa, pb = a.get("menulocation", ""), b.get("menulocation", "")
        a.set("menulocation", pb)
        b.set("menulocation", pa)
        self.changed([a.get("name"), b.get("name")])

    def set_pos(self, name: str | None = None, value: int | None = None):
        s = self.node(name) if name else (self.selected(1) or [None])[0]
        if s is None:
            return
        if value is None:
            value = simpledialog.askinteger("Posição no menu", f"Nova posição de {s.get('charactername', s.get('name'))}\n"
                                            "(se outro personagem já estiver nela, os dois trocam de lugar):",
                                            initialvalue=max(self.pos(s), 0), minvalue=0, maxvalue=999, parent=self)
            if value is None:
                return
        other = next((h for h in self.heroes() if h is not s and self.pos(h) == value), None)
        if other is not None:
            other.set("menulocation", s.get("menulocation", "0"))
        s.set("menulocation", str(value))
        self.changed([s.get("name")])

    def free_pos(self) -> int:
        used = {self.pos(h) for h in self.heroes()}
        p = 0
        while p in used:
            p += 1
        return p

    def candidates(self) -> list[tuple[str, xmlb.Node]]:
        have = {h.get("name").lower() for h in self.heroes()}
        out = []
        self._cand_char = {}  # rótulo -> personagem de origem (para trazer os arquivos junto)
        for p in self.app.all_projects():
            if p is self.proj:
                continue
            for c in p.characters:
                if c.name.lower() not in have:
                    label = f"{c.display}   ({c.name})      [{p.label}]"
                    self._cand_char[label] = c
                    out.append((label, c.stats))
        if os.path.isdir(self.store):
            for f in sorted(os.listdir(self.store)):
                for s in pj.read_herostat_snippet(os.path.join(self.store, f)):
                    if s.get("name", "").lower() not in have:
                        out.append((f"{s.get('charactername', s.get('name'))}   ({s.get('name')})      [guardado ao ser tirado do herostat]", s))
        return out

    def pick(self, title: str) -> xmlb.Node | None:
        cands = self.candidates()
        if not cands:
            messagebox.showinfo(title, "Não há personagens fora do herostat para escolher.\n\nEles vêm das abas Criados, Avulsos e "
                                "Outro jogo, e dos que você tirou do herostat por aqui.", parent=self)
            return None
        d = tk.Toplevel(self)
        d.title(title)
        d.configure(bg=PANEL)
        fit(d, 620, 420)
        d.transient(self.app)
        lb = tk.Listbox(d, bg=BG, fg=FG, selectbackground=SEL, font=(th.UI[0], 10), borderwidth=0, highlightthickness=0, activestyle="none")
        lb.pack(fill="both", expand=True, padx=12, pady=12)
        for label, _ in cands:
            lb.insert("end", label)
        lb.selection_set(0)
        res = {}
        ttk.Label(d, style="Dim.TLabel", wraplength=590, justify="left", padding=(12, 0), text=(
            "Personagens de Outro jogo e Avulsos vêm com todos os arquivos (skins, pacotes, poderes, sons, efeitos): você vê a "
            "lista e confirma antes. Os da aba Criados já estão na pasta do jogo.")).pack(anchor="w")
        b = ttk.Frame(d, padding=12)
        b.pack(fill="x")
        th.Button(b, text="Cancelar", command=d.destroy).pack(side="right")
        th.Button(b, text="Escolher", style="Accent.TButton",
                   command=lambda: (res.update(i=lb.curselection()), d.destroy())).pack(side="right", padx=8)
        lb.bind("<Double-1>", lambda e: (res.update(i=lb.curselection()), d.destroy()))
        d.grab_set()
        self.wait_window(d)
        if not res.get("i"):
            return None
        label, stats = cands[res["i"][0]]
        self.picked_char = getattr(self, "_cand_char", {}).get(label)
        return stats.clone()

    def _bring(self, char) -> bool:
        """Personagem de outra pasta (outro jogo / avulso): copia os arquivos dele para o jogo. False = cancelado."""
        if char is None or getattr(char.proj, "kind", "") == "criado" or \
                os.path.normcase(char.proj.root) == os.path.normcase(self.proj.root):
            return True
        try:
            plan = ops.bring_files_plan(char, self.proj)
        except Exception as e:
            return messagebox.askyesno("Trazer arquivos", f"Não consegui listar os arquivos de {char.display}: {e}\n\n"
                                       "Pôr só no herostat mesmo assim?", parent=self)
        text = plan.describe()
        if plan.owned_diff:
            r = messagebox.askyesnocancel(
                "Trazer arquivos", text + "\n\nSIM: substituir esses arquivos (os atuais vão para os backups)\n"
                "NÃO: copiar só os que faltam e manter os atuais\nCANCELAR: não fazer nada", icon="warning", default="cancel",
                parent=self)
            if r is None:
                return False
            overwrite = r
        elif plan.new:
            if not messagebox.askokcancel("Trazer arquivos", text + "\n\nCopiar para a pasta do jogo?", parent=self):
                return False
            overwrite = False
        else:
            return True
        try:
            done = ops.bring_files(plan, overwrite=overwrite)
        except Exception as e:
            messagebox.showerror("Trazer arquivos", f"A cópia parou: {e}", parent=self)
            return False
        self.app.status(f"{char.display}: {len(done)} arquivo(s) copiado(s) para o jogo (backup do que foi substituído)")
        return True

    def add(self, stats: xmlb.Node | None = None, position: int | None = None):
        self.picked_char = None
        s = stats or self.pick("Adicionar personagem ao herostat")
        if s is None:
            return
        if self.node(s.get("name")) is None and not self._bring(self.picked_char):
            return
        if self.node(s.get("name")) is not None:
            return self.app.status(f"{s.get('name')} já está no herostat")
        s.set("menulocation", str(self.free_pos() if position is None else position))
        team = next((i for i, h in enumerate(self.root.children) if h.get("name", "").lower() == "team_character"), len(self.root.children))
        self.root.children.insert(team, s)
        self.changed([s.get("name")])

    def _stash(self, s: xmlb.Node):
        """Guarda o bloco fora do jogo (herostat_guardados); versões anteriores vão para o histórico, nada é apagado."""
        pj.reserve_stats(s, store=self.store)

    def open_reserve(self):
        os.makedirs(self.store, exist_ok=True)
        os.startfile(self.store)

    def remove(self, name: str | None = None):
        sel = [self.node(name)] if name else self.selected()
        if not sel:
            return self.app.status("Selecione o personagem a tirar")
        for s in sel:
            self._stash(s)
            self.root.children.remove(s)
        self.changed()
        self.app.status(f"{len(sel)} personagem(ns) tirado(s) do herostat; o bloco de cada um ficou guardado e pode voltar por 'Adicionar personagem'")

    def replace(self, name: str | None = None, stats: xmlb.Node | None = None):
        old = self.node(name) if name else (self.selected(1) or [None])[0]
        if old is None:
            return
        self.picked_char = None
        new = stats or self.pick(f"Quem entra no lugar de {old.get('charactername', old.get('name'))}?")
        if new is None or not self._bring(self.picked_char):
            return
        new.set("menulocation", old.get("menulocation", "0"))
        self._stash(old)
        i = self.root.children.index(old)
        self.root.children[i] = new
        self.changed([new.get("name")])
        self.app.status(f"{new.get('name')} entrou na posição {new.get('menulocation')}; {old.get('name')} saiu e ficou guardado")

    def open_text(self):
        sel = self.tv.selection()
        self.app.open_file(self.proj.herostat_path, r"^\s*name\s*=\s*" + re.escape(sel[0]) + r"\s*;" if sel else None)

    def save(self) -> bool:
        if not self.proj.herostat_path:
            return False
        if dirty_tabs(self.app, [self.proj.herostat_path]):
            messagebox.showwarning("Salve antes", "O herostat está aberto no editor de texto com alterações não salvas.", parent=self)
            return False
        names = [h.get("name").lower() for h in self.heroes()]
        if len(set(names)) != len(names):
            messagebox.showerror("Herostat", "Há nomes internos repetidos.", parent=self)
            return False
        self.proj.save(self.proj.herostat_path, self.root)
        self.dirty = False
        reload_tabs(self.app, [self.proj.herostat_path])
        self.app.reload_project()
        self.load()
        self.app.status(f"Herostat salvo e compilado: {self.proj.rel(self.proj.herostat_path)}  (o anterior foi para os backups)")
        return True


# ================================================================ mixer de animações
class _AnimList:
    """Tabela (Treeview) com a mesma cara de uma Listbox: clear(), add(), curselection()."""

    def __init__(self, parent):
        self.frame = ttk.Frame(parent)
        self.tv = ttk.Treeview(self.frame, columns=("en", "use"), show="headings", selectmode="extended")
        for c, h, w, st in (("#0", "", 0, False), ("en", "Nome no jogo", 150, False), ("use", "Usado por", 200, True)):
            if c == "#0":
                continue
            self.tv.heading(c, text=h)
            self.tv.column(c, width=theme_px(w), stretch=st)
        self.tv["displaycolumns"] = ("en", "use")
        self.tv["show"] = "tree headings"
        self.tv.heading("#0", text="Animação")
        self.tv.column("#0", width=theme_px(150), stretch=False)
        sc = ttk.Scrollbar(self.frame, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sc.set)
        sc.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        th.tree_tooltips(self.tv)
        th.fit_columns(self.tv)
        self.tv.tag_configure("bad", foreground=th.WARN_SOFT)

    def clear(self):
        self.tv.delete(*self.tv.get_children())

    def add(self, name, en, used, bad=False):
        self.tv.insert("", "end", text=name, values=(en, used), tags=("bad",) if bad else ())

    def curselection(self):
        kids = self.tv.get_children()
        return [kids.index(i) for i in self.tv.selection()]

    def pick(self, i):
        iid = self.tv.get_children()[i]
        self.tv.selection_set(iid)
        self.tv.see(iid)


def _same_path(p, others) -> bool:
    def norm(x):
        return os.path.normcase(os.path.abspath(x)) if x else None
    return bool(p) and norm(p) in [norm(x) for x in others]


def theme_px(n):
    return th.px(n)


class AnimMixer(tk.Toplevel):
    """Janela Animações, com três abas: Mixer (aqui), Visualizador (galeria/animview.py) e Editor
    (galeria/animedit_ui.py). O que está escolhido numa aba (`foco`: personagem, conjunto, animação, corpo e traje)
    vai junto quando se troca de aba.

    A e B valem para a janela toda: A é quem foi aberto primeiro e só muda na coluna da esquerda do Mixer (ou trocando o
    conjunto do próprio personagem); outro personagem ou conjunto escolhido no Visualizador ou no Editor entra no B."""

    def __init__(self, app, left_char=None, right_char=None, parent=None):
        super().__init__(parent or app)  # parent: abrir dentro de outra tela (aba do testador de golpes)
        self.app, self.tools = app, app.anim_tools
        self.title("Animações")
        self.configure(bg=PANEL)
        fit(self, 1300, 860, key="mixer")
        th.dialog_header(self, "Animações", "film", th.OK)
        self.transient(app)
        self.chars = app.all_characters() + app.proj.npcs()
        self.labels = [f"{c.display}   ({c.name})" + ("      [NPC]" if c.is_npc else "" if c.proj is app.proj else f"      [{c.proj.label}]")
                       for c in self.chars]
        self.side = {}
        self.loaded: list[dict] = []   # conjuntos carregados do computador (valem nas três abas)
        self.foco = None              # o que está escolhido: dict(paths, path, name, owner, body, skin)
        self._lado = "A"              # lado em uso (o que o Visualizador e o Editor estão mostrando)
        self._foco_lado: dict[str, dict] = {}   # última escolha de cada lado (animação, corpo e traje)
        self.viewer = self.editor = None
        self._resume = None
        page = self._build_tabs()
        body = ttk.Frame(page, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(2, weight=1)
        body.rowconfigure(0, weight=1)
        for col, key in ((0, "A"), (2, "B")):
            f = ttk.Frame(body)
            f.grid(row=0, column=col, sticky="nsew")
            cb = SearchCombo(f, values=self.labels)
            cb.pack(fill="x")
            srow = ttk.Frame(f)
            srow.pack(fill="x", pady=6)
            sb_ = ttk.Combobox(srow, state="readonly")
            sb_.pack(side="left", fill="x", expand=True)
            lb_btn = th.Button(srow, text="Carregar conjunto...", command=lambda k=key: self.load_external(k))
            lb_btn.pack(side="left", padx=(6, 0))
            th.tooltip(lb_btn, "Abre um conjunto (.igb) de qualquer pasta do computador, ou vários .igb de animação solta "
                               "de uma vez, para copiar animações dele (só leitura)")
            pane = th.DetailPane(f, "film", "Nenhum set aberto", "Escolha um personagem acima para ver as animações do set dele.",
                                 bg=th.PANEL)
            pane.pack(fill="both", expand=True)
            lb = _AnimList(pane.body)
            lb.frame.pack(fill="both", expand=True)
            bar = th.ActionBar(pane.body)
            bar.pack(fill="x", pady=(6, 0))
            bar.secondary("Visualizar", lambda k=key: self.preview(k), tip="Toca a animação escolhida (ou duplo clique)")
            bar.secondary("Editar", lambda k=key: self.edit(k), tip="Abre a animação escolhida na aba Editor")
            bar.secondary("Renomear...", lambda k=key: self.rename(k))
            bar.more([("Extrair para pasta...", lambda k=key: self.extract(k)),
                      ("Remover do set", lambda k=key: self.delete(k), True)])
            bar.set_enabled(False)
            lb.tv.bind("<<TreeviewSelect>>", lambda e, b=bar, l=lb: b.set_enabled(bool(l.curselection())), add="+")
            lb.tv.bind("<<TreeviewSelect>>", lambda e, k=key: self._focus_side(k), add="+")
            lb.tv.bind("<Double-1>", lambda e, k=key: self.preview(k))
            self.side[key] = {"char": cb, "set": sb_, "list": lb, "sets": [], "names": [], "pane": pane, "ext": None}
            cb.bind("<<ComboboxSelected>>", lambda e, k=key: (self.char_changed(k), self._focus_set(k)))
            sb_.bind("<<ComboboxSelected>>", lambda e, k=key: (self.fill(k), self._focus_set(k)))
        mid = ttk.Frame(body, padding=10)
        mid.grid(row=0, column=1)
        th.Button(mid, text="Copiar  >>", style="Accent.TButton", command=lambda: self.copy("A", "B")).pack(pady=6)
        th.Button(mid, text="<<  Copiar", command=lambda: self.copy("B", "A")).pack(pady=6)
        self.msg = ttk.Label(page, style="Dim.TLabel", padding=(12, 0, 12, 10), wraplength=1140, justify="left", text=(
            "Escolha um personagem e um set de cada lado. Cada operação remonta o set numa pasta temporária, confere que nenhuma "
            "animação sumiu e só então troca o arquivo (o original vai para os backups). O jogo só reconhece nomes que estão na shared_anims."))
        self.msg.pack(anchor="w", side="bottom", before=body)
        if not self.tools.available:
            self.msg.configure(text="Ferramenta de animação não encontrada em tools/ (animationProducer.exe e sgOptimizer.exe).", foreground=ERR_SOFT)
        for key, ch in (("A", left_char), ("B", right_char)):
            if char_index(self.chars, ch) >= 0:
                self.side[key]["char"].current(char_index(self.chars, ch))
                self.char_changed(key)

        self.protocol("WM_DELETE_WINDOW", self.close)

    # ---- abas -----------------------------------------------------------------------------
    def _build_tabs(self):
        """Devolve o quadro da aba Mixer. Sem o módulo galeria a janela fica só com o Mixer."""
        try:
            import galeria
            self.tabs = galeria.anim_tabs(self)
        except Exception:  # noqa: BLE001
            self.tabs = None
            f = ttk.Frame(self)
            f.pack(fill="both", expand=True)
            return f
        self.tabs.bar.pack(fill="x", padx=12)
        self.tabs.area.pack(fill="both", expand=True)
        self.pages = {k: self.tabs.add(ttk.Frame(self), t)
                      for k, t in (("mixer", "Mixer"), ("view", "Visualizador"), ("edit", "Editor"))}
        self.tabs.select(self.pages["mixer"])
        self.tabs.on_select = self._tab_shown
        return self.pages["mixer"].widget

    def _tab_shown(self, pg):
        kind = next(k for k, p in self.pages.items() if p is pg)
        for k, w in (("view", self.viewer), ("edit", self.editor)):   # escondida não fica tocando
            if w is not None and k != kind and w.view.playing:
                w.view.stop()
                self._resume = k
        if kind == "mixer":
            return self._show_in_mixer(self.foco)
        w = self._ensure(kind)
        if w is None:
            return
        f = self.foco or self._default_focus()   # antes de reler: a releitura toca (e escolhe) a que já estava lá
        w.refresh()
        if f and not self._shows(kind, f) and not (kind == "edit" and w.touched):
            self._open_in(kind, f)
        elif self._resume == kind and not w.view.playing:
            w.view.toggle_play()
        if self._resume == kind:
            self._resume = None

    def _ensure(self, kind):
        """Monta a aba na primeira vez que ela é usada."""
        name = "viewer" if kind == "view" else "editor"
        if getattr(self, name) is None:
            page = self.pages[kind].widget
            try:
                import galeria
                if kind == "view":
                    self.viewer = galeria.anim_viewer(page, self)
                    self.viewer.pack(fill="both", expand=True)
                else:
                    self.editor = galeria.anim_editor(page, self)
                    self.editor.on_saved = self._edited
            except Exception as e:  # noqa: BLE001
                for w in page.winfo_children():
                    w.destroy()
                ttk.Label(page, text=f"Não consegui abrir esta aba: {e}", padding=20).pack(anchor="w")
        return getattr(self, name)

    def _shows(self, kind, f) -> bool:
        """A aba já está com essa animação?"""
        if kind == "view":
            a, src = self.viewer.view.cur, self.viewer.paths
            ok = a is not None and _same_path(f["path"], src) and a.name == f["name"]
        else:
            ok = _same_path(f["path"], [self.editor.set_path]) and self.editor.cur_name() == f["name"]
        w = self.viewer if kind == "view" else self.editor
        return ok and (f["body"] is None or self._same(f["body"], w.body)) and f["skin"] in (None, w.cur_skin())

    def _open_in(self, kind, f):
        self.busy(True)
        try:
            if kind == "view":
                self.viewer.open(f["paths"], f["name"], f["owner"], f["body"], f["skin"])
            else:
                who = f["owner"] or f["body"]
                sets = self.sets_of(who) if who is not None else []
                best = self.best_set(who) if who is not None else []
                self.editor.open(f["path"], f["name"], who, best + sets, imported=f["owner"] is None,
                                 body=f["body"], skin=f["skin"])
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Animações", f"Não consegui abrir a animação: {e}", parent=self)
        finally:
            self.busy(False)

    def _go(self, kind):
        if self.tabs is None:
            return self.msg.configure(text="O visualizador e o editor precisam do módulo galeria (Pillow e numpy).")
        self.tabs.select(self.pages[kind])

    def set_focus(self, paths, path, name, owner=None, body=None, skin=None, lado=None):
        """skin: número do traje (None: o que já estava escolhido, se o corpo é o mesmo).
        lado: A ou B; None (veio de outra aba): o Mixer já recebe o conjunto no lado certo."""
        if skin is None and self.foco and self._same(self.foco["body"], body):
            skin = self.foco["skin"]
        self.foco = {"paths": list(paths), "path": path, "name": name, "owner": owner, "body": body, "skin": skin}
        if lado is None:
            self._show_in_mixer(self.foco)
        else:
            self._lado = lado
        if self._has(self._lado, self.foco):
            self._foco_lado[self._lado] = self.foco
        if self.viewer is not None:
            self.viewer.show_sides()

    def _has(self, key, f) -> bool:
        """O conjunto de `f` é o que está aberto neste lado?"""
        s = self.side[key]
        return _same_path(f["path"], s["ext"]["paths"] if s["ext"] else [self._set(key) or ""])

    def side_label(self, key) -> str:
        """Texto do lado para o Visualizador: personagem e conjunto ("" se está vazio)."""
        s, c, p = self.side[key], self._char(key), self._set(key)
        if not p:
            return ""
        return s["ext"]["label"] if s["ext"] else f"{c.display}  ·  {os.path.basename(p)}"

    def view_side(self, key):
        """Mostra no Visualizador o que está neste lado, como ficou da última vez."""
        if not self._set(key) or not self.side[key]["names"]:
            return
        f = self._foco_lado.get(key)
        if f and self._has(key, f) and f["name"] in self.side[key]["names"]:
            self.foco, self._lado = f, key
        else:
            self._focus_set(key)
        self._open_in("view", self.foco)

    def send(self) -> str:
        """Copia a animação que está no Visualizador para o conjunto do outro lado; devolve o que dizer na tela."""
        src, f = self._lado, self.foco
        dst = "B" if src == "A" else "A"
        if not f or not self._has(src, f):
            return "Escolha uma animação para enviar."
        if not self._set(dst):
            return f"O lado {dst} está vazio. Escolha outro personagem em \"Animações de\"."
        antes = self.msg.cget("text")
        self.msg.configure(text="")
        self.copy(src, dst, [f["name"]])
        txt = self.msg.cget("text")
        if not txt:
            self.msg.configure(text=antes)
        return txt

    def _same(self, a, b) -> bool:
        return a is b or (a is not None and b is not None and self.char_pos(a) == self.char_pos(b) >= 0)

    def _focus_side(self, key):
        """A animação marcada neste lado passa a ser a escolhida."""
        names = self.picked(key)
        if names:
            self._focus_name(key, names[0])

    def _focus_set(self, key):
        """Trocou o personagem ou o conjunto deste lado: as outras abas acompanham, na mesma animação se ela existir."""
        names, old = self.side[key]["names"], (self.foco or {}).get("name")
        if names:
            self._focus_name(key, old if old in names else "idle" if "idle" in names else names[0])

    def _focus_name(self, key, name):
        sp, s, c, f = self._src(key, name), self.side[key], self._char(key), self.foco
        if not sp:
            return
        # corpo escolhido no Visualizador ou no Editor continua valendo enquanto o personagem do conjunto é o mesmo
        if f and f["body"] is not None and (c is None or self._same(f["owner"], c)):
            body = f["body"]
        else:
            body = c or self._char("B" if key == "A" else "A")
        self.set_focus(s["ext"]["paths"] if s["ext"] else [sp], sp, name, c, body, lado=key)

    def _show_in_mixer(self, f):
        """Mostra no Mixer o conjunto e a animação escolhidos nas outras abas (no lado que já tem o conjunto ou o
        personagem; senão no B, para o A nunca se perder)."""
        if not f:
            return
        keys = [self._lado, "B" if self._lado == "A" else "A"]
        livre = "B" if self._set("A") else "A"
        key = next((k for k in keys if self._has(k, f)), None)
        if key is None and f["owner"] is None:
            got = next((x for x in self.loaded if _same_path(f["path"], x["paths"])), None)
            if got is None:       # .igb importado no Editor
                src = {n: p for p in reversed(f["paths"]) for n in self.tools.names(p)}
                got = {"paths": f["paths"], "src": src, "label": os.path.basename(f["path"]), "note": ""}
                self.loaded.append(got)
            key = livre
            self._put_external(key, got)
        elif key is None:
            i = self.char_pos(f["owner"])
            if i < 0:
                return
            key = next((k for k in keys if self._same(self._char(k), f["owner"])), livre)
            s = self.side[key]
            if not self._same(self._char(key), f["owner"]):
                s["char"].current(i)
                self.char_changed(key)
            j = next((j for j, p in enumerate(s["sets"]) if _same_path(f["path"], [p])), None)
            if j is None:
                return
            if j != s["set"].current():
                s["set"].current(j)
                self.fill(key)
        self._lado = key
        names = self.side[key]["names"]
        if f["name"] in names and f["name"] not in self.picked(key):
            self.side[key]["list"].pick(names.index(f["name"]))

    def _default_focus(self):
        """Nada escolhido ainda: o conjunto que estiver aberto no Mixer."""
        for key in ("A", "B"):
            if self._set(key) and self.side[key]["names"]:
                self._focus_set(key)
                return self.foco
        return None

    def open_editor(self, set_path, name, owner):
        """Vai para a aba Editor com este conjunto (name None: a primeira animação)."""
        if name is None:
            names = self.side["A"]["names"] if _same_path(set_path, [self._set("A") or ""]) else self.tools.names(set_path)
            name = "idle" if "idle" in names else next(iter(names), None)
        self.set_focus([set_path], set_path, name, owner, owner)
        self._go("edit")

    def edit_current(self):
        """Botão Editar: leva a animação escolhida para o editor (pergunta antes se há edição não gravada)."""
        f = self.foco
        self._go("edit")
        if self.editor is not None and f and not self._shows("edit", f):
            self._open_in("edit", f)

    def _edited(self):
        """O editor gravou: a lista do Mixer que mostra esse conjunto é relida."""
        for k in ("A", "B"):
            if _same_path(self.editor.target_path, [self._set(k) or ""]):
                self.fill(k)

    def close(self):
        if self.editor is not None and self.editor.touched:
            self._go("edit")
            if not self.editor.leave_ok():
                return
        self.destroy()

    # ---- personagens e conjuntos (usado pelas três abas) ----------------------------------------
    def char_pos(self, c) -> int:
        return char_index(self.chars, c)

    def sets_of(self, c) -> list[str]:
        return self.tools.char_sets(c)

    def best_set(self, c) -> list[str]:
        """O conjunto principal (o maior), numa lista; vazia se não tem."""
        return sorted(self.sets_of(c), key=os.path.getsize, reverse=True)[:1]

    def _char(self, key):
        i = self.side[key]["char"].current()
        return self.chars[i] if i >= 0 else None

    def _set(self, key):
        s = self.side[key]
        if s["ext"]:
            return s["ext"]["paths"][0]
        i = s["set"].current()
        return s["sets"][i] if 0 <= i < len(s["sets"]) else None

    def busy(self, on: bool):
        self.configure(cursor="watch" if on else "")
        self.update_idletasks()

    def _src(self, key, name: str) -> str | None:
        """Arquivo de onde vem a animação 'name' deste lado (o set, ou o .igb solto que a contém)."""
        s = self.side[key]
        if s["ext"]:
            return s["ext"]["src"].get(name)
        return self._set(key)

    def _ext_refuse(self, key) -> bool:
        if self.side[key]["ext"]:
            self.msg.configure(text="Este lado é um conjunto carregado do computador: ele só serve de origem "
                                    "(copie dele, visualize ou extraia). Para mexer, escolha um personagem.")
            return True
        return False

    def ask_external(self) -> dict | None:
        """Carregar conjunto: um set .igb de qualquer pasta, ou vários .igb de animação solta (viram um conjunto só).
        Devolve {paths, src: nome -> arquivo, label, note} e guarda em `loaded`."""
        paths = filedialog.askopenfilenames(parent=self, title="Conjunto de animações (.igb) - pode escolher vários soltos",
                                            filetypes=[("Animações IGB", "*.igb"), ("Todos os arquivos", "*.*")])
        if not paths:
            return None
        paths = [os.path.abspath(p) for p in paths]
        src: dict[str, str] = {}
        bad, dup = [], []
        self.busy(True)
        try:
            for p in paths:
                try:
                    names = self.tools.names(p)
                except Exception as e:
                    bad.append(f"{os.path.basename(p)}: {e}")
                    continue
                if not names:
                    bad.append(f"{os.path.basename(p)}: nenhuma animação")
                for n in names:
                    if n in src:
                        dup.append(f"{n} ({os.path.basename(p)})")
                    else:
                        src[n] = p
        finally:
            self.busy(False)
        if not src:
            messagebox.showerror("Carregar conjunto", "Nenhuma animação lida.\n\n" + "\n".join(bad), parent=self)
            return None
        used = [p for p in paths if p in src.values()]
        label = (os.path.basename(used[0]) if len(used) == 1
                 else f"{len(used)} arquivos soltos  ({os.path.basename(os.path.dirname(used[0]))})")
        note = f"Carregado: {label} ({len(src)} animações, só leitura)."
        if dup:
            note += "  Nomes repetidos ignorados: " + ", ".join(dup[:6]) + ("..." if len(dup) > 6 else "")
        if bad:
            note += "  Não lidos: " + "; ".join(bad[:4])
        got = {"paths": used, "src": src, "label": label, "note": note}
        self.loaded = [x for x in self.loaded if x["paths"] != used] + [got]
        return got

    def load_external(self, key):
        got = self.ask_external()
        if not got:
            return
        if self.foco is None:
            self._default_focus()     # guarda o corpo que estava aqui para mostrar o conjunto carregado
        self._put_external(key, got)
        self._focus_set(key)
        self.msg.configure(text=got["note"])

    def _put_external(self, key, got):
        s = self.side[key]
        s["ext"] = got
        s["sets"] = []
        s["char"].set("")
        s["set"].configure(values=["[do computador] " + got["label"]])
        s["set"].current(0)
        self.fill(key)
        if self.viewer is not None:
            self.viewer.show_sides()

    def char_changed(self, key):
        s, c = self.side[key], self._char(key)
        s["ext"] = None
        s["sets"] = self.tools.char_sets(c) if c else []
        s["set"].configure(values=[os.path.basename(p) for p in s["sets"]])
        s["set"].set("")
        if s["sets"]:
            best = max(range(len(s["sets"])), key=lambda i: os.path.getsize(s["sets"][i]))
            s["set"].current(best)
        self.fill(key)

    def fill(self, key):
        s, c, sp = self.side[key], self._char(key), self._set(key)
        s["list"].clear()
        s["names"] = []
        s["pane"].show(bool(sp))
        if not sp:
            return
        if s["ext"]:
            table = self.tools.enums(self.app.proj)
            by_name: dict[str, list[str]] = {}
            for e, n in table.items():
                by_name.setdefault(n, []).append(e)
            loose = len(s["ext"]["paths"]) > 1
            s["names"] = sorted(s["ext"]["src"])
            for n in s["names"]:
                en = ", ".join(by_name.get(n, [])) or "fora da shared_anims!"
                s["list"].add(n, en, os.path.basename(s["ext"]["src"][n]) if loose else "", bad=n not in by_name)
            return
        self.busy(True)
        try:
            names = sorted(self.tools.names(sp))
        except Exception as e:
            self.msg.configure(text=str(e))
            return
        finally:
            self.busy(False)
        table = self.tools.enums(c.proj)
        by_name: dict[str, list[str]] = {}
        for e, n in table.items():
            by_name.setdefault(n, []).append(e)
        used: dict[str, list[str]] = {}
        if c.powerstyle_path:
            try:
                for m in c.proj.load(c.powerstyle_path).children:
                    e = (m.get("animenum") or "").lower()
                    if e in table:
                        used.setdefault(table[e], []).append(m.get("name", ""))
            except Exception:
                pass
        try:
            import power_fx
            talents = power_fx.move_talents(c)
        except Exception:
            talents = {}

        def who(move: str) -> str:
            """FightMove com o poder (talento) a que pertence: power3 [Freeze Breath]."""
            t = talents.get(move.lower())
            return f"{move} [{', '.join(t)}]" if t else move

        s["names"] = names
        for n in names:
            en = ", ".join(by_name.get(n, [])) or "fora da shared_anims!"
            s["list"].add(n, en, ", ".join(who(m) for m in used[n][:4]) if n in used else "", bad=n not in by_name)

    def picked(self, key) -> list[str]:
        s = self.side[key]
        return [s["names"][i] for i in s["list"].curselection()]

    def preview(self, key):
        """Toca a animação escolhida na aba Visualizador (no corpo do dono do set ou do personagem do outro lado)."""
        if not self.picked(key):
            return self.msg.configure(text="Escolha uma animação na lista para visualizar.")
        self._focus_side(key)
        self._go("view")

    def edit(self, key):
        if not self.picked(key):
            return self.msg.configure(text="Escolha uma animação na lista para editar.")
        self._focus_side(key)
        self.edit_current()

    def valid_name(self, key, name: str) -> bool:
        c = self._char(key) or self.app
        if not re.fullmatch(r"[a-z0-9_]+", name):
            messagebox.showerror("Nome inválido", "Use letras minúsculas, números e _.", parent=self)
            return False
        if name not in set(self.tools.enums(c.proj).values()):
            return messagebox.askyesno("Nome fora da tabela", f"'{name}' não está na shared_anims: o jogo não vai conseguir tocar essa "
                                       "animação por nome.\n\nUsar assim mesmo?", parent=self)
        return True

    def run(self, key, drop, adds, done: str):
        c, sp = self._char(key), self._set(key)
        self.busy(True)
        try:
            self.tools.change_set(c.proj, sp, drop, adds)
        except Exception as e:
            self.busy(False)
            messagebox.showerror("Nada foi alterado", str(e), parent=self)
            return False
        self.busy(False)
        self.msg.configure(text=done + f"   ({os.path.basename(sp)}, original nos backups)")
        for k in ("A", "B"):
            if self._set(k) == sp:
                self.fill(k)
        return True

    def copy(self, src, dst, names=None):
        if self._ext_refuse(dst):
            return
        names, ssp, dsp = names or self.picked(src), self._set(src), self._set(dst)
        if not names or not ssp or not dsp:
            return self.msg.configure(text="Selecione as animações de um lado e um set do outro.")
        if ssp == dsp:
            return self.msg.configure(text="Os dois lados estão no mesmo set; para duplicar dentro dele use Renomear.")
        have = set(self.side[dst]["names"])
        adds, drop = [], set()
        for n in names:
            new = n
            if n in have:
                new = simpledialog.askstring("Já existe no destino", f"'{n}' já existe em {os.path.basename(dsp)}.\n\n"
                                             "Deixe o mesmo nome para SUBSTITUIR, ou digite outro nome para entrar ao lado:",
                                             initialvalue=n, parent=self)
                if new is None:
                    continue
                new = new.strip().lower()
            if new != n and not self.valid_name(dst, new):
                continue
            if new in have:
                drop.add(new)
            adds.append((self._src(src, n), n, new))
        if adds:
            self.run(dst, drop, adds, f"{len(adds)} animação(ões) copiadas: " + ", ".join(f"{a}->{b}" if a != b else a for _, a, b in adds))

    def rename(self, key):
        if self._ext_refuse(key):
            return
        names, sp = self.picked(key), self._set(key)
        if len(names) != 1:
            return self.msg.configure(text="Selecione uma animação para renomear.")
        new = simpledialog.askstring("Renomear animação", f"Novo nome para '{names[0]}':", initialvalue=names[0], parent=self)
        if not new or new.strip().lower() == names[0]:
            return
        new = new.strip().lower()
        if new in self.side[key]["names"]:
            return messagebox.showerror("Renomear", f"'{new}' já existe neste set.", parent=self)
        if self.valid_name(key, new):
            self.run(key, {names[0]}, [(sp, names[0], new)], f"{names[0]} renomeada para {new}")

    def delete(self, key):
        if self._ext_refuse(key):
            return
        names = self.picked(key)
        if names and messagebox.askyesno("Remover", f"Remover {len(names)} animação(ões) deste set?\n\n" + ", ".join(names), parent=self):
            self.run(key, set(names), [], f"{len(names)} animação(ões) removidas")

    def extract(self, key):
        names, sp = self.picked(key) or self.side[key]["names"], self._set(key)
        if not sp:
            return
        out = filedialog.askdirectory(parent=self, title="Pasta para os .igb individuais")
        if not out:
            return
        out = os.path.join(out, os.path.splitext(os.path.basename(sp))[0])
        self.busy(True)
        try:
            by_file: dict[str, list[str]] = {}
            for n in names:
                by_file.setdefault(self._src(key, n), []).append(n)
            done = []
            for f, ns in by_file.items():
                done += self.tools.extract_to(f, ns, out)
        except Exception as e:
            self.busy(False)
            return messagebox.showerror("Extrair", str(e), parent=self)
        self.busy(False)
        self.msg.configure(text=f"{len(done)} animações extraídas para {out}")


# ================================================================ editor de npcstat
class NpcstatTab(tk.Frame):
    """Lista e formulário do data/npcstat: editar, duplicar, criar NPC a partir de um herói, remover."""
    FIELDS = (("charactername", "Nome exibido", ""), ("skin", "Skin", "número do .igb em actors/"),
              ("characteranims", "Animações", "um set só; NPC não usa _4_combat"), ("powerstyle", "Powerstyle", "vazio = não luta"),
              ("sounddir", "Som", "normalmente fica no banco do mapa"), ("team", "Time", "enemy ou hero"),
              ("level", "Nível", ""), ("body", "Body", ""), ("mind", "Mind", ""), ("strength", "Strength", "dano dos golpes comuns"),
              ("specific_health", "Vida fixa", "número ou código tipo M_HLTH36"), ("npchealthscale", "Vida x", "2.3 = 230%"),
              ("npcdamagescale", "Dano x", "0.7 = 70%"), ("scale_factor", "Tamanho x", ""),
              ("combolevel", "Combo", "basic, veryeasy, easy, medium, hard, popup, popsmash"),
              ("dangerrating", "Danger rating", "50 = imune a morte instantânea"), ("spawnorbs", "Orbes", "quantos solta ao apanhar"),
              ("aiforceranged", "Luta de longe", "true = mantém distância e usa projéteis"))
    VILLAIN_TALENTS = (("might", "1"), ("monst_dmg_high", "3"), ("monst_dmg_low", "3"), ("monst_health", "3"),
                       ("fightstyle_villain", "1"), ("villain_resistances", "1"))

    def __init__(self, app):
        super().__init__(app, bg=BG)   # tk.Frame: só ele pode virar janela própria (docking.Floats)
        self.app, self.proj = app, app.proj
        self.path = self.proj.resolve("data/npcstat")
        self.dirty = False
        self.pending: list[tuple[str, xmlb.Node]] = []  # arquivos novos (powerstyle, pacotes) gravados junto no Salvar
        self.current: xmlb.Node | None = None
        top = ttk.Frame(self, padding=(10, 8))
        top.pack(fill="x")
        self.filter = tk.StringVar()
        ttk.Label(top, text="Filtrar:").pack(side="left")
        ttk.Entry(top, textvariable=self.filter, width=22).pack(side="left", padx=6)
        self.fight_only = tk.BooleanVar(value=False)
        th.Check(top, text="só os que lutam", variable=self.fight_only, command=self.fill).pack(side="left", padx=(0, 10))
        th.Button(top, text="Salvar npcstat", style="Accent.TButton", command=self.save).pack(side="right")
        # ações numa linha própria, de largura cheia: em janela estreita quebram em duas linhas em vez de sumir
        flow = th.Flow(self)
        flow.pack(fill="x", padx=10, pady=(0, 6))
        for text, cmd in (("Novo NPC de herói...", self.new_from_hero), ("Duplicar...", self.duplicate),
                          ("Remover", self.remove), ("Abrir como texto", self.open_text),
                          ("Compilar NPC (pasta)...", self.export), ("Usar em mapas...", self.use_in_maps)):
            flow.add(th.Button(flow, text=text, command=cmd))
        self.info = ttk.Label(self, style="Dim.TLabel", padding=(10, 0))
        self.info.pack(anchor="w")
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=10, pady=8)
        lf = ttk.Frame(body)
        cols = ("nome", "interno", "skin", "ps", "nivel", "vida", "dano")
        self.tv = ttk.Treeview(lf, columns=cols, show="headings", selectmode="browse")
        for c, title, w in zip(cols, ("Nome", "Nome interno", "Skin", "Powerstyle", "Nível", "Vida", "Dano x"), (170, 170, 70, 150, 50, 90, 60)):
            self.tv.heading(c, text=title)
            self.tv.column(c, width=w, stretch=c in ("nome", "interno", "ps"))
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._select_changed())
        self._snap = None  # estado do formulário logo depois de mostrado (para saber se foi editado)
        body.add(lf, weight=3)
        rf = ttk.Frame(body, padding=(12, 0, 0, 0))
        self.title_lbl = ttk.Label(rf, font=(th.UI[0], 13, "bold"), text="Selecione um NPC")
        self.title_lbl.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
        self.vars: dict[str, tk.StringVar] = {}
        for i, (key, label, hint) in enumerate(self.FIELDS, 1):
            ttk.Label(rf, text=label).grid(row=i, column=0, sticky="w")
            v = tk.StringVar()
            self.vars[key] = v
            ttk.Entry(rf, textvariable=v, width=24).grid(row=i, column=1, sticky="w", padx=8, pady=1)
            ttk.Label(rf, text=hint, style="Dim.TLabel").grid(row=i, column=2, sticky="w")
        r = len(self.FIELDS) + 1
        ttk.Label(rf, text="Talentos (um por linha: nome nível)").grid(row=r, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.tal = tk.Text(rf, bg=BG, fg=FG, insertbackground=FG, font=("Consolas", 10), height=7, width=44, borderwidth=0, highlightthickness=0, padx=6, pady=4)
        self.tal.grid(row=r + 1, column=0, columnspan=3, sticky="ew")
        ttk.Label(rf, text="Outros campos (um por linha: campo = valor)").grid(row=r + 2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        self.other = tk.Text(rf, bg=BG, fg=FG, insertbackground=FG, font=("Consolas", 10), height=6, width=44, borderwidth=0, highlightthickness=0, padx=6, pady=4)
        self.other.grid(row=r + 3, column=0, columnspan=3, sticky="ew")
        bf = ttk.Frame(rf)
        bf.grid(row=r + 4, column=0, columnspan=3, sticky="w", pady=10)
        th.Button(bf, text="Aplicar e salvar", style="Accent.TButton", command=self.apply_form).pack(side="left")
        th.Button(bf, text="Pôr talentos padrão de vilão", command=self.villain_talents).pack(side="left", padx=6)
        th.Button(bf, text="Converter poder de herói para este NPC...", command=self.convert).pack(side="left")
        self.note = ttk.Label(rf, style="Dim.TLabel", wraplength=470, justify="left")
        self.note.grid(row=r + 5, column=0, columnspan=3, sticky="w")
        body.add(rf, weight=2)
        self.filter.trace_add("write", lambda *a: self.fill())
        self.load()

    def use_in_maps(self):
        """Abre o módulo spawner/ (trocar NPC do mapa) com este NPC já escolhido como NPC novo."""
        name = self.current.get("name") if self.current is not None else None
        if hasattr(self.app, "npc_spawner"):
            self.app.npc_spawner(name, where=bool(name))

    # ---- dados ----------------------------------------------------------------
    def load(self):
        self.root = self.proj.load(self.path).clone() if self.path else xmlb.Node("characters")
        self.dirty = False
        self.pending = []
        self.current = None
        self.fill()

    def npcs(self) -> list[xmlb.Node]:
        return [s for s in self.root.children if s.name == "stats" and s.get("name")]

    def node(self, name: str) -> xmlb.Node | None:
        return next((s for s in self.npcs() if s.get("name") == name), None)

    def fill(self, select: str | None = None):
        q = self.filter.get().lower().strip()
        self.tv.delete(*self.tv.get_children())
        seen = set()
        for s in sorted(self.npcs(), key=lambda s: (s.get("charactername", "").lower(), s.get("name").lower())):
            if self.fight_only.get() and not s.get("powerstyle"):
                continue
            if q and q not in s.get("name").lower() and q not in s.get("charactername", "").lower() and q not in s.get("powerstyle", "").lower():
                continue
            if s.get("name") in seen:
                continue
            seen.add(s.get("name"))
            self.tv.insert("", "end", iid=s.get("name"), values=(
                s.get("charactername", ""), s.get("name"), s.get("skin", ""), s.get("powerstyle", ""), s.get("level", ""),
                s.get("specific_health", "") or (("x" + s.get("npchealthscale")) if s.get("npchealthscale") else ""), s.get("npcdamagescale", "")))
        if select and self.tv.exists(select):
            self.tv.selection_set(select)
            self.tv.see(select)
        n = self.npcs()
        self.info.configure(text=f"{len(n)} NPCs ({sum(1 for s in n if s.get('powerstyle'))} com powerstyle) em {self.proj.rel(self.path or '')}"
                            + ("     ALTERAÇÕES NÃO SALVAS: clique em 'Salvar npcstat'" if self.dirty else ""))

    def _form_state(self):
        return ({k: v.get().strip() for k, v in self.vars.items()}, self.tal.get("1.0", "end").strip(), self.other.get("1.0", "end").strip())

    def form_changed(self) -> bool:
        return self.current is not None and self._snap is not None and self._form_state() != self._snap

    def _select_changed(self):
        sel = self.tv.selection()
        if self.current is not None and (not sel or sel[0] != self.current.get("name")) and self.form_changed():
            # trocou de NPC com o formulário editado: grava o que foi digitado antes de mostrar o outro
            prev = self.current.get("name")
            if self._form_to_node(self.current):
                self.dirty = True
                if self.save(select=sel[0] if sel else None):
                    self.app.status(f"{prev}: alterações do formulário salvas antes de trocar de NPC")
                    return
        self.show()

    def select(self, name: str):
        """Mostra um NPC (usado pela barra lateral)."""
        self.filter.set("")
        self.fight_only.set(False)
        self.fill(name)
        self.show()

    def export(self):
        s = self.current
        if s is None:
            return self.app.status("Selecione o NPC a compilar")
        if self.form_changed() and not self.save():
            return
        npc = next((c for c in self.proj.npcs() if c.name == s.get("name")), None)
        if npc is None:
            npc = pj.Character(self.proj, s)
            npc.is_npc = True
        export_character(self.app, npc)

    def show(self):
        sel = self.tv.selection()
        s = self.node(sel[0]) if sel else None
        self.current = s
        known = {k for k, _, _ in self.FIELDS}
        for k in known:
            self.vars[k].set(s.get(k, "") if s is not None else "")
        self.tal.delete("1.0", "end")
        self.other.delete("1.0", "end")
        self._snap = None
        if s is None:
            return self.title_lbl.configure(text="Selecione um NPC")
        self.title_lbl.configure(text=f"{s.get('charactername', '')}   ({s.get('name')})")
        self.tal.insert("1.0", "\n".join(f"{t.get('name', '')} {t.get('level', '1')}" for t in s.children if t.name == "talent"))
        self.other.insert("1.0", "\n".join(f"{k} = {v}" for k, v in s.attrs if k not in known and k != "name"))
        extra = [c.name for c in s.children if c.name != "talent"]
        ps = s.get("powerstyle")
        self.note.configure(text=(("Blocos mantidos como estão: " + ", ".join(extra) + ". ") if extra else "")
                            + ("" if not ps else "Powerstyle existe na pasta. " if self.proj.resolve(f"data/powerstyles/{ps}")
                               or any(os.path.basename(p).lower().startswith(ps.lower() + ".") for p, _ in self.pending)
                               else f"ATENÇÃO: data/powerstyles/{ps} não existe nesta pasta. "))
        self._snap = self._form_state()

    def changed(self, select=None):
        """Cada alteração é gravada e compilada na hora (data/npcstat.engb + .txt, com backup)."""
        self.dirty = True
        self.save(select=select)

    # ---- formulário --------------------------------------------------------------
    def apply_form(self, quiet: bool = False) -> bool:
        s = self.current
        if s is None:
            return False
        if not self._form_to_node(s):
            return False
        self.changed(s.get("name"))
        if not quiet and not self.dirty:
            self.app.status(f"{s.get('name')} salvo e compilado em {self.proj.rel(self.path)}")
        return not self.dirty

    def _form_to_node(self, s: xmlb.Node) -> bool:
        """Passa o formulário para o bloco do NPC (sem gravar). False se o formulário tiver erro."""
        known = [k for k, _, _ in self.FIELDS]
        attrs = [["name", s.get("name")]]
        for k in known:
            v = self.vars[k].get().strip()
            if v:
                attrs.append([k, v])
        for ln, line in enumerate(self.other.get("1.0", "end").split("\n"), 1):
            line = line.strip().rstrip(";").strip()
            if not line:
                continue
            if "=" not in line:
                messagebox.showerror("Outros campos", f"Linha {ln}: use  campo = valor", parent=self)
                return False
            k, v = (x.strip() for x in line.split("=", 1))
            if not re.fullmatch(r"[A-Za-z0-9_]+", k) or k == "name" or k in known:
                messagebox.showerror("Outros campos", f"Linha {ln}: campo inválido ou repetido: {k}", parent=self)
                return False
            attrs.append([k, v])
        talents = []
        for ln, line in enumerate(self.tal.get("1.0", "end").split("\n"), 1):
            parts = line.replace("=", " ").split()
            if not parts:
                continue
            if len(parts) > 2 or (len(parts) == 2 and not parts[1].isdigit()):
                messagebox.showerror("Talentos", f"Linha {ln}: use  nome nível   (ex.: monst_dmg_high 3)", parent=self)
                return False
            talents.append(xmlb.Node("talent", [["level", parts[1] if len(parts) == 2 else "1"], ["name", parts[0]]]))
        if not s.get("name"):
            return False
        s.attrs[:] = sorted(attrs, key=lambda a: a[0].lower())
        pos = next((i for i, c in enumerate(s.children) if c.name == "talent"), len(s.children))
        rest = [c for c in s.children if c.name != "talent"]
        s.children[:] = rest[:pos] + talents + rest[pos:]
        return True

    def villain_talents(self):
        if self.current is None:
            return
        have = {l.split()[0].lower() for l in self.tal.get("1.0", "end").split("\n") if l.split()}
        add = [f"{n} {lv}" for n, lv in self.VILLAIN_TALENTS if n not in have]
        if add:
            cur = self.tal.get("1.0", "end").strip()
            self.tal.delete("1.0", "end")
            self.tal.insert("1.0", (cur + "\n" if cur else "") + "\n".join(add))

    # ---- ações ---------------------------------------------------------------------
    def ask_name(self, title: str, initial: str) -> str | None:
        name = simpledialog.askstring(title, "Nome interno do NPC (único, sem espaços; não pode ser igual ao de um herói):",
                                      initialvalue=initial, parent=self)
        if not name:
            return None
        name = name.strip()
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{1,31}", name):
            messagebox.showerror(title, "Use letras, números e _ (começando por letra).", parent=self)
            return None
        low = name.lower()
        if any(s.get("name").lower() == low for s in self.npcs()) or any(c.name.lower() == low for c in self.proj.characters):
            messagebox.showerror(title, f"Já existe um NPC ou herói chamado '{name}'.", parent=self)
            return None
        return name

    def duplicate(self, new_name: str | None = None):
        s = self.current
        if s is None:
            return self.app.status("Selecione o NPC a duplicar")
        name = new_name or self.ask_name("Duplicar NPC", s.get("name") + "_2")
        if not name:
            return
        c = s.clone()
        c.set("name", name)
        self.root.children.insert(self.root.children.index(s) + 1, c)
        self.changed(name)
        self.app.status(f"{name} criado como cópia de {s.get('name')} (mesma skin e mesmo powerstyle); ajuste e salve")

    def new_from_hero(self, hero: pj.Character | None = None, name: str | None = None):
        if hero is None:
            heroes = self.proj.characters
            d = tk.Toplevel(self)
            d.title("Novo NPC a partir de herói")
            d.configure(bg=PANEL)
            fit(d, 460, 480)
            d.transient(self.app)
            lb = tk.Listbox(d, bg=BG, fg=FG, selectbackground=SEL, font=(th.UI[0], 10), borderwidth=0, highlightthickness=0, activestyle="none")
            lb.pack(fill="both", expand=True, padx=12, pady=12)
            for c in heroes:
                lb.insert("end", f"{c.display}   ({c.name})")
            res = {}
            b = ttk.Frame(d, padding=12)
            b.pack(fill="x")
            th.Button(b, text="Cancelar", command=d.destroy).pack(side="right")
            th.Button(b, text="Escolher", style="Accent.TButton", command=lambda: (res.update(i=lb.curselection()), d.destroy())).pack(side="right", padx=8)
            lb.bind("<Double-1>", lambda e: (res.update(i=lb.curselection()), d.destroy()))
            d.grab_set()
            self.wait_window(d)
            if not res.get("i"):
                return
            hero = heroes[res["i"][0]]
        name = name or self.ask_name("Novo NPC", hero.name + "_npc")
        if not name or not hero.skins:
            return
        skin = hero.skins[0][0]
        ps = f"ps_{name.lower()}"
        st = xmlb.Node("stats", sorted([["name", name], ["charactername", hero.display], ["skin", skin], ["characteranims", hero.anims],
                                        ["powerstyle", ps], ["sounddir", hero.sounddir], ["team", "enemy"], ["level", "10"],
                                        ["body", "40"], ["mind", "40"], ["strength", "40"], ["specific_health", "800"],
                                        ["npchealthscale", "2"], ["npcdamagescale", "0.7"], ["combolevel", "basic"], ["dangerrating", "50"],
                                        ["spawnorbs", "3"]],
                                       key=lambda a: a[0]))
        st.children = [xmlb.Node("talent", [["level", lv], ["name", n]]) for n, lv in self.VILLAIN_TALENTS]
        self.root.children.append(st)
        root = self.proj.root
        ps_path = os.path.join(root, "data", "powerstyles", ps + ".xmlb")
        files = []
        if not self.proj.resolve(f"data/powerstyles/{ps}"):
            files.append((ps_path, xmlb.Node("PowerStyle")))

        # NPC tem um set de animação só; o de herói guarda os golpes em <anims>_4_combat (os NPCs "Simple" do jogo
        # carregam os dois). fightstyle_villain = talento padrão de vilão: precisa das animações e do fightstyle dele.
        combat = f"{hero.anims}_4_combat"
        has_combat = os.path.isfile(os.path.join(self.proj.root, "actors", combat + ".igb"))

        def pk(with_ps: bool) -> xmlb.Node:
            r = xmlb.Node("packagedef")
            r.children = [xmlb.Node("actorskin", [["filename", skin]]),
                          xmlb.Node("actoranimdb", [["filename", "fightstyle_villain"]])]
            if has_combat:
                r.children.append(xmlb.Node("actoranimdb", [["filename", combat]]))
            r.children += [xmlb.Node("actoranimdb", [["filename", hero.anims]]),
                           xmlb.Node("model", [["filename", f"HUD/hud_head_{skin}"]])]
            if with_ps:
                r.children.append(xmlb.Node("fightstyle", [["filename", f"data/powerstyles/{ps}"]]))
            r.children.append(xmlb.Node("fightstyle", [["filename", "data/fightstyles/fightstyle_villain"]]))
            return r

        for suffix, with_ps in (("", True), ("_nc", False)):
            p = os.path.join(root, "packages", "generated", "characters", f"{name.lower()}_{skin}{suffix}.pkgb")
            if not os.path.exists(p):
                files.append((p, pk(with_ps)))
        self.pending += files
        self.changed(name)
        self.app.status(f"NPC {name} criado a partir de {hero.display}. Ao salvar, também serão criados: "
                        + ", ".join(os.path.basename(p) for p, _ in files))

    def remove(self):
        s = self.current
        if s is None:
            return
        if messagebox.askyesno("Remover NPC", f"Tirar {s.get('name')} do npcstat?\n\nSe algum mapa ou missão usa esse NPC, o jogo pode travar ao carregá-lo.", parent=self):
            self.root.children.remove(s)
            self.current = None
            self.changed()
            self.show()

    def open_text(self):
        sel = self.tv.selection()
        self.app.open_file(self.path, r"^\s*name\s*=\s*" + re.escape(sel[0]) + r"\s*;" if sel else None)

    def convert(self):
        if self.dirty:
            if not messagebox.askyesno("Converter poder", "O npcstat tem alterações não salvas. Salvar agora e abrir o conversor?", parent=self) or not self.save():
                return
        d = self.app.npc_power()
        sel = self.tv.selection()
        if sel:
            i = next((i for i, n in enumerate(d.npcs) if n.name == sel[0]), -1)
            if i >= 0:
                d.dst_cb.current(i)
                d.dst_changed()
            else:
                show_plan(d.out, f"NÃO dá para converter para {sel[0]}: ele não tem powerstyle (ou o arquivo não existe).")

    def save(self, select: str | None = None) -> bool:
        """Grava e compila o npcstat. O que estiver digitado no formulário entra junto. Depois relê o arquivo do disco
        e confere que o que foi gravado é o que está na tela."""
        if not self.path:
            return False
        if self.current is not None and self.form_changed():
            if not self._form_to_node(self.current):
                return False
            self.dirty = True
        if dirty_tabs(self.app, [self.path]):
            messagebox.showwarning("Salve antes", "O npcstat está aberto no editor de texto com alterações não salvas.", parent=self)
            return False
        names = [s.get("name").lower() for s in self.npcs()]
        on_disk = [x.get("name", "").lower() for x in self.proj.load(self.path).children if x.get("name")]
        new_dup = sorted({n for n in names if names.count(n) > max(1, on_disk.count(n))})
        if new_dup:
            messagebox.showerror("NPCStat", "Nomes internos repetidos: " + ", ".join(new_dup), parent=self)
            return False
        keep = select or (self.tv.selection()[0] if self.tv.selection() else (self.current.get("name") if self.current is not None else None))
        try:
            for p, node in self.pending:
                if not os.path.exists(p):
                    self.proj.save(p, node)
            self.proj.save(self.path, self.root)
        except Exception as e:
            messagebox.showerror("NPCStat", f"Não foi possível gravar {self.proj.rel(self.path)}:\n\n{e}", parent=self)
            return False
        self.proj._cache.pop(self.path, None)
        back = xmlb.load_file(self.path)
        if not back.same_as(self.root):
            messagebox.showerror("NPCStat", "O arquivo gravado não confere com o que está na tela. Verifique a pasta de backups.", parent=self)
            return False
        self.proj._npcs = None
        n_new = len(self.pending)
        reload_tabs(self.app, [self.path])
        self.load()
        if keep:
            self.fill(keep)
        self.show()
        if hasattr(self.app, "fill_npcs"):
            self.app.fill_npcs()
        self.app.status(f"npcstat salvo e compilado: {self.proj.rel(self.path)} (o anterior foi para os backups)"
                        + (f"; {n_new} arquivo(s) novo(s) criados" if n_new else ""))
        return True


# ============================================================ poder de herói -> NPC
class NpcPowerDialog(tk.Toplevel):
    MOVES = ("power_attack", "power_smash", "power_boost", "power_xtreme")

    def __init__(self, app, src=None, talent=None):
        super().__init__(app)
        self.app = app
        self.title("Converter poder de herói para NPC")
        self.configure(bg=PANEL)
        fit(self, 1120, 860)
        th.dialog_header(self, "Converter poder de herói para NPC", "robot", th.ERR_SOFT)
        self.transient(app)
        self.chars = app.all_characters()
        self.npcs = app.proj.npcs(combat_only=True)
        self.info = self.plan = None
        self.powers = []
        self._done = ""
        f = ttk.Frame(self, padding=12)
        f.pack(fill="x")
        f.columnconfigure(1, weight=1)
        f.columnconfigure(3, weight=1)
        ttk.Label(f, text="Herói:").grid(row=0, column=0, sticky="w")
        self.src_cb = SearchCombo(f, values=[
            f"{c.display}   ({c.name})" + ("" if c.proj is app.proj else f"      [{c.proj.label}]") for c in self.chars])
        self.src_cb.grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Label(f, text="NPC:").grid(row=0, column=2, sticky="w")
        self.dst_cb = SearchCombo(f, values=[f"{c.display}   ({c.name})   {c.powerstyle}" for c in self.npcs])
        self.dst_cb.grid(row=0, column=3, sticky="ew", padx=8)
        ttk.Label(f, text="Poder:").grid(row=1, column=0, sticky="w", pady=8)
        self.pow_cb = SearchCombo(f)
        self.pow_cb.grid(row=1, column=1, sticky="ew", padx=8)
        self.npc_info = ttk.Label(f, style="Dim.TLabel", wraplength=480, justify="left")
        self.npc_info.grid(row=1, column=2, columnspan=2, sticky="w", padx=8)
        self.desc = ttk.Label(f, style="Dim.TLabel", wraplength=1080, justify="left")
        self.desc.grid(row=2, column=0, columnspan=4, sticky="w")
        o = ttk.Frame(f)
        o.grid(row=3, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self.move_var = tk.StringVar(value="power_attack")
        self.dmg_var = tk.StringVar(value="high")
        self.level_var = tk.StringVar(value="8")
        self.reuse_var = tk.StringVar(value="6")
        self.replace_var = tk.BooleanVar(value=True)
        self.anim_var = tk.BooleanVar(value=app.anim_tools.available)
        self.snd_var = tk.BooleanVar(value=True)
        ttk.Label(o, text="Entra no NPC como").grid(row=0, column=0, sticky="w")
        self.move_cb = ttk.Combobox(o, textvariable=self.move_var, values=self.MOVES, width=18)
        self.move_cb.grid(row=0, column=1, padx=6)
        th.Check(o, text="substituir o move de mesmo nome do NPC", variable=self.replace_var, command=self.preview).grid(row=0, column=2, columnspan=3, sticky="w")
        ttk.Label(o, text="Dano").grid(row=1, column=0, sticky="w", pady=6)
        df = ttk.Frame(o)
        df.grid(row=1, column=1, columnspan=2, sticky="w")
        th.Radio(df, text="alto (%mdmg_high)", value="high", variable=self.dmg_var, command=self.preview).pack(side="left", padx=6)
        th.Radio(df, text="baixo (%mdmg_low)", value="low", variable=self.dmg_var, command=self.preview).pack(side="left")
        ttk.Label(o, text="Recarga da IA (aireusetime, s)").grid(row=1, column=3, sticky="e", padx=(20, 0))
        ttk.Entry(o, textvariable=self.reuse_var, width=6).grid(row=1, column=4, padx=6)
        ttk.Label(o, text="Outros valores (duração, alcance...) no nível").grid(row=2, column=0, columnspan=2, sticky="w")
        ttk.Combobox(o, textvariable=self.level_var, values=[str(i) for i in range(1, 16)], width=4, state="readonly").grid(row=2, column=2, sticky="w")
        ttk.Label(o, text="do talento do herói", style="Dim.TLabel").grid(row=2, column=3, sticky="w")
        th.Check(o, text="Importar as animações para o set do NPC", variable=self.anim_var, command=self.preview).grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        th.Check(o, text="Copiar os sons para o banco do NPC (se ele tiver banco próprio)", variable=self.snd_var,
                        command=self.preview).grid(row=3, column=3, columnspan=3, sticky="w", pady=(6, 0))
        self.out = _text(self)
        self.out.pack(fill="both", expand=True, padx=12, pady=(8, 0))
        b = ttk.Frame(self, padding=12)
        b.pack(fill="x", side="bottom", before=self.out)
        th.Button(b, text="Atualizar prévia", command=self.preview).pack(side="left")
        th.Button(b, text="Fechar", command=self.destroy).pack(side="right")
        self.apply_btn = th.Button(b, text="Converter e compilar", style="Accent.TButton", command=self.apply)
        self.apply_btn.pack(side="right", padx=8)
        self.after_idle(lambda: self.apply_btn.explain_with(getattr(self, "out", None)))
        self._job = None
        self.src_cb.bind("<<ComboboxSelected>>", lambda e: self.src_changed())
        self.pow_cb.bind("<<ComboboxSelected>>", lambda e: self.power_changed())
        self.dst_cb.bind("<<ComboboxSelected>>", lambda e: self.dst_changed())
        self.move_cb.bind("<<ComboboxSelected>>", lambda e: self.preview())
        for v in (self.move_var, self.reuse_var, self.level_var):
            v.trace_add("write", lambda *a: self._schedule())
        if not self.npcs:
            show_plan(self.out, "NÃO achei NPCs com powerstyle em data/npcstat desta pasta.")
        if char_index(self.chars, src) >= 0:
            self.src_cb.current(char_index(self.chars, src))
            self.src_changed(talent)
        else:
            self.preview()

    def _schedule(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(400, self.preview)

    def src_changed(self, talent=None):
        c = self.chars[self.src_cb.current()]
        self.powers = c.powers()
        self.pow_cb.configure(values=[f"{dn or tn}   [{tn} / {mv}]" for tn, dn, mv in self.powers])
        self.pow_cb.set("")
        if self.powers:
            self.pow_cb.current(next((i for i, p in enumerate(self.powers) if talent and p[0].lower() == talent.lower()), 0))
        self.power_changed()

    def power_changed(self):
        self.info = None
        i = self.pow_cb.current()
        if self.src_cb.current() >= 0 and i >= 0:
            c = self.chars[self.src_cb.current()]
            try:
                self.info = transfer.PowerInfo(c.proj, c, self.powers[i][0])
                t = self.info.talent
                self.desc.configure(text=f"{t.get('descname', '')}  [{t.get('descshort', '-')}]   {t.get('description', '')}"
                                    f"      moves: {', '.join(n for n, own in self.info.move_names() if own)}")
            except Exception as e:
                self.desc.configure(text=str(e))
        self.preview()

    def dst_changed(self):
        i = self.dst_cb.current()
        if i >= 0:
            n = self.npcs[i]
            moves, tal = [], [f"{t.get('name')} {t.get('level', '')}" for t in n.stats.children if t.name == "talent"]
            if n.powerstyle_path:
                try:
                    moves = [m.get("name") for m in n.proj.load(n.powerstyle_path).children if m.name == "FightMove" and m.get("name")]
                except Exception:
                    pass
            self.move_cb.configure(values=list(dict.fromkeys(list(self.MOVES) + [m for m in moves if m.lower().startswith("power")])))
            self.npc_info.configure(text=("moves atuais: " + ", ".join(moves[:14]) if moves else "powerstyle não encontrado nesta pasta")
                                    + "\ntalentos: " + ", ".join(tal) + f"   |   dano x{n.stats.get('npcdamagescale', '1')}   som: {n.sounddir or '-'}")
        self.preview()

    def preview(self):
        self._job = None
        self.plan = None
        self.apply_btn.state(["disabled"])
        if self.info is None or self.dst_cb.current() < 0:
            return show_plan(self.out, "Escolha o herói, o poder e o NPC que vai receber.")
        dst = self.npcs[self.dst_cb.current()]
        if not dst.powerstyle_path:
            return show_plan(self.out, f"NÃO achei o powerstyle {dst.powerstyle} do NPC em data/powerstyles.")
        try:
            reuse = self.reuse_var.get().strip()
            if reuse and not re.fullmatch(r"\d+(\.\d+)?", reuse):
                return show_plan(self.out, "NÃO é um número: recarga da IA.")
            self.configure(cursor="watch")
            self.update_idletasks()
            self.plan = transfer.build_plan(dst.proj, self.info, dst, "", "", None, True, independent=True,
                                            anim_tools=self.app.anim_tools if self.anim_var.get() else None,
                                            replace_moves=self.replace_var.get(), copy_sounds=self.snd_var.get(),
                                            npc={"move": self.move_var.get(), "damage": self.dmg_var.get(), "level": self.level_var.get(),
                                                 "aireusetime": reuse, "stats": dst.stats})
        except Exception as e:
            return show_plan(self.out, f"NÃO foi possível montar o plano: {e}")
        finally:
            self.configure(cursor="")
        done, self._done = self._done, ""
        show_plan(self.out, (done + "\n\nPRÓXIMA CONVERSÃO (com a seleção atual):\n\n" if done else "") + self.plan.describe(dst.proj))
        if not self.plan.errors:
            self.apply_btn.state(["!disabled"])

    def apply(self):
        if not self.plan or self.plan.errors:
            return
        bad = dirty_tabs(self.app, [c.path for c in self.plan.changes])
        if bad:
            return messagebox.showwarning("Salve antes", "Arquivos abertos com alterações não salvas:\n\n"
                                          + "\n".join(os.path.basename(t.path) for t in bad), parent=self)
        if not messagebox.askyesno("Converter", f"Gravar e compilar {len(self.plan.changes)} arquivo(s)?\nOs originais ficam nos backups.", parent=self):
            return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            written = transfer.apply_plan(self.plan.proj, self.plan)
        except Exception as e:
            self.configure(cursor="")
            return messagebox.showerror("Nada foi alterado" if isinstance(e, anims.AnimError) else "Erro", str(e), parent=self)
        self.configure(cursor="")
        reload_tabs(self.app, written)
        dst = self.npcs[self.dst_cb.current()]
        self.app.status(f"Poder convertido para o NPC {dst.display}: {len(written)} arquivo(s) gravados")
        self._done = f"FEITO: {self.info.talent_name} -> NPC {dst.display} como {self.move_var.get()}   ({len(written)} arquivo(s), originais nos backups)"
        self.dst_changed()
        self.lift()


# ============================================================ organizar poderes
class OrganizeDialog(tk.Toplevel):
    """Escolhe a ordem dos poderes/boosts/xtreme e aplica a tabela padrão de requisitos e tiers."""

    def __init__(self, app, char: pj.Character):
        super().__init__(app)
        self.app, self.char = app, char
        self.title(f"Organizar poderes de {char.display}")
        self.configure(bg=PANEL)
        fit(self, 1080, 760)
        th.dialog_header(self, f"Organizar poderes de {char.display}", "list", th.SYN_KEY)
        self.transient(app)
        self.rows = [[n, d, k, lv] for n, d, k, lv in ops.power_talents(char)]  # [talento, nome, tipo, nível atual]
        self.plan = None
        ttk.Label(self, style="Dim.TLabel", wraplength=1040, justify="left", padding=(12, 10, 12, 0), text=(
            "A ordem da lista define o número de cada poder (1º Poder, 2º Poder... 1º Boost...). Use Subir/Descer e, se preciso, troque o tipo. "
            "Ao aplicar, o requisito de nível (%..._req) e os tiers de cada talento são reescritos pela tabela padrão dos mods.")).pack(anchor="w")
        b = ttk.Frame(self, padding=12)
        b.pack(fill="x", side="bottom")
        mid = ttk.Panedwindow(self, orient="horizontal")
        mid.pack(fill="both", expand=True, padx=12, pady=8)
        lf = ttk.Frame(mid)
        cols = ("slot", "nome", "talento", "antes", "depois")
        self.tv = ttk.Treeview(lf, columns=cols, show="headings", selectmode="browse", height=12)
        for c, title, w in zip(cols, ("Fica como", "Poder", "Talento", "Nível hoje", "Nível novo"), (90, 190, 130, 70, 70)):
            self.tv.heading(c, text=title)
            self.tv.column(c, width=w, stretch=c == "nome")
        self.tv.pack(fill="both", expand=True)
        bf = ttk.Frame(lf)
        bf.pack(fill="x", pady=6)
        th.Button(bf, text="Subir", command=lambda: self.move(-1)).pack(side="left")
        th.Button(bf, text="Descer", command=lambda: self.move(1)).pack(side="left", padx=6)
        for kind in ("power", "boost", "xtreme"):
            th.Button(bf, text=f"É {ops.KIND_LABEL[kind]}", command=lambda k=kind: self.set_kind(k)).pack(side="left", padx=(0, 6))
        self.rescale = tk.BooleanVar(value=True)
        self.reorder = tk.BooleanVar(value=True)
        th.Check(lf, text="Reescalar dano/custo quando o número de níveis do poder mudar", variable=self.rescale, command=self.preview).pack(anchor="w")
        th.Check(lf, text="Reordenar os talentos no arquivo nessa ordem", variable=self.reorder, command=self.preview).pack(anchor="w")
        mid.add(lf, weight=2)
        self.out = _text(mid)
        mid.add(self.out, weight=3)
        th.Button(b, text="Fechar", command=self.destroy).pack(side="right")
        self.apply_btn = th.Button(b, text="Aplicar e compilar", style="Accent.TButton", command=self.apply)
        self.apply_btn.pack(side="right", padx=8)
        self.after_idle(lambda: self.apply_btn.explain_with(getattr(self, "out", None)))
        self.fill()

    def order(self):
        return [(r[0], r[2]) for r in self.rows]

    def fill(self, select: int | None = None):
        self.tv.delete(*self.tv.get_children())
        try:
            _, slots = ops.slot_tables(self.order())
        except ValueError:
            slots = {}
        for i, (name, desc, kind, lv) in enumerate(self.rows):
            s = slots.get(name.lower())
            self.tv.insert("", "end", iid=str(i), values=(s[2] if s else ops.KIND_LABEL[kind] + " ?", desc or name, name, lv, s[0][0][1] if s else "-"))
        if select is not None and self.rows:
            self.tv.selection_set(str(max(0, min(select, len(self.rows) - 1))))
        self.preview()

    def sel(self) -> int | None:
        s = self.tv.selection()
        return int(s[0]) if s else None

    def move(self, d: int):
        i = self.sel()
        if i is None or not 0 <= i + d < len(self.rows):
            return
        self.rows[i], self.rows[i + d] = self.rows[i + d], self.rows[i]
        self.fill(i + d)

    def set_kind(self, kind: str):
        i = self.sel()
        if i is not None:
            self.rows[i][2] = kind
            self.fill(i)

    def preview(self):
        self.plan = None
        self.apply_btn.state(["disabled"])
        if not self.rows:
            return show_plan(self.out, "Este personagem não tem talentos com poder.")
        try:
            self.plan = ops.organize_plan(self.char, self.order(), self.rescale.get(), self.reorder.get())
        except Exception as e:
            return show_plan(self.out, f"NÃO foi possível montar o plano: {e}")
        show_plan(self.out, self.plan.describe(self.char.proj))
        if not self.plan.errors:
            self.apply_btn.state(["!disabled"])

    def apply(self):
        if not self.plan or self.plan.errors:
            return
        if dirty_tabs(self.app, [self.char.talents_path]):
            return messagebox.showwarning("Salve antes", "O arquivo de talentos está aberto com alterações não salvas.", parent=self)
        if not messagebox.askyesno("Organizar poderes", "Reescrever requisitos e tiers no arquivo de talentos?\nO original fica nos backups.", parent=self):
            return
        written = transfer.apply_plan(self.char.proj, self.plan)
        self.char.proj._vars = None
        reload_tabs(self.app, written)
        self.app.fill_characters()
        self.app.status(f"Poderes de {self.char.display} organizados: requisitos e tiers reescritos (com backup)")
        self.rows = [[n, d, k, lv] for (n, d, _k, lv), (_, _, k, _) in zip(ops.power_talents(self.char), self.rows)]
        self.fill()
        show_plan(self.out, "FEITO: requisitos e tiers gravados em " + self.char.proj.rel(self.char.talents_path) + "\n\n" + self.out.get("1.0", "end"))


# ============================================================ copiar efeitos e models
class ResourceCopyDialog(tk.Toplevel):
    """Escolhe efeitos e models de um personagem e copia para outro (mesma pasta de jogo ou outra)."""

    def __init__(self, app, src=None, dst=None, preselect=()):
        super().__init__(app)
        self.app = app
        self.title("Copiar efeitos e models")
        self.configure(bg=PANEL)
        fit(self, 1240, 820)
        th.dialog_header(self, "Copiar efeitos e models", "package", th.SYN_PATH)
        self.transient(app)
        self.chars = app.all_characters() + app.proj.npcs()
        labels = [f"{c.display}   ({c.name})" + ("      [NPC]" if c.is_npc else "" if c.proj is app.proj else f"      [{c.proj.label}]")
                  for c in self.chars]
        self.plan = None
        self._pre = {x.lower() for x in preselect}
        self._done = ""
        b = ttk.Frame(self, padding=12)
        b.pack(fill="x", side="bottom")
        top = ttk.Frame(self, padding=(12, 12, 12, 4))
        top.pack(fill="x")
        top.columnconfigure(1, weight=1)
        top.columnconfigure(3, weight=1)
        ttk.Label(top, text="De:").grid(row=0, column=0, sticky="w")
        self.src_cb = SearchCombo(top, values=labels)
        self.src_cb.grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Label(top, text="Para:").grid(row=0, column=2, sticky="w")
        self.dst_cb = SearchCombo(top, values=labels)
        self.dst_cb.grid(row=0, column=3, sticky="ew", padx=8)
        of = ttk.Frame(top)
        of.grid(row=1, column=0, columnspan=4, sticky="w", pady=(8, 0))
        self.rename_var = tk.BooleanVar(value=False)
        self.pkg_var = tk.BooleanVar(value=True)
        self.unused_var = tk.BooleanVar(value=False)
        th.Check(of, text="Copiar models com o prefixo do destino (cópia própria; sem isso, na mesma pasta de jogo o destino usa o mesmo arquivo)",
                        variable=self.rename_var, command=self.preview).pack(anchor="w")
        th.Check(of, text="Acrescentar aos pacotes do destino (para o jogo pré-carregar)", variable=self.pkg_var,
                        command=self.preview).pack(anchor="w")
        th.Check(of, text="Mostrar também os efeitos da pasta que nada usa (aparecem em vermelho como 'Não usado')", variable=self.unused_var,
                        command=self.fill).pack(anchor="w")
        self.by_power_var = tk.BooleanVar(value=True)
        th.Check(of, text="Separar os efeitos por poder (um efeito usado por dois poderes aparece nos dois)",
                        variable=self.by_power_var, command=self.fill).pack(anchor="w")
        mid = ttk.Panedwindow(self, orient="horizontal")
        mid.pack(fill="both", expand=True, padx=12, pady=6)
        lf = ttk.Frame(mid)
        ttk.Label(lf, text="Selecione (Ctrl/Shift+clique para vários; duplo clique abre o efeito)", style="Dim.TLabel").pack(anchor="w")
        self.tv = ttk.Treeview(lf, columns=("info",), show="tree headings", selectmode="extended")
        self.tv.heading("#0", text="Efeito / model")
        self.tv.heading("info", text="Uso")
        self.tv.column("#0", width=th.px(380))
        self.tv.column("info", width=300)
        self.tv.tag_configure("missing", foreground=ERR_SOFT)
        self.tv.tag_configure("unused", foreground=ERR)
        self.tv.pack(fill="both", expand=True, pady=4)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self._schedule())
        self.tv.bind("<Double-1>", self._open)
        mid.add(lf, weight=2)
        self.out = _text(mid)
        mid.add(self.out, weight=3)
        th.Button(b, text="Fechar", command=self.destroy).pack(side="right")
        self.apply_btn = th.Button(b, text="Copiar e compilar", style="Accent.TButton", command=self.apply)
        self.apply_btn.pack(side="right", padx=8)
        self.after_idle(lambda: self.apply_btn.explain_with(getattr(self, "out", None)))
        self._job = None
        self.items: dict[str, tuple[str, str]] = {}  # iid -> ("fx" | "model", referência)
        self.src_cb.bind("<<ComboboxSelected>>", lambda e: self.fill())
        self.dst_cb.bind("<<ComboboxSelected>>", lambda e: self.preview())
        for cb, ch in ((self.src_cb, src), (self.dst_cb, dst)):
            i = char_index(self.chars, ch)
            if i >= 0:
                cb.current(i)
        self.fill()

    def _char(self, cb):
        i = cb.current()
        return self.chars[i] if i >= 0 else None

    def _schedule(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(250, self.preview)

    def fill(self):
        self.tv.delete(*self.tv.get_children())
        self.items = {}
        c = self._char(self.src_cb)
        if c is None:
            return self.preview()
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            fx = [x for x in ops.effects_with_usage(c) if x[2] or self.unused_var.get()]
            md = ops.char_models(c)
        finally:
            self.configure(cursor="")
        gf = self.tv.insert("", "end", text=f"Efeitos ({len(fx)})", open=True)
        gm = self.tv.insert("", "end", text=f"Models ({len(md)})", open=True)
        pre = []
        groups = self._power_groups(c, fx) if self.by_power_var.get() else [(None, fx)]
        for title, lst in groups:
            parent = gf if title is None else self.tv.insert(gf, "end", text=f"{title}  ({len(lst)})", open=True,
                                                               tags=("group",))
            for ref, p, used in lst:
                iid = self.tv.insert(parent, "end", text=ref, values=(", ".join(used) if used else "Não usado",),
                                     tags=("missing",) if not p else () if used else ("unused",))
                self.items[iid] = ("fx", ref)
                if ref.lower() in self._pre:
                    pre.append(iid)
        for ref, p, where in md:
            iid = self.tv.insert(gm, "end", text=ref, values=(where if p else "não existe na pasta",), tags=() if p else ("missing",))
            self.items[iid] = ("model", ref)
            if ref.lower() in self._pre:
                pre.append(iid)
        self._pre = set()
        if pre:
            self.tv.selection_set(pre)
            self.tv.see(pre[0])
        self.preview()

    @staticmethod
    def _power_groups(c, fx):
        """[(título do grupo, efeitos)]: um grupo por poder, na ordem dos talentos, e o resto no fim."""
        try:
            import power_fx
            powers = power_fx.char_powers(c)
        except Exception:
            powers = []
        if not powers:
            return [(None, fx)]
        norm = lambda r: r.replace("\\", "/").lower()
        by_ref = {norm(x[0]): x for x in fx}
        out, seen = [], set()
        for p in powers:
            lst = [by_ref[norm(r)] for r in p.effects if norm(r) in by_ref]
            if lst:
                out.append((f"Poder: {p.display}", lst))
                seen |= {norm(x[0]) for x in lst}
        rest = [x for x in fx if norm(x[0]) not in seen]
        if rest:
            out.append(("Fora dos poderes (ataques, agarrões, eventos comuns)", rest))
        return out

    def _open(self, e):
        iid = self.tv.identify_row(e.y)
        it = self.items.get(iid)
        c = self._char(self.src_cb)
        if it and c is not None:
            if it[0] == "fx":
                p = c.proj.effect_path(it[1])
                if p:
                    self.app.open_file(p)
            else:
                p = ops._model_path(c.proj, it[1])
                if p:
                    os.startfile(os.path.dirname(p))

    def picked(self):
        fx, md = [], []
        for iid in self.tv.selection():
            it = self.items.get(iid)
            if it is None and self.tv.tag_has("group", iid):  # grupo de um poder: vale por todos os efeitos dele
                fx += [self.items[k][1] for k in self.tv.get_children(iid) if k in self.items and self.items[k][1] not in fx]
            elif it is not None and it[1] not in (fx if it[0] == "fx" else md):  # o mesmo efeito pode estar em dois poderes
                (fx if it[0] == "fx" else md).append(it[1])
        return fx, md

    def preview(self):
        self._job = None
        self.plan = None
        self.apply_btn.state(["disabled"])
        src, dst = self._char(self.src_cb), self._char(self.dst_cb)
        fx, md = self.picked()
        if not src or not dst:
            return show_plan(self.out, "Escolha o personagem de origem e o de destino.")
        if src is dst:
            return show_plan(self.out, "NÃO dá: origem e destino são o mesmo personagem.")
        if not fx and not md:
            return show_plan(self.out, (self._done + "\n\n" if self._done else "") + "Selecione efeitos e/ou models na lista.")
        try:
            self.plan = ops.copy_resources_plan(src, dst, fx, md, self.rename_var.get(), self.pkg_var.get())
        except Exception as e:
            return show_plan(self.out, f"NÃO foi possível montar o plano: {e}")
        done, self._done = self._done, ""
        show_plan(self.out, (done + "\n\nPRÓXIMA CÓPIA:\n\n" if done else "") + self.plan.describe(dst.proj))
        if not self.plan.errors and (self.plan.copies or self.plan.changes):
            self.apply_btn.state(["!disabled"])

    def apply(self):
        if not self.plan or self.plan.errors:
            return
        bad = dirty_tabs(self.app, [c.path for c in self.plan.changes] + [d for _, d in self.plan.copies])
        if bad:
            return messagebox.showwarning("Salve antes", "Arquivos abertos com alterações não salvas:\n\n"
                                          + "\n".join(os.path.basename(t.path) for t in bad), parent=self)
        written = transfer.apply_plan(self.plan.proj, self.plan)
        reload_tabs(self.app, written)
        dst = self._char(self.dst_cb)
        self.app.status(f"Copiados para {dst.display}: {len(self.plan.copies)} arquivo(s), {len(self.plan.changes)} pacote(s) atualizados")
        self._done = "FEITO: " + "; ".join(l for l in self.plan.info if l.startswith(("efeitos para", "models para"))) \
                     + f"   ({len(written)} arquivo(s) gravados, com backup)"
        self.tv.selection_set(())
        self.preview()


# ================================================================ clonar personagem
class CloneDialog(tk.Toplevel):
    def __init__(self, app, src=None):
        super().__init__(app)
        self.app = app
        self.title("Clonar personagem / criar novo mod")
        self.configure(bg=PANEL)
        fit(self, 1040, 780)
        th.dialog_header(self, "Clonar personagem / criar novo mod", "copy", th.ACCENT)
        self.transient(app)
        self.chars = app.all_characters()
        self.plan = None
        f = ttk.Frame(self, padding=12)
        f.pack(fill="x")
        f.columnconfigure(1, weight=1)
        ttk.Label(f, text="Clonar de:").grid(row=0, column=0, sticky="w")
        self.src_cb = SearchCombo(f, values=[
            f"{c.display}   ({c.name})" + ("" if c.proj is app.proj else f"      [{c.proj.label}]") for c in self.chars])
        self.src_cb.grid(row=0, column=1, columnspan=3, sticky="ew", padx=8, pady=3)
        self.vars = {}
        rows = (("display", "Nome exibido:", "Como aparece no jogo (ex.: Sinestro)"),
                ("name", "Nome interno:", "Vira data/talents/<nome>, ps_<nome>, ents_<nome>, effects/char/<nome>, pacotes <nome>_<skin>"),
                ("prefix", "Prefixo dos talentos:", "O que identifica os poderes: <prefixo>_p1, <prefixo>_p1_dmg..."),
                ("num", "Número do personagem:", "Começo do número das skins e do set de animações"),
                ("bank", "Banco de som:", "No máximo 6 caracteres; o arquivo fica <banco>_m.zsm e <banco>_v.zss"))
        for i, (key, label, hint) in enumerate(rows, 1):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w")
            v = tk.StringVar()
            self.vars[key] = v
            ttk.Entry(f, textvariable=v, width=26).grid(row=i, column=1, sticky="w", padx=8, pady=3)
            ttk.Label(f, text=hint, style="Dim.TLabel").grid(row=i, column=2, sticky="w")
            v.trace_add("write", lambda *a: self._schedule())
        self.share_var = tk.BooleanVar(value=False)
        th.Check(f, text="Não criar banco de som: o clone usa o banco do personagem original (todas as falas e sons continuam tocando)",
                        variable=self.share_var, command=self.preview).grid(row=len(rows) + 3, column=0, columnspan=4, sticky="w")
        self.over_var = tk.BooleanVar(value=False)
        th.Check(f, text="Permitir sobrescrever arquivos que já existem (pede confirmação antes de gravar)",
                        variable=self.over_var, command=self.preview).grid(row=len(rows) + 1, column=0, columnspan=4, sticky="w", pady=(6, 0))
        self.used = ttk.Label(f, style="Dim.TLabel", wraplength=1000, justify="left")
        self.used.grid(row=len(rows) + 2, column=0, columnspan=4, sticky="w", pady=(6, 0))
        self.out = _text(self)
        self.out.pack(fill="both", expand=True, padx=12)
        b = ttk.Frame(self, padding=12)
        b.pack(fill="x", side="bottom", before=self.out)
        th.Button(b, text="Fechar", command=self.destroy).pack(side="right")
        self.apply_btn = th.Button(b, text="Criar personagem", style="Accent.TButton", command=self.apply)
        self.apply_btn.pack(side="right", padx=8)
        self.after_idle(lambda: self.apply_btn.explain_with(getattr(self, "out", None)))
        self._job = None
        self._loading = False
        self.src_cb.bind("<<ComboboxSelected>>", lambda e: self.src_changed())
        nums = sorted(ops.used_numbers(app.proj), key=lambda x: (len(x), x))
        self.used.configure(text="Números já usados no herostat: " + ", ".join(nums))
        if char_index(self.chars, src) >= 0:
            self.src_cb.current(char_index(self.chars, src))
            self.src_changed()
        else:
            self.preview()

    def src_changed(self):
        c = self.chars[self.src_cb.current()]
        s = ops.suggest_clone(c)
        self._loading = True
        self.vars["display"].set(c.display + " 2")
        self.vars["name"].set(s["name"] + "2")
        self.vars["prefix"].set(s["prefix"] + "2")
        used = set(ops.used_numbers(self.app.proj))
        n = 100
        while str(n) in used:
            n += 1
        self.vars["num"].set(str(n))
        self.vars["bank"].set((s["bank"][:5] or s["name"][:5]) + "2")
        self._loading = False
        self.preview()

    def _schedule(self):
        if self._loading:
            return
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(350, self.preview)

    def preview(self):
        self._job = None
        self.plan = None
        self.apply_btn.state(["disabled"])
        if self.src_cb.current() < 0:
            return show_plan(self.out, "Escolha o personagem que servirá de base.")
        v = {k: x.get() for k, x in self.vars.items()}
        try:
            self.plan = ops.clone_plan(self.chars[self.src_cb.current()], self.app.proj, v["name"], v["display"], v["prefix"],
                                       v["num"], v["bank"], self.app.created.store_dir, overwrite=self.over_var.get(),
                                       share_bank=self.share_var.get())
        except Exception as e:
            return show_plan(self.out, f"NÃO foi possível montar o plano: {e}")
        show_plan(self.out, self.plan.describe())
        if not self.plan.errors:
            self.apply_btn.state(["!disabled"])

    def apply(self):
        if not self.plan or self.plan.errors:
            return
        if self.plan.clash:
            bad = dirty_tabs(self.app, [os.path.join(self.plan.proj.root, *c.split("/")) for c in self.plan.clash])
            if bad:
                return messagebox.showwarning("Salve antes", "Arquivos que seriam sobrescritos estão abertos com alterações não salvas:\n\n"
                                              + "\n".join(os.path.basename(t.path) for t in bad), parent=self)
            shown = "\n".join(self.plan.clash[:14]) + (f"\n... e mais {len(self.plan.clash) - 14}" if len(self.plan.clash) > 14 else "")
            extra = [w for w in self.plan.warnings if "já existe" in w or "já é" in w]
            if not messagebox.askyesno("Confirmar sobrescrita", f"{len(self.plan.clash)} arquivo(s) que já existem serão SOBRESCRITOS:\n\n{shown}\n\n"
                                       + ("\n".join(extra) + "\n\n" if extra else "")
                                       + "Os arquivos atuais vão para a pasta de backups.\n\nConfirmar isso?", icon="warning", default="no", parent=self):
                return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            written = ops.clone_apply(self.plan, self.app.anim_tools)
            reload_tabs(self.app, written)
        except Exception as e:
            self.configure(cursor="")
            return messagebox.showerror("Clonar", str(e), parent=self)
        self.configure(cursor="")
        name = self.plan.stats.get("name")
        self.app.created.reload_characters()
        self.app._after_projects_changed("created")
        self.app.status(f"Personagem criado: {name}  ({len(written)} arquivos novos). Está na aba Criados; use 'Editar Herostat' para pôr no jogo.")
        show_plan(self.out, f"CRIADO: {name}   ({len(written)} arquivos novos)\n\n" + self.plan.describe()
                  + "\n\nPRÓXIMO PASSO:\n  Abra 'Editar Herostat/NPCStat > Herostat' e use 'Adicionar personagem' ou 'Substituir por' para colocá-lo no jogo.")
        self.plan = None
        self.apply_btn.state(["disabled"])
