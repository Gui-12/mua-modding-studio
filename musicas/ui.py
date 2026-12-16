"""Janela Músicas: as músicas de cada fase e missão do simulador (dentro dos bancos de som), ouvir, exportar,
trocar e editar no SoundCraft. Recebe um 'host' com .proj. Não importa app.py."""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import theme as th
import extras

from . import core

ACTS = [("act1", "Ato 1"), ("act2", "Ato 2"), ("act3", "Ato 3"), ("act4", "Ato 4"), ("act5", "Ato 5"),
        ("sim", "Simulador"), ("outros", "Outros")]

HELP = """MÚSICAS DO JOGO

Onde ficam: dentro do banco de VOZ de cada fase, sounds/eng/<letra>/<letra>/<som da fase>_v.zss
(o 'som da fase' é o soundfile do mapa; as missões do simulador têm banco próprio, o SOUNDFILE da missão).
    Exploração        <fase>_a   1 faixa estéreo
    Combate           <fase>_c   2 camadas estéreo (camada 1 calma, camada 2 intensa; o jogo alterna na luta)
    Especial (script) <fase>_x   2 camadas; tocada por script (ex.: music/heli3_x)
    Ambiente          amb        1 faixa estéreo (vento, máquinas...)
Formato: IMA ADPCM estéreo (o módulo decodifica e codifica igual ao jogo: recodificar o original dá os mesmos bytes).

TROCAR
  "Trocar por um arquivo de áudio": WAV, MP3, OGG, FLAC, M4A (ou o som de um vídeo). O módulo converte para a taxa
  da faixa original. No Combate/Especial você escolhe um arquivo por camada (ou o mesmo nas duas).
  A música toca em loop no jogo: a duração pode ser outra (mais longa = banco maior).

SOUNDCRAFT
  "Editar no SoundCraft" grava as camadas em WAV na pasta de trabalho (cache/musicas/<faixa>/) e abre o SoundCraft.
  Exporte (bounce) o resultado em WAV/FLAC NA MESMA PASTA com outro nome. "Trazer do SoundCraft" usa o arquivo mais
  novo da pasta (no Combate: o que tiver '2' no nome vai para a camada 2).

DESFAZER: Simulations > Histórico ou a pasta de backups.
"""


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "err": th.ERR_SOFT,
          "accent": th.ACCENT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


def _t(s):
    s = float(s or 0)
    return f"{int(s // 60)}:{int(s % 60):02d}"


class MusicWindow(tk.Toplevel):
    def __init__(self, host, master=None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host, self.proj = host, host.proj
        self.title("Músicas do jogo")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1400, 860, key="musicas", maturity="musicas")
        th.dialog_header(self, "Músicas do jogo  ·  exploração, combate, ambiente  ·  SoundCraft", "play", th.PINK)
        self.items: list[dict] = []
        self.cur = None
        self.layers = None
        self._q: queue.Queue = queue.Queue()
        self._busy = False
        self._ov = None
        pw = ttk.Panedwindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self._build_list(pw)
        self._build_right(pw)
        self.after(60, self._poll)
        self._work(lambda progress: core.catalog(self.proj, progress), self._got_catalog)

    # ------------------------------------------------------------ lista
    def _build_list(self, pw):
        left = tk.Frame(pw, bg=th.PANEL, width=th.px(470))
        left.pack_propagate(False)
        pw.add(left, weight=1)
        self.q = tk.StringVar()
        th.SearchEntry(left, self.q, "Fase, lugar, missão ou arquivo...", bg=th.BG).pack(fill="x", padx=8, pady=(8, 4))
        self.q.trace_add("write", lambda *a: self.fill())
        self.show_amb = tk.BooleanVar(value=False)
        th.Check(left, text="mostrar os sons ambientes", variable=self.show_amb, command=self.fill).pack(anchor="w", padx=8)
        f = ttk.Frame(left)
        f.pack(fill="both", expand=True, padx=8, pady=4)
        self.tree = ttk.Treeview(f, columns=("dur", "kind"), show="tree headings", selectmode="browse")
        for c, h, w in (("#0", "Fase / faixa", 270), ("dur", "Duração", 60), ("kind", "Faixas", 90)):
            self.tree.heading(c, text=h)
            self.tree.column(c, width=th.px(w), stretch=(c == "#0"))
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        th.tree_tooltips(self.tree)
        self.tree.tag_configure("mod", foreground=th.ACCENT)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.pick())
        th.fit_columns(self.tree)
        self._ov = th.busy(f, "Lendo os bancos de som (a 1ª vez leva ~1 min)...")
        self.list_info = _lbl(left, "Lendo os bancos de som (a 1ª vez leva ~1 min)...", "dim", th.UI_XS,
                              wraplength=th.px(450))
        self.list_info.pack(fill="x", padx=8, pady=(2, 8))

    def _got_catalog(self, items):
        self.items = items
        if self._ov is not None:
            self._ov.close()
            self._ov = None
        self.fill()

    def fill(self):
        q = self.q.get().strip().lower()
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        n = 0
        for act, lab in ACTS:
            its = [d for d in self.items if d["act"] == act and (self.show_amb.get() or d["role"] != "amb") and
                   (not q or q in f"{d['soundfile']} {d['place']} {d['file']} {' '.join(d['zones'])}".lower())]
            if not its:
                continue
            aid = self.tree.insert("", "end", iid="a:" + act, text=lab, open=bool(q) or act == "act1")
            groups: dict[str, str] = {}
            counts: dict[str, int] = {}
            for d in its:
                key = d["soundfile"]
                if key not in groups:
                    title = f"{d['place']}  ({key})" if d["place"] else key
                    groups[key] = self.tree.insert(aid, "end", iid=f"g:{act}:{key}", text=title, open=bool(q))
                iid = f"{d['bank']}|{d['fi']}"
                self.tree.insert(groups[key], "end", iid=iid, text=f"{core.ROLES[d['role']]}   ·   {d['file']}",
                                 values=(_t(d["seconds"]), "2 camadas" if d["layers"] == 2 else "estéreo"))
                n += 1
                counts[key] = counts.get(key, 0) + 1
            for key, c in counts.items():
                self.tree.set(groups[key], "kind", f"{c} faixa(s)")
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])
            self.tree.see(sel[0])
        self.list_info.configure(text=f"{n} faixa(s)  ·  exploração, combate, especial" + ("  e ambiente" if self.show_amb.get() else ""))

    # ------------------------------------------------------------ direita
    def _build_right(self, pw):
        right = tk.Frame(pw, bg=th.PANEL)
        pw.add(right, weight=3)
        nb = ttk.Notebook(right)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        t1, t2 = ttk.Frame(nb), ttk.Frame(nb)
        nb.add(t1, text="  Faixa  ")
        nb.add(t2, text="  Guia  ")
        self.pane = th.DetailPane(t1, "play", "Nenhuma faixa escolhida",
                                  "Escolha uma faixa na lista para ouvir, exportar, trocar por outro áudio ou editar no SoundCraft.")
        self.pane.pack(fill="both", expand=True)
        body = self.pane.body
        self.name_lbl = _lbl(body, "", "strong", th.H3)
        self.name_lbl.pack(fill="x", padx=12, pady=(12, 0))
        self.info_lbl = _lbl(body, "", "dim", th.UI_S, wraplength=th.px(820))
        self.info_lbl.pack(fill="x", padx=12, pady=(4, 6))
        self.wave = tk.Canvas(body, bg=th.BG, height=th.px(170), highlightthickness=0)
        self.wave.pack(fill="x", padx=12, pady=4)
        self.wave.bind("<Configure>", lambda e: self.draw_wave())
        bar = th.ActionBar(body)
        bar.pack(fill="x", padx=12, pady=(6, 2))
        bar.primary("Ouvir", lambda: self.listen(0), tip="Toca a faixa (abre no player do Windows)")
        self.b_l2 = bar.secondary("Ouvir camada 2", lambda: self.listen(1), tip="Só no Combate/Especial: a camada intensa")
        bar.secondary("Trocar por um arquivo de áudio...", self.replace_file)
        bar.secondary("Editar no SoundCraft", self.edit_soundcraft)
        bar.more([("Exportar WAV...", self.export),
                  ("Trazer do SoundCraft (gravar no jogo)...", self.bring_back),
                  ("Abrir a pasta de trabalho", self.open_work)])
        self.state_lbl = _lbl(body, "", "dim", th.UI_S, wraplength=th.px(820))
        self.state_lbl.pack(fill="x", padx=12, pady=(8, 2))
        self.sc_lbl = _lbl(body, "", "dim", th.UI_XS, wraplength=th.px(820))
        self.sc_lbl.pack(fill="x", padx=12)
        t = extras._text(t2)
        t.pack(fill="both", expand=True, padx=12, pady=12)
        extras.show_plan(t, HELP)

    # ------------------------------------------------------------ trabalho em segundo plano
    def _poll(self):
        try:
            while True:
                what, val = self._q.get_nowait()
                if what == "msg":
                    self.state_lbl.configure(text=val, fg=th.DIM)
                    if not self.items:
                        self.list_info.configure(text=val)
                        if self._ov is not None:
                            self._ov.say(val)
                elif what == "done":
                    self._busy = False
                    self.configure(cursor="")
                    fn, r = val
                    if fn:
                        fn(r)
                elif what == "err":
                    self._busy = False
                    self.configure(cursor="")
                    self.state_lbl.configure(text=f"Erro: {val}", fg=th.ERR_SOFT)
                    messagebox.showerror("Músicas", str(val), parent=self)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        if self.winfo_exists():
            self.after(80, self._poll)

    def _work(self, fn, then=None):
        if self._busy:
            return messagebox.showinfo("Músicas", "Espere a tarefa atual terminar.", parent=self)
        self._busy = True
        self.configure(cursor="watch")

        def go():
            try:
                self._q.put(("done", (then, fn(lambda m: self._q.put(("msg", m))))))
            except Exception as e:  # noqa: BLE001
                self._q.put(("err", e))
        threading.Thread(target=go, daemon=True).start()

    # ------------------------------------------------------------ escolher
    def pick(self):
        s = self.tree.selection()
        if not s or "|" not in s[0] or self._busy:
            return
        bank, fi = s[0].rsplit("|", 1)
        d = next((x for x in self.items if x["bank"] == bank and x["fi"] == int(fi)), None)
        if d is None:
            return
        self.cur, self.layers = d, None
        self.pane.show(True)
        self.name_lbl.configure(text=f"{core.ROLES[d['role']]}  ·  {d['place'] or d['soundfile']}")
        self.info_lbl.configure(text=(
            f"{d['file']} no banco {self.proj.rel(d['bank'])}\n"
            f"{_t(d['seconds'])} min  ·  {d['rate']} Hz  ·  "
            f"{'2 camadas estéreo (1 = calma, 2 = intensa)' if d['layers'] == 2 else 'estéreo'}  ·  "
            f"{d['bytes'] / 1e6:.1f} MB\nfases: {', '.join(d['zones']) or '-'}"))
        self.b_l2.configure(state="normal" if d["layers"] == 2 else "disabled")
        ed = core.edited_files(d) if os.path.isdir(core.work_dir(d)) else []
        self.sc_lbl.configure(text=("Na pasta de trabalho: " + ", ".join(os.path.basename(x) for x in ed[:3])) if ed else
                              ("" if core.soundcraft_exe() else "SoundCraft ainda não instalado em tools/SoundCraft/app."))
        self.wave.delete("all")
        self.wave.create_text(10, 10, anchor="nw", text="Decodificando...", fill=th.FAINT, font=th.UI_S)
        self._work(lambda progress: core.read_track(d), self._got_layers)

    def _got_layers(self, layers):
        self.layers = layers
        self.draw_wave()
        self.state_lbl.configure(text="")

    def draw_wave(self):
        c = self.wave
        c.delete("all")
        if not self.layers:
            return
        w, h = max(100, c.winfo_width()), max(60, c.winfo_height())
        n = len(self.layers)
        cols = [th.ACCENT, th.PINK]
        for k, pcm in enumerate(self.layers):
            pk = core.peaks(pcm, max(50, w - 20))
            top = 8 + k * (h - 8) / n
            mid = top + (h - 16) / n / 2
            amp = (h - 16) / n / 2
            for x, v in enumerate(pk):
                c.create_line(10 + x, mid - v * amp, 10 + x, mid + v * amp, fill=cols[k % 2])
            c.create_text(12, top + 2, anchor="nw", fill=th.DIM, font=th.UI_XS,
                          text=("camada 1 (calma)" if k == 0 else "camada 2 (intensa)") if n > 1 else "estéreo")

    # ------------------------------------------------------------ ações
    def _need_layers(self):
        if self.cur is None or not self.layers:
            messagebox.showinfo("Músicas", "Escolha uma faixa e espere decodificar.", parent=self)
            return False
        return True

    def listen(self, k):
        if not self._need_layers() or k >= len(self.layers):
            return
        p = os.path.join(core.work_dir(self.cur), f"ouvir_camada{k + 1}.wav")
        core.write_wav(p, self.layers[k], self.cur["rate"])
        os.startfile(p)

    def export(self):
        if not self._need_layers():
            return
        d = self.cur
        base = f"{d['soundfile']}_{os.path.splitext(d['file'])[0]}"
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".wav", initialfile=base + ".wav",
                                         filetypes=[("WAV", "*.wav")])
        if not p:
            return
        if len(self.layers) == 1:
            core.write_wav(p, self.layers[0], d["rate"])
        else:
            stem = os.path.splitext(p)[0]
            for k, pcm in enumerate(self.layers, 1):
                core.write_wav(f"{stem}_camada{k}.wav", pcm, d["rate"])
            core.write_wav(p, core.mix(self.layers), d["rate"])
        self.state_lbl.configure(text=f"Exportado: {p}" + ("  (+ _camada1/_camada2)" if len(self.layers) > 1 else ""),
                                 fg=th.OK)

    def _ask_files(self):
        """Arquivo(s) novo(s): 1 para faixa simples; camada 1 e (opcional) camada 2 para Combate/Especial."""
        types = [("Áudio", "*.wav;*.mp3;*.ogg;*.flac;*.m4a;*.aac;*.wma;*.aif;*.aiff;*.mp4;*.mkv"), ("Todos", "*.*")]
        p1 = filedialog.askopenfilename(parent=self, title="Música nova" + (" - camada 1 (calma)" if self.cur["layers"] == 2 else ""),
                                        filetypes=types)
        if not p1:
            return None
        if self.cur["layers"] == 1:
            return [p1]
        if messagebox.askyesno("Músicas", "Usar outro arquivo para a camada 2 (intensa)?\n\nNão = a mesma música nas "
                               "duas camadas.", parent=self):
            p2 = filedialog.askopenfilename(parent=self, title="Música nova - camada 2 (intensa)", filetypes=types)
            if p2:
                return [p1, p2]
        return [p1]

    def _apply(self, files, label):
        d = self.cur

        def go(progress):
            progress("Lendo o áudio novo...")
            layers = [core.load_audio(p, d["rate"]) for p in files]
            return layers, core.build_bank(d, layers, progress)

        def done(r):
            layers, data = r
            secs = max(len(x) for x in layers) / d["rate"]
            txt = (f"{label}\n\n{self.proj.rel(d['bank'])}: {d['file']} -> {_t(secs)} min, {d['rate']} Hz, "
                   f"{'2 camadas' if d['layers'] == 2 else 'estéreo'}  ({len(data) / 1e6:.1f} MB o banco)\n"
                   + "\n".join(f"  {'camada %d: ' % (k + 1) if d['layers'] == 2 else ''}{os.path.basename(p)}"
                               for k, p in enumerate(files)) +
                   "\n\nO banco atual vai para os backups e para o Histórico (Simulations > Histórico).")
            if not extras.confirm_plan(self, "Músicas", txt, "Gravar no jogo"):
                return
            try:
                core.apply(self.proj, {d["bank"]: data}, label)
            except Exception as e:  # noqa: BLE001
                return messagebox.showerror("Músicas", f"Nada foi gravado: {e}", parent=self)
            self.state_lbl.configure(text=label + " (gravado, com backup). Teste no jogo.", fg=th.OK)
            try:
                self.host.status(label + " (gravado)")
            except Exception:  # noqa: BLE001
                pass
            keep = f"{d['bank']}|{d['fi']}"
            self._work(lambda progress: core.catalog(self.proj, progress),
                       lambda items: (self._got_catalog(items), self.tree.exists(keep) and self.tree.selection_set(keep)))
        self._work(go, done)

    def replace_file(self):
        if self.cur is None:
            return
        files = self._ask_files()
        if files:
            self._apply(files, f"música {self.cur['soundfile']} {self.cur['file']} trocada por "
                               f"{', '.join(os.path.basename(p) for p in files)}")

    def edit_soundcraft(self):
        if self.cur is None:
            return
        d = self.cur

        if not core.soundcraft_exe():
            def opened_folder(_paths):
                os.startfile(core.work_dir(d))
                self.state_lbl.configure(text="SoundCraft não instalado: abri a pasta com o WAV. Edite em qualquer "
                                              "editor e salve na mesma pasta com outro nome; depois 'Trazer do SoundCraft'.",
                                         fg=th.WARN_SOFT)
            return self._work(lambda progress: core.export_for_edit(d, progress), opened_folder)

        def opened(sessions):
            core.open_soundcraft(sessions)
            self.sc_lbl.configure(text="Sessões: " + ", ".join(os.path.basename(s) for s in sessions))
            self.state_lbl.configure(text=(
                "SoundCraft aberto" + (" com as duas camadas (uma sessão cada)" if len(sessions) > 1 else "") +
                ". Edite e SALVE a sessão (Ctrl+S). Depois clique em 'Trazer do SoundCraft': o módulo exporta a "
                "sessão salva e grava no jogo."), fg=th.OK)
        self._work(lambda progress: core.prepare_soundcraft(d, progress), opened)

    def bring_back(self):
        if self.cur is None:
            return
        d = self.cur
        if core.soundcraft_cli() and any(os.path.isfile(s) for s in core.sessions(d)):
            return self._work(lambda progress: core.export_soundcraft(d, progress),
                              lambda files: self._apply(files, f"música {d['soundfile']} {d['file']} editada no SoundCraft"))
        ed = core.edited_files(d)
        if not ed:
            return messagebox.showinfo("Músicas", f"Nenhum arquivo exportado na pasta de trabalho:\n{core.work_dir(d)}",
                                       parent=self)
        if d["layers"] == 2:
            two = [p for p in ed if "2" in os.path.basename(p).replace("camada1", "")]
            one = [p for p in ed if p not in two]
            files = [one[0] if one else ed[0]] + ([two[0]] if two else [])
        else:
            files = [ed[0]]
        self._apply(files, f"música {d['soundfile']} {d['file']} editada no SoundCraft")

    def open_work(self):
        if self.cur is not None:
            os.startfile(core.work_dir(self.cur))


def open_musicas(host, master=None):
    return MusicWindow(host, master)
