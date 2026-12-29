"""Aba Animações do Conversor: FBX do DC Unchained e do Justice League Superhero, KF do Freedom Force -> animações do MUA."""
from __future__ import annotations

import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import theme as th

from . import animacoes as an
from . import core, dependencias as dep
from .modelo import ErroConversao, need
from .ui import OFF, ON, Aba, arvore, duas_colunas, lbl, painel_lateral, paragrafo, titulo

PERFIS = core.COM_ANIMACAO


class AbaAnimacoes(Aba):
    def __init__(self, win):
        super().__init__(win)
        self.cl = None
        self.itens: list[dict] = []          # {"usar", "slot", "clipes"}
        self._tools = getattr(win.host, "anim_tools", None)
        c, pe = painel_lateral(self, 300)
        titulo(c, "1. Arquivo com animações")
        self.exs = [x for x in core.exemplos() if x["perfil"] in {p.id for p in PERFIS}]
        if self.exs:
            lbl(c, "Exemplos que já convertemos", "dim", th.UI_S).pack(fill="x")
            self.ex = ttk.Combobox(c, state="readonly", values=[x["nome"] for x in self.exs])
            self.ex.set("Abrir um exemplo...")
            self.ex.pack(fill="x", pady=(0, 6))
            self.ex.bind("<<ComboboxSelected>>", lambda e: self.abrir(self.exs[self.ex.current()]["origem"], self.exs[self.ex.current()]["perfil"]))
        lbl(c, "De qual jogo é o arquivo", "dim", th.UI_S).pack(fill="x")
        self.pf = ttk.Combobox(c, state="readonly", values=[p.nome for p in PERFIS])
        self.pf.current(0)
        self.pf.pack(fill="x")
        self.pf.bind("<<ComboboxSelected>>", lambda e: self._dica())
        th.Button(c, text="Abrir arquivo...", command=self.escolher).pack(fill="x", pady=(6, 0))
        self.dica = paragrafo(c, "")
        self.dica.pack(fill="x", pady=4)
        self._dica()
        titulo(c, "2. Conjunto")
        lbl(c, "Nome do conjunto (vazio = só arquivos soltos)", "dim", th.UI_S).pack(fill="x")
        self.conj = tk.StringVar()
        ttk.Entry(c, textvariable=self.conj).pack(fill="x")
        paragrafo(c, "O conjunto é um .igb só, com todas as animações marcadas. Os arquivos soltos servem para levar uma animação para um "
                  "personagem que já existe, pela tela Animações do Studio.").pack(fill="x", pady=4)
        titulo(c, "Como sai")
        paragrafo(c, "Parado, andar e correr repetem; golpe e poder tocam uma vez. Para mudar, clique em sim ou não na coluna Repete. Andar e correr levam a velocidade no chão, senão o personagem "
                  "corre sem sair do lugar. Os golpes são encurtados para o ritmo do jogo.").pack(fill="x")
        self.preso = tk.BooleanVar(value=True)
        th.Check(c, text="Prender no chão o pé apoiado", variable=self.preso, command=self._preso).pack(anchor="w", pady=(6, 2))
        paragrafo(c, "Sem isso o pé escorrega, porque as pernas do outro jogo têm outra proporção. Quem voa ou salta continua no ar.").pack(fill="x")
        self.b = th.Button(pe, text="Converter animações...", style="Accent.TButton", command=self.converter, state="disabled")
        self.b.pack(fill="x")

        from galeria.ui import ModelView
        g, d = duas_colunas(self)
        self.view = ModelView(d, bg=th.BG, allow_gpu=True)
        self.view.pack(fill="both", expand=True)
        self.cab = lbl(g, "Nenhum arquivo aberto", "strong", th.UI_B)
        self.cab.pack(fill="x")
        paragrafo(g, "Clique na caixa para ligar ou desligar, e em Repete para escolher se é loop. As primeiras já vêm com o nome que o MUA usa; o resto do arquivo vem desligado.").pack(fill="x")
        mo = th.Flow(g)
        mo.pack(fill="x", pady=(4, 0))
        self.modo = tk.StringVar(value="sugestao")
        for v, t, d in (("sugestao", "Sugestão pronta", "As animações já com o nome do MUA, e as partes de um poder juntas"),
                        ("todas", "Todas do arquivo", "Cada animação do arquivo sozinha, com o nome original, inclusive as cópias para a câmera")):
            r = th.Radio(mo, text=t, value=v, variable=self.modo, command=self._trocar_modo)
            th.tooltip(r, d)
            mo.add(r)
        ed = tk.Frame(g, bg=th.BG)
        ed.pack(side="bottom", fill="x", pady=(6, 0))
        lbl(ed, "Nome no MUA", "dim", th.UI_S).pack(side="left")
        self.slot = tk.StringVar()
        cb = ttk.Combobox(ed, textvariable=self.slot, values=an.SLOTS, width=8)
        cb.bind("<<ComboboxSelected>>", lambda e: self.renomear())
        cb.bind("<Return>", lambda e: self.renomear())
        th.Button(ed, text="Ver", command=self.ver).pack(side="right")
        th.Button(ed, text="Trocar nome", command=self.renomear).pack(side="right", padx=(0, 6))
        cb.pack(side="left", padx=6, fill="x", expand=True)   # por último: o campo cede espaço, os botões não
        fl = th.Flow(g)
        fl.pack(fill="x", pady=(4, 0))
        fl.add(th.Button(fl, text="Marcar todas", command=lambda: self.marcar(True)))
        fl.add(th.Button(fl, text="Desmarcar todas", command=lambda: self.marcar(False)))
        self.laco = tk.BooleanVar()
        self.c_laco = th.Check(g, text="Repete sem parar (loop)", variable=self.laco, command=self._mudar_laco)
        self.c_laco.pack(side="bottom", anchor="w", pady=(4, 0))
        self.acerto = lbl(g, "", "dim", th.UI_S)
        self.acerto.pack(side="bottom", fill="x", pady=(4, 0))
        f, self.t = arvore(g, [("slot", "Nome no MUA", 120), ("cl", "Vem de", 130), ("dur", "Segundos", 65), ("rep", "Repete", 55)], selectmode="browse", height=6)
        f.pack(fill="both", expand=True, pady=(4, 0))
        self.t.tag_configure("off", foreground=th.DIM)
        self.t.bind("<Button-1>", self._clique)
        self.t.bind("<Double-1>", lambda e: self.ver())
        self.t.bind("<<TreeviewSelect>>", lambda e: self._escolhida())

    def ferramentas(self):
        if self._tools is None:
            import anims
            self._tools = anims.AnimTools(self.proj)
        return self._tools

    def escolher(self):
        p = PERFIS[self.pf.current()]
        f = filedialog.askopenfilename(parent=self, title="Abrir arquivo", filetypes=[(p.nome, " ".join("*" + e for e in p.ext))], initialdir=dep.ler_ajustes().get("pasta_modelos") or None)
        if f:
            self.abrir(f, p.id)

    def _dica(self):
        p = PERFIS[self.pf.current()]
        self.dica.configure(text=p.dica if p.id == "freedom" else "FBX deste jogo, com o esqueleto junto. É lido pelo Blender.")

    @staticmethod
    def _repete(x) -> bool:
        """A escolha da pessoa; sem escolha, o nome decide."""
        return an.repete(x["slot"]) if x.get("laco") is None else x["laco"]

    def _mudar_laco(self):
        s = self.t.selection()
        if s:
            self.itens[int(s[0])]["laco"] = self.laco.get()
            self.lista()
            self.ver()

    def _escolhida(self):
        s = self.t.selection()
        if not s or not self.cl:
            return
        x = self.itens[int(s[0])]
        self.slot.set(x["slot"])
        self.laco.set(self._repete(x))
        L = self.cl.acerto(x["slot"], x["clipes"])
        g = ", ".join(f"{p}%" for p, t in L if t == "golpe")
        m = ", ".join(f"{p}%" for p, t in L)
        self.acerto.configure(text=f"O golpe acerta aos {g} da animação." if g else f"O projétil sai aos {m} da animação." if m else "")

    def abrir(self, arquivo, perfil):
        self.pf.current([p.id for p in PERFIS].index(perfil))
        self._dica()

        def pronto(cl):
            self.cl = cl
            cl.prender = self.preso.get()
            S = cl.sugestao()
            usados = {k for v in S.values() for k in v}
            sug = [dict(usar=True, slot=s, clipes=v) for s, v in S.items()]
            nomes = set(S)
            for k in cl.C:
                if k not in usados and k not in cl.copias:
                    n = k[:40] if k not in nomes else ("orig_" + k)[:40]
                    nomes.add(n)
                    sug.append(dict(usar=False, slot=n, clipes=[k]))
            # cada modo guarda as próprias escolhas; sem sugestão (arquivo de nomes estranhos) vai direto para todas
            self.listas = dict(sugestao=sug, todas=[dict(usar=False, slot=k[:40], clipes=[k]) for k in cl.C])
            self.modo.set("sugestao" if S else "todas")
            self.itens = self.listas[self.modo.get()]
            self.conj.set(re.sub(r"[^a-z0-9_]+", "_", cl.nome.lower())[:40])
            self.lista()
            if self.itens:
                self.t.selection_set("0")
                self.ver()
        self.rodar("Lendo as animações..." if perfil == "freedom" else "Lendo as animações no Blender...", lambda _d: an.Clipes(arquivo, perfil), pronto)

    def _trocar_modo(self):
        if not self.cl:
            return
        s = self.t.selection()
        era = self.itens[int(s[0])]["clipes"][0] if s else None
        self.itens = self.listas[self.modo.get()]
        self.t.selection_set([])
        self.lista()
        i = next((i for i, x in enumerate(self.itens) if era in x["clipes"]), 0)      # continua na mesma animação
        if self.itens:
            self.t.selection_set(str(i))
            self.t.see(str(i))

    def _preso(self):
        if self.cl:
            self.cl.prender = self.preso.get()
            self.ver()

    def lista(self):
        s = self.t.selection()
        self.t.delete(*self.t.get_children())
        for i, x in enumerate(self.itens):
            self.t.insert("", "end", iid=str(i), text=f"{ON if x['usar'] else OFF}  {x['slot']}", tags=() if x["usar"] else ("off",),
                          values=(" + ".join(x["clipes"]), f"{sum(self.cl.duracao(k) for k in x['clipes']):.1f}", "sim" if self._repete(x) else "não"))
        self.t.selection_set([q for q in s if self.t.exists(q)])
        self.b.configure(state="normal" if any(x["usar"] for x in self.itens) else "disabled")
        self.cab.configure(text=f"{self.cl.nome}  ·  {sum(x['usar'] for x in self.itens)} de {len(self.itens)} animações marcadas")

    def marcar(self, usar: bool):
        for x in self.itens:
            x["usar"] = usar
        if self.itens:
            self.lista()

    def _clique(self, e):
        r = self.t.identify_row(e.y)
        if r and self.t.identify_column(e.x) == "#0" and e.x < th.px(40):
            self.itens[int(r)]["usar"] ^= True
            self.lista()
            return "break"
        if r and self.t.identify_column(e.x) == "#3":
            x = self.itens[int(r)]
            x["laco"] = not self._repete(x)
            self.t.selection_set(r)
            self.lista()
            self._escolhida()
            return "break"

    def renomear(self):
        s, n = self.t.selection(), self.slot.get().strip().lower()
        if not s:
            return
        if not re.fullmatch(r"[a-z0-9_]{1,40}", n):
            return messagebox.showerror("Conversor", "Use só letras minúsculas sem acento, números e _.", parent=self)
        self.itens[int(s[0])].update(slot=n, usar=True)
        self.lista()
        self._escolhida()

    def _skin(self) -> bytes:
        """Boneco da prévia: o último modelo convertido ou uma skin do jogo aberto."""
        a = self.win.abas["modelo"]
        if a.res:
            return a._escolhido().dados
        p = os.path.join(self.proj.root, "actors")
        for f in ["3511.igb", *sorted(x for x in os.listdir(p) if re.fullmatch(r"\d{3,5}\.igb", x))[:40]]:
            try:
                with open(os.path.join(p, f), "rb") as fh:
                    d = fh.read()
                if b"Bip01 R Hand" in d:
                    return d
            except OSError:
                continue
        raise ErroConversao("Não achei uma skin para mostrar a animação. Converta um modelo antes.")

    def ver(self):
        s = self.t.selection()
        if not s or not self.cl:
            return
        x = self.itens[int(s[0])]

        def faz(_d):
            t = self.ferramentas()
            need(t.bin, "Não achei as ferramentas de animação do Studio.")
            return self._repete(x), self.cl.gravar(os.path.join(dep.pasta_temp(), "ver"), x["slot"], x["clipes"], t.bin, self._repete(x)), self._skin()

        def pronto(r):
            from galeria import igb
            self.view.set_model(igb.load_model(r[2]))
            self.view.loop.set(r[0])                     # a prévia repete ou para, como no jogo
            if self.view.set_animations(r[2], [r[1]]) and self.view._anim_names[1:]:
                self.view.anim_cb.current(1)
                self.view._pick_anim()
                if not self.view.playing:
                    self.view.toggle_play()
        self.rodar("Preparando a prévia...", faz, pronto, self.view)

    def converter(self):
        it = [(x["slot"], x["clipes"], self._repete(x)) for x in self.itens if x["usar"]]
        d = filedialog.askdirectory(parent=self, title="Salvar em qual pasta", initialdir=dep.ler_ajustes().get("pasta_saida") or None)
        if d:
            dep.gravar_ajustes(pasta_saida=d)
            self.gravar_em(d, it)

    def gravar_em(self, d, it):
        nome = self.conj.get().strip()
        soltas = os.path.join(d, f"animacoes_{nome or self.cl.nome.lower()}")

        def pronto(r):
            self.ultimo = r
            t = f"{len(r['soltas'])} animações em {soltas}" + (f"\n\nConjunto: {r['conjunto']}" if r["conjunto"] else "")
            if r["erros"]:
                t += "\n\nFicaram de fora:\n" + "\n".join(r["erros"][:6])
            messagebox.showinfo("Conversor", t, parent=self)
        self.rodar("Convertendo...", lambda diz: an.converter(self.cl, it, soltas, self.ferramentas(), nome,
                                                             lambda i, n, s: diz(f"{i + 1} de {n}: {s}" if i < n else "Montando o conjunto...")), pronto)
