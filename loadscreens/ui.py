"""Galeria de telas de loading: seções por ato/personagem, miniaturas, prévia e edição.

Recebe um 'host' com .proj (o App do MUA Studio ou o StandaloneHost de __main__.py). Não importa app.py.
Edição usa o Editor de Imagem (módulo imagem/) e a leitura/gravação de .igb da Galeria (galeria/igb.py).
"""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import theme as th
import extras

from . import core

THUMB_W = 200


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "err": th.ERR_SOFT,
          "accent": th.ACCENT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


class LoadscreenWindow(tk.Toplevel):
    def __init__(self, host, master=None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host, self.proj = host, host.proj
        self.title("Loadscreens (telas de loading)")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1500, 900, key="loadscreens")
        th.dialog_header(self, "Loadscreens  ·  telas de loading do jogo", "film", th.PINK)
        self.screens: list[core.Screen] = []
        self.cur: core.Screen | None = None
        self.cards: dict[str, dict] = {}
        self.photos: dict[str, object] = {}
        self._q: queue.Queue = queue.Queue()
        self._gen = 0
        pw = ttk.Panedwindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self._build_left(pw)
        self._build_grid(pw)
        self._build_right(pw)
        self.after(100, self._poll)
        self.reload()

    # ================================================================== esquerda: seções
    def _build_left(self, pw):
        left = tk.Frame(pw, bg=th.PANEL, width=th.px(320))
        left.pack_propagate(False)
        pw.add(left, weight=0)
        self.q = tk.StringVar()
        th.SearchEntry(left, self.q, "Número, personagem ou zona...", bg=th.BG).pack(fill="x", padx=8, pady=(8, 4))
        self.q.trace_add("write", lambda *a: self._schedule())
        self.show_missing = tk.BooleanVar(value=False)
        th.Check(left, text="mostrar trajes sem tela", variable=self.show_missing, command=self.fill_grid).pack(
            anchor="w", padx=8, pady=4)
        f = ttk.Frame(left)
        f.pack(fill="both", expand=True, padx=8, pady=4)
        self.sec = ttk.Treeview(f, columns=("n",), show="tree headings", selectmode="browse")
        self.sec.heading("#0", text="Seção")
        self.sec.heading("n", text="Telas")
        self.sec.column("#0", width=th.px(150), stretch=True)
        self.sec.column("n", width=th.px(135), minwidth=th.px(135), stretch=False, anchor="e")
        self.sec.pack(fill="both", expand=True)
        self.sec.bind("<<TreeviewSelect>>", lambda e: self.fill_grid())
        _lbl(left, "Ato = telas de zona/chefe (data/zoneinfo).\nPersonagens = número do traje (skin).\n"
                   "Sem uso = nada do mod cita.", "dim", th.UI_XS).pack(fill="x", padx=8, pady=(4, 10))
        self._fill_job = None

    def _schedule(self):
        if self._fill_job:
            self.after_cancel(self._fill_job)
        self._fill_job = self.after(250, self.fill_grid)

    # ================================================================== centro: grade
    def _build_grid(self, pw):
        mid = tk.Frame(pw, bg=th.BG)
        pw.add(mid, weight=3)
        self.grid_info = _lbl(mid, "", "dim", th.UI_S, bg=th.BG)
        self.grid_info.pack(fill="x", padx=10, pady=(6, 2))
        self.sf = th.ScrollFrame(mid, bg=th.BG)
        self.sf.pack(fill="both", expand=True)
        self.grid = None

    def _card(self, parent, s: core.Screen):
        bg = th.PANEL
        fr = tk.Frame(parent, bg=bg, highlightthickness=2, highlightbackground=th.LINE, cursor="hand2")
        img = tk.Label(fr, bg=th.BG, width=THUMB_W, height=THUMB_W // 2,
                       text="(sem tela)" if s.missing else "carregando...", fg=th.FAINT, font=th.UI_S)
        img.pack(fill="x", padx=4, pady=(4, 2))
        num = s.number or s.stem
        head = tk.Label(fr, text=num, bg=bg, fg=th.WARN_SOFT if s.missing else th.STRONG, font=th.UI_B, anchor="w")
        head.pack(fill="x", padx=6)
        sel = self.sec.selection()
        title = s.hero_title if (s.hero_title and sel and sel[0] == "Personagens") else s.title
        sub = tk.Label(fr, text=title if title != num else "", bg=bg, fg=th.DIM, font=th.UI_S, anchor="w",
                       wraplength=th.px(THUMB_W - 10), justify="left")
        sub.pack(fill="x", padx=6, pady=(0, 6))
        for w in (fr, img, head, sub):
            w.bind("<Button-1>", lambda e, s=s: self.pick(s))
            w.bind("<Double-1>", lambda e, s=s: (self.pick(s), self.edit()))
        th.tooltip(fr, lambda s=s: "\n".join(s.detail))
        return {"frame": fr, "img": img}

    def reload(self):
        try:
            self.screens = core.catalog(self.proj)
        except Exception as e:
            return messagebox.showerror("Loadscreens", f"Não consegui ler as telas: {e}", parent=self)
        sel = self.sec.selection()
        keep = sel[0] if sel else "Personagens"
        self.sec.delete(*self.sec.get_children())
        self.sec.insert("", "end", iid="*", text="Todas", values=(sum(1 for s in self.screens if not s.missing),))
        for name in core.SECTIONS:
            n = sum(1 for s in self.screens if name in s.sections and not s.missing)
            miss = sum(1 for s in self.screens if name in s.sections and s.missing)
            if n or miss:
                self.sec.insert("", "end", iid=name, text=name, values=(f"{n}" + (f" (+{miss} sem tela)" if miss else ""),))
        self.sec.selection_set(keep if self.sec.exists(keep) else "*")
        self.fill_grid()

    def visible(self) -> list[core.Screen]:
        sel = self.sec.selection()
        sec = sel[0] if sel else "*"
        q = self.q.get().strip().lower()
        out = []
        for s in self.screens:
            if s.missing and not self.show_missing.get():
                continue
            if sec != "*" and sec not in s.sections:
                continue
            if q and q not in f"{s.stem} {s.title} {' '.join(s.detail)} {s.review}".lower():
                continue
            out.append(s)
        return out

    def fill_grid(self):
        self._fill_job = None
        for w in self.sf.inner.winfo_children():
            w.destroy()
        self.cards = {}
        self.grid = th.CardGrid(self.sf.inner, minw=THUMB_W + 14, gap=10, bg=th.BG)
        self.grid.pack(fill="both", expand=True, padx=10, pady=6)
        vis = self.visible()
        for s in vis:
            c = self._card(self.grid, s)
            self.cards[s.stem] = c
            self.grid.add(c["frame"])
        miss = sum(1 for s in vis if s.missing)
        self.grid_info.configure(text=f"{len(vis)} tela(s)" + (f"  ·  {miss} traje(s) ainda sem tela (amarelo)" if miss else "")
                                 + "  ·  clique = detalhes, duplo clique = editar")
        self.sf.top()
        self._gen += 1
        gen = self._gen
        todo = [(s.stem, s.path) for s in vis if s.path and s.stem not in self.photos]
        for s in vis:
            if s.stem in self.photos:
                self._set_thumb(s.stem, self.photos[s.stem])
        if todo:
            threading.Thread(target=self._thumbs, args=(todo, gen), daemon=True).start()
        if self.cur is not None and self.cur.stem in self.cards:
            self._highlight(self.cur.stem)

    def _thumbs(self, todo, gen):
        for stem, path in todo:
            if gen != self._gen:
                return
            try:
                im = core.thumb(path, THUMB_W)
            except Exception as e:
                im = e
            self._q.put((gen, stem, im))

    def _poll(self):
        try:
            from PIL import ImageTk
            for _ in range(40):
                gen, stem, im = self._q.get_nowait()
                if isinstance(im, Exception):
                    c = self.cards.get(stem)
                    if c:
                        c["img"].configure(text=f"erro: {im}"[:60], fg=th.ERR_SOFT)
                    continue
                ph = ImageTk.PhotoImage(im)
                self.photos[stem] = ph
                self._set_thumb(stem, ph)
        except queue.Empty:
            pass
        except Exception:
            pass
        if self.winfo_exists():
            self.after(60, self._poll)

    def _set_thumb(self, stem, ph):
        c = self.cards.get(stem)
        if c and c["img"].winfo_exists():
            c["img"].configure(image=ph, text="", width=ph.width(), height=ph.height())

    def _highlight(self, stem):
        for k, c in self.cards.items():
            if c["frame"].winfo_exists():
                c["frame"].configure(highlightbackground=th.ACCENT if k == stem else th.LINE)

    # ================================================================== direita: detalhe
    def _build_right(self, pw):
        self.pane = th.DetailPane(pw, "picture", "Nenhuma tela escolhida",
                                  "Clique numa tela da grade para ver os detalhes, trocar a imagem ou usá-la no carregamento de uma zona.")
        self.pane.configure(width=th.px(420))
        pw.add(self.pane, weight=0)
        right = self.pane.body
        self.big = tk.Label(right, bg=th.BG, text="", fg=th.FAINT, font=th.UI)
        self.big.pack(fill="x", padx=10, pady=(10, 6))
        self.d_title = _lbl(right, "", "strong", th.UI_B, wraplength=th.px(395))
        self.d_title.pack(fill="x", padx=12)
        self.d_info = _lbl(right, "", "dim", th.UI_S, wraplength=th.px(395))
        self.d_info.pack(fill="x", padx=12, pady=(2, 8))
        fl = th.Flow(right)
        fl.pack(fill="x", padx=10, pady=4)
        self.b_edit = fl.add(th.Button(fl, text="Editar no Editor de Imagem", style="Accent.TButton", command=self.edit))
        fl.add(th.Button(fl, text="Trocar por imagem...", command=self.replace_from_file))
        fl.add(th.Button(fl, text="Exportar PNG...", command=self.export))
        fl.add(th.Button(fl, text="Abrir pasta", command=self.open_folder))
        _lbl(right, "ZONAS", "dim", th.H2).pack(fill="x", padx=12, pady=(12, 2))
        _lbl(right, "Ponha esta tela no carregamento de uma zona do jogo (data/zoneinfo, como as telas de chefe).",
             "dim", th.UI_XS, wraplength=th.px(395)).pack(fill="x", padx=12)
        zf = tk.Frame(right, bg=th.PANEL)
        zf.pack(fill="x", padx=10, pady=4)
        self.zone_items = [(z.get("name"), f"Ato {z.get('act')} · {z.get('savename') or z.get('name')}   ({z.get('name')})"
                            + (f"   [{z.get('loading').split('/')[-1]}]" if z.get("loading") else ""))
                           for z in core.zones(self.proj)]
        self.zone_cb = extras.SearchCombo(zf, values=[t for _n, t in self.zone_items], width=46)
        self.zone_cb.pack(fill="x")
        fz = th.Flow(right)
        fz.pack(fill="x", padx=10, pady=4)
        fz.add(th.Button(fz, text="Usar esta tela na zona", command=self.zone_set))
        fz.add(th.Button(fz, text="Tirar a tela da zona", command=self.zone_clear))
        self.msg = _lbl(right, "", "dim", th.UI_S, wraplength=th.px(395))
        self.msg.pack(fill="x", padx=12, pady=(10, 8))

    def pick(self, s: core.Screen):
        self.cur = s
        self.pane.show(True)
        self._highlight(s.stem)
        self.d_title.configure(text=f"{s.number or s.stem}   ·   {s.title or s.stem}")
        info = list(s.detail)
        if s.path:
            try:
                w, h = core.size_of(s.path)
                info.insert(0, f"{self.proj.rel(s.path)}   ·   {w} x {h}")
            except Exception as e:
                info.insert(0, f"{self.proj.rel(s.path)}   ·   não consegui ler: {e}")
        self.d_info.configure(text="\n".join(info))
        self.b_edit.configure(text="Criar no Editor de Imagem" if s.missing else "Editar no Editor de Imagem")
        self.msg.configure(text="")
        if s.zones:
            zn = s.zones[0][1]
            i = next((k for k, (n, _t) in enumerate(self.zone_items) if n == zn), -1)
            if i >= 0:
                self.zone_cb.current(i)
        self._show_big(s)

    def _show_big(self, s):
        if not s.path:
            self.big.configure(image="", text="Este traje ainda não tem tela de loading.\nCrie no Editor de Imagem ou troque "
                                                "por uma imagem (fica .igb 2048x1024 como as outras).", height=10)
            return
        try:
            from PIL import Image, ImageTk
            im = Image.fromarray(core.image(s.path)).convert("RGB")
            im.thumbnail((th.px(400), th.px(400)), Image.LANCZOS)
            self._big_photo = ImageTk.PhotoImage(im)
            self.big.configure(image=self._big_photo, text="", height=self._big_photo.height())
        except Exception as e:
            self.big.configure(image="", text=f"Não consegui mostrar: {e}")

    # ---- edição ---------------------------------------------------------------------------------
    def _apply_image(self, s: core.Screen, pil_image):
        try:
            dst = core.write(self.proj, s, pil_image)
        except Exception as e:
            messagebox.showerror("Loadscreens", f"Nada foi gravado: {e}", parent=self)
            return False
        self.photos.pop(s.stem, None)
        stem = s.stem
        self.reload()
        s2 = next((x for x in self.screens if x.stem == stem), None)
        if s2 is not None:
            self.pick(s2)
        self.msg.configure(text=f"Gravado em {self.proj.rel(dst)} (o arquivo de antes foi para a pasta de backups).", fg=th.OK)
        return True

    def edit(self):
        s = self.cur
        if s is None:
            return
        try:
            import imagem
        except Exception as e:
            return messagebox.showerror("Loadscreens", f"O Editor de Imagem (pasta imagem/) não está disponível: {e}", parent=self)
        title = f"Loading {s.number or s.stem}" + (f" - {s.title}" if s.title else "")
        apply = lambda img, s=s: self._apply_image(s, img)  # noqa: E731
        try:
            if s.path:
                from PIL import Image
                image = Image.fromarray(core.image(s.path))
                imagem.open_editor(self.host if isinstance(self.host, tk.Misc) else None, image=image, title=title,
                                   on_apply=apply, apply_label="Gravar na tela de loading", master=self)
            else:
                imagem.open_editor(self.host if isinstance(self.host, tk.Misc) else None, title=title, on_apply=apply,
                                   apply_label="Gravar na tela de loading", preset="Tela de loading (1024 x 512)", master=self)
        except Exception as e:
            messagebox.showerror("Loadscreens", f"Não consegui abrir o Editor de Imagem: {e}", parent=self)

    def replace_from_file(self):
        s = self.cur
        if s is None:
            return
        p = filedialog.askopenfilename(parent=self, title="Imagem para a tela de loading",
                                       filetypes=[("Imagens", "*.png *.jpg *.jpeg *.bmp *.tga *.webp"), ("Todos", "*.*")])
        if not p:
            return
        from PIL import Image
        try:
            with Image.open(p) as im:
                img = im.convert("RGBA")
        except Exception as e:
            return messagebox.showerror("Loadscreens", f"Não consegui abrir a imagem: {e}", parent=self)
        if messagebox.askyesno("Loadscreens", f"Gravar {os.path.basename(p)} na tela {s.number or s.stem}?\n"
                               "A imagem é ajustada ao tamanho da tela (corta as sobras, sem distorcer).", parent=self):
            self._apply_image(s, img)

    def export(self):
        s = self.cur
        if s is None or not s.path:
            return
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=f"loading_{s.stem}.png",
                                         filetypes=[("PNG", "*.png")])
        if p:
            try:
                core.export_png(s, p)
                self.msg.configure(text=f"Exportado: {p}", fg=th.OK)
            except Exception as e:
                messagebox.showerror("Loadscreens", str(e), parent=self)

    def open_folder(self):
        os.startfile(core.loading_dir(self.proj))

    # ---- zonas ----------------------------------------------------------------------------------
    def _zone(self):
        i = self.zone_cb.current()
        return self.zone_items[i][0] if i >= 0 else None

    def zone_set(self):
        s, z = self.cur, self._zone()
        if s is None or not z:
            return self.msg.configure(text="Escolha uma tela e uma zona.", fg=th.WARN_SOFT)
        if s.missing:
            return self.msg.configure(text="Crie a tela antes de pôr numa zona.", fg=th.WARN_SOFT)
        if not messagebox.askyesno("Loadscreens", f"Ao entrar em {z}, o jogo mostra a tela {s.stem}?\n(data/zoneinfo, com backup)",
                                   parent=self):
            return
        self._zone_write(z, s.stem)

    def zone_clear(self):
        z = self._zone()
        if not z:
            return
        if messagebox.askyesno("Loadscreens", f"Tirar a tela própria de {z}? (volta a usar a do time/genérica)", parent=self):
            self._zone_write(z, None)

    def _zone_write(self, z, stem):
        try:
            files = core.set_zone_loading(self.proj, z, stem)
        except Exception as e:
            return messagebox.showerror("Loadscreens", f"Nada foi gravado: {e}", parent=self)
        cur = self.cur.stem if self.cur else None
        self.zone_items = [(x.get("name"), f"Ato {x.get('act')} · {x.get('savename') or x.get('name')}   ({x.get('name')})"
                            + (f"   [{x.get('loading').split('/')[-1]}]" if x.get("loading") else ""))
                           for x in core.zones(self.proj)]
        self.zone_cb.set_values([t for _n, t in self.zone_items])
        self.reload()
        s2 = next((x for x in self.screens if x.stem == cur), None)
        if s2 is not None:
            self.pick(s2)
        self.msg.configure(text=f"zoneinfo gravado ({len(files)} arquivo(s), com backup).", fg=th.OK)
