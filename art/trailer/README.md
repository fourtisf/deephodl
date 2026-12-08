# Burrowlight trailer

`burrowlight_trailer_1080p.mp4` is the 60-second Steam trailer (1920×1080, 30 fps, H.264 + AAC). It follows the plan in `docs/STEAM_LAUNCH_KIT.md` section 4.

Everything in it comes from the real game (`game/index.html`):
- the footage is the game running, staged through the test hook `window.__DH`
- the sound effects and music are the game's own procedural audio

Only the title cards are added on top, as HTML in the same logo style as the capsules.

## Re-render

```bash
pip install playwright && python -m playwright install chromium   # ffmpeg must be on PATH
python tools/trailer.py                 # everything: shots, music, title cards, final mp4 (about 6-10 minutes)
python tools/trailer.py --keep          # same, but keep the frames in the work folder
python tools/trailer.py --shots hook    # after --keep: re-render only some shots
python tools/trailer.py --mux           # after --keep: only rebuild music, cards, mix and mp4
```

- The work folder is `TRAILER_WORK`, or `<tmp>/burrowlight_trailer` by default.
- Set `CHROME=/path/to/chrome` to use an installed Chrome.
- **When the game's music, sounds or art change, run it again.** No step is hand-edited, so the new version replaces the old file.

## Timeline

Each shot cross-fades into the next over 0.4 s.

| Time | Shot | What happens |
|---|---|---|
| 0.0–4.6 | `intro` | Night. The Core glows alone and the camera tilts down onto it. Card: logo and "DIG BY DAY · HOLD BY NIGHT". |
| 4.2–11.8 | `dig` | Day. The miner digs straight down through copper, iron and crystal (bursts of ore), then flies the jetpack back up and lands beside the hole. Card: "DIG BY DAY". |
| 11.4–18.8 | `build` | Turrets go up around the Core one after another, with the game's placement ghost (the guide's placement-spot markers are off for this shot): Frost Pylon, Bolt Turret, Rift Mortar, Flame Turret, a Tesla Coil and walls. |
| 18.4–21.4 | `crystal` | Through the Rift Portal (v1.8.1): the Crystal Wilds. A low-gravity jetpack hop past a crystal spire in shard rain, under the floating islands and twin moons, firing at Prism Wisps; Shard Mites hop on the ground. Card: "EXPLORE OTHER WORLDS". |
| 21.0–24.0 | `jungle` | The Glowmoss Jungle in warm rain: the Overgrown Temple, a Vine Lurker in the treasure room, a Spore Beetle over the canopy. |
| 23.6–26.6 | `ember` | The Ember Wastes: a volcano erupts, lava bombs set the ground burning, Magma Imps hop in. |
| 26.2–34.6 | `nightfall` | Back home, day turns to dusk, then night. Crawlers, Brutes, Spitters, a Bomber and flyers charge from both sides while the turrets fire. Card: "HOLD BY NIGHT". |
| 34.2–43.2 | `hook` | Burrowers dig up from underground into the player's tunnel and race along it, through Spike Traps into a Flame Turret. Card: "Your tunnels are their roads." |
| 42.8–47.4 | `fortress` | Auto Place (v1.8.2): the game's own `autoPlace()` builds the fortress (stepped keeps, Doors, curtain walls, moat traps) from 14 Storage turrets and the Blocks; the shot opens with monsters already at both outer walls and more arriving. Card: "AUTO-BUILD A FORTRESS". |
| 47.0–50.2 | `heart` | The end goal (v1.5): at the bottom of the world the miner fires the Rift Lance at the Rift Heart while it shoots bolts and its helpers swoop in. |
| 49.8–53.6 | `colossus` | The Rift Colossus marches over the wall while the Tesla Coil and turrets hit it. |
| 53.2–60.2 | `outro` | The key-art scene from the capsules (full base, tunnels, Burrowers). Card: logo, tagline, "WISHLIST NOW ON STEAM", "COMING SOON TO PC". |

The v1.8 cut adds the three other worlds and the fortress night. To keep it at 60 s, the Frost Caves, Magma Depths and Burrow Queen shots were dropped (the Frost Caves and Magma Depths are still in the store screenshots) and the build, nightfall and hook shots are 0.6–1 s shorter. The worlds play under the day music, so the night track still starts at nightfall.

Compared with the plan in the launch kit, the digging is shorter and the other worlds and the fortress night are new; see the note above for what was dropped.

## How it is made

`tools/trailer.py` uses `tools/media_kit.py`, the same helpers as `tools/capsules.py`.

1. **Frames.**
   - Every shot is a fresh game page with a frozen virtual clock and a seeded `Math.random`, so a render is repeatable.
   - Each video frame advances the game by exactly 1/30 s and copies the canvas, so the footage is smooth however slow the machine is.
   - The game draws at its own pixel zoom (2×, 3× or 4× art pixels), so the pixel art stays sharp. It is never scaled up afterwards.
2. **Sound effects.**
   - An `OfflineAudioContext` replaces the game's `AudioContext` and advances in lockstep with the frames, so every hit, shot and explosion lines up with the picture.
   - Each shot has a 2 s pre-roll, which is cut off so set-up sounds are not heard.
3. **Music.**
   - The game's own sequencer is recorded the same way: the day track up to nightfall, then the night track.
   - The boss layer plays during the colossus shot.
4. **Cards.** Transparent PNGs rendered from HTML, faded in and out by ffmpeg.
5. **Mix.**
   - Both stems are measured with EBU R128. The effects are set about 6 LU under the music.
   - The master is levelled to -16 LUFS and then limited at -2.5 dBFS, so AAC peaks stay under -1 dBTP. The limiter takes up to about 4-5 dB off the loudest hits, so the result is about -17 LUFS. It fades out over the last second.
6. **Encode.** libx264 (`-preset slow -crf 19 -tune animation`), yuv420p, AAC 192 kb/s, `+faststart`.

## What is staged

So that every shot shows its moment in a few seconds, the set-up does things a player would take longer to do. It never changes the game file.

- Resources are filled up so turrets can be bought.
- Walls, tunnels, cave rooms, torches and floors are carved or placed directly.
- Monsters are spawned at chosen places, and some get extra HP so they live long enough to be seen:
  - 3× for the nightfall waves, the fortress night and the Colossus
  - 8× in the outro scene
- Natural wave spawning is held back.
- **The Burrowers in the hook shot get a pathing nudge.** The game's flow field ties two moves:
  - "dig sideways along the row under the tunnel floor"
  - "step up into the tunnel"

  `burrowAI()` checks sideways moves first, so a Burrower that breaks through the floor digs a parallel corridor under the tunnel instead of using it. The trailer moves its target one tile up once the floor tile is open. Speed, HP and damage are the game's.

  **This is probably worth fixing in the game itself:** a horizontal tunnel is exactly the case the hook is about. One option is to compare `FF[n] + cost(n)` instead of `FF[n]` when choosing the next tile, or to try "up" first on ties.
- Other worlds: the portal is opened on day 10 and the shot travels with the game's `owTravel()`; hazards (shard rain, warm rain, an eruption) are started with `owHazForce()` and the world monsters are spawned at chosen places. The player cannot be hurt there.
- The fortress is built by the game's own `autoPlace()` from turrets put in Storage and 140 Blocks.
- The intro, outro, world and boss shots use photo mode, so the HUD is hidden. The build shot runs in play mode to show the placement ghost.
- On the outro end card, hit-flash white is turned off so the card stays readable.

## Known limits

- The mix was set by measuring loudness. Nobody has listened to it on speakers yet, so check the balance of music and effects before uploading.
- There is no release date yet, so the end card says "Coming soon to PC". Change the `end` card in `CARDS` in `tools/trailer.py` when there is one.
- The capsules, hero and this trailer are placeholders made from the game's sprites. The launch kit recommends commissioned key art for launch.
