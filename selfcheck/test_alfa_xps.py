"""Transparência do XPS: vale o grupo de material da peça, não o nome dela."""
import os
import tempfile
import unittest

import numpy as np
from PIL import Image

from conversor import leitores
from conversor.modelo import Modelo, Peca


class AlfaDoGrupo(unittest.TestCase):
    def _alfa(self, nome, alfa):
        with tempfile.TemporaryDirectory() as d:
            t = os.path.join(d, "pano.png")
            px = np.full((64, 64, 4), 200, np.uint8)
            px[..., 3] = alfa
            Image.fromarray(px).save(t)
            m = Modelo("x", t)
            g = np.linspace(.02, .98, 20)
            m.uv = np.array([(u, v) for u in g for v in g])
            m.F = np.array([(i, i, i) for i in range(len(m.uv))])
            m.fm = np.zeros(len(m.F), int)
            m.pecas = [Peca(nome, textura=t)]
            leitores._alfa_do_grupo(m)
            return m.pecas[0].alfa

    def test_grupos(self):
        furado = np.where(np.arange(64) % 16 < 4, 0, 255)
        self.assertEqual(self._alfa("25_Suit02_1_0_0", furado), "recorte")
        self.assertEqual(self._alfa("24_Suit02_1_0_0", furado), "opaco")     # neste grupo o alfa é brilho
        self.assertEqual(self._alfa("Suit02", furado), "opaco")
        self.assertEqual(self._alfa("7_vidro_1_0_0", 90), "translucido")
        self.assertEqual(self._alfa("7_corpo_1_0_0", 255), "opaco")


if __name__ == "__main__":
    unittest.main()
