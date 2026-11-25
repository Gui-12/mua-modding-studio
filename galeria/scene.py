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

FORWARD = np.array([0.0, -1.0, 0.0])  # frente do personagem no espaço do modelo (rosto para -Y)
DMG_COLORS = {"dmg_fire": (1.0, 0.45, 0.1), "dmg_cold": (0.5, 0.8, 1.0), "dmg_energy": (0.4, 0.8, 1.0),
              "dmg_electric": (0.7, 0.7, 1.0), "dmg_mental": (0.9, 0.4, 1.0), "dmg_poison": (0.5, 1.0, 0.3),
              "dmg_physical": (1.0, 0.85, 0.5), "dmg_radiation": (0.6, 1.0, 0.2)}


class MoveScene:
    def __init__(self, proj, character, model, skel, anims: dict):
        self.proj, self.char, self.model, self.skel, self.anims = proj, character, model, skel, anims
        durs = {n: a.duration for n, a in anims.items()}
        self.lib = moves.MoveLib.load(proj, character, durs)
        self.steps: list[moves.Step] = []
        self.events: list[moves.Event] = []
        self.instances: list[fx.Instance] = []
        self.beams = []        # (inst, osso, t0, t1, alcance, inst de impacto)
        self.projectiles = []  # (inst ou None, osso, t0, velocidade, alcance, cor)
        self.hits = []         # (t0, alcance, arco, cor, rótulo)
        self.sounds = []       # (t, nome)
        self.duration = 0.0
        self.missing_fx: set[str] = set()

    # ---- montar --------------------------------------------------------------
    def run(self, move: str, hold: float = 0.0):
        self.steps = self.lib.sequence(move, hold)
        self.events = [e for s in self.steps for e in s.events]
        self.duration = sum(s.duration for s in self.steps)
        self.instances, self.beams, self.projectiles, self.hits, self.sounds = [], [], [], [], []
        self.missing_fx = set()
        self._proj_start = {}
        seed = 1
        for e in self.events:
            a = e.attrs
            end = e.step.start + e.step.duration
            life = moves._num(a.get("life"), 0.0)
            if e.kind in ("efeito", "efeito+som", "rastro") and a.get("effect"):
                d = fx.load_effect(self.proj, a["effect"])
                if d is None:
                    self.missing_fx.add(a["effect"])
                self.instances.append(fx.Instance(d, e.t, max(end, e.t + life), a.get("bolt", ""), seed, label=a["effect"]))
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
                d = None
                eff = self._entity_effect(a.get("ent") or a.get("projectile") or a.get("entity") or "")
                if eff:
                    d = fx.load_effect(self.proj, eff)
                inst = fx.Instance(d, e.t, e.t + 3.0, "", seed, label=eff or "projétil") if d else None
                if inst:
                    self.instances.append(inst)
                spd = moves._num(a.get("speed"), 0) or 500.0
                rng = moves._num(a.get("maxrange"), 0) or spd * 1.5
                self.projectiles.append((inst, a.get("bolt") or "Bip01 R Hand", e.t, spd, rng,
                                         DMG_COLORS.get(a.get("damagetype", ""), (1, 1, 0.6))))
            elif e.kind == "dano" and (a.get("maxrange") or a.get("radius")):
                self.hits.append((e.t, moves._num(a.get("maxrange"), 0) or moves._num(a.get("radius"), 50),
                                  moves._num(a.get("arc"), 60), DMG_COLORS.get(a.get("damagetype", ""), (1, 0.85, 0.5)), a))
            if a.get("sound") and e.kind in ("som", "efeito+som", "raio", "dano", "outro", "projétil", "efeito"):
                self.sounds.append((e.t, a["sound"]))
            seed += 1
        self.sounds.sort()
        return self.steps

    def _entity_effect(self, ent: str) -> str:
        """Efeito do projétil: procura a entidade (data/entities do personagem) e pega o primeiro efeito dela."""
        if not ent or self.char is None:
            return ""
        for p in getattr(self.char, "entity_paths", []):
            try:
                root = self.proj.load(p)
            except Exception:
                continue
            for n in root.walk():
                if (n.get("name") or "").lower() == ent.lower():
                    for m in n.walk():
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
        return a, max(0.0, t - s.start) * s.speed

    def _world(self, bone):
        if self.skel is None:
            return None
        return anim.bone_world(self.skel, bone)

    def forward(self) -> np.ndarray:
        """Frente do personagem agora: a frente da pose de repouso (-Y) girada como a pélvis girou."""
        sk = self.skel
        if sk is None or getattr(sk, "last_world", None) is None:
            return FORWARD.copy()
        idx = next((i for i, (nm, par, bm) in enumerate(sk.bones) if "pelvis" in nm.lower() and 0 <= bm < len(sk.inv)), None)
        if idx is None:
            idx = next((i for i, (nm, par, bm) in enumerate(sk.bones) if 0 <= bm < len(sk.inv)), None)
        if idx is None:
            return FORWARD.copy()
        bm = sk.bones[idx][2]
        R = np.linalg.inv(np.linalg.inv(sk.inv[bm]))[:3, :3] @ sk.last_world[idx][:3, :3]  # bind -> agora
        f = FORWARD @ R
        f[2] = 0.0
        n = np.linalg.norm(f)
        return f / n if n > 1e-6 else FORWARD.copy()

    def _bone_pos(self, bone):
        W = self._world(bone)
        if W is None:
            return np.array(self.model.center, np.float64) if self.model is not None else np.zeros(3)
        return W[3, :3].copy()

    def overlay(self, img, zbuf, cam, t: float, show_hits: bool = True):
        """Chame depois de anim.pose() deste quadro (os ossos já estão no lugar)."""
        parts, shake, flash = [], 0.0, None
        for (inst, bone, t0, t1, rng, hit, dtype) in self.beams:
            if t0 <= t <= t1:
                A = self._bone_pos(bone)
                B = A + self.forward() * rng
                inst.path = (A, B)
                inst.offset = A  # o resto do efeito do raio (brilho da "boca") fica na origem do raio
                if hit is not None:
                    hit.offset = B
                col = DMG_COLORS.get(dtype, (1, 0.6, 0.3))
                n = 90
                for j in range(n + 1):  # o raio em si (sempre visível, mesmo se o efeito não tiver linhas)
                    q = A + (B - A) * (j / n)
                    parts.append(fx.Particle(q, 10.0, np.array(col), 0.45, fx.texture(self.proj, ""), "additive"))
        for (inst, bone, t0, spd, rng, col) in self.projectiles:
            fly = t - t0
            if 0 <= fly <= rng / spd:
                key = id(inst) if inst else (bone, t0)
                start = self._proj_start.get(key)
                if start is None:
                    start = (self._bone_pos(bone), self.forward())
                    self._proj_start[key] = start
                pos = start[0] + start[1] * spd * fly
                if inst is not None:
                    inst.offset = pos
                    inst.bone = ""
                parts.append(fx.Particle(pos, 14.0, np.array(col), 0.9, fx.texture(self.proj, ""), "additive"))
        for inst in self.instances:
            if inst.defn is None or t < inst.t0:
                continue
            ps, sh, fl = fx.particles(self.proj, inst, t, self._world)
            parts += ps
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
        return fx.composite(img, zbuf, cam, parts, shake, flash)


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
