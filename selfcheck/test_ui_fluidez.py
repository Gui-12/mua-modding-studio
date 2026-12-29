"""Fluidez: a tela monta só o que aparece, uma vez só, e a digitação não repinta o arquivo inteiro."""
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
c = next(c for c in a.proj.characters if c.powerstyle_path and len(c.powers()) > 4)
s = a.open_sheet(c); pump(30)
out["abas_sob_demanda"] = "files" in s._todo and not s.pages["files"].winfo_children()
s.nb.select(s.pages["files"]); pump()
out["aba_montada"] = "files" not in s._todo and bool(s.pages["files"].winfo_children())
s.nb.select(s.pages["powers"]); pump()
n = []
real = s._inspect
s._inspect = lambda row: (n.append(row and row[0]), real(row))[1]
for r in s.rows[1:5]:
    s.ptv.selection_set(r[0]); a.update()
pump()
out["seta_presa"] = n[-1:] == [s.rows[4][0]] and len(n) <= 4 and a.sel_ctx.talent == s.rows[4][0]
acts = s._insp_acts
s.ptv.selection_set(s.rows[0][0]); pump()
out["acoes_reaproveitadas"] = s._insp_acts is acts and acts.winfo_ismapped() == 1
s.name_entry.insert("end", " X"); feito = len(n)
a.show_welcome(); pump(); a.open_sheet(c); pump()
out["volta_sem_remontar"] = len(n) == feito and s.name_entry.get().endswith(" X")
s._sig = None; a.open_sheet(c); pump()
out["arquivo_mudou_remonta"] = len(n) > feito and not s.name_entry.get().endswith(" X")
a.proj._vars = a.proj._common = None
ed = a.open_file(c.powerstyle_path)
out["abre_antes_da_verificacao"] = not a.proj.refs_ready()
for _ in range(400):
    pump(5)
    if a.proj.refs_ready() and not a._warm: break
import project as pj, xmlb
root, er = xmlb.parse_text(ed.get_text())
out["avisos_completos"] = ed.problems == pj.lint(a.proj, root, er, ed.char, a.proj.all_vars(), a.proj.common_moves())
ops = []
t = ed.text; raw = t.tk
class Tk:
    def __getattr__(self, k): return getattr(raw, k)
    def call(self, *x):
        if len(x) > 3 and x[1] == "tag" and x[2] in ("add", "remove") and x[3] in ("block", "key", "var", "num", "path", "punct", "comment"):
            ops.append(len(x))
        return raw.call(*x)
t.insert("3.end", "\n   teste = 12 ;"); t.tk = Tk(); ed.refresh(); t.tk = raw
out["digitar_pinta_so_a_linha"] = 0 < sum(ops) < 40 and t.tag_ranges("num") and "num" in t.tag_names("4.11")
t.edit_modified(False)
import desenho
b = th.ToolButton(a, "Testar", None, lambda: None); b.place(x=5, y=5); pump()
b2 = th.ToolButton(a, "Testar", None, lambda: None); b2.place(x=5, y=60); pump()
out["fundo_repartido"] = b._canvas._mua["img"] is not None and b._canvas._mua["img"] is b2._canvas._mua["img"]
antes = b._canvas._mua["key"]; b._paint(b._h); pump()
out["hover_muda"] = b._canvas._mua["key"] != antes
out = {k: bool(v) for k, v in out.items()}
print("@@" + json.dumps({"out": out, "errs": errs}))
sys.stdout.flush(); os._exit(0)
'''


class Fluidez(base.GameTestCase if hasattr(base, "GameTestCase") else unittest.TestCase):
    def test_monta_so_o_que_aparece(self):
        if not base.GAME_ROOT:
            self.skipTest("sem a pasta do jogo")
        env = dict(os.environ, MUA_HERE=HERE, MUA_GAME_ROOT=base.GAME_ROOT, PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, "-c", CODE], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env, cwd=HERE, timeout=240)
        line = next((x for x in p.stdout.splitlines() if x.startswith("@@")), None)
        self.assertIsNotNone(line, p.stderr[-1500:])
        r = json.loads(line[2:])
        self.assertEqual(r["errs"], [])
        self.assertEqual([k for k, v in r["out"].items() if not v], [])
