# Vídeos (`videos/`)

Vídeos do jogo `movies/*.sfd`: galeria, legendas, conversão e edição no **FilmCraft**. `videos.open_videos(host)`; sozinho:
`python -m videos` / `Run Videos.bat`.

| Arquivo | Papel |
|---|---|
| `sofdec.py` (192) | Ler e **montar** `.sfd` (`info`, `mux`): MPEG-1 em pacotes de 2048 bytes + áudio ADX |
| `core.py` (384) | Catálogo, legendas (`read_subs`, `to_srt/from_srt`), `thumb` (cache `cache/videos`), `to_mp4`, `build_sfd` (qualquer vídeo → `.sfd` com o mesmo tamanho/fps/áudio do original), `verify_sfd` (ffmpeg), FilmCraft (`prepare_filmcraft`, `open_filmcraft`, `export_filmcraft`), `plan_replace`, `apply` |
| `ui.py` (508) | `VideoWindow`: lista, assistir, exportar MP4, editar no FilmCraft / "Trazer do FilmCraft", trocar por arquivo, editar legendas, SRT |

Onde ficam: `movies/ntsc/eng/<l1>/<l2>/<nome>.sfd`; legendas `movies/<nome>.engb/.itab/.xmlb`; scripts chamam
`startMovie("mb01", "afterMovie")`. Legenda com `;` vira `,` (o `;` fecha atributo no formato do jogo). O montador `.sfd` é do
módulo: **teste no jogo** após trocar. FilmCraft em `tools/FilmCraft/app`; se faltar, o módulo avisa. ffmpeg vem do `imageio_ffmpeg`.
