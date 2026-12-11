"""Janela "Criar mannequin": escolher traje, animação e quadro, virar o personagem e gravar o mannequin."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import numpy as np
from PIL import Image

import theme as th
import extras

from . import core, igb, anim, stage
from . import mannequin as MQ
from .ui import ModelView, IgbViewer, _toplevel, _lbl, _after_change


def _bolt_file() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bolton_ajustes.json")


def _bolt_saved() -> dict:
    import json
    try:
        with open(_bolt_file(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _bolt_save(d: dict):
    import json
    with open(_bolt_file(), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)


def _pose_file() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pose_presets.json")


def _pose_presets() -> dict:
    import json
    try:
        with open(_pose_file(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _pose_presets_save(d: dict):
    import json
    with open(_pose_file(), "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)


class _Section(tk.Frame):
    """Seção recolhível do painel: cabeçalho clicável (▾/▸ + título) e corpo que aparece/some."""
    _state: dict[str, bool] = {}

    def __init__(self, parent, title, open_=True, summary=None):
        super().__init__(parent, bg=th.PANEL)
        self.title = title
        self.open = _Section._state.get(title, open_)
        self.head = tk.Frame(self, bg=th.PANEL, cursor="hand2")
        self.head.pack(fill="x")
        self.lbl = _lbl(self.head, "", "accent", th.UI_SB)
        self.lbl.pack(side="left", pady=4)
        tk.Frame(self, bg=th.LINE, height=1).pack(fill="x")
        self.body = tk.Frame(self, bg=th.PANEL)
        for w in (self.head, self.lbl):
            w.bind("<Button-1>", lambda e: self.toggle())
        self._paint()

    def _paint(self):
        self.lbl.configure(text=("▾  " if self.open else "▸  ") + self.title)
        if self.open:
            self.body.pack(fill="x", padx=4, pady=(8, 4))
        else:
            self.body.pack_forget()

    def toggle(self, to=None):
        self.open = (not self.open) if to is None else to
        _Section._state[self.title] = self.open
        self._paint()


class MannequinMaker:
    """Congela a skin num quadro de animação, vira para o lado que quiser e grava como o mannequin do personagem."""

    def __init__(self, host, book=None, name: str | None = None, skin_path: str | None = None):
        """Com book+name: o personagem instalado (trajes do herostat). Com skin_path: qualquer skin solta (.igb),
        sem depender de personagem instalado."""
        self.host, self.book, self.name = host, book, name
        self.skin_file = skin_path
        self.proj = book.proj if book is not None else host.proj
        if skin_path:
            stem = os.path.splitext(os.path.basename(skin_path))[0]
            self.stats = None
            self.costumes = [(1, stem, "arquivo")]
            root = os.path.dirname(os.path.dirname(os.path.abspath(skin_path)))
            self.dest = (os.path.join(root, "ui", "models", "mannequin", core.mannequin_id(stem) + ".igb")
                         if stem.isdigit() and len(stem) >= 3 else None)
            disp = os.path.basename(skin_path)
        else:
            self.stats = core.hero(book.root(), name)
            core.need(self.stats is not None, f"Personagem não encontrado: {name}")
            self.costumes = core.costumes(self.stats)
            core.need(self.costumes, "Este personagem não tem número de skin no herostat.")
            self.dest = core.mannequin_path(self.proj, self.stats)
            disp = self.stats.get("charactername", name)
        self.win = win = _toplevel(host, f"Criar mannequin - {disp}", 1180, 820)
        th.dialog_header(win, "Criar mannequin (pose da tela de seleção)")
        top = tk.Frame(win, bg=th.BG)
        top.pack(fill="x", padx=12, pady=(8, 4))
        _lbl(top, "Corpo (traje):", bg=th.BG).pack(side="left")
        self.skin_cb = ttk.Combobox(top, state="readonly", width=40, values=[core.costume_label(c) for c in self.costumes])
        self.skin_cb.pack(side="left", padx=6)
        self.skin_cb.current(0)
        self.skin_cb.bind("<<ComboboxSelected>>", lambda e: self.load())
        th.Button(top, text="Importar .igb...", command=self.import_igb).pack(side="left", padx=(0, 6))
        self.imported: str | None = None   # .igb escolhido à mão (skin ou mannequin pronto)
        self.static_model = False          # malha sem pesos de osso: só tamanho, giro e posição
        th.Button(top, text="Exportar .igb...", command=self.export).pack(side="right")
        th.Button(top, text="Mannequin atual", command=self.open_current).pack(side="right", padx=(0, 16))
        th.Button(top, text="Como a câmera do menu vê", command=self.menu_view).pack(side="right", padx=6)
        th.Button(top, text="Salvar mannequin", style="Accent.TButton", command=self.save).pack(side="right", padx=6)
        line = tk.Frame(win, bg=th.BG)
        line.pack(fill="x", padx=12)
        self.dest_lbl = _lbl(line, "", "dim", th.UI_S, bg=th.BG)
        self.dest_lbl.pack(side="left")
        self._show_dest()
        self.status = _lbl(line, "", "dim", th.UI_S, bg=th.BG)
        self.status.pack(side="right")
        body = tk.Frame(win, bg=th.BG)
        body.pack(fill="both", expand=True, padx=12, pady=8)
        outer = tk.Frame(body, bg=th.PANEL, width=th.px(350))
        outer.pack(side="right", fill="y", padx=(8, 0))
        outer.pack_propagate(False)
        sf = th.ScrollFrame(outer, bg=th.PANEL)  # painel rola quando a tela é baixa
        sf.pack(fill="both", expand=True)
        side = sf.inner
        self.view = ModelView(body, allow_gpu=True)
        self.view.pack(side="left", fill="both", expand=True)
        self.view.post_fn = self._adjust
        self.view.overlay_fn = self._grid
        self.view.overlay_gpu = self._grid_gpu
        self.view.drag_hook = self
        self._gdrag = None
        self.view.canvas.bind("<Motion>", self._hover, add="+")
        self.show_grid = tk.BooleanVar(value=True)
        # ---- painel: seções recolhíveis (o essencial aberto, o avançado fechado)
        self.bolt_all: list[dict] | None = None   # boltons do powerstyle/herostat
        self.bolt_on: set[int] = set()
        self.bolt_models: list[dict] = []          # os marcados, com o modelo carregado
        self.front = tk.BooleanVar(value=True)
        self.floor = tk.BooleanVar(value=True)
        self.animated = tk.BooleanVar(value=False)
        self.yaw = tk.DoubleVar(value=0.0)
        self.bones_on = tk.BooleanVar(value=False)
        self.bone_rot: dict = {}        # giros feitos à mão: {osso: matriz 3x3 no espaço do osso}
        self._bone_sel: str | None = None
        self._bone_ver = 0
        self._joints = None             # (posições na tela, mundo de cada osso) do último quadro
        self.sections: dict[str, _Section] = {}

        def section(key, title, open_=True):
            sec = _Section(side, title, open_, summary=lambda: "")
            sec.pack(fill="x", padx=8, pady=(8, 0))
            self.sections[key] = sec
            return sec.body

        def hint(parent, text):
            _lbl(parent, text, "dim", th.UI_XS, wraplength=th.px(290)).pack(fill="x", pady=(2, 0))

        # 1) POSE ------------------------------------------------------------------
        b1 = section("pose", "POSE")
        hint(b1, "Escolha a animação embaixo da prévia, pause e arraste até o quadro.")
        r1 = tk.Frame(b1, bg=th.PANEL)
        r1.pack(fill="x", pady=(6, 0))
        th.Button(r1, text="Mais animações...", command=self.add_set).pack(side="left")
        th.Button(r1, text="Editar animação...", command=self.edit_anim).pack(side="left", padx=6)
        for txt, var, cmd in (("Olhar para a frente do jogo", self.front, self.view.redraw),
                              ("Pés no chão", self.floor, self.view.redraw),
                              ("Espelhar (braço direito vira esquerdo)", self.view.mirror, self.view.redraw),
                              ("Gravar animado (toca em loop no menu)", self.animated, self._on_animated)):
            th.Check(b1, text=txt, variable=var, command=cmd).pack(anchor="w", pady=(5, 0))
        th.Check(b1, text="Mexer os ossos (avançado)", variable=self.bones_on,
                 command=self._on_bones).pack(anchor="w", pady=(8, 0))
        self.bone_box = tk.Frame(b1, bg=th.PANEL)
        bb = self.bone_box
        hint(bb, "Clique numa junta (ponto amarelo) na prévia e gire pelos anéis X/Y/Z. Os ossos de baixo "
                 "acompanham. Vale para a pose parada e para o animado.")
        r = tk.Frame(bb, bg=th.PANEL)
        r.pack(fill="x", pady=(6, 0))
        _lbl(r, "Osso:", "dim", th.UI_S, bg=th.PANEL).pack(side="left")
        self.bone_cb = ttk.Combobox(r, state="readonly", width=24)
        self.bone_cb.pack(side="left", padx=6, fill="x", expand=True)
        self.bone_cb.bind("<<ComboboxSelected>>", lambda e: self._pick_bone_cb())
        r = tk.Frame(bb, bg=th.PANEL)
        r.pack(fill="x", pady=(6, 0))
        th.Button(r, text="Zerar osso", command=self._bone_reset).pack(side="left")
        th.Button(r, text="Zerar todos", command=self._bone_reset_all).pack(side="left", padx=6)
        self.bone_lbl = _lbl(bb, "", "dim", th.UI_XS, bg=th.PANEL)
        self.bone_lbl.pack(anchor="w", pady=(4, 0))
        _lbl(bb, "PRESETS DE POSE", "dim", th.UI_XS, bg=th.PANEL).pack(anchor="w", pady=(8, 0))
        r = tk.Frame(bb, bg=th.PANEL)
        r.pack(fill="x", pady=(2, 0))
        self.pose_cb = ttk.Combobox(r, state="readonly", width=18)
        self.pose_cb.pack(side="left", fill="x", expand=True)
        r = tk.Frame(bb, bg=th.PANEL)
        r.pack(fill="x", pady=(4, 0))
        th.Button(r, text="Usar", command=self._pose_use).pack(side="left")
        th.Button(r, text="Salvar como...", command=self._pose_save).pack(side="left", padx=6)
        th.Button(r, text="Apagar", command=self._pose_del).pack(side="left")
        self._fill_pose_presets()
        # 2) ARMAS -------------------------------------------------------------------
        b2 = section("bolt", "ARMAS E ACESSÓRIOS")
        r2 = tk.Frame(b2, bg=th.PANEL)
        r2.pack(fill="x")
        th.Button(r2, text="Escolher armas...", command=self.pick_boltons).pack(side="left")
        self.bolt_lbl = _lbl(b2, "Nenhuma arma no mannequin", "dim", th.UI_S, wraplength=th.px(290))
        self.bolt_lbl.pack(fill="x", pady=(6, 0))
        r2b = tk.Frame(b2, bg=th.PANEL)
        r2b.pack(fill="x", pady=(8, 0))
        _lbl(r2b, "Mexer na tela:", bg=th.PANEL).pack(side="left")
        self.giz_cb = ttk.Combobox(r2b, state="readonly", width=18, values=["Personagem"])
        self.giz_cb.current(0)
        self.giz_cb.pack(side="left", padx=6, fill="x", expand=True)
        self.giz_cb.bind("<<ComboboxSelected>>", lambda e: self.view.redraw())
        self.giz_vals_btn = th.Button(b2, text="Valores e presets da arma...", command=self._adjust_target)
        self.giz_vals_btn.pack(anchor="w", pady=(6, 0))
        hint(b2, "Escolha a arma em 'Mexer na tela' e arraste as setas (mover) e os anéis vermelho/verde/azul (girar em "
                 "X/Y/Z) na prévia. Fica salvo para este personagem.")
        # 3) TAMANHO, GIRO E POSIÇÃO ----------------------------------------------------
        b3 = section("size", "TAMANHO, GIRO E POSIÇÃO")
        row = tk.Frame(b3, bg=th.PANEL)
        row.pack(fill="x")
        _lbl(row, "Girar", bg=th.PANEL, width=8).pack(side="left")
        ttk.Scale(row, from_=-180, to=180, orient="horizontal", variable=self.yaw,
                  command=lambda v: self._yaw_changed()).pack(side="left", fill="x", expand=True)
        self.yaw_lbl = _lbl(row, "0°", bg=th.PANEL, width=5)
        self.yaw_lbl.pack(side="left")
        fl = tk.Frame(b3, bg=th.PANEL)
        fl.pack(fill="x", pady=(4, 0))
        for t, d in (("◀45°", 45), ("◀15°", 15), ("0°", None), ("15°▶", -15), ("45°▶", -45)):
            th.Button(fl, text=t, width=52, command=lambda d=d: self.turn(d)).pack(side="left", padx=(0, 4))
        try:
            sf0 = float(((self.stats.get("scale_factor") if self.stats is not None else None) or "1").replace(",", "."))
        except ValueError:
            sf0 = 1.0
        self.scale = tk.StringVar(value=f"{sf0:.2f}")
        row2 = tk.Frame(b3, bg=th.PANEL)
        row2.pack(fill="x", pady=(10, 0))
        _lbl(row2, "Tamanho", bg=th.PANEL, width=8).pack(side="left")
        sp = ttk.Spinbox(row2, from_=0.25, to=5.0, increment=0.05, width=7, textvariable=self.scale,
                         command=self.view.redraw)
        sp.pack(side="left")
        _lbl(row2, "×", "dim", th.UI_S, bg=th.PANEL).pack(side="left", padx=4)
        sp.bind("<Return>", lambda e: self.view.redraw())
        sp.bind("<FocusOut>", lambda e: self.view.redraw())
        row4 = tk.Frame(b3, bg=th.PANEL)
        row4.pack(fill="x", pady=(8, 0))
        _lbl(row4, "Posição", bg=th.PANEL, width=8).pack(side="left")
        self.move = []
        for ax in ("X", "Y", "Z"):
            v = tk.StringVar(value="0")
            self.move.append(v)
            _lbl(row4, ax, "dim", th.UI_S, bg=th.PANEL).pack(side="left", padx=(4, 2))
            sb = ttk.Spinbox(row4, from_=-500, to=500, increment=1, width=5, textvariable=v, command=self.view.redraw)
            sb.pack(side="left")
            sb.bind("<Return>", lambda e: self.view.redraw())
            sb.bind("<FocusOut>", lambda e: self.view.redraw())
        self.height_lbl = _lbl(b3, "", "dim", th.UI_S, wraplength=th.px(290))
        self.height_lbl.pack(fill="x", pady=(6, 0))
        hint(b3, "Tamanho e posição ficam gravados no .igb (o scale_factor do herostat não vale aqui).")
        # 4) MOVIMENTO NO LOOP (avançado: só no animado) ---------------------------------
        b4 = section("loop", "MOVIMENTO NO LOOP", open_=False)
        hint(b4, "Só no mannequin animado. Pause num quadro, ajuste a Posição e clique 'Pôr chave'; repita em outros "
                 "quadros (ex.: subir e descer).")
        self.path_keys: list[tuple[float, tuple]] = []
        self.key_tv = ttk.Treeview(b4, columns=("t", "x", "y", "z"), show="headings", height=4, selectmode="browse")
        for c, txt, w in (("t", "Tempo (s)", 70), ("x", "X", 50), ("y", "Y", 50), ("z", "Z", 50)):
            self.key_tv.heading(c, text=txt)
            self.key_tv.column(c, width=th.px(w), anchor="center")
        self.key_tv.pack(fill="x", pady=(6, 0))
        self.key_tv.bind("<<TreeviewSelect>>", lambda e: self._key_picked())
        kf = tk.Frame(b4, bg=th.PANEL)
        kf.pack(fill="x", pady=(6, 0))
        th.Button(kf, text="Pôr chave aqui", style="Accent.TButton", command=self.add_key).pack(side="left")
        th.Button(kf, text="Fechar o loop", command=self._key_loop).pack(side="left", padx=4)
        th.Button(kf, text="Tirar", command=self._del_key).pack(side="left")
        th.Button(kf, text="Limpar", command=self._clear_keys).pack(side="left", padx=4)
        self.key_lbl = _lbl(b4, "Sem chaves: fica na Posição acima.", "dim", th.UI_XS, wraplength=th.px(290))
        self.key_lbl.pack(fill="x", pady=(4, 0))
        # 5) COMPARAR ---------------------------------------------------------------------
        b5 = section("cmp", "COMPARAR TAMANHO", open_=False)
        row3 = tk.Frame(b5, bg=th.PANEL)
        row3.pack(fill="x")
        _lbl(row3, "Com:", bg=th.PANEL).pack(side="left")
        self.cmp_cb = extras.SearchCombo(row3, width=14)
        self.cmp_cb.pack(side="left", padx=6, fill="x", expand=True)
        self.cmp_cb.bind("<<ComboboxSelected>>", lambda e: self._pick_compare())
        th.Button(row3, text="Arquivo...", command=self._compare_file).pack(side="left")
        self.compare = None       # (nome, Model) do mannequin que fica ao lado
        self._fill_compare()
        tk.Frame(side, bg=th.PANEL, height=th.px(16)).pack()
        th.Check(self.view.bar_scroll.inner, text="Grade e régua (10 em 10)", variable=self.show_grid,
                 command=self.view.redraw).pack(side="left", padx=(12, 0))
        self.view.bar_scroll.bind_children()
        self.extra_sets: list[str] = []
        self.data = None
        self.load()

    # ---- dados ----------------------------------------------------------------
    def costume(self):
        i = self.skin_cb.current()
        return self.costumes[i if 0 <= i < len(self.costumes) else 0]

    def _show_dest(self):
        self.dest_lbl.configure(text=f"Vai gravar em: {self._rel(self.dest) if self.dest else '(use Exportar)'}  "
                                     "(um mannequin por personagem)")

    def _body_path(self) -> str:
        if self.imported and self.skin_cb.current() == len(self.costumes):
            return self.imported
        if self.skin_file:
            return self.skin_file
        return core.skin_path(self.proj, self.costume()[1])

    def import_igb(self):
        """Qualquer .igb no lugar do corpo: uma skin (pose, boltons...) ou um mannequin pronto (tamanho, giro, posição)."""
        start = os.path.join(self.proj.root, "ui", "models", "mannequin")
        p = filedialog.askopenfilename(parent=self.win, title="Importar .igb (skin ou mannequin)",
                                       initialdir=start if os.path.isdir(start) else None, filetypes=[("IGB", "*.igb")])
        if not p:
            return
        self.imported = p
        vals = [core.costume_label(c) for c in self.costumes] + [f"Importado: {os.path.basename(p)}"]
        self.skin_cb["values"] = vals
        self.skin_cb.current(len(self.costumes))
        norm = p.replace("\\", "/").lower()
        if self.stats is None:  # sem personagem: grava onde o arquivo indica
            stem = os.path.splitext(os.path.basename(p))[0]
            if "/ui/models/mannequin/" in norm:
                self.dest = p
            elif stem.isdigit() and len(stem) >= 3:
                root = os.path.dirname(os.path.dirname(os.path.abspath(p)))
                self.dest = os.path.join(root, "ui", "models", "mannequin", core.mannequin_id(stem) + ".igb")
            self._show_dest()
        if "/ui/models/mannequin/" in norm:  # mannequin pronto: já está na pose e virado; não vira de novo
            self.front.set(False)
        self.load()

    def _rel(self, p):
        try:
            if self.proj.owns(p):
                return self.proj.rel(p)
        except Exception:  # noqa: BLE001
            pass
        return p

    def _sets(self) -> list[str]:
        """Conjuntos de animação: os do personagem; numa skin solta, os <número sem os 2 últimos>_*.igb da mesma pasta."""
        body = self._body_path()
        if self.book is not None and body != self.imported:
            return core.anim_sets(self.book, self.name)
        if "/ui/models/mannequin/" in body.replace("\\", "/").lower():
            return core.anim_sets(self.book, self.name) if self.book is not None else []
        stem = os.path.splitext(os.path.basename(body))[0]
        folder = os.path.dirname(body)
        out = []
        if stem.isdigit() and len(stem) >= 3:
            pre = stem[:-2] + "_"
            try:
                out = sorted(os.path.join(folder, f) for f in os.listdir(folder)
                             if f.lower().startswith(pre) and f.lower().endswith(".igb"))
            except OSError:
                out = []
        return out

    def load(self):
        c = self.costume()
        self.win.configure(cursor="watch")
        self.win.update_idletasks()
        self._rad0 = None
        self.static_model = False
        body = self._body_path()
        try:
            self.data = core.read(body)
            if self.data is None:
                self.view.set_model(None, f"Skin não encontrada: actors/{c[1]}.igb")
                return
            try:
                self.model = igb.load_model(self.data)
            except Exception as e:  # noqa: BLE001
                self.data = None
                self.view.set_model(None, f"Não consegui abrir a skin {c[1]}: {e}")
                return
            if not anim.animatable(self.model):
                # malha parada (mannequin do jogo original, ou já pronto): só tamanho, giro e posição
                self.static_model = True
                self.view.set_model(self.model)
                self.status.configure(text=f"{os.path.basename(body)}: malha parada (sem esqueleto) · dá para mudar "
                                           "tamanho, giro e posição; pose e boltons não")
                return
            self.view.set_model(self.model)
            sets = self._sets() + [p for p in self.extra_sets]
            labels = core.anim_labels(self.book, self.name) if self.book is not None else {}
            self._set_paths = list(dict.fromkeys(sets))
            self.view.set_animations(self.data, self._set_paths, labels, whole=set(self.extra_sets))
            if self.view.skel is not None:
                self.view.skel.extra_rot = self.bone_rot
                self._fill_bones()
            names = getattr(self.view, "_anim_names", [])
            pick = next((n for n in ("menu_idle", "idle") if n in names), None)
            own = [n for n in names if n and getattr(self.view.anims.get(n), "source", "") == "no próprio arquivo"]
            if own:
                pick = own[0]   # manequim animado: começa tocando a animação dele
                self.animated.set(True)
            elif body == self.imported and "/ui/models/mannequin/" in body.replace("\\", "/").lower():
                pick = None  # mannequin pronto: começa como está (pose de repouso = a pose gravada nele)
            if pick:
                self.view.anim_cb.current(names.index(pick))
                self.view._pick_anim()
            self.status.configure(text=f"Corpo: {os.path.basename(body)}"
                                       + (f"  ·  começa em '{pick}'" if pick else "")
                                       + ("" if names[1:] else "  ·  sem animações: use 'Mais animações...'"))
        finally:
            self.win.configure(cursor="")

    def add_set(self):
        start = os.path.dirname(self.skin_file) if self.skin_file else os.path.join(self.proj.root, "actors")
        p = filedialog.askopenfilename(parent=self.win, title="Conjunto de animações (actors/*.igb)",
                                       initialdir=start, filetypes=[("IGB", "*.igb")])
        if p and p not in self.extra_sets:
            self.extra_sets.append(p)
            self.load()
            src = os.path.splitext(os.path.basename(p))[0]
            n = sum(1 for x in self.view.anims.values() if getattr(x, "source", "") == src)
            self.status.configure(text=f"{os.path.basename(p)}: {n} animações importadas (inteiro; "
                                       f"nomes repetidos aparecem como 'nome [{src}]')")

    # ---- giro e prévia ------------------------------------------------------------
    def _turn_now(self) -> float:
        v = self.view
        if not self.front.get() or v.skel is None:
            return 0.0
        if self._animating():   # animado: um giro só (o do 1º quadro), igual ao do arquivo
            key = (id(v.cur), v.mirror.get(), v.lock.get(), self._bone_ver)
            if getattr(self, "_turn_key", None) != key:
                self._turn_val = MQ.front_turn(v.skel, v.cur, 0.0, v.lock.get(), mirror=v.mirror.get())
                self._turn_key = key
            return self._turn_val
        return MQ.front_turn(v.skel, v.cur, v.t, v.lock.get(), mirror=v.mirror.get())

    def _scale(self) -> float:
        try:
            v = float(self.scale.get().replace(",", "."))
        except (ValueError, AttributeError):
            return 1.0
        return v if 0.05 <= v <= 20 else 1.0

    def _mover(self):
        """O que está nos campos Mover X/Y/Z."""
        out = []
        for v in self.move:
            try:
                out.append(float(v.get().replace(",", ".")))
            except ValueError:
                out.append(0.0)
        return tuple(out)

    def _keys_on(self) -> bool:
        return bool(self.path_keys) and self.animated.get() and not self.static_model

    def _offset(self):
        """Posição agora: com chaves de movimento (mannequin animado), a do caminho no tempo da prévia."""
        if self._keys_on():
            return tuple(MQ.path_offsets(self.path_keys, [self.view.t], self._mover())[0])
        return self._mover()

    # ---- movimento animado (chaves) --------------------------------------------------
    def add_key(self):
        v = self.view
        if v.cur is None or self.static_model:
            return messagebox.showinfo("Mannequin", "Escolha embaixo da prévia a animação do mannequin, pause no "
                                       "quadro e ajuste o Mover antes de pôr a chave.", parent=self.win)
        t = round(v.t * 30) / 30
        self.path_keys = [k for k in self.path_keys if abs(k[0] - t) > 1e-3] + [(t, self._mover())]
        self.path_keys.sort(key=lambda k: k[0])
        self.animated.set(True)
        self._fill_keys(t)
        v.redraw()

    def _key_loop(self):
        """Fecha o loop: chave no fim igual à primeira (e uma no começo, se faltar)."""
        v = self.view
        if v.cur is None or not self.path_keys:
            return
        first = self.path_keys[0]
        keys = [k for k in self.path_keys if abs(k[0] - v.cur.duration) > 1e-3]
        if first[0] > 1e-3:
            keys = [(0.0, first[1])] + keys
        self.path_keys = keys + [(round(v.cur.duration, 4), first[1])]
        self._fill_keys()
        v.redraw()

    def _fill_keys(self, sel_t=None):
        tv = self.key_tv
        tv.delete(*tv.get_children())
        for i, (t, p) in enumerate(self.path_keys):
            tv.insert("", "end", iid=str(i), values=(f"{t:.2f}", f"{p[0]:g}", f"{p[1]:g}", f"{p[2]:g}"))
            if sel_t is not None and abs(t - sel_t) < 1e-3:
                tv.selection_set(str(i))
        self.key_lbl.configure(text=(f"{len(self.path_keys)} chave(s): a prévia e o mannequin animado seguem o caminho; "
                                     "o Mover vale para a próxima chave." if self.path_keys else
                                     "Sem chaves: o mannequin fica na posição do Mover."))

    def _key_picked(self):
        s = self.key_tv.selection()
        if not s:
            return
        t, p = self.path_keys[int(s[0])]
        v = self.view
        v.stop()
        v.t = t
        v.time_var.set(t)
        v._show_time()
        for var, x in zip(self.move, p):
            var.set(f"{x:g}")
        v.redraw()

    def _del_key(self):
        s = self.key_tv.selection()
        if s:
            del self.path_keys[int(s[0])]
            self._fill_keys()
            self.view.redraw()

    def _clear_keys(self):
        self.path_keys = []
        self._fill_keys()
        self.view.redraw()

    def _animating(self) -> bool:
        v = self.view
        return self.animated.get() and not self.static_model and v.cur is not None and hasattr(v.cur, "tracks")

    def _anim_floor(self) -> float:
        """Mannequin animado: um chão só para a animação inteira (o do 1º quadro), igual ao que vai no arquivo;
        pôr os pés no chão a cada quadro faria a prévia diferente do jogo."""
        v = self.view
        key = (id(v.cur), v.mirror.get(), v.lock.get(), id(self.model), self._bone_ver)
        if getattr(self, "_floor_key", None) != key:
            posed = anim.posed_model(self.model, v.skel, anim.pose(v.skel, v.cur, 0.0, lock_root=v.lock.get(),
                                                                   mirror=v.mirror.get()))
            self._floor_val = MQ._floor_shift(self.model, posed)
            self._floor_key = key
        return self._floor_val

    def _adjust(self, posed):
        if self._animating():
            off = list(self._offset())
            if self.floor.get():
                off[2] += self._anim_floor() * self._scale()
            out = MQ.adjust(self.model, posed, self.yaw.get() + self._turn_now(), False, self._scale(), off)
            jdz, joff = 0.0, off
        else:
            out = MQ.adjust(self.model, posed, self.yaw.get() + self._turn_now(), self.floor.get(), self._scale(),
                            self._offset())
            jdz = MQ._floor_shift(self.model, posed) if self.floor.get() else 0.0
            joff = self._offset()
        self._joints = None
        if self.bones_on.get() and self.view.skel is not None:
            try:
                self._joints = self._joint_frame(jdz, joff)
            except Exception:  # noqa: BLE001
                self._joints = None
        if self.bolt_models:
            v = self.view
            dz = MQ._floor_shift(self.model, posed) if self.floor.get() else 0.0
            yaw = self.yaw.get() + self._turn_now()
            try:
                out.meshes = list(out.meshes) + MQ.place_boltons(v.skel, v.cur, v.t, v.lock.get(), v.mirror.get(),
                                                                 self.bolt_models, dz, yaw, self._scale(), self._offset())
                self._bframes = MQ.bolton_frames(v.skel, v.cur, v.t, v.lock.get(), v.mirror.get(), self.bolt_models,
                                                 dz, yaw, self._scale(), self._offset())
            except Exception:  # noqa: BLE001  um bolton estranho não derruba a prévia
                pass
        h1 = MQ.height(out)
        self._last_h = h1
        txt = f"Altura: {h1:.0f}  (um humano do jogo original tem ≈ 71)"
        if self.compare is not None:
            nm, other = self.compare
            out, h2 = MQ.side_by_side(out, other, offset=self._offset())
            # câmera fixa também na comparação: o chão não anda quando o personagem é movido ou anima
            cmp = [m.pos for m in out.meshes if getattr(m, "part", None) == "comparação"]
            cy = float(np.concatenate(cmp)[:, 1].mean()) if cmp else 0.0
            R = self._base_radius
            out.view_frame = (np.array([0.0, cy / 2, R * 0.8]), R * 1.25 + abs(cy) / 2)
            txt = f"Altura: {h1:.0f}  ·  {nm}: {h2:.0f}  (à direita, na vista Frente)"
        try:
            self.height_lbl.configure(text=txt)
        except Exception:  # noqa: BLE001
            pass
        if getattr(out, "view_frame", None) is None:
            # enquadramento fixo em volta da origem: mover e mudar de tamanho aparecem na tela (só cresce se precisar)
            out.view_frame = (np.array([0.0, 0.0, self._base_radius * 0.8]), self._base_radius * 1.25)
        return out

    @property
    def _base_radius(self) -> float:
        r = getattr(self, "_rad0", None)
        if r is None:
            r = self._rad0 = max(45.0, float(self.model.radius) * 1.15) if getattr(self, "model", None) is not None else 60.0
        return r

    # ---- grade e régua ------------------------------------------------------------
    def _grid_items(self):
        """Chão em grade de 10 em 10 (a origem é onde o jogo põe o mannequin), eixos e régua de altura.
        Devolve (segmentos [(a, b, cor, pontos)], rótulos [(ponto, texto, cor)])."""
        segs, labels = [], []

        def seg(a, b, color, n=None):
            segs.append((np.asarray(a, float), np.asarray(b, float), color, n))

        def label(p, text, color):
            labels.append((np.asarray(p, float), text, color))
        E = int(np.ceil(self._base_radius * 1.1 / 10.0) * 10)
        dim, mid = (48, 58, 74), (70, 84, 104)
        for v in range(-E, E + 1, 10):
            c = mid if v % 50 == 0 else dim
            if v != 0:
                seg((v, -E, 0), (v, E, 0), c)
                seg((-E, v, 0), (E, v, 0), c)
        seg((-E, 0, 0), (0, 0, 0), (110, 70, 70))
        seg((0, 0, 0), (E, 0, 0), (235, 90, 90))           # +X: a frente do jogo
        seg((0, -E, 0), (0, E, 0), (90, 200, 120))         # Y
        label((E, 0, 0), "+X frente", (235, 90, 90))
        label((0, E, 0), "+Y", (90, 200, 120))
        # régua de altura do lado (+Y), com marca no humano original (71)
        rx, ry = 0.0, -float(E)
        top = max(80, int(np.ceil(getattr(self, "_last_h", 70.0) / 10.0) * 10))
        seg((rx, ry, 0), (rx, ry, top), (200, 190, 120))
        for z in range(10, top + 1, 10):
            seg((rx - 2, ry, z), (rx + 2, ry, z), (200, 190, 120), 20)
            if z % 20 == 0:
                label((rx, ry - 3, z), str(z), (200, 190, 120))
        seg((rx - 6, ry, 71), (rx + 6, ry, 71), (255, 210, 90), 30)
        label((rx, ry - 3, 71), "71 humano", (255, 210, 90))
        return segs, labels

    def _labels_and_gizmo(self, out, cam, labels):
        from PIL import ImageDraw
        W, H = out.size
        d = ImageDraw.Draw(out)
        for p, text, color in labels:
            sx, sy, _ = cam.project(p[None])
            x, y = int(sx[0]), int(sy[0])
            if 0 <= x < W and 0 <= y < H:
                d.text((x + 3, y - 6), text, fill=color)
        self._draw_gizmo(d, cam)
        return out

    def _grid(self, img, zbuf, cam):
        """CPU: rasteriza a grade ponto a ponto, escondendo o que está atrás do boneco (zbuf)."""
        if not self.show_grid.get():
            return img
        arr = np.array(img)
        H, W = zbuf.shape
        segs, labels = self._grid_items()
        for a, b, color, n in segs:
            n = n or int(max(60, np.linalg.norm(b - a) * 6))
            t = np.linspace(0.0, 1.0, n)[:, None]
            sx, sy, d = cam.project(a + (b - a) * t)
            xi, yi = np.round(sx).astype(int), np.round(sy).astype(int)
            ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
            xi, yi, d = xi[ok], yi[ok], d[ok]
            vis = d >= zbuf[yi, xi] - 0.3          # o que está na frente do boneco aparece; atrás, não
            arr[yi[vis], xi[vis]] = color
        return self._labels_and_gizmo(Image.fromarray(arr), cam, labels)

    def _grid_gpu(self):
        """GPU: a grade vai como linhas 3D (a placa esconde o que fica atrás); rótulos e alças por cima."""
        if not self.show_grid.get():
            return [], None, None
        segs, labels = self._grid_items()
        lines = [(a, b, c) for a, b, c, _ in segs]
        return [], lambda img, cam: self._labels_and_gizmo(img, cam, labels), lines

    # ---- alças: arrastar na tela para mover e girar ------------------------------------
    GIZ_COLORS = {"x": (235, 90, 90), "y": (90, 200, 120), "z": (90, 150, 255), "xy": (255, 210, 90), "turn": (200, 140, 255),
                  "rx": (235, 90, 90), "ry": (90, 200, 120), "rz": (90, 150, 255)}
    RING_BASIS = {"rz": ((1.0, 0, 0), (0, 1.0, 0)), "rx": ((0, 1.0, 0), (0, 0, 1.0)), "ry": ((0, 0, 1.0), (1.0, 0, 0)),
                  "turn": ((1.0, 0, 0), (0, 1.0, 0))}
    AXES = {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}

    # ---- mexer os ossos ------------------------------------------------------------------
    def _joint_frame(self, dz, off):
        v = self.view
        anim.pose(v.skel, v.cur, v.t, lock_root=v.lock.get(), mirror=v.mirror.get())
        world = [w.copy() for w in v.skel.last_world]
        R = MQ._rot(self.yaw.get() + self._turn_now()) * self._scale()
        P = np.array([w[3, :3] for w in world], float)
        P[:, 2] += dz
        return {"P": P @ R + np.asarray(off, float), "world": world, "R": R}

    def _bone_names(self) -> list[str]:
        sk = self.view.skel
        return [nm for nm, par, bm in sk.bones] if sk is not None else []

    def _fill_bones(self):
        names = self._bone_names()
        self.bone_cb["values"] = names
        if self._bone_sel in names:
            self.bone_cb.current(names.index(self._bone_sel))
        else:
            self._bone_sel = None
            self.bone_cb.set("")
        self._bone_info()

    def _bone_info(self):
        n = len(self.bone_rot)
        self.bone_lbl.configure(text=(f"{n} osso(s) girado(s): " + ", ".join(list(self.bone_rot)[:4])
                                      + ("..." if n > 4 else "")) if n else "Nenhum osso girado.")

    def _on_bones(self):
        if self.bones_on.get():
            self.bone_box.pack(fill="x", pady=(4, 0))
            self.show_grid.set(True)   # as juntas e os anéis são desenhados junto com a grade
            self._fill_bones()
        else:
            self.bone_box.pack_forget()
            self._bone_sel = None
        self.view.redraw()

    def _pick_bone_cb(self):
        names = self._bone_names()
        i = self.bone_cb.current()
        self._bone_sel = names[i] if 0 <= i < len(names) else None
        self.view.redraw()

    def _select_bone(self, nm):
        self._bone_sel = nm
        names = self._bone_names()
        if nm in names:
            self.bone_cb.current(names.index(nm))
        self.view.redraw()

    def _bone_changed(self):
        self._bone_ver += 1
        self._bone_info()
        self.view.redraw()

    def _bone_reset(self):
        if self._bone_sel and self.bone_rot.pop(self._bone_sel, None) is not None:
            self._bone_changed()

    def _bone_reset_all(self):
        if self.bone_rot:
            self.bone_rot.clear()
            self._bone_changed()

    def _bone_target(self) -> int | None:
        """Índice do osso escolhido (com as juntas já calculadas), ou None."""
        if not self.bones_on.get() or not self._bone_sel or self._joints is None:
            return None
        names = self._bone_names()
        return names.index(self._bone_sel) if self._bone_sel in names else None

    def _pick_joint(self, e, cam):
        J = self._joints
        if J is None or cam is None:
            return None
        sx, sy, _ = cam.project(J["P"])
        d = np.hypot(sx - e.x, sy - e.y)
        i = int(np.argmin(d))
        return self._bone_names()[i] if float(d[i]) <= 8 else None

    def _draw_bones(self, d, cam):
        J = self._joints
        if J is None:
            return
        sk = self.view.skel
        sx, sy, _ = cam.project(J["P"])
        sel = self._bone_sel
        for i, (nm, par, bm) in enumerate(sk.bones):
            if 0 <= par < len(sk.bones):
                d.line([(sx[par], sy[par]), (sx[i], sy[i])], fill=(150, 150, 150), width=1)
        for i, (nm, par, bm) in enumerate(sk.bones):
            r = 5 if nm == sel else 3
            col = (255, 120, 60) if nm == sel else (200, 120, 255) if nm in self.bone_rot else (255, 210, 90)
            d.ellipse([sx[i] - r, sy[i] - r, sx[i] + r, sy[i] + r], fill=col)
        if sel in self._bone_names():
            i = self._bone_names().index(sel)
            d.text((sx[i] + 8, sy[i] + 6), sel, fill=(255, 120, 60))

    def _bone_motion(self, st, k, e):
        a = self._ring_angle(e, st["cam"], k)
        deg = round((a - st["a0"] + 180.0) % 360.0 - 180.0)
        R = st["R"]
        Rd = MQ._axis_rot(deg, *MQ._RING_IJ[k[1]])
        Rw = R @ Rd @ np.linalg.inv(R)           # eixo da tela -> eixo do mundo
        W3 = st["W3"]
        old = st["rot0"]
        new = W3 @ Rw @ np.linalg.inv(W3) @ old   # o osso gira na junta, no eixo escolhido da tela
        if deg == 0 and st["had"] is False:
            self.bone_rot.pop(st["bone"], None)
        else:
            self.bone_rot[st["bone"]] = new
        self._bone_ver += 1
        self.view.redraw(fast=True)

    # ---- presets de pose
    def _fill_pose_presets(self, sel=None):
        names = sorted(_pose_presets())
        self.pose_cb["values"] = names
        if sel in names:
            self.pose_cb.current(names.index(sel))
        elif not names:
            self.pose_cb.set("")

    def _pose_use(self):
        nm = self.pose_cb.get()
        pr = _pose_presets().get(nm)
        if not pr:
            return
        warn = self._pose_anim_load(pr.get("anim"))
        have = set(self._bone_names())
        self.bone_rot.clear()
        miss = []
        for b, m in pr.get("bones", {}).items():
            if b in have:
                self.bone_rot[b] = np.array(m, float).reshape(3, 3)
            else:
                miss.append(b)
        self._bone_changed()
        if miss:
            warn.append(f"Este esqueleto não tem {len(miss)} osso(s) do preset: " + ", ".join(miss[:6]))
        if warn:
            messagebox.showinfo("Presets de pose", "\n\n".join(warn), parent=self.win)

    def _pose_anim_info(self) -> dict | None:
        """A animação da prévia agora: nome, conjunto (actors/<set>.igb), quadro e espelho."""
        v = self.view
        if v.cur is None:
            return None
        sp = self._set_of(v.cur)
        if sp and self.proj.owns(sp):
            sp = os.path.relpath(sp, self.proj.root).replace("\\", "/")
        return {"name": v.cur.name, "set": sp, "t": round(float(v.t), 4), "mirror": bool(v.mirror.get())}

    def _pose_anim_find(self, info, exact=False) -> int | None:
        v = self.view
        names = getattr(v, "_anim_names", [])
        src = os.path.splitext(os.path.basename(info.get("set") or ""))[0]
        hit = [i for i, n in enumerate(names) if n and getattr(v.anims.get(n), "name", n) == info["name"]]
        same = [i for i in hit if getattr(v.anims.get(names[i]), "source", "") == src]
        if exact and info.get("set"):
            return (same or [None])[0]
        return (same or hit or [None])[0]

    def _pose_anim_load(self, info) -> list[str]:
        """Põe na prévia a animação do preset (carrega o conjunto dela se não estiver na lista). Devolve avisos."""
        if not info or not info.get("name"):
            return []
        v = self.view
        i = self._pose_anim_find(info, exact=True)   # a do mesmo conjunto (nome igual em outro set não serve)
        sp = info.get("set")
        if i is None and sp:
            full = sp if os.path.isabs(sp) else os.path.join(self.proj.root, sp)
            if os.path.isfile(full) and full not in self._set_paths and full not in self.extra_sets:
                self.extra_sets.append(full)
                self.load()
                i = self._pose_anim_find(info)
        if i is None:
            return [f"Não achei a animação '{info['name']}'" + (f" ({sp})" if sp else "")
                    + ": os giros foram aplicados na animação atual."]
        v.stop()
        v.mirror.set(bool(info.get("mirror")))
        v.anim_cb.current(i)
        v._pick_anim()
        t = min(max(float(info.get("t") or 0.0), 0.0), v.cur.duration if v.cur is not None else 0.0)
        v.t = t
        v.time_var.set(t)
        v._show_time()
        return []

    def _pose_save(self):
        from tkinter import simpledialog
        if not self.bone_rot and self.view.cur is None:
            return messagebox.showinfo("Presets de pose", "Escolha uma animação ou gire algum osso antes de salvar.",
                                       parent=self.win)
        nm = simpledialog.askstring("Presets de pose", "Nome do preset:", parent=self.win,
                                    initialvalue=self.pose_cb.get() or "")
        if not nm:
            return
        d = _pose_presets()
        if nm in d and not messagebox.askyesno("Presets de pose", f"Substituir '{nm}'?", parent=self.win):
            return
        d[nm] = {"bones": {b: [round(float(x), 6) for x in np.asarray(m).ravel()] for b, m in self.bone_rot.items()},
                 "from": self.name, "anim": self._pose_anim_info()}
        _pose_presets_save(d)
        self._fill_pose_presets(nm)

    def _pose_del(self):
        nm = self.pose_cb.get()
        d = _pose_presets()
        if nm in d and messagebox.askyesno("Presets de pose", f"Apagar o preset '{nm}'?", parent=self.win):
            del d[nm]
            _pose_presets_save(d)
            self._fill_pose_presets()

    def _giz_target(self) -> int | None:
        """Índice em bolt_models da arma que as alças mexem; None = o personagem."""
        i = self.giz_cb.current() - 1 if hasattr(self, "giz_cb") else -1
        fr = getattr(self, "_bframes", None) or []
        return i if 0 <= i < len(self.bolt_models) and i < len(fr) and fr[i] is not None else None

    def _giz_len(self) -> float:
        if self._bone_target() is not None:
            return self._base_radius * 0.22
        return self._base_radius * (0.32 if self._giz_target() is not None else 0.45)

    def _giz_origin(self):
        j = self._bone_target()
        if j is not None:
            return np.array(self._joints["P"][j], float)
        k = self._giz_target()
        if k is not None:
            return np.array(self._bframes[k]["center"], float)
        ox, oy, oz = self._offset()
        return np.array([ox, oy, oz], float)

    def _rings(self) -> list[str]:
        """Anéis de giro: o personagem só gira em pé (turn); a arma gira nos três eixos."""
        return ["rx", "ry", "rz"] if (self._giz_target() is not None or self._bone_target() is not None) else ["turn"]

    def _ring(self, n=72, kind="turn"):
        P = self._giz_origin()
        r = self._giz_len() * 0.8
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        u, v = (np.array(x, float) for x in self.RING_BASIS[kind])
        return P + r * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v), a

    def _draw_gizmo(self, d, cam):
        if not self.show_grid.get():
            return
        sc = getattr(cam, "w", 0) / max(self.view.canvas.winfo_width(), 1)  # quadro rápido = meia resolução
        P = self._giz_origin()
        L = self._giz_len()
        hot = (self._gdrag or {}).get("kind") or getattr(self, "_ghover", None)
        if self.bones_on.get():
            self._draw_bones(d, cam)
            if self._bone_target() is None:
                return
        for rk in self._rings():
            pts, ang = self._ring(kind=rk)
            sx, sy, _ = cam.project(pts)
            ring = list(zip(sx.tolist(), sy.tolist()))
            d.line(ring + ring[:1], fill=self.GIZ_COLORS[rk], width=3 if hot == rk else 1)
        p0 = cam.project(P[None])
        if self._bone_target() is not None:
            return
        for k, ax in self.AXES.items():
            q = cam.project((P + np.array(ax) * L)[None])
            w = max(1, int((4 if hot == k else 2) * max(sc, 0.5)))
            d.line([(p0[0][0], p0[1][0]), (q[0][0], q[1][0])], fill=self.GIZ_COLORS[k], width=w)
            rr = 6 * max(sc, 0.5)
            d.ellipse([q[0][0] - rr, q[1][0] - rr, q[0][0] + rr, q[1][0] + rr], fill=self.GIZ_COLORS[k])
            d.text((q[0][0] + 8, q[1][0] - 6), k.upper(), fill=self.GIZ_COLORS[k])
        rr = 7 * max(sc, 0.5)
        d.rectangle([p0[0][0] - rr, p0[1][0] - rr, p0[0][0] + rr, p0[1][0] + rr],
                    outline=self.GIZ_COLORS["xy"], width=3 if hot == "xy" else 2)

    def _pick(self, e):
        """Qual alça está debaixo do mouse: x/y/z (setas), xy (quadrado no chão), turn/rx/ry/rz (anéis) ou None."""
        cam = self.view.camera()
        if cam is None or not self.show_grid.get():
            return None, cam
        P = self._giz_origin()
        L = self._giz_len()
        m = np.array([e.x, e.y], float)
        p0 = np.array([c[0] for c in cam.project(P[None])[:2]])
        if self.bones_on.get():
            if self._bone_target() is None:
                return None, cam
            best, bd = None, 7.0
            for rk in self._rings():
                pts, ang = self._ring(kind=rk)
                sx, sy, _ = cam.project(pts)
                dist = float(np.hypot(sx - m[0], sy - m[1]).min())
                if dist <= bd:
                    best, bd = rk, dist
            return best, cam
        if np.linalg.norm(m - p0) <= 10:
            return "xy", cam
        best, bd = None, 9.0
        for k, ax in self.AXES.items():
            q = np.array([c[0] for c in cam.project((P + np.array(ax) * L)[None])[:2]])
            v = q - p0
            t = float(np.clip(np.dot(m - p0, v) / max(np.dot(v, v), 1e-9), 0.15, 1.05))
            dist = float(np.linalg.norm(m - (p0 + v * t)))
            if dist < bd:
                best, bd = k, dist
        if best:
            return best, cam
        best, bd = None, 7.0
        for rk in self._rings():
            pts, ang = self._ring(kind=rk)
            sx, sy, _ = cam.project(pts)
            dist = float(np.hypot(sx - m[0], sy - m[1]).min())
            if dist <= bd:
                best, bd = rk, dist
        return best, cam

    def _hover(self, e):
        if self._gdrag is not None:
            return
        k, cam = self._pick(e)
        if k is None and self.bones_on.get() and self._pick_joint(e, cam):
            k = "joint"
        if k != getattr(self, "_ghover", None):
            self._ghover = k
            self.view.canvas.configure(cursor="fleur" if k in ("x", "y", "z", "xy") else "hand2" if k == "joint" else "exchange" if k else "")
            self.view.redraw(fast=True)

    def press(self, e) -> bool:
        k, cam = self._pick(e)
        if self.bones_on.get():
            if k is None:   # clique numa junta escolhe o osso
                nm = self._pick_joint(e, cam)
                if nm is None:
                    return False
                self._select_bone(nm)
                return True
            j = self._bone_target()
            nm = self._bone_sel
            had = nm in self.bone_rot
            self._gdrag = {"kind": k, "x0": e.x, "y0": e.y, "cam": cam, "bone": nm, "had": had,
                           "rot0": np.array(self.bone_rot.get(nm, np.eye(3)), float),
                           "W3": self._joints["world"][j][:3, :3].copy(), "R": self._joints["R"],
                           "a0": self._ring_angle(e, cam, k)}
            return True
        if k is None:
            return False
        P = self._giz_origin()
        st = {"kind": k, "x0": e.x, "y0": e.y, "off0": list(self._mover()), "yaw0": self.yaw.get(), "cam": cam}
        tg = self._giz_target()
        if tg is not None:
            st["bolt"] = tg
            st["adj0"] = list(self.bolt_models[tg]["adj"])
            st["frame"] = dict(self._bframes[tg])
        p0 = np.array([c[0] for c in cam.project(P[None])[:2]])
        st["p0"] = p0
        unit = {}
        for name, ax in self.AXES.items():  # quantos pixels anda 1 unidade em cada eixo
            q = np.array([c[0] for c in cam.project((P + np.array(ax))[None])[:2]])
            unit[name] = q - p0
        st["unit"] = unit
        if k in self.RING_BASIS:
            st["a0"] = self._ring_angle(e, cam, k)
        self._gdrag = st
        return True

    def _ring_angle(self, e, cam, kind="turn") -> float:
        pts, ang = self._ring(360, kind)
        sx, sy, _ = cam.project(pts)
        return float(np.degrees(ang[int(np.argmin(np.hypot(sx - e.x, sy - e.y)))]))

    def motion(self, e):
        st = self._gdrag
        if st is None:
            return
        dm = np.array([e.x - st["x0"], e.y - st["y0"]], float)
        k = st["kind"]
        if "bone" in st:
            self._bone_motion(st, k, e)
            return
        if "bolt" in st:
            self._bolt_motion(st, k, dm, e)
            return
        off = list(st["off0"])
        if k in self.AXES:
            u = st["unit"][k]
            if float(np.dot(u, u)) < 1e-6:
                return
            i = "xyz".index(k)
            off[i] = round((st["off0"][i] + float(np.dot(dm, u) / np.dot(u, u))) * 2) / 2
        elif k == "xy":  # arrastar no chão: resolve o movimento nos dois eixos do chão
            A = np.stack([st["unit"]["x"], st["unit"]["y"]], 1)
            sol, *_ = np.linalg.lstsq(A, dm, rcond=None)
            off[0] = round((st["off0"][0] + float(sol[0])) * 2) / 2
            off[1] = round((st["off0"][1] + float(sol[1])) * 2) / 2
        elif k == "turn":
            a = self._ring_angle(e, st["cam"])
            dyaw = (a - st["a0"] + 180.0) % 360.0 - 180.0
            y = (st["yaw0"] + dyaw + 180.0) % 360.0 - 180.0
            self.yaw.set(round(y))
            self.yaw_lbl.configure(text=f"{self.yaw.get():.0f}°")
        for v, val in zip(self.move, off):
            v.set(f"{val:g}")
        self.view.redraw(fast=True)

    def _bolt_motion(self, st, k, dm, e):
        """Arrastar a arma: setas/quadrado movem, anel gira (tudo convertido para o espaço do osso)."""
        adj = self.bolt_models[st["bolt"]]["adj"]
        if k in self.AXES:
            u = st["unit"][k]
            if float(np.dot(u, u)) < 1e-6:
                return
            d3 = np.array(self.AXES[k]) * float(np.dot(dm, u) / np.dot(u, u))
            new = MQ.move_adj(st["adj0"], st["frame"], d3)
        elif k == "xy":
            A = np.stack([st["unit"]["x"], st["unit"]["y"]], 1)
            sol, *_ = np.linalg.lstsq(A, dm, rcond=None)
            new = MQ.move_adj(st["adj0"], st["frame"], [float(sol[0]), float(sol[1]), 0.0])
        elif k in ("rx", "ry", "rz", "turn"):
            a = self._ring_angle(e, st["cam"], k)
            new = MQ.rotate_adj(st["adj0"], st["frame"], round((a - st["a0"] + 180.0) % 360.0 - 180.0),
                                "z" if k == "turn" else k[1])
        else:
            return
        adj[:] = new
        self.view.redraw(fast=True)

    def release(self, e):
        st = self._gdrag
        self._gdrag = None
        if st is not None and "bone" in st:
            self._bone_info()
        if st is not None and "bolt" in st:   # a posição nova da arma fica salva para este personagem
            bm = self.bolt_models[st["bolt"]]
            b = self.bolt_all[bm["idx"]]
            d = _bolt_saved()
            d[self._bolt_key(b)] = list(bm["adj"])
            _bolt_save(d)
            sync = getattr(self, "_adj_sync", None)
            if sync:
                sync()
        self.view.redraw()

    def _adjust_target(self):
        k = self._giz_target()
        if k is None:
            if not self.bolt_models:
                return messagebox.showinfo("Armas", "Escolha primeiro as armas em 'Escolher armas...'.", parent=self.win)
            k = 0
        self._adjust_bolton(self.bolt_models[k]["idx"])

    # ---- boltons (armas/acessórios presos em ossos) --------------------------------
    def pick_boltons(self):
        if self.static_model:
            return messagebox.showinfo("Boltons", "Este .igb não tem esqueleto: não há osso onde prender a peça. "
                                       "Importe a skin do personagem para pôr boltons.", parent=self.win)
        if self.bolt_all is None:
            self.bolt_all = []
            if self.book is not None:
                try:
                    self.bolt_all = core.boltons(self.book, self.name)
                except Exception as e:  # noqa: BLE001
                    messagebox.showerror("Boltons", f"Não consegui ler o powerstyle: {e}", parent=self.win)
        dlg = tk.Toplevel(self.win)
        dlg.title("Boltons no mannequin")
        dlg.configure(bg=th.BG)
        dlg.transient(self.win)
        _lbl(dlg, "Marque o que entra no mannequin. Cada peça fica presa no osso dela, na pose escolhida, e é gravada "
                  "junto da skin (fica parada).", "dim", th.UI_S, bg=th.BG, wraplength=th.px(520)).pack(fill="x", padx=12, pady=(10, 6))
        box = tk.Frame(dlg, bg=th.BG)
        box.pack(fill="both", expand=True, padx=12)
        if not self.bolt_all:
            _lbl(box, "Nada no herostat nem no powerstyle. Use 'Adicionar arquivo...' para escolher um .igb e o osso.",
                 "dim", th.UI_S, bg=th.BG).pack(anchor="w", pady=4)
        vars_ = []
        for i, b in enumerate(self.bolt_all):
            v = tk.BooleanVar(value=i in self.bolt_on)
            vars_.append(v)
            txt = f"{b['model'].split('/')[-1]}   ·   {b['bone']}   ·   {', '.join(b['where'][:3])}" +                 ("" if b["path"] else "   (arquivo não encontrado)")
            c = th.Check(box, text=txt, variable=v)
            c.pack(anchor="w", pady=1)
            if not b["path"]:
                c.configure(state="disabled")

        def adjust(i):
            self._adjust_bolton(i)

        for i, b in enumerate(self.bolt_all):
            if b["path"]:
                th.Button(box, text=f"Ajustar posição de {b['model'].split('/')[-1]}...",
                          command=lambda i=i: adjust(i)).pack(anchor="w", pady=(0, 4), padx=24)

        def ok():
            self.bolt_on = {i for i, v in enumerate(vars_) if v.get() and self.bolt_all[i]["path"]}
            self._load_boltons()
            dlg.destroy()
        def add_file():
            keep = {i for i, v in enumerate(vars_) if v.get()}
            dlg.destroy()
            if self.add_bolton_file():
                self.bolt_on = keep | {len(self.bolt_all) - 1}
                self._load_boltons()
            self.pick_boltons()
        row = tk.Frame(dlg, bg=th.BG)
        row.pack(fill="x", padx=12, pady=10)
        th.Button(row, text="Adicionar arquivo...", command=add_file).pack(side="left")
        th.Button(row, text="OK", style="Accent.TButton", command=ok).pack(side="right")
        th.Button(row, text="Cancelar", command=dlg.destroy).pack(side="right", padx=6)

    def _bolt_key(self, b) -> str:
        return f"{self.name}|{b['model'].lower()}|{b['bone'].lower()}"

    def _adjust_bolton(self, i):
        """Posição, giro e tamanho da peça no osso, com a prévia mudando na hora (fica salvo por personagem)."""
        b = self.bolt_all[i]
        if b.get("adj") is None:
            b["adj"] = list(_bolt_saved().get(self._bolt_key(b), MQ.ADJ0))
        adj = b["adj"]
        if i not in self.bolt_on:
            self.bolt_on.add(i)
        self._load_boltons()
        adj = b["adj"]
        dlg = tk.Toplevel(self.win)
        dlg.title(f"Ajustar {b['model'].split('/')[-1]}")
        dlg.configure(bg=th.BG)
        dlg.transient(self.win)
        _lbl(dlg, "Valores no espaço do osso (a peça anda junto com a mão). Deslocamento em unidades do modelo, giro em "
                  "graus. Compare com o jogo e ajuste até ficar igual; fica salvo para este personagem.",
             "dim", th.UI_S, bg=th.BG, wraplength=th.px(420)).pack(fill="x", padx=12, pady=(10, 6))
        vs = []
        grid = tk.Frame(dlg, bg=th.BG)
        grid.pack(padx=12)
        for k, (lbl, lo, hi, step) in enumerate((("Posição X", -200, 200, 0.5), ("Posição Y", -200, 200, 0.5),
                                                  ("Posição Z", -200, 200, 0.5), ("Giro X", -180, 180, 5),
                                                  ("Giro Y", -180, 180, 5), ("Giro Z", -180, 180, 5),
                                                  ("Tamanho (1 = igual)", 0.1, 5, 0.05))):
            v = tk.StringVar(value=f"{adj[k]:g}")
            vs.append(v)
            _lbl(grid, lbl, "fg", th.UI_S, bg=th.BG).grid(row=k, column=0, sticky="w", pady=2)
            sb = ttk.Spinbox(grid, from_=lo, to=hi, increment=step, width=9, textvariable=v)
            sb.grid(row=k, column=1, padx=8)

        def apply(*_):
            for k, v in enumerate(vs):
                try:
                    adj[k] = float(v.get().replace(",", "."))
                except ValueError:
                    pass
            self.view.redraw()
        for v in vs:
            v.trace_add("write", apply)

        def sync():   # depois de arrastar na tela, os campos mostram os valores novos
            try:
                for k, v in enumerate(vs):
                    v.set(f"{adj[k]:g}")
            except tk.TclError:
                pass
        self._adj_sync = sync
        dlg.bind("<Destroy>", lambda e: setattr(self, "_adj_sync", None) if e.widget is dlg else None, add="+")
        # presets: posições com nome para reaproveitar em outros personagens
        pf = tk.Frame(dlg, bg=th.BG)
        pf.pack(fill="x", padx=12, pady=(10, 0))
        _lbl(pf, "PRESETS", "accent", th.UI_SB, bg=th.BG).pack(anchor="w")
        _lbl(pf, "Guarde esta posição com um nome e use em outro personagem (ex.: pistola na mão direita).",
             "dim", th.UI_XS, bg=th.BG, wraplength=th.px(420)).pack(anchor="w")
        prow = tk.Frame(pf, bg=th.BG)
        prow.pack(fill="x", pady=(4, 0))
        pcb = ttk.Combobox(prow, state="readonly", width=26)
        pcb.pack(side="left")

        def presets() -> dict:
            return _bolt_saved().get("__presets__", {})

        def fill(sel=None):
            names = sorted(presets(), key=str.lower)
            pcb.configure(values=names)
            if sel in names:
                pcb.set(sel)
            elif names:
                pcb.current(0)
            else:
                pcb.set("")

        def use():
            p = presets().get(pcb.get())
            if not p:
                return
            for k, v in enumerate(vs):
                v.set(f"{float(p['adj'][k]):g}")
            if p.get("bone") and p["bone"].lower() != b["bone"].lower():
                messagebox.showinfo("Preset", f"Este preset foi feito no osso {p['bone']}; esta arma está em "
                                    f"{b['bone']}. A posição pode não bater.", parent=dlg)

        def save_as():
            from tkinter import simpledialog
            nm = simpledialog.askstring("Preset", "Nome do preset:", initialvalue=pcb.get() or
                                        f"{b['model'].split('/')[-1]} - {b['bone']}", parent=dlg)
            if not nm or not nm.strip():
                return
            nm = nm.strip()
            d = _bolt_saved()
            ps = d.setdefault("__presets__", {})
            if nm in ps and not messagebox.askyesno("Preset", f"Já existe '{nm}'. Substituir?", parent=dlg):
                return
            ps[nm] = {"adj": list(adj), "bone": b["bone"], "model": b["model"]}
            _bolt_save(d)
            fill(nm)

        def delete():
            nm = pcb.get()
            d = _bolt_saved()
            if nm in d.get("__presets__", {}) and messagebox.askyesno("Preset", f"Apagar o preset '{nm}'?", parent=dlg):
                del d["__presets__"][nm]
                _bolt_save(d)
                fill()
        th.Button(prow, text="Usar", command=use).pack(side="left", padx=(6, 0))
        th.Button(prow, text="Salvar como...", command=save_as).pack(side="left", padx=4)
        th.Button(prow, text="Apagar", command=delete).pack(side="left")
        fill()

        def save():
            d = _bolt_saved()
            d[self._bolt_key(b)] = list(adj)
            _bolt_save(d)
            dlg.destroy()

        def reset():
            for k, v in enumerate(vs):
                v.set(f"{MQ.ADJ0[k]:g}")
        row = tk.Frame(dlg, bg=th.BG)
        row.pack(fill="x", padx=12, pady=10)
        th.Button(row, text="Salvar", style="Accent.TButton", command=save).pack(side="right")
        th.Button(row, text="Zerar", command=reset).pack(side="right", padx=6)

    def add_bolton_file(self) -> bool:
        """Qualquer .igb (arma, acessório) preso num osso escolhido."""
        start = os.path.join(self.proj.root, "models")
        p = filedialog.askopenfilename(parent=self.win, title="Modelo para prender (models/bolton, models/weapons...)",
                                       initialdir=start if os.path.isdir(start) else None, filetypes=[("IGB", "*.igb")])
        if not p:
            return False
        bones = [b[0] for b in self.view.skel.bones if b[0]] if self.view.skel is not None else []
        if not bones:
            messagebox.showinfo("Boltons", "Abra uma skin com esqueleto primeiro.", parent=self.win)
            return False
        dlg = tk.Toplevel(self.win)
        dlg.title("Osso do bolton")
        dlg.configure(bg=th.BG)
        dlg.transient(self.win)
        _lbl(dlg, f"Em que osso prender {os.path.basename(p)}?", bg=th.BG).pack(anchor="w", padx=12, pady=(10, 4))
        uniq = list(dict.fromkeys(bones))
        cb = ttk.Combobox(dlg, state="readonly", width=34, values=uniq)
        cb.pack(padx=12, anchor="w")
        cb.current(next((i for i, b in enumerate(uniq) if b.lower() == "bip01 r hand"), 0))
        res = {"ok": False}

        def ok():
            res["ok"] = True
            dlg.destroy()
        row = tk.Frame(dlg, bg=th.BG)
        row.pack(fill="x", padx=12, pady=10)
        th.Button(row, text="OK", style="Accent.TButton", command=ok).pack(side="right")
        th.Button(row, text="Cancelar", command=dlg.destroy).pack(side="right", padx=6)
        dlg.grab_set()
        dlg.wait_window()
        if not res["ok"]:
            return False
        self.bolt_all.append({"model": os.path.splitext(os.path.basename(p))[0], "path": p, "bone": cb.get() or uniq[0],
                              "where": ["arquivo escolhido"]})
        return True

    def _load_boltons(self):
        out, bad = [], []
        for i in sorted(self.bolt_on):
            b = self.bolt_all[i]
            try:
                m = igb.load_model(core.read(b["path"]))
                adj = b.get("adj")
                if adj is None:
                    adj = b["adj"] = list(_bolt_saved().get(self._bolt_key(b), MQ.ADJ0))
                out.append({"model": m, "bone": b["bone"], "name": b["model"].split("/")[-1], "adj": adj, "idx": i})
            except Exception as e:  # noqa: BLE001
                bad.append(f"{b['model']}: {e}")
        self.bolt_models = out
        keep = self.giz_cb.get()
        vals = ["Personagem"] + [f"{k + 1}. {x['name']}" for k, x in enumerate(out)]
        self.giz_cb.configure(values=vals)
        self.giz_cb.current(vals.index(keep) if keep in vals else 0)
        names = ", ".join(x["name"] for x in out)
        self.bolt_lbl.configure(text=("Na cena: " + names if out else "Nenhuma arma no mannequin") + (f"  ·  {len(bad)} não abriram" if bad else ""))
        if bad:
            messagebox.showwarning("Boltons", "Não consegui abrir:\n" + "\n".join(bad), parent=self.win)
        self.view.redraw()

    # ---- comparar tamanho com outro mannequin -----------------------------------
    def _fill_compare(self):
        self._cmp_items = [None]
        labels = ["(nenhum)"]
        try:
            for h in core.heroes((self.book or core.Book(self.proj, "herostat")).root()):
                p = core.mannequin_path(self.proj, h)
                if p and os.path.isfile(p):
                    self._cmp_items.append((h.get("charactername", h.get("name")), p))
                    labels.append(f"{h.get('charactername', h.get('name'))}  ({os.path.basename(p)})")
        except Exception:  # noqa: BLE001
            pass
        self.cmp_cb.configure(values=labels)
        self.cmp_cb.current(0)

    def _set_compare(self, name, path):
        if path is None:
            self.compare = None
        else:
            try:
                self.compare = (name, igb.load_model(core.read(path)))
            except Exception as e:  # noqa: BLE001
                self.compare = None
                messagebox.showerror("Comparar", f"Não consegui abrir {os.path.basename(path)}: {e}", parent=self.win)
        self.view.redraw()

    def _pick_compare(self):
        i = self.cmp_cb.current()
        it = self._cmp_items[i] if 0 <= i < len(self._cmp_items) else None
        self._set_compare(*(it or (None, None)))

    def _compare_file(self):
        p = filedialog.askopenfilename(parent=self.win, title="Mannequin para comparar",
                                       initialdir=os.path.join(self.proj.root, "ui", "models", "mannequin"),
                                       filetypes=[("IGB", "*.igb")])
        if p:
            self._set_compare(os.path.basename(p), p)

    def _on_animated(self):
        sec = self.sections.get("loop")
        if sec is not None and self.animated.get():
            sec.toggle(True)   # animado: o movimento do loop passa a fazer sentido
        self.view.redraw()

    def _yaw_changed(self):
        self.yaw_lbl.configure(text=f"{self.yaw.get():.0f}°")
        self.view.redraw(fast=True)
        if getattr(self, "_job", None):
            self.win.after_cancel(self._job)
        self._job = self.win.after(200, self.view.redraw)

    def turn(self, d):
        y = 0.0 if d is None else self.yaw.get() + d
        y = (y + 180.0) % 360.0 - 180.0
        self.yaw.set(round(y))
        self._yaw_changed()

    def menu_view(self):
        if self.stats is None:
            return self.status.configure(text="Skin solta: não há lugar no palco para mostrar a vista do menu.")
        try:
            pad = int(self.stats.get("menulocation") or 0)
        except ValueError:
            pad = 0
        try:
            lay = stage.load_layout(self.proj)
        except Exception as e:  # noqa: BLE001
            return self.status.configure(text=f"Sem o cenário do menu: {e}")
        W = lay["pads"].get(pad)
        cam = lay["cams"].get("cam_team")
        if cam is None:
            cam = next(iter(lay["cams"].values()), None)
        if W is None or cam is None:
            return self.status.configure(text=f"O personagem não está num lugar do palco (menulocation {pad}).")
        local = np.append(cam[3, :3], 1.0) @ np.linalg.inv(W)
        fake = np.eye(4)
        fake[3, :3] = local[:3] / (local[3] if abs(local[3]) > 1e-9 else 1.0)
        yaw, pitch = stage.camera_angles({"cams": {"cam_team": fake}}, self.model.center)
        self.view.yaw, self.view.pitch, self.view.zoom = yaw - MQ.FRONT_YAW, pitch, 1.0
        self.view.redraw()
        self.status.configure(text=f"Vista da câmera do menu para o lugar {pad} (aproximada). Arraste para voltar a girar.")

    def open_current(self):
        if self.dest and os.path.isfile(self.dest):
            IgbViewer(self.host, self.dest)
        else:
            messagebox.showinfo("Mannequin", "Este personagem ainda não tem mannequin.", parent=self.win)

    # ---- gravar ---------------------------------------------------------------
    def _dropped(self) -> list[str]:
        """Peças desmarcadas na barra 'Partes' da prévia: ficam fora do mannequin gravado."""
        return sorted(self.view.hidden)

    def _without_hidden(self, out: bytes) -> bytes:
        drop = self._dropped()
        if not drop:
            return out
        have = {m.part.lower() for m in igb.load_model(out).meshes}
        drop = [p for p in drop if p.lower() in have]
        if not drop:
            return out
        if len(drop) >= len(have):
            raise ValueError("Deixe pelo menos uma peça marcada.")
        return igb.remove_parts(out, drop)

    def build(self) -> bytes | None:
        if self.data is None:
            messagebox.showinfo("Mannequin", "Escolha um traje com skin animável.", parent=self.win)
            return None
        v = self.view
        if self.animated.get() and not self.static_model:
            return self._build_animated()
        if self.static_model:
            try:
                out, info = MQ.transform_igb(self.data, self._scale(), self.yaw.get(), self._offset(), static=True)
                out = MQ.ensure_scene(self._without_hidden(out), self._roots())
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("Mannequin", f"Não consegui gravar: {e}", parent=self.win)
                return None
            self._info = info
            return out
        self.win.configure(cursor="watch")
        self.win.update_idletasks()
        try:
            out, info = MQ.bake(self.data, v.cur, v.t, self.yaw.get(), v.lock.get(), self.floor.get(), self.front.get(),
                                self._scale(), v.mirror.get(), self.bolt_models, self._offset(),
                                bone_rot=self.bone_rot)
            out = MQ.ensure_scene(self._without_hidden(out), self._roots())
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Mannequin", f"Não consegui gravar a pose: {e}", parent=self.win)
            return None
        finally:
            self.win.configure(cursor="")
        self._info = info
        return out

    # ---- mannequin animado --------------------------------------------------------------
    def _set_of(self, a) -> str | None:
        src = getattr(a, "source", None)
        return next((p for p in getattr(self, "_set_paths", []) if os.path.splitext(os.path.basename(p))[0] == src), None)

    def edit_anim(self):
        """Editor de animação (cortar, loop, espelhar, girar) com a animação escolhida embaixo da prévia."""
        v = self.view
        if self.static_model or v.skel is None:
            return messagebox.showinfo("Mannequin", "Escolha um traje com skin animável.", parent=self.win)
        if v.cur is None or self._set_of(v.cur) is None:
            return messagebox.showinfo("Mannequin", "Escolha embaixo da prévia a animação que quer editar.", parent=self.win)
        from . import animedit_ui
        v.stop()
        ed = animedit_ui.AnimEditor(self.host, self._set_of(v.cur), v.cur.name, skin=self.data,
                                    skin_label=os.path.basename(self._body_path()))
        ed.on_saved = lambda: self.load()   # a animação gravada aparece na lista daqui

    def _roots(self) -> list[str]:
        """Pastas de jogo abertas (para achar arquivos que servem de modelo)."""
        roots = [getattr(self.proj, "root", "")] + [getattr(p, "root", "") for p in getattr(self.host, "projects", [])]
        return [x for x in roots if x]

    def _build_animated(self) -> bytes | None:
        from . import animedit
        v = self.view
        if v.cur is None or not hasattr(v.cur, "tracks"):
            messagebox.showinfo("Mannequin", "Escolha embaixo da prévia a animação que o mannequin vai tocar.", parent=self.win)
            return None
        self.win.configure(cursor="watch")
        self.win.update_idletasks()
        try:
            lock = v.lock.get()
            edit = animedit.Edit(mirror=v.mirror.get(), yaw=self.yaw.get() + self._turn_now(), lock_root=lock)
            baked = animedit.bake(v.skel, v.cur, edit)
            off = MQ.path_offsets(self.path_keys, baked.times, self._mover())   # (n, 3): uma posição por quadro
            if self.floor.get():   # o mesmo chão da prévia (o do 1º quadro da animação)
                off[:, 2] += self._anim_floor() * self._scale()
            data = self.data
            if abs(self._scale() - 1.0) > 1e-6:
                data = MQ.transform_igb(data, self._scale())[0]
            setp = self._set_of(v.cur)
            first = core.read(setp) if setp else None
            donor = animedit.find_donor(self._roots(), igb.Reader(data).version, first)
            out = animedit.write_mannequin(data, donor, baked, v.skel, self._scale(), off)
            out = self._without_hidden(out)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Mannequin", f"Não consegui gravar o mannequin animado: {e}", parent=self.win)
            return None
        finally:
            self.win.configure(cursor="")
        self._info = {"vertices": sum(len(m.pos) for m in self.model.meshes), "anim": baked.duration}
        return out

    def _pose_text(self) -> str:
        v = self.view
        if self.animated.get() and not self.static_model and v.cur is not None:
            txt = (f"animação '{v.cur.name}' inteira ({v.cur.duration:.2f} s, em loop)"
                   + (" espelhada" if v.mirror.get() else ""))
            drop = self._dropped()
            return txt + (f", sem: {', '.join(drop)}" if drop else "")
        if self.static_model:
            txt = "pose que já está no arquivo"
        else:
            txt = (f"'{v.cur.name}' em {v.t:.2f} s" + (" (espelhada)" if v.mirror.get() else "")) if v.cur is not None else "pose de repouso"
        drop = self._dropped()
        return txt + (f", sem: {', '.join(drop)}" if drop else "")

    def save(self):
        if not self.dest:
            return messagebox.showinfo("Mannequin", "Não sei onde fica o mannequin desta skin (o nome do arquivo não é um "
                                       "número de skin). Use 'Exportar .igb...'.", parent=self.win)
        rel = self._rel(self.dest)
        exists = os.path.isfile(self.dest)
        if not messagebox.askyesno("Mannequin", f"Gravar o mannequin com a {self._pose_text()}, girado {self.yaw.get():.0f}°, tamanho {self._scale():.2f}x?\n\n{rel}\n\n"
                                   + ("O atual é substituído (vai para os backups da sessão)." if exists else "Arquivo novo."),
                                   parent=self.win):
            return
        out = self.build()
        if out is None:
            return
        try:
            if self._owned(self.dest):
                core.write_file(self.proj, self.dest, out)
            else:  # fora do jogo aberto: guarda o anterior como .bak ao lado
                os.makedirs(os.path.dirname(self.dest), exist_ok=True)
                if os.path.isfile(self.dest) and not os.path.isfile(self.dest + ".bak"):
                    os.replace(self.dest, self.dest + ".bak")
                with open(self.dest, "wb") as f:
                    f.write(out)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Mannequin", f"Não consegui gravar: {e}", parent=self.win)
        _after_change(self.host)
        msg = f"Mannequin gravado: {rel} ({self._pose_text()}, {self._info['vertices']} vértices)"
        if self._info.get("bolton_error"):
            messagebox.showwarning("Mannequin", "O mannequin foi gravado, mas SEM as armas: este formato de skin ainda não "
                                   "aceita peças extras presas.\n\n(" + self._info["bolton_error"] + ")\n\nA pose, o tamanho "
                                   "e a posição foram gravados normalmente.", parent=self.win)
            msg += "  ·  sem as armas"
        self.status.configure(text=msg)
        try:
            self.host.status(msg)
        except Exception:
            pass

    def _owned(self, p) -> bool:
        try:
            return bool(self.proj.owns(p))
        except Exception:  # noqa: BLE001
            return False

    def export(self):
        out = self.build()
        if out is None:
            return
        p = filedialog.asksaveasfilename(parent=self.win, title="Exportar mannequin", defaultextension=".igb",
                                         initialfile=os.path.basename(self.dest or "mannequin.igb"), filetypes=[("IGB", "*.igb")])
        if p:
            with open(p, "wb") as f:
                f.write(out)
            self.status.configure(text=f"Exportado: {p}")
