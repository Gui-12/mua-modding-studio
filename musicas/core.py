"""Músicas do jogo: catálogo, ouvir/exportar, trocar e ligação com o SoundCraft. Sem tkinter.

Onde ficam (conferido 2026-12-02): dentro do banco de VOZ de cada fase, sounds/eng/<c1>/<c2>/<soundfile>_v.zss
(soundfile = atributo do 'world' no .engb do mapa). Arquivos de formato 0 (os efeitos são 106):
    <fase>_a.wav   música de exploração (som 'music/<fase>_a')   marca 0x02: 1 faixa estéreo
    <fase>_c.wav   música de combate    (som 'music/<fase>_c')   marca 0x22: 2 camadas estéreo (calma / intensa)
    <fase>_x.wav   música especial, chamada por script (ex.: 'music/heli3_x')     marca 0x22
    amb.wav        som ambiente da fase                                          marca 0x02
Codec em codec.py (recodificar as músicas do jogo devolve os mesmos bytes).
"""
from __future__ import annotations

import json
import os
import re
import struct
import subprocess

import numpy as np

import xmlb
import zsnd

from . import codec

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(HERE)
WORK = os.path.join(STUDIO, "cache", "musicas")
INDEX = os.path.join(WORK, "index.json")
SOUNDCRAFT_DIR = os.path.join(os.path.dirname(STUDIO), "SoundCraft", "app")
ROLES = {"a": "Exploração", "c": "Combate", "x": "Especial (script)", "amb": "Ambiente"}
ORDER = {"a": 0, "c": 1, "x": 2, "amb": 3, "": 4}
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW, **kw)


# ------------------------------------------------------------------ catálogo
def role_of(file_name: str) -> str:
    n = file_name.lower().rsplit(".", 1)[0]
    if n == "amb":
        return "amb"
    m = re.search(r"_([acx])$", n)
    return m.group(1) if m else ""


def _sample_info(bank: zsnd.Bank, fi: int):
    for _h, rec in bank.samples:
        if struct.unpack_from("<H", rec, 0)[0] == fi:
            return struct.unpack_from("<H", rec, 2)[0], struct.unpack_from("<I", rec, 4)[0]
    return 0, 22050


def soundfile_zones(proj) -> dict[str, list[str]]:
    """{soundfile (minúsculo): [zonas que usam esse banco]} lendo o 'world' de cada mapa."""
    out: dict[str, list[str]] = {}
    base = os.path.join(proj.root, "maps")
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if not f.lower().endswith(".engb"):
                continue
            p = os.path.join(dirpath, f)
            try:
                r = xmlb.load_file(p)
            except Exception:  # noqa: BLE001
                continue
            w = next((e for e in r.children if e.name == "entity" and not e.get("classname")), None)
            sf = (w.get("soundfile") if w is not None else None) or ""
            if sf:
                z = os.path.relpath(p[:-5], base).replace("\\", "/")
                out.setdefault(sf.lower(), []).append(z)
    return out


def catalog(proj, progress=None) -> list[dict]:
    """Todas as músicas/ambientes (formato 0) dos bancos de som. Cache por data e tamanho de cada banco."""
    try:
        with open(INDEX, encoding="utf-8") as f:
            cache = json.load(f)
    except Exception:  # noqa: BLE001
        cache = {}
    banks = []
    base = os.path.join(proj.root, "sounds", "eng")
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if f.lower().endswith((".zss", ".zsm")):
                banks.append(os.path.join(dirpath, f))
    out, changed = [], False
    for k, p in enumerate(sorted(banks)):
        st = os.stat(p)
        key = os.path.normcase(os.path.abspath(p))
        c = cache.get(key)
        if not (c and c.get("mt") == st.st_mtime and c.get("sz") == st.st_size):
            if progress:
                progress(f"Lendo bancos de som {k + 1}/{len(banks)}: {os.path.basename(p)}")
            items = []
            try:
                bk = zsnd.Bank(p)
                for fi, fdata in enumerate(bk.files):
                    if fdata[1] != 0:
                        continue
                    name = bytes(fdata[2]).split(b"\0")[0].decode("latin-1")
                    flags, rate = _sample_info(bk, fi)
                    layers = 2 if flags & codec.FLAG_LAYERS else 1
                    frames = len(fdata[3]) // layers
                    items.append({"fi": fi, "file": name, "flags": flags, "rate": rate, "bytes": len(fdata[3]),
                                  "seconds": round(frames / max(1, rate), 2), "layers": layers})
            except Exception:  # noqa: BLE001
                items = []
            c = cache[key] = {"mt": st.st_mtime, "sz": st.st_size, "items": items}
            changed = True
        for it in c["items"]:
            d = dict(it)
            d["bank"] = p
            d["bank_name"] = os.path.splitext(os.path.basename(p))[0]
            d["role"] = role_of(it["file"])
            out.append(d)
    if changed:
        os.makedirs(WORK, exist_ok=True)
        with open(INDEX, "w", encoding="utf-8") as f:
            json.dump(cache, f)
    zones = soundfile_zones(proj)
    try:
        import lugares.core as lc
        places = {z.get("name").lower(): z.get("savename") or "" for z in lc.zones(proj)}
    except Exception:  # noqa: BLE001
        places = {}
    out = [d for d in out if d["role"]]  # os outros arquivos de formato 0 são falas de personagens
    sims = {}
    try:
        from simulador import core as sc
        for c in sc.courses(sc.load_sim(proj)):
            sf = sc.soundfile(c)
            if sf:
                sims.setdefault(sf.lower(), []).append(f"{c.get('title')} ({c.get('name')})")
    except Exception:  # noqa: BLE001
        pass
    for d in out:
        sf = re.sub(r"_[vm]$", "", d["bank_name"].lower())
        d["soundfile"] = sf
        d["zones"] = zones.get(sf, [])
        d["place"] = next((places[z.lower()] for z in d["zones"] if places.get(z.lower())), "")
        d["act"] = next((z.split("/")[0] for z in d["zones"]), "sim" if sf in sims else "outros")
        if not d["place"] and sf in sims:
            d["place"] = ", ".join(sims[sf])
    out.sort(key=lambda d: (d["act"], d["soundfile"], ORDER.get(d["role"], 9), d["file"]))
    return out


# ------------------------------------------------------------------ áudio
def read_track(item: dict) -> list[np.ndarray]:
    bk = zsnd.Bank(item["bank"])
    return codec.decode(bytes(bk.files[item["fi"]][3]), item["flags"])


def write_wav(path: str, pcm: np.ndarray, rate: int):
    import wave
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(pcm.shape[1] if pcm.ndim == 2 else 1)
        w.setsampwidth(2)
        w.setframerate(int(rate))
        w.writeframes(np.ascontiguousarray(pcm, dtype="<i2").tobytes())


def mix(layers: list[np.ndarray]) -> np.ndarray:
    if len(layers) == 1:
        return layers[0]
    n = min(len(x) for x in layers)
    s = sum(x[:n].astype(np.int32) for x in layers)
    return np.clip(s, -32768, 32767).astype(np.int16)


def load_audio(path: str, rate: int) -> np.ndarray:
    """Qualquer áudio (WAV, MP3, OGG, FLAC, M4A, vídeo...) -> int16 (n, 2) na taxa pedida (via ffmpeg)."""
    r = run([ffmpeg(), "-v", "error", "-i", path, "-vn", "-ac", "2", "-ar", str(int(rate)), "-f", "s16le",
             "-acodec", "pcm_s16le", "-"])
    if r.returncode or not r.stdout:
        raise RuntimeError("ffmpeg não leu o áudio: " + r.stderr.decode("utf-8", "replace")[-300:])
    return np.frombuffer(r.stdout, "<i2").reshape(-1, 2).copy()


def peaks(pcm: np.ndarray, width: int = 600) -> np.ndarray:
    """Pico por coluna (0..1) para desenhar a forma de onda."""
    m = np.abs(pcm.astype(np.int32)).max(axis=1) if pcm.ndim == 2 else np.abs(pcm.astype(np.int32))
    if len(m) == 0:
        return np.zeros(width)
    edges = np.linspace(0, len(m), width + 1).astype(int)
    return np.array([m[a:b].max() if b > a else 0 for a, b in zip(edges[:-1], edges[1:])]) / 32768.0


def build_bank(item: dict, layers: list[np.ndarray], progress=None) -> bytes:
    """Bytes do banco com a música trocada (mesma marca e taxa; as duas camadas ficam do mesmo tamanho)."""
    if progress:
        progress("Codificando em IMA ADPCM (pode levar alguns segundos)...")
    if item["flags"] & codec.FLAG_LAYERS:
        if len(layers) == 1:
            layers = [layers[0], layers[0]]
        n = max(len(layers[0]), len(layers[1]))
        n = (n + codec.BLOCK - 1) // codec.BLOCK * codec.BLOCK  # blocos inteiros: as camadas se separam sem ambiguidade
        layers = [codec.fit_length(layers[0], n), codec.fit_length(layers[1], n)]
    data = codec.encode(layers, item["flags"])
    bk = zsnd.Bank(item["bank"])
    bk.files[item["fi"]][3] = bytearray(data)
    out = bk.to_bytes()
    tmp = os.path.join(WORK, "_check.zss")
    os.makedirs(WORK, exist_ok=True)
    with open(tmp, "wb") as f:
        f.write(out)
    chk = zsnd.Bank(tmp)
    if bytes(chk.files[item["fi"]][3]) != data:
        raise RuntimeError("o banco regravado não confere (nada foi gravado)")
    os.remove(tmp)
    return out


def apply(proj, changes: dict, label: str) -> dict:
    from simulador import core
    return core.apply(proj, changes, [], label)


# ------------------------------------------------------------------ pasta de trabalho / SoundCraft
def work_dir(item: dict) -> str:
    d = os.path.join(WORK, f"{item['bank_name'].lower()}_{os.path.splitext(item['file'])[0].lower()}")
    os.makedirs(d, exist_ok=True)
    return d


def export_for_edit(item: dict, progress=None) -> list[str]:
    """Grava as camadas em WAV na pasta de trabalho (original_camada1.wav...). Devolve os caminhos."""
    if progress:
        progress("Decodificando a música do jogo...")
    layers = read_track(item)
    d = work_dir(item)
    paths = []
    for k, pcm in enumerate(layers, 1):
        p = os.path.join(d, f"original_camada{k}.wav" if len(layers) > 1 else "original.wav")
        write_wav(p, pcm, item["rate"])
        paths.append(p)
    return paths


def edited_files(item: dict) -> list[str]:
    """WAV/FLAC/AIFF exportados depois (nome diferente de original*), do mais novo ao mais velho."""
    d = work_dir(item)
    fs = [os.path.join(d, f) for f in os.listdir(d)
          if f.lower().endswith((".wav", ".flac", ".aif", ".aiff", ".mp3", ".ogg"))
          and not f.lower().startswith(("original", "ouvir", "camada", "faixa"))]
    return sorted(fs, key=os.path.getmtime, reverse=True)


def soundcraft_exe() -> str | None:
    for n in ("soundcraft.exe", "SoundCraft.exe"):
        p = os.path.join(SOUNDCRAFT_DIR, n)
        if os.path.isfile(p):
            return p
    return None


def soundcraft_cli() -> str | None:
    p = os.path.join(SOUNDCRAFT_DIR, "soundcraft-cli.exe")
    return p if os.path.isfile(p) else None


def open_soundcraft(files: list[str]):
    exe = soundcraft_exe()
    if not exe:
        raise FileNotFoundError("SoundCraft não está em tools/SoundCraft/app")
    return subprocess.Popen([exe] + files, cwd=os.path.dirname(exe))


def _sc(args: list[str], timeout: int = 900) -> str:
    cli = soundcraft_cli()
    if not cli:
        raise FileNotFoundError("SoundCraft não está em tools/SoundCraft/app")
    r = run([cli] + args, timeout=timeout)
    out = r.stdout.decode("utf-8", "replace")
    if r.returncode:
        raise RuntimeError("SoundCraft: " + (r.stderr.decode("utf-8", "replace") or out)[-500:])
    return out


def sessions(item: dict) -> list[str]:
    """Sessões do SoundCraft desta faixa (uma por camada), na ordem das camadas."""
    d = work_dir(item)
    names = ["camada1.scraft", "camada2.scraft"] if item["layers"] == 2 else ["faixa.scraft"]
    return [os.path.join(d, n) for n in names]


def prepare_soundcraft(item: dict, progress=None) -> list[str]:
    """Cria (se ainda não existem) as sessões .scraft com a música do jogo. Devolve os caminhos."""
    ss = sessions(item)
    if all(os.path.isfile(s) for s in ss):
        return ss
    wavs = export_for_edit(item, progress)
    for k, (w, s) in enumerate(zip(wavs, ss), 1):
        if os.path.isfile(s):
            continue
        if progress:
            progress(f"Criando a sessão do SoundCraft ({os.path.basename(s)})...")
        name = f"{item['soundfile']} {os.path.splitext(item['file'])[0]}" + (f" camada {k}" if len(ss) > 1 else "")
        _sc(["run", "--cmd", "session.new=" + json.dumps({"name": name, "sample_rate": 44100, "bit_depth": 16}),
             "--cmd", "file.import_audio=" + json.dumps({"path": w}), "--save", s])
    return ss


def export_soundcraft(item: dict, progress=None) -> list[str]:
    """Exporta (bounce) as sessões SALVAS. Devolve os WAV na ordem das camadas."""
    out = []
    for k, s in enumerate(sessions(item), 1):
        if not os.path.isfile(s):
            raise FileNotFoundError(f"falta a sessão {os.path.basename(s)}: use 'Editar no SoundCraft' antes")
        w = s[:-7] + "_exportada.wav"
        if os.path.isfile(w):
            os.remove(w)
        if progress:
            progress(f"O SoundCraft está exportando {os.path.basename(s)}...")
        _sc(["run", "--in", s, "--bounce", w])
        if not os.path.isfile(w):
            raise RuntimeError(f"o SoundCraft não gerou {os.path.basename(w)}")
        out.append(w)
    return out
