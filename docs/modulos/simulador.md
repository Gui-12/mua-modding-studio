# Simulations (`simulador/`)

Missões do simulador (`data/simulator.engb`): lista, ficha, inimigos por slot, falas, disco, histórico com Desfazer, arenas.
`simulador.open_simulador(host)`; sozinho: `python -m simulador` / `Run Simulations.bat`.

| Arquivo | Papel |
|---|---|
| `core.py` (649) | Lê/valida/grava missões: `courses`, `arenas`, `spawners`, `discs`, `check`, `build_plan`, `new_from` (copiar missão), `set_boss`, `retarget_disc`, `duplicate_disc` (**experimental**), `apply` (backup + histórico), `history`, `undo` |
| `arena.py` (398) | Arena nova a partir de **qualquer mapa com minimapa** (`new_arena`, `strip_story` remove coisas da história e transforma cada spawner em slot), pontos/slots (`add_slot`, `move_point`, `remove_slot`) |
| `objetivos.py` (398) | Objetivos da missão e **regras presas a um herói/vilão nos scripts da arena** (`arena_gates`, `rebind_plan`, `speaker_plan`, `apply_raw`) |
| `ui.py` (1629) | `SimWindow`: abas Ficha, Objetivo e catálogo, Inimigos e mapa (usa `automap_ui.MapCanvas`), Falas, Disco, Histórico |

Pontos de atenção:
- Cada missão tem `packages/generated/simulations/<missão>.pkgb` e `maps/sim/simchars/<missão>.chrb`.
- Um **disco** num mapa da história (`comic_*`, `loadSimulatorComicMission('CMX')`) libera a missão.
- Histórico: `simulador/historico/<id>/info.json` + `files/`; `undo` restaura e apaga o que a operação criou (vai antes para `backups`).
- Em mods onde as 22 missões originais apontam para heróis ausentes do herostat, use "Regras de X passam a valer para Y".
- Para alterar slots/pontos no mapa, o `.engb` do mapa da arena (`maps/sim/...`) é gravado junto com a missão.
