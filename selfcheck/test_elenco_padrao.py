"""Elenco do app: origem "MUA original" (os 50 personagens padrão com arquivos na pasta). Precisa do jogo."""
import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base  # noqa: E402

CHILD = r"""
import json, os, sys
sys.path.insert(0, os.environ["MUA_HERE"])
import app as appmod
a = appmod.App(os.environ["MUA_GAME_ROOT"])
a.withdraw()
labels = list(a.origin_cb["values"])
a.set_origin("padrao")
a.update()
t = a.trees["padrao"]
chars = [v for k, v in a._acts[t].items() if v[0] == "char"]
a.filter_var.set("bishop")
a.fill_characters()
a.update()
filtrado = [v[1].name for k, v in a._acts[t].items() if v[0] == "char"]
a.filter_var.set("")
a.fill_characters()
fora = [c.name for _, c in [v for v in a._acts[t].values() if v[0] == "char"] if a.char_status(c)[2] == "out"]
print(json.dumps({"labels": labels, "n": len(chars), "filtrado": filtrado, "fora": len(fora),
                  "todos_n": len([1 for v in a._acts[a.trees["all"]].values() if v[0] == "char"])}), flush=True)
os._exit(0)
"""


class ElencoPadrao(base.GameCase):
    def test_origin_lists_the_default_characters_found_in_the_folder(self):
        env = dict(os.environ, MUA_HERE=HERE, MUA_GAME_ROOT=base.GAME_ROOT)
        r = subprocess.run([sys.executable, "-c", CHILD], cwd=HERE, env=env, capture_output=True, text=True, timeout=240)
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-1500:])
        d = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertTrue(any(l.startswith("MUA original (50)") for l in d["labels"]), d["labels"])
        self.assertEqual(d["n"], 50)
        self.assertEqual(d["filtrado"], ["Bishop"])
        self.assertGreater(d["fora"], 0, "quem não está no herostat aparece como fora do jogo")


if __name__ == "__main__":
    unittest.main()
