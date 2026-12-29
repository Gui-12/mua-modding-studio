"""Widget de mapa: desenha um minimapa do jogo (automap.py) e marcadores clicáveis por cima.

Uso:
    m = MapCanvas(parent, on_click=f, on_menu=g)
    m.load("automaps/sim/sim_omega2.zam")
    m.set_markers([{"key": "35", "x": 7645.6, "y": 4619.2, "kind": "boss", "text": "35", "label": "Scorpion",
                    "tip": "slot 35: Scorpion"}, ...])
kind: boss | enemy | neutral | off | empty | start | npc.
Mouse: roda = zoom, arrastar = mover (também com o botão do meio), arrastar com o botão DIREITO = girar e inclinar
(Shift = de 15 em 15 graus; Alt + botão do meio também gira, como no 3ds Max), duplo clique no fundo = enquadrar.
Clique direito parado = on_menu. Teclas com o mapa em foco: Q/E giram, N = norte para cima, V = plano/inclinado, F = enquadrar.
No canto fica a bússola (arrastar gira, clicar volta o norte para cima) e os botões das mesmas ações.
Marcador com "drag": True pode ser arrastado se houver on_drop(marcador, x_mundo, y_mundo).
to_world(x_tela, y_tela) dá a coordenada do mundo de um clique (para criar pontos novos), com o mapa em qualquer ângulo:
o clique vale sempre no plano do chão.

O desenho do mapa é uma imagem só (Pillow): rápida enquanto se mexe, com bordas suavizadas quando para.
"""
from __future__ import annotations

import math
import time
import tkinter as tk

import numpy as np
from PIL import Image, ImageDraw, ImageTk

import theme as th
import automap


def _colors():
    return {
        "floor": th.mix(th.BG, "#8ea9cf", .55), "wall": th.mix(th.BG, th.FG, .78), "bg": th.BG,
        "boss": th.AMBER, "enemy": th.ERR_SOFT, "neutral": th.OK, "off": th.FAINT, "empty": th.DIM,
        "start": th.ACCENT, "npc": th.PURPLE, "link": th.SYN_KEY, "sel": th.STRONG,
    }


TILT = 50.0       # inclinação do botão "3D"
TILT_MAX = 70.0


def _rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


class MapCanvas(tk.Frame):
    def __init__(self, parent, on_click=None, on_menu=None, on_double=None, on_drop=None):
        super().__init__(parent, bg=th.BG)
        self.on_drop = on_drop
        self.cv = tk.Canvas(self, bg=th.BG, highlightthickness=0, borderwidth=0, cursor="fleur")
        self.cv.pack(fill="both", expand=True)
        self.on_click, self.on_menu, self.on_double = on_click, on_menu, on_double
        self.map: automap.Automap | None = None
        self.markers: list[dict] = []
        self.selected: set = set()
        self.show_labels = False  # False: só os nomes de chefe/aliado/início; os outros aparecem ao passar o mouse
        # ox, oy = onde a origem do mundo (0, 0, chão) cai na tela; yaw/tilt em graus (0, 0 = visto de cima, norte para cima)
        self.scale, self.ox, self.oy = 1.0, 0.0, 0.0
        self.yaw = self.tilt = 0.0
        self._tri = None         # triângulos do mapa em numpy
        self._img_key = self._photo = None
        self._mexeu = False      # o usuário já escolheu a vista: mudar o tamanho não reenquadra
        self._fine_job = self._anim_job = self._draw_job = None
        self._orbit = self._pan = None
        self._girou = False
        self._drag = None
        self._fit_pending = True
        self.msg = ""
        cv = self.cv
        cv.bind("<Configure>", lambda e: self._on_resize())
        cv.bind("<MouseWheel>", self._wheel)
        cv.bind("<ButtonPress-1>", self._press)
        cv.bind("<B1-Motion>", self._move)
        cv.bind("<ButtonRelease-1>", self._release)
        cv.bind("<Double-Button-1>", self._double)
        cv.bind("<ButtonPress-3>", self._orbit_press)
        cv.bind("<B3-Motion>", self._orbit_move)
        cv.bind("<ButtonRelease-3>", self._orbit_release)
        cv.bind("<ButtonPress-2>", self._mid_press)
        cv.bind("<B2-Motion>", self._mid_move)
        cv.bind("<ButtonRelease-2>", self._mid_release)
        for keys, fn in ((("q", "Q"), lambda: self.turn(45)), (("e", "E"), lambda: self.turn(-45)),
                         (("n", "N"), self.north), (("v", "V"), self.toggle_tilt), (("f", "F"), self.reset_view)):
            for k in keys:
                cv.bind(f"<KeyPress-{k}>", lambda e, fn=fn: (fn(), "break")[1])
        cv.bind("<Motion>", self._hover)
        cv.bind("<Leave>", lambda e: (th.hide_tip(), setattr(self, "_tip", None)))
        self._tip = None

    # ---- dados ----------------------------------------------------------------------------------
    def load(self, zam_path: str | None, message: str = ""):
        self.map = self._tri = self._img_key = None
        self.msg = message
        if zam_path:
            try:
                self.map = automap.Automap(zam_path)
                self._tri = self._triangles(self.map)
            except Exception as e:
                self.msg = f"Não consegui ler o minimapa: {e}"
        self._fit_pending = True
        self.redraw()

    @staticmethod
    def _triangles(m):
        """(vértices n x 3 x 3 com a altura contada do chão, parede?, cor de cada um: 0 chão, 1 topo, 2.. lados)."""
        t = list(m.triangles())
        if not t:
            return None
        v = np.array(m.verts, np.float64).reshape(-1, 3)
        v[:, 2] -= m.floor_z
        idx = np.array([x[:3] for x in t])
        return v[idx], np.array([x[3] for x in t], bool)

    def set_markers(self, markers: list[dict], keep_view: bool = True):
        self.markers = markers
        if not keep_view:
            self._fit_pending = True
        self.redraw()

    def select(self, keys):
        self.selected = set(keys)
        self.redraw()

    # ---- coordenadas ------------------------------------------------------------------------------
    def _extent(self):
        xs, ys = [], []
        if self.map is not None:
            x0, y0, x1, y1 = self.map.bounds
            xs += [x0, x1]
            ys += [y0, y1]
        for m in self.markers:
            xs.append(m["x"])
            ys.append(m["y"])
        if not xs:
            return 0, 0, 1, 1
        return min(xs), min(ys), max(xs), max(ys)

    def _axes(self):
        a, t = math.radians(self.yaw), math.radians(self.tilt)
        return math.cos(a), math.sin(a), math.cos(t), math.sin(t)

    def fit(self):
        w, h = max(self.cv.winfo_width(), 50), max(self.cv.winfo_height(), 50)
        c, s, ct, st = self._axes()
        pts = [(m["x"], m["y"], 0.0) for m in self.markers]
        if self._tri is not None:   # o que o mapa ocupa de verdade nesta vista, não a caixa dele
            p = np.vstack([self._tri[0].reshape(-1, 3), np.array(pts).reshape(-1, 3)])
        else:
            x0, y0, x1, y1 = self._extent()
            p = np.array([*pts, (x0, y0, 0), (x1, y1, 0)], float)
        us, vs = p[:, 0] * c - p[:, 1] * s, (p[:, 0] * s + p[:, 1] * c) * ct + p[:, 2] * st
        pad = th.px(24)
        lado = th.px(56) if w > th.px(360) else 0   # espaço da bússola e dos botões
        self.scale = float(min((w - 2 * pad - lado) / max(us.max() - us.min(), 1), (h - 2 * pad) / max(vs.max() - vs.min(), 1)))
        self.ox = (w - lado) / 2 - float(us.max() + us.min()) / 2 * self.scale
        self.oy = h / 2 + float(vs.max() + vs.min()) / 2 * self.scale  # y do mundo cresce para cima
        self._fit_pending = self._mexeu = False

    def to_screen(self, x, y, z=0.0):
        """z = altura acima do chão."""
        c, s, ct, st = self._axes()
        return self.ox + (x * c - y * s) * self.scale, self.oy - ((x * s + y * c) * ct + z * st) * self.scale

    def to_world(self, sx, sy):
        c, s, ct, _st = self._axes()
        u, v = (sx - self.ox) / self.scale, (self.oy - sy) / self.scale / ct
        return u * c + v * s, v * c - u * s

    # ---- câmera -------------------------------------------------------------------------------------
    def set_view(self, yaw, tilt, pivot=None):
        """Gira/inclina mantendo parado o ponto do chão que está em pivot (tela; padrão: o meio)."""
        px, py = pivot or (self.cv.winfo_width() / 2, self.cv.winfo_height() / 2)
        wx, wy = self.to_world(px, py)
        self.yaw = (yaw + 180) % 360 - 180
        self.tilt = min(max(tilt, 0.0), TILT_MAX)
        x, y = self.to_screen(wx, wy)
        self.ox += px - x
        self.oy += py - y
        self._mexeu = True
        self._soon()

    def _animate(self, yaw, tilt, enquadrar=False):
        """Vai até a vista pedida em ~0,2 s (pelo caminho mais curto)."""
        if self._anim_job is not None:
            self.after_cancel(self._anim_job)
        y0, t0, dy, dt = self.yaw, self.tilt, (yaw - self.yaw + 180) % 360 - 180, tilt - self.tilt
        ini = time.perf_counter()

        def passo():
            self._anim_job = None
            k = min(1.0, (time.perf_counter() - ini) / .2)
            e = 1 - (1 - k) ** 3
            self.set_view(y0 + dy * e, t0 + dt * e)
            if enquadrar:
                self.fit()
            if k < 1:
                self._anim_job = self.after(12, passo)
            else:
                self._destino = None
        self._destino = (yaw, tilt)
        passo()

    def _alvo(self):
        return (self._anim_job is not None and self._destino) or (self.yaw, self.tilt)

    def turn(self, graus):
        """Gira até o próximo múltiplo de 45 graus nesse sentido (positivo = anti-horário)."""
        y, t = self._alvo()
        k = y / 45
        self._animate((math.floor(k + 1e-6) + 1 if graus > 0 else math.ceil(k - 1e-6) - 1) * 45, t)

    def north(self):
        self._animate(0, self._alvo()[1])

    def toggle_tilt(self):
        y, t = self._alvo()
        self._animate(y, 0 if t > 1 else TILT)

    def reset_view(self):
        self.fit()
        self.redraw()

    # ---- desenho -----------------------------------------------------------------------------------
    def _on_resize(self):
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        old, self._size = getattr(self, "_size", None), (w, h)
        if self._mexeu and old and not self._fit_pending:   # vista escolhida pelo usuário: só mantém o centro
            self.ox += (w - old[0]) / 2
            self.oy += (h - old[1]) / 2
        else:
            self._fit_pending = True
        self.redraw()

    def _soon(self):
        """Junta os movimentos do mouse: um desenho por vez."""
        if self._draw_job is None:
            self._draw_job = self.after(8, self._draw_now)

    def _draw_now(self):
        self._draw_job = None
        self.redraw(rapido=True)

    def destroy(self):
        for job in (self._draw_job, self._fine_job, self._anim_job):
            if job is not None:
                self.after_cancel(job)
        self._draw_job = self._fine_job = self._anim_job = None
        super().destroy()

    def _render(self, w, h, aa):
        """Imagem do mapa na vista atual. aa = desenha maior e reduz (bordas lisas)."""
        c, s, ct, st = self._axes()
        k = self.scale * aa
        v, wall = self._tri
        x, y, z = v[..., 0], v[..., 1], v[..., 2]
        depth = x * s + y * c
        P = np.empty(v.shape[:2] + (2,))
        P[..., 0] = self.ox * aa + (x * c - y * s) * k
        P[..., 1] = self.oy * aa - (depth * ct + z * st) * k
        W, H = w * aa, h * aa
        vis = (P[..., 0].max(1) >= 0) & (P[..., 0].min(1) <= W) & (P[..., 1].max(1) >= 0) & (P[..., 1].min(1) <= H)
        cor = _colors()
        bg, piso, parede = _rgb(cor["bg"]), _rgb(cor["floor"]), _rgb(cor["wall"])
        im = Image.new("RGB", (W, H), bg)
        poly = ImageDraw.Draw(im).polygon
        for t in P[vis & ~wall].reshape(-1, 6).tolist():
            poly(t, fill=piso)   # o preenchimento já inclui a borda
        q = np.flatnonzero(vis & wall)
        if len(q):
            # luz: topo claro, lados mais escuros conforme a direção (gira junto com o mapa, ajuda a ler o relevo)
            a, b = v[q, 1] - v[q, 0], v[q, 2] - v[q, 0]
            n = np.cross(a, b)
            n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
            lado = np.abs(n[:, 0] * .8 + n[:, 1] * .6)
            luz = np.where(np.abs(n[:, 2]) > .5, 1.0, .5 + .3 * lado) if self.tilt > .5 else np.ones(len(q))
            tons = np.round(np.array(bg) + (np.array(parede) - bg) * luz[:, None]).astype(int).tolist()
            ordem = np.argsort(-(depth[q].mean(1) * st - z[q].mean(1) * ct)) if self.tilt > .5 else range(len(q))
            pts = P[q].reshape(-1, 6).tolist()
            for i in ordem:
                poly(pts[i], fill=tuple(tons[i]))
        return im if aa == 1 else im.reduce(aa)

    def _fine(self):
        self._fine_job = None
        self.redraw()

    def redraw(self, rapido=False):
        cv = self.cv
        if self._fit_pending:
            self.fit()
        cv.delete("fg")
        if self._fine_job is not None:
            self.after_cancel(self._fine_job)
            self._fine_job = None
        w, h = cv.winfo_width(), cv.winfo_height()
        c = _colors()
        if self._tri is not None and w > 1 and h > 1:
            vista = (w, h, self.scale, self.yaw, self.tilt, self.ox, self.oy, th.MODE)
            key = (vista, not rapido)
            if self._img_key is None or self._img_key[0] != vista or (not rapido and not self._img_key[1]):
                self._photo = ImageTk.PhotoImage(self._render(w, h, 1 if rapido else 2))
                self._img_key = key
                cv.delete("map")
                cv.create_image(0, 0, image=self._photo, anchor="nw", tags="map")
                cv.tag_lower("map")
            if rapido:
                self._fine_job = self.after(140, self._fine)
        else:
            cv.delete("map")
            self._img_key = None
            if self.map is None and (self.msg or not self.markers):
                cv.create_text(w / 2, 30, text=self.msg or "Sem minimapa.", fill=th.DIM, font=th.UI, tags="fg")
        r = th.px(9)
        pos = [self.to_screen(m["x"], m["y"]) for m in self.markers]
        ordem = sorted(range(len(pos)), key=lambda i: pos[i][1]) if self.tilt > 1 else range(len(pos))  # os da frente por cima
        for m, (x, y) in ((self.markers[i], pos[i]) for i in ordem):
            kind = m.get("kind", "enemy")
            col = m.get("color") or c.get(kind, c["enemy"])
            sel = m.get("key") in self.selected
            tag = ("fg", "mk", "k:" + str(m.get("key")))
            if kind == "start":
                cv.create_polygon(x, y - r, x + r, y + r * .8, x - r, y + r * .8, fill=col, outline=c["bg"], tags=tag)
            elif kind == "link":
                cv.create_rectangle(x - r, y - r, x + r, y + r, fill=col, outline=c["bg"], width=2, tags=tag)
            elif kind == "empty":
                cv.create_oval(x - r * .7, y - r * .7, x + r * .7, y + r * .7, outline=col, width=2, tags=tag)
            elif kind == "off":
                cv.create_oval(x - r, y - r, x + r, y + r, outline=col, width=2, dash=(3, 2), fill=c["bg"], tags=tag)
            else:
                cv.create_oval(x - r, y - r, x + r, y + r, fill=col, outline=c["bg"], width=2, tags=tag)
            if sel:
                cv.create_oval(x - r - 5, y - r - 5, x + r + 5, y + r + 5, outline=c["sel"], width=2, tags=tag)
            if m.get("text") and kind not in ("start",):
                cv.create_text(x, y, text=m["text"], fill=th.BG if kind not in ("empty", "off") else th.FG,
                               font=th.UI_XS, tags=tag)
            if m.get("label") and (self.show_labels or kind in ("boss", "neutral", "start", "npc", "link")):
                cv.create_text(x + r + 4, y, text=m["label"], anchor="w", fill=col if kind != "off" else th.DIM,
                               font=th.UI_XS, tags=tag)

        self._draw_controls()

    def _draw_controls(self):
        """Bússola e botões no canto de cima, à direita."""
        cv, w = self.cv, self.cv.winfo_width()
        if w < th.px(160) or (self.map is None and not self.markers):
            return
        R, B = th.px(20), th.px(13)
        cx, cy = w - R - th.px(12), R + th.px(12)
        fundo, borda = th.PANEL, th.LINE
        c, s, ct, _st = self._axes()

        def alvo(nome):
            return ("fg", "ctl", "c:" + nome)
        cv.create_oval(cx - R, cy - R, cx + R, cy + R, fill=fundo, outline=borda, tags=alvo("bussola"))
        for t in range(0, 360, 45):   # marcas da borda
            a = math.radians(t)
            dx, dy = math.sin(a) * c - math.cos(a) * s, math.sin(a) * s + math.cos(a) * c
            k0 = R * (.8 if t % 90 else .72)
            cv.create_line(cx + dx * k0, cy - dy * k0, cx + dx * R * .9, cy - dy * R * .9, fill=th.DIM, tags=alvo("bussola"))
        nx, ny = -s, c   # norte (+y do mundo) na tela
        L, q = R * .62, R * .2
        cv.create_polygon(cx + nx * L, cy - ny * L, cx + ny * q, cy + nx * q, cx - ny * q, cy - nx * q, fill=th.ERR_SOFT,
                          outline="", tags=alvo("bussola"))
        cv.create_polygon(cx - nx * L, cy + ny * L, cx + ny * q, cy + nx * q, cx - ny * q, cy - nx * q, fill=th.DIM,
                          outline="", tags=alvo("bussola"))
        y = cy + R + th.px(6) + B
        for nome, txt, x in (("esq", "↺", cx - B - 1), ("dir", "↻", cx + B + 1)):
            self._botao(alvo(nome), txt, x, y, B, fundo, borda)
        y += 2 * B + 2
        self._botao(alvo("3d"), "3D", cx - B - 1, y, B, th.SEL if self.tilt > 1 else fundo, borda)
        self._botao(alvo("tudo"), "⤢", cx + B + 1, y, B, fundo, borda)
        if not self._girou and self.cv.winfo_height() > th.px(140):
            cv.create_text(th.px(8), self.cv.winfo_height() - th.px(6), anchor="sw", fill=th.DIM, font=th.UI_XS,
                           text="Botão direito arrastando = girar e inclinar", tags="fg")

    def _botao(self, tag, txt, x, y, b, fundo, borda):
        self.cv.create_rectangle(x - b, y - b, x + b, y + b, fill=fundo, outline=borda, tags=tag)
        self.cv.create_text(x, y, text=txt, fill=th.FG, font=th.UI_XS if len(txt) > 1 else th.UI, tags=tag)

    TIPS = {"bussola": "Arraste para girar. Clique: norte para cima (N)", "esq": "Girar para a esquerda (Q)",
            "dir": "Girar para a direita (E)", "3d": "Visto de cima / inclinado (V)", "tudo": "Mostrar o mapa todo (F)"}

    def _ctl_at(self, ev):
        for item in reversed(self.cv.find_overlapping(ev.x, ev.y, ev.x, ev.y)):
            for t in self.cv.gettags(item):
                if t.startswith("c:"):
                    return t[2:]
        return None

    # ---- mouse ------------------------------------------------------------------------------------
    def _marker_at(self, ev):
        for item in reversed(self.cv.find_overlapping(ev.x - 2, ev.y - 2, ev.x + 2, ev.y + 2)):
            for t in self.cv.gettags(item):
                if t.startswith("k:"):
                    return next((m for m in self.markers if "k:" + str(m.get("key")) == t), None)
        return None

    def _hover(self, ev):
        if self._drag:
            return
        ctl = self._ctl_at(ev)
        m = None if ctl else self._marker_at(ev)
        key = "c:" + ctl if ctl else m.get("key") if m else None
        if key == self._tip:
            return
        self._tip = key
        th.hide_tip()
        self.cv.configure(cursor="hand2" if ctl else "fleur")
        if ctl:
            th.show_tip(self.cv, self.TIPS[ctl], ev.x_root, ev.y_root)
        elif m and (m.get("tip") or m.get("label")):
            th.show_tip(self.cv, m.get("tip") or m.get("label"), ev.x_root, ev.y_root)

    def _wheel(self, ev):
        f = 1.2 if ev.delta > 0 else 1 / 1.2
        self.ox = ev.x - (ev.x - self.ox) * f
        self.oy = ev.y - (ev.y - self.oy) * f
        self.scale *= f
        self._mexeu = True
        self._soon()

    # girar: o ponto do chão no meio da tela fica parado
    def _orbit_press(self, ev):
        self._orbit = [ev.x, ev.y, self.yaw, self.tilt, False]
        self.cv.focus_set()
        th.hide_tip()

    def _orbit_move(self, ev):
        o = self._orbit
        if not o:
            return
        dx, dy = ev.x - o[0], ev.y - o[1]
        if not o[4]:
            if abs(dx) + abs(dy) <= 4:
                return
            o[4] = self._girou = True
            self.cv.configure(cursor="exchange")
        yaw, tilt = o[2] + dx * .4, o[3] - dy * .3
        if (ev.state or 0) & 0x1:   # Shift: de 15 em 15 graus
            yaw, tilt = round(yaw / 15) * 15, round(tilt / 15) * 15
        elif abs(tilt) < 3:
            tilt = 0   # perto de "visto de cima" encaixa
        self.set_view(yaw, tilt)

    def _orbit_release(self, ev):
        o, self._orbit = self._orbit, None
        self.cv.configure(cursor="fleur")
        if o and not o[4]:
            self._menu(ev)

    def _mid_press(self, ev):
        if (ev.state or 0) & 0x20000:   # Alt + meio = girar, como no 3ds Max
            return self._orbit_press(ev)
        self._pan = (ev.x, ev.y, self.ox, self.oy)

    def _mid_move(self, ev):
        if self._orbit:
            return self._orbit_move(ev)
        if self._pan:
            x, y, ox, oy = self._pan
            self._pan_to(ox + ev.x - x, oy + ev.y - y)

    def _mid_release(self, ev):
        self._orbit = self._pan = None
        self.cv.configure(cursor="fleur")

    def _pan_to(self, ox, oy):
        self.ox, self.oy = ox, oy
        self._mexeu = True
        self._soon()

    def _compass_move(self, ev):
        d = self._drag
        w, R = self.cv.winfo_width(), th.px(20)
        cx, cy = w - R - th.px(12), R + th.px(12)
        a0, a1 = (math.degrees(math.atan2(px - cx, cy - py)) for px, py in ((d[1], d[2]), (ev.x, ev.y)))
        if not d[4] and abs(ev.x - d[1]) + abs(ev.y - d[2]) <= 3:
            return
        self._drag = (*d[:4], True)
        self._girou = True
        yaw = d[3] - (a1 - a0)
        self.set_view(round(yaw / 15) * 15 if (ev.state or 0) & 0x1 else yaw, self.tilt)

    def _press(self, ev):
        self.cv.focus_set()
        ctl = self._ctl_at(ev)
        if ctl:
            self._drag = ("ctl:" + ctl, ev.x, ev.y, self.yaw, False)
            return
        m = self._marker_at(ev) if self.on_drop else None
        self._drag = (ev.x, ev.y, self.ox, self.oy, False, m if m and m.get("drag") else None)

    def _move(self, ev):
        if not self._drag:
            return
        if isinstance(self._drag[0], str):
            return self._compass_move(ev) if self._drag[0] == "ctl:bussola" else None
        x, y, ox, oy, _, m = self._drag
        if abs(ev.x - x) + abs(ev.y - y) > 3:
            self._drag = (x, y, ox, oy, True, m)
            if m is not None:  # arrastando um ponto: mostra onde vai cair
                self.cv.delete("ghost")
                r = th.px(10)
                self.cv.create_oval(ev.x - r, ev.y - r, ev.x + r, ev.y + r, outline=_colors()["sel"], width=2,
                                    dash=(3, 2), tags="ghost")
                self.cv.create_line(x, y, ev.x, ev.y, fill=_colors()["sel"], dash=(2, 3), tags="ghost")
                self.cv.configure(cursor="crosshair")
                return
            self._pan_to(ox + ev.x - x, oy + ev.y - y)

    def _release(self, ev):
        d = self._drag
        self._drag = None
        self.cv.configure(cursor="fleur")
        if d and isinstance(d[0], str):
            if not d[4] and self._ctl_at(ev) == d[0][4:]:
                self._girou = self._girou or d[0] != "ctl:tudo"
                {"bussola": self.north, "esq": lambda: self.turn(45), "dir": lambda: self.turn(-45),
                 "3d": self.toggle_tilt, "tudo": self.reset_view}[d[0][4:]]()
            return
        if d and d[4]:
            if d[5] is not None:
                self.cv.delete("ghost")
                wx, wy = self.to_world(ev.x, ev.y)
                self.on_drop(d[5], wx, wy)
            return
        m = self._marker_at(ev)
        if self.on_click:
            self.on_click(m, ev)

    def _double(self, ev):
        if self._ctl_at(ev):   # dois cliques rápidos num botão são dois cliques
            return self._press(ev)
        m = self._marker_at(ev)
        if m is None:
            self.fit()
            self.redraw()
        elif self.on_double:
            self.on_double(m)

    def _menu(self, ev):
        m = self._marker_at(ev)
        if self.on_menu:
            self.on_menu(m, ev)
