TROCAR NPC DO MAPA / MONTAR LUTAS (módulo à parte do MUA Studio)
==================================================================

Abrir:  MUA Studio > Ferramentas > "Trocar NPC do mapa (montar lutas)..."   (ou Ctrl+Shift+P e digitar "mapa")
        MUA Studio > aba NPCStat > botão "Usar em mapas..." (abre com o NPC selecionado já escolhido)
Sozinho: "Run NPC Spawner.bat" na pasta tools\MUAStudio  (python -m spawner [pasta do jogo])

Tudo mora nesta pasta (spawner\). O MUA Studio só tem o método App.npc_spawner, uma entrada no menu Ferramentas,
uma no menu Herostat / NPCStat e um botão na aba NPCStat; o módulo é importado na hora. Se a pasta faltar ou der
erro, o resto do MUA Studio continua normal. Para atualizar o módulo basta trocar esta pasta.

ABAS
  Mapa e spawners      mapas de maps/ (Ato > zona > mapa) e os spawners (monsterspawnerent) agrupados pelo NPC atual.
                       Escolha o NPC novo para um grupo ou spawners avulsos, veja a prévia e aplique.
                       "Quantidade de pontos" (experimental) duplica/remove os pontos 'inst' do spawner.
  Ver no mapa          o minimapa da fase (automaps/<mapa>.zam) com cada ponto de spawn colorido pelo NPC (legenda
                       clicável), as saídas para outros mapas (zonelinkent nextzone), as entradas (playerstartent
                       prevzone) e os discos do simulador. Duplo clique numa saída abre o mapa vizinho.
  Onde aparece um NPC  em quais mapas/spawners um NPC está (duplo clique abre o mapa com eles selecionados)
  Cenários             conjuntos de trocas salvos (vários mapas); aplica tudo de uma vez
  Histórico / desfazer cada aplicação guarda os arquivos originais; Desfazer volta o mapa como estava
  Guia                 como funciona e pontos de atenção

ARQUIVOS
  __init__.py   open_spawner(host, npc=None, map_rel=None, where=False) e VERSION
  __main__.py   modo sozinho (StandaloneHost: só proj)
  core.py       lógica sem interface: list_maps, read_map, build_plan, apply_plan, undo, history, cenários
  ui.py         janela (usa theme.py e os helpers de extras.py; não importa app.py)
  historico\    criado sozinho: uma pasta por aplicação (info.json + cópia dos arquivos de antes)
  cenarios\     criado sozinho: <nome>.json = {"name", "maps": {"act1/mandarin/mandarin1": {"assign": {...}, "counts": {...}}}}

O QUE A TROCA GRAVA (guia técnico: tools\functions\trocar_npc_spawner.md)
  maps/<mapa>.engb/.xmlb/.itab  character dos spawners escolhidos; from_enemy do tesouro ligado (monster_deathspawn)
                                ou de tesouros soltos quando todos os spawners do NPC antigo foram para o mesmo NPC
  maps/<mapa>.chrb              troca o nome antigo pelo novo se ninguém mais usa o antigo; senão acrescenta o novo
  packages/generated/maps/<mapa>.pkgb   acrescenta (sem duplicar) as entradas de
                                packages/generated/characters/<npc>_<skin>.pkgb + actorskin de leaderskin/mutantskin,
                                actoranimdb do characteranims e o powerstyle. As entradas do NPC antigo ficam.
  Os scripts .py, .boyb, .navb, .igb não mudam. Se existir um .txt ao lado de um binário gravado, ele é atualizado.
  Antes de gravar: cada XMLB gerado é relido e regravado (tem que dar idêntico); depois: relê e confere os spawners.

AVISOS DA PRÉVIA
  som: cada som citado no powerstyle/entidades do NPC é conferido no banco do mapa (<soundfile>_m.zsm / _v.zss);
       sons de poderes copiados de outro personagem (char/<outro>_m/...) aparecem à parte
  gritos de combate: char/<base>_v/iseeyou, taunt, victory, epitaph... no banco de voz do mapa (avisa se o antigo
       tinha e o novo não)
  sons dos scripts do spawner: sound("PLAY_SOUND", ...) e playBossSound(...) feitos para o NPC antigo
  arquivos do pacote que não estão no mod, vida/nível muito diferentes, voo, time, NPC sem powerstyle,
  animações EA_ chamadas pelos scripts do spawner, painscript/actscript do NPC antigo.

PODER COPIADO DEPOIS DA TROCA
  "Converter poder de herói para NPC" / "Copiar poder" põem efeitos, models e entidades no pacote do personagem
  (packages/generated/characters/<npc>_<skin>.pkgb). A troca copia esse pacote para o mapa NA HORA em que é aplicada.
  Se o NPC ganhar um poder depois, use:
    aba Mapa e spawners > "Atualizar pacote do mapa"  (NPCs selecionados; sem seleção, os que o trocador colocou aqui)
    aba Onde aparece um NPC > "Atualizar os mapas deste NPC"  (todos os mapas em que ele está)
  Os sons do poder copiado precisam estar no banco do mapa: a prévia lista os que faltam e "Onde está o som" mostra
  em que banco eles estão; copie no Editor de áudio.
