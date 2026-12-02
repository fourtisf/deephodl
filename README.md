# DEEPHOLD v1.1

> Working with Claude Code? Start with `CLAUDE.md`. The first prompt to paste is in `PROMPT_FOR_CLAUDE_CODE.md`.

The playable game is `game/index.html`: a single HTML file with no dependencies. Open it in Chrome to play. This folder wraps it in Electron and hooks up Steam (achievements, overlay, cloud saves).

## Quick start

```bash
npm install            # electron, electron-builder, steamworks.js
npm start              # runs the game in an Electron window
npm run dist:win       # unpacked Windows build in dist/
```

- `steam_appid.txt` contains `480` (Valve's Spacewar test app), so the overlay and achievement calls work before DEEPHOLD has its own App ID.
- Replace `480` with the real App ID once the app exists in Steamworks.
- For release builds, copy the Steamworks redistributable files from `sdk/redistributable_bin/<platform>` into the build root, as described in the steamworks.js README.
- After the first `npm install`, pin the installed versions in `package.json`. The dependencies are set to `latest` for now.

## How the Steam hooks work

| Piece | Where | What it does |
|---|---|---|
| Achievements | `preload.js` → `window.steamBridge.achieve(id)` → `main.js` → `steam.achievement.activate(id)` | The game calls this whenever an achievement unlocks. The 21 API names are listed in `docs/ACHIEVEMENTS.md`. |
| Overlay | end of `main.js` | `electronEnableSteamOverlay()` |
| Saves | `preload.js` | Restores the `deephold_*` localStorage keys from `userData/saves/deephold.json` at startup and writes them back every 10 seconds and on quit. |
| Fullscreen | `main.js` | F11 or Alt+Enter. The in-game Settings menu also has a toggle. |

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
   - 5 decorations in Forge → Village (`DECO_DEF`): campfire (heals), lanterns, garden with butterflies, mushroom farm (copper every morning) and a pet fox (lights caves and pulls in ore from further away).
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

`window.__DH` exposes state and actions for automated tests. Remove it, or keep it debug-only, for release.

## Tests

Run `python tests/run_all.py` (smoke, tutorial, cozy, gamepad). Add `--soak` for 13 nights in both modes.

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
