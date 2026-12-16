# MUA Studio — Robustez e polimento para outras pessoas usarem

Data: 2026-12-16 · Estado: aguardando aprovação · Tamanho: projeto (2 fases)

## Intenção e porquê

O MUA Studio nasceu como ferramenta pessoal e hoje tem ~20 módulos (~80 mil linhas fora do `vendor`).
O objetivo agora é que **outras pessoas** possam usá-lo no mod delas sem você por perto: quando algo
quebrar, elas (e você) precisam ver o motivo; quando algo nunca foi testado no jogo, precisam saber;
e as telas principais precisam ser claras sem conhecer o histórico do projeto.

Hoje: não há testes automáticos; há 530 `except Exception` e nenhum tratador global de erros; o app
abre a partir da própria pasta (`find_game_root(start)`) e não tem um primeiro uso guiado; vários módulos
estão marcados "não testado no jogo"; só 4 módulos passaram pelo kit de UX (`docs/AUDITORIA_UX_VISUAL.md`).

## Objetivos

1. Qualquer erro não tratado vira uma caixa legível + relatório copiável + log em disco.
2. Um comando de verificação (`selfcheck`) confere os formatos críticos em cópia temporária e diz
   "tudo certo" ou "isto regrediu".
3. Primeiro uso guiado: escolher a pasta do jogo, checar dependências, idioma e tema.
4. Cada módulo mostra seu grau de maturidade (testado no jogo / experimental).
5. Módulos prioritários fechados um a um (teste + erros + UX + docs + tradução).

## Não objetivos

- Funcionalidades novas (Menu, NPC sounds, poderes de NPC amigáveis à IA, i18n fases 2 e 3).
- Reescrever em massa os 530 `except Exception`. Só os que engolem erro em caminho de **gravação**
  (salvar/aplicar/compilar/instalar) ganham log, e só nos módulos que estiverem sendo fechados.
- Dividir arquivos grandes (`galeria/ui.py`, `app.py`, `imagem/ui.py`) por si só; só se atrapalhar o módulo em curso.
- Empacotar em .exe/instalador (continua exigindo Python 3.10+ com tkinter).
- Telemetria ou envio automático de qualquer coisa.

## Anti-objetivos (falha mesmo que "funcione")

- Qualquer mudança que arrisque arquivos reais do mod (testes só em cópia temporária, backups mantidos).
- Regressão de comportamentos byte-idênticos já garantidos (IGB sem alteração, re-encode de música, round-trip de conversas).
- Rede de segurança que seja pesada ou chata a ponto de não ser rodada.

## Restrições

- Só biblioteca padrão do Python (Pillow/numpy continuam opcionais, só para Galeria); CustomTkinter embutido em `vendor/pylibs`.
- Textos de origem em pt-BR; toda string nova entra em `lang/en.json` (`check_lang.py` limpo).
- Máquina de teste: Python 3.13, sem .NET/Node. Tela curta (~726 px de janela a 125%): diálogos compactos.
- Outro agente pode editar `app.py`/`extras.py` ao mesmo tempo: inserir por marcadores, reler antes de editar.
- Git em `main`; perguntar antes de dar push.

## Abordagens consideradas

| | Descrição | Troca |
|---|---|---|
| **A (escolhida)** | Alicerce curto (erros, selfcheck, primeiro uso, maturidade) e depois módulo a módulo | Primeiras entregas pouco visíveis, mas cada mudança de UX depois fica protegida |
| B | Polimento de UX primeiro | Melhora rápida na aparência; mexe em telas de 4 mil linhas sem rede de proteção |
| C | Módulo a módulo desde o início | Entrega algo pronto a cada passo, mas a infraestrutura comum seria improvisada/duplicada |

Escolha do usuário: **A**.

## Fase 1 — Alicerce

### 1.1 Tratador de erros (`crashlog.py`)
- Instala `sys.excepthook`, `threading.excepthook` e `report_callback_exception` do Tk, no `main()` do app e de cada `__main__` de módulo.
- Grava `logs/AAAA-MM-DD.log` (rotação, ex.: últimos 14 dias / 1 MB cada).
- Mostra caixa: "Algo deu errado em <módulo>", resumo, botões **Copiar relatório**, **Abrir pasta de logs**, **Continuar**.
- Relatório: versão do app, Python, Windows, módulo/janela ativa, traceback, últimas ações (se houver). Caminhos do perfil do usuário são substituídos por `%USERPROFILE%`. Nunca é enviado automaticamente.
- Não pode, ele mesmo, derrubar o app (qualquer falha no tratador cai em `print` + log mínimo).

### 1.2 `selfcheck`
- `python -m selfcheck` (e `Run Selfcheck.bat`, e menu Ajuda › Verificar instalação). Usa `unittest` da biblioteca padrão.
- Dois níveis: **sintético** (dados gerados em memória, roda sem o jogo, serve a quem contribui) e **no seu jogo** (lê a pasta real do jogo só para leitura e trabalha em cópias na pasta temporária).
- Conferências iniciais (cada uma já tem critério objetivo documentado): XMLB descompila→compila; bancos ZSNDPC que sabidamente fazem round-trip; `Appender` de IGB sem alteração = byte-idêntico; codec ADPCM re-encode idêntico; conversas (`dialogos/roteiro`) round-trip; `check_lang.py` sem erros de `{}`/quebra de linha; `project.lint` sem exceções no herostat.
- Saída: lista de aprovado/falhou/pulado com motivo; código de saída ≠ 0 se algo falhar.

### 1.3 Primeiro uso
- Se `find_game_root` não achar um jogo, ou não houver `settings.json`, abre um assistente curto: pasta do jogo (valida `data/` + herostat), checagem Python/tkinter/Pillow/numpy (botão instalar Pillow+numpy com o `pip --user` que o `.bat` já usa), idioma, tema. Grava em `settings.json` (já ignorado pelo git).
- Caminhos de ferramentas opcionais (Insight, jogo base, Alchemy) viram configuráveis em Ajustes; ausentes = recurso desligado com explicação, nunca erro. Substitui os poucos caminhos fixos em `creator/viewer.py` e `creator/catalog.py`.

### 1.4 Maturidade por módulo
- Um arquivo `maturidade.json` (módulo → `testado_no_jogo` | `experimental`, com data e nota). Cabeçalho do módulo mostra um selo; `docs/modulos/*.md` repete.
- Estado inicial a partir das notas: testados no jogo (mannequin, bolton no mannequin, mannequin animado, invisíveis); experimentais (simulações, spawner "quantidade de pontos", texturas em movimento, Músicas, Vídeos, Ajustar som, Mapa UV, instalar no meu jogo). O usuário confirma/atualiza a lista.

## Fase 2 — Módulo a módulo

Ordem proposta (muda se o usuário quiser): Galeria › Skins e HUDs → Criar personagem → Roster → Spawner → Simulations → Diálogos → demais.

**Definição de pronto de um módulo:**
1. Itens P1 da `AUDITORIA_UX_VISUAL.md` desse módulo resolvidos (botões com hierarquia, sem texto cortado, tamanho mínimo/memória, estado vazio, Esc).
2. Cores fixas trocadas por tokens do tema (modo claro funciona).
3. Pelo menos uma conferência do `selfcheck` cobrindo o núcleo do módulo.
4. Erros em caminhos de gravação do módulo registrados no log (nada engolido em silêncio).
5. `docs/modulos/<módulo>.md` atualizado; selo de maturidade correto.
6. Strings novas traduzidas (`check_lang.py` limpo).
7. Conferido a 1366×768 e a 125% (sem cortes).

## Decisões do usuário

- Foco: robusto **e** polido para outras pessoas usarem.
- Abordagem A (alicerce curto, depois módulo a módulo).

## Chamadas minhas (para conferir)

- Relatório de erro só local, com caminhos de perfil anonimizados; sem envio.
- `unittest` em vez de pytest (só biblioteca padrão).
- `settings.json` continua fora do git; criado no primeiro uso.
- Ordem dos módulos da Fase 2.
- Não mexer nos 530 `except Exception` além dos caminhos de gravação.

## Fica para quem construir

Formato exato do log e da rotação, layout do assistente de primeiro uso, como o selfcheck acha os arquivos de amostra no jogo do usuário, quais arquivos concretos entram em cada conferência.
