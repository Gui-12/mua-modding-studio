"""Sofdec (.sfd, CRI) do MUA: ler e montar. Sem tkinter.

Formato (conferido nos 52 vídeos do jogo, 2026-12-02):
  MPEG-1 Program Stream em pacotes FIXOS de 2048 bytes:
    pacote 0 e 1   pack header + system header (0xBB) + padding (0xBE)
    pacote 2       private stream 2 (0xBF): 'SofdecStream' + nome do arquivo + data + 'SFM Ver.2.21 2003 CRI-MW'
    pacote 3       0xBF 'CRITAGS' (quadros, fps, tamanho...) + padding
    depois         áudio 0xC0 (ADX: o arquivo .adx inteiro, cabeçalho 0x8000 no 1º pacote) e vídeo 0xE0 (MPEG-1,
                   768x432, GOP 15 'IPBBBBPBBBB...', 29,97 ou 30 fps) intercalados pelo tempo
    último         0x000001B9 (fim) + 0xFF até 2048
  Vídeo: PES de 2030 bytes, STD 0x602E, PTS+DTS (I/P) ou PTS (B) no pacote onde a imagem começa, senão 0x0F.
  Áudio: PES de 2023 bytes (STD 0x4004 + PTS) + 1 byte de padding (0xBE); PTS = nº do pacote x duração de 2016 bytes.
"""
from __future__ import annotations

import re

PACK = 2048
V_LEN = 2030
A_LEN = 2023
A_DATA = A_LEN - 2 - 5   # 2016 bytes de ADX por pacote
V_DATA = V_LEN - 2 - 10  # 2018 bytes de imagem por pacote


def _scr(scr: int, mux: int) -> bytes:
    return bytes([0x21 | ((scr >> 29) & 0x0E), (scr >> 22) & 0xFF, ((scr >> 14) & 0xFE) | 1, (scr >> 7) & 0xFF,
                  ((scr << 1) & 0xFE) | 1, 0x80 | ((mux >> 15) & 0x7F), (mux >> 7) & 0xFF, ((mux << 1) & 0xFE) | 1])


def _ts(prefix: int, t: int) -> bytes:
    return bytes([(prefix << 4) | (((t >> 30) & 7) << 1) | 1, (t >> 22) & 0xFF, ((t >> 14) & 0xFE) | 1,
                  (t >> 7) & 0xFF, ((t << 1) & 0xFE) | 1])


def read_scr(b: bytes):
    v = ((b[0] >> 1) & 7) << 30 | b[1] << 22 | (b[2] >> 1) << 15 | b[3] << 7 | b[4] >> 1
    mux = ((b[5] & 0x7F) << 15) | (b[6] << 7) | (b[7] >> 1)
    return v, mux


# ------------------------------------------------------------------ ler
def info(path: str) -> dict:
    """Resumo de um .sfd: tamanho, quadros, fps, largura/altura, canais e taxa do ADX, nome interno."""
    with open(path, "rb") as f:
        head = f.read(64 * 1024)
    out = {"ok": head[:4] == b"\x00\x00\x01\xba" and b"SofdecStream" in head}
    m = re.search(rb"SofdecStream {12}.{8}([^\x00]{1,12})", head, re.S)
    out["internal"] = m.group(1).decode("latin-1").strip() if m else ""
    i = head.find(b"\x00\x00\x01\xb3")
    if i >= 0:
        b = head[i + 4:i + 8]
        out["w"], out["h"] = (b[0] << 4) | (b[1] >> 4), ((b[1] & 15) << 8) | b[2]
        out["fps"] = {1: 23.976, 2: 24, 3: 25, 4: 29.97, 5: 30, 6: 50, 7: 59.94, 8: 60}.get(b[3] & 15, 30)
    j = head.find(b"\x00\x00\x01\xc0")
    if j >= 0:
        p = head[j + 6:j + 6 + 40]
        k = 0
        while p[k] == 0xFF:
            k += 1
        if p[k] & 0xC0 == 0x40:
            k += 2
        k += {2: 5, 3: 10}.get(p[k] >> 4, 1)
        a = p[k:k + 16]
        if a[:2] == b"\x80\x00":
            out["channels"], out["rate"] = a[7], int.from_bytes(a[8:12], "big")
            out["samples"] = int.from_bytes(a[12:16], "big")
            out["seconds"] = out["samples"] / max(1, out["rate"])
    tags = head[PACK * 3:PACK * 4]
    fields = [x.decode("latin-1").strip() for x in tags.split(b"\x00") if x.strip()]
    try:
        k = fields.index("0V029970") if "0V029970" in fields else next(i for i, x in enumerate(fields) if x.startswith("0V0"))
        out["frames"] = int(fields[k + 1])
    except (StopIteration, ValueError, IndexError):
        pass
    return out


# ------------------------------------------------------------------ montar
def _pictures(m1v: bytes):
    """[(offset, tipo 1=I 2=P 3=B, ordem de exibição)] das imagens do MPEG-1 elementar, em ordem de código."""
    out, base, gop_max = [], 0, -1
    i = 0
    while True:
        i = m1v.find(b"\x00\x00\x01", i)
        if i < 0 or i + 6 > len(m1v):
            break
        code = m1v[i + 3]
        if code == 0xB8:  # GOP: a ordem de exibição recomeça depois do maior número do GOP anterior
            base += gop_max + 1
            gop_max = -1
        elif code == 0x00:
            tr = (m1v[i + 4] << 2) | (m1v[i + 5] >> 6)
            typ = (m1v[i + 5] >> 3) & 7
            gop_max = max(gop_max, tr)
            out.append((i, typ, base + tr))
        i += 3
    if out and base == 0 and m1v.count(b"\x00\x00\x01\xb8") <= 1:
        pass
    return out


def _fix_header_pack(pack: bytes) -> bytes:
    return pack if len(pack) == PACK else pack[:PACK].ljust(PACK, b"\xff")


def _patch_tags(pack3: bytes, old_frames: int | None, new_frames: int) -> bytes:
    """Troca o nº de quadros nas etiquetas CRITAGS (mesma largura de texto; sem isso o tamanho não muda)."""
    if not old_frames:
        return pack3
    b = bytearray(pack3)
    for old, new in ((old_frames, new_frames), (old_frames - 1, new_frames - 1)):
        o, n = str(old).encode(), str(new).encode()
        if len(n) > len(o):
            continue
        b2 = re.sub(rb"(?<=[\x00 ])" + re.escape(o) + rb"(?=\x00)", n.rjust(len(o)), bytes(b))
        b = bytearray(b2)
    return bytes(b)


def mux(m1v: bytes, adx: bytes, template: bytes, fps: float, rate: int, channels: int) -> bytes:
    """Monta um .sfd: vídeo MPEG-1 elementar + arquivo .adx + os 4 pacotes de cabeçalho de um .sfd do jogo."""
    if template[:4] != b"\x00\x00\x01\xba" or b"SofdecStream" not in template[:PACK * 4]:
        raise ValueError("o molde não é um .sfd do jogo")
    if adx[:2] != b"\x80\x00":
        raise ValueError("o áudio não é ADX")
    head = [template[k * PACK:(k + 1) * PACK] for k in range(4)]
    old = info_bytes(template)
    _scr0, mux_rate = read_scr(template[4:12])
    head[3] = _patch_tags(head[3], old.get("frames"), len(_pictures(m1v)))
    T = 90000.0 * 1001 / 30000 if abs(fps - 29.97) < 0.01 else 90000.0 / fps  # 29,97 exato (a CRI usa 3006 com correção a cada ~30 quadros = a mesma média)
    pics = _pictures(m1v)
    if not pics:
        raise ValueError("o vídeo MPEG-1 não tem imagens")
    starts = [p[0] for p in pics]
    a_dur = (A_DATA / (18 * channels)) * 32 * 90000.0 / rate
    out = bytearray(b"".join(head))
    vpos, apos, aidx = 0, 0, 0
    pidx = 0          # próxima imagem ainda não marcada
    vtime = 0.0       # DTS da última imagem começada
    while vpos < len(m1v) or apos < len(adx):
        n = len(out) // PACK
        scr = int(round((n * PACK + 14) * 90000 / (mux_rate * 50)))  # ~ como o muxer da CRI
        a_pts = aidx * a_dur
        use_audio = apos < len(adx) and (vpos >= len(m1v) or a_pts <= vtime)
        pk = bytearray(b"\x00\x00\x01\xba" + _scr(scr, mux_rate))
        if use_audio:
            chunk = adx[apos:apos + A_DATA]
            apos += len(chunk)
            body = b"\x40\x04" + _ts(2, int(round(a_pts))) + chunk
            pk += b"\x00\x00\x01\xc0" + len(body).to_bytes(2, "big") + body
            aidx += 1
        else:
            # como nos originais: sempre V_DATA bytes de imagem; o cabeçalho ocupa 10 bytes (PTS+DTS, ou PTS/0x0F
            # completados com 0xFF de enchimento). A 1ª imagem que começa no pacote recebe as marcas de tempo.
            chunk = m1v[vpos:vpos + V_DATA]
            cand = pidx if pidx < len(pics) and starts[pidx] < vpos + len(chunk) else None
            if cand is not None:
                _off, typ, disp = pics[cand]
                pts, dts = int(round(disp * T)), int(round(cand * T))
                ts = _ts(3, pts) + _ts(1, dts) if typ in (1, 2) else _ts(2, pts)
                vtime = cand * T
                pidx = cand + 1
                while pidx < len(pics) and starts[pidx] < vpos + len(chunk):  # outras imagens no mesmo pacote
                    vtime = pidx * T
                    pidx += 1
            else:
                ts = b"\x0f"
            vpos += len(chunk)
            body = b"\xff" * (10 - len(ts)) + b"\x60\x2e" + ts + chunk
            pk += b"\x00\x00\x01\xe0" + len(body).to_bytes(2, "big") + body
        rest = PACK - len(pk)
        if 0 < rest < 6:  # não cabe um padding: enchimento 0xFF no começo do cabeçalho do PES (MPEG-1 permite até 16)
            L = int.from_bytes(pk[16:18], "big") + rest
            pk = pk[:16] + L.to_bytes(2, "big") + b"\xff" * rest + pk[18:]
            rest = 0
        if rest >= 6:
            fill = b"\x0f" if rest == 7 else b"\xff" * (rest - 6)  # o padding de 1 byte do áudio é 0x0F nos originais
            pk += b"\x00\x00\x01\xbe" + (rest - 6).to_bytes(2, "big") + fill
        out += pk
    out += b"\x00\x00\x01\xb9" + b"\xff" * (PACK - 4)
    return bytes(out)


def info_bytes(data: bytes) -> dict:
    tags = data[PACK * 3:PACK * 4]
    fields = [x.decode("latin-1").strip() for x in tags.split(b"\x00") if x.strip()]
    out = {}
    for i, x in enumerate(fields):
        if x.startswith("0V0") and i + 1 < len(fields) and fields[i + 1].isdigit():
            out["frames"] = int(fields[i + 1])
            break
    return out
