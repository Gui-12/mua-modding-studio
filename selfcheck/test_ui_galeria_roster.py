"""Galeria › Roster a 1366×768: sem texto cortado, Esc fecha, temas escuro e claro. Precisa do jogo e de Pillow/numpy."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base, uismoke  # noqa: E402


def factory(root):
    import galeria
    from selfcheck.hosts import make_host
    make_host(root)
    return galeria.open_roster(root).win


class RosterWindowLayout(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")
        try:
            import numpy  # noqa: F401
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Galeria precisa de Pillow e numpy")

    def test_dark_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated("selfcheck.test_ui_galeria_roster:factory", "dark"), [])

    def test_light_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated("selfcheck.test_ui_galeria_roster:factory", "light"), [])


if __name__ == "__main__":
    unittest.main()
