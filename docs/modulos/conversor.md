# Conversor (`conversor/`)

Modelos de outros jogos viram skins do MUA; FBX com Biped e KF do Freedom Force viram animação; ajuste de pesos com seleção de vértices.
`conversor.open_conversor(host, aba=None, skin=None)`; sozinho: `python -m conversor` / `Run Conversor.bat`.

| Arquivo | Papel |
|---|---|
| `core.py` | `PERFIS` (jogos), `abrir`, `converter` → `{'': Resultado, '_armas': Resultado}`, `conferir`, `gravar`, `exemplos`, `aplicar_receita` |
| `modelo.py` | `Modelo` e `Peca`: o que todo leitor devolve (juntas com nomes do DCUO, pesos, UV, peças com textura e papel) |
| `leitores.py`, `leitor_bip.py` | PSK, XPS e FBX por nomes; FBX Biped do Unchained e da Liga (capa e armas pelas animações) |
| `texturas.py` | escolha da textura pela costura do UV, máscaras, clareamento do DC Legends |
| `motor.py` | leva o modelo para o esqueleto do molde e grava o IGB |
| `moldes.py`, `moldes/*.json` | esqueletos base (só números, sem as skins), os do usuário e o padrão por tipo de corpo |
| `ajustes/*.json` | correções por personagem, achadas ao converter os dois jogos inteiros |
| `animacoes.py` | `Clipes(arquivo, perfil)`, `sugestao()`, `montar`, `converter` (soltas + conjunto) |
| `mff.py` | Marvel Future Fight: `ClipesMff`, que `Clipes(arquivo, "mff")` devolve sozinho. Mãos nos limites do jogo (duas juntas, um osso só, ossos sem nome de Biped), mão recolhida em canhão, corpo longe do centro, nomes dos clipes e sugestão. `preparar_modelo` liga cada arma (malha sem peso) ao osso vazio que está no mesmo lugar em repouso |
| `previa.py` | `Previa(modelo)`: as peças do arquivo antes de converter; `atualiza(destacar)` devolve as que devem sumir. A aba Modelo troca para ela ao ligar, desligar ou escolher uma peça (`AbaModelo.vista`) |
| `leitor_kf.py` | Freedom Force: `ler(kf ou nif)` devolve o mesmo dicionário que o Blender devolve para um FBX (ossos, repouso, poses) + `marcas`; sem Blender |
| `pes.py` | `prende`: trava no chão o pé apoiado e recalcula a perna com a medida das skins do jogo (`Clipes.prender`, ligado de fábrica) |
| `animacoes.py` (`_mitene`, `_maos`) | mão com um osso só para os quatro dedos: em vez de copiar o giro (virava os dedos para trás), vai do repouso ao punho de `moldes/animacao.json` (`punho`) conforme o quanto o dedo original dobra |
| `pesos.py` | `Skin(dados)`: `definir`, `somar`, `colar`, `passar`, `suavizar`, `espelhar`, `desfazer`, `salvar`; pincelada = `comecar`/`pincelar`/`terminar` |
| `selecao.py` | seleção de vértices sem tkinter: regiões na tela, o que está na frente, crescer/encolher, peça solta, borda suave, outro lado |
| `vista_pesos.py` | `VistaPesos(ModelView)`: ferramentas do mouse (padrão do 3ds Max), vértices desenhados por cima, círculo do pincel |
| `dependencias.py`, `blender/*.py` | acha o addon `mua_igb` e o Blender; scripts que rodam dentro dele |
| `ui_blender.py`, `blender/teste.py` | janela Integração com o Blender: fluxograma, onde estão o Blender e o addon, teste de verdade; abre sozinha na 1ª vez do Studio e enquanto faltar algo (`settings.json` › `blender_guia_visto`/`blender_guia_nunca`) |
| `exemplos.json` | conversões prontas; as pastas ficam em `settings.json` › `exemplos` |
| `esqueleto.py` | esqueleto desconhecido (ou nenhum): `sugerir` pelos nomes, `espelhar`, `faltam`, `montar` (cria as juntas e desfaz a pose do arquivo) |
| `ligacoes.py`, `ui_ossos.py` | janela Ligar ossos: em que osso do MUA fica cada osso do arquivo; templates salvos em `settings.json` › `bases_ossos` |
| `bolton.py`, `ui_bolton.py`, `blender/peca.py` | aba Boltons: mover/girar/redimensionar boltons prontos e criar um novo no lugar de outro |
| `ui.py`, `ui_anim.py`, `ui_pesos.py` | janela e abas |

Fatos:
- O addon `mua_igb` (0.7.34, autor: UltraMegaMagnus) vem na raiz do Studio, em `mua_igb/`, sem a pasta `validation`. Ordem: pasta escolhida, a do Studio, a do Blender.
  Para atualizar, troque o conteúdo dessa pasta.
- Blender mínimo: 4.5 (é quando surgiu o `wm.fbx_import` que os scripts usam). Testado no 5.3.
- Alfa no XPS: `leitores._alfa_do_grupo` usa o número do grupo de material no nome da peça (`XPS_COM_ALFA`) e o alfa só onde a malha passa.
- `Opcoes.perna` é distância (quanto a sola desce), não porcentagem.
- Freedom Force: o `.kf` só tem os movimentos, o esqueleto está no `character.nif` (mesma pasta ou `skins/*`). Versões 4.0.0.2 e 10.1.0.0.
  Na 10.1.0.0 os blocos não têm tamanho: `Nif._ler2` procura o próximo nó válido, e recusar um nó bom desloca todos os seguintes
  (já aconteceu com escala 0 e com nome terminado em tab). Conferido em 63 personagens.
- As marcas do `.kf` dão o instante do golpe (`contact`, vira os 36% nos golpes básicos) e o da saída do projétil (`leave_hand`, mostrado na aba).
  A velocidade do pé apoiado (`Clipes._passo`) acerta o ritmo de andar e correr com a velocidade do jogo.
- `core.COM_ANIMACAO` = perfis da aba Animações; `core.PERFIS` continua sendo só o que abre modelo.
- Pesos são gravados no lugar; só quando um ponto passa a usar um osso fora da paleta da parte é que a paleta cresce, em bloco novo.
- Loop: `animacoes.repete(nome)` é só o padrão; a pessoa muda na aba (coluna Repete ou a caixa) e isso vai em `itens = [(nome, clipes, repete)]`.
- Andar/correr precisam da faixa `Motion` com velocidade e tipo 999, senão o personagem corre parado.
- `settings.json` da pasta é pessoal e está no `.gitignore`.
- Seleção de pesos funciona em qualquer pose: `VistaPesos.posicoes()` usa o modelo já deformado que está na tela. Tocando, o clique pausa.
- `AbaPesos.dura` = vértices marcados; `sel` = força de 0 a 1 (com a borda suave). O desfazer da aba guarda pesos e seleção na ordem.
- Ao tirar peso de um ponto que só tem um osso, quem recebe é o osso pai (`Skin._reserva`).
- Atalhos: Q seleciona/troca a forma, B pincel, G gira, 1 vértice, 5 peça, Z aproxima, V vértices, [ ] tamanho, + - peso, Ctrl + A/D/I/Z/C/V,
  Ctrl + Page Up/Down cresce/encolhe. Mouse: Ctrl soma, Alt ou Shift tira, botão do meio move, Alt + meio ou botão direito gira.
- `Modelo.PO` guarda o peso por osso do arquivo; `ligar_ossos()` aplica `Modelo.mapa` criando juntas "=Bip01 ...", que o motor não redistribui
  (sem mapa, o resultado é idêntico). Capa sem ossos próprios (DCUO) prende-se pela peça: "Presa a um osso".
- Nenhum modelo é recusado pelos ossos: os leitores levantam `SemTemplate`, `core.abrir` devolve o modelo com `generico = True` e a tela abre Ligar
  ossos. `Modelo.mapa` passa a ser o esqueleto inteiro; `ligacoes.reconhecer(completos=True)` aplica sozinho o template salvo que servir.
- `esqueleto.montar` calcula o que ninguém ligou pela proporção do molde. Cotovelo e joelho dobrados dizem o giro do membro (no jogo dobram para -Y do osso).
- Ligado à mão no tronco sem ser da coluna (capa) fica só naquele osso; a coluna continua dividida pela altura, como nos jogos conhecidos.
- Sem esqueleto: ossos no tamanho do corpo e pesos pela distância, só para começar. Peça sem textura sai cinza.
- `bolton.mover(dados, M)` muda só a cena: multiplica a matriz dos `igTransform` logo abaixo da raiz, ou cria um por cima quando a malha não tem
  (sem nenhum `igTransform` no arquivo, grava nos vértices). Depois relê e confere. Recusa raiz animada e `igActor` sem `igTransform` no arquivo.
- Criatura de Spine2/Pelvis: cima +X, frente +Y. Solta no mundo: cima +Z, frente +X (`OSSO_PARA_MUNDO`); `soltar()` põe os pés ou o centro no zero.
- `bolton.criar()` leva os pontos de efeito do exemplo; o encaixe (`encaixar`) compara as formas e pode trocar a ponta com o cabo em peças simétricas.
- Aba Animações: "Sugestão pronta" e "Todas do arquivo" são duas listas (`listas`), cada uma com as próprias escolhas. `Clipes.copias` só aparece em Todas.
