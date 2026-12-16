"""A Ficha do app real: as abas Skins e HUDs e Animações mostram o visualizador embutido. Precisa do jogo."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base  # noqa: E402


class FichaTabs(unittest.TestCase):
    """Roda em outro processo: o App cria a própria raiz Tk e duas raízes no mesmo processo quebram os ícones do CTk."""

    def test_skins_and_anims_tabs_embed_the_viewer(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")
        import subprocess
        env = dict(os.environ, MUA_GAME_ROOT=base.GAME_ROOT, PYTHONPATH=HERE)
        r = subprocess.run([sys.executable, "-m", "selfcheck.test_ficha_tabs", "--child"], cwd=HERE, env=env,
                           capture_output=True, text=True, timeout=240)
        out = (r.stdout + r.stderr)[-1500:]
        self.assertEqual(r.returncode, 0, out)


def _child():
    if True:
        import app as appmod
        a = appmod.App(os.environ["MUA_GAME_ROOT"])
        a.withdraw()
        self = unittest.TestCase()
        try:
            from galeria import core
            char = None
            for ch in a.proj.characters:
                st = core.hero(core.book_for(ch).root(), ch.name)
                cs = core.costumes(st) if st is not None else []
                if cs and os.path.isfile(core.skin_path(a.proj, cs[0][1])):
                    char = ch
                    break
            self.assertIsNotNone(char)
            sheet = a.open_sheet(char)
            for key in ("skins", "anims"):
                sheet.nb.select(sheet.pages[key])
                for _ in range(6):
                    a.update()
                self.assertIn(key, sheet._previews, f"a aba {key} deveria ter o visualizador embutido")
                self.assertTrue(sheet._previews[key].winfo_ismapped())
            self.assertFalse(sheet._previews["skins"].view.playing)
            sheet.nb.select(sheet.pages["powers"])
            a.update()
            self.assertFalse(sheet._previews["anims"].view.playing, "ao sair da aba, a animação para")
        finally:
            for after in a.tk.call("after", "info"):
                try:
                    a.after_cancel(after)
                except Exception:  # noqa: BLE001
                    pass
            a.destroy()


if __name__ == "__main__":
    if "--child" in sys.argv:
        _child()
    else:
        unittest.main()
