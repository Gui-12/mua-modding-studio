# Documentação do MUA Studio (para quem vai mexer no código)

Escrita para humanos **e para outros modelos de IA**: cada arquivo diz onde as coisas moram, quais regras não
quebrar e como testar. Leia na ordem abaixo. O código-fonte e a interface estão em **português (pt-BR)**.

| Arquivo | Assunto |
|---|---|
| [ARQUITETURA.md](ARQUITETURA.md) | Mapa do projeto, como os módulos se ligam, backup/histórico, regras de ouro |
| [I18N.md](I18N.md) | Como funciona a tradução (JSON + ganchos no tkinter) e como adicionar textos/idiomas |
| [UX_KIT.md](UX_KIT.md) | Componentes visuais de `theme.py` (ActionBar, DetailPane, toast, busy...) e quando usar cada um |
| [FORMATOS.md](FORMATOS.md) | Formatos de arquivo do jogo que o código lê/grava (XMLB, IGB, ZSND, ZAM, SFD, PSD) |
| [FLUXOS.md](FLUXOS.md) | Receitas: como adicionar um módulo, uma ação, um texto, testar sem abrir a janela |
| [MATURIDADE.md](MATURIDADE.md) | O que já foi confirmado no jogo e o que ainda é experimental (gerado de `maturidade.json`) |
| [modulos/](modulos/) | Um arquivo por módulo (núcleo, Criador, Diálogos, Galeria, Imagem, Simulador, Spawner, Lugares, Loadscreens, Vídeos, Músicas, áudio, mapas) |

Outros documentos já existentes nesta pasta (histórico do redesenho visual): `AUDITORIA_UX_VISUAL.md`,
`REDESIGN_FASE0_INVENTARIO.md`, `REDESIGN_RELATORIO.md`. Guias para quem traduz: `../lang/LEIAME.md`.
Guias de uso para jogadores/modders: `../README.md` e `../INSTALL.md`.

## Índice dos módulos

- [Núcleo](modulos/nucleo.md): `app.py`, `actions.py`, `project.py`, `xmlb.py`, `ops.py`, `transfer.py`, `extras.py`, `power_*`, `fx_remove.py`, `anims.py`
- [Tema e UX](modulos/tema.md): `theme.py`, `i18n.py`, `check_lang.py`
- [Criador de personagem](modulos/creator.md): `creator/`
- [Diálogos](modulos/dialogos.md): `dialogos/`
- [Galeria](modulos/galeria.md): `galeria/` (skins, HUDs, IGB, mannequin, testador de golpes)
- [Editor de Imagem](modulos/imagem.md): `imagem/`
- [Simulations](modulos/simulador.md): `simulador/`
- [Trocador de NPC](modulos/spawner.md): `spawner/`
- [Lugares](modulos/lugares.md): `lugares/`
- [Conversor](modulos/conversor.md): `conversor/`
- [Loadscreens](modulos/loadscreens.md): `loadscreens/`
- [Logo do menu](modulos/logomenu.md): `logomenu/`
- [Vídeos](modulos/videos.md): `videos/`
- [Músicas](modulos/musicas.md): `musicas/`
- [Áudio, bancos de som e minimapas](modulos/audio_mapas.md): `audio_ui.py`, `som_ajuste*.py`, `zsnd.py`, `automap*.py`, `maptex*.py`

> Estado desta documentação: escrita em 2026-12-09 a partir da leitura dos cabeçalhos (docstrings), das classes e
> funções públicas de cada arquivo. Os arquivos grandes (`app.py`, `galeria/ui.py`, `imagem/ui.py`) foram mapeados
> por classe/método, não linha a linha. Quando o código mudar, atualize o `.md` do módulo junto.
