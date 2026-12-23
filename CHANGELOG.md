# Changes

**Version 0.8.1** (Dec 23, 2026) talks less, after reading through everything 0.8.0 said in the real game. It passes the offline tests; it hasn't run in the real game.
- **Joining a world** takes about 5 seconds to say, not 20. The keys moved to Shift+H. Before, a warning about something nearby had to wait behind the whole list.
- **Recipes** don't say the same ingredients twice when all are missing, or "Can make" on every line of "Can make now".
- **The title screen** says the game's name instead of a build number.
- **One download sets everything up.** DST Access.exe has the mod inside. The first time, it asks and then adds the mod to the game and turns it on, because the game's own Mods screen can't be heard until the mod is running. Newer versions update it, and `--uninstall` takes it out.

**Version 0.8.0** (Dec 23, 2026) comes from a longer play test of 0.7.1 in the real game, and was retried there in a world you host.

New and fixed:
- **G again uses the thing you walked to.** Space takes whatever is nearest, which could be the tree beside the crock pot. Pressing G once you're there does what a left click on it would do: open, harvest, chop, attack. When that's different from what Space would do, the mod says so: "At Crock Pot. G again: Open."
- **The attack key (F) is mentioned** in the list of keys, in the T list, and the first time something comes for you.
- **Losing things is said:** "6 Cut Grass gone, none left", "Lost 1 Twigs" when a hit knocks them out of your pack, and "Torch is gone" when it burns out.
- **The crafting menu says when the thing is made** ("Holding Axe"), and closes by itself if you die.
- **Chests and pots say what really moves:** "Put 1 of 6 Berries in Crock Pot", "Log can't go in Crock Pot", "Crock Pot is full". Before, it said "Put 6 Log" when nothing had moved.
- **H as a ghost** says how to come back. J reads "Slot 1: 2 Twigs. Slot 3: ..." so the numbers can't run together.

How it was tested: the key presses came from a small temporary test mod inside the game, not a real keyboard, and the speech was read as text, not listened to. Worked: opening a saved world, G twice on a crock pot and a chest, cooking and harvesting, crafting an axe, a torch burning out, night and darkness, dying and coming back, the pause menu and Disconnect. Only checked by the offline tests: the F hints, "Lost ..." after a hit, "is full" and "No room for ...", and everything on other people's servers.

**Version 0.7.1** (Dec 22, 2026) fixes what the first keyboard-only play test in the real game found. Its fixes were confirmed in the real game on Dec 23.

What worked in the real game with 0.7.0, keyboard only: hosting a world from the main menu, choosing Wilson, H, J, K, L and T, choosing things with N and walking to them with G, the Space hint, picking a sapling ("Got 1 Twigs"), V, the crafting menu, the pause menu, and leaving the world and quitting. Directions matched the screen: "down right" was down and to the right.

Fixed:
- **Saved worlds can be opened.** The rows on "Your worlds" weren't read or reachable. Now each says its name and "1 of 2", and right goes to its Manage World button.
- **Ctrl+Tab goes back.** Shift+Tab also opens Steam's overlay.
- **A nudge of the mouse no longer loses your place.** The mouse takes over only after a real movement, and Tab carries on from where you were.
- **Enter says what it changed** ("Local Only, selected").
- **Lists are one Tab stop,** and lines say where they are ("3 of 23"). The arrows move in the list. In world setup, Tab goes along the settings on a line and Down goes to the next line.
- **The wardrobe says real names** ("Wilson, the usual look", "Body", "Hands") instead of code names.
- **The main menu's news has names** ("News 2 of 4") instead of "Button without a name" and "goto url".

**Version 0.7.0** (Dec 22, 2026) makes the menus work from the keyboard. Until now they mostly didn't: the game follows the mouse, so every frame it put focus back under the pointer, and Enter could only press each screen's first button. This was found by running the game's own menu screens offline (not in the real game yet).

- **Focus stays where you put it.** The keyboard leads until you move the mouse, and any menu key takes it back.
- **Every control can be reached.** Tab and Ctrl+Tab go through the whole screen in reading order. Arrows go up, down, left and right, also where the game only connected controls for controllers, and they scroll long lists.
- **Controls say what they are:** "Players: 6", "Remember my choice, not checked", "Name text box, Tester's World", "Apply, unavailable", with the game's explanation if it has one. Left and right change a setting and say the new value.
- **Typing is echoed**, including what Backspace deletes. Passwords are only ever "star".
- **Choosing a survivor** says their name, title and what they're good at.
- **Tested on the game's own screens:** main menu, play style, caves, world setup, settings, browse games, mods and the lobby. The tests host a world from the main menu to world setup, type a name and password, and pick a survivor. Version 0.6.1 fails all of the menu tests.

**Version 0.6.1** (Dec 22, 2026) is a hardening pass: no new features, and it fixes problems the offline tests had hidden. Three things found them:
- an independent review of the mod against the game's scripts;
- a stress test that does thousands of random key presses and world changes on the game's own code;
- a strict copy of the environment the game runs mods in.

**Would have broken in the real game (fixed):**
- **The mod would not have loaded.** The game gives a mod only a few of Lua's basics (`mods.lua` `CreateEnvironment`), and 0.3 to 0.6 used `tonumber`, `pcall` and `rawget` directly. Saved places, the crafting menu and Shift+V would all have failed, and the 0.6.1 menu guard would have stopped the mod loading at all. The tests now run the mod in an environment exactly as strict as the game's. A bytecode check also fails on any name the mod reads that a mod can't see, including on lines no test reaches.
- **I and P are game keys:** I inspects yourself (`constants.lua`: `CONTROL_INSPECT_SELF -- [I]`) and P pauses the server. Using things moved to Shift+V and players to Shift+K, and a test now fails if any mod key is one of the game's default keys.
- **"Hit!" every second while starving or freezing.** Hits now come from the game's "attacked" event, which also reaches other players' games.
- **Typing in the crafting search box set off mod keys:** "rock" opened the crafting menu and scanned.
- **On other players' servers without movement prediction**, each walk left the server thinking the mouse button was still held. The mod now lets go, as releasing the mouse does.
- **After a character swap (Wonkey and back)** the mod went quiet. It now sets up again when the game activates your character.

**Worse than it should be (fixed):**
- No danger or hit alerts while one of the mod's menus was open.
- A blocked walk wasn't reported until a long deadline, and a slow walk around something was wrongly reported as stopped. Now "Stopped" comes 2.5 seconds after you stop moving.
- A chest menu stayed open after the chest closed.
- An error in one of the mod's menus could crash the game. Now it closes the menu and says so.
- The morning was announced twice.
- "Space:" hints queued up while walking past things.
- "Dark! Something will attack" played even with night vision.

**Checked and fine:** the reviewer's other points (body-cost ingredient names, the archive cook pot's recipes, G and the command wheel) were checked against the game's scripts and are correct as they are.

**Version 0.6.0** (Dec 21, 2026) is about using things on things, and other people.
- **Shift+V** opens a list of what you carry that does something to the chosen thing, worded the way the game words it ("Add Fuel: Log"). Enter does it the way a controller's "use item on" button does: the item stays in your pack, and the server walks you over and does it. This is how you keep a fire going at night, feed, give things to a friend, or plant.
- **Shift+K** says where the other players are, nearest first. "Cy, a ghost" means someone needs reviving. Players too far away for your game to know about are named at the end. After Shift+K, N, G, V and Shift+V work on players like anything else.
- **Shift+X** names a saved place. Each letter is read back as you type it, Backspace says what it deleted, Enter saves, and Escape keeps the old name.
- **Each new day** is announced with how long the season has left ("Day 3. Last day of autumn.").

The tests run Shift+V on the game's own action rules (`componentactions.lua`), `PlayerController` and server handler, in all three setups. Writing them turned up a bug in the 0.5 crock pot test: it switched off the fake server's request routing for every test after it. Nothing in the mod itself was affected.

**Version 0.5.0** (Dec 21, 2026) adds chests and cooking. Opening a chest says what's in it. **O** opens a menu for it: up and down to pick, left and right to switch between the chest and your things, Enter to move a whole stack across (like a shift-click). On a crock pot the menu ends with **Cook**, which says what the food will be before you cook it ("Cook: will make Meatballs"). The prediction comes from the game's own recipe code, and the tests check that it matches what the game can actually cook for several mixes. Other containers with a button work the same way: the bundling wrap (Wrap), Warly's spicer (Season), and the rest.

**Version 0.4.0** (Dec 21, 2026) is about talking and acting. It reads your character's speech, other players' chat and server announcements. V examines the chosen thing. It says what you pick up, hold or wear, says when you die and come back, and X twice on a saved place deletes it. The number keys 1 to 0 were already the game's own way to use, eat or equip an item, so the mod now says what happened. Tests run on the game's own `Talker`, `ChatHistory` and `PlayerController`. Writing them turned up one rule the mod has to follow: the server only treats a click as "examine" when it carries the Alt modifier, so V sends it the way Alt-click does.

**Version 0.3.0** (Dec 21, 2026) adds danger alerts, darkness and temperature warnings, saved places you can walk back to, and spoken areas. Like 0.2, it's checked by the offline tests on the game's own code, not yet in the real game. Those tests found and fixed one bug before it shipped: after choosing a scanned thing, G still walked to the last saved place. That came from a name used before it was declared, so the tests now also refuse any global the mod sets (`tests/check_globals.py` reads LuaJIT's bytecode for it).

**Version 0.2.0** (Dec 21, 2026) adds walking to things, the Space hint and a spoken crafting menu. It hasn't run in the real game yet, but the offline tests now run it on the game's own code wherever that can work without the engine:

- **Keys:** the game's own `Input` class decides the order keys reach screens and key handlers. Escape closes the crafting menu without opening the pause menu.
- **Crafting:** all 1,147 of the game's recipes load. A character who knows them all gets 23 categories and 953 recipe lines, each named the way the game's menu names it and each with the game's description. This found 15 recipes (Winona's and Wormwood's items, among others) that would have been read by code name, now fixed.
- **Space hint:** uses the game's own actions and words ("Space: Pick Grass", "Space: Chop Evergreen", "Space: Pick up ...").
- **Walking:** on a world you host, G makes the same walk action a click on the ground makes. On someone else's server, or your own world with caves (which runs as a separate server), the request passes the server's own checks and reaches the same handler a mouse click does.
- **Keys vs the game's defaults:** two guides say C opens the game's own crafting menu, so the mod's crafting key is R. No guide lists B, G, N, J, K or R as a default (one other guide that mentions G couldn't be checked). The defaults live in the game engine, not its scripts, so this came from guides, not the game's data.

The three things that looked like they needed the real game are now settled from the game's own code and tested:

- **Arrow keys and Enter in menus never count twice.** The game moves menu focus by itself on its movement keys (W, A, S, D) and its focus keys, always through `FrontEnd:OnFocusMove`, and presses buttons through its accept control. The mod watches both and only steps in a moment later if the game didn't. That works whether or not the arrow keys are bound to menus. The test runs both ways, and it fails if the guard is removed.
- **Structures go where the game allows.** The test runs the game's own placement rules (`components/map.lua`): walkable ground, and the recipe's spacing from other things. With water on your left and a tree on your right, the campfire goes up.
- **Walking matches a click on the ground in every setup.** It runs through the game's own `PlayerController:DoAction`. On your own world the game walks you. On someone else's server with movement prediction on, you walk locally and the game keeps the server in step, exactly as for a click. With prediction off, the mod sends the same position request a click sends. Before this, the prediction-on case sent the position request instead, which the game itself never does there.

What's still faked is the engine underneath: drawing, physics, pathfinding and the network. The game's Lua on top of it is real.

Version 0.1.0 ran in the real game on Dec 21, 2026:

- **Works in the game:** the mod loads, the speaker hears it within a second, and screen names are read. H, J, K and L all speak in a world ("Health 150 of 150...", "Inventory empty", a scan with directions, "Day 1, day. Autumn, 20 days left").
- **Fixed after that test, checked with the offline tests:** menus keep reading while the game is paused (the pause menu was silent), popups read their text ("Welcome back! Please enjoy this daily gift.") instead of a code name, and lobby portraits name the survivor ("Wilson, The Gentleman Scientist").
- **Not checked in the game yet:** whether "up left" in a scan always matches the screen, and the dusk and hunger warnings.
