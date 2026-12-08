# Armas (boltons) gravadas dentro do mannequin

Notas para quem for mexer nisso. A primeira versão funcionou no jogo em 2026-12-08, com a `cold_gun` do Captain Cold
(`ccold`, skin `3931.igb`, formato IGB v8). Antes dela houve três tentativas que abriam na prévia do MUA Studio mas
não apareciam no jogo.

**Atenção:** a prévia do MUA Studio desenha tudo o que existe no arquivo. O jogo é bem mais exigente. "Aparece na
prévia" não prova nada: teste sempre no jogo.

## Onde fica o código

| O quê | Arquivo |
|---|---|
| Ajuste de posição, giro e tamanho da peça no osso | `galeria/mannequin.py`: `place_boltons`, `adjust_matrix`, `ADJ0` |
| Ajustes salvos por personagem/modelo/osso | `tools/MUAStudio/bolton_ajustes.json` (`galeria/mannequin_ui.py`: `_bolt_saved`, `_adjust_bolton`) |
| Malhas posadas para o formato que o escritor usa | `galeria/mannequin.py`: `bolton_entries` |
| Escrita dentro do `.igb` | `galeria/igbwrite.py`: `add_static_meshes` |
| Modelos (templates) copiados da própria skin | `_templates` (formato antigo) e `_templates2` (formato novo) |

## A estrutura que o jogo aceita

A referência é o mannequin do Aquaman: `ui/models/mannequin/23201.igb`, com o bolton `bolton_aqua_tri2`. Para ver a
árvore desse arquivo, use `tree2.py`, que está na pasta de rascunho da sessão (ele percorre o grafo a partir do
`igSkin`).

```
igGroup  (grupo que contém o igBlendMatrixSelect: _parent_of_skin)
├── igBlendMatrixSelect        <- o corpo com ossos (attrs: igVertexBlendStateAttr)
│   └── igAttrSet / igGeometry
└── igAttrSet  'bolton_...'    <- A PEÇA: ao lado, NÃO dentro do igBlendMatrixSelect
    attrs: igColorAttr, igMaterialAttr, igTextureBindAttr, igTextureStateAttr   (SEM igVertexBlendStateAttr)
    └── igGeometry 'bolton_...'
        └── igGeometryAttr -> vértices SEM pesos/índices de osso, já na posição da pose
```

## As regras que fizeram funcionar

1. **A peça é parada, sem pesos.** Os vértices já saem na posição da pose (`place_boltons`, que usa a matriz do osso
   mais o ajuste do usuário).
2. **Ela fica ao lado do `igBlendMatrixSelect`, no mesmo grupo.** Não pode ficar dentro dele.
3. **Sem `igVertexBlendStateAttr` nos atributos da peça.** Nas skins v8 esse atributo vem junto com os atributos do
   attrset do corpo. Copiar esses atributos para a peça liga a deformação por ossos numa malha sem pesos, e aí o jogo
   não desenha a malha. Essa era a causa principal.
4. **Formato novo (v8: `igGeometryAttr2` + `igVertexArray2`):** cada `igVertexArray2` precisa do **seu próprio**
   `igVertexStream` (o campo 4 do array). As skins do jogo têm um para cada malha (o Blade, `0101.igb`, tem 4 malhas
   e 4 streams). Compartilhar o stream do corpo faz o jogo reaproveitar o buffer de vértices do corpo.
5. **No formato novo os dados ficam em `igVertexData` separados**, cada um com a sua lista. O campo 4 de cada um é o
   tipo: 1 = posição (`igVec3fList`), 2/3 = normal (`igVec3fList`), 4 = uv (`igVec2fList`), 5 = pesos
   (`igFloatList`), 6 = índices (`igUnsignedCharList`). A peça usa só 1, 3 e 4.
6. **No `igGeometryAttr2`:** o campo 4 é o vertex array, o 5 é o index array (-1 quando não existe; nesse caso os
   triângulos são expandidos), o 7 é a primitiva (3 = triângulos) e o 8 é a quantidade de triângulos. No formato
   antigo (`igGeometryAttr1_5`) são os campos 6 e 7.

## O que NÃO funcionou (não repetir)

- Peça parada pendurada no grupo, mas com o stream compartilhado e com o `igVertexBlendStateAttr`: invisível.
- Peça **dentro** do `igBlendMatrixSelect`, com peso 1 na `Bip01 R Hand`: invisível. O código ainda existe como
  opção, `add_static_meshes(..., skinned_in_bms=True)`, mas não é o padrão e não foi confirmado no jogo.
- `igSegment` não serve para isso. Ele é para partes da skin que ligam e desligam (os `*_segment` do Blade), não
  para bolton.

## Posição da arma

O jogo não usa só a matriz do osso: a arma sai deslocada, girada e com outro tamanho. Por isso existe o botão
"Ajustar posição de ...", na janela "Escolher armas..." do Mannequin. Os valores são aplicados no espaço do osso
(`adjust_matrix`: tamanho, giro X/Y/Z, depois deslocamento) e ficam salvos em `bolton_ajustes.json`.

**Mexer na tela:** na seção ARMAS, o campo "Mexer na tela" escolhe o alvo do gizmo (personagem ou uma arma). Com uma
arma escolhida, as setas e o quadrado movem a peça e os três anéis (X vermelho, Y verde, Z azul) a giram em volta
do próprio centro, no eixo da tela (`mannequin.py`:
`bolton_frames`, `move_adj`, `rotate_adj`). Ao soltar o mouse, o ajuste é salvo em `bolton_ajustes.json` com a chave
`personagem|modelo|osso`.

**Presets:** a janela "Valores e presets da arma..." guarda o ajuste com um nome em `bolton_ajustes.json`, na chave
`"__presets__"` (`{nome: {adj, bone, model}}`). Os presets valem para todos os personagens. Ao usar um preset, a
janela avisa se ele foi salvo em outro osso.

A `cold_gun` do Captain Cold foi ajustada pelo usuário e ficou certa no jogo. Ainda não existe uma correção
automática geral: falta comparar os ajustes de várias armas para ver se o desvio é sempre o mesmo.

## Ainda falta

- Mannequin **animado** ("Gravar animado") continua sem armas.
- Testar outras skins v8 e v4 com o mesmo caminho. Se alguma falhar ao montar o template, `bake` grava sem armas e a
  janela avisa.
