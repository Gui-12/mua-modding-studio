"""No seu jogo (somente leitura): o verificador de powerstyle roda nos personagens sem levantar exceção."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck.base import GameCase  # noqa: E402


class GameLint(GameCase):
    def test_lint_runs_on_characters(self):
        self.require_game()
        import project as pj
        proj = pj.Project(self.root)
        known, common = proj.all_vars(), proj.common_moves()
        chars = [c for c in proj.characters if c.powerstyle_path][:20]
        self.assertTrue(chars, "nenhum personagem com powerstyle")
        for c in chars:
            with self.subTest(personagem=c.name):
                result = pj.lint(proj, proj.load(c.powerstyle_path), [], c, known, common)
                self.assertIsInstance(result, list)


if __name__ == "__main__":
    unittest.main()
