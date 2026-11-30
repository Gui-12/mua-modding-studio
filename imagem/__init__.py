"""Editor de Imagem (módulo à parte do MUA Studio): HUDs, ícones, telas de loading e .psd com camadas.

Atualizado separadamente do MUA Studio: tudo mora nesta pasta. O MUA Studio só chama open_editor(app, ...);
sem ele, rode 'Run Editor de Imagem.bat' (python -m imagem [arquivo]).

Uso por outros módulos (ex.: galeria):
    import imagem
    imagem.open_editor(host, image=pil_ou_numpy, title="HUD 3501", on_apply=lambda img: ..., apply_label="Aplicar no HUD")
on_apply recebe um PIL.Image RGBA com a imagem final (todas as camadas) e grava onde quiser.
"""
from __future__ import annotations

VERSION = "1.0.0"


def open_editor(host=None, path: str | None = None, image=None, title: str | None = None, on_apply=None,
                apply_label: str | None = None, master=None, preset: str | None = None):
    """Abre uma janela nova do editor. host = App do MUA Studio (ou None). Devolve a janela."""
    global _win
    from .ui import ImageEditor
    try:  # já tem uma janela: abre numa aba nova dela
        if _win is not None and _win.winfo_exists():
            _win.open_in_tab(path=path, image=image, title=title, on_apply=on_apply, apply_label=apply_label, preset=preset)
            return _win
    except Exception:
        pass
    master = master or host
    _win = ImageEditor(master, host=host, path=path, image=image, title=title, on_apply=on_apply,
                       apply_label=apply_label, preset=preset)
    return _win


_win = None
