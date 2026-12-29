"""Janela do Editor de Imagem: tela com zoom, ferramentas, camadas, histórico, menus e atalhos no estilo do Photoshop."""
from __future__ import annotations

import json
import math
import os
import shutil
import sys
import tkinter as tk
import weakref
from tkinter import filedialog, messagebox, simpledialog, ttk

import numpy as np
from PIL import Image, ImageTk

import imgload
import theme as th

from . import clip, dialogs, ops, psd, rapido
from .doc import BLEND_MODES, BLEND_NAMES, GROUP_BLENDS, Document, Layer
from .icons import icon

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(HERE, "settings.json")
MODELOS = os.path.join(HERE, "modelos")  # modelos .psd do usuário (HUD, ícone, banner...)
HUD_TEMPLATE = os.path.join(MODELOS, "HUD padrão.psd")  # base dos HUDs (placa de metal + moldura preta)
PORTRAIT = "Retrato"
MASK_NAME = "MÁSCARA do ícone"
MASK_SHAPES = ["Círculo (como os do jogo)", "Quadrado arredondado", "Quadrado"]

OPEN_TYPES = [("Imagens", "*.psd *.psb *.png *.jpg *.jpeg *.bmp *.tga *.gif *.webp *.tif *.tiff *.dds *.ico *.igb"),
              ("Photoshop", "*.psd *.psb"), ("PNG", "*.png"), ("JPEG", "*.jpg *.jpeg"), ("IGB do jogo (HUD, ícones, texturas)", "*.igb"),
              ("Todos", "*.*")]

TOOLS = [
    ("move", "Mover", "move", "V"),
    ("marquee", "Seleção retangular / elíptica", "marquee", "M"),
    ("lasso", "Laço (livre / poligonal)", "lasso", "L"),
    ("wand", "Varinha mágica", "wand", "W"),
    ("crop", "Recortar", "crop", "C"),
    ("eyedropper", "Conta-gotas", "eyedropper", "I"),
    ("brush", "Pincel", "brush", "B"),
    ("clone", "Carimbo (Alt+clique marca a origem)", "clone", "S"),
    ("eraser", "Borracha", "eraser", "E"),
    ("bucket", "Balde de tinta", "bucket", "G"),
    ("gradient", "Degradê", "gradient", "G"),
    ("text", "Texto", "text", "T"),
    ("shape", "Formas", "shape", "U"),
    ("hand", "Mão (ou segure Espaço)", "hand", "H"),
    ("zoom", "Zoom (Alt+clique afasta)", "zoom", "Z"),
]
TOOL_HINTS = {
    "move": "Arraste para mover a camada (com seleção, move só o selecionado). Setas movem 1 px, Shift+setas 10 px.",
    "marquee": "Arraste para selecionar. Shift soma, Alt subtrai. Ctrl+D tira a seleção.",
    "lasso": "Arraste para desenhar a seleção. No modo poligonal: cliques marcam pontos, duplo clique fecha.",
    "wand": "Clique numa cor para selecionar a área parecida. Shift soma, Alt subtrai.",
    "crop": "Arraste a área e aperte Enter para recortar (Esc cancela).",
    "eyedropper": "Clique para pegar a cor da frente (Alt: cor de fundo).",
    "brush": "Pinte com a cor da frente. [ e ] mudam o tamanho; Shift+clique faz linha reta; Alt+clique pega cor.",
    "clone": "Alt+clique marca a origem; depois pinte para copiar dali.",
    "eraser": "Apaga para transparente (na máscara, pinta com a cor de fundo).",
    "bucket": "Clique para preencher a área de cor parecida com a cor da frente.",
    "gradient": "Arraste para desenhar o degradê (dentro da seleção, se houver).",
    "text": "Clique para criar um texto; clique num texto existente para editar.",
    "shape": "Arraste para desenhar a forma numa camada nova. Shift deixa quadrado/círculo.",
    "hand": "Arraste para mover a vista.",
    "zoom": "Clique aproxima, Alt+clique afasta. A roda do mouse com Ctrl também dá zoom.",
}

PRESETS = [
    ("HUD do personagem (256 x 256)", 256, 256),
    ("HUD do personagem (128 x 128)", 128, 128),
    ("Ícone de poder (64 x 64)", 64, 64),
    ("Banner do personagem (256 x 64)", 256, 64),
    ("Folha de ícones (256 x 256)", 256, 256),
    ("Tela de loading (1024 x 512)", 1024, 512),
    ("Retrato do menu (256 x 256)", 256, 256),
    ("Personalizado", 512, 512),
]

SEL_MODES = [("new", "Nova"), ("add", "Somar"), ("sub", "Subtrair"), ("and", "Interseção")]
GRAD_KINDS = [("linear", "Linear"), ("radial", "Radial"), ("angle", "Angular"), ("reflected", "Refletido"), ("diamond", "Losango")]
SHAPES = [("rect", "Retângulo"), ("round", "Retângulo arredondado"), ("ellipse", "Elipse"), ("line", "Linha")]


# Alt no estado do evento do Tk: no Windows é 0x20000 (o 0x8 lá é o Num Lock, que deixava todo clique em "Subtrair")
ALT_MASK = 0x20000 if sys.platform == "win32" else 0x8


def has_alt(e) -> bool:
    return bool(e.state & ALT_MASK)


# o que é de cada aba (documento); o resto (ferramenta, cores, opções) é da janela
TAB_ATTRS = ("doc", "path", "doc_title", "dirty", "active_id", "edit_mask", "sel", "last_sel", "zoom", "ox", "oy", "hist", "hidx",
             "_compo", "crop_rect", "lasso_pts", "clone_src", "clone_off", "_last_paint", "on_apply", "apply_label", "_import_path",
             "_tab_id", "_blank")


def load_settings() -> dict:
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(d: dict):
    try:
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, ensure_ascii=False)
    except OSError:
        pass


def open_image_file(path: str) -> Document:
    """.psd/.psb com camadas; PNG/JPG/...; .igb do jogo (primeira imagem embutida)."""
    low = path.lower()
    with open(path, "rb") as f:
        data = f.read()
    if data[:4] == b"8BPS":
        try:
            return psd.read_psd(data)
        except psd.PsdError as e:  # último recurso: só a imagem mesclada, pelo Pillow
            im = Image.open(path)
            rgba = np.asarray(im.convert("RGBA")).copy()
            doc = Document(rgba.shape[1], rgba.shape[0])
            doc.layers = [Layer("Fundo", rgba)]
            doc.warnings.append(f"Camadas não lidas ({e}); abri só a imagem mesclada.")
            return doc
    if low.endswith(".igb"):
        from galeria import igb  # só se o módulo galeria existir
        ims = igb.images(data)
        if not ims:
            raise ValueError("Este IGB não tem imagens embutidas.")
        label, rgba = ims[0]
        doc = Document(rgba.shape[1], rgba.shape[0])
        doc.layers = [Layer(label or "Imagem", np.ascontiguousarray(rgba))]
        if len(ims) > 1:
            for label, rgba in ims[1:]:
                lay = Layer(label or "Imagem", np.ascontiguousarray(rgba))
                lay.visible = False
                doc.layers.append(lay)
            doc.warnings.append(f"O IGB tem {len(ims)} imagens: cada uma virou uma camada (só a primeira visível).")
        doc.source_info = "IGB do jogo"
        return doc
    im = Image.open(path)
    frames = getattr(im, "n_frames", 1)
    im.seek(0)
    rgba = np.asarray(im.convert("RGBA")).copy()
    doc = Document(rgba.shape[1], rgba.shape[0])
    doc.layers = [Layer("Fundo", rgba)]
    doc.source_info = f"{im.format or os.path.splitext(path)[1][1:].upper()} {im.size[0]}x{im.size[1]}"
    if frames > 1 and (im.format or "").upper() not in ("PSD",):
        doc.warnings.append(f"O arquivo tem {frames} quadros: só o primeiro foi aberto.")
    return doc


class ImageEditor(tk.Toplevel):
    def __init__(self, master, host=None, path: str | None = None, image=None, title: str | None = None,
                 on_apply=None, apply_label: str | None = None, preset: str | None = None):
        super().__init__(master)
        self.withdraw()
        self.host = host
        self.on_apply = on_apply
        self.apply_label = apply_label or "Aplicar no jogo"
        self.cfg = load_settings()
        self.configure(bg=th.BG)
        self.geometry(self.cfg.get("geometry") or f"{th.px(1360)}x{th.px(860)}")
        self.minsize(th.px(900), th.px(560))
        self.title("Editor de Imagem")
        try:
            import docking
            docked = docking.offer(self, "imagem")   # aberto pela janela principal: vira aba dela
        except ImportError:                          # editor rodando sozinho
            docked = False
        self.doc: Document = Document(256, 256)
        self.path: str | None = None
        self.doc_title = title or "Sem título"
        self.dirty = False
        self.active_id: int | None = None
        self.edit_mask = False
        self.sel: np.ndarray | None = None
        self.last_sel: np.ndarray | None = None
        self.fg = tuple(self.cfg.get("fg", (0, 0, 0)))
        self.bg_color = tuple(self.cfg.get("bg", (255, 255, 255)))
        self.recent_colors: list = [tuple(c) for c in self.cfg.get("recent_colors", [])][:12]
        self.tool = "brush"
        self.zoom = 1.0
        self.ox = self.oy = 0.0
        self.hist: list = []
        self.hidx = -1
        self._compo = rapido.Composto()   # imagem final, refeita só onde muda
        self._tela = None        # o que está pintado: (composto, zoom, recorte, tamanho, imagem)
        self._vivo = None        # camada sendo arrastada/transformada (quadros rápidos de imagem/rapido.py)
        self._red = {}
        self._prev_job = self._prev_key = None
        self._assenta_job = None  # refazer a tela com qualidade cheia, um instante depois do gesto
        self._falta_pintar = False
        self._zoom_job = None
        self._nivel = None        # (composto, versão, fator, imagem reduzida): só para a roda do mouse
        self._render_job = None
        self._photo = None
        self._drag = None
        self._sel_mov = (0, 0)   # quanto a seleção já andou no arrasto em andamento
        self._tf_job = None
        self._space = False
        self.tf = None           # transformação livre em andamento
        self.crop_rect = None
        self.lasso_pts: list = []
        self.clone_src = None
        self.clone_off = None
        self._last_paint = None
        self._checker_cache = {}
        self._thumbs = {}
        self.show_hud_guide = tk.BooleanVar(value=self.cfg.get("hud_guide", False))
        self.show_preview = tk.BooleanVar(value=self.cfg.get("game_preview", True))
        self._import_path = None
        self.tabs: list = []
        self.cur = -1
        self._tab_seq = 0
        self._tab_id = 0
        self._blank = False
        self._pc_watches = {}
        self._build_vars()
        self._build()
        self._bind_keys()
        self.protocol("WM_DELETE_WINDOW", self.close)
        self._add_tab()
        self.after(10, lambda: self.open_in_tab(path=path, image=image, title=title, on_apply=on_apply,
                                                apply_label=apply_label, preset=preset))
        if not docked:
            self.deiconify()
        self.after(50, self.focus_force)

    # ================================================================= variáveis das ferramentas
    def _build_vars(self):
        c = self.cfg.get("tools", {})
        self.v = dict(
            size=tk.IntVar(value=c.get("size", 20)), hardness=tk.IntVar(value=c.get("hardness", 80)),
            opacity=tk.IntVar(value=c.get("opacity", 100)), flow=tk.IntVar(value=c.get("flow", 100)),
            pencil=tk.BooleanVar(value=False), sel_shape=tk.StringVar(value="Retângulo"),
            sel_mode=tk.StringVar(value="Nova"), feather=tk.IntVar(value=0), lasso_poly=tk.BooleanVar(value=False),
            tol=tk.IntVar(value=c.get("tol", 32)), contiguous=tk.BooleanVar(value=True), sample_all=tk.BooleanVar(value=False),
            grad_kind=tk.StringVar(value="Linear"), grad_mode=tk.StringVar(value="Frente → Fundo"), grad_reverse=tk.BooleanVar(value=False),
            shape_kind=tk.StringVar(value="Retângulo"), shape_fill=tk.BooleanVar(value=True), shape_stroke=tk.IntVar(value=0),
            shape_radius=tk.IntVar(value=12), move_auto=tk.BooleanVar(value=False), crop_ratio=tk.StringVar(value="Livre"),
            fill_opacity=tk.IntVar(value=100), clone_aligned=tk.BooleanVar(value=True),
            tf_w=tk.DoubleVar(value=100), tf_h=tk.DoubleVar(value=100), tf_a=tk.DoubleVar(value=0), tf_keep=tk.BooleanVar(value=True),
        )

    # ================================================================= interface
    def _build(self):
        # cabeçalho com menus
        head = tk.Frame(self, bg=th.CHROME)
        head.pack(fill="x")
        row = tk.Frame(head, bg=th.CHROME)
        row.pack(fill="x", padx=8, pady=3)
        tk.Label(row, text="Ps", font=(th.UI_B[0], 9, "bold"), bg="#31a8ff", fg="#001e36", width=3).pack(side="left")
        tk.Label(row, text="Editor de Imagem", font=th.UI_B, bg=th.CHROME, fg=th.STRONG).pack(side="left", padx=(6, 10))
        self.menus = self._build_menus()
        for label, menu in self.menus:
            b = th.ToolButton(row, text=label, kind="ghost", bg=th.CHROME, padx=7, pady=1, font=th.UI_S)
            b.command = lambda b=b, m=menu: m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height() + 2)
            b.pack(side="left", padx=1)
        self.apply_slot = tk.Frame(row, bg=th.CHROME)
        self.apply_slot.pack(side="right")
        pc = th.Button(row, text="Abrir no PhotoCraft", command=self.open_photocraft)
        pc.pack(side="right", padx=(6, 2))
        th.tooltip(pc, "Edita no PhotoCraft (editor completo). Ao salvar lá, as mudanças podem voltar para cá.")
        self.title_lbl = tk.Label(row, text="", font=th.UI_S, bg=th.CHROME, fg=th.DIM)
        self.title_lbl.pack(side="right", padx=8)
        th.hline(self)
        # abas (um documento por aba)
        self.tabbar = tk.Frame(self, bg=th.CHROME)
        self.tabbar.pack(fill="x")
        # barra de opções da ferramenta
        self.optbar = tk.Frame(self, bg=th.PANEL, height=th.px(40))
        self.optbar.pack(fill="x")
        th.hline(self)
        # status
        sb = tk.Frame(self, bg=th.CHROME)
        sb.pack(fill="x", side="bottom")
        self.status_lbl = tk.Label(sb, text="", font=th.UI_XS, bg=th.CHROME, fg=th.DIM, anchor="w")
        self.status_lbl.pack(side="left", fill="x", expand=True, padx=8, pady=2)
        self.info_lbl = tk.Label(sb, text="", font=th.MONO_XS, bg=th.CHROME, fg=th.DIM)
        self.info_lbl.pack(side="right", padx=8)
        self.zoom_lbl = tk.Label(sb, text="100%", font=th.MONO_XS, bg=th.CHROME, fg=th.FG, cursor="hand2")
        self.zoom_lbl.pack(side="right", padx=8)
        self.zoom_lbl.bind("<Button-1>", lambda e: self.zoom_fit())
        body = tk.Frame(self, bg=th.BG)
        body.pack(fill="both", expand=True)
        # caixa de ferramentas
        tb = tk.Frame(body, bg=th.PANEL, width=th.px(46))
        tb.pack(side="left", fill="y")
        self.tool_btns = {}
        for key, label, ic, sc in TOOLS:
            b = tk.Label(tb, image=icon(ic, th.px(20), th.FG, th.ACCENT), bg=th.PANEL, width=th.px(34), height=th.px(30), cursor="hand2")
            b.pack(padx=th.px(5), pady=1)
            b.bind("<Button-1>", lambda e, k=key: self.set_tool(k))
            th.tooltip(b, f"{label}  ({sc})")
            self.tool_btns[key] = b
        tk.Frame(tb, bg=th.LINE, height=1).pack(fill="x", pady=6, padx=6)
        # cores frente/fundo (estilo Photoshop)
        self.col_canvas = tk.Canvas(tb, width=th.px(40), height=th.px(44), bg=th.PANEL, highlightthickness=0)
        self.col_canvas.pack(pady=2)
        self.col_canvas.bind("<Button-1>", self._color_click)
        th.tooltip(self.col_canvas, "Cor da frente / de fundo (clique para escolher). X troca, D volta para preto e branco.")
        # painel direito
        right = tk.Frame(body, bg=th.PANEL, width=th.px(300))
        right.pack(side="right", fill="y")
        right.pack_propagate(False)
        tk.Frame(body, bg=th.LINE, width=1).pack(side="right", fill="y")
        self._build_right(right)
        # tela
        cf = tk.Frame(body, bg=th.BG)
        cf.pack(side="left", fill="both", expand=True)
        self.cv = tk.Canvas(cf, bg=th.mix(th.BG, "#000000", .35) if th.MODE == "dark" else "#c8ccd2",
                            highlightthickness=0, cursor="crosshair")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<Configure>", lambda e: self.request_render())
        self.cv.bind("<ButtonPress-1>", self.on_press)
        self.cv.bind("<B1-Motion>", self.on_drag)
        self.cv.bind("<ButtonRelease-1>", self.on_release)
        self.cv.bind("<Double-Button-1>", self.on_double)
        self.cv.bind("<Motion>", self.on_motion)
        self.cv.bind("<Leave>", lambda e: self.cv.delete("cursor"))
        self.cv.bind("<ButtonPress-2>", self._pan_start)
        self.cv.bind("<B2-Motion>", self._pan_move)
        self.cv.bind("<MouseWheel>", self.on_wheel)
        self.cv.bind("<Button-3>", self.canvas_menu)
        self.set_tool("brush")
        self._draw_colors()

    def _build_right(self, right):
        # cores recentes + prévia como no jogo
        top = tk.Frame(right, bg=th.PANEL)
        top.pack(fill="x")
        self._top_frame = top
        th.area_title(top, "Cor") if hasattr(th, "area_title") else None
        crow = tk.Frame(top, bg=th.PANEL)
        crow.pack(fill="x", padx=10, pady=(0, 6))
        self.hex_var = tk.StringVar(value=ops.rgb_hex(self.fg))
        tk.Label(crow, text="Frente", font=th.UI_XS, bg=th.PANEL, fg=th.DIM).pack(side="left")
        e = ttk.Entry(crow, textvariable=self.hex_var, width=9)
        e.pack(side="left", padx=6)
        e.bind("<Return>", lambda ev: self._hex_set())
        self.recent_row = tk.Frame(top, bg=th.PANEL)
        self.recent_row.pack(fill="x", padx=10, pady=(0, 6))
        pal = tk.Frame(top, bg=th.PANEL)
        pal.pack(fill="x", padx=10, pady=(0, 6))
        base = ["#000000", "#ffffff", "#7f7f7f", "#e53935", "#fb8c00", "#fdd835", "#43a047", "#00acc1", "#1e88e5", "#5e35b1",
                "#d81b60", "#6d4c41"]
        for hx in base:
            sw = tk.Label(pal, bg=hx, width=2, relief="solid", bd=1, cursor="hand2")
            sw.pack(side="left", padx=1)
            sw.bind("<Button-1>", lambda ev, hx=hx: self.set_fg(ops.hex_rgb(hx)))
            sw.bind("<Button-3>", lambda ev, hx=hx: self.set_bg(ops.hex_rgb(hx)))
        self.prev_frame = tk.Frame(right, bg=th.PANEL)
        self.prev_frame.pack(fill="x")
        self.prev_title = th.area_title(self.prev_frame, "Prévia (cartão do personagem)")
        self.prev_lbl = tk.Label(self.prev_frame, bg=th.PANEL)
        self.prev_lbl.pack(pady=(0, 6))
        if not self.show_preview.get():
            self.prev_frame.pack_forget()
        # histórico (embaixo, altura fixa) e camadas (ocupam o resto)
        hf = tk.Frame(right, bg=th.PANEL)
        hf.pack(side="bottom", fill="x")
        self._hist_frame = hf
        lay = tk.Frame(right, bg=th.PANEL)
        lay.pack(fill="both", expand=True)
        th.area_title(lay, "Camadas")
        prow = tk.Frame(lay, bg=th.PANEL)
        prow.pack(fill="x", padx=8, pady=(0, 4))
        self.blend_var = tk.StringVar()
        self.blend_cb = ttk.Combobox(prow, textvariable=self.blend_var, state="readonly", width=17,
                                     values=[v for k, v in BLEND_MODES if k])
        self.blend_cb.pack(side="left")
        self.blend_cb.bind("<<ComboboxSelected>>", lambda e: self._set_blend())
        tk.Label(prow, text="Opac.", font=th.UI_XS, bg=th.PANEL, fg=th.DIM).pack(side="left", padx=(6, 2))
        self.opac_var = tk.IntVar(value=100)
        sp = ttk.Spinbox(prow, from_=0, to=100, textvariable=self.opac_var, width=4, command=self._set_opacity)
        sp.pack(side="left")
        sp.bind("<Return>", lambda e: self._set_opacity())
        sp.bind("<FocusOut>", lambda e: self._set_opacity())
        prow2 = tk.Frame(lay, bg=th.PANEL)
        prow2.pack(fill="x", padx=8, pady=(0, 4))
        self.lock_var = tk.BooleanVar(value=False)
        th.Check(prow2, text="Travar transparência", variable=self.lock_var, command=self._set_lock).pack(side="left")
        self.opac_scale = ttk.Scale(prow2, from_=0, to=100, orient="horizontal", length=th.px(90),
                                    command=lambda v: (self.opac_var.set(int(float(v))), self._set_opacity(live=True)))
        self.opac_scale.pack(side="right")
        self.opac_scale.bind("<ButtonRelease-1>", lambda e: self._set_opacity())
        lf = tk.Frame(lay, bg=th.BG, highlightthickness=1, highlightbackground=th.LINE)
        lf.pack(fill="both", expand=True, padx=8)
        self.lv = tk.Canvas(lf, bg=th.BG, highlightthickness=0)
        vsb = ttk.Scrollbar(lf, orient="vertical", command=self.lv.yview)
        self.lv.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.lv.pack(side="left", fill="both", expand=True)
        self.lv.bind("<ButtonPress-1>", self._lv_press)
        self.lv.bind("<B1-Motion>", self._lv_drag)
        self.lv.bind("<ButtonRelease-1>", self._lv_release)
        self.lv.bind("<Double-Button-1>", self._lv_double)
        self.lv.bind("<Button-3>", self._lv_menu)
        self.lv.bind("<MouseWheel>", lambda e: self.lv.yview_scroll(-e.delta // 120, "units"))
        self.lv.bind("<Configure>", lambda e: self.refresh_layers())
        brow = tk.Frame(lay, bg=th.PANEL)
        brow.pack(fill="x", padx=8, pady=4)
        for ic, tip, cmd in (("fx", "Efeitos (sombra, contorno, brilho...)", self.effects_menu),
                             ("mask", "Adicionar máscara de camada", lambda: self.add_mask("reveal")),
                             ("adjust", "Ajustes (brilho, matiz, níveis...)", self.adjust_menu),
                             ("group", "Novo grupo", self.group_layers),
                             ("plus", "Nova camada (Ctrl+Shift+N)", self.new_layer),
                             ("up", "Subir camada (Ctrl+])", lambda: self.move_layer(1)),
                             ("down", "Descer camada (Ctrl+[)", lambda: self.move_layer(-1)),
                             ("trash", "Excluir camada", self.delete_layer)):
            b = tk.Label(brow, image=icon(ic, th.px(18), th.FG, th.ACCENT), bg=th.PANEL, cursor="hand2")
            b.pack(side="right" if ic in ("trash", "down", "up", "plus", "group") else "left", padx=3)
            b.bind("<Button-1>", lambda e, c=cmd, w=b: c() if c not in (self.effects_menu, self.adjust_menu) else c(w))
            th.tooltip(b, tip)
        th.area_title(hf, "Histórico")
        hl = tk.Frame(hf, bg=th.BG, highlightthickness=1, highlightbackground=th.LINE)
        hl.pack(fill="x", padx=8, pady=(0, 8))
        self.hist_lb = tk.Listbox(hl, height=8, bg=th.BG, fg=th.FG, selectbackground=th.SEL, selectforeground=th.SEL_FG,
                                  highlightthickness=0, relief="flat", font=th.UI_S, activestyle="none", exportselection=False)
        hsb = ttk.Scrollbar(hl, orient="vertical", command=self.hist_lb.yview)
        self.hist_lb.configure(yscrollcommand=hsb.set)
        hsb.pack(side="right", fill="y")
        self.hist_lb.pack(fill="x")
        self.hist_lb.bind("<<ListboxSelect>>", lambda e: self._hist_click())

    # ================================================================= menus
    def _menu(self, items):
        m = tk.Menu(self, tearoff=0)
        for it in items:
            if it is None:
                m.add_separator()
            elif isinstance(it[1], list):
                m.add_cascade(label=it[0], menu=self._menu(it[1]))
            elif isinstance(it[1], tk.BooleanVar):
                m.add_checkbutton(label=it[0], variable=it[1], command=it[2] if len(it) > 2 else None)
            else:
                m.add_command(label=it[0], command=it[1], accelerator=it[2] if len(it) > 2 else "")
        return m

    def _build_menus(self):
        adj = [("Brilho/Contraste...", lambda: self.adjust("bc")), ("Níveis...", lambda: self.adjust("levels"), "Ctrl+L"),
               ("Exposição...", lambda: self.adjust("exposure")), None,
               ("Vibratilidade...", lambda: self.adjust("vibrance")),
               ("Matiz/Saturação...", lambda: self.adjust("hue"), "Ctrl+U"), ("Equilíbrio de cores...", lambda: self.adjust("balance"), "Ctrl+B"),
               ("Misturador de canais...", lambda: self.adjust("mixer")), ("Corresponder cor...", self.match_color),
               ("Mapa de degradê (frente → fundo)", lambda: self.quick_adjust("Mapa de degradê", lambda a: ops.gradient_map(a, self.fg, self.bg_color))),
               None,
               ("Inverter", lambda: self.quick_adjust("Inverter", ops.invert), "Ctrl+I"),
               ("Dessaturar", lambda: self.quick_adjust("Dessaturar", ops.desaturate), "Ctrl+Shift+U"),
               ("Limiar...", lambda: self.adjust("threshold")), ("Posterizar...", lambda: self.adjust("posterize")),
               ("Trocar canais (RGB → BGR)", lambda: self.quick_adjust("Trocar canais", lambda a: ops.channel_mixer_swap(a, "bgr")))]
        self._adj_items = adj
        menus = [
            ("Arquivo", self._menu([
                ("Novo...", self.new_dialog, "Ctrl+N"), ("Abrir...", self.open_dialog, "Ctrl+O"),
                ("Abrir recente", [(p, lambda p=p: self.open_path(p)) for p in self.cfg.get("recent", [])] or [("(vazio)", lambda: None)]),
                ("Inserir imagem como camada...", self.place_dialog, "Shift+Ctrl+P"), None,
                ("Salvar (.psd)", self.save, "Ctrl+S"), ("Salvar como...", self.save_as, "Shift+Ctrl+S"), None,
                ("Exportar PNG...", lambda: self.export("png"), "Alt+Shift+Ctrl+W"), ("Exportar JPG...", lambda: self.export("jpg")),
                ("Exportar camada atual como PNG...", self.export_layer), None,
                ("Abrir no PhotoCraft", self.open_photocraft), ("Trocar o PhotoCraft usado...", self.pick_photocraft), None,
                ("Fechar aba", self.close_tab, "Ctrl+W"), ("Fechar janela", self.close)])),
            ("Editar", self._menu([
                ("Desfazer", self.undo, "Ctrl+Z"), ("Refazer", self.redo, "Shift+Ctrl+Z"), None,
                ("Recortar", self.cut, "Ctrl+X"), ("Copiar", self.copy, "Ctrl+C"), ("Copiar mesclado", lambda: self.copy(merged=True), "Shift+Ctrl+C"),
                ("Colar", self.paste, "Ctrl+V"), ("Limpar", self.clear, "Del"), None,
                ("Preencher com a cor da frente", lambda: self.fill_sel(self.fg), "Alt+Backspace"),
                ("Preencher com a cor de fundo", lambda: self.fill_sel(self.bg_color), "Ctrl+Backspace"),
                ("Traçar contorno da seleção...", self.stroke_sel), None,
                ("Transformação livre", self.free_transform, "Ctrl+T"),
                ("Transformar", [("Girar 180°", lambda: self.quick_tf(angle=180)), ("Girar 90° horário", lambda: self.quick_tf(angle=-90)),
                                 ("Girar 90° anti-horário", lambda: self.quick_tf(angle=90)), None,
                                 ("Espelhar na horizontal", lambda: self.quick_tf(fh=True)),
                                 ("Espelhar na vertical", lambda: self.quick_tf(fv=True))])])),
            ("Imagem", self._menu([
                ("Ajustes", adj), None,
                ("Tamanho da imagem...", self.image_size, "Alt+Ctrl+I"), ("Tamanho da tela...", self.canvas_size, "Alt+Ctrl+C"),
                ("Rotação da imagem", [("180°", lambda: self.rotate_doc(180)), ("90° horário", lambda: self.rotate_doc(-90)),
                                       ("90° anti-horário", lambda: self.rotate_doc(90)), None,
                                       ("Espelhar tela na horizontal", lambda: self.flip_doc(True)),
                                       ("Espelhar tela na vertical", lambda: self.flip_doc(False))]),
                ("Recortar para a seleção", self.crop_to_sel), ("Aparar transparência", self.trim_doc)])),
            ("Camada", self._menu([
                ("Nova camada", self.new_layer, "Shift+Ctrl+N"), ("Duplicar camada", self.duplicate_layer),
                ("Excluir camada", self.delete_layer), ("Renomear...", self.rename_layer), None,
                ("Camada via cópia", self.layer_via_copy, "Ctrl+J"), ("Camada via recorte", lambda: self.layer_via_copy(cut=True), "Shift+Ctrl+J"),
                ("Agrupar camadas", self.group_layers, "Ctrl+G"), ("Desagrupar", self.ungroup, "Shift+Ctrl+G"), None,
                ("Máscara de camada", [("Revelar tudo", lambda: self.add_mask("reveal")), ("Ocultar tudo", lambda: self.add_mask("hide")),
                                       ("Revelar seleção", lambda: self.add_mask("sel")), None,
                                       ("Editar máscara / pixels", self.toggle_mask_edit, "Ctrl+\\"),
                                       ("Ativar/desativar máscara", self.toggle_mask), ("Inverter máscara", self.invert_mask),
                                       ("Aplicar máscara", self.apply_mask), ("Excluir máscara", self.delete_mask)]),
                ("Criar/soltar máscara de recorte", self.toggle_clip, "Alt+Ctrl+G"),
                ("Efeitos de camada", [(n, lambda k=k: self.layer_effect(k)) for k, n in self.EFFECTS]),
                ("Rasterizar texto", self.rasterize), None,
                ("Organizar", [("Trazer para frente", lambda: self.move_layer(99), "Shift+Ctrl+]"), ("Avançar", lambda: self.move_layer(1), "Ctrl+]"),
                               ("Recuar", lambda: self.move_layer(-1), "Ctrl+["), ("Enviar para trás", lambda: self.move_layer(-99), "Shift+Ctrl+[")]),
                ("Alinhar na tela", [("Esquerda", lambda: self.align("l")), ("Centro horizontal", lambda: self.align("ch")),
                                     ("Direita", lambda: self.align("r")), None, ("Topo", lambda: self.align("t")),
                                     ("Centro vertical", lambda: self.align("cv")), ("Base", lambda: self.align("b")), None,
                                     ("Centralizar", lambda: self.align("c"))]),
                ("Ajustar à tela (preencher)", lambda: self.fit_layer(True)), ("Ajustar à tela (caber)", lambda: self.fit_layer(False)), None,
                ("Mesclar abaixo", self.merge_down, "Ctrl+E"), ("Mesclar visíveis", self.merge_visible, "Shift+Ctrl+E"),
                ("Achatar imagem", self.flatten)])),
            ("Selecionar", self._menu([
                ("Tudo", self.select_all, "Ctrl+A"), ("Desmarcar", self.deselect, "Ctrl+D"), ("Selecionar novamente", self.reselect, "Shift+Ctrl+D"),
                ("Inverter", self.invert_sel, "Shift+Ctrl+I"), None,
                ("Pixels da camada", self.select_layer_pixels), ("Intervalo de cores (cor da frente)...", self.color_range),
                ("Círculo do HUD", self.select_hud_circle), None,
                ("Modificar", [("Expandir...", lambda: self.modify_sel("grow")), ("Contrair...", lambda: self.modify_sel("shrink")),
                               ("Suavizar (difusão)...", lambda: self.modify_sel("feather"), "Shift+F6"),
                               ("Borda...", lambda: self.modify_sel("border"))])])),
            ("Filtro", self._menu([
                ("Desfoque gaussiano...", lambda: self.adjust("gblur")), ("Desfoque de caixa...", lambda: self.adjust("bblur")),
                ("Desfoque de movimento...", lambda: self.adjust("mblur")), None,
                ("Máscara de nitidez...", lambda: self.adjust("unsharp")), ("Reduzir ruído (mediana)...", lambda: self.adjust("median")),
                ("Adicionar ruído...", lambda: self.adjust("noise")), None,
                ("Mosaico (pixelizar)...", lambda: self.adjust("pixelate")), ("Relevo", lambda: self.quick_adjust("Relevo", ops.emboss)),
                ("Detectar bordas", lambda: self.quick_adjust("Detectar bordas", ops.find_edges))])),
            ("HUD", self._menu([
                ("Novo HUD (modelo padrão)", self.new_hud),
                ("Montar a imagem no modelo de HUD", self.fit_into_hud),
                ("Escolher o modelo de HUD...", self.set_hud_template), None,
                ("Novo ícone com máscara...", self.new_icon_template),
                ("Pôr a camada dentro de uma máscara de ícone...", self.wrap_in_icon_mask), None,
                ("Novo a partir de um modelo (.psd)...", self.new_from_template),
                ("Salvar como modelo...", self.save_as_template), ("Abrir a pasta de modelos", self.open_templates_dir), None,
                ("Recortar camada em círculo", self.circle_layer), ("Selecionar círculo do HUD", self.select_hud_circle), None,
                ("Mostrar guia do HUD", self.show_hud_guide, self._toggle_guide),
                ("Mostrar prévia como no jogo", self.show_preview, self._toggle_preview), None,
                ("Usar como HUD de um personagem...", lambda: self.send_to_game("hud")),
                ("Usar como tela de loading...", lambda: self.send_to_game("loading")),
                ("Ícones dos poderes (Galeria)...", lambda: self.send_to_game("icons")), None,
                ("Usar numa textura de mapa (também em movimento)...", lambda: self.send_to_game("maptex"))])),
            ("Ver", self._menu([
                ("Aproximar", lambda: self.zoom_by(1.25), "Ctrl++"), ("Afastar", lambda: self.zoom_by(0.8), "Ctrl+-"),
                ("Ajustar à janela", self.zoom_fit, "Ctrl+0"), ("100%", lambda: self.set_zoom(1.0), "Ctrl+1"), None,
                ("Mostrar guia do HUD", self.show_hud_guide, self._toggle_guide)])),
            ("Ajuda", self._menu([("Atalhos do teclado", self.show_shortcuts), ("Sobre o Editor de Imagem", self.about)])),
        ]
        return menus

    # ================================================================= documento
    @property
    def active(self) -> Layer | None:
        return self.doc.find(self.active_id) if self.active_id else None

    def set_doc(self, doc: Document, label="Abrir"):
        self._blank = False
        self.doc = doc
        self.sel = None
        self.last_sel = None
        self.tf = None
        self.crop_rect = None
        top = next((lay for lay, _d, _p in doc.walk() if lay.kind == "pixel"), None)
        self.active_id = top.id if top else (doc.layers[-1].id if doc.layers else None)
        self.edit_mask = False
        self.hist = []
        self.hidx = -1
        self.commit(label, dirty=False)
        self.zoom_fit()
        self.refresh_all()
        for w in doc.warnings:
            self.status(w, warn=True)

    def replace_doc(self, doc: Document, label: str):
        """Troca o conteúdo do documento mantendo o histórico (ex.: voltou do PhotoCraft)."""
        self.finish_pending(cancel=True)
        size0 = (self.doc.width, self.doc.height)
        name = self.active.name if self.active else None
        self.doc.width, self.doc.height, self.doc.layers = doc.width, doc.height, doc.layers
        self.sel = None
        hit = next((lay for lay in self.doc.all_layers() if lay.name == name), None)
        top = next((lay for lay, _d, _p in self.doc.walk() if lay.kind == "pixel"), None)
        self.active_id = (hit or top or (doc.layers[-1] if doc.layers else None)).id if doc.layers else None
        self.edit_mask = False
        self.commit(label)
        if (doc.width, doc.height) != size0:
            self.zoom_fit()
        for w in doc.warnings:
            self.status(w, warn=True)

    def open_photocraft(self):
        from . import externo
        externo.open_in_photocraft(self)

    def pick_photocraft(self):
        from . import externo
        p = externo.ask_location(self)
        if p:
            self.cfg["photocraft"] = p
            save_settings(self.cfg)
            self.status(f"PhotoCraft: {p}")

    # ================================================================= abas
    def destroy(self):
        for job in (self._render_job, self._prev_job, self._tf_job, self._assenta_job, self._zoom_job):
            if job is not None:
                self.after_cancel(job)
        self._render_job = self._prev_job = self._tf_job = self._assenta_job = self._zoom_job = None
        super().destroy()

    def _capture(self) -> dict:
        return {k: getattr(self, k, None) for k in TAB_ATTRS}

    def _restore(self, d: dict):
        for k, v in d.items():
            setattr(self, k, v)

    def _add_tab(self):
        """Aba nova e vazia (vira a atual)."""
        if self.cur >= 0:
            self.finish_pending()
            self.tabs[self.cur] = self._capture()
        self._tab_seq += 1
        self._restore(dict(doc=Document(256, 256), path=None, doc_title="Sem título", dirty=False, active_id=None, edit_mask=False,
                           sel=None, last_sel=None, zoom=1.0, ox=0.0, oy=0.0, hist=[], hidx=-1, _compo=rapido.Composto(), crop_rect=None,
                           lasso_pts=[], clone_src=None, clone_off=None, _last_paint=None, on_apply=None,
                           apply_label="Aplicar no jogo", _import_path=None, _tab_id=self._tab_seq, _blank=True))
        self.tabs.append(None)
        self.cur = len(self.tabs) - 1

    def _prepare_tab(self):
        """Usa a aba atual se ela ainda é a vazia do começo; senão abre outra."""
        if not (self._blank and not self.dirty and self.on_apply is None and self.hidx <= 0):
            self._add_tab()

    def open_in_tab(self, path=None, image=None, title=None, on_apply=None, apply_label=None, preset=None):
        """Abre arquivo, imagem ou documento novo numa aba (usado por quem chama o editor de fora)."""
        if path:
            if not self.open_path(path):
                return
        elif image is not None:
            self._prepare_tab()
            self.load_image(image, title or "Imagem")
        elif preset and preset.startswith("HUD do personagem (256") and self.hud_template_path():
            self.new_hud(title=title)  # traje sem HUD: começa do modelo
        else:
            self._prepare_tab()
            name, w, h = next((p for p in PRESETS if p[0] == preset), PRESETS[0])
            self.new_doc(w, h, "transparent", ask=False, name=title or "Sem título")
            self._blank = title is None and on_apply is None and preset is None
        self.on_apply = on_apply
        self.apply_label = apply_label or "Aplicar no jogo"
        self._refresh_apply()
        self.refresh_tabs()
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except tk.TclError:
            pass

    def switch_tab(self, i):
        if i == self.cur or not (0 <= i < len(self.tabs)):
            return
        self.finish_pending()
        self.tabs[self.cur] = self._capture()
        self.cur = i
        self._restore(self.tabs[i])
        self._after_switch()

    def goto_tab_id(self, tid) -> bool:
        for i, t in enumerate(self.tabs):
            if (self._tab_id if i == self.cur else (t or {}).get("_tab_id")) == tid:
                self.switch_tab(i)
                return True
        return False

    def next_tab(self, d=1):
        if len(self.tabs) > 1:
            self.switch_tab((self.cur + d) % len(self.tabs))

    def _after_switch(self):
        self._drag = self._vivo = None
        self._sel_mov = (0, 0)
        self._refresh_apply()
        self.build_options()
        self.refresh_all()
        if self.zoom == 1.0 and self.ox == 0 and self.oy == 0:
            self.zoom_fit()

    def close_tab(self, i=None) -> bool:
        i = self.cur if i is None else i
        self.switch_tab(i)
        self.finish_pending(cancel=True)
        if not self.ask_discard():
            return False
        w = self._pc_watches.pop(self._tab_id, None)
        if w is not None:
            w.stop()
        del self.tabs[self.cur]
        if not self.tabs:
            self._close_window()
            return True
        self.cur = min(self.cur, len(self.tabs) - 1)
        self._restore(self.tabs[self.cur])
        self._after_switch()
        return True

    def _refresh_apply(self):
        for w in self.apply_slot.winfo_children():
            w.destroy()
        if self.on_apply:
            th.Button(self.apply_slot, text=self.apply_label, style="Accent.TButton", command=self.apply_to_game).pack(
                side="right", padx=(6, 2))

    def refresh_tabs(self):
        bar = self.tabbar
        for w in bar.winfo_children():
            w.destroy()
        for i, t in enumerate(self.tabs):
            cur = i == self.cur
            title = self.doc_title if cur else t.get("doc_title")
            dirty = self.dirty if cur else t.get("dirty")
            game = (self.on_apply if cur else t.get("on_apply")) is not None
            bg = th.BG if cur else th.CHROME
            f = tk.Frame(bar, bg=bg, highlightthickness=1, highlightbackground=th.ACCENT if cur else th.LINE)
            f.pack(side="left", padx=(6 if i == 0 else 0, 2), pady=(3, 0))
            txt = ("● " if dirty else "") + (title or "Sem título")
            if len(txt) > 34:
                txt = txt[:32] + "…"
            lb = tk.Label(f, text=("⚑ " if game else "") + txt, font=th.UI_S, bg=bg, fg=th.STRONG if cur else th.DIM,
                          padx=8, pady=2, cursor="hand2")
            lb.pack(side="left")
            x = tk.Label(f, text="×", font=th.UI, bg=bg, fg=th.DIM, padx=4, cursor="hand2")
            x.pack(side="left")
            for w in (f, lb):
                w.bind("<Button-1>", lambda e, i=i: self.switch_tab(i))
                w.bind("<Button-2>", lambda e, i=i: self.close_tab(i))
            x.bind("<Button-1>", lambda e, i=i: self.close_tab(i))
            if game:
                th.tooltip(lb, "Aberta pela Galeria: o botão azul grava no jogo")
        plus = tk.Label(bar, text="+", font=th.UI_B, bg=th.CHROME, fg=th.DIM, padx=8, cursor="hand2")
        plus.pack(side="left", pady=(3, 0))
        plus.bind("<Button-1>", lambda e: self.new_dialog())
        th.tooltip(plus, "Novo documento numa aba nova (Ctrl+N)")

    def new_doc(self, w, h, fill="transparent", ask=True, name="Sem título"):
        if ask:
            self._prepare_tab()
        doc = Document(w, h)
        if fill == "transparent":
            img = np.zeros((h, w, 4), np.uint8)
            nm = "Camada 1"
        else:
            col = {"white": (255, 255, 255), "black": (0, 0, 0), "bg": self.bg_color}.get(fill, (255, 255, 255))
            img = np.zeros((h, w, 4), np.uint8)
            img[..., :3] = col
            img[..., 3] = 255
            nm = "Fundo"
        doc.layers = [Layer(nm, img)]
        doc.source_info = f"Novo {w}x{h}"
        self.path = None
        self.doc_title = name
        self.set_doc(doc, "Novo")

    def load_image(self, image, title="Imagem"):
        if isinstance(image, Image.Image):
            rgba = np.asarray(image.convert("RGBA")).copy()
        else:
            rgba = np.ascontiguousarray(image)
            if rgba.ndim == 2:
                rgba = np.dstack([rgba, rgba, rgba, np.full_like(rgba, 255)])
            elif rgba.shape[2] == 3:
                rgba = np.dstack([rgba, np.full(rgba.shape[:2], 255, np.uint8)])
        doc = Document(rgba.shape[1], rgba.shape[0])
        doc.layers = [Layer("Fundo", rgba)]
        doc.source_info = f"{title} {rgba.shape[1]}x{rgba.shape[0]}"
        self.path = None
        self.doc_title = title
        self.set_doc(doc)

    def open_path(self, path) -> bool:
        """Abre numa aba nova (ou na vazia do começo). Já aberto: só vai para a aba dele."""
        for i, t in enumerate(self.tabs):
            p = self.path if i == self.cur else (t or {}).get("path")
            if p and os.path.normcase(os.path.abspath(p)) == os.path.normcase(os.path.abspath(path)):
                self.switch_tab(i)
                return True
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            doc = open_image_file(path)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Abrir", f"Não consegui abrir {os.path.basename(path)}:\n{e}", parent=self)
            return False
        finally:
            self.configure(cursor="")
        self._prepare_tab()
        self.on_apply = None
        self._refresh_apply()
        self.path = path if path.lower().endswith((".psd", ".psb")) else None
        self._import_path = path
        self.doc_title = os.path.basename(path)
        self.set_doc(doc)
        self._add_recent(path)
        self.status(f"Aberto: {path}  ·  {doc.source_info}")
        return True

    def _add_recent(self, path):
        r = [p for p in self.cfg.get("recent", []) if os.path.normcase(p) != os.path.normcase(path)]
        self.cfg["recent"] = ([path] + r)[:10]
        save_settings(self.cfg)

    def ask_discard(self) -> bool:
        if not self.dirty:
            return True
        r = th.ask_unsaved(self, f"Salvar as alterações em \"{self.doc_title}\"?", save_label="Salvar", title="Editor de Imagem")
        if r == "save":
            return self.save()
        return r == "discard"

    def open_dialog(self):
        ps = filedialog.askopenfilenames(parent=self, title="Abrir imagem (pode escolher várias: uma aba cada)", filetypes=OPEN_TYPES,
                                         initialdir=self.cfg.get("last_dir") or th.default_dir("huds"))
        for p in ps or ():
            self.cfg["last_dir"] = os.path.dirname(p)
            self.open_path(p)

    def new_dialog(self):
        def ok(v):
            pre = next((p for p in PRESETS if p[0] == v["preset"]), None)
            w, h = (v["w"], v["h"]) if not pre or pre[0] == "Personalizado" else (pre[1], pre[2])
            fill = {"Transparente": "transparent", "Branco": "white", "Preto": "black", "Cor de fundo": "bg"}[v["fill"]]
            if v["preset"].startswith("HUD do personagem (256") and fill == "transparent" and self.hud_template_path():
                return self.new_hud()
            self.new_doc(max(1, w), max(1, h), fill, ask=True)
        dialogs.Form(self, "Novo documento", [
            dict(key="preset", label="Predefinição", kind="choice", options=[p[0] for p in PRESETS], value=PRESETS[0][0]),
            dict(key="w", label="Largura (px) — Personalizado", kind="int", min=1, max=4096, value=self.doc.width),
            dict(key="h", label="Altura (px) — Personalizado", kind="int", min=1, max=4096, value=self.doc.height),
            dict(key="fill", label="Fundo", kind="choice", options=["Transparente", "Branco", "Preto", "Cor de fundo"], value="Transparente"),
        ], ok)

    def new_from_template(self):
        p = filedialog.askopenfilename(parent=self, title="Modelo de HUD (.psd)", filetypes=[("Photoshop", "*.psd *.psb"), ("Imagens", "*.png")],
                                       initialdir=MODELOS if os.path.isdir(MODELOS) and os.listdir(MODELOS)
                                       else (self.cfg.get("template_dir") or th.default_dir("huds")))
        if not p:
            return
        self.cfg["template_dir"] = os.path.dirname(p)
        try:
            doc = open_image_file(p)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Modelo", f"Não consegui abrir: {e}", parent=self)
        self._prepare_tab()  # sempre numa aba (o modelo pode estar aberto em outra)
        self.on_apply = None
        self._refresh_apply()
        self.set_doc(doc)
        self.path = None  # modelo: "Salvar" pede um nome novo
        self.doc_title = "Novo (de " + os.path.splitext(os.path.basename(p))[0] + ")"
        self.refresh_title()
        self.status("Modelo aberto. Use Arquivo > Inserir imagem como camada para pôr o retrato e Ctrl+T para ajustar.")

    def place_dialog(self):
        p = filedialog.askopenfilename(parent=self, title="Inserir imagem como camada", filetypes=OPEN_TYPES,
                                       initialdir=self.cfg.get("last_dir") or th.default_dir("huds"))
        if not p:
            return
        self.cfg["last_dir"] = os.path.dirname(p)
        try:
            d = open_image_file(p)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Inserir", f"Não consegui abrir: {e}", parent=self)
            return
        rgba = d.composite()
        self.add_pixels_layer(rgba, os.path.splitext(os.path.basename(p))[0], center=True, transform=True)

    def add_pixels_layer(self, rgba, name, center=True, transform=False, x=None, y=None):
        h, w = rgba.shape[:2]
        if x is None:
            x = (self.doc.width - w) // 2 if center else 0
            y = (self.doc.height - h) // 2 if center else 0
        lay = Layer(name, np.ascontiguousarray(rgba), x, y)
        self.insert_layer(lay)
        self.commit(f"Inserir {name}")
        if transform:
            self.free_transform()
            if w > self.doc.width or h > self.doc.height:  # imagem grande: já começa cabendo na tela
                k = min(self.doc.width / w, self.doc.height / h)
                self.tf["sx"] = self.tf["sy"] = k
                self._tf_sync_vars()
                self._tf_preview()

    def save(self) -> bool:
        if not self.path:
            return self.save_as()
        return self._write_psd(self.path)

    def save_as(self) -> bool:
        base = os.path.splitext(self.doc_title)[0] if self.doc_title else "imagem"
        p = filedialog.asksaveasfilename(parent=self, title="Salvar como", defaultextension=".psd",
                                         filetypes=[("Photoshop (.psd)", "*.psd")], initialfile=base + ".psd",
                                         initialdir=self.cfg.get("last_dir") or th.default_dir("huds"))
        if not p:
            return False
        self.cfg["last_dir"] = os.path.dirname(p)
        if self._write_psd(p):
            self.path = p
            self.doc_title = os.path.basename(p)
            self._add_recent(p)
            self.refresh_title()
            return True
        return False

    def _write_psd(self, p) -> bool:
        self.finish_pending()
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            data = psd.write_psd(self.doc, self.get_comp())
            tmp = p + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, p)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Salvar", f"Não consegui salvar: {e}", parent=self)
            return False
        finally:
            self.configure(cursor="")
        self.dirty = False
        self.refresh_title()
        txt = [lay for lay in self.doc.all_layers() if lay.text]
        self.status(f"Salvo: {p}" + ("  ·  textos vão como pixels no .psd (edite o texto antes de fechar)" if txt else ""))
        return True

    def export(self, fmt="png"):
        self.finish_pending()
        base = os.path.splitext(self.doc_title or "imagem")[0]
        ext = {"png": ".png", "jpg": ".jpg"}[fmt]
        p = filedialog.asksaveasfilename(parent=self, title="Exportar", defaultextension=ext, initialfile=base + ext,
                                         filetypes=[(fmt.upper(), "*" + ext)], initialdir=self.cfg.get("export_dir") or self.cfg.get("last_dir"))
        if not p:
            return
        self.cfg["export_dir"] = os.path.dirname(p)
        im = Image.fromarray(self.get_comp().copy(), "RGBA")
        if fmt == "jpg":
            bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
            bg.alpha_composite(im)
            bg.convert("RGB").save(p, quality=95)
        else:
            im.save(p)
        self.status(f"Exportado: {p}")

    def export_layer(self):
        lay = self.active
        if not lay or lay.kind != "pixel" or lay.img.size == 0:
            return self.status("Escolha uma camada com pixels.", warn=True)
        p = filedialog.asksaveasfilename(parent=self, title="Exportar camada", defaultextension=".png", initialfile=lay.name + ".png",
                                         filetypes=[("PNG", "*.png")])
        if p:
            Image.fromarray(lay.canvas_rgba(self.doc.width, self.doc.height), "RGBA").save(p)
            self.status(f"Camada exportada: {p}")

    def close(self):
        """Fecha a janela: pergunta aba por aba o que tiver alteração."""
        self.finish_pending(cancel=True)
        while self.tabs:
            if not self.close_tab(self.cur):
                return

    def _close_window(self):
        for w in list(self._pc_watches.values()):
            w.stop()
        try:
            if not getattr(self, "_docked", False):   # como aba não há tamanho de janela para guardar
                self.cfg["geometry"] = self.geometry()
            self.cfg["fg"], self.cfg["bg"] = list(self.fg), list(self.bg_color)
            self.cfg["recent_colors"] = [list(c) for c in self.recent_colors]
            self.cfg["hud_guide"] = self.show_hud_guide.get()
            self.cfg["game_preview"] = self.show_preview.get()
            self.cfg["tools"] = {k: self.v[k].get() for k in ("size", "hardness", "opacity", "flow", "tol")}
            save_settings(self.cfg)
        except Exception:
            pass
        self.destroy()

    def apply_to_game(self):
        self.finish_pending()
        img = Image.fromarray(self.get_comp().copy(), "RGBA")
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            ok = self.on_apply(img)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(self.apply_label, str(e), parent=self)
            return
        finally:
            self.configure(cursor="")
        if ok is not False:
            self.status(f"{self.apply_label}: feito (com backup).")

    def send_to_game(self, what):
        from . import jogo
        self.finish_pending()
        jogo.send(self, what, Image.fromarray(self.get_comp().copy(), "RGBA"))

    # ================================================================= histórico
    def commit(self, label: str, dirty=True):
        self._vivo = None
        del self.hist[self.hidx + 1:]
        self.hist.append((label, self.doc.snapshot(), self.sel, self.active_id, self.edit_mask))
        if len(self.hist) > 60:
            self.hist.pop(1) if len(self.hist) > 2 else None
        self.hidx = len(self.hist) - 1
        if dirty:
            self.dirty = True
        self.refresh_all()

    def _goto(self, i):
        if not (0 <= i < len(self.hist)):
            return
        self.finish_pending(cancel=True)
        self._vivo = None
        self._sel_mov = (0, 0)
        self.hidx = i
        _label, snap, sel, aid, em = self.hist[i]
        size0 = (self.doc.width, self.doc.height)
        self.doc.restore(snap)
        self.sel = sel
        self.active_id = aid if self.doc.find(aid) else (self.doc.layers[-1].id if self.doc.layers else None)
        self.edit_mask = em and self.active is not None and self.active.mask is not None
        self.dirty = True
        self.refresh_all()
        if (self.doc.width, self.doc.height) != size0:
            self.zoom_fit()

    def undo(self):
        if self.tf or self.crop_rect:
            return self.finish_pending(cancel=True)
        self._goto(self.hidx - 1)

    def redo(self):
        self._goto(self.hidx + 1)

    def _hist_click(self):
        s = self.hist_lb.curselection()
        if s and s[0] != self.hidx:
            self._goto(s[0])

    def finish_pending(self, cancel=False):
        if self.tf:
            self.tf_cancel() if cancel else self.tf_apply()
        if self.crop_rect is not None and cancel:
            self.crop_rect = None
            self.request_render()
        if self.lasso_pts:
            self.lasso_pts = []
            self.cv.delete("lasso")

    # ================================================================= atualização da tela
    def status(self, msg, warn=False):
        self.status_lbl.configure(text=msg, fg=th.WARN_SOFT if warn else th.DIM)

    def refresh_title(self):
        t = ("● " if self.dirty else "") + (self.doc_title or "Sem título")
        self.title(f"{t} — Editor de Imagem")
        self.title_lbl.configure(text=f"{t}   {self.doc.width} x {self.doc.height}")
        self.refresh_tabs()

    def refresh_all(self):
        self.refresh_title()
        self.refresh_layers()
        self.refresh_hist()
        self.refresh_layer_props()
        self.request_render()

    def refresh_hist(self):
        self.hist_lb.delete(0, "end")
        for i, h in enumerate(self.hist):
            self.hist_lb.insert("end", ("   " if i else "◆ ") + h[0])
            if i > self.hidx:
                self.hist_lb.itemconfigure(i, fg=th.FAINT)
        if self.hidx >= 0:
            self.hist_lb.selection_clear(0, "end")
            self.hist_lb.selection_set(self.hidx)
            self.hist_lb.see(self.hidx)

    def refresh_layer_props(self):
        lay = self.active
        if not lay:
            return
        names = dict(GROUP_BLENDS) if lay.kind == "group" else BLEND_NAMES
        vals = [v for k, v in (GROUP_BLENDS if lay.kind == "group" else BLEND_MODES) if k]
        self.blend_cb.configure(values=vals)
        self.blend_var.set(names.get(lay.blend, "Normal"))
        self._syncing = True
        self.opac_var.set(round(lay.opacity * 100 / 255))
        self.opac_scale.set(round(lay.opacity * 100 / 255))
        self._syncing = False
        self.lock_var.set(lay.lock_alpha)

    def get_comp(self) -> np.ndarray:
        """Imagem final do documento, sempre em dia."""
        return self._compo.pegar(self.doc)

    def update_region(self, lay, x0, y0, x1, y1):
        """O traço do pincel mudou lay só neste pedaço."""
        self._compo.tocar(self.doc, lay, (x0, y0, x1, y1))
        self.request_render()

    def _ao_vivo(self, lay, quadro=None):
        """Enquanto lay é arrastada: a tela usa quadros rápidos. quadro(k, vista) -> pixels novos da camada (ou None)."""
        if self._vivo is None or self._vivo[0] is not lay:
            self._vivo = [lay, None, quadro]
        self.request_render()

    def request_render(self):
        if self._render_job is None:
            self._render_job = self.after(12, self.render)

    def _checker(self, w, h):
        """Xadrez de fundo do tamanho pedido (recortado de um maior: ao mover a vista o tamanho muda a cada quadro)."""
        W, H = -(-w // 512) * 512, -(-h // 512) * 512
        im = self._checker_grande(W, H)
        return im if (W, H) == (w, h) else im.crop((0, 0, w, h))

    def _checker_grande(self, w, h):
        key = (w, h, th.MODE)
        im = self._checker_cache.get(key)
        if im is None:
            c = 8
            yy, xx = np.mgrid[0:h, 0:w]
            v = np.where(((xx // c) + (yy // c)) % 2 == 0, 255, 204).astype(np.uint8)
            if th.MODE == "dark":
                v = np.where(v == 255, 92, 70).astype(np.uint8)
            im = Image.fromarray(np.dstack([v, v, v, np.full_like(v, 255)]), "RGBA")
            if len(self._checker_cache) > 8:
                self._checker_cache.clear()
            self._checker_cache[key] = im
        return im

    def render(self):
        self._render_job = None
        cv = self.cv
        cw, ch = cv.winfo_width(), cv.winfo_height()
        cv.delete("img", "ov")
        if cw < 2 or ch < 2:
            return
        z = self.zoom
        W, H = self.doc.width, self.doc.height
        dx0, dy0, dx1, dy1 = self._vista()
        if dx1 > dx0 and dy1 > dy0:
            if self._vivo:
                base, sx, sy = self._quadro_vivo((dx0, dy0, dx1, dy1))
            else:
                base = self._pintar((dx0, dy0, dx1, dy1))
                sx, sy = self.ox + dx0 * z, self.oy + dy0 * z
            if self.sel is not None and self.sel.shape == (H, W):
                sw, sh = base.size
                mx, my = self._sel_mov
                edge = self._sel_edges(dx0 - mx, dy0 - my, dx1 - mx, dy1 - my, sw, sh)
                if edge is not None and edge.any():
                    yy, xx = np.nonzero(edge)
                    arr = np.asarray(base).copy()
                    pat = ((xx + yy) // 4) % 2 == 0
                    arr[yy, xx, :3] = np.where(pat[:, None], 0, 255)
                    base = Image.fromarray(arr, "RGBA")
            self._photo = ImageTk.PhotoImage(base)
            cv.create_image(sx, sy, image=self._photo, anchor="nw", tags="img")
        # borda do documento
        x0, y0 = self.ox, self.oy
        x1, y1 = self.ox + W * z, self.oy + H * z
        cv.create_rectangle(x0 - 1, y0 - 1, x1, y1, outline="#000000", tags="ov")
        if self.show_hud_guide.get():
            cv.create_oval(x0, y0, x1, y1, outline="#31a8ff", dash=(4, 3), tags="ov")
            cv.create_line((x0 + x1) / 2, y0, (x0 + x1) / 2, y1, fill="#31a8ff", dash=(2, 4), tags="ov")
            cv.create_line(x0, (y0 + y1) / 2, x1, (y0 + y1) / 2, fill="#31a8ff", dash=(2, 4), tags="ov")
        self._draw_overlays()
        self.zoom_lbl.configure(text=f"{self.zoom * 100:.0f}%")
        if self._drag is None and self._vivo is None:
            self._preview_soon()

    def _vista(self):
        """Pedaço do documento que aparece na tela (todo ele se for pequeno: assim mover a vista não redesenha nada)."""
        z = self.zoom
        if self.doc.width * z * self.doc.height * z <= 1.7 * self.cv.winfo_width() * self.cv.winfo_height():
            return 0, 0, self.doc.width, self.doc.height
        return (max(0, int(math.floor(-self.ox / z))), max(0, int(math.floor(-self.oy / z))),
                min(self.doc.width, int(math.ceil((self.cv.winfo_width() - self.ox) / z))),
                min(self.doc.height, int(math.ceil((self.cv.winfo_height() - self.oy) / z))))

    def _nivel_de(self, c, comp, k):
        """Documento reduzido k vezes (pré-multiplicado), guardado enquanto a imagem não muda."""
        n = self._nivel
        if n is None or n[0] is not c or n[1:3] != (c.versao, k):
            n = self._nivel = (c, c.versao, k, Image.fromarray(comp, "RGBA").convert("RGBa").reduce(k))
        return n[3]

    def _zoom_parou(self):
        self._zoom_job = None
        self._tela = None
        self.request_render()

    def _pintar(self, vista):
        """Imagem da tela (com o xadrez). Se só um pedaço do documento mudou, refaz só esse pedaço."""
        z = self.zoom
        dx0, dy0, dx1, dy1 = vista
        w, h = dx1 - dx0, dy1 - dy0
        size = max(1, int(round(w * z))), max(1, int(round(h * z)))
        c = self._compo
        comp = c.pegar(self.doc, vista)
        sujo, c.sujo = c.sujo, None
        t = self._tela
        if t is not None and t[0] is c and t[1:4] == (z, vista, size) and t[4] is comp:
            sujo = rapido.cortar(sujo, vista)
            if sujo is None:
                return t[5]
            kx, ky = size[0] / w, size[1] / h
            a = max(0, int((sujo[0] - dx0) * kx) - 1), max(0, int((sujo[1] - dy0) * ky) - 1)
            b = min(size[0], int(math.ceil((sujo[2] - dx0) * kx)) + 1), min(size[1], int(math.ceil((sujo[3] - dy0) * ky)) + 1)
            base = t[5]
        else:
            if self._zoom_job is not None and z < .5 and vista == (0, 0, self.doc.width, self.doc.height):
                k = 2 if z >= .25 else 4   # girando a roda: parte de uma cópia menor; ao parar, faz a conta exata
                im = self._nivel_de(c, comp, k).resize(size, Image.BOX, box=(0, 0, w / k, h / k)).convert("RGBA")
                base = self._checker(*size).copy()
                base.alpha_composite(im)
                self._tela = None
                return base
            a, b = (0, 0), size
            base = Image.new("RGBA", size)
            self._tela = (c, z, vista, size, comp, base)
        # pedaço do documento por trás de a..b (a redução usa a mesma grade da imagem inteira)
        box = a[0] * w / size[0], a[1] * h / size[1], b[0] * w / size[0], b[1] * h / size[1]
        ix, iy = int(box[0]), int(box[1])
        jx, jy = min(w, int(math.ceil(box[2]))), min(h, int(math.ceil(box[3])))
        im = Image.fromarray(np.ascontiguousarray(comp[dy0 + iy:dy0 + jy, dx0 + ix:dx0 + jx]), "RGBA")
        n = b[0] - a[0], b[1] - a[1]
        if n != im.size:
            im = im.resize(n, Image.NEAREST if z >= 1 else Image.BOX, box=(box[0] - ix, box[1] - iy, box[2] - ix, box[3] - iy))
        fundo = self._checker(*size).crop((*a, *b))
        fundo.alpha_composite(im)
        base.paste(fundo, a)
        return base

    def _quadro_vivo(self, vista):
        """(imagem, x, y) da tela durante um arrasto."""
        z, (lay, arr, quadro) = self.zoom, self._vivo
        k = max(1, int(1 / z + 1e-6))
        if arr is None or arr.k != k:
            arr = self._vivo[1] = rapido.Arrasto(self.doc, lay, k, self._red)
        v = vista[0] // k, vista[1] // k, min(arr.w, -(-vista[2] // k)), min(arr.h, -(-vista[3] // k))
        im = arr.quadro(v, quadro(arr, v) if quadro else None)
        size = max(1, round((v[2] - v[0]) * k * z)), max(1, round((v[3] - v[1]) * k * z))
        if size != im.size:
            im = im.resize(size, Image.NEAREST if z >= 1 else Image.BOX)
        base = self._checker(*size).copy()
        base.alpha_composite(im)
        return base, self.ox + v[0] * k * z, self.oy + v[1] * k * z

    def _preview_soon(self):
        """A prévia pequena vem depois que a tela parou: ela usa o documento inteiro."""
        if self._prev_job is not None:
            self.after_cancel(self._prev_job)
        self._prev_job = self.after(120, self._preview_now)

    def _preview_now(self):
        self._prev_job = None
        if self._drag is not None or self._vivo is not None:
            return
        self.get_comp()
        key = (self._compo, self._compo.versao, self.doc.width, self.doc.height, self.doc_title,
               any(lay.name == MASK_NAME for lay in self.doc.layers), th.MODE)
        if key != self._prev_key:
            self._prev_key = key
            self._update_preview()

    @staticmethod
    def _edges(mb):
        p = np.pad(mb, 1)
        inner = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
        return mb & ~inner

    def _sel_edges(self, dx0, dy0, dx1, dy1, sw, sh):
        """Borda da seleção (formiguinhas) já na escala da tela; fora do documento conta como não selecionado."""
        H, W = self.sel.shape
        crop = np.zeros((dy1 - dy0 + 2, dx1 - dx0 + 2), bool)  # 1 px de margem de cada lado
        a0, b0, a1, b1 = max(0, dx0 - 1), max(0, dy0 - 1), min(W, dx1 + 1), min(H, dy1 + 1)
        if a1 > a0 and b1 > b0:
            crop[b0 - dy0 + 1:b1 - dy0 + 1, a0 - dx0 + 1:a1 - dx0 + 1] = self.sel[b0:b1, a0:a1] > 127
        z = self.zoom
        if z >= 1:
            mz = int(round(z))
            big = np.asarray(Image.fromarray(crop.astype(np.uint8) * 255, "L").resize(
                (crop.shape[1] * mz, crop.shape[0] * mz), Image.NEAREST)) > 0
            e = self._edges(big)[mz:mz + sh, mz:mz + sw]
        else:
            e = self._edges(crop)[1:-1, 1:-1]
            e = np.asarray(Image.fromarray(e.astype(np.uint8) * 255, "L").resize((sw, sh), Image.NEAREST)) > 0
        if e.shape != (sh, sw):
            out = np.zeros((sh, sw), bool)
            out[:min(sh, e.shape[0]), :min(sw, e.shape[1])] = e[:sh, :sw]
            e = out
        return e

    def _update_preview(self):
        if not self.show_preview.get():
            return
        comp = self.get_comp()
        square = abs(self.doc.width - self.doc.height) <= 2
        icon_like = any(lay.name == MASK_NAME for lay in self.doc.layers) or             (self.doc_title or "").lower().startswith(("ícone", "icone", "banner")) or min(self.doc.width, self.doc.height) < 128
        hud = square and not icon_like
        try:
            import i18n
            self.prev_title.configure(text=i18n.tr("Prévia (cartão do personagem)" if hud else "Prévia").upper())
        except Exception:
            pass
        crop = None
        if hud:  # HUD: o jogo mostra este recorte no cartão do personagem (mesma regra da Galeria)
            try:
                from galeria import igb
                crop = igb.card_crop(comp, 144, 118)
            except Exception:
                crop = None
        im = Image.fromarray(crop if crop is not None else comp, "RGBA")
        if crop is not None:
            im = im.resize((th.px(144), th.px(118)), Image.LANCZOS)
        else:
            n = th.px(120)
            im.thumbnail((n, n), Image.LANCZOS)
        bg = Image.new("RGBA", im.size, (40, 44, 52, 255))
        bg.alpha_composite(im)
        self._prev_photo = ImageTk.PhotoImage(bg)
        self.prev_lbl.configure(image=self._prev_photo)

    def _draw_overlays(self):
        cv = self.cv
        z = self.zoom
        if self.crop_rect is not None:
            x0, y0, x1, y1 = self.crop_rect
            a, b = self.d2s(min(x0, x1), min(y0, y1))
            c, d = self.d2s(max(x0, x1), max(y0, y1))
            W, H = cv.winfo_width(), cv.winfo_height()
            for r in ((0, 0, W, b), (0, d, W, H), (0, b, a, d), (c, b, W, d)):
                cv.create_rectangle(*r, fill="#000000", stipple="gray50", outline="", tags="ov")
            cv.create_rectangle(a, b, c, d, outline="#ffffff", tags="ov")
            for i in (1, 2):
                cv.create_line(a + (c - a) * i / 3, b, a + (c - a) * i / 3, d, fill="#ffffff", dash=(2, 3), tags="ov")
                cv.create_line(a, b + (d - b) * i / 3, c, b + (d - b) * i / 3, fill="#ffffff", dash=(2, 3), tags="ov")
            cv.create_text((a + c) / 2, d + 12, text=f"{abs(int(x1 - x0))} x {abs(int(y1 - y0))}   Enter aplica · Esc cancela",
                           fill="#ffffff", font=th.UI_XS, tags="ov")
        if self.tf:
            pts = self._tf_corners()
            sp = [self.d2s(x, y) for x, y in pts]
            flat = [v for p in sp for v in p]
            cv.create_polygon(*flat, outline="#31a8ff", fill="", width=1, tags="ov")
            for x, y in self._tf_handles():
                a, b = self.d2s(x, y)
                cv.create_rectangle(a - 4, b - 4, a + 4, b + 4, fill="#ffffff", outline="#31a8ff", tags="ov")
            cx, cy = self.d2s(self.tf["cx"], self.tf["cy"])
            cv.create_oval(cx - 3, cy - 3, cx + 3, cy + 3, outline="#31a8ff", tags="ov")
        if self.clone_src and self.tool == "clone":
            a, b = self.d2s(*self.clone_src)
            cv.create_line(a - 6, b, a + 6, b, fill="#ff4081", tags="ov")
            cv.create_line(a, b - 6, a, b + 6, fill="#ff4081", tags="ov")
        _ = z

    def d2s(self, x, y):
        return self.ox + x * self.zoom, self.oy + y * self.zoom

    def s2d(self, x, y):
        return (x - self.ox) / self.zoom, (y - self.oy) / self.zoom

    # ================================================================= zoom / vista
    def zoom_fit(self):
        cw, ch = max(50, self.cv.winfo_width()), max(50, self.cv.winfo_height())
        if cw < 60:
            self.after(60, self.zoom_fit)
        z = min((cw - 40) / self.doc.width, (ch - 40) / self.doc.height)
        if z > 1:
            z = max(1, math.floor(z))  # números inteiros deixam o pixel nítido
        self.zoom = max(0.02, z)
        self.ox = (cw - self.doc.width * self.zoom) / 2
        self.oy = (ch - self.doc.height * self.zoom) / 2
        self.request_render()

    def set_zoom(self, z, cx=None, cy=None):
        z = max(0.02, min(64.0, z))
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        if cx is None:
            cx, cy = cw / 2, ch / 2
        dx, dy = self.s2d(cx, cy)
        self.zoom = z
        self.ox = cx - dx * z
        self.oy = cy - dy * z
        self.request_render()

    def zoom_by(self, k, cx=None, cy=None):
        steps = [0.05, 0.0833, 0.125, 0.1667, 0.25, 0.3333, 0.5, 0.6667, 1, 2, 3, 4, 5, 6, 8, 12, 16, 24, 32, 48, 64]
        z = self.zoom
        if k > 1:
            nz = next((s for s in steps if s > z * 1.01), 64)
        else:
            nz = next((s for s in reversed(steps) if s < z * 0.99), 0.05)
        self.set_zoom(nz, cx, cy)

    def on_wheel(self, e):
        ctrl = e.state & 0x4
        alt = has_alt(e)
        if ctrl or alt:
            if self._zoom_job is not None:
                self.after_cancel(self._zoom_job)
            self._zoom_job = self.after(180, self._zoom_parou)
            self.zoom_by(1.25 if e.delta > 0 else 0.8, e.x, e.y)
        elif e.state & 0x1:
            self.ox += e.delta / 2
            self.request_render()
        else:
            self.oy += e.delta / 2
            self.request_render()

    def _pan_start(self, e):
        self._pan = (e.x, e.y, self.ox, self.oy)

    def _pan_move(self, e):
        x, y, ox, oy = self._pan
        self._pan_to(ox + e.x - x, oy + e.y - y)

    def _pan_to(self, ox, oy):
        antes, dx, dy = self._vista(), ox - self.ox, oy - self.oy
        self.ox, self.oy = ox, oy
        if self._render_job is None and self.crop_rect is None and self._vista() == antes:
            for tag in ("img", "ov"):   # nada novo aparece: basta empurrar o que já está desenhado
                self.cv.move(tag, dx, dy)
        else:
            self.request_render()

    # ================================================================= ferramentas
    def set_tool(self, key):
        if self.tf and key != self.tool:
            self.tf_apply()
        if self.crop_rect is not None and key != "crop":
            self.crop_rect = None
        if self.lasso_pts:
            self.lasso_pts = []
            self.cv.delete("lasso")
        self.tool = key
        for k, b in self.tool_btns.items():
            b.configure(bg=th.SEL if k == key else th.PANEL)
        self.cv.configure(cursor={"move": "fleur", "hand": "hand2", "text": "xterm", "zoom": "plus", "eyedropper": "tcross"}.get(key, "crosshair"))
        self.build_options()
        self.status(TOOL_HINTS.get(key, ""))
        self.request_render()

    def build_options(self):
        bar = self.optbar
        for w in bar.winfo_children():
            w.destroy()
        row = tk.Frame(bar, bg=th.PANEL)
        row.pack(fill="x", padx=8, pady=5)
        if self.tf:
            return self._tf_options(row)
        name = next(t[1] for t in TOOLS if t[0] == self.tool)
        tk.Label(row, image=icon(next(t[2] for t in TOOLS if t[0] == self.tool), th.px(18), th.ACCENT), bg=th.PANEL).pack(side="left")
        tk.Label(row, text=name.split(" (")[0], font=th.UI_SB, bg=th.PANEL, fg=th.FG).pack(side="left", padx=(4, 14))
        v = self.v

        def spin(label, var, lo, hi, w=5, suffix=""):
            tk.Label(row, text=label, font=th.UI_S, bg=th.PANEL, fg=th.DIM).pack(side="left", padx=(8, 3))
            s = ttk.Spinbox(row, from_=lo, to=hi, textvariable=var, width=w)
            s.pack(side="left")
            if suffix:
                tk.Label(row, text=suffix, font=th.UI_XS, bg=th.PANEL, fg=th.DIM).pack(side="left")
            return s

        def combo(label, var, opts, w=14):
            if label:
                tk.Label(row, text=label, font=th.UI_S, bg=th.PANEL, fg=th.DIM).pack(side="left", padx=(8, 3))
            cb = ttk.Combobox(row, textvariable=var, values=opts, state="readonly", width=w)
            cb.pack(side="left")
            return cb

        def check(label, var):
            th.Check(row, text=label, variable=var).pack(side="left", padx=(10, 0))

        t = self.tool
        if t in ("brush", "eraser", "clone"):
            spin("Tamanho", v["size"], 1, 1000, suffix="px")
            spin("Dureza", v["hardness"], 0, 100, suffix="%")
            spin("Opacidade", v["opacity"], 1, 100, suffix="%")
            spin("Fluxo", v["flow"], 1, 100, suffix="%")
            if t == "brush":
                check("Lápis (sem suavizar)", v["pencil"])
            if t == "clone":
                check("Alinhado", v["clone_aligned"])
        elif t == "marquee":
            combo("Forma", v["sel_shape"], ["Retângulo", "Elipse"], 10)
            combo("Modo", v["sel_mode"], [m[1] for m in SEL_MODES], 10)
            spin("Difusão", v["feather"], 0, 250, suffix="px")
        elif t == "lasso":
            check("Poligonal (cliques)", v["lasso_poly"])
            combo("Modo", v["sel_mode"], [m[1] for m in SEL_MODES], 10)
            spin("Difusão", v["feather"], 0, 250, suffix="px")
        elif t == "wand":
            spin("Tolerância", v["tol"], 0, 255)
            check("Contígua", v["contiguous"])
            check("Todas as camadas", v["sample_all"])
            combo("Modo", v["sel_mode"], [m[1] for m in SEL_MODES], 10)
        elif t == "bucket":
            spin("Tolerância", v["tol"], 0, 255)
            spin("Opacidade", v["fill_opacity"], 1, 100, suffix="%")
            check("Contígua", v["contiguous"])
            check("Todas as camadas", v["sample_all"])
        elif t == "gradient":
            combo("Tipo", v["grad_kind"], [g[1] for g in GRAD_KINDS], 10)
            combo("Cores", v["grad_mode"], ["Frente → Fundo", "Frente → Transparente"], 20)
            spin("Opacidade", v["opacity"], 1, 100, suffix="%")
            check("Inverter", v["grad_reverse"])
        elif t == "shape":
            combo("Forma", v["shape_kind"], [s[1] for s in SHAPES], 20)
            check("Preencher (frente)", v["shape_fill"])
            spin("Contorno", v["shape_stroke"], 0, 100, suffix="px (cor de fundo)")
            spin("Raio", v["shape_radius"], 0, 500, suffix="px")
        elif t == "move":
            check("Selecionar camada automaticamente", v["move_auto"])
            for lbl, k in (("Centralizar", "c"), ("Esq.", "l"), ("Centro H", "ch"), ("Dir.", "r"), ("Topo", "t"), ("Centro V", "cv"), ("Base", "b")):
                th.Button(row, text=lbl, command=lambda k=k: self.align(k)).pack(side="left", padx=(6 if k == "c" else 2, 0))
            th.Button(row, text="Transformar (Ctrl+T)", command=self.free_transform).pack(side="left", padx=(12, 0))
        elif t == "crop":
            combo("Proporção", v["crop_ratio"], ["Livre", "1:1 (HUD/ícone)", "2:1 (loading)", "4:3", "16:9"], 14)
            th.Button(row, text="Aplicar", style="Accent.TButton", command=self.crop_apply).pack(side="left", padx=(12, 4))
            th.Button(row, text="Cancelar", command=lambda: self.finish_pending(cancel=True)).pack(side="left")
        elif t == "eyedropper":
            check("Todas as camadas", v["sample_all"])
        elif t == "text":
            tk.Label(row, text="Clique na imagem para escrever. Duplo clique numa camada de texto edita.", font=th.UI_S,
                     bg=th.PANEL, fg=th.DIM).pack(side="left")
        elif t == "zoom":
            for lbl, cmd in (("100%", lambda: self.set_zoom(1)), ("Ajustar à janela", self.zoom_fit), ("200%", lambda: self.set_zoom(2)),
                             ("400%", lambda: self.set_zoom(4))):
                th.Button(row, text=lbl, command=cmd).pack(side="left", padx=2)

    # ------------------------------------------------------------------ cores
    def _draw_colors(self):
        c = self.col_canvas
        c.delete("all")
        s = th.px(22)
        c.create_rectangle(th.px(15), th.px(17), th.px(15) + s, th.px(17) + s, fill=ops.rgb_hex(self.bg_color), outline=th.FG)
        c.create_rectangle(th.px(3), th.px(5), th.px(3) + s, th.px(5) + s, fill=ops.rgb_hex(self.fg), outline=th.FG)
        self.hex_var.set(ops.rgb_hex(self.fg))
        for w in self.recent_row.winfo_children():
            w.destroy()
        for col in self.recent_colors[:12]:
            sw = tk.Label(self.recent_row, bg=ops.rgb_hex(col), width=2, relief="solid", bd=1, cursor="hand2")
            sw.pack(side="left", padx=1)
            sw.bind("<Button-1>", lambda e, col=col: self.set_fg(col))
            sw.bind("<Button-3>", lambda e, col=col: self.set_bg(col))

    def _color_click(self, e):
        s = th.px(22)
        if th.px(3) <= e.x <= th.px(3) + s and th.px(5) <= e.y <= th.px(5) + s:
            c = dialogs.pick_color(self, self.fg, "Cor da frente")
            if c:
                self.set_fg(c)
        else:
            c = dialogs.pick_color(self, self.bg_color, "Cor de fundo")
            if c:
                self.set_bg(c)

    def _hex_set(self):
        try:
            self.set_fg(ops.hex_rgb(self.hex_var.get()))
        except ValueError:
            self.status("Cor inválida (use #rrggbb).", warn=True)

    def set_fg(self, c):
        self.fg = tuple(int(x) for x in c[:3])
        self._remember(self.fg)
        self._draw_colors()

    def set_bg(self, c):
        self.bg_color = tuple(int(x) for x in c[:3])
        self._draw_colors()

    def _remember(self, c):
        self.recent_colors = [c] + [x for x in self.recent_colors if tuple(x) != tuple(c)]
        self.recent_colors = self.recent_colors[:12]

    def swap_colors(self):
        self.fg, self.bg_color = self.bg_color, self.fg
        self._draw_colors()

    def default_colors(self):
        self.fg, self.bg_color = (0, 0, 0), (255, 255, 255)
        self._draw_colors()

    # ================================================================= alvo da pintura
    def _paint_target(self, need_visible=True):
        """Prepara a camada ativa para pintar. Devolve a camada ou None (com aviso)."""
        lay = self.active
        if lay is None:
            self.status("Nenhuma camada.", warn=True)
            return None
        if lay.kind == "group":
            self.status("Escolha uma camada de pixels (não um grupo).", warn=True)
            return None
        if need_visible and not lay.visible:
            self.status("A camada está oculta: mostre-a (olho) para pintar.", warn=True)
            return None
        if lay.text:
            lay.text = None
            self.status("O texto virou pixels para poder pintar (Desfazer volta o texto).")
        W, H = self.doc.width, self.doc.height
        if self.edit_mask and lay.mask is not None:
            lay.mask, lay.mask_x, lay.mask_y = lay.mask_canvas(W, H, force=True), 0, 0
        else:
            lay.expand_to(0, 0, W, H)
        return lay

    def _sel_for_layer(self, lay, mask_canvas=None):
        """Seleção (ou outra máscara da tela) no sistema de coordenadas da camada."""
        m = self.sel if mask_canvas is None else mask_canvas
        if m is None:
            return None
        out = np.zeros((lay.h, lay.w), np.uint8)
        W, H = self.doc.width, self.doc.height
        x0, y0 = max(0, lay.x), max(0, lay.y)
        x1, y1 = min(W, lay.x + lay.w), min(H, lay.y + lay.h)
        if x1 > x0 and y1 > y0:
            out[y0 - lay.y:y1 - lay.y, x0 - lay.x:x1 - lay.x] = m[y0:y1, x0:x1]
        return out

    def _mask_rgba(self, lay):
        m = lay.mask
        return np.dstack([m, m, m, np.full_like(m, 255)])

    # ================================================================= mouse na tela
    def on_motion(self, e):
        x, y = self.s2d(e.x, e.y)
        ix, iy = int(math.floor(x)), int(math.floor(y))
        txt = f"x {ix}  y {iy}"
        if 0 <= ix < self.doc.width and 0 <= iy < self.doc.height and self._compo.arr is not None and \
                self._compo.arr.shape[:2] == (self.doc.height, self.doc.width):
            r, g, b, a = self._compo.arr[iy, ix]
            txt += f"   RGBA {r},{g},{b},{a}  {ops.rgb_hex((r, g, b))}"
        self.info_lbl.configure(text=txt)
        self.cv.delete("cursor")
        if self.tool in ("brush", "eraser", "clone") and not self.tf:
            r = self.v_int("size") * self.zoom / 2
            if r >= 3:
                self.cv.create_oval(e.x - r, e.y - r, e.x + r, e.y + r, outline="#ffffff", tags="cursor")
                self.cv.create_oval(e.x - r - 1, e.y - r - 1, e.x + r + 1, e.y + r + 1, outline="#000000", tags="cursor")
        if self.tool == "lasso" and self.lasso_pts and self.v["lasso_poly"].get():
            self.cv.delete("lassoline")
            a, b = self.d2s(*self.lasso_pts[-1])
            self.cv.create_line(a, b, e.x, e.y, fill="#ffffff", dash=(3, 3), tags=("lasso", "lassoline"))
        if self.tf:
            self.cv.configure(cursor=self._tf_cursor(x, y))

    def v_int(self, k, default=0):
        try:
            return int(float(self.v[k].get()))
        except (tk.TclError, ValueError):
            return default

    def _sel_mode(self, e):
        if e.state & 0x1 and has_alt(e):
            return "and"
        if e.state & 0x1:
            return "add"
        if has_alt(e):
            return "sub"
        return dict((b, a) for a, b in SEL_MODES).get(self.v["sel_mode"].get(), "new")

    def on_press(self, e):
        self.cv.focus_set()
        self._assentar(pintar=False)
        x, y = self.s2d(e.x, e.y)
        alt = has_alt(e)
        shift = bool(e.state & 0x1)
        self._press_xy = (e.x, e.y)
        if self._space or self.tool == "hand":
            self._drag = ("pan", e.x, e.y, self.ox, self.oy)
            return
        if self.tf:
            return self._tf_press(x, y, e)
        t = self.tool
        if t == "zoom":
            return self.zoom_by(0.8 if alt else 1.25, e.x, e.y)
        if t == "eyedropper" or (alt and t in ("brush", "bucket", "gradient", "shape", "text")):
            return self.pick(x, y, bg=(alt and t == "eyedropper"))
        if t in ("brush", "eraser", "clone"):
            return self._paint_press(x, y, alt, shift)
        if t == "move":
            return self._move_press(x, y)
        if t in ("marquee", "crop", "gradient", "shape"):
            if t == "crop" and self.crop_rect is not None:
                hit = self._crop_hit(x, y)
                if hit:
                    self._drag = ("crop_edit", hit, x, y, tuple(self.crop_rect))
                    return
            self._drag = (t, x, y, self._sel_mode(e))
            return
        if t == "lasso":
            if self.v["lasso_poly"].get():
                self.lasso_pts.append((x, y))
                self._lasso_mode = self._sel_mode(e) if len(self.lasso_pts) == 1 else getattr(self, "_lasso_mode", "new")
                self._draw_lasso()
                return
            self.lasso_pts = [(x, y)]
            self._lasso_mode = self._sel_mode(e)
            self._drag = ("lasso",)
            return
        if t == "wand":
            return self.magic_wand(x, y, self._sel_mode(e))
        if t == "bucket":
            return self.bucket(x, y)
        if t == "text":
            return self.text_click(x, y)

    def on_drag(self, e):
        x, y = self.s2d(e.x, e.y)
        d = self._drag
        if self.tf and d and d[0].startswith("tf"):
            return self._tf_drag(x, y, e)
        if not d:
            return
        k = d[0]
        if k == "pan":
            return self._pan_to(d[3] + e.x - d[1], d[4] + e.y - d[2])
        if k == "paint":
            return self._paint_drag(x, y)
        if k in ("move", "move_sel"):
            return self._move_drag(x, y, e)
        if k == "lasso":
            self.lasso_pts.append((x, y))
            return self._draw_lasso()
        if k == "crop_edit":
            return self._crop_edit(x, y)
        if k in ("marquee", "crop", "gradient", "shape"):
            px, py = getattr(self, "_press_xy", (e.x, e.y))
            if len(d) < 6 and abs(e.x - px) < 3 and abs(e.y - py) < 3:
                return  # ainda é um clique
            x0, y0 = d[1], d[2]
            shift = bool(e.state & 0x1)
            self.cv.delete("drag")
            a, b = self.d2s(x0, y0)
            if k == "gradient":
                c, dd = self.d2s(x, y)
                self.cv.create_line(a, b, c, dd, fill="#ffffff", width=2, arrow="last", tags="drag")
                self.cv.create_line(a, b, c, dd, fill="#000000", dash=(3, 3), tags="drag")
                return
            if k == "crop":
                x, y = self._crop_ratio(x0, y0, x, y)
                self.crop_rect = (x0, y0, x, y)
                return self.request_render()
            if shift and k != "marquee" or (shift and k == "marquee" and self.sel is None):
                s = max(abs(x - x0), abs(y - y0))
                x, y = x0 + math.copysign(s, x - x0), y0 + math.copysign(s, y - y0)
            c, dd = self.d2s(round(x), round(y))
            a, b = self.d2s(round(x0), round(y0))
            ell = (k == "marquee" and self.v["sel_shape"].get() == "Elipse") or (k == "shape" and self.v["shape_kind"].get() == "Elipse")
            if k == "shape" and self.v["shape_kind"].get() == "Linha":
                self.cv.create_line(a, b, c, dd, fill=ops.rgb_hex(self.fg), width=max(1, self.v_int("shape_stroke", 2) * self.zoom), tags="drag")
            elif ell:
                self.cv.create_oval(a, b, c, dd, outline="#ffffff", dash=(4, 3), tags="drag")
            else:
                self.cv.create_rectangle(a, b, c, dd, outline="#ffffff", dash=(4, 3), tags="drag")
            self._drag = (k, x0, y0, d[3], x, y)

    def on_release(self, e):
        if self._falta_pintar:
            self._falta_pintar = False
            self.request_render()
        d = self._drag
        self._drag = None
        x, y = self.s2d(e.x, e.y)
        if self.tf and d and d[0].startswith("tf"):
            return self._tf_release()
        if not d:
            return
        k = d[0]
        self.cv.delete("drag")
        if k == "paint":
            return self._paint_release()
        if k in ("move", "move_sel"):
            self._drag = d
            self._move_release()
            self._drag = None
            return
        if k == "lasso":
            pts = self.lasso_pts
            self.lasso_pts = []
            self.cv.delete("lasso")
            px, py = getattr(self, "_press_xy", (e.x, e.y))
            if len(pts) > 2 and (abs(e.x - px) >= 3 or abs(e.y - py) >= 3 or len(pts) > 6):
                self._apply_sel(ops.sel_polygon(self.doc.width, self.doc.height, pts), self._lasso_mode)
            elif self._lasso_mode == "new":
                self.deselect()  # clique sem desenhar = desmarcar (como no Photoshop)
            return
        if k == "crop_edit":
            return
        if k == "crop":
            return
        if len(d) < 6:  # clique sem arrastar (dentro ou fora da imagem)
            if k == "marquee" and d[3] in ("new", "and"):
                self.deselect()
            return
        x0, y0, mode, x, y = d[1], d[2], d[3], d[4], d[5]
        if k == "marquee":
            W, H = self.doc.width, self.doc.height
            fn = ops.sel_ellipse if self.v["sel_shape"].get() == "Elipse" else ops.sel_rect
            if fn is ops.sel_rect:
                m = fn(W, H, round(x0), round(y0), round(x), round(y))
            else:
                m = fn(W, H, x0, y0, x, y)
            self._apply_sel(m, mode)
        elif k == "gradient":
            self.draw_gradient(x0, y0, x, y)
        elif k == "shape":
            self.draw_shape(x0, y0, x, y)

    def on_double(self, e):
        if self.tool == "lasso" and self.v["lasso_poly"].get() and len(self.lasso_pts) > 2:
            pts = self.lasso_pts
            self.lasso_pts = []
            self.cv.delete("lasso")
            self._apply_sel(ops.sel_polygon(self.doc.width, self.doc.height, pts), getattr(self, "_lasso_mode", "new"))
        elif self.tf:
            self.tf_apply()
        elif self.tool == "crop" and self.crop_rect:
            self.crop_apply()
        else:
            # o Tk troca o 2º clique rápido por "duplo clique": sem isto ele era engolido (ex.: clicar de novo para desmarcar)
            return self.on_press(e)

    def _draw_lasso(self):
        self.cv.delete("lasso")
        if len(self.lasso_pts) > 1:
            pts = [v for p in self.lasso_pts for v in self.d2s(*p)]
            self.cv.create_line(*pts, fill="#ffffff", tags="lasso")
            self.cv.create_line(*pts, fill="#000000", dash=(3, 3), tags="lasso")

    def canvas_menu(self, e):
        m = self._menu([
            ("Desfazer", self.undo), None, ("Selecionar tudo", self.select_all), ("Desmarcar", self.deselect),
            ("Inverter seleção", self.invert_sel), None, ("Camada via cópia", self.layer_via_copy),
            ("Transformação livre", self.free_transform), ("Colar", self.paste), None,
            ("Ajustar à janela", self.zoom_fit), ("100%", lambda: self.set_zoom(1.0))])
        m.tk_popup(e.x_root, e.y_root)

    # ------------------------------------------------------------------ pincel / borracha / carimbo
    def _paint_press(self, x, y, alt, shift):
        if self.tool == "clone" and alt:
            self.clone_src = (x, y)
            self.clone_off = None
            self.status(f"Origem do carimbo em {int(x)}, {int(y)}. Agora pinte.")
            return self.request_render()
        if self.tool == "clone" and not self.clone_src:
            return self.status("Alt+clique primeiro para marcar a origem do carimbo.", warn=True)
        lay = self._paint_target()
        if lay is None:
            return
        size = max(1, self.v_int("size", 20))
        hard = 1.0 if (self.tool == "brush" and self.v["pencil"].get()) else self.v_int("hardness", 80) / 100
        opac = self.v_int("opacity", 100) / 100
        flow = self.v_int("flow", 100) / 100
        on_mask = self.edit_mask and lay.mask is not None
        if on_mask:
            base = self._mask_rgba(lay)
            ox, oy = lay.mask_x, lay.mask_y
            g = int(round(0.299 * self.fg[0] + 0.587 * self.fg[1] + 0.114 * self.fg[2]))
            gb = int(round(0.299 * self.bg_color[0] + 0.587 * self.bg_color[1] + 0.114 * self.bg_color[2]))
            color = (gb,) * 3 if self.tool == "eraser" else (g,) * 3
            erase = False
        else:
            base = lay.img
            ox, oy = lay.x, lay.y
            color = self.fg
            erase = self.tool == "eraser"
        src = None
        if self.tool == "clone":
            if self.clone_off is None or not self.v["clone_aligned"].get():
                self.clone_off = (self.clone_src[0] - x, self.clone_src[1] - y)
            dx, dy = int(round(self.clone_off[0])), int(round(self.clone_off[1]))
            src = np.zeros_like(base)
            h, w = base.shape[:2]
            ys0, ys1 = max(0, dy), min(h, h + dy)
            xs0, xs1 = max(0, dx), min(w, w + dx)
            if ys1 > ys0 and xs1 > xs0:
                src[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx] = base[ys0:ys1, xs0:xs1]
        sel = self.sel
        if sel is not None and on_mask:
            sel = sel  # máscara já é do tamanho da tela
        st = ops.Stroke(base, color, size, hard, opac, flow, erase=erase, sel=sel, lock_alpha=lay.lock_alpha and not on_mask,
                        ox=ox, oy=oy, src=src)
        if self.tool == "brush" and self.v["pencil"].get():
            st.stamp = (st.stamp > 0.5).astype(np.float32)
        self._stroke = (lay, st, on_mask)
        if on_mask:
            lay.mask = st.out[..., 0]
        else:
            lay.img = st.out
        if shift and self._last_paint:
            st.last = (self._last_paint[0] - ox, self._last_paint[1] - oy)
        self._drag = ("paint",)
        self._paint_drag(x, y)

    def _paint_drag(self, x, y):
        lay, st, on_mask = self._stroke
        ox, oy = (lay.mask_x, lay.mask_y) if on_mask else (lay.x, lay.y)
        box = st.to(x - ox, y - oy)
        self._last_paint = (x, y)
        if box:
            if on_mask:
                lay.mask = st.out[..., 0]
            self.update_region(lay, box[0] + ox, box[1] + oy, box[2] + ox, box[3] + oy)

    def _paint_release(self):
        lay, st, on_mask = self._stroke
        if on_mask:
            lay.mask = np.ascontiguousarray(st.out[..., 0])
        self._stroke = None
        self._remember(self.fg) if self.tool == "brush" else None
        self.commit({"brush": "Pincel", "eraser": "Borracha", "clone": "Carimbo"}[self.tool] + (" (máscara)" if on_mask else ""))

    # ------------------------------------------------------------------ mover
    def _move_press(self, x, y):
        lay = self.active
        if self.v["move_auto"].get():
            hit = self._layer_at(x, y)
            if hit:
                self.active_id = hit.id
                self.edit_mask = False
                lay = hit
                self.refresh_layers()
                self.refresh_layer_props()
        if lay is None:
            return
        if self.sel is not None and lay.kind == "pixel" and not self.edit_mask:
            # move só o que está selecionado (pixels "flutuantes")
            W, H = self.doc.width, self.doc.height
            lay.expand_to(0, 0, W, H)
            self._drag = ("move_sel", x, y, lay, *self._destacar(lay), 0, 0)
            return
        items = [lay] + (list(self.doc.all_layers(lay.children)) if lay.kind == "group" else [])
        self._drag = ("move", x, y, [(it, it.x, it.y, it.mask_x, it.mask_y) for it in items])

    def _destacar(self, lay):
        """(resto da camada, pedaço selecionado, canto do pedaço na camada)."""
        x0, y0, x1, y1 = ops.sel_bbox(self.sel) or (0, 0, 0, 0)
        m = self.sel[y0:y1, x0:x1].astype(np.float32) / 255
        x0, y0, x1, y1 = x0 - lay.x, y0 - lay.y, x1 - lay.x, y1 - lay.y
        floating = lay.img[y0:y1, x0:x1].copy()
        rest = lay.img.copy()
        a = floating[..., 3].astype(np.float32)
        rest[y0:y1, x0:x1, 3] = (a * (1 - m)).astype(np.uint8)
        floating[..., 3] = (a * m).astype(np.uint8)
        rest[rest[..., 3] == 0] = 0
        return rest, floating, (x0, y0)

    def _move_drag(self, x, y, e):
        d = self._drag
        dx, dy = int(round(x - d[1])), int(round(y - d[2]))
        if e.state & 0x1:  # Shift: só horizontal ou vertical
            if abs(dx) > abs(dy):
                dy = 0
            else:
                dx = 0
        if d[0] == "move":
            if self._vivo is None and not dx and not dy:
                return   # ainda é um clique
            for it, x0, y0, mx, my in d[3]:
                it.x, it.y = x0 + dx, y0 + dy
                it.mask_x, it.mask_y = mx + dx, my + dy
            return self._ao_vivo(d[3][0][0])
        if self._vivo is None and not dx and not dy:
            return
        self._sel_mov = (dx, dy)
        self._drag = (*d[:-2], dx, dy)
        lay, rest, floating, (fx, fy) = d[3:7]

        self._ao_vivo(lay, lambda arr, _v: self._quadro_sel(arr, lay, rest, floating, fx + self._sel_mov[0], fy + self._sel_mov[1]))

    @staticmethod
    def _quadro_sel(arr, lay, rest, floating, x, y):
        """Camada com o pedaço selecionado solto em (x, y), já reduzida para a tela."""
        k = arr.k
        im = Image.fromarray(np.ascontiguousarray(arr.reduz(rest)), "RGBA").copy()
        if floating.size:
            rapido.por(im, Image.fromarray(np.ascontiguousarray(arr.reduz(floating)), "RGBA"), round(x / k), round(y / k))
        return np.asarray(im), round(lay.x / k), round(lay.y / k)

    def _move_release(self):
        d, vivo = self._drag, self._vivo
        self._vivo = None
        if vivo is None:
            return   # clique sem arrastar: nada mudou
        if d and d[0] == "move_sel":
            lay, rest, floating, (fx, fy), dx, dy = d[3:9]
            solto = rest, floating, fx + dx, fy + dy
            vivo[2] = lambda arr, _v: self._quadro_sel(arr, lay, *solto)
            rest = rest.copy()   # o array antigo já pode estar guardado em tamanho reduzido
            fh, fw = floating.shape[:2]
            h, w = rest.shape[:2]
            a0, b0, a1, b1 = max(0, fx + dx), max(0, fy + dy), min(w, fx + dx + fw), min(h, fy + dy + fh)
            if a1 > a0 and b1 > b0:
                rest[b0:b1, a0:a1] = ops.over(floating[b0 - fy - dy:b1 - fy - dy, a0 - fx - dx:a1 - fx - dx], rest[b0:b1, a0:a1])
            lay.img = rest
            sel0, ns = self.sel, np.zeros_like(self.sel)
            H, W = sel0.shape
            ys0, ys1, xs0, xs1 = max(0, dy), min(H, H + dy), max(0, dx), min(W, W + dx)
            if ys1 > ys0 and xs1 > xs0:
                ns[ys0:ys1, xs0:xs1] = sel0[ys0 - dy:ys1 - dy, xs0 - dx:xs1 - dx]
            self.sel = ns
            self._sel_mov = (0, 0)
        self.commit("Mover")
        if d and self.doc.width * self.doc.height > 1_000_000:
            # documento grande: o último quadro do arrasto fica na tela e a conta inteira vem logo depois
            self._vivo = vivo
            self._assenta_job = self.after(250, self._assentar)

    def _assentar(self, pintar=True):
        if self._assenta_job is not None:
            self.after_cancel(self._assenta_job)
            self._assenta_job = None
            self._vivo = None
            if pintar:
                self.request_render()
            else:   # outro arrasto está começando: a conta inteira fica para quando ele terminar
                self._falta_pintar = True

    def _layer_at(self, x, y):
        ix, iy = int(x), int(y)
        for lay, _d, _p in self._walk_all():
            if lay.kind != "pixel" or not lay.visible:
                continue
            if lay.x <= ix < lay.x + lay.w and lay.y <= iy < lay.y + lay.h and lay.img[iy - lay.y, ix - lay.x, 3] > 10:
                return lay
        return None

    def _walk_all(self, items=None, depth=0):
        items = self.doc.layers if items is None else items
        for lay in reversed(items):
            yield lay, depth, items
            if lay.kind == "group":
                yield from self._walk_all(lay.children, depth + 1)

    def nudge(self, dx, dy):
        lay = self.active
        if lay is None:
            return
        items = [lay] + (list(self.doc.all_layers(lay.children)) if lay.kind == "group" else [])
        for it in items:
            it.x += dx
            it.y += dy
            it.mask_x += dx
            it.mask_y += dy
        if self.hist and self.hist[self.hidx][0] == "Mover (teclado)":
            self.hidx -= 1  # junta toques seguidos num passo só
        self.commit("Mover (teclado)")

    def align(self, how):
        lay = self.active
        if lay is None:
            return
        items = [lay] + (list(self.doc.all_layers(lay.children)) if lay.kind == "group" else [])
        bb = self._content_bbox(items)
        if bb is None:
            return
        x0, y0, x1, y1 = bb
        W, H = self.doc.width, self.doc.height
        if self.sel is not None:
            sb = ops.sel_bbox(self.sel)
            if sb:
                ax0, ay0, ax1, ay1 = sb
            else:
                ax0, ay0, ax1, ay1 = 0, 0, W, H
        else:
            ax0, ay0, ax1, ay1 = 0, 0, W, H
        dx = dy = 0
        if how in ("l",):
            dx = ax0 - x0
        if how == "r":
            dx = ax1 - x1
        if how in ("ch", "c"):
            dx = (ax0 + ax1) // 2 - (x0 + x1) // 2
        if how == "t":
            dy = ay0 - y0
        if how == "b":
            dy = ay1 - y1
        if how in ("cv", "c"):
            dy = (ay0 + ay1) // 2 - (y0 + y1) // 2
        for it in items:
            it.x += dx
            it.y += dy
            it.mask_x += dx
            it.mask_y += dy
        self.commit("Alinhar")

    def _content_bbox(self, items):
        boxes = []
        for it in items:
            if it.kind != "pixel" or it.img.size == 0:
                continue
            ys, xs = np.nonzero(it.img[..., 3] > 0)
            if len(xs):
                boxes.append((it.x + xs.min(), it.y + ys.min(), it.x + xs.max() + 1, it.y + ys.max() + 1))
        if not boxes:
            return None
        return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))

    # ------------------------------------------------------------------ conta-gotas
    def pick(self, x, y, bg=False):
        ix, iy = int(x), int(y)
        if not (0 <= ix < self.doc.width and 0 <= iy < self.doc.height):
            return
        if self.v["sample_all"].get() or self.tool != "eyedropper":
            px = self.get_comp()[iy, ix]
        else:
            lay = self.active
            if lay is None or lay.kind != "pixel":
                px = self.get_comp()[iy, ix]
            else:
                lx, ly = ix - lay.x, iy - lay.y
                px = lay.img[ly, lx] if (0 <= lx < lay.w and 0 <= ly < lay.h) else self.get_comp()[iy, ix]
        (self.set_bg if bg else self.set_fg)(tuple(int(v) for v in px[:3]))
        self.status(f"Cor {'de fundo' if bg else 'da frente'}: {ops.rgb_hex(px)}")

    # ------------------------------------------------------------------ seleção
    def _apply_sel(self, m, mode="new"):
        f = self.v_int("feather", 0)
        if f > 0 and self.tool in ("marquee", "lasso"):
            m = ops.sel_feather(m, f)
        new = ops.combine(self.sel, m, mode)
        if new is not None and not new.any():
            new = None
        self.sel = new
        if new is not None:
            self.last_sel = new
        self.commit("Seleção" if new is not None else "Desmarcar", dirty=False)

    def select_all(self):
        self.sel = np.full((self.doc.height, self.doc.width), 255, np.uint8)
        self.last_sel = self.sel
        self.commit("Selecionar tudo", dirty=False)

    def deselect(self):
        if self.sel is None:
            return
        self.last_sel = self.sel
        self.sel = None
        self.commit("Desmarcar", dirty=False)

    def reselect(self):
        if self.last_sel is not None and self.last_sel.shape == (self.doc.height, self.doc.width):
            self.sel = self.last_sel
            self.commit("Selecionar novamente", dirty=False)

    def invert_sel(self):
        if self.sel is None:
            return self.select_all()
        self.sel = (255 - self.sel).astype(np.uint8)
        self.commit("Inverter seleção", dirty=False)

    def select_layer_pixels(self, lay=None, mode="new"):
        lay = lay or self.active
        if lay is None:
            return
        if lay.kind == "group":
            sub = Document(self.doc.width, self.doc.height)
            sub.layers = [lay]
            a = sub.composite()[..., 3]
        else:
            a = lay.canvas_rgba(self.doc.width, self.doc.height)[..., 3]
        self._apply_sel(a.copy(), mode)

    def select_hud_circle(self):
        self.sel = ops.circle_mask(self.doc.width, self.doc.height)
        self.last_sel = self.sel
        self.commit("Círculo do HUD", dirty=False)

    def magic_wand(self, x, y, mode):
        ix, iy = int(math.floor(x)), int(math.floor(y))
        if not (0 <= ix < self.doc.width and 0 <= iy < self.doc.height):
            if mode == "new":
                self.deselect()  # clique fora da imagem com a varinha também desmarca
            return
        src = self.get_comp() if self.v["sample_all"].get() or not self.active or self.active.kind != "pixel" else \
            self.active.canvas_rgba(self.doc.width, self.doc.height)
        m = ops.region_mask(src, ix, iy, self.v_int("tol", 32), self.v["contiguous"].get())
        self._apply_sel(m, mode)

    def color_range(self):
        def ok(v):
            src = self.get_comp()
            diff = np.abs(src[..., :3].astype(np.int16) - np.array(self.fg, np.int16)).max(-1)
            m = np.clip((v["tol"] - diff) * 255 / max(1, v["tol"]) * 2, 0, 255).astype(np.uint8)
            m[src[..., 3] == 0] = 0
            self._apply_sel(m, "new")
        dialogs.Form(self, "Intervalo de cores", [dict(key="tol", label="Tolerância", kind="int", min=1, max=255, value=40)], ok,
                     note="Seleciona as áreas com cor parecida com a cor da frente (em toda a imagem).")

    def modify_sel(self, how):
        if self.sel is None:
            return self.status("Não há seleção.", warn=True)
        titles = {"grow": "Expandir seleção", "shrink": "Contrair seleção", "feather": "Suavizar seleção", "border": "Borda da seleção"}

        def ok(v):
            r = v["r"]
            if how == "grow":
                m = ops.sel_grow(self.sel, r)
            elif how == "shrink":
                m = ops.sel_grow(self.sel, -r)
            elif how == "feather":
                m = ops.sel_feather(self.sel, r)
            else:
                m = np.clip(ops.sel_grow(self.sel, r // 2 + 1).astype(np.int16) - ops.sel_grow(self.sel, -(r // 2 + 1)), 0, 255).astype(np.uint8)
            self.sel = m if m.any() else None
            self.commit(titles[how], dirty=False)
        dialogs.Form(self, titles[how], [dict(key="r", label="Pixels", kind="int", min=1, max=200, value=4)], ok)

    # ------------------------------------------------------------------ balde / degradê / formas
    def bucket(self, x, y):
        ix, iy = int(x), int(y)
        W, H = self.doc.width, self.doc.height
        if not (0 <= ix < W and 0 <= iy < H):
            return
        lay = self._paint_target()
        if lay is None:
            return
        on_mask = self.edit_mask and lay.mask is not None
        if on_mask:
            src = self._mask_rgba(lay)
        else:
            src = self.get_comp() if self.v["sample_all"].get() else lay.canvas_rgba(W, H)
        m = ops.region_mask(src, ix, iy, self.v_int("tol", 32), self.v["contiguous"].get())
        if self.sel is not None:
            m = np.minimum(m, self.sel)
        if on_mask:
            g = int(round(0.299 * self.fg[0] + 0.587 * self.fg[1] + 0.114 * self.fg[2]))
            k = m.astype(np.float32) / 255 * self.v_int("fill_opacity", 100) / 100
            lay.mask = np.clip(lay.mask * (1 - k) + g * k + 0.5, 0, 255).astype(np.uint8)
        else:
            ml = self._sel_for_layer(lay, m)
            lay.img = ops.fill_mask(lay.img, ml, self.fg, self.v_int("fill_opacity", 100) / 100, lay.lock_alpha)
        self._remember(self.fg)
        self.commit("Balde de tinta")

    def draw_gradient(self, x0, y0, x1, y1):
        if math.hypot(x1 - x0, y1 - y0) < 1:
            return
        lay = self._paint_target()
        if lay is None:
            return
        W, H = self.doc.width, self.doc.height
        kind = dict((b, a) for a, b in GRAD_KINDS).get(self.v["grad_kind"].get(), "linear")
        to_tr = self.v["grad_mode"].get().endswith("Transparente")
        g = ops.gradient(W, H, x0, y0, x1, y1, self.fg, self.fg if to_tr else self.bg_color, kind, 255, 0 if to_tr else 255,
                         self.v["grad_reverse"].get())
        op = self.v_int("opacity", 100) / 100
        m = self.sel if self.sel is not None else np.full((H, W), 255, np.uint8)
        g = g.copy()
        g[..., 3] = (g[..., 3].astype(np.float32) * m / 255 * op).astype(np.uint8)
        if self.edit_mask and lay.mask is not None:
            gray = (0.299 * g[..., 0] + 0.587 * g[..., 1] + 0.114 * g[..., 2])
            k = g[..., 3].astype(np.float32) / 255
            lay.mask = np.clip(lay.mask * (1 - k) + gray * k + 0.5, 0, 255).astype(np.uint8)
        else:
            gl = np.zeros_like(lay.img)
            gl[-lay.y:-lay.y + H, -lay.x:-lay.x + W] = g
            if lay.lock_alpha:
                res = ops.over(gl, lay.img)
                res[..., 3] = lay.img[..., 3]
                lay.img = res
            else:
                lay.img = ops.over(gl, lay.img)
        self.commit("Degradê")

    def draw_shape(self, x0, y0, x1, y1):
        if abs(x1 - x0) < 1 and abs(y1 - y0) < 1:
            return
        W, H = self.doc.width, self.doc.height
        kind = dict((b, a) for a, b in SHAPES).get(self.v["shape_kind"].get(), "rect")
        sw = self.v_int("shape_stroke", 0)
        fill = self.fg if self.v["shape_fill"].get() and kind != "line" else None
        outline = self.bg_color if sw > 0 else None
        if kind == "line":
            outline, sw = self.fg, max(1, sw or 2)
        if fill is None and outline is None:
            return self.status("Ligue o preenchimento ou um contorno.", warn=True)
        arr = ops.shape_layer(W, H, kind, x0, y0, x1, y1, fill, outline, sw, self.v_int("shape_radius", 12))
        n = sum(1 for lay in self.doc.all_layers() if lay.name.startswith(dict(SHAPES)[kind]))
        lay = Layer(f"{dict(SHAPES)[kind]} {n + 1}", arr)
        lay.trim()
        self.insert_layer(lay)
        self.commit(dict(SHAPES)[kind])

    def fill_sel(self, color):
        lay = self._paint_target()
        if lay is None:
            return
        W, H = self.doc.width, self.doc.height
        m = self.sel if self.sel is not None else np.full((H, W), 255, np.uint8)
        if self.edit_mask and lay.mask is not None:
            g = int(round(0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]))
            k = m.astype(np.float32) / 255
            lay.mask = np.clip(lay.mask * (1 - k) + g * k + 0.5, 0, 255).astype(np.uint8)
        else:
            lay.img = ops.fill_mask(lay.img, self._sel_for_layer(lay, m), color, 1.0, lay.lock_alpha)
        self.commit("Preencher")

    def stroke_sel(self):
        if self.sel is None:
            return self.status("Faça uma seleção primeiro.", warn=True)

        def ok(v):
            lay = self._paint_target()
            if lay is None:
                return
            r = max(1, v["w"])
            s = self.sel
            pos = v["pos"]
            if pos == "Fora":
                ring = np.clip(ops.sel_grow(s, r).astype(np.int16) - s, 0, 255)
            elif pos == "Dentro":
                ring = np.clip(s.astype(np.int16) - ops.sel_grow(s, -r), 0, 255)
            else:
                ring = np.clip(ops.sel_grow(s, r // 2 + 1).astype(np.int16) - ops.sel_grow(s, -(r // 2)), 0, 255)
            lay.img = ops.fill_mask(lay.img, self._sel_for_layer(lay, ring.astype(np.uint8)), v["color"], 1.0, lay.lock_alpha)
            self.commit("Traçar contorno")
        dialogs.Form(self, "Traçar contorno", [dict(key="w", label="Largura (px)", kind="int", min=1, max=100, value=3),
                                               dict(key="color", label="Cor", kind="color", value=self.fg),
                                               dict(key="pos", label="Posição", kind="choice", options=["Dentro", "Centro", "Fora"], value="Centro")], ok)

    # ------------------------------------------------------------------ texto
    def text_click(self, x, y):
        lay = self.active
        for cand, _d, _p in self._walk_all():
            if cand.text and cand.visible and cand.x <= x < cand.x + cand.w and cand.y <= y < cand.y + cand.h:
                lay = cand
                self.active_id = cand.id
                return self.edit_text(cand)
        size = max(10, min(self.doc.width, self.doc.height) // 8)
        p = dict(text="Texto", font=self.cfg.get("font", "Arial Black" if "Arial Black" in ops.font_list() else "Arial"), size=size,
                 color=self.fg, stroke=0, stroke_color=self.bg_color, align="left", shadow=False)
        lay = Layer("Texto", ops.render_text(p), int(x), int(y) - size // 2)
        lay.text = p
        self.insert_layer(lay)
        self._text_new = True
        self.edit_text(lay, new=True)

    def edit_text(self, lay, new=False):
        old = (lay.img, lay.text, lay.name)

        def preview(p):
            lay.img = ops.render_text(p)
            lay.text = p
            self.request_render()

        def ok(p):
            preview(p)
            lay.name = (p["text"].strip().splitlines() or ["Texto"])[0][:40] or "Texto"
            self.cfg["font"] = p["font"]
            self.commit("Texto" if new else "Editar texto")

        def cancel():
            if new:
                pl = self.doc.parent_list(lay)
                if pl is not None and lay in pl:
                    pl.remove(lay)
                self._goto(self.hidx)
            else:
                lay.img, lay.text, lay.name = old
                self.refresh_all()
        self.refresh_layers()
        dialogs.TextDialog(self, lay.text or {}, preview, ok, cancel)

    def rasterize(self):
        lay = self.active
        if lay and lay.text:
            lay.text = None
            self.commit("Rasterizar texto")

    # ------------------------------------------------------------------ recorte
    def _crop_ratio(self, x0, y0, x, y):
        r = self.v["crop_ratio"].get()
        k = {"1:1 (HUD/ícone)": 1.0, "2:1 (loading)": 2.0, "4:3": 4 / 3, "16:9": 16 / 9}.get(r)
        if not k:
            return x, y
        w = abs(x - x0)
        h = w / k
        return x, y0 + math.copysign(h, y - y0 if y != y0 else 1)

    def _crop_hit(self, x, y):
        x0, y0, x1, y1 = self.crop_rect
        a, b, c, d = min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
        tol = 6 / self.zoom
        if a + tol < x < c - tol and b + tol < y < d - tol:
            return "move"
        hit = ""
        if abs(y - b) <= tol:
            hit += "n"
        if abs(y - d) <= tol:
            hit += "s"
        if abs(x - a) <= tol:
            hit += "w"
        if abs(x - c) <= tol:
            hit += "e"
        return hit or None

    def _crop_edit(self, x, y):
        _k, hit, sx, sy, (x0, y0, x1, y1) = self._drag
        a, b, c, d = min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
        dx, dy = x - sx, y - sy
        if hit == "move":
            a, c, b, d = a + dx, c + dx, b + dy, d + dy
        else:
            if "n" in hit:
                b += dy
            if "s" in hit:
                d += dy
            if "w" in hit:
                a += dx
            if "e" in hit:
                c += dx
        self.crop_rect = (a, b, c, d)
        self.request_render()

    def crop_apply(self):
        if not self.crop_rect:
            return self.status("Arraste a área a recortar.", warn=True)
        x0, y0, x1, y1 = self.crop_rect
        a, b = int(round(min(x0, x1))), int(round(min(y0, y1)))
        c, d = int(round(max(x0, x1))), int(round(max(y0, y1)))
        self.crop_rect = None
        if c - a < 1 or d - b < 1:
            return self.request_render()
        self._crop_doc(a, b, c, d, "Recortar")

    def _crop_doc(self, a, b, c, d, label):
        for lay in self.doc.all_layers():
            lay.x -= a
            lay.y -= b
            lay.mask_x -= a
            lay.mask_y -= b
        W, H = c - a, d - b
        if self.sel is not None:
            ns = np.zeros((H, W), np.uint8)
            sh, sw = self.sel.shape
            x0, y0 = max(0, a), max(0, b)
            x1, y1 = min(sw, c), min(sh, d)
            if x1 > x0 and y1 > y0:
                ns[y0 - b:y1 - b, x0 - a:x1 - a] = self.sel[y0:y1, x0:x1]
            self.sel = ns if ns.any() else None
        self.doc.width, self.doc.height = W, H
        self.last_sel = None
        self.commit(label)
        self.zoom_fit()

    def crop_to_sel(self):
        bb = ops.sel_bbox(self.sel)
        if not bb:
            return self.status("Faça uma seleção primeiro.", warn=True)
        self._crop_doc(*bb, "Recortar para a seleção")
        self.sel = None

    def trim_doc(self):
        a = self.get_comp()[..., 3]
        ys, xs = np.nonzero(a)
        if len(xs) == 0:
            return
        self._crop_doc(int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1, "Aparar")

    # ------------------------------------------------------------------ transformação livre
    def free_transform(self):
        if self.tf:
            return
        lay = self.active
        if lay is None:
            return
        if lay.kind == "group":
            return self.status("Transformar grupo inteiro ainda não: mescle o grupo ou transforme cada camada.", warn=True)
        if self.sel is not None and not self.edit_mask:
            # o que está selecionado vira uma camada própria e é ela que transforma
            self.layer_via_copy(cut=True, label="Transformar seleção")
            lay = self.active
            self.sel = None
        if lay.text:
            lay.text = None
        lay.trim()
        if lay.img.size == 0:
            return self.status("A camada está vazia.", warn=True)
        self.tf = dict(lay=lay, img=lay.img, x=lay.x, y=lay.y, w=lay.w, h=lay.h, cx=lay.x + lay.w / 2, cy=lay.y + lay.h / 2,
                       sx=1.0, sy=1.0, a=0.0, fh=False, fv=False)
        self._tf_sync_vars()
        self.build_options()
        self.status("Arraste dentro para mover, os quadradinhos para escalar (Shift solta a proporção), fora para girar. Enter aplica, Esc cancela.")
        self.request_render()

    def quick_tf(self, angle=0.0, fh=False, fv=False):
        lay = self.active
        if lay is None or lay.kind != "pixel":
            return
        if lay.text:
            lay.text = None
        img, _dx, _dy = ops.transform(lay.img, 1, 1, angle, fh, fv)
        cx, cy = lay.x + lay.w / 2, lay.y + lay.h / 2
        lay.img = img
        lay.x, lay.y = int(round(cx - img.shape[1] / 2)), int(round(cy - img.shape[0] / 2))
        self.commit("Transformar")

    def _tf_options(self, row):
        tk.Label(row, image=icon("move", th.px(18), th.ACCENT), bg=th.PANEL).pack(side="left")
        tk.Label(row, text="Transformação livre", font=th.UI_SB, bg=th.PANEL, fg=th.FG).pack(side="left", padx=(4, 14))
        for lbl, k, suf in (("L", "tf_w", "%"), ("A", "tf_h", "%"), ("Ângulo", "tf_a", "°")):
            tk.Label(row, text=lbl, font=th.UI_S, bg=th.PANEL, fg=th.DIM).pack(side="left", padx=(8, 3))
            s = ttk.Spinbox(row, from_=-3600 if k == "tf_a" else 1, to=3600 if k == "tf_a" else 5000, textvariable=self.v[k], width=7,
                            increment=1, command=lambda k=k: self._tf_from_vars(k))
            s.pack(side="left")
            s.bind("<Return>", lambda e, k=k: (self._tf_from_vars(k), "break")[1])
            s.bind("<FocusOut>", lambda e, k=k: self._tf_from_vars(k))
            tk.Label(row, text=suf, font=th.UI_XS, bg=th.PANEL, fg=th.DIM).pack(side="left")
        th.Check(row, text="Manter proporção", variable=self.v["tf_keep"]).pack(side="left", padx=(10, 0))
        th.Button(row, text="Espelhar H", command=lambda: self._tf_flip("fh")).pack(side="left", padx=(10, 2))
        th.Button(row, text="Espelhar V", command=lambda: self._tf_flip("fv")).pack(side="left", padx=2)
        th.Button(row, text="Caber na tela", command=lambda: self._tf_fit(False)).pack(side="left", padx=(10, 2))
        th.Button(row, text="Preencher a tela", command=lambda: self._tf_fit(True)).pack(side="left", padx=2)
        th.Button(row, text="Cancelar", command=self.tf_cancel).pack(side="right")
        th.Button(row, text="Aplicar", style="Accent.TButton", command=self.tf_apply).pack(side="right", padx=(0, 6))

    def _tf_sync_vars(self):
        t = self.tf
        self.v["tf_w"].set(round(t["sx"] * 100, 2))
        self.v["tf_h"].set(round(t["sy"] * 100, 2))
        self.v["tf_a"].set(round(t["a"], 2))

    def _tf_from_vars(self, k):
        if not self.tf:
            return
        try:
            w, h, a = float(self.v["tf_w"].get()), float(self.v["tf_h"].get()), float(self.v["tf_a"].get())
        except (tk.TclError, ValueError):
            return
        t = self.tf
        if self.v["tf_keep"].get():
            if k == "tf_w":
                h = w
            elif k == "tf_h":
                w = h
        t["sx"], t["sy"], t["a"] = max(0.001, w / 100), max(0.001, h / 100), a
        self._tf_sync_vars()
        self._tf_preview()

    def _tf_flip(self, k):
        self.tf[k] = not self.tf[k]
        self._tf_preview()

    def _tf_fit(self, cover):
        t = self.tf
        W, H = self.doc.width, self.doc.height
        k = (max if cover else min)(W / t["w"], H / t["h"])
        t["sx"] = t["sy"] = k
        t["cx"], t["cy"] = W / 2, H / 2
        t["a"] = 0.0
        self._tf_sync_vars()
        self._tf_preview()

    def _rot(self, lx, ly):
        a = math.radians(self.tf["a"])
        return lx * math.cos(a) + ly * math.sin(a), -lx * math.sin(a) + ly * math.cos(a)

    def _unrot(self, x, y):
        a = math.radians(self.tf["a"])
        return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)

    def _tf_corners(self):
        t = self.tf
        hw, hh = t["w"] * t["sx"] / 2, t["h"] * t["sy"] / 2
        out = []
        for lx, ly in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)):
            rx, ry = self._rot(lx, ly)
            out.append((t["cx"] + rx, t["cy"] + ry))
        return out

    def _tf_handles(self):
        t = self.tf
        hw, hh = t["w"] * t["sx"] / 2, t["h"] * t["sy"] / 2
        out = []
        for lx, ly in ((-hw, -hh), (0, -hh), (hw, -hh), (hw, 0), (hw, hh), (0, hh), (-hw, hh), (-hw, 0)):
            rx, ry = self._rot(lx, ly)
            out.append((t["cx"] + rx, t["cy"] + ry))
        return out

    def _tf_hit(self, x, y):
        t = self.tf
        tol = 7 / self.zoom
        hs = self._tf_handles()
        for i, (hx, hy) in enumerate(hs):
            if abs(hx - x) <= tol and abs(hy - y) <= tol:
                return ("scale", i)
        lx, ly = self._unrot(x - t["cx"], y - t["cy"])
        if abs(lx) <= t["w"] * t["sx"] / 2 and abs(ly) <= t["h"] * t["sy"] / 2:
            return ("move", None)
        return ("rotate", None)

    def _tf_cursor(self, x, y):
        k, i = self._tf_hit(x, y)
        if k == "move":
            return "fleur"
        if k == "rotate":
            return "exchange"
        return "sizing"

    def _tf_press(self, x, y, e):
        if self._tf_job is not None:
            self.after_cancel(self._tf_job)
            self._tf_job = None
        k, i = self._tf_hit(x, y)
        t = self.tf
        self._drag = ("tf_" + k, x, y, dict(t), i)

    def _tf_drag(self, x, y, e):
        kind, sx, sy, t0, i = self._drag
        t = self.tf
        shift = bool(e.state & 0x1)
        if kind == "tf_move":
            t["cx"], t["cy"] = t0["cx"] + (x - sx), t0["cy"] + (y - sy)
        elif kind == "tf_rotate":
            a0 = math.degrees(math.atan2(-(sy - t0["cy"]), sx - t0["cx"]))
            a1 = math.degrees(math.atan2(-(y - t0["cy"]), x - t0["cx"]))
            a = t0["a"] + (a1 - a0)
            if shift:
                a = round(a / 15) * 15
            t["a"] = a
        else:
            # âncora: ponto oposto ao quadradinho (em coordenadas locais girados)
            signs = [(-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]
            gx, gy = signs[i]
            hw, hh = t0["w"] * t0["sx"] / 2, t0["h"] * t0["sy"] / 2
            self.tf = t0c = dict(t0)
            arx, ary = self._rot(-gx * hw, -gy * hh)
            ax, ay = t0["cx"] + arx, t0["cy"] + ary
            lx, ly = self._unrot(x - ax, y - ay)
            nsx, nsy = t0["sx"], t0["sy"]
            if gx:
                nsx = max(0.001, (lx * gx) / t0["w"])
            if gy:
                nsy = max(0.001, (ly * gy) / t0["h"])
            keep = self.v["tf_keep"].get() != shift
            if keep:
                if gx and gy:
                    k = max(nsx / t0["sx"], nsy / t0["sy"])
                    nsx, nsy = t0["sx"] * k, t0["sy"] * k
                elif gx:
                    nsy = t0["sy"] * nsx / t0["sx"]
                else:
                    nsx = t0["sx"] * nsy / t0["sy"]
            t0c["sx"], t0c["sy"] = nsx, nsy
            # novo centro = âncora + metade do novo tamanho na direção do quadradinho
            ncx, ncy = self._rot(gx * t0["w"] * nsx / 2, gy * t0["h"] * nsy / 2)
            t0c["cx"], t0c["cy"] = ax + ncx, ay + ncy
            if not gx:
                cx2, cy2 = self._rot(0, gy * t0["h"] * nsy / 2)
                t0c["cx"], t0c["cy"] = ax + cx2, ay + cy2
            if not gy:
                cx2, cy2 = self._rot(gx * t0["w"] * nsx / 2, 0)
                t0c["cx"], t0c["cy"] = ax + cx2, ay + cy2
            t = t0c
        self._tf_sync_vars()
        if self._vivo is None:
            fonte = rapido.Transformada(self.tf["img"])
            self._ao_vivo(self.tf["lay"], lambda arr, v: (fonte.quadro(self.tf, arr.k, v), v[0], v[1]))
        self.request_render()

    def _tf_release(self):
        if self._vivo is not None:   # a versão com qualidade cheia vem logo depois, se não começar outro arrasto
            self._tf_job = self.after(150, self._tf_preview)

    def _tf_render(self, fast=False):
        t = self.tf
        method = Image.BILINEAR if fast else Image.BICUBIC
        img, _dx, _dy = ops.transform(t["img"], t["sx"], t["sy"], t["a"], t["fh"], t["fv"], method)
        return img, int(round(t["cx"] - img.shape[1] / 2)), int(round(t["cy"] - img.shape[0] / 2))

    def _tf_preview(self, fast=False):
        if self._tf_job is not None:
            self.after_cancel(self._tf_job)
            self._tf_job = None
        if not self.tf:
            return
        self._vivo = None
        lay = self.tf["lay"]
        lay.img, lay.x, lay.y = self._tf_render(fast)
        self.request_render()

    def tf_apply(self):
        if not self.tf:
            return
        t = self.tf
        lay = t["lay"]
        if (t["sx"], t["sy"], t["a"], t["fh"], t["fv"]) == (1.0, 1.0, 0.0, False, False):
            lay.img = t["img"]
            lay.x, lay.y = int(round(t["cx"] - t["w"] / 2)), int(round(t["cy"] - t["h"] / 2))
        else:
            if t["sx"] < 1 or t["sy"] < 1:
                img, _dx, _dy = ops.transform(t["img"], t["sx"], t["sy"], 0, t["fh"], t["fv"], Image.LANCZOS)
                img, _dx, _dy = ops.transform(img, 1, 1, t["a"], False, False, Image.BICUBIC)
            else:
                img, _dx, _dy = ops.transform(t["img"], t["sx"], t["sy"], t["a"], t["fh"], t["fv"], Image.BICUBIC)
            lay.img = img
            lay.x, lay.y = int(round(t["cx"] - img.shape[1] / 2)), int(round(t["cy"] - img.shape[0] / 2))
        self.tf = None
        self.build_options()
        self.commit("Transformação livre")
        self.cv.configure(cursor="crosshair")

    def tf_cancel(self):
        if not self.tf:
            return
        t = self.tf
        lay = t["lay"]
        lay.img, lay.x, lay.y = t["img"], t["x"], t["y"]
        self.tf = None
        self.build_options()
        self._goto(self.hidx)
        self.cv.configure(cursor="crosshair")

    # ================================================================= camadas
    def insert_layer(self, lay, above=None):
        """Põe a camada logo acima da ativa (na mesma lista)."""
        ref = above or self.active
        pl = self.doc.parent_list(ref) if ref else None
        if pl is None:
            self.doc.layers.append(lay)
        else:
            if ref.kind == "group" and ref.expanded and above is None:
                ref.children.append(lay)
            else:
                i = pl.index(ref)
                pl.insert(i + 1, lay)
                # dentro de um grupo de recorte (ex.: a máscara do ícone), a camada nova também fica recortada
                if lay.kind == "pixel" and (ref.clip or (ref.name == MASK_NAME)) and above is None:
                    lay.clip = True
        self.active_id = lay.id
        self.edit_mask = False

    # ------------------------------------------------------------------ modelo de ícone (camada que serve de máscara)
    def _mask_shape(self, w, h, shape, inset=0.0):
        if shape.startswith("Círculo"):
            return ops.circle_mask(w, h, inset)
        if shape == "Quadrado arredondado":
            a = ops.shape_layer(w, h, "round", inset, inset, w - inset, h - inset, (255, 255, 255), radius=max(2, min(w, h) // 6))
            return a[..., 3].copy()
        m = np.zeros((h, w), np.uint8)
        i = int(round(inset))
        m[i:h - i, i:w - i] = 255
        return m

    def _mask_layer(self, w, h, shape):
        a = self._mask_shape(w, h, shape)
        img = np.zeros((h, w, 4), np.uint8)
        img[..., :3] = 255
        img[..., 3] = a
        lay = Layer(MASK_NAME, img)
        lay.lock_alpha = True  # pintar nela não muda o formato
        lay.note = "camada-máscara: as camadas com ↳ acima só aparecem dentro dela"
        return lay

    def _border_layer(self, w, h, shape, width, color):
        outer = self._mask_shape(w, h, shape).astype(np.int16)
        inner = self._mask_shape(w, h, shape, inset=width).astype(np.int16)
        img = np.zeros((h, w, 4), np.uint8)
        img[..., :3] = color
        img[..., 3] = np.clip(outer - inner, 0, 255).astype(np.uint8)
        return Layer("Borda", img)

    def _icon_fields(self, with_size):
        f = []
        if with_size:
            f.append(dict(key="size", label="Tamanho (o jogo usa 64; maior dá mais detalhe)", kind="choice",
                          options=["64 x 64", "128 x 128", "256 x 256"], value="256 x 256"))
        f += [dict(key="shape", label="Formato da máscara", kind="choice", options=MASK_SHAPES, value=MASK_SHAPES[0]),
              dict(key="border", label="Borda (px, 0 = sem)", kind="int", min=0, max=40, value=0),
              dict(key="bcolor", label="Cor da borda", kind="color", value=(255, 255, 255))]
        return f

    # ------------------------------------------------------------------ modelo de HUD
    def hud_template_path(self):
        p = self.cfg.get("hud_template")
        if p and os.path.isfile(p):
            return p
        return HUD_TEMPLATE if os.path.isfile(HUD_TEMPLATE) else None

    def _hud_template_doc(self):
        """Modelo de HUD com uma camada "Retrato" vazia logo acima do fundo (a moldura de cima cobre as bordas)."""
        p = self.hud_template_path()
        if not p:
            messagebox.showinfo("Modelo de HUD", "Nenhum modelo de HUD definido. Use HUD > Escolher o modelo de HUD...", parent=self)
            return None, None
        try:
            doc = open_image_file(p)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Modelo de HUD", f"Não consegui abrir o modelo {p}: {e}", parent=self)
            return None, None
        por = next((lay for lay in doc.all_layers() if lay.name == PORTRAIT), None)
        if por is None:
            por = Layer(PORTRAIT, np.zeros((0, 0, 4), np.uint8))
            doc.layers.insert(1 if len(doc.layers) > 1 else len(doc.layers), por)
        doc.warnings = []
        return doc, por

    def new_hud(self, title=None):
        doc, por = self._hud_template_doc()
        if doc is None:
            return
        self._prepare_tab()
        self.on_apply = None
        self._refresh_apply()
        self.path = None
        self.doc_title = title or "HUD novo"
        self.set_doc(doc, "Novo HUD (modelo)")
        self.active_id = por.id
        self.refresh_layers()
        self.status("Camada \"Retrato\" escolhida: cole (Ctrl+V) ou insira o retrato (Ctrl+Shift+P) — ele fica entre a placa "
                    "e a moldura. Ctrl+T ajusta o tamanho.")

    def fit_into_hud(self):
        """A imagem aberta (ex.: o HUD atual do jogo) vira o "Retrato" dentro do modelo de HUD, na mesma aba."""
        doc, por = self._hud_template_doc()
        if doc is None:
            return
        self.finish_pending()
        img = self.get_comp().copy()
        h, w = img.shape[:2]
        k = min(doc.width / w, doc.height / h)
        if abs(k - 1) > 1e-3:
            img = ops.resize(img, max(1, round(w * k)), max(1, round(h * k)))
        por.img = img
        por.x, por.y = (doc.width - img.shape[1]) // 2, (doc.height - img.shape[0]) // 2
        self.replace_doc(doc, "Montar no modelo de HUD")
        self.active_id = por.id
        self.refresh_layers()
        self.status("A imagem virou a camada \"Retrato\" do modelo. Ctrl+T para ajustar; a moldura fica por cima.")

    def set_hud_template(self):
        p = filedialog.askopenfilename(parent=self, title="Modelo de HUD (.psd)", filetypes=[("Photoshop", "*.psd *.psb")],
                                       initialdir=MODELOS if os.path.isdir(MODELOS) else None)
        if not p:
            return
        os.makedirs(MODELOS, exist_ok=True)
        if os.path.normcase(os.path.dirname(os.path.abspath(p))) != os.path.normcase(MODELOS):
            dst = os.path.join(MODELOS, os.path.basename(p))
            shutil.copy2(p, dst)  # guarda uma cópia junto do editor: o original pode mudar de lugar
            p = dst
        self.cfg["hud_template"] = p
        save_settings(self.cfg)
        self.status(f"Modelo de HUD: {p}")

    def new_icon_template(self):
        """Documento novo: MÁSCARA do ícone (formato) + Arte recortada nela + Borda opcional por cima."""
        def ok(v):
            n = int(v["size"].split()[0])
            self._prepare_tab()
            doc = Document(n, n)
            base = self._mask_layer(n, n, v["shape"])
            art = Layer("Arte", np.zeros((0, 0, 4), np.uint8))
            art.clip = True
            doc.layers = [base, art]
            if v["border"] > 0:
                doc.layers.append(self._border_layer(n, n, v["shape"], v["border"] * n / 64, v["bcolor"]))
            doc.source_info = f"Ícone {n}x{n}"
            self.path = None
            self.doc_title = "Ícone novo"
            self.on_apply = None
            self._refresh_apply()
            self.set_doc(doc, "Novo ícone")
            self.active_id = art.id
            self.refresh_layers()
            self.status("Cole (Ctrl+V) ou insira a imagem (Ctrl+Shift+P): ela entra recortada pela máscara. "
                        "Camadas com ↳ ficam só dentro dela; Ctrl+Alt+G liga/desliga.")
        dialogs.Form(self, "Novo ícone com máscara", self._icon_fields(True), ok,
                     note="A camada \"MÁSCARA do ícone\" dá o formato. Tudo que fica acima dela com ↳ (máscara de recorte) "
                          "só aparece dentro do formato, como no Photoshop. Dá para salvar como modelo (HUD > Salvar como modelo).")

    def wrap_in_icon_mask(self):
        """Põe uma MÁSCARA do ícone logo abaixo da camada ativa e recorta a camada nela."""
        lay = self.active
        if lay is None or lay.kind != "pixel":
            return self.status("Escolha uma camada de pixels.", warn=True)

        def ok(v):
            W, H = self.doc.width, self.doc.height
            pl = self.doc.parent_list(lay)
            i = pl.index(lay)
            pl.insert(i, self._mask_layer(W, H, v["shape"]))
            lay.clip = True
            if v["border"] > 0:
                pl.insert(i + 2, self._border_layer(W, H, v["shape"], v["border"] * max(W, H) / 64, v["bcolor"]))
            self.active_id = lay.id
            self.commit("Máscara de ícone")
        dialogs.Form(self, "Pôr dentro de uma máscara de ícone", self._icon_fields(False), ok,
                     note="Cria a camada \"MÁSCARA do ícone\" logo abaixo e recorta a camada atual nela (não apaga nada: "
                          "Ctrl+Alt+G solta).")

    def save_as_template(self):
        os.makedirs(MODELOS, exist_ok=True)
        base = os.path.splitext(self.doc_title or "modelo")[0]
        p = filedialog.asksaveasfilename(parent=self, title="Salvar como modelo", defaultextension=".psd", initialdir=MODELOS,
                                         initialfile=base + ".psd", filetypes=[("Photoshop (.psd)", "*.psd")])
        if not p:
            return
        self.finish_pending()
        try:
            with open(p, "wb") as f:
                f.write(psd.write_psd(self.doc, self.get_comp()))
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Modelo", f"Não consegui salvar: {e}", parent=self)
        self.status(f"Modelo salvo: {p}  (HUD > Novo a partir de um modelo)")

    def open_templates_dir(self):
        os.makedirs(MODELOS, exist_ok=True)
        os.startfile(MODELOS)

    def new_layer(self):
        n = sum(1 for _ in self.doc.all_layers()) + 1
        self.insert_layer(Layer(f"Camada {n}", np.zeros((0, 0, 4), np.uint8)))
        self.commit("Nova camada")

    def duplicate_layer(self):
        lay = self.active
        if lay is None:
            return
        c = lay.clone(deep_pixels=False)
        c.name = lay.name + " cópia"
        pl = self.doc.parent_list(lay)
        pl.insert(pl.index(lay) + 1, c)
        self.active_id = c.id
        self.commit("Duplicar camada")

    def delete_layer(self):
        lay = self.active
        if lay is None:
            return
        if sum(1 for _ in self.doc.all_layers()) <= 1:
            return self.status("O documento precisa de pelo menos uma camada.", warn=True)
        pl = self.doc.parent_list(lay)
        i = pl.index(lay)
        pl.remove(lay)
        nxt = pl[i - 1] if i > 0 else (pl[0] if pl else None)
        if nxt is None:
            g = self.doc.parent_group(pl[0]) if pl else None
            nxt = g or (self.doc.layers[-1] if self.doc.layers else None)
        self.active_id = nxt.id if nxt else (self.doc.layers[-1].id if self.doc.layers else None)
        self.commit("Excluir camada")

    def rename_layer(self, lay=None):
        lay = lay or self.active
        if lay is None:
            return
        n = simpledialog.askstring("Renomear camada", "Nome:", initialvalue=lay.name, parent=self)
        if n:
            lay.name = n
            self.commit("Renomear camada", dirty=True)

    def move_layer(self, d):
        lay = self.active
        if lay is None:
            return
        pl = self.doc.parent_list(lay)
        i = pl.index(lay)
        j = max(0, min(len(pl) - 1, i + d))
        if j == i:
            return
        pl.pop(i)
        pl.insert(j, lay)
        self.commit("Ordem das camadas")

    def layer_via_copy(self, cut=False, label=None):
        lay = self.active
        if lay is None or lay.kind != "pixel":
            return self.status("Escolha uma camada de pixels.", warn=True)
        W, H = self.doc.width, self.doc.height
        if self.sel is None:
            c = lay.clone(deep_pixels=False)
            c.name = lay.name + " cópia"
            c.text = None if cut else c.text
            self.insert_layer(c)
            self.commit(label or "Camada via cópia")
            return
        m = self._sel_for_layer(lay).astype(np.float32) / 255
        part = lay.img.astype(np.float32)
        part[..., 3] *= m
        new = Layer(lay.name + (" recorte" if cut else " cópia"), np.clip(part + 0.5, 0, 255).astype(np.uint8), lay.x, lay.y)
        new.trim()
        if cut:
            rest = lay.img.astype(np.float32)
            rest[..., 3] *= (1 - m)
            lay.img = np.clip(rest + 0.5, 0, 255).astype(np.uint8)
            lay.text = None
        self.insert_layer(new)
        _ = (W, H)
        self.commit(label or ("Camada via recorte" if cut else "Camada via cópia"))

    def group_layers(self):
        lay = self.active
        if lay is None:
            return
        pl = self.doc.parent_list(lay)
        i = pl.index(lay)
        g = Layer(f"Grupo {sum(1 for x in self.doc.all_layers() if x.kind == 'group') + 1}", None)
        g.kind = "group"
        g.blend = "pass"
        g.children = [lay]
        pl[i] = g
        self.active_id = g.id
        self.commit("Agrupar")

    def ungroup(self):
        g = self.active
        if g is None or g.kind != "group":
            g = self.doc.parent_group(self.active) if self.active else None
        if g is None:
            return
        pl = self.doc.parent_list(g)
        i = pl.index(g)
        pl[i:i + 1] = g.children
        self.active_id = g.children[-1].id if g.children else (pl[0].id if pl else None)
        self.commit("Desagrupar")

    def toggle_clip(self):
        lay = self.active
        if lay is None:
            return
        pl = self.doc.parent_list(lay)
        if pl.index(lay) == 0 and not lay.clip:
            return self.status("Precisa de uma camada abaixo para servir de base.", warn=True)
        lay.clip = not lay.clip
        self.commit("Máscara de recorte" if lay.clip else "Soltar máscara de recorte")

    def merge_down(self):
        lay = self.active
        if lay is None:
            return
        pl = self.doc.parent_list(lay)
        i = pl.index(lay)
        if i == 0:
            return self.status("Não há camada abaixo.", warn=True)
        below = pl[i - 1]
        if below.kind != "pixel":
            return self.status("A camada de baixo é um grupo.", warn=True)
        W, H = self.doc.width, self.doc.height
        sub = Document(W, H)
        b2 = below.snapshot()
        b2.clip = False
        l2 = lay.snapshot()
        sub.layers = [b2, l2]
        # mantém o que estava fora da tela: junta as áreas das duas camadas
        x0 = min(below.x, lay.x if lay.kind == "pixel" else below.x)
        y0 = min(below.y, lay.y if lay.kind == "pixel" else below.y)
        x1 = max(below.x + below.w, (lay.x + lay.w) if lay.kind == "pixel" else 0, W)
        y1 = max(below.y + below.h, (lay.y + lay.h) if lay.kind == "pixel" else 0, H)
        x0, y0 = min(x0, 0), min(y0, 0)
        b2.opacity = 255
        b2.blend = "norm"
        b2.mask = None
        sub.width, sub.height = x1 - x0, y1 - y0
        for it in sub.all_layers():
            it.x -= x0
            it.y -= y0
            it.mask_x -= x0
            it.mask_y -= y0
        merged = sub.composite()
        below.img = merged
        below.x, below.y = x0, y0
        below.mask = below.mask  # a máscara da de baixo continua
        below.text = None
        below.trim()
        pl.remove(lay)
        self.active_id = below.id
        self.commit("Mesclar abaixo")

    def merge_visible(self):
        W, H = self.doc.width, self.doc.height
        comp = self.doc.composite()
        hidden = [lay for lay in self.doc.layers if not lay.visible]
        new = Layer("Mesclado", comp)
        self.doc.layers = hidden + [new]
        self.active_id = new.id
        self.commit("Mesclar visíveis")
        _ = (W, H)

    def flatten(self):
        comp = self.doc.composite()
        self.doc.layers = [Layer("Fundo", comp)]
        self.active_id = self.doc.layers[0].id
        self.commit("Achatar imagem")

    def fit_layer(self, cover):
        lay = self.active
        if lay is None or lay.kind != "pixel":
            return
        lay.trim()
        if lay.img.size == 0:
            return
        W, H = self.doc.width, self.doc.height
        k = (max if cover else min)(W / lay.w, H / lay.h)
        img = ops.resize(lay.img, round(lay.w * k), round(lay.h * k))
        lay.img = img
        lay.x, lay.y = (W - img.shape[1]) // 2, (H - img.shape[0]) // 2
        lay.text = None
        self.commit("Ajustar à tela")

    def circle_layer(self):
        lay = self.active
        if lay is None or lay.kind != "pixel":
            return
        W, H = self.doc.width, self.doc.height
        lay.expand_to(0, 0, W, H)
        m = self._sel_for_layer(lay, ops.circle_mask(W, H)).astype(np.float32) / 255
        img = lay.img.copy()
        img[..., 3] = (img[..., 3] * m + 0.5).astype(np.uint8)
        lay.img = img
        lay.text = None
        lay.trim()
        self.commit("Recortar em círculo")

    # ------------------------------------------------------------------ máscaras
    def add_mask(self, how):
        lay = self.active
        if lay is None:
            return
        W, H = self.doc.width, self.doc.height
        if how == "sel" and self.sel is None:
            how = "reveal"
        if how == "sel":
            m = self.sel.copy()
        else:
            m = np.full((H, W), 255 if how == "reveal" else 0, np.uint8)
        lay.mask, lay.mask_x, lay.mask_y, lay.mask_default, lay.mask_enabled = m, 0, 0, 0 if how != "reveal" else 255, True
        if how == "sel":
            self.sel = None
        self.edit_mask = True
        self.commit("Máscara de camada")
        self.status("Editando a MÁSCARA: preto esconde, branco mostra. Ctrl+\\ volta para os pixels.")

    def toggle_mask_edit(self):
        lay = self.active
        if lay is None or lay.mask is None:
            self.edit_mask = False
        else:
            self.edit_mask = not self.edit_mask
        self.refresh_layers()
        self.status("Editando a máscara." if self.edit_mask else "Editando os pixels da camada.")

    def toggle_mask(self):
        lay = self.active
        if lay and lay.mask is not None:
            lay.mask_enabled = not lay.mask_enabled
            self.commit("Máscara ligada" if lay.mask_enabled else "Máscara desligada")

    def invert_mask(self):
        lay = self.active
        if lay and lay.mask is not None:
            lay.mask = (255 - lay.mask).astype(np.uint8)
            lay.mask_default = 255 - lay.mask_default
            self.commit("Inverter máscara")

    def apply_mask(self):
        lay = self.active
        if lay is None or lay.mask is None or lay.kind != "pixel":
            return
        W, H = self.doc.width, self.doc.height
        lay.expand_to(0, 0, W, H)
        full = np.full((lay.h, lay.w), lay.mask_default, np.uint8)
        mh, mw = lay.mask.shape
        a0, b0 = max(lay.x, lay.mask_x), max(lay.y, lay.mask_y)
        a1, b1 = min(lay.x + lay.w, lay.mask_x + mw), min(lay.y + lay.h, lay.mask_y + mh)
        if a1 > a0 and b1 > b0:
            full[b0 - lay.y:b1 - lay.y, a0 - lay.x:a1 - lay.x] = lay.mask[b0 - lay.mask_y:b1 - lay.mask_y, a0 - lay.mask_x:a1 - lay.mask_x]
        img = lay.img.copy()
        img[..., 3] = (img[..., 3].astype(np.float32) * full / 255 + 0.5).astype(np.uint8)
        lay.img = img
        lay.mask = None
        self.edit_mask = False
        lay.trim()
        self.commit("Aplicar máscara")

    def delete_mask(self):
        lay = self.active
        if lay and lay.mask is not None:
            lay.mask = None
            self.edit_mask = False
            self.commit("Excluir máscara")

    # ------------------------------------------------------------------ propriedades da camada
    def _set_blend(self):
        lay = self.active
        if lay is None:
            return
        name = self.blend_var.get()
        table = GROUP_BLENDS if lay.kind == "group" else BLEND_MODES
        key = next((k for k, v in table if v == name), None)
        if key and key != lay.blend:
            lay.blend = key
            self.commit("Modo de mesclagem")

    def _set_opacity(self, live=False):
        lay = self.active
        if lay is None:
            return
        try:
            v = max(0, min(100, int(float(self.opac_var.get()))))
        except (tk.TclError, ValueError):
            return
        new = round(v * 255 / 100)
        if live:
            if getattr(self, "_syncing", False):
                return
            if getattr(self, "_opac_orig", None) is None:
                self._opac_orig = (lay.id, lay.opacity)
            lay.opacity = new
            return self._ao_vivo(lay)
        orig = getattr(self, "_opac_orig", None)
        self._opac_orig = None
        if self._vivo is not None and self._drag is None and not self.tf:
            self._vivo = None
            self.request_render()
        if new == lay.opacity and (orig is None or orig[0] != lay.id or orig[1] == new):
            return
        lay.opacity = new
        if self.hist and self.hist[self.hidx][0] == "Opacidade" and self.hist[self.hidx][3] == lay.id:
            self.hidx -= 1
        self.commit("Opacidade")

    def _set_lock(self):
        lay = self.active
        if lay:
            lay.lock_alpha = self.lock_var.get()
            self.commit("Travar transparência", dirty=True)

    # ------------------------------------------------------------------ painel de camadas
    def _thumb(self, lay, n, mask=False):
        key = (lay.id, id(lay.mask) if mask else id(lay.img), lay.x, lay.y, n, mask, self.doc.width, self.doc.height,
               lay.mask_x, lay.mask_y)
        dono = lay.mask if mask and lay.mask is not None else lay.img
        ph = self._thumbs.get(key)
        if ph is not None and ph[0]() is dono:   # o id de um array apagado pode voltar em outro
            return ph[1]
        W, H = self.doc.width, self.doc.height
        k = n / max(W, H)
        tw, th_ = max(1, int(W * k)), max(1, int(H * k))
        if mask:
            m = lay.mask_canvas(W, H, force=True) if lay.mask is not None else None
            if m is None:
                m = np.zeros((H, W), np.uint8)
            im = Image.fromarray(m, "L").resize((tw, th_), Image.BOX).convert("RGBA")
        else:
            if lay.kind == "group":
                return icon("group", n // 2, th.DIM)
            src = lay.canvas_rgba(W, H) if max(W, H) <= 2048 else lay.canvas_rgba(W, H)[::4, ::4]
            im = Image.fromarray(src, "RGBA").resize((tw, th_), Image.BOX)
        bg = self._checker(tw, th_).copy() if not mask else Image.new("RGBA", (tw, th_), (0, 0, 0, 255))
        bg.alpha_composite(im)
        ph = ImageTk.PhotoImage(bg)
        if len(self._thumbs) > 300:
            self._thumbs.clear()
        self._thumbs[key] = (weakref.ref(dono), ph)
        return ph

    def refresh_layers(self):
        lv = self.lv
        lv.delete("all")
        rh = th.px(40)
        w = max(lv.winfo_width(), th.px(200))
        self._rows = []
        n = th.px(32)
        for i, (lay, depth, _p) in enumerate(self.doc.walk()):
            y = i * rh
            sel = lay.id == self.active_id
            lv.create_rectangle(0, y, w, y + rh, fill=th.SEL if sel else th.BG, outline=th.LINE, width=1)
            lv.create_image(th.px(14), y + rh / 2, image=icon("eye", th.px(16), th.FG if lay.visible else th.mix(th.BG, th.FG, .25)))
            x = th.px(30) + depth * th.px(14)
            if lay.clip:
                lv.create_text(x + th.px(2), y + rh / 2, text="↳", fill=th.DIM, font=th.UI)
                x += th.px(14)
            if lay.kind == "group":
                lv.create_text(x + th.px(6), y + rh / 2, text="▾" if lay.expanded else "▸", fill=th.FG, font=th.UI)
                x += th.px(14)
            ph = self._thumb(lay, n)
            lv.create_image(x + n / 2, y + rh / 2, image=ph)
            if sel and not self.edit_mask and lay.kind == "pixel":
                lv.create_rectangle(x - 1, y + (rh - n) / 2 - 1, x + n + 1, y + (rh + n) / 2 + 1, outline=th.FG)
            tx = x + n + th.px(6)
            mx = None
            if lay.mask is not None:
                mx = tx
                lv.create_image(mx + n / 2, y + rh / 2, image=self._thumb(lay, n, mask=True))
                if sel and self.edit_mask:
                    lv.create_rectangle(mx - 1, y + (rh - n) / 2 - 1, mx + n + 1, y + (rh + n) / 2 + 1, outline=th.FG)
                if not lay.mask_enabled:
                    lv.create_line(mx, y + (rh - n) / 2, mx + n, y + (rh + n) / 2, fill=th.ERR, width=2)
                tx = mx + n + th.px(6)
            badge = ""
            if lay.text:
                badge = "T  "
            name = badge + lay.name
            if lay.blend not in ("norm", "pass") or lay.opacity < 255:
                extra = []
                if lay.blend not in ("norm", "pass"):
                    extra.append(BLEND_NAMES.get(lay.blend, lay.blend))
                if lay.opacity < 255:
                    extra.append(f"{round(lay.opacity * 100 / 255)}%")
                lv.create_text(tx, y + rh / 2 + th.px(8), text=" · ".join(extra), anchor="w", fill=th.DIM, font=th.UI_XS)
                lv.create_text(tx, y + rh / 2 - th.px(7), text=name, anchor="w", fill=th.SEL_FG if sel else th.FG, font=th.UI_S)
            else:
                lv.create_text(tx, y + rh / 2, text=name, anchor="w", fill=th.SEL_FG if sel else th.FG, font=th.UI_S)
            if lay.lock_alpha:
                lv.create_text(w - th.px(10), y + rh / 2, text="🔒", anchor="e", fill=th.DIM, font=th.UI_XS)
            self._rows.append((lay, y, x, mx, depth))
        lv.configure(scrollregion=(0, 0, w, max(len(self._rows) * rh, 1)))

    def _row_at(self, e):
        y = self.lv.canvasy(e.y)
        rh = th.px(40)
        i = int(y // rh)
        if 0 <= i < len(getattr(self, "_rows", [])):
            return self._rows[i], i
        return None, -1

    def _lv_press(self, e):
        row, i = self._row_at(e)
        self._lv_drag_state = None
        if not row:
            return
        lay, y, x, mx, depth = row
        n = th.px(32)
        if e.x < th.px(28):
            lay.visible = not lay.visible
            self.commit("Visibilidade")
            return
        if lay.kind == "group" and x - th.px(14) <= e.x < x:
            lay.expanded = not lay.expanded
            return self.refresh_layers()
        if e.state & 0x4 and x <= e.x <= x + n:  # Ctrl+clique na miniatura: seleciona os pixels
            return self.select_layer_pixels(lay, "add" if e.state & 0x1 else "new")
        if mx is not None and mx <= e.x <= mx + n:
            if e.state & 0x1:  # Shift+clique na máscara: liga/desliga
                self.active_id = lay.id
                return self.toggle_mask()
            self.edit_mask = True
        else:
            self.edit_mask = False
        if self.tf:
            self.tf_apply()
        self.active_id = lay.id
        self.refresh_layers()
        self.refresh_layer_props()
        self._lv_drag_state = (lay, i, e.y)

    def _lv_drag(self, e):
        st = getattr(self, "_lv_drag_state", None)
        if not st:
            return
        lay, i, y0 = st
        if abs(e.y - y0) < 6:
            return
        self.lv.delete("drop")
        row, j = self._row_at(e)
        rh = th.px(40)
        y = self.lv.canvasy(e.y)
        if row is None:
            j = len(self._rows) - 1 if y > 0 else 0
            row = self._rows[j] if self._rows else None
        if row is None:
            return
        top = row[1]
        frac = (y - top) / rh
        w = self.lv.winfo_width()
        if row[0].kind == "group" and 0.3 < frac < 0.7:
            self.lv.create_rectangle(1, top + 1, w - 1, top + rh - 1, outline=th.ACCENT, width=2, tags="drop")
            self._drop = (row[0], "into")
        else:
            yy = top if frac < 0.5 else top + rh
            self.lv.create_line(0, yy, w, yy, fill=th.ACCENT, width=3, tags="drop")
            self._drop = (row[0], "above" if frac < 0.5 else "below")

    def _lv_release(self, e):
        st = getattr(self, "_lv_drag_state", None)
        self._lv_drag_state = None
        self.lv.delete("drop")
        drop = getattr(self, "_drop", None)
        self._drop = None
        if not st or not drop:
            return
        lay = st[0]
        target, where = drop
        if target is lay:
            return
        # não pode pôr um grupo dentro dele mesmo
        if lay.kind == "group" and any(t is target for t in self.doc.all_layers(lay.children)):
            return
        src = self.doc.parent_list(lay)
        src.remove(lay)
        if where == "into":
            target.children.append(lay)
            target.expanded = True
        else:
            pl = self.doc.parent_list(target)
            idx = pl.index(target)
            # a lista vai de baixo para cima: "acima" no painel = índice maior
            pl.insert(idx + 1 if where == "above" else idx, lay)
        self.commit("Ordem das camadas")

    def _lv_double(self, e):
        row, _i = self._row_at(e)
        if not row:
            return
        lay = row[0]
        if e.x < th.px(28):
            return
        if lay.text:
            self.active_id = lay.id
            return self.edit_text(lay)
        self.rename_layer(lay)

    def _lv_menu(self, e):
        row, _i = self._row_at(e)
        if row:
            self.active_id = row[0].id
            self.refresh_layers()
            self.refresh_layer_props()
        lay = self.active
        items = [("Renomear...", self.rename_layer), ("Duplicar camada", self.duplicate_layer), ("Excluir camada", self.delete_layer), None,
                 ("Selecionar pixels", self.select_layer_pixels), ("Camada via cópia", self.layer_via_copy), None]
        if lay and lay.text:
            items += [("Editar texto...", lambda: self.edit_text(lay)), ("Rasterizar texto", self.rasterize), None]
        if lay and lay.mask is not None:
            items += [("Editar máscara / pixels", self.toggle_mask_edit), ("Ativar/desativar máscara", self.toggle_mask),
                      ("Aplicar máscara", self.apply_mask), ("Excluir máscara", self.delete_mask), None]
        else:
            items += [("Adicionar máscara (revelar tudo)", lambda: self.add_mask("reveal")),
                      ("Adicionar máscara da seleção", lambda: self.add_mask("sel")), None]
        items += [("Criar/soltar máscara de recorte", self.toggle_clip),
                  ("Efeitos de camada", [(n, lambda k=k: self.layer_effect(k)) for k, n in self.EFFECTS]), None,
                  ("Agrupar", self.group_layers)]
        if lay and lay.kind == "group":
            items.append(("Desagrupar", self.ungroup))
        items += [("Mesclar abaixo", self.merge_down), ("Mesclar visíveis", self.merge_visible), ("Achatar imagem", self.flatten), None,
                  ("Exportar camada como PNG...", self.export_layer)]
        self._menu(items).tk_popup(e.x_root, e.y_root)

    # ================================================================= ajustes e filtros
    def _adjust_target(self):
        lay = self._paint_target(need_visible=False)
        if lay is None:
            return None
        if self.edit_mask and lay.mask is not None:
            return lay, self._mask_rgba(lay), True
        if lay.img.size == 0:
            self.status("A camada está vazia.", warn=True)
            return None
        return lay, lay.img, False

    def _apply_result(self, lay, orig, res, on_mask):
        if self.sel is not None:
            ox, oy = (lay.mask_x, lay.mask_y) if on_mask else (lay.x, lay.y)
            fake = Layer("", orig, ox, oy)
            m = self._sel_for_layer(fake).astype(np.float32)[..., None] / 255
            res = np.clip(orig * (1 - m) + res.astype(np.float32) * m + 0.5, 0, 255).astype(np.uint8)
        if on_mask:
            lay.mask = np.ascontiguousarray(res[..., 0])
        else:
            if lay.lock_alpha:
                res = res.copy()
                res[..., 3] = orig[..., 3]
            lay.img = res
        self.request_render()

    def quick_adjust(self, label, fn):
        t = self._adjust_target()
        if t is None:
            return
        lay, orig, on_mask = t
        self._apply_result(lay, orig, fn(orig), on_mask)
        self.commit(label)

    ADJ = {
        "bc": ("Brilho/Contraste", [dict(key="b", label="Brilho", kind="int", min=-150, max=150, value=0),
                                    dict(key="c", label="Contraste", kind="int", min=-50, max=100, value=0)],
               lambda a, v: ops.brightness_contrast(a, v["b"], v["c"])),
        "levels": ("Níveis", [dict(key="ib", label="Entrada: preto", kind="int", min=0, max=253, value=0),
                              dict(key="g", label="Entrada: gama", kind="float", min=0.1, max=5, value=1.0, step=0.01),
                              dict(key="iw", label="Entrada: branco", kind="int", min=2, max=255, value=255),
                              dict(key="ob", label="Saída: preto", kind="int", min=0, max=255, value=0),
                              dict(key="ow", label="Saída: branco", kind="int", min=0, max=255, value=255)],
                   lambda a, v: ops.levels(a, v["ib"], v["iw"], v["g"], v["ob"], v["ow"])),
        "exposure": ("Exposição", [dict(key="ev", label="Exposição (EV)", kind="float", min=-5, max=5, value=0, step=0.01),
                                   dict(key="g", label="Correção de gama", kind="float", min=0.2, max=3, value=1, step=0.01)],
                     lambda a, v: ops.exposure(a, v["ev"], v["g"])),
        "vibrance": ("Vibratilidade", [dict(key="v", label="Vibratilidade", kind="int", min=-100, max=100, value=30)],
                     lambda a, v: ops.vibrance(a, v["v"])),
        "hue": ("Matiz/Saturação", [dict(key="h", label="Matiz", kind="int", min=-180, max=180, value=0),
                                    dict(key="s", label="Saturação", kind="int", min=-100, max=100, value=0),
                                    dict(key="l", label="Luminosidade", kind="int", min=-100, max=100, value=0),
                                    dict(key="c", label="Colorir", kind="bool", value=False)],
                lambda a, v: ops.hue_saturation(a, v["h"], v["s"], v["l"], v["c"])),
        "balance": ("Equilíbrio de cores", [dict(key="r", label="Ciano ↔ Vermelho", kind="int", min=-100, max=100, value=0),
                                            dict(key="g", label="Magenta ↔ Verde", kind="int", min=-100, max=100, value=0),
                                            dict(key="b", label="Amarelo ↔ Azul", kind="int", min=-100, max=100, value=0)],
                    lambda a, v: ops.color_balance(a, v["r"], v["g"], v["b"])),
        "mixer": ("Misturador de canais",
                  [dict(key="mono", label="Monocromático", kind="bool", value=False)]
                  + [f for o, out in (("r", "Saída: vermelho"), ("g", "Saída: verde"), ("b", "Saída: azul"))
                     for f in [dict(kind="sep", label=out)]
                     + [dict(key=o + c, label=lb, kind="int", min=-200, max=200, value=100 if o == c else 0)
                        for c, lb in (("r", "Vermelho (%)"), ("g", "Verde (%)"), ("b", "Azul (%)"), ("k", "Constante (%)"))]],
                  lambda a, v: ops.channel_mixer(a, [[v[o + c] for c in "rgbk"] for o in "rgb"], v["mono"])),
        "threshold": ("Limiar", [dict(key="t", label="Nível", kind="int", min=1, max=255, value=128)], lambda a, v: ops.threshold(a, v["t"])),
        "posterize": ("Posterizar", [dict(key="n", label="Níveis", kind="int", min=2, max=64, value=4)], lambda a, v: ops.posterize(a, v["n"])),
        "gblur": ("Desfoque gaussiano", [dict(key="r", label="Raio (px)", kind="float", min=0.1, max=100, value=2, step=0.1)],
                  lambda a, v: ops.gaussian_blur(a, v["r"])),
        "bblur": ("Desfoque de caixa", [dict(key="r", label="Raio (px)", kind="int", min=1, max=100, value=3)], lambda a, v: ops.box_blur(a, v["r"])),
        "mblur": ("Desfoque de movimento", [dict(key="a", label="Ângulo", kind="int", min=-90, max=90, value=0),
                                            dict(key="d", label="Distância (px)", kind="int", min=1, max=200, value=10)],
                  lambda a, v: ops.motion_blur(a, v["d"], v["a"])),
        "unsharp": ("Máscara de nitidez", [dict(key="p", label="Quantidade (%)", kind="int", min=1, max=500, value=100),
                                           dict(key="r", label="Raio (px)", kind="float", min=0.1, max=50, value=1.5, step=0.1),
                                           dict(key="t", label="Limiar", kind="int", min=0, max=255, value=0)],
                    lambda a, v: ops.unsharp(a, v["r"], v["p"], v["t"])),
        "median": ("Mediana", [dict(key="s", label="Tamanho", kind="int", min=3, max=15, value=3)], lambda a, v: ops.median(a, v["s"])),
        "noise": ("Adicionar ruído", [dict(key="n", label="Quantidade (%)", kind="float", min=0.1, max=100, value=8, step=0.1),
                                      dict(key="m", label="Monocromático", kind="bool", value=True)], lambda a, v: ops.add_noise(a, v["n"], v["m"])),
        "pixelate": ("Mosaico", [dict(key="c", label="Tamanho da célula", kind="int", min=2, max=200, value=8)], lambda a, v: ops.pixelate(a, v["c"])),
    }

    def adjust(self, key):
        title, fields, fn = self.ADJ[key]
        t = self._adjust_target()
        if t is None:
            return
        lay, orig, on_mask = t

        def preview(v):
            self._apply_result(lay, orig, fn(orig, v) if v is not None else orig, on_mask)

        def ok(v):
            self._apply_result(lay, orig, fn(orig, v), on_mask)
            self.commit(title)

        def cancel():
            self._apply_result(lay, orig, orig, on_mask)
            self._goto(self.hidx)
        notes = ["No monocromático vale só a saída vermelha."] if key == "mixer" else []
        notes += ["Vale só dentro da seleção."] if self.sel is not None else []
        notes += ["Editando a máscara."] if on_mask else []
        dialogs.Form(self, title, fields, ok, preview, cancel, note="\n".join(notes), preset_key=key)

    def match_color(self):
        """Leva o tom de outra camada, aba, arquivo ou preset para a camada atual."""
        title = "Corresponder cor"
        t = self._adjust_target()
        if t is None:
            return
        lay, orig, on_mask = t
        if on_mask:
            return self.status("Corresponder cor vale para os pixels: saia da edição da máscara.", warn=True)
        lab = ops.rgb_to_lab(orig)
        cur = ops.color_stats(orig, self._sel_for_layer(lay), lab)
        if cur is None:
            return self.status("Não há pixels visíveis para ajustar (camada ou seleção vazia).", warn=True)

        items = [(f"Camada: {o.name}", lambda o=o: ops.color_stats(o.img))
                 for o in reversed(list(self.doc.all_layers())) if o is not lay and o.kind == "pixel" and o.img.size]
        items += [(f"Aba: {s.get('doc_title') or 'Sem título'}", lambda s=s: ops.color_stats(s["doc"].flatten_rgba()))
                  for i, s in enumerate(self.tabs) if i != self.cur and s]

        def load_file():
            p = filedialog.askopenfilename(parent=self, title="Imagem com as cores que você quer", filetypes=OPEN_TYPES)
            if not p:
                return None
            try:
                st = ops.color_stats(open_image_file(p).flatten_rgba())
            except Exception as e:  # noqa: BLE001
                messagebox.showerror(title, f"Não consegui abrir {os.path.basename(p)}:\n{e}", parent=self)
                return None
            if st is None:
                messagebox.showinfo(title, "Esta origem está toda transparente.", parent=self)
                return None
            return os.path.basename(p), st

        def build(v):
            return ops.match_color(orig, v["src"], cur, v["lum"], v["color"], v["fade"], v["neutral"], lab)

        def preview(v):
            self._apply_result(lay, orig, build(v) if v is not None and v["src"] else orig, False)

        def ok(v):
            if not v["src"]:
                cancel()
                return self.status("Nada mudou: nenhuma origem foi escolhida.", warn=True)
            self._apply_result(lay, orig, build(v), False)
            self.commit(title)

        def cancel():
            self._apply_result(lay, orig, orig, False)
            self._goto(self.hidx)
        dialogs.Form(self, title, [
            dict(key="src", label="Origem", kind="custom", make=lambda p, ch: dialogs.ColorSource(p, ch, items, load_file)),
            dict(key="lum", label="Luminosidade (%)", kind="int", min=1, max=200, value=100),
            dict(key="color", label="Intensidade da cor (%)", kind="int", min=0, max=200, value=100),
            dict(key="fade", label="Atenuar (%)", kind="int", min=0, max=100, value=0),
            dict(key="neutral", label="Neutralizar cor dominante", kind="bool", value=False)],
            ok, preview, cancel, preset_key="match",
            note="O preset guarda as cores da origem: depois dá para usar sem abrir a imagem de referência."
                 + ("\nVale só dentro da seleção." if self.sel is not None else ""))

    def adjust_menu(self, w):
        m = self._menu(self._adj_items + [None, ("Desfoque gaussiano...", lambda: self.adjust("gblur")),
                                          ("Máscara de nitidez...", lambda: self.adjust("unsharp"))])
        m.tk_popup(w.winfo_rootx(), w.winfo_rooty())

    # ------------------------------------------------------------------ efeitos de camada (rasterizados)
    EFFECTS = [("shadow", "Sombra projetada..."), ("glow", "Brilho externo..."), ("stroke", "Contorno (traço)..."),
               ("inner", "Sombra interna..."), ("overlay", "Sobreposição de cor..."), ("bevel", "Chanfro e entalhe...")]

    def effects_menu(self, w):
        self._menu([(n, lambda k=k: self.layer_effect(k)) for k, n in self.EFFECTS]).tk_popup(w.winfo_rootx(), w.winfo_rooty())

    def layer_effect(self, key):
        lay = self.active
        if lay is None or lay.kind != "pixel" or lay.img.size == 0:
            return self.status("Escolha uma camada com pixels.", warn=True)
        orig = lay.img
        ox, oy = lay.x, lay.y
        extra = {"lay": None}
        specs = {
            "shadow": ("Sombra projetada", [dict(key="color", label="Cor", kind="color", value=(0, 0, 0)),
                                            dict(key="op", label="Opacidade (%)", kind="int", min=0, max=100, value=75),
                                            dict(key="ang", label="Ângulo", kind="int", min=-180, max=180, value=120),
                                            dict(key="dist", label="Distância (px)", kind="int", min=0, max=200, value=5),
                                            dict(key="spread", label="Espalhamento (px)", kind="int", min=0, max=50, value=0),
                                            dict(key="size", label="Tamanho/desfoque (px)", kind="int", min=0, max=100, value=5)]),
            "glow": ("Brilho externo", [dict(key="color", label="Cor", kind="color", value=(255, 255, 190)),
                                        dict(key="op", label="Opacidade (%)", kind="int", min=0, max=100, value=75),
                                        dict(key="spread", label="Espalhamento (px)", kind="int", min=0, max=50, value=2),
                                        dict(key="size", label="Tamanho (px)", kind="int", min=1, max=100, value=8)]),
            "stroke": ("Contorno", [dict(key="size", label="Tamanho (px)", kind="int", min=1, max=60, value=3),
                                    dict(key="color", label="Cor", kind="color", value=(0, 0, 0)),
                                    dict(key="pos", label="Posição", kind="choice", options=["Fora", "Dentro", "Centro"], value="Fora"),
                                    dict(key="op", label="Opacidade (%)", kind="int", min=0, max=100, value=100)]),
            "inner": ("Sombra interna", [dict(key="color", label="Cor", kind="color", value=(0, 0, 0)),
                                         dict(key="op", label="Opacidade (%)", kind="int", min=0, max=100, value=60),
                                         dict(key="ang", label="Ângulo", kind="int", min=-180, max=180, value=120),
                                         dict(key="dist", label="Distância (px)", kind="int", min=0, max=100, value=4),
                                         dict(key="size", label="Tamanho (px)", kind="int", min=0, max=100, value=5)]),
            "overlay": ("Sobreposição de cor", [dict(key="color", label="Cor", kind="color", value=self.fg),
                                                dict(key="op", label="Opacidade (%)", kind="int", min=0, max=100, value=100)]),
            "bevel": ("Chanfro e entalhe", [dict(key="depth", label="Tamanho (px)", kind="int", min=1, max=30, value=4),
                                            dict(key="ang", label="Ângulo da luz", kind="int", min=-180, max=180, value=120),
                                            dict(key="op", label="Intensidade (%)", kind="int", min=0, max=100, value=70)]),
        }
        title, fields = specs[key]

        def build(v):
            op = v["op"] * 255 // 100
            if key in ("shadow", "glow"):
                if key == "shadow":
                    a = math.radians(v["ang"])
                    dx, dy = -math.cos(a) * v["dist"], math.sin(a) * v["dist"]
                    sh, n = ops.drop_shadow(orig, dx, dy, v["size"] / 2, v["color"], op, v["spread"])
                else:
                    sh, n = ops.outer_glow(orig, v["size"] / 2, v["color"], op, v["spread"])
                return ("below", sh, n)
            if key == "stroke":
                pos = {"Fora": "outside", "Dentro": "inside", "Centro": "center"}[v["pos"]]
                img, n = ops.stroke(orig, v["size"], v["color"], pos, op)
                return ("self", img, n)
            if key == "inner":
                a = math.radians(v["ang"])
                return ("self", ops.inner_shadow(orig, -math.cos(a) * v["dist"], math.sin(a) * v["dist"], v["size"] / 2, v["color"], op), 0)
            if key == "overlay":
                return ("self", ops.color_overlay(orig, v["color"], op), 0)
            return ("self", ops.bevel(orig, v["depth"], v["ang"], (255, 255, 255), (0, 0, 0), op), 0)

        def show(v):
            if extra["lay"] is not None:
                pl = self.doc.parent_list(extra["lay"])
                if pl and extra["lay"] in pl:
                    pl.remove(extra["lay"])
                extra["lay"] = None
            lay.img, lay.x, lay.y = orig, ox, oy
            if v is not None:
                where, img, n = build(v)
                if where == "below":
                    e = Layer(f"{title} de {lay.name}", img, ox - n, oy - n)
                    e.clip = False
                    pl = self.doc.parent_list(lay)
                    pl.insert(pl.index(lay), e)
                    extra["lay"] = e
                else:
                    lay.img, lay.x, lay.y = img, ox - n, oy - n
            self.request_render()

        def ok(v):
            show(v)
            if extra["lay"] is not None:
                extra["lay"].trim()
            lay.trim()
            self.commit(title)

        def cancel():
            show(None)
            self._goto(self.hidx)
        note = "Sombra e brilho viram uma camada nova logo abaixo (dá para mover, apagar ou mudar a opacidade depois)." \
            if key in ("shadow", "glow") else "O efeito é aplicado nos pixels da camada (Desfazer volta)."
        dialogs.Form(self, title, fields, ok, show, cancel, note=note, preset_key="fx_" + key)

    # ================================================================= imagem
    def image_size(self):
        W, H = self.doc.width, self.doc.height

        def ok(v):
            nw, nh = max(1, v["w"]), max(1, v["h"])
            if v["keep"] and nw != W:
                nh = max(1, round(H * nw / W))
            method = ops.resample_name(v["m"])
            kx, ky = nw / W, nh / H
            for lay in self.doc.all_layers():
                if lay.kind == "pixel" and lay.img.size:
                    lay.img = ops.resize(lay.img, max(1, round(lay.w * kx)), max(1, round(lay.h * ky)), method)
                    lay.text = None
                lay.x, lay.y = round(lay.x * kx), round(lay.y * ky)
                if lay.mask is not None and lay.mask.size:
                    mh, mw = lay.mask.shape
                    lay.mask = np.asarray(Image.fromarray(lay.mask, "L").resize((max(1, round(mw * kx)), max(1, round(mh * ky))), method)).copy()
                    lay.mask_x, lay.mask_y = round(lay.mask_x * kx), round(lay.mask_y * ky)
            self.doc.width, self.doc.height = nw, nh
            self.sel = None
            self.commit("Tamanho da imagem")
            self.zoom_fit()
        dialogs.Form(self, "Tamanho da imagem", [
            dict(key="w", label="Largura (px)", kind="int", min=1, max=8192, value=W),
            dict(key="h", label="Altura (px)", kind="int", min=1, max=8192, value=H),
            dict(key="keep", label="Manter proporção (pela largura)", kind="bool", value=True),
            dict(key="m", label="Reamostragem", kind="choice", options=["Lanczos", "Bicúbico", "Bilinear", "Vizinho mais próximo"], value="Lanczos"),
        ], ok)

    def canvas_size(self):
        W, H = self.doc.width, self.doc.height
        anchors = ["Centro", "Superior esquerdo", "Superior", "Superior direito", "Esquerda", "Direita", "Inferior esquerdo", "Inferior",
                   "Inferior direito"]

        def ok(v):
            nw, nh = max(1, v["w"]), max(1, v["h"])
            a = v["a"]
            fx = 0.5 if a in ("Centro", "Superior", "Inferior") else (0 if "esquerd" in a.lower() or a == "Esquerda" else 1)
            fy = 0.5 if a in ("Centro", "Esquerda", "Direita") else (0 if a.startswith("Superior") else 1)
            dx, dy = round((nw - W) * fx), round((nh - H) * fy)
            for lay in self.doc.all_layers():
                lay.x += dx
                lay.y += dy
                lay.mask_x += dx
                lay.mask_y += dy
            self.doc.width, self.doc.height = nw, nh
            self.sel = None
            self.commit("Tamanho da tela")
            self.zoom_fit()
        dialogs.Form(self, "Tamanho da tela", [
            dict(key="w", label="Largura (px)", kind="int", min=1, max=8192, value=W),
            dict(key="h", label="Altura (px)", kind="int", min=1, max=8192, value=H),
            dict(key="a", label="Âncora", kind="choice", options=anchors, value="Centro")], ok)

    def rotate_doc(self, angle):
        W, H = self.doc.width, self.doc.height
        for lay in self.doc.all_layers():
            if lay.kind == "pixel":
                cx, cy = lay.x + lay.w / 2, lay.y + lay.h / 2
                if lay.img.size:
                    lay.img = np.ascontiguousarray(np.rot90(lay.img, {90: 1, -90: 3, 180: 2}[angle]))
                lay.text = None
                ncx, ncy = self._rot_point(cx, cy, W, H, angle)
                lay.x, lay.y = round(ncx - lay.w / 2), round(ncy - lay.h / 2)
            if lay.mask is not None and lay.mask.size:
                mh, mw = lay.mask.shape
                cx, cy = lay.mask_x + mw / 2, lay.mask_y + mh / 2
                lay.mask = np.ascontiguousarray(np.rot90(lay.mask, {90: 1, -90: 3, 180: 2}[angle]))
                ncx, ncy = self._rot_point(cx, cy, W, H, angle)
                mh, mw = lay.mask.shape
                lay.mask_x, lay.mask_y = round(ncx - mw / 2), round(ncy - mh / 2)
        if angle in (90, -90):
            self.doc.width, self.doc.height = H, W
        self.sel = None
        self.commit("Girar imagem")
        self.zoom_fit()

    @staticmethod
    def _rot_point(x, y, W, H, angle):
        if angle == 180:
            return W - x, H - y
        if angle == 90:  # anti-horário
            return y, W - x
        return H - y, x

    def flip_doc(self, horizontal):
        W, H = self.doc.width, self.doc.height
        for lay in self.doc.all_layers():
            if lay.kind == "pixel" and lay.img.size:
                lay.img = np.ascontiguousarray(lay.img[:, ::-1] if horizontal else lay.img[::-1])
                lay.text = None
                if horizontal:
                    lay.x = W - lay.x - lay.w
                else:
                    lay.y = H - lay.y - lay.h
            if lay.mask is not None and lay.mask.size:
                mh, mw = lay.mask.shape
                lay.mask = np.ascontiguousarray(lay.mask[:, ::-1] if horizontal else lay.mask[::-1])
                if horizontal:
                    lay.mask_x = W - lay.mask_x - mw
                else:
                    lay.mask_y = H - lay.mask_y - mh
        if self.sel is not None:
            self.sel = np.ascontiguousarray(self.sel[:, ::-1] if horizontal else self.sel[::-1])
        self.commit("Espelhar tela")

    # ================================================================= área de transferência
    def copy(self, merged=False, cut=False):
        W, H = self.doc.width, self.doc.height
        if merged:
            src = self.get_comp()
        else:
            lay = self.active
            if lay is None or lay.kind != "pixel":
                return self.status("Escolha uma camada de pixels.", warn=True)
            src = lay.canvas_rgba(W, H)
        if self.sel is not None:
            src = src.copy()
            src[..., 3] = (src[..., 3].astype(np.float32) * self.sel / 255 + 0.5).astype(np.uint8)
            bb = ops.sel_bbox(self.sel)
            if bb:
                x0, y0, x1, y1 = bb
                src = src[y0:y1, x0:x1]
                self._clip_pos = (x0, y0)
        else:
            self._clip_pos = (0, 0)
        ok = clip.copy_image(np.ascontiguousarray(src))
        self._clip = np.ascontiguousarray(src)
        self.status("Copiado" + (" (também para outros programas)." if ok else "."))
        if cut:
            self.clear(label="Recortar")

    def cut(self):
        self.copy(cut=True)

    def paste(self):
        got = clip.paste_image()
        if isinstance(got, list):
            imgs = [p for p in got if os.path.splitext(p)[1].lower() in imgload.EXTS]
            if not imgs:
                return self.status("A área de transferência tem arquivos, mas nenhuma imagem.", warn=True)
            d = open_image_file(imgs[0])
            got = d.composite()
            name = os.path.splitext(os.path.basename(imgs[0]))[0]
        else:
            name = "Colado"
        if got is None:
            got = getattr(self, "_clip", None)
        if got is None:
            return self.status("Nada para colar.", warn=True)
        pos = getattr(self, "_clip_pos", None) if got is getattr(self, "_clip", None) else None
        h, w = got.shape[:2]
        if pos and pos != (0, 0):
            self.add_pixels_layer(got, name, x=pos[0], y=pos[1])
        else:
            self.add_pixels_layer(got, name, center=True, transform=(w > self.doc.width or h > self.doc.height))

    def clear(self, label="Limpar"):
        lay = self._paint_target(need_visible=False)
        if lay is None:
            return
        W, H = self.doc.width, self.doc.height
        m = self.sel if self.sel is not None else np.full((H, W), 255, np.uint8)
        if self.edit_mask and lay.mask is not None:
            k = m.astype(np.float32) / 255
            lay.mask = np.clip(lay.mask * (1 - k) + 255 * 0 * k, 0, 255).astype(np.uint8)
        else:
            ml = self._sel_for_layer(lay, m).astype(np.float32) / 255
            img = lay.img.copy()
            img[..., 3] = (img[..., 3] * (1 - ml) + 0.5).astype(np.uint8)
            lay.img = img
        self.commit(label)

    # ================================================================= teclado
    def _bind_keys(self):
        b = self.bind
        C = "<Control-"
        for seq, fn in (("z", self.undo), ("Z", self.redo), ("y", self.redo), ("s", self.save), ("S", self.save_as),
                        ("o", self.open_dialog), ("n", self.new_dialog), ("N", self.new_layer), ("a", self.select_all),
                        ("d", self.deselect), ("D", self.reselect), ("I", self.invert_sel), ("i", lambda: self.quick_adjust("Inverter", ops.invert)),
                        ("j", self.layer_via_copy), ("J", lambda: self.layer_via_copy(cut=True)), ("e", self.merge_down),
                        ("E", self.merge_visible), ("g", self.group_layers), ("G", self.ungroup), ("t", self.free_transform),
                        ("c", self.copy), ("C", lambda: self.copy(merged=True)), ("x", self.cut), ("v", self.paste),
                        ("u", lambda: self.adjust("hue")), ("U", lambda: self.quick_adjust("Dessaturar", ops.desaturate)),
                        ("l", lambda: self.adjust("levels")), ("b", lambda: self.adjust("balance")), ("w", self.close_tab),
                        ("0", self.zoom_fit), ("1", lambda: self.set_zoom(1.0)), ("plus", lambda: self.zoom_by(1.25)),
                        ("equal", lambda: self.zoom_by(1.25)), ("minus", lambda: self.zoom_by(0.8)),
                        ("bracketright", lambda: self.move_layer(1)), ("bracketleft", lambda: self.move_layer(-1)),
                        ("braceright", lambda: self.move_layer(99)), ("braceleft", lambda: self.move_layer(-99)),
                        ("backslash", self.toggle_mask_edit), ("BackSpace", lambda: self.fill_sel(self.bg_color)),
                        ("P", self.place_dialog)):
            b(f"{C}{seq}>", lambda e, fn=fn: self._ctl(e, fn))
        b("<Control-Tab>", lambda e: (self.next_tab(-1 if e.state & 0x1 else 1), "break")[1])
        b("<Control-Shift-Tab>", lambda e: (self.next_tab(-1), "break")[1])
        b("<Control-Alt-g>", lambda e: self.toggle_clip())
        b("<Control-Alt-i>", lambda e: self.image_size())
        b("<Control-Alt-c>", lambda e: self.canvas_size())
        b("<Alt-BackSpace>", lambda e: None if self._typing(e) else self.fill_sel(self.fg))
        b("<Shift-F6>", lambda e: self.modify_sel("feather"))
        b("<Key>", self._key)
        b("<KeyRelease-space>", lambda e: self._space_up())
        b("<Return>", lambda e: None if self._typing(e) else self._enter())
        b("<Escape>", lambda e: self.finish_pending(cancel=True))

    def _ctl(self, e, fn):
        if self._typing(e) and fn not in (self.save, self.save_as, self.close_tab, self.undo, self.redo):
            return None
        fn()
        return "break"

    def _typing(self, e):
        w = self.focus_get()
        return w is not None and w.winfo_class() in ("Entry", "TEntry", "Text", "TSpinbox", "Spinbox", "TCombobox", "Listbox")

    def _space_up(self):
        self._space = False
        self.cv.configure(cursor={"move": "fleur", "hand": "hand2", "text": "xterm"}.get(self.tool, "crosshair"))

    def _enter(self):
        if self.tf:
            self.tf_apply()
        elif self.crop_rect:
            self.crop_apply()
        elif self.lasso_pts and len(self.lasso_pts) > 2:
            pts = self.lasso_pts
            self.lasso_pts = []
            self.cv.delete("lasso")
            self._apply_sel(ops.sel_polygon(self.doc.width, self.doc.height, pts), getattr(self, "_lasso_mode", "new"))

    def _key(self, e):
        if self._typing(e) or e.state & 0x4:
            return
        k = e.keysym
        if k == "space":
            if not self._space:
                self._space = True
                self.cv.configure(cursor="hand2")
            return "break"
        if k in ("Delete",):
            return self.clear()
        if k in ("Left", "Right", "Up", "Down"):
            if self.tool == "move" or self.tf:
                n = 10 if e.state & 0x1 else 1
                dx, dy = {"Left": (-n, 0), "Right": (n, 0), "Up": (0, -n), "Down": (0, n)}[k]
                if self.tf:
                    self.tf["cx"] += dx
                    self.tf["cy"] += dy
                    self._tf_preview()
                else:
                    self.nudge(dx, dy)
                return "break"
            return
        ch = e.char.lower() if e.char else ""
        if ch == "[":
            self.v["size"].set(max(1, self.v_int("size") - (1 if self.v_int("size") <= 10 else 5)))
        elif ch == "]":
            self.v["size"].set(self.v_int("size") + (1 if self.v_int("size") < 10 else 5))
        elif ch == "x":
            self.swap_colors()
        elif ch == "d":
            self.default_colors()
        elif ch == "g":
            self.set_tool("gradient" if self.tool == "bucket" else ("bucket" if self.tool == "gradient" else "gradient"))
        elif ch in "0123456789" and ch and self.tool in ("brush", "eraser", "clone", "gradient"):
            self.v["opacity"].set(100 if ch == "0" else int(ch) * 10)
            self.status(f"Opacidade {self.v['opacity'].get()}%")
        elif ch:
            for key, _l, _i, sc in TOOLS:
                if sc.lower() == ch and key not in ("gradient", "bucket"):
                    self.set_tool(key)
                    break

    # ================================================================= HUD / ajuda
    def _toggle_guide(self):
        self.request_render()

    def _toggle_preview(self):
        if self.show_preview.get():
            self.prev_frame.pack(fill="x", after=self._top_frame)
        else:
            self.prev_frame.pack_forget()
        self.request_render()

    def show_shortcuts(self):
        txt = (
            "FERRAMENTAS\n  V mover · M seleção · L laço · W varinha · C recortar · I conta-gotas · B pincel · S carimbo\n"
            "  E borracha · G balde/degradê · T texto · U formas · H mão · Z zoom · Espaço (segurar) = mão\n"
            "  [ ] tamanho do pincel · 1..0 opacidade · X troca as cores · D preto e branco\n\n"
            "ARQUIVO\n  Ctrl+N novo · Ctrl+O abrir · Ctrl+S salvar .psd · Ctrl+Shift+S salvar como · Ctrl+Shift+P inserir imagem\n\n"
            "EDITAR\n  Ctrl+Z desfazer · Ctrl+Shift+Z / Ctrl+Y refazer · Ctrl+C/X/V · Ctrl+Shift+C copiar mesclado\n"
            "  Ctrl+T transformação livre (Enter aplica, Esc cancela) · Del limpa · Alt+Backspace preenche com a frente\n\n"
            "SELEÇÃO\n  Ctrl+A tudo · Ctrl+D desmarcar · Ctrl+Shift+D de novo · Ctrl+Shift+I inverter · Shift soma · Alt subtrai\n"
            "  Ctrl+clique na miniatura da camada = selecionar os pixels dela\n\n"
            "CAMADAS\n  Ctrl+Shift+N nova · Ctrl+J via cópia · Ctrl+Shift+J via recorte · Ctrl+G agrupar · Ctrl+E mesclar abaixo\n"
            "  Ctrl+Alt+G máscara de recorte · Ctrl+] / Ctrl+[ subir/descer · Ctrl+\\ editar máscara/pixels\n"
            "  Arraste as camadas no painel para reordenar (solte no meio de um grupo para pôr dentro)\n\n"
            "AJUSTES\n  Ctrl+L níveis · Ctrl+U matiz/saturação · Ctrl+B equilíbrio de cores · Ctrl+I inverter · Ctrl+Shift+U dessaturar\n\n"
            "VISTA\n  Ctrl+roda ou Alt+roda zoom · roda rola · Shift+roda rola de lado · botão do meio arrasta\n"
            "  Ctrl+0 ajustar à janela · Ctrl+1 100% · Ctrl++ / Ctrl+- zoom")
        win = tk.Toplevel(self)
        win.title("Atalhos do Editor de Imagem")
        win.configure(bg=th.BG)
        t = tk.Text(win, width=112, height=30, bg=th.BG, fg=th.FG, font=th.MONO_S, relief="flat", padx=14, pady=12)
        t._i18n = True  # ajuda do programa: traduzida conforme o idioma
        t.insert("1.0", txt)
        t.configure(state="disabled")
        t.pack(fill="both", expand=True)

    def about(self):
        from . import VERSION
        messagebox.showinfo("Editor de Imagem", f"Editor de Imagem {VERSION} (módulo à parte do MUA Studio)\n\n"
                            "Abre e salva .psd com camadas, grupos e máscaras; ferramentas, ajustes e filtros no estilo do Photoshop.\n"
                            "Modos de mesclagem e a leitura de PSD seguem a especificação da Adobe, com as fórmulas "
                            "\"iguais ao Photoshop\" do PhotoCraft (storytold/photocraft, Apache-2.0/MIT).", parent=self)
