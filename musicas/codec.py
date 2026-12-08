"""Codec das músicas do MUA (PC): IMA ADPCM estéreo dentro dos bancos ZSNDPC (formato de arquivo 0). Sem tkinter.

Conferido 2026-12-02 (heli3_v, nyc1_v, asgrd1_v e o addon 'Alternate NYC Music'):
  marca 0x02 (exploração '_a', ambiente 'amb'):  1 faixa estéreo. Cada byte = 1 quadro: nibble baixo = esquerda,
      nibble alto = direita. IMA ADPCM padrão, preditor e índice começam em 0 em cada canal.
  marca 0x22 (combate '_c', especial '_x'):      2 faixas estéreo (camadas) intercaladas em blocos de 8192 bytes:
      bloco 0 = camada 1, bloco 1 = camada 2, bloco 2 = camada 1... cada camada é como a marca 0x02.
  Taxa: campo u32 no registro do sample (22050, 41000, 44100...).
"""
from __future__ import annotations

import numpy as np

STEPS = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97,
         107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796,
         876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871,
         5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623,
         27086, 29794, 32767]
IDX = [-1, -1, -1, -1, 2, 4, 6, 8]
BLOCK = 8192
FLAG_STEREO = 0x02
FLAG_LAYERS = 0x20


def _tables():
    """(diff[index][nibble], next_index[index][nibble]) pré-calculados."""
    diff = [[0] * 16 for _ in range(89)]
    nxt = [[0] * 16 for _ in range(89)]
    for i in range(89):
        st = STEPS[i]
        for n in range(16):
            d = st >> 3
            if n & 4:
                d += st
            if n & 2:
                d += st >> 1
            if n & 1:
                d += st >> 2
            diff[i][n] = -d if n & 8 else d
            nxt[i][n] = min(88, max(0, i + IDX[n & 7]))
    return diff, nxt


DIFF, NEXT = _tables()


def decode_nibbles(nibs) -> np.ndarray:
    """Nibbles (0-15) de UM canal -> int16."""
    out = np.empty(len(nibs), np.int16)
    p, i = 0, 0
    diff, nxt = DIFF, NEXT
    for k, n in enumerate(nibs):
        p += diff[i][n]
        if p > 32767:
            p = 32767
        elif p < -32768:
            p = -32768
        i = nxt[i][n]
        out[k] = p
    return out


def encode_channel(samples: np.ndarray) -> np.ndarray:
    """int16 de UM canal -> nibbles (uint8 0-15), IMA padrão começando em preditor 0 / índice 0."""
    out = np.empty(len(samples), np.uint8)
    p, i = 0, 0
    diff, nxt, steps = DIFF, NEXT, STEPS
    for k, s in enumerate(samples.tolist()):
        st = steps[i]
        delta = s - p
        n = 0
        if delta < 0:
            n = 8
            delta = -delta
        if delta >= st:
            n |= 4
            delta -= st
        if delta >= st >> 1:
            n |= 2
            delta -= st >> 1
        if delta >= st >> 2:
            n |= 1
        p += diff[i][n]
        if p > 32767:
            p = 32767
        elif p < -32768:
            p = -32768
        i = nxt[i][n]
        out[k] = n
    return out


def decode_stereo(data: bytes) -> np.ndarray:
    """Uma camada (marca 0x02) -> int16 (n, 2)."""
    b = np.frombuffer(data, np.uint8)
    L = decode_nibbles((b & 15).tolist())
    R = decode_nibbles((b >> 4).tolist())
    return np.stack([L, R], axis=1)


def encode_stereo(pcm: np.ndarray) -> bytes:
    """int16 (n, 2) -> bytes de uma camada (nibble baixo = esquerda)."""
    if pcm.ndim == 1:
        pcm = np.stack([pcm, pcm], axis=1)
    L = encode_channel(pcm[:, 0])
    R = encode_channel(pcm[:, 1])
    return (L | (R << 4)).astype(np.uint8).tobytes()


def split_layers(data: bytes) -> tuple[bytes, bytes]:
    """Marca 0x22: separa as duas camadas (blocos de 8192 bytes alternados)."""
    a, b = bytearray(), bytearray()
    for k in range(0, len(data), 2 * BLOCK):
        a += data[k:k + BLOCK]
        b += data[k + BLOCK:k + 2 * BLOCK]
    return bytes(a), bytes(b)


def join_layers(a: bytes, b: bytes) -> bytes:
    """Duas camadas -> dados intercalados em blocos de 8192 (como nos originais: a última pode ser incompleta)."""
    out = bytearray()
    for k in range(0, max(len(a), len(b)), BLOCK):
        out += a[k:k + BLOCK] + b[k:k + BLOCK]
    return bytes(out)


def fit_length(pcm: np.ndarray, frames: int) -> np.ndarray:
    """Corta ou completa com silêncio (para as duas camadas terem o mesmo tamanho)."""
    if len(pcm) >= frames:
        return pcm[:frames]
    pad = np.zeros((frames - len(pcm), pcm.shape[1]), np.int16)
    return np.concatenate([pcm, pad])


def decode(data: bytes, flags: int) -> list[np.ndarray]:
    """Arquivo de música -> lista de camadas, cada uma int16 (n, 2)."""
    if flags & FLAG_LAYERS:
        a, b = split_layers(data)
        return [decode_stereo(a), decode_stereo(b)]
    return [decode_stereo(data)]


def encode(layers: list[np.ndarray], flags: int) -> bytes:
    """Camadas int16 (n, 2) -> dados do arquivo no formato da marca (0x02 = 1 camada, 0x22 = 2)."""
    if flags & FLAG_LAYERS:
        a = encode_stereo(layers[0])
        b = encode_stereo(layers[1] if len(layers) > 1 else layers[0])
        return join_layers(a, b)
    return encode_stereo(layers[0])
