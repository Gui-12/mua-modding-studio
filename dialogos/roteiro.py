"""Conversa do jogo (XMLB 'conversation') <-> texto em formato de roteiro de cinema.

Exemplo:

    CENA 1
    (uma vez)

    STORM
    (voz: voice/storm/1_mandarin1_010_010_sto)
    We've arrived at Mandarin's palace, Colonel Fury.

    NICKFURYNPC
    That's good to hear, Storm.

    > PLAYER
    Thanks, Colonel.

    FIM

Cada bloco é separado por uma linha em branco:
  NOME                 quem fala (%Nome% no jogo). Embaixo: as indicações entre parênteses e a fala.
  (voz: ...)           indicação da fala/resposta/cena (voz, script, ao escolher, marca, ir para, espera...)
  (uma vez)            indicação sem valor (= true)
  > NOME               resposta do jogador. Uma só: a conversa continua embaixo, no mesmo recuo.
                       Várias seguidas: são escolhas; o que acontece depois de cada uma fica recuado 4 espaços.
  > ...                resposta invisível (%BLANK%): o jogador só aperta para continuar
  ...                  fala sem texto (%BLANK%)
  | texto              texto livre, sem "NOME" (menus como NEXT/BACK, UT: ...)
  FIM                  a resposta termina a conversa
  CENA n               condição de início (startCondition); a conversa pode ter várias
  # comentário         ignorado (não vai para o jogo)

Entre duas falas sem '>' o jogo tem uma resposta invisível (%BLANK%): o jogador só aperta para continuar.
Os nomes aparecem em MAIÚSCULAS; ao salvar voltam para a grafia original (ou a do herostat/npcstat).
format_script() + parse_script() devolvem exatamente a mesma árvore (testado em todas as conversas do mod).
"""
from __future__ import annotations

import re

from xmlb import Node

# nome no roteiro <-> atributo do jogo
ALIASES = [
    ("voz", "soundtoplay"), ("script", "scriptfile"), ("ao escolher", "chosenscriptfile"),
    ("condição", "conditionscriptfile"), ("marca", "tagindex"), ("ir para", "tagjump"),
    ("sem animação de fala", "notalkanim"), ("espera", "timedelay"), ("uma vez", "runonce"),
    ("ativar ia", "enableai"), ("não voltar à câmera do jogo", "noreturntogamecamatend"),
    ("não virar para quem ativou", "noautofaceactivator"), ("não reiniciar animação", "noanimresetactivator"),
    ("participante", "name"), ("elemento", "#element"), ("sem resposta", "#noresponse"),
]
TO_ATTR = {a.lower(): b for a, b in ALIASES}
TO_ALIAS = {b: a for a, b in ALIASES}
SPEECH_RE = re.compile(r"^%([^%\s]+)%: (.*)$", re.S)
NAME_RE = re.compile(r"^[^\s:%|>()#]+$")
IND = "    "


class ScriptError(Exception):
    def __init__(self, msg: str, line: int):
        super().__init__(f"linha {line}: {msg}")
        self.line = line
        self.msg = msg


def _esc(t: str) -> str:
    t = t.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    m = re.search(r" +$", t)  # espaços no fim somem no editor: viram \s
    if m:
        t = t[:m.start()] + "\\s" * (m.end() - m.start())
    m = re.match(r"^ +", t)  # espaços no começo também
    if m:
        t = "\\s" * m.end() + t[m.end():]
    if t[:1] in ("(", "#", ">", "|") or t in ("...", "FIM") or t.startswith("FIM:"):
        t = "\\" + t  # não confundir a fala com indicação, comentário, resposta...
    return t


def _unesc(t: str) -> str:
    out, i = [], 0
    while i < len(t):
        c = t[i]
        if c == "\\" and i + 1 < len(t):
            n = t[i + 1]
            out.append({"n": "\n", "r": "\r", "t": "\t", "s": " ", "\\": "\\", "(": "(", "#": "#", ">": ">", "|": "|",
                        ".": ".", "F": "F"}.get(n, "\\" + n))
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def speaker_of(text: str | None) -> str | None:
    m = re.match(r"^%([^%]+)%", text or "")
    return m.group(1) if m else None


def _head(text: str | None, case: dict) -> tuple[str, str | None]:
    """Texto do jogo -> (cabeça do bloco, fala ou None)."""
    if text is None:
        return "|", None
    if text == "%BLANK%":
        return "...", None
    m = SPEECH_RE.match(text)
    if m and NAME_RE.match(m.group(1)):
        tok = m.group(1)
        return case.get(tok, tok), (_esc(m.group(2)) if m.group(2) else None)
    return ("| " + _esc(text)) if text else "|", None


def _params(n: Node, skip=("text", "conversationend")) -> list[str]:
    out = []
    for k, v in n.attrs:
        if k in skip:
            continue
        a = TO_ALIAS.get(k, k)
        out.append(f"({a})" if v == "true" and k != "name" else f"({a}: {_esc(v)})")
    return out


# ------------------------------------------------------------------ árvore -> roteiro
def _case_map(root: Node, upper: bool) -> dict:
    """Nome no jogo -> como aparece no roteiro (MAIÚSCULAS, a não ser que dois nomes só mudem pela caixa)."""
    if not upper:
        return {}
    toks = list(speakers(root))
    low: dict[str, set] = {}
    for t in toks:
        low.setdefault(t.lower(), set()).add(t)
    return {t: t.upper() for t in toks if len(low[t.lower()]) == 1}


def format_script(root: Node, upper: bool = True) -> str:
    case = _case_map(root, upper)
    blocks: list[tuple[int, list[str]]] = []
    head = []
    if root.name != "conversation":
        head.append(f"# raiz: {root.name}")
    for k, v in root.attrs:
        head.append(f"# atributo da conversa: {k} = {v}")
    if head:
        blocks.append((0, head))
    for n_sc, sc in enumerate(root.children, 1):
        ps = _params(sc)
        if sc.name != "startCondition":
            ps.insert(0, f"(elemento: {sc.name})")
        for part in sc.children:
            if part.name != "participant" or [a[0] for a in part.attrs] != ["name"] or part.get("name") != "default" \
                    or len(part.children) != 1:
                ps.append(f"(participante: {part.get('name', '')})")
        blocks.append((0, [f"CENA {n_sc}"] + ps))
        for part in sc.children:
            for ln in part.children:
                _fmt_line(ln, 0, blocks, case)
    out = []
    for depth, lines in blocks:
        pre = IND * depth
        out.append("\n".join(pre + x for x in lines))
    return "\n\n".join(out) + "\n"


def _block(node: Node, prefix: str, case: dict, extra=()) -> list[str]:
    h, speech = _head(node.get("text"), case)
    lines = [prefix + h] + list(extra) + _params(node)
    if speech is not None:
        lines.append(speech)
    return lines


def _fmt_line(ln: Node, depth: int, blocks: list, case: dict):
    resp = [c for c in ln.children if c.name == "response"]
    if len(resp) != len(ln.children):
        raise ValueError(f"fala com filhos inesperados: {[c.name for c in ln.children]}")
    extra = [f"(elemento: {ln.name})"] if ln.name != "line" else []
    if not resp:
        extra.append("(sem resposta)")
    blocks.append((depth, _block(ln, "", case, extra)))
    if not resp:
        return
    if len(resp) == 1 and _implicit(resp[0]):
        _fmt_after(resp[0], depth, blocks, case)
    elif len(resp) == 1:
        blocks.append((depth, _block(resp[0], "> ", case)))
        _fmt_after(resp[0], depth, blocks, case)
    else:
        for r in resp:
            blocks.append((depth, _block(r, "> ", case)))
            _fmt_after(r, depth + 1, blocks, case)


def _implicit(r: Node) -> bool:
    return r.name == "response" and r.get("text") == "%BLANK%" \
        and [a[0] for a in r.attrs] in (["text"], ["conversationend", "text"]) and r.get("conversationend", "true") == "true" \
        and len(r.children) <= 1


def _fmt_after(r: Node, depth: int, blocks: list, case: dict):
    ce = r.get("conversationend")
    if ce == "true":
        blocks.append((depth, ["FIM"]))
    elif ce is not None:
        blocks.append((depth, [f"FIM: {ce}"]))
    lines = [c for c in r.children if c.name == "line"]
    if len(lines) != len(r.children) or len(lines) > 1:
        raise ValueError("resposta com filhos inesperados")
    for c in lines:
        _fmt_line(c, depth, blocks, case)


# ------------------------------------------------------------------ roteiro -> árvore
class _Tok:
    __slots__ = ("ind", "kind", "head", "params", "speech", "no")

    def __init__(self, ind, kind, head, no):
        self.ind, self.kind, self.head, self.no = ind, kind, head, no
        self.params: list[tuple[str, str, int]] = []
        self.speech: list[str] = []


def _blocks(text: str) -> list[list[tuple[int, str]]]:
    out, cur = [], []
    for no, raw in enumerate(text.split("\n"), 1):
        line = raw.rstrip("\r").rstrip()
        if not line.strip():
            if cur:
                out.append(cur)
                cur = []
            continue
        if line.lstrip().startswith("#"):
            continue
        cur.append((no, line.replace("\t", IND)))
    if cur:
        out.append(cur)
    return out


def _tokens(text: str) -> list[_Tok]:
    toks = []
    for blk in _blocks(text):
        no, first = blk[0]
        body = first.lstrip(" ")
        lead = len(first) - len(body)
        if lead % 4:
            raise ScriptError("o recuo precisa ser em múltiplos de 4 espaços", no)
        ind = lead // 4
        legacy = re.match(r"^==\s*(CENA\b.*?)\s*==$", body, re.I)
        if re.match(r"^CENA\b", body, re.I) or legacy:
            t = _Tok(ind, "scene", body, no)
        elif body == "FIM" or body.startswith("FIM:"):
            t = _Tok(ind, "end", body[4:].strip() if ":" in body else "true", no)
        elif body.startswith(">"):
            t = _Tok(ind, "resp", body[1:].strip(), no)
        else:
            t = _Tok(ind, "line", body, no)
        for no2, line in blk[1:]:
            b2 = line.lstrip(" ")
            if len(line) - len(b2) < lead:
                raise ScriptError("esta linha está menos recuada que o começo do bloco (separe blocos com linha em branco)", no2)
            if b2.startswith("(") and b2.endswith(")"):
                s = b2[1:-1]
                k, v = (s.split(":", 1) if ":" in s else (s, "true"))
                k, v = k.strip(), (_unesc(v.strip()) if ":" in s else "true")
                t.params.append((TO_ATTR.get(k.lower(), k), v, no2))
            elif b2.startswith("("):
                raise ScriptError("indicação sem ')' no fim", no2)
            else:
                if t.kind in ("scene", "end"):
                    raise ScriptError("texto solto aqui: separe com uma linha em branco", no2)
                t.speech.append(line[lead:].strip())
        toks.append(t)
    return toks


def _text(tok: _Tok, canon: dict) -> str:
    h = tok.head
    if h == "...":
        if tok.speech:
            raise ScriptError("'...' é uma fala vazia: tire o texto ou ponha o nome de quem fala", tok.no)
        return "%BLANK%"
    if h.startswith("|"):
        if tok.speech:
            raise ScriptError("texto livre ('| ...') fica numa linha só", tok.no)
        return _unesc(h[2:] if h.startswith("| ") else h[1:])
    if not NAME_RE.match(h):
        raise ScriptError(f"'{h}' não é um nome válido (sem espaços nem : % | > ( ) #). Para texto livre use '| texto'", tok.no)
    name = canon[h] if h in canon else canon.get(h.lower(), h)
    speech = " ".join(_unesc(s) for s in tok.speech)
    return f"%{name}%: {speech}"


def _apply_params(node: Node, tok: _Tok) -> dict:
    special = {}
    for k, v, _no in tok.params:
        if k.startswith("#"):
            special[k] = v
        else:
            node.attrs.append([k, v])
    return special


def _finish(node: Node):
    node.attrs.sort(key=lambda a: a[0])


class _P:
    def __init__(self, toks, canon):
        self.t, self.i, self.canon = toks, 0, canon

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def next(self):
        tok = self.t[self.i]
        self.i += 1
        return tok


def parse_script(text: str, names=()) -> Node:
    """names: grafias conhecidas (nomes da conversa original, herostat/npcstat) para desfazer as MAIÚSCULAS."""
    spell: dict[str, set] = {}
    for n in names:
        spell.setdefault(n.lower(), set()).add(n)
    canon = {k: next(iter(v)) for k, v in spell.items() if len(v) == 1}
    canon.update({n: n for v in spell.values() if len(v) > 1 for n in v})  # duas grafias: fica a que foi escrita
    p = _P(_tokens(text), canon)
    root = Node("conversation")
    for raw in text.split("\n"):
        m = re.match(r"^#\s*atributo da conversa:\s*(\S+)\s*=\s*(.*)$", raw.strip())
        if m:
            root.attrs.append([m.group(1), m.group(2)])
        m = re.match(r"^#\s*raiz:\s*(\S+)\s*$", raw.strip())
        if m:
            root.name = m.group(1)
    if p.peek() is None:
        raise ScriptError("roteiro vazio: comece com 'CENA 1' e uma fala", 1)
    while p.peek() is not None:
        tok = p.peek()
        if tok.kind == "scene":
            p.next()
            if tok.ind != 0:
                raise ScriptError("'CENA' não pode ter recuo", tok.no)
        elif root.children:
            raise ScriptError("esperava 'CENA n' ou uma fala sem recuo", tok.no)
        else:
            tok = None  # roteiro sem o cabeçalho de cena
        sc = Node("startCondition")
        root.children.append(sc)
        _parse_scene(p, sc, tok)
    return root


def _parse_scene(p: _P, sc: Node, head):
    special = _apply_params(sc, head) if head is not None else {}
    if "#element" in special:
        sc.name = special["#element"]
    part_name = "default"
    k = [a for a in sc.attrs if a[0] == "name"]
    if k:
        part_name = k[0][1]
        sc.attrs.remove(k[0])
    _finish(sc)
    part = Node("participant", [["name", part_name]])
    sc.children.append(part)
    tok = p.peek()
    if tok is None or tok.kind == "scene":
        raise ScriptError("cena sem nenhuma fala", head.no if head is not None else 1)
    if tok.kind != "line" or tok.ind != 0:
        raise ScriptError("a cena precisa começar com uma fala sem recuo (NOME e a fala embaixo)", tok.no)
    part.children.append(_parse_line(p, 0))
    nxt = p.peek()
    if nxt is not None and nxt.kind != "scene":
        raise ScriptError("depois das escolhas, o que vem a seguir fica recuado embaixo de cada escolha "
                          "(ou comece outra 'CENA')", nxt.no)


def _parse_line(p: _P, ind: int) -> Node:
    tok = p.next()
    ln = Node("line", [["text", _text(tok, p.canon)]])
    special = _apply_params(ln, tok)
    if "#element" in special:
        ln.name = special["#element"]
    _finish(ln)
    if "#noresponse" in special:
        return ln
    nxt = p.peek()
    if nxt is not None and nxt.kind == "resp" and nxt.ind == ind:
        resps, nested = [], set()
        while p.peek() is not None and p.peek().kind == "resp" and p.peek().ind == ind:
            rt = p.next()
            r = Node("response", [["text", _text(rt, p.canon)]])
            _apply_params(r, rt)
            resps.append(r)
            if p.peek() is not None and p.peek().ind == ind + 1 and p.peek().kind in ("line", "end"):
                _parse_after(p, ind + 1, r)
                nested.add(id(r))
        ln.children += resps
        if len(resps) == 1 and id(resps[0]) not in nested:
            _parse_after(p, ind, resps[0])
        for r in resps:
            _finish(r)
        return ln
    r = Node("response", [["text", "%BLANK%"]])
    ln.children.append(r)
    _parse_after(p, ind, r)
    _finish(r)
    return ln


def _parse_after(p: _P, ind: int, r: Node):
    tok = p.peek()
    if tok is not None and tok.kind == "end" and tok.ind == ind:
        p.next()
        r.attrs.append(["conversationend", tok.head])
        tok = p.peek()
    if tok is not None and tok.kind == "line" and tok.ind == ind:
        r.children.append(_parse_line(p, ind))
    elif tok is not None and tok.ind > ind and tok.kind != "scene":
        raise ScriptError("recuo a mais aqui", tok.no)


# ------------------------------------------------------------------ utilidades
def speakers(root: Node) -> dict[str, int]:
    """Quem fala na conversa (%NOME%) e quantas vezes."""
    out: dict[str, int] = {}
    for n in root.walk():
        s = speaker_of(n.get("text"))
        if s:
            out[s] = out.get(s, 0) + 1
    return out


def rename_speaker(root: Node, old: str, new: str) -> int:
    """Troca %old% por %new% no começo dos textos (sem diferenciar maiúsculas). Devolve quantos mudaram."""
    k = 0
    for n in root.walk():
        t = n.get("text")
        s = speaker_of(t)
        if s and s.lower() == old.lower():
            n.set("text", f"%{new}%" + t[len(s) + 2:])
            k += 1
    return k
