"""Tests DST Access without the game.

Runs the mod's modmain.lua in LuaJIT (the same Lua 5.1 the game uses), on top of the game's own
widget scripts and a fake engine (fakegame.lua). Each test sets up a screen or a player, ticks the
mod, and checks what it would have said.

Setup once:
    python -m venv .venv && .venv\\Scripts\\pip install lupa
    unzip the game's data\\databundles\\scripts.zip somewhere
Run:
    .venv\\Scripts\\python tests\\run_tests.py <folder that has the unzipped "scripts" folder>
"""

from __future__ import annotations

import sys
from pathlib import Path

import lupa.luajit21 as lupa

HERE = Path(__file__).resolve().parent
MOD = HERE.parent / "mod" / "dst-access" / "modmain.lua"


def new_game(scripts: Path):
    lua = lupa.LuaRuntime(unpack_returned_tuples=True)
    root = (scripts / "scripts").as_posix()
    lua.execute(f'package.path = "{root}/?.lua;" .. package.path')
    lua.execute('require "class"')
    lua.execute((HERE / "fakegame.lua").read_text(encoding="utf-8"))
    lua.execute('require "util"')
    lua.execute('require "vector3"')
    # No texture files here: an image just keeps its path.
    lua.execute('resolvefilepath = function(p) return p end softresolvefilepath = resolvefilepath')
    lua.execute('pcall(require, "strings") STRINGS = STRINGS or {}')
    lua.execute('''
        Widget = require "widgets/widget"
        Text = require "widgets/text"
        Button = require "widgets/button"
        Screen = require "widgets/screen"
        -- The game's own input class, wired to the front end the way frontend.lua does it.
        require "input"
        TheInput = Input()
        TheInput:AddKeyHandler(function(key, down) TheFrontEnd:OnRawKey(key, down) end)
    ''')
    return lua


REAL_DATA = '''
    -- Engine pieces the game's data files expect.
    IsPS4, IsXB1, IsRail, IsLinux, IsSteamDeck = IsConsole, IsConsole, IsConsole, IsConsole, IsConsole
    IsSteam = function() return true end
    PLATFORM, APP_REGION, BRANCH = "WIN32_STEAM", "", "release"
    hash = function(s) local h = 0 for i = 1, #s do h = (h * 31 + s:byte(i)) % 4294967296 end return h end
    DeclareLimitedCraftingRecipe = function() end
    IsRecipeValidInGameMode = function() return true end
    IsSpecialEventActive = function() return false end
    TheInventory = STUB
    require "constants"
    require "tuning"
    Tune()
    require "techtree"
    require "recipe"
    require "recipes"
    require "recipes_filter"
    REAL_RECIPES = true
    -- The game's chat history, which the mod listens to.
    Profile.GetProfanityFilterChatEnabled = function() return false end
    ApplyLocalWordFilter = function(text) return text end
    require "chathistory"
    -- The game's own actions and BufferedAction, for the Space hint and walking.
    global = function(name) rawset(_G, name, rawget(_G, name)) end
    require "stringutil"
    require "bufferedaction"
    require "actions"
    -- The game's client-to-server requests: what the mod sends goes through the server's own
    -- checks and handler, as on a server someone else hosts.
    require "networkclientrpc"
    -- (the engine part: run the handler with the request's values)
    -- (data keeps its length, so empty values in the middle survive, as the engine's do)
    TheNet.CallRPC = function(_, fn, sender, data) fn(sender, unpack(data, 1, data.n)) return true end
    -- The game's own PlayerController class (DoAction is what a click on the ground calls).
    PlayerController = require "components/playercontroller"
    -- The game's own placement rules (components/map.lua) on a fake engine map: land where x >= -1,
    -- ocean to the left of that.
    Map = { SetTile = function() end, GetTile = function() return 1 end }
    GetWorldTileMap = function() return {} end
    -- The game's own tile list (tiledefs.lua), which fills WORLD_TILES and INVERTED_WORLD_TILES.
    Asset = function(...) return { ... } end
    resolvefilepath_soft = resolvefilepath
    require "tiledefs"
    TileGroupManager = { IsLandTile = function(_, t) return t == WORLD_TILES.GRASS end,
                         IsOceanTile = function(_, t) return t == WORLD_TILES.OCEAN_COASTAL end }
    require "components/map"
    function Map:GetTileAtPoint(x, y, z)
        if TILE_OVERRIDE then return TILE_OVERRIDE end
        return x >= -1 and WORLD_TILES.GRASS or WORLD_TILES.OCEAN_COASTAL
    end
    TheSim.FindEntities_Registered = function() return {} end
    REAL_MAP = true
    TheNet.SendRPCToServer = function(_, code, ...)
        HandleRPC(ThePlayer, 0, code, { n = select("#", ...), ... })
        HandleRPCQueue()
    end
'''


def load_mod(lua, config: dict | None = None) -> None:
    lua.globals().MOD_CONFIG = lua.table_from(config or {})
    lua.globals().MOD_PATH = MOD.as_posix()
    lua.execute('''
        PLAYER_POST_INITS = {}
        -- Exactly what the game gives a mod (mods.lua CreateEnvironment), not all its globals:
        -- anything else has to come through GLOBAL.
        local env = {
            GLOBAL = _G,
            GetModConfigData = function(name) return MOD_CONFIG[name] end,
            AddPlayerPostInit = function(fn) PLAYER_POST_INITS[#PLAYER_POST_INITS + 1] = fn end,
            pairs = pairs, ipairs = ipairs, print = print, math = math, table = table, type = type,
            string = string, tostring = tostring, require = require, Class = Class, TUNING = TUNING,
            modname = "dst-access", MODROOT = "../mods/dst-access/",
        }
        env.env = env
        setmetatable(env, {
            -- The game's environment has no fallback: such a name is nil there. Fail loudly here.
            __index = function(_, name) error("mod read a name a mod's environment doesn't have: " .. tostring(name), 2) end,
            -- The mod keeps everything local. Setting a name it never declared is a bug (it lands
            -- in a separate global, so other code never sees it): fail loudly.
            __newindex = function(_, name) error("mod set an undeclared global: " .. tostring(name), 2) end,
        })
        local chunk = assert(loadfile(MOD_PATH))
        setfenv(chunk, env)
        chunk()
    ''')


def spoken(lua) -> list[str]:
    """Everything said since the last call, as the speaker would say it ("!" = interrupts)."""
    lines = [str(v) for v in lua.globals().SPOKEN.values()]
    lua.execute("SPOKEN = {}")
    out = []
    for line in lines:
        if "[DSTDEBUG]" in line:
            continue
        rest = line.split("[DSTACCESS]", 1)[1]
        out.append(rest[1:].strip() if rest[:1] in "! " else "ERROR " + rest)
    return out


FAKE_PLAYER = '''
    local function meter(cur, max)
        return { GetCurrent = function() return cur end, Max = function() return max end,
                 GetPercent = function() return cur / max end, set = function(self, c) cur = c end }
    end
    function item(name, count)
        return { prefab = name, GetDisplayName = function() return name end,
                 IsValid = function() return true end, CollectActions = function() end,
                 replica = { stackable = count and { StackSize = function() return count end } or nil } }
    end
    SLOTS = { [1] = item("Cut Grass", 6), [3] = item("Twigs", 2) }
    local slots = SLOTS
    EQUIPPED = { hands = item("Axe") }
    PLAYER_TAGS = {}
    OPEN = {}  -- containers you have open
    function FakeContainer(name, prefab, numslots, contents, widget)
        local box = { prefab = prefab, GetDisplayName = function() return name end, components = {},
                      HasTag = function() return false end, IsValid = function() return true end,
                      Transform = { GetWorldPosition = function() return 1, 0, 1 end }, slots = contents or {} }
        box.replica = { container = {
            inst = box,
            GetNumSlots = function() return numslots end,
            GetItemInSlot = function(_, i) return box.slots[i] end,
            GetWidget = function() return widget or {} end,
            IsFull = function() for i = 1, numslots do if box.slots[i] == nil then return false end end return true end,
            IsBusy = function() return false end,
            IsEmpty = function() for i = 1, numslots do if box.slots[i] ~= nil then return false end end return true end,
            IsReadOnlyContainer = function() return false end,
            MoveItemFromAllOfSlot = function(_, slot, dest)
                MOVED = { from = box, slot = slot, to = dest }
                local it = box.slots[slot] box.slots[slot] = nil
                for i = 1, 15 do if SLOTS[i] == nil then SLOTS[i] = it return end end
            end,
        } }
        return box
    end
    PLAYER_WATCHERS, PLAYER_TASKS, PLAYER_EVENTS = {}, {}, {}
    PX, PZ = 0, 0
    INV = { cutgrass = 6, twigs = 2 }
    KNOWN = { axe = true, torch = true, campfire = true }
    BUFFERED, MADE, PLACED, ACTION, WALKED_TO, NO_ROOM = {}, {}, nil, nil, nil, false
    local function has(type, amount) local n = INV[type] or 0 return n >= amount, n end
    local builder = {
        KnowsRecipe = function(_, r) return KNOWN[r.name] == true end,
        HasIngredients = function(_, r)
            for _, ing in ipairs(r.ingredients) do if not has(ing.type, ing.amount) then return false end end
            return true
        end,
        IsBuildBuffered = function(_, name) return BUFFERED[name] == true end,
        IsFreeBuildMode = function() return false end,
        IngredientMod = function() return 1 end,
        CanLearn = function() return true end,
        GetTechTrees = function() return {} end,
        MakeRecipeFromMenu = function(_, r) MADE[#MADE + 1] = r.name end,
        BufferBuild = function(_, name) BUFFERED[name] = true end,
        CanBuildAtPoint = function(_, pt, r, rot)
            -- (what the game's builder replica does)
            if REAL_MAP then return TheWorld.Map:CanDeployRecipeAtPoint(pt, r, rot, ThePlayer) end
            return not NO_ROOM
        end,
        MakeRecipeAtPoint = function(_, r, pt) PLACED = { name = r.name, x = pt.x, z = pt.z } BUFFERED[r.name] = nil end,
    }
    ShouldHintRecipe = function(level) return (level.SCIENCE or 0) == 1 end
    CanPrototypeRecipe = function() return false end
    if REAL_RECIPES then
        KNOWN = setmetatable({}, { __index = function() return true end })
    else
    AllRecipes = {
        axe = { name = "axe", level = {}, ingredients = { { type = "twigs", amount = 1 }, { type = "flint", amount = 1 } } },
        pickaxe = { name = "pickaxe", level = { SCIENCE = 1 }, ingredients = { { type = "flint", amount = 2 }, { type = "twigs", amount = 2 } } },
        torch = { name = "torch", level = {}, ingredients = { { type = "cutgrass", amount = 2 }, { type = "twigs", amount = 2 } } },
        campfire = { name = "campfire", level = {}, placer = "campfire_placer", ingredients = { { type = "cutgrass", amount = 3 }, { type = "log", amount = 2 } } },
    }
    CRAFTING_FILTER_DEFS = { { name = "FAVORITES" }, { name = "TOOLS" }, { name = "LIGHT" } }
    CRAFTING_FILTERS = { FAVORITES = {}, TOOLS = { recipes = { "axe", "pickaxe" } }, LIGHT = { recipes = { "torch", "campfire" } } }
    end
    ThePlayer = {
        prefab = "wilson",
        GetDisplayName = function() return "Tester" end,
        IsInLight = function() return LIGHT end,
        GetTemperature = function() return TEMP end,
        HasTag = function(_, tag) return PLAYER_TAGS[tag] == true end,
        IsValid = function() return true end,
        Transform = { GetWorldPosition = function() return PX, 0, PZ end },
        components = {
            playercontroller = {
                ismastersim = true,
                DoAction = function(_, act) LAST_ACTION = act WALKED_TO = act.GetActionPoint and act:GetActionPoint() or act.pos end,
                OnRemoteLeftClick = function(_, code, pos, target) SERVER_CLICK = { code = code, pos = pos, target = target } SERVER_HELD = true end,
                OnRemoteStopControl = function(_, control) if control == CONTROL_PRIMARY then SERVER_HELD = false end end,
                GetActionButtonAction = function() return ACTION end,
            },
        },
        replica = {
            builder = builder,
            health = meter(150, 150), hunger = meter(148, 150), sanity = meter(200, 200),
            inventory = {
                GetActiveItem = function() return nil end,
                GetEquippedItem = function(_, slot) return EQUIPPED[slot] end,
                GetNumSlots = function() return 15 end,
                GetItemInSlot = function(_, i) return slots[i] end,
                GetOpenContainers = function() return OPEN end,
                IsOpenedBy = function() return true end,
                GetOverflowContainer = function() return nil end,
                MoveItemFromAllOfSlot = function(_, slot, dest)
                    MOVED = { from = "inventory", slot = slot, to = dest }
                    local it = SLOTS[slot] SLOTS[slot] = nil
                    for i = 1, dest.replica.container.GetNumSlots() do
                        if dest.slots[i] == nil then dest.slots[i] = it return end
                    end
                end,
                Has = function(_, type, amount) return has(type, amount) end,
            },
        },
        WatchWorldState = function(_, name, fn) PLAYER_WATCHERS[name] = fn end,
        ListenForEvent = function(self, event, fn)
            PLAYER_EVENTS[event] = PLAYER_EVENTS[event] or {}
            table.insert(PLAYER_EVENTS[event], fn)
        end,
        PushEvent = function(self, event, data)
            for _, fn in ipairs(PLAYER_EVENTS[event] or {}) do fn(self, data) end
        end,
        DoPeriodicTask = function(_, period, fn) PLAYER_TASKS[#PLAYER_TASKS + 1] = fn end,
        DoTaskInTime = function(_, t, fn) fn() end,
    }
    TheWorld = { state = { phase = "day", cycles = 0, season = "autumn", remainingdaysinseason = 20 },
                 meta = { session_identifier = "TESTWORLD" },
                 Map = REAL_MAP and setmetatable({}, { __index = Map })
                     or { GetPlatformAtPoint = function() return nil end, GetTileAtPoint = function() return TILE end } }
    TILE = 1
    if not REAL_RECIPES then INVERTED_WORLD_TILES = { [1] = "GRASS", [2] = "FOREST", [3] = "ROAD" } end
    -- The game's storage that lasts between sessions.
    TheNet.GetSessionIdentifier = function() return "TESTWORLD" end
    PERSIST = {}
    TheSim.SetPersistentString = function(_, name, data) PERSIST[name] = data end
    TheSim.GetPersistentString = function(_, name, cb) cb(PERSIST[name] ~= nil, PERSIST[name]) end
    LIGHT, TEMP = true, 30
    -- Something with combat: tags is a set, target what it's attacking.
    function Spawn(name, x, z, tags)
        local t = { prefab = name, GetDisplayName = function() return name end, components = {},
                    tags = tags or {}, replica = {}, valid = true, pos = { x, z } }
        t.HasTag = function(self, tag) return self.tags[tag] == true end
        t.IsValid = function(self) return self.valid end
        t.Transform = { GetWorldPosition = function() return t.pos[1], 0, t.pos[2] end }
        t.replica.combat = { GetTarget = function() return t.target end }
        WORLD_THINGS[#WORLD_THINGS + 1] = t
        return t
    end
    function Despawn(t)
        for i, v in ipairs(WORLD_THINGS) do if v == t then table.remove(WORLD_THINGS, i) return end end
    end
    -- Like starting the game again in the same world (without doubling the player's tasks).
    function Reenter()
        ThePlayer.dstaccess_ready = nil  -- (a new game is a new character entity)
        PLAYER_EVENTS = {}
        local n = #PLAYER_TASKS
        for _, fn in ipairs(PLAYER_POST_INITS) do fn(ThePlayer) end
        for i = #PLAYER_TASKS, n + 1, -1 do table.remove(PLAYER_TASKS, i) end
    end
    if REAL_MAP then TheWorld.Map.GetPlatformAtPoint = function() return nil end end

    -- The world: screen position = world x across, world z up the screen.
    local function thing(name, x, z)
        return { prefab = name, GetDisplayName = function() return name end, components = {},
                 HasTag = function() return false end, replica = {}, CollectActions = function() end,
                 entity = { IsVisible = function() return true end, GetParent = function() return nil end },
                 GetDistanceSqToPoint = function(_, px, py, pz)
                     if type(px) == "table" then px, pz = px.x, px.z end
                     return (px - x) ^ 2 + (pz - z) ^ 2
                 end,
                 Transform = { GetWorldPosition = function() return x, 0, z end },
                 IsValid = function() return true end }
    end
    WORLD_THINGS = {
        thing("Evergreen", 8, 8), thing("Grass", -3, 0), thing("Grass", -6, 1), thing("Boulder", 0, -12),
        thing("Rabbit", 2, -2),
    }
    TheSim.GetScreenPos = function(_, x, y, z) return x, z end
    TheSim.FindEntities = function(_, x, y, z, r)
        local out = {}
        for _, t in ipairs(WORLD_THINGS) do
            local tx, _, tz = t.Transform.GetWorldPosition()
            if (tx - x) ^ 2 + (tz - z) ^ 2 <= r * r then out[#out + 1] = t end
        end
        return out
    end
    function RunPlayerTasks(times)
        for _ = 1, times or 1 do
            for _, t in ipairs(PLAYER_TASKS) do t() end
        end
    end
    -- With the real data: the game's own PlayerController on a fake engine underneath.
    function UseRealPlayerController(mode)
        LOCO = { calls = {} }
        function LOCO:PushAction(act) self.calls[#self.calls + 1] = { "PushAction", act } end
        function LOCO:PreviewAction(act) self.calls[#self.calls + 1] = { "PreviewAction", act } end
        local function no() return false end
        ThePlayer.sg = { HasStateTag = no, statemem = {} }
        ThePlayer.GetBufferedAction = function() return nil end
        ThePlayer.entity = { CanPredictMovement = function() return true end }
        local pc = setmetatable({
            inst = ThePlayer,
            ismastersim = mode == "host",
            locomotor = mode ~= "no prediction" and LOCO or nil,
            classified = { pausepredictionframes = { value = function() return 0 end },
                           iscontrollerenabled = { value = function() return true end } },
            remote_controls = {},
            GetActionButtonAction = function() return ACTION end,
            OnRemoteLeftClick = function(_, code, pos, target, isreleased, controlmods)
                SERVER_CLICK = { code = code, pos = pos, target = target, controlmods = controlmods }
                SERVER_HELD = true
            end,
            OnRemoteStopControl = function(_, control) if control == CONTROL_PRIMARY then SERVER_HELD = false end end,
        }, { __index = PlayerController })
        ThePlayer.components.playercontroller = pc
        -- The game's own action picker, which the controller asks what an item does to a thing.
        ThePlayer.components.playeractionpicker = ThePlayer.components.playeractionpicker
            or require("components/playeractionpicker")(ThePlayer)
    end
    function EnterWorld()
        local hud = Screen("HUD")
        -- The real HUD opens the pause menu when Escape (CONTROL_PAUSE) goes down.
        hud.OnControl = function(self, control, down)
            if down and control == CONTROL_PAUSE then PAUSE_OPENED = true end
            return true
        end
        ShowScreen(hud)
        for _, fn in ipairs(PLAYER_POST_INITS) do fn(ThePlayer) end
    end
'''


TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


@test
def loads(lua):
    said = spoken(lua)
    assert said == ["DST Access loaded."], ("the mod says it loaded", said)


@test
def popup_reads_its_text(lua):
    spoken(lua)
    lua.execute('''
        local s = Screen("ThankYouPopup")
        local b = s:AddChild(Button())
        b:SetText("Open Now!")
        b:SetPosition(0, -200)
        s:AddChild(Text(TITLEFONT, 30, "Please enjoy this daily gift.")):SetPosition(0, 150)
        s:AddChild(Text(TITLEFONT, 40, "Welcome back!")):SetPosition(0, 200)
        s.default_focus = b
        ShowScreen(s)
        TickUI()
    ''')
    said = spoken(lua)
    assert said[0] == "Welcome back! Please enjoy this daily gift.", said
    assert said[-1] == "Open Now!", said


@test
def arrow_keys_move_and_read_focus(lua):
    spoken(lua)
    lua.execute('''
        local s = Screen("PauseScreen")
        local a = s:AddChild(Button()) a:SetText("Resume")
        local b = s:AddChild(Button()) b:SetText("Disconnect")
        a:SetFocusChangeDir(MOVE_DOWN, b)
        b:SetFocusChangeDir(MOVE_UP, a)
        s.default_focus = a
        ShowScreen(s)
        TickUI()
    ''')
    spoken(lua)
    lua.execute("PressKey(KEY_DOWN) TickUI()")
    said = spoken(lua)
    assert said == ["Disconnect"], ("down arrow moves to Disconnect and reads it", said)
    lua.execute("PressKey(KEY_UP) TickUI()")
    said = spoken(lua)
    assert said == ["Resume"], ('', said)


@test
def menu_keys_never_count_twice(lua):
    """Whether or not the game also moves focus / presses buttons on these keys, one press = one step."""
    spoken(lua)
    lua.execute('''
        CLICKS = 0
        local s = Screen("OptionsScreen")
        MENU_A = s:AddChild(Button()) MENU_A:SetText("One")
        local b = s:AddChild(Button()) b:SetText("Two")
        local c = s:AddChild(Button()) c:SetText("Three")
        MENU_A:SetFocusChangeDir(MOVE_DOWN, b) b:SetFocusChangeDir(MOVE_DOWN, c)
        b:SetOnClick(function() CLICKS = CLICKS + 1 end)
        s.default_focus = MENU_A
        ShowScreen(s)
        TickUI()
    ''')
    for game_does_it in ("false", "true"):
        lua.execute(f"GAME_MENU_KEYS = {game_does_it} CLICKS = 0 MENU_A:SetFocus() TickUI()")
        spoken(lua)
        lua.execute("PressKey(KEY_DOWN) TickUI() TickUI()")
        said = spoken(lua)
        assert said == ["Two"], f"game handles arrows too = {game_does_it}: {said}"
        lua.execute("PressKey(KEY_ENTER) TickUI() TickUI()")
        assert lua.eval("CLICKS") == 1, f"game handles Enter too = {game_does_it}: {lua.eval('CLICKS')} clicks"
    lua.execute("GAME_MENU_KEYS = false")


@test
def works_while_paused(lua):
    spoken(lua)
    lua.execute('''
        GAME_PAUSED = true
        local s = Screen("PauseScreen")
        local a = s:AddChild(Button()) a:SetText("Close")
        s.default_focus = a
        ShowScreen(s)
        TickUI()
        GAME_PAUSED = false
    ''')
    assert "Close" in spoken(lua), "menus still read while the game is paused"


@test
def picture_button_uses_hover_text(lua):
    spoken(lua)
    lua.execute('''
        local s = Screen("LobbyScreen")
        for i = 1, 8 do s:AddChild(Text(TITLEFONT, 20, "filler " .. i)) end
        local portrait = s:AddChild(Button())
        portrait:SetHoverText("Wilson", {})
        s.default_focus = portrait
        ShowScreen(s)
        TickUI()
    ''')
    said = spoken(lua)
    assert said[-1] == "Wilson", said


@test
def lobby_portrait_names_the_survivor(lua):
    spoken(lua)
    lua.execute('''
        local s = Screen("LobbyScreen")
        for i = 1, 8 do s:AddChild(Text(TITLEFONT, 20, "filler " .. i)) end
        local cell = s:AddChild(Widget("CharacterSelect-cell-1"))
        cell.face = cell:AddChild(Button())
        cell.face.herocharacter = "wilson"
        local head = cell.face:AddChild(Widget("UIAnim"))
        s.default_focus = cell.face
        ShowScreen(s)
        TickUI()
    ''')
    said = spoken(lua)
    assert said[-1] == "Wilson, The Gentleman Scientist", said


@test
def keys_in_game(lua):
    lua.execute(FAKE_PLAYER)
    lua.execute("EnterWorld()")
    said = spoken(lua)[0]
    assert said == "In game as Tester. K for what's around, Shift H for all the keys.", said
    lua.execute("ShiftKey(KEY_H)")
    said = spoken(lua)
    assert said == ["Keys. H status, J inventory, L time, T danger. K what's around, N and B to choose, G to go there "
                    "and again to use it, V to examine it, Shift V to use something on it. Space does what's nearest, "
                    "F to attack. R to craft, O chests. X to save a place, Z places, Shift X to name one, "
                    "Shift K players."], said
    lua.execute("PressKey(KEY_H)")
    said = spoken(lua)
    assert said == ["Health 150 of 150. Hunger 148 of 150. Sanity 200 of 200. Temperature 30"], ('', said)
    lua.execute("PressKey(KEY_J)")
    said = spoken(lua)
    assert said == ["Holding Axe. Slot 1: 6 Cut Grass. Slot 3: 2 Twigs"], ('', said)
    lua.execute("PressKey(KEY_L)")
    said = spoken(lua)
    assert said == ["Day 1, day. Autumn, 20 days left. Grassland"], ('', said)
    lua.execute("PressKey(KEY_K)")
    scan = spoken(lua)[0]
    assert scan.startswith("Rabbit, down right, close"), scan
    assert "Grass, 2 of them, left" in scan, scan
    assert "Evergreen, up right" in scan, scan
    assert "Boulder, down, 2 seconds" in scan, scan


@test
def warnings(lua):
    spoken(lua)
    lua.execute('PLAYER_WATCHERS.phase(ThePlayer, "dusk")')
    said = spoken(lua)
    assert said == ["Dusk. It will be dark soon. Make a light."], ('', said)
    lua.execute('ThePlayer.replica.hunger:set(30) for _, t in ipairs(PLAYER_TASKS) do t() end')
    said = spoken(lua)
    assert said == ["Getting hungry."], ('', said)
    lua.execute('for _, t in ipairs(PLAYER_TASKS) do t() end')
    said = spoken(lua)
    assert said == [], ("a warning isn't repeated", said)


@test
def space_hint_says_what_space_does(lua):
    spoken(lua)
    lua.execute('''ACTION = { GetActionString = function() return "Pick" end, target = WORLD_THINGS[2] }
                   RunPlayerTasks()''')
    assert spoken(lua) == [], "not until it has been there half a second"
    lua.execute("RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Space: Pick Grass"], ('', said)
    lua.execute("RunPlayerTasks(2)")
    said = spoken(lua)
    assert said == [], ("the same hint isn't repeated", said)
    lua.execute("ACTION = nil RunPlayerTasks(1) ACTION = { GetActionString = function() return 'Pick' end, target = WORLD_THINGS[3] } RunPlayerTasks(1)")
    said = spoken(lua)
    assert said == [], ("a moment without a target (walking past grass) doesn't repeat it", said)
    lua.execute("ACTION = nil RunPlayerTasks(3) ACTION = { GetActionString = function() return 'Chop' end, target = WORLD_THINGS[1] } RunPlayerTasks(2)")
    said = spoken(lua)
    assert said == ["Space: Chop Evergreen"], ('', said)
    # Walking past several things, a quarter second each: no backlog of lines.
    # (four different things: 2 and 3 are both grass)
    lua.execute("for _, i in ipairs({ 1, 2, 4, 5 }) do "
                "ACTION = { GetActionString = function() return 'Pick' end, target = WORLD_THINGS[i] } RunPlayerTasks(1) end")
    said = spoken(lua)
    assert said == [], said
    lua.execute("ACTION = nil RunPlayerTasks(3)")


@test
def choose_and_walk_to_a_scanned_thing(lua):
    spoken(lua)
    lua.execute("PressKey(KEY_K) PressKey(KEY_B)")
    said = spoken(lua)
    assert said[1] == "1 of 4: Rabbit, down right, close", said
    lua.execute("PressKey(KEY_N) PressKey(KEY_N)")
    said = spoken(lua)
    assert said == ["2 of 4: Grass, 2 of them, left, close", "3 of 4: Evergreen, up right, 2 seconds"], said
    lua.execute("PressKey(KEY_G)")
    said = spoken(lua)
    assert said == ["Walking to Evergreen, 2 seconds"], ('', said)
    x, z = lua.eval("WALKED_TO.x"), lua.eval("WALKED_TO.z")
    assert 7.3 < x < 7.6 and 7.3 < z < 7.6, f"stops just short of the tree: {x}, {z}"
    lua.execute("RunPlayerTasks(2)")
    said = spoken(lua)
    assert said == [], ("quiet while walking", said)
    lua.execute("PX, PZ = 7.4, 7.4 RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["At Evergreen."], ('', said)
    lua.execute("PX, PZ = 0, 0")


@test
def walking_that_gets_stuck_says_where_it_is(lua):
    spoken(lua)
    lua.execute("PressKey(KEY_K) PressKey(KEY_N) PressKey(KEY_N) PressKey(KEY_N)")
    assert spoken(lua)[-1] == "4 of 4: Boulder, down, 2 seconds"
    lua.execute("PressKey(KEY_N)")
    said = spoken(lua)
    assert said == ["4 of 4: Boulder, down, 2 seconds"], ("stops at the end of the list", said)
    lua.execute("PressKey(KEY_G) RunPlayerTasks(9)")  # (four checks a second: 2.25 seconds)
    said = spoken(lua)
    assert said == ["Walking to Boulder, 2 seconds"], ("not yet", said)
    lua.execute("RunPlayerTasks(2)")
    said = spoken(lua)
    assert said == ["Stopped. Boulder, down, 2 seconds"], ("blocked: said within 3 seconds, not at the deadline", said)
    # Still moving (going round something) isn't stopped, however slow.
    lua.execute("PressKey(KEY_G) for i = 1, 30 do PZ = PZ - 0.31 RunPlayerTasks(1) end")
    said = spoken(lua)
    assert not any(s.startswith("Stopped") for s in said), said
    lua.execute("PX, PZ = 0, 0 RunPlayerTasks(40)")
    spoken(lua)
    lua.execute("WORLD_THINGS[4].IsValid = function() return false end PressKey(KEY_G)")
    said = spoken(lua)
    assert said == ["Boulder is gone. Press K to scan again."], ('', said)
    lua.execute("WORLD_THINGS[4].IsValid = function() return true end")


@test
def crafting_menu(lua):
    spoken(lua)
    lua.execute("PressKey(KEY_R)")
    said = spoken(lua)
    assert said == ["Crafting. Can make now, 1. Torch. Uses 2 Cut Grass, 2 Twigs. "
                    "Portable light source."], said
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "DSTAccessCrafting", "stays open after C is let go"
    lua.execute("PressKey(KEY_RIGHT)")
    said = spoken(lua)
    assert said == ["Tools, 0 of 2 ready. Axe. Missing 1 Flint. Uses 1 Twigs, 1 Flint. Chop down trees!"], ('', said)
    # Missing everything: the list is said once.
    lua.execute("SAVED_TWIGS, INV.twigs = INV.twigs, 0 PressKey(KEY_UP)")
    said = spoken(lua)
    assert said == ["Axe. Missing 1 Twigs, 1 Flint. Chop down trees!"], said
    lua.execute("INV.twigs = SAVED_TWIGS PressKey(KEY_DOWN)")
    said = spoken(lua)
    assert said == ["Pickaxe. Needs a Science Machine nearby. Uses 2 Flint, 2 Twigs. Break down rocks."], ('', said)
    lua.execute("PressKey(KEY_DOWN)")
    said = spoken(lua)
    assert said == ["Pickaxe. Needs a Science Machine nearby. Uses 2 Flint, 2 Twigs. Break down rocks."], ("stops at the end", said)
    lua.execute("PressKey(KEY_ENTER)")
    said = spoken(lua)
    assert said == ["Can't make Pickaxe here. It needs a Science Machine nearby."], ('', said)
    lua.execute("PressKey(KEY_UP) PressKey(KEY_ENTER)")
    said = spoken(lua)
    assert said[-1] == "Can't make Axe yet. Missing 1 Flint", said
    lua.execute("PressKey(KEY_RIGHT)")
    assert spoken(lua)[0].startswith("Light Sources, 1 of 2 ready. Torch. Can make")
    lua.execute("PressKey(KEY_ENTER)")
    said = spoken(lua)
    assert said == ["Making Torch."], ('', said)
    assert lua.eval("MADE[1]") == "torch"
    lua.execute("INV.log = 2 PressKey(KEY_DOWN)")
    said = spoken(lua)
    assert said == ["Campfire. Can make. Uses 3 Cut Grass, 2 Log. Provides light while burning."], ('', said)
    lua.execute("PressKey(KEY_ENTER) TickUI()")
    said = spoken(lua)
    assert said == ["Building Campfire, right."], ('', said)
    assert lua.eval("PLACED.name") == "campfire"
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD", "the menu closes to place it"


@test
def crafting_menu_closes(lua):
    spoken(lua)
    lua.execute("PAUSE_OPENED = false PressKey(KEY_R) PressKey(KEY_ESCAPE)")
    assert spoken(lua)[-1] == "Closed crafting."
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "DSTAccessCrafting", "closes a frame later"
    lua.execute("TickUI()")
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD"
    assert not lua.eval("PAUSE_OPENED"), "Escape closed crafting without also opening the pause menu"
    lua.execute("PressKey(KEY_ESCAPE)")
    assert lua.eval("PAUSE_OPENED"), "(check of the test itself: Escape in the game does open pause)"
    lua.execute("PressKey(KEY_R) PressKey(KEY_R) TickUI()")
    assert spoken(lua)[-1] == "Closed crafting.", "C again closes it"
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD"


@test
def no_room_to_build(lua):
    spoken(lua)
    lua.execute("NO_ROOM = true PressKey(KEY_R) PressKey(KEY_RIGHT) PressKey(KEY_RIGHT) PressKey(KEY_DOWN)")
    spoken(lua)
    lua.execute("PressKey(KEY_ENTER) TickUI()")
    said = spoken(lua)
    assert said == ["No room for Campfire here. It's paid for: move somewhere open, press R, and choose it again."], said
    lua.execute("NO_ROOM = false PressKey(KEY_R) PressKey(KEY_DOWN)")
    said = spoken(lua)
    assert said[-1] == "Campfire. Paid for, ready to place. Provides light while burning.", said
    lua.execute("PressKey(KEY_ENTER) TickUI()")
    said = spoken(lua)
    assert said == ["Building Campfire, right."], ("placing what's paid for needs no materials", said)
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD"


@test
def enemies_and_bosses(lua):
    spoken(lua)
    lua.execute("SPIDER = Spawn('Spider', 6, 0, { hostile = true, _combat = true }) RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Spider, right, 1 second"], ('', said)
    lua.execute("RunPlayerTasks(3)")
    said = spoken(lua)
    assert said == [], ("said once, not every tick", said)
    lua.execute("SPIDER.target = ThePlayer RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Spider, right, 1 second, coming for you. F to attack, hold it to keep fighting."], ('', said)
    lua.execute("RunPlayerTasks(2)")
    said = spoken(lua)
    assert said == [], ('', said)
    lua.execute("SPIDER.pos = { 30, 0 } RunPlayerTasks() SPIDER.pos = { 6, 0 } RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Spider, right, 1 second, coming for you"], ("said again when it comes back", said)
    lua.execute("BOSS = Spawn('Deerclops', 0, 25, { epic = true, _combat = true }) RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Danger! Deerclops, up, 4 seconds"], ('', said)
    lua.execute("PIG = Spawn('Pig Man', -5, 0, { _combat = true }) RunPlayerTasks()")
    said = spoken(lua)
    assert said == [], ("a pig minding its own business isn't danger", said)
    lua.execute("PressKey(KEY_T)")
    said = spoken(lua)
    assert said == ["Spider, right, 1 second, coming for you. Deerclops, up, 4 seconds. F to attack."], ('', said)
    lua.execute("Despawn(SPIDER) Despawn(BOSS) Despawn(PIG) RunPlayerTasks() PressKey(KEY_T)")
    said = spoken(lua)
    assert said == ["No danger nearby."], ('', said)


@test
def getting_hit(lua):
    spoken(lua)
    lua.execute("RunPlayerTasks() ThePlayer.replica.health:set(132) ThePlayer:PushEvent('attacked', {}) RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Hit! Health 132."], ('', said)
    lua.execute("RunPlayerTasks()")
    assert spoken(lua) == [], "once per hit"
    # Starving (or freezing) takes health every second: that isn't a hit, and has its own warning.
    lua.execute("for i = 1, 8 do ThePlayer.replica.health:set(132 - i * 1.25) RunPlayerTasks() end")
    said = spoken(lua)
    assert not any(s.startswith("Hit") for s in said), said
    lua.execute("ThePlayer.replica.health:set(150) RunPlayerTasks()")
    said = spoken(lua)
    assert said == [], ("healing isn't a hit", said)
    # In one of the mod's menus too: danger doesn't wait until you close it.
    lua.execute("PressKey(KEY_R) RunPlayerTasks()")
    spoken(lua)
    lua.execute("ThePlayer.replica.health:set(120) ThePlayer:PushEvent('attacked', {}) RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Hit! Health 120."], ("while crafting", said)
    lua.execute("PressKey(KEY_ESCAPE) TickUI() ThePlayer.replica.health:set(150) RunPlayerTasks()")
    spoken(lua)


@test
def darkness(lua):
    spoken(lua)
    lua.execute("LIGHT = false RunPlayerTasks()")
    said = spoken(lua)
    assert said == [], ("a moment at the edge of the light isn't enough", said)
    lua.execute("RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Dark! Something will attack you. Get to light."], ('', said)
    lua.execute("RunPlayerTasks(4)")
    said = spoken(lua)
    assert said == [], ('', said)
    lua.execute("LIGHT = true RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["In the light."], ('', said)
    # With night vision (Moggles) the darkness can't hurt you: no warning.
    lua.execute("ThePlayer.components.playervision = { HasNightVision = function() return true end } "
                "LIGHT = false RunPlayerTasks(4)")
    said = spoken(lua)
    assert said == [], said
    lua.execute("ThePlayer.components.playervision = nil LIGHT = true RunPlayerTasks()")
    spoken(lua)


@test
def cold_and_heat(lua):
    spoken(lua)
    lua.execute("TEMP = 3 RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Getting cold."], ('', said)
    lua.execute("TEMP = -2 RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Freezing! Get warm by a fire."], ('', said)
    lua.execute("TEMP = 3 RunPlayerTasks() TEMP = 30 RunPlayerTasks()")
    said = spoken(lua)
    assert said == [], ("warming up isn't a warning", said)
    lua.execute("TEMP = 68 RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Getting hot."], ('', said)
    lua.execute("TEMP = 30 RunPlayerTasks() PressKey(KEY_H)")
    said = spoken(lua)
    assert said == ["Health 150 of 150. Hunger 30 of 150. Sanity 200 of 200. Temperature 30"], ('', said)


@test
def saved_places(lua):
    spoken(lua)
    lua.execute("PX, PZ = 0, 0 PressKey(KEY_Z)")
    said = spoken(lua)
    assert said == ["No places saved. Press X to save where you are."], ('', said)
    lua.execute("PressKey(KEY_X)")
    said = spoken(lua)
    assert said == ["Saved Base."], ('', said)
    lua.execute("PressKey(KEY_X)")
    said = spoken(lua)
    assert said == ["Already saved here: Base. Press X again to delete it, or Shift X to name it."], ('', said)
    lua.execute("RunPlayerTasks(20)")  # (time passes: the offer to delete runs out)
    spoken(lua)
    lua.execute("PX, PZ = 8, 4 PressKey(KEY_X)")
    said = spoken(lua)
    assert said == ["Saved Place 2, near Evergreen."], ('', said)
    lua.execute("PressKey(KEY_Z)")
    said = spoken(lua)
    assert said == ["1 of 2: Base, down left, 1 second"], ('', said)
    lua.execute("PressKey(KEY_G)")
    said = spoken(lua)
    assert said == ["Walking to Base, 1 second"], ('', said)
    assert (lua.eval("WALKED_TO.x"), lua.eval("WALKED_TO.z")) == (0, 0)
    lua.execute("PX, PZ = 0.5, 0.5 RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["At Base."], ('', said)
    assert "Base|0.00|0.00" in lua.eval("PERSIST.dstaccess_places_TESTWORLD"), "kept in the game's storage"
    # Scanning and choosing a thing makes G go to things again.
    lua.execute("PX, PZ = 0, 0 PressKey(KEY_K) PressKey(KEY_N) PressKey(KEY_G)")
    said = spoken(lua)
    assert said[-1] == "Walking to Grass, close", said
    lua.execute("PX, PZ = -2.5, 0 RunPlayerTasks()")
    spoken(lua)


@test
def places_load_next_time_and_long_trips_go_in_legs(lua):
    lua.execute("PERSIST.dstaccess_places_TESTWORLD = 'Far camp|100.00|0.00' PX, PZ = 0, 0 Reenter()")
    spoken(lua)
    lua.execute("PressKey(KEY_Z)")
    said = spoken(lua)
    assert said == ["1 of 1: Far camp, right, 17 seconds"], ('', said)
    lua.execute("PressKey(KEY_G)")
    said = spoken(lua)
    assert said == ["Walking to Far camp, 17 seconds"], ('', said)
    assert round(lua.eval("WALKED_TO.x")) == 40, "the first leg is 40 units"
    lua.execute("PX = 39 RunPlayerTasks()")
    assert round(lua.eval("WALKED_TO.x")) == 79, "then the next leg"
    lua.execute("PX = 78.5 RunPlayerTasks()")
    assert round(lua.eval("WALKED_TO.x")) == 100, "then the rest of the way"
    said = spoken(lua)
    assert said == [], ('', said)
    lua.execute("PX = 99 RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["At Far camp."], ('', said)
    lua.execute("PX, PZ = 0, 0")


@test
def area_changes(lua):
    spoken(lua)
    lua.execute("TILE = 1 RunPlayerTasks(6) TILE = 2 RunPlayerTasks(5)")
    said = spoken(lua)
    assert said == [], ("not until you've been there a moment", said)
    lua.execute("RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Forest"], ('', said)
    lua.execute("TILE = 3 RunPlayerTasks(3) TILE = 2 RunPlayerTasks(6)")
    said = spoken(lua)
    assert said == [], ("crossing a strip of road isn't news", said)
    lua.execute("PressKey(KEY_L)")
    said = spoken(lua)
    assert said == ["Day 1, day. Autumn, 20 days left. Forest"], ('', said)
    lua.execute("TILE = 1 RunPlayerTasks(6)")
    spoken(lua)


@test
def your_characters_speech(lua):
    """Through the game's own Talker:Say (what both your world and other servers use)."""
    spoken(lua)
    lua.execute("pcall(require('components/talker').Say, { inst = ThePlayer }, \"It's a tree. I could chop it.\")")
    said = spoken(lua)
    assert said == ["It's a tree. I could chop it."], said
    lua.execute("pcall(require('components/talker').Say, { inst = ThePlayer }, \"It's a tree. I could chop it.\")")
    assert spoken(lua) == [], "the same line straight away (a chat line and its bubble) is read once"
    lua.execute("pcall(require('components/talker').Say, { inst = ThePlayer }, { { message = 'One thing.' }, { message = 'Then another.' } })")
    assert spoken(lua) == ["One thing. Then another."]
    lua.execute("pcall(require('components/talker').Say, { inst = WORLD_THINGS[5] }, 'Squeak!')")
    assert spoken(lua) == [], "others nearby are off unless turned on in the settings"


@test
def inventory_news(lua):
    spoken(lua)
    lua.execute("RunPlayerTasks() SLOTS[3] = item('Twigs', 4) RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Got 2 Twigs, 4 now"], said
    lua.execute("SLOTS[5] = item('Flint', 1) RunPlayerTasks()")
    assert spoken(lua) == ["Got 1 Flint"]
    lua.execute("SLOTS[7], SLOTS[5] = SLOTS[5], nil RunPlayerTasks()")
    assert spoken(lua) == [], "moving things between slots isn't news"
    lua.execute("EQUIPPED.hands = item('Torch') SLOTS[8] = item('Axe') RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Holding Torch"], ("the axe going back in your pack isn't 'got'", said)
    lua.execute("EQUIPPED.head = item('Garland') RunPlayerTasks()")
    assert spoken(lua) == ["Wearing Garland"]
    lua.execute("EQUIPPED.head = nil SLOTS[9] = item('Garland') RunPlayerTasks()")
    assert spoken(lua) == ["Took off Garland"]
    # Something leaves your pack: said a moment later, so a thing on the move isn't news.
    lua.execute("SLOTS[3] = item('Twigs', 1) RunPlayerTasks()")
    assert spoken(lua) == []
    lua.execute("RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["3 Twigs gone, 1 left"], said
    lua.execute("SLOTS[3] = nil RunPlayerTasks() SLOTS[3] = item('Twigs', 1) RunPlayerTasks(3)")
    said = spoken(lua)
    assert said == [], ("gone for an instant, then back", said)
    # A frog knocks the twigs out of your pack.
    lua.execute("SLOTS[3] = nil ThePlayer:PushEvent('attacked', {}) RunPlayerTasks(2)")
    said = spoken(lua)
    assert said[0].startswith("Hit!") and said[1:] == ["Lost 1 Twigs, none left"], said
    lua.execute("RunPlayerTasks(8)")
    # The torch burns out: that's not "Put away".
    lua.execute("EQUIPPED.hands = nil RunPlayerTasks(2)")
    said = spoken(lua)
    assert said == ["Torch is gone"], said
    lua.execute("RunPlayerTasks(3)")
    assert spoken(lua) == [], "once"
    lua.execute("SLOTS[3] = item('Twigs', 2) SLOTS[7], SLOTS[8], SLOTS[9] = nil, nil, nil "
                "EQUIPPED.hands = item('Axe') RunPlayerTasks(3)")
    spoken(lua)


@test
def death_and_coming_back(lua):
    spoken(lua)
    lua.execute("RunPlayerTasks() PLAYER_TAGS.playerghost = true RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["You died. You're a ghost now. To come back, haunt a Touch Stone or a Meat Effigy, "
                    "or get a friend to use a Telltale Heart on you."], said
    lua.execute("PLAYER_TAGS.playerghost = nil RunPlayerTasks()")
    assert spoken(lua) == ["You're alive again."]
    # Dying in the crafting menu closes it, and losing everything you carried isn't a list of news.
    lua.execute("PressKey(KEY_R) RunPlayerTasks(1)")
    spoken(lua)
    lua.execute("SAVED_SLOT, SLOTS[1] = SLOTS[1], nil PLAYER_TAGS.playerghost = true RunPlayerTasks(3) TickUI()")
    said = spoken(lua)
    assert len(said) == 1 and said[0].startswith("You died."), said
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD"
    lua.execute("PressKey(KEY_H)")
    assert spoken(lua) == ["You're a ghost. To come back, haunt a Touch Stone or a Meat Effigy."]
    lua.execute("PLAYER_TAGS.playerghost = nil RunPlayerTasks(1) SLOTS[1] = SAVED_SLOT RunPlayerTasks(2)")
    spoken(lua)


@test
def crafting_says_what_you_got(lua):
    spoken(lua)
    lua.execute("RunPlayerTasks(2) PressKey(KEY_R) PressKey(KEY_ENTER)")
    spoken(lua)
    lua.execute("SLOTS[1] = item('Cut Grass', 4) SLOTS[4] = item('Torch') RunPlayerTasks(3)")
    said = spoken(lua)
    assert said == ["Got 1 Torch"], ("and not what it was made from", said)
    lua.execute("PressKey(KEY_ESCAPE) TickUI() RunPlayerTasks(14) SLOTS[1] = item('Cut Grass', 6) SLOTS[4] = nil RunPlayerTasks(3)")
    spoken(lua)


@test
def deleting_a_place(lua):
    spoken(lua)
    lua.execute("PX, PZ = 50, 50 PressKey(KEY_X)")
    name = spoken(lua)[0][len("Saved "):-1]
    lua.execute("PressKey(KEY_X)")
    assert spoken(lua) == [f"Already saved here: {name}. Press X again to delete it, or Shift X to name it."]
    lua.execute("PressKey(KEY_X)")
    assert spoken(lua) == [f"Deleted {name}."]
    lua.execute("PressKey(KEY_X)")
    said = spoken(lua)
    assert said[0].startswith("Saved "), ("can be saved again", said)
    lua.execute("PressKey(KEY_X) PressKey(KEY_X) PX, PZ = 0, 0")
    spoken(lua)


@test
def chests(lua):
    spoken(lua)
    lua.execute("PressKey(KEY_O)")
    said = spoken(lua)
    assert said == ["Nothing open. Walk to a chest with G, then press G again to open it."], said
    lua.execute("CHEST = FakeContainer('Chest', 'treasurechest', 9, { item('Log', 3), item('Flint', 1) }) "
                "RunPlayerTasks() OPEN[CHEST] = true RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Opened Chest. 3 Log, 1 Flint. 7 empty. Press O to move things."], said
    lua.execute("PressKey(KEY_O)")
    said = spoken(lua)
    assert said == ["Chest. 3 Log, 1 Flint. 7 empty. slot 1: 3 Log"], said
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "DSTAccessContainer", "stays open after O is let go"
    lua.execute("PressKey(KEY_DOWN)")
    assert spoken(lua) == ["slot 2: Flint"]
    lua.execute("PressKey(KEY_ENTER)")
    assert spoken(lua) == ["Took Flint."]
    assert lua.eval("MOVED.from == CHEST and MOVED.slot == 2 and MOVED.to == ThePlayer"), "to you, like a shift-click"
    lua.execute("PressKey(KEY_RIGHT)")
    said = spoken(lua)
    assert said == ["Your things. slot 1: 6 Cut Grass"], said
    lua.execute("PressKey(KEY_ENTER)")
    assert spoken(lua) == ["Put 6 Cut Grass in Chest."]
    assert lua.eval("MOVED.from == 'inventory' and MOVED.slot == 1 and MOVED.to == CHEST")
    lua.execute("PressKey(KEY_LEFT)")
    said = spoken(lua)
    assert said == ["Chest. 3 Log, 6 Cut Grass. 7 empty. slot 1: 3 Log"], said
    lua.execute("PressKey(KEY_ESCAPE) TickUI()")
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD"
    lua.execute("RunPlayerTasks()")
    spoken(lua)
    lua.execute("OPEN[CHEST] = nil RunPlayerTasks()")
    assert spoken(lua) == ["Closed Chest."]
    # Closed by someone else (or burned) while its menu is open: the menu goes straight away.
    lua.execute("OPEN[CHEST] = true RunPlayerTasks() PressKey(KEY_O) OPEN[CHEST] = nil RunPlayerTasks() TickUI()")
    said = spoken(lua)
    assert said[-1] == "Closed Chest.", said
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD", "the menu closed with it"
    lua.execute("SLOTS[1] = item('Cut Grass', 6) for i = 2, 15 do if i ~= 3 then SLOTS[i] = nil end end RunPlayerTasks()")
    spoken(lua)
    # What's said is what really moves. A pot takes one a slot, not everything, and only until it's full.
    lua.execute("""
        POT = FakeContainer('Crock Pot', 'cookpot', 2, { item('Meat') })
        POT.replica.container.AcceptsStacks = function() return false end
        POT.replica.container.CanTakeItemInSlot = function(_, it, slot)
            return it:GetDisplayName() == 'Cut Grass' and (slot == nil or slot <= 2)
        end
        OPEN[POT] = true RunPlayerTasks() PressKey(KEY_O) PressKey(KEY_RIGHT)
    """)
    spoken(lua)
    lua.execute("MOVED = nil PressKey(KEY_ENTER)")
    assert spoken(lua) == ["Put 1 of 6 Cut Grass in Crock Pot."]
    assert lua.eval("MOVED.to == POT")
    lua.execute("MOVED = nil SLOTS[1] = item('Cut Grass', 5) SLOTS[3] = item('Twigs', 2) PressKey(KEY_DOWN)")
    spoken(lua)
    lua.execute("POT.slots[2] = nil PressKey(KEY_ENTER)")
    assert spoken(lua) == ["Twigs can't go in Crock Pot."]
    lua.execute("POT.slots[2] = item('Berries') PressKey(KEY_UP) PressKey(KEY_ENTER)")
    assert spoken(lua)[-1] == "Crock Pot is full."
    assert lua.eval("MOVED == nil"), "nothing was sent"
    lua.execute("for i = 1, 15 do SLOTS[i] = item('Rocks', 40) end PressKey(KEY_LEFT) PressKey(KEY_ENTER)")
    assert spoken(lua)[-1] == "No room for Meat."
    lua.execute("PressKey(KEY_ESCAPE) TickUI() OPEN[POT] = nil for i = 1, 15 do SLOTS[i] = nil end "
                "SLOTS[1] = item('Cut Grass', 6) SLOTS[3] = item('Twigs', 2) RunPlayerTasks(3)")
    spoken(lua)


@test
def naming_a_place(lua):
    spoken(lua)
    lua.execute("PX, PZ = 55, -40 PressKey(KEY_X)")
    said = spoken(lua)
    assert said[0].startswith("Saved "), said
    old = said[0][len("Saved "):-1]
    lua.execute("KEYS_HELD[KEY_SHIFT] = true PressKey(KEY_X) KEYS_HELD[KEY_SHIFT] = nil")
    said = spoken(lua)
    assert said == [f"Name for {old}. Type it, then press Enter. Escape keeps the old name."], (said)
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "DSTAccessName", "stays open after X is let go"
    lua.execute("TypeText('Berry farm')")
    said = spoken(lua)
    assert said == ["B", "e", "r", "r", "y", "space", "f", "a", "r", "m"], (said)
    lua.execute("PressKey(KEY_K)")  # (typing k also presses the K key: that mustn't scan)
    said = spoken(lua)
    assert said == [], (said)
    lua.execute("PressKey(KEY_BACKSPACE) PressKey(KEY_BACKSPACE) TypeText('ms')")
    said = spoken(lua)
    assert said == ["Deleted m", "Deleted r", "m", "s"], (said)
    lua.execute("PressKey(KEY_ENTER) TickUI()")
    said = spoken(lua)
    assert said == ["Named it Berry fams."], (said)
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD"
    lua.execute("PressKey(KEY_X)")
    said = spoken(lua)
    assert said[0].startswith("Already saved here: Berry fams."), "the new name is kept"
    lua.execute("RunPlayerTasks(20)")
    # Escape keeps the old name.
    lua.execute("KEYS_HELD[KEY_SHIFT] = true PressKey(KEY_X) KEYS_HELD[KEY_SHIFT] = nil TypeText('zz') PressKey(KEY_ESCAPE) TickUI()")
    said = spoken(lua)
    assert said[-1] == "Kept the name Berry fams.", said
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD"
    lua.execute("PressKey(KEY_X) PressKey(KEY_X) PX, PZ = 0, 0")  # (delete it again)
    spoken(lua)
    # Away from any saved place, Shift X names the one last chosen with Z.
    lua.execute("PressKey(KEY_Z)")
    chosen_name = spoken(lua)[-1].split(": ", 1)[1].split(",")[0]
    lua.execute("KEYS_HELD[KEY_SHIFT] = true PressKey(KEY_X) KEYS_HELD[KEY_SHIFT] = nil PressKey(KEY_ESCAPE) TickUI()")
    said = spoken(lua)
    assert said[0].startswith(f"Name for {chosen_name}.") and said[-1] == f"Kept the name {chosen_name}.", said


@test
def new_day(lua):
    spoken(lua)
    lua.execute("RunPlayerTasks() TheWorld.state.cycles = 1 TheWorld.state.remainingdaysinseason = 19 RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Day 2. 19 days of autumn left."], (said)
    lua.execute("RunPlayerTasks()")
    said = spoken(lua)
    assert said == [], (said, "once a day")
    lua.execute("TheWorld.state.cycles = 2 TheWorld.state.remainingdaysinseason = 1 RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Day 3. Last day of autumn."], (said)
    lua.execute("TheWorld.state.cycles = 0 TheWorld.state.remainingdaysinseason = 20 RunPlayerTasks()")
    spoken(lua)


@test
def other_players(lua):
    spoken(lua)
    lua.execute("ShiftKey(KEY_K)")
    said = spoken(lua)
    assert said == ["No one else is here."], (said)
    lua.execute('''
        ThePlayer.userid = "KU_me"
        local function friend(name, id, x, z, ghost)
            return { prefab = "wilson", userid = id, GetDisplayName = function() return name end,
                     HasTag = function(_, t) return ghost and t == "playerghost" end, IsValid = function() return true end,
                     Transform = { GetWorldPosition = function() return x, 0, z end }, replica = {}, components = {} }
        end
        ANN = friend("Ann", "KU_ann", 0, 10)
        AllPlayers = { ThePlayer, ANN, friend("Cy", "KU_cy", 2, 2, true) }
        GetPlayerClientTable = function()
            return { { name = "Tester", userid = "KU_me" }, { name = "Ann", userid = "KU_ann" },
                     { name = "Cy", userid = "KU_cy" }, { name = "Bob", userid = "KU_bob" } }
        end
    ''')
    lua.execute("ShiftKey(KEY_K)")
    said = spoken(lua)
    assert len(said) == 1 and said[0].startswith("Cy, a ghost, ") and ". Ann, " in said[0], said
    assert said[0].endswith(". Far away or in the caves: Bob"), said
    lua.execute("PressKey(KEY_N)")
    said = spoken(lua)
    assert said[0].startswith("2 of 2: Ann, "), "N and G work on players like anything else"
    lua.execute("AllPlayers = nil GetPlayerClientTable = nil")


@test
def typing_in_the_games_own_text_boxes(lua):
    """The crafting menu's search box sits inside the HUD: typing "rock" mustn't open the mod's
    crafting menu (R) or scan (K). The game marks typing with TheFrontEnd.textProcessorWidget."""
    spoken(lua)
    lua.execute("TheFrontEnd.textProcessorWidget = {} PressKey(KEY_R) PressKey(KEY_K) RunPlayerTasks()")
    said = spoken(lua)
    assert said == [] and lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD", said
    lua.execute("TheFrontEnd.textProcessorWidget = nil PressKey(KEY_K)")
    assert spoken(lua), "keys work again once typing is done"


@test
def morning_said_once(lua):
    spoken(lua)
    # The clock turns the day and sets the phase to day in the same step.
    lua.execute("RunPlayerTasks() TheWorld.state.cycles = 5 TheWorld.state.remainingdaysinseason = 9 "
                "PLAYER_WATCHERS.phase(ThePlayer, 'day') RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Day 6. 9 days of autumn left."], said
    lua.execute("TheWorld.state.cycles = 0 TheWorld.state.remainingdaysinseason = 20 RunPlayerTasks()")
    spoken(lua)


@test
def character_swap(lua):
    """A swap (Wonkey and back) brings a new character entity, which becomes ThePlayer only when
    the game activates it. The mod sets up then, so its keys and alerts carry on."""
    spoken(lua)
    lua.execute('''
        OLD_PLAYER = ThePlayer
        NEW_PLAYER = setmetatable({ dstaccess_ready = false }, { __index = OLD_PLAYER })  -- (its own: a new entity)
        NEW_EVENTS = {}
        NEW_PLAYER.ListenForEvent = function(_, e, fn) NEW_EVENTS[e] = NEW_EVENTS[e] or {} table.insert(NEW_EVENTS[e], fn) end
        NEW_PLAYER.PushEvent = function(self, e, d) for _, fn in ipairs(NEW_EVENTS[e] or {}) do fn(self, d) end end
        local tasks = #PLAYER_TASKS
        for _, fn in ipairs(PLAYER_POST_INITS) do fn(NEW_PLAYER) end  -- spawned: not yet ThePlayer
        SWAP_TASKS_BEFORE = tasks
    ''')
    assert spoken(lua) == [], "not set up before the game activates it"
    lua.execute("ThePlayer = NEW_PLAYER NEW_PLAYER:PushEvent('playeractivated')")
    said = spoken(lua)
    assert said and said[0].startswith("In game as Tester."), said
    lua.execute("NEW_PLAYER:PushEvent('playeractivated')")
    assert spoken(lua) == [], "once"
    lua.execute("NEW_PLAYER:PushEvent('attacked', {}) RunPlayerTasks()")
    said = spoken(lua)
    assert said and said[0].startswith("Hit!"), ("alerts carry on", said)
    lua.execute("ThePlayer = OLD_PLAYER for i = #PLAYER_TASKS, SWAP_TASKS_BEFORE + 1, -1 do table.remove(PLAYER_TASKS, i) end")
    spoken(lua)


@test
def menu_keys_do_nothing_in_game(lua):
    spoken(lua)
    lua.execute("PressKey(KEY_DOWN) PressKey(KEY_ENTER) TickUI()")
    said = spoken(lua)
    assert said == [], f"arrow keys walk in the game, they don't move menu focus: {said}"


def real_game_data(scripts: Path):
    lua = new_game(scripts)
    lua.execute(REAL_DATA)
    load_mod(lua)
    lua.execute(FAKE_PLAYER)
    lua.execute("EnterWorld()")
    return lua


def real_recipes_read_with_spoken_names(lua) -> None:
    """The game's real recipes (1,000+), through the crafting menu: every line names things the way
    the game shows them, never by code name."""
    spoken(lua)
    lua.execute("PressKey(KEY_R)")
    lines = spoken(lua)
    assert lines and lines[0].startswith("Crafting."), lines
    categories = int(lua.eval("#TheFrontEnd:GetActiveScreen().cats"))
    for _ in range(categories):
        lua.execute("PressKey(KEY_RIGHT)")
        lines += spoken(lua)
        count = int(lua.eval("#TheFrontEnd:GetActiveScreen().cats[TheFrontEnd:GetActiveScreen().cat].recipes"))
        for _ in range(count - 1):
            lua.execute("PressKey(KEY_DOWN)")
            lines += spoken(lua)
    codes = set()
    for rec in lua.eval("AllRecipes").values():
        codes.add(str(rec.name))
        for ing in (rec.ingredients or {}).values():
            codes.add(str(ing.type))
    bad = []
    for line in lines:
        # Only the parts the mod puts together: the name and the Uses / Missing lists (the game's
        # own description at the end is ordinary English, where "pumpkin" is a fine word).
        parts = line.split(". ")
        built = [parts[0]] + [p for p in parts[1:] if p.startswith(("Uses ", "Missing ", "Can't make "))]
        words = set(" ".join(built).replace(",", " ").replace(".", " ").split())
        words |= {w for w in line.split() if "_" in w}
        raw = sorted(w for w in words if w in codes and w != w.capitalize())
        if raw or "nil" in words or line.startswith("ERROR"):
            bad.append((raw, line[:140]))
    lua.execute("PressKey(KEY_ESCAPE) TickUI()")
    spoken(lua)
    described = sum(1 for line in lines if len(line.split(". ")) >= 4)
    print(f"      {categories} categories, {len(lines)} lines read, {described} with the game's description")
    assert not bad, f"{len(bad)} lines with code names, e.g. " + "; ".join(f"{r}: {l}" for r, l in bad[:8])


def real_actions_for_space_hint_and_walking(lua) -> None:
    """The Space hint and G with the game's own BufferedAction and action list."""
    spoken(lua)
    lua.execute("ACTION = BufferedAction(ThePlayer, WORLD_THINGS[2], ACTIONS.PICK) RunPlayerTasks(2)")
    said = spoken(lua)
    assert said == ["Space: Pick Grass"], ('', said)
    lua.execute("ACTION = BufferedAction(ThePlayer, WORLD_THINGS[1], ACTIONS.CHOP) RunPlayerTasks(2)")
    said = spoken(lua)
    assert said == ["Space: Chop Evergreen"], ('', said)
    lua.execute("ACTION = BufferedAction(ThePlayer, WORLD_THINGS[5], ACTIONS.PICKUP) RunPlayerTasks(2)")
    said = spoken(lua)
    assert said == ["Space: Pick up Rabbit"], ('', said)
    lua.execute("ACTION = nil RunPlayerTasks(3)")
    lua.execute("PressKey(KEY_K) PressKey(KEY_N) PressKey(KEY_N) PressKey(KEY_G)")
    assert spoken(lua)[-1] == "Walking to Evergreen, 2 seconds"
    assert lua.eval("LAST_ACTION.action == ACTIONS.WALKTO"), "the same walk action a click on the ground makes"
    x, z = lua.eval("WALKED_TO.x"), lua.eval("WALKED_TO.z")
    assert 7.3 < x < 7.6 and 7.3 < z < 7.6, (x, z)

    # On a server someone else hosts (or your own world with caves, which runs as a separate server).
    lua.execute("ThePlayer.components.playercontroller.ismastersim = false SERVER_CLICK = nil PressKey(KEY_G)")
    assert spoken(lua)[-1] == "Walking to Evergreen, 2 seconds"
    assert lua.eval("SERVER_CLICK ~= nil"), "the server's own checks accepted the request"
    assert lua.eval("SERVER_CLICK.code == ACTIONS.WALKTO.code and SERVER_CLICK.target == nil")
    assert lua.eval("SERVER_HELD == false"), "then let go, as releasing the mouse does"
    x, z = lua.eval("SERVER_CLICK.pos.x"), lua.eval("SERVER_CLICK.pos.z")
    assert 7.3 < x < 7.6 and 7.3 < z < 7.6, (x, z)
    lua.execute("ThePlayer.components.playercontroller.ismastersim = true")


def real_walking_with_the_games_player_controller(lua) -> None:
    """G through the game's own PlayerController:DoAction, for all three ways a game can run."""
    spoken(lua)
    lua.execute("PX, PZ = 0, 0 PressKey(KEY_K) PressKey(KEY_N) PressKey(KEY_N)")
    assert spoken(lua)[-1] == "3 of 4: Evergreen, up right, 2 seconds"

    # Your own world (no caves): the game walks you there.
    lua.execute("UseRealPlayerController('host') SENT = 0 PressKey(KEY_G)")
    said = spoken(lua)
    assert said == ["Walking to Evergreen, 2 seconds"], ('', said)
    assert lua.eval("LOCO.calls[1][1]") == "PushAction"
    assert lua.eval("LOCO.calls[1][2].action == ACTIONS.WALKTO")
    x = lua.eval("LOCO.calls[1][2]:GetActionPoint().x")
    assert 7.3 < x < 7.6, x

    # Someone else's server (or yours with caves), movement prediction on: you walk locally and the
    # game keeps the server in step, exactly as for a click. No position request is sent.
    lua.execute("UseRealPlayerController('prediction') SERVER_CLICK = nil PressKey(KEY_G)")
    said = spoken(lua)
    assert said == ["Walking to Evergreen, 2 seconds"], ('', said)
    assert lua.eval("LOCO.calls[1][1]") == "PreviewAction", "walks locally, like a click with prediction on"
    assert lua.eval("SERVER_CLICK == nil"), "no position request, as the game sends none for a predicted walk"

    # Movement prediction off: the position request, through the server's own checks.
    lua.execute("UseRealPlayerController('no prediction') SERVER_CLICK = nil PressKey(KEY_G)")
    said = spoken(lua)
    assert said == ["Walking to Evergreen, 2 seconds"], ('', said)
    assert lua.eval("SERVER_CLICK ~= nil and SERVER_CLICK.code == ACTIONS.WALKTO.code")
    lua.execute("PX, PZ = 7.4, 7.4 RunPlayerTasks() PX, PZ = 0, 0")
    said = spoken(lua)
    assert said == ["At Evergreen."], said


def real_placement_follows_the_games_rules(lua) -> None:
    """A campfire goes on the first spot the game's own placement check allows: not in the water,
    not too close to a tree."""
    spoken(lua)
    lua.execute('''
        PX, PZ = 0, 0
        PLACED = nil
        BUFFERED = {}
        INV.log, INV.cutgrass = 2, 6
        -- A tree just to your right, so right and up-right are too close to it.
        local tree = WORLD_THINGS[1]
        SAVED_TREE = tree.Transform.GetWorldPosition
        tree.Transform.GetWorldPosition = function() return 2.5, 0, 0 end
        tree.GetDistanceSqToPoint = function(_, pt) return (pt.x - 2.5) ^ 2 + pt.z ^ 2 end
    ''')
    lua.execute("PressKey(KEY_R)")
    spoken(lua)
    # Find the campfire in "Can make now" and make it.
    for _ in range(40):
        line = lua.eval("TheFrontEnd:GetActiveScreen():CurrentLine()")
        if str(line).startswith("Campfire."):
            break
        lua.execute("PressKey(KEY_DOWN)")
    lua.execute("PressKey(KEY_ENTER) TickUI()")
    said = spoken(lua)
    assert said[-1] == "Building Campfire, up.", said
    x, z = lua.eval("PLACED.x"), lua.eval("PLACED.z")
    assert lua.eval(f"TheWorld.Map:CanDeployRecipeAtPoint(Vector3({x}, 0, {z}), AllRecipes.campfire, 0, ThePlayer)")
    assert (x - 2.5) ** 2 + z ** 2 >= 4, "at least the campfire's spacing (2) from the tree"
    lua.execute("WORLD_THINGS[1].Transform.GetWorldPosition = SAVED_TREE")


def real_area_names_from_the_games_tiles(lua) -> None:
    """The area you walk into, from the game's own tile list (tiledefs.lua)."""
    spoken(lua)
    lua.execute("TILE_OVERRIDE = WORLD_TILES.GRASS RunPlayerTasks(7)")
    spoken(lua)
    for tile, name in (("FOREST", "Forest"), ("ROAD", "Road"), ("OCEAN_ICE", "Sea ice"),
                       ("OCEAN_SWELL", "Ocean"), ("FUNGUSRED", "Red mushroom forest")):
        lua.execute(f"TILE_OVERRIDE = WORLD_TILES.{tile} RunPlayerTasks(7)")
        said = spoken(lua)
        assert said == [name], (tile, said)
    lua.execute("TILE_OVERRIDE = nil RunPlayerTasks(7)")
    spoken(lua)


def real_chat_through_the_games_chat_history(lua) -> None:
    spoken(lua)
    lua.execute("ChatHistory:AddToHistory(ChatTypes.Message, 'KU_1', nil, 'Ann', 'anyone have flint?', { 1, 1, 1, 1 })")
    said = spoken(lua)
    assert said == ["Ann: anyone have flint?"], said
    lua.execute("ChatHistory:OnAnnouncement('Bob has joined the game.', { 1, 1, 1, 1 }, 'join_game')")
    said = spoken(lua)
    assert said == ["Bob has joined the game."], said
    # Your own chat line also shows as your character's speech bubble: read once.
    lua.execute("ChatHistory:AddToHistory(ChatTypes.Message, 'KU_me', nil, 'Tester', 'on my way', { 1, 1, 1, 1 })")
    lua.execute("pcall(require('components/talker').Say, { inst = ThePlayer }, 'on my way')")
    said = spoken(lua)
    assert said == ["Tester: on my way"], said


def real_examine_like_alt_click(lua) -> None:
    """V examines the chosen thing the way Alt-click does, in all three setups."""
    spoken(lua)
    lua.execute("PX, PZ = 0, 0 PressKey(KEY_K) PressKey(KEY_N) PressKey(KEY_N)")
    assert spoken(lua)[-1] == "3 of 4: Evergreen, up right, 2 seconds"
    lua.execute("UseRealPlayerController('host') PressKey(KEY_V)")
    assert lua.eval("LOCO.calls[1][1] == 'PushAction' and LOCO.calls[1][2].action == ACTIONS.LOOKAT")
    assert lua.eval("LOCO.calls[1][2].target == WORLD_THINGS[1]")

    lua.execute("UseRealPlayerController('prediction') SERVER_CLICK = nil PressKey(KEY_V)")
    assert lua.eval("LOCO.calls[1][1] == 'PreviewAction' and LOCO.calls[1][2].action == ACTIONS.LOOKAT")
    lua.execute("LOCO.calls[1][2].preview_cb()")  # what the game calls once the preview starts
    assert lua.eval("SERVER_CLICK.code == ACTIONS.LOOKAT.code and SERVER_CLICK.target == WORLD_THINGS[1]")
    assert lua.eval("SERVER_CLICK.controlmods") == 1

    lua.execute("UseRealPlayerController('no prediction') SERVER_CLICK = nil PressKey(KEY_V)")
    assert lua.eval("SERVER_CLICK.code == ACTIONS.LOOKAT.code and SERVER_CLICK.controlmods == 1")

    # And on the server, the game's own decoding reads 1 as the examine modifier being held.
    lua.execute("SRV = setmetatable({ remote_controls = {} }, { __index = PlayerController }) SRV:DecodeControlMods(1)")
    assert lua.eval("SRV.remote_controls[CONTROL_FORCE_INSPECT] == 0")
    assert lua.eval("SRV.remote_controls[CONTROL_FORCE_ATTACK] == nil")
    lua.execute("UseRealPlayerController('host')")
    spoken(lua)


def real_crock_pot(lua) -> None:
    """The crock pot with the game's own Cook button (containers.lua) and recipes (cooking.lua)."""
    spoken(lua)
    lua.execute('''
        cooking = require "cooking"
        containers = require "containers"
        SENT_RPC = {}
        ROUTE_TO_SERVER = TheNet.SendRPCToServer  -- (put back at the end)
        TheNet.SendRPCToServer = function(net, code, ...) SENT_RPC[#SENT_RPC + 1] = { code = code, ... } end
        local function food(prefab) local it = item(STRINGS.NAMES[string.upper(prefab)], 1) it.prefab = prefab return it end
        FOOD = food
        POT = FakeContainer("Crock Pot", "cookpot", 4, { food("meat"), food("berries") }, containers.params.cookpot.widget)
        RunPlayerTasks()
        OPEN[POT] = true
        RunPlayerTasks()
    ''')
    said = spoken(lua)
    assert said == ["Opened Crock Pot. 1 Meat, 1 Berries. 2 empty. Press O to put things in and cook."], said
    lua.execute("PressKey(KEY_O) PressKey(KEY_DOWN) PressKey(KEY_DOWN)")
    said = spoken(lua)
    assert said[-1] == "Cook: needs 4 ingredients, has 2", said
    lua.execute("PressKey(KEY_ENTER)")
    said = spoken(lua)
    assert said == ["Can't cook yet: needs 4 ingredients, has 2."], said
    assert lua.eval("#SENT_RPC") == 0, "the game's own check (validfn) stops it"

    # What it says it'll make matches what the game's own CalculateRecipe can pick (it picks at
    # random among the top recipes), for several mixes.
    for mix in (["meat", "berries", "berries", "berries"], ["meat", "meat", "meat", "ice"],
                ["berries", "berries", "berries", "berries"], ["twigs", "twigs", "twigs", "twigs"],
                ["meat", "carrot", "carrot", "twigs"]):
        lua.execute("for i = 1, 4 do POT.slots[i] = FOOD(%s) end" % ("({" + ",".join(f'"{m}"' for m in mix) + "})[i]"))
        line = str(lua.eval("TheFrontEnd:GetActiveScreen():EntryText({ cook = true })"))
        picked = set()
        for _ in range(300):
            picked.add(str(lua.eval("STRINGS.NAMES[string.upper((cooking.CalculateRecipe('cookpot', { %s })))]"
                                    % ",".join(f'"{m}"' for m in mix))))
        said_products = set(line[len("Cook: will make "):].split(" or "))
        assert line.startswith("Cook: will make ") and said_products == picked, (mix, line, picked)

    lua.execute("for i, m in ipairs({ 'meat', 'berries', 'berries', 'berries' }) do POT.slots[i] = FOOD(m) end")
    lua.execute("PressKey(KEY_DOWN) PressKey(KEY_DOWN)")  # full now: four items, then Cook
    said = spoken(lua)
    assert said[-1] == "Cook: will make Meatballs", said
    lua.execute("PressKey(KEY_ENTER) TickUI()")
    said = spoken(lua)
    assert said == ["Cooking. It will make Meatballs."], said
    assert lua.eval("SENT_RPC[1].code == RPC.DoWidgetButtonAction and SENT_RPC[1][1] == ACTIONS.COOK.code and SENT_RPC[1][2] == POT"), \
        "the Cook button's own request"
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD"
    lua.execute("OPEN[POT] = nil RunPlayerTasks()")
    spoken(lua)

    # Any container's button works the same way: the bundling wrap's Wrap.
    lua.execute("SENT_RPC = {} WRAP = FakeContainer('Bundling Wrap', 'bundle_container', 4, {}, "
                "containers.params.bundle_container.widget) OPEN[WRAP] = true RunPlayerTasks()")
    said = spoken(lua)
    assert said == ["Opened Bundling Wrap. Empty, 4 slots. Press O to put things in and wrap."], said
    lua.execute("PressKey(KEY_O)")
    said = spoken(lua)
    assert said == ["Bundling Wrap. Empty, 4 slots. Wrap"], said
    lua.execute("PressKey(KEY_ENTER)")
    assert spoken(lua) == ["Can't wrap yet: it's empty."]
    lua.execute("PressKey(KEY_RIGHT) PressKey(KEY_ENTER) PressKey(KEY_LEFT) PressKey(KEY_DOWN)")
    said = spoken(lua)
    assert said[1] == "Put 6 Cut Grass in Bundling Wrap.", said
    assert said[-1] == "Wrap", said
    lua.execute("PressKey(KEY_ENTER) TickUI()")
    assert spoken(lua) == ["Wrap."]
    assert lua.eval("SENT_RPC[1][1] == ACTIONS.WRAPBUNDLE.code and SENT_RPC[1][2] == WRAP")
    lua.execute("OPEN[WRAP] = nil RunPlayerTasks() TheNet.SendRPCToServer = ROUTE_TO_SERVER")
    spoken(lua)


def real_using_things_on_things(lua) -> None:
    """I: what each thing you carry does to the chosen thing comes from the game's own rules
    (componentactions.lua), and it's done the way a controller's "use item on" is."""
    spoken(lua)
    lua.execute('''
        Entity = Entity or { AddNetwork = function() end }
        require "entityscript"
        require "componentactions"
        local function anytag(set, ...)
            local list = type(...) == "table" and ... or { ... }
            for _, t in ipairs(list) do if set[t] then return true end end
            return false
        end
        local function GameThing(prefab, name, tags, comps, x, z)
            local set = {}
            for _, t in ipairs(tags) do set[t] = true end
            local inst = setmetatable({ prefab = prefab, actioncomponents = {}, components = {}, replica = {},
                entity = { HasTag = function(_, t) return set[t] == true end,
                           HasAnyTag = function(_, ...) return anytag(set, ...) end,
                           HasAllTags = function(_, ...) local l = type(...) == "table" and ... or { ... }
                               for _, t in ipairs(l) do if not set[t] then return false end end return true end,
                           IsVisible = function() return true end, IsValid = function() return true end,
                           GetParent = function() return nil end },
                GetDisplayName = function() return name end,
                Transform = { GetWorldPosition = function() return x or 0, 0, z or 0 end } }, EntityScript)
            for _, c in ipairs(comps) do inst:RegisterComponentActions(c) end
            return inst
        end
        MakeGameThing = GameThing
        LOG = GameThing("log", "Log", { "BURNABLE_fuel" }, { "fuel", "inventoryitem" })
        FLINT = GameThing("flint", "Flint", {}, { "inventoryitem" })
        PIT = GameThing("firepit", "Fire Pit", { "BURNABLE_fueled", "inspectable" }, { "fueled" }, 2, 2)
        SLOTS[5], SLOTS[6] = LOG, FLINT
        SAVED_THINGS, WORLD_THINGS = WORLD_THINGS, { PIT }
        SERVER_USE = nil
        ThePlayer.components.inventory = {
            ControllerUseItemOnSceneFromInvTile = function(_, item, target, actioncode, mod_name)
                SERVER_USE = { item = item, target = target, code = actioncode }
            end,
        }
    ''')
    lua.execute("UseRealPlayerController('host') PressKey(KEY_K)")
    assert spoken(lua)[0].startswith("Fire Pit, "), "chosen"
    lua.execute("ShiftKey(KEY_V)")
    said = spoken(lua)
    assert said == ["Use on Fire Pit. Add Fuel: Log"], ("only what works on it (not grass or flint)", said)
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "DSTAccessList", "stays open after I is let go"
    lua.execute("PressKey(KEY_ENTER) TickUI()")
    assert spoken(lua) == ["Add Fuel: Log on Fire Pit."]
    assert lua.eval("SERVER_USE.item == LOG and SERVER_USE.target == PIT and SERVER_USE.code == ACTIONS.ADDFUEL.code")
    assert lua.eval("TheFrontEnd:GetActiveScreen().name") == "HUD"

    # Someone else's server, prediction off: the game's own request, through the server's own handler.
    lua.execute("UseRealPlayerController('no prediction') SERVER_USE = nil ShiftKey(KEY_V) PressKey(KEY_ENTER) TickUI()")
    assert lua.eval("SERVER_USE.item == LOG and SERVER_USE.target == PIT and SERVER_USE.code == ACTIONS.ADDFUEL.code")
    # Prediction on: you start it, and the request goes once the game previews it.
    lua.execute("UseRealPlayerController('prediction') SERVER_USE = nil ShiftKey(KEY_V) PressKey(KEY_ENTER) TickUI()")
    assert lua.eval("LOCO.calls[1][1] == 'PreviewAction' and LOCO.calls[1][2].action == ACTIONS.ADDFUEL")
    lua.execute("LOCO.calls[1][2].preview_cb()")
    assert lua.eval("SERVER_USE.item == LOG and SERVER_USE.code == ACTIONS.ADDFUEL.code")

    # It vanishes (burned, someone took it) while the list is open: said, nothing sent.
    lua.execute("UseRealPlayerController('host') SERVER_USE = nil ShiftKey(KEY_V) PIT.entity.IsValid = function() return false end "
                "PIT.IsValid = function() return false end PressKey(KEY_ENTER) TickUI()")
    said = spoken(lua)
    assert said[-1] == "Fire Pit is gone.", said
    assert lua.eval("SERVER_USE == nil")
    lua.execute("PIT.entity.IsValid = function() return true end PIT.IsValid = nil")
    lua.execute("SLOTS[5] = nil ShiftKey(KEY_V)")
    assert spoken(lua)[-1] == "Nothing you carry can be used on Fire Pit."
    # G again, once you're there: what a left click does, by the game's own rules (componentactions.lua),
    # even with something nearer that Space would take instead.
    lua.execute('''
        POT = MakeGameThing("cookpot", "Crock Pot", { "inspectable" }, { "container" }, 4, 0)
        POT.replica.container = { CanBeOpened = function() return true end, IsOpenedBy = function() return false end }
        TREE = MakeGameThing("evergreen", "Evergreen", { "CHOP_workable" }, {}, 4, 1)
        WORLD_THINGS = { POT, TREE }
        ACTION = BufferedAction(ThePlayer, TREE, ACTIONS.CHOP)
        UseRealPlayerController('host')
        ThePlayer.components.playercontroller.IsControlPressed = function() return false end
        ThePlayer.components.playercontroller.GetActionButtonAction = function() return ACTION end
        ThePlayer.components.playercontroller.HasAOETargeting = function() return false end
        ThePlayer.components.combat = { SetTarget = function() end }
        PX, PZ = 0, 0 PressKey(KEY_K) PressKey(KEY_G) PX = 3 RunPlayerTasks()
    ''')
    said = spoken(lua)
    assert "At Crock Pot. G again: Open." in said, said
    lua.execute("LOCO.calls = {} PressKey(KEY_G)")
    assert spoken(lua) == ["Open Crock Pot."]
    assert lua.eval("LOCO.calls[1][1] == 'PushAction' and LOCO.calls[1][2].action == ACTIONS.RUMMAGE and LOCO.calls[1][2].target == POT")
    lua.execute("UseRealPlayerController('no prediction') ThePlayer.components.playercontroller.IsControlPressed = function() return false end "
                "SERVER_CLICK = nil PressKey(KEY_G)")
    assert lua.eval("SERVER_CLICK.code == ACTIONS.RUMMAGE.code and SERVER_CLICK.target == POT")
    lua.execute("UseRealPlayerController('prediction') ThePlayer.components.playercontroller.IsControlPressed = function() return false end "
                "SERVER_CLICK = nil PressKey(KEY_G)")
    assert lua.eval("LOCO.calls[1][1] == 'PreviewAction' and LOCO.calls[1][2].action == ACTIONS.RUMMAGE")
    lua.execute("LOCO.calls[1][2].preview_cb()")
    assert lua.eval("SERVER_CLICK.code == ACTIONS.RUMMAGE.code and SERVER_CLICK.target == POT")
    lua.execute("ACTION = nil PX = 0 RunPlayerTasks(4)")
    spoken(lua)
    lua.execute("SLOTS[6] = nil WORLD_THINGS = SAVED_THINGS ThePlayer.components.inventory = nil "
                "UseRealPlayerController('host')")
    spoken(lua)


# The game's default keyboard keys (Options > Controls): moving W A S D, camera Q E, attack F,
# crafting C, map M, chat Y U, inspect yourself I (constants.lua: CONTROL_INSPECT_SELF "[I]"),
# pause server P. A mod key on one of these would do both things at once.
GAME_KEYS = set("WASDQEFCMYUIP")


# ---- The game's own menu screens ----

def real_menus(scripts: Path):
    """The game's real front end and screens, sitting at the menus rather than in a world."""
    lua = new_game(scripts)
    lua.execute((HERE / "fakemenus.lua").read_text(encoding="utf-8"))
    lua.execute(REAL_DATA)
    lua.execute("LoadMenus()")
    load_mod(lua)
    return lua


def heard(lua, code: str = "", frames: int = 3) -> str:
    """Runs some code (a key press, say) and returns what was said, joined up."""
    lua.execute(code)
    lua.execute(f"MenuFrames({frames})")
    lines = [line for line in spoken(lua) if "DSTDEBUG" not in line]
    errors = [line for line in lines if "error" in line and "[string" in line or "-error" in line]
    assert not errors, errors
    return " | ".join(line.lstrip("!").strip() for line in lines)


def tab_stops(lua) -> list[str]:
    """Everything Tab reaches, once round the screen."""
    stops = []
    for _ in range(80):
        stop = heard(lua, "PressKey(KEY_TAB)")
        if stops and stop == stops[0]:
            return stops
        stops.append(stop)
    raise AssertionError(f"Tab never came back round: {stops}")


def tab_to(lua, start: str) -> str:
    for _ in range(80):
        stop = heard(lua, "PressKey(KEY_TAB)")
        if stop.startswith(start):
            return stop
    raise AssertionError(f"Tab never reached {start}")


def arrow_to(lua, start: str, key: str = "KEY_DOWN") -> str:
    """Moves with an arrow key until it says something that starts this way."""
    for _ in range(80):
        said = heard(lua, f"PressKey({key})", 40)
        if said.startswith(start):
            return said
    raise AssertionError(f"{key} never reached {start}")


REAL_SCREENS = {
    # screen: (how it opens, things Tab must reach)
    "main menu": ('"screens/redux/multiplayermainscreen", nil, Profile, true, {}',
                  ["Browse Games", "Host Game", "Options", "Quit"]),
    "play style": ('"screens/redux/playstyleselectscreen", function() end', ["Endless", "Survival", "Relaxed", "Back"]),
    "caves": ('"screens/redux/caveselectscreen", function() end',
              ["Caves.", "No Caves.", "Remember my choice, not checked", "Back"]),
    "world setup": ('"screens/redux/servercreationscreen", STUB, 1', ["Alone", "Together", "Forest", "Generate World"]),
    "settings": ('"screens/redux/optionsscreen"',
                 ["Music Volume: ", "Auto-Pause: ", "Graphics", "Controls", "Back", "Apply"]),
    "browse games": ('"screens/redux/serverlistingscreen", STUB, {}, nil, nil, nil',
                     ["Search text box, empty", "Playstyle", "PvP: Any", "Join", "Back"]),
    "mods": ('"screens/redux/modsscreen"', ["Client Mods", "Server Mods", "Apply", "Back"]),
    "lobby": ('"screens/redux/lobbyscreen", Profile, function() end',
              ["Wilson, The Gentleman Scientist", "Chat text box, empty", "Disconnect"]),
}


def menu_tab_reaches_everything(lua) -> None:
    for name, (how, wanted) in REAL_SCREENS.items():
        opened = heard(lua, f"OpenMenu({how})", 4)
        assert " | " in opened, f"{name}: says its name, then what has focus: {opened!r}"
        stops = tab_stops(lua)
        everything = stops + [opened.split(" | ", 1)[1]]
        for start in wanted:
            assert any(stop.startswith(start) for stop in everything), f"{name}: Tab never reached {start!r}: {stops}"
        silent = [i for i, stop in enumerate(stops) if not stop.strip()]
        assert not silent, f"{name}: silent stops {silent}: {stops}"
        assert "Button without a name" not in stops, f"{name}: {stops}"
        print(f"      {name}: {len(stops)} stops")


def menu_focus_stays_where_you_put_it(lua) -> None:
    # The game follows the mouse from the start: every frame it puts focus on whatever's under it.
    for own_keys in ("false", "true"):  # whether the game itself also moves on these keys
        lua.execute(f"GAME_MENU_KEYS = {own_keys}")
        lua.execute("PRESSED = {}")
        opened = heard(lua, """
            OpenMenu("screens/redux/popupdialog", "Delete this world?", "This cannot be undone.", {
                { text = "Yes", cb = function() PRESSED[#PRESSED + 1] = "yes" end },
                { text = "No", cb = function() PRESSED[#PRESSED + 1] = "no" end } })
        """)
        assert "This cannot be undone" in opened and opened.endswith("Yes"), opened
        assert heard(lua, "PressKey(KEY_RIGHT)") == "No"
        assert heard(lua, "", 30) == "", "focus doesn't drift back"
        assert heard(lua, "PressKey(KEY_RIGHT)") == "No", "nothing further that way: says where you are"
        heard(lua, "PressKey(KEY_ENTER)")
        assert list(lua.globals().PRESSED.values()) == ["no"], "Enter presses what you heard, once"
    lua.execute("GAME_MENU_KEYS = false")


def menu_mouse_still_works(lua) -> None:
    heard(lua, """
        OpenMenu("screens/redux/popupdialog", "Delete this world?", "", {
            { text = "Yes", cb = function() end }, { text = "No", cb = function() end } })
    """)
    assert lua.eval("TheFrontEnd.tracking_mouse") is False
    heard(lua, "PressKey(KEY_TAB)")
    heard(lua, "TheFrontEnd:OnMouseMove(500, 500) TheFrontEnd:OnMouseMove(504, 503)")
    assert lua.eval("TheFrontEnd.tracking_mouse") is False, "a nudge isn't using the mouse"
    assert heard(lua, "PressKey(KEY_TAB)") == "Yes", "and doesn't lose your place"
    heard(lua, "TheFrontEnd:OnMouseMove(500, 500) TheFrontEnd:OnMouseMove(560, 570)")
    assert lua.eval("TheFrontEnd.tracking_mouse") is True, "moving the mouse hands focus back to it"
    heard(lua, "PressKey(KEY_TAB)")
    assert lua.eval("TheFrontEnd.tracking_mouse") is False, "and a menu key takes it again"


def menu_host_a_world(lua) -> None:
    how = REAL_SCREENS["main menu"][0]
    assert heard(lua, f"OpenMenu({how})", 4).startswith("Main menu | ")
    tab_to(lua, "Host Game")
    said = heard(lua, "PressKey(KEY_ENTER)", 25)
    assert said.startswith("Choose a play style | Survival"), said
    heard(lua, "PressKey(KEY_RIGHT)")
    said = heard(lua, "PressKey(KEY_ENTER)", 25)
    assert said.startswith("Caves or no caves | Caves"), said
    said = heard(lua, "PressKey(KEY_ENTER)", 25)
    assert said.startswith("World setup | "), said


def menu_typing_and_choosing(lua) -> None:
    # (Carries on from the world setup screen above.)
    tab_to(lua, "Together")
    heard(lua, "PressKey(KEY_ENTER)")
    assert tab_to(lua, "Name") == "Name text box, Tester's World"
    assert heard(lua, "PressKey(KEY_ENTER)") == "Name. Type, then press Enter. Now: Tester's World"
    assert heard(lua, 'TypeText("s")') == "s"
    assert heard(lua, 'TypeText(" ")') == "space"
    assert heard(lua, "PressKey(KEY_BACKSPACE)") == "deleted space"
    assert heard(lua, "PressKey(KEY_ENTER)") == "Name text box, Tester's Worlds"
    tab_to(lua, "Password")
    heard(lua, "PressKey(KEY_ENTER)")
    assert heard(lua, 'TypeText("q")') == "star", "never reads a password aloud"
    assert heard(lua, "PressKey(KEY_ENTER)") == "Password text box, filled in"
    assert tab_to(lua, "Players") == "Players: 6"
    assert heard(lua, "PressKey(KEY_LEFT)") == "5"
    tab_to(lua, "Forest")
    heard(lua, "PressKey(KEY_ENTER)")
    tab_to(lua, "World Settings")
    heard(lua, "PressKey(KEY_TAB)")
    heard(lua, "PressKey(KEY_TAB)")
    arrow_to(lua, "Spring")  # down goes line by line; Tab goes along the line
    assert tab_to(lua, "Summer").startswith("Summer: Default")


def menu_long_lists_say_each_line_once(lua) -> None:
    heard(lua, f"OpenMenu({REAL_SCREENS['world setup'][0]})", 4)
    tab_to(lua, "Forest")
    heard(lua, "PressKey(KEY_ENTER)")
    tab_to(lua, "World Settings")
    heard(lua, "PressKey(KEY_TAB)")
    heard(lua, "PressKey(KEY_TAB)")
    seen = []
    for _ in range(20):  # far enough that the list has to scroll
        said = heard(lua, "PressKey(KEY_DOWN)", 40)
        assert said and " | " not in said, f"one line per press: {said!r} after {seen[-3:]}"
        assert said not in seen, f"{said!r} again after {seen[-3:]}"
        seen.append(said)


def menu_goes_back_with_ctrl_tab(lua) -> None:
    # Shift+Tab opens Steam's overlay.
    heard(lua, f"OpenMenu({REAL_SCREENS['caves'][0]})", 4)
    there = [heard(lua, "PressKey(KEY_TAB)") for _ in range(3)]
    back = heard(lua, "KEYS_HELD[KEY_CTRL] = true PressKey(KEY_TAB) KEYS_HELD[KEY_CTRL] = nil")
    assert back == there[1], f"{there} then {back}"


def menu_saved_worlds(lua) -> None:
    lua.execute("""
        SAVED = { GetValidSlots = ShardSaveGameIndex.GetValidSlots, IsSlotEmpty = ShardSaveGameIndex.IsSlotEmpty,
            GetSlotServerData = ShardSaveGameIndex.GetSlotServerData }
        local names = { "First World", "Second World" }
        ShardSaveGameIndex.GetValidSlots = function() return { 1, 2 } end
        ShardSaveGameIndex.IsSlotEmpty = function(_, slot) return names[slot] == nil end
        ShardSaveGameIndex.GetSlotServerData = function(_, slot)
            return { name = names[slot], description = "", online_mode = true }
        end
    """)
    try:
        opened = heard(lua, 'OpenMenu("screens/redux/serverslotscreen", STUB)', 4)
        assert opened.startswith("Your worlds | First World"), opened
        assert opened.endswith("1 of 2"), opened
        stops = tab_stops(lua)
        assert "Manage World, First World" in [s.split(". ")[0] for s in stops], stops
        assert any(s.startswith("Create New World") for s in stops), stops
        tab_to(lua, "First World")
        said = heard(lua, "PressKey(KEY_DOWN)")
        assert said.startswith("Second World"), said
        assert heard(lua, "PressKey(KEY_RIGHT)").startswith("Manage World, Second World")
        said = heard(lua, "PressKey(KEY_LEFT)")
        assert said.startswith("Second World"), said
        lua.execute("OPENED = nil MENU.server_scroll_list:GetListWidgets()[2].onclick = function() OPENED = 'second' end")
        heard(lua, "PressKey(KEY_ENTER)")
        assert lua.eval("OPENED") == "second", "Enter opens the world you heard"
    finally:
        lua.execute("for name, fn in pairs(SAVED) do ShardSaveGameIndex[name] = fn end")


def menu_wardrobe_says_real_names(lua) -> None:
    lua.execute("""
        HAD_SKINS = TheInventory.HasSupportForOfflineSkins
        TheInventory.HasSupportForOfflineSkins = function() return true end
    """)
    try:
        heard(lua, f"OpenMenu({REAL_SCREENS['lobby'][0]})", 4)
        said = heard(lua, "PressKey(KEY_ENTER)", 6)
        assert said.startswith("Wardrobe | Wilson, the usual look"), said
        stops = tab_stops(lua)
        for name in ("Head and look", "Body", "Hands", "Legs", "Feet", "Go!"):
            assert any(s.startswith(name) for s in stops), f"{name}: {stops}"
        assert not [s for s in stops if s.startswith(("Button without", "wilson_", "empty"))], stops
        assert len(stops) < 25, "the outfits are one stop, not one each"
    finally:
        lua.execute("TheInventory.HasSupportForOfflineSkins = HAD_SKINS")


def menu_reads_the_news(lua) -> None:
    lua.execute("""
        HAD_NEWS = TheFrontEnd.MotdManager
        local function news(title, text, url)
            return { id = title, data = { title = title, text = text, link_url = url, no_image = true }, meta = {} }
        end
        local info = { a = news("Roadmap", "What's coming.", "https://a"), b = news("New skins", nil, "skins"),
            c = news("Discord", nil, "https://c"), d = news("Elsewhere", nil, "https://d") }
        TheFrontEnd.MotdManager = {
            GetMotd = function() return info, { "a", "b", "c", "d" } end,
            IsNewUpdateAvailable = function() return false end, IsLoadingMotdInfo = function() return false end,
            IsEnabled = function() return true end, MarkAsSeen = function() end,
            IsImageLoaded = function() return true end, AddOnMotdDownloadedCB = function() end,
        }
    """)
    try:
        heard(lua, """(function()
            local Screen = require "widgets/screen"
            local Panel = require "widgets/redux/mainmenu_motdpanel"
            MENU = Screen("NewsScreen")
            MENU.panel = MENU:AddChild(Panel({ font = BODYTEXTFONT, x = 0, y = 0, bg = false }))
            if MENU.panel.box_1_widget == nil then MENU.panel:OnMotdLoaded() end
            TheFrontEnd:PushScreen(MENU)
        end)()""", 4)
        stops = tab_stops(lua)
        for name in ("News, opens in your web browser: Roadmap: What's coming.", "News, opens the item shop: New skins",
                     "News 1 of 2: Roadmap", "News 2 of 2"):
            assert any(s.startswith(name) for s in stops), f"{name}: {stops}"
        tab_to(lua, "News 2 of 2")
        said = heard(lua, "PressKey(KEY_ENTER)")
        assert said == "News 2 of 2: Elsewhere, selected", said
    finally:
        lua.execute("TheFrontEnd.MotdManager = HAD_NEWS TheFrontEnd:PopScreen(MENU)")


def menu_choose_a_survivor(lua) -> None:
    how = REAL_SCREENS["lobby"][0]
    said = heard(lua, f"OpenMenu({how})", 4)
    assert said.startswith("Choose your survivor | Wilson, The Gentleman Scientist. Grows a magnificent beard"), said
    said = heard(lua, "PressKey(KEY_RIGHT)")
    assert said.startswith("Willow, The Firestarter. Has a fondness for fire"), said
    said = heard(lua, "PressKey(KEY_ENTER)", 4)
    assert said.startswith("Wardrobe | "), said
    assert tab_to(lua, "Go!") == "Go!"


def no_mod_key_is_a_game_key() -> str | None:
    import lupa.luajit21 as lupa_rt
    lua = lupa_rt.LuaRuntime()
    lua.execute((MOD.parent / "modinfo.lua").read_text(encoding="utf-8"))
    clashes = [f"{o.name}={o.default}" for o in lua.globals().configuration_options.values()
               if str(o.name).startswith("key_") and str(o.default) in GAME_KEYS]
    return ", ".join(clashes) or None


def main() -> None:
    scripts = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "game"
    lua = new_game(scripts)
    load_mod(lua)
    failed = 0
    for fn in TESTS:
        try:
            fn(lua)
            print(f"ok    {fn.__name__}")
        except Exception as exc:  # noqa: BLE001 - report every failure
            failed += 1
            print(f"FAIL  {fn.__name__}: {exc!r}"[:900])
    # Every ground type in the game's own tile list (tiledefs.lua) has a spoken area name, apart
    # from the event-only arenas.
    import re
    tiledefs = (scripts / "scripts" / "tiledefs.lua").read_text(encoding="utf-8")
    tiles = re.findall(r'TileManager\.AddTile\(\s*"([A-Z_0-9]+)",\s*TileRanges\.(LAND|NOISE)', tiledefs)
    area_block = MOD.read_text(encoding="utf-8").split("local AREA_NAMES = {", 1)[1].split("}", 1)[0]
    named = set(re.findall(r"([A-Z_0-9]+) = ", area_block))
    missing = [t for t, _ in tiles if t not in named and not t.startswith(("QUAGMIRE", "LAVAARENA"))]
    if missing:
        failed += 1
        print("FAIL  every_ground_type_has_a_name: " + ", ".join(missing))
    else:
        print(f"ok    every_ground_type_has_a_name ({len(tiles)} land tiles in the game)")
    sys.path.insert(0, str(HERE))
    from check_globals import globals_set, globals_read_outside_env
    stray = globals_set(MOD)
    outside = globals_read_outside_env(MOD, scripts)
    if outside:
        failed += 1
        print("FAIL  reads_only_the_mod_environment: " + outside.replace("\n", ", "))
    else:
        print("ok    reads_only_the_mod_environment")
    if stray:
        failed += 1
        print("FAIL  no_stray_globals: " + stray.replace("\n", ", "))
    else:
        print("ok    no_stray_globals")
    clashes = no_mod_key_is_a_game_key()
    if clashes:
        failed += 1
        print("FAIL  no_mod_key_is_a_game_key: " + clashes)
    else:
        print("ok    no_mod_key_is_a_game_key")
    real_tests = [real_recipes_read_with_spoken_names, real_actions_for_space_hint_and_walking,
                  real_placement_follows_the_games_rules, real_walking_with_the_games_player_controller,
                  real_area_names_from_the_games_tiles, real_chat_through_the_games_chat_history,
                  real_examine_like_alt_click, real_crock_pot, real_using_things_on_things]
    menu_tests = [menu_tab_reaches_everything, menu_focus_stays_where_you_put_it, menu_mouse_still_works,
                  menu_host_a_world, menu_typing_and_choosing,
                  menu_long_lists_say_each_line_once,
                  menu_goes_back_with_ctrl_tab, menu_saved_worlds, menu_wardrobe_says_real_names, menu_reads_the_news, menu_choose_a_survivor]
    total = len(TESTS) + len(real_tests) + len(menu_tests) + 4
    real, menus = real_game_data(scripts), real_menus(scripts)
    for fn in real_tests + menu_tests:
        try:
            fn(menus if fn in menu_tests else real)
            print(f"ok    {fn.__name__}")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"FAIL  {fn.__name__}: {exc!r}"[:900])
    print(f"\n{total - failed} of {total} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
