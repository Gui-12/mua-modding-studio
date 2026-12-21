# Áudio, bancos de som, minimapas e texturas de mapa (raiz)

| Arquivo | Papel |
|---|---|
| `zsnd.py` (383) | **Bancos ZSNDPC** `.zsm/.zss`: `Bank` (`find`, `pcm`, `add_pcm`, `replace_pcm`, `to_bytes`, `roundtrips`), hash PJW (`pjw_hash`, `variant_hash`), ADPCM, WAV, `bank_path` |
| `audio_ui.py` (990) | `AudioEditor`: dois bancos lado a lado (ouvir, copiar, renomear, remover, importar, exportar), `scan_sound_refs` (cache `sound_refs.json`) |
| `som_ajuste.py` (252) / `som_ajuste_ui.py` (533) | **Ajustar som**: cortar, volume, fades, velocidade, converter para o padrão do jogo (mono 22050 Hz → ADPCM 4 bits) com prévia "como no jogo" (`as_in_game`) e ida/volta pelo SoundCraft |
| `reserva_sons.py` (216) | **Banco de sons (reserva)**: bancos com nome em `banco_de_sons/<Nome>/` (fora do jogo e do git), sons em WAV mono 16 bits sem perda + ficha `banco.json` (etiquetas, origem). Abertos num lado do Editor de áudio (topo da lista de personagens) |
| `automap.py` (91) / `automap_ui.py` (227) | Minimapas `.zam`: ler/desenhar; `MapCanvas` (marcadores clicáveis, zoom/arrasto, `to_world`) usado por Simulations, Spawner |
| `maptex.py` (633) / `maptex_core.py` (280) | **Texturas de mapa**: listar/exportar/editar/carregar por cima as texturas embutidas no `.igb` do mapa; copiar para outros mapas; **textura móvel** (efeito `uvscroll`) |

Regras: sons de personagem = **mono 22050 Hz** IMA ADPCM; músicas (formato 0) pertencem ao módulo Músicas. Nome do som no banco é
o hash do caminho (`char/<pasta>/<nome>`); renomear exige trocar referências nos powerstyles (`fix_foreign`/`rename`). Texturas de mapa:
sufixos `_n` (relevo), `_s` (brilho), `_g` (luz própria); trocar mantém tamanho e formato (versões menores são refeitas) e faz backup;
a gravação usa o mesmo Histórico do Simulations (aceita bytes e XMLB).

Banco de sons (reserva): a reserva grava na hora (não tem "Salvar banco"); remover som ou apagar banco manda para a Lixeira do
Windows. Copiar reserva → personagem vira ADPCM mono com nome `char/<banco>/<nome do arquivo>` (taxas fora de 22050/44100/11025
viram 22050) e só vai para o arquivo com "Salvar banco"; Mover a partir da reserva vira cópia (a reserva nunca perde o som).
Personagem → reserva grava o som decodificado como WAV com o nome legível; músicas (estéreo) são recusadas. WAVs postos na pasta
pelo Windows aparecem sem ficha; ficha estragada vira `banco.json.bak`.
