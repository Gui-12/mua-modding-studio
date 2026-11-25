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
  som (banco do mapa sem char/<sounddir>/...), arquivos do pacote que não estão no mod, vida/nível muito diferentes,
  voo, time, NPC sem powerstyle, animações EA_ chamadas pelos scripts do spawner, painscript/actscript do NPC antigo.
