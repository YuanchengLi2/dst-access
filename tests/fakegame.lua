-- A fake Don't Starve Together for testing DST Access without the game.
--
-- The game's own widget scripts (widget, text, button, screen...) run unchanged on top of a
-- stand-in engine: entities that accept any call, and a TextWidget that remembers its string.
-- Everything the mod reads (the player, the world, the front end, keys, schedulers) is fake and
-- set up by each test.

SPOKEN = {}
local real_print = print
print = function(...)
    local parts = {}
    for i = 1, select("#", ...) do parts[#parts + 1] = tostring(select(i, ...)) end
    local line = table.concat(parts, "\t")
    if line:find("%[DSTACCESS%]") or line:find("%[DSTDEBUG%]") then SPOKEN[#SPOKEN + 1] = line end
end

-- Anything not set up below: callable, indexable, returns itself. Engine calls the tests don't
-- care about (SetPosition, SetScale...) just work.
local stub_mt = {}
stub_mt.__index = function(t, k) return t end
stub_mt.__call = function(t, ...) return t end
local function Stub() return setmetatable({}, stub_mt) end
STUB = Stub()

local function FakeTextWidget()
    local tw = setmetatable({ str = "" }, stub_mt)
    tw.SetString = function(self, s) self.str = s end
    tw.GetString = function(self) return self.str end
    tw.GetRegionSize = function() return 100, 20 end
    return tw
end

function CreateEntity()
    local inst = setmetatable({ components = setmetatable({}, { __index = function() return Stub() end }) }, stub_mt)
    inst.entity = setmetatable({}, stub_mt)
    inst.entity.AddTextWidget = function()
        inst.TextWidget = FakeTextWidget()
        return inst.TextWidget
    end
    inst.entity.AddImageWidget = function() inst.ImageWidget = Stub() return inst.ImageWidget end
    inst.entity.AddUITransform = function()
        local t = setmetatable({}, stub_mt)
        -- Remembers its position (a parent's offset isn't added: tests use flat layouts).
        t.x, t.y = 0, 0
        t.SetPosition = function(self, x, y) self.x, self.y = x or 0, y or 0 end
        t.GetWorldPosition = function(self) return self.x, self.y, 0 end
        t.GetLocalPosition = function(self) return self.x, self.y, 0 end
        t.GetScale = function() return 1, 1, 1 end
        t.GetRotation = function() return 0 end
        inst.UITransform = t
        return t
    end
    inst.DoPeriodicTask = function() return Stub() end
    -- Delayed calls happen right away: the tests don't wait.
    inst.DoTaskInTime = function(_, t, fn) if fn then fn(inst) end return Stub() end
    inst.DoStaticPeriodicTask = inst.DoPeriodicTask
    -- The UI clock: runs on the next TickUI(), like a later frame.
    inst.DoStaticTaskInTime = function(_, t, fn) LATER[#LATER + 1] = fn return Stub() end
    inst.ListenForEvent = function() end
    inst.Remove = function() end
    inst.IsValid = function() return true end
    return inst
end

-- What the widget scripts expect to exist.
TheSim = setmetatable({}, stub_mt)
TheInputProxy = Stub()
TheNet = Stub()
Profile = Stub()
TheFrontEnd = nil -- set below
ANCHOR_MIDDLE, ANCHOR_LEFT, ANCHOR_RIGHT, ANCHOR_TOP, ANCHOR_BOTTOM = 0, 1, 2, 3, 4
SCALEMODE_NONE, SCALEMODE_PROPORTIONAL = 0, 1
UICOLOURS = setmetatable({}, { __index = function() return { 1, 1, 1, 1 } end })
DEFAULTFONT, BUTTONFONT, NEWFONT, UIFONT, TITLEFONT, CHATFONT, BODYTEXTFONT, HEADERFONT =
    "f", "f", "f", "f", "f", "f", "f", "f"
MOVE_UP, MOVE_DOWN, MOVE_LEFT, MOVE_RIGHT = 1, 2, 3, 4
CONTROL_ACCEPT, CONTROL_CANCEL = 29, 30
KEY_H, KEY_J, KEY_K, KEY_L = 104, 106, 107, 108
KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_ENTER, KEY_ESCAPE = 273, 274, 276, 275, 13, 27
KEY_TAB, KEY_BACKSPACE, KEY_SHIFT = 9, 8, 402  -- (the game's values, from constants.lua)
for i = 1, 12 do _G["KEY_F" .. i] = 281 + i end
for c = string.byte("A"), string.byte("Z") do _G["KEY_" .. string.char(c)] = c + 32 end
EQUIPSLOTS = { HANDS = "hands", HEAD = "head", BODY = "body" }
TUNING = { WILSON_RUN_SPEED = 6 }
debugstack = function() return "" end
ValidateLineNumber = function() end  -- a check in the game's main.lua
-- Provided by the engine, not the scripts.
toarrayornil = function(...) if select("#", ...) == 0 then return nil end return { ... } end
ClickMouseoverSoundReduction = function() return nil end
IsConsole = function() return false end

-- Actions and the server.
ACTIONS = { WALKTO = { code = 1 } }
RPC = { LeftClick = 1 }
SENT_RPCS = {}
SendRPCToServer = function(...) SENT_RPCS[#SENT_RPCS + 1] = { ... } end
BufferedAction = function(doer, target, action, invobject, pos)
    return { doer = doer, target = target, action = action, pos = pos }
end
TheGameService = Stub()

-- Schedulers: the tests tick them by hand. The game clock (scheduler) stops while paused;
-- staticScheduler doesn't.
local function FakeScheduler()
    local s = { tasks = {} }
    function s:ExecutePeriodic(period, fn) self.tasks[#self.tasks + 1] = fn return Stub() end
    function s:ExecuteInTime(t, fn) LATER[#LATER + 1] = fn return Stub() end
    function s:Tick() for _, fn in ipairs(self.tasks) do fn() end end
    return s
end
scheduler = FakeScheduler()
staticScheduler = FakeScheduler()
GAME_PAUSED = false
LATER = {}
UI_NOW = 0
GetStaticTime = function() return UI_NOW end
function TickUI()
    UI_NOW = UI_NOW + 0.1
    local due = LATER
    LATER = {}
    for _, fn in ipairs(due) do fn() end
    staticScheduler:Tick()
    if not GAME_PAUSED then scheduler:Tick() end
end

-- Keys: TheInput is the game's own Input class (set up in run_tests.py), so key handlers and the
-- front end get each key in the game's order. Escape also sends the pause and cancel controls,
-- as the engine does.
CONTROL_PAUSE = 31
TheInputProxy.GetInputDeviceCount = function() return 1 end
IsNotConsole = function() return true end
-- GAME_MENU_KEYS: the game also handles arrows and Enter in menus itself (the engine's key
-- bindings decide that, so the tests try both). Worst case for doubling: its accept arrives just
-- before the raw key, its focus move just after.
local ARROW_DIRS = { [KEY_UP] = MOVE_UP, [KEY_DOWN] = MOVE_DOWN, [KEY_LEFT] = MOVE_LEFT, [KEY_RIGHT] = MOVE_RIGHT }
function PressKey(key)
    if GAME_MENU_KEYS and key == KEY_ENTER then TheFrontEnd:OnControl(CONTROL_ACCEPT, true) end
    TheInput:OnRawKey(key, true)
    if GAME_MENU_KEYS and ARROW_DIRS[key] then TheFrontEnd:OnFocusMove(ARROW_DIRS[key], true) end
    if key == KEY_ESCAPE then
        TheFrontEnd:OnControl(CONTROL_PAUSE, true)
        TheFrontEnd:OnControl(CONTROL_CANCEL, true)
    end
    if GAME_MENU_KEYS and key == KEY_ENTER then TheFrontEnd:OnControl(CONTROL_ACCEPT, false) end
    TheInput:OnRawKey(key, false)
    if key == KEY_ESCAPE then
        TheFrontEnd:OnControl(CONTROL_PAUSE, false)
        TheFrontEnd:OnControl(CONTROL_CANCEL, false)
    end
end

-- The front end: a stack of screens; the top one is active. A class, like the game's FrontEnd, so
-- the mod can watch its methods.
FrontEnd = {}
FrontEnd.__index = FrontEnd
TheFrontEnd = setmetatable({ screen = nil, stack = {} }, FrontEnd)
function FrontEnd:OnFocusMove(dir, down)
    local screen = self:GetActiveScreen()
    return screen ~= nil and screen:OnFocusMove(dir, down)
end
function TheFrontEnd:GetActiveScreen() return self.stack[#self.stack] or self.screen end
function TheFrontEnd:PushScreen(screen)
    self.stack[#self.stack + 1] = screen
    screen.focus = true
end
function FrontEnd:OnRawKey(key, down)
    local screen = self:GetActiveScreen()
    if screen then screen:OnRawKey(key, down) end
end
-- Typed text goes to the active screen, as the game's FrontEnd:OnTextInput does.
function FrontEnd:OnTextInput(text)
    local screen = self:GetActiveScreen()
    if screen and screen.OnTextInput then screen:OnTextInput(text) end
end
function TypeText(text)
    for ch in text:gmatch(".") do TheFrontEnd:OnTextInput(ch) end
end
-- Keys held down (Shift and the like), for TheInput:IsKeyDown.
KEYS_HELD = {}
function ShiftKey(key)
    KEYS_HELD[KEY_SHIFT] = true
    PressKey(key)
    KEYS_HELD[KEY_SHIFT] = nil
end
TheSim.IsKeyDown = function(_, key) return KEYS_HELD[key] == true end
function FrontEnd:OnControl(control, down)
    local screen = self:GetActiveScreen()
    return screen ~= nil and screen:OnControl(control, down)
end
function TheFrontEnd:PopScreen(screen)
    for i = #self.stack, 1, -1 do
        if screen == nil or self.stack[i] == screen then table.remove(self.stack, i) return end
    end
end
function TheFrontEnd:GetFocusWidget() return self.screen and self.screen:GetDeepestFocus() end
function TheFrontEnd:GetFadeLevel() return 0 end
function TheFrontEnd:GetSound() return STUB end
-- Any other method is a stub. Fields the game leaves empty stay empty (textProcessorWidget is set
-- only while a text box is being typed in).
local EMPTY_FIELDS = { textProcessorWidget = true, forceProcessText = true }
setmetatable(FrontEnd, { __index = function(_, key)
    if EMPTY_FIELDS[key] then return nil end
    return function() return STUB end
end })
function ShowScreen(screen)
    TheFrontEnd.screen = screen
    screen.focus = true
    if screen.default_focus then screen.default_focus:SetFocus() end
end
