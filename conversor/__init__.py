"""Conversor (modelos de outros jogos -> skin do MUA) - módulo à parte do MUA Studio.

Atualizado separadamente: tudo mora nesta pasta. O MUA Studio só chama open_conversor(app);
sem ele, rode 'Run Conversor.bat' (python -m conversor).
"""
from __future__ import annotations

VERSION = "0.1.0"

_win = None


def open_conversor(host, aba: str | None = None, skin: str | None = None):
    """aba: 'modelo', 'animacoes', 'pesos', 'boltons' ou 'moldes'. skin: abre esta skin na aba Pesos."""
    global _win
    from .ui import ConversorWindow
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
        _win = ConversorWindow(host)
    if skin:
        _win.abrir_pesos(skin)
    elif aba:
        _win.mostrar(aba)
    return _win
