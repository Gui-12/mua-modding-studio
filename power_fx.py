"""O que cada poder usa: FightMoves, eventos, efeitos e cores (só leitura, mais o plano de troca de cores).

Usado pela janela "Cores do poder", pelo agrupamento de efeitos por poder e pelo Mixer de animações
(que mostra o talento de cada FightMove). Não importa o app."""
from __future__ import annotations

import os

import project as pj
import transfer
from xmlb import Node


class PowerRefs:
    """Um poder do personagem e tudo que ele usa."""

    def __init__(self, talent: str, display: str, main: str):
        self.talent, self.display, self.main = talent, display or talent, main
        self.moves: list[str] = []                 # FightMoves exclusivos do poder (nome original)
        self.events: list[str] = []                # eventos do powerstyle usados por esses moves
        self.effects: dict[str, list[str]] = {}    # efeito (como está no arquivo) -> moves/eventos que o usam


def _effect_value(v: str) -> str | None:
    v = v.strip()
    if not v or v.startswith("%"):
        return None
    return v.replace("\\", "/")


def power_refs(char: pj.Character, talent: str, display: str = "", main: str = "") -> PowerRefs:
    info = transfer.PowerInfo(char.proj, char, talent)
    refs = PowerRefs(info.talent_name, display, main or info.main)
    own = [m for m in info.moves if (m.get("name") or "").lower() in info.own]
    refs.moves = [m.get("name") for m in own]
    needed: list[str] = []

    def need(name: str):
        l = name.lower()
        if l in info.events and l not in needed:
            needed.append(l)
            inh = info.events[l].get("inherit")
            if inh:
                need(inh)

    for m in own:
        for n in m.walk():
            if n.name == "trigger" and n.get("name"):
                need(n.get("name"))
            if n.get("inherit"):
                need(n.get("inherit"))
    refs.events = [info.events[l].get("name") for l in needed]
    for root, where in [(m, m.get("name")) for m in own] + [(info.events[l], "evento " + info.events[l].get("name")) for l in needed]:
        for n in root.walk():
            for k, v in n.attrs:
                if k.lower() in pj.EFFECT_KEYS:
                    fx = _effect_value(v)
                    if fx:
                        lst = refs.effects.setdefault(fx, [])
                        if where not in lst:
                            lst.append(where)
    return refs


_cache: dict[tuple, list[PowerRefs]] = {}


def _stamp(char) -> tuple:
    out = [char.proj.root, char.name]
    for p in (char.talents_path, char.powerstyle_path):
        try:
            out.append((p, os.path.getmtime(p)) if p else None)
        except OSError:
            out.append(None)
    return tuple(out)


def char_powers(char: pj.Character) -> list[PowerRefs]:
    """Todos os poderes do personagem, na ordem dos talentos (cacheado até os arquivos mudarem)."""
    if char is None or not char.talents_path or not char.powerstyle_path:
        return []
    key = _stamp(char)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    out = []
    for tn, dn, mv in char.powers():
        try:
            out.append(power_refs(char, tn, dn, mv))
        except Exception:
            continue
    _cache[key] = out
    return out


def move_talents(char: pj.Character) -> dict[str, list[str]]:
    """FightMove (minúsculo) -> nomes dos poderes que o usam."""
    out: dict[str, list[str]] = {}
    for p in char_powers(char):
        for m in p.moves:
            lst = out.setdefault(m.lower(), [])
            if p.display not in lst:
                lst.append(p.display)
    return out


def effect_powers(char: pj.Character) -> dict[str, list[str]]:
    """Efeito (minúsculo, com /) -> nomes dos poderes que o usam."""
    out: dict[str, list[str]] = {}
    for p in char_powers(char):
        for fx in p.effects:
            lst = out.setdefault(fx.lower(), [])
            if p.display not in lst:
                lst.append(p.display)
    return out


# ---------------------------------------------------------------- cores
def _color_attrs(root: Node, scope=None):
    """(nó, chave, valor int) de cada cor numérica. scope: nós de onde partir (None = arquivo todo)."""
    for top in (scope if scope is not None else [root]):
        for n in top.walk():
            for k, v in n.attrs:
                if pj.COLOR_KEY_RE.search(k) and v.strip().isdigit():
                    yield n, k, int(v.strip())


class ColorSource:
    """Um arquivo com cores do poder: um efeito ou o próprio powerstyle (só os moves/eventos do poder)."""

    def __init__(self, label: str, path: str | None, ref: str, used_by: list[str], is_ps: bool = False):
        self.label, self.path, self.ref, self.used_by, self.is_ps = label, path, ref, used_by, is_ps
        self.other_powers: list[str] = []   # outros poderes que usam o mesmo efeito
        self.colors: dict[int, int] = {}     # valor -> quantas vezes aparece
        self.error = ""


def _ps_scope(char, refs: PowerRefs, root: Node) -> list[Node]:
    names = {m.lower() for m in refs.moves}
    evs = {e.lower() for e in refs.events}
    return [n for n in root.children if (n.name == "FightMove" and (n.get("name") or "").lower() in names)
            or (n.name == "event" and (n.get("name") or "").lower() in evs)]


def color_sources(char: pj.Character, refs: PowerRefs) -> list[ColorSource]:
    proj = char.proj
    by_fx = effect_powers(char)
    out = []
    try:
        root = proj.load(char.powerstyle_path)
        src = ColorSource("powerstyle  (só os FightMoves e eventos deste poder)", char.powerstyle_path, "", refs.moves, True)
        for _, _, v in _color_attrs(root, _ps_scope(char, refs, root)):
            src.colors[v] = src.colors.get(v, 0) + 1
        if src.colors:
            out.append(src)
    except Exception:
        pass
    for fx, where in sorted(refs.effects.items(), key=lambda x: x[0].lower()):
        p = proj.effect_path(fx)
        src = ColorSource(fx, p, fx, where)
        src.other_powers = [d for d in by_fx.get(fx.lower(), []) if d != refs.display]
        if not p:
            src.error = "não existe na pasta effects"
        else:
            try:
                for _, _, v in _color_attrs(proj.load(p)):
                    src.colors[v] = src.colors.get(v, 0) + 1
            except Exception as e:
                src.error = f"não consegui ler: {e}"
        out.append(src)
    return out


def colors_plan(char: pj.Character, refs: PowerRefs, sources: list[ColorSource], mapping: dict[int, int]) -> transfer.Plan:
    """Plano de gravação: troca as cores (valor antigo -> novo) nas fontes escolhidas. Nada é gravado aqui."""
    plan = transfer.Plan()
    plan.proj = plan.sproj = char.proj
    mapping = {a: b for a, b in mapping.items() if a != b}
    plan.info.append(f"CORES DO PODER {refs.display} ({char.display}): {len(mapping)} cor(es) trocada(s)")
    for src in sources:
        if not src.path or src.error:
            continue
        if not char.proj.owns(src.path):
            plan.warnings.append(f"{src.label}: o arquivo é de outra pasta de jogo; não foi alterado")
            continue
        root = char.proj.load(src.path).clone()
        scope = _ps_scope(char, refs, root) if src.is_ps else None
        n = 0
        for node, k, v in list(_color_attrs(root, scope)):
            if v in mapping:
                node.set(k, str(mapping[v]))
                n += 1
        if n:
            plan.changes.append(transfer.FileChange(src.path, root, [f"{n} cor(es) trocada(s)"]))
            if src.other_powers:
                plan.warnings.append(f"{src.label} também é usado por: {', '.join(src.other_powers)} (a cor muda lá também)")
    if not plan.changes:
        plan.errors.append("nenhuma cor mudou nas fontes marcadas")
    return plan
