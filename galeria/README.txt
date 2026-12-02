GALERIA - skins, HUDs, roster visual e instalar personagens (módulo à parte do MUA Studio)

Funções portadas e adaptadas do Folv's MUA Mod Manager 2.0 (código-fonte do Folv / XLC-OR).
Créditos da ideia e das regras de leitura de IGB: Folv. Este módulo é uma reimplementação em Python.

ONDE FICA NO MUA STUDIO (nenhuma mudança de layout, só menus)
  Ferramentas > Skins e HUDs do personagem / Roster visual / Instalar personagem / Visualizador de IGB
  Botão "Herostat / NPCStat" > Roster visual / Instalar personagem
  Botão direito num personagem do jogo > Skins e HUDs / Verificar arquivos do personagem
  Duplo clique (ou botão direito) num model .igb da árvore > abre no Visualizador de IGB

O QUE FAZ
  Visualizador de IGB   lê skins, mannequins, acessórios e HUDs (IGB 4 a 9 do PC) sem o Insight:
                        modelo 3D com textura (arraste gira, botão direito inclina, roda dá zoom),
                        liga/desliga partes (ex.: a capa de planar "glide"), aba com as imagens embutidas.
  Todas as categorias   Skins e HUDs, Verificar e Ícones abrem qualquer personagem que o MUA Studio conhece: heróis e NPCs
                        do jogo, outros jogos carregados, avulsos e criados (a lista tem busca). Cada um grava na ficha
                        dele: herostat, npcstat, ou o herostat do mod (.txt ou .xml, com .bak do original). Avulso sem
                        herostat (deduzido dos pacotes) permite trocar skin/HUD/texturas, mas não renomear/adicionar trajes.
  Skins e HUDs          lista os trajes; mostra a skin em 3D, o HUD como aparece no cartão e a tela de loading.
                        Renomear traje (nome que aparece no jogo), Trocar skin (.igb; o nome interno é ajustado
                        para o número do traje), Trocar HUD (PNG/JPG vira o HUD atual com a imagem nova, ou um
                        HUD .igb pronto), Adicionar traje (copia os pacotes de um traje modelo com número novo),
                        Guarda-roupa (tira um traje do herostat guardando cópia e devolve depois), Ver mannequin.
  Testar golpe          ambiente de teste: escolha o personagem, o traje e um poder (ou qualquer FightMove) e ele é
                        executado como no jogo: a animação toca, cada trigger dispara no tempo dele (fração da animação;
                        -1 = o golpe todo) herdando dos eventos (data/shared_event_templates, 'event' e triggers com nome
                        do powerstyle), e os chains levam ao próximo golpe ("Segurar o botão" escolhe o samepowerhold).
                        Mostra efeitos (effects/*.xmlb simulados: sprites, nuvens, anéis, rastros, raios, luz, tremor,
                        flash), raios do beambolt até o alcance, projéteis, área de dano (alcance/arco) e toca os sons
                        dos bancos do jogo. A lista à direita mostra cada evento; duplo clique vai até ele.
                        Também em: botão direito num FightMove no editor > "Executar o FightMove".
                        É uma aproximação: forma, tempo e cores batem; shaders, física e alvos não.
  Animações             em Skins e HUDs a vista 3D toca as animações do personagem (conjuntos actors/<set>.igb do
                        herostat e dos pacotes, inclusive o _4_combat): escolha a animação (power_N mostra o nome do
                        poder que a usa), Tocar/Pausar, linha do tempo, velocidade, Repetir e "Parado no lugar".
                        No Visualizador de IGB, abra uma skin e use "Animações de..." para escolher o conjunto.
                        As animações Enbaya são lidas por enbaya.py (port do enbrip, de korenkonder, licença MIT).
  Excluir partes        desmarque partes na vista 3D e use "Excluir partes desmarcadas": só a malha delas sai da
                        lista de desenho (ossos e animação ficam). No pacote de skins vale só para o que for importado;
                        no Visualizador de IGB salva uma cópia. A barra de partes rola para o lado quando não cabe.
  Texturas de IGB       qualquer .igb (acessório/BoltOn, model, mannequin, efeito): exportar PNG e carregar por cima.
                        Em Skins e HUDs > "Modelos e acessórios...", no Visualizador de IGB > "Editar texturas..." e no
                        botão direito de um model .igb na árvore. Modelos ficam como o modelo usa; imagens soltas/HUD são
                        viradas para ficar em pé. Fora das pastas conhecidas guarda .bak ao lado.
  Prévia no Mixer       Mixer de animações > "Visualizar" (ou duplo clique na animação): toca no corpo do dono do set ou do
                        personagem do outro lado (mostra quantas trilhas casam com os ossos dele).
  Texturas da skin      exporta as texturas embutidas da skin em PNG e carrega a versão editada por cima
                        (mesmo tamanho e formato, mipmaps refeitos, com backup).
  Pacote de skins       pasta ou .zip com skins (de um ou vários personagens): escolhe uma ou várias, vê em 3D,
                        e adiciona como trajes novos (só skin + HUD, e o mannequin se marcar; poderes do pacote não).
  Tela de loading       aparece em Skins e HUDs (duplo clique abre grande); "Trocar tela de loading" grava
                        textures/loading/<skin>.igb no mesmo formato (cria a partir de outra se o traje não tiver).
  Ícones dos poderes    folha textures/ui/<nome>_icons.igb em grade de 64px, com quem usa cada ícone (talento/move);
                        troca um ícone (recorte em círculo opcional) ou a folha inteira; salva a folha como PNG.
  Roster visual         os lugares do menu (team_back) com o HUD de cada um. Disposição "Como no menu" (padrão): cada
                        retrato na posição da tela do menu do 50 Roster Hack (mapa Menu Locations; número = menulocation),
                        metade esquerda e direita; o do mouse e o escolhido crescem. "Grade" = ordem do seletor de 50/80.
                        Arraste para trocar de lugar; Mandar para o banco (passa o papel de time inicial no
                        charinfo); Colocar do banco; personagens no herostat sem lugar no palco aparecem no banco.
  Palco do menu         prévia 3D do palco de seleção: o mannequin de cada personagem (<número>01.igb) no pad dele,
                        com as posições e a câmera do cenário ui/menus/mlm_team_back.igb (nós padNN_model, cam_team).
                        Clique no personagem ou na lista para escolher (fica sincronizado com o Roster visual, botão
                        "Ver no palco 3D"); "Aproximar do escolhido" mostra de perto; números dos lugares no chão.
                        O primeiro carregamento lê todos os mannequins (alguns segundos); depois fica em cache.
  Criar mannequin       (Skins e HUDs > "Criar mannequin (pose)...", ou Visual no menu do personagem) escolhe o traje,
                        a animação e o quadro (pause e arraste a linha do tempo; começa no menu_idle), vira o personagem
                        (giro livre ou de 15/45 graus; "Olhar para a frente do jogo (+X)" vira a pose para +X, o lado
                        para onde olham os mannequins originais e os personagens nas animações; a skin parada olha
                        para -Y) e grava a pose direto nos vértices e normais de uma cópia da skin. O esqueleto fica na
                        pose de repouso, que não mexe em nada. "Tamanho" multiplica a malha: o mannequin não usa o
                        scale_factor do herostat (o Coisa original é 1,47x a skin dele); começa no scale_factor do
                        personagem e mostra a altura (um humano original tem ~71).
                        "Comparar com" põe o mannequin de outro personagem (ou qualquer .igb) ao lado, no mesmo
                        chão, para comparar o tamanho; não entra no arquivo gravado.
                        "Espelhar" (na barra da animação, logo depois de Tocar, e no painel do Criar mannequin; vale em toda prévia e também tocando) troca esquerda e direita da pose: cada
                        osso recebe o movimento do osso do outro lado, refletido; a textura não vira (o S continua S).
                        "Boltons (armas)..." lista o que o personagem prende em ossos (bloco bolton do herostat e
                        eventos/golpes do powerstyle com bolt + model) e as peças marcadas entram no mannequin: presas
                        no osso na pose escolhida, com o mesmo giro/tamanho/espelho, gravadas como malhas paradas
                        dentro do mesmo .igb (como os mannequins originais, que já vêm com as armas).
                        "Mover X/Y/Z" desloca o mannequin (e os boltons) depois do giro e do tamanho. A prévia tem
                        "Grade e régua": chão em grade de 10 em 10 com a origem (onde o jogo põe o mannequin), eixo
                        +X (frente) em vermelho, Y em verde e régua de altura com a marca 71 (humano original); o
                        enquadramento fica fixo em volta da origem para mover e mudar de tamanho aparecerem.
                        Alças no pé do boneco (com a grade ligada): arraste a seta X (vermelha), Y (verde) ou Z (azul)
                        para mover naquele eixo, o quadrado amarelo para mover no chão e o anel roxo para girar; os
                        campos Mover e o giro acompanham (meio em meio, grau em grau). Fora das alças, arrastar
                        continua girando a câmera.
                        "Importar .igb..." põe qualquer arquivo no lugar do corpo, com a mesma prévia (grade, régua,
                        alças, comparar): uma skin (pose, boltons, tudo) ou um mannequin pronto. Mannequin com
                        esqueleto começa na pose gravada nele e sem "Olhar para a frente" (já está virado); sem
                        esqueleto (como os do jogo original) é malha parada: só tamanho, giro e posição. Boltons também
                        de qualquer .igb ("Adicionar arquivo...", escolhendo o osso). No Visualizador de IGB,
                        "Criar mannequin..." abre a ferramenta com a skin aberta, sem precisar do personagem
                        instalado (animações: <número sem os 2 últimos>_*.igb da mesma pasta, ou "Mais animações").
  Tamanho e posição     (Visualizador de IGB) qualquer .igb: tamanho, giro e posição gravados nos vértices; numa skin
                        só o tamanho, com o esqueleto junto. Atenção: as animações põem o quadril (Bip01) na altura
                        original, então skin maior pode afundar os pés e menor flutuar; para o personagem no jogo o
                        normal é o scale_factor do herostat. Prévia, salvar cópia ou sobrescrever com backup.
                        Mannequin atual (ui/models/mannequin, mesmo os que são cópia da skin com esqueleto): marca
                        sozinho "É um mannequin" e libera tamanho, giro e posição sem mexer no esqueleto. Grava em ui/models/mannequin/<número>01.igb (um por
                        personagem, com backup) ou exporta. "Como a câmera do menu vê" usa a câmera cam_team e o pad.
                        Malhas rígidas presas a ossos (marcadores pequenos) não são mexidas. Ainda não conferido no jogo.
  Instalar personagem   pasta do mod ou .zip: acha o herostat do personagem, copia só os arquivos de personagem
                        (mesmo filtro do Folv), avisa número de skin repetido e arquivos de outros personagens,
                        e coloca no lugar escolhido. Backup de tudo que for substituído.
  Verificar arquivos    confere herostat, skins, HUDs, pacotes, talentos, powerstyle, acessórios e referências
                        dos pacotes (só arquivos; não roda o jogo).

ONDE GRAVA
  Tudo com backup em tools/MUAStudio/backups/<sessão>/ (o mesmo do resto do MUA Studio).
  Banco: tools/MUAStudio/herostat_guardados (o mesmo do "Tirar" do editor de herostat).
  Guarda-roupa: tools/MUAStudio/galeria/guarda_roupa/<personagem>/.

PRECISA DE
  Pillow e numpy (o "Install dependencies.bat" instala se faltar).

ARQUIVOS
  enbaya.py  decodificador das animações comprimidas (Enbaya), port do enbrip (MIT)
  anim.py    esqueleto, animações e deformação da skin (pré-visualização)
  moves.py   executor de golpes (FightMove, triggers, herança de eventos, chains)
  fx.py      simulação dos efeitos (partículas) e desenho por cima do quadro
  igbwrite.py   acrescentar objetos a um IGB (v4 a v8) clonando os do próprio arquivo (bolton no mannequin)
  mannequin.py  gravar uma pose (quadro de animação + giro) nos vértices da skin; mannequin_ui.py = janela
  stage.py   palco do menu: posições dos pads (mlm_team_back.igb) e montagem dos mannequins
  scene.py   junta golpe + animação + efeitos + raios/projéteis/dano + sons
  igb.py     leitura de IGB (modelo, imagens, HUD), troca de imagem do HUD, nomes internos (igSkin)
  render.py  desenho 3D (PIL + numpy)
  core.py    trajes, HUD, roster, banco, guarda-roupa, instalar, verificar (sem interface)
  ui.py      janelas
