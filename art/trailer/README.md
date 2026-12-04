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
| 11.4–19.8 | `build` | Turrets go up around the Core one after another, with the game's placement ghost: Frost Pylon, Bolt Turret, Rift Mortar, Flame Turret, a Tesla Coil and walls. |
| 19.4–28.4 | `nightfall` | Day turns to dusk, then night. Crawlers, Brutes, Spitters, a Bomber and flyers charge from both sides while the turrets fire. Card: "HOLD BY NIGHT". |
| 28.0–38.0 | `hook` | Burrowers dig up from underground into the player's tunnel and race along it, through Spike Traps into a Flame Turret. Card: "Your tunnels are their roads." |
| 37.6–40.8 | `frost` | Frost Caves: walking through an ice cave and shooting Frostwings. |
| 40.4–43.6 | `magma` | Magma Depths: lava, a Cinder Shade, and a bomb blowing the rock apart next to a glowing treasure. |
| 43.2–46.4 | `heart` | The end goal (v1.5): at the bottom of the world the miner fires the Rift Lance at the Rift Heart while it shoots bolts and its helpers swoop in. |
| 46.0–49.8 | `queen` | The Burrow Queen breaks out of the ground beside the base wall under turret fire. |
| 49.4–53.2 | `colossus` | The Rift Colossus marches over the wall while the Tesla Coil and turrets hit it. |
| 52.8–59.8 | `outro` | The key-art scene from the capsules (full base, tunnels, Burrowers). Card: logo, tagline, "WISHLIST NOW ON STEAM", "COMING SOON TO PC". |

Compared with the plan in the launch kit, the digging is shorter, so the middle sections start about 2 s earlier. The order and content are the same.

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
   - The boss layer plays during the queen and colossus shots.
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
  - 3× for the nightfall waves and both bosses
  - 8× in the outro scene
- Natural wave spawning is held back.
- **The Burrowers in the hook shot get a pathing nudge.** The game's flow field ties two moves:
  - "dig sideways along the row under the tunnel floor"
  - "step up into the tunnel"

  `burrowAI()` checks sideways moves first, so a Burrower that breaks through the floor digs a parallel corridor under the tunnel instead of using it. The trailer moves its target one tile up once the floor tile is open. Speed, HP and damage are the game's.

  **This is probably worth fixing in the game itself:** a horizontal tunnel is exactly the case the hook is about. One option is to compare `FF[n] + cost(n)` instead of `FF[n]` when choosing the next tile, or to try "up" first on ties.
- The intro, outro, biome and boss shots use photo mode, so the HUD is hidden. The build shot runs in play mode to show the placement ghost.
- On the outro end card, hit-flash white is turned off so the card stays readable.

## Known limits

- The mix was set by measuring loudness. Nobody has listened to it on speakers yet, so check the balance of music and effects before uploading.
- There is no release date yet, so the end card says "Coming soon to PC". Change the `end` card in `CARDS` in `tools/trailer.py` when there is one.
- The capsules, hero and this trailer are placeholders made from the game's sprites. The launch kit recommends commissioned key art for launch.
