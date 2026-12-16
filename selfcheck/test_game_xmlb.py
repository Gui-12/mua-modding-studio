"""No seu jogo (somente leitura): XMLB real descompila e compila sem perder nada."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import xmlb  # noqa: E402
from selfcheck.base import GameCase  # noqa: E402


class GameXmlb(GameCase):
    def test_binary_roundtrip_on_game_files(self):
        self.require_game()
        files = self.sample(self.files_under("data", (".xmlb", ".engb")), 200)
        self.assertTrue(files, "nenhum .xmlb/.engb em data/")
        checked = identical = 0
        for rel in files:
            data = self.read(rel)
            if not xmlb.is_xmlb(data):
                continue
            root = xmlb.read_binary(data)
            again = xmlb.write_binary(root)
            with self.subTest(arquivo=rel):
                self.assertEqual(xmlb.format_text(xmlb.read_binary(again)), xmlb.format_text(root))
            checked += 1
            identical += again == data
        self.assertGreater(checked, 0)
        print(f"  (info) xmlb: {checked} arquivos conferidos, {identical} reproduzem os bytes idênticos")


if __name__ == "__main__":
    unittest.main()
