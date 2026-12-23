name = "DST Access (screen reader)"
description = [[Makes Don't Starve Together playable with a screen reader.

Speaks menus, your status, the time, your inventory and what's around you, and warns you when night is coming. Walks you to things you choose, says what the action key will do, and reads the crafting menu.

Needs the DST Access speaker app running alongside the game.

Keys (change them in this mod's settings):
H  health, hunger and sanity (Shift+H: all the keys)
J  inventory
K  what's around you
N / B  next / previous thing from that list
G  walk to it; again when you're there: use it
F  the game's own attack key
R  crafting menu (arrows choose, Enter makes, Escape closes)
T  what's dangerous nearby
X  save where you are as a place (the first is "Base")
Z  go through saved places (then G walks there); X twice on a saved place deletes it; Shift+X names it
V  examine the chosen thing (your character says what it is)
Shift+V  use something you carry on the chosen thing: fuel a fire, feed, give, plant
Shift+K  other players: where they are (then N, G and V work on them)
O  menu for an open chest, backpack or crock pot: up/down to pick, left/right to switch sides, Enter to move or cook
1-0  the game's own keys: use, eat or equip what's in that slot
L  day, time and season
Space (the game's action key) is said whenever what it does changes.
Said automatically: enemies coming for you, bosses, getting hit, darkness, cold and heat, the area you walk into, what your character says, chat, what you pick up or put on, dying or coming back, chests opening and closing, and each new day.]]
author = "Billion Ways"
version = "0.8.1"

api_version = 10
dst_compatible = true
dont_starve_compatible = false
reign_of_giants_compatible = false

-- Only the blind player needs this mod, so they can join any server.
client_only_mod = true
all_clients_require_mod = false

local function key_options()
    local keys = {}
    local letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    for i = 1, #letters do
        local c = letters:sub(i, i)
        keys[#keys + 1] = { description = c, data = c }
    end
    for i = 1, 12 do
        keys[#keys + 1] = { description = "F" .. i, data = "F" .. i }
    end
    return keys
end

configuration_options = {
    { name = "key_status",    label = "Status key",    hover = "Health, hunger and sanity.",   options = key_options(), default = "H" },
    { name = "key_inventory", label = "Inventory key", hover = "What you're carrying.",         options = key_options(), default = "J" },
    { name = "key_scan",      label = "Scan key",      hover = "The nearest things around you.", options = key_options(), default = "K" },
    { name = "key_time",      label = "Time key",      hover = "Day, time of day and season.",  options = key_options(), default = "L" },
    { name = "key_next",      label = "Next thing key", hover = "The next thing from the last scan.", options = key_options(), default = "N" },
    { name = "key_prev",      label = "Previous thing key", hover = "The previous thing from the last scan.", options = key_options(), default = "B" },
    { name = "key_go",        label = "Go key",        hover = "Walk to the chosen thing, and use it once you're there.",     options = key_options(), default = "G" },
    { name = "key_danger",    label = "Danger key",    hover = "What's dangerous nearby.",      options = key_options(), default = "T" },
    { name = "key_mark",      label = "Save place key", hover = "Save where you stand as a place.", options = key_options(), default = "X" },
    { name = "key_places",    label = "Places key",    hover = "Go through your saved places.", options = key_options(), default = "Z" },
    { name = "key_examine",   label = "Examine key",   hover = "Examine the thing you chose with N / B.", options = key_options(), default = "V" },
    { name = "key_container", label = "Chest key",     hover = "Open a menu for the chest or crock pot you have open.", options = key_options(), default = "O" },
    { name = "key_craft",     label = "Crafting key",  hover = "Open the spoken crafting menu. (C is the game's own crafting menu.)", options = key_options(), default = "R" },
    {
        name = "menu_keys", label = "Arrow keys in menus",
        hover = "Arrow keys move between buttons and Enter presses them. Turn off if the game already does this.",
        options = { { description = "On", data = true }, { description = "Off", data = false } },
        default = true,
    },
    {
        name = "action_hints", label = "Say what Space does",
        hover = "When what the action key will do changes, say it (\"Space: Chop Evergreen\").",
        options = { { description = "On", data = true }, { description = "Off", data = false } },
        default = true,
    },
    {
        name = "chat", label = "Read chat",
        hover = "Read other players' chat and server announcements.",
        options = { { description = "On", data = true }, { description = "Off", data = false } },
        default = true,
    },
    {
        name = "others_speech", label = "Read others' speech",
        hover = "Also read what characters and creatures near you say (pigs, other players' characters).",
        options = { { description = "On", data = true }, { description = "Off", data = false } },
        default = false,
    },
    {
        name = "inventory_news", label = "Say what you get",
        hover = "Say what you pick up, and what you hold or wear when it changes.",
        options = { { description = "On", data = true }, { description = "Off", data = false } },
        default = true,
    },
    {
        name = "danger_alerts", label = "Enemy alerts",
        hover = "Say enemies when they come near or come for you, and bosses when they appear.",
        options = { { description = "On", data = true }, { description = "Off", data = false } },
        default = true,
    },
    {
        name = "warnings", label = "Spoken warnings",
        hover = "Speak dusk, night, darkness, cold, heat, hunger, low health and low sanity automatically.",
        options = { { description = "On", data = true }, { description = "Off", data = false } },
        default = true,
    },
}
