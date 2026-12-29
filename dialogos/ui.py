"""Janela do editor de diálogos: lista de conversas, roteiro editável e painéis de elenco/retrato, voz e chamadas.

Recebe um 'host' com .proj (o App do MUA Studio ou o StandaloneHost de __main__.py). Não importa app.py.
"""
from __future__ import annotations

import os
import re
import tempfile
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog, font as tkfont

import theme as th
import extras

from . import core, roteiro

try:
    import winsound
except ImportError:  # pragma: no cover
    winsound = None

HELP = roteiro.__doc__.split("Exemplo:", 1)[1]
NAME_LINE = re.compile(r"^(\s*)(>\s*)?([^\s:%|>()#]+)\s*$")
SCRIPT_FONT = ("Courier New", 11)  # máquina de escrever, como roteiro de cinema
# recuos do roteiro (em caracteres, como no papel): fala 10, indicação 16, nome 22; largura da fala ~36
COL_DIALOG, COL_PAREN, COL_NAME, DIALOG_WIDTH = 10, 16, 22, 36


def _lbl(parent, text="", kind="fg", font=None, **kw):
    bg = kw.pop("bg", th.PANEL)
    fg = {"fg": th.FG, "dim": th.DIM, "strong": th.STRONG, "warn": th.WARN_SOFT, "ok": th.OK, "err": th.ERR_SOFT}[kind]
    return tk.Label(parent, text=text, bg=bg, fg=fg, font=font or th.UI, anchor="w", justify="left", **kw)


def _autowrap(root):
    """Labels com quebra de linha acompanham a largura do pai (nada cortado quando o painel é estreito)."""
    for w in root.winfo_children():
        if isinstance(w, tk.Label) and int(str(w.cget("wraplength")) or 0) > 0:
            w.master.bind("<Configure>", lambda e, w=w: w.winfo_exists() and w.configure(wraplength=max(120, e.width - 24)),
                          add="+")
        else:
            _autowrap(w)


def _tree(parent, cols, heads, widths, stretch=(), show="tree headings", mode="browse"):
    f = ttk.Frame(parent)
    t = ttk.Treeview(f, columns=cols, show=show, selectmode=mode)
    for c, h, w in zip(cols, heads, widths):
        t.heading(c, text=h)
        t.column(c, width=th.px(w), stretch=c in stretch)
    sb = ttk.Scrollbar(f, orient="vertical", command=t.yview)
    t.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    t.pack(fill="both", expand=True)
    th.tree_tooltips(t)
    return f, t


class DialogWindow(tk.Toplevel):
    def __init__(self, host, master=None):
        super().__init__(master or (host if isinstance(host, tk.Misc) else tk._get_default_root()))
        self.host, self.proj = host, host.proj
        self.title("Diálogos (roteiro)")
        self.configure(bg=th.PANEL)
        extras.fit(self, 1400, 880, key="dialogos")
        th.dialog_header(self, "Diálogos  ·  roteiro das conversas", "edit", th.PURPLE)
        self.cid: str | None = None
        self.maps: list[str] = []
        self.root_node = None
        self._hl_job = None
        self._tmp = tempfile.mkdtemp(prefix="mua_dialogos_")
        self.protocol("WM_DELETE_WINDOW", self.close)

        pw = ttk.Panedwindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=8, pady=(6, 8))
        self._build_list(pw)
        self._build_editor(pw)
        self._build_side(pw)
        self.fill_list()
        # a primeira leitura dos scripts (quem chama cada conversa) demora: faz em segundo plano
        threading.Thread(target=lambda: core.scripts_index(self.proj), daemon=True).start()

    # ================================================================== lista de conversas
    def _build_list(self, pw):
        left = tk.Frame(pw, bg=th.PANEL, width=th.px(260))
        left.pack_propagate(False)
        self.q = tk.StringVar()
        se = th.SearchEntry(left, self.q, "Filtrar conversas ou @Falante", bg=th.BG)
        se.pack(fill="x", padx=8, pady=(8, 4))
        th.tooltip(se.entry, "Digite para filtrar pelo nome da conversa.\nEnter: busca também dentro das falas.\n@Nome: só as conversas em que esse personagem fala.")
        se.entry.bind("<Return>", lambda e: self.fill_list(deep=True))
        self.q.trace_add("write", lambda *a: self._schedule_fill())
        self.list_info = _lbl(left, "", "dim", th.UI_XS)
        self.list_info.pack(fill="x", padx=8)
        lf, self.lt = _tree(left, (), (), ())
        self.lt.heading("#0", text="Ato / zona / mapa / conversa")
        lf.pack(fill="both", expand=True, padx=(8, 0), pady=(2, 8))
        self.lt.bind("<<TreeviewSelect>>", lambda e: self._list_picked())
        pw.add(left, weight=1)
        self._fill_job = None

    def _schedule_fill(self):
        if self._fill_job:
            self.after_cancel(self._fill_job)
        self._fill_job = self.after(250, self.fill_list)

    def fill_list(self, deep: bool = False, select: str | None = None):
        self._fill_job = None
        q = self.q.get().strip()
        ids = core.list_conversations(self.proj)
        shown = ids
        if q.startswith("@") and len(q) > 1:
            texts = core.conversation_texts(self.proj)
            rx = re.compile(r"^\s*(>\s*)?" + re.escape(q[1:].strip()) + r"\s*$", re.I | re.M)
            shown = [c for c in ids if rx.search(texts.get(c, ""))]
        elif q:
            low = q.lower()
            shown = [c for c in ids if low in c.lower()]
            if deep or not shown:
                texts = core.conversation_texts(self.proj)
                shown = sorted(set(shown) | {c for c in ids if low in texts.get(c, "").lower()}, key=str.lower)
        self.lt.delete(*self.lt.get_children())
        nodes = {}
        for cid in shown:
            parts = cid.split("/")
            parent = ""
            for i, p in enumerate(parts[:-1]):
                key = "/".join(parts[:i + 1])
                if key not in nodes:
                    nodes[key] = self.lt.insert(parent, "end", iid="d:" + key, text=p, open=bool(q) or i == 0)
                parent = nodes[key]
            self.lt.insert(parent, "end", iid="c:" + cid, text=parts[-1], image=th.status_img("game", 12, 6))
        self.list_info.configure(text=f"{len(shown)} de {len(ids)} conversas" + ("   (busca nas falas)" if q and (deep or q.startswith("@")) else ""))
        sel = select or self.cid
        if sel and self.lt.exists("c:" + sel):
            self.lt.see("c:" + sel)
            self.lt.selection_set("c:" + sel)

    def _list_picked(self):
        sel = [i for i in self.lt.selection() if i.startswith("c:")]
        if not sel or sel[0][2:] == self.cid:
            return
        if not self.confirm_discard():
            self.after_idle(lambda: self.fill_list(select=self.cid))
            return
        self.open(sel[0][2:])

    # ================================================================== editor de roteiro
    def _build_editor(self, pw):
        self.edit_pane = th.DetailPane(pw, "edit", "Nenhuma conversa escolhida",
                                       "Escolha uma conversa na lista para ler e editar como roteiro, ou crie uma nova.",
                                       action=self.new_conversation, action_label="Nova conversa...")
        self.edit_pane.configure(width=th.px(620))
        pw.add(self.edit_pane, weight=4)
        mid = self.edit_pane.body
        self.title_lbl = _lbl(mid, "", "strong", th.UI_B)
        self.title_lbl.pack(fill="x", padx=10, pady=(8, 0))
        self.where_lbl = _lbl(mid, "", "dim", th.UI_S)
        self.where_lbl.pack(fill="x", padx=10)
        self.where_lbl.bind("<Configure>", lambda e: self.where_lbl.configure(wraplength=max(th.px(200), e.width - 4)))
        bar = self.bar = th.ActionBar(mid)
        bar.pack(fill="x", padx=10, pady=(6, 2))
        self.save_btn = bar.primary("Salvar  (Ctrl+S)", self.save)
        bar.secondary("Recarregar", lambda: self.cid and self.confirm_discard() and self.open(self.cid),
                      tip="Lê a conversa de novo do arquivo, descartando o que não foi salvo.")
        bar.more([("Nova conversa...", self.new_conversation, False), ("Como escrever", self.show_help, False)])
        fl = th.Flow(mid)
        fl.pack(fill="x", padx=10, pady=(0, 4))
        fl.add(_lbl(fl, "Inserir:", "dim", th.UI_S))
        fl.add(th.Button(fl, text="+ Fala", command=lambda: self.insert_snippet("NOME\nTexto da fala.")))
        fl.add(th.Button(fl, text="+ Resposta", command=lambda: self.insert_snippet("> PLAYER\nResposta do jogador.")))
        fl.add(th.Button(fl, text="+ Escolhas", command=self.insert_choices))
        fl.add(th.Button(fl, text="+ FIM", command=lambda: self.insert_snippet("FIM")))
        self.itab = tk.BooleanVar(value=False)
        c = th.Check(mid, text="gravar também no .itab (italiano)", variable=self.itab)
        c.pack(anchor="w", padx=10)
        th.tooltip(c, "Sem isto o italiano continua com o texto antigo da conversa.")
        box = tk.Frame(mid, bg=th.BG)
        box.pack(fill="both", expand=True, padx=10, pady=6)
        self.txt = tk.Text(box, bg=th.BG, fg=th.FG, insertbackground=th.FG, font=SCRIPT_FONT, wrap="word", undo=True,
                           borderwidth=0, highlightthickness=0, padx=th.px(28), pady=th.px(18), tabs=(th.px(32),),
                           selectbackground=th.SEL, selectforeground=th.SEL_FG, spacing1=0, spacing3=0)
        sb = ttk.Scrollbar(box, orient="vertical", command=self.txt.yview)
        self.txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.txt.pack(fill="both", expand=True)
        t = self.txt
        self._cw = tkfont.Font(font=SCRIPT_FONT).measure("0")
        bold = SCRIPT_FONT + ("bold",)
        t.tag_configure("scene", foreground=th.ACCENT, font=bold)
        t.tag_configure("speaker", font=bold)
        t.tag_configure("choice", foreground=th.PURPLE, font=bold)
        t.tag_configure("param", foreground=th.DIM)
        t.tag_configure("dialog", foreground=th.STRONG)
        t.tag_configure("end", foreground=th.ERR_SOFT, font=bold, justify="right")
        t.tag_configure("raw", foreground=th.FAINT)
        t.tag_configure("comment", foreground=th.SYN_COMMENT, font=SCRIPT_FONT + ("italic",))
        t.tag_configure("error", background=th.ERR_BG)
        t.tag_configure("cur", background=th.CURLINE)
        t.tag_lower("cur")
        self._layout_tags: set[str] = set()
        t.bind("<Configure>", lambda e: self._relayout(), add="+")
        for seq in ("<Control-s>", "<Control-S>"):
            t.bind(seq, lambda e: (self.save(), "break")[1])
        t.bind("<Tab>", lambda e: (t.insert("insert", "    "), "break")[1])
        t.bind("<<Modified>>", lambda e: self._modified())
        t.bind("<KeyRelease>", lambda e: (self._schedule_hl(), self._cursor_moved()), add="+")
        t.bind("<ButtonRelease-1>", lambda e: self._cursor_moved(), add="+")
        self.bind("<Control-s>", lambda e: self.save())
        self.msg = _lbl(mid, "", "dim", th.UI_S, wraplength=th.px(760))
        self.msg.pack(fill="x", padx=10, pady=(0, 8))
        self._colors: dict[str, str] = {}

    def show_help(self):
        d = tk.Toplevel(self)
        d.title("Como escrever o roteiro")
        d.configure(bg=th.PANEL)
        extras.fit(d, 820, 640)
        t = extras._text(d)
        t.pack(fill="both", expand=True, padx=12, pady=12)
        extras.show_plan(t, "COMO ESCREVER\n" + HELP.replace("\n    ", "\n"))

    def _block_bounds(self, lineno: int | None = None):
        """(primeira, última) linha do bloco onde está o cursor (blocos são separados por linha em branco)."""
        t = self.txt
        lines = t.get("1.0", "end-1c").split("\n")
        i = lineno or int(t.index("insert").split(".")[0])
        i = max(1, min(i, len(lines)))
        if not lines[i - 1].strip():
            return None
        a = i
        while a > 1 and lines[a - 2].strip():
            a -= 1
        b = i
        while b < len(lines) and lines[b].strip():
            b += 1
        return a, b, lines

    def _insert_blocks(self, blocks: list[str]):
        """Põe blocos novos (texto com \\n; recuo relativo ao bloco atual) logo depois do bloco do cursor."""
        t = self.txt
        bb = self._block_bounds()
        if bb:
            a, b, lines = bb
            ind = re.match(r"^\s*", lines[a - 1]).group(0)
            pos = f"{b}.end"
        else:
            ind, pos = "", "insert"
        text = "".join("\n\n" + "\n".join(ind + x for x in blk.split("\n")) for blk in blocks)
        t.edit_separator()
        t.insert(pos, text if bb else text.lstrip("\n") + "\n")
        t.edit_separator()
        self.highlight()

    def insert_snippet(self, text: str):
        self._insert_blocks([text])

    def insert_choices(self):
        self._insert_blocks(["> PLAYER\nPrimeira escolha.", "    NOME\n    O que acontece depois dela.", "    FIM",
                             "> PLAYER\nSegunda escolha.", "    NOME\n    O que acontece depois dela.", "    FIM"])

    # ---- abrir / salvar -----------------------------------------------------------------
    def open(self, cid: str):
        try:
            root = core.load_conversation(self.proj, cid)
            text = roteiro.format_script(root)
        except Exception as e:
            return messagebox.showerror("Abrir conversa", f"Não consegui abrir {cid}: {e}", parent=self)
        self.cid, self.root_node = cid, root
        self.edit_pane.show(True)
        self.side_pane.show(True)
        self.maps = core.maps_of(self.proj, cid)
        self.title_lbl.configure(text=cid.rsplit("/", 1)[-1])
        self.where_lbl.configure(text=f"conversations/{cid}.engb    ·    mapa: " + (", ".join(self.maps) or "nenhum mapa carrega esta conversa"))
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", text)
        self.txt.edit_reset()
        self.txt.edit_modified(False)
        self.txt.mark_set("insert", "1.0")
        self.highlight()
        self.refresh_side()
        self._cursor_moved()
        self.msg.configure(text="", fg=th.DIM)
        if not self.lt.selection() or self.lt.selection()[0] != "c:" + cid:
            self.fill_list(select=cid)

    def confirm_discard(self) -> bool:
        if self.cid and self.txt.edit_modified():
            return messagebox.askyesno("Alterações não salvas", f"Descartar as alterações em {self.cid.rsplit('/', 1)[-1]}?",
                                       parent=self)
        return True

    def close(self):
        if self.confirm_discard():
            if winsound is not None:
                try:
                    winsound.PlaySound(None, 0)
                except Exception:
                    pass
            self.destroy()

    def _modified(self):
        if self.cid:
            dirty = self.txt.edit_modified()
            self.title_lbl.configure(text=self.cid.rsplit("/", 1)[-1] + ("   •  não salvo" if dirty else ""))

    def _known_names(self) -> list[str]:
        """Grafias para desfazer as MAIÚSCULAS ao salvar: as da conversa aberta, depois herostat/npcstat."""
        own = list(roteiro.speakers(self.root_node)) if self.root_node is not None else []
        if not hasattr(self, "_char_names"):
            self._char_names = [n for n, _d, _k in core.characters(self.proj)]
        return own + ["PLAYER", "BLANK"] + self._char_names

    def parse(self):
        """Roteiro -> árvore. Marca a linha com erro e devolve None se não der."""
        self.txt.tag_remove("error", "1.0", "end")
        try:
            return roteiro.parse_script(self.txt.get("1.0", "end-1c"), self._known_names())
        except roteiro.ScriptError as e:
            self.txt.tag_add("error", f"{e.line}.0", f"{e.line}.end+1c")
            self.txt.see(f"{e.line}.0")
            self.msg.configure(text=f"Erro na linha {e.line}: {e.msg}", fg=th.ERR_SOFT)
            return None

    def save(self):
        if not self.cid:
            return
        root = self.parse()
        if root is None:
            return
        try:
            files = core.save_conversation(self.proj, self.cid, root, also_itab=self.itab.get())
        except Exception as e:
            import crashlog
            crashlog.log_exception("Diálogos: Salvar", e)
            return messagebox.showerror("Salvar", f"Nada foi gravado: {e}", parent=self)
        self.root_node = root
        self.txt.edit_modified(False)
        self._modified()
        warn = core.check(self.proj, self.cid, root, self.maps)
        self.refresh_side()
        names = ", ".join(os.path.basename(f) for f in files)
        self.msg.configure(text=f"Salvo: {names} (backup na pasta de backups)." + (("   Atenção: " + " | ".join(warn)) if warn else ""),
                           fg=th.WARN_SOFT if warn else th.OK)
        if hasattr(self.host, "editors"):
            try:
                extras.reload_tabs(self.host, files)
            except Exception:
                pass

    # ---- cores --------------------------------------------------------------------------
    def _schedule_hl(self):
        if self._hl_job:
            self.after_cancel(self._hl_job)
        self._hl_job = self.after(200, self.highlight)

    def _speaker_color(self, name: str) -> str:
        if name.lower() in core.SPECIAL:
            return th.DIM
        if name not in self._colors:
            self._colors[name] = th.char_color(name)
            self.txt.tag_configure("sp_" + name, foreground=self._colors[name])
        return self._colors[name]

    def _lay(self, role: str, level: int) -> str:
        """Tag de recuo de um papel (nome, indicação, fala) num nível de escolha; as linhas quebradas ficam alinhadas."""
        tag = f"lay_{role}_{level}"
        if tag not in self._layout_tags:
            self._layout_tags.add(tag)
            self._conf_lay(tag, role, level)
        return tag

    def _conf_lay(self, tag, role, level):
        cw = self._cw
        col = {"name": COL_NAME, "paren": COL_PAREN, "dialog": COL_DIALOG, "choice": COL_NAME}.get(role, 0)
        width = max(self.txt.winfo_width() - 2 * th.px(28), cw * 60)
        right = max(0, width - cw * (COL_DIALOG + DIALOG_WIDTH + level * 4)) if role == "dialog" else 0
        self.txt.tag_configure(tag, lmargin1=cw * col, lmargin2=cw * (col + level * 4), rmargin=right)

    def _relayout(self):
        for tag in self._layout_tags:
            _, role, level = tag.split("_")
            self._conf_lay(tag, role, int(level))

    def highlight(self):
        self._hl_job = None
        t = self.txt
        for tag in ("scene", "speaker", "choice", "param", "dialog", "end", "raw", "comment") + \
                tuple("sp_" + n for n in self._colors) + tuple(self._layout_tags):
            t.tag_remove(tag, "1.0", "end")
        lines = t.get("1.0", "end-1c").split("\n")
        first = True
        kind = ""
        for i, line in enumerate(lines, 1):
            body = line.lstrip()
            col = len(line) - len(body)
            level = col // 4
            a, e = f"{i}.0", f"{i}.end"
            if not body:
                first = True
                continue
            if body.startswith("#"):
                t.tag_add("comment", a, e)
                continue
            if first:
                first = False
                if re.match(r"^(==\s*)?CENA\b", body, re.I):
                    kind = "scene"
                    t.tag_add("scene", a, e)
                elif body == "FIM" or body.startswith("FIM:"):
                    kind = "end"
                    t.tag_add("end", a, e)
                else:
                    kind = "speech"
                    c = col
                    if body.startswith(">"):
                        t.tag_add("choice", f"{i}.{col}", f"{i}.{col + 1}")
                        rest = body[1:]
                        c = col + 1 + (len(rest) - len(rest.lstrip()))
                        body = rest.lstrip()
                    t.tag_add(self._lay("name", level), a, e)
                    if body.startswith("|") or body == "...":
                        t.tag_add("raw", f"{i}.{c}", e)
                    else:
                        self._speaker_color(body)
                        t.tag_add("speaker", f"{i}.{c}", e)
                        t.tag_add("sp_" + body, f"{i}.{c}", e)
                continue
            if body.startswith("("):
                t.tag_add("param", a, e)
                if kind == "speech":
                    t.tag_add(self._lay("paren", level), a, e)
            elif kind == "speech":
                t.tag_add("dialog", a, e)
                t.tag_add(self._lay("dialog", level), a, e)

    # ---- linha do cursor ----------------------------------------------------------------------
    def _speech_at_cursor(self):
        """(1ª linha do bloco, falante, linha do (voz: ...) ou None, valor da voz, recuo, última linha do bloco)."""
        bb = self._block_bounds()
        if not bb:
            return None
        a, b, lines = bb
        head = lines[a - 1]
        body = head.strip()
        if re.match(r"^(==\s*)?CENA\b", body, re.I) or body == "FIM" or body.startswith("FIM:") or body.startswith("#"):
            return None
        ind = len(head) - len(head.lstrip())
        m = NAME_LINE.match(head)
        speaker = m.group(3) if m else ""
        vline, voice = None, ""
        for j in range(a + 1, b + 1):
            pm = re.match(r"^\s*\((voz|soundtoplay)\s*:\s*(.*)\)\s*$", lines[j - 1], re.I)
            if pm:
                vline, voice = j, pm.group(2).strip()
        return a, speaker, vline, voice, ind, b

    def _cursor_moved(self):
        t = self.txt
        t.tag_remove("cur", "1.0", "end")
        info = self._speech_at_cursor()
        if not info:
            self.voice_lbl.configure(text="Clique numa fala ou resposta do roteiro.")
            self.voice_state.configure(text="")
            return
        i, speaker, vline, voice, _ind, last = info
        t.tag_add("cur", f"{i}.0", f"{last}.end+1c")
        self.voice_lbl.configure(text=f"Linha {i}: {speaker or '(sem falante)'}\nvoz: {voice or '(nenhuma)'}")
        tb, _pre, why = core.voice_target(self.proj, speaker, self.maps)
        if not voice:
            self.voice_state.configure(text="Sem voz: a fala aparece só como texto.\nUma voz nova iria para o " + why + ".",
                                       fg=th.DIM)
            return
        found = core.find_voice(self.proj, voice, self.maps)
        if found:
            self.voice_state.configure(text=f"Está em {os.path.basename(found)}.", fg=th.OK)
        else:
            self.voice_state.configure(text="NÃO está no banco de voz do mapa nem no do personagem: a fala fica muda.",
                                       fg=th.WARN_SOFT)

    # ================================================================== painel da direita
    def _build_side(self, pw):
        self.side_pane = th.DetailPane(pw, "people", "Elenco e voz",
                                       "Quem fala, a voz de cada fala e quem chama a conversa aparecem aqui depois que você abrir uma.")
        self.side_pane.configure(width=th.px(400))
        self.side_pane.empty_text.configure(wraplength=th.px(300))
        self.side_pane.pack_propagate(False)
        pw.add(self.side_pane, weight=2)
        right = self.side_pane.body
        nb = ttk.Notebook(right)
        nb.pack(fill="both", expand=True, padx=(0, 4), pady=4)
        self.side_nb = nb
        f1, f2, f3 = ttk.Frame(nb), ttk.Frame(nb), ttk.Frame(nb)
        nb.add(f1, text=" Elenco e retratos ")
        nb.add(f2, text=" Voz ")
        nb.add(f3, text=" Quem chama ")

        # elenco
        _lbl(f1, "Quem fala nesta conversa. O retrato (HUD) precisa estar no pacote do mapa.", "dim", th.UI_S,
             wraplength=th.px(410)).pack(fill="x", padx=8, pady=(8, 4))
        cf, self.ct = _tree(f1, ("char", "hud"), ("Personagem", "Retrato"), (150, 110), stretch=("char",))
        self.ct.heading("#0", text="Falante")
        self.ct.column("#0", width=th.px(120))
        self.ct.tag_configure("warn", foreground=th.WARN_SOFT)
        self.ct.tag_configure("dim", foreground=th.FAINT)
        cf.pack(fill="both", expand=True, padx=8)
        fl = th.Flow(f1)
        fl.pack(fill="x", padx=8, pady=6)
        fl.add(th.Button(fl, text="Trocar falante...", command=self.swap_speaker))
        fl.add(th.Button(fl, text="Pôr retratos no mapa", command=self.fix_huds))
        fl.add(th.Button(fl, text="Outras falas dele", command=self.other_lines))
        self.check_lbl = _lbl(f1, "", "warn", th.UI_S, wraplength=th.px(410))
        self.check_lbl.pack(fill="x", padx=8, pady=(0, 8))

        # voz
        self.voice_lbl = _lbl(f2, "", "fg", th.UI_S, wraplength=th.px(410))
        self.voice_lbl.pack(fill="x", padx=8, pady=(10, 2))
        self.voice_state = _lbl(f2, "", "dim", th.UI_S, wraplength=th.px(410))
        self.voice_state.pack(fill="x", padx=8, pady=(0, 6))
        fv = th.Flow(f2)
        fv.pack(fill="x", padx=8)
        fv.add(th.Button(fv, text="Ouvir", command=self.play))
        fv.add(th.Button(fv, text="Parar", command=lambda: winsound and winsound.PlaySound(None, 0)))
        fv.add(th.Button(fv, text="Importar .wav...", style="Accent.TButton", command=self.import_wav))
        fv.add(th.Button(fv, text="Tirar a voz", command=self.remove_voice))
        self.bank_lbl = _lbl(f2, "", "dim", th.UI_XS, wraplength=th.px(410))
        self.bank_lbl.pack(fill="x", padx=8, pady=(10, 0))
        _lbl(f2, "Importar põe o áudio no banco de voz do mapa (<som do mapa>_v.zss) com o nome da voz da fala; se a "
                 "fala não tiver voz, cria um nome. O .wav pode ser 16 bits mono 22050 Hz (outros são convertidos).",
             "dim", th.UI_XS, wraplength=th.px(410)).pack(fill="x", padx=8, pady=(10, 0))

        # quem chama
        _lbl(f3, "Scripts que disparam esta conversa. startCharConversation(genérica, herói, especial): a especial "
                 "só toca se o herói estiver no time.", "dim", th.UI_S, wraplength=th.px(410)).pack(fill="x", padx=8, pady=(8, 4))
        kf, self.kt = _tree(f3, ("role", "hero"), ("Papel", "Herói"), (80, 100), stretch=("hero",))
        self.kt.heading("#0", text="Script")
        self.kt.column("#0", width=th.px(150))
        self.kt.tag_configure("warn", foreground=th.WARN_SOFT)
        kf.pack(fill="both", expand=True, padx=8)
        fk = th.Flow(f3)
        fk.pack(fill="x", padx=8, pady=6)
        fk.add(th.Button(fk, text="Versão para um herói...", style="Accent.TButton", command=self.hero_version))
        fk.add(th.Button(fk, text="Trocar herói...", command=self.swap_hero))
        fk.add(th.Button(fk, text="Abrir script", command=self.open_script))
        fk.add(th.Button(fk, text="Copiar chamada", command=self.copy_call))
        self.call_lbl = _lbl(f3, "", "dim", th.UI_XS, wraplength=th.px(410))
        self.call_lbl.pack(fill="x", padx=8, pady=(0, 8))
        self.callers = []
        _autowrap(right)

    def _bank(self):
        for rel in self.maps:
            b = core.voice_bank_of(self.proj, rel)
            if b:
                return b
        return None

    def refresh_side(self):
        root = self.parse() or self.root_node
        self.ct.delete(*self.ct.get_children())
        self.cast = core.cast(self.proj, root, self.maps) if root is not None else []
        for d in self.cast:
            if d["token"].lower() == "blank":
                continue
            if d["special"]:
                hud, tags = ("(herói ativo)" if d["token"].lower() == "player" else "-"), ("dim",)
            elif not d["name"]:
                hud, tags = "não é personagem", ("warn",)
            elif not d["skin"]:
                hud, tags = "sem skin", ("warn",)
            elif d["missing_in"]:
                hud, tags = "falta no mapa", ("warn",)
            else:
                hud, tags = "ok" + ("" if d["hud_file"] else " (igb ausente)"), ()
            who = f"{d['display']} ({d['kind']})" if d["name"] else ""
            self.ct.insert("", "end", iid="t:" + d["token"], text=f"{d['token']}  ×{d['count']}", values=(who, hud), tags=tags)
        warn = core.check(self.proj, self.cid, root, self.maps) if root is not None and self.cid else []
        self.check_lbl.configure(text="\n".join("• " + w for w in warn))
        b = self._bank()
        self.bank_lbl.configure(text=f"Banco de voz do mapa: {self.proj.rel(b) if b else 'não encontrado'}")
        self.refresh_callers()

    def refresh_callers(self):
        self.kt.delete(*self.kt.get_children())
        if not self.cid:
            return
        if not core.scripts_ready(self.proj):
            self.call_lbl.configure(text="Lendo os scripts do jogo (só na primeira vez)...")
            self.after(400, lambda: self.winfo_exists() and self.refresh_callers())
            return
        heroes = {n.lower() for n, _d, k in core.characters(self.proj) if k == "herói"}
        self.callers = core.callers(self.proj, self.cid)
        for i, c in enumerate(self.callers):
            hero = c["args"][1] if c["func"].lower() == "startcharconversation" and len(c["args"]) > 1 else ""
            tags = ("warn",) if hero and hero.lower() not in heroes else ()
            self.kt.insert("", "end", iid=str(i), text=f"{os.path.basename(c['file'])}:{c['line']}", values=(c["role"], hero), tags=tags)
        for m in core.map_callers(self.proj, self.cid):
            k = len(self.callers)
            self.callers.append({"file": m["file"], "line": 0, "func": "mapa", "args": [], "role": "mapa",
                                 "text": f"{m['entity']}: {m['key']} = {m['value']}"})
            self.kt.insert("", "end", iid=str(k), text=f"{os.path.basename(m['file'])} · {m['entity']}", values=("mapa", ""))
        if not self.callers:
            self.call_lbl.configure(text="Nenhum script chama esta conversa ainda. Use 'Copiar chamada' e cole num script "
                                         "do mapa (por exemplo no script de entrada ou de um spawner).")
        else:
            bad = [c for c in self.callers if c["role"] != "única" and c["args"][1].lower() not in heroes]
            self.call_lbl.configure(text=("Herói em amarelo não existe no herostat do mod: a versão especial nunca toca. "
                                          "Use 'Trocar herói...'.") if bad else "")

    # ---- elenco -------------------------------------------------------------------------
    def _sel_token(self):
        s = self.ct.selection()
        return s[0][2:] if s else None

    def _pick_character(self, title, prompt, include_player=True, heroes_only=False):
        chars = core.characters(self.proj)
        if heroes_only:
            chars = [c for c in chars if c[2] == "herói"]
        items = ([("PLAYER", "o herói que está jogando", "")] if include_player else []) + chars
        labels = [f"{d}   ({n})" + (f"   · {k}" if k else "") for n, d, k in items]
        d = tk.Toplevel(self)
        d.title(title)
        d.configure(bg=th.PANEL)
        d.transient(self)
        _lbl(d, prompt, "fg", th.UI, wraplength=th.px(480)).pack(fill="x", padx=14, pady=(14, 6))
        cb = extras.SearchCombo(d, values=labels, width=58)
        cb.pack(padx=14, pady=4)
        res = {"v": None}

        def ok():
            i = cb.current()
            if i >= 0:
                res["v"] = items[i][0]
            d.destroy()
        row = tk.Frame(d, bg=th.PANEL)
        row.pack(fill="x", padx=14, pady=12)
        th.Button(row, text="Cancelar", command=d.destroy).pack(side="right")
        th.Button(row, text="OK", style="Accent.TButton", command=ok).pack(side="right", padx=8)
        cb.focus_set()
        d.grab_set()
        self.wait_window(d)
        return res["v"]

    def swap_speaker(self):
        tok = self._sel_token()
        if not tok:
            return self.msg.configure(text="Selecione um falante na lista do Elenco.", fg=th.WARN_SOFT)
        new = self._pick_character("Trocar falante", f"Quem passa a dizer as falas de {tok}? (troca no roteiro; o retrato "
                                   "novo entra no mapa com 'Pôr retratos no mapa')")
        if not new or new == tok:
            return
        root = self.parse()
        if root is None:
            return
        n = roteiro.rename_speaker(root, tok, new)
        t = self.txt
        pos = t.index("insert")
        t.edit_separator()
        t.delete("1.0", "end")
        t.insert("1.0", roteiro.format_script(root))
        t.edit_separator()
        t.mark_set("insert", pos)
        self.highlight()
        self.refresh_side()
        self.msg.configure(text=f"{n} fala(s) de {tok} agora são de {new}. Confira e salve (Ctrl+S). As vozes continuam as "
                                "antigas: troque ou tire na aba Voz.", fg=th.OK)

    def fix_huds(self):
        if not self.cid:
            return
        miss = {}
        for d in self.cast:
            for rel in d["missing_in"]:
                miss.setdefault(rel, []).append(d["skin"])
        if not miss:
            return self.msg.configure(text="Todos os retratos já estão nos pacotes dos mapas.", fg=th.OK)
        txt = "\n".join(f"{rel}: " + ", ".join(core.hud_model(s) for s in sks) for rel, sks in miss.items())
        if not messagebox.askyesno("Pôr retratos no mapa", "Acrescentar ao pacote do mapa:\n\n" + txt + "\n\n(com backup)", parent=self):
            return
        added = []
        for rel, sks in miss.items():
            try:
                added += core.add_huds(self.proj, rel, sks)
            except Exception as e:
                import crashlog
                crashlog.log_exception("Diálogos: Pôr retratos no mapa", e)
                messagebox.showerror("Pôr retratos no mapa", f"{rel}: {e}", parent=self)
        self.refresh_side()
        self.msg.configure(text=f"{len(added)} retrato(s) acrescentados ao pacote do mapa.", fg=th.OK)

    def other_lines(self):
        tok = self._sel_token()
        if tok:
            self.q.set("@" + tok)
            self.fill_list()

    # ---- voz ----------------------------------------------------------------------------
    def play(self):
        info = self._speech_at_cursor()
        b = core.find_voice(self.proj, info[3], self.maps) if info and info[3] else None
        if not info or not info[3] or not b:
            return self.voice_state.configure(text="Esta fala não tem voz em nenhum banco.", fg=th.WARN_SOFT)
        if winsound is None:
            return self.voice_state.configure(text="Reprodução indisponível neste sistema.", fg=th.WARN_SOFT)
        try:
            data = core.voice_wav(b, info[3])
            if not data:
                return self.voice_state.configure(text="Essa voz não está no banco do mapa.", fg=th.WARN_SOFT)
            p = os.path.join(self._tmp, "voz.wav")
            with open(p, "wb") as f:
                f.write(data)
            winsound.PlaySound(p, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception as e:
            self.voice_state.configure(text=f"Não consegui tocar: {e}", fg=th.WARN_SOFT)

    def import_wav(self):
        info = self._speech_at_cursor()
        if not info:
            return self.voice_state.configure(text="Clique primeiro na fala que vai receber a voz.", fg=th.WARN_SOFT)
        i, speaker, vline, voice, ind, _last = info
        b, prefix, why = core.voice_target(self.proj, speaker, self.maps)
        if voice:  # a fala já tem voz: substitui no banco onde ela está (ou no banco certo do falante)
            b = core.find_voice(self.proj, voice, self.maps) or core._bank_of_name(self.proj, voice) or b
        if not b:
            return self.voice_state.configure(text="Não achei o banco de voz do mapa nem o do personagem.", fg=th.WARN_SOFT)
        wav = filedialog.askopenfilename(parent=self, title="Escolha o .wav da fala", filetypes=[("Áudio WAV", "*.wav")])
        if not wav:
            return
        try:
            peak, rate, note = core.wav_peak(wav)
        except Exception as e:
            return messagebox.showerror("Importar voz", f"Não consegui ler o .wav: {e}", parent=self)
        name = voice
        if not name:
            before = self.txt.get("1.0", f"{i}.0").split("\n")
            n = sum(1 for k, l in enumerate(before) if NAME_LINE.match(l) and (k == 0 or not before[k - 1].strip())) + 1
            name = simpledialog.askstring("Nome da voz", "Nome do som no banco (fica no roteiro como 'voz').\n"
                                          f"Vai para o {why}.", initialvalue=core.suggest_voice(self.cid, speaker, n * 10, prefix),
                                          parent=self)
            if not name:
                return
        gain = 1.0
        if 0 < peak < 0.5:  # o tutorial de conversas manda subir 7 a 10 dB: as falas importadas costumam ficar baixas
            g = min(0.89 / peak, 4.0)
            if messagebox.askyesno("Volume", f"O áudio está baixo (pico em {peak * 100:.0f}%). Falas baixas quase não se ouvem "
                                   f"no jogo.\n\nAumentar o volume {20 * __import__('math').log10(g):.0f} dB (pico em ~89%)?",
                                   parent=self):
                gain = g
        extra = f"\n\nAtenção: {note}." if note else ""
        if not messagebox.askyesno("Importar voz", f"Gravar {os.path.basename(wav)} em {os.path.basename(b)} como\n{name}?"
                                   f"{extra}\n\n(o banco atual vai para a pasta de backups)", parent=self):
            return
        try:
            note = core.import_voice(self.proj, b, name, wav, gain)
        except Exception as e:
            import crashlog
            crashlog.log_exception("Diálogos: Importar voz", e)
            return messagebox.showerror("Importar voz", f"Nada foi gravado: {e}", parent=self)
        if not voice:
            self.txt.insert(f"{i}.end", "\n" + " " * ind + f"(voz: {name})")
            self.highlight()
        self._cursor_moved()
        self.refresh_side()
        self.msg.configure(text=f"Voz gravada no banco {os.path.basename(b)}." + (f" ({note})" if note else "") +
                                (" Salve o roteiro (Ctrl+S) para a fala usar essa voz." if not voice else ""), fg=th.OK)

    def remove_voice(self):
        info = self._speech_at_cursor()
        if not info or not info[2]:
            return self.voice_state.configure(text="Esta fala não tem voz.", fg=th.DIM)
        self.txt.delete(f"{info[2]}.0", f"{info[2]}.end+1c")
        self.highlight()
        self._cursor_moved()
        self.msg.configure(text="Voz tirada da fala (o som continua no banco). Salve para valer.", fg=th.OK)

    # ---- quem chama ---------------------------------------------------------------------------
    def _sel_caller(self):
        s = self.kt.selection()
        return self.callers[int(s[0])] if s else None

    def swap_hero(self):
        c = self._sel_caller()
        if not c or c["func"].lower() != "startcharconversation":
            return self.call_lbl.configure(text="Selecione uma chamada startCharConversation.")
        new = self._pick_character("Trocar herói", f"Com qual herói do mod a versão especial deve tocar? (hoje: {c['args'][1]})",
                                   include_player=False, heroes_only=True)
        if not new:
            return
        if not messagebox.askyesno("Trocar herói", f"{os.path.basename(c['file'])} linha {c['line']}:\n{c['text']}\n\n"
                                   f"herói: {c['args'][1]} -> {new}?\n(com backup)", parent=self):
            return
        try:
            line = core.set_char_hero(self.proj, c["file"], c["line"], self.cid, new)
        except Exception as e:
            import crashlog
            crashlog.log_exception("Diálogos: Trocar herói", e)
            return messagebox.showerror("Trocar herói", str(e), parent=self)
        self.refresh_callers()
        self.call_lbl.configure(text="Agora: " + line)

    def hero_version(self):
        """Como no tutorial de conversas do MarvelMods: uma cópia da conversa para um herói + isActorOnTeam no script."""
        if not self.cid:
            return
        if not self.maps:
            return self.call_lbl.configure(text="Nenhum mapa carrega esta conversa; não sei onde ligar a cópia.")
        if self.txt.edit_modified() and not messagebox.askyesno("Versão para um herói", "Salvar o roteiro antes de copiar?",
                                                                parent=self):
            return
        if self.txt.edit_modified():
            self.save()
            if self.txt.edit_modified():
                return
        hero = self._pick_character("Versão para um herói", "Para qual herói do mod é esta versão da conversa? "
                                    "Ela toca no lugar da original quando ele está no time.", include_player=False,
                                    heroes_only=True)
        if not hero:
            return
        c = self._sel_caller()
        if c and c["role"] == "mapa":
            c = None
        n = core.conversations_in_map(self.proj, self.maps[0])
        if not messagebox.askyesno("Versão para um herói", f"Criar uma cópia de {self.cid.rsplit('/', 1)[-1]} para {hero} "
                                   f"no mapa {self.maps[0]} (que já carrega {n} conversas)?\n\n{core.MEMORY_NOTE}", parent=self):
            return
        try:
            new_cid, files = core.duplicate_for_hero(self.proj, self.cid, hero, self.maps[0])
        except Exception as e:
            import crashlog
            crashlog.log_exception("Diálogos: Versão para um herói", e)
            return messagebox.showerror("Versão para um herói", f"Nada foi criado: {e}", parent=self)
        done = ""
        if c is None and len([x for x in self.callers if x["role"] != "mapa"]) == 1:
            c = next(x for x in self.callers if x["role"] != "mapa")
        if c is not None:
            old, new = core.hero_branch(c, new_cid, hero)
            if messagebox.askyesno("Ligar no script", f"Trocar em {os.path.basename(c['file'])} (linha {c['line']}):\n\n"
                                   f"{old.strip()}\n\npor:\n\n" + "\n".join(x.rstrip() for x in new) + "\n\n(com backup)",
                                   parent=self):
                try:
                    core.insert_hero_branch(self.proj, c, new_cid, hero)
                    done = f" e ligada em {os.path.basename(c['file'])}"
                except Exception as e:
                    messagebox.showerror("Ligar no script", str(e), parent=self)
        else:
            v = "team_" + core.hero_suffix(hero)
            snippet = (f'{v} = isActorOnTeam("{hero}" )\nif {v} == 1\n     startConversation("{new_cid}" )\n'
                       f'else\n     startConversation("{self.cid}" )\nendif')
            self.clipboard_clear()
            self.clipboard_append(snippet)
            done = " (o trecho do script com isActorOnTeam foi copiado: cole no script que chama a conversa)"
        self.fill_list(select=new_cid)
        self.open(new_cid)
        self.msg.configure(text=f"Versão de {hero} criada{done}. Agora reescreva as falas dela; troque o falante com "
                                "'Trocar falante...'.", fg=th.OK)

    def open_script(self):
        c = self._sel_caller()
        if not c:
            return
        if hasattr(self.host, "open_file"):
            try:
                self.host.open_file(c["file"])
                self.host.lift()
                return
            except Exception:
                pass
        os.startfile(c["file"])

    def copy_call(self):
        if not self.cid:
            return
        s = f'startConversation("{self.cid}" )'
        self.clipboard_clear()
        self.clipboard_append(s)
        self.call_lbl.configure(text=f"Copiado: {s}\nPara uma versão por herói: "
                                     f'startCharConversation("<genérica>", "<herói>", "{self.cid}" )')

    # ---- conversa nova ------------------------------------------------------------------------
    def new_conversation(self):
        if not self.confirm_discard():
            return
        default = (self.maps[0] if self.maps else (self.cid.rsplit("/", 1)[0] if self.cid else "act1/mandarin/mandarin1"))
        rel = simpledialog.askstring("Nova conversa", "Mapa onde ela roda (pasta em maps/, ex.: act1/mandarin/mandarin1):",
                                     initialvalue=default, parent=self)
        if not rel:
            return
        rel = rel.strip().strip("/").replace("\\", "/")
        if rel.lower().startswith("maps/"):
            rel = rel[5:]
        if not core.map_files(self.proj, rel)["pkg"]:
            return messagebox.showerror("Nova conversa", f"Não achei packages/generated/maps/{rel}.pkgb.", parent=self)
        n = core.conversations_in_map(self.proj, rel)
        if n >= 12 and not messagebox.askyesno("Nova conversa", f"{rel} já carrega {n} conversas.\n\n{core.MEMORY_NOTE}\n\n"
                                                "Continuar?", parent=self):
            return
        name = simpledialog.askstring("Nova conversa", "Nome do arquivo (letras, números e _):",
                                      initialvalue=f"{rel.rsplit('/', 1)[-1]}_custom_01", parent=self)
        if not name:
            return
        try:
            cid, files = core.create_conversation(self.proj, rel, name)
        except Exception as e:
            import crashlog
            crashlog.log_exception("Diálogos: Nova conversa", e)
            return messagebox.showerror("Nova conversa", f"Nada foi criado: {e}", parent=self)
        self.q.set("")
        self.fill_list(select=cid)
        self.open(cid)
        call = f'startConversation("{cid}" )'
        self.clipboard_clear()
        self.clipboard_append(call)
        self.msg.configure(text=f"Criada e ligada ao mapa ({len(files)} arquivos, com backup). Para ela tocar, um script do "
                                f"mapa precisa chamar:  {call}   (já copiado)", fg=th.OK)
