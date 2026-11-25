"""Trocar NPC do mapa / montar lutas (módulo à parte do MUA Studio).

Atualizado separadamente do MUA Studio: tudo mora nesta pasta. O MUA Studio só chama open_spawner(app);
sem ele, rode 'Run NPC Spawner.bat' (python -m spawner).
"""
from __future__ import annotations

VERSION = "0.1.0"

_win = None


def open_spawner(host, npc: str | None = None, map_rel: str | None = None, where: bool = False):
    """Abre (ou traz para frente) a janela. npc = já deixa escolhido como NPC novo; where = mostra onde ele aparece."""
    global _win
    from .ui import SpawnerWindow
    try:
        alive = _win is not None and _win.winfo_exists() and _win.proj is host.proj
    except Exception:
        alive = False
    if alive:
        _win.deiconify()
        _win.lift()
        _win.focus_force()
        _win._load_npcs()
        _win._refill_npcs()
    else:
        if _win is not None:
            try:
                _win.destroy()
            except Exception:
                pass
        _win = SpawnerWindow(host)
    if map_rel:
        _win.open_map(map_rel)
    if npc:
        _win.preset_npc(npc)
        if where:
            _win.show_where(npc)
    return _win
