EDITOR DE IMAGEM - módulo à parte do MUA Studio (pasta imagem\)

Um "Photoshop portátil" para o que o mod precisa: HUDs, ícones de poder, telas de loading e texturas.
Abre e salva .psd COM camadas (o mesmo arquivo continua abrindo no Photoshop, GIMP, Photopea e PhotoCraft).
Atualiza separado do MUA Studio: tudo mora nesta pasta. Python puro + Pillow + numpy (os mesmos da Galeria).

ONDE ABRIR
  MUA Studio > Assets > "Editor de Imagem"  (ou o card na área Assets, ou a paleta Ctrl+Shift+P)
  Botão direito num .psd/.png/.igb da árvore de arquivos > "Abrir no Editor de Imagem"
  Galeria > Skins e HUDs > "Editar HUD no Editor de Imagem..." / "Editar loading no Editor de Imagem..."
  Galeria > Ícones dos poderes > "Editar no Editor de Imagem..." (com um ícone selecionado abre só ele; sem, a folha)
  Galeria > Texturas da skin / Texturas de IGB > "Editar no Editor de Imagem..."
  Sem o MUA Studio: "Run Editor de Imagem.bat" (pode arrastar um .psd em cima)  ou  python -m imagem arquivo.psd
  Quando aberto pela Galeria aparece o botão azul "Aplicar no ..." (grava no jogo, com backup).

ABAS
  Cada documento abre numa aba (uma janela só). Abrir pela Galeria também vira aba nova; a aba com ⚑ tem o botão azul
  de gravar no jogo. Ctrl+Tab troca, Ctrl+W fecha a aba, clique do meio fecha, + cria documento novo.
  Abrir um arquivo que já está aberto só vai para a aba dele. Arquivo > Abrir aceita vários de uma vez.

MODELO DE HUD
  O modelo padrão é imagem\modelos\HUD padrão.psd (placa de metal + moldura preta, do hud2 do usuário).
  HUD > "Novo HUD (modelo padrão)" (ou Novo > HUD 256x256): abre o modelo com a camada "Retrato" vazia entre a placa e
  a moldura; cole ou insira o retrato e ajuste com Ctrl+T. Traje sem HUD aberto pela Galeria também começa daqui.
  HUD > "Montar a imagem no modelo de HUD": a imagem aberta (ex.: o HUD atual do jogo) vira o "Retrato" do modelo.
  HUD > "Escolher o modelo de HUD..." troca o modelo (fica uma cópia em imagem\modelos\).

MODELO DE ÍCONE (camada que serve de máscara)
  HUD > "Novo ícone com máscara...": cria a camada "MÁSCARA do ícone" (círculo, quadrado arredondado ou quadrado) e
  a camada "Arte" recortada nela (↳). Tudo que você cola ou insere acima entra recortado no formato; Borda opcional.
  HUD > "Pôr a camada dentro de uma máscara de ícone...": faz o mesmo com a imagem que já está aberta (ex.: ícone da Galeria).
  HUD > "Salvar como modelo..." guarda o .psd em imagem\modelos\; "Novo a partir de um modelo" abre de lá.

BANNER (ícones 12 a 15)
  Na janela de Ícones da Galeria, a última linha da folha 4x4 é o banner do personagem (256x64) e conta como uma
  imagem só: clicar em 12, 13, 14 ou 15 escolhe o "Banner"; "Trocar o banner..." e "Editar banner no Editor de Imagem..."
  gravam a faixa inteira (sem recorte em círculo). Não dá para usar o banner como ícone de poder.

O QUE TEM
  Arquivos     .psd/.psb (RGB, cinza, CMYK, indexado, Lab; 8/16/32 bits; RLE e ZIP), PNG, JPG, BMP, TGA, GIF, WEBP,
               TIFF, DDS e .igb do jogo. Salvar .psd (camadas, grupos, máscaras, modos, opacidade, visibilidade,
               máscara de recorte), exportar PNG/JPG, exportar a camada, inserir imagem como camada, recentes.
  Ferramentas  Mover (e mover só o selecionado), Seleção retangular/elíptica, Laço livre/poligonal, Varinha mágica,
               Recortar (com proporção), Conta-gotas, Pincel (dureza, opacidade, fluxo, lápis), Carimbo (Alt+clique),
               Borracha, Balde, Degradê (linear, radial, angular, refletido, losango), Texto editável (fonte, contorno,
               sombra), Formas (retângulo, arredondado, elipse, linha), Mão, Zoom.
  Camadas      nova, duplicar, excluir, renomear, arrastar para reordenar, grupos (com "Passagem"), 27 modos de
               mesclagem do Photoshop, opacidade, travar transparência, máscara de camada (pintar nela), máscara de
               recorte, via cópia/recorte, mesclar abaixo/visíveis, achatar, alinhar, ajustar à tela.
  Efeitos      sombra projetada e brilho externo (viram camada logo abaixo), contorno, sombra interna, sobreposição
               de cor, chanfro. Ficam nos pixels (o Photoshop guarda como "efeito vivo"; aqui Desfazer volta).
  Ajustes      Brilho/Contraste, Níveis, Exposição, Vibratilidade, Matiz/Saturação (com Colorir), Equilíbrio de cores,
               Misturador de canais, Corresponder cor, Mapa de degradê, Inverter, Dessaturar, Limiar, Posterizar.
               Todos respeitam a seleção; os que abrem janela têm prévia.
  Presets      a linha "Preset" no alto da janela de cada ajuste, filtro e efeito guarda os controles com um nome
               (Salvar..., Excluir). Ficam em imagem\presets.json: copie o arquivo para levar a outro computador.
  Corresponder cor   passa o tom de outra camada, outra aba ou um arquivo para a camada atual. Ajusta o tom geral: para
               mexer só numa parte, selecione antes. O preset guarda as cores da origem (não precisa mais da imagem).
  Filtros      Desfoque gaussiano/caixa/movimento, Máscara de nitidez, Mediana, Ruído, Mosaico, Relevo, Bordas.
  Imagem       Tamanho da imagem, Tamanho da tela (âncora), girar/espelhar, recortar para a seleção, aparar.
  HUD          Novo HUD a partir de um modelo .psd, recortar camada em círculo, selecionar o círculo, guia do HUD,
               prévia do recorte do cartão do personagem (mesma regra da Galeria), usar como HUD/loading de um
               personagem (escolhe personagem + traje), abrir os ícones na Galeria.
  Histórico    painel com todos os passos (clique volta), Ctrl+Z / Ctrl+Shift+Z.
  Área de transferência do Windows: copia PNG com transparência; cola imagem de qualquer programa ou arquivo copiado.
  Atalhos: os mesmos do Photoshop (Ajuda > Atalhos do teclado).

PHOTOCRAFT (editor completo)
  Botão "Abrir no PhotoCraft" (no topo, e em Arquivo): grava um .psd e abre no PhotoCraft. Quando você salva lá
  (Ctrl+S), o editor pergunta se traz as mudanças de volta (vira um passo do histórico; Ctrl+Z desfaz).
  Acha sozinho em Program Files\PhotoCraft ou Program Files\ArtCraft\PhotoCraft; senão pede o photocraft.exe
  (ou abre a página de download). "Arquivo > Trocar o PhotoCraft usado..." muda o caminho.
  Documento sem mudanças e já salvo como .psd: abre o próprio arquivo. Senão vai uma cópia em imagem	roca  (o seu arquivo nunca é sobrescrito sem você pedir).

O QUE NÃO TEM (ainda)
  Efeitos de camada "vivos", camadas de ajuste, objetos inteligentes e texto do Photoshop: um .psd que tem isso abre
  com o que já está desenhado nos pixels (aparece um aviso). Curvas, pincéis personalizados, caneta/vetores, 3D.
  O texto criado aqui é editável enquanto o editor está aberto; no .psd ele vai como pixels.

FEITO A PARTIR DE
  Especificação pública do formato PSD da Adobe. As fórmulas "iguais ao Photoshop" de Luz brilhante, Mistura sólida
  e Superexposição/Subexposição de cores e a fórmula de composição seguem o PhotoCraft (github.com/storytold/photocraft,
  crates/compose/src/psblend.rs, licença Apache-2.0 / MIT). O PhotoCraft é Rust; aqui é uma reimplementação em Python.

ARQUIVOS
  psd.py      leitor/gravador de PSD           doc.py     camadas, composição, modos de mesclagem, histórico
  ops.py      ajustes, filtros, pincel, etc.   ui.py      a janela (ferramentas, camadas, menus, atalhos)
  dialogs.py  diálogos com prévia, texto, cor  icons.py   ícones das ferramentas (desenhados, sem fonte)
  clip.py     área de transferência            jogo.py    aplicar como HUD/loading pela Galeria
  externo.py  abrir no PhotoCraft e trazer de volta
  settings.json (criado sozinho) cores, recentes, tamanho da janela e opções das ferramentas
