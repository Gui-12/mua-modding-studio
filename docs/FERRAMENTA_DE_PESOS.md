# Ferramenta de pesos (aba "Pesos") - PLANO

Estado: **versão simples pronta em 24/12/2026**: aba "Ajustar pesos" do módulo `conversor/` (passar peso, suavizar, copiar um lado
para o outro, desfazer). Decisão: ficar no simples e mandar o resto para um programa externo. Em 28/12/2026 a aba ganhou, a pedido,
seleção de vértices no estilo do 3ds Max, peso exato na seleção e pincel de peso (ver `docs/modulos/conversor.md`). O texto abaixo é o plano original.

## Para que serve

Ajustar os pesos de uma skin `.igb` dentro do MUA Studio, sem abrir o 3ds Max. As skins convertidas de
PSK, FBX e XPS ficam boas, mas algumas precisam de retoque (peito, ombro, axila, virilha, barra de casaco).

## Como o usuario usaria

1. Abre a skin e escolhe um osso (ex.: `Bip01 Spine2`). O modelo fica colorido: vermelho = o osso puxa muito, azul = pouco.
2. Coloca o boneco numa pose de animacao do jogo, para ver o defeito acontecendo.
3. Corrige e ve o resultado na hora.
4. Salva numa copia; a original fica guardada em `backups`.

## Primeira versao

- Abrir a skin e ver as cores por osso.
- Testar em pose e animacao.
- Passar peso de um osso para outro na area selecionada.
- Suavizar.
- Espelhar esquerda/direita.
- Salvar com backup.

## Depois

- Pincel de somar, tirar e suavizar.
- Prender uma peca inteira num osso (arma, coldre, oculos, ombreira).
- Copiar pesos de outra skin.

## O que ja existe para aproveitar

| Parte | Onde |
|---|---|
| Ler skin, ossos, pesos e texturas | `galeria/igb.py` |
| Pose e animacao | `galeria/anim.py` |
| Desenho 3D | `galeria/render.py`, `galeria/gpu.py` |
| Gravacao de IGB | `galeria/igbwrite.py` |
| Exportador completo de skin | addon `mua_igb` do Blender (`export_core.py`) |
| Conversor PSK / FBX / XPS | `D:\Games\MUA MODS STUFF\MEUS MODS\PSK para IGB\` (`conv2.py`, `xps.py`) |

## Regras tecnicas

- No maximo 4 ossos por vertice; a soma dos pesos deve dar 1.
- Vertices na mesma posicao (costura de UV) precisam receber o mesmo peso, senao a malha abre.
- Segments (ex.: `NW_sticks`) sao pecas rigidas num osso so: manter nome e tipo ao salvar.
- Bolts: a 4a coluna das matrizes do esqueleto tem de ficar exatamente 0/0/0/1. Conferir com `bolt.py` ("recusados 0").

## A testar primeiro

**Salvar so os pesos numa skin pronta sem mexer no resto** (segments, efeitos, texturas). Ainda nao foi verificado:
o caminho pode ser gravar os pesos no proprio arquivo ou remontar a skin pelo exportador. Isso decide o resto do projeto.

## Limites

- O pincel sera mais simples e mais lento que o do Max ou do Blender em modelos pesados.
- Corrige pesos, nao a posicao dos ossos: mao torta e pe flutuando sao ajuste do conversor.
- Enquanto a aba nao existe: Blender com o addon de IGB (importar, pintar pesos, exportar).

## Falta decidir

- Qual skin serve de primeiro teste, e em que parte do corpo.
