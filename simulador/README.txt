SIMULATIONS (missões do simulador) - módulo à parte do MUA Studio
=================================================================

Abrir:  MUA Studio > Jogo > "Simulations (missões do simulador)..."  (ou Ctrl+Shift+P e digitar "simulations")
Sozinho: "Run Simulations.bat" na pasta tools\MUAStudio  (python -m simulador [pasta do jogo])
Guia técnico: tools\functions\simulations.md

Tudo mora nesta pasta (simulador\). O MUA Studio só tem o método App.simulador e uma ação em actions.py.

LISTA
  Missões de herói (hero = X: joga com aquele herói) e de vilão (joga o time). Amarelo = herói ou chefe que não
  existe no mod (neste mod DC as 22 missões de herói originais apontam para heróis da Marvel).

ABAS
  Ficha      título, herói, arena, chefe (troca bossname + SPAWNER villain + MUSTDIE juntos), tempo, vida/dano do
             chefe, armas, pontos das medalhas; e a SITUAÇÃO (erros e avisos).
  Inimigos   SPAWNERs por slot da arena: NPC, quantidade, espera, agressão, nível e marcações (chefe, desligado,
             neutro, smart, não agarra, não morre, redução de dano). Trocar NPC de vários de uma vez, novo,
             duplicar, remover. Mostra os slots livres da arena.
  Mapa       o minimapa da arena (automaps/<zona>.zam) com cada slot: quem nasce, chefe (amarelo), aliado/neutro
             (verde), desligado (tracejado), slot livre e o início do time. Clique = seleciona na aba Inimigos;
             botão direito = "Novo spawner neste slot" / "Mover os selecionados para cá". Roda = zoom, arrastar = mover.
  Falas      conversas da missão (intro, villain, epilogue e extras em precache); "Abrir no Diálogos" abre no
             editor de roteiro (retrato e voz já usam o pacote e o banco de som da missão).
  Disco      discos de simulador nos mapas da história. "Este disco passa a liberar esta missão" (seguro) ou
             "Disco novo ao lado deste" (experimental: clona a entidade com idnum novo, 80 unidades ao lado).
  Prévia     o que vai ser gravado.
  Histórico  cada aplicação guarda os arquivos de antes; Desfazer volta e apaga os criados.

NOVA SIMULATION
  Copia uma missão parecida: COURSE com nome novo (CM<HERÓI>), pacote, lista de personagens e as conversas
  (para conversations/sim/<pasta nova>/). Depois ajuste herói, chefe e inimigos, aplique, reescreva as falas no
  Diálogos e ponha um disco.

O QUE "APLICAR E GRAVAR" GRAVA
  data/simulator.engb/.xmlb/.itab   o COURSE (o título só no .engb em missões que já existiam: o .xmlb tem
                                    chaves de tradução e o .itab é o italiano)
  packages/generated/simulations/<missão>.pkgb   acrescenta (sem duplicar) retrato do herói, pacote de cada NPC
                                    dos spawners (regra do Trocar NPC do mapa), conversas e 'characters'
  maps/sim/simchars/<missão>.chrb   refeita com os NPCs dos spawners (avisa acima de 13)
  conversations/sim/<pasta>/...     cópias (só na missão nova)

AVISOS
  herói/chefe/NPC inexistente, slot que a arena não tem, chefe sem 'villain' ou fora do MUSTDIE, mais de 13 NPCs,
  conversa ou banco de som faltando, missão sem disco, e arena com scripts feitos para outro herói
  (ex.: Omega Base_2 tem 'if hero == "Spiderman"': essas cenas não rodam com outro herói).

ARQUIVOS
  core.py   lógica sem interface (missões, arenas/slots, discos, conferência, plano, nova missão, gravar/desfazer)
  ui.py     janela (usa theme.py e helpers de extras.py; não importa app.py)
  historico\   criado sozinho
