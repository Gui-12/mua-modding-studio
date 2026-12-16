"""Primeiro uso: validar a pasta do jogo, achar o jogo, checar dependências e ler caminhos de ferramentas."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import primeiro_uso as pu  # noqa: E402
import toolpaths  # noqa: E402


def _game(parent, name="dc mod ç"):
    root = os.path.join(parent, name)
    os.makedirs(os.path.join(root, "data"))
    os.makedirs(os.path.join(root, "packages"))
    return root


class Validate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_validate_rejects_missing_data(self):
        empty = os.path.join(self.tmp.name, "vazia")
        os.makedirs(empty)
        msg = pu.validate_game_root(empty)
        self.assertIsInstance(msg, str)
        self.assertIn("data", msg)
        self.assertIsNotNone(pu.validate_game_root(os.path.join(self.tmp.name, "nao existe")))
        self.assertIsNotNone(pu.validate_game_root(""))

    def test_validate_accepts_spaces_and_accents(self):
        self.assertIsNone(pu.validate_game_root(_game(self.tmp.name)))

    def test_resolve_order(self):
        a = _game(self.tmp.name, "a b")
        b = _game(self.tmp.name, "ç c")
        app_dir = os.path.join(self.tmp.name, "sem", "jogo")
        os.makedirs(app_dir)
        self.assertEqual(pu.resolve_game_root(["app.py", a], {"game_root": b}, app_dir), a)  # argv vence
        self.assertEqual(pu.resolve_game_root(["app.py"], {"game_root": b}, app_dir), b)  # depois o salvo
        self.assertIsNone(pu.resolve_game_root(["app.py"], {"game_root": os.path.join(self.tmp.name, "sumiu")}, app_dir))
        inside = os.path.join(a, "tools", "MUAStudio")
        os.makedirs(inside)
        self.assertEqual(pu.resolve_game_root(["app.py"], {}, inside), a)  # por fim, subindo da pasta do app
        self.assertIsNone(pu.resolve_game_root(["app.py"], {}, app_dir))

    def test_corrupt_settings_does_not_crash(self):
        for conteudo in ("", "{", "[1, 2]", "null"):
            p = os.path.join(self.tmp.name, "settings.json")
            with open(p, "w", encoding="utf-8") as f:
                f.write(conteudo)
            with self.subTest(conteudo=conteudo):
                s = pu.read_settings(p)
                self.assertIsInstance(s, dict)
                self.assertIsNone(pu.resolve_game_root(["app.py"], s, self.tmp.name))
        self.assertEqual(pu.read_settings(os.path.join(self.tmp.name, "nao_existe.json")), {})


class Deps(unittest.TestCase):
    def test_check_dependencies_keys(self):
        d = pu.check_dependencies()
        self.assertEqual(set(d), {"python", "tkinter", "PIL", "numpy"})
        self.assertTrue(all(isinstance(v, bool) for v in d.values()))
        self.assertTrue(d["python"] and d["tkinter"])  # este teste já roda em Python com tkinter

    def test_install_uses_pip_user_for_pillow_and_numpy(self):
        with mock.patch("subprocess.run") as run:
            run.return_value = mock.Mock(returncode=0, stdout="ok", stderr="")
            ok, _msg = pu.install_pillow_numpy()
        self.assertTrue(ok)
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[:4], [sys.executable, "-m", "pip", "install"])
        self.assertIn("--user", cmd)
        self.assertIn("pillow", cmd)
        self.assertIn("numpy", cmd)


class ToolPaths(unittest.TestCase):
    def test_toolpaths_missing_returns_none(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MUA_INSIGHT", None)
            os.environ.pop("IG_ROOT", None)
            with mock.patch.object(toolpaths, "_read_json", return_value={}), \
                    mock.patch.object(toolpaths, "_DEFAULTS", {"insight": "Z:/nada/insight.exe", "jogo_base": "Z:/nada"}):
                self.assertIsNone(toolpaths.get("insight"))
                self.assertIsNone(toolpaths.get("jogo_base"))

    def test_toolpaths_configured_and_existing(self):
        clean = {k: v for k, v in os.environ.items() if k not in ("MUA_INSIGHT", "IG_ROOT")}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, clean, clear=True):
            exe = os.path.join(tmp, "insight.exe")
            open(exe, "w").close()
            with mock.patch.object(toolpaths, "_read_json", return_value={"insight": exe, "catalog_root": tmp}):
                self.assertEqual(toolpaths.get("insight"), exe)
                self.assertEqual(toolpaths.get("jogo_base"), tmp)
            with mock.patch.object(toolpaths, "_read_json", return_value={"insight": os.path.join(tmp, "sumiu.exe")}), \
                    mock.patch.object(toolpaths, "_DEFAULTS", {"insight": "Z:/nada/insight.exe", "jogo_base": "Z:/nada"}):
                self.assertIsNone(toolpaths.get("insight"))

    def test_unknown_name_is_none(self):
        self.assertIsNone(toolpaths.get("nao_existe"))


class Wizard(unittest.TestCase):
    def test_wizard_opens_and_cancels(self):
        try:
            import theme as th
            root = th.ctk.CTk()
            th.setup(root)
        except Exception as e:
            self.skipTest(f"sem Tk: {e}")
        root.withdraw()
        self.addCleanup(lambda: (root.destroy() if root.winfo_exists() else None))
        w = pu.SetupWizard(root)
        root.update()
        self.assertEqual(w.game_var.get(), "")
        w.cancel()
        self.assertIsNone(w.result)


if __name__ == "__main__":
    unittest.main()
