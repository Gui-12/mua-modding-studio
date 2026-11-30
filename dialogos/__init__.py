"""Diálogos (roteiro) - módulo à parte do MUA Studio.

Atualizado separadamente do MUA Studio: tudo mora nesta pasta. O MUA Studio só chama open_dialogos(app);
sem ele, rode 'Run Dialogos.bat' (python -m dialogos).
"""
from __future__ import annotations

VERSION = "0.1.0"

_win = None


def open_dialogos(host, conversation: str | None = None, speaker: str | None = None):
    """Abre (ou traz para frente) a janela. conversation = id para abrir; speaker = lista só as conversas dele."""
    global _win
    from .ui import DialogWindow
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
        _win = DialogWindow(host)
    if speaker:
        _win.q.set("@" + speaker)
        _win.fill_list()
    if conversation and _win.confirm_discard():
        _win.open(conversation)
    return _win
