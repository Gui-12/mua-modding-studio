CONVERSOR (modelos e animações de outros jogos -> MUA) - módulo à parte do MUA Studio
====================================================================================

Abrir:   MUA Studio > Criar > "Converter modelo de outro jogo..."
Sozinho: "Run Conversor.bat" na pasta tools\MUAStudio  (python -m conversor [pasta do jogo])

PRECISA DE
  Addon mua_igb do Blender   grava o .igb (obrigatório). Já vem na pasta mua_igb do Studio. Autor: UltraMegaMagnus.
  Blender                    abre FBX e reduz malha pesada. PSK e XPS leves convertem sem ele.
  Se não achar, mostre onde estão na aba "Esqueletos base", em "Programas e pastas".

ABAS
  Modelo 3D       escolha o jogo, abra o arquivo, confira as peças e as texturas, Converter, Salvar em...
                    DCUO                       .psk do umodel (capa em .psk separado entra sozinha)
                    Injustice 2 Mobile         .xps / .mesh / .mesh.ascii
                    DC Unchained               .fbx (capa e armas separadas)
                    Justice League Superhero   .fbx (capa e armas separadas)
                    Marvel Future Fight        .fbx (exportador do MFF)
                    DC Legends                 .fbx (clareia a cor e soma a luz)
                    Outro XPS / Outro FBX      nomes de osso do XNALara, do Mixamo ou Biped
                  Modelo com armas gera dois arquivos: <nome>.igb e <nome>_armas.igb (armas como segments).
  Animações       FBX do Unchained, do Justice League Superhero e do Marvel Future Fight: um .igb por animação e, se quiser, um conjunto.
                  Freedom Force: .kf (ou .nif) com o character.nif na mesma pasta ou em skins\; não precisa do Blender.
  Ajustar pesos   correções simples numa skin pronta: passar peso, suavizar, copiar um lado para o outro. O resto do
                  arquivo não muda. Para mexer mais fundo, use um programa externo (3ds Max, Blender).
  Esqueletos base os esqueletos de fábrica e os seus. Adicione a skin de um rig que você prefere e marque como padrão.

O QUE NÃO FAZ
  - não instala: salve com o número da skin e use o Studio para HUD, herostat e pacotes;
  - summons (criaturas animadas) e arma avulsa presa na mão a partir de outro arquivo;
  - materiais do DCUO que são pintados por máscara de cor (NPCs de facção).

Arquivo que já existe nunca é perdido: vai para os backups do Studio (dentro do jogo) ou ganha uma cópia .bak ao lado.

CRÉDITOS
  Addon mua_igb (MUA1 IGB Importer / Exporter): UltraMegaMagnus.
