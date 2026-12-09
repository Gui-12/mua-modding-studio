# Idiomas do MUA Studio

O texto original do programa é **português (pt-BR)**. Cada idioma é um arquivo `lang/<código>.json`:

```json
{
 "_meta": {"code": "en", "name": "English", "base": "pt-BR"},
 "strings": {
  "Salvar": "Save",
  "Abrir {} arquivos": "Open {} files"
 }
}
```

- A **chave** é o texto exato em português que aparece na tela.
- `{}` marca onde o programa insere um valor (nome, número…): a tradução precisa ter o **mesmo número de `{}`**.
- Quebras de linha (`\n`) também precisam ser as mesmas.
- O que não estiver traduzido continua em português — nada quebra.
- O nome do idioma que aparece no menu **Idioma** vem de `_meta.name`. Trocar de idioma vale na próxima abertura.

## Como traduzir (ou criar um idioma novo)

Na pasta `tools/MUAStudio`:

```powershell
python check_lang.py --new de "Deutsch"   # cria lang/de.json vazio
python check_lang.py de --todo            # grava lang/_todo_de.json com os textos sem tradução
# preencha os valores vazios do _todo_de.json (à mão ou pedindo a uma IA, mantendo as chaves e os {})
python check_lang.py de --merge           # junta no lang/de.json, recusando os que quebram {} ou \n
python check_lang.py de                   # confere e mostra quanto falta
```

`python check_lang.py <código> --orphans` lista chaves que não aparecem mais no código.

Nomes internos (`absolsm_p3`, `power3`, nomes de arquivo) **não** se traduzem.
