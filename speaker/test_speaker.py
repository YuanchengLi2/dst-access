"""Tests the speaker (the script, or the packaged .exe) against a fake game log, silently.

    python test_speaker.py                       # the script
    python test_speaker.py "dist/DST Access.exe"

Checks: it waits for a missing log; speaks only the mod's lines, with interrupts; skips the
game's other lines; says a mod error once; drops a quick repeat; follows the game restarting
(a fresh, shorter log); and a second copy says it's already running instead of doubling speech.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def command(target: str | None) -> list[str]:
    if target:
        return [str(Path(target).resolve())]
    return [sys.executable, str(HERE / "dst_access_speaker.py")]


def start(cmd: list[str], log: Path) -> subprocess.Popen:
    return subprocess.Popen(cmd + ["--silent", "--log", str(log)], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8")


def write(log: Path, text: str, mode: str = "a") -> None:
    with open(log, mode, encoding="utf-8", newline="\n") as f:
        f.write(text)
    time.sleep(0.6)


def main() -> None:
    cmd = command(sys.argv[1] if len(sys.argv) > 1 else None)
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "client_log.txt"
        proc = start(cmd, log)
        time.sleep(3)  # (the packaged program unpacks itself first)
        write(log, "[00:00:01]: game starting\n", "w")      # the game creates its log
        write(log, "[00:00:02]: [DSTACCESS]!DST Access loaded.\n")
        write(log, "[00:00:03]: some other game line\n[00:00:03]: [DSTACCESS] Space: Pick Grass\n")
        write(log, "[00:00:04]: [DSTACCESS]-error bad thing\n[00:00:04]: [DSTACCESS]-error another\n")
        write(log, "[00:00:05]: [DSTACCESS] Got 1 Flint\n[00:00:05]: [DSTACCESS] Got 1 Flint\n")
        write(log, "[00:00:01]: [DSTACCESS]!Restarted.\n", "w")  # the game restarts: fresh log
        # A second copy while this one runs.
        second = subprocess.run(cmd + ["--silent", "--log", str(log)], capture_output=True,
                                text=True, encoding="utf-8", timeout=30)
        time.sleep(0.5)
        # Stop it the way closing its window does: the whole process tree (the packaged program
        # runs as two processes).
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        out = proc.communicate(timeout=10)[0]

    said = [line for line in out.splitlines() if line[:2] in ("! ", "  ")]
    expected = [
        "  DST Access is ready. Keep this window open while you play.",
        "! Waiting for Don't Starve Together.",
        "! DST Access loaded.",
        "  Space: Pick Grass",
        "  The mod hit an error. The details are in the speaker window.",
        "  Got 1 Flint",
        "! Restarted.",
    ]
    if said != expected:
        failures.append(f"said:\n  " + "\n  ".join(said))
    if out.count("Mod error:") != 2:
        failures.append("both errors should be printed in the window")
    if "already running" not in second.stdout:
        failures.append(f"second copy: {second.stdout!r}")

    if failures:
        print("FAIL\n" + "\n".join(failures))
        sys.exit(1)
    print("ok: " + " ".join(cmd))


if __name__ == "__main__":
    main()
