"""Componentes visuais do Criador de Personagem: cabeçalho de etapa, galeria de personagens com o rosto (HUD),
resumo do personagem-base, cartão de pré-visualização e resumo da revisão.

Só interface (tk puro + cores do theme.py, para abrir rápido e acompanhar o tema claro/escuro).
As miniaturas de HUD são geradas aos poucos (sem travar a janela) e guardadas em creator/cache/huds."""
from __future__ import annotations

import hashlib
import os
import tkinter as tk
from tkinter import ttk

import theme as th

HERE = os.path.dirname(os.path.abspath(__file__))
THUMB_DIR = os.path.join(HERE, "cache", "huds")


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "faint": th.FAINT, "ok": th.OK, "warn": th.WARN_SOFT,
          "err": th.ERR_SOFT, "accent": th.ACCENT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


# ================================================================== miniaturas de HUD
class HudThumbs:
    """Rosto (HUD) de um personagem ou de um arquivo hud_head_*.igb como PhotoImage, gerado aos poucos."""

    def __init__(self, widget):
        self.w = widget
        self.mem: dict[tuple, object] = {}
        self.queue: list = []
        self._job = None

    @staticmethod
    def hud_of(char) -> str | None:
        try:
            from galeria import core
            return core.hud_path(char.proj, char.name, char.skins[0][0]) if char.skins else None
        except Exception:  # noqa: BLE001
            return None

    def _key(self, path, size):
        try:
            st = os.stat(path)
            return (os.path.normcase(path), st.st_mtime_ns, size)
        except OSError:
            return None

    def get(self, path, size):
        """Já pronto (memória ou disco)? Não gera nada aqui."""
        if not path:
            return None
        key = self._key(path, size)
        if key is None:
            return None
        if key in self.mem:
            return self.mem[key]
        f = os.path.join(THUMB_DIR, hashlib.sha1(repr(key).encode()).hexdigest() + ".png")
        if os.path.isfile(f):
            try:
                from PIL import Image, ImageTk
                with Image.open(f) as im:
                    ph = ImageTk.PhotoImage(im.copy())
                self.mem[key] = ph
                return ph
            except Exception:  # noqa: BLE001
                pass
        return None

    def request(self, path, size, cb):
        """cb(photo ou None) quando o rosto estiver pronto (na hora, se já estiver no cache)."""
        ph = self.get(path, size)
        if ph is not None or not path:
            cb(ph)
            return
        self.queue.append((path, size, cb))
        if self._job is None:
            self._job = self.w.after(15, self._work)

    def _work(self):
        self._job = None
        for _ in range(3):   # poucos por vez: a janela continua respondendo
            if not self.queue:
                return
            path, size, cb = self.queue.pop(0)
            ph = self.get(path, size) or self._make(path, size)
            try:
                cb(ph)
            except tk.TclError:
                pass
        if self.queue:
            self._job = self.w.after(15, self._work)

    def _make(self, path, size):
        key = self._key(path, size)
        if key is None:
            return None
        try:
            from PIL import Image, ImageTk
            from galeria import core, igb
            arr = igb.hud_portrait(core.read(path))
            im = Image.fromarray(arr, "RGBA").resize((size, size), Image.LANCZOS)
            os.makedirs(THUMB_DIR, exist_ok=True)
            im.save(os.path.join(THUMB_DIR, hashlib.sha1(repr(key).encode()).hexdigest() + ".png"))
            ph = ImageTk.PhotoImage(im)
            self.mem[key] = ph
            return ph
        except Exception:  # noqa: BLE001
            return None


# ================================================================== cabeçalho de etapa
class StepHeader(tk.Frame):
    """'Etapa 2 de 7' + título + uma frase. O '?' abre a explicação completa só quando a pessoa quiser."""

    def __init__(self, parent):
        super().__init__(parent, bg=th.PANEL)
        top = tk.Frame(self, bg=th.PANEL)
        top.pack(fill="x", padx=18, pady=(12, 0))
        self.count = _lbl(top, "", "accent", th.UI_SB)
        self.count.pack(side="left")
        self.title = _lbl(top, "", "strong", th.H3)
        self.title.pack(side="left", padx=(10, 0))
        self.help = th.IconButton(top, "help", self.toggle, bg=th.PANEL, font=th.ICON)
        self.help.pack(side="left", padx=6)
        th.tooltip(self.help, "Mostrar ou esconder a explicação desta etapa")
        self.sub = _lbl(self, "", "dim", th.UI_S)
        self.sub.pack(fill="x", padx=18, pady=(2, 8))
        self.more = _lbl(self, "", "fg", th.UI_S, wraplength=th.px(860))
        self.bar = ttk.Progressbar(self, mode="determinate", maximum=100)
        self.bar.pack(fill="x", padx=18, pady=(0, 2))
        th.hline(self)
        self._open = False

    def set(self, i: int, total: int, title: str, short: str, long: str):
        self.count.configure(text=f"ETAPA {i + 1} DE {total}")
        self.title.configure(text=title)
        self.sub.configure(text=short)
        self.more.configure(text=long)
        self.bar.configure(value=round((i + 1) / total * 100))
        if self._open:
            self.more.pack(fill="x", padx=18, pady=(0, 8), before=self.bar)

    def toggle(self):
        self._open = not self._open
        if self._open:
            self.more.pack(fill="x", padx=18, pady=(0, 8), before=self.bar)
        else:
            self.more.pack_forget()


# ================================================================== galeria de personagens
class CharGallery(tk.Frame):
    """Cartões com o rosto de cada personagem, busca e filtro de origem. on_pick(personagem)."""

    CARD_W = 232

    def __init__(self, parent, thumbs: HudThumbs, on_pick, origin_of, note_fn=None):
        super().__init__(parent, bg=th.PANEL)
        self.thumbs, self.on_pick, self.origin_of = thumbs, on_pick, origin_of
        self.note_fn = note_fn   # note_fn(origem) -> texto de aviso para essa origem ('' = nenhum)
        top = tk.Frame(self, bg=th.PANEL)
        top.pack(fill="x", pady=(0, 8))
        self.q = tk.StringVar()
        th.SearchEntry(top, self.q, "Procurar personagem (nome ou nome interno)", bg=th.PANEL).pack(fill="x", expand=True)
        self.origin = tk.StringVar(value="")
        self.ob = th.Flow(self)   # filtro de origem numa linha própria (a busca fica com a largura toda)
        self.ob.pack(fill="x", pady=(0, 6))
        self.count = _lbl(self, "", "dim", th.UI_S)
        self.count.pack(fill="x", pady=(0, 4))
        self.note = _lbl(self, "", "dim", th.UI_S, wraplength=th.px(560))
        self.note.bind("<Configure>", lambda e: self.note.configure(wraplength=max(120, e.width - 8)), add="+")
        self.sf = th.ScrollFrame(self, bg=th.PANEL)
        self.sf.pack(fill="both", expand=True)
        self.chars: list = []
        self.cards: dict = {}
        self.sel = None
        self._cols = 0
        self.q.trace_add("write", lambda *a: self._layout(force=True))
        self.sf.canvas.bind("<Configure>", lambda e: self._layout(), add="+")

    def populate(self, chars):
        for w in self.sf.inner.winfo_children():
            w.destroy()
        self.cards = {}
        self.chars = list(chars)
        origins = []
        for c in self.chars:
            o = self.origin_of(c)
            if o not in origins:
                origins.append(o)
        for w in self.ob.winfo_children():
            w.destroy()
        self.ob.items = []
        for o in [""] + origins:  # Flow: se não couber, quebra para a linha de baixo em vez de cortar
            self.ob.add(th.Radio(self.ob, text=o or "Todos", variable=self.origin, value=o,
                                 command=lambda: self._layout(force=True)))
        for c in self.chars:
            self.cards[id(c)] = self._card(c)
        self._layout(force=True)

    def _card(self, c):
        f = tk.Frame(self.sf.inner, bg=th.SURFACE, highlightthickness=2, highlightbackground=th.SURFACE, cursor="hand2")
        img = tk.Label(f, bg=th.SURFACE, width=6, height=3, text=th.glyph("people"), font=th.ICON_L, fg=th.FAINT)
        img.pack(side="left", padx=(8, 6), pady=6)
        txt = tk.Frame(f, bg=th.SURFACE)
        txt.pack(side="left", fill="both", expand=True, pady=6)
        n = tk.Label(txt, text=c.display, bg=th.SURFACE, fg=th.STRONG, font=th.UI_B, anchor="w")
        n.pack(fill="x")
        sub = f"{self.origin_of(c)} · {len(c.skins)} skin(s)"
        s = tk.Label(txt, text=sub, bg=th.SURFACE, fg=th.DIM, font=th.UI_S, anchor="w")
        s.pack(fill="x")
        for w in (f, img, txt, n, s):
            w.bind("<Button-1>", lambda e, c=c: self.pick(c))
            w.bind("<Enter>", lambda e, f=f: f is not self._sel_frame() and f.configure(highlightbackground=th.LINE))
            w.bind("<Leave>", lambda e, f=f: f is not self._sel_frame() and f.configure(highlightbackground=th.SURFACE))
        f._img, f._char = img, c
        self.thumbs.request(self.thumbs.hud_of(c), 52, lambda ph, img=img: ph is not None and img.configure(
            image=ph, width=52, height=52, text=""))
        return f

    def _sel_frame(self):
        return self.cards.get(id(self.sel)) if self.sel is not None else None

    def visible(self):
        q = self.q.get().strip().lower()
        o = self.origin.get()
        return [c for c in self.chars if (not q or q in c.display.lower() or q in c.name.lower())
                and (not o or self.origin_of(c) == o)]

    def _layout(self, force=False):
        w = self.sf.canvas.winfo_width()
        cols = max(1, w // th.px(self.CARD_W))
        if cols == self._cols and not force:
            return
        self._cols = cols
        for f in self.cards.values():
            f.grid_forget()
        vis = self.visible()
        for i, c in enumerate(vis):
            self.cards[id(c)].grid(row=i // cols, column=i % cols, sticky="nsew", padx=4, pady=4)
        for k in range(cols):
            self.sf.inner.grid_columnconfigure(k, weight=1, uniform="cards")
        self.count.configure(text=f"{len(vis)} de {len(self.chars)} personagens" + (" — nenhum com esse nome" if not vis else ""))
        note = self.note_fn(self.origin.get()) if self.note_fn else ""
        self.note.configure(text=note)
        if note and not self.note.winfo_manager():
            self.note.pack(fill="x", pady=(0, 4), before=self.sf)
        elif not note and self.note.winfo_manager():
            self.note.pack_forget()

    def pick(self, c, notify=True):
        old = self._sel_frame()
        if old is not None:
            old.configure(highlightbackground=th.SURFACE)
        self.sel = c
        f = self._sel_frame()
        if f is not None:
            f.configure(highlightbackground=th.ACCENT)
        if notify:
            self.on_pick(c)


# ================================================================== resumo do personagem-base
class CharSummary(tk.Frame):
    """Rosto grande, nome, etiquetas, barras de atributos e a lista de poderes do personagem escolhido."""

    def __init__(self, parent, thumbs: HudThumbs):
        super().__init__(parent, bg=th.PANEL)
        self.thumbs = thumbs
        self.empty = _lbl(self, "Escolha um personagem na galeria.\nEle não é alterado: tudo é copiado com o nome novo.",
                          "dim", th.UI_S, wraplength=th.px(300))
        self.empty.pack(fill="x", padx=12, pady=20)
        self.box = tk.Frame(self, bg=th.PANEL)

    def show(self, c, powers_rows: list[tuple[str, str, str]]):
        self.empty.pack_forget()
        for w in self.box.winfo_children():
            w.destroy()
        self.box.pack(fill="both", expand=True)
        head = tk.Frame(self.box, bg=th.PANEL)
        head.pack(fill="x", padx=12, pady=(4, 8))
        img = tk.Label(head, bg=th.SURFACE, width=10, height=5, text=th.glyph("people"), font=th.ICON_L, fg=th.FAINT)
        img.pack(side="left")
        self.thumbs.request(self.thumbs.hud_of(c), 96, lambda ph: ph is not None and img.configure(
            image=ph, width=96, height=96, text=""))
        t = tk.Frame(head, bg=th.PANEL)
        t.pack(side="left", fill="x", expand=True, padx=12)
        _lbl(t, c.display, "strong", th.H3).pack(fill="x")
        _lbl(t, f"{c.name}  ·  som {c.sounddir or '-'}", "dim", th.UI_S).pack(fill="x")
        chips = tk.Frame(t, bg=th.PANEL)
        chips.pack(fill="x", pady=(6, 0))
        for text, kind in ((f"{len(c.skins)} skin(s)", "info"), (f"{len(powers_rows)} poder(es)", "purple")):
            th.chip(chips, text, kind, bg=th.PANEL).pack(side="left", padx=(0, 6))
        # atributos em barras
        st = tk.Frame(self.box, bg=th.PANEL)
        st.pack(fill="x", padx=12, pady=(0, 8))
        for k, lab in (("body", "Vida"), ("strength", "Força"), ("mind", "Energia")):
            try:
                v = int(c.stats.get(k, "0") or 0)
            except ValueError:
                v = 0
            r = tk.Frame(st, bg=th.PANEL)
            r.pack(fill="x", pady=1)
            _lbl(r, lab, "dim", th.UI_S, width=8).pack(side="left")
            cv = tk.Canvas(r, height=th.px(8), bg=th.SURFACE, highlightthickness=0, width=th.px(160))
            cv.pack(side="left", padx=4)
            cv.create_rectangle(0, 0, th.px(160) * min(v, 15) / 15, th.px(8), fill=th.ACCENT, width=0)
            _lbl(r, str(v), "fg", th.UI_S).pack(side="left")
        _lbl(self.box, "PODERES QUE VÊM JUNTO", "dim", th.H2).pack(fill="x", padx=12, pady=(6, 4))
        sf = th.ScrollFrame(self.box, bg=th.PANEL)
        sf.pack(fill="both", expand=True, padx=8)
        kinds = {"power": ("Poder", "info"), "boost": ("Boost", "ok"), "xtreme": ("Xtreme", "amber")}
        for name, kind, lvl in powers_rows:
            r = tk.Frame(sf.inner, bg=th.PANEL)
            r.pack(fill="x", pady=1)
            lab, ck = kinds.get(kind, (kind, "dim"))
            th.chip(r, lab, ck, bg=th.PANEL).pack(side="left", padx=(4, 8))
            _lbl(r, name, "fg", th.UI_S).pack(side="left")
            _lbl(r, f"nível {lvl}" if lvl and lvl != "?" else "", "faint", th.UI_S).pack(side="right", padx=6)


# ================================================================== cartão "como vai aparecer"
class IdentityCard(tk.Frame):
    """Prévia da identidade: rosto da skin 1, nome exibido e números (atualiza enquanto a pessoa digita)."""

    def __init__(self, parent, thumbs: HudThumbs):
        super().__init__(parent, bg=th.SURFACE, highlightthickness=1, highlightbackground=th.LINE)
        _lbl(self, "COMO VAI APARECER", "dim", th.H2, bg=th.SURFACE).pack(fill="x", padx=14, pady=(12, 6))
        self.thumbs = thumbs
        self.img = tk.Label(self, bg=th.SURFACE, width=12, height=6, text=th.glyph("people"), font=th.ICON_L, fg=th.FAINT)
        self.img.pack(padx=14, anchor="w")
        self.name = _lbl(self, "", "strong", th.H1, bg=th.SURFACE)
        self.name.pack(fill="x", padx=14, pady=(8, 0))
        self.files = _lbl(self, "", "dim", th.MONO_S, bg=th.SURFACE)
        self.files.pack(fill="x", padx=14, pady=(2, 8))
        self.status = tk.Frame(self, bg=th.SURFACE)
        self.status.pack(fill="x", padx=14, pady=(0, 12))
        self._hud = None

    def update_view(self, display, name, num, skins: list[str], hud_path, status: tuple[str, str] | None):
        self.name.configure(text=display or "(sem nome)")
        rng = f"{skins[0]}–{skins[-1]}" if len(skins) > 1 else (skins[0] if skins else "?")
        self.files.configure(text=f"interno: {name or '-'}\nnúmero {num or '?'} · skins {rng}")
        if hud_path != self._hud:
            self._hud = hud_path
            self.thumbs.request(hud_path, 120, lambda ph: ph is not None and self.img.configure(
                image=ph, width=120, height=120, text=""))
        for w in self.status.winfo_children():
            w.destroy()
        if status:
            th.chip(self.status, status[0], status[1], bg=th.SURFACE).pack(side="left")


# ================================================================== resumo da revisão
class ReviewSummary(tk.Frame):
    """O que importa antes de criar: dá para criar? o que falta? e um resumo do personagem."""

    def __init__(self, parent, thumbs: HudThumbs):
        super().__init__(parent, bg=th.PANEL)
        self.thumbs = thumbs

    def show(self, ok: bool, problems: list[tuple[str, list]], warns: list[str], who: dict, counts: list[tuple[str, str]]):
        """problems: [(texto, [(rótulo do botão, ação)])]."""
        for w in self.winfo_children():
            w.destroy()
        st = tk.Frame(self, bg=th.mix(th.PANEL, th.OK if ok else th.ERR, .10), highlightthickness=1,
                      highlightbackground=th.mix(th.PANEL, th.OK if ok else th.ERR, .35))
        st.pack(fill="x", pady=(0, 10))
        bg = st["bg"]
        row = tk.Frame(st, bg=bg)
        row.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(row, text=th.glyph("check" if ok else "error"), font=th.ICON_L, bg=bg,
                 fg=th.OK if ok else th.ERR).pack(side="left")
        _lbl(row, "Pronto para criar" if ok else "Falta resolver antes de criar", "strong", th.H3, bg=bg).pack(side="left", padx=8)
        for text, acts in problems:
            pr = tk.Frame(st, bg=bg)
            pr.pack(fill="x", padx=14, pady=(0, 6))
            _lbl(pr, "•  " + text, "fg", th.UI_S, bg=bg, wraplength=th.px(640)).pack(side="left", fill="x", expand=True)
            for lab, fn in reversed(acts):
                th.Button(pr, text=lab, command=fn).pack(side="right", padx=(6, 0))
        if warns:
            _lbl(st, f"{len(warns)} ponto(s) para conferir depois (detalhes embaixo)", "warn", th.UI_S, bg=bg).pack(
                fill="x", padx=14, pady=(0, 10))
        else:
            tk.Frame(st, bg=bg, height=6).pack()
        # personagem + números
        card = tk.Frame(self, bg=th.SURFACE, highlightthickness=1, highlightbackground=th.LINE)
        card.pack(fill="x")
        img = tk.Label(card, bg=th.SURFACE, width=10, height=5, text=th.glyph("people"), font=th.ICON_L, fg=th.FAINT)
        img.pack(side="left", padx=14, pady=12)
        self.thumbs.request(who.get("hud"), 96, lambda ph: ph is not None and img.configure(image=ph, width=96, height=96, text=""))
        t = tk.Frame(card, bg=th.SURFACE)
        t.pack(side="left", fill="both", expand=True, pady=12)
        _lbl(t, who.get("display", ""), "strong", th.H3, bg=th.SURFACE).pack(fill="x")
        _lbl(t, who.get("line", ""), "dim", th.UI_S, bg=th.SURFACE).pack(fill="x")
        grid = tk.Frame(t, bg=th.SURFACE)
        grid.pack(fill="x", pady=(8, 0))
        for i, (v, lab) in enumerate(counts):
            cell = tk.Frame(grid, bg=th.SURFACE)
            cell.grid(row=0, column=i, sticky="w", padx=(0, 26))
            _lbl(cell, v, "strong", th.H3, bg=th.SURFACE).pack(anchor="w")
            _lbl(cell, lab, "dim", th.UI_S, bg=th.SURFACE).pack(anchor="w")
