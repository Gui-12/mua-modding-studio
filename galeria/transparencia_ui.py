"""Janela "Transparência" do Visualizador de IGB (núcleo em transparencia.py)."""
from __future__ import annotations

import os
import shutil
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import theme as th

from . import core
from . import transparencia as T


def _lbl(parent, text="", kind="fg", font=None, **kw):
    color = {"fg": th.FG, "dim": th.DIM, "accent": th.ACCENT, "err": th.ERR_SOFT}.get(kind, th.FG)
    return tk.Label(parent, text=text, fg=color, bg=kw.pop("bg", th.BG), font=font or th.UI, anchor="w",
                    justify="left", **kw)


class TransparencyDialog:
    """Deixa as partes de um .igb translúcidas (modo de mistura + alpha), do jeito dos modelos do Lanterna Verde."""

    def __init__(self, viewer):
        self.v = viewer
        self.path = viewer.path
        self.data = core.read(self.path)
        self.parts = T.info(self.data)
        if not self.parts:
            messagebox.showinfo("Transparência", "Este .igb não tem partes com material (igMaterialAttr): "
                                "nada para deixar translúcido.", parent=viewer.win)
            return
        self.win = win = tk.Toplevel(viewer.win)
        win.title("Transparência - " + os.path.basename(self.path))
        win.configure(bg=th.BG)
        win.transient(viewer.win)
        win.bind("<Escape>", lambda e: win.destroy())
        _lbl(win, "TRANSPARÊNCIA", "accent", th.UI_SB).pack(fill="x", padx=12, pady=(10, 2))
        _lbl(win, "Liga a mistura com o fundo (igBlendStateAttr + igBlendFunctionAttr) e muda o alpha da cor e do "
                  "material de cada parte. A textura não muda. A prévia 3D não mostra a transparência: teste no jogo.",
             "dim", th.UI_S, wraplength=th.px(460)).pack(fill="x", padx=12)

        # partes
        _lbl(win, "Partes", font=th.UI_SB).pack(fill="x", padx=12, pady=(10, 2))
        self.tree = ttk.Treeview(win, columns=("modo", "alpha"), show="tree headings", height=min(6, len(self.parts)),
                                 selectmode="extended")
        self.tree.heading("#0", text="Parte")
        self.tree.heading("modo", text="Agora")
        self.tree.heading("alpha", text="Alpha")
        self.tree.column("#0", width=th.px(230))
        self.tree.column("modo", width=th.px(150))
        self.tree.column("alpha", width=th.px(60), anchor="e")
        self.tree.pack(fill="x", padx=12)
        self._fill()
        _lbl(win, "As selecionadas recebem a mudança (todas, de início).", "dim", th.UI_S).pack(fill="x", padx=12)

        # modo
        _lbl(win, "Modo", font=th.UI_SB).pack(fill="x", padx=12, pady=(10, 2))
        cur = self.parts[0]["mode"]
        self.mode = tk.StringVar(value=cur if cur in T.LABELS and cur != "opaco" else "normal")
        for k in ("normal", "brilho", "aditivo", "opaco"):
            th.Radio(win, text=T.LABELS[k], variable=self.mode, value=k, command=self._mode_changed).pack(
                anchor="w", padx=16, pady=1)

        # alpha
        row = tk.Frame(win, bg=th.BG)
        row.pack(fill="x", padx=12, pady=(10, 0))
        _lbl(row, "Opacidade", font=th.UI_SB).pack(side="left")
        a0 = self.parts[0]["alpha"]
        self.alpha = tk.DoubleVar(value=round((a0 if cur != "opaco" else 0.5) * 100))
        self.scale = ttk.Scale(row, from_=0, to=100, variable=self.alpha, command=lambda _v: self._alpha_lbl())
        self.scale.pack(side="left", fill="x", expand=True, padx=10)
        self.alpha_txt = _lbl(row, "", width=5)
        self.alpha_txt.pack(side="left")
        _lbl(win, "100% = cor inteira; 50% = como a bolha do Hal Jordan. No modo Brilho a espada do Alan Scott usa 100%.",
             "dim", th.UI_S, wraplength=th.px(460)).pack(fill="x", padx=12)
        self._alpha_lbl()

        # doador (só quando o arquivo não tem os tipos)
        self.donor = None
        self.donor_box = tk.Frame(win, bg=th.BG)
        if T.needs_donor(self.data):
            self.donor_box.pack(fill="x", padx=12, pady=(10, 0))
            _lbl(self.donor_box, "Modelo doador", font=th.UI_SB).pack(fill="x")
            _lbl(self.donor_box, "Este arquivo não tem os tipos de transparência no esquema; eles são copiados de um "
                                 "modelo da mesma versão de IGB que já é translúcido.", "dim", th.UI_S,
                 wraplength=th.px(460)).pack(fill="x")
            drow = tk.Frame(self.donor_box, bg=th.BG)
            drow.pack(fill="x", pady=(2, 0))
            self.donor_lbl = _lbl(drow, "procurando...", "dim", th.UI_S)
            self.donor_lbl.pack(side="left", fill="x", expand=True)
            th.Button(drow, text="Escolher...", command=self._pick_donor).pack(side="right")
            win.after(50, self._auto_donor)

        self.info = _lbl(win, "", "dim", th.UI_S, wraplength=th.px(460))
        self.info.pack(fill="x", padx=12, pady=(8, 0))
        btns = tk.Frame(win, bg=th.BG)
        btns.pack(fill="x", padx=12, pady=10)
        th.Button(btns, text="Fechar", command=win.destroy).pack(side="left")
        th.Button(btns, text="Sobrescrever (com backup)", style="Accent.TButton", command=self.overwrite).pack(side="right")
        th.Button(btns, text="Salvar cópia...", command=self.save_copy).pack(side="right", padx=6)
        self._mode_changed()

    # ---- estado -------------------------------------------------------------------------
    def _fill(self):
        self.tree.delete(*self.tree.get_children())
        for i, p in enumerate(self.parts):
            modo = T.LABELS.get(p["mode"], p["mode"]).split(" (")[0]
            self.tree.insert("", "end", iid=str(i), text=p["name"], values=(modo, f"{round(p['alpha'] * 100)}%"))
        self.tree.selection_set(self.tree.get_children())

    def _alpha_lbl(self):
        self.alpha_txt.configure(text=f"{round(self.alpha.get())}%")

    def _mode_changed(self):
        self.scale.state(["disabled"] if self.mode.get() == "opaco" else ["!disabled"])

    def _roots(self):
        roots = []
        for proj in [getattr(self.v.host, "proj", None)] + list(getattr(self.v.host, "others", []) or []):
            root = getattr(proj, "root", None)
            if root and root not in roots:
                roots.append(root)
        d = os.path.dirname(self.path)
        for _ in range(4):   # pasta do jogo onde o arquivo está (mesmo fora do projeto principal)
            if os.path.isdir(os.path.join(d, "models")) and d not in roots:
                roots.append(d)
                break
            d = os.path.dirname(d)
        return roots

    def _auto_donor(self):
        try:
            p = T.find_donor(self.data, self._roots(), skip=self.path)
        except Exception:  # noqa: BLE001
            p = None
        self._set_donor(p)

    def _set_donor(self, p):
        self.donor = p
        if p:
            self.donor_lbl.configure(text=p, fg=th.DIM)
        else:
            self.donor_lbl.configure(text="Nenhum modelo da mesma versão achado: escolha um .igb translúcido.", fg=th.ERR_SOFT)

    def _pick_donor(self):
        p = filedialog.askopenfilename(parent=self.win, title="Modelo translúcido (mesma versão de IGB)",
                                       filetypes=[("IGB", "*.igb"), ("Todos", "*.*")],
                                       initialdir=os.path.dirname(self.donor or self.path))
        if not p:
            return
        b = core.read(p)
        if not T.has_blend_objects(b):
            return messagebox.showerror("Transparência", "Esse arquivo não tem igBlendStateAttr e igBlendFunctionAttr.",
                                        parent=self.win)
        from .igb import Reader
        if Reader(b).version != Reader(self.data).version:
            return messagebox.showerror("Transparência", f"O doador precisa ser IGB v{Reader(self.data).real_version} "
                                        f"(esse é v{Reader(b).real_version}).", parent=self.win)
        self._set_donor(p)

    # ---- gravar -------------------------------------------------------------------------
    def build(self):
        sel = [int(i) for i in self.tree.selection()]
        if not sel:
            self.info.configure(text="Selecione pelo menos uma parte.", fg=th.ERR_SOFT)
            return None
        donor = core.read(self.donor) if self.donor and T.needs_donor(self.data) else None
        try:
            out = T.apply(self.data, self.mode.get(), self.alpha.get() / 100.0, donor, parts=sel)
        except Exception as e:  # noqa: BLE001
            self.info.configure(text=f"Não deu: {e}", fg=th.ERR_SOFT)
            return None
        return out

    def _write(self, p, out):
        host = self.v.host
        if getattr(host, "proj", None) is not None and host.proj.owns(p):
            core.write_file(host.proj, p, out)   # dentro do jogo: com backup
        else:
            if os.path.isfile(p) and not os.path.isfile(p + ".bak"):
                shutil.copy2(p, p + ".bak")
            with open(p, "wb") as fh:
                fh.write(out)

    def _done(self, p, out):
        self.v.open(p)
        self.path, self.data = p, out
        self.parts = T.info(out)
        self._fill()
        if self.donor_box.winfo_ismapped() and not T.needs_donor(out):
            self.donor_box.pack_forget()
        self.info.configure(text=f"Gravado: {os.path.basename(p)}. Teste no jogo.", fg=th.DIM)

    def overwrite(self):
        out = self.build()
        if out is None:
            return
        if out == self.data:
            return self.info.configure(text="Nada mudou.", fg=th.DIM)
        if not messagebox.askyesno("Transparência", f"Gravar por cima de\n{self.path}?\n\nO original vai para os backups "
                                   "(ou fica ao lado como .bak, fora da pasta do jogo).", parent=self.win):
            return
        self._write(self.path, out)
        self._done(self.path, out)

    def save_copy(self):
        out = self.build()
        if out is None:
            return
        p = filedialog.asksaveasfilename(parent=self.win, title="Salvar cópia", defaultextension=".igb",
                                         initialfile=os.path.basename(self.path), filetypes=[("IGB", "*.igb")])
        if p:
            self._write(p, out)
            self._done(p, out)
