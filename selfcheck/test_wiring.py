"""Garante que os caminhos de GRAVAÇÃO dos módulos continuam deixando o erro em logs/ (crashlog.log_exception).

Cada entrada é (arquivo, função/método). Quem fechar mais um módulo acrescenta suas funções aqui."""
import ast
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

WRITE_PATHS = [
    ("galeria/ui.py", "_guard"),
    ("creator/wizard.py", "create"),
    ("creator/wizard.py", "_apply_powers"),
    ("creator/wizard.py", "_ed_apply"),
    ("spawner/ui.py", "apply"),
    ("spawner/ui.py", "_apply_plans"),
    ("spawner/ui.py", "scen_apply"),
    ("simulador/ui.py", "_obj_apply"),
    ("simulador/ui.py", "new_arena"),
    ("simulador/ui.py", "_disc_apply"),
    ("simulador/ui.py", "apply"),
    ("simulador/ui.py", "new_sim"),
    ("dialogos/ui.py", "save"),
    ("dialogos/ui.py", "fix_huds"),
    ("dialogos/ui.py", "import_wav"),
    ("dialogos/ui.py", "swap_hero"),
    ("dialogos/ui.py", "hero_version"),
    ("dialogos/ui.py", "new_conversation"),
]


def _function_source(path: str, name: str) -> str | None:
    with open(os.path.join(HERE, path), encoding="utf-8") as f:
        text = f.read()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return ast.get_source_segment(text, node)
    return None


class WriteErrorsAreLogged(unittest.TestCase):
    def test_write_paths_call_log_exception(self):
        for path, fn in WRITE_PATHS:
            with self.subTest(funcao=f"{path}::{fn}"):
                src = _function_source(path, fn)
                self.assertIsNotNone(src, "função não encontrada (renomeada?)")
                self.assertIn("crashlog.log_exception", src)


if __name__ == "__main__":
    unittest.main()
