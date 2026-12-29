"""Cores fixas (#rrggbb) no código: o total por arquivo só pode diminuir (catraca). As cores do tema ficam em theme.py.

Com --record-baseline o limite de cada arquivo passa a ser min(antigo, atual): só desce, nunca sobe."""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base  # noqa: E402

BASELINE = os.path.join(HERE, "selfcheck", "baseline_cores.json")
SKIP_DIRS = {"mua_igb", "vendor", "backups", "cache", "__pycache__", "selfcheck", "docs", "historico", "compilados", "criados",
             "excluidos", "herostat_guardados", "logs", ".git", ".superpowers", "gerados", "guarda_roupa", "lang"}
SKIP_FILES = {"theme.py"}  # é onde as cores são definidas
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


def count_colors() -> dict[str, int]:
    out = {}
    for d, dirs, files in os.walk(HERE):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith("MUAStudio_backups")]
        for f in files:
            if f.endswith(".py") and f not in SKIP_FILES:
                p = os.path.join(d, f)
                with open(p, encoding="utf-8", errors="replace") as fh:
                    n = len(HEX.findall(fh.read()))
                if n:
                    out[os.path.relpath(p, HERE).replace("\\", "/")] = n
    return out


class Cores(unittest.TestCase):
    def test_hardcoded_colors_never_increase(self):
        now = count_colors()
        old = {}
        if os.path.isfile(BASELINE):
            with open(BASELINE, encoding="utf-8") as f:
                old = json.load(f)["arquivos"]
        if base.RECORD_BASELINE:
            new = {k: min(v, old.get(k, v)) for k, v in now.items()}
            with open(BASELINE, "w", encoding="utf-8") as f:
                json.dump({"arquivos": dict(sorted(new.items()))}, f, indent=1)
            print(f"  (baseline) cores fixas: {sum(new.values())} em {len(new)} arquivos")
            return
        if not old:
            self.skipTest("sem baseline: rode python -m selfcheck --record-baseline")
        grew = {k: (old.get(k, 0), v) for k, v in now.items() if v > old.get(k, 0)}
        self.assertEqual(grew, {}, "cores fixas aumentaram (antes, agora); use as cores do tema (theme.py)")


if __name__ == "__main__":
    unittest.main()
