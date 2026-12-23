"""DST Access speaker.

Watches Don't Starve Together's client_log.txt and speaks every line the DST Access
mod tags with [DSTACCESS], through NVDA, JAWS or the Windows voice.

Run it before (or after) starting the game: open "DST Access.exe", or python dst_access_speaker.py
The first time, it offers to add the mod to the game; later it updates it (setup_mod.py).
Options: --log "D:\\path\\to\\client_log.txt"   --game "D:\\path\\to\\Don't Starve Together"
--uninstall (take the mod out)   --silent (print only)   --check (list voices, then quit)
"""

from __future__ import annotations

import argparse
import ctypes
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

import setup_mod

APP_NAME = "DST Access"
TAG = "[DSTACCESS]"
POLL_SECONDS = 0.05
REPEAT_WINDOW = 0.6  # drop the same message if it comes again this soon


def use_bundled_libraries() -> None:
    """In the packaged program, the speech library's DLLs are unpacked to a temporary folder
    (sys._MEIPASS), but accessible_output2 looks next to the .exe. Point it at the right place,
    or the NVDA and JAWS connections silently fail and only the Windows voice is left."""
    bundle = getattr(sys, "_MEIPASS", None)
    if getattr(sys, "frozen", False) and bundle:
        from platform_utils import paths

        paths.embedded_data_path = lambda: bundle


class Voice:
    """Speaks through the running screen reader, or the Windows voice if there isn't one."""

    def __init__(self, silent: bool = False) -> None:
        self.output = None
        if silent:
            return
        try:
            use_bundled_libraries()
            from accessible_output2.outputs.auto import Auto

            self.output = Auto()
        except Exception as exc:  # library missing or no speech available
            print(f"Speech is off: {exc}")

    def available(self) -> tuple[list[str], str | None]:
        """The speech outputs that loaded, and the one that would speak right now."""
        if self.output is None:
            return [], None
        names = [getattr(o, "name", type(o).__name__) for o in self.output.outputs]
        active = self.output.get_first_available_output()
        return names, (getattr(active, "name", type(active).__name__) if active else None)

    def say(self, text: str, interrupt: bool) -> None:
        print(("! " if interrupt else "  ") + text, flush=True)
        if self.output is not None:
            try:
                self.output.speak(text, interrupt=interrupt)
            except Exception as exc:
                print(f"Speech failed: {exc}")


def documents_folder() -> Path:
    """The real Documents folder, even when OneDrive has moved it."""
    if sys.platform == "win32":
        try:
            # FOLDERID_Documents
            guid = (ctypes.c_byte * 16).from_buffer_copy(
                bytes.fromhex("D0 9A D3 FD 8F 23 AF 46 AD B4 6C 85 48 03 69 C7".replace(" ", ""))
            )
            path_ptr = ctypes.c_wchar_p()
            shell32 = ctypes.windll.shell32
            shell32.SHGetKnownFolderPath.argtypes = [
                ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)
            ]
            if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(path_ptr)) == 0:
                folder = Path(path_ptr.value)
                ctypes.windll.ole32.CoTaskMemFree(path_ptr)
                return folder
        except Exception:
            pass
    return Path.home() / "Documents"


def find_log(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    candidates = [
        documents_folder() / "Klei" / "DoNotStarveTogether" / "client_log.txt",
        Path.home() / "OneDrive" / "Documents" / "Klei" / "DoNotStarveTogether" / "client_log.txt",
        Path.home() / "Documents" / "Klei" / "DoNotStarveTogether" / "client_log.txt",
    ]
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


ERROR = "error"  # parse() returns (ERROR, details) for a mod error


def parse(line: str) -> tuple[str, bool] | tuple[str, str] | None:
    """Returns (text, interrupt) for a DST Access line, (ERROR, details) for a mod error, or None
    for any other line."""
    at = line.find(TAG)
    if at < 0:
        return None
    rest = line[at + len(TAG):]
    if rest.startswith("-error"):
        return (ERROR, rest[len("-error"):].strip())
    interrupt = rest.startswith("!")
    text = rest[1:].strip()
    return (text, interrupt) if text else None


def follow(path: Path, voice: Voice) -> None:
    """Speaks new tagged lines as the game writes them. Handles the game restarting."""
    handle = None
    position = 0
    buffer = b""
    last_text, last_time = "", 0.0
    waiting_said = False
    error_said = False

    while True:
        if handle is None:
            if not path.exists():
                if not waiting_said:
                    voice.say("Waiting for Don't Starve Together.", True)
                    waiting_said = True
                time.sleep(1)
                continue
            handle = open(path, "rb")
            handle.seek(0, os.SEEK_END)  # only speak what's new
            position = handle.tell()
            buffer = b""

        try:
            size = path.stat().st_size
        except FileNotFoundError:
            handle.close()
            handle = None
            continue

        if size < position:  # the game started again and began a fresh log
            handle.seek(0)
            position = 0
            buffer = b""

        chunk = handle.read()
        if chunk:
            position = handle.tell()
            buffer += chunk
            *lines, buffer = buffer.split(b"\n")
            for raw in lines:
                found = parse(raw.decode("utf-8", errors="replace"))
                if found is None:
                    continue
                if found[0] == ERROR:
                    print("Mod error:", found[1], flush=True)
                    if not error_said:  # once a session: the details are in this window
                        error_said = True
                        voice.say("The mod hit an error. The details are in the speaker window.", False)
                    continue
                text, interrupt = found
                now = time.monotonic()
                if text == last_text and now - last_time < REPEAT_WINDOW:
                    continue
                last_text, last_time = text, now
                voice.say(text, interrupt)
        else:
            time.sleep(POLL_SECONDS)


_instance_lock = None  # kept for the life of the program


def already_running() -> bool:
    """True if another copy of the speaker is running (two copies would say everything twice)."""
    global _instance_lock
    if sys.platform != "win32":
        return False
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    _instance_lock = kernel32.CreateMutexW(None, False, "Local\\DSTAccessSpeaker")
    return kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS


def ask(voice: Voice, text: str) -> str:
    """Says something and waits for Enter. Returns what was typed ("" for just Enter)."""
    voice.say(text, True)
    try:
        return input().strip().strip('"')
    except EOFError:  # nothing to type into: treat it as closing the window
        sys.exit(1)


def set_up(voice: Voice, game: Path | None) -> None:
    """Adds the mod to the game the first time (after asking), and updates it later."""
    if game is None:
        game = setup_mod.find_game()
    while game is None or not setup_mod.is_game(game):
        typed = ask(voice, "I couldn't find Don't Starve Together. To find its folder, go to the game in your Steam "
                           "library, open its context menu, and choose Manage, then Browse local files. "
                           "Paste that folder's path here and press Enter.")
        game = Path(typed) if typed else setup_mod.find_game()
    state = setup_mod.status(game)
    if state == "ready":
        return
    if state == "missing":
        ask(voice, "The DST Access mod isn't on in Don't Starve Together yet. Press Enter to add it, "
                   "or close this window to leave the game as it is.")
    try:
        setup_mod.install(game)
    except OSError as exc:
        print(f"Details: {exc}")
        voice.say("I couldn't add the mod to the game's folder. The details are in this window.", True)
        return
    done = "Added" if state == "missing" else "Updated"
    voice.say(f"{done} DST Access {setup_mod.version_text(setup_mod.bundled_mod())}. "
              "If the game is open, close it and start it again.", True)


def take_out(voice: Voice, game: Path | None) -> None:
    game = game or setup_mod.find_game()
    if game is None or not setup_mod.is_game(game):
        voice.say("I couldn't find Don't Starve Together.", True)
    elif setup_mod.uninstall(game):
        voice.say("Took DST Access out of the game.", True)
    else:
        voice.say("Took the mod's files out, but modsettings.lua in the game's mods folder still has a line for it.", True)


def set_title() -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.kernel32.SetConsoleTitleW(APP_NAME)
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Speaks the DST Access mod's messages.")
    parser.add_argument("--log", help="path to client_log.txt, if it isn't found automatically")
    parser.add_argument("--game", type=Path, help="the game's folder, if it isn't found automatically")
    parser.add_argument("--uninstall", action="store_true", help="take the mod out of the game, then quit")
    parser.add_argument("--silent", action="store_true", help="print the messages without speaking them (for testing)")
    parser.add_argument("--check", action="store_true", help="list the speech outputs that work, then quit (speaks nothing)")
    args = parser.parse_args()
    set_title()

    if args.check:
        names, active = Voice().available()
        print("Speech outputs loaded: " + (", ".join(names) or "none"))
        print("Would speak through: " + (active or "nothing"))
        return

    voice = Voice(silent=args.silent)
    if already_running():
        voice.say("DST Access speaker is already running.", True)
        time.sleep(2)  # long enough to hear it before this window closes
        return
    if args.uninstall:
        take_out(voice, args.game)
        time.sleep(3)  # long enough to hear it before this window closes
        return
    if args.game or not args.log:  # (--log alone is for testing on a made-up log)
        set_up(voice, args.game)
    log = find_log(args.log)
    print(f"Watching {log}")
    voice.say("DST Access is ready. Keep this window open while you play.", False)
    try:
        follow(log, voice)
    except KeyboardInterrupt:
        voice.say("DST Access speaker stopped.", True)


if __name__ == "__main__":
    main()
