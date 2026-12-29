"""Registro único das ações da interface do MUA Studio.

Cada ação existe UMA vez aqui e daqui saem: o botão direito (agrupado por assunto), os menus do cabeçalho
e a paleta de comandos (Ctrl+Shift+P). As ações só chamam funções que já existem no App, em extras e nos
módulos galeria / spawner / creator (esses continuam importados só quando usados, pelo próprio App).

Só interface: não importa app.py nem a lógica pesada no topo do arquivo."""
from __future__ import annotations

import os
import re
import tkinter as tk
from dataclasses import dataclass
from typing import Callable


@dataclass
class Ctx:
    """O que está selecionado quando a ação roda (personagem, poder, arquivo...)."""
    char: object = None      # pj.Character
    talent: str = ""         # nome interno do talento (absolsm_p3)
    power: str = ""          # nome exibido do poder (Freeze Breath)
    move: str = ""           # FightMove principal do poder (power3)
    path: str = ""           # arquivo clicado (efeito, model, .igb, pacote)
    kind: str = ""           # "open" | "model" (tipo do item de arquivo na árvore)
    res: tuple = ()          # ("fx" | "model", personagem, referência)
    proj: object = None      # pasta carregada (outro jogo / avulso)


def _true(app, ctx):
    return True


@dataclass
class Action:
    id: str
    label: object                       # texto PT (chave do i18n) ou função (ctx) -> texto
    scopes: tuple                       # "app" | "char" | "npc" | "power" | "file" | "proj"
    run: Callable                       # (app, ctx) -> chama a função existente
    shortcut: str = ""
    group: str = ""                     # submenu no botão direito: Abrir, Poderes, Visual, Animação e som, Gerenciar
    menu: str = ""                      # menu do cabeçalho: "Arquivo", "Editar", "Ver", "Ajuda", "Ferramentas/Jogo"...
    danger: bool = False                # vai para o fim, separado
    default: bool = False               # ação padrão (negrito; duplo clique)
    sep: bool = False                   # separador antes desta ação (no menu do cabeçalho)
    when: Callable = _true              # visível agora?
    palette: bool = True                # aparece na paleta de comandos

    def text(self, ctx: Ctx | None = None) -> str:
        return self.label(ctx or Ctx()) if callable(self.label) else self.label


REGISTRY: dict[str, Action] = {}


def register(a: Action) -> Action:
    REGISTRY[a.id] = a
    return a


# submenus que ganham um separador antes (no botão direito)
_SEP_BEFORE_GROUP = {"Gerenciar"}


# ================================================================ ações
def _galeria(fn, *a):
    return lambda app, ctx: app.galeria(fn, *(x(ctx) if callable(x) else x for x in a))


def _ch(ctx):
    return ctx.char


def _has(attr):
    return lambda app, ctx: bool(ctx.char is not None and getattr(ctx.char, attr, None))


def _fights(app, ctx):
    """Esconde ações de combate nos NPCs sem powerstyle (figurantes)."""
    return ctx.char is not None and not getattr(ctx.char, "noncombat", False)


def _is_created(app, ctx):
    return ctx.char is not None and getattr(ctx.char.proj, "kind", "") == "criado"


def _from_other(app, ctx):
    """Personagem de outra pasta carregada (outro jogo / avulso): pode ser instalado no jogo principal."""
    c = ctx.char
    if c is None or getattr(c, "is_npc", False) or getattr(c.proj, "kind", "") == "criado":
        return False
    main = getattr(app, "proj", None)
    return main is not None and c.proj is not main and \
        os.path.normcase(os.path.abspath(c.proj.root)) != os.path.normcase(os.path.abspath(main.root))


def _herostat_of(ctx):
    c = ctx.char
    return getattr(c.proj, "snippets", {}).get(c.name.lower()) or c.proj.herostat_path


def _open_herostat(app, ctx):
    c = ctx.char
    app.open_file(_herostat_of(ctx), r"^\s*name\s*=\s*" + re.escape(c.name) + r"\s*;")


def _open_entities(app, ctx):
    for p in ctx.char.entity_paths:
        app.open_file(p)


def _remove_power(app, ctx):
    import extras
    extras.remove_power(app, ctx.char, ctx.talent)


def _delete_created(app, ctx):
    import extras
    extras.delete_created(app, ctx.char)


def _export_npc(app, ctx):
    import extras
    extras.export_character(app, ctx.char)


def _is_igb(app, ctx):
    return ctx.path.lower().endswith(".igb")


IMAGE_EXTS = (".psd", ".psb", ".png", ".jpg", ".jpeg", ".bmp", ".tga", ".gif", ".webp", ".tif", ".tiff", ".dds")


def _is_image(app, ctx):
    return bool(ctx.path) and ctx.path.lower().endswith(IMAGE_EXTS + (".igb",))


def _pick_maptex(a, c):
    import maptex
    maptex.MapPicker(a, a.proj, lambda zone: maptex.open_map_textures(a, zone, a), "Texturas de qual mapa?")


def _pick_textures(app, ctx):
    """Card 'Texturas de IGB': a função da Galeria precisa de um .igb; escolhe o arquivo e chama a mesma função."""
    from tkinter import filedialog
    start = os.path.join(app.proj.root, "actors")
    p = filedialog.askopenfilename(parent=app, title="Escolha o .igb para editar as texturas",
                                   initialdir=start if os.path.isdir(start) else app.proj.root,
                                   filetypes=[("Modelos IGB", "*.igb"), ("Todos", "*.*")])
    if p:
        app.galeria("edit_textures", os.path.normpath(p))


# cards das áreas da barra de atividades: (id da ação, título, descrição de 1 linha)
AREA_CARDS = {
    "game": [
        ("game.herostat", "Herostat", "Heróis jogáveis: atributos, skins e lugar no menu."),
        ("game.npcstat", "NPCStat", "NPCs e vilões: vida, dano, talentos e powerstyle."),
        ("game.roster", "Roster visual", "Arrastar retratos para os lugares do menu; banco de reservas."),
        ("game.stage", "Palco do menu (3D)", "Prévia 3D dos lugares do menu de seleção."),
        ("game.spawner", "Trocar NPC do mapa", "Montar lutas: qual NPC cada spawner de mapa cria."),
        ("game.dialogos", "Diálogos (roteiro)", "Conversas como roteiro: falas, quem fala, retrato, voz e quem chama."),
        ("game.simulador", "Simulations", "Missões do simulador: herói, chefe, inimigos por slot, falas, disco; criar novas."),
        ("game.lugares", "Lugares", "Nome e imagem de cada zona e ponto de extração; renomeia em saídas, objetivos e falas."),
    ],
    "assets": [
        ("asset.igb", "Visualizador de IGB", "Skin, HUD, mannequin e acessórios em 3D, sem o Insight."),
        ("asset.image", "Editor de Imagem", "Estilo Photoshop: .psd com camadas, HUDs, ícones e telas de loading."),
        ("asset.loadscreens", "Loadscreens", "Todas as telas de loading por ato, personagem e zona; editar e criar."),
        ("asset.logomenu", "Logo do menu", "Trocar o logo do menu principal por qualquer imagem, com prévia e volta ao original."),
        ("asset.musicas", "Músicas do jogo", "Exploração, combate (2 camadas) e ambiente de cada fase e missão: ouvir, trocar, SoundCraft."),
        ("asset.videos", "Vídeos do jogo", "Cinemáticas, finais e briefings (.sfd): assistir, legendas e editar no FilmCraft."),
        ("asset.maptex", "Texturas de mapa", "Texturas de cada mapa: trocar, levar para outros mapas e deixar em movimento."),
        ("asset.textures", "Texturas de IGB", "Escolha um .igb: exportar as texturas em PNG e carregar por cima, com backup."),
        ("asset.fx", "Efeitos e models", "Copiar efeitos e models entre personagens."),
        ("asset.skinpack", "Pacote de skins", "Trajes de uma pasta ou .zip: abre Skins e HUDs do personagem selecionado."),
        ("edit.colors", "Cores do arquivo", "Trocar ou recolorir as cores do efeito ou powerstyle aberto no editor."),
    ],
    "create": [
        ("create.wizard", "Criar personagem do zero", "Assistente em etapas: nome, skins, poderes e pacotes."),
        ("create.clone", "Clonar / novo mod", "Parte de um personagem existente, com outro nome e número."),
        ("create.install", "Instalar personagem", "De uma pasta ou de um .zip, com o herostat."),
        ("create.export", "Compilar / exportar", "Salva o personagem selecionado pronto numa pasta."),
        ("create.mannequin", "Criar mannequin", "Pose (ou animação em loop) do personagem para o menu de seleção."),
        ("create.animation", "Criar animação", "A partir de outra: cortar, fazer loop, velocidade, espelhar e girar."),
        ("create.convert", "Conversor", "Modelos de DCUO, Injustice 2, DC Unchained, DC Legends e outros viram skins; animações e pesos."),
    ],
}


# ícone de cada cartão das áreas (nomes de theme.I)
AREA_ICONS = {
    "game.herostat": "database", "game.npcstat": "ghost", "game.roster": "layout_grid", "game.stage": "box", "game.spawner": "map_pin",
    "game.dialogos": "message_circle", "game.simulador": "target", "game.lugares": "map", "asset.igb": "box", "asset.image": "picture",
    "asset.loadscreens": "monitor", "asset.logomenu": "picture", "asset.musicas": "music", "asset.videos": "video", "asset.maptex": "layers",
    "asset.textures": "layers", "asset.fx": "wand_sparkles", "asset.skinpack": "shirt", "edit.colors": "palette",
    "create.wizard": "user_plus", "create.clone": "copy", "create.install": "download", "create.export": "package",
    "create.mannequin": "user", "create.animation": "film", "create.convert": "swap",
}


def register_defaults():
    """Monta o registro (uma vez). A ordem de registro é a ordem nos menus."""
    if REGISTRY:
        return
    R = register
    # ---------------------------------------------------------------- Arquivo
    R(Action("file.open", "Abrir arquivo...", ("app",), lambda a, c: a.open_dialog(), "Ctrl+O", menu="Arquivo"))
    R(Action("file.save", "Salvar e compilar", ("app",), lambda a, c: a.save_current(), "Ctrl+S", menu="Arquivo"))
    R(Action("file.save_all", "Salvar todos", ("app",), lambda a, c: a.save_all(), "Ctrl+Shift+S", menu="Arquivo"))
    R(Action("file.reload", "Recarregar do disco", ("app",), lambda a, c: a.reload_current(), menu="Arquivo"))
    R(Action("file.close", "Fechar aba", ("app",), lambda a, c: a.close_current(), "Ctrl+W", menu="Arquivo"))
    R(Action("file.add_game", "Carregar pasta de outro jogo...", ("app",), lambda a, c: a.add_game(), menu="Arquivo", sep=True))
    R(Action("file.add_loose", "Adicionar personagem avulso (pasta)...", ("app",), lambda a, c: a.add_loose(), menu="Arquivo"))
    R(Action("file.quit", "Sair", ("app",), lambda a, c: a.quit_app(), menu="Arquivo", sep=True))
    # ---------------------------------------------------------------- Editar
    R(Action("edit.find", "Localizar", ("app",), lambda a, c: a.current() and a.current().show_find(), "Ctrl+F", menu="Editar"))
    R(Action("edit.replace", "Substituir", ("app",), lambda a, c: a.current() and a.current().show_find(replace=True), "Ctrl+H",
             menu="Editar"))
    R(Action("edit.goto_def", "Ir para a definição", ("app",), lambda a, c: a.goto_def(), "F12 / Ctrl+clique", menu="Editar", sep=True))
    R(Action("edit.color", "Editar cor da linha", ("app",), lambda a, c: a.edit_color(), "Ctrl+K", menu="Editar"))
    R(Action("edit.colors", "Cores do arquivo...", ("app",), lambda a, c: a.colors_dialog(), "Ctrl+Shift+K", menu="Editar"))
    # ---------------------------------------------------------------- Ver (Tema e Idioma são rádios montados pelo App)
    R(Action("view.list", "Mostrar ou recolher a lista de personagens", ("app",), lambda a, c: a.toggle_list(), "Ctrl+B", menu="Ver"))
    R(Action("view.detach", "Abrir a aba atual em nova janela", ("app",), lambda a, c: a.detach_current(), "Ctrl+Shift+N", menu="Ver"))
    R(Action("view.dock_all", "Trazer todas as janelas para abas", ("app",), lambda a, c: a.dock_all(), menu="Ver"))
    R(Action("view.restore", "Backups e restauração...", ("app",), lambda a, c: a.open_restore(), menu="Ver", sep=True))
    R(Action("view.backups", "Abrir pasta de backups", ("app",), lambda a, c: a.open_backups(), menu="Ver"))
    R(Action("view.reload_herostat", "Reler o herostat", ("app",), lambda a, c: a.reload_project(), menu="Ver"))
    for n, (key, label) in enumerate((("chars", "Elenco"), ("game", "Jogo"), ("assets", "Assets"), ("create", "Criar"),
                                      ("files", "Explorar"), ("settings", "Ajustes")), 1):
        R(Action(f"view.area_{key}", label, ("app",), lambda a, c, k=key: a.set_area(k), f"Ctrl+{n}", menu="Ver/Áreas"))
    R(Action("view.theme_dark", "Tema escuro", ("app",), lambda a, c: a.set_theme("dark")))
    R(Action("view.theme_light", "Tema claro", ("app",), lambda a, c: a.set_theme("light")))
    # ---------------------------------------------------------------- Ajuda
    R(Action("help.palette", "Buscar ação, personagem ou arquivo...", ("app",), lambda a, c: a.open_palette(), "Ctrl+Shift+P",
             menu="Ajuda", palette=False))
    R(Action("help.start", "Início: primeiros passos e atalhos", ("app",), lambda a, c: a.show_welcome(), menu="Ajuda"))
    R(Action("help.blender", "Integração com o Blender...", ("app",), lambda a, c: a.blender_setup(), menu="Ajuda"))
    R(Action("help.selfcheck", "Verificar instalação...", ("app",), lambda a, c: a.run_selfcheck(), menu="Ajuda"))
    # ---------------------------------------------------------------- Jogo / Assets / Criar (vão para a barra de atividades na Fase 3)
    R(Action("game.herostat", "Herostat (heróis do jogo)", ("app",), lambda a, c: a.open_herostat(), menu="Jogo"))
    R(Action("game.npcstat", "NPCStat (NPCs e vilões)", ("app",), lambda a, c: a.open_npcstat(), menu="Jogo"))
    R(Action("game.roster", "Roster visual (organizar lugares do menu)...", ("app",), _galeria("open_roster"), menu="Jogo"))
    R(Action("game.stage", "Palco do menu (prévia 3D dos lugares)...", ("app",), _galeria("open_stage"), menu="Jogo"))
    R(Action("game.spawner", "Trocar NPC do mapa (montar lutas)...", ("app",), lambda a, c: a.npc_spawner(), menu="Jogo"))
    R(Action("game.dialogos", "Diálogos (roteiro)...", ("app",), lambda a, c: a.dialogos(), menu="Jogo"))
    R(Action("game.simulador", "Simulations (missões do simulador)...", ("app",), lambda a, c: a.simulador(), menu="Jogo"))
    R(Action("game.lugares", "Lugares (nomes e pontos de extração)...", ("app",), lambda a, c: a.lugares(), menu="Jogo"))
    R(Action("asset.igb", "Visualizador de IGB (skin, HUD, mannequin)...", ("app",), _galeria("view_igb"), menu="Assets"))
    R(Action("asset.image", "Editor de Imagem (PSD, HUDs, ícones)...", ("app",), lambda a, c: a.image_editor(), menu="Assets"))
    R(Action("asset.loadscreens", "Loadscreens (telas de loading)...", ("app",), lambda a, c: a.loadscreens(), menu="Assets"))
    R(Action("asset.logomenu", "Logo do menu principal...", ("app",), lambda a, c: a.logo_menu(), menu="Assets"))
    R(Action("asset.musicas", "Músicas do jogo (fases, combate, simulador, SoundCraft)...", ("app",), lambda a, c: a.musicas(), menu="Assets"))
    R(Action("asset.videos", "Vídeos do jogo (cinemáticas, legendas, FilmCraft)...", ("app",), lambda a, c: a.videos(), menu="Assets"))
    R(Action("asset.maptex", "Texturas de mapa (trocar, copiar, em movimento)...", ("app",), _pick_maptex, menu="Assets"))
    R(Action("asset.fx", "Efeitos e models...", ("app",), lambda a, c: a.copy_resources(c.char), menu="Assets"))
    R(Action("asset.textures", "Texturas de IGB...", ("app",), _pick_textures, menu="Assets"))
    R(Action("asset.skinpack", "Pacote de skins (em Skins e HUDs)...", ("app",),
             lambda a, c: a.galeria("open_skins", c.char or a.selected_char()), menu="Assets"))
    R(Action("create.wizard", "Criar personagem do zero (assistente)...", ("app",), lambda a, c: a.character_creator(),
             menu="Criar"))
    R(Action("create.clone", "Clonar personagem / criar novo mod...", ("app",), lambda a, c: a.clone_character(c.char),
             menu="Criar"))
    R(Action("create.install", "Instalar personagem (pasta ou ZIP)...", ("app",), _galeria("install_character"),
             menu="Criar"))
    R(Action("create.export", "Compilar personagem (salvar numa pasta)...", ("app",), lambda a, c: a.export_character(c.char),
             menu="Criar"))
    R(Action("create.mannequin", "Criar mannequin (pose ou animado)...", ("app",),
             lambda a, c: a.galeria("create_mannequin", c.char), menu="Criar"))
    R(Action("create.animation", "Criar animação (cortar, loop, espelhar)...", ("app",),
             lambda a, c: a.galeria("create_animation", c.char), menu="Criar"))

    # ================================================================ personagem (herói, criado, avulso, outro jogo) e NPC
    R(Action("create.convert", "Converter modelo de outro jogo (DCUO, Injustice, FBX, XPS)...", ("app",), lambda a, c: a.conversor(), menu="Criar"))
    R(Action("char.sheet", "Abrir ficha", ("char",), lambda a, c: a.open_sheet(c.char), default=True))
    R(Action("char.sheet_window", "Abrir ficha em nova janela", ("char",), lambda a, c: a.open_sheet_window(c.char)))
    R(Action("npc.sheet", "Abrir ficha", ("npc",), lambda a, c: a.open_npcstat(c.char.name), default=True, palette=False))
    R(Action("char.reload", "Reler arquivos", ("char", "npc"), lambda a, c: a.reload_character(c.char)))
    R(Action("char.restore", "Restaurar de um backup...", ("char", "npc"), lambda a, c: a.open_restore(c.char)))
    R(Action("npc.npcstat", "NPCStat", ("npc",), lambda a, c: a.open_npcstat(c.char.name), group="Abrir"))
    R(Action("char.powerstyle", "Powerstyle", ("char", "npc"), lambda a, c: a.open_file(c.char.powerstyle_path), group="Abrir",
             when=_has("powerstyle_path")))
    R(Action("char.talents", "Talentos", ("char",), lambda a, c: a.open_file(c.char.talents_path), group="Abrir",
             when=_has("talents_path")))
    R(Action("char.herostat", "Herostat", ("char",), _open_herostat, group="Abrir",
             when=lambda a, c: c.char is not None and bool(_herostat_of(c))))
    R(Action("char.entities", "Entidades", ("char", "npc"), _open_entities, group="Abrir", when=_has("entity_paths")))
    R(Action("char.copy_from", "Copiar um poder daqui...", ("char",), lambda a, c: a.copy_power(c.char), group="Poderes"))
    R(Action("char.receive", "Receber poder de outro...", ("char",), lambda a, c: a.copy_power(None, None, c.char), group="Poderes"))
    R(Action("char.organize", "Organizar níveis e tiers...", ("char",), lambda a, c: a.organize_powers(c.char), group="Poderes"))
    R(Action("char.to_npc", "Converter poder para NPC...", ("char",), lambda a, c: a.npc_power(c.char), group="Poderes"))
    R(Action("npc.receive_hero", "Converter poder de herói para este NPC...", ("npc",), lambda a, c: a.npc_power_to(c.char),
             group="Poderes", when=_fights))
    R(Action("vis.skins", "Skins e HUDs...", ("char", "npc"), _galeria("open_skins", _ch), group="Visual"))
    R(Action("vis.igb", "Visualizador de IGB (texturas e Mapa UV)...", ("char", "npc"), _galeria("view_skin", _ch),
             group="Visual"))
    R(Action("vis.uvmap", "Mapa UV da skin...", ("char", "npc"),
             lambda a, c: a.galeria("view_skin", c.char, uv=True), group="Visual"))
    R(Action("vis.icons", "Ícones dos poderes...", ("char",), _galeria("open_icons", _ch), group="Visual"))
    R(Action("vis.mannequin", "Criar mannequin (pose)...", ("char",), _galeria("make_mannequin", _ch), group="Visual"))
    R(Action("vis.fx", "Efeitos e models...", ("char", "npc"), lambda a, c: a.copy_resources(c.char), group="Visual"))
    R(Action("vis.power_colors", "Cores dos poderes...", ("char",), lambda a, c: a.power_colors(c.char), group="Visual"))
    R(Action("vis.fx_remove", "Remover efeitos dos golpes...", ("char",),
             lambda a, c: __import__("fx_remove").open_dialog(a, c.char), group="Visual"))
    R(Action("anim.mixer", "Mixer de animações...", ("char", "npc"), lambda a, c: a.anim_mixer(c.char), group="Animação e som"))
    R(Action("anim.audio", "Editor de áudio...", ("char", "npc"), lambda a, c: a.audio_editor(c.char), group="Animação e som"))
    R(Action("anim.test", "Testar golpes...", ("char", "npc"), _galeria("test_move", _ch), group="Animação e som",
             when=_fights))
    R(Action("npc.where", "Onde aparece / usar em mapas...", ("npc",), lambda a, c: a.npc_spawner(c.char.name, where=True)))
    R(Action("char.lines", "Falas nos diálogos...", ("char", "npc"), lambda a, c: a.dialogos(speaker=c.char.name)))
    R(Action("mg.clone", "Clonar / novo mod...", ("char",), lambda a, c: a.clone_character(c.char), group="Gerenciar"))
    R(Action("mg.install_here", "Instalar no meu jogo...", ("char",), lambda a, c: a.galeria("install_character", char=c.char),
             group="Gerenciar", when=_from_other))
    R(Action("mg.export", "Compilar (salvar numa pasta)...", ("char",), lambda a, c: a.export_character(c.char), group="Gerenciar"))
    R(Action("mg.export_npc", "Compilar NPC (salvar numa pasta)...", ("npc",), _export_npc, group="Gerenciar"))
    R(Action("mg.check", "Verificar arquivos...", ("char", "npc"), _galeria("check_character", _ch), group="Gerenciar"))
    R(Action("mg.renumber", "Trocar número interno...", ("char",), lambda a, c: a.renumber_character(c.char), group="Gerenciar"))
    R(Action("char.delete_created", "Excluir personagem criado...", ("char",), _delete_created, danger=True, when=_is_created))

    # ================================================================ poder
    R(Action("pw.explain", "Explicar", ("power",), lambda a, c: a.explain_talent(c.char, c.talent), "F1", default=True))
    R(Action("pw.open_ps", "Abrir no powerstyle", ("power",), lambda a, c: a.open_power(c.char, c.talent, c.move)))
    R(Action("pw.open_talent", "Abrir o talento", ("power",), lambda a, c: a.open_talent(c.talent, c.char)))
    R(Action("pw.colors", "Cores do poder...", ("power",), lambda a, c: a.power_colors(c.char, c.talent)))
    R(Action("pw.fine", "Ajuste fino (dano, custo, alcance...)...", ("power",), lambda a, c: a.fine_tune(c.char, c.talent)))
    R(Action("pw.fx_remove", "Remover efeitos dos golpes...", ("power",),
             lambda a, c: __import__("fx_remove").open_dialog(a, c.char, c.talent)))
    R(Action("pw.rename", "Renomear / editar descrição...", ("power",), lambda a, c: a.rename_power(c.char, c.talent), "F2"))
    R(Action("pw.icon", "Trocar ícone...", ("power",), lambda a, c: a.galeria("open_icons", c.char, talent=c.talent)))
    R(Action("pw.test", "Testar golpe", ("power",), lambda a, c: a.galeria("test_move", c.char, c.move or None)))
    R(Action("pw.copy", "Copiar para...", ("power",), lambda a, c: a.copy_power(c.char, c.talent), "Ctrl+T"))
    R(Action("pw.to_npc", "Converter para NPC...", ("power",), lambda a, c: a.npc_power(c.char, c.talent)))
    R(Action("pw.remove", "Remover poder (talento + moves)...", ("power",), _remove_power, danger=True))

    # ================================================================ arquivo da árvore (efeito, model, .igb, pacote)
    R(Action("f.open", "Abrir", ("file",), lambda a, c: a.open_file(c.path), default=True, palette=False,
             when=lambda a, c: bool(c.path) and c.kind == "open"))
    R(Action("f.igb_view", "Ver no visualizador de IGB", ("file",), lambda a, c: a.galeria("view_igb", c.path), palette=False,
             when=_is_igb))
    R(Action("f.image_edit", "Abrir no Editor de Imagem", ("file",), lambda a, c: a.image_editor(c.path), palette=False,
             when=_is_image))
    R(Action("f.igb_tex", "Editar texturas deste IGB...", ("file",), lambda a, c: a.galeria("edit_textures", c.path), palette=False,
             when=_is_igb))
    R(Action("f.copy_res", lambda c: f"Copiar este {'efeito' if c.res and c.res[0] == 'fx' else 'model'} para outro personagem...",
             ("file",), lambda a, c: a.copy_resources(c.res[1], [c.res[2]]), palette=False, when=lambda a, c: bool(c.res)))
    R(Action("f.rename_fx", "Renomear efeito (atualiza powerstyle e entidades)...", ("file",),
             lambda a, c: a.rename_effect(c.res[1], c.res[2]), palette=False,
             when=lambda a, c: bool(c.path) and bool(c.res) and c.res[0] == "fx"))
    R(Action("f.recolor", "Recolorir (cores do arquivo)...", ("file",), lambda a, c: (a.open_file(c.path), a.colors_dialog()),
             palette=False, when=lambda a, c: bool(c.path) and bool(c.res) and c.res[0] == "fx"))
    R(Action("f.show", "Mostrar na pasta", ("file",), lambda a, c: os.startfile(os.path.dirname(c.path)), palette=False,
             when=lambda a, c: bool(c.path)))

    # ================================================================ pasta carregada (outro jogo / avulso)
    R(Action("proj.reload", "Recarregar esta pasta", ("proj",), lambda a, c: a.reload_folder(c.proj), palette=False))
    R(Action("proj.show", "Mostrar na pasta", ("proj",), lambda a, c: os.startfile(getattr(c.proj, "folder", c.proj.root)),
             palette=False))
    R(Action("proj.remove", "Remover da lista (não apaga nada do disco)", ("proj",), lambda a, c: a.remove_project(c.proj),
             palette=False))


# ================================================================ montagem dos menus
def _visible(scope: str, app, ctx: Ctx) -> list[Action]:
    out = []
    for a in REGISTRY.values():
        if scope not in a.scopes:
            continue
        try:
            ok = a.when(app, ctx)
        except Exception:
            ok = False
        if ok:
            out.append(a)
    return out


def build_context_menu(app, menu: tk.Menu, scope: str, ctx: Ctx, bold_font=None, danger_fg=None) -> int:
    """Preenche `menu` com as ações do escopo: submenus por assunto, perigosas por último. Devolve o nº de linhas."""
    acts = _visible(scope, app, ctx)
    subs: dict[str, tk.Menu] = {}
    for a in [x for x in acts if not x.danger]:
        cmd = (lambda a=a: a.run(app, ctx))
        opts = {"label": a.text(ctx), "command": cmd}
        if a.shortcut:
            opts["accelerator"] = a.shortcut
        if a.default and bold_font:
            opts["font"] = bold_font
        if not a.group:
            menu.add_command(**opts)
            continue
        sub = subs.get(a.group)
        if sub is None:
            if a.group in _SEP_BEFORE_GROUP and menu.index("end") is not None:
                menu.add_separator()
            sub = subs[a.group] = tk.Menu(menu, tearoff=0)
            menu.add_cascade(label=a.group, menu=sub)
        sub.add_command(**opts)
    danger = [x for x in acts if x.danger]
    if danger:
        if menu.index("end") is not None:
            menu.add_separator()
        for a in danger:
            opts = {"label": a.text(ctx), "command": (lambda a=a: a.run(app, ctx))}
            if a.shortcut:
                opts["accelerator"] = a.shortcut
            if danger_fg:
                opts["foreground"] = danger_fg
            menu.add_command(**opts)
    end = menu.index("end")
    return 0 if end is None else end + 1


def fill_header_menu(app, menu: tk.Menu, name: str):
    """Itens do registro cujo `menu` é `name` (ou `name/Sub` vira submenu)."""
    subs: dict[str, tk.Menu] = {}
    for a in REGISTRY.values():
        if not a.menu or not (a.menu == name or a.menu.startswith(name + "/")):
            continue
        target = menu
        if "/" in a.menu:
            sub = a.menu.split("/", 1)[1]
            if sub not in subs:
                subs[sub] = tk.Menu(menu, tearoff=0)
                menu.add_cascade(label=sub, menu=subs[sub])
            target = subs[sub]
        if a.sep and target.index("end") is not None:
            target.add_separator()
        opts = {"label": a.text(), "command": (lambda a=a: a.run(app, app.current_ctx()))}
        if a.shortcut:
            opts["accelerator"] = a.shortcut
        target.add_command(**opts)


def _tr(s: str) -> str:
    """Traduz cada pedaço antes de juntar (palavras curtas como 'Arquivo' não são traduzidas dentro de frases)."""
    try:
        import i18n
        return i18n.tr(s)
    except Exception:
        return s


def _path(*parts) -> str:
    return " › ".join(_tr(p) for p in parts if p)


def palette_items(app, ctx: Ctx) -> list[tuple[str, str, object]]:
    """Ações do registro para a paleta: globais sempre; de personagem/poder com o que está selecionado."""
    items = []
    for a in REGISTRY.values():
        if not a.palette:
            continue
        scope = a.scopes[0]
        if scope == "app":
            items.append((_path(*(a.menu or "Ver").split("/"), a.text()), a.shortcut, (lambda a=a: a.run(app, app.current_ctx()))))
            continue
        if scope in ("char", "npc"):
            c = ctx.char
            if c is None or ("npc" if getattr(c, "is_npc", False) else "char") not in a.scopes:
                continue
            try:
                if not a.when(app, ctx):
                    continue
            except Exception:
                continue
            items.append((_path(a.group, a.text(ctx)) + f"  ({c.display})", a.shortcut or _tr("personagem"), (lambda a=a: a.run(app, ctx))))
            continue
        if scope == "power" and ctx.talent and ctx.char is not None:
            items.append((_path("Poder", a.text(ctx)) + f": {ctx.power or ctx.talent}", a.shortcut or _tr("poder"), (lambda a=a: a.run(app, ctx))))
    return items
