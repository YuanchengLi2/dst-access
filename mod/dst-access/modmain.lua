-- DST Access: makes Don't Starve Together playable with a screen reader.
--
-- DST hides Lua's io library from mods, so the mod can't talk to a screen reader
-- directly. Instead it prints lines tagged [DSTACCESS] into client_log.txt, and the
-- DST Access speaker app watches that log and speaks them.
--   "[DSTACCESS]!" = interrupt whatever is being said (urgent things, menu focus)
--   "[DSTACCESS] " = queue after what's being said
--
-- See DESIGN.md for what this version covers and what comes next.

local G = GLOBAL
-- A mod's environment has only a few of Lua's basics (mods.lua CreateEnvironment); the rest
-- come from the game's globals. tests/check_globals.py fails on any other name read directly.
local tonumber, pcall, rawget, os = G.tonumber, G.pcall, G.rawget, G.os
local TAG = "[DSTACCESS]"

------------------------------------------------------------------------------
-- Speaking
------------------------------------------------------------------------------

local function Speak(text, interrupt)
    if text == nil then return end
    text = tostring(text):gsub("[\r\n]+", " "):gsub("%s+", " ")
    if text == "" or text == " " then return end
    G.print(TAG .. (interrupt and "!" or " ") .. text)
end

-- Run a function and swallow any error, so a game update that renames something
-- makes the mod go quiet instead of crashing the game.
local function Try(fn, ...)
    local ok, result = G.pcall(fn, ...)
    if ok then return result end
    G.print(TAG .. "-error " .. tostring(result))
    return nil
end

local function Round(n)
    return math.floor(n + 0.5)
end

------------------------------------------------------------------------------
-- Settings
------------------------------------------------------------------------------

local function KeyFromConfig(name, fallback)
    local value = GetModConfigData(name) or fallback
    return G["KEY_" .. value] or G["KEY_" .. fallback]
end

-- The key's letter as set, for saying "press R".
local function KeyName(name, fallback)
    local value = GetModConfigData(name) or fallback
    return G["KEY_" .. value] and value or fallback
end

local KEY_STATUS = KeyFromConfig("key_status", "H")
local KEY_INVENTORY = KeyFromConfig("key_inventory", "J")
local KEY_SCAN = KeyFromConfig("key_scan", "K")
local KEY_TIME = KeyFromConfig("key_time", "L")
local KEY_NEXT = KeyFromConfig("key_next", "N")
local KEY_PREV = KeyFromConfig("key_prev", "B")
local KEY_GO = KeyFromConfig("key_go", "G")
-- Not C: that opens the game's own crafting menu.
local KEY_CRAFT = KeyFromConfig("key_craft", "R")
local KEY_DANGER = KeyFromConfig("key_danger", "T")
local KEY_MARK = KeyFromConfig("key_mark", "X")
local KEY_PLACES = KeyFromConfig("key_places", "Z")
local DANGER_ALERTS = GetModConfigData("danger_alerts") ~= false
local KEY_EXAMINE = KeyFromConfig("key_examine", "V")
local KEY_CONTAINER = KeyFromConfig("key_container", "O")
-- Every letter is taken (13 by the game, 13 here: the game uses I to inspect yourself and P to
-- pause the server), so two features share keys with Shift: Shift+K players, Shift+V use on.
local CHAT = GetModConfigData("chat") ~= false
local OTHERS_SPEECH = GetModConfigData("others_speech") == true
local INVENTORY_NEWS = GetModConfigData("inventory_news") ~= false
local MENU_KEYS = GetModConfigData("menu_keys") ~= false
local WARNINGS = GetModConfigData("warnings") ~= false
local ACTION_HINTS = GetModConfigData("action_hints") ~= false

------------------------------------------------------------------------------
-- Where things are
------------------------------------------------------------------------------

local DIRECTIONS = { "right", "up right", "up", "up left", "left", "down left", "down", "down right" }

-- Direction on screen (the same "up" that the W key walks toward), worked out from
-- screen positions so it stays right however the camera is turned.
local function DirectionToPoint(x, y, z)
    local player = G.ThePlayer
    local px, py = G.TheSim:GetScreenPos(player.Transform:GetWorldPosition())
    local ex, ey = G.TheSim:GetScreenPos(x, y, z)
    local dx, dy = ex - px, ey - py
    if math.abs(dx) < 2 and math.abs(dy) < 2 then return "right here" end
    local angle = math.deg(math.atan2(dy, dx)) % 360
    return DIRECTIONS[math.floor((angle + 22.5) / 45) % 8 + 1]
end

local function DirectionTo(ent)
    return DirectionToPoint(ent.Transform:GetWorldPosition())
end

local function DistanceTo(ent)
    local x1, _, z1 = G.ThePlayer.Transform:GetWorldPosition()
    local x2, _, z2 = ent.Transform:GetWorldPosition()
    return math.sqrt((x2 - x1) ^ 2 + (z2 - z1) ^ 2)
end

-- Distance as walking time, which is easier to picture than game units.
local function WalkTime(dist)
    local speed = (G.TUNING and G.TUNING.WILSON_RUN_SPEED) or 6
    local seconds = dist / speed
    if seconds < 0.75 then return "close" end
    local rounded = Round(seconds)
    return rounded .. (rounded == 1 and " second" or " seconds")
end

local function NameOf(ent)
    local name = ent.GetDisplayName and ent:GetDisplayName() or nil
    if name == nil or name == "" or name == "MISSING NAME" then
        name = ent.prefab
    end
    return name
end

------------------------------------------------------------------------------
-- What the keys say
------------------------------------------------------------------------------

local function Meter(replica, label)
    if replica == nil then return nil end
    return label .. " " .. Round(replica:GetCurrent()) .. " of " .. Round(replica:Max())
end

local function Temperature()
    local player = G.ThePlayer
    local t = player.GetTemperature and player:GetTemperature()
    return type(t) == "number" and t or nil
end

local AREA_NAMES = {
    GRASS = "Grassland", FOREST = "Forest", ROCKY = "Rocky land", MARSH = "Marsh",
    SAVANNA = "Savanna", DIRT = "Bare dirt", DESERT_DIRT = "Desert", DECIDUOUS = "Birch forest",
    ROAD = "Road", CHECKER = "Checkered floor", CARPET = "Carpet", WOODFLOOR = "Wooden floor",
    CAVE = "Cave floor", FUNGUS = "Blue mushroom forest", FUNGUSRED = "Red mushroom forest",
    FUNGUSGREEN = "Green mushroom forest", SINKHOLE = "Sinkhole", UNDERROCK = "Rocky cave",
    MUD = "Mud", BRICK = "Ruins", TILES = "Ruins", TRIM = "Ruins", BRICK_GLOW = "Ruins",
    TILES_GLOW = "Ruins", TRIM_GLOW = "Ruins", PEBBLEBEACH = "Pebble beach", SHELLBEACH = "Shell beach",
    METEOR = "Lunar island", METEORMINE_NOISE = "Lunar island", METEORCOAST_NOISE = "Lunar island",
    MONKEY_GROUND = "Moon Quay", MONKEY_DOCK = "Dock", ARCHIVE = "Archive", LUNAR_MARSH = "Lunar marsh",
    SHADOW_MARSH = "Shadow marsh", FUNGUSMOON = "Moon mushroom forest", FUNGUSMOON_NOISE = "Moon mushroom forest",
    VENT = "Vents", VENT_NOISE = "Vents", VAULT = "Vault", VAULT_CLEAN = "Vault", OCEAN_ICE = "Sea ice",
    CHARLIE_VINE = "Vines", ROPE_BRIDGE = "Rope bridge", WAGSTAFF_FLOOR = "Metal floor", SCALE = "Scaled floor",
    COTL_BRICK = "Brick floor", COTL_GOLD = "Gold floor", MOSAIC_GREY = "Mosaic floor", MOSAIC_RED = "Mosaic floor",
    MOSAIC_BLUE = "Mosaic floor", CARPET2 = "Carpet", BEARD_RUG = "Beard rug", FARMING_SOIL = "Farm soil",
    RIFT_MOON = "Lunar rift", DIRT_NOISE = "Bare dirt", GROUND_NOISE = "Ground", CAVE_NOISE = "Cave floor",
    FUNGUS_NOISE = "Blue mushroom forest", ABYSS_NOISE = "Cave edge",
}

local function AreaName()
    local world = G.TheWorld
    if world == nil or world.Map == nil or world.Map.GetTileAtPoint == nil then return nil end
    local tile = world.Map:GetTileAtPoint(G.ThePlayer.Transform:GetWorldPosition())
    local code = G.INVERTED_WORLD_TILES and G.INVERTED_WORLD_TILES[tile]
    if code == nil or code == "INVALID" or code == "IMPASSABLE" then return nil end
    if AREA_NAMES[code] then return AREA_NAMES[code] end
    if code:find("^OCEAN") then return "Ocean" end
    return (code:sub(1, 1) .. code:sub(2):lower():gsub("_", " "))
end

local function SayStatus()
    -- A ghost still has numbers, but they mean nothing until you're back.
    if G.ThePlayer:HasTag("playerghost") then
        Speak("You're a ghost. To come back, haunt a Touch Stone or a Meat Effigy.", true)
        return
    end
    local r = G.ThePlayer.replica
    local parts = {}
    for _, m in ipairs({ { r.health, "Health" }, { r.hunger, "Hunger" }, { r.sanity, "Sanity" } }) do
        local part = Try(Meter, m[1], m[2])
        if part then parts[#parts + 1] = part end
    end
    local t = Temperature()
    if t then parts[#parts + 1] = "Temperature " .. Round(t) end
    Speak(table.concat(parts, ". "), true)
end

local PHASES = { day = "Day", dusk = "Dusk", night = "Night" }

local function SayTime()
    local state = G.TheWorld.state
    local text = "Day " .. (state.cycles + 1) .. ", " .. string.lower(PHASES[state.phase] or tostring(state.phase))
    if state.season then
        text = text .. ". " .. state.season:gsub("^%l", string.upper)
        if state.remainingdaysinseason then
            local days = Round(state.remainingdaysinseason)
            text = text .. ", " .. days .. (days == 1 and " day left" or " days left")
        end
    end
    local where = AreaName()
    if where then text = text .. ". " .. where end
    Speak(text, true)
end

local function ItemText(item)
    local text = NameOf(item)
    local stack = item.replica and item.replica.stackable
    if stack then
        local count = stack:StackSize()
        if count and count > 1 then text = count .. " " .. text end
    end
    return text
end

local function SayInventory()
    local inv = G.ThePlayer.replica.inventory
    if inv == nil then return end
    local parts = {}

    local active = inv:GetActiveItem()
    if active then parts[#parts + 1] = "On the mouse pointer: " .. ItemText(active) end

    local slots = G.EQUIPSLOTS or {}
    for _, slot in ipairs({ slots.HANDS, slots.HEAD, slots.BODY }) do
        local item = slot and inv:GetEquippedItem(slot)
        if item then parts[#parts + 1] = (slot == slots.HANDS and "Holding " or "Wearing ") .. ItemText(item) end
    end

    local carried = {}
    for i = 1, inv:GetNumSlots() do
        local item = inv:GetItemInSlot(i)
        if item then carried[#carried + 1] = "Slot " .. i .. ": " .. ItemText(item) end
    end
    if #carried == 0 then
        parts[#parts + 1] = "Inventory empty"
    else
        parts[#parts + 1] = table.concat(carried, ". ")
    end
    Speak(table.concat(parts, ". "), true)
end

local SCAN_RADIUS = 20
local SCAN_LIMIT = 6
local SCAN_SKIP_TAGS = { "INLIMBO", "FX", "NOCLICK", "DECOR", "CLASSIFIED", "NOBLOCK_SCAN" }

-- The last scan, for N / B (move through it) and G (walk to the chosen thing).
local scan = { items = {}, index = 0 }
local chosen = "thing"  -- what G walks to: the last "thing" from the scan, or the last saved "place"

local function Describe(info)
    local label = info.count > 1 and (info.name .. ", " .. info.count .. " of them") or info.name
    return label .. ", " .. DirectionTo(info.ent) .. ", " .. WalkTime(DistanceTo(info.ent))
end

local function SayNearby()
    local player = G.ThePlayer
    local x, y, z = player.Transform:GetWorldPosition()
    local ents = G.TheSim:FindEntities(x, y, z, SCAN_RADIUS, nil, SCAN_SKIP_TAGS)

    -- Nearest of each kind of thing, so ten grass tufts become one "Grass".
    local nearest, order = {}, {}
    for _, ent in ipairs(ents) do
        if ent ~= player and ent.Transform and ent:IsValid() then
            local name = NameOf(ent)
            if name then
                local dist = DistanceTo(ent)
                local seen = nearest[name]
                if seen == nil then
                    nearest[name] = { ent = ent, dist = dist, count = 1 }
                    order[#order + 1] = name
                else
                    seen.count = seen.count + 1
                    if dist < seen.dist then seen.ent, seen.dist = ent, dist end
                end
            end
        end
    end

    table.sort(order, function(a, b) return nearest[a].dist < nearest[b].dist end)

    scan.items, scan.index = {}, 0
    chosen = "thing"
    for _, name in ipairs(order) do
        local info = nearest[name]
        scan.items[#scan.items + 1] = { name = name, ent = info.ent, count = info.count }
    end
    if #order == 0 then
        Speak("Nothing nearby", true)
        return
    end
    scan.index = 1
    local parts = {}
    for i = 1, math.min(#scan.items, SCAN_LIMIT) do
        parts[#parts + 1] = Describe(scan.items[i])
    end
    Speak(table.concat(parts, ". "), true)
end

------------------------------------------------------------------------------
-- Walking to things (N / B choose from the last scan, G goes there)
------------------------------------------------------------------------------

local function SayScanStep(step)
    if #scan.items == 0 then
        Speak("Nothing chosen. Press K to scan first.", true)
        return
    end
    local i = scan.index + step
    -- Stop at the ends of the list and say the end item again, like a screen reader does.
    if i < 1 then i = 1 elseif i > #scan.items then i = #scan.items end
    scan.index = i
    chosen = "thing"
    local info = scan.items[i]
    if not (info.ent.IsValid and info.ent:IsValid()) then
        Speak(i .. " of " .. #scan.items .. ": " .. info.name .. ", gone", true)
        return
    end
    Speak(i .. " of " .. #scan.items .. ": " .. Describe(info), true)
end

local function Radius(ent)
    local r = ent.GetPhysicsRadius and ent:GetPhysicsRadius(0)
    return type(r) == "number" and r or 0
end

-- Do an action the way a mouse click does, in each of the three ways a game can run.
-- controlmods: the modifier keys the click carries (1 = the examine modifier, like Alt-click).
local function Click(act, x, z, controlmods)
    local pc = G.ThePlayer.components and G.ThePlayer.components.playercontroller
    if pc == nil then return false end
    local action, target = act.action, act.target
    if pc.ismastersim then
        -- Your own world: the game does it directly.
        pc:DoAction(act)
    elseif pc.locomotor == nil then
        -- Someone else's server, movement prediction off: ask the server, as a click does.
        G.SendRPCToServer(G.RPC.LeftClick, action.code, x, z, target, nil, controlmods, action.canforce, action.mod_name)
        -- Then let go, as releasing the mouse does (OnLeftUp: RemoteStopControl). Otherwise the
        -- server goes on thinking the button is held.
        G.SendRPCToServer(G.RPC.StopControl, G.CONTROL_PRIMARY)
    else
        -- Movement prediction on: you act locally and the game keeps the server in step. A walk
        -- needs nothing more; anything else tells the server once it starts, as a click does.
        if action ~= G.ACTIONS.WALKTO then
            act.preview_cb = function()
                G.SendRPCToServer(G.RPC.LeftClick, action.code, x, z, target, true, controlmods, nil, action.mod_name)
            end
        end
        pc:DoAction(act)
    end
    return true
end

local function ClickAction(action, target, x, z, controlmods)
    return Click(G.BufferedAction(G.ThePlayer, target, action, nil, G.Vector3(x, 0, z)), x, z, controlmods)
end

-- What a left click on something would do right now, by the game's own rules: open it, pick it,
-- chop it with the axe you hold, attack it. nil when that's only walking there or looking at it.
local function LeftClickOn(ent)
    local picker = G.ThePlayer.components and G.ThePlayer.components.playeractionpicker
    if picker == nil then return nil end
    local x, _, z = ent.Transform:GetWorldPosition()
    local act = picker:GetLeftClickActions(G.Vector3(x, 0, z), ent)[1]
    if act == nil or act.action == G.ACTIONS.WALKTO or act.action == G.ACTIONS.LOOKAT then return nil end
    local verb = act:GetActionString()
    if verb == nil or verb == "" then return nil end
    return act, verb
end

-- The thing the action key (Space) would act on.
local function ActionKeyTarget()
    local pc = G.ThePlayer.components and G.ThePlayer.components.playercontroller
    local act = pc and pc.GetActionButtonAction and pc:GetActionButtonAction()
    return act and act.target
end

-- Ask the game to walk to a point, the same way a mouse click on the ground does.
local function WalkToPoint(x, z)
    return ClickAction(G.ACTIONS.WALKTO, nil, x, z)
end

-- Small things several parts share: said_attack (the attack key was explained), hit_at and made_at
-- (when you were last hit, and last made something), gone (see CheckInventory).
local extra = { hit_at = -100, made_at = -100, gone = {} }

local walk = nil  -- the trip in progress, see Walk()
local now = 0     -- seconds, counted by the watch task
local STUCK_SECONDS = 2.5  -- not moving this long while walking somewhere means you've stopped

local function PlayerXZ()
    local x, _, z = G.ThePlayer.Transform:GetWorldPosition()
    return x, z
end

local function Dist(x1, z1, x2, z2)
    return math.sqrt((x2 - x1) ^ 2 + (z2 - z1) ^ 2)
end

-- Long trips go in legs: the server only accepts a walk request within 64 units, and shorter legs
-- get around things better.
local LEG = 40

local function StartLeg()
    local x, z = walk.target.pos()
    local px, pz = PlayerXZ()
    local dist = Dist(px, pz, x, z)
    local tx, tz
    if dist - walk.target.back > LEG then
        tx, tz = px + (x - px) * LEG / dist, pz + (z - pz) * LEG / dist
        walk.waypoint = true
    else
        local back = walk.target.back / dist
        tx, tz = x - (x - px) * back, z - (z - pz) * back
        walk.waypoint = false
    end
    walk.tx, walk.tz = tx, tz
    walk.moved_x, walk.moved_z, walk.moved_at = px, pz, now  -- where and when you last moved
    return WalkToPoint(tx, tz)
end

-- target = { name, pos() -> x, z (nil when gone), back (stop this far short), arrive (close
-- enough), describe() -> "Evergreen, up right, 2 seconds" }
local function Walk(target)
    local x, z = target.pos()
    if x == nil then
        Speak(target.name .. " is gone. Press " .. KeyName("key_scan", "K") .. " to scan again.", true)
        return
    end
    local px, pz = PlayerXZ()
    local dist = Dist(px, pz, x, z)
    if dist <= target.arrive then
        if not (target.use and target.use()) then Speak("Already at " .. target.name, true) end
        return
    end
    walk = { target = target }
    if not StartLeg() then walk = nil return end
    Speak("Walking to " .. target.name .. ", " .. WalkTime(dist), true)
end

local function CheckWalk()
    if walk == nil then return end
    local target = walk.target
    local x, z = target.pos()
    local px, pz = PlayerXZ()
    if x == nil then
        walk = nil
        Speak(target.name .. " is gone.", true)
    elseif Dist(px, pz, x, z) <= target.arrive then
        walk = nil
        local hint = target.hint and Try(target.hint)
        Speak("At " .. target.name .. "." .. (hint and (" " .. hint) or ""), true)
    elseif walk.waypoint and Dist(px, pz, walk.tx, walk.tz) <= 2 then
        StartLeg()
    else
        if Dist(px, pz, walk.moved_x, walk.moved_z) > 0.3 then
            walk.moved_x, walk.moved_z, walk.moved_at = px, pz, now
        end
        -- Blocked (a wall, water, something in the way) or interrupted: said within seconds.
        -- Still moving, however slowly or roundabout, is still walking.
        if now - walk.moved_at > STUCK_SECONDS then
            walk = nil
            Speak("Stopped. " .. target.describe(), true)
        end
    end
end

local function ThingTarget(info)
    local ent = info.ent
    local function alive() return ent.IsValid and ent:IsValid() end
    return {
        name = info.name,
        pos = function()
            if not alive() then return nil end
            local x, _, z = ent.Transform:GetWorldPosition()
            return x, z
        end,
        back = Radius(ent) + 0.75,  -- stop just short, so you don't walk into a tree or a boulder
        arrive = Radius(ent) + 1.5,
        describe = function() return Describe(info) end,
        -- G once you're there: what a left click on it does. Space takes whatever is nearest,
        -- which may be the tree next to the crock pot you walked to.
        use = function()
            local act, verb = LeftClickOn(ent)
            if act == nil then return false end
            local x, _, z = ent.Transform:GetWorldPosition()
            Speak(verb .. " " .. info.name .. ".", true)
            return Click(act, x, z)
        end,
        hint = function()
            local act, verb = LeftClickOn(ent)
            if act and ActionKeyTarget() ~= ent then return KeyName("key_go", "G") .. " again: " .. verb .. "." end
        end,
    }
end

------------------------------------------------------------------------------
-- Places you remember (X saves where you stand, Z goes through them, G walks there)
------------------------------------------------------------------------------

local places = {}       -- { name, x, z }
local delete_offer = nil -- { place, at } after X on a saved spot: X again soon deletes it
local place_index = 0

-- One list per world (and per cave/surface), kept between sessions by the game's own storage.
local function PlacesKey()
    local world = G.TheWorld
    local id = (G.TheNet and G.TheNet.GetSessionIdentifier and G.TheNet:GetSessionIdentifier())
        or (world and world.meta and (world.meta.session_identifier or world.meta.seed)) or "world"
    if type(id) ~= "string" or id == "" then
        id = world and world.meta and world.meta.session_identifier or "world"
    end
    local cave = world and world.HasTag and world:HasTag("cave") and "_cave" or ""
    return "dstaccess_places_" .. tostring(id) .. cave
end

local function SavePlaces()
    local lines = {}
    for _, p in ipairs(places) do
        lines[#lines + 1] = string.format("%s|%.2f|%.2f", p.name:gsub("[|\n]", " "), p.x, p.z)
    end
    G.TheSim:SetPersistentString(PlacesKey(), table.concat(lines, "\n"), false)
end

local function LoadPlaces()
    places, place_index = {}, 0
    G.TheSim:GetPersistentString(PlacesKey(), function(ok, data)
        if not ok or type(data) ~= "string" then return end
        for line in data:gmatch("[^\n]+") do
            local name, x, z = line:match("^(.-)|([%-%d%.]+)|([%-%d%.]+)$")
            if name then places[#places + 1] = { name = name, x = tonumber(x), z = tonumber(z) } end
        end
    end)
end

local function DescribePlace(p)
    local px, pz = PlayerXZ()
    local dist = Dist(px, pz, p.x, p.z)
    if dist < 2 then return p.name .. ", right here" end
    return p.name .. ", " .. DirectionToPoint(p.x, 0, p.z) .. ", " .. WalkTime(dist)
end

-- The first place is "Base". Others are named after the nearest thing you'd recognise.
local function NewPlaceName(x, z)
    if #places == 0 then return "Base" end
    local best, best_d
    for _, ent in ipairs(G.TheSim:FindEntities(x, 0, z, 8, nil, SCAN_SKIP_TAGS)) do
        if ent ~= G.ThePlayer and ent.Transform then
            local name = NameOf(ent)
            local ex, _, ez = ent.Transform:GetWorldPosition()
            local d = Dist(x, z, ex, ez)
            if name and (best_d == nil or d < best_d) then best, best_d = name, d end
        end
    end
    local n = #places + 1
    return best and ("Place " .. n .. ", near " .. best) or ("Place " .. n)
end

local function MarkPlace()
    local x, z = PlayerXZ()
    for i, p in ipairs(places) do
        if Dist(x, z, p.x, p.z) < 4 then
            if delete_offer and delete_offer.place == p and now - delete_offer.at <= 3 then
                table.remove(places, i)
                delete_offer = nil
                place_index = math.min(place_index, #places)
                SavePlaces()
                Speak("Deleted " .. p.name .. ".", true)
            else
                delete_offer = { place = p, at = now }
                Speak("Already saved here: " .. p.name .. ". Press " .. KeyName("key_mark", "X") ..
                    " again to delete it, or Shift " .. KeyName("key_mark", "X") .. " to name it.", true)
            end
            return
        end
    end
    local p = { name = NewPlaceName(x, z), x = x, z = z }
    places[#places + 1] = p
    place_index, chosen = #places, "place"
    SavePlaces()
    Speak("Saved " .. p.name .. ".", true)
end

local function SayPlaceStep()
    if #places == 0 then
        Speak("No places saved. Press " .. KeyName("key_mark", "X") .. " to save where you are.", true)
        return
    end
    -- Goes round: after the last place comes the first again.
    place_index = place_index % #places + 1
    chosen = "place"
    Speak(place_index .. " of " .. #places .. ": " .. DescribePlace(places[place_index]), true)
end

local function PlaceTarget(p)
    return {
        name = p.name,
        pos = function() return p.x, p.z end,
        back = 0,
        arrive = 2,
        describe = function() return DescribePlace(p) end,
    }
end

local EXAMINE_MOD = 1  -- the examine modifier (Alt) as a click carries it: the first of the game's MOD_CONTROLS

local function ExamineChosen()
    local info = scan.items[scan.index]
    if chosen ~= "thing" or info == nil then
        Speak("Nothing chosen to examine. Press " .. KeyName("key_scan", "K") .. ", then " ..
            KeyName("key_next", "N") .. ".", true)
        return
    end
    local ent = info.ent
    if not (ent.IsValid and ent:IsValid()) then
        Speak(info.name .. " is gone.", true)
        return
    end
    local x, _, z = ent.Transform:GetWorldPosition()
    -- What your character says about it comes back as speech, which is read out.
    ClickAction(G.ACTIONS.LOOKAT, ent, x, z, EXAMINE_MOD)
end

local function GoToChosen()
    if chosen == "place" and places[place_index] then
        Walk(PlaceTarget(places[place_index]))
        return
    end
    local info = scan.items[scan.index]
    if info == nil then
        Speak("Nothing chosen. Press " .. KeyName("key_scan", "K") .. " to scan first.", true)
        return
    end
    Walk(ThingTarget(info))
end

------------------------------------------------------------------------------
-- What the action key (Space) will do, said when it changes
------------------------------------------------------------------------------

local last_hint, hint_gone_ticks = nil, 0

local function ActionHint()
    local player = G.ThePlayer
    local pc = player.components and player.components.playercontroller
    if pc == nil or pc.GetActionButtonAction == nil then return nil end
    local act = pc:GetActionButtonAction()
    if act == nil then return nil end
    local verb = act.GetActionString and act:GetActionString() or nil
    if verb == nil or verb == "" then return nil end
    local target = act.target and act.target ~= player and NameOf(act.target) or nil
    return "Space: " .. verb .. (target and (" " .. target) or "")
end

local pending_hint, pending_hint_ticks = nil, 0  -- the hint waiting to be steady before it's said

local function CheckHint()
    local hint = Try(ActionHint)
    if hint == nil then
        -- Forget the last hint only once it has been gone a moment, so walking past the edge
        -- of a grass tuft doesn't repeat "Space: Pick Grass" over and over.
        hint_gone_ticks = hint_gone_ticks + 1
        if hint_gone_ticks >= 3 then last_hint = nil end
        return
    end
    hint_gone_ticks = 0
    -- Only once it has been the same for half a second: walking past grass, twigs and berries
    -- doesn't queue up a line for each, delaying what matters.
    if hint ~= pending_hint then
        pending_hint, pending_hint_ticks = hint, 1
        return
    end
    pending_hint_ticks = pending_hint_ticks + 1
    if pending_hint_ticks >= 2 and hint ~= last_hint then
        last_hint = hint
        Speak(hint)
    end
end

------------------------------------------------------------------------------
-- Danger: enemies, bosses, getting hit (said automatically; T lists what's dangerous nearby)
------------------------------------------------------------------------------

local DANGER_RADIUS, DANGER_FORGET, BOSS_RADIUS = 12, 18, 30
local DANGER_SKIP_TAGS = { "INLIMBO", "player", "companion", "wall", "FX", "NOCLICK", "DECOR", "playerghost" }

local function TargetsMe(ent)
    local combat = ent.replica and ent.replica.combat
    return combat ~= nil and combat.GetTarget ~= nil and combat:GetTarget() == G.ThePlayer
end

-- Something that will hurt you: a boss, anything always hostile, or anything coming for you.
local function Danger(ent)
    if ent == G.ThePlayer or not (ent.IsValid and ent:IsValid()) then return nil end
    local boss = ent:HasTag("epic")
    local mine = TargetsMe(ent)
    if boss or mine or ent:HasTag("hostile") then
        return { boss = boss, targets_me = mine }
    end
end

local function NearbyDangers(radius)
    local x, y, z = G.ThePlayer.Transform:GetWorldPosition()
    local found = {}
    for _, ent in ipairs(G.TheSim:FindEntities(x, y, z, radius, { "_combat" }, DANGER_SKIP_TAGS)) do
        local d = Danger(ent)
        if d then
            d.ent, d.name, d.dist = ent, NameOf(ent), DistanceTo(ent)
            found[#found + 1] = d
        end
    end
    table.sort(found, function(a, b) return a.dist < b.dist end)
    return found
end

local function DangerText(d)
    return d.name .. ", " .. DirectionTo(d.ent) .. ", " .. WalkTime(d.dist) ..
        (d.targets_me and ", coming for you" or "")
end

local function SayDangers()
    local found = NearbyDangers(BOSS_RADIUS)
    if #found == 0 then
        Speak("No danger nearby.", true)
        return
    end
    local parts = {}
    for i = 1, math.min(#found, 5) do parts[#parts + 1] = DangerText(found[i]) end
    Speak(table.concat(parts, ". ") .. ". F to attack.", true)
end

local warned = {}  -- ent -> { targets_me = bool }, until it goes away

local function CheckDanger()
    local seen = {}
    for _, d in ipairs(NearbyDangers(math.max(DANGER_FORGET, BOSS_RADIUS))) do
        if d.boss or d.dist <= DANGER_FORGET then seen[d.ent] = true end
        local before = warned[d.ent]
        if not seen[d.ent] then
            -- too far off to matter yet
        elseif d.boss and before == nil then
            warned[d.ent] = { targets_me = d.targets_me }
            Speak("Danger! " .. DangerText(d), true)
        elseif d.dist <= DANGER_RADIUS and (before == nil or (d.targets_me and not before.targets_me)) then
            warned[d.ent] = { targets_me = d.targets_me }
            local text = DangerText(d)
            if d.targets_me and not extra.said_attack then
                extra.said_attack = true
                text = text .. ". F to attack, hold it to keep fighting."
            end
            Speak(text, d.targets_me)
        elseif before and not d.targets_me then
            before.targets_me = false
        end
    end
    -- Forget what has gone (or moved well away), so it's announced again if it comes back.
    for ent in pairs(warned) do
        if not seen[ent] then warned[ent] = nil end
    end
end

local hit_pending = false  -- the game said you were attacked; said on the next check

-- From the game's "attacked" event (which reaches other players' games too), not from health
-- going down: starving, freezing and overheating drain health every second, and have warnings.
local function CheckHit()
    if not hit_pending then return end
    hit_pending = false
    extra.hit_at = now
    local health = G.ThePlayer.replica.health
    Speak("Hit!" .. (health and (" Health " .. Round(health:GetCurrent()) .. ".") or ""), true)
end

------------------------------------------------------------------------------
-- Darkness and temperature
------------------------------------------------------------------------------

local dark_ticks, said_dark = 0, false
local temp_state = "ok"

local function CheckLight()
    local player = G.ThePlayer
    if player.IsInLight == nil then return end
    -- Night vision (Moggles and the like) makes you immune to what attacks in the dark.
    local vision = player.components and player.components.playervision
    local night_vision = vision ~= nil and vision.HasNightVision ~= nil and vision:HasNightVision()
    if player:IsInLight() or night_vision then
        dark_ticks = 0
        if said_dark then
            said_dark = false
            Speak("In the light.")
        end
    else
        dark_ticks = dark_ticks + 1
        -- Half a second in the dark, so stepping past the edge of a fire's light doesn't trigger it.
        if dark_ticks >= 2 and not said_dark then
            said_dark = true
            Speak("Dark! Something will attack you. Get to light.", true)
        end
    end
end

local TEMP_STATES = {
    { name = "freezing", test = function(t) return t < 0 end, say = "Freezing! Get warm by a fire.", urgent = true },
    { name = "cold", test = function(t) return t < 5 end, say = "Getting cold." },
    { name = "overheating", test = function(t) return t > 70 end, say = "Overheating! Find shade or cool down.", urgent = true },
    { name = "hot", test = function(t) return t > 65 end, say = "Getting hot." },
}

local function CheckTemperature()
    local t = Temperature()
    if t == nil then return end
    local state = "ok"
    for _, s in ipairs(TEMP_STATES) do
        if s.test(t) then state = s.name break end
    end
    if state == temp_state then return end
    -- Say it when it gets worse (or flips from cold to hot); freezing back to cold is good news.
    local level = { ok = 0, cold = 1, freezing = 2, hot = -1, overheating = -2 }
    local new, old = level[state], level[temp_state]
    if state ~= "ok" and (math.abs(new) > math.abs(old) or new * old < 0) then
        for _, s in ipairs(TEMP_STATES) do
            if s.name == state then Speak(s.say, s.urgent) end
        end
    end
    temp_state = state
end

------------------------------------------------------------------------------
-- The area you're in (from the ground under you), said when it changes
------------------------------------------------------------------------------

local area, area_candidate, area_ticks = nil, nil, 0

local function CheckArea()
    local name = AreaName()
    if name == nil or name == area then
        area_candidate, area_ticks = nil, 0
        return
    end
    -- Only once you've been on the new ground a moment: crossing a strip of road isn't news.
    if name ~= area_candidate then
        area_candidate, area_ticks = name, 0
    end
    area_ticks = area_ticks + 1
    if area_ticks >= 6 then
        local first = area == nil
        area, area_candidate, area_ticks = name, nil, 0
        if not first then Speak(name) end
    end
end

------------------------------------------------------------------------------
-- Automatic warnings
------------------------------------------------------------------------------

local PHASE_WARNINGS = {
    dusk = "Dusk. It will be dark soon. Make a light.",
    night = "Night. Stay in the light or you will be attacked.",
}

-- Each meter warns once when it drops below a level, then again only after it
-- has climbed back above it.
local THRESHOLDS = {
    { meter = "health", below = 0.5,  say = "Health is half." },
    { meter = "health", below = 0.25, say = "Health low!", urgent = true },
    { meter = "hunger", below = 0.25, say = "Getting hungry." },
    { meter = "hunger", below = 0.1,  say = "Starving! Eat something.", urgent = true },
    { meter = "sanity", below = 0.3,  say = "Sanity low." },
    { meter = "sanity", below = 0.15, say = "Sanity very low! Monsters are coming.", urgent = true },
}

local function StartWarnings(player)
    local fired = {}

    player:WatchWorldState("phase", function(_, phase)
        if PHASE_WARNINGS[phase] then
            Speak(PHASE_WARNINGS[phase], true)
        end
    end)

    player:WatchWorldState("season", function(_, season)
        Speak(tostring(season):gsub("^%l", string.upper) .. " has started.")
    end)

    player:DoPeriodicTask(1, function()
        Try(function()
            for i, t in ipairs(THRESHOLDS) do
                local replica = player.replica[t.meter]
                if replica then
                    local pct = replica:GetPercent()
                    if pct < t.below and not fired[i] then
                        fired[i] = true
                        Speak(t.say, t.urgent)
                    elseif pct >= t.below + 0.05 then
                        fired[i] = nil
                    end
                end
            end
        end)
    end)
end

local Tick  -- four times a second while playing; set at the end, once everything it uses exists
local last_inventory, was_ghost = nil, nil  -- used by the inventory and death checks further down
local open_order, was_open = {}, {}         -- containers you have open, used further down
local last_day = nil                        -- the day count last seen, for saying when a new day starts

-- Shift+H. Too long to sit through every time you join, with something maybe walking up to you.
local function SayKeys()
    Speak("Keys. " .. KeyName("key_status", "H") .. " status, " .. KeyName("key_inventory", "J") .. " inventory, " ..
        KeyName("key_time", "L") .. " time, " .. KeyName("key_danger", "T") .. " danger. " ..
        KeyName("key_scan", "K") .. " what's around, " .. KeyName("key_next", "N") .. " and " ..
        KeyName("key_prev", "B") .. " to choose, " .. KeyName("key_go", "G") .. " to go there and again to use it, " ..
        KeyName("key_examine", "V") .. " to examine it, Shift " .. KeyName("key_examine", "V") .. " to use something on it. " ..
        "Space does what's nearest, F to attack. " ..
        KeyName("key_craft", "R") .. " to craft, " .. KeyName("key_container", "O") .. " chests. " ..
        KeyName("key_mark", "X") .. " to save a place, " .. KeyName("key_places", "Z") .. " places, Shift " ..
        KeyName("key_mark", "X") .. " to name one, Shift " .. KeyName("key_scan", "K") .. " players.", true)
end

local function SetUpPlayer(player)
    if player ~= G.ThePlayer or player.dstaccess_ready then return end
    player.dstaccess_ready = true
    Speak("In game as " .. (player:GetDisplayName() or "player") .. ". " .. KeyName("key_scan", "K") ..
        " for what's around, Shift " .. KeyName("key_status", "H") .. " for all the keys.", true)
    if WARNINGS then Try(StartWarnings, player) end
    warned, hit_pending, said_dark, dark_ticks, temp_state, area = {}, false, false, 0, "ok", nil
    last_inventory, was_ghost, delete_offer = nil, nil, nil
    extra.gone, extra.hit_at, extra.made_at = {}, -100, -100
    open_order, was_open, last_day = {}, {}, nil
    Try(LoadPlaces)
    player:DoPeriodicTask(0.25, function() if Tick then Tick() end end)
end

AddPlayerPostInit(function(player)
    -- Your character is set up when the game activates it: on joining, and after a character
    -- swap (Wonkey and back), where a new character replaces the old one.
    player:ListenForEvent("playeractivated", function() Try(SetUpPlayer, player) end)
    player:DoTaskInTime(0, function() Try(SetUpPlayer, player) end)
    player:ListenForEvent("attacked", function() if player == G.ThePlayer then hit_pending = true end end)
end)

------------------------------------------------------------------------------
-- Menus: speak whatever has focus
------------------------------------------------------------------------------

local GENERIC_NAMES = { Image = true, UIAnim = true, Widget = true, Text = true, ImageButton = true,
    Button = true, AnimButton = true, TEMPLATES = true, BUTTON = true, TextEdit = true }

-- A widget's children, top of the screen first, then left to right. (The game keeps them in no
-- particular order.)
local function ChildrenInOrder(widget)
    local list = {}
    for _, child in pairs(widget.children or {}) do
        local ok, pos = G.pcall(child.GetWorldPosition, child)
        list[#list + 1] = { w = child, x = ok and pos and pos.x or 0, y = ok and pos and pos.y or 0 }
    end
    table.sort(list, function(a, b)
        if math.abs(a.y - b.y) > 4 then return a.y > b.y end
        return a.x < b.x
    end)
    return list
end

-- Every piece of visible text in a widget tree, top to bottom. With skip_buttons, a button's
-- label is left out (the button is read when it gets focus).
local function AllText(widget, out, depth, skip_buttons)
    out = out or {}
    depth = depth or 0
    if widget == nil or depth > 12 or #out >= 12 then return out end
    if widget.IsVisible and not widget:IsVisible() then return out end
    if skip_buttons and depth > 0 and widget.SetOnClick then return out end
    if widget.GetString then
        local ok, s = G.pcall(widget.GetString, widget)
        if ok and type(s) == "string" and s:find("[%w\128-\255]") then out[#out + 1] = s end
    end
    for _, item in ipairs(ChildrenInOrder(widget)) do AllText(item.w, out, depth + 1, skip_buttons) end
    return out
end

local function FirstText(widget)
    return AllText(widget, {}, 0)[1]
end

-- A survivor portrait in the lobby knows its character but shows no words.
local function CharacterText(widget)
    local w = widget
    for _ = 1, 3 do
        if w == nil then return nil end
        local hero = w.herocharacter or (w.face and w.face.herocharacter)
        if hero then
            if hero == "random" then return "Random survivor" end
            local S = G.STRINGS or {}
            local name = (S.NAMES and S.NAMES[string.upper(hero)]) or (S.CHARACTER_NAMES and S.CHARACTER_NAMES[hero]) or hero
            local title = S.CHARACTER_TITLES and S.CHARACTER_TITLES[hero]
            local text = name .. (title and (", " .. title) or "")
            if G.IsCharacterOwned and not G.IsCharacterOwned(hero) then text = text .. ", locked" end
            return text
        end
        w = w.parent
    end
end

local function TextOf(widget)
    if widget == nil then return nil end
    local hero = CharacterText(widget)
    if hero then return hero end
    local function str(w)
        if w and w.GetString then
            local s = w:GetString()
            if s and s ~= "" then return s end
        end
    end

    -- Inventory and crafting slots show an item, not text.
    if widget.tile and widget.tile.item then return ItemText(widget.tile.item) end

    local label = str(widget.label) or (widget.label and str(widget.label.text))
    local text = str(widget.text) or str(widget) or str(widget.hovertext)
    if label and text and label ~= text then return label .. ": " .. text end
    local own = text or label or widget.hovertext_text
    if own then return own end

    -- A picture or animation (a character portrait, the daily gift): use the words inside it,
    -- then the words of the button it belongs to, then its tooltip or a meaningful name.
    local inside = FirstText(widget)
    if inside then return inside end
    local parent = widget.parent
    for _ = 1, 2 do
        if parent == nil then break end
        local t = str(parent.text) or (parent.hovertext_text) or (parent.GetHelpText and parent:GetHelpText())
        if t then return t end
        parent = parent.parent
    end
    if widget.name and not GENERIC_NAMES[widget.name] then return widget.name end
    return nil
end

local function ActiveScreen()
    return G.TheFrontEnd and G.TheFrontEnd:GetActiveScreen()
end

local function InGameplay()
    local screen = ActiveScreen()
    return G.ThePlayer ~= nil and screen ~= nil and screen.name == "HUD"
        and G.TheFrontEnd.textProcessorWidget == nil  -- typing in the crafting search box
end

local function UiTime()
    return (G.GetStaticTime and G.GetStaticTime()) or (G.GetTime and G.GetTime()) or os.clock()
end

-- The menu code is a block of its own (Lua allows 200 local names at once); these come out of it.
local MenuMove, MenuAccept, TabInMenu, IsTyping, FocusHasLines, UnlessGameDid
local game_moved_at, game_accepted_at = -100, -100
do

------------------------------------------------------------------------------
-- What's on a menu screen: its controls, in reading order, and what each one says
------------------------------------------------------------------------------

local function ControlKind(w)
    if w.Next and w.Prev and w.GetSelectedIndex then return "chooser" end
    if w.SetEditing and w.OnTextInput and w.inst and w.inst.TextEditWidget then return "text box" end
    if w.SetOnClick and (w.onclick or w.ondown) then
        -- The game's checkboxes are buttons; only their picture says whether they're ticked.
        local picture = w.image_normal
        if type(picture) == "string" and picture:find("checkbox", 1, true) then return "checkbox" end
        return "button"
    end
    -- A row that does something itself (a saved world), without being one of the game's buttons.
    -- (World setup shows the same row as a heading, where it does nothing.)
    if type(w.onclick) == "function" and type(w.OnControl) == "function" and not w.is_screen
        and not w.isservercreationscreen then
        return "row"
    end
end

-- The background button of a line in a list (a mod, a server).
local function IsListLine(w)
    return ControlKind(w) == "button" and type(w.image_normal) == "string"
        and w.image_normal:find("listitem", 1, true) ~= nil
end

-- All the words on a line: its own, or the ones laid over its background.
local function LineWords(w)
    local words = AllText(w, nil, 0, true)
    if #words == 0 and w.parent and not w.parent.is_screen then words = AllText(w.parent, nil, 0, true) end
    return words
end

-- The line a small button sits on, if any.
local function LineOf(w)
    local at = w.parent
    for _ = 1, 4 do
        if at == nil or at.is_screen then return nil end
        if ControlKind(at) == "row" or IsListLine(at) then return at end
        at = at.parent
    end
end

-- What that line is about ("Manage World, My World").
local function LineName(w)
    local line = LineOf(w)
    return line and LineWords(line)[1]
end

-- The control a focused widget belongs to: the mouse can focus the picture inside a button.
local function ControlOf(w)
    local at = w
    for _ = 1, 4 do
        if at == nil or at.is_screen then return w end
        if ControlKind(at) then
            local outer = at.parent
            -- (a chooser's arrows are buttons of their own)
            if outer and not outer.is_screen and ControlKind(outer) == "chooser" then return outer end
            return at
        end
        at = at.parent
    end
    return w
end

-- Every control on a screen, top to bottom and left to right, group by group.
local function Controls(screen)
    local empty_rows, cells = {}, {}
    local function visit(w, depth, list, cell)
        if depth > 25 or w.shown == false then return nil end
        if cells[w] then list, cell = cells[w], w end
        local own, kind = nil, depth > 0 and ControlKind(w) or nil
        if kind then
            local ok, pos = G.pcall(w.GetWorldPosition, w)
            local x, y = ok and pos and pos.x or 0, ok and pos and pos.y or 0
            own = { x = x, y = y, list = { { w = w, x = x, y = y, scroller = list, cell = cell } } }
            -- (a line can have small buttons of its own on it; other controls are all one piece)
            if kind ~= "row" and not IsListLine(w) then return own end
        end
        -- Rows past the end of a list are still there, just empty.
        if w.widgets_to_update and w.items and w.displayed_start_index then
            for i, row in ipairs(w.widgets_to_update) do
                if w.items[i + w.displayed_start_index] == nil then empty_rows[row] = true end
                cells[row] = w
            end
        end
        local groups = {}
        for _, child in pairs(w.children or {}) do
            if child ~= w.scroll_bar_container and not empty_rows[child] then
                groups[#groups + 1] = visit(child, depth + 1, list, cell)
            end
        end
        if #groups == 0 then return own end
        table.sort(groups, function(a, b)
            if math.floor(a.y / 12) ~= math.floor(b.y / 12) then return a.y > b.y end
            return a.x < b.x
        end)
        local all = own or { x = groups[1].x, y = groups[1].y, list = {} }
        for _, group in ipairs(groups) do
            all.x, all.y = math.min(all.x, group.x), math.max(all.y, group.y)
            for _, c in ipairs(group.list) do all.list[#all.list + 1] = c end
        end
        return all
    end
    local found = screen and visit(screen, 0)
    return found and found.list or {}
end

local function StringOf(w)
    local s = w and w.GetString and w:GetString()
    if type(s) == "string" and s:find("%S") then return s end
end

-- Has something to say (letters in any language, or numbers), not just an icon or a space.
local function Words(s)
    if type(s) == "string" and s:find("[%w\128-\255]") then return (s:gsub("^%s+", ""):gsub("%s+$", "")) end
end

-- The words next to a chooser, checkbox or text box ("Max players").
local function LabelFor(w)
    local at = w
    for _ = 1, 3 do
        if at == nil or at.is_screen then return nil end
        local label = at.label and (Words(StringOf(at.label)) or Words(StringOf(at.label.text)))
        if label then return (label:gsub("%s*:$", "")) end
        at = at.parent
    end
end

-- An icon button's picture is named after what it does ("images/button_icons.xml", "delete.tex").
local function PictureName(w)
    local picture = (w.icon and w.icon.texture) or w.image_normal
    if type(picture) ~= "string" then return nil end
    local name = picture:gsub("^.*/", ""):gsub("%.tex$", ""):gsub("[_%-]", " ")
    if name:find("button") or name:find("frame") or name:find("blank") or name:find("listitem") then return nil end
    return name
end

local function IsPassword(w)
    return (LabelFor(w) or ""):lower():find("password", 1, true) ~= nil
end

-- An outfit in the wardrobe or the item collection.
local function SkinItem(w)
    local data = w.data
    if type(data) ~= "table" or type(data.item_key) ~= "string" or G.GetSkinName == nil then return nil end
    local text = G.GetSkinName(data.item_key)
    if type(text) ~= "string" then return nil end
    if data.item_key:find("_none$") then text = text .. ", the usual look" end
    if data.is_active then text = text .. ", wearing it" end
    if data.is_owned == false then text = text .. ", not owned" end
    return text, text
end

-- The wardrobe's tabs are only pictures of body parts.
local WARDROBE_TABS = {
    button_base = "Head and look", button_body = "Body", button_hand = "Hands",
    button_legs = "Legs", button_feet = "Feet",
}
local function WardrobeTab(w)
    local at = w.parent
    for _ = 1, 8 do
        if at == nil or at.is_screen then return nil end
        if at.button_body then
            for field, name in pairs(WARDROBE_TABS) do
                if at[field] == w then return name end
            end
        end
        at = at.parent
    end
end

-- The main menu's news: pictures with a link each, and dots that change the big one.
local function NewsControl(w)
    if w.box_num and w.parent and w.parent.name == "bullet_root" then
        local count = 0
        for child in pairs(w.parent.children or {}) do
            if child.box_num then count = count + 1 end
        end
        local text = "News " .. w.box_num .. " of " .. count
        local panel = w.parent.parent and w.parent.parent.parent and w.parent.parent.parent.parent
        local box = panel and panel.box_1_widget
        if box and panel.selected_bullet_num == w.box_num then
            local title = Words(StringOf(box.motd_title_text))
            if title then text = text .. ": " .. title end
        end
        return text
    end
    local at = w.parent
    for _ = 1, 4 do
        if at == nil or at.is_screen then return nil end
        if at.link_btn == w and at.motd_title_text then
            local text = "News, opens in your web browser"
            local data = at.cell_data and at.cell_data.data
            if data and data.link_url == "skins" then text = "News, opens the item shop" end
            for _, part in ipairs({ at.motd_title_text, at.motd_body_text }) do
                local words = part.shown ~= false and Words(StringOf(part))
                if words then text = text .. ": " .. words end
            end
            return text
        end
        at = at.parent
    end
end

-- Where a line is in its list ("3 of 23").
local function PlaceInList(w)
    local at = w
    for _ = 1, 12 do
        local up = at.parent
        if up == nil or at.is_screen then return nil end
        local list = up
        for _ = 1, 4 do
            if list == nil or list.is_screen then break end
            if list.widgets_to_update and list.items and list.displayed_start_index then
                for i, cell in ipairs(list.widgets_to_update) do
                    if cell == at and list.items[i + list.displayed_start_index] ~= nil then
                        return (i + list.displayed_start_index) .. " of " .. #list.items
                    end
                end
            end
            list = list.parent
        end
        at = up
    end
end

-- What a control says: everything about it, and just the part that changes when you use it.
local function DescribeControl(w)
    local kind = ControlKind(w)
    if kind == nil then
        local text = TextOf(w)
        return text, text
    end
    local text, state
    local label = LabelFor(w)
    if kind == "chooser" then
        state = Words(StringOf(w.text)) or "nothing chosen"
        text = label and (label .. ": " .. state) or state
    elseif kind == "text box" then
        local content = StringOf(w)
        if content and IsPassword(w) then content = "filled in" end
        state = content or "empty"
        label = label or Words(StringOf(w.prompt))
        if label == nil then
            -- The lobby's chat box has no words beside it, but its controller hint says "Chat".
            local help = G.STRINGS and G.STRINGS.UI and G.STRINGS.UI.HELP
            if help and w.apply_helptext ~= help.APPLY then label = Words(w.apply_helptext) end
        end
        text = (label and (label .. " text box, ") or "Text box, ") .. state
    elseif kind == "checkbox" then
        state = w.image_normal:find("_check", 1, true) and "checked" or "not checked"
        text = Words(StringOf(w.text)) or LineName(w) or label or Words(w.hovertext_text) or Words(StringOf(w.hovertext)) or "Checkbox"
        text = text:gsub("[%.:]$", "") .. ", " .. state
    elseif kind == "row" or IsListLine(w) then
        text = table.concat(LineWords(w), ". ")
        if text == "" then text = "Empty" end
        state = text
    elseif SkinItem(w) then
        text, state = SkinItem(w)
    else
        text = WardrobeTab(w) or NewsControl(w) or Words(TextOf(w))
        if label and text and label ~= text and not text:find(label, 1, true) then text = label .. ": " .. text end
        if text == nil then
            -- A small button beside a setting ("Game Mode info").
            local picture = PictureName(w)
            text = label and w.label == nil and picture and (label .. " " .. picture) or label or picture
                or "Button without a name"
        end
        local line = LineName(w)
        if line and line ~= text then text = text .. ", " .. line end
        state = text
    end
    -- (Some buttons are "selected" just by having focus.)
    if kind == "button" and w.IsSelected and w:IsSelected() and not w.AllowOnControlWhenSelected then
        text, state = text .. ", selected", state .. ", selected"
    end
    if w.IsEnabled and not w:IsEnabled() then
        text, state = text .. ", unavailable", state .. ", unavailable"
    end
    -- The explanation the game shows elsewhere on the screen while this has focus.
    local parent = w.parent or {}
    local about = w.settings_desc or parent.settings_desc or w.tooltip_text or parent.tooltip_text
    if about == nil and w.herocharacter then
        -- What the survivor is good at, which the lobby shows beside the portrait ("*Is a ...").
        local perks = G.STRINGS and G.STRINGS.CHARACTER_DESCRIPTIONS and G.STRINGS.CHARACTER_DESCRIPTIONS[w.herocharacter]
        if type(perks) == "string" then
            -- One line each; a line that already ends in a stop doesn't get another.
            about = perks:gsub("^%s+", ""):gsub("%s*\n%s*", "\n"):gsub("([%.!%?])\n", "%1 "):gsub("\n", ". "):gsub("%*%s*", "")
        end
    end
    if type(about) == "string" and about ~= "" then text = text .. ". " .. about end
    local place = PlaceInList(w)
    if place then text = text .. ". " .. place end
    return text, state
end

------------------------------------------------------------------------------
-- Reading menus
------------------------------------------------------------------------------

-- Big screens say a name; what's on them follows as you move. Other screens (popups) read their text.
local SCREEN_NAMES = {
    MainScreen = "Don't Starve Together", MultiplayerMainScreen = "Main menu", ServerSlotScreen = "Your worlds",
    PlaystyleSelectScreen = "Choose a play style", CaveSelectScreen = "Caves or no caves",
    ServerCreationScreen = "World setup", LobbyScreen = "Choose your survivor",
    PauseScreen = "Paused", OptionsScreen = "Settings", ServerListingScreen = "Browse games",
    ModsScreen = "Mods", ModConfigurationScreen = "Mod settings", ChatInputScreen = "Chat",
    MapScreen = "Map", CompendiumScreen = "Compendium", CollectionScreen = "Item collection",
    PlayerStatusScreen = "Players",
}

-- "MultiplayerMainScreen" -> "Multiplayer Main"
local function ScreenTitle(name)
    if SCREEN_NAMES[name] then return SCREEN_NAMES[name] end
    local title = tostring(name):gsub("Screen$", ""):gsub("(%l)(%u)", "%1 %2")
    return title
end

local function ScreenIntro(screen)
    local intro = ScreenTitle(screen.name)
    if SCREEN_NAMES[screen.name] then return intro end
    -- A popup says what's on it ("Welcome back! Please enjoy this daily gift."); a big
    -- screen just says its name, and the focused item follows.
    local words = Try(AllText, screen, nil, 0, true) or {}
    if #words > 0 and #words <= 6 then
        intro = words[1]
        for i = 2, #words do
            -- "Welcome back!" + "Please enjoy..." without a doubled stop.
            intro = intro .. (intro:find("[%.!%?:]$") and " " or ". ") .. words[i]
        end
    end
    return intro
end

local last_focus, last_screen = nil, nil
local last_state, last_full = nil, nil
local last_intro, next_intro_check, waiting_since = nil, 0, 0
local editing, edit_text = nil, nil
local last_page, page_said = nil, false
local slid, sliding_since = false, nil
local resume_at = nil  -- the last control that had focus on this screen
-- Until the mouse moves, the keyboard decides what has focus. The game starts out following the
-- mouse and puts focus back on whatever is under it every frame.
local keyboard_leads = true
local menu_key_at = -100

-- Menus the keyboard drives (not the game itself, the map, or the mod's own menus).
local function IsMenu(screen)
    return screen ~= nil and screen.name ~= "HUD" and screen.name ~= "MapScreen" and not screen.dstaccess_speaks_itself
end

local function FocusedControl(screen)
    local focus = screen and screen.GetDeepestFocus and screen:GetDeepestFocus()
    if focus == nil or focus == screen then return nil end
    return ControlOf(focus)
end

-- The game is fading between screens, and ignores keys.
local function Fading()
    local front = G.TheFrontEnd
    return front.IsControlsDisabled ~= nil and front:IsControlsDisabled() == true
end

-- A long list slides to its new place over a few frames, and its rows change what they show.
local function Sliding(w)
    local at = w
    for _ = 1, 12 do
        if at == nil or at.is_screen then return false end
        if type(at.target_scroll_pos) == "number" and type(at.current_scroll_pos) == "number" then
            return at.target_scroll_pos ~= at.current_scroll_pos
        end
        at = at.parent
    end
    return false
end

-- Something always has focus, so there's always something to hear and to press.
local function KeepFocus(screen)
    if not IsMenu(screen) or not keyboard_leads then return end
    if G.TheInput.ControllerAttached and G.TheInput:ControllerAttached() == true then return end
    G.TheFrontEnd.tracking_mouse = false
    local focused = FocusedControl(screen)
    if focused and (focused.IsVisible == nil or focused:IsVisible()) then
        -- Focus on a box around a control (a label and its text box) goes to the control itself.
        if ControlKind(focused) == nil then
            local inside = Controls(focused)[1]
            if inside then inside.w:SetFocus() end
        end
        return
    end
    -- Back to where you were, if the mouse took focus away and left it nowhere.
    if resume_at then
        for _, c in ipairs(Controls(screen)) do
            if c.w == resume_at then
                c.w:SetFocus()
                return
            end
        end
    end
    if screen.SetDefaultFocus then screen:SetDefaultFocus() end
    if FocusedControl(screen) == nil then
        for _, c in ipairs(Controls(screen)) do
            if c.w:IsEnabled() then
                c.w:SetFocus()
                break
            end
        end
    end
end

-- What's typed is echoed: the screen reader can't see into the game's text boxes.
local function EchoTyping(box)
    local text = box:GetString() or ""
    if editing ~= box then
        editing, edit_text = box, text
        Speak((LabelFor(box) or "Text box") .. ". Type, then press Enter."
            .. (text ~= "" and not IsPassword(box) and (" Now: " .. text) or ""), true)
        return
    end
    if text == edit_text then return end
    local old = edit_text
    edit_text = text
    local typed
    if text:sub(1, #old) == old then
        typed = text:sub(#old + 1)
    elseif old:sub(1, #text) == text then
        typed = "deleted " .. (IsPassword(box) and "star" or (old:sub(#text + 1):gsub("^ $", "space")))
        Speak(typed, true)
        return
    else
        typed = text
    end
    if IsPassword(box) then typed = "star" end
    Speak(typed == " " and "space" or typed, true)
end

local function CheckFocus()
    local screen = ActiveScreen()
    if screen == nil then return end
    if screen.dstaccess_speaks_itself then
        last_screen, last_focus = screen, nil
        return
    end
    local is_new = screen ~= last_screen
    if is_new then resume_at = nil end
    local now_ui = UiTime()
    Try(KeepFocus, screen)
    if is_new then
        last_screen, last_focus, editing, page_said = screen, nil, nil, false
        slid, sliding_since, resume_at = false, nil, nil
        next_intro_check, waiting_since = now_ui + 1, now_ui
        if screen.name and screen.name ~= "HUD" then
            last_intro = ScreenIntro(screen)
            Speak(last_intro, true)
        end
    elseif screen.name and screen.name:find("Popup") and now_ui >= next_intro_check then
        -- A popup can change while it's up ("Launching server", then "Generating world").
        next_intro_check = now_ui + 1
        local intro = ScreenIntro(screen)
        if intro ~= last_intro then
            last_intro, waiting_since = intro, now_ui
            Speak(intro, true)
        elseif screen.name:find("^Launching") or screen.name:find("^Connecting") or screen.name:find("^GenericWaiting") then
            -- Making a world can take minutes. Silence would sound like a crash.
            if now_ui - waiting_since >= 15 then
                waiting_since = now_ui
                Speak("Still working. " .. intro)
            end
        end
    end
    if screen.name == "HUD" then
        last_focus = nil
        return
    end
    -- Some screens go from page to page, and name each one (survivor, then outfit).
    local page = Words(StringOf(screen.panel_title))
    if page ~= last_page then
        last_page = page
        if page and not is_new then
            Speak(page, true)
            last_focus, page_said = nil, true
        end
    end
    -- Changing pages: focus jumps about until the new one is ready.
    if screen.enabled == false then return end
    local focus = FocusedControl(screen)
    if focus and focus.editing then
        last_focus = focus
        EchoTyping(focus)
        last_full, last_state = DescribeControl(focus)
        return
    end
    if editing and editing == focus then
        -- Typing is over: say what it says now.
        editing = nil
        last_focus = nil
    end
    editing = nil
    if focus == nil then
        last_focus = nil
        return
    end
    resume_at = focus
    if Sliding(focus) then
        sliding_since = sliding_since or now_ui
        slid = true
        if now_ui - sliding_since < 1.5 then return end  -- (never wait for good)
    end
    sliding_since = nil
    local full, state
    local ok, err = G.pcall(function() full, state = DescribeControl(focus) end)
    if not ok then G.print(TAG .. "-error " .. tostring(err)) end
    if focus ~= last_focus then
        -- After a list slides, the same line can be on a different row. That isn't news.
        local same_line = slid and last_focus ~= nil and full == last_full
        slid = false
        last_focus, last_full, last_state = focus, full, state
        if same_line then return end
        -- After the screen's name, not instead of it.
        if full then Speak(full, not is_new and not page_said) end
        page_said = false
    elseif full ~= last_full and not Fading() then
        -- The same control now says something else: you changed it, or a list scrolled under it.
        local words = state
        if ControlKind(focus) == "button" or ControlKind(focus) == nil then words = full end
        last_full, last_state = full, state
        if words and now_ui - menu_key_at < 1.5 then Speak(words, true) end
    end
end

-- Polling the focused widget is simpler and sturdier than hooking every widget
-- class, since many of them override OnGainFocus without calling the base.
-- staticScheduler keeps running while the game is paused (pause menu, popups); the plain
-- scheduler stops with the game clock.
local ui_scheduler = G.staticScheduler or G.scheduler
ui_scheduler:ExecutePeriodic(0.1, function() Try(CheckFocus) end)

------------------------------------------------------------------------------
-- Moving in menus
------------------------------------------------------------------------------

local MOVES = {}
if G.MOVE_UP then
    MOVES[G.MOVE_UP], MOVES[G.MOVE_DOWN] = { 0, 1 }, { 0, -1 }
    MOVES[G.MOVE_LEFT], MOVES[G.MOVE_RIGHT] = { -1, 0 }, { 1, 0 }
end

local function FocusOn(control)
    G.TheFrontEnd.tracking_mouse = false
    control:SetFocus()
    -- Coming back to the lobby's survivors, the game jumps to the last one you were on. Asking
    -- again, now that focus is already there, goes where you meant.
    if FocusedControl(ActiveScreen()) ~= control then control:SetFocus() end
end

-- The nearest control in a direction, for places the game only connected for controllers.
local function NearestControl(screen, from, dir)
    local move = MOVES[dir]
    if move == nil or from == nil then return nil end
    local ok, pos = G.pcall(from.GetWorldPosition, from)
    if not ok or pos == nil then return nil end
    local best, best_cost
    for _, c in ipairs(Controls(screen)) do
        local dx, dy = c.x - pos.x, c.y - pos.y
        local along = dx * move[1] + dy * move[2]
        local across = math.abs(dx * move[2]) + math.abs(dy * move[1])
        if c.w ~= from and along > 4 then
            local cost = along + 2 * across
            if best == nil or cost < best_cost then best, best_cost = c.w, cost end
        end
    end
    return best
end

-- One step in a menu. The game's own connections come first; the mod fills in where there are none.
local function MoveInMenu(front, screen, dir, game_move)
    KeepFocus(screen)
    local from = FocusedControl(screen)
    if from and from.editing then return game_move() end
    if from and ControlKind(from) == "chooser" and (dir == G.MOVE_LEFT or dir == G.MOVE_RIGHT) then
        local before = StringOf(from.text)
        if dir == G.MOVE_LEFT then from:Prev() else from:Next() end
        if StringOf(from.text) == before then Speak(before, true) end  -- the first or last choice
        return true
    end
    -- The small buttons on a line are to its right.
    local line = from and (LineOf(from) or ((ControlKind(from) == "row" or IsListLine(from)) and from))
    if line and (dir == G.MOVE_LEFT or dir == G.MOVE_RIGHT) then
        local along = { line }
        local at = 1
        for _, c in ipairs(Controls(line)) do
            along[#along + 1] = c.w
            if c.w == from then at = #along end
        end
        local to = along[at + (dir == G.MOVE_RIGHT and 1 or -1)]
        if to then
            FocusOn(to)
            return true
        end
    end
    if game_move() then return true end
    local to = NearestControl(screen, from, dir)
    if to then
        FocusOn(to)
    elseif last_full then
        Speak(last_full, true)  -- nothing that way: say where you still are
    end
    return true
end

-- A long list is one stop (its current line, with that line's own buttons); the arrows move in it.
-- Where a line has several settings side by side, Tab goes through them: left and right change them.
local function SameLine(list, cell, c)
    if ControlKind(c.w) ~= "chooser" then return false end
    local line, line_of_c
    for i, widget in ipairs(list.widgets_to_update) do
        local n = math.floor((i - 1) / (list.widgets_per_row or 1))
        if widget == cell then line = n end
        if widget == c.cell then line_of_c = n end
    end
    return line ~= nil and line == line_of_c
end

local function TabStops(controls, from)
    local current, stops = {}, {}
    for _, c in ipairs(controls) do
        if c.scroller and c.w == from then current[c.scroller] = c.cell end
    end
    for _, c in ipairs(controls) do
        local list = c.scroller
        if list and current[list] == nil then
            -- The line you were last on, if it's still showing; otherwise the first.
            local last = list.widgets_to_update[list.focused_widget_index]
            for _, other in ipairs(controls) do
                if other.cell == last and other.scroller == list then current[list] = last end
            end
            current[list] = current[list] or c.cell
        end
        if list == nil or current[list] == c.cell or SameLine(list, current[list], c) then stops[#stops + 1] = c end
    end
    return stops
end

-- Tab goes through every control on the screen, however the game laid it out.
TabInMenu = function(step)
    local screen = ActiveScreen()
    if not IsMenu(screen) or InGameplay() then return end
    keyboard_leads, menu_key_at = true, UiTime()
    local from = FocusedControl(screen) or resume_at
    if Fading() or (from and from.editing) then return end
    local controls = TabStops(Controls(screen), from)
    if #controls == 0 then return end
    local at = step > 0 and 0 or #controls + 1
    for i, c in ipairs(controls) do
        if c.w == from then at = i end
    end
    FocusOn(controls[(at + step - 1) % #controls + 1].w)
end

-- The game moves menu focus on its own when a movement or focus key is pressed (W/A/S/D, and the
-- arrow keys if they're bound), and presses the focused button on its accept key. The mod watches
-- for that and only steps in a moment later if the game didn't, so a key press never counts twice.
local own_move = false
local mouse_from = nil  -- where the mouse was when the keyboard started to lead
if G.FrontEnd then
    local GameFocusMove = G.FrontEnd.OnFocusMove
    G.FrontEnd.OnFocusMove = function(self, dir, down)
        if down and not own_move then game_moved_at = UiTime() end
        local screen = self:GetActiveScreen()
        if not MENU_KEYS or not down or not IsMenu(screen)
            or (G.TheInput.ControllerAttached and G.TheInput:ControllerAttached() == true)
            or self.focus_locked == true or Fading() then
            return GameFocusMove(self, dir, down)
        end
        keyboard_leads, menu_key_at = true, UiTime()
        local done = false
        local function game_move()
            done = true
            return GameFocusMove(self, dir, down)
        end
        local ok, result = G.pcall(MoveInMenu, self, screen, dir, game_move)
        if ok then return result end
        G.print(TAG .. "-error " .. tostring(result))
        return done or GameFocusMove(self, dir, down)
    end
    local GameControl = G.FrontEnd.OnControl
    G.FrontEnd.OnControl = function(self, control, down)
        if down and control == G.CONTROL_ACCEPT then
            menu_key_at = UiTime()  -- so whatever it changes is said
            if not own_move then game_accepted_at = menu_key_at end
        end
        return GameControl(self, control, down)
    end
    -- Once the mouse really moves or clicks, it leads until the next menu key.
    local GameMouseMove, GameMouseButton = rawget(G.FrontEnd, "OnMouseMove"), rawget(G.FrontEnd, "OnMouseButton")
    if GameMouseMove then
        G.FrontEnd.OnMouseMove = function(self, x, y)
            local result = GameMouseMove(self, x, y)
            if keyboard_leads and type(x) == "number" and type(y) == "number" then
                -- A nudge of the desk isn't using the mouse.
                if mouse_from == nil then mouse_from = { x = x, y = y } end
                if math.abs(x - mouse_from.x) + math.abs(y - mouse_from.y) < 40 then
                    self.tracking_mouse = false
                    return result
                end
            end
            if self.tracking_mouse == true then keyboard_leads, mouse_from = false, nil end
            return result
        end
    end
    if GameMouseButton then
        G.FrontEnd.OnMouseButton = function(self, ...)
            keyboard_leads = false
            return GameMouseButton(self, ...)
        end
    end
end

UnlessGameDid = function(fn, last_game_time)
    local pressed = UiTime()
    local function run()
        -- Same frame (or later) counts: the game may see the key just before or just after us.
        if last_game_time() >= pressed - 0.02 then return end
        Try(fn)
    end
    local sched = G.staticScheduler
    if sched and sched.ExecuteInTime then sched:ExecuteInTime(0.1, run) else run() end
end

MenuMove = function(dir)
    if InGameplay() or not IsMenu(ActiveScreen()) then return end
    own_move = true
    Try(function() G.TheFrontEnd:OnFocusMove(dir, true) end)
    own_move = false
end

MenuAccept = function()
    local screen = ActiveScreen()
    if InGameplay() or not IsMenu(screen) then return end
    keyboard_leads, menu_key_at = true, UiTime()
    own_move = true
    Try(function()
        G.TheFrontEnd:OnControl(G.CONTROL_ACCEPT, true)
        G.TheFrontEnd:OnControl(G.CONTROL_ACCEPT, false)
    end)
    own_move = false
end

-- Typing, as of the moment a key goes down (Enter ends typing before the mod looks again).
IsTyping = function()
    local focus = FocusedControl(ActiveScreen())
    return focus ~= nil and focus.editing == true
end

FocusHasLines = function()
    local focus = FocusedControl(ActiveScreen())
    return focus ~= nil and focus.allow_newline == true
end

end  -- of the menu code

------------------------------------------------------------------------------
-- Crafting (C opens a list of recipes; arrows choose, Enter makes, Escape closes)
------------------------------------------------------------------------------

local function Strings() return G.STRINGS or {} end

local function PrefabName(prefab)
    local names = Strings().NAMES or {}
    return names[string.upper(tostring(prefab))] or tostring(prefab)
end

-- The same lookup the game's crafting menu uses (nameoverride first: "winona_catapult_item" is
-- shown as "Winona's Catapult").
local function RecipeName(recipe)
    local names = Strings().NAMES or {}
    return names[string.upper(recipe.nameoverride or recipe.name)]
        or names[string.upper(recipe.product or recipe.name)]
        or (recipe.nameoverride or recipe.name):gsub("_", " ")
end

local function CategoryName(filter)
    local ui = Strings().UI
    local names = ui and ui.CRAFTING_FILTERS
    return (names and names[filter]) or filter:sub(1, 1) .. filter:sub(2):lower()
end

-- The station a recipe needs, in words, from its tech level.
local function StationFor(recipe)
    local level = recipe.level or {}
    if (level.SCIENCE or 0) >= 2 then return "an Alchemy Engine" end
    if (level.SCIENCE or 0) >= 1 then return "a Science Machine" end
    if (level.MAGIC or 0) >= 3 then return "a Shadow Manipulator" end
    if (level.MAGIC or 0) >= 1 then return "a Prestihatitator" end
    if (level.ANCIENT or 0) >= 1 then return "an Ancient Pseudoscience Station" end
    return "a crafting station"
end

-- What the game's own crafting menu would show for this recipe: "buffered", "has_ingredients",
-- "no_ingredients", "prototype", "hint" or "hide".
local function RecipeState(player, recipe)
    local builder = player.replica.builder
    local hud = player.HUD and player.HUD.controls and player.HUD.controls.craftingmenu
    local entry = hud and hud.valid_recipes and hud.valid_recipes[recipe.name]
    if entry and entry.meta and entry.meta.build_state then
        return entry.meta.build_state, entry.meta.can_build
    end
    if builder.CanLearn and not builder:CanLearn(recipe.name) then return "hide", false end
    if builder:IsBuildBuffered(recipe.name) then return "buffered", true end
    if builder:IsFreeBuildMode() then return "freecrafting", true end
    local trees = builder.GetTechTrees and builder:GetTechTrees()
    if builder:KnowsRecipe(recipe) then
        local can = builder:HasIngredients(recipe)
        return can and "has_ingredients" or "no_ingredients", can
    elseif G.CanPrototypeRecipe and trees and G.CanPrototypeRecipe(recipe.level, trees) then
        return "prototype", builder:HasIngredients(recipe)
    elseif G.ShouldHintRecipe and trees and G.ShouldHintRecipe(recipe.level, trees) then
        return "hint", false
    end
    return "hide", false
end

local function Needed(builder, amount)
    local mod = builder.IngredientMod and builder:IngredientMod() or 1
    return math.max(1, math.floor(amount * mod + 0.5))
end

-- "Uses 1 Flint, 1 Twigs" and "Missing 1 Flint"
local function IngredientText(player, recipe)
    local builder, inv = player.replica.builder, player.replica.inventory
    local uses, missing = {}, {}
    for _, ing in ipairs(recipe.ingredients or {}) do
        local need = Needed(builder, ing.amount)
        local _, have = inv:Has(ing.type, need, true)
        have = tonumber(have) or 0
        uses[#uses + 1] = need .. " " .. PrefabName(ing.type)
        if have < need then missing[#missing + 1] = (need - have) .. " " .. PrefabName(ing.type) end
    end
    for _, list in ipairs({ recipe.character_ingredients or {}, recipe.tech_ingredients or {} }) do
        for _, ing in ipairs(list) do
            uses[#uses + 1] = ing.amount .. " " .. PrefabName(ing.type)
        end
    end
    return "Uses " .. table.concat(uses, ", "), (#missing > 0) and ("Missing " .. table.concat(missing, ", ")) or nil
end

-- in_ready: said in the "Can make now" list, where "Can make" on every line is only noise.
local function RecipeLine(player, recipe, in_ready)
    local state, can = RecipeState(player, recipe)
    local uses, missing = IngredientText(player, recipe)
    local name = RecipeName(recipe)
    local parts = { name }
    if state == "buffered" then
        parts[#parts + 1] = "Paid for, ready to place"
    elseif state == "hint" then
        parts[#parts + 1] = "Needs " .. StationFor(recipe) .. " nearby"
        parts[#parts + 1] = uses
    else
        if can and state == "prototype" then
            parts[#parts + 1] = in_ready and "You'll learn it" or "Can make, and you'll learn it"
        elseif can then
            if not in_ready then parts[#parts + 1] = "Can make" end
        else
            parts[#parts + 1] = missing or "Can't make yet"
        end
        -- Missing all of it: that list and what it uses are the same.
        if missing == nil or missing:gsub("^Missing ", "") ~= uses:gsub("^Uses ", "") then parts[#parts + 1] = uses end
    end
    local desc = (Strings().RECIPE_DESC or {})[string.upper(recipe.description or recipe.product or recipe.name)]
    if desc then parts[#parts + 1] = desc end
    return table.concat(parts, ". ")
end

local SKIP_FILTERS = { FAVORITES = true, CRAFTING_STATION = true, EVERYTHING = true }

-- Categories in the game's order, each with the recipes you can see. "Can make now" comes first.
local function BuildCategories(player)
    local hud = player.HUD and player.HUD.controls and player.HUD.controls.craftingmenu
    if hud and hud.RebuildRecipes then Try(hud.RebuildRecipes, hud) end

    local cats, ready, seen = {}, { name = "Can make now", recipes = {} }, {}
    for _, def in ipairs(G.CRAFTING_FILTER_DEFS or {}) do
        local filter = G.CRAFTING_FILTERS and G.CRAFTING_FILTERS[def.name]
        local list = filter and filter.recipes
        if not SKIP_FILTERS[def.name] and type(list) == "table" then
            local cat = { name = CategoryName(def.name), recipes = {} }
            for _, rname in ipairs(list) do
                local recipe = G.AllRecipes and G.AllRecipes[rname]
                local valid = recipe and (G.IsRecipeValid == nil or G.IsRecipeValid(rname))
                if valid then
                    local state, can = RecipeState(player, recipe)
                    if state ~= "hide" then
                        cat.recipes[#cat.recipes + 1] = recipe
                        if can and not seen[rname] then
                            seen[rname] = true
                            ready.recipes[#ready.recipes + 1] = recipe
                        end
                    end
                end
            end
            if #cat.recipes > 0 then cats[#cats + 1] = cat end
        end
    end
    table.insert(cats, 1, ready)
    return cats
end

-- Somewhere free next to you to put a structure, nearest first.
local function FindPlaceSpot(player, recipe)
    local builder = player.replica.builder
    local x, _, z = player.Transform:GetWorldPosition()
    for _, r in ipairs({ 2.5, 3.5, 5 }) do
        for i = 0, 7 do
            local a = i * math.pi / 4
            local pt = G.Vector3(x + r * math.cos(a), 0, z + r * math.sin(a))
            if builder:CanBuildAtPoint(pt, recipe, 0) then return pt end
        end
    end
end

local placing = nil  -- { recipe, deadline } while waiting for the game to take the materials

local function PlaceNow(player, recipe)
    local pt = FindPlaceSpot(player, recipe)
    local name = RecipeName(recipe)
    if pt == nil then
        Speak("No room for " .. name .. " here. It's paid for: move somewhere open, press " ..
            KeyName("key_craft", "R") .. ", " ..
            "and choose it again.", true)
        return
    end
    player.replica.builder:MakeRecipeAtPoint(recipe, pt, 0, nil)
    Speak("Building " .. name .. ", " .. DirectionToPoint(pt.x, 0, pt.z) .. ".", true)
end

local function CheckPlacing()
    if placing == nil then return end
    local player = G.ThePlayer
    if player.replica.builder:IsBuildBuffered(placing.recipe.name) then
        local recipe = placing.recipe
        placing = nil
        PlaceNow(player, recipe)
    elseif now > placing.deadline then
        Speak("Couldn't build " .. RecipeName(placing.recipe) .. ".", true)
        placing = nil
    end
end

local Screen = G.require("widgets/screen")
local Text = G.require("widgets/text")

local CraftScreen = G.Class(Screen, function(self, player)
    Screen._ctor(self, "DSTAccessCrafting")
    self.player = player
    self.dstaccess_speaks_itself = true
    self.line = self:AddChild(Text(G.UIFONT or G.NEWFONT, 30, ""))  -- for anyone watching
    self.cats = BuildCategories(player)
    self.cat, self.item = 1, 1
    -- The C press that opened the menu may reach it too; letting go of C mustn't close it.
    self.ignore_up = { [KEY_CRAFT] = true }
    self:SayCategory("Crafting. ")
end)

function CraftScreen:Say(text)
    self.line:SetString(text)
    Speak(text, true)
end

function CraftScreen:CurrentLine()
    local recipes = self.cats[self.cat].recipes
    if #recipes == 0 then return "Nothing you can make right now. Press right for other categories." end
    return RecipeLine(self.player, recipes[self.item], self.cat == 1)
end

function CraftScreen:SayCategory(prefix)
    local cat = self.cats[self.cat]
    local ready = 0
    for _, recipe in ipairs(cat.recipes) do
        local _, can = RecipeState(self.player, recipe)
        if can then ready = ready + 1 end
    end
    local head = (self.cat == 1) and (cat.name .. ", " .. #cat.recipes)
        or (cat.name .. ", " .. ready .. " of " .. #cat.recipes .. " ready")
    self:Say((prefix or "") .. head .. ". " .. self:CurrentLine())
end

function CraftScreen:MoveItem(step)
    local n = #self.cats[self.cat].recipes
    if n == 0 then self:Say(self:CurrentLine()) return end
    self.item = math.max(1, math.min(n, self.item + step))
    self:Say(self:CurrentLine())
end

function CraftScreen:MoveCategory(step)
    self.cat = (self.cat - 1 + step) % #self.cats + 1
    self.item = 1
    self:SayCategory()
end

function CraftScreen:Close()
    if self.closed then return end
    self.closed = true
    G.TheFrontEnd:PopScreen(self)
end

-- Close a moment later, once the key is let go, so the same key press doesn't also reach the
-- game underneath (Escape would open the pause menu).
function CraftScreen:CloseSoon()
    if self.closing then return end
    self.closing = true
    if self.inst.DoStaticTaskInTime then
        self.inst:DoStaticTaskInTime(0.05, function() self:Close() end)
    else
        self:Close()
    end
end

function CraftScreen:Make()
    local recipes = self.cats[self.cat].recipes
    local recipe = recipes[self.item]
    if recipe == nil then return end
    local player = self.player
    local builder = player.replica.builder
    local state, can = RecipeState(player, recipe)
    local name = RecipeName(recipe)
    if not can then
        local _, missing = IngredientText(player, recipe)
        if state == "hint" then
            self:Say("Can't make " .. name .. " here. It needs " .. StationFor(recipe) .. " nearby.")
        else
            self:Say("Can't make " .. name .. " yet. " .. (missing or ""))
        end
        return
    end
    if recipe.placer == nil then
        extra.made_at = now
        builder:MakeRecipeFromMenu(recipe, nil)
        self:Say("Making " .. name .. ".")
        return
    end
    -- A structure: pay for it, then put it down next to you once the menu has closed.
    self:CloseSoon()
    extra.made_at = now
    if state == "buffered" then
        PlaceNow(player, recipe)
    else
        builder:BufferBuild(recipe.name)
        placing = { recipe = recipe, deadline = now + 3 }
        CheckPlacing()
    end
end

function CraftScreen:OnRawKey(key, down)
    if self.closed then return true end
    if down then
        if key == G.KEY_UP then self:MoveItem(-1)
        elseif key == G.KEY_DOWN then self:MoveItem(1)
        elseif key == G.KEY_LEFT then self:MoveCategory(-1)
        elseif key == G.KEY_RIGHT then self:MoveCategory(1)
        end
    elseif self.ignore_up[key] then
        self.ignore_up[key] = nil
    else
        if key == G.KEY_ENTER then self:Make()
        elseif key == G.KEY_ESCAPE or key == KEY_CRAFT then
            Speak("Closed crafting.", true)
            self:CloseSoon()
        end
    end
    return true
end

function CraftScreen:OnControl(control, down)
    if not down and control == G.CONTROL_CANCEL and not self.closing then
        Speak("Closed crafting.", true)
        self:CloseSoon()
    end
    return true
end

local function OpenCrafting()
    local player = G.ThePlayer
    if player.replica.builder == nil then return end
    G.TheFrontEnd:PushScreen(CraftScreen(player))
end

------------------------------------------------------------------------------
-- What's said: your character's lines, other characters nearby, and the chat
------------------------------------------------------------------------------

local recently_said = {}  -- text -> time, so a chat line and its speech bubble aren't read twice

-- key: what counts as the same thing (a chat message and its bubble share the message itself).
local function SayOnce(text, interrupt, key)
    local t = UiTime()
    key = key or text
    if recently_said[key] and t - recently_said[key] < 3 then return end
    recently_said[key] = t
    Speak(text, interrupt)
end

-- A talker's script is a string, or a list of lines that each carry a message.
local function ScriptText(script)
    if type(script) == "string" then return script end
    if type(script) ~= "table" then return nil end
    local parts = {}
    for _, line in ipairs(script) do
        if type(line) == "table" and type(line.message) == "string" then parts[#parts + 1] = line.message end
    end
    return #parts > 0 and table.concat(parts, " ") or nil
end

local OTHERS_RADIUS = 10

local function OnTalk(talker, script)
    local inst = talker.inst
    local player = G.ThePlayer
    if inst == nil or player == nil then return end
    local text = ScriptText(script)
    if text == nil or not text:find("%w") then return end
    if inst == player then
        -- Your character's own lines: examining, "I can't do that", "It's getting dark"...
        SayOnce(text)
    elseif OTHERS_SPEECH and inst.Transform and DistanceTo(inst) <= OTHERS_RADIUS then
        SayOnce(NameOf(inst) .. ": " .. text)
    end
end

local Talker = G.require("components/talker")
if Talker and Talker.Say then
    local GameSay = Talker.Say
    Talker.Say = function(self, script, ...)
        Try(OnTalk, self, script)
        return GameSay(self, script, ...)
    end
end

local function OnChat(msg)
    if not CHAT or type(msg) ~= "table" or type(msg.message) ~= "string" then return end
    local types = G.ChatTypes or {}
    if msg.type == types.ChatterMessage then return end  -- creatures' chatter: covered by speech nearby
    local text = msg.message
    if msg.sender and msg.type ~= types.Announcement and msg.type ~= types.SystemMessage then
        text = msg.sender .. ": " .. text
    end
    SayOnce(text, false, msg.message)
end

if G.ChatHistory and G.ChatHistory.AddChatHistoryListener then
    G.ChatHistory:AddChatHistoryListener(function(msg) Try(OnChat, msg) end)
end

------------------------------------------------------------------------------
-- What you get, and what you hold or wear, said when it changes
------------------------------------------------------------------------------

local function AddCounts(counts, container)
    if container == nil then return end
    for i = 1, container:GetNumSlots() do
        local item = container:GetItemInSlot(i)
        if item then
            local name = NameOf(item)
            local stack = item.replica and item.replica.stackable
            counts[name] = (counts[name] or 0) + (stack and stack:StackSize() or 1)
        end
    end
end

local function InventorySnapshot()
    local inv = G.ThePlayer.replica.inventory
    if inv == nil then return nil end
    local counts, worn = {}, {}
    AddCounts(counts, inv)
    if inv.GetOverflowContainer then AddCounts(counts, inv:GetOverflowContainer()) end
    local active = inv:GetActiveItem()
    if active then
        local stack = active.replica and active.replica.stackable
        counts[NameOf(active)] = (counts[NameOf(active)] or 0) + (stack and stack:StackSize() or 1)
    end
    local slots = G.EQUIPSLOTS or {}
    for _, slot in ipairs({ slots.HANDS, slots.HEAD, slots.BODY }) do
        local item = slot and inv:GetEquippedItem(slot)
        worn[slot] = item and NameOf(item) or nil
    end
    return { counts = counts, worn = worn }
end

local WEAR_WORDS = { hands = "Holding", head = "Wearing", body = "Wearing" }

local function Backpack()
    local inv = G.ThePlayer.replica.inventory
    local overflow = inv and inv.GetOverflowContainer and inv:GetOverflowContainer()
    return overflow and overflow.inst or nil
end

-- Open containers other than your own backpack, newest last (open_order, declared near the top).

local function OpenContainers()
    local inv = G.ThePlayer.replica.inventory
    local open = inv and inv:GetOpenContainers() or {}
    local backpack = Backpack()
    local list = {}
    for _, inst in ipairs(open_order) do
        if open[inst] and inst ~= backpack and inst.replica and inst.replica.container then list[#list + 1] = inst end
    end
    for inst in pairs(open) do
        local known = false
        for _, v in ipairs(list) do if v == inst then known = true end end
        if not known and inst ~= backpack and inst.replica and inst.replica.container then list[#list + 1] = inst end
    end
    return list
end

-- quiet: keep track without saying anything (in the mod's menus, which say what they move).
local function CheckInventory(quiet)
    local now_inv = InventorySnapshot()
    if now_inv == nil then return end
    local before = last_inventory
    last_inventory = now_inv
    -- Dying drops everything you carry, before you turn into a ghost: a list of it isn't news.
    local health = G.ThePlayer.replica.health
    local dead = G.ThePlayer:HasTag("playerghost") or (health and health.IsDead and health:IsDead())
    if before == nil or quiet or dead then
        extra.gone = {}
        return
    end
    local parts = {}
    -- What went missing is said a moment later, if it's still missing: on someone else's server a
    -- thing can be nowhere for an instant while it moves.
    local gone_before, gone = extra.gone, {}
    extra.gone = gone
    local slots = G.EQUIPSLOTS or {}
    for _, slot in ipairs({ slots.HANDS, slots.HEAD, slots.BODY }) do
        local was, is = before.worn[slot], now_inv.worn[slot]
        if is ~= was then
            if is then
                parts[#parts + 1] = (WEAR_WORDS[slot] or "Wearing") .. " " .. is
            elseif (now_inv.counts[was] or 0) > (before.counts[was] or 0) then
                parts[#parts + 1] = (slot == slots.HANDS and "Put away " or "Took off ") .. was
            else
                gone[was] = { count = 1, worn = true }  -- broke, burned out or was knocked away
            end
        end
    end
    local gained = {}
    for name, count in pairs(now_inv.counts) do
        -- Something you just took off went back into your pack: that isn't news.
        local unequipped = false
        for _, slot in pairs(before.worn) do if slot == name then unequipped = true end end
        local diff = count - (before.counts[name] or 0)
        if diff > 0 and gone_before[name] then
            diff = diff - gone_before[name].count  -- it was only on its way
            gone_before[name] = nil
        end
        if diff > 0 and not unequipped then gained[#gained + 1] = { name = name, diff = diff, total = count } end
    end
    table.sort(gained, function(a, b) return a.name < b.name end)
    for _, g in ipairs(gained) do
        parts[#parts + 1] = "Got " .. g.diff .. " " .. g.name .. (g.total > g.diff and (", " .. g.total .. " now") or "")
    end
    -- Not what you just made something with, or moved to an open chest: you know that.
    local is_news = now - extra.made_at > 3 and #OpenContainers() == 0
    for name, count in pairs(is_news and before.counts or {}) do
        local diff = count - (now_inv.counts[name] or 0)
        for _, slot in pairs(slots) do
            if now_inv.worn[slot] == name and before.worn[slot] ~= name then diff = 0 end  -- you put it on
        end
        if diff > 0 then gone[name] = { count = diff } end
    end
    local names = {}
    for name in pairs(gone_before) do names[#names + 1] = name end
    table.sort(names)
    for _, name in ipairs(names) do
        local g, left = gone_before[name], now_inv.counts[name] or 0
        if g.worn then
            parts[#parts + 1] = name .. " is gone"
        else
            local text = g.count .. " " .. name
            -- (a hit can knock things out of your pack)
            text = now - extra.hit_at <= 1 and ("Lost " .. text) or (text .. " gone")
            parts[#parts + 1] = text .. ", " .. (left > 0 and left or "none") .. " left"
        end
    end
    if #parts > 0 then Speak(table.concat(parts, ". ")) end
end

------------------------------------------------------------------------------
-- Death and coming back
------------------------------------------------------------------------------


local function CheckGhost()
    local ghost = G.ThePlayer:HasTag("playerghost")
    if was_ghost ~= nil and ghost ~= was_ghost then
        if ghost then
            local screen = ActiveScreen()  -- one of the mod's menus: there's nothing to do in it now
            if screen and screen.dstaccess_speaks_itself and screen.CloseSoon then screen:CloseSoon() end
            Speak("You died. You're a ghost now. To come back, haunt a Touch Stone or a Meat Effigy, " ..
                "or get a friend to use a Telltale Heart on you.", true)
        else
            Speak("You're alive again.", true)
        end
    end
    was_ghost = ghost
end

------------------------------------------------------------------------------
-- Containers: chests, backpacks, the crock pot (O opens a menu for the open one)
------------------------------------------------------------------------------

-- The container's own button (Cook on a crock pot, Spice on Warly's spicer), if it has one.
local function ButtonInfo(inst)
    local widget = inst.replica.container:GetWidget()
    local info = widget and widget.buttoninfo
    return (info and info.fn) and info or nil
end

local function ButtonLabel(inst)
    local info = ButtonInfo(inst)
    return info and type(info.text) == "string" and info.text or "Use"
end

local function ContainerSummary(inst)
    local c = inst.replica.container
    local counts, order, empty = {}, {}, 0
    for i = 1, c:GetNumSlots() do
        local item = c:GetItemInSlot(i)
        if item then
            local name = NameOf(item)
            local stack = item.replica and item.replica.stackable
            if counts[name] == nil then order[#order + 1] = name end
            counts[name] = (counts[name] or 0) + (stack and stack:StackSize() or 1)
        else
            empty = empty + 1
        end
    end
    if #order == 0 then return "Empty, " .. c:GetNumSlots() .. " slots" end
    local parts = {}
    for _, name in ipairs(order) do parts[#parts + 1] = counts[name] .. " " .. name end
    return table.concat(parts, ", ") .. (empty > 0 and (". " .. empty .. " empty") or ". Full")
end

-- What a cooker will make: the game's own top candidates (it picks one of them at random).
local cooking = nil
local function IngredientValues(names)
    cooking = cooking or G.require("cooking")
    -- The game keeps this tally function local to cooking.lua; CalculateRecipe holds it.
    local get = nil
    if G.debug and G.debug.getupvalue and cooking.CalculateRecipe then
        for i = 1, 20 do
            local name, value = G.debug.getupvalue(cooking.CalculateRecipe, i)
            if name == nil then break end
            if name == "GetIngredientValues" then get = value end
        end
    end
    return get and get(names) or nil
end

local function CookPrediction(inst)
    cooking = cooking or G.require("cooking")
    if not (cooking.recipes and cooking.recipes[inst.prefab]) then return "", nil end  -- not a cooker
    local c = inst.replica.container
    local names = {}
    for i = 1, c:GetNumSlots() do
        local item = c:GetItemInSlot(i)
        if item then names[#names + 1] = item.prefab end
    end
    if #names < c:GetNumSlots() then
        return nil, "needs " .. c:GetNumSlots() .. " ingredients, has " .. #names
    end
    local ingdata = IngredientValues(names)
    if ingdata == nil or G.GetCandidateRecipes == nil then return "", nil end
    local products, seen = {}, {}
    for _, recipe in ipairs(G.GetCandidateRecipes(inst.prefab, ingdata)) do
        local name = PrefabName(recipe.name)
        if not seen[name] then seen[name] = true products[#products + 1] = name end
    end
    if #products == 0 then return "", nil end
    return table.concat(products, " or "), nil
end

local function CookLine(inst)
    local label = ButtonLabel(inst)
    local product, missing = CookPrediction(inst)
    if missing then return label .. ": " .. missing end
    if product == "" then return label end
    return label .. ": will make " .. product
end

local ContainerScreen = G.Class(Screen, function(self, player, inst)
    Screen._ctor(self, "DSTAccessContainer")
    self.player, self.box = player, inst  -- (self.inst is the screen's own entity)
    self.dstaccess_speaks_itself = true
    self.line = self:AddChild(Text(G.UIFONT or G.NEWFONT, 30, ""))
    self.side, self.item = 1, 1
    self.ignore_up = { [KEY_CONTAINER] = true }
    self:SaySide()
end)

function ContainerScreen:Say(text)
    self.line:SetString(text)
    Speak(text, true)
end

-- Side 1: the container (and Cook, for a cooker). Side 2: your inventory, then your backpack.
function ContainerScreen:Entries()
    local entries = {}
    if self.side == 1 then
        local c = self.box.replica.container
        for i = 1, c:GetNumSlots() do
            local item = c:GetItemInSlot(i)
            if item then entries[#entries + 1] = { from = c, slot = i, item = item, label = "slot " .. i } end
        end
        if ButtonInfo(self.box) then entries[#entries + 1] = { cook = true } end
    else
        local inv = self.player.replica.inventory
        for i = 1, inv:GetNumSlots() do
            local item = inv:GetItemInSlot(i)
            if item then entries[#entries + 1] = { from = inv, slot = i, item = item, label = "slot " .. i } end
        end
        local backpack = Backpack()
        local bc = backpack and backpack.replica.container
        if bc then
            for i = 1, bc:GetNumSlots() do
                local item = bc:GetItemInSlot(i)
                if item then entries[#entries + 1] = { from = bc, slot = i, item = item, label = "backpack slot " .. i } end
            end
        end
    end
    return entries
end

function ContainerScreen:EntryText(e)
    if e == nil then return self.side == 1 and "Nothing in it." or "You're not carrying anything." end
    if e.cook then return CookLine(self.box) end
    return e.label .. ": " .. ItemText(e.item)
end

function ContainerScreen:SaySide()
    local entries = self:Entries()
    self.item = math.max(1, math.min(self.item, #entries))
    local head = self.side == 1 and (NameOf(self.box) .. ". " .. ContainerSummary(self.box)) or "Your things"
    self:Say(head .. ". " .. self:EntryText(entries[self.item]))
end

function ContainerScreen:MoveItem(step)
    local entries = self:Entries()
    if #entries == 0 then self:Say(self:EntryText(nil)) return end
    self.item = math.max(1, math.min(#entries, self.item + step))
    self:Say(self:EntryText(entries[self.item]))
end

function ContainerScreen:SwitchSide()
    self.side = 3 - self.side
    self.item = 1
    self:SaySide()
end

-- How many of a stack fit in a container (or your pack), by the game's own rules.
-- 0 and true: it's full. 0 and false: it never takes this (logs in a crock pot).
function ContainerScreen:Room(c, item)
    local stack = item.replica.stackable
    local count = stack and stack:StackSize() or 1
    local one_each = c.AcceptsStacks and not c:AcceptsStacks()
    local room = 0
    for i = 1, c:GetNumSlots() do
        local there = c:GetItemInSlot(i)
        if there == nil then
            if c.CanTakeItemInSlot == nil or c:CanTakeItemInSlot(item, i) then
                return one_each and 1 or count
            end
        elseif stack and not one_each and there.prefab == item.prefab and there.replica.stackable then
            room = room + math.max(0, there.replica.stackable:MaxSize() - there.replica.stackable:StackSize())
        end
    end
    return math.min(room, count), c.CanTakeItemInSlot == nil or c:CanTakeItemInSlot(item) == true
end

function ContainerScreen:Use()
    local entries = self:Entries()
    local e = entries[self.item]
    if e == nil then return end
    if e.cook then
        local info = ButtonInfo(self.box)
        local label = ButtonLabel(self.box)
        local product, missing = CookPrediction(self.box)
        if info.validfn and not info.validfn(self.box) then
            local c = self.box.replica.container
            local empty = c.IsEmpty and c:IsEmpty()
            self:Say("Can't " .. label:lower() .. " yet: " .. (missing or (empty and "it's empty") or "it isn't ready") .. ".")
            return
        end
        -- The same as pressing the container's button.
        info.fn(self.box, self.player)
        if label == (G.STRINGS.ACTIONS and G.STRINGS.ACTIONS.COOK) then
            self:Say((product and product ~= "") and ("Cooking. It will make " .. product .. ".") or "Cooking.")
        else
            self:Say(label .. "." .. ((product and product ~= "") and (" It will make " .. product .. ".") or ""))
        end
        self:CloseSoon()
        return
    end
    -- The same as a shift-click: the whole stack goes to the other side.
    -- Say only what really moves: a pot takes one a slot, and not everything goes in it.
    local text = ItemText(e.item)
    local count = e.item.replica.stackable and e.item.replica.stackable:StackSize() or 1
    local function Moved(room) return room < count and (room .. " of " .. text) or text end
    if self.side == 1 then
        local inv = self.player.replica.inventory
        local backpack = Backpack()
        local dest = inv:IsOpenedBy(self.player) and self.player or backpack
        local room = self:Room(inv, e.item)
        if backpack and backpack ~= self.box and backpack.replica.container then
            room = math.min(count, room + self:Room(backpack.replica.container, e.item))
        end
        if room == 0 then self:Say("No room for " .. NameOf(e.item) .. ".") return end
        e.from:MoveItemFromAllOfSlot(e.slot, dest)
        self:Say("Took " .. Moved(room) .. ".")
    else
        local room, full = self:Room(self.box.replica.container, e.item)
        if room == 0 then
            self:Say(full and (NameOf(self.box) .. " is full.") or (NameOf(e.item) .. " can't go in " .. NameOf(self.box) .. "."))
            return
        end
        e.from:MoveItemFromAllOfSlot(e.slot, self.box)
        self:Say("Put " .. Moved(room) .. " in " .. NameOf(self.box) .. ".")
    end
end

function ContainerScreen:Close()
    if self.closed then return end
    self.closed = true
    G.TheFrontEnd:PopScreen(self)
end

-- Close a moment later, once the key is let go (as the crafting menu does).
function ContainerScreen:CloseSoon()
    if self.closing then return end
    self.closing = true
    if self.inst.DoStaticTaskInTime then
        self.inst:DoStaticTaskInTime(0.05, function() self:Close() end)
    else
        self:Close()
    end
end

function ContainerScreen:OnRawKey(key, down)
    if self.closed or self.closing then return true end
    -- The container can close under you (someone else, or it burned): leave the menu too.
    local open = self.player.replica.inventory:GetOpenContainers() or {}
    if not open[self.box] then
        Speak(NameOf(self.box) .. " closed.", true)
        self:CloseSoon()
        return true
    end
    if down then
        if key == G.KEY_UP then self:MoveItem(-1)
        elseif key == G.KEY_DOWN then self:MoveItem(1)
        elseif key == G.KEY_LEFT or key == G.KEY_RIGHT then self:SwitchSide()
        end
    elseif self.ignore_up[key] then
        self.ignore_up[key] = nil
    elseif key == G.KEY_ENTER then
        self:Use()
    elseif key == G.KEY_ESCAPE or key == KEY_CONTAINER then
        Speak("Closed the menu.", true)
        self:CloseSoon()
    end
    return true
end

function ContainerScreen:OnControl(control, down)
    if not down and control == G.CONTROL_CANCEL and not self.closing then
        Speak("Closed the menu.", true)
        self:CloseSoon()
    end
    return true
end

local function OpenContainerMenu()
    local list = OpenContainers()
    local inst = list[#list]
    if inst == nil then
        Speak("Nothing open. Walk to a chest with " .. KeyName("key_go", "G") .. ", then press " .. KeyName("key_go", "G") .. " again to open it.", true)
        return
    end
    G.TheFrontEnd:PushScreen(ContainerScreen(G.ThePlayer, inst))
end

-- Say when a container opens (with what's in it) and closes (was_open, declared near the top).

local function CheckContainers()
    local now_open = {}
    for _, inst in ipairs(OpenContainers()) do
        now_open[inst] = true
        if not was_open[inst] then
            open_order[#open_order + 1] = inst
            local how = ButtonInfo(inst) and ("put things in and " .. ButtonLabel(inst):lower()) or "move things"
            Speak("Opened " .. NameOf(inst) .. ". " .. ContainerSummary(inst) .. ". Press " ..
                KeyName("key_container", "O") .. " to " .. how .. ".")
        end
    end
    for inst in pairs(was_open) do
        if not now_open[inst] then
            Speak("Closed " .. NameOf(inst) .. ".")
            -- Its menu goes too, straight away (someone else closed it, or it burned).
            local screen = G.TheFrontEnd:GetActiveScreen()
            if screen and screen.box == inst and screen.CloseSoon then screen:CloseSoon() end
            for i = #open_order, 1, -1 do if open_order[i] == inst then table.remove(open_order, i) end end
        end
    end
    was_open = now_open
end

------------------------------------------------------------------------------
-- A plain list menu: Up/Down choose, Enter does it, Escape (or the key that opened it) closes
------------------------------------------------------------------------------

local ListScreen = G.Class(Screen, function(self, title, entries, key)
    Screen._ctor(self, "DSTAccessList")
    self.entries, self.index, self.key = entries, 1, key
    self.dstaccess_speaks_itself = true
    self.line = self:AddChild(Text(G.UIFONT or G.NEWFONT, 30, ""))
    self.ignore_up = { [key] = true }
    self:Say(title .. ". " .. entries[1].text)
end)

function ListScreen:Say(text)
    self.line:SetString(text)
    Speak(text, true)
end

function ListScreen:Close()
    if self.closed then return end
    self.closed = true
    G.TheFrontEnd:PopScreen(self)
end

function ListScreen:CloseSoon()
    if self.closing then return end
    self.closing = true
    if self.inst.DoStaticTaskInTime then
        self.inst:DoStaticTaskInTime(0.05, function() self:Close() end)
    else
        self:Close()
    end
end

function ListScreen:OnRawKey(key, down)
    if self.closed or self.closing then return true end
    if down then
        if key == G.KEY_UP or key == G.KEY_DOWN then
            self.index = math.max(1, math.min(#self.entries, self.index + (key == G.KEY_UP and -1 or 1)))
            self:Say(self.entries[self.index].text)
        end
    elseif self.ignore_up[key] then
        self.ignore_up[key] = nil
    elseif key == G.KEY_ENTER then
        self:CloseSoon()
        self.entries[self.index].fn()
    elseif key == G.KEY_ESCAPE or key == self.key then
        Speak("Closed the menu.", true)
        self:CloseSoon()
    end
    return true
end

function ListScreen:OnControl(control, down)
    if not down and control == G.CONTROL_CANCEL and not self.closing then
        Speak("Closed the menu.", true)
        self:CloseSoon()
    end
    return true
end

------------------------------------------------------------------------------
-- Using something you carry on the chosen thing (I): fuel a fire, feed, give, plant...
------------------------------------------------------------------------------

local function CarriedItems()
    local list = {}
    local inv = G.ThePlayer.replica.inventory
    if inv == nil then return list end
    for i = 1, inv:GetNumSlots() do
        local item = inv:GetItemInSlot(i)
        if item then list[#list + 1] = item end
    end
    local backpack = Backpack()
    local bc = backpack and backpack.replica.container
    if bc then
        for i = 1, bc:GetNumSlots() do
            local item = bc:GetItemInSlot(i)
            if item then list[#list + 1] = item end
        end
    end
    return list
end

-- The same as a controller's "use item on" button: the item stays in your pack, and the
-- server walks you over and does it, with the server's own checks.
local function UseItemOn(item, act)
    local player = G.ThePlayer
    local pc = player.components.playercontroller
    if pc.ismastersim then
        player.components.inventory:ControllerUseItemOnSceneFromInvTile(item, act.target, act.action.code, act.action.mod_name)
    else
        pc:DoActionAutoEquip(act)
        pc:RemoteControllerUseItemOnSceneFromInvTile(act, item)
    end
end

local function OpenUseMenu()
    local info = scan.items[scan.index]
    if chosen ~= "thing" or info == nil then
        Speak("Nothing chosen. Press " .. KeyName("key_scan", "K") .. ", then " .. KeyName("key_next", "N") ..
            ", to choose what to use something on.", true)
        return
    end
    local target = info.ent
    if not (target.IsValid and target:IsValid()) then
        Speak(info.name .. " is gone.", true)
        return
    end
    local pc = G.ThePlayer.components.playercontroller
    if pc == nil or pc.GetItemUseAction == nil then return end
    local entries = {}
    for _, item in ipairs(CarriedItems()) do
        -- The game's own choice of what this item does to that thing (what a controller would do).
        -- (one at a time, so one odd item, say from another mod, can't break the whole list)
        local ok, act = pcall(pc.GetItemUseAction, pc, item, target)
        if ok and act and act.action ~= G.ACTIONS.DROP and act.action ~= G.ACTIONS.UNEQUIP then
            local verb = act:GetActionString()
            entries[#entries + 1] = {
                text = verb .. ": " .. ItemText(item),
                fn = function()
                    if not target:IsValid() then Speak(info.name .. " is gone.", true) return end
                    UseItemOn(item, act)
                    Speak(verb .. ": " .. NameOf(item) .. " on " .. info.name .. ".", true)
                end,
            }
        end
    end
    if #entries == 0 then
        Speak("Nothing you carry can be used on " .. info.name .. ".", true)
        return
    end
    G.TheFrontEnd:PushScreen(ListScreen("Use on " .. info.name, entries, KEY_EXAMINE))
end

------------------------------------------------------------------------------
-- Other players (P): where they are, then N / B / G / V / I work on them like anything else
------------------------------------------------------------------------------

local function SayPlayers()
    local me = G.ThePlayer
    local items, seen = {}, {}
    for _, p in ipairs(G.AllPlayers or {}) do
        if p ~= me and p.IsValid and p:IsValid() and p.Transform then
            local name = NameOf(p)
            if p:HasTag("playerghost") then name = name .. ", a ghost" end
            items[#items + 1] = { name = name, ent = p, count = 1, dist = DistanceTo(p) }
            if p.userid then seen[p.userid] = true end
        end
    end
    table.sort(items, function(a, b) return a.dist < b.dist end)
    -- Everyone on the server, for the ones too far away for your game to know where they are.
    local far = {}
    local clients = G.GetPlayerClientTable and G.GetPlayerClientTable() or {}
    for _, c in ipairs(clients) do
        if c.userid and c.userid ~= me.userid and not seen[c.userid] and c.name then far[#far + 1] = c.name end
    end
    if #items == 0 and #far == 0 then
        Speak("No one else is here.", true)
        return
    end
    local parts = {}
    if #items > 0 then
        scan.items, scan.index, chosen = items, 1, "thing"
        for _, info in ipairs(items) do parts[#parts + 1] = Describe(info) end
    end
    if #far > 0 then parts[#parts + 1] = "Far away or in the caves: " .. table.concat(far, ", ") end
    Speak(table.concat(parts, ". "), true)
end

------------------------------------------------------------------------------
-- A new day, said when it starts, with how long the season has left
------------------------------------------------------------------------------

local function CheckDay()
    local state = G.TheWorld.state
    local cycles = state.cycles
    if last_day ~= nil and cycles ~= nil and cycles > last_day then
        local text = "Day " .. (cycles + 1) .. "."
        if state.season and state.remainingdaysinseason then
            local days = Round(state.remainingdaysinseason)
            local season = state.season:gsub("^%l", string.upper)
            text = text .. " " .. (days <= 1 and ("Last day of " .. season:lower() .. ".")
                or (days .. " days of " .. season:lower() .. " left."))
        end
        Speak(text)
    end
    last_day = cycles
end

------------------------------------------------------------------------------
-- Naming a saved place (Shift + X): type the name, Enter saves it, Escape keeps the old one
------------------------------------------------------------------------------

local SPOKEN_CHARS = { [" "] = "space", ["."] = "dot", [","] = "comma", ["-"] = "dash", ["'"] = "apostrophe" }

local NameScreen = G.Class(Screen, function(self, place)
    Screen._ctor(self, "DSTAccessName")
    self.place, self.text = place, ""
    self.dstaccess_speaks_itself = true
    self.line = self:AddChild(Text(G.UIFONT or G.NEWFONT, 30, ""))
    self.ignore_up = { [KEY_MARK] = true }
    -- As the game's own text boxes do while you type: debug keys off.
    if G.TheInput.EnableDebugToggle then G.TheInput:EnableDebugToggle(false) end
    self:Say("Name for " .. place.name .. ". Type it, then press Enter. Escape keeps the old name.")
end)

function NameScreen:Say(text)
    self.line:SetString(text)
    Speak(text, true)
end

function NameScreen:OnTextInput(text)
    if self.closing or #self.text >= 40 then return end
    if text:find("^[%w%s%.,'%-]$") then
        self.text = self.text .. text
        self:Say(SPOKEN_CHARS[text] or text)
    end
end

function NameScreen:Finish(save)
    if self.closing then return end
    self.closing = true
    local name = self.text:gsub("^%s+", ""):gsub("%s+$", "")
    if save and name ~= "" then
        self.place.name = name
        SavePlaces()
        Speak("Named it " .. name .. ".", true)
    else
        Speak("Kept the name " .. self.place.name .. ".", true)
    end
    if G.TheInput.EnableDebugToggle then G.TheInput:EnableDebugToggle(true) end
    if self.inst.DoStaticTaskInTime then
        self.inst:DoStaticTaskInTime(0.05, function() G.TheFrontEnd:PopScreen(self) end)
    else
        G.TheFrontEnd:PopScreen(self)
    end
end

function NameScreen:OnRawKey(key, down)
    if self.closing then return true end
    if down then
        if key == G.KEY_BACKSPACE then
            if #self.text > 0 then
                local last = self.text:sub(-1)
                self.text = self.text:sub(1, -2)
                self:Say("Deleted " .. (SPOKEN_CHARS[last] or last))
            else
                self:Say("Empty")
            end
        end
    elseif self.ignore_up[key] then
        self.ignore_up[key] = nil
    elseif key == G.KEY_ENTER then
        self:Finish(true)
    elseif key == G.KEY_ESCAPE then
        self:Finish(false)
    end
    return true
end

function NameScreen:OnControl(control, down)
    return true  -- typing letters mustn't also walk or act in the game
end

local function NamePlace()
    local x, z = PlayerXZ()
    local place = nil
    for _, p in ipairs(places) do
        if Dist(x, z, p.x, p.z) < 4 then place = p end
    end
    if place == nil and chosen == "place" then place = places[place_index] end
    if place == nil then
        Speak("No saved place here. Press " .. KeyName("key_mark", "X") .. " to save one first, or choose one with " ..
            KeyName("key_places", "Z") .. ".", true)
        return
    end
    G.TheFrontEnd:PushScreen(NameScreen(place))
end

------------------------------------------------------------------------------
-- The mod's menus never crash the game: an unexpected error closes the menu and says so
------------------------------------------------------------------------------

local function Guard(ScreenClass)
    for _, method in ipairs({ "OnRawKey", "OnControl", "OnTextInput", "OnUpdate" }) do
        local fn = rawget(ScreenClass, method)
        if fn then
            ScreenClass[method] = function(self, ...)
                local ok, result = G.pcall(fn, self, ...)
                if ok then return result end
                G.print(TAG .. "-error " .. tostring(result))
                if not self.dstaccess_failed then
                    self.dstaccess_failed = true
                    if G.TheInput.EnableDebugToggle then G.TheInput:EnableDebugToggle(true) end
                    Speak("Something went wrong in this menu, so it closed.", true)
                    G.pcall(function() G.TheFrontEnd:PopScreen(self) end)
                end
                return true
            end
        end
    end
end

for _, ScreenClass in ipairs({ CraftScreen, ContainerScreen, ListScreen, NameScreen }) do Guard(ScreenClass) end

------------------------------------------------------------------------------
-- Keys
------------------------------------------------------------------------------

local function GameKey(fn)
    return function()
        if InGameplay() then Try(fn) end
    end
end

-- H says how you are; Shift+H, the keys.
G.TheInput:AddKeyDownHandler(KEY_STATUS, GameKey(function()
    if G.TheInput:IsKeyDown(G.KEY_SHIFT) then SayKeys() else SayStatus() end
end))
G.TheInput:AddKeyDownHandler(KEY_INVENTORY, GameKey(SayInventory))
-- K scans things; Shift+K, players.
G.TheInput:AddKeyDownHandler(KEY_SCAN, GameKey(function()
    if G.TheInput:IsKeyDown(G.KEY_SHIFT) then SayPlayers() else SayNearby() end
end))
G.TheInput:AddKeyDownHandler(KEY_TIME, GameKey(SayTime))
G.TheInput:AddKeyDownHandler(KEY_NEXT, GameKey(function() SayScanStep(1) end))
G.TheInput:AddKeyDownHandler(KEY_PREV, GameKey(function() SayScanStep(-1) end))
G.TheInput:AddKeyDownHandler(KEY_GO, GameKey(GoToChosen))
G.TheInput:AddKeyDownHandler(KEY_CRAFT, GameKey(OpenCrafting))
G.TheInput:AddKeyDownHandler(KEY_DANGER, GameKey(SayDangers))
-- X saves a place; Shift + X names one.
G.TheInput:AddKeyDownHandler(KEY_MARK, GameKey(function()
    if G.TheInput:IsKeyDown(G.KEY_SHIFT) then NamePlace() else MarkPlace() end
end))
G.TheInput:AddKeyDownHandler(KEY_PLACES, GameKey(SayPlaceStep))
-- V examines the chosen thing; Shift+V uses something you carry on it.
G.TheInput:AddKeyDownHandler(KEY_EXAMINE, GameKey(function()
    if G.TheInput:IsKeyDown(G.KEY_SHIFT) then OpenUseMenu() else ExamineChosen() end
end))
G.TheInput:AddKeyDownHandler(KEY_CONTAINER, GameKey(OpenContainerMenu))

-- Four times a second while playing: arrival, building, and what Space will do.
Tick = function()
    now = now + 0.25
    Try(CheckWalk)
    Try(CheckPlacing)
    -- In the game, or in one of the mod's own menus: danger doesn't wait for you to close a menu.
    local playing = InGameplay()
    local screen = ActiveScreen()
    local in_menu = not playing and G.ThePlayer ~= nil and screen ~= nil and screen.dstaccess_speaks_itself == true
    if playing or in_menu then
        if DANGER_ALERTS then Try(CheckDanger) end
        Try(CheckHit)
        if WARNINGS then
            Try(CheckLight)
            Try(CheckTemperature)
        end
        Try(CheckArea)
        -- The menus for chests and for using things say what they move themselves.
        if INVENTORY_NEWS then Try(CheckInventory, in_menu and screen.name ~= "DSTAccessCrafting") end
        Try(CheckContainers)
        Try(CheckDay)
        Try(CheckGhost)
    end
    if ACTION_HINTS and InGameplay() then CheckHint() end
end

if MENU_KEYS then
    local function moved() return game_moved_at end
    local function accepted() return game_accepted_at end
    local function Move(dir)
        return function()
            if InGameplay() or IsTyping() then return end
            UnlessGameDid(function() MenuMove(dir) end, moved)
        end
    end
    G.TheInput:AddKeyDownHandler(G.KEY_UP, Move(G.MOVE_UP))
    G.TheInput:AddKeyDownHandler(G.KEY_DOWN, Move(G.MOVE_DOWN))
    G.TheInput:AddKeyDownHandler(G.KEY_LEFT, Move(G.MOVE_LEFT))
    G.TheInput:AddKeyDownHandler(G.KEY_RIGHT, Move(G.MOVE_RIGHT))
    G.TheInput:AddKeyDownHandler(G.KEY_ENTER, function()
        if InGameplay() then return end
        -- While typing, Enter ends it (or starts a new line, in a box that has lines).
        local typing = IsTyping()
        UnlessGameDid(function()
            if typing and (not IsTyping() or FocusHasLines()) then return end
            MenuAccept()
        end, accepted)
    end)
    G.TheInput:AddKeyDownHandler(G.KEY_TAB, function()
        if InGameplay() then return end
        -- Ctrl+Tab goes back. (So does Shift+Tab, but that also opens Steam's overlay.)
        local back = G.TheInput:IsKeyDown(G.KEY_CTRL) or G.TheInput:IsKeyDown(G.KEY_SHIFT)
        Try(TabInMenu, back and -1 or 1)
    end)
end

Speak("DST Access loaded.", true)
