"""Janelas da Galeria: visualizador de IGB, Skins e HUDs, Roster visual, Instalar personagem e Verificar.

Não importa app.py: recebe o app (host) e usa só host.proj, host.status, host.reload_project, host.open_file,
host.open_herostat e host.all_projects (quando existirem).
"""
from __future__ import annotations

import math
import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog

import numpy as np
from PIL import Image, ImageTk

import theme as th
import extras

import re
import time

from . import core, igb, render, anim, moves


class _Clock:
    """Faz uma sequência de golpes parecer uma animação para a barra de tempo."""

    def __init__(self, duration, source):
        self.duration, self.source = duration, source

IMG_TYPES = [("Imagem ou HUD", "*.png;*.jpg;*.jpeg;*.igb"), ("PNG/JPG", "*.png;*.jpg;*.jpeg"), ("IGB", "*.igb")]


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "err": th.ERR_SOFT,
          "accent": th.ACCENT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


def _hex(c: str) -> tuple:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _after_change(host):
    """Depois de gravar o herostat: recarrega abas abertas e a lista de personagens do app."""
    proj = host.proj
    try:
        extras.reload_tabs(host, [proj.herostat_path])
    except Exception:
        pass
    try:
        for t in host.tabs.tabs():
            w = host.nametowidget(t)
            if isinstance(w, extras.HerostatTab):
                w.load()
    except Exception:
        pass
    try:
        host.reload_project()
    except Exception:
        pass


def _btn_text(btn, text, accent=False):
    """Troca o texto de um th.Button e acerta a largura (o CTkButton não cresce sozinho)."""
    import i18n
    from tkinter import font as tkfont
    shown = i18n.tr(text)
    w = tkfont.Font(font=th.UI_B if accent else th.UI).measure(shown) / max(th.SCALE, 0.01) + 26
    btn.configure(text=text, width=int(w))


def _edit_in_editor(host, win, image, title, apply, label, preset=None):
    """Abre a imagem no Editor de Imagem (módulo imagem/, à parte). O botão do editor chama apply(PIL.Image)."""
    try:
        import imagem
    except Exception as e:  # noqa: BLE001
        return messagebox.showerror(title, f"O Editor de Imagem (pasta imagem/) não está disponível: {e}", parent=win)
    try:
        return imagem.open_editor(host, image=image, title=title, on_apply=apply, apply_label=label, preset=preset,
                                  master=None if host is not None else win)
    except Exception as e:  # noqa: BLE001
        messagebox.showerror(title, f"Não consegui abrir o Editor de Imagem: {e}", parent=win)


def _guard(win, title, fn, *a, **kw):
    """Roda uma ação e mostra o erro numa caixa (sem derrubar a janela)."""
    try:
        win.configure(cursor="watch")
        win.update_idletasks()
        return fn(*a, **kw)
    except (core.GalleryError, igb.IgbError) as e:
        messagebox.showerror(title, str(e), parent=win)
    except Exception as e:  # noqa: BLE001
        messagebox.showerror(title, f"{type(e).__name__}: {e}", parent=win)
    finally:
        try:
            win.configure(cursor="")
        except tk.TclError:
            pass
    return None


def _dirty_herostat(host, win, book=None) -> bool:
    try:
        path = (book.path or book.proj.herostat_path) if book is not None else host.proj.herostat_path
        if path and extras.dirty_tabs(host, [path]):
            messagebox.showwarning("Salve antes", "O herostat está aberto no editor com alterações não salvas. Salve ou feche antes.",
                                   parent=win)
            return True
    except Exception:
        pass
    return False


def _toplevel(host, title, w, h):
    win = tk.Toplevel(host)
    win.title(title)
    win.configure(bg=th.BG)
    extras.fit(win, w, h)
    try:
        th.dark_titlebar(win)
    except Exception:
        pass
    return win


# =============================================================== faixa rolável
class HScroll(tk.Frame):
    """Linha de controles que rola para o lado quando não cabe (barra aparece só quando precisa;
    a roda do mouse em cima dela também rola)."""

    def __init__(self, parent, bg):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, borderwidth=0, height=1)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.sb = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=self.sb.set)
        self.canvas.pack(fill="x", side="top")
        self.inner.bind("<Configure>", lambda e: self._fit())
        self.canvas.bind("<Configure>", lambda e: self._fit())
        for w in (self.canvas, self.inner):
            w.bind("<MouseWheel>", self._wheel)
            w.bind("<Shift-MouseWheel>", self._wheel)

    def bind_children(self):
        def walk(w):
            for c in w.winfo_children():
                c.bind("<MouseWheel>", self._wheel, add="+")
                walk(c)
        walk(self.inner)

    def _fit(self):
        self.inner.update_idletasks()
        w, h = self.inner.winfo_reqwidth(), self.inner.winfo_reqheight()
        self.canvas.configure(height=max(h, 1), scrollregion=(0, 0, w, h))
        if w > self.canvas.winfo_width() + 1:
            if not self.sb.winfo_ismapped():
                self.sb.pack(fill="x", side="top")
        else:
            if self.sb.winfo_ismapped():
                self.sb.pack_forget()
            self.canvas.xview_moveto(0)

    def _wheel(self, e):
        if self.sb.winfo_ismapped():
            self.canvas.xview_scroll(-1 if e.delta > 0 else 1, "units")
        return "break"


# =============================================================== vista 3D
class ModelView(tk.Frame):
    """Área de pré-visualização 3D: arraste para girar, roda do mouse para zoom, botão direito arrasta para inclinar."""

    def __init__(self, parent, bg=None):
        bg = bg or th.BG
        super().__init__(parent, bg=bg)
        self.bgc = _hex(bg)
        self.model = None
        self.prep = None
        self.hidden: set[str] = set()
        self.yaw, self.pitch, self.zoom = 0.0, 0.0, 1.0
        self.wire = tk.BooleanVar(value=False)
        self.tex = tk.BooleanVar(value=True)
        self._drag = None
        self._job = None
        self._photo = None
        self.on_delete = None  # quem usa a vista decide o que "excluir partes" faz (gravar a skin, marcar no pacote...)
        self.delete_label = "Excluir partes desmarcadas..."
        hb = HScroll(self, bg)
        hb.pack(fill="x", side="bottom", pady=(4, 0))
        self.bar_scroll = hb
        bar = hb.inner
        for t, y in (("Frente", 0), ("Lado", 90), ("Costas", 180)):
            th.Button(bar, text=t, command=lambda y=y: self.set_view(y)).pack(side="left", padx=(0, 4))
        th.Check(bar, text="Arame", variable=self.wire, command=self.redraw).pack(side="left", padx=6)
        th.Check(bar, text="Textura", variable=self.tex, command=self.redraw).pack(side="left", padx=6)
        th.Button(bar, text="Salvar PNG...", command=self.save_png).pack(side="left", padx=(12, 0))
        hb.bind_children()
        self.parts_scroll = HScroll(self, bg)
        self.parts_scroll.pack(fill="x", side="bottom")
        self.parts_bar = self.parts_scroll.inner
        # ---- animação
        self.anim_box = tk.Frame(self, bg=bg)
        self.anim_scroll = HScroll(self.anim_box, bg)
        self.anim_scroll.pack(fill="x", side="top")
        tl = tk.Frame(self.anim_box, bg=bg)
        tl.pack(fill="x", side="top", pady=(2, 0))
        self.anim_bar = self.anim_scroll.inner
        self.skel = None
        self.anims: dict = {}
        self.cur = None
        self.t = 0.0
        self.playing = False
        self._last = 0.0
        self._ajob = None
        self.loop = tk.BooleanVar(value=True)
        self.lock = tk.BooleanVar(value=True)
        self.mirror = tk.BooleanVar(value=False)  # animação espelhada (esquerda <-> direita)
        self.scene = None          # MoveScene do ambiente de teste (golpe com efeitos)
        self.on_time = None        # chamado a cada quadro: on_time(t_anterior ou None, t)
        self.show_fx = tk.BooleanVar(value=True)
        self.show_hits = tk.BooleanVar(value=True)
        self.overlay_fn = None     # desenho extra por cima do quadro: overlay_fn(img, zbuf, cam) -> img
        self.min_area = 0.001      # cenas grandes (palco) pulam triângulos menores que um pixel
        self.post_fn = None        # ajuste final do modelo já posado: post_fn(modelo) -> modelo (ex.: mannequin girado)
        self.drag_hook = None      # quem usa pode pegar o arraste do botão esquerdo (ex.: alças de mover/girar)
        self._hooked = False
        self._last_prep = None
        self.speed = tk.StringVar(value="1x")
        self.anim_cb = ttk.Combobox(self.anim_bar, state="readonly", width=40)
        self.anim_cb.bind("<<ComboboxSelected>>", lambda e: self._pick_anim())
        self.play_btn = th.Button(self.anim_bar, text="Tocar", command=self.toggle_play, width=70)
        self.time_var = tk.DoubleVar(value=0.0)
        self.scale = ttk.Scale(tl, from_=0, to=1, orient="horizontal",
                               variable=self.time_var, command=lambda v: self._seek(float(v)))
        self.time_lbl = _lbl(tl, "", "dim", th.UI_S, bg=bg)
        _lbl(self.anim_bar, "Animação:", "dim", th.UI_S, bg=bg).pack(side="left")
        self.anim_cb.pack(side="left", padx=4)
        self.play_btn.pack(side="left", padx=4)
        th.Check(self.anim_bar, text="Espelhar", variable=self.mirror, command=lambda: self.redraw()).pack(side="left", padx=4)
        self.time_lbl.pack(side="right", padx=4)
        self.scale.pack(side="left", fill="x", expand=True, padx=4)
        ttk.Combobox(self.anim_bar, state="readonly", width=5, textvariable=self.speed,
                     values=("0.25x", "0.5x", "1x", "2x")).pack(side="left", padx=4)
        th.Check(self.anim_bar, text="Repetir", variable=self.loop).pack(side="left", padx=4)
        th.Check(self.anim_bar, text="Parado no lugar", variable=self.lock, command=lambda: self.redraw()).pack(side="left", padx=4)

        self.anim_scroll.bind_children()
        self.info = _lbl(self, "", "dim", th.UI_S, bg=bg)
        self.info.pack(fill="x", side="bottom")
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, borderwidth=0, width=th.px(360), height=th.px(420))
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<ButtonPress-1>", lambda e: self._press(e, "yaw"))
        self.canvas.bind("<ButtonPress-3>", lambda e: self._press(e, "pitch"))
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<B3-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<ButtonRelease-3>", self._release)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Double-1>", lambda e: self.set_view(0))
        self.bind("<Destroy>", lambda e: self.stop() if e.widget is self else None)  # nada agendado depois de fechar

    def set_model(self, model, message: str = ""):
        self.stop()
        self.scene = None
        self.skel = None
        self.anims = {}
        self.cur = None
        self.anim_box.pack_forget()
        self.model = model
        self.hidden = set()
        self.yaw = self.pitch = 0.0
        self.zoom = 1.0
        for w in self.parts_bar.winfo_children():
            w.destroy()
        if model is not None:
            parts = list(dict.fromkeys(m.part for m in model.meshes))
            # partes que o jogo só mostra em certas horas (planar, armas...) começam escondidas quando há corpo
            auto = {p for p in parts if p.lower() in ("glide", "glider", "wings_glide")} if len(parts) > 1 else set()
            self.hidden = set(auto)
            if len(parts) > 1:
                if self.on_delete is not None:
                    th.Button(self.parts_bar, text=self.delete_label, command=self._delete).pack(side="left", padx=(0, 8))
                _lbl(self.parts_bar, "Partes:", "dim", th.UI_S, bg=self["bg"]).pack(side="left")
                for p in parts:
                    v = tk.BooleanVar(value=p not in auto)
                    th.Check(self.parts_bar, text=p, variable=v,
                             command=lambda p=p, v=v: self._toggle(p, v.get())).pack(side="left", padx=4)
                self.parts_scroll.bind_children()
            self.info.configure(text=model.summary + ("   ·   " + " ".join(model.warnings) if model.warnings else ""))
            self.prep = render.Prepared(model, self.hidden)
        else:
            self.prep = None
            self.info.configure(text="")
        self._message = message
        self.redraw()

    def _delete(self):
        """Exclui (de verdade) as partes que estão desmarcadas; quem decide como gravar é on_delete(lista)."""
        if self.model is None or self.on_delete is None:
            return
        parts = list(dict.fromkeys(m.part for m in self.model.meshes))
        gone = [p for p in parts if p in self.hidden]
        if not gone:
            return messagebox.showinfo("Excluir partes", "Desmarque as partes que quer excluir e clique de novo.", parent=self)
        if len(gone) == len(parts):
            return messagebox.showinfo("Excluir partes", "Deixe pelo menos uma parte marcada.", parent=self)
        self.on_delete(gone)

    def _toggle(self, part, on):
        (self.hidden.discard if on else self.hidden.add)(part)
        self.prep = render.Prepared(self.model, self.hidden)
        self.redraw()

    # ---- animação ---------------------------------------------------------------
    def set_animations(self, skin_data: bytes, set_paths, labels: dict | None = None, extra_btn=None):
        """Liga a animação: esqueleto da skin + animações dos conjuntos (actors/<set>.igb)."""
        self.stop()
        self.anims = {}
        self.cur = None
        if self.model is None or not anim.animatable(self.model):
            self.anim_box.pack_forget()
            return False
        try:
            self.skel = anim.Skeleton.from_reader(igb.Reader(skin_data))
        except Exception:  # noqa: BLE001
            self.skel = None
            self.anim_box.pack_forget()
            return False
        errs = []
        for p in set_paths:
            try:
                for nm, a in anim.load_animations(core.read(p)).items():
                    a.source = os.path.splitext(os.path.basename(p))[0]
                    self.anims.setdefault(nm, a)
            except Exception as e:  # noqa: BLE001
                errs.append(f"{os.path.basename(p)}: {e}")
        labels = labels or {}

        def natural(n):
            return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n.lower())]
        names = sorted(self.anims, key=lambda n: (0 if n.startswith("power") else 1 if n.startswith("attack") else 2, natural(n)))
        self._anim_names = [None] + names
        self.anim_cb["values"] = ["(pose de repouso)"] + [
            f"{n}   ·   {labels[n]}" if labels.get(n) else n for n in names]
        self.anim_cb.current(0)
        self.anim_box.pack(fill="x", side="bottom", before=self.parts_scroll)
        if not names:
            self.anim_cb["values"] = ["(nenhuma animação encontrada)"]
            self.anim_cb.current(0)
        self.time_lbl.configure(text=(f"{len(names)} animações" + (f"  ·  erro em {len(errs)} conjunto(s)" if errs else "")))
        return True

    def _frame(self):
        return (self.prep.center, self.prep.radius) if self.prep is not None else None

    def set_scene(self, scene, title: str):
        """Toca uma sequência de golpes (moves/scene.py) em vez de uma animação solta."""
        self.stop()
        self.scene = scene
        self.cur = _Clock(max(scene.duration, 0.05), title)
        self.t = 0.0
        self.anim_cb["values"] = [title]
        self.anim_cb.current(0)
        self.scale.configure(to=max(scene.duration, 0.01))
        self.time_var.set(0.0)
        self.anim_box.pack(fill="x", side="bottom", before=self.parts_scroll)
        self._show_time()
        self.redraw()

    def _pick_anim(self):
        if self.scene is not None:
            return
        i = self.anim_cb.current()
        name = self._anim_names[i] if 0 <= i < len(getattr(self, "_anim_names", [])) else None
        self.cur = self.anims.get(name) if name else None
        self.t = 0.0
        dur = self.cur.duration if self.cur else 1.0
        self.scale.configure(to=max(dur, 0.01))
        self.time_var.set(0.0)
        if self.cur is None:
            self.stop()
        self._show_time()
        self.redraw()

    def _show_time(self):
        if self.cur is not None:
            self.time_lbl.configure(text=f"{self.t:5.2f} / {self.cur.duration:.2f} s  ({getattr(self.cur, 'source', '')})")

    def _seek(self, v):
        if self.cur is None:
            return
        self.t = v
        self._show_time()
        if self.on_time:
            self.on_time(None, self.t)
        if not self.playing:
            self.redraw(fast=True)
            if self._job:
                self.after_cancel(self._job)
            self._job = self.after(200, self.redraw)

    def toggle_play(self):
        if self.playing:
            self.stop()
            self.redraw()
            return
        if self.cur is None:
            return
        if self.t >= self.cur.duration - 1e-3:
            self.t = 0.0
        self.playing = True
        self.play_btn.configure(text="Pausar")
        self._last = time.perf_counter()
        self._tick()

    def stop(self):
        self.playing = False
        if getattr(self, "_ajob", None):
            try:
                self.after_cancel(self._ajob)
            except Exception:
                pass
            self._ajob = None
        try:
            self.play_btn.configure(text="Tocar")
        except Exception:
            pass

    def _tick(self):
        if not self.playing or self.cur is None:
            return
        now = time.perf_counter()
        sp = float(self.speed.get().rstrip("x") or 1)
        prev = self.t
        self.t += (now - self._last) * sp
        self._last = now
        if self.t > self.cur.duration:
            if self.loop.get():
                self.t = self.t % max(self.cur.duration, 1e-3)
            else:
                self.t = self.cur.duration
                self.stop()
        self.time_var.set(self.t)
        self._show_time()
        if self.on_time:
            self.on_time(prev if self.t >= prev else -1.0, self.t)
        self.redraw(fast=True)
        if self.playing:
            self._ajob = self.after(15, self._tick)

    def _current_prep(self):
        """O que desenhar agora: o modelo parado ou deformado pela animação no tempo atual."""
        if self.post_fn is not None and self.prep is not None and self.scene is None:
            base = self.model
            if self.cur is not None and self.skel is not None:
                base = anim.posed_model(self.model, self.skel, anim.pose(self.skel, self.cur, self.t, lock_root=self.lock.get(), mirror=self.mirror.get()))
            try:
                out = self.post_fn(base)
                fr = getattr(out, "view_frame", None)  # quem ajusta pode pedir o enquadramento (ex.: dois bonecos lado a lado)
                if fr is None:
                    k = float(getattr(out, "view_scale", 1.0) or 1.0)
                    c, rad = self._frame()
                    fr = (np.asarray(c) * k, rad * k)
                return render.Prepared(out, self.hidden, frame=fr)
            except Exception:  # noqa: BLE001
                return self.prep
        if self.cur is None or self.skel is None or self.prep is None:
            return self.prep
        if self.scene is not None:
            an, lt = self.scene.anim_at(self.t)
            mats = anim.pose(self.skel, an, lt, lock_root=self.lock.get())
            fr = (self.prep.center, self.prep.radius * 1.7)  # espaço para os efeitos em volta
            return render.Prepared(anim.posed_model(self.model, self.skel, mats), self.hidden, frame=fr)
        mats = anim.pose(self.skel, self.cur, self.t, lock_root=self.lock.get(), mirror=self.mirror.get())
        return render.Prepared(anim.posed_model(self.model, self.skel, mats), self.hidden, frame=self._frame())

    def set_view(self, yaw):
        self.yaw, self.pitch, self.zoom = float(yaw), 0.0, 1.0
        self.redraw()

    def camera(self):
        """A projeção do quadro que está na tela (no tamanho do canvas)."""
        if self._last_prep is None:
            return None
        c = self.canvas
        return render.Camera(self._last_prep, max(c.winfo_width(), 32), max(c.winfo_height(), 32), self.yaw, self.pitch, self.zoom)

    def _press(self, e, mode):
        if mode == "yaw" and self.drag_hook is not None:
            try:
                if self.drag_hook.press(e):
                    self._hooked = True
                    self._drag = None
                    return
            except Exception:  # noqa: BLE001
                pass
        self._drag = (mode, e.x, e.y, self.yaw, self.pitch)

    def _motion(self, e):
        if self._hooked:
            self.drag_hook.motion(e)
            return
        if not self._drag or self.prep is None:
            return
        mode, x0, y0, yaw0, pitch0 = self._drag
        self.yaw = yaw0 - (e.x - x0) * 0.6
        if mode == "pitch" or abs(e.y - y0) > 4:
            self.pitch = max(-80.0, min(80.0, pitch0 + (e.y - y0) * 0.4))
        self.redraw(fast=True)

    def _release(self, e):
        if self._hooked:
            self._hooked = False
            try:
                self.drag_hook.release(e)
            except Exception:  # noqa: BLE001
                pass
        self._drag = None
        self.redraw()

    def _wheel(self, e):
        self.zoom = max(0.25, min(6.0, self.zoom * (1.12 if e.delta > 0 else 1 / 1.12)))
        self.redraw(fast=True)
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(250, self.redraw)

    def frame(self, w, h) -> Image.Image:
        prep = self._current_prep()
        self._last_prep = prep
        if self.scene is None and self.overlay_fn is not None:
            img, zbuf, cam = render.render(prep, w, h, self.yaw, self.pitch, self.zoom, self.wire.get(), self.bgc,
                                           self.tex.get(), extra=True, min_area=self.min_area)
            try:
                return self.overlay_fn(img, zbuf, cam)
            except Exception:  # noqa: BLE001
                return img
        if self.scene is not None and self.show_fx.get():
            img, zbuf, cam = render.render(prep, w, h, self.yaw, self.pitch, self.zoom, self.wire.get(), self.bgc,
                                           self.tex.get(), extra=True)
            try:
                return self.scene.overlay(img, zbuf, cam, self.t, self.show_hits.get())
            except Exception:  # noqa: BLE001  um efeito estranho não derruba a prévia
                return img
        return render.render(prep, w, h, self.yaw, self.pitch, self.zoom, self.wire.get(), self.bgc, self.tex.get(),
                             min_area=self.min_area)

    def redraw(self, fast: bool = False):
        c = self.canvas
        w, h = max(c.winfo_width(), 32), max(c.winfo_height(), 32)
        c.delete("all")
        if self.prep is None:
            c.create_text(w // 2, h // 2, text=getattr(self, "_message", "") or "Nada para mostrar",
                          fill=th.DIM, font=th.UI, width=w - 40, justify="center")
            return
        try:
            if fast:
                img = self.frame(max(w // 2, 16), max(h // 2, 16)).resize((w, h), Image.NEAREST)
            else:
                img = self.frame(w, h)
        except Exception as e:  # noqa: BLE001
            c.create_text(w // 2, h // 2, text=f"Não consegui desenhar: {e}", fill=th.ERR_SOFT, font=th.UI, width=w - 40)
            return
        self._photo = ImageTk.PhotoImage(img)
        c.create_image(0, 0, image=self._photo, anchor="nw")

    def save_png(self):
        if self.prep is None:
            return
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".png", filetypes=[("PNG", "*.png")], title="Salvar imagem")
        if p:
            self.frame(1024, 1280).save(p)


def _photo(rgba: np.ndarray | None, size: tuple[int, int] | None = None, bg=None):
    if rgba is None:
        return None
    img = Image.fromarray(rgba, "RGBA")
    if size:
        img = img.resize(size, Image.LANCZOS)
    if bg is not None:
        base = Image.new("RGBA", img.size, _hex(bg) + (255,))
        base.alpha_composite(img)
        img = base
    return ImageTk.PhotoImage(img)


# ======================================================== visualizador de arquivo
class IgbViewer:
    """Abre qualquer .igb: modelo 3D (skin, mannequin, acessório, HUD) e as imagens embutidas."""

    def __init__(self, host, path: str | None = None):
        self.host = host
        self.win = win = _toplevel(host, "Visualizador de IGB", 980, 760)
        th.dialog_header(win, "Visualizador de IGB  (skins, HUDs, mannequins, modelos)")
        top = tk.Frame(win, bg=th.BG)
        top.pack(fill="x", padx=12, pady=(8, 0))
        th.Button(top, text="Abrir .igb...", style="Accent.TButton", command=self.pick).pack(side="left")
        self.path_lbl = _lbl(win, "", "dim", th.UI_S, bg=th.BG)
        self.path_lbl.pack(fill="x", padx=12, pady=(4, 0))
        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=12, pady=10)
        self.view = ModelView(nb)
        self.view.on_delete = self.save_without
        self.view.delete_label = "Salvar cópia sem as desmarcadas..."
        nb.add(self.view, text="Modelo 3D")
        th.Button(top, text="Animações de...", command=self.pick_anims).pack(side="right")
        th.Button(top, text="Tamanho e posição...", command=self.transform).pack(side="right", padx=6)
        th.Button(top, text="Criar mannequin...", command=self.make_mannequin).pack(side="right")
        th.Button(top, text="Editar texturas...", command=lambda: getattr(self, "path", None) and IgbTexturesDialog(
            self.win, self.host, self.path, on_saved=lambda: self.open(self.path))).pack(side="right", padx=6)
        self.imgs = th.ScrollFrame(nb)
        nb.add(self.imgs, text="Imagens")
        self.nb = nb
        if path:
            self.open(path)
        else:
            self.view.set_model(None, "Abra um arquivo .igb (actors, hud, ui/models/mannequin, models...).")

    def pick_anims(self):
        if self.view.model is None or not anim.animatable(self.view.model):
            return messagebox.showinfo("Animações", "Abra primeiro uma skin (actors/<número>.igb) que tenha esqueleto.", parent=self.win)
        ps = filedialog.askopenfilenames(parent=self.win, title="Conjuntos de animação (actors/<set>.igb)",
                                         initialdir=os.path.dirname(self.path), filetypes=[("IGB", "*.igb")])
        if ps and not self.view.set_animations(core.read(self.path), list(ps)):
            messagebox.showinfo("Animações", "Não consegui ligar animações a este modelo.", parent=self.win)
        elif ps:
            self.anim_paths = list(ps)

    def make_mannequin(self):
        if not getattr(self, "path", None) or self.view.model is None or not anim.animatable(self.view.model):
            return messagebox.showinfo("Criar mannequin", "Abra uma skin com esqueleto (actors/<número>.igb).", parent=self.win)
        from .mannequin_ui import MannequinMaker
        try:
            MannequinMaker(self.host, skin_path=self.path)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Criar mannequin", str(e), parent=self.win)

    def transform(self):
        if not getattr(self, "path", None) or self.view.model is None:
            return messagebox.showinfo("Tamanho e posição", "Abra um .igb com modelo 3D primeiro.", parent=self.win)
        TransformDialog(self)

    def save_without(self, parts):
        p = filedialog.asksaveasfilename(parent=self.win, title="Salvar cópia sem as partes", defaultextension=".igb",
                                         filetypes=[("IGB", "*.igb")], initialfile=os.path.basename(self.path))
        if not p:
            return
        try:
            out = igb.remove_parts(core.read(self.path), parts)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Excluir partes", str(e), parent=self.win)
        if os.path.isfile(p) and self.host.proj.owns(p):
            core.write_file(self.host.proj, p, out)  # dentro do jogo: com backup
        else:
            with open(p, "wb") as f:
                f.write(out)
        self.open(p)

    def _export(self, rgba):
        p = filedialog.asksaveasfilename(parent=self.win, defaultextension=".png", filetypes=[("PNG", "*.png")],
                                         initialfile=os.path.splitext(os.path.basename(self.path))[0] + ".png")
        if p:
            Image.fromarray(rgba, "RGBA").save(p)

    def pick(self):
        start = os.path.join(self.host.proj.root, "actors")
        p = filedialog.askopenfilename(parent=self.win, title="Abrir IGB", initialdir=start if os.path.isdir(start) else None,
                                       filetypes=[("IGB", "*.igb"), ("Todos", "*.*")])
        if p:
            self.open(p)

    def open(self, path: str):
        self.path = path
        self.anim_paths = []
        self.path_lbl.configure(text=path)
        self.win.title(f"Visualizador de IGB - {os.path.basename(path)}")
        data = core.read(path)
        model, msg = None, ""
        try:
            model = igb.load_model(data)
        except Exception as e:  # noqa: BLE001
            msg = f"Sem modelo 3D para mostrar: {e}"
        self.view.set_model(model, msg)
        for w in self.imgs.inner.winfo_children():
            w.destroy()
        self._keep = []
        try:
            ims = igb.images(data)
        except Exception as e:  # noqa: BLE001
            ims = []
            _lbl(self.imgs.inner, f"Não consegui ler as imagens: {e}", "err", bg=th.BG).pack(anchor="w", padx=8, pady=8)
        extra = ""
        try:
            extra = "   ·   skin interna: " + igb.skin_identity(data)
        except Exception:
            pass
        for label, rgba in ims:
            h, w = rgba.shape[:2]
            k = min(1.0, 512 / max(w, h))
            ph = _photo(rgba, (max(1, int(w * k)), max(1, int(h * k))), th.SURFACE)
            self._keep.append(ph)
            box = tk.Frame(self.imgs.inner, bg=th.BG)
            box.pack(anchor="w", padx=8, pady=8)
            tk.Label(box, image=ph, bg=th.SURFACE).pack(anchor="w")
            row = tk.Frame(box, bg=th.BG)
            row.pack(anchor="w")
            _lbl(row, label, "dim", th.UI_S, bg=th.BG).pack(side="left")
            th.Button(row, text="Exportar PNG...", command=lambda a=rgba: self._export(a)).pack(side="left", padx=8)
        if not ims:
            _lbl(self.imgs.inner, "Nenhuma imagem embutida.", "dim", bg=th.BG).pack(anchor="w", padx=8, pady=8)
        self.path_lbl.configure(text=path + extra)
        self.nb.select(0 if model is not None else 1)


class TransformDialog:
    """Tamanho, giro e posição de um .igb aberto no visualizador (skin: só o tamanho, o esqueleto acompanha)."""

    def __init__(self, viewer: IgbViewer):
        from . import mannequin as MQ
        self.MQ = MQ
        self.v = viewer
        self.path = viewer.path
        self.data = core.read(self.path)
        r = igb.Reader(self.data)
        has_skel = anim.animatable(viewer.view.model) and bool(r.of_type("igSkeleton"))
        # mannequin com esqueleto (cópia da skin parada): pode girar e mover como qualquer malha parada
        self.static = tk.BooleanVar(value="ui/models/mannequin" in self.path.replace("\\", "/").lower())
        self.has_skel = has_skel
        self.skin = has_skel and not self.static.get()
        self.win = win = tk.Toplevel(viewer.win)
        win.title("Tamanho e posição - " + os.path.basename(self.path))
        win.configure(bg=th.BG)
        win.transient(viewer.win)
        _lbl(win, "TAMANHO E POSIÇÃO", "accent", th.UI_SB, bg=th.BG).pack(fill="x", padx=12, pady=(10, 2))
        note = ("Skin: só o tamanho (o esqueleto acompanha). As animações põem o quadril na altura original, então "
                "maior pode afundar os pés e menor pode flutuar; no jogo, o normal para o personagem é o scale_factor "
                "do herostat. Teste com 'Animações de...' depois da prévia." if self.skin else
                "Muda os vértices do arquivo: tamanho, giro em volta do eixo vertical e posição (unidades do jogo).")
        self.note = _lbl(win, note, "dim", th.UI_S, bg=th.BG, wraplength=th.px(420))
        self.note.pack(fill="x", padx=12)
        if has_skel:
            th.Check(win, text="É um mannequin (fica parado): liberar giro e posição, sem mexer no esqueleto",
                     variable=self.static, command=self._mode).pack(anchor="w", padx=12, pady=(6, 0))
        self._spins = {}
        g = tk.Frame(win, bg=th.BG)
        g.pack(fill="x", padx=12, pady=8)
        self.vars = {}
        rows = [("scale", "Tamanho (x)", "1.00", 0.05, 20, 0.05), ("yaw", "Girar (graus)", "0", -180, 180, 15),
                ("x", "Mover X", "0", -500, 500, 1), ("y", "Mover Y", "0", -500, 500, 1), ("z", "Mover Z", "0", -500, 500, 1)]
        for i, (k, label, val, lo, hi, step) in enumerate(rows):
            _lbl(g, label, bg=th.BG).grid(row=i, column=0, sticky="w", pady=2)
            v = tk.StringVar(value=val)
            sb = ttk.Spinbox(g, from_=lo, to=hi, increment=step, width=8, textvariable=v, command=self.preview)
            sb.grid(row=i, column=1, sticky="w", padx=8)
            sb.bind("<Return>", lambda e: self.preview())
            if self.skin and k != "scale":
                sb.configure(state="disabled")
            self.vars[k] = v
            self._spins[k] = sb
        self.info = _lbl(win, "", "dim", th.UI_S, bg=th.BG, wraplength=th.px(420))
        self.info.pack(fill="x", padx=12)
        if self.has_skel:
            self._mode()
        row = tk.Frame(win, bg=th.BG)
        row.pack(fill="x", padx=12, pady=10)
        th.Button(row, text="Prévia", command=self.preview).pack(side="left")
        th.Button(row, text="Desfazer prévia", command=self.reset).pack(side="left", padx=6)
        th.Button(row, text="Sobrescrever (com backup)", style="Accent.TButton", command=self.overwrite).pack(side="right")
        th.Button(row, text="Salvar cópia...", command=self.save_copy).pack(side="right", padx=6)
        self.out = None

    def _mode(self):
        self.skin = self.has_skel and not self.static.get()
        for k, sb in self._spins.items():
            if k != "scale":
                sb.configure(state="disabled" if self.skin else "normal")
        self.note.configure(text="Skin: só o tamanho (o esqueleto acompanha)." if self.skin else
                            "Mannequin: tamanho, giro e posição vão para os vértices; o esqueleto fica como está "
                            "(na pose de repouso ele não mexe em nada).")

    def params(self):
        def f(k, d):
            try:
                return float(self.vars[k].get().replace(",", "."))
            except ValueError:
                return d
        return f("scale", 1.0), f("yaw", 0.0), (f("x", 0.0), f("y", 0.0), f("z", 0.0))

    def build(self):
        sc, yaw, off = self.params()
        try:
            self.out, info = self.MQ.transform_igb(self.data, sc, yaw, off, static=not self.skin)
        except Exception as e:  # noqa: BLE001
            self.out = None
            self.info.configure(text=f"Não deu: {e}")
            return None
        m = igb.load_model(self.out)
        allp = np.concatenate([x.pos for x in m.meshes])
        lo, hi = allp.min(0), allp.max(0)
        self.info.configure(text=f"{info['vertices']} vértices · altura {hi[2] - lo[2]:.1f} · chão {lo[2]:.1f}"
                                 + ("  ·  esqueleto ajustado" if info["skeleton"] else ""))
        return m

    def preview(self):
        m = self.build()
        if m is None:
            return
        vw = self.v.view
        vw.set_model(m)
        if self.skin and self.v.anim_paths:
            vw.set_animations(self.out, self.v.anim_paths)
        self.v.path_lbl.configure(text=self.path + "   ·   PRÉVIA (ainda não gravado)")

    def reset(self):
        self.v.open(self.path)

    def _write(self, p):
        if self.v.host.proj.owns(p):
            core.write_file(self.v.host.proj, p, self.out)
        else:
            if os.path.isfile(p) and not os.path.isfile(p + ".bak"):
                import shutil
                shutil.copy2(p, p + ".bak")
            with open(p, "wb") as fh:
                fh.write(self.out)

    def overwrite(self):
        if self.build() is None:
            return
        if not messagebox.askyesno("Tamanho e posição", f"Gravar por cima de\n{self.path}?\n\nO original vai para os backups "
                                   "(ou fica ao lado como .bak, fora da pasta do jogo).", parent=self.win):
            return
        self._write(self.path)
        _after_change(self.v.host)
        self.v.open(self.path)
        self.win.destroy()

    def save_copy(self):
        if self.build() is None:
            return
        p = filedialog.asksaveasfilename(parent=self.win, title="Salvar cópia", defaultextension=".igb",
                                         initialfile=os.path.basename(self.path), filetypes=[("IGB", "*.igb")])
        if p:
            self._write(p)
            self.v.open(p)
            self.win.destroy()


# ============================================================== skins e HUDs
class CharacterWindow:
    """Trajes de um personagem: ver a skin em 3D, o HUD, renomear, trocar skin/HUD, adicionar e guardar trajes."""

    def __init__(self, host, name=None):
        """name: nome interno (herói do jogo selecionado), um Character de qualquer categoria, ou (ficha, nome)."""
        self.host = host
        self.proj = host.proj
        self.book = core.Book(host.proj, "herostat")
        self.win = win = _toplevel(host, "Skins e HUDs", 1280, 820)
        th.dialog_header(win, "Skins e HUDs do personagem")
        top = tk.Frame(win, bg=th.BG)
        top.pack(fill="x", padx=12, pady=(8, 4))
        _lbl(top, "Personagem:", bg=th.BG).pack(side="left")
        self.chars = []
        self.cb = extras.SearchCombo(top, width=58)
        self.cb.pack(side="left", padx=8)
        self.cb.bind("<<ComboboxSelected>>", lambda e: self._pick_char())
        self.cat_lbl = _lbl(top, "", "dim", th.UI_S, bg=th.BG)
        self.cat_lbl.pack(side="left", padx=6)
        th.Button(top, text="Verificar arquivos...", command=lambda: self.name and CheckWindow(host, self.name, self.book)).pack(side="right")
        th.Button(top, text="Abrir pasta actors", command=lambda: os.startfile(os.path.join(self.proj.root, "actors"))).pack(side="right", padx=6)
        body = tk.PanedWindow(win, orient="horizontal", bg=th.BG, sashwidth=6, borderwidth=0)
        body.pack(fill="both", expand=True, padx=12, pady=8)
        # esquerda: trajes
        left = tk.Frame(body, bg=th.PANEL)
        body.add(left, minsize=th.px(300), width=th.px(360))
        _lbl(left, "TRAJES", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(8, 4))
        f = tk.Frame(left, bg=th.PANEL)
        f.pack(fill="both", expand=True, padx=8)
        self.tv = ttk.Treeview(f, columns=("i", "nome", "skin"), show="headings", selectmode="browse", height=3)
        for c, t, w in (("i", "#", 34), ("nome", "Nome no jogo", 200), ("skin", "Skin", 70)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=th.px(w), stretch=c == "nome")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self.show())
        self.tv.bind("<Double-1>", lambda e: self.rename())
        th.tree_tooltips(self.tv)
        fl = th.Flow(left)
        fl.pack(fill="x", padx=8, pady=8)
        for t, cmd in (("Renomear...", self.rename), ("Trocar número da skin...", self.renumber), ("Trocar nome interno...", self.rename_internal),("Trocar skin...", self.replace_skin), ("Trocar HUD...", self.replace_hud),
                       ("Adicionar traje...", self.add), ("Importar de pacote de skins...", self.from_pack),
                       ("Guardar no guarda-roupa", self.remove),
                       ("Guarda-roupa...", self.restore), ("Ver mannequin", self.mannequin),
                       ("Criar mannequin (pose)...", self.make_mannequin),
                       ("Trocar tela de loading...", self.replace_loading),
                       ("Editar HUD no Editor de Imagem...", self.edit_hud), ("Editar loading no Editor de Imagem...", self.edit_loading),
                       ("Ícones dos poderes...", self.icons),
                       ("Texturas da skin...", self.textures), ("Modelos e acessórios...", self.models)):
            fl.add(th.Button(fl, text=t, command=cmd))
        self.hint = _lbl(left, "", "dim", th.UI_S, wraplength=th.px(330))
        self.hint.pack(fill="x", padx=10, pady=(0, 10))
        for w in (self.hint, fl):  # presos embaixo: a lista encolhe, os botões nunca somem
            w.pack_forget()
        self.hint.pack(side="bottom", fill="x", padx=10, pady=(0, 10))
        fl.pack(side="bottom", fill="x", padx=8, pady=8)
        # centro: 3D
        mid = tk.Frame(body, bg=th.BG)
        body.add(mid, minsize=th.px(360), width=th.px(560))
        self.view = ModelView(mid)
        self.view.on_delete = self.delete_parts
        self.view.pack(fill="both", expand=True)
        # direita: HUD
        right = tk.Frame(body, bg=th.PANEL)
        body.add(right, minsize=th.px(260), width=th.px(300))
        _lbl(right, "HUD (como no cartão)", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(8, 4))
        self.card = tk.Label(right, bg=th.SURFACE)
        self.card.pack(padx=10, anchor="w")
        _lbl(right, "Imagem inteira", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(12, 4))
        self.full = tk.Label(right, bg=th.SURFACE)
        self.full.pack(padx=10, anchor="w")
        self.hud_info = _lbl(right, "", "dim", th.UI_S, wraplength=th.px(270))
        self.hud_info.pack(fill="x", padx=10, pady=6)
        self.loading = tk.Label(right, bg=th.PANEL, cursor="hand2")
        self.loading.pack(padx=10, anchor="w")
        self.loading.bind("<Double-1>", lambda e: self._open_loading())
        self.name = None
        self.fill_chars(name)

    # ---- dados ----------------------------------------------------------------
    def _all_chars(self):
        return all_chars(self.host)

    def _all_chars_old(self):
        """Todos os personagens que o app conhece: heróis e NPCs do jogo, outros jogos, avulsos e criados."""
        out = []
        projs = []
        try:
            projs = list(self.host.all_projects())
        except Exception:
            projs = [self.host.proj]
        for p in projs:
            k = getattr(p, "kind", "jogo")
            main = p is self.host.proj
            cat = "Jogo" if main else {"avulso": f"Avulso: {p.label}", "criado": "Criado"}.get(k, f"Outro jogo: {p.label}")
            for c in p.characters:
                if (c.name or "").lower() in core.RESERVED:
                    continue
                out.append((f"{c.display}   ({c.name})   ·   {cat}", c, cat))
            if k == "jogo":
                try:
                    for c in p.npcs():
                        out.append((f"{c.display}   ({c.name})   ·   NPC{'' if main else ' - ' + p.label}", c, "NPC" if main else f"NPC - {p.label}"))
                except Exception:
                    pass
        return out

    def fill_chars(self, select=None):
        self.chars = self._all_chars()
        self.cb.set_values([c[0] for c in self.chars])
        idx = -1
        if select is not None and not isinstance(select, str):  # Character
            idx = next((i for i, c in enumerate(self.chars) if c[1] is select), -1)
            if idx < 0:
                idx = next((i for i, c in enumerate(self.chars) if c[1].name.lower() == select.name.lower()
                            and c[1].proj is select.proj and getattr(c[1], "is_npc", False) == getattr(select, "is_npc", False)), -1)
        if idx < 0:
            want = (select if isinstance(select, str) else self.name) or ""
            idx = next((i for i, c in enumerate(self.chars) if c[1].name.lower() == want.lower() and c[2] == "Jogo"), -1)
            if idx < 0:
                idx = next((i for i, c in enumerate(self.chars) if c[1].name.lower() == want.lower()), 0 if self.chars else -1)
        if idx >= 0:
            self.cb.current(idx)
            self._pick_char()

    def _pick_char(self):
        i = self.cb.current()
        if not (0 <= i < len(self.chars)):
            return
        label, ch, cat = self.chars[i]
        self.book = core.book_for(ch)
        self.proj = self.book.proj
        kind = {"herostat": "herostat", "npcstat": "npcstat", "snippet": "herostat do mod", "fixo": "sem herostat"}[self.book.kind]
        self.cat_lbl.configure(text=f"{kind}" + ("" if self.book.writable else " · só leitura"))
        tip = f"{cat}\n{self.book.label}\nArquivos em: {self.proj.root}"
        self._cat_tip = tip + ("" if self.book.writable else "\n\n" + self.book.why_readonly())
        if not getattr(self, "_tip_bound", False):
            th.tooltip(self.cat_lbl, lambda: self._cat_tip)
            self._tip_bound = True
        self._anim_cache = None
        self.load(ch.name)

    def stats(self):
        try:
            return core.hero(self.book.root(), self.name)
        except Exception:  # noqa: BLE001
            return None

    def load(self, name: str, keep: int | None = None):
        self.name = name
        s = self.stats()
        self.win.title(f"Skins e HUDs - {s.get('charactername', name) if s is not None else name}")
        self.tv.delete(*self.tv.get_children())
        if s is None:
            return
        for c in core.costumes(s):
            self.tv.insert("", "end", iid=str(c[0]), values=(c[0], c[2] or ("Original" if c[0] == 1 else f"Alternativo {c[0]}"), c[1]))
        wr = core.wardrobe(name)
        self.hint.configure(text=(f"{len(wr)} traje(s) no guarda-roupa.  " if wr else "")
                            + "Duplo clique renomeia. Trocar HUD aceita PNG/JPG (vira o HUD atual com a imagem nova) ou um HUD .igb pronto.")
        items = self.tv.get_children()
        if items:
            sel = str(keep) if keep is not None and str(keep) in items else items[0]
            self.tv.selection_set(sel)
            self.tv.see(sel)

    def current(self):
        sel = self.tv.selection()
        s = self.stats()
        if not sel or s is None:
            return None
        return next((c for c in core.costumes(s) if str(c[0]) == sel[0]), None)

    def show(self):
        c = self.current()
        if c is None:
            return
        self.win.configure(cursor="watch")
        self.win.update_idletasks()
        try:
            sp = core.skin_path(self.proj, c[1])
            data = core.read(sp)
            if data is None:
                self.view.set_model(None, f"Skin não encontrada: actors/{c[1]}.igb")
            else:
                try:
                    self.view.set_model(igb.load_model(data))
                    if not getattr(self, "_anim_cache", None) or self._anim_cache[0] != self.name:
                        self._anim_cache = (self.name, core.anim_sets(self.book, self.name), core.anim_labels(self.book, self.name))
                    self.view.set_animations(data, self._anim_cache[1], self._anim_cache[2])
                except Exception as e:  # noqa: BLE001
                    self.view.set_model(None, f"Não consegui abrir a skin {c[1]}: {e}")
            hp = core.hud_path(self.proj, self.name, c[1])
            hd = core.read(hp)
            self._imgs = []
            if hd is None:
                self.card.configure(image="", text="sem HUD", fg=th.DIM, width=20, height=6)
                self.full.configure(image="", text="")
                self.hud_info.configure(text=f"Não encontrado: {self.proj.rel(hp)}")
            else:
                try:
                    full = igb.hud_portrait(hd)
                    a = _photo(igb.card_crop(full, 144, 118), (th.px(176), th.px(144)))
                    h, w = full.shape[:2]
                    k = th.px(176) / max(w, h)
                    b = _photo(full, (max(1, int(w * k)), max(1, int(h * k))), th.SURFACE)
                    self._imgs += [a, b]
                    self.card.configure(image=a, text="")
                    self.full.configure(image=b, text="")
                    self.hud_info.configure(text=f"{self.proj.rel(hp)}  ·  {w}x{h}")
                except Exception as e:  # noqa: BLE001
                    self.card.configure(image="", text="?", fg=th.ERR_SOFT)
                    self.full.configure(image="", text="")
                    self.hud_info.configure(text=f"{self.proj.rel(hp)}\nNão consegui ler: {e}")
            lp = core.loading_path(self.proj, c[1])
            self.loading.configure(image="", text="")
            if lp:
                try:
                    rgba = core.loading_image(lp)
                    if rgba is not None:
                        h, w = rgba.shape[:2]
                        k = th.px(270) / max(w, h)
                        ph = _photo(rgba, (max(1, int(w * k)), max(1, int(h * k))))
                        self._imgs.append(ph)
                        self.loading.configure(image=ph)
                except Exception:
                    pass
        finally:
            self.win.configure(cursor="")

    # ---- ações ----------------------------------------------------------------
    def _need(self):
        c = self.current()
        if c is None:
            messagebox.showinfo("Skins e HUDs", "Escolha um traje na lista.", parent=self.win)
        return c

    def _done(self, msg, keep=None):
        _after_change(self.host)
        self.load(self.name, keep)
        try:
            self.host.status(msg)
        except Exception:
            pass

    def rename(self):
        c = self._need()
        if c is None or _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
            return
        new = simpledialog.askstring("Renomear traje", f"Nome do traje {c[0]} (aparece no jogo):",
                                     initialvalue=c[2], parent=self.win)
        if new is None:
            return
        if _guard(self.win, "Renomear traje", core.rename_costume, self.book, self.name, c[0], new):
            self._done(f"Traje {c[0]} renomeado para '{new.strip()}' (herostat salvo com backup)", c[0])

    def rename_internal(self):
        """Troca o nome interno do personagem (herostat 'name', pacotes, .chrb e spawners)."""
        if self.stats() is None or _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
            return
        new = simpledialog.askstring(
            "Trocar nome interno",
            f"Nome interno atual: {self.name}\n\nNovo nome interno (letras, números e _, sem espaço).\n"
            "Muda o herostat, os pacotes <nome>_<skin>.pkgb e as referências nos mapas.\n"
            "Powerstyle, talentos, entidades, ícones e animações ficam como estão.",
            initialvalue=self.name, parent=self.win)
        if not new or new.strip() == self.name:
            return
        res = _guard(self.win, "Trocar nome interno", core.rename_internal, self.book, self.name, new.strip())
        if res:
            messagebox.showinfo("Trocar nome interno", "\n".join(res), parent=self.win)
            _after_change(self.host)
            try:
                self.fill_chars(new.strip())
            except Exception:  # noqa: BLE001
                self.load(new.strip())

    def renumber(self):
        """Troca o número das skins (ex.: 25501 -> 25551) renomeando skin, HUD, loading, pacotes e herostat."""
        s = self.stats()
        if s is None or _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
            return
        cs = core.costumes(s)
        if not cs:
            return
        d = tk.Toplevel(self.win)
        d.title("Trocar número da skin")
        d.configure(bg=th.PANEL)
        d.transient(self.win)
        _lbl(d, "Digite o número novo de cada traje. Skin (.igb e nome interno), HUD, tela de loading,\n"
                "pacotes, referências em mapas e o herostat são atualizados juntos (com backup).",
             "dim", th.UI_S).grid(row=0, column=0, columnspan=4, sticky="w", padx=10, pady=(10, 6))
        pre = tk.StringVar(value=cs[0][1][:-2])
        _lbl(d, "Número do personagem (prefixo):", "", th.UI_S).grid(row=1, column=0, columnspan=2, sticky="w", padx=10)
        pe = ttk.Entry(d, textvariable=pre, width=10)
        pe.grid(row=1, column=2, sticky="w", pady=4)
        vars_ = {}
        for r, (i, sid, nm) in enumerate(cs, start=2):
            _lbl(d, f"Traje {i}", "", th.UI_S).grid(row=r, column=0, sticky="w", padx=10)
            _lbl(d, nm or ("Original" if i == 1 else f"Alternativo {i}"), "dim", th.UI_S).grid(row=r, column=1, sticky="w", padx=6)
            _lbl(d, f"{sid}  →", "", th.UI_S).grid(row=r, column=2, sticky="e", padx=6)
            v = tk.StringVar(value=sid)
            ttk.Entry(d, textvariable=v, width=10).grid(row=r, column=3, sticky="w", padx=(0, 10), pady=2)
            vars_[i] = v

        def apply_prefix(*_):
            p = pre.get().strip()
            if p.isdigit():
                for i, v in vars_.items():
                    cur = v.get().strip()
                    v.set(p + (cur[-2:] if len(cur) >= 2 else ""))
        pe.bind("<Return>", apply_prefix)
        pe.bind("<FocusOut>", apply_prefix)

        def ok():
            mapping = {i: v.get().strip() for i, v in vars_.items()}
            plan = _guard(d, "Trocar número da skin", core.renumber_plan, self.proj, self.name, s, mapping)
            if not plan or not messagebox.askyesno("Trocar número da skin", "Confirmar?\n\n" + "\n".join(plan), parent=d):
                return
            res = _guard(d, "Trocar número da skin", core.renumber_costumes, self.book, self.name, mapping)
            if res:
                d.destroy()
                messagebox.showinfo("Trocar número da skin", "\n".join(res), parent=self.win)
                self._done("Números das skins trocados (com backup)")
        fl = th.Flow(d)
        fl.grid(row=len(cs) + 2, column=0, columnspan=4, sticky="e", padx=10, pady=10)
        fl.add(th.Button(fl, text="Trocar", command=ok))
        fl.add(th.Button(fl, text="Cancelar", command=d.destroy))

    def replace_skin(self):
        c = self._need()
        if c is None:
            return
        p = filedialog.askopenfilename(parent=self.win, title=f"Skin nova para o traje {c[0]} ({c[1]})", filetypes=[("Skin IGB", "*.igb")],
                                       initialdir=th.default_dir("skins"))
        if not p:
            return
        owners = core.used_skins(self.proj, self.name).get(c[1])
        if not messagebox.askyesno("Trocar skin", f"actors/{c[1]}.igb vai ser substituído por:\n{p}\n\n"
                                   "O nome interno da skin é ajustado para o número do traje. O arquivo atual vai para os backups."
                                   + (f"\n\nATENÇÃO: este número também é usado por {', '.join(owners)}." if owners else ""), parent=self.win):
            return
        if _guard(self.win, "Trocar skin", core.replace_skin, self.book, self.name, c[0], core.read(p)):
            self._done(f"Skin do traje {c[0]} trocada ({c[1]})", c[0])

    def _hud_source(self, title):
        p = filedialog.askopenfilename(parent=self.win, title=title, filetypes=IMG_TYPES, initialdir=th.default_dir("huds"))
        if not p:
            return None
        if p.lower().endswith(".igb"):
            return core.read(p)
        try:
            img = Image.open(p)
            img.load()
            return img
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(title, f"Não consegui abrir a imagem: {e}", parent=self.win)
            return None

    def replace_hud(self):
        c = self._need()
        if c is None:
            return
        src = self._hud_source(f"HUD novo para o traje {c[0]} ({c[1]})")
        if src is None:
            return
        if _guard(self.win, "Trocar HUD", core.replace_hud, self.book, self.name, c[0], src):
            self._done(f"HUD do traje {c[0]} trocado (hud/hud_head_{c[1]}.igb)", c[0])

    def add(self):
        s = self.stats()
        if s is None or _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
            return
        idx = core.next_costume_index(s)
        if not idx:
            return messagebox.showinfo("Adicionar traje", "Este personagem já tem 6 trajes. Troque a skin de um deles ou guarde um no guarda-roupa.",
                                       parent=self.win)
        target = core.free_skin(self.proj, s)
        if not target:
            return messagebox.showerror("Adicionar traje", "Não há número de skin livre na faixa deste personagem.", parent=self.win)
        tpl = self.current() or core.costumes(s)[0]
        p = filedialog.askopenfilename(parent=self.win, title=f"Skin do traje novo ({target})", filetypes=[("Skin IGB", "*.igb")],
                                       initialdir=th.default_dir("skins"))
        if not p:
            return
        name = simpledialog.askstring("Adicionar traje", "Nome do traje novo (aparece no jogo):", parent=self.win)
        if not name:
            return
        hud = None
        if messagebox.askyesno("Adicionar traje", "Escolher um HUD para o traje novo?\n\n"
                               f"Não = usa o HUD do traje {tpl[0]} ({tpl[2] or tpl[1]}).", parent=self.win):
            hud = self._hud_source("HUD do traje novo")
            if hud is None:
                return
        r = _guard(self.win, "Adicionar traje", core.add_costume, self.book, self.name, tpl[0], name, core.read(p), hud)
        if r:
            self._done(f"Traje {r[0]} '{name}' criado com a skin {r[1]} (pacotes copiados do traje {tpl[0]})", r[0])

    def from_pack(self):
        if self.stats() is None or _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
            return
        SkinPackDialog(self, keep=(self.current() or (1,))[0])

    def remove(self):
        c = self._need()
        if c is None or _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
            return
        if not messagebox.askyesno("Guarda-roupa", f"Tirar o traje {c[0]} '{c[2]}' ({c[1]}) do personagem?\n\n"
                                   "Os arquivos continuam no jogo e uma cópia fica no guarda-roupa; dá para devolver depois.",
                                   parent=self.win):
            return
        if _guard(self.win, "Guarda-roupa", core.remove_costume, self.book, self.name, c[0]):
            self._done(f"Traje {c[1]} foi para o guarda-roupa")

    def restore(self):
        items = core.wardrobe(self.name)
        if not items:
            return messagebox.showinfo("Guarda-roupa", "O guarda-roupa deste personagem está vazio.", parent=self.win)
        d = _toplevel(self.win, "Guarda-roupa", 520, 360)
        d.transient(self.win)
        lb = tk.Listbox(d, bg=th.BG, fg=th.FG, selectbackground=th.SEL, font=th.UI, borderwidth=0, highlightthickness=0)
        lb.pack(fill="both", expand=True, padx=12, pady=12)
        for e in items:
            lb.insert("end", f"{e.get('name')}   (skin {e.get('skin')}, guardado em {e.get('when')})")
        lb.selection_set(0)
        res = {}
        b = tk.Frame(d, bg=th.BG)
        b.pack(fill="x", padx=12, pady=(0, 12))
        th.Button(b, text="Cancelar", command=d.destroy).pack(side="right")
        th.Button(b, text="Devolver ao personagem", style="Accent.TButton",
                  command=lambda: (res.update(i=lb.curselection()), d.destroy())).pack(side="right", padx=8)
        d.grab_set()
        self.win.wait_window(d)
        if not res.get("i"):
            return
        e = items[res["i"][0]]
        idx = _guard(self.win, "Guarda-roupa", core.restore_costume, self.book, self.name, e)
        if idx:
            self._done(f"Traje '{e.get('name')}' devolvido como traje {idx}", idx)

    def delete_parts(self, parts):
        c = self._need()
        if c is None:
            return
        owners = core.used_skins(self.proj, self.name).get(c[1])
        if not messagebox.askyesno("Excluir partes", f"Excluir do traje {c[0]} (actors/{c[1]}.igb):\n  " + "\n  ".join(parts)
                                   + "\n\nSó a malha dessas partes deixa de ser desenhada; ossos e animações não mudam. "
                                   "O arquivo atual vai para os backups."
                                   + (f"\n\nATENÇÃO: esta skin também é usada por {', '.join(owners)}." if owners else ""),
                                   parent=self.win):
            return
        if _guard(self.win, "Excluir partes", core.remove_skin_parts, self.book, self.name, c[0], parts):
            self._done(f"Partes excluídas do traje {c[0]}: {', '.join(parts)}", c[0])

    def models(self):
        s = self.stats()
        if s is not None:
            ModelsDialog(self, s)

    def textures(self):
        c = self._need()
        if c is not None:
            SkinTexturesDialog(self, c)

    def _open_loading(self):
        c = self.current()
        p = core.loading_path(self.proj, c[1]) if c else None
        if p and p.lower().endswith(".igb"):
            IgbViewer(self.host, p).nb.select(1)
        elif p:
            os.startfile(p)

    def replace_loading(self):
        c = self._need()
        if c is None:
            return
        p = filedialog.askopenfilename(parent=self.win, title=f"Tela de loading do traje {c[0]} ({c[1]})",
                                       filetypes=[("Imagem", "*.png;*.jpg;*.jpeg")])
        if not p:
            return
        try:
            img = Image.open(p)
            img.load()
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Tela de loading", f"Não consegui abrir a imagem: {e}", parent=self.win)
        cur = core.loading_path(self.proj, c[1])
        if not cur and not messagebox.askyesno("Tela de loading", f"O traje {c[1]} ainda não tem tela de loading. Criar "
                                               f"textures/loading/{c[1]}.igb (no formato das outras telas do jogo)?", parent=self.win):
            return
        dst = _guard(self.win, "Tela de loading", core.replace_loading, self.book, self.name, c[1], img)
        if dst:
            self._done(f"Tela de loading do traje {c[0]} gravada: {self.proj.rel(dst)} (a imagem é recortada para 2:1)", c[0])

    def edit_hud(self):
        """HUD do traje no Editor de Imagem; 'Aplicar no HUD' grava de volta (com backup)."""
        c = self._need()
        if c is None:
            return
        hd = core.read(core.hud_path(self.proj, self.name, c[1]))
        img = None
        if hd is not None:
            try:
                img = igb.hud_portrait(hd)
            except Exception as e:  # noqa: BLE001
                return messagebox.showerror("Editar HUD", f"Não consegui ler o HUD atual: {e}", parent=self.win)
        name, idx, skin = self.name, c[0], c[1]

        def apply(im):
            if not messagebox.askyesno("Editar HUD", f"Gravar esta imagem como HUD do traje {idx} ({skin}) de {name}?" + chr(10) * 2 +
                                       "O HUD atual vai para os backups.", parent=self.win):
                return False
            if _guard(self.win, "Trocar HUD", core.replace_hud, self.book, name, idx, im) is None:
                return False
            self._done(f"HUD do traje {idx} trocado pelo Editor de Imagem (hud/hud_head_{skin}.igb)", idx)
        _edit_in_editor(self.host, self.win, img, f"HUD {skin} ({name})", apply, "Aplicar no HUD do jogo",
                        preset="HUD do personagem (256 x 256)")

    def edit_loading(self):
        c = self._need()
        if c is None:
            return
        lp = core.loading_path(self.proj, c[1])
        img = None
        if lp:
            try:
                img = core.loading_image(lp)
            except Exception as e:  # noqa: BLE001
                return messagebox.showerror("Editar loading", f"Não consegui ler a tela de loading: {e}", parent=self.win)
        name, idx, skin = self.name, c[0], c[1]

        def apply(im):
            if not messagebox.askyesno("Editar loading", f"Gravar esta imagem como tela de loading do traje {idx} ({skin})?" + chr(10) * 2 +
                                       "A atual (se houver) vai para os backups; a imagem é recortada para 2:1.", parent=self.win):
                return False
            dst = _guard(self.win, "Tela de loading", core.replace_loading, self.book, name, skin, im)
            if not dst:
                return False
            self._done(f"Tela de loading do traje {idx} gravada pelo Editor de Imagem: {self.proj.rel(dst)}", idx)
        _edit_in_editor(self.host, self.win, img, f"Loading {skin} ({name})", apply, "Aplicar na tela de loading",
                        preset="Tela de loading (1024 x 512)")

    def icons(self):
        s = self.stats()
        if s is not None:
            IconsDialog(self.host, self.name, self.book)

    def make_mannequin(self):
        if self.stats() is None:
            return
        from .mannequin_ui import MannequinMaker
        try:
            MannequinMaker(self.host, self.book, self.name)
        except core.GalleryError as e:
            messagebox.showinfo("Criar mannequin", str(e), parent=self.win)

    def mannequin(self):
        s = self.stats()
        if s is None:
            return
        p = core.mannequin_path(self.proj, s)
        if not p or not os.path.isfile(p):
            return messagebox.showinfo("Mannequin", f"Mannequin não encontrado: {self.proj.rel(p) if p else '-'}", parent=self.win)
        IgbViewer(self.host, p)


# ============================================================ texturas da skin
class SkinTexturesDialog:
    """Texturas embutidas na skin do traje: exporta em PNG para editar e carrega a versão editada por cima
    (mesmo tamanho e formato do arquivo, com mipmaps refeitos), como no HUD."""

    def __init__(self, owner: CharacterWindow, costume):
        self.owner = owner
        self.proj = owner.proj
        self.c = costume
        self.path = core.skin_path(self.proj, costume[1])
        self.win = win = _toplevel(owner.win, f"Texturas da skin {costume[1]}", 900, 640)
        win.transient(owner.win)
        th.dialog_header(win, f"Texturas da skin - traje {costume[0]} ({costume[1]})")
        _lbl(win, "Exporte, edite no seu editor de imagem (mantenha o mesmo tamanho e o desenho no mesmo lugar) e carregue por cima. "
                  "A imagem é ajustada ao tamanho que está no arquivo; o arquivo atual vai para os backups.",
             "dim", th.UI_S, bg=th.BG, wraplength=th.px(860)).pack(fill="x", padx=12, pady=(8, 0))
        b = tk.Frame(win, bg=th.BG)
        b.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
        th.Button(b, text="Exportar todas para uma pasta...", command=self.export_all).pack(side="left")
        th.Button(b, text="Fechar", command=win.destroy).pack(side="right")
        self.area = th.ScrollFrame(win)
        self.area.pack(fill="both", expand=True, padx=12, pady=8)
        self.load()

    def load(self):
        for w in self.area.inner.winfo_children():
            w.destroy()
        self._ph = []
        data = core.read(self.path)
        if data is None:
            _lbl(self.area.inner, f"Skin não encontrada: {self.proj.rel(self.path)}", "err", bg=th.BG).pack(anchor="w")
            self.texs = []
            return
        try:
            self.texs = igb.skin_textures(data)
        except Exception as e:  # noqa: BLE001
            _lbl(self.area.inner, f"Não consegui ler as texturas: {e}", "err", bg=th.BG).pack(anchor="w")
            self.texs = []
            return
        if not self.texs:
            _lbl(self.area.inner, "Esta skin não tem texturas embutidas.", "dim", bg=th.BG).pack(anchor="w")
        for t in self.texs:
            row = tk.Frame(self.area.inner, bg=th.PANEL)
            row.pack(fill="x", pady=4)
            if t["rgba"] is not None:
                k = th.px(160) / max(t["w"], t["h"])
                ph = _photo(t["rgba"], (max(1, int(t["w"] * k)), max(1, int(t["h"] * k))), th.SURFACE)
                self._ph.append(ph)
                tk.Label(row, image=ph, bg=th.SURFACE).pack(side="left", padx=8, pady=8)
            box = tk.Frame(row, bg=th.PANEL)
            box.pack(side="left", fill="both", expand=True, padx=8, pady=8)
            fmt = {13: "DXT1", 14: "DXT1", 15: "DXT3", 16: "DXT5", 7: "RGBA", 5: "RGB", 65536: "paleta 256", 65537: "paleta 16"}.get(t["fmt"], str(t["fmt"]))
            _lbl(box, f"Textura {t['n']}  ·  {t['w']}x{t['h']}  ·  {fmt}", "strong", th.UI_B).pack(anchor="w")
            if t["err"]:
                _lbl(box, t["err"], "err", th.UI_S).pack(anchor="w")
            fl = tk.Frame(box, bg=th.PANEL)
            fl.pack(anchor="w", pady=6)
            th.Button(fl, text="Exportar PNG...", command=lambda t=t: self.export(t)).pack(side="left")
            th.Button(fl, text="Carregar PNG por cima...", style="Accent.TButton",
                      command=lambda t=t: self.replace(t)).pack(side="left", padx=8)
            if t["rgba"] is not None:
                th.Button(fl, text="Editar no Editor de Imagem...", command=lambda t=t: _edit_in_editor(
                    getattr(self, "host", None) or getattr(getattr(self, "owner", None), "host", None), self.win, t["rgba"], self._fname(t), lambda im, t=t: self.replace(t, im),
                    "Aplicar na textura")).pack(side="left")

    def _fname(self, t):
        return f"{self.c[1]}_textura{t['n']}.png"

    def export(self, t):
        if t["rgba"] is None:
            return
        p = filedialog.asksaveasfilename(parent=self.win, defaultextension=".png", filetypes=[("PNG", "*.png")], initialfile=self._fname(t))
        if p:
            Image.fromarray(t["rgba"], "RGBA").save(p)

    def export_all(self):
        d = filedialog.askdirectory(parent=self.win, title="Pasta para as texturas")
        if not d:
            return
        n = 0
        for t in self.texs:
            if t["rgba"] is not None:
                Image.fromarray(t["rgba"], "RGBA").save(os.path.join(d, self._fname(t)))
                n += 1
        messagebox.showinfo("Texturas", f"{n} textura(s) exportada(s) para:\n{d}", parent=self.win)

    def replace(self, t, img=None):
        if img is None:
            p = filedialog.askopenfilename(parent=self.win, title=f"Textura {t['n']} editada", filetypes=[("Imagem", "*.png;*.jpg;*.jpeg")])
            if not p:
                return
            try:
                img = Image.open(p)
                img.load()
            except Exception as e:  # noqa: BLE001
                return messagebox.showerror("Texturas", f"Não consegui abrir a imagem: {e}", parent=self.win)
        if img.size != (t["w"], t["h"]) and not messagebox.askyesno(
                "Texturas", f"A imagem tem {img.size[0]}x{img.size[1]} e a textura {t['w']}x{t['h']}. Ajustar ao tamanho da textura?",
                parent=self.win):
            return
        owners = core.used_skins(self.proj, self.owner.name).get(self.c[1])
        if owners and not messagebox.askyesno("Texturas", f"Esta skin também é usada por {', '.join(owners)}. Continuar?", parent=self.win):
            return
        if _guard(self.win, "Texturas", core.replace_skin_texture, self.owner.book, self.owner.name, self.c[0], t["n"], img):
            self.load()
            self.owner._done(f"Textura {t['n']} da skin {self.c[1]} trocada", self.c[0])


# ============================================================ texturas de qualquer IGB
class IgbTexturesDialog:
    """Texturas embutidas em qualquer .igb (acessório/BoltOn, model, mannequin, efeito...): exportar e carregar por cima."""

    def __init__(self, parent, host, path: str, on_saved=None):
        self.host = host
        self.path = path
        self.on_saved = on_saved
        self.proj = None
        try:
            for p in host.all_projects():
                if p.owns(path):
                    self.proj = p
                    break
        except Exception:
            self.proj = host.proj if host.proj.owns(path) else None
        self.win = win = _toplevel(parent, f"Texturas - {os.path.basename(path)}", 900, 640)
        th.dialog_header(win, f"Texturas de {os.path.basename(path)}")
        where = self.proj.rel(path) if self.proj else path
        _lbl(win, f"{where}\nExporte, edite no seu editor de imagem e carregue por cima (mesmo tamanho e formato; as versões menores "
                  "da textura são refeitas). O arquivo atual vai para os backups" + ("." if self.proj else " (cópia .bak ao lado)."),
             "dim", th.UI_S, bg=th.BG, wraplength=th.px(860)).pack(fill="x", padx=12, pady=(8, 0))
        b = tk.Frame(win, bg=th.BG)
        b.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
        th.Button(b, text="Exportar todas para uma pasta...", command=self.export_all).pack(side="left")
        th.Button(b, text="Ver em 3D", command=lambda: IgbViewer(self.host, self.path)).pack(side="left", padx=8)
        th.Button(b, text="Fechar", command=win.destroy).pack(side="right")
        self.area = th.ScrollFrame(win)
        self.area.pack(fill="both", expand=True, padx=12, pady=8)
        self.load()

    def load(self):
        for w in self.area.inner.winfo_children():
            w.destroy()
        self._ph = []
        data = core.read(self.path)
        try:
            self.flip = igb.stored_upside_down(data, self.path)
            self.texs = igb.skin_textures(data, flip=self.flip)
        except Exception as e:  # noqa: BLE001
            self.texs = []
            _lbl(self.area.inner, f"Não consegui ler as texturas: {e}", "err", bg=th.BG).pack(anchor="w")
            return
        if not self.texs:
            _lbl(self.area.inner, "Este arquivo não tem textura embutida (a cor vem do material ou de outro arquivo).",
                 "dim", bg=th.BG).pack(anchor="w")
        for t in self.texs:
            row = tk.Frame(self.area.inner, bg=th.PANEL)
            row.pack(fill="x", pady=4)
            if t["rgba"] is not None:
                k = th.px(160) / max(t["w"], t["h"])
                ph = _photo(t["rgba"], (max(1, int(t["w"] * k)), max(1, int(t["h"] * k))), th.SURFACE)
                self._ph.append(ph)
                tk.Label(row, image=ph, bg=th.SURFACE).pack(side="left", padx=8, pady=8)
            box = tk.Frame(row, bg=th.PANEL)
            box.pack(side="left", fill="both", expand=True, padx=8, pady=8)
            fmt = {13: "DXT1", 14: "DXT1", 15: "DXT3", 16: "DXT5", 7: "RGBA", 5: "RGB", 65536: "paleta 256", 65537: "paleta 16"}.get(t["fmt"], str(t["fmt"]))
            _lbl(box, f"Textura {t['n']}  ·  {t['w']}x{t['h']}  ·  {fmt}" + (f"  ·  {t['label']}" if t["label"] and not t["label"].startswith("textura") else ""),
                 "strong", th.UI_B).pack(anchor="w")
            if t["err"]:
                _lbl(box, t["err"], "err", th.UI_S).pack(anchor="w")
            fl = tk.Frame(box, bg=th.PANEL)
            fl.pack(anchor="w", pady=6)
            th.Button(fl, text="Exportar PNG...", command=lambda t=t: self.export(t)).pack(side="left")
            th.Button(fl, text="Carregar PNG por cima...", style="Accent.TButton",
                      command=lambda t=t: self.replace(t)).pack(side="left", padx=8)
            if t["rgba"] is not None:
                th.Button(fl, text="Editar no Editor de Imagem...", command=lambda t=t: _edit_in_editor(
                    getattr(self, "host", None) or getattr(getattr(self, "owner", None), "host", None), self.win, t["rgba"], self._fname(t), lambda im, t=t: self.replace(t, im),
                    "Aplicar na textura")).pack(side="left")

    def _fname(self, t):
        return f"{os.path.splitext(os.path.basename(self.path))[0]}_textura{t['n']}.png"

    def export(self, t):
        if t["rgba"] is None:
            return
        p = filedialog.asksaveasfilename(parent=self.win, defaultextension=".png", filetypes=[("PNG", "*.png")], initialfile=self._fname(t))
        if p:
            Image.fromarray(t["rgba"], "RGBA").save(p)

    def export_all(self):
        d = filedialog.askdirectory(parent=self.win, title="Pasta para as texturas")
        if not d:
            return
        n = 0
        for t in self.texs:
            if t["rgba"] is not None:
                Image.fromarray(t["rgba"], "RGBA").save(os.path.join(d, self._fname(t)))
                n += 1
        messagebox.showinfo("Texturas", f"{n} textura(s) exportada(s) para:\n{d}", parent=self.win)

    def replace(self, t, img=None):
        if img is None:
            p = filedialog.askopenfilename(parent=self.win, title=f"Textura {t['n']} editada", filetypes=[("Imagem", "*.png;*.jpg;*.jpeg")])
            if not p:
                return
            try:
                img = Image.open(p)
                img.load()
            except Exception as e:  # noqa: BLE001
                return messagebox.showerror("Texturas", f"Não consegui abrir a imagem: {e}", parent=self.win)
        if img.size != (t["w"], t["h"]) and not messagebox.askyesno(
                "Texturas", f"A imagem tem {img.size[0]}x{img.size[1]} e a textura {t['w']}x{t['h']}. Ajustar ao tamanho da textura?",
                parent=self.win):
            return
        if _guard(self.win, "Texturas", core.replace_igb_texture, self.proj, self.path, t["n"], img):
            self.load()
            try:
                self.host.status(f"Textura {t['n']} de {os.path.basename(self.path)} trocada (backup do anterior)")
            except Exception:
                pass
            if self.on_saved:
                try:
                    self.on_saved()
                except Exception:
                    pass


class ModelsDialog:
    """Modelos ligados ao personagem (mannequin, acessórios BoltOn, models dos pacotes): ver em 3D e editar texturas."""

    def __init__(self, owner, stats):
        self.owner = owner
        self.host = owner.host
        self.proj = owner.proj
        self.win = win = _toplevel(owner.win, "Modelos e acessórios", 820, 460)
        win.transient(owner.win)
        th.dialog_header(win, f"Modelos e acessórios - {stats.get('charactername', stats.get('name'))}")
        f = tk.Frame(win, bg=th.BG)
        f.pack(fill="both", expand=True, padx=12, pady=8)
        self.tv = ttk.Treeview(f, columns=("o", "arq", "ok"), show="headings", selectmode="browse")
        for c, t, w in (("o", "O que é", 260), ("arq", "Arquivo", 380), ("ok", "", 90)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=th.px(w), stretch=c == "arq")
        self.tv.pack(fill="both", expand=True)
        th.tree_tooltips(self.tv)
        self.rows = core.models_of(self.proj, stats)
        for i, r in enumerate(self.rows):
            self.tv.insert("", "end", iid=str(i), values=(r["label"], r["rel"], "ok" if r["exists"] else "não existe"))
        if not self.rows:
            _lbl(win, "Nenhum modelo extra encontrado (acessórios vêm dos BoltOn do herostat e dos 'model' dos pacotes).",
                 "dim", th.UI_S, bg=th.BG).pack(anchor="w", padx=12)
        self.tv.bind("<Double-1>", lambda e: self.textures())
        b = tk.Frame(win, bg=th.BG)
        b.pack(fill="x", padx=12, pady=(0, 12))
        th.Button(b, text="Editar texturas...", style="Accent.TButton", command=self.textures).pack(side="left")
        th.Button(b, text="Ver em 3D", command=self.view3d).pack(side="left", padx=8)
        th.Button(b, text="Mostrar na pasta", command=self.folder).pack(side="left")
        th.Button(b, text="Fechar", command=win.destroy).pack(side="right")
        if self.rows:
            self.tv.selection_set("0")

    def cur(self):
        sel = self.tv.selection()
        r = self.rows[int(sel[0])] if sel else None
        if r is not None and not r["exists"]:
            messagebox.showinfo("Modelos", f"Arquivo não encontrado: {r['rel']}", parent=self.win)
            return None
        return r

    def textures(self):
        r = self.cur()
        if r:
            IgbTexturesDialog(self.win, self.host, r["path"], on_saved=lambda: self.owner.show())

    def view3d(self):
        r = self.cur()
        if r:
            IgbViewer(self.host, r["path"])

    def folder(self):
        r = self.cur()
        if r:
            os.startfile(os.path.dirname(r["path"]))


# ============================================================ prévia de animação (Mixer)
class AnimPreview:
    """Toca uma animação de um conjunto (actors/<set>.igb) no corpo de um personagem (o dono ou outro, para comparar)."""

    def __init__(self, host):
        self.host = host
        self.win = win = _toplevel(host, "Prévia de animação", 900, 760)
        th.dialog_header(win, "Prévia de animação")
        top = tk.Frame(win, bg=th.BG)
        top.pack(fill="x", padx=12, pady=(8, 4))
        _lbl(top, "Corpo:", bg=th.BG).pack(side="left")
        self.body_cb = ttk.Combobox(top, state="readonly", width=42)
        self.body_cb.pack(side="left", padx=6)
        self.body_cb.bind("<<ComboboxSelected>>", lambda e: self._load())
        _lbl(top, "Traje:", bg=th.BG).pack(side="left", padx=(10, 0))
        self.skin_cb = ttk.Combobox(top, state="readonly", width=26)
        self.skin_cb.pack(side="left", padx=6)
        self.skin_cb.bind("<<ComboboxSelected>>", lambda e: self._load(keep_skin=True))
        self.info = _lbl(win, "", "dim", th.UI_S, bg=th.BG)
        self.info.pack(fill="x", padx=12)
        self.view = ModelView(win)
        self.view.pack(fill="both", expand=True, padx=12, pady=8)
        self.bodies = []

    def show(self, set_path: str, anim_name: str, owner=None, other=None):
        self.set_path, self.anim_name = set_path, anim_name
        bodies = []
        for c, why in ((owner, "dono do conjunto"), (other, "o outro lado do Mixer")):
            if c is not None and all(c is not b[0] for b in bodies):
                bodies.append((c, why))
        self.bodies = bodies
        self.body_cb["values"] = [f"{c.display} ({c.name})  ·  {why}" for c, why in bodies]
        if bodies:
            self.body_cb.current(0)
        self.win.title(f"Prévia de animação - {anim_name}")
        self._load()
        self.win.lift()

    def _load(self, keep_skin=False):
        i = self.body_cb.current()
        if not (0 <= i < len(self.bodies)):
            self.view.set_model(None, "Escolha um personagem.")
            return
        ch = self.bodies[i][0]
        if not keep_skin:
            st = core.hero(core.book_for(ch).root(), ch.name) or ch.stats
            self.costumes = core.costumes(st)
            self.skin_cb["values"] = [core.costume_label(c) for c in self.costumes] or ["(sem skin)"]
            self.skin_cb.current(0)
        c = self.costumes[self.skin_cb.current()] if self.costumes else None
        data = core.read(core.skin_path(ch.proj, c[1])) if c else None
        if data is None:
            self.view.set_model(None, "Skin não encontrada para este personagem.")
            return
        try:
            self.view.set_model(igb.load_model(data))
        except Exception as e:  # noqa: BLE001
            self.view.set_model(None, f"Não consegui abrir a skin: {e}")
            return
        if not self.view.set_animations(data, [self.set_path]):
            self.view.set_model(None, "Esta skin não tem esqueleto (não dá para animar).")
            return
        names = getattr(self.view, "_anim_names", [])
        if self.anim_name in names:
            self.view.anim_cb.current(names.index(self.anim_name))
            self.view._pick_anim()
            self.view.toggle_play()
            tr = self.view.anims[self.anim_name].tracks
            bones = {b[0] for b in self.view.skel.bones if b[0]}
            hit = len([n for n in tr if n in bones])
            self.info.configure(text=f"{self.anim_name} de {os.path.basename(self.set_path)}  ·  {hit} de {len(tr)} trilhas casam "
                                     f"com os ossos deste corpo" + ("" if hit else "  (esqueleto diferente: não vai mexer)"))
        else:
            self.info.configure(text=f"'{self.anim_name}' não está em {os.path.basename(self.set_path)}")


_anim_preview = None


def preview_animation(host, set_path: str, anim_name: str, owner=None, other=None):
    global _anim_preview
    try:
        alive = _anim_preview is not None and _anim_preview.win.winfo_exists()
    except tk.TclError:
        alive = False
    if not alive:
        _anim_preview = AnimPreview(host)
    _anim_preview.show(set_path, anim_name, owner, other)
    return _anim_preview


# ============================================================ ícones dos poderes
class IconsDialog:
    """Folha de ícones do personagem: mostra a grade, quem usa cada ícone, e troca um ícone ou a folha toda."""

    def __init__(self, host, name: str, book=None, talent=None, char=None):
        self.host = host
        self.book = book or core.Book(host.proj, "herostat")
        self.proj = self.book.proj
        self.name = name
        self.sel = None
        self.char = char or self._find_char()
        self.win = win = _toplevel(host, "Ícones dos poderes", 1000, 740)
        th.dialog_header(win, f"Ícones dos poderes - {name}")
        self.info = _lbl(win, "", "dim", th.UI_S, bg=th.BG)
        self.info.pack(fill="x", padx=12, pady=(8, 0))
        b = tk.Frame(win, bg=th.BG)
        b.pack(side="bottom", fill="x", padx=12, pady=(4, 12))
        self.circle = tk.BooleanVar(value=True)
        self.replace_btn = th.Button(b, text="Trocar o ícone selecionado...", style="Accent.TButton", command=self.replace_one)
        self.replace_btn.pack(side="left")
        th.Check(b, text="Recortar em círculo (como os do jogo)", variable=self.circle).pack(side="left", padx=10)
        th.Button(b, text="Trocar a folha inteira...", command=self.replace_all).pack(side="left", padx=6)
        th.Button(b, text="Salvar folha como PNG...", command=self.save_png).pack(side="left", padx=6)
        self.edit_btn = th.Button(b, text="Editar no Editor de Imagem...", command=self.edit_in_editor)
        self.edit_btn.pack(side="left", padx=6)
        th.Button(b, text="Fechar", command=win.destroy).pack(side="right")
        # associar o ícone escolhido a um poder (grava no talento e no powerstyle)
        import extras
        a = tk.Frame(win, bg=th.PANEL)
        a.pack(side="bottom", fill="x", padx=12, pady=(4, 0))
        _lbl(a, "Usar o ícone selecionado no poder:", "fg", th.UI_SB, bg=th.PANEL).pack(side="left", padx=(10, 8), pady=8)
        self.powers = self._powers()
        self.pw_cb = extras.SearchCombo(a, values=[self._pw_label(p) for p in self.powers], width=46)
        self.pw_cb.pack(side="left", pady=8)
        self.pw_cb.bind("<<ComboboxSelected>>", lambda e: self._power_picked())
        th.Button(a, text="Aplicar ao poder", style="Accent.TButton", command=self.assign).pack(side="left", padx=8)
        self.assign_info = _lbl(a, "Escolha o poder e clique no ícone; o número vai para o talento e para os moves do poder.",
                                "dim", th.UI_XS, bg=th.PANEL)
        self.assign_info.pack(side="left", padx=6, fill="x", expand=True)
        if not self.powers:
            self.pw_cb.configure(state="disabled")
        body = tk.Frame(win, bg=th.BG)
        body.pack(fill="both", expand=True, padx=12, pady=8)
        self.canvas = tk.Canvas(body, bg=th.SURFACE, highlightthickness=0, width=th.px(520), height=th.px(520))
        self.canvas.pack(side="left", fill="y")
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Double-1>", lambda e: self.replace_one())
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<Leave>", lambda e: (th.hide_tip(), setattr(self, "_tip_at", None)))
        right = tk.Frame(body, bg=th.PANEL)
        right.pack(side="left", fill="both", expand=True, padx=(10, 0))
        _lbl(right, "QUEM USA CADA ÍCONE", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(8, 4))
        self.tv = ttk.Treeview(right, columns=("i", "uso"), show="headings", selectmode="browse")
        self.tv.heading("i", text="Ícone")
        self.tv.heading("uso", text="Usado por (talento / move)")
        self.tv.column("i", width=th.px(50), stretch=False)
        self.tv.column("uso", width=th.px(360))
        self.tv.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.tv.bind("<<TreeviewSelect>>", self._tree_sel)
        th.tree_tooltips(self.tv)
        self.load()
        if talent:
            i = next((k for k, p in enumerate(self.powers) if p[0].lower() == talent.lower()), -1)
            if i >= 0:
                self.pw_cb.current(i)
                self._power_picked()

    # ---- associar ícone a um poder ---------------------------------------------------
    def _find_char(self):
        h = self.host
        for c in (h.all_characters() if hasattr(h, "all_characters") else []):
            if c.name.lower() == self.name.lower() and c.proj is self.proj:
                return c
        return self.proj.character(self.name) if hasattr(self.proj, "character") else None

    def _powers(self):
        """[(talento, nome exibido, ícone atual)] dos talentos com poder."""
        c = self.char
        if c is None or not c.talents_path:
            return []
        try:
            return [(t.get("name", ""), t.get("descname") or t.get("name", ""), t.get("icon"))
                    for t in c.proj.load(c.talents_path).children if t.name == "talent" and t.get("power")]
        except Exception:
            return []

    @staticmethod
    def _pw_label(p):
        import i18n
        word = "icon" if i18n.current() == "en" else "ícone"
        return f"{p[1]}   [{p[0]}]   ·   {word} {p[2] if p[2] is not None else '-'}"

    def _power_picked(self):
        i = self.pw_cb.current()
        if i < 0:
            return
        cur = self.powers[i][2]
        if cur is not None and cur.strip().isdigit() and self.img is not None and int(cur) < self.cols * self.rows:
            self._select(int(cur))
        self.assign_info.configure(text=f"{self.powers[i][1]} usa hoje o ícone {cur if cur is not None else '(nenhum)'}. "
                                        "Clique no ícone novo e em 'Aplicar ao poder'.")

    def assign(self):
        import ops
        import transfer
        import extras
        i = self.pw_cb.current()
        if i < 0:
            return messagebox.showinfo("Ícones", "Escolha o poder na lista ao lado.", parent=self.win)
        if self.sel is None:
            return messagebox.showinfo("Ícones", "Clique no ícone que esse poder vai usar.", parent=self.win)
        if self.sel == "banner":
            return messagebox.showinfo("Ícones", "O banner (12 a 15) é a imagem do personagem, não um ícone de poder. "
                                       "Escolha um ícone de 0 a 11.", parent=self.win)
        tn, dn, cur = self.powers[i]
        if cur is not None and cur.strip() == str(self.sel):
            return self.assign_info.configure(text=f"{dn} já usa o ícone {self.sel}.")
        plan = ops.set_power_icon_plan(self.char, tn, self.sel)
        if plan.errors:
            return messagebox.showerror("Ícones", "\n".join(plan.errors), parent=self.win)
        paths = [c.path for c in plan.changes]
        bad = [t for t in (self.host.editors() if hasattr(self.host, "editors") else []) if t.modified
               and any(os.path.normcase(t.path) == os.path.normcase(x) for x in paths)]
        if bad:
            return messagebox.showwarning("Salve antes", "Arquivos abertos com alterações não salvas:\n\n"
                                          + "\n".join(os.path.basename(t.path) for t in bad), parent=self.win)
        try:
            written = transfer.apply_plan(self.char.proj, plan)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Ícones", f"Nada foi alterado.\n\n{e}", parent=self.win)
        try:
            extras.reload_tabs(self.host, written)
        except Exception:
            pass
        moves = sum(1 for c in plan.changes for n in c.notes if n.startswith("FightMove"))
        self.powers = self._powers()
        self.pw_cb.configure(values=[self._pw_label(p) for p in self.powers])
        self.pw_cb.current(i)
        self.load()
        self.draw()
        msg = f"{dn}: ícone {cur if cur is not None else '-'} -> {self.sel} (talento + {moves} move(s) no powerstyle, com backup)"
        self.assign_info.configure(text=msg)
        try:
            self.host.status(msg)
            if hasattr(self.host, "refresh_sheet"):
                self.host.refresh_sheet(self.char)
        except Exception:
            pass

    def load(self):
        s = core.hero(self.book.root(), self.name)
        self.sheet = core.icon_sheet(self.proj, s) if s is not None else None
        self.img = None
        if not self.sheet or not os.path.isfile(self.sheet):
            self.info.configure(text="Este personagem não tem folha de ícones no jogo"
                                     + (f" (o powerstyle aponta para {self.proj.rel(self.sheet)})." if self.sheet else " (sem iconfile no powerstyle)."))
            return
        try:
            data = core.read(self.sheet)
            self.img = Image.fromarray(igb.texture_rgba(data), "RGBA") if self.sheet.lower().endswith(".igb") \
                else Image.open(self.sheet).convert("RGBA")
        except Exception as e:  # noqa: BLE001
            self.info.configure(text=f"Não consegui ler {self.proj.rel(self.sheet)}: {e}")
            return
        w, h = self.img.size
        self.cell, self.cols, self.rows = core.icon_grid(w, h)
        self.banner = core.banner_cells(self.cols, self.rows)
        self.uses = core.icon_uses(self.proj, s, self.sheet)
        self.info.configure(text=f"{self.proj.rel(self.sheet)}  ·  {w}x{h}  ·  grade de {self.cols}x{self.rows} ícones de "
                                 f"{self.cell}px  ·  o número é o 'icon' usado nos talentos e no powerstyle. Clique para escolher.")
        self.tv.delete(*self.tv.get_children())
        for i in range(self.cols * self.rows):
            if i in self.banner:
                if i == self.banner[0]:
                    uses = [u for j in self.banner for u in self.uses.get(j, [])]
                    self.tv.insert("", "end", iid="banner", values=(f"{self.banner[0]}-{self.banner[-1]}",
                                                                    "Banner do personagem" + (": " + ", ".join(uses) if uses else "")))
                continue
            self.tv.insert("", "end", iid=str(i), values=(i, ", ".join(self.uses.get(i, [])) or "-"))
        if self.sel == "banner" and not self.banner:
            self.sel = None
        self._buttons()
        self.draw()

    def draw(self):
        c = self.canvas
        c.delete("all")
        if self.img is None:
            return
        side = th.px(512)
        k = side / max(self.img.size)
        w, h = int(self.img.size[0] * k), int(self.img.size[1] * k)
        base = Image.new("RGBA", (w, h), _hex(th.SURFACE) + (255,))
        base.alpha_composite(self.img.resize((w, h), Image.NEAREST if k >= 1 else Image.LANCZOS))
        self._ph = ImageTk.PhotoImage(base)
        c.create_image(4, 4, image=self._ph, anchor="nw")
        cs = self.cell * k
        self.k = k
        if self.banner:  # 12 a 15: uma imagem só
            y = self.banner[0] // self.cols
            x0, y0 = 4, 4 + y * cs
            on = self.sel == "banner"
            c.create_rectangle(x0, y0, x0 + self.cols * cs, y0 + cs, outline="#c0e678" if on else "#8d9eac", width=3 if on else 1)
            c.create_rectangle(x0, y0, x0 + th.px(150), y0 + th.px(15), fill="#0d161f", outline="")
            c.create_text(x0 + th.px(75), y0 + th.px(8), text=f"Banner ({self.banner[0]}-{self.banner[-1]})", fill="#f0f8ff",
                          font=th.UI_XS)
        for i in range(self.cols * self.rows):
            if i in self.banner:
                continue
            y, x = divmod(i, self.cols)
            x0, y0 = 4 + x * cs, 4 + y * cs
            used = bool(self.uses.get(i))
            c.create_rectangle(x0, y0, x0 + cs, y0 + cs, outline="#c0e678" if i == self.sel else ("#8d9eac" if used else "#4f6372"),
                               width=3 if i == self.sel else 1)
            c.create_rectangle(x0, y0, x0 + th.px(20), y0 + th.px(15), fill="#0d161f", outline="")
            c.create_text(x0 + th.px(10), y0 + th.px(8), text=str(i), fill="#f0f8ff" if used else th.DIM, font=th.UI_XS)

    def _click(self, e):
        if self.img is None:
            return
        cs = self.cell * self.k
        x, y = int((e.x - 4) // cs), int((e.y - 4) // cs)
        if 0 <= x < self.cols and 0 <= y < self.rows:
            self._select(y * self.cols + x)

    def _cell_at(self, e):
        if self.img is None or not getattr(self, "k", None):
            return None
        cs = self.cell * self.k
        x, y = int((e.x - 4) // cs), int((e.y - 4) // cs)
        if 0 <= x < self.cols and 0 <= y < self.rows and e.x >= 4 and e.y >= 4:
            i = y * self.cols + x
            return "banner" if i in getattr(self, "banner", []) else i
        return None

    def _hover(self, e):
        """Dica ao passar o mouse: número do ícone e quem usa."""
        i = self._cell_at(e)
        if i == getattr(self, "_tip_at", None):
            return
        self._tip_at = i
        th.hide_tip()
        if i is None:
            return
        if i == "banner":
            uses = [u for j in self.banner for u in self.uses.get(j, [])]
            txt = (f"Banner do personagem (ícones {self.banner[0]} a {self.banner[-1]}, {self.cols * self.cell}x{self.cell} px)\n"
                   "Clique para escolher; duplo clique troca; 'Editar banner' abre no Editor de Imagem.")
            if uses:
                txt += "\nUsado por: " + ", ".join(uses)
        else:
            uses = self.uses.get(i, [])
            txt = f"Ícone {i}\n" + ("Usado por: " + ", ".join(uses) if uses else "Livre (nenhum poder usa)") + \
                "\nClique para escolher; duplo clique troca a imagem."
        th.show_tip(self.canvas, txt, e.x_root + 14, e.y_root + 10)

    def _select(self, i):
        """Seleciona o ícone i (ou o banner, se i for uma das células dele)."""
        self.sel = "banner" if i in getattr(self, "banner", []) else i
        iid = str(self.sel)
        if self.tv.exists(iid):
            self.tv.selection_set(iid)
            self.tv.see(iid)
        self._buttons()
        self.draw()

    def _buttons(self):
        ban = self.sel == "banner"
        try:
            _btn_text(self.replace_btn, "Trocar o banner..." if ban else "Trocar o ícone selecionado...", True)
            _btn_text(self.edit_btn, "Editar banner no Editor de Imagem..." if ban else "Editar no Editor de Imagem...")
        except Exception:
            pass

    def _tree_sel(self, e=None):
        sel = self.tv.selection()
        if not sel:
            return
        v = "banner" if sel[0] == "banner" else int(sel[0])
        if v != self.sel:
            self.sel = v
            self._buttons()
            self.draw()

    def _pick_image(self, title):
        p = filedialog.askopenfilename(parent=self.win, title=title, filetypes=[("Imagem", "*.png;*.jpg;*.jpeg")])
        if not p:
            return None
        try:
            img = Image.open(p)
            img.load()
            return img
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Ícones", f"Não consegui abrir a imagem: {e}", parent=self.win)
            return None

    def _ok_sheet(self):
        if self.img is None:
            return False
        if not self.sheet.lower().endswith(".igb"):
            messagebox.showinfo("Ícones", "A folha de ícones deste personagem não é .igb; troque o arquivo direto na pasta.", parent=self.win)
            return False
        return True

    def replace_one(self):
        if not self._ok_sheet():
            return
        if self.sel is None:
            return messagebox.showinfo("Ícones", "Clique no ícone que quer trocar.", parent=self.win)
        if self.sel == "banner":
            img = self._pick_image("Imagem para o banner do personagem (vai ser ajustada a 256x64)")
            if img is not None and _guard(self.win, "Banner", core.replace_banner, self.proj, self.sheet, img):
                self._saved(f"Banner trocado em {self.proj.rel(self.sheet)}")
            return
        img = self._pick_image(f"Imagem para o ícone {self.sel}")
        if img is None:
            return
        if _guard(self.win, "Ícones", core.replace_icon, self.proj, self.sheet, self.sel, img, self.circle.get()):
            self._saved(f"Ícone {self.sel} trocado em {self.proj.rel(self.sheet)}")

    def replace_all(self):
        if not self._ok_sheet():
            return
        img = self._pick_image("Folha de ícones inteira (vai ser ajustada ao tamanho atual)")
        if img is None:
            return
        w, h = self.img.size
        if not messagebox.askyesno("Ícones", f"Trocar a folha inteira ({w}x{h}, grade de {self.cols}x{self.rows})? "
                                   "A imagem é ajustada a esse tamanho; o arquivo atual vai para os backups.", parent=self.win):
            return
        if _guard(self.win, "Ícones", core.replace_icon, self.proj, self.sheet, None, img):
            self._saved(f"Folha de ícones trocada: {self.proj.rel(self.sheet)}")

    def edit_in_editor(self):
        """Com um ícone selecionado abre só ele (64 px); sem seleção, a folha inteira."""
        if not self._ok_sheet():
            return
        sheet = self.sheet
        if self.sel == "banner":
            box = core.banner_box(self.cell, self.cols, self.rows)

            def apply_banner(im):
                if _guard(self.win, "Banner", core.replace_banner, self.proj, sheet, im) is None:
                    return False
                self._saved(f"Banner trocado pelo Editor de Imagem em {self.proj.rel(sheet)}")
            return _edit_in_editor(self.host, self.win, self.img.crop(box), f"Banner ({self.name})", apply_banner,
                                   "Aplicar no banner", preset="Banner do personagem (256 x 64)")
        if self.sel is not None:
            i = self.sel
            y, x = divmod(i, self.cols)
            c = self.cell
            tile = self.img.crop((x * c, y * c, x * c + c, y * c + c))
            circle = self.circle.get()

            def apply(im):
                if _guard(self.win, "Ícones", core.replace_icon, self.proj, sheet, i, im, circle) is None:
                    return False
                self._saved(f"Ícone {i} trocado pelo Editor de Imagem em {self.proj.rel(sheet)}")
            return _edit_in_editor(self.host, self.win, tile, f"Ícone {i} ({self.name})", apply, f"Aplicar no ícone {i}")

        def apply_all(im):
            if not messagebox.askyesno("Ícones", "Gravar a folha inteira? O arquivo atual vai para os backups.", parent=self.win):
                return False
            if _guard(self.win, "Ícones", core.replace_icon, self.proj, sheet, None, im) is None:
                return False
            self._saved(f"Folha de ícones trocada pelo Editor de Imagem: {self.proj.rel(sheet)}")
        _edit_in_editor(self.host, self.win, self.img.copy(), f"Ícones de {self.name}", apply_all, "Aplicar na folha de ícones")

    def _saved(self, msg):
        self.load()
        try:
            self.host.status(msg + " (backup do anterior)")
        except Exception:
            pass

    def save_png(self):
        if self.img is None:
            return
        p = filedialog.asksaveasfilename(parent=self.win, defaultextension=".png", filetypes=[("PNG", "*.png")],
                                         initialfile=os.path.splitext(os.path.basename(self.sheet))[0] + ".png")
        if p:
            self.img.save(p)


# ============================================================ pacote de skins
class SkinPackDialog:
    """Escolhe skins de um pacote (pasta ou .zip, de um ou vários personagens) e adiciona como trajes novos.
    Só saem do pacote a skin, o HUD dela e, se marcado, o mannequin; poderes e herostat do pacote não são usados."""

    def __init__(self, owner: CharacterWindow, keep: int = 1):
        self.owner = owner
        self.proj = owner.proj
        self.pack = None
        self.win = win = _toplevel(owner.win, "Importar de pacote de skins", 1180, 760)
        win.transient(owner.win)
        win.protocol("WM_DELETE_WINDOW", self.close)
        th.dialog_header(win, f"Importar skins de um pacote para {owner.name}")
        row = tk.Frame(win, bg=th.BG)
        row.pack(fill="x", padx=12, pady=(10, 4))
        th.Button(row, text="Escolher pasta...", command=self.pick_dir).pack(side="left")
        th.Button(row, text="Escolher .zip...", command=self.pick_zip).pack(side="left", padx=6)
        self.src_lbl = _lbl(row, "Escolha a pasta ou o .zip do pacote", "dim", th.UI_S, bg=th.BG)
        self.src_lbl.pack(side="left", padx=8, fill="x", expand=True)
        body = tk.PanedWindow(win, orient="horizontal", bg=th.BG, sashwidth=6, borderwidth=0)
        left = tk.Frame(body, bg=th.PANEL)
        body.add(left, minsize=th.px(320), width=th.px(420))
        _lbl(left, "SKINS DO PACOTE (Ctrl/Shift para várias)", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(8, 4))
        f = tk.Frame(left, bg=th.PANEL)
        f.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.tv = ttk.Treeview(f, columns=("grupo", "skin", "nome", "extra"), show="headings", selectmode="extended")
        for c, t, w in (("grupo", "Pasta", 130), ("skin", "Skin", 60), ("nome", "Nome", 160), ("extra", "Junto", 80)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=th.px(w), stretch=c in ("nome", "grupo"))
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<<TreeviewSelect>>", lambda e: self.show())
        th.tree_tooltips(self.tv)
        mid = tk.Frame(body, bg=th.BG)
        body.add(mid, minsize=th.px(320), width=th.px(460))
        self.view = ModelView(mid)
        self.view.on_delete = self.exclude_parts
        self.view.delete_label = "Excluir desmarcadas ao importar"
        self.excluded: dict[str, list[str]] = {}  # skin do pacote -> partes que não vão junto
        self.view.pack(fill="both", expand=True)
        right = tk.Frame(body, bg=th.PANEL)
        body.add(right, minsize=th.px(220), width=th.px(240))
        _lbl(right, "HUD do pacote", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(8, 4))
        self.card = tk.Label(right, bg=th.SURFACE)
        self.card.pack(padx=10, anchor="w")
        self.hud_lbl = _lbl(right, "", "dim", th.UI_S, wraplength=th.px(210))
        self.hud_lbl.pack(fill="x", padx=10, pady=6)
        opt = tk.Frame(win, bg=th.BG)
        opt.pack(fill="x", padx=12, pady=4)
        s = owner.stats()
        self.tpls = core.costumes(s) if s is not None else []
        _lbl(opt, "Poderes, efeitos e pacotes copiados do traje:", bg=th.BG).pack(side="left")
        self.tpl_cb = ttk.Combobox(opt, state="readonly", width=40, values=[core.costume_label(c) for c in self.tpls])
        self.tpl_cb.pack(side="left", padx=8)
        if self.tpls:
            self.tpl_cb.current(next((i for i, c in enumerate(self.tpls) if c[0] == keep), 0))
        self.use_hud = tk.BooleanVar(value=True)
        self.use_man = tk.BooleanVar(value=False)
        opt2 = tk.Frame(win, bg=th.BG)
        opt2.pack(fill="x", padx=12, pady=2)
        th.Check(opt2, text="Usar o HUD do pacote (sem HUD, usa o do traje modelo)", variable=self.use_hud).pack(side="left")
        th.Check(opt2, text="Substituir o mannequin do personagem pelo do pacote (é um só por personagem; o atual vai para os backups)",
                 variable=self.use_man).pack(side="left", padx=16)
        self.free_lbl = _lbl(win, "", "dim", th.UI_S, bg=th.BG)
        self.free_lbl.pack(fill="x", padx=12)
        b = tk.Frame(win, bg=th.BG)
        b.pack(fill="x", padx=12, pady=(4, 12))
        th.Button(b, text="Fechar", command=self.close).pack(side="right")
        self.ok = th.Button(b, text="Adicionar como traje(s) novo(s)", style="Accent.TButton", command=self.apply)
        self.ok.pack(side="right", padx=8)
        self.ok.configure(state="disabled")
        for w in (b, self.free_lbl, opt2, opt):  # rodapé preso embaixo: nunca fica cortado
            w.pack_forget()
            w.pack(side="bottom", fill="x", padx=12, pady=(4, 12) if w is b else 2)
        body.pack(fill="both", expand=True, padx=12, pady=6)
        self._free()
        self.view.set_model(None, "Escolha um pacote de skins (pasta ou .zip). Pode ser o mod inteiro de um personagem "
                                  "ou um pacote com vários: só a skin, o HUD e (se quiser) o mannequin são usados.")

    def _free(self):
        s = self.owner.stats()
        if s is None:
            return 0
        n = sum(1 for i in range(2, 7) if not s.get(f"skin_{i:02d}") and all(c[0] != i for c in core.costumes(s)))
        self.free_lbl.configure(text=f"{n} lugar(es) de traje livre(s) neste personagem (máximo 6 trajes)."
                                + ("  Guarde um traje no guarda-roupa para abrir espaço." if n == 0 else ""))
        return n

    def close(self):
        if self.pack:
            self.pack.close()
        self.win.destroy()

    def pick_dir(self):
        p = filedialog.askdirectory(parent=self.win, title="Pasta do pacote de skins", initialdir=th.default_dir("skins"))
        if p:
            self.open(p)

    def pick_zip(self):
        p = filedialog.askopenfilename(parent=self.win, title="ZIP do pacote de skins", filetypes=[("ZIP", "*.zip")],
                                       initialdir=th.default_dir("skins"))
        if p:
            self.open(p)

    def open(self, path):
        if self.pack:
            self.pack.close()
            self.pack = None
        self.pack = _guard(self.win, "Pacote de skins", core.SkinPack, path)
        self.tv.delete(*self.tv.get_children())
        if not self.pack:
            return
        self.src_lbl.configure(text=f"{path}   ·   {len(self.pack.candidates)} skin(s)")
        for i, c in enumerate(self.pack.candidates):
            grp = c.root.rstrip("/").split("/")[-1] if c.root.strip("/") else "(raiz)"
            extra = ", ".join(x for x, ok in (("HUD", c.huds), ("mannequin", c.mannequins)) if ok)
            self.tv.insert("", "end", iid=str(i), values=(grp, c.skin, c.name, extra))
        self.tv.selection_set("0")
        self.ok.configure(state="normal")

    def selected(self):
        return [self.pack.candidates[int(i)] for i in self.tv.selection()] if self.pack else []

    def show(self):
        sel = self.selected()
        if not sel:
            return
        c = sel[0]
        self.win.configure(cursor="watch")
        self.win.update_idletasks()
        try:
            try:
                self.view.set_model(igb.load_model(self.skin_bytes(c)))
                gone = self.excluded.get(c.path)
                if gone:
                    self.view.info.configure(text=self.view.info.cget("text") + "   ·   excluídas ao importar: " + ", ".join(gone))
            except Exception as e:  # noqa: BLE001
                self.view.set_model(None, f"Não consegui abrir {c.path}: {e}")
            self._img = None
            if c.huds:
                try:
                    full = igb.hud_portrait(self.pack.bytes(c.huds[0]))
                    self._img = _photo(igb.card_crop(full, 144, 118), (th.px(200), th.px(164)))
                    self.card.configure(image=self._img, text="")
                    self.hud_lbl.configure(text=c.huds[0])
                except Exception as e:  # noqa: BLE001
                    self.card.configure(image="", text="?")
                    self.hud_lbl.configure(text=f"{c.huds[0]}\n{e}")
            else:
                self.card.configure(image="", text="sem HUD", fg=th.DIM)
                self.hud_lbl.configure(text="O pacote não tem HUD para esta skin: será usado o do traje modelo.")
        finally:
            self.win.configure(cursor="")

    def skin_bytes(self, c) -> bytes:
        """A skin do pacote já sem as partes que você excluiu (o pacote em si não muda)."""
        data = self.pack.bytes(c.path)
        gone = self.excluded.get(c.path)
        return igb.remove_parts(data, gone) if gone else data

    def exclude_parts(self, parts):
        sel = self.selected()
        if not sel:
            return
        c = sel[0]
        try:
            igb.remove_parts(self.skin_bytes(c), parts)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Excluir partes", str(e), parent=self.win)
        self.excluded[c.path] = self.excluded.get(c.path, []) + list(parts)
        i = self.pack.candidates.index(c)
        vals = list(self.tv.item(str(i), "values"))
        vals[3] = (vals[3] + ", " if vals[3] else "") + "sem " + "/".join(self.excluded[c.path])
        self.tv.item(str(i), values=vals)
        self.show()

    def apply(self):
        sel = self.selected()
        if not sel or not self.tpls:
            return
        free = self._free()
        if free == 0:
            return messagebox.showinfo("Pacote de skins", "O personagem já tem 6 trajes. Guarde um no guarda-roupa primeiro.", parent=self.win)
        if len(sel) > free:
            if not messagebox.askyesno("Pacote de skins", f"Só cabem {free} traje(s). Adicionar só as {free} primeiras selecionadas?",
                                       parent=self.win):
                return
            sel = sel[:free]
        man = self.use_man.get()
        if man and len(sel) > 1:
            return messagebox.showinfo("Pacote de skins", "O mannequin vale para o personagem todo: selecione uma skin só para usar o mannequin.",
                                       parent=self.win)
        if man and not sel[0].mannequins:
            return messagebox.showinfo("Pacote de skins", "O pacote não tem mannequin para essa skin.", parent=self.win)
        if man:
            mp = core.mannequin_path(self.proj, self.owner.stats())
            if not messagebox.askyesno("Pacote de skins", f"O mannequin da tela de seleção é um só para o personagem todo:\n"
                                       f"{self.proj.rel(mp)}\n\nSubstituir pelo do pacote ({sel[0].mannequins[0]})? "
                                       "O atual vai para os backups.", parent=self.win):
                return
        names = []
        if len(sel) == 1:
            nm = simpledialog.askstring("Pacote de skins", "Nome do traje novo (aparece no jogo):", initialvalue=sel[0].name, parent=self.win)
            if not nm:
                return
            names = [nm]
        else:
            names = [c.name if not c.name.startswith("Skin ") else f"Traje {c.skin}" for c in sel]
        tpl = self.tpls[self.tpl_cb.current()]
        done = []
        for c, nm in zip(sel, names):
            hud = self.pack.bytes(c.huds[0]) if self.use_hud.get() and c.huds else None
            mq = self.pack.bytes(c.mannequins[0]) if man else None
            r = _guard(self.win, "Pacote de skins", core.add_costume, self.owner.book, self.owner.name, tpl[0], nm[:48],
                       self.skin_bytes(c), hud, mq)
            if not r:
                break
            done.append(f"traje {r[0]} '{nm}' (skin {c.skin} -> {r[1]})")
        if done:
            self.owner._done(f"Do pacote: {'; '.join(done)}", None)
            messagebox.showinfo("Pacote de skins", "Adicionado(s):\n" + "\n".join(done)
                                + f"\n\nPoderes, efeitos e pacotes copiados do traje {tpl[0]}. Backup de tudo em tools/MUAStudio/backups.",
                                parent=self.win)
            self._free()


def all_chars(host):
    """[(rótulo, Character, categoria)] de tudo que o app conhece: heróis e NPCs do jogo, outros jogos, avulsos e criados."""
    out = []
    try:
        projs = list(host.all_projects())
    except Exception:
        projs = [host.proj]
    for p in projs:
        k = getattr(p, "kind", "jogo")
        main = p is host.proj
        cat = "Jogo" if main else {"avulso": f"Avulso: {p.label}", "criado": "Criado"}.get(k, f"Outro jogo: {p.label}")
        for c in p.characters:
            if (c.name or "").lower() in core.RESERVED:
                continue
            out.append((f"{c.display}   ({c.name})   ·   {cat}", c, cat))
        if k == "jogo":
            try:
                for c in p.npcs():
                    out.append((f"{c.display}   ({c.name})   ·   NPC{'' if main else ' - ' + p.label}", c, "NPC" if main else f"NPC - {p.label}"))
            except Exception:
                pass
    return out


# ============================================================ ambiente de teste de golpes
class MoveTester:
    """Executa um golpe (FightMove) como o jogo: animação, triggers no tempo certo (efeitos presos aos ossos, sons,
    raios, projéteis, áreas de dano) e os chains para o próximo golpe (segurando ou soltando o botão)."""

    KIND_TAG = {"efeito": "fx", "efeito+som": "fx", "rastro": "fx", "raio": "atk", "projétil": "atk", "dano": "atk",
                "som": "snd", "deslocamento": "mov"}

    def __init__(self, host, target=None, move: str | None = None):
        from . import scene as _scene
        self._scene = _scene
        self.host = host
        self.win = win = _toplevel(host, "Testar golpe", 1400, 860)
        th.dialog_header(win, "Ambiente de teste - executar golpe (FightMove)")
        win.protocol("WM_DELETE_WINDOW", self.close)
        top = tk.Frame(win, bg=th.BG)
        top.pack(fill="x", padx=12, pady=(8, 4))
        _lbl(top, "Personagem:", bg=th.BG).pack(side="left")
        self.cb = extras.SearchCombo(top, width=54)
        self.cb.pack(side="left", padx=8)
        self.cb.bind("<<ComboboxSelected>>", lambda e: self._pick_char())
        _lbl(top, "Traje:", bg=th.BG).pack(side="left", padx=(10, 0))
        self.skin_cb = ttk.Combobox(top, state="readonly", width=28)
        self.skin_cb.pack(side="left", padx=6)
        self.skin_cb.bind("<<ComboboxSelected>>", lambda e: self._load_skin())
        self.info = _lbl(top, "", "dim", th.UI_S, bg=th.BG)
        self.info.pack(side="left", padx=8)
        body = tk.PanedWindow(win, orient="horizontal", bg=th.BG, sashwidth=6, borderwidth=0)
        body.pack(fill="both", expand=True, padx=12, pady=8)
        # esquerda: golpes
        left = tk.Frame(body, bg=th.PANEL)
        body.add(left, minsize=th.px(240), width=th.px(300))
        _lbl(left, "PODERES", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(8, 2))
        self.pw = tk.Listbox(left, bg=th.BG, fg=th.FG, selectbackground=th.SEL, font=th.UI_S, borderwidth=0,
                             highlightthickness=0, height=8, exportselection=False)
        self.pw.pack(fill="x", padx=8)
        self.pw.bind("<<ListboxSelect>>", lambda e: self._pick_move(self.pw))
        _lbl(left, "TODOS OS GOLPES (FightMove)", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(10, 2))
        self.mv = tk.Listbox(left, bg=th.BG, fg=th.FG, selectbackground=th.SEL, font=th.MONO_S, borderwidth=0,
                             highlightthickness=0, exportselection=False)
        self.mv.pack(fill="both", expand=True, padx=8)
        self.mv.bind("<<ListboxSelect>>", lambda e: self._pick_move(self.mv))
        opt = tk.Frame(left, bg=th.PANEL)
        opt.pack(fill="x", padx=8, pady=8, side="bottom", before=self.mv)  # opções presas embaixo
        _lbl(opt, "Segurar o botão (s):", "dim", th.UI_S).pack(anchor="w")
        self.hold = tk.DoubleVar(value=2.0)
        ttk.Spinbox(opt, from_=0, to=10, increment=0.5, textvariable=self.hold, width=6,
                    command=self.rerun).pack(anchor="w", pady=(2, 6))
        self.sound_on = tk.BooleanVar(value=True)
        th.Check(opt, text="Sons", variable=self.sound_on).pack(anchor="w", pady=2)
        # centro: vista
        mid = tk.Frame(body, bg=th.BG)
        body.add(mid, minsize=th.px(420), width=th.px(700))
        self.view = ModelView(mid)
        self.view.pack(fill="both", expand=True)
        self.view.on_time = self._on_time
        th.Check(opt, text="Efeitos", variable=self.view.show_fx, command=lambda: self.view.redraw()).pack(anchor="w", pady=2)
        th.Check(opt, text="Área de dano", variable=self.view.show_hits, command=lambda: self.view.redraw()).pack(anchor="w", pady=2)
        th.Button(opt, text="Executar de novo", style="Accent.TButton", command=self.rerun).pack(anchor="w", pady=(8, 0))
        # direita: eventos
        right = tk.Frame(body, bg=th.PANEL)
        body.add(right, minsize=th.px(280), width=th.px(400))
        _lbl(right, "SEQUÊNCIA", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(8, 2))
        self.seq_lbl = _lbl(right, "Escolha um golpe à esquerda.", "fg", th.UI_S, wraplength=th.px(380))
        self.seq_lbl.pack(fill="x", padx=10)
        self.warn_lbl = _lbl(right, "", "warn", th.UI_S, wraplength=th.px(380))
        self.warn_lbl.pack(fill="x", padx=10, pady=(2, 4))
        f = tk.Frame(right, bg=th.PANEL)
        f.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        self.tv = ttk.Treeview(f, columns=("t", "mv", "k", "d"), show="headings", selectmode="browse")
        for c, t, w in (("t", "Tempo", 52), ("mv", "Golpe", 100), ("k", "Tipo", 80), ("d", "Detalhe", 400)):
            self.tv.heading(c, text=t)
            self.tv.column(c, width=th.px(w), stretch=c == "d")
        sb = ttk.Scrollbar(f, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        for tag, col in (("fx", th.SYN_VAR), ("atk", th.ERR_SOFT), ("snd", th.SYN_KEY), ("mov", th.SYN_NUM), ("step", th.SYN_BLOCK)):
            self.tv.tag_configure(tag, foreground=col)
        self.tv.tag_configure("past", background=th.mix(th.PANEL, th.SEL, .55))
        self.tv.bind("<Double-1>", self._jump)
        th.tree_tooltips(self.tv)
        self.sounds = None
        self.scene = None
        self.ch = None
        self.chars = all_chars(host)
        self.cb.set_values([c[0] for c in self.chars])
        self._want_move = move
        idx = 0
        if target is not None:
            if isinstance(target, str):
                idx = next((i for i, c in enumerate(self.chars) if c[1].name.lower() == target.lower()), 0)
            else:
                idx = next((i for i, c in enumerate(self.chars) if c[1] is target), None)
                if idx is None:
                    idx = next((i for i, c in enumerate(self.chars) if c[1].name.lower() == target.name.lower()
                                and getattr(c[1], "is_npc", False) == getattr(target, "is_npc", False)), 0)
        if self.chars:
            self.cb.current(idx)
            self._pick_char()

    def close(self):
        self.view.stop()
        self._scene.Sounds.stop()
        self.win.destroy()

    # ---- personagem ----------------------------------------------------------
    def _pick_char(self):
        i = self.cb.current()
        if not (0 <= i < len(self.chars)):
            return
        self.ch = ch = self.chars[i][1]
        self.book = core.book_for(ch)
        st = core.hero(self.book.root(), ch.name) or ch.stats
        self.costumes = core.costumes(st)
        self.skin_cb["values"] = [core.costume_label(c) for c in self.costumes] or ["(sem skin)"]
        self.skin_cb.current(0)
        self.sounds = self._scene.Sounds([ch.proj.root, self.host.proj.root])
        # listas de golpes
        self.pw.delete(0, "end")
        self.powers = moves.powers(ch)
        for lab, _ in self.powers:
            self.pw.insert("end", lab)
        self._load_skin()

    def _load_skin(self):
        ch = self.ch
        if ch is None:
            return
        c = self.costumes[self.skin_cb.current()] if self.costumes else None
        data = core.read(core.skin_path(ch.proj, c[1])) if c else None
        if data is None:
            self.view.set_model(None, "Skin não encontrada para este personagem.")
            self.info.configure(text="")
            return
        try:
            self.view.set_model(igb.load_model(data))
        except Exception as e:  # noqa: BLE001
            self.view.set_model(None, f"Não consegui abrir a skin: {e}")
            return
        ok = self.view.set_animations(data, core.anim_sets(self.book, ch.name), core.anim_labels(self.book, ch.name))
        self.info.configure(text=f"{len(self.view.anims)} animações" if ok else "skin sem esqueleto (sem animação)")
        lib = moves.MoveLib.load(ch.proj, ch, {n: a.duration for n, a in self.view.anims.items()})
        self.lib = lib
        self.mv.delete(0, "end")
        self.move_names = sorted(lib.moves, key=moves.natural)
        for n in self.move_names:
            mvn = lib.moves[n]
            self.mv.insert("end", f"{mvn.get('name'):24s} {lib.anim_of(mvn)}")
        want = self._want_move or (self.powers[0][1] if self.powers else None)
        self._want_move = None
        if want:
            self.run(want)

    def _pick_move(self, lb):
        sel = lb.curselection()
        if not sel:
            return
        if lb is self.pw:
            self.run(self.powers[sel[0]][1])
        else:
            self.run(self.move_names[sel[0]])

    # ---- executar --------------------------------------------------------------
    def rerun(self):
        if getattr(self, "last_move", None):
            self.run(self.last_move)

    def run(self, move: str):
        if self.ch is None or self.view.model is None:
            return
        self.last_move = move
        try:
            hold = float(self.hold.get())
        except (tk.TclError, ValueError):
            hold = 0.0
        sc = self._scene.MoveScene(self.ch.proj, self.ch, self.view.model, self.view.skel, self.view.anims)
        steps = sc.run(move, hold)
        if not steps:
            self.seq_lbl.configure(text=f"'{move}' não existe no powerstyle deste personagem.")
            return
        self.scene = sc
        self.view.set_scene(sc, " -> ".join(s.name for s in steps))
        parts = []
        for s in steps:
            miss = "" if s.anim in self.view.anims else "  (animação não encontrada!)"
            parts.append(f"{s.start:5.2f}s  {s.name}  [{s.anim}]  {s.duration:.2f}s  ({s.why}){miss}")
        self.seq_lbl.configure(text="\n".join(parts))
        warn = []
        if sc.missing_fx:
            warn.append("Efeitos não encontrados: " + ", ".join(sorted(sc.missing_fx)))
        if any(s.anim not in self.view.anims for s in steps):
            warn.append("Algum golpe usa animação que não está nos conjuntos do personagem (fica parado).")
        self.warn_lbl.configure(text="\n".join(warn))
        self.tv.delete(*self.tv.get_children())
        self.rows = []
        for s in steps:
            iid = self.tv.insert("", "end", values=(f"{s.start:.2f}", s.name, "golpe", f"animação {s.anim}, {s.duration:.2f}s - {s.why}"),
                                 tags=("step",))
            self.rows.append((s.start, iid, None))
            for e in s.events:
                iid = self.tv.insert("", "end", values=(f"{e.t:.2f}", s.name, e.kind, e.label or e.get("name")),
                                     tags=(self.KIND_TAG.get(e.kind, ""),))
                self.rows.append((e.t, iid, e))
        self.view.toggle_play()

    def _on_time(self, prev, t):
        if self.scene is None:
            return
        if prev is not None and self.sound_on.get() and self.sounds is not None:
            lo = 0.0 if prev < 0 else prev
            for st, name in self.scene.sounds:
                if lo <= st < t or (prev < 0 and st < t):
                    self.sounds.play(name)
        last = None
        for st, iid, e in self.rows:
            past = st <= t + 1e-6
            tags = [x for x in self.tv.item(iid, "tags") if x != "past"]
            if past:
                tags.append("past")
                last = iid
            self.tv.item(iid, tags=tags)
        if last is not None and self.view.playing:
            self.tv.see(last)

    def _jump(self, e=None):
        sel = self.tv.selection()
        if not sel:
            return
        row = next((r for r in self.rows if r[1] == sel[0]), None)
        if row:
            self.view.stop()
            self.view.t = row[0]
            self.view.time_var.set(row[0])
            self.view._show_time()
            self._on_time(None, row[0])
            self.view.redraw()
            if row[2] is not None and row[2].get("sound") and self.sounds is not None:
                self.sounds.play(row[2].get("sound"))


# ================================================================ roster visual
class RosterWindow:
    """Os lugares do menu de seleção com o HUD de cada um. Arraste um personagem para outro lugar para trocar."""

    def __init__(self, host):
        self.host = host
        self.proj = host.proj
        self.win = win = _toplevel(host, "Roster (lugares do menu)", 1320, 820)
        th.dialog_header(win, "Roster - lugares do menu de seleção")
        top = tk.Frame(win, bg=th.BG)
        top.pack(fill="x", padx=12, pady=(8, 0))
        self.info = _lbl(top, "", "dim", th.UI_S, bg=th.BG)
        self.info.pack(side="left", fill="x", expand=True)
        th.Button(top, text="Instalar personagem (pasta ou ZIP)...", style="Accent.TButton", command=self.install).pack(side="right")
        th.Button(top, text="Recarregar", command=self.refresh).pack(side="right", padx=6)
        th.Button(top, text="Ver no palco 3D", command=self.open_stage).pack(side="right", padx=6)
        self.layout_var = tk.StringVar(value="Como no menu")
        body = tk.PanedWindow(win, orient="horizontal", bg=th.BG, sashwidth=6, borderwidth=0)
        body.pack(fill="both", expand=True, padx=12, pady=8)
        self.canvas = tk.Canvas(body, bg=th.mix(th.BG, "#0e1824", .5), highlightthickness=0, borderwidth=0)
        body.add(self.canvas, minsize=th.px(500), width=th.px(960))
        side = tk.Frame(body, bg=th.PANEL)
        body.add(side, minsize=th.px(260), width=th.px(330))
        lay_row = tk.Frame(side, bg=th.PANEL)
        lay_row.pack(fill="x", padx=10, pady=(10, 0))
        _lbl(lay_row, "Disposição:", "dim", th.UI_S).pack(side="left")
        lay = ttk.Combobox(lay_row, state="readonly", width=16, textvariable=self.layout_var, values=("Como no menu", "Grade"))
        lay.pack(side="left", padx=6)
        lay.bind("<<ComboboxSelected>>", lambda e: (self.photos.clear(), self.draw()))
        _lbl(side, "LUGAR SELECIONADO", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(10, 4))
        self.sel_lbl = _lbl(side, "", "fg", th.UI, wraplength=th.px(300))
        self.sel_lbl.pack(fill="x", padx=10)
        fl = th.Flow(side)
        fl.pack(fill="x", padx=8, pady=8)
        self.btns = {}
        for key, t, cmd in (("skins", "Skins e HUDs...", self.open_skins), ("check", "Verificar...", self.check),
                            ("bench", "Mandar para o banco", self.to_bench), ("move", "Mover para o lugar...", self.move_to),
                            ("sheet", "Ficha", self.sheet)):
            b = th.Button(fl, text=t, command=cmd)
            fl.add(b)
            self.btns[key] = b
        _lbl(side, "BANCO (fora do menu)", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(14, 4))
        _lbl(side, "Personagens guardados fora do herostat e os que estão no herostat sem lugar no palco. "
                   "Selecione um lugar e dê duplo clique aqui para colocar.", "dim", th.UI_S,
             wraplength=th.px(300)).pack(fill="x", padx=10)
        self.lb = tk.Listbox(side, bg=th.BG, fg=th.FG, selectbackground=th.SEL, font=th.UI_S, borderwidth=0, highlightthickness=0)
        self.lb.pack(fill="both", expand=True, padx=10, pady=6)
        self.lb.bind("<Double-1>", lambda e: self.from_bench())
        th.Button(side, text="Colocar no lugar selecionado", command=self.from_bench).pack(padx=10, pady=(0, 10), anchor="w")
        self.slots: list[core.Slot] = []
        self.off: list = []
        self.bench: list = []
        self.faces: dict[str, np.ndarray] = {}
        self.photos: dict = {}
        self.sel = 0
        self.hover = 0
        self.drag = None
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Double-1>", lambda e: self.open_skins())
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<ButtonPress-3>", self._menu)
        self.refresh()

    # ---- dados ----------------------------------------------------------------
    def refresh(self):
        try:
            self.slots, self.off = core.slots(self.proj)
            self.bench = core.bench(self.proj)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Roster", str(e), parent=self.win)
            return
        if not self.slots:
            self.info.configure(text="Esta pasta não tem ui/menus/team_back (o palco do menu): não há lugares para mostrar.")
        else:
            used = sum(1 for s in self.slots if s.hero is not None)
            self.info.configure(text=f"{used} de {len(self.slots)} lugares ocupados   ·   arraste para trocar de lugar   ·   "
                                     f"duplo clique abre Skins e HUDs   ·   botão direito: mais opções")
        self.lb.delete(0, "end")
        self.bench_items = []
        for h in self.off:
            self.lb.insert("end", f"{h.get('charactername', h.get('name'))}  ({h.get('name')})  - no herostat, posição {h.get('menulocation') or '0'}")
            self.bench_items.append(("herostat", h))
        for h in self.bench:
            self.lb.insert("end", f"{h.get('charactername', h.get('name'))}  ({h.get('name')})  - guardado")
            self.bench_items.append(("banco", h))
        if self.sel > len(self.slots):
            self.sel = 0
        self.draw()
        self._load_faces()
        self.show_sel()

    def _load_faces(self):
        todo = [s.hero.clone() for s in self.slots if s.hero is not None and s.hero.get("name") not in self.faces]
        if not todo:
            return
        proj = self.proj

        def work():
            for h in todo:
                try:
                    self.faces[h.get("name")] = core.portrait(proj, h, (144, 118))
                except Exception:
                    self.faces[h.get("name")] = None
            try:
                self.win.after(0, self.draw)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    # ---- desenho ----------------------------------------------------------------
    def _cols(self):
        n = len(self.slots)
        return 1 if n == 0 else min(16, n, math.ceil(math.sqrt(n * 3.2)))

    def _menu_mode(self) -> bool:
        return getattr(self, "layout_var", None) is not None and self.layout_var.get() == "Como no menu"

    def _menu_geom(self):
        """Escala do mapa do menu para o tamanho do canvas: (escala, deslocamento x, deslocamento y, largura, altura do cartão)."""
        c = self.canvas
        W, H = max(c.winfo_width(), 100), max(c.winfo_height(), 100)
        xs = [xy[0] for xy in core.MENU_XY.values()]
        ys = [xy[1] for xy in core.MENU_XY.values()]
        lo_x, hi_x, lo_y, hi_y = min(xs) - 60, max(xs) + 60, min(ys) - 50, max(ys) + 60
        extra = [s for s in self.slots if s.pad not in core.MENU_XY]
        strip = 90 if extra else 0  # lugares sem posição no mapa vão numa faixa embaixo
        kx = (W - 16) / (hi_x - lo_x)
        ky = min((H - 24) / (hi_y - lo_y + strip), kx * 2.2)  # estica na vertical para usar a tela (mesma ordem do menu)
        ox = (W - (hi_x - lo_x) * kx) / 2 - lo_x * kx
        oy = 12 + (H - 24 - (hi_y - lo_y + strip) * ky) / 2 - lo_y * ky
        cw = min(104 * kx, 120 * ky * 1.22)  # um pouco maior que o espaço: encosta/sobrepõe como no jogo
        return (kx, ky), ox, oy, cw, cw / 1.22

    def _order(self):
        """Ordem de desenho: no modo menu, as fileiras de trás primeiro (as da frente ficam por cima)."""
        idx = list(range(len(self.slots)))
        if self._menu_mode():
            idx.sort(key=lambda i: core.MENU_XY.get(self.slots[i].pad, (0, 10000))[1])
            for n in (self.sel, self.hover):  # selecionado e o do mouse por cima de todos
                if n and (n - 1) in idx:
                    idx.remove(n - 1)
                    idx.append(n - 1)
        return idx

    def cell(self, i):
        c = self.canvas
        W, H = max(c.winfo_width(), 100), max(c.winfo_height(), 100)
        if self._menu_mode():
            k, ox, oy, cw, ch = self._menu_geom()
            s = self.slots[i]
            xy = core.MENU_XY.get(s.pad)
            if xy is None:
                extra = [x for x in self.slots if x.pad not in core.MENU_XY]
                j = extra.index(s)
                ys = max(v[1] for v in core.MENU_XY.values()) + 110
                xy = (60 + j * 90, ys)
            x, y = xy[0] * k[0] + ox, xy[1] * k[1] + oy
            if (i + 1) == self.hover or (i + 1) == self.sel:  # cresce para ver melhor
                f = 1.6 if (i + 1) == self.hover else 1.3
                cw, ch = cw * f, ch * f
            return int(x - cw / 2), int(y - ch / 2), int(x + cw / 2), int(y + ch / 2)
        n = len(self.slots)
        cols = self._cols()
        rows = max(1, (n + cols - 1) // cols)
        pitch = max(8.0, min((W - 16) / cols, (H - 14) / rows * 1.13))
        step = pitch / 1.13
        row, col = divmod(i, cols)
        k = min(cols, n - row * cols)
        x = W * .5 + (col - k * .5) * pitch
        y = H * .5 + (row - rows * .5) * step
        return int(x + 2), int(y + 2), int(x + pitch - 2), int(y + step - 2)

    def hit(self, x, y):
        for i in reversed(self._order()):  # o que está desenhado por cima ganha
            x0, y0, x1, y1 = self.cell(i)
            if x0 - 2 <= x <= x1 + 2 and y0 - 2 <= y <= y1 + 2:
                return i + 1
        return 0

    def draw(self):
        c = self.canvas
        c.delete("all")
        if not self.slots:
            c.create_text(c.winfo_width() // 2, c.winfo_height() // 2, text="Sem palco de seleção nesta pasta.", fill=th.DIM, font=th.UI)
            return
        keep = {}
        target = self.hover if self.drag else 0
        if self._menu_mode():  # divisão entre a metade esquerda e a direita do palco
            k, ox, oy, cw, chh = self._menu_geom()
            xm = core.MENU_SPLIT * k[0] + ox
            c.create_line(xm, 4, xm, c.winfo_height() - 4, fill=th.mix(th.BG, th.DIM, .5), dash=(4, 4))
            c.create_text(xm - 8, 10, text="lado esquerdo do menu", anchor="ne", fill=th.DIM, font=th.UI_XS)
            c.create_text(xm + 8, 10, text="lado direito do menu", anchor="nw", fill=th.DIM, font=th.UI_XS)
        for i in self._order():
            s = self.slots[i]
            x0, y0, x1, y1 = self.cell(i)
            w, h = x1 - x0, y1 - y0
            if w < 6 or h < 6:
                continue
            c.create_rectangle(x0, y0, x1, y1, fill=th.mix(th.SURFACE, "#41525f", .5), outline="")
            if s.hero is not None:
                face = self.faces.get(s.hero.get("name"))
                if face is not None:
                    key = (s.hero.get("name"), w, h)
                    ph = self.photos.get(key)
                    if ph is None:
                        ph = ImageTk.PhotoImage(Image.fromarray(face, "RGBA").resize((w, h), Image.LANCZOS))
                    keep[key] = ph
                    c.create_image(x0, y0, image=ph, anchor="nw")
                else:
                    c.create_text((x0 + x1) // 2, (y0 + y1) // 2, text=s.name, fill=th.FG, font=th.UI_XS, width=w - 4, justify="center")
            else:
                m = max(3, min(7, w // 11))
                cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
                c.create_line(cx - m, cy, cx + m, cy, fill=th.DIM, width=2)
                c.create_line(cx, cy - m, cx, cy + m, fill=th.DIM, width=2)
            tw = min(th.px(24), w)
            c.create_rectangle(x0, y0, x0 + tw, y0 + min(th.px(15), h), fill="#0d161f", outline="")
            c.create_text(x0 + tw // 2, y0 + min(th.px(15), h) // 2, text=(f"{s.pad}" if self._menu_mode() else f"{s.number:02d}"),
                          fill="#f0f8ff", font=th.UI_XS)
            focus = (i + 1) == (target or self.sel)
            col = "#c0e678" if focus else (th.STRONG if (i + 1) == self.hover else ("#8d9eac" if s.hero is not None else "#4f6372"))
            c.create_rectangle(x0, y0, x1, y1, outline=col, width=3 if focus else 1)
        self.photos = keep
        if self.drag and self.drag[2]:
            s = self.slots[self.drag[0] - 1]
            c.create_text(self.drag[3], self.drag[4] - 14, text=s.name, fill=th.STRONG, font=th.UI_SB)

    # ---- mouse ----------------------------------------------------------------
    def _press(self, e):
        n = self.hit(e.x, e.y)
        if n:
            self.sel = n
            self.show_sel()
            st = getattr(self, "_stage", None)
            try:
                if st is not None and st.win.winfo_exists():
                    st.select(self.slots[n - 1].pad, notify=False)
            except tk.TclError:
                pass
            self.drag = [n, (e.x, e.y), False, e.x, e.y] if self.slots[n - 1].hero is not None else None
        self.draw()

    def _motion(self, e):
        if not self.drag:
            return
        sx, sy = self.drag[1]
        if abs(e.x - sx) + abs(e.y - sy) > 6:
            self.drag[2] = True
        self.drag[3], self.drag[4] = e.x, e.y
        self.hover = self.hit(e.x, e.y)
        self.canvas.configure(cursor="fleur" if self.drag[2] else "")
        self.draw()

    def _release(self, e):
        d = self.drag
        self.drag = None
        self.canvas.configure(cursor="")
        n = self.hit(e.x, e.y)
        if d and d[2] and n and n != d[0]:
            src = self.slots[d[0] - 1]
            dst = self.slots[n - 1]
            if _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
                return self.draw()
            other = _guard(self.win, "Roster", core.move, self.proj, src.hero.get("name"), dst.pad)
            self.sel = n
            self._changed(f"{src.name} foi para o lugar {dst.number}" + (f"; {dst.name} foi para o lugar {src.number}" if dst.hero is not None else ""))
            return
        self.draw()

    def _hover(self, e):
        n = self.hit(e.x, e.y)
        if n != self.hover:
            self.hover = n
            self.draw()
            if n:
                s = self.slots[n - 1]
                th.show_tip(self.canvas, f"menulocation {s.pad} · lugar {s.number} no seletor\n{s.name}" + (f"  ({s.hero.get('name')})" if s.hero is not None else ""),
                            e.x_root + 14, e.y_root + 10)
            else:
                th.hide_tip()

    def _menu(self, e):
        n = self.hit(e.x, e.y)
        if not n:
            return
        self.sel = n
        self.show_sel()
        self.draw()
        s = self.slots[n - 1]
        m = tk.Menu(self.win, tearoff=0)
        if s.hero is not None:
            m.add_command(label="Skins e HUDs...", command=self.open_skins)
            m.add_command(label="Verificar arquivos...", command=self.check)
            m.add_command(label="Mover para o lugar...", command=self.move_to)
            m.add_command(label="Mandar para o banco", command=self.to_bench)
            m.add_separator()
        m.add_command(label="Instalar personagem aqui (pasta ou ZIP)...", command=lambda: self.install(s.pad))
        m.add_command(label="Colocar do banco aqui...", command=self.from_bench)
        m.tk_popup(e.x_root, e.y_root)

    # ---- ações ----------------------------------------------------------------
    def cur(self):
        return self.slots[self.sel - 1] if 0 < self.sel <= len(self.slots) else None

    def show_sel(self):
        s = self.cur()
        if s is None:
            self.sel_lbl.configure(text="Clique num lugar.")
            for b in self.btns.values():
                b.configure(state="disabled")
            return
        if s.hero is None:
            self.sel_lbl.configure(text=f"Lugar {s.number}  ·  pad {s.pad}\nVazio")
        else:
            h = s.hero
            cs = core.costumes(h)
            st = core.starter_modes(self.proj, h.get("name"))
            self.sel_lbl.configure(text=f"Lugar {s.number}  ·  pad {s.pad}\n{s.name}\nNome interno: {h.get('name')}\n"
                                        f"{len(cs)} traje(s): {', '.join(c[1] for c in cs)}"
                                        + (f"\nTime inicial: {st}" if st else ""))
        for k, b in self.btns.items():
            try:
                b.configure(state="normal" if s.hero is not None else "disabled")
            except Exception:
                pass

    def open_stage(self):
        st = getattr(self, "_stage", None)
        try:
            alive = st is not None and st.win.winfo_exists()
        except tk.TclError:
            alive = False
        if alive:
            st.win.lift()
        else:
            self._stage = st = StageWindow(self.host, on_pick=self._stage_pick)
        cur = self.cur()
        if cur is not None:
            st.select(cur.pad)

    def _stage_pick(self, pad):
        n = next((s.number for s in self.slots if s.pad == pad), 0)
        if n:
            self.sel = n
            self.show_sel()
            self.draw()

    def _changed(self, msg):
        _after_change(self.host)
        self.refresh()
        st = getattr(self, "_stage", None)
        try:
            if st is not None and st.win.winfo_exists():
                st.reload()
        except tk.TclError:
            pass
        try:
            self.host.status(msg)
        except Exception:
            pass

    def open_skins(self):
        s = self.cur()
        if s is not None and s.hero is not None:
            CharacterWindow(self.host, s.hero.get("name"))

    def check(self):
        s = self.cur()
        if s is not None and s.hero is not None:
            CheckWindow(self.host, s.hero.get("name"))

    def sheet(self):
        s = self.cur()
        if s is None or s.hero is None:
            return
        c = self.proj.character(s.hero.get("name"))
        if c is not None and hasattr(self.host, "open_sheet"):
            self.host.open_sheet(c)

    def move_to(self):
        s = self.cur()
        if s is None or s.hero is None or _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
            return
        n = simpledialog.askinteger("Mover", f"Lugar de destino para {s.name} (1 a {len(self.slots)}).\n"
                                    "Se tiver alguém lá, os dois trocam.", minvalue=1, maxvalue=len(self.slots), parent=self.win)
        if not n:
            return
        dst = self.slots[n - 1]
        _guard(self.win, "Roster", core.move, self.proj, s.hero.get("name"), dst.pad)
        self.sel = n
        self._changed(f"{s.name} foi para o lugar {n}")

    def to_bench(self):
        s = self.cur()
        if s is None or s.hero is None or _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
            return
        name = s.hero.get("name")
        modes = core.starter_modes(self.proj, name)
        new = None
        if modes:
            others = [x for x in self.slots if x.hero is not None and x is not s and not core.starter_modes(self.proj, x.hero.get("name"))]
            if not others:
                return messagebox.showerror("Banco", "Ninguém disponível para assumir o lugar no time inicial.", parent=self.win)
            d = _toplevel(self.win, "Time inicial", 480, 420)
            d.transient(self.win)
            _lbl(d, f"{s.name} é do time inicial ({modes}).\nQuem entra no time no lugar dele?", bg=th.BG).pack(fill="x", padx=12, pady=10)
            lb = tk.Listbox(d, bg=th.BG, fg=th.FG, selectbackground=th.SEL, font=th.UI, borderwidth=0, highlightthickness=0)
            lb.pack(fill="both", expand=True, padx=12)
            for x in others:
                lb.insert("end", f"{x.name}  ({x.hero.get('name')})")
            lb.selection_set(0)
            res = {}
            b = tk.Frame(d, bg=th.BG)
            b.pack(fill="x", padx=12, pady=12)
            th.Button(b, text="Cancelar", command=d.destroy).pack(side="right")
            th.Button(b, text="Confirmar", style="Accent.TButton",
                      command=lambda: (res.update(i=lb.curselection()), d.destroy())).pack(side="right", padx=8)
            d.grab_set()
            self.win.wait_window(d)
            if not res.get("i"):
                return
            new = others[res["i"][0]].hero.get("name")
        elif not messagebox.askyesno("Banco", f"Tirar {s.name} do menu?\n\nO bloco dele no herostat fica guardado no banco "
                                     "(e no 'Adicionar' do editor de herostat). Nenhum arquivo é apagado.", parent=self.win):
            return
        _guard(self.win, "Banco", core.send_to_bench, self.proj, name, new)
        self._changed(f"{s.name} foi para o banco" + (f"; {new} entrou no time inicial" if new else ""))

    def from_bench(self):
        s = self.cur()
        sel = self.lb.curselection()
        if s is None:
            return messagebox.showinfo("Banco", "Escolha um lugar no roster.", parent=self.win)
        if not sel:
            return messagebox.showinfo("Banco", "Escolha um personagem na lista do banco.", parent=self.win)
        if _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
            return
        kind, h = self.bench_items[sel[0]]
        if kind == "herostat":
            _guard(self.win, "Roster", core.move, self.proj, h.get("name"), s.pad)
        else:
            if s.hero is not None and not messagebox.askyesno("Banco", f"{s.name} sai do lugar {s.number} e vai para o banco. Continuar?",
                                                              parent=self.win):
                return
            _guard(self.win, "Roster", core.place_from_bench, self.proj, h, s.pad)
        self._changed(f"{h.get('charactername', h.get('name'))} entrou no lugar {s.number}")

    def install(self, pad: int | None = None):
        s = self.cur()
        InstallDialog(self.host, pad if pad is not None else (s.pad if s else None), on_done=self.refresh)


# ================================================================ palco 3D
class StageWindow:
    """Prévia do palco do menu de seleção: o mannequin de cada personagem no lugar (pad) dele, como no jogo."""

    def __init__(self, host, on_pick=None):
        from . import stage as _stage
        self._st = _stage
        self.host = host
        self.proj = host.proj
        self.on_pick = on_pick
        self.win = win = _toplevel(host, "Palco do menu (prévia 3D)", 1360, 820)
        th.dialog_header(win, "Palco do menu de seleção - onde cada personagem fica")
        top = tk.Frame(win, bg=th.BG)
        top.pack(fill="x", padx=12, pady=(8, 0))
        self.info = _lbl(top, "Carregando os mannequins...", "dim", th.UI_S, bg=th.BG)
        self.info.pack(side="left", fill="x", expand=True)
        self.nums = tk.BooleanVar(value=True)
        th.Check(top, text="Números dos lugares", variable=self.nums, command=lambda: self.view.redraw()).pack(side="right")
        th.Button(top, text="Câmera do menu", command=self.menu_camera).pack(side="right", padx=6)
        th.Button(top, text="Aproximar do escolhido", command=self.focus).pack(side="right", padx=6)
        th.Button(top, text="Recarregar", command=self.reload).pack(side="right", padx=6)
        body = tk.PanedWindow(win, orient="horizontal", bg=th.BG, sashwidth=6, borderwidth=0)
        body.pack(fill="both", expand=True, padx=12, pady=8)
        mid = tk.Frame(body, bg=th.BG)
        body.add(mid, minsize=th.px(500), width=th.px(1000))
        self.view = ModelView(mid)
        self.view.pack(fill="both", expand=True)
        self.view.min_area = 0.5
        self.view.overlay_fn = self._overlay
        self.view.canvas.bind("<ButtonPress-1>", self._down, add="+")
        self.view.canvas.bind("<ButtonRelease-1>", self._up, add="+")
        side = tk.Frame(body, bg=th.PANEL)
        body.add(side, minsize=th.px(240), width=th.px(300))
        _lbl(side, "LUGARES", "accent", th.UI_SB).pack(fill="x", padx=10, pady=(8, 4))
        self.lb = tk.Listbox(side, bg=th.BG, fg=th.FG, selectbackground=th.SEL, font=th.UI_S, borderwidth=0,
                             highlightthickness=0, exportselection=False)
        self.lb.pack(fill="both", expand=True, padx=8)
        self.lb.bind("<<ListboxSelect>>", lambda e: self._list_pick())
        self.lb.bind("<Double-1>", lambda e: self.focus())
        self.sel_lbl = _lbl(side, "", "fg", th.UI_S, wraplength=th.px(270))
        self.sel_lbl.pack(fill="x", padx=10, pady=8)
        _lbl(side, "Clique num personagem no palco ou na lista. Arraste para girar, roda para zoom. "
                   "É o mannequin de cada um (ui/models/mannequin/<número>01.igb) no pad dele.",
             "dim", th.UI_S, wraplength=th.px(270)).pack(fill="x", padx=10, pady=(0, 10))
        self.sel = None
        self.spots = {}
        self.slots = []
        self.reload()

    def reload(self):
        try:
            self.layout = self._st.load_layout(self.proj)
            self.slots, _ = core.slots(self.proj)
        except Exception as e:  # noqa: BLE001
            self.view.set_model(None, f"Não consegui ler o palco: {e}")
            return
        self.lb.delete(0, "end")
        for s in self.slots:
            self.lb.insert("end", f"{s.number:02d}  pad {s.pad:<3d} {s.name}")
        self.info.configure(text="Carregando os mannequins...")
        self.view.set_model(None, "Montando o palco (carregando os mannequins)...")
        slots = list(self.slots)

        def work():
            def prog(i, n):
                try:
                    self.win.after(0, lambda: self.info.configure(text=f"Carregando os mannequins... {i + 1}/{n}"))
                except Exception:
                    pass
            try:
                res = self._st.compose(self.proj, self.layout, slots, prog)
            except Exception as e:  # noqa: BLE001
                res = e
            try:
                self.win.after(0, lambda: self._ready(res))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def _ready(self, res):
        if isinstance(res, Exception):
            self.view.set_model(None, f"Não consegui montar o palco: {res}")
            return
        model, self.spots, missing = res
        if model is None:
            self.view.set_model(None, "Nenhum mannequin encontrado.")
            return
        for m in model.meshes:
            m.part = "palco"
        self.view.set_model(model)
        self.menu_camera()
        used = sum(1 for s in self.slots if s.hero is not None)
        self.info.configure(text=f"{used} personagens em {len(self.slots)} lugares  ·  cenário: {self.proj.rel(self.layout['path'])}"
                                 + (f"  ·  sem mannequin: {', '.join(missing)}" if missing else ""))
        if self.sel is not None:
            self.select(self.sel, notify=False)

    def menu_camera(self):
        if self.view.model is None:
            return
        self.view.prep = render.Prepared(self.view.model, self.view.hidden)
        yaw, pitch = self._st.camera_angles(self.layout, self.view.model.center)
        self.view.yaw, self.view.pitch, self.view.zoom = yaw, pitch, 2.1
        self.view.redraw()

    def focus(self):
        """Câmera de perto no lugar escolhido (os vizinhos continuam em volta, como no menu)."""
        if self.view.model is None or self.sel not in self.spots:
            return
        base, hgt = self.spots[self.sel]
        self.view.prep = render.Prepared(self.view.model, self.view.hidden,
                                         frame=(base + np.array([0, 0, hgt * 0.5]), max(hgt, 40) * 1.3))
        self.view.zoom = 1.0
        self.view.redraw()

    def select(self, pad, notify=True):
        self.sel = pad
        i = next((i for i, s in enumerate(self.slots) if s.pad == pad), None)
        if i is not None:
            self.lb.selection_clear(0, "end")
            self.lb.selection_set(i)
            self.lb.see(i)
            s = self.slots[i]
            self.sel_lbl.configure(text=f"Lugar {s.number}  ·  pad {s.pad}\n{s.name}" + (f"  ({s.hero.get('name')})" if s.hero is not None else ""))
        self.view.redraw()
        if notify and self.on_pick:
            self.on_pick(pad)

    def _list_pick(self):
        sel = self.lb.curselection()
        if sel:
            self.select(self.slots[sel[0]].pad)

    def _down(self, e):
        self._at = (e.x, e.y)

    def _up(self, e):
        a = getattr(self, "_at", None)
        if not a or abs(e.x - a[0]) + abs(e.y - a[1]) > 4 or not self.spots or self.view.prep is None:
            return
        w, h = max(self.view.canvas.winfo_width(), 32), max(self.view.canvas.winfo_height(), 32)
        cam = render.Camera(self.view.prep, w, h, self.view.yaw, self.view.pitch, self.view.zoom)
        best, bd = None, 1e9
        for pad, (base, hgt) in self.spots.items():
            pts = np.array([base, base + [0, 0, hgt * 0.5], base + [0, 0, hgt]])
            sx, sy, _ = cam.project(pts)
            for x, y in zip(sx, sy):
                d = (x - e.x) ** 2 + (y - e.y) ** 2
                if d < bd:
                    best, bd = pad, d
        if best is not None and bd < (th.px(60)) ** 2:
            self.select(best)

    def _overlay(self, img, zbuf, cam):
        from PIL import ImageDraw
        from . import fx
        parts = []
        if self.sel in self.spots:
            base, hgt = self.spots[self.sel]
            for j in range(28):  # anel no chão + coluna de luz no escolhido
                ang = 2 * np.pi * j / 28
                parts.append(fx.Particle(base + np.array([np.cos(ang) * 22, np.sin(ang) * 22, 1]), 9.0,
                                         np.array([0.75, 0.9, 0.45]), 0.9, fx.texture(self.proj, ""), "additive"))
            for j in range(10):
                parts.append(fx.Particle(base + np.array([0, 0, hgt * j / 9]), 16.0, np.array([0.55, 0.75, 0.35]), 0.25,
                                         fx.texture(self.proj, ""), "additive"))
        img = fx.composite(img, np.full_like(zbuf, -np.inf), cam, parts) if parts else img
        if self.nums.get() and self.spots:
            d = ImageDraw.Draw(img)
            num_of = {s.pad: s.number for s in self.slots}
            for pad, (base, hgt) in self.spots.items():
                sx, sy, _ = cam.project(np.array([base]))
                x, y = float(sx[0]), float(sy[0]) + 4
                txt = f"{num_of.get(pad, 0):02d}"
                col = (192, 230, 120) if pad == self.sel else (230, 236, 240)
                d.rectangle([x - 9, y, x + 9, y + 13], fill=(13, 22, 31))
                d.text((x - 7, y), txt, fill=col)
        return img


# ============================================================ instalar personagem
class InstallDialog:
    """Instala um personagem a partir da pasta do mod (ou de um .zip) num lugar do roster."""

    def __init__(self, host, pad: int | None = None, path: str | None = None, on_done=None):
        self.host = host
        self.proj = host.proj
        self.on_done = on_done
        self.src = None
        self.plan = None
        self.win = win = _toplevel(host, "Instalar personagem", 980, 720)
        th.dialog_header(win, "Instalar personagem (pasta do mod ou .zip)")
        win.protocol("WM_DELETE_WINDOW", self.close)
        row = tk.Frame(win, bg=th.BG)
        row.pack(fill="x", padx=12, pady=(10, 4))
        th.Button(row, text="Escolher pasta...", command=self.pick_dir).pack(side="left")
        th.Button(row, text="Escolher .zip...", command=self.pick_zip).pack(side="left", padx=6)
        self.src_lbl = _lbl(row, "Nada escolhido", "dim", th.UI_S, bg=th.BG)
        self.src_lbl.pack(side="left", padx=8, fill="x", expand=True)
        row2 = tk.Frame(win, bg=th.BG)
        row2.pack(fill="x", padx=12, pady=4)
        _lbl(row2, "Personagem:", bg=th.BG).pack(side="left")
        self.char_cb = ttk.Combobox(row2, state="readonly", width=40)
        self.char_cb.pack(side="left", padx=8)
        self.char_cb.bind("<<ComboboxSelected>>", lambda e: self.preview())
        _lbl(row2, "Lugar:", bg=th.BG).pack(side="left", padx=(12, 0))
        self.slot_cb = ttk.Combobox(row2, state="readonly", width=40)
        self.slot_cb.pack(side="left", padx=8)
        self.slot_cb.bind("<<ComboboxSelected>>", lambda e: self.preview())
        try:
            self.slots, _ = core.slots(self.proj)
        except Exception:
            self.slots = []
        self.slot_cb["values"] = [f"{s.number:02d}  (pad {s.pad})  -  {s.name}" for s in self.slots]
        if self.slots:
            want = pad if pad is not None else next((s.pad for s in self.slots if s.hero is None), self.slots[0].pad)
            self.slot_cb.current(next((i for i, s in enumerate(self.slots) if s.pad == want), 0))
        self.text = extras._text(win)
        self.text.pack(fill="both", expand=True, padx=12, pady=8)
        b = tk.Frame(win, bg=th.BG)
        b.pack(fill="x", padx=12, pady=(0, 12))
        th.Button(b, text="Fechar", command=self.close).pack(side="right")
        self.ok = th.Button(b, text="Instalar", style="Accent.TButton", command=self.do_install)
        self.ok.pack(side="right", padx=8)
        extras.show_plan(self.text, "Escolha a pasta do personagem (a que tem actors, data, packages...) ou o .zip baixado.\n\n"
                                    "O QUE ACONTECE:\n"
                                    "  Os arquivos do personagem (actors, hud, data/powerstyles, talents, packages, efeitos, sons do personagem...)\n"
                                    "  são copiados para a pasta do jogo, com backup do que for substituído.\n"
                                    "  O bloco dele entra no herostat no lugar escolhido. Se o lugar tiver alguém, esse vai para o banco.\n"
                                    "  Não são copiados: herostat/charinfo do mod, common.igb, team_character.igb e bancos de voz gerais.\n")
        if path:
            self.open(path)

    def close(self):
        if self.src:
            self.src.close()
        self.win.destroy()

    def pick_dir(self):
        p = filedialog.askdirectory(parent=self.win, title="Pasta do personagem", initialdir=th.default_dir("mods"))
        if p:
            self.open(p)

    def pick_zip(self):
        p = filedialog.askopenfilename(parent=self.win, title="ZIP do personagem", filetypes=[("ZIP", "*.zip")],
                                       initialdir=th.default_dir("mods"))
        if p:
            self.open(p)

    def open(self, path):
        if self.src:
            self.src.close()
            self.src = None
        self.src = _guard(self.win, "Instalar personagem", core.Source, path)
        if not self.src:
            return
        self.chars = self.src.characters()
        self.src_lbl.configure(text=f"{path}   ->   conteúdo em {self.src.root}")
        self.char_cb["values"] = [f"{c.display}   ({c.name})" for c in self.chars]
        if not self.chars:
            extras.show_plan(self.text, "! Nenhum personagem encontrado: a pasta precisa de um herostat do personagem (.txt/.xml/.json) "
                                        "ou dos pacotes packages/generated/characters/<nome>_<skin>.pkgb.")
            self.ok.configure(state="disabled")
            return
        self.char_cb.current(0)
        self.preview()

    def preview(self):
        if not self.src or not self.chars or not self.slots:
            return
        c = self.chars[self.char_cb.current()]
        s = self.slots[self.slot_cb.current()]
        self.plan = _guard(self.win, "Instalar personagem", core.plan_install, self.proj, self.src, c, s.pad)
        p = self.plan
        if p is None:
            return
        lines = [f"{c.display} ({c.name}) no lugar {s.number} (pad {s.pad})", ""]
        if p.updating:
            lines.append("* Ele já está no herostat: o bloco é atualizado e ele vai para o lugar escolhido.")
        if p.replacing:
            lines.append(f"* {p.replacing} sai deste lugar " + ("e troca de lugar com ele." if p.updating else "e vai para o banco."))
        for e in p.errors:
            lines.append("! " + e)
        for w in p.warnings:
            lines.append("* " + w)
        lines += ["", f"ARQUIVOS NOVOS ({len(p.new)}):"] + ["  " + r for r in p.new[:400]]
        if len(p.new) > 400:
            lines.append(f"  ... e mais {len(p.new) - 400}")
        lines += ["", f"ARQUIVOS SUBSTITUÍDOS ({len(p.overwrite)}) - o atual vai para os backups:"] + ["* " + r for r in p.overwrite]
        lines += ["", f"Iguais ao que já está no jogo: {len(p.same)}"]
        extras.show_plan(self.text, "\n".join(lines))
        self.ok.configure(state="disabled" if p.errors else "normal")

    def do_install(self):
        if not self.plan or self.plan.errors or _dirty_herostat(self.host, self.win, getattr(self, 'book', None)):
            return
        c = self.chars[self.char_cb.current()]
        s = self.slots[self.slot_cb.current()]
        if self.plan.overwrite and not messagebox.askyesno("Instalar personagem",
                                                           f"{len(self.plan.overwrite)} arquivo(s) do jogo serão substituídos (com backup). Continuar?",
                                                           parent=self.win):
            return
        n = _guard(self.win, "Instalar personagem", core.install, self.proj, self.src, c, s.pad, self.plan)
        if n is None:
            return
        _after_change(self.host)
        try:
            self.host.status(f"{c.display} instalado no lugar {s.number}: {n} arquivo(s) copiados (backup do que foi substituído)")
        except Exception:
            pass
        messagebox.showinfo("Instalar personagem", f"{c.display} instalado no lugar {s.number}.\n{n} arquivo(s) copiados.\n\n"
                            "Comece um jogo novo (ou recarregue) para ver no menu.", parent=self.win)
        if self.on_done:
            try:
                self.on_done()
            except Exception:
                pass
        self.close()


# ================================================================== verificação
class CheckWindow:
    COLORS = {core.ATTENTION: "err", core.REVIEW: "warn", core.GOOD: "ok", core.INFO: "info"}

    def __init__(self, host, name: str, book=None):
        self.host = host
        self.book = book or core.Book(host.proj, "herostat")
        self.proj = self.book.proj
        s = core.hero(self.book.root(), name)
        title = s.get("charactername", name) if s is not None else name
        self.win = win = _toplevel(host, f"Verificar - {title}", 1000, 700)
        th.dialog_header(win, f"Verificar arquivos - {title}")
        if s is None:
            _lbl(win, f"{name} não está no herostat.", "err", bg=th.BG).pack(padx=12, pady=12)
            return
        rows = core.check(self.book, s)
        n = {k: sum(1 for r in rows if r.state == k) for k in self.COLORS}
        _lbl(win, f"{n[core.ATTENTION]} precisam de atenção   ·   {n[core.REVIEW]} para revisar   ·   {n[core.GOOD]} ok",
             "strong", th.UI_B, bg=th.BG).pack(fill="x", padx=12, pady=(8, 4))
        pan = tk.PanedWindow(win, orient="vertical", bg=th.BG, sashwidth=6, borderwidth=0)
        pan.pack(fill="both", expand=True, padx=12, pady=8)
        f = tk.Frame(pan, bg=th.BG)
        pan.add(f, minsize=th.px(200), height=th.px(420))
        tv = ttk.Treeview(f, columns=("st", "area", "t"), show="headings", selectmode="browse")
        for c, t, w in (("st", "Estado", 90), ("area", "Área", 110), ("t", "Item", 640)):
            tv.heading(c, text=t)
            tv.column(c, width=th.px(w), stretch=c == "t")
        sb = ttk.Scrollbar(f, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)
        tv.tag_configure("err", foreground=th.ERR_SOFT)
        tv.tag_configure("warn", foreground=th.WARN)
        tv.tag_configure("ok", foreground=th.OK)
        tv.tag_configure("info", foreground=th.DIM)
        order = {core.ATTENTION: 0, core.REVIEW: 1, core.INFO: 2, core.GOOD: 3}
        self.rows = sorted(rows, key=lambda r: order[r.state])
        for i, r in enumerate(self.rows):
            tv.insert("", "end", iid=str(i), values=(r.state, r.area, r.title), tags=(self.COLORS[r.state],))
        th.tree_tooltips(tv)
        self.detail = extras._text(pan, height=6)
        pan.add(self.detail, minsize=th.px(100))
        tv.bind("<<TreeviewSelect>>", lambda e: self._show(tv))
        tv.bind("<Double-1>", lambda e: self._open(tv))
        b = tk.Frame(win, bg=th.BG)
        b.pack(fill="x", padx=12, pady=(0, 12))
        _lbl(b, "Duplo clique abre o arquivo (IGB no visualizador; engb/xmlb no editor).", "dim", th.UI_S, bg=th.BG).pack(side="left")
        th.Button(b, text="Fechar", command=win.destroy).pack(side="right")
        th.Button(b, text="Copiar relatório", command=lambda: self._copy(title)).pack(side="right", padx=8)

    def _show(self, tv):
        sel = tv.selection()
        if sel:
            r = self.rows[int(sel[0])]
            extras.show_plan(self.detail, f"{r.title}\n{r.detail}")

    def _open(self, tv):
        sel = tv.selection()
        if not sel:
            return
        r = self.rows[int(sel[0])]
        if not r.path:
            return
        if r.path.lower().endswith(".igb"):
            IgbViewer(self.host, r.path)
        elif r.path.lower().endswith((".engb", ".xmlb", ".pkgb")) and hasattr(self.host, "open_file"):
            self.host.open_file(r.path)

    def _copy(self, title):
        txt = f"Verificação - {title}\n\n" + "\n\n".join(f"[{r.state}] {r.area} | {r.title}\n{r.detail}" for r in self.rows)
        self.win.clipboard_clear()
        self.win.clipboard_append(txt)
