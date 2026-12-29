"""Vista 3D da aba Ajustar pesos: ferramentas de seleção e pincel com o mouse do 3ds Max (botão do meio move,
Alt + meio ou botão direito gira) e os vértices desenhados por cima do modelo."""
from __future__ import annotations

import numpy as np
from PIL import Image

import theme as th
from galeria.ui import ModelView

from . import selecao

CTRL, SHIFT, ALT = 0x4, 0x1, 0x20000
LIVRE, MARCADO, ATRAS = (120, 190, 255), (255, 40, 40), (150, 45, 60)
SOMA, TIRA, PINCEL = th.SEL_SOMA, th.SEL_TIRA, th.SEL_PINCEL


class VistaPesos(ModelView):
    def __init__(self, parent, dona, **k):
        self.dona = dona                     # AbaPesos: s, dura, sel, ferramenta, forma...
        self.gesto = None                    # o que o botão esquerdo está fazendo: dict(tipo, pts, modo)
        self.mouse = None
        self.alvo = None                     # vértice embaixo do mouse
        self._fundo = None                   # última imagem sem os vértices
        self._so_pontos = False
        self._cache = {}
        self._pend = None
        self._orbita = False
        super().__init__(parent, **k)
        self.max_zoom = 12.0
        c = self.canvas
        c.bind("<Motion>", self._passeia)
        c.bind("<Leave>", self._sai)
        c.bind("<Double-1>", lambda e: self.set_view(0) if self.dona.ferramenta.get() == "girar" else self._press(e, "yaw"))
        c.bind("<Control-MouseWheel>", lambda e: (self.dona.muda_pincel(1.15 if e.delta > 0 else 1 / 1.15), "break")[1])

    # ---- onde os vértices estão agora (na pose que está na tela)
    def posicoes(self):
        p = self._last_prep
        if self._cache.get("prep") is not p:
            self._cache = {"prep": p, "P": np.vstack([m.pos for m in p.model.meshes]).astype(float), "tela": {}}
        return self._cache["P"]

    def tela(self, w=None, h=None):
        """(x, y, na frente) de todos os pontos no tamanho pedido (padrão: o da vista)."""
        c = self.canvas
        w, h = w or max(c.winfo_width(), 32), h or max(c.winfo_height(), 32)
        P = self.posicoes()
        k = (w, h, self.yaw, self.pitch, self.zoom, self.use_gpu())
        t = self._cache["tela"]
        if k not in t:
            cam = self._cam(w, h)
            x, y, _ = cam.project(P)
            f = selecao.na_frente(cam, P, self._tris(), w, h, .01 * self._last_prep.radius)
            if len(t) > 3:
                t.clear()
            t[k] = x, y, f
        return t[k]

    def _cam(self, w, h):
        from galeria import gpu, render
        return (gpu.ScreenCam if self.use_gpu() else render.Camera)(self._last_prep, w, h, self.yaw, self.pitch, self.zoom)

    def visiveis(self):
        """Pontos das partes que estão ligadas."""
        s = self.dona.s
        v = np.zeros(len(s.P), bool)
        for (_, a, b, _e), m in zip(s.partes, s.modelo.meshes):
            v[a:b] = m.part not in self.hidden
        return v

    def _tris(self):
        s = self.dona.s
        T = [m.tris + a for (_, a, _b, _e), m in zip(s.partes, s.modelo.meshes) if m.part not in self.hidden and len(m.tris)]
        return np.vstack(T) if T else np.zeros((0, 3), int)

    def alcancaveis(self):
        """Pontos que o mouse pode pegar: editáveis, de partes ligadas e (se pedido) só os da frente."""
        m = self.visiveis() & self.dona.s.editavel
        return m & self.tela()[2] if self.dona.so_frente.get() else m

    # ---- desenho
    def frame(self, w, h):
        if self._so_pontos and self._fundo is not None and self._fundo.size == (w, h):
            img = self._fundo
        else:
            img = super().frame(w, h).convert("RGB")
            self._fundo = img
        if self.dona.s is None or self.scene is not None or not self.dona.ver_vert.get() or self.playing:
            return img
        return self._vertices(img, w, h)

    def _vertices(self, img, w, h):
        s, d = self.dona.s, self.dona
        x, y, f = self.tela(w, h)
        a = np.array(img)
        esc = w / max(self.canvas.winfo_width(), 32)            # quadro rápido sai na metade do tamanho
        vis = self.visiveis() & s.editavel & (x > 4) & (x < w - 5) & (y > 4) & (y < h - 5)
        X, Y = x.astype(int), y.astype(int)
        dura, sel = d.dura, d.sel

        def carimbo(m, cor, lado, borda=None):
            n = max(1, round(th.px(lado) * esc))
            for tam, c in (((n + 2, borda), (n, cor)) if borda is not None else ((n, cor),)):
                o = np.arange(tam) - tam // 2
                for i in o:
                    for j in o:
                        a[Y[m] + i, X[m] + j] = c if np.ndim(c) == 1 else c[m]
        # vértices muito juntos na tela viram pontinhos, para não esconder a cor do peso
        q = vis & f
        area = float(np.ptp(x[q]) * np.ptp(y[q])) if q.any() else 1.0
        vao = (max(area, 1.0) * .5 / max(np.count_nonzero(q), 1)) ** .5 / max(esc * th.px(100) / 100, .01)
        tam = float(np.clip(vao * .55, 1, 5))                    # distância média entre vértices manda no tamanho
        borda = (15, 25, 45) if vao > 9 else None
        livre = vis & f & ~dura & (sel <= 0)
        if d.ferramenta.get() != "girar" or dura.any():
            carimbo(livre, LIVRE, max(1, tam - 2), borda)
        m = vis & ~dura & (sel > 0) & f                          # borda suave: laranja (forte) a azul (fraco), como no Max
        if m.any():
            t = sel[:, None]
            cor = np.where(t > .5, [255, 230, 0] + (np.array([255, 90, 0]) - [255, 230, 0]) * (t * 2 - 1),
                           [40, 110, 255] + (np.array([255, 230, 0]) - [40, 110, 255]) * t * 2).astype(np.uint8)
            carimbo(m, cor, max(2, tam - 1), borda)
        carimbo(vis & dura & ~f, ATRAS, max(1, tam - 2))                       # marcado do outro lado: aparece mais escuro
        carimbo(vis & dura & f, MARCADO, max(2, tam), (255, 255, 255) if vao > 9 else None)
        return Image.fromarray(a)

    def redraw(self, fast: bool = False):
        super().redraw(fast)
        self._guia()

    def pontos(self):
        """Redesenha só os vértices (o modelo não mudou)."""
        self._so_pontos = True
        try:
            self.redraw()
        finally:
            self._so_pontos = False

    def _guia(self):
        """Desenho do mouse: a região sendo marcada, o círculo do pincel e o vértice embaixo do cursor."""
        c = self.canvas
        c.delete("guia")
        d = self.dona
        if d.s is None or d.ferramenta.get() == "girar" or self.prep is None:
            return
        g = self.gesto
        cor = {"soma": SOMA, "tira": TIRA}.get(g["modo"] if g else None, th.WHITE)

        def linha(f, *p, **k):
            for larg, x in ((3, th.SEL_CONTORNO), (1, k.pop("cor", cor))):      # contorno escuro: aparece em qualquer fundo
                f(*p, width=th.px(larg), tags="guia", **{("fill" if f == c.create_line else "outline"): x}, **k)
        if g and g["tipo"] in ("ret", "circ", "laco") and len(g["pts"]) > 1:
            a, b = g["pts"][0], g["pts"][-1]
            if g["tipo"] == "ret":
                linha(c.create_rectangle, *a, *b, dash=(5, 3))
            elif g["tipo"] == "circ":
                r = float(np.hypot(b[0] - a[0], b[1] - a[1]))
                linha(c.create_oval, a[0] - r, a[1] - r, a[0] + r, a[1] + r, dash=(5, 3))
            else:
                linha(c.create_line, *[v for p in g["pts"] for v in p])
                c.create_line(*b, *a, fill=cor, dash=(3, 3), tags="guia")
            return
        if self.mouse is None:
            return
        if d.usa_circulo():
            (x, y), r = self.mouse, d.raio_px()
            linha(c.create_oval, x - r, y - r, x + r, y + r, cor=PINCEL if d.ferramenta.get() == "peso" else cor)
        elif self.alvo is not None and not g:
            x, y = self.tela()[0][self.alvo], self.tela()[1][self.alvo]
            r = th.px(8)
            linha(c.create_oval, x - r, y - r, x + r, y + r, cor=PINCEL)

    # ---- mouse
    def _passeia(self, e):
        self.mouse = (e.x, e.y)
        d = self.dona
        if d.s is None or d.ferramenta.get() == "girar" or self.playing or self._last_prep is None:
            return
        x, y, _ = self.tela()
        self.alvo = selecao.mais_perto(x, y, self.mouse, self.alcancaveis(), th.px(14))
        d.mostra_alvo(self.alvo)
        self._guia()

    def _sai(self, _e):
        self.mouse = self.alvo = None
        self.canvas.delete("guia")

    @staticmethod
    def modo(e):
        return "tira" if e.state & (ALT | SHIFT) else "soma" if e.state & CTRL else "nova"

    def _press(self, e, mode):
        self.canvas.focus_set()
        d = self.dona
        if mode != "yaw" or d.s is None or d.ferramenta.get() == "girar" or self.prep is None:
            return super()._press(e, mode)
        if self.playing:                     # com a animação andando não dá para mirar: para no quadro
            self.stop()
            self.redraw()
        self.mouse = (e.x, e.y)
        if d.ferramenta.get() == "peso":
            if not d.comeca_pincel():
                return
            self.gesto = {"tipo": "peso", "pts": [self.mouse], "modo": None, "estado": e.state}
            self._peso_em()
        else:
            m = self.modo(e)
            self.gesto = {"tipo": d.forma.get(), "pts": [self.mouse], "modo": m, "antes": d.dura.copy()}
            if d.forma.get() == "pincel":
                self._marca_em()

    def _motion(self, e):
        g = self.gesto
        if g is None:
            return super()._motion(e)
        self.mouse = (e.x, e.y)
        if g["tipo"] in ("ret", "circ"):
            g["pts"][1:] = [self.mouse]
        else:
            g["pts"].append(self.mouse)
        g["estado"] = e.state
        if g["tipo"] in ("peso", "pincel"):
            if self._pend is None:           # junta os movimentos que chegam enquanto desenha
                self._pend = self.after(1, self._passo)
        else:
            self._guia()

    def _passo(self):
        self._pend = None
        g = self.gesto
        if g:
            self._peso_em() if g["tipo"] == "peso" else self._marca_em()

    def _trilha(self, raio):
        """Pontos da pincelada que ainda não foram usados, completando os saltos do mouse rápido."""
        g = self.gesto
        i = g.get("feito", 0)
        p = [np.array(v, float) for v in g["pts"][max(i - 1, 0):]]
        g["feito"] = len(g["pts"])
        out = p[:1] if i == 0 else []
        for a, b in zip(p, p[1:]):
            n = max(1, int(np.ceil(np.linalg.norm(b - a) / max(raio * .5, 1))))
            out += [a + (b - a) * k / n for k in range(1, n + 1)]
        return out

    def _marca_em(self):
        d, g = self.dona, self.gesto
        x, y, _ = self.tela()
        m = g.setdefault("m", np.zeros(len(x), bool))
        for c in self._trilha(d.raio_px()):
            m |= selecao.circulo(x, y, c, d.raio_px())
        d.marcar(m & self.alcancaveis(), g["modo"], g["antes"])

    def _peso_em(self):
        d, g = self.dona, self.gesto
        x, y, _ = self.tela()
        r = d.raio_px()
        f = g.setdefault("m", np.zeros(len(x)))
        for c in self._trilha(r):
            np.maximum(f, np.clip(1 - ((x - c[0]) ** 2 + (y - c[1]) ** 2) / (r * r), 0, 1), out=f)
        d.pincela(f * self.alcancaveis(), g["estado"])

    def _release(self, e):
        g = self.gesto
        if g is None:
            return super()._release(e)
        if self._pend is not None:
            self.after_cancel(self._pend)
            self._pend = None
            self._passo()
        self.gesto = None
        d = self.dona
        if g["tipo"] == "peso":
            d.termina_pincel()
        elif g["tipo"] == "pincel":
            d.fim_marca(g["antes"])
        else:
            a, b = g["pts"][0], g["pts"][-1]
            x, y, _ = self.tela()
            ok = self.alcancaveis()
            if max(max(abs(p[0] - a[0]), abs(p[1] - a[1])) for p in g["pts"]) < th.px(4):       # foi um clique
                i = selecao.mais_perto(x, y, a, ok, th.px(14))
                m = np.zeros(len(x), bool)
                if i is not None:
                    m[i] = True
            elif g["tipo"] == "ret":
                m = selecao.retangulo(x, y, a, b)
            elif g["tipo"] == "circ":
                m = selecao.circulo(x, y, a, float(np.hypot(b[0] - a[0], b[1] - a[1])))
            else:
                m = selecao.laco(x, y, g["pts"])
            d.marcar(m & ok, g["modo"], g["antes"])
            d.fim_marca(g["antes"])
        self._guia()

    # Alt + botão do meio gira, como no Max
    def _pan_press(self, e):
        if e.state & ALT and self.gesto is None:
            self._orbita = True
            return super()._press(e, "pitch")
        if self.gesto is None:
            super()._pan_press(e)

    def _pan_move(self, e):
        super()._motion(e) if self._orbita else super()._pan_move(e)

    def _pan_release(self, e):
        if self._orbita:
            self._orbita = False
            return super()._release(e)
        super()._pan_release(e)

    def focar(self):
        """Z do Max: enquadra o que está marcado (ou o modelo todo)."""
        d = self.dona
        if d.s is None or self.prep is None or self._last_prep is None:
            return
        if not d.dura.any():
            self.zoom, self.pan = self.default_zoom, np.zeros(3)
        else:
            Q = self.posicoes()[d.dura]
            lo, hi = Q.min(0), Q.max(0)
            self.pan = (lo + hi) / 2 - (np.asarray(self._last_prep.center) - self.pan)
            self.zoom = float(np.clip(self.prep.radius / max(np.linalg.norm(hi - lo) * .8, 1e-3), 1, 8))
        self.redraw()
