"""Mandar a imagem do editor para o jogo (HUD do traje, tela de loading) usando o módulo galeria (com backup).

Só funciona aberto pelo MUA Studio (precisa do projeto e da lista de personagens). Sem a galeria, avisa e não faz nada.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

import theme as th


def _chars(host):
    try:
        return [c for c in host.all_characters() if getattr(c, "stats", None) is not None or hasattr(c, "name")]
    except Exception:
        return []


class Picker(tk.Toplevel):
    """Escolher personagem (com busca) e traje."""

    def __init__(self, editor, title, need_costume, on_ok):
        super().__init__(editor)
        self.withdraw()
        self.title(title)
        self.configure(bg=th.BG)
        self.transient(editor)
        self.on_ok = on_ok
        self.need_costume = need_costume
        from galeria import core
        self.core = core
        self.all = sorted(_chars(editor.host), key=lambda c: c.name.lower())
        body = tk.Frame(self, bg=th.BG)
        body.pack(fill="both", expand=True, padx=th.px(14), pady=th.px(12))
        tk.Label(body, text=title, font=th.UI_B, bg=th.BG, fg=th.STRONG).pack(anchor="w")
        self.q = tk.StringVar()
        e = ttk.Entry(body, textvariable=self.q, width=40)
        e.pack(fill="x", pady=(th.px(8), th.px(4)))
        e.focus_set()
        self.q.trace_add("write", lambda *a: self.fill())
        self.lb = tk.Listbox(body, height=14, bg=th.SURFACE, fg=th.FG, selectbackground=th.SEL, selectforeground=th.SEL_FG,
                             relief="flat", highlightthickness=0, font=th.UI_S, exportselection=False)
        self.lb.pack(fill="both", expand=True)
        self.lb.bind("<<ListboxSelect>>", lambda e: self.pick_char())
        self.cos_var = tk.StringVar()
        if need_costume:
            tk.Label(body, text="Traje", font=th.UI_S, bg=th.BG, fg=th.FG).pack(anchor="w", pady=(th.px(8), 0))
            self.cos = ttk.Combobox(body, textvariable=self.cos_var, state="readonly", width=40)
            self.cos.pack(fill="x")
        self.info = tk.Label(body, text="", font=th.UI_XS, bg=th.BG, fg=th.DIM, wraplength=th.px(360), justify="left")
        self.info.pack(anchor="w", pady=(th.px(6), 0))
        bar = tk.Frame(self, bg=th.BG)
        bar.pack(fill="x", padx=th.px(14), pady=(0, th.px(12)))
        th.Button(bar, text="Cancelar", command=self.destroy).pack(side="right")
        th.Button(bar, text="Aplicar (com backup)", style="Accent.TButton", command=self.ok).pack(side="right", padx=(0, th.px(8)))
        self.shown = []
        self.costumes = []
        self.fill()
        sel = editor.host.selected_char() if hasattr(editor.host, "selected_char") else None
        if sel is not None:
            for i, c in enumerate(self.shown):
                if c is sel or (c.name == sel.name and c.proj is sel.proj):
                    self.lb.selection_set(i)
                    self.lb.see(i)
                    self.pick_char()
                    break
        self.update_idletasks()
        self.geometry(f"+{editor.winfo_rootx() + th.px(200)}+{editor.winfo_rooty() + th.px(80)}")
        self.deiconify()
        self.grab_set()

    def fill(self):
        q = self.q.get().lower()
        self.lb.delete(0, "end")
        self.shown = [c for c in self.all if q in c.name.lower()]
        for c in self.shown:
            where = getattr(c.proj, "label", "")
            self.lb.insert("end", f"{c.name}" + (f"   ({where})" if where else ""))

    def char(self):
        s = self.lb.curselection()
        return self.shown[s[0]] if s else None

    def pick_char(self):
        c = self.char()
        if c is None or not self.need_costume:
            return
        try:
            book = self.core.book_for(c)
            s = self.core.hero(book.root(), c.name)
            self.costumes = self.core.costumes(s) if s is not None else []
        except Exception as e:  # noqa: BLE001
            self.costumes = []
            self.info.configure(text=str(e))
        self.cos.configure(values=[f"{i} · {sk} · {nm or '(sem nome)'}" for i, sk, nm in self.costumes])
        if self.costumes:
            self.cos.current(0)
            self.info.configure(text="")
        else:
            self.info.configure(text="Este personagem não tem trajes reconhecidos no herostat.")

    def ok(self):
        c = self.char()
        if c is None:
            return self.info.configure(text="Escolha um personagem.")
        cos = None
        if self.need_costume:
            i = self.cos.current()
            if i < 0:
                return self.info.configure(text="Escolha o traje.")
            cos = self.costumes[i]
        self.destroy()
        self.on_ok(c, cos)


def send(editor, what, image):
    host = editor.host
    if what == "maptex":  # textura de mapa: só precisa da pasta do jogo
        proj = getattr(host, "proj", None)
        if proj is None:
            return messagebox.showinfo("Editor de Imagem", "Isto só funciona com o editor aberto pelo MUA Studio "
                                       "(ele precisa da pasta do jogo).", parent=editor)
        import maptex
        return maptex.MapPicker(editor, proj, lambda zone: maptex.open_map_textures(
            host, zone, None, incoming=image, incoming_name=getattr(editor, "title_text", "")),
            "Usar numa textura de qual mapa?")
    if host is None or not hasattr(host, "all_characters"):
        return messagebox.showinfo("Editor de Imagem", "Isto só funciona com o editor aberto pelo MUA Studio "
                                   "(ele precisa da pasta do jogo e da lista de personagens).", parent=editor)
    try:
        from galeria import core
    except Exception as e:  # noqa: BLE001
        return messagebox.showerror("Editor de Imagem", f"O módulo galeria não está disponível: {e}", parent=editor)

    if what == "icons":
        def go(c, _cos):
            host.galeria("open_icons", c)
        return Picker(editor, "Ícones dos poderes de...", False, go)

    def apply(c, cos):
        idx, skin, nm = cos
        book = core.book_for(c)
        label = "HUD" if what == "hud" else "tela de loading"
        if not messagebox.askyesno("Editor de Imagem", f"Trocar o {label} do traje {idx} ({skin}) de {c.name} por esta imagem?\n\n"
                                   "O arquivo atual vai para os backups do MUA Studio.", parent=editor):
            return
        try:
            if what == "hud":
                dst = core.replace_hud(book, c.name, idx, image)
            else:
                dst = core.replace_loading(book, c.name, skin, image)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Editor de Imagem", str(e), parent=editor)
        try:
            host.status(f"{label} de {c.name} trocado: {dst}")
        except Exception:
            pass
        editor.status(f"{label.capitalize()} de {c.name} (traje {idx}) trocado: {dst}  ·  backup feito.")
    Picker(editor, "Usar como HUD de..." if what == "hud" else "Usar como tela de loading de...", True, apply)
