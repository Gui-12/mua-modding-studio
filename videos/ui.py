"""Janela Vídeos: galeria dos vídeos do jogo (movies/*.sfd), legendas e edição no FilmCraft.

Recebe um 'host' com .proj (o App do MUA Studio ou o StandaloneHost de __main__.py). Não importa app.py.
"""
from __future__ import annotations

import os
import queue
import shutil
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import theme as th
import extras

from . import core

HELP = """VÍDEOS DO JOGO

Onde ficam: movies/ntsc/eng/<letra>/<letra>/<nome>.sfd (Sofdec da CRI: vídeo MPEG-1 + áudio ADX).
Legendas: movies/<nome>.engb (inglês, o que o jogo lê), .itab (italiano), .xmlb (chaves de tradução).
Os scripts chamam com startMovie("mb01", "afterMovie").

EDITAR NO FILMCRAFT
  1. "Editar no FilmCraft": o módulo converte o vídeo para MP4, leva as legendas do jogo para uma trilha de
     legendas e abre o projeto (tools/MUAStudio/cache/videos/<nome>/<nome>.fcproj).
  2. Edite à vontade (cortes, efeitos, cor, títulos, legendas) e SALVE o projeto (Ctrl+S). Pode fechar o FilmCraft.
  3. "Trazer do FilmCraft": o módulo exporta o projeto, converte para .sfd no mesmo tamanho, fps e áudio do
     original, troca as legendas pelas da trilha e grava (com backup e Histórico).

TROCAR POR OUTRO VÍDEO
  "Trocar por um arquivo de vídeo...": qualquer MP4/MOV/AVI vira o .sfd daquele vídeo (ajustado ao tamanho).

ATENÇÃO
  * O montador .sfd é deste módulo (imita os arquivos do jogo pacote por pacote). Teste no jogo.
  * Legenda com ';' vira ',' (o ';' fecha atributo no arquivo do jogo).
"""


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "err": th.ERR_SOFT,
          "accent": th.ACCENT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


def _fmt_time(s):
    s = float(s or 0)
    return f"{int(s // 60)}:{s % 60:04.1f}"


def _calls(calls) -> str:
    names = [os.path.basename(c)[:-3] for c in calls]
    return ", ".join(names[:1]) + (f"  +{len(names) - 1}" if len(names) > 1 else "")


class VideoWindow(tk.Toplevel):
    def __init__(self, host, master=None, select: str | None = None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host, self.proj = host, host.proj
        self.title("Vídeos do jogo")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1400, 880, key="videos", maturity="videos")
        th.dialog_header(self, "Vídeos do jogo  ·  movies/*.sfd  ·  legendas  ·  FilmCraft", "film", th.PINK)
        self.items: list[dict] = []
        self.cur = None
        self.subs: list[dict] = []
        self.subs_dirty = False
        self._q: queue.Queue = queue.Queue()
        self._busy = False
        self._select = select
        pw = ttk.Panedwindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self._build_list(pw)
        self._build_right(pw)
        self.after(60, self._poll)
        self.reload()

    # ------------------------------------------------------------ lista
    def _build_list(self, pw):
        left = tk.Frame(pw, bg=th.PANEL, width=th.px(640))
        left.pack_propagate(False)
        pw.add(left, weight=1)
        self.q = tk.StringVar()
        th.SearchEntry(left, self.q, "Nome, grupo ou script...", bg=th.BG).pack(fill="x", padx=8, pady=(8, 4))
        self.q.trace_add("write", lambda *a: self.fill())
        f = ttk.Frame(left)
        f.pack(fill="both", expand=True, padx=8, pady=4)
        self.tree = ttk.Treeview(f, columns=("dur", "subs", "calls"), show="tree headings", selectmode="browse")
        for c, h, w in (("#0", "Vídeo", 290), ("dur", "Duração", 70), ("subs", "Legendas", 80), ("calls", "Quem chama", 160)):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=th.px(w), stretch=(c == "calls"))
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        th.tree_tooltips(self.tree)
        self.tree.tag_configure("edited", foreground=th.ACCENT)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.pick())
        th.fit_columns(self.tree)
        self._ov = None
        self.list_info = _lbl(left, "Lendo os vídeos...", "dim", th.UI_XS, wraplength=th.px(400))
        self.list_info.pack(fill="x", padx=8, pady=(2, 8))

    def reload(self):
        self.list_info.configure(text="Lendo os vídeos (alguns segundos)...")
        if self._ov is None:
            self._ov = th.busy(self.tree.master, "Lendo os vídeos (alguns segundos)...")
        threading.Thread(target=lambda: self._q.put(("cat", core.catalog(self.proj))), daemon=True).start()

    def fill(self):
        q = self.q.get().strip().lower()
        sel = self.cur["name"] if self.cur else self._select
        self.tree.delete(*self.tree.get_children())
        for g, lab in core.GROUPS:
            items = [d for d in self.items if d["group"] == g and
                     (not q or q in f"{d['name']} {lab} {' '.join(d['calls'])}".lower())]
            if not items:
                continue
            gid = self.tree.insert("", "end", iid="g:" + (g or "outros"), text=f"{lab}  ({len(items)})", open=True)
            for d in items:
                edited = os.path.isfile(core.project_path(d["name"])) if os.path.isdir(core.WORK) else False
                self.tree.insert(gid, "end", iid=d["name"], text=d["name"],
                                 values=(_fmt_time(d["info"].get("seconds")), "✓" if d["subs"] else "-",
                                         _calls(d["calls"])),
                                 tags=("edited",) if edited else ())
        if sel and self.tree.exists(sel):
            self.tree.selection_set(sel)
            self.tree.see(sel)
        tot = sum(d["size"] for d in self.items)
        self.list_info.configure(text=f"{len(self.items)} vídeos  ·  {tot / 1e9:.2f} GB  ·  azul = tem projeto no FilmCraft")

    # ------------------------------------------------------------ direita
    def _build_right(self, pw):
        right = tk.Frame(pw, bg=th.PANEL)
        pw.add(right, weight=3)
        nb = ttk.Notebook(right)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        self.t_video, self.t_subs, self.t_help = (ttk.Frame(nb) for _ in range(3))
        for f, n in ((self.t_video, "Vídeo"), (self.t_subs, "Legendas"), (self.t_help, "Guia")):
            nb.add(f, text=f"  {n}  ")
        self.nb = nb
        # vídeo
        self.vpane = th.DetailPane(self.t_video, "film", "Nenhum vídeo escolhido",
                                   "Escolha um vídeo na lista para assistir, trocar, exportar ou editar no FilmCraft.")
        self.vpane.pack(fill="both", expand=True)
        f = self.vpane.body
        top = tk.Frame(f, bg=th.PANEL)
        top.pack(fill="x", padx=10, pady=10)
        box = tk.Frame(top, bg=th.BG, width=th.px(480), height=th.px(270))
        box.pack_propagate(False)
        box.pack(side="left")
        self.prev = tk.Label(box, bg=th.BG, text="Sem prévia", fg=th.FAINT, font=th.UI_S)
        self.prev.pack(fill="both", expand=True)
        info = tk.Frame(top, bg=th.PANEL)
        info.pack(side="left", fill="both", expand=True, padx=12)
        self.name_lbl = _lbl(info, "", "strong", th.H3)
        self.name_lbl.pack(fill="x")
        self.info_lbl = _lbl(info, "", "dim", th.UI_S, wraplength=th.px(250))
        self.info_lbl.pack(fill="x", pady=(4, 0))
        bar = th.ActionBar(f)
        bar.pack(fill="x", padx=10, pady=(4, 2))
        bar.primary("Assistir", self.watch)
        bar.secondary("Editar no FilmCraft", self.edit_filmcraft)
        bar.secondary("Trocar por um arquivo de vídeo...", self.replace_file)
        bar.more([("Trazer do FilmCraft (gravar no jogo)...", self.bring_back),
                  ("Exportar MP4...", self.export_mp4),
                  ("Abrir a pasta de trabalho", self.open_work),
                  ("Recomeçar o projeto do FilmCraft...", self.reset_project, True)])
        self.state_lbl = _lbl(f, "", "dim", th.UI_S, wraplength=th.px(860))
        self.state_lbl.pack(fill="x", padx=10, pady=(8, 2))
        self.fc_lbl = _lbl(f, "", "dim", th.UI_XS, wraplength=th.px(860))
        self.fc_lbl.pack(fill="x", padx=10)
        # legendas
        g = self.t_subs
        _lbl(g, "Legendas do vídeo (movies/<nome>.engb). Início e duração em segundos. Clique numa linha para editar.",
             "dim", th.UI_S).pack(fill="x", padx=10, pady=(10, 4))
        sf = ttk.Frame(g)
        sf.pack(fill="both", expand=True, padx=10)
        self.st = ttk.Treeview(sf, columns=("start", "life", "text"), show="headings", selectmode="browse")
        for c, h, w in (("start", "Início", 70), ("life", "Duração", 70), ("text", "Texto", 600)):
            self.st.heading(c, text=h)
            self.st.column(c, width=th.px(w), stretch=(c == "text"))
        sb = ttk.Scrollbar(sf, orient="vertical", command=self.st.yview)
        self.st.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.st.pack(fill="both", expand=True)
        self.st.bind("<<TreeviewSelect>>", lambda e: self._sub_pick())
        ed = tk.Frame(g, bg=th.PANEL)
        ed.pack(fill="x", padx=10, pady=6)
        self.sv = {k: tk.StringVar() for k in ("time", "life", "text")}
        _lbl(ed, "Início").grid(row=0, column=0, sticky="w")
        ttk.Entry(ed, textvariable=self.sv["time"], width=8).grid(row=0, column=1, sticky="w", padx=4)
        _lbl(ed, "Duração").grid(row=0, column=2, sticky="w")
        ttk.Entry(ed, textvariable=self.sv["life"], width=8).grid(row=0, column=3, sticky="w", padx=4)
        _lbl(ed, "Texto").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(ed, textvariable=self.sv["text"], width=90).grid(row=1, column=1, columnspan=6, sticky="we", padx=4)
        fl3 = th.Flow(g)
        fl3.pack(fill="x", padx=10, pady=(0, 4))
        fl3.add(th.Button(fl3, text="Atualizar a linha", command=self.sub_update))
        fl3.add(th.Button(fl3, text="Nova linha", command=self.sub_add))
        fl3.add(th.Button(fl3, text="Remover linha", command=self.sub_del))
        fl3.add(th.Button(fl3, text="Gravar legendas", style="Accent.TButton", command=self.sub_save))
        fl3.add(th.Button(fl3, text="Exportar SRT...", command=self.sub_export))
        fl3.add(th.Button(fl3, text="Importar SRT...", command=self.sub_import))
        self.sub_itab = tk.BooleanVar(value=True)
        th.Check(g, text="gravar também no italiano (.itab)", variable=self.sub_itab).pack(anchor="w", padx=10, pady=(0, 8))
        t = extras._text(self.t_help)
        t.pack(fill="both", expand=True, padx=12, pady=12)
        extras.show_plan(t, HELP)

    # ------------------------------------------------------------ fila de trabalho
    def _poll(self):
        try:
            from PIL import ImageTk
            while True:
                what, val = self._q.get_nowait()
                if what == "cat":
                    self.items = val
                    if self._ov is not None:
                        self._ov.close()
                        self._ov = None
                    self.fill()
                    if self._select and self.tree.exists(self._select):
                        self.tree.selection_set(self._select)
                elif what == "thumb":
                    name, im = val
                    if self.cur is not None and self.cur["name"] == name and im is not None:
                        im.thumbnail((th.px(480), th.px(270)))
                        self._ph = ImageTk.PhotoImage(im)
                        self.prev.configure(image=self._ph, text="")
                elif what == "msg":
                    self.state_lbl.configure(text=val, fg=th.DIM)
                elif what == "done":
                    self._busy = False
                    self.configure(cursor="")
                    fn, arg = val
                    if fn:
                        fn(arg)
                elif what == "err":
                    self._busy = False
                    self.configure(cursor="")
                    self.state_lbl.configure(text=f"Erro: {val}", fg=th.ERR_SOFT)
                    messagebox.showerror("Vídeos", str(val), parent=self)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        if self.winfo_exists():
            self.after(80, self._poll)

    def _work(self, fn, then=None):
        """Roda fn(progress) numa thread; then(resultado) volta na interface."""
        if self._busy:
            return messagebox.showinfo("Vídeos", "Espere a tarefa atual terminar.", parent=self)
        self._busy = True
        self.configure(cursor="watch")

        def go():
            try:
                r = fn(lambda m: self._q.put(("msg", m)))
                self._q.put(("done", (then, r)))
            except Exception as e:  # noqa: BLE001
                self._q.put(("err", e))
        threading.Thread(target=go, daemon=True).start()

    # ------------------------------------------------------------ escolher
    def pick(self):
        s = self.tree.selection()
        if not s or s[0].startswith("g:"):
            return
        if self.subs_dirty and not messagebox.askyesno("Vídeos", "Descartar as legendas não gravadas?", parent=self):
            return
        d = next((x for x in self.items if x["name"] == s[0]), None)
        if d is None:
            return
        self.cur = d
        self.vpane.show(True)
        inf = d["info"]
        self.name_lbl.configure(text=d["name"])
        self.info_lbl.configure(text=(
            f"{inf.get('w')}x{inf.get('h')}  ·  {inf.get('fps')} fps  ·  {_fmt_time(inf.get('seconds'))} min  ·  "
            f"{inf.get('frames', '?')} quadros\náudio ADX {inf.get('rate')} Hz "
            f"{'mono' if inf.get('channels') == 1 else 'estéreo'}  ·  {d['size'] / 1e6:.1f} MB\n"
            f"{self.proj.rel(d['path'])}\nlegendas: {self.proj.rel(d['subs']) if d['subs'] else '(não tem)'}\n"
            f"quem chama: {', '.join(d['calls']) or '(nenhum script: o jogo chama direto)'}"))
        self.prev.configure(image="", text="carregando...")
        threading.Thread(target=self._thumb, args=(d,), daemon=True).start()
        self.subs = core.read_subs(d["subs"])
        self.subs_dirty = False
        self.fill_subs()
        fp = core.project_path(d["name"])
        self.fc_lbl.configure(text=(f"Projeto do FilmCraft: {fp}" if os.path.isfile(fp) else
                                    "Ainda sem projeto no FilmCraft.") +
                              ("" if core.filmcraft_exe() else "  ·  FilmCraft NÃO encontrado em tools/FilmCraft/app"))
        self.state_lbl.configure(text="")

    def _thumb(self, d):
        try:
            at = min(3.0, max(0.0, (d["info"].get("seconds") or 6) / 2))
            self._q.put(("thumb", (d["name"], core.thumb(d["path"], at, 480))))
        except Exception:  # noqa: BLE001
            self._q.put(("thumb", (d["name"], None)))

    # ------------------------------------------------------------ ações de vídeo
    def watch(self):
        d = self.cur
        if d is None:
            return
        mp4 = os.path.join(core.work_dir(d["name"]), f"{d['name']}_original.mp4")

        def go(progress):
            if not os.path.isfile(mp4):
                progress("Convertendo para MP4 para assistir...")
                core.to_mp4(d["path"], mp4)
            return mp4
        self._work(go, lambda p: (os.startfile(p), self.state_lbl.configure(text="Abrindo no player do Windows.")))

    def export_mp4(self):
        d = self.cur
        if d is None:
            return
        out = filedialog.asksaveasfilename(parent=self, defaultextension=".mp4", initialfile=f"{d['name']}.mp4",
                                           filetypes=[("MP4", "*.mp4")])
        if out:
            self._work(lambda progress: (progress("Convertendo..."), core.to_mp4(d["path"], out))[1],
                       lambda p: self.state_lbl.configure(text=f"Exportado: {p}"))

    def edit_filmcraft(self):
        d = self.cur
        if d is None:
            return
        if not core.filmcraft_exe():
            return messagebox.showerror("Vídeos", "O FilmCraft não está em tools/FilmCraft/app.", parent=self)

        def opened(fp):
            core.open_filmcraft(fp)
            self.fill()
            self.fc_lbl.configure(text=f"Projeto do FilmCraft: {fp}")
            self.state_lbl.configure(text="FilmCraft aberto. Edite e SALVE (Ctrl+S). Depois clique em 'Trazer do FilmCraft' "
                                      "para gravar no jogo. A trilha de legendas 'Legendas do jogo' vira o .engb.",
                                 fg=th.OK)
        self._work(lambda progress: core.prepare_filmcraft(self.proj, d["name"], progress), opened)

    def _apply_video(self, new_sfd_path_or_bytes, subs, label):
        d = self.cur
        data = new_sfd_path_or_bytes
        tmp = os.path.join(core.WORK, "_check.sfd")
        with open(tmp, "wb") as f:
            f.write(data)
        chk = core.verify_sfd(tmp)
        from . import sofdec
        inf = sofdec.info(tmp)
        lines = [f"{self.proj.rel(d['path'])}: {len(data) / 1e6:.1f} MB, {inf.get('frames')} quadros, "
                 f"{_fmt_time(inf.get('seconds'))} min, {inf.get('w')}x{inf.get('h')} "
                 f"({'decodifica sem erro' if chk['ok'] else 'AVISO: ' + '; '.join(chk['errors'])})"]
        if subs is not None:
            lines.append(f"legendas: {len(subs)} linha(s) -> movies/{d['name']}.engb" +
                         (" e .itab" if self.sub_itab.get() else ""))
        if not extras.confirm_plan(self, "Vídeos", label + "\n\n" + "\n".join(lines) +
                                   "\n\nO arquivo atual vai para os backups e para o Histórico (Simulations > Histórico).",
                                   "Gravar no jogo"):
            return
        try:
            core.apply(self.proj, core.plan_replace(self.proj, d["name"], data, subs, self.sub_itab.get()), label)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Vídeos", f"Nada foi gravado: {e}", parent=self)
        self.state_lbl.configure(text=label + " (gravado, com backup). Teste no jogo.", fg=th.OK)
        try:
            self.host.status(label + " (gravado)")
        except Exception:  # noqa: BLE001
            pass
        name = d["name"]
        self.cur = None
        self._select = name
        self.reload()

    def bring_back(self):
        d = self.cur
        if d is None:
            return
        if not os.path.isfile(core.project_path(d["name"])):
            return messagebox.showinfo("Vídeos", "Este vídeo ainda não foi aberto no FilmCraft.", parent=self)

        def go(progress):
            mp4, srt = core.export_filmcraft(d["name"], progress)
            data = core.build_sfd(mp4, d["path"], progress=progress)
            subs = None
            if srt:
                with open(srt, encoding="utf-8-sig") as f:
                    subs = core.from_srt(f.read())
            return data, subs
        self._work(go, lambda r: self._apply_video(r[0], r[1], f"vídeo {d['name']} editado no FilmCraft"))

    def replace_file(self):
        d = self.cur
        if d is None:
            return
        p = filedialog.askopenfilename(parent=self, title=f"Vídeo novo para {d['name']}",
                                       filetypes=[("Vídeo", "*.mp4;*.mov;*.avi;*.mkv;*.webm;*.m4v;*.mpg;*.mpeg;*.wmv;*.gif"),
                                                  ("Todos", "*.*")])
        if not p:
            return
        self._work(lambda progress: core.build_sfd(p, d["path"], progress=progress),
                   lambda data: self._apply_video(data, None, f"vídeo {d['name']} trocado por {os.path.basename(p)}"))

    def reset_project(self):
        d = self.cur
        if d is None:
            return
        wd = core.work_dir(d["name"])
        if not messagebox.askyesno("Vídeos", f"Apagar a pasta de trabalho de {d['name']} (projeto do FilmCraft e "
                                   f"conversões)?\n{wd}\n\nO vídeo do jogo não muda.", parent=self):
            return
        shutil.rmtree(wd, ignore_errors=True)
        self.fill()
        self.pick()

    def open_work(self):
        if self.cur is not None:
            os.startfile(core.work_dir(self.cur["name"]))

    # ------------------------------------------------------------ legendas
    def fill_subs(self):
        self.st.delete(*self.st.get_children())
        for i, s in enumerate(self.subs):
            self.st.insert("", "end", iid=str(i), values=(f"{s['time']:g}", f"{s['life']:g}", s["text"]))

    def _sub_pick(self):
        s = self.st.selection()
        if s:
            it = self.subs[int(s[0])]
            self.sv["time"].set(f"{it['time']:g}")
            self.sv["life"].set(f"{it['life']:g}")
            self.sv["text"].set(it["text"])

    def _read_fields(self):
        try:
            t, l_ = float(self.sv["time"].get().replace(",", ".")), float(self.sv["life"].get().replace(",", "."))
        except ValueError:
            messagebox.showwarning("Legendas", "Início e duração são números (segundos).", parent=self)
            return None
        txt = self.sv["text"].get().strip().replace(";", ",")
        return {"time": round(t, 2), "life": round(max(0.1, l_), 2), "text": txt}

    def sub_update(self):
        s = self.st.selection()
        it = self._read_fields()
        if not s or it is None:
            return
        self.subs[int(s[0])] = it
        self.subs.sort(key=lambda x: x["time"])
        self.subs_dirty = True
        self.fill_subs()

    def sub_add(self):
        last = self.subs[-1]["time"] + self.subs[-1]["life"] if self.subs else 0.0
        self.subs.append({"time": round(last + 0.5, 2), "life": 2.0, "text": "Nova fala"})
        self.subs_dirty = True
        self.fill_subs()
        self.st.selection_set(str(len(self.subs) - 1))
        self.st.see(str(len(self.subs) - 1))

    def sub_del(self):
        s = self.st.selection()
        if s:
            del self.subs[int(s[0])]
            self.subs_dirty = True
            self.fill_subs()

    def sub_save(self):
        d = self.cur
        if d is None:
            return
        ch = core.plan_replace(self.proj, d["name"], None, self.subs, self.sub_itab.get())
        if not extras.confirm_plan(self, "Legendas", f"{len(self.subs)} linha(s) de legenda de {d['name']}\n\n" +
                                   "\n".join(self.proj.rel(p) for p in ch), "Gravar"):
            return
        try:
            core.apply(self.proj, ch, f"legendas do vídeo {d['name']}")
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Legendas", f"Nada foi gravado: {e}", parent=self)
        self.subs_dirty = False
        self.state_lbl.configure(text=f"Legendas de {d['name']} gravadas (com backup).", fg=th.OK)

    def sub_export(self):
        d = self.cur
        if d is None:
            return
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".srt", initialfile=f"{d['name']}.srt",
                                         filetypes=[("SRT", "*.srt")])
        if p:
            with open(p, "w", encoding="utf-8") as f:
                f.write(core.to_srt(self.subs))

    def sub_import(self):
        p = filedialog.askopenfilename(parent=self, filetypes=[("SRT", "*.srt")])
        if not p:
            return
        with open(p, encoding="utf-8-sig") as f:
            self.subs = core.from_srt(f.read())
        self.subs_dirty = True
        self.fill_subs()


def open_videos(host, master=None, select: str | None = None):
    return VideoWindow(host, master, select)
