"""Diálogos do editor: formulário genérico com prévia ao vivo (ajustes, filtros, efeitos, tamanhos), texto e cor."""
from __future__ import annotations

import tkinter as tk
from tkinter import colorchooser, messagebox, simpledialog, ttk

import theme as th

from . import ops, presets

DEFAULT_PRESET = "Padrão"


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

    fields: lista de dicts {key, label, kind: int|float|choice|bool|color|text|custom, min, max, value, options, step}
    kind custom: make(pai, ao_mudar) devolve um widget com get()/set(valor); get() None = ainda não escolhido.
    preset_key: liga a linha de presets (salvar/usar/excluir os valores dos campos com um nome).
    on_preview(values) é chamado (com atraso) a cada mudança; on_ok(values) ao confirmar; on_cancel() ao cancelar.
    """

    def __init__(self, parent, title, fields, on_ok, on_preview=None, on_cancel=None, note="", ok_text="OK", preview_toggle=True,
                 preset_key=None):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.configure(bg=th.BG)
        self.transient(parent)
        self.resizable(False, False)
        self.fields = [f for f in fields if f.get("kind") != "sep"]
        self.preset_key = preset_key
        self.on_ok, self.on_preview, self.on_cancel = on_ok, on_preview, on_cancel
        self.vars = {}
        self._job = None
        self._done = False
        body = tk.Frame(self, bg=th.BG)
        body.pack(fill="both", expand=True, padx=th.px(16), pady=(th.px(14), th.px(6)))
        tk.Label(body, text=title, font=th.UI_B, bg=th.BG, fg=th.STRONG, anchor="w").grid(row=0, column=0, columnspan=3, sticky="w",
                                                                                          pady=(0, th.px(8)))
        r = 1
        if preset_key:
            self._preset_row(body).grid(row=r, column=0, columnspan=3, sticky="we", pady=(0, th.px(8)))
            r += 1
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
            elif kind == "custom":
                v = f["make"](body, self._changed)
                v.grid(row=r, column=1, columnspan=2, sticky="w", pady=3)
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

    # ------------------------------------------------------------ presets
    def _preset_row(self, body):
        row = tk.Frame(body, bg=th.BG)
        tk.Label(row, text="Preset", font=th.UI_S, bg=th.BG, fg=th.FG).pack(side="left", padx=(0, th.px(8)))
        self.preset_cb = ttk.Combobox(row, state="readonly", width=30)
        self.preset_cb.pack(side="left")
        self.preset_cb.bind("<<ComboboxSelected>>", lambda _e: self._preset_use())
        self.preset_del = th.Button(row, text="Excluir", command=self._preset_delete)
        self.preset_del.pack(side="right")
        th.Button(row, text="Salvar...", command=self._preset_save).pack(side="right", padx=th.px(6))
        self.preset_last = ""  # último preset do usuário usado: nome sugerido ao salvar
        self._preset_fill()
        return row

    def _preset_fill(self, sel=None):
        mine = presets.user(self.preset_key)
        fixed = {DEFAULT_PRESET: {f["key"]: f.get("value") for f in self.fields if f.get("kind") != "custom"},
                 **presets.BUILTIN.get(self.preset_key, {})}
        self.preset_fixed = fixed
        names = [*fixed, *sorted((n for n in mine if n not in fixed), key=str.lower)]
        self.preset_items = [(n, fixed[n] if n in fixed else mine[n]) for n in names]
        self.preset_cb["values"] = names
        if sel in names:
            self.preset_cb.current(names.index(sel))
        else:
            self.preset_cb.set("")
        self._preset_buttons()

    def _preset_name(self) -> str | None:
        i = self.preset_cb.current()
        return self.preset_items[i][0] if i >= 0 else None

    def _preset_buttons(self):
        n = self._preset_name()
        self.preset_del.configure(state="normal" if n and n not in self.preset_fixed else "disabled")

    def _preset_use(self):
        i = self.preset_cb.current()
        if i < 0:
            return
        name, vals = self.preset_items[i]
        self.preset_last = "" if name in self.preset_fixed else name
        self.set_values(vals)
        self._preset_buttons()
        self._changed()

    def _preset_save(self):
        title = "Salvar preset"
        vals = self.values()
        if any(f.get("kind") == "custom" and vals[f["key"]] is None for f in self.fields):
            return messagebox.showinfo(title, "Escolha a origem das cores antes de salvar.", parent=self)
        name = simpledialog.askstring(title, "Nome do preset:", initialvalue=self.preset_last, parent=self)
        self.grab_set()  # o diálogo do nome solta a janela
        name = (name or "").strip()
        if not name:
            return
        if name in self.preset_fixed:
            return messagebox.showinfo(title, "Este nome é de um preset do editor. Escolha outro.", parent=self)
        if name in presets.user(self.preset_key) and not messagebox.askyesno(title, f"Substituir o preset '{name}'?", parent=self):
            return
        try:
            presets.save(self.preset_key, name, vals)
        except OSError as e:
            return messagebox.showerror(title, f"Não consegui salvar: {e}", parent=self)
        self.preset_last = name
        self._preset_fill(name)

    def _preset_delete(self):
        name = self._preset_name()
        if not name or name in self.preset_fixed:
            return
        if not messagebox.askyesno("Excluir preset", f"Excluir o preset '{name}'?", parent=self):
            return
        try:
            presets.delete(self.preset_key, name)
        except OSError as e:
            return messagebox.showerror("Excluir preset", f"Não consegui salvar: {e}", parent=self)
        self.preset_last = ""
        self._preset_fill()

    def set_values(self, vals: dict):
        """Preenche os campos. Ignora o que não existe mais ou não serve (presets antigos ou editados à mão)."""
        for f in self.fields:
            if f["key"] not in vals:
                continue
            v, kind = self.vars[f["key"]]
            val = vals[f["key"]]
            try:
                if kind in ("int", "float"):
                    x = min(max(float(val), f.get("min", 0)), f.get("max", 100))
                    v.set(round(x) if kind == "int" else x)
                elif kind == "color":
                    c = tuple(min(max(int(x), 0), 255) for x in val)
                    if len(c) == 3:
                        v._btn.set(c)
                elif kind == "bool":
                    v.set(bool(val))
                elif kind != "choice" or val in f["options"]:
                    v.set(val)
            except (TypeError, ValueError, KeyError) as e:
                print("preset:", f["key"], e)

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
        if self.preset_key and self._preset_name():
            cur, want = self.values(), dict(self.preset_items)[self._preset_name()]
            if any(k in cur and cur[k] != (tuple(x) if isinstance(x, list) else x) for k, x in want.items()):
                self.preset_cb.set("")  # mexeu nos controles: não é mais o preset
                self._preset_buttons()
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


class ColorSource(tk.Frame):
    """Origem do Corresponder cor: camada, aba, arquivo ou as cores guardadas num preset.

    items: [(rótulo, função -> cores ou None)]; load_file(): (nome, cores) ou None. get()/set() = {mean, std, name}.
    """

    def __init__(self, parent, changed, items, load_file):
        super().__init__(parent, bg=th.BG)
        self.changed, self.load_file = changed, load_file
        self.items = [("(escolha a origem)", lambda: None), *items]
        self.stats = None
        self.cb = ttk.Combobox(self, state="readonly", width=30)
        self.cb.pack(side="left")
        self.cb.bind("<<ComboboxSelected>>", lambda _e: self._pick())
        self.sw = tk.Label(self, width=3, bg=th.BG, relief="solid", bd=1)
        self.sw.pack(side="left", padx=th.px(6), ipady=2)
        th.tooltip(self.sw, "Cor média da origem")
        th.Button(self, text="Arquivo...", command=self._file).pack(side="left")
        self.last = 0
        self._fill(0)

    def _fill(self, i):
        self.cb["values"] = [n for n, _f in self.items]
        self.cb.current(i)
        self.last = i

    def _add(self, name, stats):
        for i, (n, _f) in enumerate(self.items):
            if n == name:
                self.items[i] = (name, lambda: stats)
                break
        else:
            i = len(self.items)
            self.items.append((name, lambda: stats))
        self._fill(i)
        self._show(stats)

    def _show(self, stats):
        self.stats = stats
        self.sw.configure(bg=ops.lab_hex(stats["mean"]) if stats else th.BG)

    def _pick(self):
        i = self.cb.current()
        name, fn = self.items[i]
        stats = fn()
        if stats is None and i:
            messagebox.showinfo("Corresponder cor", "Esta origem está toda transparente.", parent=self)
            self.cb.current(self.last)
            return
        self.last = i
        self._show({"name": name, **stats} if stats else None)
        self.changed()

    def _file(self):
        r = self.load_file()
        if r:
            name = f"Arquivo: {r[0]}"
            self._add(name, {"name": name, **r[1]})
            self.changed()

    def get(self):
        return self.stats

    def set(self, v):
        mean, std = ([float(x) for x in v[k]] for k in ("mean", "std"))
        if len(mean) != 3 or len(std) != 3:
            raise ValueError("cores da origem inválidas")
        self._add("Cores guardadas no preset", {"name": str(v.get("name", "")), "mean": mean, "std": std})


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
