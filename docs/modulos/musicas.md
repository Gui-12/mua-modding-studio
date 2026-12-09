# Músicas (`musicas/`)

Músicas dentro dos bancos de voz de cada fase (`sounds/eng/<c1>/<c2>/<soundfile>_v.zss`), formato 0 (estéreo): ouvir, exportar,
trocar e editar no **SoundCraft**. `musicas.open_musicas(host)`; sozinho: `python -m musicas` / `Run Musicas.bat`.

| Arquivo | Papel |
|---|---|
| `codec.py` (149) | IMA ADPCM estéreo (`decode/encode`, camadas `split_layers/join_layers`, `fit_length`) |
| `core.py` (329) | `catalog` (cache por banco), `read_track`, `load_audio` (ffmpeg), `build_bank` (troca mantendo marca/taxa), `apply`, `export_for_edit`, `edited_files`, SoundCraft (`prepare_soundcraft`, `export_soundcraft`, `sessions`) |
| `ui.py` (405) | `MusicWindow`: lista por fase/missão, onda, ouvir, exportar, trocar, editar/trazer do SoundCraft |

Tipos: Exploração `<fase>_a` (marca 0x02), Combate `<fase>_c` (0x22: 2 camadas, calma/intensa), Especial `<fase>_x` (0x22, por script),
Ambiente `amb` (0x02). A música toca em loop; duração diferente do original muda o tamanho do banco. Nas missões do simulador o
banco é o `SOUNDFILE` da missão. Sem SoundCraft instalado o módulo abre a pasta com o WAV.
