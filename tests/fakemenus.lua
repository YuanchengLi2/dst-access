-- What the game's real menu screens need on top of fakegame.lua: the game's own FrontEnd, and
-- engine answers with real values (sizes, settings, an empty server list) where a screen does
-- sums with them.

-- A widget's place on screen adds up through its parents, as the engine's does.
do
    local make = CreateEntity
    function CreateEntity(...)
        local inst = make(...)
        rawset(inst.entity, "_inst", inst)
        inst.entity.SetParent = function(_, p) rawset(inst, "_parent", p and rawget(p, "_inst")) end
        local add = inst.entity.AddUITransform
        inst.entity.AddUITransform = function(...)
            local u = add(...)
            u.GetWorldPosition = function(self)
                local x, y, p = self.x, self.y, rawget(inst, "_parent")
                while p do
                    local pt = rawget(p, "UITransform")
                    if pt then x, y = x + pt.x, y + pt.y end
                    p = rawget(p, "_parent")
                end
                return x, y, 0
            end
            return u
        end
        inst.entity.AddImageWidget = function()
            local iw = setmetatable({ w = 100, h = 40 }, getmetatable(STUB))
            iw.GetSize = function(self) return self.w, self.h end
            iw.SetSize = function(self, w, h) if type(w) == "number" then self.w, self.h = w, h or w end end
            inst.ImageWidget = iw
            return iw
        end
        inst.entity.AddTextEditWidget = function()
            inst.TextEditWidget = setmetatable({}, getmetatable(STUB))
            inst.TextEditWidget.GetString = function() return inst.TextWidget and inst.TextWidget:GetString() or "" end
            if inst.TextWidget then
                inst.TextWidget.GetCursorPoint = function() return 0, 0 end
                inst.TextWidget.GetCursorAtLocalPoint = function() return 0 end
            end
            inst.TextEditWidget.GetEditCursorPos = function(self) return #self:GetString() end
            inst.TextEditWidget.OnTextInput = function(self, t) self:SetString(self:GetString() .. t) end
            inst.TextEditWidget.OnKeyDown = function(self, k)
                if k == KEY_BACKSPACE then self:SetString(self:GetString():sub(1, -2)) end
            end
            inst.TextEditWidget.SetString = function(_, s) if inst.TextWidget then inst.TextWidget:SetString(s) end end
            return inst.TextEditWidget
        end
        -- A delayed call runs on the next frame, as in the game (screens rely on it).
        inst.DoTaskInTime = function(_, t, fn, ...)
            local args = { n = select("#", ...), ... }
            LATER[#LATER + 1] = function() if fn then fn(inst, unpack(args, 1, args.n)) end end
            return STUB
        end
        inst.DoStaticTaskInTime = inst.DoTaskInTime
        return inst
    end
    -- Tasks get the extra values they were given.
    function staticScheduler:ExecutePeriodic(period, fn, limit, delay, id, ...)
        local args = { n = select("#", ...), ... }
        self.tasks[#self.tasks + 1] = function() fn(unpack(args, 1, args.n)) end
        return STUB
    end
    scheduler.ExecutePeriodic = staticScheduler.ExecutePeriodic
end

local function no() return false end
local function yes() return true end
local function none() return nil end
local function empty() return {} end
local function answers(with, default)
    return setmetatable(with, { __index = function() return default or empty end })
end

TheSim.GetScreenSize = function() return 1920, 1080 end
TheSim.GetWindowSize = function() return 1920, 1080 end
TheSim.GetPosition = function() return 0, 0 end
TheSim.GetEntitiesAtScreenPoint = function() return unpack(UNDER_MOUSE or {}) end
-- No key or stick is held down unless a test says so.
TheSim.GetDigitalControl, TheSim.GetAnalogControl = no, function() return 0 end
TheSim.FeedbackEnabled = no
TheSim.IsNetbookMode = no
TheSim.GetSteamAppID = function() return 322330 end
TheInputProxy.IsAnyControllerActive = no
TheInputProxy.IsAnyControllerConnected = no
TheInputProxy.IsAnyInputDeviceConnected = yes
TheInputProxy.GetLastActiveControllerIndex = function() return 0 end
TheInputProxy.GetLocalizedControl = function() return 0, 0, 0, 0, 0 end
TheInputProxy.GetInputDeviceName = function() return "" end
TheInputProxy.GetInputDeviceType = function() return 0 end
RegisterFriendsManager = function() end
JapaneseOnPS4, IsSteamDeck, IsDLCInstalled = no, no, no
InGamePlay = function() return false end
SetPause = function() end
TheItems = answers({ IsBarterQueueEnabled = no }, no)
ModManager = answers({ mods = {}, modnames = {}, enabledmods = {}, currentlyloadingmod = nil })
do local known = { currentlyloadingmod = true }
    getmetatable(ModManager).__index = function(_, k) if known[k] then return nil end return empty end end
KnownModIndex = answers({ savedata = { known_mods = {} }, IsModEnabled = no })
SetAutopaused, SetCraftingAutopaused, SetConsoleAutopaused = no, no, no
TheMixer = answers({ GetLevel = function() return 1 end }, no)
Settings = { match_results = {} }
GetPlayerClientTable = empty
DoAutopause = function() end
SavePersistentString = function(_, _, _, done) if done then done(true) end end
GetInventoryItemAtlas = function() return "images/inventoryimages.xml" end
PostProcessor = STUB
CanDownloadWorkshopMods = yes
IsInFrontEnd = yes
string.utf8len = string.len
string.utf8sub = string.sub
string.utf8upper, string.utf8lower = string.upper, string.lower
TheSystemService = answers({ GetSaveIsEnabled = yes }, no)
ShardGameIndex = answers({}, none)
ShardSaveGameIndex = answers({ slots = {}, slot_cache = {},
    GetValidSlots = empty, IsSlotEmpty = yes, GetNextNewSlot = function() return 1 end }, none)
TheNet.GetIsServer, TheNet.GetIsClient, TheNet.IsDedicated, TheNet.IsOnlineMode = no, no, no, no
TheNet.GetServerGameMode = function() return "survival" end
TheNet.GetDefaultServerName = function() return "Tester's World" end
TheNet.GetDefaultServerDescription = function() return "" end
TheNet.GetDefaultServerPassword = function() return "" end
TheNet.GetDefaultServerIntention, TheNet.GetDefaultClanID = none, none
TheNet.GetDefaultGameMode = function() return "survival" end
TheNet.GetDefaultMaxPlayers = function() return 6 end
TheNet.GetLocalUserName = function() return "Tester" end
TheNet.GetUserID = function() return "KU_test" end
TheNet.GetClientTable, TheNet.GetServerListings, TheNet.GetServerListingsReadDirty = empty, empty, no
TheNet.GetServerListingFromActualIndex, TheNet.GetServerListing = none, none
TheNet.IsVoiceActive, TheNet.IsNetIDPlatformValid = no, no

TheNet.GetServerMaxPlayers = function() return 6 end
TheNet.GetServerName = function() return "Tester's World" end
Print, VERBOSITY = function() end, { DEBUG = 1, INFO = 2, WARNING = 3, ERROR = 4 }
IsWin32, IsLinux, IsSteam, IsRail = yes, no, yes, no
ForEachWorldStateTagObject = function() end
TheGenericKV = answers({}, none)
ShardSaveGameIndex.GetSlotCharacterAtlas, ShardSaveGameIndex.GetSlotServerData = none, empty
ShardSaveGameIndex.GetSlotGenOptions, ShardSaveGameIndex.GetSlotEnabledServerMods = empty, empty

TheSim.GetTick = function() return 0 end
FRAMES = 1 / 30
stringidsorter = function(a, b) return tostring(a) < tostring(b) end
AXISALIGNMENT_VALUES = AXISALIGNMENT_VALUES or { { text = "1", data = 1 } }
local graphics = answers({
    GetNumDisplays = function() return 1 end, GetFullscreenDisplayID = function() return 0 end,
    GetDisplayMode = function() return 1920, 1080, 60 end, GetDisplayModeIdx = function() return 0 end,
    GetCurrentDisplayModeID = function() return 0 end, GetNumDisplayModes = function() return 1 end,
    GetNumRefreshRates = function() return 1 end, GetRefreshRate = function() return 60 end,
    GetFullscreenDisplayRefreshRate = function() return 60 end, GetRefreshRateIdx = function() return 0 end,
}, no)

-- The game's own files the screens use, loaded after the constants.
function LoadMenus()
    -- Nobody owns any skins.
    TheInventory = answers({ GetFullInventory = empty, GetUnopenedItems = empty, GetClientOwnedItems = empty,
        GetWXPLevel = function() return 0 end, GetCurrencyAmount = function() return 0 end }, no)
    require "mathutil"
    json = require "json"
    LOC = require "languages/loc"
    require "gamemodes"
    require "dumper"
    require "dlcsupport"
    TheSkillTree = require("skilltreedata")()
    require "consolescreensettings"
    ConsoleScreenSettings = ConsoleScreenSettings()
    require "components/skinner"
    SetSkinsOnAnim = function() end
    -- Every outfit the wardrobe can show.
    require "clothing"
    require "beefalo_clothing"
    require "misc_items"
    require "prefabs"
    require "prefabskin"
    Prefabs = Prefabs or {}
    for _, skin in ipairs({ assert(loadfile(package.searchpath
        and package.searchpath("prefabs/skinprefabs", package.path) or "prefabs/skinprefabs.lua"))() }) do
        Prefabs[skin.name] = skin
    end
    -- (The menu cat wanders about on random numbers and animation state.)
    require("widgets/kitcoonpuppet").DoIntention = function() end
    local PlayerProfile = require "playerprofile"
    Profile = PlayerProfile()
    USE_SETTINGS_FILE = false
    TheSim.GetSetting = none
    Profile:SetValue("craftingmenusensitivity", 12)
    Profile:SetValue("inventorysensitivity", 16)
    Profile:SetValue("minimapzoomcursor", true)
    require "map/levels"
    require "custompresets"
    CustomPresetManager = CustomPresets()
    local ServerPreferences_ = require "serverpreferences"
    ServerPreferences = type(ServerPreferences_) == "table" and ServerPreferences_() or answers({}, no)
    require "frontend"
    FrontEnd.GetGraphicsOptions = function() return graphics end
    TheInput = Input()  -- (the front end listens to keys itself)
    TheFrontEnd = FrontEnd("")
    function TheFrontEnd:GetFadeLevel() return self.alpha end
end

-- Opens one of the game's screens on its own, as if everything before it had been closed.
function OpenMenu(path, ...)
    while #TheFrontEnd.screenstack > 0 do TheFrontEnd:PopScreen() end
    LATER, SPOKEN = {}, {}
    TheFrontEnd.alpha, TheFrontEnd.tracking_mouse = 0, true  -- (the game starts out following the mouse)
    MENU = require(path)(...)
    TheFrontEnd:PushScreen(MENU)
end

-- A tenth of a second of menus: the game's own front end, then the mod.
function MenuFrames(count)
    for _ = 1, count or 3 do
        TheFrontEnd:Update(0.1)
        TickUI()
    end
end
