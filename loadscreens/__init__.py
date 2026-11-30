"""Loadscreens (telas de loading) - módulo à parte do MUA Studio.

Atualizado separadamente: tudo mora nesta pasta. O MUA Studio só chama open_loadscreens(app);
sem ele, rode 'Run Loadscreens.bat' (python -m loadscreens).
"""
from __future__ import annotations

VERSION = "0.1.0"

_win = None


def open_loadscreens(host, select: str | None = None):
    global _win
    from .ui import LoadscreenWindow
    try:
        alive = _win is not None and _win.winfo_exists() and _win.proj is host.proj
    except Exception:
        alive = False
    if alive:
        _win.deiconify()
        _win.lift()
        _win.focus_force()
    else:
        if _win is not None:
            try:
                _win.destroy()
            except Exception:
                pass
        _win = LoadscreenWindow(host)
    if select:
        s = next((x for x in _win.screens if x.stem.lower() == select.lower()), None)
        if s is not None:
            _win.pick(s)
    return _win
