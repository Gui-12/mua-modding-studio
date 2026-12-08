# Auditoria de UI/UX — MUA Studio (todos os módulos)

Feita em 2026-12-02 abrindo cada módulo de verdade (capturas de tela a 1920×1080) e lendo o código de UI.
O app principal já passou pelo redesenho (`REDESIGN_RELATORIO.md`). Os módulos separados **não** passaram:
ficaram com o visual antigo e com problemas que o app principal já resolveu.

Cobertura: App principal (Elenco, Ficha › Poderes), Galeria (Skins e HUDs, Roster), Editor de áudio, Mixer de animações,
Editor de Imagem, Criar personagem, Spawner, Simulations, Diálogos, Lugares, Loadscreens, Músicas, Vídeos.
Não vistos em tela: Mannequin, Palco 3D, Visualizador de IGB, Maptex, Automap (só lidos no código).

Legenda de prioridade: **P1** = atrapalha o uso agora · **P2** = polimento que muda a percepção · **P3** = refinamento.

---

## 1. Problemas que se repetem em vários módulos (resolver uma vez, ganhar em todos)

| # | Problema | Onde aparece | Prio |
|---|---|---|---|
| T1 | **Painel direito "morto" quando nada está selecionado.** Mostra "Escolha X à esquerda" mais campos vazios e botões ativos (Salvar, Aplicar, Ouvir, Exportar…). Não diz o que fazer nem bloqueia ações sem sentido. | Lugares, Loadscreens, Músicas, Vídeos, Diálogos, Simulations, Spawner | **P1** |
| T2 | **Botões sem hierarquia e em excesso.** 6–9 botões do mesmo peso em fila, quebrando linha ("Atualizar pacote do mapa" sozinho na 2ª linha). Ações destrutivas ou raras iguais às comuns. | Músicas (7), Vídeos (7), Diálogos (8), Spawner (7), Skins (11 só na coluna esquerda) | **P1** |
| T3 | **Texto e botões cortados.** Cabeçalhos de coluna truncados ("Quem ch", "Duraçã", "C…"), botões cortados na base, botão "ar t" (era "Selecionar tudo"), "usado por attacklig…". | Vídeos, Áudio, Mixer, Simulations, Roster, Skins | **P1** |
| T4 | **Tamanho inicial pequeno e sem tamanho mínimo.** Janelas abrem em ~1480×775 e o conteúdo é cortado em vez de rolar; só a Galeria define `minsize` nos painéis. Nenhuma lembra tamanho/posição. | Todos os módulos | **P1** |
| T5 | **Sem estado de carregamento visível.** Vídeos mostra lista vazia com "Lendo os vídeos…" escondido no rodapé; Músicas abre com tudo recolhido. Falta skeleton/spinner na área da lista. | Vídeos, Músicas, Diálogos (1255 conversas), Lugares | **P2** |
| T6 | **Esc não fecha janelas/diálogos** (0 binds de `<Escape>` em quase todos os módulos; só o app e o Editor de Imagem têm). Enter também não confirma. | Todos os módulos separados | **P2** |
| T7 | **Cada módulo tem seu próprio cabeçalho e rodapé de ajuda.** Alguns têm ícone + título + subtítulo (Lugares), outros só título (Skins, Áudio, Mixer). Textos de ajuda longos em cinza no rodapé, que ninguém lê. | Todos | **P2** |
| T8 | **Abas "Guia" como texto corrido** dentro de cada módulo. Documentação virou aba em vez de ajuda contextual (tooltip, "?" ao lado do campo, painel recolhível). | Músicas, Vídeos, Spawner, Simulations, Criar | **P3** |
| T9 | **Cores fixas no código** (`#c0e678`, `#0d161f`, `#8d9eac`…) em Galeria/Roster/Spawner/Imagem: não acompanham o tema claro e escapam do sistema de tokens. | Galeria (16), Imagem (40), Spawner (10) | **P2** |
| T10 | **Pouco feedback pós-ação.** Quase tudo usa `messagebox` modal (≈300 chamadas no total). Falta toast não bloqueante com "Desfazer" para ações reversíveis (aplicar nome, trocar tela, trocar NPC). | Todos | **P2** |
| T11 | **Tooltip quase inexistente fora do app** (1 por módulo). Botões como "Trocar nome interno…", "Trocar número da skin…", "Pôr retratos no mapa" não explicam a diferença entre si. | Skins, Diálogos, Spawner | **P2** |
| T12 | **Combos vazios sem rótulo de ajuda** ("Personagem-base", "Herói", "Arena", "Chefe", "Zonas", "NPC novo"): caixa em branco sem placeholder tipo "Escolha…". | Criar, Simulations, Loadscreens, Spawner, Áudio, Mixer | **P2** |
| T13 | **Listas sem busca com destaque, sem ordenação e sem contagem do filtro.** Colunas não ordenáveis; o filtro não destaca o trecho achado. | Todos os módulos com árvore | **P3** |

---

## 2. Por módulo

### App principal (Elenco, Ficha)
Bom. Barra de atividades, breadcrumb, inspetor e atalhos estão no nível de IDE. Sobra:
- **P1** Nomes repetidos sem desambiguação: "Captain Marvel" aparece duas vezes (Shazam / CaptainMarvel) e só o nome interno diferencia, à direita e em cinza. Mostrar o nome interno em destaque quando houver repetição.
- **P2** Tela "Início" fica metade vazia depois de ler os 3 passos; transformar em painel útil: **projetos recentes, último arquivo editado, personagens com problemas, atalho "Continuar de onde parou"**.
- **P2** Legenda de status (no jogo / fora do jogo / outro jogo / criado / NPC sem combate) ocupa 3 linhas fixas no rodapé do Elenco; virar um ícone "?" ou tooltip, devolvendo ~60 px de lista.
- **P2** Ficha › Poderes: inspetor com muita coisa empilhada (nome, descrição, tipo, texto bruto, efeitos, liberação) e o bloco de ordem cortado na base. Agrupar em seções recolhíveis; "Salvar/Desfazer" só habilitados quando houver alteração.
- **P2** Texto bruto `%batman_p2_dmg $DMG_PHYSICAL | …` no inspetor é cru: mostrar como **chips de variáveis** ou numa caixa mono rotulada "Texto original".
- **P3** Abas da Ficha: "Poderes" está desalinhada 2–3 px das outras (sublinhado desloca o texto).
- **P3** Em "Problemas no arquivo", "0 erros / 0 avisos" em caixas mono tem peso visual demais quando está tudo bem; esconder o contador quando 0.

### Galeria › Skins e HUDs
Maior ganho de produtividade do app, mas a tela mais sobrecarregada.
- **P1** Coluna esquerda com **11 botões** em grade irregular (larguras diferentes, linhas com 1 botão). Reorganizar em: ações do traje selecionado (Renomear, Trocar skin, Trocar HUD, Trocar tela de loading) numa barra/menu contextual; ações do personagem (Adicionar traje, Importar pacote, Guarda-roupa, Mannequin) em menu "Mais ▾". Botão direito na linha do traje com o mesmo conjunto.
- **P1** Rodapé do viewport cortado e apertado: "Excluir partes desmarcadas…", "Partes:", "Animação:", "Tocar", "Espelhar", "Frente/Lado/Costas", "Arame", "Textura", "Salvar PNG" em 4 linhas. Fazer **toolbar flutuante sobre o viewport** (câmera, wireframe, textura) e deixar a animação em barra única estilo player.
- **P1** "Trocar número da skin", "Trocar nome interno" e "Trocar skin" têm nomes parecidos e consequências diferentes; renomear com verbo + objeto claro e tooltip explicando o risco.
- **P2** Viewport 3D sem fundo/grade/sombra: o modelo "flutua". Fundo gradiente + chão + luz melhora muito a leitura. Estatística "12.597 vértices…" em cinza minúsculo → chip discreto sobre o canto.
- **P2** Coluna direita: duas pré-visualizações grandes (HUD e imagem inteira) em empilhamento vertical que empurra a 3ª para fora da tela. Usar abas ou seções recolhíveis com miniatura + "ampliar".
- **P2** Texturas do HUD aparecem em cores trocadas (verde/ciano em vez da cor real). Se for só preview, o usuário vai achar que o arquivo está errado; mostrar aviso "prévia aproximada" ou corrigir a ordem de canais.
- **P3** Seletor de personagem no topo é combo longo; trocar por campo de busca com lista (digitar e filtrar).

### Galeria › Roster do menu
- **P1** Painel direito mistura 3 coisas (disposição, lugar selecionado, banco). O botão "Colocar no lugar selecionado" fica cortado na base. Dividir em abas "Lugar" / "Banco".
- **P2** Botões "Skins e HUDs…", "Verificar…", "Mandar para o banco", "Mover…", "Ficha" aparecem em cinza (parecem desabilitados) mesmo antes de selecionar; deixar claro o estado desabilitado e habilitar ao clicar num lugar.
- **P2** Retratos com número sobreposto são bons, mas sem nome ao passar o mouse. Tooltip com nome + nome interno + estado.
- **P2** Arrastar para trocar não tem pré-visualização do destino nem desfazer. Realce do alvo e toast "Trocado 3 ↔ 17 · Desfazer".
- **P3** Linha divisória "lado esquerdo/direito" é só texto; dar fundo diferente a cada metade.

### Editor de áudio
- **P1** Layout de duas colunas mostra o lado direito vazio o tempo todo; no uso mais comum (editar um banco) metade da janela é espaço morto. Começar com 1 painel e um botão "Comparar com outro banco" que abre o 2º.
- **P1** Barras de botões cortadas e com rótulo truncado (`ar t`, linha 2 de botões fora da tela). Mover ações para barra de ferramentas única + menu de contexto na linha.
- **P2** "Copiar >>", "<< Copiar", "Mover >>", "<< Mover" como texto com `>>`: usar setas com ícone e tooltip "Copiar para a direita".
- **P2** Verde vs. branco nas linhas sem legenda. Se verde = "novo/alterado", dizer isso e permitir filtrar.
- **P2** Texto de instrução longo no rodapé cobre 2 linhas; transformar em estado vazio com ilustração no painel vazio.
- **P3** Reprodução sem barra de progresso nem waveform; mostrar forma de onda minúscula na linha selecionada.

### Mixer de animações
- **P1** Visual mais "cru" do app: texto monoespaçado em colunas sem cabeçalho, sem linha de seleção distinta, sem separação entre nome da animação / nome no jogo / "usado por". "usado por…" truncado.
- **P1** Mesmo problema do Áudio com o lado direito vazio.
- **P2** Trocar o texto por tabela (Treeview) com cabeçalhos, ordenação e coluna "usado por" com tooltip completo.
- **P2** Botão "Visualizar" em azul parece ação principal, mas a principal é Copiar. Hierarquia invertida.
- **P3** Pré-visualização embutida da animação (já existe "Testar golpe" no app) em vez de só abrir janela.

### Editor de Imagem
Mais completo e consistente. Sobra:
- **P2** Paleta de cores com 2 linhas de cores aleatórias sem agrupamento; adicionar "recentes" e "do tema do personagem".
- **P2** Painel "Prévia (cartão do personagem)" vazio e grande no documento novo; mostrar só quando for HUD, ou minimizar.
- **P2** Barra de opções do Pincel mistura tamanho/dureza/opacidade/fluxo com checkbox "Lápis" sem separadores; agrupar com divisórias e usar sliders com preview.
- **P3** Tamanho padrão do documento novo 256×256 ampliado a 300% sem aviso; sugerir presets (HUD 128, cartão, loadscreen) ao criar.
- **P3** Botão "Abrir no PhotoCraft" isolado no topo direito sem contexto.

### Criar personagem do zero (assistente)
- **P1** Etapa 1 abre com combo vazio e um grande bloco de texto mono "Escolha um personagem…" que parece erro. Mostrar **cards de personagens-base com foto e resumo** (animações, estilo) em vez de combo + texto.
- **P2** Passos do assistente sem indicador de conclusão (✓), validação por etapa nem barra de progresso. Mostrar etapa completa/pendente/com erro.
- **P2** Faixa azul de informação no topo ocupa 2 linhas em toda etapa; ícone "i" já basta para as dicas repetidas.
- **P2** "Voltar/Próximo" sempre na base, bom; adicionar "Pular" onde a etapa é opcional e resumo final com **checklist e prévia visual**.
- **P3** Abas do topo (Assistente, Catálogo, Editar poderes, Insight, FAQ) misturam fluxo e ferramentas avulsas.

### Spawner (Trocar NPC do mapa)
- **P1** 7 botões de ação na mesma fila + linha de "Quantidade de pontos (experimental)" + tabela, tudo sem agrupamento. Separar: **escolher NPC → aplicar** (principal) / **desfazer** / **avançado**. "Experimental" deve ser etiqueta visível, não texto cinza.
- **P1** Painel de prévia no rodapé minúsculo e vazio; ou dá mais espaço ou recolhe.
- **P2** Árvore de mapas por ato com nomes técnicos (atlantis, heli, mandarin) sem nome amigável nem miniatura do mapa.
- **P2** Colunas "monster_name" e "Scripts do spawner" com nomes internos; ocultar por padrão em "modo simples".
- **P2** Os botões "Guardar no cenário…" e "Aplicar no mapa" deveriam mostrar quantidade de alterações pendentes e ser desabilitados quando 0.
- **P3** Cores de NPC fixas em hexadecimal.

### Simulations
- **P1** Ficha com campos soltos em grade e rótulos desalinhados à esquerda; botão cortado ao lado de "Arena" (cortado na borda direita); campos numéricos sem unidade nem faixa válida.
- **P1** Lista tem coluna "C…" cortada; cores amarelo/branco/laranja significam coisas diferentes e a legenda é só uma linha.
- **P2** Oito abas (Ficha, Objetivo, Inimigos e mapa, Falas, Disco, Catálogo, Prévia, Histórico, Guia) com ordem que não segue o fluxo. Dar ordem de passos ou agrupar.
- **P2** "Descartar alterações" e "Aplicar e gravar" sempre ativos mesmo sem alteração; adicionar indicador de "alterado ●".
- **P2** Campo "Situação" em área vazia grande, sem rótulo de ajuda.
- **P3** "◄ esconder lista" bom; adicionar atalho e lembrar.

### Diálogos
- **P1** Barra de 8 botões (Salvar, Recarregar, + Fala, + Resposta, + Escolhas, + FIM, Nova conversa, Como escrever) com Salvar misturado a inserções. Separar "Arquivo" de "Inserir" (menu ou barra de blocos).
- **P1** Editor central é só uma caixa de texto; **sem destaque de sintaxe visível**, sem numeração de linha e sem validação em tempo real. (O app principal tem painel Problemas; Diálogos não.)
- **P2** Painel direito vazio sem estado ("Quem fala nesta conversa…" + tabela sem linhas).
- **P2** Filtro com texto "Filtrar (Enter busca nas falas; @No…" cortado; dica explicando sintaxe `@Nome` truncada.
- **P2** 1255 conversas em árvore de 3 níveis sem busca com contagem de resultados.
- **P3** Checkbox "gravar também no .itab" está em linha própria cinza; deveria ser opção de salvar (menu do botão).

### Lugares
- **P1** Painel direito: grande área escura vazia ("Imagem do ponto de extração") com campo de nome e botão "Aplicar o nome novo" ativos sem seleção.
- **P2** Verde/azul com ✦ para ponto de extração/base só explicados no rodapé; usar chips ("extração", "base") com legenda no cabeçalho da coluna.
- **P2** Colunas "Lugar" e "Mapa" sem ordenação; mapa em cinza sem hierarquia.
- **P3** Pré-visualização da imagem do ponto de extração sem zoom/trocar imagem direto na prévia (arrastar e soltar).

### Loadscreens
Melhor dos módulos separados (grade com miniaturas).
- **P2** "Personagens 19 +196" é enigmático; usar "19 (+196 sem tela)".
- **P2** Painel direito: ações (Editar, Trocar, Exportar, Abrir pasta) aparecem sem seleção; mostrar a imagem grande selecionada no topo do painel.
- **P2** Combo de zonas vazio sem placeholder; "Usar esta tela na zona" e "Tirar a tela da zona" parecem iguais.
- **P3** Cards da grade com número e nome em duas linhas: ao passar o mouse mostrar ampliação; ordenação (número / nome / ato).
- **P3** Arrastar uma imagem do Explorer para o card para trocar.

### Músicas
- **P1** Abre com todas as 7 seções recolhidas e lista vazia (sem expandir o Ato 1 nem lembrar a última faixa). Painel direito: retângulo vazio gigante (onde deveria estar a forma de onda/player) e 7 botões ativos.
- **P1** Sem player real: faltam play/pausa, barra de progresso, volume, loop. "Ouvir" e "Ouvir camada 2" são botões soltos.
- **P2** Colunas "Duração" e "Faixas" cortadas à direita; sem ordenação.
- **P2** Checkbox "mostrar os sons ambientes" marcado por padrão polui; usar filtro de tipo (música / ambiente).

### Vídeos
- **P1** Abre com lista vazia durante a leitura (alguns segundos) e só diz "Lendo os vídeos…" no rodapé. Skeleton + barra de progresso.
- **P1** Cabeçalhos "Quem ch" cortados; área de vídeo ocupa só ~60% do painel e não escala.
- **P1** 7 botões (Editar no FilmCraft, Trazer, Assistir, Trocar, Exportar MP4, Recomeçar o projeto, Abrir pasta) com "Assistir" — a ação mais comum — como a menor. "Recomeçar o projeto" é destrutivo e tem o mesmo peso.
- **P2** Sem miniatura (frame) na lista nem na pré-visualização.

### Maptex / Automap / Mannequin / Palco 3D / Visualizador de IGB
Lidos no código, não vistos em tela.
- **P2** Maptex e Automap não têm tooltips, nem `<Escape>`.
- **P3** Mannequin (791 linhas de UI) e Palco 3D seguem o padrão da Galeria: aplicar T2/T3/T4 de lá.

---

## 3. Recomendações de produto (por impacto)

### Fase A — "Kit de módulo" compartilhado (resolve T1, T2, T3, T4, T6, T7, T12)
1. **`theme.ModuleWindow`**: cabeçalho padrão (ícone, título, subtítulo, ações à direita), `minsize`, restaurar tamanho/posição (`settings.json`), Esc fecha, F1 abre a ajuda do módulo.
2. **`theme.EmptyState(icon, titulo, texto, acao)`**: substitui "Escolha X à esquerda". Esconde o formulário até haver seleção.
3. **`theme.ActionBar`**: 1 primária + até 3 secundárias visíveis + "Mais ▾" para o resto; ações destrutivas no fim em vermelho; botões desabilitados quando não há seleção.
4. **`theme.Table`**: Treeview com cabeçalhos que não cortam, ordenação, largura mínima, tooltip na célula truncada e destaque do filtro.
5. **`theme.Toast` + Desfazer** para trocar `messagebox.showinfo` por feedback que não bloqueia.

### Fase B — Módulos separados ao novo padrão (ordem sugerida)
1. Músicas e Vídeos (maiores problemas, módulos pequenos, ganho imediato com player/miniaturas).
2. Lugares, Loadscreens, Diálogos.
3. Simulations e Spawner.
4. Áudio e Mixer (painel único + "comparar").
5. Galeria (Skins, Roster) e Criar personagem (cards de base).

### Fase C — Refinos de produto
- Tela de Início com recentes e pendências.
- Prévia 3D com fundo/luz/grade e toolbar flutuante.
- Tema claro validado em todos os módulos (remover os hexadecimais fixos).
- Ajuda contextual (`?` + tooltips) no lugar das abas "Guia".

---

## 4. Rápidos (menos de 1 h cada)
- Binding de `<Escape>` + `minsize` em todas as janelas.
- Desabilitar botões sem seleção em Lugares/Loadscreens/Músicas/Vídeos/Diálogos.
- Corrigir os cabeçalhos truncados e o botão "ar t".
- "Personagens 19 +196" → texto claro; placeholder "Escolha…" nos combos vazios.
- Desambiguar nomes repetidos no Elenco.
- Tornar "Assistir" (Vídeos) e "Copiar" (Áudio/Mixer) as primárias.
- Recolher a legenda de status do Elenco num tooltip.
