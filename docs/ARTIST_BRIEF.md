# Burrowlight: key art and logo brief

## Ringkasan untuk ALFA (Bahasa Indonesia)

- Dokumen ini siap dikirim ke artis (dalam bahasa Inggris). Isinya: apa gamenya, suasana, warna, ukuran file Steam yang dibutuhkan, logo, apa yang wajib ada dan yang harus dihindari, format file, harga pasaran dan jadwal.
- Contoh gambar untuk artis: `art/keyart/` (poster yang dibuat dari sprite game oleh `tools/keyart.py`) dan `art/screenshots/`.
- Harga pasaran (perkiraan): artis pixel-art indie USD 300-1.500 untuk satu ilustrasi key art + semua ukuran capsule; logo terpisah USD 150-600. Artis senior/studio bisa USD 2.000-5.000.
- Cari artis di: ArtStation, X/Twitter (#pixelart, #pixelartist, #commissionsopen), VGen, Fiverr/Upwork, Reddit r/gameDevClassifieds.
- Jadwal normal: 3-6 minggu. Harga dan pilihan artis adalah keputusan ALFA.
- Sebelum dikirim: tambahkan nama/kontak Anda sendiri dan tanggal yang Anda inginkan (dokumen ini sengaja tidak berisi data pribadi).

---

## 1. The game in one paragraph

**Burrowlight** is a 2D pixel-art dig-and-defend game for PC (Steam). By day you mine deep underground for ore and build a small village on the surface. By night monsters come for the **Core**, a glowing teal crystal you must protect. **The hook:** the **Burrowers**, worm-like monsters, tunnel up from below and race through the very tunnels *you* dug. Every tunnel is a road for them. The game has a cozy mode (no game over, farming, villagers) and a roguelite Challenge mode.

Tagline: **"Dig by day. Hold by night."**

## 2. What the key art must say at a glance

A player scrolling the Steam store should understand in one second:
1. It is about **digging underground** (a cross-section: sky and surface on top, rock and tunnels below).
2. There is a **glowing Core** to protect (the brightest thing in the picture, the focal point).
3. **Monsters come through your tunnels** (Burrowers bursting out of rock into a tunnel).
4. It is **cozy but tense**: warm village lights and torches against a dark violet night.

Suggested composition (see `art/keyart/keyart_3840x2160.png`, our own code-drawn draft):
- Top third: night sky (deep violet, stars, a moon, a faint teal/violet aurora), a silhouette of the small village and defense turrets on the surface. This area also holds the logo.
- Middle and bottom: a cross-section of the earth. The **hero** stands in a torch-lit tunnel with a raised pickaxe and a torch. **Burrowers** erupt from the rock into the tunnel in front of the hero and race along it toward the Core. The **Core** floats on its pedestal in a chamber, lighting everything around it in teal.
- Far below, an optional faint violet glow of "the Rift" (the deepest layer).

You are free to improve this composition (camera angle, scale, drama). A closer, more heroic framing with bigger characters is welcome; the draft is limited by the in-game sprite sizes.

## 3. Characters and objects (must appear)

| Element | Look | Reference |
|---|---|---|
| **Core** | Tall faceted crystal, teal (`#3ef0c3`) on top fading to violet (`#8f7bff`) at the bottom, glowing strongly, on a dark blue-steel pedestal with teal lights | `art/keyart/`, screenshot 01 |
| **Hero (Miner)** | Small helmeted miner in a violet suit with teal visor/accents, holding a pickaxe; the other hand holds a torch | screenshot 02 |
| **Burrowers** | Orange-brown segmented worm-like diggers, round head with mandibles and pale glowing eyes, body made of round segments, bursting out of rock with debris | screenshot 02 "tunnel ambush" |
| Village (background) | Small wooden cottages with colored roofs (pink, orange, green) and warm windows | screenshot 05 |
| Defenses (optional) | Blue-steel turrets with colored lights: Bolt Turret, Frost Pylon, Tesla Coil, Rift Mortar | screenshot 01 |

Other monsters (optional, small, in the sky or background): purple bat-like Flyers, red Crawlers and Brutes.

## 4. Mood and palette

- **Premium dark**: deep navy/violet night, never a light or white background.
- Accents: **teal `#3ef0c3`** (the Core, magic, UI) and **violet `#8f7bff`** (night sky, the Rift). Warm orange torchlight (`#ff9a50`) as a secondary accent for contrast and coziness.
- Strong lighting: radial glow from the Core, rim light on characters, fog and darker layers for depth.
- **Avoid**: black-and-gold color schemes, light/white backgrounds, grimdark gore, realistic 3D rendering that does not match a pixel game, cluttered "busy screenshot" look.

## 5. Style

Either of these is fine; please say which you propose:
- **High-resolution pixel art** (preferred): crisp pixels, scaled with nearest-neighbour, matching the game's look but with more detail and larger characters.
- **Painted illustration** that clearly reads as the same world (same colors, same character designs). Many pixel games use painted key art; it must not misrepresent the game.

## 6. Deliverables (Steam sizes)

All capsules must contain the logo, except the library hero. Text other than the logo is not allowed on Steam capsules (no quotes, no awards, no "sale").

| File | Size (px) | Notes |
|---|---|---|
| Key art master | 3840×2160 or larger | Without logo, plus a version with logo |
| Header capsule | 920×430 | Logo large and readable |
| Small capsule | 462×174 | **Logo fills most of the image**; must be readable at 50% size |
| Main capsule | 1232×706 | Shown on the front page |
| Vertical capsule | 748×896 | Portrait crop; logo in the top third |
| Library capsule | 600×900 | Portrait; logo in the top third |
| Library hero | 3840×1240 | **No logo, no text**. Keep the centre ~860 px tall band free of key details at the far left/right; Steam overlays the logo and buttons |
| Library logo | 1280×720 max, transparent PNG | Word mark only |
| Optional: page background | 1438×810 | Subtle, dark, low detail |
| Optional: event/update capsule | 800×450 | For update announcements |

Safe areas: keep the logo and the faces/heads of the main characters at least 5% away from every edge. Steam crops some capsules slightly in different places; test the small capsule at real size.

## 7. Logo requirements

- Text: **BURROWLIGHT** (one word, all caps or a stylised mix; must stay instantly readable).
- Bold, chunky letterforms that read at 462×174; a dark outline or extrusion so it works on top of any art.
- Teal-to-violet gradient or similar, maybe a small glow or a crystal/light motif in one letter (for example the "O" or the "I" as the Core). No gold.
- Deliver: transparent PNG at 1280×720 and at 4K width, a one-color version, and the vector or layered source.
- Our current placeholder logo is HTML text rendered by `tools/capsules.py` / `tools/keyart.py` (see `art/keyart/library_logo_1280x720.png`); it is a starting point only.

## 8. File formats

- Layered **PSD** (or Aseprite `.ase` for pixel art) with logo, characters, background and lighting on separate layers.
- Flattened **PNG** for every size in section 6 (sRGB, no compression artefacts, no JPG).
- The logo as transparent PNG plus vector (SVG/AI) if drawn as vectors.
- Full commercial rights for the Steam page, trailer, press kit, social media and printed merchandise; credit in the game's credits screen.

## 9. References in this repository

- `art/keyart/` : code-drawn draft poster and capsule set from the real game sprites (made by `python tools/keyart.py`).
- `art/*.png` : current capsules (staged game screenshots, made by `python tools/capsules.py`).
- `art/screenshots/01-07` : 1920×1080 store screenshots (night defense, tunnel ambush, Frost Caves, Magma Depths, Cozy village, world map, Rift Heart).
- `art/trailer/` : 60-second trailer with the game's music.

## 10. Typical prices (2026, rough market ranges)

| Work | Indie freelancer | Experienced / studio |
|---|---|---|
| Key art illustration + all capsule crops | USD 300-1,500 | USD 2,000-5,000+ |
| Logo (word mark, 2-3 concepts, 2 revisions) | USD 150-600 | USD 800-2,000 |
| Extra capsule re-crops / seasonal versions | USD 50-150 each | |

Usual payment: 30-50% up front, the rest on delivery. Ask for 2 rounds of sketch revisions and 1 round on the final.

## 11. Where to find artists

- **ArtStation** (search "pixel art key art", "game capsule art"; filter "available for work").
- **X / Twitter**: hashtags #pixelart, #pixelartist, #commissionsopen, #gamedev; look at who drew capsules for pixel games you like.
- **VGen** (commission marketplace with clear prices and protected payment).
- **Fiverr / Upwork** (check portfolios carefully; ask for pixel game capsules they made before).
- **Reddit**: r/gameDevClassifieds, r/PixelArt (hiring posts allowed only where the rules permit).
- Steam capsule specialists exist; a capsule-focused artist usually knows the safe areas already.

## 12. Timeline (typical)

| Week | Step |
|---|---|
| 1 | Brief, quote, contract, deposit |
| 1-2 | 2-3 thumbnail sketches of the composition; logo concepts |
| 2-3 | Chosen sketch refined; color rough |
| 3-5 | Final illustration and logo |
| 5-6 | All Steam crops, revisions, source files |

Plan to finish at least 2 weeks before the Steam "Coming Soon" page goes live or before Steam Next Fest, so the art can be tested.

## 13. How to reply

Please send: portfolio links (especially game capsules or key art), your proposed style (pixel or painted), price, number of revision rounds, and an estimated delivery date. Contact details are added by the developer when sending this brief.
