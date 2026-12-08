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
  Objetivo   o que a missão pede (chefe, proteger, desarmar, N inimigos, placar por script...) e a explicação de
             como ela funciona; a tabela das regras presas a um herói ou vilão nos scripts da arena (verde = vale
             nesta missão, amarelo = personagem que não existe no mod; duplo clique abre o script).
             "Regras de X passam a valer para Y": troca o nome nas comparações dos scripts e copia as entidades
             Xroom/Xscript como Yroom/Yscript. "Quem fala: X vira Y": troca nas conversas (e tira a voz antiga).
             Use sempre que trocar o herói ou o chefe (ex.: Capitão América -> Batman: sem isso as bombas somem).
  Catálogo   todas as missões agrupadas por objetivo, com a explicação; duplo clique abre; "Criar parecida".
             Documento: tools/functions/objetivos_simulations.md
  Inimigos e mapa   mesma tela: o minimapa da arena (automaps/<zona>.zam) em cima, a tabela de inimigos embaixo
             e a lista de personagens à direita.
             - Escolha um personagem na lista e clique no mapa: num ponto numerado (slot) ou no chão (cria um
               ponto novo ali). "move os selecionados" leva os inimigos marcados na tabela para onde clicar.
             - Arraste um ponto (ou o triângulo azul do início do time) para mudar o lugar.
             - Botão direito: colocar/mover para cá, ponto vazio, "o time começa aqui", apagar ponto.
             - Cores: chefe (amarelo), inimigo (vermelho), neutro (verde), desligado (tracejado), slot livre.
             - Campos do selecionado: slot, quantidade, espera, agressão, nível e marcações (chefe, desligado,
               neutro, smart, não agarra, não morre, redução de dano). Trocar pelo escolhido, duplicar, remover.
             - Pontos novos/movidos vão para o mapa da arena (maps/sim/<arena>.engb/.xmlb/.itab) ao aplicar.
               Se outra missão usa o mesmo slot da mesma arena, o módulo pergunta antes de mover.
             - "Texturas do mapa...": as texturas embutidas no .igb do mapa (ver, filtrar por cor/relevo/brilho/luz,
               exportar, editar no Editor de Imagem, carregar por cima). Também no Trocar NPC e em Lugares.
             - "▶/◀ lista" no topo esconde a lista de missões para o mapa ficar maior.
  Falas      conversas da missão (intro, villain, epilogue e extras em precache); "Abrir no Diálogos" abre no
             editor de roteiro (retrato e voz já usam o pacote e o banco de som da missão).
  Disco      discos de simulador nos mapas da história. "Este disco passa a liberar esta missão" (seguro) ou
             "Disco novo ao lado deste" (experimental: clona a entidade com idnum novo, 80 unidades ao lado).
  Prévia     o que vai ser gravado.
  Histórico  cada aplicação guarda os arquivos de antes; Desfazer volta e apaga os criados.

NOVA SIMULATION
  Copia uma missão parecida: COURSE com nome novo (CM<HERÓI>), pacote, lista de personagens e as conversas
  (para conversations/sim/<pasta nova>/). Escolha a arena ali mesmo (a da missão copiada, outra arena, ou
  "Outro mapa (qualquer um com minimapa)"). Depois ajuste herói, chefe e inimigos, aplique, reescreva as falas no
  Diálogos e ponha um disco.

ARENA NOVA A PARTIR DE QUALQUER MAPA  (Ficha ou Inimigos e mapa > "Arena nova a partir de um mapa...")
  Todo mapa com minimapa serve (87 neste mod: os 5 atos e as arenas do simulador). O diálogo mostra o minimapa com
  os slots que vão ser criados. Ao aplicar a missão, o módulo:
    copia   maps/<mapa>.igb/.navb/.boyb/.shd -> maps/sim/sim_<nome>.*, o minimapa -> automaps/sim/sim_<nome>.zam,
            actors/zone_<mapa>.igb -> actors/zone_sim_<nome>.igb (os binários não guardam o nome do mapa)
    cria    maps/sim/sim_<nome>.engb/.xmlb/.itab sem as coisas da história: spawners, saídas (zonelinkent), discos e
            pontos de save (rememberent), gatilhos de script, interações, baús, conversas/scripts em precache,
            ligações de script das entidades, startblack/combatlocked/nosave/zonescript do mundo e as chegadas
            de outras zonas. Cada lugar de inimigo da história vira um slot; fica um início do time.
            maps/sim/sim_<nome>.chrb (vazia), packages/generated/maps/sim/sim_<nome>.pkgb (o do mapa, sem
            scripts/conversas/retratos, apontando para o nome novo) e o ARENA no data/simulator.
  Uma arena nova por vez (até aplicar). Tudo vai para o Histórico: Desfazer apaga o que foi criado.
  Portas/elevadores que só abriam por script ficam fechados: ponha os pontos na área aberta. TESTE NO JOGO.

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
  objetivos.py  objetivo de cada missão, catálogo, regras presas a personagens nos scripts e a troca delas
  arena.py  arena nova a partir de um mapa (tirar a história, slots dos spawners), pontos: criar/mover/apagar
  ui.py     janela (usa theme.py e helpers de extras.py; não importa app.py)
  historico\   criado sozinho
