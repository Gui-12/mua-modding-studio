"""Editor de Imagem: misturador de canais, corresponder cor e presets (sintético, não precisa do jogo)."""
import os
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from imagem import ops, presets  # noqa: E402

IDENT = [[100, 0, 0, 0], [0, 100, 0, 0], [0, 0, 100, 0]]


def noise(lo, hi, seed=1, n=40):
    a = np.random.default_rng(seed).integers(lo, hi, (n, n, 4)).astype(np.uint8)
    a[..., 3] = 255
    return a


class Mixer(unittest.TestCase):
    def test_identity_keeps_pixels(self):
        a = noise(0, 256)
        np.testing.assert_array_equal(ops.channel_mixer(a, IDENT), a)

    def test_swap_constant_and_alpha(self):
        a = np.array([[[10, 20, 30, 77]]], np.uint8)
        out = ops.channel_mixer(a, [[0, 0, 100, 0], [0, 100, 0, 100], [100, 0, 0, 0]])
        self.assertEqual(out[0, 0].tolist(), [30, 255, 10, 77])
        self.assertEqual(a[0, 0].tolist(), [10, 20, 30, 77])  # o original (histórico) não muda

    def test_mono_uses_first_row(self):
        out = ops.channel_mixer(noise(0, 256), [[0, 100, 0, 0]] + IDENT[1:], mono=True)
        np.testing.assert_array_equal(out[..., 0], noise(0, 256)[..., 1])
        np.testing.assert_array_equal(out[..., 0], out[..., 2])


class Match(unittest.TestCase):
    def test_same_image_is_unchanged(self):
        a = noise(0, 256)
        s = ops.color_stats(a)
        self.assertLessEqual(np.abs(ops.match_color(a, s, s).astype(int) - a).max(), 1)

    def test_takes_source_tone(self):
        dst, src = noise(90, 130), noise(90, 130, 2)
        src[..., 0] += 60
        want = ops.color_stats(src)
        got = ops.color_stats(ops.match_color(dst, want, ops.color_stats(dst)))
        np.testing.assert_allclose(got["mean"], want["mean"], atol=1.5)
        np.testing.assert_allclose(got["std"], want["std"], atol=1.5)

    def test_fade_and_neutralize(self):
        dst, src = noise(90, 130), noise(90, 130, 2)
        src[..., 0] += 60
        s, d = ops.color_stats(src), ops.color_stats(dst)
        np.testing.assert_array_equal(ops.match_color(dst, s, d, fade=100), dst)
        mean = ops.color_stats(ops.match_color(dst, s, d, neutralize=True))["mean"]
        self.assertLess(max(abs(mean[1]), abs(mean[2])), 1.5)

    def test_transparent_and_unselected_pixels_do_not_count(self):
        a = noise(100, 120)
        ref = ops.color_stats(a[:, :20])
        a[:, 20:, :3] = 255
        sel = np.zeros((40, 40), np.uint8)
        sel[:, :20] = 255
        np.testing.assert_allclose(ops.color_stats(a, sel)["mean"], ref["mean"], atol=1e-2)
        a[:, 20:, 3] = 0
        np.testing.assert_allclose(ops.color_stats(a)["mean"], ref["mean"], atol=1e-2)
        a[..., 3] = 0
        self.assertIsNone(ops.color_stats(a))

    def test_flat_image_does_not_break(self):
        flat = np.full((8, 8, 4), 128, np.uint8)
        out = ops.match_color(flat, ops.color_stats(noise(0, 256)), ops.color_stats(flat))
        self.assertEqual(len(np.unique(out.reshape(-1, 4), axis=0)), 1)


class Presets(unittest.TestCase):
    def setUp(self):
        self.old = presets.PATH
        self.dir = tempfile.TemporaryDirectory()
        presets.PATH = os.path.join(self.dir.name, "presets.json")

    def tearDown(self):
        presets.PATH = self.old
        self.dir.cleanup()

    def test_save_load_delete(self):
        presets.save("hue", "Verde", {"h": 120, "cor": (1, 2, 3)})
        self.assertEqual(presets.user("hue"), {"Verde": {"h": 120, "cor": [1, 2, 3]}})
        self.assertEqual(presets.user("levels"), {})
        presets.delete("hue", "Verde")
        self.assertEqual(presets.user("hue"), {})

    def test_broken_file_is_kept_as_backup(self):
        with open(presets.PATH, "w") as f:
            f.write("{quebrado")
        presets.save("hue", "Azul", {"h": 1})
        self.assertEqual(list(presets.user("hue")), ["Azul"])
        with open(presets.PATH + ".bak") as f:
            self.assertEqual(f.read(), "{quebrado")

    def test_builtins_have_all_mixer_fields(self):
        for name, v in presets.BUILTIN["mixer"].items():
            self.assertEqual(len(v), 13, name)


if __name__ == "__main__":
    unittest.main()
