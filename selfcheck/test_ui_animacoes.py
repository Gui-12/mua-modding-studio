"""Janela Animações: Mixer, Visualizador e Editor em abas; a animação escolhida acompanha a troca de aba.
Precisa do jogo. Só grava numa cópia temporária de um conjunto."""
import os
import shutil
import sys
import tempfile
import time
import tkinter as tk
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from selfcheck import base  # noqa: E402


class Animacoes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not base.GAME_ROOT:
            raise unittest.SkipTest("sem a pasta do jogo")
        import extras
        import theme
        from selfcheck.hosts import make_host
        try:
            cls.root = tk.Tk()
        except tk.TclError:
            raise unittest.SkipTest("sem tela")
        cls.addClassCleanup(cls.root.destroy)
        p = mock.patch.object(theme, "set_setting")   # não grava tamanho de janela nas preferências do usuário
        p.start()
        cls.addClassCleanup(p.stop)
        theme.setup(cls.root)
        make_host(cls.root)
        cls.extras = extras
        cs = [c for c in cls.root.proj.characters if cls.root.anim_tools.char_sets(c)]
        cls.a, cls.b = next(c for c in cs if c.name.lower() == "sinestro"), next(c for c in cs if c.name.lower() != "sinestro")

    def setUp(self):
        self.d = self.extras.AnimMixer(self.root, self.a, self.b)
        self.addCleanup(lambda: self.d.winfo_exists() and self.d.destroy())
        self.pump()

    def pump(self, n=6):
        for _ in range(n):
            self.root.update()

    def pick(self, key, i):
        tv = self.d.side[key]["list"].tv
        tv.selection_set(tv.get_children()[i])
        self.pump()
        return self.d.side[key]["names"][i]

    def test_preview_plays_in_tab_and_list_changes_animation(self):
        d = self.d
        self.assertIs(d.tabs.cur, d.pages["mixer"])   # abre no Mixer
        n0 = self.pick("A", 0)
        d.preview("A")
        self.pump()
        v = d.viewer
        self.assertEqual(v.view.cur.name, n0)
        self.assertTrue(v.view.playing)
        i = len(v.names) - 1
        v.tv.selection_set(str(i))
        self.pump()
        self.assertEqual(v.view.cur.name, v.names[i])
        self.assertTrue(v.view.playing)
        self.assertEqual([w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel)], [d])
        # outro personagem na própria aba
        v.char_cb.current(d.char_pos(self.b))
        v._pick_char()
        self.pump()
        self.assertEqual(v.paths[0], d.best_set(self.b)[0])
        self.assertIs(v.body, d.chars[d.char_pos(self.b)])
        # sair da aba para; voltar retoma
        d.tabs.select(d.pages["mixer"])
        self.assertFalse(v.view.playing)
        d.tabs.select(d.pages["view"])
        self.assertTrue(v.view.playing)

    def test_editor_follows_choice_and_protects_unsaved_edit(self):
        d = self.d
        n = self.pick("A", 1)
        d.edit("A")
        self.pump()
        ed = d.editor
        self.assertEqual((ed.cur_name(), ed.touched), (n, False))
        self.assertIsNotNone(ed.baked)
        ed.speed.set("2")
        ed._changed()
        d.tabs.select(d.pages["mixer"])
        self.pick("A", 2)
        d.tabs.select(d.pages["edit"])   # só trocar de aba não descarta a edição
        self.assertEqual((ed.cur_name(), ed.speed.get()), (n, "2"))
        with mock.patch("galeria.animedit_ui.messagebox.askyesno", return_value=False) as ask:
            d.close()
            self.assertTrue(d.winfo_exists())
            self.assertEqual(ask.call_count, 1)
        n2 = self.pick("A", 2)
        with mock.patch("galeria.animedit_ui.messagebox.askyesno", return_value=True):
            d.edit("A")
        self.assertEqual((ed.cur_name(), ed.speed.get(), ed.touched), (n2, "1", False))

    def test_loaded_set_is_source_only_and_reaches_every_tab(self):
        d = self.d
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        ext = shutil.copy(d.best_set(self.b)[0], os.path.join(tmp, "de_fora.igb"))
        with mock.patch.object(self.extras.filedialog, "askopenfilenames", return_value=(ext,)):
            d._go("view")
            d.viewer.load_external()
        self.pump()
        v = d.viewer
        self.assertEqual(v.paths, [ext])
        self.assertIs(v.body, d.chars[d.char_pos(self.a)])
        self.assertIn("de_fora.igb", v.set_cb.get())
        d.edit_current()
        ed = d.editor
        self.assertEqual(ed.set_path, ext)
        self.assertTrue(ed._is_imported())
        self.assertEqual(ed.target_path, d.best_set(self.a)[0])

    def test_character_set_and_body_go_along_in_every_direction(self):
        d = self.d
        c = next(x for x in d.chars if x.proj is d.app.proj and len(d.sets_of(x)) > 0 and x not in (self.a, self.b)
                 and not set(d.sets_of(x)) & set(d.sets_of(self.a) + d.sets_of(self.b)))

        def choose(cb, i):
            cb.current(i)
            cb.event_generate("<<ComboboxSelected>>")
            self.pump()
        # Mixer -> Visualizador: só trocar o personagem já basta, mesmo depois de uma animação escolhida
        self.pick("A", 0)
        d._go("view")
        self.pump()
        d._go("mixer")
        choose(d.side["A"]["char"], d.char_pos(c))
        d._go("view")
        self.pump()
        v = d.viewer
        self.assertEqual((v.paths[0], v.owner, v.body), (d._set("A"), c, c))
        # Visualizador -> Editor e Mixer: conjunto de um, corpo e traje de outro
        choose(v.body_cb, d.char_pos(self.a))
        skins = len(v.costumes)
        choose(v.skin_cb, skins - 1)
        choose(v.char_cb, d.char_pos(self.b))
        skin, name, path = v.cur_skin(), v.cur_name(), v.paths[0]
        self.assertIs(v.body, self.a if self.a in d.chars else d.chars[d.char_pos(self.a)])
        d._go("edit")
        self.pump()
        ed = d.editor
        self.assertEqual((ed.set_path, ed.cur_name(), ed.cur_skin()), (path, name, skin))
        self.assertEqual((d.char_pos(ed.owner), d.char_pos(ed.body)), (d.char_pos(self.b), d.char_pos(self.a)))
        self.assertIsNot(ed._own_skel(), ed.skel)     # grava com o esqueleto do dono do conjunto
        d._go("mixer")
        self.pump()
        k = d._lado
        self.assertEqual((d._set(k), d.picked(k)), (path, [name]))
        # Editor -> as outras
        d._go("edit")
        choose(ed.anim_cb, len(ed.names) - 1)
        name = ed.cur_name()
        d._go("view")
        self.pump()
        self.assertEqual((v.paths[0], v.cur_name(), v.cur_skin()), (path, name, skin))
        d._go("mixer")
        self.pump()
        self.assertEqual(d.picked(k), [name])

    def test_hidden_preview_does_not_draw(self):
        """Escondida, a prévia não gasta processador; de volta, continua tocando, sempre na mesma imagem da tela."""
        self.pick("A", 0)
        self.d.preview("A")
        self.pump()
        v = self.d.viewer.view
        v.gpu.set(False)
        v.redraw(fast=True)
        foto, item, n = v._photo, v.canvas.find_all(), []
        real = v.frame
        v.frame = lambda w, h: (n.append(1), real(w, h))[1]

        def wait(ok, s=5.0):
            end = time.perf_counter() + s
            while time.perf_counter() < end and not ok():
                self.root.update()
                time.sleep(.005)
        wait(lambda: len(n) >= 3)
        self.assertGreaterEqual(len(n), 3)
        self.assertIs(v._photo, foto)
        self.assertEqual(v.canvas.find_all(), item)
        self.d.withdraw()
        self.pump()
        n.clear()
        wait(lambda: False, 1.0)
        self.assertEqual((n, v.playing), ([], True))
        self.d.deiconify()
        wait(lambda: len(n) >= 2)
        self.assertGreaterEqual(len(n), 2)
        v.set_model(None, "vazio")              # sem modelo: sai a imagem, entra o aviso
        self.assertIsNone(v._photo)
        self.assertEqual([v.canvas.type(i) for i in v.canvas.find_all()], ["text"])

    def test_a_and_b_never_replace_each_other(self):
        d = self.d
        d.destroy()
        self.d = d = self.extras.AnimMixer(self.root, self.a)            # aberto só com o A
        self.addCleanup(lambda: d.winfo_exists() and d.destroy())
        a, b = d.best_set(self.a)[0], d.best_set(self.b)[0]
        self.pick("A", 1)
        d.preview("A")
        self.pump()
        v, na = d.viewer, d.foco["name"]
        self.assertEqual(str(v.send_btn.cget("state")), "disabled")       # ainda não há B
        v.char_cb.current(d.char_pos(self.b))
        v._pick_char()
        self.pump()
        self.assertEqual((d._set("A"), d._set("B"), d._lado), (a, b, "B"))
        v.play(v.names[-1])
        self.pump()
        nb = v.cur_name()
        # um clique troca de lado e cada um lembra a sua animação
        d.view_side("A")
        self.pump()
        self.assertEqual((v.paths, v.cur_name(), v.owner), ([a], na, d._char("A")))
        d.view_side("B")
        self.pump()
        self.assertEqual((v.paths, v.cur_name()), ([b], nb))
        # um conjunto do computador também entra no B; o A continua, em qualquer aba
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        ext = shutil.copy(b, os.path.join(tmp, "de_fora.igb"))
        d.view_side("A")
        with mock.patch.object(self.extras.filedialog, "askopenfilenames", return_value=(ext,)):
            v.load_external()
        for t in ("edit", "mixer", "view"):
            d._go(t)
            self.pump()
            self.assertEqual((d._set("A"), d._set("B")), (a, ext), t)

    def test_send_from_the_viewer_to_the_other_side(self):
        d = self.d
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        pa, pb = (shutil.copy(d.best_set(c)[0], os.path.join(tmp, n)) for c, n in ((self.a, "a.igb"), (self.b, "b.igb")))
        antes = d.tools.names(pb)
        with mock.patch.object(d.tools, "char_sets", side_effect=lambda c: [pa] if d._same(c, self.a) else [pb]):
            d.char_changed("A")
            d.char_changed("B")
            n = next(x for x in d.side["A"]["names"] if x not in antes)
            self.pick("A", d.side["A"]["names"].index(n))
            d.preview("A")
            self.pump()
            with mock.patch.object(self.extras.messagebox, "askyesno", return_value=True), \
                    mock.patch.object(self.extras.messagebox, "showerror") as err:
                d.viewer.send()
            self.assertEqual(err.call_args_list, [])
            self.pump()
            self.assertEqual(set(d.tools.names(pb)), set(antes) | {n})
            self.assertIn(n, d.side["B"]["names"])
            self.assertIn(n, d.viewer.info.cget("text"))
            self.assertEqual((d._lado, d.viewer.cur_name()), ("A", n))    # quem está na tela não muda
            d.view_side("B")
            self.assertIn(n, d.viewer.names)

    def test_saving_refreshes_the_other_tabs(self):
        d = self.d
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        p = shutil.copy(d.best_set(self.a)[0], os.path.join(tmp, "copia.igb"))
        with mock.patch.object(d.tools, "char_sets", return_value=[p]):
            d.char_changed("A")
            self.pick("A", 0)
            d.preview("A")
            d.edit_current()
            ed = d.editor
            self.assertEqual(ed.target_path, p)
            ed.new_name.set("power_test_x")
            with mock.patch("galeria.animedit_ui.messagebox.askyesno", return_value=True), \
                    mock.patch("galeria.animedit_ui.messagebox.showerror") as err:
                ed.save()
            self.assertEqual(err.call_args_list, [])
            self.pump()
            self.assertIn("power_test_x", d.side["A"]["names"])
            d._go("view")
            self.pump()
            self.assertIn("power_test_x", d.viewer.names)
            self.assertEqual(d.viewer.view.cur.name, "power_test_x")


if __name__ == "__main__":
    unittest.main()
