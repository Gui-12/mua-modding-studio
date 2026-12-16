"""Ferramenta de inspeção de janelas (uismoke): precisa achar texto cortado, falta de Esc e de tamanho mínimo."""
import os
import sys
import tkinter as tk
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import uismoke  # noqa: E402


def _need_display(case):
    try:
        r = tk.Tk()
        r.destroy()
    except tk.TclError as e:
        case.skipTest(f"sem Tk: {e}")


class Uismoke(unittest.TestCase):
    def setUp(self):
        _need_display(self)

    @staticmethod
    def _clean(root):
        win = tk.Toplevel(root)
        win.title("limpa")
        tk.Label(win, text="Tudo cabe").pack(fill="x")
        win.bind("<Escape>", lambda e: win.destroy())
        win.minsize(400, 300)
        return win

    def test_clean_window_has_no_issues(self):
        self.assertEqual(uismoke.inspect(self._clean, theme=None), [])

    def test_detects_clipped_button(self):
        def factory(root):
            win = self._clean(root)
            box = tk.Frame(win, width=60, height=40)
            box.pack_propagate(False)
            box.pack()
            tk.Button(box, text="Botão com texto bem comprido demais").pack(fill="both", expand=True)
            return win
        issues = uismoke.inspect(factory, theme=None)
        self.assertTrue(any("cortado" in i and "Botão com texto" in i for i in issues), issues)

    def test_detects_missing_escape_and_minsize(self):
        def factory(root):
            win = tk.Toplevel(root)
            tk.Label(win, text="x").pack()
            return win
        issues = uismoke.inspect(factory, theme=None)
        self.assertTrue(any("Esc" in i for i in issues), issues)
        self.assertTrue(any("tamanho mínimo" in i for i in issues), issues)

    def test_widget_inside_scrollable_canvas_is_not_flagged_below_the_edge(self):
        def factory(root):
            win = self._clean(root)
            canvas = tk.Canvas(win, height=50)
            canvas.pack(fill="x")
            inner = tk.Frame(canvas)
            canvas.create_window(0, 0, window=inner, anchor="nw")
            for i in range(60):
                tk.Label(inner, text=f"linha {i}").pack()
            return win
        issues = uismoke.inspect(factory, theme=None)
        self.assertFalse(any("borda de baixo" in i for i in issues), issues)

    def test_widget_below_the_edge_outside_a_canvas_is_flagged(self):
        def factory(root):
            win = self._clean(root)
            for i in range(80):
                tk.Label(win, text=f"linha solta {i}").pack()
            return win
        issues = uismoke.inspect(factory, theme=None)
        self.assertTrue(any("borda de baixo" in i for i in issues), issues)

    def test_both_theme_modes_open(self):
        for modo in ("dark", "light"):
            issues = uismoke.inspect(self._themed, theme=modo)
            self.assertEqual([i for i in issues if "exceção" in i], [], modo)

    @staticmethod
    def _themed(root):
        import theme as th
        win = tk.Toplevel(root)
        win.bind("<Escape>", lambda e: win.destroy())
        win.minsize(300, 200)
        th.Button(win, text="Botão do tema").pack()
        return win

    def test_reports_exception_from_factory(self):
        def factory(root):
            raise RuntimeError("quebrou ao abrir")
        issues = uismoke.inspect(factory, theme=None)
        self.assertTrue(any("quebrou ao abrir" in i for i in issues), issues)


if __name__ == "__main__":
    unittest.main()
