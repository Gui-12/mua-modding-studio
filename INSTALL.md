# MUA Modding Studio 2.3 — Instalação / Installation

## 🇧🇷 Português

1. **Requisitos:** Windows 10/11 e Python 3.10+ com Tkinter (testado no 3.13).
2. Baixe `MUAStudio-portable-v2.3.0.zip` em *Releases* e extraia.
3. Coloque a pasta `MUAStudio` dentro de `tools\` na pasta do jogo/mod:
   ```text
   Marvel Ultimate Alliance\
   ├── data\  packages\  actors\ ...
   └── tools\
       └── MUAStudio\   (app.py, Run MUA Studio.bat ...)
   ```
4. Dê duplo clique em **`Install dependencies.bat`**. Ele confere o Python + Tkinter (instala o Python 3.13 pelo winget se faltar) e instala **Pillow** e **numpy**. O CustomTkinter já vem embutido em `vendor\pylibs`.
   - Se o Python foi instalado agora, feche a janela e abra uma nova antes de continuar.
5. Abra com **`Run MUA Studio.bat`**. Os módulos também abrem sozinhos: `Run Character Creator.bat`, `Run NPC Spawner.bat`, `Run Simulations.bat`, `Run Dialogos.bat`, `Run Loadscreens.bat`, `Run Editor de Imagem.bat`, `Run Conversor.bat`, `Run Logo do menu.bat`, entre outros.
6. **Opcional:** Alchemy (`insight.exe`) para o visualizador do Insight; **Blender 4.5+** para converter FBX, GLB e OBJ no Conversor (*Ajuda › Integração com o Blender*; o addon `mua_igb`, do UltraMegaMagnus, já vem junto). As ferramentas de animação já vêm em `vendor\animation_tools`.
7. Na primeira abertura, o assistente confere a pasta do jogo, idioma e tema. Para conferir tudo depois: **Ajuda › Verificar instalação...** ou `Run Selfcheck.bat`. Erros ficam em `logs\` (use *Copiar relatório* e envie; nada sai pela rede).

**Observações:** o Editor de Imagem é bem simplificado (para algo complexo use Photoshop ou similar e carregue a imagem). As partes com NPCs são experimentais — faça backup.

## 🇺🇸 English

1. **Requirements:** Windows 10/11 and Python 3.10+ with Tkinter.
2. Download `MUAStudio-portable-v2.3.0.zip` from *Releases* and extract it.
3. Put the `MUAStudio` folder inside `tools\` in your game/mod folder (see tree above).
4. Run **`Install dependencies.bat`** (checks Python + Tkinter, installs Pillow and numpy).
5. Launch **`Run MUA Studio.bat`** (each module also has its own `Run ... .bat`).
6. **Optional:** Alchemy (`insight.exe`) for the Insight viewer; **Blender 4.5+** to convert FBX, GLB and OBJ in the Converter (*Help › Blender integration*; the `mua_igb` add-on by UltraMegaMagnus is included).
7. On first launch a setup wizard checks the game folder, language and theme. To verify everything later: **Help › Verify installation...** or `Run Selfcheck.bat`. Errors are saved in `logs\` (use *Copy report* and send it; nothing leaves your machine).

**Notes:** the Image Editor is very simplified (use Photoshop or similar for complex edits, then load the image). NPC-related features are experimental — keep backups.

Credits: see `README.md` (ArtCraft team, Outsider and JZS tutorials, nikita488, ak2yny, UltraMegaMagnus, Folv and MarvelMods.com).
