# Prompt: reorganização de UI/UX do MUA Studio (implementação real)

> **Como usar:** entregue este arquivo inteiro ao seu agente de visual/frontend, que deve trabalhar dentro de `tools\MUAStudio`.
> Abra o mockup junto com ele: **https://claude.ai/artifact/8wmrNh5DJYcwWpFDD7qfCV** (página **V3** = alvo; V1 tem o mapa "antes × depois" e a tabela "Onde cada função foi parar").
> Se o agente não abrir links, mande prints da V3 nas abas Poderes, Verificar e com o diálogo "Alterações não salvas" aberto.

---

## 1. Papel e missão

Você é um engenheiro de UI sênior especializado em **Python + Tkinter/CustomTkinter** para apps desktop Windows.
Sua missão é **reorganizar a interface** do MUA Studio (IDE de modding de *Marvel: Ultimate Alliance*) seguindo o mockup V3, **sem alterar o que nenhuma função faz**. O problema atual não é falta de recurso, é excesso de lugares: as mesmas ações aparecem em 3–5 menus diferentes, com nomes diferentes, e funções grandes (Galeria) estão enterradas em itens de menu.

Princípio do redesenho: **organizar pelo objeto em que o usuário está trabalhando** (personagem › poder; jogo; assets; criar), e **cada ação existir uma vez, no escopo certo**, com atalhos e paleta de comandos para achar qualquer coisa.

---

## 2. O projeto (leia antes de mexer)

| Item | Detalhe |
|---|---|
| Stack | Python 3, Tkinter + **CustomTkinter vendorizado** em `vendor/pylibs` (não instalar nada global). Windows. |
| Entrada | `Run MUA Studio.bat` → `app.py` (`class App(th.ctk.CTk)`, ~2.950 linhas). |
| Tema | `theme.py`: dicionários `_DARK` e `_LIGHT` (chaves `BG, PANEL, SURFACE, LINE, HOVER, FG, DIM, FAINT, STRONG, ACCENT…, SEL, ST_GAME, ST_OUT, ST_OTHER, ST_CREATED…`) aplicados via `globals().update(_P)`; troca ao vivo em `switch_mode()`. Fontes: `UI = ("Segoe UI", 10)`, `CODE/MONO = Consolas`. Componentes prontos: `ToolButton`, `Toolbar`, `CommandPalette`, `Header`, `StatusBar`, `SearchEntry`, `Banner`, `Button`, `chip`, `card`, `CardGrid`, `ScrollFrame`, `panel_header`, `dot()/square()` com `_PAINTERS`. |
| Idioma | `i18n.py` traduz **na hora em que o texto chega ao widget**, usando como chave o **texto exato em português** do código. Tabela em `lang/en.json` (`{"strings": {"texto pt": "text en"}}`; `{}` marca valores inseridos). **Todo texto novo em PT precisa de entrada em `lang/en.json`**, senão fica em português no modo inglês. |
| Lógica (NÃO MEXER) | `ops.py`, `transfer.py`, `project.py`, `xmlb.py`, `zsnd.py`, `anims.py`, `galeria/core.py`, `galeria/igb.py`, `galeria/anim.py`, `galeria/fx.py`, `spawner/core.py`, `creator/builder.py`, `creator/powers.py`, `creator/knowledge.py`. |
| Telas (pode mexer) | `app.py`, `theme.py`, `extras.py` (diálogos), `audio_ui.py`, `galeria/ui.py`, `spawner/ui.py`, `creator/wizard.py`, `creator/powers_ui.py`, `lang/en.json`. |
| Módulos à parte | `galeria`, `spawner` e `creator` são **importados na hora** (`App.galeria(fn, *a)`, `App.npc_spawner`, `App.character_creator`). `spawner` e `creator` também rodam **sozinhos** (`python -m spawner`, `python -m creator`, `.bat` próprios): não podem passar a depender de `app.py`. |
| Paleta de comandos | `App.palette_items()` (≈linha 1879) monta a lista a partir dos menus do cabeçalho + `stat_menu` + extras + fichas/powerstyles. |
| Settings | `settings.json` (`lang`, `theme`, `other`, `loose`). Manter compatível; chaves novas são opcionais com padrão. |
| Versionamento | A pasta tem `.git`. **Crie a branch `redesign-ui` antes de começar** e faça **um commit por fase**. |

### Onde estão hoje as ações (para você localizar no código)
- Menu **Arquivo** (≈777–786), **Editar** (≈789–792), **Ferramentas** (≈795–815, 19 itens), **Idioma**/**Tema** (≈818–826), montados em `App._build()`.
- **Toolbar** (≈836–871): Salvar e compilar, Copiar poder, Cores do arquivo, Ficha, Explicar poder, dropdown **Herostat / NPCStat** (`self.stat_menu`, 7 itens), Mixer, Editor de áudio, Efeitos e models, Comandos, Localizar.
- **Sidebar**: `ttk.Notebook` com 6 abas (`main` Heróis, `npc` NPCs, `created`, `other`, `loose`, Arquivos) (≈883–940).
- **Botão direito** em personagem/poder/NPC/arquivo: `App._char_menu` (≈1470–1545). Herói = 17 itens, NPC = 12, poder = 6.
- **Botão direito no editor**: método do editor (≈415–453). **Aba**: ≈1683. **Blocos**: ≈1753.
- **Ficha**: `SheetTab` + `App.open_sheet()` (≈2143).

---

## 3. Regras invioláveis

1. **Não altere comportamento.** Nenhuma regra de leitura/escrita de arquivo, compilação, backup, transferência ou cálculo muda. Você só muda **onde** e **como** as funções são chamadas e exibidas. Se uma tela precisar de um dado que hoje não existe, **pare e pergunte**.
2. **Nenhuma função some.** Toda ação listada na seção 8 tem que continuar acessível (menu, botão, aba ou paleta). Ao final, entregue a tabela preenchida provando isso.
3. **Atalhos atuais continuam valendo:** Ctrl+S, Ctrl+Shift+S, Ctrl+O, Ctrl+W, Ctrl+T, Ctrl+F, Ctrl+H, Ctrl+K, Ctrl+Shift+K, F1, F12/Ctrl+clique, Ctrl+Shift+P, Del, Ctrl+C.
4. **Tema claro continua funcionando**, inclusive a troca ao vivo (`switch_mode`). Toda cor nova entra nos dois dicionários.
5. **i18n**: todo texto novo em PT ganha a tradução em `lang/en.json`. Não traduza nomes internos (`absolsm_p3`, `power3`, nomes de arquivo).
6. **Galeria/Spawner/Creator** continuam carregados só quando usados e sem importar `app.py`. Se a pasta do módulo faltar, o resto do app abre normal (como hoje).
7. **Performance**: nada de recriar a árvore inteira a cada clique; reaproveite `fill_characters()`/`fill_npcs()` e o `_cache` do projeto.
8. **Um commit por fase**, app abrindo e funcionando ao fim de cada uma.

---

## 4. Design tokens (perfil "Developer Tool / IDE" da skill ui-ux-pro-max)

### 4.1 Cores: mapear nas chaves existentes do `theme.py`

| Chave | Escuro (novo) | Uso | Claro (sugestão; validar contraste) |
|---|---|---|---|
| `BG` | `#0F172A` | fundo do editor/ficha | `#FFFFFF` |
| `PANEL` | `#131B2E` | sidebar, toolbar, inspetor | `#F4F6FA` |
| `SURFACE` | `#1B2336` | cards, botões secundários, diálogos | `#E9EDF3` |
| `LINE` | `#24304A` | divisórias | `#D5DBE5` |
| *(nova)* `CTRL_BORDER` | `#475569` | borda de botões/campos | `#A7B0BE` |
| `HOVER` | `#1E293B` | hover / item ativo da barra de atividades | `#DDE3EC` |
| `FG` | `#F8FAFC` | texto | `#0F172A` |
| `DIM` / `FAINT` | `#94A3B8` | texto secundário (contraste ≥ 4.5:1 sobre PANEL) | `#475569` |
| `SEL` | `#1E3A5F` | seleção em listas | `#D6E4FF` |
| `ACCENT` | `#3B82F6` | indicador de ativo, links, slider | `#2563EB` |
| *(nova)* `PRIMARY` / `ON_PRIMARY` | `#22C55E` / `#0F172A` | **só** o botão "Salvar e compilar" | `#15803D` / `#FFFFFF` |
| `ERR` | `#EF4444` (texto `#F87171`) | erro, ação destrutiva | `#DC2626` |
| *(nova)* `CHROME` | `#0B1120` | cabeçalho, barra de atividades, status bar | `#E9EDF3` |
| Foco | contorno **branco** 2px (escuro) / `#1D4ED8` (claro) | foco de teclado | |

**Status dos personagens (forma + cor, nunca só cor):**

| Status | Forma | Escuro | Claro |
|---|---|---|---|
| no jogo | ● círculo cheio | `#22C55E` | `#16A34A` |
| fora do jogo | ○ anel | `#94A3B8` | `#64748B` |
| outro jogo | ■ quadrado | `#F59E0B` | `#B45309` |
| criado | ◆ losango | `#A78BFA` | `#7C3AED` |

Implementar adicionando `"ring"` e `"diamond"` ao `_PAINTERS` (ao lado de `_paint_dot`/`_paint_sq`) e mantendo `ST_*` nos dois temas. A legenda da sidebar mostra as 4 formas com texto.

### 4.2 Tipografia
- Interface: **IBM Plex Sans** → se não estiver instalada (`tkinter.font.families()`), usar **Segoe UI**. Não embutir instalador de fonte.
- Código, nomes internos, atalhos, arquivos: **JetBrains Mono** → fallback **Consolas**.
- Tamanho mínimo de texto: **9 pt** (`UI_XS = 8` deixa de ser usado em texto legível). Corpo 10 pt; títulos de ficha 15–16 pt bold.

### 4.3 Espaçamento e tamanhos
- Escala de 4 px (`th.px()` para DPI): 4 / 8 / 12 / 16 / 24.
- Botões ≥ 32 px de altura; linhas de lista de poderes ≥ 40 px; itens da sidebar ≥ 28 px.
- Raio: botões 7 px, cards 10 px, diálogos 12 px.

---

## 5. Layout alvo (V3)

```
┌ Cabeçalho (CHROME): logo · Arquivo Editar Ver Ajuda · [Personagem › Aba › Poder] · ● Backup automático ativo ┐
├ Toolbar (PANEL): [▶ Salvar e compilar Ctrl+S] │ Poder: X  [Copiar para… Ctrl+T] [Explicar F1] [Testar golpe]  ……  [Buscar ação, personagem ou arquivo…  Ctrl+Shift+P] ┤
├─────┬──────────────┬─────────────────────────────────────────────┬──────────────┤
│Barra│ Painel da    │ Abas do editor (arquivo ● não salvo, Ficha) │              │
│ de  │ área ativa   │ Cabeçalho da ficha: avatar, nome, nome      │  INSPETOR    │
│ativi│ (lista de    │ interno, status, [Gerenciar ▾]              │  do poder    │
│dades│ personagens  │ Abas: Visão geral · Poderes · Skins e HUDs ·│  selecionado │
│ 72px│ ou cards de  │ Animações · Sons · Arquivos · Verificar     │  330px       │
│     │ ferramentas) │ Conteúdo da aba                             │              │
│     │ 270px        ├─────────────────────────────────────────────┤              │
│     │              │ Problemas (0 erros · 0 avisos + mensagem)   │              │
└ Status bar (CHROME): Projeto · nº personagens · arquivos não salvos · F12 ┘
```

### 5.1 Cabeçalho
- Menus: **Arquivo**, **Editar**, **Ver**, **Ajuda**. *Idioma* e *Tema* saem do topo e vão para **Ver › Tema** / **Ver › Idioma** e para **Ajustes**.
- Breadcrumb clicável: `Personagem › Aba da ficha › Poder selecionado`.

### 5.2 Toolbar
- **Fixo à esquerda:** `Salvar e compilar` (único botão `PRIMARY` verde do app inteiro, com ícone ▶).
- **Contextual (meio):** aparece **só** quando há personagem/poder selecionado: rótulo `Poder: <nome>` + `Copiar para…` (Ctrl+T), `Explicar` (F1), `Testar golpe`. Sem seleção: some o grupo.
- **Direita:** campo-botão `Buscar ação, personagem ou arquivo…  Ctrl+Shift+P` (abre a `CommandPalette` existente).
- **Saem da toolbar:** Cores do arquivo, Ficha, dropdown Herostat/NPCStat, Mixer, Editor de áudio, Efeitos e models, Localizar (continua no Ctrl+F do editor).

### 5.3 Barra de atividades (nova, à esquerda, 72 px)
Botões verticais com ícone + rótulo (≥ 9 pt), indicador de ativo = barra de 3 px `ACCENT` à esquerda + fundo `HOVER`. `aria`-equivalente: tooltip com o nome completo.

| Área | Rótulo | Painel lateral mostra |
|---|---|---|
| Personagens | **Elenco** | busca + combobox **Origem** (Todos, Jogo, NPCs, Criados, Outro jogo, Avulsos, com contagem) + lista única + legenda de status |
| Jogo | **Jogo** | cards: Herostat, NPCStat, Roster visual, Palco do menu (3D), Trocar NPC do mapa |
| Assets | **Assets** | cards: Visualizador de IGB, Texturas de IGB, Efeitos e models, Pacote de skins, Cores do arquivo |
| Criar e distribuir | **Criar** | cards: Criar personagem do zero, Clonar personagem / novo mod, Instalar personagem (pasta/ZIP), Compilar / exportar |
| Explorador | **Explorar** | a árvore de arquivos que hoje é a aba "Arquivos" |
| *(rodapé)* | **Ajustes** | Tema, Idioma, Abrir pasta de backups, Reler o herostat, caminho do Insight |

Cada card = título + 1 linha de descrição; clique chama **a função existente** (ex.: `lambda: self.galeria("open_roster")`).

### 5.4 Sidebar "Elenco"
- Substitui as 6 abas do `ttk.Notebook` por **uma** `Treeview` + `Combobox` "Origem". Manter os botões que hoje ficam no topo das abas *Criados/Outro jogo/Avulsos* ("Clonar…", "Carregar pasta de outro jogo…", "Adicionar personagem (pasta)…", "Limpar lista") **dentro do filtro correspondente** (aparecem quando a origem é selecionada) **e** na área Criar.
- Cada linha: forma de status + nome + nome interno (mono, `DIM`).
- Duplo clique/Enter = **abrir a ficha** (ação padrão). A árvore expandível atual (Ficha, Herostat, Talentos, Powerstyle, Poderes, Entidades, Efeitos, Pacotes) passa a viver na aba **Arquivos** da ficha; manter a expansão na sidebar é opcional (decidir com o dono se fizer falta).

### 5.5 Ficha do personagem (centro): vira o "hub"
Cabeçalho: avatar com iniciais (cor de `char_color()`), nome (16 pt bold), nome interno (mono) · status (forma + texto) · skins. Botão **Gerenciar ▾** (Clonar, Compilar, Verificar arquivos, Trocar número interno, separador, *Excluir personagem criado…* em vermelho e só para criados).

Abas (`ttk.Notebook` estilizado, indicador inferior de 2 px `ACCENT`):

| Aba | Conteúdo | Chama (existente) |
|---|---|---|
| Visão geral | resumo: nome, nº interno, status, contagem de poderes/skins/pacotes + ações rápidas | `open_herostat`, `renumber_character`, abrir pasta |
| **Poderes** (padrão) | lista ordenada (= ordem de liberação) com alça ⋮⋮, posição, nome, tipo (chip), `talento → move`; seleção alimenta o **inspetor** | dados que a ficha atual já lê |
| Skins e HUDs | estado vazio + botão "Abrir Skins e HUDs" (fase 4a) | `self.galeria("open_skins", char)`, `galeria("open_icons", char)` |
| Animações | estado vazio + "Abrir Mixer neste personagem" | `self.anim_mixer(char)` |
| Sons | estado vazio + "Abrir banco de som" | `self.audio_editor(char)` |
| Arquivos | a árvore de arquivos do personagem (a mesma que hoje expande na sidebar) | `open_file(...)` |
| Verificar | "Ainda não verificado" + "Verificar agora" | `self.galeria("check_character", char)` |

> Fase 4a = cada aba é um **lançador** da janela atual já filtrada no personagem (baixo risco). Embutir as janelas dentro das abas fica para uma fase futura, se o dono pedir.

### 5.6 Inspetor do poder (direita, 330 px; só na aba Poderes)
1. Rótulo "INSPETOR", nome (14 pt bold), `talento → move · tipo` (mono).
2. Descrição (texto do talento).
3. **Liberação: Nº de N** + botões **↑ / ↓** (desabilitados no topo/fim) e atalhos **Alt+↑ / Alt+↓** na lista. *Requisito de acessibilidade: arrastar nunca pode ser a única forma de reordenar.* Use a mesma lógica que hoje "Organizar poderes (níveis e tiers)" usa para gravar a ordem; se não houver função reutilizável para trocar duas posições, **pergunte** antes de criar.
4. **Ajuste fino (% do original)**: Dano, Custo de energia, Duração (e os demais que o creator já suporta). **Reutilize o componente de sliders de `creator/powers_ui.py`**, mostrando valor no nível 1 e no máximo como lá. Não invente fórmula.
5. Ações secundárias: Testar golpe · Copiar para outro personagem… · Converter para NPC… · Abrir no powerstyle.
6. Separado, no fim: **Remover poder (talento + moves)…** (borda/texto `ERR`) → usa `extras.remove_power(app, char, talent, ask=True)`; o diálogo de confirmação deve dizer o que sai e que há backup.

### 5.7 Problemas e barra de status
- Painel Problemas recolhido por padrão; **abre sozinho** quando há erro; vazio mostra "Nenhum problema. Erros de ';' e de chaves aparecem aqui enquanto você digita."
- Status bar: `Projeto: <caminho> | N personagens no herostat | N arquivo(s) não salvo(s)` … `F12: ir para definição`.

### 5.8 Diálogos e estados
- **Alterações não salvas** (novo guard): ao trocar de personagem, fechar aba ou sair com aba suja (use `extras.dirty_tabs`) → diálogo "Alterações não salvas" com **Salvar e compilar** (primário verde) · **Descartar** · **Cancelar**. Aba suja mostra ● ao lado do nome.
- **Estados vazios** em toda aba/painel sem conteúdo: título, 1 frase do que aparece ali, 1 botão de ação.
- Feedback de operação longa (compilar, verificar, instalar): cursor de espera + texto na status bar; nunca congelar sem aviso.

---

## 6. Arquitetura: registro único de ações (`actions.py`, novo)

Hoje cada menu é montado à mão → rótulos divergem ("Skins e HUDs (ver skin e HUD, trocar)…" × "Skins e HUDs do personagem (ver, trocar, renomear)…") e duplicatas se multiplicam. Crie um registro único e gere **menus, toolbar, botão direito e paleta** a partir dele.

```python
# actions.py: só UI; não importa lógica pesada no topo
from dataclasses import dataclass, field
from typing import Callable, Optional

@dataclass
class Action:
    id: str                      # "power.copy"
    label: str                   # texto PT (chave do i18n)
    scope: str                   # "app" | "file" | "char" | "npc" | "power" | "game" | "asset" | "create"
    run: Callable                # recebe (app, ctx) e chama a função EXISTENTE
    shortcut: str = ""           # "Ctrl+T"
    group: str = ""              # submenu: "Abrir", "Poderes", "Visual", "Animação e som", "Gerenciar"
    danger: bool = False         # vai para o fim, em vermelho, com separador
    when: Callable = lambda app, ctx: True   # visível/habilitada?
    palette: bool = True         # aparece na Ctrl+Shift+P

REGISTRY: dict[str, Action] = {}
def register(a: Action): REGISTRY[a.id] = a

def build_context_menu(app, menu, scope, ctx):   # agrupa por group em submenus, danger por último
    ...
def palette_items(app, ctx):                     # substitui a lista manual de App.palette_items()
    ...
```

- `App.palette_items()` passa a usar `actions.palette_items()` + as entradas dinâmicas que já existem (abas abertas, fichas e powerstyles de cada personagem).
- `_char_menu` passa a chamar `build_context_menu(...)` com o escopo do item clicado.
- Galeria/Spawner/Creator: as ações só guardam `lambda app, ctx: app.galeria("open_skins", ctx.char)`; o import continua tardio.

### 6.1 Menus de botão direito (estrutura final)

**Personagem (herói/criado/avulso/outro jogo)**
```
Abrir ficha                         (negrito, ação padrão)
Abrir ›            Powerstyle · Talentos · Herostat · Entidades
Poderes ›          Copiar um poder daqui… · Receber poder de outro… · Organizar níveis e tiers… · Converter poder para NPC…
Visual ›           Skins e HUDs… · Ícones dos poderes… · Efeitos e models…
Animação e som ›   Mixer de animações… · Editor de áudio… · Testar golpes…
──────────
Gerenciar ›        Clonar / novo mod… · Compilar (salvar numa pasta)… · Verificar arquivos… · Trocar número interno…
Excluir personagem criado…          (só criados; vermelho)
```
**NPC**: Abrir ficha · Abrir › (NPCStat, Powerstyle) · Poderes › (Converter poder de herói para este NPC…) · Visual › · Animação e som › · **Onde aparece / usar em mapas…** · Gerenciar › (Compilar NPC…, Verificar…).
**Poder**: Explicar (F1) · Abrir no powerstyle · Abrir o talento · Testar · Copiar para… (Ctrl+T) · Converter para NPC… · separador · Remover poder… (vermelho).
**Arquivo .igb / efeito / model**: Abrir · Ver no visualizador de IGB · Editar texturas… · Copiar para outro personagem… · Renomear efeito… · Recolorir… · Mostrar na pasta.
**Editor (texto)**: mantém o atual (Copiar/Excluir blocos, FightMove, Ir para definição F12, Editar cor Ctrl+K, Localizar, Substituir), trocando os itens de poder pelas ações do registro.

---

## 7. Fases e critérios de aceite

| Fase | Entrega | Aceite |
|---|---|---|
| **0. Preparação** | branch `redesign-ui`; inventário das ações (seção 8) com o método que cada uma chama | tabela preenchida, app inalterado |
| **1. Registro + menus** | `actions.py`; botão direito agrupado (6.1); toolbar enxuta (5.2); cabeçalho Arquivo/Editar/Ver/Ajuda; paleta lendo do registro | nenhum menu de contexto com > 8 linhas de 1º nível; nenhuma ação duplicada no mesmo nível; todas as ações da seção 8 achadas pela Ctrl+Shift+P |
| **2. Tokens + Elenco** | cores/fontes da seção 4 nos dois temas; formas de status; sidebar única com "Origem" | troca escuro/claro ao vivo ok; contraste ≥ 4.5:1 em texto; status distinguível em escala de cinza |
| **3. Barra de atividades** | 5 áreas + Ajustes; painéis com cards | cada card abre a função certa; área ativa sinalizada; foco por teclado (Tab/Enter) |
| **4. Ficha com abas + inspetor** | abas 5.5 (lançadores); lista de poderes + inspetor 5.6 com ↑/↓ e sliders reaproveitados | reordenar por teclado grava a mesma ordem que o fluxo atual; remover pede confirmação; Galeria/Mixer/Áudio abrem já no personagem |
| **5. Guard + estados vazios** | diálogo "Alterações não salvas"; ● em aba suja; estados vazios; status bar com contagem | trocar de personagem/fechar/sair com aba suja sempre pergunta; nenhum painel vazio "mudo" |
| **6. i18n + polimento** | entradas novas em `lang/en.json`; revisão de tamanhos (≥ 9 pt), foco visível | modo inglês sem texto PT novo sobrando; checklist da seção 9 ok |

---

## 8. Mapa de funções (de onde → para onde)

| Função | Hoje (nº de lugares) | Novo lugar |
|---|---|---|
| Salvar e compilar | toolbar, Arquivo (2) | Toolbar fixo (único primário) + Arquivo |
| Copiar poder para outro | toolbar, Ferramentas, menu do poder, editor, herói (5) | Toolbar contextual + Inspetor + Poderes › |
| Explicar poder | toolbar, poder, editor (3) | Toolbar contextual (F1) + menu do poder |
| Ficha do personagem | toolbar, herói, editor (3) | Duplo clique / "Abrir ficha" |
| Organizar níveis e tiers | Ferramentas, herói (2) | Ficha › Poderes + Poderes › |
| Converter poder herói → NPC | Ferramentas, dropdown, poder, NPC (4) | Inspetor + Poderes › |
| Remover poder | poder, editor (2) | Inspetor (fim, vermelho) + menu do poder |
| Skins e HUDs | Ferramentas, herói, NPC, criado (4) | Ficha › Skins e HUDs + Visual › |
| Ícones dos poderes | herói (1) | Ficha › Skins e HUDs + Visual › |
| Testar golpe | Ferramentas, herói, NPC, editor (4) | Toolbar contextual + Inspetor + Animação e som › |
| Mixer de animações | toolbar, Ferramentas, herói, NPC (4) | Ficha › Animações + Animação e som › |
| Editor de áudio | toolbar, Ferramentas, herói, NPC (4) | Ficha › Sons + Animação e som › |
| Verificar arquivos | herói, NPC (2) | Ficha › Verificar + Gerenciar › |
| Herostat / NPCStat | dropdown, Ferramentas, NPC (3) | Área Jogo |
| Roster visual | Ferramentas, dropdown (2) | Área Jogo |
| Palco do menu (3D) | Ferramentas, dropdown (2) | Área Jogo |
| Trocar NPC do mapa | Ferramentas, dropdown, NPC, aba NPCStat (4) | Área Jogo + "Onde aparece" no NPC |
| Visualizador de IGB | Ferramentas, menu .igb (2) | Área Assets + menu .igb |
| Texturas de IGB | menu .igb (1) | Área Assets + menu .igb |
| Efeitos e models | toolbar, Ferramentas, herói, NPC (4) | Área Assets + Visual › |
| Cores do arquivo | toolbar, Editar, menu de efeito (3) | Editar + botão direito no editor + Área Assets |
| Criar do zero (assistente) | Ferramentas (1) | Área Criar |
| Clonar / novo mod | Ferramentas, aba Criados, herói (3) | Área Criar + Gerenciar › |
| Instalar personagem (pasta/ZIP) | Ferramentas, dropdown (2) | Área Criar |
| Compilar / exportar | Ferramentas, herói, NPC (3) | Área Criar + Gerenciar › |
| Trocar número interno | herói (1) | Gerenciar › + Ficha › Visão geral |
| Backups, Reler herostat, Tema, Idioma | Ferramentas, Arquivo, cabeçalho (1 cada) | Ajustes + Ver |
| Abrir/Salvar todos/Recarregar/Fechar aba/Carregar outro jogo/Adicionar avulso | Arquivo | Arquivo (sem mudança) + filtros de Origem |

---

## 9. Checklist de UX/acessibilidade (regras da ui-ux-pro-max)

- [ ] **Uma ação primária por tela**: só "Salvar e compilar" é verde/destacado; diálogos têm 1 primário.
- [ ] **Foco visível** em todo controle (Tk: `highlightthickness`/`highlightcolor` ou borda no foco do CTk); ordem de Tab = ordem visual.
- [ ] **Tudo pelo teclado**: áreas, abas da ficha, lista de poderes (↑/↓ seleciona, Alt+↑/↓ move, Enter abre, Del remove com confirmação).
- [ ] **Arrastar nunca é a única forma** (reordenar e roster visual têm alternativa por botão).
- [ ] **Cor nunca sozinha** (status com forma + tooltip; erros com ícone + texto).
- [ ] Texto ≥ 9 pt; contraste ≥ 4.5:1 (inclusive cinzas pequenos) nos **dois** temas.
- [ ] Confirmação antes de ação destrutiva; aviso de alterações não salvas.
- [ ] Estados vazios com mensagem + ação; feedback em operações longas.
- [ ] Indicação de onde o usuário está: área ativa, aba ativa, breadcrumb, item selecionado.
- [ ] Ícones de um só conjunto e mesma espessura (os glyphs atuais do `theme.I`/Segoe MDL2 ou SVG→PNG, não emoji).

---

## 10. Teste manual por fase (o agente não tem o jogo; o dono testa)

Entregue, ao fim de cada fase, um roteiro curto de cliques para o dono validar, por exemplo:
1. Abrir o app → ficha do Absolute Superman abre com duplo clique.
2. Selecionar *Freeze Breath* → toolbar mostra "Poder: Freeze Breath"; Ctrl+T abre "Copiar poder" já com ele.
3. ↑ no inspetor → posição muda; Ctrl+S → ordem gravada igual ao fluxo antigo (conferir no .txt gerado).
4. Editar o powerstyle sem salvar → clicar em outro personagem → diálogo "Alterações não salvas".
5. Ver › Tema › Claro → tudo legível; status com formas.
6. Idioma English → nenhum texto novo em PT.
7. Rodar `Run NPC Spawner.bat` e `Run Character Creator.bat` sozinhos → continuam abrindo.

## 11. Formato da sua resposta a cada fase
1. Resumo do que mudou (3–5 linhas).
2. Arquivos alterados e por quê.
3. Trechos-chave do código (não o arquivo inteiro).
4. Entradas adicionadas em `lang/en.json`.
5. Roteiro de teste (seção 10) da fase.
6. Pendências/decisões que precisam do dono.

**Comece pela Fase 0 e não avance de fase sem o "ok" do dono.**
