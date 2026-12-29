# Editor de Imagem (`imagem/`)

Editor com camadas no estilo Photoshop para HUDs, ícones, telas de loading e `.psd`. `imagem.open_editor(host)`; sozinho:
`python -m imagem [arquivo]` / `Run Editor de Imagem.bat`. Para edições complexas há ponte com o **PhotoCraft** (`externo.py`).

| Arquivo | Papel |
|---|---|
| `ui.py` (3770) | `ImageEditor`: tela com zoom, ferramentas, camadas, histórico, menus e atalhos; `open_image_file` (`.psd/.psb`, PNG/JPG, `.igb` do jogo) |
| `doc.py` | `Document`/`Layer`: modelo, composição, modos de mesclagem do Photoshop, histórico |
| `rapido.py` | Composição da tela: `Composto` refaz só o retângulo que mudou (igual a `Document.composite`), `Arrasto`/`Transformada` fazem os quadros durante o arrasto. Regra: quem edita uma camada **troca** o array; só o pincel altera por dentro e avisa com `tocar()` |
| `ops.py` | Ajustes, filtros, efeitos de camada, seleção, pincel/borracha (`Stroke`), balde, degradê, formas, texto (`render_text`) |
| `presets.py` | Presets dos ajustes, filtros e efeitos (`presets.json`, fora do git) + os prontos (`BUILTIN`) |
| `psd.py` | Leitura/gravação PSD/PSB (puro Python + numpy) |
| `dialogs.py` | `Form` (diálogo com prévia ao vivo; `preset_key` liga a linha de presets), `ColorSource` (origem do Corresponder cor), `TextDialog`, `ColorButton` |
| `icons.py` | Ícones das ferramentas desenhados com Pillow |
| `clip.py` | Área de transferência do Windows com imagem (PNG + DIB) |
| `jogo.py` | Enviar a imagem para o jogo (HUD do traje, loading) via módulo `galeria` (com backup); `Picker` |
| `externo.py` | Abrir no PhotoCraft e trazer de volta quando salvar (`Watch`) |

Cuidados: `ui.py` é enorme (tools/menus no mesmo arquivo); nomes de atalhos e de modos de mesclagem em português são
traduzidos pelo i18n. Configurações do editor em `load_settings/save_settings`.
