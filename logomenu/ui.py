"""Janela do logo do menu: prévia do menu do jogo com o logo por cima, tamanho e posição, e gravação.

Recebe um 'host' com .proj (o App do MUA Studio ou o StandaloneHost de __main__.py). Não importa app.py.
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import extras
import imgload
import theme as th

from . import core

TITLE = "Logo do menu"


class LogoWindow(tk.Toplevel):
    def __init__(self, host, master=None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host, self.proj = host, host.proj
        self.title("Logo do menu")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1360, 830, key="logomenu")
        th.dialog_header(self, "Logo do menu principal", "picture", th.PINK)
        self.image = None          # PIL RGBA sem margens; None = o logo original
        self.place = core.Place()
        self._bg: dict = {}
        self._drag = None
        self._job = None
        self._photo = None
        side = tk.Frame(self, bg=th.PANEL, width=th.px(330))
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        self._build_side(side)
        self.cv = tk.Canvas(self, bg=th.BG, highlightthickness=0)
        self.cv.pack(side="left", fill="both", expand=True, padx=(10, 4), pady=10)
        self.cv.bind("<Configure>", lambda e: self.refresh())
        self.cv.bind("<ButtonPress-1>", self._press)
        self.cv.bind("<B1-Motion>", self._move)
        self.cv.bind("<ButtonRelease-1>", lambda e: setattr(self, "_drag", None))
        self.cv.bind("<MouseWheel>", lambda e: self.resize(1.04 if e.delta > 0 else 1 / 1.04))
        miss = core.missing(self.proj.root)
        if miss:
            self.msg.configure(text="Faltam arquivos do menu nesta pasta de jogo: " + ", ".join(miss), fg=th.ERR_SOFT)
            self.b_load.state(["disabled"])
        else:
            got = core.load_state(self.proj.root) if core.is_ours(self.proj.root) else None
            if got:
                self.set_image(got[0], place=got[1])
        self._sync()

    # ================================================================== painel
    def _label(self, p, text="", kind=None, font=None, **pack):
        lb = tk.Label(p, text=text, bg=th.PANEL, fg=kind or th.DIM, font=font or th.UI_S, anchor="w", justify="left",
                      wraplength=th.px(300))
        lb.pack(fill="x", padx=14, **pack)
        return lb

    def _build_side(self, side):
        foot = tk.Frame(side, bg=th.PANEL)      # primeiro o rodapé: numa janela baixa quem rola é o resto
        foot.pack(side="bottom", fill="x", pady=(0, 10))
        self.msg = self._label(foot, pady=(6, 6))
        self.b_install = th.Button(foot, text="Gravar no jogo", style="Accent.TButton", command=self.install)
        self.b_install.pack(fill="x", padx=14, pady=2)
        self.b_export = th.Button(foot, text="Salvar numa pasta...", command=self.export)
        self.b_export.pack(fill="x", padx=14, pady=2)
        self.b_restore = th.Button(foot, text="Voltar ao logo original", command=self.restore)
        self.b_restore.pack(fill="x", padx=14, pady=2)
        sf = th.ScrollFrame(side, bg=th.PANEL)
        sf.pack(fill="both", expand=True)
        p = sf.inner
        self._label(p, "IMAGEM", font=th.H2, pady=(14, 4))
        fl = th.Flow(p)
        fl.pack(fill="x", padx=12)
        self.b_load = fl.add(th.Button(fl, text="Escolher imagem...", command=self.pick_file))
        self.b_edit = fl.add(th.Button(fl, text="Editar no Editor de Imagem", command=self.edit))
        self.info = self._label(p, pady=(6, 0))
        self.warn = self._label(p, kind=th.WARN_SOFT, pady=(4, 0))

        top, self.adj = p, tk.Frame(p, bg=th.PANEL)     # só aparece com uma imagem escolhida
        p = self.adj
        self._label(p, "TAMANHO E POSIÇÃO", font=th.H2, pady=(16, 2))
        self.v_w, self.v_x, self.v_z = tk.DoubleVar(), tk.DoubleVar(), tk.DoubleVar()
        for text, var, a, b in (("Tamanho", self.v_w, core.W_MIN, core.W_MAX), ("Horizontal", self.v_x, -80, 590),
                                ("Vertical", self.v_z, 10, 375)):
            row = tk.Frame(p, bg=th.PANEL)
            row.pack(fill="x", padx=14, pady=2)
            tk.Label(row, text=text, bg=th.PANEL, fg=th.FG, font=th.UI, width=10, anchor="w").pack(side="left")
            ttk.Scale(row, from_=a, to=b, variable=var, command=lambda _v: self._from_scales()).pack(
                side="left", fill="x", expand=True)
        self._label(p, "Na prévia: arraste o logo para mover, roda do mouse para mudar o tamanho.", font=th.UI_XS, pady=(4, 4))
        self.v_anim, self.v_light = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
        th.Check(p, text="Entrar voando pela direita", variable=self.v_anim, command=self._from_scales).pack(
            anchor="w", padx=14, pady=(2, 6))
        fl = th.Flow(p)
        fl.pack(fill="x", padx=12)
        fl.add(th.Button(fl, text="Posição padrão", command=self.reset_place))

        p = self.view_box = tk.Frame(top, bg=th.PANEL)
        p.pack(fill="x")
        self._label(p, "PRÉVIA", font=th.H2, pady=(16, 4))
        th.Check(p, text="Fundo claro na prévia", variable=self.v_light, command=self.refresh).pack(anchor="w", padx=14, pady=2)
        self._label(p, "O vídeo de fundo do menu não aparece aqui.", font=th.UI_XS, pady=(2, 0))

    def _sync(self):
        """Botões e controles conforme o que há na tela."""
        on = ["!disabled"] if self.image is not None else ["disabled"]
        for b in (self.b_install, self.b_export, self.b_edit):
            b.state(on)
        if self.image is None:
            self.adj.pack_forget()
        elif not self.adj.winfo_manager():
            self.adj.pack(fill="x", before=self.view_box)
        self.b_restore.state(["!disabled"] if core.has_originals(self.proj.root) and core.is_ours(self.proj.root) else ["disabled"])
        self.v_w.set(self.place.width)
        self.v_x.set(self.place.x)
        self.v_z.set(self.place.z)
        self.v_anim.set(not self.place.still)
        self._texts()

    def _texts(self):
        if self.image is None:
            self.info.configure(text="Este é o logo original. Escolha uma imagem para trocar: PNG ou PSD com fundo "
                                     "transparente, de preferência com 1000 pixels de largura ou mais.")
            self.warn.configure(text="")
        else:
            self.info.configure(text=f"{self.image.width} x {self.image.height} pixels, sem as margens vazias")
            self.warn.configure(text="\n".join(core.advice(self.image, self.place)))

    # ================================================================== imagem
    def set_image(self, im, place=None):
        try:
            self.image = core.trim(im)
        except ValueError as e:
            messagebox.showerror(TITLE, str(e), parent=self)
            return False
        if place is not None:
            self.place = place
        self._sync()
        self.refresh()
        return True

    def pick_file(self):
        p = filedialog.askopenfilename(parent=self, title="Imagem para o logo do menu", filetypes=imgload.TYPES)
        if p:
            self.load(p)

    def load(self, path):
        try:
            im = imgload.open_image(path)
        except Exception as e:
            return messagebox.showerror(TITLE, f"Não consegui abrir a imagem: {e}", parent=self)
        new = self.image is None
        if self.set_image(im):
            if new:
                self.reset_place()
            self.msg.configure(text="Ainda não gravado.", fg=th.DIM)

    def edit(self):
        try:
            import imagem
            imagem.open_editor(self.host if isinstance(self.host, tk.Misc) else None, image=self.image.copy(), title="Logo do menu",
                               on_apply=self._edited, apply_label="Usar no logo do menu", master=self)
        except Exception as e:
            messagebox.showerror(TITLE, f"Não consegui abrir o Editor de Imagem: {e}", parent=self)

    def _edited(self, im):
        if not self.winfo_exists() or not self.set_image(im):
            return False
        self.msg.configure(text="Ainda não gravado.", fg=th.DIM)
        return True

    # ================================================================== tamanho e posição
    def _set_place(self, **kw):
        if self.image is None:
            return
        self.place = core.Place(**{**self.place.as_dict(), **kw})
        self.msg.configure(text="Ainda não gravado.", fg=th.DIM)
        self._sync()
        self._later()

    def _from_scales(self):
        self._set_place(width=self.v_w.get(), x=self.v_x.get(), z=self.v_z.get(), still=not self.v_anim.get())

    def reset_place(self):
        """No lugar do logo original, sem passar da altura que ele ocupava."""
        d = core.Place()
        w = min(d.width, 140.0 * self.image.width / self.image.height)
        self._set_place(width=w, x=d.x, z=d.z)

    def resize(self, k):
        self._set_place(width=self.place.width * k)

    def _press(self, e):
        self._drag = (e.x, e.y, self.place.x, self.place.z)

    def _move(self, e):
        if self._drag and self.image is not None:
            x, y, px, pz = self._drag
            k = core.PX * self._zoom
            self._set_place(x=min(590, max(-80, px + (e.x - x) / k)), z=min(375, max(10, pz - (e.y - y) / k)))

    # ================================================================== prévia
    def _later(self):
        if self._job is None:
            self._job = self.after(15, self.refresh)

    def _background(self):
        key = (bool(self.v_light.get()), self.image is None)
        if key not in self._bg:
            try:
                self._bg[key] = core.menu_image(self.proj.root, light=key[0], original_logo=key[1])
            except Exception:
                from PIL import Image
                self._bg[key] = Image.new("RGB", core.VIEW, "gray")
        return self._bg[key]

    def refresh(self):
        if self._job is not None:
            self.after_cancel(self._job)
            self._job = None
        W, H = self.cv.winfo_width(), self.cv.winfo_height()
        if W < 50 or H < 50:
            return
        from PIL import Image, ImageTk
        z = self._zoom = min(W / core.VIEW[0], H / core.VIEW[1])
        size = (max(1, round(core.VIEW[0] * z)), max(1, round(core.VIEW[1] * z)))
        im = self._background().resize(size, Image.BILINEAR)
        if self.image is not None:
            x, y, w, h = (v * z for v in core.box_px(self.image.size, self.place))
            lg = self.image.resize((max(1, round(w)), max(1, round(h))), Image.LANCZOS if self._drag is None else Image.BILINEAR)
            im.paste(lg, (round(x), round(y)), lg)
        self._photo = ImageTk.PhotoImage(im)
        self.cv.delete("all")
        self.cv.create_image(W // 2, H // 2, image=self._photo)
        ox, oy = W / 2 - size[0] / 2, H / 2 - size[1] / 2
        for i, t in enumerate(("PLAY", "PLAY ONLINE", "OPTIONS", "REVIEW", "QUIT")):   # só para dar a noção do lugar
            self.cv.create_text(ox + 298 * z, oy + (365 + 66.5 * i) * z, text=t, anchor="w", fill=th.FAINT,
                                font=("Impact", -max(8, round(36 * z)), "italic"))

    # ================================================================== gravação
    def install(self):
        if self.image is None:
            return
        try:
            veil = th.busy(self, "Gravando o logo do menu...")
            self.update_idletasks()
            try:
                core.install(self.proj, self.image, self.place)
            finally:
                veil.close()
        except Exception as e:
            return messagebox.showerror(TITLE, f"Nada foi gravado: {e}", parent=self)
        self._sync()
        self.msg.configure(text="Gravado no jogo, com backup. Se o jogo estiver aberto, feche e abra de novo para ver.", fg=th.OK)

    def export(self):
        if self.image is None:
            return
        d = filedialog.askdirectory(parent=self, title="Pasta onde salvar os arquivos do logo")
        if not d:
            return
        try:
            veil = th.busy(self, "Gravando o logo do menu...")
            self.update_idletasks()
            try:
                core.export(self.proj.root, self.image, self.place, d)
            finally:
                veil.close()
        except Exception as e:
            return messagebox.showerror(TITLE, f"Não consegui salvar: {e}", parent=self)
        self.msg.configure(text=f"Salvo em {d}, nas mesmas pastas do jogo.", fg=th.OK)

    def restore(self):
        if not messagebox.askyesno(TITLE, "Pôr de volta o logo original do menu?\n(o logo atual fica no backup)", parent=self):
            return
        try:
            core.restore(self.proj)
        except Exception as e:
            return messagebox.showerror(TITLE, f"Nada foi gravado: {e}", parent=self)
        self.image, self.place = None, core.Place()
        self._bg.clear()
        self._sync()
        self.refresh()
        self.msg.configure(text="Logo original de volta. Se o jogo estiver aberto, feche e abra de novo para ver.", fg=th.OK)
