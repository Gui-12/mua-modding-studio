"""Janela do módulo Lugares: zonas por ato, nome do lugar (ponto de extração/save), imagem e onde o nome aparece.

Recebe um 'host' com .proj (o App do MUA Studio ou o StandaloneHost de __main__.py). Não importa app.py.
"""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import theme as th
import extras

from . import core

ON, OFF = "☑", "☐"


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "err": th.ERR_SOFT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


class PlacesWindow(tk.Toplevel):
    def __init__(self, host, master=None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host, self.proj = host, host.proj
        self.title("Lugares (zonas, pontos de extração)")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1500, 900, key="lugares")
        th.dialog_header(self, "Lugares  ·  nome e imagem de cada zona do jogo", "folder", th.OK)
        self.cur = None
        self.refs: list[core.Ref] = []
        self.checked: set = set()
        self._search_job = None
        self._gen = 0
        pw = ttk.Panedwindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self._build_list(pw)
        self._build_main(pw)
        self.fill_list()

    # ================================================================== lista
    def _build_list(self, pw):
        left = tk.Frame(pw, bg=th.PANEL, width=th.px(330))
        left.pack_propagate(False)
        pw.add(left, weight=0)
        self.q = tk.StringVar()
        th.SearchEntry(left, self.q, "Filtrar lugar ou mapa...", bg=th.BG).pack(fill="x", padx=8, pady=(8, 4))
        self.q.trace_add("write", lambda *a: self.fill_list())
        self.only_ext = tk.BooleanVar(value=False)
        th.Check(left, text="só com ponto de extração", variable=self.only_ext, command=self.fill_list).pack(anchor="w", padx=8)
        f = ttk.Frame(left)
        f.pack(fill="both", expand=True, padx=8, pady=6)
        self.lt = ttk.Treeview(f, columns=("map",), show="tree headings", selectmode="browse")
        self.lt.heading("#0", text="Lugar")
        self.lt.heading("map", text="Mapa")
        self.lt.column("#0", width=th.px(170))
        self.lt.column("map", width=th.px(110))
        self.lt.tag_configure("ext", foreground=th.OK)
        self.lt.tag_configure("base", foreground=th.ACCENT)
        sb = ttk.Scrollbar(f, orient="vertical", command=self.lt.yview)
        self.lt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.lt.pack(fill="both", expand=True)
        th.tree_tooltips(self.lt)
        self.lt.bind("<<TreeviewSelect>>", lambda e: self._picked())
        leg = tk.Frame(left, bg=th.PANEL)
        leg.pack(fill="x", padx=8, pady=(0, 8))
        _lbl(leg, "Legenda:", "dim", th.UI_XS).pack(side="left", padx=(0, 6))
        th.chip(leg, "✦ ponto de extração", "ok", font=th.UI_XS).pack(side="left", padx=(0, 6))
        th.chip(leg, "✦ base", "info", font=th.UI_XS).pack(side="left")

    def fill_list(self, select=None):
        q = self.q.get().strip().lower()
        self.lt.delete(*self.lt.get_children())
        acts = {}
        for z in core.zones(self.proj):
            name, sn = z.get("name"), z.get("savename") or ""
            if self.only_ext.get() and z.get("extraction") != "true":
                continue
            if q and q not in f"{name} {sn}".lower():
                continue
            a = z.get("act") or "?"
            if a not in acts:
                acts[a] = self.lt.insert("", "end", iid="a:" + a, text=f"Ato {a}" if a in "12345" else f"Outros ({a})", open=True)
            tags = ("base",) if z.get("towncenter") == "true" else ("ext",) if z.get("extraction") == "true" else ()
            mark = "  ✦" if z.get("extraction") == "true" else ""
            self.lt.insert(acts[a], "end", iid="z:" + name, text=(sn or name) + mark, values=(name.split("/", 1)[-1],), tags=tags)
        sel = select or (self.cur.get("name") if self.cur is not None else None)
        if sel and self.lt.exists("z:" + sel):
            self.lt.see("z:" + sel)
            self.lt.selection_set("z:" + sel)

    def _picked(self):
        sel = [i for i in self.lt.selection() if i.startswith("z:")]
        if sel:
            self.open(sel[0][2:])

    # ================================================================== principal
    def _build_main(self, pw):
        self.pane = th.DetailPane(pw, "folder", "Nenhum lugar escolhido",
                                  "Escolha uma zona na lista para mudar o nome, a imagem do ponto de extração e ver o mapa.")
        pw.add(self.pane, weight=1)
        main = self.pane.body
        self.head = _lbl(main, "Escolha um lugar à esquerda.", "strong", th.UI_B)
        self.head.pack(fill="x", padx=12, pady=(8, 0))
        self.sub = _lbl(main, "", "dim", th.UI_S)
        self.sub.pack(fill="x", padx=12)
        nf = tk.Frame(main, bg=th.PANEL)
        nf.pack(fill="x", padx=12, pady=(8, 4))
        _lbl(nf, "Nome do lugar:").pack(side="left")
        self.new_name = tk.StringVar()
        ttk.Entry(nf, textvariable=self.new_name, width=40).pack(side="left", padx=8)
        self.new_name.trace_add("write", lambda *a: self._update_preview())
        self.itab = tk.BooleanVar(value=False)
        th.Check(nf, text="também no italiano (.itab)", variable=self.itab).pack(side="left", padx=8)
        self.apply_btn = th.Button(nf, text="Aplicar o nome novo", style="Accent.TButton", command=self.apply)
        self.apply_btn.pack(side="right")

        row = tk.Frame(main, bg=th.PANEL)
        row.pack(fill="x", padx=12, pady=6)
        # imagem do ponto de extração
        box = tk.Frame(row, bg=th.PANEL)
        box.pack(side="left", anchor="n")
        _lbl(box, "IMAGEM DO PONTO DE EXTRAÇÃO", "dim", th.H2).pack(fill="x")
        self.shot = tk.Label(box, bg=th.BG, width=th.px(200), height=th.px(200), text="", fg=th.FAINT)
        self.shot.pack(pady=4)
        fl = th.Flow(box)
        fl.pack(fill="x")
        fl.add(th.Button(fl, text="Editar", command=self.edit_image))
        fl.add(th.Button(fl, text="Trocar...", command=self.replace_image))
        fl.add(th.Button(fl, text="Exportar...", command=self.export_image))
        self.shot_lbl = _lbl(box, "", "dim", th.UI_XS, wraplength=th.px(230))
        self.shot_lbl.pack(fill="x")
        # mapa com saídas
        mbox = tk.Frame(row, bg=th.PANEL)
        mbox.pack(side="left", fill="both", expand=True, padx=(16, 0))
        _lbl(mbox, "MAPA E SAÍDAS (duplo clique numa saída = abre o lugar vizinho)", "dim", th.H2).pack(fill="x")
        import automap_ui
        self.mapc = automap_ui.MapCanvas(mbox, on_double=self._map_double)
        self.mapc.configure(height=th.px(250))
        self.mapc.cv.configure(height=th.px(250))
        self.mapc.pack(fill="both", expand=True, pady=4)
        self.load_lbl = _lbl(mbox, "", "dim", th.UI_S)
        self.load_lbl.pack(fill="x")
        lb = th.Flow(mbox)
        lb.pack(fill="x")
        lb.add(th.Button(lb, text="Abrir em Loadscreens", command=self.open_loadscreens))
        lb.add(th.Button(lb, text="Abrir no Trocar NPC do mapa", command=self.open_spawner))
        lb.add(th.Button(lb, text="Texturas do mapa...", command=self.open_textures))

        _lbl(main, "ONDE O NOME APARECE  (clique para marcar/desmarcar; só o marcado muda)", "dim", th.H2).pack(
            fill="x", padx=12, pady=(10, 2))
        rf = ttk.Frame(main)
        rf.pack(fill="both", expand=True, padx=12, pady=(0, 4))
        self.rt = ttk.Treeview(rf, columns=("now", "new"), show="tree headings", selectmode="browse")
        self.rt.heading("#0", text="Onde")
        self.rt.heading("now", text="Texto atual")
        self.rt.heading("new", text="Fica assim")
        self.rt.column("#0", width=th.px(330))
        self.rt.column("now", width=th.px(330))
        self.rt.column("new", width=th.px(330))
        self.rt.tag_configure("off", foreground=th.FAINT)
        self.rt.tag_configure("grp", font=th.UI_B)
        sb = ttk.Scrollbar(rf, orient="vertical", command=self.rt.yview)
        self.rt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.rt.pack(fill="both", expand=True)
        th.tree_tooltips(self.rt)
        self.rt.bind("<ButtonRelease-1>", self._toggle)
        self.msg = _lbl(main, "", "dim", th.UI_S, wraplength=th.px(1000))
        self.msg.pack(fill="x", padx=12, pady=(2, 8))

    def open(self, name: str):
        z = core.zone(self.proj, name)
        if z is None:
            return
        self.cur = z
        self.pane.show(True)
        sn = z.get("savename") or ""
        flags = []
        if z.get("extraction") == "true":
            flags.append("tem ponto de extração")
        if z.get("towncenter") == "true":
            flags.append("base (towncenter)")
        self.head.configure(text=f"{sn or name}   ({name})")
        self.sub.configure(text=f"Ato {z.get('act')}  ·  " + ("  ·  ".join(flags) or "sem ponto de extração") +
                                f"  ·  data/zoneinfo.engb (savename)")
        self.new_name.set(sn)
        self._show_image()
        self._show_map()
        self.refs, self.checked = [], set()
        self.rt.delete(*self.rt.get_children())
        self.msg.configure(text="Procurando onde o nome aparece...", fg=th.DIM)
        self._gen += 1
        gen = self._gen
        box = []

        def work():
            try:
                box.append(core.references(self.proj, name, sn))
            except Exception as e:
                box.append(e)

        def poll():
            if gen != self._gen or not self.winfo_exists():
                return
            if not box:
                return self.after(150, poll)
            if isinstance(box[0], Exception):
                return self.msg.configure(text=f"Erro na busca: {box[0]}", fg=th.ERR_SOFT)
            self.refs = box[0]
            self.checked = {r.key for r in self.refs if not r.other_zone}
            self._fill_refs()
            n_other = sum(1 for r in self.refs if r.other_zone)
            self.msg.configure(text=f"'{sn}' aparece em {len(self.refs)} lugar(es) além do zoneinfo." +
                                    (f" {n_other} saída(s) levam a OUTRA zona com o mesmo nome: vêm desmarcadas." if n_other else ""),
                               fg=th.DIM)
        threading.Thread(target=work, daemon=True).start()
        self.after(150, poll)

    # ---- imagem -----------------------------------------------------------------------------------
    def _show_image(self):
        p = core.image_path(self.proj, self.cur)
        if not p:
            self.shot.configure(image="", text="sem imagem\n(Trocar... cria uma)")
            self.shot_lbl.configure(text="Esta zona não tem imagem de ponto de extração." if self.cur.get("extraction") != "true"
                                    else "O zoneinfo não aponta para uma imagem que exista.")
            return
        try:
            from PIL import Image, ImageTk
            im = Image.fromarray(core.image(p)).convert("RGB")
            im.thumbnail((th.px(200), th.px(200)), Image.LANCZOS)
            self._shot_photo = ImageTk.PhotoImage(im)
            self.shot.configure(image=self._shot_photo, text="", width=self._shot_photo.width(), height=self._shot_photo.height())
            self.shot_lbl.configure(text=self.proj.rel(p))
        except Exception as e:
            self.shot.configure(image="", text=f"erro: {e}")

    def _apply_image(self, img):
        try:
            dst = core.set_image(self.proj, self.cur.get("name"), img)
        except Exception as e:
            messagebox.showerror("Lugares", f"Nada foi gravado: {e}", parent=self)
            return False
        self.cur = core.zone(self.proj, self.cur.get("name"))
        self._show_image()
        self.msg.configure(text=f"Imagem gravada em {self.proj.rel(dst)} (com backup).", fg=th.OK)
        return True

    def edit_image(self):
        if self.cur is None:
            return
        try:
            import imagem
            from PIL import Image
            p = core.image_path(self.proj, self.cur)
            title = f"Extração - {self.cur.get('savename') or self.cur.get('name')}"
            kw = dict(title=title, on_apply=self._apply_image, apply_label="Gravar na imagem do lugar", master=self)
            if p:
                imagem.open_editor(self.host if isinstance(self.host, tk.Misc) else None, image=Image.fromarray(core.image(p)), **kw)
            else:
                imagem.open_editor(self.host if isinstance(self.host, tk.Misc) else None, preset="Retrato do menu (256 x 256)", **kw)
        except Exception as e:
            messagebox.showerror("Lugares", f"Não consegui abrir o Editor de Imagem: {e}", parent=self)

    def replace_image(self):
        if self.cur is None:
            return
        p = filedialog.askopenfilename(parent=self, title="Imagem do ponto de extração",
                                       filetypes=[("Imagens", "*.png *.jpg *.jpeg *.bmp *.tga *.webp"), ("Todos", "*.*")])
        if not p:
            return
        from PIL import Image
        try:
            with Image.open(p) as im:
                img = im.convert("RGBA")
        except Exception as e:
            return messagebox.showerror("Lugares", f"Não consegui abrir a imagem: {e}", parent=self)
        if messagebox.askyesno("Lugares", f"Gravar {os.path.basename(p)} como imagem de {self.cur.get('savename')}?\n"
                               "(ajustada ao tamanho 256x256, cortando as sobras)", parent=self):
            self._apply_image(img)

    def export_image(self):
        p = core.image_path(self.proj, self.cur) if self.cur is not None else None
        if not p:
            return
        dst = filedialog.asksaveasfilename(parent=self, defaultextension=".png",
                                           initialfile=os.path.basename(p)[:-4] + ".png", filetypes=[("PNG", "*.png")])
        if dst:
            from PIL import Image
            Image.fromarray(core.image(p)).save(dst)
            self.msg.configure(text=f"Exportado: {dst}", fg=th.OK)

    # ---- mapa -------------------------------------------------------------------------------------
    def _show_map(self):
        import automap
        name = self.cur.get("name")
        zp = automap.find(self.proj.root, name)
        self.mapc.load(zp, "" if zp else "Sem minimapa para este lugar.")
        marks = []
        p = core.map_engb(self.proj, name)
        if p:
            try:
                import xmlb
                root = xmlb.load_file(p)
                pos = {}
                for ei in root.children:
                    if ei.name == "entinst":
                        for inst in ei.children:
                            try:
                                x, y = (float(t) for t in (inst.get("pos") or "").split()[:2])
                            except ValueError:
                                continue
                            pos.setdefault(ei.get("type"), []).append((x, y))
                zs = {z.get("name").lower(): z for z in core.zones(self.proj)}
                for e in root.children:
                    if e.name != "entity":
                        continue
                    cls = (e.get("classname") or "").lower()
                    for x, y in pos.get(e.get("name"), []):
                        if cls == "zonelinkent" and e.get("nextzone"):
                            dest = core.full_zone(name, e.get("nextzone"))
                            dz = zs.get(dest.lower())
                            marks.append({"key": "z:" + e.get("name"), "x": x, "y": y, "kind": "link", "zone": dest,
                                          "label": e.get("description") or dest.rsplit("/", 1)[-1],
                                          "tip": f"saída para {dest}" + (f" ({dz.get('savename')})" if dz is not None else "")})
                        elif cls == "playerstartent":
                            marks.append({"key": "p:" + e.get("name"), "x": x, "y": y, "kind": "start", "label": "",
                                          "tip": f"entrada vindo de {e.get('prevzone')}" if e.get("prevzone") else "início"})
                        elif "extraction" in (e.get("actscript") or "") or (e.get("description") or "").endswith("Access Point"):
                            marks.append({"key": "x:" + e.get("name"), "x": x, "y": y, "kind": "neutral",
                                          "label": "extração", "tip": e.get("description") or "ponto de extração"})
            except Exception:
                pass
        self.mapc.set_markers(marks, keep_view=False)
        ld = self.cur.get("loading")
        self.load_lbl.configure(text=f"Tela de loading própria: {ld.split('/')[-1]}" if ld else
                                "Tela de loading: a do time ou a genérica (o zoneinfo não define uma).")

    def _map_double(self, m):
        z = m.get("zone")
        if m.get("kind") == "link" and z and core.zone(self.proj, z) is not None:
            self.fill_list(z)
            self.open(z)

    def open_loadscreens(self):
        try:
            import loadscreens
            ld = (self.cur.get("loading") or "").split("/")[-1] if self.cur is not None else None
            loadscreens.open_loadscreens(self.host, select=ld or None)
        except Exception as e:
            messagebox.showerror("Lugares", f"Não consegui abrir o Loadscreens: {e}", parent=self)

    def open_spawner(self):
        if self.cur is None:
            return
        try:
            import spawner
            spawner.open_spawner(self.host, map_rel=self.cur.get("name"))
        except Exception as e:
            messagebox.showerror("Lugares", f"Não consegui abrir o Trocar NPC do mapa: {e}", parent=self)

    def open_textures(self):
        if self.cur is None:
            return
        import maptex
        maptex.open_map_textures(self.host, self.cur.get("name"), self)

    # ---- referências e renome ---------------------------------------------------------------------
    def _fill_refs(self):
        t = self.rt
        t.delete(*t.get_children())
        old, new = (self.cur.get("savename") or ""), self.new_name.get().strip()
        for g, title in core.GROUPS:
            rs = [r for r in self.refs if r.group == g]
            if not rs:
                continue
            n_on = sum(1 for r in rs if r.key in self.checked)
            gid = t.insert("", "end", iid="g:" + g, text=f"{ON if n_on == len(rs) else OFF} {title}  ({n_on}/{len(rs)})",
                           open=g in ("exit", "objective"), tags=("grp",))
            for i, r in enumerate(rs):
                on = r.key in self.checked
                after = core.replaced(r.text, old, new) if (new and on) else r.text
                t.insert(gid, "end", iid=f"r:{self.refs.index(r)}", text=f"{ON if on else OFF} {r.where}" +
                         (f"  (leva a {r.other_zone})" if r.other_zone else ""),
                         values=(r.text, after if on else "(não muda)"), tags=() if on else ("off",))

    def _update_preview(self):
        if self._search_job:
            self.after_cancel(self._search_job)
        self._search_job = self.after(200, self._fill_refs) if self.cur is not None and self.refs else None

    def _toggle(self, e):
        iid = self.rt.identify_row(e.y)
        if not iid or self.rt.identify_region(e.x, e.y) not in ("tree", "cell"):
            return
        if iid.startswith("r:"):
            r = self.refs[int(iid[2:])]
            self.checked.symmetric_difference_update({r.key})
        elif iid.startswith("g:"):
            rs = [r for r in self.refs if r.group == iid[2:]]
            keys = {r.key for r in rs}
            if keys <= self.checked:
                self.checked -= keys
            else:
                self.checked |= keys
        yv = self.rt.yview()[0]
        opened = {i for i in self.rt.get_children() if self.rt.item(i, "open")}
        self._fill_refs()
        for i in opened:
            if self.rt.exists(i):
                self.rt.item(i, open=True)
        self.rt.yview_moveto(yv)

    def apply(self):
        if self.cur is None:
            return
        old, new = (self.cur.get("savename") or ""), self.new_name.get().strip()
        if not new or new == old:
            return self.msg.configure(text="Escreva o nome novo do lugar.", fg=th.WARN_SOFT)
        sel = [r for r in self.refs if r.key in self.checked]
        files = sorted({self.proj.rel(r.file) for r in sel})
        L = [f"'{old}' -> '{new}'", "", "data/zoneinfo.engb (nome no ponto de extração, no save e no mapa)" +
             ("  +  .itab (italiano)" if self.itab.get() else "")]
        for g, title in core.GROUPS:
            n = sum(1 for r in sel if r.group == g)
            if n:
                L.append(f"{title}: {n}")
        L += ["", "ARQUIVOS:"] + [f"  {f}" for f in files[:40]] + (["  ..."] if len(files) > 40 else [])
        L += ["", "Tudo vai antes para a pasta de backups."]
        if not extras.confirm_plan(self, "Renomear lugar", "\n".join(L), "Renomear"):
            return
        try:
            written = core.rename(self.proj, self.cur.get("name"), old, new, sel, self.itab.get())
        except Exception as e:
            return messagebox.showerror("Lugares", f"Parou no meio: {e}\nO que foi gravado antes está na pasta de backups.", parent=self)
        if hasattr(self.host, "editors"):
            try:
                extras.reload_tabs(self.host, written)
            except Exception:
                pass
        name = self.cur.get("name")
        self.fill_list(name)
        self.open(name)
        self.msg.configure(text=f"Renomeado para '{new}' ({len(written)} arquivo(s), com backup).", fg=th.OK)
