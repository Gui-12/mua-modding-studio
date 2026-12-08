"""Vídeos do jogo (movies/): catálogo, legendas, conversão e ligação com o FilmCraft. Sem tkinter.

Onde ficam (conferido 2026-12-02):
  movies/ntsc/eng/<1ª letra>/<2ª letra>/<nome>.sfd   vídeo Sofdec (MPEG-1 + ADX), ver sofdec.py
  movies/<nome>.engb / .itab / .xmlb                 legendas: SubTitles { item { time, life, text } }
                                                     (.engb = inglês, o jogo em inglês lê esse; .itab = italiano;
                                                     .xmlb = chaves de tradução)
  scripts                                            startMovie("mb01", "afterMovie")
Conversões com o ffmpeg do pacote imageio_ffmpeg (já instalado). Edição no FilmCraft (tools/FilmCraft/app).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time

import xmlb
from xmlb import Node

from . import sofdec

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(HERE)
WORK = os.path.join(STUDIO, "cache", "videos")
FILMCRAFT_DIR = os.path.join(os.path.dirname(STUDIO), "FilmCraft", "app")
GROUPS = [("cine", "Cinemáticas dos atos"), ("e", "Finais (epílogos por ato e escolhas)"), ("i", "Abertura e logos"),
          ("mb", "Briefings"), ("", "Outros")]
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW, **kw)


# ------------------------------------------------------------------ catálogo
def movies_root(proj) -> str:
    return os.path.join(proj.root, "movies")


def sfd_path(proj, name: str) -> str:
    n = name.lower()
    return os.path.join(movies_root(proj), "ntsc", "eng", n[0], n[1], n + ".sfd")


def group_of(name: str) -> str:
    n = name.lower()
    if n.startswith("cine"):
        return "cine"
    if n.startswith("mb"):
        return "mb"
    if n[:1] in ("e", "i") and n[1:2].isdigit():
        return n[0]
    return ""


def scripts_calling(proj) -> dict[str, list[str]]:
    """{nome do vídeo: [scripts que chamam startMovie]}."""
    out: dict[str, list[str]] = {}
    base = os.path.join(proj.root, "scripts")
    rx = re.compile(r"""startMovie\(\s*["']([^"']+)["']""")
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if not f.lower().endswith(".py"):
                continue
            p = os.path.join(dirpath, f)
            try:
                with open(p, "rb") as fh:
                    t = fh.read().decode("latin-1")
            except OSError:
                continue
            for m in rx.finditer(t):
                out.setdefault(m.group(1).lower(), []).append(os.path.relpath(p, base).replace("\\", "/"))
    return out


def catalog(proj) -> list[dict]:
    calls = scripts_calling(proj)
    out = []
    base = os.path.join(movies_root(proj), "ntsc", "eng")
    for dirpath, _d, files in os.walk(base):
        for f in files:
            if not f.lower().endswith(".sfd"):
                continue
            name = f[:-4].lower()
            p = os.path.join(dirpath, f)
            try:
                inf = sofdec.info(p)
            except Exception:  # noqa: BLE001
                inf = {}
            sub = subtitle_path(proj, name)
            out.append({"name": name, "path": p, "group": group_of(name), "size": os.path.getsize(p), "info": inf,
                        "subs": sub, "calls": calls.get(name, [])})
    out.sort(key=lambda d: d["name"])
    return out


# ------------------------------------------------------------------ legendas
def subtitle_path(proj, name: str, ext: str = "engb") -> str | None:
    base = movies_root(proj)
    try:
        for f in os.listdir(base):
            if f.lower() == f"{name.lower()}.{ext}":
                return os.path.join(base, f)
    except OSError:
        pass
    return None


def read_subs(path: str | None) -> list[dict]:
    if not path or not os.path.isfile(path):
        return []
    r = xmlb.load_file(path)
    out = []
    for it in r.children:
        if it.name != "item":
            continue
        try:
            out.append({"time": float(it.get("time") or 0), "life": float(it.get("life") or 0),
                        "text": it.get("text") or ""})
        except ValueError:
            pass
    return out


def subs_node(items: list[dict]) -> Node:
    ch = []
    for it in sorted(items, key=lambda x: x["time"]):
        ch.append(Node("item", [["life", f"{round(it['life'], 2):g}"], ["text", it["text"]],
                                ["time", f"{round(it['time'], 2):g}"]]))
    return Node("SubTitles", [], ch)


def _srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def to_srt(items: list[dict], max_end: float | None = None) -> str:
    """SRT. Cada legenda termina no máximo quando começa a seguinte (no jogo a nova substitui a anterior; alguns
    arquivos têm 'life' enorme, ex.: mb02 'Any questions?' 76 s + 77 s) e no fim do vídeo (max_end)."""
    its = sorted(items, key=lambda x: x["time"])
    L = []
    for i, it in enumerate(its, 1):
        end = it["time"] + it["life"]
        if i < len(its):
            end = min(end, its[i]["time"])
        if max_end:
            end = min(end, max_end)
        end = max(end, it["time"] + 0.1)
        L += [str(i), f"{_srt_time(it['time'])} --> {_srt_time(end)}", it["text"], ""]
    return "\n".join(L) + "\n"


def from_srt(text: str) -> list[dict]:
    out = []
    rx = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)")
    for block in re.split(r"\r?\n\s*\r?\n", text.strip()):
        lines = [x for x in block.splitlines() if x.strip()]
        for i, ln in enumerate(lines):
            m = rx.search(ln)
            if m:
                g = [int(x) for x in m.groups()]
                a = g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000
                b = g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000
                txt = " ".join(x.strip() for x in lines[i + 1:])
                txt = re.sub(r"<[^>]+>", "", txt).replace(";", ",")  # ';' fecha atributo no XMLB
                if txt:
                    out.append({"time": round(a, 2), "life": round(max(0.1, b - a), 2), "text": txt})
                break
    return out


# ------------------------------------------------------------------ conversões
def thumb(path: str, at: float = 3.0, width: int = 256):
    """PIL.Image de um quadro do vídeo (cache em cache/videos/thumbs)."""
    from PIL import Image
    st = os.stat(path)
    key = re.sub(r"[^a-z0-9]", "_", os.path.basename(path).lower())
    cp = os.path.join(WORK, "thumbs", f"{key}_{int(st.st_mtime)}_{st.st_size}_{width}.png")
    if not os.path.isfile(cp):
        os.makedirs(os.path.dirname(cp), exist_ok=True)
        # -ss DEPOIS do -i: decodifica desde o começo (pular direto num .sfd cai fora de quadro-chave e sai borrado)
        r = run([ffmpeg(), "-v", "error", "-y", "-i", path, "-ss", f"{at:g}", "-frames:v", "1", "-vf",
                 f"scale={width}:-2", cp])
        if not os.path.isfile(cp):  # vídeo curto: pega o 1º quadro
            run([ffmpeg(), "-v", "error", "-y", "-i", path, "-frames:v", "1", "-vf", f"scale={width}:-2", cp])
    return Image.open(cp)


def to_mp4(sfd: str, out_mp4: str, crf: int = 12) -> str:
    """.sfd -> MP4 (H.264 + AAC) para editar ou assistir.
    setsar=1: os .sfd do jogo dizem ter pixel 200:219 (não quadrado); sem isso o FilmCraft mostra o vídeo
    achatado (1,62 em vez de 16:9) e é preciso reescalar, o que borra. O jogo mostra o quadro inteiro na tela."""
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    # taxa CONSTANTE exata: as marcas de tempo da CRI (3006 tiques + correções) dão 29,95 fps "médios" e o editor
    # duplica quadros para chegar a 29,97 (o vídeo volta com quadros a mais)
    fps = sofdec.info(sfd).get("fps", 29.97) if sfd.lower().endswith(".sfd") else 29.97
    rate = "30000/1001" if abs(fps - 29.97) < 0.01 else f"{fps:g}"
    r = run([ffmpeg(), "-v", "error", "-y", "-i", sfd, "-vf", "setsar=1", "-fps_mode", "cfr", "-r", rate,
             "-c:v", "libx264", "-crf", str(crf),
             "-preset", "medium", "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k",
             "-movflags", "+faststart", out_mp4])
    if r.returncode or not os.path.isfile(out_mp4):
        raise RuntimeError("ffmpeg não converteu: " + r.stderr.decode("utf-8", "replace")[-400:])
    return out_mp4


def duration(path: str) -> float:
    r = run([ffmpeg(), "-i", path])
    m = re.search(rb"Duration: (\d+):(\d+):(\d+\.\d+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


def build_sfd(src_video: str, template_sfd: str, kbps: int = 3000, progress=None) -> bytes:
    """Qualquer vídeo (MP4, MOV...) -> bytes de um .sfd no mesmo tamanho/fps/áudio do vídeo do jogo que ele substitui."""
    inf = sofdec.info(template_sfd)
    w, h = inf.get("w", 768), inf.get("h", 432)
    fps = inf.get("fps", 29.97)
    rate, ch = inf.get("rate", 44100), inf.get("channels", 2)
    rate_s = "30000/1001" if abs(fps - 29.97) < 0.01 else f"{fps:g}"
    tmp = os.path.join(WORK, "_build")
    os.makedirs(tmp, exist_ok=True)
    m1v, adx = os.path.join(tmp, "v.m1v"), os.path.join(tmp, "a.adx")
    for p in (m1v, adx):
        if os.path.isfile(p):
            os.remove(p)
    if progress:
        progress("Codificando o vídeo em MPEG-1...")
    # o pixel do arquivo de origem é respeitado (setsar antes da escala) e a escala usa Lanczos (menos borrão)
    vf = (f"scale=iw*sar:ih,setsar=1,scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    r = run([ffmpeg(), "-v", "error", "-y", "-i", src_video, "-an", "-vf", vf, "-r", rate_s, "-c:v", "mpeg1video",
             "-g", "15", "-bf", "4", "-b:v", f"{kbps}k", "-maxrate", f"{kbps * 2}k", "-bufsize", "917504",
             "-mbd", "rd", "-trellis", "2", "-cmp", "2", "-subcmp", "2", "-f", "mpeg1video", m1v])
    if r.returncode or not os.path.isfile(m1v):
        raise RuntimeError("ffmpeg (vídeo): " + r.stderr.decode("utf-8", "replace")[-400:])
    if progress:
        progress("Codificando o áudio em ADX...")
    r = run([ffmpeg(), "-v", "error", "-y", "-i", src_video, "-vn", "-ar", str(rate), "-ac", str(ch),
             "-c:a", "adpcm_adx", "-f", "adx", adx])
    if r.returncode or not os.path.isfile(adx):  # vídeo sem som: silêncio do mesmo tamanho
        dur = duration(src_video) or 1.0
        r = run([ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", f"anullsrc=r={rate}:cl={'mono' if ch == 1 else 'stereo'}",
                 "-t", f"{dur:.3f}", "-c:a", "adpcm_adx", "-f", "adx", adx])
    if progress:
        progress("Montando o .sfd...")
    with open(m1v, "rb") as f1, open(adx, "rb") as f2, open(template_sfd, "rb") as f3:
        data = sofdec.mux(f1.read(), f2.read(), f3.read(), fps, rate, ch)
    return data


def verify_sfd(path: str) -> dict:
    """Confere com o ffmpeg: decodifica tudo? quantos quadros e segundos?"""
    r = run([ffmpeg(), "-v", "error", "-i", path, "-f", "null", "-"])
    errs = [x for x in r.stderr.decode("utf-8", "replace").splitlines() if "non monotonically" not in x and x.strip()]
    return {"ok": r.returncode == 0 and not errs, "errors": errs[:5], "seconds": duration(path)}


# ------------------------------------------------------------------ FilmCraft
def filmcraft_exe() -> str | None:
    p = os.path.join(FILMCRAFT_DIR, "filmcraft.exe")
    return p if os.path.isfile(p) else None


def filmcraft_cli() -> str | None:
    p = os.path.join(FILMCRAFT_DIR, "filmcraft-cli.exe")
    return p if os.path.isfile(p) else None


def work_dir(name: str) -> str:
    d = os.path.join(WORK, name.lower())
    os.makedirs(d, exist_ok=True)
    return d


def _cli(cmds: list[dict], timeout: int = 1800) -> list[dict]:
    cli = filmcraft_cli()
    if not cli:
        raise FileNotFoundError("FilmCraft não está em tools/FilmCraft/app")
    sp = os.path.join(WORK, "_filmcraft.jsonl")
    os.makedirs(WORK, exist_ok=True)
    with open(sp, "w", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(c) for c in cmds))
    r = run([cli, "run", sp], timeout=timeout)
    out = []
    for ln in r.stdout.decode("utf-8", "replace").splitlines():
        try:
            out.append(json.loads(ln))
        except ValueError:
            pass
    bad = [x for x in out if not x.get("ok")]
    if bad or r.returncode:
        raise RuntimeError("FilmCraft: " + (json.dumps(bad[0])[:400] if bad else r.stderr.decode("utf-8", "replace")[-400:]))
    return out


def project_path(name: str) -> str:
    """Caminho do .fcproj (sem criar a pasta: a lista chama isto para todos os vídeos)."""
    return os.path.join(WORK, name.lower(), f"{name.lower()}.fcproj")


def prepare_filmcraft(proj, name: str, progress=None) -> str:
    """Cria (se ainda não existe) o projeto do FilmCraft com o vídeo em MP4 e as legendas do jogo. Devolve o .fcproj."""
    fp = project_path(name)
    if os.path.isfile(fp):
        return fp
    d = work_dir(name)
    mp4 = os.path.join(d, f"{name.lower()}_original.mp4")
    if not os.path.isfile(mp4):
        if progress:
            progress("Convertendo o vídeo do jogo para MP4...")
        to_mp4(sfd_path(proj, name), mp4)
    cmds = [{"id": "file.newProject", "params": {"name": name.lower()}},
            {"id": "file.import", "params": {"paths": [mp4]}},
            {"id": "file.newSequenceFromClip", "params": {"items": [1]}}]
    subs = read_subs(subtitle_path(proj, name))
    if subs:
        srt = os.path.join(d, f"{name.lower()}_original.srt")
        with open(srt, "w", encoding="utf-8") as f:
            f.write(to_srt(subs, duration(mp4) or None))
        cmds.append({"id": "captions.import", "params": {"path": srt, "name": "Legendas do jogo", "language": "en"}})
    cmds.append({"id": "file.saveAs", "params": {"path": fp}})
    if progress:
        progress("Criando o projeto do FilmCraft...")
    _cli(cmds)
    return fp


def open_filmcraft(fp: str):
    exe = filmcraft_exe()
    if not exe:
        raise FileNotFoundError("FilmCraft não está em tools/FilmCraft/app")
    return subprocess.Popen([exe, "--no-recover", fp], cwd=os.path.dirname(exe))


def export_filmcraft(name: str, progress=None) -> tuple[str, str | None]:
    """Exporta o projeto SALVO do FilmCraft: (MP4, SRT ou None)."""
    fp = project_path(name)
    if not os.path.isfile(fp):
        raise FileNotFoundError("este vídeo ainda não tem projeto no FilmCraft")
    d = work_dir(name)
    mp4 = os.path.join(d, f"{name.lower()}_editado.mov")  # ProRes 422 HQ: intermediário quase sem perda
    srt = os.path.join(d, f"{name.lower()}_editado.srt")
    for p in (mp4, srt):
        if os.path.isfile(p):
            os.remove(p)
    if progress:
        progress("O FilmCraft está exportando o vídeo editado...")
    res = _cli([{"id": "file.open", "params": {"path": fp}},
                {"id": "file.exportMedia", "params": {"path": mp4, "format": "prores", "proresProfile": "hq",
                                                      "wait": True}}])
    try:
        _cli([{"id": "file.open", "params": {"path": fp}}, {"id": "captions.export", "params": {"path": srt}}], 300)
    except Exception:  # noqa: BLE001  (sem trilha de legenda)
        srt = None
    if not os.path.isfile(mp4):
        raise RuntimeError("o FilmCraft não gerou o MP4: " + json.dumps(res)[:300])
    return mp4, (srt if srt and os.path.isfile(srt) else None)


# ------------------------------------------------------------------ gravar (com backup e histórico)
def plan_replace(proj, name: str, new_sfd: bytes | None, subs: list[dict] | None, subs_itab: bool = True) -> dict:
    """{caminho: bytes | Node} para trocar o vídeo e/ou as legendas."""
    ch = {}
    if new_sfd is not None:
        ch[sfd_path(proj, name)] = new_sfd
    if subs is not None:
        for ext in ("engb",) + (("itab",) if subs_itab else ()):
            p = subtitle_path(proj, name, ext) or os.path.join(movies_root(proj), f"{name.lower()}.{ext}")
            ch[p] = subs_node(subs)
    return ch


def apply(proj, changes: dict, label: str) -> dict:
    from simulador import core
    return core.apply(proj, changes, [], label)
