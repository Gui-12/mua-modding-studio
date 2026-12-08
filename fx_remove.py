"""Remover efeitos de golpes (FightMoves) de um poder, sem mexer em código.

Lista cada efeito dos moves e eventos do poder (power_fx.power_refs) e tira os marcados do powerstyle:
- gatilho 'effect': sai inteiro;
- gatilho 'effect_sound' (efeito + som): vira gatilho 'sound', o som continua;
- bloco 'special_fx' de um powerup: sai o bloco;
- efeito preso a outro gatilho (hiteffect de um golpe/projétil, chargeeffect...): sai só esse campo.
Os arquivos de efeito (effects/...) ficam na pasta; só deixam de ser usados por este poder.
Grava com transfer.apply_plan (backup do powerstyle). Não importa o app."""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox

import project as pj
import transfer
import power_fx
import theme as th
from xmlb import Node


class FxItem:
    """Um efeito usado por um move/evento: onde está e o que fazer para tirar."""

    def __init__(self, owner: str, node: Node, parent: Node | None, key: str, value: str, action: str):
        self.owner, self.node, self.parent, self.key, self.value, self.action = owner, node, parent, key, value, action

    def label(self) -> str:
        what = {"drop": "gatilho inteiro", "to_sound": "só o efeito (o som fica)", "drop_fx": "bloco special_fx",
                "attr": f"só o campo {self.key}"}[self.action]
        t = self.node.get("time")
        return f"{self.value}   [{self.node.get('name') or self.node.name}{', tempo ' + t if t else ''}]  - remove {what}"


def _items(root: Node, owner: str) -> list[FxItem]:
    out: list[FxItem] = []

    def walk(n: Node, parent: Node | None):
        for k, v in n.attrs:
            if k.lower() in pj.EFFECT_KEYS and v.strip() and not v.strip().startswith("%"):
                kind = (n.get("name") or "").lower() if n.name == "trigger" else ""
                if n.name == "trigger" and kind == "effect":
                    act = "drop"
                elif n.name == "trigger" and kind == "effect_sound":
                    act = "to_sound"
                elif n.name == "special_fx":
                    act = "drop_fx"
                else:
                    act = "attr"
                out.append(FxItem(owner, n, parent, k, v.strip(), act))
        for c in n.children:
            walk(c, n)
    walk(root, None)
    return out


class Session:
    """Cópia em memória do powerstyle do personagem, com os efeitos de um poder listados."""

    def __init__(self, char: pj.Character, talent: str):
        self.char = char
        self.refs = power_fx.power_refs(char, talent)
        self.root = char.proj.load(char.powerstyle_path).clone()
        moves = {m.lower() for m in self.refs.moves}
        events = {e.lower() for e in self.refs.events}
        self.groups: list[tuple[str, list[FxItem]]] = []
        for b in self.root.children:
            nm = (b.get("name") or "")
            if b.name == "FightMove" and nm.lower() in moves:
                its = _items(b, nm)
            elif b.name == "event" and nm.lower() in events:
                its = _items(b, "evento " + nm)
            else:
                continue
            if its:
                self.groups.append((its[0].owner, its))

    def plan(self, picked: list[FxItem]) -> transfer.Plan:
        plan = transfer.Plan()
        plan.proj = plan.sproj = self.char.proj
        notes = []
        for it in picked:
            if it.action in ("drop", "drop_fx") and it.parent is not None and it.node in it.parent.children:
                it.parent.children.remove(it.node)
            elif it.action == "to_sound":
                it.node.attrs[:] = [a for a in it.node.attrs if a[0].lower() not in pj.EFFECT_KEYS
                                    and a[0].lower() not in ("fxlevel",)]
                it.node.set("name", "sound")
            else:
                it.node.attrs[:] = [a for a in it.node.attrs if a[0] != it.key]
            notes.append(f"- {it.owner}: {it.value} ({it.label().split('- remove ')[-1]})")
        plan.changes.append(transfer.FileChange(self.char.powerstyle_path, self.root, notes))
        plan.info.append(f"REMOVER EFEITOS de {self.refs.display} ({self.char.display}): {len(picked)} efeito(s)")
        return plan


class FxRemoveDialog(tk.Toplevel):
    ON, OFF = "☑", "☐"

    def __init__(self, app, char: pj.Character, talent: str | None = None):
        super().__init__(app)
        self.app, self.char = app, char
        self.title(f"Remover efeitos de golpes: {char.display}")
        self.configure(bg=th.PANEL)
        from extras import fit
        fit(self, 980, 680)
        self.transient(app)
        th.dialog_header(self, f"Remover efeitos de golpes - {char.display}", "bolt", th.ACCENT)
        self.powers = power_fx.char_powers(char)
        top = ttk.Frame(self, padding=(14, 10, 14, 4))
        top.pack(fill="x")
        ttk.Label(top, text="Poder:").pack(side="left")
        self.cb = ttk.Combobox(top, state="readonly", width=50,
                               values=[f"{p.display}   ({p.talent})" for p in self.powers])
        self.cb.pack(side="left", padx=8)
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.load())
        th.Button(top, text="Nenhum", command=lambda: self.set_all(False)).pack(side="right")
        th.Button(top, text="Todos", command=lambda: self.set_all(True)).pack(side="right", padx=6)
        ttk.Label(self, style="Dim.TLabel", padding=(14, 0), wraplength=940, justify="left",
                  text="Marque os efeitos a tirar (clique na linha). O som de um 'efeito + som' continua; os arquivos de efeito "
                       "ficam na pasta. Nada é gravado até 'Remover marcados' (o powerstyle atual vai para os backups).").pack(anchor="w")
        tf = ttk.Frame(self, padding=(14, 6))
        tf.pack(fill="both", expand=True)
        self.tv = ttk.Treeview(tf, show="tree", selectmode="browse")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tv.yview)
        self.tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tv.pack(fill="both", expand=True)
        self.tv.bind("<Button-1>", self._click)
        th.tree_tooltips(self.tv)
        bot = ttk.Frame(self, padding=(14, 10))
        bot.pack(fill="x")
        self.summary = ttk.Label(bot, text="")
        self.summary.pack(side="left")
        th.Button(bot, text="Fechar", command=self.destroy).pack(side="right")
        self.go = th.Button(bot, text="Remover marcados", style="Accent.TButton", command=self.apply)
        self.go.pack(side="right", padx=8)
        self.items: dict[str, FxItem] = {}
        self.marked: set[str] = set()
        self.sess: Session | None = None
        i = next((k for k, p in enumerate(self.powers) if talent and p.talent.lower() == talent.lower()), 0)
        if self.powers:
            self.cb.current(i)
            self.load()
        else:
            self.summary.configure(text="Este personagem não tem poderes legíveis.")

    def load(self):
        k = self.cb.current()
        if k < 0:
            return
        try:
            self.sess = Session(self.char, self.powers[k].talent)
        except Exception as e:  # noqa: BLE001
            self.sess = None
            return messagebox.showerror("Remover efeitos", str(e), parent=self)
        self.marked.clear()
        self.fill()

    def fill(self):
        tv = self.tv
        tv.delete(*tv.get_children())
        self.items = {}
        if not self.sess or not self.sess.groups:
            tv.insert("", "end", text="(este poder não usa efeitos)")
        for gi, (owner, its) in enumerate(self.sess.groups if self.sess else []):
            n_on = sum(1 for j in range(len(its)) if f"{gi}:{j}" in self.marked)
            mark = self.ON if n_on == len(its) else self.OFF if not n_on else "◩"
            g = tv.insert("", "end", iid=f"g{gi}", text=f"{mark}  {owner}   ({len(its)} efeito(s))", open=True)
            for j, it in enumerate(its):
                iid = f"{gi}:{j}"
                self.items[iid] = it
                tv.insert(g, "end", iid=iid, text=f"{self.ON if iid in self.marked else self.OFF}  {it.label()}")
        n = len(self.marked)
        self.summary.configure(text=f"{n} efeito(s) marcado(s)")
        self.go.state(["!disabled"] if n else ["disabled"])

    def _click(self, e):
        iid = self.tv.identify_row(e.y)
        if not iid or self.tv.identify_element(e.x, e.y) in ("Treeitem.indicator", "indicator"):
            return
        if iid in self.items:
            self.marked ^= {iid}
        elif iid.startswith("g"):
            kids = set(self.tv.get_children(iid))
            self.marked = self.marked - kids if kids <= self.marked else self.marked | kids
        self.fill()
        return "break"

    def set_all(self, on: bool):
        self.marked = set(self.items) if on else set()
        self.fill()

    def apply(self):
        if not self.sess or not self.marked:
            return
        picked = [self.items[i] for i in sorted(self.marked, key=lambda s: tuple(int(x) for x in s.split(":")))]
        dirty = [t for t in getattr(self.app, "editors", lambda: [])()
                 if t.modified and os.path.normcase(t.path) == os.path.normcase(self.char.powerstyle_path)]
        if dirty:
            return messagebox.showwarning("Salve antes", "O powerstyle está aberto com alterações não salvas.", parent=self)
        if not messagebox.askyesno("Remover efeitos", f"Tirar {len(picked)} efeito(s) de {self.sess.refs.display}?\n\n"
                                   "O powerstyle atual vai para os backups.", parent=self):
            return
        plan = self.sess.plan(picked)
        try:
            written = transfer.apply_plan(self.char.proj, plan)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Remover efeitos", str(e), parent=self)
        for t in getattr(self.app, "editors", lambda: [])():
            if any(os.path.normcase(t.path) == os.path.normcase(p) for p in written):
                t.load()
        try:
            self.app.status(f"{len(picked)} efeito(s) tirado(s) de {self.sess.refs.display} ({self.char.display})")
        except Exception:
            pass
        self.load()


def open_dialog(app, char, talent: str | None = None):
    if char is None or not char.powerstyle_path:
        return messagebox.showinfo("Remover efeitos", "Escolha um personagem com powerstyle.", parent=app)
    return FxRemoveDialog(app, char, talent)
