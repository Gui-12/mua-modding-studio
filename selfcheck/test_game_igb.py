"""No seu jogo (somente leitura): o gravador de IGB sem alteração devolve os mesmos bytes.

ACHADO (2026-12-16): isto NÃO vale para todo arquivo. Em ~metade dos IGB v8 (inclusive alguns mannequins)
`Appender(data).build()` sai 2 bytes maior. O jogo aceita esses arquivos (mannequins gerados assim funcionam),
mas a garantia "byte-idêntico" só existe para v4, v6 e parte dos v8. Por isso a conferência usa uma baseline:
os arquivos que hoje saem idênticos não podem deixar de sair (regressão)."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base  # noqa: E402
from selfcheck.base import GameCase  # noqa: E402

try:
    from galeria.igbwrite import Appender
except ImportError:  # sem numpy
    Appender = None

BASELINE = os.path.join(HERE, "selfcheck", "baseline_igb.json")


def _identical(case, rel: str) -> bool:
    try:
        data = case.read(rel)
        return Appender(data).build() == data
    except Exception:
        return False


@unittest.skipIf(Appender is None, "numpy não instalado")
class GameIgb(GameCase):
    def test_files_that_rebuilt_identically_still_do(self):
        self.require_game()
        if base.RECORD_BASELINE:
            files = (self.sample(self.files_under("actors", (".igb",)), 80)
                     + self.sample(self.files_under("ui/models/mannequin", (".igb",)), 40))
            good = [f for f in files if _identical(self, f)]
            with open(BASELINE, "w", encoding="utf-8") as f:
                json.dump({"files": good}, f, indent=0)
            print(f"  (baseline) {len(good)} de {len(files)} IGB saem idênticos")
            return
        if not os.path.isfile(BASELINE):
            self.skipTest("sem baseline: rode python -m selfcheck --record-baseline")
        with open(BASELINE, encoding="utf-8") as f:
            expected = json.load(f)["files"]
        present = [r for r in expected if os.path.isfile(os.path.join(self.root, r))]
        self.assertTrue(present, "nenhum arquivo da baseline existe neste jogo")
        for rel in present:
            with self.subTest(arquivo=rel):
                self.assertTrue(_identical(self, rel), "deixou de reproduzir os bytes originais")


if __name__ == "__main__":
    unittest.main()
