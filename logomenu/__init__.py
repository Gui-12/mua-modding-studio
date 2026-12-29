"""Logo do menu principal - módulo à parte do MUA Studio.

Troca o logo do menu (ULTIMATE ALLIANCE) por qualquer imagem. O MUA Studio só chama open_logomenu(app);
sem ele, rode 'Run Logo do menu.bat' (python -m logomenu).
"""
from __future__ import annotations

VERSION = "0.1.0"

_win = None


def open_logomenu(host):
    global _win
    from .ui import LogoWindow
    try:
        alive = _win is not None and _win.winfo_exists() and _win.proj is host.proj
    except Exception:
        alive = False
    if alive:
        _win.deiconify()
        _win.lift()
        _win.focus_force()
        return _win
    if _win is not None:
        try:
            _win.destroy()
        except Exception:
            pass
    _win = LogoWindow(host)
    return _win
