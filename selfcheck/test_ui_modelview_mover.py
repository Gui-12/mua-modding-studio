"""Prévia 3D (ModelView): o botão do meio move a vista e o modelo segue o cursor, na CPU e na placa de vídeo."""
import os
import sys
import tkinter as tk
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np  # noqa: E402


def _cube():
    from galeria import igb
    p = np.array([[x, y, z] for x in (-10, 10) for y in (-10, 10) for z in (0, 60)], np.float32)
    t = np.array([[0, 1, 3], [0, 3, 2], [4, 5, 7], [4, 7, 6], [0, 1, 5], [0, 5, 4], [2, 3, 7], [2, 7, 6]], np.int32)
    o = igb.Model()
    o.meshes = [igb.Mesh(p, np.zeros((8, 2), np.float32), t, None, (200, 200, 200, 255), "Body")]
    o.center, o.radius = p.mean(0), 35.0
    return o


class Pan(unittest.TestCase):
    def setUp(self):
        from galeria import render
        from galeria.ui import ModelView
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("sem tela")
        self.addCleanup(self.root.destroy)
        self.root.geometry("500x560+40+40")
        self.v = ModelView(self.root, allow_gpu=True)
        self.v.pack(fill="both", expand=True)
        self.v.on_gpu_error = None  # uma falha aqui não pode mexer na preferência gravada do usuário
        self.v.gpu.set(False)
        self.v.model = _cube()
        self.v.prep = render.Prepared(self.v.model)
        self.root.update()
        self.v.redraw()

    def drag(self, dx, dy, n=5):
        c = self.v.canvas
        x, y = 200, 200
        c.event_generate("<ButtonPress-2>", x=x, y=y)
        for i in range(1, n + 1):
            c.event_generate("<B2-Motion>", x=x + dx * i // n, y=y + dy * i // n)
        c.event_generate("<ButtonRelease-2>", x=x + dx, y=y + dy)
        self.root.update()

    def where(self):
        sx, sy, _ = self.v.camera().project(np.array([self.v.prep.center]))
        return float(sx[0]), float(sy[0])

    def check_follow(self):
        for yaw, pitch, zoom in ((0, 0, 1), (90, 0, 2.5), (-35, 40, 1.4), (180, -60, 4)):
            self.v.set_view(yaw)
            self.v.pitch, self.v.zoom = pitch, zoom
            self.v.redraw()
            x0, y0 = self.where()
            self.drag(50, -80)
            x1, y1 = self.where()
            self.assertAlmostEqual(x1 - x0, 50, delta=1.5)
            self.assertAlmostEqual(y1 - y0, -80, delta=1.5)
            self.assertEqual((self.v.yaw, self.v.pitch, self.v.zoom), (yaw, pitch, zoom))

    def test_cpu(self):
        self.check_follow()
        a = np.asarray(self.v.frame(200, 200))
        self.v.set_view(180)
        self.assertFalse(self.v.pan.any())
        self.assertTrue((a != np.asarray(self.v.frame(200, 200))).any())

    def test_gpu(self):
        from galeria import gpu
        ok, why = gpu.available()
        if not ok:
            self.skipTest(why)
        self.v.gpu.set(True)
        self.check_follow()
        self.assertTrue(self.v.use_gpu())

    def test_limit_and_reset(self):
        for _ in range(40):
            self.drag(0, 3000)
        self.assertLessEqual(float(np.linalg.norm(self.v.pan)), self.v.prep.radius * 3.0 + 1e-6)
        self.v.set_view(0)
        self.assertFalse(self.v.pan.any())


if __name__ == "__main__":
    unittest.main()
