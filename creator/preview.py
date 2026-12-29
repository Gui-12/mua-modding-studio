"""Prévia 3D de um poder dentro do criador: o personagem de origem executa o golpe (animação, efeitos e chains),
usando as peças do testador de golpes da galeria (ModelView + MoveScene), sem abrir outra janela.

A galeria (numpy, GPU...) só é importada na primeira prévia; o personagem carregado fica guardado para trocar de
poder sem reler skin e animações."""
from __future__ import annotations

import os
import tkinter as tk

import theme as th


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "faint": th.FAINT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


def _sane(pts, rest) -> bool:
    """Pose válida: números finitos, do tamanho do corpo e perto de onde o corpo está (as skins do jogo original
    'explodem': todos os vértices vão para ~-4e8, com o tamanho quase igual)."""
    import numpy as np
    if not np.isfinite(pts).all():
        return False
    reach = float(np.abs(rest).max()) + float(np.ptp(rest, axis=0).max() or 1.0)
    return float(np.abs(pts).max()) < reach * 10 and float(np.ptp(pts, axis=0).max()) < reach * 10


def _cfg_file() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")


def _load_enabled() -> bool:
    try:
        import json
        with open(_cfg_file(), encoding="utf-8") as f:
            return bool(json.load(f).get("preview_on", True))
    except Exception:  # noqa: BLE001
        return True


def _save_enabled(on: bool):
    try:
        import json
        d = {}
        if os.path.isfile(_cfg_file()):
            with open(_cfg_file(), encoding="utf-8") as f:
                d = json.load(f)
        d["preview_on"] = bool(on)
        with open(_cfg_file(), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    except Exception:  # noqa: BLE001
        pass


class PowerPreview(tk.Frame):
    """show(personagem, golpe, título): mostra o personagem executando o golpe, em loop.
    Desenha pela CPU (duas vistas com GPU na mesma janela derrubam o processo) e só uma prévia toca por vez."""

    _all: list = []
    enabled = True   # 'Desligar prévia' vale para todas as prévias do criador (e fica salvo)

    def __init__(self, parent, host, height=360):
        super().__init__(parent, bg=th.PANEL)
        self.host = host
        self._h = height
        trow = tk.Frame(self, bg=th.PANEL)   # título + ligar/desligar
        trow.pack(fill="x", padx=8, pady=(6, 2))
        self.on_btn = th.Button(trow, text="Desligar prévia", command=self.toggle_enabled)
        self.on_btn.pack(side="right")
        th.tooltip(self.on_btn, "Desliga a prévia 3D (não carrega nada, fica mais leve). Clique de novo para religar.")
        self.title = _lbl(trow, "Prévia do poder", "strong", th.UI_B)
        self.title.pack(side="left", fill="x", expand=True)
        top = tk.Frame(self, bg=th.PANEL)    # controles numa linha própria: o título longo não os empurra para fora
        top.pack(fill="x", padx=8, pady=(0, 2))
        self.full_btn = th.Button(top, text="Testador", command=self.open_tester)
        self.full_btn.pack(side="right")
        # tocar uma vez e parar (Repetir liga o loop); arraste na prévia para girar, roda do mouse para zoom
        self.repeat = tk.BooleanVar(value=False)
        self.play_btn = th.Button(top, text="Pausar", command=self.toggle)
        self.play_btn.pack(side="left")
        self.restart_btn = th.Button(top, text="Reiniciar", command=self.restart)
        self.restart_btn.pack(side="left", padx=(4, 0))
        th.tooltip(self.restart_btn, "Volta o golpe para o começo e toca de novo")
        th.Check(top, text="Repetir", variable=self.repeat).pack(side="left", padx=(6, 0))

        th.tooltip(self.play_btn, "Tocar / pausar o golpe (arraste na prévia para girar, roda do mouse para zoom, botão do meio para mover)")
        th.tooltip(self.full_btn, "Abre o Testar golpe completo (linha do tempo, sons, edição dos eventos)")
        self.msg = _lbl(self, "Escolha um poder para ver o personagem executando o golpe.", "dim", th.UI_S,
                        wraplength=th.px(420))
        self.msg.pack(fill="x", padx=8)
        self.bind("<Configure>", lambda e: e.widget is self and self.msg.configure(wraplength=max(200, e.width - 24)), add="+")
        self.holder = tk.Frame(self, bg=th.BG, height=th.px(height))
        self.holder.pack(fill="both", expand=True, padx=6, pady=6)
        self.view = None
        self._mods = None
        self._cache: dict = {}   # (pasta, nome) -> (modelo, animações, lib)
        self._job = None
        self._want = None
        self.cur = None          # (personagem, golpe)
        self._standin = None     # (rótulo, bytes da skin) de um corpo do jogo que anima bem (cacheado)
        self.prefer = None       # personagem preferido como corpo (o base do Assistente), se ele animar bem
        PowerPreview._all.append(self)
        if not getattr(PowerPreview, "_loaded", False):
            PowerPreview.enabled, PowerPreview._loaded = _load_enabled(), True
        self._apply_enabled()
        self.bind("<Destroy>", lambda e: e.widget is self and self in PowerPreview._all and PowerPreview._all.remove(self),
                  add="+")

    # ---- carregamento preguiçoso ------------------------------------------------------
    def _ensure(self) -> bool:
        if self.view is not None:
            return True
        try:
            from galeria import core, igb, moves, scene
            from galeria.ui import ModelView
        except Exception as e:  # noqa: BLE001
            self.msg.configure(text=f"Prévia indisponível (módulo galeria): {e}", fg=th.WARN_SOFT)
            return False
        self._mods = (core, igb, moves, scene)
        v = ModelView(self.holder, allow_gpu=False)
        v.stage = True
        v.default_pitch, v.default_zoom, v.default_yaw = -12.0, 1.4, 40.0
        v.loop = self.repeat          # 'Repetir' desligado: o golpe toca uma vez e para
        v.on_state = self._state
        v.external_transport = True   # modo compacto: sem as barras do visualizador, a vista 3D ocupa tudo
        for bar in (v.bar_scroll, v.parts_scroll, v.anim_box, v.info):
            bar.pack_forget()
        v.pack(fill="both", expand=True)
        self.view = v
        return True

    def show(self, char, move: str, title: str = "", body=None):
        """Agenda a prévia (o último pedido vence: clicar rápido em vários poderes não empilha cargas).
        body = (arquivo .igb da skin, rótulo): o golpe aparece nesse corpo (a skin escolhida do personagem que está
        sendo montado). Se ele não animar, usa a skin do dono do poder e, por último, um corpo do jogo que anime."""
        self._want = (char, move, title)
        self._want_body = body if body and body[0] and os.path.isfile(body[0]) else None
        for other in PowerPreview._all:   # só uma toca por vez
            if other is not self:
                other.stop()
        if self._job:
            self.after_cancel(self._job)
        self.title.configure(text=title or move or "Prévia do poder")
        if not PowerPreview.enabled:
            self._apply_enabled()
            return
        self.msg.configure(text="Carregando a prévia...", fg=th.DIM)
        self._job = self.after(120, self._run)

    def _run(self):
        self._job = None
        if not self._want or not self._ensure():
            return
        char, move, title = self._want
        core, igb, moves, scene = self._mods
        v = self.view
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            body = getattr(self, "_want_body", None)
            key = (char.proj.root, char.name.lower(), os.path.normcase(body[0]) if body else "")
            if key not in self._cache or self.cur is None or self.cur[0] is not char:
                book = core.book_for(char)
                st = core.hero(book.root(), char.name) or char.stats
                cs = core.costumes(st)
                sets, labels = core.anim_sets(book, char.name), core.anim_labels(book, char.name)
                self._body, self._body_own = "", False
                ok = False
                if body:   # 1) a skin escolhida do personagem que está sendo montado
                    bdata = core.read(body[0])
                    try:
                        v.set_model(igb.load_model(bdata))
                        v.set_animations(bdata, sets, labels)
                        ok = self._posable(v)
                    except Exception:  # noqa: BLE001
                        ok = False
                    if ok:
                        self._body, self._body_own = body[1], True
                if not ok:   # 2) a skin do dono do poder
                    data = core.read(core.skin_path(char.proj, cs[0][1])) if cs else None
                    if data is None:
                        v.set_model(None, "Skin não encontrada para este personagem.")
                        self.msg.configure(text=f"{char.display}: sem skin para mostrar.", fg=th.WARN_SOFT)
                        return
                    v.set_model(igb.load_model(data))
                    v.set_animations(data, sets, labels)
                if not ok and not self._posable(v):
                    # skins do jogo original não posam no visualizador (os vértices "explodem"): o golpe é mostrado num
                    # corpo do seu jogo que anima bem - é o que acontece no jogo quando o poder vai para o seu personagem
                    sb = self._find_standin(sets)
                    if sb is not None:
                        self._body, sdata = sb
                        v.set_model(igb.load_model(sdata))
                        v.set_animations(sdata, sets, labels)
                durs = {n: a.duration for n, a in v.anims.items()}
                lib = moves.MoveLib.load(char.proj, char, durs)
                self._cache = {key: lib}   # um personagem por vez: o ModelView guarda só um modelo
            lib = self._cache[key]
            sc = scene.MoveScene(char.proj, char, v.model, v.skel, v.anims, lib=lib)
            steps = sc.run(move, 1.5)
            self.cur = (char, move)
            if not steps:
                self.msg.configure(text=f"'{move}' não existe no powerstyle de {char.display}.", fg=th.WARN_SOFT)
                return
            v.set_scene(sc, " -> ".join(s.name for s in steps))
            v.toggle_play()
            warn = []
            if sc.missing_fx:
                warn.append(f"{len(sc.missing_fx)} efeito(s) não encontrados")
            if any(s.anim not in v.anims for s in steps):
                warn.append("algum golpe usa animação que não está nos sets (fica parado)")
            if getattr(self, "_body", "") and not getattr(self, "_body_own", False):
                warn.insert(0, f"mostrado no corpo de {self._body}: a skin escolhida não anima na prévia")
            where = f"no corpo de {self._body}  ·  " if getattr(self, "_body_own", False) else ""
            self.msg.configure(text=f"{where}golpe de {char.display}: {' -> '.join(s.name for s in steps)}"
                                    + (f"   ({'; '.join(warn)})" if warn else ""), fg=th.WARN_SOFT if warn else th.DIM)
        except Exception as e:  # noqa: BLE001
            self.msg.configure(text=f"Não consegui montar a prévia: {e}", fg=th.WARN_SOFT)
        finally:
            self.configure(cursor="")

    def _posable(self, v) -> bool:
        """A skin anima direito? (pose de uma animação qualquer fica do tamanho do corpo, sem 'explodir')."""
        try:
            import numpy as np
            from galeria import anim
            if v.model is None or v.skel is None or not v.anims:
                return True
            a = next((x for n, x in v.anims.items() if n.startswith("power")), None) or next(iter(v.anims.values()))
            posed = anim.posed_model(v.model, v.skel, anim.pose(v.skel, a, min(0.2, a.duration / 2), lock_root=True))
            pts = np.concatenate([m.pos for m in posed.meshes if len(m.pos)])
            rest = np.concatenate([m.pos for m in v.model.meshes if len(m.pos)])
            return _sane(pts, rest)
        except Exception:  # noqa: BLE001
            return True

    def _find_standin(self, sets):
        """Um corpo do jogo principal que anima com estas animações (o primeiro que der certo fica guardado)."""
        if self._standin is not None and self._standin[2] is self.prefer:
            return self._standin[:2]
        core, igb, _, _ = self._mods
        from galeria import anim
        import numpy as np
        try:
            test = None
            for sp in sets:
                try:
                    an = anim.load_animations(core.read(sp))
                except Exception:
                    continue
                test = next((x for n, x in an.items() if n.startswith("power")), None) or next(iter(an.values()), None)
                if test is not None:
                    break
            for c in ([self.prefer] if self.prefer is not None else []) + list(getattr(self.host.proj, "characters", []))[:60]:
                if not c.skins:
                    continue
                data = core.read(core.skin_path(c.proj, c.skins[0][0]))
                if data is None:
                    continue
                try:
                    m = igb.load_model(data)
                    if not anim.animatable(m):
                        continue
                    sk = anim.Skeleton.from_reader(igb.Reader(data))
                    if test is not None:
                        posed = anim.posed_model(m, sk, anim.pose(sk, test, min(0.2, test.duration / 2), lock_root=True))
                        pts = np.concatenate([x.pos for x in posed.meshes if len(x.pos)])
                        rest = np.concatenate([x.pos for x in m.meshes if len(x.pos)])
                        if not _sane(pts, rest):
                            continue
                except Exception:  # noqa: BLE001
                    continue
                self._standin = (c.display, data, self.prefer)
                return self._standin[:2]
        except Exception:  # noqa: BLE001
            pass
        return None

    def stop(self):
        if self.view is not None:
            self.view.stop()

    def toggle(self):
        if self.view is not None and self.view.scene is not None:
            self.view.toggle_play()   # no fim do golpe, tocar começa de novo do início

    def restart(self):
        v = self.view
        if v is None or v.scene is None or not PowerPreview.enabled:
            return
        v.stop()
        v.t = 0.0
        v.toggle_play()

    def toggle_enabled(self):
        PowerPreview.enabled = not PowerPreview.enabled
        _save_enabled(PowerPreview.enabled)
        for p in list(PowerPreview._all):
            p._apply_enabled()
        if PowerPreview.enabled and self._want:
            self.cur = None
            self._job = self.after(50, self._run)

    def _apply_enabled(self):
        on = PowerPreview.enabled
        try:
            self.on_btn.configure(text="Desligar prévia" if on else "Ligar prévia")
            for b in (self.play_btn, self.restart_btn):
                b.configure(state="normal" if on else "disabled")
            if on:
                if not self.holder.winfo_ismapped():
                    self.holder.pack(fill="both", expand=True, padx=6, pady=6)
            else:
                if self._job:
                    self.after_cancel(self._job)
                    self._job = None
                self.stop()
                self.holder.pack_forget()
                self.msg.configure(text="Prévia desligada. Clique em 'Ligar prévia' para ver o golpe.", fg=th.DIM)
        except tk.TclError:
            pass

    def _state(self, playing):
        try:
            self.play_btn.configure(text="Pausar" if playing else "Tocar")
        except tk.TclError:
            pass

    def open_tester(self):
        if not self.cur:
            return
        try:
            mine = {os.path.normcase(p.root) for p in self.host.all_projects()}
        except Exception:  # noqa: BLE001
            mine = {os.path.normcase(self.host.proj.root)}
        if os.path.normcase(self.cur[0].proj.root) not in mine:
            self.msg.configure(text=f"O testador completo só abre personagens do seu jogo e das abas do MUA Studio; "
                                    f"{self.cur[0].display} é do jogo base. Copie o poder para um personagem seu e teste nele.",
                               fg=th.WARN_SOFT)
            return
        try:
            from galeria import test_move
            test_move(self.host, self.cur[0], self.cur[1])
        except Exception as e:  # noqa: BLE001
            self.msg.configure(text=f"Não consegui abrir o testador: {e}", fg=th.WARN_SOFT)
