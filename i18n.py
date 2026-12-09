"""Idioma do MUA Studio: pt-BR (oficial, texto original do código) ou inglês.

O código-fonte continua escrito em português; quando o idioma é inglês, os textos são
traduzidos na hora em que chegam aos widgets do tkinter (rótulos, menus, títulos, caixas
de diálogo, árvores, saídas de texto marcadas). Nenhum dado de arquivo é tocado.
A escolha fica em settings.json (chave "lang") e vale a partir da próxima abertura."""
from __future__ import annotations

import json
import os
import re
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(HERE, "settings.json")

LANG_DIR = os.path.join(HERE, "lang")
DEFAULT = "pt-BR"


def _discover() -> list[tuple[str, str]]:
    """pt-BR (o texto do código) + um idioma por arquivo lang/<código>.json (nome em _meta.name)."""
    out = [(DEFAULT, "Português (Brasil)")]
    try:
        names = sorted(os.listdir(LANG_DIR))
    except OSError:
        names = []
    for fn in names:
        if not fn.lower().endswith(".json") or fn.startswith("_"):
            continue
        code = fn[:-5]
        try:
            with open(os.path.join(LANG_DIR, fn), encoding="utf-8") as f:
                meta = json.load(f).get("_meta", {})
        except (OSError, ValueError):
            continue
        if code != DEFAULT:
            out.append((code, meta.get("name") or code))
    return out


LANGS = _discover()
OPT_KEYS = ("text", "title", "label", "message", "detail")

_lang = DEFAULT
_exact: dict[str, str] = {}
_templates: list[tuple[re.Pattern, str]] = []
_fragments: list[tuple[str, str]] = []
_tfrags: list[tuple[re.Pattern, str]] = []  # modelos com {} que valem como pedaço de um texto maior
_cache: dict[str, str] = {}
_upper: dict[str, str] = {}
_installed = False


def current() -> str:
    return _lang


def read_saved() -> str:
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            v = json.load(f).get("lang", DEFAULT)
        return v if v in dict(LANGS) else DEFAULT
    except Exception:
        return DEFAULT


def save(lang: str):
    """Grava o idioma preservando o resto do settings.json."""
    try:
        try:
            with open(SETTINGS, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            data = {}
        data["lang"] = lang
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
    except OSError:
        pass


def load_strings(lang: str) -> dict[str, str]:
    """Tabela {texto em português: tradução} de lang/<idioma>.json (vazia se o arquivo não existir)."""
    try:
        with open(os.path.join(LANG_DIR, lang + ".json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    table = data.get("strings", data)
    return {k: v for k, v in table.items() if isinstance(k, str) and isinstance(v, str) and v != "" and k != "_meta"}


def _load_table(lang: str):
    global _exact, _templates, _fragments, _tfrags
    _exact, _templates, _fragments, _tfrags = {}, [], [], []
    _cache.clear()
    if lang == "pt-BR":
        return
    table = load_strings(lang)
    # chaves com espaços nas pontas também valem sem eles (pedaços de textos compostos)
    for pt, en in list(table.items()):
        if pt != pt.strip():
            table.setdefault(pt.strip(), en.strip())
    for pt, tr in table.items():
        if "{}" in pt:
            pat = "".join("(.*?)" if p == "{}" else re.escape(p) for p in re.split(r"(\{\})", pt))
            short = len(re.findall(r"[A-Za-zÀ-ÿ]", pt.replace("{}", ""))) < 5
            _templates.append((re.compile(pat + r"\Z", re.S), tr, short))
            letters = len(re.findall(r"[A-Za-zÀ-ÿ]", pt.replace("{}", "")))
            if letters >= 8 and (pt != pt.strip() or not pt[0].isalnum() or pt.endswith("{}") or pt.startswith("{}")):
                parts = re.split(r"(\{\})", pt)
                fp = "".join(("([^\n]*)" if i == len(parts) - 1 else "([^\n]*?)") if q == "{}" else re.escape(q)
                             for i, q in enumerate(parts))
                _tfrags.append((re.compile(fp), tr))
        else:
            _exact[pt] = tr
            if len(pt.strip()) >= 10:
                # só troca o trecho quando ele não está no meio de uma palavra
                a = r"(?<![A-Za-zÀ-ÿ])" if pt[0].isalpha() else ""
                b = r"(?![A-Za-zÀ-ÿ])" if pt[-1].isalpha() else ""
                _fragments.append((pt, re.compile(a + re.escape(pt) + b), tr))
    _upper.clear()
    _upper.update({k.upper(): v.upper() for k, v in _exact.items()})
    _templates.sort(key=lambda t: -len(t[0].pattern))
    _tfrags.sort(key=lambda t: -len(t[0].pattern))
    _fragments.sort(key=lambda t: -len(t[0]))


def _fill(text: str, values: list) -> str:
    """Troca cada '{}' da tradução pelos valores, em ordem (sem str.format: o texto pode ter chaves { })."""
    parts = text.split("{}")
    if len(parts) - 1 != len(values):
        raise ValueError("número de {} diferente")
    out = [parts[0]]
    for v, rest in zip(values, parts[1:]):
        out += [str(v), rest]
    return "".join(out)


def _one(s: str) -> str | None:
    r = _exact.get(s)
    if r is not None:
        return r
    if s.isupper() and s in _upper:  # títulos de seção em maiúsculas
        return _upper[s]
    for rx, tr, short in _templates:
        m = rx.match(s)
        # modelos com quase nenhum texto fixo ("{} de {}") só valem para números
        if not m or (short and not all(_NUMERIC.match(g) for g in m.groups())):
            continue
        if not any(_SENTENCE.search(g) for g in m.groups()):  # senão é texto composto: traduz por pedaços
            try:
                return _fill(tr, [_exact.get(g, g) for g in m.groups()])
            except (IndexError, KeyError, ValueError):
                return None
    return None


def _piece(p: str) -> str:
    """Um pedaço de texto composto, mantendo os espaços das pontas."""
    r = _one(p)
    if r is None and p.strip() != p:
        r = _one(p.strip())
        r = p.replace(p.strip(), r, 1) if r is not None else None
    return p if r is None else r


# separadores usados ao montar textos: quebra de linha, "   |   ", "  ·  " e fim de frase + 2 espaços
_SPLIT = re.compile(r"(\n|   \|   |\s{2,}·\s{2,}|(?<=\.)\s{2,})")
_NUMBERED = re.compile(r"(\d+\. )(.+)\Z", re.S)


def tr(s, fragments: bool = True):
    """Traduz um texto de interface (devolve o mesmo texto se não houver tradução)."""
    if _lang == DEFAULT or not isinstance(s, str) or not s or not _has_letters(s):
        return s
    hit = _cache.get(s)
    if hit is not None:
        return hit
    out = _one(s)
    core = s.strip()
    if out is None and core != s:  # rótulos com espaços em volta ("  Mapa  ")
        inner = _one(core)
        if inner is not None:
            out = s.replace(core, inner, 1)
    if out is None:  # texto montado em pedaços: traduz cada um (linhas, colunas, frases)
        parts = _SPLIT.split(s)
        if len(parts) > 1:
            joined = "".join(p if i % 2 else (_piece(p) if p else p) for i, p in enumerate(parts))
            if joined != s:
                out = joined
    if out is None:
        numbered = _NUMBERED.match(s)  # "6. Poderes"
        if numbered and _one(numbered.group(2)) is not None:
            out = numbered.group(1) + _one(numbered.group(2))
    if out is None and fragments:
        cur = s
        for pt, rx, en in _fragments:
            if pt in cur:
                cur = rx.sub(lambda _m, en=en: en, cur)
        if cur != s:
            out = cur
    if out is None and _tfrags:  # modelos com {} aplicados a pedaços do texto
        cur = s
        for rx, en in _tfrags:
            if rx.search(cur):
                try:
                    cur = rx.sub(lambda m, en=en: _fill(en, [_exact.get(g, g) for g in m.groups()]), cur)
                except (IndexError, KeyError, ValueError):
                    pass
        if cur != s:
            out = cur
    if out is None:
        out = s
    if len(_cache) < 20000:
        _cache[s] = out
    return out


_SENTENCE = re.compile(r"\.\s{2,}")
_NUMERIC = re.compile(r"[\d.,:x/+\-% ]*\Z")
_LETTERS = re.compile(r"[A-Za-zÀ-ÿ]{2}")


def _has_letters(s: str) -> bool:
    return bool(_LETTERS.search(s))


def _tr_dict(d, keys=OPT_KEYS):
    if not d:
        return d
    out = None
    for k in keys:
        v = d.get(k)
        if isinstance(v, str):
            t = tr(v)
            if t is not v:
                if out is None:
                    out = dict(d)
                out[k] = t
    return out if out is not None else d


_var_rev: dict[str, dict[str, str]] = {}  # nome da variável -> {mostrado: original}


def _tr_combo(widget, d):
    """Traduz os 'values' de uma Combobox e guarda o caminho de volta."""
    if not isinstance(d, dict):
        return d
    if d.get("textvariable") is not None:
        widget._i18n_var = str(d["textvariable"])
    v = d.get("values")
    if isinstance(v, (list, tuple)):
        rev, out = {}, []
        for x in v:
            t = tr(x, fragments=False) if isinstance(x, str) else x
            if t != x:
                rev[t] = x
            out.append(t)
        widget._i18n_rev = rev
        d = dict(d, values=out)
    name = getattr(widget, "_i18n_var", None)
    if name:
        _var_rev[name] = getattr(widget, "_i18n_rev", {})
    return d


def install(lang: str | None = None):
    """Escolhe o idioma e instala os ganchos no tkinter (uma vez só)."""
    global _lang, _installed
    _lang = lang or read_saved()
    _load_table(_lang)
    if _installed or _lang == DEFAULT:
        return
    _installed = True

    # opções de widgets, menus, canvas, diálogos de arquivo/cor (todos passam por Misc._options)
    orig_options = tk.Misc._options

    def _options(self, cnf, kw=None):
        if isinstance(self, ttk.Combobox):
            kw = _tr_combo(self, kw)
            cnf = _tr_combo(self, cnf)
        if isinstance(kw, dict):
            kw = _tr_dict(kw)
        if isinstance(cnf, dict):
            cnf = _tr_dict(cnf)
        return orig_options(self, cnf, kw)
    tk.Misc._options = _options

    # ttk usa o seu próprio formatador (Notebook.add, Treeview.heading/insert...)
    orig_fmt = ttk._format_optdict

    def _format_optdict(optdict, script=False, ignore=None):
        return orig_fmt(_tr_dict(optdict, ("text",)), script, ignore)
    ttk._format_optdict = _format_optdict

    # título das janelas
    orig_title = tk.Wm.wm_title

    def wm_title(self, string=None):
        return orig_title(self, tr(string) if isinstance(string, str) else string)
    tk.Wm.wm_title = wm_title
    tk.Wm.title = wm_title

    # variáveis (StringVar usada em rótulos): só tradução exata/modelo, sem trechos
    orig_set = tk.Variable.set

    def vset(self, value):
        self._i18n_pair = None
        if isinstance(value, str):
            shown = tr(value, fragments=False)
            if shown != value:
                self._i18n_pair = (shown, value)
                value = shown
        return orig_set(self, value)
    tk.Variable.set = vset

    # quem lê a variável de volta recebe o texto original (o código compara em português)
    orig_get = tk.StringVar.get

    def sget(self):
        value = orig_get(self)
        pair = getattr(self, "_i18n_pair", None)
        if pair and pair[0] == value:
            return pair[1]
        return _var_rev.get(str(self), {}).get(value, value)
    tk.StringVar.get = sget

    # listas suspensas: mostram a tradução, mas get() devolve o item original
    orig_combo_get = ttk.Combobox.get

    def cget_(self):
        value = orig_combo_get(self)
        return getattr(self, "_i18n_rev", {}).get(value, value)
    ttk.Combobox.get = cget_

    # células das tabelas (só tradução exata/modelo)
    def cells(kw):
        v = kw.get("values")
        if isinstance(v, (list, tuple)):
            kw["values"] = type(v)(tr(x, fragments=False) if isinstance(x, str) else x for x in v)                 if type(v) in (list, tuple) else v
        return kw
    orig_tinsert, orig_titem = ttk.Treeview.insert, ttk.Treeview.item

    def tinsert(self, parent, index, iid=None, **kw):
        return orig_tinsert(self, parent, index, iid, **cells(kw))

    def titem(self, item, option=None, **kw):
        return orig_titem(self, item, option, **cells(kw))
    ttk.Treeview.insert, ttk.Treeview.item = tinsert, titem

    # listas simples (Listbox): só tradução exata/modelo
    orig_linsert = tk.Listbox.insert

    def linsert(self, index, *elements):
        return orig_linsert(self, index, *(tr(e, fragments=False) if isinstance(e, str) else e for e in elements))
    tk.Listbox.insert = linsert

    # caixas de mensagem
    from tkinter import messagebox
    orig_show = messagebox._show

    def _show(title=None, message=None, *a, **kw):
        return orig_show(tr(title), tr(message), *a, **kw)
    messagebox._show = _show

    # saídas de texto marcadas (prévias): só widgets com _i18n = True
    orig_insert = tk.Text.insert

    def insert(self, index, chars, *args):
        if getattr(self, "_i18n", False) and isinstance(chars, str):
            chars = tr(chars)
        return orig_insert(self, index, chars, *args)
    tk.Text.insert = insert


def mark_output(widget):
    """Marca um tk.Text como saída de programa (e não conteúdo de arquivo) para ser traduzido."""
    widget._i18n = True
    return widget
