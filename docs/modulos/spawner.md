# Trocador de NPC / montar lutas (`spawner/`)

Mapa → spawners → NPC novo → prévia → aplicar. `spawner.open_spawner(host, npc=None, map_rel=None, where=False)`;
sozinho: `python -m spawner` / `Run NPC Spawner.bat` (sem `open_npcstat`: botão desativado).

| Arquivo | Papel |
|---|---|
| `core.py` (873) | `list_maps` (cache por data), `read_map`/`MapData`/`Spawner`, `where_used`, `build_plan` (`assign`: spawner→NPC novo; `counts` experimental), `apply_plan` (backup + histórico + confere), `history/undo/later_changes`, `build_refresh_plan` (atualiza o pacote do mapa com o que o NPC ganhou), sons (`find_sound_banks`, `npc_sound_refs`, `voice_bank`), cenários salvos (`scenario_*`) |
| `ui.py` (1044) | `SpawnerWindow`: abas Spawners, Trocas, Nomes, cenários, sons; botões para abrir NPCStat/Diálogos |

Pontos de atenção:
- O pacote do mapa (`packages/generated/maps/<mapa>.pkgb`) precisa conter o que o NPC novo usa (skin, poderes, efeitos, sons, HUD);
  o módulo avisa o que falta.
- Sons: banco do mapa (`<soundfile>`), gritos de vilão (`char/<base>_v/...`); poderes copiados de outro personagem trazem sons dele.
- `undo` desfaz trocas posteriores no mesmo mapa também (os arquivos voltam inteiros).
- Histórico em `spawner/historico/`. **Nomes de NPC/spawners não se traduzem.**

## Verificação e robustez (2026-12-16)

- `selfcheck/test_ui_spawner.py`: janela a 1366×768 nos temas escuro e claro sem texto cortado. Corrigido: a caixa de busca de
  "NPC novo" (46 → 34 colunas) espremia a opção "mostrar NPCs que não lutam".
- Erros ao gravar (aplicar no mapa, atualizar pacote, aplicar cenário) vão para `logs/` (`crashlog.log_exception`) além da caixa;
  `selfcheck/test_wiring.py` garante isso. Desfazer (`core.undo`) deixa a exceção subir para a caixa de erro global.
- As 10 cores de `NPC_COLORS` (`spawner/ui.py`) são uma paleta de séries (um tom por NPC no mapa), não cores de interface: ficam fixas.
- "Quantidade de pontos" tem o chip *experimental* ao lado do controle (`maturidade.json`: `spawner.quantidade_pontos`).
