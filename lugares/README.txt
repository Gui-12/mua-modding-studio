LUGARES (nomes e pontos de extração) - módulo à parte do MUA Studio
====================================================================

Abrir:  MUA Studio > Jogo > "Lugares (nomes e pontos de extração)..."  (ou Ctrl+Shift+P e digitar "lugares")
Sozinho: "Run Lugares.bat" na pasta tools\MUAStudio  (python -m lugares [pasta do jogo])

ONDE CADA COISA FICA
  data/zoneinfo.engb      uma 'zone' por mapa da história:
                            savename   nome do lugar no ponto de extração, no save e no mapa
                            extraction true = tem ponto de extração
                            texture    imagem do ponto de extração (textures/zoneshot/*.igb, 256x256)
                            loading    tela de loading da zona (veja o módulo Loadscreens)
                          .engb = inglês (o jogo em inglês lê esse); .xmlb = chaves de tradução; .itab = italiano
  maps/**/*.engb          saídas dos mapas: zonelinkent com nextzone (às vezes relativo, 'heli2') e description
                          ("Golden Court", "Return to Stark Tower"); entradas: playerstartent com prevzone
  data/missions/*.engb    objetivos (text, descname: "Stark Tower HUB")
  conversations/**.engb   falas que citam o lugar
  data/trivia.engb, movies/*.engb   trivia e legendas

A JANELA
  Esquerda   zonas por ato; marca quem tem ponto de extração e qual é a base (towncenter).
  Nome       escreva o nome novo. A lista "onde o nome aparece" mostra texto atual -> como fica. Clique para
             marcar/desmarcar; só o marcado muda. Saídas que levam a OUTRA zona com o mesmo nome (ex.: a Stark Tower
             do ato 5) já vêm desmarcadas. A busca é por palavra inteira ("Stark Tower" não pega "Doomstark Tower").
             "também no italiano (.itab)" troca o savename no .itab também.
  Imagem     a imagem do ponto de extração: Editar (Editor de Imagem), Trocar (PNG/JPG), Exportar. Zona sem imagem
             ganha textures/zoneshot/<zona>.igb (feita do molde de outra) e o texture no zoneinfo.
  Mapa       minimapa da zona com saídas (duplo clique abre a zona vizinha), entradas e o ponto de extração.
             Atalhos: Loadscreens (tela da zona), Trocar NPC do mapa, Texturas do mapa.
  Aplicar    grava com backup (pasta de backups do MUA Studio).

EXEMPLO TESTADO (cópia dos dados): "Stark Tower" -> "Hall of Justice"
  zoneinfo savename, objetivo "Hall of Justice HUB", saída do Atlantis 5 "Return to Hall of Justice".
  A saída do time2 para doomstark1b (outra Stark Tower) ficou como estava; "Doomstark Tower" intacto.
  Ainda não testado no jogo.

ARQUIVOS
  core.py   lógica sem interface (zonas, referências, renomear, imagem)
  ui.py     janela (usa theme.py, extras.py, automap_ui.py; não importa app.py)
