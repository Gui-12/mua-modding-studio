LOADSCREENS (telas de loading) - módulo à parte do MUA Studio
==============================================================

Abrir:  MUA Studio > Assets > "Loadscreens (telas de loading)..."  (ou Ctrl+Shift+P e digitar "loadscreens")
Sozinho: "Run Loadscreens.bat" na pasta tools\MUAStudio  (python -m loadscreens [pasta do jogo])

Tudo mora nesta pasta (loadscreens\). O MUA Studio só tem o método App.loadscreens e uma ação em actions.py.
Lê e grava as imagens com galeria\igb.py e edita no Editor de Imagem (imagem\).

COMO O JOGO ESCOLHE A TELA (conferido nos arquivos e no Game.exe)
  Personagem   textures/loading/<número do traje>  = o número da skin (0716 = traje 16 do personagem 07).
               O Game.exe monta 'textures/loading/%02d%02d' e aceita .igb ou .png.
  Zona/chefe   data/zoneinfo.engb: zona com 'loading = textures/loading/<nome>' (as telas boss_*, time_warp, menu).
  Genéricas    char_load_01..05: o Game.exe sorteia quando não há tela do personagem.
  Sistema      esrb, eula, legal, dnas, online, marvel_load (chamadas pelo nome), créditos.
  Extras       data/review_paths.engb, itens 'type = load' (galeria de extras do jogo).
  Sobra        telas de área (omega_c/_nc, murder_c...) e de personagens tirados: nada do mod cita.

SEÇÕES
  Ato 1..5 (telas de zona/chefe), Personagens, NPCs, Genéricas (sorteadas), Menus e sistema, Sem uso encontrado.
  Uma tela de personagem usada também numa zona aparece nas duas seções.
  "mostrar trajes sem tela": cartões amarelos dos trajes de heróis que ainda não têm tela (o jogo usa a genérica).

EDITAR
  Clique = detalhes (arquivo, tamanho, onde é usada); duplo clique ou "Editar no Editor de Imagem" = abre a tela no
  Editor de Imagem; o botão "Gravar na tela de loading" do editor grava de volta.
  "Trocar por imagem..." = PNG/JPG/... ajustado ao tamanho da tela (corta as sobras, sem distorcer).
  Tela nova (traje sem tela) = .igb 2048x1024 feito a partir de uma tela do jogo (mesmo formato).
  Arquivo .png/.jpg do mod continua no mesmo formato e tamanho.
  ZONAS: "Usar esta tela na zona" grava 'loading' no data/zoneinfo (.engb/.xmlb/.itab); "Tirar" remove.
  Tudo vai antes para a pasta de backups do MUA Studio. Miniaturas ficam em cache\loadscreens (refeitas sozinhas).

ARQUIVOS
  core.py   catálogo (seções, donos, zonas, extras), imagem/miniatura, gravar, zoneinfo
  ui.py     janela (galeria em grade, prévia, edição)
