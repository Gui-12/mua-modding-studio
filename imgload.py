"""Abrir uma imagem de qualquer formato comum para usar no jogo (HUD, textura, ícone, tela de loading...).

Quem chama recebe sempre uma imagem PIL em RGBA; a gravação no formato do jogo continua com quem chama.
Aceita PNG, JPG, DDS, TGA, BMP, GIF, WEBP, TIF, ICO, PSD/PSB (camadas mescladas) e .igb com uma única imagem.
"""
from __future__ import annotations

EXTS = (".png", ".jpg", ".jpeg", ".dds", ".tga", ".bmp", ".gif", ".webp", ".tif", ".tiff", ".ico", ".psd", ".psb", ".igb")
PATTERN = " ".join("*" + e for e in EXTS)
TYPES = [("Imagem", PATTERN), ("Todos", "*.*")]


def _psd(data: bytes):
    from PIL import Image
    from imagem import psd
    return Image.fromarray(psd.read_psd(data).flatten_rgba(), "RGBA")


def _igb(data: bytes):
    from PIL import Image
    from galeria import igb
    ims = igb.images(data)
    if not ims:
        raise ValueError("Este IGB não tem imagens embutidas.")
    if len(ims) > 1:
        raise ValueError(f"Este IGB tem {len(ims)} imagens. Exporte a que você quer em 'Texturas de IGB' e carregue o PNG.")
    return Image.fromarray(ims[0][1].copy(), "RGBA")


def open_image(path: str):
    """Imagem PIL em RGBA, já carregada (o arquivo fica livre). Levanta exceção se não der para ler."""
    import io
    from PIL import Image
    with open(path, "rb") as f:
        data = f.read()
    if path.lower().endswith(".igb"):
        return _igb(data)
    if data[:4] == b"8BPS":
        try:
            return _psd(data)
        except Exception:  # noqa: BLE001 - PSD que o nosso leitor não entende: a imagem mesclada, pelo Pillow
            pass
    with Image.open(io.BytesIO(data)) as im:
        im.seek(0)
        im.load()
        fmt = im.format
        if im.mode.startswith("I;16"):  # cinza de 16 bits: o convert do Pillow estouraria para branco
            import numpy as np
            im = Image.fromarray((np.asarray(im).astype(np.uint32) // 257).astype(np.uint8), "L")
        out = im.convert("RGBA")
    # DDS/TGA/BMP de 32 bits muitas vezes trazem o alfa zerado só porque o programa não o usa: seria uma imagem invisível
    if fmt in ("DDS", "TGA", "BMP") and out.getchannel("A").getextrema()[1] == 0:
        out.putalpha(255)
    return out
