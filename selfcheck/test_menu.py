"""Ligações de menu criadas pelo plano de robustez."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import actions  # noqa: E402


class HelpMenu(unittest.TestCase):
    def test_selfcheck_action_in_help_menu(self):
        actions.register_defaults()
        a = actions.REGISTRY.get("help.selfcheck")
        self.assertIsNotNone(a)
        self.assertEqual(a.menu, "Ajuda")
        self.assertEqual(a.text(), "Verificar instalação...")

    def test_app_has_run_selfcheck(self):
        src = open(os.path.join(HERE, "app.py"), encoding="utf-8").read()
        self.assertIn("def run_selfcheck(self", src)


if __name__ == "__main__":
    unittest.main()
