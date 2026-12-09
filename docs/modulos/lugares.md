# Lugares (`lugares/`)

Zonas do `data/zoneinfo.engb`: nome do lugar (ponto de extração/save/mapa), imagem do ponto de extração e onde o nome aparece.
`lugares.open_lugares(host)`; sozinho: `python -m lugares` / `Run Lugares.bat`.

| Arquivo | Papel |
|---|---|
| `core.py` (267) | `zones`, `zone`, `full_zone`, `references` (tudo que cita o nome fora do zoneinfo), `replaced` (preserva MAIÚSCULAS), `rename` (savename no `.engb`, `.itab` se pedido, + referências escolhidas), `image`, `set_image`, `zoneshot_template` |
| `ui.py` (449) | `PlacesWindow`: zonas por ato, editar nome, trocar/exportar imagem (256x256 `textures/zoneshot/*.igb`), atalhos para Loadscreens, Spawner e Texturas do mapa |

Fatos: `.engb` = inglês, `.xmlb` = chaves (`@ZONE_LINKS@STARK1`), `.itab` = italiano; saídas dos mapas são entidades
`zonelinkent` (`nextzone` pode ser relativo, ex. `heli2` → `act1/heli/heli2`). Imagem via módulo `galeria`; edição via Editor de Imagem.
