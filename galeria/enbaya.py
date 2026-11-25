"""Decodificador do formato Enbaya (animações comprimidas do Alchemy usadas no MUA/XML2).

Port em Python do decodificador do projeto enbrip, de korenkonder (licença MIT):
    https://github.com/korenkonder/enbrip
    Copyright (c) 2020-2025 korenkonder

    Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
    associated documentation files (the "Software"), to deal in the Software without restriction, including
    without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
    copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the
    following conditions: The above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF
    ANY KIND.

Só a parte de leitura (para frente), que é o que a pré-visualização precisa: devolve, para cada amostra do
tempo, o quaternion (x, y, z, w) e a translação (x, y, z) de cada trilha.
"""
from __future__ import annotations

import struct

import numpy as np

_SHIFT2 = (6, 4, 2, 0)
_SHIFT4 = (4, 0)
_VAL2 = (0, 1, 0, -1)
_VAL4 = (0, 8, 2, 3, 4, 5, 6, 7, -8, -7, -6, -5, -4, -3, -2, -9)
HEADER = 80  # 20 u32


class EnbayaError(Exception):
    pass


class _Cursor:
    __slots__ = ("b", "p", "fmt", "size")

    def __init__(self, b, p, fmt, size):
        self.b, self.p, self.fmt, self.size = b, p, fmt, size

    def next(self):
        v = struct.unpack_from(self.fmt, self.b, self.p)[0]
        self.p += self.size
        return v


class _Bits:
    """Valores de 2 ou 4 bits empacotados (do bit mais alto para o mais baixo)."""
    __slots__ = ("b", "p", "n", "shifts", "mask")

    def __init__(self, b, p, shifts, mask):
        self.b, self.p, self.n, self.shifts, self.mask = b, p, 0, shifts, mask

    def next(self):
        if self.n == len(self.shifts):
            self.n = 0
            self.p += 1
        v = (self.b[self.p] >> self.shifts[self.n]) & self.mask
        self.n += 1
        return v


def decode(stream: bytes) -> dict:
    """stream = conteúdo de _enbayaAnimationStream. Devolve {tracks, rate, duration, frames: array (amostras, trilhas, 7)}."""
    b = bytes(stream)
    if len(b) < HEADER:
        raise EnbayaError("Fluxo Enbaya curto demais.")
    (sig, tracks, qerr, duration, rate,
     ii2, ii8, ii16, ii32, ti2, ti4, ti8, ti16, ti32, su2, su8, su16, su32, flags_len, _data) = struct.unpack_from("<IIffI15I", b, 0)
    if not (0 < tracks <= 4096 and 0 < rate <= 1000 and 0 <= duration < 3600 and qerr > 0):
        raise EnbayaError("Cabeçalho Enbaya inválido.")
    # ordem dos blocos no arquivo (igual ao enbrip)
    o_init32 = HEADER
    o_t32 = o_init32 + ii32
    o_s32 = o_t32 + ti32
    o_init16 = o_s32 + su32
    o_t16 = o_init16 + ii16
    o_s16 = o_t16 + ti16
    o_init2 = o_s16 + su16
    o_init8 = o_init2 + ii2
    o_t2 = o_init8 + ii8
    o_t4 = o_t2 + ti2
    o_t8 = o_t4 + ti4
    o_s2 = o_t8 + ti8
    o_s8 = o_s2 + su2
    o_flags = o_s8 + su8
    if o_flags + flags_len > len(b) or flags_len < tracks:
        raise EnbayaError("Fluxo Enbaya truncado.")
    b = b + b"\0" * 8  # leituras de 2/4 bits podem espiar 1 byte além

    init2 = _Bits(b, o_init2, _SHIFT2, 3)
    init8, init16, init32 = _Cursor(b, o_init8, "<b", 1), _Cursor(b, o_init16, "<h", 2), _Cursor(b, o_init32, "<i", 4)
    t2, t4 = _Bits(b, o_t2, _SHIFT2, 3), _Bits(b, o_t4, _SHIFT4, 15)
    t8, t16, t32 = _Cursor(b, o_t8, "<b", 1), _Cursor(b, o_t16, "<h", 2), _Cursor(b, o_t32, "<i", 4)
    s2 = _Bits(b, o_s2, _SHIFT2, 3)
    s8, s16, s32 = _Cursor(b, o_s8, "<B", 1), _Cursor(b, o_s16, "<H", 2), _Cursor(b, o_s32, "<I", 4)

    def init_val():
        v = init2.next()
        return v if v == 0 else (init8, init16, init32)[v - 1].next()

    def track_val():
        v = t2.next()
        if v != 2:
            return _VAL2[v]
        v = t4.next()
        if v != 0:
            return _VAL4[v]
        v = t8.next()
        if v == 0:
            v = t16.next()
            if v == 0:
                v = t32.next()
        elif 0 < v < 9:
            v += 0x7F
        elif -9 < v < 0:
            v -= 0x80
        return v

    def state_val():
        v = s2.next()
        return v if v == 0 else (s8, s16, s32)[v - 1].next()

    sps = 1.0 / rate
    comps = tracks * 7
    # amostra 0
    next_step = state_val()
    acc = np.array([[init_val() for _ in range(7)] for _ in range(tracks)], np.float64)
    cur = acc * qerr
    cur[:, :4] /= np.maximum(np.linalg.norm(cur[:, :4], axis=1, keepdims=True), 1e-12)
    flags = list(b[o_flags:o_flags + tracks])
    acc[:] = 0
    out = [cur.copy()]
    sample = 0
    t = 0.0
    while duration - t > 0.00001 and sample < 100000:
        if sample > 0:  # liga/desliga os componentes que mudam (máquina de estados)
            i = 0
            while i < comps:
                if next_step == 0:
                    flags[i // 7] ^= 1 << (i % 7)
                    next_step = state_val()
                    i += 1
                else:
                    step = min(next_step, comps - i)
                    i += step
                    next_step -= step
        for k in range(tracks):
            f = flags[k]
            if f:
                row = acc[k]
                for j in range(7):
                    if f & (1 << j):
                        row[j] += track_val()
        cur = cur + acc * qerr
        cur[:, :4] /= np.maximum(np.linalg.norm(cur[:, :4], axis=1, keepdims=True), 1e-12)
        out.append(cur.copy())
        sample += 1
        t = sample * sps
    return {"tracks": tracks, "rate": rate, "duration": float(duration), "frames": np.stack(out)}
