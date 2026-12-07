# Burrowlight v1.6

*Called DEEPHOLD until v1.3.*

> Working with Claude Code? Start with `CLAUDE.md`. The first prompt to paste is in `PROMPT_FOR_CLAUDE_CODE.md`.

The playable game is `game/index.html`: a single HTML file with no dependencies. Open it in Chrome to play. This folder wraps it in Electron and hooks up Steam (achievements, overlay, cloud saves).

## Quick start

```bash
npm install            # electron, electron-builder, steamworks.js (exact versions, see package-lock.json)
npm start              # runs the game in an Electron window
npm run dist:win       # unpacked Windows build in dist/win-unpacked (Burrowlight.exe)
```

- `steam_appid.txt` contains `480` (Valve's Spacewar test app), so the overlay and achievement calls work before Burrowlight has its own App ID.
- Replace `480` with the real App ID once the app exists in Steamworks.
- The Steamworks redistributable (`steam_api64.dll` on Windows, `libsteam_api.so` on Linux) is copied from the steamworks.js package into the build root automatically (`extraFiles` in `package.json`).
- Dependency versions are pinned exactly in `package.json` and `package-lock.json`. Upgrade them on purpose, then rerun the tests.

## Web version (browser)

The same `game/index.html` runs on any web server. Saves stay in each visitor's browser (localStorage), and `window.__DH` is hidden unless the URL has `?debug`.

Burrowlight gets its own nginx site (`/var/www/deephold`, the folder keeps its old name), separate from any other site on the server. On a server with nginx, as root:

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
| Achievements | `preload.js` → `window.steamBridge.achieve(id)` → `main.js` → `steam.achievement.activate(id)` | The game calls this whenever an achievement unlocks. The 45 API names are listed in `docs/ACHIEVEMENTS.md`. |
| Overlay | end of `main.js` | `electronEnableSteamOverlay()` |
| Saves | `preload.js` | Restores the `deephold_*` localStorage keys from `userData/saves/deephold.json` at startup and writes them back every 10 seconds, on quit, and whenever the game asks (`steamBridge.flush()` right after a pause / leave / quit save). Writes go to a temp file first, then replace the save. |
| Quit and error log | `main.js` + `preload.js` | `steamBridge.quit()` closes the app. `steamBridge.logError(text)` appends to `userData/logs/errors.log` (main-process crashes are logged there too). |
| Fullscreen | `main.js` + `preload.js` | F11, Alt+Enter and the in-game Settings toggle all use `win.setFullScreen` (the toggle goes through `window.steamBridge.setFullscreen`). The choice is remembered per machine in `userData/window.json`, outside the cloud-synced `saves` folder. |
| Gems shop | `shop_client.js` + `main.js` + `preload.js` → `window.steamBridge.shop` | Top up and Gem Suits through `server/shop.js`; see `docs/SHOP.md`. Off while `shop.json` has no `url`. |
| Test hook | `main.js` | `window.__DH` is only exposed in dev runs (`npm start`) or when the packaged game is launched with `--dh-debug`. |

**Steam Auto-Cloud:** set the root to the app's `userData` folder (on Windows: `%APPDATA%/Burrowlight`; saves from the old `%APPDATA%/DEEPHOLD` folder are copied over once), subdirectory `saves`, pattern `*.json`.

**localStorage keys used by the game:**

| Key | Contents |
|---|---|
| `deephold_save` | Cozy game in progress |
| `deephold_save_ch` | Challenge game in progress |
| `deephold_save_dy` | Daily Challenge game in progress |
| `deephold_save_wk` | Weekly Challenge game in progress |
| `deephold_save_pc` | Peaceful game in progress |
| `deephold_meta` | Shards, unlocks, achievements, stats |
| `deephold_set` | Settings and keybinds |
| `deephold_best` | Best run |
| `deephold_won` | Whether the game has been beaten |
| `deephold_tut` | Tutorial completed |

## What's new in v1.6

- **Gems and Gem Suits (Steam app only).** Players can top up gems with real money through Steam and spend them on 6 Gem Suits in the Rift Lab. Each suit gives a small bonus while it is worn: Aurora +5% weapon damage, Quartz +5% digging speed, Bastion +5% max health, Comet +5% move speed, Circuit +5% turret damage, Aegis +5% Core max health. Only one suit is worn at a time, the bonus never stacks and is off in the Daily and Weekly Challenges. Rift Shards are never sold; no loot boxes, no timed offers. Unlocking a suit does not count for the costume achievement.
- **Prices** (from market research, `docs/SHOP.md`): 500 gems USD 4.99 / Rp44.999, 1000 gems USD 8.99 / Rp79.999 (each step up is better value: 500 gems, 1000 gems, the 3-suit bundles, then the Complete Bundle; there is no 3000-gem pack, the Complete Bundle replaces it) (EUR like USD; other currencies pay the USD price, converted by Steam). Every suit costs 500 gems.
- **How it works:** `server/shop.js` (a small Node server on the VPS, the only place with the Steam publisher key) talks to Steam's Microtransactions Web API, keeps gems, suits and orders, and signs the player's suits so they work offline. `shop_client.js` in the app talks to it over TLS pinned to the server's own certificate. The game reads everything through `window.steamBridge.shop` (`info`, `open`, `buy`, `unlock`, `cancel`, `onUpdate`). Setup for ALFA: `docs/SHOP.md` "Setup for launch" and `bash deploy/shop.sh` on the VPS.
- **Bundles** (approved by ALFA): Starter Pack 500 gems USD 2.99 / Rp27.999 (once per account), Fighter Bundle (Aurora, Circuit, Bastion) and Explorer Bundle (Quartz, Comet, Aegis) USD 12.49 / Rp112.999 each, Complete Bundle (all 6 + the exclusive Prism Suit, looks only) USD 22.99 / Rp206.999. Suits already owned come back as 500 gems each. The main menu has a Gem Shop button; the web version shows a preview without buying.
- **Off until configured:** `shop.json` ships with an empty `url`, so builds made before the server is set up show "The gem shop is not available right now". The web version and the demo show the suits as Steam-only.
- **Gem Shop on the main menu (every build):** next to Rift Lab. In the Steam app with the shop on it opens Top up; on the web, in the demo or with the shop off it opens a preview (the 2 packs in USD, the 6 Gem Suits and their bonus, "Get it on Steam") with no Buy button (`openGemShop()`, `openPreview()`, `SHOP_PV`).
- **Safety:** gems are credited once per order (also after crashes, retries and lost connections; a sweep credits players who paid and closed the game), refunds and charge-backs take gems and suits back, sandbox and live data are kept apart, daily backups, and an admin command to delete a player's data.
- **Shop card stats:** every turret card shows DAMAGE, SPEED (hits per second, or "Once" for the mine) and RANGE (tiles, "Touch" for the spike trap), and every weapon card DAMAGE (×pellets), SPEED and DPS. The numbers include the player's current upgrades, perks, character and Gem Suit (`tStat()`, `wStat()`; weapon base numbers moved unchanged into `WFIRE`).

## What's new in v1.7

- **New monsters (v1.7, numbers approved by ALFA):** they come on top of the old waves, so nights are harder. **Splitter** (from night 4, 50 HP, 6 damage) splits into 2 **Splitlings** (14 HP) when it dies; **Driller** (from night 5, 70 HP, 10 damage) breaks blocks 3x as fast as a Crawler; **Mender** (from night 6, flies, 30 HP, never attacks) heals other monsters within 3 tiles by 6 HP per second (it follows monsters in the open, never into rock, and flies into the Core when it is the last one left); **Rift Wyrm** (boss after night 10: nights 14, 24, 34…, 3,200 HP, 28 damage) tunnels to the Core like the Queen and calls Burrowers, and pays 20 Copper, 12 Iron, 6 Crystal like the other endless bosses. Code: `EDEF.splitter/mite/driller/mender/wyrm`, the end of `waveFor()`, `splitUp()`, `menderAI()`, `drawBurrower()` (Wyrm segments `wseg`).
- **Hero screen (v1.7, numbers approved by ALFA):** a new main-menu button "Hero · Lv n" with four tabs. Everything is kept between games in `META` and gives no bonus in the Daily and Weekly Challenges; Peaceful earns no XP, gear or mission progress. Bonuses are read where they apply (`heroV()` in `skinFx()`, `skinFix()`, `hurtPlayer()`, `tileHP()`, `tCost()`, crits, double ore, `fuelMax()`), never written into the game save, so a save never holds them.
  - **Gear:** 4 slots (Helm +10/20/35/50 max health, Armor -3/6/10/15% damage taken, Boots +10/20/30/45% jetpack fuel, Ring +4/8/12/16% weapon damage) in Common/Rare/Epic/Legendary; Epic and Legendary also dig 10/20% faster. Chests hold gear 25% of the time (60/28/10/2%), every boss and the Rift Heart drop one (Rare 60%, Epic 32%, Legendary 8%). Breaking gear down gives 1/2/4/8 Rift Shards; the bag holds 40 and breaks down new gear when full. Gear found at night is kept at dawn (`NGEAR`, `gearCommit()` in `stCommit()`), so a replayed night does not give it twice. Code: `GEAR`, `GEAR2`, `RAR_*`, `gearFound()`, `gearKeep()`, `META.gear`.
  - **Level and skills:** XP from kills (1), bosses (+50), nights (20) and missions (50) (`META.st.xp`, `lvOf()`, `xpNeed(l)=100+50(l-1)`, max level 30). One skill point per level for a tree of 15 skills in 3 branches (Miner, Fighter, Builder), 3 ranks each, free reset (`SKILLS`, `META.sk`, `skPts()`).
  - **Pets:** one comes along: Glim (free, lights the way and pulls ore from 8 tiles), Bolt (60 Shards, zaps the nearest monster for 4 damage a second), Gloop (90, heals 1 health every 3 s), Digby (120, brings 2 Copper every 30 s by day). A pet levels up with the nights it spends with you (3, 8, 15, 25 nights), +20% effect per level (`PETS`, `PETV`, `PET_LV`, `META.pets`, `META.st.pn_<id>`, `HPET`, `petUpdate()`, `drawPet()`).
  - **Daily missions:** 3 a day picked from the UTC date (defeat 40 monsters, dig 150 blocks, open 2 chests, survive 3 nights, defeat a boss, defeat 3 elites). +5 Shards and +50 XP each, and +10 Shards and a Rare or better gear for all three. Progress comes from the lifetime records (`q_<id>` counters added by `stAdd()`), so night progress counts at dawn (`MISS`, `missDay()`, `missCheck()`, `META.miss`).
- **2-player co-op (same screen):** pick "2 players" under the world size in the mode picker (`META.sel.coop`). Player 2 plays with a gamepad: the second pad, or the only pad while player 1 keeps keyboard and mouse. Both share the Core, ores, Shop and perks; each has own health (it follows player 1's max health), fuel, tool and weapon pick. Monsters go for the nearest player, the camera follows the middle of both, and player 2 who stays off the screen for 4 s jumps back to player 1. Player 2 is not saved (a loaded game puts them back at the Core) and the Daily and Weekly Challenges are single player. Code: `/* ----- co-op ----- */` (`P1`, `P2`, `PIN`, `asP()`, `nearPl()`, `pollP2()`, `coopFix()`, `camFocus()`, `coopTick()`).
- **More music:** two new tracks in the music sequencer: a slow, dark *deep caves* track by day from 50 tiles down (back to the day music above 42), and a fast *boss* track while a boss is alive at night or the Rift Heart is awake. Code: `TRK.deep`, `TRK.boss`, `wantTrack()`, `musDeep()`.
- **Smoother on slow computers:** the burrowers' path map is rebuilt a little at a time at night instead of in one go (no more short stalls every 0.8 s), and lights and glows are drawn from cached images.
- **Soil blocks:** a sixth building style that looks like the natural dirt, for patching dug ground (same cost and health as the other styles; `SOIL`, `bs_soil`).
- **Monsters tonight:** the day panel shows the coming night as a row of chips (monster icon and count, the name as tooltip, bosses first as a red chip with the name, a Rift Storm badge next to the label). Code: `waveHTML()`.
- **Monster Book:** a bestiary of all 20 monsters and bosses (with the Sporeling), opened from the main menu or the Journal. A monster stays "???" until the player has defeated one; then it shows its picture, role (monster, boss, endless boss, cave monster, final boss), base HEALTH, DAMAGE and SPEED from `EDEF`/`HEART`, how many the player has defeated in total, traits, a short description and a tip. Kills are kept for life per monster (`META.st.k_<type>`, night kills count at dawn like every record; old saves keep their Burrower count). Code: `MB_ORDER`, `MB_TR`, `mbKills()`, `mbData()`, `renderMBook()`, `openMBook()`/`closeMBook()`.
- **Accessibility settings:** a new *Accessibility* block in Settings. **Colour-blind mode** (Off, Red-green deuteranopia, Red-green protanopia, Blue-yellow tritanopia) puts a daltonize colour matrix (inline SVG `feColorMatrix`, `#cbD/#cbP/#cbT`, CSS `filter:url()`) on the game canvas and the HUD; **Shake strength** 0-100% (`SET.shk`, `shkV()`; old settings with `shake:false` read as 0%); **Reduce flashes** (`SET.rflash`: dimmer and smaller explosion and lightning flashes, no white hit sprites, a calm hurt vignette; visual only); **High-contrast HUD** (`SET.hc`, `html.hc`: solid panels, thicker borders and outlined bars and monster health bars). Under Gamepad: **Vibration** 0-100% (default 60%, `SET.vib`, `rumbleP()`/`rumbleNear()`: hurt, explosions near you, Core hit, boss roar; in co-op only the hurt player's pad) and **button remap** for the in-play actions (jump, Shop, swap weapon, return to Core, map, start night, talk, journal, upgrade; `PACTS`, `PB`, `DEF_PB`, `SET.pb`, `setPad()`, `padReset()`). Pick an action, press a pad button; the prompts (`PADL` via `padLabels()`) and the pad help follow it. Menu buttons (confirm, back, D-pad, MENU) stay fixed.
- **Fungal Caves (numbers approved by ALFA):** new worlds of every size get a fungal layer 20-46 tiles down in wide patches across a third of the world's width. **Mushroom Rock** replaces the stone there (Stone health) with glowing mushrooms on the cave floors and a violet cave wall, and **Spore Ore** (Iron health) drops 1 Iron + 1 Copper. The layer is made from noise only, so the rest of a world from the same code is unchanged; old saves keep their own tiles. **Bounce Shroom** is a seventh building style (1 Block, Wood health): a player who lands on it is launched to twice the height of a jump (vy -693 = -490 x 1.414, because height grows with the square of the speed; hold Down to stand on it); monsters are not launched. **Sporeling** (34 HP, 5 damage, speed 40, slower than the Crawler's 58; breaks no blocks; cd 0.8 copied from the Crawler; 40% chance of 1 Copper like the Shade; 80% health like the other cave monsters) walks out by day when a player is in the fungal caves, at most 3 at once, never at night or in night waves; when it dies its spore cloud slows players and monsters within 2.5 tiles by 40% for 2 seconds (frost still wins at 55%). In Cozy and Peaceful up to 12 **wild Glowcaps** grow on fungal floors; walking over one gives a Glowcap seed (saved in `S.gcap`). A soft new music track plays in the fungal caves by day (boss > deep caves > fungal > day), and **Spore Explorer** is the 45th achievement. Code: `MYCO`, `SPORE`, `BOUNCE`, `FUNG`, `genFungal()`, `fungInit()`, `inFungT()`, `genGcaps()`, `sporeTick()`, `sporeAI()`, `sporeCloud()`, `onBounce()`, `musFung()`, `TRK.fungal`.
- **Ore regrowth (numbers approved by ALFA):** dug holes are never refilled; instead, once the ore left in a world (Copper, Iron, Crystal, Spore Ore; Rift Ore not counted) drops below 25% of the ore it had at creation, every dawn turns intact natural rock (Stone, Ice, Basalt, Mushroom Rock; never built blocks, air, dirt, Rift Rock or the Heart Wall) into 6 new veins of 3-5 tiles on a Medium world (W/240 scaled, rounded, at least 1: 5 on Small, 8 on Large). Ore by depth: Copper above 30, Iron with 20% Copper from 30 to 60, Iron with 30% Crystal below 60; never in the Rift Depths. Veins are at least 15 tiles from the Core, never on any player's screen (co-op included; also the screens the camera is about to move to: its target, a dead player's respawn at the Core, the middle of two players), appear on the map, and the morning message says "New ore veins appeared underground". All modes but Daily and Weekly. Placed with `hash()` of the world seed and the day only, so it is the same every time. The start count is saved as `S.ore0`; an older save uses its ore at first load (after an old 240x130 save has grown), or, with no ore left, an estimate of 6.4 ore tiles per column (`REGROW.est`). Code: `REGROW`, `oreCount()`, `regrowOn()`, `regrowDawn()` (called from `villageDawn()`), `regrowOk()`, `regrowOre()`. Test: `tests/regrow.py`.
- **Launch polish:**
  - **Text size** (Settings > Accessibility): Normal, Large, Extra large (100% / 115% / 130%) on top of the UI size, for the HUD and every menu, not the game world (`SET.txt`, `TXSZ`, `TXS`, `txtMul()` in `resize()`). Short or narrow screens get at most 110% (phones in landscape, under 520 px high or 900 px wide) or 120% (under 700 px high or 1200 px wide), so the layout still fits; a Steam Deck (1280x800) and 1080p get the full size. A missing or broken value reads as Normal.
  - **First-game hints** in the tip box, from a play test of the first 10 minutes (each once per profile, only while it applies, never during the tutorial, in the Daily or Weekly, or for players with 6+ nights; Settings > Hints turns them off, `SET.hints`): no digging after 40 s of day -> how to dig; Challenge half over (Cozy: 90 s) with ore for a turret and no defense -> open the Shop; 40+ Copper and no Shop visit this game -> spend it; Cozy day 1 with a turret after 150 s -> there is no timer, start the night yourself; the Core is hit while every player is more than 22 tiles away (in co-op the player nearest the Core counts, `nearPl()`) -> return to Core. Code: `HINT` (UI thresholds only), `HINTS`, `hintTick()`, `META.hint`, `S.shopSeen`; texts `hn_*`.
  - **Demo Wishlist button:** with `LINKS.steam` set, the demo menu shows a big "Wishlist on Steam" button with a note (`#mWish`, `#dmWish`), and the demo end screen shows it first (`#dmSteam`, note `#dmWl`). In the Steam app it opens the store page in the Steam overlay (`steamBridge.openStore` -> `link:store` in `main.js`), in a browser a new tab. Hidden while `LINKS.steam` is empty (`linkUI()`). The game does not claim that demo progress carries over (it does not, see `docs/STEAM_LAUNCH_KIT.md`).
  - **Remote Play Together:** a controller that connects mid-game in a 2-player game joins as player 2 with a toast ("Player 2 joined with a controller", and a toast when it disconnects); while player 2 has no controller the game says once per game "press a button on a controller to join" after 1.5 s of real time (`pollPad(dt)` gets the frame time, so the wait is the same at any refresh rate). The mode picker's co-op line explains it. Steamworks steps and store feature tags: `docs/STEAM_LAUNCH_KIT.md` section 6. Test: `tests/polish.py`.
- **Night briefing (readiness advisor):** the day panel shows a small chip under "Monsters tonight": **Defenses: Ready / Risky / Danger** with a bar (teal, amber, red-violet; click it for the full briefing). It compares the coming night (the same wave as the day panel, with difficulty, Cozy ease, curses, day scaling, flyers, burrowers and bosses, faster monsters on Rift Storm nights and with Frenzy; flyers need turrets that hit flyers, one Frost Pylon is not enough) with your defenses (every turret's real stats from `tStat()`, upgrades and mastery, Frost slow, your best weapon from `wStat()` (at most 30% of the need per player: a strong gun never replaces turrets), player 2, Core health and armour, built blocks around the Core). Pressing the night key (N by default, or the Night button, or a controller; player 2's controller only opens the briefing, so a co-op partner never starts the night by accident) on a Risky or Danger night opens the **Night briefing** first instead of starting the night: tonight's monsters, the readiness bar, up to 4 concrete tips with real names and costs ("Build Bolt Turret ×2 near the Core (23 Copper)", air turrets when flyers come and you have none, closing tunnels for Burrowers, a Rift Mortar on boss nights (a Flame Turret or Tesla Coil next to the Core for the burrowing Burrow Queen and Rift Wyrm, which the Mortar cannot reach), "at least ×6 and upgrade" when even 6 more turrets are not enough, Core repair, Weapon Power or a better weapon, turret upgrades, turrets on both sides, bombs, a meal, spending left-over ore), each with "You can afford it now" or "Mine 12 Iron more first", and one strategy tip per night. Buttons: Prepare first (default), Open Shop (the Shop key), Start night anyway (the night key again). A Ready night starts at once with "Defenses ready". Game time stops while the briefing is open, like the Shop. Settings > Night briefing: When in danger (default), Always, Off (the old behaviour). Never in Peaceful or the tutorial; in the Daily and Weekly it is advice only. The model and its tuning (`ADV`, UI only, no gameplay number) are described in the comment above `ADV`.
- **Shopping list in the night briefing:** under "What to do" the briefing now plans how to spend the ore you have **right now** on tonight's best buys: up to 5 lines (3 on a phone), each with the item's Shop icon, the action and count ("Buy Bolt Turret ×6", "Upgrade Bolt Turret ×4 → Lv 3", "Upgrade Weapon Power → Lv 4", "Buy Railgun"), its cost and a short reason tied to tonight ("hits the flyers (Shade ×9)", "chains through groups (Crawler ×54)", "for the Titan", "the Core is at 40%"), then "Total: … — left: …" and what to mine next ("Next: Buy Tesla Coil — mine 9 Iron more"). With no useful item in reach it says what to mine for the next one. It works on Ready nights too and replaces the old "You have ore left over" tip. The plan is greedy over the real Shop: new turrets (`tCost()` with all discounts), upgrades of placed turrets, Weapon Power, better weapons, Core Armor, Repair Core (not with No Repairs), Stronger Walls and Bombs, respecting max levels and owned items; each step tries every item on a temporary copy of the state, takes the rise of the readiness score (`advEval()`) plus credit for the part of the flyers' need already covered (so the air turrets that together lift the flyer cap are bought one by one), divides by the ore weight (Iron 1.6, Crystal 3, Rift Ore 4) and buys the best that fits the ore left, so missing anti-air jumps first and repeats get less useful (up to 20 of one turret on a line, so a big pile of Copper is spent). With a list, "What to do" gives no build, weapon, repair or bomb order of its own (it would name other items): one line says to follow the list. Click, tap or press A on a line: the Shop opens on that item (tab, scrolled into view, highlighted, focused); a turret-upgrade line goes back to the game, makes the turrets that can still be upgraded glow and says "Point at a Bolt Turret and press E". While it is day the Shop marks the list's items with **★ Recommended**. Gamepad: with list lines shown, the D-pad moves to them (also when the night button is a D-pad direction, which then does not start the night: A on Start night does); without lines the night button starts the night as before.
- **Follow the list (shopping-list guide) and where to place turrets:** the shopping list has a **Follow the list** button and a "Buy →" chip on every line ("Show →" on turret-upgrade lines). The button or any line starts a guided round from that line: the Shop opens on the item with a banner ("Shopping list 2/5 · Buy Bolt Turret (3/7) · Press BUILD, then place it on a glowing spot", a Stop button). A turret bought from it goes straight to placing; once it stands, the Shop opens again on the same line until its count is placed, then on the next one. Weapons and Shop upgrades move on at once. A turret-upgrade line goes back to the game: the turrets that can still be upgraded glow, the nearest has an arrow with "Upgrade: E" (off-screen: an arrow at the screen edge), a card counts "Upgrade Bolt Turret: 1/4"; the Shop key goes on to the next item. The guide ends with "Shopping list done! Press N when you are ready.", or "Not enough ore for …: mine … more." when the ore runs out, or on Esc, the Shop's close button, Stop, cancelling the placement, night start and leaving the game. It never buys anything: the player presses the Shop's button and places the turret; nothing about it is saved.
  **Suggested spots** (every turret bought by day, not only from the guide; not in the tutorial, Peaceful or with the briefing Off): while placing, up to 3 spots glow (teal outline, faint ghost turret, ★ and a bouncing arrow on the best one, an edge arrow when it is off screen) and a card says where and why: "on the monsters' path next to the Core", "close to the Core, where the flyers come in" (anti-air on flyer nights), "where the paths meet, so the slowed monsters pass your other turrets" (Frost Pylon), "behind your other turrets (it hits from far away)" (Rift Mortar), "on the ground the monsters walk over" / "in a tunnel near the Core, against Burrower" (traps). The weapon-switch key (Q, pad X, the touch swap button) jumps the cursor to the next spot; left click / RT / a tap places. A click or tap one tile next to a spot places on it. The heuristic (`PSG`, UI only) reads the flow field: open tiles with a floor weighted by their path distance to the Core, the sky near the Core for flyers, summed-area tables so a spot costs O(1); bonuses for the side of the Core with fewer turrets and (Frost) for other turrets' reach, a penalty next to turrets of the same kind; only spots the sky reaches through open tiles; under 1 ms per placement (cached until turrets or tiles change). Test: `tests/guide.py`.
- **Four more languages:** Português (Brasil), Русский, Deutsch and 日本語, so the game now has 8 (`LANGS`, tables `L.pt`, `L.ru`, `L.de`, `L.ja`). Japanese uses Japanese fonts (`:lang(ja)`: Yu Gothic, Hiragino, Meiryo, Noto Sans JP) and the same larger small print as Chinese. Long German and Russian titles now wrap instead of being cut (Game Over, perk pick, demo end, win screen), and the shop's range label is shortened in German and Russian.
- **8 more achievements** (44 in all with Spore Explorer below making 45, see `docs/ACHIEVEMENTS.md`): Better Together (survive a night in 2-player co-op), Seasoned and Living Legend (Hero level 10 and 30), Legendary (own a Legendary item), Pet Collector (own all 4 pets), Busy Day (all 3 daily missions in one day), Wyrm Hunter (defeat the Rift Wyrm) and No More Healing (defeat 25 Menders in total). Hero level, gear and pets are kept across modes, so `heroAch()` also checks them at the start of a game and on the Hero screen for players who already qualify. None unlock in Peaceful. Test: `tests/achv17.py`.

New numbers introduced in v1.6, for review: the pack prices and gem amounts (`server/catalog.json`), the suit price (500 gems) and the +5% suit bonuses (`SKINS` entries with `gem` and `fx`). No existing number was changed.

## What's new in v1.5

Version 1.5 adds things to do for many more hours: a deeper world with an end goal, events that change the day, more ways to build, farming and cooking, curses and a weekly challenge. No existing gameplay number was changed; the new numbers are listed at the end of this section for review.

- **World size.** The mode picker has a World size row: Small (180×160 tiles), Medium (240×160, the default) or Large (320×160). Ore, chests and caves scale with the width. The size is remembered, saved with the game and part of the world code (`K3J9A-S`, `-M`, `-L`; a code without a suffix follows the size picker); the Daily and Weekly Challenges always use Medium so every player gets the same world. Saves from before v1.5 (240×130) still load: the rows already dug are kept and the world grows 30 rows deeper with the new layer.
- **Rift Depths and the Rift Heart.** Below depth 92 (in 160-row worlds) lies a violet layer of Rift Rock with **Rift Ore**, a new resource shown in the HUD once found. Rift Rock needs the **Rift Drill** (Shop upgrade, 3 levels, each also digs 20% faster). At the bottom, in a sealed room, sits the **Rift Heart**: a boss that wakes when you come near, fires bolts, calls cave monsters and gets angrier below half health. It can only be hurt by day (a shield covers it at night) and slowly heals when nobody is near. Destroying it is the end goal of a world: it pays Rift Ore and Rift Shards once (saved at once), and the world stays free of it after a reload. New weapon **Rift Lance** (fast, piercing) is paid with Rift Ore. 4 new quests (Buy the Rift Drill, Reach the Rift Depths, Mine 10 Rift Ore, Destroy the Rift Heart), journal and map entries, and 2 achievements (Into the Rift, Heartbreaker).
- **Day events.** From day 2 a morning may bring an event, picked from the world seed and the day (a reload keeps it): a **meteor shower** (5 meteors land away from the base and leave Crystal and Iron in a small crater), the **Wandering Trader** (visits the village for the day with 3 one-time trades; Rift Ore trades once the Rift has been found) or a **glowing Crystal vein** (a vein of Crystal hidden underground, marked on the map with its depth and side).
- **Rift Storms.** One night in every 6 from night 3 is a Rift Storm (never a boss night or the final Challenge night): a purple sky with lightning, monsters 20% faster, and bonus ore at dawn. The day panel warns the day before. Not in Peaceful.
- **Building styles.** With the Block tool held, the weapon-switch key (`Q`, `X` on a controller, the swap button on a phone, shown while the Block tool is held) or a click on the Block slot cycles **Brick, Wood, Glass, Platform and Door**. Every style costs 1 Block and has the Brick's health. Platforms: you land on them, jump up through them and drop down with the new **Down** key (`S`, left stick down, the ▼ button on a phone that shows while you stand on a platform; a v1.4 key layout that already uses `S` gets `↓` instead); monsters, bullets and the flow field pass through them. Doors: you walk through, monsters must break them. Glass and platforms show the cave wall behind them.
- **Fixes after the v1.5 review:** a save loads at its own world size even when the last mode picked was the Daily or Weekly; the Rift Heart can only be hurt within 24 tiles, where it fights back; a door you stand in is open both ways (your mining, bombs, aim and shots, and monsters' shots at you); shots pass platforms at the muzzle too; the trader's 3 offers stay the same for the whole visit and the trader stands on the ground or on a floor or hatch you built at ground level, never on your walls or roofs; meteors near the world edge fall into view; old saves that grow keep their lava and explored rows as they were; crops planted in the tutorial grow at the first dawn; an unplugged controller cannot leave Down held; the Core marker keeps clear of the day/night panel; the block cursor is no longer white over platforms.
- **Farming.** Cozy and Peaceful games can build up to 4 **Farm Plots** (Shop > Village, 12 Copper + 2 Iron each; all plots together count as 1 comfort). They sit left of the Core, next to the Campfire. Walk up to a plot and press the talk key (`F`, L3 on a controller, the `F` button on a phone) to plant or harvest. Three crops: **Sunroot** (ripe after 2 mornings, harvest 2; Pip gives 2 seeds free once a day, and the first plot comes with 2 seeds while Pip has not moved in), **Glowcap** (3 mornings, harvest 2; Mira sells 2 seeds for 4 Copper) and **Rift Berry** (4 mornings, harvest 1; Mira sells 1 seed for 1 Crystal). Crops grow one step each morning and one more when the morning brings rain. Challenge and the Daily have no farming (the Village keeps its 8 decorations there).
- **Cooking.** With a Campfire built, press the talk key at the fire to cook one meal; it lasts until the next morning, and cooking another asks first. **Miner's Stew** (2 Sunroot): dig 20% faster. **Glow Soup** (2 Glowcap): your light reaches 40% farther. **Ember Pie** (1 Sunroot + 1 Glowcap + 3 Copper): +25 max health (also heals 25). **Rift Jam** (2 Rift Berries): turrets deal 15% more damage. The meal shows as a chip under the perks in the HUD. A meal eaten before a night is kept when that night is replayed.
- **Journal > Pantry** lists the crops, seeds and meals cooked. **3 new quests** after quest 35 (42 quests in all, with the 4 Rift quests): harvest 5 crops (+15 Copper), cook 3 meals (+8 Iron), harvest a Rift Berry (+4 Crystal). Challenge skips them.
- Code: `CROPS`, `RECIPES`, `DECO_DEF.plot`, the `cz` flag on decorations and villager services (Cozy only), `farmFix()` (save defaults), `farmDawn()` / `farmGrow()` (called from `villageDawn()`), `nearFarm()` / `talkPick()` (talk key picks the nearest plot, fire or villager), `openFarm()` / `renderFarm()` (the plot and Cook window), `cook()`, `mealFx()`, `farmHud()`, `farmJournal()`, `drawFarm()`, art in `buildFarmArt()`. Save fields `farm`, `seeds`, `crops`, `meal`, `fmLog`; old saves load with empty defaults. Test: `tests/farm.py`.

New numbers introduced here, for review: plot price and limit, crop growth times and harvest sizes, seed prices and Pip's daily seeds, the rain growth bonus, the four recipes and their effects, and the rewards of quests 36 to 38. No existing number was changed.

- **Curses (Challenge).** Six optional curses can be switched on under the Challenge card in the mode picker. Each makes the game harder and adds a Rift Shard bonus for that game; the bonuses add up, at most +100%:
  - Glass Core: the Core starts with 40% less max HP (+20%).
  - Swarm: 25% more monsters of each kind every night, rounded up; bosses unchanged (+25%).
  - Darkness: your light reaches 35% less far (+15%).
  - Thick Hide: monsters have 25% more HP (+25%).
  - No Repairs: the Shop does not sell Repair Core (+15%).
  - Frenzy: monsters move 15% faster (+20%).

  The choice is remembered for the next Challenge game (`META.sel.curses`) and saved with the game (`S.curses`). The HUD shows a small "CURSES ×n" badge on the day/night panel, the pause screen lists the curses and the bonus, and the Game Over and Win screens show the bonus next to the shards. The bonus is part of `calcShards()`, so it is paid (and saved) wherever Challenge pays. Curses are never used in Cozy, Peaceful or the Daily Challenge; the demo allows them. Code: `/* ----- curses and weekly ----- */` (`CURSES`, `curseV()`, `curseBonus()`, `applyCurses()`, `curseWave()`).
- **Weekly Challenge.** A fifth mode card: Challenge rules on normal difficulty in a world seeded from the UTC ISO week (`weekKey()`, e.g. "2026-W49"), plus 2 curses picked from the week's seed (`weekCurses()`), the same for every player that week. The card shows the two curses, their bonus and the best score of the week (`META.weekly`, also in Records). It has its own save (`deephold_save_wk`); "Start over" asks first; a game from an earlier week is paid once and closed, like the Daily. Like the Daily, it is not in the demo and a typed world code is ignored.
- **Mode picker layout.** Five cards in three columns: Cozy and Peaceful, Challenge with its curses, Daily and Weekly. The demo keeps two columns. Long badges wrap instead of running under the icon.
- **2 more achievements** (36 in all with the 2 Rift achievements, see `docs/ACHIEVEMENTS.md`): Curse Breaker (win a Challenge game with 3 or more curses) and Weekly Warrior (survive 10 nights in a Weekly Challenge).

New numbers introduced in v1.5, for review: the six curse effects and shard bonuses above, the +100% cap (`CURSES`, `CURSE_CAP`), and which 2 curses a week gets (`weekCurses()`). No existing number was changed.

New numbers from the world, Rift, event and building parts, for review (no existing number was changed):

| What | Numbers | Where |
|---|---|---|
| World sizes | Small 180×160, Medium 240×160, Large 320×160 | `WSIZES` |
| Rift Depths | from depth 92; Rift Rock health 95, Rift Ore 130 | `RIFT_D`, `THP` |
| Rift Drill | 3 levels: 24 Iron + 12 Crystal, then 14 Crystal + 10 Rift Ore, then 20 Crystal + 15 Rift Ore; +20% digging each | `UPS` (`rdrill`) |
| Rift Lance | 12 Crystal + 14 Rift Ore; 3 shots/s, 30 damage, pierces 3 | `WDEF.lance` |
| Rift Heart | 4200 health, wakes within 12 tiles, bolts every 2.4 s (1.6 s angry) for 10 damage, up to 5 helpers every 9 s (6.5 s angry), heals 3% of its health per second when nobody is within 24 tiles; pays 60 Copper, 40 Iron, 24 Crystal, 20 Rift Ore and 40 Rift Shards (×0.5 on easy, +30% per difficulty level above normal) | `HEART` |
| Rift quests | Rift Drill +8 Iron, Rift Depths +6 Crystal, 10 Rift Ore +8 Crystal, Rift Heart +20 Crystal | quests 39-42 (`QUESTS[38]`-`[41]`) |
| Events | meteor shower, trader and vein 15% each of mornings from day 2; 5 meteors, 7-13 s apart; trades 20 Copper→6 Iron, 10 Iron→4 Crystal, 30 Copper→4 Crystal, 5 Crystal→40 Copper, 12 Copper→30 Blocks, 10 Crystal→3 Rift Ore, 2 Rift Ore→8 Crystal | `EVT`, `TRADES` |
| Rift Storm | 1 night in 6 from night 3; monsters ×1.2 speed; dawn bonus 10+2×night Copper and 3+night/3 Crystal | `EVT`, `STORM_BONUS` |
| Building styles | 1 Block each, health of a Brick | `BSTYLES`, `THP` |
| Fungal Caves (v1.7) | depth 20-46, a third of the columns; Mushroom Rock = Stone health, Spore Ore = Iron health (1 Iron + 1 Copper), Bounce Shroom = Wood health, launch vy -693; Sporeling 34 HP, 5 damage, speed 40, max 3; spore cloud 2.5 tiles, 40% slower for 2 s; up to 12 wild Glowcaps | `FUNG`, `THP`, `EDEF.sporeling` |
| Ore regrowth (v1.7) | below 25% of the start ore; 6 veins per dawn on Medium (× W/240), 3-5 tiles each; Copper above depth 30, Iron/Copper 80/20 to 60, Iron/Crystal 70/30 below; 15+ tiles from the Core, 2-tile screen margin | `REGROW` |


## What's new in v1.4.2

- **Death animation.** A killed monster flashes white, is knocked away from the hit, tips over, lands and fades into a puff; flying monsters spin as they fall, bosses shake and flash in place. It is only a picture (`addCorpse()`, `updateCorpses()`, `drawCorpses()`), not a monster, so waves and the night's end are unchanged. Bombers still explode.
- **Hit-stop.** The game pauses for a few hundredths of a second on a crit (0.035 s), when you are hurt (0.05 s), on an elite kill (0.07 s) and on a boss kill (0.22 s); small stops happen at most once per 0.25 s (`hitStop()`). It runs in `frame()`, not `update()`, so the tests and soaks are not affected.
- **Monster sounds.** Each kind of monster has its own hit and death sound (`EVOICE`, `VOICE`): a wet squish for Crawlers and Burrowers, a gurgle for Spitters, a heavy thud for Brutes, a shriek for Shades, Frostwings and Cinder Shades. Bosses roar when they arrive (the Burrow Queen with a deep rumble) and when they die. Sounds are panned to where the monster is and get quieter when it is far off screen. Levels were measured offline against the old effects (`VVOL`).
- **Credits screen** (main menu > Credits): created by, languages, how the art, music and sound are made, the open-source parts of the PC version (Electron, steamworks.js, MIT License) and thanks. The name under "Created by" is `CREDIT_BY`.

## What's new in v1.4.1

- **Blood.** A hit sprays a few drops away from the shot (more on a crit), a kill splashes, and drops that land leave small stains on the ground; a monster that dies on the ground leaves a pool. Stains fade after about 15-20 s and disappear when the tile under them is dug. Shades and the Colossus bleed violet, ice monsters blue, fire monsters orange. Visual only (`bleed()`, `addStain()`, `drawStains()`); Settings > Blood turns it off, and Low graphics halves it.

## What's new in v1.4

- **New name: Burrowlight** (called DEEPHOLD until v1.3; "Deephold" was taken on Steam). The publisher name in the app is the game name. The desktop app copies saves from the old `DEEPHOLD` folder once; the internal save keys keep their old names.
- **Prompts follow your controller.** Key names in the tutorial, tips, markers, buttons and tooltips change to the device you last used: keyboard keys (and your own rebinds), controller buttons (Y Shop, B return to Core, X switch weapon, A jump/jetpack, RT/LT fire, LB/RB tools, D-pad up start night, D-pad down upgrade, hold D-pad down sell, View map, L3 talk, R3 journal) or the on-screen buttons on a phone. Strings write keys as `{K_action}`, filled by `KL()`.
- **Gamepad menus.** Every screen opens with a button focused; after buying something the same card stays focused (before, the next A could buy a different item or spend Rift Shards on something else); long screens (Rift Lab, journal, settings) scroll with the D-pad or the right stick; View, R3 and L3 close the map, journal and villager window they opened; hold D-pad down for 0.7 s to sell a turret.
- **Game Over and Win screens** have a Main menu button; Esc / B go there too.
- **Layout:** Shop prices with three resources wrap instead of pushing the button out of the card, and the "Need ..." line is no longer cut; the big map fits without a scrollbar; on phones the pause screen is no longer cut off at the top, the keyboard list is hidden, HUD text is larger (UI zoom at least 0.72), the "Game saved" tag no longer covers the night title, and the pause button and night banner move out of the way on small screens. Changing the language on the pause screen updates the world code line.
- **Save audit (8 fixes):** an old save without mode fields keeps its own mode; a Daily played past midnight is not paid twice; the tutorial with Peaceful selected keeps the Peaceful game; Win "New game" asks first; closing the game on the win screen keeps the night-10 perk; lifetime records from a night count only when the night ends (a replayed night is not counted twice); the Daily best is kept on "New game" and when leaving during a night.
- **Combat audit:** monsters on a roof above the Core dig down (a bunker roof could stop the night from ending); upgraded mines only go off when the monster is inside the blast; fast bullets and rockets no longer pass through 1-tile walls; the mortar always fires at the nearest monster it can hit; a turret destroyed by monsters no longer raises the next one's price; a falling turret rests on the turret below.
- **Faster lighting:** drawn at half resolution and smoothed; a 1080p frame without a fast GPU went from about 63 ms to 21 ms.
- **Burrowers use your tunnels.** A Burrower that breaks into a tunnel you dug now races along it toward the Core (it used to dig a parallel corridor right under it). The flow-field step now counts the cost of entering the next tile. Speed, HP and damage are unchanged.
- **Richer music.** All five moods (menu, day, night, Cozy day, Cozy night) are 32-bar songs with sections instead of 4-bar loops: chord progressions, basslines that follow them, melodies with variations, detuned stereo pads, plucks, bell / marimba / electric-piano leads, synthesized drums on the night tracks, and a shared bus with reverb, stereo echo and a gentle compressor. Same loudness as before, lower peaks, and still light (about 10-70 new audio nodes per second). Tracks fade out when the mood changes.
- **Store art and trailer.** `python tools/capsules.py` renders every Steam capsule, the library hero and a transparent library logo from the real game (`art/`); `python tools/trailer.py` renders the 60-second trailer (`art/trailer/burrowlight_trailer_1080p.mp4`, real footage and the game's own audio; see `art/trailer/README.md`). Re-run both after art or music changes.
- **Key-art draft.** `python tools/keyart.py` draws a composed poster from the game's sprites (Core chamber, hero in a tunnel, Burrowers bursting through rock, village at night) and rebuilds every capsule from it into `art/keyart/` (separate from `art/*.png`). The capsules carry only the logo (Steam allows no other text; the tagline is only on `keyart_logo`), and every crop keeps the Core with its pedestal inside the 5% safe area. `docs/ARTIST_BRIEF.md` is the brief for commissioning final key art.

## What's new in v1.3

- **Peaceful mode.** A fourth mode card: no monsters and no nights. Pressing "Start night" begins the next day at once, villagers still move in and quests still run (quests about fighting are skipped). It has its own save (`deephold_save_pc`), gives no Rift Shards and no achievements, and is not in the demo.
- **World code.** Every world has a short code (shown on the pause screen with a Copy button). Type a code, or any word, in the mode picker to play that world again or share it. Daily worlds keep their date seed.
- **Big map** (`M` or the map chip): the explored world with the Core, turrets, chests, treasures and villager houses.
- **Photo mode** (`C`): hides the interface; move the camera with the movement keys, the mouse, a finger or the gamepad stick.
- **Records** (main menu): lifetime numbers such as games, wins, nights, monsters, bosses, blocks mined, deepest point, chests, treasures and time played (`META.st`).
- **Low graphics** option (Settings): fewer particles and lights, flat glows and a lower pixel ratio for weak laptops. The game suggests it once when the frame rate stays low.
- **Costumes.** 5 colour variants of the player bought with Rift Shards in the Rift Lab (`SKINS`); they go over any character.
- **Bombs.** A fifth tool (key `5`): click the rock you want to blow up. The bomb flies along the aim line (up to about 6 tiles) and sticks to the first rock it meets; aimed into open air it lands and falls. The cursor shows where it lands and a circle shows the blast. After a short fuse it breaks the rock around it (ore drops as usual) and hurts monsters. The first time the tool is picked a short hint explains it. It never breaks your own Blocks and never hurts you, the Core or turrets. A game starts with 3; the Shop sells 3 more for 9 Copper + 3 Iron.
- **Treasures.** 8 collectibles hidden at different depths in every world (`FINDS`), each with a short story line in the journal and a reward of 2 Crystal. Old saves get the same treasures their world would have.
- **Turret mastery.** A Lv 3 turret (not traps) can take one of two masteries (`MAST`), e.g. Bolt: Rapid Fire or Piercing Bolts. Press the upgrade key on a Lv 3 turret to choose.
- **Endless bosses.** Frost Warden (nights 13, 23, 33 ...) freezes turrets and the jetpack around it every 7 s; Magma Tyrant (nights 18, 28, 38 ...) throws fireballs at turrets, the player or the Core.
- **Cave monsters of the deep biomes.** Frostwings in the Frost Caves empty the jetpack when they hit; Cinder Shades in the Magma Depths keep their distance and shoot.
- **11 more achievements** (32 in all, see `docs/ACHIEVEMENTS.md`).
- **Facing.** The player faces the way they walk. Shooting, digging or placing faces the aim, auto-shoot faces its target for a moment, and standing still keeps the last side until the mouse (or the right stick) moves.
- **Turrets look different.** Each defense has its own shape and colour: Bolt Turret is a steel dome with twin barrels, Frost Pylon an ice-blue crystal on a snowy base, Tesla Coil a brass coil with a bright orb. Each base has a light in its turret's colour, and the Shop tints each turret's icon tile. Art only; no numbers changed.
- **Tidier Shop.** The Shop has tabs (Defenses, Weapons, Upgrades, Village; `Q` / `E`, LB / RB or a click) instead of one long page; each tab shows how many things in it can be bought now. Every card ends with its price and button, so the buttons line up, and "Need ... more" sits right above them. Up to 4 cards per row on wide screens.
- **Recommended perk.** In the morning one of the three cards is marked RECOMMENDED, with a short reason taken from the night that just ended: how much the Core lost, how much you got hurt, how many turrets you have, how much ore is left and whether a boss comes next (`perkRec()`, `PREC`). It is only a hint; every card can still be picked.
- **Fixes from a code audit:** a won game (and a Cozy night) could pay its Rift Shards again after closing the game on the win or perk screen; villagers and messages of the previous game showed up in a new one; rain kept playing in the menu; menu screens sometimes played the battle music; a save made with a turret still in hand lost its price; a villager moving in could bury a turret; a torch could go on a turret; with every perk maxed the dawn locked the game; Engineer prices were sometimes 1 too high; Engineer's free Bolt could be sold for free Copper and never came when the tutorial was played; an unfinished Daily lost its shards at midnight; achievements unlocked while Steam was not running were never sent; a damaged or wrong-mode save could break Continue; a shot fired while standing against a wall could come out on the other side; the anti-stuck warp moved monsters that were hitting the Core; the desktop app can no longer run twice at once (two copies would overwrite each other's saves).

New numbers introduced in v1.3, for review: costume prices (15-30 shards), bomb price, blast size and fuse, treasure reward, mastery costs and effects (`MAST`), Frost Warden / Magma Tyrant stats and nights (`EDEF.warden`, `EDEF.tyrant`, `waveFor()`), Frostwing / Cinder Shade stats and drops. No existing number was changed.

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
- Not done on purpose: co-op (needs its own project and a decision between shared-screen and online) and free placement of decorations. Farming and cooking came in v1.5.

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
- Tap a turret to select it: `E` upgrade and `X` sell appear. `F` appears next to a villager, a Farm Plot or the Campfire (cooking). The pause button is beside the health panel; it also cancels a turret placement.
- The buttons press the same keys as the keyboard, so they carry the same letters that the tutorial, tips and tooltips mention. A phone held upright is asked to rotate.
- Tested with Chromium's phone emulation (`tests/touch.py`), not yet on real phones.

## Languages

The game ships in **English (main language)**, **Bahasa Indonesia**, **Español**, **简体中文**, **Português (Brasil)**, **Русский**, **Deutsch** and **日本語** (8 languages).

- English is the default on a fresh install, whatever the browser or system language is, and it is the fallback for any missing text. The player switches language with the buttons at the top right of the main menu, in Settings, or with the Language button on the pause screen. The choice is saved in `deephold_set`.
- **All text lives in one table per language**: `L.en`, `L.id`, `L.es`, `L.zh`, `L.pt`, `L.ru`, `L.de`, `L.ja` in `game/index.html` (about 1080 keys each, plus the `n_` names). That covers the UI and also every item, perk, upgrade, quest, villager, tutorial and tip text. The data tables (`TDEF`, `PERKS`, `QUESTS`, ...) hold numbers and the English names only.
- Keys starting with `n_` are optional translated names (`n_t_bolt`, `n_p_rapid`, `n_e_crawler`, `n_a_win`, ...). When a language has no such key, the English name from the data table is shown. Indonesian keeps the English item names; all the other languages translate them.
- **To add a language:** add a row to `LANGS` (`[code, own name, short label, html lang]`) and a table with the same keys to `L`. `tests/i18n.py` checks every table against `L.en` (same keys, same `{placeholders}`, nothing empty), walks the main screens in each language and fails on left-over English or raw keys.
- Fonts: Chinese uses the base font stack (Microsoft YaHei, PingFang SC, Noto Sans SC); Japanese has its own stack under `:lang(ja)` (Yu Gothic UI, Yu Gothic, Hiragino Sans, Hiragino Kaku Gothic ProN, Meiryo, Noto Sans JP) so it never shows Chinese glyph shapes. Both get the larger small print (`:is(:lang(zh),:lang(ja))` rules). Cyrillic uses the base stack.
- The language switch at the top right of the main menu holds all 8 buttons (`#langSw`, `data-lang`); Settings and the pause screen cycle through them with one button.
- `python tools/steam_screenshots.py <lang>` renders the store screenshots in any of the 8 languages (`SHOTS_OUT=folder` writes them elsewhere).
- The Spanish, Chinese, Portuguese, Russian, German and Japanese texts were written without a native-speaker review. Have them proofread before a Steam release in those languages.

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
| `CONSTANTS` | Tile types, `TDEF` (defenses), `WDEF` (weapons), `EDEF` (enemies), `MAST` (turret masteries), `FINDS` (treasures), `PERKS` |
| `SETTINGS & AUDIO` | i18n (`L.en` / `L.id`), `SET`, `KB` keybinds, sfx, music sequencer (`TRK`, `mstep`, `musicTick`) |
| `WORLD` | `gen()`, `genBiomes()`, `genChests()`, `genFinds()`, world codes (`seedCode()`, `parseSeed()`) |
| `ART` | All sprites are generated procedurally at boot (`buildTiles`, `buildActors`, `buildExtraArt`, `buildCharsets`). There are no image files. |
| `STATE` / `SAVE / LOAD` | `newRun()`, `applyRunSetup()` (character, difficulty, permanent upgrades), `save()` / `load()` |
| `UI` | Menus, tutorial (`TUT`, `tutTarget`), settings, gamepad (`pollPad`, `padNav`), meta and Rift Lab (`renderLab`, `achv`), shop |
| `ENEMIES` | `groundAI`, `flyAI`, `burrowAI` + `buildFF` |
| `TURRETS & PROJECTILES` | `updateTurrets` (all 7 defenses), bullets, shells, rockets |
| `RENDER` | Chunk-cached tiles, lighting, glow, overlay |
| World size, Rift, events, building (v1.5) | `WSIZES`/`setWorld()`/`growWorld()`; `genRift()`, `HEART`, `heartUpdate()`, `drawHeart()`; `/* ----- Events (v1.5) ----- */` (`dayEvent()`, `TRADES`, `stormNight()`); `BSTYLES`, `cycleBlock()`, `moveBody(b,dt,k)` |
| `/* ----- farming and cooking ----- */` | `CROPS`, `RECIPES`, plots, meals (`cook()`, `mealFx()`) |
| `/* ----- curses and weekly ----- */` | `CURSES`, `curseV()`, `weekKey()`, `weekCurses()` |
| Gems shop (v1.6) | paid `SKINS` (`gem`, `fx`), `SHOP` state (`shopInit()`, `applyWallet()`, `shopUpd()`), `wornSkin()`, `skinFx()`/`skinV()`, `skinFix()` + `S.skb` (max-health bonus, saved without it), `renderGems()`, Top up (`openTopup()`, `renderTopup()`, `tuBuy()`, `gemLeft()`), `shopCall()` |
| Launch polish | text size `TXSZ`/`TXS`/`txtMul()` (in `resize()`), hints `HINT`/`HINTS`/`hintTick()`/`hintsOn()` (after `showTip()`), links `openStore()`/`linkUI()`, co-op join toasts in `pollPad()` (`PIN.had`, `PIN.waitT`) |
| `/* ----- night briefing (readiness advisor) ----- */` | `ADV` (UI-only tuning), `briefOn()`, `advWave()`, `advTV()`, `advEval()` (level, score, need vs DPS), `advGet()` (cached `ADVC`), `advPick()`/`advCostN()`, `advRecs(a,plan)` (with list lines: `adv_r_list` instead of its own build/weapon/repair/bomb lines, no left-over-ore tip, no upgrade tip when the list has one), shopping list `advPlan()` (greedy plan on `slObj()`, `advThreat()`, `slWhy()`, `slMiss()`), `slPlan()` (cached `SLC`), `slHTML()`/`slText()`/`slName()`, `slGo()` (line → `gdStart()`), guide `GD` (UI only, never saved), `gdStart()`/`gdNext()`/`gdUnit()`/`gdBuy()`/`gdPlaced()`/`gdUpg()`/`gdSkip()`/`gdEnd()`, Shop banner `gdBarUI()` (`#gdBar`, `#gdStop`), `#brGuide`, `closeShop(keep)`; placement spots `PSG` (UI-only tuning), `psOn()`, `psGet()` (cached `PSC`, `TVER` from `markDirty()`), `psCalc()`, `psSnap()` (swap key while placing, `PSN`), `plCell()`, `psNear()`, `drawSpots()`, `drawGuide()`, `gdArrows()`, card `gdHud()` (`#psTip`), texts `gd_*`, `ps_*`, `slRecs()` (Shop ★ tags, `.srec`), `slMax()`, `advAfford()`, `advTip()`, chip `advHud()` (`#advChip`), gate `nightKey()` (night key, `#nightBtn`, player 2's pad), `briefDNav()` (D-pad night button navigates when list lines are shown), modal `openBrief()`/`renderBrief()`/`briefGo()`/`briefClose()`/`briefShop()`, mode `brief`, setting `SET.brief` (`BRIEF_SET`, `#tBrief`), texts `adv_*`, `g_brief`, `g_br_*` |
| `/* ----- ore regrowth (v1.7) ----- */` | `REGROW`, `isOreT()`, `oreCount()`, `regrowOn()`, `regrowN()`, `regrowViews()`/`regrowSeen()`, `regrowOk()`, `regrowOre()`, `regrowDawn()`; start count `S.ore0` |

`window.__DH` exposes state and actions for automated tests. It exists when the page is opened directly in a browser or with `?debug`, and is hidden in the packaged Electron build unless it is launched with `--dh-debug`.

## Tests

Run `python tests/run_all.py` (smoke, tutorial, cozy, gamepad, flowfield, i18n, save, touch, demo, content, extras, combat, padui, world, farm, curses, build, shop, bestiary, monsters, hero, coop, music, access, achv17, fungal, regrow, polish, advisor, plus the Node shop tests). Add `--soak` for 13 nights in both modes. `tests/extras.py` covers the v1.3 features and the save audit, `tests/combat.py` the combat audit, blood, the death animation, hit-stop and the monster sounds, `tests/padui.py` the gamepad menus and controller prompts, `tests/world.py` the world sizes, the Rift Depths, the Rift Heart, the day events and Rift Storms, `tests/farm.py` farming and cooking (plots, seeds, growth, rain, harvest, the four meals and their effects, the HUD chip, pantry, quests, save and reload, gamepad, touch, Peaceful and Challenge) `tests/curses.py` the curses and the Weekly Challenge (effects, shard bonus and cap, saves, ISO weeks, save slot, best score, gamepad and phone layout) and `tests/build.py` the building styles (switching, placing, platforms, doors, saves) and `tests/shop.py` the Gem Suits and Top up screen with a fake Steam bridge, `tests/bestiary.py` the Monster Book (unlocking, numbers, kill counts, languages, layout) `tests/monsters.py` the v1.7 monsters (numbers, waves, splitting, block breaking, healing, the Rift Wyrm) and `tests/hero.py` the Hero screen (gear, level and skills, pets, daily missions, no double payment, Daily/Peaceful rules, languages) and `tests/coop.py` the 2-player co-op (switch, one and two gamepads, nearest-player targeting, damage, respawn, camera, save, Daily/Weekly) and `tests/music.py` the new music tracks (complete patterns, when they play) and `tests/access.py` the accessibility settings (colour-blind filter, shake strength, reduce flashes, high contrast, vibration with a mock pad, gamepad remap in play and in the labels, old settings files, phone layout) and `tests/achv17.py` the 8 v1.7 achievements (every unlock path, existing players, Peaceful, the Rift Lab count and the Steam bridge) and `tests/fungal.py` the Fungal Caves (layer depth and width in every world size, same code same world, tile health and flow-field costs, Spore Ore drops, Bounce Shroom height for both players and not for monsters, Sporeling spawn rules, limit, nights and spore cloud, wild Glowcaps in Cozy/Peaceful only and saved, old saves, music, Monster Book, achievement, texts) and `tests/polish.py` the launch polish (text size and its caps on phone, Steam Deck and 1080p, broken settings, every first-game hint and when it stays off, the demo Wishlist button in the browser and through the Steam bridge, a controller joining co-op mid-game, the join wait in real time, the Core hint in co-op, and an overflow sweep of the menu, mode picker, HUD, Shop, Lab, Hero, Monster Book, Records, Settings and Credits in Russian, German, Japanese and Portuguese at phone size 844x390 and Russian at 1280x720) and `tests/regrow.py` the ore regrowth (no regrowth at 25% or more, vein count per world size, natural rock only, ore by depth, distance from the Core, not on either player's screen, never built blocks, same seed and day same veins, flow field, message in 4 languages, Peaceful and Challenge, none in Daily/Weekly, save and old saves). The shop's Node tests need no npm packages: `tests/shop_server.js` (server against a mock Steam API), `tests/shop_client.js` (app side, pinned TLS) and `tests/shop_e2e.js` (both together).

After `npm install`, `run_all.py` also runs `tests/electron_app.js` (or run `npm run test:electron`). It starts the real Electron app three times with a throwaway save folder and checks: the game loads, saves survive a restart and a "fresh machine" restore from `saves/deephold.json`, and the Settings fullscreen toggle. To check a packaged build, run `node tests/electron_app.js --exe dist/linux-unpacked/deephold` (`__DH` must be hidden) or add `--dh-debug`.

## Tested

- 13-night accelerated soak with every defense type and burrowers: all nights complete, no errors.
- Tutorial flow in EN and ID.
- Rift Lab: unlocks, difficulty and shards.
- Settings and rebinding.
- Mocked gamepad: movement, aim, fire, tool switching, shop, pause, menu navigation, focus after purchases, scrolling, hold-to-sell.
- Phone sizes 640×360, 667×375 and 844×390 (touch HUD, pause, shop, map) in EN, ES, ID and ZH.
- Resolutions: 960×740, 1280×760, 1920×1080, 2560×1440.

## Suggested next steps

1. ~~Rename.~~ Done in v1.4: the game is called Burrowlight.
2. Commission final key art for the capsules. The capsule images in `art/` are placeholders rendered from the game by `python tools/capsules.py`, and `python tools/trailer.py` renders the 60-second trailer into `art/trailer/` (see `art/trailer/README.md`). The store screenshots in `art/screenshots/` are made by `python tools/steam_screenshots.py` (add `id`, `es` or `zh` for other languages).
3. Run playtests for balance. All numbers live in `TDEF`, `EDEF`, `waveFor()`, `PERKS` and `PERM`.
4. Test on Steam Deck. The Gamepad API works in Electron. Test with Steam Input enabled and disabled.
5. Optional: port to Godot if you want native performance or console builds. The data tables translate 1:1.
