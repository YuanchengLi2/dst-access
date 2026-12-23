"""Puts the DST Access mod into Don't Starve Together, and turns it on.

The game's own Mods screen isn't read out until this mod is running, so the speaker does the
setup. It touches two things, both in the game's "mods" folder: its own dst-access folder, and a
marked block of lines at the end of modsettings.lua (the game's file for always-on mods).
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

MOD = "dst-access"
FILES = ("modinfo.lua", "modmain.lua")
BEGIN = "-- DST Access: added by its speaker app"
END = "-- DST Access: end"
BLOCK = f'{BEGIN}\nForceEnableMod("{MOD}")\nDisableLocalModWarning()\n{END}\n'
ENABLED = re.compile(r"""^\s*ForceEnableMod\(\s*["']dst-access["']\s*\)""", re.MULTILINE)


def bundled_mod() -> Path:
    """The mod that came with this program."""
    bundle = getattr(sys, "_MEIPASS", None)
    root = Path(bundle) if bundle else Path(__file__).resolve().parent.parent
    return root / "mod" / MOD


def steam_folders() -> list[Path]:
    """Every Steam library on this computer."""
    roots: list[Path] = []
    if sys.platform == "win32":
        import winreg

        for hive, key, name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, key) as handle:
                    roots.append(Path(winreg.QueryValueEx(handle, name)[0]))
            except OSError:
                pass
    roots.append(Path(r"C:\Program Files (x86)\Steam"))
    found: list[Path] = []
    for root in roots:
        found.append(root)
        try:
            text = (root / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        found += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', text)]
    return found


def is_game(folder: Path) -> bool:
    return (folder / "mods").is_dir() and (folder / "data").is_dir()


def find_game() -> Path | None:
    for library in steam_folders():
        game = library / "steamapps" / "common" / "Don't Starve Together"
        if is_game(game):
            return game
    return None


def version(folder: Path) -> tuple[int, ...] | None:
    """The version in a mod folder's modinfo.lua, or None if the mod isn't all there."""
    if not all((folder / name).is_file() for name in FILES):
        return None
    text = (folder / "modinfo.lua").read_text(encoding="utf-8", errors="replace")
    found = re.search(r'^version\s*=\s*"([\d.]+)"', text, re.MULTILINE)
    return tuple(int(n) for n in found.group(1).strip(".").split(".")) if found else (0,)


def version_text(folder: Path) -> str:
    return ".".join(str(n) for n in version(folder) or ())


def read_settings(game: Path) -> str:
    """modsettings.lua as it is, line endings included. (latin-1 keeps every byte.)"""
    path = game / "mods" / "modsettings.lua"
    return path.read_bytes().decode("latin-1") if path.exists() else ""


def write_settings(game: Path, text: str) -> None:
    (game / "mods" / "modsettings.lua").write_bytes(text.encode("latin-1"))


def is_enabled(game: Path) -> bool:
    return ENABLED.search(read_settings(game)) is not None


def status(game: Path) -> str:
    """'missing' (or turned off), 'old', or 'ready'."""
    there = version(game / "mods" / MOD)
    if there is None or not is_enabled(game):
        return "missing"
    return "old" if there < (version(bundled_mod()) or (0,)) else "ready"


def install(game: Path) -> None:
    """Adds the mod, or updates it, and makes sure it's on. Other mods' lines are left alone."""
    target = game / "mods" / MOD
    target.mkdir(exist_ok=True)
    for name in FILES:
        shutil.copyfile(bundled_mod() / name, target / name)
    if not is_enabled(game):
        text = read_settings(game)
        newline = "\r\n" if "\r\n" in text else "\n"
        if text and not text.endswith("\n"):
            text += newline
        write_settings(game, text + BLOCK.replace("\n", newline))


def uninstall(game: Path) -> bool:
    """Takes out what install() added. Returns False if the mod is still turned on by a line that
    this program didn't write."""
    target = game / "mods" / MOD
    for name in FILES:
        (target / name).unlink(missing_ok=True)
    if target.is_dir() and not any(target.iterdir()):
        target.rmdir()
    text = read_settings(game)
    block = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END) + r"\r?\n?", re.DOTALL)
    if block.search(text):
        write_settings(game, block.sub("", text))
    return not is_enabled(game)
