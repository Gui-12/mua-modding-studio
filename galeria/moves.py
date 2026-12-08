"""Executor de golpes (FightMove) para o ambiente de teste.

Lê o powerstyle do personagem e monta a sequência que o jogo faria ao usar um golpe:
  golpe -> animação (animenum -> data/shared_anims) -> triggers no tempo certo -> chain para o próximo golpe.
Os triggers herdam dos modelos de evento (data/shared_event_templates e os 'event' do próprio powerstyle),
como no jogo: o 'name' do trigger aponta para o evento e 'inherit' encadeia.

Nada aqui desenha nem toca som: só descreve o que acontece e quando (ui.py e fx.py fazem o resto).
"""
from __future__ import annotations

import re

from xmlb import Node

END_ACTIONS = ("idle", "null")


class Event:
    """Um trigger resolvido, com o tempo absoluto (segundos desde o começo da sequência)."""
    __slots__ = ("t", "step", "kind", "attrs", "node", "label")

    def __init__(self, t, step, kind, attrs, node, label):
        self.t, self.step, self.kind, self.attrs, self.node, self.label = t, step, kind, attrs, node, label

    def get(self, k, default=""):
        return self.attrs.get(k.lower(), default)


class Step:
    """Um golpe dentro da sequência."""
    __slots__ = ("move", "name", "anim", "start", "duration", "speed", "events", "why")

    def __init__(self, move, name, anim, start, duration, speed, why):
        self.move, self.name, self.anim, self.start, self.duration, self.speed, self.why = move, name, anim, start, duration, speed, why
        self.events: list[Event] = []


def _num(v, default=0.0):
    try:
        return float(str(v).split()[0])
    except (ValueError, IndexError):
        return default


class MoveLib:
    def __init__(self, proj, powerstyle: Node, templates: list[Node], enums: dict[str, str], durations: dict[str, float]):
        self.proj = proj
        self.ps = powerstyle
        self.shared = templates  # modelos de data/shared_event_templates (só leitura)
        self.moves = {}
        for m in powerstyle.children:
            if m.name == "FightMove" and m.get("name"):
                self.moves.setdefault(m.get("name").lower(), m)
        self.templates: dict[str, Node] = {}
        for t in templates:
            if t.name.lower() == "event" and t.get("name"):
                self.templates[t.get("name").lower()] = t
        # eventos do próprio powerstyle valem mais; alguns ficam DENTRO de um golpe (ex.: optic_dmg do Superman)
        nested = [m for m in powerstyle.walk() if m.name.lower() == "event" and m.get("name") and m not in powerstyle.children]
        for m in nested + [m for m in powerstyle.children if m.name.lower() == "event" and m.get("name")]:
            self.templates[m.get("name").lower()] = m
        # triggers com nome próprio num golpe (ex.: optic_dmg) servem de modelo para outros golpes que só citam o nome
        for mv in self.moves.values():
            for tr in mv.children:
                nm = (tr.get("name") or "").lower()
                if tr.name == "trigger" and nm and nm not in self.templates and len(tr.attrs) >= 4:
                    self.templates[nm] = tr
        self.enums = enums
        self.durations = durations  # animação -> duração (s)

    @staticmethod
    def load(proj, character, durations: dict[str, float], editable: bool = False):
        """editable=True: trabalha numa CÓPIA do powerstyle (o cache do projeto não muda até gravar)."""
        ps = proj.load(character.powerstyle_path) if character and character.powerstyle_path else Node("PowerStyle")
        if editable:
            ps = ps.clone()
        tpl = []
        p = proj.resolve("data/shared_event_templates")
        if p:
            try:
                tpl = list(proj.load(p).children)
            except Exception:
                tpl = []
        enums = {}
        sp = proj.resolve("data/shared_anims")
        if sp:
            try:
                for n in proj.load(sp).walk():
                    for k, v in n.attrs:
                        if k.lower().startswith("ea_"):
                            enums[k.lower()] = v.strip().lower()
            except Exception:
                pass
        return MoveLib(proj, ps, tpl, enums, durations)

    def with_ps(self, ps: Node) -> "MoveLib":
        """Mesma biblioteca sobre outro powerstyle (depois de editar triggers, ou para desfazer)."""
        return MoveLib(self.proj, ps, self.shared, self.enums, self.durations)

    def template_names(self) -> list[str]:
        """Nomes de eventos que um trigger pode citar (name=...), em ordem alfabética."""
        return sorted({(t.get("name") or "") for t in self.templates.values()} - {""}, key=str.lower)

    # ---- dados ----------------------------------------------------------------
    def anim_of(self, move: Node) -> str:
        en = (move.get("animenum") or "").strip().lower()
        return self.enums.get(en) or (en[3:] if en.startswith("ea_") else en)

    def resolve(self, trig: Node) -> dict:
        """Atributos do trigger + herança dos modelos de evento (o do trigger ganha)."""
        out: dict[str, str] = {}
        chain = []
        seen = set()
        cur = trig
        while cur is not None and len(chain) < 12:
            chain.append(cur)
            nxt = (cur.get("inherit") or "").lower()
            if cur is trig and not nxt:
                nxt = (cur.get("name") or "").lower()
            if not nxt or nxt in seen:
                break
            seen.add(nxt)
            cur = self.templates.get(nxt)
        for n in reversed(chain):
            for k, v in n.attrs:
                out[k.lower()] = v
        out["name"] = trig.get("name", "")
        return out

    @staticmethod
    def classify(a: dict) -> str:
        t = a.get("type", "")
        at = a.get("attacktype", "")
        if at == "beam" or a.get("beameffect"):
            return "raio"
        if t == "ce_atk_spawn_proj" or at == "projectile" or a.get("projectile") or a.get("ent"):
            return "projétil"
        if t in ("ce_slide", "ce_atk_move", "ce_atk_teleport_dash") or a.get("name", "").startswith("slide"):
            return "deslocamento"
        if a.get("damage") or at or t.startswith("ce_atk"):
            return "dano"
        if t == "ce_trail":
            return "rastro"
        if a.get("effect") and a.get("sound"):
            return "efeito+som"
        if a.get("effect") or t == "ce_effect":
            return "efeito"
        if a.get("sound") or t in ("ce_sound", "ce_charsound"):
            return "som"
        if t == "ce_powerup" or a.get("name") == "powerup":
            return "powerup"
        if "camera" in t:
            return "câmera"
        if a.get("model") or a.get("name") in ("bolton", "removebolton"):
            return "acessório"
        return "outro"

    @staticmethod
    def describe(kind: str, a: dict) -> str:
        bits = []
        for k in ("effect", "beameffect", "sound", "bolt", "beambolt", "damage", "damagetype", "attacktype", "maxrange",
                  "arc", "radius", "knockback", "ent", "projectile", "speed", "model", "life", "targetdistance"):
            v = a.get(k)
            if v:
                bits.append(f"{k}={v}")
        return ", ".join(bits) or a.get("type", "")

    # ---- sequência --------------------------------------------------------------
    def chains(self, move: Node) -> list[tuple[str, str]]:
        return [((c.get("action") or "").lower(), (c.get("result") or "").lower()) for c in move.children if c.name == "chain"]

    def next_move(self, move: Node, t_end: float, hold_until: float) -> tuple[str | None, str]:
        """Para onde o golpe vai quando acaba: segurando o botão -> samepowerhold; senão o chain de fim (idle)."""
        ch = self.chains(move)
        holding = t_end < hold_until - 1e-6
        if holding:
            for act, res in ch:
                if act in ("samepowerhold", "powerhold") and res in self.moves:
                    return res, "segurando o botão"
        for act, res in ch:
            if act in ("samepowerrelease", "powerrelease", "release") and res in self.moves and not holding:
                return res, "soltou o botão"
        for act, res in ch:
            if act in END_ACTIONS:
                if res in self.moves and res not in END_ACTIONS:
                    return res, "fim do golpe"
                return None, "volta ao idle"
        return None, "sem chain de saída"

    def sequence(self, start: str, hold: float = 0.0, max_steps: int = 12, max_time: float = 30.0) -> list[Step]:
        steps: list[Step] = []
        t = 0.0
        name = start.lower()
        why = "início"
        loops = 0
        while name and name in self.moves and len(steps) < max_steps and t < max_time:
            mv = self.moves[name]
            an = self.anim_of(mv)
            sp = _num(mv.get("playspeed"), 1.0) or 1.0
            dur = self.durations.get(an, 1.0) / max(sp, 0.05)
            st = Step(mv, mv.get("name"), an, t, max(dur, 0.03), sp, why)
            for trig in mv.children:
                if trig.name != "trigger":
                    continue
                a = self.resolve(trig)
                tt = _num(a.get("time"), 0.0)
                when = t if tt < 0 else t + min(max(tt, 0.0), 1.0) * st.duration
                kind = self.classify(a)
                st.events.append(Event(when, st, kind, a, trig, self.describe(kind, a)))
            st.events.sort(key=lambda e: e.t)
            steps.append(st)
            t += st.duration
            nxt, why = self.next_move(mv, t, hold)
            if nxt == name:
                loops += 1
                if loops > 6:
                    break
            name = nxt
        return steps


def powers(character) -> list[tuple[str, str]]:
    """[(rótulo, move)] dos poderes do personagem (talento com 'power')."""
    out = []
    try:
        for tn, desc, mv in character.powers():
            if mv:
                out.append((f"{desc or tn}  ({mv})", mv))
    except Exception:
        pass
    return out


def natural(s: str):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s.lower())]
