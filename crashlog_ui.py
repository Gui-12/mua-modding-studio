"""Caixa de erro do MUA Studio (parte visual do crashlog).

`install(nome)` liga os ganchos do crashlog com esta caixa; `show_error_dialog` mostra o relatório com
"Copiar relatório", "Abrir pasta de logs" e "Continuar". Só uma caixa fica aberta por vez."""
from __future__ import annotations

import os
import tkinter as tk

import crashlog

_dlg = None


def _context() -> str:
    """Título da janela em foco (onde o usuário estava quando o erro aconteceu)."""
    try:
        root = tk._default_root
        w = root.focus_get() if root else None
        return (w.winfo_toplevel().title() if w else root.title()) if root else ""
    except Exception:
        return ""


def install(app_name: str) -> None:
    crashlog.install(app_name, get_context=_context, show=show_error_dialog)


def _alive(w) -> bool:
    try:
        return bool(w and w.winfo_exists())
    except tk.TclError:
        return False


def show_error_dialog(report: str, log_path: str | None, parent=None) -> None:
    global _dlg
    import theme as th
    parent = parent or tk._default_root
    if parent is None:
        print(report)
        return
    if _alive(_dlg):
        _dlg.lift()
        return
    top = tk.Toplevel(parent)
    _dlg = top
    top.title("Algo deu errado")
    top.configure(bg=th.BG)
    top.transient(parent if parent.winfo_viewable() else None)
    where = report.splitlines()[3] if len(report.splitlines()) > 3 and report.splitlines()[3].startswith("Onde:") else ""
    head = "Algo deu errado" + (f" ({where[6:]})" if where else "")
    tk.Label(top, text=head, bg=th.BG, fg=th.STRONG, font=th.UI_B, anchor="w").pack(fill="x", padx=th.px(16), pady=(th.px(14), 2))
    tk.Label(top, text="O relatório abaixo não é enviado a ninguém. Copie-o se quiser pedir ajuda.",
             bg=th.BG, fg=th.DIM, font=th.UI, anchor="w", justify="left", wraplength=th.px(560)).pack(fill="x", padx=th.px(16))
    box = tk.Text(top, height=12, width=78, bg=th.PANEL, fg=th.FG, font=th.MONO, relief="flat", wrap="none")
    box.insert("1.0", report)
    box.configure(state="disabled")
    box.pack(fill="both", expand=True, padx=th.px(16), pady=th.px(10))
    bar = tk.Frame(top, bg=th.BG)
    bar.pack(fill="x", padx=th.px(16), pady=(0, th.px(14)))

    def copy():
        top.clipboard_clear()
        top.clipboard_append(report)

    def open_logs():
        try:
            os.makedirs(crashlog.LOG_DIR, exist_ok=True)
            os.startfile(crashlog.LOG_DIR)  # noqa: S606
        except Exception:
            pass

    th.Button(bar, text="Continuar", command=top.destroy, style="Accent.TButton").pack(side="right")
    th.Button(bar, text="Abrir pasta de logs", command=open_logs).pack(side="right", padx=8)
    th.Button(bar, text="Copiar relatório", command=copy).pack(side="right")
    top.bind("<Escape>", lambda e: top.destroy())
    top.update_idletasks()
    sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
    w, h = min(top.winfo_reqwidth(), sw - 80), min(top.winfo_reqheight(), sh - 120)
    top.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 3}")
    top.minsize(min(th.px(520), w), min(th.px(300), h))
