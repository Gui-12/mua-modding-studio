"""Simulations a 1366×768: sem texto cortado, Esc fecha, temas escuro e claro. Precisa do jogo."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base, uismoke  # noqa: E402


def factory(root):
    from selfcheck.hosts import make_host
    from simulador import open_simulador
    return open_simulador(make_host(root))


def _tab(root, t):
    """Abre a janela com o primeiro curso escolhido e a aba t (0 = Ficha ... 8 = Guia)."""
    from selfcheck.hosts import make_host
    from simulador import core, open_simulador
    host = make_host(root)
    course = core.courses(core.load_sim(host.proj))[0].get("name")
    win = open_simulador(host, course)
    win.nb.select(t)
    return win


def tab0(root): return _tab(root, 0)  # noqa: E704
def tab1(root): return _tab(root, 1)  # noqa: E704
def tab2(root): return _tab(root, 2)  # noqa: E704
def tab3(root): return _tab(root, 3)  # noqa: E704
def tab4(root): return _tab(root, 4)  # noqa: E704
def tab5(root): return _tab(root, 5)  # noqa: E704
def tab6(root): return _tab(root, 6)  # noqa: E704
def tab7(root): return _tab(root, 7)  # noqa: E704
def tab8(root): return _tab(root, 8)  # noqa: E704


ALL = ",".join(f"selfcheck.test_ui_simulador:tab{i}" for i in range(9))


class SimuladorLayout(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")

    def test_every_tab_in_dark_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated(ALL, "dark", timeout=300), [])

    def test_every_tab_in_light_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated(ALL, "light", timeout=300), [])


class FlagsToggle(unittest.TestCase):
    def test_flags_are_collapsed_by_default_and_toggle_open(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")
        import tkinter as tk
        import theme as th
        try:
            root = th.ctk.CTk()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"sem Tk: {e}")
        th.setup(root)
        root.withdraw()
        self.addCleanup(root.destroy)
        win = tab2(root)
        win.geometry("1366x768+0+0")
        for _ in range(3):
            root.update()

        def find(w, text):
            for c in w.winfo_children():
                try:
                    if c.cget("text") == text:
                        return c
                except (tk.TclError, ValueError):
                    pass
                r = find(c, text)
                if r is not None:
                    return r
        chefe = find(win, "chefe")
        btn = find(win, "Marcações ▸")
        self.assertIsNotNone(btn, "botão de marcações não encontrado")
        self.assertFalse(chefe.winfo_ismapped(), "as marcações deveriam começar recolhidas")
        btn.invoke()
        for _ in range(3):
            root.update()
        self.assertTrue(chefe.winfo_ismapped(), "as marcações deveriam aparecer ao abrir")
        self.assertEqual(btn.cget("text"), "Marcações ▾")
        win.destroy()


if __name__ == "__main__":
    unittest.main()
