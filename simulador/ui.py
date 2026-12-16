"""Janela do módulo Simulations: missões do simulador (lista, ficha, inimigos por slot, falas, disco, histórico).

Recebe um 'host' com .proj (o App do MUA Studio ou o StandaloneHost de __main__.py). Não importa app.py.
Se o host tiver dialogos(conversation=...), as falas abrem no editor de roteiro do MUA Studio.
"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

import theme as th
import extras

from . import core

HELP = """COMO FUNCIONA (guia completo: tools/functions/simulations.md)

1. Um DISCO num mapa da história (entidade comic_*, actscript loadSimulatorComicMission('CMX')) libera a missão.
2. A missão é um COURSE no data/simulator.engb:
     hero      herói obrigatório (name do herostat). Vazio = missão de vilão, joga o seu time.
     arena     um dos ARENAs (mapa maps/sim/...). Os inimigos nascem nos SLOTS da arena (pontos numerados).
     bossname  o chefe: precisa de um SPAWNER com 'villain' e de MUSTDIE para a missão terminar.
     SOUNDFILE banco de som da missão (falas e sons dos NPCs).
     CONVERSATION intro / villain / epilogue (e extras em precache) - escritas no editor de Diálogos.
3. Cada missão tem o pacote packages/generated/simulations/<missão>.pkgb e a lista maps/sim/simchars/<missão>.chrb.
   Ao aplicar, o módulo acrescenta ao pacote o que os inimigos, o chefe, o retrato do herói e as conversas precisam
   (mesma regra do Trocar NPC do mapa) e refaz a lista de personagens (máximo 13).

NOVA SIMULATION
   Copia uma missão parecida (arena, inimigos, conversas, som) com outro nome e herói. As conversas vão para
   conversations/sim/<pasta nova>/ : reescreva no Diálogos. Depois ponha um disco (aba Disco).

OBJETIVO E CATÁLOGO
   A aba Objetivo explica o que a missão pede e lista as regras dos scripts da arena presas a um herói/vilão
   (if hero == "CaptainAmerica"...). Ao trocar o herói ou o chefe, use "Regras de X passam a valer para Y" e
   "Quem fala: X vira Y", senão cenas e objetivos somem (ex.: as bombas do Helicarrier). O Catálogo agrupa as 35
   missões por objetivo para criar uma parecida.

INIMIGOS E MAPA (mesma tela)
   Escolha um personagem na lista à direita e clique no mapa: num ponto numerado (slot) ou no chão (cria um ponto
   novo ali). "mover os selecionados" leva os inimigos marcados na tabela para onde você clicar. Arraste um ponto
   (ou o triângulo azul do início do time) para mudar o lugar. Botão direito = mais opções (apagar ponto etc.).
   Pontos novos e movidos são gravados no mapa da arena (maps/sim/...) junto com a missão.

ARENA NOVA A PARTIR DE QUALQUER MAPA (Ficha > "Arena nova a partir de um mapa...", ou na Nova simulation)
   Todo mapa com minimapa (automaps/) serve. O módulo copia o mapa para maps/sim/sim_<nome> (igb, navb, boyb, shd,
   minimapa, ator da zona, pacote) e tira as coisas da história: spawners, saídas, discos e pontos de save, gatilhos
   de script, conversas, tela preta do começo e combate travado. O lugar de cada inimigo da história vira um slot.
   Portas e elevadores que só abriam por script ficam como estão (fechados): escolha os pontos na área aberta.
   "Texturas do mapa..." mostra as texturas embutidas no .igb do mapa (ver, exportar, editar e trocar).

ATENÇÃO
   * Os scripts de algumas arenas são feitos para um herói (if hero == "Spiderman"): com outro herói essas cenas
     especiais não rodam; o módulo avisa.
   * Neste mod as 22 missões de herói originais apontam para heróis da Marvel que não estão no herostat.
   * Disco novo (duplicar) é experimental: teste no jogo. Trocar a missão de um disco existente é mais seguro.
   * Tudo vai para a pasta de backups e para o histórico do módulo (Desfazer).
"""


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "err": th.ERR_SOFT,
          "accent": th.ACCENT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


def _tree(parent, cols, heads, widths, stretch=(), show="tree headings", mode="browse"):
    f = ttk.Frame(parent)
    t = ttk.Treeview(f, columns=cols, show=show, selectmode=mode)
    for c, h, w in zip(cols, heads, widths):
        t.heading(c, text=h)
        t.column(c, width=th.px(w), stretch=c in stretch)
    sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
    t.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    t.pack(fill="both", expand=True)
    th.tree_tooltips(t)
    th.fit_columns(t)
    return f, t



def _autowrap(label, pad=24):
    """Texto longo que quebra de linha conforme a largura que o rótulo recebe (em vez de ser cortado)."""
    label.bind("<Configure>", lambda e: label.configure(wraplength=max(120, e.width - pad)), add="+")
    return label


class SimWindow(tk.Toplevel):
    def __init__(self, host, master=None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host, self.proj = host, host.proj
        self.title("Simulations (missões do simulador)")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1380, 880, key="simulador", maturity="simulador")
        th.dialog_header(self, "Simulations  ·  missões do simulador", "bolt", th.AMBER)
        self.root_node = core.load_sim(self.proj)
        self.cur = None          # COURSE em edição (cópia)
        self.orig_name = None    # nome no arquivo (None = missão nova ainda não gravada)
        self.new_files = None
        self.dirty = False
        self.pending_arena = None  # arena nova (arena.new_arena) ainda não gravada
        self.arena_roots = {}      # zona -> {caminho: Node} do mapa da arena com pontos editados
        self._load_lists()
        pw = ttk.Panedwindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self._build_list(pw)
        self.main_pw = pw
        right = tk.Frame(pw, bg=th.PANEL)
        pw.add(right, weight=4)
        hrow = tk.Frame(right, bg=th.PANEL)
        hrow.pack(fill="x", padx=12, pady=(8, 0))
        self.list_link = tk.Label(hrow, text="◀ esconder lista", fg=th.ACCENT, bg=th.PANEL, font=th.UI_S,
                                  cursor="hand2")
        self.list_link.pack(side="right")
        self.list_link.bind("<Button-1>", lambda e: self.toggle_list())
        self.head = _lbl(hrow, "", "strong", th.UI_B)
        self.head.pack(side="left", fill="x", expand=True)
        self.pane = th.DetailPane(right, "bolt", "Nenhuma missão escolhida",
                                  "Escolha uma missão na lista para editar herói, arena, chefe e inimigos, ou crie uma nova simulation.")
        self.pane.pack(fill="both", expand=True)
        right = self.pane.body
        self.sub = _lbl(right, "", "dim", th.UI_S)
        self.sub.pack(fill="x", padx=12)
        nav = tk.Frame(right, bg=th.PANEL)
        nav.pack(side="bottom", fill="x", padx=10, pady=8)
        self.apply_btn = th.Button(nav, text="Aplicar e gravar", style="Accent.TButton", command=self.apply)
        self.apply_btn.pack(side="right")
        self.discard_btn = th.Button(nav, text="Descartar alterações", command=self.discard)
        self.discard_btn.pack(side="right", padx=8)
        self.apply_btn.state(["disabled"])
        self.discard_btn.state(["disabled"])
        self.state_lbl = _lbl(nav, "", "dim", th.UI_S)
        self.state_lbl.pack(side="left", fill="x", expand=True)
        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True, padx=8, pady=6)
        self.t_sheet, self.t_obj, self.t_spawn, self.t_talk, self.t_disc, self.t_cat, self.t_prev, self.t_hist, \
            self.t_help = (ttk.Frame(self.nb) for _ in range(9))
        for f, n in ((self.t_sheet, "Ficha"), (self.t_obj, "Objetivo"), (self.t_spawn, "Inimigos e mapa"),
                     (self.t_talk, "Falas"),
                     (self.t_disc, "Disco"), (self.t_cat, "Catálogo"),
                     (self.t_prev, "Prévia"), (self.t_hist, "Histórico"), (self.t_help, "Guia")):
            self.nb.add(f, text=f"  {n}  ")
        self._build_sheet()
        self._build_obj()
        self._build_spawn()
        self._build_talk()
        self._build_disc()
        self._build_prev()
        self._build_hist()
        t = extras._text(self.t_help)
        t.pack(fill="both", expand=True, padx=12, pady=12)
        extras.show_plan(t, HELP)
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self._tab())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.fill_list()

    # ================================================================== dados
    def _load_lists(self):
        self.heroes = core.herostat(self.proj)
        self.npcs = core.npcstat(self.proj)
        self.hero_items = sorted(((s.get("charactername") or s.get("name"), s.get("name")) for s in self.heroes.values()),
                                 key=lambda x: x[0].lower())
        self.npc_items = sorted(((s.get("charactername") or s.get("name"), s.get("name")) for s in self.npcs.values()
                                 if s.get("powerstyle")), key=lambda x: (x[0].lower(), x[1].lower()))

    def status(self, msg, kind="dim"):
        self.state_lbl.configure(text=msg, fg={"dim": th.DIM, "ok": th.OK, "warn": th.WARN_SOFT, "err": th.ERR_SOFT}[kind])

    def _sync_buttons(self):
        """Aplicar/Descartar só valem com alteração pendente."""
        st = ["!disabled"] if self.dirty else ["disabled"]
        self.apply_btn.state(st)
        self.discard_btn.state(st)

    def changed(self):
        self.dirty = True
        self._sync_buttons()
        self.head.configure(text=f"{self.cur.get('title')}   ({self.cur.get('name')})   •  não gravado")
        self.refresh_status()

    def close(self):
        if self.dirty and not messagebox.askyesno("Simulations", "Descartar as alterações não gravadas?", parent=self):
            return
        self.destroy()

    # ================================================================== lista
    def _build_list(self, pw):
        left = self.left_panel = tk.Frame(pw, bg=th.PANEL, width=th.px(380))
        left.pack_propagate(False)
        pw.add(left, weight=1)
        self.q = tk.StringVar()
        th.SearchEntry(left, self.q, "Filtrar missão, herói ou chefe...", bg=th.BG).pack(fill="x", padx=8, pady=(8, 4))
        self.q.trace_add("write", lambda *a: self.fill_list())
        lf, self.lt = _tree(left, ("hero", "boss"), ("Herói", "Chefe"), (95, 95), stretch=("hero", "boss"))
        self.lt.heading("#0", text="Missão")
        self.lt.column("#0", width=th.px(150))
        self.lt.tag_configure("bad", foreground=th.WARN_SOFT)
        self.lt.tag_configure("new", foreground=th.ACCENT)
        lf.pack(fill="both", expand=True, padx=(8, 0))
        self.lt.bind("<<TreeviewSelect>>", lambda e: self._picked())
        fl = th.Flow(left)
        fl.pack(fill="x", padx=8, pady=8)
        fl.add(th.Button(fl, text="Nova simulation...", style="Accent.TButton", command=self.new_sim))
        leg = tk.Frame(left, bg=th.PANEL)
        leg.pack(fill="x", padx=8, pady=(0, 8))
        _lbl(leg, "Legenda:", "dim", th.UI_XS).pack(side="left", padx=(0, 6))
        th.chip(leg, "amarelo = herói ou chefe que não existe no mod", "warn", font=th.UI_XS).pack(side="left")

    def toggle_list(self):
        """Esconde/mostra a lista de missões (mais espaço para o mapa)."""
        if str(self.left_panel) in self.main_pw.panes():
            self.main_pw.forget(self.left_panel)
            self.list_link.configure(text="▶ mostrar lista de missões")
        else:
            self.main_pw.insert(0, self.left_panel, weight=1)
            self.list_link.configure(text="◀ esconder lista")

    def fill_list(self, select=None):
        q = self.q.get().strip().lower()
        self.lt.delete(*self.lt.get_children())
        groups = {"hero": self.lt.insert("", "end", iid="g:hero", text="Missões de herói", open=True),
                  "vil": self.lt.insert("", "end", iid="g:vil", text="Missões de vilão (time)", open=True)}
        for c in core.courses(self.root_node):
            n, h, b = c.get("name") or "?", c.get("hero") or "", c.get("bossname") or ""
            if q and q not in f"{n} {h} {b} {c.get('title', '')}".lower():
                continue
            bad = (h and h.lower() not in self.heroes) or (b and b.lower() not in self.npcs)
            self.lt.insert(groups["hero" if h else "vil"], "end", iid="c:" + n, text=f"{c.get('title') or n}",
                           values=(h or "-", b), tags=("bad",) if bad else ())
        sel = select or (self.cur.get("name") if self.cur is not None else None)
        if sel and self.lt.exists("c:" + sel):
            self.lt.see("c:" + sel)
            self.lt.selection_set("c:" + sel)

    def _picked(self):
        sel = [i for i in self.lt.selection() if i.startswith("c:")]
        if not sel:
            return
        name = sel[0][2:]
        if self.cur is not None and name == self.cur.get("name"):
            return
        if self.dirty and not messagebox.askyesno("Simulations", "Descartar as alterações não gravadas?", parent=self):
            self.after_idle(lambda: self.fill_list(self.cur.get("name")))
            return
        self.open(name)

    def _reset_arena(self):
        if self.pending_arena is not None:
            self.root_node.children[:] = [k for k in self.root_node.children if k is not self.pending_arena["arena"]]
            self.arena_cb.configure(values=[a.get("title") for a in core.arenas(self.root_node)])
        self.pending_arena = None
        self.arena_roots = {}
        self._map_zone = None

    def open(self, name: str):
        self._reset_arena()
        c = core.course(self.root_node, name)
        if c is None:
            return
        self.cur, self.orig_name, self.new_files, self.dirty = c.clone(), c.get("name"), None, False
        self.show()

    def discard(self):
        if self.orig_name:
            self.open(self.orig_name)
        else:
            self._reset_arena()
            self.cur, self.dirty = None, False
            self.pane.show(False)
            self.head.configure(text="")
        self.status("Alterações descartadas.")

    # ================================================================== ficha
    def _build_sheet(self):
        f = self.t_sheet
        g = tk.Frame(f, bg=th.PANEL)
        g.pack(fill="x", padx=14, pady=12)
        g.grid_columnconfigure(0, minsize=th.px(150))
        self.v = {}
        _lbl(g, "Título no menu").grid(row=0, column=0, sticky="w", pady=4)
        self.v["title"] = tk.StringVar()
        ttk.Entry(g, textvariable=self.v["title"], width=34).grid(row=0, column=1, sticky="w", padx=8)
        _lbl(g, "O .engb é o inglês; o .xmlb/.itab de missões antigas ficam como estavam.", "dim", th.UI_XS
             ).grid(row=1, column=1, columnspan=3, sticky="w", padx=8)
        _lbl(g, "Herói").grid(row=2, column=0, sticky="w", pady=4)
        self.hero_cb = extras.SearchCombo(g, values=["(nenhum: missão de vilão, joga o time)"] +
                                          [f"{d}   ({n})" for d, n in self.hero_items], width=44)
        self.hero_cb.grid(row=2, column=1, columnspan=2, sticky="w", padx=8)
        self.hero_cb.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self._hero_set), add="+")
        _lbl(g, "Arena").grid(row=3, column=0, sticky="w", pady=4)
        arow = tk.Frame(g, bg=th.PANEL)
        arow.grid(row=3, column=1, columnspan=3, sticky="w", padx=8)
        self.arena_cb = ttk.Combobox(arow, state="readonly", width=28,
                                     values=[a.get("title") for a in core.arenas(self.root_node)])
        self.arena_cb.pack(side="left")
        self.arena_cb.bind("<<ComboboxSelected>>", lambda e: self._set("arena", self.arena_cb.get()))
        nb_ = th.Button(arow, text="Nova arena...", command=self.new_arena)
        nb_.pack(side="left", padx=10)
        th.tooltip(nb_, "Cria uma arena nova a partir de um mapa do jogo")
        _lbl(g, "Chefe").grid(row=4, column=0, sticky="w", pady=4)
        self.boss_cb = extras.SearchCombo(g, values=[f"{d}   ({n})" for d, n in self.npc_items], width=44)
        self.boss_cb.grid(row=4, column=1, columnspan=2, sticky="w", padx=8)
        self.boss_cb.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self._boss_set), add="+")
        nums = (("timelimit", "Tempo", "segundos"), ("boss_health_scale", "Vida do chefe", "× (1 = normal)"),
                ("boss_damage_scale", "Dano do chefe", "× (1 = normal)"))
        for i, (k, lab, unit) in enumerate(nums, 5):
            _lbl(g, lab).grid(row=i, column=0, sticky="w", pady=4)
            self.v[k] = tk.StringVar()
            ttk.Entry(g, textvariable=self.v[k], width=10).grid(row=i, column=1, sticky="w", padx=8)
            _lbl(g, unit, "dim", th.UI_S).grid(row=i, column=2, sticky="w")
        self.weapons = tk.BooleanVar()
        th.Check(g, text="armas no chão (weapons)", variable=self.weapons, command=self._weapons).grid(
            row=8, column=1, columnspan=2, sticky="w", padx=8, pady=6)
        rf = tk.Frame(f, bg=th.PANEL)
        rf.pack(fill="x", padx=14)
        _lbl(rf, "Pontos para as medalhas:").pack(side="left")
        self.rv = {}
        for t in ("Bronze", "Silver", "Gold"):
            _lbl(rf, {"Bronze": "  bronze", "Silver": "  prata", "Gold": "  ouro"}[t]).pack(side="left")
            self.rv[t] = tk.StringVar()
            ttk.Entry(rf, textvariable=self.rv[t], width=8).pack(side="left", padx=4)
        for k, var in list(self.v.items()):
            var.trace_add("write", lambda *a, k=k: self._field(k))
        for t, var in self.rv.items():
            var.trace_add("write", lambda *a, t=t: self._reward(t))
        _lbl(f, "SITUAÇÃO", "dim", th.H2).pack(fill="x", padx=14, pady=(14, 2))
        self.check_txt = extras._text(f, height=12)
        self.check_txt.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        self._loading = False

    def show(self):
        c = self.cur
        self.pane.show(True)
        self._sync_buttons()
        self._loading = True
        self.head.configure(text=f"{c.get('title')}   ({c.get('name')})" + ("   •  não gravado" if self.dirty else ""))
        self.sub.configure(text=f"data/simulator.engb  ·  pacote packages/generated/simulations/{c.get('name').lower()}.pkgb  ·  "
                                f"som {core.soundfile(c) or '-'}")
        self.v["title"].set(c.get("title") or "")
        for k in ("timelimit", "boss_health_scale", "boss_damage_scale"):
            self.v[k].set(c.get(k) or "")
        self.weapons.set(c.get("weapons") == "true")
        h = c.get("hero")
        if h:
            i = next((k for k, (_d, n) in enumerate(self.hero_items) if n.lower() == h.lower()), -1)
            self.hero_cb.set(self.hero_cb.all_values[i + 1] if i >= 0 else f"{h}   (NÃO está no herostat)")
        else:
            self.hero_cb.current(0)
        self.arena_cb.set(c.get("arena") or "")
        b = c.get("bossname") or ""
        i = next((k for k, (_d, n) in enumerate(self.npc_items) if n.lower() == b.lower()), -1)
        self.boss_cb.set(self.boss_cb.all_values[i] if i >= 0 else b)
        for t in self.rv:
            r = next((k for k in c.children if k.name == "REWARD" and k.get("type") == t), None)
            self.rv[t].set(r.get("requiredscore") if r is not None else "")
        self._loading = False
        self.fill_spawn()
        self.fill_talk()
        self.fill_disc()
        self.fill_map(fit=True)
        if self.nb.select() == str(self.t_obj):
            self.fill_obj()
        self.refresh_status()

    def _set(self, k, v):
        if self._loading or self.cur is None:
            return
        if v in ("", None):
            self.cur.attrs[:] = [a for a in self.cur.attrs if a[0] != k]
        else:
            self.cur.set(k, v)
        core.sort_attrs(self.cur)
        if k == "arena":
            self.fill_spawn()
        self.changed()

    def _field(self, k):
        v = self.v[k].get().strip()
        if k != "title" and v:
            try:
                float(v)
            except ValueError:
                return self.status(f"{k}: use um número", "warn")
        self._set(k, v)

    def _weapons(self):
        self._set("weapons", "true" if self.weapons.get() else "")

    def _reward(self, t):
        if self._loading or self.cur is None:
            return
        r = next((k for k in self.cur.children if k.name == "REWARD" and k.get("type") == t), None)
        v = self.rv[t].get().strip()
        if r is not None and v.isdigit():
            r.set("requiredscore", v)
            self.changed()

    def _hero_set(self):
        i = self.hero_cb.current()
        if i < 0:
            return
        self._set("hero", "" if i == 0 else self.hero_items[i - 1][1])

    def _boss_set(self):
        i = self.boss_cb.current()
        if i < 0 or self.cur is None or self._loading:
            return
        core.set_boss(self.cur, self.npc_items[i][1])
        self.fill_spawn()
        self.changed()

    def refresh_status(self):
        if self.cur is None:
            return
        _a, zone = self._arena()
        rs = self.arena_roots.get(zone)
        E, W = core.check(self.proj, self.root_node, self.cur, {"roots": {zone: next(iter(rs.values()))} if rs else {}})
        if self.pending_arena is not None:
            W = [w for w in W if "não dá para conferir os slots" not in w]
        if self.new_files:
            made = set(self.new_files["conv_map"].values())
            W = [w for w in W if not any(f"'{x}'" in w for x in made) and "nenhum disco" not in w]
            E = [e for e in E if "packages/generated/simulations" not in e]
        c = self.cur
        a = core.arena_of(self.root_node, c.get("arena") or "")
        info = self._info()
        ds = [d for d in core.discs(self.proj) if d["course"].lower() == (c.get("name") or "").lower()]
        L = [f"Herói: {c.get('hero') or '(time do jogador)'}" +
             ("" if not c.get("hero") else ("   (no herostat)" if c.get("hero").lower() in self.heroes else "   (NÃO está no herostat)")),
             f"Arena: {c.get('arena')}  ->  maps/{a.get('zone') if a is not None else '?'}   ·   {len(info['slots'])} slots",
             f"Inimigos: {len(core.spawners(c))} spawners, {len({(s.get('character') or '').lower() for s in core.spawners(c)})} NPCs diferentes",
             "Disco: " + (", ".join(f"{d['map']} ({d['entity']})" for d in ds) or "nenhum"), ""]
        if E:
            L += ["NÃO DÁ PARA APLICAR:"] + [f"  ! {e}" for e in E]
        if W:
            L += ["PONTOS DE ATENÇÃO:"] + [f"  * {w}" for w in W]
        if not E and not W:
            L.append("Tudo certo.")
        extras.show_plan(self.check_txt, "\n".join(L))

    # ================================================================== objetivo
    def _build_obj(self):
        f = self.t_obj
        top = tk.Frame(f, bg=th.PANEL)
        top.pack(fill="both", expand=True, padx=6, pady=6)
        _lbl(top, "OBJETIVO DESTA MISSÃO", "dim", th.UI_XS).pack(fill="x", padx=8, pady=(4, 2))
        self.obj_txt = extras._text(top, height=4)
        self.obj_txt.pack(fill="x", padx=8)
        _autowrap(_lbl(top, "REGRAS PRESAS A UM HERÓI OU VILÃO NOS SCRIPTS DA ARENA  (verde = vale nesta missão; amarelo = "
                            "feita para um personagem que não está no mod; duplo clique = abrir o script)", "dim", th.UI_XS)
                  ).pack(fill="x", padx=8, pady=(8, 2))
        # embaixo da tabela (de baixo para cima): aviso e trocas; a tabela fica com o resto
        self.obj_lbl = _lbl(top, "", "dim", th.UI_XS, wraplength=th.px(900))
        self.obj_lbl.pack(side="bottom", fill="x", padx=8, pady=(0, 2))
        sw = tk.Frame(top, bg=th.PANEL)
        sw.pack(side="bottom", fill="x", padx=8, pady=(4, 2))
        gf, self.gt = _tree(top, ("rule", "file", "what"), ("Regra", "Onde", "O que faz"), (130, 190, 520),
                            stretch=("what",))
        self.gt.heading("#0", text="Quem")
        self.gt.column("#0", width=th.px(150))
        self.gt.tag_configure("mine", foreground=th.OK)
        self.gt.tag_configure("orphan", foreground=th.WARN_SOFT)
        self.gt.configure(height=6)
        gf.pack(fill="both", expand=True, padx=8)
        self.gt.bind("<<TreeviewSelect>>", lambda e: self._gate_picked())
        self.gt.bind("<Double-1>", lambda e: self._gate_open())
        # trocar herói das regras / quem fala
        _lbl(sw, "Regras de", "fg", th.UI_S).grid(row=0, column=0, sticky="w")
        self.rb_old = ttk.Combobox(sw, width=20, state="readonly")
        self.rb_old.grid(row=0, column=1, sticky="w", padx=4)
        _lbl(sw, "passam a valer para", "fg", th.UI_S).grid(row=0, column=2, sticky="w")
        self.rb_new = ttk.Combobox(sw, width=20)
        self.rb_new.grid(row=0, column=3, sticky="w", padx=4)
        th.Button(sw, text="Trocar nas regras...", style="Accent.TButton", command=self.rebind).grid(
            row=0, column=4, sticky="w", padx=6)
        _lbl(sw, "Quem fala:", "fg", th.UI_S).grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.sp_old = ttk.Combobox(sw, width=20, state="readonly")
        self.sp_old.grid(row=1, column=1, sticky="w", padx=4, pady=(6, 0))
        _lbl(sw, "vira", "fg", th.UI_S).grid(row=1, column=2, sticky="w", pady=(6, 0))
        self.sp_new = ttk.Combobox(sw, width=20)
        self.sp_new.grid(row=1, column=3, sticky="w", padx=4, pady=(6, 0))
        th.Button(sw, text="Trocar nas conversas...", command=self.swap_speaker).grid(
            row=1, column=4, sticky="w", padx=6, pady=(6, 0))
        self.sp_voice = tk.BooleanVar(value=True)
        th.Check(sw, text="tirar a voz antiga dessas falas", variable=self.sp_voice).grid(
            row=1, column=5, sticky="w", padx=6, pady=(6, 0))
        # catálogo (aba própria)
        bot = tk.Frame(self.t_cat, bg=th.PANEL)
        bot.pack(fill="both", expand=True, padx=6, pady=6)
        _lbl(bot, "TODAS AS MISSÕES POR OBJETIVO  (duplo clique = abrir; 'Criar parecida' copia a aberta)",
             "dim", th.UI_XS).pack(fill="x", padx=8, pady=(4, 2))
        row = tk.Frame(bot, bg=th.PANEL)
        row.pack(side="bottom", fill="x", padx=8, pady=6)
        th.Button(row, text="Criar parecida com a aberta...", command=self.new_sim).pack(side="left")
        cf, self.ct = _tree(bot, ("hero", "goal", "how"), ("Herói", "Objetivo", "Como funciona (passe o mouse)"),
                            (110, 330, 520), stretch=("how",))
        self.ct.heading("#0", text="Missão")
        self.ct.column("#0", width=th.px(150))
        self.ct.configure(height=12)
        self.ct.bind("<Double-1>", lambda e: self._cat_open())
        cf.pack(fill="both", expand=True, padx=8)
        self._gates = []

    def fill_obj(self):
        from . import objetivos as ob
        self.gt.delete(*self.gt.get_children())
        self.ct.delete(*self.ct.get_children())
        groups = {}
        for c in core.courses(self.root_node):
            try:
                o = ob.objective(self.proj, self.root_node, c)
            except Exception:  # noqa: BLE001
                continue
            have = {k for k, _t in o["tags"]}
            main = next((k for k in ("disarm", "protect_obj", "protect_npc", "kills", "team") if k in have), "boss")
            g = dict(ob.KINDS)[main]
            gid = groups.get(g)
            if gid is None:
                gid = groups[g] = self.ct.insert("", "end", text=g, open=True)
            self.ct.insert(gid, "end", iid="c:" + c.get("name"), text=c.get("title") or c.get("name"),
                           values=(c.get("hero") or "(time)", "; ".join(t for _k, t in o["tags"] if _k not in ("time", "hero_scene")),
                                   o["note"]))
        if self.cur is None:
            return
        o = ob.objective(self.proj, self.root_node, self.cur)
        L = [f"{t}" for _k, t in o["tags"]]
        if o["note"]:
            L += ["", o["note"]]
        extras.show_plan(self.obj_txt, "\n".join(L))
        hero = (self.cur.get("hero") or "").lower()
        boss = (self.cur.get("bossname") or "").lower()
        self._gates = o["gates"]
        for i, g in enumerate(self._gates):
            who = g["who"].lower()
            mine = (g["role"] == "hero" and who == hero) or (g["role"] == "villain" and who == boss)
            known = who in self.heroes or who in self.npcs
            rule = {"==": "só para", "!=": "todos MENOS", "nome": "entidade"}[g["op"]]
            where = f"{os.path.basename(g['file'])}" + (f":{g['line']}" if g["line"] else "")
            self.gt.insert("", "end", iid=str(i), text=f"{g['who']}  ({'herói' if g['role'] == 'hero' else 'vilão'})",
                           values=(rule, where, g["what"]),
                           tags=("mine",) if mine else ("orphan",) if not known else ())
        names = sorted({g["who"] for g in self._gates}, key=str.lower)
        self.rb_old.configure(values=names)
        cname = (self.cur.get("name") or "")[2:].lower()
        has_own = bool(hero) and any(g["who"].lower() == hero and g["op"] != "nome" for g in self._gates)
        guess = "" if has_own else next((n for n in names if n.lower() == cname), "") or \
            next((n for n in names if n.lower() not in self.heroes and n.lower() not in self.npcs
                  and any(g["who"] == n and g["role"] == "hero" for g in self._gates)), "")
        self.rb_old.set(guess)
        self.rb_new.configure(values=[n for _d, n in self.hero_items] + [n for _d, n in self.npc_items])
        self.rb_new.set(self.cur.get("hero") or "")
        try:
            files = ob.course_conversation_files(self.proj, self.cur)
            sp = ob.speakers_in(self.proj, files)
        except Exception:  # noqa: BLE001
            sp = {}
        self.sp_old.configure(values=sorted(sp, key=str.lower))
        hero_c = self.cur.get("hero") or ""
        old_sp = next((s for s in sp if cname and cname in s.lower() and s.lower() != hero_c.lower()), "")
        self.sp_old.set(old_sp)
        self.sp_new.configure(values=sorted(sp, key=str.lower) + [n for _d, n in self.hero_items])
        self.sp_new.set(hero_c)
        orphans = [g for g in self._gates if g["role"] == "hero" and g["who"].lower() not in self.heroes]
        hint = ""
        if hero and guess and guess.lower() != hero:
            hint = (f"As regras desta arena foram feitas para '{guess}', que não é o herói desta missão "
                    f"({self.cur.get('hero')}). Use 'Trocar nas regras' para elas valerem para ele.")
        elif orphans:
            hint = "Regras em amarelo são de personagens que não existem no mod: nunca rodam."
        self.obj_lbl.configure(text=hint, fg=th.WARN_SOFT if hint.startswith("As regras") else th.DIM)

    def _gate_picked(self):
        s = self.gt.selection()
        if s:
            g = self._gates[int(s[0])]
            self.rb_old.set(g["who"])
            self.rb_new.set((self.cur.get("hero") if g["role"] == "hero" else self.cur.get("bossname")) or "")

    def _gate_open(self):
        s = self.gt.selection()
        if s:
            g = self._gates[int(s[0])]
            if g["kind"] == "script":
                try:
                    os.startfile(g["file"])
                except OSError:
                    pass

    def _cat_open(self):
        s = [i for i in self.ct.selection() if i.startswith("c:")]
        if not s:
            return
        if self.dirty and not messagebox.askyesno("Simulations", "Descartar as alterações não gravadas?", parent=self):
            return
        self.open(s[0][2:])
        self.fill_list(s[0][2:])
        self.fill_obj()

    def _obj_apply(self, changes, lines, label):
        if self.dirty or not self.orig_name:
            return messagebox.showwarning("Objetivo", "Aplique a missão antes (ela tem alterações não gravadas).",
                                          parent=self)
        if not changes:
            return messagebox.showinfo("Objetivo", "Nada para trocar.", parent=self)
        txt = "\n".join(lines) + "\n\nTudo vai para os backups e para o Histórico (Desfazer)."
        if not extras.confirm_plan(self, "Objetivo", f"{label}\n\n{txt}", "Gravar"):
            return
        try:
            core.apply(self.proj, changes, [], label)
        except Exception as e:  # noqa: BLE001
            import crashlog
            crashlog.log_exception("Simulations: Objetivo", e)
            return messagebox.showerror("Objetivo", f"Nada foi gravado: {e}", parent=self)
        core._ARENA.clear()
        if hasattr(self.host, "editors"):
            try:
                extras.reload_tabs(self.host, [p for p in changes if not p.lower().endswith(".py")])
            except Exception:  # noqa: BLE001
                pass
        self.fill_obj()
        self.fill_talk()
        self.fill_hist()
        self.refresh_status()
        self.status(label + " (gravado, com backup).", "ok")

    def rebind(self):
        from . import objetivos as ob
        old, new = self.rb_old.get().strip(), self.rb_new.get().strip()
        if not old or not new or self.cur is None:
            return self.status("Escolha de quem são as regras e para quem elas passam.", "warn")
        a, zone = self._arena()
        others = [c.get("name") for c in core.courses(self.root_node) if c.get("arena") == self.cur.get("arena")
                  and c.get("name") != self.cur.get("name") and (c.get("hero") or "").lower() == old.lower()]
        ch, lines = ob.rebind_plan(self.proj, zone, old, new)
        if others:
            lines.append(f"  ATENÇÃO: {', '.join(others)} usa(m) '{old}' nesta arena e perde(m) essas regras.")
        self._obj_apply(ch, lines, f"regras da arena {a.get('title') if a is not None else zone}: {old} -> {new}")

    def swap_speaker(self):
        from . import objetivos as ob
        old, new = self.sp_old.get().strip(), self.sp_new.get().strip()
        if not old or not new or self.cur is None:
            return self.status("Escolha quem fala hoje e quem passa a falar.", "warn")
        files = ob.course_conversation_files(self.proj, self.cur)
        ch, lines = ob.speaker_plan(self.proj, files, old, new, self.sp_voice.get())
        self._obj_apply(ch, lines, f"conversas de {self.cur.get('name')}: {old} -> {new}")

    # ================================================================== inimigos + mapa (mesma tela)
    def _build_spawn(self):
        import automap_ui
        f = self.t_spawn
        pw = ttk.Panedwindow(f, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=6, pady=6)
        # ---- mapa + tabela de inimigos (esquerda)
        mf = tk.Frame(pw, bg=th.PANEL)
        pw.add(mf, weight=3)
        top = th.Flow(mf)
        top.pack(fill="x", padx=6, pady=(4, 0))
        self.map_mode = tk.StringVar(value="place")
        top.add(_lbl(top, "Clique no mapa:", "dim", th.UI_S))
        for v, t in (("place", "coloca o escolhido"), ("move", "move os selecionados"), ("pick", "só seleciona")):
            top.add(ttk.Radiobutton(top, text=t, value=v, variable=self.map_mode))
        leg = th.Flow(mf, gap=2)
        leg.pack(fill="x", padx=6, pady=(2, 0))
        self.map_names = tk.BooleanVar(value=False)
        leg.add(th.Check(leg, text="nomes", variable=self.map_names, command=self._map_names))
        for kind, txt in (("boss", "chefe"), ("enemy", "inimigo"), ("neutral", "neutro"), ("off", "desligado"),
                          ("empty", "slot livre"), ("start", "início do time")):
            col = automap_ui._colors()[kind]
            leg.add(tk.Label(leg, text=("\u25b2 " if kind == "start" else "\u25cf ") + txt, fg=col, bg=th.PANEL,
                             font=th.UI_S))
        for txt, cmd in (("Texturas do mapa...", self.map_textures), ("Arena nova a partir de um mapa...", self.new_arena)):
            lk = tk.Label(leg, text=txt, fg=th.ACCENT, bg=th.PANEL, font=th.UI_S, cursor="hand2", padx=8)
            lk.bind("<Button-1>", lambda e, c=cmd: c())
            leg.add(lk)
        # mapa em cima, tabela embaixo (divisória ajustável)
        vp = self.vp = ttk.Panedwindow(mf, orient="vertical")
        vp.pack(fill="both", expand=True)
        self._sash_done = False
        vp.bind("<Configure>", lambda e: self._init_sash(), add="+")
        mapf = tk.Frame(vp, bg=th.PANEL)
        vp.add(mapf, weight=3)
        tabf = tk.Frame(vp, bg=th.PANEL)
        vp.add(tabf, weight=1)
        self.map_info = _lbl(mapf, "Escolha um personagem à direita e clique num ponto (ou no chão: ponto novo). Arraste "
                                   "um ponto para mudar o lugar. Roda = zoom · botão direito = mais opções.",
                             "dim", th.UI_XS, wraplength=th.px(700))
        self.map_info.pack(side="bottom", fill="x", padx=6, pady=(0, 2))
        self.mapc = automap_ui.MapCanvas(mapf, on_click=self._map_click, on_menu=self._map_menu,
                                         on_double=self._map_double, on_drop=self._map_drop)
        self.mapc.configure(height=th.px(260))
        self.mapc.pack(fill="both", expand=True, padx=6, pady=4)
        _autowrap(_lbl(tabf, "INIMIGOS DA MISSÃO  (Ctrl/Shift = vários; Delete = remover)", "dim", th.UI_XS)).pack(
            fill="x", padx=6, pady=(4, 2))
        self.slot_lbl = _lbl(tabf, "", "dim", th.UI_XS, wraplength=th.px(700))
        self.slot_lbl.pack(side="bottom", fill="x", padx=6, pady=(0, 4))
        cols = ("char", "count", "flags")
        sf, self.st = _tree(tabf, cols, ("NPC", "Qtd", "Marcações"), (170, 40, 260), stretch=("flags",),
                            show="tree headings", mode="extended")
        self.st.configure(height=4)
        self.st.heading("#0", text="Slot")
        self.st.column("#0", width=th.px(55))
        self.st.tag_configure("boss", foreground=th.AMBER)
        self.st.tag_configure("off", foreground=th.FAINT)
        self.st.tag_configure("bad", foreground=th.ERR_SOFT)
        self.st.bind("<<TreeviewSelect>>", lambda e: self._spawn_picked())
        self.st.bind("<Delete>", lambda e: self.spawn_del())
        sf.pack(fill="both", expand=True, padx=6)
        self._map_zone = None
        # ---- personagem + campos do inimigo selecionado (direita)
        rf = tk.Frame(pw, bg=th.PANEL, width=th.px(360))
        rf.pack_propagate(False)
        pw.add(rf, weight=0)
        _lbl(rf, "PERSONAGEM PARA COLOCAR", "dim", th.UI_XS).pack(fill="x", padx=8, pady=(6, 2))
        self.npc_q = tk.StringVar()
        th.SearchEntry(rf, self.npc_q, "Buscar NPC...", bg=th.BG).pack(fill="x", padx=8)
        self.npc_q.trace_add("write", lambda *a: self._fill_npcs())
        self.chosen = None
        # rodapé (de baixo para cima): botões, marcações, campos, escolhido
        fl = th.Flow(rf)
        fl.pack(side="bottom", fill="x", padx=8, pady=(4, 8))
        fl.add(th.Button(fl, text="Gravar campos", style="Accent.TButton", command=self.spawn_save))
        fl.add(th.Button(fl, text="Trocar pelo escolhido", command=self.spawn_swap))
        fl.add(th.Button(fl, text="Duplicar", command=self.spawn_dup))
        fl.add(th.Button(fl, text="Remover", command=self.spawn_del))
        self.flags = {}
        ff = th.Flow(rf, gap=2)  # as marcações ficam recolhidas: sem isso a lista de NPCs some em telas de 768 px
        flag_btn = th.Button(rf, text="Marcações ▸", command=lambda: toggle_flags())
        flag_btn.pack(side="bottom", anchor="w", padx=8, pady=(2, 2))

        def toggle_flags():
            if ff.winfo_manager():
                ff.pack_forget()
                flag_btn.configure(text="Marcações ▸")
            else:
                ff.pack(side="bottom", fill="x", padx=8, after=flag_btn)
                flag_btn.configure(text="Marcações ▾")
        for k, lab in (("villain", "chefe"), ("disabled", "desligado"), ("neutral", "neutro"), ("smart", "smart"),
                       ("nograb", "não agarra"), ("undying", "não morre"), ("damagereduction25", "-25% dano"),
                       ("damagereduction50", "-50% dano"), ("damagereduction75", "-75% dano")):
            self.flags[k] = tk.BooleanVar()
            ff.add(th.Check(ff, text=lab, variable=self.flags[k]))
        ed = tk.Frame(rf, bg=th.PANEL)
        ed.pack(side="bottom", fill="x", padx=8, pady=4)
        self.sv = {}
        for i, (k, lab) in enumerate((("slot", "Slot"), ("count", "Qtd"), ("aggressionlevel", "Agressão"),
                                      ("delaymin", "Espera"), ("delaymax", "até"), ("level", "Nível"))):
            r, c = divmod(i, 3)
            _lbl(ed, lab, "dim", th.UI_S).grid(row=r, column=c * 2, sticky="w", pady=2)
            self.sv[k] = tk.StringVar()
            ttk.Entry(ed, textvariable=self.sv[k], width=5).grid(row=r, column=c * 2 + 1, sticky="w", padx=(2, 8))
        self.chosen_lbl = _lbl(rf, "Escolhido: nenhum", "accent", th.UI_S, wraplength=th.px(340))
        self.chosen_lbl.pack(side="bottom", fill="x", padx=8, pady=(2, 2))
        lf = tk.Frame(rf, bg=th.PANEL)
        lf.pack(fill="both", expand=True, padx=8, pady=(2, 0))
        self.npc_lb = tk.Listbox(lf, bg=th.BG, fg=th.FG, selectbackground=th.ACCENT, selectforeground=th.BG,
                                 highlightthickness=0, borderwidth=0, font=th.UI_S, exportselection=False,
                                 activestyle="none")
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.npc_lb.yview)
        self.npc_lb.configure(yscrollcommand=sb.set)
        self.npc_lb.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.npc_lb.bind("<<ListboxSelect>>", lambda e: self._npc_pick())
        self.npc_lb.bind("<Double-1>", lambda e: self.spawn_swap())
        self._fill_npcs()

    def _init_sash(self):
        """Na primeira vez que a aba aparece: o mapa fica com ~2/3 da altura (a divisória pode ser arrastada)."""
        h = self.vp.winfo_height()
        if self._sash_done or h < 200:
            return
        self._sash_done = True
        self.after_idle(lambda: (self.vp.sashpos(0, int(h * 0.64)), self.fill_map(fit=True)))

    # ---- lista de personagens
    def _fill_npcs(self):
        q = self.npc_q.get().strip().lower()
        self._npc_shown = [(d, n) for d, n in self.npc_items if not q or q in f"{d} {n}".lower()]
        self.npc_lb.delete(0, "end")
        for d, n in self._npc_shown:
            self.npc_lb.insert("end", f"{d}   ({n})" if d.lower() != n.lower() else n)
        self._show_chosen()

    def _show_chosen(self):
        if not self.chosen:
            self.chosen_lbl.configure(text="Escolhido: nenhum  (clique num nome acima)")
            return
        i = next((k for k, (_d, n) in enumerate(self._npc_shown) if n.lower() == self.chosen.lower()), -1)
        self.npc_lb.selection_clear(0, "end")
        if i >= 0:
            self.npc_lb.selection_set(i)
            self.npc_lb.see(i)
        st = self.npcs.get(self.chosen.lower())
        extra = f"  ·  {st.get('charactername')}" if st is not None and st.get("charactername") else ""
        self.chosen_lbl.configure(text=f"Escolhido: {self.chosen}{extra}")

    def _npc_pick(self):
        s = self.npc_lb.curselection()
        if s:
            self.chosen = self._npc_shown[s[0]][1]
            self._show_chosen()

    def _npc_choice(self):
        return self.chosen

    # ---- arena (pontos) em edição
    def _arena(self):
        a = core.arena_of(self.root_node, self.cur.get("arena") or "") if self.cur is not None else None
        return a, (a.get("zone") if a is not None else "")

    def _roots(self, load: bool = True) -> dict:
        _a, zone = self._arena()
        if not zone:
            return {}
        if zone not in self.arena_roots and load:
            from . import arena
            self.arena_roots[zone] = arena.load_roots(self.proj, zone)
        return self.arena_roots.get(zone, {})

    def _info(self):
        _a, zone = self._arena()
        if not zone:
            return {"slots": {}, "pos": {}, "starts": [], "hero_scripts": [], "map": None}
        rs = self.arena_roots.get(zone)
        return core.arena_info(self.proj, zone, next(iter(rs.values())) if rs else None)

    def _zam(self, zone):
        import automap
        na = self.pending_arena
        if na and na["zone"] == zone:
            return na.get("zam")
        return automap.find(self.proj.root, zone)

    def map_textures(self):
        import maptex
        _a, zone = self._arena()
        na = self.pending_arena
        src = na["src_zone"] if na and na["zone"] == zone else zone
        if not src:
            return self.status("Escolha uma missão.", "warn")
        maptex.open_map_textures(self.host, src, self)

    # ---- tabela
    def fill_spawn(self):
        t = self.st
        t.delete(*t.get_children())
        if self.cur is None:
            return
        slots = self._info()["slots"]
        for i, s in enumerate(core.spawners(self.cur)):
            flags = [k for k in core.SPAWNER_FLAGS if s.get(k) == "true" and k != "levelset"]
            ch = s.get("character") or ""
            tags = ("bad",) if ch.lower() not in self.npcs else ("boss",) if s.get("villain") == "true" else \
                ("off",) if s.get("disabled") == "true" else ()
            dl = s.get("delaymin") or ""
            dl = dl if s.get("delaymax") in (None, dl) else f"{dl}-{s.get('delaymax')}"
            extra = [f"espera {dl}s"] if dl else []
            extra += [f"nível {s.get('level')}"] if s.get("level") else []
            t.insert("", "end", iid=str(i), text=s.get("slot") or "?", tags=tags,
                     values=(ch, s.get("count") or "1", ", ".join(flags + extra)))
        used = {s.get("slot") for s in core.spawners(self.cur)}
        free = [str(n) for n in sorted(slots) if str(n) not in used]
        self.slot_lbl.configure(text=f"Arena com {len(slots)} slots" + (f"  ·  livres: {', '.join(free[:20])}"
                                                                        + ("..." if len(free) > 20 else "") if free else "") +
                                ("" if slots else "  (mapa da arena não está no mod: slots não conferidos)"))
        self.fill_map()

    def _sel_spawn(self):
        return [core.spawners(self.cur)[int(i)] for i in self.st.selection()] if self.cur is not None else []

    def _spawn_picked(self):
        sel = self._sel_spawn()
        self.mapc.select({s.get("slot") for s in sel})
        if not sel:
            return
        s = sel[0]
        ch = s.get("character") or ""
        if ch.lower() in self.npcs:
            self.chosen = self.npcs[ch.lower()].get("name")
            self._show_chosen()
        for k in self.sv:
            self.sv[k].set(s.get(k) or "")
        for k, var in self.flags.items():
            var.set(s.get(k) == "true")

    def spawn_save(self):
        sel = self._sel_spawn()
        if len(sel) != 1:
            return self.status("Selecione um inimigo (um só) para gravar os campos.", "warn")
        s = sel[0]
        ch = self._npc_choice()
        if ch:
            s.set("character", ch)
        for k, var in self.sv.items():
            v = var.get().strip()
            if v and not v.lstrip("-").replace(".", "", 1).isdigit():
                return self.status(f"{k}: use um número", "warn")
            if v:
                s.set(k, v)
            else:
                s.attrs[:] = [a for a in s.attrs if a[0] != k]
        if self.sv["level"].get().strip():
            s.set("levelset", "true")
        for k, var in self.flags.items():
            if var.get():
                s.set(k, "true")
            else:
                s.attrs[:] = [a for a in s.attrs if a[0] != k]
        core.sort_attrs(s)
        keep = self.st.selection()
        self.fill_spawn()
        self.st.selection_set(keep)
        self.changed()

    def spawn_swap(self):
        ch = self._npc_choice()
        sel = self._sel_spawn()
        if not ch or not sel:
            return self.status("Escolha o personagem e selecione os inimigos (Ctrl/Shift para vários).", "warn")
        keep = self.st.selection()
        for s in sel:
            s.set("character", ch)
            core.sort_attrs(s)
        self.fill_spawn()
        self.st.selection_set(keep)
        self.changed()
        self.status(f"{len(sel)} inimigo(s) -> {ch}. O pacote e a lista de personagens são refeitos ao aplicar.", "ok")

    def spawn_add(self, slot=None, ch=None):
        if self.cur is None:
            return None
        ch = ch or self._npc_choice() or (self.npc_items[0][1] if self.npc_items else "")
        if slot is None:
            used = {s.get("slot") for s in core.spawners(self.cur)}
            slot = next((str(n) for n in sorted(self._info()["slots"]) if str(n) not in used), "1")
        n = xmlb_node("SPAWNER", [["aggressionlevel", "2"], ["character", ch], ["count", "1"], ["delaymax", "10"],
                                  ["delaymin", "10"], ["slot", str(slot)]])
        pos = max([i for i, k in enumerate(self.cur.children) if k.name == "SPAWNER"] or [len(self.cur.children) - 1]) + 1
        self.cur.children.insert(pos, n)
        self.fill_spawn()
        iid = str(len(core.spawners(self.cur)) - 1)
        self.st.selection_set(iid)
        self.st.see(iid)
        self.changed()
        return n

    def spawn_dup(self):
        sel = self._sel_spawn()
        if not sel:
            return
        for s in sel:
            self.cur.children.insert(self.cur.children.index(s) + 1, s.clone())
        self.fill_spawn()
        self.changed()

    def spawn_del(self):
        sel = self._sel_spawn()
        if not sel:
            return
        if any(s.get("villain") == "true" for s in sel) and not messagebox.askyesno(
                "Remover", "Um dos selecionados é o chefe. Remover mesmo assim?", parent=self):
            return
        for s in sel:
            self.cur.children.remove(s)
        self.fill_spawn()
        self.changed()

    # ---- mapa
    def _map_names(self):
        self.mapc.show_labels = self.map_names.get()
        self.mapc.redraw()

    def fill_map(self, fit: bool = False):
        if self.cur is None:
            return
        _a, zone = self._arena()
        info = self._info()
        if zone != self._map_zone:
            zp = self._zam(zone) if zone else None
            self.mapc.load(zp, "" if zp else f"automaps/{zone}.zam não está no mod: só os pontos aparecem.")
            self._map_zone = zone
            fit = True
        by_slot: dict[str, list] = {}
        for i, s in enumerate(core.spawners(self.cur)):
            by_slot.setdefault(s.get("slot") or "?", []).append((i, s))
        marks = []
        for n, pts in sorted(info["pos"].items()):
            sps = by_slot.get(str(n), [])
            label = ""
            if not sps:
                kind = "empty"
            elif any(s.get("villain") == "true" for _i, s in sps):
                kind = "boss"
            elif all(s.get("disabled") == "true" for _i, s in sps):
                kind = "off"
            elif all(s.get("neutral") == "true" for _i, s in sps):
                kind = "neutral"
            else:
                kind = "enemy"
            if sps:
                names = {}
                for _i, s in sps:
                    nm = s.get("character") or "?"
                    names[nm] = names.get(nm, 0) + int(s.get("count") or 1)
                label = ", ".join(f"{k} ×{v}" for k, v in names.items())
            for x, y in pts[:1]:
                marks.append({"key": str(n), "x": x, "y": y, "kind": kind, "text": str(n), "label": label, "drag": True,
                              "tip": f"slot {n}: {label or 'livre'}", "spawners": [i for i, _s in sps]})
        for name, x, y in info["starts"]:
            marks.append({"key": "start:" + name, "x": x, "y": y, "kind": "start", "label": "início do time",
                          "drag": True, "tip": f"{name}: onde o time começa (arraste para mudar)"})
        self.mapc.set_markers(marks, keep_view=not fit)
        if fit:
            self.mapc._fit_pending = True
            self.mapc.redraw()

    def _describe_slot(self, m):
        ids = m.get("spawners", [])
        if not ids:
            return f"Slot {m['key']}: ninguém nasce aqui."
        L = []
        for i in ids:
            s = core.spawners(self.cur)[i]
            flags = [k for k in core.SPAWNER_FLAGS if s.get(k) == "true" and k != "levelset"]
            dl = s.get("delaymin")
            L.append(f"{s.get('character')} ×{s.get('count') or 1}" + (f", espera {dl}s" if dl else "") +
                     (f", nível {s.get('level')}" if s.get("level") else "") + (f" [{', '.join(flags)}]" if flags else ""))
        return f"Slot {m['key']}:  " + "   |   ".join(L)

    def _map_click(self, m, ev):
        if self.cur is None:
            return
        if m is not None and m["kind"] == "start":
            self.mapc.select([m["key"]])
            return self.map_info.configure(text="Onde o time (ou o herói da missão) começa. Arraste para mudar o lugar.")
        mode = self.map_mode.get()
        if mode == "pick":
            if m is None:
                self.mapc.select([])
                self.st.selection_set(())
                return
            self.st.selection_set([str(i) for i in m.get("spawners", [])])
            self.mapc.select([m["key"]])
            return self.map_info.configure(text=self._describe_slot(m))
        if mode == "place":
            ch = self._npc_choice()
            if not ch:
                return self.status("Escolha um personagem na lista à direita.", "warn")
            slot = m["key"] if m is not None else self._new_point(*self.mapc.to_world(ev.x, ev.y))
            if slot is None:
                return
            self.spawn_add(slot, ch)
            self.mapc.select([str(slot)])
            return self.status(f"{ch} no slot {slot}. Ajuste quantidade, espera e marcações à direita.", "ok")
        sel = self._sel_spawn()
        if not sel:
            return self.status("Selecione na tabela os inimigos que vão mudar de lugar.", "warn")
        slot = m["key"] if m is not None else self._new_point(*self.mapc.to_world(ev.x, ev.y))
        if slot is not None:
            self._map_move(sel, slot)

    def _new_point(self, x, y):
        """Ponto (slot) novo no mapa da arena. Devolve o número ou None."""
        from . import arena
        roots = self._roots()
        if not roots:
            self.status("O mapa desta arena não está no mod: não dá para criar pontos.", "warn")
            return None
        if self.mapc.map is not None and not arena.on_floor(self.mapc.map, x, y) and not messagebox.askyesno(
                "Ponto novo", "Esse lugar está fora do piso do minimapa (parede ou vazio). Criar o ponto mesmo assim?",
                parent=self):
            return None
        first = next(iter(roots.values()))
        n = arena.add_slot(roots, x, y, arena.nearby_z(first, x, y))
        self.changed()
        return str(n)

    def _map_drop(self, m, x, y):
        from . import arena
        if self.cur is None:
            return
        roots = self._roots()
        if not roots:
            return self.status("O mapa desta arena não está no mod: não dá para mover pontos.", "warn")
        first = next(iter(roots.values()))
        if m["kind"] == "start":
            name = m["key"][len("start:"):]
            what = "início do time"
        else:
            name = arena.slot_names(first).get(int(m["key"]))
            what = f"slot {m['key']}"
            a, _z = self._arena()
            others = arena.courses_using_slot(self.root_node, a.get("title"), int(m["key"]), self.orig_name)
            if others and not messagebox.askyesno(
                    "Mover ponto", f"O slot {m['key']} também é usado por {', '.join(others)} (mesma arena). "
                                   "Mover muda o lugar nessas missões também. Continuar?", parent=self):
                return
        if not name:
            return
        if self.mapc.map is not None and not arena.on_floor(self.mapc.map, x, y) and not messagebox.askyesno(
                "Mover ponto", "Esse lugar está fora do piso do minimapa. Mover mesmo assim?", parent=self):
            return
        if arena.move_point(roots, name, x, y, arena.nearby_z(first, x, y)):
            self.changed()
            self.fill_map()
            self.status(f"{what} movido. O mapa da arena é gravado junto ao aplicar.", "ok")

    def _map_double(self, m):
        if m.get("spawners"):
            self.st.selection_set([str(i) for i in m["spawners"]])
            self.st.see(str(m["spawners"][0]))

    def _map_menu(self, m, ev):
        if self.cur is None:
            return
        sel = self._sel_spawn()
        ch = self._npc_choice()
        menu = tk.Menu(self, tearoff=0)
        if m is None:
            x, y = self.mapc.to_world(ev.x, ev.y)
            if ch:
                menu.add_command(label=f"Colocar {ch} aqui (ponto novo)",
                                 command=lambda: (s := self._new_point(x, y)) and self.spawn_add(s, ch))
            if sel:
                menu.add_command(label=f"Mover os {len(sel)} selecionado(s) para cá (ponto novo)",
                                 command=lambda: (s := self._new_point(x, y)) and self._map_move(sel, s))
            menu.add_command(label="Ponto vazio aqui", command=lambda: self._new_point(x, y) and self.fill_spawn())
            info = self._info()
            if info["starts"]:
                menu.add_separator()
                menu.add_command(label="O time começa aqui", command=lambda: self._move_start(x, y))
        elif m["kind"] == "start":
            return
        else:
            if ch:
                menu.add_command(label=f"Colocar {ch} no slot {m['key']}", command=lambda: self.spawn_add(m["key"], ch))
            if sel:
                menu.add_command(label=f"Mover os {len(sel)} selecionado(s) para o slot {m['key']}",
                                 command=lambda: self._map_move(sel, m["key"]))
            menu.add_separator()
            menu.add_command(label=f"Apagar o ponto {m['key']}", command=lambda: self._del_point(m))
        menu.tk_popup(ev.x_root, ev.y_root)

    def _move_start(self, x, y):
        from . import arena
        roots = self._roots()
        if not roots:
            return
        first = next(iter(roots.values()))
        name = arena.team_start(first)
        if name and arena.move_point(roots, name, x, y, arena.nearby_z(first, x, y)):
            self.changed()
            self.fill_map()

    def _del_point(self, m):
        from . import arena
        n = int(m["key"])
        if m.get("spawners"):
            return self.status(f"O slot {n} tem inimigos desta missão: mova ou remova-os antes.", "warn")
        a, _z = self._arena()
        others = arena.courses_using_slot(self.root_node, a.get("title"), n, self.orig_name)
        if others:
            return self.status(f"O slot {n} é usado por {', '.join(others)} (mesma arena): não apaguei.", "warn")
        if arena.remove_slot(self._roots(), n):
            self.changed()
            self.fill_spawn()

    def _map_move(self, sel, slot):
        keep = self.st.selection()
        for s in sel:
            s.set("slot", str(slot))
            core.sort_attrs(s)
        self.fill_spawn()
        self.st.selection_set(keep)
        self.changed()
        self.status(f"{len(sel)} inimigo(s) agora nascem no slot {slot}.", "ok")
        return True

    # ---- arena nova a partir de um mapa
    def new_arena(self, src_zone=None):
        """Diálogo: escolher qualquer mapa com minimapa e montar uma arena com ele (não grava; vai junto no Aplicar)."""
        from . import arena
        import automap_ui
        if self.cur is None:
            return self.status("Escolha ou crie uma missão primeiro.", "warn")
        maps = arena.minimap_maps(self.proj)
        if not maps:
            return messagebox.showinfo("Arena nova", "Nenhum mapa com minimapa no mod.", parent=self)
        d = tk.Toplevel(self)
        d.title("Arena nova a partir de um mapa")
        d.configure(bg=th.PANEL)
        d.transient(self)
        extras.fit(d, 980, 720)
        _lbl(d, "Qualquer mapa com minimapa vira arena. O módulo copia o mapa para maps/sim/, tira as coisas da história "
                "(spawners, saídas, discos, gatilhos de script, conversas) e transforma o lugar de cada inimigo da "
                "história num slot. Os pontos podem ser mudados depois, no mapa da aba Inimigos e mapa.",
             "dim", th.UI_S, wraplength=th.px(940)).pack(fill="x", padx=14, pady=(12, 6))
        g = tk.Frame(d, bg=th.PANEL)
        g.pack(fill="x", padx=14)
        _lbl(g, "Mapa:").grid(row=0, column=0, sticky="w", pady=3)
        labels = [f"{m['group']}  ·  {m['title']}   [{m['zone']}]" for m in maps]
        cb = extras.SearchCombo(g, values=labels, width=70)
        cb.grid(row=0, column=1, columnspan=3, sticky="w", padx=8)
        key_v, title_v = tk.StringVar(), tk.StringVar()
        _lbl(g, "Nome (arquivo):").grid(row=1, column=0, sticky="w", pady=3)
        ttk.Entry(g, textvariable=key_v, width=24).grid(row=1, column=1, sticky="w", padx=8)
        _lbl(g, "Título da arena:").grid(row=1, column=2, sticky="w", pady=3)
        ttk.Entry(g, textvariable=title_v, width=28).grid(row=1, column=3, sticky="w", padx=8)
        info = _lbl(d, "", "dim", th.UI_S, wraplength=th.px(940))
        info.pack(fill="x", padx=14, pady=(6, 0))
        mc = automap_ui.MapCanvas(d)
        mc.pack(fill="both", expand=True, padx=14, pady=6)
        state = {}

        def preview(*_a):
            i = cb.current()
            if i < 0:
                return
            m = maps[i]
            if state.get("zone") != m["zone"]:  # mapa trocado: sugere nome e título livres de novo
                state["zone"] = m["zone"]
                if not key_v.get() or state.get("auto_key") == key_v.get():
                    state["auto_key"] = arena.free_key(self.proj, m["zone"])
                    key_v.set(state["auto_key"])
                if not title_v.get() or state.get("auto_title") == title_v.get():
                    place = m["title"].split("·")[-1].strip() if "·" in m["title"] else m["zone"].split("/")[-1]
                    state["auto_title"] = arena.free_title(self.root_node, place)
                    title_v.set(state["auto_title"])
            try:  # prévia com nome que com certeza está livre; o nome escolhido é conferido à parte
                na = arena.new_arena(self.proj, self.root_node, m["zone"], arena.free_key(self.proj, m["zone"]),
                                     arena.free_title(self.root_node, "prévia"))
            except Exception as e:  # noqa: BLE001
                return info.configure(text=f"{e}", fg=th.WARN_SOFT)
            problem = arena.name_problem(self.proj, self.root_node, key_v.get(), title_v.get())
            r = next(v for p, v in na["changes"].items() if p.endswith(".engb"))
            ai = core.arena_info(self.proj, na["zone"], r)
            mc.load(na.get("zam"))
            mk = [{"key": str(n), "x": pts[0][0], "y": pts[0][1], "kind": "empty", "text": str(n)}
                  for n, pts in ai["pos"].items()]
            mk += [{"key": "s:" + nm, "x": x, "y": y, "kind": "start", "label": "início do time"} for nm, x, y in ai["starts"]]
            mc.set_markers(mk, keep_view=False)
            info.configure(text="\n".join(na["lines"][1:3]) + (f"\n{problem}" if problem else ""),
                           fg=th.WARN_SOFT if problem else th.DIM)

        def name_check(*_a):
            if cb.current() >= 0:
                problem = arena.name_problem(self.proj, self.root_node, key_v.get(), title_v.get())
                base = info.cget("text").split("\n")[:2]
                info.configure(text="\n".join(base + ([problem] if problem else [])),
                               fg=th.WARN_SOFT if problem else th.DIM)
        cb.bind("<<ComboboxSelected>>", lambda e: d.after_idle(preview), add="+")
        key_v.trace_add("write", name_check)
        title_v.trace_add("write", name_check)
        if src_zone:
            i = next((k for k, m in enumerate(maps) if m["zone"].lower() == src_zone.lower()), -1)
            if i >= 0:
                cb.current(i)
                d.after(100, preview)
        res = {}

        def ok():
            res.update(i=cb.current(), key=key_v.get().strip(), title=title_v.get().strip())
            d.destroy()
        row = tk.Frame(d, bg=th.PANEL)
        row.pack(fill="x", padx=14, pady=(0, 12))
        th.Button(row, text="Cancelar", command=d.destroy).pack(side="right")
        th.Button(row, text="Usar esta arena na missão", style="Accent.TButton", command=ok).pack(side="right", padx=8)
        d.grab_set()
        self.wait_window(d)
        if not res or res["i"] < 0:
            return
        try:
            na = arena.new_arena(self.proj, self.root_node, maps[res["i"]]["zone"], res["key"], res["title"])
        except Exception as e:  # noqa: BLE001
            import crashlog
            crashlog.log_exception("Simulations: Arena nova", e)
            return messagebox.showerror("Arena nova", str(e), parent=self)
        self._use_new_arena(na)

    def _use_new_arena(self, na):
        old = self.pending_arena
        if old is not None:  # uma arena nova por vez: a anterior (não gravada) sai
            self.root_node.children[:] = [k for k in self.root_node.children if k is not old["arena"]]
            self.arena_roots.pop(old["zone"], None)
        na["src_zone"] = na.get("src_zone") or ""
        self.pending_arena = na
        self.root_node.children.append(na["arena"])
        self.arena_roots[na["zone"]] = {p: na["changes"][p] for p in na["map_roots"]}
        self.arena_cb.configure(values=[a.get("title") for a in core.arenas(self.root_node)])
        self.cur.set("arena", na["arena"].get("title"))
        core.sort_attrs(self.cur)
        # inimigos em slots que não existem na arena nova vão para os primeiros slots livres
        slots = sorted(self._info()["slots"])
        moved = 0
        for i, s in enumerate(core.spawners(self.cur)):
            sl = s.get("slot") or ""
            if slots and (not sl.lstrip("-").isdigit() or int(sl) not in slots):
                s.set("slot", str(slots[i % len(slots)]))
                moved += 1
        self.show()
        self.changed()
        self.nb.select(self.t_spawn)
        self.status(f"Arena '{na['arena'].get('title')}' montada ({len(slots)} slots" +
                    (f"; {moved} inimigo(s) foram para slots da arena nova" if moved else "") +
                    "). Ela é gravada junto com a missão ao aplicar.", "ok")

    # ================================================================== falas
    def _build_talk(self):
        f = self.t_talk
        _lbl(f, "Conversas da missão. intro = abertura, villain = quando o chefe aparece, epilogue = fim; 'extra' são as "
                "que scripts da arena disparam (precache). Abra no editor de Diálogos para escrever em formato de roteiro, "
                "trocar quem fala, pôr retrato e voz.", "dim", th.UI_S, wraplength=th.px(900)).pack(fill="x", padx=12, pady=(10, 4))
        tf, self.tt = _tree(f, ("file", "who"), ("Arquivo", "Quem fala"), (300, 300), stretch=("who",))
        self.tt.heading("#0", text="Papel")
        self.tt.column("#0", width=th.px(90))
        self.tt.tag_configure("bad", foreground=th.WARN_SOFT)
        tf.pack(fill="both", expand=True, padx=12)
        self.tt.bind("<Double-1>", lambda e: self.open_talk())
        fl = th.Flow(f)
        fl.pack(fill="x", padx=12, pady=8)
        fl.add(th.Button(fl, text="Abrir no Diálogos", style="Accent.TButton", command=self.open_talk))
        self.talk_lbl = _lbl(f, "", "dim", th.UI_S, wraplength=th.px(900))
        self.talk_lbl.pack(fill="x", padx=12, pady=(0, 8))

    def fill_talk(self):
        t = self.tt
        t.delete(*t.get_children())
        if self.cur is None:
            return
        from dialogos import roteiro
        import xmlb
        made = set((self.new_files or {}).get("conv_map", {}).values())
        for i, (role, f) in enumerate(core.conversations_of(self.cur)):
            p = core.conv_path(self.proj, f)
            who = ""
            if p:
                try:
                    who = ", ".join(sorted(roteiro.speakers(xmlb.load_file(p)), key=str.lower))
                except Exception:
                    who = "?"
            elif f in made:
                who = "(é criada ao aplicar)"
            t.insert("", "end", iid=str(i), text=role, values=(f, who.replace("BLANK, ", "").replace(", BLANK", "")),
                     tags=() if p or f in made else ("bad",))
        self.talk_lbl.configure(text=f"Banco de som das falas: {core.soundfile(self.cur) or '-'} "
                                     "(as vozes novas importadas no Diálogos vão para o banco desta missão).")

    def open_talk(self):
        sel = self.tt.selection()
        if not sel or self.cur is None:
            return
        f = core.conversations_of(self.cur)[int(sel[0])][1]
        if not core.conv_path(self.proj, f):
            return self.status("Essa conversa ainda não existe: aplique a missão nova primeiro.", "warn")
        try:
            if hasattr(self.host, "dialogos"):
                self.host.dialogos(conversation=f)
            else:
                import dialogos
                dialogos.open_dialogos(self.host, conversation=f)
        except Exception as e:
            self.status(f"Não consegui abrir o Diálogos: {e}", "warn")

    # ================================================================== disco
    def _build_disc(self):
        f = self.t_disc
        _lbl(f, "Discos do simulador nos mapas da história. Pegar o disco libera a missão "
                "(actscript loadSimulatorComicMission('CM...')).", "dim", th.UI_S, wraplength=th.px(900)
             ).pack(fill="x", padx=12, pady=(10, 4))
        df, self.dt = _tree(f, ("ent", "course", "id"), ("Entidade", "Libera a missão", "idnum"), (180, 160, 60),
                            stretch=("course",))
        self.dt.heading("#0", text="Mapa")
        self.dt.column("#0", width=th.px(200))
        self.dt.tag_configure("mine", foreground=th.ACCENT)
        self.dt.tag_configure("bad", foreground=th.WARN_SOFT)
        df.pack(fill="both", expand=True, padx=12)
        fl = th.Flow(f)
        fl.pack(fill="x", padx=12, pady=8)
        fl.add(th.Button(fl, text="Este disco passa a liberar esta missão", style="Accent.TButton", command=self.disc_retarget))
        fl.add(th.Button(fl, text="Disco novo ao lado deste (experimental)", command=self.disc_dup))
        self.disc_lbl = _lbl(f, "", "dim", th.UI_S, wraplength=th.px(900))
        self.disc_lbl.pack(fill="x", padx=12, pady=(0, 8))

    def fill_disc(self):
        t = self.dt
        t.delete(*t.get_children())
        names = {(c.get("name") or "").lower() for c in core.courses(self.root_node)}
        me = (self.cur.get("name") or "").lower() if self.cur is not None else ""
        self.disc_list = core.discs(self.proj)
        for i, d in enumerate(self.disc_list):
            tags = ("mine",) if d["course"].lower() == me else ("bad",) if d["course"].lower() not in names else ()
            t.insert("", "end", iid=str(i), text=d["map"], values=(d["entity"], d["course"] +
                     ("" if d["course"].lower() in names else "  (não existe)"), d["idnum"] or ""), tags=tags)
        self.disc_lbl.configure(text="Azul = discos desta missão. Amarelo = disco que chama uma missão que não existe. "
                                     "Trocar o alvo é o jeito mais seguro (o disco já funciona naquele mapa).")

    def _sel_disc(self):
        s = self.dt.selection()
        return self.disc_list[int(s[0])] if s else None

    def _disc_apply(self, changes, label):
        if self.dirty or not self.orig_name:
            return messagebox.showwarning("Disco", "Aplique a missão antes de mexer nos discos.", parent=self)
        txt = "\n".join(self.proj.rel(p) for p in changes)
        if not changes or not extras.confirm_plan(self, "Disco", f"{label}\n\nARQUIVOS:\n{txt}", "Gravar"):
            return
        try:
            core.apply(self.proj, changes, [], label)
        except Exception as e:
            import crashlog
            crashlog.log_exception("Simulations: Disco", e)
            return messagebox.showerror("Disco", f"Nada foi gravado: {e}", parent=self)
        if hasattr(self.host, "editors"):
            try:
                extras.reload_tabs(self.host, list(changes))
            except Exception:
                pass
        self.fill_disc()
        self.fill_hist()
        self.refresh_status()
        self.status(label + " (gravado, com backup).", "ok")

    def disc_retarget(self):
        d = self._sel_disc()
        if not d or self.cur is None:
            return self.status("Selecione um disco.", "warn")
        new = self.cur.get("name")
        if not messagebox.askyesno("Disco", f"O disco {d['entity']} ({d['map']}) libera {d['course']}.\n\n"
                                   f"Passar a liberar {new}? A missão {d['course']} fica sem esse disco.", parent=self):
            return
        self._disc_apply(core.retarget_disc(self.proj, d, new), f"disco {d['entity']}: {d['course']} -> {new}")

    def disc_dup(self):
        d = self._sel_disc()
        if not d or self.cur is None:
            return self.status("Selecione o disco que serve de modelo (o novo fica ao lado dele).", "warn")
        try:
            name, ch = core.duplicate_disc(self.proj, d, self.cur.get("name"))
        except Exception as e:
            return messagebox.showerror("Disco", str(e), parent=self)
        self._disc_apply(ch, f"disco novo {name} em {d['map']} libera {self.cur.get('name')} (experimental)")

    # ================================================================== prévia / aplicar
    def _build_prev(self):
        self.prev = extras._text(self.t_prev)
        self.prev.pack(fill="both", expand=True, padx=12, pady=12)

    def _tab(self):
        if self.nb.select() == str(self.t_spawn):
            self.after(30, lambda: self.fill_map(fit=True))
        elif self.nb.select() in (str(self.t_obj), str(self.t_cat)):
            self.fill_obj()
        elif self.nb.select() == str(self.t_prev):
            self.preview()
        elif self.nb.select() == str(self.t_hist):
            self.fill_hist()

    def plan(self):
        if self.cur is None:
            return None
        return core.build_plan(self.proj, self.root_node, self.cur, self.orig_name, self.new_files,
                               {"arena": self.pending_arena, "roots": self.arena_roots})

    def preview(self):
        p = self.plan()
        extras.show_plan(self.prev, p.text() if p else "Escolha uma missão.")
        return p

    def apply(self):
        p = self.plan()
        if p is None:
            return
        if not p.ok:
            self.nb.select(self.t_prev)
            self.preview()
            return self.status("Há erros: veja a Prévia.", "err")
        if not extras.confirm_plan(self, "Aplicar missão", p.text(), "Aplicar e gravar"):
            return
        try:
            core.apply(self.proj, p.changes, p.copies, ("nova " if not self.orig_name else "") + p.name)
        except Exception as e:
            import crashlog
            crashlog.log_exception("Simulations: Aplicar", e)
            return messagebox.showerror("Aplicar", f"Nada foi gravado: {e}", parent=self)
        if hasattr(self.host, "editors"):
            try:
                extras.reload_tabs(self.host, list(p.changes))
            except Exception:
                pass
        name = p.name
        self.pending_arena = None
        core._ARENA.clear()
        self.root_node = core.load_sim(self.proj)
        self.arena_cb.configure(values=[a.get("title") for a in core.arenas(self.root_node)])
        self.open(name)
        self.fill_list(name)
        self.fill_hist()
        self.status(f"{name} gravada ({len(p.changes) + len(p.copies)} arquivos, com backup).", "ok")

    # ================================================================== nova simulation
    def new_sim(self):
        if self.dirty and not messagebox.askyesno("Simulations", "Descartar as alterações não gravadas?", parent=self):
            return
        src = self.cur if self.cur is not None else (core.courses(self.root_node) or [None])[0]
        if src is None:
            return
        src = core.course(self.root_node, src.get("name")) or src
        d = tk.Toplevel(self)
        d.title("Nova simulation")
        d.configure(bg=th.PANEL)
        d.transient(self)
        _lbl(d, "Copia uma missão parecida (arena, inimigos, conversas e som) e você ajusta depois.", "dim", th.UI_S
             ).pack(fill="x", padx=14, pady=(14, 6))
        g = tk.Frame(d, bg=th.PANEL)
        g.pack(fill="x", padx=14)
        _lbl(g, "Copiar de:").grid(row=0, column=0, sticky="w", pady=3)
        names = [f"{c.get('title')}   ({c.get('name')})" for c in core.courses(self.root_node)]
        src_cb = extras.SearchCombo(g, values=names, width=44)
        src_cb.grid(row=0, column=1, sticky="w", padx=8)
        src_cb.current([c.get("name") for c in core.courses(self.root_node)].index(src.get("name")))
        from . import objetivos as ob
        goal = _lbl(d, "", "dim", th.UI_S, wraplength=th.px(560))

        def show_goal(*_a):
            i = src_cb.current()
            if i < 0:
                return
            c0 = core.courses(self.root_node)[i]
            try:
                o = ob.objective(self.proj, self.root_node, c0)
                goal.configure(text="Objetivo: " + "; ".join(t for k, t in o["tags"] if k not in ("time", "hero_scene"))
                               + (f"\n{o['note']}" if o["note"] else ""))
            except Exception:  # noqa: BLE001
                goal.configure(text="")
        src_cb.bind("<<ComboboxSelected>>", lambda e: d.after_idle(show_goal), add="+")
        d.after(50, show_goal)
        _lbl(g, "Herói:").grid(row=1, column=0, sticky="w", pady=3)
        hero_cb = extras.SearchCombo(g, values=["(nenhum: missão de vilão)"] + [f"{dd}   ({n})" for dd, n in self.hero_items],
                                     width=44)
        hero_cb.grid(row=1, column=1, sticky="w", padx=8)
        name_v, folder_v = tk.StringVar(), tk.StringVar()
        _lbl(g, "Nome (id):").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Entry(g, textvariable=name_v, width=24).grid(row=2, column=1, sticky="w", padx=8)
        _lbl(g, "Pasta das falas:").grid(row=3, column=0, sticky="w", pady=3)
        ttk.Entry(g, textvariable=folder_v, width=24).grid(row=3, column=1, sticky="w", padx=8)
        _lbl(g, "conversations/sim/<pasta>/", "dim", th.UI_XS).grid(row=3, column=2, sticky="w")
        _lbl(g, "Arena:").grid(row=4, column=0, sticky="w", pady=3)
        arena_titles = [a.get("title") for a in core.arenas(self.root_node)]
        OTHER = "Outro mapa (qualquer um com minimapa)..."
        arena_cb = ttk.Combobox(g, state="readonly", width=42, values=["(a mesma da missão copiada)"] + arena_titles + [OTHER])
        arena_cb.current(0)
        arena_cb.grid(row=4, column=1, sticky="w", padx=8)

        def hero_changed():
            i = hero_cb.current()
            if i > 0:
                n = self.hero_items[i - 1][1]
                name_v.set("CM" + n.upper())
                folder_v.set(n.lower())
        hero_cb.bind("<<ComboboxSelected>>", lambda e: d.after_idle(hero_changed), add="+")
        res = {}

        def ok():
            res.update(src=src_cb.current(), hero=hero_cb.current(), name=name_v.get().strip(), folder=folder_v.get().strip(),
                       arena=arena_cb.get())
            d.destroy()
        goal.pack(fill="x", padx=14, pady=(6, 0))
        _lbl(d, "Se o herói novo for outro, depois use a aba Objetivo para as regras e falas da arena valerem para ele.",
             "dim", th.UI_XS, wraplength=th.px(560)).pack(fill="x", padx=14, pady=(4, 0))
        row = tk.Frame(d, bg=th.PANEL)
        row.pack(fill="x", padx=14, pady=12)
        th.Button(row, text="Cancelar", command=d.destroy).pack(side="right")
        th.Button(row, text="Criar (prévia)", style="Accent.TButton", command=ok).pack(side="right", padx=8)
        d.grab_set()
        self.wait_window(d)
        if not res or res["src"] < 0 or not res["name"]:
            return
        base = core.courses(self.root_node)[res["src"]]
        try:
            c, nf = core.new_from(self.proj, self.root_node, base, res["name"], res["folder"] or res["name"][2:])
        except Exception as e:
            import crashlog
            crashlog.log_exception("Simulations: Nova simulation", e)
            return messagebox.showerror("Nova simulation", str(e), parent=self)
        if res["hero"] > 0:
            n = self.hero_items[res["hero"] - 1]
            c.set("hero", n[1])
            c.set("title", n[0])
        elif res["hero"] == 0:
            c.attrs[:] = [a for a in c.attrs if a[0] != "hero"]
        core.sort_attrs(c)
        if res["arena"] in arena_titles:
            c.set("arena", res["arena"])
            core.sort_attrs(c)
        self._reset_arena()
        self.cur, self.orig_name, self.new_files, self.dirty = c, None, nf, True
        self.show()
        self.changed()
        self.lt.selection_remove(self.lt.selection())
        self.nb.select(self.t_sheet)
        self.status("Missão nova montada (ainda não gravada). Ajuste herói, chefe, inimigos e clique em Aplicar e gravar.", "ok")
        if res["arena"] == OTHER:
            self.after(50, self.new_arena)

    # ================================================================== histórico
    def _build_hist(self):
        f = self.t_hist
        fl = th.Flow(f)
        fl.pack(fill="x", padx=12, pady=10)
        fl.add(th.Button(fl, text="Desfazer o selecionado", style="Accent.TButton", command=self.undo))
        fl.add(th.Button(fl, text="Abrir pasta do histórico", command=lambda: (os.makedirs(core.HISTORY_DIR, exist_ok=True),
                                                                               os.startfile(core.HISTORY_DIR))))
        hf, self.ht = _tree(f, ("what", "st"), ("O que", "Situação"), (600, 100), stretch=("what",))
        self.ht.heading("#0", text="Data")
        self.ht.column("#0", width=th.px(150))
        self.ht.tag_configure("undone", foreground=th.FAINT)
        hf.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        self.fill_hist()

    def fill_hist(self):
        self.ht.delete(*self.ht.get_children())
        self.hist = {r["id"]: r for r in core.history(self.proj.root)}
        for r in self.hist.values():
            self.ht.insert("", "end", iid=r["id"], text=r.get("date", ""),
                           values=(f"{r.get('label')}  ({len(r.get('files', []))} alterado(s), {len(r.get('created', []))} criado(s))",
                                   "desfeito" if r.get("undone") else "aplicado"), tags=("undone",) if r.get("undone") else ())

    def undo(self):
        sel = [i for i in self.ht.selection() if i in self.hist]
        if not sel:
            return self.status("Selecione uma linha do histórico.", "warn")
        r = self.hist[sel[0]]
        if r.get("undone"):
            return self.status("Já foi desfeito.", "warn")
        if not messagebox.askyesno("Desfazer", f"Desfazer '{r.get('label')}'?\nOs arquivos alterados voltam e os criados são "
                                   "apagados (tudo vai antes para a pasta de backups).", parent=self):
            return
        files = core.undo(self.proj, r)
        self.root_node = core.load_sim(self.proj)
        self.cur, self.dirty = None, False
        self.fill_list()
        self.fill_hist()
        self.fill_disc()
        self.pane.show(False)
        self.head.configure(text="")
        self.status(f"Desfeito ({len(files)} arquivo(s)).", "ok")


def xmlb_node(name, attrs):
    from xmlb import Node
    return Node(name, attrs)
