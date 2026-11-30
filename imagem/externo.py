"""Abrir a imagem no PhotoCraft (editor completo, github.com/storytold/photocraft) e trazer de volta o que for salvo lá.

O editor grava um .psd, abre no PhotoCraft e fica olhando o arquivo: quando o PhotoCraft salva (Ctrl+S), pergunta se
traz as mudanças para cá (vira um passo do histórico, dá para desfazer).
O PhotoCraft não vem junto: o usuário instala (instalador .msi ou zip portátil) e o caminho fica no settings.json.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox

import theme as th

from . import psd

RELEASES = "https://github.com/storytold/photocraft/releases/latest"
HERE = os.path.dirname(os.path.abspath(__file__))
SWAP_DIR = os.path.join(HERE, "troca")  # cópias .psd enviadas ao PhotoCraft (não some com limpeza do Temp)


def candidates() -> list[str]:
    out = []
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramW6432"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base:
            out.append(os.path.join(base, "ArtCraft", "PhotoCraft", "photocraft.exe"))
            out.append(os.path.join(base, "PhotoCraft", "photocraft.exe"))
    w = shutil.which("photocraft")
    if w:
        out.append(w)
    return out


def find(cfg: dict) -> str | None:
    p = cfg.get("photocraft")
    if p and os.path.isfile(p):
        return p
    for c in candidates():
        if os.path.isfile(c):
            return c
    return None


def ask_location(editor) -> str | None:
    """Janela 'PhotoCraft não encontrado': localizar o .exe ou abrir a página de download."""
    win = tk.Toplevel(editor)
    win.title("PhotoCraft")
    win.configure(bg=th.BG)
    win.transient(editor)
    win.resizable(False, False)
    res = {"path": None}
    tk.Label(win, text="PhotoCraft não encontrado", font=th.UI_B, bg=th.BG, fg=th.STRONG).pack(anchor="w", padx=16, pady=(14, 4))
    tk.Label(win, text="O PhotoCraft é um editor completo e gratuito (código aberto). Instale pelo .msi ou use o zip portátil "
                       "da página de versões (arquivo 'windows-x64'), depois indique o photocraft.exe aqui.\n\n"
                       "Fica guardado: da próxima vez abre direto.",
             font=th.UI_S, bg=th.BG, fg=th.FG, justify="left", wraplength=th.px(420)).pack(anchor="w", padx=16)
    bar = tk.Frame(win, bg=th.BG)
    bar.pack(fill="x", padx=16, pady=14)

    def locate():
        p = filedialog.askopenfilename(parent=win, title="Onde está o photocraft.exe?",
                                       filetypes=[("PhotoCraft", "photocraft.exe"), ("Programas", "*.exe")])
        if p:
            res["path"] = p
            win.destroy()
    th.Button(bar, text="Localizar photocraft.exe...", style="Accent.TButton", command=locate).pack(side="left")
    th.Button(bar, text="Abrir página de download", command=lambda: webbrowser.open(RELEASES)).pack(side="left", padx=8)
    th.Button(bar, text="Cancelar", command=win.destroy).pack(side="right")
    win.update_idletasks()
    win.geometry(f"+{editor.winfo_rootx() + th.px(240)}+{editor.winfo_rooty() + th.px(120)}")
    win.grab_set()
    editor.wait_window(win)
    return res["path"]


def _swap_path(title: str) -> str:
    os.makedirs(SWAP_DIR, exist_ok=True)
    base = re.sub(r'[<>:"/\\|?*]+', "_", os.path.splitext(title or "imagem")[0]).strip() or "imagem"
    return os.path.join(SWAP_DIR, base + ".psd")


def open_in_photocraft(editor):
    editor.finish_pending()
    exe = find(editor.cfg)
    if not exe:
        exe = ask_location(editor)
        if not exe:
            return
    editor.cfg["photocraft"] = exe
    from .ui import save_settings
    save_settings(editor.cfg)
    # arquivo já salvo e sem mudanças: abre ele mesmo; senão manda uma cópia (nunca sobrescreve o arquivo do usuário sem pedir)
    if editor.path and not editor.dirty and editor.path.lower().endswith(".psd"):
        path = editor.path
    else:
        path = _swap_path(editor.doc_title)
        try:
            data = psd.write_psd(editor.doc, editor.get_comp())
            with open(path, "wb") as f:
                f.write(data)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("PhotoCraft", f"Não consegui preparar o arquivo: {e}", parent=editor)
    try:
        subprocess.Popen([exe, "--", path], cwd=os.path.dirname(exe), close_fds=True)
    except OSError as e:
        editor.cfg.pop("photocraft", None)
        return messagebox.showerror("PhotoCraft", f"Não consegui abrir o PhotoCraft ({exe}):\n{e}", parent=editor)
    Watch(editor, path)
    editor.status(f"Aberto no PhotoCraft: {path}. Salve lá (Ctrl+S) e as mudanças podem voltar para cá.")


class Watch:
    """Fica de olho no .psd enquanto o editor estiver aberto; a cada salvamento oferece trazer de volta."""

    def __init__(self, editor, path):
        self.tab = editor._tab_id
        old = editor._pc_watches.get(self.tab)
        if old is not None:
            old.stop()
        editor._pc_watches[self.tab] = self
        self.ed, self.path = editor, path
        self.sig = self._sig()
        self.pending = None
        self.asking = False
        self.job = editor.after(1500, self.tick)

    def _sig(self):
        try:
            st = os.stat(self.path)
            return st.st_mtime_ns, st.st_size
        except OSError:
            return None

    def stop(self):
        try:
            self.ed.after_cancel(self.job)
        except Exception:
            pass

    def tick(self):
        try:
            if not self.ed.winfo_exists():
                return
        except tk.TclError:
            return
        s = self._sig()
        if s and s != self.sig and not self.asking:
            if self.pending == s:  # igual em duas leituras seguidas: o PhotoCraft terminou de gravar
                self.sig = s
                self.pending = None
                self.offer()
            else:
                self.pending = s
        self.job = self.ed.after(1500, self.tick)

    def offer(self):
        self.asking = True
        try:
            if not self.ed.goto_tab_id(self.tab):  # a aba foi fechada
                return self.stop()
            if not messagebox.askyesno("PhotoCraft", f"O PhotoCraft salvou {os.path.basename(self.path)}.\n\n"
                                       "Trazer as mudanças para cá? (vira um passo do histórico: Ctrl+Z desfaz)", parent=self.ed):
                return
            try:
                with open(self.path, "rb") as f:
                    doc = psd.read_psd(f.read())
            except Exception as e:  # noqa: BLE001
                return messagebox.showerror("PhotoCraft", f"Não consegui ler o arquivo salvo pelo PhotoCraft: {e}", parent=self.ed)
            self.ed.replace_doc(doc, "Editado no PhotoCraft")
        finally:
            self.asking = False
