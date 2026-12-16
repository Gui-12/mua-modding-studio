# Robustez e polimento — Plano de implementação

> **Para quem executa:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development ou superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas `- [ ]`.

**Objetivo:** deixar o MUA Studio utilizável por outras pessoas: erros legíveis, verificação automática dos formatos, primeiro uso guiado, selo de maturidade e módulos prioritários polidos.

**Arquitetura:** módulos novos na raiz de `tools/MUAStudio` (`crashlog.py`, `crashlog_ui.py`, `primeiro_uso.py`, `toolpaths.py`, `maturidade.py` + `maturidade.json`) e um pacote `selfcheck/` baseado em `unittest`. Fase 2 aplica uma "definição de pronto" a um módulo por tarefa, protegida pelo `selfcheck`.

**Stack:** Python 3.10+ (máquina: 3.13) só com biblioteca padrão; tkinter + CustomTkinter embutido (`vendor/pylibs`); Pillow/numpy opcionais.

**Spec:** `docs/superpowers/specs/2026-12-16-robustez-e-polimento-design.md`

## Restrições globais

Todos os comandos rodam em `D:\Games\Marvel Ultimate Alliance\dc mod\tools\MUAStudio`.

- Só biblioteca padrão (Pillow/numpy só na Galeria e opcionais); sem novas dependências.
- Strings de origem em pt-BR; toda string nova entra em `lang/en.json` e `python check_lang.py en` sai sem erros.
- Testes só em cópias temporárias; a pasta real do jogo nunca é escrita. Backups existentes são mantidos.
- Nada é enviado pela rede; relatórios de erro são só locais, com `%USERPROFILE%` no lugar do perfil.
- Não quebrar garantias byte-idênticas já existentes (IGB sem alteração, re-encode de música, round-trip de conversas).
- Outro agente pode editar `app.py`/`extras.py`: reler antes de editar e inserir por marcador.
- Git em `main`, sem push. Há arquivos modificados que não são seus: **commitar sempre por caminho** (`git add -- <arquivos>` e `git commit -m ... -- <arquivos>`). Mensagem termina com `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
- Janela de teste: 1366×768 com escala 125%; diálogos compactos.

## Foco de revisão

Entradas que o spec implica e nenhuma tarefa lista de início (cada uma tem teste na tarefa dona):

1. Pasta `logs/` sem permissão de escrita ou disco cheio: o tratador de erros não derruba o app (T1).
2. Exceção dentro do próprio tratador ou do diálogo de erro: sem recursão e sem diálogos empilhados (T1, T2).
3. `settings.json` ausente, vazio ou com JSON inválido no primeiro uso: o assistente abre, não quebra (T6).
4. Pasta do jogo com espaços e acentos (`dc mod`, `Marvel - Ultimate Alliance`) no assistente e no selfcheck (T3, T6).
5. Máquina sem Pillow/numpy: testes que dependem deles são **pulados** com motivo, não falham (T3, T4).

---

## Fase 1 — Alicerce

### Tarefa 1: Núcleo do registro de erros (`crashlog.py`)

**Arquivos:**
- Criar: `crashlog.py`, `selfcheck/__init__.py` (vazio), `selfcheck/test_crashlog.py`
- Ignorar no git: acrescentar `logs/` em `.gitignore`

**Interfaces:**
- Produz: `LOG_DIR: str` (`<MUAStudio>/logs`); `APP_VERSION: str` (lida da última tag/linha de `README.md`; fallback `"dev"`); `redact(text: str) -> str`; `build_report(exc_type, exc, tb, context: str = "") -> str`; `write_log(report: str, log_dir: str = LOG_DIR) -> str | None` (nunca levanta; `None` se falhar); `install(app_name: str, get_context=None, show=None) -> None` onde `show(report: str, log_path: str | None) -> None` é chamado ao ocorrer um erro; `handle(exc_type, exc, tb) -> None`.

- [ ] **Passo 1: testes que falham** em `selfcheck/test_crashlog.py` (`unittest`):
  - `test_redact_replaces_profile_both_slashes_and_case`: com `os.path.expanduser("~")` = `C:\Users\fulano`, `redact("C:\\Users\\fulano\\x e c:/users/FULANO/y")` não contém `fulano` e contém `%USERPROFILE%` duas vezes.
  - `test_report_has_version_python_os_context_traceback`: `build_report(...)` contém `APP_VERSION`, `sys.version.split()[0]`, `context` e a última linha do traceback.
  - `test_write_log_creates_file_and_rotates`: em pasta temporária, `write_log` devolve caminho existente; criar 20 arquivos `AAAA-MM-DD.log` antigos (datas de mais de 14 dias) → após `write_log` eles somem; arquivo do dia acima de 1 MB é movido para `AAAA-MM-DD.1.log` e um novo é criado.
  - `test_write_log_never_raises_on_unwritable_dir`: `write_log("x", log_dir=<caminho dentro de um arquivo comum>)` devolve `None` sem exceção.
  - `test_handler_survives_show_raising`: `install(..., show=<função que levanta>)` + `handle(...)` não propaga e escreve o log.
  - `test_same_error_throttled`: duas chamadas de `handle` com o mesmo tipo+mensagem+linha dentro de 5 s chamam `show` uma vez.
  - `test_install_hooks`: após `install`, `sys.excepthook`, `threading.excepthook` e `tkinter.Tk.report_callback_exception` apontam para o tratador (restaurar no `tearDown`).
- [ ] **Passo 2:** `python -m unittest selfcheck.test_crashlog -v` → falha (módulo não existe).
- [ ] **Passo 3:** implementar `crashlog.py`. `handle` tem trava de reentrada (flag) e envolve tudo em `try/except BaseException` caindo para `print(file=sys.stderr)`. Contexto padrão = título da janela em foco, se houver. Rotação: apagar `*.log` com mais de 14 dias por data no nome.
- [ ] **Passo 4:** mesmo comando → todos passam.
- [ ] **Passo 5:** commit `crashlog: registro local de erros com rotação e anonimização`.

### Tarefa 2: Caixa de erro e ligação nos pontos de entrada

**Arquivos:**
- Criar: `crashlog_ui.py`
- Modificar: `app.py` (`main()`, ~linha 3946), `creator/__main__.py`, `dialogos/__main__.py`, `spawner/__main__.py`, `simulador/__main__.py` e os demais `__main__.py` dos módulos (listar com `Glob **/__main__.py` fora de `vendor`); `lang/en.json`
- Testar: `selfcheck/test_crashlog_ui.py`

**Interfaces:**
- Consome: `crashlog.install`, `crashlog.LOG_DIR`.
- Produz: `crashlog_ui.show_error_dialog(report: str, log_path: str | None, parent=None) -> None` (não bloqueia o app além do diálogo; no máximo um aberto por vez).

- [ ] **Passo 1: testes** (pulam se não houver display Tk): `test_dialog_buttons` — abrir o diálogo com um relatório e verificar que existem botões "Copiar relatório", "Abrir pasta de logs" e "Continuar"; "Copiar relatório" coloca o texto exato no clipboard; `test_only_one_dialog_at_a_time` — duas chamadas seguidas deixam um único `Toplevel` com o título do diálogo; `test_error_in_tk_callback_is_reported` — `root.after(0, lambda: 1/0)` + `update()` chama `show` e não derruba o `mainloop`.
- [ ] **Passo 2:** rodar → falha.
- [ ] **Passo 3:** implementar `show_error_dialog` com `theme` (`th.Button`, tokens de cor, `extras.fit` com `esc=True`); texto do aviso: "Algo deu errado em <módulo>. O relatório não é enviado a ninguém." Botão "Abrir pasta de logs" usa `os.startfile(LOG_DIR)`.
- [ ] **Passo 4:** em cada ponto de entrada chamar `crashlog.install("<módulo>", get_context=..., show=crashlog_ui.show_error_dialog)` **antes** de criar janelas; em `app.py` usar o título da aba/janela ativa como contexto.
- [ ] **Passo 5:** `python -m unittest selfcheck.test_crashlog_ui -v` → passa; abrir `Run MUA Studio.bat`, provocar erro com `root.after(0, lambda: 1/0)` num console de depuração e ver a caixa e o arquivo em `logs/`.
- [ ] **Passo 6:** textos novos em `lang/en.json`; `python check_lang.py en` sem erros; commit.

### Tarefa 3: Estrutura do `selfcheck` e conferências sem o jogo

**Arquivos:**
- Criar: `selfcheck/__main__.py`, `selfcheck/base.py`, `selfcheck/test_xmlb.py`, `selfcheck/test_codec.py`, `selfcheck/test_lang.py`, `Run Selfcheck.bat`
- Modificar: `app.py` (menu "Ajuda": entrada "Verificar instalação..." que roda o selfcheck numa janela com saída), `lang/en.json`

**Interfaces:**
- Produz: `selfcheck.__main__.main(argv: list[str]) -> int` (0 = tudo certo/pulado, 1 = falha; opções `--game PATH`, `--synthetic-only`, `-v`); `selfcheck.base.GameCase(unittest.TestCase)` com `root: str | None` (de `--game`, da variável `MUA_GAME_ROOT` ou `project.find_game_root`), `require_game()` (chama `skipTest` sem jogo), `read(rel: str) -> bytes` (só `open(..., "rb")`), `tmp_copy(rels: list[str]) -> str` (cópia numa pasta temporária removida no fim), `sample(paths: list[str], n: int) -> list[str]` (determinístico, a cada k-ésimo); `selfcheck.base.snapshot(root: str) -> dict[str, tuple[int, int]]` (tamanho e mtime de `data/`, `packages/`, `sounds/`, `actors/`).

- [ ] **Passo 1: testes sintéticos que falham:**
  - `test_xmlb.test_binary_roundtrip_synthetic`: montar um `xmlb.Node` com atributos e filhos aninhados, `read_binary(write_binary(n))` tem o mesmo `format_text`.
  - `test_xmlb.test_text_roundtrip_synthetic`: `parse_text(format_text(n))` devolve a mesma árvore e lista de erros vazia.
  - `test_codec.test_adpcm_stable`: PCM estéreo aleatório (semente fixa) → `bytes = codec.encode([L, R], 0x02)`; `codec.encode(codec.decode(bytes, 0x02), 0x02) == bytes`; idem com `0x22` (duas camadas). Pulado se numpy não importa.
  - `test_lang.test_all_language_files_valid`: para cada `lang/*.json`, `check_lang.problems(strings) == []`.
  - `test_base.test_snapshot_detects_change`: duas chamadas de `snapshot` numa pasta temporária; alterar um arquivo muda o resultado.
  - `test_base.test_paths_with_spaces_and_accents`: `tmp_copy` e `read` funcionam com uma raiz `"dc mod ç"` criada em pasta temporária.
- [ ] **Passo 2:** `python -m unittest discover -s selfcheck -t . -v` → falha.
- [ ] **Passo 3:** implementar `base.py` e `__main__.py`. `main` descobre `selfcheck/test_*.py`; com jogo, tira `snapshot` antes e depois e, se mudou, falha com a mensagem "O selfcheck alterou a pasta do jogo". Saída: uma linha por conferência (`OK`/`FALHOU`/`PULADO — motivo`) e o resumo; resumo final diz quantas conferências ficaram só "sem jogo".
- [ ] **Passo 4:** `python -m selfcheck --synthetic-only` → termina com código 0 e lista as conferências; `echo %ERRORLEVEL%` = 0.
- [ ] **Passo 5:** `Run Selfcheck.bat` (cd para a pasta do .bat, `python -m selfcheck %*`, `pause`); item de menu em Ajuda; `check_lang`; commit.

### Tarefa 4: Conferências no jogo real (somente leitura)

**Arquivos:**
- Criar: `selfcheck/test_game_xmlb.py`, `test_game_zsnd.py`, `test_game_igb.py`, `test_game_dialogos.py`, `test_game_lint.py`, `selfcheck/baseline_zsnd.json`
- Modificar: `selfcheck/__main__.py` (opção `--record-baseline`)

**Interfaces:**
- Consome: `base.GameCase` (T3); `xmlb.read_binary/write_binary/format_text`; `zsnd.Bank(...).to_bytes()`; `galeria.igbwrite.Appender(data).build()`; `dialogos.core.list_conversations/load_conversation`, `dialogos.roteiro.format_script/parse_script`; `project.Project`, `project.lint`.

- [ ] **Passo 1: escrever as conferências** (cada uma chama `require_game()`):
  - `test_game_xmlb`: para uma amostra de ~200 `.xmlb/.engb` de `data/` (via `sample`), `format_text(read_binary(write_binary(read_binary(b)))) == format_text(read_binary(b))`. Registrar (informativo) quantos reproduzem os bytes idênticos.
  - `test_game_zsnd`: lê `selfcheck/baseline_zsnd.json` (lista de bancos que fizeram round-trip quando gravado); cada banco listado ainda tem `Bank(...).to_bytes() == bytes originais`. Sem baseline, o teste é pulado com "rode --record-baseline".
  - `test_game_igb`: amostra de `.igb` em `actors/` e `ui/models/mannequin/`: `Appender(data).build() == data`. Pulado sem numpy.
  - `test_game_dialogos`: todas as conversas de `dialogos.core.list_conversations`: `parse_script(format_script(root), names)` reproduz o mesmo `format_text(root)`; roda ≤ 60 s (se estourar, amostrar).
  - `test_game_lint`: `project.lint` em até 20 personagens do herostat não levanta exceção.
- [ ] **Passo 2:** `--record-baseline` varre todos os bancos de `sounds/` e grava os que fazem round-trip em `baseline_zsnd.json` (só nomes relativos).
- [ ] **Passo 3:** `python -m selfcheck --game "D:\Games\Marvel Ultimate Alliance\dc mod" --record-baseline` e depois `python -m selfcheck --game "D:\Games\Marvel Ultimate Alliance\dc mod"` → tudo `OK`; a verificação "pasta do jogo não mudou" passa. Se uma conferência do jogo real falhar de verdade, **registrar a falha e perguntar ao usuário** antes de mexer no formato.
- [ ] **Passo 4:** commit (incluindo o baseline).

### Tarefa 5: Selo de maturidade

**Arquivos:**
- Criar: `maturidade.py`, `maturidade.json`, `docs/MATURIDADE.md` (gerado), `selfcheck/test_maturidade.py`
- Modificar: `extras.py` (função `maturity_badge`), as janelas dos módulos afetados, `docs/README.md` (link), `lang/en.json`

**Interfaces:**
- Produz: `maturidade.ESTADOS = ("testado_no_jogo", "experimental")`; `maturidade.estado(chave: str) -> str` (desconhecida → `"experimental"`); `maturidade.render_doc() -> str`; `extras.maturity_badge(parent, chave: str)` → widget com o texto "Experimental" e tooltip com a nota, ou `None` para testado.
- `maturidade.json`: `{"itens": {"<chave>": {"estado": ..., "data": "AAAA-MM-DD", "nota": "..."}}}`.

- [ ] **Passo 1: testes:** `test_json_valid` (estados válidos, data no formato, `experimental` com `nota` não vazia); `test_unknown_key_is_experimental`; `test_doc_up_to_date` (`docs/MATURIDADE.md` == `render_doc()`); `test_badge_none_when_tested` (pula sem display).
- [ ] **Passo 2:** rodar → falha.
- [ ] **Passo 3:** implementar e preencher o estado inicial. `testado_no_jogo`: `galeria.mannequin`, `galeria.mannequin_animado`, `galeria.bolton_no_mannequin`, `galeria.modelo_invisivel`. `experimental`: `simulador`, `spawner.quantidade_pontos`, `maptex.movimento`, `musicas`, `videos`, `audio.ajustar_som`, `galeria.mapa_uv`, `galeria.instalar_no_meu_jogo`. Cada nota diz o que falta confirmar.
- [ ] **Passo 4:** colocar `maturity_badge` no cabeçalho de Simulations, Músicas, Vídeos, Mapa UV, "Ajustar som" e "Instalar no meu jogo". Gerar `docs/MATURIDADE.md`.
- [ ] **Passo 5:** **pedir ao usuário que confirme a lista inicial** (ele é quem sabe o que já testou no jogo) e ajustar o JSON conforme a resposta.
- [ ] **Passo 6:** `check_lang`; commit.

### Tarefa 6: Primeiro uso e caminhos de ferramentas opcionais

**Arquivos:**
- Criar: `primeiro_uso.py`, `toolpaths.py`, `selfcheck/test_primeiro_uso.py`
- Modificar: `app.py` (`main()`; seção Ajustes para caminhos opcionais), `creator/viewer.py`, `creator/catalog.py`, `theme.py`/`i18n.py` (só se a leitura de `settings.json` não tolerar JSON inválido), `lang/en.json`

**Interfaces:**
- Produz: `primeiro_uso.validate_game_root(path: str) -> str | None` (mensagem em pt-BR ou `None` se válido; exige `data/` e `packages/`, aceita espaços/acentos); `primeiro_uso.resolve_game_root(argv: list[str], settings: dict, app_dir: str) -> str | None` (ordem: `argv[1]` → `settings["game_root"]` ainda válido → `find_game_root(app_dir)` → `None`); `primeiro_uso.check_dependencies() -> dict[str, bool]` (chaves `python`, `tkinter`, `PIL`, `numpy`); `primeiro_uso.install_pillow_numpy() -> tuple[bool, str]` (`sys.executable -m pip install --user pillow numpy`); `primeiro_uso.run_wizard(parent=None) -> str | None` (devolve a pasta escolhida e grava `game_root`, `lang`, `theme` no `settings.json`); `toolpaths.get(nome: str) -> str | None` com nomes `"insight"` e `"jogo_base"` (`None` se não configurado ou caminho inexistente).

- [ ] **Passo 1: testes:** `test_validate_rejects_missing_data` e `test_validate_accepts_spaces_and_accents` (pasta temporária `"dc mod ç"` com `data/` e `packages/`); `test_resolve_order` (argv vence; `settings["game_root"]` inválido é ignorado; sem nada → `None`); `test_corrupt_settings_does_not_crash` (arquivo vazio, `{`, e lista no lugar do dicionário → `resolve_game_root` devolve `None` e a leitura de ajustes de `theme`/`i18n` cai nos padrões); `test_check_dependencies_keys`; `test_toolpaths_missing_returns_none`.
- [ ] **Passo 2:** rodar → falha.
- [ ] **Passo 3:** implementar. `main()` do `app.py` usa `resolve_game_root`; se `None`, chama `run_wizard`; cancelar sai sem erro. Wizard compacto (uma tela, ≤ 600 px de altura): pasta do jogo com "Procurar...", lista de dependências com ✔/✖ e botão "Instalar Pillow e numpy" quando faltarem, idioma e tema.
- [ ] **Passo 4:** `creator/viewer.py` e `creator/catalog.py` passam a usar `toolpaths.get(...)` (mantendo o padrão atual como sugestão no campo, não como fallback silencioso); sem o caminho, o recurso aparece desligado com explicação ("Configure o Insight em Ajustes"), nunca erro. Duas linhas novas em Ajustes: Insight e jogo base.
- [ ] **Passo 5:** `python -m unittest selfcheck.test_primeiro_uso -v` passa. Verificação manual: renomear `settings.json` temporariamente, abrir com `Run MUA Studio.bat` a partir de uma pasta onde o jogo não é achado → o assistente aparece; restaurar o arquivo.
- [ ] **Passo 6:** `check_lang`; commit.

---

## Fase 2 — Módulo a módulo

### Tarefa 7: Ferramentas compartilhadas da Fase 2

**Arquivos:**
- Criar: `selfcheck/uismoke.py`, `selfcheck/test_cores.py`, `selfcheck/baseline_cores.json`

**Interfaces:**
- Produz: `uismoke.inspect(factory, size=(1366, 768), scale=1.25, theme="dark") -> list[str]` (abre a janela com `MUA_THEME`, devolve problemas: exceções capturadas pelo `crashlog`; widget com texto cujo `winfo_reqwidth()` > `winfo_width()` + 2; widget cujo limite inferior passa da altura do `Toplevel` fora de contêineres roláveis; `Toplevel` sem binding de `<Escape>`; sem `minsize`); `test_cores`: conta literais `#rrggbb` por arquivo de UI e falha se o total de um arquivo **aumentar** em relação a `baseline_cores.json`.

- [ ] **Passo 1:** testes de `uismoke` com janelas sintéticas (`test_detects_clipped_button` com um botão de texto longo num frame estreito; `test_detects_missing_escape`; `test_clean_window_has_no_issues`) e de `test_cores` (`test_baseline_not_exceeded`, com baseline gerada pela primeira execução com `--record-baseline`).
- [ ] **Passo 2:** rodar → falha; **Passo 3:** implementar; **Passo 4:** rodar → passa; commit.

**Definição de pronto (usada nas Tarefas 8–13):**
1. `uismoke.inspect` do módulo, nos temas escuro e claro, devolve lista vazia.
2. Itens **P1** do módulo em `docs/AUDITORIA_UX_VISUAL.md` resolvidos; Esc fecha; tamanho/posição lembrados (`extras.fit(key=..., esc=True)`); estado vazio explica o que fazer e desabilita ações sem sentido (`Button.explain_with`).
3. Contagem de cores fixas do módulo em `baseline_cores.json` reduzida a zero (ou ao mínimo justificado na mensagem do commit).
4. Pelo menos uma conferência no `selfcheck` cobrindo o núcleo do módulo (de preferência já existente da T4; senão nova, de leitura e em cópia).
5. Erros em caminhos de **gravação** do módulo (`except Exception` que engole em salvar/aplicar/compilar/instalar) passam a chamar `crashlog.write_log` com o contexto, e ainda avisam o usuário.
6. `docs/modulos/<módulo>.md` atualizado; selo de maturidade correto (T5).
7. `check_lang.py en` limpo; conferência visual com `PrintWindow` a 1366×768 e 125%, sem cortes.

Cada tarefa abaixo termina com um commit só dos arquivos do módulo e segue o mesmo ciclo: (a) escrever `test_ui_<módulo>.py` com `uismoke.inspect` e ver falhar, (b) corrigir, (c) rodar, (d) docs/tradução, (e) commit.

### Tarefa 8: Galeria › Skins e HUDs
**Arquivos:** `galeria/ui.py` (classe da janela "Skins e HUDs"), `docs/modulos/galeria.md`, `selfcheck/test_ui_galeria_skins.py`.
**P1 da auditoria:** coluna esquerda com 11 botões → ações do traje (Renomear, Trocar skin, Trocar HUD, Trocar tela de loading) em barra/menu de contexto e as do personagem (Adicionar traje, Importar pacote, Guarda-roupa, Mannequin) em "Mais ▾", com botão direito equivalente; rodapé do viewport cortado → barra de câmera/animação em linha única; "Trocar número da skin / nome interno / skin" renomeados com verbo+objeto e tooltip do risco.

### Tarefa 9: Criar personagem
**Arquivos:** `creator/wizard.py`, `creator/ux.py`, `docs/modulos/creator.md`, `selfcheck/test_ui_creator.py`. P1 da seção "Criar personagem" da auditoria; combos vazios com placeholder "Escolha…"; erros do `builder` em gravação com log.

### Tarefa 10: Galeria › Roster
**Arquivos:** `galeria/ui.py` (janela do Roster), `docs/modulos/galeria.md`, `selfcheck/test_ui_galeria_roster.py`. P1: painel direito dividido em abas "Lugar" / "Banco", botão "Colocar no lugar selecionado" sempre visível; botões desabilitados explicam o motivo.

### Tarefa 11: NPC Spawner
**Arquivos:** `spawner/ui.py`, `docs/modulos/spawner.md`, `selfcheck/test_ui_spawner.py`. P1: 7 botões sem hierarquia, painel direito morto sem seleção; erros de `spawner/core.py` em gravação com log; selo `spawner.quantidade_pontos`.

### Tarefa 12: Simulations
**Arquivos:** `simulador/ui.py`, `docs/modulos/simulador.md`, `selfcheck/test_ui_simulador.py`. P1: painel direito morto, colunas truncadas, 9 botões iguais; selo "Experimental" visível no cabeçalho; erros de aplicar/desfazer em `simulador/core.py` com log.

### Tarefa 13: Diálogos
**Arquivos:** `dialogos/ui.py`, `docs/modulos/dialogos.md`, `selfcheck/test_ui_dialogos.py`. P1: 8 botões sem hierarquia, estado de carregamento para as ~1255 conversas (esqueleto/"Lendo conversas..."), painel direito morto; erros de `save_conversation` com log.

### Tarefa 14: Fechamento
- [ ] Rodar `python -m selfcheck --game "D:\Games\Marvel Ultimate Alliance\dc mod"` completo → tudo `OK`/`PULADO` justificado.
- [ ] Atualizar `README.md`/`INSTALL.md` com: assistente de primeiro uso, `Run Selfcheck.bat`, onde ficam os logs e como enviar um relatório; `docs/README.md` aponta para `MATURIDADE.md`.
- [ ] `python check_lang.py en` limpo; commit; **perguntar ao usuário** antes de qualquer push ou nova versão de release (regra do projeto).
