# Arquitetura

## O que é

IDE em **Python 3.13 + tkinter** (com **CustomTkinter** embutido em `vendor/pylibs`) para modificar *Marvel: Ultimate
Alliance* (PC, 2006). Só biblioteca padrão + `Pillow` e `numpy` (instalados por `Install dependencies.bat`).
Fica em `<pasta do jogo>/tools/MUAStudio/` e edita os arquivos do jogo na pasta-pai (`data/`, `packages/`, `actors/`,
`maps/`, `sounds/`, `movies/`, `textures/`...).

Programas externos opcionais (em `tools/`): `animation Mix tools` (animationProducer), `SoundCraft`, `FilmCraft`,
PhotoCraft, Alchemy Insight, `ffmpeg` (via `imageio_ffmpeg`).

## Camadas (de baixo para cima)

```
formatos      xmlb.py  zsnd.py  automap.py  galeria/igb.py  imagem/psd.py  videos/sofdec.py  musicas/codec.py
modelo        project.py   (Project, Character, LooseProject, CreatedProject: acha a pasta do jogo, indexa, grava com backup)
lógica        ops.py  transfer.py  anims.py  power_fx.py  power_colors.py  fx_remove.py  maptex_core.py
              <módulo>/core.py  (sem tkinter: dá para testar por script)
interface     theme.py (widgets/tema)  i18n.py  actions.py  app.py  extras.py  <módulo>/ui.py
```

Regra de dependência: **de cima para baixo, nunca o contrário**. `theme.py`, `project.py`, `xmlb.py` não importam
`app.py`. Cada módulo (`creator/`, `spawner/`...) **não importa `app.py`**: recebe um objeto `host`.

## O "host"

Todo módulo abre com `open_<nome>(host, ...)`. O `host` precisa ter só:

- `host.proj`: o `Project` aberto (pasta do jogo);
- `host.status(msg)`: escreve na barra de status;
- opcionais por módulo (`host.dialogos`, `host.all_characters()`, `host.created`, `host.anim_tools`, `host.open_npcstat`...).

No MUA Studio o host é o `App` (`app.py`). Sozinho, cada módulo roda com `python -m <módulo> [pasta do jogo]`
(`Run <Nome>.bat`) usando um `StandaloneHost` mínimo em `<módulo>/__main__.py`. **Ao criar um recurso novo num módulo,
não dependa de algo que só o `App` tem**; se precisar, torne opcional (`getattr(host, "x", None)`).

Cada `__init__.py` guarda a janela num global `_win` e reaproveita (traz para frente) em vez de abrir outra.

## Pastas

| Pasta/arquivo | Conteúdo |
|---|---|
| `app.py` | janela principal, árvore de personagens, editor de texto, ficha (`SheetTab`) |
| `actions.py` | **registro único de ações** (botão direito, menus do cabeçalho, paleta Ctrl+Shift+P) |
| `lang/` | `<código>.json` (traduções) e `LEIAME.md` |
| `backups/<data_hora>/...` | cópia do estado ANTES da 1ª gravação de cada arquivo na sessão (`Project.backup`) |
| `simulador/historico/`, `spawner/historico/` | histórico com **Desfazer** de Simulations e Spawner (`info.json` + `files/`) |
| `cache/` | miniaturas, índices (`maptex_index.json`, `sound_refs.json`, loadscreens, vídeos, músicas) |
| `criados/` | `<nome>.arquivos.json`: arquivos de cada personagem criado/clonado (para excluir depois) |
| `compilados/`, `excluidos/`, `herostat_guardados/` | saídas de "Compilar personagem", personagens excluídos, blocos de herostat guardados |
| `settings.json` | chaves: `lang`, `theme`, `folders`, `other`, `loose`, `windows`, `outline_open`, `preview_fx`, `gpu_preview` (use `theme.set_setting`) |
| `vendor/pylibs` | CustomTkinter; `vendor/animation_tools`: ferramentas de animação |
| `bolton_ajustes.json`, `pose_presets.json` | ajustes salvos de boltons e presets de pose (Galeria) |

## Regras de ouro (não quebre)

1. **Nunca grave sem backup.** Use `Project.save`/`Project.backup`, `transfer.apply_plan` ou o `apply` do módulo
   (`simulador.core.apply`, `spawner.core.apply_plan`...). Eles guardam o original em `backups/`.
2. **Plano antes de gravar.** O padrão do projeto: `*_plan(...)` devolve o que vai mudar (sem tocar em disco) →
   a interface mostra a prévia → `apply`. Mantenha isso em recursos novos.
3. **XMLB sempre conferido:** depois de gerar binário, `read_binary(write_binary(x))` precisa ser idêntico
   (`checked_bytes` nos `core.py`). O jogo trava com XMLB inválido.
4. **Não altere o arquivo original no lugar:** monte numa pasta temporária, confira, só então substitua.
5. **Nomes internos não se traduzem** (`power3`, `absolsm_p3`, caminhos, palavras-chave de roteiro como FIM/CENA).
6. **Compare estado, não texto da tela.** O i18n traduz células de árvore; não compare `item["values"]` com literais.
7. **Só stdlib + Pillow + numpy.** Nada de instalar pacotes novos sem avisar.
8. **Cores/fontes/espaçamentos só em `theme.py`** (tokens `C()`/`T()`, `th.px`). Nada de `#rrggbb` solto na UI.
9. **Compatibilidade de arquivos:** o jogo lê `.engb` (inglês), `.itab` (italiano), `.xmlb` (chaves de tradução);
   ao editar texto, grave o `.engb` (e os outros só se o fluxo pedir).
10. Outros agentes/pessoas podem editar `app.py`/`extras.py` ao mesmo tempo: faça edições pequenas e confira o trecho.

## Pontos de entrada

- `python app.py` / `Run MUA Studio.bat`: IDE completa.
- `python -m conversor|creator|dialogos|loadscreens|logomenu|lugares|musicas|simulador|spawner|videos|imagem [pasta]`: módulos soltos.
- `python check_lang.py ...`: ferramenta de idiomas ([I18N.md](I18N.md)).
