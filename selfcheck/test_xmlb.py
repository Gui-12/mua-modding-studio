"""XMLB: leitura/escrita binária e texto, com dados gerados na hora (não precisa do jogo)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import xmlb  # noqa: E402


def _sample() -> xmlb.Node:
    leaf = xmlb.Node("trigger", [["name", "hit"], ["time", "0.5"]])
    mid = xmlb.Node("FightMove", [["name", "power1"], ["animenum", "ea_power1"]], [leaf, leaf.clone()])
    return xmlb.Node("PowerStyle", [["name", "ps_x"], ["texto", "olá ção"]], [mid, xmlb.Node("vazio")])


class XmlbSynthetic(unittest.TestCase):
    def test_binary_roundtrip_synthetic(self):
        n = _sample()
        back = xmlb.read_binary(xmlb.write_binary(n))
        self.assertEqual(xmlb.format_text(back), xmlb.format_text(n))

    def test_text_roundtrip_synthetic(self):
        n = _sample()
        back, errors = xmlb.parse_text(xmlb.format_text(n))
        self.assertEqual(errors, [])
        self.assertTrue(back.same_as(n))


if __name__ == "__main__":
    unittest.main()
