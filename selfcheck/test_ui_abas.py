"""Abas e painel lateral: módulo vira aba, vai para o lado, para janela e volta; lista fixa; ajuste fino pendente."""
import json
import os
import subprocess
import sys
import unittest

from . import base

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CODE = r'''
import os, sys, json, traceback, tkinter as tk
sys.path.insert(0, os.environ["MUA_HERE"])
import theme as th
mem = dict(th.read_settings()); mem.pop("dock", None); mem.pop("list_pinned", None); mem.pop("list_hidden", None)
th.read_settings = lambda: mem
th.set_setting = lambda k, v: mem.__setitem__(k, v)
import app as appmod, docking
from tkinter import messagebox
errs, out = [], {}
tk.Tk.report_callback_exception = lambda self, t, e, tb: errs.append("".join(traceback.format_exception(t, e, tb))[-600:])
a = appmod.App(os.environ["MUA_GAME_ROOT"], settings=False)
def pump(n=12):
    for _ in range(n):
        a.update(); a.after(15)
a.geometry("1500x850+0+0"); pump(40)
def tabs(nb): return [str(t) for t in nb.tabs()]
def panes(): return [str(p) for p in a._main_pw.panes()]
a.lugares(); pump(30)
pg = a.dock.pages[0]; w = pg.widget
out["aba"] = str(w) in tabs(a.tabs) and w.winfo_viewable() == 1
a.lugares(); pump()
out["nao_duplica"] = len(a.dock.pages) == 1
out["lista_fixa"] = str(a._left_pane) in panes()
c = next(c for c in a.proj.characters if c.powerstyle_path and len(c.powers()) > 2)
a.open_file(c.powerstyle_path); pump()
ed = a.current()
a.move_tab(w, docking.SIDE); a.tabs.select(ed); pump(20)
out["lado"] = str(w) in tabs(a.side) and w.winfo_viewable() == 1 and a.current() is ed and str(a.side) in panes()
out["lembra_lado"] = mem["dock"].get("lugares") == "side"
a.move_tab(w, docking.WINDOW); pump(20)
out["janela"] = str(w) not in tabs(a.side) + tabs(a.tabs) and w.winfo_viewable() == 1 and int(w.wm_frame(), 16) != int(a.wm_frame(), 16)
out["app_vivo"] = a.winfo_exists() == 1
a.dock_all(); pump(20)
out["volta_meio"] = str(w) in tabs(a.tabs) and w.winfo_viewable() == 1
a.set_list_pinned(False); pump()
out["lista_solta"] = str(a._left_pane) not in panes()
a.set_area("chars"); pump()
out["elenco_mostra"] = str(a._left_pane) in panes()
a.set_list_pinned(True); pump()
a.tabs.select(ed); pump(15); meio = a.tabs.winfo_width()
a.pick_area("chars"); pump(15)
out["recolhe"] = str(a._left_pane) not in panes() and a.tabs.winfo_width() > meio + 150 and mem["list_hidden"] is True
a.tabs.select(ed); pump(10)
out["continua_recolhida"] = str(a._left_pane) not in panes()
a.pick_area("chars"); pump(15)
out["mostra_de_novo"] = str(a._left_pane) in panes() and abs(a.tabs.winfo_width() - meio) < 60 and mem["list_hidden"] is False
a.toggle_list(); pump(4); a.toggle_list(); pump(10)
out["atalho"] = str(a._left_pane) in panes()
def propria(x): return x.winfo_viewable() == 1 and x in a.floats and str(x) not in tabs(a.tabs) and int(x.wm_frame(), 16) != int(a.wm_frame(), 16)
a.tabs.select(ed); pump(); a.detach_current(); pump(25)
out["arquivo_janela"] = propria(ed)
class Foco: widget = ed.text
a.floats._focus(Foco); out["salvar_age_na_janela"] = a.current() is ed and a.main_editor() is not ed
ed.text.insert("1.0", " "); pump()
out["titulo_marca"] = tk.Wm.wm_title(ed).startswith("●")
out["nao_reabre"] = a.open_file(c.powerstyle_path) is ed and len(a.editors()) == 1
ed.text.edit_undo(); pump()
a.move_tab(ed, docking.CENTER); pump(20)
out["arquivo_volta"] = str(ed) in tabs(a.tabs) and ed.text.winfo_viewable() == 1 and ed.text.get("1.0", "end").strip() != "" and a.current() is ed
f = a.open_sheet_window(c); pump(30)
out["ficha_janela"] = propria(f) and f.ptv.winfo_viewable() == 1
a.dock_all(); pump(20)
out["ficha_volta"] = str(f) in tabs(a.tabs) and f.ptv.winfo_viewable() == 1
a.move_tab(f, docking.WINDOW); pump(20)
out["ficha_fecha"] = a._close_widget(f) is True and not f.winfo_exists() and not list(a.floats)
a.floats.front = None; a.tabs.select(ed); pump()
class E: pass
a._drag_tab = {"w": w, "y": 0}; e = E(); e.y = 200; a._main_pw.winfo_pointerx = lambda: a._main_pw.winfo_rootx() + a._main_pw.winfo_width() - 5
a.winfo_pointerx = lambda: a.winfo_rootx() + a.winfo_width() - 5; a.winfo_pointery = lambda: a.winfo_rooty() + 200
a._tab_drag(e); pump(4); a._tab_drop(e); pump(15)
out["arrastar"] = str(w) in tabs(a.side)
a.winfo_pointery = lambda: a.winfo_rooty() + a.winfo_height() + 40
a._drag_tab = {"w": ed, "y": 0}; a._tab_drag(e); pump(4); a._tab_drop(e); pump(20)
out["arrastar_para_fora"] = ed in a.floats
a.move_tab(ed, docking.CENTER); pump(15)
def clica_x(nb, t):
    """Clique de verdade no x da aba (o fechamento fica na fila do after_idle)."""
    i = tabs(nb).index(str(t))
    x, y = next((x, y) for y in range(4, 40, 3) for x in range(0, nb.winfo_width(), 3)
                if "tabclose" in str(nb.identify(x, y)) and nb.index(f"@{x},{y}") == i)
    nb.event_generate("<ButtonPress-1>", x=x, y=y)
clica_x(a.side, w); clica_x(a.side, w); pump(15)   # dois cliques antes de a aba sumir
out["fecha"] = not a.dock.pages and not w.winfo_exists()
out["fecha_de_novo"] = a._close_widget(w) is True
a.open_file(c.powerstyle_path); ed.text.insert("1.0", " "); pump()
perguntas, real_ask = [], th.ask_unsaved
def pergunta(*x, **k):
    perguntas.append(1)
    if len(perguntas) == 1:
        clica_x(a.tabs, ed); pump(4)   # clica no x outra vez com a pergunta aberta
    return "discard"
th.ask_unsaved = pergunta
clica_x(a.tabs, ed); pump(15)
th.ask_unsaved = real_ask
out["pergunta_uma_vez"] = len(perguntas) == 1 and not ed.winfo_exists()
a.open_file(c.powerstyle_path); pump(); ed = a.current()
s = a.open_sheet(c); pump(20)
tn = s.rows[1][0]
s.open_fine(tn); pump(20)
out["fino_na_ficha"] = s.insp_tab == "fine" and s.sel_talent == tn and not [x for x in a.winfo_children() if isinstance(x, tk.Toplevel) and x.winfo_viewable()]
def find(x, cls):
    r = [x] if type(x).__name__ == cls else []
    for k in x.winfo_children(): r += find(k, cls)
    return r
row = find(s.insp, "ScaleRow")[0]; row.slider.set(150); row._moved(150); pump(4)
out["pendente"] = len(s.pending_fine()) == 1
s.ptv.selection_set(s.rows[0][0]); pump(); s.open_fine(tn); pump()
out["pendente_volta"] = "150%" in [r.pct.cget("text") for r in find(s.insp, "ScaleRow")]
from creator import powers as P
got = []
P._apply_to_power = lambda ch, t, slot: got.append((ch.name, t, dict(slot.var_scale))) or []
messagebox.showinfo = lambda *x, **k: None
find(s.insp, "FinePanel")[0].apply(); pump()
out["aplica"] = len(got) == 1 and got[0][:2] == (c.name, tn) and list(got[0][2].values()) == [1.5]
ask = []
messagebox.askyesno = lambda *x, **k: ask.append(1) or len(ask) > 1
out["fechar_pergunta"] = a._close_widget(s) is False and s.winfo_exists() == 1
out["fechar_descarta"] = a._close_widget(s) is True
out["estrutura"] = (a.tabs.select(ed), pump(), str(a._outline_page) in tabs(a.side))[2]
print("@@" + json.dumps({"out": out, "errs": errs}))
sys.stdout.flush(); os._exit(0)
'''


# abrir um módulo como aba não pode derrubar o programa (queda dentro do Tk: não há exceção, o processo some)
CODE_ABRIR = CODE[:CODE.index("a.lugares(); pump(30)")] + r'''
import time
def espera(s):
    fim = time.perf_counter() + s
    while time.perf_counter() < fim: a.update(); time.sleep(.002)
for nome in ("audio_editor", "anim_mixer", "audio_editor", "character_creator", "audio_editor"):
    print("abrindo", nome, flush=True)
    getattr(a, nome)(); espera(1.2)
    out[nome] = len(a.dock.pages) == 1 and a.dock.pages[0].widget.winfo_viewable() == 1
    a._close_widget(a.dock.pages[0].widget); espera(.2)
print("@@" + json.dumps({"out": out, "errs": errs}))
sys.stdout.flush(); os._exit(0)
'''


class Abas(base.GameTestCase if hasattr(base, "GameTestCase") else unittest.TestCase):
    def test_abrir_modulo_nao_derruba_o_programa(self):
        self._roda(CODE_ABRIR)

    def test_abas_lado_janela_e_ajuste_fino(self):
        self._roda(CODE)

    def _roda(self, code):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")
        env = dict(os.environ, MUA_HERE=HERE, MUA_GAME_ROOT=base.GAME_ROOT, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env, cwd=HERE, timeout=240)
        line = next((x for x in p.stdout.splitlines() if x.startswith("@@")), None)
        self.assertIsNotNone(line, f"saiu com {p.returncode}: {p.stdout[-200:]} {p.stderr[-1500:]}")
        r = json.loads(line[2:])
        self.assertEqual(r["errs"], [])
        self.assertEqual([k for k, v in r["out"].items() if not v], [])
