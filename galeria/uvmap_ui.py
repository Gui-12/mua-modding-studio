"""Janela "Mapa UV" do Visualizador de IGB (só carrega quando o usuário liga a opção).

- Mostra a textura com o molde (triângulos da malha planificados) por cima.
- Clique no modelo 3D: marca o ponto na textura e seleciona o pedaço (ilha) do molde.
- Clique/arraste na textura: o pedaço escolhido fica pintado no modelo 3D.
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import numpy as np
from PIL import Image, ImageDraw, ImageTk

import theme as th
import extras

from . import core, igb
from .uvmap import UVMap, draw_wire, _rgba, grow, crop_part, merge_part

PAINT = (255, 64, 200)


def _ctrl(e) -> bool:
    return bool(e.state & 0x4)


class UvTool:
    def __init__(self, viewer, on_close=None):
        self.viewer = viewer
        self.view = viewer.view
        self.on_close = on_close
        self.uvm: UVMap | None = None
        self.gi = 0
        self.islands: set[int] = set()
        self.rects: list[tuple] = []
        self.marker = None            # (u, v) do último clique no modelo
        self.zoom, self.ox, self.oy = 1.0, 0.0, 0.0   # tela = o + uv * tamanho * zoom
        self._press = None
        self._drag_rect = None
        self._photo = None
        self._cache = None
        self._job = None

        self.win = win = tk.Toplevel(viewer.win)
        win.title("Mapa UV")
        win.configure(bg=th.BG)
        extras.fit(win, 640, 700, key="galeria:Mapa UV", esc=False, maturity="galeria.mapa_uv")
        try:
            th.dark_titlebar(win)
        except Exception:  # noqa: BLE001
            pass
        win.protocol("WM_DELETE_WINDOW", self.close)
        bar = tk.Frame(win, bg=th.BG)
        bar.pack(fill="x", padx=10, pady=(8, 4))
        self.tex_cb = ttk.Combobox(bar, state="readonly", width=48)
        self.tex_cb.pack(side="left")
        self.tex_cb.bind("<<ComboboxSelected>>", lambda e: self._pick_group(self.tex_cb.current()))
        self.wire = tk.BooleanVar(value=True)
        self.paint = tk.BooleanVar(value=True)
        self.alpha = tk.BooleanVar(value=False)   # muitas skins usam o alfa para outra coisa: padrão = textura opaca
        th.Check(bar, text="Molde", variable=self.wire, command=self.redraw).pack(side="left", padx=(10, 0))
        th.Check(bar, text="Pintar no modelo", variable=self.paint, command=self._changed).pack(side="left", padx=(10, 0))
        th.Check(bar, text="Transparência", variable=self.alpha, command=self._recache).pack(side="left", padx=(10, 0))
        bar2 = tk.Frame(win, bg=th.BG)
        bar2.pack(fill="x", padx=10, pady=(0, 4))
        th.Button(bar2, text="Limpar seleção", command=self.clear).pack(side="left")
        th.Button(bar2, text="Ajustar à janela", command=self.fit).pack(side="left", padx=6)
        th.Button(bar2, text="Exportar molde PNG...", command=self.export).pack(side="left")
        self.edit_btn = th.Button(bar2, text="Editar esta parte no Editor de Imagem...", style="Accent.TButton",
                                  command=self.edit_part)
        self.edit_btn.pack(side="right")
        th.tooltip(self.edit_btn, "Abre só a parte selecionada no Editor de Imagem (o resto fica transparente). "
                                  "Ao aplicar, só os pixels dessa parte mudam na textura do .igb (com backup).")
        self.info = tk.Label(win, text="", bg=th.BG, fg=th.DIM, font=th.UI_S, anchor="w", justify="left")
        self.info.pack(fill="x", side="bottom", padx=10, pady=(0, 8))
        self.canvas = tk.Canvas(win, bg=th.SURFACE, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=4)
        c = self.canvas
        c.bind("<Configure>", lambda e: self._later())
        c.bind("<ButtonPress-1>", self._b1)
        c.bind("<B1-Motion>", self._b1_move)
        c.bind("<ButtonRelease-1>", self._b1_up)
        c.bind("<ButtonPress-3>", self._pan_start)
        c.bind("<B3-Motion>", self._pan)
        c.bind("<ButtonPress-2>", self._pan_start)
        c.bind("<B2-Motion>", self._pan)
        c.bind("<MouseWheel>", self._wheel)
        c.bind("<Double-1>", lambda e: self.fit())
        th.tooltip(self.canvas, "Clique num pedaço: mostra onde ele fica no modelo.  Arraste: seleciona uma área.\n"
                                "Ctrl = somar à seleção.  Roda = zoom.  Botão direito arrasta = mover.  Duplo clique = ajustar.")
        self.reset(self.view.model)

    # ---- ciclo de vida ------------------------------------------------------------------
    def reset(self, model):
        """Modelo novo no visualizador (abriu outro arquivo)."""
        if self.uvm is not None and self.uvm.model is not model:
            self.uvm.restore()
        self.uvm = UVMap(model) if model is not None else None
        self.islands, self.rects, self.marker = set(), [], None
        self._cache = None
        groups = self.uvm.groups if self.uvm else []
        self.tex_cb["values"] = [g.label for g in groups] or ["(este modelo não tem textura com UV)"]
        self.tex_cb.current(0)
        self.gi = 0
        self.win.after_idle(self.fit)
        self._status()

    def close(self):
        if self.uvm is not None:
            self.uvm.restore()
            self.uvm = None
        try:
            self.view.redraw()
        except Exception:  # noqa: BLE001
            pass
        try:
            self.win.destroy()
        except Exception:  # noqa: BLE001
            pass
        if self.on_close:
            self.on_close()

    @property
    def group(self):
        if self.uvm is None or not self.uvm.groups:
            return None
        return self.uvm.groups[min(self.gi, len(self.uvm.groups) - 1)]

    def _pick_group(self, gi, keep_marker=False):
        if self.uvm is None or not (0 <= gi < len(self.uvm.groups)):
            return
        if gi != self.gi:
            self.islands, self.rects = set(), []
            if not keep_marker:
                self.marker = None
            self.gi = gi
            self._cache = None
            self.tex_cb.current(gi)
            self.fit()
        self._changed()

    # ---- clique no modelo 3D (chamado pelo visualizador) ---------------------------------
    def model_click(self, x, y, add=False):
        if self.uvm is None:
            return
        hit = UVMap.pick(self.view._last_prep, self.view.camera(), x, y)
        if hit is None:
            self.marker = None
            if not add:
                self.islands, self.rects = set(), []
            self._changed()
            return
        mesh, local, (u, v) = hit
        gi, isl = self.uvm.island_of(mesh, local)
        if gi is None:
            self.info.configure(text=f"Essa parte ({self.uvm.model.meshes[mesh].part}) não tem textura.")
            return
        self.marker = (u - np.floor(u), v - np.floor(v))
        if gi != self.gi:
            self._pick_group(gi, keep_marker=True)
            add = False
        if not add:
            self.islands, self.rects = set(), []
        if isl is not None:
            if add:
                self.islands ^= {isl}
            else:
                self.islands = {isl}
        self._focus_marker()
        self._changed()
        try:
            self.win.lift()
        except Exception:  # noqa: BLE001
            pass

    def _focus_marker(self):
        """Se o ponto marcado está fora da vista (zoom), traz ele para o centro."""
        g = self.group
        if g is None or self.marker is None:
            return
        w, h = self._size()
        tw, th_ = g.size
        x = self.ox + self.marker[0] * tw * self.zoom
        y = self.oy + self.marker[1] * th_ * self.zoom
        if not (0 <= x < w and 0 <= y < h):
            self.ox += w / 2 - x
            self.oy += h / 2 - y

    # ---- seleção e pintura ---------------------------------------------------------------
    def clear(self):
        self.islands, self.rects, self.marker = set(), [], None
        self._changed()

    def _changed(self):
        g = self.group
        if self.uvm is not None:
            mask = None
            if g is not None and (self.islands or self.rects):
                mask = UVMap.mask(g, self.islands, self.rects)
            self._mask = mask
            self.uvm.apply_tint(self.gi if self.paint.get() else None, mask, PAINT)
            self.view.redraw()
        else:
            self._mask = None
        self._status()
        self.redraw()

    def _status(self):
        g = self.group
        if g is None:
            self.info.configure(text="Este modelo não tem textura mapeada para mostrar.")
            return
        parts = sorted({self.uvm.model.meshes[int(m)].part or "?"
                        for m in g.owner[np.isin(g.island, list(self.islands)), 0]}) if self.islands else []
        txt = "Clique no modelo 3D para achar o ponto na textura, ou clique/arraste aqui para ver no modelo."
        if self.marker is not None:
            tw, th_ = g.size
            txt = f"Ponto: u {self.marker[0]:.3f}  v {self.marker[1]:.3f}  =  pixel ({int(self.marker[0] * tw)}, {int(self.marker[1] * th_)})"
        if self.islands or self.rects:
            sel = f"{len(self.islands)} pedaço(s)" + (f" + {len(self.rects)} área(s)" if self.rects else "")
            txt += f"\nSeleção: {sel}" + (f"  ·  partes: {', '.join(parts)}" if parts else "")
        self.info.configure(text=txt)

    # ---- vista da textura ----------------------------------------------------------------
    def _size(self):
        c = self.canvas
        return max(c.winfo_width(), 32), max(c.winfo_height(), 32)

    def fit(self):
        g = self.group
        if g is None:
            return self.redraw()
        w, h = self._size()
        tw, th_ = g.size
        self.zoom = min((w - 16) / tw, (h - 16) / th_)
        self.ox = (w - tw * self.zoom) / 2
        self.oy = (h - th_ * self.zoom) / 2
        self.redraw()

    def _later(self):
        if self._job:
            self.win.after_cancel(self._job)
        self._job = self.win.after(60, self.fit)

    def to_uv(self, x, y):
        g = self.group
        tw, th_ = g.size
        return (x - self.ox) / (tw * self.zoom), (y - self.oy) / (th_ * self.zoom)

    def redraw(self):
        c = self.canvas
        w, h = self._size()
        c.delete("all")
        g = self.group
        if g is None:
            c.create_text(w // 2, h // 2, text="Sem textura com UV neste modelo.", fill=th.DIM, font=th.UI)
            return
        tw, th_ = g.size
        z = self.zoom
        # recorte da textura que aparece na tela (evita redimensionar a imagem inteira com zoom alto)
        x0, y0 = max(0.0, -self.ox / z), max(0.0, -self.oy / z)
        x1, y1 = min(float(tw), (w - self.ox) / z), min(float(th_), (h - self.oy) / z)
        img = Image.new("RGBA", (w, h), _hex(th.SURFACE) + (255,))
        _checker(img, self.ox, self.oy, tw * z, th_ * z)
        if x1 > x0 and y1 > y0:
            key = (self.gi, id(g.tex), self.alpha.get())
            if self._cache is None or self._cache[0] != key:
                self._cache = (key, self._tex_rgba(g))
            src = self._cache[1]
            mask = getattr(self, "_mask", None)
            src = Image.fromarray(UVMap.tint(src, mask, PAINT, 0.55) if mask is not None else src, "RGBA")
            ix0, iy0, ix1, iy1 = int(x0), int(y0), min(tw, int(np.ceil(x1))), min(th_, int(np.ceil(y1)))
            crop = src.crop((ix0, iy0, ix1, iy1))
            dw, dh = max(1, int(round((ix1 - ix0) * z))), max(1, int(round((iy1 - iy0) * z)))
            crop = crop.resize((dw, dh), Image.NEAREST if z >= 2 else Image.BILINEAR)
            img.alpha_composite(crop, (int(round(self.ox + ix0 * z)), int(round(self.oy + iy0 * z))))
        over = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dr = ImageDraw.Draw(over)
        dr.rectangle([self.ox, self.oy, self.ox + tw * z, self.oy + th_ * z], outline=(120, 130, 140, 255))
        if self.wire.get():
            draw_wire(dr, g.uv, tw * z, th_ * z, self.ox, self.oy, (255, 255, 255, 120))
            if self.islands:
                sel = g.uv[np.isin(g.island, list(self.islands))]
                draw_wire(dr, sel, tw * z, th_ * z, self.ox, self.oy, PAINT + (255,))
        if self._drag_rect:
            dr.rectangle(self._drag_rect, outline=PAINT + (255,), width=2)
        if self.marker is not None:
            mx, my = self.ox + self.marker[0] * tw * z, self.oy + self.marker[1] * th_ * z
            for r, col in ((9, (0, 0, 0, 255)), (7, (255, 230, 60, 255))):
                dr.ellipse([mx - r, my - r, mx + r, my + r], outline=col, width=2)
            dr.line([mx - 14, my, mx + 14, my], fill=(255, 230, 60, 255))
            dr.line([mx, my - 14, mx, my + 14], fill=(255, 230, 60, 255))
        img.alpha_composite(over)
        self._photo = ImageTk.PhotoImage(img)
        c.create_image(0, 0, image=self._photo, anchor="nw")

    def _tex_rgba(self, g):
        a = np.ascontiguousarray(_rgba(g.tex))
        if not self.alpha.get():
            a = a.copy()
            a[..., 3] = 255
        return a

    def _recache(self):
        self._cache = None
        self.redraw()

    # ---- mouse na textura ----------------------------------------------------------------
    def _b1(self, e):
        self._press = (e.x, e.y, _ctrl(e))
        self._drag_rect = None

    def _b1_move(self, e):
        if not self._press:
            return
        x0, y0, _ = self._press
        if abs(e.x - x0) + abs(e.y - y0) > 4:
            self._drag_rect = (min(x0, e.x), min(y0, e.y), max(x0, e.x), max(y0, e.y))
            self.redraw()

    def _b1_up(self, e):
        if not self._press or self.group is None:
            self._press = None
            return
        x0, y0, add = self._press
        self._press = None
        if not add:
            self.islands, self.rects = set(), []
        if self._drag_rect:
            a, b, c, d = self._drag_rect
            self._drag_rect = None
            u0, v0 = self.to_uv(a, b)
            u1, v1 = self.to_uv(c, d)
            self.rects.append((max(u0, 0), max(v0, 0), min(u1, 1), min(v1, 1)))
        else:
            u, v = self.to_uv(e.x, e.y)
            if 0 <= u <= 1 and 0 <= v <= 1:
                hit = UVMap.islands_at(self.group, u, v)
                if add:
                    self.islands ^= hit
                else:
                    self.islands = hit
                self.marker = (u, v)
        self._changed()

    def _pan_start(self, e):
        self._pan0 = (e.x, e.y, self.ox, self.oy)

    def _pan(self, e):
        x, y, ox, oy = self._pan0
        self.ox, self.oy = ox + e.x - x, oy + e.y - y
        self.redraw()

    def _wheel(self, e):
        k = 1.2 if e.delta > 0 else 1 / 1.2
        g = self.group
        if g is None:
            return
        nz = max(0.05, min(32.0, self.zoom * k))
        k = nz / self.zoom
        self.ox = e.x - (e.x - self.ox) * k
        self.oy = e.y - (e.y - self.oy) * k
        self.zoom = nz
        self.redraw()

    # ---- editar só a parte selecionada -------------------------------------------------------
    def _slot(self, g, data):
        """Qual textura do arquivo é a deste grupo: (índice para replace_skin_texture, invertida?) ou (None, False)."""
        flip = igb.stored_upside_down(data, self.viewer.path)
        ref = _rgba(g.tex)
        for t in igb.skin_textures(data, flip=flip):
            a = t["rgba"]
            if a is None or a.shape[:2] != ref.shape[:2]:
                continue
            a = _rgba(a)
            if np.array_equal(a, ref):
                return t["n"], False
            if np.array_equal(a[::-1], ref):
                return t["n"], True
        return None, False

    def _proj(self):
        host = self.viewer.host
        path = self.viewer.path
        try:
            for p in host.all_projects():
                if p.owns(path):
                    return p
        except Exception:  # noqa: BLE001
            pass
        proj = getattr(host, "proj", None)
        return proj if proj is not None and proj.owns(path) else None

    def edit_part(self):
        g = self.group
        mask = getattr(self, "_mask", None)
        path = getattr(self.viewer, "path", None)
        if g is None or mask is None or not mask.any():
            return messagebox.showinfo("Editar parte", "Selecione primeiro a parte: clique nela no modelo 3D "
                                       "ou clique/arraste na textura.", parent=self.win)
        try:
            n, rev = self._slot(g, core.read(path))
        except Exception as e:  # noqa: BLE001
            n, rev = None, False
            err = str(e)
        else:
            err = ""
        if n is None:
            return messagebox.showerror("Editar parte", "Não achei essa textura dentro do arquivo para gravar de volta."
                                        + (f"\n\n{err}" if err else ""), parent=self.win)
        m = grow(mask, 2)
        img, box = crop_part(g.tex, m)
        sel = (self.gi, set(self.islands), list(self.rects))
        base = os.path.splitext(os.path.basename(path))[0]

        def apply(edited):
            data = core.read(path)          # sempre a textura atual do arquivo (outra aba pode ter gravado antes)
            cur = igb.skin_textures(data, flip=igb.stored_upside_down(data, path))[n]["rgba"]
            cur = _rgba(cur)
            if rev:
                cur = cur[::-1]
            new = merge_part(cur, edited, box, m)
            if rev:
                new = new[::-1]
            core.replace_igb_texture(self._proj(), path, n, Image.fromarray(np.ascontiguousarray(new), "RGBA"))
            self._reload(sel)
            try:
                self.viewer.host.status(f"Parte da textura {n} de {os.path.basename(path)} trocada (backup do anterior)")
            except Exception:  # noqa: BLE001
                pass
            return True

        from .ui import _edit_in_editor
        _edit_in_editor(self.viewer.host, self.win, img, f"{base}_textura{n}_parte.png", apply, "Aplicar na textura")

    def _reload(self, sel):
        """Reabre o arquivo no visualizador e volta a mesma seleção."""
        gi, islands, rects = sel
        self.viewer.open(self.viewer.path)
        if self.uvm is None or gi >= len(self.uvm.groups):
            return
        self._pick_group(gi)
        self.islands, self.rects = islands, rects
        self._changed()

    # ---- exportar ------------------------------------------------------------------------
    def export(self):
        g = self.group
        if g is None:
            return
        base = os.path.splitext(os.path.basename(getattr(self.viewer, "path", "") or "molde"))[0]
        p = filedialog.asksaveasfilename(parent=self.win, title="Exportar molde UV", defaultextension=".png",
                                         filetypes=[("PNG", "*.png")], initialfile=f"{base}_uv{self.gi + 1}.png")
        if not p:
            return
        tw, th_ = g.size
        k = max(1, 1024 // max(tw, th_))   # textura pequena: molde maior para as linhas ficarem nítidas
        img = UVMap.layout(g, (tw * k, th_ * k), with_texture=False)
        img.save(p)
        tex = Image.fromarray(self._tex_rgba(g), "RGBA").resize((tw * k, th_ * k), Image.LANCZOS)
        tex.alpha_composite(img)
        tex.save(os.path.splitext(p)[0] + "_com_textura.png")
        th.toast(self.win, "Molde salvo (só linhas e com a textura).")


def _hex(c: str) -> tuple:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _checker(img: Image.Image, x, y, w, h, cell=12):
    """Xadrez atrás da textura (mostra o que é transparente)."""
    dr = ImageDraw.Draw(img)
    x0, y0 = int(max(x, 0)), int(max(y, 0))
    x1, y1 = int(min(x + w, img.width)), int(min(y + h, img.height))
    if x1 <= x0 or y1 <= y0:
        return
    dr.rectangle([x0, y0, x1, y1], fill=(70, 74, 80, 255))
    for yy in range(y0 - (y0 - int(y)) % cell, y1, cell):
        for xx in range(x0 - (x0 - int(x)) % cell, x1, cell):
            if ((xx - int(x)) // cell + (yy - int(y)) // cell) % 2 == 0:
                dr.rectangle([max(xx, x0), max(yy, y0), min(xx + cell - 1, x1), min(yy + cell - 1, y1)],
                             fill=(95, 99, 106, 255))
