"""Editor de Imagem de verdade: presets nos diálogos, misturador de canais e Corresponder cor (não precisa do jogo)."""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def drive(tmp, shot=None):
    """Roda num processo só dela (a raiz do Tk e o tema não convivem com os das outras conferências)."""
    from unittest import mock

    import numpy as np
    from PIL import Image

    import theme as th
    from imagem import dialogs, ops, presets, ui
    ui.SETTINGS = os.path.join(tmp, "settings.json")
    presets.PATH = os.path.join(tmp, "presets.json")
    root = th.ctk.CTk()
    th.setup(root)
    root.withdraw()
    rng = np.random.default_rng(1)

    def img(base):
        a = np.clip(rng.normal(0, 18, (64, 64, 4)) + [*base, 0], 0, 255).astype(np.uint8)
        a[..., 3] = 255
        return a

    def pump(ms=250):
        v = th.tk.BooleanVar(root, False) if hasattr(th, "tk") else __import__("tkinter").BooleanVar(root, False)
        root.after(ms, lambda: v.set(True))
        root.wait_variable(v)

    blue, gold = img((60, 80, 150)), img((190, 150, 50))
    ed = ui.ImageEditor(root, image=Image.fromarray(gold), title="Referência")
    pump(400)
    ed.open_in_tab(image=Image.fromarray(blue), title="HUD")
    pump()

    def form():
        return next(w for w in ed.winfo_children() if isinstance(w, dialogs.Form))

    def use(f, name):
        f.preset_cb.current([n for n, _v in f.preset_items].index(name))
        f.preset_cb.event_generate("<<ComboboxSelected>>")
        pump()

    def save(f, name):
        with mock.patch.object(dialogs.simpledialog, "askstring", return_value=name), \
                mock.patch.object(dialogs.messagebox, "askyesno", return_value=True):
            f._preset_save()

    # misturador: preset pronto, prévia, salvar, cancelar sem mudar nada
    ed.adjust("mixer")
    pump()
    f = form()
    use(f, "Trocar vermelho e azul")
    np.testing.assert_array_equal(ed.active.img, blue[..., [2, 1, 0, 3]])
    assert str(f.preset_del.cget("state")) == "disabled"
    f.vars["rk"][0].set(10)
    f._changed()
    assert f._preset_name() is None, "mexer no controle tem de soltar o preset"
    save(f, "Meu tom")
    assert f._preset_name() == "Meu tom" and str(f.preset_del.cget("state")) == "normal"
    if shot:
        pump(400)
        shot(f, "mixer")
    f.cancel()
    pump()
    np.testing.assert_array_equal(ed.active.img, blue)

    # o preset salvo volta numa janela nova e aplica; excluir some com ele
    ed.adjust("mixer")
    pump()
    f = form()
    use(f, "Meu tom")
    assert f.values()["rk"] == 10 and f.values()["rb"] == 100
    with mock.patch.object(dialogs.messagebox, "askyesno", return_value=True):
        f._preset_delete()
    assert presets.user("mixer") == {}
    f.ok()
    pump()
    assert not np.array_equal(ed.active.img, blue)
    ed.undo()
    np.testing.assert_array_equal(ed.active.img, blue)

    # corresponder cor com a outra aba
    want = ops.color_stats(gold)["mean"]
    ed.match_color()
    pump()
    f = form()
    with mock.patch.object(dialogs.messagebox, "showinfo") as info:
        f._preset_save()
    assert info.called, "sem origem não dá para salvar"
    src = f.vars["src"][0]
    src.cb.current(next(i for i, (n, _f) in enumerate(src.items) if n == "Aba: Referência"))
    src.cb.event_generate("<<ComboboxSelected>>")
    pump()
    save(f, "Dourado")
    if shot:
        pump(400)
        shot(f, "match")
        shot(ed, "editor")
    f.ok()
    pump()
    np.testing.assert_allclose(ops.color_stats(ed.active.img)["mean"], want, atol=2.5)
    ed.undo()

    # só com o preset, dentro de uma seleção (sem usar a aba de referência)
    sel = np.zeros((64, 64), np.uint8)
    sel[:, :32] = 255
    ed.sel = sel
    ed.match_color()
    pump()
    f = form()
    use(f, "Dourado")
    f.ok()
    pump()
    np.testing.assert_array_equal(ed.active.img[:, 32:], blue[:, 32:])
    np.testing.assert_allclose(ops.color_stats(ed.active.img[:, :32])["mean"], want, atol=2.5)
    ed.undo()
    ed.sel = None

    # arquivo como origem
    p = os.path.join(tmp, "ref.png")
    Image.fromarray(gold).save(p)
    ed.match_color()
    pump()
    f = form()
    with mock.patch.object(ui.filedialog, "askopenfilename", return_value=p):
        f.vars["src"][0]._file()
    f.ok()
    pump()
    np.testing.assert_allclose(ops.color_stats(ed.active.img)["mean"], want, atol=2.5)

    # todos os ajustes, filtros e efeitos abrem com presets e guardam os valores sem perda
    for open_, keys in ((ed.adjust, list(ed.ADJ)), (ed.layer_effect, [k for k, _n in ed.EFFECTS])):
        for k in keys:
            open_(k)
            pump(120)
            f = form()
            vals = f.values()
            save(f, "teste")
            use(f, "Padrão")
            use(f, "teste")
            assert f.values() == vals, (k, vals, f.values())
            assert f._preset_name() == "teste", k
            f.cancel()
            pump(30)
    root.destroy()


class Imagem(unittest.TestCase):
    def test_presets_mixer_and_match_color(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run([sys.executable, "-m", "selfcheck.test_ui_imagem", "--drive", tmp], cwd=HERE,
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    if "--drive" in sys.argv:
        drive(sys.argv[-1])
    else:
        unittest.main()
