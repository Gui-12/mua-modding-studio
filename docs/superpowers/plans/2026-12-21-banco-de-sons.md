# Banco de sons (reserva) — Plano de implementação

> **Para quem executa:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development ou superpowers:executing-plans, tarefa por tarefa. Os passos usam caixas `- [ ]`.

**Objetivo:** bancos de reserva com nome (pastas de WAVs fora do jogo) que abrem num lado do Editor de áudio, para guardar sons e levar ao personagem só os que interessarem.

**Arquitetura:** módulo novo `reserva_sons.py` (sem tkinter; pastas, ficha `banco.json`, WAV mono 16 bits) e ganchos em `audio_ui.py`: um lado do editor passa a ter OU `side.bank` (zsnd) OU `side.reserva` (reserva_sons.Reserva). Conversão usa o que já existe (`som_ajuste`, `zsnd.Bank.add_pcm`).

**Stack:** Python 3.13, tkinter/CustomTkinter embutido, numpy (já usado por `som_ajuste`), testes `unittest` no `selfcheck`.

**Spec:** `docs/superpowers/specs/2026-12-21-banco-de-sons-design.md`

## Restrições globais

Todos os comandos rodam em `D:\Games\Marvel Ultimate Alliance\dc mod\tools\MUAStudio`.

- Raiz da reserva: `tools/MUAStudio/banco_de_sons/<Nome do banco>/`; entra no `.gitignore` como `banco_de_sons/`.
- Cada som = `<nome>.wav` mono 16 bits na taxa do ajuste (padrão 22050); guarda o resultado do ajuste, não a fonte.
- Ficha por pasta: `banco.json` = `{"sons": {"<arquivo>.wav": {"etiquetas": [...], "origem": "...", "criado": "AAAA-MM-DD"}}}`.
- A reserva nunca escreve na pasta do jogo; na reserva as mudanças gravam na hora (sem "Salvar banco").
- Mover da reserva para um personagem não apaga da reserva (vira cópia).
- Sons estéreo (músicas) não vão para a reserva: aviso "use o módulo Músicas".
- Remover som/apagar banco = Lixeira do Windows (`SHFileOperationW` com `FOF_ALLOWUNDO`); sem ela, pergunta e apaga.
- Strings novas em pt-BR + tradução em `lang/en.json`; `python check_lang.py en` sem erros.
- Testes só em pastas temporárias (parâmetro `root=` nas funções da reserva).
- Git em `main`, commit por caminho (`git add -- <arquivos>`; `git commit -m ... -- <arquivos>`), mensagem termina com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Sem push.
- Janela de teste 1366×768 a 125%: nada de linha nova de controles no editor; a busca entra na linha de contagem do lado.

## Foco de revisão

1. Nome de banco/som com acento, espaço ou caracteres proibidos no Windows (`Raios: azuis?`) → limpa para nome válido, mantém acento (T1).
2. `banco.json` ausente, vazio ou corrompido, e WAV jogado na pasta pelo Windows sem ficha → banco abre, som aparece (T1).
3. WAV estéreo, 8 bits ou 44100 Hz jogado na pasta à mão → lista e toca; ao levar ao personagem vira mono na taxa escolhida (T1, T2).
4. Nome repetido ao importar ou ao trazer do personagem → `_2`, `_3`, nunca sobrescreve (T1).
5. Lado com reserva e outro com o MESMO banco de reserva, ou reserva dos dois lados → copiar entre reservas funciona; mesma pasta é recusada como hoje (T2).

---

### Tarefa 1: Núcleo da reserva (`reserva_sons.py`)

**Arquivos:**
- Criar: `reserva_sons.py`
- Criar: `selfcheck/test_reserva_sons.py`
- Modificar: `.gitignore` (linha `banco_de_sons/`)

**Interfaces (produz):**
- `ROOT: str` = `<pasta do módulo>/banco_de_sons`
- `clean_name(text: str) -> str` — tira `\/:*?"<>|` e espaços das pontas; vazio vira `"som"`.
- `list_banks(root: str = ROOT) -> list[str]` — nomes das subpastas, ordem alfabética sem caixa.
- `create_bank(name: str, root: str = ROOT) -> Reserva` — erro `ValueError` se já existe.
- `rename_bank(r: Reserva, new: str) -> Reserva`, `delete_bank(r: Reserva) -> None` (lixeira).
- `recycle(path: str) -> bool` — True se foi para a lixeira.
- `@dataclass Som: file: str; name: str; seconds: float; rate: int; channels: int; tags: list[str]; origem: str`
- `class Reserva(path: str)`: `.name`, `.path`, `sons() -> list[Som]` (WAVs da pasta + ficha), `load(file) -> tuple[np.ndarray, int]` (float32 mono via `som_ajuste.load_file`), `add(pcm: np.ndarray, rate: int, name: str, origem: str = "") -> str` (grava WAV, devolve o arquivo usado, `_2`… se repetido), `remove(file) -> None`, `rename(file, new_name) -> str`, `set_tags(file, tags: list[str]) -> None`, `find(text) -> list[Som]` (nome ou etiqueta, sem caixa/acento).
- Ficha gravada de forma atômica (`.tmp` + `os.replace`); ficha corrompida = ficha vazia (o arquivo ruim é renomeado `banco.json.bak`).

- [ ] **Passo 1: testes que falham** — `selfcheck/test_reserva_sons.py`, classe `ReservaSynthetic` com `tempfile.mkdtemp()` como `root`:
  - `test_create_and_list`: `create_bank("Raios", root)`, `create_bank("Ácido", root)` → `list_banks(root) == ["Ácido", "Raios"]`; repetir `"Raios"` → `ValueError`.
  - `test_clean_name`: `clean_name('Raios: azuis?') == "Raios azuis"`; `clean_name("  ") == "som"`.
  - `test_add_roundtrip`: seno 440 Hz 0,5 s int16 a 22050 → `add(pcm, 22050, "raio_azul", "teste.mp3")` devolve `"raio_azul.wav"`; `sons()[0]` tem `seconds≈0.5`, `rate==22050`, `channels==1`, `origem=="teste.mp3"`; `load()` devolve o mesmo áudio (diferença máx ≤ 1/32768).
  - `test_unique_names`: dois `add(..., "raio")` → `"raio.wav"` e `"raio_2.wav"`.
  - `test_loose_wav_and_bad_json`: escrever na pasta um WAV estéreo 8 bits 44100 com `wave` e `banco.json` = `"{quebrado"` → `sons()` lista o WAV com `channels==2`, `tags==[]`; `banco.json.bak` existe.
  - `test_tags_rename_find`: `set_tags("raio.wav", ["azul", "Curto"])`; `rename("raio.wav", "estalo")` → `"estalo.wav"` e etiquetas mantidas; `find("curto")` acha; `find("estálo")` acha (sem acento).
  - `test_remove_and_rename_bank`: `remove` tira da lista e da ficha; `rename_bank(r, "Trovões")` move a pasta; `delete_bank` faz a pasta sumir.
- [ ] **Passo 2:** `python -m selfcheck -v` filtrado: `python -m unittest selfcheck.test_reserva_sons -v` → FALHA (módulo não existe).
- [ ] **Passo 3:** implementar `reserva_sons.py` conforme as interfaces. WAV lido com `wave` (canais/taxa/duração); `load` usa `som_ajuste.load_file`; `add` grava com `som_ajuste.write_wav`. Comparação sem acento via `unicodedata.normalize("NFKD")`. `recycle` usa `ctypes` `SHFileOperationW` (FO_DELETE, `FOF_ALLOWUNDO|FOF_NOCONFIRMATION|FOF_SILENT|FOF_NOERRORUI`), caminho terminado em `\0\0`.
- [ ] **Passo 4:** `python -m unittest selfcheck.test_reserva_sons -v` → todos OK.
- [ ] **Passo 5:** commit por caminho de `reserva_sons.py`, `selfcheck/test_reserva_sons.py`, `.gitignore` — "Reserva de sons: núcleo (pastas de WAV + ficha)".

### Tarefa 2: Reserva no Editor de áudio (`audio_ui.py`)

**Arquivos:**
- Modificar: `audio_ui.py`
- Modificar: `lang/en.json`
- Criar: `selfcheck/test_ui_reserva.py`

**Interfaces (consome):** tudo da Tarefa 1; `som_ajuste.from_bank/is_stereo/Ajuste/DEFAULT_RATE`; `som_ajuste_ui.ajustar/AUDIO_TYPES`; `zsnd.Bank.add_pcm`.

**Comportamento:**
- `Side.reserva: reserva_sons.Reserva | None`; quando há reserva, `side.bank is None` e `side.path = reserva.path`.
- Lista de cada lado (`SearchCombo` de personagens): no topo `"+ Novo banco de reserva..."` e `"Reserva: <nome>"` por banco; `self.reserve_labels` guarda quantos; `char_changed` desvia para `open_reserve(key, name)` / `new_reserve(key)` quando o índice cai nelas e soma o deslocamento para achar `self.chars`. Depois de criar/renomear/apagar banco, `self._reload_lists()` refaz os valores dos dois lados.
- `fill(key)` com reserva: linhas iid = nome do arquivo, colunas Nome (nome sem `.wav`), Arquivo (`etiquetas` juntas por vírgula), Duração, KB; filtro pelo `ttk.Entry` de busca posto à direita da linha de contagem (`w["find"]`, só visível com reserva), via `reserva.find`.
- Botão de salvar do lado com reserva: desativado com texto "Grava na hora".
- `play`, `adjust`, `import_wav`, `remove`, `rename`, `export_wav` desviam para `_r_*` quando `side.reserva`: tocar = WAV direto; ajustar = `ajustar(..., ok_text="Salvar na reserva")` e regrava o mesmo arquivo; importar = cada arquivo → ajuste (ou direto em "Importar sem ajustar") → `reserva.add(pcm, rate, stem, origem=caminho)` sem perguntar nome; remover = `reserva.remove` (confirma quantos); renomear = `simpledialog` + `reserva.rename`.
- Menu "Mais" ganha (sempre presentes, desativam sem reserva via mensagem): "Etiquetas..." (`simpledialog`, separadas por vírgula, aplica a todos os marcados), "Abrir a pasta do banco", "Renomear banco...", "Apagar banco..." (perigosa; pergunta com o número de sons).
- `copy(a, b)`:
  - reserva → personagem: para cada som marcado, nome padrão `char/<banco>/<nome sem .wav minúsculo>` (com "Renomear ao copiar" marcado, pergunta via `ask_name`); áudio = `Ajuste(rate=DEFAULT_RATE se rate da reserva ∉ (22050, 44100, 11025) senão a própria).render(*reserva.load(f))`; `_make_room` + `dst.bank.add_pcm`; `move` é ignorado (mensagem diz "copiados (a reserva mantém os sons)").
  - personagem → reserva: recusa estéreo (`som_ajuste.is_stereo`) com contagem no aviso; nome = parte final do rótulo legível (ou nome do arquivo interno); `reserva.add(np.int16(bank.pcm(i)), bank.rate(i), nome, origem=f"{banco}: {rótulo}")`; `move` tira da origem como hoje.
  - reserva → reserva: `add(*load)` convertido a int16, mesma taxa; mesma pasta → mensagem "Os dois lados estão no mesmo banco.".
- `ask_discard`/`close`: lado com reserva nunca tem pendência.

- [ ] **Passo 1: testes que falham** — `selfcheck/test_ui_reserva.py` (pula sem numpy ou sem tela; host mínimo como `hosts.make_host`, `reserva_sons.ROOT` apontado para pasta temporária por `mock.patch`, diálogos `filedialog/simpledialog/messagebox` substituídos por funções que respondem; banco do personagem = cópia temporária de qualquer `.zsm` do jogo via `base.GameCase.tmp_copy`, ou `zsnd.Bank.empty` se sem jogo):
  - `test_lists_reserves_on_top`: com bancos "Raios" e "Vozes" criados, os valores da lista começam com `"+ Novo banco de reserva..."`, `"Reserva: Raios"`, `"Reserva: Vozes"`.
  - `test_import_into_reserve`: abrir "Raios" no lado A, `import_wav("A", adjust=False)` com um MP3 sintético (ffmpeg `sine`) → 1 linha, arquivo existe em `ROOT/Raios`, nada mudou no banco do lado B.
  - `test_copy_reserve_to_char`: reserva A → banco B: `copy("A","B")` → `dst.bank.find("char/<banco>/<nome>")` não vazio, `fmt == 106`, taxa 22050, `s["B"].dirty`, reserva continua com o som.
  - `test_copy_char_to_reserve_and_stereo_refused`: B → A copia um som mono e cria WAV; um som com marca 0x02 (forçar no registro da cópia) é recusado e nada é gravado.
  - `test_same_reserve_both_sides`: "Raios" nos dois lados → `copy` não grava e mostra a mensagem de mesmo banco.
- [ ] **Passo 2:** `python -m unittest selfcheck.test_ui_reserva -v` → FALHA.
- [ ] **Passo 3:** implementar o comportamento acima em `audio_ui.py` (reler o arquivo antes; outro agente pode tê-lo editado).
- [ ] **Passo 4:** `python -m unittest selfcheck.test_ui_reserva selfcheck.test_reserva_sons -v` → OK; `python check_lang.py en` → sem faltas; captura da janela (PrintWindow/ImageGrab topmost) a 1366×768 com reserva aberta: busca e botões visíveis.
- [ ] **Passo 5:** commit por caminho de `audio_ui.py`, `lang/en.json`, `selfcheck/test_ui_reserva.py` — "Editor de áudio: bancos de reserva (copiar de/para personagem, importar, etiquetas)".

### Tarefa 3: Fechamento

**Arquivos:** `docs/modulos/` (página do áudio, se existir; senão `docs/modulos/nucleo.md` seção Editor de áudio), `maturidade.json` (entrada `audio.reserva_sons` no mesmo formato de `audio.ajustar_som`).

- [ ] **Passo 1:** documentar em pt-BR (onde ficam as pastas, o que grava na hora, Mover vira cópia, músicas recusadas).
- [ ] **Passo 2:** `python -m selfcheck --rapido` → código 0.
- [ ] **Passo 3:** commit por caminho — "Docs: banco de sons (reserva)".
