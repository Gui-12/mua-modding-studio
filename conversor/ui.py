"""Janela do Conversor: modelo de outro jogo -> skin, animações, ajuste simples de pesos e esqueletos base.

Recebe um 'host' com .proj (o App do MUA Studio ou o StandaloneHost de __main__.py). Não importa app.py."""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import extras
import theme as th

from . import core, dependencias as dep, ligacoes, moldes
from .previa import Previa
from .modelo import ALFAS, OSSOS_PRENDER, PAPEIS, ErroConversao

ON, OFF = "☑", "☐"
AVISO_EXTERNO = ("Aqui dá para fazer só ajustes simples. Para mexer mais fundo em pesos, malha ou esqueleto, use um programa externo, "
                 "como 3ds Max ou Blender.")


def lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", None) or parent["bg"]
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "err": th.ERR_SOFT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


def paragrafo(parent, text="", kind="dim", font=None, **kw):
    """Texto que quebra na largura que tiver."""
    w = lbl(parent, text, kind, font or th.UI_S, wraplength=th.px(300), **kw)

    def quebrar(e):
        novo = max(120, e.width - 4)
        if abs(novo - int(str(w.cget("wraplength")))) > 4:   # diferença mínima não refaz (evita vaivém com a coluna)
            w.configure(wraplength=novo)
    w.bind("<Configure>", quebrar)
    return w


def numero(v, padrao=0.0) -> float:
    try:
        return float(str(v).replace(",", ".").strip() or padrao)
    except ValueError:
        raise ErroConversao(f"\"{v}\" não é um número.") from None


def arvore(parent, colunas, **kw):
    """Treeview com rolagem. colunas = [(id, título, largura)]; a primeira é a do texto."""
    f = ttk.Frame(parent)
    t = ttk.Treeview(f, columns=[c[0] for c in colunas[1:]], show="tree headings", **kw)
    for i, (c, nome, larg) in enumerate(colunas):
        k = "#0" if i == 0 else c
        t.heading(k, text=nome, anchor="w")
        t.column(k, width=th.px(larg), minwidth=th.px(40), stretch=i == 0, anchor="w")
    sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
    t.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    t.pack(fill="both", expand=True)
    th.tree_tooltips(t)
    return f, t


def painel_lateral(parent, largura=360):
    """Coluna da esquerda: área rolável + rodapé fixo para os botões principais."""
    box = tk.Frame(parent, bg=th.PANEL, width=th.px(largura))
    box.pack_propagate(False)
    box.pack(side="left", fill="y")
    pe = tk.Frame(box, bg=th.PANEL)
    pe.pack(side="bottom", fill="x", padx=10, pady=8)
    sc = th.ScrollFrame(box, bg=th.PANEL)
    sc.pack(fill="both", expand=True)
    c = tk.Frame(sc.inner, bg=th.PANEL)
    c.pack(fill="both", expand=True, padx=10, pady=(4, 8))
    return c, pe


def duas_colunas(aba):
    """(meio, direita) ao lado do painel: o meio fica com um pouco mais da metade, em qualquer largura de janela."""
    f = tk.Frame(aba, bg=th.BG)
    f.pack(side="left", fill="both", expand=True, padx=8, pady=8)
    f.rowconfigure(0, weight=1)
    f.columnconfigure(0, weight=11, uniform="m")
    f.columnconfigure(1, weight=9, uniform="m")
    m, d = tk.Frame(f, bg=th.BG), tk.Frame(f, bg=th.BG)
    m.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
    d.grid(row=0, column=1, sticky="nsew")
    for x in (m, d):
        x.pack_propagate(False)
    return m, d


def titulo(parent, text):
    lbl(parent, text, "strong", th.UI_B).pack(fill="x", pady=(10, 3))


class Aba(tk.Frame):
    def __init__(self, win):
        super().__init__(win.nb, bg=th.BG)
        self.win, self.proj = win, win.proj
        self.ocupado = False

    def rodar(self, texto, func, pronto, onde=None):
        """func() fora da tela; pronto(resultado) de volta nela. Um serviço por vez em cada aba."""
        if self.ocupado:
            return th.toast(self, "Espere terminar o que já está em andamento.", kind="warn")
        self.ocupado = True
        veu = th.busy(onde or self, texto)
        r: dict = {"msg": texto}

        def faz():
            try:
                r["ok"] = func(lambda m: r.__setitem__("msg", m))
            except ErroConversao as e:
                r["erro"] = str(e)
            except Exception as e:  # noqa: BLE001  arquivo estranho não pode derrubar a janela
                import crashlog
                crashlog.log_exception("Conversor", e)
                r["erro"] = f"Não consegui terminar: {type(e).__name__}: {e}"
            r["fim"] = True
        threading.Thread(target=faz, daemon=True).start()

        def olha():
            if not self.winfo_exists():
                return
            if "fim" not in r:
                veu.say(r["msg"])
                self.after(80, olha)
                return
            self.ocupado = False
            veu.close()
            if "erro" in r:
                messagebox.showerror("Conversor", r["erro"], parent=self)
            else:
                try:
                    pronto(r["ok"])
                except ErroConversao as e:
                    messagebox.showerror("Conversor", str(e), parent=self)
        self.after(60, olha)

    def tentar(self, f, *a):
        try:
            return f(*a)
        except ErroConversao as e:
            messagebox.showerror("Conversor", str(e), parent=self)


# ================================================================== aba Modelo
class AbaModelo(Aba):
    def __init__(self, win):
        super().__init__(win)
        self.m = None               # modelo aberto
        self.res = None             # último resultado
        self.receita = None
        self._gerado = None         # o que valia quando converteu
        self.previa = None          # peças do arquivo, para ver o que está ligado
        self.vista, self._ultima = "pecas", ""      # o que a prévia mostra: "pecas", "" (convertido) ou "_armas"
        self._marcadas = ()
        c, pe = painel_lateral(self, 312)
        titulo(c, "1. Modelo de origem")
        self.exs = core.exemplos()
        if self.exs:
            lbl(c, "Exemplos que já convertemos", "dim", th.UI_S).pack(fill="x")
            self.ex = ttk.Combobox(c, state="readonly", values=[x["nome"] for x in self.exs])
            self.ex.set("Abrir um exemplo...")
            self.ex.pack(fill="x", pady=(0, 6))
            self.ex.bind("<<ComboboxSelected>>", lambda e: self.abrir_exemplo(self.ex.current()))
        lbl(c, "De qual jogo é o modelo", "dim", th.UI_S).pack(fill="x")
        self.pf = ttk.Combobox(c, state="readonly", values=[p.nome for p in core.PERFIS])
        self.pf.current(0)
        self.pf.pack(fill="x")
        self.pf.bind("<<ComboboxSelected>>", lambda e: self._dica())
        self.dica = paragrafo(c)
        self.dica.pack(fill="x", pady=3)
        th.Button(c, text="Abrir modelo...", command=self.escolher).pack(fill="x", pady=(2, 0))
        titulo(c, "2. Esqueleto base")
        self.mol = ttk.Combobox(c, state="readonly")
        self.mol.pack(fill="x")
        self.mol_txt = paragrafo(c, "Abra um modelo: o molde é sugerido pela largura dos ombros. Você pode trocar.")
        self.mol_txt.pack(fill="x", pady=3)
        titulo(c, "3. Ossos do modelo")
        self.b_ossos = th.Button(c, text="Ligar ossos...", command=self.ossos)
        self.b_ossos.pack(fill="x")
        th.tooltip(self.b_ossos, "Escolha em que osso do MUA fica preso cada osso do modelo, como os da capa")
        self.oss_txt = paragrafo(c, "Automático. Serve para prender a capa inteira no Spine2, por exemplo.")
        self.oss_txt.pack(fill="x", pady=3)
        titulo(c, "4. Opções")
        self.nome = tk.StringVar()
        self.limite = tk.StringVar(value=str(core.LIMITE_TRIS))
        self.pe = tk.StringVar(value="0")
        for t, v, d in (("Nome do arquivo", self.nome, "O jogo usa o número da skin (ex.: 3935). É só o nome, sem .igb."),
                        ("Máximo de triângulos", self.limite, "Acima disso a malha é reduzida no Blender. 0 = nunca reduzir."),
                        ("Baixar os pés em", self.pe, "Se o personagem ficar flutuando, aumente aos poucos (o Jiraiya usou 1,3).")):
            f = tk.Frame(c, bg=th.PANEL)
            f.pack(fill="x", pady=2)
            q = lbl(f, t)
            q.pack(side="left")
            e = ttk.Entry(f, textvariable=v, width=14)
            e.pack(side="right")
            th.tooltip(q, d)
            th.tooltip(e, d)
        self.claro = tk.IntVar(value=0)
        self.capa = tk.IntVar(value=1)
        th.Check(c, text="Clarear a textura (DC Legends)", variable=self.claro).pack(anchor="w", pady=(6, 2))
        th.Check(c, text="Assentar a capa como no jogo", variable=self.capa).pack(anchor="w", pady=2)
        self.b_conv = th.Button(pe, text="Converter", style="Accent.TButton", command=self.converter)
        self.b_conv.pack(fill="x")
        f = tk.Frame(pe, bg=th.PANEL)
        f.pack(fill="x", pady=(6, 0))
        self.b_salva = th.Button(f, text="Salvar em...", command=self.salvar)
        self.b_salva.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.b_peso = th.Button(f, text="Ajustar pesos", command=self.pesos)
        self.b_peso.pack(side="left", fill="x", expand=True)

        from galeria.ui import ModelView
        g, d = duas_colunas(self)
        self.f_ver = tk.Frame(d, bg=th.BG)
        lbl(self.f_ver, "Mostrar", "dim", th.UI_S).pack(side="left", padx=(0, 6))
        self.b_ver = ttk.Combobox(self.f_ver, state="readonly", width=24)
        self.b_ver.pack(side="left")
        self.b_ver.bind("<<ComboboxSelected>>", lambda e: self._trocar_vista())
        self.view = ModelView(d, bg=th.BG, allow_gpu=True)
        self.view.pack(fill="both", expand=True)
        self._meio(g)
        self._dica()
        self.moldes()
        self._botoes()

    def _meio(self, g):
        self.cab = lbl(g, "Nenhum modelo aberto", "strong", th.UI_B)
        self.cab.pack(fill="x")
        paragrafo(g, "Clique na caixa: a peça desligada some da prévia. Clique no nome: a peça escolhida fica laranja e pode ser mudada embaixo.").pack(fill="x")
        ed = tk.Frame(g, bg=th.BG)
        self.log = tk.Text(g, height=5, wrap="word", bg=th.PANEL, fg=th.FG, font=th.UI_S, relief="flat", highlightthickness=0, padx=8, pady=5)
        self.log.pack(side="bottom", fill="x")
        ed.pack(side="bottom", fill="x", pady=6)
        f, self.t = arvore(g, [("peca", "Peça", 120), ("tris", "Triângulos", 72), ("papel", "Vira", 90), ("tex", "Textura", 105)], selectmode="extended", height=6)
        f.pack(fill="both", expand=True, pady=(4, 0))
        self.t.tag_configure("off", foreground=th.DIM)
        self.t.tag_configure("falta", foreground=th.ERR_SOFT)
        self.t.bind("<Button-1>", self._clique)
        self.t.bind("<space>", lambda e: self._ligar(self.t.selection()) or "break")
        self.t.bind("<<TreeviewSelect>>", lambda e: self._escolheu())
        self.v = {k: tk.StringVar() for k in ("papel", "osso", "segment", "textura", "alfa", "reducao")}
        self.c = {}
        ed.columnconfigure((1, 3), weight=1, uniform="c")

        def campo(li, co, texto, k, valores=None, dica=""):
            q = lbl(ed, texto, "dim", th.UI_S)
            q.grid(row=li, column=co, sticky="w", padx=(0 if co == 0 else 10, 5), pady=2)
            w = ttk.Combobox(ed, textvariable=self.v[k], values=valores or [], width=8,
                             state="readonly" if k in ("papel", "alfa", "textura", "osso") else "normal") if valores is not None else ttk.Entry(
                ed, textvariable=self.v[k], width=8)
            w.grid(row=li, column=co + 1, sticky="ew", pady=2)
            self.c[k] = w
            w.bind("<<ComboboxSelected>>", lambda e: self._grava_peca(k))
            w.bind("<Return>", lambda e: self._grava_peca(k))
            w.bind("<FocusOut>", lambda e: self._grava_peca(k) if k in ("segment", "reducao") else None)
            if dica:
                th.tooltip(w, dica)
            return w
        campo(0, 0, "Vira", "papel", list(PAPEIS.values()), "Corpo dobra com o esqueleto. Capa pende das costas. Rígida e Segment ficam presas "
              "inteiras num osso; o Segment aparece e some pelo nome, como as armas do Nightwing.")
        campo(0, 2, "Preso em", "osso", list(OSSOS_PRENDER), "Só vale para peça rígida ou segment.")
        self.c_tex = campo(1, 0, "Textura", "textura", [], "A primeira da lista é a que combinou melhor com o modelo.")
        campo(1, 2, "Nome do segment", "segment", None, "Ex.: sword_r_hand. É o nome usado no powerstyle para mostrar e esconder.")
        campo(2, 0, "Transparência", "alfa", list(ALFAS.values()), "Recortada: cabelo e renda. Translúcida: vidro e energia.")
        campo(2, 2, "Manter % da malha", "reducao", None, "Ex.: 45 deixa 45% dos triângulos desta peça. Vazio = automático.")

    def _dica(self):
        p = core.PERFIS[self.pf.current()]
        self.dica.configure(text=p.dica)
        self.claro.set(int(p.clarear))

    def moldes(self, escolher=None):
        """Atualiza a lista de moldes (também quando a aba Esqueletos muda)."""
        self.L = moldes.lista()
        self.mol["values"] = [x[1] for x in self.L]
        ids = [x[0] for x in self.L]
        k = escolher or getattr(self, "molde_id", None)
        if k not in ids:
            k = moldes.padrao(self.m.tipo_provavel() if self.m else "M")
        self.mol.current(ids.index(k))
        self.molde_id = k
        self.mol.bind("<<ComboboxSelected>>", lambda e: setattr(self, "molde_id", self.L[self.mol.current()][0]))

    def _botoes(self):
        self.b_conv.configure(state="normal" if self.m else "disabled")
        self.b_ossos.configure(state="normal" if self.m and self.m.ossos else "disabled")
        for b in (self.b_salva, self.b_peso):
            b.configure(state="normal" if self.res else "disabled")
        self.V = [("pecas", "Peças do arquivo")] + [(k, "Convertido" if len(self.res) == 1 else "Convertido, com armas" if k else "Convertido, sem armas")
                                                    for k in self.res or {}]
        self.b_ver["values"] = [x[1] for x in self.V]
        self.b_ver.current(next((i for i, x in enumerate(self.V) if x[0] == self.vista), 0))
        if self.m:
            self.f_ver.pack(side="top", fill="x", pady=(0, 4), before=self.view)
        else:
            self.f_ver.pack_forget()

    # ---- abrir
    def escolher(self):
        p = core.PERFIS[self.pf.current()]
        f = filedialog.askopenfilename(parent=self, title="Abrir modelo", initialdir=dep.ler_ajustes().get("pasta_modelos") or None,
                                       filetypes=[(p.nome, " ".join("*" + e for e in p.ext)), ("Modelos", "*.psk *.pskx *.xps *.mesh *.ascii *.fbx *.glb *.gltf *.obj"), ("Todos", "*.*")])
        if f:
            dep.gravar_ajustes(pasta_modelos=os.path.dirname(f))
            pf = p.id
            if os.path.splitext(f)[1].lower() not in p.ext:
                pf = core.perfil_provavel(f)
            self.abrir(f, pf)

    def abrir_exemplo(self, i):
        x = self.exs[i]
        self.abrir(x["origem"], x["perfil"], x)

    def abrir(self, arquivo, perfil, receita=None):
        self.pf.current([p.id for p in core.PERFIS].index(perfil))
        self._dica()

        def faz(_diz):
            m = core.abrir(arquivo, perfil)
            if receita:
                core.aplicar_receita(m, receita)
            return m, Previa(m)

        def pronto(r):
            m, self.previa = r
            self.m, self.res, self.receita = m, None, receita
            self.vista, self._ultima, self._marcadas = "pecas", "", ()
            tipo = m.tipo_provavel()
            self.nome.set("".join(c if c.isascii() and (c.isalnum() or c in "_-") else "_" for c in m.nome)[:40])
            self.pe.set(str((receita or {}).get("perna", 0)))
            self.moldes((receita or {}).get("molde") or moldes.padrao(tipo))
            self.mol_txt.configure(text=f"Pelo ombro parece: {moldes.TIPOS[tipo].lower()}. Troque se não combinar.")
            self.cab.configure(text=f"{m.nome}  ·  {m.tris_usados()} triângulos ligados")
            self.diz(([receita["nota"]] if receita else []) + m.log)
            self._ossos_txt()
            self.lista()
            self._botoes()
            self.mostrar()
            if m.generico and not m.template:
                return self.ossos()
            if m.tris_usados() <= 20000:
                self.converter()
        self.rodar("Abrindo o modelo...", faz, pronto)

    def _ossos_txt(self):
        if self.m.generico:
            t = self.m.template
            return self.oss_txt.configure(text="O arquivo não tem esqueleto; os ossos foram criados aqui." if self.m.sem_ossos else
                                          f"Template \"{t}\": {len(self.m.mapa)} ossos ligados." if t else
                                          f"{len(self.m.mapa)} ossos ligados por você." if self.m.confirmado else
                                          "Ainda não existe template para este esqueleto. Ligue os ossos.")
        n, b = len(self.m.mapa), ligacoes.reconhecer(self.m.ossos)
        self.oss_txt.configure(text=f"{n} ossos presos onde você escolheu." if n else f"Automático. O template \"{b}\" combina com este modelo: abra para usar." if b else
                               "Automático. Serve para prender a capa inteira no Spine2, por exemplo.")

    def ossos(self):
        from .ui_ossos import JanelaOssos

        def pronto():
            self._ossos_txt()
            self.lista()
            if self.m.generico:                      # agora dá para medir o ombro e escolher o tipo de corpo
                tipo = self.m.tipo_provavel()
                self.moldes(moldes.padrao(tipo))
                self.mol_txt.configure(text=f"Pelo ombro parece: {moldes.TIPOS[tipo].lower()}. Troque se não combinar.")
            self.converter()
        return JanelaOssos(self, self.m, pronto)

    def diz(self, linhas):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("1.0", "\n".join("• " + x for x in linhas))
        self.log.configure(state="disabled")

    # ---- peças
    def lista(self):
        sel = self.t.selection()
        self.t.delete(*self.t.get_children())
        for i, p in enumerate(self.m.pecas):
            if p.tris:
                papel = PAPEIS[p.papel].split(" (")[0] + (f": {p.osso}" if p.papel in ("rigida", "segment") else "")
                self.t.insert("", "end", iid=str(i), text=f"{ON if p.usar else OFF}  {p.nome}",
                              values=(p.tris, papel, os.path.basename(p.textura) if p.textura else "falta escolher"),
                              tags=("off",) if not p.usar else ("falta",) if not p.textura else ())
        self.t.selection_set([s for s in sel if self.t.exists(s)])
        self.cab.configure(text=f"{self.m.nome}  ·  {self.m.tris_usados()} triângulos ligados")

    def _clique(self, e):
        r = self.t.identify_row(e.y)
        if r and self.t.identify_column(e.x) == "#0" and e.x < th.px(40):
            if r not in self.t.selection():
                self.t.selection_set(r)
            self._ligar([r])
            return "break"

    def _ligar(self, ids):
        if self.m and ids:
            v = not self.m.pecas[int(ids[0])].usar
            for i in ids:
                self.m.pecas[int(i)].usar = v
            self.lista()
            self._ver_pecas()

    def _escolheu(self):
        """Peça escolhida na lista: mostra qual é. Só quando a escolha mudou, porque refazer a lista também avisa."""
        self._le_peca()
        s = tuple(self.t.selection())
        if s != self._marcadas:
            self._marcadas = s
            if s:
                self._ver_pecas()

    def _ver_pecas(self):
        self.vista = "pecas"
        self._botoes()
        self.mostrar()

    def _trocar_vista(self):
        self.vista = self.V[self.b_ver.current()][0]
        if self.vista != "pecas" and self._gerado != self._estado():
            return self.converter()                  # as peças mudaram depois da conversão
        self.mostrar()

    def _sel(self):
        return [self.m.pecas[int(i)] for i in self.t.selection()] if self.m else []

    def _le_peca(self):
        s = self._sel()
        if not s:
            return
        p = s[0]
        nomes = list(dict.fromkeys(p.candidatas + [f for f in self.m.imagens if f not in p.candidatas]))
        if p.textura and p.textura not in nomes:
            nomes.insert(0, p.textura)
        self._tex = nomes
        self.c_tex["values"] = [os.path.basename(f) for f in nomes] + ["Outra imagem..."]
        self.c["papel"].current(list(PAPEIS).index(p.papel))
        self.v["osso"].set(p.osso)
        self.v["segment"].set(p.segment)
        self.v["textura"].set(os.path.basename(p.textura) if p.textura else "")
        self.c["alfa"].current(list(ALFAS).index(p.alfa))
        self.v["reducao"].set("" if p.reducao is None else f"{p.reducao * 100:g}")

    def _grava_peca(self, k):
        s = self._sel()
        if not s:
            return
        v = self.v[k].get()
        if k == "textura":
            i = self.c_tex.current()
            if i == len(self._tex):
                v = filedialog.askopenfilename(parent=self, title="Escolher textura", initialdir=os.path.dirname(self.m.arquivo),
                                               filetypes=[("Imagens", "*.png *.dds *.tga *.jpg *.bmp"), ("Todos", "*.*")])
                if not v:
                    return self._le_peca()
            elif i >= 0:
                v = self._tex[i]
            else:
                return
        elif k in ("papel", "alfa"):
            i = self.c[k].current()              # pela posição: o texto pode estar traduzido
            if i < 0:
                return
            v = list(PAPEIS if k == "papel" else ALFAS)[i]
        elif k == "reducao":
            try:
                v = None if not v.strip() else max(.02, min(1.0, numero(v.replace("%", "")) / 100))
            except ErroConversao:
                return self._le_peca()
        elif k == "segment":
            v = v.strip()
        for p in s:
            setattr(p, k, v)
            if k == "alfa" and v == "recorte":
                p.dupla = True
        self.lista()
        if k in ("textura", "alfa"):
            self._ver_pecas()

    # ---- converter e salvar
    def _estado(self):
        return (repr(self.m.pecas), repr(sorted(self.m.mapa.items())), self.m.endireitar, self.molde_id, self.nome.get(), self.limite.get(), self.pe.get(), self.claro.get(), self.capa.get())

    def converter(self, depois=None):
        if not self.m:
            return
        if self.m.generico and not (self.m.template or self.m.confirmado):
            return self.ossos()
        arg = self.tentar(lambda: (self.molde_id, self.nome.get().strip(), core.Opcoes(perna=numero(self.pe.get()), capa=bool(self.capa.get())),
                                   int(numero(self.limite.get())), bool(self.claro.get())))
        if arg is None:
            return
        m, est = self.m, self._estado()

        def pronto(r):
            self.res, self._gerado = r, est
            n = r.get("_armas") or r[""]
            self.diz(([self.receita["nota"]] if self.receita else []) + m.log + n.log + [f"pronto: {n.tris} triângulos em {n.partes} partes"])
            if self.vista not in r:                  # com armas é o que mostra tudo; quem já escolheu continua onde estava
                self.vista = next(reversed(r))
            self._botoes()
            self.mostrar()
            if depois:
                depois()
        self.rodar("Convertendo...", lambda _d: core.converter(m, *arg), pronto, self.view)

    def _escolhido(self):
        """O resultado que está na tela, ou o último que esteve."""
        return self.res[self._ultima] if self._ultima in self.res else next(iter(self.res.values()))

    def _mostrar_pecas(self):
        from galeria import render
        v = self.view
        if v.model is not self.previa.model:
            y = v.yaw, v.pitch, v.zoom
            with v.quiet():
                v.set_model(self.previa.model)
                for w in v.parts_bar.winfo_children():       # quem liga e desliga aqui é a lista de peças
                    w.destroy()
                v.yaw, v.pitch, v.zoom = y
        v.hidden = self.previa.atualiza({int(i) for i in self.t.selection()}, (255, 140, 0))
        v.prep = render.Prepared(self.previa.model, v.hidden, frame=self.previa.enquadre())
        v.info.configure(text="Prévia do arquivo, antes de converter.")
        v.redraw()

    def mostrar(self):
        if self.vista == "pecas" or not self.res:
            return self._mostrar_pecas() if self.previa else None
        from galeria import igb
        self._ultima = self.vista
        d = self._escolhido().dados
        y = self.view.yaw, self.view.pitch, self.view.zoom
        self.view.set_model(igb.load_model(d))
        self.view.yaw, self.view.pitch, self.view.zoom = y
        cj = self.win.conjunto_teste(self.molde_id)
        if cj:
            self.view.set_animations(d, [cj])
        self.view.redraw()

    def salvar(self):
        if not self.res:
            return
        if self._gerado != self._estado():
            return self.converter(self.salvar)
        d = filedialog.askdirectory(parent=self, title="Salvar em qual pasta", initialdir=dep.ler_ajustes().get("pasta_saida") or None)
        if d:
            self.gravar_em(d)

    def gravar_em(self, d):
        n = self.nome.get().strip()
        fs = [os.path.join(d, n + s + ".igb") for s in self.res]
        ja = [os.path.basename(f) for f in fs if os.path.isfile(f)]
        if ja and not messagebox.askyesno("Conversor", "Já existe: " + ", ".join(ja) + ".\n\nTrocar? O atual fica guardado numa cópia.", parent=self):
            return
        dep.gravar_ajustes(pasta_saida=d)
        try:
            for f, r in zip(fs, self.res.values()):
                core.gravar(f, r.dados, self.proj)
        except OSError as e:
            return messagebox.showerror("Conversor", f"Não consegui gravar: {e}", parent=self)
        th.toast(self, "Salvo: " + ", ".join(os.path.basename(f) for f in fs), kind="ok")
        return fs

    def pesos(self):
        if self.res:
            self.win.abas["pesos"].abrir_dados(self._escolhido().dados, os.path.join(dep.ler_ajustes().get("pasta_saida", ""), self.nome.get() + ".igb"),
                                               self.win.conjunto_teste(self.molde_id))
            self.win.mostrar("pesos")


# ================================================================== aba Esqueletos
class AbaMoldes(Aba):
    def __init__(self, win):
        super().__init__(win)
        g = tk.Frame(self, bg=th.BG)
        g.pack(fill="both", expand=True, padx=14, pady=10)
        lbl(g, "Esqueletos base", "strong", th.UI_B).pack(fill="x")
        paragrafo(g, "Todo modelo convertido recebe o esqueleto de uma skin que já funciona no jogo. Os de fábrica são os que usamos até hoje. "
                  "Se você tiver um rig melhor, adicione a skin dele (.igb) e marque como padrão daquele tipo de corpo.").pack(fill="x", pady=(2, 6))
        dp = tk.Frame(g, bg=th.BG)
        dp.pack(side="bottom", fill="x", pady=(10, 0))
        b = tk.Frame(g, bg=th.BG)
        b.pack(side="bottom", fill="x", pady=6)
        f, self.t = arvore(g, [("n", "Esqueleto", 260), ("tipo", "Tipo de corpo", 110), ("pad", "Padrão", 80), ("org", "De onde veio", 380)],
                           selectmode="browse", height=5)
        f.pack(fill="both", expand=True)
        self.t.bind("<<TreeviewSelect>>", lambda e: self._botoes())
        th.Button(b, text="Adicionar skin como esqueleto...", command=self.adicionar).pack(side="left")
        self.b_pad = th.Button(b, text="Usar como padrão", command=self.definir)
        self.b_pad.pack(side="left", padx=6)
        self.b_rem = th.Button(b, text="Remover da lista", command=self.remover)
        self.b_rem.pack(side="left")
        lbl(dp, "Programas e pastas", "strong", th.UI_B).pack(fill="x", pady=(0, 4))
        self.linhas = tk.Frame(dp, bg=th.BG)
        self.linhas.pack(fill="x")
        self.linhas.columnconfigure(1, weight=1)
        self.encher()

    def encher(self):
        sel = self.t.selection()
        self.t.delete(*self.t.get_children())
        arq = {m["id"]: m["arquivo"] for m in moldes.meus()}
        for i, nome, tipo, fab in moldes.lista():
            self.t.insert("", "end", iid=i, text=nome, values=(moldes.TIPOS.get(tipo, tipo), "✓" if moldes.padrao(tipo) == i else "",
                                                               "de fábrica" if fab else arq[i]))
        self.t.selection_set([s for s in sel if self.t.exists(s)])
        self._botoes()
        for w in self.linhas.winfo_children():
            w.destroy()
        ex = dep.ler_ajustes().get("exemplos", {})
        L = [("Addon mua_igb do Blender (grava o .igb)", dep.achar_addon(), "obrigatório", lambda: self.pasta("addon")),
             ("Blender (abre FBX e reduz malha)", dep.achar_blender(), "preciso para FBX", self.blender),
             ("Exemplos: modelos para converter", ex.get("convert"), "opcional", lambda: self.pasta("convert")),
             ("Exemplos: modelos do DCUO", ex.get("dcuo"), "opcional", lambda: self.pasta("dcuo")),
             ("Exemplos: prontos", ex.get("pronto"), "opcional", lambda: self.pasta("pronto"))]
        for n, (t, v, falta, cmd) in enumerate(L):
            lbl(self.linhas, t, "dim", th.UI_S).grid(row=n, column=0, sticky="w", pady=1)
            lbl(self.linhas, v or f"não encontrado ({falta})", "fg" if v else "warn", th.UI_S, width=20).grid(row=n, column=1, sticky="ew", padx=10)
            th.Button(self.linhas, text="Escolher...", command=cmd).grid(row=n, column=2, pady=1)
        th.Button(self.linhas, text="Integração com o Blender...", command=self.win.guia_blender).grid(row=len(L), column=0, sticky="w", pady=(6, 0))

    def _botoes(self):
        s = self.t.selection()
        self.b_pad.configure(state="normal" if s else "disabled")
        self.b_rem.configure(state="normal" if s and s[0] in {m["id"] for m in moldes.meus()} else "disabled")

    def adicionar(self):
        f = filedialog.askopenfilename(parent=self, title="Skin que vai servir de esqueleto", filetypes=[("Skin do MUA", "*.igb")],
                                       initialdir=os.path.join(self.proj.root, "actors"))
        if not f:
            return
        if self.tentar(lambda: moldes.ler_igb(f) and True):
            _NovoMolde(self, f)

    def definir(self):
        i = self.t.selection()[0]
        tipo = next(x[2] for x in moldes.lista() if x[0] == i)
        moldes.definir_padrao(tipo, i)
        self.encher()
        self.win.abas["modelo"].moldes()
        th.toast(self, f"Agora é o padrão para corpo {moldes.TIPOS[tipo].lower()}.", kind="ok")

    def remover(self):
        i = self.t.selection()[0]
        if messagebox.askyesno("Conversor", "Tirar este esqueleto da lista? O arquivo da skin não é apagado.", parent=self):
            moldes.remover(i)
            self.encher()
            self.win.abas["modelo"].moldes()

    def pasta(self, k):
        d = filedialog.askdirectory(parent=self, title="Escolher pasta")
        if not d:
            return
        if k == "addon":
            d = dep.pasta_do_addon(d)
            if not d:
                return messagebox.showerror("Conversor", "Esta pasta não é a do addon mua_igb (falta o export_core.py).", parent=self)
            dep.gravar_ajustes(addon=d)
        else:
            dep.gravar_ajustes(exemplos={**dep.ler_ajustes().get("exemplos", {}), k: d})
            th.toast(self, "Os exemplos aparecem quando você abrir o Conversor de novo.", kind="ok")
        self.encher()

    def blender(self):
        f = filedialog.askopenfilename(parent=self, title="Onde está o blender.exe", filetypes=[("Blender", "blender.exe")])
        if f and dep.exe_do_blender(f):
            dep.gravar_ajustes(blender=dep.exe_do_blender(f))
            self.encher()


class _NovoMolde(tk.Toplevel):
    def __init__(self, aba, arquivo):
        super().__init__(aba)
        self.aba, self.arq = aba, arquivo
        self.title("Novo esqueleto base")
        self.configure(bg=th.PANEL)
        self.transient(aba.winfo_toplevel())
        self.resizable(False, False)
        g = tk.Frame(self, bg=th.PANEL)
        g.pack(padx=18, pady=14)
        lbl(g, os.path.basename(arquivo), "strong", th.UI_B).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self.n = tk.StringVar(value=os.path.splitext(os.path.basename(arquivo))[0])
        lbl(g, "Nome").grid(row=1, column=0, sticky="w")
        e = ttk.Entry(g, textvariable=self.n, width=32)
        e.grid(row=1, column=1, padx=8, pady=3)
        lbl(g, "Tipo de corpo").grid(row=2, column=0, sticky="w")
        self.t = ttk.Combobox(g, state="readonly", values=list(moldes.TIPOS.values()), width=30)
        self.t.current(0)
        self.t.grid(row=2, column=1, padx=8, pady=3)
        self.p = tk.IntVar(value=1)
        th.Check(g, text="Usar como padrão deste tipo", variable=self.p).grid(row=3, column=1, sticky="w", padx=8, pady=6)
        th.Button(g, text="Adicionar", style="Accent.TButton", command=self.ok).grid(row=4, column=1, sticky="e", padx=8, pady=(6, 0))
        self.bind("<Return>", lambda ev: self.ok())
        self.bind("<Escape>", lambda ev: self.destroy())
        e.focus_set()
        self.grab_set()

    def ok(self):
        tipo = list(moldes.TIPOS)[self.t.current()]
        i = self.aba.tentar(moldes.adicionar, self.arq, self.n.get(), tipo)
        if i:
            if self.p.get():
                moldes.definir_padrao(tipo, i)
            self.destroy()
            self.aba.encher()
            self.aba.win.abas["modelo"].moldes()


# ================================================================== janela
class ConversorWindow(tk.Toplevel):
    ABAS = (("modelo", "Modelo 3D"), ("animacoes", "Animações"), ("pesos", "Ajustar pesos"), ("boltons", "Boltons"), ("moldes", "Esqueletos base"))

    def __init__(self, host, master=None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        from .ui_anim import AbaAnimacoes
        from .ui_bolton import AbaBoltons
        from .ui_pesos import AbaPesos
        self.host, self.proj = host, host.proj
        self.title("Conversor (modelos de outros jogos)")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1500, 900, key="conversor")
        th.dialog_header(self, "Conversor  ·  modelos e animações de outros jogos para o MUA", "sync", th.OK)
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self.abas = {}
        for (k, nome), cls in zip(self.ABAS, (AbaModelo, AbaAnimacoes, AbaPesos, AbaBoltons, AbaMoldes)):
            self.abas[k] = cls(self)
            self.nb.add(self.abas[k], text=nome)
        self.protocol("WM_DELETE_WINDOW", self.fechar)
        if not dep.achar_addon():
            self.after(300, self.guia_blender)

    def guia_blender(self):
        from . import ui_blender
        ui_blender.abrir(self)

    def mostrar(self, aba):
        self.nb.select(self.abas[aba])

    def abrir_pesos(self, skin):
        self.abas["pesos"].abrir(skin)
        self.mostrar("pesos")

    def conjunto_teste(self, molde_id) -> str:
        """Conjunto de animações do jogo aberto que combina com o molde, para a prévia (vazio se não houver)."""
        try:
            n = next((m.conjunto for m in moldes.de_fabrica() if m.id == molde_id), "") or next(
                (m.get("conjunto", "") for m in moldes.meus() if m["id"] == molde_id), "")
        except ErroConversao:
            n = ""
        p = os.path.join(self.proj.root, "actors")
        for c in (n, "35_sprmn", "07_cptamerica"):
            f = os.path.join(p, os.path.splitext(os.path.basename(c))[0] + ".igb") if c else ""
            if f and os.path.isfile(f):
                return f
        return ""

    def fechar(self):
        if self.abas["pesos"].pode_sair() and self.abas["boltons"].pode_sair():
            self.destroy()
