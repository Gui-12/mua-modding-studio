"""Editor de áudio com bancos de reserva (banco_de_sons/): listar, importar, copiar de/para personagem.
Sintético: reserva e banco do personagem em pastas temporárias; nada do jogo é lido ou gravado."""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    import numpy as np
except ImportError:
    np = None


def _sine(seconds=0.4, rate=22050, freq=330.0):
    t = np.arange(int(seconds * rate)) / rate
    return (np.sin(2 * np.pi * freq * t) * 10000).astype(np.int16)


class _Proj:
    label = "teste"

    def __init__(self, root):
        self.root = root

    def npcs(self):
        return []

    def owns(self, p):
        return False

    def backup(self, p):
        pass


@unittest.skipIf(np is None, "numpy não instalado")
class ReservaNoEditor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        try:
            import theme as th
            cls.root = th.ctk.CTk()
            th.setup(cls.root)
        except tk.TclError as e:
            raise unittest.SkipTest(f"sem tela: {e}")
        cls.root.geometry("200x100+0+0")

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        import audio_ui
        import reserva_sons as rs
        import zsnd
        self.au, self.rs, self.zsnd = audio_ui, rs, zsnd
        self.tmp = tempfile.mkdtemp(prefix="reserva_ui_")
        self.res_root = os.path.join(self.tmp, "banco_de_sons")
        os.makedirs(self.res_root)
        patches = [mock.patch.object(rs, "ROOT", self.res_root), mock.patch.object(rs, "USE_RECYCLE", False)]
        self.asked = []
        mb = self.au.messagebox
        for name in ("askyesno", "askokcancel"):
            patches.append(mock.patch.object(mb, name, lambda *a, **k: (self.asked.append(a), True)[1]))
        patches.append(mock.patch.object(mb, "askyesnocancel", lambda *a, **k: False))
        for name in ("showinfo", "showerror", "showwarning"):
            patches.append(mock.patch.object(mb, name, lambda *a, **k: self.asked.append(a)))
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        rs.create_bank("Raios", self.res_root)
        rs.create_bank("Vozes", self.res_root)
        app = self.root
        app.proj = _Proj(self.tmp)
        app.all_characters = lambda: []
        app.all_projects = lambda: []
        app.project_for_path = lambda p: app.proj
        app.status = lambda m: None
        self.ed = self.au.AudioEditor(app)
        self.addCleanup(self._close)
        # banco do personagem (lado B): banco novo em pasta temporária, com um som mono e um estéreo
        self.bank_path = os.path.join(self.tmp, "sounds", "eng", "t", "e", "teste_m.zsm")
        self.ed.load("B", self.bank_path, new=True)
        b = self.ed.s["B"].bank
        b.add_pcm(zsnd.pjw_hash("char/teste_m/grito"), _sine().tolist(), 22050, "grito.wav")
        b.add_pcm(zsnd.pjw_hash("char/teste_m/musica"), _sine().tolist(), 22050, "musica.wav")
        struct.pack_into("<H", b.samples[b.sample_of(1)][1], 2, 0x02)  # marca estéreo (música)
        self.ed.s["B"].names = {b.sounds[0][0]: "char/teste_m/grito", b.sounds[1][0]: "char/teste_m/musica"}
        self.ed.fill("B")

    def _close(self):
        for k in ("A", "B"):
            self.ed.s[k].dirty = False
        self.ed.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _open(self, key, name):
        combo = self.ed.w[key]["char"]
        combo.set(f"Reserva: {name}")
        self.ed.char_changed(key)
        self.assertIsNotNone(self.ed.s[key].reserva)

    def _audio_file(self):
        p = os.path.join(self.tmp, "tiro.wav")
        import som_ajuste as sa
        ff = sa.ffmpeg()
        if ff:
            mp3 = os.path.join(self.tmp, "tiro.mp3")
            subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", "sine=f=440:d=0.6", "-ac", "2", "-ar", "48000", mp3],
                           creationflags=0x08000000 if os.name == "nt" else 0)
            if os.path.exists(mp3):
                return mp3
        sa.write_wav(p, _sine(0.6, 48000), 48000)
        return p

    def test_lists_reserves_on_top(self):
        vals = list(self.ed.w["A"]["char"].all_values)
        self.assertEqual(vals[:3], ["+ Novo banco de reserva...", "Reserva: Raios", "Reserva: Vozes"])

    def test_import_into_reserve(self):
        self._open("A", "Raios")
        before = self.ed.s["B"].bank.to_bytes()
        src = self._audio_file()
        with mock.patch.object(self.au.filedialog, "askopenfilenames", lambda **k: [src]):
            self.ed.import_wav("A", adjust=False)
        self.assertEqual(len(self.ed.w["A"]["tv"].get_children()), 1)
        self.assertTrue(os.path.exists(os.path.join(self.res_root, "Raios", "tiro.wav")))
        self.assertEqual(self.ed.s["B"].bank.to_bytes(), before)

    def test_copy_reserve_to_char(self):
        r = self.rs.open_bank("Raios", self.res_root)
        r.add(_sine(0.5, 44100), 44100, "Raio Azul")
        r.add(_sine(0.5, 32000), 32000, "estalo")
        self._open("A", "Raios")
        tv = self.ed.w["A"]["tv"]
        tv.selection_set(tv.get_children())
        self.ed.copy("A", "B", move=True)
        b = self.ed.s["B"].bank
        i = b.find("char/teste_m/raio_azul")
        j = b.find("char/teste_m/estalo")
        self.assertTrue(i and j)
        self.assertEqual((b.fmt(i[0]), b.rate(i[0])), (self.zsnd.FMT_ADPCM, 44100))
        self.assertEqual(b.rate(j[0]), 22050)  # taxa fora das do jogo vira 22050
        self.assertTrue(self.ed.s["B"].dirty)
        self.assertEqual(len(r.sons()), 2)  # mover da reserva não apaga

    def test_copy_char_to_reserve_and_stereo_refused(self):
        self._open("A", "Vozes")
        tv = self.ed.w["B"]["tv"]
        tv.selection_set(tv.get_children())
        self.ed.copy("B", "A")
        files = [s.file for s in self.rs.open_bank("Vozes", self.res_root).sons()]
        self.assertEqual(files, ["grito.wav"])
        self.assertTrue(any("Músicas" in " ".join(map(str, a)) for a in self.asked) or
                        "Músicas" in str(self.ed.msg.cget("text")))

    def test_same_reserve_both_sides(self):
        r = self.rs.open_bank("Raios", self.res_root)
        r.add(_sine(), 22050, "raio")
        self._open("A", "Raios")
        self._open("B", "Raios")
        tv = self.ed.w["A"]["tv"]
        tv.selection_set(tv.get_children())
        self.ed.copy("A", "B")
        self.assertEqual(len(r.sons()), 1)
        self.assertIn("mesmo banco", str(self.ed.msg.cget("text")))

    def test_copy_survives_load_failure(self):
        """Um som que não abre não pode deixar o banco do personagem pela metade."""
        r = self.rs.open_bank("Raios", self.res_root)
        r.add(_sine(), 22050, "grito")   # mesmo nome de um som que o banco B já tem
        r.add(_sine(), 22050, "bom")
        self._open("A", "Raios")
        b = self.ed.s["B"].bank
        old = b.audio(b.find("char/teste_m/grito")[0])
        real = self.rs.Reserva.load

        def load(res, f):
            if f == "grito.wav":
                raise RuntimeError("arquivo sumiu")
            return real(res, f)
        tv = self.ed.w["A"]["tv"]
        tv.selection_set(tv.get_children())
        with mock.patch.object(self.rs.Reserva, "load", load):
            self.ed.copy("A", "B")
        b = self.ed.s["B"].bank
        self.assertEqual(b.audio(b.find("char/teste_m/grito")[0]), old)  # original intacto
        self.assertTrue(b.find("char/teste_m/bom"))
        self.assertTrue(self.ed.s["B"].dirty)
        self.assertTrue(any("grito.wav" in " ".join(map(str, a)) for a in self.asked))

    def test_reserve_action_errors_are_shown(self):
        r = self.rs.open_bank("Raios", self.res_root)
        r.add(_sine(), 22050, "raio")
        self._open("A", "Raios")
        self.ed.w["A"]["tv"].selection_set("raio.wav")
        with mock.patch.object(self.au.simpledialog, "askstring", lambda *a, **k: "novo"), \
                mock.patch.object(self.rs.os, "rename", mock.Mock(side_effect=PermissionError("em uso"))):
            self.ed.rename("A")  # não pode estourar
        self.assertTrue(any("em uso" in " ".join(map(str, a)) for a in self.asked))
        self.ed.w["A"]["tv"].selection_set("raio.wav")  # o erro relê a lista (seleção some)
        with mock.patch.object(self.rs.Reserva, "load", mock.Mock(side_effect=RuntimeError("wav ruim"))):
            self.ed.adjust("A")
        self.assertTrue(any("wav ruim" in " ".join(map(str, a)) for a in self.asked))

    def test_accents_folded_in_game_name(self):
        r = self.rs.open_bank("Raios", self.res_root)
        r.add(_sine(), 22050, "Explosão Forte")
        self._open("A", "Raios")
        tv = self.ed.w["A"]["tv"]
        tv.selection_set(tv.get_children())
        self.ed.copy("A", "B")
        self.assertTrue(self.ed.s["B"].bank.find("char/teste_m/explosao_forte"))

    def test_both_sides_refresh(self):
        r = self.rs.open_bank("Raios", self.res_root)
        r.add(_sine(), 22050, "raio")
        self._open("A", "Raios")
        self._open("B", "Raios")
        self.ed.w["A"]["tv"].selection_set("raio.wav")
        self.ed.remove("A")
        self.assertEqual(self.ed.w["B"]["tv"].get_children(), ())

    def test_tags_carried_reserve_to_reserve(self):
        r = self.rs.open_bank("Raios", self.res_root)
        r.add(_sine(), 22050, "raio")
        r.set_tags("raio.wav", ["azul"])
        self._open("A", "Raios")
        self._open("B", "Vozes")
        self.ed.w["A"]["tv"].selection_set("raio.wav")
        self.ed.copy("A", "B")
        self.assertEqual(self.rs.open_bank("Vozes", self.res_root).sons()[0].tags, ["azul"])

    def test_bad_bank_after_reserve_clears_rows(self):
        r = self.rs.open_bank("Raios", self.res_root)
        r.add(_sine(), 22050, "raio")
        self._open("A", "Raios")
        bad = os.path.join(self.tmp, "ruim.zsm")
        with open(bad, "wb") as f:
            f.write(b"nao e banco")
        self.ed.load("A", bad)
        self.assertEqual(self.ed.w["A"]["tv"].get_children(), ())
        self.ed.play("A")  # não pode estourar com linhas velhas

    def test_export_asks_before_overwrite(self):
        r = self.rs.open_bank("Raios", self.res_root)
        r.add(_sine(), 22050, "raio")
        out = os.path.join(self.tmp, "saida")
        os.makedirs(out)
        with open(os.path.join(out, "raio.wav"), "wb") as f:
            f.write(b"meu arquivo")
        self._open("A", "Raios")
        self.ed.w["A"]["tv"].selection_set("raio.wav")
        mb = self.au.messagebox
        with mock.patch.object(self.au.filedialog, "askdirectory", lambda **k: out), \
                mock.patch.object(mb, "askyesno", lambda *a, **k: False):
            self.ed.export_wav("A")
        self.assertEqual(open(os.path.join(out, "raio.wav"), "rb").read(), b"meu arquivo")


if __name__ == "__main__":
    unittest.main()
