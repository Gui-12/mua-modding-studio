DIÁLOGOS (ROTEIRO) - módulo à parte do MUA Studio
====================================================

Abrir:  MUA Studio > Jogo > "Diálogos (roteiro)..."   (ou Ctrl+Shift+P e digitar "diálogos")
        clique direito num herói/NPC > "Falas nos diálogos..." (lista só as conversas em que ele fala)
Sozinho: "Run Dialogos.bat" na pasta tools\MUAStudio  (python -m dialogos [pasta do jogo])

Tudo mora nesta pasta (dialogos\). O MUA Studio só tem o método App.dialogos e duas ações em actions.py.
Guia técnico: tools\functions\dialogos_e_sons_de_nivel.md

COMO SE ESCREVE (formato de roteiro de cinema; o botão "Como escrever" mostra isto)
  Blocos separados por uma linha em branco. No editor: fonte de máquina de escrever, NOME centralizado,
  indicação entre parênteses e fala recuadas embaixo, FIM alinhado à direita.

  CENA 1                       condição de início (startCondition); uma conversa pode ter várias
  (uma vez)

  MANDARIN                     quem fala (%Mandarin% no jogo; aparece em MAIÚSCULAS e volta à grafia
  (voz: voice/mandarin/x)      original ao salvar). Embaixo: indicações (voz, script, ao escolher...)
  Saiam do meu palácio!        e a fala

  > PLAYER                     resposta do jogador; uma só = a conversa continua embaixo, no mesmo recuo
  Viemos conversar.

  > PLAYER                     várias respostas seguidas = escolhas; o que vem depois de cada uma
  Onde está o Doom?            fica recuado 4 espaços embaixo dela

      MANDARIN
      Não sei.

      FIM

  > PLAYER
  Esquece.

      FIM

  > ...        resposta invisível (%BLANK%): só apertar para continuar
  | texto      texto livre, sem NOME (menus NEXT/BACK etc.)
  FIM          a resposta termina a conversa
  # nota       comentário (não vai para o jogo)
  Indicações: voz, script, ao escolher, condição, marca, ir para, espera, sem animação de fala, uma vez, ativar ia...

  O roteiro volta para o arquivo do jogo sem perder nada: testado nas 1252 conversas do mod (mesma árvore;
  1251 também byte a byte).

PAINÉIS
  Elenco e retratos  quem fala, qual personagem do herostat/npcstat é, e se o retrato (HUD/hud_head_<skin>) está no
                     pacote do mapa. "Trocar falante..." troca o nome em todas as falas; "Pôr retratos no mapa"
                     acrescenta os HUDs que faltam ao packages/generated/maps/<mapa>.pkgb.
                     TROCAR O FALANTE NÃO TRAZ O RETRATO SOZINHO: use "Pôr retratos no mapa".
  Voz                ouvir a voz da fala onde está o cursor, importar um .wav e tirar a voz. Voz nova de HERÓI vai para
                     o banco de voz dele (char/<base>_v/<fala> em <base>_v.zss, jeito do tutorial do MarvelMods; toca
                     com ele no time); de NPC vai para o banco de voz do mapa (<soundfile>_v.zss). Só grava em bancos
                     que fazem o caminho de volta idêntico. Áudio baixo (pico < 50%): oferece subir o volume.
  Quem chama         scripts com startConversation/startCharConversation desta conversa. Em startCharConversation
                     (genérica, herói, especial) a especial só toca com o herói no time; herói em amarelo não existe
                     no herostat do mod. "Trocar herói..." edita o script (com backup).
                     Também lista as conversas disparadas pelo próprio mapa (actscript = startConversation('...')).
                     "Versão para um herói...": copia a conversa (<id>_<herói>), liga ao mapa e troca a chamada no script
                     por isActorOnTeam("<herói>") + if/else (como no tutorial; mostra antes/depois, com backup).
  Regras dos tutoriais: tools/functions/regras_marvelmods_npc_e_conversas.md

NOVA CONVERSA
  Cria conversations/<mapa>/<nome>.engb (+ .xmlb e .itab iguais), põe 'precache type=conversation' no
  .engb/.xmlb/.itab do mapa e 'xml conversations/...' no pacote do mapa. Falta só um script chamar:
  startConversation("<id>")  (o editor copia essa linha).

O QUE É GRAVADO
  Salvar: conversations/<id>.engb (o texto em inglês). O .itab (italiano) só com a caixinha marcada.
  O .xmlb das conversas do jogo só tem chaves de tradução (@AUTOGEN...@) e não é mexido.
  Tudo vai antes para a pasta de backups do MUA Studio.

ARQUIVOS
  roteiro.py  conversa <-> texto de roteiro (format_script / parse_script), speakers, rename_speaker
  core.py     arquivos, mapa da conversa, elenco/HUD, voz, scripts que chamam, conversa nova, conferência
  ui.py       janela (usa theme.py e helpers de extras.py; não importa app.py)
