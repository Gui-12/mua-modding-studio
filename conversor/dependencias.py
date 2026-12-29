"""Programas e addons que o conversor usa: addon mua_igb (grava o IGB) e Blender (lê FBX e reduz malha pesada).

O addon vem na pasta mua_igb, na raiz do Studio; se ela faltar, vale o que estiver instalado no Blender. Só Python puro
dele é usado aqui, sem abrir o Blender. Os caminhos escolhidos ficam em conversor/settings.json."""
from __future__ import annotations

import atexit
import glob
import importlib
import importlib.util
import json
import os
import pickle
import shutil
import subprocess
import sys
import tempfile

from .modelo import ErroConversao, need

HERE = os.path.dirname(os.path.abspath(__file__))
AJUSTES = os.path.join(HERE, "settings.json")
DO_STUDIO = os.path.join(os.path.dirname(HERE), "mua_igb")      # cópia do addon que vem junto
_TEMP: str | None = None
_NW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ler_ajustes() -> dict:
    try:
        with open(AJUSTES, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def gravar_ajustes(**kw):
    d = ler_ajustes()
    d.update(kw)
    tmp = AJUSTES + ".tmp~"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, AJUSTES)


def pasta_temp() -> str:
    """Pasta para as texturas que o conversor gera (apagada pelo próprio conversor quando o programa fecha)."""
    global _TEMP
    if _TEMP is None or not os.path.isdir(_TEMP):
        _TEMP = tempfile.mkdtemp(prefix="muaconv_tex_")
        atexit.register(shutil.rmtree, _TEMP, True)
    return _TEMP


def achar_addon() -> str | None:
    """Pasta do addon mua_igb (a que tem export_core.py): a escolhida, a que vem com o Studio ou a do Blender."""
    base = os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender")
    cands = [ler_ajustes().get("addon", ""), DO_STUDIO]
    for v in sorted(glob.glob(os.path.join(glob.escape(base), "*")), reverse=True):
        cands += [os.path.join(v, "scripts", "addons", "mua_igb"), *glob.glob(os.path.join(glob.escape(v), "extensions", "*", "mua_igb"))]
    return next((c for c in cands if c and os.path.isfile(os.path.join(c, "export_core.py"))), None)


def pasta_do_addon(d: str) -> str | None:
    """A pasta do addon a partir da que a pessoa escolheu (ela mesma ou a de cima)."""
    return next((os.path.normpath(p) for p in (d, os.path.join(d, "mua_igb")) if os.path.isfile(os.path.join(p, "export_core.py"))), None)


def exe_do_blender(f: str) -> str | None:
    """O blender.exe a partir do que foi escolhido (o blender-launcher.exe fica na mesma pasta); None se não é o Blender."""
    p = os.path.join(os.path.dirname(f), "blender.exe")
    return os.path.normpath(p) if os.path.basename(f).lower().startswith("blender") and os.path.isfile(p) else None


def _blender_do_registro() -> str:
    """Programa que o Windows usa para abrir arquivos .blend."""
    try:
        import winreg
        tipo = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, ".blend")
        cmd = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT, tipo + r"\shell\open\command")
    except (ImportError, OSError):
        return ""
    return exe_do_blender(cmd.split('"')[1] if cmd.startswith('"') else cmd.split(" ")[0]) or ""


def achar_blender() -> str | None:
    """Ordem: o escolhido, variável BLENDER, PATH, o que abre .blend no Windows e as pastas de instalação comuns (e Steam)."""
    cands = [ler_ajustes().get("blender", ""), os.environ.get("BLENDER", ""), shutil.which("blender") or "", _blender_do_registro()]
    raizes = [os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")]
    raizes += [f"{u}:\\{p}" for u in "CDEFG" for p in ("Program Files", "Program Files (x86)", "SteamLibrary")]
    for raiz in dict.fromkeys(r for r in raizes if r and os.path.isdir(r)):
        cands += [os.path.join(raiz, "blender", "blender.exe"),
                  *sorted(glob.glob(os.path.join(glob.escape(raiz), "Blender Foundation", "Blender*", "blender.exe")), reverse=True),
                  os.path.join(raiz, "Steam", "steamapps", "common", "Blender", "blender.exe"),
                  os.path.join(raiz, "steamapps", "common", "Blender", "blender.exe")]
    return next((c for c in cands if c and os.path.isfile(c)), None)


def testar() -> tuple:
    """Usa os dois de verdade: (Blender, addon), cada um um texto ou o ErroConversao com o motivo."""
    try:
        r = rodar_blender("teste", {}, 120)
        need(r["vertices"] >= 8, "O Blender abriu, mas não leu o FBX de teste.")
        bl = f"funcionando (versão {r['versao']})"
    except ErroConversao as e:
        bl = e
    try:
        addon("export_core"), addon("mua_model"), addon("bind_axes")
        ad = "funcionando"
    except ErroConversao as e:
        ad = e
    except Exception as e:  # noqa: BLE001  addon de outra versão ou incompleto
        ad = ErroConversao(f"não abriu: {e}")
    return bl, ad


def addon(nome: str):
    """Módulo do addon (ex.: addon('export_core')). O pacote é carregado do lugar onde está, sem mexer no sys.path."""
    pasta = achar_addon()
    need(pasta, "Não achei o addon mua_igb (é ele que grava o arquivo .igb). Ele vem na pasta mua_igb do Studio: baixe o "
                "Studio de novo ou escolha a pasta em Ajuda > Integração com o Blender.")
    m = sys.modules.get("mua_igb")
    if m is None or os.path.normcase(os.path.dirname(getattr(m, "__file__", "") or "")) != os.path.normcase(pasta):
        for k in [k for k in sys.modules if k == "mua_igb" or k.startswith("mua_igb.")]:
            del sys.modules[k]
        spec = importlib.util.spec_from_file_location("mua_igb", os.path.join(pasta, "__init__.py"), submodule_search_locations=[pasta])
        m = importlib.util.module_from_spec(spec)
        sys.modules["mua_igb"] = m
        try:
            spec.loader.exec_module(m)
        except Exception:
            del sys.modules["mua_igb"]
            raise
    return importlib.import_module("mua_igb." + nome)


def rodar_blender(script: str, dados: dict, tempo: int = 900) -> dict:
    """Roda blender/<script>.py sem janela: recebe um dicionário e devolve outro (arquivos temporários nossos)."""
    exe = achar_blender()
    need(exe, "Este passo precisa do Blender (para abrir FBX ou reduzir a malha) e não achei o programa. Instale ou "
              "escolha o blender.exe em Ajuda > Integração com o Blender.")
    with tempfile.TemporaryDirectory(prefix="muaconv_") as tmp:
        ent, sai = os.path.join(tmp, "e.pkl"), os.path.join(tmp, "s.pkl")
        with open(ent, "wb") as f:
            pickle.dump(dados, f)
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}
        try:
            r = subprocess.run([exe, "-b", "--factory-startup", "--python-exit-code", "3", "--python",
                                os.path.join(HERE, "blender", script + ".py"), "--", ent, sai],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=tempo, creationflags=_NW, env=env)
        except subprocess.TimeoutExpired:
            raise ErroConversao("O Blender demorou demais e foi interrompido.") from None
        if not os.path.isfile(sai):
            fim = [x for x in (r.stdout + "\n" + r.stderr).splitlines() if x.strip()]
            erro = next((x for x in reversed(fim) if "Error" in x or "erro" in x.lower()), fim[-1] if fim else "")
            raise ErroConversao(f"O Blender não conseguiu ler o arquivo: {erro[:300]}")
        with open(sai, "rb") as f:
            return pickle.load(f)
