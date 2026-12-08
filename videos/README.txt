VÍDEOS DO JOGO - módulo à parte do MUA Studio
==============================================

Abrir:  MUA Studio > Assets > "Vídeos do jogo (cinemáticas, legendas, FilmCraft)..."  (ou Ctrl+Shift+P: "vídeos")
Sozinho: "Run Videos.bat" na pasta tools\MUAStudio  (python -m videos [pasta do jogo])

ONDE FICAM
  movies/ntsc/eng/<1ª letra>/<2ª letra>/<nome>.sfd   52 vídeos, ~1,1 GB
      cine01-06   cinemáticas dos atos (cine01 = new game)
      e010-e999   finais/epílogos por ato (e250j / e250n = variações por escolha)
      i100-i110   abertura e logos (o jogo chama direto, sem script)
      mb01-12     briefings
      etrans      transição
  movies/<nome>.engb   legendas (inglês, o que o jogo lê): SubTitles { item { time ; life ; text } }
  movies/<nome>.itab   italiano  ·  movies/<nome>.xmlb  chaves de tradução
  scripts              startMovie("mb01", "afterMovie")

FORMATO .sfd (Sofdec, CRI)
  MPEG-1 Program Stream em pacotes fixos de 2048 bytes: 2 pacotes de sistema, 'SofdecStream' (nome/data),
  'CRITAGS' (quadros, fps), depois áudio ADX (0xC0) e vídeo MPEG-1 (0xE0) intercalados pelo tempo.
  Vídeo 768x432 (abertura 640x480), 29,97 ou 30 fps, GOP 15 (I P BBBB P BBBB). Áudio ADX 44,1 kHz mono ou estéreo.
  sofdec.py monta .sfd igual aos do jogo (conferido: remontar 4 vídeos do jogo dá os mesmos quadros e o mesmo som).

A JANELA
  Vídeo     prévia, informações, quem chama.
            Editar no FilmCraft: converte para MP4, põe as legendas numa trilha e abre o projeto
              (cache/videos/<nome>/<nome>.fcproj). Edite e SALVE (Ctrl+S).
            Trazer do FilmCraft: exporta o projeto salvo, converte para .sfd no mesmo tamanho/fps/áudio do
              original, troca as legendas pelas da trilha e grava (backup + Histórico).
            Trocar por um arquivo de vídeo: qualquer MP4/MOV/AVI/MKV/GIF vira o .sfd (ajustado ao tamanho).
            Assistir / Exportar MP4.
  Legendas  tabela início/duração/texto; gravar no .engb (e .itab); exportar/importar SRT.

FERRAMENTAS
  ffmpeg: o do pacote Python imageio_ffmpeg (já instalado; MPEG-1, ADX, H.264).
  FilmCraft 0.21.0 (MIT/Apache-2.0, github.com/storytold/filmcraft): tools\FilmCraft\app (versão portátil;
    o .zip original e o SHA-256 conferido ficam em tools\FilmCraft\_download). O módulo usa filmcraft-cli.exe
    para criar e exportar projetos e filmcraft.exe para abrir.

QUALIDADE E PROPORÇÃO (2026-12-02)
  Os .sfd dizem ter pixel 200:219 (não quadrado); o jogo mostra o quadro inteiro. O MP4 de edição agora sai com pixel
  QUADRADO, taxa constante (29,97 ou 30) e CRF 12, para o FilmCraft não reescalar (reescalar borra).
  "Trazer do FilmCraft" exporta em ProRes 422 HQ (quase sem perda) antes de virar MPEG-1.
  Medido no mb02: jogo -> MP4 49 dB, -> FilmCraft ProRes ~43 dB (o FilmCraft escurece ~3%), MPEG-1 final ~47 dB.
  Exportando você mesmo para "Trocar por um arquivo": ProRes 422 HQ (.mov) ou DNxHR HQ; H.264 só com qualidade alta.
  Tamanho do quadro: 768x432 16:9 (cinemáticas, finais, briefings, i106-i109) ou 640x480 4:3 (i100-i105, i110).
  Clipe de outro tamanho no FilmCraft: botão direito > Fit to frame / Scale to Frame Size.
  Projeto antigo (feito antes desta correção): Clip > Interpret Footage > pixel aspect 1:1, ou "Recomeçar o projeto".

DESFAZER
  Simulations > Histórico (o módulo grava pelo mesmo histórico) ou a pasta de backups do MUA Studio.

ARQUIVOS
  sofdec.py  ler/montar .sfd    core.py  catálogo, legendas, conversões, FilmCraft    ui.py  janela
