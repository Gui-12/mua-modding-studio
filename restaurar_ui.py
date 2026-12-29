"""Janela "Backups e restauração" (núcleo em restaurar.py): ver cada momento em que o Studio guardou arquivos,
comparar com o que está no jogo agora e pôr de volta (tudo ou só alguns arquivos)."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox

import theme as th
import extras
import restaurar as R

STATUS = {"igual": "igual ao atual", "mudou": "mudou depois", "apagado": "apagado no jogo"}
ALL = "Todos os personagens"


def _lbl(parent, text="", kind="fg", font=None, **kw):
    fg = {"fg": th.FG, "dim": th.DIM, "accent": th.ACCENT, "err": th.ERR_SOFT, "ok": th.OK}[kind]
    return tk.Label(parent, text=text, bg=kw.pop("bg", th.BG), fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


class RestoreWindow:
    def __init__(self, host, char=None):
        self.host = host
        self.proj = host.proj
        self.roots = [p.root for p in host.all_projects() if getattr(p, "root", None)] if hasattr(host, "all_projects") \
            else [host.proj.root]
        self.roots = list(dict.fromkeys(self.roots))
        self.win = win = tk.Toplevel(host)
        win.title("Backups e restauração")
        win.configure(bg=th.BG)
        extras.fit(win, 1180, 720, key="restaurar")
        _lbl(win, "BACKUPS E RESTAURAÇÃO", "accent", th.UI_SB).pack(fill="x", padx=14, pady=(12, 0))
        intro = _lbl(win, "Cada linha à esquerda é um momento em que arquivos foram mudados. Ela guarda como eles estavam ANTES "
                  "dessa mudança: restaurar = voltar àquele estado. Antes de restaurar, o estado atual também é guardado "
                  "(aparece aqui como 'antes de restaurar'), então dá para desfazer.",
             "dim", th.UI_S, wraplength=th.px(1100))
        intro.pack(fill="x", padx=14, pady=(2, 6))
        intro.bind("<Configure>", lambda e: intro.configure(wraplength=max(th.px(300), e.width - 6)))
        # filtros
        f = tk.Frame(win, bg=th.BG)
        f.pack(fill="x", padx=14, pady=(0, 6))
        th.Button(f, text="Abrir pasta de backups", command=lambda: os.startfile(self.proj.backup_dir)).pack(side="right")
        _lbl(f, "Personagem").pack(side="left")
        self.char_var = tk.StringVar(value=ALL)
        self.char_cb = ttk.Combobox(f, textvariable=self.char_var, width=22, state="readonly")
        self.char_cb.pack(side="left", padx=(6, 14))
        self.char_cb.bind("<<ComboboxSelected>>", lambda e: self._fill_sessions())
        _lbl(f, "Arquivo contém").pack(side="left")
        self.q = tk.StringVar()
        e = ttk.Entry(f, textvariable=self.q, width=16)
        e.pack(side="left", padx=6)
        self.q.trace_add("write", lambda *a: self._fill_sessions())
        self.show_restores = tk.BooleanVar(value=True)
        th.Check(f, text="Mostrar 'antes de restaurar'", variable=self.show_restores,
                 command=self._fill_sessions).pack(side="left", padx=14)
        # corpo
        body = tk.PanedWindow(win, orient="horizontal", bg=th.LINE, sashwidth=4, borderwidth=0)
        body.pack(fill="both", expand=True, padx=14)
        left = tk.Frame(body, bg=th.BG)
        body.add(left, width=th.px(430), minsize=th.px(300))
        self.st = ttk.Treeview(left, columns=("quando", "o que", "n"), show="headings", selectmode="browse")
        for c, t, w, a in (("quando", "Quando", 120, "w"), ("o que", "Personagens / descrição", 240, "w"),
                           ("n", "Arquivos", 60, "e")):
            self.st.heading(c, text=t)
            self.st.column(c, width=th.px(w), anchor=a, stretch=c == "o que")
        sb = ttk.Scrollbar(left, orient="vertical", command=self.st.yview)
        self.st.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.st.pack(fill="both", expand=True)
        self.st.tag_configure("restore", foreground=th.DIM)
        self.st.bind("<<TreeviewSelect>>", lambda e: self._fill_files())
        right = tk.PanedWindow(body, orient="vertical", bg=th.LINE, sashwidth=4, borderwidth=0)
        body.add(right, minsize=th.px(420))
        top = tk.Frame(right, bg=th.BG)
        right.add(top, height=th.px(300), minsize=th.px(150))
        self.ft = ttk.Treeview(top, columns=("arq", "pers", "sit"), show="headings", selectmode="extended")
        for c, t, w in (("arq", "Arquivo", 380), ("pers", "Personagem", 140), ("sit", "Situação agora", 120)):
            self.ft.heading(c, text=t)
            self.ft.column(c, width=th.px(w), stretch=c == "arq")
        sb2 = ttk.Scrollbar(top, orient="vertical", command=self.ft.yview)
        self.ft.configure(yscrollcommand=sb2.set)
        sb2.pack(side="right", fill="y")
        self.ft.pack(fill="both", expand=True)
        self.ft.tag_configure("igual", foreground=th.DIM)
        self.ft.tag_configure("apagado", foreground=th.WARN_SOFT)
        self.ft.bind("<<TreeviewSelect>>", lambda e: self._show_diff())
        bot = tk.Frame(right, bg=th.BG)
        right.add(bot, minsize=th.px(120))
        _lbl(bot, "Diferença (− como está agora, + como fica se restaurar)", "dim", th.UI_S).pack(fill="x", pady=(4, 2))
        self.diff = tk.Text(bot, bg=th.PANEL, fg=th.FG, font=th.MONO_S, relief="flat", wrap="none", height=10)
        self.diff.pack(fill="both", expand=True)
        self.diff.tag_configure("add", foreground=th.OK)
        self.diff.tag_configure("del", foreground=th.ERR_SOFT)
        self.diff.tag_configure("hunk", foreground=th.ACCENT)
        # ações
        a = tk.Frame(win, bg=th.BG)
        a.pack(fill="x", padx=14, pady=10)
        self.info = _lbl(a, "", "dim", th.UI_S)
        self.info.pack(side="left", fill="x", expand=True)
        th.Button(a, text="Restaurar a sessão inteira", command=lambda: self.restore(all_files=True)).pack(side="right")
        th.Button(a, text="Restaurar selecionados", style="Accent.TButton",
                  command=lambda: self.restore(all_files=False)).pack(side="right", padx=8)
        th.Button(a, text="Abrir pasta desta sessão", command=self._open_session).pack(side="right")
        self.sessions = []
        self.files_by_iid = {}
        self.load()
        if char is not None:
            name = getattr(char, "display", str(char))
            if name in self.char_cb["values"]:
                self.char_var.set(name)
                self._fill_sessions()

    # ---- dados ----------------------------------------------------------------------------
    def load(self):
        self.sessions = R.sessions(self.proj.backup_dir, self.roots)
        self.owner = {}
        chars = set()
        for s in self.sessions:
            for e in s.files():
                who = R.character_of(self.proj, e.rel) if e.root == self.proj.root else ""
                self.owner[id(e)] = who
                if who:
                    chars.add(who)
        self.char_cb["values"] = [ALL] + sorted(chars)
        self._fill_sessions()

    def _visible(self, s):
        q = self.q.get().strip().lower()
        who = self.char_var.get()
        fs = s.files()
        if who != ALL:
            fs = [e for e in fs if self.owner.get(id(e)) == who]
        if q:
            fs = [e for e in fs if q in e.rel.lower()]
        return fs

    def _fill_sessions(self):
        self.st.delete(*self.st.get_children())
        for i, s in enumerate(self.sessions):
            if s.is_restore and not self.show_restores.get():
                continue
            fs = self._visible(s)
            if not fs:
                continue
            chars = sorted({self.owner.get(id(e)) or "" for e in fs} - {""})
            what = ", ".join(chars[:3]) + (f" +{len(chars) - 3}" if len(chars) > 3 else "")
            if s.is_restore:
                m = R.re.search(r"(\d{2})-(\d{2}) (\d{2})(\d{2})$", s.desc)
                what = "Antes de restaurar" + (f" o backup de {m.group(1)}/{m.group(2)} {m.group(3)}:{m.group(4)}" if m else "") \
                       + ("  ·  " + what if what else "")
            elif s.desc:
                what = s.desc + ("  ·  " + what if what else "")
            if not what:
                what = "herostat / arquivos comuns"
            self.st.insert("", "end", iid=str(i), values=(R.when_text(s.when), what, len(fs)),
                           tags=("restore",) if s.is_restore else ())
        kids = self.st.get_children()
        if kids:
            self.st.selection_set(kids[0])
            self.st.focus(kids[0])
            self._fill_files()
        else:
            self.ft.delete(*self.ft.get_children())
            self._set_diff("Nenhum backup com esse filtro.")

    def _session(self):
        sel = self.st.selection()
        return self.sessions[int(sel[0])] if sel else None

    def _fill_files(self):
        s = self._session()
        self.ft.delete(*self.ft.get_children())
        self.files_by_iid = {}
        if s is None:
            return
        counts = {}
        for k, e in enumerate(self._visible(s)):
            st = e.status()
            counts[st] = counts.get(st, 0) + 1
            iid = f"f{k}"
            self.files_by_iid[iid] = e
            self.ft.insert("", "end", iid=iid, values=(e.rel, self.owner.get(id(e)) or "-", STATUS[st]), tags=(st,))
        kids = self.ft.get_children()
        if kids:
            self.ft.selection_set(kids)   # tudo marcado: 'Restaurar selecionados' = a sessão filtrada
            self.ft.focus(kids[0])
        self.info.configure(text=f"{R.when_text(s.when)}: " + ", ".join(f"{n} {STATUS[k]}" for k, n in counts.items())
                            + ("  ·  'igual ao atual' não muda nada" if counts.get("igual") else ""))
        self._show_diff()

    def _set_diff(self, text):
        self.diff.configure(state="normal")
        self.diff.delete("1.0", "end")
        for line in text.splitlines():
            tag = "add" if line.startswith("+") and not line.startswith("+++") else \
                  "del" if line.startswith("-") and not line.startswith("---") else "hunk" if line.startswith("@@") else ""
            self.diff.insert("end", line + "\n", tag)
        self.diff.configure(state="disabled")

    def _show_diff(self):
        f = self.ft.focus() or next(iter(self.ft.selection()), None)
        e = self.files_by_iid.get(f)
        if e is None:
            return self._set_diff("")
        st = e.status()
        if st == "igual":
            return self._set_diff(f"{e.rel}\n\nO arquivo no jogo já é igual a este backup.")
        if st == "apagado":
            return self._set_diff(f"{e.rel}\n\nEste arquivo não existe mais no jogo: restaurar cria ele de novo.")
        try:
            self._set_diff(e.rel + "\n\n" + R.diff_text(e))
        except Exception as ex:  # noqa: BLE001
            self._set_diff(f"Não consegui comparar: {ex}")

    def _open_session(self):
        s = self._session()
        if s is not None:
            os.startfile(s.folder)

    # ---- restaurar ------------------------------------------------------------------------
    def restore(self, all_files: bool):
        s = self._session()
        if s is None:
            return
        es = s.files() if all_files else [self.files_by_iid[i] for i in self.ft.selection() if i in self.files_by_iid]
        es = [e for e in es if e.status() != "igual"]
        if not es:
            return messagebox.showinfo("Restaurar", "Nada para restaurar: os arquivos escolhidos já estão iguais ao "
                                       "backup.", parent=self.win)
        dirty = [t for t in getattr(self.host, "editors", lambda: [])() if getattr(t, "modified", False)]
        names = "\n".join("  • " + e.rel for e in es[:12]) + (f"\n  ... e mais {len(es) - 12}" if len(es) > 12 else "")
        msg = (f"Voltar {len(es)} arquivo(s) para como estavam em {R.when_text(s.when)}?\n\n{names}\n\n"
               "O estado atual de cada um fica guardado antes (sessão 'antes de restaurar'), para desfazer.")
        if dirty:
            msg += f"\n\nAtenção: {len(dirty)} aba(s) do editor têm alterações não salvas; elas não são recarregadas."
        if not messagebox.askyesno("Restaurar", msg, icon="warning", parent=self.win):
            return
        try:
            res = R.restore(es, self.proj.backup_dir)
        except Exception as ex:  # noqa: BLE001
            return messagebox.showerror("Restaurar", str(ex), parent=self.win)
        try:
            extras.reload_tabs(self.host, [e.dst for e in es])
        except Exception:  # noqa: BLE001
            pass
        try:
            self.host.reload_project()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.host.status(f"{res['files']} arquivo(s) restaurado(s) de {R.when_text(s.when)}")
        except Exception:  # noqa: BLE001
            pass
        keep = s.id
        self.load()
        idx = next((str(i) for i, x in enumerate(self.sessions) if x.id == keep), None)
        if idx and self.st.exists(idx):
            self.st.selection_set(idx)
            self.st.see(idx)
        th.toast(self.win, f"{res['files']} arquivo(s) restaurado(s). O estado anterior ficou em 'antes de restaurar'.")


def open_window(host, char=None):
    return RestoreWindow(host, char)
