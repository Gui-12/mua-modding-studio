# MUA Modding Studio

### The All-in-One Modding IDE for Marvel: Ultimate Alliance (2006)

**Version 2.3.0** · **Versão 2.3.0**

An integrated modding environment designed to simplify, accelerate, and centralize the creation of mods and boosters for **Marvel: Ultimate Alliance (2006)**.

**English** | [Português](#portugues)

---

<a id="english"></a>

# 🇺🇸 English

## Overview

**MUA Modding Studio** is an integrated development environment (IDE) designed to make creating, editing, and managing mods and boosters for *Marvel: Ultimate Alliance (2006)* easier and more accessible.

The goal is to bring together all the essential tools needed for game modification into a single application, providing a more organized and efficient workflow.

With MUA Modding Studio, you can transfer powers between characters, assign abilities to NPCs, copy fightmoves, edit character configurations, manage animations, and experiment with new gameplay possibilities.

Instead of switching between multiple utilities and manually editing different game files, you can perform many of these tasks directly within one environment.

## 🆕 What's New in Version 2.3.0 — Model converter, menu logo and new interface

### Model and animation Converter (new module)

*Create › Convert a model from another game*, or `Run Conversor.bat`. Turns models from other games into MUA `.igb` skins. The `.igb` file is written by the **`mua_igb` add-on by UltraMegaMagnus**, which is included.

- **Games with a ready profile**: DC Universe Online (`.psk`), Injustice 2 Mobile (`.xps`), DC Unchained, Justice League Superhero, Marvel Future Fight and DC Legends (`.fbx`), plus XPS/XNALara models.
- **Any other model** (FBX, GLB, OBJ, PSK, XPS): if the Studio doesn't know the skeleton, you link the bones yourself. It suggests links from the bone names, mirrors one side to the other and saves a template for the next models from the same game.
- **Automatic transparency for XPS**: hair, lace, cut-out fabric and glass come out transparent, as declared by the model itself. The preview shows each part as it will be converted.
- **Parts**: turn each part on or off, change its texture, attach capes and weapons to the right bone and reduce the mesh. Weapons are saved to a separate file.
- **Base skeletons**: male, female, large and others. You can add your own skin as a base.
- **Animations**: FBX from DC Unchained, Justice League Superhero and Marvel Future Fight, and **Freedom Force `.kf`** (no Blender needed for these). Saved as loose files or as a complete set.
  - Choose whether each one **loops** or plays once.
  - **Mark all** and **Unmark all** buttons.
  - Feet are locked to the ground, and walk and run already match the game's speed.
- **Adjust weights**: 3ds Max style vertex selection (rectangle, circle, lasso, brush, whole part), exact weight, weight brush, smooth, copy one side to the other and undo.
- **Boltons**: move, rotate and resize an existing bolton, apply the same change to several, or create a new one in place of another. It can also stand creatures and projectiles upright when they are released into the world.
- **Blender**: needed for FBX, GLB and OBJ, and to reduce heavy meshes (version 4.5 or newer). Light PSK and XPS models and `.kf` files work without it. *Help › Blender integration* explains it, finds the program and tests it.

### Menu logo (new module)

*Assets › Menu logo*, or `Run Logo do menu.bat`. Replaces the main menu logo with any image: drag and resize it in the preview, write it to the game or save it to a folder. The original logo is kept, and one button puts it back.

### New interface

- **Modules in tabs**: each tool opens as a tab in the main window, at the side, or in its own window (right-click the tab). The Studio remembers where you put each one.
- **Character sheet** with the 3D skin, HUD, animation preview and power fine-tuning on the same screen.
- **Redesigned look**: new screens, icons and fonts, in light and dark themes.
- **Faster**: screens are built only when shown and buttons are drawn only once.
- **Fixed**: the Studio could close by itself when opening a module as a tab (the Audio editor, for example).

### Safety and first run

- **Backups and restore** (*View* menu): see every moment the Studio saved files, compare with what is in the game and restore everything or only some files. Restoring also makes a backup first.
- **First-run setup**: game folder, language, theme and dependencies.
- **Verify installation** (*Help*, or `Run Selfcheck.bat`): checks the program and only reads the game folder.
- **Error log** in the `logs\` folder, with a *Copy report* button. Personal paths are hidden and nothing is sent over the internet.
- **Experimental / Tested in-game badge** on each module. The list is in `docs/MATURIDADE.md`.

### Animations

- **A single window** with Mixer, Viewer and Editor tabs. Clicking an animation plays it.
- **Two sides, A and B**: compare two characters or sets and send an animation from one to the other.
- **Ground speed**: set how far the character moves when walking, running and sprinting, with the option to speed up the legs too.
- **Loop or play once** can be set when saving the animation.
- In the 3D preview, the **middle mouse button moves the view**.

### Powers

- **Move tester in tabs**: the power's move code, powerstyle, talent, entities, effects, sounds, colours and icons in the same window.
- **Copy and paste events** between moves and characters (`Ctrl+C` / `Ctrl+V`).
- **Character references**: a list of effects and models to insert into the code, with a warning when the file doesn't exist.
- **Copying a power** also brings moves called by triggers (a failed grab, for example) and lets you choose each move's name in the destination.
- **Delete unused effects**: checks the whole game before deleting, with backup.

### Gallery and textures

- **UV map**: click a part of the model to find it on the texture and edit only that part.
- **Transparency** for `.igb` models (accessories, constructs and projectiles).
- **HUDs, textures, icons and loading screens** accept PNG, JPG, DDS, TGA, BMP, GIF, WEBP, TIF, ICO, PSD or an `.igb` with a single image.

### Image Editor

- **Channel mixer** and **Match color** (applies the tone of another image to yours).
- **Presets** for every adjustment, filter and effect.
- Dragging and transforming layers is much lighter.

### Sound, Simulations and Character Creator

- **Reserve banks** in the Audio editor: keep tagged sounds outside the game and copy them to any character.
- **The Simulations map** (also in the NPC Spawner and Places) rotates and tilts: drag with the right button or use the compass.
- **Character creator**: *Standard* source, with the 50 official characters that have files in the folder, to copy powers from or use as a base. The roster also has an *Original MUA* filter.

### Still experimental

- **Converter**: skins made with the same method already worked in-game (Cheetah, Captain Cold, Jiraiya), but not every model was tested. Freedom Force animations were only checked in the Studio's preview.
- **Adjust weights** and sounds copied from the reserve banks have not been tested in-game yet.
- **Menu logo**: the still logo was confirmed in-game; the fly-in option was not.

## 🆕 What's New in Version 2.2.2

- **Fixed: mannequins that were invisible in the game.** Many skins have no scene (`igSceneInfo`) inside the `.igb`, and the menu only draws the scene. The mannequin maker now creates it when saving or exporting. Confirmed in-game. To repair an old invisible mannequin, make it again.
- **New warning in Problems**: a weapon trigger without `name = bolton` (the weapon does not show up in the game).
- **Animation editor — Import animation (.igb)**: open loose animations, like the ones modders share, to view, edit and save into the character's set.
- **Animation mixer — Load set**: open a set from any folder, or several loose `.igb` files at once, and copy animations from it (read-only).
- **Trigger code editor — ready-made blocks**: effect, sound, sound loop, trail, damage, weapon in hand, projectile and more, already filled with the character's folders.

## 🆕 What's New in Version 2.2.1 — Mannequin maker

- **Weapons and accessories (boltons) saved inside the mannequin**: pick the character's weapons (*Choose weapons...*) and they are written into the mannequin `.igb` in the pose. Confirmed in-game with Captain Cold's cold gun.
- **Adjust each weapon**: size, rotation and position in the hand bone's space, by numbers or directly on the preview (arrows to move, red/green/blue rings to rotate on X/Y/Z). Saved per character.
- **Weapon presets**: save a weapon position with a name (e.g. "pistol in right hand") and reuse it on another character.
- **Move the bones (advanced)**: click a joint (yellow dot) on the preview and rotate it with the rings; child bones follow. Works for the still pose and the animated one. Reset one bone or all.
- **Pose presets**: save a pose (animation, frame and rotated bones) with a name and apply it to other characters.
- **Root motion**: "Stay in place" removes the root bone's forward/sideways drift (and optionally up/down) so animated mannequins don't walk away on each loop.
- **Face the game front**, **feet on the floor**, **mirror** (right arm becomes left), **save animated** (loops in the menu) and size comparison.
- Side panel reorganized into collapsible sections.

## 🆕 What's New in Version 2.2

### GPU viewer
- The 3D viewer (Gallery, Move tester, mannequins, stage) can now **render on the graphics card** (Windows' own OpenGL, nothing to install): perspective, real depth buffer, per-pixel lighting and anti-aliasing — sharper and much smoother. If the PC has no OpenGL it falls back to the CPU renderer automatically.

### Animation
- **Animation editor**: trim, change speed, fix the loop seam, mirror and rotate the whole skeleton; writes back into the set (`actors/<set>.igb`).
- **Move tester timeline**: ruler in seconds, tracks for moves, damage, effects and sounds; zoom, scrub, and **edit triggers** (move, add, remove) right on the timeline.

### Sound and powers
- Sound mixer: choose each sound's name in the destination bank before copying, better variant handling and selection.
- **Remove effects** from a power's moves without touching code.
- Power copy and animation import improvements (grab moves, animation planning).

### Export
- **Bring a character from another folder** (other game / standalone) into the game: copies only what is missing, with backup of anything replaced.
- Compile/export improvements; saved herostat blocks keep a history (nothing is deleted).

### New modules
- **Music** (`Run Musicas.bat`): listen, export and replace the game's music.
- **Videos** (`Run Videos.bat`): browse `movies/*.sfd`, subtitles and conversion.
- **Map textures**: view, export, edit and replace the textures embedded in map `.igb` files, including scrolling textures.
- **Simulations**: create new arenas from any map with a minimap, place spawn points, and edit mission objectives.

### Visual
- Many interface refinements across modules (window sizes remembered, Esc closes dialogs, tables, spacing, English mode).

## 🆕 What's New in Version 2.1

### Characters, costumes and mannequins
- **Change internal name**: renames the character's internal name (herostat `name`, packages, `.chrb` and spawners) in one step.
- **Change skin number**: renumbers costumes and updates everything that uses the number — skin `.igb`, HUD, loading screen, mannequin and packages.
- **Mannequin maker**: builds a posed menu mannequin for a character (Gallery / right-click → Visual → *Create mannequin*).
- **Places** (`lugares/`, `Run Lugares.bat`): zone names shown at extraction points / saves, and the extraction-point image.

### Compile character
- Type your own **README** (LEIAME) in the compile window; it is remembered for next time.
- **Automatic power descriptions** in the README (name, type, unlock level, description and passives), or *Insert powers* anywhere in your text.
- **Compile only changed files** since the last compile (or compared with the destination folder).
- **Choose which folders** to compile.
- Models used **inside effect files** (`modelname`, e.g. Parallax's planets) are now included.

### Powers
- **Rename a power and edit its description and type** right in the character sheet inspector (F2 on the powers list).
- Copying a power now also brings effects in `beameffect`, `hitenemyeffect`, `acteffect`, `paineffect`, `projectileeffect`, `attackfx`… and adds **bolton models** and **animated boltons** (`actorskin` / `anim_set`) to the destination packages.

### Audio
- Sound editor improvements (variants, foreign sounds in a bank).

## 🆕 What's New in Version 2.0

New modules, each one also runs on its own through its `.bat`:

- **Simulations** (`simulador/`, `Run Simulations.bat`): edit the simulator missions — title, hero, arena, **swap the boss** (bossname, spawner villain and must-die together), time, health/damage.
- **Dialogues / script** (`dialogos/`, `Run Dialogos.bat`): read and **rewrite conversations** in a screenplay-like editor; right-click a hero/NPC to list only the conversations where they speak.
- **Loadscreens** (`loadscreens/`, `Run Loadscreens.bat`): see which loading screen the game uses for each costume, zone or boss and replace it.
- **Image Editor** (`imagem/`, `Run Editor de Imagem.bat`): a light editor for HUDs, power icons, loading screens and textures; opens and saves layered `.psd` and writes straight back into the game (with backup).
- **Power catalog** in the character creator: search every power of a game folder by name, description, type, tier and character.
- **Automap** reader for zone maps.

### ⚠️ Notes for 2.0

- **The Image Editor is not perfect** — it is a very simplified version. For anything more complex, edit the image in Photoshop (or similar) and then load it into the app.
- **Everything involving NPCs (and related features) is very experimental.** It was tested by swapping powers, rewriting dialogues and swapping the boss in simulations, but there may still be bugs. Keep backups.

## 🆕 What's New in Version 1.5

### New interface
- **Activity bar** on the left (Roster, Game, Assets, Create, Explore, Settings; `Ctrl+1..6`) and a single roster list with an **Origin** filter (All, Game, NPCs, Created, Other game, Standalone).
- **Character sheet** with tabs (Overview, Powers, Skins & HUDs, Animations, Sounds, Files, Check) and a **power inspector**: description, unlock order, effects used by the power, and reordering.
- Clearer status shapes (● in game, ○ not in game, ■ other game, ◆ created), keyboard focus everywhere, text never below 9 pt, and an "unsaved changes" dialog before anything is lost.
- **Searchable pickers:** every character/power list opens a search box as soon as you click or type.

### Powers, effects and models
- **Copy several powers or FightMoves at once**, and pick many items with a simple click.
- **Effects per power:** every effect shows which power uses it; effects nothing uses are shown in red as *Not used*.
- **Rename an effect** and every powerstyle, entity, talent, herostat and package that references it is updated too.
- **Copy effects and models** between characters (also between different game folders), with a new **Models** section per character (boltons, weapons, effect models).
- **Power colours:** recolour every effect of a power at once.
- When the destination already has a different effect with the same name, the copy comes in as `<source>_<name>` with a warning.

### Characters, NPCs and maps
- **Change a character's internal number** (e.g. 100 → 211): skins, HUDs, mannequin, loading screens, animation sets, packages and herostat.
- **Deleting a created character** first compiles it into a folder and sends that folder to the Windows Recycle Bin.
- **NPCs tab**, NPCStat editor fixes, **compile an NPC** to a folder, and **Swap map NPCs / build fights** (new `spawner/` module).
- **Gallery** module: IGB viewer (skins, HUDs, mannequins) without Insight, visual roster and character installer.

### Editor and audio
- **Find & replace** (`Ctrl+H`, exact match, replace next / replace all), and **copy / delete whole blocks** from the right-click menu or the file structure panel.
- **Audio editor:** mark many sounds with a single click, Shift+click for ranges, **move** sounds between banks.

## 🆕 What's New in Version 1.1

### Create a Character from Scratch (new module)

Open it from **Tools › Create character from scratch (wizard)...** or run `Run Character Creator.bat` on its own. It lives in the `creator/` folder, separate from the rest of the app.

- **7-step wizard:** base character › identity (name, character number 0-255, sound bank) › skins & HUD (up to 6, with automatic skin hex-edit) › mannequin, loading screens and portrait › attributes (body/strength/mind, autospend, size, flight) › **powers** › review & create.
- **Powers built through the interface, no code editing:** a *Power 1..N* list where each power keeps the original or learns a technique from any character; rename it (name, type, description); **fine-tune** with sliders in % of the original (damage, energy cost, duration...) showing the value at level 1 and at max level; damage type and knockback picked from lists; range, speed, count, piercing, charge time and projectile size/duration/explosion. The list order becomes the unlock order.
- **Edit powers** of an existing character with the same interface.
- **Insight viewer (Alchemy):** lists a character's skins, HUDs, mannequin, loading screens and icons and opens them in `insight.exe`. Files Insight cannot open are detected and only produce a warning.
- **FAQ / Guide** with search, based on the MarvelMods guide *Creating a Character from Scratch*.
- Everything created is tracked, so **Delete this created character** undoes it all.

### Interface & Tools

- New look with CustomTkinter (bundled): rounded buttons and cards, sharp on high-DPI screens.
- **Light and dark themes**, switched instantly.
- **Command palette** (`Ctrl+Shift+P`) to find any action, character sheet or file.
- Status dots in the character list (in game / not in game / other game / created).
- **Audio editor** for `.zsm`/`.zss` sound banks.

---

## ✨ Key Features

### 1. Advanced Power Transfer

One of the main highlights of MUA Modding Studio is its ability to transfer much more than just a power's code.

When copying or adding powers to another character, the tool can also transfer the associated assets and configurations.

**A complete power transfer can include:**

- **Power Code:** The ability definition and its configuration.
- **Animations:** Associated animation files and references.
- **Sounds:** Sound effects linked to the ability.
- **Visual Effects:** Particle effects and other visual elements used by the power.
- **Associated Talents:** The corresponding talent definitions, preserving the relationship between powers and talents.

This makes transferring abilities between characters significantly easier while helping preserve their original behavior and presentation.

### 2. Talent Management

Manage and customize character talents with dedicated tools.

- **Power + Talent Copy:** Copy a power together with its associated talent.
- **Talent Values Reordering:** Reorganize talent values to make editing and balancing easier.
- **Simplified Balancing:** Improve the workflow for adjusting character attributes and power progression.

The ability to reorganize talent values is particularly useful when working with complex character configurations and balancing multiple characters.

### 3. Fightmove Management

Transfer and reuse fightmoves between characters.

- **Copy Fightmoves:** Transfer fightmoves from one character to another.
- **Combat Customization:** Experiment with different combinations of combat moves and character configurations.
- **Animation Reuse:** Simplify the process of reusing existing character animations and movesets.

### 4. Built-in Animation Mixer

MUA Modding Studio includes the **Animation Mixer**, bringing animation-related functionality directly into the application.

This allows you to access animation-mixing tools without constantly switching between separate utilities.

### 5. Herostat & NPC Stat Editors

The application supports editing both major character configuration files:

- **Herostat Editor:** Modify configurations and properties for playable characters.
- **NPC Stat Editor:** Edit configurations and properties for NPCs.

Having both editors in the same environment makes character customization and mod development more convenient.

### 6. NPC Power Assignment

Customize NPCs by assigning them powers and abilities from other characters.

This opens up additional possibilities for creating unique enemies, allies, and custom NPC configurations.

---

## 🧪 Experimental Features

### Hero-to-NPC Power Conversion

An experimental feature allows you to adapt powers originally designed for playable heroes so they can be used by NPCs.

The objective is to make it possible to reuse playable-character abilities in NPC configurations, expanding the possibilities for character and gameplay customization.

**Current testing status:**

- Tested by transferring powers from **Sinestro** to **Super-Skrull**.
- Initial results were successful, with the transferred powers working as expected in the tested scenario.

<sub>Experimental feature — compatibility and behavior may vary depending on the character and ability.</sub>

**Important: NPC Limitations**

NPCs have their own technical limitations and do not necessarily support every feature available to playable characters.

Some abilities may require additional adjustments, and certain animations, effects, or behaviors may not work correctly when transferred.

This functionality is experimental and should be considered a work in progress.

---

## 🛠️ Requirements & Dependencies

Before using MUA Modding Studio, make sure the following dependencies are installed and properly configured.

| Dependency | Purpose |
|---|---|
| **Python** | Required to run the application. |
| **Tkinter** | Required for the graphical interface. Usually included with standard Python installations. |
| **Alchemy** | Required to open, view, and edit `.igb` files used by Marvel: Ultimate Alliance. |
| **Blender 4.5+** (optional) | Only for the Converter: opens FBX, GLB and OBJ and reduces heavy meshes. The `mua_igb` add-on is already included. |

### Important Notes

- Make sure Python is installed and accessible from your system.
- Verify that your Python installation includes Tkinter support.
- Install and configure the appropriate **Alchemy version** compatible with the MUA modding tools.
- The MUA modding utilities are already included with the application.
- Alchemy is an external dependency and must be installed separately.
- The character creator's viewer uses Alchemy's `insight.exe` (default: `C:\Alchemy\ArtistPack\insight\DX9\insight.exe`; another path can be chosen in the app).

**Note:** Use the Alchemy version compatible with the tools included in your setup. The exact tested version should be specified in the project documentation.

---

## 🚀 Installation & Setup

Getting started is simple. No complicated installation process is required.

### Installation Steps

1. Open your *Marvel: Ultimate Alliance (2006)* installation directory.
2. Create a folder named `tools` in the game's root directory.
3. Place the MUA Modding Studio files inside the newly created `tools` folder.
4. Run `Install dependencies.bat` (checks Python 3.10+ with Tkinter and installs Pillow and numpy). Alchemy is optional (Insight viewer).
5. Run `Run MUA Studio.bat`. See `INSTALL.md` for a step-by-step guide.
6. The application will launch and be ready to use.
7. **First run:** a short setup window asks for the game folder (if it can't find it), the language and the theme, and offers to install Pillow/numpy. Nothing is written to your game files.
8. **Check the install:** *Help › Verify installation...* (quick) or `Run Selfcheck.bat` (full, includes the windows). It only reads your game folder.
9. **If something breaks:** errors are saved in the `logs\` folder next to the app. Use *Copy report* in the error dialog and send it along; personal paths are masked. Nothing is sent over the network. Module maturity (tested / experimental) is listed in `docs/MATURIDADE.md`.

**That's it!**

All the MUA modding utilities required by the application are already included in the package. You only need to configure the external dependencies mentioned above.

### Expected Folder Structure

```text
Marvel Ultimate Alliance/
│
├── Marvel.exe
├── data/
├── packages/
│
└── tools/
    └── MUA Modding Studio/
        ├── [Application Files]
        ├── [Included MUA Tools]
        └── [Launch .bat]
```

*Folder structure is illustrative. Actual filenames and organization may vary.*

---

## 🎯 Project Goals

MUA Modding Studio aims to make Marvel: Ultimate Alliance modding more accessible by bringing essential utilities and workflows together in one integrated environment.

The project focuses on:

- Reducing repetitive manual file editing.
- Simplifying power and talent transfers.
- Making character customization easier.
- Improving the workflow for animation and fightmove editing.
- Expanding possibilities for NPC customization.
- Making mod and booster development more organized and accessible.

**Less time dealing with repetitive file editing. More time creating, experimenting, and improving the game.**

---

## 🙏 Credits

MUA Modding Studio stands on the work and research of the MUA modding community. Special thanks to:

- **nikita488** – animation tools for MUA (Animation Creation Tool and the Alchemy version hack used by the Animation Mixer).
- **ak2yny** – Animation Creation Tool for MUA and community tools and research.
- **UltraMegaMagnus** – author of the **`mua_igb`** Blender add-on (MUA1 IGB Importer / Exporter), included in the `mua_igb/` folder: the Converter uses it to write the `.igb` files. Also for the knowledge and contributions shared with the community.
- **Folv** – *Folv's MUA Mod Manager 2.0*; the Gallery module (IGB viewer, roster and installer) adapts its ideas and IGB reading rules.
- **The ArtCraft team** – for their work and tools for the community.
- **Outsider** and **JZS** – for the tutorials that taught a lot of what is automated here.

Also thanks to Vicarious Visions, defogexa and everyone at MarvelMods.com who documented the game files.

---

## ⚠️ Disclaimer

MUA Modding Studio is an independent community project created for modding and customization purposes.

It is not affiliated with, endorsed by, or officially supported by Marvel, Activision, or the original developers of *Marvel: Ultimate Alliance*.

All trademarks and game-related assets belong to their respective owners.

---

<a id="portugues"></a>

# 🇧🇷 Português

## Visão Geral

O **MUA Modding Studio** é uma IDE (Ambiente Integrado de Desenvolvimento) criada para facilitar a criação, edição e gerenciamento de mods e boosters para *Marvel: Ultimate Alliance (2006)*.

A proposta é reunir todas as ferramentas essenciais para modificação do jogo em uma única aplicação, proporcionando um fluxo de trabalho mais organizado, prático e eficiente.

Com o MUA Modding Studio, você pode transferir poderes entre personagens, atribuir habilidades a NPCs, copiar fightmoves, editar configurações de personagens, gerenciar animações e experimentar novas possibilidades de gameplay.

Em vez de alternar entre diversos utilitários e editar manualmente diferentes arquivos do jogo, você pode realizar várias dessas tarefas diretamente em um único ambiente.

## 🆕 Novidades da Versão 2.3.0 — Conversor de modelos, logo do menu e interface nova

### Conversor de modelos e animações (módulo novo)

*Criar › Converter modelo de outro jogo*, ou `Run Conversor.bat`. Transforma modelos de outros jogos em skins `.igb` do MUA. O arquivo `.igb` é gravado pelo addon **`mua_igb`, do UltraMegaMagnus**, que já vem junto.

- **Jogos com perfil pronto**: DC Universe Online (`.psk`), Injustice 2 Mobile (`.xps`), DC Unchained, Justice League Superhero, Marvel Future Fight e DC Legends (`.fbx`), além de modelos XPS/XNALara.
- **Qualquer outro modelo** (FBX, GLB, OBJ, PSK, XPS): se o Studio não conhece o esqueleto, você liga os ossos na tela **Ligar ossos**. Ele sugere as ligações pelos nomes, espelha um lado para o outro e salva como template para os próximos modelos do mesmo jogo.
- **Transparência automática no XPS**: cabelo, renda, malha recortada e vidro já saem transparentes, conforme o próprio modelo declara. A prévia mostra cada peça como ela vai sair.
- **Peças**: ligar e desligar cada parte, trocar a textura, prender capa e armas no osso certo e reduzir a malha. As armas saem num arquivo à parte.
- **Esqueletos base**: masculino, feminino, grande e outros. Dá para adicionar a sua própria skin como base.
- **Animações**: FBX de DC Unchained, Justice League Superhero e Marvel Future Fight, e **`.kf` do Freedom Force** (este sem precisar do Blender). Saem soltas ou num conjunto pronto.
  - Escolha em cada uma se ela **repete (loop)** ou toca uma vez.
  - Botões **Marcar todas** e **Desmarcar todas**.
  - O pé fica preso no chão, e andar e correr já saem com a velocidade do jogo.
- **Ajustar pesos**: seleção de vértices no estilo do 3ds Max (retângulo, círculo, laço, pincel, peça inteira), peso exato, pincel de peso, suavizar, copiar um lado para o outro e desfazer.
- **Boltons**: mover, girar e redimensionar um bolton pronto, aplicar o mesmo ajuste a vários, ou criar um novo no lugar de outro. Também põe criaturas e projéteis em pé quando são soltos no mundo.
- **Blender**: necessário para FBX, GLB e OBJ, e para reduzir malha pesada (versão 4.5 ou mais nova). PSK e XPS leves e os `.kf` funcionam sem ele. *Ajuda › Integração com o Blender* explica, procura o programa e testa.

### Logo do menu (módulo novo)

*Assets › Logo do menu*, ou `Run Logo do menu.bat`. Troca o logo do menu principal por qualquer imagem: arraste e redimensione na prévia, grave no jogo ou salve numa pasta. O logo original fica guardado, e um botão põe ele de volta.

### Interface nova

- **Módulos em abas**: cada ferramenta abre como aba da janela principal, ao lado, ou em janela própria (botão direito na aba). O Studio lembra o lugar de cada uma.
- **Ficha do personagem** com skin 3D, HUD, prévia de animação e ajuste fino dos poderes na própria tela.
- **Visual refeito**: telas, ícones e fontes novos, nos temas claro e escuro.
- **Mais rápido**: telas montadas só quando aparecem e botões desenhados uma vez só.
- **Corrigido**: o Studio podia fechar sozinho ao abrir um módulo como aba (por exemplo, o Editor de áudio).

### Segurança e primeiro uso

- **Backups e restauração** (menu *Ver*): veja cada momento em que o Studio guardou arquivos, compare com o que está no jogo e ponha de volta tudo ou só alguns arquivos. Restaurar também faz backup antes.
- **Assistente de primeiro uso**: pasta do jogo, idioma, tema e dependências.
- **Verificar instalação** (*Ajuda*, ou `Run Selfcheck.bat`): confere o programa e só lê a pasta do jogo.
- **Registro de erros** na pasta `logs\`, com botão *Copiar relatório*. Os caminhos pessoais são escondidos e nada é enviado pela internet.
- **Selo Experimental / Testado no jogo** em cada módulo. A lista está em `docs/MATURIDADE.md`.

### Animações

- **Uma janela só**, com abas Mixer, Visualizador e Editor. Clicar numa animação já toca.
- **Dois lados, A e B**: compare dois personagens ou conjuntos e envie a animação de um para o outro.
- **Velocidade no chão**: ajuste quanto o personagem anda ao caminhar, correr e correr com turbo, com a opção de acelerar as pernas junto.
- **Repetir ou tocar uma vez** pode ser definido ao gravar a animação.
- Na prévia 3D, o **botão do meio do mouse move a vista**.

### Poderes

- **Testador de golpes em abas**: código do golpe, powerstyle, talento, entidades, efeitos, sons, cores e ícones do poder na mesma janela.
- **Copiar e colar eventos** entre golpes e personagens (`Ctrl+C` / `Ctrl+V`).
- **Referências do personagem**: lista de efeitos e models para inserir no código, com aviso quando o arquivo não existe.
- **Copiar poder** traz também os golpes chamados por gatilhos (por exemplo, a falha de um agarrão) e deixa escolher o nome de cada golpe no destino.
- **Excluir efeitos sem uso**: confere o jogo inteiro antes de apagar, com backup.

### Galeria e texturas

- **Mapa UV**: clique numa parte do modelo para achar na textura e editar só ela.
- **Transparência** de modelos `.igb` (acessórios, construtos e projéteis).
- **HUDs, texturas, ícones e telas de loading** aceitam PNG, JPG, DDS, TGA, BMP, GIF, WEBP, TIF, ICO, PSD ou um `.igb` com uma única imagem.

### Editor de Imagem

- **Misturador de canais** e **Corresponder cor** (passa o tom de outra imagem para a sua).
- **Presets** em todos os ajustes, filtros e efeitos.
- Arrastar e transformar camadas ficou bem mais leve.

### Som, Simulations e Criador

- **Bancos de reserva** no Editor de áudio: guarde sons com etiquetas fora do jogo e copie para qualquer personagem.
- **O mapa do Simulations** (e o do Trocador de NPC e de Lugares) gira e inclina: arraste com o botão direito ou use a bússola.
- **Criador de personagem**: origem *Padrão*, com os 50 personagens oficiais que têm arquivos na pasta, para copiar poderes ou servir de base. O elenco também ganhou o filtro *MUA original*.

### O que ainda é experimental

- **Conversor**: skins feitas com o mesmo método já funcionaram no jogo (Cheetah, Captain Cold, Jiraiya), mas nem todo modelo foi testado. As animações do Freedom Force foram conferidas só na prévia do Studio.
- **Ajustar pesos** e os sons levados dos bancos de reserva ainda não foram testados no jogo.
- **Logo do menu**: o logo parado foi confirmado no jogo; a opção de entrar voando ainda não.

## 🆕 Novidades da Versão 2.2.2

- **Corrigido: mannequin invisível no jogo.** Muitas skins não têm cena (`igSceneInfo`) dentro do `.igb`, e o menu só desenha a cena. O criador de mannequin agora cria essa cena ao gravar ou exportar. Confirmado no jogo. Para consertar um mannequin antigo invisível, gere-o de novo.
- **Aviso novo em Problemas**: trigger de arma sem `name = bolton` (a arma não aparece no jogo).
- **Editor de animação — Importar animação (.igb)**: abre animações soltas, como as que os modders distribuem, para ver, editar e gravar no conjunto do personagem.
- **Mixer de animação — Carregar conjunto**: abre um conjunto de qualquer pasta, ou vários `.igb` soltos de uma vez, para copiar animações dele (só leitura).
- **Editor de código de trigger — blocos prontos**: efeito, som, som em loop, rastro, dano, arma na mão, projétil e outros, já com as pastas do personagem.

## 🆕 Novidades da Versão 2.2.1 — Criador de mannequin

- **Armas e acessórios (boltons) gravados dentro do mannequin**: escolha as armas do personagem (*Escolher armas...*) e elas entram no `.igb` do mannequin já na pose. Confirmado no jogo com a cold gun do Captain Cold.
- **Ajuste de cada arma**: tamanho, giro e posição no espaço do osso da mão, por números ou direto na prévia (setas para mover, anéis vermelho/verde/azul para girar em X/Y/Z). Fica salvo para o personagem.
- **Presets de arma**: guarde a posição de uma arma com um nome (ex.: "pistola na mão direita") e use em outro personagem.
- **Mexer os ossos (avançado)**: clique numa junta (ponto amarelo) na prévia e gire pelos anéis; os ossos de baixo acompanham. Vale para a pose parada e para a animada. Zerar um osso ou todos.
- **Presets de pose**: salve uma pose (animação, quadro e ossos girados) com um nome e aplique em outros personagens.
- **Movimento da raiz**: "Parado no lugar" tira o deslocamento do osso raiz para frente/lados (e, se quiser, sobe/desce), para o mannequin animado não sair andando a cada volta do loop.
- **Olhar para a frente do jogo**, **pés no chão**, **espelhar** (braço direito vira esquerdo), **gravar animado** (toca em loop no menu) e comparar tamanho.
- Painel lateral reorganizado em seções que abrem e fecham.

## 🆕 Novidades da Versão 2.2

### Visualizador com GPU
- O visualizador 3D (Galeria, Move tester, mannequins, palco) agora pode **desenhar pela placa de vídeo** (OpenGL do próprio Windows, nada para instalar): perspectiva, profundidade de verdade, luz por pixel e antisserrilhado — mais bonito e bem mais fluido. Sem OpenGL, volta sozinho para o desenho por CPU.

### Animação
- **Editor de animação**: cortar, mudar a velocidade, emendar o loop, espelhar e girar o esqueleto; grava no set (`actors/<set>.igb`).
- **Linha do tempo no Move tester**: régua em segundos, trilhas de golpes, dano, efeitos e sons; zoom, arrastar e **editar os triggers** (mover, adicionar, remover) direto na linha do tempo.

### Som e poderes
- Mixer de som: escolher o nome de cada som no banco de destino antes de copiar, variações e seleção melhores.
- **Remover efeitos** dos golpes de um poder sem mexer em código.
- Melhorias na cópia de poder e na importação de animações (golpes de agarrar, planejamento das animações).

### Exportação
- **Trazer personagem de outra pasta** (outro jogo / avulso) para o jogo: copia só o que falta, com backup do que for substituído.
- Melhorias no compilar/exportar; blocos guardados do herostat mantêm histórico (nada é apagado).

### Módulos novos
- **Músicas** (`Run Musicas.bat`): ouvir, exportar e trocar as músicas do jogo.
- **Vídeos** (`Run Videos.bat`): galeria de `movies/*.sfd`, legendas e conversão.
- **Texturas de mapa**: ver, exportar, editar e trocar as texturas dentro do `.igb` dos mapas, inclusive texturas que se movem.
- **Simulations**: criar arenas novas a partir de qualquer mapa com minimapa, pôr pontos e editar os objetivos.

### Visual
- Vários ajustes de interface nos módulos (tamanho das janelas lembrado, Esc fecha diálogos, tabelas, espaçamento, modo inglês).

## 🆕 Novidades da Versão 2.1

### Personagens, trajes e mannequins
- **Trocar nome interno**: renomeia o nome interno do personagem (herostat `name`, pacotes, `.chrb` e spawners) de uma vez.
- **Trocar número da skin**: renumera os trajes e atualiza tudo que usa o número — `.igb` da skin, HUD, tela de loading, mannequin e pacotes.
- **Criador de mannequin**: monta o mannequin posado do menu (Galeria / botão direito → Visual → *Criar mannequin*).
- **Lugares** (`lugares/`, `Run Lugares.bat`): nome das zonas nos pontos de extração / save e a imagem do ponto de extração.

### Compilar personagem
- Escreva o seu **LEIAME** na janela de compilar; ele fica guardado para a próxima vez.
- **Descrição automática dos poderes** no LEIAME (nome, tipo, nível, descrição e passivos), ou *Inserir poderes* em qualquer ponto do texto.
- **Compilar só os arquivos alterados** desde a última compilação (ou comparando com a pasta de destino).
- **Escolher quais pastas** compilar.
- Models usados **dentro dos efeitos** (`modelname`, ex.: os planetas do Parallax) agora vão junto.

### Poderes
- **Renomear o poder e editar descrição e tipo** direto no inspetor da ficha (F2 na lista de poderes).
- Copiar poder agora leva também os efeitos de `beameffect`, `hitenemyeffect`, `acteffect`, `paineffect`, `projectileeffect`, `attackfx`… e coloca os **models de bolton** e os **boltons animados** (`actorskin` / `anim_set`) nos pacotes do destino.

### Áudio
- Melhorias no editor de sons (variações, sons de outro banco).

## 🆕 Novidades da Versão 2.0

Módulos novos, cada um também roda sozinho pelo seu `.bat`:

- **Simulations** (`simulador/`, `Run Simulations.bat`): edita as missões do simulador — título, herói, arena, **troca do chefe** (bossname, vilão do spawner e must-die juntos), tempo, vida/dano.
- **Diálogos / roteiro** (`dialogos/`, `Run Dialogos.bat`): lê e **reescreve conversas** num editor em formato de roteiro; clique direito num herói/NPC lista só as conversas em que ele fala.
- **Loadscreens** (`loadscreens/`, `Run Loadscreens.bat`): mostra qual tela de loading o jogo usa para cada traje, zona ou chefe e permite trocar.
- **Editor de Imagem** (`imagem/`, `Run Editor de Imagem.bat`): editor leve para HUDs, ícones de poder, telas de loading e texturas; abre e salva `.psd` com camadas e grava direto no jogo (com backup).
- **Catálogo de poderes** no criador de personagem: busca todos os poderes de uma pasta de jogo por nome, descrição, tipo, tier e personagem.
- Leitor de **Automap** (mapas das zonas).

### ⚠️ Observações da 2.0

- **O Editor de Imagem não é perfeito** — é uma versão bem simplificada. Caso queira algo mais complexo, é melhor editar no Photoshop ou similar e depois carregar a imagem no app.
- **As partes que envolvem NPCs e afins são bem experimentais.** Fiz testes trocando poderes, reescrevendo diálogos e trocando o chefe na simulação, mas ainda assim podem haver bugs. Mantenha backups.

## 🆕 Novidades da Versão 1.5

### Interface nova
- **Barra de atividades** à esquerda (Elenco, Jogo, Assets, Criar, Explorar, Ajustes; `Ctrl+1..6`) e uma lista única de personagens com filtro de **Origem** (Todos, Jogo, NPCs, Criados, Outro jogo, Avulsos).
- **Ficha do personagem** com abas (Visão geral, Poderes, Skins e HUDs, Animações, Sons, Arquivos, Verificar) e **inspetor do poder**: descrição, ordem de liberação, efeitos usados pelo poder e reordenação.
- Status com forma e cor (● no jogo, ○ fora do jogo, ■ outro jogo, ◆ criado), foco por teclado em tudo, texto nunca abaixo de 9 pt e aviso de "alterações não salvas" antes de perder algo.
- **Listas com busca:** toda lista de personagem e de poder abre um campo de busca ao clicar ou digitar.

### Poderes, efeitos e models
- **Copiar vários poderes ou FightMoves de uma vez**, marcando com um clique simples.
- **Efeitos por poder:** cada efeito mostra qual poder o usa; os que nada usa aparecem em vermelho como *Não usado*.
- **Renomear efeito** atualiza junto todo powerstyle, entidade, talento, herostat e pacote que o cita.
- **Copiar efeitos e models** entre personagens (inclusive entre pastas de jogo diferentes), com a seção **Models** de cada personagem (boltons, armas, models de efeitos).
- **Cores do poder:** recolore todos os efeitos de um poder de uma vez.
- Se o destino já tem um efeito diferente com o mesmo nome, a cópia entra como `<origem>_<nome>`, com aviso.

### Personagens, NPCs e mapas
- **Trocar o número interno** do personagem (ex.: 100 → 211): skins, HUDs, manequim, telas de carregamento, sets de animação, pacotes e herostat.
- **Excluir personagem criado** primeiro compila o personagem numa pasta e manda essa pasta para a Lixeira do Windows.
- **Aba NPCs**, correções no editor de NPCStat, **compilar NPC** numa pasta e **Trocar NPC do mapa / montar lutas** (módulo novo `spawner/`).
- Módulo **Galeria**: visualizador de IGB (skins, HUDs, manequins) sem o Insight, roster visual e instalador de personagens.

### Editor e áudio
- **Localizar e substituir** (`Ctrl+H`, string exata, substituir próximo / todos) e **copiar / excluir blocos inteiros** pelo botão direito ou pela estrutura do arquivo.
- **Editor de áudio:** marca vários sons com um clique, Shift+clique para intervalo, e **move** sons entre bancos.

## 🆕 Novidades da Versão 1.1

### Criar Personagem do Zero (módulo novo)

Abra em **Ferramentas › Criar personagem do zero (assistente)...** ou rode `Run Character Creator.bat` sozinho. Fica na pasta `creator/`, separado do resto do app.

- **Assistente em 7 etapas:** personagem-base › identidade (nome, número 0-255, banco de som) › skins e HUD (até 6, com hex-edit automático da skin) › mannequin, telas de loading e retrato › atributos (body/strength/mind, autospend, tamanho, voo) › **poderes** › revisão e criar.
- **Poderes montados pela interface, sem mexer em código:** lista *Poder 1..N* em que cada poder mantém o original ou aprende a técnica de qualquer personagem; renomear (nome, tipo, descrição); **ajuste fino** com barras em % do original (dano, custo de energia, duração...) mostrando o valor no nível 1 e no máximo; tipo de dano e empurrão por escolha; alcance, velocidade, quantidade, atravessar inimigos, tempo de carga e tamanho/duração/explosão do projétil. A ordem da lista vira a ordem de liberação.
- **Editar poderes** de um personagem que já existe, com a mesma interface.
- **Visualizador no Insight (Alchemy):** lista skins, HUDs, mannequin, telas de loading e ícones de um personagem e abre no `insight.exe`. Arquivos que o Insight não consegue abrir são detectados e só geram um aviso.
- **FAQ / Guia** com busca, baseado no guia *Creating a Character from Scratch* do MarvelMods.
- Tudo o que é criado fica registrado: **Excluir este personagem criado** desfaz tudo.

### Interface e Ferramentas

- Visual novo com CustomTkinter (já incluído): botões e cartões arredondados, nítido em telas com DPI alto.
- **Tema claro e escuro**, troca na hora.
- **Paleta de comandos** (`Ctrl+Shift+P`) para achar qualquer ação, ficha ou arquivo.
- Bolinhas de status na lista de personagens (no jogo / fora / outro jogo / criado).
- **Editor de áudio** para os bancos de som `.zsm`/`.zss`.

---

## ✨ Principais Funcionalidades

### 1. Transferência Avançada de Poderes

Um dos grandes diferenciais do MUA Modding Studio é a capacidade de transferir muito mais do que apenas o código de um poder.

Ao copiar ou adicionar poderes a outro personagem, a ferramenta também pode transferir os recursos e configurações associados à habilidade.

**Uma transferência completa pode incluir:**

- **Código do Poder:** Definição e configuração da habilidade.
- **Animações:** Arquivos e referências de animações associados ao poder.
- **Sons:** Efeitos sonoros vinculados à habilidade.
- **Efeitos Visuais:** Partículas e demais elementos visuais utilizados pelo poder.
- **Talentos Associados:** Definições dos talentos correspondentes, preservando a relação entre poderes e talentos.

Isso torna a transferência de habilidades entre personagens muito mais prática, ajudando a preservar seu comportamento e apresentação originais.

### 2. Gerenciamento de Talentos

Gerencie e personalize os talentos dos personagens por meio de ferramentas dedicadas.

- **Cópia de Poder + Talento:** Copie um poder juntamente com seu talento associado.
- **Reordenação de Talent Values:** Reorganize os valores dos talentos para facilitar a edição e o balanceamento.
- **Balanceamento Simplificado:** Facilite os ajustes de atributos dos personagens e da progressão dos poderes.

A possibilidade de reorganizar os talent values é especialmente útil ao trabalhar com configurações complexas e balancear diferentes personagens.

### 3. Gerenciamento de Fightmoves

Transfira e reutilize fightmoves entre personagens.

- **Copiar Fightmoves:** Transfira fightmoves de um personagem para outro.
- **Personalização de Combate:** Experimente diferentes combinações de movimentos e configurações de combate.
- **Reutilização de Animações:** Simplifique o reaproveitamento de animações e conjuntos de movimentos existentes.

### 4. Animation Mixer Integrado

O MUA Modding Studio também conta com o **Animation Mixer**, disponibilizando funcionalidades relacionadas à combinação de animações diretamente na aplicação.

Assim, você pode acessar essa ferramenta sem precisar alternar constantemente entre diferentes utilitários.

### 5. Editores de Herostat e NPC Stat

A aplicação permite editar os dois principais arquivos de configuração de personagens:

- **Herostat Editor:** Modificação das configurações e propriedades dos personagens jogáveis.
- **NPC Stat Editor:** Edição das configurações e propriedades dos NPCs.

Ter os dois editores disponíveis no mesmo ambiente facilita a personalização de personagens e o desenvolvimento de mods.

### 6. Atribuição de Poderes a NPCs

Personalize NPCs atribuindo poderes e habilidades de outros personagens.

Isso abre novas possibilidades para criar inimigos, aliados e configurações personalizadas de NPCs.

---

## 🧪 Funcionalidades Experimentais

### Conversão de Poderes de Heróis para NPCs

Uma funcionalidade experimental permite adaptar poderes originalmente desenvolvidos para heróis jogáveis para que possam ser utilizados por NPCs.

O objetivo é possibilitar o reaproveitamento de habilidades de personagens jogáveis em configurações de NPCs, ampliando as possibilidades de personalização de personagens e gameplay.

**Status atual dos testes:**

- Teste realizado transferindo poderes do **Sinestro** para o **Super-Skrull**.
- Os resultados iniciais foram positivos, com os poderes transferidos funcionando conforme esperado no cenário testado.

**Importante: Limitações dos NPCs**

NPCs possuem limitações técnicas próprias e não necessariamente suportam todos os recursos disponíveis para personagens jogáveis.

Algumas habilidades podem exigir ajustes adicionais, e determinadas animações, efeitos ou comportamentos podem não funcionar corretamente após a transferência.

Essa funcionalidade ainda é experimental e deve ser considerada um recurso em desenvolvimento.

---

## 🛠️ Requisitos e Dependências

Antes de utilizar o MUA Modding Studio, certifique-se de que as seguintes dependências estejam instaladas e configuradas corretamente.

| Dependência | Finalidade |
|---|---|
| **Python** | Necessário para executar a aplicação. |
| **Tkinter** | Necessário para a interface gráfica. Geralmente já acompanha as instalações padrão do Python. |
| **Alchemy** | Necessário para abrir, visualizar e editar arquivos `.igb` utilizados pelo Marvel: Ultimate Alliance. |
| **Blender 4.5+** (opcional) | Só para o Conversor: abre FBX, GLB e OBJ e reduz malha pesada. O addon `mua_igb` já vem junto. |

### Observações Importantes

- Certifique-se de que o Python esteja instalado e acessível pelo sistema.
- Verifique se sua instalação do Python possui suporte ao Tkinter.
- Instale e configure a **versão adequada do Alchemy**, compatível com as ferramentas de modding do MUA.
- Os utilitários de modificação do MUA já estão incluídos na aplicação.
- O Alchemy é uma dependência externa e precisa ser instalado separadamente.
- O visualizador do criador de personagem usa o `insight.exe` do Alchemy (padrão: `C:\Alchemy\ArtistPack\insight\DX9\insight.exe`; dá para escolher outro caminho no app).

**Observação:** Utilize a versão do Alchemy compatível com as ferramentas incluídas na sua configuração. A versão exata testada deverá ser informada na documentação do projeto.

---

## 🚀 Instalação e Configuração

Começar a utilizar é simples. Não é necessário realizar uma instalação complexa.

### Passo a Passo

1. Acesse a pasta raiz de instalação do *Marvel: Ultimate Alliance (2006)*.
2. Crie uma pasta chamada `tools` dentro do diretório principal do jogo.
3. Coloque os arquivos do MUA Modding Studio dentro da pasta `tools`.
4. Certifique-se de que Python, Tkinter e a versão necessária do Alchemy estejam instalados.
5. Execute o arquivo `.bat` disponibilizado.
6. A aplicação será iniciada e estará pronta para utilização.
7. **Primeira vez:** uma janela curta pede a pasta do jogo (se não achar sozinha), o idioma e o tema, e oferece instalar Pillow/numpy. Nada é gravado nos arquivos do jogo.
8. **Conferir a instalação:** *Ajuda › Verificar instalação...* (rápido) ou `Run Selfcheck.bat` (completo, com as janelas). Só lê a pasta do jogo.
9. **Se algo der errado:** os erros ficam na pasta `logs\` ao lado do programa. Use *Copiar relatório* na caixa de erro e envie; caminhos pessoais saem mascarados. Nada é enviado pela rede. A maturidade de cada módulo (testado / experimental) está em `docs/MATURIDADE.md`.

**Pronto!**

Todas as ferramentas de modificação do MUA necessárias para a aplicação já estão incluídas no pacote. Você só precisa configurar as dependências externas mencionadas anteriormente.

### Estrutura Esperada de Pastas

```text
Marvel Ultimate Alliance/
│
├── Marvel.exe
├── data/
├── packages/
│
└── tools/
    └── MUA Modding Studio/
        ├── [Arquivos da Aplicação]
        ├── [Ferramentas MUA Incluídas]
        └── [Arquivo .bat para Inicialização]
```

*Estrutura ilustrativa. Os nomes e a organização reais dos arquivos podem variar.*

---

## 🎯 Objetivos do Projeto

O MUA Modding Studio tem como objetivo tornar o modding de Marvel: Ultimate Alliance mais acessível, reunindo ferramentas e fluxos de trabalho essenciais em um único ambiente integrado.

O projeto busca:

- Reduzir edições manuais repetitivas.
- Simplificar a transferência de poderes e talentos.
- Facilitar a personalização de personagens.
- Melhorar o fluxo de trabalho para edição de animações e fightmoves.
- Ampliar as possibilidades de personalização de NPCs.
- Tornar a criação de mods e boosters mais organizada e acessível.

**Menos tempo com edições manuais repetitivas. Mais tempo criando, experimentando e aprimorando o jogo.**

---

## 🙏 Créditos

O MUA Modding Studio se apoia no trabalho e na pesquisa da comunidade de modding do MUA. Agradecimentos especiais a:

- **nikita488** – ferramentas de animação do MUA (Animation Creation Tool e o version hack do Alchemy usado pelo Mixer de animações).
- **ak2yny** – Animation Creation Tool do MUA e ferramentas e pesquisa da comunidade.
- **UltraMegaMagnus** – autor do addon de Blender **`mua_igb`** (MUA1 IGB Importer / Exporter), que vem na pasta `mua_igb/`: é ele que o Conversor usa para gravar os arquivos `.igb`. Também pelo conhecimento e pelas contribuições compartilhados com a comunidade.
- **Folv** – *Folv's MUA Mod Manager 2.0*; o módulo Galeria (visualizador de IGB, roster e instalador) adapta as ideias e as regras de leitura de IGB dele.
- **Pessoal do ArtCraft** – pelo trabalho e pelas ferramentas para a comunidade.
- **Outsider** e **JZS** – pelos tutoriais que ensinaram muito do que é automatizado aqui.

Obrigado também à Vicarious Visions, ao defogexa e a todos do MarvelMods.com que documentaram os arquivos do jogo.

---

## ⚠️ Aviso Legal

O MUA Modding Studio é um projeto independente da comunidade, desenvolvido para fins de modificação e personalização do jogo.

Não possui vínculo, associação, aprovação ou suporte oficial da Marvel, Activision ou dos desenvolvedores originais de *Marvel: Ultimate Alliance*.

Todas as marcas registradas e os recursos relacionados ao jogo pertencem aos seus respectivos proprietários.

---

*Created for the Marvel: Ultimate Alliance modding community.*
