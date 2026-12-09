"""Catálogo de poderes leve, para o editor de golpes (Testar golpe) trazer um poder de outro personagem.

Usa só os dados do catálogo (creator/catalog.py), sem abrir o Criador de personagem. A janela aparece na hora e os
poderes carregam em segundo plano (o jogo base + o mod atual); o resultado fica guardado na sessão, então da
segunda vez abre já pronto. preload(app) começa a carregar antes (ex.: quando o menu 'Trazer poder' abre).

CatalogPicker(parent, app, on_pick): on_pick([(personagem, entrada)]) com o que foi escolhido.
"""
from __future__ import annotations

import json
import os
import threading
import tkinter as tk
from tkinter import ttk

import theme as th
import extras

_LOCK = threading.Lock()
_CACHE: dict = {}      # chave (raiz do jogo base, raiz do mod) -> {"cats": [...], "error": str} quando pronto
_RUNNING: dict = {}    # chave -> Thread


def _settings_path() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "creator", "settings.json")


def _base_root() -> str:
    from creator import catalog
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            root = json.load(f).get("catalog_root") or ""
    except (OSError, ValueError):
        root = ""
    return root or (catalog.DEFAULT_BASE if os.path.isdir(catalog.DEFAULT_BASE) else "")


def _key(app):
    return (os.path.normcase(_base_root()), os.path.normcase(getattr(app.proj, "root", "")))


def _work(key, app_proj):
    """Em segundo plano: só arquivos, nada de tela."""
    import project as pj
    from creator import catalog as C
    cats, errs = [], []
    base, mod = key
    try:
        root = pj.find_game_root(base) if base else None
        if root and os.path.normcase(root) != mod:
            p = pj.Project(root)
            p.label = "MUA original"
            cats.append(C.Catalog(p, "MUA original").load())
    except Exception as e:  # noqa: BLE001
        errs.append(f"jogo base: {e}")
    try:
        cats.append(C.Catalog(app_proj, "Mod atual").load())
    except Exception as e:  # noqa: BLE001
        errs.append(f"mod: {e}")
    with _LOCK:
        _CACHE[key] = {"cats": cats, "error": "; ".join(errs)}
        _RUNNING.pop(key, None)


def preload(app):
    """Começa a carregar o catálogo (se ainda não está pronto nem carregando)."""
    key = _key(app)
    with _LOCK:
        if key in _CACHE or key in _RUNNING:
            return
        t = threading.Thread(target=_work, args=(key, app.proj), daemon=True)
        _RUNNING[key] = t
    t.start()


def ready(app):
    with _LOCK:
        return _CACHE.get(_key(app))


KINDS = [("", "Todos"), ("power", "Poderes"), ("boost", "Boosts"), ("xtreme", "Xtreme")]


class CatalogPicker(tk.Toplevel):
    def __init__(self, parent, app, on_pick, title="Catálogo de poderes"):
        super().__init__(parent)
        self.app, self.on_pick = app, on_pick
        self.title(title)
        self.configure(bg=th.PANEL)
        extras.fit(self, 1080, 700, key="galeria:catalogo")
        try:
            th.dark_titlebar(self)
        except Exception:  # noqa: BLE001
            pass
        self.rows: dict[str, tuple] = {}
        self.entries: list[tuple] = []   # (catálogo, entrada)
        top = tk.Frame(self, bg=th.PANEL)
        top.pack(fill="x", padx=14, pady=(12, 6))
        self.q = tk.StringVar()
        th.SearchEntry(top, self.q, "Buscar por nome, descrição, personagem, tipo... (ex.: fire, shield, stun, Thor)",
                       bg=th.PANEL).pack(side="left", fill="x", expand=True)
        self.f_kind = ttk.Combobox(top, state="readonly", width=10, values=[b for _, b in KINDS])
        self.f_kind.current(0)
        self.f_kind.pack(side="left", padx=(6, 0))
        self.f_src = ttk.Combobox(top, state="readonly", width=14, values=["Tudo", "MUA original", "Mod atual"])
        self.f_src.current(0)
        self.f_src.pack(side="left", padx=(6, 0))
        for w in (self.f_kind, self.f_src):
            w.bind("<<ComboboxSelected>>", lambda e: self.fill())
        self.q.trace_add("write", lambda *a: self.fill())
        bar = tk.Frame(self, bg=th.PANEL)
        bar.pack(fill="x", side="bottom", padx=14, pady=(6, 12))
        self.go = th.Button(bar, text="Trazer para o editor...", style="Accent.TButton", command=self._pick)
        self.go.pack(side="right")
        self.msg = tk.Label(bar, text="", bg=th.PANEL, fg=th.DIM, font=th.UI_S, anchor="w")
        self.msg.pack(side="left", fill="x", expand=True)
        self.detail = tk.Label(self, text="", bg=th.PANEL, fg=th.DIM, font=th.UI_S, anchor="nw", justify="left",
                               wraplength=th.px(1000), height=4)
        self.detail.pack(fill="x", side="bottom", padx=14)
        box = tk.Frame(self, bg=th.PANEL)
        box.pack(fill="both", expand=True, padx=14)
        cols = ("char", "tier", "short", "dmg", "src")
        self.tree = ttk.Treeview(box, columns=cols, show="tree headings", selectmode="browse")
        for c, t, w in (("#0", "Poder", 230), ("char", "Personagem", 160), ("tier", "Tier", 80), ("short", "Categoria", 110),
                        ("dmg", "Tipo de dano", 140), ("src", "De onde", 110)):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=th.px(w), stretch=c == "#0")
        sb = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self._show())
        self.tree.bind("<Double-1>", lambda e: self._pick())
        preload(app)
        self._wait(0)

    def _wait(self, n):
        res = ready(self.app)
        if res is None:
            self.msg.configure(text="Carregando o catálogo de poderes" + "." * (n % 4)
                               + "  (da primeira vez demora; depois abre na hora)", fg=th.DIM)
            self.after(250, lambda: self._wait(n + 1))
            return
        self.entries = [(c, e) for c in res["cats"] for e in c.entries]
        self.fill()
        if res.get("error"):
            self.msg.configure(text="Parte do catálogo não carregou: " + res["error"], fg=th.WARN_SOFT)

    def fill(self):
        if not self.winfo_exists():
            return
        self.tree.delete(*self.tree.get_children())
        self.rows = {}
        words = [w for w in self.q.get().lower().split() if w]
        kind = KINDS[self.f_kind.current()][0]
        src = self.f_src.get() if self.f_src.current() > 0 else ""
        n = 0
        for cat, e in self.entries:
            if kind and e.kind != kind or src and e.source != src:
                continue
            if words and not all(w in e.text() for w in words):
                continue
            iid = self.tree.insert("", "end", text=e.name or e.talent,
                                   values=(e.display, e.tier, e.short, e.damage, e.source))
            self.rows[iid] = (cat, e)
            n += 1
        self.msg.configure(text=f"{n} de {len(self.entries)} poderes · duplo clique traz para o editor", fg=th.DIM)

    def _sel(self):
        s = self.tree.selection()
        return self.rows.get(s[0]) if s else None

    def _show(self):
        r = self._sel()
        if r is None:
            return
        e = r[1]
        self.detail.configure(text=f"{e.name}  ·  {e.display} ({e.char}) · talento {e.talent}\n"
                                   f"{e.description}\nDano {e.dmg_range or '-'} · energia {e.energy or '-'} · "
                                   f"golpes: {e.moves or '-'}")

    def _pick(self):
        r = self._sel()
        if r is None:
            return self.msg.configure(text="Selecione um poder na lista.", fg=th.WARN_SOFT)
        cat, e = r
        ch = cat.character(e.char)
        if ch is None:
            return self.msg.configure(text=f"Não achei o personagem {e.char}.", fg=th.WARN_SOFT)
        self.destroy()
        self.on_pick([(ch, e)])
