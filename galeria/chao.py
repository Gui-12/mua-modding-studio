"""Velocidade no chão e modo de repetição das animações de um conjunto (actors/<set>.igb).

O jogo move o personagem pela velocidade constante da trilha 'Motion' da animação (x, y, z, tipo), em unidades por
segundo: walk 40, run 160. Com 0 ele corre sem sair do lugar. Tipo 999 = anda sempre; -999 = o dos golpes.

  speeds(dados) -> {animação: velocidade ou None}   só as de andar/correr/voar; None = sem trilha Motion
  set_speeds(dados, {animação: velocidade}) -> dados novos (mesmo tamanho: só troca os números)
  mode(r, animação) / mode_for(nome)          0 = repete, 1 = toca uma vez
"""
from __future__ import annotations

import re
import struct
from collections import Counter

from .igb import Reader, need

# nome -> valor mais comum nos personagens do jogo
GROUND = {"walk": 40.0, "jog": 128.0, "run": 160.0, "run_sprint": 246.0, "fly_slow": 40.0, "fly_fast": 160.0}
MAX = 2000.0
REPEAT, ONCE = 0, 1


def _tracks(r: Reader, a) -> list:
    return next((r.list_(x) for x in r.refs(a) if x.type is not None and x.type.name == "igAnimationTrackList"), [])


def _in_use(r: Reader) -> list:
    """As animações da lista do banco. Um arquivo já editado ainda guarda as substituídas, que o jogo não toca."""
    for db in r.of_type("igAnimationDatabase"):
        for x in r.refs(db):
            if x.type is not None and x.type.name == "igAnimationList":
                return r.list_(x)
    return r.of_type("igAnimation")


def _motion_pos(r: Reader, a) -> int | None:
    """Onde está, no arquivo, a velocidade (4 floats) da trilha Motion desta animação."""
    slot = 4 + r.shift
    for t in _tracks(r, a):
        if r.node_name(t) == "Motion":
            fd = t.type.fields.get(slot)
            return r.pos(t, slot, 16) if fd is not None and fd.size == 16 else None
    return None


def speeds(data: bytes) -> dict[str, float | None]:
    r = Reader(data)
    got = {}
    for a in _in_use(r):
        nm = r.node_name(a)
        if nm in GROUND:
            p = _motion_pos(r, a)
            got[nm] = None if p is None else struct.unpack_from("<f", data, p)[0]
    return {nm: got[nm] for nm in GROUND if nm in got}


def set_speeds(data: bytes, values: dict[str, float]) -> bytes:
    r = Reader(data)
    out = bytearray(data)
    left = set(values)
    for a in _in_use(r):
        nm = r.node_name(a)
        if nm not in values:
            continue
        left.discard(nm)
        v = float(values[nm])
        need(nm in GROUND, f"'{nm}' não é uma animação de andar ou correr.")
        need(0.0 <= v <= MAX, f"Velocidade fora do limite (0 a {MAX:g}).")
        p = _motion_pos(r, a)
        need(p is not None, f"'{nm}' não tem a trilha Motion: não dá para gravar a velocidade.")
        struct.pack_into("<f", out, p, v)
        struct.pack_into("<f", out, p + 12, 999.0)
    need(not left, "Animação não encontrada neste conjunto: " + ", ".join(sorted(left)))
    return bytes(out)


# ------------------------------------------------------------------ repete ou toca uma vez
_LOOPS = re.compile(r"idle|menu_idle|walk|jog|run|run_sprint|fly_(idle|slow|fast)|blocking|stun|"
                    r"(bored|talking)_.*|step_.*|.*_loop(_\d+)?")
_ONCE = re.compile(r"(attack|ground_attack|flying_attack|power|menu_action|menu_goodbye|pain|death|jump|grab|lunge|levelup)"
                   r".*")


def mode_for(name: str) -> int | None:
    """O modo que o jogo usa para uma animação com este nome (None = nome sem padrão)."""
    if _LOOPS.fullmatch(name):
        return REPEAT
    return ONCE if _ONCE.fullmatch(name) else None


def mode(r: Reader, a) -> int | None:
    """O modo gravado na animação (o da maioria das trilhas; a Motion não conta)."""
    c = Counter()
    for t in _tracks(r, a):
        if r.node_name(t) == "Motion":
            continue
        for x in r.refs(t):
            if x.type.name == "igTransformSequence1_5":
                c[r.f(x, 8 + r.shift)] += 1
            elif x.type.name == "igEnbayaTransformSource":
                for e in r.refs(x):
                    if e.type.name == "igEnbayaAnimationSource":
                        c[r.f(e, 5 + r.shift)] += 1
    return c.most_common(1)[0][0] if c else None
