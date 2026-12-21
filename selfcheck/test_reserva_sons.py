"""Reserva de sons: bancos (pastas de WAV + banco.json) fora do jogo. Sintético (não precisa do jogo)."""
import os
import shutil
import sys
import tempfile
import unittest
import wave

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    import numpy as np
    import reserva_sons as rs
except ImportError as e:  # sem numpy (ou módulo ainda não existe)
    if "numpy" not in str(e):
        raise
    np = None


def _sine(seconds=0.5, rate=22050, freq=440.0):
    t = np.arange(int(seconds * rate)) / rate
    return (np.sin(2 * np.pi * freq * t) * 12000).astype(np.int16)


@unittest.skipIf(np is None, "numpy não instalado")
class ReservaSynthetic(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="reserva_test_")
        self._recycle, rs.USE_RECYCLE = rs.USE_RECYCLE, False  # não encher a Lixeira com pastas de teste

    def tearDown(self):
        rs.USE_RECYCLE = self._recycle
        shutil.rmtree(self.root, ignore_errors=True)

    def test_create_and_list(self):
        rs.create_bank("Raios", self.root)
        rs.create_bank("Ácido", self.root)
        self.assertEqual(rs.list_banks(self.root), ["Ácido", "Raios"])
        with self.assertRaises(ValueError):
            rs.create_bank("Raios", self.root)

    def test_clean_name(self):
        self.assertEqual(rs.clean_name("Raios: azuis?"), "Raios azuis")
        self.assertEqual(rs.clean_name("  "), "som")

    def test_add_roundtrip(self):
        r = rs.create_bank("Raios", self.root)
        pcm = _sine()
        f = r.add(pcm, 22050, "raio_azul", "teste.mp3")
        self.assertEqual(f, "raio_azul.wav")
        s = r.sons()[0]
        self.assertAlmostEqual(s.seconds, 0.5, places=2)
        self.assertEqual((s.rate, s.channels, s.origem), (22050, 1, "teste.mp3"))
        x, rate = r.load(f)
        self.assertEqual(rate, 22050)
        self.assertLessEqual(float(np.abs(x[:len(pcm)] - pcm / 32768.0).max()), 1 / 32768 + 1e-6)

    def test_unique_names(self):
        r = rs.create_bank("Raios", self.root)
        self.assertEqual(r.add(_sine(), 22050, "raio"), "raio.wav")
        self.assertEqual(r.add(_sine(), 22050, "raio"), "raio_2.wav")

    def test_loose_wav_and_bad_json(self):
        r = rs.create_bank("Raios", self.root)
        with wave.open(os.path.join(r.path, "solto.wav"), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(1)
            w.setframerate(44100)
            w.writeframes(bytes([128, 130]) * 4410)
        with open(os.path.join(r.path, "banco.json"), "w", encoding="utf-8") as f:
            f.write("{quebrado")
        sons = r.sons()
        self.assertEqual([s.file for s in sons], ["solto.wav"])
        self.assertEqual((sons[0].channels, sons[0].rate, sons[0].tags), (2, 44100, []))
        self.assertTrue(os.path.exists(os.path.join(r.path, "banco.json.bak")))

    def test_tags_rename_find(self):
        r = rs.create_bank("Raios", self.root)
        r.add(_sine(), 22050, "raio")
        r.set_tags("raio.wav", ["azul", "Curto"])
        self.assertEqual(r.rename("raio.wav", "estalo"), "estalo.wav")
        s = r.sons()[0]
        self.assertEqual((s.file, s.tags), ("estalo.wav", ["azul", "Curto"]))
        self.assertEqual([x.file for x in r.find("curto")], ["estalo.wav"])
        self.assertEqual([x.file for x in r.find("estálo")], ["estalo.wav"])
        self.assertEqual(r.find("trovao"), [])

    def test_remove_and_rename_bank(self):
        r = rs.create_bank("Raios", self.root)
        r.add(_sine(), 22050, "raio")
        r.add(_sine(), 22050, "outro")
        r.remove("raio.wav")
        self.assertEqual([s.file for s in r.sons()], ["outro.wav"])
        self.assertNotIn("raio.wav", r._meta()["sons"])
        r2 = rs.rename_bank(r, "Trovões")
        self.assertEqual(rs.list_banks(self.root), ["Trovões"])
        self.assertEqual([s.file for s in r2.sons()], ["outro.wav"])
        rs.delete_bank(r2)
        self.assertEqual(rs.list_banks(self.root), [])

    def test_bom_json_is_read(self):
        r = rs.create_bank("Raios", self.root)
        r.add(_sine(), 22050, "raio")
        r.set_tags("raio.wav", ["azul"])
        p = os.path.join(r.path, "banco.json")
        data = open(p, encoding="utf-8").read()
        with open(p, "w", encoding="utf-8-sig") as f:  # salvo à mão no Bloco de Notas
            f.write(data)
        self.assertEqual(r.sons()[0].tags, ["azul"])
        self.assertFalse(os.path.exists(p + ".bak"))

    def test_case_only_rename(self):
        r = rs.create_bank("Raios", self.root)
        r.add(_sine(), 22050, "raio")
        r.set_tags("raio.wav", ["azul"])
        self.assertEqual(r.rename("raio.wav", "Raio"), "Raio.wav")
        self.assertEqual([(s.file, s.tags) for s in r.sons()], [("Raio.wav", ["azul"])])

    def test_float_wav_duration(self):
        import struct
        r = rs.create_bank("Raios", self.root)
        n, rate = 22050, 44100
        data = np.zeros(n * 2, "<f4").tobytes()  # 0,5 s estéreo float (exportação comum de DAW)
        fmt = struct.pack("<HHIIHH", 3, 2, rate, rate * 8, 8, 32)
        with open(os.path.join(r.path, "float.wav"), "wb") as f:
            f.write(b"RIFF" + struct.pack("<I", 4 + 8 + len(fmt) + 8 + len(data)) + b"WAVE" + b"fmt " +
                    struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data)
        s = r.sons()[0]
        self.assertEqual((s.channels, s.rate), (2, 44100))
        self.assertAlmostEqual(s.seconds, 0.5, places=2)


if __name__ == "__main__":
    unittest.main()
