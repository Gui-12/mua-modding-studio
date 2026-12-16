"""Selo de maturidade: arquivo JSON válido, documentação em dia e selo só para o que é experimental."""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import maturidade  # noqa: E402


class Maturidade(unittest.TestCase):
    def test_json_valid(self):
        with open(os.path.join(HERE, "maturidade.json"), encoding="utf-8") as f:
            data = json.load(f)["itens"]
        self.assertTrue(data)
        for chave, item in data.items():
            with self.subTest(chave=chave):
                self.assertIn(item["estado"], maturidade.ESTADOS)
                self.assertRegex(item["data"], r"^\d{4}-\d{2}-\d{2}$")
                if item["estado"] == "experimental":
                    self.assertTrue(item.get("nota", "").strip(), "experimental precisa de nota")

    def test_unknown_key_is_experimental(self):
        self.assertEqual(maturidade.estado("modulo.que.nao.existe"), "experimental")

    def test_known_keys_from_the_plan(self):
        for k in ("galeria.mannequin", "galeria.mannequin_animado", "galeria.bolton_no_mannequin", "galeria.modelo_invisivel"):
            self.assertEqual(maturidade.estado(k), "testado_no_jogo", k)
        for k in ("simulador", "spawner.quantidade_pontos", "maptex.movimento", "musicas", "videos",
                  "audio.ajustar_som", "galeria.mapa_uv", "galeria.instalar_no_meu_jogo"):
            self.assertEqual(maturidade.estado(k), "experimental", k)

    def test_doc_up_to_date(self):
        with open(os.path.join(HERE, "docs", "MATURIDADE.md"), encoding="utf-8") as f:
            self.assertEqual(f.read().replace("\r\n", "\n"), maturidade.render_doc())

    def test_badge_none_when_tested(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as e:
            self.skipTest(f"sem Tk: {e}")
        self.addCleanup(root.destroy)
        import extras
        self.assertIsNone(extras.maturity_badge(root, "galeria.mannequin"))
        lab = extras.maturity_badge(root, "simulador")
        self.assertIsNotNone(lab)
        self.assertEqual(lab.cget("text"), "Experimental")


if __name__ == "__main__":
    unittest.main()
