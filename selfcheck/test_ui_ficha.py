"""Skin e animação embutidas na Ficha: o visualizador monta, mostra o traje e toca animações. Precisa do jogo."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base, uismoke  # noqa: E402


def _char(host):
    from galeria import core
    book = core.Book(host.proj, "herostat")
    for h in core.heroes(book.root()):
        c = host.proj.character(h.get("name"))
        if c is not None and core.costumes(h) and os.path.isfile(core.skin_path(host.proj, core.costumes(h)[0][1])):
            return c
    return None


def _window(root, mode):
    import tkinter as tk
    from galeria import embed
    from selfcheck.hosts import make_host
    host = make_host(root)
    win = tk.Toplevel(root)
    win.title("Ficha (teste)")
    win.geometry("1100x640")
    win.bind("<Escape>", lambda e: win.destroy())
    win.minsize(800, 500)
    pv = embed.CharacterPreview(win, host, _char(host), mode)
    pv.pack(fill="both", expand=True)
    pv.load()
    win.preview = pv
    return win


def skins(root): return _window(root, "skins")  # noqa: E704
def anims(root): return _window(root, "anims")  # noqa: E704


class FichaEmbed(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")

    def _root(self):
        import theme as th
        try:
            root = th.ctk.CTk()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"sem Tk: {e}")
        th.setup(root)
        root.withdraw()
        self.addCleanup(root.destroy)
        return root

    def test_skins_mode_shows_model_and_hud_without_animation_bar(self):
        root = self._root()
        win = _window(root, "skins")
        root.update()
        pv = win.preview
        self.assertIsNotNone(pv.view.model, "a skin deveria estar carregada")
        self.assertFalse(pv.view.anim_box.winfo_ismapped(), "no modo skins não há barra de animação")
        self.assertTrue(pv.costume_cb["values"], "a lista de trajes deveria ter itens")
        win.destroy()

    def test_anims_mode_lists_animations_and_plays_one(self):
        root = self._root()
        win = _window(root, "anims")
        root.update()
        v = win.preview.view
        self.assertTrue(v.anims, "o personagem deveria ter animações")
        self.assertTrue(v.anim_box.winfo_ismapped())
        self.assertTrue(v.playing, "a primeira animação deveria já estar tocando")
        win.preview.destroy()
        self.assertFalse(v.playing, "ao destruir, a animação para")
        win.destroy()

    def test_layout_in_both_themes(self):
        both = "selfcheck.test_ui_ficha:skins,selfcheck.test_ui_ficha:anims"
        for theme in ("dark", "light"):
            self.assertEqual(uismoke.run_isolated(both, theme, timeout=240), [], theme)


if __name__ == "__main__":
    unittest.main()
