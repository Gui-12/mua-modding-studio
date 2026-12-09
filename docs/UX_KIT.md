# Kit de UX (`theme.py`)

Todo o visual mora em `theme.py` (cores/fontes/ícones/widgets). Só stdlib + CustomTkinter embutido. `theme.setup(root)`
roda uma vez; `theme.switch_mode()` troca claro/escuro sem reiniciar. **Não coloque `#rrggbb` na UI**: use tokens
(`C()`, `T()`, constantes como `PANEL`, `BG`, `ACCENT`, `ERR`...) e `th.px(n)` para tamanhos (escala de DPI).

## Componentes de painel de detalhe (usados nos módulos)

| Componente | Uso |
|---|---|
| `th.ActionBar(parent)` | Barra de ações: `.primary(texto, cmd, needs_selection=True, tip=)` (1 botão em destaque), `.secondary(...)`, `.more([(texto, cmd) \| (texto, cmd, perigosa) \| (texto, [subitens]) \| None])` (menu "Mais"; perigosas no fim em vermelho), `.set_enabled(bool)`. Regra de UX: **1 primária + até 2 secundárias + "Mais"**. |
| `th.DetailPane(parent, icon, title, text, ...)` | Painel de detalhe com **estado vazio** (mensagem quando nada está selecionado). Monte o conteúdo em `.body`; `.show()`/`.set_empty(...)`. |
| `th.toast(widget, texto, kind="ok", undo=None, ms=5000)` | Aviso não-bloqueante no pé da janela; `undo=fn` mostra "Desfazer". Prefira a `messagebox` para sucesso. |
| `th.busy(widget, texto)` | Véu de carregamento com barra (use em listas lentas); `.say(txt)`, `.close()`. |
| `th.fit_columns(tree)` | Largura mínima das colunas para o cabeçalho caber (sem "Quem ch"). |
| `th.Flow(parent)` | Linha de botões que quebra de linha quando não cabe. Usa `place`: adicione com `fl.add(widget)` (não `pack`). |
| `th.chip(parent, texto, kind)` | Etiqueta colorida: `err/warn/ok/info/dim/purple/amber`. Sempre com **texto** (não só cor). |
| `th.card`, `th.CardGrid` | Cartões e grade responsiva de cartões. |
| `th.Toolbar` | Barra de botões que manda o que não cabe para "Mais". |
| `th.SearchEntry` | Campo com lupa e placeholder (não grava o placeholder na variável). |
| `th.tooltip`, `th.tree_tooltips` | Dica ao passar o mouse; texto inteiro de células cortadas. |
| `th.dialog_header`, `th.section_title`, `th.panel_header` | Cabeçalhos padronizados. |
| `th.ask_unsaved(parent, corpo, ...)` | "Salvar / Descartar / Cancelar" → `"save"/"discard"/"cancel"`. |
| `th.ScrollFrame` | Área rolável vertical com roda do mouse. |
| `th.Button/Check/Radio` | Versões CustomTkinter com a API do ttk (`style="Accent.TButton"`, `.state([...])`). |
| `extras.fit(win, w, h, key=, esc=)` | Abre janela no tamanho pedido (limitado à tela) e, com `key`, lembra tamanho/posição (`settings.json › windows`) e Esc fecha. |

## Convenções de UX adotadas

- Estado vazio explica **por que** está vazio e **o que fazer** (DetailPane).
- Ações perigosas ficam no fim de "Mais", em vermelho, com confirmação e mencionando o backup.
- Cabeçalhos de tabela inteiros (`fit_columns`); linhas de lista com `rowheight` 25.
- Feedback de operação longa: `busy`; de sucesso: `toast`.
- Atalhos: Ctrl+Shift+P (paleta), Ctrl+F (localizar), Ctrl+S (salvar). Registro em `actions.py`.
- Texto de interface sempre em português no código (o i18n traduz) — veja [I18N.md](I18N.md).
- Auditoria e relatório do redesenho: `AUDITORIA_UX_VISUAL.md`, `REDESIGN_RELATORIO.md`.
