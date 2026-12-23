"""Builds "DST Access.exe": one file, with the mod inside, no Python needed to run it.

Run from a Python that has the speaker's requirements and PyInstaller:
    python -m venv build-env
    build-env\\Scripts\\pip install -r requirements.txt pyinstaller
    build-env\\Scripts\\python build_exe.py

The .exe lands in dist\\. The speech library's DLLs (NVDA, JAWS, Dolphin...) are bundled
under accessible_output2\\lib, where dst_access_speaker.use_bundled_libraries() points it.
"""

from pathlib import Path

import accessible_output2
import PyInstaller.__main__

HERE = Path(__file__).resolve().parent
LIB = Path(accessible_output2.__path__[0]) / "lib"

args = [
    str(HERE / "dst_access_speaker.py"),
    "--onefile",
    "--console",  # a plain text window screen readers can read; closing it stops the speaker
    "--name", "DST Access",
    "--add-data", f"{HERE.parent / 'mod' / 'dst-access'};mod/dst-access",
    "--distpath", str(HERE / "dist"),
    "--workpath", str(HERE / "build"),
    "--specpath", str(HERE / "build"),
    "--collect-submodules", "accessible_output2",
    "--noconfirm",
    "--clean",
]
for dll in sorted(LIB.glob("*.dll")):
    args += ["--add-binary", f"{dll};accessible_output2/lib"]

PyInstaller.__main__.run(args)
