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


def view_skin(host, char=None, uv: bool = False, skin: str | None = None, book=None):
    """Visualizador de IGB já com a skin do personagem (1º traje ou `skin`); uv=True liga o Mapa UV."""
    import os
    from .ui import IgbViewer
    from . import core
    path = None
    if char is not None:
        try:
            if isinstance(char, str):
                book, name = core.as_book(book or host.proj), char
            else:
                book, name = core.book_for(char), char.name
            if skin is None:
                st = core.hero(book.root(), name)
                cs = core.costumes(st) if st is not None else []
                skin = cs[0][1] if cs else None
            if skin:
                path = core.skin_path(book.proj, skin)
        except Exception:  # noqa: BLE001  sem skin achada: abre o visualizador vazio
            path = None
    v = IgbViewer(host, path if path and os.path.isfile(path) else None)
    if uv:
        v.enable_uv()
    return v


def open_skins(host, name: str | None = None):
    from .ui import CharacterWindow
    return CharacterWindow(host, name)


def embed_preview(parent, host, char, mode: str = "skins", open_full=None):
    """Visualizador para dentro de outra tela (Ficha do personagem). Chame .load() quando a aba aparecer."""
    from .embed import CharacterPreview
    return CharacterPreview(parent, host, char, mode, open_full)


def open_roster(host):
    from .ui import RosterWindow
    return RosterWindow(host)


def install_character(host, path: str | None = None, pad: int | None = None, char=None):
    """char: personagem de outro jogo / avulso já carregado -> 'Instalar no meu jogo'."""
    from .ui import InstallDialog
    return InstallDialog(host, pad=pad, path=path, char=char)


def check_character(host, name, book=None):
    from .ui import CheckWindow
    from . import core
    if not isinstance(name, str):  # Character de qualquer categoria
        book, name = core.book_for(name), name.name
    return CheckWindow(host, name, book)


def open_icons(host, name, book=None, talent=None, parent=None):
    """Folha de ícones do personagem. Com talent, já abre com esse poder escolhido para trocar o ícone dele."""
    from .ui import IconsDialog
    from . import core
    char = None
    if not isinstance(name, str):
        char = name
        book, name = core.book_for(name), name.name
    return IconsDialog(host, name, book, talent=talent, char=char, parent=parent)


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


def anim_tabs(ctl):
    """Janela Animações (extras.AnimMixer): barra de abas."""
    from .tabs import TabHost
    return TabHost(ctl)


def anim_viewer(parent, ctl):
    """Aba Visualizador da janela Animações."""
    from .animview import AnimViewer
    return AnimViewer(parent, ctl)


def anim_editor(parent, ctl):
    """Aba Editor da janela Animações (vazio: chame .open())."""
    from .animedit_ui import AnimEditor
    return AnimEditor(ctl.app, "", master=parent, ctl=ctl)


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


def create_mannequin(host, target=None):
    """Criar › Criar mannequin: do personagem selecionado; sem seleção, de qualquer skin (.igb) escolhida."""
    if target is None:
        target = host._galeria_char() if hasattr(host, "_galeria_char") else None
    if target is not None:
        return make_mannequin(host, target)
    import os
    from tkinter import filedialog
    from .mannequin_ui import MannequinMaker
    p = filedialog.askopenfilename(parent=host, title="Skin para o mannequin (actors/<número>.igb)",
                                   initialdir=os.path.join(host.proj.root, "actors"), filetypes=[("IGB", "*.igb")])
    return MannequinMaker(host, skin_path=p) if p else None


def create_animation(host, target=None):
    """Criar › Criar animação: abre o editor (cortar, loop, velocidade, espelhar, girar) com os conjuntos do personagem
    selecionado; sem seleção, pede o conjunto (actors/<set>.igb) e a skin que dá o esqueleto."""
    import os
    from tkinter import filedialog, messagebox
    from . import core
    from .animedit_ui import open_editor
    if target is None:
        target = host._galeria_char() if hasattr(host, "_galeria_char") else None
    if target is not None and not isinstance(target, str):
        try:
            sets = core.anim_sets(core.book_for(target), target.name)
        except Exception:  # noqa: BLE001
            sets = []
        if sets and hasattr(host, "anim_mixer"):   # janela Animações, já na aba do editor
            d = host.anim_mixer(target)
            if d.char_pos(target) >= 0:
                d.open_editor(sets[0], None, target)
                return d
            d.destroy()
        if sets:
            return open_editor(host, sets[0], None, owner=target, sets=sets)
        messagebox.showinfo("Criar animação", f"Não achei o conjunto de animações de {target.name}: escolha os arquivos.",
                            parent=host)
    actors = os.path.join(host.proj.root, "actors")
    sp = filedialog.askopenfilename(parent=host, title="Conjunto de animações (actors/<set>.igb)", initialdir=actors,
                                    filetypes=[("IGB", "*.igb")])
    if not sp:
        return None
    kp = filedialog.askopenfilename(parent=host, title="Skin que dá o esqueleto (actors/<número>.igb)",
                                    initialdir=os.path.dirname(sp), filetypes=[("IGB", "*.igb")])
    if not kp:
        return None
    return open_editor(host, sp, None, skin=core.read(kp), skin_label=os.path.basename(kp))
