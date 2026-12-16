"""Registro local de erros do MUA Studio.

Qualquer exceção não tratada (thread principal, threads secundárias, callbacks do Tk) vira um relatório
legível gravado em logs/AAAA-MM-DD.log e, se `show` foi dado, uma caixa para o usuário. Nada é enviado
pela rede; o perfil do usuário é trocado por %USERPROFILE% no relatório.
Este módulo nunca pode derrubar o programa: qualquer falha interna cai em stderr."""
from __future__ import annotations

import datetime
import os
import platform
import re
import sys
import threading
import time
import tkinter
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(HERE, "logs")
KEEP_DAYS = 14
MAX_BYTES = 1024 * 1024
THROTTLE_SECONDS = 5.0


def _read_version() -> str:
    try:
        with open(os.path.join(HERE, "README.md"), encoding="utf-8") as f:
            m = re.search(r"Version\s+(\d+(?:\.\d+)+)", f.read(4000))
        return m.group(1) if m else "dev"
    except Exception:
        return "dev"


APP_VERSION = _read_version()

_app_name = "MUA Studio"
_get_context = None
_show = None
_busy = False
_last: dict[tuple, float] = {}


def redact(text: str) -> str:
    """Troca a pasta do perfil do usuário (com / ou \\, sem diferenciar maiúsculas) por %USERPROFILE%."""
    home = os.path.expanduser("~")
    parts = [p for p in re.split(r"[\\/]+", home) if p]
    if not parts:
        return text
    pattern = r"[\\/]+".join(re.escape(p) for p in parts)
    return re.sub(pattern, lambda m: "%USERPROFILE%", text, flags=re.I)


def build_report(exc_type, exc, tb, context: str = "") -> str:
    lines = [
        f"{_app_name} {APP_VERSION}",
        f"Python {sys.version.split()[0]} · {platform.platform()}",
        f"Quando: {datetime.datetime.now().isoformat(timespec='seconds')}",
    ]
    if context:
        lines.append(f"Onde: {context}")
    lines += ["", "".join(traceback.format_exception(exc_type, exc, tb)).rstrip()]
    return redact("\n".join(lines))


def _rotate(log_dir: str):
    limit = datetime.date.today() - datetime.timedelta(days=KEEP_DAYS)
    for name in os.listdir(log_dir):
        m = re.match(r"(\d{4}-\d{2}-\d{2})(?:\.\d+)?\.log$", name)
        if not m:
            continue
        try:
            if datetime.date.fromisoformat(m.group(1)) < limit:
                os.remove(os.path.join(log_dir, name))
        except Exception:
            pass


def write_log(report: str, log_dir: str = LOG_DIR) -> str | None:
    """Acrescenta o relatório ao log do dia. Devolve o caminho ou None se não conseguiu (nunca levanta)."""
    try:
        os.makedirs(log_dir, exist_ok=True)
        _rotate(log_dir)
        today = datetime.date.today().isoformat()
        path = os.path.join(log_dir, today + ".log")
        if os.path.isfile(path) and os.path.getsize(path) > MAX_BYTES:
            os.replace(path, os.path.join(log_dir, today + ".1.log"))
        with open(path, "a", encoding="utf-8") as f:
            f.write(report + "\n" + "-" * 60 + "\n")
        return path
    except Exception:
        return None


def _signature(exc_type, exc, tb) -> tuple:
    last = traceback.extract_tb(tb)[-1] if tb else None
    return (getattr(exc_type, "__name__", str(exc_type)), str(exc),
            (last.filename, last.lineno) if last else None)


def handle(exc_type, exc, tb) -> None:
    """Ponto único de tratamento (sys.excepthook). Não propaga nenhuma exceção."""
    global _busy
    if _busy:
        return
    _busy = True
    try:
        try:
            context = _get_context() if _get_context else ""
        except Exception:
            context = ""
        report = build_report(exc_type, exc, tb, context or "")
        path = write_log(report, LOG_DIR)
        sig = _signature(exc_type, exc, tb)
        now = time.monotonic()
        if now - _last.get(sig, -1e9) < THROTTLE_SECONDS:
            return
        _last[sig] = now
        if _show:
            try:
                _show(report, path)
            except BaseException:
                print("crashlog: falha ao mostrar o erro\n" + report, file=sys.stderr)
        else:
            print(report, file=sys.stderr)
    except BaseException:
        try:
            traceback.print_exception(exc_type, exc, tb)
        except BaseException:
            pass
    finally:
        _busy = False


def log_exception(context: str, exc: BaseException) -> str | None:
    """Para erros que o módulo já mostra ao usuário (caixa de aviso) mas que o desenvolvedor também precisa ver:
    grava o relatório no log com o contexto. Nunca levanta; devolve o caminho do log ou None."""
    try:
        return write_log(build_report(type(exc), exc, exc.__traceback__, context), LOG_DIR)
    except BaseException:
        return None


def _thread_hook(args) -> None:
    handle(args.exc_type, args.exc_value, args.exc_traceback)


def _tk_hook(self, exc_type, exc, tb) -> None:
    handle(exc_type, exc, tb)


def install(app_name: str, get_context=None, show=None) -> None:
    """Liga os três ganchos de erro. `show(report, log_path)` mostra a caixa ao usuário."""
    global _app_name, _get_context, _show
    _app_name, _get_context, _show = app_name, get_context, show
    sys.excepthook = handle
    threading.excepthook = _thread_hook
    tkinter.Tk.report_callback_exception = _tk_hook


def _reset_for_tests() -> None:
    global _busy
    _busy = False
    _last.clear()
