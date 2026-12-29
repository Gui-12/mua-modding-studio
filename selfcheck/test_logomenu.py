"""Logo do menu: a placa gerada, a gravação (com volta ao original) e a janela. Tudo numa cópia, nunca no jogo."""
import os
import shutil
import sys
import tempfile
import tkinter as tk
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from galeria import igb  # noqa: E402
from logomenu import core  # noqa: E402
from selfcheck.hosts import game_root  # noqa: E402

VIEWED = ("ui/models/m_common_frame.igb", "ui/models/m_main_left_frame.igb")


def sample(w=900, h=300, color=(200, 40, 30, 255)):
    im = Image.new("RGBA", (w + 40, h + 40))
    d = ImageDraw.Draw(im)
    d.rectangle((20, 20, w + 19, h // 3), fill=color)               # em cima: uma cor
    d.rectangle((20, h * 2 // 3, w // 2, h + 19), fill=(30, 60, 220, 255))   # embaixo, só à esquerda: outra
    return im


class Base(unittest.TestCase):
    def setUp(self):
        root = game_root()
        if not root or core.missing(root):
            self.skipTest("sem a pasta do jogo")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "jogo")
        for f in core.FILES + (core.MOLD, core.BLANK) + VIEWED:
            src = core._orig(root, f) if f in core.FILES and core.has_originals(root) else core._path(root, f)
            os.makedirs(os.path.dirname(core._path(self.root, f)), exist_ok=True)
            shutil.copy2(src, core._path(self.root, f))
        for name, value in (("STORE", "guardado"), ("CACHE", "cache")):
            p = mock.patch.object(core, name, os.path.join(self.tmp.name, value))
            p.start()
            self.addCleanup(p.stop)
        self.proj = types.SimpleNamespace(root=self.root, backup=mock.Mock())

    def files(self):
        return {f: core._read(core._path(self.root, f)) for f in core.FILES}


class Placa(Base):
    def test_plate_has_the_whole_image_in_place(self):
        im, place = core.trim(sample()), core.Place(300, 200, 250)
        ms = core.scene(core.build(core._read(core._path(self.root, core.MOLD)), im, place))
        self.assertEqual(len(ms), 1)
        _n, pos, uv, _t, tex, _c = ms[0]
        p = pos + np.array(core.SLOT)
        self.assertAlmostEqual(p[:, 0].min(), 50, delta=.1)
        self.assertAlmostEqual(p[:, 0].max(), 350, delta=.1)
        h = 300 * im.height / im.width
        self.assertAlmostEqual(p[:, 2].max(), 250 + h / 2, delta=.1)
        self.assertAlmostEqual(p[:, 2].min(), 250 - h / 2, delta=.1)
        can = np.zeros((720, 1280, 3), np.float32)
        core.draw(can, ms, core.SLOT)
        x, y, w, hh = core.box_px(im.size, place)
        top, bottom = can[int(y + hh * .1), int(x + w * .5)], can[int(y + hh * .9), int(x + w * .2)]
        self.assertGreater(top[0], 150)         # vermelho em cima, azul embaixo: não está de cabeça para baixo
        self.assertGreater(bottom[2], 150)
        self.assertEqual(float(can[int(y + hh * .9), int(x + w * .8)].sum()), 0)    # vazio continua vazio

    def test_empty_area_has_no_triangles(self):
        px = core.texture(core.trim(sample()))
        pts, idx = core._mesh(px)
        self.assertFalse(((pts[:, 0] > .6) & (pts[:, 1] > .5)).any())
        self.assertLess(idx.max(), len(pts))

    def test_each_image_gets_its_own_texture_name(self):
        mold = core._read(core._path(self.root, core.MOLD))
        names = {core.texture_name(core.build(mold, sample(color=c), core.Place())) for c in ((255, 0, 0, 255), (0, 255, 0, 255))}
        self.assertEqual(len(names), 2)
        self.assertTrue(all(n.startswith(core.TEX_PREFIX) for n in names))

    def test_still_changes_only_the_logo_track(self):
        old = core._read(core._path(self.root, core.LAYOUT))
        new = core.lock_layout(old)
        self.assertEqual(len(new), len(old))

        def tracks(data):
            r = igb.Reader(data)
            out = {}
            for t in r.of_type("igTransform"):
                for q in r.refs(t):
                    if "Sequence" in q.type.name:
                        lst = r.ref(r.f(q, 2))
                        out[r.node_name(t)] = np.frombuffer(r.b, "<f4", r.f(lst, 2) * 3, r.mem(r.f(lst, 4)).start).reshape(-1, 3)
            return out
        a, b = tracks(old), tracks(new)
        self.assertEqual([k for k in a if not np.array_equal(a[k], b[k])], ["logo_ultimate"])
        self.assertTrue(np.allclose(b["logo_ultimate"], core.SLOT))
        self.assertEqual(core.lock_layout(new), new)

    def test_shapes_and_bad_images(self):
        mold = core._read(core._path(self.root, core.MOLD))
        for size in ((300, 900), (2400, 500), (64, 64)):
            igb.load_model(core.build(mold, sample(*size), core.Place()))
        with self.assertRaises(ValueError):
            core.trim(Image.new("RGBA", (50, 50)))
        with self.assertRaises(ValueError):
            core.trim(Image.new("RGBA", (900, 20), "red"))
        self.assertEqual(len(core.advice(Image.new("RGBA", (100, 50), "red"), core.Place(600, 0, 0))), 3)


class Gravar(Base):
    def test_install_twice_and_go_back(self):
        before = self.files()
        with self.assertRaises(ValueError):
            core.restore(self.proj)
        core.install(self.proj, core.trim(sample()), core.Place())
        self.assertTrue(core.is_ours(self.root))
        self.assertEqual(self.proj.backup.call_count, 5)
        for n in ("top_bar", "alliance", "bottom_bar"):
            self.assertEqual(self.files()[core.MODELS[n]], core._read(core._path(self.root, core.BLANK)))
        core.install(self.proj, core.trim(sample(600, 200)), core.Place(200, 300, 100, still=False))
        self.assertEqual(self.files()[core.LAYOUT], before[core.LAYOUT])     # com animação: o layout original
        im, place = core.load_state(self.root)
        self.assertEqual((im.width, place.width, place.x, place.still), (600, 200, 300, False))
        core.restore(self.proj)
        self.assertEqual(self.files(), before)

    def test_failure_leaves_everything_as_it_was(self):
        before, real, n = self.files(), core._write, []

        def broken(p, data):
            n.append(p)
            if len(n) == 3:
                raise OSError("disco cheio")
            real(p, data)
        with mock.patch.object(core, "_write", broken), self.assertRaises(OSError):
            core.install(self.proj, core.trim(sample()), core.Place())
        self.assertEqual(self.files(), before)

    def test_replaced_logo_is_never_kept_as_the_original(self):
        core.install(self.proj, core.trim(sample()), core.Place())
        shutil.rmtree(core.STORE)
        before = self.files()
        with self.assertRaises(ValueError):
            core.install(self.proj, core.trim(sample()), core.Place())
        self.assertFalse(core.has_originals(self.root))
        self.assertEqual(self.files(), before)

    def test_export_does_not_touch_the_game(self):
        before = self.files()
        out = os.path.join(self.tmp.name, "saida")
        self.assertEqual(len(core.export(self.root, core.trim(sample()), core.Place(), out)), 5)
        self.assertEqual(self.files(), before)
        self.assertTrue(core.is_ours(out))


class Janela(Base):
    def test_window(self):
        import theme as th
        from logomenu import ui
        try:
            root = tk.Tk()
        except tk.TclError as e:
            self.skipTest(f"sem tela: {e}")
        self.addCleanup(root.destroy)
        th.setup(root)
        root.withdraw()
        root.proj = self.proj
        before = self.files()
        with mock.patch.object(th, "set_setting"), mock.patch.object(ui.messagebox, "askyesno", return_value=True), \
                mock.patch.object(ui.messagebox, "showerror", side_effect=AssertionError):
            w = ui.LogoWindow(root)
            w.geometry("1100x640")
            root.update()
            self.assertEqual(w.adj.winfo_manager(), "")                 # sem imagem não há o que ajustar
            self.assertTrue(w.b_install.instate(["disabled"]))
            p = os.path.join(self.tmp.name, "a.png")
            sample().save(p)
            w.load(p)
            root.update()
            self.assertEqual(w.adj.winfo_manager(), "pack")
            self.assertLess(w.b_restore.winfo_rooty() + w.b_restore.winfo_height(), w.winfo_rooty() + w.winfo_height() + 1)
            x0, z0, w0 = w.place.x, w.place.z, w.place.width
            w._press(types.SimpleNamespace(x=100, y=100))
            w._move(types.SimpleNamespace(x=150, y=80))
            self.assertAlmostEqual((w.place.x - x0) * core.PX * w._zoom, 50, delta=.5)
            self.assertAlmostEqual((w.place.z - z0) * core.PX * w._zoom, 20, delta=.5)
            w.resize(1.1)
            self.assertAlmostEqual(w.place.width, w0 * 1.1, delta=.1)
            w.install()
            self.assertTrue(core.is_ours(self.root) and w.b_restore.instate(["!disabled"]))
            w.destroy()
            w = ui.LogoWindow(root)                                     # reabre com o que está no jogo
            root.update()
            self.assertAlmostEqual(w.place.width, w0 * 1.1, delta=.1)
            w.restore()
            root.update()
            self.assertEqual(self.files(), before)
            self.assertIsNone(w.image)


if __name__ == "__main__":
    unittest.main()
