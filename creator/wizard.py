"""Janela do Criador de Personagem: assistente em etapas, visualizador (Insight) e FAQ.

Usa o visual (theme.py) e as ferramentas do MUA Studio, mas não depende de app.py: recebe um 'host'
com proj, created, anim_tools e all_characters() - o App do MUA Studio ou o StandaloneHost de __main__.py.
"""
from __future__ import annotations

import json
import os
import re
import tkinter as tk
import webbrowser
from tkinter import ttk, filedialog, messagebox

import theme as th
import extras
import project as pj

from . import builder, knowledge, viewer, powers, ux, padrao
from .powers_ui import PowersPanel
from .catalog_ui import CatalogTab
from . import catalog

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(HERE, "settings.json")
IGB_TYPES = [("Modelos Alchemy", "*.igb"), ("Todos os arquivos", "*.*")]

STEPS = [("base", "Personagem-base", "people"), ("ident", "Identidade", "card"), ("skins", "Skins e HUD", "palette"),
         ("menu", "Menu e loading", "film"), ("stats", "Atributos", "sliders"), ("powers", "Poderes", "bolt"),
         ("review", "Revisão e criar", "check")]
# uma frase por etapa (a explicação longa de knowledge.STEP_TIPS fica no '?' do cabeçalho)
STEP_SHORT = {"base": "Escolha quem empresta poderes, animações, efeitos e sons. Ele não é alterado.",
              "ident": "Dê um nome ao personagem e escolha o número dele.",
              "skins": "Até 6 roupas. Sem arquivo, cada roupa usa a do personagem-base.",
              "menu": "Mannequin da seleção, telas de loading e retrato. Tudo opcional.",
              "stats": "Vida, força, energia, tamanho e se ele voa.",
              "powers": "Monte a lista de poderes: mantenha, troque pela técnica de outro herói e ajuste.",
              "review": "Confira e crie. Nada existente é alterado sem você permitir."}


def load_settings() -> dict:
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(d: dict):
    d = {**load_settings(), **d}   # mantém o que outras partes gravaram (ex.: prévia ligada/desligada)
    try:
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
    except OSError:
        pass


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "err": th.ERR_SOFT, "ok": th.OK,
          "accent": th.ACCENT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


class FileField(tk.Frame):
    """Campo de arquivo .igb: entrada + Escolher + Ver (Insight) + Limpar, com uma dica do valor padrão."""

    def __init__(self, parent, win: "CreatorWindow", label: str, default_hint=lambda: "", on_change=None, width=46,
                 extra=()):
        super().__init__(parent, bg=th.PANEL)
        self.win = win
        self.var = tk.StringVar()
        self.default_hint = default_hint
        _lbl(self, label, width=18).pack(side="left")
        ttk.Entry(self, textvariable=self.var, width=width).pack(side="left", padx=(0, 6))
        # ícones (tk puro, desenham na hora) no lugar de 3 botões arredondados por campo: abre bem mais rápido
        for icon, tip, fn in (("folder", "Escolher arquivo .igb...", self.browse),
                              ("search", "Ver em 3D (skin, HUD, mannequin...)", self.view),
                              ("close", "Limpar (volta ao padrão)", lambda: self.var.set(""))) + tuple(extra):
            b = th.IconButton(self, icon, fn, bg=th.PANEL, font=th.ICON)
            b.pack(side="left", padx=1)
            th.tooltip(b, tip)
        self.hint = _lbl(self, "", "dim", th.UI_S)
        self.hint.pack(side="left", padx=8)
        self.var.trace_add("write", lambda *a: (self.refresh(), on_change and on_change()))
        self.after_idle(self.refresh)

    def browse(self):
        p = filedialog.askopenfilename(parent=self.win, filetypes=IGB_TYPES, title="Escolha o arquivo .igb",
                                       initialdir=self.win.last_dir or th.default_dir("skins"))
        if p:
            self.win.last_dir = os.path.dirname(p)
            self.var.set(os.path.normpath(p))

    def path(self) -> str:
        return self.var.get().strip().strip('"')

    def current(self) -> str:
        """Arquivo que vai ser usado: o escolhido ou o padrão (do personagem-base)."""
        return self.path() or (self.default_hint() or "")

    def view(self):
        self.win.view_3d(self.current())

    def refresh(self):
        p = self.path()
        if p:
            v = viewer.igb_version(p) if os.path.isfile(p) else None
            txt = "arquivo não encontrado" if not os.path.isfile(p) else f"igb v{v}" if v else "não parece um .igb"
            self.hint.configure(text=txt, fg=th.ERR_SOFT if not os.path.isfile(p) else th.DIM)
        else:
            d = self.default_hint()
            self.hint.configure(text=("padrão: " + os.path.basename(d)) if d else "(vazio: nenhum arquivo)", fg=th.FAINT)


class SkinRow(tk.Frame):
    def __init__(self, parent, win: "CreatorWindow", slot: builder.Slot):
        super().__init__(parent, bg=th.PANEL)
        self.win, self.slot = win, slot
        # rosto (HUD) da roupa à esquerda; o resto do cartão fica à direita dele
        self.thumb = tk.Label(self, bg=th.SURFACE, width=8, height=4, text=th.glyph("people"), font=th.ICON_L, fg=th.FAINT)
        self.thumb.pack(side="left", anchor="n", padx=(0, 12), pady=(2, 8))
        self._thumb_src = None
        top = tk.Frame(self, bg=th.PANEL)
        top.pack(fill="x")
        self.num_lbl = _lbl(top, "", "strong", th.UI_B, width=8)
        self.num_lbl.pack(side="left")
        _lbl(top, "final:").pack(side="left")
        self.suf = tk.StringVar(value=slot.suffix)
        ttk.Entry(top, textvariable=self.suf, width=4).pack(side="left", padx=(4, 12))
        _lbl(top, "nome no menu:").pack(side="left")
        self.name = tk.StringVar(value=slot.name)
        ttk.Entry(top, textvariable=self.name, width=24).pack(side="left", padx=(4, 12))
        self.patch = tk.BooleanVar(value=slot.patch)
        th.Check(top, text="hex-edit (gravar o número na skin)", variable=self.patch, command=win.changed).pack(side="left")
        rm = th.IconButton(top, "close", lambda: win.remove_slot(self), bg=th.PANEL, font=th.ICON)
        rm.pack(side="right")
        th.tooltip(rm, "Remover esta skin")
        base = slot.base_skin

        def dflt(kind):
            if not win.base or not base:
                return ""
            r = win.base.proj.root
            return os.path.join(r, "actors", f"{base}.igb") if kind == "skin" else os.path.join(r, "hud", f"hud_head_{base}.igb")

        self.skin = FileField(self, win, "   arquivo da skin:", lambda: dflt("skin"), win.changed)
        self.skin.var.set(slot.igb)
        self.skin.pack(fill="x", pady=(4, 0))
        self.hud = FileField(self, win, "   HUD (cabeça):", lambda: dflt("hud"), win.changed,
                             extra=(("palette", "Criar o HUD a partir de uma imagem (PNG/JPG)...", lambda: win.make_hud(self)),))
        self.hud.var.set(slot.hud)
        self.hud.pack(fill="x", pady=(2, 0))
        self.patch_lbl = _lbl(self, "", "dim", th.UI_XS)
        self.patch_lbl.pack(fill="x", padx=(130, 0))
        for v in (self.suf, self.name):
            v.trace_add("write", lambda *a: win.changed())
        th.hline(self, pady=(8, 8))

    def read(self) -> builder.Slot:
        s = self.slot
        s.suffix, s.name, s.patch = self.suf.get().strip(), self.name.get().strip(), self.patch.get()
        s.igb, s.hud = self.skin.path(), self.hud.path()
        return s

    def refresh(self, num: str):
        self.num_lbl.configure(text=(num + self.suf.get().strip()) if num else "?")
        src = self.skin.current()
        if src and os.path.isfile(src):
            n = builder.count_patchable(src)
            self.patch_lbl.configure(text="hex-edit: vai gravar o número dentro da skin" if n else
                                     "hex-edit: a skin já tem um nome próprio (copiada como está)")
        else:
            self.patch_lbl.configure(text="")
        hud = self.hud.current()
        if hud != self._thumb_src:
            self._thumb_src = hud
            self.win.thumbs.request(hud, 64, lambda ph: ph is not None and self.thumb.configure(
                image=ph, width=64, height=64, text=""))


class CreatorWindow(tk.Toplevel):
    def __init__(self, host, master=None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host = host
        self.settings = load_settings()
        self.title("Criar personagem do zero")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1180, 860, key="creator", esc=True)
        th.dialog_header(self, "Criar personagem do zero", "people", th.ACCENT)
        self.viewer = viewer.Viewer(self.settings.get("insight", ""))
        self.last_dir = self.settings.get("last_dir", "")
        self.base: pj.Character | None = None
        self.plan: builder.CreatePlan | None = None
        self.step = 0
        self._job = None
        self.rows: list[SkinRow] = []
        import toolpaths
        self.catalog_root = self.settings.get("catalog_root") or (toolpaths.get("jogo_base") or "")
        self.cat_proj = self._load_catalog_proj(self.catalog_root)
        self._chars_all = None   # lista de personagens calculada uma vez (talents_path relê os pacotes a cada chamada)
        self.chars = [c for c in self._all_chars() if c.skins and not c.is_npc]

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self.wiz = ttk.Frame(self.nb)
        self.view_tab = ttk.Frame(self.nb)
        self.faq_tab = ttk.Frame(self.nb)
        self.edit_tab = ttk.Frame(self.nb)
        self.cat_tab = ttk.Frame(self.nb)
        self.nb.add(self.wiz, text="  Assistente  ")
        self.nb.add(self.cat_tab, text="  Catálogo de poderes  ")
        self.nb.add(self.edit_tab, text="  Editar poderes  ")
        self.nb.add(self.view_tab, text="  Visualizar (Insight)  ")
        self.nb.add(self.faq_tab, text="  FAQ / Guia  ")
        self._build_wizard()
        # as outras abas só são montadas quando abertas pela primeira vez (a janela abre bem mais rápido)
        self._built: set[str] = set()
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self._ensure_tab(self.nb.select()), add="+")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.show_step(0)

    def _ensure_tab(self, which) -> None:
        """which: 'edit' | 'catalog' | 'view' | 'faq' ou o widget da aba."""
        names = {str(self.edit_tab): "edit", str(self.cat_tab): "catalog", str(self.view_tab): "view", str(self.faq_tab): "faq"}
        key = names.get(str(which), which)
        if key not in ("edit", "catalog", "view", "faq") or key in self._built:
            return
        self._built.add(key)
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            if key == "edit":
                self._build_edit()
            elif key == "catalog":
                self.catalog = CatalogTab(self.cat_tab, self)
                self.catalog.pack(fill="both", expand=True)
            elif key == "view":
                self._build_viewer()
            else:
                self._build_faq()
        finally:
            self.configure(cursor="")

    # ================================================================== jogo base (catálogo)
    @staticmethod
    def _load_catalog_proj(root):
        if not root or not pj.find_game_root(root):
            return None
        try:
            p = pj.Project(pj.find_game_root(root))
            p.label = "MUA original"
            return p
        except Exception:
            return None

    def _all_chars(self):
        """Personagens do MUA Studio + os do jogo base do catálogo (quando é outra pasta), já filtrados
        (com talentos e powerstyle). Calculado uma vez; set_catalog_root refaz."""
        if self._chars_all is not None:
            return list(self._chars_all)
        chars = [c for c in self.host.all_characters() if c.talents_path and c.powerstyle_path]
        cp = self.cat_proj
        roots = {os.path.normcase(c.proj.root) for c in chars} | {os.path.normcase(self.host.proj.root)}
        if cp is not None and os.path.normcase(cp.root) not in roots:  # a mesma pasta já aberta no MUA Studio não entra duas vezes
            chars += [c for c in cp.characters if c.talents_path and c.powerstyle_path]
        # personagens padrão do jogo (50 Roster Hack): os arquivos já estão na pasta mesmo quando o herostat não os lista
        ok, self.padrao_missing = padrao.characters(self.host.proj)
        oficial = {(c.proj.root, c.name.lower()): c for c in ok}
        have = {(c.proj.root, c.name.lower()) for c in chars}
        # quem tem o herostat da pessoa com skins que faltam troca pela versão oficial; quem nem está no herostat entra
        chars = [oficial.get((c.proj.root, c.name.lower()), c) if c.proj is self.host.proj else c for c in chars]
        chars += [c for k, c in oficial.items() if k not in have and c.talents_path and c.powerstyle_path]
        self.padrao_ok = len(ok)
        self._chars_all = chars
        return list(chars)

    def _padrao_note(self, origem: str) -> str:
        """Aviso sob o filtro "Padrão": quantos dos 50 personagens do jogo têm os arquivos nesta pasta e quais faltam."""
        if origem != padrao.ORIGEM:
            return ""
        total = self.padrao_ok + len(self.padrao_missing)
        txt = f"{self.padrao_ok} de {total} personagens padrão do jogo têm os arquivos nesta pasta."
        if self.padrao_missing:
            nomes = ", ".join(f"{n} ({why})" for n, why in self.padrao_missing[:8])
            txt += f" Faltam: {nomes}" + (f" e mais {len(self.padrao_missing) - 8}." if len(self.padrao_missing) > 8 else ".")
        return txt

    def set_catalog_root(self, root):
        self.catalog_root = root
        self.settings["catalog_root"] = root
        save_settings(self.settings)
        self.cat_proj = self._load_catalog_proj(root)
        self._chars_all = None
        if self.cat_proj is not None:
            extra = [c for c in self.cat_proj.characters if c.talents_path and c.powerstyle_path and c.skins]
            self.chars = [c for c in self.chars if c.proj is not self.cat_proj] + extra
            self.pp.add_chars(extra)
            if hasattr(self, "ed_pp"):
                self.ed_pp.add_chars(extra)
            self._base_labels()

    def _base_labels(self):
        self.base_cb.set_values([f"{c.display}   ({c.name})" + ("" if c.proj is self.host.proj else f"      [{c.proj.label}]")
                                 for c in self.chars])
        if hasattr(self, "gallery"):
            self.gallery.populate(self.chars)

    def show_catalog(self):
        self.nb.select(self.cat_tab)

    # ================================================================== assistente
    def _build_wizard(self):
        side = tk.Frame(self.wiz, bg=th.mix(th.PANEL, th.BG, .5), width=th.px(210))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        _lbl(side, "ETAPAS", "dim", th.H2, bg=side["bg"]).pack(fill="x", padx=14, pady=(14, 8))
        self.step_lbls = []
        for i, (key, title, icon) in enumerate(STEPS):
            row = tk.Frame(side, bg=side["bg"], cursor="hand2")
            row.pack(fill="x", padx=6, pady=1)
            ic = tk.Label(row, text=th.glyph(icon), font=th.ICON, bg=side["bg"], fg=th.DIM, width=3)
            ic.pack(side="left", pady=6)
            t = tk.Label(row, text=f"{i + 1}. {title}", font=th.UI, bg=side["bg"], fg=th.FG, anchor="w")
            t.pack(side="left", fill="x", expand=True)
            for w in (row, ic, t):
                w.bind("<Button-1>", lambda e, i=i: self.show_step(i))
            self.step_lbls.append((row, ic, t))
        self.side = side

        main = ttk.Frame(self.wiz)
        main.pack(side="left", fill="both", expand=True)
        self.thumbs = ux.HudThumbs(self)     # rostos (HUD) gerados aos poucos e guardados em cache
        self.header = ux.StepHeader(main)
        self.header.pack(fill="x")
        nav = ttk.Frame(main, padding=(12, 8))
        nav.pack(side="bottom", fill="x")
        self.next_btn = th.Button(nav, text="Próximo  ›", style="Accent.TButton", command=lambda: self.show_step(self.step + 1))
        self.next_btn.pack(side="right")
        self.back_btn = th.Button(nav, text="‹  Voltar", command=lambda: self.show_step(self.step - 1))
        self.back_btn.pack(side="right", padx=8)
        self.state_lbl = _lbl(nav, "", "dim", th.UI_S)
        self.state_lbl.pack(side="left", fill="x", expand=True)
        th.hline(main, side="bottom")
        self.body = ttk.Frame(main)
        self.body.pack(fill="both", expand=True)
        self.pages = {}
        for key, *_ in STEPS:
            f = ttk.Frame(self.body, padding=(16, 12))
            self.pages[key] = f
            getattr(self, f"_page_{key}")(f)

    def show_step(self, i: int):
        i = max(0, min(i, len(STEPS) - 1))
        if i > 0 and self.base is None:
            i = 0
            self.state_lbl.configure(text="Escolha primeiro o personagem-base.", fg=th.WARN_SOFT)
        self.step = i
        key = STEPS[i][0]
        for k, f in self.pages.items():
            f.pack_forget()
        self.pages[key].pack(fill="both", expand=True)
        if key == "skins" and getattr(self, "_skin_pending", None) is not None:
            self.after_idle(self._show_skin)
        self._seen = max(getattr(self, "_seen", 0), i)
        for j, (row, ic, t) in enumerate(self.step_lbls):
            cur = j == i
            done = j < i and j < self._seen + 1 and self.base is not None
            t.configure(text=("✓ " if done else "") + f"{j + 1}. {STEPS[j][1]}")
            bg = th.SEL if cur else self.side["bg"]
            for w in (row, ic, t):
                w.configure(bg=bg)
            ic.configure(fg=th.ACCENT if cur else th.DIM)
            t.configure(font=th.UI_B if cur else th.UI, fg=th.SEL_FG if cur else th.FG)
        title, text = knowledge.STEP_TIPS[key]
        self.header.set(i, len(STEPS), STEPS[i][1], STEP_SHORT.get(key, ""), text)
        self.back_btn.state(["disabled"] if i == 0 else ["!disabled"])
        if key == "review":
            self.next_btn.pack_forget()
            self.preview()
        else:
            self.next_btn.pack(side="right")
        self.changed()

    # ---- etapa 1: base ------------------------------------------------------------------------------
    def _page_base(self, f):
        # escolha visual: galeria com o rosto de cada personagem + resumo do escolhido
        self.base_cb = extras.SearchCombo(f, values=[], width=60)   # continua existindo (atalhos e testes); não aparece
        self._base_labels()
        self.base_cb.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self.base_changed), add="+")
        split = ttk.Panedwindow(f, orient="horizontal")
        split.pack(fill="both", expand=True)
        left = tk.Frame(split, bg=th.PANEL)
        right = tk.Frame(split, bg=th.PANEL)
        split.add(left, weight=3)
        split.add(right, weight=2)
        self.gallery = ux.CharGallery(left, self.thumbs, self._gallery_pick, self._origin_of, self._padrao_note)
        self.gallery.pack(fill="both", expand=True, padx=(0, 10))
        rh = tk.Frame(right, bg=th.PANEL)
        rh.pack(fill="x", padx=12)
        _lbl(rh, "PERSONAGEM-BASE", "dim", th.H2).pack(side="left")
        th.Button(rh, text="Ver skins e HUDs", command=lambda: self._show_assets(self.base)).pack(side="right")
        self.base_summary = ux.CharSummary(right, self.thumbs)
        self.base_summary.pack(fill="both", expand=True, pady=(6, 0))
        # o resumo antigo em texto continua montado (escondido): base_changed ainda escreve nele
        self.base_pane = th.DetailPane(f, "people", "", "", bg=th.PANEL)
        self.base_info = extras._text(self.base_pane.body, height=4)
        self.after_idle(lambda: self.gallery.populate(self.chars))

    def _origin_of(self, c) -> str:
        if c.proj is self.host.proj:
            return padrao.ORIGEM if c.name.lower() in padrao.names() else "Seu jogo"
        if getattr(c.proj, "kind", "") == "criado":
            return "Criados"
        return getattr(c.proj, "label", "Outro")

    def _gallery_pick(self, c):
        i = next((k for k, x in enumerate(self.chars) if x is c), -1)
        if i >= 0:
            self.base_cb.current(i)
            self.base_changed()

    def base_changed(self):
        i = self.base_cb.current()
        if i < 0:
            return
        c = self.chars[i]
        self.base = c
        self.base_pane.show(True)
        s = builder.suggest(c, self.host.proj)
        if not self.v["num"].get().strip():
            self.v["num"].set(s["num"])
        for r in list(self.rows):
            r.destroy()
        self.rows = []
        for sl in builder.default_slots(c):
            self.add_slot(sl)
        self.select_skin(0)
        st = builder.base_stats(c)
        for k, var in self.sv.items():
            var.set(st.get(k, var.get()))
        self.fly.set(c.stats.get("moveset1", "").lower() == "moveset_flying")
        self.pp.load(c, powers.default_slots(c))
        for fld in (self.mq, self.port) + tuple(self.loads.values()):
            fld.refresh()
        L = [f"{c.display}  ({c.name})   {('[' + c.proj.label + ']') if c.proj is not self.host.proj else ''}", "",
             f"skins ({len(c.skins)}): " + ", ".join(f"{s} {n}" for s, n in c.skins),
             f"animações: {c.anims or '-'}   powerstyle: {c.powerstyle}   som: {c.sounddir or '-'}",
             f"atributos: body {c.stats.get('body', '?')}  strength {c.stats.get('strength', '?')}  mind {c.stats.get('mind', '?')}"
             f"   autospend {c.stats.get('autospend', '?')}   scale {c.stats.get('scale_factor', '1')}", "", "PODERES QUE VÊM JUNTO:"]
        try:
            for p in c.powers():
                L.append("  " + "   ".join(str(x) for x in p if x))
        except Exception as e:
            L.append(f"  ! não consegui ler os poderes: {e}")
        L += ["", "Depois de criar, troque os poderes com 'Copiar poder' e 'Remover poder' no MUA Studio."]
        extras.show_plan(self.base_info, "\n".join(L))
        try:
            import ops
            rows = [(n or t, k, r) for t, n, k, r in ops.power_talents(c)]
        except Exception:
            rows = []
        self.base_summary.show(c, rows)
        self.gallery.pick(c, notify=False)
        self.state_lbl.configure(text="")
        self.changed()

    # ---- etapa 2: identidade --------------------------------------------------------------------------
    def _page_ident(self, f):
        cols = tk.Frame(f, bg=th.PANEL)
        cols.pack(fill="both", expand=True)
        left = tk.Frame(cols, bg=th.PANEL)
        left.pack(side="left", fill="both", expand=True)
        right = tk.Frame(cols, bg=th.PANEL)
        right.pack(side="left", fill="y", padx=(18, 0))
        self.v = {k: tk.StringVar() for k in ("display", "name", "prefix", "num", "bank")}
        _lbl(left, "Nome no jogo", "strong", th.UI_B).pack(anchor="w")
        _lbl(left, "Como aparece na seleção e na tela de poderes (ex.: Puck).", "dim", th.UI_S).pack(anchor="w")
        ttk.Entry(left, textvariable=self.v["display"], width=36, font=th.UI_B).pack(anchor="w", pady=(4, 0), ipady=3)
        _lbl(left, "Número do personagem (0-255)", "strong", th.UI_B).pack(anchor="w", pady=(18, 0))
        _lbl(left, "É o começo dos números das skins (243 -> 24301, 24302...). Mannequin e loading vêm com ele.",
             "dim", th.UI_S).pack(anchor="w")
        ttk.Entry(left, textvariable=self.v["num"], width=8, font=th.UI_B).pack(anchor="w", pady=(4, 0), ipady=3)
        self.num_info = _lbl(left, "", "dim", th.UI_S, wraplength=th.px(600))
        self.num_info.pack(fill="x", pady=(8, 0))
        # nomes técnicos: preenchidos sozinhos a partir do nome; abrem só se a pessoa quiser mudar
        self._adv_open = tk.BooleanVar(value=False)
        tog = tk.Label(left, text="▸  Nomes de arquivo (preenchidos sozinhos)", font=th.UI_SB, bg=th.PANEL, fg=th.ACCENT,
                       cursor="hand2", anchor="w")
        tog.pack(anchor="w", pady=(20, 4))
        adv = tk.Frame(left, bg=th.PANEL)
        g = ttk.Frame(adv)
        g.pack(fill="x")
        for i, (k, label, hint) in enumerate((
                ("name", "Nome interno:", "Minúsculas, sem espaço. Vira data/talents/<nome>, ps_<nome>, pacotes <nome>_<skin>"),
                ("prefix", "Prefixo dos poderes:", "Sem _ . Os talentos ficam <prefixo>_p1, <prefixo>_p2..."),
                ("bank", "Banco de som:", "Até 6 letras/números; vira <banco>_m.zsm e <banco>_v.zss"))):
            _lbl(g, label).grid(row=i, column=0, sticky="w", pady=3)
            ttk.Entry(g, textvariable=self.v[k], width=24).grid(row=i, column=1, sticky="w", padx=8)
            _lbl(g, hint, "dim", th.UI_S).grid(row=i, column=2, sticky="w")
        self.share = tk.BooleanVar(value=False)
        th.Check(adv, text="Não criar banco de som: usar o banco do personagem-base", variable=self.share,
                 command=self.changed).pack(anchor="w", pady=(8, 0))

        def toggle(e=None):
            self._adv_open.set(not self._adv_open.get())
            if self._adv_open.get():
                adv.pack(fill="x", after=tog)
                tog.configure(text="▾  Nomes de arquivo (preenchidos sozinhos)")
            else:
                adv.pack_forget()
                tog.configure(text="▸  Nomes de arquivo (preenchidos sozinhos)")
        tog.bind("<Button-1>", toggle)
        for k, v in self.v.items():
            v.trace_add("write", lambda *a, k=k: self._ident_auto(k))
        self.idcard = ux.IdentityCard(right, self.thumbs)
        self.idcard.pack(fill="x")
        self._auto_lock = False

    def _update_idcard(self):
        if not hasattr(self, "idcard"):
            return
        num = self.v["num"].get().strip()
        skins = [num + r.suf.get().strip() for r in self.rows] if num else []
        hud = self.rows[0].hud.current() if self.rows else None
        st = None
        if num:
            ok = str(self.num_info.cget("fg")) == str(th.OK)
            st = ("Número livre", "ok") if ok else ("Número já usado - veja ao lado", "warn")
        self.idcard.update_view(self.v["display"].get().strip(), self.v["name"].get().strip(), num, skins, hud, st)

    def _ident_auto(self, key):
        """Nome exibido preenche nome interno/prefixo/banco enquanto o usuário não mexer neles."""
        if self._auto_lock:
            return
        if key == "display":
            slug = re.sub(r"[^a-z0-9]", "", self.v["display"].get().lower()
                          .translate(str.maketrans("áàâãéêíóôõúüç", "aaaaeeiooouuc")))
            self._auto_lock = True
            for k, val in (("name", slug[:20]), ("prefix", slug[:16]), ("bank", slug[:6])):
                if not getattr(self, f"_touched_{k}", False):
                    self.v[k].set(val)
            self._auto_lock = False
        elif key in ("name", "prefix", "bank"):
            setattr(self, f"_touched_{key}", True)
        self.changed()

    def _num_status(self):
        num = self.v["num"].get().strip()
        if not num:
            return self.num_info.configure(text="")
        used = {}
        for c in self.host.proj.characters + list(getattr(self.host, "created", None) and self.host.created.characters or []):
            for s, _ in c.skins:
                if s[:-2] == num:
                    used.setdefault(c.display, []).append(s)
        root = self.host.proj.root
        mq = os.path.isfile(os.path.join(root, "ui", "models", "mannequin", f"{num}01.igb"))
        txt = f"Skins vão ser {num}xx: {num}01, {num}02 ... (os 2 últimos dígitos dá para mudar na etapa Skins).   "
        if used:
            txt += "Número já usado por: " + "; ".join(f"{k} ({', '.join(v)})" for k, v in used.items()) + \
                   ". Pode dividir se as skins não se repetirem, mas o mannequin e o loading também são divididos."
            self.num_info.configure(fg=th.WARN_SOFT)
        else:
            txt += "Número livre neste herostat." + (f" Atenção: já existe ui/models/mannequin/{num}01.igb na pasta do jogo." if mq else "")
            self.num_info.configure(fg=th.OK if not mq else th.WARN_SOFT)
        self.num_info.configure(text=txt + "\nPara mod público, registre o número nas planilhas CCC do MarvelMods.")
        self._update_idcard()

    # ---- etapa 3: skins -----------------------------------------------------------------------------
    def _page_skins(self, f):
        """No estilo da galeria (Skins e HUDs): lista de trajes | o traje escolhido em 3D | o HUD; embaixo, os arquivos
        do traje escolhido. Renomear: botão, duplo clique na lista ou o campo 'nome no menu'."""
        self.cur_skin = 0
        top = tk.Frame(f, bg=th.PANEL)
        top.pack(fill="x", pady=(0, 8))
        _lbl(top, "TRAJES (ATÉ 6)", "dim", th.H2).pack(side="left")
        self.add_btn = th.Button(top, text="+ Adicionar traje", command=lambda: self.add_slot())
        self.add_btn.pack(side="right")
        th.Button(top, text="Remover", command=lambda: self.rows and self.remove_slot(self.rows[self.cur_skin])).pack(
            side="right", padx=6)
        th.Button(top, text="Renomear...", command=self._rename_skin).pack(side="right")
        # arquivos do traje escolhido (os SkinRow ficam aqui; só o escolhido aparece). Empacotado antes da parte de
        # cima, preso embaixo: nunca fica sem espaço
        self.skin_scroll = tk.Frame(f, bg=th.PANEL)
        self.skin_scroll.pack(fill="x", side="bottom")
        self.skin_scroll.inner = self.skin_scroll
        th.hline(f, side="bottom", pady=(10, 8))
        upper = tk.Frame(f, bg=th.PANEL)
        upper.pack(fill="both", expand=True)
        # lista de trajes
        lf = tk.Frame(upper, bg=th.PANEL, width=th.px(300))
        lf.pack(side="left", fill="y")
        lf.pack_propagate(False)
        self.skin_tv = ttk.Treeview(lf, columns=("nome", "skin"), show="headings", selectmode="browse", height=8)
        for c, t, w in (("nome", "Nome no jogo", 180), ("skin", "Skin", 80)):
            self.skin_tv.heading(c, text=t)
            self.skin_tv.column(c, width=th.px(w), stretch=c == "nome")
        _lbl(lf, "Duplo clique renomeia. Sem arquivo, o traje usa a skin e o HUD do personagem-base.", "dim", th.UI_S,
             wraplength=th.px(290)).pack(fill="x", side="bottom", pady=(6, 0))
        self.skin_tv.pack(fill="both", expand=True)
        self.skin_tv.bind("<<TreeviewSelect>>", lambda e: self._skin_selected())
        self.skin_tv.bind("<Double-1>", lambda e: self._rename_skin())
        # traje escolhido em 3D
        self.skin_view_box = tk.Frame(upper, bg=th.BG)
        self.skin_view_box.pack(side="left", fill="both", expand=True, padx=10)
        self.skin_view = None
        self._skin_models: dict = {}
        self.skin_view_msg = _lbl(self.skin_view_box, "Escolha um traje na lista.", "dim", th.UI_S, bg=th.BG)
        self.skin_view_msg.pack(fill="x", padx=8, pady=6)
        # HUD do traje
        hf = tk.Frame(upper, bg=th.PANEL)
        hf.pack(side="left", fill="y")
        _lbl(hf, "HUD (COMO NO CARTÃO)", "dim", th.H2).pack(anchor="w")
        self.skin_hud = tk.Label(hf, bg=th.SURFACE, width=14, height=7, text=th.glyph("people"), font=th.ICON_L, fg=th.FAINT)
        self.skin_hud.pack(anchor="w", pady=(6, 4))
        self.skin_hud_lbl = _lbl(hf, "", "dim", th.UI_S, wraplength=th.px(170))
        self.skin_hud_lbl.pack(anchor="w")
        th.Button(hf, text="Criar HUD de imagem...", command=lambda: self.rows and self.make_hud(self.rows[self.cur_skin])).pack(
            anchor="w", pady=(8, 0))

    def add_slot(self, slot: builder.Slot | None = None):
        if len(self.rows) >= 6:
            return
        if slot is None:
            used = {r.suf.get().strip() for r in self.rows}
            suf = next(f"{i:02d}" for i in range(1, 100) if f"{i:02d}" not in used)
            slot = builder.Slot(suffix=suf, name=f"Skin {len(self.rows) + 1}",
                                base_skin=self.base.skins[0][0] if self.base else "")
        r = SkinRow(self.skin_scroll.inner, self, slot)
        self.rows.append(r)
        self.changed()
        self.select_skin(len(self.rows) - 1)

    def remove_slot(self, row: SkinRow):
        if len(self.rows) <= 1:
            return messagebox.showinfo("Skins", "O personagem precisa de pelo menos uma skin.", parent=self)
        i = self.rows.index(row)
        row.destroy()
        self.rows.remove(row)
        self.changed()
        self.select_skin(max(0, i - 1))

    def _skins_list(self):
        """Lista de trajes (nome e número) igual ao que vai para o jogo."""
        tv = getattr(self, "skin_tv", None)
        if tv is None:
            return
        num = self.v["num"].get().strip() if hasattr(self, "v") else ""
        tv.delete(*tv.get_children())
        for i, r in enumerate(self.rows):
            tv.insert("", "end", iid=str(i), values=(r.name.get() or f"Skin {i + 1}", (num + r.suf.get().strip()) if num else "?"))
        if self.rows:
            i = min(self.cur_skin, len(self.rows) - 1)
            tv.selection_set(str(i))

    def select_skin(self, i: int):
        if not self.rows:
            return
        i = max(0, min(i, len(self.rows) - 1))
        self.cur_skin = i
        for r in self.rows:
            r.pack_forget()
        self.rows[i].pack(fill="x")
        self._skins_list()
        self._show_skin()

    def _skin_selected(self):
        sel = self.skin_tv.selection()
        if sel and int(sel[0]) != self.cur_skin:
            self.select_skin(int(sel[0]))

    def _rename_skin(self):
        if not self.rows:
            return
        from tkinter import simpledialog
        r = self.rows[self.cur_skin]
        new = simpledialog.askstring("Renomear traje", "Nome do traje no menu do jogo:", initialvalue=r.name.get(), parent=self)
        if new is not None and new.strip():
            r.name.set(new.strip()[:48])
            self._skins_list()
            self._show_skin()

    def _owner_body(self):
        c = getattr(self, "ed_owner", None)
        if c is None or not c.skins:
            return None
        p = os.path.join(c.proj.root, "actors", f"{c.skins[0][0]}.igb")
        return p, f"{c.display} (skin {c.skins[0][0]})"

    def current_body(self):
        """(skin .igb, rótulo) do traje escolhido: o corpo das prévias de poder."""
        if not self.rows:
            return None
        r = self.rows[min(self.cur_skin, len(self.rows) - 1)]
        num = self.v["num"].get().strip()
        who = self.v["display"].get().strip() or (self.base.display if self.base else "")
        return r.skin.current(), f"{who} (skin {num + r.suf.get().strip() if num else r.name.get()})"

    def _show_skin(self):
        """Traje escolhido em 3D (o ModelView da galeria, pela CPU) e o HUD grande."""
        if not self.rows or not hasattr(self, "skin_view_box"):
            return
        r = self.rows[self.cur_skin]
        hud = r.hud.current()
        self.skin_hud_lbl.configure(text=os.path.basename(hud) if hud else "sem HUD")
        self.thumbs.request(hud, 150, lambda ph: ph is not None and self.skin_hud.configure(image=ph, width=150, height=150, text=""))
        path = r.skin.current()
        if not self.winfo_viewable() or STEPS[self.step][0] != "skins":
            self._skin_pending = path    # monta o 3D só quando a etapa estiver à vista
            return
        self._skin_pending = None
        try:
            from galeria import core, igb
            from galeria.ui import ModelView
        except Exception as e:  # noqa: BLE001
            return self.skin_view_msg.configure(text=f"Visualizador indisponível: {e}")
        if self.skin_view is None:
            v = ModelView(self.skin_view_box, allow_gpu=False)
            v.parts_scroll.pack_forget()
            v.pack(fill="both", expand=True)
            self.skin_view = v
        if not path or not os.path.isfile(path):
            self.skin_view.set_model(None, "Este traje não tem arquivo de skin.")
            self.skin_view_msg.configure(text="")
            return
        try:
            m = self._skin_models.get(path)
            if m is None:
                m = self._skin_models[path] = igb.load_model(core.read(path))
            self.skin_view.set_model(m)
            v = self.skin_view
            self.skin_view_msg.configure(text=f"{r.name.get() or 'Traje'}  ·  {os.path.basename(path)}")
        except Exception as e:  # noqa: BLE001
            self.skin_view.set_model(None, f"Não consegui abrir a skin: {e}")

    # ---- etapa 4: menu ----------------------------------------------------------------------------------
    def _page_menu(self, f):
        th.section_title(f, "Mannequin, loading e retrato", bg=th.PANEL, pady=(0, 8))

        def base_file(*rel_fmt):
            def get():
                if not self.base:
                    return ""
                on = self.base.skins[0][0][:-2]
                p = os.path.join(self.base.proj.root, *[r.format(n=on) for r in rel_fmt])
                return p if os.path.isfile(p) else ""
            return get

        self.mq = FileField(f, self, "Mannequin:", base_file("ui", "models", "mannequin", "{n}01.igb"), self.changed,
                            extra=(("people", "Criar o mannequin a partir da skin 1 (pose do menu, de frente)...",
                                    self.make_mannequin),))
        self.mq.pack(fill="x", pady=3)
        mrow = tk.Frame(f, bg=th.PANEL)
        mrow.pack(fill="x", padx=(4, 0), pady=(0, 10))
        _lbl(mrow, "Boneco do menu da S.H.I.E.L.D. Vai para ui/models/mannequin/<número>01.igb (o nome precisa ser esse).",
             "dim", th.UI_S).pack(side="left")
        th.Button(mrow, text="Criar da skin 1", command=self.make_mannequin).pack(side="right")
        self.loads = {}
        for k in ("01", "02", "03"):
            fld = FileField(f, self, f"Loading {k}:", base_file("textures", "loading", "{n}" + k + ".igb"), self.changed)
            fld.pack(fill="x", pady=3)
            self.loads[k] = fld
        _lbl(f, "Telas de carregamento: textures/loading/<número>01..03.igb. Vazio = as do personagem-base, se ele tiver.",
             "dim", th.UI_S).pack(fill="x", padx=(4, 0), pady=(0, 10))
        self.port = FileField(f, self, "Retrato de conversa:", base_file("ui", "hud", "characters", "{n}01.igb"), self.changed)
        self.port.pack(fill="x", pady=3)
        _lbl(f, "Retrato usado nas conversas: ui/hud/characters/<número>01.igb.", "dim", th.UI_S).pack(fill="x", padx=(4, 0))

    def _gen_dir(self) -> str:
        d = os.path.join(HERE, "gerados")
        os.makedirs(d, exist_ok=True)
        return d

    def make_hud(self, row: "SkinRow"):
        """HUD a partir de uma imagem: a imagem vai por cima de um HUD existente (o desta skin, senão o do personagem-base)."""
        img_path = filedialog.askopenfilename(parent=self, title="Imagem do HUD (o rosto aparece no círculo)",
                                              filetypes=[("Imagem", "*.png;*.jpg;*.jpeg")], initialdir=self.last_dir or None)
        if not img_path:
            return
        tpl = row.hud.current()
        if not tpl or not os.path.isfile(tpl):
            return messagebox.showwarning("Criar HUD", "Para criar o HUD é preciso um HUD .igb como molde (o do personagem-base "
                                          "ou um escolhido no campo). Escolha o personagem-base antes.", parent=self)
        skin = (self.v["num"].get().strip() + row.suf.get().strip()) or "hud"
        try:
            from PIL import Image
            from galeria import core, igb
            with Image.open(img_path) as im:
                im.load()
                out = core.prepare_hud(im.copy(), skin, core.read(tpl))
            try:
                out = igb.rename_hud(out, skin)
            except Exception:
                pass
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Criar HUD", f"Não consegui criar o HUD: {e}", parent=self)
        dst = os.path.join(self._gen_dir(), f"hud_head_{skin}.igb")
        with open(dst, "wb") as fh:
            fh.write(out)
        self.last_dir = os.path.dirname(img_path)
        row.hud.var.set(dst)
        self.state_lbl.configure(text=f"HUD da skin {skin} criado a partir de {os.path.basename(img_path)}. Use a lupa para ver.",
                                 fg=th.OK)

    def make_mannequin(self):
        """Abre a tela 'Criar mannequin' da galeria com o traje escolhido na etapa Skins e a comparação já ligada ao
        mannequin do Capitão América (tamanho de referência). 'Salvar mannequin' grava na pasta do criador e o arquivo
        entra neste campo; o personagem leva ele quando for criado."""
        if self.base is None or not self.rows:
            return messagebox.showinfo("Criar mannequin", "Escolha o personagem-base e as skins antes.", parent=self)
        body = self.current_body()
        skin_file = body[0] if body else ""
        if not skin_file or not os.path.isfile(skin_file):
            skin_file = self.rows[0].skin.current()
        if not skin_file or not os.path.isfile(skin_file):
            return messagebox.showwarning("Criar mannequin", "O traje escolhido não tem arquivo de skin.", parent=self)
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            from galeria.mannequin_ui import MannequinMaker
            mk = MannequinMaker(self.host, skin_path=skin_file)
        except Exception as e:  # noqa: BLE001
            self.configure(cursor="")
            return messagebox.showerror("Criar mannequin", f"Não consegui abrir a tela de mannequin: {e}", parent=self)
        self.configure(cursor="")
        num = self.v["num"].get().strip() or "novo"
        mk.dest = os.path.join(self._gen_dir(), f"{num}01.igb")
        try:
            mk._show_dest()
            mk.dest_lbl.configure(text=f"Vai gravar em: {mk.dest}  (o criador copia para ui/models/mannequin/{num}01.igb ao criar)")
        except Exception:  # noqa: BLE001
            pass
        cap = self._cap_mannequin()
        if cap:
            try:
                items = getattr(mk, "_cmp_items", [None])
                hit = next((i for i, it in enumerate(items) if it and os.path.normcase(it[1]) == os.path.normcase(cap)), None)
                if hit is None:
                    items.append(("Captain America", cap))
                    mk.cmp_cb.configure(values=list(mk.cmp_cb.cget("values")) + [f"Captain America  ({os.path.basename(cap)}, jogo base)"])
                    hit = len(items) - 1
                mk.cmp_cb.current(hit)
                mk._set_compare(*items[hit])
            except Exception:  # noqa: BLE001
                pass
        orig = mk.save

        def save_and_use():
            orig()
            if mk.dest and os.path.isfile(mk.dest):
                self.mq.var.set(mk.dest)
                self.state_lbl.configure(text=f"Mannequin pronto: {os.path.basename(mk.dest)} (vai junto ao criar o personagem).",
                                         fg=th.OK)
                self.changed()
        mk.save = save_and_use
        for w in mk.win.winfo_children():   # o botão 'Salvar mannequin' já guardou o método antigo: reaponta
            self._rebind_save(w, orig, save_and_use)

    def _rebind_save(self, w, old, new):
        try:
            if str(w.cget("text")) == "Salvar mannequin":
                w.configure(command=new)
                return
        except Exception:  # noqa: BLE001
            pass
        for c in w.winfo_children():
            self._rebind_save(c, old, new)

    def _cap_mannequin(self) -> str:
        """Mannequin do Capitão América (jogo base do catálogo de preferência; senão o do seu jogo)."""
        try:
            from galeria import core
        except Exception:  # noqa: BLE001
            return ""
        cands = [c for c in self._all_chars() if c.name.lower() in ("captainamerica", "captain_america", "captam")
                 or (c.display or "").lower() == "captain america"]
        cp = os.path.normcase(self.cat_proj.root) if self.cat_proj is not None else ""
        cands.sort(key=lambda c: os.path.normcase(c.proj.root) != cp)
        for c in cands:
            try:
                p = core.mannequin_path(c.proj, c.stats)
                if p and os.path.isfile(p):
                    return p
            except Exception:  # noqa: BLE001
                continue
        for root in (self.catalog_root, getattr(self.cat_proj, "root", None)):
            if root:
                p = os.path.join(root, "ui", "models", "mannequin", "0101.igb")
                if os.path.isfile(p):
                    return p
        return ""

    # ---- etapa 5: atributos -------------------------------------------------------------------------------
    def _page_stats(self, f):
        th.section_title(f, "Atributos do herostat", bg=th.PANEL, pady=(0, 8))
        g = ttk.Frame(f)
        g.pack(fill="x")
        self.sv = {k: tk.StringVar(value=d) for k, d in (("body", "7"), ("strength", "7"), ("mind", "8"), ("autospend", "bruiser_light"),
                                                           ("scale_factor", "1"), ("team", "hero"), ("menulocation", "0"))}
        r = 0
        for k, label in (("body", "Body (vida):"), ("strength", "Strength (força):"), ("mind", "Mind (energia):")):
            _lbl(g, label).grid(row=r, column=0, sticky="w", pady=4)
            ttk.Spinbox(g, from_=1, to=20, textvariable=self.sv[k], width=6).grid(row=r, column=1, sticky="w", padx=8)
            r += 1
        self.total_lbl = _lbl(g, "", "dim", th.UI_S)
        self.total_lbl.grid(row=0, column=2, rowspan=3, sticky="w", padx=12)
        _lbl(g, "Autospend:").grid(row=r, column=0, sticky="w", pady=4)
        ttk.Combobox(g, textvariable=self.sv["autospend"], width=18, state="readonly",
                     values=("bruiser", "bruiser_light", "support", "support_heavy")).grid(row=r, column=1, sticky="w", padx=8)
        _lbl(g, "como os pontos são gastos sozinhos ao subir de nível", "dim", th.UI_S).grid(row=r, column=2, sticky="w", padx=12)
        r += 1
        _lbl(g, "Tamanho (scale_factor):").grid(row=r, column=0, sticky="w", pady=4)
        ttk.Entry(g, textvariable=self.sv["scale_factor"], width=8).grid(row=r, column=1, sticky="w", padx=8)
        _lbl(g, "1 = normal; Puck 0.8, Juggernaut 1.5", "dim", th.UI_S).grid(row=r, column=2, sticky="w", padx=12)
        r += 1
        _lbl(g, "Time:").grid(row=r, column=0, sticky="w", pady=4)
        ttk.Combobox(g, textvariable=self.sv["team"], width=18, state="readonly", values=("hero", "enemy")).grid(row=r, column=1, sticky="w", padx=8)
        r += 1
        _lbl(g, "Menulocation:").grid(row=r, column=0, sticky="w", pady=4)
        ttk.Entry(g, textvariable=self.sv["menulocation"], width=8).grid(row=r, column=1, sticky="w", padx=8)
        _lbl(g, "posição na seleção; 0 = escolher depois no editor de herostat (1-25, ou 40-50 com o 36 Roster Hack)",
             "dim", th.UI_S).grid(row=r, column=2, sticky="w", padx=12)
        self.fly = tk.BooleanVar(value=False)
        th.Check(f, text="Voa (moveset1 = moveset_flying)", variable=self.fly, command=self.changed).pack(anchor="w", pady=(12, 0))
        for v in self.sv.values():
            v.trace_add("write", lambda *a: self.changed())

    # ---- etapa 6: revisão --------------------------------------------------------------------------------
    def _page_powers(self, f):
        self.pp = PowersPanel(f, self._all_chars(), on_change=self.changed, main_proj=self.host.proj,
                              on_catalog=self.show_catalog, host=self.host, checked=True)
        self.pp.body_fn = self.current_body   # prévia no corpo do traje escolhido na etapa Skins
        self.pp.pack(fill="both", expand=True)

    def _page_review(self, f):
        top = ttk.Frame(f)
        top.pack(fill="x")
        self.over = tk.BooleanVar(value=False)
        th.Check(top, text="Permitir sobrescrever arquivos que já existem (vão para os backups)", variable=self.over,
                 command=self.preview).pack(side="left")
        self.create_btn = th.Button(top, text="Criar personagem", style="Accent.TButton", command=self.create)
        self.create_btn.pack(side="right")
        self.review = ux.ReviewSummary(f, self.thumbs)
        self.review.pack(fill="x", pady=(10, 0))
        self._det_open = False
        self.det_tog = tk.Label(f, text="▸  Ver todos os detalhes (lista de arquivos e pontos para conferir)", font=th.UI_SB,
                                bg=th.PANEL, fg=th.ACCENT, cursor="hand2", anchor="w")
        self.det_tog.pack(fill="x", pady=(12, 4))
        self.det_tog.bind("<Button-1>", lambda e: self._toggle_details())
        self.out = extras._text(f)
        # o motivo de não poder criar aparece no cartão do resumo (com o botão que resolve), não ao lado do botão
        self.next_box = ttk.Frame(f)
        self.next_box.pack(fill="x", pady=(8, 0))

    # ---- montagem das escolhas e prévia ---------------------------------------------------------------
    def choices(self) -> builder.Choices:
        v = {k: x.get().strip() for k, x in self.v.items()}
        ch = builder.Choices(base=self.base, display=v["display"], name=v["name"], prefix=v["prefix"], num=v["num"],
                             bank=v["bank"], share_bank=self.share.get(), overwrite=self.over.get() if hasattr(self, "over") else False)
        ch.slots = [r.read() for r in self.rows]
        ch.mannequin = self.mq.path()
        ch.loading = {k: fld.path() for k, fld in self.loads.items() if fld.path()}
        ch.portrait = self.port.path()
        ch.stats = {k: x.get() for k, x in self.sv.items()}
        ch.flying = self.fly.get()
        return ch

    def changed(self):
        if not hasattr(self, "fly"):  # ainda montando as páginas
            return
        num = self.v["num"].get().strip()
        for r in self.rows:
            r.refresh(num)
        self._skins_list()
        self.add_btn.state(["disabled"] if len(self.rows) >= 6 else ["!disabled"])
        self._num_status()
        try:
            tot = sum(int(self.sv[k].get() or 0) for k in ("body", "strength", "mind"))
            ok = 22 <= tot <= 24
            self.total_lbl.configure(text=f"soma = {tot}  " + ("(ok: 22-24 é o normal)" if ok else "(o normal é 22-24)"),
                                     fg=th.OK if ok else th.WARN_SOFT)
        except ValueError:
            self.total_lbl.configure(text="use números inteiros", fg=th.ERR_SOFT)
        if STEPS[self.step][0] == "review":  # o plano completo só é montado na Revisão (com espera)
            if self._job:
                self.after_cancel(self._job)
            self._job = self.after(400, self.preview)
            return
        self._quick_check()

    def _quick_check(self):
        """Resumo na barra de baixo."""
        if not self.base:
            return
        missing = [lbl for k, lbl in (("display", "nome exibido"), ("name", "nome interno"), ("prefix", "prefixo"),
                                      ("num", "número"), ("bank", "banco de som")) if not self.v[k].get().strip()
                   and not (k == "bank" and self.share.get())]
        if missing:
            self.state_lbl.configure(text="Falta preencher: " + ", ".join(missing), fg=th.WARN_SOFT)
        else:
            self.state_lbl.configure(text=f"{self.v['display'].get()} ({self.v['name'].get()}) - número {self.v['num'].get()}, "
                                          f"{len(self.rows)} skin(s), base {self.base.display}", fg=th.DIM)

    def preview(self):
        self.plan = None
        self.create_btn.state(["disabled"])
        for w in self.next_box.winfo_children():
            w.destroy()
        try:
            self.plan = builder.build(self.choices(), self.host.proj, self.host.created.store_dir)
        except Exception as e:
            return extras.show_plan(self.out, f"NÃO foi possível montar o plano: {e}")
        extras.show_plan(self.out, self.plan.describe() + "\n\nPODERES (montados depois de criar os arquivos):\n"
                         + "\n".join(powers.describe(self.pp.slots, self.base)))
        self._fill_review()
        if not self.plan.errors:
            self.create_btn.state(["!disabled"])
            self.state_lbl.configure(text="Pronto para criar.", fg=th.OK)
        else:
            self.state_lbl.configure(text="Ainda não dá para criar: veja o que falta no topo da revisão.", fg=th.ERR_SOFT)

    def _toggle_details(self):
        self._det_open = not self._det_open
        if self._det_open:
            self.out.pack(fill="both", expand=True, after=self.det_tog)
            self.det_tog.configure(text="▾  Esconder os detalhes")
        else:
            self.out.pack_forget()
            self.det_tog.configure(text="▸  Ver todos os detalhes (lista de arquivos e pontos para conferir)")

    def _fill_review(self):
        """Resumo da revisão: dá para criar? o que falta (com o botão que resolve)? e os números do personagem."""
        plan = self.plan
        if plan is None or not hasattr(self, "review"):
            return
        ch = self.choices()
        problems = []
        for e in plan.errors:
            acts = []
            if "já existem" in e:
                acts.append(("Sobrescrever", lambda: (self.over.set(True), self.preview())))
                acts.append(("Trocar o número", lambda: self.show_step(1)))
                m = re.match(r"\s*(\d+)", e)
                e = (f"{m.group(1) if m else 'Alguns'} arquivo(s) deste personagem já existem no jogo (outro personagem "
                     "pode estar usando o mesmo número). Troque o número ou permita sobrescrever (os atuais vão para os backups).")
            elif "número" in e.lower():
                acts.append(("Ir para Identidade", lambda: self.show_step(1)))
            elif "nome" in e.lower() or "prefixo" in e.lower() or "banco" in e.lower():
                acts.append(("Ir para Identidade", lambda: self.show_step(1)))
            elif "skin" in e.lower():
                acts.append(("Ir para Skins", lambda: self.show_step(2)))
            problems.append((e, acts))
        nskins = len(ch.slots)
        num = ch.num.strip()
        skins = [num + sl.suffix for sl in ch.slots]
        n_files = len(plan.clone.trees) + len(plan.clone.copies) + len(plan.clone.animsets) + len(plan.clone.banks) + len(plan.patches)
        who = {"display": ch.display or "(sem nome)", "hud": self.rows[0].hud.current() if self.rows else None,
               "line": f"{ch.name or '-'}  ·  número {num or '?'}  ·  skins {skins[0] if skins else '?'}"
                       + (f"–{skins[-1]}" if len(skins) > 1 else "") + f"  ·  base: {self.base.display if self.base else '-'}"}
        counts = [(str(nskins), "skin(s)"), (str(len(self.pp.slots)), "poder(es)"), (str(n_files), "arquivos"),
                  ("sim" if ch.share_bank else "novo", "banco de som")]
        self.review.show(not plan.errors, problems, list(plan.warnings), who, counts)

    def create(self):
        plan = self.plan
        if not plan or plan.errors:
            return
        cp = plan.clone
        if cp.clash:
            if hasattr(self.host, "editors"):
                bad = extras.dirty_tabs(self.host, [os.path.join(cp.proj.root, *c.split("/")) for c in cp.clash])
                if bad:
                    return messagebox.showwarning("Salve antes", "Arquivos que seriam sobrescritos estão abertos com alterações "
                                                  "não salvas:\n\n" + "\n".join(os.path.basename(t.path) for t in bad), parent=self)
            shown = "\n".join(cp.clash[:14]) + (f"\n... e mais {len(cp.clash) - 14}" if len(cp.clash) > 14 else "")
            if not messagebox.askyesno("Confirmar sobrescrita", f"{len(cp.clash)} arquivo(s) serão SOBRESCRITOS:\n\n{shown}\n\n"
                                       "Os atuais vão para a pasta de backups. Confirmar?", icon="warning", default="no", parent=self):
                return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            written = builder.apply(plan, getattr(self.host, "anim_tools", None))
            if hasattr(self.host, "editors"):
                extras.reload_tabs(self.host, written)
        except Exception as e:
            self.configure(cursor="")
            import crashlog
            crashlog.log_exception("Criador: criar personagem", e)
            return messagebox.showerror("Criar personagem", str(e), parent=self)
        name = cp.stats.get("name")
        self.host.created.reload_characters()
        pw_warn = self._apply_powers(name, cp, written)
        self.configure(cursor="")
        if hasattr(self.host, "_after_projects_changed"):
            self.host._after_projects_changed("created")
        if hasattr(self.host, "status"):
            self.host.status(f"Personagem criado: {name} ({len(written)} arquivos). Está na aba Criados.")
        extras.show_plan(self.out, f"CRIADO: {name}   ({len(written)} arquivos novos)\n\n" + plan.describe()
                         + ("\n\nPODERES - PONTOS PARA CONFERIR:\n" + "\n".join(f"  * {w}" for w in pw_warn) if pw_warn else "")
                         + "\n\nPRÓXIMOS PASSOS:\n" + "\n".join(f"  {i}. {s}" for i, s in enumerate(knowledge.NEXT_STEPS, 1)))
        self.plan = None
        self.create_btn.state(["disabled"])
        self.state_lbl.configure(text=f"{name} criado. Ele está na aba Criados do MUA Studio.", fg=th.OK)
        self._next_buttons(name)

    def _created(self, name: str):
        return next((c for c in self.host.created.characters if c.name.lower() == name.lower()), None)

    def _apply_powers(self, name: str, cp, written: list) -> list[str]:
        """Monta os poderes escolhidos no personagem recém-criado. Os poderes 'mantidos' do base viram os do clone."""
        new = self._created(name)
        if new is None or self.base is None:
            return ["o personagem criado não foi encontrado para montar os poderes"]
        base_pw, new_pw = self.base.powers(), new.powers()
        slots = []
        for s in self.pp.slots:
            s2 = powers.PowerSlot(**{k: getattr(s, k) for k in s.__dataclass_fields__})
            if s.src is self.base and 0 <= s.orig < len(base_pw) and s.talent == base_pw[s.orig][0] and s.orig < len(new_pw):
                s2.src, s2.talent = new, new_pw[s.orig][0]
            slots.append(s2)
        try:
            res = {}
            w, warns = powers.apply(new, slots, getattr(self.host, "anim_tools", None), True, result=res)
        except Exception as e:
            import crashlog
            crashlog.log_exception("Criador: montar poderes", e)
            return [f"poderes não montados: {e} (o personagem foi criado com os poderes do base)"]
        warns += self._sync_snippet(new, res)
        written += w
        self._add_to_manifest(cp.snippet_path, cp.proj, w)
        if hasattr(self.host, "editors"):
            extras.reload_tabs(self.host, w)
        return warns

    def _sync_snippet(self, ch, res) -> list[str]:
        """Acerta os talentos iniciais no herostat guardado do personagem criado (criados/<nome>.txt)."""
        snip = getattr(ch.proj, "snippets", {}).get(ch.name.lower())
        if not snip or not res:
            if res and res.get("removed") and getattr(ch.proj, "kind", "") != "criado":
                return []  # personagem do jogo: remove_power_plan já tira do herostat do jogo
            return []
        stats = pj.read_herostat_snippet(snip)
        st = next((x for x in stats if (x.get("name") or "").lower() == ch.name.lower()), None)
        if st is None:
            return ["não achei o herostat guardado para acertar os talentos iniciais"]
        notes = powers.sync_stats(st, res.get("removed", []), res.get("first", ""))
        if notes:
            import xmlb
            xmlb.write_text_file(snip, xmlb.format_text(st).replace("XMLB stats {", "   stats {", 1))
            ch.proj.reload_characters()
        return notes

    @staticmethod
    def _add_to_manifest(snippet_path, proj, paths):
        """Arquivos novos dos poderes entram na lista do personagem criado (para 'Excluir' desfazer tudo)."""
        man = os.path.splitext(snippet_path)[0] + ".arquivos.json"
        try:
            with open(man, encoding="utf-8") as f:
                rels = set(json.load(f))
        except Exception:
            return
        for p in paths:
            if proj.owns(p):
                rels.add(proj.rel(p))
                if os.path.isfile(p + ".txt"):
                    rels.add(proj.rel(p) + ".txt")
        with open(man, "w", encoding="utf-8") as f:
            json.dump(sorted(rels), f, indent=1)

    # ================================================================== editar poderes de quem já existe
    def _build_edit(self):
        f = ttk.Frame(self.edit_tab, padding=(16, 12))
        f.pack(fill="both", expand=True)
        row = ttk.Frame(f)
        row.pack(fill="x")
        _lbl(row, "Personagem:").pack(side="left")
        self.ed_owner = None
        self.ed_chars = sorted(self.chars, key=lambda c: (getattr(c.proj, "kind", "") != "criado", c.display.lower()))
        self.ed_cb = extras.SearchCombo(row, values=[f"{c.display}   ({c.name})" + ("   [Criados]" if getattr(c.proj, "kind", "") == "criado" else "")
                                                     for c in self.ed_chars], width=50)
        self.ed_cb.pack(side="left", padx=8)
        self.ed_cb.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self._ed_pick), add="+")
        self.ed_apply = th.Button(row, text="Aplicar nos arquivos", style="Accent.TButton", command=self._ed_apply)
        self.ed_apply.pack(side="right")
        th.Button(row, text="Descartar mudanças", command=self._ed_pick).pack(side="right", padx=8)
        _lbl(f, "Monte a lista de poderes: mantenha, troque pela técnica de outro personagem, renomeie e ajuste. "
                "Nada é gravado até 'Aplicar'; os arquivos atuais vão para os backups.", "dim", th.UI_S).pack(fill="x", pady=(8, 8))
        self.ed_out = extras._text(f, height=4)
        self.ed_out.pack(side="bottom", fill="x", pady=(8, 0))
        self.ed_pp = PowersPanel(f, self._all_chars(), on_change=self._ed_changed, main_proj=self.host.proj,
                                 on_catalog=self.show_catalog, host=self.host, checked=True)
        self.ed_pp.body_fn = self._owner_body   # prévia no corpo do personagem que está sendo editado
        self.ed_pp.pack(fill="both", expand=True)
        self.ed_apply.state(["disabled"])

    def _ed_pick(self):
        i = self.ed_cb.current()
        if i < 0:
            return
        c = self.ed_chars[i]
        self.ed_owner = c
        self.ed_pp.load(c, powers.default_slots(c))
        self.ed_apply.state(["!disabled"])
        extras.show_plan(self.ed_out, f"{c.display}: {len(self.ed_pp.slots)} poder(es). Faça as mudanças e clique em Aplicar.")

    def _ed_changed(self):
        c = self.ed_owner
        if c is not None:
            extras.show_plan(self.ed_out, "MUDANÇAS PENDENTES:\n" + "\n".join(powers.describe(self.ed_pp.slots, c)))

    def _ed_apply(self):
        c = self.ed_owner
        if c is None:
            return
        if getattr(c.proj, "kind", "") != "criado" and not messagebox.askyesno(
                "Editar poderes", f"{c.display} não é um personagem criado aqui: os arquivos dele no jogo serão alterados "
                                  "(com backup). Continuar?", parent=self):
            return
        if hasattr(self.host, "editors"):
            bad = extras.dirty_tabs(self.host, [p for p in (c.talents_path, c.powerstyle_path) if p])
            if bad:
                return messagebox.showwarning("Salve antes", "Arquivos deste personagem estão abertos com alterações não salvas:\n\n"
                                              + "\n".join(os.path.basename(t.path) for t in bad), parent=self)
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            res = {}
            w, warns = powers.apply(c, self.ed_pp.slots, getattr(self.host, "anim_tools", None), True, result=res)
            warns += self._sync_snippet(c, res)
        except Exception as e:
            self.configure(cursor="")
            import crashlog
            crashlog.log_exception("Criador: editar poderes", e)
            return messagebox.showerror("Editar poderes", str(e), parent=self)
        self.configure(cursor="")
        snip = getattr(c.proj, "snippets", {}).get(c.name.lower())
        if snip:
            self._add_to_manifest(snip, c.proj, w)
        if hasattr(self.host, "editors"):
            extras.reload_tabs(self.host, w)
        if hasattr(self.host, "status"):
            self.host.status(f"Poderes de {c.display} gravados ({len(set(w))} arquivos)")
        self.ed_pp.load(c, powers.default_slots(c))
        extras.show_plan(self.ed_out, f"GRAVADO: {len(set(w))} arquivo(s) de {c.display}." +
                         ("\n\nPONTOS PARA CONFERIR:\n" + "\n".join(f"  * {x}" for x in warns) if warns else ""))

    def _next_buttons(self, name: str):
        h = self.host
        new = next((c for c in h.created.characters if c.name.lower() == name.lower()), None)
        acts = [("Pôr no herostat do jogo", "open_herostat", ()), ("Copiar poderes", "copy_power", ()),
                ("Mixer de animações", "anim_mixer", ()), ("Editor de áudio", "audio_editor", ()),
                ("Ficha do personagem", "open_sheet", (new,)), ("Ver no Insight", None, ())]
        flow = th.Flow(self.next_box)
        flow.pack(fill="x")
        for label, meth, args in acts:
            if meth is None:
                cmd = lambda: self._show_assets(new)  # noqa: E731
            elif hasattr(h, meth):
                cmd = (lambda m=getattr(h, meth), a=args: m(*a))
            else:
                continue
            flow.add(th.Button(flow, text=label, command=cmd))

    # ================================================================== visualizador
    def _build_viewer(self):
        f = ttk.Frame(self.view_tab, padding=(16, 12))
        f.pack(fill="both", expand=True)
        row = ttk.Frame(f)
        row.pack(fill="x")
        _lbl(row, "Insight:").pack(side="left")
        self.ins_var = tk.StringVar(value=self.viewer.exe)
        ttk.Entry(row, textvariable=self.ins_var, width=60).pack(side="left", padx=8)
        th.Button(row, text="Escolher insight.exe...", command=self.pick_insight).pack(side="left")
        self.ins_lbl = _lbl(row, "", "dim", th.UI_S)
        self.ins_lbl.pack(side="left", padx=10)

        row = ttk.Frame(f)
        row.pack(fill="x", pady=(12, 6))
        _lbl(row, "Personagem:").pack(side="left")
        all_chars = self.host.all_characters()
        self.vchars = [c for c in all_chars if c.skins]
        self.vchar_cb = extras.SearchCombo(row, values=[f"{c.display}   ({c.name})" + ("" if c.proj is self.host.proj else f"   [{c.proj.label}]")
                                                         for c in self.vchars], width=50)
        self.vchar_cb.pack(side="left", padx=8)
        self.vchar_cb.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self._vchar_picked), add="+")
        th.Button(row, text="Abrir outro .igb...", command=self.view_other).pack(side="left", padx=4)
        th.Button(row, text="Fechar janelas do Insight", command=self.viewer.close_all).pack(side="right")

        cols = ("arquivo", "versao", "caminho")
        self.vtree = ttk.Treeview(f, columns=cols, show="tree headings", height=16)
        self.vtree.heading("#0", text="O quê")
        self.vtree.heading("arquivo", text="Arquivo")
        self.vtree.heading("versao", text="IGB")
        self.vtree.heading("caminho", text="Pasta")
        self.vtree.column("#0", width=th.px(200))
        self.vtree.column("arquivo", width=th.px(170))
        self.vtree.column("versao", width=th.px(60), anchor="center")
        self.vtree.column("caminho", width=th.px(520))
        self.vtree.pack(fill="both", expand=True)
        self.vtree.bind("<Double-1>", lambda e: self._open_selected())
        self.vtree.bind("<Return>", lambda e: self._open_selected())
        th.tree_tooltips(self.vtree)
        self.vpaths: dict[str, str] = {}
        b = ttk.Frame(f)
        b.pack(fill="x", pady=(8, 0))
        th.Button(b, text="Abrir no Insight", style="Accent.TButton", command=self._open_selected).pack(side="left")
        self.vstatus = _lbl(b, "Duplo clique numa linha abre o modelo no Insight. Ele só mostra o modelo (não carrega "
                               "animações nem dados do jogo). Coluna IGB: arquivos v4 (mannequins, alguns HUDs) costumam abrir; "
                               "v8 (a maioria das skins) o Insight antigo não abre - é só ignorar.", "dim", th.UI_S, wraplength=th.px(800))
        self.vstatus.pack(side="left", padx=12, fill="x", expand=True)
        self._insight_state()

    def _insight_state(self):
        self.ins_lbl.configure(text="encontrado" if self.viewer.available else "não encontrado",
                               fg=th.OK if self.viewer.available else th.ERR_SOFT)

    def pick_insight(self):
        p = filedialog.askopenfilename(parent=self, title="insight.exe do Alchemy", filetypes=[("insight.exe", "*.exe")],
                                       initialdir=os.path.dirname(self.viewer.exe or viewer.DEFAULT_INSIGHT))
        if p:
            self.viewer.exe = os.path.normpath(p)
            self.ins_var.set(self.viewer.exe)
            self.settings["insight"] = self.viewer.exe
            save_settings(self.settings)
            self._insight_state()

    def _vchar_picked(self):
        i = self.vchar_cb.current()
        if i >= 0:
            self.view_char(self.vchars[i])

    def view_char(self, c):
        if c is None:
            return
        for i, x in enumerate(self.vchars):
            if x is c or (x.name.lower() == c.name.lower() and x.proj is c.proj):
                self.vchar_cb.current(i)
                break
        num = c.skins[0][0][:-2] if c.skins else ""
        assets = viewer.character_assets(c.proj.root, num, [s for s, _ in c.skins], c.name.lower())
        self._fill_tree(f"{c.display}", assets)

    def _fill_tree(self, title, assets):
        self.vtree.delete(*self.vtree.get_children())
        self.vpaths = {}
        root = self.vtree.insert("", "end", text=title, open=True)
        for label, p in assets:
            v = viewer.igb_version(p)
            iid = self.vtree.insert(root, "end", text=label, values=(os.path.basename(p), f"v{v}" if v else "?", os.path.dirname(p)))
            self.vpaths[iid] = p
        if not assets:
            self.vtree.insert(root, "end", text="(nenhum .igb encontrado na pasta deste personagem)")

    def view_other(self):
        p = filedialog.askopenfilename(parent=self, filetypes=IGB_TYPES, initialdir=self.last_dir or th.default_dir("skins"))
        if p:
            self.last_dir = os.path.dirname(p)
            self.view_file(os.path.normpath(p))

    def _open_selected(self):
        sel = self.vtree.selection()
        if sel and sel[0] in self.vpaths:
            self.view_file(self.vpaths[sel[0]])

    def _show_assets(self, c):
        self.nb.select(self.view_tab)   # monta a aba se ainda não existe
        self._ensure_tab("view")
        self.view_char(c)

    def view_3d(self, path: str):
        """Visualizador 3D embutido (galeria, sem o Insight); se ele faltar, usa o Insight."""
        if not path:
            return messagebox.showinfo("Visualizar", "Nenhum arquivo para ver aqui (escolha um ou um personagem-base que tenha).",
                                       parent=self)
        try:
            import galeria
            galeria.view_igb(self.host, path)
        except Exception:
            self.view_file(path)

    def view_file(self, path: str, origin=None):
        self._ensure_tab("view")
        if not path:
            return messagebox.showinfo("Visualizar", "Nenhum arquivo para ver aqui (escolha um ou um personagem-base que tenha).", parent=self)
        if not self.viewer.available:
            self.nb.select(self.view_tab)
            return messagebox.showwarning("Visualizar", "Não achei o insight.exe do Alchemy. Escolha onde ele está na aba Visualizar.",
                                          parent=self)
        try:
            p = self.viewer.open(path)
        except Exception as e:
            return self._vmsg(f"Não deu para abrir {os.path.basename(path)}: {e}", "err")
        self._vmsg(f"Abrindo {os.path.basename(path)} no Insight...", "dim")
        self._poll(p, os.path.basename(path), 0)

    def _poll(self, p, name, n):
        st = viewer.Viewer.status(p)
        if st == "esperando" and n < 16:
            return self.after(500, lambda: self._poll(p, name, n + 1))
        if st == "ok":
            self._vmsg(f"{name}: aberto no Insight (girar: arrastar com o botão esquerdo; zoom: botão direito).", "ok")
        elif st == "vazio":
            self._vmsg(f"{name}: o Insight abriu mas não conseguiu carregar este arquivo (comum em skins/HUD em formato "
                       "mais novo). Pode ignorar: não quer dizer que o arquivo esteja com problema.", "warn")
        elif st == "fechou":
            self._vmsg(f"{name}: o Insight fechou ao abrir este arquivo (formato não suportado por ele). Ignorado.", "warn")
        else:
            self._vmsg(f"{name}: enviado ao Insight.", "dim")

    def _vmsg(self, text, kind):
        fg = {"ok": th.OK, "warn": th.WARN_SOFT, "err": th.ERR_SOFT, "dim": th.DIM}[kind]
        self.vstatus.configure(text=text, fg=fg)
        if self.nb.select() != str(self.view_tab):
            self.state_lbl.configure(text=text[:160], fg=fg)

    # ================================================================== FAQ
    def _build_faq(self):
        f = ttk.Frame(self.faq_tab, padding=(16, 12))
        f.pack(fill="both", expand=True)
        top = ttk.Frame(f)
        top.pack(fill="x")
        self.faq_q = tk.StringVar()
        se = th.SearchEntry(top, self.faq_q, "Procurar no FAQ (ex.: mannequin, skin branca, autospend)", bg=th.PANEL)
        se.pack(side="left", fill="x", expand=True)
        th.Button(top, text="Abrir o guia no MarvelMods", command=lambda: webbrowser.open(knowledge.GUIDE_URL)).pack(side="left", padx=8)
        pw = ttk.Panedwindow(f, orient="horizontal")
        pw.pack(fill="both", expand=True, pady=(10, 0))
        left = ttk.Frame(pw)
        self.faq_tree = ttk.Treeview(left, show="tree", selectmode="browse")
        self.faq_tree.pack(fill="both", expand=True)
        th.tree_tooltips(self.faq_tree)
        pw.add(left, weight=2)
        self.faq_text = extras._text(pw)
        self.faq_text.tag_configure("q", font=th.UI_B, foreground=th.STRONG, spacing3=8)
        self.faq_text.configure(font=th.UI)
        pw.add(self.faq_text, weight=3)
        self.faq_tree.bind("<<TreeviewSelect>>", lambda e: self._faq_show())
        self.faq_q.trace_add("write", lambda *a: self._faq_fill())
        self._faq_fill()

    def _faq_fill(self):
        q = self.faq_q.get().strip().lower()
        t = self.faq_tree
        t.delete(*t.get_children())
        self.faq_items = {}
        cats = {}
        first = None
        for i, (cat, ques, ans) in enumerate(knowledge.FAQ):
            if q and q not in (cat + " " + ques + " " + ans).lower():
                continue
            if cat not in cats:
                cats[cat] = t.insert("", "end", text=cat, open=True)
            iid = t.insert(cats[cat], "end", text=ques)
            self.faq_items[iid] = i
            first = first or iid
        if first:
            t.selection_set(first)
            t.see(first)
        else:
            self._faq_write([("q", "Nada encontrado."), ("", "Tente outra palavra, ou abra o guia completo no MarvelMods.")])

    def _faq_show(self):
        sel = self.faq_tree.selection()
        if not sel or sel[0] not in self.faq_items:
            return
        cat, ques, ans = knowledge.FAQ[self.faq_items[sel[0]]]
        self._faq_write([("q", ques), ("", ans), ("", "\nFonte: guia 'Creating a Character from Scratch' (MarvelMods) "
                                                          "e testes do MUA Studio neste mod.")])

    def _faq_write(self, parts):
        t = self.faq_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        for tag, s in parts:
            t.insert("end", s + "\n", tag)
        t.configure(state="disabled")

    def open_faq(self, query: str = ""):
        self.nb.select(self.faq_tab)
        self._ensure_tab("faq")
        self.faq_q.set(query)

    # ==================================================================
    def close(self):
        self.settings["last_dir"] = self.last_dir
        save_settings(self.settings)
        self.destroy()
