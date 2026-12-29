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
| Animação | `anim.py` (esqueleto + pesos + `pose`), `animview.py` (aba Visualizador), `animedit.py`/`animedit_ui.py` (cortar, loop, velocidade, espelhar, girar), `chao.py` (velocidade no chão: trilha Motion; repete ou toca uma vez) | |
| Testador de golpes | `moves.py` (executa FightMove), `scene.py` (`MoveScene`, `Sounds`), `fx.py` (efeitos aproximados), `timeline.py` (régua/trilhas), `event_edit.py` (editar triggers/animação/código), `power_picker.py` (catálogo leve) | |
| Mannequin | `mannequin.py` (congelar pose, virar, gravar), `mannequin_ui.py` (1648: janela, boltons, ossos, presets) | |
| Mapa UV | `uvmap.py` (sem tk: grupos por textura, ilhas do molde, `pick` tela→UV, máscara, textura pintada), `uvmap_ui.py` (`UvTool`) | opção "Mapa UV" do `IgbViewer`; importado só quando liga. Pinta a seleção trocando `mesh.tex` (CPU e GPU); `restore()` devolve as originais. "Editar esta parte": `crop_part` (máscara alargada 2 px, resto transparente) -> Editor de Imagem -> `merge_part` (só RGB dentro da máscara, alfa original) -> `core.replace_igb_texture`; textura achada por conteúdo (`_slot`). `igb.replace_skin_texture` mantém os bytes dos blocos DXT 4x4 que não mudaram |
| UI | `ui.py` (4720): `ModelView`, `HScroll`, `IgbViewer`, `CharacterWindow` (trajes), `IconsDialog`, `RosterWindow`, `StageWindow`, `InstallDialog`, `CheckWindow`, `MoveTester`, `SkinPackDialog`, diálogos de texturas | |

## Testador de golpes: configurar o poder na mesma tela (2026-12-16)

- Abre sem carregar nada (pedido do usuário): janela e lista de golpes primeiro (`MoveLib` sem durações); skin, animações
  e prévia só no primeiro clique (`run` -> `_start_preview` -> `_load_preview`, `_preview_loaded`/`_load_token`). Aberto
  com `move=` toca esse golpe; trocar traje continua no golpe; trocar personagem limpa a sequência (`_clear_sequence`).
- Copiar/colar evento (clique direito, Ctrl+C/Ctrl+V): `MoveTester._clip` vale entre golpes, personagens e janelas;
  `event_edit.paste_trigger` cola o bloco inteiro (damagemod, affecter, special_fx). Se o trigger chama um bloco
  `event` do PowerStyle (`ps_events_used`) que o destino não tem, ele vai junto. "Duplicar" também passou a levar os filhos.
- Painel "Referências do personagem" (`event_edit.char_refs` + `_RefsPanel`) no editor de evento e nos editores de
  código: efeitos/models usados nos golpes e entidades, dos pacotes e de `effects/char/<pasta>`; laranja = arquivo não existe.
- Botão "Poder ▾": código do golpe, powerstyle inteiro (na cópia editável: Desfazer/Salvar powerstyle), "Cores do poder"
  (`App.power_colors` com o talento do golpe; antes pede para gravar edições pendentes, depois relê powerstyle e efeitos),
  efeitos do golpe, talento(s) e entidades. Talento, entidade e efeito gravam direto no arquivo (`proj.save`, com backup);
  `find_entity` procura no `filename` do trigger, nos arquivos do personagem e em todo `data/entities`; depois de gravar,
  `_fx_reset` e `scene._ENTITY_INDEX` são esvaziados para a prévia reler.
- Atalhos no menu Poder: Mixer de animações (`App.anim_mixer`), Editor de áudio (`App.audio_editor`) e Ícones dos poderes
  (`galeria.open_icons` no talento do golpe); ao fechar, `_after_tool` relê (ou só avisa se há edições não gravadas).
  "Reler" (botão e F5) = `reload()`: efeitos, entidades, sons, talentos e powerstyle do disco, mantendo traje e golpe.
- Lados A e B da janela Animações: A = quem abriu (só muda na coluna esquerda do Mixer ou trocando o conjunto do próprio personagem);
  outro personagem ou conjunto escolhido no Visualizador/Editor entra no B. `AnimMixer._foco_lado` lembra a animação de cada lado;
  no Visualizador, botões A/B (`view_side`) e "Enviar esta animação para ..." (`send` → `copy(names=)`).
- Janela Animações (`extras.AnimMixer`, menu "Mixer de animações..."): abas Mixer, Visualizador (`animview.AnimViewer`) e Editor
  (`animedit_ui.AnimEditor` com `master`/`ctl`), montadas no primeiro uso. `AnimMixer.foco` (conjunto, animação, dono, corpo e traje) vai junto na
  troca de aba; o Editor com edição não gravada (`touched`) não é trocado sem perguntar. `loaded` = conjuntos do computador, só origem.
  O editor em janela própria continua no mannequin e em "Criar animação" sem personagem selecionado.
- Abas (`galeria/tabs.py`, `TabHost`): a tela do golpe é a aba fixa "Golpe"; editores (código, powerstyle, evento,
  animação, talento, entidade, efeito) e ferramentas (mixer de animações, editor de áudio, Cores do poder, Ícones) abrem
  como abas. Nenhuma ferramenta foi reescrita: elas aceitam `parent=` (a janela do testador) e `adopt` faz `wm forget` +
  `place` (só funciona com a Toplevel filha da janela que tem as abas). Na aba, os métodos de janela da instância viram
  no-op/nome da aba; o x da aba chama o WM_DELETE_WINDOW da ferramenta; ⧉ destaca (`wm manage`).
  Cuidados: o Tk recalcula a tag de janela dos widgets ao adotar (as teclas iriam para os atalhos do testador):
  `_retag` + `_focus_fix` e `MoveTester._typing` ignoram teclas de abas. customtkinter (editor de áudio) mede DPI pelo
  HWND e dava 0 dentro da aba: `_ctk_guard`. Os diálogos de `event_edit` têm `on_done` (sem ele continuam modais);
  ao aplicar, `_stale` recusa se o powerstyle foi relido depois de abrir, e talento/entidade releem o arquivo antes de gravar.

## Cuidados

- Mouse no `ModelView`: esquerdo gira, direito inclina, **meio move a vista** (`pan`, aplicado só em `frame()` por `_panned`; `set_view`/`set_model` zeram), roda = zoom. Teste: `test_ui_modelview_mover.py`.
- `ModelView`/`HScroll` são componentes **compartilhados** (Creator, Imagem, Loadscreens os usam): não reestruture sem testar todos.
  As barras de controle inferiores do `ModelView` ainda não foram redesenhadas (risco).
- IGB: nunca reescreva o arquivo todo; `igbwrite.Appender` só acrescenta objetos; texturas trocadas por `replace_in`
  mantêm tamanho/formato.
- Boltons e presets: `bolton_ajustes.json`, `pose_presets.json` (raiz do MUA Studio).
- Dependência opcional: `animation Mix tools` e Alchemy Insight.
- Mannequin gravado em `ui/models/mannequin/<número>01.igb`.
- O menu só desenha o `igSceneInfo` do arquivo. Skins de `actors/` sem cena (só `igAnimationDatabase`) viravam mannequin
  invisível: `mannequin.ensure_scene` / `igbwrite.scene_from_skin` criam a cena (malha parada, sem pesos) ao gravar.

## Verificação e robustez (2026-12-16)

- **Skins e HUDs** passa no `selfcheck` (`selfcheck/test_ui_galeria_skins.py`): janela a 1366×768 nos temas escuro e claro, sem
  texto cortado, com Esc fechando (`_toplevel(..., esc=True)`) e com tamanho mínimo.
- Erros inesperados dentro de `_guard` (todas as ações que gravam: trocar skin/HUD, renomear, adicionar traje...) agora também
  vão para `logs/AAAA-MM-DD.log` (`crashlog.log_exception`), além da caixa de aviso ao usuário.
- Cores fixas: as das etiquetas sobre imagens ficaram nomeadas no topo de `galeria/ui.py` (`_OVERLAY_BG`, `_OVERLAY_FG`,
  `_STAGE_TINT`, `_PLATE_TINT`); o resto usa `theme.py`. O `selfcheck` impede que o número de `#rrggbb` suba.
- Selo de maturidade: `galeria.mapa_uv` é **experimental**; `galeria.mannequin*` e `galeria.modelo_invisivel` foram testados no jogo
  (ver `docs/MATURIDADE.md`).
- Achado do `selfcheck`: `igbwrite.Appender(data).build()` sem alteração sai 2 bytes maior em cerca de metade dos IGB v8
  (inclusive mannequins); o jogo aceita, mas a garantia "byte-idêntico" só vale para v4, v6 e parte dos v8.
- **Roster**: `selfcheck/test_ui_galeria_roster.py` (mesma inspeção a 1366×768, dois temas). Corrigido: botões do topo espremidos
  pelo texto de ajuda (agora os botões são empacotados primeiro e o texto quebra), painel lateral mais largo e "Colocar no lugar
  selecionado" na largura toda, Esc fecha. Mover/mandar para o banco/colocar passam por `_guard`, então os erros vão para `logs/`.

## Visualizador dentro da Ficha (2026-12-16)

As abas **Skins e HUDs** e **Animações** da Ficha do personagem (`SheetTab` em `app.py`) mostram o visualizador na própria aba, sem abrir outra janela:
`galeria/embed.py` (`CharacterPreview`, exposto como `galeria.embed_preview`). Modo `skins`: lista de trajes, skin em 3D, HUD e recorte
da cabeça. Modo `anims`: o mesmo corpo tocando as animações do personagem (barra do `ModelView`: lista, tocar, velocidade, repetir,
espelhar). Só leitura; "Abrir completo..." leva à janela de edição (Skins e HUDs ou Mixer). Monta quando a aba aparece, para a animação
ao sair dela e, se a Galeria não abrir (sem Pillow/numpy), a aba mantém o cartão de botões de antes.
Testes: `selfcheck/test_ui_ficha.py` (widget, dois temas) e `selfcheck/test_ficha_tabs.py` (o app real).
