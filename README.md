# DEEPHOLD v1.1

> Working with Claude Code? Start with `CLAUDE.md`. The first prompt to paste is in `PROMPT_FOR_CLAUDE_CODE.md`.

The playable game is `game/index.html`: a single HTML file with no dependencies. Open it in Chrome to play. This folder wraps it in Electron and hooks up Steam (achievements, overlay, cloud saves).

## Quick start

```bash
npm install            # electron, electron-builder, steamworks.js (exact versions, see package-lock.json)
npm start              # runs the game in an Electron window
npm run dist:win       # unpacked Windows build in dist/win-unpacked (DEEPHOLD.exe)
```

- `steam_appid.txt` contains `480` (Valve's Spacewar test app), so the overlay and achievement calls work before DEEPHOLD has its own App ID.
- Replace `480` with the real App ID once the app exists in Steamworks.
- The Steamworks redistributable (`steam_api64.dll` on Windows, `libsteam_api.so` on Linux) is copied from the steamworks.js package into the build root automatically (`extraFiles` in `package.json`).
- Dependency versions are pinned exactly in `package.json` and `package-lock.json`. Upgrade them on purpose, then rerun the tests.

## Web version (browser)

The same `game/index.html` runs on any web server. Saves stay in each visitor's browser (localStorage), and `window.__DH` is hidden unless the URL has `?debug`.

DEEPHOLD gets its own nginx site (`/var/www/deephold`), separate from any other site on the server. On a server with nginx, as root:

```bash
git clone https://github.com/fourtisf/deephodl.git /opt/deephold
cd /opt/deephold && bash deploy/web.sh --port 8080
```

- `--port 8080` needs no domain: the game is at `http://<server-ip>:8080/`. The script opens the port in `ufw` if it is active; a VPS provider's own firewall panel may also need that port allowed.
- `bash deploy/web.sh play.example.com` serves the game on its own domain and turns on HTTPS with certbot when it is installed. The domain needs a DNS `A` record that points to the server first. Both modes can run side by side.
- To update: `cd /opt/deephold && git pull && bash deploy/web.sh <same argument as before>`.

## How the Steam hooks work

| Piece | Where | What it does |
|---|---|---|
| Achievements | `preload.js` → `window.steamBridge.achieve(id)` → `main.js` → `steam.achievement.activate(id)` | The game calls this whenever an achievement unlocks. The 21 API names are listed in `docs/ACHIEVEMENTS.md`. |
| Overlay | end of `main.js` | `electronEnableSteamOverlay()` |
| Saves | `preload.js` | Restores the `deephold_*` localStorage keys from `userData/saves/deephold.json` at startup and writes them back every 10 seconds, on quit, and whenever the game asks (`steamBridge.flush()` right after a pause / leave / quit save). Writes go to a temp file first, then replace the save. |
| Quit and error log | `main.js` + `preload.js` | `steamBridge.quit()` closes the app. `steamBridge.logError(text)` appends to `userData/logs/errors.log` (main-process crashes are logged there too). |
| Fullscreen | `main.js` + `preload.js` | F11, Alt+Enter and the in-game Settings toggle all use `win.setFullScreen` (the toggle goes through `window.steamBridge.setFullscreen`). The choice is remembered per machine in `userData/window.json`, outside the cloud-synced `saves` folder. |
| Test hook | `main.js` | `window.__DH` is only exposed in dev runs (`npm start`) or when the packaged game is launched with `--dh-debug`. |

**Steam Auto-Cloud:** set the root to the app's `userData` folder (on Windows: `%APPDATA%/DEEPHOLD`), subdirectory `saves`, pattern `*.json`.

**localStorage keys used by the game:**

| Key | Contents |
|---|---|
| `deephold_save` | Run in progress |
| `deephold_meta` | Shards, unlocks, achievements, stats |
| `deephold_set` | Settings and keybinds |
| `deephold_best` | Best run |
| `deephold_won` | Whether the game has been beaten |
| `deephold_tut` | Tutorial completed |

## Content and modes added after v1.1

- **One save per mode.** Cozy, Challenge and the Daily Challenge each keep their own game (`deephold_save`, `deephold_save_ch`, `deephold_save_dy`). A mode card continues its game; "Start over" under it asks first.
- **Daily Challenge.** Challenge rules on normal difficulty in a world seeded from the UTC date, so every player gets the same world that day. Best score of the day is kept in `META.daily`. There is no online leaderboard yet (steamworks.js 0.4.0 has no leaderboard API and the Steam app does not exist yet).
- **Demo.** `bash deploy/web.sh --port 8080 --demo` publishes a demo that stops after 3 nights with a thank-you screen; the desktop app does the same when launched with `--demo`. Run the deploy again without `--demo` for the full game.
- **Links.** Put the Steam page and Discord addresses in `LINKS` near the top of the script in `game/index.html`; the menu and demo-end buttons appear once they are set.
- **8 new perks** (Long Barrels, Thick Suit, Ore Magnet, Mason, Core Shield, Bargain, Field Medic, Big Bang). They are locked at first and cost 15 to 25 Rift Shards each in the Rift Lab; once unlocked they join the morning perk choice in every game.
- **Elite monsters.** From night 4, some regular monsters arrive as an elite: two of the same kind merged into one with double health, a gold glow and a crown. The total health of a wave stays the same; an elite also drops 3 Copper and 1 Iron.
- **Cozy long game.** 14 more quests (35 in all) that run up to night 30, two more villagers (Tova the scout, Rook the tinkerer) with their own services, and three more decorations (Stone Well, Windmill, Hero Statue). Rain now makes digging 10% faster.
- **Story.** "How to play" explains the Rift in one paragraph and the win screen has a short ending.
- **Options.** Interface size (Small / Normal / Large). Resource icons now differ by shape as well as colour.
- Not done on purpose: co-op (needs its own project and a decision between shared-screen and online), free placement of decorations, and branching turret upgrades.

New numbers introduced here, for review: perk values and shard prices (`PERKS` entries with `lock`), elite chance `min(18%, 3% × (night − 3))` and bonus drop, quest rewards for quests 22 to 35, villager service prices (`NSV.tova`, `NSV.rook`), decoration prices and effects (`DECO_DEF.well/mill/statue`, `villageDawn()`), and the rain bonus. No existing number was changed.

## Saving, leaving and errors

- **Autosave.** The game can be saved by day only; a night is always replayed from its start. It saves when the night starts, every 20 seconds by day, when the game is paused, and before leaving to the menu, quitting or closing the window or tab. The day timer is part of the save, so reloading does not reset the day. A turret that was bought but not yet placed is refunded first. Saves from before this change still load.
- **Nothing is deleted without asking.** "New Game" (pause screen and main menu) and "Tutorial" ask for confirmation when a game exists. Cancel is the default button.
- **Main menu and Quit.** The pause screen has "Main menu"; the desktop app also shows "Quit game" there and on the main menu. Leaving during a night warns that the night will be replayed.
- **Error reports.** When something breaks the player sees a small box and can keep playing. The last 20 errors are kept in `localStorage` under `dh_errlog` (not a `deephold_*` key, so it is not part of the cloud save) and, in the desktop app, appended to `userData/logs/errors.log`. "Copy report" in the box, or Settings → Support, copies a text report to paste into a message. Nothing is sent anywhere automatically.

## Touch (phones and tablets)

The web version is playable on a touch screen in landscape. The controls appear after the first touch:

- A finger on the world acts like the left mouse button: touch and hold to dig, tap to place a block, a torch or a bought turret.
- Bottom left: move left / right (slide between them). Bottom right: jump / jetpack, `R` return to the Core, `Q` switch weapon when you own more than one.
- Tap a turret to select it: `E` upgrade and `X` sell appear. `F` appears next to a villager. The pause button is beside the health panel; it also cancels a turret placement.
- The buttons press the same keys as the keyboard, so they carry the same letters that the tutorial, tips and tooltips mention. A phone held upright is asked to rotate.
- Tested with Chromium's phone emulation (`tests/touch.py`), not yet on real phones.

## Languages

The game ships in **English (main language)**, **Bahasa Indonesia**, **Español** and **简体中文**.

- English is the default on a fresh install, whatever the browser or system language is, and it is the fallback for any missing text. The player switches language with the buttons at the top right of the main menu, in Settings, or with the Language button on the pause screen. The choice is saved in `deephold_set`.
- **All text lives in one table per language**: `L.en`, `L.id`, `L.es`, `L.zh` in `game/index.html` (448 keys each). That covers the UI and also every item, perk, upgrade, quest, villager, tutorial and tip text. The data tables (`TDEF`, `PERKS`, `QUESTS`, ...) hold numbers and the English names only.
- Keys starting with `n_` are optional translated names (`n_t_bolt`, `n_p_rapid`, `n_e_crawler`, `n_a_win`, ...). When a language has no such key, the English name from the data table is shown. Indonesian keeps the English item names; Spanish and Chinese translate them.
- **To add a language:** add a row to `LANGS` (`[code, own name, short label, html lang]`) and a table with the same keys to `L`. `tests/i18n.py` checks every table against `L.en` (same keys, same `{placeholders}`, nothing empty), walks the main screens in each language and fails on left-over English or raw keys.
- The Spanish and Chinese texts were written without a native-speaker review. Have them proofread before a Steam release in those languages.

## Plain-language and motion pass (after v1.1)

1. **Simpler words, one glossary.** The in-game shop is called the **Shop / Toko** (it was "The Forge"), "boons" are **perks / bonus**, "hostiles" are **monsters**, a "run" is a **game / permainan**. Indonesian uses Tembaga, Besi, Kristal and Balok for the resources. Item, perk and achievement *names* are unchanged.
2. **Nothing hard-coded in English.** Every button, toast, banner, tooltip and hotbar label comes from the language tables (see Languages above).
3. **Clearer shop cards.** One short sentence per item, quick tags (for example "Ground + Air", "Trap", "One use"), level pips on upgrades, and a red "Need 3 Iron more" line when you cannot afford something.
4. **Motion.** Screens fade and rise in, cards and perk cards enter one after another, buttons lift and press, a bought card flashes, resource numbers pop when they change, the day/night panel and banners animate, and end-screen stats count up. `prefers-reduced-motion` turns it all off. The CSS lives under `MOTION & POLISH` in `game/index.html`.
5. Perk cards show an icon instead of a letter, and the dark scrollbar matches the UI.

No gameplay numbers changed.

## What's new in v1.1 (Cozy update)

1. **Mode picker on Start.** Cozy is the default; Challenge is the v1.0 roguelite. Stored in `META.sel.mode`, applied as `S.cozy` in `applyRunSetup()`.
2. **Cozy rules.**
   - No day timer. The night starts with N or the "Start night" button in the HUD.
   - If the Core hits 0 HP it goes dormant instead of ending the run (`coreDormant()`): monsters flee, the player loses 25% of copper and iron, and the Core wakes at 50% HP at dawn.
   - Adaptive difficulty: `S.ease` goes from -1 to 3 depending on how much Core HP was lost. It scales the wave size and enemy HP.
   - Rift Shards are paid out every dawn.
3. **Simple controls** (Settings → Smart tool / Auto-shoot, both on by default).
   - LMB mines the rock under the cursor, otherwise shoots with aim assist.
   - RMB places blocks.
   - The blaster auto-fires at the nearest visible enemy.
4. **Village.**
   - 3 villagers (`VIL`): Mira the merchant, Brann the smith and Pip the gardener. Each arrives at dawn when its condition is met, gets a house, wanders in the daytime and has daily services (`NSV`). Talk with F, or click the left stick on a gamepad.
   - 5 decorations in Shop → Village (`DECO_DEF`): campfire (heals), lanterns, garden with butterflies, mushroom farm (copper every morning) and a pet fox (lights caves and pulls in ore from further away).
   - Comfort = decorations + villagers. Each point gives +4% mining speed.
5. **Quests and Journal.**
   - 21 chained quests with rewards (`QUESTS`), shown in a compact tracker under the health bars.
   - Journal (J) with the quest list, a bestiary and discoveries.
6. **Atmosphere.**
   - Lo-fi day and night tracks (`TRK.cozyDay` / `TRK.cozyNight`).
   - Birdsong on the surface, cave drips underground.
   - Weather rolled every dawn: clear, cloudy or rain (with rain sound).
   - Fireflies at night.

## What's new in v1.0 (since v0.9)

1. **Hook: tunnels are the enemy's roads.**
   - Burrowers spawn underground at night and path to the Core using a weighted flow field (`buildFF()`, Dijkstra over the tile grid). Open air costs 1. Solid rock costs depend on its HP. Open sky costs extra, so they crawl along surfaces.
   - Player-dug tunnels therefore become highways for the enemy. The counterplay is turrets, Spike Traps, Mines and walls placed in tunnels.
   - Burrow Queen boss on night 7.
2. **Content.**
   - Defenses: Flame Turret, Tesla Coil, Spike Trap, Proximity Mine (7 in total).
   - Weapons: Railgun, Rift Launcher (5 in total).
   - Frost Caves biome (ice) and Magma Depths biome (basalt, with lava pools that hurt the player).
   - 18 chests per world, with ore and a chance of a relic (a random perk).
3. **Meta-progression** (`META`, saved in `deephold_meta`).
   - Rift Shards earned at the end of every run.
   - Rift Lab screen with:
     - 4 characters: Miner, Engineer, Gunner, Scout.
     - 5 permanent upgrades.
     - Difficulty from Relaxed to Depth 5. Each depth unlocks by winning the previous one.
   - 21 achievements.
4. **Audio and Steam readiness.**
   - Procedural day, night and menu music via WebAudio, with a boss layer and a low-pass filter underground.
   - Master, music and SFX volume.
   - Rebindable keys.
   - Full gamepad support: play controls plus D-pad/stick navigation in every menu.
   - The world scales with resolution (1080p, 1440p, 4K).

## Code map (game/index.html)

| Section marker | Contents |
|---|---|
| `CONSTANTS` | Tile types, `TDEF` (defenses), `WDEF` (weapons), `EDEF` (enemies), `PERKS` |
| `SETTINGS & AUDIO` | i18n (`L.en` / `L.id`), `SET`, `KB` keybinds, sfx, music sequencer (`TRK`, `mstep`, `musicTick`) |
| `WORLD` | `gen()`, `genBiomes()`, `genChests()` |
| `ART` | All sprites are generated procedurally at boot (`buildTiles`, `buildActors`, `buildExtraArt`, `buildCharsets`). There are no image files. |
| `STATE` / `SAVE / LOAD` | `newRun()`, `applyRunSetup()` (character, difficulty, permanent upgrades), `save()` / `load()` |
| `UI` | Menus, tutorial (`TUT`, `tutTarget`), settings, gamepad (`pollPad`, `padNav`), meta and Rift Lab (`renderLab`, `achv`), shop |
| `ENEMIES` | `groundAI`, `flyAI`, `burrowAI` + `buildFF` |
| `TURRETS & PROJECTILES` | `updateTurrets` (all 7 defenses), bullets, shells, rockets |
| `RENDER` | Chunk-cached tiles, lighting, glow, overlay |

`window.__DH` exposes state and actions for automated tests. It exists when the page is opened directly in a browser or with `?debug`, and is hidden in the packaged Electron build unless it is launched with `--dh-debug`.

## Tests

Run `python tests/run_all.py` (smoke, tutorial, cozy, gamepad, flowfield, i18n, save, touch, demo, content). Add `--soak` for 13 nights in both modes.

After `npm install`, `run_all.py` also runs `tests/electron_app.js` (or run `npm run test:electron`). It starts the real Electron app three times with a throwaway save folder and checks: the game loads, saves survive a restart and a "fresh machine" restore from `saves/deephold.json`, and the Settings fullscreen toggle. To check a packaged build, run `node tests/electron_app.js --exe dist/linux-unpacked/deephold` (`__DH` must be hidden) or add `--dh-debug`.

## Tested

- 13-night accelerated soak with every defense type and burrowers: all nights complete, no errors.
- Tutorial flow in EN and ID.
- Rift Lab: unlocks, difficulty and shards.
- Settings and rebinding.
- Mocked gamepad: movement, aim, fire, tool switching, shop, pause, menu navigation.
- Resolutions: 960×740, 1280×760, 1920×1080, 2560×1440.

## Suggested next steps

1. **Rename.** "Deephold" is already taken on Steam. See `docs/STEAM_LAUNCH_KIT.md`. The title only appears in a few strings (search `DEEPHOLD`), plus `productName` here.
2. Commission final key art for the capsules. The images in `art/` are placeholders rendered from the game.
3. Run playtests for balance. All numbers live in `TDEF`, `EDEF`, `waveFor()`, `PERKS` and `PERM`.
4. Test on Steam Deck. The Gamepad API works in Electron. Test with Steam Input enabled and disabled.
5. Optional: port to Godot if you want native performance or console builds. The data tables translate 1:1.
