# DST Access: design

A mod that makes Don't Starve Together playable with a screen reader.

## Who it's for

Blind and low-vision players who use a screen reader (usually NVDA) on Windows and play with a keyboard. They have asked for this on Klei's forums several times:

- [Blind accessibility](https://forums.kleientertainment.com/forums/topic/128818-blind-accessibility/)
- [Thoughts from totally blind player](https://kleiforums.com/forums/topic/148493-thoughts-from-totally-blind-player/)
- [Accessibility request, Dec 2025](https://forums.kleientertainment.com/forums/topic/169142-accessibility-request-screen-reader-and-audio-support-for-blind-players-in-don%E2%80%99t-starve-together/)

## How it works

```
Don't Starve Together  --print-->  client_log.txt  --watch-->  speaker app  --speech-->  NVDA / JAWS / Windows voice
      (the mod)                     (game's log)               (companion)
```

- DST hides Lua's `io` library from mods, so a mod can't write its own file or talk to a screen reader directly.
- Everything a mod `print`s goes into `client_log.txt`. The mod prints lines starting with `[DSTACCESS]`, and the speaker app watches the log and speaks only those lines.
- This is the same idea as Factorio Access, which reads the game's output from a launcher.
- `[DSTACCESS]!` means "interrupt whatever is being said" (for urgent things and menu focus). `[DSTACCESS] ` means "queue it".

Risk to check first: how quickly DST writes `client_log.txt`. If it holds lines back for long, the fallback is `TheSim:SetPersistentString`, which writes a small file the speaker app can watch.

## What a blind player needs to know

In order of how badly they need it.

### Version 0.1: get into a game and survive the first day

| Need | How the mod answers it |
|---|---|
| Move through menus | Speak the focused button or setting. Tab goes through every control, arrow keys move focus or change a setting, Enter activates. See 0.7 below. |
| How am I doing? | **H**: health, hunger, sanity, as numbers out of the max. |
| What time is it? | **L**: day number, day / dusk / night, season and days left in it. |
| What am I carrying? | **J**: what's in each hand slot, then each inventory slot with stack counts. |
| What's around me? | **K**: the nearest things (trees, grass, rocks, animals, items on the ground), each with a direction (up, down-left...) and how many seconds' walk away. |
| Warnings | Spoken automatically: dusk and night coming, getting hungry, low health, low sanity. |

Night matters most: in total darkness the player gets attacked and dies, so "Dusk. Make a light soon." and "Night. You need light." are the most important warnings in the game.

### Version 0.2: do things on purpose (built; offline tests only)

| Need | How the mod answers it |
|---|---|
| Get to something | **N / B** move through the last scan; **G** walks there (the same request a mouse click on the ground sends) and stops just short of it, so you don't walk into a tree. It says "At Evergreen." on arrival, or where the thing is now if you get stuck. |
| What can I do here? | Whenever what Space will do changes, the mod says it ("Space: Chop Evergreen"). It waits for the hint to be gone a moment before saying it again, so walking past grass doesn't repeat it. |
| Make things | **R** (for recipes; C is the game's own crafting menu) opens a spoken crafting menu. It is a real game screen pushed on top of the HUD, which stops the character moving, so the arrow keys belong to the menu. "Can make now" comes first, then the game's own categories in its order. Each recipe says whether you can make it or what's missing, what it uses, and the game's description. The recipe state comes from the game's crafting menu, so it matches what a sighted player sees. |
| Build a structure | Enter pays for it (as the game does), closes the menu and puts it on the nearest free spot around you, then says which way it is. If there's no room, it stays paid for and the next try places it. |

Left for later: a sound beacon (a repeating sound from the chosen thing's direction).

Choices worth knowing about:

- The menu closes on key-up, a moment later, so the same Escape press can't also reach the HUD and open the pause menu.
- The R press that opens the menu may reach the menu too, so its key-up is ignored once.
- G walks the way a click on the ground does, in all three setups. On your own world it uses `DoAction`. With movement prediction on it also uses `DoAction`: you walk locally and the game sends `PredictWalking` as you go. With prediction off it sends `RPC.LeftClick` with the position. Tested on the game's own PlayerController and its request handler.
- Menu arrows and Enter: the game may handle them itself (W/A/S/D always move menu focus; the arrows do if the engine binds them). The mod wraps `FrontEnd.OnFocusMove` and `FrontEnd.OnControl` to see when the game did, and only acts 0.1 s later if it didn't.

### Version 0.3: the hard parts (built; offline tests only)

| Need | How the mod answers it |
|---|---|
| Don't get killed | Enemies are said once when they come within 12 units, and again, urgently, if they start targeting you (`combat:GetTarget()`, which clients get too). Bosses (`epic`) within 30. Danger means `hostile`, `epic`, or targeting you, so a pig minding its own business isn't announced. **T** lists them. Getting hit says your health. |
| Darkness | In DST, total darkness means being attacked. The mod checks `IsInLight()` and says "Dark!" after half a second, "In the light." when you're back. |
| Cold and heat | `GetTemperature()` (on clients too): getting cold below 5, freezing below 0, getting hot above 65, overheating above 70. It warns only when things get worse. |
| Where am I | The ground under you (`GetTileAtPoint` and the game's tile names), said when you've been on a new kind of ground a moment. Every land tile in the game has a name. |
| Get back to base | **X** saves where you stand, **Z** goes through saved places, **G** walks there. Long trips go in legs of 40 units (the server only accepts walk requests within 64). Places are kept with the game's own storage (`TheSim:SetPersistentString`), one list per world session (`TheNet:GetSessionIdentifier()`) and per cave/surface. |

### Version 0.4: talk and act (built; offline tests only)

| Need | How the mod answers it |
|---|---|
| What did my character say? | The game's `Talker.Say` is wrapped. Clients get speech through it too (`Networking_Talk`). Your character's lines are always read; others nearby only if turned on. |
| Chat | A listener on the game's `ChatHistory`, the same feed the chat window uses. Your own chat line is read once, not again as your bubble. |
| Examine | **V** does what Alt-click does: on your own world `DoAction(LOOKAT)`; on another server the click request carries controlmods 1 (the game's first `MOD_CONTROLS`, force-inspect). Without it the server would pick the usual click action, like Chop. |
| Use things | The game's number keys already use the item in that slot (`UseItemFromInvTile`). The mod says the result by comparing your inventory (and backpack) and what you hold or wear every quarter second. |
| Death | The `playerghost` tag: says you died and how to come back, and when you're alive again. |
| Tidy places | **X** on a saved place offers to delete it; **X** again within 3 seconds does. |

### Version 0.5: chests and cooking (built; offline tests only)

| Need | How the mod answers it |
|---|---|
| What's in this chest? | Opening one (Space, the game's own action) is noticed through `GetOpenContainers`; the mod says its contents and empty slots, and when it closes. Your own backpack is left out: J covers it. |
| Move things | **O** opens a menu with two sides: the container, and your inventory plus backpack. Enter moves the whole stack with the same `MoveItemFromAllOfSlot` a shift-click uses, so it works on any server. |
| Cook | The container's own button (`widget.buttoninfo`): its `validfn` decides if it can be pressed, its `fn` presses it, as clicking does. For cookers, what it will make comes from the game's `GetCandidateRecipes` (the top recipes it picks among), named as the game names them. |

### Version 0.6: using things on things, and other people (built; offline tests only)

| Need | How the mod answers it |
|---|---|
| Fuel the fire, feed, give, plant | **Shift+V** asks the game's `PlayerController:GetItemUseAction(item, target)` for each carried item, which is what a controller does. On your own world it calls the inventory's `ControllerUseItemOnSceneFromInvTile` with the action code. On other servers it sends `RemoteControllerUseItemOnSceneFromInvTile`, which handles both prediction on and off. The server re-checks the action, so a stale list can't do the wrong thing. |
| Where are my friends? | **Shift+K**: `AllPlayers` for the ones your game can see (sorted by distance, ghosts flagged), and the game's own `GetPlayerClientTable` for the names of the rest. The list becomes the chosen list, so N/B/G/V and Shift+V work on players. (Not I and P: the game uses I to inspect yourself and P to pause the server, and every other letter is taken.) |
| Name a place | **Shift+X** pushes a small screen that takes typed text through `OnTextInput` (the engine always sends it; the game's text boxes only turn debug keys off, and so does this). Each character is echoed, since nothing else reads it. |
| What day is it? | Said at each new day, with the season's days left. L still gives it any time. |

### Version 0.6.1: hardening (offline only)

What the offline tests can't prove, and why each gap was there:

| Gap | Now |
|---|---|
| The test environment fell back to all of the game's globals; the real mod environment has no fallback | The tests build the mod environment as `mods.lua` does and fail on any other name; `check_globals.py` checks every line's bytecode |
| Fakes answered any unknown field (the front end's `textProcessorWidget`, the player's `iscontrollerenabled`) | Fields the game leaves empty stay empty; fakes gained what the real objects have |
| Key clashes lived only in the engine | A test checks mod keys against the game's defaults (from the game's controls list and `constants.lua`) |
| Rare combinations of states | `stress_test.py`: 40 games of 800 random steps, with planted-bug runs to prove it catches crashes and silent errors |

### Version 0.7: menus from the keyboard (played in the real game)

| Problem in the game's menus | How the mod answers it |
|---|---|
| `FrontEnd.tracking_mouse` starts true, so `DoHoverFocusUpdate` refocuses whatever is under the pointer every frame | The mod turns it off while the keyboard leads. The game's own `OnMouseMove` turns it back on once the mouse has moved 40 pixels from where it was, and the mod then leaves focus alone until the next menu key. The last control is remembered, so Tab carries on from it |
| Many controls are only linked for controllers, or not at all | The game's own `OnFocusMove` goes first. If it finds nothing, the nearest control in that direction gets focus. Tab uses a list of every visible control, sorted by position |
| Entering the lobby's survivor grid jumps to the last survivor | Focus is set again once the grid has it |
| A scrolling list slides for several frames, and rows change what they show | Nothing is said until the list stops, and a line that only moved to another row isn't repeated |
| Saved worlds are rows with an `onclick` of their own, not buttons | They count as controls, and so do the small buttons on them. Left and right go along the line |
| A list puts dozens of controls on a screen | It is one Tab stop: the current line and its buttons, plus the settings beside it. The arrows move in the list |
| Shift+Tab is Steam's overlay | Ctrl+Tab goes back |
| Wardrobe tabs, outfits and the news dots are only pictures | Names come from `GetSkinName`, the wardrobe's own button fields, and the news panel's titles |
| Fading or disabled screens ignore keys | The mod ignores them too, and says nothing until the screen is ready |

`tests/fakemenus.lua` answers the engine calls the game's real `FrontEnd` and screens make, so the tests press keys on the real thing.

The first real play session (0.7.0) showed walking, arrival and directions working on a world you host. Still only real play can show: timing and lag on other people's servers.

### Version 0.8: using what you walked to

- G at the thing asks the game's own `PlayerActionPicker:GetLeftClickActions` what a left click there does, and sends that action the way a click does, in all three setups.
- Losses are said one check later, so a thing in transit isn't news, and not within 3 seconds of making something or while a container is open.
- Before moving a stack, the container menu checks `CanTakeItemInSlot`, `AcceptsStacks` and the room left, so it never says something moved when it didn't.

Left for later: a sound beacon (it needs someone listening in the game), the map screen, and bosses' attack patterns. The beacon needs someone to listen in the game, because the tests can't hear whether a sound is coming from the right direction.

## Rules for the mod

- **Client-only.** A blind player can join any server without the host installing anything.
- **Never crash the game.** Every game-API call is wrapped, so a failed read just says nothing.
- **Don't flood the screen reader.** Repeated messages are dropped, and automatic warnings fire only when something changes.
- **All keys can be changed** in the mod's settings, because other mods and players use different keys.
