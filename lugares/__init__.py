"""Lugares (zonas, pontos de extração) - módulo à parte do MUA Studio.

Atualizado separadamente: tudo mora nesta pasta. O MUA Studio só chama open_lugares(app);
sem ele, rode 'Run Lugares.bat' (python -m lugares).
"""
from __future__ import annotations

VERSION = "0.1.0"

_win = None


def open_lugares(host, zone: str | None = None):
    global _win
    from .ui import PlacesWindow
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
        _win = PlacesWindow(host)
    if zone:
        _win.fill_list(zone)
        _win.open(zone)
    return _win
