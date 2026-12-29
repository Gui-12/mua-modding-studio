"""Texturas de um mapa: o .igb do mapa (maps/<zona>.igb) traz as texturas embutidas, cada uma com o nome do arquivo
original (u:/art_360/final_textures/tiles/stark/stk_floor_glass.png). Aqui dá para ver todas, exportar, editar no
Editor de Imagem e carregar por cima (mesmo tamanho e formato; as versões menores são refeitas; backup do anterior).

Sufixos dos artistas: _n = relevo (normal map), _s = brilho (specular), _g = luz própria (glow); o resto é a cor.
open_map_textures(host, zone_or_path, master=None).  Não importa app.py.
"""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

import imgload
import theme as th
import extras

THUMB = 150
KINDS = [("*", "Todas"), ("cor", "Cor"), ("normal", "Relevo (_n)"), ("brilho", "Brilho (_s)"), ("luz", "Luz (_g)")]
FMT = {13: "DXT1", 14: "DXT1", 15: "DXT3", 16: "DXT5", 7: "RGBA", 5: "RGB", 65536: "paleta 256", 65537: "paleta 16"}


def kind_of(label: str) -> str:
    stem = os.path.splitext(label)[0].lower()
    stem = stem.rsplit("-", 1)[0] if stem.rsplit("-", 1)[-1].isdigit() else stem
    for suf, k in (("_n", "normal"), ("_s", "brilho"), ("_g", "luz")):
        if stem.endswith(suf):
            return k
    return "cor"


def map_igb(root: str, zone: str) -> str | None:
    """'act1/stark/stark1' ou um caminho de .igb/.engb -> maps/.../stark1.igb."""
    z = (zone or "").replace("\\", "/")
    if os.path.isabs(z) or os.path.isfile(z):
        p = os.path.splitext(z)[0] + ".igb"
        return p if os.path.isfile(p) else None
    p = os.path.join(root, "maps", *z.strip("/").split("/")) + ".igb"
    return p if os.path.isfile(p) else None


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "err": th.ERR_SOFT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


class MapTexturesWindow(tk.Toplevel):
    def __init__(self, host, path: str, master=None, incoming=None, incoming_name: str = ""):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host, self.proj, self.path = host, getattr(host, "proj", None), path
        self.incoming, self.incoming_name = incoming, incoming_name  # imagem mandada pelo Editor de Imagem
        rel = self.proj.rel(path) if self.proj is not None and hasattr(self.proj, "rel") else path
        self.title(f"Texturas do mapa - {os.path.basename(path)}")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1400, 880, key="maptex")
        th.dialog_header(self, f"Texturas do mapa  ·  {rel}", "image", th.PINK)
        self.texs: list[dict] = []
        self.cur = None
        self.cards: dict[int, dict] = {}
        self.photos: dict[int, object] = {}
        self._q: queue.Queue = queue.Queue()
        self._job = None
        pw = ttk.Panedwindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        mid = tk.Frame(pw, bg=th.BG)
        pw.add(mid, weight=3)
        top = tk.Frame(mid, bg=th.BG)
        top.pack(fill="x", padx=10, pady=(8, 2))
        self.q = tk.StringVar()
        th.SearchEntry(top, self.q, "Nome da textura ou pasta (floor, wall, stark...)", bg=th.BG).pack(
            side="left", fill="x", expand=True)
        self.q.trace_add("write", lambda *a: self._schedule())
        self.kind = tk.StringVar(value="cor")
        kf = tk.Frame(mid, bg=th.BG)
        kf.pack(fill="x", padx=10, pady=2)
        for k, lab in KINDS:
            ttk.Radiobutton(kf, text=lab, value=k, variable=self.kind, command=self.fill).pack(side="left", padx=(0, 10))
        self.info = _lbl(mid, "Lendo o mapa...", "dim", th.UI_S, bg=th.BG)
        self.info.pack(fill="x", padx=10, pady=(2, 2))
        self.sf = th.ScrollFrame(mid, bg=th.BG)
        self.sf.pack(fill="both", expand=True)
        self._build_right(pw)
        self.after(80, self._poll)
        self.load()

    # ------------------------------------------------------------ direita
    def _build_right(self, pw):
        r = tk.Frame(pw, bg=th.PANEL, width=th.px(380))
        r.pack_propagate(False)
        pw.add(r, weight=0)
        if self.incoming is not None:
            ban = tk.Frame(r, bg=th.mix(th.PANEL, th.ACCENT, .25))
            ban.pack(fill="x", padx=10, pady=(10, 0))
            _lbl(ban, "Imagem do Editor pronta: escolha uma textura e clique em 'Aplicar a imagem do Editor'.",
                 "strong", th.UI_S, bg=ban.cget("bg"), wraplength=th.px(340)).pack(fill="x", padx=8, pady=6)
            th.Button(ban, text="Aplicar a imagem do Editor aqui", style="Accent.TButton",
                      command=self.apply_incoming).pack(fill="x", padx=8, pady=(0, 4))
            self.inc_all = tk.BooleanVar(value=True)
            th.Check(ban, text="também nos outros mapas com esta textura", variable=self.inc_all).pack(
                anchor="w", padx=8, pady=(0, 6))
        box = tk.Frame(r, bg=th.BG, width=th.px(350), height=th.px(200))
        box.pack_propagate(False)
        box.pack(padx=10, pady=(10, 6))
        self.big = tk.Label(box, bg=th.BG, text="Escolha uma textura.", fg=th.FAINT, font=th.UI_S)
        self.big.pack(fill="both", expand=True)
        self.d_name = _lbl(r, "", "strong", th.UI_B, wraplength=th.px(350))
        self.d_name.pack(fill="x", padx=12)
        self.d_info = _lbl(r, "", "dim", th.UI_S, wraplength=th.px(350))
        self.d_info.pack(fill="x", padx=12, pady=(2, 8))
        for txt, cmd, st in (("Editar no Editor de Imagem...", self.edit, "Accent.TButton"),
                             ("Carregar imagem por cima...", self.replace, None),
                             ("Exportar PNG...", self.export, None)):
            b = th.Button(r, text=txt, command=cmd, **({"style": st} if st else {}))
            b.pack(fill="x", padx=12, pady=3)
        _lbl(r, "OUTROS MAPAS E MOVIMENTO", "dim", th.UI_XS).pack(fill="x", padx=12, pady=(10, 2))
        self.users_lbl = _lbl(r, "", "dim", th.UI_XS, wraplength=th.px(350))
        self.users_lbl.pack(fill="x", padx=12)
        th.Button(r, text="Copiar esta textura para os outros mapas...", command=self.copy_to_others).pack(
            fill="x", padx=12, pady=3)
        th.Button(r, text="Deixar esta textura em movimento...", command=self.make_moving).pack(fill="x", padx=12, pady=3)
        th.Button(r, text="Exportar todas para uma pasta...", command=self.export_all).pack(fill="x", padx=12, pady=3)
        self._idx = None
        threading.Thread(target=self._load_index, daemon=True).start()
        _lbl(r, "A troca grava dentro do .igb do mapa, no mesmo tamanho e formato. Cada mapa tem as próprias cópias: "
                "use 'Copiar para os outros mapas' para levar a mesma imagem. Backups + Histórico (Simulations).",
             "dim", th.UI_XS, wraplength=th.px(350)).pack(fill="x", padx=12, pady=(8, 0))

    # ------------------------------------------------------------ carregar
    def load(self):
        self.info.configure(text="Lendo as texturas do mapa (alguns segundos)...")
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            from galeria import igb
            with open(self.path, "rb") as f:
                data = f.read()
            flip = igb.stored_upside_down(data, self.path)
            texs = igb.skin_textures(data, flip=flip)
            for t in texs:
                t["kind"] = kind_of(t["label"])
            self._q.put(("texs", texs))
            from PIL import Image
            for t in texs:
                if t["rgba"] is None:
                    continue
                im = Image.fromarray(t["rgba"], "RGBA")
                im.thumbnail((th.px(THUMB), th.px(THUMB)))
                self._q.put(("thumb", (t["n"], im)))
        except Exception as e:  # noqa: BLE001
            self._q.put(("err", e))

    def _poll(self):
        try:
            from PIL import ImageTk
            for _ in range(30):
                what, val = self._q.get_nowait()
                if what == "idx":
                    self._idx = val
                    if self.cur is not None:
                        self._show_users(self.cur)
                elif what == "err":
                    self.info.configure(text=f"Não consegui ler as texturas: {val}", fg=th.ERR_SOFT)
                elif what == "texs":
                    self.texs, self.photos = val, {}
                    self.fill()
                    keep = getattr(self, "_after_load", None)
                    if keep is not None:
                        self._after_load = None
                        t = next((t for t in self.texs if t["n"] == keep), None)
                        if t:
                            self.pick(t)
                else:
                    n, im = val
                    self.photos[n] = ImageTk.PhotoImage(im)
                    c = self.cards.get(n)
                    if c:
                        c["img"].configure(image=self.photos[n], text="", width=0, height=0)
        except queue.Empty:
            pass
        except tk.TclError:
            return
        if self.winfo_exists():
            self.after(50, self._poll)

    def _schedule(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(250, self.fill)

    def visible(self):
        k, q = self.kind.get(), self.q.get().strip().lower()
        return [t for t in self.texs if (k == "*" or t["kind"] == k) and (not q or q in (t.get("file") or t["label"]).lower())]

    def fill(self):
        self._job = None
        for w in self.sf.inner.winfo_children():
            w.destroy()
        self.cards = {}
        grid = th.CardGrid(self.sf.inner, minw=THUMB + 14, gap=8, bg=th.BG)
        grid.pack(fill="both", expand=True, padx=10, pady=6)
        vis = self.visible()
        for t in vis:
            fr = tk.Frame(grid, bg=th.PANEL, highlightthickness=2, highlightbackground=th.LINE, cursor="hand2")
            ph = self.photos.get(t["n"])
            img = tk.Label(fr, bg=th.BG, image=ph, fg=th.FAINT, font=th.UI_S) if ph else \
                tk.Label(fr, bg=th.BG, text="...", fg=th.FAINT, font=th.UI_S, width=12, height=6)
            img.pack(padx=4, pady=(4, 2))
            name = tk.Label(fr, text=t["label"], bg=th.PANEL, fg=th.STRONG, font=th.UI_S, anchor="w",
                            wraplength=th.px(THUMB), justify="left")
            name.pack(fill="x", padx=6)
            sub = tk.Label(fr, text=f"#{t['n']}  ·  {t['w']}x{t['h']}", bg=th.PANEL, fg=th.DIM, font=th.UI_XS, anchor="w")
            sub.pack(fill="x", padx=6, pady=(0, 4))
            for w in (fr, img, name, sub):
                w.bind("<Button-1>", lambda e, t=t: self.pick(t))
                w.bind("<Double-1>", lambda e, t=t: (self.pick(t), self.edit()))
            self.cards[t["n"]] = {"frame": fr, "img": img}
            grid.add(fr)
        by = {k: sum(1 for t in self.texs if t["kind"] == k) for k, _l in KINDS[1:]}
        self.info.configure(fg=th.DIM, text=f"{len(vis)} de {len(self.texs)} textura(s)  ·  " +
                            ", ".join(f"{lab.split(' ')[0].lower()}: {by[k]}" for k, lab in KINDS[1:]) +
                            "  ·  clique = detalhes, duplo clique = editar")
        self.sf.top()
        if self.cur is not None and self.cur["n"] in self.cards:
            self.cards[self.cur["n"]]["frame"].configure(highlightbackground=th.ACCENT)

    def pick(self, t):
        if self.cur is not None and self.cur["n"] in self.cards:
            self.cards[self.cur["n"]]["frame"].configure(highlightbackground=th.LINE)
        self.cur = t
        if t["n"] in self.cards:
            self.cards[t["n"]]["frame"].configure(highlightbackground=th.ACCENT)
        self.d_name.configure(text=t["label"])
        self._show_users(t)
        self.d_info.configure(text=f"Textura #{t['n']}  ·  {t['w']}x{t['h']}  ·  {FMT.get(t['fmt'], t['fmt'])}  ·  "
                                   f"{dict(KINDS)[t['kind']]}\n{t.get('file') or ''}" + (f"\n{t['err']}" if t["err"] else ""))
        if t["rgba"] is not None:
            from PIL import Image, ImageTk
            im = Image.fromarray(t["rgba"], "RGBA")
            im.thumbnail((th.px(340), th.px(250)))
            self._big = ImageTk.PhotoImage(im)
            self.big.configure(image=self._big, text="")

    # ------------------------------------------------------------ ações
    def _fname(self, t):
        return f"{os.path.splitext(t['label'])[0] or 'textura'}_{t['n']}.png"

    def export(self):
        t = self.cur
        if t is None or t["rgba"] is None:
            return
        p = filedialog.asksaveasfilename(parent=self, defaultextension=".png", filetypes=[("PNG", "*.png")],
                                         initialfile=self._fname(t))
        if p:
            from PIL import Image
            Image.fromarray(t["rgba"], "RGBA").save(p)

    def export_all(self):
        vis = self.visible()
        d = filedialog.askdirectory(parent=self, title=f"Pasta para as {len(vis)} textura(s) mostradas")
        if not d:
            return
        from PIL import Image
        n = 0
        for t in vis:
            if t["rgba"] is not None:
                Image.fromarray(t["rgba"], "RGBA").save(os.path.join(d, self._fname(t)))
                n += 1
        messagebox.showinfo("Texturas", f"{n} textura(s) exportada(s) para:\n{d}", parent=self)

    def edit(self):
        t = self.cur
        if t is None or t["rgba"] is None:
            return
        from galeria.ui import _edit_in_editor
        _edit_in_editor(self.host, self, t["rgba"], self._fname(t), lambda im, t=t: self.replace(im, t), "Aplicar na textura")

    def replace(self, img=None, t=None):
        t = t or self.cur
        if t is None:
            return
        from PIL import Image
        if img is None:
            p = filedialog.askopenfilename(parent=self, title=f"Imagem para {t['label']}",
                                           filetypes=imgload.TYPES)
            if not p:
                return
            try:
                img = imgload.open_image(p)
            except Exception as e:  # noqa: BLE001
                return messagebox.showerror("Texturas", f"Não consegui abrir a imagem: {e}", parent=self)
        if img.size != (t["w"], t["h"]) and not messagebox.askyesno(
                "Texturas", f"A imagem tem {img.size[0]}x{img.size[1]} e a textura {t['w']}x{t['h']}. "
                            "Ajustar ao tamanho da textura?", parent=self):
            return
        if img.size != (t["w"], t["h"]):
            img = img.convert("RGBA").resize((t["w"], t["h"]), Image.LANCZOS)
        from galeria import core as gcore
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            gcore.replace_igb_texture(self.proj, self.path, t["n"], img)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Texturas", f"Não consegui gravar: {e}", parent=self)
        finally:
            self.configure(cursor="")
        keep = t["n"]
        try:
            self.host.status(f"Textura {t['label']} de {os.path.basename(self.path)} trocada (backup do anterior)")
        except Exception:  # noqa: BLE001
            pass
        self.cur = None
        self._after_load = keep
        self.load()


    # ------------------------------------------------------------ outros mapas / movimento / imagem do Editor
    def _load_index(self):
        try:
            import maptex_core as mc
            self._q.put(("idx", mc.index(self.proj.root)))
        except Exception:  # noqa: BLE001
            self._q.put(("idx", {}))

    def _users(self, t):
        import maptex_core as mc
        if not self._idx:
            return []
        me = os.path.normcase(os.path.abspath(self.path))
        return [u for u in mc.users_of(self.proj.root, t["label"], self._idx)
                if os.path.normcase(os.path.abspath(u[0])) != me]

    def _show_users(self, t):
        if not hasattr(self, "users_lbl"):
            return
        if self._idx is None:
            return self.users_lbl.configure(text="Procurando esta textura nos outros mapas...")
        import maptex_core as mc
        us = self._users(t)
        self.users_lbl.configure(text=("Também está em: " + ", ".join(mc.zone_of(self.proj.root, p) for p, *_ in us))
                                 if us else "Nenhum outro mapa usa esta textura.")

    def _write(self, changes, lines, label):
        import maptex_core as mc
        if not extras.confirm_plan(self, "Texturas do mapa", label + "\n\n" + "\n".join(lines) +
                                   "\n\nTudo vai para os backups e para o Histórico (Simulations > Histórico).", "Gravar"):
            return False
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            mc.apply(self.proj, changes, label)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Texturas do mapa", f"Nada foi gravado: {e}", parent=self)
            return False
        finally:
            self.configure(cursor="")
        try:
            self.host.status(label + " (gravado, com backup)")
        except Exception:  # noqa: BLE001
            pass
        return True

    def _choose(self, us, title):
        """Lista com caixas para escolher em quais mapas aplicar. Devolve a lista escolhida (ou None)."""
        import maptex_core as mc
        names = {}
        try:
            import lugares.core as lc
            names = {z.get("name").lower(): z.get("savename") or "" for z in lc.zones(self.proj)}
        except Exception:  # noqa: BLE001
            pass
        d = tk.Toplevel(self)
        d.title(title)
        d.configure(bg=th.PANEL)
        d.transient(self)
        _lbl(d, title, "strong", th.UI_B).pack(fill="x", padx=14, pady=(12, 6))
        vs = []
        for u in us:
            z = mc.zone_of(self.proj.root, u[0])
            v = tk.BooleanVar(value=True)
            th.Check(d, text=f"{z}" + (f"   ({names[z.lower()]})" if names.get(z.lower()) else ""), variable=v).pack(
                anchor="w", padx=14, pady=1)
            vs.append(v)
        res = []
        row = tk.Frame(d, bg=th.PANEL)
        row.pack(fill="x", padx=14, pady=12)
        th.Button(row, text="Cancelar", command=d.destroy).pack(side="right")
        th.Button(row, text="Continuar", style="Accent.TButton",
                  command=lambda: (res.extend(u for u, v in zip(us, vs) if v.get()), d.destroy())).pack(side="right", padx=8)
        d.grab_set()
        self.wait_window(d)
        return res

    def _apply_image(self, t, img, others: bool):
        import maptex_core as mc
        extra = []
        if others and self._users(t):
            extra = self._choose(self._users(t), f"Aplicar também em quais mapas? ({t['label']})")
        targets = [(self.path, t["n"])] + [(p, n) for p, n, _w, _h in extra]
        changes, lines = {}, []
        for p, n in targets:
            changes[p] = mc.replace_in(p, n, img)
            lines.append(f"{mc.zone_of(self.proj.root, p)}: textura {n} ({t['label']})")
        if self._write(changes, lines, f"textura {t['label']} trocada em {len(targets)} mapa(s)"):
            self.cur = None
            self._after_load = t["n"]
            self.load()

    def apply_incoming(self):
        t = self.cur
        if t is None or self.incoming is None:
            return messagebox.showinfo("Texturas do mapa", "Clique numa textura primeiro.", parent=self)
        self._apply_image(t, self.incoming, self.inc_all.get())

    def copy_to_others(self):
        t = self.cur
        if t is None or t["rgba"] is None:
            return messagebox.showinfo("Texturas do mapa", "Clique numa textura primeiro.", parent=self)
        if self._idx is None:
            return messagebox.showinfo("Texturas do mapa", "Ainda procurando nos outros mapas; tente em instantes.",
                                       parent=self)
        us = self._users(t)
        if not us:
            return messagebox.showinfo("Texturas do mapa", "Nenhum outro mapa usa esta textura.", parent=self)
        us = self._choose(us, f"Copiar {t['label']} para quais mapas?")
        if not us:
            return
        import maptex_core as mc
        from PIL import Image
        img = Image.fromarray(t["rgba"], "RGBA")
        changes, lines = {}, []
        for p, n, _w, _h in us:
            changes[p] = mc.replace_in(p, n, img)
            lines.append(f"{mc.zone_of(self.proj.root, p)}: textura {n}")
        self._write(changes, lines, f"textura {t['label']} copiada de {os.path.basename(self.path)} para "
                                    f"{len(us)} mapa(s)")

    def make_moving(self):
        t = self.cur
        if t is None:
            return messagebox.showinfo("Texturas do mapa", "Clique numa textura primeiro.", parent=self)
        MovingDialog(self, t)


class MovingDialog(tk.Toplevel):
    """Textura móvel: um efeito com a textura correndo (uvscroll) por cima da superfície que usa a textura."""

    SOURCES = [("tex", "a imagem desta textura"), ("water", "água (ondas do jogo, ripplewater)"),
               ("editor", "a imagem do Editor"), ("file", "um arquivo de imagem...")]
    DIRS = [("→ horizontal", (1, 0)), ("← horizontal", (-1, 0)), ("↓ vertical", (0, 1)), ("↑ vertical", (0, -1)),
            ("↘ diagonal", (1, 1))]

    def __init__(self, owner: MapTexturesWindow, t: dict):
        super().__init__(owner)
        import maptex_core as mc
        self.owner, self.t, self.mc = owner, t, mc
        self.title("Textura em movimento")
        self.configure(bg=th.PANEL)
        self.transient(owner)
        root = owner.proj.root
        self.zone = mc.zone_of(root, owner.path)
        _lbl(self, f"{t['label']}  ·  {self.zone}", "strong", th.UI_B).pack(fill="x", padx=14, pady=(12, 2))
        _lbl(self, "O jogo não anima a textura do cenário. O módulo põe um EFEITO com a textura correndo por cima da "
                   "superfície (como a água de Asgard). Teste no jogo e ajuste.", "dim", th.UI_S,
             wraplength=th.px(560)).pack(fill="x", padx=14)
        self.where = _lbl(self, "Procurando onde a textura aparece no mapa...", "dim", th.UI_S, wraplength=th.px(560))
        self.where.pack(fill="x", padx=14, pady=(8, 4))
        g = tk.Frame(self, bg=th.PANEL)
        g.pack(fill="x", padx=14, pady=4)
        _lbl(g, "Imagem que corre:").grid(row=0, column=0, sticky="w", pady=3)
        self.src = ttk.Combobox(g, state="readonly", width=34,
                                values=[lab for k, lab in self.SOURCES if k != "editor" or owner.incoming is not None])
        self.src.current(1 if t["label"].lower().startswith("star_nebula") else 0)
        self.src.grid(row=0, column=1, sticky="w", padx=8)
        _lbl(g, "Direção:").grid(row=1, column=0, sticky="w", pady=3)
        self.dir = ttk.Combobox(g, state="readonly", width=20, values=[d for d, _v in self.DIRS])
        self.dir.current(0)
        self.dir.grid(row=1, column=1, sticky="w", padx=8)
        self.vars = {}
        for i, (k, lab, lo, hi, val, res) in enumerate((
                ("speed", "Velocidade (voltas por segundo)", 0.05, 1.0, 0.25, 0.05),
                ("opacity", "Opacidade", 0.1, 1.0, 0.7, 0.05),
                ("repeat", "Repetições da imagem", 1, 8, 2, 1),
                ("scale", "Tamanho (x da superfície)", 0.3, 2.0, 1.0, 0.1)), 2):
            _lbl(g, lab + ":").grid(row=i, column=0, sticky="w", pady=3)
            v = tk.DoubleVar(value=val)
            tk.Scale(g, variable=v, from_=lo, to=hi, resolution=res, orient="horizontal", length=th.px(260),
                     bg=th.PANEL, fg=th.FG, highlightthickness=0, troughcolor=th.BG).grid(row=i, column=1, sticky="w", padx=8)
            self.vars[k] = v
        _lbl(g, "Mistura:").grid(row=6, column=0, sticky="w", pady=3)
        self.blend = ttk.Combobox(g, state="readonly", width=34,
                                  values=["brilho (soma luz, bom para água/energia)", "normal (cobre a superfície)"])
        self.blend.current(0)
        self.blend.grid(row=6, column=1, sticky="w", padx=8)
        _lbl(g, "Nome:").grid(row=7, column=0, sticky="w", pady=3)
        self.name = tk.StringVar(value=mc.safe_name(f"{self.zone.split('/')[-1]}_{os.path.splitext(t['label'])[0]}"))
        ttk.Entry(g, textvariable=self.name, width=36).grid(row=7, column=1, sticky="w", padx=8)
        row = tk.Frame(self, bg=th.PANEL)
        row.pack(fill="x", padx=14, pady=12)
        th.Button(row, text="Cancelar", command=self.destroy).pack(side="right")
        self.ok = th.Button(row, text="Gravar no mapa...", style="Accent.TButton", command=self.save)
        self.ok.pack(side="right", padx=8)
        self.place = None
        self.after(50, self._find)

    def _find(self):
        mc = self.mc
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            surf = mc.surface(self.owner.path, self.t["n"])
            engb = os.path.splitext(self.owner.path)[0] + ".engb"
            self.place = mc.placement(surf, mc.world_extent(engb, self.owner.proj.root, self.zone))
            p = self.place
            txt = (f"Aparece em {surf['tris']} triângulo(s), centro {tuple(int(v) for v in surf['center'])}, "
                   f"largura ~{int(surf['size'])}.\nComo vai ficar: {p['why']}.")
            self.where.configure(text=txt, fg=th.WARN_SOFT if p["kind"] == "envolve" else th.DIM)
            if p["kind"] == "envolve":
                self.ok.configure(state="disabled")
        except Exception as e:  # noqa: BLE001
            self.where.configure(text=f"Não achei a superfície: {e}", fg=th.ERR_SOFT)
            self.ok.configure(state="disabled")
        finally:
            self.configure(cursor="")

    def _image(self):
        from PIL import Image
        key = next(k for k, lab in self.SOURCES if lab == self.src.get())
        if key == "tex":
            return Image.fromarray(self.t["rgba"], "RGBA")
        if key == "editor":
            return self.owner.incoming
        if key == "water":
            from galeria import igb
            with open(os.path.join(self.owner.proj.root, "textures", "ripplewater.igb"), "rb") as f:
                return Image.fromarray(igb.texture_rgba(f.read()), "RGBA")
        p = filedialog.askopenfilename(parent=self, filetypes=imgload.TYPES)
        if not p:
            return None
        try:
            return imgload.open_image(p)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Texturas", f"Não consegui abrir a imagem: {e}", parent=self)
            return None

    def save(self):
        if self.place is None or self.place["kind"] == "envolve":
            return
        img = self._image()
        if img is None:
            return
        dx, dy = dict(self.DIRS)[self.dir.get()]
        sp = self.vars["speed"].get()
        place = dict(self.place)
        place["size"] = place["size"] * self.vars["scale"].get()
        water = self.src.get().startswith("água")
        try:
            changes, lines = self.mc.moving_plan(
                self.owner.proj, self.zone, self.name.get(), img, place, speed=(dx * sp, dy * sp),
                opacity=self.vars["opacity"].get(), tint=(150, 220, 255) if water else (255, 255, 255),
                repeat=self.vars["repeat"].get(),
                blend="alphaadditive" if self.blend.current() == 0 else "alpha")
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Textura em movimento", str(e), parent=self)
        if self.owner._write(changes, lines, f"textura em movimento '{self.name.get()}' em {self.zone}"):
            self.destroy()


def open_map_textures(host, zone_or_path: str, master=None, incoming=None, incoming_name: str = ""):
    root = getattr(getattr(host, "proj", None), "root", "")
    p = map_igb(root, zone_or_path)
    if not p:
        messagebox.showinfo("Texturas do mapa", f"O mapa {zone_or_path} não tem .igb no mod (o jogo usa o do jogo base).",
                            parent=master)
        return None
    return MapTexturesWindow(host, p, master, incoming=incoming, incoming_name=incoming_name)


class MapPicker(tk.Toplevel):
    """Escolher um mapa (com busca): mostra a zona e o nome do lugar."""

    def __init__(self, master, proj, on_ok, title="Escolha o mapa"):
        super().__init__(master)
        self.title(title)
        self.configure(bg=th.PANEL)
        self.transient(master)
        self.proj, self.on_ok = proj, on_ok
        import maptex_core as mc
        names = {}
        try:
            import lugares.core as lc
            names = {z.get("name").lower(): z.get("savename") or "" for z in lc.zones(proj)}
        except Exception:  # noqa: BLE001
            pass
        self.items = []
        for p in mc.map_igbs(proj.root):
            z = mc.zone_of(proj.root, p)
            self.items.append((z, names.get(z.lower(), "")))
        _lbl(self, title, "strong", th.UI_B).pack(fill="x", padx=14, pady=(12, 4))
        self.q = tk.StringVar()
        th.SearchEntry(self, self.q, "Zona ou nome do lugar (valhalla, Courtyard...)", bg=th.BG).pack(
            fill="x", padx=14)
        self.q.trace_add("write", lambda *a: self.fill())
        f = ttk.Frame(self)
        f.pack(fill="both", expand=True, padx=14, pady=6)
        self.tree = ttk.Treeview(f, columns=("place",), show="tree headings", height=16, selectmode="browse")
        self.tree.heading("#0", text="Mapa")
        self.tree.heading("place", text="Lugar")
        self.tree.column("#0", width=th.px(230))
        self.tree.column("place", width=th.px(260))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.ok())
        row = tk.Frame(self, bg=th.PANEL)
        row.pack(fill="x", padx=14, pady=(0, 12))
        th.Button(row, text="Cancelar", command=self.destroy).pack(side="right")
        th.Button(row, text="Abrir as texturas deste mapa", style="Accent.TButton", command=self.ok).pack(
            side="right", padx=8)
        self.fill()

    def fill(self):
        q = self.q.get().strip().lower()
        self.tree.delete(*self.tree.get_children())
        for z, place in self.items:
            if q and q not in f"{z} {place}".lower():
                continue
            self.tree.insert("", "end", iid=z, text=z, values=(place,))

    def ok(self):
        s = self.tree.selection()
        if s:
            self.destroy()
            self.on_ok(s[0])
