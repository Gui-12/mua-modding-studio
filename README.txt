MUA STUDIO  v2.3.0
================
IDE desktop para editar os arquivos de personagem do Marvel Ultimate Alliance (mod DC).
Abre os binarios do jogo (.engb / .xmlb / .pkgb) direto como texto, valida a sintaxe,
compila ao salvar (sempre com backup) e automatiza o trabalho repetitivo de mod:
copiar poderes entre personagens, clonar personagens, editar herostat/npcstat, etc.

Idioma: Portugues (Brasil) e o oficial. English esta disponivel no menu "Idioma"
(vale depois de reiniciar o app).


O QUE E PRECISO PARA RODAR
--------------------------
- Windows 10/11 (usa fontes Segoe e a barra de titulo escura do Windows).
- Python 3.10 ou mais novo, COM tkinter. (Testado no Python 3.13.)
- CustomTkinter (visual) ja vem embutido em vendor/pylibs. Galeria, Editor de Imagem e
  Loadscreens usam Pillow e numpy ("Install dependencies.bat" instala).

Instalar as dependencias:
  Duplo clique em  "Install dependencies.bat"
  Ele confere se existe Python 3.10+ com tkinter; se nao existir, instala o Python 3.13
  pelo winget. Sem winget, instale em https://www.python.org/downloads/ e marque
  "tcl/tk and IDLE" e "Add python.exe to PATH".
  Depois de instalar, abra um terminal NOVO (para o PATH atualizar).


ONDE A PASTA DEVE FICAR
-----------------------
O app deve ficar dentro da pasta do mod/jogo, assim:

  <pasta do jogo/mod>\
      data\  packages\  actors\  effects\  sounds\ ...     (arquivos do jogo/mod)
      tools\
          MUAStudio\               <- esta pasta (app.py, README.txt...)
              vendor\animation_tools\bin\   (ferramentas de animacao, ja incluidas)

- Ao abrir, ele sobe pelas pastas ate achar a que contem "data" e "packages". Se nao achar,
  pergunta qual e a pasta do jogo.
- As ferramentas de animacao (animationProducer.exe e sgOptimizer.exe) vao junto em
  vendor\animation_tools\bin\. O app usa essa copia; se ela faltar, procura em
  <jogo>\tools\*\bin.
  Elas so sao necessarias para o Mixer de animacoes e para importar animacoes
  ao copiar poderes. Sem ela o resto funciona e o app avisa quando a ferramenta faria falta.


COMO ABRIR
----------
  Duplo clique em  "Run MUA Studio.bat"   (ou em "tools\MUA Studio.bat", se existir)
  ou, no terminal:  python app.py


COMO USAR (resumo)
------------------
- Lista da esquerda: personagens do herostat e abas Criados / Avulsos / Outro jogo / Arquivos.
  Duplo clique abre o arquivo; botao direito no personagem/poder mostra as acoes.
- Editor: abre o binario como texto. Ctrl+S valida e compila. Problemas aparecem na aba
  "Problemas"; F12 ou Ctrl+clique vai para a definicao; Ctrl+F localiza; Ctrl+K edita cor.
- Copiar poder (Ctrl+T): escolhe origem, poder e destino; mostra uma previa do que sera
  gravado e so grava ao clicar em Aplicar. Pode copiar efeitos, sons e animacoes.
- Converter poder de heroi para NPC, Clonar personagem / criar novo mod, Compilar personagem
  (exporta para uma pasta), Mixer de animacoes, Editar Herostat/NPCStat: menus "Ferramentas"
  e a barra de botoes.
- Outros jogos / personagens avulsos: Arquivo > Carregar pasta de outro jogo... /
  Adicionar personagem avulso...
- Criar personagem do zero (v1.1): Ferramentas > Criar personagem do zero (assistente)...
  ou "Run Character Creator.bat". Assistente em etapas (base, identidade, skins/HUD, menu,
  atributos, poderes), aba Editar poderes, visualizador no Insight e FAQ. Detalhes em
  creator\README.txt.


BACKUPS E CONFIGURACAO
----------------------
- Toda gravacao guarda o original em  backups\<sessao>\  (menu Ferramentas > Abrir pasta de backups).
- settings.json (criado ao usar): pastas extras carregadas e idioma. Pode apagar sem medo.
- criados\ e herostat_guardados\: personagens criados/retirados do herostat que o app guarda.


ARQUIVOS DO PROJETO
-------------------
app.py        janela principal e editor            theme.py    cores, fontes e widgets
extras.py     herostat/npcstat, mixer, clonar      xmlb.py     leitor/compilador do formato XMLB
project.py    leitura de personagens e pastas      transfer.py logica de copiar/converter poderes
ops.py        remover/exportar/clonar              anims.py    animacoes (animationProducer)
zsnd.py       bancos de som (ZSNDPC)               i18n.py / lang_en.py   idiomas
audio_ui.py   editor de audio                      creator\    criador de personagem (modulo a parte)

Para adicionar uma traducao: escreva o texto em portugues no codigo e a versao em ingles
em lang_en.py (o que nao estiver la continua em portugues).


NOVIDADES 2.3.0
---------------
- Conversor (modulo novo): modelos de DCUO, Injustice 2 Mobile, DC Unchained, Justice
  League Superhero, Marvel Future Fight, DC Legends, XPS e outros viram skins do MUA;
  animacoes FBX e .kf do Freedom Force; ajuste de pesos e boltons.
  Grava o .igb com o addon mua_igb, do UltraMegaMagnus (ja vem junto).
- Logo do menu (modulo novo): troca o logo do menu principal por qualquer imagem.
- Interface nova: modulos em abas, ao lado ou em janela; ficha com skin 3D, HUD e animacao.
- Backups e restauracao, assistente de primeiro uso, registro de erros, verificar instalacao.
- Animacoes: mixer, visualizador e editor na mesma janela; velocidade no chao.
- Testador de golpes em abas, copiar e colar eventos, excluir efeitos sem uso.
- Mapa UV, transparencia de modelos, editor de imagem com presets e Corresponder cor.
- Bancos de reserva de sons; mapa do Simulations gira e inclina.
Detalhes no README.md.

NOVIDADES 2.2.2
---------------
- Corrigido: mannequin invisivel no jogo quando a skin nao tem cena (igSceneInfo);
  a cena agora e criada ao gravar. Para consertar um antigo, gere-o de novo.
- Aviso em Problemas: trigger de arma sem "name = bolton" (arma nao aparece).
- Editor de animacao: importar animacao solta (.igb). Mixer: carregar conjunto de
  qualquer pasta. Editor de trigger: blocos prontos.


NOVIDADES 2.2.1 (criador de mannequin)
--------------------------------------
- Armas/acessorios (boltons) gravados dentro do mannequin, na pose (confirmado no jogo).
- Ajuste de cada arma (tamanho, giro, posicao) por numeros ou na previa, salvo por
  personagem; presets de arma e presets de pose para usar em outros personagens.
- Mexer os ossos (avancado) clicando nas juntas; "parado no lugar" no animado;
  olhar para a frente, pes no chao, espelhar, gravar animado.


NOVIDADES 2.2
-------------
- Visualizador 3D pela placa de video (OpenGL do Windows, nada para instalar): mais
  bonito e fluido; sem OpenGL volta para a CPU.
- Editor de animacao (cortar, velocidade, loop, espelhar, girar) e linha do tempo no
  Move tester com edicao dos triggers.
- Mixer de som melhorado, remover efeitos de um poder, melhorias na copia de poder.
- Exportacao: trazer personagem de outra pasta para o jogo, com backup.
- Modulos novos: Musicas, Videos, Texturas de mapa, arenas e objetivos no Simulations.
- Varios ajustes visuais.


NOVIDADES 2.1
-------------
- Trocar nome interno do personagem e trocar numero das skins (atualiza skins, HUDs,
  loading, mannequin e pacotes); criador de mannequin; modulo Lugares.
- Compilar: LEIAME editavel com descricao automatica dos poderes, compilar so os
  alterados, escolher as pastas; models dentro dos efeitos (modelname) vao junto.
- Poderes: renomear e editar descricao na ficha (F2); copiar poder leva beameffect e
  outros efeitos, models de bolton e boltons animados para os pacotes.


NOVIDADES 2.0
-------------
Modulos novos: Simulations, Dialogos (roteiro), Loadscreens, Editor de Imagem,
Catalogo de poderes e Automap. Cada um roda sozinho pelo seu "Run ... .bat".

OBSERVACOES
- O Editor de Imagem nao e perfeito, e uma versao bem simplificada. Para algo mais
  complexo, edite no Photoshop ou similar e carregue a imagem.
- As partes que envolvem NPC e afins sao bem experimentais. Foram testadas trocando
  poderes, reescrevendo dialogos e trocando o chefe na simulacao, mas podem haver bugs.


CREDITOS
--------
- nikita488        ferramentas de animacao do MUA (Animation Creation Tool e version hack do Alchemy)
- ak2yny           Animation Creation Tool do MUA, ferramentas e pesquisa da comunidade
- UltraMegaMagnus  autor do addon de Blender mua_igb (pasta mua_igb), que grava os .igb do Conversor;
                   conhecimento e contribuicoes compartilhados com a comunidade
- Folv             Folv's MUA Mod Manager 2.0 (o modulo Galeria adapta as ideias e as regras de IGB)
- Pessoal do ArtCraft  pelo trabalho e pelas ferramentas para a comunidade
- Outsider e JZS   pelos tutoriais
Obrigado tambem a Vicarious Visions, defogexa e a comunidade MarvelMods.com.
