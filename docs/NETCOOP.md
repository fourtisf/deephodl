# Burrowlight online co-op: design

Line numbers refer to `game/index.html` as it is now (8188 lines). I edited no files and ran no tests.

## 0. What I found and will reuse
- **Local co-op already does most of the work.** `P1`/`P2`, `PLS()`, `asP(p,fn)`, `nearPl()`, `mkP2()` (5965), `coopFix()` (5968), `coopTick()` (5998), `camFocus()` (5996), `pAim(p)` (5973), `curW()` (5974) and `drawTag()` already exist. In `updatePlayer()` (6003), player 2 reads `P.inp` (`PIN`) and gets `PLC=null`, so it cannot place turrets. `S` (ore, weapons, owned) is shared.
- **Save serializer.** `save()` (4040) builds the object inline. `loadRaw()` (4083) is the model for loading a world without touching `RUN`/`META`.
- **Tile deltas need no new codec.** `owEnc(base,cur)`/`owDec(base,s)` (7096-7097) already encode a varint-delta + value diff of two Uint8Arrays (tile ids must stay below 96). `rleEnc()`/`rleDec()` cover binary arrays (explored). `u8ToB64`/`b64ToU8` exist. `markDirty()` (7904) bumps `TVER`, which is a cheap "something changed" gate.
- **World globals.** `wGet()`/`wSet()` (7101) list every global that belongs to a world. That is the checklist for sync.
- **Largest world.** 560×160 = 89.6k tiles (`EXPAND.maxW`). Version string: `const VER='1.8.2'`.

## 1. Authority model
**The host runs the simulation for everything except the guest's own movement.**

- **Host.** Runs the whole sim unchanged. The guest is the existing `P2` slot, with `P2.net=1` and `P2.inp=NIN`. `NIN` is a network input record shaped like `PIN`, plus `net:1`, `wx,wy` (absolute aim), `sm` (smart), `au` (auto-shoot) and `bst`.
- **Guest.** Its world is a replica. On the guest, the **local avatar is `P1`** and the host's avatar is `P2` (remote, interpolated). That way keyboard, mouse, pad, touch, hotbar, `hud()`, camera and `updatePlayer()` all work for the guest without change. Messages name avatars by role (H = host avatar, G = guest avatar), never by P1/P2.
- **Movement: the guest owns its own position.** It runs `updatePlayer()` on its `P1` for physics, jetpack, `skyCeil`, `owClimb` and local recall at home. It sends x, y, vx, vy, face, look, onGround and jetting at 30 Hz.
  - The host's `updatePlayer()` for `P2.net` skips physics and calls `netBody(P,dt)` instead. That lerps toward the latest reported position, extrapolates by vx/vy for at most 100 ms, and checks plausibility: more than 600 px per packet without a recall flag, or a body inside a solid tile, means a correction.
  - The host still runs P2's **actions** (mine, fire, `placeBlock`, `placeTorch`) with `P2.inp=NIN`. `pAim(p)` gets one line: `if(I&&I.net)return{x:I.wx,y:I.wy}`.
- **Health is host-owned.** hp, dead, respawnT, inv and damage stay on the host. Lava and thorn damage use the reported position.
- **Corrections from the host** use reliable events:
  - `tp {x,y,k}`: respawn in the `updatePlayer` dead branch, portal travel, unstuck. `k` = teleport sequence. The guest echoes `k` in its input; the host ignores positions with a stale `k`.
  - `kb {vx,vy}`: knockback from `hurtPlayer()`, applied on the guest.
  - Because the guest owns its position, there is no rubber-banding.

## 2. Join flow and sync
1. **Handshake.** HELLO from guest: `{v:VER, p:NETP=1, ch:charId, nm:name}`. The host answers WELCOME, or REJECT with `why` = `ver|full|mode|tut|away`.
2. **Initial world (reliable, cut into ≤64 KB chunks with a progress bar).** Refactor `save()` into `saveObj(home)` plus `localStorage.setItem` (behaviour unchanged). Add `netWorld()`, which builds the *current* world, not the home world:
   - `{v,WS,sz:WSZ,W,H,S:(full S minus NET_SKIP),core,tiles:u8ToB64,lava:owEnc(zeros,lava),exp:rleEnc(explored),surf,torches,chests,finds,turrets(with nid),npcs,portal,H:hostAvatar}` and the current entities.
   - The guest applies it with `netLoad(d)`, modelled on `loadRaw()`: `newRun(undefined,d.sz,1)`, set the arrays, `landVari()`, `initChunks()`, `genDeco()`, `Object.assign(S,…)` keeping `S.phase`/`S.t`, `makeTurret` per turret. It never calls `start()`, `cont()` or `slotFix`, and never writes `RUN`/`META.last`.
   - Size: about 120 KB of tiles plus small sparse arrays.
3. **Tile deltas, every 100 ms when `TVER` changed.** The host keeps shadow copies (`NSH.t`, `NSH.l` lava, `NSH.d` = `dmg` quantized to 0-3 for cracks) and sends `owEnc(shadow,cur)`. That catches all 90 direct `tiles[i]=` writes without touching any of them.
   - Explored is sent at 1 Hz. The torches Set goes as add/remove lists. Chests, finds, gcaps and plots are sent as JSON when their hash changes (checked at 1 Hz).
   - The guest runs `owDec`, then `markDirty(tx,ty)` for each changed cell. When a solid tile turns to AIR it plays `burst(tileCol(old))` (derived fx).
   - A change in W/H (`growWorld`, New Lands) or in AWAY triggers a full re-send of the world.
4. **S diff, reliable, every 500 ms.** For each `k` in `S` minus `NET_SKIP` (`tip, hover, placing, wi, bst, time, spawnQ, ow, lost, kt`), send `S[k]` if its `JSON.stringify` changed. The guest keeps its own `wi`/`bst` (they go up in the input).
   - The host also sends `nfx`: P2's `skinFx`/`heroV` values. On the guest, `skinFx()`/`heroV()` return `nfx`, so guest movement uses exactly the numbers the host would use for P2. No gameplay number changes.
5. **Entity snapshots, unreliable, 15 Hz (binary, §3).** Covers the H and G avatars (G: hp, dead, inv, mining/swing for animation), core hp and flash, enemies, turret angle/hp/fire, projectiles (`bullets`, `shells`, `eshots`, bombs), drops, `HRT`, `PET`, and `NPCS` at 5 Hz.
   - Ids are lazy: `e.nid||(e.nid=++NID)`, so `spawnAt` needs no hook. Removals go in a reliable `x [nid,dead]` list built by diffing the id sets.
   - The guest builds entities as `Object.assign({type},EDEF[type],spawnAt defaults)` so draw functions find their static fields.
   - The guest renders 100 ms in the past and interpolates linearly. It extrapolates for at most 150 ms, then holds. Projectiles are extrapolated by vx/vy.
6. **Events (reliable batch per tick).**
   - `banner`, `toast`, `sfx(name,x)`, `shake`, `boom(x,y,…)`, `achv(id)`, `tp`, `kb`, `over`, `hm` (host mode).
   - **Text routing.** While `NETH`, `T()`/`F()` keep a ring buffer of their last 4 `[key,vars,result]`. `toast`/`banner` send key+vars when their string matches, so the guest shows the text in its own language. Otherwise the raw text is sent.
   - **Who sees what:** a global `NETPL`. In `update()`'s player loop and in host input handlers, `NETPL=1` for P1 (local only) or `2` for P2 (guest only). `0` means a world event, shown on both. For example, a P2 action that causes "not enough blocks" goes only to the guest.
   - **Derived fx (no traffic):** an enemy removed with `dead=1` runs the visual part of `onKill` (`addCorpse`, `burst`, `bleed`, stain, `eDieSfx`). A projectile id that vanishes plays an impact burst. A drop in the G avatar's hp sets `hurtFx` and plays the hurt sound.
7. **Achievements.** The guest gets its own achievements for team events. The host forwards every `achv(id)` except profile ones (`ACH_HOSTONLY`: hero10, hero30, legend, pets, missions). The guest applies them with `NETEV=1`, so `META.ach` and `steamBridge.achieve` update on its own profile. Peaceful has none, so nothing is forwarded. Guest stats (`META.st`) are not touched.
8. **What the guest can do.**
   - **Phase 1:** move, mine, shoot, place blocks and torches, bombs (CMD `bomb {x,y}`), switch tool/weapon/block style, recall, map, journal, help, photo, settings.
   - **Phase 2:** Shop. `buy(id)` on the guest sends CMD `buy`; the host runs `asP(P2,()=>buy(id))` with `NETCMD=1`.
     - Under `NETCMD`, `buy` skips `closeShop`, `renderShop`, `setMode` and `unPlace`, and a weapon purchase equips `P2.wi` instead of `S.wi`.
     - Turrets use an atomic CMD `tbuy {k,tx,ty}`: the host checks afford, `validTurretCell` and placement in one step. This needs `tryPlace()` refactored into `tryPlaceAt(tx,ty,pl)`. The guest picks the cell with the existing placing ghost against its replica.
     - Upgrade and sell use CMD `tup`/`tsell {nid}` → `upgradeTurret`/`sellTurret` under `asP(P2)`.
     - Ore is shared, as in local co-op.
   - **Host only** (the guest gets the toast `n_host`): start the night (the guest's night key sends `ready`, and the host sees `n_ready`), Store All, Repair, Auto Place, Restore Ground, lift, portal, NPC talk and farm, perks, mastery, saving, leaving, restart.
   - **Host menus freeze both players.** That is how local co-op works now, since any mode other than `play` stops `update()`. The guest sees `#netWait`: `n_hpause`, `n_hshop`, or `n_hmenu` for perk/mast/ask/npc.
   - **Guest menus or pause do not freeze the host.** The guest's input is zeroed while it is in a menu.

## 3. Message format and bandwidth
Byte 0 is the message type. Control messages are `[type][UTF-8 JSON]`; snapshot and input are binary (DataView).

| type | name | channel | contents |
|---|---|---|---|
| 1 | HELLO | reliable | see §2 |
| 2 | WELCOME / REJECT | reliable | see §2 |
| 3 | WORLD chunk | reliable | `{i,n,d}` |
| 4 | SDIFF | reliable | changed S keys |
| 5 | TILES | reliable | tiles, lava, crack and explored diffs; torches, chests, finds |
| 6 | EVENTS | reliable | event batch |
| 7 | SNAP | unreliable | entity snapshot |
| 8 | INPUT | unreliable | guest input |
| 9 | CMD | reliable | guest commands |
| 10 | TURRETS | reliable | full list on change: `[nid,type,tx,ty,lvl,m,free]` |
| 11 | BYE | reliable | leaving |

**SNAP**
- Header: u8 type, u16 seq, u32 host ms, u16 last input seq, u8 flags (frozen, night, part i/n), u16 `S.t*10`.
- Sections `[u8 id][u8 count]`.
- Positions are u16 in 0.5 px with a +512 px offset (covers the sky, where `cam.y<0`). Velocities are i8 in 16 px/s.

| entry | fields | bytes |
|---|---|---|
| enemy | nid u16, type u8 (index in `Object.keys(EDEF)`), x, y, hp u16, maxHp u16, flags u8 (dir, flash, under, elite, fly, swing, slow, dead), extra u8 | 15 |
| turret | nid u16, angle u8, hp u8, fire u8 | 5 |
| projectile | nid u16, kind u8, x, y, vx i8, vy i8 | 9 |
| drop | nid u16, k u8, x, y | 7 |

**Interest management.** Full rate inside the guest's view plus 240 px (`cam` and `VW`/`VH` come in INPUT). Enemies outside that go at 2 Hz for the minimap; projectiles outside are dropped. Each packet is cut at 1150 bytes and every part carries the header, so a lost part only delays the entities in it.

**INPUT** (about 30 bytes): seq, tp ack `k`, x, y, vx, vy, face/look, flags (onGround, jet, l, r, down, jumpHeld, recall), tool, wi, bst, sm, au, aim wx/wy, cam x/y, view w/h, echoed host ms (for RTT).

**Budget**
- Day: about 3 KB/s down. Night with 80 enemies and 100 projectiles in view: about 20 KB/s down.
- Input: about 1 KB/s up.
- Join: about 150-300 KB.

**Reliability and limits**
- Steam: unreliable messages must be ≤1200 bytes, so the bridge drops anything larger and logs it. Reliable messages are ≤1 MB and ordered.
- The guest drops a SNAP older than the last applied seq (per part).

**Lag, disconnect, rejoin, version**
- Ping comes from the echoed ms; the chip turns red above 250 ms.
- No packets for 3 s: guest shows `n_lost`, host freezes P2 in place.
- After 15 s, or when the lobby reports Left: the host drops P2 (`P2=null`, existing toast `co_left`). The guest calls `netLeave()`: BYE, `newRun()`, menu, toast `n_end`.
- Host quits or leaves to the menu: sends BYE and leaves the lobby; the guest shows `n_hleft`.
- Rejoin: the lobby stays open, so the guest can come back through Steam and gets the world again.
- Version mismatch: the lobby data `v` is checked before joining, and HELLO again after. Both sides show `n_ver {a,b}`.
- Pause: host pause, or any host menu, freezes both (snapshot flag `frozen`, and the guest skips `guestUpdate`).

## 4. Guest frame loop: the `NETG` flag (the host flag is `NETH`)
The guest's `frame()` is unchanged apart from these additions:
- `netPump()` at the top (handle incoming messages).
- `netTick(dt)` after the update: the guest sends input at 30 Hz; the host sends snapshots, tiles, diffs and heartbeats, even while frozen.

**Runs on the guest:** render, `hud`, music, ambience, particles (`updateFx`), its own movement, interpolation, reveal (explored only), camera and the toast queue.

**Disabled on the guest:** enemy AI, spawns, turrets, projectile hits, drops pickup, bombs, village, quests, tutorial, hints, portal, hazards, flow field, heart, events, saving, stats.

Every guard:
1. `update()` (7854), first line: `if(NETG){guestUpdate(dt);return}`. Move the camera block (from `const fc=camFocus()` to the clamps) into `camUpdate(dt)`, called by both. `guestUpdate`:
   - `S.time+=dt`
   - `asP(P1,()=>updatePlayer(dt))`
   - `netInterp(dt)`
   - `updateFx(dt)`
   - `reveal` for P1
   - the hover calculation
   - `camUpdate(dt)`
   - `duskT` and the `TQ` toasts
2. `updatePlayer()`, five changes:
   - Dead branch: `if(NETG)return` (respawn only via `tp`).
   - Action block: `if(!PLC&&!NETG)`.
   - Host: `if(P.net)netBody(P,dt); else{…physics…}`.
   - `placeBlock` uses `P.inp&&P.inp.net?P.inp.bst:S.bst`.
   - Smart and auto-shoot use `I.sm`/`I.au` for a net P2.
3. `updateFx()` drops loop (7408): `if(!NETG)`.
4. `save()`, `clearSave()`: `if(NETG)return`. `canSave()`: `&&!NETG`. This covers `autoTick`, `pagehide`, `beforeunload` and `visibilitychange`. **This is critical:** `slotOf()` would otherwise point at the guest's own Cozy slot.
5. `gameOver()` (7848): on the guest go to `netOver(d)` instead: show the over screen from host data, with no `localStorage`, `stCommit` or `heroTick`. `leaveRun()` on the guest: go to `netLeave()`.
6. `stAdd`, `stCommit`, `heroTick`, `missCheck`, `questTick`: `if(NETG)return`. `achv()`: `if(NETG&&!NETEV)return`.
7. `onPress()` in mode `play` (5835 on): on the guest, block up, sell, lift, store, repair and talk with `n_host`. Night key sends CMD `ready`. Shop sends CMD in phase 2 (blocked in phase 1). Same for `#forgeBtn` in the hotbar click handler.
8. `buy()`: `if(NETG){netCmd('buy',id);return}`. Host side: the `NETCMD` guards from §2.
9. `pollPad()`: skip `pollP2` while `NET.role` is set (no local player 2 online).
10. `coopOn()`: `NETH?!!NET.peer:…`. `coopTick()`: `if(b.net)return` after the maxHp line. `camFocus()`: `if(NET.role)return P1`. `rumbleP`: no `PIN.idx` while online.
11. `hurtPlayer()`: `if(P.net)netEv('kb',…)`.
12. `drawTag()`: on the guest the remote avatar shows `h_p1` (or the peer's name).
13. Host `toast`, `banner`, `sfx`, `boom`, `shake` and `pickupText`: route through `NETPL` (§2.6).

## 5. UI
- **Mode picker.** `#coopSeg` gets a third button `data-co="2"` (`co_3` "Online"), shown only when `steamBridge.net.available()` or `?net=`. Hint `co_h3`. `coopSet(2)`: starting a game opens the lobby and the Steam invite dialog. Off in Daily/Weekly like `coopOn`.
- **Pause menu (`#pause`).** New buttons `#pInvBtn` "Invite a friend" (`n_inv`) and `#pKickBtn` "Remove player" (`n_kick`, through `ask()`). Hidden in the tutorial, Daily/Weekly and away. On the guest, `#pMenuBtn` becomes "Leave game" (`n_leave`) and `#restartBtn` is hidden. These are plain buttons, so `padNav()` reaches them.
- **HUD.** `#netChip` next to `#mapChip`: a dot plus `n_ping {n}`. States `n_wait` (hosting, waiting for a friend), `n_conn`, `n_sync {p}%`, `n_on {n}`, `n_lost`. `#netWait` overlay on the guest.
- **Joining.** Only through Steam (overlay invite or "Join Game"). In dev, `?net=bc&room=x&role=guest`.
- **New strings in all 8 languages:** `co_3 co_h3 n_inv n_kick n_leave n_wait n_conn n_sync n_on n_lost n_end n_hleft n_ver n_full n_mode n_host n_ready n_hpause n_hshop n_hmenu n_ping h_p1`. Check German and Russian at 844×390 and 1280×800.

## 6. Transport and Steam bridge
In `index.html`, `NTR.make(kind)` returns `{kind, send(u8,rel), close(), onMsg, onPeer}`:
- **`bc`:** BroadcastChannel `'bl-net-'+room`, same browser context.
- **`relay`:** `window.__dhNetOut(b64,rel)` out, `__DH.netIn(b64,rel)` in. For tests, so each side has its own storage.
- **`steam`:** `steamBridge.net`.
- **`NET.sim={lat,jit,loss}`:** artificial delay and loss for the non-Steam transports. Loss applies to unreliable messages only.

**preload.js:** `steamBridge.net={available, host(v), invite(), join(id), leave(), send(u8,rel), onMsg(cb), onPeer(cb), onJoinReq(cb), pending()}`. Lobby and Steam ids cross IPC as strings.

**main.js** (every handler checks `fromGame(e)` and answers `{ok:false,error:'nosteam'}` without Steam):
- `net:host` → `matchmaking.createLobby(FriendsOnly,2)`, `setData('v',v)`.
- `net:invite` → `lobby.openInviteDialog()`.
- `net:join` → `joinLobby(BigInt(id))`, owner = `getOwner()`, `acceptP2PSession(owner)`. Returns `v`.
- `net:send` (`ipcRenderer.send`) → `sendP2PPacket(peer, rel?Reliable:UnreliableNoDelay, Buffer.from(u8))`, with size checks.
- A poll at 8 ms while a session is active: `while(isP2PPacketAvailable()) readP2PPacket(n)`. Keep packets only from the current peer, batch them, then `webContents.send('net:msg',[…])`.
- Callbacks:
  - `P2PSessionRequest`: accept only lobby members.
  - `LobbyChatUpdate`: `net:peer` entered/left.
  - `P2PSessionConnectFail`: `net:peer` fail.
  - `GameLobbyJoinRequested`: `net:joinReq`.
- `+connect_lobby <id>` in `process.argv`, or in the `second-instance` argv, is stored for `net:pending`, which the game asks for once the menu is ready.
- Leave the lobby on quit.
- Rule 7 holds: only Valve's relay carries data, and persona names go peer to peer.

## 7. Phased plan
- **Phase 1 (minimal playable).**
  - Transports, `NET` state, HELLO, `netWorld`/`netLoad`, the `saveObj` refactor.
  - INPUT and guest-owned movement, `netBody`, `tp`/`kb`.
  - Tile deltas, SNAP for players, core, enemies, turrets, projectiles and drops; interpolation; derived fx.
  - SDIFF, EVENTS (banner, toast, sfx, boom, shake, over, hm), freeze on host pause, disconnect and leave.
  - All §4 guards, UI (`#pInvBtn`, `#netChip`, `#netWait`, `co_3`), the Steam bridge, tests.
- **Phase 2.** Guest shop (buy, `tbuy`, `tup`/`tsell`), bombs, ready vote, achievement forwarding, smart/auto settings, NPC/village positions, chests, finds, gcaps, plots, the `nfx` mirror, perk/mast overlays.
- **Phase 3.**
  - Portal travel with the guest (resend the world with an AWAY stub for `owTheme`), hazard visuals as events.
  - Per-type animation extras (`NET_EX` read from `EDRAW`/`OWDRAW`: warden, queen, lurker, golem), guest character choice and name tags, local muzzle prediction.
  - Tuning, Deck and touch passes, store screenshots.

**Risks**
- A missed mutation on the guest. Mitigation: invariant tests (the guest's enemy and turret lists change only through the network).
- Draw functions that need dynamic fields we don't send. Mitigation: the `NET_EX` table and a screenshot diff.
- Toast/sfx routing mistakes. Mitigation: the `NETPL` rule plus tests.
- JSON diff cost if `NET_SKIP` misses a big key. Mitigation: measure.
- Electron IPC rate. Mitigation: batching.
- `ISteamNetworking` is the legacy API but still supported. It is wrapped, so it can be swapped for SteamNetworkingMessages later.
- Host menus freezing both players may annoy the guest. This keeps local co-op behaviour; it is a product question for ALFA.
- A world resize or travel mid-session. Mitigation: full world resend.

## 8. Test plan
**`tests/netcoop.py`.** Start a `ThreadingHTTPServer` on 127.0.0.1 serving `game/` (so `__DH` is exposed). Use two **separate browser contexts** (separate `localStorage`) joined by the `relay` transport via `expose_function`, with optional delay and loss. Run a short `bc` smoke in one context. Checks:
1. Handshake works; a forced VER mismatch shows `n_ver` on both sides.
2. Sync: tile hash, turrets, `S.ore`, `S.day` and `S.phase` are equal.
3. The guest moves (keys on page B) and host P2 follows within 0.3 s.
4. The guest mines: the host tile becomes AIR, host ore goes up, the guest sees it.
5. Host `spawnAt` → the enemy appears on the guest within 8 px; the guest's shots lower its hp; the kill plays a corpse on the guest.
6. Guest block placement reaches the host; a host turret appears on the guest and its angle updates.
7. **Saves:** the guest's existing Cozy save and every `deephold_*` key are byte-identical after a session, a game over and leaving; the host's key updates; `save()`/`clearSave()` do nothing on the guest.
8. Host pause shows `#netWait` and freezes the guest's enemies.
9. Cut the relay: `n_lost` after 3 s; host shows `co_left` after the timeout; rejoin works.
10. Host leaves: the guest is at the menu, `n_hleft`, its `S` reset.
11. Online is unavailable in Daily, Weekly and the tutorial.
12. Every unreliable packet is ≤1200 bytes; with 60 enemies the stream stays under 25 KB/s.
13. 10% loss with reordering: no page errors, positions converge.
14. Night: the banner arrives in the guest's language; the achievement lands in the guest's `META.ach`.
15. Run in en/de/ru/ja for overflow.

Add it to `run_all.py`. `tests/i18n.py` already checks key parity.

**Electron, Steam absent** (`tests/electron_app.js` or a new `electron_net.js`):
- `steamBridge.net.available()===false`.
- `net:host` answers `nosteam`.
- The invite button and `co_3` are hidden.
- An oversized `net:send` is rejected.
- Launching with `+connect_lobby 123` reaches the menu without errors.

### Critical Files for Implementation
- /home/user/deephodl/game/index.html
- /home/user/deephodl/main.js
- /home/user/deephodl/preload.js
- /home/user/deephodl/tests/coop.py (pattern for the new /home/user/deephodl/tests/netcoop.py)
- /home/user/deephodl/node_modules/steamworks.js/client.d.ts
## 9. Phase 2 as built
- **Guest Shop.** The guest opens its own Shop (the host keeps playing; the guest's input is zeroed while it is open). It renders from the replica `S`, which re-renders on every SDIFF and TURRETS message. `buy()` on the guest goes to `netBuy()`:
  - turret: the guest enters placing mode with `S.placing.net` (nothing paid; `unPlace()` refunds nothing). `tryPlace()` picks the cell with the ghost and the spots against the replica and sends CMD `tbuy {k,tx,ty}`. The host checks `validTurretCell`, `tCost`/`afford`, pays from the shared ore and calls `tryPlaceAt(tx,ty,pl)` (the old body of `tryPlace()`), all in one step.
  - weapon already owned: equipped locally only. Everything else: CMD `buy {id}`, run on the host as `asP(P2,()=>buy(id))` under `NETCMD` (no host Shop flash, guide step, `unPlace` or `closeShop`; a weapon bought this way is equipped on the guest via the `eq` event, never `S.wi`).
  - upgrade / sell / mastery: CMD `tup`/`tsell {n}` and `tmast {n,k}` by turret nid. At level 3 the mastery screen opens on the guest; `pickMast()` there sends `tmast`. Under `NETCMD`, `pickMast()` does not change the host's mode, and the host's own `mastOf` is kept.
  - Refusals (`t_cell`, `t_needc`, `t_maxlv`) are toasts routed to the guest only (`NETPL` 2). Placement, upgrade, mastery and sale bursts go to the guest as `bst` events.
  - The recommended-item tags (`slPlan()`) are off on the guest (the advisor is host-side).
- **Ready vote.** The guest's night key/button toggles `NET.rdy` and sends `ready {on}`; the button reads `nc_rb`/`nc_rb2`. The host gets the `nc_ready`/`nc_unready` toast, its night button glows (`.nbtn.rdy`) and its chip starts with `netRdyT()` (the sentence `nc_rdy_h`, or only "✓ name" below 1000 px width). Only the host starts the night; the night start clears the vote on both sides.
- **Achievements.** `achv()` on the host forwards each id once per session (`NET.achS`), except `ACH_HOSTONLY` and in Peaceful. The guest runs `achv()` with `NETEV` and stores only `META.ach[id]` into its stored `deephold_meta` (`netAchSave()`), so nothing else the session changed in memory reaches its profile. Its game saves stay byte-identical.
- **nfx mirror.** `netFx()` = the host's `heroV`/`skinV` values for `NFX_K`. It is sent in WORLD and in SDIFF (`@fx`) when it changes; on the guest `heroV()`/`skinV()` return them.
- **Village.** Type 12 `VIL` (reliable JSON, 4 Hz when changed): villager/trader positions, face and walking, plus the pet. The guest eases them there (`netVilTick()`; butterflies are local looks). Glowcaps (`S.gcap`) and plots (`S.farm`) ride SDIFF; chests and finds ride TILES.
- **Host screens.** The snapshot flags carry the host mode in 4 bits (`netHM()`): pause, Shop, perk, mastery, villager/farm, briefing, other → `nc_hpause`, `nc_hshop`, `nc_hperk`, `nc_hmast`, `nc_hnpc`, `nc_hbrief`, `nc_hmenu`.
- The guest's day panel hides the "start the night now (+Copper)" hint (`ph_n`).
- Still open (phase 3 and later): Rift Heart and pet behaviour beyond position, Tesla arcs, perk screen for the guest, guest character choice, name tags, portal travel together.

## 10. Built so far (status) and the review fixes
**Built:** phase 1 (all of §7 phase 1) and phase 2 (§9). **Not built:** phase 3 (portal travel together, hazard visuals as events, `NET_EX` animation extras, guest character choice and name tags, muzzle prediction). The host going through the portal ends the session for the guest (`nc_haway`).

Review fixes (network/saves and gameplay/UI reviews):
- **Guest game over:** the "New game" button on the guest's game over screen opens the mode picker (`NET.gov`, cleared by `setMode()` for any other screen), so it never runs `start()` and never clears the guest's own save without `ask()`.
- **Turret ids:** turrets get their own id (`tnidFix()`, counter `NTID`, unique among the standing turrets, duplicates renumbered); the wrapping `NID` is only for short-lived objects.
- **Stale lobbies:** `main.js` keeps `netGen`; `netLeave()` bumps it and a `createLobby`/`joinLobby` that resolves after a leave closes its lobby and answers `{ok:false,error:'stale'}`. The game's stale branches also call `leave()` when no other Steam session is running.
- **First packets:** the host accepts the P2P session when the guest enters the lobby (`LobbyChatUpdate` Entered); a session request from a user who is not a member yet is remembered (`netAsk`, cleared by `netLeave()`).
- **Join requests:** `netReq()` sends a join request straight to a loaded game and keeps it in `netPending` only while the page is loading; `net:join` clears it, so a reload never auto-joins an old lobby.
- **Colours:** `NET.colI` resets on every HELLO; a colour that arrives after its bullet is applied afterwards (`netPCol()`).
- **Duplicate HELLO:** the guest sends a session id (`NET.sid`); a repeated HELLO of the guest already in is ignored instead of refused as `full`.
- **Online without Steam:** `netAutoHost()` needs `netAvail()`.
- **End reasons:** type 11 carries `win`, `demo`, `away`, `kick` or `bye` (`NET_WHY` → `nc_hwin`, `nc_hdemo`, `nc_haway`, `nc_end`, else `nc_hleft`).
- **Shop upgrades by the guest** (`u:*`) run as player 1, so More Health reaches both players as in local co-op; unknown ids are refused (`netBuyOk()`).
- **Achievements:** lifetime ones (`k1000`, `bur50`, `mender`, `bomb`, `elite10`, `chars`, `skin`) are in `ACH_HOSTONLY`.
- **Local co-op:** a local player 2 blocks hosting and hides the invite button.
- **Toast language:** names (`NM()`) and costs (`costTxt()`) made while hosting are remembered (`ntv()`); a toast's variables travel as ids (`ntVars()`) and the guest resolves them in its own language (`ntRes()`). The decoration toast is `nc_ok`.
- **Queued toasts** keep their target and text key (`TQR`, `tqToast()`); profile toasts (`hq()`: gear, level, missions) go to the host only. Gear from a chest the guest opens still goes to the host's profile (the guest has no profile in the session).
- **Block-style hint** is the host's (`!P.net`).
- **Host menus** freeze guest commands: the host refuses `buy`/`tbuy`/`tup`/`tsell`/`tmast` (`NET_LIVE`) outside play and the Shop (toast `nc_hmenu`); the guest cannot open its Shop or send them while `NET.frz`.
- **Peaceful:** no ready vote (no night); the guest has no ready button and its night key says `nc_host`. Votes also clear when the day changes.

**Needs a real two-machine Steam test with the App ID** (cannot run here): lobby create/join/invite through the overlay, `+connect_lobby` and "Join Game" while running, the P2P accept timing, NAT relay latency, packet loss, and the 1200-byte unreliable limit on the wire.
