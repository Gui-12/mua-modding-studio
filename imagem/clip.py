"""Área de transferência do Windows com imagem (PNG com transparência + DIB para os outros programas)."""
from __future__ import annotations

import io
import sys

import numpy as np
from PIL import Image

CF_DIB = 8


def _api():
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    u.OpenClipboard.argtypes = [wintypes.HWND]
    u.OpenClipboard.restype = wintypes.BOOL
    u.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    u.SetClipboardData.restype = wintypes.HANDLE
    u.GetClipboardData.argtypes = [wintypes.UINT]
    u.GetClipboardData.restype = wintypes.HANDLE
    u.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    u.RegisterClipboardFormatW.restype = wintypes.UINT
    u.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    k.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k.GlobalAlloc.restype = wintypes.HGLOBAL
    k.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    k.GlobalSize.argtypes = [wintypes.HGLOBAL]
    k.GlobalSize.restype = ctypes.c_size_t
    return ctypes, u, k


def _put(ctypes, u, k, fmt, data: bytes):
    h = k.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
    p = k.GlobalLock(h)
    ctypes.memmove(p, data, len(data))
    k.GlobalUnlock(h)
    u.SetClipboardData(fmt, h)


def copy_image(rgba: np.ndarray) -> bool:
    if sys.platform != "win32" or rgba.size == 0:
        return False
    try:
        ctypes, u, k = _api()
        im = Image.fromarray(rgba, "RGBA")
        png = io.BytesIO()
        im.save(png, "PNG")
        # DIB 24 bits sobre branco (programas sem suporte a PNG na área de transferência)
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        bmp = io.BytesIO()
        bg.convert("RGB").save(bmp, "BMP")
        dib = bmp.getvalue()[14:]
        if not u.OpenClipboard(None):
            return False
        try:
            u.EmptyClipboard()
            _put(ctypes, u, k, u.RegisterClipboardFormatW("PNG"), png.getvalue())
            _put(ctypes, u, k, CF_DIB, dib)
        finally:
            u.CloseClipboard()
        return True
    except Exception:
        return False


def paste_image():
    """Imagem da área de transferência (np RGBA), lista de arquivos, ou None."""
    if sys.platform == "win32":
        try:
            ctypes, u, k = _api()
            fmt = u.RegisterClipboardFormatW("PNG")
            if u.IsClipboardFormatAvailable(fmt) and u.OpenClipboard(None):
                try:
                    h = u.GetClipboardData(fmt)
                    if h:
                        n = k.GlobalSize(h)
                        p = k.GlobalLock(h)
                        data = ctypes.string_at(p, n)
                        k.GlobalUnlock(h)
                        im = Image.open(io.BytesIO(data))
                        return np.asarray(im.convert("RGBA")).copy()
                finally:
                    u.CloseClipboard()
        except Exception:
            pass
    try:
        from PIL import ImageGrab
        g = ImageGrab.grabclipboard()
    except Exception:
        return None
    if isinstance(g, Image.Image):
        return np.asarray(g.convert("RGBA")).copy()
    if isinstance(g, list):
        return [str(x) for x in g]
    return None
