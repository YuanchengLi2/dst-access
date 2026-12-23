"""Tests the built program the way a new player meets it, on a made-up game folder and silently:

    python test_program.py "dist/DST Access.exe"
"""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

exe = str(Path(sys.argv[1]).resolve())


def run(game: Path, log: Path, *extra: str, typed: str | None = "\n", seconds: float = 4) -> str:
    proc = subprocess.Popen([exe, "--silent", "--game", str(game), "--log", str(log), *extra], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    if typed is not None:
        proc.stdin.write(typed)
        proc.stdin.flush()
    time.sleep(seconds)
    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    return proc.communicate(timeout=10)[0]


with tempfile.TemporaryDirectory() as tmp:
    game, log = Path(tmp) / "Don't Starve Together", Path(tmp) / "client_log.txt"
    (game / "mods").mkdir(parents=True)
    (game / "data").mkdir()
    log.write_text("")
    settings, mod = game / "mods" / "modsettings.lua", game / "mods" / "dst-access"
    settings.write_text("-- mine\n")

    out = run(game, log, typed=None)
    assert "Press Enter to add it" in out and not mod.exists(), ("nothing changes until Enter", out)
    out = run(game, log)
    assert "Added DST Access" in out and "DST Access is ready" in out, out
    assert (mod / "modmain.lua").stat().st_size > 100_000 and 'ForceEnableMod("dst-access")' in settings.read_text()
    out = run(game, log, typed=None)
    assert "Press Enter" not in out and "DST Access is ready" in out, ("no questions the second time", out)
    info = mod / "modinfo.lua"
    lines = [('version = "0.1.0"' if l.startswith("version =") else l) for l in info.read_text(encoding="utf-8").split("\n")]
    info.write_text("\n".join(lines), encoding="utf-8")
    out = run(game, log, typed=None)
    assert "Updated DST Access" in out, out
    out = run(Path(tmp) / "nowhere", log, typed=f'"{game}"\n')
    assert "couldn't find" in out and "DST Access is ready" in out, ("a pasted path, with quotes", out)
    out = run(game, log, "--uninstall", typed=None, seconds=7)
    assert "Took DST Access out" in out and not mod.exists() and settings.read_text() == "-- mine\n", out
print("ok: the program")
