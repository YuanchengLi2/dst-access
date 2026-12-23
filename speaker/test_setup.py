"""Tests setup_mod.py on a made-up game folder, never the real one: python test_setup.py"""

from __future__ import annotations

import tempfile
from pathlib import Path

import setup_mod as s

ORIGINAL = b'-- Use the "ForceEnableMod" function\r\n--ForceEnableMod("dst-access")\r\nForceEnableMod("other-mod") -- caf\xe9'


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        library = Path(tmp) / "Library"
        game = library / "steamapps" / "common" / "Don't Starve Together"
        (game / "mods" / "other-mod").mkdir(parents=True)
        (game / "data").mkdir()
        settings = game / "mods" / "modsettings.lua"
        settings.write_bytes(ORIGINAL)
        steam = Path(tmp) / "Steam"
        (steam / "steamapps").mkdir(parents=True)
        (steam / "steamapps" / "libraryfolders.vdf").write_text(
            '"libraryfolders" { "0" { "path" "%s" } }' % str(library).replace("\\", "\\\\"), encoding="utf-8")

        # A game in a second Steam library is found through Steam's own list.
        folders = s.re.findall(r'"path"\s+"([^"]+)"', (steam / "steamapps" / "libraryfolders.vdf").read_text())
        assert [Path(f.replace("\\\\", "\\")) for f in folders] == [library]
        assert s.is_game(game) and not s.is_game(steam)

        assert s.status(game) == "missing", "a commented-out line doesn't count as on"
        s.install(game)
        assert s.status(game) == "ready"
        after = settings.read_bytes()
        assert after.startswith(ORIGINAL + b"\r\n"), "what was there is kept, byte for byte"
        assert after.count(b"\nForceEnableMod(") == 2 and b"\n" not in after.replace(b"\r\n", b"")
        s.install(game)
        assert settings.read_bytes() == after, "installing twice adds nothing twice"

        info = game / "mods" / s.MOD / "modinfo.lua"
        text = info.read_text(encoding="utf-8")
        current = s.version_text(s.bundled_mod())
        for older, expected in (("0.7.9", "old"), ("0.10.0", "ready"), (current, "ready")):
            info.write_text(text.replace(f'version = "{current}"', f'version = "{older}"'), encoding="utf-8")
            assert s.status(game) == expected, older
        info.unlink()
        assert s.status(game) == "missing", "half a mod"

        s.install(game)
        assert s.uninstall(game)
        assert settings.read_bytes() == ORIGINAL + b"\r\n"
        assert not (game / "mods" / s.MOD).exists() and (game / "mods" / "other-mod").is_dir()
        assert s.uninstall(game), "nothing to take out is fine"

        settings.write_bytes(b'ForceEnableMod("dst-access")\n')
        assert not s.uninstall(game), "a line someone wrote themselves is left, and said"
        settings.unlink()
        s.install(game)
        assert s.status(game) == "ready", "no modsettings.lua yet"
    print("ok: setup")


if __name__ == "__main__":
    main()
