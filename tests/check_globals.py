"""Checks the globals the mod sets and reads, by reading LuaJIT bytecode (no game needed).

Sets: the mod should set none. A name set before its `local` declaration lands in a separate global
and the rest of the mod never sees it.

Reads: a mod runs in a small environment of its own (mods.lua CreateEnvironment), not the game's
globals. Anything else (tonumber, pcall, rawget, os, debug...) is nil there and must come through
GLOBAL. This check sees every line, including ones no test reaches.
Run: python tests/check_globals.py
"""

import sys
from pathlib import Path

import lupa.luajit21 as lupa

MOD = Path(sys.argv[1]) if __name__ == "__main__" and len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "mod" / "dst-access" / "modmain.lua"

lua = lupa.LuaRuntime()
find = lua.eval(r'''
function(src, name, sample_src)
    local util = require "jit.util"
    -- Learn the opcode from a one-line sample ("x = 1": set; "local y = x": read), rather than
    -- hard-coding it.
    local sample = assert(loadstring(sample_src))
    local GSET
    for pc = 1, 10 do
        local ins = util.funcbc(sample, pc)
        if ins == nil then break end
        local op = ins % 256
        local k = util.funck(sample, -1 - math.floor(ins / 65536) % 256)  -- operand D: string const
        if k == "x" then GSET = op end
    end
    assert(GSET, "couldn't find the set-global opcode")
    local fn = assert(loadstring(src, name))
    local found = {}
    local function walk(f)
        local info = util.funcinfo(f)
        for pc = 1, info.bytecodes do
            local ins = util.funcbc(f, pc)
            if ins and ins % 256 == GSET then
                local d = math.floor(ins / 65536)
                found[#found + 1] = tostring(util.funck(f, -1 - d)) .. " (line " .. tostring(util.funcinfo(f, pc).currentline) .. ")"
            end
        end
        for i = 1, info.gcconsts do
            local k = util.funck(f, -i)
            if type(k) == "proto" or (type(k) ~= "string" and type(k) ~= "table" and type(k) ~= "number" and k ~= nil and tostring(k):find("proto")) then walk(k) end
        end
    end
    walk(fn)
    return table.concat(found, "\n")
end
''')
def globals_set(path: Path) -> str:
    """Each global the file sets, with its line; empty when there are none."""
    return find(path.read_text(encoding="utf-8"), path.name, "x = 1")


# What the game puts in a mod's environment: mods.lua CreateEnvironment, plus what
# modutil.InsertPostInitFunctions adds (AddPlayerPostInit, GetModConfigData, ...).
MOD_ENV = set("""pairs ipairs print math table type string tostring require Class TUNING LEVELCATEGORY GROUND
WORLD_TILES LOCKS KEYS LEVELTYPE GLOBAL modname MODROOT env CHARACTERLIST modimport""".split())
SCRIPTS_ENV_FILE = "modutil.lua"


def mod_env(scripts: Path | None) -> set[str]:
    names = set(MOD_ENV)
    if scripts is not None:
        import re
        text = (scripts / "scripts" / SCRIPTS_ENV_FILE).read_text(encoding="utf-8", errors="replace")
        names |= set(re.findall(r"env\.([A-Za-z_]\w*)\s*=", text))
    return names


def globals_read_outside_env(path: Path, scripts: Path | None = None) -> str:
    """Each global the file reads that a mod's environment doesn't have, with its line."""
    found = find(path.read_text(encoding="utf-8"), path.name, "local y = x")
    allowed = mod_env(scripts)
    bad = [line for line in found.split("\n") if line and line.split(" ")[0] not in allowed]
    return "\n".join(sorted(set(bad), key=lambda l: int(l.rsplit("line ", 1)[1].rstrip(")"))))


if __name__ == "__main__":
    scripts = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    result = globals_set(MOD)
    bad = globals_read_outside_env(MOD, scripts)
    if result:
        print("The mod sets these globals:\n" + result)
    if bad:
        print("The mod reads these, which a mod's environment doesn't have (use GLOBAL):\n" + bad)
    if result or bad:
        sys.exit(1)
    print("ok: the mod sets no globals, and reads only what a mod's environment has")
