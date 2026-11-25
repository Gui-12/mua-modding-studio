# Redesenho da interface — relatório final (fases 0–6)

Branch `redesign-ui`. Uma fase por commit. Nenhum arquivo de lógica foi alterado (`ops.py`, `transfer.py`,
`project.py`, `xmlb.py`, `zsnd.py`, `anims.py`, `galeria/core|igb|anim|fx.py`, `spawner/core.py`,
`creator/builder|powers|knowledge.py`).

| Fase | Commit | O que entrou |
|---|---|---|
| 0 | `a91c686` | Inventário de 42 ações + 13 grupos, decisões D1–D8 (`docs/REDESIGN_FASE0_INVENTARIO.md`) |
| 1 | `7e0f92e` | Registro de ações (`actions.py`): menus, botão direito e paleta saem de uma fonte só |
| 2 | `e7d7222` | Barra de atividades (Personagens, Jogo, Assets, Criar, Arquivos, Ajustes) e cards por área |
| 3 | `9c73c60` | Elenco com busca + filtro de Origem, status por forma (● ○ ■ ◆), ficha com 7 abas |
| — | `e61cbe7` | Pastas padrão (mods, HUDs, skins) em Ajustes |
| 4 | `43b5164` | Ficha › Poderes: lista + inspetor, reordenar por ↑/↓ e Alt+↑/↓, toolbar contextual "Poder: X" |
| 5 | `de9f79c` | Alterações não salvas (Salvar / Descartar / Cancelar), Problemas recolhido, estados vazios |
| 6 | este | Foco visível e teclado nos controles CustomTkinter, texto ≥ 9 pt, modo inglês sem sobras |

## 8. Mapa de funções (conferido)

"Conferido" = a ação foi achada no lugar novo pelo teste automático (`f1check`: as 42 ações do registro
estão na paleta, 294 itens, nenhuma faltando) e os atalhos antigos continuam registrados.

| Função | Novo lugar | Conferido |
|---|---|---|
| Salvar e compilar | Toolbar (único botão primário) + Arquivo, Ctrl+S | sim |
| Copiar poder para outro | Toolbar contextual + Inspetor + Poderes ›, Ctrl+T | sim |
| Explicar poder | Toolbar contextual (F1) + menu do poder + Enter na lista | sim |
| Ficha do personagem | Duplo clique / Enter na lista + "Abrir ficha" | sim |
| Organizar níveis e tiers | Ficha › Poderes ("Aplicar ordem...") + Poderes › | sim |
| Converter poder herói → NPC | Inspetor + Poderes › | sim |
| Remover poder | Inspetor (fim, vermelho) + menu do poder + Del (com confirmação) | sim |
| Skins e HUDs | Ficha › Skins e HUDs + Visual › | sim |
| Ícones dos poderes | Ficha › Skins e HUDs + Visual › | sim |
| Testar golpe | Toolbar contextual + Inspetor + Animação e som › | sim |
| Mixer de animações | Ficha › Animações + Animação e som › | sim |
| Editor de áudio | Ficha › Sons + Animação e som › | sim |
| Verificar arquivos | Ficha › Verificar + Gerenciar › | sim |
| Herostat / NPCStat | Área Jogo | sim |
| Roster visual | Área Jogo | sim |
| Palco do menu (3D) | Área Jogo | sim |
| Trocar NPC do mapa | Área Jogo + botão direito no NPC | sim |
| Visualizador de IGB | Área Assets + menu do .igb | sim |
| Texturas de IGB | Área Assets (escolhe o .igb) + menu do .igb | sim |
| Efeitos e models | Área Assets + Visual › | sim |
| Cores do arquivo | Editar + botão direito no editor + Área Assets | sim |
| Criar do zero (assistente) | Área Criar | sim |
| Clonar / novo mod | Área Criar + Gerenciar › | sim |
| Instalar personagem (pasta/ZIP) | Área Criar | sim |
| Compilar / exportar | Área Criar + Gerenciar › | sim |
| Trocar número interno | Gerenciar › + Ficha › Visão geral | sim |
| Backups, Reler herostat, Tema, Idioma | Ajustes + Ver | sim |
| Abrir / Salvar todos / Recarregar / Fechar aba / Outro jogo / Avulso | Arquivo (igual) + filtro de Origem | sim |
| Paleta de comandos | Ctrl+Shift+P + botão de busca na toolbar | sim |
| Pastas padrão (mods, HUDs, skins) | Ajustes › Pastas padrão | sim |

## 9. Checklist de UX e acessibilidade

- [x] **Uma ação primária por tela**: só "Salvar e compilar" é verde; o diálogo de alterações não salvas tem um primário.
- [x] **Foco visível**: botões, checkboxes e radios do CustomTkinter ganham contorno `FOCUS` de 2 px com o Tab
  (branco no escuro, azul no claro); Enter/Espaço acionam. A ordem do Tab segue a ordem visual.
- [x] **Tudo pelo teclado**: Ctrl+1..6 trocam de área, Ctrl+Shift+P abre a paleta; na lista de poderes, ↑/↓
  seleciona, Alt+↑/↓ move, Enter explica, Del remove (com confirmação).
- [x] **Arrastar nunca é a única forma**: reordenar tem ↑/↓ e "Aplicar ordem...". O roster visual mantém
  os botões dele.
- [x] **Cor nunca sozinha**: status por forma + tooltip; erros com ícone + texto.
- [x] **Texto ≥ 9 pt**: tamanhos XS sobem para 9 na escolha de fonte; os rótulos de 8 pt que sobravam
  foram corrigidos.
- [~] **Contraste ≥ 4.5:1** nos dois temas: texto normal, cinza (DIM/FAINT) e erro passam (6.0–17.9).
  **Exceção:** texto azul ACCENT sobre SURFACE dá 4.26 no escuro e 4.40 no claro (passa sobre BG e PANEL).
  Corrigir isso muda a cor de marca (veja as pendências).
- [x] Confirmação antes de ação destrutiva; aviso de alterações não salvas ao fechar, sair e trocar de personagem.
- [x] Estados vazios com mensagem + ação (Elenco, Criados, busca, Estrutura, Problemas); cursor de espera
  ao abrir a Galeria.
- [x] Onde o usuário está: área ativa na barra, aba ativa, breadcrumb, item selecionado.
- [x] Ícones de um só conjunto (Segoe MDL2 via `theme.I`), sem emoji.

## Testes rodados na fase 6

- `f6focus`: Tab mostra o contorno; Enter/Espaço acionam ToolButton, Button, Check e Radio; o contorno sai ao perder o foco.
- `f6_i18n`: app aberto em inglês, percorrendo janela, todas as áreas, as 7 abas da ficha, Gerenciar,
  botão direito, paleta e editor. Sobram só "Português (Brasil)" (nome do idioma) e nomes de personagens.
- `f1check`, `f4dbg` e `f5test` (escuro e claro): sem erros.
- `python -m spawner` e `python -m creator` abrem sozinhos, sem importar `app.py`.
