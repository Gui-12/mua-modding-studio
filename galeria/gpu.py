"""Renderizador opcional pela placa de vídeo (OpenGL do próprio Windows, via ctypes: nada para instalar).

Desenha fora da tela (framebuffer com antisserrilhado), lê o quadro de volta e entrega uma imagem PIL,
igual ao renderizador por CPU (render.py). Se algo falhar (PC sem OpenGL 2/3, driver antigo, área remota),
quem usa cai de volta para a CPU: este módulo nunca é obrigatório.

  ok, motivo = gpu.available()
  img = gpu.draw(prep, w, h, yaw, pitch, zoom, bg, floor_z, parts, shake, flash, textured, wire)

O que a GPU faz a mais que a CPU: perspectiva, z-buffer de verdade, luz por pixel (luz principal, de preenchimento,
brilho e contorno), chão com grade, sombra projetada, partículas com mistura aditiva/alpha e profundidade.
"""
from __future__ import annotations

import ctypes
import math
import sys
from ctypes import wintypes as W

import numpy as np
from PIL import Image

# ------------------------------------------------------------------ constantes OpenGL
GL_COLOR_BUFFER_BIT, GL_DEPTH_BUFFER_BIT, GL_STENCIL_BUFFER_BIT = 0x4000, 0x100, 0x400
GL_TRIANGLES, GL_LINES, GL_QUADS, GL_TRIANGLE_FAN = 4, 1, 7, 6
GL_FLOAT, GL_UNSIGNED_INT, GL_UNSIGNED_BYTE = 0x1406, 0x1405, 0x1401
GL_VERTEX_ARRAY, GL_NORMAL_ARRAY, GL_COLOR_ARRAY, GL_TEXTURE_COORD_ARRAY = 0x8074, 0x8075, 0x8076, 0x8078
GL_TEXTURE_2D, GL_RGBA, GL_RGB = 0x0DE1, 0x1908, 0x1907
GL_TEXTURE_MAG_FILTER, GL_TEXTURE_MIN_FILTER, GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T = 0x2800, 0x2801, 0x2802, 0x2803
GL_LINEAR, GL_NEAREST, GL_LINEAR_MIPMAP_LINEAR, GL_REPEAT, GL_CLAMP_TO_EDGE = 0x2601, 0x2600, 0x2703, 0x2901, 0x812F
GL_GENERATE_MIPMAP = 0x8191
GL_DEPTH_TEST, GL_BLEND, GL_CULL_FACE, GL_STENCIL_TEST, GL_LINE_SMOOTH = 0x0B71, 0x0BE2, 0x0B44, 0x0B90, 0x0B20
GL_POLYGON_OFFSET_LINE = 0x2A02
GL_LEQUAL, GL_ALWAYS, GL_EQUAL, GL_KEEP, GL_INCR = 0x0203, 0x0207, 0x0202, 0x1E00, 0x1E02
GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ZERO = 0x0302, 0x0303, 1, 0
GL_ONE_MINUS_SRC_COLOR = 0x0301
GL_PROJECTION, GL_MODELVIEW = 0x1701, 0x1700
GL_FRONT_AND_BACK, GL_LINE, GL_FILL = 0x0408, 0x1B01, 0x1B02
GL_PACK_ALIGNMENT, GL_UNPACK_ALIGNMENT = 0x0D05, 0x0CF5
GL_VENDOR, GL_RENDERER, GL_VERSION = 0x1F00, 0x1F01, 0x1F02
GL_FRAMEBUFFER, GL_RENDERBUFFER, GL_READ_FRAMEBUFFER, GL_DRAW_FRAMEBUFFER = 0x8D40, 0x8D41, 0x8CA8, 0x8CA9
GL_COLOR_ATTACHMENT0, GL_DEPTH_STENCIL_ATTACHMENT, GL_DEPTH24_STENCIL8, GL_RGBA8 = 0x8CE0, 0x821A, 0x88F0, 0x8058
GL_FRAMEBUFFER_COMPLETE, GL_MAX_SAMPLES = 0x8CD5, 0x8D57
GL_VERTEX_SHADER, GL_FRAGMENT_SHADER = 0x8B31, 0x8B30
GL_COMPILE_STATUS, GL_LINK_STATUS = 0x8B81, 0x8B82
GL_FUNC_ADD, GL_FUNC_REVERSE_SUBTRACT = 0x8006, 0x800B

_VS = b"""
#version 120
varying vec3 N; varying vec3 P; varying vec2 UV;
void main() {
    N = gl_Normal; P = gl_Vertex.xyz; UV = gl_MultiTexCoord0.xy;
    gl_Position = gl_ModelViewProjectionMatrix * gl_Vertex;
}
"""
_FS = b"""
#version 120
varying vec3 N; varying vec3 P; varying vec2 UV;
uniform sampler2D tex; uniform int useTex; uniform vec4 color; uniform vec3 eye;
uniform vec3 keyL; uniform vec3 fillL; uniform vec3 rimC; uniform float shadow; uniform float wire;
void main() {
    vec4 c = useTex == 1 ? texture2D(tex, UV) : color;
    if (c.a < 0.39) discard;
    if (shadow > 0.5) { gl_FragColor = vec4(0.0, 0.0, 0.0, shadow - 0.5); return; }
    if (wire > 0.5) { gl_FragColor = vec4(0.45, 0.83, 0.96, 1.0); return; }
    vec3 v = normalize(eye - P);
    vec3 n = length(N) > 1e-6 ? normalize(N) : v;
    if (dot(n, v) < 0.0) n = -n;   /* two-sided */
    float d = 0.40 + 0.62 * max(dot(n, keyL), 0.0) + 0.22 * max(dot(n, fillL), 0.0);
    vec3 h = normalize(keyL + v);
    float s = pow(max(dot(n, h), 0.0), 28.0) * 0.18;
    float rim = pow(1.0 - max(dot(n, v), 0.0), 3.0) * 0.55;
    gl_FragColor = vec4(c.rgb * d + vec3(s) + rimC * rim, 1.0);
}
"""


class GLError(RuntimeError):
    pass


# ------------------------------------------------------------------ Win32 / WGL
class _PFD(ctypes.Structure):
    _fields_ = [("nSize", W.WORD), ("nVersion", W.WORD), ("dwFlags", W.DWORD), ("iPixelType", ctypes.c_ubyte),
                ("cColorBits", ctypes.c_ubyte), ("cRedBits", ctypes.c_ubyte), ("cRedShift", ctypes.c_ubyte),
                ("cGreenBits", ctypes.c_ubyte), ("cGreenShift", ctypes.c_ubyte), ("cBlueBits", ctypes.c_ubyte),
                ("cBlueShift", ctypes.c_ubyte), ("cAlphaBits", ctypes.c_ubyte), ("cAlphaShift", ctypes.c_ubyte),
                ("cAccumBits", ctypes.c_ubyte), ("cAccumRedBits", ctypes.c_ubyte), ("cAccumGreenBits", ctypes.c_ubyte),
                ("cAccumBlueBits", ctypes.c_ubyte), ("cAccumAlphaBits", ctypes.c_ubyte), ("cDepthBits", ctypes.c_ubyte),
                ("cStencilBits", ctypes.c_ubyte), ("cAuxBuffers", ctypes.c_ubyte), ("iLayerType", ctypes.c_ubyte),
                ("bReserved", ctypes.c_ubyte), ("dwLayerMask", W.DWORD), ("dwVisibleMask", W.DWORD),
                ("dwDamageMask", W.DWORD)]


class _GL:
    """Contexto OpenGL numa janela escondida + as funções que usamos."""

    def __init__(self):
        if sys.platform != "win32":
            raise GLError("A visualização pela GPU só existe no Windows.")
        u32, g32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
        gl = self.dll = ctypes.WinDLL("opengl32")
        u32.CreateWindowExW.restype = W.HWND
        u32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
        u32.GetDC.restype = W.HDC
        u32.GetDC.argtypes = [W.HWND]
        g32.ChoosePixelFormat.argtypes = [W.HDC, ctypes.POINTER(_PFD)]
        g32.SetPixelFormat.argtypes = [W.HDC, ctypes.c_int, ctypes.POINTER(_PFD)]
        gl.wglCreateContext.restype = ctypes.c_void_p
        gl.wglCreateContext.argtypes = [W.HDC]
        gl.wglMakeCurrent.argtypes = [W.HDC, ctypes.c_void_p]
        gl.wglDeleteContext.argtypes = [ctypes.c_void_p]
        gl.wglGetProcAddress.restype = ctypes.c_void_p
        gl.wglGetProcAddress.argtypes = [ctypes.c_char_p]
        self.hwnd = u32.CreateWindowExW(0, "STATIC", "muastudio_gl", 0x80000000, 0, 0, 16, 16, None, None, None, None)
        if not self.hwnd:
            raise GLError("Não consegui criar a janela do OpenGL.")
        self.hdc = u32.GetDC(self.hwnd)
        pfd = _PFD()
        pfd.nSize, pfd.nVersion = ctypes.sizeof(_PFD), 1
        pfd.dwFlags = 0x4 | 0x20 | 0x1  # desenhar na janela, OpenGL, buffer duplo
        pfd.cColorBits, pfd.cAlphaBits, pfd.cDepthBits, pfd.cStencilBits = 32, 8, 24, 8
        fmt = g32.ChoosePixelFormat(self.hdc, ctypes.byref(pfd))
        if not fmt or not g32.SetPixelFormat(self.hdc, fmt, ctypes.byref(pfd)):
            raise GLError("O Windows não ofereceu um formato de pixel com OpenGL.")
        self.ctx = gl.wglCreateContext(self.hdc)
        if not self.ctx:
            raise GLError("Não consegui criar o contexto OpenGL.")
        self.current()
        self._core()
        gl.glGetString.restype = ctypes.c_char_p
        self.vendor = (gl.glGetString(GL_VENDOR) or b"").decode("latin-1")
        self.renderer = (gl.glGetString(GL_RENDERER) or b"").decode("latin-1")
        self.version = (gl.glGetString(GL_VERSION) or b"").decode("latin-1")
        if "gdi generic" in self.renderer.lower():
            raise GLError("Sem driver de vídeo com OpenGL (o Windows só oferece o OpenGL 1.1 por software).")
        self._ext()
        self.prog = self._program(_VS, _FS)
        self.loc = {n: self.glGetUniformLocation(self.prog, n.encode()) for n in
                    ("tex", "useTex", "color", "eye", "keyL", "fillL", "rimC", "shadow", "wire")}
        mx = ctypes.c_int(0)
        self.dll.glGetIntegerv(GL_MAX_SAMPLES, ctypes.byref(mx))
        self.samples = max(0, min(4, mx.value))
        self.fbo = None   # (w, h, fbo multisample, fbo final, renderbuffers)
        self.textures: dict = {}

    def current(self):
        if not self.dll.wglMakeCurrent(self.hdc, self.ctx):
            raise GLError("Não consegui ativar o contexto OpenGL.")

    # ---- funções
    def _core(self):
        gl = self.dll
        f, i, u, p, d = ctypes.c_float, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p, ctypes.c_double
        sig = {"glClearColor": [f] * 4, "glClear": [u], "glEnable": [u], "glDisable": [u], "glViewport": [i] * 4,
               "glMatrixMode": [u], "glLoadMatrixf": [p], "glLoadIdentity": [], "glBlendFunc": [u, u],
               "glDepthMask": [ctypes.c_ubyte], "glDepthFunc": [u], "glEnableClientState": [u],
               "glDisableClientState": [u], "glVertexPointer": [i, u, i, p], "glNormalPointer": [u, i, p],
               "glColorPointer": [i, u, i, p], "glTexCoordPointer": [i, u, i, p], "glDrawElements": [u, i, u, p],
               "glDrawArrays": [u, i, i], "glBindTexture": [u, u], "glGenTextures": [i, p], "glDeleteTextures": [i, p],
               "glTexImage2D": [u, i, i, i, i, i, u, u, p], "glTexParameteri": [u, u, i], "glPixelStorei": [u, i],
               "glReadPixels": [i, i, i, i, u, u, p], "glColor4f": [f] * 4, "glLineWidth": [f],
               "glStencilFunc": [u, i, u], "glStencilOp": [u, u, u], "glClearStencil": [i], "glPolygonMode": [u, u],
               "glGetIntegerv": [u, p], "glFinish": [], "glPolygonOffset": [f, f], "glGetError": []}
        for n, a in sig.items():
            getattr(gl, n).argtypes = a
        for n in sig:
            setattr(self, n, getattr(gl, n))

    def _proc(self, name, res, *args):
        addr = self.dll.wglGetProcAddress(name.encode())
        if not addr or addr in (1, 2, 3, -1, 0xFFFFFFFFFFFFFFFF):
            raise GLError(f"O driver de vídeo não tem {name} (OpenGL 3 é necessário).")
        fn = ctypes.WINFUNCTYPE(res, *args)(addr)
        setattr(self, name, fn)
        return fn

    def _ext(self):
        u, i, p, c = ctypes.c_uint, ctypes.c_int, ctypes.c_void_p, ctypes.c_char_p
        P = self._proc
        for nm, args in (("glGenFramebuffers", [i, p]), ("glGenRenderbuffers", [i, p]), ("glDeleteFramebuffers", [i, p]),
                         ("glDeleteRenderbuffers", [i, p]), ("glBindFramebuffer", [u, u]), ("glBindRenderbuffer", [u, u]),
                         ("glRenderbufferStorage", [u, u, i, i]), ("glRenderbufferStorageMultisample", [u, i, u, i, i]),
                         ("glFramebufferRenderbuffer", [u, u, u, u]),
                         ("glBlitFramebuffer", [i, i, i, i, i, i, i, i, u, u]), ("glShaderSource", [u, i, p, p]),
                         ("glCompileShader", [u]), ("glGetShaderiv", [u, u, p]), ("glGetShaderInfoLog", [u, i, p, c]),
                         ("glAttachShader", [u, u]), ("glLinkProgram", [u]), ("glGetProgramiv", [u, u, p]),
                         ("glGetProgramInfoLog", [u, i, p, c]), ("glUseProgram", [u]), ("glUniform1i", [i, i]),
                         ("glUniform1f", [i, ctypes.c_float]), ("glUniform3f", [i] + [ctypes.c_float] * 3),
                         ("glUniform4f", [i] + [ctypes.c_float] * 4), ("glBlendEquation", [u])):
            P(nm, None, *args)
        P("glCheckFramebufferStatus", u, u)
        P("glCreateShader", u, u)
        P("glCreateProgram", u)
        P("glGetUniformLocation", i, u, c)

    def _program(self, vs, fs):
        def shader(kind, src):
            s = self.glCreateShader(kind)
            buf = ctypes.c_char_p(src)
            self.glShaderSource(s, 1, ctypes.byref(buf), None)
            self.glCompileShader(s)
            ok = ctypes.c_int(0)
            self.glGetShaderiv(s, GL_COMPILE_STATUS, ctypes.byref(ok))
            if not ok.value:
                log = ctypes.create_string_buffer(2048)
                self.glGetShaderInfoLog(s, 2048, None, log)
                raise GLError("Shader não compilou: " + log.value.decode("latin-1", "replace"))
            return s
        pr = self.glCreateProgram()
        self.glAttachShader(pr, shader(GL_VERTEX_SHADER, vs))
        self.glAttachShader(pr, shader(GL_FRAGMENT_SHADER, fs))
        self.glLinkProgram(pr)
        ok = ctypes.c_int(0)
        self.glGetProgramiv(pr, GL_LINK_STATUS, ctypes.byref(ok))
        if not ok.value:
            log = ctypes.create_string_buffer(2048)
            self.glGetProgramInfoLog(pr, 2048, None, log)
            raise GLError("Shader não ligou: " + log.value.decode("latin-1", "replace"))
        return pr

    # ---- framebuffer
    def target(self, w, h):
        if self.fbo and self.fbo[0] == w and self.fbo[1] == h:
            return
        if self.fbo:
            _, _, fa, fb, rbs = self.fbo
            ids = (ctypes.c_uint * 2)(fa, fb)
            self.glDeleteFramebuffers(2, ids)
            arr = (ctypes.c_uint * len(rbs))(*rbs)
            self.glDeleteRenderbuffers(len(rbs), arr)
        rb = (ctypes.c_uint * 3)()
        self.glGenRenderbuffers(3, rb)
        fb = (ctypes.c_uint * 2)()
        self.glGenFramebuffers(2, fb)
        ms = self.samples
        # multisample: cor + profundidade/estêncil
        self.glBindFramebuffer(GL_FRAMEBUFFER, fb[0])
        for k, fmt, att in ((0, GL_RGBA8, GL_COLOR_ATTACHMENT0), (1, GL_DEPTH24_STENCIL8, GL_DEPTH_STENCIL_ATTACHMENT)):
            self.glBindRenderbuffer(GL_RENDERBUFFER, rb[k])
            if ms:
                self.glRenderbufferStorageMultisample(GL_RENDERBUFFER, ms, fmt, w, h)
            else:
                self.glRenderbufferStorage(GL_RENDERBUFFER, fmt, w, h)
            self.glFramebufferRenderbuffer(GL_FRAMEBUFFER, att, GL_RENDERBUFFER, rb[k])
        if self.glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE:
            raise GLError("O framebuffer fora da tela não ficou completo.")
        # final (sem multisample) para ler os pixels
        self.glBindFramebuffer(GL_FRAMEBUFFER, fb[1])
        self.glBindRenderbuffer(GL_RENDERBUFFER, rb[2])
        self.glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA8, w, h)
        self.glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_RENDERBUFFER, rb[2])
        if self.glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE:
            raise GLError("O framebuffer de leitura não ficou completo.")
        self.fbo = (w, h, fb[0], fb[1], list(rb))

    def read(self, w, h) -> np.ndarray:
        _, _, fa, fb, _ = self.fbo
        self.glBindFramebuffer(GL_READ_FRAMEBUFFER, fa)
        self.glBindFramebuffer(GL_DRAW_FRAMEBUFFER, fb)
        self.glBlitFramebuffer(0, 0, w, h, 0, 0, w, h, GL_COLOR_BUFFER_BIT, GL_NEAREST)
        self.glBindFramebuffer(GL_FRAMEBUFFER, fb)
        self.glPixelStorei(GL_PACK_ALIGNMENT, 1)
        buf = np.empty((h, w, 3), np.uint8)
        self.glReadPixels(0, 0, w, h, GL_RGB, GL_UNSIGNED_BYTE, buf.ctypes.data)
        return buf[::-1]

    # ---- texturas
    def texture(self, arr: np.ndarray, repeat=True) -> int:
        key = id(arr)
        hit = self.textures.get(key)
        if hit is not None and hit[1] is arr:
            return hit[0]
        a = arr
        if a.dtype != np.uint8:
            a = (np.clip(a, 0, 1) * 255).astype(np.uint8)
        if a.ndim == 2:
            a = np.dstack([a, a, a, np.full_like(a, 255)])
        if a.shape[2] == 3:
            a = np.dstack([a, np.full(a.shape[:2], 255, np.uint8)])
        a = np.ascontiguousarray(a)
        tid = ctypes.c_uint(0)
        self.glGenTextures(1, ctypes.byref(tid))
        self.glBindTexture(GL_TEXTURE_2D, tid.value)
        self.glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        wrap = GL_REPEAT if repeat else GL_CLAMP_TO_EDGE
        self.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, wrap)
        self.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, wrap)
        self.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
        self.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR)
        self.glTexParameteri(GL_TEXTURE_2D, GL_GENERATE_MIPMAP, 1)
        self.glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, a.shape[1], a.shape[0], 0, GL_RGBA, GL_UNSIGNED_BYTE, a.ctypes.data)
        if len(self.textures) > 600:  # não acumula para sempre (troca de personagem várias vezes)
            old = list(self.textures.values())
            ids = (ctypes.c_uint * len(old))(*[o[0] for o in old])
            self.glDeleteTextures(len(old), ids)
            self.textures.clear()
        self.textures[key] = (tid.value, arr)  # guarda o array: o id() não pode ser reaproveitado
        return tid.value


_STATE = {"gl": None, "err": None}


def context():
    if _STATE["gl"] is None and _STATE["err"] is None:
        try:
            _STATE["gl"] = _GL()
        except Exception as e:  # noqa: BLE001
            _STATE["err"] = str(e) or e.__class__.__name__
    if _STATE["gl"] is None:
        raise GLError(_STATE["err"])
    _STATE["gl"].current()
    return _STATE["gl"]


def available() -> tuple[bool, str]:
    """(funciona?, nome da placa ou o motivo de não funcionar)."""
    try:
        g = context()
        return True, g.renderer
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def fail(msg: str):
    """Marca a GPU como indisponível nesta sessão (depois de um erro no meio do desenho)."""
    _STATE["gl"], _STATE["err"] = None, msg
    _STATE["draw_err"] = True


def retry():
    """Ligar de novo nos Ajustes: se a falha foi no desenho (e não ao abrir a placa), tenta outra vez."""
    if _STATE.get("draw_err"):
        _STATE["err"], _STATE["draw_err"] = None, False


# ------------------------------------------------------------------ desenho
def _mat(M):
    return np.ascontiguousarray(np.asarray(M, np.float32).T)  # OpenGL lê por coluna


def _ptr(a):
    return a.ctypes.data


def camera(center, radius, w, h, yaw, pitch, zoom, front_yaw=0.0, shake=0.0):
    """Mesma órbita do renderizador da CPU (yaw/pitch/zoom), mas com perspectiva."""
    zoom = max(0.25, min(12.0, zoom))
    ya, pi = math.radians(yaw + front_yaw), math.radians(pitch)
    a, b, c, d = math.cos(ya), math.sin(ya), math.cos(pi), math.sin(pi)
    right = np.array([a, -b, 0.0])
    fwd = np.array([b * c, a * c, d])
    up = np.array([-b * d, -a * d, c])
    fov = math.radians(32.0)
    aspect = w / max(h, 1)
    fit = radius / math.sin(fov / 2) / zoom
    if aspect < 1:
        fit /= max(aspect, 0.3)
    target = np.asarray(center, np.float64)
    if shake > 0.01:
        target = target + right * math.sin(shake * 97) * radius * 0.02 * min(shake, 2) + up * math.cos(shake * 71) * radius * 0.015 * min(shake, 2)
    eye = target - fwd * fit
    V = np.eye(4)
    V[0, :3], V[1, :3], V[2, :3] = right, up, -fwd
    V[:3, 3] = -V[:3, :3] @ eye
    near, far = max(fit * 0.02, 0.1), fit * 30
    f = 1 / math.tan(fov / 2)
    P = np.zeros((4, 4))
    P[0, 0], P[1, 1] = f / aspect, f
    P[2, 2], P[2, 3] = (far + near) / (near - far), 2 * far * near / (near - far)
    P[3, 2] = -1
    return eye, right, up, fwd, V, P


class ScreenCam:
    """Projeção igual à do draw() (mesmo centro, raio, órbita): project(pontos) -> (x, y, profundidade).
    Profundidade maior = mais perto da câmera (mesma convenção do render.Camera da CPU)."""

    def __init__(self, prep, w, h, yaw=0.0, pitch=0.0, zoom=1.0):
        w, h = max(int(w), 16), max(int(h), 16)
        self.w, self.h = w, h
        _, _, _, self.fwd, V, P = camera(np.asarray(prep.center, np.float64), prep.radius, w, h, yaw, pitch, zoom,
                                         prep.model.front_yaw)
        self.M = P @ V

    def project(self, pts):
        pts = np.atleast_2d(np.asarray(pts, np.float64))
        q = np.c_[pts, np.ones(len(pts))] @ self.M.T
        wq = np.where(np.abs(q[:, 3]) < 1e-9, 1e-9, q[:, 3])
        sx = (q[:, 0] / wq * 0.5 + 0.5) * self.w
        sy = (1 - (q[:, 1] / wq * 0.5 + 0.5)) * self.h
        return sx, sy, -q[:, 3]


def _normals(pos, tris):
    n = np.zeros_like(pos)
    if not len(tris):
        return n
    p0, p1, p2 = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    m = len(pos)
    for k in range(3):
        idx = tris[:, k]
        for c in range(3):
            n[:, c] += np.bincount(idx, fn[:, c], minlength=m)
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.maximum(ln, 1e-9)


_SPRITES: dict = {}


def _sprite_tex(tex):
    """Textura do efeito com a borda arredondada (como a CPU faz), em uint8."""
    key = id(tex)
    hit = _SPRITES.get(key)
    if hit is not None and hit[0] is tex:
        return hit[1]
    from . import fx
    a = np.asarray(tex, np.float64).copy()
    h, w = a.shape[:2]
    if fx.needs_fade(tex):  # só arredonda quando a borda quadrada da textura apareceria
        y, x = np.mgrid[-1:1:complex(0, h), -1:1:complex(0, w)]
        a[:, :, 3] *= np.clip((1.0 - np.sqrt(x * x + y * y)) * 2.5, 0, 1)
    out = (np.clip(a, 0, 1) * 255).astype(np.uint8)
    if len(_SPRITES) > 500:
        _SPRITES.clear()
    _SPRITES[key] = (tex, out)
    return out


def _hex_rgb(c):
    if isinstance(c, str):
        c = c.lstrip("#")
        return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(v / 255 for v in c[:3])


def draw(prep, w, h, yaw=0.0, pitch=0.0, zoom=1.0, bg=(22, 27, 32), floor_z=None, parts=(), shake=0.0, flash=None,
         textured=True, wire=False, accent=(59, 130, 246), floor=True, lines=None) -> Image.Image:
    """Desenha um render.Prepared (e partículas do fx.py) e devolve a imagem.
    lines = [(a, b, (r, g, b) 0..255), ...]: segmentos 3D por cima (o que fica atrás do modelo some)."""
    g = context()
    w, h = max(int(w), 16), max(int(h), 16)
    g.target(w, h)
    g.glBindFramebuffer(GL_FRAMEBUFFER, g.fbo[2])
    g.glViewport(0, 0, w, h)
    m = prep.model
    center = np.asarray(prep.center, np.float64)
    eye, right, up, fwd, V, P = camera(center, prep.radius, w, h, yaw, pitch, zoom, m.front_yaw, shake)
    bgc = _hex_rgb(bg)
    acc = _hex_rgb(accent)
    g.glClearColor(*bgc, 1.0)
    g.glClearStencil(0)
    g.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT)
    g.glUseProgram(0)
    g.glDisable(GL_CULL_FACE)

    # ---- fundo: degradê (mais claro embaixo, puxando para a cor de destaque)
    g.glDisable(GL_DEPTH_TEST)
    g.glMatrixMode(GL_PROJECTION)
    g.glLoadIdentity()
    g.glMatrixMode(GL_MODELVIEW)
    g.glLoadIdentity()
    top = np.array(bgc) * 0.65
    bot = np.array(bgc) * 0.85 + np.array(acc) * 0.16
    quad = np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]], np.float32)
    cols = np.array([list(bot) + [1], list(bot) + [1], list(top) + [1], list(top) + [1]], np.float32)
    _draw_arrays(g, GL_QUADS, quad, cols)

    g.glMatrixMode(GL_PROJECTION)
    g.glLoadMatrixf(_ptr(_mat(P)))
    g.glMatrixMode(GL_MODELVIEW)
    g.glLoadMatrixf(_ptr(_mat(V)))
    g.glEnable(GL_DEPTH_TEST)
    g.glDepthFunc(GL_LEQUAL)
    g.glEnable(GL_BLEND)
    g.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    pos = (prep.pos + center).astype(np.float32)
    tris = prep.tris
    fz = float(floor_z) if floor_z is not None else float(pos[:, 2].min()) if len(pos) else 0.0
    R = prep.radius
    # ---- chão: brilho redondo + grade que some com a distância
    if floor:
        g.glDepthMask(0)
        n = 48
        ring = [[center[0], center[1], fz]] + [[center[0] + math.cos(2 * math.pi * k / n) * R * 3.2,
                                                center[1] + math.sin(2 * math.pi * k / n) * R * 3.2, fz] for k in range(n + 1)]
        rc = [list(np.array(acc) * 0.9) + [0.22]] + [list(acc) + [0.0]] * (n + 1)
        _draw_arrays(g, GL_TRIANGLE_FAN, np.array(ring, np.float32), np.array(rc, np.float32))
        step = _nice(R * 0.35)
        ext = R * 4.0
        cx0, cy0 = math.floor(center[0] / step) * step, math.floor(center[1] / step) * step
        grid, lcol = [], []  # não reusar 'lines' (é o parâmetro das linhas de referência)
        k0 = int(ext / step)
        gc = np.array(bgc) * 0.4 + np.array(acc) * 0.6
        for k in range(-k0, k0 + 1):
            for axis in (0, 1):
                segs = 16
                for s in range(segs):
                    t0 = -ext + 2 * ext * s / segs
                    t1 = -ext + 2 * ext * (s + 1) / segs
                    for tt in (t0, t1):
                        if axis == 0:
                            q = (cx0 + k * step, cy0 + tt, fz)
                        else:
                            q = (cx0 + tt, cy0 + k * step, fz)
                        dist = math.hypot(q[0] - center[0], q[1] - center[1]) / ext
                        grid.append(q)
                        lcol.append(list(gc) + [0.55 * max(0.0, 1 - dist) ** 1.5])
        g.glLineWidth(1.0)
        _draw_arrays(g, GL_LINES, np.array(grid, np.float32), np.array(lcol, np.float32))
        g.glDepthMask(1)

    # ---- personagem
    nrm = _normals(pos.astype(np.float64), tris).astype(np.float32)
    uv = prep.uv.astype(np.float32)
    meshes = prep.mesh_of
    groups = []
    if len(meshes):
        cuts = np.nonzero(np.diff(meshes))[0] + 1
        starts = np.concatenate([[0], cuts])
        ends = np.concatenate([cuts, [len(meshes)]])
        for s, e in zip(starts, ends):
            groups.append((int(meshes[s]), np.ascontiguousarray(tris[s:e].astype(np.uint32))))
    g.glUseProgram(g.prog)
    L = g.loc
    key = right * 0.5 - fwd * 0.55 + up * 0.75
    key /= np.linalg.norm(key)
    fill = -right * 0.7 - fwd * 0.3 + up * 0.1
    fill /= np.linalg.norm(fill)
    g.glUniform3f(L["eye"], *eye)
    g.glUniform3f(L["keyL"], *key)
    g.glUniform3f(L["fillL"], *fill)
    g.glUniform3f(L["rimC"], *(np.array(acc) * 0.55 + 0.25))
    g.glUniform1i(L["tex"], 0)
    g.glUniform1f(L["wire"], 0.0)

    def mesh_pass(vertices, shadow=0.0):
        g.glUniform1f(L["shadow"], shadow)
        g.glEnableClientState(GL_VERTEX_ARRAY)
        g.glEnableClientState(GL_NORMAL_ARRAY)
        g.glEnableClientState(GL_TEXTURE_COORD_ARRAY)
        g.glVertexPointer(3, GL_FLOAT, 0, _ptr(vertices))
        g.glNormalPointer(GL_FLOAT, 0, _ptr(nrm))
        g.glTexCoordPointer(2, GL_FLOAT, 0, _ptr(uv))
        for mi, idx in groups:
            mesh = m.meshes[mi]
            if textured and mesh.tex is not None:
                g.glEnable(GL_TEXTURE_2D)
                g.glBindTexture(GL_TEXTURE_2D, g.texture(mesh.tex))
                g.glUniform1i(L["useTex"], 1)
            else:
                g.glUniform1i(L["useTex"], 0)
                c = mesh.color
                g.glUniform4f(L["color"], c[0] / 255, c[1] / 255, c[2] / 255, 1.0)
            g.glDrawElements(GL_TRIANGLES, idx.size, GL_UNSIGNED_INT, _ptr(idx))
        g.glDisableClientState(GL_NORMAL_ARRAY)
        g.glDisableClientState(GL_TEXTURE_COORD_ARRAY)
        g.glDisableClientState(GL_VERTEX_ARRAY)

    if floor and len(pos):  # sombra projetada no chão (estêncil: cada pixel escurece uma vez só)
        Ld = np.array([0.35, 0.25, -1.0])
        sp = pos.astype(np.float64)
        sp = sp - Ld[None, :] * ((sp[:, 2] - fz) / Ld[2])[:, None]
        sp[:, 2] = fz + R * 0.002
        sp = sp.astype(np.float32)
        g.glEnable(GL_STENCIL_TEST)
        g.glStencilFunc(GL_EQUAL, 0, 0xFF)
        g.glStencilOp(GL_KEEP, GL_KEEP, GL_INCR)
        g.glDepthMask(0)
        mesh_pass(sp, 0.5 + 0.42)
        g.glDepthMask(1)
        g.glDisable(GL_STENCIL_TEST)
    g.glDisable(GL_BLEND)
    mesh_pass(pos)
    if wire:
        g.glEnable(GL_POLYGON_OFFSET_LINE)
        g.glPolygonOffset(-1.0, -1.0)
        g.glPolygonMode(GL_FRONT_AND_BACK, GL_LINE)
        g.glUniform1f(L["wire"], 1.0)
        mesh_pass(pos)
        g.glUniform1f(L["wire"], 0.0)
        g.glPolygonMode(GL_FRONT_AND_BACK, GL_FILL)
        g.glDisable(GL_POLYGON_OFFSET_LINE)
    g.glUseProgram(0)
    g.glDisable(GL_TEXTURE_2D)

    # ---- linhas de referência (grade do chão, eixos, régua)
    if lines:
        g.glEnable(GL_BLEND)
        g.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        g.glLineWidth(1.0)
        lv = np.array([[a, b] for a, b, _ in lines], np.float32).reshape(-1, 3)
        lc = np.repeat(np.array([list(np.asarray(c, np.float64) / 255.0) + [1.0] for _, _, c in lines], np.float32), 2, 0)
        _draw_arrays(g, GL_LINES, lv, lc)

    # ---- partículas (sprites virados para a câmera)
    if parts and any(getattr(p, "strip", None) is not None for p in parts):
        from . import fx
        parts = fx.expand_strips(parts, fwd)
    if parts:
        g.glEnable(GL_BLEND)
        g.glDepthMask(0)
        g.glEnable(GL_TEXTURE_2D)
        P_ = np.array([p.pos for p in parts], np.float64)
        depth = (P_ - eye) @ fwd
        order = np.argsort(-depth)  # longe -> perto (importa para alpha)
        batches: dict = {}
        for i in order.tolist():
            p = parts[i]
            if p.a <= 0.003 and p.blend != "additive":  # no aditivo do jogo o alfa não entra
                continue
            k = (id(p.tex), p.blend, p.quad is not None)
            b = batches.get(k)
            if b is None:
                b = batches[k] = (p.tex, p.blend, [], p.quad is not None)
            b[2].append(i)
        corners = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]], np.float64)
        tuv = np.array([[0, 1], [1, 1], [1, 0], [0, 0]], np.float32)
        for tex, blend, idx, is_quad in batches.values():
            ii = np.array(idx)
            rgb = np.array([parts[i].rgb for i in idx], np.float64)
            al = np.array([parts[i].a for i in idx], np.float64)
            if is_quad:  # placas no mundo (anéis, placas orientadas): cantos e uv prontos
                vv = np.array([parts[i].quad for i in idx], np.float64)
                uvq = np.array([parts[i].uv for i in idx], np.float32).reshape(-1, 2)
            else:  # sprites virados para a câmera, girados na tela
                cen = P_[ii]
                half = np.array([max(parts[i].size, 0.01) * 0.5 for i in idx])
                rot = np.array([parts[i].rot or 0.0 for i in idx])
                cs, sn = np.cos(rot)[:, None], np.sin(rot)[:, None]
                cx = corners[None, :, 0] * cs - corners[None, :, 1] * sn
                cy = corners[None, :, 0] * sn + corners[None, :, 1] * cs
                vv = cen[:, None, :] + (cx[:, :, None] * right[None, None, :] + cy[:, :, None] * up[None, None, :]) * half[:, None, None]
            col = np.concatenate([np.clip(rgb, 0, 1), np.clip(al, 0, 1)[:, None]], 1)
            col = np.repeat(col[:, None, :], 4, 1)
            sub = False  # fatores do jogo (0x654bf0)
            if blend == "additive":
                g.glBlendFunc(GL_ONE, GL_ONE)
            elif blend == "alphaadditive":
                g.glBlendFunc(GL_SRC_ALPHA, GL_ONE)
            elif blend == "subtractive":
                g.glBlendFunc(GL_ZERO, GL_ONE_MINUS_SRC_COLOR)
            elif blend == "source":
                g.glBlendFunc(GL_ONE, GL_ZERO)
            else:
                g.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
            if is_quad:
                g.glBindTexture(GL_TEXTURE_2D, g.texture(tex, repeat=True))
                uvs = np.ascontiguousarray(uvq)
            else:
                g.glBindTexture(GL_TEXTURE_2D, g.texture(_sprite_tex(tex), repeat=False))
                uvs = np.ascontiguousarray(np.tile(tuv, (len(idx), 1)))
            _draw_arrays(g, GL_QUADS, vv.reshape(-1, 3).astype(np.float32), col.reshape(-1, 4).astype(np.float32), uvs)
            if sub:
                g.glBlendEquation(GL_FUNC_ADD)
        g.glDisable(GL_TEXTURE_2D)
        g.glDepthMask(1)
    # ---- flash de tela
    if flash is not None:
        g.glDisable(GL_DEPTH_TEST)
        g.glEnable(GL_BLEND)
        g.glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        g.glMatrixMode(GL_PROJECTION)
        g.glLoadIdentity()
        g.glMatrixMode(GL_MODELVIEW)
        g.glLoadIdentity()
        fc = [float(flash[0]), float(flash[1]), float(flash[2]), float(flash[3]) * 0.5]
        _draw_arrays(g, GL_QUADS, quad, np.array([fc] * 4, np.float32))
    g.glDisable(GL_BLEND)
    g.glFinish()
    return Image.fromarray(np.ascontiguousarray(g.read(w, h)))


def _draw_arrays(g, mode, verts, cols=None, uvs=None):
    verts = np.ascontiguousarray(verts, np.float32)
    g.glEnableClientState(GL_VERTEX_ARRAY)
    g.glVertexPointer(3, GL_FLOAT, 0, _ptr(verts))
    if cols is not None:
        cols = np.ascontiguousarray(cols, np.float32)
        g.glEnableClientState(GL_COLOR_ARRAY)
        g.glColorPointer(4, GL_FLOAT, 0, _ptr(cols))
    if uvs is not None:
        uvs = np.ascontiguousarray(uvs, np.float32)
        g.glEnableClientState(GL_TEXTURE_COORD_ARRAY)
        g.glTexCoordPointer(2, GL_FLOAT, 0, _ptr(uvs))
    g.glDrawArrays(mode, 0, len(verts))
    g.glDisableClientState(GL_VERTEX_ARRAY)
    if cols is not None:
        g.glDisableClientState(GL_COLOR_ARRAY)
        g.glColor4f(1, 1, 1, 1)
    if uvs is not None:
        g.glDisableClientState(GL_TEXTURE_COORD_ARRAY)


def _nice(x):
    """Passo 'redondo' para a grade (1, 2, 5 x 10^n)."""
    if x <= 0:
        return 1.0
    e = 10 ** math.floor(math.log10(x))
    for k in (1, 2, 5, 10):
        if x <= k * e:
            return k * e
    return 10 * e
