"""Lugares (zonas) do jogo: nome no ponto de extração/save, imagem do ponto de extração e onde o nome aparece.

Fatos (conferidos neste mod):
  - data/zoneinfo.engb: uma 'zone' por mapa da história: name (act1/stark/stark1), act, savename (nome do lugar no
    ponto de extração, no save e no mapa), extraction = true (tem ponto de extração), texture (imagem do ponto de
    extração, textures/zoneshot/*.igb 256x256), loading (tela de loading própria), towncenter (base).
    .engb = inglês (o jogo em inglês lê esse); .xmlb = chaves de tradução (@ZONE_LINKS@STARK1); .itab = italiano.
  - Saídas dos mapas: entidade zonelinkent com nextzone (às vezes só 'heli2', relativo à pasta) e description, que
    normalmente é o nome do lugar de destino ("Golden Court") ou uma frase ("Return to Stark Tower").
  - O nome também aparece em objetivos (data/missions/*.engb), falas (conversations), trivia e legendas de vídeo.
Não depende de tkinter.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import xmlb

GROUPS = [("exit", "Saídas dos mapas (placa ao chegar perto)"), ("objective", "Objetivos das missões"),
          ("conversation", "Falas (conversations)"), ("other", "Trivia e legendas de vídeo")]


def _write(proj, path: str, root):
    data = xmlb.write_binary(root)
    if not xmlb.read_binary(data).same_as(root):
        raise ValueError(f"{os.path.basename(path)}: o XMLB gerado não confere (nada foi gravado)")
    proj.backup(path)
    with open(path + ".tmp~", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp~", path)
    proj._cache.pop(path, None)


# ------------------------------------------------------------------ zonas
def zoneinfo_path(proj, ext: str = "engb") -> str | None:
    p = os.path.join(proj.root, "data", f"zoneinfo.{ext}")
    return p if os.path.isfile(p) else None


def zones(proj) -> list:
    p = zoneinfo_path(proj)
    return [z for z in xmlb.load_file(p).children if z.name == "zone" and z.get("name")] if p else []


def zone(proj, name: str):
    return next((z for z in zones(proj) if z.get("name").lower() == name.lower()), None)


def full_zone(map_rel: str, nextzone: str) -> str:
    """'heli2' dentro de act1/heli/heli1 -> act1/heli/heli2."""
    nz = nextzone.replace("\\", "/").strip("/")
    if "/" in nz:
        return nz
    return map_rel.rsplit("/", 1)[0] + "/" + nz


def map_engb(proj, zone_name: str) -> str | None:
    parts = zone_name.split("/")
    p = os.path.join(proj.root, "maps", *parts) + ".engb"
    return p if os.path.isfile(p) else None


def image_path(proj, z) -> str | None:
    t = (z.get("texture") or "").replace("\\", "/")
    if not t:
        return None
    p = os.path.join(proj.root, *t.split("/")) + ".igb"
    return p if os.path.isfile(p) else None


def image(path: str):
    from galeria import igb
    with open(path, "rb") as f:
        return igb.texture_rgba(f.read())


# ------------------------------------------------------------------ onde o nome aparece
@dataclass
class Ref:
    group: str        # exit | objective | conversation | other
    file: str
    where: str        # rótulo legível
    attr: str
    text: str         # texto atual
    node_path: tuple  # índices dos filhos até o nó (para achar de novo na hora de gravar)
    other_zone: str = ""  # saída que leva a OUTRA zona com o mesmo nome (vem desmarcada)

    @property
    def key(self):
        return (self.file, self.node_path, self.attr)


def _walk_idx(n, path=()):
    yield n, path
    for i, c in enumerate(n.children):
        yield from _walk_idx(c, path + (i,))


def _node_at(root, path):
    n = root
    for i in path:
        n = n.children[i]
    return n


def _rx(name: str):
    """O nome como palavra inteira ('Stark Tower' não pega 'Doomstark Tower')."""
    return re.compile(r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", re.I)


def references(proj, zone_name: str, old_name: str) -> list[Ref]:
    """Tudo que cita o nome do lugar (fora o zoneinfo)."""
    if not old_name.strip():
        return []
    rx = _rx(old_name)
    out: list[Ref] = []
    base = os.path.join(proj.root, "maps")
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if not f.lower().endswith(".engb"):
                continue
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p[:-5], base).replace("\\", "/")
            try:
                root = xmlb.load_file(p)
            except Exception:
                continue
            for n, path in _walk_idx(root):
                d = n.get("description")
                if d and rx.search(d) and n.name == "entity":
                    cls = (n.get("classname") or "").lower()
                    dest = full_zone(rel, n.get("nextzone")) if n.get("nextzone") else ""
                    group = "exit" if cls == "zonelinkent" else "other"
                    where = f"{rel}: saída '{n.get('name')}'" + (f" -> {dest}" if dest else "") if group == "exit" \
                        else f"{rel}: {n.get('name')} ({cls})"
                    other = dest if (group == "exit" and dest and dest.lower() != zone_name.lower()) else ""
                    out.append(Ref(group, p, where, "description", d, path, other))
    for folder, group in (("data/missions", "objective"), ("conversations", "conversation")):
        b = os.path.join(proj.root, *folder.split("/"))
        for dirpath, _d, files in os.walk(b):
            for f in files:
                if not f.lower().endswith(".engb"):
                    continue
                p = os.path.join(dirpath, f)
                try:
                    root = xmlb.load_file(p)
                except Exception:
                    continue
                rel = os.path.relpath(p, proj.root).replace("\\", "/")
                for n, path in _walk_idx(root):
                    for k, v in n.attrs:
                        if k in ("text", "description", "descname") and rx.search(v):
                            lab = f"{rel}: " + (n.get("name") or n.name)
                            out.append(Ref(group, p, lab, k, v, path))
    for rel in ["data/trivia.engb"] + [os.path.relpath(x, proj.root).replace("\\", "/") for x in
                                         _glob(os.path.join(proj.root, "movies"), ".engb")]:
        p = os.path.join(proj.root, *rel.split("/"))
        if not os.path.isfile(p):
            continue
        try:
            root = xmlb.load_file(p)
        except Exception:
            continue
        for n, path in _walk_idx(root):
            for k, v in n.attrs:
                if k == "text" and rx.search(v):
                    out.append(Ref("other", p, f"{rel}: {n.name}", k, v, path))
    return out


def _glob(folder, ext):
    out = []
    if os.path.isdir(folder):
        for f in os.listdir(folder):
            if f.lower().endswith(ext):
                out.append(os.path.join(folder, f))
    return out


def replaced(text: str, old: str, new: str) -> str:
    """Troca o nome, mantendo MAIÚSCULAS se o texto estava todo em maiúsculas ali."""
    def sub(m):
        s = m.group(0)
        return new.upper() if s.isupper() and not old.isupper() else new
    return _rx(old).sub(sub, text)


# ------------------------------------------------------------------ gravar
def rename(proj, zone_name: str, old: str, new: str, refs: list[Ref], also_itab: bool) -> list[str]:
    """Troca o savename da zona (no .engb, e no .itab se pedido) e o texto das referências escolhidas."""
    written = []
    for ext in ("engb",) + (("itab",) if also_itab else ()):
        p = zoneinfo_path(proj, ext)
        if not p:
            continue
        root = xmlb.load_file(p)
        z = next((n for n in root.children if n.name == "zone" and (n.get("name") or "").lower() == zone_name.lower()), None)
        if z is None:
            continue
        z.set("savename", new)
        z.attrs.sort(key=lambda a: a[0])
        _write(proj, p, root)
        written.append(p)
    by_file: dict[str, list[Ref]] = {}
    for r in refs:
        by_file.setdefault(r.file, []).append(r)
    for p, rs in by_file.items():
        root = xmlb.load_file(p)
        changed = False
        for r in rs:
            try:
                n = _node_at(root, r.node_path)
            except IndexError:
                continue
            v = n.get(r.attr)
            if v is None or v != r.text:
                continue  # o arquivo mudou depois da busca: pula
            n.set(r.attr, replaced(v, old, new))
            changed = True
        if changed:
            _write(proj, p, root)
            written.append(p)
    return written


def zoneshot_template(proj) -> str | None:
    d = os.path.join(proj.root, "textures", "zoneshot")
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if f.lower().endswith(".igb"):
            return os.path.join(d, f)
    return None


def set_image(proj, zone_name: str, pil_image) -> str:
    """Grava a imagem do ponto de extração. Zona sem imagem: cria textures/zoneshot/<mapa>.igb e põe no zoneinfo."""
    from galeria import igb
    z = zone(proj, zone_name)
    if z is None:
        raise ValueError(f"{zone_name} não está no zoneinfo")
    cur = image_path(proj, z)
    tpl = cur or zoneshot_template(proj)
    if not tpl:
        raise ValueError("não há nenhuma imagem em textures/zoneshot para servir de molde")
    with open(tpl, "rb") as f:
        data = igb.replace_texture(f.read(), pil_image, True)
    if cur:
        dst = cur
    else:
        stem = zone_name.replace("/", "_")
        dst = os.path.join(proj.root, "textures", "zoneshot", stem + ".igb")
        for ext in ("engb", "xmlb", "itab"):
            p = zoneinfo_path(proj, ext)
            if not p:
                continue
            root = xmlb.load_file(p)
            zz = next((n for n in root.children if n.name == "zone" and (n.get("name") or "").lower() == zone_name.lower()), None)
            if zz is not None:
                zz.set("texture", f"textures/zoneshot/{stem}")
                zz.attrs.sort(key=lambda a: a[0])
                _write(proj, p, root)
    proj.backup(dst)
    with open(dst + ".tmp~", "wb") as f:
        f.write(data)
    os.replace(dst + ".tmp~", dst)
    return dst
