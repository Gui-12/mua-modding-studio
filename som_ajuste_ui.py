"""Janela 'Ajustar som': cortar, volume, fades, velocidade e conversão para o formato do jogo, com prévia
"como no jogo" (já codificada em ADPCM) e ida e volta pelo SoundCraft. Usada pelo Editor de áudio ao importar
um arquivo e no botão 'Ajustar...' de um som do banco. Não importa app.py nem audio_ui.py."""
from __future__ import annotations

import os
import tempfile
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np

import theme as th
import som_ajuste as sa
from extras import fit

try:
    import winsound
except ImportError:  # fora do Windows: sem reprodução
    winsound = None

AUDIO_TYPES = [("Áudio", "*.wav *.mp3 *.ogg *.flac *.m4a *.aac *.wma *.aif *.aiff *.opus"),
               ("Vídeo (usa o som)", "*.mp4 *.mkv *.avi *.mov *.webm"), ("Todos", "*.*")]
RATE_CHOICES = [(22050, "22050 Hz  (padrão do jogo)"), (44100, "44100 Hz  (mais nítido, banco 2x maior)"),
                (11025, "11025 Hz  (menor, som abafado)")]
HANDLE = 7  # px de tolerância para pegar uma alça


def _t(sec: float) -> str:
    return f"{sec:.3f}"


class AjusteDialog(tk.Toplevel):
    """Abre modal. Depois de wait_window(): self.result = (pcm int16 mono, taxa) ou None (cancelado).

    x/rate: fonte (float32 mono e sua taxa). name: nome usado na pasta de trabalho do SoundCraft.
    game_rate: taxa inicial para o jogo. note: linha extra de informação (origem)."""

    def __init__(self, master, title: str, x: np.ndarray, rate: int, name: str, ok_text: str = "OK",
                 game_rate: int = sa.DEFAULT_RATE, note: str = ""):
        super().__init__(master)
        self.title(title)
        self.configure(bg=th.PANEL)
        fit(self, 1100, 720, key="som_ajuste", esc=False, maturity="audio.ajustar_som")
        th.dialog_header(self, title, "play", th.PINK)
        self.transient(master)
        self.result = None
        self.name, self.note = name, note
        self.x, self.rate = x.astype(np.float32, copy=False), int(rate)
        self._tmp = tempfile.mkdtemp(prefix="muaajuste_")
        self._play = None  # (inicio_monotonic, amostra_inicial, amostras, taxa_da_reproducao_em_amostras_da_fonte)
        self._drag = None
        self._cache = None  # (chave, pcm) da última renderização
        self.view = (0, len(self.x))

        self.v_start, self.v_end = tk.StringVar(), tk.StringVar()
        self.v_gain = tk.DoubleVar(value=0.0)
        self.v_norm = tk.BooleanVar(value=False)
        self.v_fin, self.v_fout = tk.StringVar(value="0"), tk.StringVar(value="0")
        self.v_speed = tk.StringVar(value="1.00")
        self.sel = [0, len(self.x)]

        bottom = tk.Frame(self, bg=th.PANEL)
        bottom.pack(side="bottom", fill="x", padx=14, pady=(4, 12))
        th.Button(bottom, text="Cancelar", command=self.cancel).pack(side="right")
        th.Button(bottom, text=ok_text, style="Accent.TButton", command=self.ok).pack(side="right", padx=8)
        self.out_lbl = tk.Label(bottom, bg=th.PANEL, fg=th.DIM, font=th.UI_S, anchor="w", justify="left")
        self.out_lbl.pack(side="left", fill="x", expand=True)

        body = tk.Frame(self, bg=th.PANEL)
        body.pack(fill="both", expand=True, padx=14, pady=(8, 0))
        self.src_lbl = tk.Label(body, bg=th.PANEL, fg=th.DIM, font=th.UI_S, anchor="w", justify="left")
        self.src_lbl.pack(fill="x")

        self.wave = tk.Canvas(body, bg=th.BG, height=th.px(190), highlightthickness=0, cursor="crosshair")
        self.wave.pack(fill="x", pady=(6, 2))
        self.wave.bind("<Configure>", lambda e: self.draw())
        self.wave.bind("<ButtonPress-1>", self._press)
        self.wave.bind("<B1-Motion>", self._motion)
        self.wave.bind("<ButtonRelease-1>", self._release)
        self.wave.bind("<Motion>", self._hover)
        self.wave.bind("<Control-MouseWheel>", self._zoom)
        self.wave.bind("<MouseWheel>", self._scroll)
        tk.Label(body, bg=th.PANEL, fg=th.FAINT, font=th.UI_XS, anchor="w",
                 text="Arraste as alças para cortar · arraste no meio para marcar outro trecho · "
                      "Ctrl+roda: zoom · roda: andar · Espaço: ouvir como no jogo").pack(fill="x")

        row = tk.Frame(body, bg=th.PANEL)
        row.pack(fill="x", pady=(8, 2))
        self._lbl(row, "Início (s)").pack(side="left")
        for var in (self.v_start, self.v_end):
            if var is self.v_end:
                self._lbl(row, "Fim (s)").pack(side="left", padx=(14, 0))
            sp = ttk.Spinbox(row, from_=0, to=max(0.001, len(self.x) / self.rate), increment=0.01, width=9,
                             textvariable=var, command=self._times_typed)
            sp.pack(side="left", padx=6)
            sp.bind("<Return>", lambda e: self._times_typed())
            sp.bind("<FocusOut>", lambda e: self._times_typed())
        self.dur_lbl = self._lbl(row, "", fg=th.STRONG)
        self.dur_lbl.pack(side="left", padx=14)
        th.Button(row, text="Tirar silêncio das pontas", command=self.trim_silence).pack(side="left", padx=4)
        th.Button(row, text="Tudo", command=self.select_all).pack(side="left", padx=4)
        th.Button(row, text="Zoom no trecho", command=self.zoom_sel).pack(side="left", padx=4)
        th.Button(row, text="Ver tudo", command=self.zoom_all).pack(side="left", padx=4)

        g = tk.Frame(body, bg=th.PANEL)
        g.pack(fill="x", pady=(10, 4))
        self._lbl(g, "Volume").grid(row=0, column=0, sticky="w")
        ttk.Scale(g, from_=-24, to=24, orient="horizontal", variable=self.v_gain, length=th.px(300),
                  command=lambda v: self._gain_moved()).grid(row=0, column=1, sticky="w", padx=8)
        self.gain_lbl = self._lbl(g, "0.0 dB", fg=th.STRONG, width=8)
        self.gain_lbl.grid(row=0, column=2, sticky="w")
        th.Button(g, text="0 dB", command=lambda: (self.v_gain.set(0.0), self._gain_moved())).grid(row=0, column=3, padx=4)
        th.Check(g, text="Normalizar (pico em -1 dB)", variable=self.v_norm, command=self.refresh).grid(
            row=0, column=4, sticky="w", padx=14)

        r1 = tk.Frame(g, bg=th.PANEL)
        r1.grid(row=1, column=0, columnspan=5, sticky="w", pady=(8, 0))
        for text, var, lo, hi, inc, tip in (
                ("Fade in (ms)", self.v_fin, 0, 5000, 10, "tira o estalo no começo (10 a 30 ms costuma bastar)"),
                ("Fade out (ms)", self.v_fout, 0, 5000, 10, "tira o estalo / faz o som sumir aos poucos no fim"),
                ("Velocidade", self.v_speed, 0.5, 2.0, 0.05,
                 "1.00 = normal · acima de 1 fica mais rápido e agudo, abaixo mais lento e grave")):
            lb = self._lbl(r1, text)
            lb.pack(side="left", padx=(0 if text.startswith("Fade in") else 18, 0))
            sp = ttk.Spinbox(r1, from_=lo, to=hi, increment=inc, width=7, textvariable=var, command=self.refresh)
            sp.pack(side="left", padx=6)
            sp.bind("<Return>", lambda e: self.refresh())
            sp.bind("<FocusOut>", lambda e: self.refresh())
            th.tooltip(lb, tip)
            th.tooltip(sp, tip)
        self._lbl(r1, "Taxa no jogo").pack(side="left", padx=(18, 0))
        labels = [l for _, l in RATE_CHOICES]
        if game_rate not in [r for r, _ in RATE_CHOICES]:
            labels.append(f"{game_rate} Hz  (a do som original)")
        self.rates = [r for r, _ in RATE_CHOICES] + ([game_rate] if len(labels) > len(RATE_CHOICES) else [])
        self.rate_cb = ttk.Combobox(r1, state="readonly", values=labels, width=36)
        self.rate_cb.current(self.rates.index(game_rate))
        self.rate_cb.pack(side="left", padx=6)
        self.rate_cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        th.tooltip(self.rate_cb, "sempre mono · 16 bits → IMA ADPCM 4 bits (o formato dos sons do jogo)")

        bar = th.ActionBar(body)
        bar.pack(fill="x", pady=(6, 0), before=row)  # logo abaixo da onda (ouvir é o que mais se usa)
        bar.primary("Ouvir como no jogo", self.play_game, tip="Toca o trecho já convertido (ADPCM, taxa do jogo) — Espaço")
        bar.secondary("Ouvir original", self.play_source, tip="Toca o trecho marcado da fonte, sem conversão")
        bar.secondary("Parar", self.stop)
        bar.more([("Exportar WAV como fica no jogo...", self.export),
                  ("Trocar a fonte por outro arquivo...", self.replace_source), None,
                  ("Abrir no SoundCraft", self.soundcraft_open),
                  ("Trazer do SoundCraft", self.soundcraft_back),
                  ("Recomeçar a sessão do SoundCraft", self.soundcraft_reset),
                  ("Abrir a pasta de trabalho", lambda: os.startfile(sa.work_dir(self.name)))])
        self.msg = tk.Label(body, bg=th.PANEL, fg=th.DIM, font=th.UI_S, anchor="w", justify="left",
                            wraplength=th.px(1040))
        self.msg.pack(fill="x", pady=(4, 0), before=row)

        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.bind("<Escape>", lambda e: self.cancel())
        self.bind("<space>", lambda e: None if isinstance(e.widget, (ttk.Spinbox, ttk.Entry, tk.Entry)) else self.play_game())
        self._sync_sel_vars()
        self.refresh()
        if winsound is None:
            self.msg.configure(text="Reprodução indisponível neste sistema; cortar e converter funcionam.")
        self.grab_set()
        self.focus_set()

    # ------------------------------------------------------------ util
    def _lbl(self, parent, text, fg=None, font=None, **kw):
        return tk.Label(parent, text=text, bg=th.PANEL, fg=fg or th.FG, font=font or th.UI, anchor="w", **kw)

    def _float(self, var, default=0.0, lo=None, hi=None) -> float:
        try:
            v = float(str(var.get()).replace(",", "."))
        except ValueError:
            v = default
        if lo is not None:
            v = max(lo, v)
        if hi is not None:
            v = min(hi, v)
        return v

    def ajuste(self) -> sa.Ajuste:
        return sa.Ajuste(start=self.sel[0], end=self.sel[1], gain_db=round(self.v_gain.get() * 2) / 2,
                         normalize=self.v_norm.get(), fade_in_ms=self._float(self.v_fin, 0, 0, 60000),
                         fade_out_ms=self._float(self.v_fout, 0, 0, 60000),
                         speed=self._float(self.v_speed, 1.0, 0.25, 4.0), rate=self.rates[max(0, self.rate_cb.current())])

    def render(self) -> np.ndarray:
        a = self.ajuste()
        key = (id(self.x), a.start, a.end, a.gain_db, a.normalize, a.fade_in_ms, a.fade_out_ms, a.speed, a.rate)
        if self._cache is None or self._cache[0] != key:
            self.configure(cursor="watch")
            self.update_idletasks()
            try:
                self._cache = (key, a.render(self.x, self.rate))
            finally:
                self.configure(cursor="")
        return self._cache[1]

    # ------------------------------------------------------------ informação
    def refresh(self):
        a = self.ajuste()
        n = self.sel[1] - self.sel[0]
        src_s = len(self.x) / self.rate if self.rate else 0
        self.src_lbl.configure(text=(
            (self.note + "\n" if self.note else "") +
            f"Fonte: {src_s:.2f} s · {self.rate} Hz · pico {sa.peak_db(self.x):.1f} dB"))
        out_s = n / self.rate / (a.speed or 1)
        out_n = int(out_s * a.rate)
        self.dur_lbl.configure(text=f"trecho: {n / self.rate:.3f} s")
        txt = f"No jogo: mono · {a.rate} Hz · IMA ADPCM 4 bits · {out_s:.2f} s · ~{sa.adpcm_kb(out_n):.0f} KB"
        warn = []
        if a.clipping(self.x):
            warn.append("o volume passa do máximo e vai distorcer: baixe o volume ou use Normalizar")
        if out_s > 30:
            warn.append("som longo (banco grande); música de fase fica no módulo Músicas")
        if n <= 0:
            warn.append("trecho vazio")
        self.out_lbl.configure(text=txt + ("   ·   " + " · ".join(warn) if warn else ""),
                               fg=th.WARN_SOFT if warn else th.DIM)
        self.draw()

    def _gain_moved(self):
        g = round(self.v_gain.get() * 2) / 2
        self.gain_lbl.configure(text=f"{g:+.1f} dB")
        if self.v_norm.get() and g:
            self.v_norm.set(False)
        self.refresh()

    # ------------------------------------------------------------ desenho
    def _x_of(self, s: int) -> float:
        w = max(10, self.wave.winfo_width())
        v0, v1 = self.view
        return (s - v0) / max(1, v1 - v0) * w

    def _s_of(self, px: float) -> int:
        w = max(10, self.wave.winfo_width())
        v0, v1 = self.view
        return int(round(v0 + px / w * (v1 - v0)))

    def draw(self):
        c = self.wave
        c.delete("all")
        w, h = max(10, c.winfo_width()), max(40, c.winfo_height())
        mid = h / 2
        v0, v1 = self.view
        lo, hi = sa.peaks(self.x[v0:v1], w)
        a = self.ajuste()
        mult = 1.0
        if a.normalize:
            p = float(np.abs(self.x[self.sel[0]:self.sel[1]]).max()) if self.sel[1] > self.sel[0] else 0
            mult = (10 ** (a.norm_db / 20)) / p if p > 1e-9 else 1.0
        elif a.gain_db:
            mult = 10 ** (a.gain_db / 20)
        xs, xe = self._x_of(self.sel[0]), self._x_of(self.sel[1])
        c.create_rectangle(xs, 0, xe, h, fill=th.mix(th.BG, th.ACCENT, .12), width=0)
        c.create_line(0, mid, w, mid, fill=th.mix(th.BG, th.FG, .15))
        for k in (0.5, 1.0):  # guias de -6 dB e 0 dB
            for y in (mid - k * (mid - 6), mid + k * (mid - 6)):
                c.create_line(0, y, w, y, fill=th.mix(th.BG, th.ERR_SOFT if k == 1 else th.FG, .25 if k == 1 else .08))
        amp = mid - 6
        fin = int(self.rate * a.fade_in_ms / 1000)
        fout = int(self.rate * a.fade_out_ms / 1000)
        for i in range(w):
            s = self._s_of(i)
            inside = self.sel[0] <= s < self.sel[1]
            g = mult if inside else 1.0
            if inside and fin > 1 and s - self.sel[0] < fin:
                g *= ((s - self.sel[0]) / fin) ** 2
            if inside and fout > 1 and self.sel[1] - s < fout:
                g *= ((self.sel[1] - s) / fout) ** 2
            top, bot = hi[i] * g, lo[i] * g
            col = (th.ERR_SOFT if max(top, -bot) > 1.0 else th.ACCENT) if inside else th.FAINT
            c.create_line(i, mid - min(1, top) * amp, i, mid - max(-1, bot) * amp + 1, fill=col)
        for xx, tag in ((xs, "start"), (xe, "end")):
            c.create_line(xx, 0, xx, h, fill=th.PINK, width=2)
            tri = (xx, 0, xx + (9 if tag == "start" else -9), 0, xx, 11)
            c.create_polygon(*tri, fill=th.PINK, outline="")
        # régua
        span = (v1 - v0) / self.rate
        step = next((s for s in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 30, 60) if span / s <= 12), 120)
        t = np.ceil(v0 / self.rate / step) * step
        while t * self.rate < v1:
            px = self._x_of(int(t * self.rate))
            c.create_line(px, h - 6, px, h, fill=th.DIM)
            c.create_text(px + 3, h - 4, anchor="sw", text=f"{t:g}s", fill=th.DIM, font=th.UI_XS)
            t += step
        self._draw_needle()

    def _draw_needle(self):
        c = self.wave
        c.delete("needle")
        if self._play is not None:
            t0, s0, n, per_s = self._play
            pos = s0 + (time.monotonic() - t0) * per_s
            if pos < s0 + n:
                px = self._x_of(int(pos))
                c.create_line(px, 0, px, c.winfo_height(), fill=th.STRONG, width=1, tags="needle")

    # ------------------------------------------------------------ mouse
    def _hover(self, e):
        near = min(abs(e.x - self._x_of(self.sel[0])), abs(e.x - self._x_of(self.sel[1]))) <= HANDLE
        self.wave.configure(cursor="sb_h_double_arrow" if near else "crosshair")

    def _press(self, e):
        xs, xe = self._x_of(self.sel[0]), self._x_of(self.sel[1])
        if abs(e.x - xs) <= HANDLE and abs(e.x - xs) <= abs(e.x - xe):
            self._drag = ("start", None)
        elif abs(e.x - xe) <= HANDLE:
            self._drag = ("end", None)
        else:
            self._drag = ("new", self._clamp(self._s_of(e.x)), tuple(self.sel))

    def _clamp(self, s: int) -> int:
        return max(0, min(len(self.x), s))

    def _motion(self, e):
        if not self._drag:
            return
        s = self._clamp(self._s_of(e.x))
        kind, anchor = self._drag[:2]
        if kind == "start":
            self.sel[0] = min(s, self.sel[1] - 1)
        elif kind == "end":
            self.sel[1] = max(s, self.sel[0] + 1)
        else:
            self.sel = [min(anchor, s), max(anchor, s)]
        self._sync_sel_vars()
        self.draw()

    def _release(self, e):
        if self._drag and self._drag[0] == "new" and self._drag[2:] and self.sel[1] - self.sel[0] < max(2, self.rate // 200):
            self.sel = list(self._drag[2])  # clique simples (sem arrastar): não muda o corte
        if self._drag and self.sel[1] <= self.sel[0]:
            self.sel[1] = min(len(self.x), self.sel[0] + 1)
        self._drag = None
        self._sync_sel_vars()
        self.refresh()

    def _zoom(self, e):
        v0, v1 = self.view
        center = self._s_of(e.x)
        f = 0.7 if e.delta > 0 else 1 / 0.7
        span = int(min(len(self.x), max(self.rate // 50, (v1 - v0) * f)))
        a = int(center - (center - v0) * span / max(1, v1 - v0))
        a = max(0, min(len(self.x) - span, a))
        self.view = (a, a + span)
        self.draw()

    def _scroll(self, e):
        v0, v1 = self.view
        span = v1 - v0
        if span >= len(self.x):
            return
        d = int(span * 0.15) * (-1 if e.delta > 0 else 1)
        a = max(0, min(len(self.x) - span, v0 + d))
        self.view = (a, a + span)
        self.draw()

    def zoom_sel(self):
        n = self.sel[1] - self.sel[0]
        m = max(self.rate // 100, n // 10)
        self.view = (max(0, self.sel[0] - m), min(len(self.x), self.sel[1] + m))
        self.draw()

    def zoom_all(self):
        self.view = (0, len(self.x))
        self.draw()

    # ------------------------------------------------------------ corte
    def _sync_sel_vars(self):
        self.v_start.set(_t(self.sel[0] / self.rate))
        self.v_end.set(_t(self.sel[1] / self.rate))

    def _times_typed(self):
        a = self._clamp(int(round(self._float(self.v_start, 0, 0) * self.rate)))
        b = self._clamp(int(round(self._float(self.v_end, len(self.x) / self.rate, 0) * self.rate)))
        if b <= a:
            b = min(len(self.x), a + 1)
        self.sel = [a, b]
        self._sync_sel_vars()
        self.refresh()

    def trim_silence(self):
        a, b = sa.silence_bounds(self.x[self.sel[0]:self.sel[1]], self.rate)
        if b > a:
            self.sel = [self.sel[0] + a, self.sel[0] + b]
        self._sync_sel_vars()
        self.refresh()
        self.msg.configure(text="Silêncio das pontas removido (abaixo de -45 dB, com 15 ms de folga).", fg=th.DIM)

    def select_all(self):
        self.sel = [0, len(self.x)]
        self._sync_sel_vars()
        self.refresh()

    # ------------------------------------------------------------ ouvir
    def _play_pcm(self, pcm: np.ndarray, rate: int, src_start: int, src_len: int):
        if winsound is None:
            return
        self.stop()
        p = os.path.join(self._tmp, f"ouvir_{int(time.time() * 1000)}.wav")
        sa.write_wav(p, pcm, rate)
        winsound.PlaySound(p, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        dur = len(pcm) / rate if rate else 0
        self._play = (time.monotonic(), src_start, src_len, src_len / dur if dur else 0)
        self._tick()

    def _tick(self):
        if self._play is None or not self.winfo_exists():
            return
        t0, s0, n, per_s = self._play
        if (time.monotonic() - t0) * per_s >= n:
            self._play = None
            self._draw_needle()
            return
        self._draw_needle()
        self.after(30, self._tick)

    def play_game(self):
        try:
            pcm = self.render()
            a = self.ajuste()
            self._play_pcm(sa.as_in_game(pcm), a.rate, self.sel[0], self.sel[1] - self.sel[0])
        except Exception as e:  # noqa: BLE001
            self.msg.configure(text=f"Não foi possível tocar: {e}", fg=th.ERR_SOFT)

    def play_source(self):
        seg = self.x[self.sel[0]:self.sel[1]]
        self._play_pcm((np.clip(seg, -1, 1) * 32767).astype(np.int16), self.rate, self.sel[0], len(seg))

    def stop(self):
        self._play = None
        if winsound is not None:
            winsound.PlaySound(None, 0)
        if self.winfo_exists():
            self._draw_needle()

    # ------------------------------------------------------------ arquivos
    def export(self):
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".wav", initialfile=self.name.split("/")[-1] + ".wav",
                                         filetypes=[("WAV", "*.wav")])
        if not p:
            return
        sa.write_wav(p, sa.as_in_game(self.render()), self.ajuste().rate)
        self.msg.configure(text=f"Gravado como fica no jogo: {p}", fg=th.OK)

    def set_source(self, x: np.ndarray, rate: int, why: str):
        self.x, self.rate = x.astype(np.float32, copy=False), int(rate)
        self.sel, self.view, self._cache = [0, len(self.x)], (0, len(self.x)), None
        self._sync_sel_vars()
        self.refresh()
        self.msg.configure(text=why, fg=th.OK)

    def replace_source(self):
        p = filedialog.askopenfilename(parent=self, filetypes=AUDIO_TYPES)
        if not p:
            return
        try:
            x, r = sa.load_file(p)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Ajustar som", str(e), parent=self)
        self.note = f"Arquivo: {p}"
        self.set_source(x, r, f"Fonte trocada por {os.path.basename(p)} (corte e fades voltaram ao começo).")

    def soundcraft_open(self):
        if not sa.soundcraft_ready():
            d = sa.work_dir(self.name)
            sa.write_wav(os.path.join(d, "original.wav"), (np.clip(self.x, -1, 1) * 32767).astype(np.int16), self.rate)
            os.startfile(d)
            return self.msg.configure(fg=th.WARN_SOFT, text=(
                "SoundCraft não está em tools/SoundCraft/app: abri a pasta com original.wav. Edite em qualquer programa, "
                "salve um WAV nessa pasta e use 'Trocar a fonte por outro arquivo...'."))
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            sess = sa.open_in_soundcraft(self.name, self.x, self.rate)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("SoundCraft", str(e), parent=self)
        finally:
            self.configure(cursor="")
        self.msg.configure(fg=th.OK, text=(
            f"SoundCraft aberto ({os.path.basename(sess)}). Edite, SALVE a sessão (Ctrl+S) e clique em "
            "'Trazer do SoundCraft'. A sessão fica guardada: abrir de novo continua de onde parou."))

    def soundcraft_back(self):
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            wav = sa.bring_from_soundcraft(self.name)
            x, r = sa.load_file(wav)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("SoundCraft", str(e), parent=self)
        finally:
            self.configure(cursor="")
        self.set_source(x, r, "Áudio trazido do SoundCraft. Ajuste o corte/volume se quiser e confirme.")

    def soundcraft_reset(self):
        if messagebox.askyesno("SoundCraft", "Apagar a sessão do SoundCraft deste som? A próxima abertura começa do "
                                             "áudio atual desta janela.", parent=self):
            sa.forget_soundcraft(self.name)
            self.msg.configure(text="Sessão apagada.", fg=th.DIM)

    # ------------------------------------------------------------ fechar
    def ok(self):
        if self.sel[1] - self.sel[0] <= 0:
            return messagebox.showerror("Ajustar som", "O trecho está vazio.", parent=self)
        try:
            self.result = (self.render(), self.ajuste().rate)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Ajustar som", str(e), parent=self)
        self._close()

    def cancel(self):
        self.result = None
        self._close()

    def _close(self):
        self.stop()
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


def ajustar(master, title, x, rate, name, ok_text="OK", game_rate=sa.DEFAULT_RATE, note=""):
    """Abre a janela, espera fechar e devolve (pcm int16, taxa) ou None."""
    d = AjusteDialog(master, title, x, rate, name, ok_text, game_rate, note)
    master.wait_window(d)
    return d.result
