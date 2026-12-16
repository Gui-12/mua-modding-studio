"""Base do selfcheck: cópia temporária, leitura só-leitura e detecção de alteração na pasta do jogo."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base  # noqa: E402


def _make_game(parent: str, name: str = "dc mod ç") -> str:
    root = os.path.join(parent, name)
    for sub in ("data", "packages", "sounds", "actors"):
        os.makedirs(os.path.join(root, sub))
    with open(os.path.join(root, "data", "herostat.xmlb"), "wb") as f:
        f.write(b"abc")
    return root


class BaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = _make_game(self.tmp.name)

    def test_snapshot_detects_change(self):
        a = base.snapshot(self.root)
        self.assertEqual(a, base.snapshot(self.root))
        with open(os.path.join(self.root, "data", "herostat.xmlb"), "ab") as f:
            f.write(b"def")
        self.assertNotEqual(a, base.snapshot(self.root))

    def test_paths_with_spaces_and_accents(self):
        case = base.GameCase("run")
        case.root = self.root
        self.assertEqual(case.read("data/herostat.xmlb"), b"abc")
        copy = case.tmp_copy(["data/herostat.xmlb"])
        self.addCleanup(case.cleanup_copies)
        self.assertTrue(os.path.isfile(os.path.join(copy, "data", "herostat.xmlb")))

    def test_sample_is_deterministic_and_bounded(self):
        paths = [f"p{i}" for i in range(1000)]
        a = base.GameCase.sample(paths, 10)
        self.assertEqual(a, base.GameCase.sample(paths, 10))
        self.assertLessEqual(len(a), 10)
        self.assertEqual(base.GameCase.sample(paths[:3], 10), paths[:3])

    def test_require_game_skips_without_root(self):
        case = base.GameCase("run")
        case.root = None
        with self.assertRaises(unittest.SkipTest):
            case.require_game()


if __name__ == "__main__":
    unittest.main()
