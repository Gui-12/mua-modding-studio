# Loadscreens (`loadscreens/`)

Telas de loading (`textures/loading`): de quem é cada uma, onde o jogo usa, editar e trocar.
`loadscreens.open_loadscreens(host)`; sozinho: `python -m loadscreens` / `Run Loadscreens.bat`.

| Arquivo | Papel |
|---|---|
| `core.py` (297) | `catalog` (`Screen`), `image`, `thumb` (cache `cache/loadscreens`), `template`, `write` (mesmo formato/tamanho; tela nova = `.igb` a partir de molde, de preferência 2048x1024), `export_png`, `zones`, `set_zone_loading` (zoneinfo `.engb/.xmlb/.itab`) |
| `ui.py` (390) | `LoadscreenWindow`: seções por ato/personagem, miniaturas, prévia, editar (Editor de Imagem), trocar por arquivo, exportar |

Como o jogo escolhe (conferido no mod e no `Game.exe`): personagem = `textures/loading/<número do traje>` (`0716` = traje 16 do
personagem 07; `%02d%02d`, `.igb` ou `.png`); zona = `loading = textures/loading/boss_x` no zoneinfo; genéricas `char_load_01..05`
(sorteadas); sistema `esrb, eula, legal, dnas, online, marvel_load`; galeria de extras em `data/review_paths.engb` (`type = load`).
Leitura/gravação de `.igb` usa `galeria/igb.py`.
