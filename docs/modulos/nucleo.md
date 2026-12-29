# Núcleo (raiz de `tools/MUAStudio`)

## Mapa de arquivos

| Arquivo | Linhas | Papel |
|---|---|---|
| `app.py` | ~3960 | Janela principal. `App` (árvore de personagens/arquivos, projetos, módulos), `EditorTab` (editor de texto de binários), `SheetTab` (ficha do personagem: Visão geral, Poderes, Skins e HUDs...), `ExplainDialog`, `ColorsDialog`, `CopyPowerDialog`, `main()`. Chama `i18n.install()` ao importar. |
| `actions.py` | 443 | **Registro único de ações** (`Action`, `Ctx`, `register`, `register_defaults`). Dele saem o botão direito (`build_context_menu`), os menus do cabeçalho (`fill_header_menu`) e a paleta (`palette_items`). Não importa `app.py`. |
| `project.py` | 670 | Modelo: `find_game_root`, `Project` (indexa personagens pelo herostat, resolve qual arquivo o jogo carrega, `save` com backup), `Character`, `LooseProject` (mod baixado fora do jogo), `CreatedProject` (personagens criados/clonados), `lint`, cores do MUA. |
| `xmlb.py` | 295 | Leitura/escrita XMLB e do formato texto dos modders (`Node`, `read_binary`, `write_binary`, `parse_text`, `format_text`, `load_file`). |
| `ops.py` | 2126 | Operações sobre personagem, todas no padrão *plano → apply*: remover poder, **compilar/exportar** para pasta (`export_character`, registro de arquivos alterados), **clonar** (`clone_plan/clone_apply`), excluir criado, organizar poderes (slots/tiers), efeitos (uso, renomear), **renumerar** skins, ícone e texto de poder, trazer arquivos de outro jogo (`bring_files_plan`). |
| `transfer.py` | 1319 | **Copiar um poder** de um personagem para outro (`build_plan`, `apply_plan`, `make_xtreme`): talento + FightMoves + eventos + efeitos + sons + set de animação (montado e conferido ANTES de gravar). |
| `extras.py` | 2335 | Telas extras: `SearchCombo`, `pick_many`, `fit()`, remover poder, `CompileDialog`, `HerostatTab`, `AnimMixer` (mixer de animações), `NpcstatTab`, `NpcPowerDialog`, `OrganizeDialog`, `ResourceCopyDialog`, `CloneDialog`. Não importa `app.py`. |
| `power_fx.py` | 199 | Só leitura: o que cada poder usa (FightMoves, eventos, efeitos, cores). |
| `power_colors.py` | 308 | Janela "Cores do poder": trocar/recolorir todas as cores de um poder. |
| `fx_remove.py` | 224 | Remover efeitos de golpes de um poder (grava via `transfer.apply_plan`). |
| `anims.py` | 393 | Listar/montar sets de animação (`AnimTools`, usa `animationProducer` de `animation Mix tools`). |

Não há suíte de testes automática: teste por script chamando os `*_plan` ([FLUXOS.md](../FLUXOS.md)).

## Conceitos

- **Origens de projeto:** pasta do jogo (`Project`), "Outro jogo" (`other`), "Avulsos" (`loose`), "Criados" (`created`).
  Personagens de outra origem vêm com todos os arquivos pelo fluxo `bring_files_plan` (lista + confirmação).
- **Compilar personagem:** `ops.export_character` copia tudo que o personagem usa para uma pasta (estrutura do jogo) +
  `LEIAME` editável; `changed_files` só copia o que mudou desde o último registro.
- **Clonar:** `suggest_clone` → `clone_plan` → `clone_apply`; cria skins/pacotes/set de animação/banco de som renomeados.
  O Criador de Personagem reaproveita esse plano como esqueleto.
- **Copiar poder:** `transfer.build_plan(src, dst, replace=..., rename={move: nome})`; `make_xtreme` transforma em Xtreme do destino.
  Os blocos do poder vêm de `PowerInfo._graph`: segue `transfer.MOVE_EDGES` (chain `result`, `fallback`/`inherit` do
  FightMove, `fail_node`/`combatnode`/`othernode`/`startnode`/`nodename` dos triggers) e aceita laços entre blocos.
  `Project.load` normaliza a grafia dos blocos (`Fightmove` → `FightMove`; o jogo não diferencia maiúsculas).
- **Backups:** `Project.backup` guarda o estado do **início da sessão** por arquivo; não sobrescreve se já existe.

## Onde mexer para...

| Quero... | Vá em |
|---|---|
| nova ação no botão direito/menu/paleta | `actions.py` ([FLUXOS.md](../FLUXOS.md)) |
| mudar a ficha do personagem | `app.py › SheetTab` |
| nova operação em personagem | `ops.py` (função `*_plan` + `*_apply`) e uma janela em `extras.py` |
| mudar regras da cópia de poder | `transfer.py › build_plan/apply_plan` |
| novo formato de arquivo | arquivo próprio de formato (ver [FORMATOS.md](../FORMATOS.md)); não misture com UI |
| validação/lint de XMLB de texto | `project.lint` |

## Cuidados

- `app.py` e `extras.py` são grandes e editados por mais de um agente: mudanças pequenas e conferidas.
- `extras.py` e `actions.py` **não importam `app.py`**; recebem o objeto `app`/`host`.
- Módulos pesados (`galeria`, `spawner`, `creator`...) só são importados quando usados (`loading()` mostra "Abrindo...").
