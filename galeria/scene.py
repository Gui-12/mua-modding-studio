"""Cena do ambiente de teste: executa um golpe (moves.py) sobre a skin animada (anim.py) com efeitos (fx.py).

  MoveScene(proj, personagem, modelo, esqueleto, animações)
  .run(move, segurar=s)      monta a sequência (golpe -> chains) e prepara efeitos, raios, projéteis e sons
  .anim_at(t)                (animação, tempo dentro dela) para o ModelView
  .overlay(img, zbuf, cam, t) desenha os efeitos por cima do quadro
  .sounds                    [(tempo, nome do som)] para tocar
"""
from __future__ import annotations

import os
import random
import tempfile

import numpy as np

import zsnd

from . import anim, fx, moves

def _bolt_name(model: str) -> str:
    m = (model or "").strip().replace("\\", "/").lower()
    return m[:-4] if m.endswith(".igb") else m


def _bolt_adjustments(char_name: str) -> dict:
    """Ajustes de arma salvos no Mannequin (bolton_ajustes.json): {(modelo, osso): [x, y, z, gx, gy, gz, tamanho]}.
    O jogo põe a arma certa sem isso; a prévia precisa deles para ficar igual."""
    import json
    import os
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bolton_ajustes.json")
    try:
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    pre = (char_name or "").lower() + "|"
    for k, v in d.items():
        if k.lower().startswith(pre) and isinstance(v, list) and len(v) == 7:
            parts = k.split("|")
            if len(parts) == 3:
                out[(_bolt_name(parts[1]), parts[2].lower())] = v
    return out


FORWARD = np.array([1.0, 0.0, 0.0])  # frente do ator no espaço das animações (+X, igual ao mannequin)
DMG_COLORS = {"dmg_fire": (1.0, 0.45, 0.1), "dmg_cold": (0.5, 0.8, 1.0), "dmg_energy": (0.4, 0.8, 1.0),
              "dmg_electric": (0.7, 0.7, 1.0), "dmg_mental": (0.9, 0.4, 1.0), "dmg_poison": (0.5, 1.0, 0.3),
              "dmg_physical": (1.0, 0.85, 0.5), "dmg_radiation": (0.6, 1.0, 0.2)}


class MoveScene:
    def __init__(self, proj, character, model, skel, anims: dict, lib=None):
        self.proj, self.char, self.model, self.skel, self.anims = proj, character, model, skel, anims
        durs = {n: a.duration for n, a in anims.items()}
        self.lib = lib or moves.MoveLib.load(proj, character, durs)  # lib editável vem do Move tester
        self.src: dict[int, moves.Event] = {}  # id(instância/raio/projétil/dano/som) -> evento que o criou
        self.steps: list[moves.Step] = []
        self.events: list[moves.Event] = []
        self.instances: list[fx.Instance] = []
        self.beams = []        # (inst, osso, t0, t1, alcance, inst de impacto)
        self.projectiles = []  # (inst ou None, osso, t0, velocidade, alcance, cor)
        self.hits = []         # (t0, alcance, arco, cor, rótulo)
        self.sounds = []       # (t, nome)
        self.duration = 0.0
        self.missing_fx: set[str] = set()
        self.lock_root = True    # igual à vista ("Parado no lugar")
        self.mode = "cpu"        # "cpu" ou "gpu": escolhe a qualidade dos efeitos (Ajustes > Prévia 3D)
        self.fixed_boltons = []  # [(modelo, osso)] fixos do herostat (aparecem sempre)
        self.bolton_spans = []   # [(t0, t1, modelo, osso)] boltons que os golpes põem e tiram
        self._memo = None
        self._poses: dict = {}   # tempo (1/60 s) -> matrizes de mundo dos ossos
        self.bolt_adj = _bolt_adjustments(getattr(character, "name", ""))

    # ---- montar --------------------------------------------------------------
    def run(self, move: str, hold: float = 0.0):
        self.steps = self.lib.sequence(move, hold)
        self.events = [e for s in self.steps for e in s.events]
        self.duration = sum(s.duration for s in self.steps)
        self.instances, self.beams, self.projectiles, self.hits, self.sounds = [], [], [], [], []
        self.bolton_spans, self._memo = [], None
        self.src = {}
        open_slots: dict = {}
        self.missing_fx = set()
        self._proj_start = {}
        self._poses = {}
        seed = 1
        for e in self.events:
            n_inst, n_proj, n_hit, n_snd = len(self.instances), len(self.projectiles), len(self.hits), len(self.sounds)
            n_beam = len(self.beams)
            a = e.attrs
            end = e.step.start + e.step.duration
            life = moves._num(a.get("life"), 0.0)
            if e.kind in ("efeito", "efeito+som", "rastro") and a.get("effect"):
                d = fx.load_effect(self.proj, a["effect"])
                if d is None:
                    self.missing_fx.add(a["effect"])
                self.instances.append(fx.Instance(d, e.t, max(end, e.t + life), a.get("bolt", ""), seed, label=a["effect"],
                                                  fxlevel=int(moves._num(a.get("fxlevel"), 0) or 0)))
            if e.kind == "raio":
                d = fx.load_effect(self.proj, a.get("beameffect", ""))
                if d is None and a.get("beameffect"):
                    self.missing_fx.add(a["beameffect"])
                inst = fx.Instance(d, e.t, max(end, e.t + 0.4), "", seed, label=a.get("beameffect", ""))
                hit = None
                if a.get("hiteffect"):
                    hd = fx.load_effect(self.proj, a["hiteffect"])
                    hit = fx.Instance(hd, e.t, max(end, e.t + 0.4), "", seed + 1, label=a["hiteffect"])
                    self.instances.append(hit)
                self.instances.append(inst)
                self.beams.append((inst, a.get("beambolt") or a.get("bolt") or "Bip01 Head", e.t, max(end, e.t + 0.4),
                                   moves._num(a.get("maxrange"), 600) or 600, hit, a.get("damagetype", "")))
            elif e.kind == "projétil":
                ent = self._entity(a.get("ent") or a.get("projectile") or a.get("entity") or "")
                ea = {k.lower(): v for k, v in ent.attrs} if ent is not None else {}
                eff = ea.get("loopfx") or ea.get("effect") or ea.get("spawneffect") or self._entity_effect(ent)
                spd = moves._num(a.get("speed"), 0) or moves._num(ea.get("speed"), 0) or 500.0
                rng = moves._num(a.get("maxrange"), 0) or spd * min(moves._num(ea.get("lifetime"), 1.5) or 1.5, 3.0)
                fly = rng / max(spd, 1.0)
                n = max(1, min(int(moves._num(a.get("count"), 1) or 1), 12))
                model = fx.load_model(self.proj, ea.get("model", "")) if ea.get("model") else None
                scale = (moves._num(ea.get("scale"), 1.0) or 1.0) * (moves._num(a.get("scale"), 1.0) or 1.0)
                spread = 14.0 if n > 1 else 0.0
                for k in range(n):
                    d = fx.load_effect(self.proj, eff) if eff else None
                    if eff and d is None:
                        self.missing_fx.add(eff)
                    inst = fx.Instance(d, e.t, e.t + fly, "", seed * 31 + k, label=eff or "projétil") if d else None
                    if inst:
                        self.instances.append(inst)
                    death = None
                    if ea.get("deatheffect"):
                        dd = fx.load_effect(self.proj, ea["deatheffect"])
                        if dd is not None:
                            death = fx.Instance(dd, e.t + fly, e.t + fly + 0.05, "", seed * 37 + k, label=ea["deatheffect"])
                            self.instances.append(death)
                    self.projectiles.append(dict(
                        inst=inst, death=death, bone=a.get("bolt") or "Bip01 R Hand", t0=e.t, spd=spd, rng=rng,
                        col=DMG_COLORS.get(a.get("damagetype", ""), (1, 1, 0.6)), yaw=(k - (n - 1) / 2) * spread,
                        model=model, scale=scale, name=(ent.get("name") if ent is not None else "") or "projétil",
                        key=(seed, k)))
                self.duration = max(self.duration, e.t + fly + 0.6)  # deixa ver o projétil chegar
            elif e.kind == "dano" and (a.get("maxrange") or a.get("radius")):
                self.hits.append((e.t, moves._num(a.get("maxrange"), 0) or moves._num(a.get("radius"), 50),
                                  moves._num(a.get("arc"), 60), DMG_COLORS.get(a.get("damagetype", ""), (1, 0.85, 0.5)), a))
            if e.kind == "acessório":  # bolton: põe (model) e tira (removebolton) num encaixe
                slot = (a.get("boltslot") or a.get("bolt") or "").lower()
                if slot in open_slots:
                    t0, mdl, bone = open_slots.pop(slot)
                    self.bolton_spans.append((t0, e.t, mdl, bone))
                if a.get("model") and str(a.get("removebolton", "")).lower() != "true" and a.get("bolt"):
                    mdl = fx.load_model(self.proj, a["model"])
                    if mdl is not None:
                        mdl.bolt_src = a["model"]
                        open_slots[slot] = (e.t, mdl, a["bolt"])
                    else:
                        self.missing_fx.add(a["model"])
            if a.get("sound") and e.kind in ("som", "efeito+som", "raio", "dano", "outro", "projétil", "efeito"):
                self.sounds.append((e.t, a["sound"]))
            for lst, n0 in ((self.instances, n_inst), (self.projectiles, n_proj), (self.hits, n_hit), (self.sounds, n_snd),
                            (self.beams, n_beam)):
                for obj in lst[n0:]:
                    self.src[id(obj)] = e
            seed += 1
        for slot, (t0, mdl, bone) in open_slots.items():  # ficou na mão até o fim
            self.bolton_spans.append((t0, self.duration + 1.0, mdl, bone))
        self.sounds.sort()
        return self.steps

    def _entity(self, ent: str):
        """Nó da entidade (projétil) pelo nome: primeiro nos arquivos do personagem, depois em todo data/entities."""
        if not ent:
            return None
        paths = list(getattr(self.char, "entity_paths", []) or [])
        cache = _ENTITY_INDEX.get(self.proj.root)
        for p in paths:
            try:
                root = self.proj.load(p)
            except Exception:
                continue
            for n in root.children:
                if (n.get("name") or "").lower() == ent.lower():
                    return n
        if cache is None:
            cache = {}
            folder = os.path.join(self.proj.root, "data", "entities")
            for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
                if f.lower().endswith((".xmlb", ".engb")):
                    try:
                        root = self.proj.load(os.path.join(folder, f))
                    except Exception:
                        continue
                    for n in root.children:
                        cache.setdefault((n.get("name") or "").lower(), n)
            _ENTITY_INDEX[self.proj.root] = cache
        return cache.get(ent.lower())

    @staticmethod
    def _entity_effect(node) -> str:
        """Primeiro efeito citado dentro da entidade (filhos incluídos)."""
        if node is None:
            return ""
        for m in node.walk():
            for k, v in m.attrs:
                if k.lower() in ("effect", "loopfx", "spawneffect", "fx") and v:
                    return v
        return ""

    # ---- tocar ---------------------------------------------------------------
    def step_at(self, t: float):
        for s in self.steps:
            if t < s.start + s.duration:
                return s
        return self.steps[-1] if self.steps else None

    def anim_at(self, t: float):
        s = self.step_at(t)
        if s is None:
            return None, 0.0
        a = self.anims.get(s.anim)
        lt = max(0.0, t - s.start) * s.speed
        if a is not None:
            lt = min(lt, a.duration)  # depois do último golpe (projétil voando): fica no último quadro
        return a, lt

    def _world(self, bone):
        if self.skel is None:
            return None
        return anim.bone_world(self.skel, bone)

    def forward(self) -> np.ndarray:
        """Rumo do ator. As animações do jogo são feitas com o personagem olhando para +X (é o rumo do ator, que
        não gira durante o golpe, mesmo quando a postura de luta deixa o corpo de lado). A pose de repouso da skin
        NÃO serve: umas olham para +X, outras para -Y, e aí raios e projéteis saíam 90° para o lado."""
        return FORWARD.copy()

    def _world_at(self, bone, t: float):
        """Matriz de mundo do osso no tempo t (para partículas que nasceram antes e para rastros)."""
        sk = self.skel
        if sk is None or not bone:
            return None
        key = (int(round(max(t, 0.0) * 60)), self.lock_root)
        world = self._poses.get(key)
        if world is None:
            keep = getattr(sk, "last_world", None)
            an, lt = self.anim_at(key[0] / 60.0)
            try:
                anim.pose(sk, an, lt, lock_root=self.lock_root)
                world = sk.last_world
            finally:
                sk.last_world = keep
            if len(self._poses) > 600:
                self._poses.clear()
            self._poses[key] = world
        keep = getattr(sk, "last_world", None)
        sk.last_world = world
        try:
            return anim.bone_world(sk, bone)
        finally:
            sk.last_world = keep

    def _bone_pos(self, bone):
        W = self._world(bone)
        if W is None:
            return np.array(self.model.center, np.float64) if self.model is not None else np.zeros(3)
        return W[3, :3].copy()

    def overlay(self, img, zbuf, cam, t: float, show_hits: bool = True):
        """Chame depois de anim.pose() deste quadro (os ossos já estão no lugar)."""
        parts, shake, flash = self.collect(t, show_hits)
        return fx.composite(img, zbuf, cam, parts, shake, flash)

    def attachments(self, t: float, show_fx: bool = True, show_hits: bool = True) -> list:
        """Malhas extras do quadro (no espaço do modelo): boltons, modelos dos projéteis e modelos sólidos dos efeitos.
        Chame depois de anim.pose() deste quadro."""
        out = []
        for mdl, bone in self.fixed_boltons:
            W = self._world(bone)
            if W is not None:
                out += fx.placed_meshes(mdl, self._bolt_W(mdl, bone, W), "bolton")
        for t0, t1, mdl, bone in self.bolton_spans:
            if t0 <= t < t1:
                W = self._world(bone)
                if W is not None:
                    out += fx.placed_meshes(mdl, self._bolt_W(mdl, bone, W), "bolton")
        if show_fx:
            self.collect(t, show_hits)
            out += self._memo[2]
        return out

    def _bolt_W(self, mdl, bone, W):
        """Matriz do osso com o ajuste salvo no Mannequin para esta arma (posição, giro e tamanho no osso)."""
        adj = self.bolt_adj.get((_bolt_name(getattr(mdl, "bolt_src", "")), (bone or "").lower()))
        if adj is None:
            return W
        from .mannequin import adjust_matrix
        return adjust_matrix(adj) @ W

    def collect(self, t: float, show_hits: bool = True):
        """Partículas, tremor e flash do tempo t (para a CPU compor ou a GPU desenhar)."""
        key = (t, show_hits, self.mode, tuple(sorted(fx.config(self.mode).items())))
        if self._memo is not None and self._memo[0] == key:
            return self._memo[1]
        res, meshes = self._collect(t, show_hits)
        self._memo = (key, res, meshes)
        return res

    def _collect(self, t: float, show_hits: bool):
        parts, shake, flash = [], 0.0, None
        meshes = []
        cfg = fx.config(self.mode)
        for (inst, bone, t0, t1, rng, hit, dtype) in self.beams:
            on = t0 <= t <= t1
            inst.hidden = not on  # fora do tempo do raio, nem o brilho nem o impacto aparecem (sem lugar certo)
            if hit is not None:
                hit.hidden = not on
            if on:
                A = self._bone_pos(bone)
                B = A + self.forward() * rng
                inst.path = (A, B)
                inst.offset = A  # o resto do efeito do raio (brilho da "boca") fica na origem do raio
                if hit is not None:
                    hit.offset = B
                col = DMG_COLORS.get(dtype, (1, 0.6, 0.3))
                if cfg["ribbons"]:  # o raio em si (sempre visível, mesmo se o efeito não tiver linhas): faixa contínua
                    line = [A + (B - A) * (j / 8) for j in range(9)]
                    parts.append(fx.ribbon(line, 12.0, np.array(col), 0.55, fx.texture(self.proj, ""), "additive"))
                else:
                    n = 90
                    for j in range(n + 1):
                        q = A + (B - A) * (j / n)
                        parts.append(fx.Particle(q, 10.0, np.array(col), 0.45, fx.texture(self.proj, ""), "additive"))
        for pj in self.projectiles:
            fly = t - pj["t0"]
            dur = pj["rng"] / max(pj["spd"], 1.0)
            if fly < 0:
                continue
            start = self._proj_start.get(pj["key"])
            if start is None:  # sai da mão na direção em que o personagem olha (vários = em leque)
                fw = self.forward()
                yaw = np.radians(pj["yaw"])
                c, s_ = np.cos(yaw), np.sin(yaw)
                fw = np.array([fw[0] * c - fw[1] * s_, fw[0] * s_ + fw[1] * c, 0.0])
                start = (self._bone_pos(pj["bone"]), fw)
                self._proj_start[pj["key"]] = start
            pos = start[0] + start[1] * pj["spd"] * min(fly, dur)
            if pj["death"] is not None:
                pj["death"].offset = start[0] + start[1] * pj["spd"] * dur
            if fly > dur:
                continue
            if pj["inst"] is not None:
                pj["inst"].offset = pos
                pj["inst"].bone = ""
            if pj["model"] is not None:  # o modelo da entidade (ex.: dragão), virado para onde voa
                d = start[1] / max(np.linalg.norm(start[1]), 1e-9)
                z = np.array([0.0, 0.0, 1.0])
                side = np.cross(d, z)
                ax, sg = _long_axis(pj["model"])  # o eixo comprido do modelo aponta para onde ele voa
                M = np.eye(4)
                if ax == 0:
                    M[0, :3], M[1, :3] = d * sg, -side * sg
                else:
                    M[1, :3], M[0, :3] = d * sg, side * sg
                M[:3, :3] *= pj["scale"]
                M[2, :3] = z * pj["scale"]
                M[3, :3] = pos
                meshes += fx.placed_meshes(pj["model"], M, "projétil")
            elif pj["inst"] is None:
                parts.append(fx.Particle(pos, 14.0, np.array(pj["col"]), 0.9, fx.texture(self.proj, ""), "additive"))
        for inst in self.instances:
            if inst.defn is None or t < inst.t0 or getattr(inst, "hidden", False):
                continue
            ps, sh, fl = fx.particles(self.proj, inst, t, self._world, self._world_at, cfg)
            for p in ps:
                if p.mesh is None:
                    parts.append(p)
                    continue
                mdl, M = p.mesh
                if p.a <= 0.02:
                    continue
                if p.blend in ("additive", "alphaadditive") and _is_glow(mdl):  # brilho: soma luz, não tapa
                    parts += fx.mesh_particles(mdl, M, p.rgb, p.a, p.blend)
                    continue
                meshes += fx.placed_meshes(mdl, M, "efeito")
            shake = max(shake, sh)
            if fl is not None:
                flash = fl
        if show_hits:
            root = self._bone_pos("Bip01")
            root[2] = 0.0
            fw = self.forward()
            base = np.arctan2(fw[1], fw[0])
            for (t0, rng, arc, col, a) in self.hits:
                u = (t - t0) / 0.3
                if 0 <= u <= 1:
                    arc = arc if arc > 0 else 360
                    n = max(int(arc / 8), 6)
                    for j in range(n + 1):
                        ang = np.radians(-arc / 2 + arc * j / n) + base  # centrado na frente do personagem
                        q = root + np.array([np.cos(ang) * rng, np.sin(ang) * rng, 2.0])
                        parts.append(fx.Particle(q, 10.0, np.array(col), 0.8 * (1 - u), fx.texture(self.proj, ""), "additive"))
        return (parts, shake, flash), meshes

    # ---- linha do tempo ----------------------------------------------------------
    def timeline_tracks(self):
        """Trilhas para a linha do tempo: [(nome, cor, [(t0, t1, rótulo, dica, dado, evento)])].
        O evento (trigger) vai junto para a linha do tempo poder arrastar a barra e mudar o 'time' dele."""
        end = max(self.duration, 0.01)
        ev = lambda o: self.src.get(id(o))  # noqa: E731
        golpes = [(s.start, s.start + s.duration, s.name, f"{s.name}\nanimação {s.anim} · {s.duration:.2f}s\n({s.why})", s)
                  for s in self.steps]
        dano = []
        for b in self.beams:
            (inst, bone, t0, t1, rng, hit, dtype) = b
            dano.append((t0, min(t1, end), "Raio", f"Raio de {bone}\nalcance {rng:g} {dtype}".strip(), None, ev(b)))
        for pj in self.projectiles:
            t0 = pj["t0"]
            dano.append((t0, min(t0 + pj["rng"] / max(pj["spd"], 1), end), pj["name"],
                         f"Projétil {pj['name']} de {pj['bone']}\nvelocidade {pj['spd']:g}, alcance {pj['rng']:g}"
                         + ("\nmodelo 3D" if pj["model"] is not None else ""), None, ev(pj)))
        armas = [(t0, min(t1, end), "Arma", f"Bolton (arma/acessório) em {bone}", None)
                 for t0, t1, mdl, bone in self.bolton_spans]
        armas += [(0.0, end, "Arma fixa", f"Bolton fixo do herostat em {bone}", None) for mdl, bone in self.fixed_boltons]
        for h in self.hits:
            (t0, rng, arc, col, a) = h
            dano.append((t0, min(t0 + 0.3, end), "Dano", f"Área de dano: alcance {rng:g}, arco {arc:g}°\n"
                         + moves.MoveLib.describe("dano", a), None, ev(h)))
        efeitos = []
        for inst in self.instances:
            if inst in [b[0] for b in self.beams]:
                continue
            ln = fx.effect_length(inst.defn) if inst.defn is not None else 0.3
            t1 = inst.t_end if (inst.defn is not None and inst.defn.looptime > 0.01) else inst.t0 + ln
            nm = (inst.label or "efeito").replace("\\", "/").split("/")[-1]
            tip = inst.label + ("" if inst.defn is not None else "\n(arquivo não encontrado)")
            if inst.bone:
                tip += f"\npreso em {inst.bone}"
            efeitos.append((inst.t0, min(max(t1, inst.t0 + 0.02), end), nm, tip, inst, ev(inst)))
        sons = [(sd[0], sd[0], sd[1].split("/")[-1], f"Som: {sd[1]}", sd[1], ev(sd)) for sd in self.sounds]
        outros = []
        shown = {id(r[5]) for rows in (dano, efeitos, sons) for r in rows if r[5] is not None}
        for e in self.events:
            # todo trigger tem uma barra para arrastar: o que não virou dano/efeito/som aparece aqui
            if e.kind in ("deslocamento", "câmera", "powerup", "acessório", "outro") or id(e) not in shown:
                outros.append((e.t, e.t, e.get("name") or e.kind, f"{e.kind}: {e.label or e.get('name')}", e, e))
        return [("Golpes", "step", golpes), ("Dano", "atk", dano), ("Efeitos", "fx", efeitos), ("Armas", "wpn", armas),
                ("Sons", "snd", sons), ("Outros", "mov", outros)]


_ENTITY_INDEX: dict = {}


def _long_axis(model):
    """(0 = X ou 1 = Y, sinal da frente): o eixo horizontal mais comprido do modelo. A cabeça fica perto da origem e o
    corpo/cauda se estende para trás (ex.: weapons/chi_dragon_green vai de -23 a +137 em Y: a frente é -Y)."""
    pts = np.concatenate([x.pos for x in model.meshes if len(x.pos)]) if model.meshes else np.zeros((1, 3))
    lo, hi = pts.min(0), pts.max(0)
    ax = 0 if (hi[0] - lo[0]) >= (hi[1] - lo[1]) else 1
    return ax, (-1.0 if abs(hi[ax]) >= abs(lo[ax]) else 1.0)


def _is_glow(model) -> bool:
    """Modelo de brilho? (textura escura/aditiva: a soma das cores é baixa onde não há brilho)."""
    for x in model.meshes:
        if x.tex is not None:
            t = x.tex
            return float((t[:, :, :3].max(2) < 40).mean()) > 0.25
    return False


# ------------------------------------------------------------------ sons
class Sounds:
    """Toca os sons do jogo (bancos .zsm/.zss) pelo nome usado nos triggers."""

    def __init__(self, roots):
        self.roots = [r for r in roots if r]
        self.banks = {}
        self.tmp = tempfile.mkdtemp(prefix="muastudio_som_")
        self.cache = {}

    def wav(self, name: str) -> str | None:
        key = name.lower()
        if key in self.cache:
            return self.cache[key]
        parts = key.replace("\\", "/").split("/")
        bank = parts[1] if parts[0] == "char" and len(parts) > 2 else parts[0]
        path = None
        for root in self.roots:
            b = self.banks.get((root, bank))
            if b is None:
                p = zsnd.bank_path(root, bank)
                try:
                    b = zsnd.Bank(p) if p else False
                except Exception:
                    b = False
                self.banks[(root, bank)] = b
            if b:
                idx = b.find(key.upper())
                if idx:
                    i = random.choice(idx)
                    path = os.path.join(self.tmp, f"s{len(self.cache)}.wav")
                    try:
                        with open(path, "wb") as f:
                            f.write(b.wav_bytes(i))
                    except Exception:
                        path = None
                    break
        self.cache[key] = path
        return path

    def play(self, name: str) -> bool:
        try:
            import winsound
        except ImportError:
            return False
        p = self.wav(name)
        if not p:
            return False
        winsound.PlaySound(p, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        return True

    @staticmethod
    def stop():
        try:
            import winsound
            winsound.PlaySound(None, 0)
        except Exception:
            pass
