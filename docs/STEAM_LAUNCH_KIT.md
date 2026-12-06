# Burrowlight — Steam launch kit

## 1. Name check

**Decided: Burrowlight** (ALFA, v1.4). The table below is the check that led to it.

| Name | Status (web search, 2 Dec 2026) |
|---|---|
| **Deephold** | **Taken.** A dwarven tower-defense game named *Deephold* is already on Steam (app 4642610). |
| Deepward | Taken. A horror FPS roguelite planned for 2027 (app 4709270). |
| Corehold | Avoid. Too close to *Core Keeper* and *Hold the Core* (an existing roguelite TD). |
| **Delvehold** | No exact match found. Keeps the current brand feel. |
| **Burrowlight** | No exact match found. Ties directly to the hook: Burrowers, tunnels and the glowing Core. |
| **Tunnelheart** | No exact match found. |

A web search is not a trademark check. Before committing to a name:
- Search the Steam store and itch.io.
- Search the USPTO/EUIPO trademark databases.
- Check that the domain and the X handle are free.

Renaming is a one-string change in the game plus regenerating the capsules.

## 2. Store page copy (English)

**Short description (under 300 characters)**

> Dig by day, hold by night. Mine deep for ore, grow a cozy village and defend the glowing Core — but every tunnel you dig is a road for the Burrowers. Relax in Cozy or Peaceful mode, or test yourself in Challenge and the Daily Challenge.

**About this game**

> The Rift has opened beneath your feet. Every day you dig — every night, they come.
>
> **Dig by day.** Carve through dirt, stone, Frost Caves and the Magma Depths for copper, iron and crystal — or blast through with bombs. Find chests, relics and 8 hidden treasures, dodge lava, and race back before nightfall.
>
> **Hold by night.** Build Bolt Turrets, Frost Pylons, Flame Turrets, Tesla Coils and Rift Mortars around the Core, then give your best ones a mastery. Stack walls. Fight alongside your defenses with six weapons.
>
> **Your tunnels are their roads.** Burrowers dig up from below and race through every tunnel you've carved toward the Core. Turn tunnel mouths into kill zones with Spike Traps, Proximity Mines and flame — or seal them off.
>
> **Every game is different.** Procedural worlds you can share with a world code, 24 perks, relics, elite monsters, five bosses (Titan, Burrow Queen, Rift Colossus, and in endless mode the Frost Warden and Magma Tyrant) and an endless mode after night 10. Meteor showers, a wandering trader and Rift Storm nights keep the days surprising. A new Daily Challenge world every day and a Weekly Challenge with curses.
>
> **Dig to the bottom.** Far below the magma lie the Rift Depths, and at the very bottom the Rift Heart waits. Destroy it to free your world for good.
>
> **Grow stronger between games.** Earn Rift Shards to unlock new characters (Miner, Engineer, Gunner, Scout), costumes, new perks, permanent upgrades and five Depth difficulty levels. Optional Gem Suits (an in-game purchase) each add a small +5% bonus, never in the Daily or Weekly Challenge.

**Features (short list)**
- Five ways to play: Cozy (no timer, you never lose your world), Peaceful (no monsters at all), Challenge (classic 10-night roguelite, with optional curses for more Rift Shards), the Daily Challenge and the Weekly Challenge.
- A village that grows: 5 villagers with services, 9 decorations, a pet fox, farming and cooking, 42 quests and a journal with treasures to collect.
- Three world sizes, a deep Rift layer with a final boss, day events and Rift Storm nights.
- Build your way: brick, wood, glass, platforms and doors.
- Simple controls: smart tool and auto-shoot. Easy to pick up, great with a controller.
- Dig-and-defend loop: mining by day, tower defense plus action by night.
- Smart Burrower AI that uses your own tunnels against you.
- 7 defenses with masteries, 6 weapons, bombs, 24 perks, 13 monsters including 5 bosses plus the Rift Heart, 4 underground layers.
- 4 characters, 5 costumes, permanent upgrades, 6 difficulty levels, 45 achievements, lifetime records.
- Optional Gem Suits: six suits bought with gems (an in-game purchase through Steam). Each gives a small +5% bonus while you wear it (damage, digging, health, speed, turret damage or Core health), only one at a time, and never in the Daily or Weekly Challenge. Rift Shards are never sold.
- Full controller support, touch controls, rebindable keys, photo mode, low-graphics option.
- Languages: English, Indonesian, Spanish, Simplified Chinese.

**Suggested tags:** Cozy · Roguelite · Tower Defense · Mining · Base Building · Pixel Graphics · 2D · Action Roguelike · Survival · Procedural Generation · Singleplayer · Controller · Atmospheric

**AI disclosure:** Steam's content survey asks how AI was used. Fill it in honestly. For example: game code was drafted with AI assistance and reviewed by the developer.

## 3. Art assets

Steam currently asks for:
- Header 920×430
- Small 462×174
- Main 1232×706
- Vertical 748×896
- At least 5 screenshots at 1920×1080

Library art is a separate set:
- Library capsule 600×900
- Library hero 3840×1240
- Library logo

Placeholders rendered from the real game are in `art/`, made by `python tools/capsules.py` (re-run it after art or UI changes). Use them for internal review and "coming soon" drafts. For launch, commission hand-drawn key art plus a proper logo, because capsules are the biggest driver of clicks.

**Key-art draft and artist brief.** `python tools/keyart.py` renders a composed poster (the Core in its chamber, the hero in a torch-lit tunnel, Burrowers bursting through the rock, the village under a violet night sky) from the game's own sprites, plus a full capsule set rebuilt from it, into `art/keyart/` (it never overwrites `art/*.png`; ALFA picks which set to upload). `docs/ARTIST_BRIEF.md` is a ready-to-send brief for commissioning a human artist (sizes, safe areas, logo, palette, prices, where to find artists, timeline).

| File | Status |
|---|---|
| `header_capsule_920x430.png` | Placeholder |
| `small_capsule_462x174.png` | Placeholder (logo must stay readable when small) |
| `main_capsule_1232x706.png` | Placeholder |
| `vertical_capsule_748x896.png` | Placeholder |
| `library_capsule_600x900.png` | Placeholder |
| `library_hero_3840x1240.png` | Placeholder (art only, no logo) |
| `library_logo_1280x720.png` | Placeholder (word mark on a transparent background) |
| `screenshots/01–06` | 1920×1080, rendered from the real game by `python tools/steam_screenshots.py` (night defense, tunnel ambush, Frost Caves, Magma Depths with a bomb, Cozy village, world map). Run it with `id`, `es` or `zh` for localized sets. |
| `trailer/burrowlight_trailer_1080p.mp4` | First cut, 60 s, rendered from the real game by `python tools/trailer.py` (see `art/trailer/README.md`). Ends on "Coming soon to PC" until there is a date. |

## 4. Trailer (60 seconds)

| Time | Shot |
|---|---|
| 0–4s | Black, then the Core lights up. Logo. |
| 4–14s | Day: fast digging, ore bursting out, jetpack back up. |
| 14–22s | Building: placing turrets, walls and a Tesla Coil around the Core. |
| 22–30s | Nightfall transition. Crawlers and Brutes charge from both sides and turrets open fire. |
| 30–40s | **The hook:** a Burrower bursts into the player's tunnel and gets shredded by Spike Traps and the Flame Turret. Text: "Your tunnels are their roads." |
| 40–48s | Biomes: Frost Caves, then lava in the Magma Depths, then the Rift Heart at the bottom of the world. |
| 48–55s | Bosses: Burrow Queen and Rift Colossus. |
| 55–60s | Logo, "Wishlist now", platform and date. |

`tools/trailer.py` renders this plan from the real game into `art/trailer/burrowlight_trailer_1080p.mp4`. Its cut runs about 2 s ahead of the table in the middle (digging is shorter); `art/trailer/README.md` has the exact timeline.

## 5. Demo and Steam Next Fest

Each game can take part in **only one** Next Fest, so pick carefully.

| Edition | Dates | Registration deadline |
|---|---|---|
| February 2027 | Feb 22 – Mar 1, 2027 | Jan 10, 2027 |
| June 2027 | Jun 14 – 21, 2027 | Apr 25, 2027. All required items must be submitted for review by May 31. |

**Recommendation: June 2027.** February is too tight. There are only about 5 weeks until the deadline, and the rename, store page, Electron build and final capsules all still need to be done.

**Demo scope:** nights 1–3 plus the Rift Lab preview. Progress carries over to the full game, so make sure saves are compatible.

## 6. Launch checklist

1. Choose the final name, then check the trademark, domain and X handle.
2. Create the app in Steamworks (Steam Direct fee). Put the App ID in `steam_appid.txt`.
3. Create the 45 achievements from `ACHIEVEMENTS.md`.
4. Set up Auto-Cloud (see README).
5. Final capsules, 5+ screenshots and the trailer.
6. Publish the store page as "Coming Soon" as early as possible to start collecting wishlists.
7. Build a demo and run a playtest. Register for Next Fest June 2027.
8. Tune balance from playtest data. Test on Steam Deck.
9. Release. Plan a launch discount and announce it to the X (about 65K) and Telegram (about 15K) communities.

Sources:
- [Deephold on Steam](https://store.steampowered.com/app/4642610)
- [DEEPWARD on Steam](https://store.steampowered.com/app/4709270/)
- [Steamworks: Store graphical assets](https://partner.steamgames.com/doc/store/assets)
- [Steam Next Fest February 2027](https://partner.steamgames.com/doc/marketing/upcoming_events/nextfest/feb_2027)
- [Steam Next Fest June 2027](https://partner.steamgames.com/doc/marketing/upcoming_events/nextfest/june_2027)
- [steamworks.js](https://github.com/ceifa/steamworks.js)
