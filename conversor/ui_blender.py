"""Janela "Integração com o Blender": explica (com fluxograma) para que servem o Blender e o addon mua_igb, mostra o que
já foi achado neste PC, deixa escolher onde estão e testa os dois de verdade."""
from __future__ import annotations

import os
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox

import extras
import theme as th

from . import dependencias as dep
from .modelo import ErroConversao

SITE = "https://www.blender.org/download/"
VISTO, NUNCA = "blender_guia_visto", "blender_guia_nunca"      # settings.json do Studio
_win: "JanelaBlender | None" = None


def situacao() -> tuple[str | None, str | None]:
    """(blender.exe, pasta do addon); None no que não foi achado."""
    return dep.achar_blender(), dep.achar_addon()


def deve_mostrar(ajustes: dict, blender, addon) -> bool:
    """Ao abrir o Studio: sempre na primeira vez; depois só enquanto faltar algo e a pessoa não pedir para parar."""
    if ajustes.get(NUNCA):
        return False
    return not ajustes.get(VISTO) or not (blender and addon)


def ao_abrir(host):
    """Chamada pelo Studio depois que a janela principal aparece."""
    if deve_mostrar(th.read_settings(), *situacao()):
        abrir(host)
        th.set_setting(VISTO, True)


def abrir(host):
    global _win
    if _win is not None and _win.winfo_exists():
        _win.lift()
        _win.atualizar()
    else:
        _win = JanelaBlender(host)
    return _win


class Fluxo(tk.Canvas):
    """Fluxograma: verde = pronto neste PC, laranja = falta. Redesenha na largura que tiver."""

    def __init__(self, master):
        super().__init__(master, bg=th.BG, highlightthickness=0, height=th.px(236))
        self.tem = (False, False)
        self.bind("<Configure>", lambda e: self.desenhar())

    def mostrar(self, blender: bool, addon: bool):
        self.tem = (blender, addon)
        self.desenhar()

    def _caixa(self, x, y, w, h, titulo, texto, cor=None, marca=""):
        b = cor or th.LINE
        self.create_rectangle(x, y, x + w, y + h, fill=th.mix(th.PANEL, cor, .12) if cor else th.PANEL, outline=b, width=2 if cor else 1)
        t = self.create_text(x + th.px(10), y + th.px(9), text=marca + titulo, anchor="nw", font=th.UI_B, fill=th.STRONG,
                             width=w - th.px(18))
        self.create_text(x + th.px(10), self.bbox(t)[3] + th.px(3), text=texto, anchor="nw", font=th.UI_S, fill=th.FG,
                         width=w - th.px(18))

    def _seta(self, *p, tracejada=False):
        self.create_line(*p, fill=th.DIM, width=2, arrow="last", joinstyle="round", dash=(5, 4) if tracejada else None)

    def desenhar(self):
        self.delete("all")
        W, H = self.winfo_width(), self.winfo_height()
        if W < 50:
            return
        bl, ad = self.tem
        g = max(th.px(22), int(W * .028))                       # espaço das setas
        w = (W - 4 * g - 4) // 5
        hc = th.px(100)
        x = [2 + i * (w + g) for i in range(5)]
        y1, y2 = 2, H - hc - 2
        ym = (H - hc) // 2
        ok, falta = th.OK, th.WARN
        self._caixa(x[0], y1, w, hc, "FBX, GLB, OBJ", "Modelos e animações de outros jogos.")
        self._caixa(x[0], y2, w, hc, "PSK, XPS", "Modelos que o Studio lê sozinho.")
        self._caixa(x[1], y1, w, hc, "Blender", "Abre o arquivo escondido, sem janela. Também reduz malha pesada.",
                    ok if bl else falta, "✔ " if bl else "! ")
        self._caixa(x[2], ym, w, hc, "Conversor", "Liga os ossos, ajusta pose, pesos e texturas.", th.ACCENT)
        self._caixa(x[3], ym, w, hc, "Addon mua_igb", "Grava o arquivo .igb, o formato do jogo.",
                    ok if ad else falta, "✔ " if ad else "! ")
        self._caixa(x[4], ym, w, hc, "Pronto", "Skin ou animação .igb para usar no jogo.")
        c1, c2, cm = y1 + hc // 2, y2 + hc // 2, ym + hc // 2
        self._seta(x[0] + w, c1, x[1], c1)
        meio = x[2] - g // 2
        self._seta(x[1] + w, c1, meio, c1, meio, cm - th.px(12), x[2], cm - th.px(12))
        self._seta(x[0] + w, c2, meio, c2, meio, cm + th.px(12), x[2], cm + th.px(12))
        xm = x[1] + w // 2
        self._seta(xm, c2, xm, y1 + hc, tracejada=True)
        self.create_text(xm + th.px(8), (y1 + hc + c2) // 2, text="só se a malha for pesada", anchor="w", font=th.UI_XS,
                         fill=th.DIM, width=max(40, meio - xm - th.px(14)))
        self._seta(x[2] + w, cm, x[3], cm)
        self._seta(x[3] + w, cm, x[4], cm)


class JanelaBlender(tk.Toplevel):
    def __init__(self, host):
        super().__init__(host if isinstance(host, tk.Misc) else tk._get_default_root())
        self.title("Integração com o Blender")
        self.configure(bg=th.BG)
        extras.fit(self, 1080, 800)
        self.bind("<Escape>", lambda e: self.destroy())
        th.dialog_header(self, "Integração com o Blender", "sync", th.OK)
        pe = tk.Frame(self, bg=th.BG)
        pe.pack(side="bottom", fill="x", padx=18, pady=12)
        self.nunca = tk.BooleanVar(self, value=bool(th.read_settings().get(NUNCA)))
        th.Check(pe, text="Não mostrar de novo ao abrir o Studio", variable=self.nunca,
                 command=lambda: th.set_setting(NUNCA, self.nunca.get())).pack(side="left")
        th.Button(pe, text="Fechar", command=self.destroy, style="Accent.TButton").pack(side="right")
        sf = th.ScrollFrame(self, bg=th.BG)
        sf.pack(fill="both", expand=True)
        c = tk.Frame(sf.inner, bg=th.BG)
        c.pack(fill="both", expand=True, padx=18, pady=(10, 0))
        self.textos = []

        def par(texto, cor=th.FG, pai=c, **kw):
            la = tk.Label(pai, text=texto, bg=th.BG, fg=cor, font=th.UI, anchor="w", justify="left")
            la.pack(fill="x", **kw)
            self.textos.append(la)
            return la
        c.bind("<Configure>", lambda e: [t.configure(wraplength=max(200, e.width - 8)) for t in self.textos], add="+")
        par("Só o Conversor precisa do Blender. O addon mua_igb já vem com o Studio. Editar personagens, poderes, animações do jogo, HUDs, mapas e "
            "todo o resto do Studio funcionam sem o Blender.")
        th.section_title(c, "Como funciona", pady=(12, 6))
        self.fluxo = Fluxo(c)
        self.fluxo.pack(fill="x")
        par("Você não precisa abrir o Blender: o Studio chama o programa sozinho e fecha quando termina.", th.DIM, pady=(6, 0))
        th.section_title(c, "Neste computador", pady=(14, 6))
        g = tk.Frame(c, bg=th.BG)
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        self.lb = {}
        for n, (k, nome, cmds) in enumerate((
                ("blender", "Blender", (("Escolher blender.exe...", self.escolher_blender), ("Baixar Blender", lambda: webbrowser.open(SITE)))),
                ("addon", "Addon mua_igb", (("Escolher pasta do addon...", self.escolher_addon),)))):
            tk.Label(g, text=nome, bg=th.BG, fg=th.STRONG, font=th.UI_B, anchor="w").grid(row=n, column=0, sticky="w", pady=5)
            self.lb[k] = tk.Label(g, bg=th.BG, font=th.UI_S, anchor="w", justify="left", width=10)
            self.lb[k].grid(row=n, column=1, sticky="ew", padx=12)
            th.tooltip(self.lb[k], "Onde está neste computador")
            b = tk.Frame(g, bg=th.BG)
            b.grid(row=n, column=2, sticky="e", pady=3)
            for t, f in cmds:
                th.Button(b, text=t, command=f).pack(side="left", padx=(6, 0))
        lin = tk.Frame(c, bg=th.BG)
        lin.pack(fill="x", pady=(6, 0))
        self.b_teste = th.Button(lin, text="Testar a integração", command=self.testar)
        self.b_teste.pack(side="left")
        th.Button(lin, text="Procurar de novo", command=self.procurar).pack(side="left", padx=6)
        self.res = par("", th.DIM, pady=(4, 0))
        th.section_title(c, "Como instalar", pady=(12, 6))
        par("1.  Instale o Blender 4.5 ou mais novo (o Conversor foi testado no 5.3).")
        par("2.  Volte aqui e clique em Procurar de novo. Se algo não for achado, use os botões Escolher.")
        par("O addon já vem na pasta mua_igb do Studio. Não precisa instalar nada dentro do Blender.", th.DIM, pady=(6, 0))
        par("O addon mua_igb foi feito pelo UltraMegaMagnus.", th.DIM, pady=(6, 0))
        par("Esta janela fica em Ajuda > Integração com o Blender e também em Ajustes.", th.DIM, pady=(6, 10))
        self.atualizar()

    def atualizar(self):
        b, a = situacao()
        self.fluxo.mostrar(bool(b), bool(a))
        for k, v, falta in (("blender", b, "Não encontrado. Sem ele, só dá para converter PSK e XPS leves."),
                            ("addon", a, "Não encontrado. Sem ele, o Conversor não funciona.")):
            self.lb[k].configure(text=os.path.normpath(v) if v else falta, fg=th.OK if v else th.WARN)
        self.b_teste.configure(state="normal" if b or a else "disabled")

    def procurar(self):
        self.atualizar()
        b, a = situacao()
        self.res.configure(text="Tudo encontrado." if b and a else "Ainda falta algo. Se já instalou, use os botões Escolher.",
                           fg=th.OK if b and a else th.WARN)

    def escolher_blender(self):
        f = filedialog.askopenfilename(parent=self, title="Onde está o blender.exe", filetypes=[("Blender", "blender*.exe")])
        if not f:
            return
        exe = dep.exe_do_blender(f)
        if not exe:
            return messagebox.showerror("Blender", "Este arquivo não é o blender.exe.", parent=self)
        dep.gravar_ajustes(blender=exe)
        self.res.configure(text="")
        self.atualizar()

    def escolher_addon(self):
        d = filedialog.askdirectory(parent=self, title="Pasta do addon mua_igb")
        if not d:
            return
        p = dep.pasta_do_addon(d)
        if not p:
            return messagebox.showerror("Blender", "Esta pasta não é a do addon mua_igb (falta o export_core.py).", parent=self)
        dep.gravar_ajustes(addon=p)
        self.res.configure(text="")
        self.atualizar()

    def testar(self):
        self.b_teste.configure(state="disabled")
        self.res.configure(text="Testando... (alguns segundos)", fg=th.DIM)
        saida = []

        def faz():
            saida.append(dep.testar())
        t = threading.Thread(target=faz, daemon=True)
        t.start()

        def espera():
            if not self.winfo_exists():
                return
            if t.is_alive():
                return self.after(150, espera)
            bl, ad = saida[0] if saida else ("O teste parou no meio.", "O teste parou no meio.")
            certo = not isinstance(bl, ErroConversao) and not isinstance(ad, ErroConversao) and bool(saida)
            self.res.configure(text=f"Blender: {bl}\nAddon: {ad}", fg=th.OK if certo else th.WARN)
            self.b_teste.configure(state="normal")
        self.after(150, espera)
