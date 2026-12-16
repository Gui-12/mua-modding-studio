# Diálogos (`dialogos/`)

Editor das conversas do jogo (`conversations/<id>.engb`) como **roteiro de cinema**, com elenco/retratos, voz e chamadas.
`dialogos.open_dialogos(host, conversation=None, speaker=None)`; sozinho: `python -m dialogos` / `Run Dialogos.bat`.

| Arquivo | Papel |
|---|---|
| `roteiro.py` (442) | Conversão XMLB `conversation` ↔ texto de roteiro: `format_script`, `parse_script` (com `names` para desfazer maiúsculas), `speakers`, `rename_speaker`. Sintaxe: `CENA n`, `NOME`, `(voz: ...)`, `(uma vez)`, `> RESPOSTA`, `FIM`. |
| `core.py` (626) | Lógica: listar/ler/gravar conversas (`.engb`, e `.itab`/`.xmlb` se pedido), mapas que as carregam (`maps_of`), elenco+HUD (`cast`, `add_huds`), criar conversa ligada ao mapa (`create_conversation`), chamadas em scripts (`callers`, índice de scripts em thread), versão por herói (`duplicate_for_hero`, `hero_branch`, `insert_hero_branch`), voz (`import_voice`, `find_voice`, `voice_target`), `check` (avisos do roteiro). |
| `ui.py` (904) | `DialogWindow`: lista de conversas com filtro (`@Nome` = só quem fala; Enter busca nas falas), roteiro editável com destaque, painéis de elenco, voz e chamadas. |

Fatos-chave (também em `core.py`): o mapa carrega a conversa por `precache type=conversation` no `.engb` do mapa e
`xml conversations/<id>` no pacote; o retrato é `HUD/hud_head_<skin>` no pacote do mapa; a voz é um som de
`<soundfile>_v.zss` cujo hash do nome vai em `soundtoplay`. Guia externo: `tools/functions/dialogos_e_sons_de_nivel.md`.

Cuidados: palavras-chave (`CENA`, `FIM`, `> NOME`) **não são traduzidas**; grave sempre com backup (`checked_bytes`);
`ScriptError` indica a linha do roteiro com erro.

## Verificação e robustez (2026-12-16)

- `selfcheck/test_ui_dialogos.py`: janela a 1366×768 (sem conversa e com uma conversa aberta, em cada aba lateral — Elenco e retratos,
  Voz, Quem chama), nos dois temas, sem texto cortado. Nenhum defeito de layout foi encontrado; os testes ficam como proteção.
- Erros ao gravar (salvar conversa, pôr retratos, importar voz, trocar herói, versão para um herói, nova conversa) vão para
  `logs/` (`crashlog.log_exception`); `selfcheck/test_wiring.py` garante.
- `selfcheck/test_game_dialogos.py` confere que as conversas do jogo viram roteiro e voltam iguais. **Achado:** 27 conversas
  (quase todas `sim/*`) não voltam iguais — o nome de quem fala difere de um nome do herostat só pela caixa (ex.:
  `INVISIBLEWOMANSimple` x `InvisibleWomanSimple`) e `parse_script` fica com a grafia em MAIÚSCULAS ao salvar. Ficam registradas em
  `selfcheck/baseline_dialogos.json`; corrigir é trabalho futuro (a regra de `names` em `roteiro.parse_script` precisa preferir a
  grafia da própria conversa).
