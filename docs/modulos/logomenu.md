# Logo do menu (`logomenu/`)

Troca o logo do menu principal (ULTIMATE ALLIANCE) por qualquer imagem. Assets › Logo do menu.
`logomenu.open_logomenu(host)`; sozinho: `python -m logomenu` / `Run Logo do menu.bat`.

| Arquivo | Papel |
|---|---|
| `core.py` | `Place` (tamanho/posição), `build` (imagem → placa `.igb`), `lock_layout` (tira a animação), `install`, `export`, `restore`, `load_state`, `menu_image` (prévia com os modelos do jogo), `scene`/`draw` |
| `ui.py` | `LogoWindow`: escolher ou editar a imagem, arrastar e redimensionar na prévia, gravar, salvar numa pasta, voltar ao original |
| `guardado/` | por pasta de jogo: os 5 arquivos originais, a última imagem e a posição (fora do git) |

## Como o jogo monta o logo

- Menu do PC: `ui/menus/main_beenox.*`, layout `ui/menus/mlm_main_beenox.igb`. O logo são 4 modelos, `ui/models/m_logo_top_bar`,
  `_ultimate`, `_alliance` e `_bottom_bar`, cada um com a sua animação de entrada no layout.
- Aqui o `_ultimate` vira uma placa com a imagem e os outros três viram `m_invis.igb`. Molde da placa: `m_gamespy_logo.igb` do próprio jogo
  (nada do jogo vem junto com o Studio).
- **O nome interno da textura precisa ser único** (`logo_menu_<hash>.png`): o jogo guarda texturas pelo nome e reaproveita a primeira
  que carregou. Duas placas do mesmo molde mostravam a mesma imagem (visto no jogo).
- A malha só tem as células com desenho, para o vazio da imagem não tapar a moldura atrás.
- Em 16:9, 1 unidade no plano do logo = 1,88 px de 1280x720 nos dois eixos (medido em captura do jogo).
- Só o menu italiano (`.itab`) usa outros modelos (`_ita`): ele não é trocado.

Testado no jogo: placa única parada. Entrar voando e outros tamanhos ainda não.
