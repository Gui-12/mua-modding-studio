"""Personagens padrão do jogo (50 Roster Hack): a lista, a conferência dos arquivos e a origem "Padrão" no Criador."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base  # noqa: E402


class Lista(unittest.TestCase):
    def test_bundled_list_has_the_fifty_without_placeholders(self):
        from creator import padrao
        nomes = padrao.names()
        self.assertEqual(len(padrao.lista()), 50)
        self.assertEqual(len(nomes), 50)
        self.assertNotIn("default", nomes)
        self.assertNotIn("team_character", nomes)
        self.assertIn("bishop", nomes)
        self.assertIn("spiderman", nomes)

    def test_every_entry_has_what_the_creator_needs(self):
        from creator import padrao
        for e in padrao.lista():
            a = dict(e["attrs"])
            self.assertTrue(a.get("name") and a.get("skin") and a.get("powerstyle"), a.get("name"))

    def test_folder_without_files_reports_every_character_missing(self):
        import project as pj
        from creator import padrao
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "data"))
            os.makedirs(os.path.join(d, "actors"))
            proj = pj.Project(d)
            ok, missing = padrao.characters(proj)
        self.assertEqual(ok, [])
        self.assertEqual(len(missing), 50)
        self.assertTrue(all(why.startswith("falta ") for _, why in missing))

    def test_folder_with_one_complete_character_offers_only_it(self):
        import project as pj
        from creator import padrao
        with tempfile.TemporaryDirectory() as d:
            for sub in ("actors", "data/talents", "data/powerstyles"):
                os.makedirs(os.path.join(d, *sub.split("/")))
            bishop = next(e for e in padrao.lista() if dict(e["attrs"])["name"] == "Bishop")
            a = dict(bishop["attrs"])
            skins = [a["skin"]] + [a["skin"][:-2] + v for k, v in a.items() if k.startswith("skin_") and not k.endswith("_name")]
            for s in skins:
                open(os.path.join(d, "actors", f"{s}.igb"), "wb").close()
            open(os.path.join(d, "data", "talents", "bishop.engb"), "wb").close()
            open(os.path.join(d, "data", "powerstyles", a["powerstyle"] + ".engb"), "wb").close()
            proj = pj.Project(d)
            ok, missing = padrao.characters(proj)
        self.assertEqual([c.name for c in ok], ["Bishop"])
        self.assertEqual(len(missing), 49)


class NoJogo(base.GameCase):
    def test_game_folder_check_never_loses_a_character(self):
        import project as pj
        from creator import padrao
        proj = pj.Project(base.GAME_ROOT)
        ok, missing = padrao.characters(proj)
        self.assertEqual(len(ok) + len(missing), 50)
        for c in ok:
            self.assertTrue(c.talents_path and c.powerstyle_path and c.skins, c.name)


CHILD = r"""
import json, os, sys
sys.path.insert(0, os.environ["MUA_HERE"])
import theme as th
import project as pj
from creator.__main__ import StandaloneHost
from creator.wizard import CreatorWindow
root = th.ctk.CTk(); th.setup(root); root.withdraw()
win = CreatorWindow(StandaloneHost(os.environ["MUA_GAME_ROOT"]), master=root)
win.update()
g = win.gallery
origens = sorted({win._origin_of(c) for c in g.chars})
g.origin.set("Padrão"); g._layout(force=True)
vis = g.visible()
print(json.dumps({"origens": origens, "padrao": len(vis), "nota": g.note.cget("text"), "pp_tem_bishop": any(
    c.name == "Bishop" for c in win.pp.all_chars) if hasattr(win.pp, "all_chars") else None,
    "total_chars": len(win.chars)}), flush=True)
os._exit(0)
"""


class NoCriador(base.GameCase):
    def test_creator_offers_the_default_origin_with_a_note(self):
        import json
        import subprocess
        env = dict(os.environ, MUA_HERE=HERE, MUA_GAME_ROOT=base.GAME_ROOT)
        r = subprocess.run([sys.executable, "-c", CHILD], cwd=HERE, env=env, capture_output=True, text=True, timeout=240)
        self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-1500:])
        d = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertIn("Padrão", d["origens"])
        self.assertEqual(d["padrao"], 50, "todos os 50 têm arquivos nesta pasta")
        self.assertIn("50 de 50", d["nota"])


if __name__ == "__main__":
    unittest.main()
