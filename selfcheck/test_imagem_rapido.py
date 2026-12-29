"""Composição rápida do editor de imagem: mesma imagem que a conta inteira, em qualquer sequência de mudanças."""
import random
import unittest

import numpy as np

from imagem import ops, rapido
from imagem.doc import BLEND_MODES, Document, Layer

MODOS = [k for k, _n in BLEND_MODES if k and k != "diss"]


def premul(a):
    a = np.asarray(a).astype(float)
    return np.dstack([a[..., :3] * a[..., 3:] / 255, a[..., 3]])


class Rapido(unittest.TestCase):
    def setUp(self):
        self.r, self.g = random.Random(5), np.random.default_rng(5)

    def nova(self, normal=False):
        r = self.r
        w, h = r.randint(20, 160), r.randint(20, 160)
        lay = Layer("x", self.g.integers(0, 256, (h, w, 4), np.uint8), r.randint(-40, 150), r.randint(-40, 150))
        lay.blend = "norm" if normal else r.choice(MODOS)
        lay.opacity = r.choice([255, 120])
        if r.random() < .3:
            lay.mask, lay.mask_x, lay.mask_y = self.g.integers(0, 256, (h, w), np.uint8), lay.x, lay.y
        return lay

    def doc(self, normal=False):
        d = Document(220, 190)
        g = Layer("g", None)
        g.kind, g.blend, g.children = "group", self.r.choice(["pass", "norm"]), [self.nova(normal), self.nova(normal)]
        d.layers = [self.nova(normal) for _ in range(4)] + [g]
        return d

    def test_composto_igual_a_conta_inteira(self):
        d, c, r, v = self.doc(), rapido.Composto(), self.r, (50, 40, 160, 150)
        for i in range(150):
            lay, op = r.choice(list(d.all_layers())), r.randrange(10)
            if op == 0:
                lay.x += r.randint(-30, 30)
            elif op == 1:
                lay.visible = not lay.visible
            elif op == 2:
                lay.clip = not lay.clip
            elif op == 3:
                lay.opacity = r.randint(0, 255)
            elif op == 4 and lay.kind != "group":
                lay.blend = r.choice(MODOS)
            elif op == 5:
                d.layers.insert(r.randint(0, len(d.layers)), self.nova())
            elif op == 6 and len(d.layers) > 3:
                d.layers.pop(r.randrange(len(d.layers)))
            elif op == 7:
                r.shuffle(d.layers)
            elif op == 8 and lay.kind != "group":
                lay.img = self.g.integers(0, 256, lay.img.shape, np.uint8)
            elif op == 9:
                d.restore(d.snapshot())
            if i % 3:
                self.assertTrue(np.array_equal(c.pegar(d, v)[40:150, 50:160], d.composite(region=v)), f"passo {i}, mudança {op}")
            else:
                self.assertTrue(np.array_equal(c.pegar(d), d.composite()), f"passo {i}, mudança {op}")

    def test_traco_do_pincel(self):
        d, c = self.doc(), rapido.Composto()
        lay = d.layers[1]
        c.pegar(d)
        lay.expand_to(0, 0, 220, 190)
        st = ops.Stroke(lay.img, (255, 0, 0), 12, .8, 1.0, ox=lay.x, oy=lay.y)
        lay.img = st.out
        for x in range(30, 150, 15):
            b = st.to(x - lay.x, 80 - lay.y)
            c.tocar(d, lay, (b[0] + lay.x, b[1] + lay.y, b[2] + lay.x, b[3] + lay.y))
        self.assertTrue(np.array_equal(c.pegar(d), d.composite()))

    def test_quadro_do_arrasto(self):
        for normal in (True, False):
            for _ in range(20):
                d = self.doc(normal)
                lay = self.r.choice(list(d.all_layers()))
                a = rapido.Arrasto(d, lay, 1, {})
                for _q in range(2):
                    dx, dy = self.r.randint(-40, 40), self.r.randint(-40, 40)
                    for it in [lay, *d.all_layers(lay.children)]:
                        it.x, it.y, it.mask_x, it.mask_y = it.x + dx, it.y + dy, it.mask_x + dx, it.mask_y + dy
                    v = (10, 5, 200, 180)
                    dif = np.abs(premul(a.quadro(v)) - premul(d.composite(region=v))).max()
                    self.assertLessEqual(dif, 3, f"{lay.kind} {lay.blend}")

    def test_transformada(self):
        yy, xx = np.mgrid[0:120, 0:160]
        img = np.dstack([xx, yy, (xx + yy) // 2, np.full_like(xx, 255)]).astype(np.uint8)
        t = dict(sx=1.4, sy=.8, a=25.0, fh=True, fv=False, cx=150.0, cy=140.0)
        real, _x, _y = ops.transform(img, t["sx"], t["sy"], t["a"], True, False)
        d = Document(300, 280)
        d.layers = [Layer("", real, round(t["cx"] - real.shape[1] / 2), round(t["cy"] - real.shape[0] / 2))]
        a = d.composite().astype(int)
        b = rapido.Transformada(img).quadro(t, 1, (0, 0, 300, 280)).astype(int)
        dentro = (a[..., 3] == 255) & (b[..., 3] == 255)
        self.assertGreater(dentro.sum(), .9 * (a[..., 3] > 0).sum())
        self.assertLess(np.abs(a - b)[dentro].mean(), 2)


if __name__ == "__main__":
    unittest.main()
