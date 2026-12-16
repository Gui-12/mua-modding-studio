"""Visualizador embutido na Ficha do personagem: skin em 3D (e HUD) ou prévia de animação, sem abrir outra janela.

Só leitura: quem edita continua nas janelas completas ("Abrir completo..."). Monta sob demanda (`load()`), porque a vista 3D é pesada.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import theme as th

from . import core, igb
from .ui import ModelView, _lbl, _photo


class CharacterPreview(tk.Frame):
    """mode='skins': lista de trajes + skin em 3D + HUD.  mode='anims': o mesmo corpo, tocando as animações do personagem."""

    def __init__(self, parent, host, char, mode: str = "skins", open_full=None):
        super().__init__(parent, bg=th.BG)
        self.host, self.char, self.mode = host, char, mode
        self.proj = char.proj
        self.book = core.book_for(char)
        self.costumes: list = []
        self._imgs: list = []
        self._anim_cache = None
        top = tk.Frame(self, bg=th.BG)
        top.pack(fill="x", padx=12, pady=(10, 4))
        _lbl(top, "Traje:", "dim", th.UI_S, bg=th.BG).pack(side="left")
        self.costume_cb = ttk.Combobox(top, state="readonly", width=34)
        self.costume_cb.pack(side="left", padx=6)
        self.costume_cb.bind("<<ComboboxSelected>>", lambda e: self.show())
        if open_full is not None:
            th.Button(top, text="Abrir completo...", command=open_full).pack(side="right")
        self.info = _lbl(top, "", "dim", th.UI_S, bg=th.BG, wraplength=th.px(420))
        self.info.pack(side="left", fill="x", expand=True, padx=8)
        body = tk.Frame(self, bg=th.BG)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        if mode == "skins":
            side = tk.Frame(body, bg=th.PANEL, width=th.px(210))
            side.pack(side="right", fill="y", padx=(10, 0))
            side.pack_propagate(False)
            _lbl(side, "HUD", "dim", th.UI_SB).pack(fill="x", padx=12, pady=(12, 4))
            self.full = tk.Label(side, bg=th.SURFACE)
            self.full.pack(padx=12, anchor="w")
            _lbl(side, "RECORTE DA CABEÇA", "dim", th.UI_SB).pack(fill="x", padx=12, pady=(12, 4))
            self.card = tk.Label(side, bg=th.SURFACE)
            self.card.pack(padx=12, anchor="w")
            self.hud_info = _lbl(side, "", "dim", th.UI_XS, wraplength=th.px(180))
            self.hud_info.pack(fill="x", padx=12, pady=8)
        self.view = ModelView(body, allow_gpu=True)
        self.view.pack(side="left", fill="both", expand=True)
        self.bind("<Destroy>", lambda e: e.widget is self and self.view.stop(), add="+")

    # ------------------------------------------------------------------ dados
    def stats(self):
        return core.hero(self.book.root(), self.char.name) or self.char.stats

    def load(self):
        st = self.stats()
        self.costumes = core.costumes(st) if st is not None else []
        labels = [f"{c[0]}. {c[2] or ('Original' if c[0] == 1 else 'Alternativo')}  ({c[1]})" for c in self.costumes]
        self.costume_cb["values"] = labels or ["(sem skin)"]
        self.costume_cb.current(0)
        self.show()

    def show(self):
        i = self.costume_cb.current()
        c = self.costumes[i] if 0 <= i < len(self.costumes) else None
        self.view.stop()
        if c is None:
            self.view.set_model(None, "Este personagem não tem skin no herostat.")
            return
        data = core.read(core.skin_path(self.proj, c[1]))
        if data is None:
            self.view.set_model(None, f"Skin não encontrada: actors/{c[1]}.igb")
        else:
            try:
                self.view.set_model(igb.load_model(data))
                if self.mode == "anims":
                    self._load_animations(data)
            except Exception as e:  # noqa: BLE001
                self.view.set_model(None, f"Não consegui abrir a skin {c[1]}: {e}")
        if self.mode == "skins":
            self._show_hud(c[1])

    def _load_animations(self, data: bytes):
        name = self.char.name
        if not self._anim_cache:
            self._anim_cache = (core.anim_sets(self.book, name), core.anim_labels(self.book, name))
        if not self.view.set_animations(data, self._anim_cache[0], self._anim_cache[1]):
            self.info.configure(text="Esta skin não tem esqueleto: não dá para animar.")
            return
        names = getattr(self.view, "_anim_names", [])
        if len(names) > 1:                      # a 0 é a pose de repouso: já começa tocando a primeira de verdade
            self.view.anim_cb.current(1)
            self.view._pick_anim()
            self.view.toggle_play()
        self.info.configure(text=f"{max(len(names) - 1, 0)} animações")

    def _show_hud(self, skin: str):
        hp = core.hud_path(self.proj, self.char.name, skin)
        hd = core.read(hp)
        self._imgs = []
        self.full.configure(image="", text="")
        if hd is None:
            self.card.configure(image="", text="sem HUD", fg=th.DIM)
            self.hud_info.configure(text=f"Não encontrado: {self.proj.rel(hp)}")
            return
        try:
            full = igb.hud_portrait(hd)
            a = _photo(igb.card_crop(full, 144, 118), (th.px(176), th.px(144)))
            h, w = full.shape[:2]
            k = th.px(128) / max(w, h)
            b = _photo(full, (max(1, int(w * k)), max(1, int(h * k))), th.SURFACE)
            self._imgs += [a, b]
            self.card.configure(image=a, text="")
            self.full.configure(image=b, text="")
            self.hud_info.configure(text=f"{self.proj.rel(hp)}\n{w} × {h} px")
        except Exception as e:  # noqa: BLE001
            self.card.configure(image="", text="?", fg=th.ERR_SOFT)
            self.hud_info.configure(text=f"{self.proj.rel(hp)}\nNão consegui ler: {e}")
