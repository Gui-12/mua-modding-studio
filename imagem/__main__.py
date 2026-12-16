"""Editor de Imagem sem abrir o MUA Studio:  python -m imagem [arquivo.psd|png|...]  (a partir de tools/MUAStudio)."""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # tools/MUAStudio
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import i18n  # noqa: E402
i18n.install()  # idioma salvo no settings.json; antes de qualquer widget
import theme as th  # noqa: E402
import crashlog_ui  # noqa: E402

from imagem import open_editor  # noqa: E402


def main():
    path = sys.argv[1] if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]) else None
    root = th.ctk.CTk()
    th.setup(root)
    crashlog_ui.install('Editor de Imagem')
    root.withdraw()
    win = open_editor(None, path=path, master=root)
    win.bind("<Destroy>", lambda e: root.after(50, root.destroy) if e.widget is win else None)
    root.mainloop()


if __name__ == "__main__":
    main()
