"""Galeria (módulo à parte do MUA Studio): ver skins/HUDs/IGB, trajes, roster visual e instalar personagens.

Portado e adaptado das ferramentas do Folv's MUA Mod Manager 2.0 (visualizador de IGB, HUD, renomear traje,
guarda-roupa, roster por lugares, instalar personagem, verificação). O MUA Studio só chama as funções abaixo;
se este módulo faltar ou falhar, o resto continua normal.

Precisa de Pillow e numpy (Install dependencies.bat).
"""
from __future__ import annotations

VERSION = "0.1.0"


def view_igb(host, path: str | None = None):
    from .ui import IgbViewer
    return IgbViewer(host, path)


def open_skins(host, name: str | None = None):
    from .ui import CharacterWindow
    return CharacterWindow(host, name)


def open_roster(host):
    from .ui import RosterWindow
    return RosterWindow(host)


def install_character(host, path: str | None = None, pad: int | None = None):
    from .ui import InstallDialog
    return InstallDialog(host, pad=pad, path=path)


def check_character(host, name, book=None):
    from .ui import CheckWindow
    from . import core
    if not isinstance(name, str):  # Character de qualquer categoria
        book, name = core.book_for(name), name.name
    return CheckWindow(host, name, book)


def open_icons(host, name, book=None, talent=None):
    """Folha de ícones do personagem. Com talent, já abre com esse poder escolhido para trocar o ícone dele."""
    from .ui import IconsDialog
    from . import core
    char = None
    if not isinstance(name, str):
        char = name
        book, name = core.book_for(name), name.name
    return IconsDialog(host, name, book, talent=talent, char=char)


def test_move(host, target=None, move: str | None = None):
    """Ambiente de teste: executa um golpe (FightMove) com animação, efeitos, sons e chains."""
    from .ui import MoveTester
    return MoveTester(host, target, move)


def open_stage(host):
    """Prévia 3D do palco do menu de seleção (mannequins nos pads)."""
    from .ui import StageWindow
    return StageWindow(host)


def edit_textures(host, path: str):
    """Editor de texturas de qualquer .igb (acessório, model, mannequin...)."""
    from .ui import IgbTexturesDialog
    return IgbTexturesDialog(host, host, path)


def preview_anim(host, set_path: str, anim_name: str, owner=None, other=None):
    """Toca a animação 'anim_name' do conjunto set_path no corpo do dono (ou do outro personagem)."""
    from .ui import preview_animation
    return preview_animation(host, set_path, anim_name, owner, other)


def make_mannequin(host, target=None, book=None):
    """Criar mannequin: congelar a skin num quadro de animação, virar e gravar (ui/models/mannequin/<número>01.igb).
    target: Character de qualquer categoria ou nome interno (com book, ou o herostat do jogo selecionado)."""
    from .mannequin_ui import MannequinMaker
    from . import core
    from tkinter import messagebox
    if target is None:
        target = host._galeria_char() if hasattr(host, "_galeria_char") else None
    if target is None:
        return messagebox.showinfo("Criar mannequin", "Selecione um personagem primeiro.", parent=host)
    if not isinstance(target, str):
        book, target = core.book_for(target), target.name
    try:
        return MannequinMaker(host, book or core.Book(host.proj, "herostat"), target)
    except core.GalleryError as e:
        return messagebox.showinfo("Criar mannequin", str(e), parent=host)
