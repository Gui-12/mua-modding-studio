"""Carregar imagem em qualquer formato (DDS, TGA, ...): sempre sai RGBA pronto para o jogo (sintético)."""
import os
import struct
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import imgload  # noqa: E402


def dds(bits, masks, payload, w=8, h=8, flags=0x41):
    """DDS sem compressão, com as máscaras de cor pedidas."""
    pf = struct.pack("<8I", 32, flags, 0, bits, *masks)
    return b"DDS " + struct.pack("<7I", 124, 0x100F, h, w, w * bits // 8, 0, 0) + bytes(44) + pf + struct.pack("<5I", 0x1000, 0, 0, 0, 0) + payload


class ImgLoad(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def path(self, name, data=None):
        p = os.path.join(self.tmp.name, name)
        if data is not None:
            with open(p, "wb") as f:
                f.write(data)
        return p

    def check(self, p, want, tol=0):
        im = imgload.open_image(p)
        self.assertEqual((im.mode, im.size), ("RGBA", (8, 8)), p)
        for got, w in zip(im.getpixel((3, 3)), want):
            self.assertLessEqual(abs(got - w), tol, f"{p}: {im.getpixel((3, 3))}")

    def test_common_formats(self):
        for ext, tol in ((".png", 0), (".tga", 0), (".bmp", 0), (".tif", 0), (".gif", 0), (".jpg", 6), (".webp", 6)):
            p = self.path("a" + ext)
            Image.new("RGB", (8, 8), (200, 100, 40)).save(p)
            self.check(p, (200, 100, 40, 255), tol)

    def test_dds_compressed(self):
        for fmt in ("DXT1", "DXT3", "DXT5"):
            p = self.path(fmt + ".dds")
            Image.new("RGBA", (8, 8), (200, 100, 40, 255)).save(p, pixel_format=fmt)
            self.check(p, (200, 100, 40, 255), 8)

    def test_dds_uncompressed(self):
        m = (0xFF0000, 0xFF00, 0xFF, 0xFF000000)
        self.check(self.path("a.dds", dds(32, m, bytes((40, 100, 200, 128)) * 64)), (200, 100, 40, 128))
        self.check(self.path("b.dds", dds(16, (0xF800, 0x7E0, 0x1F, 0), struct.pack("<H", 0xF800) * 64, flags=0x40)), (255, 0, 0, 255))

    def test_unused_alpha_becomes_opaque(self):
        p = self.path("z.tga")
        Image.new("RGBA", (8, 8), (200, 100, 40, 0)).save(p)
        self.check(p, (200, 100, 40, 255))

    def test_gray16(self):
        p = self.path("g.png")
        Image.fromarray(np.full((8, 8), 128 * 257, np.uint16)).save(p)
        self.check(p, (128, 128, 128, 255))

    def test_psd(self):
        from imagem import psd
        from imagem.doc import Document, Layer
        d = Document(8, 8)
        d.layers = [Layer("Fundo", np.full((8, 8, 4), (200, 100, 40, 255), np.uint8))]
        self.check(self.path("a.psd", psd.write_psd(d)), (200, 100, 40, 255), 1)

    def test_not_an_image(self):
        with self.assertRaises(Exception):
            imgload.open_image(self.path("x.dds", b"nada"))


if __name__ == "__main__":
    unittest.main()
