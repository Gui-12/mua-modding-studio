"""Janela Ligar ossos: mostra os ossos que vieram no arquivo, onde cada um puxa, e deixa escolher em que osso do MUA ele fica preso.
Quando o esqueleto não tem template (m.generico), é aqui que quem usa diz qual osso é qual."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

import numpy as np

import theme as th

from . import esqueleto, ligacoes
from .motor import MAPA
from .modelo import ErroConversao
from .ui import arvore, lbl, paragrafo, titulo

OSSOS_MUA = ["Pelvis", "Spine", "Spine1", "Spine2", "Neck", "Head"] + [
    f"{s} {o}" for s in "LR" for o in ("Clavicle", "UpperArm", "Forearm", "Hand", "Finger0", "Finger01", "Finger1", "Finger11", "Thigh", "Calf", "Foot", "Toe0")]
SOZINHO = "Automático"
SEGUE = "Segue o de cima"
OSSO, LIGADO, MARCA = (95, 110, 130), (74, 222, 128), (251, 191, 36)


def vista(pai, dona):
    """ModelView com o esqueleto do arquivo desenhado por cima; clicar num osso seleciona ele na lista."""
    from galeria import gpu, render
    from galeria.ui import ModelView

    class VistaOssos(ModelView):
        def pontos(self, w, h):
            cam = (gpu.ScreenCam if self.use_gpu() else render.Camera)(self._last_prep, w, h, self.yaw, self.pitch, self.zoom)
            x, y, _ = cam.project(dona.m.OJ)
            return x, y

        def frame(self, w, h):
            from PIL import ImageDraw
            img = super().frame(w, h).convert("RGB")
            m = dona.m
            if self.model is None or not len(m.OJ):
                return img
            x, y = self.pontos(w, h)
            g, sel, t = ImageDraw.Draw(img), set(dona.escolhidos()), max(2, th.px(3) * w // max(self.canvas.winfo_width(), 32))
            n = len(m.OJ)
            for i in range(n):
                p = m.ossos_pai[i]
                if 0 <= p < n and p != i and i in dona.corpo:
                    g.line((x[p], y[p], x[i], y[i]), fill=MARCA if i in sel else OSSO, width=max(1, t // 2))
            for i in sorted(dona.corpo | sel, key=lambda i: (i in sel, m.ossos[i] in dona.mapa)):
                if i < n:
                    r = t + 2 if i in sel else t
                    g.ellipse((x[i] - r, y[i] - r, x[i] + r, y[i] + r), fill=MARCA if i in sel else LIGADO if m.ossos[i] in dona.mapa else OSSO,
                              outline=(15, 20, 28))
            return img
    v = VistaOssos(pai, bg=th.BG, allow_gpu=True)
    ini = [0, 0]
    v.canvas.bind("<ButtonPress-1>", lambda e: ini.__setitem__(slice(None), (e.x, e.y)), add="+")

    def solta(e):
        if v.model is None or abs(e.x - ini[0]) + abs(e.y - ini[1]) > 4:
            return
        x, y = v.pontos(max(v.canvas.winfo_width(), 32), max(v.canvas.winfo_height(), 32))
        d = np.hypot(x - e.x, y - e.y)
        d[[i for i in range(len(d)) if i not in dona.corpo]] = 1e9
        if d.min() < th.px(14):
            i = str(int(d.argmin()))
            if dona.t.exists(i):
                if e.state & 0x4:
                    dona.t.selection_add(i)
                else:
                    dona.t.selection_set(i)
                dona.t.see(i)
    v.canvas.bind("<ButtonRelease-1>", solta, add="+")
    return v


class JanelaOssos(tk.Toplevel):
    def __init__(self, aba, modelo, pronto):
        super().__init__(aba)
        import extras
        self.m, self.pronto = modelo, pronto
        self.mapa = dict(modelo.mapa)
        self.gen = modelo.generico
        self.corpo = set()                           # ossos desenhados: os que têm peso ou levam a algum que tem
        self.title("Ligar ossos")
        self.configure(bg=th.BG)
        extras.fit(self, 1080, 700, key="conversor:ossos", esc=True)
        self.transient(aba.winfo_toplevel())
        th.dark_titlebar(self)
        n = len(modelo.ossos)
        b, v = modelo.PO[:, 2].astype(int), modelo.PO[:, 1].astype(int)
        usa = np.zeros(len(modelo.P), bool)          # só o que vai ser convertido
        usa[np.unique(modelo.pi[modelo.F[np.isin(modelo.fm, modelo.usadas())]])] = True
        self.total = np.bincount(b, modelo.PO[:, 0] * usa[v], n) if len(b) else np.zeros(n)
        self.filhos = {i: [j for j in range(n) if modelo.ossos_pai[j] == i and j != i] for i in range(n)}
        if self.gen:
            self._aviso()
        pe = tk.Frame(self, bg=th.PANEL)
        pe.pack(side="bottom", fill="x")
        th.Button(pe, text="Usar e converter", style="Accent.TButton", command=self.usar).pack(side="right", padx=10, pady=8)
        th.Button(pe, text="Cancelar", command=self.destroy).pack(side="right", pady=8)
        self.resumo = lbl(pe, "", "dim", th.UI_S)
        self.resumo.pack(side="left", padx=10)
        if self.gen:
            self._rodape()
        e = tk.Frame(self, bg=th.BG, width=th.px(500))
        e.pack_propagate(False)
        e.pack(side="left", fill="y", padx=10, pady=10)
        paragrafo(e, "Clique num osso (na lista ou no desenho), escolha qual ele é no MUA e clique em Ligar. O que não for ligado, como cabelo e "
                     "enfeites, acompanha o osso de cima." if self.gen else
                     "Selecione os ossos do modelo (Ctrl ou Shift para vários) e escolha onde prender. Exemplo: todos os ossos da capa no "
                     "Spine2. A cor à direita mostra o que eles puxam.").pack(fill="x")
        ed = tk.Frame(e, bg=th.BG)
        ed.pack(side="bottom", fill="x")
        f, self.t = arvore(e, [("osso", "Osso do modelo", 230), ("p", "Puxa", 60), ("vai", "Vai para", 150)], selectmode="extended")
        f.pack(fill="both", expand=True, pady=6)
        self.t.tag_configure("meu", foreground=th.ACCENT)
        self.t.bind("<<TreeviewSelect>>", lambda _e: self.pintar())
        x = tk.Frame(ed, bg=th.BG)
        x.pack(fill="x")
        lbl(x, "Prender em").pack(side="left")
        self.alvo = ttk.Combobox(x, state="readonly", values=[SEGUE if self.gen else SOZINHO, *OSSOS_MUA], width=14)
        self.alvo.set("Spine2")
        self.alvo.pack(side="left", padx=6)
        self.b_liga = th.Button(x, text="Ligar", command=self.ligar)
        self.b_liga.pack(side="left")
        b = th.Button(x, text="Incluir os de baixo", command=self.descer)
        b.pack(side="left", padx=6)
        th.tooltip(b, "Seleciona também os ossos pendurados nos selecionados, como a corrente toda da capa")
        if self.gen:
            b = th.Button(ed, text="Copiar para o outro lado", command=self.espelhar)
            b.pack(anchor="w", pady=(6, 0))
            th.tooltip(b, "Liga o braço e a perna do outro lado igual ao que você já ligou deste")
            self.falta = paragrafo(ed)
            self.falta.pack(fill="x", pady=(6, 0))
        titulo(ed, "Templates salvos")
        x = th.Flow(ed)
        x.pack(fill="x")
        self.base = x.add(ttk.Combobox(x, state="readonly", width=22))
        x.add(th.Button(x, text="Usar template", command=self.usar_base))
        if not self.gen:                             # sem template, quem salva é a caixa de baixo
            x.add(th.Button(x, text="Salvar template...", command=self.salvar_base))
        x.add(th.Button(x, text="Apagar", command=self.apagar_base))
        self.achou = paragrafo(ed)
        self.achou.pack(fill="x", pady=(4, 0))
        from galeria.ui import ModelView
        self.view = vista(self, self) if self.gen else ModelView(self, bg=th.BG, allow_gpu=True)
        self.view.pack(side="right", fill="both", expand=True, padx=(0, 10), pady=10)
        self._bases(modelo.template or ligacoes.reconhecer(modelo.ossos), not modelo.template)
        self.lista()
        capa = [str(i) for i, o in enumerate(modelo.ossos) if o in modelo.ossos_capa and self.t.exists(str(i))]
        self.t.selection_set(capa or self.t.get_children()[:1])
        if capa:
            self.t.see(capa[0])
        if self.gen:
            self._mostra_alvo()
        self.view.set_model(self._modelo())

    # ---- esqueleto sem template
    def _aviso(self):
        f = tk.Frame(self, bg=th.PANEL)
        f.pack(side="top", fill="x")
        m = self.m
        if m.sem_ossos:
            t, x = "Este modelo não tem esqueleto", ("Criei os ossos do MUA no tamanho do corpo e distribuí os pesos pela distância. Confira no desenho se eles "
                                                    "caíram no lugar; depois acerte os pesos na aba Ajustar pesos.")
        elif m.template:
            t, x = f"Template \"{m.template}\" aplicado", "As ligações vieram do que você salvou. Mude o que quiser."
        else:
            n = len(self.mapa)
            t = "Ainda não existe template para este esqueleto"
            x = (f"Pelos nomes, sugeri {n} ligações. Confira e complete: verde no desenho é osso ligado. Salvando como template, os próximos modelos "
                 "com estes ossos abrem prontos." if n else
                 "Os nomes dos ossos não me dizem nada. Ligue cada osso principal do corpo. Salvando como template, os próximos modelos com estes "
                 "ossos abrem prontos.")
        lbl(f, t, "strong", th.UI_B).pack(fill="x", padx=10, pady=(8, 0))
        paragrafo(f, x, "fg").pack(fill="x", padx=10, pady=(2, 8))

    def _rodape(self):
        """Linha com o nome do template e a pose, logo acima dos botões."""
        f = tk.Frame(self, bg=th.BG)
        f.pack(side="bottom", fill="x", padx=10, pady=(0, 8))
        self.reto = tk.IntVar(value=int(self.m.endireitar))
        c = th.Check(f, text="Colocar na pose do jogo", variable=self.reto)
        c.pack(side="right")
        th.tooltip(c, "Desfaz a pose do arquivo (braço dobrado, tronco virado) e deixa o corpo na pose do esqueleto base")
        self.guarda = tk.IntVar(value=int(not self.m.template and not self.m.sem_ossos))
        import os
        d = os.path.basename(os.path.dirname(os.path.abspath(self.m.arquivo)))
        self.nome_t = tk.StringVar(value=self.m.template or (self.m.nome if self.m.nome.lower() != d.lower() else d))
        if not self.m.sem_ossos:
            th.Check(f, text="Salvar como template", variable=self.guarda).pack(side="left")
            ttk.Entry(f, textvariable=self.nome_t, width=28).pack(side="left", padx=6)

    def espelhar(self):
        n = len(self.mapa)
        self.mapa = esqueleto.espelhar(self.mapa, self.m.ossos, self.m.OJ)
        self.lista()
        self.pintar()
        k = len(self.mapa) - n
        th.toast(self, f"{k} ossos ligados do outro lado." if k else "Não achei nada novo para ligar do outro lado.", kind="ok" if k else "warn")

    def _mostra_alvo(self):
        L = self.escolhidos()
        a = self.mapa.get(self.m.ossos[L[0]]) if L else None
        if a:
            self.alvo.current(1 + OSSOS_MUA.index(a[6:]))

    # ---- lista
    def auto(self, i):
        j = self.m.juntas[self.m.casa[i]]
        return MAPA.get(j, MAPA["HIPS"]).replace("Bip01 ", "")

    def lista(self):
        sel = self.t.selection()
        self.t.delete(*self.t.get_children())
        tot = self.total.sum() or 1
        seg = esqueleto.seguir(self.m.ossos, self.m.ossos_pai, self.mapa) if self.gen else []

        def vai(i, a):
            if a:
                return a.replace("Bip01 ", "")
            if not self.gen:
                return f"{self.auto(i)} (auto)"
            return f"segue {seg[i][6:]}" if seg[i] else "solto"

        def conta(i):
            return self.total[i] + sum(conta(j) for j in self.filhos[i])

        def tem_ligado(i):
            return self.m.ossos[i] in self.mapa or any(tem_ligado(j) for j in self.filhos[i])

        def poe(i, nivel):
            o = self.m.ossos[i]
            if conta(i) <= 1e-6 and not (self.gen and tem_ligado(i)):
                return
            self.corpo.add(i)
            a = self.mapa.get(o)
            self.t.insert("", "end", iid=str(i), text="   " * nivel + (o or "(pontos sem osso)"), tags=("meu",) if a else (),
                          values=(f"{self.total[i] / tot * 100:.1f}%" if self.total[i] else "", vai(i, a)))
            for j in self.filhos[i]:
                poe(j, nivel + 1)
        n = len(self.m.ossos)
        for i in range(n):
            if not 0 <= self.m.ossos_pai[i] < n or self.m.ossos_pai[i] == i:
                poe(i, 0)
        self.t.selection_set([s for s in sel if self.t.exists(s)])
        k = sum(1 for o in self.m.ossos if o in self.mapa)
        self.resumo.configure(text=f"{k} ossos ligados." if self.gen else f"{k} ossos escolhidos; os outros seguem o automático." if k else "Tudo no automático.")
        if self.gen:
            f = esqueleto.faltam(self.mapa)
            self.falta.configure(text=f"Falta ligar: {', '.join(f)}. Se o modelo não tiver, deixe assim: calculo a posição pelo tamanho do corpo."
                                 if f else "Os ossos principais estão todos ligados.", fg=th.WARN_SOFT if f else th.OK)

    def escolhidos(self):
        return [int(i) for i in self.t.selection()]

    def descer(self):
        L, fila = set(), self.escolhidos()
        while fila:
            i = fila.pop()
            if i not in L:
                L.add(i)
                fila += self.filhos[i]
        self.t.selection_set([str(i) for i in L if self.t.exists(str(i))])

    def ligar(self):
        L = self.escolhidos()
        if not L:
            return th.toast(self, "Selecione os ossos na lista.", kind="warn")
        for i in L:
            o = self.m.ossos[i]
            if self.alvo.current() == 0:
                self.mapa.pop(o, None)
            else:
                self.mapa[o] = "Bip01 " + OSSOS_MUA[self.alvo.current() - 1]
        self.lista()
        self.pintar()

    # ---- bases
    def _bases(self, escolher=None, achada=True):
        L = sorted(ligacoes.lista())
        self.base["values"] = L
        self.base.set(escolher if escolher in L else "")
        self.achou.configure(text=f"O template \"{escolher}\" combina com os ossos deste modelo. Clique em Usar template." if escolher and achada else
                             "Salve as ligações para usar em outros modelos com os mesmos ossos.")

    def usar_base(self):
        b = ligacoes.lista().get(self.base.get())
        if not b:
            return th.toast(self, "Escolha um template na lista.", kind="warn")
        x = ligacoes.aplicar(b, self.m.ossos)
        if self.gen and x and ligacoes.completo(b):
            self.mapa = {}                           # template do corpo inteiro troca as sugestões, não se mistura com elas
        self.mapa.update(x)
        self.lista()
        self.pintar()
        th.toast(self, f"{len(x)} de {len(b)} ossos do template existem neste modelo.", kind="ok" if x else "warn")

    def salvar_base(self, nome=None):
        nome = nome or simpledialog.askstring("Salvar template", "Nome do template (ex.: Capa da Liga no Spine2):", initialvalue=self.base.get(), parent=self)
        if not nome:
            return
        if nome.strip() in ligacoes.lista() and not messagebox.askyesno("Conversor", f"Já existe o template \"{nome.strip()}\". Trocar?", parent=self):
            return
        try:
            ligacoes.salvar(nome, {o: a for o, a in self.mapa.items() if o in self.m.ossos})
        except ErroConversao as e:
            return messagebox.showerror("Conversor", str(e), parent=self)
        self._bases(nome.strip(), False)
        th.toast(self, "Template salvo.", kind="ok")
        return True

    def apagar_base(self):
        n = self.base.get()
        if n and messagebox.askyesno("Conversor", f"Apagar o template \"{n}\"?", parent=self):
            ligacoes.apagar(n)
            self._bases()

    # ---- vista
    def _modelo(self):
        """O modelo original com a cor do peso dos ossos selecionados."""
        from galeria import igb
        from .ui_pesos import _rampa
        m = self.m
        w = np.zeros(len(m.P))
        q = np.isin(m.PO[:, 2].astype(int), self.escolhidos())
        np.add.at(w, m.PO[q, 1].astype(int), m.PO[q, 0])
        w /= np.maximum(m.W.sum(1), 1e-9) if not self.gen else 1.0
        out, r = igb.Model(), _rampa()
        for i in m.usadas():
            c, tri = np.unique(m.pi[m.F[m.fm == i]], return_inverse=True)
            uv = np.stack([np.clip(w[c], 0, 1) * .98 + .005, np.full(len(c), .5)], 1).astype(np.float32)
            out.meshes.append(igb.Mesh(m.P[c].astype(np.float32), uv, tri.reshape(-1, 3), r, (1, 1, 1, 1), m.pecas[i].nome))
        P = np.vstack([x.pos for x in out.meshes]) if out.meshes else np.zeros((1, 3))
        out.vertices, out.triangles = len(P), sum(len(x.tris) for x in out.meshes)
        out.center = (P.min(0) + P.max(0)) / 2
        out.radius = float(np.linalg.norm(P - out.center, axis=1).max()) or 1.0
        return out

    def pintar(self):
        if self.gen:
            self._mostra_alvo()
        v = self.view
        if v.model is None:
            return
        from galeria import render
        v.model = self._modelo()
        v.prep = render.Prepared(v.model, v.hidden)
        v.redraw()

    def usar(self):
        if self.gen:
            if not self.mapa:
                return th.toast(self, "Ligue pelo menos um osso.", kind="warn")
            if self.guarda.get():
                if not ligacoes.completo(self.mapa):
                    if not messagebox.askyesno("Conversor", "Faltam a cabeça, um braço ou uma perna, então este template não será reconhecido sozinho em outros "
                                               "modelos (você ainda pode escolher ele na lista). Salvar assim mesmo?", parent=self):
                        return
                if not self.salvar_base(self.nome_t.get()):
                    return
                self.m.template = self.nome_t.get().strip()
            self.m.endireitar, self.m.confirmado = bool(self.reto.get()), True
        self.m.mapa = {o: a for o, a in self.mapa.items() if o in self.m.ossos}
        if self.gen:
            esqueleto.marcar_armas(self.m)
        self.destroy()
        self.pronto()
