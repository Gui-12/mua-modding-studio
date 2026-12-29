"""Prévia das peças do arquivo aberto, antes de converter: uma parte por peça, para ligar, desligar e destacar na hora. Sem tkinter."""
from __future__ import annotations

import numpy as np
from PIL import Image

LADO = 1024                         # textura maior que isso só pesa na prévia


class Previa:
    def __init__(self, m):
        from galeria import igb
        self.m, self._tex, self._cor = m, {}, None
        self.model = md = igb.Model()
        self.partes: dict[int, object] = {}
        for i, p in enumerate(m.pecas):
            f = m.F[m.fm == i]
            if not len(f):
                continue
            u, inv = np.unique(f, return_inverse=True)
            x = igb.Mesh(m.P[m.pi[u]].astype(np.float32), m.uv[u].astype(np.float32), inv.reshape(-1, 3).astype(np.int32), None, (200, 198, 194, 255), f"peca{i}")
            self.partes[i] = x
            md.meshes.append(x)
        if md.meshes:
            v = np.concatenate([x.pos for x in md.meshes])
            lo, hi = v.min(0), v.max(0)
            md.center, md.radius = (lo + hi) / 2, max(float(np.linalg.norm(hi - lo) / 2), 1e-5)
            md.vertices, md.triangles = len(v), int(len(m.F))
        self.atualiza()

    def _textura(self, arq, destaque, opaca=False):
        """Pixels da textura; com destaque, puxados para a cor; opaca, sem o alfa, como a peça vai sair na conversão. Ficam guardados: a placa de vídeo reconhece a imagem pelo objeto."""
        k = (arq, destaque, opaca)
        if k not in self._tex:
            if destaque:
                t = self._textura(arq, None)
                t = np.full((4, 4, 4), 200, np.uint8) if t is None else t
                a = t.astype(np.float32)
                a[..., :3] = a[..., :3] * .45 + np.array(destaque, np.float32) * .55
                a[..., 3] = 255
                self._tex[k] = a.astype(np.uint8)
            else:
                try:
                    with Image.open(arq) as im:
                        im = im.convert("RGBA")
                        im.thumbnail((LADO, LADO))
                        self._tex[k] = np.asarray(im).copy()
                        if opaca:
                            self._tex[k][..., 3] = 255
                except (OSError, ValueError, AttributeError, NotImplementedError):
                    self._tex[k] = None          # sem textura: aparece cinza
        return self._tex[k]

    def atualiza(self, destacar=(), cor=(255, 140, 0)) -> set[str]:
        """Põe as texturas de agora e o destaque; devolve as partes que devem sumir (peças desligadas)."""
        for i, x in self.partes.items():
            x.tex = self._textura(self.m.pecas[i].textura, tuple(cor) if i in destacar else None, self.m.pecas[i].alfa == "opaco")
        self.model.textures = len({id(x.tex) for x in self.partes.values() if x.tex is not None})
        return {x.part for i, x in self.partes.items() if not self.m.pecas[i].usar}

    def enquadre(self):
        """Sempre o modelo inteiro: a câmera não pula quando uma peça some."""
        return self.model.center, self.model.radius
