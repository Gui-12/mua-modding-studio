"""Codec ADPCM de música: o que sai do codificador volta igual (não precisa do jogo)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    import numpy as np
    from musicas import codec
except ImportError as e:  # sem numpy
    np = None
    _why = str(e)


@unittest.skipIf(np is None, "numpy não instalado")
class CodecSynthetic(unittest.TestCase):
    def _pcm(self, frames=16384):
        rng = np.random.default_rng(7)
        t = np.arange(frames)
        wave = (np.sin(t / 20.0) * 8000).astype(np.int16)
        noise = rng.integers(-800, 800, frames).astype(np.int16)
        return np.stack([wave + noise, wave - noise], axis=1).astype(np.int16)

    def test_adpcm_stable_one_layer(self):
        data = codec.encode([self._pcm()], 0x02)
        self.assertEqual(codec.encode(codec.decode(data, 0x02), 0x02), data)

    def test_adpcm_stable_two_layers(self):
        data = codec.encode([self._pcm(), self._pcm(20000)], 0x22)
        self.assertEqual(codec.encode(codec.decode(data, 0x22), 0x22), data)


if __name__ == "__main__":
    unittest.main()
