"""NPC Spawner a 1366×768: sem texto cortado, Esc fecha, temas escuro e claro. Precisa do jogo."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base, uismoke  # noqa: E402


def factory(root):
    from selfcheck.hosts import make_host
    from spawner import open_spawner
    return open_spawner(make_host(root))


class SpawnerLayout(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")

    def test_dark_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated("selfcheck.test_ui_spawner:factory", "dark", timeout=180), [])

    def test_light_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated("selfcheck.test_ui_spawner:factory", "light", timeout=180), [])


if __name__ == "__main__":
    unittest.main()
