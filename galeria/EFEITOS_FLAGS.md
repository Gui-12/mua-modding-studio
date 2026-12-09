# Campos dos efeitos (effects/*.xmlb), lidos direto do código do jogo

Fonte: desmontagem do `Game.exe` (capstone).
- Leitor dos campos: 0x437900.
- Nascimento de cada partícula: 0x423440.
- Emissão: 0x426900.

O que está marcado com ✔ a prévia (galeria/fx.py) já faz igual ao jogo.

## Tipos de primitiva (número interno)
O jogo faz `switch (tipo − 1)`, então os números são:
1 Empty, 2 ParticleCloud, 3 Sprite, 4 WeatherEffect, 5 OrientedSprite, 6 Spark, 7 Line, 8 Lightning,
9 Cylinder, 10 Model, 11 Light, 12 ScreenFlash, 13 CameraShake, 14 Trail, 15 BezierCurve.

## Pares "mín máx"
- O jogo guarda os pares como (mín, máx−mín) e sorteia `mín + sorteio·(máx−mín)`. ✔
- count é arredondado assim: `floor(valor + 0.5)`. ✔

## Emissão
- **delay:** é sorteado entre mín e máx. Com `spawnflags 0x10000`, os atrasos ficam espaçados por igual: `mín + i·|máx−mín|/count`. ✔
- **interval:** não espaça as partículas. É o período do `intervalfxfile`. ✔
- **looptime:** repete a emissão. ✔
- **deathfxfile:** solta o efeito filho onde a partícula morre. É usado muito em primitivas Empty (temporizadores invisíveis de impacto). ✔
- **intervalfxfile:** solta o efeito filho a cada `interval` segundos. ✔

## spawnflags
| bit | valor | significado |
|---|---|---|
| 0 | 0x1 | origin nos eixos do mundo (senão: eixos do osso) ✔ |
| 1 | 0x2 | velocity nos eixos do mundo ✔ |
| 2 | 0x4 | acceleration nos eixos do mundo ✔ |
| 3 | 0x8 | círculo no plano X/Y do emissor ✔ |
| 4 | 0x10 | esfera achatada: direção sorteada (θ em 2π, φ em π), deslocamento = dir·(radius, radius, height) ✔ |
| 5 | 0x20 | círculo: ângulo sorteado em 2π, raio = radius. Padrão: plano Y/Z do emissor; com bit 0: plano X/Y do mundo ✔ |
| 6 | 0x40 | velocidade nos eixos da forma: X = para fora, Z = normal do círculo ✔ |
| 7 | 0x80 | esfera: igual ao 0x10, mas height = radius ✔ |
| 17 | 0x20000 | círculo no plano X/Z do emissor ✔ |
| 8 | 0x100 | origin2 nos eixos do mundo ✔ |
| 9 | 0x200 | velocity2 nos eixos do mundo ✔ |
| 10 | 0x400 | acceleration2 nos eixos do mundo ✔ |
| 11 | 0x800 | o jogo limpa esse bit ao nascer (marca interna) |
| 12 | 0x1000 | transformRotation sorteado por igual nos eixos |
| 13 | 0x2000 | transformRotation: Z igual a X |
| 15 | 0x8000 | gruda no chão (raio para baixo). Na prévia: piso z = 0 ✔ |
| 16 | 0x10000 | atrasos espaçados por igual ✔ |
| 18 | 0x40000 | usa a vida do efeito pai |
| 20, 21 | 0x100000, 0x200000 | normaliza os eixos do osso (tira escala) |
| 24 | 0x01000000 | presa ao osso do dono: as partículas andam com ele ✔ |
| 26 | 0x04000000 | impede o modo preso |
| 27 | 0x08000000 | espaço local fixo |
| 28 | 0x10000000 | relativo à câmera |
| 29 | 0x20000000 | presa ao dono (igual ao 24 na prévia) ✔ |
| 30 | 0x40000000 | só na ParticleCloud: nascimento das partículas menores sorteado em vez de espaçado |
| 31 | 0x80000000 | rotationAxis nos eixos do mundo ✔ |

## gravity
- É somada direto ao Z da aceleração. Valor negativo = cai. ✔
- Antes a prévia invertia o sinal, e por isso os detritos subiam.
- Sem a peça estar presa ao osso, o Z é o do mundo. Presa ao osso, é o Z do osso.

## primitiveflags
| bit | significado |
|---|---|
| 1 (0x2) | só em efeito contínuo; num golpe comum a peça não aparece ✔ |
| 7 (0x80) | eixos como sem osso: Y invertido ✔ |
| 24..31 | **fxlevel**: o bit 24+N−1 esconde a peça quando o evento do golpe tem `fxlevel N`. Um mesmo arquivo guarda várias partes (carga, rajada, mãos...) e cada evento escolhe as suas. Sem fxlevel (0), tudo aparece ✔ |

## primitiveflags2
| bit | significado |
|---|---|
| 6 (0x40) | ignora a velocidade do tempo (câmera lenta) |
| 7 (0x80) | tamanho acompanha a escala do personagem |
| 8 (0x100) | rotationAxis nos eixos do mundo ✔ |
| 12 (0x1000) | rotationAxis sorteado ✔ |
| 13, 16 (0x2000, 0x10000) | orientAxis nos eixos do mundo ✔ |
| 15 (0x8000) | orientAxis sorteado ✔ |
| 25 (0x2000000) | usa ptravel/pspawn (partículas soltas ao longo do caminho) |
| 27 (0x8000000) | sprite não entra no modo preso |

## Curvas (size, alpha, rotation, rotationradius...)
- Formato: `a b c` (mín) `a b c` (máx) e, opcional, dois limites (padrão −10000 / 10000). ✔
- Valor = `(a·u + b)·u + c`, depois limitado. A prévia usa u = idade/vida (0..1).
- Fora da nuvem, **um só sorteio** mistura mín e máx em todos os coeficientes. ✔

## Cores
- startcolor/midcolor/endcolor 1 e 2 são misturados por um sorteio da partícula (o mesmo para as três). ✔
- Viram uma parábola que passa por start (u=0), mid (u=0,5) e end (u=1): `a = 2S − 4M + 2E`, `b = 4M − 3S − E`, `c = S`, limitada a 0..1 (0x433c10). ✔
- Com primitiveflags2 0x20000000 + 0x4000000, a cor vem do personagem dono.

## ParticleCloud (igParticle do Alchemy, 0x655000..0x658000)
- A nuvem não anda. Ela solta `numsegments` partículas menores (padrão 40; a prévia limita a 24).
- Cada uma sorteia a própria velocity/acceleration dentro da caixa mín..máx (por componente). É isso que faz o leque. ✔
- Com primitiveflags2 0x2000000: vida de cada uma = ptravel, e os nascimentos se espalham por pspawn (por igual com spawnflags 0x40000000, senão sorteados). ✔
- Sem esse bit: vida = pLife, com nascimentos sorteados ao longo da vida.
- Os valores ≤ 0 viram metade da vida da nuvem.
- Na nuvem, cada componente da curva/cor tem seu próprio sorteio.

## Emissor sem osso
O efeito sem `bolt` usa a posição e o rumo do personagem, mas com o eixo Y invertido. ✔

## Cylinder (0x425808 e 0x431110)
- Eixo = do círculo 1 (origin) ao círculo 2 (origin2). Se os dois coincidirem, o eixo vira (0, 0, 1).
- Referência R = eixo Y do emissor. Se o eixo do cilindro estiver quase em Y (mais de 0,85), R = −X.
- e1 = R × eixo, e2 = eixo × e1, e o ponto do anel = cos(a)·e1 + sin(a)·e2. Com isso, startarc/endarc perto de π apontam para a frente. ✔

## viewoffset
Puxa a origem do efeito na direção da câmera, por esse valor (0x4237a5).

## Ainda aproximado na prévia
- O shader (o jogo usa shaders próprios; a prévia faz aditivo/alfa).
- Se o u das curvas é idade/vida ou segundos (a prévia usa idade/vida).
- O arrasto (drag) exato.
- A parte de altura do modo círculo.
- pspawn e o modo PF2 0x2000000 da nuvem.
- O bit 7 de primitiveflags (eixo Y invertido).
- viewoffset (a prévia não tem a câmera do jogo).

## Como o jogo desenha (decifrado do exe e dos shaders)
- Pixel = textura × cor do vértice (shaders `particle_20` / `cheap_20`); cor e alfa limitados a 0..1, sem "overbright".
- Mistura (0x654bf0, valor de `blend`): alpha = SRC_ALPHA, 1−SRC_ALPHA · additive = ONE, ONE (o alfa **não** entra)
  · subtractive = ZERO, 1−SRC_COLOR · alphaadditive = SRC_ALPHA, ONE · source = ONE, ZERO.
- primitiveflags 0x100: a cor sai já multiplicada pelo alfa (0x428d81) — é assim que um aditivo "some".
- Pós-processamento: `downsample_20` (1/4) → `sepgauss_20` (desfoque) → `add2tex_20` (cena + brilho·(1−max(cena))).
  A prévia imita isso em `fx._bloom` só com a luz dos efeitos (força aproximada).
