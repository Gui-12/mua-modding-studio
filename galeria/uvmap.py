"""Mapa UV de um modelo (galeria.igb.Model): onde cada pedaço da textura cai na malha.

Só é importado quando o usuário liga "Mapa UV" no Visualizador de IGB (nada disso roda sem pedir).

Convenção (a mesma do render.py): o pixel da textura de um ponto com UV (u, v) é a coluna u*L e a linha v*A
do array da textura, depois de tirar a parte inteira (UV maior que 1 = textura repetida).
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw


class Group:
    """Uma textura e as malhas que a usam."""

    def __init__(self, tex: np.ndarray, label: str):
        self.tex = tex
        self.label = label
        self.meshes: list[int] = []
        self.uv = np.zeros((0, 3, 2))       # triângulos em UV já trazidos para perto de 0..1 (n, 3, 2)
        self.owner = np.zeros((0, 2), np.int64)   # (malha, triângulo local) de cada triângulo
        self.island = np.zeros(0, np.int64)       # ilha (pedaço contínuo do molde) de cada triângulo

    @property
    def size(self):
        h, w = self.tex.shape[:2]
        return w, h


class UVMap:
    def __init__(self, model):
        self.model = model
        self.groups: list[Group] = []
        self.group_of: dict[int, int] = {}     # malha -> grupo
        self.original: dict[int, np.ndarray] = {}   # malha -> textura original (antes de pintar a seleção)
        by_tex: dict[int, Group] = {}
        for i, m in enumerate(model.meshes):
            if m.tex is None or not len(m.tris) or m.uv is None or not len(m.uv):
                continue
            self.original[i] = m.tex
            g = by_tex.get(id(m.tex))
            if g is None:
                g = by_tex[id(m.tex)] = Group(m.tex, "")
                self.groups.append(g)
            g.meshes.append(i)
        for gi, g in enumerate(self.groups):
            parts = list(dict.fromkeys(model.meshes[i].part or "?" for i in g.meshes))
            w, h = g.size
            g.label = f"Textura {gi + 1}  ({w}x{h})  ·  " + ", ".join(parts)
            uvs, own = [], []
            for i in g.meshes:
                m = model.meshes[i]
                uvs.append(np.asarray(m.uv, np.float64)[m.tris])
                own.append(np.c_[np.full(len(m.tris), i), np.arange(len(m.tris))])
                self.group_of[i] = gi
            tri = np.concatenate(uvs)
            tri = tri - np.floor(tri.mean(1, keepdims=True))   # repetição: cada triângulo perto do quadrado 0..1
            g.uv = tri
            g.owner = np.concatenate(own).astype(np.int64)
            g.island = _islands(tri)

    # ---- do modelo 3D para a textura -------------------------------------------------
    @staticmethod
    def pick(prep, cam, x: float, y: float):
        """Ponto da tela -> (malha, triângulo local, (u, v)) do triângulo da frente, ou None."""
        if prep is None or cam is None or not len(prep.tris):
            return None
        sx, sy, sz = cam.project(prep.pos + prep.center)
        t = prep.tris
        x0, x1, x2 = sx[t[:, 0]], sx[t[:, 1]], sx[t[:, 2]]
        y0, y1, y2 = sy[t[:, 0]], sy[t[:, 1]], sy[t[:, 2]]
        area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        ok = np.abs(area) > 1e-9
        ar = np.where(ok, area, 1.0)
        w1 = ((x - x0) * (y2 - y0) - (y - y0) * (x2 - x0)) / ar
        w2 = ((x1 - x0) * (y - y0) - (y1 - y0) * (x - x0)) / ar
        w0 = 1 - w1 - w2
        e = -1e-6
        inside = ok & (w0 >= e) & (w1 >= e) & (w2 >= e)
        ks = np.nonzero(inside)[0]
        if not len(ks):
            return None
        depth = w0[ks] * sz[t[ks, 0]] + w1[ks] * sz[t[ks, 1]] + w2[ks] * sz[t[ks, 2]]
        k = int(ks[np.argmax(depth)])          # maior profundidade = mais perto da câmera
        uv = w0[k] * prep.uv[t[k, 0]] + w1[k] * prep.uv[t[k, 1]] + w2[k] * prep.uv[t[k, 2]]
        mi = int(prep.mesh_of[k])
        local = k - int(np.argmax(prep.mesh_of == mi))   # as malhas entram em sequência no Prepared
        return mi, local, (float(uv[0]), float(uv[1]))

    def island_of(self, mesh: int, local: int):
        gi = self.group_of.get(mesh)
        if gi is None:
            return None, None
        g = self.groups[gi]
        hit = np.nonzero((g.owner[:, 0] == mesh) & (g.owner[:, 1] == local))[0]
        return gi, (int(g.island[hit[0]]) if len(hit) else None)

    # ---- da textura para o modelo ------------------------------------------------------
    @staticmethod
    def islands_at(g: Group, u: float, v: float) -> set[int]:
        """Ilhas que cobrem o ponto (u, v) da textura (0..1)."""
        tri = g.uv
        if not len(tri):
            return set()
        out = set()
        for du in (0.0, 1.0, -1.0):      # triângulo que passa da borda da textura (repetição)
            for dv in (0.0, 1.0, -1.0):
                a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
                px, py = u + du, v + dv
                d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
                dd = np.where(np.abs(d) > 1e-14, d, 1.0)
                w1 = ((px - a[:, 0]) * (c[:, 1] - a[:, 1]) - (py - a[:, 1]) * (c[:, 0] - a[:, 0])) / dd
                w2 = ((b[:, 0] - a[:, 0]) * (py - a[:, 1]) - (b[:, 1] - a[:, 1]) * (px - a[:, 0])) / dd
                hit = (np.abs(d) > 1e-14) & (w1 >= 0) & (w2 >= 0) & (w1 + w2 <= 1)
                out.update(int(x) for x in np.unique(g.island[hit]))
        return out

    @staticmethod
    def mask(g: Group, islands=(), rects=()) -> np.ndarray:
        """Máscara (A, L) da seleção: ilhas inteiras + retângulos em UV (u0, v0, u1, v1)."""
        w, h = g.size
        img = Image.new("L", (w, h), 0)
        dr = ImageDraw.Draw(img)
        if islands:
            sel = np.isin(g.island, list(islands))
            for t in g.uv[sel]:
                pts = [(float(p[0]) * w, float(p[1]) * h) for p in t]
                for du in (0, -w, w):          # o que passa da borda aparece do outro lado (repetição)
                    for dv in (0, -h, h):
                        dr.polygon([(x + du, y + dv) for x, y in pts], fill=255, outline=255)
        m = np.asarray(img) > 0
        for u0, v0, u1, v1 in rects:
            c0, c1 = sorted((int(round(u0 * w)), int(round(u1 * w))))
            r0, r1 = sorted((int(round(v0 * h)), int(round(v1 * h))))
            m[max(r0, 0):max(r1, r0 + 1), max(c0, 0):max(c1, c0 + 1)] = True
        return m

    @staticmethod
    def tint(tex: np.ndarray, mask: np.ndarray, color=(255, 64, 200), k: float = 0.6) -> np.ndarray:
        """Cópia da textura com a seleção pintada (a transparência original fica)."""
        out = np.array(tex, copy=True)
        if out.dtype != np.uint8:
            out = (np.clip(out, 0, 1) * 255).astype(np.uint8)
        if mask.shape != out.shape[:2] or not mask.any():
            return out
        rgb = out[..., :3].astype(np.float32)
        rgb[mask] = rgb[mask] * (1 - k) + np.asarray(color, np.float32) * k
        out[..., :3] = rgb.astype(np.uint8)
        return out

    def apply_tint(self, gi: int | None, mask: np.ndarray | None, color=(255, 64, 200)):
        """Troca a textura das malhas do grupo pela versão pintada (None = devolve todas as originais)."""
        for i, tex in self.original.items():
            self.model.meshes[i].tex = tex
        if gi is None or mask is None or not mask.any():
            return
        g = self.groups[gi]
        painted = self.tint(g.tex, mask, color)
        for i in g.meshes:
            self.model.meshes[i].tex = painted

    def restore(self):
        self.apply_tint(None, None)

    # ---- desenho do molde ----------------------------------------------------------------
    @staticmethod
    def layout(g: Group, size=None, color=(255, 255, 255, 170), with_texture=True) -> Image.Image:
        """Textura com o molde (arestas dos triângulos) por cima, no tamanho da textura ou `size`."""
        w, h = size or g.size
        if with_texture:
            base = Image.fromarray(np.ascontiguousarray(_rgba(g.tex)), "RGBA").resize((w, h), Image.LANCZOS)
        else:
            base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        lines = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw_wire(ImageDraw.Draw(lines), g.uv, w, h, 0.0, 0.0, color)
        base.alpha_composite(lines)
        return base


def draw_wire(dr: ImageDraw.ImageDraw, tri: np.ndarray, sx: float, sy: float, ox: float, oy: float, color, width=1):
    """Arestas dos triângulos UV na tela: x = ox + u*sx, y = oy + v*sy. Arestas repetidas são desenhadas uma vez."""
    if not len(tri):
        return
    p = np.empty_like(tri)
    p[..., 0] = ox + tri[..., 0] * sx
    p[..., 1] = oy + tri[..., 1] * sy
    e = np.concatenate([p[:, [0, 1]], p[:, [1, 2]], p[:, [2, 0]]])      # (n, 2 pontas, 2)
    q = np.round(e * 2).astype(np.int64)
    swap = (q[:, 0, 0] > q[:, 1, 0]) | ((q[:, 0, 0] == q[:, 1, 0]) & (q[:, 0, 1] > q[:, 1, 1]))
    q[swap] = q[swap][:, ::-1]
    _, keep = np.unique(q.reshape(len(q), 4), axis=0, return_index=True)
    line = dr.line
    for a in e[keep].reshape(-1, 4).tolist():
        line(a, fill=color, width=width)


def _rgba(tex: np.ndarray) -> np.ndarray:
    a = tex
    if a.dtype != np.uint8:
        a = (np.clip(a, 0, 1) * 255).astype(np.uint8)
    if a.ndim == 2:
        a = np.dstack([a, a, a, np.full_like(a, 255)])
    elif a.shape[2] == 3:
        a = np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])
    return a


def _islands(tri: np.ndarray) -> np.ndarray:
    """Pedaços contínuos do molde: triângulos que dividem um vértice UV ficam na mesma ilha."""
    n = len(tri)
    if not n:
        return np.zeros(0, np.int64)
    keys = np.round(tri.reshape(-1, 2) * 8192).astype(np.int64)
    _, vid = np.unique(keys, axis=0, return_inverse=True)
    vid = vid.reshape(n, 3)
    parent = np.arange(int(vid.max()) + 1)

    def find(a):
        r = a
        while parent[r] != r:
            r = parent[r]
        while parent[a] != r:
            parent[a], a = r, parent[a]
        return r

    for a, b, c in vid.tolist():
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[find(rc)] = ra
    roots = np.array([find(int(v)) for v in vid[:, 0]])
    _, isl = np.unique(roots, return_inverse=True)
    return isl.astype(np.int64)


# ---- editar só a parte selecionada ----------------------------------------------------------
def grow(mask: np.ndarray, px: int = 2) -> np.ndarray:
    """Máscara alargada alguns pixels (a textura 'vaza' um pouco além da borda dos triângulos)."""
    m = mask.copy()
    for _ in range(max(px, 0)):
        g = m.copy()
        g[1:] |= m[:-1]
        g[:-1] |= m[1:]
        g[:, 1:] |= m[:, :-1]
        g[:, :-1] |= m[:, 1:]
        m = g
    return m


def crop_part(tex: np.ndarray, mask: np.ndarray, pad: int = 4):
    """Recorte da textura só com a parte selecionada (o resto transparente) para o editor.
    Devolve (PIL RGBA, caixa (x0, y0, x1, y1)). A parte vai opaca: muitas skins usam o alfa para outra coisa."""
    ys, xs = np.nonzero(mask)
    if not len(ys):
        raise ValueError("Nada selecionado.")
    h, w = mask.shape
    x0, y0 = max(int(xs.min()) - pad, 0), max(int(ys.min()) - pad, 0)
    x1, y1 = min(int(xs.max()) + 1 + pad, w), min(int(ys.max()) + 1 + pad, h)
    part = np.array(_rgba(tex)[y0:y1, x0:x1], copy=True)
    part[..., 3] = np.where(mask[y0:y1, x0:x1], 255, 0)
    return Image.fromarray(part, "RGBA"), (x0, y0, x1, y1)


def merge_part(tex: np.ndarray, edited: Image.Image, box, mask: np.ndarray) -> np.ndarray:
    """Textura nova: a cor editada entra só dentro da máscara; fora dela e o alfa original ficam como estavam."""
    x0, y0, x1, y1 = box
    ed = edited.convert("RGBA")
    if ed.size != (x1 - x0, y1 - y0):
        ed = ed.resize((x1 - x0, y1 - y0), Image.LANCZOS)
    e = np.asarray(ed)
    out = np.array(_rgba(tex), copy=True)
    sub = out[y0:y1, x0:x1]
    m = mask[y0:y1, x0:x1]
    sub[..., :3][m] = e[..., :3][m]
    return out
