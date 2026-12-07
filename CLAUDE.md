# CLAUDE.md — Burrowlight

Instructions for Claude Code working in this repo.

## Who you are working with
- The owner is **ALFA**. He is not a programmer. Reply to him in **Indonesian**, keep it short, and show results (what works now and how to try it) rather than long explanations.
- He wants you to decide and proceed without asking for approval on routine engineering choices.
- Ask him only about product decisions:
  - the final game name
  - prices
  - balance changes
  - anything that publishes to Steam
- Report progress as: what was done, how to test it, what is next.

## What this project is
Burrowlight (called DEEPHOLD until v1.3; ALFA chose the name in v1.4) is a 2D pixel-art dig-and-defend game for **Steam**:
- By day you mine and build. By night you defend the glowing Core from monsters.
- **The hook:** Burrowers tunnel up from underground and race through the tunnels the player dug.
- **Modes:**
  - **Cozy** (default): no timer, the Core goes dormant instead of game over, adaptive difficulty, a village with NPCs, quests and a journal, farming and cooking (Farm Plots, crops, meals; Cozy and Peaceful only, the `cz` flag).
  - **Challenge**: the original 10-night roguelite. Optional **curses** (`CURSES`, toggles under the Challenge card, remembered in `META.sel.curses`, saved with the game in `S.curses`) make it harder and add a Rift Shard bonus (sum capped at +100%, `curseBonus()`). Challenge and Weekly only.
  - **Daily Challenge**: Challenge rules on normal difficulty in a world seeded from the UTC date (`dayKey()`, `daySeed()`), best score per day in `META.daily`. Always a Medium world.
  - **Weekly Challenge**: like the Daily, but the world is seeded from the UTC ISO week (`weekKey()` like "2026-W49", `weekSeed()`) and it adds 2 curses picked from the week's seed (`weekCurses()`). Own save `deephold_save_wk`, best score per week in `META.weekly`.
  - **Peaceful** (`S.peace`, Cozy rules): no monsters and no nights (`peaceDawn()`), quests about fighting skipped (`PEACE_SKIP`), no shards and no achievements, not in the demo.
  - **Demo build** (`DEMO`): any mode, but it stops after `DEMO_NIGHTS` (3) nights. See `deploy/web.sh --demo` and the app's `--demo` option.
- **Meta-progression:** Rift Shards, 4 characters, 5 costumes (`SKINS`), permanent upgrades, 6 difficulty levels, 45 achievements, lifetime records (`META.st`).
- **World code:** every world has a short code (`seedCode(WS)`, `parseSeed()`); the mode picker takes one to replay or share a world. A size suffix (`-S`, `-M`, `-L`) picks the world size (`worldCode()`, `parseSize()`); a code without one (old worlds, typed words) follows the size picker.
- **World size** (v1.5): Small 180×160, Medium 240×160 (default), Large 320×160 (`WSIZES`, `setWorld()`, picker in the mode screen, `META.sel.size`, saved as `sz`). Saves from before v1.5 are 240×130 (`'o'`) and grow 30 rows deeper with the Rift Depths when loaded (`growWorld()`).
- **v1.5 content:** the Rift Depths layer from depth 92 (Rift Rock, Rift Ore, the Rift Drill upgrade, the Rift Lance weapon) and the Rift Heart boss at the bottom; day events (meteor shower, Wandering Trader, glowing Crystal vein) and a Rift Storm night in every 6 nights; building styles (Brick, Wood, Glass, Platform, Door, and from v1.7 Soil) picked with the weapon-switch key while the Block tool is held.
- **v1.6 Gems shop (Steam app only):** players top up gems with real money (Steam Microtransactions) and buy 6 Gem Suits (+5% each, one worn at a time, off in Daily/Weekly). Server `server/shop.js` (publisher key lives only there), app side `shop_client.js`, bridge `steamBridge.shop`. Contract and launch steps: `docs/SHOP.md`. Off while `shop.json` has no `url`. Rift Shards are never sold; no loot boxes. Prices and the bonuses are ALFA's decisions.
- **v1.7 Fungal Caves:** new worlds get a fungal layer 20-46 tiles down across a third of the width (Mushroom Rock, Spore Ore giving 1 Iron + 1 Copper, glowing floor mushrooms), the Bounce Shroom building style (launches a player to twice a jump's height), the Sporeling cave monster (by day in the fungal caves, spore cloud slows 40% for 2 s), wild Glowcaps in Cozy/Peaceful (`S.gcap`), the fungal music and the Spore Explorer achievement. Old saves keep their tiles.
- **Languages:** English is the main language (default and fallback). Indonesian, Spanish, Simplified Chinese, Brazilian Portuguese, Russian, German and Japanese are selectable (8 in all). Every string lives in `L.<lang>` (`L.en`, `L.id`, `L.es`, `L.zh`, `L.pt`, `L.ru`, `L.de`, `L.ja`).

## Repo layout

| Path | Contents |
|---|---|
| `game/index.html` | **The whole game.** A single self-contained HTML file with no dependencies and procedurally generated art and audio. Open it in Chrome to play. |
| `main.js`, `preload.js`, `package.json` | Electron shell plus Steam via steamworks.js (achievements, overlay, saves mirrored to a file for Auto-Cloud). |
| `steam_appid.txt` | `480` = Valve's Spacewar test app. Replace it with the real App ID. |
| `tests/` | Playwright regression tests (Python) plus the Node shop tests. `python tests/run_all.py`, add `--soak` for the long run. |
| `server/`, `shop_client.js`, `shop.json`, `deploy/shop.sh`, `docs/SHOP.md` | Gems shop (v1.6): server, app client, app config (empty url = off), VPS setup, contract. |
| `docs/ACHIEVEMENTS.md` | The 45 achievement API names to create in Steamworks. |
| `docs/STEAM_LAUNCH_KIT.md` | Name check, store copy, assets, trailer plan, Next Fest dates. |
| `art/` | Capsules (all Steam sizes), library hero and logo, 6 screenshots at 1920×1080, and the 60 s trailer in `art/trailer/`. All rendered from the real game; the launch kit still suggests commissioned key art. |
| `tools/steam_screenshots.py` | Renders the store screenshots from the real game (`python tools/steam_screenshots.py [lang]`). Re-run after UI changes. |
| `tools/capsules.py`, `tools/trailer.py` | Render the capsules and the trailer from the real game (helpers in `tools/media_kit.py`; about 10 s and 6-10 min). Re-run after art, UI or music changes. |
| `tools/keyart.py`, `art/keyart/` | Code-drawn key-art poster from the game's sprites (loads a temporary copy of the game with a sprite lookup; never edits `game/index.html`) and a capsule set built from it (`python tools/keyart.py`, about 10 s). Kept apart from `art/*.png`; ALFA picks. `docs/ARTIST_BRIEF.md` is the brief for a human artist. |
| `README.md` | Feature list per version and a code map of `game/index.html`. **Read it first.** |

## Commands

```bash
npm install                 # electron, electron-builder, steamworks.js
npm start                   # run in Electron
npm run dist:win            # Windows build -> dist/
pip install playwright && python -m playwright install chromium
python tests/run_all.py     # fast suite (smoke, tutorial, cozy, gamepad, flowfield, i18n, save, touch, demo, content, extras, combat, padui, world, farm, curses, build, shop, bestiary, monsters, hero, coop, music, access, achv17, fungal, regrow, polish, advisor, guide) + Node shop tests (shop_server, shop_client, shop_e2e) + Electron shell test
npm run test:electron       # Electron shell test only (saves, fullscreen, __DH hidden when packaged)
python tests/run_all.py --soak   # + 13-night soak in both modes
```

## Rules
1. **Keep tests green.** Run `python tests/run_all.py` after every change to `game/index.html`. If you change a flow the tests drive (start button, mode picker, tutorial), update the test in the same commit.
2. **Do not change gameplay numbers** (costs, HP, damage, wave sizes, shard rewards) unless ALFA asks. They live in `TDEF`, `WDEF`, `EDEF`, `waveFor()`, `PERKS`, `UPS`, `PERM`, `QUESTS`, `NSV`, `DECO_DEF`, `MAST`, `FINDS`, `SKINS`, `CURSES`, the v1.7 hero tables (`GEAR`, `GEAR2`, `RAR_*`, `GEAR_SALV`, `SKILLS`, `XPV`, `PETS`, `PETV`, `PET_LV`, `MISS`, `MISS_SH`, `MISS_ALL`), the v1.7 Fungal Caves table `FUNG` (bounce speed, spore slow, limits), the v1.7 ore regrowth table `REGROW` (threshold, veins per dawn, vein size, depth bands, Core distance) and, from v1.5, `HEART`, `EVT`, `TRADES`, `STORM_BONUS`, `CROPS`, `RECIPES`, `THP` (tile health) and `BSTYLES`, `WFIRE` (weapon damage per shot, shots per second, pellets), (`ADV`, the night briefing's tuning, is UI only and not a gameplay table: it may be tuned freely) and from v1.6 the paid `SKINS` entries (`gem`, `fx`) and `server/catalog.json` (pack prices and gem amounts; real money, ask ALFA).
   - New content is added by appending entries, never by editing existing ones. Perks with a `lock` price stay out of the pool until unlocked (`perkPool()`, `META.unl`). Elites (`ELITE_OK`, `ELITE_OPT`) merge two monsters into one so a wave's total health does not change.
3. **Every new string goes in every language table** (`L.en`, `L.id`, `L.es`, `L.zh`, `L.pt`, `L.ru`, `L.de`, `L.ja`). Use `T(key)` or `F(key,{vars})`. Never hard-code visible text in markup or code, and never branch on `LANG` (`tests/i18n.py` checks key parity, placeholders and left-over English).
   - English is the main language: it is the default for new players (no browser-language detection) and the fallback for a missing key. Do not change that without ALFA.
   - Languages are listed in `LANGS`. To add one, add a row there and a full table in `L`.
   - Item text is keyed, not stored in the data tables: `d_t_*` turrets, `d_w_*` weapons, `d_p_*` perks, `d_u_*` shop upgrades, `d_c_*` characters, `d_f_*` difficulty, `d_m_*` permanent upgrades, `d_a_*` achievements, `d_d_*` decorations, `d_cu_*` curses, `qs_N` quests, `nt_*`/`nd_*` villager services, `vr_*`/`vl_*` villager roles and lines, `tu_N` tutorial, `tp_N` tips.
   - Names: the English name stays in the data table (`name` / `n`). A language may translate it with an optional `n_*` key, read through `NM(key, fallback)` or the helpers `tName`, `wName`, `eName`, `pName`, `cName`. Indonesian keeps English item names; all the other languages translate them.
   - Write plain words that players know from other games. Glossary: Shop / Toko (not "Forge"), perk / bonus (not "boon"), monsters / monster (not "hostiles"), game / permainan (not "run"), return to Core / pulang ke Core (not "recall").
   - Resource names come from `rn(k)` (`r_c`, `r_i`, `r_x`, `r_b`): Copper, Iron, Crystal, Blocks / Tembaga, Besi, Kristal, Balok.
   - Do not rename the English item, perk, enemy or achievement names (achievement names match `docs/ACHIEVEMENTS.md`). Short item tags are in `tg` (`tg_*` keys).
   - Text gets longer in other languages: check new UI in German and Russian (the longest), Spanish, and Chinese/Japanese (need larger small print: the `:is(:lang(zh),:lang(ja))` rules). Japanese has its own font stack under `:lang(ja)` so it never uses Chinese glyphs. Titles with text (`.hero h1[data-i18n]`) may wrap; the logo `<h1>` does not.
   - Never write a key letter in text. Write `{K_action}` (for example `{K_shop}`, `{K_night}`, `{K_lmb}`); `T()` fills it from `KL(action)` for the device used last (`INDEV`: keyboard with the player's rebinds, controller buttons from `PADL`, or the phone's on-screen buttons). `setDev()` refreshes the labels; `tests/i18n.py` checks that every language has the same `{K_*}` placeholders.
4. **Visual style:** premium dark UI with teal `#3ef0c3` and violet `#8f7bff` accents.
   - No black-and-gold schemes.
   - No white or light backgrounds.
   - Sprites are pixel art drawn in code (`buildTiles`, `buildActors`, `buildExtraArt`, `buildVillageArt`). Keep `image-rendering: pixelated`.
   - Motion is CSS under `MOTION & POLISH`. Entrance animations use `animation-fill-mode: backwards` so hover and press transforms still work afterwards. Lists that re-render (shop, lab, perks, villager) animate only while their screen has the `.fresh` class: call `fresh(id)` when the screen opens, not on re-render. Keep the `prefers-reduced-motion` rule.
5. **Saves:** the game uses the localStorage keys `deephold_save` (Cozy game), `deephold_save_ch` (Challenge game), `deephold_save_dy` (daily challenge), `deephold_save_wk` (weekly challenge), `deephold_save_pc` (Peaceful game), `deephold_meta`, `deephold_set`, `deephold_best`, `deephold_won` and `deephold_tut`. `preload.js` mirrors every `deephold_*` key to `userData/saves/deephold.json`.
   - One save per mode (`SLOT_KEY`, `slotOf()`, `readSave(slot)`): starting or losing a game in one mode must never touch another mode's save. `readSave()` rejects a save whose own mode does not match the slot.
   - Anything that pays Rift Shards during a game must be saved in the same step (see `dawnDone()` and the win branch of `endNight()`), or closing the game and replaying the night pays it again.
   - Never break old saves.
   - `load()` fills in defaults for missing fields. Follow that pattern when you add a field, and add it to `SAVE_KEYS`.
   - The game autosaves by day only (`canSave()` / `autoSave()`): at night start, every 20 s, on pause, and before leaving, quitting or closing. A night is always replayed from its start. The day timer `S.t` is saved so a reload cannot reset the day.
   - The game also saves when the page closes. A test that wipes `localStorage` in the middle of a game must leave the game first (`__DH.setModeRaw('menu')`), or the save comes back.
   - Anything that deletes a game must go through `ask()` (confirm dialog, Cancel is the default).
6. **Test hook:** `window.__DH` exists for automated tests. It is exposed only when the page is a local file or on localhost without `window.steamBridge` (as the Python tests use), or when the URL has `?debug`. It stays hidden on the public website. `main.js` adds `?debug` in dev runs (`npm start`) and when the packaged app is launched with `--dh-debug` (not `--debug`, which Electron reserves).
7. **Robustness:** the frame loop wraps each subsystem in `safe()`, and `reportErr()` shows a small box, keeps the error in `dh_errlog` and (in the app) in `userData/logs/errors.log`. Keep that pattern for new systems. Do not add anything that sends player data to a server without ALFA's decision.
8. **Touch:** on-screen buttons call `tkey()` / `onPress()` with the same keys as the keyboard, and a finger on the canvas goes through `pressL()` like the left mouse button. A new action needs a key first; then it can get a touch button. Check new HUD elements on a phone-sized landscape screen (`tests/touch.py` uses 844×390).
   - Gamepad menus: `padNav()` / `padClick()` remember the focused button by its data key (`padKey()`), so a list that re-renders keeps its focus. Give new list buttons a `data-*` key from `PADK`, and new long screens a `.sheet` so the D-pad can scroll them (`tests/padui.py`).
9. The game is called **Burrowlight** (ALFA's choice; "Deephold" was taken on Steam). Do not rename it again without ALFA.
   - Visible name: `<title>`, the two `<h1>` titles, `errReport()`, `productName` and `author` (the publisher name is the game name) in `package.json`, the window title in `main.js`.
   - Internal names stay as they were so old saves keep working: the localStorage keys `deephold_*`, the save file `saves/deephold.json`, `DEEPHOLD_USER_DATA`, `window.__DH` and the server folders in `deploy/web.sh`.
   - `main.js` copies saves from the old `<appData>/DEEPHOLD` folder once.
   - Capsules: `python tools/capsules.py`.

## Task list (in order)
1. **Run it:** done. `tests/electron_app.js` covers loading in Electron and saves surviving a restart.
2. **Package hardening:** done.
   - `__DH` is hidden in production (see rule 6).
   - Fullscreen uses Electron's `win.setFullScreen` through the bridge (`steamBridge.setFullscreen` / `isFullscreen` / `onFullscreen`) and is remembered in `userData/window.json`.
   - Dependency versions are pinned exactly (electron 45.6.0, electron-builder 26.18.0, steamworks.js 0.4.0).
   - The Steamworks redistributable is copied next to the exe (`extraFiles`).
   - The exe has an icon (`build/icon.png`, a placeholder made from the Core sprite) and the company name from `author` in `package.json`. ALFA chose the game name as the publisher name, so `author` is "Burrowlight" (app id `com.burrowlight.game`).
3. **Steam integration** (once ALFA has created the app in Steamworks):
   - Set the App ID.
   - Create the 45 achievements from `docs/ACHIEVEMENTS.md`.
   - Configure Auto-Cloud (root `%APPDATA%/Burrowlight`, subdirectory `saves`, `*.json`).
   - Add the Steamworks redistributable binaries to the build.
   - Upload with SteamPipe to a private branch.
4. **Steam Deck / controller:** test the Gamepad API with Steam Input on and off. Every menu must be navigable with D-pad + A/B.
5. **Performance:**
   - Profile on a low-end laptop.
   - Hot spots: `buildFF()` (a flow-field rebuild of about 7 ms on a desktop; since v1.7 it uses a typed-array heap and, at night, `ffAsync()` spreads a rebuild over update steps at most `FF_BUDGET` ms each while the old field stays in use; `buildFF()` stays synchronous for first use and tests), the lighting pass (lights and glows are drawn from cached sprites since v1.7) and particle counts. `heroV()` is cached per frame in `HVC`.
   - `buildFF()` distances must stay in a `Float64Array`: with float32, rounding made the Dijkstra skip most of the map and sometimes grow its heap until `RangeError: Invalid array length`. `tests/flowfield.py` guards this.
   - Target 60 fps at 1080p.
6. **Optional, only if ALFA approves:** split `game/index.html` into modules (for example with Vite) while keeping one bundled HTML output and identical behaviour.

## Code map (game/index.html)
Sections are marked with `/* ===== NAME` or `/* ----- name ----- */` comments.

| Area | What to search for |
|---|---|
| Data tables | `CONSTANTS` |
| i18n, settings, keybinds, sfx, music sequencer | `L={en:` (tables `en id es zh pt ru de ja`), `LANGS` (`[code, own name, short label, html lang]`, buttons in `#langSw`), `T()`, `NM()`, `SET`, `KB`, `TRK` (tracks menu, day, night, cozyDay, cozyNight, and from v1.7 deep and boss), `wantTrack()`, `musDeep()` |
| World generation | `gen()`, `genBiomes()`, `genChests()` |
| Procedural art | `ART` |
| Run setup | `newRun()`, `applyRunSetup()` (mode, character, difficulty, permanent upgrades) |
| Cozy rules | `coreDormant()`, `endNight()` (adaptive `S.ease`), `nightFactor()` |
| Village | `VIL`, `NSV` (NPC services), `DECO_DEF`, `villageDawn()`, `updateVillage()`, `drawVillage()` |
| Quests and journal | `QUESTS`, `questTick()`, `openJournal()` |
| Modes, demo, links | `MODE_UI`, `pickMode()`, `newGame()`, `DEMO`, `demoEnd()`, `LINKS`, `dayKey()`, `dailyScore()`, `peaceDawn()`, `seedCode()`/`parseSeed()` |
| Curses and Weekly (`/* ----- curses and weekly ----- */`) | `CURSES`, `curseV()` (effect, 1 when off), `curseBonus()`, `applyCurses()` (end of `applyRunSetup()`), `curseWave()` (Swarm, used in `startNight()`), `shopUp()` (No Repairs), `playerLightR()` (Darkness), `renderCurses()`/`toggleCurse()` (mode picker), `hudCurses()`, `curseLine()`; `weekKey()`, `weekSeed()`, `weekCurses()`, `weeklyScore()`, `expireWeekly()`, `weeklyCard()` |
| Enemy AI | `groundAI`, `flyAI`, `burrowAI` + `buildFF` (Dijkstra flow field toward the Core) |
| Turrets and projectiles | `updateTurrets` (7 defense types), Shop card stats (`tStatHTML()`/`wStatHTML()` from `tStat()`/`wStat()`, labels `st_*`), mastery (`MAST`, `openMast()`, `tStat()`), bullets, shells, rockets, bombs (`throwBomb()`, `bombBoom()`) |
| Treasures, map, photo, records | `FINDS`, `genFinds()`, `takeFind()`; `openMap()`/`drawBigMap()`; `openPhoto()`; `openRecords()` |
| Endless bosses, cave monsters | `EDEF.warden`/`tyrant` (`frostPulse()`, `lobFire()`), `EDEF.frostbat`/`cinder` (`flyAI`, `caveBats()`) |
| Input | smart tool and auto-shoot in `updatePlayer()` / `autoShoot()` / `aimAssist()`, gamepad in `pollPad()` / `padNav()`, touch in `pressL()` / `tkey()` / `touchVis()` |
| Saving and confirm | `canSave()`, `autoSave()`, `autoTick()`, `ask()`, `leaveRun()` |
| Meta | `META` (localStorage `deephold_meta`), `renderLab()`, `achv()` (calls `window.steamBridge.achieve(id)`) |
| Render | chunk-cached tiles, lighting, glow, overlay. `GZ` scales the world with resolution. Blood is visual only: `bleed()`, `addStain()`, `drawStains()`, colours in `BLD`, off with `SET.blood=false` (Settings > Blood). |
| Hit feel | death animation `addCorpse()`/`updateCorpses()`/`drawCorpses()` (visual only, not in `enemies`), `hitStop()` (in `frame()`, so `__DH.tick` ignores it), monster sounds `EVOICE`/`VOICE`/`VVOL`/`vsfx()` (recipes take an audio context so tests render them offline) |
| v1.7 monsters | `EDEF.splitter`/`mite`/`driller`/`mender`/`wyrm` (appended; on top of the old waves at the end of `waveFor()`), `splitUp()` (Splitter death), `menderAI()` (heals, never attacks), Wyrm via `spawnUnder()`/`burrowAI()`/`drawBurrower()`, `bossNight()` includes it |
| Monster Book | `MB_ORDER`, `MB_TR` (traits, `bt_*`), `mbKills()` (lifetime `META.st.k_<type>` + `NST` + `S.kt`), `mbData()`, `mbImg()`, `renderMBook()`, `openMBook(back)`/`closeMBook()`, mode `mbook`, texts `d_e_*`/`te_*`, `data-mb` |
| Hero screen (v1.7, `/* ----- hero: gear, level and skills, pets, daily missions ----- */`) | `GEAR`/`GEAR2`/`RAR_*`, `gearFound()` (night drops wait in `NGEAR` until `stCommit()`), `gearKeep()`; `SKILLS`, `lvOf()`, `skPts()`; `PETS`, `PETV`, `HPET`, `petUpdate()`, `drawPet()`, `buildPetArt()`; `MISS`, `missDay()`, `missCheck()` (`q_<id>` counters from `stAdd()`); `heroV(k)` (0 in Daily/Weekly) used by `skinFx()`, `skinFix()`, `hurtPlayer()`, `tileHP()`, `tCost()`, `fuelMax()`; `heroFix()` repairs `META.gear/sk/pets`; screen `openHero()`/`renderHero()`/`heroAct()`, mode `hero`, `data-hero`, texts `he_*`, `gb_*`, `gsl_*`, `rr_*`, `mi_*`, `d_pt_*` |
| Co-op (v1.7, `/* ----- co-op: a second player on the same screen ----- */`) | `P` is the player being updated or drawn, `P1` player 1, `P2` player 2 (or null); `PLS()`, `asP(p,fn)`, `nearPl(x,y)` (used per monster in `updateEnemies()` and per drop), `PIN` (player 2 input from `pollP2()`, called in `pollPad()`), `pAim()`, `curW()` (player 2 weapon `P2.wi`), `coopOn()` (`META.sel.coop`, off in Daily/Weekly), `coopFix()` (end of `newRun()`/`loadRaw()`, player 2 is never saved), `camFocus()`, `coopTick()`, `drawTag()`, mode picker `#coopSeg`/`data-co`, HUD `#p2Row` |
| v1.7 achievements | `ACH` entries 37-45 (`fungal` is 45, see Fungal Caves; `coop`, `hero10`, `hero30`, `legend`, `pets`, `missions`, `wyrm`, `mender`); `heroAch()` (level, Legendary, pets; called from `heroTick()`, the pet purchase in `heroAct()`, `newRun()` and `loadRaw()`), `gearKeep()` (Legendary), `missCheck()` (all 3 missions), `onKill()` (Wyrm via `achv(e.type)`, Menders via `mbKills('mender')`), `endNight()` (co-op if `P2`); test `tests/achv17.py` |
| Fungal Caves (v1.7, `/* ----- Fungal Caves (v1.7) ----- */`) | tiles `MYCO` (Mushroom Rock), `SPORE` (Spore Ore, drops 1 Iron + 1 Copper in `breakTile()`), `BOUNCE` (building style, `onBounce()` in `updatePlayer()`, `P.bnc`); numbers `FUNG`, depths `FUNG_D0`/`FUNG_D1`; `fungCols()` (`FX`, a third of the columns), `genFungal()` (in `gen()`, noise only), `fungInit()` (on load, `FUNGW` = the world has the biome), `inFungT()`/`inFung()`; floor mushrooms `c.fm` in `renderChunk()`/`drawTiles()`, wall `BACKT.f`, art `buildFungalArt()`; Sporeling `EDEF.sporeling`, `sporeTick()` (spawn/leave), `sporeAI()`, `sporeCloud()` (`P.sporeT`, `e.sslow`, `slowMul()`), `SPC`/`drawSpores()`; wild Glowcaps `GCAP`/`genGcaps()`, `S.gcap` (saved, `gcapFix()`), `gcapTick()`, `drawGcaps()`; music `TRK.fungal`, `musFung()`; achievement `fungal` |
| Ore regrowth (v1.7, `/* ----- ore regrowth (v1.7) ----- */`) | `REGROW`, `isOreT()`, `oreCount()`, `regrowOn()` (below `REGROW.pct` of `S.ore0`, off in Daily/Weekly), `regrowN()` (veins scaled by W/240), `regrowViews()`/`regrowSeen()` (every player's screen, the camera's next targets: `camFocus()`, a dead player's respawn, the co-op midpoint), `regrowOk()` (natural rock only, not Rift, not near Core or village), `regrowOre()` (ore by depth), `regrowDawn()` (end of `villageDawn()`, seeded by `hash()` + day); `S.ore0` saved (old saves: ore at first load, `REGROW.est` per column if none is left), text `rg_new`; test `tests/regrow.py` |
| Launch polish (v1.7) | Text size: `SET.txt`, `TXSZ`, `TXS`, `txtMul()` (cap on small screens, used in `resize()` for `--z`), toggle `#tTxt`; first-game hints: `HINT` (UI thresholds), `HINTS`, `hintsOn()`, `hintTick()` (in `update()`; the `core` hint checks `nearPl(core)`, not `P`), `META.hint` (once per profile), `S.shopSeen` (set in `openShop()`), Settings > Hints `SET.hints`/`#tHint`, texts `hn_*`; Steam links: `LINKS`, `openStore()` (bridge `steamBridge.openStore` -> `link:store` in `main.js`, Steam overlay store page), `linkUI()` (from `refreshMenu()`), demo `#mWish`/`#dmWish`/`#dmSteam`/`#dmWl`, text `dm_wl`; co-op join toasts in `pollPad(dt)` (frame time from `frame()`, 1/60 when a test calls it bare; `PIN.had`, `PIN.waitT`, texts `co_join`/`co_left`/`co_wait`); test `tests/polish.py` (also the overflow sweep for ru/de/ja/pt at 844x390) |
| Night briefing (`/* ----- night briefing (readiness advisor) ----- */`) | `ADV` (UI-only tuning, not gameplay numbers: the readiness model is described in the comment above it), `briefOn()` (off in Peaceful, the tutorial and with `SET.brief='off'`), `advEval()` (threat from `advWave()` = the day panel's wave, times monster speed on Rift Storm nights and with Frenzy, vs turret DPS `advTV()`/`tStat()`, weapon `wStat()` capped at `ADV.wCap` of the need per player, Core, walls; flyers need anti-air turrets worth `ADV.airShare` of their own need, else at most Risky), `advGet()` (cached `ADVC`, a few times per second), `advRecs()` (max 4, real names and costs, `advPick()`, `advCostN()`, `advAfford()`), `advTip()`; chip `advHud()`/`#advChip` in the day panel; gate `nightKey()` (key, `#nightBtn`, player 1's pad; player 2's pad only opens the briefing, never starts a night, nothing with `off`) opens `openBrief()` (mode `brief`, `#brief`, buttons `#brPrep`/`#brShop`/`#brGo`; in the briefing the pad night button starts the night even on the D-pad, hint `adv_keys`, or `adv_keys2` when night is bound to A/B; exception `briefDNav()`: night on a D-pad direction and shopping-list lines shown = the D-pad navigates to them, hint `adv_keys2`) on Risky/Danger or always with `SET.brief='on'`; `__DH.startNight()` and the day timer never ask; setting `SET.brief` (`on` default since `SET.briefV=2`, `danger`, `off`; `BRIEF_SET`, `#tBrief`); texts `adv_*`, `g_brief`, `g_br_*`; shopping list (section under "What to do"): `advPlan()` (greedy over real Shop items: each step tries every item on a temporary copy of the state, gain = rise of `slObj()` (`advEval().score` + `ADV.slAir` × covered share of the flyers' need, so air turrets that lift the flyer cap only together still count), divided by `advW()` with `ADV.slW`, up to `ADV.slN` of one turret, best that fits the ore left; state restored in `finally`), reasons `advThreat()`/`slWhy()` (`rs_*`), `slPlan()` (cached `SLC` by `slSig()`), `slHTML()` (`#brSL`, `#brSLT`, `data-sl` buttons, in `PADK`), `slGo()` (Shop item: `shopFocus()`; turret upgrade `up:*`: back to the game with the `sl_uphow` toast), `slRecs()` (Shop ★ `sl_rec` tags, `.card.slrec`/`.srec`, day only, off with the briefing off), `slMax()` (`ADV.slMax`, `ADV.slMaxS` on short screens), `advRecs(a,plan)` with list lines: `adv_r_list` instead of its own build/weapon/repair/bomb/boss-turret lines (the flyer line only when the list has no air turret), no `adv_r_spend`, no `adv_r_up` when the list has an upgrade, texts `sl_*`, `rs_*`; test `tests/advisor.py`; **shopping-list guide** ("Follow the list", `#brGuide`, line chips `.slgo`; a line or the button calls `gdStart(id)`): `GD` (UI only, never saved, never buys: the player presses Buy and places), `gdNext()` (next line not done that the ore pays for; Shop on its tab + `shopFocus()`, or for `up:*` back to the game with glowing turrets), counted by `gdBuy()` (from `buy()`), `gdPlaced()` (from `tryPlace()`), `gdUpg()` (from `upgradeTurret()`); `{K_shop}` on an upgrade line = `gdSkip()`; ends with `gd_done`/`gd_poor` toasts or `gdEnd()` on Esc, `closeShop()` (the guide itself calls `closeShop(true)`), `#gdStop`, `cancelPlace()`, `startNight()`, `setMode()` to menu/over/win and `newRun()`; Shop banner `gdBarUI()` (`#gdBar`, called from `renderShop()`); **placement spots** for any turret bought by day (`psOn()`: not tutorial, Peaceful or briefing Off): `PSG` (UI-only heuristic tuning, described above it), `psGet()` (cached `PSC` by turrets, day, language; tile changes `TVER` (bumped in `markDirty()`) and a new flow field `FFV` refresh it at most every `PSG.every` ms), `psCalc()` (never rebuilds the flow field except on first use; by day `ffAsync()` also runs while placing; reused buffers `PSB`/`psBuf()`; flow-field path weights + sky weights in summed-area tables, roles dps/air/frost/far/trap/trapb, side and same-kind terms, best 3 at least `PSG.gap` apart), `psSnap()` (the swap key while placing, pad X, touch `#tbSwap`; `PSN` until the mouse moves), `plCell()` (the placing cell), `psNear()` (a click one tile off a spot places on it), drawing `drawSpots()`/`drawGuide()`/`gdArrows()` (clear of `phRect()` and the card's `tipRect()`; last point in `GDA`), safety: `unPlace()` (a waiting turret goes back, quietly; called by `openShop()`, `buy()` of a turret and `gdStart()`; `cancelPlace()` is the player's cancel), `GDLK`/`GD_LOCK` (a Shop opened by the guide ignores `buy()` for 0.45 s), `gdHud()` moves on from an upgrade line with no turret left, card `gdHud()` (`#psTip`, hides the tip panel `.quest.psoff`), texts `gd_*`, `ps_*`; test `tests/guide.py` |
| Credits | `openCredits()`, mode `cred`, `CREDIT_BY` |
| World size | `WSIZES`, `setWorld()`, `sizeOf()`, `sizeUI()`, `worldCode()`/`parseSize()`; old saves: `growWorld()` (keeps the dug rows, regenerates the rest) |
| Rift Depths and Rift Heart | tiles `RIFTROCK`, `RIFTORE`, `HEARTWALL`, `RIFT_D`; `genRift()`, `hasRift()`, `riftSeen()`; `HEART`, `heartSpawn()`, `heartUpdate()`, `hurtHeart()`, `heartDie()` (pays once, saved in the same step), `drawHeart()`, `buildRiftArt()`; `S.drill`, `S.heart`, `S.hhp` |
| Day events and Rift Storms (`/* ----- Events (v1.5) ----- */`) | `EVT`, `dayEventOf()` (from the world seed and the day), `dayEvent()` (called from `villageDawn()`), `launchMeteor()`/`meteorHit()`, `placeVein()`, the trader (`TRADES`, `traderOffers()`, `NSV.trader`, `npcN()`), `stormNight()`/`bossNight()`, `STORM_BONUS`, `updateEvents()`, `drawEvents()` |
| Building styles | `WOOD`, `GLASS`, `PLAT`, `DOOR`, `SOIL` (v1.7, looks like dirt, appended to `BSTYLES`), `BSTYLES`, `isBuilt()`, `cycleBlock()`, `placeBlock()`; `solid()` treats platforms as open, `moveBody(b,dt,k)` (`'p'` walks through doors and lands on platforms, `'e'` falls through them), `P.drop` (the `down` key) |
| Gems shop (v1.6) | paid `SKINS` (`gem`, `fx`), `SHOP`, `shopInit()`/`applyWallet()`/`shopUpd()`, `wornSkin()`, `skinFx()`/`skinV()` (1 in Daily/Weekly), `skinFix()` + `S.skb` (saved as base values, bonus re-added on load), `renderGems()`, `openTopup()`/`renderTopup()`/`tuBuy()`/`gemLeft()`, `shopCall()`; paid suit ownership never comes from `META` |
| Accessibility (`/* ----- settings ----- */`) | `SET.shk`/`shkV()` (shake strength, `SET.shake=false` = 0), `SET.vib`/`vibV()`, `rumbleP(p,s,ms)`/`rumbleNear()` (pad rumble, player 2's pad is `PIN.idx`), `SET.cb` + `applyA11y()` (colour-blind SVG filters `#cbD/#cbP/#cbT` on `#game` and `#hud`), `SET.rflash` (reduce flashes, visual only), `SET.hc` (`html.hc` high-contrast HUD), pad remap `PACTS`/`PB`/`DEF_PB`/`PB_OK`/`PBN`/`SET.pb`, `setPad()`, `padReset()`, `padLabels()` (fills `PADL`), `prebind`, `#pgrid`/`data-pb`; `pollPad()`/`pollP2()` read `PB` |
| Farming and cooking (`/* ----- farming and cooking ----- */`) | `CROPS`, `RECIPES`, `DECO_DEF.plot`, the `cz` flag, `FARM_Q`, `farmFix()`, `farmDawn()`/`farmGrow()`, `nearFarm()`/`talkPick()`, `openFarm()`/`renderFarm()`, `cook()`, `mealFx()`, `farmHud()`, `farmJournal()`, `drawFarm()`, `buildFarmArt()` |
