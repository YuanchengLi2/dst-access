# DST Access

DST Access lets you play **Don't Starve Together** with a screen reader. It's free, for Windows and the Steam version of the game, and made by Billion Ways.

It reads the menus, tells you what's around you and which way it is, walks you to things, warns you about danger and the dark, and gives you a spoken crafting menu. It speaks through NVDA, or the Windows voice if no screen reader is running. JAWS and a few other screen readers should work too, but only NVDA has been tested. Only you need it: you can join any server, and other players don't have to install anything.

**This is a test version, and no blind player has tried it yet.** It has been played with only the keyboard, in worlds hosted on the same computer. Playing on other people's servers has only been tested outside the game. If something is confusing, too chatty or silent when it shouldn't be, please [open an issue](https://github.com/YuanchengLi2/dst-access/issues).

## Install

1. Download **DST Access.exe** from the [latest release](https://github.com/YuanchengLi2/dst-access/releases/latest).
2. Open it. Windows may say "Windows protected your PC", because the program isn't signed. Press Tab to **More info** and press Enter, then Tab to **Run anyway** and press Enter.
3. The first time, it asks to add the mod to the game. Press Enter.
4. Start Don't Starve Together. If it was already open, close it and start it again.
5. A notice says that mods are on. Press Enter on **I understand**.

Each time you play, open DST Access and keep its window open. It doesn't matter whether you start it before or after the game. To stop it, close its window with Alt+F4. When you download a newer version, opening it updates the mod too.

If you change Steam's folder and it can't find the game, it asks you for the folder.

## Your first few minutes

1. In the main menu, Tab goes to the next button and Enter presses it. Choose **Host Game** and make a world.
2. In the world, press **K** to hear what's around you. **N** and **B** go through the list.
3. Press **G** to walk to the thing you chose. When you're there, press **G** again to use it: pick it, chop it, open it.
4. Pick up twigs and flint, then press **R** to craft an axe.
5. Before night, make a torch or a campfire. Standing in the dark gets you attacked.

**Shift+H** lists all the keys at any time.

## Keys in the game

About you:
- **H**: health, hunger, sanity and temperature
- **J**: what you're holding, wearing and carrying
- **L**: the day, the time of day, the season, and where you are

Getting around:
- **K**: the nearest things around you, with direction and walking time
- **N** and **B**: the next and previous thing from that list
- **G**: walk to it. Press it again when you're there to use it
- **V**: examine it. Your character says what it is
- **Shift+V**: use something you carry on it: fuel a fire, feed, give, plant
- **X**: save where you're standing as a place. The first is called Base. **Shift+X** names it
- **Z**: go through your saved places, then **G** walks there. Pressing **X** twice on a place deletes it

Doing things:
- **Space**: the game's own action key. The mod says what it will do whenever that changes
- **1 to 0**: use, eat or equip what's in that slot
- **R**: the crafting menu. Left and right change category, up and down choose, Enter makes it, Escape closes it
- **O**: the menu for a chest or crock pot you have open. Up and down choose, left and right switch between it and your things, Enter moves the item or presses Cook

Danger and other people:
- **T**: enemies nearby, and whether they're coming for you
- **F**: attack. Hold it to keep fighting
- **Shift+K**: where the other players are

## Keys in menus

- **Tab** and **Ctrl+Tab**: the next and previous control. A list is one stop
- **Arrow keys**: move around, go through a list, or change a setting
- **Enter**: press the button, tick the box, or start and finish typing
- **Escape**: back

You don't need the mouse. If it moves, it takes over until you press a key.

## What it says by itself

- Enemies coming for you, bosses, and being hit
- Dusk, night, standing in the dark, cold, heat, hunger, low health and low sanity
- What you pick up, lose, hold or wear
- What your character says, and other players' chat
- The kind of area you walk into, each new day, dying and coming back

## Settings

The keys, and what's said by itself, can be changed in the game: **Mods**, then **DST Access (screen reader)**, then its settings.

## What it changes on your computer

It adds a `dst-access` folder to the game's `mods` folder, and four lines at the end of `modsettings.lua` there, which keep the mod turned on and skip the game's extra warning about mods that aren't from the Steam Workshop. It doesn't use the internet or collect anything.

To take it all out, close DST Access, press Windows+R, and run it with `--uninstall` after its path:
`"C:\path\to\DST Access.exe" --uninstall`

## For developers

[DEVELOPING.md](DEVELOPING.md) has the tests and the build, and [DESIGN.md](DESIGN.md) explains how it works. The code is under the [MIT license](LICENSE); [THIRD-PARTY.md](THIRD-PARTY.md) lists what the program bundles. DST Access isn't made by or connected to Klei Entertainment.
