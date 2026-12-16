"""Arquivos de idioma (lang/*.json): placeholders {} e quebras de linha batem com o texto original."""
import glob
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import check_lang  # noqa: E402


class LangFiles(unittest.TestCase):
    def test_all_language_files_valid(self):
        files = glob.glob(os.path.join(HERE, "lang", "*.json"))
        self.assertTrue(files, "nenhum arquivo em lang/")
        for f in files:
            if os.path.basename(f).startswith("_"):
                continue
            with open(f, encoding="utf-8") as fh:
                data = json.load(fh)
            self.assertEqual(check_lang.problems(data.get("strings", {})), [], os.path.basename(f))


if __name__ == "__main__":
    unittest.main()
