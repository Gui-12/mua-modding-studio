"""Primeiro uso do MUA Studio: achar/validar a pasta do jogo, checar dependências e um assistente curto.

A parte lógica (validate_game_root, resolve_game_root, check_dependencies, install_pillow_numpy) não usa tela e é
testada pelo selfcheck. O assistente (SetupWizard) só aparece quando nenhuma pasta de jogo é encontrada."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tkinter as tk
from tkinter import filedialog, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_PATH = os.path.join(HERE, "settings.json")


def read_settings(path: str = SETTINGS_PATH) -> dict:
    """settings.json como dicionário; ausente, vazio ou inválido vira {} (o assistente abre em vez de quebrar)."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def validate_game_root(path: str) -> str | None:
    """None se a pasta parece um jogo (tem data/ e packages/); senão a mensagem do problema."""
    if not path or not path.strip():
        return "Escolha a pasta do jogo."
    if not os.path.isdir(path):
        return "Essa pasta não existe."
    faltam = [d for d in ("data", "packages") if not os.path.isdir(os.path.join(path, d))]
    if faltam:
        return "Não parece a pasta do jogo: falta " + " e ".join(f"'{d}'" for d in faltam) + " dentro dela."
    return None


def resolve_game_root(argv: list[str], settings: dict, app_dir: str) -> str | None:
    """Ordem: argumento da linha de comando -> pasta salva em settings -> subindo a partir da pasta do programa."""
    import project as pj
    if len(argv) > 1:
        found = pj.find_game_root(argv[1])
        if found:
            return found
    saved = settings.get("game_root") if isinstance(settings, dict) else None
    if isinstance(saved, str) and validate_game_root(saved) is None:
        return os.path.abspath(saved)
    return pj.find_game_root(app_dir)


def check_dependencies() -> dict[str, bool]:
    def has(mod: str) -> bool:
        try:
            return importlib.util.find_spec(mod) is not None
        except (ImportError, ValueError):
            return False
    return {"python": sys.version_info >= (3, 10), "tkinter": has("tkinter"), "PIL": has("PIL"), "numpy": has("numpy")}


def install_pillow_numpy() -> tuple[bool, str]:
    """Mesma instalação que o 'Install dependencies.bat' faz. Devolve (deu certo, últimas linhas da saída)."""
    try:
        p = subprocess.run([sys.executable, "-m", "pip", "install", "--user", "pillow", "numpy"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    except Exception as e:  # noqa: BLE001
        return False, str(e)
    out = ((p.stdout or "") + (p.stderr or "")).strip().splitlines()
    return p.returncode == 0, "\n".join(out[-4:])


class SetupWizard(tk.Toplevel):
    """Uma tela: pasta do jogo, dependências, idioma e tema. `result` = pasta escolhida (None se cancelou)."""

    def __init__(self, parent=None):
        import theme as th
        import i18n
        super().__init__(parent)
        self.result: str | None = None
        self._th, self._i18n = th, i18n
        self.title("Bem-vindo ao MUA Studio")
        self.configure(bg=th.BG)
        pad = th.px(16)
        tk.Label(self, text="Vamos começar", bg=th.BG, fg=th.STRONG, font=th.UI_B, anchor="w").pack(fill="x", padx=pad, pady=(pad, 2))
        tk.Label(self, text="Escolha a pasta do jogo (a que tem as pastas data e packages).", bg=th.BG, fg=th.DIM,
                 font=th.UI, anchor="w").pack(fill="x", padx=pad)
        row = tk.Frame(self, bg=th.BG)
        row.pack(fill="x", padx=pad, pady=(th.px(8), 0))
        self.game_var = tk.StringVar()
        ttk.Entry(row, textvariable=self.game_var, width=60).pack(side="left", fill="x", expand=True)
        th.Button(row, text="Procurar...", command=self._browse).pack(side="left", padx=(8, 0))
        self.msg = tk.Label(self, text="", bg=th.BG, fg=th.ERR, font=th.UI_S, anchor="w")
        self.msg.pack(fill="x", padx=pad)
        self.deps = tk.Label(self, text="", bg=th.BG, fg=th.FG, font=th.UI_S, anchor="w", justify="left")
        self.deps.pack(fill="x", padx=pad, pady=(th.px(8), 0))
        self.install_btn = th.Button(self, text="Instalar Pillow e numpy", command=self._install)
        opts = tk.Frame(self, bg=th.BG)
        opts.pack(fill="x", padx=pad, pady=(th.px(10), 0))
        self.lang_var = tk.StringVar(value=i18n.current())
        self.theme_var = tk.StringVar(value=th.MODE)
        for label, var, values in (("Idioma", self.lang_var, i18n.LANGS), ("Tema", self.theme_var, th.MODES)):
            tk.Label(opts, text=label, bg=th.BG, fg=th.DIM, font=th.UI).pack(side="left")
            ttk.Combobox(opts, textvariable=var, values=[c for c, _n in values], width=8, state="readonly").pack(side="left", padx=(6, 16))
        tk.Label(self, text="Idioma e tema valem a partir da próxima abertura.", bg=th.BG, fg=th.FAINT, font=th.UI_S,
                 anchor="w").pack(fill="x", padx=pad, pady=(4, 0))
        bar = tk.Frame(self, bg=th.BG)
        bar.pack(fill="x", padx=pad, pady=pad)
        th.Button(bar, text="Começar", command=self.ok, style="Accent.TButton").pack(side="right")
        th.Button(bar, text="Cancelar", command=self.cancel).pack(side="right", padx=8)
        self.bind("<Escape>", lambda e: self.cancel())
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self._show_deps()
        self.update_idletasks()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{(sh - h) // 3}")

    def _browse(self):
        p = filedialog.askdirectory(parent=self, title="Pasta do jogo")
        if p:
            self.game_var.set(os.path.normpath(p))
            self.msg.configure(text="")

    def _show_deps(self):
        d = self.deps_state = check_dependencies()
        mark = lambda ok: "✔" if ok else "✖"  # noqa: E731
        self.deps.configure(text=(f"{mark(d['python'])} Python 3.10+   {mark(d['tkinter'])} tkinter   "
                                  f"{mark(d['PIL'])} Pillow   {mark(d['numpy'])} numpy   (Pillow e numpy: só para a Galeria)"))
        if not (d["PIL"] and d["numpy"]):
            self.install_btn.pack(anchor="w", padx=self._th.px(16), pady=(4, 0))
        else:
            self.install_btn.pack_forget()

    def _install(self):
        self.msg.configure(text="Instalando... (pode levar um minuto)", fg=self._th.DIM)
        self.update_idletasks()
        ok, out = install_pillow_numpy()
        self.msg.configure(text="Instalado." if ok else "Não foi possível instalar: " + out, fg=self._th.OK if ok else self._th.ERR)
        self._show_deps()

    def ok(self):
        path = self.game_var.get().strip()
        problem = validate_game_root(path)
        if problem:
            self.msg.configure(text=problem, fg=self._th.ERR)
            return
        import project as pj
        root = pj.find_game_root(path) or path
        self._th.set_setting("game_root", root)
        if self.lang_var.get() != self._i18n.current():
            self._i18n.save(self.lang_var.get())
        if self.theme_var.get() != self._th.MODE:
            self._th.save_mode(self.theme_var.get())
        self.result = root
        self.destroy()

    def cancel(self):
        self.result = None
        self.destroy()


def run_wizard(parent=None) -> str | None:
    """Mostra o assistente (criando uma janela raiz escondida se preciso) e devolve a pasta escolhida."""
    import theme as th
    own = parent is None
    if own:
        parent = th.ctk.CTk()
        th.setup(parent)
        parent.withdraw()
    w = SetupWizard(parent)
    w.grab_set()
    parent.wait_window(w)
    result = w.result
    if own:
        parent.destroy()
    return result
