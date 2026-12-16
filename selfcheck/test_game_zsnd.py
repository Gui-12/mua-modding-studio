"""No seu jogo (somente leitura): bancos de som que faziam round-trip continuam fazendo."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import zsnd  # noqa: E402
from selfcheck import base  # noqa: E402
from selfcheck.base import GameCase  # noqa: E402

BASELINE = os.path.join(HERE, "selfcheck", "baseline_zsnd.json")


class GameZsnd(GameCase):
    def _roundtrips(self, rel: str) -> bool:
        try:
            bank = zsnd.Bank(os.path.join(self.root, rel))
            return bank.to_bytes() == bank.original
        except Exception:
            return False

    def test_banks_that_roundtripped_still_do(self):
        self.require_game()
        banks = self.files_under("sounds", (".zsm", ".zss"))
        if base.RECORD_BASELINE:
            good = [b for b in banks if self._roundtrips(b)]
            with open(BASELINE, "w", encoding="utf-8") as f:
                json.dump({"banks": good}, f, indent=0)
            print(f"  (baseline) {len(good)} de {len(banks)} bancos gravados")
            return
        if not os.path.isfile(BASELINE):
            self.skipTest("sem baseline: rode python -m selfcheck --record-baseline")
        with open(BASELINE, encoding="utf-8") as f:
            expected = json.load(f)["banks"]
        present = [b for b in expected if os.path.isfile(os.path.join(self.root, b))]
        self.assertTrue(present, "nenhum banco da baseline existe neste jogo")
        for rel in present:
            with self.subTest(banco=rel):
                self.assertTrue(self._roundtrips(rel), "o banco deixou de reproduzir os bytes originais")


if __name__ == "__main__":
    unittest.main()
