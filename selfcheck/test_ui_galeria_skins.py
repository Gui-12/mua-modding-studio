"""Galeria › Skins e HUDs a 1366×768: sem texto cortado, Esc fecha, tema escuro e claro. Precisa do jogo e de Pillow/numpy."""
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
    return galeria.open_skins(root, root.proj.characters[0].name).win


class SkinsWindow(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")
        try:
            import numpy  # noqa: F401
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Galeria precisa de Pillow e numpy")

    def test_dark_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated("selfcheck.test_ui_galeria_skins:factory", "dark"), [])

    def test_light_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated("selfcheck.test_ui_galeria_skins:factory", "light"), [])


class GuardLogs(unittest.TestCase):
    def test_guard_logs_unexpected_errors_and_still_tells_the_user(self):
        import tempfile
        import tkinter as tk
        from unittest import mock
        try:
            import numpy  # noqa: F401
            import PIL  # noqa: F401
            root = tk.Tk()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"sem Tk/Pillow/numpy: {e}")
        self.addCleanup(root.destroy)
        import crashlog
        from galeria import ui
        shown = []

        def boom():
            raise RuntimeError("falha ao gravar o traje")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(crashlog, "LOG_DIR", tmp), \
                mock.patch.object(ui.messagebox, "showerror", lambda *a, **k: shown.append(a)):
            ui._guard(root, "Trocar skin", boom)
            logs = os.listdir(tmp)
            self.assertTrue(logs, "o erro inesperado não foi para o log")
            self.assertIn("falha ao gravar o traje", open(os.path.join(tmp, logs[0]), encoding="utf-8").read())
        self.assertTrue(shown, "o usuário não foi avisado")


if __name__ == "__main__":
    unittest.main()
