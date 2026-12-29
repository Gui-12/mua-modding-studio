"""Tema visual do MUA Studio: cores, fontes, ícones e widgets próprios.

Só biblioteca padrão (tkinter + ctypes). app.py chama setup(root) uma vez, logo depois de criar a janela.
Não importa app.py nem extras.py, então qualquer módulo pode importar daqui."""
from __future__ import annotations

import ctypes
import json
import os
import sys
import zlib
import tkinter as tk
from tkinter import ttk, font as tkfont

# CustomTkinter vem embutido em vendor/pylibs (ninguém precisa de pip)
_VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "pylibs")
if os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)
import customtkinter as ctk  # noqa: E402
import desenho  # noqa: E402

desenho.install()   # fundos arredondados em imagem pronta (antes de qualquer widget)

# ------------------------------------------------------------------ cores (tema escuro / claro)
# A escolha fica em settings.json (chave "theme") e vale a partir da próxima abertura,
# porque as cores são lidas pelos outros módulos na importação (from theme import BG...).
_HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS = os.path.join(_HERE, "settings.json")
MODES = (("dark", "Escuro"), ("light", "Claro"))


def read_mode() -> str:
    env = os.environ.get("MUA_THEME")  # para testes: força o tema sem mexer no settings.json
    if env in dict(MODES):
        return env
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            m = json.load(f).get("theme", "dark")
        return m if m in dict(MODES) else "dark"
    except Exception:
        return "dark"


def read_settings() -> dict:
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


# pastas padrão dos seletores de arquivo (Ajustes): mods/avulsos, skins (.igb) e HUDs
FOLDER_KINDS = (("mods", "Mods e personagens avulsos"), ("skins", "Skins (.igb)"), ("huds", "HUDs"))


def default_dir(kind: str) -> str | None:
    """Pasta padrão escolhida em Ajustes (None se não houver ou se ela não existir mais)."""
    d = (read_settings().get("folders") or {}).get(kind) or ""
    return d if d and os.path.isdir(d) else None


def set_default_dir(kind: str, path: str | None):
    data = read_settings()
    folders = dict(data.get("folders") or {})
    if path:
        folders[kind] = os.path.normpath(path)
    else:
        folders.pop(kind, None)
    data["folders"] = folders
    try:
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
    except OSError:
        pass


def set_setting(key: str, value):
    """Grava uma chave no settings.json preservando o resto."""
    data = read_settings()
    data[key] = value
    try:
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
    except OSError:
        pass


def save_mode(mode: str):
    """Grava o tema preservando o resto do settings.json."""
    data = {}
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        pass
    data["theme"] = mode
    try:
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
    except OSError:
        pass


_DARK = dict(
    # perfil "Developer Tool / IDE" (redesenho fase 2)
    BG="#0b1220", PANEL="#182234", SURFACE="#223046", LINE="#2f3e55", HOVER="#2b3b54", CHROME="#080e19",
    CTRL_BORDER="#475569", FOCUS="#fefefe",
    FG="#f1f5f9", DIM="#a3b1c6", FAINT="#a3b1c6", STRONG="#ffffff",
    ACCENT="#3b82f6", ACCENT_HOVER="#60a5fa", ACCENT_PRESS="#2563eb", SEL="#1f4384", SEL_FG="#ffffff",
    PRIMARY="#2d6ce0", PRIMARY_HOVER="#2560cc", ON_PRIMARY="#fffffd",
    SCROLL="#3d4c63", SCROLL_HOVER="#4b5a70",
    SYN_BLOCK="#e0a45c", SYN_KEY="#7fb4f0", SYN_VAR="#d98ee0", SYN_NUM="#9bd88f", SYN_PATH="#e6d27a",
    SYN_COMMENT="#7a9a6a", SYN_PUNCT="#7c8799",
    ERR="#ef4444", ERR_SOFT="#f87171", ERR_BG="#3a1d26",
    WARN="#e0b040", WARN_SOFT="#f0c869", WARN_BG="#2c2a1f",
    OK="#34d399", OK_SOFT="#a7f3d0", OK_BG="#10302b",
    PINK="#f472b6", PURPLE="#c084fc", AMBER="#fbbf24",
    CURLINE="#121c30", FOUND_BG="#4a3f14", BLOCKSEL_BG="#3a3216", SHEET_FG="#fcd34d",
    INFO_FG="#a9c7ff", PURPLE_FG="#d8b4fe", RED_FG="#fca5a5", BANNER_WARN_FG="#f3dc9b", BANNER_INFO_FG="#bcd3ff",
    # status dos personagens (forma + cor): no jogo ● · fora ○ · outro jogo ■ · criado ◆
    ST_GAME="#22c55f", ST_OUT="#94a3b9", ST_OTHER="#f59e0b", ST_CREATED="#a78bfa", ST_NONCOMBAT="#3b9cf7",
)
_LIGHT = dict(
    BG="#ffffff", PANEL="#f4f6fa", SURFACE="#e9edf3", LINE="#d5dbe5", HOVER="#dde3ec", CHROME="#e8ecf2",
    CTRL_BORDER="#a7b0be", FOCUS="#1d4ed9",
    FG="#0f172a", DIM="#475569", FAINT="#475569", STRONG="#0b0d10",
    ACCENT="#2563eb", ACCENT_HOVER="#3b82f6", ACCENT_PRESS="#1d4ed8", SEL="#d6e4ff", SEL_FG="#0b0d10",
    PRIMARY="#2564e8", PRIMARY_HOVER="#1d4fd7", ON_PRIMARY="#fffffd",
    SCROLL="#c3cbd6", SCROLL_HOVER="#a3aebd",
    SYN_BLOCK="#b45309", SYN_KEY="#1d5fb8", SYN_VAR="#a21caf", SYN_NUM="#15803d", SYN_PATH="#8a6a00",
    SYN_COMMENT="#5f7f4f", SYN_PUNCT="#6b7280",
    ERR="#dc2626", ERR_SOFT="#b91c1d", ERR_BG="#fde4e4",
    WARN="#c58a12", WARN_SOFT="#8a5a00", WARN_BG="#fdf3dc",
    OK="#15a36a", OK_SOFT="#0f7a4f", OK_BG="#ddf5ea",
    PINK="#db2777", PURPLE="#9333ea", AMBER="#d97706",
    CURLINE="#f2f6fc", FOUND_BG="#ffe8a3", BLOCKSEL_BG="#fff3c4", SHEET_FG="#b4530a",
    INFO_FG="#1f4fae", PURPLE_FG="#7e22ce", RED_FG="#b91c1c", BANNER_WARN_FG="#6b4700", BANNER_INFO_FG="#1f4fad",
    ST_GAME="#16a34a", ST_OUT="#64748b", ST_OTHER="#b45410", ST_CREATED="#7c3aed", ST_NONCOMBAT="#1f6fd6",
)
MODE = read_mode()
_P = _LIGHT if MODE == "light" else _DARK
globals().update(_P)
WHITE = "#fffffe"   # texto sobre o azul de destaque (igual nos dois temas)
# ferramentas do Conversor desenhadas sobre a prévia 3D (iguais nos dois temas)
EIXOS = {"x": "#f87171", "y": "#4ade80", "z": "#60a5fa"}
FAIXA_VISTA, FAIXA_MOVER, FAIXA_GIRAR, FAIXA_TAMANHO = "#475569", "#1d4ed8", "#b45309", "#6d28d9"   # faixa do modo (texto branco)
SEL_SOMA, SEL_TIRA, SEL_PINCEL, SEL_CONTORNO = "#4ade80", "#fb7185", "#fbbf24", "#0b1220"
ctk.set_appearance_mode(MODE)

CHAR_COLORS = ("#ef4444", "#facc15", "#f59e0b", "#10b981", "#3b82f6", "#a855f7",
               "#ec4899", "#14b8a6", "#f97316", "#84cc16", "#6366f1", "#e11d48")

# ------------------------------------------------------------------ fontes (resolvidas em setup)
UI = ("Segoe UI", 10)
UI_B = ("Segoe UI", 10, "bold")
UI_S = ("Segoe UI", 9)
UI_SB = ("Segoe UI", 9, "bold")
UI_XS = ("Segoe UI", 8)
H1 = ("Segoe UI", 20, "bold")
H2 = ("Segoe UI", 10, "bold")
H3 = ("Segoe UI", 12, "bold")
CODE = ("Consolas", 11)
MONO = ("Consolas", 10)
MONO_S = ("Consolas", 9)
MONO_XS = ("Consolas", 8)
ICON = ("Segoe MDL2 Assets", 10)
ICON_S = ("Segoe MDL2 Assets", 8)
ICON_L = ("Segoe MDL2 Assets", 13)
HAS_ICONS = False

# Ícones Lucide (fonte em fontes/lucide.ttf, licença ISC): nome usado no Studio -> caractere da fonte
I = {
    "save": "\uE151", "bolt": "\uE1B4", "swap": "\uE24A", "palette": "\uE1DD", "card": "\uE61C", "help": "\uE082",
    "bulb": "\uE1C2", "search": "\uE155", "close": "\uE1B2", "right": "\uE073", "down": "\uE071", "warn": "\uE193",
    "error": "\uE088", "shield": "\uE1FF", "check": "\uE070", "star": "\uE17A", "up_arrow": "\uE04E",
    "down_arrow": "\uE046", "film": "\uE0D4", "people": "\uE1A4", "copy": "\uE0A2", "folder": "\uE0DC",
    "doc": "\uE0D0", "code": "\uE097", "settings": "\uE158", "robot": "\uE1BB", "package": "\uE12D", "list": "\uE10C",
    "more": "\uE0BA", "edit": "\uE1F9", "sliders": "\uE29A", "info": "\uE0FE", "tree": "\uE40D", "sun": "\uE17C",
    "moon": "\uE122", "play": "\uE140", "game": "\uE0E2", "picture": "\uE0F9", "add": "\uE141", "sync": "\uE149",
    "columns_2": "\uE09C", "external_link": "\uE0BD", "undo_2": "\uE2A1", "download": "\uE0B6", "upload": "\uE19E",
    "music": "\uE126", "video": "\uE1A5", "map": "\uE114", "map_pin": "\uE115", "message_circle": "\uE11A",
    "target": "\uE184", "layout_grid": "\uE105", "database": "\uE0B1", "ghost": "\uE20E", "trash_2": "\uE18E",
    "history": "\uE1F5", "monitor": "\uE121", "box": "\uE065", "audio_lines": "\uE55F", "wand_sparkles": "\uE35B",
    "house": "\uE0F8", "shirt": "\uE1CA", "lock": "\uE10F", "lock_open": "\uE110", "files": "\uE0D3",
    "crosshair": "\uE0B0", "folder_open": "\uE247", "rotate_ccw": "\uE14C", "user": "\uE19F", "user_plus": "\uE1A2",
    "scan": "\uE257", "camera": "\uE068", "grid_3x3": "\uE0EC", "pause": "\uE132", "git_compare": "\uE35D",
    "blend": "\uE5A1", "layers": "\uE104", "panel_left_close": "\uE21C", "app_window": "\uE42B",
}
GLYPH_FALLBACK = {"close": "✕", "right": "›", "down": "▾", "warn": "!", "error": "×", "check": "✓",
                  "up_arrow": "↑", "down_arrow": "↓", "search": "⌕", "sync": "⟳"}


FONTS_DIR = os.path.join(_HERE, "fontes")
LOGO = os.path.join(_HERE, "marca", "logo.png")
LOGO_ICO = os.path.join(_HERE, "marca", "logo.ico")


def _load_fonts():
    """Registra as fontes da pasta fontes/ só para este processo (nada é instalado no Windows)."""
    if sys.platform != "win32" or not os.path.isdir(FONTS_DIR):
        return
    for f in sorted(os.listdir(FONTS_DIR)):
        if f.lower().endswith(".ttf"):
            try:
                ctypes.windll.gdi32.AddFontResourceExW(os.path.join(FONTS_DIR, f), 0x10, 0)  # 0x10 = FR_PRIVATE
            except Exception:  # noqa: BLE001  sem a fonte o Studio usa as do sistema
                pass


_logo_cache: dict = {}
_logo_root = None


def _own_images():
    """As imagens pertencem à janela raiz: se ela foi trocada por outra, as guardadas não valem mais."""
    global _logo_root
    root = getattr(tk, "_default_root", None)
    if root is not _logo_root:
        _logo_cache.clear()
        _logo_root = root


def logo(size: int = 24, color: str | None = None):
    """Logo do Studio na cor pedida (padrão: a cor forte do tema), ou None sem Pillow/arquivo."""
    _own_images()
    color = color or STRONG
    key = (px(size), color)
    if key not in _logo_cache:
        try:
            from PIL import Image, ImageTk
            a = Image.open(LOGO).convert("RGBA").getchannel("A").resize((key[0], key[0]), Image.LANCZOS)
            im = Image.new("RGBA", a.size, color)
            im.putalpha(a)
            _logo_cache[key] = ImageTk.PhotoImage(im)
            _logo_cache[key]._mua_alpha = a
        except Exception:  # noqa: BLE001
            return None
    return _logo_cache[key]


def icon_image(name: str, size: int = 16, color: str = "FG"):
    """Ícone Lucide como CTkImage (claro/escuro), para os botões; None se faltar Pillow ou a fonte."""
    _own_images()
    key = ("ctk", name, size, color)
    if key not in _logo_cache:
        try:
            from PIL import Image, ImageDraw, ImageFont
            ch, big = I[name], size * 4
            font = ImageFont.truetype(os.path.join(FONTS_DIR, "lucide.ttf"), big)
            both = []
            for pal in (_LIGHT, _DARK):
                im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
                ImageDraw.Draw(im).text((big / 2, big / 2), ch, font=font, fill=pal.get(color, color), anchor="mm")
                both.append(im)
            _logo_cache[key] = ctk.CTkImage(both[0], both[1], size=(size, size))
        except Exception:  # noqa: BLE001
            return None
    return _logo_cache[key]


def icon_photo(name: str, size: int = 16, color: str | None = None):
    """Ícone Lucide como PhotoImage (para abas e listas ttk), com uma folga à direita."""
    _own_images()
    color = color or DIM
    key = ("tk", name, px(size), color)
    if key not in _logo_cache:
        try:
            from PIL import Image, ImageDraw, ImageFont, ImageTk
            n = px(size)
            im = Image.new("RGBA", (n * 4 + px(6) * 4, n * 4), color + "00")
            ImageDraw.Draw(im).text((n * 2, n * 2), I[name], font=ImageFont.truetype(os.path.join(FONTS_DIR, "lucide.ttf"), n * 4),
                                    fill=color, anchor="mm")
            _logo_cache[key] = ImageTk.PhotoImage(im.resize((n + px(6), n), Image.LANCZOS))
        except Exception:  # noqa: BLE001
            return dot(color, 14, 7)
    return _logo_cache[key]


# ícone do botão pelo verbo do texto (os textos não mudam; botão já com símbolo no texto fica como está)
_BTN_ICONS = (("salvar", "save"), ("gravar", "save"), ("aplicar", "check"), ("desfazer", "undo_2"), ("exportar", "upload"),
              ("importar", "download"), ("trazer", "download"), ("excluir", "trash_2"), ("remover", "trash_2"),
              ("apagar", "trash_2"), ("tocar", "play"), ("ouvir", "play"), ("assistir", "play"), ("testar", "crosshair"),
              ("executar", "play"), ("copiar", "copy"), ("duplicar", "copy"), ("trocar", "swap"), ("substituir", "swap"),
              ("editar", "edit"), ("renomear", "edit"), ("restaurar", "history"), ("voltar", "rotate_ccw"),
              ("recarregar", "sync"), ("reler", "sync"), ("atualizar", "sync"), ("verificar", "shield"),
              ("adicionar", "add"), ("novo", "add"), ("nova", "add"), ("criar", "add"), ("instalar", "download"),
              ("abrir a pasta", "folder_open"), ("mostrar na pasta", "folder_open"), ("buscar", "search"),
              ("procurar", "search"), ("save", "save"), ("apply", "check"), ("undo", "undo_2"), ("export", "upload"),
              ("import", "download"), ("delete", "trash_2"), ("remove", "trash_2"), ("play", "play"), ("copy", "copy"),
              ("edit", "edit"), ("restore", "history"), ("add", "add"), ("new", "add"))


def button_icon(text: str) -> str | None:
    t = (text or "").strip().lower()
    return next((ic for k, ic in _BTN_ICONS if t.startswith(k) and not t[len(k):len(k) + 1].isalpha()), None)


def glyph(name: str) -> str:
    return I.get(name, "") if HAS_ICONS else GLYPH_FALLBACK.get(name, "•")


def mix(c1: str, c2: str, t: float) -> str:
    """Mistura duas cores #rrggbb (t=0 -> c1, t=1 -> c2)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    r = "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))
    _DERIVED.setdefault(r, (c1.lower(), c2.lower(), t))  # para refazer a mistura no outro tema
    return r


# ------------------------------------------------------------------ conversão entre temas
_DERIVED: dict = {}
_CONV: dict = {}


def _conv(src: dict, dst: dict):
    """Função que leva uma cor do tema src para a cor equivalente do tema dst (None se não for do tema)."""
    key = (id(src), id(dst))
    if key in _CONV:
        return _CONV[key]
    base: dict = {}
    for k, v in src.items():
        base.setdefault(v.lower(), dst[k])

    def conv(c, depth=0):
        if not isinstance(c, str) or len(c) != 7 or not c.startswith("#"):
            return None
        c = c.lower()
        if c in base:
            return base[c]
        d = _DERIVED.get(c)
        if d and depth < 5:
            a = conv(d[0], depth + 1) or d[0]
            b = conv(d[1], depth + 1) or d[1]
            if (a, b) != (d[0], d[1]):
                return mix(a, b, d[2])
        return None
    _CONV[key] = conv
    return conv


def C(name: str) -> tuple:
    """Token do tema -> (claro, escuro) para widgets do CustomTkinter."""
    return (_LIGHT[name], _DARK[name])


def T(v):
    """Cor já resolvida no tema atual -> (claro, escuro); o CustomTkinter troca sozinho ao mudar o tema."""
    if not isinstance(v, str) or v == "transparent":
        return v
    light = v if _P is _LIGHT else (_conv(_P, _LIGHT)(v) or v)
    dark = v if _P is _DARK else (_conv(_P, _DARK)(v) or v)
    return (light, dark)


SCALE = 1.0  # fator de DPI (1.25 numa tela a 125%); resolvido em setup()


def px(n: float) -> int:
    """Pixels de desenho (Treeview, Canvas, imagens) na escala da tela."""
    return int(round(n * SCALE))


def cfont(f: tuple) -> tuple:
    """Fonte do tk (pontos) -> fonte do CustomTkinter (que conta em pixels e aplica a escala sozinho)."""
    return (f[0], round(f[1] * 4 / 3)) + tuple(f[2:])


def char_color(name: str) -> str:
    return CHAR_COLORS[zlib.crc32(name.lower().encode()) % len(CHAR_COLORS)]


# ------------------------------------------------------------------ janela escura (Windows 10/11)
def app_icon(root):
    """Logo do Studio na janela e na barra de tarefas (vale também para as janelas abertas depois)."""
    if sys.platform != "win32" or not os.path.exists(LOGO_ICO):
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MUA.Studio")
        root._iconbitmap_method_called = True   # o CustomTkinter não troca pelo ícone dele depois
        root.tk.call("wm", "iconbitmap", root._w, "-default", LOGO_ICO)
    except Exception:  # noqa: BLE001
        pass


def dark_titlebar(win: tk.Misc):
    if sys.platform != "win32" or getattr(win, "_mua_dark", False) or getattr(win, "_docked", False):   # aba não tem barra
        return
    try:
        win.update_idletasks()
        hwnd = int(win.wm_frame(), 16)
        dwm = ctypes.windll.dwmapi
        on = ctypes.c_int(1 if MODE == "dark" else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (nova e antiga)
            if dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(on), ctypes.sizeof(on)) == 0:
                break

        def colorref(c):
            return ctypes.c_int(int(c[5:7], 16) << 16 | int(c[3:5], 16) << 8 | int(c[1:3], 16))

        for attr, c in ((35, CHROME), (34, LINE), (36, FG)):  # legenda, borda, texto (Windows 11)
            v = colorref(c)
            dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
        win._mua_dark = True
    except Exception:
        pass


# ------------------------------------------------------------------ imagens geradas (sem arquivos)
_imgs: dict = {}


def _paint_dot(img, color, size, d):
    c = (size - 1) / 2
    r = d / 2
    for y in range(size):
        for x in range(size):
            if ((x - c) ** 2 + (y - c) ** 2) ** 0.5 <= r - 0.3:
                img.put(color, (x, y))


def _paint_sq(img, color, size, d):
    o = (size - d) // 2
    for y in range(d):
        for x in range(d):
            if (x in (0, d - 1)) and (y in (0, d - 1)):
                continue
            img.put(color, (o + x, o + y))


def _paint_ring(img, color, size, d):
    c = (size - 1) / 2
    r = d / 2
    w = max(1.4, d / 4.5)
    for y in range(size):
        for x in range(size):
            dist = ((x - c) ** 2 + (y - c) ** 2) ** 0.5
            if r - w - 0.3 <= dist <= r - 0.3:
                img.put(color, (x, y))


def _paint_diamond(img, color, size, d):
    c = (size - 1) / 2
    r = d / 2 + 0.6
    for y in range(size):
        for x in range(size):
            if abs(x - c) + abs(y - c) <= r:
                img.put(color, (x, y))


def _paint_bar(img, color, size, d):
    c = size // 2
    o = (size - d) // 2
    h = max(2, size // 7)
    for y in range(c - h // 2, c - h // 2 + h):
        for x in range(o, o + d):
            img.put(color, (x, y))


_PAINTERS = {"dot": _paint_dot, "sq": _paint_sq, "ring": _paint_ring, "diamond": _paint_diamond, "bar": _paint_bar}


def mark(color: str, size: int = 14, d: int = 8) -> tk.PhotoImage:
    """Marcador dos itens que não são personagens (arquivos, grupos, pastas): barrinha, para não parecer status."""
    return _shape("bar", color, size, d)

# status do personagem: forma + cor (nunca só cor)
STATUS_SHAPES = {"game": ("dot", "ST_GAME"), "out": ("ring", "ST_OUT"), "other": ("sq", "ST_OTHER"),
                 "created": ("diamond", "ST_CREATED"), "noncombat": ("dot", "ST_NONCOMBAT")}


def status_img(kind: str, size: int = 14, d: int = 9) -> tk.PhotoImage:
    shape, token = STATUS_SHAPES.get(kind, STATUS_SHAPES["game"])
    if shape == "sq":
        d = max(4, d - 1)
    return _shape(shape, globals()[token], size, d)


def _shape(kind: str, color: str, size: int, d: int) -> tk.PhotoImage:
    key = (kind, color.lower(), size, d)
    if key not in _imgs:
        s, dd = px(size), max(2, px(d))
        img = tk.PhotoImage(width=s, height=s)
        _PAINTERS[kind](img, color, s, dd)
        _imgs[key] = img
    return _imgs[key]


def portrait_img(kind: str, rgba=None, w: int = 34, h: int = 26) -> tk.PhotoImage:
    """Símbolo de status + retrato (numpy RGBA do cartão do HUD) numa imagem só, para as linhas da lista de personagens.
    Sem retrato fica um quadro neutro do mesmo tamanho, para os nomes não pularem quando ele chega."""
    st = status_img(kind)
    sw = st.width()
    img = tk.PhotoImage(width=sw + px(w) + px(6), height=px(h))
    if rgba is None:
        img.put(SURFACE, to=(sw + px(2), 0, sw + px(2) + px(w), px(h)))
    else:
        from PIL import Image, ImageTk
        pic = ImageTk.PhotoImage(Image.fromarray(rgba).convert("RGB").resize((px(w), px(h)), Image.LANCZOS))
        img.tk.call(img, "copy", str(pic), "-to", sw + px(2), 0)
    img.tk.call(img, "copy", str(st), "-to", 0, max(0, (px(h) - st.height()) // 2))
    return img


def dot(color: str, size: int = 14, d: int = 8) -> tk.PhotoImage:
    """Bolinha colorida centrada numa imagem size x size (ícone de personagem/aba)."""
    return _shape("dot", color, size, d)


def square(color: str, size: int = 14, d: int = 6) -> tk.PhotoImage:
    """Quadradinho arredondado (ícone dos itens filhos na árvore)."""
    return _shape("sq", color, size, d)


def blank(size: int = 14) -> tk.PhotoImage:
    key = ("blank", size)
    if key not in _imgs:
        _imgs[key] = tk.PhotoImage(width=px(size), height=px(size))
    return _imgs[key]


def _repaint_images(conv):
    """Repinta as bolinhas/quadradinhos no lugar: todos os widgets que usam a imagem mudam juntos."""
    new = {}
    for key, img in _imgs.items():
        if key[0] in _PAINTERS:
            kind, color, size, d = key
            nc = (conv(color) or color).lower()
            if nc != color:
                img.blank()
                _PAINTERS[kind](img, nc, img.width(), max(2, px(d)))
            key = (kind, nc, size, d)
        new.setdefault(key, img)
    _imgs.clear()
    _imgs.update(new)
    for key, img in list(_logo_cache.items()):   # o logo no cabeçalho e no Início: branco sumia no tema claro
        a = getattr(img, "_mua_alpha", None)
        nc = conv(key[1]) if a is not None else None
        if nc and nc != key[1]:
            from PIL import Image
            im = Image.new("RGBA", a.size, nc)
            im.putalpha(a)
            img.paste(im)
            _logo_cache.pop(key)
            _logo_cache[(key[0], nc)] = img


def _fill(img, color, w, h, x0=0, y0=0):
    img.put(color, to=(x0, y0, w, h))


# ------------------------------------------------------------------ estilo ttk
def setup(root: tk.Tk):
    global UI, UI_B, UI_S, UI_SB, UI_XS, H1, H2, H3, CODE, MONO, MONO_S, MONO_XS, ICON, ICON_S, ICON_L, HAS_ICONS, SCALE
    # o CustomTkinter deixa o processo nítido (DPI) e escala os widgets dele; o tk comum precisa da mesma escala
    try:
        SCALE = float(ctk.ScalingTracker.get_window_scaling(root))
    except Exception:
        SCALE = max(1.0, root.winfo_fpixels("1i") / 96)
    root.tk.call("tk", "scaling", SCALE * 96 / 72)
    # cabeçalhos de coluna alinhados à esquerda, como o conteúdo das células (o padrão do Tk é centralizar)
    if not getattr(ttk.Treeview, "_th_heading", False):
        _orig_heading = ttk.Treeview.heading

        def _heading(self, column, option=None, **kw):
            if option is None and "text" in kw and "anchor" not in kw:
                kw["anchor"] = "w"
            return _orig_heading(self, column, option, **kw)
        ttk.Treeview.heading = _heading
        ttk.Treeview._th_heading = True
    _load_fonts()
    fams = set(tkfont.families(root))

    def pick(*cands):
        return next((c for c in cands if c in fams), cands[-1])

    sans = pick("InterStudio", "Segoe UI Variable Text", "Segoe UI", "Arial")
    head = pick("InterStudio", "Segoe UI Variable Display", sans)
    mono = pick("JetBrains Mono", "Cascadia Mono", "Consolas", "Courier New")
    icons = pick("lucide", "")
    HAS_ICONS = bool(icons)
    UI, UI_B, UI_S, UI_SB, UI_XS = (sans, 10), (sans, 10, "bold"), (sans, 9), (sans, 9, "bold"), (sans, 9)
    H1, H2, H3 = (head, 20, "bold"), (sans, 9, "bold"), (head, 12, "bold")
    CODE, MONO, MONO_S, MONO_XS = (mono, 10), (mono, 10), (mono, 9), (mono, 9)
    ICON, ICON_S, ICON_L = (icons or sans, 11), (icons or sans, 9), (icons or sans, 15)
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
        try:
            tkfont.nametofont(name).configure(family=sans, size=10)
        except tk.TclError:
            pass

    _style(root)
    dark_titlebar(root)
    app_icon(root)
    root.bind_class("Toplevel", "<Map>", lambda e: dark_titlebar(e.widget) if isinstance(e.widget, tk.Toplevel) else None, add="+")
    return ttk.Style(root)


def _style(root):
    """Estilos ttk e opções padrão dos widgets tk. Roda de novo a cada troca de tema."""
    if isinstance(root, ctk.CTk):
        root.configure(fg_color=T(PANEL))
    else:
        root.configure(bg=PANEL)
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=PANEL, foreground=FG, fieldbackground=BG, bordercolor=LINE, lightcolor=PANEL,
                 darkcolor=PANEL, troughcolor=BG, font=UI, focuscolor=LINE, selectbackground=SEL,
                 selectforeground=SEL_FG, insertcolor=FG, insertwidth=1)
    st.map(".", foreground=[("disabled", FAINT)])
    for s, bg in (("TFrame", PANEL), ("Bg.TFrame", BG), ("Surface.TFrame", SURFACE)):
        st.configure(s, background=bg)
    st.configure("TLabel", background=PANEL, foreground=FG)
    st.configure("Dim.TLabel", foreground=DIM)
    st.configure("Bg.TLabel", background=BG)
    st.configure("Head.TLabel", font=UI_B)
    st.configure("Banner.TLabel", background=WARN_BG, foreground=WARN_SOFT, padding=6)

    # árvores e listas
    st.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG, borderwidth=0,
                 rowheight=px(25), font=UI, bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL, indent=px(16))
    st.map("Treeview", background=[("selected", SEL)], foreground=[("selected", SEL_FG)])
    st.configure("Treeview.Heading", background=PANEL, foreground=DIM, relief="flat", font=UI_S,
                 bordercolor=LINE, lightcolor=PANEL, darkcolor=PANEL, padding=(6, 3))
    st.map("Treeview.Heading", background=[("active", SURFACE)])
    st.configure("Bg.Treeview", background=BG, fieldbackground=BG)
    st.layout("Treeview", [("Treeview.field", {"sticky": "nswe", "border": "0", "children": [
        ("Treeview.padding", {"sticky": "nswe", "children": [("Treeview.treearea", {"sticky": "nswe"})]})]})])

    # abas laterais (pílulas)
    st.configure("TNotebook", background=PANEL, borderwidth=0, tabmargins=(6, 6, 6, 4), bordercolor=PANEL,
                 lightcolor=PANEL, darkcolor=PANEL)
    st.configure("TNotebook.Tab", background=PANEL, foreground=DIM, padding=(6, 4), borderwidth=0, font=UI_S,
                 bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL)
    st.map("TNotebook.Tab", background=[("selected", SURFACE), ("active", mix(PANEL, SURFACE, .5))],
           foreground=[("selected", STRONG), ("active", FG)], bordercolor=[("selected", SURFACE)],
           lightcolor=[("selected", SURFACE)], expand=[("selected", (0, 0, 0, 0))])
    st.layout("Areas.TNotebook", [("Notebook.client", {"sticky": "nswe"})])
    st.configure("Areas.TNotebook", background=PANEL, borderwidth=0, tabmargins=0)
    st.layout("Areas.TNotebook.Tab", [])
    st.layout("TNotebook.Tab", [("Notebook.tab", {"sticky": "nswe", "children": [
        ("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [
            ("Notebook.label", {"side": "top", "sticky": ""})]})]})])

    # abas do editor: linha azul em cima da aba ativa e um X para fechar
    # imagens com nome usadas pelos elementos ttk: na troca de tema são repintadas no lugar
    # (recriar com o mesmo nome deixaria as abas sem imagem)
    objs = root.__dict__.setdefault("_tab_img_objs", {})

    def named(name, w, h):
        img = objs.get(name)
        if img is None:
            img = objs[name] = tk.PhotoImage(name=name, width=w, height=h, master=root)
        else:
            img.blank()
        return img

    # do tamanho de uma aba grande: o ttk repete a imagem para cobrir a aba, e uma de 12 px virava centenas de
    # cópias a cada redesenho (300 ms na Ficha). Os elementos pedem width/height pequenos, então a aba não cresce.
    tw, tt = px(420), px(64)

    def tab_img(name, fill, top=None):
        img = named(name, tw, tt)
        _fill(img, fill, tw, tt)
        if top:
            _fill(img, top, tw, max(2, px(2)))
        return img

    def x_img(name, color):
        s16 = px(16)
        img = named(name, s16, s16)
        for i in range(px(5), px(11)):
            for t in range(max(1, px(1.2))):
                img.put(color, (i + t, i))
                img.put(color, (s16 - 1 - i + t, i))
        return img

    root._tab_imgs = (tab_img("etab_n", CHROME), tab_img("etab_h", mix(CHROME, SURFACE, .6)),
                      tab_img("etab_s", SURFACE, ACCENT), x_img("tab_x", FAINT), x_img("tab_x_hot", ERR))
    for args, kw in ((("Editor.tab", "image", "etab_n", ("selected", "etab_s"), ("active", "etab_h")),
                      dict(border=(3, 3, 3, 2), sticky="nswe", width=px(12), height=px(12))),
                     (("tabclose", "image", "tab_x", ("active", "tab_x_hot")), dict(border=4, sticky=""))):
        try:
            st.element_create(*args, **kw)
        except tk.TclError:
            pass  # já existe (troca de tema): as imagens têm o mesmo nome e já foram refeitas
    st.layout("Closable.TNotebook", st.layout("TNotebook"))
    st.configure("Closable.TNotebook", background=CHROME, tabmargins=(px(4), px(4), px(4), 0), bordercolor=CHROME,
                 lightcolor=BG, darkcolor=BG)
    st.layout("Closable.TNotebook.Tab", [("Editor.tab", {"sticky": "nswe", "children": [
        ("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [
            ("Notebook.label", {"side": "left", "sticky": ""}),
            ("Notebook.tabclose", {"side": "left", "sticky": ""})]})]})])
    st.configure("Closable.TNotebook.Tab", padding=(px(10), px(7), px(4), px(6)), foreground=DIM, font=UI_S, background=CHROME)

    # abas da ficha: texto simples, aba ativa com traço azul embaixo (2 px)
    def tab_img_bottom(name, fill, bottom=None):
        img = named(name, tw, tt)
        _fill(img, fill, tw, tt)
        if bottom:
            _fill(img, bottom, tw, tt, 0, tt - max(2, px(2)))
        return img

    root._sheet_imgs = (tab_img_bottom("stab_n", BG), tab_img_bottom("stab_h", mix(BG, HOVER, .7)),
                        tab_img_bottom("stab_s", BG, ACCENT))
    try:
        st.element_create("Sheet.tab", "image", "stab_n", ("selected", "stab_s"), ("active", "stab_h"),
                          border=(3, 2, 3, 3), sticky="nswe", width=px(12), height=px(12))
    except tk.TclError:
        pass
    st.layout("Sheet.TNotebook", st.layout("TNotebook"))
    st.configure("Sheet.TNotebook", background=BG, borderwidth=0, tabmargins=(px(12), 0, px(12), 0), bordercolor=LINE,
                 lightcolor=BG, darkcolor=BG)
    st.layout("Sheet.TNotebook.Tab", [("Sheet.tab", {"sticky": "nswe", "children": [
        ("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [
            ("Notebook.label", {"side": "top", "sticky": ""})]})]})])
    st.configure("Sheet.TNotebook.Tab", padding=(px(8), px(8)), foreground=DIM, font=UI, background=BG)
    st.map("Sheet.TNotebook.Tab", foreground=[("selected", STRONG), ("active", FG)], expand=[("selected", (0, 0, 0, 0))],
           background=[("selected", BG)])
    st.configure("Chars.Treeview", rowheight=px(31))   # lista de personagens com retrato
    # lista de poderes: linhas de 40 px
    st.configure("Powers.Treeview", background=PANEL, fieldbackground=PANEL, rowheight=px(40), font=UI)
    st.map("Powers.Treeview", background=[("selected", SEL)], foreground=[("selected", SEL_FG)])
    for s in ("Closable.TNotebook.Tab", "Sheet.TNotebook.Tab", "TNotebook.Tab"):   # a aba ativa não "desce" em relação às outras
        st.map(s, padding=[("selected", st.lookup(s, "padding"))])
    st.map("Closable.TNotebook.Tab", foreground=[("selected", STRONG), ("active", FG)],
           expand=[("selected", (0, 0, 0, 0))], background=[("selected", BG)])

    # botões
    st.configure("TButton", background=SURFACE, foreground=FG, padding=(10, 5), borderwidth=1, relief="flat",
                 bordercolor=LINE, lightcolor=SURFACE, darkcolor=SURFACE, focuscolor=SURFACE, font=UI)
    st.map("TButton", background=[("disabled", PANEL), ("pressed", HOVER), ("active", LINE)],
           lightcolor=[("pressed", HOVER), ("active", LINE)], darkcolor=[("pressed", HOVER), ("active", LINE)],
           foreground=[("disabled", FAINT)], focuscolor=[("active", LINE)])
    st.configure("Accent.TButton", background=ACCENT, foreground=WHITE, bordercolor=ACCENT, lightcolor=ACCENT,
                 darkcolor=ACCENT, focuscolor=ACCENT, font=UI_B)
    st.map("Accent.TButton", background=[("disabled", SURFACE), ("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)],
           lightcolor=[("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)],
           darkcolor=[("pressed", ACCENT_PRESS), ("active", ACCENT_HOVER)],
           bordercolor=[("disabled", LINE)], focuscolor=[("active", ACCENT_HOVER)])
    st.configure("TMenubutton", background=SURFACE, foreground=FG, padding=(10, 5), bordercolor=LINE,
                 lightcolor=SURFACE, darkcolor=SURFACE, arrowcolor=DIM, relief="flat")
    st.map("TMenubutton", background=[("active", LINE)], lightcolor=[("active", LINE)], darkcolor=[("active", LINE)])

    # campos
    field = dict(fieldbackground=BG, foreground=FG, bordercolor=CTRL_BORDER, lightcolor=BG, darkcolor=BG,
                 insertcolor=FG, padding=(6, 4))
    st.configure("TEntry", **field)
    st.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", BG)],
           fieldbackground=[("disabled", PANEL)], foreground=[("disabled", DIM)])
    st.configure("TCombobox", **field, background=SURFACE, arrowcolor=DIM, arrowsize=px(12))
    st.map("TCombobox", fieldbackground=[("readonly", BG), ("disabled", PANEL)], foreground=[("readonly", FG), ("disabled", DIM)],
           selectbackground=[("readonly", BG)], selectforeground=[("readonly", FG)], bordercolor=[("focus", ACCENT)],
           background=[("active", LINE)], arrowcolor=[("active", FG)])
    st.configure("TSpinbox", **field, background=SURFACE, arrowcolor=DIM)
    st.map("TSpinbox", bordercolor=[("focus", ACCENT)])
    check = dict(background=PANEL, foreground=FG, indicatorbackground=BG, indicatorforeground=WHITE,
                 upperbordercolor=LINE, lowerbordercolor=LINE, focuscolor=PANEL, indicatormargin=(0, 0, 6, 0))
    for s in ("TCheckbutton", "TRadiobutton"):
        st.configure(s, **check)
        st.map(s, background=[("active", PANEL)], indicatorbackground=[("selected", ACCENT), ("disabled", PANEL)],
               upperbordercolor=[("selected", ACCENT)], lowerbordercolor=[("selected", ACCENT)],
               foreground=[("disabled", FAINT)])
    st.configure("TLabelframe", background=PANEL, bordercolor=LINE, lightcolor=PANEL, darkcolor=PANEL)
    st.configure("TLabelframe.Label", background=PANEL, foreground=DIM, font=UI_SB)
    st.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=BG, bordercolor=LINE,
                 lightcolor=ACCENT, darkcolor=ACCENT)

    # barras de rolagem finas, sem setas
    st.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    st.layout("Horizontal.TScrollbar", [("Horizontal.Scrollbar.trough", {"sticky": "ew", "children": [
        ("Horizontal.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    st.configure("TScrollbar", troughcolor=BG, background=SCROLL, bordercolor=BG, lightcolor=SCROLL,
                 darkcolor=SCROLL, arrowsize=px(9), gripcount=0, relief="flat")
    st.map("TScrollbar", background=[("pressed", SCROLL_HOVER), ("active", SCROLL_HOVER)],
           lightcolor=[("pressed", SCROLL_HOVER), ("active", SCROLL_HOVER)],
           darkcolor=[("pressed", SCROLL_HOVER), ("active", SCROLL_HOVER)])
    st.configure("TPanedwindow", background=LINE)
    st.configure("Sash", sashthickness=3, gripcount=0, background=LINE, lightcolor=LINE, bordercolor=LINE)
    st.configure("TSeparator", background=LINE)

    for k, v in (("*TCombobox*Listbox.background", BG), ("*TCombobox*Listbox.foreground", FG),
                 ("*TCombobox*Listbox.selectBackground", SEL), ("*TCombobox*Listbox.selectForeground", SEL_FG),
                 ("*TCombobox*Listbox.font", UI), ("*Menu.background", SURFACE), ("*Menu.foreground", FG),
                 ("*Menu.activeBackground", SEL), ("*Menu.activeForeground", SEL_FG), ("*Menu.borderWidth", 0),
                 ("*Menu.activeBorderWidth", 0), ("*Menu.relief", "flat"), ("*Menu.font", UI),
                 ("*Menu.disabledForeground", FAINT), ("*Menu.selectColor", ACCENT),
                 ("*Listbox.background", BG), ("*Listbox.foreground", FG), ("*Listbox.selectBackground", SEL),
                 ("*Listbox.selectForeground", SEL_FG), ("*Listbox.highlightThickness", 0), ("*Listbox.font", UI),
                 ("*Toplevel.background", PANEL)):
        root.option_add(k, v)
    return st


# ------------------------------------------------------------------ troca de tema sem reiniciar
_RECOLOR_OPTS = ("background", "foreground", "activebackground", "activeforeground", "highlightbackground",
                 "highlightcolor", "insertbackground", "selectbackground", "selectforeground",
                 "inactiveselectbackground", "troughcolor", "disabledforeground", "readonlybackground",
                 "selectcolor", "disabledbackground")
_TAG_OPTS = ("foreground", "background", "underlinefg", "selectbackground", "selectforeground")


def _recolor_widget(w, conv):
    for o in _RECOLOR_OPTS:
        try:
            n = conv(str(w.cget(o)))
            if n:
                w.configure(**{o: n})
        except (tk.TclError, ValueError):
            pass
    try:
        if isinstance(w, tk.Text):
            for tag in w.tag_names():
                for o in _TAG_OPTS:
                    n = conv(str(w.tag_cget(tag, o)))
                    if n:
                        w.tag_configure(tag, **{o: n})
        elif isinstance(w, ttk.Treeview):
            for tag in w.tk.splitlist(w.tk.call(w, "tag", "names")):
                for o in ("foreground", "background"):
                    n = conv(str(w.tag_configure(tag, o) or ""))
                    if n:
                        w.tag_configure(tag, **{o: n})
        elif isinstance(w, tk.Canvas):
            for item in w.find_all():
                for o in ("fill", "outline"):
                    try:
                        n = conv(str(w.itemcget(item, o)))
                    except tk.TclError:
                        continue
                    if n:
                        w.itemconfigure(item, **{o: n})
        elif isinstance(w, tk.Menu):
            for i in range((w.index("end") or -1) + 1):
                for o in ("background", "foreground", "activebackground", "activeforeground"):
                    try:
                        n = conv(str(w.entrycget(i, o)))
                    except tk.TclError:
                        continue
                    if n:
                        w.entryconfigure(i, **{o: n})
    except tk.TclError:
        pass


def _recolor_tree(root, conv):
    stack = [root]
    while stack:
        w = stack.pop()
        try:
            kids = w.winfo_children()
        except tk.TclError:
            continue
        if isinstance(w, ctk.CTkBaseClass):
            # widget do CustomTkinter: ele mesmo troca as cores; só descemos nos filhos que não são peças internas dele
            inner = {id(v) for k, v in vars(w).items() if k.startswith("_") and isinstance(v, tk.Misc)}
            kids = [c for c in kids if id(c) not in inner]
        elif not isinstance(w, (ctk.CTk, ctk.CTkToplevel)):
            _recolor_widget(w, conv)
        stack.extend(kids)


def switch_mode(root, mode: str) -> bool:
    """Troca claro/escuro com o app aberto: tokens, estilos ttk, imagens, widgets tk e CustomTkinter."""
    global MODE, _P
    if mode not in dict(MODES) or mode == MODE:
        return False
    old, new = _P, (_LIGHT if mode == "light" else _DARK)
    conv = _conv(old, new)
    MODE, _P = mode, new
    globals().update(new)
    # módulos do MUA Studio que fizeram "from theme import BG, ..." recebem os valores novos
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None) or ""
        if not f or mod is sys.modules.get(__name__) or os.path.dirname(os.path.abspath(f)) != _HERE:
            continue
        d = mod.__dict__
        for k, v in old.items():
            if isinstance(d.get(k), str) and d[k].lower() == v.lower():
                d[k] = new[k]
    _remap_defaults(conv)
    Banner.KINDS = Banner._kinds()
    _style(root)
    _repaint_images(conv)
    _recolor_tree(root, conv)
    ctk.set_appearance_mode(mode)
    for w in [root] + [t for t in _all_toplevels(root)]:
        w._mua_dark = False
        dark_titlebar(w)
    return True


def _remap_defaults(conv):
    """Parâmetros com cor padrão (bg=PANEL...) foram avaliados na abertura: leva-os para o tema novo,
    senão um widget criado depois da troca nasceria com a cor do tema antigo."""
    def fix(f):
        f = getattr(f, "__func__", f)
        d = getattr(f, "__defaults__", None)
        if d:
            f.__defaults__ = tuple((conv(x) or x) if isinstance(x, str) else x for x in d)
        kd = getattr(f, "__kwdefaults__", None)
        if kd:
            f.__kwdefaults__ = {k: ((conv(v) or v) if isinstance(v, str) else v) for k, v in kd.items()}

    for mod in list(sys.modules.values()):
        fpath = getattr(mod, "__file__", None) or ""
        if not fpath or os.path.dirname(os.path.abspath(fpath)) != _HERE:
            continue
        for obj in list(vars(mod).values()):
            if getattr(obj, "__module__", None) != mod.__name__:
                continue
            if isinstance(obj, type):
                for v in vars(obj).values():
                    if callable(v) or isinstance(v, (staticmethod, classmethod)):
                        fix(v)
            elif callable(obj):
                fix(obj)


def _all_toplevels(root):
    out, stack = [], list(root.winfo_children())
    while stack:
        w = stack.pop()
        if isinstance(w, tk.Toplevel):
            out.append(w)
        try:
            stack.extend(w.winfo_children())
        except tk.TclError:
            pass
    return out


# ------------------------------------------------------------------ widgets
def _inside(widget, e=None) -> bool:
    try:
        w = widget.winfo_containing(*widget.winfo_pointerxy())
    except (tk.TclError, KeyError):
        return False
    return w is not None and str(w).startswith(str(widget))


def keyboard(widget, invoke, ring_on, ring_off):
    """Controle do CustomTkinter acessível pelo teclado: Tab foca (contorno visível), Enter/Espaço aciona."""
    cv = getattr(widget, "_canvas", widget)
    try:
        cv.configure(takefocus=1)
    except tk.TclError:
        return
    cv.bind("<FocusIn>", lambda e: ring_on(), add="+")
    cv.bind("<FocusOut>", lambda e: ring_off(), add="+")
    cv.bind("<Return>", lambda e: (invoke(), "break")[1], add="+")
    cv.bind("<space>", lambda e: (invoke(), "break")[1], add="+")


class ToolButton(ctk.CTkFrame):
    """Botão arredondado: ícone + texto + atalho, com hover. kind: accent | normal | ghost."""

    def __init__(self, parent, text="", icon=None, command=None, kbd=None, kind="normal", icon_color=None,
                 bg=PANEL, font=None, padx=9, pady=4):
        base = T(bg)
        if kind == "danger":
            self._n, self._h, self._p, border, fg = base, C("ERR_BG"), C("ERR_BG"), C("ERR"), C("ERR_SOFT")
        elif kind == "primary":
            self._n, self._h, self._p, border, fg = C("PRIMARY"), C("PRIMARY_HOVER"), C("PRIMARY_HOVER"), C("PRIMARY"), C("ON_PRIMARY")
        elif kind == "accent":
            self._n, self._h, self._p, border, fg = C("ACCENT"), C("ACCENT_HOVER"), C("ACCENT_PRESS"), C("ACCENT"), (WHITE, WHITE)
        elif kind == "ghost":
            self._n, self._h, self._p, border, fg = base, C("SURFACE"), C("HOVER"), base, C("DIM")
        else:
            self._n, self._h, self._p, border, fg = C("SURFACE"), C("HOVER"), C("LINE"), C("CTRL_BORDER"), C("FG")
        self._fg, self._kind, self.command, self._parts = fg, kind, command, []
        super().__init__(parent, fg_color=self._n, bg_color=base, border_width=0 if kind == "ghost" else 1,
                         border_color=border, corner_radius=7)
        row_pad = (max(1, pady - 1), max(1, pady - 1))

        def lab(txt, f, color):   # tk.Label simples: um CTkLabel são três widgets, e há dezenas destes botões na tela
            f = cfont(f)
            w = tk.Label(self, text=txt, font=(f[0], -abs(px(f[1]))) + tuple(f[2:]), fg=self._now(color), bg=self._now(self._n),
                         borderwidth=0, padx=0, pady=0)
            w._mua_fg = color
            return w
        if icon:
            il = lab(glyph(icon), ICON, T(icon_color) if icon_color else fg)
            il.pack(side="left", padx=(px(padx), 0 if text else px(padx)), pady=px(row_pad[0]))
            self._parts.append(il)
        self.label = None
        if text:
            tl = lab(text, font or (UI_B if kind in ("accent", "primary") else UI), fg)
            tl.pack(side="left", padx=(px(6 if icon else padx), px(padx if not kbd else 4)), pady=px(row_pad[0]))
            self._parts.append(tl)
            self.label = tl
        if kbd:
            kb, kf = ((C("ACCENT_PRESS"), ("#dbe6ff", "#dbe6ff")) if kind == "accent" else
                      (C("PRIMARY_HOVER"), C("ON_PRIMARY")) if kind == "primary" else (C("BG"), C("DIM")))
            kl = ctk.CTkLabel(self, text=" " + kbd + " ", font=cfont(MONO_XS), fg_color=kb, text_color=kf,
                              corner_radius=4, width=0, height=0)
            kl.pack(side="left", padx=(2, padx), pady=row_pad)
            self._parts.append(kl)
        for w in [self] + self._parts:
            w.bind("<Enter>", self._enter, add="+")
            w.bind("<Leave>", self._leave, add="+")
            w.bind("<ButtonPress-1>", self._press, add="+")
            w.bind("<ButtonRelease-1>", self._release, add="+")
        self._set_cursor("hand2")
        self._border = (border, 0 if kind == "ghost" else 1)
        keyboard(self, lambda: self.command and self.after_idle(self.command),
                 lambda: self.configure(border_color=C("FOCUS"), border_width=2),
                 lambda: self.configure(border_color=self._border[0], border_width=self._border[1]))

    def _set_cursor(self, cur):
        for w in [self._canvas] + [getattr(p, "_label", p) for p in self._parts]:
            try:
                w.configure(cursor=cur)
            except (tk.TclError, ValueError, AttributeError):
                pass

    def _now(self, c):
        return self._apply_appearance_mode(c)

    def _set_appearance_mode(self, mode_string):
        super()._set_appearance_mode(mode_string)
        for w in self._parts:
            if not isinstance(w, ctk.CTkBaseClass):
                w.configure(bg=self._now(self._n), fg=self._now(w._mua_fg))

    def _paint(self, c, fg=None):
        self.configure(fg_color=c)
        for w in self._parts:
            if not isinstance(w, ctk.CTkBaseClass):
                w.configure(bg=self._now(c))
        if fg and self._kind == "ghost" and self.label is not None:
            self.label.configure(fg=self._now(fg))

    def _enter(self, _e=None):
        self._paint(self._h, C("FG"))

    def _leave(self, _e=None):
        if not _inside(self):
            self._paint(self._n, self._fg)

    def _press(self, _e=None):
        self._paint(self._p)

    def _release(self, _e=None):
        if _inside(self):
            self._paint(self._h)
            if self.command:
                self.after_idle(self.command)
        else:
            self._paint(self._n, self._fg)


class ActivityBar(tk.Frame):
    """Barra vertical de áreas (Elenco, Jogo, Assets, Criar, Explorar) com Ajustes no rodapé.

    Área ativa: fundo azul cheio. Tab foca, Enter/Espaço escolhe, dica com o nome."""

    def __init__(self, parent, on_pick):
        super().__init__(parent, bg=CHROME, width=px(72))
        self.pack_propagate(False)
        self.on_pick = on_pick
        self.items: dict[str, dict] = {}
        self.active = None
        self._bottom = tk.Frame(self, bg=CHROME)
        self._bottom.pack(side="bottom", fill="x", pady=(0, px(6)))
        tk.Frame(self, bg=CHROME, height=px(6)).pack(side="top")

    def add(self, key, label, icon, tip="", bottom=False):
        holder = self._bottom if bottom else self
        f = tk.Frame(holder, bg=CHROME, takefocus=1, highlightthickness=2, highlightbackground=CHROME,
                     highlightcolor=FOCUS, cursor="hand2")
        f.pack(side="top", fill="x", padx=px(4), pady=px(2))
        bar = tk.Frame(f, bg=CHROME, width=px(3))
        bar.pack(side="left", fill="y")
        body = tk.Frame(f, bg=CHROME)
        body.pack(side="left", fill="both", expand=True)
        ic = tk.Label(body, text=glyph(icon), font=ICON_L, bg=CHROME, fg=DIM)
        ic.pack(pady=(px(6), 0))
        lb = tk.Label(body, text=label, font=UI_XS, bg=CHROME, fg=DIM)
        lb.pack(pady=(px(2), px(6)))
        it = {"f": f, "bar": bar, "body": body, "icon": ic, "label": lb}
        self.items[key] = it
        for w in (f, body, ic, lb):
            w.bind("<Button-1>", lambda e, k=key: self.on_pick(k))
            w.bind("<Enter>", lambda e, k=key: self._paint(k, hover=True))
            w.bind("<Leave>", lambda e, k=key: self._paint(k))
        f.bind("<Return>", lambda e, k=key: self.on_pick(k))
        f.bind("<space>", lambda e, k=key: self.on_pick(k))
        if tip:
            tooltip(f, tip)
        self._paint(key)
        return f

    def set_active(self, key):
        old, self.active = self.active, key
        for k in {old, key} - {None}:
            if k in self.items:
                self._paint(k)

    def _paint(self, key, hover=False):
        it = self.items[key]
        on = key == self.active
        bg = PRIMARY if on else HOVER if hover else CHROME
        fg = WHITE if on else (FG if hover else DIM)
        for w in (it["f"], it["body"], it["icon"], it["label"]):
            w.configure(bg=bg)
        it["f"].configure(highlightbackground=bg)
        it["icon"].configure(fg=fg)
        it["label"].configure(fg=fg)
        it["bar"].configure(bg=bg)


def area_title(parent, text, bg=PANEL):
    """Título em maiúsculas no topo do painel da área (como no mockup)."""
    import i18n
    lbl = tk.Label(parent, text=i18n.tr(text).upper(), font=UI_SB, bg=bg, fg=DIM, anchor="w")
    lbl.pack(fill="x", padx=px(12), pady=(px(10), px(6)))
    return lbl


class Toolbar(tk.Frame):
    """Barra de botões que nunca corta: o que não cabe vai para o botão 'Mais'."""

    def __init__(self, parent, bg=PANEL):
        super().__init__(parent, bg=bg)
        self._bg = bg
        self.items: list[dict] = []   # {"w", "label", "command" | "menu", "sep"}
        self.right: list = []
        self.more = ToolButton(self, "Mais", "more", self._show_more, bg=bg)
        self._hidden: list[dict] = []
        self.bind("<Configure>", lambda e: self.after_idle(self.relayout))

    def add(self, widget, label=None, command=None, menu=None, gap=6):
        self.items.append({"w": widget, "label": label, "command": command, "menu": menu, "gap": gap})
        return widget

    def separator(self):
        f = tk.Frame(self, bg=LINE, width=1, height=px(18))
        self.items.append({"w": f, "sep": True, "gap": 8})
        return f

    def add_right(self, widget):
        self.right.append(widget)
        return widget

    def set_shown(self, widget, on: bool):
        """Mostra/esconde um item (grupo contextual): escondido não aparece nem no 'Mais'."""
        for it in self.items:
            if it["w"] is widget and it.get("off", False) == on:
                it["off"] = not on
                self.after_idle(self.relayout)

    def relayout(self):
        try:
            width = self.winfo_width()
        except tk.TclError:
            return
        if width < 50:
            return
        for it in self.items:
            it["w"].pack_forget()
        for w in self.right:
            w.pack_forget()
        self.more.pack_forget()
        used = sum(w.winfo_reqwidth() + px(6) for w in self.right)
        more_w = self.more.winfo_reqwidth() + px(8)
        items = [it for it in self.items if not it.get("off")]
        total = sum(it["w"].winfo_reqwidth() + px(it["gap"]) for it in items)
        avail = width - used - (0 if total + used <= width else more_w)
        shown, x = [], 0
        for it in items:
            need = it["w"].winfo_reqwidth() + px(it["gap"])
            if x + need > avail:
                break
            shown.append(it)
            x += need
        while shown and shown[-1].get("sep"):
            shown.pop()
        self._hidden = [it for it in items if it not in shown and not it.get("sep")]
        for it in shown:
            it["w"].pack(side="left", padx=(0, px(it["gap"])))
        for w in reversed(self.right):
            w.pack(side="right", padx=(px(6), 0))
        if self._hidden:
            self.more.pack(side="right", padx=(px(6), 0))

    def _show_more(self):
        m = tk.Menu(self, tearoff=0)
        for it in self._hidden:
            if it.get("menu") is not None:
                m.add_cascade(label=it["label"], menu=it["menu"])
            elif it.get("command"):
                m.add_command(label=it["label"], command=it["command"])
        m.tk_popup(self.more.winfo_rootx(), self.more.winfo_rooty() + self.more.winfo_height() + 2)

    def hidden_labels(self) -> list[str]:
        return [it["label"] for it in self._hidden]


class CommandPalette(tk.Toplevel):
    """Paleta de comandos (Ctrl+Shift+P): busca única por todas as ações e personagens."""

    def __init__(self, root, items: list[tuple[str, str, object]]):
        super().__init__(root)
        self.withdraw()
        self.overrideredirect(True)
        self.configure(bg=LINE)
        self.items = items
        box = tk.Frame(self, bg=PANEL)
        box.pack(fill="both", expand=True, padx=1, pady=1)
        self.var = tk.StringVar()
        se = SearchEntry(box, self.var, "Digite um comando, personagem ou arquivo...  (Esc fecha)", font=UI)
        se.pack(fill="x", padx=px(10), pady=(px(10), px(6)))
        self.entry = se.entry
        fr = tk.Frame(box, bg=PANEL)
        fr.pack(fill="both", expand=True, padx=px(6), pady=(0, px(8)))
        self.tv = ttk.Treeview(fr, columns=("hint",), show="tree", selectmode="browse", height=12)
        self.tv.column("#0", stretch=True, width=px(420))
        self.tv.column("hint", width=px(170), stretch=False, anchor="e")
        self.tv.tag_configure("dim", foreground=DIM)
        self.tv.pack(fill="both", expand=True)
        self.var.trace_add("write", lambda *a: self._fill())
        for w in (self.entry, self.tv):
            w.bind("<Escape>", lambda e: self.close())
            w.bind("<Return>", lambda e: self.run())
            w.bind("<Down>", lambda e: self._move(1))
            w.bind("<Up>", lambda e: self._move(-1))
        self.tv.bind("<Double-1>", lambda e: self.run())
        self.bind("<FocusOut>", lambda e: self.after(80, self._maybe_close))
        self._fill()
        W, H = px(640), px(400)
        root.update_idletasks()
        x = root.winfo_rootx() + (root.winfo_width() - W) // 2
        y = root.winfo_rooty() + px(70)
        self.geometry(f"{W}x{H}+{max(0, x)}+{max(0, y)}")
        self.deiconify()
        self.lift()
        self.entry.focus_force()

    @staticmethod
    def _score(q: str, text: str) -> int | None:
        """Busca por letras em ordem (fuzzy). Menor = melhor; None = não casa."""
        t = text.lower()
        if not q:
            return 0
        if q in t:
            return t.index(q)
        i, gaps = 0, 0
        for ch in q:
            j = t.find(ch, i)
            if j < 0:
                return None
            gaps += j - i
            i = j + 1
        return 100 + gaps

    def _fill(self):
        q = self.var.get().lower().strip()
        tv = self.tv
        tv.delete(*tv.get_children())
        scored = []
        for n, (label, hint, fn) in enumerate(self.items):
            sc = self._score(q, label + " " + hint)
            if sc is not None:
                scored.append((sc, n))
        for sc, n in sorted(scored)[:200]:
            label, hint, _ = self.items[n]
            tv.insert("", "end", iid=str(n), text="  " + label, values=(hint,))
        kids = tv.get_children()
        if kids:
            tv.selection_set(kids[0])
            tv.see(kids[0])

    def _move(self, d):
        kids = self.tv.get_children()
        if not kids:
            return "break"
        sel = self.tv.selection()
        i = kids.index(sel[0]) + d if sel else 0
        i = max(0, min(len(kids) - 1, i))
        self.tv.selection_set(kids[i])
        self.tv.see(kids[i])
        return "break"

    def run(self):
        sel = self.tv.selection()
        if not sel:
            return "break"
        fn = self.items[int(sel[0])][2]
        self.close()
        self.master.after(10, fn)
        return "break"

    def _maybe_close(self):
        try:
            f = self.focus_get()
        except (tk.TclError, KeyError):
            f = None
        if f is None or not str(f).startswith(str(self)):
            self.close()

    def close(self):
        try:
            self.destroy()
        except tk.TclError:
            pass
        return "break"


def _master_bg(w) -> str:
    """Cor de fundo do pai (tk ou ttk), para os cantos arredondados combinarem."""
    return _bg_of(w.master)


def _bg_of(m) -> str:
    while m is not None:
        try:
            if isinstance(m, ctk.CTkBaseClass):
                c = m.cget("fg_color")
                c = c[1 if MODE == "dark" else 0] if isinstance(c, (tuple, list)) else c
                if c and c != "transparent":
                    return c
            elif isinstance(m, ttk.Widget):
                st = ttk.Style(m)
                c = st.lookup(m.cget("style") or m.winfo_class(), "background") or st.lookup(m.winfo_class(), "background")
                if c:
                    return str(c)
            else:
                return str(m.cget("background"))
        except (tk.TclError, ValueError, AttributeError):
            pass
        m = getattr(m, "master", None)
    return PANEL


_TTK_ONLY = ("style", "padding", "takefocus", "underline", "compound", "width", "cursor", "default")


class _StateMixin:
    """.state([...]) e .instate([...]) como no ttk, em cima do state= do CustomTkinter."""

    def state(self, spec=None):
        if spec is None:
            return ("disabled",) if self.cget("state") == "disabled" else ()
        spec = [spec] if isinstance(spec, str) else list(spec)
        if "disabled" in spec:
            self.configure(state="disabled")
        elif "!disabled" in spec:
            self.configure(state="normal")
        self._state_changed()
        return ()

    def instate(self, spec):
        dis = self.cget("state") == "disabled"
        for s in spec:
            if (s == "disabled" and not dis) or (s == "!disabled" and dis):
                return False
        return True

    def _state_changed(self):
        pass


class Button(_StateMixin, ctk.CTkButton):
    """CTkButton arredondado que aceita o jeito ttk do app (style="Accent.TButton", .state([...])).

    reason_from: um tk.Text (prévia do diálogo); enquanto o botão está desativado, a primeira
    linha relevante da prévia aparece ao lado do botão dizendo o que falta."""

    def __init__(self, master, text="", command=None, style=None, **kw):
        for k in _TTK_ONLY:
            kw.pop(k, None)
        self._accent = style == "Accent.TButton"
        f = UI_B if self._accent else UI
        try:
            w = tkfont.Font(font=f).measure(text) / max(SCALE, 0.01) + 26
        except tk.TclError:
            w = len(text) * 7 + 26
        ic = button_icon(text) if "image" not in kw else None
        img = icon_image(ic, 15, WHITE if self._accent else "FG") if ic else None
        if img is not None:
            kw["image"] = img
            w += 20
        self._icon = ic
        super().__init__(master, text=text, command=command, font=cfont(f), corner_radius=7, height=32, width=int(w),
                         border_width=0 if self._accent else 1, border_color=C("CTRL_BORDER"), bg_color=T(_bg_of(master)),
                         text_color_disabled=C("FAINT"), **kw)
        self._paint_kind()
        if img is not None:
            tk.Misc.bind(self, "<Configure>", self._fit_icon, add="+")   # do botão, não das partes dele
        self.reason_from = None
        self._reason = None
        keyboard(self, lambda: self.cget("state") != "disabled" and self.invoke(),
                 lambda: self.configure(border_color=C("FOCUS"), border_width=2),
                 lambda: self.configure(border_color=C("CTRL_BORDER"), border_width=0 if self._accent else 1))

    def _fit_icon(self, e):
        """Botão espremido pelo lugar onde está: sai o ícone, para o texto não cortar."""
        lab, txt = self._image_label, self._text_label
        if lab is None or txt is None or e.width < 10 or e.width >= txt.winfo_reqwidth() + lab.winfo_reqwidth() + px(14):
            return
        self._icon = self._image = self._image_label = None
        lab.destroy()
        self._create_grid()
        self._draw()

    def set_accent(self, on: bool):
        """Destaca (ou não) depois de criado: botão que mostra qual opção está em uso."""
        self._accent = on
        self.configure(font=cfont(UI_B if on else UI), border_width=0 if on else 1)
        if self._icon:
            self.configure(image=icon_image(self._icon, 15, WHITE if on else "FG"))
        self._paint_kind()

    def _paint_kind(self):
        dis = self.cget("state") == "disabled"
        if self._accent and self._icon and self._image is not None:   # ícone branco sumia no botão desativado do tema claro
            self.configure(image=icon_image(self._icon, 15, "FAINT" if dis else WHITE))
        if self._accent and not dis:
            self.configure(fg_color=C("ACCENT"), hover_color=C("ACCENT_HOVER"), text_color=(WHITE, WHITE))
        else:
            self.configure(fg_color=C("SURFACE"), hover_color=C("HOVER"), text_color=C("FG"))

    def _state_changed(self):
        self._paint_kind()
        if self.reason_from is not None:
            self.after(80, self._show_reason)

    def explain_with(self, text_widget):
        """Liga o botão à prévia do diálogo: desativado, ele mostra ao lado o motivo (1ª linha relevante)."""
        self.reason_from = text_widget
        if text_widget is not None:
            self.after(80, self._show_reason)

    def _show_reason(self):
        try:
            dis = self.cget("state") == "disabled"
            txt = ""
            if dis:
                lines = [ln.strip() for ln in self.reason_from.get("1.0", "end").split("\n") if ln.strip()]
                bad = [ln for ln in lines if ln.startswith(("!", "NÃO", "ERRO", "Erro"))]
                txt = (bad or lines or [""])[0].lstrip("! ")
                if len(txt) > 90:
                    txt = txt[:87] + "..."
            if self._reason is None:
                self._reason = tk.Label(self.master, font=UI_XS, bg=_master_bg(self), fg=WARN_SOFT)
            if txt:
                side = self.pack_info().get("side", "right") if self.winfo_manager() == "pack" else "right"
                self._reason.configure(text=txt)
                self._reason.pack(side=side, padx=px(10), after=self)
            else:
                self._reason.pack_forget()
        except tk.TclError:
            pass


class Check(_StateMixin, ctk.CTkCheckBox):
    """CTkCheckBox (caixa com ✓ de verdade) com a interface do ttk.Checkbutton."""

    def __init__(self, master, text="", variable=None, command=None, **kw):
        for k in _TTK_ONLY:
            kw.pop(k, None)
        on, off = kw.pop("onvalue", 1), kw.pop("offvalue", 0)
        super().__init__(master, text=text, variable=variable, command=command, onvalue=on, offvalue=off,
                         font=cfont(UI), checkbox_width=17, checkbox_height=17, corner_radius=4, border_width=2,
                         fg_color=C("ACCENT"), hover_color=C("ACCENT_HOVER"), border_color=C("CTRL_BORDER"),
                         text_color=C("FG"), text_color_disabled=C("FAINT"), checkmark_color=(WHITE, WHITE),
                         bg_color=T(_bg_of(master)), **kw)
        keyboard(self, lambda: self.cget("state") != "disabled" and self.toggle(),
                 lambda: self.configure(border_color=C("FOCUS")), lambda: self.configure(border_color=C("CTRL_BORDER")))


class Radio(_StateMixin, ctk.CTkRadioButton):
    """CTkRadioButton com a interface do ttk.Radiobutton."""

    def __init__(self, master, text="", variable=None, value=None, command=None, **kw):
        for k in _TTK_ONLY:
            kw.pop(k, None)
        super().__init__(master, text=text, variable=variable, value=value, command=command, font=cfont(UI),
                         radiobutton_width=17, radiobutton_height=17, border_width_unchecked=2, border_width_checked=5,
                         fg_color=C("ACCENT"), hover_color=C("ACCENT_HOVER"), border_color=C("CTRL_BORDER"),
                         text_color=C("FG"), text_color_disabled=C("FAINT"), bg_color=T(_bg_of(master)), **kw)
        keyboard(self, lambda: self.cget("state") != "disabled" and self.invoke(),
                 lambda: self.configure(border_color=C("FOCUS")), lambda: self.configure(border_color=C("CTRL_BORDER")))


class Flow(tk.Frame):
    """Linha de botões que quebra para a linha de baixo quando não cabe (nada fica cortado).

    Os botões são posicionados com place(): a largura vem do pai (fill="x") e a altura é calculada,
    então a linha nunca força a janela a ficar mais larga que a tela."""

    def __init__(self, parent, gap=6):
        super().__init__(parent, bg=_bg_of(parent), height=px(34))
        self.gap, self.items, self._sig = gap, [], None
        self.bind("<Configure>", lambda e: self._layout(e.width))

    def add(self, w):
        self.items.append(w)
        self._sig = None
        self.after_idle(lambda: self._layout(self.winfo_width()))
        return w

    def _layout(self, width):
        if width < 40:
            return
        g = px(self.gap)
        x = y = row_h = 0
        pos = []
        for w in self.items:
            ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
            if x and x + ww > width:
                x, y, row_h = 0, y + row_h + px(4), 0
            pos.append((w, x, y))
            x += ww + g
            row_h = max(row_h, wh)
        sig = (width, tuple((xx, yy) for _, xx, yy in pos))
        if sig == self._sig:
            return
        self._sig = sig
        for w, xx, yy in pos:
            k = SCALE if isinstance(w, ctk.CTkBaseClass) else 1  # o CustomTkinter multiplica x/y pela escala
            w.place(x=xx / k, y=yy / k)
        self.configure(height=y + row_h)


def menu_commands(menu: tk.Menu, prefix: str) -> list[tuple[str, str, object]]:
    """Todas as ações de um menu (e submenus) como itens da paleta."""
    out = []
    end = menu.index("end")
    if end is None:
        return out
    for i in range(end + 1):
        kind = menu.type(i)
        if kind in ("separator", "tearoff"):
            continue
        label = menu.entrycget(i, "label")
        if kind == "cascade":
            sub = menu.nametowidget(menu.entrycget(i, "menu"))
            out += menu_commands(sub, f"{prefix} \u203a {label}")
            continue
        acc = menu.entrycget(i, "accelerator")
        out.append((f"{prefix} \u203a {label}", acc, lambda m=menu, i=i: m.invoke(i)))
    return out


class IconButton(tk.Label):
    """Ícone clicável pequeno (fechar, anterior, próximo)."""

    def __init__(self, parent, icon, command=None, bg=PANEL, fg=DIM, hot=FG, hover_bg=SURFACE, font=None, tip=None):
        super().__init__(parent, text=glyph(icon), font=font or ICON_S, bg=bg, fg=fg, padx=px(6), pady=px(4), cursor="hand2")
        if tip:
            tooltip(self, tip)
        self._c = (bg, fg, hover_bg, hot)
        self.command = command
        self.bind("<Enter>", lambda e: self.configure(bg=hover_bg, fg=hot))
        self.bind("<Leave>", lambda e: self.configure(bg=bg, fg=fg))
        self.bind("<ButtonRelease-1>", lambda e: self.command and _inside(self) and self.command())


def chip(parent, text, kind="dim", bg=None, font=None, padx=6, pady=1) -> tk.Label:
    """Etiqueta colorida: err | warn | ok | info | dim | purple | amber."""
    colors = {"err": (mix(PANEL, ERR, .16), ERR_SOFT), "warn": (mix(PANEL, WARN, .16), WARN_SOFT),
              "ok": (mix(PANEL, OK, .12), OK_SOFT if MODE == "light" else OK), "info": (SEL, INFO_FG), "dim": (SURFACE, DIM),
              "purple": (mix(PANEL, PURPLE, .16), PURPLE_FG), "amber": (mix(PANEL, AMBER, .14), AMBER),
              "red": (mix(PANEL, "#ef4444", .2), RED_FG), "kbd": (BG, DIM)}
    b, f = colors.get(kind, colors["dim"])
    return tk.Label(parent, text=text, bg=bg or b, fg=f, font=font or MONO_XS, padx=padx, pady=pady)


def chip_recolor(lbl: tk.Label, kind: str):
    tmp = chip(lbl.master, "", kind)
    lbl.configure(bg=tmp.cget("bg"), fg=tmp.cget("fg"))
    tmp.destroy()


def hline(parent, color=LINE, **pack):
    f = tk.Frame(parent, bg=color, height=1)
    f.pack(fill="x", **pack)
    return f


class Banner(tk.Frame):
    """Faixa de aviso no topo do editor (amarela = atenção, verde = ok, azul = info)."""
    @staticmethod
    def _kinds():
        return {"warn": (mix(BG, AMBER, .13), mix(BG, AMBER, .32), AMBER, BANNER_WARN_FG, "warn"),
                "ok": (mix(BG, OK, .1), mix(BG, OK, .28), OK, OK_SOFT, "check"),
                "info": (mix(BG, ACCENT, .12), mix(BG, ACCENT, .3), ACCENT, BANNER_INFO_FG, "info")}

    KINDS: dict = {}

    def __init__(self, parent):
        if not Banner.KINDS:
            Banner.KINDS = Banner._kinds()
        super().__init__(parent, bg=self.KINDS["warn"][0])
        self.row = tk.Frame(self, bg=self["bg"])
        self.row.pack(fill="x")
        self.icon = tk.Label(self.row, font=ICON, bg=self["bg"])
        self.icon.pack(side="left", padx=(10, 6), pady=5)
        self.text = tk.Label(self.row, font=UI_S, bg=self["bg"], anchor="w", justify="left")
        self.text.pack(side="left", fill="x", expand=True, pady=5)
        self.close = IconButton(self.row, "close", command=self.pack_forget, bg=self["bg"])
        self.close.pack(side="right", padx=(2, 8))
        self.action = tk.Label(self.row, font=UI_SB, padx=10, pady=1, cursor="hand2")
        self._cmd = None
        self.action.bind("<ButtonRelease-1>", lambda e: self._cmd and self._cmd())
        self.line = tk.Frame(self, height=1)
        self.line.pack(fill="x", side="bottom")
        self.row.bind("<Configure>", lambda e: self.text.configure(wraplength=max(200, e.width - 260)))

    def show_msg(self, text: str, kind: str = "warn", action: tuple | None = None):
        bg, line, ic, fg, icon = self.KINDS.get(kind, self.KINDS["warn"])
        for w in (self, self.row, self.icon, self.text):
            w.configure(bg=bg)
        self.close.configure(bg=bg)
        self.close._c = (bg,) + self.close._c[1:]
        self.close.bind("<Leave>", lambda e: self.close.configure(bg=bg, fg=DIM))
        self.icon.configure(text=glyph(icon), fg=ic)
        self.text.configure(text=text, fg=fg)
        self.line.configure(bg=line)
        if action:
            self.action.configure(text=action[0], bg=ic, fg="#111111", activebackground=ic)
            self._cmd = action[1]
            self.action.pack(side="right", padx=4, pady=4, before=self.close)
        else:
            self.action.pack_forget()


class SearchEntry(tk.Frame):
    """Campo com lupa e texto de exemplo (não grava o exemplo na variável)."""

    def __init__(self, parent, textvariable: tk.StringVar, placeholder="", bg=BG, font=None):
        super().__init__(parent, bg=bg, highlightthickness=1, highlightbackground=CTRL_BORDER, highlightcolor=ACCENT)
        tk.Label(self, text=glyph("search"), font=ICON_S, bg=bg, fg=DIM).pack(side="left", padx=(8, 2))
        self.entry = tk.Entry(self, textvariable=textvariable, bg=bg, fg=FG, insertbackground=FG, relief="flat",
                              font=font or UI_S, highlightthickness=0, borderwidth=0,
                              selectbackground=SEL, selectforeground=SEL_FG)
        self.entry.pack(side="left", fill="x", expand=True, padx=(2, 6), ipady=4)
        self.ph = tk.Label(self, text=placeholder, bg=bg, fg=FAINT, font=font or UI_S, cursor="xterm")
        self.ph.bind("<Button-1>", lambda e: self.entry.focus_set())
        self.var = textvariable
        textvariable.trace_add("write", lambda *a: self._ph())
        self.entry.bind("<FocusIn>", lambda e: (self.configure(highlightbackground=ACCENT), self._ph()), add="+")
        self.entry.bind("<FocusOut>", lambda e: (self.configure(highlightbackground=CTRL_BORDER), self._ph()), add="+")
        self.after_idle(self._ph)

    def _ph(self):
        try:
            if self.var.get():
                self.ph.place_forget()
            else:
                self.ph.place(in_=self.entry, x=2, rely=.5, anchor="w")
        except tk.TclError:
            pass


def panel_header(parent, title, right=None, icon=None, icon_color=DIM, bg=PANEL):
    f = tk.Frame(parent, bg=bg)
    f.pack(fill="x")
    row = tk.Frame(f, bg=bg)
    row.pack(fill="x", padx=10, pady=6)
    if icon:
        tk.Label(row, text=glyph(icon), font=ICON_S, bg=bg, fg=icon_color).pack(side="left", padx=(0, 6))
    lbl = tk.Label(row, text=title, font=UI_SB, bg=bg, fg=FG)
    lbl.pack(side="left")
    r = None
    if right is not None:
        r = tk.Label(row, text=right, font=MONO_XS, bg=bg, fg=DIM)
        r.pack(side="right")
    hline(f)
    f.row, f.title, f.right = row, lbl, r
    return f


class Header(tk.Frame):
    """Cabeçalho: logo, menus, caminho do que está aberto e, à direita, busca, backups e ajustes."""

    def __init__(self, parent, menus: list[tuple[str, tk.Menu]], on_backup=None, on_search=None, on_settings=None):
        super().__init__(parent, bg=CHROME)
        row = tk.Frame(self, bg=CHROME)
        row.pack(fill="x", padx=px(10), pady=px(6))
        lg = tk.Frame(row, bg=CHROME)
        lg.pack(side="left", padx=(px(2), px(12)))
        img = logo(24)
        if img is not None:
            tk.Label(lg, image=img, bg=CHROME).pack(side="left")
        tk.Label(lg, text="MUA Studio", font=(UI_B[0], 11, "bold"), bg=CHROME, fg=STRONG).pack(side="left", padx=(px(8), 0))
        self.menu_btns = []
        for label, menu in menus:
            b = ToolButton(row, text=label, kind="ghost", bg=CHROME, padx=7, pady=2, font=UI_S)
            b.command = lambda b=b, m=menu: m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height() + 2)
            b.pack(side="left", padx=1)
            self.menu_btns.append(b)
        self.badge = tk.Frame(row, bg=CHROME)
        self.badge.pack(side="right")
        if on_search:
            s = ToolButton(self.badge, "Buscar", "search", on_search, bg=CHROME)
            s.pack(side="left", padx=(0, px(8)))
            tooltip(s, "Buscar ação, personagem ou arquivo (Ctrl+Shift+P)")
        for icon, fn, tip in (("shield", on_backup, "Backup automático ativo. Clique para ver e restaurar"),
                              ("settings", on_settings, "Ajustes")):
            if fn:
                IconButton(self.badge, icon, fn, bg=CHROME, hover_bg=SURFACE, font=ICON, tip=tip).pack(side="left", padx=px(2))
        self.crumb = tk.Frame(row, bg=CHROME)
        self.crumb.pack(side="top", pady=px(5))
        self.set_path([])
        hline(self)

    def set_path(self, parts: list[str], first: str | None = None):
        for w in self.crumb.winfo_children():
            w.destroy()
        items = ([first] if first else []) + list(parts)
        for i, p in enumerate(items):
            if i:
                tk.Label(self.crumb, text=glyph("right"), font=(ICON_S[0], 8), bg=CHROME, fg=FAINT).pack(side="left")
            last = i == len(items) - 1
            tk.Label(self.crumb, text=p, font=UI_SB if last else UI_S, bg=CHROME, fg=STRONG if last else DIM, padx=px(4)).pack(side="left")


def ask_unsaved(parent, body: str, save_label: str = "Salvar e compilar", title: str = "Alterações não salvas") -> str:
    """Pergunta o que fazer com alterações não salvas. Devolve "save", "discard" ou "cancel".

    Salvar é o botão primário (verde); Enter salva, Esc cancela; fechar a janela = cancelar."""
    res = {"v": "cancel"}
    d = tk.Toplevel(parent)
    d.withdraw()
    d.title(title)
    d.configure(bg=SURFACE)
    d.transient(parent.winfo_toplevel())
    d.resizable(False, False)
    box = tk.Frame(d, bg=SURFACE)
    box.pack(fill="both", expand=True, padx=px(22), pady=px(20))
    tk.Label(box, text=title, font=(UI_B[0], 13, "bold"), bg=SURFACE, fg=STRONG, anchor="w").pack(fill="x")
    tk.Label(box, text=body, font=UI, bg=SURFACE, fg=FG, anchor="w", justify="left", wraplength=px(440)).pack(
        fill="x", pady=(px(10), px(16)))
    row = tk.Frame(box, bg=SURFACE)
    row.pack(fill="x")

    def done(v):
        res["v"] = v
        d.destroy()

    save = ToolButton(row, save_label, "play", lambda: done("save"), kind="primary", bg=SURFACE)
    save.pack(side="right")
    ToolButton(row, "Descartar", None, lambda: done("discard"), bg=SURFACE).pack(side="right", padx=px(8))
    ToolButton(row, "Cancelar", None, lambda: done("cancel"), kind="ghost", bg=SURFACE).pack(side="right")
    d.bind("<Escape>", lambda e: done("cancel"))
    d.bind("<Return>", lambda e: done("save"))
    d.protocol("WM_DELETE_WINDOW", lambda: done("cancel"))
    d.update_idletasks()
    top = parent.winfo_toplevel()
    x = top.winfo_rootx() + (top.winfo_width() - d.winfo_reqwidth()) // 2
    y = top.winfo_rooty() + (top.winfo_height() - d.winfo_reqheight()) // 3
    d.geometry(f"+{max(0, x)}+{max(0, y)}")
    d.deiconify()
    d.grab_set()
    d.focus_force()
    d.wait_window()
    return res["v"]


class StatusBar(tk.Frame):
    def __init__(self, parent, textvariable: tk.StringVar, on_hint=None):
        super().__init__(parent, bg=CHROME)
        hline(self, side="top")
        self.actions = tk.Frame(self, bg=CHROME)   # ações principais, sempre no mesmo canto
        self.actions.pack(side="right", fill="x", expand=True, padx=px(10), pady=px(6))
        row = tk.Frame(self, bg=CHROME)
        row.pack(side="left", padx=px(12), pady=px(2))
        self.dot = tk.Label(row, image=dot(OK, 12, 7), bg=CHROME)
        self.dot.pack(side="left")
        # fixo: projeto e personagens; depois os arquivos não salvos; por último a mensagem da última ação
        self.project = tk.Label(row, font=UI_S, bg=CHROME, fg=FG, anchor="w")
        self.project.pack(side="left", padx=(4, 0))
        self.dirty = tk.Label(row, font=UI_S, bg=CHROME, fg=WARN_SOFT, anchor="w")
        self.dirty.pack(side="left")
        self.msg = tk.Label(row, textvariable=textvariable, font=UI_S, bg=CHROME, fg=DIM, anchor="w")
        self.msg.pack(side="left", padx=(px(12), 0))
        self.hint = tk.Label(row, text="F12: Ir para definição", font=MONO_XS, bg=CHROME, fg=ACCENT, cursor="hand2")
        if on_hint:
            self.hint.bind("<Button-1>", lambda e: on_hint())
        self.ftype = tk.Label(row, font=MONO_XS, bg=CHROME, fg=DIM)
        self.cursor = tk.Label(row, font=MONO_XS, bg=CHROME, fg=DIM)

    def show_editor(self, on: bool):
        """Posição do cursor, tipo do arquivo e a dica do F12: só com um arquivo de texto na frente."""
        for w in (self.hint, self.ftype, self.cursor):
            w.pack_forget()
            if on:
                w.pack(side="right", padx=(px(12), 0))

    def set_kind(self, kind: str):
        self.dot.configure(image=dot({"ok": OK, "warn": WARN, "err": ERR}.get(kind, OK), 12, 7))

    def set_project(self, text: str):
        self.project.configure(text=text)

    def set_dirty(self, n: int):
        self.dirty.configure(text=(f"   |   {n} arquivo(s) não salvo(s)" if n else ""))


class FindBar(tk.Frame):
    """Localizar / substituir flutuante (canto superior direito do editor)."""

    def __init__(self, parent, var: tk.StringVar, on_next, on_prev, on_close,
                 replace_var: tk.StringVar | None = None, on_replace=None, on_replace_all=None, case_var: tk.BooleanVar | None = None):
        super().__init__(parent, bg=PANEL, highlightthickness=1, highlightbackground=HOVER)

        def field(row, v, width=26):
            box = tk.Frame(row, bg=BG, highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
            box.pack(side="left", pady=5)
            e = tk.Entry(box, textvariable=v, width=width, bg=BG, fg=FG, insertbackground=FG, relief="flat",
                         font=MONO_S, highlightthickness=0, borderwidth=0, selectbackground=SEL, selectforeground=SEL_FG)
            e.pack(padx=6, ipady=3)
            e.bind("<FocusIn>", lambda ev: box.configure(highlightbackground=ACCENT), add="+")
            e.bind("<FocusOut>", lambda ev: box.configure(highlightbackground=LINE), add="+")
            return e

        r1 = tk.Frame(self, bg=PANEL)
        r1.pack(fill="x")
        self.toggle = IconButton(r1, "right", self.toggle_replace, tip="Substituir")
        self.toggle.pack(side="left", padx=(5, 0))
        tk.Label(r1, text=glyph("search"), font=ICON_S, bg=PANEL, fg=DIM).pack(side="left", padx=(2, 4), pady=6)
        self.entry = field(r1, var)
        self.case_var = case_var or tk.BooleanVar(value=True)
        self.case_btn = tk.Label(r1, text="Aa", font=UI_XS, bg=PANEL, padx=5, cursor="hand2")
        self.case_btn.pack(side="left", padx=(4, 0))
        self.case_btn.bind("<ButtonRelease-1>", lambda e: (self.case_var.set(not self.case_var.get()), self._paint_case()))
        self._paint_case()
        self.info = tk.Label(r1, text="Enter / F3", font=UI_XS, bg=PANEL, fg=DIM, padx=6)
        self.info.pack(side="left")
        IconButton(r1, "up_arrow", on_prev).pack(side="left")
        IconButton(r1, "down_arrow", on_next).pack(side="left")
        IconButton(r1, "close", on_close, hot=ERR).pack(side="left", padx=(0, 5))
        self.r2 = tk.Frame(self, bg=PANEL)
        self.replace_var = replace_var or tk.StringVar()
        tk.Label(self.r2, text="⇄", font=UI_S, bg=PANEL, fg=DIM).pack(side="left", padx=(31, 4))
        self.replace_entry = field(self.r2, self.replace_var)
        for text, cmd in (("Substituir próximo", on_replace), ("Substituir todos", on_replace_all)):
            ToolButton(self.r2, text, None, cmd, kind="normal", padx=6, pady=1, font=UI_XS).pack(side="left", padx=(6, 0), pady=4)
        self.replace_shown = False

    def _paint_case(self):
        on = self.case_var.get()
        self.case_btn.configure(fg=ACCENT if on else DIM, bg=SURFACE if on else PANEL)

    def show_replace(self, on: bool = True):
        self.replace_shown = on
        if on:
            self.r2.pack(fill="x", padx=(0, 6))
        else:
            self.r2.pack_forget()
        self.toggle.configure(text=glyph("down" if on else "right"))

    def toggle_replace(self):
        self.show_replace(not self.replace_shown)


class ScrollFrame(tk.Frame):
    """Área rolável vertical (canvas + frame interno) com roda do mouse."""

    def __init__(self, parent, bg=BG):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, borderwidth=0)
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        # largura definida desde já: numa aba ainda não mostrada, a coluna seguiria os textos e os textos (que quebram pela
        # largura) seguiriam a coluna, num vaivém sem fim. O <Configure> abaixo põe a largura real quando aparece.
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw", width=px(320))
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.bind("<Enter>", lambda e: self.bind_all("<MouseWheel>", self._wheel))
        self.bind("<Leave>", lambda e: None if _inside(self) else self.unbind_all("<MouseWheel>"))

    def _wheel(self, e):
        if self.canvas.yview() != (0.0, 1.0):
            self.canvas.yview_scroll(-e.delta // 120, "units")

    def top(self):
        self.canvas.yview_moveto(0)


class CardGrid(tk.Frame):
    """Grade que muda o número de colunas conforme a largura."""

    def __init__(self, parent, minw=180, gap=8, bg=BG):
        super().__init__(parent, bg=bg)
        self.minw, self.gap, self.items, self._cols = minw, gap, [], 0
        self.bind("<Configure>", lambda e: self._layout(e.width))

    def add(self, w):
        self.items.append(w)
        self._cols = 0
        self._layout(self.winfo_width())

    def _layout(self, width):
        cols = max(1, min(len(self.items) or 1, (max(width, 1) + px(self.gap)) // (px(self.minw) + px(self.gap))))
        if cols == self._cols:
            return
        for c in range(max(self._cols, cols, 12)):
            self.columnconfigure(c, weight=0, uniform="")
        self._cols = cols
        for c in range(cols):
            self.columnconfigure(c, weight=1, uniform="card")
        for i, w in enumerate(self.items):
            r, c = divmod(i, cols)
            w.grid(row=r, column=c, sticky="nsew", padx=(0 if c == 0 else self.gap // 2, 0 if c == cols - 1 else self.gap // 2),
                   pady=(0, self.gap))


def card(parent, bg=PANEL, hover=None, command=None, border=LINE) -> ctk.CTkFrame:
    """Cartão arredondado com borda; com command fica clicável (hover em toda a área).

    Os filhos são widgets tk com bg=PANEL; o padding deles os mantém longe dos cantos arredondados."""
    base, hov, bord = T(bg), T(hover or SURFACE), T(border)
    f = ctk.CTkFrame(parent, fg_color=base, border_color=bord, border_width=1, corner_radius=10,
                     bg_color=T(_bg_of(parent)))
    if command:
        def cur(t):
            return (t[1] if MODE == "dark" else t[0]).lower()

        def paint(to_hover):
            new = hov if to_hover else base
            olds = {cur(base), cur(hov)}
            f.configure(fg_color=new)
            stack = list(f.winfo_children())
            while stack:
                w = stack.pop()
                if isinstance(w, ctk.CTkCanvas):
                    continue
                if not isinstance(w, ctk.CTkBaseClass):
                    try:
                        if str(w.cget("bg")).lower() in olds:
                            w.configure(bg=cur(new))
                    except tk.TclError:
                        pass
                stack.extend(w.winfo_children())

        def bind_all_children(_e=None):
            stack = [f]
            while stack:
                w = stack.pop()
                if not getattr(w, "_card_bound", False):
                    w.bind("<Enter>", lambda e: paint(True), add="+")
                    w.bind("<Leave>", lambda e: None if _inside(f) else paint(False), add="+")
                    w.bind("<ButtonRelease-1>", lambda e: _inside(f) and command(), add="+")
                    try:
                        (w._canvas if isinstance(w, ctk.CTkBaseClass) else w).configure(cursor="hand2")
                    except (tk.TclError, AttributeError, ValueError):
                        pass
                    w._card_bound = True
                stack.extend(w.winfo_children())

        f.after_idle(bind_all_children)

        def focus_ring(on):
            try:
                f.configure(border_color=C("ACCENT") if on else bord, border_width=2 if on else 1)
            except tk.TclError:
                pass

        cv = f._canvas
        cv.configure(takefocus=1)
        cv.bind("<FocusIn>", lambda e: focus_ring(True), add="+")
        cv.bind("<FocusOut>", lambda e: focus_ring(False), add="+")
        cv.bind("<Return>", lambda e: command(), add="+")
        cv.bind("<space>", lambda e: command(), add="+")
    return f


# ------------------------------------------------------------------ dicas (tooltips)
_tip = {"win": None}


def hide_tip():
    w = _tip["win"]
    _tip["win"] = None
    if w is not None:
        try:
            w.destroy()
        except tk.TclError:
            pass


def show_tip(widget, text: str, x: int, y: int):
    hide_tip()
    if not text:
        return
    t = tk.Toplevel(widget)
    t.overrideredirect(True)
    t.configure(bg=LINE)
    tk.Label(t, text=text, font=UI_S, bg=SURFACE, fg=FG, justify="left", wraplength=px(460),
             padx=px(8), pady=px(4)).pack(padx=1, pady=1)
    t.update_idletasks()
    # perto da borda direita/de baixo a dica abre para o outro lado (nunca sai da tela)
    sw, sh = t.winfo_screenwidth(), t.winfo_screenheight()
    w, h = t.winfo_reqwidth(), t.winfo_reqheight()
    nx = x + px(14) if x + px(14) + w <= sw - 4 else max(4, x - w - px(10))
    ny = y + px(18) if y + px(18) + h <= sh - 4 else max(4, y - h - px(10))
    t.geometry(f"+{nx}+{ny}")
    try:
        t.attributes("-topmost", True)
    except tk.TclError:
        pass
    _tip["win"] = t


def tooltip(widget, text_or_fn, delay=500):
    """Dica ao parar o mouse em cima de um widget (texto fixo ou função que devolve o texto)."""
    job = {"id": None}

    def enter(e):
        cancel()
        job["id"] = widget.after(delay, lambda: show_tip(widget, text_or_fn() if callable(text_or_fn) else text_or_fn,
                                                         e.x_root, e.y_root))

    def cancel(_e=None):
        if job["id"]:
            widget.after_cancel(job["id"])
            job["id"] = None
        hide_tip()

    widget.bind("<Enter>", enter, add="+")
    widget.bind("<Leave>", cancel, add="+")
    widget.bind("<ButtonPress>", cancel, add="+")


def tree_tooltips(tree: ttk.Treeview, delay=450):
    """Mostra o texto inteiro da célula quando ele não cabe na coluna (nomes longos cortados)."""
    st = {"key": None, "job": None}
    fnt = tkfont.Font(font=UI)

    def cancel():
        if st["job"]:
            tree.after_cancel(st["job"])
            st["job"] = None
        hide_tip()

    def motion(e):
        iid, col = tree.identify_row(e.y), tree.identify_column(e.x)
        key = (iid, col)
        if key == st["key"]:
            return
        st["key"] = key
        cancel()
        if not iid or not col:
            return
        try:
            box = tree.bbox(iid, col)
        except tk.TclError:  # coluna fora do intervalo (ex.: área vazia à direita / árvore sendo reconstruída)
            return
        if not box:
            return
        if col == "#0":
            text = tree.item(iid, "text")
            depth, p = 0, tree.parent(iid)
            while p:
                depth, p = depth + 1, tree.parent(p)
            avail = box[2] - px(16) * (depth + 1) - px(20)
        else:
            vals = tree.item(iid, "values")
            i = int(col[1:]) - 1
            text = str(vals[i]) if 0 <= i < len(vals) else ""
            avail = box[2] - px(8)
        text = text.strip()
        if text and fnt.measure(text) > avail:
            x, y = e.x_root, e.y_root
            st["job"] = tree.after(delay, lambda: show_tip(tree, text, x, y))

    tree.bind("<Motion>", motion, add="+")
    tree.bind("<Leave>", lambda e: (st.update(key=None), cancel()), add="+")
    tree.bind("<ButtonPress>", lambda e: cancel(), add="+")
    tree.bind("<MouseWheel>", lambda e: (st.update(key=None), cancel()), add="+")


def dialog_header(win, title, icon=None, color=ACCENT):
    """Faixa de título no topo de um diálogo (ícone + título + linha)."""
    color = ACCENT   # um azul só em todos os módulos
    bg = mix(PANEL, BG, .4)
    f = tk.Frame(win, bg=bg)
    f.pack(fill="x", side="top")
    row = tk.Frame(f, bg=bg)
    row.pack(fill="x", padx=16, pady=9)
    if icon:
        tk.Label(row, text=glyph(icon), font=ICON, bg=bg, fg=color).pack(side="left", padx=(0, 8))
    tk.Label(row, text=title, font=UI_B, bg=bg, fg=STRONG).pack(side="left")
    hline(f)
    return f


def section_title(parent, text, bg=BG, color=DIM, pady=(18, 8)):
    lbl = tk.Label(parent, text=text.upper(), font=H2, bg=bg, fg=color, anchor="w")
    lbl.pack(fill="x", pady=pady)
    return lbl


def enable_hover(tree: ttk.Treeview, color=None):
    """Destaca a linha da árvore que está sob o mouse."""
    tree.tag_configure("hover", background=color or mix(PANEL, SURFACE, .7))
    state = {"iid": None}

    def clear():
        iid = state["iid"]
        if iid and tree.exists(iid):
            tags = [t for t in tree.item(iid, "tags") if t != "hover"]
            tree.item(iid, tags=tags)
        state["iid"] = None

    def motion(e):
        iid = tree.identify_row(e.y)
        if iid == state["iid"]:
            return
        clear()
        if iid and iid not in tree.selection():
            tree.item(iid, tags=list(tree.item(iid, "tags")) + ["hover"])
            state["iid"] = iid

    tree.bind("<Motion>", motion, add="+")
    tree.bind("<Leave>", lambda e: clear(), add="+")
    tree.bind("<<TreeviewSelect>>", lambda e: clear(), add="+")
    tree.bind("<ButtonPress-1>", lambda e: clear(), add="+")


class loading:
    """Aviso "Abrindo..." enquanto um módulo pesado monta a janela (o Tk não redesenha nada nesse tempo,
    e sem aviso parece que o programa travou). Uso:

        with th.loading(app, "Criar personagem", "Lendo os personagens...") as ld:
            ...
            ld.step("Montando as telas...")   # opcional: troca o texto e redesenha na hora
    """

    def __init__(self, parent, title: str, detail: str = "Só um instante..."):
        self.parent = parent
        self.title, self.detail = title, detail
        self.win = None

    def __enter__(self):
        try:
            top = self.parent.winfo_toplevel()
            w = self.win = tk.Toplevel(top)
            w.overrideredirect(True)
            w.configure(bg=LINE)
            w.transient(top)
            box = tk.Frame(w, bg=PANEL)
            box.pack(fill="both", expand=True, padx=1, pady=1)
            row = tk.Frame(box, bg=PANEL)
            row.pack(fill="x", padx=22, pady=(18, 4))
            tk.Label(row, text=glyph("sync"), font=ICON_L, bg=PANEL, fg=ACCENT).pack(side="left", padx=(0, 10))
            tk.Label(row, text=f"Abrindo {self.title}...", font=UI_B, bg=PANEL, fg=STRONG).pack(side="left")
            self._lbl = tk.Label(box, text=self.detail, font=UI_S, bg=PANEL, fg=DIM, anchor="w", justify="left")
            self._lbl.pack(fill="x", padx=22, pady=(0, 18))
            w.update_idletasks()
            ww, hh = max(w.winfo_reqwidth(), px(340)), w.winfo_reqheight()
            x = top.winfo_rootx() + (top.winfo_width() - ww) // 2
            y = top.winfo_rooty() + (top.winfo_height() - hh) // 3
            w.geometry(f"{ww}x{hh}+{max(x, 0)}+{max(y, 0)}")
            top.configure(cursor="watch")
            w.configure(cursor="watch")
            w.update()
            # se o módulo abrir uma janela (ou um diálogo do próprio Tk) antes de terminar, o aviso sai da frente
            self._bind = top.bind_class("Toplevel", "<Map>", self._other_window, add="+")
        except Exception:  # o aviso nunca pode impedir o módulo de abrir
            self.win = None
        return self

    def _other_window(self, e):
        if self.win is not None and e.widget is not self.win:
            self._close()

    def step(self, detail: str):
        if self.win is not None:
            try:
                self._lbl.configure(text=detail)
                self.win.update()
            except Exception:
                pass

    def _close(self):
        w, self.win = self.win, None
        if w is not None:
            try:
                w.destroy()
            except Exception:
                pass

    def __exit__(self, *exc):
        top = None
        try:
            top = self.parent.winfo_toplevel()
            top.configure(cursor="")
        except Exception:
            pass
        if getattr(self, "_bind", None) and top is not None:
            try:  # tira só o nosso handler da classe Toplevel
                script = top.bind_class("Toplevel", "<Map>")
                top.bind_class("Toplevel", "<Map>", "".join(l + "\n" for l in script.split("\n") if l.strip() and self._bind not in l))
                top.deletecommand(self._bind)
            except Exception:
                pass
        self._close()
        return False


# ===========================================================================================================
# Kit de módulos (Fase A da auditoria de UX): as janelas dos módulos usam as mesmas peças.
#   ActionBar    1 ação principal + secundárias + "Mais" (o resto e o que é perigoso), desativa sem seleção
#   DetailPane   painel de detalhe com estado vazio (ícone, título, frase, ação) até haver seleção
#   toast        aviso que não bloqueia, com "Desfazer" opcional
#   busy         véu de carregamento com barra de progresso sobre uma lista
#   fit_columns  cabeçalhos de coluna que nunca cortam o texto
# ===========================================================================================================
class ActionBar(tk.Frame):
    """Barra de ações de um painel de detalhe.

        bar = th.ActionBar(parent)
        bar.primary("Ouvir", self.listen)                  # azul; uma só por tela
        bar.secondary("Exportar WAV...", self.export)
        bar.more([("Abrir a pasta", self.open_work), ("Apagar...", self.wipe, True)])   # True = perigosa (vermelha, no fim)
        bar.set_enabled(False)                             # sem seleção: tudo desativado
    """

    def __init__(self, parent, bg=None):
        super().__init__(parent, bg=bg or _bg_of(parent))
        self._flow = Flow(self)
        self._flow.pack(fill="x")
        self._buttons: list = []   # botões que dependem de haver seleção
        self._menu_items: list = []
        self._more_btn = None
        self._enabled = True

    def _add(self, text, command, accent, needs_selection=True, tip=None):
        b = Button(self._flow, text=text, command=command, style="Accent.TButton" if accent else None)
        self._flow.add(b)
        if needs_selection:
            self._buttons.append(b)
        if tip:
            tooltip(b, tip)
        return b

    def primary(self, text, command, needs_selection=True, tip=None):
        return self._add(text, command, True, needs_selection, tip)

    def secondary(self, text, command, needs_selection=True, tip=None):
        return self._add(text, command, False, needs_selection, tip)

    def more(self, items, text="Mais"):
        """Menu 'Mais'. items: (texto, comando) | (texto, comando, perigosa) | (texto, [subitens]) para submenu |
        None para separador. As perigosas vão para o fim, em vermelho."""
        self._menu_items = list(items)
        import i18n
        b = self._more_btn = Button(self._flow, text=i18n.tr(text) + "  ▾", command=self._open_more)
        self._flow.add(b)
        return b

    def _fill_menu(self, m, items, st):
        normal = [i for i in items if i is None or len(i) < 3 or not i[2]]
        danger = [i for i in items if i is not None and len(i) > 2 and i[2]]
        for it in normal:
            if it is None:
                m.add_separator()
            elif isinstance(it[1], (list, tuple)):
                sub = tk.Menu(m, tearoff=0, bg=PANEL, fg=FG, activebackground=SEL, activeforeground=STRONG, bd=0,
                              relief="flat", font=UI)
                self._fill_menu(sub, it[1], st)
                m.add_cascade(label=it[0], menu=sub, state=st)
            else:
                m.add_command(label=it[0], command=it[1], state=st)
        if normal and danger:
            m.add_separator()
        for it in danger:
            m.add_command(label=it[0], command=it[1], state=st, foreground=ERR_SOFT)

    def build_menu(self, parent=None):
        m = tk.Menu(parent or self, tearoff=0, bg=PANEL, fg=FG, activebackground=SEL, activeforeground=STRONG, bd=0,
                    relief="flat", font=UI)
        self._fill_menu(m, self._menu_items, "normal" if self._enabled else "disabled")
        return m

    def popup(self, x, y):
        """Mesmo menu do 'Mais', para o botão direito numa lista."""
        m = self.build_menu()
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()

    def _open_more(self):
        b = self._more_btn
        self.popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def set_enabled(self, on: bool):
        self._enabled = bool(on)
        for b in self._buttons + ([self._more_btn] if self._more_btn is not None else []):
            try:
                b.configure(state="normal" if on else "disabled")
            except tk.TclError:
                pass


class DetailPane(tk.Frame):
    """Painel de detalhe com estado vazio. Monte o conteúdo em `.body`; sem seleção aparece só a mensagem.

        pane = th.DetailPane(right, "play", "Nenhuma faixa escolhida", "Escolha uma faixa na lista para ouvir...")
        ... coloque os widgets em pane.body ...
        pane.show(True)   # quando houver seleção
    """

    def __init__(self, parent, icon, title, text, action=None, action_label=None, bg=PANEL):
        super().__init__(parent, bg=bg)
        self.body = tk.Frame(self, bg=bg)
        self.empty = tk.Frame(self, bg=bg)
        box = tk.Frame(self.empty, bg=bg)
        box.place(relx=.5, rely=.40, anchor="center")
        tk.Label(box, text=glyph(icon), font=(ICON[0], 30), bg=bg, fg=FAINT).pack()
        self.empty_title = tk.Label(box, text=title, font=H3, bg=bg, fg=STRONG)
        self.empty_title.pack(pady=(10, 4))
        self.empty_text = tk.Label(box, text=text, font=UI, bg=bg, fg=DIM, justify="center", wraplength=px(420))
        self.empty_text.pack()
        if action and action_label:
            Button(box, text=action_label, command=action).pack(pady=(14, 0))
        self.body.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.empty.place(relx=0, rely=0, relwidth=1, relheight=1)
        self._shown = None
        self.show(False)

    def set_empty(self, title=None, text=None):
        if title is not None:
            self.empty_title.configure(text=title)
        if text is not None:
            self.empty_text.configure(text=text)

    def show(self, has_content: bool):
        if has_content == self._shown:
            return
        self._shown = has_content
        (self.body if has_content else self.empty).tkraise()


def toast(widget, text: str, kind: str = "ok", undo=None, ms: int = 5000):
    """Aviso no pé da janela; não bloqueia. `undo` (função) mostra o link "Desfazer"."""
    top = widget.winfo_toplevel()
    old = getattr(top, "_toast", None)
    if old is not None:
        try:
            old.destroy()
        except tk.TclError:
            pass
    col = {"ok": OK, "warn": WARN_SOFT, "err": ERR_SOFT}.get(kind, ACCENT)
    f = tk.Frame(top, bg=SURFACE, highlightthickness=1, highlightbackground=col)
    row = tk.Frame(f, bg=SURFACE)
    row.pack(padx=12, pady=8)
    tk.Label(row, text=glyph({"ok": "check", "warn": "warn", "err": "error"}.get(kind, "info")), font=ICON, bg=SURFACE,
             fg=col).pack(side="left", padx=(0, 8))
    tk.Label(row, text=text, font=UI, bg=SURFACE, fg=STRONG, wraplength=px(520), justify="left").pack(side="left")

    def close():
        try:
            f.destroy()
        except tk.TclError:
            pass
        if getattr(top, "_toast", None) is f:
            top._toast = None
    if undo is not None:
        u = tk.Label(row, text="Desfazer", font=UI_SB, bg=SURFACE, fg=ACCENT, cursor="hand2")
        u.pack(side="left", padx=(14, 0))
        u.bind("<Button-1>", lambda e: (close(), undo()))
    x = tk.Label(row, text=glyph("close"), font=ICON_S, bg=SURFACE, fg=DIM, cursor="hand2")
    x.pack(side="left", padx=(12, 0))
    x.bind("<Button-1>", lambda e: close())
    f.place(relx=.5, rely=1.0, anchor="s", y=-px(18))
    f.lift()
    top._toast = f
    f.after(ms, close)
    return f


class busy:
    """Véu de carregamento sobre uma lista/painel: barra de progresso + texto. `.say(texto)` troca o texto,
    `.close()` tira. Evita a tela vazia 'travada' enquanto a lista é lida."""

    def __init__(self, parent, text="Carregando..."):
        bg = _bg_of(parent)
        self.f = tk.Frame(parent, bg=bg)
        box = tk.Frame(self.f, bg=bg)
        box.place(relx=.5, rely=.4, anchor="center")
        self.lbl = tk.Label(box, text=text, font=UI, bg=bg, fg=DIM)
        self.lbl.pack(pady=(0, 10))
        self.bar = ttk.Progressbar(box, mode="indeterminate", length=px(200))
        self.bar.pack()
        self.bar.start(14)
        self.f.place(relx=0, rely=0, relwidth=1, relheight=1)
        self.f.lift()

    def say(self, text):
        try:
            self.lbl.configure(text=text)
        except tk.TclError:
            pass

    def close(self):
        try:
            self.bar.stop()
            self.f.destroy()
        except tk.TclError:
            pass


def fit_columns(tree: ttk.Treeview, pad: int = 28):
    """Largura mínima de cada coluna para o título do cabeçalho caber inteiro (nada de 'Quem ch')."""
    try:
        f = tkfont.nametofont("TkHeadingFont")
    except tk.TclError:
        f = tkfont.Font(font=UI_S)
    for c in tuple(tree["columns"]) + ("#0",):
        try:
            need = f.measure(str(tree.heading(c, "text"))) + px(pad)
            if int(tree.column(c, "width")) < need:
                tree.column(c, width=need)
            tree.column(c, minwidth=min(need, int(tree.column(c, "width"))))
        except tk.TclError:
            pass
