"""Janela do Trocador de NPCs (montar lutas): mapa -> spawners -> NPC novo -> prévia -> aplicar.

Recebe um 'host' com .proj (o App do MUA Studio ou o StandaloneHost de __main__.py). Se o host tiver
open_npcstat(nome), o botão "Editar no NPCStat" abre o editor de NPC do MUA Studio.
Não importa app.py.
"""
from __future__ import annotations

import os
import re
import threading
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

import theme as th
import extras

from . import core

# cores bem diferentes entre si para os NPCs no mapa (azul, vermelho, verde, amarelo, roxo, rosa, ciano, lima, laranja, cinza)
NPC_COLORS = ("#60a5fa", "#f87171", "#34d399", "#fbbf24", "#c084fc", "#f472b6", "#22d3ee", "#a3e635", "#fb923c", "#94a3b8")

HELP = """COMO FUNCIONA

O NPC de cada luta não está nos scripts: está no mapa, numa entidade 'monsterspawnerent', no atributo 'character'.
Os scripts só ativam o spawner pelo nome (act("s_dragon", ...)). Por isso trocar o NPC é trocar o 'character'
do spawner e fazer o mapa carregar os arquivos do NPC novo. Nenhum script muda.

PASSO A PASSO
  1. Escolha o mapa na lista da esquerda (Ato > zona > mapa). O número é quantos spawners ele tem.
  2. Os spawners aparecem agrupados pelo NPC atual. Selecione um grupo (troca todos) ou spawners avulsos
     (Ctrl/Shift para vários).
  3. Escolha o NPC novo e clique em "Usar nos selecionados". Dá para montar várias trocas no mesmo mapa
     (ex.: os monges viram ninjas e o chefe vira o Grey Gargoyle).
  4. Confira a prévia (vida, dano, som, pacote, avisos) e clique em "Aplicar no mapa".
  5. Teste no jogo. Se não gostar: aba Histórico > Desfazer.

O QUE É GRAVADO
  maps/<mapa>.engb, .xmlb e .itab  character dos spawners (e from_enemy do tesouro do chefe)
  maps/<mapa>.chrb                lista de personagens do mapa
  packages/generated/maps/<mapa>.pkgb   recebe os arquivos do NPC novo (skin, animações, efeitos, powerstyle)
  Tudo tem backup: pasta de backups do MUA Studio + spawner/historico (usado pelo Desfazer).

CENÁRIOS
  Um cenário é um conjunto de trocas salvas (pode ter vários mapas). Use para guardar uma "versão" das lutas
  e reaplicar depois (por exemplo, depois de reinstalar os arquivos originais), ou para alternar entre
  campanhas diferentes.

QUANTIDADE DE INIMIGOS (EXPERIMENTAL)
  Cada spawner tem um ou mais pontos ('inst') no mapa. Aumentar a quantidade duplica o ponto ao lado do
  original: quando o script ativa o spawner, nasce um inimigo em cada ponto. Ainda não foi testado no jogo;
  scripts que contam mortes podem esperar o número antigo.

PONTOS DE ATENÇÃO
  * Som: o som do NPC fica no banco do mapa. Se o NPC novo veio de outro mapa, ele luta sem som.
    'Onde está o som' mostra em que banco ele está; copie os sons no Editor de áudio do MUA Studio.
  * Animações de entrada (EA_ZONE...) chamadas pelo script podem não existir no NPC novo: só não tocam.
  * Mecânicas do mapa de origem (curandeiros, petrificar...) não vêm junto: estão no spawner do outro mapa.
  * Vida e dano vêm do npcstat do NPC novo: ajuste no NPCStat (botão "Editar no NPCStat").
  * NPC que voa trocado por um que não voa pode ficar preso em arenas com voo.
  * Spawners sem ponto no mapa ('modelo') são cópias que outros scripts usam com spawn(); trocar não faz mal.

Guia técnico completo: tools/functions/trocar_npc_spawner.md
"""


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "accent": th.ACCENT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


def _tree(parent, cols, heads, widths, show="tree headings", stretch=()):
    f = ttk.Frame(parent)
    t = ttk.Treeview(f, columns=cols, show=show, selectmode="extended")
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


class SpawnerWindow(tk.Toplevel):
    def __init__(self, host, master=None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host = host
        self.proj = host.proj
        self.title("Trocar NPC do mapa (montar lutas)")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1320, 860, key="spawner", esc=False)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: (self.close(), "break")[1])
        th.dialog_header(self, "Trocar NPC do mapa  ·  montar lutas e cenários", "swap", th.ACCENT)
        self.ref: core.MapRef | None = None
        self.md: core.MapData | None = None
        self.assign: dict[str, str] = {}
        self.counts: dict[str, int] = {}
        self.plan: core.Plan | None = None
        self.scenario: dict = {"name": "", "maps": {}}
        self._job = None
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self.t_map, self.t_view, self.t_where, self.t_hist, self.t_scen, self.t_help = (ttk.Frame(self.nb) for _ in range(6))
        for f, name in ((self.t_map, "Mapa e spawners"), (self.t_view, "Ver no mapa"), (self.t_where, "Onde aparece um NPC"),
                        (self.t_scen, "Cenários"), (self.t_hist, "Histórico / desfazer"), (self.t_help, "Guia")):
            self.nb.add(f, text=f"  {name}  ")
        self._load_npcs()
        self._build_map()
        self._build_view()
        self._build_where()
        self._build_scen()
        self._build_hist()
        self._build_help()
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self._tab_changed())
        self.fill_maps()

    # ================================================================== dados
    def _load_npcs(self):
        self.npcs = core.npc_nodes(self.proj)
        self.all_npcs = sorted(self.npcs.values(), key=lambda s: ((s.get("charactername") or s.get("name")).lower(), s.get("name").lower()))

    def npc_labels(self, fighters_only=True):
        out, names = [], []
        for s in self.all_npcs:
            if fighters_only and not s.get("powerstyle"):
                continue
            disp = s.get("charactername") or s.get("name")
            out.append(f"{disp}   ({s.get('name')})   nv {s.get('level', '?')}")
            names.append(s.get("name"))
        return out, names

    def close(self):
        if (self.assign or self.counts) and self.ref and not messagebox.askyesno(
                "Trocar NPC do mapa", f"As trocas não aplicadas em {self.ref.name} vão ser descartadas. Fechar mesmo assim?", parent=self):
            return
        self.destroy()

    def status(self, msg, kind="dim"):
        self.state_lbl.configure(text=msg, fg={"dim": th.DIM, "ok": th.OK, "warn": th.WARN_SOFT}[kind])
        if hasattr(self.host, "status"):
            try:
                self.host.status(msg)
            except Exception:
                pass

    # ================================================================== aba 1: mapa e spawners
    def _build_map(self):
        pw = ttk.Panedwindow(self.t_map, orient="horizontal")
        pw.pack(fill="both", expand=True)
        left = tk.Frame(pw, bg=th.PANEL, width=th.px(270))
        left.pack_propagate(False)  # largura inicial fixa: o painel não encolhe até o tamanho mínimo
        self.map_q = tk.StringVar()
        th.SearchEntry(left, self.map_q, "Filtrar mapa ou NPC...", bg=th.BG).pack(fill="x", padx=8, pady=(8, 6))
        self.map_q.trace_add("write", lambda *a: self.fill_maps())
        lf, self.mt = _tree(left, ("n",), ("Nº",), (44,))
        self.mt.heading("#0", text="Ato / zona / mapa")
        self.mt.column("#0", width=th.px(110), stretch=True)
        self.mt.column("n", width=th.px(40), stretch=False, anchor="e")
        lf.pack(fill="both", expand=True, padx=(8, 0), pady=(0, 8))
        self.mt.bind("<<TreeviewSelect>>", lambda e: self._map_picked())
        pw.add(left, weight=1)

        self.pane = th.DetailPane(pw, "swap", "Nenhum mapa escolhido",
                                  "Escolha um mapa na lista para ver os spawners dele e trocar os NPCs que aparecem na luta.")
        pw.add(self.pane, weight=4)
        right = self.pane.body
        self.map_info = _lbl(right, "", "dim", th.UI_S)
        self.map_info.pack(fill="x", padx=12, pady=(8, 4))
        nav = tk.Frame(right, bg=th.PANEL)  # embaixo de tudo, empacotado antes para nunca sumir
        nav.pack(side="bottom", fill="x", padx=8, pady=8)
        top = tk.Frame(right, bg=th.PANEL)  # NPC novo + ações (fixo, acima da tabela)
        top.pack(fill="x", padx=8)
        mid = ttk.Panedwindow(right, orient="vertical")
        mid.pack(fill="both", expand=True, padx=(8, 8))
        tf = tk.Frame(mid, bg=th.PANEL)
        cols = ("novo", "pontos", "mname", "scripts", "refs")
        sf, self.st = _tree(tf, cols, ("NPC novo", "Pontos", "monster_name", "Scripts do spawner", "Citado em"),
                            (150, 60, 110, 260, 200), stretch=("scripts", "refs"))
        self.st.heading("#0", text="NPC atual / spawner")
        self.st.column("#0", width=th.px(320))
        self.st.tag_configure("group", font=th.UI_B)
        self.st.tag_configure("changed", foreground=th.ACCENT)
        self.st.tag_configure("dim", foreground=th.FAINT)
        sf.pack(fill="both", expand=True)
        self.st.bind("<<TreeviewSelect>>", lambda e: self._sel_changed())
        self.st.bind("<Double-1>", lambda e: self.use_npc())
        mid.add(tf, weight=3)

        # linha de ação
        act = tk.Frame(top, bg=th.PANEL)
        act.pack(fill="x", pady=(2, 2))
        _lbl(act, "NPC novo:").pack(side="left")
        self.npc_cb = extras.SearchCombo(act, values=[], width=34)
        self.npc_cb.pack(side="left", padx=6)
        self.npc_cb.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self._npc_changed), add="+")
        self.all_var = tk.BooleanVar(value=False)
        th.Check(act, text="mostrar NPCs que não lutam", variable=self.all_var, command=self._refill_npcs).pack(side="left", padx=6)
        self._refill_npcs()
        bar = th.ActionBar(top)
        bar.pack(fill="x", pady=(4, 2))
        bar.primary("Usar nos selecionados", self.use_npc, needs_selection=False,
                    tip="Aplica o NPC novo aos spawners selecionados (ainda não grava: confira a prévia)")
        bar.secondary("Voltar ao original", self.clear_sel, needs_selection=False)
        self.npcstat_btn = bar.secondary("Editar no NPCStat", self.edit_npc, needs_selection=False)
        bar.more([("Onde está o som", self.find_sound), ("Onde mais aparece", self.where_selected),
                  ("Atualizar pacote do mapa", self.refresh_map),
                  ("Limpar todas as trocas", self.clear_all, True)])
        qty = tk.Frame(top, bg=th.PANEL)
        qty.pack(fill="x", pady=(4, 0))
        _lbl(qty, "Quantidade de pontos:", "dim", th.UI_S).pack(side="left")
        self.qty = tk.StringVar(value="1")
        ttk.Spinbox(qty, from_=1, to=12, textvariable=self.qty, width=4).pack(side="left", padx=6)
        th.Button(qty, text="Definir nos selecionados", command=self.set_count).pack(side="left")
        th.chip(qty, "experimental", "warn", bg=th.PANEL).pack(side="left", padx=8)
        self.cmp_lbl = _lbl(top, "Selecione um grupo (linha em negrito) ou spawners na tabela.", "dim", th.UI_S,
                            wraplength=th.px(900))
        self.cmp_lbl.pack(fill="x", pady=(4, 6))

        bot = tk.Frame(mid, bg=th.PANEL)
        _lbl(bot, "PRÉVIA", "dim", th.H2).pack(fill="x", pady=(6, 2))
        self.preview = extras._text(bot, height=8)
        self.preview.pack(fill="both", expand=True)
        mid.add(bot, weight=2)

        self.apply_btn = th.Button(nav, text="Aplicar no mapa", style="Accent.TButton", command=self.apply)
        self.apply_btn.pack(side="right")
        th.Button(nav, text="Guardar no cenário...", command=self.add_to_scenario).pack(side="right", padx=8)
        self.pend_lbl = _lbl(nav, "", "warn", th.UI_SB)
        self.pend_lbl.pack(side="right", padx=8)
        self.state_lbl = _lbl(nav, "", "dim", th.UI_S)
        self.state_lbl.pack(side="left", fill="x", expand=True)
        self.apply_btn.explain_with(self.preview)
        if not hasattr(self.host, "open_npcstat"):
            self.npcstat_btn.state(["disabled"])

    def _refill_npcs(self):
        labels, self.npc_names = self.npc_labels(not self.all_var.get())
        self.npc_cb.set_values(labels)

    def _zone_names(self) -> dict[str, str]:
        """Nome do lugar de cada mapa (savename do zoneinfo): 'act1/stark/stark1' -> 'Hall of Justice'."""
        names = getattr(self, "_zn", None)
        if names is None:
            names = self._zn = {}
            p = os.path.join(self.proj.root, "data", "zoneinfo.engb")
            try:
                for z in self.proj.load(p).children:
                    if z.name == "zone" and z.get("name") and z.get("savename"):
                        names[z.get("name").replace("\\", "/").lower()] = z.get("savename")
            except Exception:  # noqa: BLE001  sem zoneinfo só aparecem os nomes técnicos
                pass
        return names

    def fill_maps(self, select: str | None = None):
        q = self.map_q.get().strip().lower()
        self.mt.delete(*self.mt.get_children())
        self.maps = {r.rel: r for r in core.list_maps(self.proj)}
        zn = self._zone_names()
        nodes = {}
        for r in self.maps.values():
            friendly = zn.get(r.rel.lower(), "")
            if q and q not in r.rel.lower() and q not in friendly.lower() and not any(q in c.lower() for c in r.characters):
                continue
            parts = r.rel.split("/")
            parent = ""
            for i, p in enumerate(parts[:-1]):
                key = "/".join(parts[:i + 1])
                if key not in nodes:
                    label = ("Ato " + p[3:]) if i == 0 and re.fullmatch(r"act\d+", p) else p
                    nodes[key] = self.mt.insert(parent, "end", iid="d:" + key, text=label, open=True)
                parent = nodes[key]
            self.mt.insert(parent, "end", iid="m:" + r.rel, text=f"{friendly}  ({parts[-1]})" if friendly else parts[-1],
                           values=(r.spawners,))
        if not self.maps:
            self.mt.insert("", "end", text="(nenhum mapa com spawners em maps/)")
        sel = select or (self.ref.rel if self.ref else None)
        if sel and self.mt.exists("m:" + sel):
            self.mt.see("m:" + sel)
            self.mt.selection_set("m:" + sel)

    def _map_picked(self):
        sel = [i for i in self.mt.selection() if i.startswith("m:")]
        if not sel:
            return
        rel = sel[0][2:]
        if self.ref and rel == self.ref.rel and self.md:
            return
        if (self.assign or self.counts) and self.ref and rel != self.ref.rel:
            if not messagebox.askyesno("Trocar de mapa", f"As trocas não aplicadas em {self.ref.name} vão ser descartadas. Continuar?",
                                       parent=self):
                self.after_idle(lambda: self.fill_maps(self.ref.rel))
                return
        self.open_map(rel)

    def open_map(self, rel: str, select_spawners=()):
        ref = core.map_ref(self.proj, rel)
        if not ref:
            return self.status(f"mapa {rel} não encontrado", "warn")
        try:
            self.md = core.read_map(self.proj, ref)
        except Exception as e:
            self.md = None
            return messagebox.showerror("Abrir mapa", f"Não consegui ler {ref.main}: {e}", parent=self)
        self.ref = ref
        self.pane.show(True)
        self.assign, self.counts = {}, {}
        files = ", ".join(os.path.basename(p) for p in ref.files())
        self.map_info.configure(text=f"maps/{ref.rel}    ·    som do mapa: {self.md.soundfile or '?'}    ·    "
                                     f"{len(self.md.spawners)} spawners    ·    arquivos: {files}")
        self.fill_spawners()
        if select_spawners:
            ids = ["s:" + n for n in select_spawners if self.st.exists("s:" + n)]
            for i in ids:
                self.st.see(i)
            self.st.selection_set(ids)
        if self.nb.select() not in (str(self.t_map), str(self.t_view)):
            self.nb.select(self.t_map)
        self.fill_view(fit=True)
        if not self.mt.selection() or self.mt.selection()[0] != "m:" + rel:
            self.fill_maps(rel)
        self.refresh_preview()

    def fill_spawners(self):
        t = self.st
        open_ = {i for i in t.get_children() if t.item(i, "open")}
        sel = t.selection()
        t.delete(*t.get_children())
        if not self.md:
            return
        for char, sps in sorted(self.md.groups().items(), key=lambda kv: kv[0].lower()):
            st = self.npcs.get(char.lower())
            disp = (st.get("charactername") if st is not None else None) or char
            news = {self.assign.get(s.name) for s in sps}
            novo = (next(iter(news)) if len(news) == 1 and None not in news else "vários" if news - {None} else "")
            gid = "g:" + char
            t.insert("", "end", iid=gid, text=f"{char}   ·   {disp}   ({len(sps)})", open=gid in open_ or len(self.md.groups()) <= 6,
                     values=(novo, sum(s.insts for s in sps), "", "", ""), tags=("group",) + (("changed",) if novo else ()))
            for s in sps:
                n = self.assign.get(s.name, "")
                cnt = self.counts.get(s.name)
                pts = f"{s.insts} -> {cnt}" if cnt is not None else (str(s.insts) if s.insts else "modelo")
                scripts = "  ".join(f"{k.replace('monster_', '').replace('script', '')}: {os.path.basename(v)}" for k, v in s.scripts)
                tags = ("changed",) if (n or cnt is not None) else (("dim",) if not s.insts else ())
                iid = "s:" + s.name
                k = 2
                while t.exists(iid):  # o mapa pode ter duas entidades com o mesmo nome (ex.: astral2)
                    iid, k = f"s:{s.name}#{k}", k + 1
                t.insert(gid, "end", iid=iid, text=s.name, values=(n, pts, s.get("monster_name"), scripts, ", ".join(s.refs)),
                         tags=tags)
        keep = [i for i in sel if t.exists(i)]
        if keep:
            t.selection_set(keep)

    def selected_spawners(self) -> list[str]:
        out = []
        for i in self.st.selection():
            if i.startswith("g:"):
                out += [c[2:].split("#")[0] for c in self.st.get_children(i)]
            elif i.startswith("s:"):
                out.append(i[2:].split("#")[0])
        return list(dict.fromkeys(out))

    def current_npc(self) -> str | None:
        i = self.npc_cb.current()
        return self.npc_names[i] if 0 <= i < len(self.npc_names) else None

    def _sel_changed(self):
        sp = self.selected_spawners()
        if not sp or not self.md:
            return self.cmp_lbl.configure(text="")
        olds = sorted({self.md.spawner(n).character for n in sp}, key=str.lower)
        new = self.current_npc()
        L = [f"Selecionados: {len(sp)} spawner(s) de " + ", ".join(olds)]
        for o in olds[:3]:
            L.append(f"   {o}: {core.npc_summary(self.npcs.get(o.lower()))}")
        if new:
            L.append(f"   -> {new}: {core.npc_summary(self.npcs.get(new.lower()))}")
        self.cmp_lbl.configure(text="\n".join(L))

    def _npc_changed(self):
        self._sel_changed()

    def use_npc(self):
        new = self.current_npc()
        sp = self.selected_spawners()
        if not self.md:
            return self.status("Escolha um mapa primeiro.", "warn")
        if not new:
            return self.status("Escolha o NPC novo na lista (dá para digitar parte do nome).", "warn")
        if not sp:
            return self.status("Selecione um grupo ou spawners na tabela.", "warn")
        for n in sp:
            if self.md.spawner(n).character == new:
                self.assign.pop(n, None)
            else:
                self.assign[n] = new
        self.fill_spawners()
        self.refresh_preview()
        self.status(f"{len(sp)} spawner(s) -> {new} (ainda não gravado: confira a prévia e clique em Aplicar)")

    def clear_sel(self):
        for n in self.selected_spawners():
            self.assign.pop(n, None)
            self.counts.pop(n, None)
        self.fill_spawners()
        self.refresh_preview()

    def clear_all(self):
        self.assign, self.counts = {}, {}
        self.fill_spawners()
        self.refresh_preview()

    def set_count(self):
        sp = [n for n in self.selected_spawners() if self.md and self.md.spawner(n).insts]
        try:
            v = max(1, min(int(self.qty.get()), 32))
        except ValueError:
            return self.status("Quantidade inválida.", "warn")
        if not sp:
            return self.status("Selecione spawners que têm ponto no mapa (os 'modelo' não têm).", "warn")
        for n in sp:
            if self.md.spawner(n).insts == v:
                self.counts.pop(n, None)
            else:
                self.counts[n] = v
        self.fill_spawners()
        self.refresh_preview()

    def refresh_preview(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(150, self._do_preview)

    def _do_preview(self):
        self._job = None
        if not self.md:
            extras.show_plan(self.preview, "Escolha um mapa.")
            self.apply_btn.state(["disabled"])
            return
        try:
            self.plan = core.build_plan(self.proj, self.md, self.assign, self.counts)
            txt = self.plan.text()
        except Exception as e:
            self.plan = None
            txt = f"! erro montando o plano: {e}"
        if not self.assign and not self.counts:
            txt = ("Nada trocado ainda.\n\nSelecione um grupo (linha em negrito) ou spawners, escolha o NPC novo e clique em "
                   "'Usar nos selecionados'.\nOs spawners citados pelos scripts aparecem na coluna 'Citado em'; os 'modelo' "
                   "não têm ponto no mapa.")
        extras.show_plan(self.preview, txt)
        self.apply_btn.state(["!disabled"] if self.plan and self.plan.ok else ["disabled"])
        n = len(set(self.assign) | set(self.counts))
        self.pend_lbl.configure(text=f"{n} spawner(s) alterado(s), ainda não gravado(s)" if n else "")

    def apply(self):
        if not self.plan or not self.plan.ok:
            return
        paths = list(self.plan.changes)
        if hasattr(self.host, "editors"):
            dirty = extras.dirty_tabs(self.host, paths)
            if dirty:
                return messagebox.showwarning("Aplicar", "Há abas abertas com alterações não salvas nestes arquivos:\n" +
                                              "\n".join(os.path.basename(t.path) for t in dirty), parent=self)
        if not extras.confirm_plan(self, "Aplicar no mapa", self.plan.text(), "Aplicar e gravar"):
            return
        try:
            rec = core.apply_plan(self.proj, self.plan)
        except Exception as e:
            import crashlog
            crashlog.log_exception("Spawner: aplicar no mapa", e)
            return messagebox.showerror("Aplicar", f"Nada foi gravado: {e}", parent=self)
        if hasattr(self.host, "editors"):
            try:
                extras.reload_tabs(self.host, paths)
            except Exception:
                pass
        rel = self.ref.rel
        self.open_map(rel)
        self.fill_maps(rel)
        self.fill_hist()
        ok = rec.get("verified")
        self.status(f"Gravado em {len(paths)} arquivo(s) de {rel}" + (" e conferido." if ok else " - mas a conferência falhou!"),
                    "ok" if ok else "warn")
        if not ok:
            messagebox.showwarning("Aplicar", "Depois de gravar, estes spawners não ficaram com o NPC novo: " +
                                   ", ".join(rec.get("problems", [])), parent=self)

    def edit_npc(self):
        name = self.current_npc()
        if not name and self.md:
            sp = self.selected_spawners()
            name = self.md.spawner(sp[0]).character if sp else None
        if not name:
            return self.status("Escolha um NPC (na lista 'NPC novo' ou selecionando um spawner).", "warn")
        try:
            self.host.open_npcstat(name)
            self.host.lift()
        except Exception as e:
            self.status(f"Não consegui abrir o NPCStat: {e}", "warn")

    def find_sound(self):
        name = self.current_npc()
        if not name and self.md and self.selected_spawners():
            name = self.md.spawner(self.selected_spawners()[0]).character
        st = self.npcs.get((name or "").lower())
        if st is None or not st.get("sounddir"):
            return self.status("Escolha um NPC que tenha sounddir no npcstat.", "warn")
        sd = st.get("sounddir")
        refs = core.npc_sound_refs(self.proj, st)
        self.status(f"Procurando os sons de {name} em todos os bancos (alguns segundos)...")

        box = []  # a thread só guarda o resultado; a interface confere aqui na thread principal

        def work():
            try:
                box.append((core.find_sound_banks(self.proj, sd, refs), None))
            except Exception as e:
                box.append(([], e))

        def poll():
            if not self.winfo_exists():
                return
            if box:
                done(*box[0])
            else:
                self.after(150, poll)

        def done(res, err):
            if not self.winfo_exists():
                return
            here = [b for b in (core.map_bank(self.proj, self.md.soundfile), core.voice_bank(self.proj, self.md.soundfile))
                    if b] if self.md else []
            foreign = sorted({r.split("/")[1] for r in refs if r.count("/") >= 2 and r.split("/")[1].lower() != sd.lower()})
            if err:
                msg = f"Erro lendo os bancos: {err}"
            elif not res:
                msg = f"Nenhum banco deste mod tem sons de {name} (char/{sd}/...): pode estar só no jogo base."
            else:
                msg = (f"Sons de {name} (char/{sd}/..., gritos char/{core.voice_base(sd)}_v/... e os {len(refs)} sons dos "
                       "poderes) estão em:\n" + "\n".join(f"  {self.proj.rel(p)}   ({n} som(ns))" for p, n in res))
                for h in here:
                    hit = next((n for p, n in res if os.path.normcase(p) == os.path.normcase(h)), 0)
                    msg += f"\n\nBanco deste mapa {os.path.basename(h)}: {hit} som(ns) de {name}."
                if here:
                    msg += "\nPara o NPC ter som aqui, copie os sons para o banco do mapa no Editor de áudio do MUA Studio."
            if foreign:
                msg += ("\n\nPoderes copiados de outro personagem usam sons destes bancos: " + ", ".join(foreign) +
                        ". Eles também precisam estar no banco do mapa.")
            self.status("")
            messagebox.showinfo("Onde está o som", msg, parent=self)

        threading.Thread(target=work, daemon=True).start()
        self.after(150, poll)

    def _apply_plans(self, plans, title):
        """Confirma e grava vários planos (um por mapa). Devolve os mapas gravados."""
        todo = [p for p in plans if p.ok]
        text = "\n\n".join(("=" * 70 + "\n" if len(plans) > 1 else "") + p.text() for p in plans)
        if not todo:
            messagebox.showinfo(title, text or "Nada para atualizar.", parent=self)
            return []
        if not extras.confirm_plan(self, title, text, "Aplicar e gravar"):
            return []
        done = []
        for p in todo:
            try:
                core.apply_plan(self.proj, p, label="atualizar pacote")
                done.append(p.md.ref.rel)
            except Exception as e:
                import crashlog
                crashlog.log_exception(f"Spawner: {title}", e)
                messagebox.showerror(title, f"{p.md.ref.rel}: nada gravado ({e})", parent=self)
        if hasattr(self.host, "editors"):
            try:
                extras.reload_tabs(self.host, [f for p in todo for f in p.changes])
            except Exception:
                pass
        self.fill_hist()
        if self.ref and self.ref.rel in done:
            self.open_map(self.ref.rel)
        return done

    def refresh_map(self):
        """Depois de copiar/converter um poder para um NPC que já está no mapa: traz os arquivos novos para o pacote."""
        if not self.md:
            return self.status("Escolha um mapa primeiro.", "warn")
        if self.assign or self.counts:
            return self.status("Aplique ou limpe as trocas pendentes antes de atualizar o pacote.", "warn")
        sel = self.selected_spawners()
        names = sorted({self.md.spawner(n).character for n in sel}) if sel else core.swapped_in(self.proj, self.ref.rel)
        if not names:
            return self.status("Selecione o grupo do NPC que ganhou o poder (ou troque um NPC aqui antes).", "warn")
        done = self._apply_plans([core.build_refresh_plan(self.proj, self.md, names)], "Atualizar pacote do mapa")
        if done:
            self.status(f"Pacote de {self.ref.name} atualizado.", "ok")

    def refresh_npc_maps(self):
        i = self.w_cb.current()
        if i < 0:
            return self.status("Escolha um NPC.", "warn")
        name = self.w_names[i]
        plans = [core.build_refresh_plan(self.proj, core.read_map(self.proj, ref), [name])
                 for ref, _ in core.where_used(self.proj, name)]
        if not plans:
            return messagebox.showinfo("Atualizar mapas", f"{name} não aparece em nenhum mapa.", parent=self)
        done = self._apply_plans(plans, f"Atualizar os mapas de {name}")
        if done:
            self.status(f"Pacote atualizado em {len(done)} mapa(s): " + ", ".join(done), "ok")

    def where_selected(self):
        name = self.current_npc()
        if self.md and self.selected_spawners():
            name = self.md.spawner(self.selected_spawners()[0]).character
        if name:
            self.show_where(name)

    # ================================================================== ver no mapa
    def _build_view(self):
        import automap_ui
        f = self.t_view
        top = tk.Frame(f, bg=th.PANEL)
        top.pack(fill="x", padx=12, pady=(8, 4))
        self.view_names = tk.BooleanVar(value=False)
        th.Check(top, text="nomes de todos", variable=self.view_names,
                 command=lambda: (setattr(self.viewc, "show_labels", self.view_names.get()), self.viewc.redraw())).pack(side="left")
        c = automap_ui._colors()
        for kind, txt in (("link", "saída para outro mapa"), ("start", "entrada"), ("npc", "disco do simulador")):
            tk.Label(top, text="  ▲" if kind == "start" else "  ■" if kind == "link" else "  ●", fg=c[kind], bg=th.PANEL,
                     font=th.UI).pack(side="left")
            _lbl(top, txt, "dim", th.UI_S).pack(side="left")
        _lbl(top, "   cores dos NPCs na legenda de baixo · anel = selecionado · duplo clique numa saída = abre o mapa vizinho",
             "dim", th.UI_XS).pack(side="left")
        lk = tk.Label(top, text="Texturas do mapa...", fg=th.ACCENT, bg=th.PANEL, font=th.UI_S, cursor="hand2")
        lk.pack(side="right")
        lk.bind("<Button-1>", lambda e: self.md and __import__("maptex").open_map_textures(self.host, self.ref.rel, self))
        self.viewc = automap_ui.MapCanvas(f, on_click=self._view_click, on_double=self._view_double)
        self.viewc.pack(fill="both", expand=True, padx=12, pady=4)
        self.view_legend = th.Flow(f)
        self.view_legend.pack(fill="x", padx=12)
        self.view_info = _lbl(f, "Escolha um mapa na aba 'Mapa e spawners'.", "dim", th.UI_S, wraplength=th.px(1000))
        self.view_info.pack(fill="x", padx=12, pady=(0, 8))
        self._view_zone = None

    def fill_view(self, fit: bool = False):
        if not hasattr(self, "viewc") or not self.md:
            return
        import automap
        rel = self.ref.rel
        if rel != self._view_zone:
            zp = automap.find(self.proj.root, rel)
            self.viewc.load(zp, "" if zp else f"automaps/{rel}.zam não está no mod: só os pontos aparecem.")
            self._view_zone, fit = rel, True
        root = self.md.root
        pos: dict[str, list] = {}
        for ei in root.children:
            if ei.name == "entinst" and ei.get("type"):
                for inst in ei.children:
                    try:
                        x, y = (float(t) for t in (inst.get("pos") or "").split()[:2])
                    except ValueError:
                        continue
                    pos.setdefault(ei.get("type"), []).append((x, y))
        sel = set(self.selected_spawners()) if hasattr(self, "st") else set()
        # uma cor por NPC, distintas, na ordem de quem tem mais pontos
        tally: dict[str, int] = {}
        for s in self.md.spawners:
            who = self.assign.get(s.name) or s.character
            tally[who] = tally.get(who, 0) + len(pos.get(s.name, []))
        self._view_colors = {w: NPC_COLORS[i % len(NPC_COLORS)]
                             for i, (w, _n) in enumerate(sorted(tally.items(), key=lambda kv: (-kv[1], kv[0].lower())))}
        marks = []
        for s in self.md.spawners:
            new = self.assign.get(s.name)
            who = new or s.character
            for x, y in pos.get(s.name, []):
                marks.append({"key": "s:" + s.name, "x": x, "y": y, "kind": "enemy", "color": self._view_colors.get(who),
                              "label": who + (f"  (era {s.character})" if new else ""),
                              "tip": f"{s.name}: {s.character}" + (f" -> {new}" if new else "") +
                                     (f"   ·   monster_name {s.get('monster_name')}" if s.get("monster_name") else "")})
        for e in root.children:
            if e.name != "entity":
                continue
            cls = (e.get("classname") or "").lower()
            nm = e.get("name") or ""
            for x, y in pos.get(nm, []):
                if cls == "zonelinkent" and e.get("nextzone"):
                    marks.append({"key": "z:" + nm, "x": x, "y": y, "kind": "link", "zone": e.get("nextzone"),
                                  "label": f"-> {e.get('nextzone').rsplit('/', 1)[-1]}",
                                  "tip": f"saída para {e.get('nextzone')}" + (f" ({e.get('description')})" if e.get("description") else "")})
                elif cls == "playerstartent":
                    prev = e.get("prevzone")
                    marks.append({"key": "p:" + nm, "x": x, "y": y, "kind": "start", "zone": prev,
                                  "label": f"<- {prev.rsplit('/', 1)[-1]}" if prev else "início",
                                  "tip": f"entrada vindo de {prev}" if prev else "início da fase"})
                elif "loadSimulatorComicMission" in (e.get("actscript") or ""):
                    import re as _re
                    m = _re.search(r"Mission\(\s*['\"]([A-Za-z0-9_]+)", e.get("actscript"))
                    marks.append({"key": "d:" + nm, "x": x, "y": y, "kind": "npc", "label": f"disco {m.group(1) if m else ''}",
                                  "tip": "disco do simulador: " + (m.group(1) if m else "?")})
        self.viewc.set_markers(marks, keep_view=not fit)
        # legenda: uma cor por NPC (clicar seleciona o grupo na aba 'Mapa e spawners')
        for w in self.view_legend.items:
            w.destroy()
        self.view_legend.items = []
        counts: dict[str, int] = {}
        for m in marks:
            if m["key"].startswith("s:"):
                who = m["label"].split("  (")[0]
                counts[who] = counts.get(who, 0) + 1
        for who, n in sorted(counts.items(), key=lambda kv: -kv[1]):
            lb = tk.Label(self.view_legend, text=f"● {who} ×{n}", fg=self._view_colors.get(who, th.FG), bg=th.PANEL, font=th.UI_S,
                          cursor="hand2")
            lb.bind("<Button-1>", lambda e, w=who: self._view_pick_char(w))
            self.view_legend.add(lb)
        self.viewc.select([m["key"] for m in marks if m["key"][2:] in sel])
        links = sorted({m["zone"] for m in marks if m["kind"] == "link"})
        nopos = [s.name for s in self.md.spawners if s.name not in pos]
        self.view_info.configure(text=f"maps/{rel}   ·   {sum(1 for m in marks if m['key'].startswith('s:'))} pontos de spawn"
                                      + (f"   ·   saídas: {', '.join(links)}" if links else "")
                                      + (f"   ·   {len(nopos)} spawner(s) sem ponto fixo (modelos usados por spawn())" if nopos else ""))

    def _view_pick_char(self, who):
        keys = [m["key"] for m in self.viewc.markers if m["key"].startswith("s:") and m["label"].split("  (")[0] == who]
        self.viewc.select(keys)
        ids = [k for k in keys if self.st.exists(k)]
        self.st.selection_set(ids)
        self.view_info.configure(text=f"{who}: {len(keys)} ponto(s). Selecionados na aba 'Mapa e spawners' para trocar o NPC.")

    def _view_click(self, m, ev):
        if m is None:
            return
        if m["key"].startswith("s:"):
            name = m["key"][2:]
            if self.st.exists("s:" + name):
                self.st.see("s:" + name)
                self.st.selection_set("s:" + name)
            self.viewc.select([m["key"]])
            self.view_info.configure(text=m.get("tip", "") + "   (selecionado na aba 'Mapa e spawners': lá você troca o NPC)")
        else:
            self.view_info.configure(text=m.get("tip", ""))

    def _view_double(self, m):
        z = m.get("zone")
        if m["kind"] in ("link", "start") and z:
            if core.map_ref(self.proj, z):
                self.open_map(z)
            else:
                self.view_info.configure(text=f"{z} não está no mod.")

    # ================================================================== aba 2: onde aparece
    def _build_where(self):
        f = self.t_where
        top = tk.Frame(f, bg=th.PANEL)
        top.pack(fill="x", padx=12, pady=10)
        _lbl(top, "NPC:").pack(side="left")
        labels, self.w_names = self.npc_labels(False)
        self.w_cb = extras.SearchCombo(top, values=labels, width=50)
        self.w_cb.pack(side="left", padx=6)
        self.w_cb.bind("<<ComboboxSelected>>", lambda e: self.after_idle(self._where_fill), add="+")
        th.Button(top, text="Usar como NPC novo", command=self._where_use).pack(side="left", padx=6)
        th.Button(top, text="Atualizar os mapas deste NPC", command=self.refresh_npc_maps).pack(side="left")
        self.w_info = _lbl(f, "Escolha um NPC para ver em quais mapas e spawners ele aparece. Duplo clique abre o mapa.",
                           "dim", th.UI_S)
        self.w_info.pack(fill="x", padx=12)
        wf, self.wt = _tree(f, ("pts", "spw"), ("Spawners", "Nomes"), (80, 600), stretch=("spw",))
        self.wt.heading("#0", text="Mapa")
        self.wt.column("#0", width=th.px(280))
        wf.pack(fill="both", expand=True, padx=12, pady=10)
        self.wt.bind("<Double-1>", lambda e: self._where_open())

    def show_where(self, name: str):
        i = next((k for k, n in enumerate(self.w_names) if n.lower() == name.lower()), -1)
        if i >= 0:
            self.w_cb.current(i)
        self.nb.select(self.t_where)
        self._where_fill()

    def _where_fill(self):
        i = self.w_cb.current()
        self.wt.delete(*self.wt.get_children())
        if i < 0:
            return
        name = self.w_names[i]
        st = self.npcs.get(name.lower())
        res = core.where_used(self.proj, name)
        pkg, cands = core.npc_package(self.proj, st) if st is not None else (None, [])
        self.w_info.configure(text=f"{name}: {core.npc_summary(st)}   ·   som: {st.get('sounddir') or '-'}   ·   pacote: "
                                   f"{os.path.basename(pkg) if pkg else 'NÃO ENCONTRADO'}   ·   aparece em {len(res)} mapa(s)")
        for ref, names in res:
            self.wt.insert("", "end", iid="w:" + ref.rel, text=ref.rel, values=(len(names), ", ".join(names)))
        if not res:
            self.wt.insert("", "end", text="(nenhum spawner usa este NPC)")

    def _where_open(self):
        sel = [i for i in self.wt.selection() if i.startswith("w:")]
        if not sel:
            return
        rel = sel[0][2:]
        name = self.w_names[self.w_cb.current()]
        names = [n for r, ns in core.where_used(self.proj, name) if r.rel == rel for n in ns]
        self.open_map(rel, names)

    def _where_use(self):
        i = self.w_cb.current()
        if i < 0:
            return
        self.preset_npc(self.w_names[i])
        self.nb.select(self.t_map)

    def preset_npc(self, name: str):
        st = self.npcs.get(name.lower())
        if st is not None and not st.get("powerstyle") and not self.all_var.get():
            self.all_var.set(True)
            self._refill_npcs()
        i = next((k for k, n in enumerate(self.npc_names) if n.lower() == name.lower()), -1)
        if i >= 0:
            self.npc_cb.current(i)
            self._sel_changed()

    # ================================================================== aba 3: cenários
    def _build_scen(self):
        f = self.t_scen
        top = tk.Frame(f, bg=th.PANEL)
        top.pack(fill="x", padx=12, pady=10)
        _lbl(top, "Cenário:").pack(side="left")
        self.sc_cb = ttk.Combobox(top, values=core.scenario_list(), width=36, state="readonly")
        self.sc_cb.pack(side="left", padx=6)
        self.sc_cb.bind("<<ComboboxSelected>>", lambda e: self._scen_show())
        fl = th.Flow(f)
        fl.pack(fill="x", padx=12)
        fl.add(th.Button(fl, text="Aplicar cenário", style="Accent.TButton", command=self.scen_apply))
        fl.add(th.Button(fl, text="Abrir o mapa selecionado", command=self._scen_open_map))
        fl.add(th.Button(fl, text="Tirar mapa do cenário", command=self._scen_remove_map))
        fl.add(th.Button(fl, text="Excluir cenário", command=self._scen_delete))
        fl.add(th.Button(fl, text="Abrir pasta", command=lambda: (os.makedirs(core.SCENARIO_DIR, exist_ok=True),
                                                                 os.startfile(core.SCENARIO_DIR))))
        _lbl(f, "Um cenário guarda trocas de vários mapas. Monte as trocas na aba 'Mapa e spawners' e clique em "
                "'Guardar no cenário...'. Aplicar grava todos os mapas de uma vez (cada um com seu backup e Desfazer).",
             "dim", th.UI_S, wraplength=th.px(1100)).pack(fill="x", padx=12, pady=(8, 4))
        sf, self.sct = _tree(f, ("what",), ("Trocas",), (700,), stretch=("what",))
        self.sct.heading("#0", text="Mapa / spawner")
        self.sct.column("#0", width=th.px(300))
        sf.pack(fill="both", expand=True, padx=12, pady=8)

    def _scen_show(self, name=None):
        name = name or self.sc_cb.get()
        self.sct.delete(*self.sct.get_children())
        if not name:
            return
        try:
            data = core.scenario_load(name)
        except Exception as e:
            return self.sct.insert("", "end", text=f"(não consegui ler: {e})")
        for rel, m in sorted(data.get("maps", {}).items()):
            a, c = m.get("assign", {}), m.get("counts", {})
            p = self.sct.insert("", "end", iid="c:" + rel, text=rel, open=True,
                                values=(f"{len(a)} troca(s)" + (f", {len(c)} quantidade(s)" if c else ""),))
            for k in sorted(set(a) | set(c)):
                txt = ("-> " + a[k] if k in a else "") + (f"   pontos: {c[k]}" if k in c else "")
                self.sct.insert(p, "end", text=k, values=(txt,))

    def add_to_scenario(self):
        if not self.md or not (self.assign or self.counts):
            return self.status("Monte alguma troca antes de guardar no cenário.", "warn")
        names = core.scenario_list()
        cur = self.sc_cb.get() or (names[0] if names else "")
        name = simpledialog.askstring("Guardar no cenário", "Nome do cenário (existente ou novo):"
                                      + (f"\nExistentes: {', '.join(names)}" if names else ""), initialvalue=cur, parent=self)
        if not name or not name.strip():
            return
        name = name.strip()
        try:
            data = core.scenario_load(name) if name in names else {"name": name, "maps": {}}
        except Exception:
            data = {"name": name, "maps": {}}
        core.scenario_add(data, self.ref.rel, self.assign, self.counts)
        core.scenario_save(name, data)
        self.sc_cb.configure(values=core.scenario_list())
        self.sc_cb.set(name)
        self._scen_show(name)
        self.status(f"Trocas de {self.ref.name} guardadas no cenário '{name}' (não gravadas no mapa ainda).", "ok")

    def _scen_sel_map(self):
        for i in self.sct.selection():
            while self.sct.parent(i):
                i = self.sct.parent(i)
            if i.startswith("c:"):
                return i[2:]
        return None

    def _scen_open_map(self):
        rel = self._scen_sel_map()
        name = self.sc_cb.get()
        if not rel or not name:
            return
        m = core.scenario_load(name)["maps"].get(rel, {})
        self.open_map(rel)
        if self.md:
            self.assign = {k: v for k, v in m.get("assign", {}).items() if self.md.spawner(k)}
            self.counts = {k: v for k, v in m.get("counts", {}).items() if self.md.spawner(k)}
            self.fill_spawners()
            self.refresh_preview()

    def _scen_remove_map(self):
        rel, name = self._scen_sel_map(), self.sc_cb.get()
        if not rel or not name:
            return
        data = core.scenario_load(name)
        data.get("maps", {}).pop(rel, None)
        core.scenario_save(name, data)
        self._scen_show(name)

    def _scen_delete(self):
        name = self.sc_cb.get()
        if not name or not messagebox.askyesno("Excluir cenário", f"Excluir o cenário '{name}'? (os mapas não mudam)", parent=self):
            return
        try:
            os.remove(os.path.join(core.SCENARIO_DIR, name + ".json"))
        except OSError:
            pass
        self.sc_cb.configure(values=core.scenario_list())
        self.sc_cb.set("")
        self._scen_show("")

    def scen_apply(self):
        name = self.sc_cb.get()
        if not name:
            return self.status("Escolha um cenário.", "warn")
        data = core.scenario_load(name)
        plans, L = [], []
        for rel, m in sorted(data.get("maps", {}).items()):
            ref = core.map_ref(self.proj, rel)
            if not ref:
                L.append(f"! {rel}: mapa não encontrado")
                continue
            md = core.read_map(self.proj, ref)
            p = core.build_plan(self.proj, md, m.get("assign", {}), m.get("counts", {}), check_sound=True)
            missing = [k for k in list(m.get("assign", {})) + list(m.get("counts", {})) if not md.spawner(k)]
            if missing:
                p.warnings.append("spawners que não existem mais neste mapa: " + ", ".join(missing))
            if not p.changes and not p.errors:
                L.append(f"{rel}: já está como o cenário (nada muda)")
                continue
            plans.append(p)
            L += [("=" * 70), p.text(), ""]
        bad = [p for p in plans if not p.ok]
        if not plans:
            return messagebox.showinfo("Aplicar cenário", "\n".join(L) or "Nada para aplicar.", parent=self)
        if bad:
            L.insert(0, f"! {len(bad)} mapa(s) com erro não serão gravados.\n")
        if not extras.confirm_plan(self, f"Aplicar cenário '{name}'", "\n".join(L), "Aplicar e gravar"):
            return
        done = []
        for p in plans:
            if p.ok:
                try:
                    core.apply_plan(self.proj, p, label=f"cenário {name}")
                    done.append(p.md.ref.rel)
                except Exception as e:
                    import crashlog
                    crashlog.log_exception(f"Spawner: cenário {name}", e)
                    messagebox.showerror("Aplicar cenário", f"{p.md.ref.rel}: nada gravado ({e})", parent=self)
        self.fill_maps()
        self.fill_hist()
        if self.ref and self.ref.rel in done:
            self.open_map(self.ref.rel)
        self.status(f"Cenário '{name}' aplicado em {len(done)} mapa(s).", "ok")

    # ================================================================== aba 4: histórico
    def _build_hist(self):
        f = self.t_hist
        fl = th.Flow(f)
        fl.pack(fill="x", padx=12, pady=10)
        fl.add(th.Button(fl, text="Desfazer a troca selecionada", style="Accent.TButton", command=self.undo))
        fl.add(th.Button(fl, text="Abrir o mapa", command=self._hist_open))
        fl.add(th.Button(fl, text="Abrir pasta do histórico", command=lambda: (os.makedirs(core.HISTORY_DIR, exist_ok=True),
                                                                               os.startfile(core.HISTORY_DIR))))
        hf, self.ht = _tree(f, ("map", "what", "st"), ("Mapa", "Trocas", "Situação"), (220, 600, 110), show="tree headings",
                            stretch=("what",))
        self.ht.heading("#0", text="Data")
        self.ht.column("#0", width=th.px(150))
        self.ht.tag_configure("undone", foreground=th.FAINT)
        hf.pack(fill="both", expand=True, padx=12, pady=(0, 10))
        self.fill_hist()

    def fill_hist(self):
        self.ht.delete(*self.ht.get_children())
        self.hist = {r["id"]: r for r in core.history(self.proj.root)}
        for r in self.hist.values():
            what = "; ".join(f"{k}: {a} -> {b}" for k, (a, b) in r.get("assign", {}).items())
            if r.get("counts"):
                what += ("; " if what else "") + "; ".join(f"{k}: {a} -> {b} pontos" for k, (a, b) in r["counts"].items())
            if r.get("label"):
                what = f"[{r['label']}] " + what
            st = "desfeita" if r.get("undone") else "aplicada"
            self.ht.insert("", "end", iid=r["id"], text=r.get("date", ""), values=(r.get("map"), what, st),
                           tags=("undone",) if r.get("undone") else ())
        if not self.hist:
            self.ht.insert("", "end", text="(nenhuma troca ainda)")

    def _hist_sel(self):
        sel = [i for i in self.ht.selection() if i in self.hist]
        return self.hist[sel[0]] if sel else None

    def _hist_open(self):
        r = self._hist_sel()
        if r:
            self.open_map(r["map"])

    def undo(self):
        r = self._hist_sel()
        if not r:
            return self.status("Selecione uma troca no histórico.", "warn")
        if r.get("undone"):
            return self.status("Essa troca já foi desfeita.", "warn")
        later = core.later_changes(r)
        msg = f"Voltar os arquivos de {r['map']} para como estavam antes desta troca ({r.get('date')})?"
        if later:
            msg += (f"\n\nATENÇÃO: {len(later)} troca(s) feita(s) depois no mesmo mapa também vão sumir "
                    "(os arquivos voltam inteiros).")
        if not messagebox.askyesno("Desfazer", msg, parent=self):
            return
        files = core.undo(self.proj, r)
        if hasattr(self.host, "editors"):
            try:
                extras.reload_tabs(self.host, [os.path.join(self.proj.root, *p.split("/")) for p in files])
            except Exception:
                pass
        self.fill_hist()
        self.fill_maps()
        if self.ref and self.ref.rel == r["map"]:
            self.open_map(r["map"])
        self.status(f"Desfeito: {len(files)} arquivo(s) de {r['map']} voltaram.", "ok")

    # ================================================================== aba 5: guia
    def _build_help(self):
        t = extras._text(self.t_help)
        t.pack(fill="both", expand=True, padx=12, pady=12)
        extras.show_plan(t, HELP)

    def _tab_changed(self):
        if self.nb.select() == str(self.t_view):
            self.after(30, lambda: self.fill_view(fit=True))
        if self.nb.select() == str(self.t_hist):
            self.fill_hist()
