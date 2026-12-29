"""Renderizador de pré-visualização (pose de repouso) para galeria.igb.Model.

Mesma projeção e iluminação do visualizador do Folv. Para ficar rápido em Python, os triângulos são
desenhados pelo PIL (em C) num "buffer de ids" do mais distante para o mais próximo; depois o numpy calcula,
para cada pixel, as coordenadas baricêntricas, a textura e a luz do triângulo que ficou na frente.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from .igb import Model

BG = (22, 27, 32)


class Prepared:
    """Junta todas as malhas do modelo num só conjunto (evita refazer isso a cada quadro)."""

    def __init__(self, model: Model, hidden=(), frame=None):
        self.model = model
        hidden = {h.lower() for h in hidden}
        pos, uv, tris, mesh_of = [], [], [], []
        base = 0
        for i, m in enumerate(model.meshes):
            if not len(m.tris) or m.part.lower() in hidden:
                continue
            pos.append(m.pos)
            uv.append(m.uv)
            tris.append(m.tris + base)
            mesh_of.append(np.full(len(m.tris), i, np.int32))
            base += len(m.pos)
        if not pos:  # tudo escondido
            pos, uv, tris, mesh_of = [np.zeros((0, 3))], [np.zeros((0, 2))], [np.zeros((0, 3), np.int32)], [np.zeros(0, np.int32)]
        allp = np.concatenate(pos).astype(np.float64)
        if frame is not None:  # enquadramento fixo (animação: a câmera não acompanha cada quadro)
            self.center, self.radius = np.asarray(frame[0], np.float64), float(frame[1])
        elif len(allp):  # enquadra só as partes visíveis
            lo, hi = allp.min(0), allp.max(0)
            self.center = (lo + hi) / 2
            self.radius = max(float(np.linalg.norm(hi - lo) / 2), 1e-5)
        else:
            self.center, self.radius = model.center.astype(np.float64), model.radius
        self.pos = allp - self.center
        self.uv = np.concatenate(uv).astype(np.float64)
        self.tris = np.concatenate(tris)
        self.mesh_of = np.concatenate(mesh_of)


class Camera:
    """Projeção usada no quadro (para desenhar efeitos por cima no mesmo lugar)."""

    def __init__(self, prep, width, height, yaw, pitch, zoom):
        m = prep.model
        zoom = max(0.25, min(12.0, zoom))
        ya = math.radians(yaw + m.front_yaw)
        pi = math.radians(pitch)
        self.a, self.b, self.c, self.d = math.cos(ya), math.sin(ya), math.cos(pi), math.sin(pi)
        self.scale = min(width, height) * 0.44 * zoom / prep.radius
        self.center = np.asarray(prep.center, np.float64)
        self.w, self.h = width, height

    def project(self, pts):
        """pontos (n, 3) no espaço do modelo -> (sx, sy, profundidade; maior = mais perto)."""
        p = np.asarray(pts, np.float64).reshape(-1, 3) - self.center
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        rx = self.a * x - self.b * y
        ry = self.b * x + self.a * y
        return self.w * 0.5 + rx * self.scale, self.h * 0.5 - (self.c * z - self.d * ry) * self.scale, -(self.c * ry + self.d * z)


def render(model: Model | Prepared, width: int, height: int, yaw: float = 0.0, pitch: float = 0.0,
           zoom: float = 1.0, wireframe: bool = False, bg=BG, textured: bool = True, extra: bool = False,
           min_area: float = 0.001):
    """extra=True devolve (imagem, profundidade por pixel, Camera)."""
    prep = model if isinstance(model, Prepared) else Prepared(model)
    if extra:
        cam = Camera(prep, width, height, yaw, pitch, zoom)
        zbuf = np.full((height, width), -np.inf, np.float64)
    m = prep.model
    zoom = max(0.25, min(12.0, zoom))
    ya = math.radians(yaw + m.front_yaw)
    pi = math.radians(pitch)
    a, b, c, d = math.cos(ya), math.sin(ya), math.cos(pi), math.sin(pi)
    scale = min(width, height) * 0.44 * zoom / prep.radius
    x, y, z = prep.pos[:, 0], prep.pos[:, 1], prep.pos[:, 2]
    rx = a * x - b * y
    ry = b * x + a * y
    sx = width * 0.5 + rx * scale
    sy = height * 0.5 - (c * z - d * ry) * scale
    sz = -(c * ry + d * z)
    t = prep.tris
    x0, x1, x2 = sx[t[:, 0]], sx[t[:, 1]], sx[t[:, 2]]
    y0, y1, y2 = sy[t[:, 0]], sy[t[:, 1]], sy[t[:, 2]]
    z0, z1, z2 = sz[t[:, 0]], sz[t[:, 1]], sz[t[:, 2]]
    area = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
    visible = (np.abs(area) >= min_area)  # cenas grandes (palco) pulam triângulos menores que um pixel
    visible &= (np.maximum(np.maximum(x0, x1), x2) >= 0) & (np.minimum(np.minimum(x0, x1), x2) < width)
    visible &= (np.maximum(np.maximum(y0, y1), y2) >= 0) & (np.minimum(np.minimum(y0, y1), y2) < height)
    order = np.nonzero(visible)[0]
    order = order[np.argsort((z0 + z1 + z2)[order], kind="stable")]  # longe -> perto
    idimg = Image.new("I", (width, height), 0)
    dr = ImageDraw.Draw(idimg)
    pts = np.stack([x0, y0, x1, y1, x2, y2], 1)[order].tolist()
    try:  # direto na parte em C do PIL: são milhares de triângulos por quadro e o polygon() do Python dobrava o custo
        poly, ink = dr.draw.draw_polygon, dr.draw.draw_ink
        for k, p in zip(order.tolist(), pts):
            poly(p, ink(k + 1), 1)
    except (AttributeError, TypeError):  # outra versão do Pillow
        for k, p in zip(order.tolist(), pts):
            dr.polygon(p, fill=k + 1)
    ids = np.asarray(idimg, np.int32)
    out = np.empty((height, width, 3), np.uint8)
    out[:] = bg
    mask = ids > 0
    if not mask.any():
        return (Image.fromarray(out), zbuf, cam) if extra else Image.fromarray(out)
    py, px = np.nonzero(mask)
    k = ids[py, px] - 1
    fx, fy = px + 0.5, py + 0.5
    ar = area[k]
    w1 = ((fx - x0[k]) * (y2[k] - y0[k]) - (fy - y0[k]) * (x2[k] - x0[k])) / ar
    w2 = ((x1[k] - x0[k]) * (fy - y0[k]) - (y1[k] - y0[k]) * (fx - x0[k])) / ar
    w1 = np.clip(w1, 0, 1)
    w2 = np.clip(w2, 0, 1 - w1)
    w0 = 1 - w1 - w2
    # luz (normal no espaço da tela, como no Folv)
    nx = (y1 - y0) * (z2 - z0) - (z1 - z0) * (y2 - y0)
    ny = (z1 - z0) * (x2 - x0) - (x1 - x0) * (z2 - z0)
    nz = area / scale
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    light = np.where(ln > 1e-4, 0.68 + 0.32 * np.abs((nx * 0.25 - ny * 0.35 + nz * 0.90) / np.maximum(ln, 1e-9)), 1.0)
    col = np.zeros((len(k), 4), np.float64)
    mesh_ids = prep.mesh_of[k]
    tri = t[k]
    for mi in np.unique(mesh_ids):
        sel = mesh_ids == mi
        mesh = m.meshes[mi]
        if textured and mesh.tex is not None:
            tw = tri[sel]
            uu = w0[sel] * prep.uv[tw[:, 0], 0] + w1[sel] * prep.uv[tw[:, 1], 0] + w2[sel] * prep.uv[tw[:, 2], 0]
            vv = w0[sel] * prep.uv[tw[:, 0], 1] + w1[sel] * prep.uv[tw[:, 1], 1] + w2[sel] * prep.uv[tw[:, 2], 1]
            uu -= np.floor(uu)
            vv -= np.floor(vv)
            th, tw_ = mesh.tex.shape[:2]
            tx = np.minimum(tw_ - 1, (uu * tw_).astype(np.int64))
            ty = np.minimum(th - 1, (vv * th).astype(np.int64))
            col[sel] = mesh.tex[ty, tx]
        else:
            col[sel] = mesh.color
    rgb = col[:, :3] * light[k][:, None]
    keep = col[:, 3] >= 100
    if wireframe:
        edge = np.minimum(np.minimum(w0, w1), w2) < 0.025
        rgb[edge] = (114, 211, 245)
        keep |= edge
    out[py[keep], px[keep]] = np.clip(rgb[keep], 0, 255).astype(np.uint8)
    if extra:
        zbuf[py[keep], px[keep]] = (w0 * z0[k] + w1 * z1[k] + w2 * z2[k])[keep]
        return Image.fromarray(out), zbuf, cam
    return Image.fromarray(out)


def _nice(x: float) -> float:
    if x <= 0:
        return 1.0
    e = 10 ** math.floor(math.log10(x))
    for k in (1, 2, 5, 10):
        if x <= k * e:
            return k * e
    return 10 * e


def stage(img: Image.Image, zbuf: np.ndarray, cam: Camera, radius: float, floor_z: float, shadow_xy=None,
          accent=(59, 130, 246), bg=None) -> Image.Image:
    """Chão com grade e sombra redonda por trás do modelo (versão CPU do palco da GPU)."""
    W_, H_ = img.size
    c = cam.center
    step = _nice(radius * 0.35)
    ext = radius * 4.0
    cx0, cy0 = math.floor(c[0] / step) * step, math.floor(c[1] / step) * step
    n = int(ext / step)
    segs = 12
    ts = np.linspace(-ext, ext, segs + 1)
    lay = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
    dr = ImageDraw.Draw(lay)
    if shadow_xy is not None:  # sombra: elipse escura e suave no chão
        ang = np.linspace(0, 2 * np.pi, 33)
        for k, a in ((1.0, 40), (0.7, 45), (0.45, 50)):
            r = radius * 0.32 * k
            pts = np.stack([shadow_xy[0] + np.cos(ang) * r, shadow_xy[1] + np.sin(ang) * r * 0.8, np.full_like(ang, floor_z)], 1)
            sx, sy, _ = cam.project(pts)
            dr.polygon(list(zip(sx.tolist(), sy.tolist())), fill=(0, 0, 0, a))
    col = tuple(int(v) for v in accent[:3])
    for k in range(-n, n + 1):
        for axis in (0, 1):
            if axis == 0:
                pts = np.stack([np.full_like(ts, cx0 + k * step), cy0 + ts, np.full_like(ts, floor_z)], 1)
            else:
                pts = np.stack([cx0 + ts, np.full_like(ts, cy0 + k * step), np.full_like(ts, floor_z)], 1)
            sx, sy, _ = cam.project(pts)
            dist = np.hypot(pts[:, 0] - c[0], pts[:, 1] - c[1]) / ext
            for j in range(segs):
                a = int(150 * max(0.0, 1 - (dist[j] + dist[j + 1]) / 2) ** 1.5)
                if a > 2:
                    dr.line((sx[j], sy[j], sx[j + 1], sy[j + 1]), fill=col + (a,), width=1)
    if bg is not None:  # fundo em degradê (como na GPU)
        b = np.array(bg[:3], np.float64)
        top, bot = b * 0.65, b * 0.85 + np.array(accent[:3], np.float64) * 0.16
        f = np.linspace(0, 1, H_)[:, None]
        row = top[None, :] * (1 - f) + bot[None, :] * f
        base = Image.fromarray(np.repeat(row[:, None, :], W_, 1).clip(0, 255).astype(np.uint8)).convert("RGBA")
    else:
        base = img.convert("RGBA")
    out = Image.alpha_composite(base, lay).convert("RGB")
    if zbuf is not None:  # o chão fica atrás: só onde não há personagem
        mask = Image.fromarray(((zbuf == -np.inf) * 255).astype(np.uint8), "L")
        img = img.copy()
        img.paste(out, (0, 0), mask)
        return img
    return out
