"""Minimapas do jogo (automaps/*.zam): leitura e desenho.

Formato (decifrado em 2026-11-30 e conferido nos 91 .zam do mod):
    u16 versão (10, às vezes 9), i16 a, i16 b   (a/b: origem da grade, não usados aqui)
    u16 N                                        quantidade de vértices
    N x (i16 x, i16 y, i16 z)                    vértices em coordenadas do mundo (as mesmas do .engb do mapa)
    (2 bytes de preenchimento se N for ímpar: o que vem depois começa em múltiplo de 4)
    grade de u32 (0xFFFFFFFF = vazio, senão o número da célula)   - usada pelo jogo para revelar o mapa
    para cada célula: u16 quantidade + quantidade x u16 índices   - tiras de triângulos (triangle strips);
                                                                    índice repetido = emenda entre tiras
    Triângulo com z mais alto que o chão = parede (desenhada escura); o resto = piso.
Não depende de tkinter.
"""
from __future__ import annotations

import os
import struct


class ZamError(Exception):
    pass


class Automap:
    def __init__(self, path: str):
        with open(path, "rb") as f:
            d = f.read()
        if len(d) < 8:
            raise ZamError("arquivo curto demais")
        self.path = path
        self.version, self.a, self.b, n = struct.unpack_from("<HhhH", d, 0)
        if 8 + n * 6 > len(d):
            raise ZamError("vértices além do fim do arquivo")
        self.verts = [struct.unpack_from("<3h", d, 8 + i * 6) for i in range(n)]
        self.cells = self._cells(d, (8 + n * 6 + 3) & ~3, n)  # a grade começa alinhada em 4 bytes
        xs = [v[0] for v in self.verts] or [0]
        ys = [v[1] for v in self.verts] or [0]
        self.bounds = (min(xs), min(ys), max(xs), max(ys))
        zs = sorted(v[2] for v in self.verts)
        self.floor_z = zs[0] if zs else 0

    @staticmethod
    def _cells(d: bytes, off: int, n: int) -> list[list[int]]:
        """Acha onde termina a grade (u32) e lê as listas de índices: o tamanho certo é o que faz as listas
        terminarem exatamente no fim do arquivo, com uma lista por célula da grade."""
        total = len(d)
        for t in range(0, (total - off) // 4 + 1):
            o = off + t * 4
            if (total - o) % 2:
                continue
            cells, i, ok = [], o, True
            while i < total:
                c = struct.unpack_from("<H", d, i)[0]
                j = i + 2 + c * 2
                if j > total:
                    ok = False
                    break
                cells.append(list(struct.unpack_from(f"<{c}H", d, i + 2)))
                i = j
            if not ok or i != total or not cells:
                continue
            grid = struct.unpack_from(f"<{t}I", d, off) if t else ()
            ids = [g for g in grid if g != 0xFFFFFFFF]
            if ids and max(ids) + 1 == len(cells) and all(max(c) < n for c in cells if c):
                return cells
        raise ZamError("não achei as listas de triângulos")

    def triangles(self):
        """(a, b, c, parede?) de todas as tiras."""
        v = self.verts
        for c in self.cells:
            for k in range(len(c) - 2):
                a, b, e = c[k], c[k + 1], c[k + 2]
                if a == b or b == e or a == e:
                    continue
                wall = max(v[a][2], v[b][2], v[e][2]) > self.floor_z + 60
                yield a, b, e, wall


def find(proj_root: str, zone: str) -> str | None:
    """'sim/sim_omega2' ou 'act1/mandarin/mandarin1' -> automaps/<...>.zam (sem diferenciar maiúsculas)."""
    parts = zone.replace("\\", "/").strip("/").split("/")
    folder = os.path.join(proj_root, "automaps", *parts[:-1])
    want = parts[-1].lower() + ".zam"
    try:
        for f in os.listdir(folder):
            if f.lower() == want:
                return os.path.join(folder, f)
    except OSError:
        pass
    return None
