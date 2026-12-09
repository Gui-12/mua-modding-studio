# Tema, idioma e ferramenta de idiomas

## `theme.py` (2214 linhas)

Cores, fontes, ícones e widgets próprios. Só stdlib (tkinter, ctypes) + CustomTkinter embutido. **Não importa `app.py`
nem `extras.py`** (qualquer módulo pode importar daqui).

Seções principais:
- **Configurações:** `read_settings`, `set_setting`, `read_mode/save_mode`, `default_dir`/`set_default_dir`.
- **Tokens e escala:** `C(token)`, `T(cor)`, `mix`, `px`, `cfont`, `SCALE`; constantes de cor (`BG`, `PANEL`, `ACCENT`, `ERR`...).
- **Ícones/marcadores:** `glyph`, `dot`, `square`, `mark`, `status_img`, `char_color`.
- **Setup/tema:** `setup(root)` (estilos ttk), `switch_mode()` (claro/escuro sem reiniciar), `dark_titlebar`, `keyboard`.
- **Widgets:** `ToolButton`, `ActivityBar` (barra de áreas), `Toolbar`, `CommandPalette`, `Button/Check/Radio`, `Flow`,
  `IconButton`, `chip`, `Banner`, `SearchEntry`, `Header`, `StatusBar`, `FindBar`, `ScrollFrame`, `CardGrid`, `card`.
- **Kit de UX:** `ActionBar`, `DetailPane`, `toast`, `busy`, `fit_columns`, `tooltip`, `tree_tooltips`, `dialog_header`,
  `ask_unsaved`, `loading`. Detalhes em [UX_KIT.md](../UX_KIT.md).

## `i18n.py` (~385 linhas)

Idioma em tempo de execução. Funcionamento, ganchos e armadilhas em [I18N.md](../I18N.md). API: `current()`, `read_saved()`,
`save()`, `load_strings(lang)`, `tr(texto)`, `install(lang=None)`, `mark_output(widget)`; `LANGS` (descoberto de `lang/*.json`).

## `check_lang.py` (~225 linhas)

CLI para tradutores (`--new`, `<código>`, `--todo`, `--merge`, `--orphans`). Usa o mesmo motor do `i18n` para medir cobertura.
Veja [I18N.md](../I18N.md) e `lang/LEIAME.md`.

## Onde mexer para...

| Quero... | Vá em |
|---|---|
| mudar uma cor/fonte globalmente | tokens em `theme.py` (nunca no módulo) |
| novo componente reutilizável | `theme.py` (e documente em [UX_KIT.md](../UX_KIT.md)) |
| texto que não traduz | confira se vai por opção de widget; senão `.set()` (não `StringVar(value=)`) ou `mark_output` |
