"""Caixa de erro (crashlog_ui). Pulado se não houver tela para o Tk."""
import os
import sys
import tkinter
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import crashlog  # noqa: E402


def _buttons(win):
    out = {}
    stack = [win]
    while stack:
        w = stack.pop()
        stack.extend(w.winfo_children())
        try:
            t = w.cget("text")
        except Exception:
            continue
        if t and hasattr(w, "invoke") or t and w.__class__.__name__.endswith("Button"):
            out[t] = w
    return out


class DialogTests(unittest.TestCase):
    def setUp(self):
        try:
            import theme as th
            self.root = th.ctk.CTk()
            th.setup(self.root)
        except Exception as e:  # sem display
            self.skipTest(f"sem Tk: {e}")
        self.root.withdraw()
        self.saved = (sys.excepthook, tkinter.Tk.report_callback_exception, crashlog.LOG_DIR)
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        sys.excepthook, tkinter.Tk.report_callback_exception, crashlog.LOG_DIR = self.saved
        try:
            for job in self.root.tk.call("after", "info"):  # CTk deixa 'after' pendentes: sem eles o destroy fica mudo
                self.root.after_cancel(job)
            self.root.destroy()
        except Exception:
            pass

    def _tops(self):
        return [w for w in self.root.winfo_children() if isinstance(w, tkinter.Toplevel)]

    def test_dialog_buttons(self):
        import crashlog_ui
        crashlog_ui.show_error_dialog("RELATORIO TESTE", None, parent=self.root)
        self.root.update()
        top = self._tops()[0]
        names = _buttons(top)
        for label in ("Copiar relatório", "Abrir pasta de logs", "Continuar"):
            self.assertIn(label, names)
        names["Copiar relatório"].invoke()
        self.assertEqual(self.root.clipboard_get(), "RELATORIO TESTE")
        names["Continuar"].invoke()
        self.root.update()
        self.assertEqual(self._tops(), [])

    def test_only_one_dialog_at_a_time(self):
        import crashlog_ui
        crashlog_ui.show_error_dialog("A", None, parent=self.root)
        crashlog_ui.show_error_dialog("B", None, parent=self.root)
        self.root.update()
        self.assertEqual(len(self._tops()), 1)

    def test_error_in_tk_callback_is_reported(self):
        import crashlog_ui
        import tempfile
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        crashlog.LOG_DIR = tmp.name
        crashlog._reset_for_tests()
        crashlog_ui.install("teste")
        self.root.after(0, lambda: 1 / 0)
        self.root.update()
        self.assertTrue(os.listdir(tmp.name))
        self.root.update()
        self.assertEqual(len(self._tops()), 1)


if __name__ == "__main__":
    unittest.main()
