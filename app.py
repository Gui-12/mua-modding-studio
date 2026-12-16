"""MUA Studio - IDE para os arquivos de personagem do Marvel Ultimate Alliance.
Abre os binários (.engb/.xmlb/.pkgb) direto, valida, compila ao salvar e copia poderes."""
from __future__ import annotations

import colorsys
import os
import re
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog, colorchooser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import i18n  # noqa: E402
i18n.install()  # idioma escolhido (pt-BR é o oficial); precisa vir antes de qualquer widget
import xmlb  # noqa: E402
import project as pj  # noqa: E402
import transfer  # noqa: E402
import anims  # noqa: E402
import ops  # noqa: E402
import extras  # noqa: E402
import audio_ui  # noqa: E402
import actions  # noqa: E402

import theme as th  # noqa: E402
from theme import BG, PANEL, FG, DIM, ACCENT, SEL, LINE, SURFACE  # noqa: E402

FONT = ("Consolas", 11)  # trocadas por theme.CODE / theme.UI em setup_style
UI = ("Segoe UI", 10)

LINE_BLOCK = re.compile(r"^(\s*)(XMLB\s+)?(\S+)\s*\{\s*$")
LINE_KV = re.compile(r"^(\s*)([^=\s]+)(\s*=\s*)(.*?)(\s*;?\s*)$")


def setup_style(root: tk.Tk):
    """Todo o visual mora em theme.py; aqui só se pegam as fontes escolhidas."""
    global FONT, UI
    th.setup(root)
    FONT, UI = th.CODE, th.UI


# ============================================================== aba do editor
class EditorTab(ttk.Frame):
    def __init__(self, app: "App", path: str):
        super().__init__(app.tabs)
        self.app = app
        self.proj = app.project_for_path(path)
        self.compilable = pj.is_editable(path)
        self.bin_path = pj.binary_of(path) if self.compilable else None
        self.path = self.bin_path or path
        self.char = self.proj.character_for_path(self.path) if self.compilable else None
        self.problems: list[tuple[int, str, str]] = []
        self.colors: dict[int, str] = {}
        self.tree: xmlb.Node | None = None
        self._job = None
        self._alt_text: str | None = None

        self.banner = th.Banner(self)

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        self.gutter = tk.Canvas(body, width=th.px(66), bg=BG, highlightthickness=0)
        self.gutter.pack(side="left", fill="y")
        tk.Frame(body, width=1, bg=th.mix(BG, LINE, .6)).pack(side="left", fill="y")
        self.text = tk.Text(body, wrap="none", undo=True, maxundo=-1, bg=BG, fg=FG, insertbackground=FG,
                            selectbackground=SEL, selectforeground=th.SEL_FG, font=FONT, borderwidth=0,
                            highlightthickness=0, padx=12, pady=8, tabs=("3c",), inactiveselectbackground=SEL,
                            spacing1=1, spacing3=1, insertwidth=2)
        vs = ttk.Scrollbar(body, orient="vertical", command=self._yview)
        hs = ttk.Scrollbar(self, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=lambda a, b: (vs.set(a, b), self.draw_gutter()), xscrollcommand=hs.set)
        vs.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        hs.pack(fill="x")

        # localizar flutuante, no canto superior direito do editor
        self.find_var = tk.StringVar()
        self.replace_var = tk.StringVar()
        self.case_var = tk.BooleanVar(value=True)  # a busca diferencia maiúsculas (string exata)
        self.find_bar = th.FindBar(body, self.find_var, on_next=self.find_next,
                                   on_prev=lambda: self.find_next(back=True), on_close=self.hide_find,
                                   replace_var=self.replace_var, on_replace=self.replace_next,
                                   on_replace_all=self.replace_all, case_var=self.case_var)
        re_ = self.find_bar.replace_entry
        re_.bind("<Return>", lambda e: (self.replace_next(), "break")[1])
        re_.bind("<Control-Return>", lambda e: (self.replace_all(), "break")[1])
        re_.bind("<Escape>", lambda e: self.hide_find())
        fe = self.find_bar.entry
        fe.bind("<Return>", lambda e: self.find_next())
        fe.bind("<Shift-Return>", lambda e: self.find_next(back=True))
        fe.bind("<F3>", lambda e: (self.find_next(), "break")[1])
        fe.bind("<Escape>", lambda e: self.hide_find())
        self.find_entry = fe
        self.find_info = self.find_bar.info

        t = self.text
        t.tag_configure("block", foreground=th.SYN_BLOCK, font=FONT + ("bold",))
        t.tag_configure("key", foreground=th.SYN_KEY)
        t.tag_configure("var", foreground=th.SYN_VAR)
        t.tag_configure("num", foreground=th.SYN_NUM)
        t.tag_configure("path", foreground=th.SYN_PATH)
        t.tag_configure("punct", foreground=th.SYN_PUNCT)
        t.tag_configure("comment", foreground=th.SYN_COMMENT)
        t.tag_configure("err", underline=True, underlinefg=th.ERR, background=th.ERR_BG)
        t.tag_configure("warn", underline=True, underlinefg=th.WARN, background=th.WARN_BG)
        t.tag_configure("found", background=th.FOUND_BG)
        t.tag_configure("curline", background=th.CURLINE)
        t.tag_lower("curline")
        t.bind("<<Modified>>", self._on_modified)
        t.bind("<KeyRelease>", lambda e: self._cursor_moved())
        t.bind("<ButtonRelease-1>", lambda e: self._cursor_moved())
        t.bind("<Control-Button-1>", self._ctrl_click)
        t.bind("<Configure>", lambda e: self.draw_gutter())
        t.bind("<Tab>", self._tab)
        t.bind("<Button-3>", self._context_menu)
        t.bind("<Control-Button-3>", self._toggle_block)
        t.tag_configure("blocksel", background=th.BLOCKSEL_BG)
        t.tag_lower("blocksel")
        self.sel_blocks: set[int] = set()  # linha inicial de cada bloco marcado com Ctrl+botão direito
        t.bind("<F3>", lambda e: (self.find_next(), "break")[1])
        t.bind("<Shift-F3>", lambda e: (self.find_next(back=True), "break")[1])
        t.bind("<Return>", self._newline)
        # o campo de texto do Tk já usa Ctrl+K/O/T/F/W para outras coisas: os atalhos da IDE têm prioridade
        for seq, fn in (("<Control-s>", app.save_current), ("<Control-S>", app.save_all), ("<Control-o>", app.open_dialog),
                        ("<Control-t>", app.copy_power_ctx), ("<Control-k>", self.edit_color), ("<Control-K>", app.colors_dialog),
                        ("<Control-f>", self.show_find), ("<Control-h>", lambda: self.show_find(replace=True)),
                        ("<F12>", self.goto_definition), ("<F1>", self.explain), ("<Control-P>", app.open_palette),
                        ("<Control-w>", lambda: self.after_idle(lambda: app.close_tab(self))),
                        ("<Control-F4>", lambda: self.after_idle(lambda: app.close_tab(self)))):
            t.bind(seq, lambda e, f=fn: (f(), "break")[1])
        self.gutter.bind("<Button-1>", self._gutter_click)
        self.load()

    # ---- carga --------------------------------------------------------------
    def _yview(self, *a):
        self.text.yview(*a)
        self.draw_gutter()

    def set_banner(self, msg: str | None, alt: bool = False):
        if not msg:
            self.banner.pack_forget()
            return
        kind = "ok" if msg.startswith("Mostrando o .txt") else "info" if msg.startswith("Arquivo de texto solto") else "warn"
        self.banner.show_msg(msg, kind, ("Carregar o .txt", self.load_alt) if alt else None)
        self.banner.pack(fill="x", before=self.winfo_children()[1])

    def load(self):
        text, banner, alt = "", None, False
        self._alt_text = None
        if not self.compilable:
            text = xmlb.read_text_file(self.path)
            banner = "Arquivo de texto solto (anotação): é salvo como esta, sem compilar."
        else:
            txt_path = self.bin_path + ".txt"
            tree = bin_err = None
            if os.path.isfile(self.bin_path):
                try:
                    tree = xmlb.load_file(self.bin_path)
                except Exception as e:
                    bin_err = str(e)
            txt = xmlb.read_text_file(txt_path) if os.path.isfile(txt_path) else None
            if tree is not None:
                text = xmlb.format_text(tree)
                if txt is not None:
                    troot, terrs = xmlb.parse_text(txt)
                    if not terrs and troot is not None and troot.same_as(tree):
                        text = txt  # mesmo conteúdo: mantem a formatação do seu .txt
                    else:
                        newer = os.path.getmtime(txt_path) > os.path.getmtime(self.bin_path) + 2
                        banner = ("Mostrando o BINÁRIO (é o que o jogo carrega). O .txt ao lado tem conteúdo diferente"
                                  + (" e é MAIS NOVO" if newer else " e é mais antigo")
                                  + (f" e tem {len(terrs)} erro(s) de sintaxe." if terrs else "."))
                        alt, self._alt_text = True, txt
            elif txt is not None:
                text = txt
                banner = ("O binário não pode ser lido (" + bin_err + "). " if bin_err else "Ainda não existe binario. ") \
                    + "Mostrando o .txt; salvar vai compilar."
            else:
                banner = f"Arquivo ilegível: {bin_err}"
        self.set_text(text)
        self.set_banner(banner, alt)

    def load_alt(self):
        if self._alt_text is not None:
            self.text.replace("1.0", "end-1c", self._alt_text.replace("\r\n", "\n"))
            self.set_banner("Mostrando o .txt. Salvar (Ctrl+S) compila este conteúdo por cima do binário; há backup.")

    def set_text(self, text: str):
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text.replace("\r\n", "\n").rstrip("\n") + "\n")
        self.text.edit_reset()
        self.text.edit_modified(False)
        self.text.mark_set("insert", "1.0")
        self.refresh()
        self.app.update_tab_title(self)

    def get_text(self) -> str:
        return self.text.get("1.0", "end-1c")

    @property
    def modified(self) -> bool:
        return bool(self.text.edit_modified())

    # ---- edicao -----------------------------------------------------------------
    def _on_modified(self, _e=None):
        if self.modified and getattr(self, "sel_blocks", None):
            self.sel_blocks.clear()
            self.text.tag_remove("blocksel", "1.0", "end")
        self.app.update_tab_title(self)
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(280, self.refresh)

    def _tab(self, _e):
        self.text.insert("insert", "   ")
        return "break"

    def _newline(self, _e):
        line = self.text.get("insert linestart", "insert")
        ind = re.match(r"\s*", line).group(0)
        if line.rstrip().endswith("{"):
            ind += "   "
        self.text.insert("insert", "\n" + ind)
        self.text.see("insert")
        return "break"

    def _cursor_moved(self):
        self.text.tag_remove("curline", "1.0", "end")
        self.text.tag_add("curline", "insert linestart", "insert lineend+1c")
        ln, col = self.text.index("insert").split(".")
        self.app.set_cursor_status(int(ln), int(col) + 1)
        self.draw_gutter()
        self.app.editor_ctx_later(self)

    def refresh(self):
        self._job = None
        text = self.get_text()
        self.highlight(text)
        if self.compilable:
            root, errs = xmlb.parse_text(text)
            self.tree = root
            known = common = None
            if root is not None and root.name.lower() == "powerstyle":
                known, common = self.proj.all_vars(), self.proj.common_moves()
            self.problems = pj.lint(self.proj, root, errs, self.char, known, common)
        else:
            self.tree, self.problems = None, []
        t = self.text
        t.tag_remove("err", "1.0", "end")
        t.tag_remove("warn", "1.0", "end")
        for ln, kind, _ in self.problems:
            t.tag_add("err" if kind == "erro" else "warn", f"{ln}.0", f"{ln}.end")
        self.draw_gutter()
        if self.app.current() is self:
            self.app.show_tab_info(self)

    def highlight(self, text: str):
        t = self.text
        for tag in ("block", "key", "var", "num", "path", "punct", "comment"):
            t.tag_remove(tag, "1.0", "end")
        self.colors = {}
        add = t.tag_add
        for i, line in enumerate(text.split("\n"), 1):
            if not line.strip():
                continue
            s = line.strip()
            if s.startswith("//"):
                add("comment", f"{i}.0", f"{i}.end")
                continue
            if s == "}":
                add("punct", f"{i}.0", f"{i}.end")
                continue
            m = LINE_BLOCK.match(line)
            if m and "=" not in line:
                add("block", f"{i}.{m.start(3)}", f"{i}.{m.end(3)}")
                add("punct", f"{i}.{m.end(3)}", f"{i}.end")
                continue
            m = LINE_KV.match(line)
            if m:
                add("key", f"{i}.{m.start(2)}", f"{i}.{m.end(2)}")
                add("punct", f"{i}.{m.start(3)}", f"{i}.{m.end(3)}")
                add("punct", f"{i}.{m.start(5)}", f"{i}.end")
                v = m.group(4)
                vs = m.start(4)
                if "%" in v:
                    for vm in re.finditer(r"%\w+", v):
                        add("var", f"{i}.{vs + vm.start()}", f"{i}.{vs + vm.end()}")
                elif re.fullmatch(r"[-+0-9. ]+", v or "x"):
                    add("num", f"{i}.{vs}", f"{i}.{m.end(4)}")
                    if pj.COLOR_KEY_RE.search(m.group(2)) and v.strip().isdigit():
                        self.colors[i] = pj.color_hex(int(v))
                elif "/" in v or "\\" in v:
                    add("path", f"{i}.{vs}", f"{i}.{m.end(4)}")

    def draw_gutter(self):
        g = self.gutter
        g.delete("all")
        perr = {ln: kind for ln, kind, _ in reversed(self.problems)}
        cur = int(self.text.index("insert").split(".")[0])
        idx = self.text.index("@0,0")
        while True:
            info = self.text.dlineinfo(idx)
            if info is None:
                break
            y, h = info[1], info[3]
            ln = int(idx.split(".")[0])
            kind = perr.get(ln)
            color = th.ERR_SOFT if kind == "erro" else th.WARN if kind else FG if ln == cur else th.FAINT
            bold = kind or ln == cur
            g.create_text(th.px(44), y + h // 2, anchor="e", text=str(ln), fill=color, font=th.MONO_S + (("bold",) if bold else ()))
            if ln == cur:
                g.create_rectangle(0, y, th.px(3), y + h, fill=ACCENT, outline="")
            if ln in self.colors:
                m = max(3, (h - 11) // 2)
                g.create_rectangle(th.px(50), y + m, th.px(61), y + h - m, fill=self.colors[ln], outline="#000000")
            idx = self.text.index(f"{ln + 1}.0")
            if int(idx.split(".")[0]) == ln:
                break

    def _gutter_click(self, e):
        ln = int(self.text.index(f"@0,{e.y}").split(".")[0])
        if ln in self.colors and e.x >= th.px(46):
            self.text.mark_set("insert", f"{ln}.0")
            self.edit_color()

    def goto_line(self, ln: int):
        self.text.mark_set("insert", f"{ln}.0")
        self.text.see(f"{max(ln - 6, 1)}.0")
        self.text.see(f"{ln + 12}.0")
        self.text.see(f"{ln}.0")
        self.text.focus_set()
        self._cursor_moved()

    def goto_regex(self, pattern: str) -> bool:
        rx = re.compile(pattern, re.I)
        for i, line in enumerate(self.get_text().split("\n"), 1):
            if rx.search(line):
                self.goto_line(i)
                return True
        return False

    # ---- bloco sob o cursor / explicar poder ---------------------------------------
    def block_at_cursor(self) -> xmlb.Node | None:
        """Bloco de primeiro nível (FightMove, talent, entity...) onde o cursor está."""
        if self.tree is None:
            return None
        ln = int(self.text.index("insert").split(".")[0])
        best = None
        for n in self.tree.children:
            if n.line <= ln:
                best = n
            else:
                break
        return best

    def block_range(self, node: xmlb.Node) -> tuple[int, int]:
        """Primeira e última linha de um bloco de primeiro nível (sem as linhas em branco do fim)."""
        kids = self.tree.children
        i = kids.index(node)
        line = lambda n: self.text.get(f"{n}.0", f"{n}.end")
        if i + 1 < len(kids):
            end = kids[i + 1].line - 1
        else:
            end = int(self.text.index("end-1c").split(".")[0])
            while end > node.line and not line(end).strip():
                end -= 1
            if line(end).startswith("}"):
                end -= 1  # a chave que fecha o arquivo
        while end > node.line and not line(end).strip():
            end -= 1
        return node.line, end

    def selected_nodes(self) -> list[xmlb.Node]:
        return [n for n in self.tree.children if n.line in self.sel_blocks] if self.tree is not None else []

    def _paint_blocks(self):
        self.text.tag_remove("blocksel", "1.0", "end")
        for n in self.selected_nodes():
            a, b = self.block_range(n)
            self.text.tag_add("blocksel", f"{a}.0", f"{b}.end+1c")

    def _toggle_block(self, e):
        self.text.mark_set("insert", f"@{e.x},{e.y}")
        b = self.block_at_cursor()
        if b is not None:
            self.sel_blocks.symmetric_difference_update({b.line})
            self._paint_blocks()
            nodes = self.selected_nodes()
            self.app.status(f"{len(nodes)} bloco(s) marcados: " + ", ".join(n.get("name") or n.name for n in nodes[:12])
                            + "      (botão direito: copiar; Ctrl+botão direito: marcar/desmarcar)" if nodes else "Nenhum bloco marcado")
        return "break"

    def clear_blocks(self):
        self.sel_blocks.clear()
        self._paint_blocks()

    def copy_blocks_text(self):
        parts = []
        for n in self.selected_nodes():
            a, b = self.block_range(n)
            parts.append(self.text.get(f"{a}.0", f"{b}.end"))
        self.clipboard_clear()
        self.clipboard_append("\n\n".join(parts) + "\n")
        self.app.status(f"Texto de {len(parts)} bloco(s) copiado para a área de transferência")

    def explain(self):
        b = self.block_at_cursor()
        if b is None or not self.char:
            return self.app.status("Abra o powerstyle ou os talentos de um personagem e coloque o cursor dentro de um poder")
        talent = b if b.name == "talent" else self.char.talent_for_move(b) if b.name == "FightMove" else None
        if talent is None:
            return self.app.status(f"'{b.get('name', b.name)}' não pertence a nenhum talento (é um move comum: ataque, pulo, bloqueio...)")
        ExplainDialog(self.app, self.char, talent, b.get("name", "") if b.name == "FightMove" else "")

    def _context_menu(self, e):
        self.text.mark_set("insert", f"@{e.x},{e.y}")
        self._cursor_moved()
        b = self.block_at_cursor()
        app = self.app
        m = tk.Menu(self, tearoff=0)
        marked = self.selected_nodes()
        if marked:
            sub = tk.Menu(m, tearoff=0)
            moves = [n.get("name") for n in marked if n.name == "FightMove" and n.get("name")]
            if self.char and moves and len(moves) == len(marked):
                sub.add_command(label=f"Copiar os {len(moves)} FightMoves marcados para outro personagem...",
                                command=lambda: app.copy_power(self.char, None, None, moves[0], moves[1:]))
            sub.add_command(label=f"Copiar os {len(marked)} blocos marcados", command=self.copy_blocks_text)
            sub.add_command(label=f"Excluir os {len(marked)} blocos marcados...", command=lambda: self.delete_nodes(marked))
            sub.add_command(label="Desmarcar todos", command=self.clear_blocks)
            m.add_cascade(label=f"Blocos marcados ({len(marked)})", menu=sub)
            m.add_separator()
        if b is not None and not marked:
            nm = b.get("name")
            what = f"{b.name} {nm}" if nm else b.name
            m.add_command(label=f"Copiar este bloco  ({what})", command=lambda: self.copy_nodes([b]))
            m.add_command(label=f"Excluir este bloco  ({what})...", command=lambda: self.delete_nodes([b]))
            m.add_separator()
        if b is not None and self.char and b.name in ("FightMove", "talent"):
            talent = b if b.name == "talent" else self.char.talent_for_move(b)
            if talent is not None:
                ctx = actions.Ctx(char=self.char, talent=talent.get("name", ""), power=talent.get("descname", ""),
                                  move=b.get("name", "") if b.name == "FightMove" else talent.get("power", ""))
                sub = tk.Menu(m, tearoff=0)
                actions.build_context_menu(app, sub, "power", ctx, bold_font=th.UI_B, danger_fg=th.ERR_SOFT)
                m.add_cascade(label=f"Poder: {talent.get('descname') or talent.get('name')}", menu=sub)
            if b.name == "FightMove":
                fm = tk.Menu(m, tearoff=0)
                fm.add_command(label="Executar o FightMove (ambiente de teste)...",
                               command=lambda: app.galeria("test_move", self.char, b.get("name")))
                fm.add_command(label="Copiar só este FightMove para outro personagem...",
                               command=lambda: app.copy_power(self.char, None, None, b.get("name")))
                m.add_cascade(label=f"FightMove '{b.get('name')}'", menu=fm)
            m.add_separator()
        m.add_command(label="Ir para a definição", accelerator="F12", command=self.goto_definition)
        m.add_command(label="Editar cor da linha", accelerator="Ctrl+K", command=self.edit_color)
        m.add_command(label="Localizar", accelerator="Ctrl+F", command=self.show_find)
        m.add_command(label="Substituir", accelerator="Ctrl+H", command=lambda: self.show_find(replace=True))
        m.tk_popup(e.x_root, e.y_root)

    # ---- substituir ---------------------------------------------------------------
    def _matches(self, a: str, b: str) -> bool:
        return a == b if self.case_var.get() else a.lower() == b.lower()

    def replace_next(self):
        """Troca a ocorrência selecionada (ou a próxima depois do cursor) e vai para a seguinte."""
        q, r = self.find_var.get(), self.replace_var.get()
        if not q:
            return self.find_entry.focus_set()
        t = self.text
        try:
            a, b = t.index("sel.first"), t.index("sel.last")
            cur = t.get(a, b)
        except tk.TclError:
            a = b = None
            cur = ""
        if a is None or not self._matches(cur, q):
            t.mark_set("insert", "insert-1c")
            self.find_next()
            try:
                a, b = t.index("sel.first"), t.index("sel.last")
            except tk.TclError:
                return
            if not self._matches(t.get(a, b), q):
                return
        t.edit_separator()
        t.delete(a, b)
        t.insert(a, r)
        t.edit_separator()
        t.mark_set("insert", f"{a}+{len(r)}c")
        t.tag_remove("sel", "1.0", "end")
        left = len(self._all_positions(q))
        if left:
            self.find_next()
        else:
            t.tag_remove("found", "1.0", "end")
        self.find_info.configure(text=f"1 substituída, {left} restante(s)", fg=DIM)
        self.app.status(f"Substituído '{q}' por '{r}' (Ctrl+Z desfaz)")

    def _all_positions(self, q: str) -> list[str]:
        out, pos, t = [], "1.0", self.text
        while q:
            pos = t.search(q, pos, stopindex="end", nocase=not self.case_var.get())
            if not pos:
                break
            out.append(pos)
            pos = f"{pos}+{len(q)}c"
        return out

    def replace_all(self):
        q, r = self.find_var.get(), self.replace_var.get()
        if not q:
            return self.find_entry.focus_set()
        t = self.text
        found = self._all_positions(q)
        if not found:
            return self.find_info.configure(text="nada encontrado", fg=th.ERR_SOFT)
        t.configure(autoseparators=False)
        t.edit_separator()
        for pos in reversed(found):  # de trás para frente: as posições anteriores não mudam
            t.delete(pos, f"{pos}+{len(q)}c")
            t.insert(pos, r)
        t.edit_separator()
        t.configure(autoseparators=True)
        t.tag_remove("found", "1.0", "end")
        self.find_info.configure(text=f"{len(found)} substituída(s)", fg=DIM)
        self.app.status(f"{len(found)} ocorrência(s) de '{q}' trocadas por '{r}' (Ctrl+Z desfaz tudo de uma vez)")

    # ---- copiar / excluir blocos inteiros ----------------------------------------------
    def nodes_at_lines(self, lines) -> list[xmlb.Node]:
        if self._job or self.tree is None:  # a árvore precisa refletir o texto atual
            self.refresh()
        want = {int(x) for x in lines}
        return [n for n in (self.tree.children if self.tree is not None else []) if n.line in want]

    def copy_nodes(self, nodes):
        parts = []
        for n in nodes:
            a, b = self.block_range(n)
            parts.append(self.text.get(f"{a}.0", f"{b}.end"))
        if not parts:
            return
        self.clipboard_clear()
        self.clipboard_append("\n\n".join(parts) + "\n")
        self.app.status(f"{len(parts)} bloco(s) copiado(s): " + ", ".join(n.get("name") or n.name for n in nodes[:8]))

    def delete_nodes(self, nodes, ask: bool = True) -> bool:
        if not nodes:
            return False
        names = ", ".join(n.get("name") or n.name for n in nodes[:10]) + (" ..." if len(nodes) > 10 else "")
        if ask and not messagebox.askyesno("Excluir bloco", f"Excluir {len(nodes)} bloco(s) inteiro(s)?\n\n{names}\n\n"
                                           "(Só vale ao salvar; Ctrl+Z desfaz.)", parent=self.app):
            return False
        t = self.text
        ranges = [self.block_range(n) for n in nodes]
        last = int(t.index("end-1c").split(".")[0])
        t.configure(autoseparators=False)
        t.edit_separator()
        for a, b in sorted(ranges, reverse=True):
            end = b + 1
            while end < last and t.get(f"{end}.0", f"{end}.end").strip() == "":
                end += 1  # leva junto as linhas em branco depois do bloco
            t.delete(f"{a}.0", f"{end}.0")
        t.edit_separator()
        t.configure(autoseparators=True)
        self.sel_blocks.clear()
        self.text.tag_remove("blocksel", "1.0", "end")
        self.refresh()
        self.app.status(f"{len(nodes)} bloco(s) excluído(s): {names}   (salve com Ctrl+S; Ctrl+Z desfaz)")
        return True

    # ---- localizar ---------------------------------------------------------------
    def show_find(self, replace: bool | None = None):
        if replace is not None:
            self.find_bar.show_replace(replace)
        self.find_bar.place(relx=1.0, x=-22, y=10, anchor="ne")
        self.find_bar.lift()
        try:
            sel = self.text.get("sel.first", "sel.last")
            if sel and "\n" not in sel:
                self.find_var.set(sel)
        except tk.TclError:
            pass
        if replace and self.find_var.get():
            self.find_bar.replace_entry.focus_set()
            self.find_bar.replace_entry.selection_range(0, "end")
        else:
            self.find_entry.focus_set()
            self.find_entry.selection_range(0, "end")

    def hide_find(self):
        self.find_bar.place_forget()
        self.text.tag_remove("found", "1.0", "end")
        self.text.focus_set()

    def find_next(self, back: bool = False):
        q = self.find_var.get()
        t = self.text
        t.tag_remove("found", "1.0", "end")
        if not q:
            return
        n = 0
        pos = "1.0"
        while True:
            pos = t.search(q, pos, stopindex="end", nocase=not self.case_var.get())
            if not pos:
                break
            t.tag_add("found", pos, f"{pos}+{len(q)}c")
            pos = f"{pos}+{len(q)}c"
            n += 1
        if back:
            nc = not self.case_var.get()
            pos = t.search(q, "insert-1c", stopindex="1.0", backwards=True, nocase=nc) or \
                t.search(q, "end", stopindex="1.0", backwards=True, nocase=nc)
        else:
            nc = not self.case_var.get()
            pos = t.search(q, "insert+1c", stopindex="end", nocase=nc) or t.search(q, "1.0", stopindex="end", nocase=nc)
        self.find_info.configure(text=f"{n} ocorrência(s)" if n else "nada encontrado",
                                 fg=DIM if n else th.ERR_SOFT)
        if pos:
            t.mark_set("insert", pos)
            t.see(pos)
            t.tag_remove("sel", "1.0", "end")
            t.tag_add("sel", pos, f"{pos}+{len(q)}c")

    # ---- cores ------------------------------------------------------------------------
    def edit_color(self):
        ln = int(self.text.index("insert").split(".")[0])
        line = self.text.get(f"{ln}.0", f"{ln}.end")
        m = LINE_KV.match(line)
        if not m or not m.group(4).strip().isdigit() or not pj.COLOR_KEY_RE.search(m.group(2)):
            self.app.status("Coloque o cursor numa linha de cor (ex.: startcolor1 = 16777215 ;)")
            return
        old = int(m.group(4))
        r, g, b, a = pj.color_to_rgb(old)
        res = colorchooser.askcolor(color=(r, g, b), parent=self, title=f"{m.group(2)}  (valor atual {old})")
        if res and res[0]:
            nr, ng, nb = (int(round(x)) for x in res[0])
            self.text.replace(f"{ln}.{m.start(4)}", f"{ln}.{m.end(4)}", str(pj.rgb_to_color(nr, ng, nb, a)))

    def color_values(self) -> dict[int, list[int]]:
        out: dict[int, list[int]] = {}
        for i, line in enumerate(self.get_text().split("\n"), 1):
            m = LINE_KV.match(line)
            if m and m.group(4).strip().isdigit() and pj.COLOR_KEY_RE.search(m.group(2)):
                out.setdefault(int(m.group(4)), []).append(i)
        return out

    def replace_colors(self, mapping: dict[int, int]):
        lines = self.get_text().split("\n")
        n = 0
        for i, line in enumerate(lines):
            m = LINE_KV.match(line)
            if m and m.group(4).strip().isdigit() and pj.COLOR_KEY_RE.search(m.group(2)):
                old = int(m.group(4))
                if old in mapping and mapping[old] != old:
                    lines[i] = line[:m.start(4)] + str(mapping[old]) + line[m.end(4):]
                    n += 1
        if n:
            pos = self.text.index("insert")
            self.text.replace("1.0", "end-1c", "\n".join(lines))
            self.text.mark_set("insert", pos)
        return n

    # ---- ir para definição ------------------------------------------------------------
    def _ctrl_click(self, e):
        self.text.mark_set("insert", f"@{e.x},{e.y}")
        self.after(10, self.goto_definition)
        return "break"

    def goto_definition(self):
        app = self.app
        ln, col = (int(x) for x in self.text.index("insert").split("."))
        line = self.text.get(f"{ln}.0", f"{ln}.end")
        m = LINE_KV.match(line)
        if not m:
            return app.status("Nada para abrir nesta linha")
        key, val = m.group(2).lower(), m.group(4).strip()
        vars_ = list(re.finditer(r"%(\w+)", line))
        if vars_:
            pick = next((v for v in vars_ if v.start() <= col <= v.end()), vars_[0])
            return app.open_var(pick.group(1), self.char)
        if not val:
            return
        rx = r"^\s*name\s*=\s*" + re.escape(val) + r"\s*;"
        if key in pj.EFFECT_KEYS:
            p = self.proj.effect_path(val)
            return app.open_file(p) if p else app.status(f"Efeito não encontrado: effects/{val}")
        if key in pj.MOVE_REF_KEYS or key == "inherit" or (key == "name" and self._block_at(ln) == "trigger"):
            cur = self.text.index("insert")
            if not self.goto_regex(rx) or self.text.index("insert").split(".")[0] == cur.split(".")[0]:
                app.status(f"'{val}' não esta definido neste arquivo (e um nome interno do jogo)")
            return
        if key == "item":
            return app.open_talent(val, self.char)
        if key == "entity" and self.char:
            for p in self.char.entity_paths:
                if any(e.get("name", "").lower() == val.lower() for e in self.proj.load(p).children):
                    return app.open_file(p, rx)
            return app.status(f"Entidade '{val}' não encontrada nos arquivos do personagem")
        if key == "powerstyle":
            val = "data/powerstyles/" + val
        if key in ("filename", "interaction", "powerstyle"):
            for cand in (val, "effects/" + val, "data/entities/" + val, "data/" + val):
                p = self.proj.resolve(cand)
                if p:
                    return app.open_file(p)
            return app.status(f"Arquivo não encontrado (ou não e um arquivo de texto compilado): {val}")
        app.status("Nada para abrir nesta linha")

    def _block_at(self, ln: int) -> str:
        depth = 0
        for i in range(ln - 1, 0, -1):
            s = self.text.get(f"{i}.0", f"{i}.end").strip()
            if s == "}":
                depth += 1
            elif s.endswith("{"):
                if depth == 0:
                    return s[:-1].replace("XMLB", "").strip()
                depth -= 1
        return ""

    # ---- salvar -------------------------------------------------------------------------
    def save(self) -> bool:
        text = self.get_text()
        if not self.compilable:
            self.proj.backup(self.path)
            xmlb.write_text_file(self.path, text)
            self.text.edit_modified(False)
            self.app.update_tab_title(self)
            self.app.status(f"Salvo: {self.proj.rel(self.path)}")
            return True
        self.refresh()
        errs = [p for p in self.problems if p[1] == "erro"]
        if errs or self.tree is None:
            self.app.show_tab_info(self)
            messagebox.showerror("Não compilado", f"{len(errs)} erro(s) de sintaxe.\nPrimeiro: linha {errs[0][0]} - {errs[0][2]}"
                                 "\n\nNada foi gravado. Corrija os itens em 'Problemas'.", parent=self.app)
            self.goto_line(errs[0][0])
            return False
        try:
            self.proj.save(self.bin_path, self.tree, text)
        except Exception as e:
            messagebox.showerror("Erro ao gravar", str(e), parent=self.app)
            return False
        self.text.edit_modified(False)
        self.set_banner(None)
        self.app.update_tab_title(self)
        warns = len(self.problems)
        self.app.status(f"Compilado: {self.proj.rel(self.bin_path)}  (+ .txt)" + (f"   {warns} aviso(s)" if warns else ""))
        self.app.after_save(self)
        return True


# ==================================================================== janela
class App(th.ctk.CTk):
    def __init__(self, root_dir: str, settings: bool = True):
        super().__init__()
        self.title("MUA Studio")
        self.minsize(900, 560)
        setup_style(self)
        self.after(0, lambda: self.state("zoomed"))
        self.proj = pj.Project(root_dir)
        self.actions: dict[str, tuple] = {}
        self._acts: dict = {}  # cada árvore tem o seu dicionário de ações
        self._names: set[str] | None = None  # nomes no herostat/npcstat (cor das bolinhas)
        self.others: list[pj.Project] = []  # outras pastas de jogo
        self.loose: list[pj.Project] = []  # personagens avulsos
        self.settings_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json") if settings else None
        self._load_settings()
        self.created = pj.CreatedProject(self.proj.root, os.path.join(os.path.dirname(os.path.abspath(__file__)), "criados"))
        self.anim_tools = anims.AnimTools(self.proj)
        self._build()
        self.fill_characters()
        self.protocol("WM_DELETE_WINDOW", self.quit_app)
        self.status("")

    # ---- montagem -----------------------------------------------------------------
    def _build(self):
        find = lambda: self.current() and self.current().show_find()  # noqa: E731
        actions.register_defaults()
        self.sel_ctx = actions.Ctx()
        # menus do cabeçalho: Arquivo, Editar, Ver (Tema, Idioma), Ferramentas (até a barra de atividades), Ajuda
        self.lang_var = tk.StringVar(value=i18n.current())
        self.theme_var = tk.StringVar(value=th.MODE)
        menus = []
        for name in ("Arquivo", "Editar", "Ver", "Ajuda"):
            m = tk.Menu(self, tearoff=0)
            if name == "Ver":
                mt = tk.Menu(m, tearoff=0)
                for code, label in th.MODES:
                    mt.add_radiobutton(label=label, value=code, variable=self.theme_var, command=lambda c=code: self.set_theme(c))
                m.add_cascade(label="Tema", menu=mt)
                ml = tk.Menu(m, tearoff=0)
                for code, label in i18n.LANGS:
                    ml.add_radiobutton(label=label, value=code, variable=self.lang_var, command=lambda c=code: self.set_language(c))
                m.add_cascade(label="Idioma", menu=ml)
            actions.fill_header_menu(self, m, name)
            menus.append((name, m))
        self.header_menus = menus

        # cabeçalho escuro no lugar da barra de menus do Windows (que não aceita cores)
        self.header = th.Header(self, self.header_menus, on_backup=self.open_backups)
        self.header.pack(fill="x")

        # toolbar: fixo à esquerda (Salvar), contextual no meio (só com um poder selecionado), busca à direita
        bar = tk.Frame(self, bg=PANEL)
        bar.pack(fill="x")
        tb = th.Toolbar(bar, bg=PANEL)
        tb.pack(fill="x", padx=th.px(10), pady=th.px(7))
        self.toolbar = tb
        TB = th.ToolButton
        tb.add(TB(tb, "Salvar e compilar", "play", self.save_current, kbd="Ctrl+S", kind="primary"),
               "Salvar e compilar", self.save_current, gap=0)
        tb.separator()
        grp = tk.Frame(tb, bg=PANEL)
        self.ctx_label = tk.Label(grp, text="", font=th.UI_S, bg=PANEL, fg=FG)
        self.ctx_label.pack(side="left", padx=(0, th.px(8)))
        self.ctx_menu = tk.Menu(self, tearoff=0)
        for text, icon, fn, kbd, color in (("Copiar para...", "swap", self.copy_power_ctx, "Ctrl+T", ACCENT),
                                           ("Explicar", "bulb", self.explain_ctx, "F1", th.PURPLE),
                                           ("Testar golpe", "film", self.test_ctx, None, th.OK)):
            TB(grp, text, icon, fn, kbd=kbd, icon_color=color).pack(side="left", padx=(0, th.px(6)))
            self.ctx_menu.add_command(label=text, accelerator=kbd or "", command=fn)
        tb.add(grp, "Poder selecionado", menu=self.ctx_menu, gap=0)
        tb.set_shown(grp, False)
        self.ctx_group = grp
        tb.add_right(TB(tb, "Buscar ação, personagem ou arquivo...", "search", self.open_palette, kbd="Ctrl+Shift+P",
                        icon_color=DIM))
        th.hline(bar)

        self.status_var = tk.StringVar()
        self.statusbar = th.StatusBar(self, self.status_var, on_hint=self.goto_def)
        self.statusbar.pack(fill="x", side="bottom")
        self.cursor_lbl = self.statusbar.cursor

        self.actbar = th.ActivityBar(self, self.set_area)
        self.actbar.pack(side="left", fill="y")
        for key, label, icon, tip in (("chars", "Elenco", "people", "Personagens"),
                                      ("game", "Jogo", "game", "Jogo: herostat, roster e mapas"),
                                      ("assets", "Assets", "picture", "Assets: IGB, texturas e efeitos"),
                                      ("create", "Criar", "add", "Criar e distribuir"),
                                      ("files", "Explorar", "folder", "Explorador de arquivos do projeto")):
            self.actbar.add(key, label, icon, tip)
        self.actbar.add("settings", "Ajustes", "settings", "Ajustes: tema, idioma, backups e Insight", bottom=True)
        main = ttk.Panedwindow(self, orient="horizontal")
        main.pack(fill="both", expand=True)

        # esquerda: Elenco (busca + Origem + uma lista) e Arquivos (vai para a área Explorar na fase 3)
        lf = tk.Frame(main, bg=PANEL)
        left = ttk.Notebook(lf, style="Areas.TNotebook", takefocus=0)
        left.pack(fill="both", expand=True)
        self.left = left
        el = tk.Frame(left, bg=PANEL)
        left.add(el, text="Elenco")
        self.elenco = el
        th.area_title(el, "Personagens")
        self.filter_var = tk.StringVar()
        self.npc_filter = self.filter_var  # um campo de busca só, para todas as origens
        top = tk.Frame(el, bg=PANEL)
        top.pack(fill="x", padx=th.px(8), pady=(th.px(4), th.px(8)))
        th.SearchEntry(top, self.filter_var, "Filtrar nome ou nome interno...").pack(fill="x")
        orow = tk.Frame(top, bg=PANEL)
        orow.pack(fill="x", pady=(th.px(8), 0))
        tk.Label(orow, text="Origem", font=th.UI_S, bg=PANEL, fg=DIM).pack(side="left", padx=(0, th.px(8)))
        self.origin_cb = ttk.Combobox(orow, state="readonly")
        self.origin_cb.pack(side="left", fill="x", expand=True)
        self.origin_cb.bind("<<ComboboxSelected>>", lambda e: self.set_origin(self._origin_keys[self.origin_cb.current()]))
        # legenda: forma + texto (cor nunca sozinha)
        leg = tk.Frame(el, bg=PANEL)
        leg.pack(side="bottom", fill="x")
        th.hline(leg)
        lr = tk.Frame(leg, bg=PANEL)
        lr.pack(fill="x", padx=th.px(8), pady=th.px(4))
        for i, (kind, text) in enumerate((("game", "no jogo"), ("out", "fora do jogo"), ("other", "outro jogo"), ("created", "criado"),
                                                  ("noncombat", "NPC sem combate"))):
            tk.Label(lr, image=th.status_img(kind), text=text, compound="left", font=th.UI_XS, bg=PANEL, fg=DIM, padx=th.px(2)).grid(
                row=i // 2, column=i % 2, sticky="w", padx=(0, th.px(14)), pady=1)
        th.hline(el)
        box = tk.Frame(el, bg=PANEL)
        box.pack(fill="both", expand=True)
        self.trees: dict[str, ttk.Treeview] = {}
        self.tree_frames = {}
        self.side_filters: dict[str, tk.StringVar] = {}
        side_btn = {"created": ("Clonar personagem / novo mod...", "copy", self.clone_character),
                    "other": ("Carregar pasta de outro jogo...", "folder", self.add_game),
                    "loose": ("Adicionar personagem (pasta)...", "people", self.add_loose)}
        self._origin_keys = ["all", "main", "padrao", "npc", "created", "other", "loose"]
        self._origin_names = {"all": "Todos", "main": "Jogo", "padrao": "MUA original", "npc": "NPCs", "created": "Criados",
                              "other": "Outro jogo", "loose": "Avulsos"}
        for key in self._origin_keys:
            cf = tk.Frame(box, bg=PANEL)
            if key in side_btn:
                # as ações da origem aparecem quando ela está escolhida
                text, icon, cmd = side_btn[key]
                TB(cf, text, icon, cmd, icon_color=ACCENT).pack(fill="x", padx=th.px(8), pady=(th.px(6), th.px(4)))
                if key in ("other", "loose"):
                    TB(cf, "Limpar lista", "close", lambda k=key: self.clear_projects(k), icon_color=DIM).pack(
                        fill="x", padx=th.px(8), pady=(0, th.px(4)))
                th.hline(cf)
            t = self._tree(cf, columns=("info",))
            t.bind("<<TreeviewOpen>>", self._char_open)
            t.bind("<Double-1>", lambda e: self._activate(e.widget))
            t.bind("<Return>", lambda e: self._activate(e.widget))
            t.bind("<Button-3>", self._char_menu)
            t.bind("<<TreeviewSelect>>", lambda e: self._tree_selected(e.widget), add="+")
            self.trees[key] = t
            self.tree_frames[key] = cf
            self._acts[t] = {}
        self.ctree = self.trees["main"]
        self.actions = self._acts[self.ctree]
        self.origin = None
        self.filter_var.trace_add("write", lambda *a: self.fill_characters())
        ff = ttk.Frame(left)
        th.area_title(ff, "Explorador")
        self.ftree = self._tree(ff)
        self._acts[self.ftree] = {}
        self.ftree.bind("<<TreeviewOpen>>", self._dir_open)
        self.ftree.bind("<Double-1>", lambda e: self._activate(e.widget))
        self.ftree.bind("<Return>", lambda e: self._activate(e.widget))
        left.add(ff, text="Arquivos")
        self.fill_files()
        self.area_frames = {"chars": el, "files": ff}
        for key, title in (("game", "Jogo"), ("assets", "Assets"), ("create", "Criar e distribuir")):
            f = self._build_area_cards(key, title)
            left.add(f, text=title)
            self.area_frames[key] = f
        f = self._build_settings_panel(left)
        left.add(f, text="Ajustes")
        self.area_frames["settings"] = f
        self.set_origin("main")
        main.add(lf, weight=0)

        # centro
        center = ttk.Panedwindow(main, orient="vertical")
        self.tabs = ttk.Notebook(center, style="Closable.TNotebook")
        self.tabs.bind("<ButtonPress-1>", self._tab_press, True)
        self.tabs.bind("<Button-3>", self._tab_menu)
        self.tabs.bind("<<NotebookTabChanged>>", lambda e: self._tab_changed())
        self.tabs.bind("<Button-2>", self._tab_middle)
        self.welcome = tk.Frame(self.tabs, bg=BG)
        self._build_welcome(self.welcome)
        self.tabs.add(self.welcome, text="Início", image=th.dot(ACCENT, 14, 7), compound="left")
        center.add(self.tabs, weight=5)

        pf = tk.Frame(center, bg=PANEL)
        ph = tk.Frame(pf, bg=th.mix(PANEL, BG, .4))
        ph.pack(fill="x")
        prow = tk.Frame(ph, bg=ph["bg"])
        prow.pack(fill="x", padx=10, pady=5)
        self.prob_toggle = th.IconButton(prow, "right", lambda: self.set_problems_open(not self._prob_open), bg=ph["bg"])
        self.prob_toggle.pack(side="left", padx=(0, 4))
        th.tooltip(self.prob_toggle, "Mostrar ou esconder a lista de problemas")
        tk.Label(prow, text=th.glyph("error"), font=th.ICON_S, bg=ph["bg"], fg=th.ERR_SOFT).pack(side="left", padx=(0, 6))
        tk.Label(prow, text="Problemas no arquivo", font=th.UI_SB, bg=ph["bg"], fg=FG).pack(side="left", padx=(0, 10))
        self.err_chip = th.chip(prow, "0 erros", "err")
        self.err_chip.pack(side="left", padx=(0, 6))
        self.warn_chip = th.chip(prow, "0 avisos", "warn")
        self.warn_chip.pack(side="left")
        self.prob_hint = tk.Label(prow, text="", font=th.UI_XS, bg=ph["bg"], fg=DIM)
        self.prob_hint.pack(side="right")
        self.prob_title = prow
        self._prob_head, self._prob_open, self._center_pw = ph, True, center
        th.hline(pf)
        self.ptree = self._tree(pf, columns=("ln", "tipo", "msg"), show="", height=6)
        self.ptree.column("ln", width=th.px(74), stretch=False, anchor="e")
        self.ptree.column("tipo", width=th.px(84), stretch=False, anchor="center")
        self.ptree.column("msg", width=th.px(400), stretch=True)
        self.ptree.tag_configure("erro", foreground=th.ERR_SOFT, background=th.mix(PANEL, th.ERR, .06))
        self.ptree.tag_configure("aviso", foreground=th.WARN_SOFT)
        self.ptree.bind("<<TreeviewSelect>>", self._prob_select)
        center.add(pf, weight=1)
        main.add(center, weight=1)
        center.bind("<Configure>", lambda e: (not self._prob_open) and self.after_idle(self._collapse_sash), add="+")

        # direita
        right = tk.Frame(main, bg=PANEL)
        oh = th.panel_header(right, "Estrutura do arquivo", None, icon="tree", icon_color=th.SYN_BLOCK)
        th.IconButton(oh.row, "close", lambda: self.set_outline_wanted(False), bg=PANEL, tip="Esconder a estrutura").pack(side="right")
        th.tooltip(oh.row.winfo_children()[-1], "Esconder a estrutura do arquivo (powerstyle, talentos...)")
        self.outline_filter = tk.StringVar()
        th.SearchEntry(right, self.outline_filter, "Filtrar FightMove ou trigger...").pack(fill="x", padx=8, pady=8)
        self.outline_filter.trace_add("write", lambda *a: self.fill_outline())
        th.hline(right)
        self.otree = self._tree(right, columns=("ln",))
        self.otree.column("ln", width=th.px(46), stretch=False, anchor="e")
        for tag, color in (("FightMove", FG), ("talent", th.SYN_KEY), ("other", DIM)):
            self.otree.tag_configure(tag, foreground=color)
        self.otree.configure(selectmode="extended")
        self.otree.bind("<<TreeviewSelect>>", self._outline_select)
        self.otree.bind("<Button-3>", self._outline_menu)
        self.otree.bind("<Delete>", lambda e: self._outline_action("delete"))
        self.otree.bind("<Control-c>", lambda e: self._outline_action("copy"))
        main.add(right, weight=0)
        self._main_pw, self._right_pane, self._right_shown = main, right, True
        self._outline_wanted = bool(th.read_settings().get("outline_open", True))
        # botão para reabrir a estrutura quando ela está escondida (canto do editor)
        self.outline_open_btn = tk.Label(self.tabs, text=th.glyph("tree") + "  Estrutura", font=th.UI_S, bg=th.SURFACE, fg=th.DIM,
                                         padx=8, pady=3, cursor="hand2")
        self.outline_open_btn.bind("<Button-1>", lambda e: self.set_outline_wanted(True))
        th.tooltip(self.outline_open_btn, "Mostrar a estrutura do arquivo (lista de FightMoves e triggers)")

        def place_sashes(tries=0):
            # espera a janela ter o tamanho de verdade; antes disso os painéis laterais abririam fechados
            w = main.winfo_width()
            if w < 700 and tries < 80:
                return self.after(50, lambda: place_sashes(tries + 1))
            main.sashpos(0, th.px(365))
            if len(main.panes()) > 2:
                self._place_outline_sash()
            if tries >= 0 and main.sashpos(0) < 100:  # o Tk ainda não aplicou: tenta de novo
                self.after(100, lambda: place_sashes(-1 if tries > 70 else tries + 1))

        self.after(50, place_sashes)
        self.after(120, lambda: self.set_problems_open(False))  # recolhido por padrão
        self.after(150, lambda: self._prob_counts(0, 0))

        for seq, fn in (("<Control-s>", self.save_current), ("<Control-S>", self.save_all), ("<Control-o>", self.open_dialog),
                        ("<Control-w>", self.close_current), ("<Control-t>", self.copy_power_ctx), ("<F12>", self.goto_def),
                        ("<Control-k>", self.edit_color), ("<Control-K>", self.colors_dialog),
                        ("<F1>", self.explain_ctx), ("<Control-P>", self.open_palette),
                        ("<Control-f>", find),
                        ("<Control-Key-1>", lambda: self.set_area("chars")), ("<Control-Key-2>", lambda: self.set_area("game")),
                        ("<Control-Key-3>", lambda: self.set_area("assets")), ("<Control-Key-4>", lambda: self.set_area("create")),
                        ("<Control-Key-5>", lambda: self.set_area("files")), ("<Control-Key-6>", lambda: self.set_area("settings")),
                        ("<Control-h>", lambda: self.current() and self.current().show_find(replace=True))):
            self.bind(seq, lambda e, f=fn: (f(), "break")[1])

    def _build_welcome(self, page: tk.Frame):
        box = tk.Frame(page, bg=BG)
        box.pack(fill="both", expand=True, padx=40, pady=30)
        top = tk.Frame(box, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="M", font=(th.UI_B[0], 16, "bold"), bg=ACCENT, fg="#ffffff", width=2).pack(side="left")
        tk.Label(top, text="MUA Studio", font=th.H1, bg=BG, fg=th.STRONG).pack(side="left", padx=12)
        tk.Label(box, text="Abra, edite e compile os arquivos de personagem do Marvel Ultimate Alliance.",
                 font=th.UI, bg=BG, fg=DIM, anchor="w").pack(fill="x", pady=(6, 0))
        th.section_title(box, "Como funciona")
        grid = th.CardGrid(box, minw=230)
        grid.pack(fill="x")
        for n, title, text in (
                ("1", "Escolha um personagem", "Na lista à esquerda, abra Talentos, Powerstyle, Entidades ou um Efeito."),
                ("2", "Edite", "Erros de ' ;' e de chaves aparecem em Problemas enquanto você digita."),
                ("3", "Ctrl+S compila", "Gera o binário que o jogo lê e atualiza o .txt ao lado. Sempre fica um backup.")):
            c = th.card(grid)
            hd = tk.Frame(c, bg=PANEL)
            hd.pack(fill="x", padx=12, pady=(10, 4))
            th.chip(hd, n, "info", font=th.UI_SB, padx=7).pack(side="left")
            tk.Label(hd, text=title, font=th.UI_B, bg=PANEL, fg=th.STRONG).pack(side="left", padx=8)
            d = tk.Label(c, text=text, font=th.UI_S, bg=PANEL, fg=DIM, justify="left", anchor="w")
            d.pack(fill="x", padx=12, pady=(0, 12))
            c.bind("<Configure>", lambda e, d=d: d.configure(wraplength=max(120, e.width - 26)))
            grid.add(c)
        th.section_title(box, "Atalhos")
        sc = tk.Frame(box, bg=BG)
        sc.pack(fill="x")
        for i, (k, text) in enumerate((
                ("Ctrl+T", "copiar um poder para outro personagem"),
                ("F12 / Ctrl+clique", "abrir o efeito, a variável, o move ou a entidade da linha"),
                ("Ctrl+K", "editar a cor da linha (clique no quadradinho ao lado do número da linha)"),
                ("Ctrl+Shift+K", "trocar ou recolorir todas as cores do arquivo"),
                ("Ctrl+F", "localizar no arquivo (F3 = próximo)"),
                ("F1", "explicar o poder (ou botão direito num poder)"),
                ("Ficha do personagem", "skins, talentos do herostat e a descrição de cada poder"),
                ("Ctrl+W", "fechar a aba (botão direito na aba: fechar as outras / todas)"))):
            r, c2 = i, 0
            th.chip(sc, k, "kbd", bg=th.SURFACE, font=th.MONO_S, padx=7, pady=2).grid(row=r, column=c2, sticky="w", pady=3)
            tk.Label(sc, text=text, font=th.UI_S, bg=BG, fg=FG, anchor="w", wraplength=th.px(620), justify="left").grid(
                row=r, column=c2 + 1, sticky="w", padx=(10, 22))

    def _tree(self, parent, **kw) -> ttk.Treeview:
        fr = ttk.Frame(parent)
        fr.pack(fill="both", expand=True)
        kw.setdefault("show", "tree")
        tv = ttk.Treeview(fr, selectmode="browse", **kw)
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True, padx=(4, 0), pady=(4, 0))
        if "info" in kw.get("columns", ()):
            tv.column("#0", stretch=True, width=th.px(190))
            tv.column("info", width=th.px(118), stretch=False, anchor="e")
        # cores por tipo de item (árvore de personagens e de arquivos)
        for tag, opts in (("char", {"foreground": FG}),("proj", {"foreground": th.STRONG, "font": th.UI_B}),
                          ("sheet", {"foreground": th.SHEET_FG}), ("power", {"foreground": th.SYN_KEY}),
                          ("group", {"foreground": DIM, "font": th.UI_SB}), ("dim", {"foreground": DIM}),
                          ("missing", {"foreground": th.ERR_SOFT}), ("meta", {"foreground": th.FAINT, "font": th.MONO_XS}),
                          ("unused", {"foreground": th.ERR}),
                          ("dir", {"foreground": FG}), ("bin", {"foreground": FG}), ("txt", {"foreground": DIM})):
            tv.tag_configure(tag, **opts)
        th.enable_hover(tv)
        th.tree_tooltips(tv)  # nome cortado na coluna: o texto inteiro aparece ao parar o mouse
        return tv

    # ---- status -------------------------------------------------------------------------
    def status(self, msg: str):
        self.status_var.set(msg)

    def set_cursor_status(self, ln, col):
        self.cursor_lbl.configure(text=f"Lin {ln}, Col {col}")

    # ---- projetos (jogo principal, outros jogos, personagens avulsos) ---------------------
    def all_projects(self) -> list[pj.Project]:
        return [self.proj] + ([self.created] if self.created.characters else []) + self.others + self.loose

    def all_characters(self) -> list[pj.Character]:
        return [c for p in self.all_projects() for c in p.characters]

    def project_for_path(self, path: str) -> pj.Project:
        best = self.proj
        for p in self.all_projects():
            for root in {p.root, getattr(p, "folder", p.root)}:
                a, b = os.path.normcase(os.path.abspath(path)), os.path.normcase(root).rstrip("\\/") + os.sep
                if a.startswith(b) and (best is self.proj and not self.proj.owns(path) or len(root) > len(best.root)):
                    best = p
        return best

    def _load_settings(self):
        import json
        if not self.settings_path or not os.path.isfile(self.settings_path):
            return
        try:
            with open(self.settings_path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return
        for path in data.get("other", []):
            if os.path.isdir(path):
                try:
                    self.others.append(pj.Project(path))
                except Exception:
                    pass
        for path in data.get("loose", []):
            if os.path.isdir(path):
                try:
                    self.loose.append(pj.LooseProject(path))
                except Exception:
                    pass

    def _save_settings(self):
        import json
        if not self.settings_path:
            return
        try:
            data = th.read_settings()  # mantém o que outras partes gravam (pastas padrão, tema...)
            with open(self.settings_path, "w", encoding="utf-8") as f:
                json.dump({**data, "other": [p.root for p in self.others], "loose": [p.folder for p in self.loose],
                           "lang": self.lang_var.get() if hasattr(self, "lang_var") else i18n.read_saved(),
                           "theme": th.read_mode()}, f, indent=1)
        except OSError:
            pass

    def _known(self, path: str) -> bool:
        n = os.path.normcase(os.path.abspath(path))
        return any(n in (os.path.normcase(p.root), os.path.normcase(getattr(p, "folder", p.root))) for p in self.all_projects())

    def add_game(self, path: str | None = None):
        path = path or filedialog.askdirectory(parent=self, title="Pasta de outra cópia do jogo (a que contém data e packages)")
        if not path:
            return None
        root = pj.find_game_root(path) or pj.find_content_root(path)
        if not root or not os.path.isdir(os.path.join(root, "data")):
            messagebox.showerror("Pasta inválida", "Não achei a pasta 'data' do jogo dentro de:\n" + path, parent=self)
            return None
        if self._known(root):
            self.status("Essa pasta já está carregada")
            return None
        proj = pj.Project(root)
        self.others.append(proj)
        self._after_projects_changed("other")
        self.status(f"Outro jogo carregado: {proj.root}   |   {len(proj.characters)} personagens")
        return proj

    def add_loose(self, path: str | None = None):
        path = path or filedialog.askdirectory(parent=self, title="Pasta do personagem (a do mod, com data/actors/packages dentro)",
                                               initialdir=th.default_dir("mods"))
        if not path:
            return None
        if self._known(path):
            self.status("Essa pasta já está carregada")
            return None
        proj = pj.LooseProject(path)
        self.loose.append(proj)
        self._after_projects_changed("loose")
        self.status(f"Personagem avulso carregado: {proj.folder}   |   {len(proj.characters)} personagem(ns) encontrados"
                    + ("" if proj.characters else "  (nenhum herostat nem pacote reconhecido; use a aba Arquivos)"))
        return proj

    def remove_project(self, proj: pj.Project):
        for lst in (self.others, self.loose):
            if proj in lst:
                lst.remove(proj)
        self._after_projects_changed(None)

    def _after_projects_changed(self, show: str | None):
        self._save_settings()
        self.fill_characters()
        self.fill_files()
        if show:
            self.set_origin(show)

    def _use(self, tree):
        """As funções da árvore trabalham sobre a árvore em que o usuário clicou."""
        if tree is None:
            return
        self.actions = self._acts[tree]
        if tree is not self.ftree:
            self.ctree = tree

    # ---- arvore de personagens -------------------------------------------------------------
    def _game_names(self) -> set[str]:
        """Nomes internos registrados no jogo principal (herostat + npcstat), para a cor das bolinhas."""
        if self._names is None:
            names = {c.name.lower() for c in self.proj.characters}
            try:
                names |= {c.name.lower() for c in self.proj.npcs()}
            except Exception:
                pass
            self._names = names
        return self._names

    def char_status(self, c: pj.Character) -> tuple[str, str, str]:
        """Cor, texto e forma do status: ● no jogo, ○ fora do jogo, ■ outro jogo, ◆ criado."""
        p = c.proj
        if p is self.created or getattr(p, "kind", "") == "criado":
            return th.ST_CREATED, "criado no MUA Studio", "created"
        if p in self.others:
            return th.ST_OTHER, f"de outro jogo ({p.label})", "other"
        if getattr(c, "is_npc", False) and getattr(c, "noncombat", False):
            return th.ST_NONCOMBAT, "NPC sem combate (sem powerstyle): tem skin, animações e HUD, mas não luta", "noncombat"
        if getattr(c, "fora_do_herostat", False):
            return th.ST_OUT, "fora do jogo (os arquivos estão na pasta, mas o herostat não lista o personagem)", "out"
        if p is self.proj:
            return th.ST_GAME, "no npcstat do jogo" if getattr(c, "is_npc", False) else "no herostat do jogo", "game"
        if c.name.lower() in self._game_names():
            return th.ST_GAME, "registrado no jogo", "game"
        return th.ST_OUT, "fora do jogo (não está no herostat nem no npcstat)", "out"

    def status_img(self, c: pj.Character, size: int = 14, d: int = 9):
        return th.status_img(self.char_status(c)[2], size, d)

    # ---- Elenco: origem escolhida no combobox ---------------------------------------------------
    def set_origin(self, key: str):
        if key not in self.tree_frames:
            key = "main"
        for f in self.tree_frames.values():
            f.pack_forget()
        self.tree_frames[key].pack(fill="both", expand=True)
        self.origin = key
        self._use(self.trees[key])
        self.set_area("chars")
        self._origin_labels()

    def _origin_labels(self):
        try:
            npcs = len(self.proj.npcs())
        except Exception:
            npcs = 0
        n = {"main": len(self.proj.characters), "padrao": len(self._padrao()[0]), "npc": npcs, "created": len(self.created.characters),
             "other": sum(len(p.characters) for p in self.others), "loose": sum(len(p.characters) for p in self.loose)}
        n["all"] = sum(v for k, v in n.items() if k != "padrao")   # os padrão já estão em Jogo ou fora dele, não somam em Todos
        self.origin_cb["values"] = [f"{i18n.tr(self._origin_names[k])} ({n[k]})" for k in self._origin_keys]
        if self.origin in self._origin_keys:
            self.origin_cb.current(self._origin_keys.index(self.origin))

    def fill_characters(self):
        self._names = None
        q = self.filter_var.get().lower().strip()
        for key, projs in (("main", [self.proj]), ("created", [self.created]), ("other", self.others), ("loose", self.loose)):
            t = self.trees[key]
            acts = self._acts[t]
            acts.clear()
            t.delete(*t.get_children())
            for p in projs:
                parent = ""
                if key != "main":
                    parent = t.insert("", "end", text=p.label, values=(f"{len(p.characters)} personagem(ns)",), open=True,
                                      tags=("proj",), image=th.mark(ACCENT, 14, 8))
                    acts[parent] = ("proj", p)
                    if not p.characters:
                        t.insert(parent, "end", text="(nenhum personagem reconhecido; veja a aba Arquivos)", tags=("dim",))
                qk = q  # um campo de busca só para todas as origens
                shown = 0
                for c in p.characters:
                    if qk and not all(w in f"{c.display} {c.name}".lower() for w in qk.split()):
                        continue
                    shown += 1
                    iid = t.insert(parent, "end", text=c.display, values=(c.name,), tags=("char",), image=self.status_img(c))
                    acts[iid] = ("char", c)
                    t.insert(iid, "end", text="...")
            if key != "main" and not projs:
                t.insert("", "end", text="(nada carregado: use o botão acima)", tags=("dim",))
        self.fill_npcs()
        self.fill_padrao()
        self.fill_all()
        self._empty_lists()
        if self.origin:
            self._origin_labels()
        if hasattr(self, "statusbar"):
            self.statusbar.set_project(f"Projeto: {self.proj.root}   |   {len(self.proj.characters)} personagens no herostat")

    def _empty_lists(self):
        """Estado vazio de cada origem: diz por que está vazia e o que fazer."""
        q = self.filter_var.get().strip()
        msgs = {"created": "Nada criado ainda: use 'Clonar personagem / novo mod...' acima ou Criar \u203a Criar personagem do zero."}
        for key, t in self.trees.items():
            if t.get_children():
                continue
            if q:
                t.insert("", "end", text=f"Nenhum personagem com \u201c{q}\u201d nesta origem. Limpe a busca ou escolha outra origem.",
                         tags=("dim",))
            elif key in msgs:
                t.insert("", "end", text=msgs[key], tags=("dim",))

    def fill_all(self):
        """Origem 'Todos': uma lista só com heróis do jogo, NPCs, criados, outro jogo e avulsos."""
        t = self.trees.get("all")
        if t is None:
            return
        acts = self._acts[t]
        acts.clear()
        t.delete(*t.get_children())
        q = self.filter_var.get().lower().strip()
        try:
            npcs = list(self.proj.npcs())
        except Exception:
            npcs = []
        chars = list(self.proj.characters) + npcs + list(self.created.characters)
        for p in self.others + self.loose:
            chars += list(p.characters)
        for c in chars:
            if q and not all(w in f"{c.display} {c.name}".lower() for w in q.split()):
                continue
            iid = t.insert("", "end", text=c.display, values=(c.name,), tags=("char",), image=self.status_img(c))
            acts[iid] = ("char", c)
            t.insert(iid, "end", text="...")

    def _padrao(self):
        """(disponíveis, faltando) dos 50 personagens padrão do jogo nesta pasta; refeito quando o herostat muda."""
        try:
            key = (self.proj.root, len(self.proj.characters), os.path.getmtime(self.proj.herostat_path or ""))
        except OSError:
            key = (self.proj.root, len(self.proj.characters), 0)
        c = getattr(self, "_padrao_cache", None)
        if c is None or c[0] != key:
            from creator import padrao
            self._padrao_cache = c = (key, padrao.characters(self.proj))
        return c[1]

    def fill_padrao(self):
        """Origem "MUA original": os personagens oficiais (MUA, XML1, XML2) cujos arquivos estão nesta pasta, estejam ou
        não no herostat. Dá para abrir a ficha e pegar os poderes deles; os que faltam arquivos aparecem no fim."""
        t = self.trees.get("padrao")
        if t is None:
            return
        acts = self._acts[t]
        acts.clear()
        t.delete(*t.get_children())
        q = self.filter_var.get().lower().strip()
        ok, missing = self._padrao()
        for c in ok:
            if q and not all(w in f"{c.display} {c.name}".lower() for w in q.split()):
                continue
            iid = t.insert("", "end", text=c.display, values=(c.name,), tags=("char",), image=self.status_img(c))
            acts[iid] = ("char", c)
            t.insert(iid, "end", text="...")
        if not q:
            t.insert("", "end", text=f"{len(ok)} de {len(ok) + len(missing)} personagens padrão têm os arquivos nesta pasta.",
                     tags=("dim",))
            for name, why in missing:
                t.insert("", "end", text=f"{name}: {why}", tags=("dim",))

    def fill_npcs(self):
        """Aba NPCs: todos os NPCs do npcstat. Os sem powerstyle (não lutam) ganham a bolinha azul."""
        if "npc" not in self.trees:
            return
        t = self.trees["npc"]
        acts = self._acts[t]
        acts.clear()
        t.delete(*t.get_children())
        q = self.npc_filter.get().lower().strip()
        try:
            npcs = self.proj.npcs()
        except Exception as e:
            t.insert("", "end", text=f"(npcstat ilegível: {e})", tags=("dim",))
            return
        for c in npcs:
            if q and q not in c.display.lower() and q not in c.name.lower() and q not in c.powerstyle.lower():
                continue
            iid = t.insert("", "end", text=c.display, values=(c.powerstyle or "sem combate",), tags=("char",),
                           image=self.status_img(c))
            acts[iid] = ("char", c)
            t.insert(iid, "end", text="...")
        if not npcs:
            t.insert("", "end", text="(nenhum NPC em data/npcstat)", tags=("dim",))

    def clear_projects(self, key: str):
        lst = self.others if key == "other" else self.loose
        if not lst:
            return self.status("A lista já está vazia")
        what = "outros jogos" if key == "other" else "personagens avulsos"
        if not messagebox.askyesno("Limpar lista", f"Tirar os {len(lst)} {what} da lista?\n\nNada é apagado do disco; "
                                   "você pode carregá-los de novo depois.", parent=self):
            return
        open_paths = [t for t in self.editors() if any(p.owns(t.path) for p in lst)]
        dirty = [t for t in open_paths if t.modified]
        if dirty:
            return messagebox.showwarning("Salve antes", "Arquivos dessas pastas estão abertos com alterações não salvas:\n\n"
                                          + "\n".join(os.path.basename(t.path) for t in dirty), parent=self)
        for t in open_paths:
            self.tabs.forget(t)
            t.destroy()
        n = len(lst)
        lst.clear()
        self._after_projects_changed(key)
        self.status(f"{n} {what} tirados da lista")

    def fill_files(self):
        t = self.ftree
        acts = self._acts[t]
        acts.clear()
        t.delete(*t.get_children())
        projs = [p for p in self.all_projects() if p.kind != "criado"]
        for p in projs:
            parent = ""
            if len(projs) > 1:
                parent = t.insert("", "end", text=p.label + ("" if p is not self.proj else "   (jogo principal)"), open=p is self.proj)
            base = getattr(p, "folder", p.root)
            if p.kind == "avulso":
                acts[parent] = ("dir", base)
                t.insert(parent, "end", text="...")
                continue
            for d in ("data", "effects", "packages"):
                dp = os.path.join(p.root, d)
                if os.path.isdir(dp):
                    iid = t.insert(parent, "end", text=d, open=False)
                    acts[iid] = ("dir", dp)
                    t.insert(iid, "end", text="...")

    def _char_open(self, e):
        self._use(e.widget if e is not None else None)
        t = self.ctree
        iid = t.focus()
        act = self.actions.get(iid)
        if not act:
            return
        kids = t.get_children(iid)
        if not (len(kids) == 1 and t.item(kids[0], "text") == "..."):
            return
        t.delete(*kids)
        if act[0] == "char":
            self._fill_char(iid, act[1])
        elif act[0] == "lazy":
            act[1](iid)

    def _leaf(self, parent, text, action, info="", kind="", color=None):
        iid = self.ctree.insert(parent, "end", text=text, values=(info,), tags=(kind,) if kind else (),
                                image=th.mark(color, 14, 6) if color else th.blank())
        self.actions[iid] = action
        return iid

    def _fill_npc(self, iid, c: pj.Character):
        proj = c.proj
        self._leaf(iid, "NPCStat", ("npcstat", c), info="atributos, vida, dano, talentos", kind="sheet", color=th.AMBER)
        pp = c.powerstyle_path
        if getattr(c, "noncombat", False):  # não luta: sem powerstyle nem moves; skins, animações e HUD continuam
            self.ctree.insert(iid, "end", text="NPC sem combate: sem powerstyle (skins, HUD e animações abaixo)",
                              tags=("meta",), image=th.status_img("noncombat"))
            for p in c.entity_paths:
                self._leaf(iid, "Entidades", ("open", p, None), info=os.path.basename(p), color=th.SYN_VAR)
            return self._npc_tail(iid, c)
        self._leaf(iid, "Powerstyle", ("open", pp, None), info=os.path.basename(pp) if pp else f"{c.powerstyle}: não encontrado",
                   kind="" if pp else "missing", color=ACCENT)
        moves = []
        if pp:
            try:
                moves = [m for m in proj.load(pp).children if m.name == "FightMove" and m.get("name")]
            except Exception:
                pass
        g = self.ctree.insert(iid, "end", text="Moves", values=(str(len(moves)),), open=True, tags=("group",),
                              image=th.mark(th.SYN_KEY, 14, 6))
        for m in moves:
            nm = m.get("name")
            self._leaf(g, nm, ("open", pp, r"^\s*name\s*=\s*" + re.escape(nm) + r"\s*;"),
                       info=" ".join(x for x in (m.get("aitype", ""), m.get("animenum", "")) if x), kind="power" if nm.lower().startswith("power") else "")
        if not moves:
            self.ctree.insert(g, "end", text="(nenhum: use 'Converter poder de herói para este NPC')", tags=("dim",))
        for p in c.entity_paths:
            self._leaf(iid, "Entidades", ("open", p, None), info=os.path.basename(p), color=th.SYN_VAR)
        self._npc_tail(iid, c)

    def _npc_tail(self, iid, c: pj.Character):
        tree, acts = self.ctree, self.actions
        self._resource_groups(iid, c, tree, acts)
        s = c.stats
        tree.insert(iid, "end", text=f"skin {s.get('skin', '-')}  \u00b7  anims {c.anims or '-'}  \u00b7  som {c.sounddir or '-'}",
                    tags=("meta",), image=th.blank())
        tree.insert(iid, "end", text=f"nível {s.get('level', '-')}  \u00b7  vida {s.get('specific_health', '-')}  \u00b7  "
                    f"dano x{s.get('npcdamagescale', '1')}  \u00b7  time {s.get('team', '-')}", tags=("meta",), image=th.blank())

    def _resource_groups(self, iid, c: pj.Character, tree, acts):
        """Grupos 'Efeitos usados', 'Models' e 'Pacotes' de um personagem (herói ou NPC)."""
        proj = c.proj

        def fill_fx(node, c=c):
            fx = ops.effects_with_usage(c)
            main = transfer.effects_folder(c)
            unused = 0
            for v, p, who in fx:
                parts = v.split("/")
                short = parts[-1] if len(parts) == 3 and parts[0].lower() == "char" and parts[1].lower() == main else v
                if not p:
                    info, kind = "não existe", "missing"
                elif not who:
                    info, kind = "Não usado", "unused"
                    unused += 1
                else:
                    info, kind = who[0] + (f"  +{len(who) - 1}" if len(who) > 1 else ""), ""
                self._leaf(node, short + ("" if not who else "   \u00b7  " + ", ".join(who)), ("open", p, None, ("fx", c, v)),
                           info=info, kind=kind)
            tree.item(node, values=(f"{len(fx) - unused}" + (f"  ({unused} sem uso)" if unused else ""),))
            if not fx:
                tree.insert(node, "end", text="(nenhum)", tags=("dim",))

        def fill_md(node, c=c):
            md = ops.char_models(c)
            for v, p, where in md:
                self._leaf(node, v, ("model", p, None, ("model", c, v)), info=where if p else "não existe", kind="" if p else "missing")
            tree.item(node, values=(str(len(md)),))
            if not md:
                tree.insert(node, "end", text="(nenhum)", tags=("dim",))

        def fill_pk(node, c=c):
            for p in c.packages:
                self._leaf(node, os.path.basename(p), ("open", p, None))
            if not c.packages:
                tree.insert(node, "end", text="(nenhum)", tags=("dim",))

        for label, fn, color, info in (("Efeitos", fill_fx, th.SYN_PATH, ""), ("Models", fill_md, th.SYN_VAR, ""),
                                       ("Pacotes", fill_pk, th.PINK, str(len(c.packages)))):
            g = tree.insert(iid, "end", text=label, values=(info,), image=th.mark(color, 14, 6))
            acts[g] = ("lazy", fn)
            tree.insert(g, "end", text="...")

    def _fill_char(self, iid, c: pj.Character):
        if c.is_npc:
            return self._fill_npc(iid, c)
        proj = c.proj
        self._leaf(iid, "Ficha do personagem", ("sheet", c), kind="sheet", color=th.AMBER)
        hs = getattr(proj, "snippets", {}).get(c.name.lower()) or proj.herostat_path
        if hs:
            self._leaf(iid, "Herostat", ("open", hs, r"^\s*name\s*=\s*" + re.escape(c.name) + r"\s*;"),
                       info="atributos e skins" if proj.kind == "jogo" else os.path.basename(hs), color=DIM)
        tp, pp = c.talents_path, c.powerstyle_path
        self._leaf(iid, "Talentos", ("open", tp, None), info=os.path.basename(tp) if tp else "não encontrado",
                   kind="" if tp else "missing", color=th.SYN_BLOCK)
        self._leaf(iid, "Powerstyle", ("open", pp, None), info=os.path.basename(pp) if pp else "não encontrado",
                   kind="" if pp else "missing", color=ACCENT)
        powers = c.powers()
        if powers:
            g = self.ctree.insert(iid, "end", text="Poderes", values=(str(len(powers)),), open=True, tags=("group",),
                                  image=th.mark(th.SYN_KEY, 14, 6))
            for tn, dn, mv in powers:
                self._leaf(g, dn or tn, ("power", c, tn, mv), info=f"[{mv}]", kind="power")
        for p in c.entity_paths:
            self._leaf(iid, "Entidades", ("open", p, None), info=os.path.basename(p), color=th.SYN_VAR)
        tree, acts = self.ctree, self.actions

        self._resource_groups(iid, c, tree, acts)
        skins = ", ".join(s for s, _ in c.skins)
        tree.insert(iid, "end", text=f"skins {skins}  \u00b7  anims {c.anims}  \u00b7  som {c.sounddir}", tags=("meta",),
                    image=th.blank())

    def _activate(self, tree):
        self._use(tree)
        act = self.actions.get(tree.focus())
        if not act:
            return
        if act[0] == "char":  # ação padrão do personagem: abrir a ficha (NPC: a ficha é o NPCStat)
            c = act[1]
            self.open_npcstat(c.name) if c.is_npc else self.open_sheet(c)
            return "break"
        if act[0] == "npcstat":
            self.open_npcstat(act[1].name)
        elif act[0] == "sheet":
            self.open_sheet(act[1])
        elif act[0] == "model":
            if act[1] and act[1].lower().endswith(".igb"):
                self.galeria("view_igb", act[1])
            elif act[1]:
                os.startfile(os.path.dirname(act[1]))
                self.status(f"Model .igb não abre no editor de texto: mostrando a pasta de {os.path.basename(act[1])}")
        elif act[0] in ("open", "file"):
            if act[1]:
                self.open_file(act[1], act[2] if len(act) > 2 else None)
        elif act[0] == "power":
            _, c, tn, mv = act
            if c.powerstyle_path:
                tab = self.open_file(c.powerstyle_path)
                if tab and not tab.goto_regex(r"^\s*name\s*=\s*" + re.escape(mv) + r"\s*;"):
                    tab.goto_regex(re.escape(tn))
        return "break"

    def _char_menu(self, e):
        self._use(e.widget)
        tree = self.ctree
        iid = tree.identify_row(e.y)
        if not iid:
            return
        tree.selection_set(iid)
        tree.focus(iid)
        act = self.actions.get(iid)
        if not act:
            return
        ctx, scope = self._ctx_for_item(tree, iid, act)
        if scope is None:
            return
        if scope in ("char", "npc", "power"):
            self.set_ctx(ctx)
        m = tk.Menu(self, tearoff=0)
        if not actions.build_context_menu(self, m, scope, ctx, bold_font=th.UI_B, danger_fg=th.ERR_SOFT):
            return
        m.tk_popup(e.x_root, e.y_root)

    def _ctx_for_item(self, tree, iid, act) -> tuple:
        """Contexto (personagem, poder, arquivo...) e escopo do item da lista em que se clicou."""
        if act[0] == "power":
            _, c, tn, mv = act
            return actions.Ctx(char=c, talent=tn, power=tree.item(iid, "text"), move=mv), "power"
        if act[0] in ("char", "npcstat", "sheet"):
            c = act[1]
            return actions.Ctx(char=c), ("npc" if c.is_npc else "char")
        if act[0] == "proj":
            return actions.Ctx(proj=act[1]), "proj"
        if act[0] in ("open", "model") and (act[1] or len(act) > 3):
            res = act[3] if len(act) > 3 else ()
            return actions.Ctx(path=act[1] or "", kind=act[0], res=res, char=res[1] if res else None), "file"
        return actions.Ctx(), None

    def _tree_selected(self, tree):
        """Seleção na lista alimenta o contexto: poder selecionado mostra o grupo 'Poder' na toolbar."""
        iid = tree.focus()
        act = self._acts.get(tree, {}).get(iid)
        if act and act[0] == "power":
            ctx, _ = self._ctx_for_item(tree, iid, act)
            return self.set_ctx(ctx)
        acts = self._acts.get(tree, {})
        while iid:
            a = acts.get(iid)
            if a and a[0] in ("char", "npcstat", "sheet"):
                return self.set_ctx(actions.Ctx(char=a[1]))
            iid = tree.parent(iid)

    # ---- contexto atual (o que a toolbar e a paleta usam) ----------------------------------------
    def current_ctx(self) -> actions.Ctx:
        return self.sel_ctx

    def set_ctx(self, ctx: actions.Ctx):
        self.sel_ctx = ctx
        on = bool(ctx.char is not None and ctx.talent)
        if on:
            self.ctx_label.configure(text=f"Poder: {ctx.power or ctx.talent}")
        self.toolbar.set_shown(self.ctx_group, on)

    def editor_ctx_later(self, tab):
        if getattr(self, "_ctx_job", None):
            self.after_cancel(self._ctx_job)
        self._ctx_job = self.after(200, lambda: self._editor_ctx(tab))

    def _editor_ctx(self, tab):
        self._ctx_job = None
        if self.current() is not tab or not tab.char:
            return
        b = tab.block_at_cursor()
        talent = None
        if b is not None and b.name in ("FightMove", "talent"):
            talent = b if b.name == "talent" else tab.char.talent_for_move(b)
        if talent is None:
            return self.set_ctx(actions.Ctx(char=tab.char))
        self.set_ctx(actions.Ctx(char=tab.char, talent=talent.get("name", ""), power=talent.get("descname", ""),
                                 move=b.get("name", "") if b.name == "FightMove" else talent.get("power", "")))

    def copy_power_ctx(self):
        c = self.sel_ctx
        if c.char is not None and c.talent:
            return self.copy_power(c.char, c.talent)
        return self.copy_power()

    def explain_ctx(self):
        c = self.sel_ctx
        if c.char is not None and c.talent and not self.current():
            return self.explain_talent(c.char, c.talent)
        return self.explain()

    def test_ctx(self):
        c = self.sel_ctx
        return self.galeria("test_move", c.char or self.selected_char(), c.move or None)

    def open_power(self, c, tn, mv):
        """Abre o powerstyle no FightMove do poder (o mesmo que o duplo clique num poder da lista)."""
        if c.powerstyle_path:
            tab = self.open_file(c.powerstyle_path)
            if tab and not tab.goto_regex(r"^\s*name\s*=\s*" + re.escape(mv) + r"\s*;"):
                tab.goto_regex(re.escape(tn))

    def reload_folder(self, p):
        p._cache.clear()
        p.reload_characters()
        self._after_projects_changed(None)

    def reload_character(self, char):
        """Relê do disco tudo de um personagem: arquivos (talentos, powerstyle, entidades, pacotes), o herostat/
        npcstat, as abas de editor abertas com arquivos dele (as sem alterações), a ficha e a lista."""
        if char is None:
            return
        p, name, npc = char.proj, char.name.lower(), getattr(char, "is_npc", False)
        try:
            rels, _ = ops.character_files(char, with_assets=False)
            paths = {os.path.normcase(os.path.join(p.root, *r.split("/"))) for r in rels}
        except Exception:
            paths = set()
        for x in (char.talents_path, char.powerstyle_path, *char.entity_paths, *char.packages):
            if x:
                paths.add(os.path.normcase(x))
        p._cache.clear()
        p._vars = None
        tools = getattr(self, "anim_tools", None)
        if tools is not None and hasattr(tools, "_names"):
            tools._names.clear()
        p.reload_characters()
        new = next((c for c in (p.npcs() if npc else p.characters) if c.name.lower() == name), None)
        reloaded, kept = 0, []
        for t in self.editors():
            if os.path.normcase(t.path) in paths or os.path.normcase(getattr(t, "bin_path", "") or "") in paths:
                if t.modified:
                    kept.append(os.path.basename(t.path))
                    continue
                t.load()
                reloaded += 1
            if new is not None and getattr(t, "char", None) is not None and t.char.name.lower() == name and t.char.proj is p:
                t.char = new
        for tid in self.tabs.tabs():
            w = self.nametowidget(tid)
            if isinstance(w, SheetTab) and w.char.name.lower() == name and w.char.proj is p:
                if new is not None:
                    w.char = new
                    w.fill()
        self.fill_files()
        self.fill_characters()
        msg = f"{char.display}: arquivos relidos do disco" + (f", {reloaded} aba(s) atualizada(s)" if reloaded else "")
        if kept:
            msg += f"; NÃO recarregadas (têm alterações não salvas): {', '.join(kept)}"
        if new is None:
            msg += " — o personagem não está mais na lista desta pasta"
        self.status(msg)

    def show_welcome(self):
        if str(self.welcome) not in self.tabs.tabs():
            self.tabs.insert(0, self.welcome, text="Início", image=th.dot(ACCENT, 14, 7), compound="left")
        self.tabs.select(self.welcome)

    # ---- arvore de arquivos -------------------------------------------------------------------
    def _dir_open(self, _e):
        self._use(self.ftree)
        t = self.ftree
        iid = t.focus()
        act = self.actions.get(iid)
        kids = t.get_children(iid)
        if not act or act[0] != "dir" or not (len(kids) == 1 and t.item(kids[0], "text") == "..."):
            return
        t.delete(*kids)
        try:
            names = sorted(os.listdir(act[1]), key=str.lower)
        except OSError:
            return
        shown = set()
        for n in names:
            p = os.path.join(act[1], n)
            if os.path.isdir(p):
                c = t.insert(iid, "end", text=n)
                self.actions[c] = ("dir", p)
                t.insert(c, "end", text="...")
        for n in names:
            p = os.path.join(act[1], n)
            if os.path.isfile(p) and pj.is_editable(p):
                b = pj.binary_of(p)
                if b.lower() in shown:
                    continue
                shown.add(b.lower())
                c = t.insert(iid, "end", text=os.path.basename(b))
                self.actions[c] = ("file", b, None)
        for n in names:  # .txt soltos (anotacoes, herostat de mod)
            p = os.path.join(act[1], n)
            if os.path.isfile(p) and n.lower().endswith((".txt", ".xml", ".json")) and not pj.is_editable(p):
                c = t.insert(iid, "end", text=n)
                self.actions[c] = ("file", p, None)

    # ---- abas -------------------------------------------------------------------------------------
    def editors(self) -> list[EditorTab]:
        return [w for w in (self.nametowidget(t) for t in self.tabs.tabs()) if isinstance(w, EditorTab)]

    def current(self) -> EditorTab | None:
        sel = self.tabs.select()
        w = self.nametowidget(sel) if sel else None
        return w if isinstance(w, EditorTab) else None

    def open_file(self, path: str | None, search: str | None = None) -> EditorTab | None:
        if not path:
            return None
        target = pj.binary_of(path) if pj.is_editable(path) else path
        for tab in self.editors():
            if os.path.normcase(tab.path) == os.path.normcase(target):
                self.tabs.select(tab)
                if search:
                    tab.goto_regex(search)
                return tab
        try:
            tab = EditorTab(self, path)
        except Exception as e:
            messagebox.showerror("Não foi possível abrir", f"{path}\n\n{e}", parent=self)
            return None
        self.tabs.add(tab, text=os.path.basename(tab.path), image=self._tab_icon(tab.path), compound="left")
        self.tabs.select(tab)
        self.update_tab_title(tab)
        if search:
            self.after(30, lambda: tab.goto_regex(search))
        tab.text.focus_set()
        return tab

    @staticmethod
    def _tab_icon(path: str):
        p = path.replace("\\", "/").lower()
        for key, color in (("/powerstyles/", ACCENT), ("/talents/", th.SYN_BLOCK), ("herostat", DIM), ("npcstat", DIM),
                           ("/effects/", th.SYN_PATH), ("/entities/", th.SYN_VAR), ("/packages/", th.PINK)):
            if key in p:
                return th.dot(color, 14, 7)
        return th.dot(th.FAINT, 14, 7)

    def update_tab_title(self, tab: EditorTab):
        try:
            self.tabs.tab(tab, text=("● " if tab.modified else "") + os.path.basename(tab.path))
        except tk.TclError:
            pass
        self.update_dirty_count()

    def update_dirty_count(self):
        if hasattr(self, "statusbar"):
            self.statusbar.set_dirty(sum(1 for t in self.editors() if t.modified))

    def set_outline_wanted(self, on: bool):
        """Escolha do usuário: lembra no settings.json e aplica na hora."""
        self._outline_wanted = on
        th.set_setting("outline_open", on)
        self._show_outline(self.current() is not None, force=True)

    def _show_outline(self, on: bool, force: bool = False):
        """'Estrutura do arquivo' fica SEMPRE aberta (em qualquer aba; sem arquivo ela mostra um aviso), até o usuário
        fechar pelo X do cabeçalho. Fechada, o botão 'Estrutura' no canto reabre. A escolha fica no settings.json."""
        if not force:
            self.fill_outline()
        on = self._outline_wanted
        # botão de reabrir: sempre que a estrutura estiver escondida
        if not self._outline_wanted:
            self.outline_open_btn.place(relx=1.0, y=1, anchor="ne", x=-4)
            self.outline_open_btn.lift()
        else:
            self.outline_open_btn.place_forget()
        if on == self._right_shown and not force:
            return
        self._right_shown = on
        pw = self._main_pw
        if on:
            if str(self._right_pane) not in [str(p) for p in pw.panes()]:
                pw.add(self._right_pane, weight=0)
            self._place_outline_sash()
        elif str(self._right_pane) in [str(p) for p in pw.panes()]:
            pw.forget(self._right_pane)

    def _place_outline_sash(self, tries=0):
        """Dá ~300 px à estrutura; repete até o Tk aplicar (antes ela ficava com 3 px, praticamente invisível)."""
        pw = self._main_pw
        if not self._right_shown or len(pw.panes()) < 3:
            return
        total = pw.winfo_width()
        want = max(total // 2, total - th.px(300))
        try:
            pw.sashpos(1, want)
        except tk.TclError:
            pass
        if tries < 12 and self._right_pane.winfo_width() < th.px(200):
            self.after(80, lambda: self._place_outline_sash(tries + 1))

    def _tab_changed(self):
        tab = self.current()
        self._show_outline(tab is not None)
        if tab:
            self.show_tab_info(tab)
            parts = tab.proj.rel(tab.path).replace("\\", "/").split("/")
            first = tab.char.display if tab.char else (None if tab.proj is self.proj else tab.proj.label)
            self.header.set_path(parts, first)
            self.statusbar.ftype.configure(text="XMLB binário (little-endian)" if tab.compilable else "Texto solto")
            ln, col = tab.text.index("insert").split(".")
            self.set_cursor_status(int(ln), int(col) + 1)
            self.editor_ctx_later(tab)
        else:
            sel = self.tabs.select()
            w = self.nametowidget(sel) if sel else None
            char = getattr(w, "char", None)
            label = self.tabs.tab(sel, "text") if sel and w is not self.welcome else ""
            self.header.set_path(["Ficha do personagem"] if isinstance(w, SheetTab) else [label] if label else [],
                                 char.display if isinstance(w, SheetTab) and char else None)
            self.statusbar.ftype.configure(text="")
            self.cursor_lbl.configure(text="")
            self.ptree.delete(*self.ptree.get_children())
            self.fill_outline()  # sem arquivo: a estrutura continua aberta, com o aviso
            self._prob_counts(0, 0)
            if isinstance(w, SheetTab):
                w.update_crumb()
                if w.sel_talent:
                    w._select()  # volta o poder selecionado da ficha para a toolbar
                else:
                    self.set_ctx(actions.Ctx(char=w.char))

    def _tab_at(self, e):
        try:
            return self.nametowidget(self.tabs.tabs()[self.tabs.index(f"@{e.x},{e.y}")])
        except (tk.TclError, IndexError):
            return None

    def _close_widget(self, w) -> bool:
        if isinstance(w, EditorTab):
            return self.close_tab(w)
        if isinstance(w, (extras.HerostatTab, extras.NpcstatTab)) and w.dirty:
            r = th.ask_unsaved(self, "Esta lista tem alterações que ainda não foram salvas. O que fazer antes de fechar?",
                               save_label="Salvar")
            if r == "cancel" or (r == "save" and not w.save()):
                return False
        if w is not None:
            self.tabs.forget(w)
        return True

    def _tab_press(self, e):
        if "tabclose" in str(self.tabs.identify(e.x, e.y)):
            w = self._tab_at(e)
            self.after_idle(lambda: self._close_widget(w))
            return "break"

    def _tab_menu(self, e):
        w = self._tab_at(e)
        if w is None:
            return
        self.tabs.select(w)
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Fechar", accelerator="Ctrl+W", command=lambda: self._close_widget(w))
        m.add_command(label="Fechar as outras", command=lambda: self.close_many(keep=w))
        m.add_command(label="Fechar todas", command=self.close_many)
        if isinstance(w, EditorTab):
            m.add_separator()
            m.add_command(label="Mostrar na pasta", command=lambda: os.startfile(os.path.dirname(w.path)))
        m.tk_popup(e.x_root, e.y_root)

    def close_many(self, keep=None):
        for t in self.tabs.tabs():
            w = self.nametowidget(t)
            if w is not keep and not self._close_widget(w):
                break

    def _tab_middle(self, e):
        try:
            idx = self.tabs.index(f"@{e.x},{e.y}")
        except tk.TclError:
            return
        w = self.nametowidget(self.tabs.tabs()[idx])
        if isinstance(w, EditorTab):
            self.close_tab(w)

    def show_tab_info(self, tab: EditorTab):
        p = self.ptree
        p.delete(*p.get_children())
        for ln, kind, msg in tab.problems[:500]:
            p.insert("", "end", values=(f"Lin {ln}", kind.upper(), msg), tags=(kind,))
        ne = sum(1 for x in tab.problems if x[1] == "erro")
        self._prob_counts(ne, len(tab.problems) - ne)
        self.fill_outline()

    def set_problems_open(self, on: bool):
        self._prob_open = on
        body = self.ptree.master
        if on:
            body.pack(fill="both", expand=True)
            h = self._center_pw.winfo_height()
            if h > 200:
                self._center_pw.sashpos(0, max(h // 2, h - th.px(200)))
        else:
            body.pack_forget()
            self.after_idle(self._collapse_sash)
        self.prob_toggle.configure(text=th.glyph("down" if on else "right"))

    def _collapse_sash(self):
        try:
            h = self._center_pw.winfo_height()
            if h > 100:
                self._center_pw.sashpos(0, h - self._prob_head.winfo_reqheight() - 2)
        except tk.TclError:
            pass

    def _prob_counts(self, ne: int, nw: int):
        if ne and not self._prob_open:
            self.set_problems_open(True)  # abre sozinho quando há erro
        self.prob_hint.configure(text="Clique em um item para ir até a linha" if ne or nw else
                                 "Nenhum problema. Erros de ';' e de chaves aparecem aqui enquanto você digita.")
        self.err_chip.configure(text=f"{ne} erro" + ("" if ne == 1 else "s"))
        self.warn_chip.configure(text=f"{nw} aviso" + ("" if nw == 1 else "s"))
        th.chip_recolor(self.err_chip, "err" if ne else "dim")
        th.chip_recolor(self.warn_chip, "warn" if nw else "dim")
        self.statusbar.set_kind("err" if ne else "warn" if nw else "ok")

    def fill_outline(self):
        o = self.otree
        o.delete(*o.get_children())
        tab = self.current()
        if not tab:
            o.insert("", "end", text="Nenhum arquivo aberto.", tags=("other",))
            return
        if tab.tree is None:
            o.insert("", "end", text="Sem blocos para listar (arquivo de texto ou com erro de sintaxe).", tags=("other",))
            return
        q = self.outline_filter.get().lower().strip()
        for n in tab.tree.children:
            label = n.get("name") or n.get("filename") or n.get("descname") or ""
            text = (label if n.name == "FightMove" else f"{n.name}   {label}") if label else n.name
            extra = n.get("descname") if n.name == "talent" else n.get("animenum") if n.name == "FightMove" else None
            if n.name == "FightMove" and tab.char:
                tt = tab.char.talent_for_move(n)
                if tt is not None and tt.get("descname"):
                    extra = f"{tt.get('descname')}" + (f"  ({extra})" if extra else "")
            if extra:
                text += f"   ·  {extra}"
            if q and q not in text.lower():
                continue
            kind = n.name if n.name in ("FightMove", "talent") else "other"
            color = {"FightMove": th.SYN_BLOCK, "talent": th.SYN_KEY}.get(kind, th.FAINT)
            o.insert("", "end", text=text, values=(n.line,), tags=(kind,), image=th.mark(color, 14, 6))
        if q and not o.get_children():
            o.insert("", "end", text=f"Nada com \u201c{q}\u201d neste arquivo.", tags=("other",))

    def _outline_menu(self, e):
        iid = self.otree.identify_row(e.y)
        if not iid:
            return
        if iid not in self.otree.selection():
            self.otree.selection_set(iid)
        n = len(self.otree.selection())
        m = tk.Menu(self, tearoff=0)
        m.add_command(label="Copiar bloco" if n == 1 else f"Copiar {n} blocos", accelerator="Ctrl+C",
                      command=lambda: self._outline_action("copy"))
        m.add_command(label="Excluir bloco..." if n == 1 else f"Excluir {n} blocos...", accelerator="Del",
                      command=lambda: self._outline_action("delete"))
        m.add_separator()
        m.add_command(label="Ctrl+clique ou Shift+clique seleciona vários", state="disabled")
        m.tk_popup(e.x_root, e.y_root)

    def _outline_action(self, what: str):
        tab = self.current()
        sel = self.otree.selection()
        if not tab or not sel:
            return
        lines = [self.otree.item(i, "values")[0] for i in sel]  # antes de reler: reler recria a lista
        nodes = tab.nodes_at_lines(lines)
        if what == "copy":
            tab.copy_nodes(nodes)
        else:
            tab.delete_nodes(nodes)
        return "break"

    def _outline_select(self, _e):
        sel = self.otree.selection()
        tab = self.current()
        if sel and tab:
            v = self.otree.item(sel[0], "values")
            if v:
                tab.goto_line(int(v[0]))

    def _prob_select(self, _e):
        sel = self.ptree.selection()
        tab = self.current()
        if sel and tab:
            tab.goto_line(int(re.sub(r"\D", "", str(self.ptree.item(sel[0], "values")[0]))))

    # ---- comandos ------------------------------------------------------------------------------------
    def open_dialog(self):
        p = filedialog.askopenfilename(parent=self, initialdir=os.path.join(self.proj.root, "data"),
                                       filetypes=[("Arquivos do MUA", "*.engb *.xmlb *.pkgb *.txt"), ("Todos", "*.*")])
        if p:
            self.open_file(os.path.normpath(p))

    def save_current(self):
        tab = self.current()
        if tab:
            tab.save()

    def save_all(self):
        for tab in self.editors():
            if tab.modified and not tab.save():
                self.tabs.select(tab)
                break

    def reload_current(self):
        tab = self.current()
        if tab and (not tab.modified or messagebox.askyesno("Recarregar", "Descartar as alterações não salvas desta aba?", parent=self)):
            tab.load()

    def after_save(self, tab: EditorTab):
        tab.proj._vars = None
        hs = [tab.proj.herostat_path] + list(getattr(tab.proj, "snippets", {}).values())
        if any(h and os.path.normcase(tab.path) == os.path.normcase(pj.binary_of(h)) for h in hs):
            self.reload_project()

    def reload_project(self):
        for p in self.all_projects():
            p._cache.clear()
            p._vars = None
            p.reload_characters()
        self.fill_files()
        self.fill_characters()
        self.status(f"Herostat relido: {len(self.proj.characters)} personagens")

    def close_tab(self, tab: EditorTab) -> bool:
        if tab.modified:
            r = th.ask_unsaved(self, f"{os.path.basename(tab.path)} tem alterações que ainda não foram compiladas. "
                                     "O que fazer antes de fechar?")
            if r == "cancel" or (r == "save" and not tab.save()):
                return False
        self.tabs.forget(tab)
        tab.destroy()
        self.update_dirty_count()
        return True

    def close_current(self):
        tab = self.current()
        if tab:
            self.close_tab(tab)

    def quit_app(self):
        dirty = [t for t in self.editors() if t.modified]
        if dirty:
            names = ", ".join(os.path.basename(t.path) for t in dirty[:6]) + ("..." if len(dirty) > 6 else "")
            r = th.ask_unsaved(self, f"{len(dirty)} arquivo(s) com alterações não compiladas ({names}). "
                                     "O que fazer antes de sair?")
            if r == "cancel":
                return
            if r == "save":
                for t in dirty:
                    if not t.save():
                        self.tabs.select(t)
                        return
        self.destroy()

    def set_language(self, code: str):
        """Grava o idioma escolhido e oferece reiniciar (os textos são montados na abertura)."""
        if code == i18n.current():
            return
        i18n.save(code)
        name = dict(i18n.LANGS)[code]
        if messagebox.askyesno("Idioma", f"Idioma alterado para {name}.\n\nO MUA Studio precisa ser reiniciado para aplicar. Reiniciar agora?", parent=self):
            import subprocess
            subprocess.Popen([sys.executable] + sys.argv, cwd=os.path.dirname(os.path.abspath(__file__)))
            self.quit_app()
        else:
            self.status(f"Idioma alterado para {name}. Reinicie o MUA Studio para aplicar.")
        self.lang_var.set(i18n.current())

    def set_theme(self, mode: str):
        """Troca claro/escuro na hora (sem reiniciar) e grava a escolha."""
        th.save_mode(mode)
        self.theme_var.set(mode)
        if not th.switch_mode(self, mode):
            return
        for tab in self.editors():
            tab.draw_gutter()
        self.fill_outline()
        self.status(f"Tema: {dict(th.MODES)[mode]}")

    # ---- paleta de comandos ----------------------------------------------------------------------
    def palette_items(self) -> list[tuple[str, str, object]]:
        """Ações do registro (actions.py) + o que é dinâmico: abas abertas, fichas e powerstyles."""
        items = actions.palette_items(self, self.current_ctx())
        for t in self.tabs.tabs():
            text = self.tabs.tab(t, "text")
            items.append((i18n.tr(f"Ir para a aba: {text}"), i18n.tr("aba aberta"), lambda t=t: self.tabs.select(t)))
        for c in self.all_characters():
            where = i18n.tr("herói") if c.proj is self.proj else c.proj.label
            items.append((i18n.tr(f"Ficha: {c.display}  ({c.name})"), where, lambda c=c: self.open_sheet(c)))
            if c.powerstyle_path:
                items.append((f"Powerstyle: {c.display}", where, lambda c=c: self.open_file(c.powerstyle_path)))
        return items

    def open_palette(self):
        th.CommandPalette(self, self.palette_items())

    def goto_def(self):
        tab = self.current()
        if tab:
            tab.goto_definition()

    def edit_color(self):
        tab = self.current()
        if tab:
            tab.edit_color()

    def run_selfcheck(self):
        """Ajuda › Verificar instalação: roda `python -m selfcheck --rapido` na pasta do jogo (só leitura) e mostra o resultado.
        A verificação completa (com as janelas) é `Run Selfcheck.bat`."""
        import subprocess
        import threading
        top = tk.Toplevel(self)
        top.title("Verificar instalação")
        top.configure(bg=BG)
        box = tk.Text(top, width=100, height=26, bg=PANEL, fg=FG, font=th.MONO, relief="flat", wrap="none")
        box.pack(fill="both", expand=True, padx=th.px(12), pady=th.px(12))
        box.insert("1.0", "Verificando... (leva alguns segundos; a pasta do jogo só é lida)\n")
        top.bind("<Escape>", lambda e: top.destroy())
        here = os.path.dirname(os.path.abspath(__file__))

        def work():
            try:
                p = subprocess.run([sys.executable, "-m", "selfcheck", "--rapido", "--game", self.proj.root], cwd=here,
                                   capture_output=True, text=True, encoding="utf-8", errors="replace")
                text = (p.stdout or "") + (p.stderr or "")
            except Exception as e:  # noqa: BLE001
                text = f"Não foi possível rodar a verificação: {e}"
            top.after(0, lambda: (box.delete("1.0", "end"), box.insert("1.0", text)) if top.winfo_exists() else None)

        threading.Thread(target=work, daemon=True).start()

    def open_backups(self):
        os.makedirs(self.proj.backup_dir, exist_ok=True)
        os.startfile(self.proj.backup_dir)

    def open_var(self, var: str, char: pj.Character | None):
        rx = r"^\s*name\s*=\s*" + re.escape(var) + r"\s*;"
        paths = [char.talents_path] if char and char.talents_path else []
        proj = char.proj if char else self.proj
        d = os.path.join(proj.root, "data", "talents")
        for p in paths:
            if var.lower() in pj.talent_vars(proj.load(p)):
                return self.open_file(p, rx)
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                p = os.path.join(d, f)
                if f.lower().endswith((".engb", ".xmlb")):
                    try:
                        if var.lower() in pj.talent_vars(proj.load(p)):
                            return self.open_file(p, rx)
                    except Exception:
                        pass
        self.status(f"%{var} não esta definida em nenhum arquivo de talentos")

    def rename_power(self, char: pj.Character, talent: str):
        """Abre a ficha no poder com o cursor no nome: nome e descrição se editam ali mesmo."""
        w = self.open_sheet(char)
        if isinstance(w, SheetTab):
            w.after_idle(lambda: w.edit_power_name(talent))
        return w

    def open_talent(self, name: str, char: pj.Character | None):
        rx = r"^\s*name\s*=\s*" + re.escape(name) + r"\s*;"
        if char and char.talents_path:
            root = char.proj.load(char.talents_path)
            if any(t.get("name", "").lower() == name.lower() for t in root.children):
                return self.open_file(char.talents_path, rx)
        self.status(f"Talento '{name}' não esta nos talentos do personagem (pode ser um talento comum do jogo)")

    def colors_dialog(self):
        tab = self.current()
        if tab:
            ColorsDialog(self, tab)
        else:
            self.status("Cores do arquivo: abra um efeito ou um powerstyle no editor primeiro")

    # ---- barra de atividades ---------------------------------------------------------------------
    def set_area(self, key: str):
        f = self.area_frames.get(key)
        if f is None:
            return
        self.left.select(f)
        self.actbar.set_active(key)

    def _build_area_cards(self, key: str, title: str):
        """Painel de uma área: um card por ferramenta; o clique chama a mesma ação do registro."""
        f = tk.Frame(self.left, bg=PANEL)
        th.area_title(f, title)
        sf = th.ScrollFrame(f, bg=PANEL)
        sf.pack(fill="both", expand=True)
        for aid, name, desc in actions.AREA_CARDS[key]:
            a = actions.REGISTRY[aid]
            cd = th.card(sf.inner, bg=th.SURFACE, hover=th.HOVER, command=lambda a=a: a.run(self, self.current_ctx()))
            cd.pack(fill="x", padx=10, pady=(0, 8))
            head = tk.Frame(cd, bg=th.SURFACE)
            head.pack(fill="x", padx=th.px(12), pady=(th.px(10), 0))
            tk.Label(head, text=name, font=th.UI_B, bg=th.SURFACE, fg=FG, anchor="w").pack(side="left")
            if a.shortcut:
                tk.Label(head, text=a.shortcut, font=th.MONO_XS, bg=th.SURFACE, fg=DIM).pack(side="right")
            d = tk.Label(cd, text=desc, font=th.UI_S, bg=th.SURFACE, fg=DIM, anchor="w", justify="left")
            d.pack(fill="x", padx=th.px(12), pady=(th.px(3), th.px(10)))
            cd.bind("<Configure>", lambda e, d=d: d.configure(wraplength=max(th.px(120), e.width - th.px(28))), add="+")
            th.tooltip(cd._canvas, f"{a.text()}  ({desc})")
        return f

    def _build_settings_panel(self, parent):
        """Ajustes: tema, idioma, backups, reler o herostat e o insight.exe do Alchemy (usado pelo Criador)."""
        f = tk.Frame(parent, bg=PANEL)
        th.area_title(f, "Ajustes")
        sf = th.ScrollFrame(f, bg=PANEL)  # o painel é mais alto que telas pequenas: rola em vez de cortar
        sf.pack(fill="both", expand=True)
        body = tk.Frame(sf.inner, bg=PANEL)
        body.pack(fill="both", expand=True, padx=th.px(12), pady=(0, th.px(12)))

        def section(text):
            tk.Label(body, text=text, font=th.UI_SB, bg=PANEL, fg=FG, anchor="w").pack(fill="x", pady=(th.px(10), th.px(4)))

        section("Tema")
        for code, label in th.MODES:
            th.Radio(body, text=label, variable=self.theme_var, value=code, command=lambda c=code: self.set_theme(c)).pack(
                anchor="w", pady=2)
        section("Idioma")
        for code, label in i18n.LANGS:
            th.Radio(body, text=label, variable=self.lang_var, value=code, command=lambda c=code: self.set_language(c)).pack(
                anchor="w", pady=2)
        section("Projeto")
        th.ToolButton(body, "Abrir pasta de backups", "folder", self.open_backups, bg=PANEL).pack(fill="x", pady=(0, th.px(6)))
        th.ToolButton(body, "Reler o herostat", None, self.reload_project, bg=PANEL).pack(fill="x")
        section("Pastas padrão")
        tk.Label(body, text="Os seletores de arquivo abrem direto nestas pastas.", font=th.UI_XS, bg=PANEL, fg=DIM,
                 anchor="w", justify="left").pack(fill="x")
        self.folder_lbls = {}
        for kind, label in th.FOLDER_KINDS:
            tk.Label(body, text=label, font=th.UI_S, bg=PANEL, fg=FG, anchor="w").pack(fill="x", pady=(th.px(8), 0))
            lb = tk.Label(body, text="", font=th.MONO_XS, bg=PANEL, fg=DIM, anchor="w", justify="left")
            lb.pack(fill="x")
            self.folder_lbls[kind] = lb
            row = tk.Frame(body, bg=PANEL)
            row.pack(fill="x", pady=(th.px(4), 0))
            th.ToolButton(row, "Escolher...", "folder", lambda k=kind: self.pick_default_dir(k), bg=PANEL).pack(side="left")
            th.ToolButton(row, "Limpar", None, lambda k=kind: self.pick_default_dir(k, clear=True), bg=PANEL).pack(
                side="left", padx=(th.px(6), 0))
        body.bind("<Configure>", lambda e: [lb.configure(wraplength=max(th.px(120), e.width - th.px(8)))
                                            for lb in self.folder_lbls.values()], add="+")
        self._show_default_dirs()
        self._build_preview_settings(body, section)
        section("Insight (Alchemy)")
        self.insight_lbl = tk.Label(body, text="", font=th.MONO_XS, bg=PANEL, fg=DIM, anchor="w", justify="left")
        self.insight_lbl.pack(fill="x")
        body.bind("<Configure>", lambda e: self.insight_lbl.configure(wraplength=max(th.px(120), e.width - th.px(8))), add="+")
        th.ToolButton(body, "Escolher insight.exe...", None, self.pick_insight, bg=PANEL).pack(fill="x", pady=(th.px(6), 0))
        self._show_insight()
        return f

    def _build_preview_settings(self, body, section):
        """Prévia 3D do Move tester: quem desenha (CPU ou placa de vídeo) e a qualidade dos efeitos em cada modo."""
        from galeria import fx
        section("Prévia 3D (Move tester)")
        from galeria import ui as gui
        self.gpu_pref = tk.BooleanVar(value=gui.gpu_pref())
        gui.gpu_listen(lambda on: self.gpu_pref.get() != on and self.gpu_pref.set(on))  # janelas abertas -> aqui
        for val, label in ((False, "Processador (CPU): funciona em qualquer PC"),
                           (True, "Placa de vídeo (GPU): mais rápido, mais partículas")):
            th.Radio(body, text=label, variable=self.gpu_pref, value=val,
                     command=self._pick_gpu_pref).pack(anchor="w", pady=2)
        tk.Label(body, text="Se a placa de vídeo falhar, a prévia volta sozinha para a CPU. Cada modo guarda as suas "
                            "opções abaixo; vale na hora, sem reabrir.", font=th.UI_XS, bg=PANEL, fg=DIM, anchor="w",
                 justify="left").pack(fill="x", pady=(th.px(2), 0))
        saved = th.read_settings().get("preview_fx") or {}
        self.preview_fx_vars = {}

        def save(*_):
            data = {}
            for mode, vs in self.preview_fx_vars.items():
                d = {"ribbons": bool(vs["ribbons"].get())}
                for k in ("max_particles", "max_cycles"):
                    try:
                        d[k] = int(float(vs[k].get()))
                    except (ValueError, tk.TclError):
                        d[k] = fx.DEFAULTS[mode][k]
                data[mode] = d
            th.set_setting("preview_fx", data)

        for mode, title in (("cpu", "Efeitos na CPU"), ("gpu", "Efeitos na placa de vídeo")):
            cur = fx.config(mode)
            tk.Label(body, text=title, font=th.UI_S, bg=PANEL, fg=FG, anchor="w").pack(fill="x", pady=(th.px(8), 0))
            vs = {"ribbons": tk.BooleanVar(value=cur["ribbons"]),
                  "max_particles": tk.StringVar(value=str(cur["max_particles"])),
                  "max_cycles": tk.StringVar(value=str(cur["max_cycles"]))}
            self.preview_fx_vars[mode] = vs
            th.Check(body, text="Faixas contínuas (rastros, linhas, raios)", variable=vs["ribbons"],
                     command=save).pack(anchor="w", pady=2)
            for key, label, hi in (("max_particles", "Máx. partículas por peça", 5000),
                                   ("max_cycles", "Máx. repetições do efeito", 2000)):
                row = tk.Frame(body, bg=PANEL)
                row.pack(fill="x", pady=(th.px(2), 0))
                tk.Label(row, text=label, font=th.UI_XS, bg=PANEL, fg=DIM, anchor="w").pack(side="left")
                sb = ttk.Spinbox(row, from_=1, to=hi, increment=16 if key == "max_particles" else 10, width=7,
                                 textvariable=vs[key], command=save)
                sb.pack(side="right")
                sb.bind("<FocusOut>", save, add="+")
                sb.bind("<Return>", save, add="+")
            th.ToolButton(body, "Padrão deste modo", None,
                          lambda m=mode: self._reset_preview_fx(m), bg=PANEL).pack(anchor="w", pady=(th.px(4), 0))
        self._save_preview_fx = save

    def _pick_gpu_pref(self):
        """Ajustes -> todas as prévias abertas. Sem placa utilizável, explica e fica na CPU."""
        from galeria import ui as gui, gpu
        on = bool(self.gpu_pref.get())
        if on:
            gpu.retry()
            ok, why = gpu.available()
            if not ok:
                self.gpu_pref.set(False)
                gui.set_gpu_pref(False)
                return messagebox.showinfo("Placa de vídeo", "Não deu para usar a placa de vídeo neste computador, "
                                           f"então a prévia continua pela CPU.\n\nMotivo: {why}", parent=self)
        gui.set_gpu_pref(on)
        self.status("Prévia 3D: " + ("placa de vídeo (GPU)" if on else "processador (CPU)"))

    def _reset_preview_fx(self, mode):
        from galeria import fx
        vs = self.preview_fx_vars[mode]
        for k, v in fx.DEFAULTS[mode].items():
            vs[k].set(v if k == "ribbons" else str(v))
        self._save_preview_fx()

    def _show_default_dirs(self):
        for kind, lb in self.folder_lbls.items():
            lb.configure(text=th.default_dir(kind) or "(não definida: o seletor abre na última pasta usada)")

    def pick_default_dir(self, kind: str, clear: bool = False):
        label = dict(th.FOLDER_KINDS)[kind]
        if clear:
            th.set_default_dir(kind, None)
        else:
            p = filedialog.askdirectory(parent=self, title=f"Pasta padrão: {label}", initialdir=th.default_dir(kind))
            if not p:
                return
            th.set_default_dir(kind, p)
        self._show_default_dirs()
        self.status(f"Pasta padrão ({label}): {th.default_dir(kind) or 'nenhuma'}")

    _CREATOR_SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "creator", "settings.json")

    def _creator_settings(self) -> dict:
        import json
        try:
            with open(self._CREATOR_SETTINGS, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}

    def _show_insight(self):
        saved = self._creator_settings().get("insight", "")
        try:
            from creator import viewer
            found = viewer.find_insight(saved)
        except Exception:
            found = saved if saved and os.path.isfile(saved) else ""
        self.insight_lbl.configure(text=found or "Não encontrado: o Criador usa o insight.exe para mostrar a skin em 3D.")

    def pick_insight(self):
        """Mesmo dado que o Criador grava em creator/settings.json (chave 'insight'); o resto do arquivo é mantido."""
        import json
        p = filedialog.askopenfilename(parent=self, title="insight.exe do Alchemy", filetypes=[("insight.exe", "*.exe")])
        if not p:
            return
        d = self._creator_settings()
        d["insight"] = os.path.normpath(p)
        try:
            with open(self._CREATOR_SETTINGS, "w", encoding="utf-8") as fh:
                json.dump(d, fh, indent=1, ensure_ascii=False)
        except OSError as e:
            return messagebox.showerror("Insight", f"Não consegui gravar {self._CREATOR_SETTINGS}: {e}", parent=self)
        self._show_insight()
        self.status("insight.exe salvo para o Criador de personagem")

    def copy_power(self, src=None, talent=None, dst=None, move=None, extra=()):
        tab = self.current()
        if src is None and dst is None and tab and tab.char:
            src = tab.char
        return CopyPowerDialog(self, src, talent, dst, move, extra)

    def open_herostat(self):
        if not self.proj.herostat_path:
            return self.status("Esta pasta não tem data/herostat")
        for t in self.tabs.tabs():
            w = self.nametowidget(t)
            if isinstance(w, extras.HerostatTab):
                self.tabs.select(w)
                return w
        w = extras.HerostatTab(self)
        self.tabs.add(w, text="Herostat do jogo", image=th.dot(th.SYN_KEY, 14, 7), compound="left")
        self.tabs.select(w)
        return w

    def npc_power(self, char=None, talent=None):
        return extras.NpcPowerDialog(self, char or self.selected_char(), talent)

    def npc_power_to(self, npc: pj.Character):
        d = self.npc_power()
        i = next((i for i, n in enumerate(d.npcs) if n.name == npc.name), -1)
        if i >= 0:
            d.dst_cb.current(i)
            d.dst_changed()
        return d

    def open_npcstat(self, select: str | None = None):
        if not self.proj.resolve("data/npcstat"):
            return self.status("Esta pasta não tem data/npcstat")
        for t in self.tabs.tabs():
            w = self.nametowidget(t)
            if isinstance(w, extras.NpcstatTab):
                self.tabs.select(w)
                if select:
                    w.select(select)
                return w
        w = extras.NpcstatTab(self)
        if select:
            w.select(select)
        self.tabs.add(w, text="NPCStat", image=th.dot(th.ERR_SOFT, 14, 7), compound="left")
        self.tabs.select(w)
        return w

    def organize_powers(self, char=None):
        char = char or self.selected_char()
        if not char or not char.talents_path:
            return self.status("Escolha um personagem (com arquivo de talentos) para organizar os poderes")
        return extras.OrganizeDialog(self, char)

    def rename_effect(self, char, ref: str):
        base = ref.replace("\\", "/").split("/")[-1]
        new = simpledialog.askstring("Renomear efeito", f"Novo nome para effects/{ref}\n\nSó o nome fica na mesma pasta; "
                                     "também aceita char/<pasta>/<nome>. Todo powerstyle, entidade, talento e pacote que cita "
                                     "o efeito é atualizado junto.", initialvalue=base, parent=self)
        if not new or not new.strip():
            return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            plan, sp, dp = ops.rename_effect_plan(char, ref, new)
        finally:
            self.configure(cursor="")
        if plan.errors:
            return messagebox.showerror("Renomear efeito", "\n".join(plan.errors), parent=self)
        paths = [c.path for c in plan.changes] + [sp]
        bad = [t for t in self.editors() if t.modified and any(os.path.normcase(t.path) == os.path.normcase(x) for x in paths)]
        if bad:
            return messagebox.showwarning("Salve antes", "Arquivos abertos com alterações não salvas:\n\n"
                                          + "\n".join(os.path.basename(t.path) for t in bad), parent=self)
        if not extras.confirm_plan(self, "Renomear efeito", plan.describe(char.proj), "Renomear"):
            return
        try:
            written = ops.rename_effect_apply(plan, sp, dp)
        except Exception as e:
            return messagebox.showerror("Renomear efeito", f"Nada foi alterado.\n\n{e}", parent=self)
        for t in list(self.editors()):
            if os.path.normcase(t.path) == os.path.normcase(sp):  # a aba do arquivo antigo passa a ser a do novo
                self.tabs.forget(t)
                t.destroy()
                self.open_file(dp)
        extras.reload_tabs(self, written)
        self.fill_characters()
        new_ref = plan.info[0].split("->")[-1].strip().removeprefix("effects/")
        self.status(f"Efeito renomeado para {new_ref}: {len(plan.changes)} arquivo(s) atualizados (com backup)")

    def renumber_character(self, char):
        cur = char.skins[0][0][:-2] if char.skins else "?"
        new = simpledialog.askstring("Trocar número interno", f"{char.display} usa hoje o número {cur} (skins {cur}01, {cur}02...).\n\n"
                                     "Número novo (1 a 3 dígitos):", parent=self)
        if not new or not new.strip():
            return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            plan = ops.renumber_plan(char, new)
            if plan.errors and all("permitir sobrescrever" in e for e in plan.errors):
                if not messagebox.askyesno("Trocar número interno", "\n\n".join(plan.errors).replace(" (marque 'permitir sobrescrever')", "")
                                           .replace(" (marque 'permitir sobrescrever' se é isso mesmo que você quer)", "")
                                           + "\n\nContinuar mesmo assim, sobrescrevendo? (o que existir vai para os backups)",
                                           icon="warning", default="no", parent=self):
                    return
                plan = ops.renumber_plan(char, new, overwrite=True)
        finally:
            self.configure(cursor="")
        if plan.errors:
            return messagebox.showerror("Trocar número interno", "\n".join(plan.errors), parent=self)
        paths = [d for d, _, _ in plan.trees] + [o for _, _, o in plan.trees if o]
        bad = [t for t in self.editors() if t.modified and any(os.path.normcase(t.path) == os.path.normcase(x) for x in paths)]
        if bad:
            return messagebox.showwarning("Salve antes", "Arquivos abertos com alterações não salvas:\n\n"
                                          + "\n".join(os.path.basename(t.path) for t in bad), parent=self)
        if not extras.confirm_plan(self, "Trocar número interno", plan.describe(), "Trocar número"):
            return
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            written = ops.renumber_apply(plan, self.anim_tools)
        except Exception as e:
            return messagebox.showerror("Trocar número interno", str(e), parent=self)
        finally:
            self.configure(cursor="")
        for t in list(self.editors()):
            if not os.path.exists(t.path):
                self.tabs.forget(t)
                t.destroy()
        extras.reload_tabs(self, written)
        self.created.reload_characters()
        self.reload_project()
        self.status(f"{char.display} agora usa o número {new.strip()}: {len(written)} arquivo(s) gravados (originais nos backups)")

    def power_colors(self, char=None, talent=None):
        """Todas as cores dos efeitos de um poder numa tela só (power_colors.py)."""
        char = char or self.selected_char()
        if not char:
            return self.status("Escolha um personagem na lista para ver as cores dos poderes")
        import power_colors
        return power_colors.PowerColorsDialog(self, char, talent)

    def copy_resources(self, char=None, preselect=()):
        return extras.ResourceCopyDialog(self, char or self.selected_char(), None, preselect)

    def audio_editor(self, char=None):
        with th.loading(self, "Editor de áudio", "Abrindo os bancos de som..."):
            return audio_ui.AudioEditor(self, char or self.selected_char())

    def anim_mixer(self, char=None):
        return extras.AnimMixer(self, char or self.selected_char())

    def character_creator(self):
        """Módulo à parte (pasta creator/); se ele faltar ou falhar, o resto do MUA Studio segue normal."""
        try:
            with th.loading(self, "Criar personagem", "Lendo os personagens e montando as etapas..."):
                import creator
                creator.open_creator(self)
        except Exception as e:
            messagebox.showerror("Criar personagem do zero", f"Não consegui abrir o módulo creator: {e}", parent=self)

    def npc_spawner(self, npc: str | None = None, where: bool = False):
        """Módulo à parte (pasta spawner/): troca o NPC que cada spawner de mapa cria. Se faltar, o resto segue normal."""
        try:
            with th.loading(self, "Trocar NPC do mapa", "Lendo os mapas..."):
                import spawner
                spawner.open_spawner(self, npc=npc, where=where)
        except Exception as e:
            messagebox.showerror("Trocar NPC do mapa", f"Não consegui abrir o módulo spawner: {e}", parent=self)

    def lugares(self, zone: str | None = None):
        """Módulo à parte (pasta lugares/): nome e imagem de cada zona/ponto de extração. Se faltar, o resto segue normal."""
        try:
            with th.loading(self, "Lugares", "Lendo as zonas..."):
                import lugares
                lugares.open_lugares(self, zone=zone)
        except Exception as e:
            messagebox.showerror("Lugares", f"Não consegui abrir o módulo lugares: {e}", parent=self)

    def loadscreens(self, select: str | None = None):
        """Módulo à parte (pasta loadscreens/): galeria editável das telas de loading. Se faltar, o resto segue normal."""
        try:
            with th.loading(self, "Loadscreens", "Lendo as telas de loading..."):
                import loadscreens
                loadscreens.open_loadscreens(self, select=select)
        except Exception as e:
            messagebox.showerror("Loadscreens", f"Não consegui abrir o módulo loadscreens: {e}", parent=self)

    def videos(self, select: str | None = None):
        """Módulo à parte (pasta videos/): vídeos do jogo, legendas e edição no FilmCraft. Se faltar, o resto segue."""
        try:
            with th.loading(self, "Vídeos", "Lendo os vídeos do jogo..."):
                import videos
                videos.open_videos(self, select=select)
        except Exception as e:
            messagebox.showerror("Vídeos", f"Não consegui abrir o módulo videos: {e}", parent=self)

    def musicas(self):
        """Módulo à parte (pasta musicas/): músicas das fases e do simulador, SoundCraft. Se faltar, o resto segue."""
        try:
            with th.loading(self, "Músicas", "Lendo os bancos de som..."):
                import musicas
                musicas.open_musicas(self)
        except Exception as e:
            messagebox.showerror("Músicas", f"Não consegui abrir o módulo musicas: {e}", parent=self)

    def simulador(self, course: str | None = None):
        """Módulo à parte (pasta simulador/): missões do simulador. Se faltar, o resto segue normal."""
        try:
            with th.loading(self, "Simulations", "Lendo as missões..."):
                import simulador
                simulador.open_simulador(self, course=course)
        except Exception as e:
            messagebox.showerror("Simulations", f"Não consegui abrir o módulo simulador: {e}", parent=self)

    def dialogos(self, conversation: str | None = None, speaker: str | None = None):
        """Módulo à parte (pasta dialogos/): conversas em formato de roteiro. Se faltar, o resto segue normal."""
        try:
            with th.loading(self, "Diálogos", "Lendo as conversas..."):
                import dialogos
                dialogos.open_dialogos(self, conversation=conversation, speaker=speaker)
        except Exception as e:
            messagebox.showerror("Diálogos", f"Não consegui abrir o módulo dialogos: {e}", parent=self)

    def image_editor(self, path: str | None = None, **kw):
        """Módulo à parte (pasta imagem/): editor de imagem estilo Photoshop (PSD com camadas, HUDs, ícones)."""
        try:
            with th.loading(self, "Editor de Imagem"):
                import imagem
                return imagem.open_editor(self, path=path, **kw)
        except Exception as e:
            messagebox.showerror("Editor de Imagem", f"Não consegui abrir o módulo imagem: {e}", parent=self)

    def galeria(self, fn: str, *a, **kw):
        """Módulo à parte (pasta galeria/): skins/HUDs, roster visual, instalar personagem e visualizador de IGB."""
        self.configure(cursor="watch")
        self.status("Abrindo a Galeria...")
        self.update_idletasks()
        try:
            if "galeria" not in sys.modules:
                with th.loading(self, "Galeria", "Carregando o módulo (só na primeira vez)..."):
                    import galeria  # noqa: F401
            import galeria
            return getattr(galeria, fn)(self, *a, **kw)
        except Exception as e:
            messagebox.showerror("Galeria", f"Não consegui abrir o módulo galeria: {e}", parent=self)
        finally:
            self.configure(cursor="")
            if self.status_var.get() == "Abrindo a Galeria...":
                self.status("")

    def _galeria_char(self):
        """Personagem selecionado na lista (qualquer categoria) para abrir direto na Galeria."""
        return self.selected_char()

    def clone_character(self, char=None):
        return extras.CloneDialog(self, char or self.selected_char())

    def export_character(self, char=None):
        char = char or self.selected_char()
        if not char:
            return self.status("Escolha um personagem na lista para compilar")
        return extras.export_character(self, char)

    def selected_char(self) -> pj.Character | None:
        tab = self.current()
        if tab and tab.char:
            return tab.char
        sel = self.tabs.select()
        w = self.nametowidget(sel) if sel else None
        if isinstance(w, SheetTab):
            return w.char
        iid = self.ctree.focus()
        while iid:
            act = self.actions.get(iid)
            if act and act[0] == "char":
                return act[1]
            iid = self.ctree.parent(iid)
        return None

    def guard_switch(self, char: pj.Character) -> bool:
        """Antes de ir para outro personagem: arquivos de outro personagem com alterações não compiladas?"""
        dirty = [t for t in self.editors() if t.modified and t.char is not None and t.char.name.lower() != char.name.lower()]
        if not dirty:
            return True
        names = ", ".join(os.path.basename(t.path) for t in dirty[:6]) + ("..." if len(dirty) > 6 else "")
        r = th.ask_unsaved(self, f"{names} tem alterações que ainda não foram compiladas. O que fazer antes de abrir "
                                 f"{char.display}?")
        if r == "cancel":
            return False
        for t in dirty:
            if r == "save" and not t.save():
                self.tabs.select(t)
                return False
            if r == "discard":
                t.load()  # volta ao que está no disco
        self.update_dirty_count()
        return True

    def refresh_sheet(self, char):
        """Atualiza o inspetor das fichas abertas deste personagem (ex.: depois de trocar o ícone de um poder)."""
        for t in self.tabs.tabs():
            w = self.nametowidget(t)
            if isinstance(w, SheetTab) and w.char.name == char.name and w.char.proj is char.proj:
                try:
                    w._select()
                except Exception:
                    pass

    def open_sheet(self, char: pj.Character | None = None):
        char = char or self.selected_char()
        if not char:
            return self.status("Escolha um personagem na lista (ou abra um arquivo dele) para ver a ficha")
        if not self.guard_switch(char):
            return None
        for t in self.tabs.tabs():
            w = self.nametowidget(t)
            if isinstance(w, SheetTab) and w.char.name == char.name:
                w.fill()
                self.tabs.select(w)
                return w
        w = SheetTab(self, char)
        self.tabs.add(w, text=f"Ficha: {char.display}", image=th.dot(th.AMBER, 14, 7), compound="left")
        self.tabs.select(w)
        return w

    def explain(self):
        tab = self.current()
        if tab:
            tab.explain()
        else:
            self.status("Abra o powerstyle de um personagem e coloque o cursor dentro de um poder")

    def explain_talent(self, char: pj.Character, talent_name: str):
        if char.talents_path:
            t = next((x for x in char.proj.load(char.talents_path).children
                      if x.name == "talent" and x.get("name", "").lower() == talent_name.lower()), None)
            if t is not None:
                ExplainDialog(self, char, t)


# ============================================================ ficha e explicação
def level_text(talent: xmlb.Node) -> str:
    lv = next((c for c in talent.children if c.name == "level"), None)
    return (lv.get("description") or "").replace("\\n", "   |   ") if lv is not None else ""


class SheetTab(ttk.Frame):
    """Ficha do personagem (o "hub"): cabeçalho + abas Visão geral, Poderes (lista + inspetor), Skins e HUDs,
    Animações, Sons, Arquivos e Verificar. Só leitura: cada botão chama a função que já existia."""

    TABS = (("overview", "Visão geral"), ("powers", "Poderes"), ("skins", "Skins e HUDs"), ("anims", "Animações"),
            ("sounds", "Sons"), ("files", "Arquivos"), ("check", "Verificar"))

    def __init__(self, app: "App", char: pj.Character, tab: str = "powers"):
        super().__init__(app.tabs)
        self.app, self.char = app, char
        self.rows: list[list] = []        # [talento, nome, tipo, nível] na ordem da lista (= ordem de liberação)
        self.saved_order: list[str] = []
        self.sel_talent = ""
        self.head = tk.Frame(self, bg=BG)
        self.head.pack(fill="x")
        self.nb = ttk.Notebook(self, style="Sheet.TNotebook")
        self.nb.pack(fill="both", expand=True)
        self.pages: dict[str, tk.Frame] = {}
        for key, label in self.TABS:
            f = tk.Frame(self.nb, bg=BG)
            self.nb.add(f, text=label)
            self.pages[key] = f
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self._tab_shown())
        self._overview_built = False
        self._previews: dict[str, tk.Frame] = {}   # skins / anims: visualizador embutido, montado quando a aba aparece
        self._preview_failed: set[str] = set()
        self.fill()
        self.nb.select(self.pages.get(tab, self.pages["powers"]))

    @staticmethod
    def _wrap(card: tk.Frame, *labels, pad=28):
        card.bind("<Configure>", lambda e: [l.configure(wraplength=max(120, e.width - pad)) for l in labels], add="+")

    def current_tab(self) -> str:
        try:
            w = self.nametowidget(self.nb.select())
        except (tk.TclError, KeyError):
            return "powers"
        return next((k for k, f in self.pages.items() if f is w), "powers")

    def _tab_shown(self):
        cur = self.current_tab()
        if cur == "overview" and not self._overview_built:
            self._overview_built = True
            self._build_overview(self.pages["overview"])
        for key, pv in list(self._previews.items()):   # a animação não fica tocando escondida em outra aba
            if key != cur:
                try:
                    pv.view.stop()
                except tk.TclError:
                    pass
        if cur in ("skins", "anims") and cur not in self._previews and cur not in self._preview_failed:
            self._build_preview(cur)
        self.update_crumb()

    def _build_preview(self, key: str):
        """Skin 3D (e HUD) ou prévia de animação dentro da própria ficha. Se o módulo Galeria não abrir (sem Pillow/numpy),
        fica o cartão com botões que já estava na aba."""
        page, c, P = self.pages[key], self.char, self.app
        pv = None
        try:
            if "galeria" not in sys.modules:
                with th.loading(P, "Galeria", "Carregando o módulo (só na primeira vez)..."):
                    import galeria  # noqa: F401
            import galeria
            full = (lambda: P.galeria("open_skins", c)) if key == "skins" else (lambda: P.anim_mixer(c))
            pv = galeria.embed_preview(page, P, c, key, full)
            pv.load()
            for w in page.winfo_children():
                if w is not pv:
                    w.destroy()
            pv.pack(fill="both", expand=True)
            self._previews[key] = pv
        except Exception as e:  # noqa: BLE001
            if pv is not None:
                pv.destroy()
            self._preview_failed.add(key)
            P.status(f"Visualizador embutido indisponível ({e}); use os botões da aba.")

    def update_crumb(self):
        if self.app.tabs.select() != str(self):
            return
        label = dict(self.TABS)[self.current_tab()]
        parts = [label]
        if self.current_tab() == "powers" and self.sel_talent:
            row = next((r for r in self.rows if r[0] == self.sel_talent), None)
            if row:
                parts.append(row[1] or row[0])
        self.app.header.set_path(parts, self.char.display)

    # ---------------------------------------------------------------- montagem
    def fill(self):
        c = self.char
        self.troot = None
        if c.talents_path:
            try:
                self.troot = c.proj.load(c.talents_path)
            except Exception:
                pass
        self.tal = {x.get("name", "").lower(): x for x in self.troot.children if x.name == "talent"} if self.troot else {}
        self._build_header()
        # a Visão geral só é montada quando aparece: montada escondida, a grade de cartões entra em laço de redimensionamento
        self._overview_built = False
        self._clear(self.pages["overview"])
        if self.current_tab() == "overview":
            self.after_idle(self._tab_shown)
        self._build_powers(self.pages["powers"])
        P = self.app
        self._previews, self._preview_failed = {}, set()   # a ficha foi refeita: os visualizadores montam de novo
        if self.current_tab() in ("skins", "anims"):
            self.after_idle(self._tab_shown)
        self._launcher(self.pages["skins"], "Skins e HUDs",
                       "Trajes com a skin em 3D, o HUD no cartão e a tela de loading. Daqui você renomeia, troca skin ou HUD, "
                       "adiciona traje e troca os ícones dos poderes.",
                       [("Abrir Skins e HUDs", lambda: P.galeria("open_skins", c), True),
                        ("Ícones dos poderes...", lambda: P.galeria("open_icons", c), False),
                        ("Criar mannequin (pose)...", lambda: P.galeria("make_mannequin", c), False),
                        ("Visualizador de IGB (texturas e Mapa UV)...", lambda: P.galeria("view_skin", c), False),
                        ("Mapa UV da skin...", lambda: P.galeria("view_skin", c, uv=True), False)])
        self._launcher(self.pages["anims"], "Animações",
                       "Conjuntos de animação deste personagem, com prévia no corpo dele e mixagem com outro personagem.",
                       [("Abrir o Mixer neste personagem", lambda: P.anim_mixer(c), True),
                        ("Testar golpes...", lambda: P.galeria("test_move", c), False)])
        self._launcher(self.pages["sounds"], "Sons",
                       "Banco de som .zsm/.zss do personagem: ouvir, trocar, importar e exportar sons.",
                       [("Abrir o banco de som", lambda: P.audio_editor(c), True)])
        self._launcher(self.pages["check"], "Ainda não verificado",
                       "A verificação procura arquivos faltando e referências quebradas (skins, efeitos, animações, sons). "
                       "Rode antes de compilar ou distribuir.",
                       [("Verificar agora", lambda: P.galeria("check_character", c), True)])
        self._build_files(self.pages["files"])
        self.update_crumb()

    def _clear(self, w):
        for k in w.winfo_children():
            k.destroy()

    def _build_header(self):
        c, app = self.char, self.app
        h = self.head
        self._clear(h)
        row = tk.Frame(h, bg=BG)
        row.pack(fill="x", padx=th.px(24), pady=(th.px(16), th.px(10)))
        initials = "".join(w[0] for w in c.display.split() if w[:1].isalnum())[:2].upper() or c.name[:2].upper()
        th.ctk.CTkLabel(row, text=initials, width=48, height=48, corner_radius=12, font=th.cfont((th.UI_B[0], 15, "bold")),
                        fg_color=th.T(th.mix(BG, th.char_color(c.name), .35)), text_color=th.C("STRONG"),
                        bg_color=th.T(BG)).pack(side="left")
        btns = tk.Frame(row, bg=BG)  # botões antes do nome: em janela estreita o nome encolhe, os botões não
        btns.pack(side="right", anchor="n")
        info = tk.Frame(row, bg=BG)
        info.pack(side="left", fill="x", expand=True, padx=(th.px(14), 0))
        tk.Label(info, text=c.display, font=(th.H1[0], 16, "bold"), bg=BG, fg=th.STRONG, anchor="w").pack(fill="x")
        line = tk.Frame(info, bg=BG)
        line.pack(fill="x", pady=(th.px(3), 0))
        st_color, st_text, st_kind = app.char_status(c)
        tk.Label(line, text=c.name, font=th.MONO_S, bg=BG, fg=DIM).pack(side="left")
        tk.Label(line, text="  ·  ", font=th.UI_S, bg=BG, fg=th.FAINT).pack(side="left")
        tk.Label(line, image=th.status_img(st_kind), text=st_text, compound="left", font=th.UI_S, bg=BG, fg=DIM,
                 padx=th.px(2)).pack(side="left")
        tk.Label(line, text=f"  ·  {len(c.skins)} skin(s)", font=th.UI_S, bg=BG, fg=DIM).pack(side="left")
        if c.proj is not app.proj:
            th.chip(line, c.proj.label, "dim", font=th.UI_XS, padx=8, pady=1).pack(side="left", padx=th.px(8))
        gm = th.ToolButton(btns, "Gerenciar  ▾", "settings", None, bg=BG)
        gm.command = lambda: self._manage_menu(gm)
        gm.pack(side="right")
        th.ToolButton(btns, "Recarregar", None, self.fill, kind="ghost", bg=BG).pack(side="right", padx=th.px(6))

    def _manage_menu(self, btn):
        app, ctx = self.app, actions.Ctx(char=self.char)
        m = tk.Menu(self, tearoff=0)
        for aid in ("mg.clone", "mg.export", "mg.check", "mg.renumber"):
            a = actions.REGISTRY[aid]
            m.add_command(label=a.text(ctx), command=lambda a=a: a.run(app, ctx))
        d = actions.REGISTRY["char.delete_created"]
        if d.when(app, ctx):
            m.add_separator()
            m.add_command(label=d.text(ctx), command=lambda: d.run(app, ctx), foreground=th.ERR_SOFT)
        m.tk_popup(btn.winfo_rootx(), btn.winfo_rooty() + btn.winfo_height() + 2)

    def _launcher(self, page, title, desc, buttons):
        """Estado vazio da aba: o que aparece aqui + um botão que abre a janela já existente neste personagem."""
        self._clear(page)
        box = th.card(page, bg=PANEL, border=th.CTRL_BORDER)
        box.pack(anchor="nw", padx=24, pady=20)
        tk.Label(box, text=title, font=th.H3, bg=PANEL, fg=th.STRONG, anchor="w").pack(fill="x", padx=th.px(20), pady=(th.px(18), 0))
        d = tk.Label(box, text=desc, font=th.UI, bg=PANEL, fg=DIM, anchor="w", justify="left", wraplength=th.px(560))
        d.pack(fill="x", padx=th.px(20), pady=(th.px(6), th.px(12)))
        row = tk.Frame(box, bg=PANEL)
        row.pack(fill="x", padx=th.px(20), pady=(0, th.px(18)))
        for text, fn, main in buttons:
            th.ToolButton(row, text, None, fn, kind="accent" if main else "normal", bg=PANEL).pack(side="left", padx=(0, th.px(8)))

    # ---------------------------------------------------------------- Visão geral
    def _build_overview(self, page):
        c, proj, app = self.char, self.char.proj, self.app
        self._clear(page)
        sf = th.ScrollFrame(page, bg=BG)
        sf.pack(fill="both", expand=True)
        box = tk.Frame(sf.inner, bg=BG)
        box.pack(fill="both", expand=True, padx=24, pady=(8, 20))
        s = c.stats
        meta = tk.Frame(box, bg=BG)
        meta.pack(fill="x", pady=(th.px(6), 0))
        for i, (lab, val) in enumerate((("powerstyle", c.powerstyle), ("animações", c.anims), ("banco de som", c.sounddir))):
            if i:
                tk.Label(meta, text="|", font=th.MONO_S, bg=BG, fg=th.FAINT).pack(side="left", padx=8)
            tk.Label(meta, text=i18n.tr(lab) + ":", font=th.MONO_S, bg=BG, fg=DIM).pack(side="left")
            tk.Label(meta, text=val or "-", font=th.MONO_S, bg=BG, fg=FG).pack(side="left", padx=(5, 0))
        quick = tk.Frame(box, bg=BG)
        quick.pack(fill="x", pady=(th.px(12), 0))
        hs = getattr(proj, "snippets", {}).get(c.name.lower()) or proj.herostat_path
        if hs:
            th.ToolButton(quick, "Editar no herostat", None,
                          lambda: app.open_file(hs, r"^\s*name\s*=\s*" + re.escape(c.name) + r"\s*;"), bg=BG).pack(side="left")
        th.ToolButton(quick, "Trocar número interno...", None, lambda: app.renumber_character(c), bg=BG).pack(
            side="left", padx=(th.px(8), 0))
        th.ToolButton(quick, "Copiar poder deste herói...", "copy", lambda: app.copy_power(c), bg=BG).pack(
            side="left", padx=(th.px(8), 0))

        th.section_title(box, "Atributos base (herostat)")
        g = th.CardGrid(box, minw=128)
        g.pack(fill="x")
        for lab, key, color in (("Corpo (body)", "body", th.STRONG), ("Mente (mind)", "mind", th.STRONG),
                                ("Força (strength)", "strength", th.STRONG), ("Nível", "level", th.STRONG),
                                ("Time", "team", th.OK), ("Autospend", "autospend", th.SYN_KEY),
                                ("Moveset", "moveset1", FG), ("Menu", "menulocation", th.AMBER)):
            v = str(s.get(key, "") or "-")
            numeric = v.lstrip("-").replace(".", "", 1).isdigit()
            cd = th.card(g)
            tk.Label(cd, text=lab, font=th.UI_XS, bg=PANEL, fg=DIM, anchor="w").pack(fill="x", padx=11, pady=(9, 0))
            vl = tk.Label(cd, text=v, font=(th.MONO[0], 15 if numeric else 9, "bold"), bg=PANEL, fg=color,
                          anchor="w", justify="left")
            vl.pack(fill="x", padx=11, pady=(3 if numeric else 7, 10))
            self._wrap(cd, vl, pad=22)
            g.add(cd)

        th.section_title(box, f"Skins registradas ({len(c.skins)})")
        if c.skins:
            g = th.CardGrid(box, minw=190)
            g.pack(fill="x")
            for num, name in c.skins:
                cd = th.card(g)
                row = tk.Frame(cd, bg=PANEL)
                row.pack(fill="x", padx=12, pady=11)
                tk.Label(row, text=name or "(sem nome)", font=th.UI_B, bg=PANEL, fg=th.STRONG if name else DIM).pack(side="left")
                tk.Label(row, text=num, font=th.MONO_S, bg=BG, fg=th.SYN_NUM, padx=7, pady=2, highlightthickness=1,
                         highlightbackground=LINE).pack(side="right")
                g.add(cd)
        else:
            tk.Label(box, text="Nenhuma skin no herostat.", font=th.UI_S, bg=BG, fg=DIM, anchor="w").pack(fill="x")

        tal = self.tal
        hsl = [(x.get("name", ""), x.get("level", "")) for x in s.children if x.name == "talent"]
        th.section_title(box, f"Talentos iniciais no herostat ({len(hsl)})")
        if hsl:
            lst = th.card(box)
            lst.pack(fill="x")
            for i, (name, lv) in enumerate(hsl):
                if i:
                    tk.Frame(lst, bg=th.mix(PANEL, LINE, .6), height=1).pack(fill="x")
                row = tk.Frame(lst, bg=PANEL)
                row.pack(fill="x", padx=12, pady=5)
                tk.Label(row, text=name, font=th.MONO_S, bg=PANEL, fg=th.SYN_NUM, width=26, anchor="w").pack(side="left")
                tk.Label(row, text=f"nível {lv}" if lv else "", font=th.UI_XS, bg=PANEL, fg=DIM, width=9, anchor="w").pack(side="left")
                d = tal.get(name.lower())
                tk.Label(row, text=d.get("descname", "") if d is not None else "(talento comum do jogo)", font=th.UI_S,
                         bg=PANEL, fg=FG if d is not None else DIM, anchor="w").pack(side="left", fill="x", expand=True)

        others = [x for x in tal.values() if not x.get("power")]
        th.section_title(box, f"Outros talentos: passivos, roupas, etc. ({len(others)})")
        g = th.CardGrid(box, minw=280)
        g.pack(fill="x")
        for x in others:
            tn = x.get("name", "")
            cd = th.card(g, command=lambda tn=tn: app.open_talent(tn, c))
            hd = tk.Frame(cd, bg=PANEL)
            hd.pack(fill="x", padx=12, pady=(10, 0))
            tk.Label(hd, text=x.get("descname") or tn, font=th.UI_B, bg=PANEL, fg=th.STRONG).pack(side="left")
            if x.get("type"):
                th.chip(hd, x.get("type"), "purple", font=th.MONO_XS).pack(side="right")
            tk.Label(cd, text=tn, font=th.MONO_XS, bg=PANEL, fg=DIM, anchor="w").pack(fill="x", padx=12, pady=(2, 0))
            labels = []
            if x.get("description"):
                dl = tk.Label(cd, text=x.get("description"), font=th.UI_XS, bg=PANEL, fg=DIM, justify="left", anchor="w")
                dl.pack(fill="x", padx=12, pady=(6, 0))
                labels.append(dl)
            tk.Frame(cd, bg=PANEL, height=10).pack(fill="x")
            self._wrap(cd, *labels, pad=24)
            g.add(cd)
        tk.Frame(box, bg=BG, height=20).pack(fill="x")

    # ---------------------------------------------------------------- Poderes + inspetor
    def _build_powers(self, page):
        c, app = self.char, self.app
        self._clear(page)
        right = tk.Frame(page, bg=PANEL, width=th.px(330))
        right.pack(side="right", fill="y")
        right.pack_propagate(False)
        tk.Frame(page, bg=LINE, width=1).pack(side="right", fill="y")
        self.insp = th.ScrollFrame(right, bg=PANEL)
        self.insp.pack(fill="both", expand=True)
        left = tk.Frame(page, bg=BG)
        left.pack(side="left", fill="both", expand=True, padx=th.px(20), pady=th.px(12))
        top = tk.Frame(left, bg=BG)
        top.pack(fill="x", pady=(0, th.px(10)))
        th.ToolButton(top, "+ Receber poder", None, lambda: app.copy_power(None, None, c), bg=BG).pack(side="right")
        th.ToolButton(top, "Níveis e tiers...", None, lambda: app.organize_powers(c), bg=BG).pack(side="right", padx=th.px(8))
        hint = tk.Label(top, text="A ordem da lista é a ordem de liberação.", font=th.UI_S, bg=BG, fg=DIM, anchor="w")
        hint.pack(side="left", fill="x", expand=True)
        th.tooltip(hint, "Use ↑ ↓ no inspetor ou Alt+↑ / Alt+↓ na lista; depois 'Aplicar ordem...'.")
        fr = tk.Frame(left, bg=BG)
        fr.pack(fill="both", expand=True)
        tv = ttk.Treeview(fr, columns=("pos", "name", "type", "tm"), show="", selectmode="browse", style="Powers.Treeview")
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        tv.column("pos", width=th.px(44), stretch=False, anchor="center")
        tv.column("name", width=th.px(200), stretch=True)
        tv.column("type", width=th.px(90), stretch=False)
        tv.column("tm", width=th.px(220), stretch=True)
        tv.tag_configure("moved", foreground=th.WARN_SOFT)
        th.enable_hover(tv)
        th.tree_tooltips(tv)
        self.ptv = tv
        tv.bind("<<TreeviewSelect>>", lambda e: self._select(), add="+")
        tv.bind("<Double-1>", lambda e: (self._power_action("pw.open_ps"), "break")[1])
        tv.bind("<Return>", lambda e: (self._power_action("pw.explain"), "break")[1])
        tv.bind("<Delete>", lambda e: (self._power_action("pw.remove"), "break")[1])
        tv.bind("<F2>", lambda e: (self.edit_power_name(self.sel_talent), "break")[1])
        tv.bind("<Alt-Up>", lambda e: (self.move(-1), "break")[1])
        tv.bind("<Alt-Down>", lambda e: (self.move(1), "break")[1])
        self.moves = {tn.lower(): mv for tn, dn, mv in c.powers()}
        try:
            self.rows = [[n, d, k, lv] for n, d, k, lv in ops.power_talents(c)]
        except Exception:
            self.rows = []
        self.saved_order = [r[0] for r in self.rows]
        if not self.rows:
            tk.Label(left, text="Este personagem não tem poderes no arquivo de talentos.", font=th.UI, bg=BG, fg=DIM).pack(anchor="w")
        self._fill_list(select=self.sel_talent or (self.rows[0][0] if self.rows else ""))

    KIND_LABEL = {"power": "Poder", "boost": "Boost", "xtreme": "Xtreme"}

    def _fill_list(self, select: str = ""):
        tv = self.ptv
        tv.delete(*tv.get_children())
        for i, (tn, dn, kind, lv) in enumerate(self.rows):
            moved = i < len(self.saved_order) and self.saved_order[i] != tn
            tv.insert("", "end", iid=tn, values=(i + 1, dn or tn, i18n.tr(self.KIND_LABEL.get(kind, kind)),
                                                 f"{tn} → {self.moves.get(tn.lower(), '-')}"),
                      tags=("moved",) if moved else ())
        if select and tv.exists(select):
            tv.selection_set(select)
            tv.focus(select)
            tv.see(select)
        else:
            self._inspect(None)

    def _select(self):
        sel = self.ptv.selection()
        tn = sel[0] if sel else ""
        self.sel_talent = tn
        row = next((r for r in self.rows if r[0] == tn), None)
        if row:
            self.app.set_ctx(actions.Ctx(char=self.char, talent=tn, power=row[1] or tn, move=self.moves.get(tn.lower(), "")))
        self._inspect(row)
        self.update_crumb()

    def _power_action(self, aid: str):
        if not self.sel_talent:
            return
        row = next((r for r in self.rows if r[0] == self.sel_talent), None)
        if row:
            ctx = actions.Ctx(char=self.char, talent=row[0], power=row[1] or row[0], move=self.moves.get(row[0].lower(), ""))
            actions.REGISTRY[aid].run(self.app, ctx)

    def order_changed(self) -> bool:
        return [r[0] for r in self.rows] != self.saved_order

    def move(self, d: int):
        i = next((k for k, r in enumerate(self.rows) if r[0] == self.sel_talent), None)
        if i is None or not 0 <= i + d < len(self.rows):
            return
        self.rows[i], self.rows[i + d] = self.rows[i + d], self.rows[i]
        self._fill_list(select=self.sel_talent)
        self.ptv.focus_set()

    def apply_order(self):
        """Grava a nova ordem pelo mesmo fluxo de 'Organizar níveis e tiers' (prévia, opções e confirmação)."""
        dlg = self.app.organize_powers(self.char)
        if not isinstance(dlg, tk.Toplevel):
            return
        pos = {r[0]: i for i, r in enumerate(self.rows)}
        dlg.rows.sort(key=lambda r: pos.get(r[0], len(pos)))
        dlg.fill(0)
        dlg.preview()
        dlg.bind("<Destroy>", lambda e: e.widget is dlg and self.after(150, self.fill), add="+")

    def _inspect(self, row):
        inner = self.insp.inner
        self._clear(inner)
        box = tk.Frame(inner, bg=PANEL)
        box.pack(fill="both", expand=True, padx=th.px(18), pady=th.px(16))
        tk.Label(box, text="INSPETOR", font=th.UI_SB, bg=PANEL, fg=DIM, anchor="w").pack(fill="x")
        if row is None:
            tk.Label(box, text="Selecione um poder na lista para ver os detalhes e as ações dele.", font=th.UI_S,
                     bg=PANEL, fg=DIM, anchor="w", justify="left", wraplength=th.px(280)).pack(fill="x", pady=(th.px(8), 0))
            return
        tn, dn, kind, lv = row
        mv = self.moves.get(tn.lower(), "-")
        x = self.tal.get(tn.lower())
        self._build_text_editor(box, tn, x)
        tk.Label(box, text=f"{tn} → {mv}  ·  {i18n.tr(self.KIND_LABEL.get(kind, kind))}", font=th.MONO_XS, bg=PANEL, fg=DIM,
                 anchor="w").pack(fill="x", pady=(th.px(6), th.px(8)))
        lt = level_text(x) if x is not None else ""
        if lt:
            tk.Label(box, text=lt, font=th.UI_XS, bg=PANEL, fg=DIM, anchor="w", justify="left",
                     wraplength=th.px(290)).pack(fill="x", pady=(th.px(6), 0))
        # efeitos que o poder usa (visão do poder inteiro; clique abre o arquivo)
        try:
            import power_fx
            refs = next((p for p in power_fx.char_powers(self.char) if p.talent.lower() == tn.lower()), None)
        except Exception:
            refs = None
        if refs is not None and refs.effects:
            tk.Label(box, text=f"Efeitos deste poder ({len(refs.effects)})", font=th.UI_SB, bg=PANEL, fg=DIM,
                     anchor="w").pack(fill="x", pady=(th.px(12), th.px(2)))
            for fx in list(refs.effects)[:10]:
                p = self.char.proj.effect_path(fx)
                lb = tk.Label(box, text=("" if p else "✕ ") + fx, font=th.MONO_XS, bg=PANEL, fg=th.SYN_PATH if p else th.ERR_SOFT,
                              anchor="w", cursor="hand2" if p else "")
                lb.pack(fill="x")
                if p:
                    lb.bind("<Button-1>", lambda e, p=p: self.app.open_file(p))
                th.tooltip(lb, ("usado em: " if p else "não existe na pasta effects · usado em: ") + ", ".join(refs.effects[fx]))
            if len(refs.effects) > 10:
                tk.Label(box, text=f"+ {len(refs.effects) - 10} outro(s): veja em Cores do poder", font=th.UI_XS, bg=PANEL,
                         fg=DIM, anchor="w").pack(fill="x")
        # liberação (ordem)
        i = next(k for k, r in enumerate(self.rows) if r[0] == tn)
        lib = th.card(box, bg=BG, border=LINE)
        lib.pack(fill="x", pady=(th.px(12), 0))
        lr = tk.Frame(lib, bg=BG)
        lr.pack(fill="x", padx=th.px(10), pady=th.px(8))
        tk.Label(lr, text=f"Liberação: {i + 1}º de {len(self.rows)}", font=th.UI_S, bg=BG, fg=FG).pack(side="left")
        dn_b = th.Button(lr, text="↓", command=lambda: self.move(1))
        dn_b.pack(side="right")
        up_b = th.Button(lr, text="↑", command=lambda: self.move(-1))
        up_b.pack(side="right", padx=th.px(6))
        th.tooltip(up_b, "Mover para cima (Alt+↑)")
        th.tooltip(dn_b, "Mover para baixo (Alt+↓)")
        if i == 0:
            up_b.state(["disabled"])
        if i == len(self.rows) - 1:
            dn_b.state(["disabled"])
        if self.order_changed():
            tk.Label(box, text="Ordem alterada, ainda não gravada.", font=th.UI_XS, bg=PANEL, fg=th.WARN_SOFT, anchor="w").pack(
                fill="x", pady=(th.px(6), 0))
            th.ToolButton(box, "Aplicar ordem...", None, self.apply_order, kind="accent", bg=PANEL).pack(fill="x", pady=(th.px(4), 0))
        # ajuste fino
        tk.Frame(box, bg=LINE, height=1).pack(fill="x", pady=(th.px(14), th.px(10)))
        tk.Label(box, text="Ajuste fino (% do original)", font=th.UI_SB, bg=PANEL, fg=DIM, anchor="w").pack(fill="x")
        tk.Label(box, text="Por enquanto disponível só no Criador de personagem.", font=th.UI_XS, bg=PANEL, fg=DIM,
                 anchor="w", justify="left", wraplength=th.px(290)).pack(fill="x", pady=(th.px(2), 0))
        # ações
        tk.Frame(box, bg=LINE, height=1).pack(fill="x", pady=(th.px(12), th.px(10)))
        try:
            cur_icon = ops.power_icon(self.char, tn)
        except Exception:
            cur_icon = None
        for aid, label in (("pw.icon", f"Trocar ícone...   (hoje: {cur_icon if cur_icon is not None else '-'})"),
                           ("pw.test", "Testar golpe"), ("pw.colors", "Cores do poder..."),
                           ("pw.copy", "Copiar para outro personagem..."),
                           ("pw.to_npc", "Converter para NPC..."), ("pw.open_ps", "Abrir no powerstyle"),
                           ("pw.explain", "Explicar  (F1)")):
            th.ToolButton(box, label, None, lambda aid=aid: self._power_action(aid), bg=PANEL).pack(fill="x", pady=(0, th.px(6)))
        tk.Frame(box, bg=LINE, height=1).pack(fill="x", pady=(th.px(8), th.px(10)))
        th.ToolButton(box, "Remover poder (talento + moves)...", None, lambda: self._power_action("pw.remove"),
                      kind="danger", bg=PANEL).pack(fill="x")

    def _build_text_editor(self, box, tn: str, x):
        """Nome exibido, tipo curto e descrição do poder, editáveis direto no inspetor (Ctrl+S ou 'Salvar')."""
        cur = {"descname": "", "description": "", "descshort": ""}
        if x is not None:
            bs = chr(92)
            cur = {"descname": x.get("descname", "") or "", "descshort": x.get("descshort", "") or "",
                   "description": (x.get("description", "") or "").replace(bs + "n", chr(10))}
        if x is None:
            tk.Label(box, text=tn, font=(th.H3[0], 14, "bold"), bg=PANEL, fg=th.STRONG, anchor="w").pack(fill="x", pady=(th.px(4), 0))
            return
        tk.Label(box, text="Nome do poder", font=th.UI_XS, bg=PANEL, fg=DIM, anchor="w").pack(fill="x", pady=(th.px(6), 0))
        name_var = tk.StringVar(value=cur["descname"])
        ent = ttk.Entry(box, textvariable=name_var, font=(th.H3[0], 12, "bold"))
        ent.pack(fill="x", pady=(th.px(2), 0))
        self.name_entry = ent
        tk.Label(box, text="Descrição", font=th.UI_XS, bg=PANEL, fg=DIM, anchor="w").pack(fill="x", pady=(th.px(8), 0))
        txt = tk.Text(box, height=5, wrap="word", undo=True, font=th.UI_S, bg=BG, fg=FG, insertbackground=FG,
                      relief="flat", borderwidth=0, highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT,
                      padx=6, pady=4)
        txt.insert("1.0", cur["description"])
        txt.edit_modified(False)
        txt.pack(fill="x", pady=(th.px(2), 0))
        th.tooltip(txt, "Enter quebra a linha (vira \\n no jogo). $MOVE, $PT_CHARGE etc. são trocados pelo jogo.")
        row = tk.Frame(box, bg=PANEL)
        row.pack(fill="x", pady=(th.px(6), 0))
        tk.Label(row, text="Tipo", font=th.UI_XS, bg=PANEL, fg=DIM).pack(side="left")
        short_var = tk.StringVar(value=cur["descshort"])
        se = ttk.Combobox(row, textvariable=short_var, width=10,
                          values=("Melee", "Ranged", "Area", "Boost", "Charge", "Xtreme", "Passive", "Projectile"))
        se.pack(side="left", padx=(th.px(6), 0))
        th.tooltip(se, "descshort: o tipo que aparece embaixo do nome no menu de poderes")
        state = tk.Label(box, text="", font=th.UI_XS, bg=PANEL, fg=th.WARN_SOFT, anchor="w")

        def values():
            return name_var.get(), txt.get("1.0", "end-1c"), short_var.get()

        def changed():
            n, d, s = values()
            return (n.strip(), d.strip(), s.strip()) != (cur["descname"].strip(), cur["description"].strip(), cur["descshort"].strip())

        def refresh(*_):
            dirty = changed()
            state.configure(text="Alterado, ainda não gravado (Ctrl+S)." if dirty else "")
            save_b.state(["!disabled"] if dirty else ["disabled"])
            undo_b.state(["!disabled"] if dirty else ["disabled"])

        def revert():
            name_var.set(cur["descname"])
            short_var.set(cur["descshort"])
            txt.delete("1.0", "end")
            txt.insert("1.0", cur["description"])
            refresh()

        def save(_e=None):
            if changed():
                n, d, s = values()
                self.save_power_text(tn, n, d, s)
            return "break"

        undo_b = th.Button(row, text="Desfazer", command=revert)
        undo_b.pack(side="right")
        save_b = th.Button(row, text="Salvar", command=save)
        save_b.pack(side="right", padx=(0, th.px(6)))
        state.pack(fill="x", pady=(th.px(4), 0))
        name_var.trace_add("write", refresh)
        short_var.trace_add("write", refresh)
        txt.bind("<<Modified>>", lambda e: (txt.edit_modified(False), refresh()))
        for w in (ent, txt, se):
            w.bind("<Control-s>", save)
            w.bind("<Control-S>", save)
        ent.bind("<Return>", save)
        ent.bind("<Escape>", lambda e: (revert(), "break")[1])
        refresh()

    def edit_power_name(self, talent: str = ""):
        """Abre a aba Poderes no poder e põe o cursor no nome (F2 / 'Renomear poder')."""
        self.nb.select(self.pages["powers"])
        if talent and self.ptv.exists(talent):
            self.ptv.selection_set(talent)
            self.ptv.see(talent)
            self._select()
        ent = getattr(self, "name_entry", None)
        if ent is not None and ent.winfo_exists():
            ent.focus_set()
            ent.select_range(0, "end")
            ent.icursor("end")

    def save_power_text(self, tn: str, name: str, desc: str, short: str):
        app, c = self.app, self.char
        plan = ops.set_power_text_plan(c, tn, name, desc, short)
        if plan.errors:
            return messagebox.showerror("Nome e descrição do poder", "\n".join(plan.errors), parent=app)
        if not plan.changes:
            return app.status("Nada mudou")
        bad = [t for t in app.editors() if t.modified and os.path.normcase(t.path) == os.path.normcase(c.talents_path)]
        if bad:
            return messagebox.showwarning("Salve antes", "O arquivo de talentos está aberto com alterações não salvas:\n\n"
                                          + "\n".join(os.path.basename(t.path) for t in bad), parent=app)
        try:
            written = transfer.apply_plan(c.proj, plan)
        except Exception as e:  # noqa: BLE001
            return messagebox.showerror("Nome e descrição do poder", f"Nada foi alterado.\n\n{e}", parent=app)
        try:
            extras.reload_tabs(app, written)
        except Exception:
            pass
        try:
            self.troot = c.proj.load(c.talents_path)
            self.tal = {x.get("name", "").lower(): x for x in self.troot.children if x.name == "talent"}
        except Exception:
            pass
        for r in self.rows:
            if r[0] == tn:
                r[1] = name.strip()
        self._fill_list(select=tn)  # mantém a ordem ainda não gravada
        app.status(f"{c.display}: poder {tn} agora se chama '{name.strip()}' (talentos gravados, com backup)")

    # ---------------------------------------------------------------- Arquivos
    def _build_files(self, page):
        c, app, proj = self.char, self.app, self.char.proj
        self._clear(page)
        sf = th.ScrollFrame(page, bg=BG)
        sf.pack(fill="both", expand=True)
        box = tk.Frame(sf.inner, bg=BG)
        box.pack(fill="both", expand=True, padx=24, pady=(12, 20))
        tk.Label(box, text="Herostat, talentos, powerstyle, entidades e pacotes. Cada um abre numa aba do editor.",
                 font=th.UI_S, bg=BG, fg=DIM, anchor="w").pack(fill="x", pady=(0, th.px(10)))
        hs = getattr(proj, "snippets", {}).get(c.name.lower()) or proj.herostat_path
        items = []
        if hs:
            items.append(("Herostat", hs, r"^\s*name\s*=\s*" + re.escape(c.name) + r"\s*;"))
        items.append(("Talentos", c.talents_path, None))
        items.append(("Powerstyle", c.powerstyle_path, None))
        items += [("Entidades", p, None) for p in c.entity_paths]
        items += [("Pacote", p, None) for p in c.packages]
        lst = th.card(box)
        lst.pack(fill="x")
        for i, (label, p, rx) in enumerate(items):
            if i:
                tk.Frame(lst, bg=th.mix(PANEL, LINE, .6), height=1).pack(fill="x")
            row = tk.Frame(lst, bg=PANEL)
            row.pack(fill="x", padx=12, pady=4)
            tk.Label(row, text=label, font=th.UI_S, bg=PANEL, fg=FG, width=12, anchor="w").pack(side="left")
            tk.Label(row, text=proj.rel(p) if p else "não encontrado", font=th.MONO_XS, bg=PANEL,
                     fg=DIM if p else th.ERR_SOFT, anchor="w").pack(side="left", fill="x", expand=True)
            if p:
                th.ToolButton(row, "Abrir", None, lambda p=p, rx=rx: app.open_file(p, rx), kind="ghost", bg=PANEL,
                              pady=1).pack(side="right")
        q = tk.Frame(box, bg=BG)
        q.pack(fill="x", pady=(th.px(12), 0))
        th.ToolButton(q, "Efeitos e models...", "package", lambda: app.copy_resources(c), bg=BG).pack(side="left")
        th.ToolButton(q, "Mostrar a pasta do personagem", "folder",
                      lambda: os.startfile(os.path.dirname(c.powerstyle_path or c.talents_path or proj.root)), bg=BG).pack(
            side="left", padx=(th.px(8), 0))


class ExplainDialog(tk.Toplevel):
    def __init__(self, app: "App", char: pj.Character, talent: xmlb.Node, move_name: str = ""):
        super().__init__(app)
        self.title("Explicar poder")
        self.configure(bg=PANEL)
        extras.fit(self, 620, 400)
        self.minsize(480, 300)
        self.transient(app)
        f = tk.Frame(self, bg=PANEL)
        f.pack(fill="both", expand=True, padx=22, pady=(18, 12))
        tags = [t for t in (talent.get("descshort", ""), "Talento ativo" if talent.get("power") else "Talento") if t]
        th.chip(f, "  •  ".join(tags).upper(), "purple", font=th.MONO_XS, padx=8, pady=2).pack(anchor="w")
        tk.Label(f, text=talent.get("descname") or talent.get("name", ""), font=(th.H1[0], 18, "bold"), bg=PANEL,
                 fg=th.STRONG, anchor="w").pack(fill="x", pady=(6, 4))
        desc = tk.Label(f, text=talent.get("description", "(sem descrição)"), font=th.UI, bg=PANEL, fg=FG,
                        justify="left", anchor="w")
        desc.pack(fill="x")
        wrap = [desc]
        lt = level_text(talent)
        if lt:
            lb = tk.Frame(f, bg=BG, highlightthickness=1, highlightbackground=LINE)
            lb.pack(fill="x", pady=(12, 0))
            ll = tk.Label(lb, text=lt, font=th.MONO_S, bg=BG, fg=DIM, justify="left", anchor="w")
            ll.pack(fill="x", padx=10, pady=8)
            wrap.append(ll)
        f.bind("<Configure>", lambda e: [w.configure(wraplength=max(200, e.width - 24)) for w in wrap])
        try:
            fx = ops.power_effects(char, talent.get("name", ""))
        except Exception:
            fx = []
        th.hline(f, pady=(14, 6))
        tk.Label(f, text=f"Efeitos deste poder ({len(fx)})" if fx else "Este poder não usa efeitos", font=th.UI_SB, bg=PANEL,
                 fg=th.SYN_PATH if fx else DIM, anchor="w").pack(fill="x")
        if fx:
            fl = tk.Frame(f, bg=PANEL)
            fl.pack(fill="x", pady=(2, 0))
            for i, ref in enumerate(fx):
                p = char.proj.effect_path(ref)
                lb = tk.Label(fl, text=ref, font=th.MONO_XS, bg=PANEL, fg=ACCENT if p else th.ERR_SOFT,
                              cursor="hand2" if p else "", anchor="w")
                lb.grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 18))
                if p:
                    lb.bind("<Button-1>", lambda e, p=p: (app.open_file(p), self.destroy()))
            extras.fit(self, 680, 470 + 18 * ((len(fx) + 1) // 2))
        th.hline(f, pady=(10, 6))
        meta = tk.Frame(f, bg=PANEL)
        meta.pack(fill="x")
        tk.Label(meta, text=f"{char.display}   |   talento {talent.get('name', '')}" + (f"   |   move {move_name}" if move_name else ""),
                 font=th.MONO_XS, bg=PANEL, fg=DIM).pack(side="left")
        tk.Label(meta, text=f"power = {talent.get('power', '-')}", font=(th.MONO_XS[0], 9, "bold"), bg=PANEL,
                 fg=th.SYN_NUM).pack(side="right")
        bar = tk.Frame(self, bg=th.mix(PANEL, BG, .5))
        bar.pack(fill="x", side="bottom")
        th.hline(bar, side="top")
        row = tk.Frame(bar, bg=bar["bg"])
        row.pack(fill="x", padx=16, pady=10)
        link = tk.Label(row, text="Abrir ficha do personagem", font=th.UI_S, bg=bar["bg"], fg=ACCENT, cursor="hand2")
        link.pack(side="left")
        link.bind("<Button-1>", lambda e: (app.open_sheet(char), self.destroy()))
        th.ToolButton(row, "Fechar", None, self.destroy, kind="accent", bg=bar["bg"]).pack(side="right")
        th.ToolButton(row, "Ir para o talento", None, lambda: (app.open_talent(talent.get("name", ""), char), self.destroy()),
                      bg=bar["bg"]).pack(side="right", padx=8)
        self.bind("<Escape>", lambda e: self.destroy())
        self.focus_set()


# ================================================================ dialogo de cores
class ColorsDialog(tk.Toplevel):
    def __init__(self, app: App, tab: EditorTab):
        super().__init__(app)
        self.app, self.tab = app, tab
        self.title(f"Cores de {os.path.basename(tab.path)}")
        self.configure(bg=PANEL)
        extras.fit(self, 680, 520)
        self.transient(app)
        th.dialog_header(self, f"Cores de {os.path.basename(tab.path)}", "palette", th.PINK)
        ttk.Label(self, text="Cores usadas neste arquivo. As alterações vao para o editor; salve com Ctrl+S.",
                  style="Dim.TLabel", wraplength=490).pack(anchor="w", padx=10, pady=(10, 4))
        self.canvas = tk.Canvas(self, bg=PANEL, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=10, pady=6)
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-e.delta // 120, "units"))
        b = ttk.Frame(self, padding=10)
        b.pack(fill="x")
        th.Button(b, text="Trocar a cor selecionada...", command=self.change).pack(side="left")
        th.Button(b, text="Recolorir tudo para um tom...", command=self.recolor).pack(side="left", padx=8)
        th.Button(b, text="Fechar", command=self.destroy).pack(side="right")
        self.selected: int | None = None
        self.rows: list[int] = []
        self.fill()

    def fill(self):
        c = self.canvas
        c.delete("all")
        vals = self.tab.color_values()
        self.rows = sorted(vals, key=lambda v: -len(vals[v]))
        if self.selected not in vals:
            self.selected = self.rows[0] if self.rows else None
        for i, v in enumerate(self.rows):
            y = 8 + i * 38
            r, g, b, a = pj.color_to_rgb(v)
            sel = v == self.selected
            c.create_rectangle(4, y - 4, max(c.winfo_width(), 600) - 6, y + 28, fill=SEL if sel else PANEL,
                               outline=ACCENT if sel else LINE)
            c.create_rectangle(12, y + 1, 52, y + 23, fill=pj.color_hex(v), outline="#000000")
            c.create_text(64, y + 6, anchor="w", fill=th.STRONG if sel else FG, font=th.MONO + ("bold",), text=str(v))
            c.create_text(64 + 11 * 8, y + 6, anchor="w", fill=DIM, font=th.MONO_S,
                          text=f"RGB {r}, {g}, {b}  |  alfa {a}")
            c.create_text(64, y + 19, anchor="w", fill=th.INFO_FG if sel else DIM, font=th.UI_XS,
                          text=f"usada {len(vals[v])}x (primeira na linha {vals[v][0]})")
        if not self.rows:
            c.create_text(14, 20, anchor="w", fill=DIM, font=UI, text="Este arquivo não tem propriedades de cor.")
        c.configure(scrollregion=(0, 0, 500, 16 + len(self.rows) * 38))

    def _click(self, e):
        i = int((self.canvas.canvasy(e.y) - 4) // 38)
        if 0 <= i < len(self.rows):
            self.selected = self.rows[i]
            self.fill()

    def change(self):
        if self.selected is None:
            return
        r, g, b, a = pj.color_to_rgb(self.selected)
        res = colorchooser.askcolor(color=(r, g, b), parent=self, title="Nova cor")
        if res and res[0]:
            nr, ng, nb = (int(round(x)) for x in res[0])
            new = pj.rgb_to_color(nr, ng, nb, a)
            n = self.tab.replace_colors({self.selected: new})
            self.selected = new
            self.app.status(f"{n} linha(s) de cor alteradas")
            self.fill()

    def recolor(self):
        res = colorchooser.askcolor(parent=self, title="Tom de destino (cinzas, branco e preto são mantidos)")
        if not (res and res[0]):
            return
        th, ts, _ = colorsys.rgb_to_hsv(*(x / 255 for x in res[0]))
        mapping = {}
        for v in self.rows:
            r, g, b, a = pj.color_to_rgb(v)
            h, s, val = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
            if s < 0.12 or val < 0.05:
                continue
            nr, ng, nb = colorsys.hsv_to_rgb(th, min(1.0, s * (ts / max(s, 0.01)) ** 0.5), val)
            mapping[v] = pj.rgb_to_color(round(nr * 255), round(ng * 255), round(nb * 255), a)
        n = self.tab.replace_colors(mapping)
        self.app.status(f"{n} linha(s) de cor recoloridas")
        self.selected = None
        self.fill()


# ============================================================ dialogo copiar poder
class CopyPowerDialog(tk.Toplevel):
    def __init__(self, app: App, src=None, talent=None, dst=None, move=None, extra=()):
        super().__init__(app)
        self.app, self.proj = app, app.proj
        self._init_move = move
        self._extra = (move or "").lower(), tuple(extra)
        self._done = ""
        self._was_move = False
        self.title("Copiar ou substituir poder / FightMove")
        self.configure(bg=PANEL)
        th.dialog_header(self, "Copiar ou substituir poder / FightMove", "swap", ACCENT)
        extras.fit(self, 1160, 900)
        self.transient(app)
        self.info: transfer.PowerInfo | None = None
        self.plan: transfer.Plan | None = None
        self.checked: dict[str, bool] = {}
        self.chars = app.all_characters()
        for c in (src, dst):   # personagem de fora da lista (ex.: o jogo base do catálogo de poderes)
            if c is not None and not isinstance(c, str) and extras.char_index(self.chars, c) < 0:
                self.chars.append(c)
        self.names = [f"{c.display}   ({c.name})" + ("" if c.proj is app.proj else f"      [{c.proj.label}]") for c in self.chars]

        top = ttk.Frame(self, padding=12)
        top.pack(fill="x")
        top.columnconfigure(1, weight=1)
        top.columnconfigure(3, weight=1)
        ttk.Label(top, text="De:").grid(row=0, column=0, sticky="w")
        self.src_cb = extras.SearchCombo(top, values=self.names)
        self.src_cb.grid(row=0, column=1, sticky="ew", padx=8)
        ttk.Label(top, text="Para:").grid(row=0, column=2, sticky="w")
        self.dst_cb = extras.SearchCombo(top, values=self.names)
        self.dst_cb.grid(row=0, column=3, sticky="ew", padx=8)
        ttk.Label(top, text="Poder:").grid(row=1, column=0, sticky="w", pady=8)
        pf = ttk.Frame(top)
        pf.grid(row=1, column=1, sticky="ew", padx=8)
        self.pow_cb = extras.SearchCombo(pf)
        self.pow_cb.pack(side="left", fill="x", expand=True)
        th.Button(pf, text="Vários de uma vez...", command=self.copy_many).pack(side="left", padx=(6, 0))
        self.src_desc = ttk.Label(top, style="Dim.TLabel", wraplength=470, justify="left")
        self.src_desc.grid(row=1, column=2, columnspan=2, sticky="w", padx=8)
        self.mode_var = tk.StringVar(value="add")
        self.tal_var, self.main_var = tk.StringVar(), tk.StringVar()
        mf = ttk.Frame(top)
        mf.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(2, 6))
        th.Radio(mf, text="Adicionar como poder novo:  talento", value="add", variable=self.mode_var,
                        command=self._mode_changed).grid(row=0, column=0, sticky="w")
        self.tal_entry = ttk.Entry(mf, textvariable=self.tal_var, width=22)
        self.tal_entry.grid(row=0, column=1, padx=6)
        ttk.Label(mf, text="move").grid(row=0, column=2)
        self.main_entry = ttk.Entry(mf, textvariable=self.main_var, width=12)
        self.main_entry.grid(row=0, column=3, padx=6, sticky="w")
        th.Radio(mf, text="Substituir este poder do destino:", value="replace", variable=self.mode_var,
                        command=self._mode_changed).grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.rep_cb = extras.SearchCombo(mf, width=52)
        self.rep_cb.configure(state="disabled")
        self.rep_cb.grid(row=1, column=1, columnspan=3, padx=6, pady=(6, 0), sticky="w")
        self.rep_cb.bind("<<ComboboxSelected>>", lambda e: (self._show_rep_desc(), self.preview()))
        self.rep_desc = ttk.Label(mf, style="Dim.TLabel", wraplength=420, justify="left")
        self.rep_desc.grid(row=1, column=4, sticky="w", padx=8, pady=(6, 0))
        self.dst_powers: list[tuple[str, str, str]] = []

        of = ttk.Frame(top)
        of.grid(row=3, column=0, columnspan=4, sticky="w")
        self.indep_var = tk.BooleanVar(value=True)
        self.anim_var = tk.BooleanVar(value=app.anim_tools.available)
        self.fx_var = tk.BooleanVar(value=True)
        th.Check(of, text="Copiar efeitos e entidades para a pasta do destino (cópia independente, pode recolorir)",
                        variable=self.indep_var, command=self.preview).pack(anchor="w")
        ac = th.Check(of, text="Importar as animações para o set do destino" +
                             ("" if app.anim_tools.available else "   (ferramenta de animação não encontrada em tools/)"),
                             variable=self.anim_var, command=self.preview)
        ac.pack(anchor="w")
        if not app.anim_tools.available:
            ac.state(["disabled"])
        self.snd_var = tk.BooleanVar(value=True)
        th.Check(of, text="Copiar os sons do poder para o banco de som do destino",
                        variable=self.snd_var, command=self.preview).pack(anchor="w")
        th.Check(of, text="Adicionar os efeitos aos pacotes do destino (quando o pacote lista efeitos)",
                        variable=self.fx_var, command=self.preview).pack(anchor="w")
        self.xt_var = tk.BooleanVar(value=False)
        th.Check(of, text="Importar como Xtreme do destino (substitui o Xtreme que ele já tem; use com 'Novo poder')",
                 variable=self.xt_var, command=self.preview).pack(anchor="w")

        mid = ttk.Panedwindow(self, orient="horizontal")
        mid.pack(fill="both", expand=True, padx=12)
        lf = ttk.Frame(mid)
        ttk.Label(lf, text="FightMoves do poder (clique para marcar/desmarcar)", style="Dim.TLabel").pack(anchor="w")
        self.mv = ttk.Treeview(lf, show="tree", selectmode="none", height=12)
        self.mv.pack(fill="both", expand=True, pady=4)
        self.mv.bind("<Button-1>", self._toggle)
        mid.add(lf, weight=1)
        rf = ttk.Frame(mid)
        ttk.Label(rf, text="Prévia (nada é gravado antes de clicar em Aplicar)", style="Dim.TLabel").pack(anchor="w")
        self.out = i18n.mark_output(tk.Text(rf, bg=BG, fg=FG, font=("Consolas", 10), wrap="word", borderwidth=0, highlightthickness=0, padx=8, pady=6))
        self.out.pack(fill="both", expand=True, pady=4)
        self.out.tag_configure("warn", foreground=th.WARN)
        self.out.tag_configure("err", foreground=th.ERR_SOFT)
        self.out.tag_configure("head", foreground=th.SYN_KEY)
        mid.add(rf, weight=3)

        bot = ttk.Frame(self, padding=12)
        bot.pack(fill="x", side="bottom", before=mid)  # reservado primeiro: os botões nunca ficam fora da janela
        th.Button(bot, text="Atualizar prévia", command=self.preview).pack(side="left")
        th.Button(bot, text="Fechar", command=self.destroy).pack(side="right")
        self.apply_btn = th.Button(bot, text="Aplicar e compilar", style="Accent.TButton", command=self.apply)
        self.after_idle(lambda: self.apply_btn.explain_with(self.out))
        self.apply_btn.pack(side="right", padx=8)

        self.src_cb.bind("<<ComboboxSelected>>", lambda e: self._src_changed())
        self.dst_cb.bind("<<ComboboxSelected>>", lambda e: self._dst_changed())
        self.pow_cb.bind("<<ComboboxSelected>>", lambda e: self._power_changed())
        for v in (self.tal_var, self.main_var):
            v.trace_add("write", lambda *a: self._schedule())
        self._job = None
        self._loading = False
        if src:
            self.src_cb.current(extras.char_index(self.chars, src))
            self._src_changed(talent)
        if dst:
            self.dst_cb.current(extras.char_index(self.chars, dst))
            self._dst_changed()
        self.preview()

    def _char(self, cb) -> pj.Character | None:
        i = cb.current()
        return self.chars[i] if i >= 0 else None

    # ---- vários poderes / FightMoves de uma vez ------------------------------------------
    def copy_many(self):
        src, dst = self._char(self.src_cb), self._char(self.dst_cb)
        if not src or not dst:
            return self._show("Escolha primeiro o personagem de origem (De) e o de destino (Para).")
        if src is dst:
            return self._show("Origem e destino são o mesmo personagem.", error=True)
        labels = list(self.pow_cb.all_values)
        if not labels:
            return
        picked = extras.pick_many(self, f"Escolha os poderes e FightMoves de {src.display}", labels,
                                  "Clique marca e desmarca (não precisa segurar Ctrl). Os poderes entram como poderes novos, "
                                  "cada um com o próximo nome livre; os FightMoves soltos entram juntos, num pacote só.")
        if not picked:
            return
        powers = [self.powers[i] for i in picked if self.powers[i][0]]
        moves = [self.powers[i][2] for i in picked if not self.powers[i][0]]
        replace_moves = self.mode_var.get() == "replace"
        msg = (f"Copiar para {dst.display}:\n\n" + "".join(f"  poder  {dn or tn}\n" for tn, dn, _ in powers)
               + "".join(f"  move   {m}\n" for m in moves)
               + "\nCada poder entra como poder novo (o mesmo que a prévia mostraria um por um)."
               + ("\nOs FightMoves substituem os de mesmo nome no destino." if moves and replace_moves else "")
               + "\n\nOs originais vão para os backups. Continuar?")
        if not messagebox.askyesno("Vários de uma vez", msg, parent=self):
            return
        opts = dict(independent=self.indep_var.get(), copy_sounds=self.snd_var.get(),
                    anim_tools=self.app.anim_tools if self.anim_var.get() else None)
        lines, total = [], 0
        self.configure(cursor="watch")
        self.update_idletasks()
        try:
            jobs = ([("moves", moves)] if moves else []) + [("power", p) for p in powers]
            for kind, what in jobs:
                d = next((c for c in self.app.all_characters() if c.name == dst.name and c.proj is dst.proj), dst)
                try:
                    if kind == "moves":
                        info = transfer.PowerInfo(src.proj, src, move_name=what[0], extra_moves=what[1:])
                        plan = transfer.build_plan(d.proj, info, d, "", "", None, self.fx_var.get(), replace_moves=replace_moves, **opts)
                        label = "FightMoves " + ", ".join(what)
                    else:
                        tn, dn, _mv = what
                        info = transfer.PowerInfo(src.proj, src, tn)
                        nt, nm = transfer.suggest_names(d.proj, d)
                        plan = transfer.build_plan(d.proj, info, d, nt, nm, None, self.fx_var.get(), **opts)
                        label = f"{dn or tn} -> {nt} / {nm}"
                    if plan.errors:
                        lines.append(f"! {label}: " + "; ".join(plan.errors))
                        continue
                    bad = [t for t in self.app.editors() if t.modified and
                           any(os.path.normcase(t.path) == os.path.normcase(c.path) for c in plan.changes)]
                    if bad:
                        lines.append(f"! {label}: salve antes " + ", ".join(os.path.basename(t.path) for t in bad))
                        break
                    written = transfer.apply_plan(plan.proj, plan)
                    total += len(written)
                    for t in self.app.editors():
                        if any(os.path.normcase(t.path) == os.path.normcase(x) for x in written):
                            t.load()
                    lines.append(f"FEITO  {label}   ({len(written)} arquivo(s))")
                    lines += [f"  * {w}" for w in plan.warnings]
                except Exception as e:
                    lines.append(f"! {what if kind == 'moves' else what[0]}: {e}")
        finally:
            self.configure(cursor="")
        dst.proj._vars = None
        self.app.fill_characters()
        self._dst_changed()
        self._show(f"VÁRIOS DE UMA VEZ -> {dst.display}   ({total} arquivo(s) gravados, originais nos backups)\n\n" + "\n".join(lines))
        self.app.status(f"{len([l for l in lines if l.startswith('FEITO')])} cópia(s) feitas para {dst.display}")

    def _src_changed(self, talent=None):
        c = self._char(self.src_cb)
        self.powers = c.powers() if c else []
        labels = [f"{dn or tn}   [{tn} / {mv}]" for tn, dn, mv in self.powers]
        if c and c.powerstyle_path:  # depois dos poderes, todos os FightMoves (ataques, agarrões...) para copiar soltos
            seen = set()
            try:
                for m in c.proj.load(c.powerstyle_path).children:
                    nm = m.get("name") or ""
                    if m.name == "FightMove" and nm and nm.lower() not in seen:
                        seen.add(nm.lower())
                        self.powers.append((None, m.get("animenum", ""), nm))
                        labels.append(f"FightMove solto:  {nm}   [{m.get('animenum', '-')}]")
            except Exception:
                pass
        self.pow_cb.configure(values=labels)
        mv0, self._init_move = self._init_move, None
        idx = next((i for i, p in enumerate(self.powers) if (talent and p[0] and p[0].lower() == talent.lower())
                    or (mv0 and p[0] is None and p[2].lower() == mv0.lower())), 0)
        if self.powers:
            self.pow_cb.current(idx)
        else:
            self.pow_cb.set("")
        self._power_changed()

    def _power_changed(self):
        self.info = None
        c = self._char(self.src_cb)
        i = self.pow_cb.current()
        if c and i >= 0:
            try:
                tn, _, mv = self.powers[i]
                extra = self._extra[1] if not tn and mv.lower() == self._extra[0] else ()
                self.info = transfer.PowerInfo(c.proj, c, tn) if tn else transfer.PowerInfo(c.proj, c, move_name=mv, extra_moves=extra)
            except Exception as e:
                self._show(f"Erro ao analisar o poder: {e}", error=True)
        self.checked = {n.lower(): own for n, own in self.info.move_names()} if self.info else {}
        self._fill_moves()
        is_move = self._is_move()
        if is_move and not self._was_move:
            self.mode_var.set("replace")  # ataque comum: o normal é trocar o de mesmo nome
        self._was_move = is_move
        self._show_src_desc()
        self._mode_changed()

    def _is_move(self) -> bool:
        return self.info is not None and self.info.talent is None

    @staticmethod
    def _describe(t) -> str:
        if t is None:
            return ""
        return f"{t.get('descname') or t.get('name', '')}  [{t.get('descshort', '-')}]\n{t.get('description', '(sem descrição)')}"

    def _show_src_desc(self):
        if self.info is None:
            self.src_desc.configure(text="")
        elif self.info.talent is None:
            self.src_desc.configure(text="FightMove solto (não pertence a nenhum talento): ataque, agarrão, movimento...")
        else:
            self.src_desc.configure(text=self._describe(self.info.talent))

    def _show_rep_desc(self):
        d, i = self._char(self.dst_cb), self.rep_cb.current()
        text = ""
        if d and self.mode_var.get() == "replace" and not self._is_move() and 0 <= i < len(self.dst_powers) and d.talents_path:
            try:
                t = next((x for x in d.proj.load(d.talents_path).children
                          if x.name == "talent" and x.get("name") == self.dst_powers[i][0]), None)
                text = "Sai: " + self._describe(t)
            except Exception:
                pass
        self.rep_desc.configure(text=text)

    def _dst_changed(self):
        d = self._char(self.dst_cb)
        if d:
            self._loading = True
            t, m = transfer.suggest_names(d.proj, d)
            self.tal_var.set(t)
            self.main_var.set(m)
            self._loading = False
            self.dst_powers = d.powers()
            self.rep_cb.configure(values=[f"{dn or tn}   [{tn} / {mv}]" for tn, dn, mv in self.dst_powers])
            self.rep_cb.set("")
            if self.dst_powers:
                self.rep_cb.current(0)
        self._mode_changed()

    def _mode_changed(self):
        rep = self.mode_var.get() == "replace"
        mv = self._is_move()
        if mv:
            self.rep_cb.configure(state="normal")
            self.rep_cb.set("(os FightMoves de mesmo nome que o destino já tem)")
        elif self.rep_cb.current() < 0:
            self.rep_cb.set("")
            if self.dst_powers:
                self.rep_cb.current(0)
        self.rep_cb.configure(state="readonly" if rep and not mv else "disabled")
        for e in (self.tal_entry, self.main_entry):
            e.state(["disabled"] if rep or mv else ["!disabled"])
        self._show_rep_desc()
        self.preview()

    def _replace_name(self) -> str | None:
        if self.mode_var.get() != "replace" or self._is_move():
            return None
        i = self.rep_cb.current()
        return self.dst_powers[i][0] if 0 <= i < len(self.dst_powers) else ""

    def _fill_moves(self):
        self.mv.delete(*self.mv.get_children())
        if not self.info:
            return
        for n, own in self.info.move_names():
            mark = "\u2611" if self.checked.get(n.lower()) else "\u2610"
            self.mv.insert("", "end", iid=n.lower(), text=f"{mark}  {n}" + ("" if own else "   (comum, o destino usa o dele)"))

    def _toggle(self, e):
        iid = self.mv.identify_row(e.y)
        if iid:
            self.checked[iid] = not self.checked.get(iid)
            self._fill_moves()
            self.preview()

    def _schedule(self):
        if self._loading:
            return
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(350, self.preview)

    def _show(self, text: str, error: bool = False):
        o = self.out
        o.configure(state="normal")
        o.delete("1.0", "end")
        for line in text.split("\n"):
            tag = "err" if error or line.lstrip().startswith("!") or line.startswith("NÃO") else \
                "warn" if line.lstrip().startswith("*") or line.startswith("PONTOS") else \
                "head" if line.isupper() or line.endswith(":") else ""
            o.insert("end", line + "\n", tag)
        o.configure(state="disabled")

    def preview(self):
        self._job = None
        self.plan = None
        self.apply_btn.state(["disabled"])
        src, dst = self._char(self.src_cb), self._char(self.dst_cb)
        if not src or not dst or not self.info:
            return self._show("Escolha o personagem de origem, o poder e o personagem de destino.")
        if src is dst:
            return self._show("Origem e destino são o mesmo personagem.", error=True)
        rep = self._replace_name()
        if rep == "":
            return self._show("Escolha qual poder do destino será substituído.")
        try:
            include = {k for k, v in self.checked.items() if v}
            if self.anim_var.get():
                self._show("Lendo os sets de animação (alguns segundos na primeira vez)...")
                self.configure(cursor="watch")
                self.update_idletasks()
            self.plan = transfer.build_plan(dst.proj, self.info, dst, self.tal_var.get(), self.main_var.get(),
                                            include, self.fx_var.get(), replace=rep, independent=self.indep_var.get(),
                                            anim_tools=self.app.anim_tools if self.anim_var.get() else None,
                                            replace_moves=self._is_move() and self.mode_var.get() == "replace",
                                            copy_sounds=self.snd_var.get())
            if getattr(self, "xt_var", None) is not None and self.xt_var.get():
                if rep or self._is_move():
                    self.plan.errors.append("para importar como Xtreme, escolha 'Novo poder' (o Xtreme antigo do destino "
                                            "sai sozinho) e um poder com talento, não um FightMove solto")
                else:
                    transfer.make_xtreme(self.plan, dst, self.tal_var.get(), self.main_var.get())
        except Exception as e:
            return self._show(f"Erro ao montar o plano: {e}", error=True)
        finally:
            self.configure(cursor="")
        done, self._done = self._done, ""
        self._show((done + "\n\nPRÓXIMA CÓPIA (com a seleção atual):\n\n" if done else "") + self.plan.describe(dst.proj))
        if not self.plan.errors:
            self.apply_btn.state(["!disabled"])

    def apply(self):
        if not self.plan or self.plan.errors:
            return
        open_dirty = [t for t in self.app.editors() if t.modified and
                      any(os.path.normcase(t.path) == os.path.normcase(c.path) for c in self.plan.changes)]
        if open_dirty:
            messagebox.showwarning("Salve antes", "Estes arquivos estão abertos com alterações não salvas:\n\n"
                                   + "\n".join(os.path.basename(t.path) for t in open_dirty)
                                   + "\n\nSalve ou feche e tente de novo.", parent=self)
            return
        n_anim = len(self.plan.anim.items) if self.plan.anim is not None else 0
        if not messagebox.askyesno("Aplicar", f"Gravar e compilar {len(self.plan.changes)} arquivo(s)"
                                   + (f", copiar {len(self.plan.copies)} efeito(s)" if self.plan.copies else "")
                                   + (f", alterar {len(self.plan.sound_banks)} banco(s) de som" if self.plan.sound_banks else "")
                                   + (f" e remontar o set de animações com {n_anim} animação(ões)" if n_anim else "")
                                   + "?\nOs originais ficam na pasta de backups.", parent=self):
            return
        try:
            self.configure(cursor="watch")
            self.update_idletasks()
            written = transfer.apply_plan(self.plan.proj, self.plan)
        except Exception as e:
            messagebox.showerror("Nada foi alterado" if isinstance(e, anims.AnimError) else "Erro",
                                 str(e) + ("\n\nO set de animações não passou na conferência, então nenhum arquivo foi gravado."
                                           if isinstance(e, anims.AnimError) else ""), parent=self)
            return
        finally:
            self.configure(cursor="")
        for t in self.app.editors():
            if any(os.path.normcase(t.path) == os.path.normcase(p) for p in written):
                t.load()
        self.plan.proj._vars = None
        dst = self._char(self.dst_cb)
        new_main = self.main_var.get()
        rep = self._replace_name()
        if rep:
            new_main = next((mv for tn, _, mv in self.dst_powers if tn == rep), new_main)
        if self._is_move():
            new_main = self.info.main
        self.app.status(f"Poder {'substituído' if rep else 'copiado'}: {len(written)} arquivo(s) gravados")
        self.app.fill_characters()
        # a janela continua aberta para a próxima transferência
        self._done = (f"FEITO: {self.info.talent_name or self.info.main} -> {dst.display} como {new_main}   "
                      f"({len(written)} arquivo(s) gravados, originais nos backups)")
        self._dst_changed()
        self.lift()


def main():
    import crashlog_ui
    import primeiro_uso as pu
    crashlog_ui.install("MUA Studio")
    root_dir = pu.resolve_game_root(sys.argv, pu.read_settings(), os.path.dirname(os.path.abspath(__file__)))
    if not root_dir:
        root_dir = pu.run_wizard()  # primeiro uso: escolhe a pasta do jogo, confere dependências, idioma e tema
        if not root_dir:
            return
    App(root_dir).mainloop()


if __name__ == "__main__":
    main()
