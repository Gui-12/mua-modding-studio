"""Base das conferências no jogo real: leitura só-leitura, cópias temporárias e detecção de alteração."""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest

GAME_ROOT: str | None = None  # definido por selfcheck.__main__ (--game, MUA_GAME_ROOT ou pasta pai)
RECORD_BASELINE = False  # --record-baseline: as conferências com base de comparação gravam o estado atual
WATCHED = ("data", "packages", "sounds", "actors")


def snapshot(root: str) -> dict[str, tuple[int, int]]:
    """(tamanho, mtime) de cada arquivo das pastas vigiadas; comparar antes/depois prova que nada foi escrito."""
    out: dict[str, tuple[int, int]] = {}
    for sub in WATCHED:
        base = os.path.join(root, sub)
        for d, _dirs, files in os.walk(base):
            for f in files:
                p = os.path.join(d, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                out[os.path.relpath(p, root)] = (st.st_size, st.st_mtime_ns)
    return out


class GameCase(unittest.TestCase):
    root: str | None = None

    @classmethod
    def setUpClass(cls):
        if cls.root is None:
            cls.root = GAME_ROOT

    def require_game(self):
        if not self.root or not os.path.isdir(self.root):
            self.skipTest("sem a pasta do jogo (use --game ou MUA_GAME_ROOT)")

    def read(self, rel: str) -> bytes:
        with open(os.path.join(self.root, rel), "rb") as f:
            return f.read()

    def tmp_copy(self, rels: list[str]) -> str:
        dest = tempfile.mkdtemp(prefix="selfcheck_")
        self._copies = getattr(self, "_copies", []) + [dest]
        for rel in rels:
            src = os.path.join(self.root, rel)
            dst = os.path.join(dest, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
        self.addCleanup(self.cleanup_copies)
        return dest

    def cleanup_copies(self):
        for d in getattr(self, "_copies", []):
            shutil.rmtree(d, ignore_errors=True)
        self._copies = []

    @staticmethod
    def sample(paths: list[str], n: int) -> list[str]:
        """n itens espalhados de forma determinística (sempre os mesmos para a mesma lista)."""
        paths = list(paths)
        if len(paths) <= n:
            return paths
        step = len(paths) / n
        return [paths[int(i * step)] for i in range(n)]

    def files_under(self, rel: str, exts: tuple[str, ...]) -> list[str]:
        """Caminhos relativos (ordenados) dos arquivos com essas extensões sob `rel`."""
        out = []
        for d, _dirs, files in os.walk(os.path.join(self.root, rel)):
            for f in files:
                if f.lower().endswith(exts):
                    out.append(os.path.relpath(os.path.join(d, f), self.root).replace("\\", "/"))
        return sorted(out)
