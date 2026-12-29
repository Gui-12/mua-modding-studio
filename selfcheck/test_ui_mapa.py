"""Widget de mapa (Simulations, Spawner, Lugares): girar, inclinar e continuar acertando o ponto do clique."""
import os
import struct
import tempfile
import tkinter as tk
import unittest
from types import SimpleNamespace

import automap_ui
import theme as th


def zam(path):
    """Minimapa mínimo: piso 1000 x 600 e uma parede."""
    v = [(0, 0, 50), (1000, 0, 50), (0, 600, 50), (1000, 600, 50), (400, 200, 203), (600, 200, 203), (400, 400, 203), (600, 400, 203)]
    d = struct.pack("<HhhH", 10, 0, 0, len(v)) + b"".join(struct.pack("<3h", *p) for p in v)
    d += struct.pack("<I", 0) + struct.pack("<H10H", 10, 0, 1, 2, 3, 3, 4, 4, 5, 6, 7)
    with open(path, "wb") as f:
        f.write(d)


def ev(x, y, state=0):
    return SimpleNamespace(x=x, y=y, x_root=x, y_root=y, state=state, delta=0)


class Mapa(unittest.TestCase):
    def setUp(self):
        self.root = th.ctk.CTk()
        th.setup(self.root)
        self.root.geometry("700x500+0+0")
        self.menu, self.click, self.drop = [], [], []
        self.m = automap_ui.MapCanvas(self.root, on_click=lambda m, e: self.click.append(m), on_menu=lambda m, e: self.menu.append(m),
                                      on_drop=lambda m, x, y: self.drop.append((m["key"], x, y)))
        self.m.pack(fill="both", expand=True)
        self.root.update()
        with tempfile.TemporaryDirectory() as t:
            zam(os.path.join(t, "a.zam"))
            self.m.load(os.path.join(t, "a.zam"))
        self.assertEqual(self.m.msg, "")
        self.m.set_markers([{"key": "1", "x": 200, "y": 100, "kind": "enemy", "text": "1", "drag": True}])
        self.root.update()

    def tearDown(self):
        self.root.destroy()

    def vai(self, yaw, tilt):
        self.m.set_view(yaw, tilt)
        self.root.update()

    def test_ida_e_volta(self):
        for yaw in (0, 37, 90, -135, 180):
            for tilt in (0, 30, 70):
                self.vai(yaw, tilt)
                for p in ((0, 0), (200, 100), (1000, 600)):
                    a = self.m.to_world(*self.m.to_screen(*p))
                    self.assertAlmostEqual(a[0], p[0], places=5)
                    self.assertAlmostEqual(a[1], p[1], places=5)

    def test_girar_mantem_o_meio(self):
        meio = self.m.cv.winfo_width() / 2, self.m.cv.winfo_height() / 2
        a = self.m.to_world(*meio)
        self.vai(70, 45)
        b = self.m.to_world(*meio)
        self.assertAlmostEqual(a[0], b[0], places=5)
        self.assertAlmostEqual(a[1], b[1], places=5)

    def test_botao_direito(self):
        m = self.m
        m._orbit_press(ev(300, 200))
        m._orbit_move(ev(302, 201))
        m._orbit_release(ev(302, 201))
        self.assertEqual((len(self.menu), m.yaw, m.tilt), (1, 0, 0), "parado = menu")
        m._orbit_press(ev(300, 200))
        m._orbit_move(ev(400, 100))
        m._orbit_release(ev(400, 100))
        self.assertEqual(len(self.menu), 1, "girou: não abre o menu")
        self.assertAlmostEqual(m.yaw, 40)
        self.assertAlmostEqual(m.tilt, 30)
        m._orbit_press(ev(300, 200))
        m._orbit_move(ev(330, 200, 1))
        self.assertEqual(m.yaw % 15, 0, "Shift encaixa de 15 em 15")

    def test_clicar_e_arrastar_ponto_girado(self):
        m = self.m
        self.vai(120, 50)
        m.fit()
        m.redraw()
        self.root.update()
        x, y = (round(v) for v in m.to_screen(200, 100))
        m._press(ev(x, y))
        m._release(ev(x, y))
        self.assertEqual(self.click[-1]["key"], "1")
        tx, ty = (round(v) for v in m.to_screen(700, 500))
        m._press(ev(x, y))
        m._move(ev(tx, ty))
        m._release(ev(tx, ty))
        k, wx, wy = self.drop[-1]
        self.assertEqual(k, "1")
        self.assertLess(abs(wx - 700) + abs(wy - 500), 8)

    def test_botoes(self):
        import time
        m = self.m

        def clica(nome):
            i = m.cv.find_withtag("c:" + nome)[0]
            a, b, c, d = m.cv.coords(i)
            e = ev(round((a + c) / 2), round((b + d) / 2))
            m._press(e)
            m._release(e)
            fim = time.time() + 5
            while m._anim_job is not None and time.time() < fim:
                self.root.update()
            self.root.update()
        n = len(self.click)
        clica("dir")
        self.assertEqual(m.yaw, -45)
        clica("esq")
        clica("esq")
        self.assertEqual(m.yaw, 45)
        clica("3d")
        self.assertEqual(m.tilt, automap_ui.TILT)
        clica("bussola")
        self.assertEqual((m.yaw, m.tilt), (0, automap_ui.TILT))
        clica("3d")
        self.assertEqual(m.tilt, 0)
        self.assertEqual(len(self.click), n, "botão do mapa não pode criar ponto")

    def test_tamanho_mantem_a_vista(self):
        m = self.m
        self.vai(30, 20)
        a = m.to_world(m.cv.winfo_width() / 2, m.cv.winfo_height() / 2)
        self.root.geometry("900x620+0+0")
        self.root.update()
        b = m.to_world(m.cv.winfo_width() / 2, m.cv.winfo_height() / 2)
        self.assertEqual((m.yaw, m.tilt), (30, 20))
        self.assertLess(abs(a[0] - b[0]) + abs(a[1] - b[1]), 1)


if __name__ == "__main__":
    unittest.main()
