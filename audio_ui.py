"""Editor de áudio: dois bancos de som lado a lado (.zsm/.zss), para ouvir, copiar, renomear,
remover, importar e exportar sons, no mesmo espírito do mixer de animações."""
from __future__ import annotations

import glob
import os
import re
import shutil
import tempfile
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

import theme as th
import zsnd
import xmlb
import project as pj
import reserva_sons as rs
from extras import fit, SearchCombo, BG, FG, DIM, PANEL, SEL, WARN, SYN_NUM

try:
    import winsound
except ImportError:  # fora do Windows: sem reprodução
    winsound = None

STANDARD = ("epitaph", "bored", "cantgo", "cmdattackany", "cmdattacktarget", "cmdfollow", "iseeyou", "levelup", "lowhealth",
            "nopower", "nowork", "respaffirm", "tauntkd", "throwtaunt", "tooheavy", "victory", "xtreme", "pain", "death",
            "jump", "land", "pickup", "throw", "lift", "locked", "stats", "sight", "incoming", "flyloop", "footstep")


_CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache", "sound_refs.json")
_mem_refs: dict = {}  # chave das pastas -> (assinatura, refs): reabrir o editor na mesma sessão é instantâneo


def _file_refs(path: str) -> list[str]:
    out = set()
    for n in xmlb.load_file(path).walk():
        for k, v in n.attrs:
            if k.lower() in pj.SOUND_KEYS and v.count("/") >= 1 and v.strip():
                out.add(v.strip().replace("\\", "/").lower())
    return sorted(out)


def scan_sound_refs(projects, progress=None) -> set[str]:
    """Todas as referências de som (char/<pasta>/<nome>) que aparecem nos arquivos das pastas carregadas.
    São milhares de arquivos: o resultado de cada um fica em cache/sound_refs.json (por data e tamanho),
    então só a primeira vez lê tudo. Seguro para rodar fora da thread da interface (não mexe no Tk
    nem no cache de árvores do Project). progress(feitos, total) é chamado de vez em quando."""
    import json
    files = []
    for proj in projects:
        for d in ("data/powerstyles", "data/entities", "data/fightstyles"):
            full = os.path.join(proj.root, *d.split("/"))
            if not os.path.isdir(full):
                continue
            with os.scandir(full) as it:
                for e in it:
                    if e.name.lower().endswith((".engb", ".xmlb")) and e.is_file():
                        st = e.stat()
                        files.append((os.path.normcase(e.path), st.st_mtime, st.st_size))
    sig = hash(tuple(sorted(files)))
    key = tuple(sorted(os.path.normcase(p.root) for p in projects))
    hit = _mem_refs.get(key)
    if hit and hit[0] == sig:
        return set(hit[1])
    try:
        with open(_CACHE_FILE, encoding="utf-8") as f:
            disk = json.load(f)
    except Exception:
        disk = {}
    refs, new, changed = set(), {}, False
    for i, (path, mt, size) in enumerate(files):
        c = disk.get(path)
        if c and c[0] == mt and c[1] == size:
            r = c[2]
        else:
            try:
                r = _file_refs(path)
            except Exception:
                r = []
            changed = True
        new[path] = [mt, size, r]
        refs.update(r)
        if progress and i % 50 == 0:
            progress(i, len(files))
    if changed or len(new) != len(disk):
        try:
            os.makedirs(os.path.dirname(_CACHE_FILE), exist_ok=True)
            # mantém o que é de outras pastas (outros jogos abertos em outra ocasião)
            keep = {k: v for k, v in disk.items() if k not in new and os.path.exists(k)}
            keep.update(new)
            tmp = _CACHE_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(keep, f, separators=(",", ":"))
            os.replace(tmp, _CACHE_FILE)
        except Exception:
            pass
    _mem_refs[key] = (sig, frozenset(refs))
    return refs


def match_names(cands, have: set[int]) -> dict[int, str]:
    """Nomes candidatos -> {código: rótulo} dos que existem no banco (simples ou versões sorteadas)."""
    out = {}
    for c in cands:
        hc = zsnd.pjw_hash(c)
        if hc in have:
            out.setdefault(hc, c)
        h0 = zsnd.variant_hash(c, 0, hc)  # /0../9 têm códigos seguidos (só muda o último caractere)
        if not any(h0 + k in have for k in range(10)):
            continue
        vs = []
        for k in range(64):
            h = h0 + k if k < 10 else zsnd.variant_hash(c, k, hc)
            if h in have:
                vs.append((k, h))
            elif k >= 10:
                break
        for k, h in vs:
            out.setdefault(h, var_label(c, k, len(vs)))
    return out


def var_label(name: str, k: int, n: int) -> str:
    return f"{name}  (versão {k + 1} de {n})"


def split_label(lab: str) -> tuple[str, int | None, int, int]:
    """Rótulo -> (nome base, versão sorteada 0.. ou None, total de versões, deslocamento +k antigo)."""
    m = re.match(r"^(.*?)\s+\(versão (\d+) de (\d+)\)$", lab)
    if m:
        return m.group(1), int(m.group(2)) - 1, int(m.group(3)), 0
    m = re.match(r"^(.*?)(?:\s+\+(\d+))?$", lab)
    return m.group(1), None, 1, int(m.group(2) or 0)


class Side:
    def __init__(self):
        self.char = None
        self.proj = None
        self.path = ""
        self.bank: zsnd.Bank | None = None
        self.names: dict[int, str] = {}
        self.dirty = False
        self.paths: list[tuple[str, str]] = []  # (rótulo, caminho)
        self.reserva: rs.Reserva | None = None  # banco de reserva (pasta de WAVs) aberto neste lado, no lugar de 'bank'

    @property
    def bank_name(self) -> str:
        return os.path.splitext(os.path.basename(self.path))[0].lower() if self.path else ""


class AudioEditor(tk.Toplevel):
    def __init__(self, app, left=None, right=None, parent=None):
        super().__init__(parent or app)  # parent: abrir dentro de outra tela (aba do testador de golpes)
        self.app = app
        self.title("Editor de áudio")
        self.configure(bg=PANEL)
        fit(self, 1320, 800, key="audio", esc=False)
        th.dialog_header(self, "Editor de áudio", "list", th.PINK)
        self.transient(app)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.chars = app.all_characters() + app.proj.npcs()
        self.char_labels = [f"{c.display}   ({c.name})" + ("      [NPC]" if c.is_npc else "" if c.proj is app.proj else f"      [{c.proj.label}]")
                            for c in self.chars]
        self.labels = self._list_values()
        self._refs = None
        self._tmp = tempfile.mkdtemp(prefix="muaaudio_")
        self.s = {"A": Side(), "B": Side()}
        self.w = {}
        self._msg_text = ("Escolha um personagem (ou abra um .zsm/.zss) de cada lado. Copiar leva o áudio e o registro do som; o nome no banco de destino "
                          "vira char/<banco>/<nome>. Nada é gravado até 'Salvar banco' (o arquivo anterior vai para os backups). "
                          "No topo da lista ficam os bancos de reserva: sons guardados fora do jogo para levar a quem quiser.")
        self.msg = ttk.Label(self, style="Dim.TLabel", padding=(12, 0, 12, 10), wraplength=1280, justify="left", text=self._msg_text)
        self.msg.pack(side="bottom", anchor="w")
        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(2, weight=1)
        body.rowconfigure(0, weight=1)
        for col, key in ((0, "A"), (2, "B")):
            self._build_side(body, col, key)
        mid = ttk.Frame(body, padding=10)
        mid.grid(row=0, column=1)
        th.Button(mid, text="Copiar  >>", style="Accent.TButton", command=lambda: self.copy("A", "B")).pack(pady=6)
        th.Button(mid, text="<<  Copiar", command=lambda: self.copy("B", "A")).pack(pady=6)
        th.Button(mid, text="Mover  >>", command=lambda: self.copy("A", "B", move=True)).pack(pady=(18, 6))
        th.Button(mid, text="<<  Mover", command=lambda: self.copy("B", "A", move=True)).pack(pady=6)
        self.rename_copy = tk.BooleanVar(value=False)
        th.Check(mid, text="Renomear\nao copiar", variable=self.rename_copy).pack(pady=(6, 0))
        th.Button(mid, text="Parar som", command=self.stop).pack(pady=(24, 6))
        if winsound is None:
            self._msg_text = "Reprodução indisponível neste sistema; o resto funciona."
            self.msg.configure(text=self._msg_text)
        for key, ch in (("A", left), ("B", right)):
            if ch is not None:
                i = next((i for i, c in enumerate(self.chars) if c is ch or (c.name == ch.name and c.proj is ch.proj and c.is_npc == ch.is_npc)), -1)
                if i >= 0:
                    self.w[key]["char"].current(i + self._off)
                    self.char_changed(key)

    # ---- montagem ---------------------------------------------------------------------
    def _build_side(self, parent, col, key):
        f = ttk.Frame(parent)
        f.grid(row=0, column=col, sticky="nsew")
        w = {}
        w["char"] = SearchCombo(f, values=self.labels)
        w["char"].pack(fill="x")
        w["char"].bind("<<ComboboxSelected>>", lambda e: self.char_changed(key))
        r = ttk.Frame(f)
        r.pack(fill="x", pady=6)
        w["bank"] = ttk.Combobox(r, state="readonly")
        w["bank"].pack(side="left", fill="x", expand=True)
        w["bank"].bind("<<ComboboxSelected>>", lambda e: self.bank_changed(key))
        th.Button(r, text="Abrir arquivo...", command=lambda: self.open_file(key)).pack(side="left", padx=6)
        w["save"] = th.Button(r, text="Salvar banco", style="Accent.TButton", command=lambda: self.save(key))
        w["save"].pack(side="left")
        w["info"] = ttk.Label(f, style="Dim.TLabel", wraplength=600, justify="left")
        w["info"].pack(anchor="w")
        pane = th.DetailPane(f, "list", "Nenhum banco aberto",
                             "Escolha um personagem acima (ou abra um .zsm/.zss) para ver os sons do banco.", bg=PANEL)
        pane.pack(fill="both", expand=True, pady=(4, 0))
        w["pane"] = pane
        lf = ttk.Frame(pane.body)
        lf.pack(fill="both", expand=True)
        cols = ("nome", "wav", "dur", "kb")
        tv = ttk.Treeview(lf, columns=cols, show="headings", selectmode="extended")
        for c, title, wd in zip(cols, ("Nome no banco", "Arquivo", "Duração", "KB"), (290, 150, 80, 60)):
            tv.heading(c, text=title)
            tv.column(c, width=wd, stretch=c == "nome", anchor="e" if c in ("dur", "kb") else "w")
        th.fit_columns(tv)
        tv.tag_configure("used", foreground=SYN_NUM)
        tv.tag_configure("unknown", foreground=DIM)
        sb = ttk.Scrollbar(lf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(fill="both", expand=True)
        tv.bind("<Double-1>", lambda e: (self._only(key, e), self.play(key)))
        tv.bind("<space>", lambda e: (self.play(key), "break")[1])
        tv.bind("<Delete>", lambda e: self.remove(key))
        # como no Windows: clique escolhe UM som; Ctrl+clique soma/tira; Shift+clique marca o intervalo; Ctrl+A tudo
        # (o clique simples que marcava vários causava cópias e remoções por engano)
        tv.bind("<Button-1>", lambda e: self._click(key, e))
        tv.bind("<Control-Button-1>", lambda e: self._click(key, e, add=True))
        tv.bind("<Shift-Button-1>", lambda e: self._click(key, e, rng=True))
        tv.bind("<Control-a>", lambda e: (self.select_all(key, True), "break")[1])
        tv.bind("<<TreeviewSelect>>", lambda e: self._count(key))
        w["tv"] = tv
        sel_row = ttk.Frame(pane.body)
        sel_row.pack(fill="x", pady=(4, 0))
        w["count"] = ttk.Label(sel_row, style="Dim.TLabel", text="clique: um som · Ctrl+clique: soma vários · Shift+clique: intervalo · Ctrl+A: todos")
        w["count"].pack(side="left")
        w["find_var"] = tk.StringVar()
        w["find"] = ttk.Entry(sel_row, textvariable=w["find_var"], width=22)  # só aparece com banco de reserva
        w["find_lbl"] = ttk.Label(sel_row, style="Dim.TLabel", text="Buscar:")
        w["find_var"].trace_add("write", lambda *a, k=key: self.s[k].reserva is not None and self.fill(k))
        bar = th.ActionBar(pane.body)
        bar.pack(fill="x", pady=(6, 0))
        bar.primary("Tocar", lambda k=key: self.play(k), tip="Toca o som marcado (ou duplo clique / Espaço)")
        bar.secondary("Renomear...", lambda k=key: self.rename(k))
        bar.secondary("Ajustar...", lambda k=key: self.adjust(k),
                      tip="Cortar, volume, fades e taxa do som marcado (prévia como no jogo, SoundCraft)")
        bar.secondary("Importar áudio...", lambda k=key: self.import_wav(k), needs_selection=False,
                      tip="WAV, MP3, OGG, FLAC... Abre o ajuste e converte para o formato do jogo (mono, 22050 Hz, ADPCM)")
        bar.more([("Importar sem ajustar...", lambda k=key: self.import_wav(k, adjust=False)),
                  ("Exportar .wav...", lambda k=key: self.export_wav(k)),
                  ("Copiar referência", lambda k=key: self.copy_ref(k)),
                  ("Corrigir nomes", lambda k=key: self.fix_foreign(k)), None,
                  ("Banco de reserva", [("Etiquetas...", lambda k=key: self._guard("Etiquetas", k, self.r_tags, k)),
                                        ("Abrir a pasta do banco", lambda k=key: self._guard("Abrir a pasta", k, self.r_open_folder, k)),
                                        ("Renomear banco...", lambda k=key: self._guard("Renomear banco", k, self.r_rename_bank, k)),
                                        ("Apagar banco...", lambda k=key: self._guard("Apagar banco", k, self.r_delete_bank, k))]), None,
                  ("Marcar todos", lambda k=key: self.select_all(k, True)),
                  ("Desmarcar", lambda k=key: self.select_all(k, False)),
                  ("Remover", lambda k=key: self.remove(k), True)])
        self.w[key] = w

    # ---- nomes ------------------------------------------------------------------------
    def refs(self) -> set[str]:
        """Referências de som de todos os arquivos. A primeira leitura demora (milhares de arquivos), então
        roda em segundo plano: enquanto isso os sons aparecem pelo código/nome do .wav e os nomes entram depois."""
        if self._refs is None:
            self._start_refs_scan()
            return set()
        return self._refs

    def _start_refs_scan(self):
        if getattr(self, "_scan", None) is not None:
            return
        import threading
        st = self._scan = {"done": None, "prog": (0, 0), "err": None}
        projects = self.app.all_projects()

        def work():
            try:
                st["done"] = scan_sound_refs(projects, progress=lambda i, n: st.__setitem__("prog", (i, n)))
            except Exception as e:  # sem nomes não é fatal: os sons continuam pelo código
                st["err"] = e
                st["done"] = set()
        threading.Thread(target=work, daemon=True).start()
        self._poll_scan()

    def _poll_scan(self):
        if not self.winfo_exists():
            return
        st = self._scan
        if st["done"] is None:
            i, n = st["prog"]
            pct = f" {i * 100 // n}%" if n else ""
            self.msg.configure(text=f"Carregando os nomes dos sons (lendo os arquivos do jogo){pct}... "
                                    "Você já pode usar o editor; os nomes aparecem quando terminar.")
            self.after(150, self._poll_scan)
            return
        self._refs = st["done"]
        self.msg.configure(text=self._msg_text)
        for k in ("A", "B"):
            side = self.s[k]
            if side.bank is not None:
                sel = self.w[k]["tv"].selection()
                self.resolve_names(side)
                self.fill(k, select=[int(x) for x in sel])

    def resolve_names(self, side: Side):
        """Código -> nome legível. O arquivo só guarda o código; o nome vem das referências dos arquivos,
        dos nomes padrão do jogo e do nome do .wav. Sons com várias versões ficam em <nome>/***random***/N.
        Se sobrar som sem nome, testa as pastas dos outros bancos (banco copiado de outro personagem)."""
        b = side.bank
        side.names = {}
        side.foreign = {}
        if b is None:
            return
        have = {s[0] for s in b.sounds}
        bank = side.bank_name
        base = re.sub(r"_[mv]$", "", bank)
        folders = {bank, base, base + "_m", base + "_v"}
        if side.char is not None:
            folders |= {side.char.name.lower(), re.sub(r"^\d+_", "", side.char.anims or "").lower()}
        folders.discard("")
        refs = self.refs()
        std = set(STANDARD)
        for i in range(len(b.sounds)):
            st = os.path.splitext(b.file_name(i))[0].lower()
            std |= {st, st.replace(" ", "_"), re.sub(r"[ _]?\(?\d+\)?$", "", st)}
        std.discard("")
        tails = {r.split("/", 2)[2] for r in refs if r.count("/") >= 2} | std
        cands = set(r for r in refs if r.split("/")[1:2] and r.split("/")[1] in folders)
        cands |= {f"char/{f}/{t}" for f in folders for t in tails}
        exact = match_names(cands, have)
        # banco copiado de outro personagem: os códigos continuam com o nome da pasta antiga
        left = have - exact.keys()
        if left:
            probe = {}
            kind = bank[-2:] if re.search(r"_[mv]$", bank) else None
            for f in self.bank_folders() - folders:
                if kind and f[-2:] != kind:  # banco _v copiado tem nomes de outro _v (idem _m)
                    continue
                hf = zsnd.pjw_hash(f"char/{f}/")
                for t in std:
                    hn = zsnd.pjw_continue(hf, t)
                    probe[hn] = f
                    h0 = zsnd.variant_hash("", 0, hn)
                    for k in range(10):
                        probe[h0 + k] = f
            hits: dict[str, int] = {}
            for h in left:
                if h in probe:
                    hits[probe[h]] = hits.get(probe[h], 0) + 1
            other = {f for f, n in hits.items() if n >= 2 or len(left) <= 2}
            if other:
                oc = set(r for r in refs if r.split("/")[1:2] and r.split("/")[1] in other)
                oc |= {f"char/{f}/{t}" for f in other for t in tails}
                for h, lab in match_names(oc, left).items():
                    exact[h] = lab
                    f = lab.split("/")[1]
                    side.foreign[f] = side.foreign.get(f, 0) + 1
        side.names.update(exact)
        # bancos antigos feitos por este editor: variações em códigos seguidos (nome, nome+1, ...)
        for h, c in list(exact.items()):
            if split_label(c)[1] is not None:
                continue
            k = 1
            while h + k in have and h + k not in exact and k < 32:
                side.names.setdefault(h + k, f"{c}  +{k}")
                k += 1

    def bank_folders(self) -> set[str]:
        """Nomes de todos os bancos de som das pastas abertas (com e sem _m/_v)."""
        if getattr(self, "_bank_folders", None) is None:
            out = set()
            for proj in self.app.all_projects():
                for p in glob.glob(os.path.join(proj.root, "sounds", "eng", "*", "*", "*.zs[ms]")):
                    n = os.path.splitext(os.path.basename(p))[0].lower()
                    out |= {n, re.sub(r"_[mv]$", "", n)}
            self._bank_folders = out
        return self._bank_folders

    def label(self, side: Side, code: int) -> str:
        return side.names.get(code, f"#{code}")

    # ---- carregar ---------------------------------------------------------------------
    # ---- bancos de reserva -----------------------------------------------------------------
    NEW_RESERVE = "+ Novo banco de reserva..."

    def _list_values(self) -> list[str]:
        """Lista de cada lado: novo banco de reserva, as reservas e depois os personagens."""
        self._reserves = rs.list_banks(rs.ROOT)
        self._off = 1 + len(self._reserves)
        return [self.NEW_RESERVE] + [f"Reserva: {n}" for n in self._reserves] + self.char_labels

    def _reload_lists(self):
        self.labels = self._list_values()
        for k, w in self.w.items():
            side = self.s[k]
            w["char"].configure(values=self.labels)
            if side.reserva is not None:
                w["char"].set(f"Reserva: {side.reserva.name}")

    def new_reserve(self, key):
        name = simpledialog.askstring("Novo banco de reserva", "Nome do banco (ex.: Raios, Explosões, Vozes do Lanterna):",
                                      parent=self)
        if not name or not name.strip():
            return self._restore_combo(key)
        try:
            r = rs.create_bank(name, rs.ROOT)
        except (ValueError, OSError) as e:
            messagebox.showerror("Novo banco de reserva", str(e), parent=self)
            return self._restore_combo(key)
        self._reload_lists()
        self.open_reserve(key, r.name)

    def _restore_combo(self, key):
        side = self.s[key]
        if side.reserva is not None:
            self.w[key]["char"].set(f"Reserva: {side.reserva.name}")
        elif side.char is not None and side.char in self.chars:
            self.w[key]["char"].current(self.chars.index(side.char) + self._off)
        else:
            self.w[key]["char"].set("")

    def open_reserve(self, key, name):
        side, w = self.s[key], self.w[key]
        side.char, side.proj, side.bank, side.names, side.dirty = None, None, None, {}, False
        side.reserva = rs.open_bank(name, rs.ROOT)
        side.path, side.paths = side.reserva.path, []
        w["bank"].configure(values=[])
        w["bank"].set("")
        w["char"].set(f"Reserva: {side.reserva.name}")
        w["find_var"].set("")
        self.fill(key)

    def char_changed(self, key):
        side = self.s[key]
        i = self.w[key]["char"].current()
        if i < 0 or not self.ask_discard(key):
            return self._restore_combo(key) if i >= 0 else None
        if i == 0:
            return self.new_reserve(key)
        if i < self._off:
            return self.open_reserve(key, self._reserves[i - 1])
        c = self.chars[i - self._off]
        side.reserva = None
        side.char, side.proj = c, c.proj
        paths = []
        sd = (c.sounddir or "").lower()
        if sd:
            for b in dict.fromkeys([sd, re.sub(r"_m$", "", sd) + "_v"]):
                p = zsnd.bank_path(c.proj.root, b)
                if p:
                    paths.append((os.path.basename(p), p))
                elif re.fullmatch(r"[a-z0-9]{1,6}_[mv]", b):
                    ext = ".zsm" if b.endswith("_m") else ".zss"
                    paths.append((f"(novo) {b}{ext}", os.path.join(c.proj.root, "sounds", "eng", b[0], b[1], b + ext)))
        side.paths = paths
        self.w[key]["bank"].configure(values=[p[0] for p in paths])
        if paths:
            self.w[key]["bank"].current(0)
            self.bank_changed(key, force=True)
        else:
            self.w[key]["bank"].set("")
            side.bank, side.path = None, ""
            self.fill(key)
            self.w[key]["info"].configure(text=f"{c.display} não tem 'sounddir'" + (" (NPC: o som costuma ficar no banco do mapa)" if c.is_npc else ""))

    def bank_changed(self, key, force=False):
        side = self.s[key]
        i = self.w[key]["bank"].current()
        if i < 0 or (not force and not self.ask_discard(key)):
            return
        label, path = side.paths[i]
        self.load(key, path, new=label.startswith("(novo)"))

    def open_file(self, key):
        if not self.ask_discard(key):
            return
        p = filedialog.askopenfilename(parent=self, filetypes=[("Bancos de som", "*.zsm *.zss"), ("Todos", "*.*")],
                                       initialdir=os.path.join(self.app.proj.root, "sounds"))
        if p:
            side = self.s[key]
            side.char, side.proj, side.reserva = None, self.app.project_for_path(p), None
            side.paths = [(os.path.basename(p), os.path.normpath(p))]
            self.w[key]["bank"].configure(values=[side.paths[0][0]])
            self.w[key]["bank"].current(0)
            self.w[key]["char"].set("")
            self.load(key, os.path.normpath(p))

    def load(self, key, path, new=False):
        side = self.s[key]
        side.reserva = None
        try:
            side.bank = zsnd.Bank.empty(path) if new else zsnd.Bank(path)
        except Exception as e:
            side.bank, side.path = None, ""
            self.fill(key)  # tira as linhas do que estava aberto antes (ex.: uma reserva)
            messagebox.showerror("Editor de áudio", f"Não foi possível abrir {os.path.basename(path)}:\n\n{e}", parent=self)
            return
        side.path = path
        side.dirty = False  # banco novo só vira arquivo quando receber algum som e for salvo
        side.new = new
        self.resolve_names(side)
        self.fill(key)

    def _mode(self, key, reserve: bool):
        """Troca colunas, busca e botão Salvar entre banco do jogo e banco de reserva."""
        w = self.w[key]
        if w.get("mode") == reserve:
            return
        w["mode"] = reserve
        for c, t in zip(("nome", "wav"), ("Nome", "Etiquetas") if reserve else ("Nome no banco", "Arquivo")):
            w["tv"].heading(c, text=t)
        if reserve:
            w["find"].pack(side="right")
            w["find_lbl"].pack(side="right", padx=(12, 4))
            w["save"].configure(text="Grava na hora")
            w["save"].state(["disabled"])
        else:
            w["find"].pack_forget()
            w["find_lbl"].pack_forget()
            w["save"].configure(text="Salvar banco")
            w["save"].state(["!disabled"])

    def _fill_reserve(self, key, select=()):
        import som_ajuste as sa
        side, w = self.s[key], self.w[key]
        tv = w["tv"]
        tv.delete(*tv.get_children())
        w["pane"].show(True)
        r = side.reserva
        q = w["find_var"].get()
        todos = r.sons()
        sons = r.find(q, todos)
        for s in sons:
            try:
                kb = os.path.getsize(os.path.join(r.path, s.file)) // 1024 or 1
            except OSError:
                kb = 0
            tv.insert("", "end", iid=s.file, values=(s.name, ", ".join(s.tags), f"{s.seconds:.2f}s", kb),
                      tags=("unknown",) if s.channels != 1 or s.rate not in sa.GAME_RATES else ())
        for f in select:
            if tv.exists(str(f)):
                tv.selection_add(str(f))
                tv.see(str(f))
        total = len(todos)
        w["info"].configure(foreground=DIM, text=(
            f"Reserva {r.name}: {total} som(ns)" + (f", {len(sons)} na busca" if q.strip() else "") +
            " · fora do jogo, grava na hora · Copiar leva ao personagem (vira ADPCM mono)"))

    def _rfill(self, key, select=()):
        """Relê a reserva deste lado e de qualquer outro lado com o mesmo banco aberto."""
        path = os.path.normcase(self.s[key].reserva.path)
        for k, side in self.s.items():
            if side.reserva is not None and os.path.normcase(side.reserva.path) == path:
                self.fill(k, select if k == key else ())

    def picked_files(self, key) -> list[str]:
        return list(self.w[key]["tv"].selection())

    def fill(self, key, select=()):
        side, w = self.s[key], self.w[key]
        self._mode(key, side.reserva is not None)
        if side.reserva is not None:
            return self._fill_reserve(key, select)
        tv = w["tv"]
        tv.delete(*tv.get_children())
        b = side.bank
        w["pane"].show(b is not None)
        if b is None:
            w["info"].configure(text="")
            return
        used = set()
        missing = []
        if side.char is not None:
            for r in side.char.referenced(pj.SOUND_KEYS):
                rl = r.lower()
                h = zsnd.pjw_hash(rl)
                if rl.startswith("char/") and rl.split("/")[1] in (side.bank_name, re.sub(r"_[mv]$", "", side.bank_name)):
                    hit = [x for x in [h] + [zsnd.variant_hash(rl, k) for k in range(32)] if b.find(x)]
                    if hit:
                        used.update(hit)
                    else:
                        missing.append(r)
        rows = sorted(range(len(b.sounds)), key=lambda i: (self.label(side, b.sounds[i][0]).startswith("#"), self.label(side, b.sounds[i][0])))
        for i in rows:
            code = b.sounds[i][0]
            lab = self.label(side, code)
            tag = "used" if code in used else "unknown" if lab.startswith("#") else ""
            tv.insert("", "end", iid=str(i), values=(lab, b.file_name(i), f"{b.duration(i):.2f}s", f"{len(b.audio(i)) // 1024 or 1}"),
                      tags=(tag,) if tag else ())
        for i in select:
            if tv.exists(str(i)):
                tv.selection_add(str(i))
                tv.see(str(i))
        known = sum(1 for s in b.sounds if s[0] in side.names)
        txt = (f"{os.path.relpath(side.path, side.proj.root) if side.proj and side.proj.owns(side.path) else side.path}   |   "
               f"{len(b.sounds)} sons, {known} com nome conhecido" + ("   |   ALTERADO, falta salvar" if side.dirty else "")
               + ("   |   banco ainda não existe: será criado ao salvar" if getattr(side, "new", False) and not os.path.exists(side.path) else ""))
        foreign = getattr(side, "foreign", {})
        if foreign:
            fs = ", ".join(f"{f} ({n})" for f, n in sorted(foreign.items(), key=lambda x: -x[1]))
            txt += (f"\nAtenção: {sum(foreign.values())} som(ns) ainda têm o nome de outro banco ({fs}), provavelmente copiados de outro "
                    f"personagem. O jogo procura char/{side.bank_name}/..., então esses não devem tocar: use 'Corrigir nomes'.")
        if missing:
            txt += f"\nO personagem usa {len(missing)} som(ns) que não existem neste banco: " + ", ".join(sorted(missing)[:8]) + (" ..." if len(missing) > 8 else "")
        w["info"].configure(text=txt, foreground=WARN if side.dirty else DIM)
        w["save"].configure(text="Salvar banco *" if side.dirty else "Salvar banco")

    def _click(self, key, e, rng=False, add=False):
        tv = self.w[key]["tv"]
        if tv.identify_region(e.x, e.y) == "heading":
            return
        iid = tv.identify_row(e.y)
        if not iid:
            return "break"
        anchor = getattr(self, "_anchor", {}).get(key)
        if rng and anchor and tv.exists(anchor):
            kids = list(tv.get_children())
            a, b = sorted((kids.index(anchor), kids.index(iid)))
            tv.selection_add(kids[a:b + 1])
        elif add:
            tv.selection_toggle(iid)
        else:
            tv.selection_set(iid)
        self.__dict__.setdefault("_anchor", {})[key] = iid
        tv.focus(iid)
        tv.focus_set()
        return "break"

    def _only(self, key, e):
        tv = self.w[key]["tv"]
        iid = tv.identify_row(e.y)
        if iid:
            tv.selection_set(iid)

    def select_all(self, key, on: bool):
        tv = self.w[key]["tv"]
        tv.selection_set(tv.get_children()) if on else tv.selection_set(())

    def _count(self, key):
        n = len(self.w[key]["tv"].selection())
        self.w[key]["count"].configure(text=f"{n} marcado(s)" if n else "clique marca/desmarca · Shift+clique: intervalo · Ctrl+A: todos")

    def picked(self, key) -> list[int]:
        if self.s[key].reserva is not None:  # na reserva as linhas são arquivos (use picked_files)
            return []
        return [int(i) for i in self.w[key]["tv"].selection()]

    def changed(self, key, select=()):
        self.s[key].dirty = True
        self.fill(key, select)

    # ---- ações ------------------------------------------------------------------------
    def play(self, key):
        side = self.s[key]
        if side.reserva is not None:
            fs = self.picked_files(key)
            if fs and winsound is not None:
                winsound.PlaySound(os.path.join(side.reserva.path, fs[0]),
                                   winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return
        sel = self.picked(key)
        if not sel or side.bank is None:
            return
        if winsound is None:
            return self.msg.configure(text="Reprodução indisponível neste sistema.")
        p = os.path.join(self._tmp, f"play_{key}_{sel[0]}.wav")
        try:
            with open(p, "wb") as f:
                f.write(side.bank.wav_bytes(sel[0]))
            winsound.PlaySound(p, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception as e:
            self.msg.configure(text=f"Não foi possível tocar: {e}")

    def stop(self):
        if winsound is not None:
            winsound.PlaySound(None, 0)

    def norm_name(self, side: Side, text: str) -> str:
        t = text.strip().replace("\\", "/").strip("/").lower()
        if "/" not in t:
            t = f"char/{side.bank_name}/{t}"
        elif t.count("/") == 1:
            t = "char/" + t
        return t

    def ask_name(self, side: Side, title: str, initial: str) -> str | None:
        t = simpledialog.askstring(title, "Nome do som (só o nome, ou o caminho completo char/<banco>/<nome>).\n"
                                   f"Só o nome vira char/{side.bank_name}/<nome>.", initialvalue=initial, parent=self)
        if not t or not t.strip():
            return None
        t = self.norm_name(side, t)
        if not re.fullmatch(r"[a-z0-9_./ ()-]+", t):
            messagebox.showerror(title, "Use letras, números, _ e /.", parent=self)
            return None
        return t

    def _make_room(self, side: Side, codes: set[int], title: str) -> bool:
        """Se algum código já existe no banco, pergunta se substitui (remove os antigos)."""
        clash = [i for i, s in enumerate(side.bank.sounds) if s[0] in codes]
        if not clash:
            return True
        names = ", ".join(sorted({self.label(side, side.bank.sounds[i][0]) for i in clash})[:6])
        if not messagebox.askyesno(title, f"Já existe(m) no banco de destino: {names}\n\nSubstituir?", parent=self):
            return False
        keep = [i for i in range(len(side.bank.sounds)) if i not in set(clash)]
        side.bank = side.bank.rebuilt(keep)
        side.bank.path = side.path
        return True

    def copy(self, a, b, move: bool = False):
        src, dst = self.s[a], self.s[b]
        if src.reserva is not None or dst.reserva is not None:
            return self._guard("Copiar", a, self._copy_reserve, a, b, move)
        sel = self.picked(a)
        if not sel or src.bank is None:
            return self.msg.configure(text="Selecione os sons de um lado.")
        if dst.bank is None:
            return self.msg.configure(text="Escolha o banco de destino do outro lado.")
        if src.path == dst.path:
            return self.msg.configure(text="Os dois lados estão no mesmo banco.")
        plan = []
        renaming = bool(getattr(self, "rename_copy", None) and self.rename_copy.get())
        unknown = [i for i in sel if not src.names.get(src.bank.sounds[i][0])]
        auto = renaming or len(unknown) > 1 and messagebox.askyesno(
            "Sons sem nome", f"{len(unknown)} dos sons marcados não têm nome conhecido.\n\n"
            "Usar o nome do .wav de cada um (sim) ou perguntar um por um (não)?", parent=self)
        used_auto: set[str] = set()
        for i in sel:
            code = src.bank.sounds[i][0]
            lab = src.names.get(code)
            if lab:
                full, var, n, plus = split_label(lab)
                parts = full.split("/", 2)
                new = f"char/{dst.bank_name}/{parts[2]}" if len(parts) == 3 else self.norm_name(dst, full)
                if var is not None:  # versão de um som sorteado: mantém o número da versão
                    plan.append((i, zsnd.variant_hash(new, var), var_label(new, var, n)))
                else:
                    plan.append((i, zsnd.pjw_hash(new) + plus, new + (f"  +{plus}" if plus else "")))
            else:
                stem = re.sub(r"[^a-z0-9_]+", "_", os.path.splitext(src.bank.file_name(i))[0].lower()).strip("_") or "som"
                if auto:
                    new, n = f"char/{dst.bank_name}/{stem}", 2
                    while new in used_auto:
                        new, n = f"char/{dst.bank_name}/{stem}_{n}", n + 1
                    used_auto.add(new)
                else:
                    new = self.ask_name(dst, "Nome do som no destino", stem)
                if not new:
                    continue
                plan.append((i, zsnd.pjw_hash(new), new))
        if renaming and plan:
            plan = self._rename_plan(dst, plan)
            if plan is None:
                return
        codes = {c for _, c, _ in plan}
        if len(codes) != len(plan):
            return messagebox.showerror("Copiar", "Dois sons iriam para o mesmo nome no destino; renomeie antes.", parent=self)
        if not plan or not self._make_room(dst, codes, "Copiar"):
            return
        cache: dict = {}
        start = len(dst.bank.sounds)
        for i, code, lab in plan:
            dst.bank.add_from(src.bank, i, code, cache)
            dst.names[code] = lab
        self.changed(b, range(start, len(dst.bank.sounds)))
        if move:  # mover = copiar e tirar da origem (só sai do arquivo de origem quando ele for salvo)
            moved = {i for i, _, _ in plan}
            src.bank = src.bank.rebuilt([i for i in range(len(src.bank.sounds)) if i not in moved])
            src.bank.path = src.path
            self.changed(a)
        self.msg.configure(text=f"{len(plan)} som(ns) {'movidos' if move else 'copiados'} para {os.path.basename(dst.path)}"
                           + (" (salve os dois bancos)" if move else "") + ": "
                           + ", ".join(lab for _, _, lab in plan[:6]) + (" ..." if len(plan) > 6 else "")
                           + "   (use 'Copiar referência' para colar o nome no powerstyle)")

    def _rename_plan(self, dst: Side, plan: list) -> list | None:
        """Lista para dar o nome de cada som no banco de destino antes de copiar. Versões sorteadas de um mesmo som
        são renomeadas juntas (continuam versões). Devolve o plano com os códigos novos, ou None se cancelar."""
        groups: dict[str, list] = {}
        for i, code, lab in plan:
            base, var, n, plus = split_label(lab)
            groups.setdefault(base, []).append((i, var, n, plus))
        d = tk.Toplevel(self)
        d.title("Renomear ao copiar")
        d.configure(bg=PANEL)
        fit(d, 760, 520)
        d.transient(self)
        ttk.Label(d, padding=(12, 10, 12, 4), wraplength=720, justify="left",
                  text=f"Nome de cada som no banco {dst.bank_name}. Só o nome vira char/{dst.bank_name}/<nome>; "
                       "versões sorteadas de um mesmo som mudam juntas.").pack(anchor="w")
        sf = th.ScrollFrame(d, bg=PANEL)
        sf.pack(fill="both", expand=True, padx=12)
        vars_ = {}
        for r, (base, items) in enumerate(groups.items()):
            ttk.Label(sf.inner, text=base + (f"   ({len(items)} versões)" if len(items) > 1 else ""),
                      style="Dim.TLabel").grid(row=r, column=0, sticky="w", pady=3)
            v = tk.StringVar(value=base.split("/")[-1])
            ttk.Entry(sf.inner, textvariable=v, width=36).grid(row=r, column=1, sticky="w", padx=8)
            vars_[base] = v
        res = {}
        b = ttk.Frame(d, padding=12)
        b.pack(fill="x")
        th.Button(b, text="Cancelar", command=d.destroy).pack(side="right")
        th.Button(b, text="Copiar com estes nomes", style="Accent.TButton",
                  command=lambda: (res.update(ok=True), d.destroy())).pack(side="right", padx=8)
        d.grab_set()
        self.wait_window(d)
        if not res.get("ok"):
            return None
        out = []
        for base, items in groups.items():
            new = self.norm_name(dst, vars_[base].get() or base)
            if not re.fullmatch(r"[a-z0-9_./ ()-]+", new):
                messagebox.showerror("Renomear ao copiar", f"Nome inválido: {new} (use letras, números, _ e /).", parent=self)
                return None
            for i, var, n, plus in items:
                if var is not None:
                    out.append((i, zsnd.variant_hash(new, var), var_label(new, var, n)))
                else:
                    out.append((i, zsnd.pjw_hash(new) + plus, new + (f"  +{plus}" if plus else "")))
        return out

    def rename(self, key):
        if self.s[key].reserva is not None:
            return self._guard("Renomear", key, self.r_rename, key)
        side, sel = self.s[key], self.picked(key)
        if not sel or side.bank is None:
            return
        first = self.label(side, side.bank.sounds[sel[0]][0])
        init = split_label(first)[0].split("/")[-1] if not first.startswith("#") else \
            os.path.splitext(side.bank.file_name(sel[0]))[0].lower()
        new = self.ask_name(side, "Renomear" + (f" {len(sel)} sons (viram versões sorteadas do mesmo som)" if len(sel) > 1 else ""), init)
        if not new:
            return
        # um som = código do nome; vários = versões <nome>/***random***/0, 1, 2... (o jogo sorteia uma)
        codes = [zsnd.pjw_hash(new)] if len(sel) == 1 else [zsnd.variant_hash(new, k) for k in range(len(sel))]
        others = {s[0] for j, s in enumerate(side.bank.sounds) if j not in set(sel)}
        taken = {zsnd.pjw_hash(new)} | {zsnd.variant_hash(new, k) for k in range(32)}
        if taken & others:
            return messagebox.showerror("Renomear", f"Já existe um som com esse nome no banco: {new}", parent=self)
        for k, i in enumerate(sel):
            side.bank.sounds[i][0] = codes[k]
            side.names[codes[k]] = new if len(sel) == 1 else var_label(new, k, len(sel))
        self.changed(key, sel)

    def fix_foreign(self, key, ask: bool = True) -> bool:
        """Banco copiado de outro personagem: renomeia os sons que ainda têm o nome da pasta antiga
        (char/storm_v/levelup -> char/sapph_v/levelup, mantendo as versões sorteadas), grava o banco
        e troca essas referências nos arquivos de poderes do personagem."""
        side = self.s[key]
        b = side.bank
        if b is None or not getattr(side, "foreign", None):
            self.msg.configure(text="Nenhum som deste banco usa o nome de outro banco.")
            return False
        folder = side.bank_name
        moving: dict[int, tuple[int, str]] = {}  # índice -> (código novo, rótulo novo)
        ref_map: dict[str, str] = {}  # referência antiga -> nova
        for i, (h, _) in enumerate(b.sounds):
            lab = side.names.get(h)
            if not lab:
                continue
            base, var, n, plus = split_label(lab)
            parts = base.split("/", 2)
            if len(parts) < 3 or parts[1] not in side.foreign:
                continue
            nb = f"char/{folder}/{parts[2]}"
            if var is not None:
                moving[i] = (zsnd.variant_hash(nb, var), var_label(nb, var, n))
            else:
                moving[i] = (zsnd.pjw_hash(nb) + plus, nb + (f"  +{plus}" if plus else ""))
            ref_map[base] = nb
        stay = {s[0] for j, s in enumerate(b.sounds) if j not in moving}
        clash = [i for i, (c, _) in moving.items() if c in stay]
        for i in clash:  # já existe um som com o nome novo: esse fica como está
            moving.pop(i)
        if not moving:
            self.msg.configure(text="Os nomes novos já existem neste banco; nada a corrigir.")
            return False
        # arquivos do personagem que usam os nomes antigos
        files = []
        if side.char is not None:
            for path in [side.char.powerstyle_path] + side.char.entity_paths:
                if not path:
                    continue
                try:
                    root = side.char.proj.load(path)
                except Exception:
                    continue
                if any(k.lower() in pj.SOUND_KEYS and v.replace("\\", "/").lower() in ref_map for n in root.walk() for k, v in n.attrs):
                    files.append(path)
        try:
            import extras
            busy = extras.dirty_tabs(self.app, files)
        except Exception:
            busy = []
        if busy:
            messagebox.showerror("Corrigir nomes", "Salve ou feche antes estes arquivos abertos no editor:\n\n"
                                 + "\n".join(os.path.basename(t.path) for t in busy), parent=self)
            return False
        if ask:
            olds = ", ".join(sorted(side.foreign))
            txt = (f"Renomear {len(moving)} som(ns) de {olds} para {folder} e salvar o banco agora (o atual vai para os backups)?")
            if files:
                txt += ("\n\nTambém troca as referências antigas nestes arquivos do personagem:\n"
                        + "\n".join(os.path.relpath(f, side.char.proj.root) for f in files))
            if clash:
                txt += f"\n\n{len(clash)} som(ns) ficam como estão: o nome novo já existe no banco."
            if not messagebox.askyesno("Corrigir nomes", txt, parent=self):
                return False
        for i, (code, lab) in moving.items():
            b.sounds[i][0] = code
            side.names[code] = lab
        side.foreign = {}
        side.dirty = True
        if not self.save(key):
            return False
        changed = []
        for path in files:
            proj = side.char.proj
            root = proj.load(path).clone()
            n_ch = 0
            for n in root.walk():
                for a in n.attrs:
                    v = a[1].replace("\\", "/").lower()
                    if a[0].lower() in pj.SOUND_KEYS and v in ref_map:
                        a[1] = ref_map[v]
                        n_ch += 1
            if n_ch:
                proj.save(path, root)
                changed.append(f"{os.path.basename(path)} ({n_ch})")
        if changed:
            try:
                import extras
                extras.reload_tabs(self.app, files)
            except Exception:
                pass
        self.fill(key)
        self.msg.configure(text=f"{len(moving)} som(ns) renomeados para char/{folder}/... e banco salvo."
                                + (f"  Referências trocadas em: {', '.join(changed)}." if changed else ""))
        return True

    def remove(self, key):
        if self.s[key].reserva is not None:
            return self._guard("Remover", key, self.r_remove, key)
        side, sel = self.s[key], self.picked(key)
        if not sel or side.bank is None:
            return
        if not messagebox.askyesno("Remover", f"Remover {len(sel)} som(ns) deste banco?\n\n(Só sai do arquivo ao salvar; há backup.)", parent=self):
            return
        keep = [i for i in range(len(side.bank.sounds)) if i not in set(sel)]
        side.bank = side.bank.rebuilt(keep)
        side.bank.path = side.path
        self.changed(key)

    def import_wav(self, key, adjust: bool = True):
        """Importa qualquer áudio: abre 'Ajustar som' (cortar/volume/fades/taxa) e grava em ADPCM mono, como o jogo.
        adjust=False converte direto (mono, 22050 Hz) sem abrir a janela."""
        import som_ajuste as sa
        import som_ajuste_ui as sau
        side = self.s[key]
        if side.reserva is not None:
            return self._guard("Importar", key, self.r_import, key, adjust)
        if side.bank is None:
            return self.msg.configure(text="Escolha um banco primeiro.")
        files = filedialog.askopenfilenames(parent=self, filetypes=sau.AUDIO_TYPES)
        added = []
        for p in files:
            base = os.path.basename(p)
            stem = re.sub(r"[^a-z0-9_+-]+", "_", os.path.splitext(base)[0].lower()).strip("_") or "som"
            try:
                x, rate = sa.load_file(p)
            except Exception as e:
                messagebox.showerror("Importar", f"{base}: {e}", parent=self)
                continue
            if adjust:
                r = sau.ajustar(self, f"Importar {base}", x, rate, f"{side.bank_name}_{stem}", ok_text="Importar",
                                note=f"Arquivo: {p}")
                if r is None:
                    continue
                pcm, out_rate = r
            else:
                out_rate = sa.DEFAULT_RATE
                pcm = sa.Ajuste(rate=out_rate).render(x, rate)
            name = self.ask_name(side, f"Nome para {base}", stem)
            if not name:
                continue
            code = zsnd.pjw_hash(name)
            if not self._make_room(side, {code}, "Importar"):
                continue
            side.bank.add_pcm(code, pcm.tolist(), out_rate, stem + ".wav")
            side.names[code] = name
            added.append(len(side.bank.sounds) - 1)
        if added:
            self.changed(key, added)
            self.msg.configure(text=f"{len(added)} som(ns) importados (mono, convertidos para o ADPCM do jogo). "
                                    "Falta 'Salvar banco'.")

    def adjust(self, key):
        """Ajusta o som marcado (cortar, volume, fades, velocidade, taxa) e troca o áudio no banco."""
        import som_ajuste as sa
        import som_ajuste_ui as sau
        if self.s[key].reserva is not None:
            return self._guard("Ajustar", key, self.r_adjust, key)
        side, sel = self.s[key], self.picked(key)
        if not sel or side.bank is None:
            return self.msg.configure(text="Marque um som para ajustar.")
        i = sel[0]
        lab = self.label(side, side.bank.sounds[i][0])
        try:
            x, rate = sa.from_bank(side.bank, i)
        except Exception as e:
            return messagebox.showinfo("Ajustar", str(e), parent=self)
        others = sum(1 for k in range(len(side.bank.sounds)) if side.bank.sample_of(k) == side.bank.sample_of(i)) - 1
        note = f"Som do banco: {lab}   ({side.bank.file_name(i)})"
        if sa.flags(side.bank, i) & sa.FLAG_LOOP:
            note += "   ·   som em loop (a marca de loop é mantida)"
        if others:
            note += f"   ·   o áudio é dividido com {others} outro(s) som(ns): só este muda"
        stem = re.sub(r"[^a-z0-9_+-]+", "_", lab.split("/")[-1].lower()).strip("_") if not lab.startswith("#") else             os.path.splitext(side.bank.file_name(i))[0]
        r = sau.ajustar(self, f"Ajustar {lab}", x, rate, f"{side.bank_name}_{stem}", ok_text="Aplicar no banco",
                        game_rate=rate, note=note)
        if r is None:
            return
        pcm, out_rate = r
        side.bank.replace_pcm(i, pcm.tolist(), out_rate)
        self.changed(key, [i])
        self.msg.configure(text=f"{lab} ajustado ({len(pcm) / out_rate:.2f} s, {out_rate} Hz). Falta 'Salvar banco'.")

    def export_wav(self, key):
        if self.s[key].reserva is not None:
            return self._guard("Exportar", key, self.r_export, key)
        side, sel = self.s[key], self.picked(key)
        if not sel or side.bank is None:
            return
        out = filedialog.askdirectory(parent=self, title="Pasta para os .wav")
        if not out:
            return
        used = set()
        for i in sel:
            lab = self.label(side, side.bank.sounds[i][0])
            base = re.sub(r"[^a-z0-9_+-]+", "_", lab.split("/")[-1].lower()).strip("_") if not lab.startswith("#") else \
                os.path.splitext(side.bank.file_name(i))[0]
            name, n = base, 2
            while name.lower() in used:
                name, n = f"{base}_{n}", n + 1
            used.add(name.lower())
            with open(os.path.join(out, name + ".wav"), "wb") as f:
                f.write(side.bank.wav_bytes(i))
        self.msg.configure(text=f"{len(sel)} arquivo(s) .wav gravados em {out}")

    def copy_ref(self, key):
        if self.s[key].reserva is not None:
            return self.msg.configure(text="Sons da reserva não têm referência no jogo: copie para o banco de um personagem primeiro.")
        side, sel = self.s[key], self.picked(key)
        refs = []
        for i in sel:
            lab = side.names.get(side.bank.sounds[i][0])
            if lab:
                base, var, n, plus = split_label(lab)
                if not plus and base not in refs:  # versões sorteadas: a referência é o nome sem o /***random***/N
                    refs.append(base)
        if not refs:
            return self.msg.configure(text="Selecione um som com nome conhecido (variações +1, +2 tocam junto com o nome principal).")
        self.clipboard_clear()
        self.clipboard_append("\n".join(refs))
        self.msg.configure(text="Copiado para a área de transferência: " + ", ".join(refs) + "   (cole em  sound = ... ; )")

    # ---- ações no banco de reserva (gravam na hora) --------------------------------------
    def _guard(self, title, key, fn, *args):
        """Ações da reserva mexem em arquivos (podem estar abertos em outro programa, ter sumido...): erro vira aviso
        na tela e as listas são relidas, em vez de um erro escondido no console."""
        try:
            return fn(*args)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(title, f"{type(e).__name__}: {e}", parent=self)
            for k, side in self.s.items():
                if side.reserva is not None:
                    self.fill(k)

    def _need_reserve(self, key, files=True):
        side = self.s[key]
        if side.reserva is None:
            self.msg.configure(text="Abra um banco de reserva neste lado (no topo da lista de personagens).")
            return None
        if files and not self.picked_files(key):
            self.msg.configure(text="Marque um som da reserva.")
            return None
        return side.reserva

    def r_import(self, key, adjust=True):
        import som_ajuste as sa
        import som_ajuste_ui as sau
        r = self._need_reserve(key, files=False)
        if r is None:
            return
        added = []
        for p in filedialog.askopenfilenames(parent=self, filetypes=sau.AUDIO_TYPES):
            base = os.path.basename(p)
            stem = os.path.splitext(base)[0]
            try:
                x, rate = sa.load_file(p)
            except Exception as e:
                messagebox.showerror("Importar", f"{base}: {e}", parent=self)
                continue
            if adjust:
                res = sau.ajustar(self, f"Importar {base} para a reserva {r.name}", x, rate, f"reserva_{r.name}_{stem}",
                                  ok_text="Salvar na reserva", note=f"Arquivo: {p}")
                if res is None:
                    continue
                pcm, out_rate = res
            else:
                out_rate = sa.DEFAULT_RATE
                pcm = sa.Ajuste(rate=out_rate).render(x, rate)
            added.append(r.add(pcm, out_rate, stem, origem=p))
        if added:
            self._rfill(key, added)
            self.msg.configure(text=f"{len(added)} som(ns) guardados na reserva {r.name}: " + ", ".join(added[:6]))

    def r_adjust(self, key):
        self.stop()  # o som tocando pode estar segurando o arquivo
        import som_ajuste_ui as sau
        r = self._need_reserve(key)
        if r is None:
            return
        f = self.picked_files(key)[0]
        x, rate = r.load(f)
        res = sau.ajustar(self, f"Ajustar {f} (reserva {r.name})", x, rate, f"reserva_{r.name}_{os.path.splitext(f)[0]}",
                          ok_text="Salvar na reserva", game_rate=rate, note=f"Reserva {r.name}: {f}")
        if res is None:
            return
        r.replace(f, res[0], res[1])
        self._rfill(key, [f])
        self.msg.configure(text=f"{f} ajustado na reserva ({len(res[0]) / res[1]:.2f} s, {res[1]} Hz).")

    def r_remove(self, key):
        self.stop()  # o som tocando pode estar segurando o arquivo
        r = self._need_reserve(key)
        if r is None:
            return
        fs = self.picked_files(key)
        if not messagebox.askyesno("Remover", f"Tirar {len(fs)} som(ns) da reserva {r.name}?\n\n(Vão para a Lixeira do Windows.)",
                                   parent=self):
            return
        for f in fs:
            r.remove(f)
        self._rfill(key)
        self.msg.configure(text=f"{len(fs)} som(ns) tirados da reserva {r.name}.")

    def r_rename(self, key):
        self.stop()  # o som tocando pode estar segurando o arquivo
        r = self._need_reserve(key)
        if r is None:
            return
        f = self.picked_files(key)[0]
        new = simpledialog.askstring("Renomear", "Novo nome do som na reserva:", initialvalue=os.path.splitext(f)[0], parent=self)
        if not new or not new.strip():
            return
        g = r.rename(f, new)
        self._rfill(key, [g])

    def r_tags(self, key):
        r = self._need_reserve(key)
        if r is None:
            return
        fs = self.picked_files(key)
        cur = next((s.tags for s in r.sons() if s.file == fs[0]), [])
        t = simpledialog.askstring("Etiquetas", f"Etiquetas para {len(fs)} som(ns), separadas por vírgula\n"
                                                "(ex.: azul, curto, impacto). Vazio tira as etiquetas.",
                                   initialvalue=", ".join(cur), parent=self)
        if t is None:
            return
        for f in fs:
            r.set_tags(f, t.split(","))
        self._rfill(key, fs)

    def r_export(self, key):
        r = self._need_reserve(key)
        if r is None:
            return
        out = filedialog.askdirectory(parent=self, title="Pasta para os .wav")
        if not out:
            return
        fs = self.picked_files(key)
        clash = [f for f in fs if os.path.exists(os.path.join(out, f))]
        if clash and not messagebox.askyesno("Exportar", f"{len(clash)} arquivo(s) já existem nessa pasta ({', '.join(clash[:4])}"
                                             + (" ..." if len(clash) > 4 else "") + ").\n\nSubstituir?", parent=self):
            fs = [f for f in fs if f not in clash]
        for f in fs:
            shutil.copy2(os.path.join(r.path, f), os.path.join(out, f))
        self.msg.configure(text=f"{len(fs)} arquivo(s) .wav copiados para {out}")

    def r_open_folder(self, key):
        r = self._need_reserve(key, files=False)
        if r is not None:
            os.startfile(r.path)

    def r_rename_bank(self, key):
        self.stop()  # o som tocando pode estar segurando o arquivo
        r = self._need_reserve(key, files=False)
        if r is None:
            return
        new = simpledialog.askstring("Renomear banco", "Novo nome do banco de reserva:", initialvalue=r.name, parent=self)
        if not new or not new.strip():
            return
        try:
            r2 = rs.rename_bank(r, new)
        except (ValueError, OSError) as e:
            return messagebox.showerror("Renomear banco", str(e), parent=self)
        for k, side in self.s.items():
            if side.reserva is not None and os.path.normcase(side.reserva.path) == os.path.normcase(r.path):
                side.reserva, side.path = r2, r2.path
        self._reload_lists()
        for k in self.s:
            if self.s[k].reserva is not None:
                self.fill(k)

    def r_delete_bank(self, key):
        self.stop()  # o som tocando pode estar segurando o arquivo
        r = self._need_reserve(key, files=False)
        if r is None:
            return
        n = len(r.sons())
        if not messagebox.askyesno("Apagar banco", f"Apagar o banco de reserva {r.name} com {n} som(ns)?\n\n"
                                                   "(A pasta vai para a Lixeira do Windows.)", parent=self):
            return
        rs.delete_bank(r)
        for k, side in self.s.items():
            if side.reserva is not None and os.path.normcase(side.reserva.path) == os.path.normcase(r.path):
                side.reserva, side.path = None, ""
                self.w[k]["char"].set("")
                self.fill(k)
        self._reload_lists()
        self.msg.configure(text=f"Banco de reserva {r.name} apagado (Lixeira).")

    def _copy_reserve(self, a, b, move=False):
        """Cópias que envolvem um banco de reserva: reserva -> personagem, personagem -> reserva, reserva -> reserva."""
        import numpy as np
        import som_ajuste as sa
        src, dst = self.s[a], self.s[b]
        if dst.bank is None and dst.reserva is None:
            return self.msg.configure(text="Escolha o banco de destino do outro lado.")
        if os.path.normcase(src.path or "") == os.path.normcase(dst.path or ""):
            return self.msg.configure(text="Os dois lados estão no mesmo banco.")
        if src.reserva is not None:
            fs = self.picked_files(a)
            if not fs:
                return self.msg.configure(text="Selecione os sons de um lado.")
            if dst.reserva is not None:  # reserva -> reserva
                added = []
                for f in fs:
                    x, rate = src.reserva.load(f)
                    pcm = (np.clip(x, -1, 1) * 32767).round().astype(np.int16)
                    g = dst.reserva.add(pcm, rate, os.path.splitext(f)[0], origem=f"reserva {src.reserva.name}")
                    tags = next((x.tags for x in src.reserva.sons() if x.file == f), [])
                    if tags:
                        dst.reserva.set_tags(g, tags)
                    added.append(g)
                self._rfill(b, added)
                return self.msg.configure(text=f"{len(added)} som(ns) copiados para a reserva {dst.reserva.name}.")
            # reserva -> personagem: nome char/<banco>/<nome>, ADPCM mono
            renaming = bool(self.rename_copy.get())
            plan, failed = [], []
            for f in fs:  # converte tudo ANTES de mexer no banco: um arquivo ruim não deixa o banco pela metade
                stem = re.sub(r"[^a-z0-9_+-]+", "_", rs._fold(os.path.splitext(f)[0])).strip("_") or "som"
                try:
                    x, rate = src.reserva.load(f)
                    out_rate = rate if rate in sa.GAME_RATES else sa.DEFAULT_RATE
                    pcm = sa.Ajuste(rate=out_rate).render(x, rate)
                except Exception as e:  # noqa: BLE001
                    failed.append(f"{f}: {e}")
                    continue
                name = self.ask_name(dst, f"Nome de {f} no banco", stem) if renaming else f"char/{dst.bank_name}/{stem}"
                if name:
                    plan.append((stem + ".wav", zsnd.pjw_hash(name), name, pcm, out_rate))
            if failed:
                messagebox.showerror("Copiar", "Não foi possível ler (ficaram de fora):\n\n" + "\n".join(failed[:8]), parent=self)
            codes = {p[1] for p in plan}
            if len(codes) != len(plan):
                return messagebox.showerror("Copiar", "Dois sons iriam para o mesmo nome no destino; renomeie antes.", parent=self)
            if not plan or not self._make_room(dst, codes, "Copiar"):
                return
            start = len(dst.bank.sounds)
            for fname, code, name, pcm, out_rate in plan:
                dst.bank.add_pcm(code, pcm.tolist(), out_rate, fname)
                dst.names[code] = name
            self.changed(b, range(start, len(dst.bank.sounds)))
            return self.msg.configure(text=f"{len(plan)} som(ns) copiados para {os.path.basename(dst.path)}"
                                           + (" (a reserva mantém os sons)" if move else "") + ": "
                                           + ", ".join(p[2] for p in plan[:6]) + (" ..." if len(plan) > 6 else "")
                                           + "   Falta 'Salvar banco'.")
        # personagem -> reserva: WAV com o nome legível; músicas (estéreo) ficam de fora
        sel = self.picked(a)
        if not sel or src.bank is None:
            return self.msg.configure(text="Selecione os sons de um lado.")
        stereo = [i for i in sel if sa.is_stereo(src.bank, i)]
        added, moved = [], set()
        for i in sel:
            if i in stereo:
                continue
            lab = self.label(src, src.bank.sounds[i][0])
            stem = split_label(lab)[0].split("/")[-1] if not lab.startswith("#") else os.path.splitext(src.bank.file_name(i))[0]
            pcm = np.asarray(src.bank.pcm(i), np.int16)
            added.append(dst.reserva.add(pcm, src.bank.rate(i), stem, origem=f"{src.bank_name}: {lab}"))
            moved.add(i)
        if added:
            self._rfill(b, added)
        if move and moved:
            src.bank = src.bank.rebuilt([i for i in range(len(src.bank.sounds)) if i not in moved])
            src.bank.path = src.path
            self.changed(a)
        txt = f"{len(added)} som(ns) guardados na reserva {dst.reserva.name}" + (" (salve o banco de origem)" if move and moved else "")
        if stereo:
            txt += f". {len(stereo)} som(ns) estéreo (música da fase) ficaram de fora: use o módulo Músicas."
        self.msg.configure(text=txt + ".")

    # ---- gravar ------------------------------------------------------------------------
    def save(self, key) -> bool:
        side = self.s[key]
        if side.bank is None or not side.path:
            return False
        b = side.bank
        b.sort_tables()
        data = b.to_bytes()
        os.makedirs(os.path.dirname(side.path), exist_ok=True)
        tmp = side.path + ".novo~"
        try:
            with open(tmp, "wb") as f:
                f.write(data)
            chk = zsnd.Bank(tmp)
            if len(chk.sounds) != len(b.sounds) or any(chk.sounds[i][0] != b.sounds[i][0] or chk.audio(i) != b.audio(i)
                                                       for i in range(len(b.sounds))):
                raise zsnd.ZsndError("o arquivo gerado não confere com o que está na tela")
            proj = side.proj or self.app.project_for_path(side.path)
            proj.backup(side.path)
            os.replace(tmp, side.path)
        except Exception as e:
            if os.path.isfile(tmp):
                os.remove(tmp)
            messagebox.showerror("Salvar banco", f"Nada foi gravado.\n\n{e}", parent=self)
            return False
        names = side.names
        side.bank = zsnd.Bank(side.path)
        side.names = names
        side.dirty = False
        for k, other in self.s.items():  # o mesmo banco aberto dos dois lados
            if other is not side and other.path == side.path:
                other.bank, other.names, other.dirty = zsnd.Bank(side.path), dict(names), False
                self.fill(k)
        side.paths = [(os.path.basename(p) if l.startswith("(novo)") and p == side.path else l, p) for l, p in side.paths]
        self.w[key]["bank"].configure(values=[p[0] for p in side.paths])
        self.fill(key)
        self.app.status(f"Banco de som salvo: {side.path}  ({len(b.sounds)} sons; o anterior foi para os backups)")
        self.msg.configure(text=f"Salvo: {os.path.basename(side.path)} com {len(b.sounds)} sons.")
        return True

    def ask_discard(self, key) -> bool:
        side = self.s[key]
        if not side.dirty:
            return True
        r = messagebox.askyesnocancel("Banco alterado", f"Salvar as alterações em {os.path.basename(side.path)}?", parent=self)
        if r is None:
            return False
        return self.save(key) if r else True

    def close(self):
        for k in ("A", "B"):
            if not self.ask_discard(k):
                return
        self.stop()
        import shutil
        shutil.rmtree(self._tmp, ignore_errors=True)
        self.destroy()
