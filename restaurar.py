"""Backups do MUA Studio: listar, comparar com o arquivo atual e restaurar (sem interface).

A pasta tools/MUAStudio/backups tem dois formatos:
  * sessão do Studio:  backups/<AAAA-MM-DD_HHMMSS>/<nome da pasta do jogo>/<caminho no jogo>
    (Project.backup guarda o arquivo como estava ANTES da primeira mudança naquela sessão);
  * cópia manual:      backups/<AAAA-MM-DD_HHMMSS>_<descrição>/<caminho no jogo>   (data/, models/, ...)
Restaurar guarda antes o estado atual em backups/<agora>_antes_de_restaurar/<pasta do jogo>/..., então dá para desfazer.
"""
from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import time

GAME_DIRS = {"actors", "automaps", "conversations", "data", "dialogs", "effects", "hud", "maps", "models", "motionpaths",
             "movies", "packages", "plugins", "scripts", "shaders", "skybox", "sounds", "subtitles", "texs", "textures",
             "ui", "weapons"}
RESTORE_TAG = "antes_de_restaurar"
_STAMP = re.compile(r"^(\d{4}-\d{2}-\d{2})_(\d{6})(?:_(.+))?$")


class Session:
    def __init__(self, folder: str, when: dt.datetime, desc: str):
        self.folder, self.when, self.desc = folder, when, desc
        self.id = os.path.basename(folder)
        self.roots: dict[str, str] = {}      # subpasta dentro da sessão -> raiz do jogo ("" = direto)
        self._files: list[Entry] | None = None

    @property
    def is_restore(self) -> bool:
        return RESTORE_TAG.replace("_", " ") in self.desc

    def files(self) -> list["Entry"]:
        if self._files is None:
            out = []
            for sub, root in self.roots.items():
                base = os.path.join(self.folder, sub) if sub else self.folder
                for dp, _dn, fn in os.walk(base):
                    for f in fn:
                        src = os.path.join(dp, f)
                        rel = os.path.relpath(src, base).replace("\\", "/")
                        if rel.split("/")[0].lower() in GAME_DIRS or sub:
                            out.append(Entry(self, rel, src, root))
            out.sort(key=lambda e: e.rel.lower())
            self._files = out
        return self._files


class Entry:
    def __init__(self, session: Session, rel: str, src: str, root: str):
        self.session, self.rel, self.src, self.root = session, rel, src, root

    @property
    def dst(self) -> str:
        return os.path.join(self.root, *self.rel.split("/"))

    def status(self) -> str:
        """'igual' (o atual é igual ao backup), 'mudou' (o atual é diferente) ou 'apagado' (não existe mais no jogo)."""
        d = self.dst
        if not os.path.isfile(d):
            return "apagado"
        try:
            if os.path.getsize(d) != os.path.getsize(self.src):
                return "mudou"
            with open(d, "rb") as a, open(self.src, "rb") as b:
                while True:
                    x, y = a.read(1 << 20), b.read(1 << 20)
                    if x != y:
                        return "mudou"
                    if not x:
                        return "igual"
        except OSError:
            return "mudou"


def _label(root: str) -> str:
    return re.sub(r"[^A-Za-z0-9_. -]", "_", os.path.basename(root.rstrip("\\/")) or root)


def sessions(backup_dir: str, roots: list[str]) -> list[Session]:
    """Sessões de backup, da mais nova para a mais velha. 'roots' = pastas de jogo conhecidas (a 1ª é a principal);
    só entram os arquivos que pertencem a uma delas."""
    labels = {}
    for r in roots:
        labels.setdefault(_label(r).lower(), r)
    main = roots[0] if roots else ""
    out = []
    try:
        names = os.listdir(backup_dir)
    except OSError:
        return []
    for n in names:
        m = _STAMP.match(n)
        folder = os.path.join(backup_dir, n)
        if not m or not os.path.isdir(folder):
            continue
        try:
            when = dt.datetime.strptime(m.group(1) + m.group(2), "%Y-%m-%d%H%M%S")
        except ValueError:
            continue
        s = Session(folder, when, (m.group(3) or "").replace("_", " "))
        for sub in os.listdir(folder):
            p = os.path.join(folder, sub)
            if not os.path.isdir(p):
                continue
            if sub.lower() in GAME_DIRS and main:
                s.roots.setdefault("", main)
            elif sub.lower() in labels:
                s.roots[sub] = labels[sub.lower()]
        if s.roots:
            out.append(s)
    out.sort(key=lambda s: s.when, reverse=True)
    return out


def when_text(when: dt.datetime, now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now()
    d = (now.date() - when.date()).days
    day = "hoje" if d == 0 else "ontem" if d == 1 else when.strftime("%d/%m/%Y")
    return f"{day} {when.strftime('%H:%M')}"


def _owner_index(proj) -> dict:
    """{caminho relativo em minúsculas: personagem} + {('fx', pasta): ...} + {('skin', número): ...}, montado uma vez."""
    idx = getattr(proj, "_bk_owner_index", None)
    if idx is not None:
        return idx
    idx = {}
    for c in proj.characters:
        for p in [c.powerstyle_path, c.talents_path, *c.entity_paths]:
            if p:
                idx.setdefault(proj.rel(p).lower(), c)
        for sk, _ in c.skins:
            idx.setdefault(("skin", sk), c)
        idx.setdefault(("fx", c.name.lower()), c)
    try:
        import transfer
        for c in proj.characters:
            idx.setdefault(("fx", transfer.effects_folder(c).lower()), c)
    except Exception:  # noqa: BLE001
        pass
    proj._bk_owner_index = idx
    return idx


def character_of(proj, rel: str) -> str:
    """Nome (display) do personagem dono do arquivo, ou '' (herostat e arquivos comuns)."""
    if proj is None:
        return ""
    idx = _owner_index(proj)
    low = rel.lower()
    if low.endswith(".txt"):
        low = low[:-4]
    c = idx.get(low)
    if c is None:
        m = re.match(r"^effects/char/([^/]+)/", low)
        if m:
            c = idx.get(("fx", m.group(1)))
    if c is None and low.split("/")[0] in ("actors", "hud", "packages", "ui", "textures"):
        m = re.search(r"(?:^|[/_])(\d{4,6})(?:[._]|$)", low.rsplit("/", 1)[-1])
        if m:
            c = idx.get(("skin", m.group(1)))
    if c is None:
        m = re.match(r"^data/(?:powerstyles/ps_|talents/|entities/ents_)([^./]+)", low)
        if m:
            c = next((x for x in proj.characters if x.name.lower() == m.group(1)), None)
    return getattr(c, "display", "") if c is not None else ""


def text_of(path: str) -> str | None:
    """Texto legível de um .engb/.xmlb/.pkgb/.txt (para comparar); None se for binário de outro tipo."""
    low = path.lower()
    try:
        if low.endswith((".engb", ".xmlb", ".pkgb", ".itab", ".chrb", ".navb", ".boyb")):
            import xmlb
            return xmlb.format_text(xmlb.load_file(path))
        if low.endswith((".txt", ".py", ".ini", ".json", ".md", ".xml")):
            with open(path, encoding="utf-8", errors="replace") as fh:
                return fh.read()
    except Exception:  # noqa: BLE001
        return None
    return None


def diff_text(e: Entry, n: int = 3) -> str:
    import difflib
    old = text_of(e.src)
    if old is None:
        cur = os.path.getsize(e.dst) if os.path.isfile(e.dst) else None
        return (f"Arquivo binário ({os.path.splitext(e.rel)[1]}): backup {os.path.getsize(e.src):,} bytes · atual "
                + (f"{cur:,} bytes" if cur is not None else "não existe")).replace(",", ".")
    new = text_of(e.dst) if os.path.isfile(e.dst) else ""
    lines = list(difflib.unified_diff((new or "").splitlines(), old.splitlines(), "atual (no jogo)",
                                      f"backup ({when_text(e.session.when)})", n=n, lineterm=""))
    return "\n".join(lines) if lines else "Sem diferença no conteúdo."


def restore(entries: list[Entry], backup_dir: str) -> dict:
    """Põe os arquivos do backup de volta no jogo. Antes, guarda o estado atual de cada um (os que existem) numa
    sessão nova '<agora>_antes_de_restaurar', para dar para desfazer. Também traz o .txt ao lado quando o backup tem."""
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    first = entries[0].session.when.strftime("%d-%m %H%M") if entries else ""
    safety = os.path.join(backup_dir, f"{stamp}_{RESTORE_TAG}_{first}".replace(" ", "_"))
    done, saved = 0, 0
    todo = list(entries)
    have = {os.path.normcase(e.src) for e in todo}
    for e in list(todo):   # par binário + .txt
        if not e.src.lower().endswith(".txt"):
            t = e.src + ".txt"
            if os.path.isfile(t) and os.path.normcase(t) not in have:
                todo.append(Entry(e.session, e.rel + ".txt", t, e.root))
    for e in todo:
        d = e.dst
        if os.path.isfile(d):
            keep = os.path.join(safety, _label(e.root), *e.rel.split("/"))
            os.makedirs(os.path.dirname(keep), exist_ok=True)
            shutil.copy2(d, keep)
            saved += 1
        os.makedirs(os.path.dirname(d), exist_ok=True)
        tmp = d + ".restore~"
        shutil.copy2(e.src, tmp)
        os.replace(tmp, d)
        done += 1
    return {"files": done, "saved": saved, "safety": safety if saved else ""}
