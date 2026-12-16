"""Modos do selfcheck: o --rapido deixa de fora as conferências de interface (que abrem janelas e levam minutos)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import __main__ as sc  # noqa: E402


class Modes(unittest.TestCase):
    def test_full_includes_ui_checks(self):
        names = sc.test_files(rapido=False)
        self.assertIn("test_ui_creator.py", names)
        self.assertIn("test_xmlb.py", names)

    def test_rapido_skips_ui_checks_only(self):
        names = sc.test_files(rapido=True)
        self.assertFalse([n for n in names if n.startswith("test_ui_") and n != "test_uismoke.py"])
        self.assertIn("test_xmlb.py", names)
        self.assertIn("test_uismoke.py", names)  # a ferramenta em si é rápida e continua testada


if __name__ == "__main__":
    unittest.main()
