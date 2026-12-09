# Yaz0moto: notes for AI coding assistants

## Authorship
- All work in this repository is by the repository owner (Steammaker212). Never add an AI
  assistant as an author or contributor anywhere: no `Co-Authored-By` lines, no
  "Generated with ..." lines in commits or pull requests, and no AI names in code, comments,
  docs, the changelog or `CREDITS.md`.
- Don't commit or push unless asked; the owner commits.

## Working on the project
- Run from source with `python main.py`. Code must stay Python 3.9 compatible (CI); check with
  `py -3.9 -m py_compile <files>`.
- Tests are plain scripts listed in `.github/workflows/tests.yml`; run each with `python tests/<name>.py`.
  `tests/spritemodels_test.py` draws models only with OpenGL: on Windows set
  `QT_QPA_PLATFORM=windows` (the default `offscreen` has no OpenGL there). Tests that need the
  game's files (a Wii U dump and a Deluxe romfs, paths at the top of each test) skip without them.
- Game dumps are read-only reference material: never write into them.
- Every user-visible change gets a line in `CHANGELOG.md` (under *Unreleased*).

## Updates on the `yaz0moto-updates` branch
### Game models for actors (`yaz0moto/spritemodels.py`, `yaz0data/games/NSMBU/spritemodels.xml`)
- Actors can be drawn with the game's own 3D models (Wii U and Deluxe), animated, following their
  settings. View > Show Game Models / Animate Game Models; Preferences > General > Game Models
  (on/off, animations, Quality, optional actors such as Monty Mole). 184 actors: see
  `docs/game-models.md`. The XML header documents every attribute (variants by `<when>`, parts,
  texture swaps, material fixes such as `mix`, `gain`, `decal`, `opacity`, motion such as `sway`,
  `spin`, `pingpong`, pipe `emerge`).
- Rendering: `dvgl.GLActorRenderer` draws each picture offscreen; `dvrender` reads Wii U (v3)
  and Switch (v8) BFRES, skeletons (Switch Euler bones converted), skeletal and material
  animations, second UV sets. Pictures are read back with `glReadPixels` (drawn upside down so
  rows come out top-down; the background renderer's zone scissor follows that), uniform
  locations are cached.
- Performance: only actors in view draw; all of a level's models load in the background (in
  view first); loaded models are kept in a compressed disk cache (`<user data>/model cache`,
  at most 256 MB, keyed by file stats and code version); animation loops are cached as
  pictures, drawn ahead in spare time, with a per-step drawing budget that counts only model
  drawing; loops too big for the picture cache play live; frames advance one per timer step
  (Windows: 1 ms timer resolution while animating). Quality presets (High, Balanced,
  Performance, Lowest) only change smoothness and memory, never sharpness.
- `spriteicons.py`: the Add Actors palette shows images for actors drawn by auxiliary images,
  liquids and fog.

### Background preview (`dvrender.py`, `dvgl.GLBackgroundRenderer`, `gamedefs.py`)
- The live and static background previews use the game's camera (screen clamped inside the
  zone like the game's BgCam, drawn at level scale), with options in Preferences > General >
  Background Preview (fill view, free camera, offsets, base-game folders for mods that only
  ship some backgrounds). Tests: `tests/bgposition_test.py`.
- Nintendo's backgrounds draw with the game's own shader logic: each material's TEV settings
  (`dvrender.parseShaderArchive`, from a Wii U archive's `.sharc`; for Deluxe the bundled
  `yaz0data/games/NSMBU/dvshaders.json`, read from the Wii U backgrounds) build a per-material
  shader (`dvgl.tevShaderSources`), with the background's fog, lights and light maps (alpha =
  rim light). Materials without settings (mods' own models) use the older approximate shader.

### Sprite settings research (nybbles) (`yaz0data/games/NSMBU/spritedata.xml`)
- Unknown sprite settings were decoded from the decompiled Deluxe main module, checked against
  Wii U and every Nintendo level (101,724 sprites). What players can now do:
  `docs/new-sprite-settings.md`. Evidence for every field (profiles, function addresses, code
  lines, which levels use it, what is proven unused): `docs/sprite-research.md`, including the
  area options and the names given to functions in the Wii U build.
- Each field's comment in the editor says what it does or that it is unused.

### Movement preview (`yaz0moto/movementpreview.py`)
- Two-way, path, rotation (stepped delays from the game's table), bolt and swaying controllers
  move as the game's code does (speeds, acceleration, delays).

### Other
- IDs tab in the palette (`yaz0moto/idstab.py`, `tests/idstab_test.py`): every event,
  movement, path and location ID, who uses it, and problems.
- Discord Rich Presence (`yaz0moto/discordpresence.py`, `tests/discord_test.py`), off by
  default, local IPC only.
- New tests in the workflow: background positioning, game models, IDs tab, Discord.
