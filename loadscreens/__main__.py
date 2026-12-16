"""Loadscreens sem abrir o MUA Studio:  python -m loadscreens [pasta do jogo]  (a partir de tools/MUAStudio)."""
from __future__ import annotations

import os
import sys
from tkinter import filedialog

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # tools/MUAStudio
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import i18n  # noqa: E402
i18n.install()  # idioma salvo no settings.json; antes de qualquer widget
import theme as th  # noqa: E402
import crashlog_ui  # noqa: E402
import project as pj  # noqa: E402

from loadscreens import open_loadscreens  # noqa: E402


class StandaloneHost:
    def __init__(self, root_dir: str):
        self.proj = pj.Project(root_dir)

    def dialogos(self, conversation=None, speaker=None):
        import dialogos
        dialogos.open_dialogos(self, conversation=conversation, speaker=speaker)

    def status(self, msg: str):
        if msg:
            print(msg)


def main():
    start = sys.argv[1] if len(sys.argv) > 1 else HERE
    root_dir = pj.find_game_root(start)
    root = th.ctk.CTk()
    th.setup(root)
    crashlog_ui.install('Telas de loading')
    root.withdraw()
    if not root_dir:
        root_dir = filedialog.askdirectory(title="Escolha a pasta do jogo (a que contém data, maps e packages)")
        if not root_dir or not pj.find_game_root(root_dir):
            return
        root_dir = pj.find_game_root(root_dir)
    win = open_loadscreens(StandaloneHost(root_dir))
    win.bind("<Destroy>", lambda e: root.after(50, root.destroy) if e.widget is win else None)
    root.mainloop()


if __name__ == "__main__":
    main()
