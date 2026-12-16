# Criador de Personagem (`creator/`)

Assistente em etapas para criar um personagem novo a partir de um personagem-base. Abre com
`creator.open_creator(host)`; sozinho: `python -m creator` / `Run Character Creator.bat`. `host` precisa de `proj`, `created`,
`anim_tools`, `all_characters()` (o `StandaloneHost` de `__main__.py` fornece).

| Arquivo | Papel |
|---|---|
| `wizard.py` (1462) | `CreatorWindow`: etapas (identidade, skins e HUD, mannequin, loading, atributos, poderes, revisão), `FileField`, `SkinRow`, visualizador Insight, FAQ. Depende só de `host`. |
| `builder.py` (365) | Monta o personagem: usa `ops.clone_plan` como esqueleto e aplica as escolhas (`Choices`, `Slot`, `CreatePlan`, `build`, `apply`). Skins com hex-edit (`patch_skin_name`) são preparadas numa pasta temporária. **Não altera `ops.py`**: só ajusta o plano devolvido. |
| `powers.py` (422) / `powers_ui.py` (493) | Poderes "Poder 1..N" vindos de qualquer personagem, com nome e **ajuste fino por barras** (25%–300% do original; `scale_value`). `apply` usa `transfer.build_plan`, `ops.remove_power_plan`, `ops.organize_plan`; `sync_stats` acerta os talentos iniciais do herostat. |
| `catalog.py` / `catalog_ui.py` | Catálogo de poderes do jogo base: busca por nome/descrição/tipo/tier/personagem; cache em `creator/cache/*.json` (refeito quando talentos/powerstyles/herostat mudam). |
| `preview.py` | Prévia 3D de um poder (reusa `ModelView` + `MoveScene` da galeria, importados só na 1ª prévia). |
| `ux.py` | `HudThumbs` (rostos gerados aos poucos, cache `creator/cache/huds`), `StepHeader`, `CharGallery`, `CharSummary`, `IdentityCard`, `ReviewSummary`. Só tk + `theme.py`. |
| `viewer.py` | Abre `.igb` no Insight (Alchemy); copia para pasta sem espaços; `patch_skin_name`. |
| `knowledge.py` | FAQ e dicas por etapa (base: guia "Creating a Character from Scratch", MarvelMods tópico 10705). Textos em pt-BR. |

Fluxo de gravação: `wizard.preview()` → `builder.build()` (plano com `errors/warnings/describe`) → confirmação →
`builder.apply()` (backup + registro em `criados/<nome>.arquivos.json`). Atenção às colisões de número de skin/HUD/mannequin.

Cuidados: `knowledge.py` e os textos do wizard são traduzidos pelo i18n; mexeu nas etapas, mantenha os números "Etapa N de M".

## Verificação e robustez (2026-12-16)

- `selfcheck/test_ui_creator.py` abre a janela a 1366×768 em **todas as etapas** (escolhendo um personagem-base), nos temas escuro e
  claro, e exige: sem texto cortado, Esc fecha (`esc=True`), tamanho mínimo. Corrigido: filtro de origem da galeria (`CharGallery`,
  agora `th.Flow`), botões da coluna de poderes (`PowerPanel`, `th.Flow`) e textos longos com `wraplength`.
- Erros ao gravar (criar personagem, montar poderes, editar poderes) vão para `logs/` (`crashlog.log_exception`) além da caixa de
  aviso; `selfcheck/test_wiring.py` garante que isso continua assim.
- Em `python -m creator` (avulso) os erros também aparecem na caixa de erro do MUA Studio (`crashlog_ui.install`).

## Personagens padrão do jogo (origem "Padrão")

`creator/padrao.py` + `creator/padrao.json` (o herostat do 50 Roster Hack sem `default` e `team_character`: os 50 personagens oficiais de
MUA, XML1 e XML2). Os arquivos deles costumam já estar na pasta do jogo mesmo quando o herostat da pessoa lista só alguns (num
jogo com mod de DC, por exemplo). O Criador confere cada um (skins em `actors/`, powerstyle e talentos) e os que têm tudo entram na
galeria da etapa 1 com a origem **Padrão**, e seus poderes ficam disponíveis para copiar (Assistente e Editar poderes). Ao filtrar por
"Padrão" aparece o aviso "N de 50 ... Faltam: ...". Se o herostat da pessoa lista skins que não existem (ex.: Bishop com 20605/20606
numa pasta que só tem as oficiais), vale a versão oficial. Nada é gravado no herostat só por aparecerem na lista: só a criação grava.
Testes: `selfcheck/test_padrao.py` (a lista, pasta sem arquivos, pasta com um personagem completo, e o Criador no jogo real).

O mesmo conjunto aparece no **Elenco** do app (origem *MUA original*, ao lado de Jogo e NPCs): lista os personagens padrão com arquivos na
pasta, abre a ficha deles e mostra no fim quantos dos 50 têm os arquivos e quais faltam. Quem não está no herostat aparece como "fora do
jogo" (bolinha vazia). Não entram na origem *Todos*, para não duplicar. Teste: `selfcheck/test_elenco_padrao.py`.
