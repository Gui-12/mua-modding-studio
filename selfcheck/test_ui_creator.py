"""Criar personagem a 1366×768: sem texto cortado, Esc fecha, tema escuro e claro. Precisa do jogo."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base, uismoke  # noqa: E402


def factory(root):
    import project as pj
    from creator.__main__ import StandaloneHost
    from creator.wizard import CreatorWindow
    game = base.GAME_ROOT or os.environ.get("MUA_GAME_ROOT") or pj.find_game_root(HERE)
    return CreatorWindow(StandaloneHost(game), master=root)


def _at_step(root, i):
    win = factory(root)
    win._gallery_pick(win.chars[0])  # escolhe o personagem-base: sem ele os outros passos não abrem
    win.show_step(i)
    return win


def step1(root): return _at_step(root, 1)  # noqa: E704
def step2(root): return _at_step(root, 2)  # noqa: E704
def step3(root): return _at_step(root, 3)  # noqa: E704
def step4(root): return _at_step(root, 4)  # noqa: E704
def step5(root): return _at_step(root, 5)  # noqa: E704
def step6(root): return _at_step(root, 6)  # noqa: E704


ALL = ",".join(["selfcheck.test_ui_creator:factory"] + [f"selfcheck.test_ui_creator:step{i}" for i in range(1, 7)])


class CreatorWindowLayout(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")

    def test_every_step_in_dark_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated(ALL, "dark", timeout=240), [])

    def test_every_step_in_light_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated(ALL, "light", timeout=240), [])


if __name__ == "__main__":
    unittest.main()
