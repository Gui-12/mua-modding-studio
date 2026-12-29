"""Visualizador de IGB › Transparência: núcleo (enxerto de tipos, modos, alpha) e a janela, sempre em CÓPIAS dos
modelos do jogo. Precisa do jogo e de Pillow/numpy."""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base, uismoke  # noqa: E402

PRED = "models/safiraestrela/predator.igb"


def _copy(rel):
    d = tempfile.mkdtemp(prefix="transp_")
    p = os.path.join(d, os.path.basename(rel))
    shutil.copy2(os.path.join(base.GAME_ROOT, *rel.split("/")), p)
    return p


def factory(root):
    from selfcheck.hosts import make_host
    from galeria.ui import IgbViewer
    from galeria.transparencia_ui import TransparencyDialog
    make_host(root)
    v = IgbViewer(root, _copy(PRED))
    return TransparencyDialog(v).win


class Core(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT or not os.path.isfile(os.path.join(base.GAME_ROOT, *PRED.split("/"))):
            self.skipTest("sem o modelo do Predator")

    def test_predator_gets_blend_types_from_a_donor_and_switches_modes(self):
        from galeria import transparencia as T, igb
        data = open(os.path.join(base.GAME_ROOT, *PRED.split("/")), "rb").read()
        self.assertEqual(T.info(data)[0]["mode"], "opaco")
        self.assertTrue(T.needs_donor(data))
        donor = T.find_donor(data, [base.GAME_ROOT])
        self.assertIsNotNone(donor)
        out = T.apply(data, "normal", 0.5, open(donor, "rb").read())
        self.assertEqual((T.info(out)[0]["mode"], T.info(out)[0]["alpha"]), ("normal", 0.5))
        self.assertEqual(len(igb.load_model(out).meshes), len(igb.load_model(data).meshes))
        self.assertFalse(T.needs_donor(out))
        glow = T.apply(out, "brilho", 1.0)
        self.assertEqual(len(glow), len(out), "trocar de modo não pode acrescentar objetos")
        self.assertEqual(T.info(glow)[0]["mode"], "brilho")
        self.assertEqual(T.info(T.apply(glow, "opaco"))[0]["mode"], "opaco")

    def test_same_settings_keep_the_file_byte_identical(self):
        from galeria import transparencia as T
        p = os.path.join(base.GAME_ROOT, "models", "HalJordan", "greenbubble.IGB")
        if not os.path.isfile(p):
            self.skipTest("sem a bolha do Hal Jordan")
        b = open(p, "rb").read()
        self.assertEqual(T.apply(b, "normal", 0.5), b)


class Window(unittest.TestCase):
    def setUp(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")
        try:
            import numpy  # noqa: F401
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Galeria precisa de Pillow e numpy")

    def test_dark_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated("selfcheck.test_ui_galeria_transparencia:factory", "dark"), [])

    def test_light_theme_has_no_layout_issues(self):
        self.assertEqual(uismoke.run_isolated("selfcheck.test_ui_galeria_transparencia:factory", "light"), [])

    def test_save_copy_writes_a_translucent_model(self):
        import tkinter as tk
        from unittest import mock
        try:
            root = tk.Tk()
        except Exception as e:  # noqa: BLE001
            self.skipTest(f"sem Tk: {e}")
        self.addCleanup(root.destroy)
        root.withdraw()
        from selfcheck.hosts import make_host
        from galeria.ui import IgbViewer
        from galeria import transparencia_ui as TU, transparencia as T
        make_host(root)
        src = _copy(PRED)
        dst = os.path.join(os.path.dirname(src), "predator_transp.igb")
        v = IgbViewer(root, src)
        dlg = TU.TransparencyDialog(v)
        dlg._auto_donor()
        self.assertTrue(dlg.donor, "não achou modelo doador")
        dlg.mode.set("normal")
        dlg.alpha.set(40)
        with mock.patch.object(TU.filedialog, "asksaveasfilename", lambda **k: dst):
            dlg.save_copy()
        got = T.info(open(dst, "rb").read())[0]
        self.assertEqual((got["mode"], got["alpha"]), ("normal", 0.4))
        self.assertEqual(open(src, "rb").read(), open(os.path.join(base.GAME_ROOT, *PRED.split("/")), "rb").read(),
                         "a cópia original não pode mudar")


if __name__ == "__main__":
    unittest.main()
