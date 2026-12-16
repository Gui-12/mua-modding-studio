"""Diálogos a 1366×768: sem texto cortado, Esc fecha, temas escuro e claro. Precisa do jogo."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base, uismoke  # noqa: E402


def factory(root):
    from dialogos import open_dialogos
    from selfcheck.hosts import make_host
    return open_dialogos(make_host(root))


def _tab(root, k):
    """Abre a janela já com uma conversa escolhida e a aba lateral k (0 elenco, 1 voz, 2 quem chama)."""
    from dialogos import core, open_dialogos
    from selfcheck.hosts import make_host
    host = make_host(root)
    win = open_dialogos(host, core.list_conversations(host.proj)[0])
    win.side_nb.select(k)
    return win


def tab0(root): return _tab(root, 0)  # noqa: E704
def tab1(root): return _tab(root, 1)  # noqa: E704
def tab2(root): return _tab(root, 2)  # noqa: E704


ALL = "selfcheck.test_ui_dialogos:factory," + ",".join(f"selfcheck.test_ui_dialogos:tab{i}" for i in range(3))


class DialogosLayout(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")

    def test_every_view_in_dark_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated(ALL, "dark", timeout=240), [])

    def test_every_view_in_light_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated(ALL, "light", timeout=240), [])


if __name__ == "__main__":
    unittest.main()
