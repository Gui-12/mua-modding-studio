"""Edição de triggers (eventos) de um FightMove direto pela linha do tempo do Move tester.

  set_time(node, step, t)          muda o 'time' do trigger para o instante t (segundos na sequência)
  add_trigger(move, attrs)         põe um trigger novo no golpe (depois do último trigger)
  remove_trigger(move, node)       tira o trigger do golpe
  EventDialog(parent, lib, step, t, node=None).result -> [[chave, valor], ...] ou None

O 'time' do jogo é uma fração 0..1 da duração do golpe (negativo = no começo).
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

import theme as th
import extras

from xmlb import Node

from . import moves

# campos mais usados, para o botão "+ campo"
COMMON_KEYS = ("effect", "sound", "bolt", "life", "damage", "damagetype", "attacktype", "maxrange", "arc", "radius",
               "knockback", "type", "model", "fxlevel", "tag", "loop_type", "remove_on_node_end", "powerusage")


def fmt_time(frac: float) -> str:
    s = f"{frac:.3f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def frac_of(step, t: float) -> float:
    if step is None or step.duration <= 0:
        return 0.0
    return min(max((t - step.start) / step.duration, 0.0), 1.0)


def set_time(node: Node, step, t: float) -> str:
    v = fmt_time(frac_of(step, t))
    node.set("time", v)
    return v


def _sorted_attrs(attrs) -> list[list[str]]:
    """Como nos arquivos do jogo: atributos em ordem alfabética."""
    return sorted(([str(k), str(v)] for k, v in attrs), key=lambda a: a[0].lower())


def add_trigger(move: Node, attrs) -> Node:
    node = Node("trigger", _sorted_attrs(attrs))
    idx = None
    for i, c in enumerate(move.children):
        if c.name == "trigger":
            idx = i + 1
    if idx is None:  # sem trigger: antes do primeiro chain
        idx = next((i for i, c in enumerate(move.children) if c.name == "chain"), len(move.children))
    move.children.insert(idx, node)
    return node


def paste_trigger(move: Node, node: Node) -> Node:
    """Insere uma CÓPIA do bloco inteiro (com damagemod, affecter, special_fx... de dentro) depois do último trigger."""
    new = node.clone()
    idx = None
    for i, c in enumerate(move.children):
        if c.name == "trigger":
            idx = i + 1
    if idx is None:
        idx = next((i for i, c in enumerate(move.children) if c.name == "chain"), len(move.children))
    move.children.insert(idx, new)
    return new


def ps_events_used(ps: Node, node: Node) -> list[Node]:
    """Blocos 'event' do PowerStyle que o trigger chama pelo nome (ex.: trigger name = katana_on)."""
    named = {(e.get("name") or "").lower(): e for e in ps.children if e.name == "event" and e.get("name")}
    out, seen = [], set()
    for n in node.walk():
        k = (n.get("name") or "").lower()
        if k in named and k not in seen:
            seen.add(k)
            out.append(named[k])
    return out


def remove_trigger(move: Node, node: Node) -> bool:
    for i, c in enumerate(move.children):
        if c is node:
            del move.children[i]
            return True
    return False


def parse_lines(text: str) -> list[list[str]]:
    out = []
    for ln in text.splitlines():
        ln = ln.strip().rstrip(";").strip()
        if not ln or ln.startswith("#"):
            continue
        k, sep, v = ln.partition("=")
        if not sep:
            continue
        k, v = k.strip(), v.strip()
        if k:
            out.append([k, v])
    return out


def char_refs(lib: moves.MoveLib, ch) -> dict[str, list[tuple[str, str, bool]]]:
    """Efeitos e models ligados ao personagem, para escolher no editor de evento.
    {"effect": [(valor, origem, existe)], "model": [...]}; valor no formato que o trigger usa
    (effect = char/x/y, model = models/x/y), sem extensão."""
    import os
    import re
    from project import EFFECT_KEYS, MODEL_KEYS, norm
    proj = lib.proj
    out = {"effect": {}, "model": {}}

    def add(kind, v, src):
        v = (v or "").strip().replace("\\", "/")
        v = re.sub(r"\.(xmlb|engb|igb)$", "", v, flags=re.I)
        if kind == "effect" and v.lower().startswith("effects/"):
            v = v[8:]
        if not v or (kind == "model" and v.lower().startswith(("hud/", "hud_head", "ui/"))):
            return
        k = norm(v)
        if k in out[kind]:
            if src not in out[kind][k][1]:
                out[kind][k] = (out[kind][k][0], out[kind][k][1] + ", " + src)
            return
        out[kind][k] = (v, src)
    # o que o golpes já usam (inclui edições ainda não gravadas) e as entidades
    roots = [("golpes", lib.ps)]
    for ep in (getattr(ch, "entity_paths", None) or []):
        try:
            roots.append(("entidades", proj.load(ep)))
        except Exception:  # noqa: BLE001
            pass
    folders = set()
    for src, root in roots:
        for n in root.walk():
            for k, v in n.attrs:
                kl = k.lower()
                if kl in EFFECT_KEYS:
                    add("effect", v, "usado")
                    parts = norm(v).split("/")
                    if len(parts) >= 3 and parts[0] == "char":
                        folders.add(parts[1])
                elif kl in MODEL_KEYS:
                    add("model", v, "usado")
    for kind in ("effect", "model"):
        try:
            for v in ch.package_entries(kind):
                add(kind, v, "pacote")
        except Exception:  # noqa: BLE001
            pass
    if ch is not None:
        folders.add(ch.name.lower())
    for f in sorted(folders):  # tudo o que existe nas pastas de efeito do personagem
        d = os.path.join(proj.root, "effects", "char", f)
        if os.path.isdir(d):
            for fn in os.listdir(d):
                if fn.lower().endswith((".xmlb", ".engb")):
                    add("effect", f"char/{f}/{os.path.splitext(fn)[0]}", "pasta")
    res = {}
    for kind, d in out.items():
        rows = []
        for v, src in d.values():
            ok = (proj.effect_path(v) if kind == "effect" else proj.resolve(v, (".igb",))) is not None
            rows.append((v, src, ok))
        res[kind] = sorted(rows, key=lambda r: r[0].lower())
    return res


def find_entity(proj, ch, name: str, filename: str = "") -> tuple[str, int] | None:
    """(arquivo, índice do bloco) da entidade: o 'filename' do trigger primeiro, depois os arquivos do
    personagem, depois todo data/entities."""
    import os
    if not name:
        return None
    paths = []
    if filename:
        p = proj.resolve("data/entities/" + filename.strip())
        if p:
            paths.append(p)
    paths += [p for p in (getattr(ch, "entity_paths", None) or []) if p not in paths]
    folder = os.path.join(proj.root, "data", "entities")
    if os.path.isdir(folder):
        seen_base = {os.path.splitext(os.path.normcase(p))[0] for p in paths}
        for f in sorted(os.listdir(folder)):
            if f.lower().endswith((".xmlb", ".engb")):
                base = os.path.splitext(os.path.normcase(os.path.join(folder, f)))[0]
                if base not in seen_base:
                    seen_base.add(base)
                    p = proj.resolve("data/entities/" + os.path.splitext(f)[0])
                    if p:
                        paths.append(p)
    for p in paths:
        try:
            root = proj.load(p)
        except Exception:  # noqa: BLE001
            continue
        for i, n in enumerate(root.children):
            if (n.get("name") or "").lower() == name.lower():
                return p, i
    return None


class _RefsPanel:
    """Painel lateral com os efeitos e models do personagem (EventDialog e CodeDialog)."""
    code_mode = False

    # ---- referências do personagem (efeitos e models) -----------------------------------
    def _build_refs(self, w):
        side = tk.Frame(w, bg=th.PANEL, highlightthickness=1, highlightbackground=th.LINE)
        side.pack(side="right", fill="y", padx=(0, 12), pady=10)
        tk.Label(side, text="REFERÊNCIAS DO PERSONAGEM", bg=th.PANEL, fg=th.DIM, font=th.UI_SB,
                 anchor="w").pack(fill="x", padx=10, pady=(8, 2))
        self.ref_kind = tk.StringVar(value="effect")
        kr = tk.Frame(side, bg=th.PANEL)
        kr.pack(fill="x", padx=10)
        n_e, n_m = len(self.refs.get("effect", [])), len(self.refs.get("model", []))
        th.Radio(kr, text=f"Efeitos ({n_e})", variable=self.ref_kind, value="effect",
                 command=self._fill_refs).pack(side="left")
        th.Radio(kr, text=f"Models ({n_m})", variable=self.ref_kind, value="model",
                 command=self._fill_refs).pack(side="left", padx=8)
        self.ref_q = tk.StringVar()
        q = ttk.Entry(side, textvariable=self.ref_q)
        q.pack(fill="x", padx=10, pady=6)
        th.tooltip(q, "Filtrar pelo nome")
        self.ref_q.trace_add("write", lambda *a: self._fill_refs())
        box = tk.Frame(side, bg=th.PANEL)
        box.pack(fill="both", expand=True, padx=10)
        self.ref_tree = ttk.Treeview(box, columns=("src",), show="tree headings", selectmode="browse", height=14)
        self.ref_tree.heading("#0", text="Caminho")
        self.ref_tree.heading("src", text="Origem")
        self.ref_tree.column("#0", width=th.px(210))
        self.ref_tree.column("src", width=th.px(70), stretch=False)
        self.ref_tree.tag_configure("miss", foreground=th.WARN_SOFT)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.ref_tree.yview)
        self.ref_tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.ref_tree.pack(side="left", fill="both", expand=True)
        th.tree_tooltips(self.ref_tree)
        self.ref_tree.bind("<Double-Button-1>", lambda e: self._use_ref())
        bar = tk.Frame(side, bg=th.PANEL)
        bar.pack(fill="x", padx=10, pady=8)
        b = th.Button(bar, text="Usar aqui", command=self._use_ref)
        b.pack(side="left")
        th.tooltip(b, "Põe o caminho no campo do evento. Se o cursor estiver numa linha de efeito/model "
                      "(effect, hiteffect, model...), troca o valor dessa linha; senão cria 'effect =' / 'model ='. "
                      "Duplo clique faz o mesmo.")
        tk.Label(side, text="Origem: usado = já aparece nos golpes/entidades; pacote = carregado pelo pacote; "
                            "pasta = arquivo em effects/char. Em laranja: arquivo não encontrado.",
                 bg=th.PANEL, fg=th.DIM, font=th.UI_XS, wraplength=th.px(290), justify="left",
                 anchor="w").pack(fill="x", padx=10, pady=(0, 8))
        self._fill_refs()

    def _fill_refs(self):
        t = self.ref_tree
        t.delete(*t.get_children())
        q = self.ref_q.get().strip().lower()
        for v, src, ok in self.refs.get(self.ref_kind.get(), []):
            if q and q not in v.lower():
                continue
            t.insert("", "end", text=v, values=(src,), tags=() if ok else ("miss",))

    def _use_ref(self):
        from project import EFFECT_KEYS, MODEL_KEYS
        sel = self.ref_tree.selection()
        if not sel:
            return
        v = self.ref_tree.item(sel[0], "text")
        kind = self.ref_kind.get()
        keys = EFFECT_KEYS if kind == "effect" else MODEL_KEYS
        key_of = lambda ln: ln.partition("=")[0].strip().lower() if "=" in ln else ""
        if self.code_mode:  # texto de bloco: 'chave = valor ;' com recuo
            ln = int(self.txt.index("insert").split(".")[0])
            cur = self.txt.get(f"{ln}.0", f"{ln}.end")
            ind = cur[:len(cur) - len(cur.lstrip())]
            if key_of(cur) in keys:
                new = f"{ind}{cur.partition('=')[0].strip()} = {v} ;"
                self.txt.delete(f"{ln}.0", f"{ln}.end")
            else:
                new = f"{ind or '   '}{kind} = {v} ;"
                self.txt.insert(f"{ln}.0", "\n")
            self.txt.insert(f"{ln}.0", new)
            i = ln - 1
        else:
            lines = self.txt.get("1.0", "end").rstrip("\n").split("\n") if self.txt.get("1.0", "end").strip() else []
            cur = int(self.txt.index("insert").split(".")[0]) - 1
            if 0 <= cur < len(lines) and key_of(lines[cur]) in keys:
                i = cur
            else:
                i = next((j for j, ln in enumerate(lines) if key_of(ln) == kind), None)
            if i is None:
                lines.append(f"{kind} = {v}")
                i = len(lines) - 1
            else:
                lines[i] = f"{lines[i].partition('=')[0].strip()} = {v}"
            self.txt.delete("1.0", "end")
            self.txt.insert("1.0", "\n".join(lines))
        self.txt.mark_set("insert", f"{i + 1}.end")
        self.txt.tag_remove("sel", "1.0", "end")
        self.txt.tag_add("sel", f"{i + 1}.0", f"{i + 1}.end")
        self.txt.see(f"{i + 1}.0")
        self.txt.focus_set()


def _modal(dlg, parent):
    """Sem on_done: janela modal (espera fechar, como antes). Com on_done: não trava a tela de quem abriu
    (o testador de golpes põe o editor numa aba) e o resultado vai para on_done ao aplicar."""
    if getattr(dlg, "on_done", None) is None:
        dlg.win.grab_set()
        parent.wait_window(dlg.win)


def _finish(dlg):
    dlg.win.destroy()
    cb = getattr(dlg, "on_done", None)
    if cb is not None:
        cb(dlg.result)


class EventDialog(_RefsPanel):
    """Criar/editar um trigger: evento (name), tempo e campos próprios (que ganham do modelo)."""

    def __init__(self, parent, lib: moves.MoveLib, step, t: float, node: Node | None = None, refs: dict | None = None,
                 on_done=None):
        self.lib, self.step, self.node = lib, step, node
        self.on_done = on_done
        self.refs = refs or {}
        self.result = None
        self.win = w = tk.Toplevel(parent)
        w.title("Editar evento" if node is not None else "Novo evento")
        w.configure(bg=th.PANEL)
        extras.fit(w, 940 if refs else 620, 560, key="galeria:evento2" if refs else "galeria:evento")
        w.transient(parent)
        try:
            th.dark_titlebar(w)
        except Exception:  # noqa: BLE001
            pass
        pad = dict(padx=12)
        if self.refs:
            self._build_refs(w)
        head = f"Golpe: {step.name}   ({step.start:.2f}s – {step.start + step.duration:.2f}s)"
        tk.Label(w, text=head, bg=th.PANEL, fg=th.STRONG, font=th.UI_SB, anchor="w").pack(fill="x", pady=(10, 4), **pad)
        # tempo
        row = tk.Frame(w, bg=th.PANEL)
        row.pack(fill="x", pady=4, **pad)
        tk.Label(row, text="time (0 = começo, 1 = fim do golpe):", bg=th.PANEL, fg=th.FG, font=th.UI_S).pack(side="left")
        f0 = frac_of(step, t)
        if node is not None:
            f0 = min(max(moves._num(node.get("time"), 0.0), 0.0), 1.0)
        self.time = tk.StringVar(value=fmt_time(f0))
        sp = ttk.Spinbox(row, from_=0, to=1, increment=0.01, textvariable=self.time, width=8)
        sp.pack(side="left", padx=8)
        self.secs = tk.Label(row, text="", bg=th.PANEL, fg=th.DIM, font=th.UI_S)
        self.secs.pack(side="left")
        self.time.trace_add("write", lambda *a: self._show_secs())
        # evento (name)
        row = tk.Frame(w, bg=th.PANEL)
        row.pack(fill="x", pady=4, **pad)
        tk.Label(row, text="Evento (name):", bg=th.PANEL, fg=th.FG, font=th.UI_S).pack(side="left")
        self.name = ttk.Combobox(row, values=lib.template_names(), width=40)
        self.name.pack(side="left", padx=8, fill="x", expand=True)
        self.name.bind("<<ComboboxSelected>>", lambda e: self._show_inherit())
        self.name.bind("<KeyRelease>", lambda e: self._show_inherit())
        self.inh = tk.Label(w, text="", bg=th.PANEL, fg=th.DIM, font=th.UI_XS, anchor="w", justify="left", wraplength=th.px(580))
        self.inh.pack(fill="x", **pad)
        # campos próprios
        row = tk.Frame(w, bg=th.PANEL)
        row.pack(fill="x", pady=(10, 2), **pad)
        tk.Label(row, text="Campos deste trigger (um por linha: chave = valor; ganham do modelo):",
                 bg=th.PANEL, fg=th.FG, font=th.UI_S).pack(side="left")
        self.add_key = ttk.Combobox(row, values=COMMON_KEYS, width=16, state="readonly")
        self.add_key.set("+ campo")
        self.add_key.pack(side="right")
        self.add_key.bind("<<ComboboxSelected>>", lambda e: self._insert_key())
        self.txt = tk.Text(w, height=10, bg=th.BG, fg=th.FG, insertbackground=th.FG, font=th.MONO_S, borderwidth=0,
                           highlightthickness=1, highlightbackground=th.LINE, wrap="none")
        self.txt.pack(fill="both", expand=True, pady=4, **pad)
        # botões
        bar = tk.Frame(w, bg=th.PANEL)
        bar.pack(fill="x", pady=(4, 12), **pad)
        th.Button(bar, text="Cancelar", command=w.destroy).pack(side="right")
        th.Button(bar, text="OK", style="Accent.TButton", command=self._ok).pack(side="right", padx=8)
        if node is not None:
            self.name.set(node.get("name", ""))
            extra = [f"{k} = {v}" for k, v in node.attrs if k.lower() not in ("name", "time")]
            self.txt.insert("1.0", "\n".join(extra))
        self._show_secs()
        self._show_inherit()
        w.bind("<Return>", lambda e: None if e.widget is self.txt else self._ok())
        w.bind("<Escape>", lambda e: w.destroy())
        self.name.focus_set()
        _modal(self, parent)

    def _frac(self) -> float | None:
        try:
            return float(self.time.get().replace(",", "."))
        except ValueError:
            return None

    def _show_secs(self):
        f = self._frac()
        if f is None:
            self.secs.configure(text="(número de 0 a 1)")
            return
        f = min(max(f, 0.0), 1.0)
        st = self.step
        self.secs.configure(text=f"= {st.start + f * st.duration:.2f}s na sequência ({f * st.duration:.2f}s no golpe)")

    def _show_inherit(self):
        nm = self.name.get().strip().lower()
        tpl = self.lib.templates.get(nm)
        if not nm:
            self.inh.configure(text="Escolha um evento da lista (shared_event_templates / powerstyle) ou só preencha os campos.")
            return
        if tpl is None:
            self.inh.configure(text="Nome sem modelo: o trigger vale só pelos campos abaixo.")
            return
        a = self.lib.resolve(Node("trigger", [["name", self.name.get().strip()]]))
        a.pop("name", None)
        kind = self.lib.classify(a)
        bits = ", ".join(f"{k}={v}" for k, v in a.items() if k not in ("time",))
        self.inh.configure(text=f"Herda ({kind}): {bits}"[:600])

    def _insert_key(self):
        k = self.add_key.get()
        self.add_key.set("+ campo")
        cur = self.txt.get("1.0", "end").rstrip("\n")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", (cur + "\n" if cur else "") + f"{k} = ")
        self.txt.focus_set()
        self.txt.mark_set("insert", "end-1c")

    def _ok(self):
        f = self._frac()
        if f is None:
            self.time.set("0")
            return
        attrs = [["name", self.name.get().strip()]] if self.name.get().strip() else []
        attrs.append(["time", fmt_time(min(max(f, 0.0), 1.0))])
        attrs += [a for a in parse_lines(self.txt.get("1.0", "end")) if a[0].lower() not in ("name", "time")]
        if len(attrs) < 2:  # só o time
            self.inh.configure(text="Dê um nome de evento ou algum campo.", fg=th.WARN_SOFT)
            return
        self.result = _sorted_attrs(attrs)
        _finish(self)


class AnimDialog:
    """Trocar a animação de um golpe (animenum do FightMove) e a velocidade (playspeed).

    O jogo só entende os nomes ea_... da tabela data/shared_anims; a lista mostra cada um com a animação que ele toca
    e marca as que existem nos conjuntos de animação do personagem (as outras ficam paradas no jogo)."""

    def __init__(self, parent, lib: moves.MoveLib, step, anims: dict, labels: dict | None = None, on_done=None):
        self.result = None
        self.on_done = on_done
        labels = labels or {}
        cur = (step.move.get("animenum") or "").lower()
        rows = []
        for en, an in sorted(lib.enums.items()):
            ok = an in anims
            dur = f"{anims[an].duration:.2f}s" if ok else "não está nos conjuntos"
            lab = labels.get(an, "")
            rows.append((not ok, en, an, f"{en:30s} {an:26s} {dur}" + (f"   · {lab}" if lab else "")))
        rows.sort()
        self.rows = rows
        self.win = w = tk.Toplevel(parent)
        w.title("Trocar animação do golpe")
        w.configure(bg=th.PANEL)
        extras.fit(w, 760, 600, key="galeria:animgolpe")
        w.transient(parent)
        try:
            th.dark_titlebar(w)
        except Exception:  # noqa: BLE001
            pass
        tk.Label(w, text=f"Golpe: {step.name}    animação atual: {cur or '-'} ({step.anim})", bg=th.PANEL, fg=th.STRONG,
                 font=th.UI_SB, anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        row = tk.Frame(w, bg=th.PANEL)
        row.pack(fill="x", padx=12, pady=4)
        tk.Label(row, text="Procurar:", bg=th.PANEL, fg=th.FG, font=th.UI_S).pack(side="left")
        self.q = tk.StringVar()
        e = ttk.Entry(row, textvariable=self.q)
        e.pack(side="left", fill="x", expand=True, padx=8)
        self.only = tk.BooleanVar(value=True)
        th.Check(row, text="Só as do personagem", variable=self.only, command=self._fill).pack(side="left")
        self.q.trace_add("write", lambda *a: self._fill())
        self.lb = tk.Listbox(w, bg=th.BG, fg=th.FG, selectbackground=th.SEL, font=th.MONO_S, borderwidth=0,
                             highlightthickness=0, exportselection=False)
        self.lb.pack(fill="both", expand=True, padx=12, pady=4)
        self.lb.bind("<Double-1>", lambda ev: self._ok())
        row = tk.Frame(w, bg=th.PANEL)
        row.pack(fill="x", padx=12, pady=4)
        tk.Label(row, text="Velocidade (playspeed):", bg=th.PANEL, fg=th.FG, font=th.UI_S).pack(side="left")
        self.speed = tk.StringVar(value=step.move.get("playspeed") or "1")
        ttk.Spinbox(row, from_=0.1, to=5, increment=0.1, textvariable=self.speed, width=6).pack(side="left", padx=8)
        bar = tk.Frame(w, bg=th.PANEL)
        bar.pack(fill="x", padx=12, pady=(4, 12))
        th.Button(bar, text="Cancelar", command=w.destroy).pack(side="right")
        th.Button(bar, text="OK", style="Accent.TButton", command=self._ok).pack(side="right", padx=8)
        self.cur = cur
        self._fill()
        w.bind("<Return>", lambda ev: self._ok())
        w.bind("<Escape>", lambda ev: w.destroy())
        e.focus_set()
        _modal(self, parent)

    def _fill(self):
        q = self.q.get().strip().lower()
        self.shown = [r for r in self.rows if (not self.only.get() or not r[0]) and (not q or q in r[3].lower())]
        self.lb.delete(0, "end")
        for r in self.shown:
            self.lb.insert("end", r[3])
            if r[0]:
                self.lb.itemconfigure("end", foreground=th.DIM)
        k = next((i for i, r in enumerate(self.shown) if r[1] == self.cur), None)
        if k is not None:
            self.lb.selection_set(k)
            self.lb.see(k)

    def _ok(self):
        sel = self.lb.curselection()
        en = self.shown[sel[0]][1] if sel else self.cur
        try:
            sp = float(self.speed.get().replace(",", "."))
        except ValueError:
            sp = 1.0
        self.result = (en, fmt_time(max(sp, 0.05)) if abs(sp - 1.0) > 1e-6 else None)
        _finish(self)


# blocos prontos, tirados dos triggers mais comuns dos powerstyles do jogo.
# {fx} = pasta de efeitos do personagem (char/xxx), {snd} = pasta de sons (char/xxx_m), {id} = id dos %valores,
# {t} = time escolhido
SNIPPETS = (
    ("Efeito na mão", [[["name", "effect"], ["effect", "{fx}/p1_power"], ["bolt", "Bip01 R Hand"], ["time", "{t}"]]]),
    ("Efeito no lugar do herói", [[["name", "effect"], ["effect", "{fx}/p1_power"], ["time", "{t}"]]]),
    ("Efeito + som juntos", [[["name", "effect_sound"], ["effect", "{fx}/p1_power"], ["sound", "{snd}/p1_power"],
                              ["time", "{t}"]]]),
    ("Som", [[["name", "sound"], ["sound", "{snd}/p1_power"], ["time", "{t}"]]]),
    ("Som em loop (começa aqui, para ao sair)", [
        [["name", "sound"], ["sound", "{snd}/p1_loop"], ["loop_type", "start"], ["loop_timeout", "3"], ["time", "{t}"]],
        [["name", "sound"], ["sound", "{snd}/p1_loop"], ["loop_type", "stop"], ["critical", "on_exit"], ["time", "-1"]]]),
    ("Rastro (trail) no osso", [[["name", "trail"], ["bolt", "fx01"], ["life", "0.3"], ["time", "{t}"]]]),
    ("Gasto de energia", [[["name", "powerusage"], ["powerusage", "%{id}_p1_pwr"], ["time", "0"]]]),
    ("Acerto (punch) com dano", [[["name", "punch"], ["damage", "3 4"], ["knockback", "190"], ["time", "{t}"]]]),
    ("Dano em volta (radial)", [[["name", "radial"], ["damage", "%{id}_p1_dmg"], ["knockback", "245"],
                                 ["maxrange", "350"], ["time", "{t}"]]]),
    ("Deslizar para frente", [[["name", "slide"], ["movement", "80"], ["time", "{t}"]]]),
    ("Arma na mão (bolton) + tirar ao sair", [
        [["name", "bolton"], ["bolt", "Bip01 R Hand"], ["boltslot", "ebolton_weapon"], ["model", "models/weapons/MODELO"],
         ["replacecurrent", "true"], ["time", "{t}"]],
        [["name", "bolton"], ["boltslot", "ebolton_weapon"], ["removebolton", "true"], ["critical", "on_exit"],
         ["time", "-1"]]]),
    ("Projétil (entidade)", [[["name", "projectile"], ["filename", "ents_{id}"], ["entity", "NOME_DA_ENTIDADE"],
                              ["offset", "0 0 0"], ["time", "{t}"]]]),
    ("Parar o golpe (stop)", [[["name", "stop"], ["time", "{t}"]]]),
)


def char_folders(text: str) -> dict:
    """Adivinha as pastas do personagem pelos caminhos que já estão no código."""
    import re
    fx = re.search(r"\beffect\s*=\s*(char/[A-Za-z0-9_]+)/", text)
    snd = re.search(r"\bsound\s*=\s*(char/[A-Za-z0-9_]+)/", text)
    pw = re.search(r"%([A-Za-z0-9]+)_p\d+_", text)
    cid = pw.group(1) if pw else (fx.group(1).split("/")[1] if fx else "seuheroi")
    return {"fx": fx.group(1) if fx else f"char/{cid}", "snd": snd.group(1) if snd else f"char/{cid}_m", "id": cid}


def snippet_lines(label: str, t: float, ctx: dict) -> list[str]:
    out = []
    for attrs in dict(SNIPPETS).get(label, []):
        out.append("trigger {")
        out += [f"   {k} = {v.format(t=fmt_time(t), **ctx)} ;" for k, v in attrs]
        out.append("}")
    return out


def node_code(node: Node) -> str:
    """Texto do bloco (mesmo formato dos arquivos .xmlb em texto), sem o 'XMLB ' da raiz."""
    from xmlb import format_text
    txt = format_text(node)
    return txt[5:] if txt.startswith("XMLB ") else txt


def parse_code(text: str):
    """Texto -> (Node, erros). Aceita com ou sem o 'XMLB ' na primeira linha."""
    from xmlb import parse_text
    body = text.strip()
    if body and not body.startswith("XMLB "):
        body = "XMLB " + body
    root, errs = parse_text(body + "\n")
    return root, errs


class CodeDialog(_RefsPanel):
    """Editar o código de um bloco (o FightMove inteiro, com os triggers e chains dentro) como texto.
    Valida antes de aceitar; result = Node novo ou None."""

    code_mode = True

    def __init__(self, parent, lib: moves.MoveLib, node: Node, title: str, insert_at: float | None = None,
                 refs: dict | None = None, hint: str | None = None, triggers: bool = True, key: str = "galeria:codigo",
                 on_done=None):
        self.lib, self.node = lib, node
        self.on_done = on_done
        self.refs = refs or {}
        self.result = None
        self.insert_at = insert_at
        self.win = w = tk.Toplevel(parent)
        w.title(title)
        w.configure(bg=th.PANEL)
        extras.fit(w, 1080 if self.refs else 760, 720, key=key + ("+refs" if self.refs else ""))
        w.transient(parent)
        try:
            th.dark_titlebar(w)
        except Exception:  # noqa: BLE001
            pass
        pad = dict(padx=12)
        if self.refs:
            self._build_refs(w)
        tk.Label(w, text=title, bg=th.PANEL, fg=th.STRONG, font=th.UI_SB, anchor="w").pack(fill="x", pady=(10, 2), **pad)
        tk.Label(w, text=hint or "Edite à vontade: campos (chave = valor ;) e blocos (nome { ... }). Para um evento novo, "
                 "escolha o modelo em 'Inserir trigger' (entra onde está o cursor). Nada vai para o arquivo até "
                 "'Salvar powerstyle'; Desfazer volta.", bg=th.PANEL, fg=th.DIM, font=th.UI_XS, anchor="w",
                 justify="left", wraplength=th.px(720)).pack(fill="x", **pad)
        row = tk.Frame(w, bg=th.PANEL)
        if triggers:
            row.pack(fill="x", pady=(8, 2), **pad)
        tk.Label(row, text="Inserir trigger:", bg=th.PANEL, fg=th.FG, font=th.UI_S).pack(side="left")
        self.tpl = ttk.Combobox(row, values=["(em branco)"] + lib.template_names(), width=34)
        self.tpl.pack(side="left", padx=8)
        self.tpl.bind("<<ComboboxSelected>>", lambda e: self._insert_trigger())
        tk.Label(row, text="Exemplo:", bg=th.PANEL, fg=th.FG, font=th.UI_S).pack(side="left", padx=(10, 0))
        self.snip = ttk.Combobox(row, values=[lb for lb, _ in SNIPPETS], width=30, state="readonly")
        self.snip.set("escolha um bloco...")
        self.snip.pack(side="left", padx=8)
        self.snip.bind("<<ComboboxSelected>>", lambda e: self._insert_snippet())
        tk.Label(row, text="time:", bg=th.PANEL, fg=th.FG, font=th.UI_S).pack(side="left", padx=(10, 0))
        self.time = tk.StringVar(value=fmt_time(insert_at if insert_at is not None else 0.5))
        ttk.Spinbox(row, from_=0, to=1, increment=0.05, textvariable=self.time, width=6).pack(side="left", padx=6)
        box = tk.Frame(w, bg=th.PANEL)
        box.pack(fill="both", expand=True, pady=4, **pad)
        self.txt = tk.Text(box, bg=th.BG, fg=th.FG, insertbackground=th.FG, font=th.MONO_S, borderwidth=0,
                           highlightthickness=1, highlightbackground=th.LINE, wrap="none", undo=True)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.txt.yview)
        self.txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.txt.pack(side="left", fill="both", expand=True)
        self.txt.tag_configure("err", background=th.mix(th.BG, th.WARN_SOFT, .35))
        self.txt.insert("1.0", node_code(node))
        self.msg = tk.Label(w, text="", bg=th.PANEL, fg=th.WARN_SOFT, font=th.UI_XS, anchor="w", justify="left",
                            wraplength=th.px(720))
        self.msg.pack(fill="x", **pad)
        bar = tk.Frame(w, bg=th.PANEL)
        bar.pack(fill="x", pady=(4, 12), **pad)
        th.Button(bar, text="Cancelar", command=w.destroy).pack(side="right")
        th.Button(bar, text="Aplicar", style="Accent.TButton", command=self._ok).pack(side="right", padx=8)
        th.Button(bar, text="Conferir", command=self._check).pack(side="left")
        w.bind("<Escape>", lambda e: w.destroy())
        w.bind("<Control-Return>", lambda e: self._ok())
        self.txt.focus_set()
        _modal(self, parent)

    def _time_frac(self) -> float:
        try:
            return min(max(float(self.time.get().replace(",", ".")), 0.0), 1.0)
        except ValueError:
            return 0.5

    def _insert_lines(self, lines: list[str]):
        """Põe o bloco na linha do cursor, com o mesmo recuo, e deixa selecionado."""
        cur = self.txt.get("insert linestart", "insert lineend")
        ind = cur[:len(cur) - len(cur.lstrip())] or "   "
        block = "\n".join(ind + x for x in lines) + "\n"
        self.txt.mark_set("insert", "insert linestart")
        start = self.txt.index("insert")
        self.txt.insert("insert", block)
        self.txt.tag_remove("sel", "1.0", "end")
        self.txt.tag_add("sel", start, "insert")
        self.txt.see("insert")
        self.txt.focus_set()

    def _insert_snippet(self):
        lb = self.snip.get()
        self.snip.set("escolha um bloco...")
        lines = snippet_lines(lb, self._time_frac(), char_folders(self.txt.get("1.0", "end")))
        if lines:
            self._insert_lines(lines)
            self.msg.configure(text=f"Bloco '{lb}' inserido (selecionado). Troque os nomes de efeito, som e modelo "
                                    "pelos seus e use 'Conferir'.", fg=th.DIM)

    def _insert_trigger(self):
        nm = self.tpl.get().strip()
        self.tpl.set("")
        lines = ["trigger {"]
        if nm and nm != "(em branco)":
            lines.append(f"name = {nm} ;")
        lines.append(f"time = {fmt_time(self._time_frac())} ;")
        if not nm or nm == "(em branco)":
            lines.append("effect =  ;")
        lines.append("}")
        self._insert_lines(lines)

    def _check(self) -> Node | None:
        self.txt.tag_remove("err", "1.0", "end")
        root, errs = parse_code(self.txt.get("1.0", "end"))
        if errs:
            for e in errs[:20]:
                ln = getattr(e, "line", None)
                if ln:
                    self.txt.tag_add("err", f"{ln}.0", f"{ln}.end")
            first = errs[0]
            if getattr(first, "line", None):
                self.txt.see(f"{first.line}.0")
            self.msg.configure(text="Não dá para aplicar:\n" + "\n".join(str(e) for e in errs[:6]), fg=th.WARN_SOFT)
            return None
        if root.name != self.node.name:
            self.msg.configure(text=f"O bloco tem que continuar sendo '{self.node.name} {{ ... }}' (está '{root.name}').",
                               fg=th.WARN_SOFT)
            return None
        n_tr = sum(1 for c in root.children if c.name == "trigger")
        self.msg.configure(text=f"Código OK · {len(root.attrs)} campo(s), {n_tr} trigger(s), "
                                f"{len(root.children) - n_tr} outro(s) bloco(s).", fg=th.OK)
        return root

    def _ok(self):
        root = self._check()
        if root is None:
            return
        self.result = root
        _finish(self)
