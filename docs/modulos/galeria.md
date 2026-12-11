# Galeria (`galeria/`)

Skins, HUDs, IGB, trajes, roster do menu, mannequin e **testador de golpes** (Move tester). Portado de ferramentas do
Folv's MUA Mod Manager 2.0. Precisa de Pillow e numpy. Entradas em `galeria/__init__.py`: `view_igb`, `open_skins`,
`open_roster`, `install_character`, `check_character`, `open_icons`, `test_move`, `open_stage`, `edit_textures`,
`preview_anim`, `make_mannequin`, `create_mannequin`, `create_animation`. O `App` as chama por `app.galeria(fn, ...)`; se
falhar, o resto do MUA Studio continua.

## Grupos de arquivos

| Grupo | Arquivos | Papel |
|---|---|---|
| Lógica (sem tk) | `core.py` (1975) | trajes, HUDs, roster, banco, instalar/verificar (`Book`, `SkinPack`, `Source`, `InstallPlan`, `Slot`...) |
| Formato IGB | `igb.py` (1384), `igbwrite.py` (627), `enbaya.py` (160) | ler IGB (modelo/texturas/esquema), acrescentar objetos (boltons no mannequin), animações Enbaya |
| Render | `render.py` (CPU), `gpu.py` (OpenGL via ctypes, opcional; configuração `gpu_preview`), `stage.py` (palco do menu) | pré-visualização 3D |
| Animação | `anim.py` (esqueleto + pesos + `pose`), `animedit.py`/`animedit_ui.py` (cortar, loop, velocidade, espelhar, girar) | |
| Testador de golpes | `moves.py` (executa FightMove), `scene.py` (`MoveScene`, `Sounds`), `fx.py` (efeitos aproximados), `timeline.py` (régua/trilhas), `event_edit.py` (editar triggers/animação/código), `power_picker.py` (catálogo leve) | |
| Mannequin | `mannequin.py` (congelar pose, virar, gravar), `mannequin_ui.py` (1648: janela, boltons, ossos, presets) | |
| UI | `ui.py` (4720): `ModelView`, `HScroll`, `IgbViewer`, `CharacterWindow` (trajes), `IconsDialog`, `RosterWindow`, `StageWindow`, `InstallDialog`, `CheckWindow`, `MoveTester`, `AnimPreview`, `SkinPackDialog`, diálogos de texturas | |

## Cuidados

- `ModelView`/`HScroll` são componentes **compartilhados** (Creator, Imagem, Loadscreens os usam): não reestruture sem testar todos.
  As barras de controle inferiores do `ModelView` ainda não foram redesenhadas (risco).
- IGB: nunca reescreva o arquivo todo; `igbwrite.Appender` só acrescenta objetos; texturas trocadas por `replace_in`
  mantêm tamanho/formato.
- Boltons e presets: `bolton_ajustes.json`, `pose_presets.json` (raiz do MUA Studio).
- Dependência opcional: `animation Mix tools` e Alchemy Insight.
- Mannequin gravado em `ui/models/mannequin/<número>01.igb`.
- O menu só desenha o `igSceneInfo` do arquivo. Skins de `actors/` sem cena (só `igAnimationDatabase`) viravam mannequin
  invisível: `mannequin.ensure_scene` / `igbwrite.scene_from_skin` criam a cena (malha parada, sem pesos) ao gravar.
