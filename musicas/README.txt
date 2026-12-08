MÚSICAS DO JOGO - módulo à parte do MUA Studio
==============================================

Abrir:  MUA Studio > Assets > "Músicas do jogo (fases, combate, simulador, SoundCraft)..."
Sozinho: "Run Musicas.bat" na pasta tools\MUAStudio  (python -m musicas [pasta do jogo])

ONDE FICAM
  Dentro do banco de VOZ de cada fase: sounds/eng/<letra>/<letra>/<som da fase>_v.zss
  (<som da fase> = atributo soundfile do 'world' no .engb do mapa; missões do simulador: o SOUNDFILE da missão).
    <fase>_a.wav   Exploração         som 'music/<fase>_a'   1 faixa estéreo        (marca 0x02)
    <fase>_c.wav   Combate            som 'music/<fase>_c'   2 camadas estéreo      (marca 0x22)
    <fase>_x.wav   Especial (script)  ex.: music/heli3_x     2 camadas              (marca 0x22)
    amb.wav        Ambiente                                  1 faixa estéreo        (marca 0x02)
  374 faixas: atos 1-5 por fase (com o nome do lugar) e as missões do simulador.

FORMATO (codec.py)
  IMA ADPCM estéreo: cada byte = 1 quadro, nibble baixo = esquerda, alto = direita; preditor/índice começam em 0.
  Combate/Especial: duas camadas assim, alternadas em blocos de 8192 bytes (camada 1 calma, camada 2 intensa).
  Taxa no registro do sample (22050, 41000, 44100). Recodificar as músicas do jogo devolve os mesmos bytes.
  (O editor de áudio antigo tratava o formato 0 como PCM: para música use este módulo.)

A JANELA
  Lista por ato > lugar > faixa, forma de onda, Ouvir (camada 1/2), Exportar WAV (com _camada1/_camada2),
  Trocar por um arquivo de áudio (WAV/MP3/OGG/FLAC/M4A ou o som de um vídeo; convertido para a taxa da faixa;
  no Combate: um arquivo por camada ou o mesmo nas duas), Editar no SoundCraft / Trazer do SoundCraft.
  Duração livre (a música toca em loop; mais longa = banco maior). Tudo com backup e Histórico (Simulations).

SOUNDCRAFT (instalado: tools\SoundCraft\app, v0.21.0 portátil, MIT/Apache; .zip e SHA-256 em _download)
  "Editar no SoundCraft": decodifica a faixa, cria uma sessão por camada em cache\musicas\<banco>_<faixa>\
    (faixa.scraft, ou camada1.scraft e camada2.scraft no Combate) com soundcraft-cli e abre no SoundCraft.
  Edite e SALVE a sessão (Ctrl+S). "Trazer do SoundCraft": exporta (bounce) as sessões salvas com soundcraft-cli,
    converte para a taxa da faixa, codifica e grava no banco (backup + Histórico).
  Sem SoundCraft: "Editar" abre a pasta com o WAV; salve o editado lá com outro nome e use "Trazer".

ARQUIVOS
  codec.py  ADPCM/camadas    core.py  catálogo, ler/trocar, SoundCraft    ui.py  janela
