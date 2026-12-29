"""Aba Boltons do Conversor: mover, girar e redimensionar um bolton pronto, ou importar uma peça nova no lugar dele."""
from __future__ import annotations

import copy
import glob
import math
import os
import re
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from PIL import Image

import theme as th
from galeria import anim, igb
from galeria import mannequin as MQ
from galeria.ui import ModelView

from . import bolton as B
from . import core
from . import dependencias as dep
from .modelo import need
from .ui import OFF, ON, Aba, arvore, lbl, numero, painel_lateral, paragrafo, titulo
from .ui_ossos import OSSOS_MUA
from .ui_pesos import Grupo

SOLTO = "Solto no mundo"
CORES = th.EIXOS
CAMPOS = ("Posição X", "Posição Y", "Posição Z", "Giro X", "Giro Y", "Giro Z", "Tamanho")


def osso_provavel(nome: str, criatura: bool) -> str:
    n = nome.lower()
    if criatura or re.search(r"back|cape|wing|jet|quiver", n):
        return "Spine2"
    return "L Hand" if re.search(r"(_|-|\b)l(eft)?(_|-|\d|$)|left", n) else "R Hand"


class VistaBolton(ModelView):
    """Arraste com o botão esquerdo = ferramenta (mover, girar, tamanho); botão direito gira a vista; do meio move."""

    def __init__(self, parent, dona, **k):
        self.dona, self.gesto, self._orbita = dona, None, False
        super().__init__(parent, **k)
        self.max_zoom = 12.0

    def redraw(self, fast=False):
        super().redraw(fast)
        self.dona.desenha_eixos()

    def _press(self, e, mode):
        self.canvas.focus_set()
        if mode == "yaw" and self.dona.ferramenta.get() != "vista" and self.dona.tem_peca() and self.camera():
            self.gesto = self.dona.pega(e)
            return
        super()._press(e, mode)

    def _motion(self, e):
        self.dona.arrasta(self.gesto, e) if self.gesto else super()._motion(e)

    def _release(self, e):
        if self.gesto:
            g, self.gesto = self.gesto, None
            return self.dona.solta(g)
        super()._release(e)

    def _pan_press(self, e):                 # Alt + botão do meio gira, como no Max
        if e.state & 0x20000 and not self.gesto:
            self._orbita = True
            return super()._press(e, "pitch")
        super()._pan_press(e)

    def _pan_move(self, e):
        super()._motion(e) if self._orbita else super()._pan_move(e)

    def _pan_release(self, e):
        if self._orbita:
            self._orbita = False
            return super()._release(e)
        super()._pan_release(e)


class AbaBoltons(Aba):
    def __init__(self, win):
        super().__init__(win)
        self.b: B.Bolton | None = None       # o bolton aberto (exemplo ou o que vai ser ajustado)
        self.arq = ""
        self.partes: list[B.Parte] = []      # peça nova; vazio = ajustando o próprio bolton
        self.nova = ""
        self.F0 = np.eye(4)                  # encaixe automático da peça nova
        self.M = np.eye(4)                   # ajuste de quem usa, no espaço do osso
        self.modo_soltar = None              # 'chao'/'centro' enquanto o ajuste for o automático
        self.volta: list = []
        self._salvo = np.eye(4)
        self.W = np.eye(4)
        self._tx: dict = {}
        self._lendo = False
        self._t0 = None
        self._job = None
        self.skin = b""
        self.ferramenta, self.eixo = tk.StringVar(value="mover"), tk.StringVar(value="livre")
        self.material = tk.StringVar(value="peca")
        self.ver_ex, self.animar = tk.IntVar(value=0), tk.IntVar(value=0)
        c, pe = painel_lateral(self, 350)
        self.acoes, self.so_nova = [], []

        def botoes(L, grupo=None):
            f = th.Flow(c)
            f.pack(fill="x", pady=2)
            for t, cmd, dica in L:
                b = f.add(th.Button(f, text=t, command=cmd))
                th.tooltip(b, dica)
                (self.acoes if grupo is None else grupo).append(b)
        titulo(c, "1. Bolton")
        th.Button(c, text="Abrir bolton...", command=self.escolher).pack(fill="x")
        self.cab = paragrafo(c, "Abra um .igb de models/ para mover, girar ou usar como exemplo para uma peça nova.")
        self.cab.pack(fill="x", pady=3)
        titulo(c, "2. Onde fica preso")
        f = tk.Frame(c, bg=th.PANEL)
        f.pack(fill="x", pady=2)
        lbl(f, "Osso").pack(side="left")
        self.osso = ttk.Combobox(f, state="readonly", values=[SOLTO, *OSSOS_MUA], width=16)
        self.osso.current(OSSOS_MUA.index("R Hand") + 1)
        self.osso.pack(side="right")
        self.osso.bind("<<ComboboxSelected>>", lambda e: self.montar())
        th.Button(c, text="Trocar personagem da prévia...", command=self.escolher_skin).pack(fill="x", pady=2)
        paragrafo(c, "O osso é só para a prévia. No jogo quem decide é o powerstyle ou o herostat.").pack(fill="x")
        titulo(c, "3. Peça nova no mesmo lugar")
        self.b_nova = th.Button(c, text="Importar peça...", command=self.escolher_peca)
        self.b_nova.pack(fill="x")
        self.txt_nova = paragrafo(c, "Aceita PSK, XPS, FBX, OBJ, GLB e IGB. Ela entra no lugar, no tamanho e na direção do bolton aberto.")
        self.txt_nova.pack(fill="x", pady=3)
        self.cx = tk.Frame(c, bg=th.PANEL)
        f, self.tp = arvore(self.cx, [("p", "Peça", 190), ("t", "Triângulos", 80)], selectmode="browse", height=4)
        f.pack(fill="x")
        self.tp.bind("<Button-1>", self._clique)
        self.tp.bind("<<TreeviewSelect>>", lambda e: self._le_parte())
        f = tk.Frame(self.cx, bg=th.PANEL)
        f.pack(fill="x", pady=3)
        lbl(f, "Textura").pack(side="left")
        self.tex = ttk.Combobox(f, state="readonly", width=24)
        self.tex.pack(side="right")
        self.tex.bind("<<ComboboxSelected>>", lambda e: self._grava_tex())
        self.g_mat = Grupo(self.cx, self.material, (("peca", "Textura da peça", "Usa a imagem escolhida acima"),
                                                    ("energia", "Material do exemplo", "Cor, brilho e transparência do bolton aberto, como a energia verde do Lanterna")),
                           lambda: self.view.redraw())
        self.g_mat.pack(anchor="w", pady=2)
        f = th.Flow(self.cx)
        f.pack(fill="x", pady=2)
        for t, cmd, dica in (("Encaixar de novo", self.encaixar, "Volta ao encaixe automático pela forma"),
                             ("Virar a ponta", lambda: self.virar(1), "Troca a ponta com o cabo"),
                             ("Virar o fio", lambda: self.virar(0), "Meia-volta em torno do comprimento")):
            th.tooltip(f.add(th.Button(f, text=t, command=cmd)), dica)
        th.Check(self.cx, text="Mostrar o exemplo junto", variable=self.ver_ex, command=lambda: self.view.redraw()).pack(anchor="w", pady=2)
        self.t_pos = titulo(c, "4. Posição")
        g = tk.Frame(c, bg=th.PANEL)
        g.pack(fill="x")
        self.v = []
        for k, t in enumerate(CAMPOS):
            lbl(g, t, "fg", th.UI_S).grid(row=k // 2, column=k % 2 * 2, sticky="w", pady=2, padx=(0 if k % 2 == 0 else 10, 4))
            v = tk.StringVar(value="0" if k < 6 else "1")
            e = ttk.Entry(g, textvariable=v, width=8)
            e.grid(row=k // 2, column=k % 2 * 2 + 1, sticky="w")
            e.bind("<Return>", lambda ev: self._dos_campos())
            e.bind("<FocusOut>", lambda ev: self._dos_campos())
            self.v.append(v)
        botoes([(f"Girar 90° {x.upper()}", lambda x=x: self.girar(x, 90), f"Em torno do eixo {x.upper()} do osso, pelo centro da peça") for x in "xyz"] +
               [("Zerar", self.zerar, "Volta à posição do arquivo aberto")])
        titulo(c, "5. Criatura ou veículo")
        paragrafo(c, "Um summon feito para o Spine2 fica deitado quando é solto no mundo. Estes botões põem em pé (cima +Z, frente +X).").pack(fill="x")
        botoes((("Soltar no chão", lambda: self.soltar("chao"), "Em pé, com os pés no zero: sentinela, invocação"),
                ("Soltar como projétil", lambda: self.soltar("centro"), "Em pé, com o centro no zero"),
                ("Aplicar a vários...", self.varios, "Faz o mesmo ajuste em vários arquivos e grava cópias ao lado")))
        f = tk.Frame(pe, bg=th.PANEL)
        f.pack(fill="x")
        self.b_desf = th.Button(f, text="Desfazer", command=self.desfazer)
        self.b_desf.pack(side="left", padx=(0, 6))
        self.b_salva = th.Button(f, text="Salvar bolton...", style="Accent.TButton", command=self.salvar)
        self.b_salva.pack(side="left", fill="x", expand=True)

        d = tk.Frame(self, bg=th.BG)
        d.pack(side="right", fill="both", expand=True, padx=8, pady=8)
        f = th.Flow(d, gap=10)
        f.pack(fill="x")
        self.g_f = f.add(Grupo(f, self.ferramenta, (("vista", "Girar vista", "Q"), ("mover", "Mover", "W"), ("girar", "Girar", "E"), ("tamanho", "Tamanho", "R")), self._faixa))
        self.g_e = f.add(Grupo(f, self.eixo, (("livre", "Livre", "Segue o mouse"), ("x", "X", "Só no eixo vermelho do osso"), ("y", "Y", "Só no eixo verde do osso"),
                                              ("z", "Z", "Só no eixo azul do osso")), self._faixa))
        self.c_anim = f.add(th.Check(f, text="Animar a criatura", variable=self.animar, command=self._toca))
        self.faixa = tk.Label(d, font=th.UI_B, fg=th.WHITE, anchor="w", padx=10, pady=4)
        self.faixa.pack(fill="x", pady=6)
        self.view = VistaBolton(d, self, bg=th.BG, allow_gpu=True)
        self.view.post_fn = self._por
        self.view.pack(fill="both", expand=True)
        win.bind("<Key>", self._tecla, add="+")
        self._faixa()
        self._estado()

    # ---- estado
    def tem_peca(self):
        return self.b is not None

    def _estado(self):
        for b in (*self.acoes, self.b_nova, self.b_salva):
            b.configure(state="normal" if self.b else "disabled")
        self.b_desf.configure(state="normal" if self.volta else "disabled")

    def _faixa(self):
        for g in (self.g_f, self.g_e):
            g.pinta()
        f, x = self.ferramenta.get(), self.eixo.get()
        t = {"vista": "GIRAR VISTA", "mover": "MOVER", "girar": "GIRAR", "tamanho": "TAMANHO"}[f]
        if f in ("mover", "girar") and x != "livre":
            t += " · " + x.upper()
        self.faixa.configure(text=t + ("" if f == "vista" else "   Arraste com o botão esquerdo. Direito gira a vista, meio move."),
                             bg={"vista": th.FAIXA_VISTA, "mover": th.FAIXA_MOVER, "girar": th.FAIXA_GIRAR, "tamanho": th.FAIXA_TAMANHO}[f])
        self.view.canvas.configure(cursor="" if f == "vista" else "fleur" if f == "mover" else "exchange" if f == "girar" else "sizing")
        self.desenha_eixos()

    def _tecla(self, e):
        w = self.focus_get()
        if self.b is None or not self.winfo_viewable() or (w is not None and w.winfo_class() in ("Entry", "TEntry", "TCombobox", "Text")):
            return
        k = e.keysym.lower()
        if e.state & 0x4:
            if k == "z":
                self.desfazer()
        elif k in "qwer" and len(k) == 1:
            self.ferramenta.set({"q": "vista", "w": "mover", "e": "girar", "r": "tamanho"}[k])
            self._faixa()
        elif k in "xyz" and len(k) == 1:
            self.eixo.set("livre" if self.eixo.get() == k else k)
            self._faixa()

    # ---- abrir
    def escolher(self):
        ini = dep.ler_ajustes().get("pasta_boltons") or os.path.join(self.proj.root, "models")
        f = filedialog.askopenfilename(parent=self, title="Abrir bolton", initialdir=ini if os.path.isdir(ini) else None, filetypes=[("Bolton do MUA", "*.igb")])
        if f:
            dep.gravar_ajustes(pasta_boltons=os.path.dirname(f))
            self.abrir(f)

    def abrir(self, caminho):
        if not self.pode_sair():
            return

        def f():
            try:
                with open(caminho, "rb") as fh:
                    return B.Bolton(fh.read())
            except (OSError, igb.IgbError) as e:
                need(False, f"Não consegui abrir: {e}")
        b = self.tentar(f)
        if b is None:
            return
        self.b, self.arq, self.partes, self.nova = b, caminho, [], ""
        self.M, self._salvo, self.volta, self.modo_soltar = np.eye(4), np.eye(4), [], None
        self.F0 = np.eye(4)
        self.cx.pack_forget()
        cri = b.skel is not None
        self.osso.current([SOLTO, *OSSOS_MUA].index(osso_provavel(os.path.splitext(os.path.basename(caminho))[0], cri)))
        lo, hi = b.caixa(4)
        self.cab.configure(text=f"{os.path.basename(caminho)}: {b.model.triangles} triângulos, " + " x ".join(f"{v:.0f}" for v in hi - lo) +
                           (". Animado." if b.animado else ".") + (f" Pontos de efeito que vão junto: {len(b.cena.pontos)}." if b.cena.pontos else ""))
        self.c_anim.configure(state="normal" if b.duracao else "disabled")
        self._campos()
        self.montar()
        self._estado()

    def escolher_skin(self):
        f = filedialog.askopenfilename(parent=self, title="Skin para a prévia", initialdir=os.path.join(self.proj.root, "actors"), filetypes=[("Skin do MUA", "*.igb")])
        if f and self._ler_skin(f):
            dep.gravar_ajustes(skin_boltons=f)
            self.montar()

    def _ler_skin(self, f, auto=False):
        try:
            with open(f, "rb") as fh:
                d = fh.read()
            m = igb.load_model(d)
            anim.Skeleton.from_reader(igb.Reader(d))
        except (OSError, igb.IgbError):
            return False
        n = re.match(r"(\d+)\d\d(?!\d)", os.path.basename(f))
        cj = sorted(glob.glob(os.path.join(glob.escape(os.path.join(self.proj.root, "actors")), f"{int(n[1]):02d}_*.igb"))) if n else []
        if auto and (m.triangles < 1500 or not cj):       # bonecos de teste e modelos simples não servem de prévia
            return False
        self.skin, self._mskin, self._cj = d, m, cj
        return True

    def _padrao(self):
        """Personagem da prévia: o último escolhido ou a primeira skin de herói da pasta actors."""
        s = dep.ler_ajustes().get("skin_boltons", "")
        if s and os.path.isfile(s) and self._ler_skin(s):
            return True
        L = [x for x in sorted(glob.glob(os.path.join(glob.escape(os.path.join(self.proj.root, "actors")), "*01.igb")))
                                                           if re.fullmatch(r"\d{3,5}\.igb", os.path.basename(x).lower())][:40]
        return any(self._ler_skin(x, True) for x in L)

    def montar(self):
        """Prepara a vista: com o personagem ou só a peça no chão do mundo."""
        if self.b is None:
            return
        v = self.view
        y = v.yaw, v.pitch, v.zoom
        solto = self.osso.current() == 0 or not (self.skin or self._padrao())
        v.stage, v.lock = solto, v.lock
        if solto:
            m = igb.Model()
            m.meshes = self._pecas()
            P = np.vstack([x.pos for x in m.meshes] + [np.zeros((1, 3))])
            m.vertices, m.triangles = len(P), sum(len(x.tris) for x in m.meshes)
            m.center = (P.min(0) + P.max(0)) / 2
            m.radius = float(np.linalg.norm(P - m.center, axis=1).max()) * 1.4 or 1.0
            m.front_yaw = -90.0                    # solto no mundo a frente é +X
            v.set_model(m)
            v.info.configure(text="Solto no mundo: frente +X, cima +Z, chão no zero.")
            v.floor_z = 0.0
            y = (y[0], y[1] or 12.0, y[2])
        else:
            v.set_model(self._mskin)
            v.set_animations(self.skin, self._cj)
            i = next((i for i, x in enumerate(v.anim_cb["values"]) if re.search(r"\bidle\b|parado", x.lower())), 0)
            if i:                                       # parado no jogo mostra melhor a arma do que a pose em T
                v.anim_cb.current(i)
                v._pick_anim()
                v.stop()
            if not any(y[:2]):
                y = (-40.0, 10.0, y[2])
            if v.skel is None:
                v.skel = anim.Skeleton.from_reader(igb.Reader(self.skin))
        v.yaw, v.pitch, v.zoom = y
        v.redraw()

    # ---- peça nova
    def escolher_peca(self):
        f = filedialog.askopenfilename(parent=self, title="Importar peça", initialdir=dep.ler_ajustes().get("pasta_modelos") or None,
                                       filetypes=[("Modelos", " ".join("*" + e for e in B.FORMATOS)), ("Todos", "*.*")])
        if f:
            dep.gravar_ajustes(pasta_modelos=os.path.dirname(f))
            self.importar(f)

    def importar(self, f):
        def pronto(L):
            self.partes, self.nova, self._tx = L, f, {}
            self.txt_nova.configure(text=f"{os.path.basename(f)}. Desligue o que não faz parte da peça e clique em Encaixar de novo.")
            self.cx.pack(fill="x", after=self.txt_nova)
            self._lista()
            self.tp.selection_set("0")
            self.encaixar()
            self._estado()
        self.rodar("Abrindo a peça...", lambda _d: B.ler_peca(f), pronto, self.view)

    def _lista(self):
        s = self.tp.selection()
        self.tp.delete(*self.tp.get_children())
        for i, p in enumerate(self.partes):
            self.tp.insert("", "end", iid=str(i), text=f"{ON if p.usar else OFF}  {p.nome}", values=(len(p.tris),))
        self.tp.selection_set([x for x in s if self.tp.exists(x)])

    def _clique(self, e):
        r = self.tp.identify_row(e.y)
        if r and self.tp.identify_column(e.x) == "#0" and e.x < th.px(40):
            self.partes[int(r)].usar = not self.partes[int(r)].usar
            self._lista()
            self.view.redraw()
            return "break"

    def _le_parte(self):
        s = self.tp.selection()
        if s:
            p = self.partes[int(s[0])]
            self.tex["values"] = [os.path.basename(x) for x in p.candidatas] + ["Outra imagem..."]
            self.tex.set(os.path.basename(p.textura) if p.textura else "do próprio IGB" if p.rgba is not None else "sem textura")

    def _grava_tex(self):
        s = self.tp.selection()
        if not s:
            return
        p, i = self.partes[int(s[0])], self.tex.current()
        f = p.candidatas[i] if i < len(p.candidatas) else filedialog.askopenfilename(
            parent=self, title="Escolher textura", initialdir=os.path.dirname(self.nova), filetypes=[("Imagens", "*.png *.dds *.tga *.jpg *.bmp"), ("Todos", "*.*")])
        if f:
            p.textura = f
            if f not in p.candidatas:
                p.candidatas.insert(0, f)
        self._le_parte()
        self.view.redraw()

    def ligadas(self):
        return [p for p in self.partes if p.usar]

    def encaixar(self):
        r = self.tentar(lambda: B.encaixar(*B.juntar([B.Parte("", m.pos, m.uv, m.tris) for m in self.b.malhas()]), *B.juntar(self.ligadas())))
        if r is not None:
            self.F0 = r
            self._mudar(np.eye(4))

    def virar(self, qual):
        """Meia-volta pelos eixos da própria peça: 0 = comprimento, 1 = largura (troca a ponta)."""
        P, F = B.juntar(self.ligadas())
        Q = B.aplicar(P, self.F0 @ self.M)
        e = B._eixos(B._amostra(Q, F))[:, qual]
        self._gira_em(2 * np.outer(e, e) - np.eye(3), (Q.min(0) + Q.max(0)) / 2)

    # ---- posição
    def _mudar(self, M, guardar=True, de=None):
        if guardar:
            self.volta.append((self.M if de is None else de).copy())
            del self.volta[:-60]
            self.modo_soltar = None
        self.M = M
        self._campos()
        self._estado()
        self.view.redraw()

    def _campos(self):
        s = float(np.cbrt(np.linalg.det(self.M[:3, :3])))
        g = MQ.euler_from(self.M[:3, :3] / s, self._guess() if self.M is not None else (0, 0, 0))
        if not np.allclose(MQ._euler_rot(*g), self.M[:3, :3] / s, atol=1e-4):      # palpite ruim: recomeça de outros ângulos
            g = next((x for a in (0, 90, 180, -90) for b in (0, 60, -60) for c in (0, 90, 180, -90)
                      for x in [MQ.euler_from(self.M[:3, :3] / s, (a, b, c))] if np.allclose(MQ._euler_rot(*x), self.M[:3, :3] / s, atol=1e-4)), g)
        self._lendo = True
        for v, x in zip(self.v, [*self.M[3, :3], *g, s]):
            v.set(f"{round(x, 3) + 0:g}")
        self._lendo = False
        self._lido = [v.get() for v in self.v]

    def _guess(self):
        try:
            return [numero(v.get()) for v in self.v[3:6]]
        except Exception:  # noqa: BLE001  campo pela metade
            return (0, 0, 0)

    def _dos_campos(self):
        if self.b is None or self._lendo or [v.get() for v in self.v] == getattr(self, "_lido", None):
            return

        def f():
            x = [numero(v.get()) for v in self.v]
            need(.01 <= x[6] <= 100, "O tamanho vai de 0,01 a 100.")
            return MQ.adjust_matrix(x)
        M = self.tentar(f)
        self._mudar(M) if M is not None else self._campos()

    def centro(self, M=None):
        P = np.vstack([m.pos for m in self._pecas(M, exemplo=False)])
        return (P.min(0) + P.max(0)).astype(float) / 2

    def _gira_em(self, R, c, guardar=True, M0=None):
        T, U, X = np.eye(4), np.eye(4), np.eye(4)
        T[3, :3], U[3, :3], X[:3, :3] = -c, c, R
        self._mudar((self.M if M0 is None else M0) @ T @ X @ U, guardar)

    def girar(self, x, graus):
        self._gira_em(MQ._axis_rot(graus, *MQ._RING_IJ[x]), self.centro())

    def zerar(self):
        self._mudar(np.eye(4))

    def desfazer(self):
        if self.volta:
            self.modo_soltar = None
            self._mudar(self.volta.pop(), False)

    def soltar(self, onde):
        if self.partes:
            return th.toast(self, "Isto é para criaturas prontas, não para a peça importada.", kind="warn")
        self._mudar(B.soltar(self.b, onde))
        self.modo_soltar = onde
        self.osso.current(0)
        self.montar()

    # ---- arrastar na vista
    def _tela(self):
        """Eixos direita/cima da câmera no mundo e pixels por unidade."""
        v = self.view
        p, cam = v._last_prep, v.camera()
        ya, pi = math.radians(v.yaw + p.model.front_yaw), math.radians(v.pitch)
        a, b, c, d = math.cos(ya), math.sin(ya), math.cos(pi), math.sin(pi)
        r, u = np.array([a, -b, 0.0]), np.array([-b * d, -a * d, c])
        o = B.aplicar([self.centro()], self.W)[0]
        s = p.radius * .01
        x, y, _ = cam.project(np.array([o, o + r * s]))
        return r, u, max(float(np.hypot(x[1] - x[0], y[1] - y[0])) / s, 1e-6), o, cam

    def pega(self, e):
        self.view.stop()
        r, u, px, o, cam = self._tela()
        ax = {}
        for k, i in zip("xyz", range(3)):
            q = o + self.W[i, :3] / np.linalg.norm(self.W[i, :3])
            x, y, _ = cam.project(np.array([o, q]))
            ax[k] = np.array([x[1] - x[0], y[1] - y[0]], float)
        return dict(x=e.x, y=e.y, M=self.M.copy(), c=self.centro(), r=r, u=u, px=px, ax=ax, R=np.linalg.inv(self.W[:3, :3]))

    def arrasta(self, g, e):
        dx, dy, f, k = e.x - g["x"], e.y - g["y"], self.ferramenta.get(), self.eixo.get()
        g["andou"] = True
        if f == "mover":
            if k == "livre":
                d = (g["r"] * dx - g["u"] * dy) / g["px"] @ g["R"]
            else:
                a = g["ax"][k]
                if a @ a < 1e-6:
                    return
                d = np.zeros(3)
                d["xyz".index(k)] = np.array([dx, dy]) @ a / (a @ a) / np.linalg.norm(self.W["xyz".index(k), :3])
            M = g["M"].copy()
            M[3, :3] += d
            return self._mover_rapido(M)
        if f == "tamanho":
            R = np.eye(3) * math.exp((dx - dy) * .005)
        elif k == "livre":                     # em torno dos eixos da tela
            def em(v, a):
                v = v / np.linalg.norm(v)
                K = np.array([[0, v[2], -v[1]], [-v[2], 0, v[0]], [v[1], -v[0], 0]])
                return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
            R = np.linalg.inv(g["R"]) @ em(g["u"], math.radians(dx * .6)) @ em(g["r"], math.radians(dy * .6)) @ g["R"]
        else:
            R = MQ._axis_rot((dx - dy) * .6, *MQ._RING_IJ[k])
        T, U, X = np.eye(4), np.eye(4), np.eye(4)
        T[3, :3], U[3, :3], X[:3, :3] = -g["c"], g["c"], R
        self._mover_rapido(g["M"] @ T @ X @ U)

    def _mover_rapido(self, M):
        self.M = M
        self.view.redraw(fast=True)

    def solta(self, g):
        if g.get("andou"):
            self._mudar(self.M, de=g["M"])

    # ---- desenho
    def _img(self, p):
        if p.textura not in self._tx:
            try:
                with Image.open(p.textura) as im:
                    im = im.convert("RGB")
                    im.thumbnail((512, 512))
                    self._tx[p.textura] = np.asarray(im.convert("RGBA"), np.uint8)
            except Exception:  # noqa: BLE001  imagem que o Pillow não lê: mostra sem textura
                self._tx[p.textura] = None
        return self._tx[p.textura]

    def _tempo(self):
        if not self.b.duracao:
            return 0.0
        return ((time.time() - self._t0) if self._t0 else self.view.t) % self.b.duracao

    def _pecas(self, M=None, exemplo=None):
        """Malhas no espaço do osso, já com o ajuste."""
        M = self.M if M is None else M
        if not self.partes:
            return self.b.malhas(self._tempo(), M)
        out, ex = [], self.b.model.meshes[0]
        X = self.F0 @ M
        for p in self.ligadas():
            en = self.material.get() == "energia"
            tex = ex.tex if en else self._img(p) if p.textura else p.rgba
            out.append(igb.Mesh(B.aplicar(p.pos, X).astype(np.float32), np.asarray(p.uv, np.float32), np.asarray(p.tris), tex, ex.color if en else p.cor, "Peça nova"))
        if self.ver_ex.get() if exemplo is None else exemplo:
            out += self.b.malhas()
        need(out, "Ligue pelo menos uma peça.")
        return out

    def _por(self, base):
        """post_fn da vista: junta a peça ao personagem na pose atual."""
        v = self.view
        out = copy.copy(base)
        if self.b is None:
            return out
        if v.stage:
            self.W = np.eye(4)
            out.meshes = self._pecas()
            return out
        anim.pose(v.skel, v.cur, v.t, lock_root=v.lock.get(), mirror=v.mirror.get())
        W = anim.bone_world(v.skel, "Bip01 " + OSSOS_MUA[self.osso.current() - 1])
        self.W = np.asarray(W, float) if W is not None else np.eye(4)
        L = []
        for m in self._pecas():
            m.pos = B.aplicar(m.pos, self.W).astype(np.float32)
            m.part = "bolton"
            L.append(m)
        out.meshes = list(base.meshes) + L
        return out

    def desenha_eixos(self):
        c = self.view.canvas
        c.delete("eixos")
        if self.b is None or self.view._last_prep is None or self.view.prep is None or self.ferramenta.get() == "vista":
            return
        try:
            o = B.aplicar([self.centro()], self.W)[0]
        except Exception:  # noqa: BLE001  nenhuma peça ligada
            return
        tam = self.view._last_prep.radius * .22 / max(self.view.zoom, .3)
        cam = self.view.camera()
        for i, k in enumerate("xyz"):
            q = o + self.W[i, :3] / np.linalg.norm(self.W[i, :3]) * tam
            x, y, _ = cam.project(np.array([o, q]))
            forte = self.eixo.get() in ("livre", k)
            c.create_line(x[0], y[0], x[1], y[1], fill=CORES[k] if forte else th.DIM, width=th.px(3 if forte else 1), arrow="last", tags="eixos")
            c.create_text(x[1], y[1], text=k.upper(), fill=CORES[k] if forte else th.DIM, font=th.UI_B, anchor="sw", tags="eixos")

    def _toca(self):
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        if self.animar.get() and self.b and self.b.duracao:
            self._t0 = self._t0 or time.time()
            if self.winfo_viewable() and not self.view.gesto:
                self.view.redraw(fast=True)
            self._job = self.after(50, self._toca)
        else:
            self._t0 = None
            self.view.redraw()

    # ---- salvar
    def resultado(self, nome):
        if self.partes:
            return B.criar(self.b.dados, self.partes, self.F0 @ self.M, nome, self.material.get() == "energia")
        return B.mover(self.b.dados, self.M)

    def salvar(self):
        nome = os.path.splitext(os.path.basename(self.nova or self.arq))[0]
        nome = "".join(x if x.isascii() and (x.isalnum() or x in "_-") else "_" for x in nome) if self.nova else nome
        f = filedialog.asksaveasfilename(parent=self, title="Salvar bolton", defaultextension=".igb", filetypes=[("Bolton do MUA", "*.igb")],
                                         initialdir=os.path.dirname(self.arq), initialfile=nome + ".igb")
        if f:
            self.gravar_em(f)

    def gravar_em(self, f):
        d = self.tentar(lambda: self.resultado(re.sub(r"[^A-Za-z0-9_\-]", "_", os.path.splitext(os.path.basename(f))[0])))
        if d is None:
            return False
        try:
            core.gravar(f, d, self.proj)
        except OSError as e:
            messagebox.showerror("Conversor", f"Não consegui gravar: {e}", parent=self)
            return False
        self._salvo = self.M.copy()
        th.toast(self, "Bolton salvo. A versão anterior, se havia, ficou guardada.", kind="ok")
        return True

    def varios(self):
        if self.partes or B.normal(self.M):
            return th.toast(self, "Ajuste primeiro um bolton pronto; depois escolha os outros que recebem o mesmo ajuste.", kind="warn")
        fs = filedialog.askopenfilenames(parent=self, title="Arquivos que recebem o mesmo ajuste", initialdir=os.path.dirname(self.arq), filetypes=[("Bolton do MUA", "*.igb")])
        if fs:
            self.aplicar_em(list(fs))

    def aplicar_em(self, fs, avisar=True):
        """Grava ao lado de cada arquivo uma cópia <nome>_ajustado (ou _solto/_projetil) com o mesmo ajuste."""
        M, onde = self.M.copy(), self.modo_soltar
        suf = {"chao": "_solto", "centro": "_projetil", None: "_ajustado"}[onde]

        def faz(diz):
            bons, ruins = [], []
            for f in fs:
                try:
                    with open(f, "rb") as fh:
                        d = fh.read()
                    d = B.mover(d, B.soltar(B.Bolton(d), onde) if onde else M)
                    g = os.path.splitext(f)[0] + suf + ".igb"
                    core.gravar(g, d, self.proj)
                    bons.append(g)
                except (core.ErroConversao, igb.IgbError, OSError) as e:
                    ruins.append(f"{os.path.basename(f)}: {e}")
            return bons, ruins

        def pronto(r):
            self.ultimos = r
            if avisar:
                messagebox.showinfo("Conversor", f"{len(r[0])} arquivos prontos, com {suf} no nome, ao lado dos originais." +
                                    ("\n\nFicaram de fora:\n" + "\n".join(r[1][:12]) if r[1] else ""), parent=self)
        self.rodar("Ajustando os arquivos...", faz, pronto, self.view)

    def pode_sair(self) -> bool:
        if self.b is None or (not self.partes and np.allclose(self.M, self._salvo)):
            return True
        if self.partes and np.allclose(self.M, self._salvo) and not self.volta:
            return True
        return messagebox.askyesno("Conversor", "O ajuste deste bolton não foi salvo. Descartar?", parent=self)
