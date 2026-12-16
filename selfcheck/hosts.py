"""Hospedeiro mínimo para abrir janelas de módulo nos testes de interface (o que o App do MUA Studio fornece)."""
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def game_root() -> str:
    from selfcheck import base
    import project as pj
    return base.GAME_ROOT or os.environ.get("MUA_GAME_ROOT") or pj.find_game_root(HERE)


def make_host(root):
    """Põe em `root` (o widget que será o pai das janelas) o que os módulos esperam de um App."""
    import anims
    import project as pj
    root.proj = pj.Project(game_root())
    root.created = pj.CreatedProject(root.proj.root, os.path.join(HERE, "criados"))
    root.anim_tools = anims.AnimTools(root.proj)
    root.all_characters = lambda: list(root.proj.characters) + list(root.created.characters)
    root.status = lambda m: None
    return root
