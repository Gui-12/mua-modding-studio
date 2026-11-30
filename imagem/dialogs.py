"""Diálogos do editor: formulário genérico com prévia ao vivo (ajustes, filtros, efeitos, tamanhos), texto e cor."""
from __future__ import annotations

import tkinter as tk
from tkinter import colorchooser, ttk

import theme as th

from . import ops


def pick_color(parent, initial, title="Escolher cor"):
    try:
        r = colorchooser.askcolor(color=ops.rgb_hex(initial), parent=parent, title=title)
    except tk.TclError:
        return None
    if not r or not r[1]:
        return None
    return ops.hex_rgb(r[1])


class ColorButton(tk.Frame):
    """Amostra de cor clicável."""

    def __init__(self, parent, color, command=None, size=22, bg=None):
        bg = bg or parent["bg"]
        super().__init__(parent, bg=bg)
        self.color = tuple(color)
        self.command = command
        self.sw = tk.Label(self, width=3, bg=ops.rgb_hex(self.color), relief="solid", bd=1, cursor="hand2")
        self.sw.pack(side="left", ipady=2)
        self.lbl = tk.Label(self, text=ops.rgb_hex(self.color), font=th.MONO_XS, bg=bg, fg=th.DIM)
        self.lbl.pack(side="left", padx=4)
        self.sw.bind("<Button-1>", self._pick)

    def _pick(self, _e=None):
        c = pick_color(self, self.color)
        if c:
            self.set(c)
            if self.command:
                self.command(c)

    def set(self, c):
        self.color = tuple(c)
        self.sw.configure(bg=ops.rgb_hex(c))
        self.lbl.configure(text=ops.rgb_hex(c))


class Form(tk.Toplevel):
    """Diálogo com campos e prévia ao vivo.

    fields: lista de dicts {key, label, kind: int|float|choice|bool|color|text, min, max, value, options, step}
    on_preview(values) é chamado (com atraso) a cada mudança; on_ok(values) ao confirmar; on_cancel() ao cancelar.
    """

    def __init__(self, parent, title, fields, on_ok, on_preview=None, on_cancel=None, note="", ok_text="OK", preview_toggle=True):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.configure(bg=th.BG)
        self.transient(parent)
        self.resizable(False, False)
        self.on_ok, self.on_preview, self.on_cancel = on_ok, on_preview, on_cancel
        self.vars = {}
        self._job = None
        self._done = False
        body = tk.Frame(self, bg=th.BG)
        body.pack(fill="both", expand=True, padx=th.px(16), pady=(th.px(14), th.px(6)))
        tk.Label(body, text=title, font=th.UI_B, bg=th.BG, fg=th.STRONG, anchor="w").grid(row=0, column=0, columnspan=3, sticky="w",
                                                                                          pady=(0, th.px(8)))
        r = 1
        for f in fields:
            kind = f.get("kind", "int")
            if kind == "sep":
                tk.Label(body, text=f.get("label", ""), font=th.UI_SB, bg=th.BG, fg=th.ACCENT, anchor="w").grid(
                    row=r, column=0, columnspan=3, sticky="w", pady=(th.px(8), th.px(2)))
                r += 1
                continue
            tk.Label(body, text=f["label"], font=th.UI_S, bg=th.BG, fg=th.FG, anchor="w").grid(row=r, column=0, sticky="w",
                                                                                               padx=(0, th.px(10)), pady=3)
            if kind in ("int", "float"):
                v = tk.DoubleVar(value=f.get("value", 0))
                res = f.get("step", 1 if kind == "int" else 0.1)
                sc = ttk.Scale(body, from_=f.get("min", 0), to=f.get("max", 100), variable=v, length=th.px(220),
                               command=lambda _x, v=v, k=kind, s=res: (v.set(round(v.get() / s) * s if k == "float" else round(v.get())),
                                                                       self._changed()))
                sc.grid(row=r, column=1, sticky="we", pady=3)
                e = ttk.Entry(body, width=7, textvariable=v)
                e.grid(row=r, column=2, padx=(th.px(8), 0))
                e.bind("<Return>", lambda _e: self._changed())
                e.bind("<FocusOut>", lambda _e: self._changed())
            elif kind == "choice":
                opts = f["options"]
                v = tk.StringVar(value=f.get("value", opts[0]))
                cb = ttk.Combobox(body, values=opts, textvariable=v, state="readonly", width=26)
                cb.grid(row=r, column=1, columnspan=2, sticky="w", pady=3)
                cb.bind("<<ComboboxSelected>>", lambda _e: self._changed())
            elif kind == "bool":
                v = tk.BooleanVar(value=f.get("value", False))
                th.Check(body, text="", variable=v, command=self._changed).grid(row=r, column=1, sticky="w")
            elif kind == "color":
                v = tk.Variable(value=f.get("value", (0, 0, 0)))
                cbtn = ColorButton(body, f.get("value", (0, 0, 0)), command=lambda c, v=v: (v.set(c), self._changed()), bg=th.BG)
                cbtn.grid(row=r, column=1, sticky="w")
                v._btn = cbtn
            else:
                v = tk.StringVar(value=f.get("value", ""))
                e = ttk.Entry(body, textvariable=v, width=30)
                e.grid(row=r, column=1, columnspan=2, sticky="we")
                e.bind("<KeyRelease>", lambda _e: self._changed())
            self.vars[f["key"]] = (v, kind)
            r += 1
        if note:
            tk.Label(body, text=note, font=th.UI_XS, bg=th.BG, fg=th.DIM, anchor="w", justify="left", wraplength=th.px(380)).grid(
                row=r, column=0, columnspan=3, sticky="w", pady=(th.px(8), 0))
            r += 1
        bar = tk.Frame(self, bg=th.BG)
        bar.pack(fill="x", padx=th.px(16), pady=(th.px(6), th.px(14)))
        self.preview = tk.BooleanVar(value=True)
        if on_preview and preview_toggle:
            th.Check(bar, text="Visualizar", variable=self.preview, command=self._changed).pack(side="left")
        th.Button(bar, text="Cancelar", command=self.cancel).pack(side="right")
        th.Button(bar, text=ok_text, style="Accent.TButton", command=self.ok).pack(side="right", padx=(0, th.px(8)))
        self.bind("<Return>", lambda e: self.ok())
        self.bind("<Escape>", lambda e: self.cancel())
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.update_idletasks()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - self.winfo_reqwidth()) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{x}+{y}")
        self.deiconify()
        self.grab_set()
        self.focus_force()
        if on_preview:
            self.after(30, self._run_preview)

    def values(self):
        out = {}
        for k, (v, kind) in self.vars.items():
            try:
                val = v.get()
            except (tk.TclError, ValueError):
                val = 0
            if kind == "int":
                val = int(round(float(val)))
            elif kind == "float":
                val = float(val)
            elif kind == "color":
                val = tuple(v._btn.color)
            out[k] = val
        return out

    def _changed(self):
        if not self.on_preview:
            return
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(60, self._run_preview)

    def _run_preview(self):
        self._job = None
        if self._done or not self.on_preview:
            return
        try:
            self.on_preview(self.values() if self.preview.get() else None)
        except Exception as e:  # noqa: BLE001
            print("prévia:", e)

    def ok(self):
        if self._done:
            return
        self._done = True
        vals = self.values()
        self.grab_release()
        self.destroy()
        self.on_ok(vals)

    def cancel(self):
        if self._done:
            return
        self._done = True
        self.grab_release()
        self.destroy()
        if self.on_cancel:
            self.on_cancel()


class TextDialog(tk.Toplevel):
    """Texto editável: conteúdo, fonte, tamanho, cor, contorno e sombra. Prévia ao vivo na camada."""

    def __init__(self, parent, params: dict, on_preview, on_ok, on_cancel):
        super().__init__(parent)
        self.withdraw()
        self.title("Texto")
        self.configure(bg=th.BG)
        self.transient(parent)
        self.on_preview, self.on_ok, self.on_cancel = on_preview, on_ok, on_cancel
        self._done = False
        self._job = None
        p = dict(params)
        body = tk.Frame(self, bg=th.BG)
        body.pack(fill="both", expand=True, padx=th.px(14), pady=th.px(12))
        tk.Label(body, text="Texto", font=th.UI_B, bg=th.BG, fg=th.STRONG).pack(anchor="w")
        self.txt = tk.Text(body, height=4, width=40, font=th.UI, bg=th.SURFACE, fg=th.FG, insertbackground=th.FG,
                           relief="flat", highlightthickness=1, highlightbackground=th.LINE)
        self.txt.pack(fill="x", pady=(th.px(4), th.px(8)))
        self.txt.insert("1.0", p.get("text", ""))
        self.txt.bind("<KeyRelease>", lambda e: self._changed())
        row = tk.Frame(body, bg=th.BG)
        row.pack(fill="x", pady=2)
        tk.Label(row, text="Fonte", font=th.UI_S, bg=th.BG, fg=th.FG, width=10, anchor="w").pack(side="left")
        fonts = list(ops.font_list().keys())
        self.font = tk.StringVar(value=p.get("font", "Arial"))
        cb = ttk.Combobox(row, values=fonts, textvariable=self.font, width=32)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self._changed())
        cb.bind("<KeyRelease>", lambda e: self._filter(cb, fonts))
        row = tk.Frame(body, bg=th.BG)
        row.pack(fill="x", pady=2)
        tk.Label(row, text="Tamanho", font=th.UI_S, bg=th.BG, fg=th.FG, width=10, anchor="w").pack(side="left")
        self.size = tk.IntVar(value=p.get("size", 32))
        sp = ttk.Spinbox(row, from_=4, to=500, textvariable=self.size, width=6, command=self._changed)
        sp.pack(side="left")
        sp.bind("<KeyRelease>", lambda e: self._changed())
        tk.Label(row, text="   Cor", font=th.UI_S, bg=th.BG, fg=th.FG).pack(side="left")
        self.color = ColorButton(row, p.get("color", (255, 255, 255)), command=lambda c: self._changed(), bg=th.BG)
        self.color.pack(side="left", padx=4)
        row = tk.Frame(body, bg=th.BG)
        row.pack(fill="x", pady=2)
        tk.Label(row, text="Contorno", font=th.UI_S, bg=th.BG, fg=th.FG, width=10, anchor="w").pack(side="left")
        self.stroke = tk.IntVar(value=p.get("stroke", 0))
        sp2 = ttk.Spinbox(row, from_=0, to=40, textvariable=self.stroke, width=6, command=self._changed)
        sp2.pack(side="left")
        sp2.bind("<KeyRelease>", lambda e: self._changed())
        tk.Label(row, text="   Cor", font=th.UI_S, bg=th.BG, fg=th.FG).pack(side="left")
        self.scolor = ColorButton(row, p.get("stroke_color", (0, 0, 0)), command=lambda c: self._changed(), bg=th.BG)
        self.scolor.pack(side="left", padx=4)
        row = tk.Frame(body, bg=th.BG)
        row.pack(fill="x", pady=2)
        tk.Label(row, text="Alinhar", font=th.UI_S, bg=th.BG, fg=th.FG, width=10, anchor="w").pack(side="left")
        self.align = tk.StringVar(value=p.get("align", "left"))
        for val, lbl in (("left", "Esquerda"), ("center", "Centro"), ("right", "Direita")):
            th.Radio(row, text=lbl, variable=self.align, value=val, command=self._changed).pack(side="left", padx=(0, 6))
        row = tk.Frame(body, bg=th.BG)
        row.pack(fill="x", pady=(4, 2))
        self.shadow = tk.BooleanVar(value=bool(p.get("shadow")))
        th.Check(row, text="Sombra", variable=self.shadow, command=self._changed).pack(side="left")
        bar = tk.Frame(self, bg=th.BG)
        bar.pack(fill="x", padx=th.px(14), pady=(0, th.px(12)))
        th.Button(bar, text="Cancelar", command=self.cancel).pack(side="right")
        th.Button(bar, text="OK", style="Accent.TButton", command=self.ok).pack(side="right", padx=(0, th.px(8)))
        tk.Label(bar, text="Ctrl+Enter confirma", font=th.UI_XS, bg=th.BG, fg=th.DIM).pack(side="left")
        self.bind("<Control-Return>", lambda e: (self.ok(), "break")[1])
        self.bind("<Escape>", lambda e: self.cancel())
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.update_idletasks()
        x = parent.winfo_rootx() + parent.winfo_width() - self.winfo_reqwidth() - th.px(280)
        y = parent.winfo_rooty() + th.px(90)
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.deiconify()
        self.txt.focus_set()
        self.txt.tag_add("sel", "1.0", "end")
        self.after(30, self._run)

    def _filter(self, cb, fonts):
        s = self.font.get().lower()
        cb.configure(values=[f for f in fonts if s in f.lower()] or fonts)
        if self.font.get() in ops.font_list():
            self._changed()

    def params(self):
        try:
            size = int(self.size.get())
        except (tk.TclError, ValueError):
            size = 32
        try:
            stroke = int(self.stroke.get())
        except (tk.TclError, ValueError):
            stroke = 0
        return dict(text=self.txt.get("1.0", "end-1c"), font=self.font.get(), size=size, color=self.color.color,
                    stroke=stroke, stroke_color=self.scolor.color, align=self.align.get(), shadow=self.shadow.get())

    def _changed(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(80, self._run)

    def _run(self):
        self._job = None
        if not self._done:
            self.on_preview(self.params())

    def ok(self):
        if self._done:
            return
        self._done = True
        p = self.params()
        self.destroy()
        self.on_ok(p)

    def cancel(self):
        if self._done:
            return
        self._done = True
        self.destroy()
        self.on_cancel()
