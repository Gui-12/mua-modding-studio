# Redesenho da UI — Fase 0: inventário das ações

Branch: `redesign-ui` (criada a partir de `main` em `383f18a`). Nenhum arquivo de código foi alterado nesta fase.
Alvo: mockup V3 (https://claude.ai/artifact/8wmrNh5DJYcwWpFDD7qfCV) e `PROMPT_REDESIGN_MUA_STUDIO.md`.

Linhas citadas = `app.py` no estado atual da pasta (inclui alterações ainda não commitadas de outros agentes).
Locais hoje: **Arq** = menu Arquivo (777–786) · **Edi** = Editar (789–792) · **Fer** = Ferramentas (795–815) ·
**TB** = toolbar (840–871) · **HN** = dropdown Herostat/NPCStat `stat_menu` (852–861) · **Her** = botão direito no herói/criado/avulso (1506–1523) ·
**NPC** = botão direito no NPC (1493–1504) · **Pod** = botão direito no poder (1484–1490) · **Arqv** = botão direito em arquivo/efeito/model (1529–1543) ·
**Ed** = botão direito no editor de texto (419–453) · **Aba** = botão direito na aba (1683–1688) · **Est** = botão direito na Estrutura (1753–1758) ·
**Sid** = botões no topo das abas da sidebar (≈900–916) · **Proj** = botão direito numa pasta carregada (1526–1528) · **Pal** = extras fixos da paleta (1884–1887).

## 1. Tabela da seção 8 (com o método chamado)

| # | Ação | Método chamado (não muda) | Hoje | Novo lugar (V3) |
|---|---|---|---|---|
| 1 | Salvar e compilar | `App.save_current()` → `EditorTab.save()` | TB, Arq (Ctrl+S) | Toolbar fixo (único primário verde) + Arquivo |
| 2 | Copiar poder para outro | `App.copy_power(src, talent, dst, move, extra)` → `CopyPowerDialog` | TB, Fer, Pod, Ed (2 variações: poder e FightMove solto, + FightMoves marcados), Her (2: "Copiar daqui" e "Receber de outro") | Toolbar contextual (Ctrl+T) + Inspetor + Poderes › |
| 3 | Explicar poder | `App.explain()` (editor) / `App.explain_talent(char, talent)` → `ExplainDialog` | TB, Pod, Ed (F1) | Toolbar contextual (F1) + menu do poder |
| 4 | Ficha do personagem | `App.open_sheet(char)` → `SheetTab` | TB, Her, Ed | Duplo clique / Enter / "Abrir ficha" |
| 5 | Organizar níveis e tiers | `App.organize_powers(char)` → `extras.OrganizeDialog` → `ops.organize_plan(char, order, rescale, reorder)` | Fer, Her | Ficha › Poderes ("Níveis e tiers") + Poderes › |
| 6 | Converter poder herói → NPC | `App.npc_power(char, talent)` / `App.npc_power_to(npc)` → `extras.NpcPowerDialog` | Fer, HN, Pod, NPC | Inspetor + Poderes › (+ "Converter poder de herói para este NPC" no NPC) |
| 7 | Remover poder | `extras.remove_power(app, char, talent, ask=True)` → `ops.remove_power_plan` | Pod, Ed | Inspetor (fim, vermelho) + menu do poder |
| 8 | Skins e HUDs | `App.galeria("open_skins", char)` | Fer, Her, NPC (criado usa o menu do herói) | Ficha › Skins e HUDs + Visual › |
| 9 | Ícones dos poderes | `App.galeria("open_icons", char)` | Her | Ficha › Skins e HUDs + Visual › |
| 10 | Testar golpe | `App.galeria("test_move", char[, move])` | Fer, Her, NPC, Ed (FightMove sob o cursor) | Toolbar contextual + Inspetor + Animação e som › |
| 11 | Mixer de animações | `App.anim_mixer(char)` → `extras.AnimMixer` | TB, Fer, Her, NPC | Ficha › Animações + Animação e som › |
| 12 | Editor de áudio | `App.audio_editor(char)` → `audio_ui.AudioEditor` | TB, Fer, Her, NPC | Ficha › Sons + Animação e som › |
| 13 | Verificar arquivos | `App.galeria("check_character", char)` | Her, NPC | Ficha › Verificar + Gerenciar › |
| 14 | Herostat | `App.open_herostat()` → `extras.HerostatTab` | HN, Fer | Área Jogo |
| 15 | NPCStat | `App.open_npcstat(select)` → `extras.NpcstatTab` | HN, NPC ("Editar no NPCStat") | Área Jogo + Abrir › NPCStat (no NPC) |
| 16 | Roster visual | `App.galeria("open_roster")` | Fer, HN | Área Jogo |
| 17 | Palco do menu (3D) | `App.galeria("open_stage")` | Fer, HN | Área Jogo |
| 18 | Trocar NPC do mapa | `App.npc_spawner(npc, where)` (módulo `spawner`) | Fer, HN, NPC ("Usar em mapas / onde aparece"), aba NPCStat | Área Jogo + "Onde aparece / usar em mapas…" no NPC |
| 19 | Visualizador de IGB | `App.galeria("view_igb", path)` | Fer, Arqv (.igb) | Área Assets + menu .igb |
| 20 | Texturas de IGB | `App.galeria("edit_textures", path)` — **exige caminho** | Arqv (.igb) | Área Assets (*ver decisão D2*) + menu .igb |
| 21 | Efeitos e models | `App.copy_resources(char, preselect)` → `extras.ResourceCopyDialog` | TB, Fer, Her, NPC, Arqv ("Copiar este efeito/model…") | Área Assets + Visual › |
| 22 | Renomear efeito | `App.rename_effect(char, ref)` → `ops.rename_effect_plan` | Arqv | menu de efeito (sem mudança) |
| 23 | Cores do arquivo | `App.colors_dialog()` → `ColorsDialog` (Ctrl+Shift+K); recolorir efeito = `open_file` + `colors_dialog` | TB, Edi, Arqv ("Recolorir…") | Editar + botão direito no editor + Área Assets |
| 24 | Pacote de skins | só existe **dentro** da janela Skins e HUDs (`galeria/ui.py` "Importar de pacote de skins…") | (dentro da Galeria) | Área Assets (*ver decisão D3*) |
| 25 | Criar do zero (assistente) | `App.character_creator()` (módulo `creator`) | Fer | Área Criar |
| 26 | Clonar / novo mod | `App.clone_character(char)` → `extras.CloneDialog` | Fer, Sid (aba Criados), Her | Área Criar + Gerenciar › + filtro Origem=Criados |
| 27 | Instalar personagem (pasta/ZIP) | `App.galeria("install_character")` | Fer, HN | Área Criar |
| 28 | Compilar / exportar | `App.export_character(char)` / `extras.export_character(app, npc)` | Fer, Her, NPC ("Compilar NPC…"), aba NPCStat | Área Criar + Gerenciar › |
| 29 | Trocar número interno | `App.renumber_character(char)` → `ops.renumber_plan/apply` | Her | Gerenciar › + Ficha › Visão geral |
| 30 | Excluir personagem criado | `extras.delete_created(app, char)` | Her (só criados) | Personagem › fim, vermelho (só criados) + Gerenciar ▾ da ficha |
| 31 | Abrir pasta de backups | `App.open_backups()` | Fer, selo "Backup automático ativo" do cabeçalho | Ajustes + Ver |
| 32 | Reler o herostat | `App.reload_project()` | Fer | Ajustes |
| 33 | Tema (escuro/claro) | `App.set_theme(mode)` → `th.switch_mode` | menu Tema do cabeçalho | Ver › Tema + Ajustes |
| 34 | Idioma | `App.set_language(code)` (reinicia) | menu Idioma do cabeçalho | Ver › Idioma + Ajustes |
| 35 | Abrir arquivo | `App.open_dialog()` (Ctrl+O) | Arq | Arquivo |
| 36 | Salvar todos | `App.save_all()` (Ctrl+Shift+S) | Arq | Arquivo |
| 37 | Recarregar do disco | `App.reload_current()` | Arq | Arquivo |
| 38 | Fechar aba | `App.close_current()` (Ctrl+W) | Arq, Aba | Arquivo + aba |
| 39 | Carregar pasta de outro jogo | `App.add_game()` | Arq, Sid (aba Outro jogo) | Arquivo + filtro Origem=Outro jogo |
| 40 | Adicionar personagem avulso | `App.add_loose()` | Arq, Sid (aba Avulsos) | Arquivo + filtro Origem=Avulsos |
| 41 | Limpar lista (outro jogo / avulsos) | `App.clear_projects(key)` | Sid | filtro Origem correspondente |
| 42 | Sair | `App.quit_app()` | Arq | Arquivo |

## 2. Ações que não estão na seção 8 (também têm que continuar existindo)

| Ação | Método | Hoje | Proposta |
|---|---|---|---|
| Localizar / Substituir | `EditorTab.show_find(replace=…)` (Ctrl+F / Ctrl+H) | Edi, TB ("Localizar"), Ed | Editar + Ed + atalhos (sai da toolbar) |
| Ir para a definição | `App.goto_def()` / `EditorTab.goto_definition()` (F12 / Ctrl+clique) | Edi, Ed, status bar | sem mudança |
| Editar cor da linha | `App.edit_color()` (Ctrl+K) | Edi, Ed | sem mudança |
| Copiar / Excluir bloco(s) | `EditorTab.copy_nodes / delete_nodes / copy_blocks_text`, `clear_blocks` | Ed, Est (Ctrl+C / Del) | sem mudança |
| Copiar FightMoves marcados / só um FightMove | `App.copy_power(char, None, None, move, extra)` | Ed | Ed (via registro de ações) |
| Abrir no powerstyle / Abrir o talento | `App._activate(tree)` / `App.open_talent(talent, char)` | Pod | menu do poder + Inspetor |
| Abrir powerstyle do NPC | `App.open_file(c.powerstyle_path)` | NPC | Abrir › (NPC) |
| Abrir / Mostrar na pasta (arquivo) | `App._activate`, `os.startfile` | Arqv, Aba | sem mudança |
| Fechar as outras / Fechar todas | `App.close_many(keep)` | Aba | sem mudança |
| Recarregar pasta / Mostrar na pasta / Remover da lista (projeto) | `p.reload_characters()`, `os.startfile`, `App.remove_project(p)` | Proj | linha do projeto no Elenco (filtro Outro jogo/Avulsos) |
| Paleta de comandos | `App.open_palette()` (Ctrl+Shift+P) | TB ("Comandos") | campo-botão "Buscar ação…" à direita da toolbar |
| Ir para a aba aberta / Ficha: X / Powerstyle: X | entradas dinâmicas de `palette_items()` | Pal | continuam na paleta |
| Botões internos das abas Herostat e NPCStat | `extras.HerostatTab` / `NpcstatTab` | dentro das abas | sem mudança (fora do escopo da reorganização) |

**Total:** 42 ações da seção 8 + 13 grupos fora dela. Contagem de lugares batendo com o mockup (Mapa): Copiar poder 5, Testar golpe 4, Mixer 4, Áudio 4, Efeitos 4, Trocar NPC 4, Skins 4, Converter 4.

## 3. Atalhos atuais (todos continuam)

Ctrl+S, Ctrl+Shift+S, Ctrl+O, Ctrl+W (e Ctrl+F4 no editor), Ctrl+T, Ctrl+F, Ctrl+H, F3/Shift+F3, Ctrl+K, Ctrl+Shift+K, F1, F12 / Ctrl+clique,
Ctrl+Shift+P, Del e Ctrl+C (Estrutura), Ctrl+botão direito (marcar bloco). Ligados em `App._build` (≈1000) e em `EditorTab.__init__` (≈122–130).

## 4. Decisões que dependem do dono (antes das fases indicadas)

- **D1 (Fase 1) — alterações não commitadas de outros agentes.** A pasta tem trabalho pendente que não é deste redesenho:
  `app.py`, `audio_ui.py`, `extras.py`, `ops.py`, `lang_en.py`, `.gitignore`, `Install dependencies.bat`, `criados/*`, e novos `galeria/`, `spawner/`,
  `Run NPC Spawner.bat`, `herostat_guardados/firestorm.txt`. Se eu commitar a Fase 1 por cima, esse trabalho entra misturado no commit.
  Sugestão: um commit "trabalho pendente (galeria, spawner, …)" antes da Fase 1, nesta branch, separado do redesenho.
- **D2 (Fase 3) — card "Texturas de IGB" na área Assets.** `galeria.edit_textures(host, path)` exige um `.igb`. Proposta: o card abre um seletor de arquivo `.igb` e chama a mesma função (só UI).
- **D3 (Fase 3) — card "Pacote de skins".** Não há ponto de entrada próprio: o pacote só abre dentro da janela Skins e HUDs. Opções: (a) o card abre Skins e HUDs do personagem selecionado, onde está "Importar de pacote de skins…"; (b) criar `galeria.open_skin_pack(host)` em `galeria/__init__.py` chamando a janela que já existe em `galeria/ui.py`.
- **D4 (Fase 3) — "caminho do Insight" em Ajustes.** Hoje vive só no `creator/settings.json` (`creator.wizard.pick_insight`). Mostrar em Ajustes exige ler/gravar esse arquivo a partir do app.
- **D5 (Fase 4) — ↑/↓ no inspetor.** A única função que grava ordem é `ops.organize_plan(char, order, rescale, reorder)`, que também refaz requisitos e tiers (é o que "Organizar níveis e tiers" faz). Reusar ela no ↑/↓ significa: cada movimento vira um plano mostrado e aplicado como no diálogo Organizar. Alternativa: ↑/↓ só reordena na tela e um botão "Aplicar ordem" chama o mesmo fluxo. Preciso saber qual.
- **D6 (Fase 4) — sliders de Ajuste fino.** O componente existe (`creator/powers_ui.ScaleRow` + `creator/powers.PowerSlot.var_scale/field_scale`), mas só é aplicado pelo `creator.powers.apply(owner, slots, …)` durante a criação. Usar em qualquer personagem do jogo é um uso novo dessa função: preciso de ok, ou deixar os sliders para depois.
- **D7 (Fase 2) — fontes.** IBM Plex Sans e JetBrains Mono não estão instaladas nesta máquina (hoje: Segoe UI Variable / Cascadia Mono). Pelo prompt, fica Segoe UI + Consolas como reserva. Manter Cascadia Mono como reserva antes do Consolas?
- **D8 (Fase 2) — expansão na sidebar.** Com a lista única do Elenco, a árvore expansível (Ficha, Talentos, Poderes, Efeitos…) passa para Ficha › Arquivos. Remover a expansão da sidebar ou manter as duas?
