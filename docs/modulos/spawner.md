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
