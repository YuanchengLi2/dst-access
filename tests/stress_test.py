"""Stress test: thousands of random key presses and world changes, on the game's own code.

Each run starts a fresh game (real recipes, PlayerController, action rules, chat, containers),
then does random steps: keys (with and without Shift, typing), and changes to the world (things
appearing and vanishing, chests opening and closing, dying, the day turning, chat, switching
between your own world and someone else's server). After every step it checks:

- nothing raised an error (a Lua error in a key handler or screen crashes the real game);
- the mod reported no error of its own ("-error" lines: a feature silently failing);
- at most one of the mod's menus is open at a time;
- Escape (a few presses) always gets you back to the game.

And at the end of each run, that the mod goes quiet when nothing changes.

Run: python tests/stress_test.py <unzipped game scripts> [runs] [steps]
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import run_tests as t  # noqa: E402

SETUP = r'''
    Entity = Entity or { AddNetwork = function() end }
    require "entityscript"
    require "componentactions"
    cooking = require "cooking"
    containers = require "containers"
    local function anytag(set, ...)
        local list = type(...) == "table" and ... or { ... }
        for _, t in ipairs(list) do if set[t] then return true end end
        return false
    end
    function GameThing(prefab, name, tags, comps, x, z)
        local set = {}
        for _, t in ipairs(tags) do set[t] = true end
        local inst
        inst = setmetatable({ prefab = prefab, actioncomponents = {}, components = {}, replica = {}, valid = true,
            entity = { HasTag = function(_, t) return set[t] == true end,
                       HasAnyTag = function(_, ...) return anytag(set, ...) end,
                       HasAllTags = function(_, ...) local l = type(...) == "table" and ... or { ... }
                           for _, t in ipairs(l) do if not set[t] then return false end end return true end,
                       IsVisible = function() return true end, IsValid = function() return inst.valid end,
                       GetParent = function() return nil end },
            GetDisplayName = function() return name end,
            GetDistanceSqToPoint = function(_, px, py, pz)
                if type(px) == "table" then px, pz = px.x, px.z end
                return (px - (x or 0)) ^ 2 + (pz - (z or 0)) ^ 2
            end,
            Transform = { GetWorldPosition = function() return x or 0, 0, z or 0 end } }, EntityScript)
        inst.IsValid = function() return inst.valid end
        for _, c in ipairs(comps) do inst:RegisterComponentActions(c) end
        return inst
    end
    function FOOD(prefab)
        local it = item(STRINGS.NAMES[string.upper(prefab)] or prefab, 1) it.prefab = prefab return it
    end
    LOG = GameThing("log", "Log", { "BURNABLE_fuel" }, { "fuel", "inventoryitem" })
    PIT = GameThing("firepit", "Fire Pit", { "BURNABLE_fueled", "inspectable" }, { "fueled" }, 2, 2)
    CHEST = FakeContainer("Chest", "treasurechest", 9, { item("Log", 3) })
    POT = FakeContainer("Crock Pot", "cookpot", 4, { FOOD("meat") }, containers.params.cookpot.widget)
    WRAP = FakeContainer("Bundling Wrap", "bundle_container", 4, {}, containers.params.bundle_container.widget)
    BOXES = { CHEST, POT, WRAP }
    ThePlayer.userid = "KU_me"
    local function friend(name, id, x, z)
        local f = { prefab = "wilson", userid = id, ghost = false, valid = true,
                    GetDisplayName = function() return name end, replica = {}, components = {},
                    Transform = { GetWorldPosition = function() return x, 0, z end } }
        f.HasTag = function(_, tag) return tag == "playerghost" and f.ghost end
        f.IsValid = function() return f.valid end
        return f
    end
    FRIENDS = { friend("Ann", "KU_ann", 0, 10), friend("Cy", "KU_cy", -4, 3) }
    AllPlayers = { ThePlayer }
    GetPlayerClientTable = function()
        local t = { { name = "Tester", userid = "KU_me" }, { name = "Bob", userid = "KU_bob" } }
        for _, f in ipairs(AllPlayers) do if f ~= ThePlayer then t[#t + 1] = { name = f:GetDisplayName(), userid = f.userid } end end
        return t
    end
    ThePlayer.components.inventory = {
        ControllerUseItemOnSceneFromInvTile = function(_, item, target, actioncode) SERVER_USE = { item, target, actioncode } end,
    }
    SENT = 0
    TheNet.SendRPCToServer = (function(route)
        return function(net, code, ...) SENT = SENT + 1 return route(net, code, ...) end
    end)(TheNet.SendRPCToServer)
    WORLD_THINGS[#WORLD_THINGS + 1] = PIT
    UseRealPlayerController("host")
'''

KEYS = ["H", "J", "K", "L", "N", "B", "G", "T", "V", "O", "I", "P", "C", "F", "X", "Z", "R",
        "UP", "DOWN", "LEFT", "RIGHT", "ENTER", "ESCAPE", "BACKSPACE", "1", "2", "3"]

# World changes: (weight, Lua). "rnd(a, b)" is a random integer from Lua's math.random.
CHANGES = [
    (3, "PX, PZ = math.random(-30, 30), math.random(-30, 30)"),
    (1, "PX, PZ = 0, 0"),
    (2, "PLAYER_TAGS.playerghost = not PLAYER_TAGS.playerghost or nil"),
    (2, "LIGHT = not LIGHT"),
    (2, "TEMP = math.random(-20, 90)"),
    (2, "ThePlayer.replica.health:set(math.random(0, 150)) ThePlayer.replica.hunger:set(math.random(0, 150))"),
    (1, "ThePlayer.replica.sanity:set(math.random(0, 200))"),
    (2, "TheWorld.state.cycles = TheWorld.state.cycles + 1 "
        "TheWorld.state.remainingdaysinseason = math.random(0, 20)"),
    (2, "TheWorld.state.phase = ({ 'day', 'dusk', 'night' })[math.random(3)]"),
    (3, "local b = BOXES[math.random(#BOXES)] OPEN[b] = (not OPEN[b]) or nil"),
    (2, "local b = BOXES[math.random(#BOXES)] local i = math.random(b.replica.container:GetNumSlots()) "
        "b.slots[i] = (b.slots[i] == nil) and FOOD(({ 'meat', 'berries', 'carrot', 'twigs', 'ice' })[math.random(5)]) or nil"),
    (3, "local i = math.random(15) SLOTS[i] = (SLOTS[i] == nil) and "
        "(math.random(3) == 1 and LOG or item(({ 'Flint', 'Twigs', 'Rocks' })[math.random(3)], math.random(1, 40))) or nil"),
    (2, "EQUIPPED.hands = ({ item('Axe'), item('Torch'), nil })[math.random(3)]"),
    (1, "EQUIPPED.head = (EQUIPPED.head == nil) and item('Garland') or nil"),
    (2, "local n = #WORLD_THINGS if n > 1 then local i = math.random(n) WORLD_THINGS[i].valid = false "
        "WORLD_THINGS[i].IsValid = function() return false end table.remove(WORLD_THINGS, i) end"),
    (2, "Spawn(({ 'Spider', 'Hound', 'Rabbit', 'Deerclops' })[math.random(4)], math.random(-15, 15), math.random(-15, 15), "
        "({ { hostile = true }, { monster = true, hostile = true }, {}, { epic = true, hostile = true } })[math.random(4)])"),
    (1, "if PIT.valid == false then PIT = GameThing('firepit', 'Fire Pit', { 'BURNABLE_fueled' }, { 'fueled' }, 2, 2) "
        "WORLD_THINGS[#WORLD_THINGS + 1] = PIT end"),
    (2, "local f = FRIENDS[math.random(#FRIENDS)] local here = false "
        "for i, p in ipairs(AllPlayers) do if p == f then table.remove(AllPlayers, i) here = true break end end "
        "if not here then AllPlayers[#AllPlayers + 1] = f end"),
    (1, "local f = FRIENDS[math.random(#FRIENDS)] f.ghost = not f.ghost"),
    (2, "ChatHistory:AddToHistory(ChatTypes.Message, 'KU_x', nil, 'Ann', 'msg ' .. math.random(100), { 1, 1, 1, 1 })"),
    (1, "ChatHistory:OnAnnouncement('Bob has joined the game.', { 1, 1, 1, 1 }, 'join_game')"),
    (2, "pcall(require('components/talker').Say, { inst = ThePlayer }, 'line ' .. math.random(100))"),
    (1, "pcall(require('components/talker').Say, { inst = ThePlayer }, { { message = 'a' }, { message = 'b' } })"),
    (1, "UseRealPlayerController(({ 'host', 'prediction', 'no prediction' })[math.random(3)])"),
    # Set up I on purpose (random play rarely chooses the fire pit while carrying a log).
    (2, "PX, PZ = 2, 1 SLOTS[5] = LOG if not PIT.valid then PIT = GameThing('firepit', 'Fire Pit', "
        "{ 'BURNABLE_fueled' }, { 'fueled' }, 2, 2) WORLD_THINGS[#WORLD_THINGS + 1] = PIT end "
        "PressKey(KEY_ESCAPE) TickUI() PressKey(KEY_K) ShiftKey(KEY_V)"),
    (2, "ThePlayer:PushEvent('attacked', {})"),
    (1, "TheFrontEnd.textProcessorWidget = (TheFrontEnd.textProcessorWidget == nil) and {} or nil"),
    (1, "if PLAYER_WATCHERS.phase then PLAYER_WATCHERS.phase(ThePlayer, ({ 'day', 'dusk', 'night' })[math.random(3)]) end"),
    (6, "RunPlayerTasks(math.random(1, 4))"),
    (6, "TickUI()"),
]


def lua_errors(said: list[str]) -> list[str]:
    return [s for s in said if s.startswith("ERROR")]


SEEN: dict[str, int] = {}  # what the runs reached, so a quiet run can't hide that nothing happened


def one_run(scripts: Path, seed: int, steps: int) -> list[str]:
    rnd = random.Random(seed)
    lua = t.real_game_data(scripts)
    lua.execute(SETUP)
    lua.execute(f"math.randomseed({seed})")
    t.spoken(lua)
    problems: list[str] = []
    history: list[str] = []
    weights = [w for w, _ in CHANGES]

    def step(code: str) -> None:
        history.append(code)
        try:
            lua.execute(code)
        except Exception as exc:  # noqa: BLE001
            problems.append(f"Lua error after {history[-6:]}: {str(exc).splitlines()[0]}")
        said = t.spoken(lua)
        for s in said:
            key = s.split(":")[0].split(".")[0][:28]
            SEEN[key] = SEEN.get(key, 0) + 1
        errs = lua_errors(said)
        if errs:
            problems.append(f"mod error after {history[-6:]}: {errs[0][:300]}")
        screen = str(lua.eval("TheFrontEnd:GetActiveScreen().name"))
        SEEN["[screen] " + screen] = SEEN.get("[screen] " + screen, 0) + 1
        depth = lua.eval("#TheFrontEnd.stack")
        if depth > 1:
            problems.append(f"{depth} menus open at once after {history[-6:]}")
            lua.execute("TheFrontEnd.stack = {}")

    for _ in range(steps):
        if len(problems) >= 5:
            break
        r = rnd.random()
        if r < 0.5:
            key = rnd.choice(KEYS)
            shift = rnd.random() < 0.15
            code = (("KEYS_HELD[KEY_SHIFT] = true " if shift else "") + f"PressKey(KEY_{key})"
                    + (" KEYS_HELD[KEY_SHIFT] = nil" if shift else ""))
            step(code)
        elif r < 0.6:
            text = "".join(rnd.choice("abcXYZ 09.,'-é!?\t") for _ in range(rnd.randint(1, 6)))
            step(f"TypeText({text!r})")
        else:
            step(rnd.choices(CHANGES, weights)[0][1])
        # Every so often: Escape must always get you back to the game.
        if rnd.random() < 0.03:
            step("PressKey(KEY_ESCAPE) TickUI() PressKey(KEY_ESCAPE) TickUI() PressKey(KEY_ESCAPE) TickUI()")
            name = lua.eval("TheFrontEnd:GetActiveScreen().name")
            if name != "HUD":
                problems.append(f"stuck in {name} after Escape: {history[-8:]}")
                lua.execute("TheFrontEnd.stack = {}")

    # Quiet when nothing changes: settle, then nothing more should be said.
    step("PressKey(KEY_ESCAPE) TickUI() PressKey(KEY_ESCAPE) TickUI()")
    step("RunPlayerTasks(40) TickUI()")
    t.spoken(lua)
    lua.execute("RunPlayerTasks(40) TickUI()")
    idle = [s for s in t.spoken(lua) if not s.startswith("ERROR")]
    if idle:
        problems.append(f"still talking when nothing changes: {idle[:4]}")
    return problems


def main() -> None:
    scripts = Path(sys.argv[1])
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    steps = int(sys.argv[3]) if len(sys.argv) > 3 else 400
    total = 0
    first = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[4].isdigit() else 1
    for seed in range(first, first + runs):
        problems = one_run(scripts, seed, steps)
        total += len(problems)
        for p in problems:
            print(f"seed {seed}: {p}")
    if "-v" in sys.argv:
        for k, v in sorted(SEEN.items(), key=lambda kv: -kv[1]):
            print(f"{v:6}  {k}")
    print(f"\n{runs} runs of {steps} steps: {total} problems")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
