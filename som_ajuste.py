"""Ajuste de som para os bancos do jogo (cortar, volume, fades, converter para o formato certo). Sem tkinter.

Formato dos sons de personagem/efeito (medido em todos os bancos do mod, 2026-12-08):
    35 mil sons = IMA ADPCM MONO (arquivo formato 106, marca 0x00), 22050 Hz; ~330 com marca 0x01 (loop);
    ~360 vozes a 44100/48000. Marca 0x02 = estéreo e 0x20 = 2 camadas: são as MÚSICAS (módulo Músicas).
Então o padrão de conversão é: mono, 16 bits, 22050 Hz -> ADPCM 4 bits (zsnd.adpcm_encode).

Fluxo: carregar (qualquer formato via ffmpeg, ou o PCM de um som do banco) -> float32 mono na taxa de trabalho
-> Ajuste.render() -> int16 na taxa do jogo -> zsnd.Bank.replace_pcm / add_pcm.
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass

import numpy as np

import zsnd

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "cache", "som_ajuste")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
GAME_RATES = (22050, 44100, 11025)
DEFAULT_RATE = 22050
FLAG_LOOP, FLAG_STEREO, FLAG_LAYERS = 0x01, 0x02, 0x20


def ffmpeg() -> str | None:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW, **kw)


# ------------------------------------------------------------------ carregar
def load_file(path: str, rate: int | None = None) -> tuple[np.ndarray, int]:
    """Qualquer áudio (WAV, MP3, OGG, FLAC, M4A, som de vídeo...) -> (float32 mono -1..1, taxa).
    rate=None mantém a taxa do arquivo (quando dá para saber)."""
    ff = ffmpeg()
    if ff:
        src_rate = rate or probe_rate(path) or 44100
        r = _run([ff, "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(int(src_rate)), "-f", "s16le",
                  "-acodec", "pcm_s16le", "-"])
        if r.returncode == 0 and r.stdout:
            return np.frombuffer(r.stdout, "<i2").astype(np.float32) / 32768.0, int(src_rate)
        if not path.lower().endswith(".wav"):
            raise RuntimeError("ffmpeg não leu o áudio: " + r.stderr.decode("utf-8", "replace")[-300:])
    if not path.lower().endswith(".wav"):
        raise RuntimeError("sem ffmpeg só dá para abrir .wav (o ffmpeg vem com o pacote imageio-ffmpeg)")
    vals, src_rate, _ = zsnd.read_wav(path)
    x = np.asarray(vals, np.float32) / 32768.0
    return (resample(x, src_rate, rate) if rate else x), int(rate or src_rate)


def probe_rate(path: str) -> int | None:
    """Taxa do arquivo pelo cabeçalho que o ffmpeg imprime (sem ffprobe)."""
    ff = ffmpeg()
    if not ff:
        return None
    r = _run([ff, "-hide_banner", "-i", path])
    import re
    m = re.search(r"Audio:.*?(\d{4,6}) Hz", r.stderr.decode("utf-8", "replace"))
    return int(m.group(1)) if m else None


def from_bank(bank: zsnd.Bank, i: int) -> tuple[np.ndarray, int]:
    """Som do banco -> (float32 mono, taxa)."""
    if is_stereo(bank, i):
        raise ValueError("este é um som estéreo (música da fase): use o módulo Músicas")
    return np.asarray(bank.pcm(i), np.float32) / 32768.0, bank.rate(i)


def flags(bank: zsnd.Bank, i: int) -> int:
    import struct
    return struct.unpack_from("<H", bank.samples[bank.sample_of(i)][1], 2)[0]


def is_stereo(bank: zsnd.Bank, i: int) -> bool:
    return bool(flags(bank, i) & (FLAG_STEREO | FLAG_LAYERS)) or bank.fmt(i) not in (zsnd.FMT_ADPCM,)


# ------------------------------------------------------------------ taxa
def resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    """Troca a taxa. Usa o ffmpeg (filtro de boa qualidade); sem ele, interpolação linear."""
    if src == dst or len(x) == 0:
        return x.astype(np.float32, copy=False)
    ff = ffmpeg()
    if ff:
        r = _run([ff, "-v", "error", "-f", "f32le", "-ar", str(src), "-ac", "1", "-i", "-",
                  "-ar", str(dst), "-f", "f32le", "-"], input=np.ascontiguousarray(x, "<f4").tobytes())
        if r.returncode == 0 and r.stdout:
            return np.frombuffer(r.stdout, "<f4").copy()
    n = max(1, int(round(len(x) * dst / src)))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


# ------------------------------------------------------------------ medir
def peak_db(x: np.ndarray) -> float:
    p = float(np.abs(x).max()) if len(x) else 0.0
    return 20 * np.log10(p) if p > 1e-9 else -120.0


def silence_bounds(x: np.ndarray, rate: int, thresh_db: float = -45.0, keep_ms: float = 15) -> tuple[int, int]:
    """Início/fim sem o silêncio das pontas (deixa keep_ms de folga)."""
    if len(x) == 0:
        return 0, 0
    loud = np.nonzero(np.abs(x) > 10 ** (thresh_db / 20))[0]
    if len(loud) == 0:
        return 0, len(x)
    k = int(rate * keep_ms / 1000)
    return max(0, int(loud[0]) - k), min(len(x), int(loud[-1]) + 1 + k)


def peaks(x: np.ndarray, width: int) -> tuple[np.ndarray, np.ndarray]:
    """(mínimo, máximo) por coluna para desenhar a onda."""
    width = max(1, width)
    if len(x) == 0:
        z = np.zeros(width, np.float32)
        return z, z
    edges = np.linspace(0, len(x), width + 1).astype(int)
    lo = np.zeros(width, np.float32)
    hi = np.zeros(width, np.float32)
    for c, (a, b) in enumerate(zip(edges[:-1], edges[1:])):
        if b > a:
            seg = x[a:b]
            lo[c], hi[c] = seg.min(), seg.max()
        elif a < len(x):
            lo[c] = hi[c] = x[a]
    return lo, hi


# ------------------------------------------------------------------ ajuste
@dataclass
class Ajuste:
    start: int = 0             # amostra inicial (na taxa da fonte)
    end: int | None = None     # amostra final (exclusiva); None = até o fim
    gain_db: float = 0.0
    normalize: bool = False    # pico em norm_db (ignora gain_db)
    norm_db: float = -1.0
    fade_in_ms: float = 0.0
    fade_out_ms: float = 0.0
    rate: int = DEFAULT_RATE   # taxa gravada no jogo
    speed: float = 1.0         # 1.0 = normal; >1 mais rápido e agudo (troca de taxa sem corrigir o tom)

    def render(self, x: np.ndarray, src_rate: int) -> np.ndarray:
        """Fonte float32 -> int16 mono na taxa do jogo (com corte, volume e fades)."""
        end = len(x) if self.end is None else max(0, min(len(x), self.end))
        y = x[max(0, min(self.start, end)):end].astype(np.float32, copy=True)
        if self.normalize:
            p = float(np.abs(y).max()) if len(y) else 0.0
            if p > 1e-9:
                y *= (10 ** (self.norm_db / 20)) / p
        elif self.gain_db:
            y *= 10 ** (self.gain_db / 20)
        for ms, rev in ((self.fade_in_ms, False), (self.fade_out_ms, True)):
            n = min(len(y), int(src_rate * ms / 1000))
            if n > 1:
                ramp = np.linspace(0.0, 1.0, n, dtype=np.float32) ** 2  # curva suave (o ouvido percebe em log)
                if rev:
                    y[-n:] *= ramp[::-1]
                else:
                    y[:n] *= ramp
        eff = src_rate * (self.speed if self.speed > 0 else 1.0)
        y = resample(y, int(round(eff)), int(self.rate))
        return (np.clip(y, -1.0, 1.0) * 32767).round().astype(np.int16)

    def clipping(self, x: np.ndarray) -> bool:
        if self.normalize:
            return False
        end = len(x) if self.end is None else self.end
        p = float(np.abs(x[self.start:end]).max()) if end > self.start else 0.0
        return p * 10 ** (self.gain_db / 20) > 1.0


def as_in_game(pcm: np.ndarray) -> np.ndarray:
    """O que o jogo vai tocar: codifica em ADPCM e decodifica de volta (para ouvir a perda antes de gravar)."""
    data = zsnd.adpcm_encode(pcm.tolist())
    return np.asarray(zsnd.adpcm_decode(data)[:len(pcm)], np.int16)


def wav_bytes(pcm: np.ndarray, rate: int) -> bytes:
    return zsnd.make_wav(pcm.astype(np.int16).tolist(), int(rate))


def write_wav(path: str, pcm: np.ndarray, rate: int):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(wav_bytes(pcm, rate))


def adpcm_kb(n_samples: int) -> float:
    return (n_samples + 1) // 2 / 1024


# ------------------------------------------------------------------ SoundCraft (mesma instalação do módulo Músicas)
def work_dir(name: str) -> str:
    import re
    d = os.path.join(WORK, re.sub(r"[^a-z0-9_+-]+", "_", name.lower()).strip("_") or "som")
    os.makedirs(d, exist_ok=True)
    return d


def soundcraft_ready() -> bool:
    try:
        from musicas import core as mc
    except Exception:
        return False
    return bool(mc.soundcraft_exe() and mc.soundcraft_cli())


def open_in_soundcraft(name: str, x: np.ndarray, rate: int) -> str:
    """Grava a fonte em WAV na pasta de trabalho, cria a sessão .scraft (se não houver) e abre o SoundCraft."""
    from musicas import core as mc
    d = work_dir(name)
    src = os.path.join(d, "original.wav")
    sess = os.path.join(d, "som.scraft")
    if not os.path.isfile(sess):
        write_wav(src, (np.clip(x, -1, 1) * 32767).astype(np.int16), rate)
        mc._sc(["run", "--cmd", "session.new=" + json.dumps({"name": name, "sample_rate": 44100, "bit_depth": 16}),
                "--cmd", "file.import_audio=" + json.dumps({"path": src}), "--save", sess])
    mc.open_soundcraft([sess])
    return sess


def bring_from_soundcraft(name: str) -> str:
    """Exporta (bounce) a sessão SALVA e devolve o WAV."""
    from musicas import core as mc
    d = work_dir(name)
    sess = os.path.join(d, "som.scraft")
    if not os.path.isfile(sess):
        raise FileNotFoundError("ainda não há sessão do SoundCraft para este som: use 'Abrir no SoundCraft' antes")
    out = os.path.join(d, "som_exportado.wav")
    if os.path.isfile(out):
        os.remove(out)
    mc._sc(["run", "--in", sess, "--bounce", out])
    if not os.path.isfile(out):
        raise RuntimeError("o SoundCraft não gerou o WAV")
    return out


def forget_soundcraft(name: str):
    """Apaga a sessão (para a próxima abertura partir do som atual)."""
    p = os.path.join(work_dir(name), "som.scraft")
    if os.path.isfile(p):
        os.remove(p)
