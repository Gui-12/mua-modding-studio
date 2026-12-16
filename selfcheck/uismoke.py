"""Inspeção automática de janelas: abre a janela no tamanho de uma tela pequena e procura os defeitos mais comuns.

`inspect(factory, size, scale, theme) -> list[str]` abre `factory(root)` (devolve o Toplevel) e devolve os problemas:
 - exceção ao abrir ou durante a primeira atualização;
 - texto cortado: widget com texto cuja largura pedida é maior que a recebida;
 - widget com texto passando da borda de baixo da janela;
 - janela sem Esc (nenhum bind) ou sem tamanho mínimo.
É uma heurística: serve para pegar regressões e os cortes clássicos, não substitui olhar a tela."""
from __future__ import annotations

import tkinter as tk
import traceback

_TEXT_CLASSES = ("Label", "Button", "Checkbutton", "Radiobutton", "CTkButton", "CTkLabel", "CTkCheckBox", "CTkRadioButton")


def _walk(w):
    yield w
    for c in w.winfo_children():
        yield from _walk(c)


def _text(w) -> str:
    try:
        return str(w.cget("text") or "")
    except (tk.TclError, ValueError, AttributeError):
        return ""


def _wrapping(w) -> bool:
    try:
        return int(str(w.cget("wraplength")) or 0) > 0
    except (tk.TclError, ValueError, AttributeError):
        return False


def _is_text_widget(w) -> bool:
    return any(c.__name__ in _TEXT_CLASSES for c in type(w).__mro__)


def _in_canvas(w) -> bool:
    """Dentro de uma área rolável (Canvas): o que passa da borda ali é alcançado rolando."""
    p = w.master
    while p is not None:
        if isinstance(p, tk.Canvas):
            return True
        p = getattr(p, "master", None)
    return False


def _check(root, factory, size) -> list[str]:
    """Abre `factory(root)` sobre uma raiz já pronta, confere a janela e a fecha."""
    issues: list[str] = []
    caught: list[str] = []
    saved_hook = tk.Tk.report_callback_exception
    tk.Tk.report_callback_exception = lambda self, t, e, tb: caught.append(f"{t.__name__}: {e}")
    win = None
    try:
        try:
            win = factory(root)
            w, h = size
            win.geometry(f"{w}x{h}+0+0")
            for _ in range(3):
                root.update()
                root.update_idletasks()
        except Exception as e:  # noqa: BLE001
            issues.append(f"exceção ao abrir: {type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}")
            return issues
        issues += [f"exceção em callback: {c}" for c in caught]
        wh = win.winfo_height()
        top = win.winfo_rooty()
        for w_ in _walk(win):
            txt = _text(w_)
            if not txt or not _is_text_widget(w_):
                continue
            if any(c.__module__.startswith("customtkinter") for c in type(w_.master).__mro__):
                continue  # o rótulo interno de um widget CTk: quem reporta é o próprio widget
            short = txt.replace("\n", " ")[:40]
            if not w_.winfo_ismapped():
                par = w_.master
                if w_.winfo_manager() and par is not None and par.winfo_ismapped() and not _in_canvas(w_):
                    issues.append(f"sem espaço na janela (fora da borda de baixo): {type(w_).__name__} '{short}'")
                continue
            if not _wrapping(w_) and w_.winfo_width() + 2 < w_.winfo_reqwidth():
                issues.append(f"texto cortado: {type(w_).__name__} '{short}' ({w_.winfo_width()} < {w_.winfo_reqwidth()} px)")
            if w_.winfo_rooty() + w_.winfo_height() > top + wh + 2 and not _in_canvas(w_):
                issues.append(f"passa da borda de baixo: {type(w_).__name__} '{short}'")
        if not win.bind("<Escape>"):
            issues.append("Esc não fecha a janela (sem bind de <Escape>)")
        if win.minsize()[1] <= 1:  # sem minsize o Tk deixa (1..120, 1): só a largura da barra de título
            issues.append("sem tamanho mínimo (minsize)")
        return issues
    finally:
        tk.Tk.report_callback_exception = saved_hook
        try:
            if win is not None and win.winfo_exists():
                win.destroy()
            root.update()
        except tk.TclError:
            pass


def inspect_all(factories: list, size=(1366, 768), scale=1.25, theme: str | None = "dark") -> list[str]:
    """Como `inspect`, para várias janelas na MESMA raiz (ícones do tema não sobrevivem a trocar de raiz).
    factories = [(nome, factory), ...]; com mais de um, cada problema vem com o prefixo [nome]."""
    ctk = th = orig_mode = None
    if theme is not None:
        import theme as th_
        th = th_
        ctk = th.ctk
        root = ctk.CTk()
        th.setup(root)
        orig_mode = th.MODE
        if th.MODE != theme:
            th.switch_mode(root, theme)
        try:
            ctk.set_widget_scaling(scale)
        except Exception:
            pass
    else:
        root = tk.Tk()
    root.withdraw()
    out: list[str] = []
    try:
        for name, factory in factories:
            found = _check(root, factory, size)
            out += [(f"[{name}] " if len(factories) > 1 else "") + i for i in found]
        return out
    finally:
        try:
            for job in root.tk.call("after", "info"):
                root.after_cancel(job)
        except Exception:
            pass
        try:
            if th is not None and orig_mode and th.MODE != orig_mode:
                th.switch_mode(root, orig_mode)
            if ctk is not None:
                ctk.set_widget_scaling(1.0)
            root.destroy()
        except Exception:
            pass


def inspect(factory, size=(1366, 768), scale=1.25, theme: str | None = "dark") -> list[str]:
    return inspect_all([("", factory)], size, scale, theme)


def run_isolated(target: str, theme: str = "dark", timeout: int = 120) -> list[str]:
    """Roda `inspect` num processo novo (o tema claro e o escuro não convivem bem no mesmo processo).
    target = "selfcheck.test_ui_x:factory". Devolve a lista de problemas (ou o erro do processo como problema)."""
    import json
    import os
    import subprocess
    import sys
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    targets = [t.strip() for t in target.split(",") if t.strip()]  # vários alvos na mesma raiz: "mod:f1,mod:f2"
    code = ("import sys, json, importlib; sys.path.insert(0, %r); from selfcheck import uismoke\n"
            "fs = []\n"
            "for t in %r:\n"
            "    mod, fn = t.split(':'); fs.append((fn, getattr(importlib.import_module(mod), fn)))\n"
            "print('@@' + json.dumps(uismoke.inspect_all(fs, theme=%r)))" % (here, targets, theme))
    try:
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=here, timeout=timeout)
    except subprocess.TimeoutExpired:
        return [f"o processo de inspeção passou de {timeout}s"]
    for line in p.stdout.splitlines()[::-1]:
        if line.startswith("@@"):
            return json.loads(line[2:])
    return [f"o processo de inspeção falhou: {(p.stderr or p.stdout).strip()[-300:]}"]
