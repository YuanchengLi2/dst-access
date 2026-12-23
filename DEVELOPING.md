# Working on DST Access

How it works and why is in [DESIGN.md](DESIGN.md). What changed in each version, and how each was tested, is in [CHANGELOG.md](CHANGELOG.md).

- `mod/dst-access`: the mod.
- `speaker/dst_access_speaker.py`: reads the game's log out loud. `speaker/setup_mod.py`: puts the mod into the game.
- `tests/`: runs the mod outside the game.

## Tests

`tests/run_tests.py` runs the mod outside the game: the game's own widget scripts (from its `data/databundles/scripts.zip`) on a fake engine (`tests/fakegame.lua`), in LuaJIT, the same Lua the game uses. It covers popups, arrow-key menus, menus while paused, lobby portraits, the status keys, the warnings, the Space hint, choosing and walking to things, and the crafting menu (making items, placing a structure, no room to place it, Escape not opening the pause menu).

It also checks that every ground type in the game's tile list has a spoken name, that the mod sets no globals, that it reads only what a mod's environment has (the mod runs in a copy of the game's mod environment, and `tests/check_globals.py` reads its bytecode for every name), and that no mod key is one of the game's default keys. Then it runs a second set on the game's real data and code: its container definitions and cooking recipes (`containers.lua`, `cooking.lua`), its rules for what items do to things (`entityscript.lua`, `componentactions.lua`, `PlayerActionPicker`), its `Talker` and `ChatHistory`, its tile list (`tiledefs.lua`), its recipes and crafting categories, its strings, its actions and `BufferedAction`, its `Input` class, its client-to-server request handling (`networkclientrpc.lua`), its `PlayerController`, and its placement rules (`components/map.lua`). Only the engine underneath is faked.

```
python -m venv .venv
.venv\Scripts\pip install lupa
(unzip "...\Don't Starve Together\data\databundles\scripts.zip" into a folder)
.venv\Scripts\python tests\run_tests.py <that folder>
```

`tests/stress_test.py <that folder> [runs] [steps]` starts fresh games and does random key presses and world changes on the game's own code, in all three setups (your own world, another server with and without movement prediction). After every step it checks for errors, stuck or stacked menus, and that the mod goes quiet when nothing changes. A run with planted bugs confirmed that it catches both crashes and silent errors.

The speaker has `--silent`, which prints the messages without speaking them, and `--check`, which lists the speech outputs it can use and quits. `speaker/test_speaker.py` runs it on a fake game log: waiting for the log, reading only the mod's lines, a mod error, a quick repeat, the game restarting, and a second copy. Give it the .exe's path to test the packaged program.

**Building the .exe:** `speaker/build_exe.py` makes `speaker/dist/DST Access.exe` (one file, about 10 MB, with the mod inside) with PyInstaller. `speaker/test_setup.py` tests adding, updating and removing the mod on a made-up game folder. It bundles the speech library's screen reader DLLs, and `--check` on the .exe should list NVDA:
```
python -m venv build-env
build-env\Scripts\pip install -r speaker\requirements.txt pyinstaller
build-env\Scripts\python speaker\build_exe.py
```

## Checklist for the real game

1. **Speed:** does the speaker say "DST Access loaded." within a second of the main menu appearing? If the log is written late, switch to the fallback described in DESIGN.md.
2. **Menus (0.7):** without touching the mouse, press Tab a few times. Is each control read, and does focus stay there? Then host a world with only the keyboard: Host Game, play style, caves, world setup, Generate World, survivor, Go. Do Enter and typing a world name each work once per press? Then move the mouse over a button: is it read?
3. **In game:** do H, J, K and L each say something sensible?
4. **Directions:** stand next to a tree, press K, and check that "up left" really is up and to the left on screen.
5. **Warnings:** wait for dusk and check that the warning is spoken.
6. **0.2, walking:** press K, then N to pick a tree, then G. Does the character walk to it and stop next to it? Is "At Evergreen." said?
7. **0.2, Space hint:** walk up to grass. Is "Space: Pick Grass" said once, not over and over?
8. **0.2, crafting:** press R. Does the game stop the character from moving while the menu is open? Does Escape close only the menu, without opening the pause menu? Does making a torch work? Does a campfire get built next to you?
9. **Errors:** any line starting with `Mod error:` in the speaker window means a game call needs fixing.
