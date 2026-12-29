"""Ferramenta de idiomas do MUA Studio (para quem traduz; não precisa saber programar).

O texto original do programa é português (pt-BR). Cada idioma é um arquivo lang/<código>.json:

    {"_meta": {"code": "en", "name": "English", ...},
     "strings": {"Salvar": "Save", "Abrir {} arquivos": "Open {} files"}}

A chave é o texto EXATO em português que aparece na tela; "{}" marca onde o programa insere um valor
(a tradução precisa ter o mesmo número de "{}"). O que não estiver no arquivo continua em português.

Uso (na pasta do MUA Studio):

    python check_lang.py --new de "Deutsch"   cria lang/de.json vazio
    python check_lang.py en                   confere lang/en.json (placeholders, vazios) e mostra o quanto falta
    python check_lang.py en --todo            grava lang/_todo_en.json com os textos ainda sem tradução
                                              (preencha os valores — à mão ou numa IA — e volte aqui)
    python check_lang.py en --merge           junta o que foi preenchido em _todo_en.json no lang/en.json
    python check_lang.py en --orphans         lista chaves do arquivo que não aparecem mais no código
"""
from __future__ import annotations

import ast
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LANG_DIR = os.path.join(HERE, "lang")
SKIP_DIRS = {"mua_igb", "vendor", "backups", "cache", "__pycache__", "lang", "docs", "historico", "compilados", "criados",
             "excluidos", "herostat_guardados", ".git", "MUAStudio_backups_visual"}
UI_KEYWORDS = {"text", "title", "label", "message", "detail", "placeholder", "tip", "description"}
UI_CALLS = {"showinfo", "showwarning", "showerror", "askyesno", "askokcancel", "askretrycancel", "askquestion",
            "askyesnocancel", "tooltip", "toast", "title", "wm_title"}
PT_WORDS = {"não", "para", "com", "uma", "que", "dos", "das", "pelo", "pela", "seu", "sua", "mais", "ou", "por", "ao",
            "ser", "foi", "está", "são", "ainda", "sem", "este", "esta", "isso", "aqui", "tudo", "nenhum", "nenhuma",
            "escolha", "abrir", "salvar", "fechar", "arquivo", "arquivos", "pasta", "personagem"}
ACCENT = re.compile(r"[áàâãéêíóôõúçÁÀÂÃÉÊÍÓÔÕÚÇ]")
IDENT = re.compile(r"^[A-Za-z0-9_.\-/\\:*%$@#<>=+\[\]()]+$")


def _path(code: str) -> str:
    return os.path.join(LANG_DIR, code + ".json")


def load(code: str) -> tuple[dict, dict]:
    with open(_path(code), encoding="utf-8") as f:
        data = json.load(f)
    return data.get("_meta", {}), data.get("strings", {})


def save(code: str, meta: dict, strings: dict):
    with open(_path(code), "w", encoding="utf-8") as f:
        json.dump({"_meta": meta, "strings": strings}, f, ensure_ascii=False, indent=1)
        f.write("\n")


def py_files():
    for dirpath, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in files:
            if fn.endswith(".py") and fn != "check_lang.py" and not fn.startswith("lang_"):
                yield os.path.join(dirpath, fn)


def _is_text(s: str) -> bool:
    s = s.strip()
    if len(s) < 2 or not re.search(r"[A-Za-zÀ-ÿ]{2}", s):
        return False
    if IDENT.match(s) and " " not in s and not s[0].isupper():
        return False
    return True


def _looks_pt(s: str) -> bool:
    if ACCENT.search(s):
        return True
    words = re.findall(r"[a-zà-ÿ]+", s.lower())
    return len(words) >= 2 and any(w in PT_WORDS for w in words)


def collect(fstr: dict | None = None) -> tuple[set[str], set[str]]:
    """(textos de interface prováveis, todos os textos literais do código)."""
    ui: set[str] = set()
    allc: set[str] = set()
    fstr = {} if fstr is None else fstr
    for path in py_files():
        try:
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
        except (OSError, SyntaxError):
            continue
        doc_ids = set()
        for n in ast.walk(tree):
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body:
                b = n.body[0]
                if isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant) and isinstance(b.value.value, str):
                    doc_ids.add(id(b.value))
        for n in ast.walk(tree):  # pedaços de f-string e de textos concatenados não são textos completos
            if isinstance(n, ast.JoinedStr):
                doc_ids.update(id(v) for v in ast.walk(n) if isinstance(v, ast.Constant))
        for n in ast.walk(tree):
            if isinstance(n, ast.JoinedStr):
                tpl = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in n.values)
                lit = tpl.replace("{}", "")
                if _is_text(lit) and _looks_pt(lit):
                    fstr.setdefault(tpl, os.path.relpath(path, HERE))
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc_ids:
                allc.add(n.value)
                if _is_text(n.value) and _looks_pt(n.value):
                    ui.add(n.value)
            if isinstance(n, ast.Call):
                fn = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                for kw in n.keywords:
                    if kw.arg in UI_KEYWORDS and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        if _is_text(kw.value.value):
                            ui.add(kw.value.value)
                if fn in UI_CALLS:
                    for a in n.args[:3]:
                        if isinstance(a, ast.Constant) and isinstance(a.value, str) and _is_text(a.value):
                            ui.add(a.value)
    return ui, allc


def covered(s: str, table: dict) -> bool:
    """O programa traduz este texto? Usa o mesmo motor do i18n (exato, modelo com '{}', pedaços e fragmentos)."""
    import i18n
    return i18n.tr(s) != s or s in table or s.strip() in table


def problems(strings: dict) -> list[str]:
    out = []
    for k, v in strings.items():
        if not isinstance(v, str) or not v.strip():
            out.append(f"vazio: {k!r}")
        elif k.count("{}") != v.count("{}"):
            out.append(f"'{{}}' diferente ({k.count('{}')} x {v.count('{}')}): {k!r} -> {v!r}")
        elif k.count("\n") != v.count("\n"):
            out.append(f"quebras de linha diferentes ({k.count(chr(10))} x {v.count(chr(10))}): {k!r}")
    return out


def cmd_new(code: str, name: str):
    os.makedirs(LANG_DIR, exist_ok=True)
    if os.path.exists(_path(code)):
        sys.exit(f"lang/{code}.json já existe.")
    save(code, {"code": code, "name": name, "base": "pt-BR"}, {})
    print(f"Criado lang/{code}.json. Agora: python check_lang.py {code} --todo")


def main(argv: list[str]):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return
    if argv[0] == "--new":
        if len(argv) < 2:
            sys.exit('Uso: python check_lang.py --new <código> "<nome do idioma>"')
        return cmd_new(argv[1], argv[2] if len(argv) > 2 else argv[1])
    code, flags = argv[0], set(argv[1:])
    if not os.path.isfile(_path(code)):
        sys.exit(f"lang/{code}.json não existe. Crie com: python check_lang.py --new {code} \"Nome\"")
    meta, strings = load(code)
    todo_path = os.path.join(LANG_DIR, f"_todo_{code}.json")

    if "--merge" in flags:
        if not os.path.isfile(todo_path):
            sys.exit("Rode antes: python check_lang.py %s --todo" % code)
        with open(todo_path, encoding="utf-8") as f:
            filled = {k: v for k, v in json.load(f).items() if isinstance(v, str) and v.strip()}
        bad = problems(filled)
        good = {k: v for k, v in filled.items() if k.count("{}") == v.count("{}") and k.count("\n") == v.count("\n")}
        strings.update(good)
        save(code, meta, strings)
        print(f"{len(good)} tradução(ões) juntadas em lang/{code}.json; {len(filled) - len(good)} recusadas.")
        for b in bad:
            print("  -", b)
        return

    sys.path.insert(0, HERE)
    import i18n
    i18n._lang = code
    i18n._load_table(code)
    fs: dict = {}
    ui, allc = collect(fs)
    ui |= {t for t in fs if not covered(t.replace('{}', '0'), strings)}  # f-strings viram modelos com {}
    missing_set = {s for s in ui if not covered(s, strings)}
    # textos traduzidos só em parte: sobra português em algum pedaço (linha, coluna, frase)
    for s in ui - missing_set:
        out = i18n.tr(s.replace("{}", "0")) if "{}" in s else i18n.tr(s)
        if _looks_pt(out) and i18n.tr(s) != s or (_looks_pt(out) and "{}" in s):
            for piece in i18n._SPLIT.split(s)[::2]:
                p2 = piece.strip()
                if _is_text(p2) and _looks_pt(p2) and (i18n.tr(p2) == p2 or _looks_pt(i18n.tr(p2.replace("{}", "0")))):
                    missing_set.add(p2)
    missing = sorted(missing_set)
    print(f"lang/{code}.json: {len(strings)} traduções · {len(ui)} textos de interface encontrados no código · "
          f"{len(missing)} sem tradução")
    errs = problems(strings)
    for e in errs:
        print("  PROBLEMA", e)
    if "--orphans" in flags:
        orph = sorted(k for k in strings if "{}" not in k and k not in allc and k.strip() not in allc)
        print(f"\n{len(orph)} chave(s) que não aparecem como texto literal no código (podem ser montadas em pedaços):")
        for k in orph[:200]:
            print("  ", repr(k))
    if "--todo" in flags:
        old = {}
        if os.path.isfile(todo_path):
            with open(todo_path, encoding="utf-8") as f:
                old = json.load(f)
        with open(todo_path, "w", encoding="utf-8") as f:
            json.dump({k: old.get(k, "") for k in missing}, f, ensure_ascii=False, indent=1)
            f.write("\n")
        print(f"\nGravado {os.path.relpath(todo_path, HERE)} com {len(missing)} texto(s). Preencha os valores vazios e rode:"
              f"\n  python check_lang.py {code} --merge")
    elif missing:
        print("\nExemplos sem tradução (use --todo para a lista completa):")
        for s in missing[:12]:
            print("  ", repr(s))
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
