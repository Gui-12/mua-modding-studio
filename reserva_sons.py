"""Banco de sons (reserva): bancos com nome criados pelo usuário, FORA dos arquivos do jogo. Sem tkinter.

Cada banco é uma pasta em banco_de_sons/<Nome>/ com os sons em WAV (mono 16 bits na taxa do ajuste, sem perda) e
uma ficha banco.json = {"sons": {"<arquivo>.wav": {"etiquetas": [...], "origem": "...", "criado": "AAAA-MM-DD"}}}.
WAVs jogados na pasta pelo Windows aparecem mesmo sem ficha. O som só vira ADPCM quando vai para um personagem
(Editor de áudio). Spec: docs/superpowers/specs/2026-12-21-banco-de-sons-design.md
"""
from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import unicodedata
from dataclasses import dataclass, field

import numpy as np

import som_ajuste as sa

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "banco_de_sons")
META = "banco.json"
USE_RECYCLE = True  # False nos testes: apaga direto em vez de mandar para a Lixeira


def clean_name(text: str) -> str:
    """Nome válido de arquivo/pasta no Windows (mantém acentos e espaços internos)."""
    t = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", text or "")
    t = re.sub(r"\s+", " ", t).strip(" .")
    return t or "som"


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def recycle(path: str) -> bool:
    """Manda para a Lixeira do Windows. True se foi; False se não deu (o chamador decide se apaga)."""
    if not USE_RECYCLE or os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
    op = SHFILEOPSTRUCTW(None, FO_DELETE, os.path.abspath(path) + "\0\0", None,
                         FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI, False, None, None)
    try:
        ok = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not op.fAnyOperationsAborted
    except Exception:
        return False
    return ok and not os.path.exists(path)


def _delete(path: str):
    if recycle(path):
        return
    if os.path.isdir(path):
        shutil.rmtree(path)
    elif os.path.exists(path):
        os.remove(path)


# ------------------------------------------------------------------ bancos
def list_banks(root: str = ROOT) -> list[str]:
    if not os.path.isdir(root):
        return []
    return sorted((e.name for e in os.scandir(root) if e.is_dir() and not e.name.startswith(".")), key=_fold)


def create_bank(name: str, root: str = ROOT) -> "Reserva":
    n = clean_name(name)
    p = os.path.join(root, n)
    if os.path.exists(p):
        raise ValueError(f"já existe um banco de reserva chamado '{n}'")
    os.makedirs(p)
    return Reserva(p)


def open_bank(name: str, root: str = ROOT) -> "Reserva":
    return Reserva(os.path.join(root, name))


def rename_bank(r: "Reserva", new: str) -> "Reserva":
    n = clean_name(new)
    dst = os.path.join(os.path.dirname(r.path), n)
    if os.path.normcase(dst) != os.path.normcase(r.path) and os.path.exists(dst):
        raise ValueError(f"já existe um banco de reserva chamado '{n}'")
    os.rename(r.path, dst)
    return Reserva(dst)


def delete_bank(r: "Reserva") -> None:
    _delete(r.path)


# ------------------------------------------------------------------ sons
_INFO: dict = {}  # (caminho, mtime, tamanho) -> (taxa, canais, quadros): a busca não relê cabeçalhos a cada tecla


def wav_info(path: str) -> tuple[int, int, int]:
    """(taxa, canais, quadros) lendo os blocos do RIFF (aceita float/24 bits, que o módulo wave recusa)."""
    import struct
    st = os.stat(path)
    key = (os.path.normcase(path), st.st_mtime_ns, st.st_size)
    if key in _INFO:
        return _INFO[key]
    rate = ch = frames = 0
    with open(path, "rb") as f:
        head = f.read(12)
        if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
            block = 0
            while True:
                h = f.read(8)
                if len(h) < 8:
                    break
                cid, size = h[:4], struct.unpack("<I", h[4:])[0]
                if cid == b"fmt ":
                    fmt = f.read(size)
                    _tag, ch, rate, _bps, block = struct.unpack_from("<HHIIH", fmt, 0)
                    size = 0
                elif cid == b"data":
                    frames = min(size, st.st_size - f.tell()) // block if block else 0
                    break
                f.seek(size + (size & 1), 1)
    _INFO[key] = (rate, ch, frames)
    return _INFO[key]


@dataclass
class Som:
    file: str
    name: str
    seconds: float
    rate: int
    channels: int
    tags: list[str] = field(default_factory=list)
    origem: str = ""


class Reserva:
    def __init__(self, path: str):
        self.path = os.path.normpath(path)
        self.name = os.path.basename(self.path)

    # ---- ficha
    def _meta(self) -> dict:
        p = os.path.join(self.path, META)
        if not os.path.exists(p):
            return {"sons": {}}
        try:
            with open(p, encoding="utf-8-sig") as f:  # aceita ficha salva à mão com BOM (Bloco de Notas)
                m = json.load(f)
            if not isinstance(m, dict) or not isinstance(m.get("sons", {}), dict):
                raise ValueError("formato inesperado")
            m.setdefault("sons", {})
            return m
        except Exception:  # ficha estragada: guarda a ruim de lado e segue sem ela
            try:
                os.replace(p, p + ".bak")
            except OSError:
                pass
            return {"sons": {}}

    def _save_meta(self, m: dict):
        p = os.path.join(self.path, META)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(m, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)

    # ---- consulta
    def sons(self) -> list[Som]:
        m = self._meta()["sons"]
        out = []
        if not os.path.isdir(self.path):
            return out
        for e in sorted(os.scandir(self.path), key=lambda e: _fold(e.name)):
            if not (e.is_file() and e.name.lower().endswith(".wav")):
                continue
            try:
                rate, ch, n = wav_info(e.path)
            except Exception:
                rate, ch, n = 0, 0, 0
            info = m.get(e.name, {})
            out.append(Som(e.name, os.path.splitext(e.name)[0], n / rate if rate else 0.0, rate, ch,
                           list(info.get("etiquetas", [])), str(info.get("origem", ""))))
        return out

    def find(self, text: str, sons: list[Som] | None = None) -> list[Som]:
        sons = self.sons() if sons is None else sons
        q = _fold(text.strip())
        if not q:
            return sons
        return [s for s in sons if q in _fold(s.name) or any(q in _fold(t) for t in s.tags)]

    def load(self, file: str) -> tuple[np.ndarray, int]:
        """float32 mono -1..1 e a taxa do arquivo."""
        return sa.load_file(os.path.join(self.path, file))

    # ---- alteração (grava na hora)
    def _free(self, stem: str) -> str:
        stem = clean_name(stem)
        f, n = stem + ".wav", 2
        while os.path.exists(os.path.join(self.path, f)):
            f, n = f"{stem}_{n}.wav", n + 1
        return f

    def add(self, pcm: np.ndarray, rate: int, name: str, origem: str = "") -> str:
        f = self._free(name)
        sa.write_wav(os.path.join(self.path, f), np.asarray(pcm, np.int16), int(rate))
        m = self._meta()
        m["sons"][f] = {"etiquetas": [], "origem": origem, "criado": datetime.date.today().isoformat()}
        self._save_meta(m)
        return f

    def replace(self, file: str, pcm: np.ndarray, rate: int) -> None:
        """Regrava o áudio de um som (depois de Ajustar), mantendo nome e ficha."""
        sa.write_wav(os.path.join(self.path, file), np.asarray(pcm, np.int16), int(rate))

    def remove(self, file: str) -> None:
        _delete(os.path.join(self.path, file))
        m = self._meta()
        if m["sons"].pop(file, None) is not None:
            self._save_meta(m)

    def rename(self, file: str, new_name: str) -> str:
        stem = clean_name(os.path.splitext(new_name)[0] if new_name.lower().endswith(".wav") else new_name)
        if stem + ".wav" == file:
            return file
        src = os.path.join(self.path, file)
        if (stem + ".wav").lower() == file.lower():  # só muda maiúsculas: o Windows vê o mesmo arquivo
            dst = stem + ".wav"
            tmp = os.path.join(self.path, f".renomeando_{os.getpid()}.tmp")
            os.rename(src, tmp)
            os.rename(tmp, os.path.join(self.path, dst))
        else:
            dst = self._free(stem)
            os.rename(src, os.path.join(self.path, dst))
        m = self._meta()
        if file in m["sons"]:
            m["sons"][dst] = m["sons"].pop(file)
            self._save_meta(m)
        return dst

    def set_tags(self, file: str, tags: list[str]) -> None:
        m = self._meta()
        info = m["sons"].setdefault(file, {"etiquetas": [], "origem": "", "criado": datetime.date.today().isoformat()})
        info["etiquetas"] = [t.strip() for t in tags if t.strip()]
        self._save_meta(m)
