"""Janela "Integração com o Blender": quando aparece, o que acha, escolher caminhos e o teste de verdade."""
import os
import sys
import tempfile
import tkinter as tk
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from conversor import dependencias as dep  # noqa: E402
from conversor import ui_blender as ub  # noqa: E402


class Regras(unittest.TestCase):
    def test_when_it_shows_on_startup(self):
        self.assertTrue(ub.deve_mostrar({}, "b", "a"))                                  # primeira vez: sempre explica
        self.assertFalse(ub.deve_mostrar({ub.VISTO: True}, "b", "a"))
        self.assertTrue(ub.deve_mostrar({ub.VISTO: True}, None, "a"))                   # falta algo: lembra
        self.assertTrue(ub.deve_mostrar({ub.VISTO: True}, "b", None))
        self.assertFalse(ub.deve_mostrar({ub.VISTO: True, ub.NUNCA: True}, None, None))  # pediu para parar

    def test_paths_accept_what_people_pick(self):
        with tempfile.TemporaryDirectory() as t:
            for n in ("blender.exe", "blender-launcher.exe", "outro.exe"):
                open(os.path.join(t, n), "w").close()
            exe = os.path.join(t, "blender.exe")
            self.assertEqual(dep.exe_do_blender(os.path.join(t, "blender-launcher.exe")), exe)
            self.assertEqual(dep.exe_do_blender(exe), exe)
            self.assertIsNone(dep.exe_do_blender(os.path.join(t, "outro.exe")))
            self.assertIsNone(dep.pasta_do_addon(t))
            a = os.path.join(t, "mua_igb")
            os.makedirs(a)
            open(os.path.join(a, "export_core.py"), "w").close()
            self.assertEqual((dep.pasta_do_addon(t), dep.pasta_do_addon(a)), (a, a))
            with mock.patch.object(dep, "ler_ajustes", return_value={"blender": exe, "addon": a}):
                self.assertEqual((dep.achar_blender(), dep.achar_addon()), (exe, a))    # o escolhido vem primeiro

    def test_addon_comes_with_the_studio(self):
        with mock.patch.object(dep, "ler_ajustes", return_value={}), mock.patch.dict(os.environ, {"APPDATA": ""}):
            self.assertEqual(dep.achar_addon(), os.path.join(HERE, "mua_igb"))          # sem nada instalado no Blender
            self.assertEqual(dep.addon("export_core").__file__, os.path.join(HERE, "mua_igb", "export_core.py"))

    def test_missing_says_where_to_fix(self):
        with mock.patch.object(dep, "achar_blender", return_value=None), mock.patch.object(dep, "achar_addon", return_value=None):
            for e in dep.testar():
                self.assertIsInstance(e, dep.ErroConversao)
                self.assertIn("Integração com o Blender", str(e))

    def test_real_blender_and_addon(self):
        if not dep.achar_blender() or not dep.achar_addon():
            self.skipTest("sem Blender ou addon neste PC")
        self.assertEqual([x for x in dep.testar() if isinstance(x, Exception)], [])


class Janela(unittest.TestCase):
    def test_window_with_and_without_and_choosing(self):
        import theme as th
        try:
            root = th.ctk.CTk()
        except tk.TclError:
            self.skipTest("sem tela")
        self.addCleanup(root.destroy)
        th.setup(root)
        root.withdraw()
        aj = {}
        with tempfile.TemporaryDirectory() as t, mock.patch.object(th, "set_setting", lambda k, v: aj.__setitem__(k, v)), \
                mock.patch.object(th, "read_settings", lambda: dict(aj)), mock.patch.object(ub, "situacao", return_value=(None, None)) as sit:
            ub.ao_abrir(root)
            w = ub._win
            self.addCleanup(lambda: setattr(ub, "_win", None))
            root.update()
            self.assertTrue(aj[ub.VISTO])
            self.assertEqual(str(w.b_teste.cget("state")), "disabled")
            self.assertIn("Não encontrado", w.lb["addon"].cget("text"))
            # nada do fluxograma sai da área desenhada, nem texto da caixa
            x0, y0, x1, y1 = w.fluxo.bbox("all")
            self.assertTrue(x0 >= -2 and y0 >= -2 and x1 <= w.fluxo.winfo_width() + 2 and y1 <= w.fluxo.winfo_height() + 2)
            exe = os.path.join(t, "blender.exe")
            open(exe, "w").close()
            with mock.patch.object(ub.filedialog, "askopenfilename", return_value=exe), \
                    mock.patch.object(ub.dep, "gravar_ajustes") as g:
                sit.return_value = (exe, None)
                w.escolher_blender()
                g.assert_called_once_with(blender=exe)
            self.assertEqual(w.lb["blender"].cget("text"), exe)
            self.assertEqual(w.fluxo.tem, (True, False))
            w.destroy()


if __name__ == "__main__":
    unittest.main()
