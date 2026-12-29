"""Velocidade no chão (galeria/chao.py) e modo de repetição ao regravar uma animação. Precisa do jogo e de numpy."""
import glob
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base  # noqa: E402


class Ground(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not base.GAME_ROOT:
            raise unittest.SkipTest("sem a pasta do jogo")
        try:
            import numpy  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("sem numpy")
        from galeria import chao
        cls.data = None
        for f in sorted(glob.glob(os.path.join(base.GAME_ROOT, "actors", "*_*.igb"))):
            if "_4_combat" in f or os.path.getsize(f) > 1_500_000:
                continue
            with open(f, "rb") as fh:
                d = fh.read()
            try:
                if (chao.speeds(d).get("run") or 0) > 100:
                    cls.data = d
                    break
            except Exception:  # noqa: BLE001
                continue
        if cls.data is None:
            raise unittest.SkipTest("nenhum conjunto com corrida")

    def test_only_the_speed_changes(self):
        from galeria import chao
        out = chao.set_speeds(self.data, {"run": 240})
        self.assertEqual(len(out), len(self.data))
        self.assertLessEqual(sum(a != b for a, b in zip(out, self.data)), 8)
        self.assertEqual(chao.speeds(out), {**chao.speeds(self.data), "run": 240.0})

    def test_bad_values_are_refused(self):
        from galeria import chao, igb
        for bad in ({"run": -1}, {"run": 99999}, {"attack_light1": 40}, {"nao_existe": 1}):
            with self.assertRaises(igb.IgbError):
                chao.set_speeds(self.data, bad)

    def test_rewritten_run_keeps_repeating_and_moving(self):
        from galeria import anim, animedit, chao, igb
        skin = next((p for p in sorted(glob.glob(os.path.join(base.GAME_ROOT, "actors", "[0-9]*.igb")))
                     if "_" not in os.path.basename(p) and self._skel(p)), None)
        if skin is None:
            self.skipTest("nenhuma skin com esqueleto")
        baked = animedit.bake(self._skel(skin), anim.load_animations(self.data)["run"], animedit.Edit(speed=1.5))
        out = animedit.write(self.data, "run", "run", baked, replace=True)
        r = igb.Reader(out)
        run = next(a for a in chao._in_use(r) if r.node_name(a) == "run")
        self.assertEqual(chao.mode(r, run), chao.REPEAT)
        self.assertEqual(chao.speeds(out), chao.speeds(self.data))
        # o arquivo ainda guarda a corrida antiga: a velocidade nova tem de ir para a que está em uso
        self.assertEqual(chao.speeds(chao.set_speeds(out, {"run": 240}))["run"], 240.0)
        new = chao.set_speeds(out, {"run": 240})
        r2 = igb.Reader(new)
        run2 = next(a for a in chao._in_use(r2) if r2.node_name(a) == "run")
        self.assertEqual(r2.b[chao._motion_pos(r2, run2):][:4], __import__("struct").pack("<f", 240.0))

    @staticmethod
    def _skel(p):
        from galeria import anim, igb
        try:
            with open(p, "rb") as f:
                return anim.Skeleton.from_reader(igb.Reader(f.read()))
        except Exception:  # noqa: BLE001
            return None


if __name__ == "__main__":
    unittest.main()
