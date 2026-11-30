"""Catálogo das telas de loading (textures/loading): de quem é cada uma, onde o jogo usa e gravação.

Como o jogo escolhe (conferido no mod e no Game.exe):
  - Personagem: textures/loading/<número do traje> - o mesmo número da skin (0716 = traje 16 do personagem 07).
    O Game.exe monta 'textures/loading/%02d%02d' e aceita .igb ou .png.
  - Zona: data/zoneinfo.engb, zona com 'loading = textures/loading/boss_x' (telas de chefe, time_warp, menu).
  - Genéricas: char_load_01..05 (o Game.exe sorteia 'char_load_%02d').
  - Sistema: esrb, eula, legal, dnas, online, marvel_load (o Game.exe chama pelo nome), créditos (data/credits).
  - Galeria de extras: data/review_paths.engb, itens 'type = load' (nome + textura).
  - Sobra: telas de área (omega_c/_nc, murder_c...) e outras que nada cita.
Não depende de tkinter.
"""
from __future__ import annotations

import hashlib
import io
import os
import re
from dataclasses import dataclass, field

import xmlb

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(os.path.dirname(HERE), "cache", "loadscreens")
EXTS = (".igb", ".png", ".jpg")
SYSTEM = {"esrb", "eula", "legal", "dnas", "online", "marvel_load", "marvel_load_old", "save_load", "black",
          "credits01", "credits_splash", "main_menu"}
SECTIONS = ["Ato 1", "Ato 2", "Ato 3", "Ato 4", "Ato 5", "Personagens", "NPCs", "Genéricas (sorteadas)",
            "Menus e sistema", "Sem uso encontrado"]


@dataclass
class Screen:
    stem: str                     # nome sem extensão (0716, boss_grey...)
    paths: list                   # arquivos com esse nome (.igb/.png/.jpg)
    section: str = "Sem uso encontrado"
    sections: list = field(default_factory=list)
    hero_title: str = ""          # título como tela de personagem (quando também é tela de zona)  # todas as seções em que a tela aparece (zona e personagem, p.ex.)
    title: str = ""               # o que mostrar no cartão
    detail: list = field(default_factory=list)   # onde é usada (linhas)
    owners: list = field(default_factory=list)   # [(nome interno, nome exibido, 'herói'/'NPC', nome do traje)]
    zones: list = field(default_factory=list)    # [(ato, zona, nome da zona)]
    review: str = ""              # nome na galeria de extras (review_paths)
    missing: bool = False         # traje sem tela (o arquivo ainda não existe)

    @property
    def path(self) -> str | None:
        """O que o jogo usa: o .igb, senão .png, senão .jpg."""
        for e in EXTS:
            for p in self.paths:
                if p.lower().endswith(e):
                    return p
        return None

    @property
    def number(self) -> str:
        return self.stem if self.stem.isdigit() else ""


def loading_dir(proj) -> str:
    return os.path.join(proj.root, "textures", "loading")


def _files(proj) -> dict[str, list[str]]:
    d = loading_dir(proj)
    out: dict[str, list[str]] = {}
    if os.path.isdir(d):
        for f in sorted(os.listdir(d)):
            stem, ext = os.path.splitext(f)
            if ext.lower() in EXTS:
                out.setdefault(stem.lower(), []).append(os.path.join(d, f))
    return out


def _costumes(st) -> list[tuple[str, str]]:
    """[(número do traje, nome)] de uma entrada do herostat/npcstat."""
    first = st.get("skin")
    if not first:
        return []
    out = [(first, st.get("skin_01_name", ""))]
    for i in range(2, 13):
        suf = st.get(f"skin_{i:02d}")
        if suf:
            out.append((first[:-2] + suf, st.get(f"skin_{i:02d}_name", "")))
    return out


def catalog(proj) -> list[Screen]:
    files = _files(proj)
    scr: dict[str, Screen] = {s: Screen(s, p) for s, p in files.items()}

    def get(stem: str) -> Screen:
        stem = stem.lower()
        if stem not in scr:
            scr[stem] = Screen(stem, [], missing=True)
        return scr[stem]

    # personagens (herostat) e NPCs (npcstat): número do traje = nome da tela
    for kind, base in (("herói", "data/herostat"), ("NPC", "data/npcstat")):
        p = proj.resolve(base)
        if not p:
            continue
        for st in proj.load(p).children:
            if st.name != "stats" or not st.get("name"):
                continue
            disp = st.get("charactername") or st.get("name")
            for num, cname in _costumes(st):
                if kind == "NPC" and num.lower() not in scr:
                    continue  # NPC sem tela: não é falta (o jogo só mostra telas dos heróis do time)
                s = get(num)
                s.owners.append((st.get("name"), disp, kind, cname))
    # zonas (zoneinfo)
    zp = proj.resolve("data/zoneinfo")
    if zp:
        for z in proj.load(zp).children:
            v = (z.get("loading") or "").replace("\\", "/")
            if v.lower().startswith("textures/loading/"):
                s = get(v.split("/")[-1])
                s.zones.append((z.get("act") or "", z.get("name") or "", z.get("savename") or ""))
    # galeria de extras
    rp = proj.resolve("data/review_paths")
    if rp:
        for n in proj.load(rp).walk():
            if n.get("type") == "load" and (n.get("value") or "").lower().startswith("textures/loading/"):
                get(n.get("value").split("/")[-1]).review = n.get("name") or ""
    # classificar
    out = []
    for s in scr.values():
        heroes = [o for o in s.owners if o[2] == "herói"]
        if s.zones:
            acts = sorted({z[0] for z in s.zones})
            a = acts[0]
            s.section = f"Ato {a}" if a in "12345" and a else "Menus e sistema"
            s.title = " / ".join(z[2] or z[1].split("/")[-1] for z in s.zones)
            s.detail = [f"zona {z[1]} ({z[2]}), ato {z[0]}" for z in s.zones]
        elif heroes:
            s.section = "Personagens"
            s.title = heroes[0][1] + (f" - {heroes[0][3]}" if heroes[0][3] else "")
            s.detail = [f"{d} ({n}), traje {s.stem}" + (f" '{c}'" if c else "") for n, d, _k, c in heroes]
        elif s.owners:
            s.section = "NPCs"
            s.title = s.owners[0][1]
            s.detail = [f"NPC {d} ({n}), traje {s.stem}" for n, d, _k, _c in s.owners]
        elif re.match(r"^char_load_\d+$", s.stem):
            s.section, s.title = "Genéricas (sorteadas)", f"Genérica {s.stem[-2:]}"
            s.detail = ["o Game.exe sorteia char_load_01..05 quando não há tela de personagem"]
        elif s.stem in SYSTEM:
            s.section, s.title = "Menus e sistema", s.stem
            s.detail = ["tela de sistema (o Game.exe ou o menu chama pelo nome)"]
        elif s.stem.isdigit():
            s.section, s.title = "Sem uso encontrado", f"Traje {s.stem}"
            s.detail = [f"nenhum herói/NPC do mod tem o traje {s.stem} (sobra de personagem tirado)"]
        else:
            s.section, s.title = "Sem uso encontrado", s.stem
            s.detail = ["nenhum arquivo do mod cita esta tela (telas de área _c/_nc são sobra da versão de console)"]
        s.sections = [s.section]
        if s.zones and heroes:  # tela de personagem usada também numa zona: aparece nas duas seções
            s.sections.append("Personagens")
            s.hero_title = heroes[0][1] + (f" - {heroes[0][3]}" if heroes[0][3] else "")
            s.detail += [f"{d} ({n}), traje {s.stem}" for n, d, _k, _c in heroes]
        if s.review:
            s.detail.append(f"aparece na galeria de extras como '{s.review}'")
        if len(s.paths) > 1:
            s.detail.append("tem mais de um arquivo com esse nome: " + ", ".join(os.path.basename(p) for p in s.paths) +
                            " (o jogo usa o .igb)")
        if s.missing:
            s.detail.insert(0, "AINDA NÃO EXISTE: crie a tela (o jogo usa a genérica)")
        out.append(s)
    order = {k: i for i, k in enumerate(SECTIONS)}
    out.sort(key=lambda s: (order.get(s.section, 99), s.stem.zfill(8) if s.stem.isdigit() else s.stem))
    return out


# ------------------------------------------------------------------ imagens
def image(path: str):
    """RGBA (numpy) na orientação de exibição."""
    from galeria import core as gcore
    return gcore.loading_image(path)


def size_of(path: str) -> tuple[int, int]:
    if path.lower().endswith(".igb"):
        from galeria import igb
        with open(path, "rb") as f:
            return igb.texture_size(f.read())
    from PIL import Image
    with Image.open(path) as im:
        return im.size


def thumb(path: str, w: int = 240):
    """Miniatura (PIL) com cache em disco (cache/loadscreens), refeita quando o arquivo muda."""
    from PIL import Image
    st = os.stat(path)
    key = hashlib.md5(f"{os.path.abspath(path)}|{st.st_mtime_ns}|{st.st_size}|{w}".encode()).hexdigest()
    cp = os.path.join(CACHE, key + ".png")
    if os.path.isfile(cp):
        try:
            with Image.open(cp) as im:
                return im.copy()
        except Exception:
            pass
    im = Image.fromarray(image(path)).convert("RGB")
    im.thumbnail((w, w * 2), Image.LANCZOS)
    os.makedirs(CACHE, exist_ok=True)
    try:
        im.save(cp)
    except OSError:
        pass
    return im


def template(proj) -> str | None:
    """Um .igb de loading para servir de molde a uma tela nova (de preferência 2048x1024)."""
    from galeria import igb
    d = loading_dir(proj)
    best = None
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if re.match(r"^\d{3,7}\.igb$", f, re.I):
            p = os.path.join(d, f)
            try:
                with open(p, "rb") as fh:
                    w, h = igb.texture_size(fh.read())
            except Exception:
                continue
            if (w, h) == (2048, 1024):
                return p
            best = best or p
    return best


def write(proj, s: Screen, pil_image) -> str:
    """Grava a imagem na tela (mesmo formato e tamanho do arquivo atual; tela nova = .igb a partir de um molde)."""
    from PIL import Image, ImageOps
    cur = s.path
    if cur and not cur.lower().endswith(".igb"):
        with Image.open(cur) as im:
            size = im.size
        out = ImageOps.fit(pil_image.convert("RGB"), size, Image.LANCZOS)
        buf = io.BytesIO()
        out.save(buf, "PNG" if cur.lower().endswith(".png") else "JPEG", quality=95)
        data, dst = buf.getvalue(), cur
    else:
        from galeria import igb
        tpl = cur or template(proj)
        if not tpl:
            raise ValueError("não há nenhuma tela .igb no jogo para servir de molde")
        with open(tpl, "rb") as f:
            data = igb.replace_texture(f.read(), pil_image, True)
        dst = cur or os.path.join(loading_dir(proj), f"{s.stem}.igb")
    proj.backup(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".tmp~"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, dst)
    return dst


def export_png(s: Screen, dst: str):
    from PIL import Image
    Image.fromarray(image(s.path)).save(dst)


# ------------------------------------------------------------------ zonas
def zones(proj) -> list:
    zp = proj.resolve("data/zoneinfo")
    return [z for z in proj.load(zp).children if z.name == "zone"] if zp else []


def set_zone_loading(proj, zone_name: str, stem: str | None) -> list[str]:
    """Põe (ou tira, stem=None) a tela de loading de uma zona no zoneinfo (.engb/.xmlb/.itab). Devolve os arquivos."""
    base = os.path.join(proj.root, "data")
    done = []
    for ext in ("engb", "xmlb", "itab"):
        p = os.path.join(base, f"zoneinfo.{ext}")
        if not os.path.isfile(p):
            continue
        root = xmlb.load_file(p)
        z = next((n for n in root.children if n.name == "zone" and (n.get("name") or "").lower() == zone_name.lower()), None)
        if z is None:
            continue
        if stem:
            z.set("loading", f"textures/loading/{stem}")
        else:
            z.attrs[:] = [a for a in z.attrs if a[0] != "loading"]
        z.attrs.sort(key=lambda a: a[0])
        data = xmlb.write_binary(root)
        if not xmlb.read_binary(data).same_as(root):
            raise ValueError("o zoneinfo gerado não confere")
        proj.backup(p)
        with open(p + ".tmp~", "wb") as f:
            f.write(data)
        os.replace(p + ".tmp~", p)
        proj._cache.pop(p, None)
        done.append(p)
    return done
