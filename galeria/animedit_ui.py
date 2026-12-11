"""Editor de animação: cortar, velocidade, emenda do loop, espelhar e girar; grava no conjunto (actors/<set>.igb)."""
from __future__ import annotations

import os
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import theme as th

from . import core, igb, anim, animedit
from .ui import ModelView, _toplevel, _lbl

EDIT = "(editada)"


class TrimBar(tk.Canvas):
    """Linha do tempo da animação ORIGINAL: alças de início/fim para arrastar, a emenda do loop no fim do trecho e a
    agulha da prévia. Clicar (ou arrastar) fora das alças leva a prévia até aquele tempo.
    on_range(início, fim) enquanto arrasta uma alça; on_seek(t) ao clicar."""

    PAD = 14

    def __init__(self, parent, on_range, on_seek, bg=None):
        super().__init__(parent, height=th.px(70), bg=bg or th.SURFACE, highlightthickness=0, borderwidth=0, cursor="hand2")
        self.on_range, self.on_seek = on_range, on_seek
        self.dur, self.a, self.b, self.blend, self.play = 1.0, 0.0, 1.0, 0.0, None
        self._drag = None
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._motion)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        self.bind("<Motion>", self._hover)

    # ---- coordenadas
    def _x(self, t):
        w = max(self.winfo_width() - 2 * self.PAD, 10)
        return self.PAD + w * (t / max(self.dur, 1e-6))

    def _t(self, x):
        w = max(self.winfo_width() - 2 * self.PAD, 10)
        return min(max((x - self.PAD) / w * self.dur, 0.0), self.dur)

    def set(self, dur=None, a=None, b=None, blend=None, play=None):
        if dur is not None:
            self.dur = max(float(dur), 1e-3)
        if a is not None:
            self.a = float(a)
        if b is not None:
            self.b = float(b)
        if blend is not None:
            self.blend = max(float(blend), 0.0)
        self.play = play if play is not None else self.play
        self.redraw()

    def set_play(self, t):
        self.play = t
        if t is None:   # tocando algo que não é um ponto desta animação (ex.: a sequência de trechos)
            self.delete("play")
            return
        x = self._x(t)
        h = self.winfo_height()
        if self.find_withtag("play"):
            self.coords("play", x, th.px(6), x, h - th.px(4))
        else:
            self.redraw()

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20:
            return
        top, bot = th.px(22), h - th.px(10)
        self.create_rectangle(self._x(0), top, self._x(self.dur), bot, fill=th.mix(th.SURFACE, th.BG, .5), outline=th.LINE)
        # régua: traço a cada 0,1 s, número a cada 0,5 s (ou 1 s nas longas)
        step = 0.1 if self.dur <= 4 else 0.5
        lab = 0.5 if self.dur <= 4 else 1.0
        n = int(self.dur / step + 1e-6)
        for i in range(n + 1):
            t = i * step
            x = self._x(t)
            big = abs(t / lab - round(t / lab)) < 1e-6
            self.create_line(x, top - (th.px(7) if big else th.px(3)), x, top, fill=th.DIM)
            if big:
                self.create_text(x, th.px(8), text=f"{t:g}s", fill=th.DIM, font=th.UI_XS)
        # trecho escolhido + emenda do loop (os últimos 'blend' segundos do trecho, na escala da original)
        xa, xb = self._x(self.a), self._x(self.b)
        self.create_rectangle(xa, top, xb, bot, fill=th.mix(th.ACCENT, th.SURFACE, .55), outline=th.ACCENT)
        if self.blend > 0:
            xm = self._x(max(self.a, self.b - self.blend))
            self.create_rectangle(xm, top, xb, bot, fill=th.mix(th.WARN_SOFT, th.SURFACE, .45), outline="",
                                  stipple="gray50")
            self.create_text((xm + xb) / 2, (top + bot) / 2, text="emenda", fill=th.FG, font=th.UI_XS)
        for x, tag in ((xa, "a"), (xb, "b")):
            self.create_rectangle(x - th.px(3), top - th.px(2), x + th.px(3), bot + th.px(2), fill=th.ACCENT, outline="",
                                  tags=("handle", tag))
        self.create_text(xa + th.px(5), bot - th.px(8), text=f"{self.a:.2f}", anchor="w", fill=th.FG, font=th.UI_XS)
        self.create_text(xb - th.px(5), bot - th.px(8), text=f"{self.b:.2f}", anchor="e", fill=th.FG, font=th.UI_XS)
        if self.play is not None:
            x = self._x(self.play)
            self.create_line(x, th.px(6), x, h - th.px(4), fill=th.WARN_SOFT, width=2, tags="play")

    # ---- mouse
    def _which(self, x):
        da, db = abs(x - self._x(self.a)), abs(x - self._x(self.b))
        near = th.px(8)
        if min(da, db) > near:
            return None
        return "a" if da <= db else "b"

    def _hover(self, e):
        self.configure(cursor="sb_h_double_arrow" if self._which(e.x) else "hand2")

    def _press(self, e):
        self._drag = self._which(e.x) or "seek"
        self._motion(e)

    def _motion(self, e):
        t = round(self._t(e.x) * 30) / 30   # gruda nos quadros (30 por segundo)
        if self._drag == "a":
            self.a = min(t, self.b - 1 / 30)
        elif self._drag == "b":
            self.b = max(t, self.a + 1 / 30)
        elif self._drag == "seek":
            self.on_seek(t)
            return
        else:
            return
        self.redraw()
        self.on_range(self.a, self.b)


class AnimEditor:
    def __init__(self, host, set_path: str, anim_name: str | None = None, owner=None, skin: bytes | None = None,
                 skin_label: str = "", sets: list[str] | None = None):
        """owner: o personagem (os trajes dele dão o esqueleto); ou skin: os bytes de uma skin já escolhida.
        sets: outros conjuntos do personagem para escolher (o set_path é o primeiro aberto)."""
        self.host = host
        self.sets = list(dict.fromkeys([set_path] + list(sets or [])))
        self.fixed_skin = (skin, skin_label or "skin do mannequin") if skin is not None else None
        self.set_path = set_path
        self.target_path = set_path          # onde 'Gravar' grava (um conjunto do personagem, nunca um .igb importado)
        self.imported: set[str] = set()      # .igb individuais trazidos de fora (só servem de origem)
        self._tnames = None                  # cache dos nomes do conjunto de destino: (caminho, mtime, nomes)
        self.owner = owner
        self.proj = owner.proj if owner is not None else host.proj
        self.win = win = _toplevel(host, "Editar animação", 1300, 860)
        th.dialog_header(win, "Editar animação - cortar, repetir, espelhar e girar")
        top = tk.Frame(win, bg=th.BG)
        top.pack(fill="x", padx=12, pady=(8, 4))
        self.set_tag = _lbl(top, "Conjunto:", bg=th.BG)
        self.set_cb = ttk.Combobox(top, state="readonly", width=30, values=self._set_labels())
        self.set_cb.current(0)
        self.set_cb.bind("<<ComboboxSelected>>", lambda e: self._pick_set())
        if len(self.sets) > 1:
            self.set_tag.pack(side="left")
            self.set_cb.pack(side="left", padx=(6, 12))
        self.anim_tag = _lbl(top, "Animação:", bg=th.BG)
        self.anim_tag.pack(side="left")
        self.anim_cb = extras_combo(top, 34)
        self.anim_cb.pack(side="left", padx=6)
        self.anim_cb.bind("<<ComboboxSelected>>", lambda e: self._pick_anim())
        _lbl(top, "Traje:", bg=th.BG).pack(side="left", padx=(12, 0))
        self.skin_cb = ttk.Combobox(top, state="readonly", width=30)
        self.skin_cb.pack(side="left", padx=6)
        self.skin_cb.bind("<<ComboboxSelected>>", lambda e: self._load_skin())
        imp = th.Button(top, text="Importar animação (.igb)...", command=self.import_files)
        imp.pack(side="right")
        th.tooltip(imp, "Abre um .igb de animação solta (como as que os modders distribuem) para ver, editar e gravar "
                        "no conjunto do personagem")
        self.info = _lbl(top, "", "dim", th.UI_S, bg=th.BG)
        self.info.pack(side="left", padx=10)
        body = tk.PanedWindow(win, orient="horizontal", bg=th.BG, sashwidth=6, borderwidth=0)
        body.pack(fill="both", expand=True, padx=12, pady=8)
        mid = tk.Frame(body, bg=th.BG)
        body.add(mid, minsize=th.px(420), width=th.px(860))
        tlf = tk.Frame(mid, bg=th.BG)
        tlf.pack(fill="x", side="bottom", pady=(6, 0))
        _lbl(tlf, "TRECHO DA ORIGINAL: arraste as alças azuis para cortar; clique para ver um quadro. A faixa amarela "
                  "é a emenda do loop.", "dim", th.UI_XS, bg=th.BG).pack(fill="x")
        self.bar = TrimBar(tlf, self._bar_range, self._bar_seek)
        self.bar.pack(fill="x")
        self.view = ModelView(mid, allow_gpu=True)
        self.view.pack(fill="both", expand=True)
        self.view.on_time = lambda prev, t: self.bar.set_play(self._orig_time())
        self.view.mirror.set(False)  # o espelho daqui é o da edição (o da vista espelharia de novo)
        outer = tk.Frame(body, bg=th.PANEL)
        body.add(outer, minsize=th.px(300), width=th.px(360))
        sf = th.ScrollFrame(outer, bg=th.PANEL)
        sf.pack(fill="both", expand=True)
        self.side = side = sf.inner
        self._build_controls(side)
        self.skel = None
        self.skin_data = None
        self.baked = None
        self._job = None
        self.on_saved = None   # quem abriu (ex.: mannequin) recarrega a lista depois de gravar
        self._fill_anims(anim_name)
        self._fill_skins()

    # ---- montar os controles ---------------------------------------------------------
    def _build_controls(self, side):
        def sec(t):
            _lbl(side, t, "accent", th.UI_SB).pack(fill="x", padx=10, pady=(12, 2))

        def row(label, var, lo, hi, step, width=7):
            f = tk.Frame(side, bg=th.PANEL)
            f.pack(fill="x", padx=10, pady=2)
            _lbl(f, label, "fg", th.UI_S).pack(side="left")
            sb = ttk.Spinbox(f, from_=lo, to=hi, increment=step, width=width, textvariable=var, command=self._changed)
            sb.pack(side="right")
            sb.bind("<KeyRelease>", lambda e: self._changed(), add="+")
            return f
        sec("VER")
        self.show = tk.StringVar(value="edit")
        for val, txt in (("edit", "A editada (o que vai ser gravado)"), ("orig", "A original (para marcar o trecho)")):
            th.Radio(side, text=txt, variable=self.show, value=val, command=self._apply_show).pack(anchor="w", padx=10, pady=1)
        sec("TRECHO")
        self.start = tk.StringVar(value="0")
        self.end = tk.StringVar(value="0")
        row("Início (s)", self.start, 0, 600, 0.05)
        row("Fim (s)", self.end, 0, 600, 0.05)
        f = tk.Frame(side, bg=th.PANEL)
        f.pack(fill="x", padx=10, pady=(4, 0))
        th.Button(f, text="Início = agora", command=lambda: self._mark("start")).pack(side="left")
        th.Button(f, text="Fim = agora", command=lambda: self.mark_end()).pack(side="left", padx=6)
        th.Button(f, text="Tudo", command=self._whole).pack(side="left")
        _lbl(side, "Pause a prévia no quadro e use os botões (vale na original e na editada).", "dim", th.UI_XS,
             wraplength=th.px(320)).pack(fill="x", padx=10, pady=(2, 0))
        sec("TEMPO E LOOP")
        self.speed = tk.StringVar(value="1")
        row("Velocidade (1 = normal)", self.speed, 0.1, 5, 0.1)
        self.blend = tk.StringVar(value="0")
        row("Emenda do loop (s)", self.blend, 0, 5, 0.05)
        _lbl(side, "Emenda: os últimos instantes vão se misturando com o começo, para repetir sem tranco.", "dim",
             th.UI_XS, wraplength=th.px(320)).pack(fill="x", padx=10)
        sec("ESPELHAR E GIRAR")
        self.mirror = tk.BooleanVar(value=False)
        th.Check(side, text="Espelhar (direita <-> esquerda)", variable=self.mirror, command=self._changed).pack(
            anchor="w", padx=10, pady=2)
        sec("MOVIMENTO DA RAIZ")
        self.lock_xy = tk.BooleanVar(value=False)
        th.Check(side, text="Parado no lugar (a raiz não anda para frente/lados)", variable=self.lock_xy,
                 command=self._changed).pack(anchor="w", padx=10, pady=2)
        self.lock_z = tk.BooleanVar(value=False)
        th.Check(side, text="Também sem subir/descer (altura fixa)", variable=self.lock_z,
                 command=self._changed).pack(anchor="w", padx=10, pady=2)
        _lbl(side, "Tira da animação o deslocamento do osso raiz (Bip01): o personagem não 'vai para a frente' a cada "
                   "volta do loop. O corpo continua se mexendo normalmente.", "dim", th.UI_XS,
             wraplength=th.px(320)).pack(fill="x", padx=10)
        f = tk.Frame(side, bg=th.PANEL)
        f.pack(fill="x", padx=10, pady=(8, 0))
        _lbl(f, "Girar o corpo (graus)", "fg", th.UI_S).pack(side="left")
        self.yaw_lbl = _lbl(f, "0°", "strong", th.UI_S)
        self.yaw_lbl.pack(side="right")
        self.yaw = tk.DoubleVar(value=0.0)
        ttk.Scale(side, from_=-180, to=180, orient="horizontal", variable=self.yaw,
                  command=lambda v: self._yaw_moved()).pack(fill="x", padx=10)
        f = tk.Frame(side, bg=th.PANEL)
        f.pack(fill="x", padx=10, pady=(2, 0))
        for d in (-90, -45, -15, 15, 45, 90):
            th.Button(f, text=f"{d:+d}", width=th.px(40), command=lambda d=d: self._yaw_add(d)).pack(side="left", padx=1)
        th.Button(f, text="0", width=th.px(30), command=lambda: self._yaw_add(None)).pack(side="left", padx=(6, 0))
        _lbl(side, "Gira o esqueleto inteiro (e o caminho que ele anda) em volta do eixo vertical: depois de "
                   "espelhar, aponte para onde precisa.", "dim", th.UI_XS, wraplength=th.px(320)).pack(fill="x", padx=10)
        sec("JUNTAR TRECHOS")
        _lbl(side, "Monte uma animação nova com pedaços de outras (de qualquer conjunto acima): escolha a animação, "
                   "marque o trecho na linha do tempo e clique em Adicionar. Vazio = só a animação escolhida.",
             "dim", th.UI_XS, wraplength=th.px(320)).pack(fill="x", padx=10)
        self.clips: list[tuple[str, animedit.Clip]] = []   # (rótulo, trecho)
        self.clip_tv = ttk.Treeview(side, columns=("a", "t", "m"), show="headings", height=5, selectmode="browse")
        for c, txt, w in (("a", "Animação", 130), ("t", "Trecho", 110), ("m", "Mistura", 60)):
            self.clip_tv.heading(c, text=txt)
            self.clip_tv.column(c, width=th.px(w), stretch=c == "a")
        self.clip_tv.pack(fill="x", padx=10, pady=(4, 0))
        self.clip_blend = tk.StringVar(value="0.15")
        row("Mistura com o trecho anterior (s)", self.clip_blend, 0, 2, 0.05)
        f = tk.Frame(side, bg=th.PANEL)
        f.pack(fill="x", padx=10, pady=(4, 0))
        th.Button(f, text="Adicionar o trecho", style="Accent.TButton", command=self.add_clip).pack(side="left")
        th.Button(f, text="▲", width=th.px(30), command=lambda: self._move_clip(-1)).pack(side="left", padx=(6, 1))
        th.Button(f, text="▼", width=th.px(30), command=lambda: self._move_clip(1)).pack(side="left", padx=1)
        th.Button(f, text="Tirar", command=self._del_clip).pack(side="left", padx=(6, 0))
        th.Button(f, text="Limpar", command=self._clear_clips).pack(side="left", padx=(6, 0))
        self.follow = tk.BooleanVar(value=True)
        th.Check(side, text="Continuar o caminho (não volta para o lugar de origem)", variable=self.follow,
                 command=self._changed).pack(anchor="w", padx=10, pady=(4, 0))
        self.result = _lbl(side, "", "fg", th.UI_S, wraplength=th.px(320))
        self.result.pack(fill="x", padx=10, pady=(10, 0))
        sec("GRAVAR NO CONJUNTO")
        self.mode = tk.StringVar(value="new")
        th.Radio(side, text="Como animação nova", variable=self.mode, value="new", command=self._name_hint).pack(
            anchor="w", padx=10, pady=1)
        th.Radio(side, text="Substituir a original (com backup)", variable=self.mode, value="replace",
                 command=self._name_hint).pack(anchor="w", padx=10, pady=1)
        f = tk.Frame(side, bg=th.PANEL)
        f.pack(fill="x", padx=10, pady=(4, 0))
        _lbl(f, "Nome:", "fg", th.UI_S).pack(side="left")
        self.new_name = tk.StringVar(value="")
        self.name_entry = ttk.Entry(f, textvariable=self.new_name)
        self.name_entry.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.new_name.trace_add("write", lambda *a: self._name_hint())
        self.name_lbl = _lbl(side, "", "dim", th.UI_XS, wraplength=th.px(320))
        self.name_lbl.pack(fill="x", padx=10, pady=(2, 0))
        th.Button(side, text="Gravar no conjunto", style="Accent.TButton", command=self.save).pack(
            anchor="w", padx=10, pady=(8, 4))
        self.set_lbl = _lbl(side, "", "dim", th.UI_XS, wraplength=th.px(320))
        self.set_lbl.pack(fill="x", padx=10, pady=(0, 10))
        self._set_info()

    # ---- linha do tempo ---------------------------------------------------------------
    def _bar_range(self, a, b):
        self.start.set(f"{a:.3f}")
        self.end.set(f"{b:.3f}")
        self._changed()

    def _bar_seek(self, t):
        v = self.view
        if v.playing:
            v.stop()
        if self.show.get() != "orig":
            e = self._edit()
            if self.clips or not (e.start <= t <= e.end):   # fora do trecho: mostra a original nesse ponto
                self.show.set("orig")
                self._apply_show()
            else:
                t = (t - e.start) / max(e.speed, 0.05)
        t = min(max(t, 0.0), v.cur.duration if v.cur is not None else t)
        v.t = t
        v.time_var.set(t)
        v._show_time()
        v.redraw(fast=True)
        self.bar.set_play(self._orig_time())

    def _sync_bar(self):
        a = self.anims.get(self.cur_name())
        if a is None:
            return
        e = self._edit()
        self.bar.set(dur=a.duration, a=e.start, b=e.end, blend=e.loop_blend * max(e.speed, 0.05),
                     play=self._orig_time() if self.view.cur is not None else 0.0)

    def _pick_set(self):
        self.set_path = self.sets[self.set_cb.current()]
        if not self._is_imported():
            self.target_path = self.set_path
        self._set_info()
        self._fill_anims(None)
        self._load_skin()

    # ---- animações importadas (.igb individual) -------------------------------------------
    @staticmethod
    def _norm(p: str) -> str:
        return os.path.normcase(os.path.abspath(p))

    def _is_imported(self, p: str | None = None) -> bool:
        return self._norm(p or self.set_path) in self.imported

    def _set_labels(self) -> list[str]:
        return [("[importada] " if self._is_imported(p) else "") + os.path.basename(p) for p in self.sets]

    def _set_info(self):
        t = os.path.basename(self.target_path)
        if self._is_imported():
            self.set_lbl.configure(text=f"Grava em: {t}   (origem: {os.path.basename(self.set_path)}, importada)")
        else:
            self.set_lbl.configure(text=f"Grava em: {t}")

    def _target_names(self) -> set[str]:
        p = self.target_path
        try:
            mt = os.path.getmtime(p)
        except OSError:
            return set()
        if not self._tnames or self._tnames[0] != p or self._tnames[1] != mt:
            try:
                names = set(animedit.anim_names(core.read(p)))
            except Exception:  # noqa: BLE001
                names = set()
            self._tnames = (p, mt, names)
        return self._tnames[2]

    def import_files(self):
        """Traz um ou mais .igb de animação solta: viram uma origem na lista 'Conjunto' (dá para ver, editar, juntar
        trechos e gravar no conjunto do personagem)."""
        start = os.path.dirname(self.sets[-1]) if self.sets else None
        paths = filedialog.askopenfilenames(parent=self.win, title="Animação individual (.igb)", initialdir=start,
                                            filetypes=[("Animação IGB", "*.igb"), ("Todos os arquivos", "*.*")])
        if not paths:
            return
        ok, bad = [], []
        for p in paths:
            p = os.path.abspath(p)
            try:
                got = anim.load_animations(core.read(p))
            except Exception as e:  # noqa: BLE001
                bad.append(f"{os.path.basename(p)}: {e}")
                continue
            if not got:
                bad.append(f"{os.path.basename(p)}: nenhuma animação dentro")
                continue
            if self._norm(p) == self._norm(self.target_path) or any(self._norm(p) == self._norm(x) and not self._is_imported(x)
                                                                    for x in self.sets):
                bad.append(f"{os.path.basename(p)}: já é um conjunto aberto aqui")
                continue
            if all(self._norm(p) != self._norm(x) for x in self.sets):
                self.sets.append(p)
            self.imported.add(self._norm(p))
            ok.append(p)
        if bad:
            messagebox.showwarning("Importar animação", "Não importei:\n\n" + "\n".join(bad), parent=self.win)
        if not ok:
            return
        self.set_cb.configure(values=self._set_labels())
        if not self.set_cb.winfo_ismapped():
            self.set_tag.pack(side="left", before=self.anim_tag)
            self.set_cb.pack(side="left", padx=(6, 12), before=self.anim_tag)
        self.set_cb.current(next(i for i, x in enumerate(self.sets) if self._norm(x) == self._norm(ok[0])))
        self._pick_set()
        self.mode.set("new")
        self._name_hint()
        try:
            th.toast(self.win, f"{len(ok)} arquivo(s) importado(s): escolha em 'Conjunto'. Grava em "
                               f"{os.path.basename(self.target_path)}.", kind="ok")
        except Exception:  # noqa: BLE001
            pass

    # ---- dados --------------------------------------------------------------------
    def _fill_anims(self, want):
        try:
            self.anims = anim.load_animations(core.read(self.set_path))
        except Exception as e:  # noqa: BLE001
            self.anims = {}
            messagebox.showerror("Editar animação", f"Não consegui ler {os.path.basename(self.set_path)}: {e}", parent=self.win)
        self.names = sorted(self.anims)
        self.anim_cb.set_values(self.names)
        if self.names:
            self.anim_cb.current(self.names.index(want) if want in self.names else 0)

    def _fill_skins(self):
        ch = self.owner
        self.costumes = []
        if self.fixed_skin is not None:
            self.skin_cb["values"] = [self.fixed_skin[1]]
            self.skin_cb.current(0)
            self._load_skin()
            return
        if ch is not None:
            try:
                st = core.hero(core.book_for(ch).root(), ch.name) or ch.stats
                self.costumes = core.costumes(st)
            except Exception:  # noqa: BLE001
                self.costumes = []
        self.skin_cb["values"] = [core.costume_label(c) for c in self.costumes] or ["(sem skin do dono)"]
        self.skin_cb.current(0)
        self._load_skin()

    def _load_skin(self):
        c = self.costumes[self.skin_cb.current()] if self.costumes else None
        data = self.fixed_skin[0] if self.fixed_skin is not None else None
        if c is not None:
            p = core.skin_path(self.proj, c[1])
            data = core.read(p) if p and os.path.isfile(p) else None
        if data is None:
            self.view.set_model(None, "Sem a skin do dono deste conjunto: o editor precisa do esqueleto do personagem.")
            return
        try:
            self.view.set_model(igb.load_model(data))
            ok = self.view.set_animations(data, [self.set_path])
        except Exception as e:  # noqa: BLE001
            self.view.set_model(None, f"Não consegui abrir a skin: {e}")
            return
        if not ok or self.view.skel is None:
            self.view.set_model(None, "Esta skin não tem esqueleto/pesos (não dá para animar).")
            return
        self.skin_data = data
        self.skel = self.view.skel
        # a lista de animações da prévia mostra só a edição (trocar de animação é na lista de cima)
        v = self.view
        v.anim_cb.configure(values=[EDIT])
        v.anim_cb.current(0)
        v._pick_anim = lambda: None
        self._pick_anim()

    def cur_name(self) -> str | None:
        i = self.anim_cb.current()
        return self.names[i] if 0 <= i < len(self.names) else None

    def _pick_anim(self):
        nm = self.cur_name()
        a = self.anims.get(nm)
        if a is None:
            return
        self.start.set("0")
        self.end.set(f"{a.duration:.3f}")
        if not self.clips:   # montando uma sequência: o nome dela fica
            if self._is_imported():   # importada: sugere o próprio nome (o que o modder deu), se estiver livre
                self.new_name.set(nm if nm not in self._target_names() else nm + "_imp")
            else:
                self.new_name.set(nm + "_ed")
        bones = {b[0] for b in self.skel.bones} if self.skel is not None else set()
        hit = len([n for n in a.tracks if n in bones])
        self.info.configure(text=f"{a.duration:.2f} s · {hit}/{len(a.tracks)} trilhas casam com o esqueleto")
        self._rebake(play=True)

    def _edit(self) -> animedit.Edit:
        def num(v, d):
            try:
                return float(str(v.get()).replace(",", "."))
            except (ValueError, tk.TclError):
                return d
        a = self.anims.get(self.cur_name())
        dur = a.duration if a else 0.0
        return animedit.Edit(start=num(self.start, 0.0), end=min(num(self.end, dur), dur), speed=num(self.speed, 1.0),
                             mirror=bool(self.mirror.get()), yaw=float(self.yaw.get()), loop_blend=num(self.blend, 0.0),
                             lock_root=bool(self.lock_xy.get()), lock_z=bool(self.lock_z.get()))

    # ---- mudanças --------------------------------------------------------------------
    def _changed(self):
        if self._job:
            self.win.after_cancel(self._job)
        self._job = self.win.after(250, self._rebake)

    def _yaw_moved(self):
        self.yaw_lbl.configure(text=f"{self.yaw.get():.0f}°")
        self._changed()

    def _yaw_add(self, d):
        y = 0.0 if d is None else (self.yaw.get() + d + 180.0) % 360.0 - 180.0
        self.yaw.set(round(y))
        self._yaw_moved()

    # ---- juntar trechos ---------------------------------------------------------------
    def add_clip(self):
        a = self.anims.get(self.cur_name())
        if a is None:
            return
        e = self._edit()
        try:
            bl = max(float(self.clip_blend.get().replace(",", ".")), 0.0)
        except ValueError:
            bl = 0.15
        c = animedit.Clip(a, e.start, e.end, e.speed, bl)
        label = f"{self.cur_name()}  ({os.path.splitext(os.path.basename(self.set_path))[0]})"
        self.clips.append((label, c))
        self._fill_clips(len(self.clips) - 1)
        if len(self.clips) == 1:   # o 1º trecho: o nome sugerido vira o de uma animação nova
            self.new_name.set(self.cur_name() + "_combo")
        self._changed()

    def _fill_clips(self, sel=None):
        tv = self.clip_tv
        tv.delete(*tv.get_children())
        for i, (label, c) in enumerate(self.clips):
            end = c.anim.duration if c.end is None else c.end
            tv.insert("", "end", iid=str(i), values=(label, f"{c.start:.2f}-{end:.2f}"
                                                     + (f" ×{c.speed:g}" if abs(c.speed - 1) > 1e-6 else ""),
                                                     "-" if i == 0 else f"{c.blend:g} s"))
        if sel is not None and 0 <= sel < len(self.clips):
            tv.selection_set(str(sel))

    def _sel_clip(self):
        s = self.clip_tv.selection()
        return int(s[0]) if s else None

    def _move_clip(self, d):
        i = self._sel_clip()
        if i is None or not (0 <= i + d < len(self.clips)):
            return
        self.clips[i], self.clips[i + d] = self.clips[i + d], self.clips[i]
        self._fill_clips(i + d)
        self._changed()

    def _del_clip(self):
        i = self._sel_clip()
        if i is None:
            return
        del self.clips[i]
        self._fill_clips(min(i, len(self.clips) - 1))
        self._changed()

    def _clear_clips(self):
        self.clips = []
        self._fill_clips()
        self._changed()

    def _rebake(self, play=False):
        self._job = None
        a = self.anims.get(self.cur_name())
        if self.skel is None or (a is None and not self.clips):
            return
        try:
            if self.clips:
                e = self._edit()
                self.baked = animedit.bake_sequence(self.skel, [c for _, c in self.clips], e,
                                                    self.new_name.get().strip() or "combo", self.follow.get())
            else:
                self.baked = animedit.bake(self.skel, a, self._edit(), self.cur_name())
        except Exception as e:  # noqa: BLE001
            self.baked = None
            self.result.configure(text=f"Não deu: {e}", fg=th.ERR_SOFT)
            return
        self._sync_bar()
        b = self.baked
        self.result.configure(text=(f"Sequência de {len(self.clips)} trecho(s): " if self.clips else "Resultado: ")
                              + f"{b.duration:.2f} s, {len(b.times)} quadros, {len(b.tracks)} ossos.", fg=th.FG)
        self._apply_show(play=play)

    def _apply_show(self, play=False):
        v = self.view
        was = v.playing
        if self.show.get() == "orig":
            a = self.anims.get(self.cur_name())
        else:
            a = self.baked.animation() if self.baked is not None else None
        if a is None:
            return
        v.cur = a
        v.t = min(v.t, a.duration)
        v.scale.configure(to=max(a.duration, 0.01))
        v.time_var.set(v.t)
        v._show_time()
        v.redraw()
        if play and not was:
            v.toggle_play()

    def _orig_time(self) -> float | None:
        """Tempo atual da prévia, na escala da animação original (None: tocando a sequência de trechos)."""
        if self.show.get() == "orig":
            return self.view.t
        if self.clips:
            return None
        e = self._edit()
        return e.start + self.view.t * max(e.speed, 0.05)

    def _mark(self, which):
        t = self._orig_time()
        if t is None:   # tocando a sequência: marque olhando a original
            self.show.set("orig")
            self._apply_show()
            t = self.view.t
        (self.start if which == "start" else self.end).set(f"{t:.3f}")
        self._changed()

    def mark_end(self):
        self._mark("end")

    def _whole(self):
        a = self.anims.get(self.cur_name())
        if a is not None:
            self.start.set("0")
            self.end.set(f"{a.duration:.3f}")
            self._changed()

    # ---- gravar --------------------------------------------------------------------------
    def _shared(self) -> set[str]:
        try:
            import anims as A
            tools = getattr(self.host, "anim_tools", None) or A.AnimTools(self.proj)
            return set(tools.enums(self.proj).values())
        except Exception:  # noqa: BLE001
            return set()

    def _name_hint(self):
        ext = self._is_imported()
        tgt = os.path.basename(self.target_path)
        if self.mode.get() == "replace" and ext:   # importada: o nome diz qual animação do conjunto é substituída
            self.name_entry.configure(state="normal")
            nm = self.new_name.get().strip().lower()
            if nm in self._target_names():
                return self.name_lbl.configure(text=f"Grava no lugar de '{nm}' em {tgt}: os golpes que usam essa "
                                                    "animação passam a tocar a importada.", fg=th.DIM)
            return self.name_lbl.configure(text=f"Digite o nome da animação de {tgt} que vai ser substituída "
                                                f"('{nm}' não existe lá).", fg=th.ERR_SOFT)
        if self.mode.get() == "replace":
            self.name_entry.configure(state="disabled")
            self.name_lbl.configure(text=f"Grava no lugar de '{self.cur_name()}': os golpes que já usam essa animação "
                                         "passam a tocar a editada.", fg=th.DIM)
            return
        self.name_entry.configure(state="normal")
        nm = self.new_name.get().strip().lower()
        if not nm:
            return self.name_lbl.configure(text="", fg=th.DIM)
        if not re.fullmatch(r"[a-z0-9_]+", nm):
            return self.name_lbl.configure(text="Use letras minúsculas, números e _.", fg=th.ERR_SOFT)
        if nm in self._target_names():
            return self.name_lbl.configure(text=f"Já existe em {tgt} (use 'Substituir' ou outro nome).", fg=th.ERR_SOFT)
        if nm not in self._shared():
            return self.name_lbl.configure(text="Fora da tabela shared_anims: fica no arquivo, mas o jogo só toca por nome "
                                                "as animações da tabela (ex.: power_5, idle, attack_light1...).",
                                           fg=th.WARN_SOFT)
        self.name_lbl.configure(text="Nome da tabela shared_anims: o jogo consegue tocar.", fg=th.OK)

    def save(self):
        orig = self.cur_name()
        if self.baked is None or orig is None:
            return
        replace = self.mode.get() == "replace"
        ext = self._is_imported()
        target = self.target_path
        nm = orig if replace and not ext else self.new_name.get().strip().lower()
        if (ext or not replace) and not re.fullmatch(r"[a-z0-9_]+", nm):
            return messagebox.showerror("Editar animação", "Nome inválido: use letras minúsculas, números e _.", parent=self.win)
        if replace and ext and nm not in self._target_names():
            return messagebox.showerror("Editar animação", f"'{nm}' não existe em {os.path.basename(target)}: "
                                        "digite o nome de uma animação de lá, ou grave como animação nova.", parent=self.win)
        e = self._edit()
        seq = bool(self.clips)
        what = (f"{len(self.clips)} trechos juntados ({self.baked.duration:.2f} s)" if seq else
                f"trecho {e.start:.2f}-{e.end:.2f} s, velocidade {e.speed:g}x")
        what = (what
                + (", espelhada" if e.mirror else "") + (f", girada {e.yaw:.0f}°" if abs(e.yaw) > 0.5 else "")
                + (f", emenda {e.loop_blend:g} s" if e.loop_blend > 0 else ""))
        if ext:
            what = f"importada de {os.path.basename(self.set_path)}: " + what
        rel = os.path.basename(target)
        old = nm if replace else orig
        if not messagebox.askyesno("Editar animação", (f"Substituir '{old}' em {rel}" if replace else f"Gravar '{nm}' em {rel}")
                                   + f"?\n\n{what}\n\nO arquivo atual vai para os backups.", parent=self.win):
            return
        try:
            with open(target, "rb") as f:
                data = f.read()
            # de outro arquivo: a animação de origem não está no destino, qualquer uma de lá serve de modelo
            out = animedit.write(data, old, nm, self.baked, replace=replace, fresh=seq or ext)
            if self.proj.owns(target):
                core.write_file(self.proj, target, out)
            else:  # fora do jogo aberto: guarda o anterior como .bak ao lado
                if not os.path.isfile(target + ".bak"):
                    with open(target + ".bak", "wb") as f:
                        f.write(data)
                with open(target, "wb") as f:
                    f.write(out)
        except Exception as ex:  # noqa: BLE001
            return messagebox.showerror("Editar animação", f"Não consegui gravar: {ex}", parent=self.win)
        self._tnames = None
        if ext:   # continua na importada (dá para gravar outra); só o aviso do nome muda
            self._name_hint()
        else:
            self._fill_anims(nm)
            self._load_skin()
        if self.on_saved:
            try:
                self.on_saved()
            except Exception:  # noqa: BLE001
                pass
        msg = f"Animação gravada: {nm} em {rel} ({self.baked.duration:.2f} s)" if self.baked else f"Gravado em {rel}"
        try:
            th.toast(self.win, msg, kind="ok")
        except Exception:  # noqa: BLE001
            pass
        try:
            self.host.status(msg)
        except Exception:  # noqa: BLE001
            pass


def extras_combo(parent, width):
    """Lista com busca (a dos outros módulos) quando existir; senão um Combobox comum."""
    try:
        import extras
        cb = extras.SearchCombo(parent, width=width)
        return cb
    except Exception:  # noqa: BLE001
        cb = ttk.Combobox(parent, state="readonly", width=width)
        cb.set_values = lambda vals: cb.configure(values=vals)
        return cb


def open_editor(host, set_path: str, anim_name: str | None = None, owner=None, skin: bytes | None = None,
                skin_label: str = "", sets: list[str] | None = None):
    return AnimEditor(host, set_path, anim_name, owner, skin, skin_label, sets)
