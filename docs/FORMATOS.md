# Formatos de arquivo do jogo

Resumo do que o código já decifrou (detalhes nos docstrings dos arquivos citados). Datas = quando foi conferido.

| Formato | Onde | Código | Resumo |
|---|---|---|---|
| **XMLB** `.xmlb/.engb/.pkgb` | `data/`, `maps/`, `packages/`, `conversations/`, `movies/` | `xmlb.py` | Binário little-endian: magic `0x11B1`, versão 1, árvore de elementos (offset nome, irmão, filho, atributos) + tabela de strings. `.engb` = inglês (o que o jogo em inglês lê), `.itab` = italiano, `.xmlb` = chaves de tradução (`@AUTOGEN...@`). Também lê/grava o **texto dos modders** (`.txt` com `{ }` e ` ;`). `Node` tem `get/set/find_all/walk/clone/same_as`. |
| **Herostat / npcstat / talents / powerstyle** | `data/` | `project.py` | XMLB de dados. `Character` junta herostat + talentos + powerstyle + entidades + pacotes. Cores do MUA: inteiro `0xAABBGGRR` (`color_to_rgb`). |
| **IGB** (Alchemy v4–v9) | `actors/`, `ui/models`, `textures/`, `maps/` | `galeria/igb.py` (ler), `galeria/igbwrite.py` (acrescentar objetos) | Esquema de tipos + objetos + blocos de memória. Skins costumam v6–8, mannequins v4. Texturas embutidas editáveis (`maptex`, galeria). |
| **Enbaya** | animações dentro de IGB | `galeria/enbaya.py` | Fluxo de bits comprimido; decodificado para o preview de animação (`galeria/anim.py`). |
| **ZSNDPC** `.zsm` (efeitos) / `.zss` (vozes) | `sounds/<idioma>/<l1>/<l2>/<banco>` | `zsnd.py` | Tabelas de sons/samples/arquivos + áudio. Nome do som = **hash PJW** do caminho em maiúsculas; versões sorteadas = `variant_hash`. Sons de personagem: IMA ADPCM **mono** 22050 Hz (formato 106). Músicas: formato 0 (estéreo). |
| **Música ADPCM** | dentro do `.zss` de cada fase | `musicas/codec.py` | Marca `0x02` = 1 faixa estéreo; `0x22` = 2 camadas intercaladas em blocos de 8192 bytes (calma/intensa). IMA padrão, preditor/índice começam em 0. |
| **ZAM** (minimapa) | `automaps/*.zam` | `automap.py` | Vértices `i16 x,y,z` em coordenadas do mundo + grade + tiras de triângulos por célula. |
| **SFD** (Sofdec CRI) | `movies/ntsc/eng/<l1>/<l2>/<nome>.sfd` | `videos/sofdec.py` | MPEG-1 Program Stream em pacotes fixos de 2048 bytes + áudio ADX; `mux()` monta um novo imitando o jogo. |
| **PSD/PSB** | Editor de Imagem | `imagem/psd.py` | Leitura/gravação em Python puro + numpy (RGB 8 bits, camadas). |
| **zoneinfo** | `data/zoneinfo.engb` | `lugares/core.py`, `loadscreens/core.py` | Uma `zone` por mapa: `savename`, `extraction`, `texture`, `loading`, `towncenter`. |
| **simulator** | `data/simulator.engb` | `simulador/core.py` | `COURSE` por missão (arena, hero, bossname, soundfile, conversas) + `ARENA`. |
| **Conversas** | `conversations/<id>.engb` | `dialogos/core.py`, `dialogos/roteiro.py` | XMLB `conversation` ↔ texto de roteiro (CENA/NOME/falas/`> RESPOSTA`/FIM). |
| **Legendas de vídeo** | `movies/<nome>.engb` | `videos/core.py` | `SubTitles { item { time, life, text } }`; exporta/importa SRT. |

Fatos úteis (ver os docstrings para a prova):
- Textura animada em mapa **não existe na geometria**: é um efeito (`effects/*.xmlb` com `uvscroll`) posto por entidade
  `actionent loopfx=...` (`maptex_core.py`).
- A tela de loading do personagem é `textures/loading/<número do traje>` (`loadscreens/core.py`).
- Retrato de quem fala = `HUD/hud_head_<skin>` que precisa estar no pacote do mapa (`dialogos/core.py`).
- A voz é um som do banco `<soundfile>_v.zss` com o hash do nome em `soundtoplay`.
