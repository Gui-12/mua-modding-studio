"""Simulations (missões do simulador) - módulo à parte do MUA Studio.

Atualizado separadamente: tudo mora nesta pasta. O MUA Studio só chama open_simulador(app);
sem ele, rode 'Run Simulations.bat' (python -m simulador).
"""
from __future__ import annotations

VERSION = "0.1.0"

_win = None


def open_simulador(host, course: str | None = None):
    global _win
    from .ui import SimWindow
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
        _win = SimWindow(host)
    if course:
        _win.open(course)
        _win.fill_list(course)
    return _win
