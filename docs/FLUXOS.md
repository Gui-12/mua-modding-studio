# Receitas para mexer no código

Caminho a partir de `tools/MUAStudio`. Comandos em PowerShell.

## Testar sem abrir a janela

Quase toda lógica está em módulos **sem tkinter** (`<módulo>/core.py`, `ops.py`, `transfer.py`, `xmlb.py`...):

```python
import sys; sys.path.insert(0, ".")
import project as pj
proj = pj.Project(pj.find_game_root("."))          # pasta do jogo (a pai de tools/)
from spawner import core
maps = core.list_maps(proj)
```

Valide sintaxe rápido: `python -c "import ast,sys; ast.parse(open('arquivo.py',encoding='utf-8').read())"`.
Para a tradução: `python check_lang.py en`. Para abrir um módulo só: `python -m spawner` (ou o `.bat`).

## Adicionar uma ação (botão direito / menu / paleta)

1. Em `actions.py`, dentro de `register_defaults`, crie `register(Action(id=..., label="Texto pt", scopes=("char",), run=lambda app, ctx: ...))`.
2. `label` em português (vira chave do i18n). `scopes`: `app|char|npc|power|file|proj`. `menu="Menu/Sub"` para o menu do cabeçalho.
3. A ação **só chama funções que já existem** (App, `extras`, módulos). Nada de lógica pesada em `actions.py`.
4. Rode `check_lang.py en --todo` para traduzir o rótulo.

## Adicionar um módulo novo

1. Pasta `meu_modulo/` com `__init__.py` (função `open_meu_modulo(host, ...)` com o padrão `_win` de reaproveitar janela),
   `core.py` (lógica sem tkinter), `ui.py` (janela; recebe `host`, **não importa `app.py`**), `__main__.py`
   (cópia de `spawner/__main__.py` com `StandaloneHost`), e um `Run <Nome>.bat`.
2. No `app.py`, adicione o botão/ação que chama `open_meu_modulo(self)` com `try/except` e mensagem
   "Não consegui abrir o módulo meu_modulo: ..." (o resto do app não pode cair se o módulo faltar).
3. Gravação: `plano → prévia → apply` com backup (`Project.backup`) e, se couber, histórico com Desfazer
   (copie o padrão de `simulador/core.py: apply/undo/history`).
4. UX: `th.ActionBar`, `th.DetailPane`, `extras.fit(win, w, h, key="meu_modulo")`, `th.toast`, `th.busy`.
5. Escreva `docs/modulos/meu_modulo.md` e acrescente ao `docs/README.md`.

## Mudar um texto da interface

Edite o português no código. Se já havia tradução, a chave antiga fica órfã (`check_lang.py en --orphans`) e a nova
aparece em `--todo`. Troque a chave no `lang/en.json` (ou refaça via `--todo`/`--merge`).

## Gravar com segurança (padrão do projeto)

```python
plan = transfer.build_plan(src_char, dst_char, ...)      # nada gravado
print(plan.describe())                                   # mostrar ao usuário
transfer.apply_plan(proj, plan)                          # backup + grava + confere
```

`Project.save(path, root)` faz backup de binário e `.txt`, grava via `.tmp~` e relê para conferir.

## Armadilhas gerais

- `Flow` usa `place`: `fl.add(widget)`; nunca `pack/grid` nos filhos.
- Treeview traduz células: guarde ids em `iid`/`tags`.
- Heredocs de shell comem `\n` de código Python: escreva scripts em arquivo `.py` (e confira).
- Janelas que mudam de tamanho: use `extras.fit(..., key=...)` para não passar da tela.
- DPI: sempre `th.px()`/`theme.SCALE`; senão corta em 125%.
