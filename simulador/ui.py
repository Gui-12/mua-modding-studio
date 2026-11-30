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

ATENÇÃO
   * Os scripts de algumas arenas são feitos para um herói (if hero == "Spiderman"): com outro herói essas cenas
     especiais não rodam; o módulo avisa.
   * Neste mod as 22 missões de herói originais apontam para heróis da Marvel que não estão no herostat.
   * Disco novo (duplicar) é experimental: teste no jogo. Trocar a missão de um disco existente é mais seguro.
   * Tudo vai para a pasta de backups e para o histórico do módulo (Desfazer).
"""


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "err": th.ERR_SOFT}[kind]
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
    return f, t


class SimWindow(tk.Toplevel):
    def __init__(self, host, master=None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host, self.proj = host, host.proj
        self.title("Simulations (missões do simulador)")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1380, 880)
        th.dialog_header(self, "Simulations  ·  missões do simulador", "bolt", th.AMBER)
        self.root_node = core.load_sim(self.proj)
        self.cur = None          # COURSE em edição (cópia)
        self.orig_name = None    # nome no arquivo (None = missão nova ainda não gravada)
        self.new_files = None
        self.dirty = False
        self._load_lists()
        pw = ttk.Panedwindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self._build_list(pw)
        right = tk.Frame(pw, bg=th.PANEL)
        pw.add(right, weight=4)
        self.head = _lbl(right, "Escolha uma missão à esquerda.", "strong", th.UI_B)
        self.head.pack(fill="x", padx=12, pady=(8, 0))
        self.sub = _lbl(right, "", "dim", th.UI_S)
        self.sub.pack(fill="x", padx=12)
        nav = tk.Frame(right, bg=th.PANEL)
        nav.pack(side="bottom", fill="x", padx=10, pady=8)
        self.apply_btn = th.Button(nav, text="Aplicar e gravar", style="Accent.TButton", command=self.apply)
        self.apply_btn.pack(side="right")
        th.Button(nav, text="Descartar alterações", command=self.discard).pack(side="right", padx=8)
        self.state_lbl = _lbl(nav, "", "dim", th.UI_S)
        self.state_lbl.pack(side="left", fill="x", expand=True)
        self.nb = ttk.Notebook(right)
        self.nb.pack(fill="both", expand=True, padx=8, pady=6)
        self.t_sheet, self.t_spawn, self.t_map, self.t_talk, self.t_disc, self.t_prev, self.t_hist, self.t_help = \
            (ttk.Frame(self.nb) for _ in range(8))
        for f, n in ((self.t_sheet, "Ficha"), (self.t_spawn, "Inimigos"), (self.t_map, "Mapa"), (self.t_talk, "Falas"),
                     (self.t_disc, "Disco"),
                     (self.t_prev, "Prévia"), (self.t_hist, "Histórico"), (self.t_help, "Guia")):
            self.nb.add(f, text=f"  {n}  ")
        self._build_sheet()
        self._build_spawn()
        self._build_map()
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

    def changed(self):
        self.dirty = True
        self.head.configure(text=f"{self.cur.get('title')}   ({self.cur.get('name')})   •  não gravado")
        self.refresh_status()

    def close(self):
        if self.dirty and not messagebox.askyesno("Simulations", "Descartar as alterações não gravadas?", parent=self):
            return
        self.destroy()

    # ================================================================== lista
    def _build_list(self, pw):
        left = tk.Frame(pw, bg=th.PANEL, width=th.px(380))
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
        _lbl(left, "Amarelo = herói ou chefe que não existe no mod.", "dim", th.UI_XS).pack(fill="x", padx=8, pady=(0, 8))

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

    def open(self, name: str):
        c = core.course(self.root_node, name)
        if c is None:
            return
        self.cur, self.orig_name, self.new_files, self.dirty = c.clone(), c.get("name"), None, False
        self.show()

    def discard(self):
        if self.orig_name:
            self.open(self.orig_name)
        else:
            self.cur, self.dirty = None, False
            self.head.configure(text="Escolha uma missão à esquerda.")
        self.status("Alterações descartadas.")

    # ================================================================== ficha
    def _build_sheet(self):
        f = self.t_sheet
        g = tk.Frame(f, bg=th.PANEL)
        g.pack(fill="x", padx=14, pady=12)
        self.v = {}
        _lbl(g, "Título no menu:").grid(row=0, column=0, sticky="w", pady=3)
        self.v["title"] = tk.StringVar()
        ttk.Entry(g, textvariable=self.v["title"], width=34).grid(row=0, column=1, sticky="w", padx=8)
        _lbl(g, "(o .engb é o inglês; o .xmlb/.itab de missões antigas ficam como estavam)", "dim", th.UI_XS
             ).grid(row=0, column=2, sticky="w")
        _lbl(g, "Herói:").grid(row=1, column=0, sticky="w", pady=3)
        self.hero_cb = extras.SearchCombo(g, values=["(nenhum: missão de vilão, joga o time)"] +
                                          [f"{d}   ({n})" for d, n in self.hero_items], width=44)
        self.hero_cb.grid(row=1, column=1, columnspan=2, sticky="w", padx=8)
        self.hero_cb.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self._hero_set), add="+")
        _lbl(g, "Arena:").grid(row=2, column=0, sticky="w", pady=3)
        self.arena_cb = ttk.Combobox(g, state="readonly", width=40,
                                     values=[a.get("title") for a in core.arenas(self.root_node)])
        self.arena_cb.grid(row=2, column=1, columnspan=2, sticky="w", padx=8)
        self.arena_cb.bind("<<ComboboxSelected>>", lambda e: self._set("arena", self.arena_cb.get()))
        _lbl(g, "Chefe:").grid(row=3, column=0, sticky="w", pady=3)
        self.boss_cb = extras.SearchCombo(g, values=[f"{d}   ({n})" for d, n in self.npc_items], width=44)
        self.boss_cb.grid(row=3, column=1, columnspan=2, sticky="w", padx=8)
        self.boss_cb.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self._boss_set), add="+")
        nums = (("timelimit", "Tempo (segundos):"), ("boss_health_scale", "Vida do chefe x:"),
                ("boss_damage_scale", "Dano do chefe x:"))
        for i, (k, lab) in enumerate(nums, 4):
            _lbl(g, lab).grid(row=i, column=0, sticky="w", pady=3)
            self.v[k] = tk.StringVar()
            ttk.Entry(g, textvariable=self.v[k], width=10).grid(row=i, column=1, sticky="w", padx=8)
        self.weapons = tk.BooleanVar()
        th.Check(g, text="armas no chão (weapons)", variable=self.weapons, command=self._weapons).grid(
            row=7, column=1, sticky="w", padx=8, pady=4)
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
        E, W = core.check(self.proj, self.root_node, self.cur)
        if self.new_files:
            made = set(self.new_files["conv_map"].values())
            W = [w for w in W if not any(f"'{x}'" in w for x in made) and "nenhum disco" not in w]
            E = [e for e in E if "packages/generated/simulations" not in e]
        c = self.cur
        a = core.arena_of(self.root_node, c.get("arena") or "")
        info = core.arena_info(self.proj, a.get("zone")) if a is not None else {"slots": {}}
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

    # ================================================================== inimigos
    def _build_spawn(self):
        f = self.t_spawn
        _lbl(f, "Cada SPAWNER faz nascer um NPC num SLOT da arena (ponto numerado no mapa). 'desligado' só nasce quando "
                "um script liga o slot. O chefe é o que tem 'villain'.", "dim", th.UI_S, wraplength=th.px(900)
             ).pack(fill="x", padx=12, pady=(10, 4))
        cols = ("char", "count", "delay", "aggr", "level", "flags")
        sf, self.st = _tree(f, cols, ("NPC", "Qtd", "Espera (s)", "Agressão", "Nível", "Marcações"),
                            (170, 50, 80, 70, 60, 330), stretch=("flags",), show="tree headings", mode="extended")
        self.st.heading("#0", text="Slot")
        self.st.column("#0", width=th.px(70))
        self.st.tag_configure("boss", foreground=th.AMBER)
        self.st.tag_configure("off", foreground=th.FAINT)
        self.st.tag_configure("bad", foreground=th.ERR_SOFT)
        self.st.bind("<<TreeviewSelect>>", lambda e: self._spawn_picked())
        ed = tk.Frame(f, bg=th.PANEL)
        ed.pack(fill="x", padx=12, pady=6)
        _lbl(ed, "NPC:").grid(row=0, column=0, sticky="w")
        self.sp_char = extras.SearchCombo(ed, values=[f"{d}   ({n})" for d, n in self.npc_items], width=40)
        self.sp_char.grid(row=0, column=1, columnspan=5, sticky="w", padx=6)
        self.sv = {}
        for i, (k, lab, w) in enumerate((("slot", "Slot", 5), ("count", "Qtd", 5), ("delaymin", "Espera mín", 5),
                                         ("delaymax", "máx", 5), ("aggressionlevel", "Agressão", 5), ("level", "Nível", 5))):
            _lbl(ed, lab).grid(row=1, column=i * 2, sticky="w", pady=4)
            self.sv[k] = tk.StringVar()
            ttk.Entry(ed, textvariable=self.sv[k], width=w).grid(row=1, column=i * 2 + 1, sticky="w", padx=(2, 10))
        self.flags = {}
        ff = th.Flow(f)
        ff.pack(fill="x", padx=12)
        for k, lab in (("villain", "chefe (villain)"), ("disabled", "desligado"), ("neutral", "neutro"), ("smart", "smart"),
                       ("nograb", "não agarra"), ("undying", "não morre"), ("damagereduction25", "-25% dano"),
                       ("damagereduction50", "-50% dano"), ("damagereduction75", "-75% dano")):
            self.flags[k] = tk.BooleanVar()
            ff.add(th.Check(ff, text=lab, variable=self.flags[k]))
        fl = th.Flow(f)
        fl.pack(fill="x", padx=12, pady=8)
        fl.add(th.Button(fl, text="Gravar no spawner selecionado", style="Accent.TButton", command=self.spawn_save))
        fl.add(th.Button(fl, text="Trocar NPC dos selecionados", command=self.spawn_swap))
        fl.add(th.Button(fl, text="Novo spawner", command=self.spawn_add))
        fl.add(th.Button(fl, text="Duplicar", command=self.spawn_dup))
        fl.add(th.Button(fl, text="Remover", command=self.spawn_del))
        self.slot_lbl = _lbl(f, "", "dim", th.UI_XS, wraplength=th.px(900))
        self.slot_lbl.pack(fill="x", padx=12, pady=(0, 6))
        sf.pack(fill="both", expand=True, padx=12, pady=(0, 8))  # a tabela ocupa o que sobra: a edição nunca some

    def fill_spawn(self):
        t = self.st
        t.delete(*t.get_children())
        if self.cur is None:
            return
        a = core.arena_of(self.root_node, self.cur.get("arena") or "")
        slots = core.arena_info(self.proj, a.get("zone"))["slots"] if a is not None else {}
        for i, s in enumerate(core.spawners(self.cur)):
            flags = [k for k in core.SPAWNER_FLAGS if s.get(k) == "true" and k != "levelset"]
            ch = s.get("character") or ""
            tags = ("bad",) if ch.lower() not in self.npcs else ("boss",) if s.get("villain") == "true" else \
                ("off",) if s.get("disabled") == "true" else ()
            dl = s.get("delaymin") or ""
            dl = dl if s.get("delaymax") in (None, dl) else f"{dl}-{s.get('delaymax')}"
            t.insert("", "end", iid=str(i), text=s.get("slot") or "?", tags=tags,
                     values=(ch, s.get("count") or "1", dl, s.get("aggressionlevel") or "", s.get("level") or "",
                             ", ".join(flags)))
        used = {s.get("slot") for s in core.spawners(self.cur)}
        free = [str(n) for n in sorted(slots) if str(n) not in used]
        self.slot_lbl.configure(text=f"Slots da arena: {len(slots)}" + (f"   ·   livres: {', '.join(free)}" if free else "") +
                                ("" if slots else "   (mapa da arena não está no mod: slots não conferidos)"))
        if hasattr(self, "mapc"):
            self.fill_map()

    def _sel_spawn(self):
        return [core.spawners(self.cur)[int(i)] for i in self.st.selection()] if self.cur is not None else []

    def _spawn_picked(self):
        sel = self._sel_spawn()
        if not sel:
            return
        s = sel[0]
        ch = (s.get("character") or "").lower()
        i = next((k for k, (_d, n) in enumerate(self.npc_items) if n.lower() == ch), -1)
        self.sp_char.set(self.sp_char.all_values[i] if i >= 0 else s.get("character") or "")
        for k in self.sv:
            self.sv[k].set(s.get(k) or "")
        for k, var in self.flags.items():
            var.set(s.get(k) == "true")

    def _npc_choice(self):
        i = self.sp_char.current()
        return self.npc_items[i][1] if i >= 0 else None

    def spawn_save(self):
        sel = self._sel_spawn()
        if len(sel) != 1:
            return self.status("Selecione um spawner (um só) para gravar os campos.", "warn")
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
            return self.status("Escolha o NPC e selecione os spawners (Ctrl/Shift para vários).", "warn")
        for s in sel:
            s.set("character", ch)
            core.sort_attrs(s)
        self.fill_spawn()
        self.changed()
        self.status(f"{len(sel)} spawner(s) -> {ch}. O pacote e a lista de personagens são refeitos ao aplicar.", "ok")

    def spawn_add(self):
        if self.cur is None:
            return
        ch = self._npc_choice() or (self.npc_items[0][1] if self.npc_items else "")
        a = core.arena_of(self.root_node, self.cur.get("arena") or "")
        slots = core.arena_info(self.proj, a.get("zone"))["slots"] if a is not None else {}
        used = {s.get("slot") for s in core.spawners(self.cur)}
        free = next((str(n) for n in sorted(slots) if str(n) not in used), "5")
        n = xmlb_node("SPAWNER", [["aggressionlevel", "2"], ["character", ch], ["count", "1"], ["delaymax", "10"],
                                  ["delaymin", "10"], ["slot", free]])
        pos = max([i for i, k in enumerate(self.cur.children) if k.name == "SPAWNER"] or [len(self.cur.children) - 1]) + 1
        self.cur.children.insert(pos, n)
        self.fill_spawn()
        self.st.selection_set(str(len(core.spawners(self.cur)) - 1))
        self.changed()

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

    # ================================================================== mapa
    def _build_map(self):
        import automap_ui
        f = self.t_map
        top = tk.Frame(f, bg=th.PANEL)
        top.pack(fill="x", padx=12, pady=(8, 4))
        self.map_names = tk.BooleanVar(value=False)
        th.Check(top, text="nomes de todos", variable=self.map_names, command=self._map_names).pack(side="left")
        for kind, txt in (("boss", "chefe"), ("enemy", "inimigos"), ("neutral", "neutro / aliado"),
                          ("off", "desligado (script liga)"), ("empty", "slot livre"), ("start", "início do time")):
            col = automap_ui._colors()[kind]
            tk.Label(top, text="  ●" if kind not in ("start",) else "  ▲", fg=col, bg=th.PANEL, font=th.UI).pack(side="left")
            _lbl(top, txt, "dim", th.UI_S).pack(side="left")
        _lbl(top, "   roda = zoom · arrastar = mover · duplo clique no fundo = enquadrar · botão direito = mover/novo",
             "dim", th.UI_XS).pack(side="left")
        self.mapc = automap_ui.MapCanvas(f, on_click=self._map_click, on_menu=self._map_menu, on_double=self._map_double)
        self.mapc.pack(fill="both", expand=True, padx=12, pady=4)
        self.map_info = _lbl(f, "Clique num ponto para ver quem nasce ali.", "dim", th.UI_S, wraplength=th.px(900))
        self.map_info.pack(fill="x", padx=12, pady=(0, 8))
        self._map_zone = None

    def _map_names(self):
        self.mapc.show_labels = self.map_names.get()
        self.mapc.redraw()

    def fill_map(self, fit: bool = False):
        if self.cur is None:
            return
        import automap
        a = core.arena_of(self.root_node, self.cur.get("arena") or "")
        zone = a.get("zone") if a is not None else ""
        info = core.arena_info(self.proj, zone) if zone else {"pos": {}, "starts": []}
        if zone != self._map_zone:
            zp = automap.find(self.proj.root, zone) if zone else None
            self.mapc.load(zp, "" if zp else f"automaps/{zone}.zam não está no mod: só os pontos aparecem.")
            self._map_zone = zone
            fit = True
        by_slot: dict[str, list] = {}
        for i, s in enumerate(core.spawners(self.cur)):
            by_slot.setdefault(s.get("slot") or "?", []).append((i, s))
        marks = []
        for n, pts in sorted(info["pos"].items()):
            sps = by_slot.get(str(n), [])
            if not sps:
                kind, label = "empty", ""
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
            for x, y in pts:
                marks.append({"key": str(n), "x": x, "y": y, "kind": kind, "text": str(n), "label": label,
                              "tip": f"slot {n}: {label or 'livre'}", "spawners": [i for i, _s in sps]})
        for name, x, y in info["starts"]:
            marks.append({"key": "start:" + name, "x": x, "y": y, "kind": "start", "label": "início do time"})
        self.mapc.set_markers(marks, keep_view=not fit)
        if fit:
            self.mapc._fit_pending = True
            self.mapc.redraw()

    def _map_click(self, m, ev):
        if m is None or self.cur is None:
            self.mapc.select([])
            return self.map_info.configure(text="Clique num ponto para ver quem nasce ali.")
        self.mapc.select([m["key"]])
        if m["kind"] == "start":
            return self.map_info.configure(text="Onde o time (ou o herói da missão) começa.")
        ids = m.get("spawners", [])
        self.st.selection_set([str(i) for i in ids])
        if not ids:
            return self.map_info.configure(text=f"Slot {m['key']}: ninguém nasce aqui. Botão direito > 'Novo spawner neste slot'.")
        L = []
        for i in ids:
            s = core.spawners(self.cur)[i]
            flags = [k for k in core.SPAWNER_FLAGS if s.get(k) == "true" and k != "levelset"]
            dl = s.get("delaymin")
            L.append(f"{s.get('character')} ×{s.get('count') or 1}" + (f", espera {dl}s" if dl else "") +
                     (f", nível {s.get('level')}" if s.get("level") else "") + (f" [{', '.join(flags)}]" if flags else ""))
        self.map_info.configure(text=f"Slot {m['key']}:  " + "   |   ".join(L) +
                                "      (selecionado na aba Inimigos; duplo clique abre a aba)")

    def _map_double(self, m):
        if m.get("spawners"):
            self.st.selection_set([str(i) for i in m["spawners"]])
            self.nb.select(self.t_spawn)

    def _map_menu(self, m, ev):
        if m is None or self.cur is None or m["kind"] == "start":
            return
        sel = self._sel_spawn()
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label=f"Novo spawner no slot {m['key']}", command=lambda: self._map_new(m["key"]))
        if sel:
            menu.add_command(label=f"Mover os {len(sel)} inimigo(s) selecionado(s) para o slot {m['key']}",
                             command=lambda: self._map_move(sel, m["key"]))
        menu.tk_popup(ev.x_root, ev.y_root)

    def _map_new(self, slot):
        self.spawn_add()
        s = core.spawners(self.cur)[-1]
        s.set("slot", str(slot))
        core.sort_attrs(s)
        self.fill_spawn()
        self.st.selection_set(str(len(core.spawners(self.cur)) - 1))
        self.changed()
        self.status(f"Spawner novo no slot {slot}: escolha o NPC na aba Inimigos.", "ok")

    def _map_move(self, sel, slot):
        for s in sel:
            s.set("slot", str(slot))
            core.sort_attrs(s)
        self.fill_spawn()
        self.changed()
        self.status(f"{len(sel)} inimigo(s) agora nascem no slot {slot}.", "ok")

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
        if self.nb.select() == str(self.t_map):
            self.after(30, lambda: self.fill_map(fit=True))
        elif self.nb.select() == str(self.t_prev):
            self.preview()
        elif self.nb.select() == str(self.t_hist):
            self.fill_hist()

    def plan(self):
        if self.cur is None:
            return None
        return core.build_plan(self.proj, self.root_node, self.cur, self.orig_name, self.new_files)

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
            return messagebox.showerror("Aplicar", f"Nada foi gravado: {e}", parent=self)
        if hasattr(self.host, "editors"):
            try:
                extras.reload_tabs(self.host, list(p.changes))
            except Exception:
                pass
        name = p.name
        self.root_node = core.load_sim(self.proj)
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

        def hero_changed():
            i = hero_cb.current()
            if i > 0:
                n = self.hero_items[i - 1][1]
                name_v.set("CM" + n.upper())
                folder_v.set(n.lower())
        hero_cb.bind("<<ComboboxSelected>>", lambda e: d.after_idle(hero_changed), add="+")
        res = {}

        def ok():
            res.update(src=src_cb.current(), hero=hero_cb.current(), name=name_v.get().strip(), folder=folder_v.get().strip())
            d.destroy()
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
            return messagebox.showerror("Nova simulation", str(e), parent=self)
        if res["hero"] > 0:
            n = self.hero_items[res["hero"] - 1]
            c.set("hero", n[1])
            c.set("title", n[0])
        elif res["hero"] == 0:
            c.attrs[:] = [a for a in c.attrs if a[0] != "hero"]
        core.sort_attrs(c)
        self.cur, self.orig_name, self.new_files, self.dirty = c, None, nf, True
        self.show()
        self.changed()
        self.lt.selection_remove(self.lt.selection())
        self.nb.select(self.t_sheet)
        self.status("Missão nova montada (ainda não gravada). Ajuste herói, chefe, inimigos e clique em Aplicar e gravar.", "ok")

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
        self.head.configure(text="Escolha uma missão à esquerda.")
        self.status(f"Desfeito ({len(files)} arquivo(s)).", "ok")


def xmlb_node(name, attrs):
    from xmlb import Node
    return Node(name, attrs)
