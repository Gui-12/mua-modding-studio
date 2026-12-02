"""Palco do menu de seleção (team stage): onde cada personagem fica de pé.

O menu de time (ui/menus/team.xmlb + team_back.xmlb) usa o cenário ui/menus/mlm_team_back.igb: lá há um nó
igTransform para cada lugar (padNN_model), as câmeras (cam_team...) e as luzes. O personagem aparece no pad
como o mannequin dele (ui/models/mannequin/<número>01.igb). Aqui montamos essa cena para a prévia.
"""
from __future__ import annotations

import copy
import os
import re

import numpy as np

from . import core, igb


def _scene_path(proj) -> str | None:
    for rel in ("ui/menus/mlm_team_back.igb",):
        p = core.gpath(proj, rel)
        if os.path.isfile(p):
            return p
    return None


def load_layout(proj) -> dict:
    """{'pads': {numero: matriz 4x4 de mundo}, 'cams': {nome: matriz}, 'actors': {...}} lidos do cenário do menu."""
    p = _scene_path(proj)
    core.need(p, "Não achei o cenário do menu de time (ui/menus/mlm_team_back.igb).")
    r = igb.Reader(core.read(p))
    mats, kids = {}, {}
    for t in r.records:
        if t.type is None or not r.is_(t, "igNode"):
            continue
        local = np.eye(4)
        if r.is_(t, "igTransform"):
            slot = next((k for k, f in t.type.fields.items() if f.kind == "igMatrix44fMetaField"), None)
            if slot is not None:
                local = np.frombuffer(r.b, "<f4", 16, r.pos(t, slot, 64)).reshape(4, 4).astype(np.float64)
        mats[t.id] = local
        ch = []
        for x in r.refs(t):
            if r.is_(x, "igNode"):
                ch.append(x.id)
            elif r.is_(x, "igObjectList"):
                ch += [y.id for y in r.list_(x) if r.is_(y, "igNode")]
        kids[t.id] = ch
    parent = {c: pid for pid, cs in kids.items() for c in cs}
    world: dict[int, np.ndarray] = {}

    def w(i, depth=0):
        if i in world:
            return world[i]
        m = mats.get(i, np.eye(4))
        if i in parent and depth < 64:
            m = m @ w(parent[i], depth + 1)
        world[i] = m
        return m
    out = {"pads": {}, "cams": {}, "actors": {}, "path": p}
    for t in r.records:
        if t.id not in mats:
            continue
        try:
            nm = r.node_name(t)
        except igb.IgbError:
            continue
        m = re.match(r"^pad(\d+)_model$", nm, re.I)
        if m:
            out["pads"][int(m.group(1))] = w(t.id)
        elif nm.lower().startswith(("cam_", "camera")):
            out["cams"][nm] = w(t.id)
        elif re.match(r"^actor\d+_model$", nm, re.I):
            out["actors"][nm] = w(t.id)
    return out


_MANNEQUINS: dict = {}


def mannequin_model(proj, stats):
    """Modelo do mannequin do personagem (cache por arquivo)."""
    p = core.mannequin_path(proj, stats)
    if not p or not os.path.isfile(p):
        return None
    key = (p, os.path.getmtime(p))
    if key not in _MANNEQUINS:
        try:
            _MANNEQUINS[key] = igb.load_model(core.read(p))
        except Exception:
            _MANNEQUINS[key] = None
    return _MANNEQUINS[key]


def compose(proj, layout: dict, slots, progress=None):
    """Um Model só com o mannequin de cada personagem no pad dele. Devolve (modelo, {pad: (centro, altura)}, faltando)."""
    out = None
    spots, missing = {}, []
    for i, s in enumerate(slots):
        if progress:
            progress(i, len(slots))
        W = layout["pads"].get(s.pad)
        if W is None:
            continue
        top = W[3, :3]
        spots[s.pad] = (top.copy(), 70.0)
        if s.hero is None:
            continue
        m = mannequin_model(proj, s.hero)
        if m is None:
            missing.append(s.hero.get("name"))
            continue
        if out is None:
            out = copy.copy(m)
            out.meshes = []
            out.warnings = []
        lo = np.array([np.inf] * 3)
        hi = -lo
        for mesh in m.meshes:
            y = copy.copy(mesh)
            h = np.concatenate([mesh.pos.astype(np.float64), np.ones((len(mesh.pos), 1))], 1)
            y.pos = (h @ W)[:, :3].astype(np.float32)
            y.part = f"pad{s.pad}"
            lo = np.minimum(lo, y.pos.min(0))
            hi = np.maximum(hi, y.pos.max(0))
            out.meshes.append(y)
        spots[s.pad] = (np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]]), float(hi[2] - lo[2]))
    if out is not None:
        allp = np.concatenate([x.pos for x in out.meshes])
        lo, hi = allp.min(0), allp.max(0)
        out.center = (lo + hi) / 2
        out.radius = float(np.linalg.norm(hi - lo) / 2)
        out.front_yaw = 0.0
        out.vertices = sum(len(x.pos) for x in out.meshes)
        out.triangles = sum(len(x.tris) for x in out.meshes)
        out.textures = 0
    return out, spots, missing


def camera_angles(layout: dict, center) -> tuple[float, float]:
    """yaw/pitch aproximados para olhar como a câmera do menu (cam_team) olha para o palco."""
    cam = layout["cams"].get("cam_team")
    if cam is None:
        cam = next(iter(layout["cams"].values()), None)
    if cam is None:
        return 0.0, 15.0
    d = np.asarray(center) - cam[3, :3]
    # 0 = câmera em -Y olhando para +Y; -90 = câmera em +X (convenção do render.Camera)
    yaw = float(np.degrees(np.arctan2(d[0], d[1])))
    pitch = float(np.degrees(np.arctan2(-d[2], np.hypot(d[0], d[1]))))
    return yaw, max(-60.0, min(60.0, pitch))
