"""Operações sobre personagens: remover poder, compilar (exportar) para uma pasta e clonar."""
from __future__ import annotations

import os
import re
import shutil
import textwrap

import xmlb
import zsnd
import transfer
from xmlb import Node
from project import effect_assets as pj_effect_assets
from project import (Project, Character, EFFECT_KEYS, SOUND_KEYS, MOVE_REF_KEYS, VAR_RE, norm, strip_ext,
                     reserve_stats)

IMG_EXTS = (".igb", ".png", ".tga", ".dds")


# ================================================================ remover poder
def remove_power_plan(char: Character, talent_name: str) -> transfer.Plan:
    proj = char.proj
    plan = transfer.Plan()
    plan.proj = plan.sproj = proj
    try:
        info = transfer.PowerInfo(proj, char, talent_name)
    except ValueError as e:
        plan.errors.append(str(e))
        return plan
    d_tal = proj.load(char.talents_path).clone()
    one_file = os.path.normcase(char.talents_path) == os.path.normcase(char.powerstyle_path)
    d_ps = d_tal if one_file else proj.load(char.powerstyle_path).clone()
    tl = info.talent_name.lower()
    removed_vars = set()
    for t in list(d_tal.children):
        if t.name == "talent" and t.get("name", "").lower() == tl:
            removed_vars = {n.get("name", "").lower() for n in t.walk() if n.name == "talentvalue"}
            d_tal.children.remove(t)
    gone = [m.get("name") for m in d_ps.children if m.name == "FightMove" and (m.get("name") or "").lower() in info.own]
    d_ps.children[:] = [m for m in d_ps.children if not (m.name == "FightMove" and (m.get("name") or "").lower() in info.own)]
    tal_notes = [f"- talento {info.talent_name}  ({info.talent.get('descname', '')})"]
    ps_notes = [f"- FightMove {n}" for n in gone]
    if one_file:
        plan.changes.append(transfer.FileChange(char.talents_path, d_tal, tal_notes + ps_notes))
    else:
        plan.changes.append(transfer.FileChange(char.talents_path, d_tal, tal_notes))
        plan.changes.append(transfer.FileChange(char.powerstyle_path, d_ps, ps_notes))
    # herostat do jogo: tira o talento inicial, se estiver lá
    hp = proj.herostat_path
    if hp and proj.kind == "jogo" and xmlb.is_xmlb(open(hp, "rb").read(8) + b"\0" * 16):
        hroot = proj.load(hp).clone()
        for s in hroot.children:
            if s.get("name", "").lower() == char.name.lower():
                hit = [t for t in s.children if t.name == "talent" and t.get("name", "").lower() == tl]
                if hit:
                    for t in hit:
                        s.children.remove(t)
                    plan.changes.append(transfer.FileChange(hp, hroot, [f"- talento inicial {info.talent_name} de {char.display}"]))
    elif any(t.name == "talent" and t.get("name", "").lower() == tl for t in char.stats.children):
        plan.warnings.append(f"o herostat deste personagem lista {info.talent_name} como talento inicial; tire de lá à mão")
    plan.info.append(f"REMOVER de {char.display}: {info.talent_name} ({info.talent.get('descname', '')})   move {info.main}")
    left = {(m.get("name") or "").lower() for m in d_ps.children if m.name == "FightMove"}
    dangling = sorted({a[1] for m in d_ps.children if m.name == "FightMove" for n in m.walk() for a in n.attrs
                       if a[0].lower() in MOVE_REF_KEYS and a[1].lower() in info.own and a[1].lower() not in left})
    if dangling:
        plan.warnings.append("outros moves ainda encadeiam para moves removidos: " + ", ".join(dangling))
    orphan = set()
    for r in (d_ps, d_tal):
        for n in r.walk():
            for _, v in n.attrs:
                if "%" in v:
                    orphan |= {x for x in VAR_RE.findall(v) if x.lower() in removed_vars}
    if orphan:
        plan.warnings.append("variáveis do talento removido ainda usadas em outros lugares: " + ", ".join("%" + o for o in sorted(orphan)))
    plan.warnings.append("efeitos, entidades, sons e animações do poder ficam nos arquivos (não atrapalham); só o talento e os moves saem")
    return plan


# ============================================================ arquivos do personagem
def _asset_candidates(value: str, prefixes=("", "models/", "textures/")) -> list[str]:
    v = value.replace("\\", "/").lstrip("/")
    base = strip_ext(v)
    out = []
    for pre in prefixes:
        out.append(pre + v)
        out += [pre + base + e for e in IMG_EXTS]
    return out


def character_files(char: Character, with_assets: bool = True) -> tuple[list[str], list[str]]:
    """Caminhos relativos de tudo que o personagem usa e existe na pasta, e a lista do que foi procurado e não existe."""
    proj = char.proj
    root = proj.root
    found: dict[str, str] = {}
    missing: list[str] = []

    def add(rel: str) -> bool:
        rel = rel.replace("\\", "/").lstrip("/")
        p = os.path.join(root, *rel.split("/"))
        if os.path.isfile(p):
            found.setdefault(rel.lower(), rel)
            if os.path.isfile(p + ".txt"):
                found.setdefault((rel + ".txt").lower(), rel + ".txt")
            return True
        return False

    def add_any(cands, label=None):
        for c in cands:
            if add(c):
                return True
        if label and label not in missing:
            missing.append(label)
        return False

    def add_bin(base, label=True):
        p = proj.resolve(base)
        if p:
            add(proj.rel(p))
        elif label and base not in missing:
            missing.append(base)
        return p

    for p in char.packages:
        add(proj.rel(p))
        try:
            pk = proj.load(p)
        except Exception:
            continue
        for c in pk.children:
            fn = c.get("filename", "").strip()
            if not fn:
                continue
            if c.name in ("actorskin", "actoranimdb"):
                add_any([f"actors/{fn}.igb"], f"actors/{fn}.igb")
            elif c.name == "model":
                add_any(_asset_candidates(fn, ("", "models/")), fn)
            elif c.name == "texture":
                add_any(_asset_candidates(fn, ("", "textures/")), fn)
            elif c.name in ("xml", "xml_talents", "fightstyle"):
                base = strip_ext(fn.replace("\\", "/")).split("/")[-1].lower()
                own = {char.name.lower(), re.sub(r"^\d+_", "", char.anims or "").lower(),
                       re.sub(r"^ps_", "", char.powerstyle or "", flags=re.I).lower()} - {""}
                if "/fightstyles/" in "/" + fn.replace("\\", "/").lower() and not any(s in base for s in own):
                    continue  # fightstyle comum do jogo (fightstyle_villain, fightstyle_default...): não vai junto
                add_bin(fn)
            elif c.name == "effect":
                add_bin("effects/" + fn)
    for p in [char.talents_path, char.powerstyle_path] + char.entity_paths:
        if p:
            add(proj.rel(p))
    effects = [e for e in char.referenced(EFFECT_KEYS) if norm(e).startswith("char/")]
    for e in effects:
        p = add_bin("effects/" + e)
        if p and with_assets:
            try:
                for kind, v in pj_effect_assets(proj.load(p)):
                    add_any(_asset_candidates(v, ("", "models/") if kind == "model" else ("", "textures/")),
                            f"{v}  (usado no efeito {e})")
            except Exception:
                pass
    for m in char.referenced({"model"}):
        add_any(_asset_candidates(m, ("", "models/")), m)
    for v in char.referenced({"interaction"}):
        add_bin(v)
        add(f"actors/{strip_ext(v).split('/')[-1]}.igb")
    if char.talents_path:
        try:
            for t in proj.load(char.talents_path).children:
                if t.get("icon_texture"):
                    add_any(_asset_candidates(t.get("icon_texture"), ("",)))
        except Exception:
            pass
    if char.sounddir:
        for b in (char.sounddir, re.sub(r"_m$", "", char.sounddir, flags=re.I) + "_v"):
            bp = zsnd.bank_path(root, b)
            if bp:
                add(proj.rel(bp))
            else:
                missing.append(f"banco de som {b}")
    for skin, _ in char.skins:
        add_any([f"actors/{skin}.igb"], f"actors/{skin}.igb")
        add(f"hud/hud_head_{skin}.igb")
        for d in ("ui/hud/characters", "ui/models/characters"):
            add(f"{d}/{skin}.igb")
    if char.skins:  # mannequin (<n>01) e telas de loading (<n>01..03) são do número do personagem, não do traje
        pre = char.skins[0][0][:-2]
        add(f"ui/models/mannequin/{pre}01.igb")
        for k in ("01", "02", "03"):
            add(f"textures/loading/{pre}{k}.igb")
    return sorted(found.values(), key=str.lower), missing


def herostat_snippet(char: Character) -> str:
    return xmlb.format_text(char.stats).replace("XMLB stats {", "   stats {", 1)


def default_readme(char: Character) -> str:
    """Texto inicial do LEIAME (o usuário pode reescrever na janela de compilar; a lista de arquivos é opcional)."""
    stat_file = stat_file_name(char)
    stat_game = "data/npcstat.engb" if char.is_npc else "data/herostat.engb"
    lines = [f"{char.display}  ({char.name})  -  {'NPC ' if char.is_npc else ''}gerado pelo MUA Studio", "",
             "INSTALAR: copie as pastas (actors, data, effects, packages, sounds...) para a pasta do jogo",
             f"e cole o conteúdo de {stat_file} dentro do {stat_game} do jogo.",
             "", f"skins: {', '.join(s for s, _ in char.skins)}",
             (f"powerstyle: {char.powerstyle}   som: {char.sounddir or '-'} (som de NPC costuma ficar no banco do mapa)"
              if char.is_npc else f"menulocation: {char.stats.get('menulocation', '-')}")]
    pw = powers_readme(char)
    if pw:
        lines += ["", pw.rstrip()]
    return "\n".join(lines) + "\n"


def file_list_text(files: list[str], missing: list[str]) -> str:
    lines = [f"ARQUIVOS ({len(files)}):"] + ["  " + f for f in files]
    if missing:
        lines += ["", "REFERENCIADOS MAS NÃO ENCONTRADOS NA PASTA DE ORIGEM (podem ser do jogo original):"] + ["  " + m for m in missing]
    return "\n".join(lines) + "\n"


def stat_file_name(char: Character) -> str:
    return "npcstat.txt" if char.is_npc else "herostat.txt"


def export_character(char: Character, out_dir: str, with_assets: bool = True, only: list[str] | None = None,
                     readme: str | None = None, readme_name: str = "LEIAME.txt", file_list: bool = True,
                     stat: bool = True) -> tuple[list[str], list[str]]:
    """Copia tudo que o personagem precisa para out_dir, na estrutura de pastas do jogo.
    only: copia só estes arquivos (caminhos relativos: só os alterados / só as pastas escolhidas).
    readme: texto do LEIAME (None = texto padrão; "" = não grava LEIAME). stat: grava o herostat.txt/npcstat.txt."""
    files, missing = character_files(char, with_assets)
    if only is not None:
        keep = {f.lower() for f in only}
        files = [f for f in files if f.lower() in keep]
    os.makedirs(out_dir, exist_ok=True)
    for rel in files:
        dst = os.path.join(out_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(os.path.join(char.proj.root, *rel.split("/")), dst)
    if stat:
        xmlb.write_text_file(os.path.join(out_dir, stat_file_name(char)), herostat_snippet(char))
    text = default_readme(char) if readme is None else readme
    if text.strip() and readme_name.strip():
        text = text.rstrip() + "\n"
        if file_list:
            text += "\n" + file_list_text(files, missing)
        xmlb.write_text_file(os.path.join(out_dir, readme_name.strip()), text)
    return files, missing


# ------------------------------------------------- registro da última compilação (para "só os alterados")
COMPILE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "compilados")


def _record_path(char: Character) -> str:
    label = re.sub(r"[^A-Za-z0-9_. -]", "_", getattr(char.proj, "label", "") or "jogo")
    return os.path.join(COMPILE_DIR, f"{label}__{char.name.lower()}{'_npc' if char.is_npc else ''}.json")


def load_compile_record(char: Character) -> dict:
    import json
    try:
        with open(_record_path(char), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_compile_record(char: Character, rec: dict):
    import json
    os.makedirs(COMPILE_DIR, exist_ok=True)
    with open(_record_path(char), "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1)


def _sha1(path: str) -> str:
    import hashlib
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha1_text(text: str) -> str:
    import hashlib
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def file_signature(path: str, old: list | None = None) -> list:
    """[tamanho, mtime, sha1]; reaproveita o sha1 antigo se tamanho e data não mudaram."""
    st = os.stat(path)
    if old and len(old) == 3 and old[0] == st.st_size and abs(old[1] - st.st_mtime) < 0.01:
        return old
    return [st.st_size, st.st_mtime, _sha1(path)]


def changed_files(char: Character, files: list[str], rec: dict, out_dir: str = "") -> tuple[set[str], str]:
    """Quais arquivos mudaram (em minúsculas; inclui herostat.txt/npcstat.txt). Com registro: desde a última
    compilação. Sem registro: comparado com out_dir (se já tem arquivos). Sem nada: todos. Devolve (conjunto, explicação)."""
    sigs = rec.get("files") or {}
    root = char.proj.root
    out = set()
    stat_rel = stat_file_name(char).lower()
    if sigs:
        for rel in files:
            old = sigs.get(rel.lower())
            try:
                new = file_signature(os.path.join(root, *rel.split("/")), old)
            except OSError:
                continue
            if not old or old[2] != new[2]:
                out.add(rel.lower())
        if rec.get("stat") != _sha1_text(herostat_snippet(char)):
            out.add(stat_rel)
        return out, f"desde a última compilação ({rec.get('when', '?')})"
    if out_dir and os.path.isdir(out_dir) and os.listdir(out_dir):
        for rel in files:
            src, dst = os.path.join(root, *rel.split("/")), os.path.join(out_dir, *rel.split("/"))
            try:
                if not os.path.isfile(dst) or os.path.getsize(src) != os.path.getsize(dst) or _sha1(src) != _sha1(dst):
                    out.add(rel.lower())
            except OSError:
                out.add(rel.lower())
        try:
            with open(os.path.join(out_dir, stat_file_name(char)), encoding="utf-8", errors="replace") as f:
                same = f.read().strip() == herostat_snippet(char).strip()
        except OSError:
            same = False
        if not same:
            out.add(stat_rel)
        return out, "comparando com o que já está na pasta de destino"
    return {f.lower() for f in files} | {stat_rel}, "nunca compilado: todos contam como alterados"


def record_compile(char: Character, copied: list[str], stat_written: bool, out_dir: str, extra: dict | None = None) -> dict:
    """Guarda a assinatura dos arquivos copiados agora (os não copiados continuam 'alterados' na próxima vez)."""
    import datetime
    rec = load_compile_record(char)
    sigs = rec.get("files") or {}
    root = char.proj.root
    for rel in copied:
        try:
            sigs[rel.lower()] = file_signature(os.path.join(root, *rel.split("/")), sigs.get(rel.lower()))
        except OSError:
            pass
    rec["files"] = sigs
    if stat_written:
        rec["stat"] = _sha1_text(herostat_snippet(char))
    rec["out"] = out_dir
    rec["when"] = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    rec.update(extra or {})
    save_compile_record(char, rec)
    return rec


# ====================================================================== clonar
class ClonePlan:
    def __init__(self):
        self.trees: list[tuple[str, Node]] = []  # (destino, árvore já reescrita)  -> compilados
        self.copies: list[tuple[str, str]] = []  # cópias binárias (origem, destino)
        self.animsets: list[tuple[str, str, str]] = []  # (origem, destino, nome novo do set)
        self.banks: list[tuple[str, str, str, str]] = []  # (origem, destino, banco antigo, banco novo)
        self.stats: Node | None = None
        self.snippet_path = ""
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.info: list[str] = []
        self.proj: Project | None = None
        self.sound_names: list[str] = []
        self.clash: list[str] = []  # arquivos que já existem e serão sobrescritos
        self.sound_prefixes: list[tuple[str, str]] = []  # (pasta antiga do som, pasta nova) em char/<pasta>/<nome>

    def describe(self) -> str:
        p = self.proj
        L = []
        if self.errors:
            L += ["NÃO É POSSÍVEL CRIAR:"] + [f"  ! {e}" for e in self.errors] + [""]
        if self.clash:
            L += [f"ATENÇÃO: {len(self.clash)} ARQUIVO(S) JÁ EXISTEM E SERÃO SOBRESCRITOS (os atuais vão para os backups):"]
            L += [f"  ! {c}" for c in self.clash] + [""]
        n = len(self.trees) + len(self.copies) + len(self.animsets) + len(self.banks)
        L += self.info + ["", f"ARQUIVOS GRAVADOS ({n})" + (":" if self.clash else ", nada existente é alterado:")]
        for d, _ in self.trees:
            L.append(f"  {p.rel(d)}   (reescrito e compilado)")
        for s, d, n in self.animsets:
            L.append(f"  {p.rel(d)}   (set de animações de {os.path.basename(s)})")
        for s, d, ob, nb in self.banks:
            L.append(f"  {p.rel(d)}   (banco de som de {ob})")
        for s, d in self.copies:
            L.append(f"  {p.rel(d)}   (cópia de {os.path.basename(s)})")
        L.append(f"  herostat do personagem: {self.snippet_path}")
        if self.warnings:
            L += ["", "PONTOS PARA CONFERIR:"] + [f"  * {w}" for w in self.warnings]
        return "\n".join(L)


def suggest_clone(char: Character) -> dict:
    """Valores iniciais para o formulário de clonagem."""
    prefixes: dict[str, int] = {}
    if char.talents_path:
        try:
            for t in char.proj.load(char.talents_path).children:
                m = re.match(r"^(.+?)_(p|power|outfit)\d+", t.get("name", ""), re.I)
                if m:
                    prefixes[m.group(1).lower()] = prefixes.get(m.group(1).lower(), 0) + 1
        except Exception:
            pass
    return {"name": char.name.lower(), "prefix": max(prefixes, key=prefixes.get) if prefixes else char.name.lower(),
            "num": char.skins[0][0][:-2] if char.skins else "", "bank": re.sub(r"_m$", "", char.sounddir, flags=re.I)}


def used_numbers(proj: Project) -> dict[str, str]:
    return {c.skins[0][0][:-2]: c.display for c in proj.characters if c.skins}


def clone_plan(src: Character, dst_proj: Project, new_name: str, display: str, new_prefix: str, new_num: str,
               new_bank: str, store_dir: str, overwrite: bool = False, share_bank: bool = False) -> ClonePlan:
    """share_bank: não cria banco de som; o clone continua usando o banco do personagem original."""
    plan = ClonePlan()
    plan.proj = dst_proj
    sproj = src.proj
    new_name, new_prefix, new_bank, new_num = new_name.strip().lower(), new_prefix.strip().lower(), new_bank.strip().lower(), new_num.strip()
    E = plan.errors
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,19}", new_name):
        E.append("nome interno: use letras minúsculas, números e _ (2 a 20 caracteres, começando por letra)")
    if not re.fullmatch(r"[a-z][a-z0-9]{1,15}", new_prefix):
        E.append("prefixo dos talentos: só letras e números, sem _ (ex.: glantern)")
    if not share_bank and not re.fullmatch(r"[a-z][a-z0-9]{1,5}", new_bank):
        E.append("banco de som: no máximo 6 caracteres antes do _m (letras e números)")
    if not re.fullmatch(r"\d{1,3}", new_num):
        E.append("número do personagem: 1 a 3 dígitos")
    if not src.skins or not src.talents_path or not src.powerstyle_path:
        E.append(f"{src.display} não tem skins, talentos ou powerstyle legíveis")
    if E:
        return plan
    taken = plan.warnings if overwrite else E  # com 'sobrescrever' ligado viram avisos
    for c in dst_proj.characters:
        if c.name.lower() == new_name:
            taken.append(f"já existe um personagem chamado '{new_name}' no herostat")
        if c.skins and c.skins[0][0][:-2] == new_num:
            taken.append(f"o número {new_num} já é usado por {c.display}: as skins dele seriam trocadas pelas do clone")
        if not share_bank and c.sounddir.lower() == new_bank + "_m":
            taken.append(f"o banco de som {new_bank}_m já é de {c.display}")
    old_name = src.name.lower()
    old_num = src.skins[0][0][:-2]
    old_bank = re.sub(r"_m$", "", src.sounddir.lower())
    skin_map = {s: new_num + s[len(old_num):] for s, _ in src.skins if s.startswith(old_num)}

    # "apelidos" do personagem nos nomes de arquivo: nem sempre o set de animação, o powerstyle e as
    # entidades usam o nome interno do herostat (ex.: herostat 'GreenLantern', set '13_glantern')
    stems = {old_name}
    if src.anims:
        stems.add(re.sub(r"^\d+_", "", src.anims).lower())
    stems.add(re.sub(r"^ps_", "", src.powerstyle, flags=re.I).lower())
    stems.add(os.path.basename(strip_ext(src.talents_path)).lower())
    for p in src.entity_paths:
        stems.add(re.sub(r"^ents_", "", os.path.basename(strip_ext(p)), flags=re.I).lower())
    stems = sorted({s for s in stems if len(s) >= 3}, key=len, reverse=True)
    stem_re = re.compile("|".join(re.escape(s) for s in stems), re.I)

    def owned(base: str) -> bool:
        return bool(stem_re.search(base)) or bool(re.match(rf"^{re.escape(old_num)}(?!\d)", base))

    def rename_base(b: str) -> str:
        """Nome de arquivo ligado ao personagem: troca o número no começo e o apelido pelo nome interno novo."""
        n = b
        if re.match(rf"^{re.escape(old_num)}(?!\d)", n):
            n = new_num + n[len(old_num):]
        n2 = stem_re.sub(new_name, n, count=1)
        if n2 == n and re.match(rf"^{re.escape(new_num)}_", n):  # set sem apelido reconhecível: <número>_<nome novo>...
            rest = n[len(new_num) + 1:]
            m = re.search(r"(_4_combat|_combat|_victim|_\d+)$", rest, re.I)
            n2 = f"{new_num}_{new_name}" + (m.group(1) if m else "")
        return n2

    # ---- identificadores exatos: talentos, variáveis, entidades ----------------------
    t_root = sproj.load(src.talents_path)
    ids: dict[str, str] = {}
    seg: dict[str, int] = {}
    names = [t.get("name", "") for t in t_root.children if t.name == "talent" and t.get("name")]
    varnames = sorted({n.get("name", "") for n in t_root.walk() if n.name == "talentvalue" and n.get("name")})
    for n in names + varnames:
        if "_" in n:
            seg[n.split("_")[0].lower()] = seg.get(n.split("_")[0].lower(), 0) + 1
    main_seg = {s for s, c in seg.items() if c >= 3} or set(seg)
    for n in names + varnames:
        head = n.split("_")[0].lower()
        ids[n.lower()] = (new_prefix + n[len(head):]) if "_" in n and head in main_seg else f"{new_prefix}_{n}"
    ent_files = list(src.entity_paths)
    for p in ent_files:
        try:
            for e in sproj.load(p).children:
                if e.get("name"):
                    en = e.get("name")
                    ids.setdefault(en.lower(), re.sub(re.escape(old_name), new_name, en, flags=re.I)
                                   if old_name in en.lower() else f"{new_prefix}_{en}")
        except Exception:
            pass
    id_re = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(re.escape(k) for k in sorted(ids, key=len, reverse=True)) + r")(?![A-Za-z0-9_])", re.I) if ids else None
    seg_re = re.compile(r"(?<![A-Za-z0-9_])(" + "|".join(re.escape(s) for s in sorted(main_seg, key=len, reverse=True)) + r")(?=_)", re.I) if main_seg else None

    # ---- caminhos ---------------------------------------------------------------------
    fx_folders = sorted({norm(e).split("/")[1] for e in src.referenced(EFFECT_KEYS) if norm(e).startswith("char/") and e.count("/") >= 2
                         and os.path.isdir(os.path.join(sproj.root, "effects", "char", norm(e).split("/")[1]))
                         and (old_name in norm(e).split("/")[1] or norm(e).split("/")[1] in main_seg)})
    path_map: list[tuple[str, str]] = []  # (prefixo antigo em minúsculas, novo)
    for f in fx_folders:
        path_map.append((f"char/{f}/", f"char/{new_name}/" if len(fx_folders) == 1 or f == fx_folders[0] else f"char/{rename_base(f)}/"))
    if share_bank:
        # os sons continuam no banco original: nenhuma referência de som muda de pasta
        keep_snd = True
    else:
        keep_snd = False
    if old_bank and not share_bank:
        path_map += [(f"char/{old_bank}_m/", f"char/{new_bank}_m/"), (f"char/{old_bank}_v/", f"char/{new_bank}_v/")]
    file_map: dict[str, str] = {}  # base de arquivo (minúsculas, sem extensão) -> nova base

    def map_file(rel_base: str, new_rel_base: str):
        file_map[norm(rel_base)] = new_rel_base

    tal_base = strip_ext(sproj.rel(src.talents_path))
    ps_base = strip_ext(sproj.rel(src.powerstyle_path))
    map_file(tal_base, f"data/talents/{new_name}")
    map_file(ps_base, f"data/powerstyles/ps_{new_name}")
    map_file(os.path.basename(ps_base), f"ps_{new_name}")
    ent_new: dict[str, str] = {}
    for p in ent_files:
        b = strip_ext(sproj.rel(p))
        base = os.path.basename(b)
        if not owned(base):
            continue  # arquivo de entidades compartilhado: continua apontando para o mesmo
        nb = f"data/entities/{rename_base(base)}"
        ent_new[p] = nb
        map_file(b, nb)
        map_file(base, os.path.basename(nb))
    tools_sets = [v for v in ([src.anims] + src.package_entries("actoranimdb")) if v]
    set_map: dict[str, str] = {}
    for v in tools_sets:
        if v.lower() in set_map:
            continue
        if owned(v) and os.path.isfile(os.path.join(sproj.root, "actors", v + ".igb")):
            set_map[v.lower()] = rename_base(v)
    inter = [strip_ext(v.replace("\\", "/")) for v in src.referenced({"interaction"})]
    for v in src.package_entries("fightstyle"):  # fightstyles de interação listados só no pacote
        b = strip_ext(v.replace("\\", "/"))
        if "powerstyles/" not in b.lower() and norm(b) not in {norm(x) for x in inter}:
            inter.append(b)
    for v in inter:
        base = v.split("/")[-1]
        if owned(base) and sproj.resolve(v):
            map_file(v, v[:len(v) - len(base)] + rename_base(base))
            map_file(base, rename_base(base))
    icon_map: dict[str, str] = {}
    for t in t_root.children:
        it = t.get("icon_texture")
        if it and old_name in it.lower() or (it and any(s in os.path.basename(it).lower() for s in main_seg)):
            b = strip_ext(it.replace("\\", "/"))
            icon_map[norm(b)] = b[:len(b) - len(os.path.basename(b))] + f"{new_name}_icons"

    def rw(v: str, key: str = "") -> str:
        if not v:
            return v
        if keep_snd and key in SOUND_KEYS:
            return v
        low = norm(v)
        for old, new in path_map:
            if low.startswith(old):
                return new + v.replace("\\", "/")[len(old):]
        b = norm(strip_ext(v))
        if b in file_map:
            return file_map[b] + v[len(strip_ext(v)):]
        if b in icon_map:
            return icon_map[b] + v[len(strip_ext(v)):]
        if b in set_map:
            return set_map[b]
        if v in skin_map:
            return skin_map[v]
        m = re.fullmatch(r"(.*hud_head_)(\d+)", v, re.I)
        if m and m.group(2) in skin_map:
            return m.group(1) + skin_map[m.group(2)]
        if key == "skin_filter":
            return " ".join(skin_map.get(x, x) for x in v.split())
        if id_re:
            v = id_re.sub(lambda mm: ids[mm.group(1).lower()], v)
        if seg_re:
            v = seg_re.sub(new_prefix, v)
        return v

    def rewrite(root: Node) -> Node:
        r = root.clone()
        for n in r.walk():
            for a in n.attrs:
                a[1] = rw(a[1], a[0].lower())
        return r

    droot = dst_proj.root

    def out(rel: str) -> str:
        return os.path.join(droot, *rel.split("/"))

    def tree(src_path: str, new_rel_base: str):
        ext = os.path.splitext(src_path)[1]
        try:
            plan.trees.append((out(new_rel_base + ext), rewrite(sproj.load(src_path))))
        except Exception as e:
            plan.warnings.append(f"não foi possível ler {sproj.rel(src_path)} ({e}); arquivo não clonado")

    tree(src.talents_path, f"data/talents/{new_name}")
    tree(src.powerstyle_path, f"data/powerstyles/ps_{new_name}")
    for p, nb in ent_new.items():
        tree(p, nb)
    for v in inter:
        if norm(v) in file_map:
            tree(sproj.resolve(v), file_map[norm(v)])
            ig = os.path.join(sproj.root, "actors", v.split("/")[-1] + ".igb")
            if os.path.isfile(ig):
                plan.animsets.append((ig, out(f"actors/{file_map[norm(v.split('/')[-1])]}.igb"), file_map[norm(v.split("/")[-1])]))
    for p in src.packages:
        m = re.match(r"^(.+?)_(\d+)(_nc)?\.pkgb$", os.path.basename(p), re.I)
        if m and m.group(2) in skin_map:
            tree(p, f"packages/generated/characters/{new_name}_{skin_map[m.group(2)]}{m.group(3) or ''}")
    for i, f in enumerate(fx_folders):
        d = os.path.join(sproj.root, "effects", "char", f)
        nf = path_map[i][1].split("/")[1]
        for fn in sorted(os.listdir(d)):
            if fn.lower().endswith((".xmlb", ".engb")):
                tree(os.path.join(d, fn), f"effects/char/{nf}/{fn.rsplit('.', 1)[0]}")
    for v, nv in set_map.items():
        plan.animsets.append((os.path.join(sproj.root, "actors", v + ".igb"), out(f"actors/{nv}.igb"), nv))
    for s, ns in skin_map.items():
        for rel in (f"actors/{s}.igb", f"hud/hud_head_{s}.igb"):
            sp = os.path.join(sproj.root, *rel.split("/"))
            if os.path.isfile(sp):
                plan.copies.append((sp, out(rel.replace(s, ns))))
    # mannequin (<n>01) e telas de loading (<n>01..03) são do número do personagem, não do traje
    for rel_o, rel_n in [(f"ui/models/mannequin/{old_num}01.igb", f"ui/models/mannequin/{new_num}01.igb")] + \
            [(f"textures/loading/{old_num}{k}.igb", f"textures/loading/{new_num}{k}.igb") for k in ("01", "02", "03")]:
        sp = os.path.join(sproj.root, *rel_o.split("/"))
        if os.path.isfile(sp):
            plan.copies.append((sp, out(rel_n)))
    for ob, nb in icon_map.items():
        for e in IMG_EXTS:
            sp = os.path.join(sproj.root, *(ob + e).split("/"))
            if os.path.isfile(sp):
                plan.copies.append((sp, out(nb + e)))
    for suf in ("_m", "_v"):
        bp = zsnd.bank_path(sproj.root, old_bank + suf) if old_bank and not share_bank else None
        if bp:
            lang = os.path.relpath(bp, os.path.join(sproj.root, "sounds")).split(os.sep)[0]
            nbn = new_bank + suf
            plan.banks.append((bp, out(f"sounds/{lang}/{nbn[0]}/{nbn[1]}/{nbn}{os.path.splitext(bp)[1]}"), old_bank + suf, nbn))
    # nomes de som conhecidos (para recalcular os códigos dentro do banco novo)
    snd = set()
    for c in sproj.characters:
        for p in [c.powerstyle_path] + (c.entity_paths if c is src else []):
            if not p:
                continue
            try:
                for n in sproj.load(p).walk():
                    for k, v in n.attrs:
                        if k.lower() in SOUND_KEYS and v.lower().startswith("char/") and v.count("/") >= 2:
                            snd.add(v.replace("\\", "/").split("/", 2)[2].lower())
            except Exception:
                pass
    plan.sound_names = sorted(snd)
    # pastas em que os sons do personagem podem ter sido nomeados (nem sempre é o nome do banco) e para onde vão
    for folder in dict.fromkeys([f"{old_bank}_m", f"{old_bank}_v"] + fx_folders + [old_name] + list(stems)):
        if folder.strip("_"):
            new_ref = rw(f"char/{folder}/x", "sound")
            plan.sound_prefixes.append((folder, new_ref.split("/")[1]))

    # ---- herostat --------------------------------------------------------------------
    st = src.stats.clone()
    for a in st.attrs:
        k = a[0].lower()
        if k == "name":
            a[1] = new_name
        elif k == "charactername":
            a[1] = display or new_name
        elif k == "powerstyle":
            a[1] = f"ps_{new_name}"
        elif k == "sounddir" and not share_bank:
            a[1] = f"{new_bank}_m"
        elif k == "skin":
            a[1] = skin_map.get(a[1], a[1])
        elif k == "characteranims":
            a[1] = set_map.get(a[1].lower(), a[1])
        elif k == "menulocation":
            a[1] = "0"
    for n in st.walk():
        if n is st:
            continue
        for a in n.attrs:
            a[1] = rw(a[1], a[0].lower())
    plan.stats = st
    plan.snippet_path = os.path.join(store_dir, f"{new_name}.txt")

    targets = [d for d, _ in plan.trees] + [d for _, d in plan.copies] + [d for _, d, _ in plan.animsets] + [d for _, d, _, _ in plan.banks]
    clash = [dst_proj.rel(t) for t in targets if os.path.exists(t)]
    if os.path.exists(plan.snippet_path):
        clash.append(plan.snippet_path)
    if clash and overwrite:
        plan.clash = clash
    elif clash:
        E.append(f"{len(clash)} arquivo(s) já existem (marque 'Permitir sobrescrever' para continuar): "
                 + ", ".join(clash[:8]) + (" ..." if len(clash) > 8 else ""))
    plan.info += [f"CLONAR {src.display} ({src.name})  ->  {display or new_name} ({new_name})",
                  f"número {old_num} -> {new_num}   skins: " + ", ".join(f"{a}->{b}" for a, b in skin_map.items()),
                  f"talentos: {', '.join(sorted(main_seg))}_...  ->  {new_prefix}_...   ({len(names)} talentos, {len(varnames)} variáveis)",
                  (f"banco de som: continua usando {old_bank}_m, o do original (nenhum banco novo é criado)" if share_bank else
                   f"banco de som: {old_bank}_m -> {new_bank}_m, criado do zero") if old_bank else "banco de som: a origem não tem sounddir",
                  f"efeitos: {', '.join('char/' + f for f in fx_folders) or '(nenhuma pasta própria)'} -> char/{new_name}"]
    if len(skin_map) < len(src.skins):
        plan.warnings.append("algumas skins da origem não começam com o número do personagem e não foram clonadas")
    plan.warnings.append("os .igb de skin são cópias com o nome novo; se alguma skin aparecer sem textura, o número antigo está gravado dentro do arquivo")
    plan.warnings.append("menulocation foi zerado: escolha a posição no editor de herostat ao colocar o personagem no jogo")
    return plan


def clone_apply(plan: ClonePlan, anim_tools=None) -> list[str]:
    if plan.errors:
        raise ValueError("; ".join(plan.errors))
    proj = plan.proj
    written = []
    for d, root in plan.trees:
        proj.save(d, root)
        written.append(d)
    for s, d in plan.copies:
        os.makedirs(os.path.dirname(d), exist_ok=True)
        proj.backup(d)
        shutil.copy2(s, d)
        written.append(d)
    for s, d, name in plan.animsets:
        os.makedirs(os.path.dirname(d), exist_ok=True)
        proj.backup(d)
        done = False
        if anim_tools is not None and anim_tools.available:
            try:
                built = anim_tools.assemble(s, set(), [], set_name=name)
                shutil.copy2(built, d)
                done = True
            except Exception as e:
                plan.warnings.append(f"set {os.path.basename(d)}: não consegui regravar com o nome novo ({e}); ficou como cópia simples")
            finally:
                anim_tools.cleanup()
        if not done:
            shutil.copy2(s, d)
        written.append(d)
    for s, d, ob, nb in plan.banks:
        # banco feito do zero: arquivo vazio e cada som copiado para ele já com o nome novo
        old = zsnd.Bank(s)
        names = set(plan.sound_names) | {  # nomes que o próprio jogo chama (falas e sons padrão)
            "epitaph", "bored", "cantgo", "cmdattackany", "cmdattacktarget", "cmdfollow", "iseeyou", "levelup", "lowhealth",
            "nopower", "nowork", "respaffirm", "tauntkd", "throwtaunt", "tooheavy", "victory", "xtreme", "pain", "death",
            "jump", "land", "pickup", "throw", "lift", "locked", "stats", "sight", "incoming", "flyloop", "footstep"}
        for i in range(len(old.sounds)):  # o nome do .wav de cada som também é candidato a nome
            st = os.path.splitext(old.file_name(i))[0].lower()
            names |= {st, st.replace(" ", "_"), re.sub(r"[ _]?\(?\d+\)?$", "", st)}
        # código antigo -> código novo (som simples, versões <nome>/***random***/N e o esquema antigo nome, nome+1...)
        known: dict[int, int] = {}
        have = {x[0] for x in old.sounds}
        suffix = ob[-2:]
        prefixes = [(ob, nb)] + [(a, b) for a, b in plan.sound_prefixes if a != ob and not (a.endswith(("_m", "_v")) and a[-2:] != suffix)]
        for old_folder, new_folder in prefixes:
            for n in names:
                if not n:
                    continue
                on, nn = f"char/{old_folder}/{n}", f"char/{new_folder}/{n}"
                ho, hn = zsnd.pjw_hash(on), zsnd.pjw_hash(nn)
                k = 0
                while ho + k in have and k < 32:
                    known.setdefault(ho + k, hn + k)
                    k += 1
                # falas com várias versões ficam em <nome>/***random***/0, /1, ... (o jogo sorteia uma)
                for k in range(32):
                    hv = zsnd.variant_hash(on, k, ho)
                    if hv in have:
                        known[hv] = zsnd.variant_hash(nn, k, hn)
                    elif k >= 10:
                        break
        new = zsnd.Bank.empty(d)
        cache: dict = {}
        hit, unnamed = 0, []
        for i, snd in enumerate(old.sounds):
            if snd[0] in known:
                new.add_from(old, i, known[snd[0]], cache)
                hit += 1
            else:
                new.add_from(old, i, snd[0], cache)
                unnamed.append(old.file_name(i))
        data = new.to_bytes()
        os.makedirs(os.path.dirname(d), exist_ok=True)
        proj.backup(d)
        with open(d + ".tmp~", "wb") as f:
            f.write(data)
        chk = zsnd.Bank(d + ".tmp~")
        if len(chk.sounds) != len(old.sounds) or any(chk.audio(i) != old.audio(i) for i in range(len(old.sounds))):
            os.remove(d + ".tmp~")
            raise zsnd.ZsndError(f"o banco novo {os.path.basename(d)} não conferiu com o original")
        os.replace(d + ".tmp~", d)
        plan.info.append(f"{os.path.basename(d)}: criado do zero com {len(old.sounds)} sons; {hit} com o nome novo (char/{nb}/...)")
        if unnamed:
            plan.warnings.append(f"{os.path.basename(d)}: {len(unnamed)} som(ns) foram copiados com o mesmo número que tinham no banco "
                                 f"original, porque o nome deles não é conhecido (o zsmeditor também mostra só o número): " + ", ".join(sorted(set(unnamed))[:18])
                                 + (" ..." if len(set(unnamed)) > 18 else ""))
        written.append(d)
    os.makedirs(os.path.dirname(plan.snippet_path), exist_ok=True)
    if os.path.isfile(plan.snippet_path):
        shutil.copy2(plan.snippet_path, plan.snippet_path + ".bak")
    xmlb.write_text_file(plan.snippet_path, xmlb.format_text(plan.stats).replace("XMLB stats {", "   stats {", 1))
    written.append(plan.snippet_path)
    # lista do que foi criado, para poder excluir o personagem depois sem adivinhar
    import json
    with open(os.path.splitext(plan.snippet_path)[0] + ".arquivos.json", "w", encoding="utf-8") as f:
        json.dump(sorted({proj.rel(w) for w in written if proj.owns(w)} | {proj.rel(w) + ".txt" for w in written
                                                                         if proj.owns(w) and os.path.isfile(w + ".txt")}), f, indent=1)
    return written


# ============================================================== excluir personagem criado
def created_files(char: Character) -> tuple[list[str], list[str]]:
    """(arquivos do personagem criado que podem ser apagados, arquivos mantidos por serem usados por outro personagem)."""
    import json
    proj = char.proj
    root = proj.root
    snippet = getattr(proj, "snippets", {}).get(char.name.lower(), "")
    manifest = os.path.splitext(snippet)[0] + ".arquivos.json" if snippet else ""
    rels: list[str] = []
    if manifest and os.path.isfile(manifest):
        try:
            with open(manifest, encoding="utf-8") as f:
                rels = [r for r in json.load(f) if isinstance(r, str)]
        except Exception:
            rels = []
    if not rels:  # personagem criado antes de existir a lista: só o que leva o nome ou o número dele
        name = char.name.lower()
        cand = [proj.rel(p) for p in char.packages + [char.talents_path, char.powerstyle_path] if p]
        cand += [proj.rel(p) for p in char.entity_paths if name in os.path.basename(p).lower()]
        for s, _ in char.skins:
            cand += [f"actors/{s}.igb", f"hud/hud_head_{s}.igb"]
        if char.skins:
            n = char.skins[0][0][:-2]
            cand += [f"ui/models/mannequin/{n}01.igb"] + [f"textures/loading/{n}{k}.igb" for k in ("01", "02", "03")]
        for d, pat in (("actors", name), ("textures/ui", name + "_icons")):
            full = os.path.join(root, *d.split("/"))
            if os.path.isdir(full):
                cand += [f"{d}/{f}" for f in os.listdir(full) if pat in f.lower()]
        fx = os.path.join(root, "effects", "char", name)
        if os.path.isdir(fx):
            cand += [f"effects/char/{name}/{f}" for f in os.listdir(fx)]
        if char.sounddir:
            for b in (char.sounddir, re.sub(r"_m$", "", char.sounddir, flags=re.I) + "_v"):
                bp = zsnd.bank_path(root, b)
                if bp:
                    cand.append(proj.rel(bp))
        rels = cand + [c + ".txt" for c in cand]
    # nunca apaga o que pertence a outro personagem do herostat
    others = []
    try:
        hs = proj.resolve("data/herostat")
        others = [Character(proj, s) for s in proj.load(hs).children if s.name == "stats" and s.get("name")
                  and s.get("name").lower() != char.name.lower()] if hs else []
    except Exception:
        pass
    protected = set()
    for o in others:
        for s, _ in o.skins:
            protected |= {f"actors/{s}.igb", f"hud/hud_head_{s}.igb"}
        for p in o.packages + [o.talents_path, o.powerstyle_path] + o.entity_paths:
            if p:
                protected |= {proj.rel(p).lower(), proj.rel(p).lower() + ".txt"}
        if o.anims:
            protected.add(f"actors/{o.anims.lower()}.igb")
        if o.sounddir:
            for b in (o.sounddir, re.sub(r"_m$", "", o.sounddir, flags=re.I) + "_v"):
                bp = zsnd.bank_path(root, b)
                if bp:
                    protected.add(proj.rel(bp).lower())
    protected = {p.lower() for p in protected}
    seen, files, kept = set(), [], []
    for r in rels:
        r = r.replace("\\", "/")
        if r.lower() in seen or not os.path.isfile(os.path.join(root, *r.split("/"))):
            continue
        seen.add(r.lower())
        (kept if r.lower() in protected else files).append(r)
    return sorted(files, key=str.lower), sorted(kept, key=str.lower)


def send_to_recycle_bin(path: str) -> bool:
    """Manda um arquivo ou pasta para a Lixeira do Windows (dá para restaurar de lá). False se não conseguiu."""
    if os.name != "nt" or not os.path.exists(path):
        return False
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p),
                    ("lpszProgressTitle", wintypes.LPCWSTR)]

    op = SHFILEOPSTRUCTW()
    op.wFunc = 3  # FO_DELETE
    op.pFrom = os.path.abspath(path) + "\0"  # lista terminada em dois zeros
    op.fFlags = 0x40 | 0x10 | 0x04 | 0x400  # FOF_ALLOWUNDO (Lixeira) | sem perguntas | silencioso | sem janelas de erro
    try:
        r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    except Exception:
        return False
    return r == 0 and not op.fAnyOperationsAborted and not os.path.exists(path)


def delete_created(char: Character, remove_files: bool) -> dict:
    """Tira o personagem da aba Criados. Com remove_files, antes de apagar qualquer coisa compila o personagem numa
    pasta (como 'Compilar personagem') e manda essa pasta para a Lixeira do Windows; depois apaga os arquivos dele do
    jogo (cada um também vai para a pasta de backups) e tira o bloco dele do herostat do jogo."""
    proj = char.proj
    out = {"files": 0, "herostat": False, "kept": [], "compiled": "", "recycled": False}
    if remove_files:
        import time as _t
        stamp = _t.strftime("%Y-%m-%d %H%M")
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "excluidos")
        folder = os.path.join(base, re.sub(r'[\\/:*?"<>|]', "_", f"{char.display} ({char.name}) - excluído {stamp}"))
        export_character(char, folder)  # se falhar, nada foi apagado ainda
        out["compiled"] = folder
        out["recycled"] = send_to_recycle_bin(folder)
        if not out["recycled"]:
            out["compiled"] = folder  # sem Lixeira: a pasta fica em tools/MUAStudio/excluidos
        files, kept = created_files(char)
        out["kept"] = kept
        for r in files:
            p = os.path.join(proj.root, *r.split("/"))
            proj.backup(p)
            os.remove(p)
            proj._cache.pop(p, None)
            out["files"] += 1
        fx = os.path.join(proj.root, "effects", "char", char.name.lower())
        if os.path.isdir(fx) and not os.listdir(fx):
            os.rmdir(fx)
        hs = proj.resolve("data/herostat")
        if hs:
            root = proj.load(hs).clone()
            hit = [s for s in root.children if s.name == "stats" and s.get("name", "").lower() == char.name.lower()]
            if hit:
                for s in hit:
                    reserve_stats(s)  # o bloco fica guardado fora do jogo
                    root.children.remove(s)
                proj.save(hs, root)
                out["herostat"] = True
    snippet = getattr(proj, "snippets", {}).get(char.name.lower())
    if snippet and os.path.isfile(snippet):
        gone = os.path.join(os.path.dirname(snippet), "excluidos")
        os.makedirs(gone, exist_ok=True)
        for p in (snippet, os.path.splitext(snippet)[0] + ".arquivos.json", snippet + ".bak"):
            if os.path.isfile(p):
                os.replace(p, os.path.join(gone, os.path.basename(p)))
    return out


# ================================================== organizar poderes (requisitos e tiers)
# Tabelas padrão da comunidade: requisito = [(nível do poder, nível do personagem)], tiers = [(custo, quantidade, hard?)]
_T = lambda *t: [(c, n, False) for c, n in t] + [(3, 4, True), (4, 1, True)]
SLOT_TABLES = {
    "padrao": {  # até 5 poderes + 2 boosts + xtreme
        "power": [
            ([(1, 1), (5, 13), (6, 16), (9, 25), (10, 28), (14, 52), (15, 72)], _T((1, 5), (2, 4), (3, 1))),
            ([(1, 5), (5, 14), (6, 17), (9, 26), (10, 29), (14, 53), (15, 73)], _T((1, 5), (2, 4), (3, 1))),
            ([(1, 10), (3, 13), (4, 16), (7, 25), (8, 28), (12, 52), (13, 72)], _T((1, 3), (2, 4), (3, 1))),
            ([(1, 17), (4, 26), (5, 29), (9, 53), (10, 73)], _T((2, 4), (3, 1))),
            ([(1, 20), (3, 26), (4, 29), (8, 53), (9, 73)], _T((2, 3), (3, 1)))],
        "boost": [
            ([(1, 2), (5, 14), (6, 17), (9, 26), (10, 29), (14, 53), (15, 73)], _T((1, 5), (2, 4), (3, 1))),
            ([(1, 14), (2, 17), (5, 26), (6, 29), (10, 53), (11, 73)], _T((1, 1), (2, 4), (3, 1)))]},
    "estendido": {  # até 7 poderes + 3 boosts + xtreme (máximo de 10 no total)
        "power": [
            ([(1, 1), (5, 13), (6, 16), (9, 25), (10, 28), (14, 52), (15, 72)], _T((1, 5), (2, 4), (3, 1))),
            ([(1, 5), (5, 14), (6, 17), (9, 26), (10, 29), (14, 53), (15, 73)], _T((1, 5), (2, 4), (3, 1))),
            ([(1, 10), (3, 13), (4, 16), (7, 25), (8, 28), (12, 52), (13, 72)], _T((1, 3), (2, 4), (3, 1))),
            ([(1, 15), (2, 18), (5, 27), (6, 30), (10, 53), (11, 73)], _T((1, 1), (2, 4), (3, 1))),
            ([(1, 17), (4, 26), (5, 29), (9, 53), (10, 73)], _T((2, 4), (3, 1))),
            ([(1, 20), (3, 26), (4, 29), (8, 53), (9, 73)], _T((2, 3), (3, 1))),
            ([(1, 23), (2, 26), (3, 29), (7, 53), (8, 73)], _T((2, 2), (3, 1)))],
        "boost": [
            ([(1, 2), (5, 14), (6, 17), (9, 26), (10, 29), (14, 53), (15, 73)], _T((1, 5), (2, 4), (3, 1))),
            ([(1, 7), (4, 14), (5, 17), (8, 26), (9, 29), (13, 53), (14, 73)], _T((1, 4), (2, 4), (3, 1))),
            ([(1, 14), (2, 17), (5, 26), (6, 29), (10, 53), (11, 73)], _T((1, 1), (2, 4), (3, 1)))]},
}
XTREME_SLOT = ([(1, 10), (8, 45)], [(2, 1, False), (0, 7, False)])
KIND_LABEL = {"power": "Poder", "boost": "Boost", "xtreme": "Xtreme"}


def talent_kind(t: Node) -> str:
    ty, pw = (t.get("type") or "").lower(), (t.get("power") or "").lower()
    if "xtreme" in ty or "xtreme" in pw:
        return "xtreme"
    return "boost" if ty == "boost" else "power"


def power_talents(char: Character) -> list[tuple[str, str, str, str]]:
    """[(talento, nome exibido, tipo detectado, nível de desbloqueio atual)] dos talentos com poder, na ordem do arquivo."""
    out = []
    if not char.talents_path:
        return out
    for t in char.proj.load(char.talents_path).children:
        if t.name == "talent" and t.get("power"):
            req = _req_var(t)
            vals = [n for n in t.walk() if n.name == "talentvalue" and req and n.get("name", "").lower() == req.lower()]
            first = min(vals, key=lambda n: int(n.get("level", "99") or 99)).get("value", "?") if vals else "?"
            out.append((t.get("name", ""), t.get("descname", ""), talent_kind(t), first))
    return out


def _req_var(t: Node) -> str | None:
    for lv in t.children:
        if lv.name == "level":
            for r in lv.children:
                if r.name == "require" and (r.get("cat") or "").lower() == "level":
                    m = VAR_RE.search(r.get("level", ""))
                    return m.group(1) if m else None
    return None


def slot_tables(order: list[tuple[str, str]]) -> tuple[str, dict[str, tuple]]:
    """order = [(talento, 'power'|'boost'|'xtreme')] na ordem desejada. Devolve (nome da tabela, {talento: (req, tiers, rótulo)})."""
    powers = [t for t, k in order if k == "power"]
    boosts = [t for t, k in order if k == "boost"]
    xt = [t for t, k in order if k == "xtreme"]
    mode = "padrao" if len(powers) <= 5 and len(boosts) <= 2 else "estendido"
    tab = SLOT_TABLES[mode]
    if len(powers) > len(tab["power"]) or len(boosts) > len(tab["boost"]) or len(xt) > 1:
        raise ValueError(f"a regra cobre no máximo 7 poderes, 3 boosts e 1 xtreme (você tem {len(powers)}, {len(boosts)} e {len(xt)})")
    res = {}
    for i, t in enumerate(powers):
        res[t.lower()] = tab["power"][i] + (f"{i + 1}º Poder",)
    bt = tab["boost"]
    if mode == "estendido" and len(boosts) == 2:
        bt = [bt[0], bt[2]]  # a tabela do '2º boost' só vale quando há três
    for i, t in enumerate(boosts):
        res[t.lower()] = bt[i] + (f"{i + 1}º Boost",)
    for t in xt:
        res[t.lower()] = XTREME_SLOT + ("Xtreme",)
    return mode, res


def organize_plan(char: Character, order: list[tuple[str, str]], rescale: bool = True, reorder: bool = True) -> transfer.Plan:
    proj = char.proj
    plan = transfer.Plan()
    plan.proj = plan.sproj = proj
    try:
        mode, slots = slot_tables(order)
    except ValueError as e:
        plan.errors.append(str(e))
        return plan
    root = proj.load(char.talents_path).clone()
    talents = {t.get("name", "").lower(): t for t in root.children if t.name == "talent"}
    notes = []
    total = len(order)
    plan.info.append(f"ORGANIZAR PODERES de {char.display}: tabela {'padrão (até 5 poderes + 2 boosts)' if mode == 'padrao' else 'estendida (até 7 poderes + 3 boosts)'}"
                     f", {total} no total")
    if total > 10:
        plan.warnings.append(f"{total} poderes no total: acima de 10 o jogo trava para quem joga no teclado")
    for name, _kind in order:
        t = talents.get(name.lower())
        if t is None:
            plan.errors.append(f"talento '{name}' não existe no arquivo")
            continue
        req, tiers, label = slots[name.lower()]
        new_max = req[-1][0]
        tv = next((c for c in t.children if c.name == "talentvalues"), None)
        if tv is None:
            tv = Node("talentvalues")
            t.children.insert(0, tv)
        lv = next((c for c in t.children if c.name == "level"), None)
        if lv is None:
            lv = Node("level")
            t.children.append(lv)
        var = _req_var(t)
        if not var:
            var = f"{t.get('name')}_req"
            rq = next((r for r in lv.children if r.name == "require" and (r.get("cat") or "").lower() == "level"), None)
            if rq is None:
                rq = Node("require", [["cat", "level"]])
                lv.children.append(rq)
            rq.set("level", f"%{var}")
        # --- demais variáveis: reescala para o novo número de níveis ---------------
        groups: dict[str, list[Node]] = {}
        for n in tv.children:
            if n.name == "talentvalue" and n.get("name"):
                groups.setdefault(n.get("name"), []).append(n)
        old_levels = [int(n.get("level")) for g, ns in groups.items() if g.lower() != var.lower() for n in ns if (n.get("level") or "").isdigit()]
        old_max = max(old_levels) if old_levels else new_max
        scaled = []
        new_children = [c for c in tv.children if not (c.name == "talentvalue" and c.get("name"))]
        new_children += [Node("talentvalue", [["level", str(l)], ["name", var], ["value", str(v)]]) for l, v in req]
        for g, ns in groups.items():
            if g.lower() == var.lower():
                continue
            if not rescale or old_max == new_max or len(ns) < 2 or not all((n.get("level") or "").isdigit() for n in ns):
                new_children += ns
                continue
            # mesmos pontos e mesmos valores, só com o nível levado para a nova escala (1 continua 1, o último vira o novo máximo)
            ns = sorted(ns, key=lambda n: int(n.get("level")))
            placed: dict[int, Node] = {}
            for n in ns:
                c = n.clone()
                nl = int(round(1 + (int(n.get("level")) - 1) * (new_max - 1) / max(old_max - 1, 1)))
                c.set("level", str(max(1, min(new_max, nl))))
                placed[int(c.get("level"))] = c
            new_children += [placed[k] for k in sorted(placed)]
            scaled.append(g)
        tv.children[:] = new_children
        # --- tiers --------------------------------------------------------------------
        first_tier = next((i for i, c in enumerate(lv.children) if c.name == "tier"), 0)
        rest = [c for c in lv.children if c.name != "tier"]
        new_tiers = []
        for cost, count, hard in tiers:
            n = Node("tier", [["cost", str(cost)], ["count", str(count)]])
            if hard:
                n.attrs.append(["difficulty", "hard"])
            new_tiers.append(n)
        lv.children[:] = rest[:first_tier] + new_tiers + rest[first_tier:]
        notes.append(f"{label}: {t.get('descname') or name} ({name})  desbloqueia no nível {req[0][1]}, {new_max} níveis de poder, "
                     f"{len(tiers)} tiers" + (f"; valores reescalados de {old_max} para {new_max} níveis: {', '.join(scaled)}" if scaled else ""))
    if plan.errors:
        return plan
    if reorder:
        picked = [talents[n.lower()] for n, _ in order]
        ids = {id(t) for t in picked}
        first = next(i for i, c in enumerate(root.children) if id(c) in ids)
        before = [c for c in root.children[:first] if id(c) not in ids]
        after = [c for c in root.children[first:] if id(c) not in ids]
        root.children[:] = before + picked + after
        notes.append("talentos reordenados no arquivo: " + ", ".join(n for n, _ in order))
    plan.changes.append(transfer.FileChange(char.talents_path, root, notes))
    plan.warnings.append("os valores de dano e custo foram mantidos nos pontos equivalentes da curva; confira se os números finais fazem sentido para o novo lugar do poder")
    return plan


def _interp(defs: list[Node], pos: float) -> str | None:
    pts = []
    for d in defs:
        try:
            pts.append((int(d.get("level")), float(d.get("value"))))
        except (TypeError, ValueError):
            return None
    if not pts:
        return None
    pts.sort()
    if pos <= pts[0][0]:
        v = pts[0][1]
    elif pos >= pts[-1][0]:
        v = pts[-1][1]
    else:
        v = pts[-1][1]
        for (l0, v0), (l1, v1) in zip(pts, pts[1:]):
            if l0 <= pos <= l1:
                v = v0 + (v1 - v0) * (pos - l0) / (l1 - l0 or 1)
                break
    whole = all(abs(p[1] - round(p[1])) < 1e-9 for p in pts)
    return str(int(round(v))) if whole else f"{v:.2f}".rstrip("0").rstrip(".")


# ============================================================ efeitos e models do personagem
MODEL_KEYS = {"model", "modelname"}


def _model_path(proj: Project, value: str) -> str | None:
    for c in _asset_candidates(value, ("", "models/")):
        p = os.path.join(proj.root, *c.split("/"))
        if os.path.isfile(p) and c.lower().endswith(".igb"):
            return p
    return None


def char_effects(char: Character) -> list[tuple[str, str | None, bool]]:
    """[(referência char/<pasta>/<nome>, caminho ou None, usado pelo personagem?)]: os que ele usa e os da pasta dele."""
    proj = char.proj
    used = {norm(v): v.replace("\\", "/") for v in char.referenced(EFFECT_KEYS) if norm(v).startswith("char/")}
    out = {k: (v, proj.effect_path(v), True) for k, v in used.items()}
    folders = {transfer.effects_folder(char)}  # só a pasta do próprio personagem (efeitos emprestados de outro não contam)
    for f in folders:
        d = os.path.join(proj.root, "effects", "char", f)
        if not os.path.isdir(d):
            continue
        for fn in os.listdir(d):
            if fn.lower().endswith((".xmlb", ".engb")):
                ref = f"char/{f}/{fn.rsplit('.', 1)[0]}"
                out.setdefault(norm(ref), (ref, os.path.join(d, fn), False))
    return sorted(out.values(), key=lambda x: (not x[2], x[0].lower()))


def char_models(char: Character) -> list[tuple[str, str | None, str]]:
    """[(referência, caminho ou None, onde é usado)] dos models do personagem: boltons do herostat, moves, entidades,
    efeitos e pacotes (sem os HUDs)."""
    proj = char.proj
    found: dict[str, list] = {}

    def add(v: str, where: str):
        v = v.strip().replace("\\", "/")
        if not v or v.startswith("%") or norm(v).startswith("hud/"):
            return
        k = norm(strip_ext(v)).removeprefix("models/")
        if k not in found:
            found[k] = [v, _model_path(proj, v), []]
        if where not in found[k][2]:
            found[k][2].append(where)

    for n in char.stats.walk():
        if n.name.lower() == "bolton" and n.get("model"):
            add(n.get("model"), "bolton (herostat)")
    for p, where in [(char.powerstyle_path, "powerstyle")] + [(e, "entidades") for e in char.entity_paths]:
        if not p:
            continue
        try:
            for n in proj.load(p).walk():
                for k, v in n.attrs:
                    if k.lower() in MODEL_KEYS:
                        add(v, where)
        except Exception:
            pass
    for ref, p, used in char_effects(char):
        if p and used:
            try:
                for n in proj.load(p).walk():
                    for k, v in n.attrs:
                        if k.lower() in MODEL_KEYS:
                            add(v, f"efeito {ref.split('/')[-1]}")
            except Exception:
                pass
    for v in char.package_entries("model"):
        add(v, "pacote")
    return sorted(((v, p, ", ".join(w)) for v, p, w in found.values()), key=lambda x: x[0].lower())


def _same(a: str, b: str) -> bool:
    with open(a, "rb") as f, open(b, "rb") as g:
        return f.read() == g.read()


def copy_resources_plan(src: Character, dst: Character, effects: list[str], models: list[str],
                        rename_models: bool = False, add_to_pkg: bool = True) -> transfer.Plan:
    """Copia efeitos (para effects/char/<pasta do destino>/) e models (mesmo caminho em outra pasta de jogo, ou com o
    prefixo do destino) e, se pedido, acrescenta-os aos pacotes do destino para serem pré-carregados."""
    sproj, proj = src.proj, dst.proj
    plan = transfer.Plan()
    plan.proj, plan.sproj = proj, sproj
    cross = os.path.normcase(sproj.root) != os.path.normcase(proj.root)
    folder = transfer.effects_folder(dst)
    queued: set[str] = set()
    new_fx, new_models = [], []

    def queue(sp: str, dp: str) -> bool:
        if os.path.normcase(dp) in queued or (os.path.isfile(dp) and _same(sp, dp)):
            return False
        queued.add(os.path.normcase(dp))
        plan.copies.append((sp, dp))
        return True

    for ref in effects:
        sp = sproj.effect_path(ref)
        if not sp:
            plan.warnings.append(f"efeito não encontrado na origem: {ref}")
            continue
        base = ref.replace("\\", "/").split("/")[-1]
        ext = os.path.splitext(sp)[1]

        def tgt(b):
            return os.path.join(proj.root, "effects", "char", folder, b + ext)

        name = base
        if os.path.isfile(tgt(name)) and not _same(sp, tgt(name)):
            # o destino já tem um efeito diferente com esse nome: o copiado ganha o nome de quem está dando
            pre = src.name.lower()
            name = base if base.lower().startswith(pre + "_") else f"{pre}_{base}"
            i = 2
            while os.path.isfile(tgt(name)) and not _same(sp, tgt(name)):
                name, i = f"{pre}_{base}_{i}", i + 1
            who = effect_usage(dst).get(f"char/{folder}/{base}".lower(), [])
            plan.warnings.append(f"{dst.display} já tem um efeito char/{folder}/{base} diferente"
                                 + (f" (usado por: {', '.join(who)})" if who else "")
                                 + f"; o copiado entra como char/{folder}/{name} e o dele fica intacto")
        new_ref = f"char/{folder}/{name}"
        if not queue(sp, tgt(name)):
            plan.info.append(f"{new_ref}: o destino já tem esse efeito igual")
        new_fx.append(new_ref)
        if cross:  # texturas e models usados dentro do efeito
            try:
                for n in sproj.load(sp).walk():
                    for k, v in n.attrs:
                        if v.strip() and ("texture" in k.lower() or k.lower() in MODEL_KEYS):
                            for c in _asset_candidates(v):
                                s2 = os.path.join(sproj.root, *c.split("/"))
                                if os.path.isfile(s2):
                                    d2 = os.path.join(proj.root, *c.split("/"))
                                    if not os.path.isfile(d2):
                                        queue(s2, d2)
                                    break
            except Exception:
                pass

    for ref in models:
        sp = _model_path(sproj, ref)
        if not sp:
            plan.warnings.append(f"model não encontrado na origem: {ref}")
            continue
        rel = os.path.relpath(sp, sproj.root).replace("\\", "/")
        if rename_models:
            d, b = os.path.split(rel)
            pre = dst.name.lower() + "_"
            rel = f"{d}/{b if b.lower().startswith(pre) else pre + b}"
        dp = os.path.join(proj.root, *rel.split("/"))
        if not cross and not rename_models:
            plan.info.append(f"{strip_ext(rel)}: mesma pasta de jogo, o destino já pode usar este model pelo mesmo caminho")
        elif os.path.isfile(dp) and not rename_models and not _same(sp, dp):
            # outra pasta de jogo já tem um model diferente com esse caminho: entra com o nome de quem está dando
            d, b = os.path.split(rel)
            pre = src.name.lower() + "_"
            new_rel = f"{d}/{b if b.lower().startswith(pre) else pre + b}"
            plan.warnings.append(f"{rel} já existe no destino com outro conteúdo; o copiado entra como {new_rel} e o dele fica intacto")
            rel = new_rel
            queue(sp, os.path.join(proj.root, *rel.split("/")))
        else:
            queue(sp, dp)
        new_models.append(strip_ext(rel))

    if add_to_pkg and (new_fx or new_models):
        pkg_fx = False
        for p in dst.combat_packages:
            try:
                r = proj.load(p).clone()
            except Exception as e:
                plan.warnings.append(f"pacote ilegível: {proj.rel(p)} ({e})")
                continue
            have = {(c.name, norm(strip_ext(c.get("filename", "")))) for c in r.children}
            has_fx = any(c.name == "effect" for c in r.children)
            pkg_fx |= has_fx
            notes = []
            for kind, vals in (("effect", new_fx if has_fx else []), ("model", new_models)):
                for v in vals:
                    if (kind, norm(v)) not in have:
                        r.children.append(Node(kind, [["filename", v]]))
                        have.add((kind, norm(v)))
                        notes.append(f"{kind} = {v}")
            if notes:
                plan.changes.append(transfer.FileChange(p, r, notes))
        if new_fx and not pkg_fx:
            plan.info.append("os pacotes do destino não listam efeitos (o jogo os carrega pelo caminho); só os models entram nos pacotes")
    plan.info[0:0] = [f"{src.display}{f' [{sproj.label}]' if cross else ''}  ->  {dst.display}{f' [{proj.label}]' if cross else ''}", ""]
    if new_fx:
        plan.info.append("efeitos para usar no destino (effect = ... ;): " + ", ".join(new_fx))
    if new_models:
        plan.info.append("models para usar no destino (model = ... ;): " + ", ".join(new_models))
    if not effects and not models:
        plan.errors.append("nada selecionado")
    return plan


# ============================================================ quem usa cada efeito
_USAGE_CACHE: dict = {}


def effect_usage(char: Character) -> dict[str, list[str]]:
    """{efeito (minúsculas, char/<pasta>/<nome>): [quem usa]}. 'Quem' é o nome do poder (descname do talento) para os
    moves de poder, o nome do move para ataques comuns, e 'entidade X' para efeitos de entidades que nenhum move dispara.
    Segue os eventos do powerstyle e as entidades que cada move lança."""
    proj = char.proj
    files = [p for p in [char.powerstyle_path] + char.entity_paths if p]
    key = (proj.root, char.name, char.is_npc, tuple((p, os.path.getmtime(p)) for p in files if os.path.isfile(p)))
    if key in _USAGE_CACHE:
        return _USAGE_CACHE[key]
    usage: dict[str, list[str]] = {}

    def add(ref: str, who: str):
        r = norm(ref)
        if r and who not in usage.setdefault(r, []):
            usage[r].append(who)

    def fx_of(node: Node) -> list[str]:
        return [v for n in node.walk() for k, v in n.attrs if k.lower() in EFFECT_KEYS and v.strip() and not v.startswith("%")]

    ents: dict[str, Node] = {}
    for p in char.entity_paths:
        try:
            for e in proj.load(p).children:
                if e.get("name"):
                    ents.setdefault(e.get("name").lower(), e)
        except Exception:
            pass
    events: dict[str, Node] = {}
    moves: list[Node] = []
    if char.powerstyle_path:
        try:
            for n in proj.load(char.powerstyle_path).children:
                if n.name == "event" and n.get("name"):
                    events[n.get("name").lower()] = n
                elif n.name == "FightMove":
                    moves.append(n)
        except Exception:
            pass
    # dono de cada move: o talento dele; moves sem talento herdam o poder de quem encadeia para eles (ex.: o xtreme)
    owner: dict[str, str] = {}
    succ: dict[str, set[str]] = {}
    for m in moves:
        nm = (m.get("name") or "").lower()
        t = char.talent_for_move(m) if not char.is_npc else None
        if t is not None:
            owner[nm] = t.get("descname") or t.get("name")
        for n in m.walk():
            for k, v in n.attrs:
                if (k.lower() in MOVE_REF_KEYS and (n is m or n.name == "chain")) or k.lower() in ("startnode", "nodename", "nextnode"):
                    succ.setdefault(nm, set()).add(v.lower())
    common = {"idle", "run", "walk", "jog", "null", "powers", "flying", "jump", "land", "blocking"}
    names = {(m.get("name") or "").lower() for m in moves}
    preds: dict[str, set[str]] = {}
    for a_, bs in succ.items():
        for b_ in bs:
            preds.setdefault(b_, set()).add(a_)
    changed = True
    while changed:
        changed = False
        for nm in names - set(owner) - common:
            got = {owner[p] for p in preds.get(nm, ()) if p in owner}
            if len(got) == 1:  # só herda quando um único poder leva até ele
                owner[nm] = got.pop()
                changed = True
    used_ents: set[str] = set()
    for m in moves:
        who = owner.get((m.get("name") or "").lower()) or (m.get("name") or "?")
        seen_ev: set[str] = set()
        stack = [m]
        while stack:
            node = stack.pop()
            for v in fx_of(node):
                add(v, who)
            for n in node.walk():
                for k, v in n.attrs:
                    kl, vl = k.lower(), v.lower()
                    if (kl == "inherit" or (n.name == "trigger" and kl == "name")) and vl in events and vl not in seen_ev:
                        seen_ev.add(vl)
                        stack.append(events[vl])
                    if kl == "entity" and vl in ents:
                        used_ents.add(vl)
                        for f in fx_of(ents[vl]):
                            add(f, who)
    for en, e in ents.items():
        if en not in used_ents:
            for f in fx_of(e):
                add(f, f"entidade {e.get('name')}")
    for en, e in events.items():  # eventos que nenhum move chama, mas que existem no powerstyle
        for f in fx_of(e):
            if norm(f) not in usage:
                add(f, f"evento {e.get('name')}")
    if len(_USAGE_CACHE) > 64:
        _USAGE_CACHE.clear()
    _USAGE_CACHE[key] = usage
    return usage


def power_effects(char: Character, talent_name: str) -> list[str]:
    """Efeitos que um poder usa (pelos moves dele, eventos e entidades)."""
    t = None
    if char.talents_path:
        t = next((x for x in char.proj.load(char.talents_path).children
                  if x.name == "talent" and x.get("name", "").lower() == talent_name.lower()), None)
    if t is None:
        return []
    who = t.get("descname") or t.get("name")
    return sorted(r for r, w in effect_usage(char).items() if who in w)


def effects_with_usage(char: Character) -> list[tuple[str, str | None, list[str]]]:
    """[(referência, caminho, quem usa)] dos efeitos referenciados + os da pasta do personagem que ninguém usa."""
    proj = char.proj
    usage = effect_usage(char)
    out = {}
    for v in char.referenced(EFFECT_KEYS):
        out[norm(v)] = (v.replace("\\", "/"), proj.effect_path(v), usage.get(norm(v), []))
    for ref, p, _used in char_effects(char):
        out.setdefault(norm(ref), (ref, p, usage.get(norm(ref), [])))
    return sorted(out.values(), key=lambda x: (not x[2], x[0].lower()))


# ============================================================ renomear efeito
def _data_files(proj: Project) -> list[str]:
    """Arquivos compilados que o jogo carrega e que podem citar efeitos: tudo em data/ e os pacotes de personagem.
    Quando existem .engb e .xmlb com o mesmo nome, vale o que o jogo usa (o .engb)."""
    bases = set()
    for d in ("data", os.path.join("packages", "generated", "characters")):
        root = os.path.join(proj.root, d)
        for dp, _dn, fn in os.walk(root):
            for f in fn:
                if f.lower().endswith((".engb", ".xmlb", ".pkgb")):
                    bases.add(os.path.join(dp, f.rsplit(".", 1)[0]))
    out = []
    for b in sorted(bases):
        for e in (".engb", ".xmlb", ".pkgb"):
            if os.path.isfile(b + e):
                out.append(b + e)
                break
    return out


def effect_refs(proj: Project, ref: str) -> list[tuple[str, int]]:
    """[(arquivo, quantas vezes)] de todos os arquivos que citam o efeito (powerstyles, entidades, talentos,
    fightstyles, herostat/npcstat e pacotes)."""
    target = norm(strip_ext(ref))
    out = []
    for p in _data_files(proj):
        try:
            root = proj.load(p)
        except Exception:
            continue
        n_hits = 0
        is_pkg = p.lower().endswith(".pkgb")
        for n in root.walk():
            for k, v in n.attrs:
                kl = k.lower()
                if (kl in EFFECT_KEYS or (is_pkg and n.name == "effect" and kl == "filename")) and norm(strip_ext(v)) == target:
                    n_hits += 1
        if n_hits:
            out.append((p, n_hits))
    return out


def rename_effect_plan(char: Character, ref: str, new_name: str) -> tuple[transfer.Plan, str | None, str | None]:
    """Renomeia effects/<ref> e troca a referência em todo arquivo que a cita. new_name pode ser só o nome
    (fica na mesma pasta) ou o caminho char/<pasta>/<nome>."""
    proj = char.proj
    plan = transfer.Plan()
    plan.proj = plan.sproj = proj
    ref = ref.replace("\\", "/").strip()
    sp = proj.effect_path(ref)
    if not sp:
        plan.errors.append(f"o efeito effects/{ref} não existe nesta pasta")
        return plan, None, None
    nn = new_name.strip().replace("\\", "/").strip("/")
    nn = re.sub(r"\.(xmlb|engb)$", "", nn, flags=re.I)
    if nn.lower().startswith("effects/"):
        nn = nn[8:]
    new_ref = nn if "/" in nn else "/".join(ref.split("/")[:-1] + [nn])
    if not re.fullmatch(r"[A-Za-z0-9_]+(/[A-Za-z0-9_]+)+", new_ref):
        plan.errors.append("nome inválido: use letras, números e _ (ex.: p1_charge_azul ou char/batman/p1_charge_azul)")
        return plan, None, None
    if norm(new_ref) == norm(ref):
        plan.errors.append("o nome novo é igual ao atual")
        return plan, None, None
    dp = os.path.join(proj.root, "effects", *new_ref.split("/")) + os.path.splitext(sp)[1]
    if proj.effect_path(new_ref) or os.path.exists(dp):
        plan.errors.append(f"já existe um efeito effects/{new_ref}")
        return plan, None, None
    # o valor novo mantém o estilo do antigo em cada arquivo (com ou sem barra invertida)
    target = norm(strip_ext(ref))
    files = effect_refs(proj, ref)
    users = effect_usage(char).get(norm(ref), [])
    for p, n_hits in files:
        root = proj.load(p).clone()
        is_pkg = p.lower().endswith(".pkgb")
        for n in root.walk():
            for a in n.attrs:
                kl = a[0].lower()
                if (kl in EFFECT_KEYS or (is_pkg and n.name == "effect" and kl == "filename")) and norm(strip_ext(a[1])) == target:
                    a[1] = new_ref.replace("/", "\\") if "\\" in a[1] else new_ref
        plan.changes.append(transfer.FileChange(p, root, [f"{n_hits}x  {ref}  ->  {new_ref}"]))
    plan.info.append(f"RENOMEAR EFEITO: effects/{ref}  ->  effects/{new_ref}")
    plan.info.append(f"arquivo: {proj.rel(sp)}  ->  {proj.rel(dp)}")
    if users:
        plan.info.append(f"usado em {char.display} por: " + ", ".join(users))
    others = [p for p, _ in files if not (char.powerstyle_path and os.path.normcase(p) == os.path.normcase(char.powerstyle_path))
              and not any(os.path.normcase(p) == os.path.normcase(e) for e in char.entity_paths)]
    if others:
        plan.warnings.append("o efeito também é citado fora do powerstyle/entidades deste personagem; esses arquivos são atualizados "
                             "juntos para nada ficar apontando para o nome antigo: " + ", ".join(os.path.basename(p) for p in others))
    if not files:
        plan.warnings.append("nenhum arquivo cita este efeito; só o arquivo é renomeado")
    return plan, sp, dp


def rename_effect_apply(plan: transfer.Plan, sp: str, dp: str) -> list[str]:
    """Move o arquivo do efeito (o antigo vai para os backups) e grava as referências novas."""
    if plan.errors:
        raise ValueError("; ".join(plan.errors))
    proj = plan.proj
    proj.backup(sp)
    os.makedirs(os.path.dirname(dp), exist_ok=True)
    shutil.copy2(sp, dp)
    if os.path.isfile(sp + ".txt"):
        proj.backup(sp + ".txt")
        shutil.copy2(sp + ".txt", dp + ".txt")
    try:
        written = transfer.apply_plan(proj, plan)
    except Exception:
        os.remove(dp)  # deu errado: nada aponta para o nome novo, então volta como estava
        if os.path.isfile(dp + ".txt"):
            os.remove(dp + ".txt")
        raise
    os.remove(sp)
    if os.path.isfile(sp + ".txt"):
        os.remove(sp + ".txt")
    proj._cache.pop(sp, None)
    _USAGE_CACHE.clear()
    return [dp] + written


# ============================================================ trocar o número do personagem
def _find_ci(path: str) -> str | None:
    """O arquivo, sem diferenciar maiúsculas no nome (o jogo tem 21101.IGB e 21105.igb lado a lado)."""
    if os.path.isfile(path):
        return path
    d, b = os.path.split(path)
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.lower() == b.lower():
                return os.path.join(d, f)
    return None


class RenumberPlan:
    def __init__(self):
        self.moves: list[tuple[str, str]] = []  # arquivos que mudam de nome (origem, destino)
        self.sets: list[tuple[str, str, str]] = []  # sets de animação: (origem, destino, nome novo do set)
        self.trees: list[tuple[str, Node, str | None]] = []  # (destino, árvore, arquivo antigo a apagar ou None)
        self.stats: Node | None = None
        self.stats_target = ""  # "snippet:<caminho>" ou "herostat"
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.info: list[str] = []
        self.proj: Project | None = None

    def describe(self) -> str:
        p = self.proj
        L = []
        if self.errors:
            L += ["NÃO É POSSÍVEL TROCAR:"] + [f"  ! {e}" for e in self.errors] + [""]
        L += self.info + ["", "ARQUIVOS (todos com backup):"]
        for s, d in self.moves:
            L.append(f"  {p.rel(s)}  ->  {p.rel(d)}")
        for s, d, n in self.sets:
            L.append(f"  {p.rel(s)}  ->  {p.rel(d)}   (set de animações, nome interno vira {n})")
        for d, _, old in self.trees:
            L.append(f"  {p.rel(old)}  ->  {p.rel(d)}   (reescrito)" if old and os.path.normcase(old) != os.path.normcase(d)
                     else f"  {p.rel(d)}   (referências atualizadas)")
        L.append(f"  bloco do herostat: {'herostat do jogo' if self.stats_target == 'herostat' else self.stats_target[8:]}")
        if self.warnings:
            L += ["", "PONTOS PARA CONFERIR:"] + [f"  * {w}" for w in self.warnings]
        return "\n".join(L)


def renumber_plan(char: Character, new_num: str, overwrite: bool = False) -> RenumberPlan:
    """Troca o número do personagem (o começo das skins e do set de animação), ex.: 100 -> 211:
    skins 10001.. viram 21101.., HUDs, manequim, telas de carregamento, sets 100_x viram 211_x, pacotes
    <nome>_10001 viram <nome>_21101 (com o conteúdo atualizado), skin_filter nos moves e o herostat."""
    proj = char.proj
    plan = RenumberPlan()
    plan.proj = proj
    new_num = new_num.strip()
    if not char.skins:
        plan.errors.append(f"{char.display} não tem skin no herostat")
        return plan
    old_num = char.skins[0][0][:-2]
    if not re.fullmatch(r"\d{1,3}", new_num):
        plan.errors.append("o número novo deve ter 1 a 3 dígitos")
        return plan
    if new_num == old_num:
        plan.errors.append(f"{char.display} já usa o número {old_num}")
        return plan
    skin_map = {s: new_num + s[len(old_num):] for s, _ in char.skins if s.startswith(old_num)}
    if len(skin_map) < len(char.skins):
        plan.warnings.append("skins que não começam com o número do personagem ficam como estão: "
                             + ", ".join(s for s, _ in char.skins if s not in skin_map))
    others = []
    try:
        hs = proj.resolve("data/herostat")
        if hs:
            others = [Character(proj, s) for s in proj.load(hs).children if s.name == "stats" and s.get("name")
                      and s.get("name").lower() != char.name.lower()]
    except Exception:
        pass
    users = [o.display for o in others if o.skins and o.skins[0][0][:-2] == new_num]
    if users:
        (plan.warnings if overwrite else plan.errors).append(
            f"o número {new_num} já é usado por {', '.join(users)} no herostat"
            + ("" if overwrite else " (marque 'permitir sobrescrever' se é isso mesmo que você quer)"))
    root = proj.root
    targets: list[str] = []

    def plan_move(rel_old: str, rel_new: str):
        sp = _find_ci(os.path.join(root, *rel_old.split("/")))
        if not sp:
            return
        dp = os.path.join(root, *rel_new.split("/"))
        plan.moves.append((sp, dp))
        targets.append(dp)

    for s, ns in skin_map.items():
        for d in ("actors/{}.igb", "hud/hud_head_{}.igb"):
            plan_move(d.format(s), d.format(ns))
    # mannequin e telas de loading são do número: se outro personagem divide o número antigo, ficam com ele
    sharing = [o.display for o in others if o.skins and o.skins[0][0][:-2] == old_num]
    by_number = [(f"ui/models/mannequin/{old_num}01.igb", f"ui/models/mannequin/{new_num}01.igb")] + \
        [(f"textures/loading/{old_num}{k}.igb", f"textures/loading/{new_num}{k}.igb") for k in ("01", "02", "03")]
    if sharing:
        plan.warnings.append(f"o número {old_num} também é de {', '.join(sharing)}: mannequin e telas de loading "
                             f"{old_num}01-03 ficam com ele; copie/crie as do número {new_num} em Skins e HUDs")
    else:
        for a, b in by_number:
            plan_move(a, b)
    set_map: dict[str, str] = {}
    for v in [char.anims] + char.package_entries("actoranimdb"):
        if v and re.match(rf"^{re.escape(old_num)}_", v) and v.lower() not in set_map:
            set_map[v.lower()] = new_num + v[len(old_num):]
            sp = _find_ci(os.path.join(root, "actors", v + ".igb"))
            if sp:
                dp = os.path.join(root, "actors", set_map[v.lower()] + ".igb")
                plan.sets.append((sp, dp, set_map[v.lower()]))
                targets.append(dp)
            else:
                plan.warnings.append(f"o set actors/{v}.igb não existe; só o nome é trocado nas referências")

    def rw(v: str, key: str) -> str:
        if v in skin_map:
            return skin_map[v]
        if v.lower() in set_map:
            return set_map[v.lower()]
        m = re.fullmatch(r"(.*hud_head_)(\d+)", v, re.I)
        if m and m.group(2) in skin_map:
            return m.group(1) + skin_map[m.group(2)]
        if key == "skin_filter":
            return " ".join(skin_map.get(x, x) for x in v.split())
        return v

    for p in char.packages:
        m = re.match(r"^(.+?)_(\d+)((?:_nc|_c)?)\.pkgb$", os.path.basename(p), re.I)
        if not m or m.group(2) not in skin_map:
            continue
        tree = proj.load(p).clone()
        for n in tree.walk():
            for a in n.attrs:
                a[1] = rw(a[1], a[0].lower())
        dp = os.path.join(os.path.dirname(p), f"{m.group(1)}_{skin_map[m.group(2)]}{m.group(3)}.pkgb")
        plan.trees.append((dp, tree, p))
        targets.append(dp)
    for p in [char.powerstyle_path, char.talents_path] + char.entity_paths:
        if not p:
            continue
        tree = proj.load(p).clone()
        hit = 0
        for n in tree.walk():
            for a in n.attrs:
                nv = rw(a[1], a[0].lower()) if a[0].lower() in ("skin_filter", "skin") or a[1].lower() in set_map else a[1]
                if nv != a[1]:
                    a[1] = nv
                    hit += 1
        if hit:
            plan.trees.append((p, tree, None))
    st = char.stats.clone()
    for a in st.attrs:
        k = a[0].lower()
        if k == "skin":
            a[1] = skin_map.get(a[1], a[1])
        elif k == "characteranims":
            a[1] = set_map.get(a[1].lower(), a[1])
    plan.stats = st
    snippet = getattr(proj, "snippets", {}).get(char.name.lower())
    plan.stats_target = f"snippet:{snippet}" if snippet else "herostat"
    clash = [proj.rel(t) for t in targets if _find_ci(t) and not any(os.path.normcase(t) == os.path.normcase(s) for s, _ in plan.moves)]
    if clash:
        (plan.warnings if overwrite else plan.errors).append(
            f"{len(clash)} arquivo(s) com o número novo já existem" + (" e serão sobrescritos (vão para os backups)" if overwrite
                                                                         else " (marque 'permitir sobrescrever')") + ": "
            + ", ".join(clash[:8]) + (" ..." if len(clash) > 8 else ""))
    plan.info += [f"TROCAR NÚMERO de {char.display} ({char.name}): {old_num} -> {new_num}",
                  "skins: " + ", ".join(f"{a}->{b}" for a, b in skin_map.items()),
                  "sets de animação: " + (", ".join(f"{a}->{b}" for a, b in set_map.items()) or "nenhum começa com o número")]
    plan.warnings.append("os .igb de skin mudam só de nome; se alguma skin ficar sem textura no jogo, o número antigo está gravado "
                         "dentro do arquivo")
    return plan


def renumber_apply(plan: RenumberPlan, anim_tools=None) -> list[str]:
    if plan.errors:
        raise ValueError("; ".join(plan.errors))
    proj = plan.proj
    written = []
    for s, d in plan.moves:
        proj.backup(s)
        if _find_ci(d):
            proj.backup(_find_ci(d))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copy2(s, d + ".tmp~")
        os.replace(d + ".tmp~", d)
        if os.path.normcase(s) != os.path.normcase(d):
            os.remove(s)
        written.append(d)
    for s, d, name in plan.sets:
        proj.backup(s)
        done = False
        if anim_tools is not None and getattr(anim_tools, "available", False):
            try:
                built = anim_tools.assemble(s, set(), [], set_name=name)
                shutil.copy2(built, d)
                done = True
            except Exception as e:
                plan.warnings.append(f"set {os.path.basename(d)}: nome interno não regravado ({e}); ficou como cópia simples")
            finally:
                anim_tools.cleanup()
        if not done:
            shutil.copy2(s, d)
        os.remove(s)
        written.append(d)
    for d, tree, old in plan.trees:
        proj.save(d, tree)
        written.append(d)
        if old and os.path.normcase(old) != os.path.normcase(d):
            proj.backup(old)
            for x in (old, old + ".txt"):
                if os.path.isfile(x):
                    os.remove(x)
            proj._cache.pop(old, None)
    if plan.stats_target == "herostat":
        hs = proj.resolve("data/herostat")
        root = proj.load(hs).clone()
        for i, s in enumerate(root.children):
            if s.name == "stats" and s.get("name", "").lower() == plan.stats.get("name", "").lower():
                root.children[i] = plan.stats
        proj.save(hs, root)
        written.append(hs)
    else:
        sp = plan.stats_target[8:]
        shutil.copy2(sp, sp + ".bak")
        xmlb.write_text_file(sp, xmlb.format_text(plan.stats).replace("XMLB stats {", "   stats {", 1))
        man = os.path.splitext(sp)[0] + ".arquivos.json"
        if os.path.isfile(man):  # a lista do que o personagem criou passa a ter os nomes novos
            import json
            ren = {proj.rel(s).lower(): proj.rel(d) for s, d in plan.moves}
            ren.update({proj.rel(s).lower(): proj.rel(d) for s, d, _ in plan.sets})
            ren.update({proj.rel(o).lower(): proj.rel(d) for d, _, o in plan.trees if o})
            ren.update({(proj.rel(o) + ".txt").lower(): proj.rel(d) + ".txt" for d, _, o in plan.trees if o})
            with open(man, encoding="utf-8") as f:
                items = json.load(f)
            with open(man, "w", encoding="utf-8") as f:
                json.dump(sorted({ren.get(x.lower(), x) for x in items}), f, indent=1)
        written.append(sp)
    proj._cache.clear()
    return written


# ============================================================ trocar o ícone de um poder
def power_icon(char: Character, talent_name: str) -> str | None:
    """Número do ícone que o talento usa hoje (ou None)."""
    if not char.talents_path:
        return None
    t = next((x for x in char.proj.load(char.talents_path).children
              if x.name == "talent" and x.get("name", "").lower() == talent_name.lower()), None)
    return t.get("icon") if t is not None else None


def set_power_icon_plan(char: Character, talent_name: str, icon: int) -> transfer.Plan:
    """Troca o número do ícone no talento e nos FightMoves do poder no powerstyle (o move principal sempre; os outros
    moves do poder só se já tinham 'icon'), para os dois ficarem iguais."""
    proj = char.proj
    plan = transfer.Plan()
    plan.proj = plan.sproj = proj
    icon = int(icon)
    if not char.talents_path or not char.powerstyle_path:
        plan.errors.append(f"{char.display}: talentos ou powerstyle não encontrados")
        return plan
    try:
        info = transfer.PowerInfo(proj, char, talent_name)
    except ValueError as e:
        plan.errors.append(str(e))
        return plan
    one_file = os.path.normcase(char.talents_path) == os.path.normcase(char.powerstyle_path)
    tal = proj.load(char.talents_path).clone()
    ps = tal if one_file else proj.load(char.powerstyle_path).clone()
    t = next(x for x in tal.children if x.name == "talent" and x.get("name", "").lower() == info.talent_name.lower())
    old = t.get("icon")
    t.set("icon", str(icon))
    tal_notes = [f"talento {info.talent_name} ({t.get('descname', '')}): icon {old if old is not None else '(nenhum)'} -> {icon}"]
    main = (info.main or "").lower()
    ps_notes = []
    for m in ps.children:
        nm = (m.get("name") or "").lower()
        if m.name != "FightMove" or nm not in info.own:
            continue
        if nm == main or m.get("icon") is not None:
            before = m.get("icon")
            if before != str(icon):
                m.set("icon", str(icon))
                ps_notes.append(f"FightMove {m.get('name')}: icon {before if before is not None else '(nenhum)'} -> {icon}")
    if one_file:
        plan.changes.append(transfer.FileChange(char.talents_path, tal, tal_notes + ps_notes))
    else:
        plan.changes.append(transfer.FileChange(char.talents_path, tal, tal_notes))
        if ps_notes:
            plan.changes.append(transfer.FileChange(char.powerstyle_path, ps, ps_notes))
    plan.info.append(f"ÍCONE de {t.get('descname') or info.talent_name} ({char.display}): {old} -> {icon}")
    return plan


# ============================================================ nome e descrição do poder
def power_text(char: Character, talent_name: str) -> dict:
    """{'descname', 'description', 'descshort'} do talento (description com \n trocados por quebras de linha)."""
    t = next((x for x in char.proj.load(char.talents_path).children
              if x.name == "talent" and x.get("name", "").lower() == talent_name.lower()), None) if char.talents_path else None
    if t is None:
        return {}
    bs = chr(92)
    return {"descname": t.get("descname", "") or "", "descshort": t.get("descshort", "") or "",
            "description": (t.get("description", "") or "").replace(bs + "n", chr(10))}


def set_power_text_plan(char: Character, talent_name: str, descname: str, description: str,
                        descshort: str | None = None) -> transfer.Plan:
    """Troca o nome exibido (descname), a descrição e, se dado, o tipo curto (descshort) do talento.
    Quebras de linha na descrição viram \n, como o jogo usa."""
    proj = char.proj
    plan = transfer.Plan()
    plan.proj = plan.sproj = proj
    if not char.talents_path:
        plan.errors.append(f"{char.display}: arquivo de talentos não encontrado")
        return plan
    bs = chr(92)
    vals = {"descname": descname.strip(),
            "description": description.strip().replace(chr(13), "").replace(chr(10), bs + "n")}
    if descshort is not None:
        vals["descshort"] = descshort.strip()
    if not vals["descname"]:
        plan.errors.append("o nome do poder não pode ficar vazio")
    for k, v in vals.items():
        if ";" in v or "{" in v or "}" in v:
            plan.errors.append(f"{k}: não use ; {{ ou }} (o formato do jogo usa esses caracteres)")
    if plan.errors:
        return plan
    tal = proj.load(char.talents_path).clone()
    t = next((x for x in tal.children if x.name == "talent" and x.get("name", "").lower() == talent_name.lower()), None)
    if t is None:
        plan.errors.append(f"talento {talent_name} não encontrado em {proj.rel(char.talents_path)}")
        return plan
    notes = []
    for k, v in vals.items():
        old = t.get(k)
        if (old or "") == v:
            continue
        if not v and old is None:
            continue
        t.set(k, v)
        notes.append(f"talento {t.get('name')}: {k}: '{old or ''}' -> '{v}'")
    if notes:
        plan.changes.append(transfer.FileChange(char.talents_path, tal, notes))
        plan.info.append(f"PODER {t.get('name')} ({char.display}): nome/descrição alterados")
    return plan


# ------------------------------------------------- descrição automática dos poderes (LEIAME)
_TOKENS = {  # como o jogo mostra (as descrições dos talentos são em inglês)
    "MOVE": "the power button", "PT_TAP": "(tap)", "PT_HOLD": "(hold)", "PT_CHARGE": "(hold to charge)",
    "PT_TOGGLE": "(toggle)", "LEFT_STICK": "the left stick", "BLOCK": "Block", "GUARD": "Guard", "ATTACK": "Attack",
    "SMASH": "Smash", "DMG": "damage", "DMG_PHYSICAL": "Physical damage", "DMG_ENERGY": "Energy damage",
    "DMG_FIRE": "Fire damage", "DMG_ELECTRICITY": "Electric damage", "DMG_COLD": "Cold damage",
    "DMG_MENTAL": "Mental damage", "DMG_WIND": "Wind damage", "DMG_BLEED": "Bleed damage",
    "DMG_RADIATION": "Radiation damage", "DMG_DIRECT": "Direct damage", "DMG_ELEMENTAL": "Elemental damage",
    "DMG_CRUSH": "Crush damage", "EP": "Energy", "HP": "Health", "XP": "Experience", "DR": "Damage Reduction",
    "KB": "Knockback",
}
_KIND_PT = {"power": "Poder", "boost": "Boost", "xtreme": "Xtreme"}


def _clean_desc(text: str) -> str:
    bs = chr(92)
    t = (text or "").replace(bs + "n", " ")
    t = re.sub(r"%[A-Za-z_][A-Za-z0-9_]*", "", t)  # variáveis do talento (%nome_p1_dmg); "25%" fica
    t = re.sub(r"\$([A-Za-z_]+)", lambda m: _TOKENS.get(m.group(1).upper(), ""), t)
    return re.sub(r"\s+", " ", t).replace(" .", ".").replace(" ,", ",").strip()


def powers_readme(char: Character) -> str:
    """Lista dos poderes na ordem de liberação: nome, tipo, nível e descrição (tokens do jogo em português)."""
    if not char.talents_path:
        return ""
    try:
        tal = {t.get("name", "").lower(): t for t in char.proj.load(char.talents_path).children if t.name == "talent"}
        rows = power_talents(char)
    except Exception:
        return ""
    lines = [f"PODERES ({len(rows)}):"]
    for i, (tn, dn, kind, lv) in enumerate(rows, 1):
        t = tal.get(tn.lower())
        short = (t.get("descshort", "") if t is not None else "") or ""
        tags = [_KIND_PT.get(kind, kind)] + ([short] if short and short.lower() != kind.lower() else []) + ([f"nível {lv}"] if lv and lv != "?" else [])
        lines.append(f"{i:>2}. {dn or tn}  [{' · '.join(tags)}]")
        d = _clean_desc(t.get("description", "") if t is not None else "")
        if d:
            lines += ["      " + l for l in textwrap.wrap(d, 86)]
    passives = [t for t in tal.values() if not t.get("power") and t.get("descname") and t.get("description")]
    if passives:
        lines += ["", "TALENTOS PASSIVOS:"]
        seen: dict[tuple, int] = {}
        for t in passives:
            k = (t.get("descname"), _clean_desc(t.get("description", "")))
            seen[k] = seen.get(k, 0) + 1
        for (name, d), n in seen.items():
            lines.append(f" - {name}" + (f"  (x{n})" if n > 1 else ""))
            lines += ["      " + l for l in textwrap.wrap(d, 86)]
    return "\n".join(lines) + "\n"


# ============================================================ trazer os arquivos de um personagem de outra pasta
# Arquivos comuns do jogo (texturas e modelos gerais, efeitos fora de effects/char): se já existem no destino,
# nunca são substituídos, porque outros personagens também usam.
_SHARED = ("textures/", "models/", "effects/")
_OWNED_INSIDE = ("textures/loading/", "textures/ui/", "effects/char/")


def _is_shared(rel: str) -> bool:
    low = rel.lower()
    return low.startswith(_SHARED) and not low.startswith(_OWNED_INSIDE)


class BringPlan:
    def __init__(self, char: Character, dst: Project):
        self.char, self.dst = char, dst
        self.new: list[str] = []            # não existem no destino: são copiados
        self.same: list[str] = []           # já existem iguais
        self.owned_diff: list[tuple[str, str]] = []   # do personagem, existem diferentes: (arquivo, de quem é)
        self.shared_diff: list[str] = []    # comuns que existem diferentes: ficam como estão
        self.missing: list[str] = []        # citados pelo personagem mas ausentes na origem

    def describe(self) -> str:
        L = [f"{self.char.display} ({self.char.name}) vem de {self.char.proj.label}:",
             f"  {len(self.new)} arquivo(s) novo(s) para copiar", f"  {len(self.same)} já existem iguais (pulados)"]
        if self.shared_diff:
            L.append(f"  {len(self.shared_diff)} comum(ns) do jogo já existem diferentes e ficam como estão "
                     f"(ex.: {', '.join(self.shared_diff[:3])})")
        if self.owned_diff:
            L.append(f"\n{len(self.owned_diff)} arquivo(s) do personagem JÁ EXISTEM DIFERENTES no seu jogo:")
            L += [f"  {r}" + (f"   <- usado por {w}" if w else "") for r, w in self.owned_diff[:12]]
            if len(self.owned_diff) > 12:
                L.append(f"  ... e mais {len(self.owned_diff) - 12}")
        if self.missing:
            L.append(f"\nCitados pelo personagem mas ausentes na origem ({len(self.missing)}): {', '.join(self.missing[:5])}"
                     + (" ..." if len(self.missing) > 5 else ""))
        return "\n".join(L)


def _same_file(a: str, b: str) -> bool:
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            x, y = fa.read(1 << 20), fb.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True


def bring_files_plan(char: Character, dst: Project) -> BringPlan:
    """O que copiar para pôr no jogo 'dst' um personagem de outra pasta (outro jogo ou avulso)."""
    plan = BringPlan(char, dst)
    files, plan.missing = character_files(char, with_assets=True)
    skin_owner: dict[str, list[str]] = {}
    for c in dst.characters:
        if c.name.lower() != char.name.lower():
            for s, _ in c.skins:
                skin_owner.setdefault(s, []).append(c.display)
    # nomes e números que marcam um arquivo "comum" (textures/, models/...) como sendo deste personagem
    tokens = {char.name.lower(), re.sub(r"^ps_", "", char.powerstyle or "", flags=re.I).lower(),
              re.sub(r"^\d+_", "", char.anims or "").lower(), re.sub(r"_[mv]$", "", (char.sounddir or "").lower())}
    if char.talents_path:
        tokens.add(os.path.basename(strip_ext(char.talents_path)).lower())
    tokens = {t for t in tokens if len(t) >= 3}
    nums = {s for s, _ in char.skins}

    def mine(rel: str) -> bool:
        tail = rel.lower().split("/", 1)[-1]
        return any(t in tail for t in tokens) or any(re.search(rf"(?<!\d){n}(?!\d)", tail) for n in nums)

    status: dict[str, str] = {}
    for rel in sorted(files, key=lambda r: r.lower().endswith(".txt")):  # .txt de anotação por último
        src = os.path.join(char.proj.root, *rel.split("/"))
        d = os.path.join(dst.root, *rel.split("/"))
        if not os.path.isfile(src):
            continue
        if not os.path.isfile(d):
            plan.new.append(rel)
        elif _same_file(src, d):
            plan.same.append(rel)
        elif rel.lower().endswith(".txt") and status.get(rel[:-4].lower()) not in ("diff", "new"):
            plan.same.append(rel)  # só a anotação difere; o binário que o jogo lê é igual: fica como está
            continue
        elif _is_shared(rel) and not mine(rel):
            plan.shared_diff.append(rel)
        else:
            m = re.match(r"^(?:actors/|hud/hud_head_)(\d+)\.igb$", rel, re.I)
            who = ", ".join(skin_owner.get(m.group(1), [])) if m else ""
            plan.owned_diff.append((rel, who))
            status[rel.lower()] = "diff"
            continue
        status[rel.lower()] = "new" if rel in plan.new else "same"
    # 'ausentes' só o que continua faltando depois de copiar (o resto o jogo de destino já tem)
    exts = ("", ".igb", ".xmlb", ".engb", ".pkgb")
    still = []
    for m in plan.missing:
        ref = m.split("  (")[0].strip()
        base = strip_ext(ref) if ref.lower().endswith((".png", ".tga", ".dds", ".igb")) else ref
        cands = [base + e for e in exts] + [p + base + ".igb" for p in ("models/", "textures/")]
        if not ref.endswith("/") and not any(os.path.exists(os.path.join(dst.root, *c.split("/"))) for c in cands):
            still.append(m)
    plan.missing = still
    return plan


def bring_files(plan: BringPlan, overwrite: bool = False) -> list[str]:
    """Copia os novos (e, com overwrite, os do personagem que existem diferentes). Backup do que for substituído."""
    dst, written = plan.dst, []
    todo = list(plan.new) + ([r for r, _ in plan.owned_diff] if overwrite else [])
    for rel in todo:
        src = os.path.join(plan.char.proj.root, *rel.split("/"))
        d = os.path.join(dst.root, *rel.split("/"))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        dst.backup(d)
        shutil.copy2(src, d + ".tmp~")
        os.replace(d + ".tmp~", d)
        written.append(d)
    dst._cache.clear()
    return written


# ============================================================ excluir efeitos sem uso
def effect_deletion_plan(char: Character, refs: list[str]) -> dict:
    """O que acontece se os efeitos 'refs' (char/<pasta>/<nome>) forem apagados. Confere o jogo inteiro, não só o
    personagem: o rótulo 'Não usado' da lista só olha o powerstyle e as entidades (o herostat, por exemplo, também
    cita efeitos, como ability_fly).

    {"delete": {ref: [arquivos]}, "packages": {pacote: [refs]}, "kept": {ref: [onde é usado]}}
    Pacotes (packages/generated/characters) só pré-carregam o efeito: a entrada sai junto com o arquivo."""
    proj = char.proj
    want = {norm(strip_ext(r)): r for r in refs}
    hits: dict[str, list[str]] = {k: [] for k in want}
    pkgs: dict[str, list[str]] = {}
    for p in _data_files(proj):
        try:
            root = proj.load(p)
        except Exception:
            continue
        is_pkg = p.lower().endswith(".pkgb")
        for n in root.walk():
            for k, v in n.attrs:
                t = norm(strip_ext(v)) if isinstance(v, str) else ""
                if t not in want:
                    continue
                if is_pkg and n.name == "effect" and k.lower() == "filename":
                    if want[t] not in pkgs.setdefault(p, []):
                        pkgs[p].append(want[t])
                else:   # qualquer atributo com o caminho do efeito conta como uso (herostat, talentos, scripts...)
                    hits[t].append(proj.rel(p))
    # efeitos que chamam outros efeitos (deathfxfile, intervalfxfile...) ficam em effects/, fora de data/
    eff_root = os.path.join(proj.root, "effects")
    names = {k: k.encode("ascii", "replace") for k in want}
    targets = {os.path.normcase(os.path.abspath(proj.effect_path(r) or "")) for r in want.values()}
    for dp, _dn, fn in os.walk(eff_root):
        for f in fn:
            if not f.lower().endswith((".xmlb", ".engb")):
                continue
            p = os.path.join(dp, f)
            if os.path.normcase(os.path.abspath(p)) in targets:
                continue
            try:
                with open(p, "rb") as fh:
                    low = fh.read().lower()
            except OSError:
                continue
            for k, b in names.items():
                if b in low:
                    hits[k].append(proj.rel(p))
    out = {"delete": {}, "packages": {}, "kept": {}}
    for k, ref in want.items():
        if hits[k]:
            out["kept"][ref] = sorted(set(hits[k]))
            continue
        p = proj.effect_path(ref)
        if not p:
            continue
        d, base = os.path.dirname(p), os.path.basename(p).rsplit(".", 1)[0].lower()
        out["delete"][ref] = sorted(os.path.join(d, f) for f in os.listdir(d) if f.lower().startswith(base + "."))
    for p, rs in pkgs.items():
        rs = [r for r in rs if r in out["delete"]]
        if rs:
            out["packages"][p] = rs
    return out


def delete_effects(char: Character, plan: dict) -> dict:
    """Aplica effect_deletion_plan: tira as entradas dos pacotes e apaga os arquivos (tudo com backup)."""
    proj = char.proj
    gone = {norm(strip_ext(r)) for r in plan["delete"]}
    n_pkg = 0
    for p in plan["packages"]:
        root = proj.load(p).clone()
        before = len(root.children)
        root.children = [c for c in root.children
                         if not (c.name == "effect" and norm(strip_ext(c.get("filename", "") or "")) in gone)]
        if len(root.children) != before:
            proj.save(p, root)
            n_pkg += 1
    n_files = 0
    for files in plan["delete"].values():
        for f in files:
            if os.path.isfile(f):
                proj.backup(f)
                os.remove(f)
                proj._cache.pop(f, None)
                n_files += 1
    _USAGE_CACHE.clear()
    return {"effects": len(plan["delete"]), "files": n_files, "packages": n_pkg}
