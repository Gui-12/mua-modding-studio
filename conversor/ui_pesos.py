"""Aba Ajustar pesos do Conversor: seleção de vértices e pesos no estilo do 3ds Max (selecao.py, vista_pesos.py e pesos.py)."""
from __future__ import annotations

import copy
import glob
import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np

import theme as th

from . import core, selecao
from .modelo import ErroConversao, need
from .pesos import Skin
from .ui import AVISO_EXTERNO, Aba, arvore, lbl, numero, painel_lateral, paragrafo, titulo

QUALQUER = "(todos os ossos)"


def _rampa():
    """Cor do peso: azul (0) -> verde -> vermelho (1)."""
    x = np.linspace(0, 1, 128)
    r = np.stack([np.interp(x, [0, .25, .5, .75, 1], c) for c in ([38, 30, 60, 235, 225], [48, 120, 190, 200, 45], [92, 190, 90, 50, 40])], 1)
    t = np.zeros((4, 128, 4), np.uint8)
    t[..., :3], t[..., 3] = r, 255
    return t


class Grupo(tk.Frame):
    """Botões ligados em que só um fica aceso. itens = [(valor, texto, dica)]"""

    def __init__(self, parent, var, itens, cmd=None):
        super().__init__(parent, bg=th.LINE)
        self.var, self.cmd, self.b = var, cmd, {}
        for v, t, dica in itens:
            b = tk.Label(self, text=t, font=th.UI_S, padx=th.px(9), pady=th.px(4), cursor="hand2")
            b.pack(side="left", padx=1, pady=1)
            b.bind("<Button-1>", lambda e, v=v: self.por(v))
            th.tooltip(b, dica)
            self.b[v] = b
        self.pinta()

    def por(self, v):
        self.var.set(v)
        self.pinta()
        if self.cmd:
            self.cmd()

    def pinta(self):
        for v, b in self.b.items():
            on = v == self.var.get()
            b.configure(bg=th.ACCENT if on else th.PANEL, fg=th.WHITE if on else th.FG)


FORMAS = (("ret", "Retângulo", "Arraste um retângulo (Q troca a forma)"), ("circ", "Círculo", "Arraste do centro para fora (Q troca a forma)"),
          ("laco", "Laço", "Desenhe o contorno à mão livre (Q troca a forma)"),
          ("pincel", "Pincel", "Passe por cima dos vértices; [ e ] ou Ctrl + roda mudam o tamanho (Q troca a forma)"))


class AbaPesos(Aba):
    def __init__(self, win):
        super().__init__(win)
        self.s: Skin | None = None
        self.arq = ""
        self.rampa = _rampa()
        self._salvo = None
        self.dura = np.zeros(0, bool)       # vértices selecionados
        self.sel = np.zeros(0)              # força de cada um (1 no selecionado, menos na borda suave)
        self.volta: list = []               # desfazer: ("peso", None) ou ("sel", seleção anterior)
        self.copia = None
        self._rot = None                    # peças soltas da malha
        self.ferramenta, self.forma = tk.StringVar(value="sel"), tk.StringVar(value="ret")
        self.nivel, self.modo_peso = tk.StringVar(value="vert"), tk.StringVar(value="somar")
        self.so_frente, self.ver_vert, self.cor = tk.IntVar(value=1), tk.IntVar(value=1), tk.IntVar(value=1)
        self.so_sel = tk.IntVar(value=1)
        bn = th.Banner(self)
        bn.pack(side="top", fill="x")
        bn.show_msg(AVISO_EXTERNO, "info")
        self.aviso = bn
        c, pe = painel_lateral(self, 350)
        self.acoes = []

        def linha(texto=None):
            f = tk.Frame(c, bg=th.PANEL)
            f.pack(fill="x", pady=2)
            if texto:
                lbl(f, texto).pack(side="left")
            return f

        def botoes(L):
            f = th.Flow(c)
            f.pack(fill="x", pady=(2, 0))
            for t, cmd, dica in L:
                b = f.add(th.Button(f, text=t, command=cmd))
                th.tooltip(b, dica)
                self.acoes.append(b)

        def regua(texto, var, de, ate, mostra, cmd=None):
            f = linha(texto)
            v = lbl(f, mostra(var.get()), "dim", th.UI_S, width=7)
            v.pack(side="right")
            var.trace_add("write", lambda *a: v.configure(text=mostra(var.get())))
            ttk.Scale(f, from_=de, to=ate, variable=var, command=cmd and (lambda x: cmd())).pack(side="right", fill="x", expand=True, padx=8)
        titulo(c, "1. Skin")
        th.Button(c, text="Abrir skin...", command=self.escolher).pack(fill="x")
        self.cab = paragrafo(c, "Nenhuma skin aberta. A cor no modelo mostra quanto o osso escolhido puxa: azul é nada, vermelho é tudo.")
        self.cab.pack(fill="x", pady=4)
        titulo(c, "2. Seleção")
        self.n_sel = lbl(c, "Nenhum vértice selecionado", "dim", th.UI_B)
        self.n_sel.pack(fill="x")
        botoes((("Tudo", lambda: self.marcar_tudo(True), "Ctrl + A"), ("Nada", lambda: self.marcar_tudo(False), "Ctrl + D"),
                ("Inverter", self.inverter, "Ctrl + I"),
                ("Crescer", lambda: self.trocar_sel(lambda: selecao.crescer(self.s, self.dura)), "Pega mais uma volta de vértices (Ctrl + Page Up)"),
                ("Encolher", lambda: self.trocar_sel(lambda: selecao.encolher(self.s, self.dura)), "Solta a volta de fora (Ctrl + Page Down)"),
                ("Peça inteira", lambda: self.trocar_sel(lambda: selecao.elemento(self.s, self.dura, self.rotulos())), "Estende às peças soltas que a seleção toca"),
                ("Do osso", self.marcar_osso, "Todos os vértices em que o osso escolhido puxa mais de 5%"),
                ("Outro lado", lambda: self.trocar_sel(lambda: self.dura | selecao.outro_lado(self.s, self.dura)), "Seleciona também os vértices espelhados")))
        self.borda = tk.DoubleVar(value=0)
        regua("Borda suave", self.borda, 0, 15, lambda v: f"{v:.1f}" if v >= .1 else "não", self._suaviza_borda)
        titulo(c, "3. Peso dos selecionados")
        self.osso_txt = lbl(c, "Osso: nenhum", "strong", th.UI)
        self.osso_txt.pack(fill="x")
        f = th.Flow(c)
        f.pack(fill="x", pady=2)
        for v in (0, .1, .25, .5, .75, .9, 1):
            b = f.add(th.Button(f, text=f"{v:g}".replace("0.", "."), width=34, command=lambda v=v: self.definir(v)))
            self.acoes.append(b)
        f = linha("Valor")
        self.valor = tk.StringVar(value="0,5")
        e = ttk.Entry(f, textvariable=self.valor, width=6)
        e.pack(side="left", padx=6)
        e.bind("<Return>", lambda ev: self.definir(None))
        for t, cmd, dica in (("Definir", lambda: self.definir(None), "Os vértices ficam com este peso no osso escolhido; o resto é dividido entre os outros ossos"),
                             ("−", lambda: self.somar(-.05), "Tira 5% (tecla -)"), ("+", lambda: self.somar(.05), "Soma 5% (tecla +)")):
            b = th.Button(f, text=t, command=cmd, **({"width": 34} if len(t) == 1 else {}))
            b.pack(side="left", padx=(0, 4))
            th.tooltip(b, dica)
            self.acoes.append(b)
        botoes((("Suavizar", self.suavizar, "Mistura cada vértice com os vizinhos"),
                ("Copiar pesos", self.copiar, "Guarda a média dos pesos selecionados (Ctrl + C)"),
                ("Colar pesos", self.colar, "Põe os pesos copiados nos selecionados (Ctrl + V)")))
        lbl(c, "Ossos que puxam os selecionados", "dim", th.UI_S).pack(fill="x", pady=(8, 2))
        fr, self.tp = arvore(c, [("o", "Osso", 170), ("p", "Peso", 60)], selectmode="browse", height=5)
        fr.pack(fill="x")
        self.tp.bind("<<TreeviewSelect>>", lambda e: self._osso(self.tp))
        titulo(c, "4. Pincel de peso")
        Grupo(c, self.modo_peso, (("somar", "Somar", "Aumenta o peso do osso escolhido"), ("tirar", "Tirar", "Diminui o peso do osso escolhido"),
                                  ("suavizar", "Suavizar", "Mistura com os vizinhos")), lambda: self.usar("peso")).pack(anchor="w", pady=(0, 2))
        paragrafo(c, "Tecla B. Com Ctrl troca somar e tirar; com Shift suaviza.").pack(fill="x")
        self.raio = tk.DoubleVar(value=28)
        regua("Tamanho", self.raio, 5, 150, lambda v: f"{v:.0f}", lambda: self.view._guia())
        self.f_pincel = tk.DoubleVar(value=20)
        regua("Força", self.f_pincel, 2, 100, lambda v: f"{v:.0f}%")
        th.Check(c, text="Pintar só nos selecionados, se houver", variable=self.so_sel).pack(anchor="w", pady=2)
        titulo(c, "5. Passar de um osso para outro")
        self.de, self.para = tk.StringVar(value=QUALQUER), tk.StringVar()
        self.cbs = []
        for t, v in (("Tirar de", self.de), ("Passar para", self.para)):
            cb = ttk.Combobox(linha(t), state="readonly", textvariable=v, width=22)
            cb.pack(side="right")
            self.cbs.append(cb)
        self.forca = tk.DoubleVar(value=50)
        regua("Quanto", self.forca, 5, 100, lambda v: f"{v:.0f}%")
        botoes((("Passar peso", self.passar, "Nos vértices selecionados"),))
        titulo(c, "6. Copiar um lado para o outro")
        botoes((("Esquerdo para direito", lambda: self.espelhar("L"), "Só nos selecionados, se houver; senão no corpo todo"),
                ("Direito para esquerdo", lambda: self.espelhar("R"), "Só nos selecionados, se houver; senão no corpo todo")))
        f = tk.Frame(pe, bg=th.PANEL)
        f.pack(fill="x")
        self.b_desf = th.Button(f, text="Desfazer", command=self.desfazer)
        self.b_desf.pack(side="left", padx=(0, 6))
        th.tooltip(self.b_desf, "Ctrl + Z: volta pesos e seleção")
        self.b_salva = th.Button(f, text="Salvar skin...", style="Accent.TButton", command=self.salvar)
        self.b_salva.pack(side="left", fill="x", expand=True)
        self.acoes += [self.b_desf, self.b_salva]

        direita = tk.Frame(self, bg=th.BG)
        direita.pack(side="right", fill="both", expand=True, padx=8, pady=8)
        barra = tk.Frame(direita, bg=th.BG)           # em cima dos ossos e da vista: cabe em menos linhas
        barra.pack(side="top", fill="x", pady=(0, 6))
        g = tk.Frame(direita, bg=th.BG, width=th.px(230))
        g.pack_propagate(False)
        g.pack(side="left", fill="y", padx=(0, 8))
        lbl(g, "Osso a ajustar", "strong", th.UI_B).pack(fill="x")
        fr, self.t = arvore(g, [("o", "Osso", 150), ("p", "Puxa", 60)], selectmode="browse")
        fr.pack(fill="both", expand=True, pady=(4, 0))
        self.t.tag_configure("zero", foreground=th.DIM)
        self.t.bind("<<TreeviewSelect>>", lambda e: self._osso(self.t))
        from .vista_pesos import VistaPesos
        d = tk.Frame(direita, bg=th.BG)
        d.pack(side="right", fill="both", expand=True)
        f = th.Flow(barra, gap=10)
        f.pack(fill="x")
        self.g_ferr = f.add(Grupo(f, self.ferramenta, (("girar", "Girar vista", "G: o botão esquerdo gira o modelo"),
                                                       ("sel", "Selecionar", "Q: seleciona vértices"),
                                                       ("peso", "Pincel de peso", "B: pinta o peso do osso escolhido")), self._ferramenta))
        self.g_forma = f.add(Grupo(f, self.forma, FORMAS, lambda: self.usar("sel")))
        self.g_nivel = f.add(Grupo(f, self.nivel, (("vert", "Vértice", "1: pega só os vértices da região"),
                                                   ("elem", "Peça", "5: pega a peça solta inteira (cinto, fivela, luva...)")), lambda: self.usar("sel")))
        b = f.add(th.Button(f, text="Aproximar da seleção", command=lambda: self.view.focar()))
        th.tooltip(b, "Z")
        f = th.Flow(barra, gap=10)
        f.pack(fill="x", pady=(4, 0))
        for t, v, cmd, dica in (("Só o que está na frente", self.so_frente, None, "Desligado, a seleção e o pincel atravessam o corpo"),
                                ("Mostrar vértices", self.ver_vert, lambda: self.view.pontos(), "V liga e desliga"),
                                ("Mostrar a cor do peso", self.cor, self.pintar, "Azul é nada, vermelho é tudo")):
            b = f.add(th.Check(f, text=t, variable=v, command=cmd))
            th.tooltip(b, dica)
        self.faixa = tk.Frame(barra, bg=th.ACCENT)
        self.faixa.pack(fill="x", pady=(6, 0))
        self.f_modo = tk.Label(self.faixa, font=th.UI_B, fg=th.WHITE, padx=10, pady=4)
        self.f_modo.pack(side="left")
        self.f_num = tk.Label(self.faixa, font=th.UI_B, fg=th.WHITE, padx=10)
        self.f_num.pack(side="right")
        self.f_dica = tk.Label(self.faixa, font=th.UI_S, fg=th.WHITE, anchor="w")
        self.f_dica.pack(side="left", fill="x", expand=True)
        self.l_alvo = lbl(d, " ", "dim", th.UI_S)
        self.l_alvo.pack(side="bottom", fill="x")
        self.view = VistaPesos(d, self, bg=th.BG, allow_gpu=True)
        self.view.pack(fill="both", expand=True)
        win.bind("<Key>", self._tecla, add="+")
        self._ferramenta()
        self._estado()

    # ---- ferramentas
    def usar(self, f):
        self.ferramenta.set(f)
        self._ferramenta()

    def _ferramenta(self):
        for g in (self.g_ferr, self.g_forma, self.g_nivel):
            g.pinta()
        f = self.ferramenta.get()
        gira = "Direito gira, meio move, roda aproxima."
        if f == "sel":
            nome = "SELECIONAR " + ("PEÇA" if self.nivel.get() == "elem" else "VÉRTICES") + " · " + dict((a, b) for a, b, _ in FORMAS)[self.forma.get()]
            cor, dica = th.FAIXA_MOVER, "Ctrl soma, Alt tira. " + gira
        elif f == "peso":
            nome = "PINCEL DE PESO · " + {"somar": "Somar", "tirar": "Tirar", "suavizar": "Suavizar"}[self.modo_peso.get()]
            cor, dica = th.FAIXA_GIRAR, f"em {self.osso.replace('Bip01 ', '')}. {gira}" if self.s else gira
        else:
            nome, cor, dica = "GIRAR VISTA", th.FAIXA_VISTA, "Arraste para girar. Q volta a selecionar."
        self.f_modo.configure(text=nome)
        self.f_dica.configure(text=dica)
        for w in (self.faixa, self.f_modo, self.f_dica, self.f_num):
            w.configure(bg=cor)
        self.view.canvas.configure(cursor="" if f == "girar" else "crosshair")
        if self.s:
            self.view.pontos()

    def usa_circulo(self):
        f = self.ferramenta.get()
        return f == "peso" or (f == "sel" and self.forma.get() == "pincel")

    def raio_px(self):
        return th.px(self.raio.get())

    def muda_pincel(self, k):
        self.raio.set(min(150, max(5, self.raio.get() * k)))
        self.view._guia()

    def _tecla(self, e):
        """Atalhos do 3ds Max, só com esta aba na tela e fora dos campos de texto."""
        w = self.focus_get()
        if self.s is None or not self.winfo_viewable() or (w is not None and w.winfo_class() in ("Entry", "TEntry", "TCombobox", "TSpinbox", "Text")):
            return
        k, ctrl = e.keysym.lower(), bool(e.state & 0x4)
        L = {"a": lambda: self.marcar_tudo(True), "d": lambda: self.marcar_tudo(False), "i": self.inverter, "z": self.desfazer,
             "c": self.copiar, "v": self.colar,
             "prior": lambda: self.trocar_sel(lambda: selecao.crescer(self.s, self.dura)),
             "next": lambda: self.trocar_sel(lambda: selecao.encolher(self.s, self.dura))} if ctrl else {
             "q": self._gira_forma, "b": lambda: self.usar("peso"), "g": lambda: self.usar("girar"), "z": self.view.focar,
             "1": lambda: self._nivel("vert"), "5": lambda: self._nivel("elem"), "v": lambda: (self.ver_vert.set(1 - self.ver_vert.get()), self.view.pontos()),
             "bracketleft": lambda: self.muda_pincel(1 / 1.2), "bracketright": lambda: self.muda_pincel(1.2),
             "plus": lambda: self.somar(.05), "equal": lambda: self.somar(.05), "kp_add": lambda: self.somar(.05),
             "minus": lambda: self.somar(-.05), "kp_subtract": lambda: self.somar(-.05)}
        if k in L and self.view.gesto is None:
            L[k]()
            return "break"

    def _gira_forma(self):
        if self.ferramenta.get() == "sel":
            L = [f[0] for f in FORMAS]
            self.forma.set(L[(L.index(self.forma.get()) + 1) % len(L)])
        self.usar("sel")

    def _nivel(self, n):
        self.nivel.set(n)
        self.usar("sel")

    # ---- seleção
    def rotulos(self):
        if self._rot is None:
            self._rot = selecao.elementos(self.s)
        return self._rot

    def marcar(self, m, modo, antes):
        """Resultado do mouse: m = pontos pegos; modo nova/soma/tira em cima do que havia antes do gesto."""
        if self.nivel.get() == "elem" and m.any():
            m = selecao.elemento(self.s, m, self.rotulos())
        m = self.s._selecao(m) > 0            # costura: os pontos da mesma posição andam juntos
        self._por_sel(antes | m if modo == "soma" else antes & ~m if modo == "tira" else m)

    def _por_sel(self, m):
        self.dura = m
        self.sel = selecao.suave(self.s, m, self.borda.get() if self.borda.get() >= .1 else 0)
        n = int(np.unique(self.s.junto[m]).size)
        t = f"{n} vértice{'s' if n != 1 else ''} selecionado{'s' if n != 1 else ''}" if n else "Nenhum vértice selecionado"
        self.n_sel.configure(text=t, fg=th.ERR_SOFT if n else th.DIM)
        self.f_num.configure(text=t)
        self.view.pontos()

    def fim_marca(self, antes):
        if not np.array_equal(antes, self.dura):
            self._lembrar("sel", antes)
        self._tabela()
        self._estado()

    def trocar_sel(self, f):
        if self.s is None:
            return
        antes, m = self.dura, self.tentar(f)
        if m is not None:
            self._por_sel(m)
            self.fim_marca(antes)

    def marcar_tudo(self, v):
        self.trocar_sel(lambda: self.view.visiveis() & self.s.editavel if v else np.zeros(len(self.s.P), bool))

    def inverter(self):
        self.trocar_sel(lambda: ~self.dura & self.s.editavel & self.view.visiveis())

    def marcar_osso(self):
        self.trocar_sel(lambda: (self.s.peso(self.osso) > .05) & self.s.editavel)

    def _suaviza_borda(self):
        if self.s:
            self._por_sel(self.dura)

    def _tabela(self):
        """Ossos que puxam os selecionados, do mais forte para o mais fraco."""
        self.tp.delete(*self.tp.get_children())
        if self.s is None or not self.dura.any():
            return
        m = self.s.media(self.dura)
        for i in np.argsort(-m):
            if m[i] < .0005 or i not in self.s.ossos:
                break
            o = self.s.ossos[i]
            self.tp.insert("", "end", iid=o, text=o.replace("Bip01 ", ""), values=(f"{m[i]:.3f}",))
        if self.tp.exists(self.osso):
            self.tp.selection_set(self.osso)

    def mostra_alvo(self, i):
        """Pesos do vértice embaixo do mouse."""
        if i is None:
            return self.l_alvo.configure(text=" ")
        w = self.s.W[i]
        self.l_alvo.configure(text="Vértice: " + "  ·  ".join(f"{self.s.ossos[k].replace('Bip01 ', '')} {w[k]:.2f}" for k in np.argsort(-w)[:4] if w[k] > .0005))

    # ---- pincel de peso
    def comeca_pincel(self):
        self.s.comecar()
        return True

    def pincela(self, f, estado):
        if self.so_sel.get() and self.dura.any():
            f = f * self.sel
        m = self.modo_peso.get()
        if estado & 0x1:
            m = "suavizar"
        elif estado & 0x4 and m != "suavizar":
            m = "tirar" if m == "somar" else "somar"
        k = self.f_pincel.get() / 100
        if m == "suavizar":
            self.s.pincelar(lambda: self.s.suavizar(f, k))
        else:
            self.s.pincelar(lambda: self.s.somar(self.osso, k if m == "somar" else -k, f))
        self.pintar(rapido=True)

    def termina_pincel(self):
        if self.s.terminar():
            self._lembrar("peso", None)
        self.lista()
        self.pintar()
        self._tabela()
        self._estado()

    # ---- abrir
    def escolher(self):
        if self.pode_sair():
            f = filedialog.askopenfilename(parent=self, title="Skin para ajustar", filetypes=[("Skin do MUA", "*.igb")],
                                           initialdir=os.path.join(self.proj.root, "actors"))
            if f:
                self.abrir(f)

    def abrir(self, caminho):
        try:
            with open(caminho, "rb") as f:
                d = f.read()
        except OSError as e:
            return messagebox.showerror("Conversor", f"Não consegui abrir: {e}", parent=self)
        n = re.match(r"(\d+)\d\d(?!\d)", os.path.basename(caminho))
        cj = sorted(glob.glob(os.path.join(glob.escape(os.path.join(self.proj.root, "actors")), f"{int(n[1]):02d}_*.igb"))) if n else []
        self.abrir_dados(d, caminho, cj or self.win.conjunto_teste(""))

    def abrir_dados(self, dados, caminho, conjuntos):
        if self.s is not None and not self.pode_sair():
            return
        try:
            s = Skin(dados)
        except ErroConversao as e:
            return messagebox.showerror("Conversor", str(e), parent=self)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Conversor", f"Este arquivo não é uma skin que eu saiba ler: {e}", parent=self)
        self.s, self.arq, self._salvo = s, caminho, s.W.copy()
        self.dura, self.sel = np.zeros(len(s.P), bool), np.zeros(len(s.P))
        self.volta, self._rot = [], None
        self.osso = "Bip01 Spine2" if "Bip01 Spine2" in s.indice else next(iter(s.indice))
        self.view.set_model(self._modelo())
        self.view.set_animations(dados, [conjuntos] if isinstance(conjuntos, str) and conjuntos else list(conjuntos or []))
        self.view.default_yaw = 0
        rig = 1 - float(s.editavel.mean())
        self.cab.configure(text=f"{os.path.basename(caminho)}: {len(s.P)} pontos." + (f" {rig * 100:.0f}% são peças rígidas e não mudam." if rig > .005 else ""))
        L = [o for o, _ in s.lista_ossos()]
        self.cbs[0]["values"], self.cbs[1]["values"] = [QUALQUER, *L], L
        self.cbs[0].current(0)
        self.para.set(self.osso)
        self.lista()
        self._por_sel(self.dura)
        self._tabela()
        self._mostra_osso()
        self._estado()

    def _estado(self):
        for b in self.acoes:
            b.configure(state="normal" if self.s else "disabled")
        if self.s:
            self.b_desf.configure(state="normal" if self.volta else "disabled")

    def lista(self):
        self.t.delete(*self.t.get_children())
        L = self.s.lista_ossos()
        tot = sum(v for _, v in L) or 1
        for o, v in L:
            self.t.insert("", "end", iid=o, text=o.replace("Bip01 ", ""), values=(f"{v / tot * 100:.1f}%" if v else "",), tags=() if v else ("zero",))
        if self.t.exists(self.osso):
            self.t.selection_set(self.osso)
            self.t.see(self.osso)

    def _osso(self, arv):
        s = arv.selection()
        if s and s[0] != self.osso:
            self.osso = s[0]
            for a in (self.t, self.tp):
                if a is not arv:
                    a.selection_set(self.osso if a.exists(self.osso) else ())
                    if a.exists(self.osso):
                        a.see(self.osso)
            self._mostra_osso()
            self.pintar()

    def _mostra_osso(self):
        self.para.set(self.osso)
        self.osso_txt.configure(text="Osso: " + self.osso.replace("Bip01 ", ""))
        self._ferramenta()

    # ---- desenho
    def _modelo(self):
        m = self.s.modelo
        if not self.cor.get():
            return m
        out, w = copy.copy(m), np.clip(self.s.peso(self.osso), 0, 1)
        out.meshes = []
        for (_, a, b, e), x in zip(self.s.partes, m.meshes):
            y = copy.copy(x)
            y.tex = self.rampa
            y.uv = np.stack([w[a:b] * .98 + .005, np.full(b - a, .5)], 1).astype(np.float32)
            out.meshes.append(y)
        return out

    def pintar(self, rapido=False):
        """Troca as cores sem mexer na câmera nem na animação."""
        if self.s is None:
            return
        from galeria import render
        v = self.view
        v.model = self._modelo()
        v.prep = render.Prepared(v.model, v.hidden)
        v.redraw(fast=rapido)

    # ---- ações
    def _lembrar(self, tipo, antes):
        self.volta.append((tipo, antes))
        del self.volta[:-50]

    def _faz(self, f, precisa=True):
        if self.s is None:
            return
        if precisa and not self.dura.any():
            return th.toast(self, "Selecione os vértices primeiro (Q e arraste no modelo).", kind="warn")
        n = self.tentar(f)
        if n is None:
            return
        if n:
            self._lembrar("peso", None)
        self.lista()
        self.pintar()
        self._tabela()
        self._estado()
        th.toast(self, f"{n} pontos mudaram." if n else "Nada mudou.", kind="ok" if n else "warn")

    def definir(self, v):
        def f():
            x = numero(self.valor.get()) if v is None else v
            need(0 <= x <= 1, "O peso vai de 0 a 1.")
            return self.s.definir(self.osso, x, self.sel)
        self._faz(f)

    def somar(self, q):
        self._faz(lambda: self.s.somar(self.osso, q, self.sel))

    def copiar(self):
        if self.s and self.dura.any():
            self.copia = {self.s.ossos[i]: w for i, w in enumerate(self.s.media(self.dura)) if w > 0 and i in self.s.ossos}
            th.toast(self, "Pesos copiados.", kind="ok")

    def colar(self):
        if not self.copia:
            return th.toast(self, "Copie os pesos de algum vértice primeiro.", kind="warn")

        def f():
            w = np.zeros(self.s.W.shape[1])
            for o, x in self.copia.items():
                need(o in self.s.indice, f"Esta skin não tem o osso {o}.")
                w[self.s.indice[o]] = x
            return self.s.colar(w, self.sel)
        self._faz(f)

    def passar(self):
        de = None if self.cbs[0].current() == 0 else self.de.get()
        self._faz(lambda: self.s.passar(de, self.para.get(), self.sel, self.forca.get() / 100))

    def suavizar(self):
        self._faz(lambda: self.s.suavizar(self.sel, .5))

    def espelhar(self, lado):
        self._faz(lambda: self.s.espelhar(lado, self.dura if self.dura.any() else None), False)

    def desfazer(self):
        if not self.s or not self.volta:
            return
        tipo, antes = self.volta.pop()
        if tipo == "sel":
            self._por_sel(antes)
        elif self.s.desfazer():
            self.lista()
            self.pintar()
        self._tabela()
        self._estado()

    def salvar(self):
        f = filedialog.asksaveasfilename(parent=self, title="Salvar skin", defaultextension=".igb", filetypes=[("Skin do MUA", "*.igb")],
                                         initialdir=os.path.dirname(self.arq) or None, initialfile=os.path.basename(self.arq))
        if f:
            self.gravar_em(f)

    def gravar_em(self, f):
        dados = self.tentar(self.s.salvar)
        if dados is None:
            return False
        try:
            core.gravar(f, dados, self.proj)
        except OSError as e:
            messagebox.showerror("Conversor", f"Não consegui gravar: {e}", parent=self)
            return False
        self.arq, self._salvo = f, self.s.W.copy()
        th.toast(self, "Skin salva. A versão anterior, se havia, ficou guardada.", kind="ok")
        return True

    def pode_sair(self) -> bool:
        if self.s is None or np.array_equal(self.s.W, self._salvo):
            return True
        return messagebox.askyesno("Conversor", "Há pesos alterados que não foram salvos. Descartar?", parent=self)
