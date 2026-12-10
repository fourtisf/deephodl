# Gems and paid skins (v1.6)

ALFA's decision (Dec 2026): players top up **gems** with real money through Steam and spend them on **paid skins**. They first gave a small bonus (+5%); since v1.8.2 (ALFA: "Jadi tampilan saja") every paid skin is **looks only**. Prices were set from market research (see "Prices" below). This file is the contract between the three parts: the shop server, the desktop app, and the game.

```
game/index.html  --window.steamBridge.shop-->  preload.js / main.js / shop_client.js  --HTTPS-->  server/shop.js  --Web API-->  Steam
   (Lab > Costumes, Top up screen)                (Steam auth ticket, overlay callback,        (publisher key, orders,
                                                   pinned TLS, signed entitlement cache)        gems, skins, refunds)
```

- Real-money purchases exist only in the Steam desktop app. The web build, the demo and a game without Steam show the paid skins as "Steam version only" and have no top-up.
- Rift Shards are never sold. Gems buy only paid skins.
- Every existing gameplay number stays the same. Paid skins are new `SKINS` entries and change only how the player looks (no `fx` since v1.8.2).
- The publisher Web API key lives only on the server, never in the app.

## Prices

Base value: 100 gems ≈ USD 1. Every pack and bundle amount is a multiple of 500. The six Gem Suits cost 500 gems; the three v1.8.2 exclusive costumes cost 400 gems (ALFA's price), so a player who buys only those can keep 100-gem remainders (they count toward the next suit).

| Pack id | Steam item id | Gems | USD | IDR | EUR |
|---|---|---|---|---|---|
| `g500` | 1 | 500 | 4.99 | 44.999 | 4.99 |
| `g1000` | 2 | 1000 (10% off) | 8.99 | 79.999 | 8.99 |

Item 3 (a 3000-gem pack) was removed before launch and is never reused: the Complete Bundle gives the same 6 suits plus Prism for less. Price per suit going up: 500 gems USD 4.99, 1000 gems 4.50, Fighter/Explorer 4.16, Complete 3.83 (+ Prism); Starter 2.99 once (approved by ALFA).

- Amounts go to Steam in hundredths of the currency (`IDR 44.999` = `4499900`, `USD 4.99` = `499`). IDR must be whole rupiah.
- A player whose wallet currency is not in the table is charged the USD price; Steam converts it.
- Why these prices (sources in the research memo): USD 4.99 is the most common entry pack on Steam (Dead by Daylight, Warframe, Palia, Trove); Rp44.999 is what USD 4.99 indies cost in Indonesia (Vampire Survivors) and sits just under Steam's minimum wallet top-up of Rp45.000; the 1000-gem pack is priced 10% under two 500-gem packs (USD 8.99, Rp79.999) so a bigger buy is always better value. No timed offers, no loot boxes, no "first purchase" doubles.

## Paid skins

| Skin id | Name | Effect | Price |
|---|---|---|---|
| `aurora` | Aurora Suit | looks only (was +5% weapon damage until v1.8.2) | 500 gems |
| `quartz` | Quartz Suit | looks only (was +5% digging speed) | 500 gems |
| `bastion` | Bastion Suit | looks only (was +5% max health) | 500 gems |
| `comet` | Comet Suit | looks only (was +5% move speed) | 500 gems |
| `circuit` | Circuit Suit | looks only (was +5% turret damage) | 500 gems |
| `aegis` | Aegis Suit | looks only (was +5% Core max health) | 500 gems |
| `starfall` | Starfall Suit (v1.8.2) | looks only, light trail while moving (`tr:'star'`) | 400 gems |
| `phoenix` | Phoenix Suit (v1.8.2) | looks only, light trail while moving (`tr:'fire'`) | 400 gems |
| `void` | Void Suit (v1.8.2) | looks only, light trail while moving (`tr:'void'`) | 400 gems |

- Appended to `SKINS` as `{id, n, gem, pal}` (plus `tr` for the trail). The shard costumes (Rift Shards, cosmetic only) do not change; v1.8.2 appended six more (Sunset 20, Mint 20, Copper 30, Abyss 30, Royal 40, Neon 40).
- v1.8.2 (ALFA): the six Gem Suits lost their `fx` bonus; owners keep them and the price stays. A game saved while the Bastion or Aegis bonus was applied loads at the exact base health: `skinFix()` takes the amount recorded in `S.skb` back out. The three exclusive costumes are not in any bundle (bundles unchanged).
- The catalog (pack ids, gem amounts, prices, skin ids and gem prices) is defined once on the server in `server/catalog.json` and sent to the app; the game shows what the server sends and uses its own `SKINS` entries for names and colours.

## 1. Server (`server/`)

Node 22, no npm dependencies (built-in `http`/`https`, `crypto`, `fetch`, `fs`).

**Environment** (`/etc/burrowlight-shop.env` on the VPS):

| Variable | Meaning |
|---|---|
| `STEAM_KEY` | Publisher Web API key with the Microtransactions permission (Steamworks > Users & Permissions > Manage Groups). Never logged. |
| `STEAM_APPID` | The game's App ID. |
| `SHOP_SANDBOX` | `1` uses `ISteamMicroTxnSandbox` (no money moves), `0` uses `ISteamMicroTxn`. Default `1`. |
| `SHOP_PORT` | Default `8443`. |
| `SHOP_TLS_CERT`, `SHOP_TLS_KEY` | PEM files. Without them the server speaks plain HTTP and binds to 127.0.0.1 only (tests). |
| `SHOP_DATA` | Data folder (default `server/data`): `db.json`, `ledger.jsonl`, `sign_key.pem`. |
| `SHOP_STEAM_API` | Base URL of the Steam Web API, default `https://partner.steam-api.com` (tests point it at a mock). |
| `SHOP_IDENTITY` | Identity string for web API auth tickets, default `burrowlight-shop`. |

**Endpoints** (JSON bodies of at most 8 KB, because a web API ticket can be 2560 bytes; `Authorization: Bearer <token>` on everything except `/v1/session`):

| Method and path | Body | Does | Returns |
|---|---|---|---|
| `POST /v1/session` | `{ticket, lang}` (ticket as hex, lang `en`/`id`/`es`/`zh`) | `ISteamUserAuth/AuthenticateUserTicket/v1` (key, appid, ticket, identity) gives the verified `steamid`; `ISteamMicroTxn(Sandbox)/GetUserInfo/v2` gives `currency`, `country`, `state`/`status` | `{token, steamid, currency, canBuy, store, wallet}` |
| `GET /v1/wallet` | | | `{wallet}` |
| `POST /v1/buy` | `{pack, web}` | New unique uint64 `orderid` (decimal string, from 63 random bits, never reused), saved as `pending`; `InitTxn/v3` (POST, form-encoded) with key, orderid, steamid, appid, itemcount=1, language=`en`, currency, `itemid[0]`, `qty[0]=1`, `amount[0]`, `description[0]` (at most 128 chars, English, e.g. "500 Gems"). With `web:true` it also sends `usersession=web` and `ipaddress` (the request's IP) and returns Steam's `steamurl` | `{orderid, steamurl?}` |
| `POST /v1/confirm` | `{orderid, authorized}` | If not authorized: order `canceled` (never an order that is already done). Else `FinalizeTxn/v2` (key, orderid, appid); on success, or if `QueryTxn/v3` says `Succeeded` (and its orderid, steamid and item match) after a failed or timed-out finalize, credit the pack's gems **once** (keyed by orderid). An order that already ended answers 200 with its status; an order that is still pending after an unclear Steam reply answers 502 `steam` (the client retries; the sweep credits it later) | `{wallet, status: 'done'\|'canceled'}` |
| `POST /v1/status` | `{orderid}` | For the web flow: `QueryTxn/v3`; `Approved` → `FinalizeTxn` and credit once; `Succeeded` → credit once; `Failed`/`Refunded`/... → `canceled`; else still pending | `{status: 'pending'\|'done'\|'canceled', wallet}` |
| `POST /v1/unlock` | `{skin}` | If owned: nothing. If gems >= price: take the gems, record the skin. Else error `gems` | `{wallet}` |

- `store` = `{packs:[{id, gems, amount, currency}], skins:[{id, gems}]}` with amounts in the player's currency (or USD).
- `server/catalog.json`: `{packs:[{id, itemid, gems, description, prices:{USD, IDR, EUR}}], skins:[{id, gems}]}`, prices in hundredths. Pack and skin ids are `a-z` and `0-9` only (the app accepts nothing else); the server checks the catalog at start (whole rupiah, pack and bundle gems in steps of 500, skin prices in steps of 100).
- Order statuses: `pending`, `done`, `canceled`, `expired` (still `Init` at Steam after 24 hours) and `refunded`; `/v1/status` reports the last two as `canceled`. At most 10 pending orders per player (the 11th `/v1/buy` gets `rate`).
- HTTP codes: `auth` 401 (403 for a publisher-banned account), `badreq` 400/405/413/415, `pack`/`skin` 400, `gems` 409, `locked` 403, `rate` 429, `notfound` 404, `steam` 502 (500 for an internal error); every endpoint answers 503 while `STEAM_KEY` or `STEAM_APPID` is not set.
- The server refuses to start when `db.json` is damaged, when `db.json` is missing but the ledger has entries, or when the signing key is missing while data exists: gems and the key are never reset silently.
- `wallet` = `{gems, owned:[skin ids], ent}`, where `ent` is the signed entitlement: `{p: base64(JSON {steamid, owned, gems, t (ms since 1970)}), s: base64(Ed25519 signature of the p string's bytes)}`. The key pair is created on first start in `SHOP_DATA/sign_key.pem`; the public key is printed so it can go into the app's `shop.json`.
- Errors: HTTP 4xx/5xx with `{error: code}`; codes `auth`, `badreq`, `pack`, `skin`, `gems`, `steam`, `locked`, `rate`, `notfound`.
- Session tokens: 32 random bytes as hex, valid for 2 hours, kept in memory.
- Rate limits per minute: 60 requests per session token, 600 per IP address (many players can share one address behind a mobile carrier's NAT or in an internet cafe) and 30 sign-ins (`/v1/session`) per IP address.
- Storage: `db.json` (players `{steamid: {gems, owned, since}}`, orders `{orderid: {steamid, pack, currency, amount, status, transid, created, updated}}`, `reportTime`), written atomically (temp file + rename) after every change, and an append-only `ledger.jsonl` line for every gem or skin change. One process; changes are serialized.
- Orders belong to the session's SteamID: `/v1/confirm` and `/v1/status` on another player's order give `notfound`.
- Pending sweep: every 2 minutes, every order still `pending` for more than 1 minute is checked with `QueryTxn/v3` (`Approved` → finalize and credit, `Succeeded` → credit, `Failed` or similar → `canceled`); an order still `Init` after 24 hours becomes `expired`. So a player who paid and then lost the connection or closed the game still gets the gems.
- Steam Web API replies look like `{response:{result:'OK', params:{...}}}` or `{response:{result:'Failure', error:{errorcode, errordesc}}}`; `AuthenticateUserTicket` replies `{response:{params:{result:'OK', steamid, ownersteamid, publisherbanned}}}` or `{response:{error:{...}}}`. The sandbox uses the path `/ISteamMicroTxnSandbox/` instead of `/ISteamMicroTxn/`; `ISteamUserAuth` is the same in both.
- Sandbox and live never share data: `db.json` records the mode it was made in and the server refuses to start in the other mode. Live needs its own `SHOP_DATA` (and so its own signing key: put the new `pub` into shop.json).
- Per player: one live session (a new sign-in ends the old token), at most 30 orders in 24 hours; the sweep deletes canceled/expired orders with no payment attempt after 7 days. A player record is created on the first purchase or unlock, not when someone only looks at the Top up screen.
- Privacy: `node server/shop.js --forget STEAMID [--force]` (service stopped) deletes a player and their finished orders; it refuses while the player still has gems or suits unless `--force`, and always while an order is open.
- Backups: deploy/shop.sh installs a daily timer that keeps 30 days of `db.json`, `ledger.jsonl` and `sign_key.pem` in `/var/lib/burrowlight-shop-backup`. That copy is on the same VPS: copy it off the server regularly and keep `sign_key.pem` offline.
- Refunds: every 10 minutes `GetReport/v5` for type `GAMESALES` and type `CHARGEBACK`, each with its own cursor (key, appid, type, time = last report time, maxresults 1000). For orders reported as `Refunded`, `PartialRefund`, `Chargedback`, `RefundedSuspectedFraud` or `RefundedFriendlyFraud`, take the pack's gems back once; if that leaves the balance below 0, remove the most recently unlocked skins (each gives its price back) until it is 0 or more.
- Logs: one line per request (method, path, status, ms, steamid if known). Never the key, tickets or tokens.

## 2. Desktop app (`shop_client.js`, `main.js`, `preload.js`, `shop.json`)

- `shop.json` next to `main.js` (packaged): `{url, cert, fingerprint, pub, identity}` where `cert` is the server's self-signed TLS certificate (PEM), `fingerprint` its SHA-256 fingerprint (`AA:BB:...`, as Node's `cert.fingerprint256`), and `pub` the server's Ed25519 public key (PEM). An empty `url` turns the shop off.
- TLS is pinned: requests use `https.request` with an `https.Agent({ca:[cert], checkServerIdentity})` where `checkServerIdentity` accepts only a certificate whose `fingerprint256` equals `fingerprint`. Nothing is sent before the handshake is verified, and no other certificate is trusted for the shop.
- The certificate is made by `deploy/shop.sh` (tests use the same command with `IP:127.0.0.1`):
  `openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 3650 -subj "/CN=burrowlight-shop" -addext "subjectAltName=IP:<server ip>" -keyout key.pem -out cert.pem`
- `shop_client.js` exports a factory `createShop({steam, config, userData, fetchImpl?})` so it can be tested without Electron or Steam (a fake `steam` object with `auth.getAuthTicketForWebApi` and `callback.register`).
- Auth ticket: `steam.auth.getAuthTicketForWebApi(identity)` → `ticket.getBytes().toString('hex')`.
- The `MicroTxnAuthorizationResponse` callback (`steam.callback.SteamCallback.MicroTxnAuthorizationResponse`, value 9; payload `{app_id, order_id: number|bigint, authorized}`) is registered once with `steam.callback.register`; `buy()` waits for the callback whose `order_id` matches (compare as strings), up to 10 minutes, then calls `/v1/confirm`.
- Web fallback: the Steam overlay does not show in Electron on Steam Deck and macOS (steamworks.js issue #160). There (`steam.utils.isSteamRunningOnSteamDeck()` or `process.platform==='darwin'`), `buy()` sends `web:true`, opens the returned `steamurl` with `shell.openExternal` (Steam Deck: `shell.openExternal('steam://openurl/' + steamurl)`, falling back to the plain URL; `activateToWebPage` is not used because it returns without an error even when nothing shows; check on a real Deck before launch), and polls `/v1/status` every 3 s for up to 10 minutes.
- The last verified `wallet.ent` is cached in `userData/saves/shop_ent.json` and verified with `pub` on every start, so owned skins work offline. A cache that fails verification or belongs to another SteamID is ignored.
- IPC handlers in `main.js`: `shop:info`, `shop:open`, `shop:buy`, `shop:unlock`.
- **Bridge API** for the game (`preload.js`, inside the existing `window.steamBridge`):

```js
steamBridge.shop = {
  info()          // -> Promise<{enabled, owned:[skin ids], gems}>  offline, from the verified cache; enabled=false without Steam or shop.json url
  open(lang)      // -> Promise<{ok:true, store, wallet, currency, canBuy} | {ok:false, error}>   signs in (auth ticket -> /v1/session)
  buy(packId)     // -> Promise<{ok:true, wallet} | {ok:false, error}>   error 'canceled' if the player closed the Steam overlay without paying
  unlock(skinId)  // -> Promise<{ok:true, wallet} | {ok:false, error}>
}
```

  `error` is one of `off`, `nosteam`, `offline`, `auth`, `canceled`, `timeout`, `gems`, `locked`, `steam`, `bad`, `busy` (a purchase is already running, or the player has too many unfinished orders). The game adds `slow` for its own time limit on open/unlock.

```js
  cancel()        // -> Promise<{ok:true}>  ends the running purchase wait; buy() then asks /v1/status once: done -> {ok:true, wallet}, else 'canceled'. The order is never canceled on the server.
  onUpdate(cb)    // cb({enabled, owned, gems}) when a newer verified wallet arrives outside a game call
```

- Background refresh: once the game window has loaded, and only if Steam is up, shop.json is valid and a verified cache for this SteamID exists, the app signs in once (`/v1/session`, `GET /v1/wallet`), stores the newer entitlement and calls `onUpdate`, so a refund or charge-back reaches the game. Sign-ins run one at a time (the server keeps one session per SteamID).
- A late authorized overlay answer for an order whose wait already ended is confirmed in the background and reported through `onUpdate`.
- The game window blocks every navigation, and the shop IPC answers only the top frame of the game window showing `game/index.html`.

- No overlay answer within 10 minutes: the client asks `/v1/status` once (`done` → ok, `canceled` → `canceled`, else `timeout`) and never cancels the order, so the server's sweep can still credit it.
- After the player approved, `/v1/confirm` is retried 3 times (1 s, 3 s, 8 s) on network errors, 5xx and 429; if it still fails the result is `offline` or `steam` and the order stays pending for the sweep.
- `createShop` also takes test-only options: `testHttp` (allows plain http to 127.0.0.1/localhost), `timing` and `platform`; `fetchImpl` replaces the pinned transport and is used only by tests (main.js never passes it).

## 3. Game (`game/index.html`)

- Paid skins in the Lab under their own heading "Gem Suits" (Indonesian "Kostum Gem", Spanish "Trajes de gema", Chinese "宝石套装"; not "Steam Suits", which uses Valve's trademark) after Costumes (the Costumes heading says "looks only"): name, colour preview, the tag "Looks only" ("Looks only · light trail" for the exclusive costumes; `fxTag()`), and either "Owned"/"Wear" or the gem price. Unowned paid skin: if the player has enough gems, ask (`ask()`, Cancel default) "Unlock Aurora Suit for 500 gems?" then `shop.unlock`; otherwise open the Top up screen.
- **Top up screen**: gem balance, the 2 packs (gems and the real price formatted with `Intl.NumberFormat` from `amount/100` and `currency`), a Buy button each, a line saying purchases go through Steam and that the shop server keeps the SteamID, gems and skins, and a status line while the Steam overlay is open ("Finish the purchase in the Steam overlay"). Results (success with the new balance, canceled, or an error message) show in a message line inside the screen, because the HUD toast is hidden there. Unlocking a paid suit does not count for the costume achievement, so no achievement can be bought.
- Without `steamBridge.shop`, with `info().enabled===false`, in the demo (`DEMO`) or on the web: no Top up button; paid skins show "Steam version" and cannot be worn.
- **Gem Shop on the main menu** (every build, next to Rift Lab, focus key `data-tu="menu"`): with the shop on it opens the real Top up screen; with the shop off (web, demo, app with the shop off) it opens a **preview** of the same screen (`openGemShop()`, `openPreview()`, `renderPreview()`): the 2 packs from the built-in `SHOP_PV` (same as `server/catalog.json`, in USD), the 9 gem suits with colours and the Looks only tag (Looks only · light trail for the three 400-gem costumes), one line saying where gems are sold (web/demo: "Gems are sold in the Steam version of Burrowlight."; app: "not available right now" or "Steam is not running") and one "Get it on Steam" button (`LINKS.steam` through `openLink()`, disabled as "Coming soon to Steam" while the link is empty). The preview has no Buy button and no balance and never calls the bridge. Close/Escape/B return to the menu (or the Lab) with the focus on the button that opened it.
- The owned list comes only from `steamBridge.shop.info()`/wallet results, never from `META` (so editing local saves cannot unlock paid skins). `META.sel.skin` may hold a paid skin id; if it is not owned, the game shows Classic.
- Bonus (until v1.8.2): `skinFx(k)` returned `1 + fx[k]` for the worn, owned paid skin. No skin has `fx` now, so `skinV()` is 0 and `skinFx()` is only the hero bonus; the save logic below is kept so old saves come back to the base.
- Top up counts only suits not owned yet and the current balance; when nothing is left to buy it disables Buy and the Lab hides the Top up button. A Cancel button shows while a purchase waits. Inside the app with the shop off, the Lab says the shop is not available (or that Steam is not running), not "Steam version only".
- Saves store max health and Core max health WITHOUT the suit bonus (`skb` saved as 0), and `skinFix()` adds it back after loading, so an older build loading the save never stacks it. Since v1.8.2 the wanted bonus is always 0, so `skinFix()` removes any amount an older save recorded in `skb`.
- Every string in `L.en`, `L.id`, `L.es`, `L.zh`; gamepad focus keys (`PADK`) for the new buttons, `.sheet` for the new screen; check 844×390 touch layout.
- Tests: `tests/shop.py` drives the UI with a fake `steamBridge.shop` (open the page with `?debug` so `__DH` stays available).

## Setup for launch (ALFA)

1. Create the app in Steamworks and set the real App ID.
2. Steamworks > Users & Permissions > Manage Groups: create a group with a Web API key that has the Microtransactions permission; restrict it to the VPS IP.
3. On the VPS: `bash deploy/shop.sh` (installs Node if needed, the service, a self-signed certificate and the signing key), then put `STEAM_KEY` and `STEAM_APPID` in `/etc/burrowlight-shop.env` and restart. The script prints the `fingerprint` and `pub` values for `shop.json`.
4. Test with `SHOP_SANDBOX=1` (sandbox data folder) (no money moves), then for live use a NEW `SHOP_DATA` folder with `SHOP_SANDBOX=0`, re-run `deploy/shop.sh`, and put the newly printed shop.json (new `pub`) into the release build before Valve's review; Valve's reviewers make a real purchase.
5. Store page: tick "In-App Purchases" and mention the gems and that paid skins are cosmetic only in the description. Decide the refund policy for unused gems (recommended: 14 days).
6. Write a privacy policy (what the shop server keeps: SteamID, gems, suits, purchase history; how to ask for deletion) and link it on the store page. Check Indonesian registration duties (PSE, game rating) with an advisor.
7. Test a purchase on a real Steam Deck (Game Mode and Desktop Mode) and do one sandbox refund to confirm the claw-back.

## Bundles (v1.6.1, approved by ALFA)

Bundles are bought with real money like gem packs (same `/v1/buy {pack}` with the bundle id) and are Steam items 4-7. They are in `server/catalog.json` under `bundles: [{id, itemid, gems, skins:[ids], once?, description, prices:{USD, IDR, EUR}}]`.

| Id | Item | Contents | USD | IDR | EUR |
|---|---|---|---|---|---|
| `starter` | 4 | 500 gems, once per account | 2.99 | 27.999 | 2.99 |
| `fighter` | 5 | Aurora + Circuit + Bastion | 12.49 | 112.999 | 12.49 |
| `explorer` | 6 | Quartz + Comet + Aegis | 12.49 | 112.999 | 12.49 |
| `complete` | 7 | the 6 original Gem Suits + the exclusive **Prism Suit** (not the v1.8.2 costumes) | 22.99 | 206.999 | 22.99 |

- On credit the server adds the bundle's gems and its suits. A suit the player already owns is paid back as its gem price (500), so nothing in a bundle is wasted. The Prism Suit has no gem price: it comes only with the Complete Bundle (`/v1/unlock prism` gives `skin`); owning it already is paid back as nothing.
- `/v1/buy` refuses `starter` when the player already has a done order for it (error `once`), and refuses a bundle whose suits are all owned (error `owned`). Before FinalizeTxn the server checks the once rule again: a second Starter whose payment was approved while another one is done or being finalized is canceled and never finalized, so no money moves for it.
- `store.bundles` = `[{id, gems, skins, amount, currency, once, bought}]` (`bought` true for a starter the player already used). Errors `once` and `owned` are added to the client and bridge error lists.
- Refunds take back the order's gems and every suit the order granted (not suits the player already had), then the usual negative-balance rule.
- The game shows bundles at the top of the Top up screen (and in the web preview with the same fallback prices): the suits' character previews, "Save N%" computed against the cheapest mix of gem packs that buys the same gems (500 per suit; e.g. Complete vs 3 x 1000-gem packs, Fighter vs 1000 + 500), falling back to USD 4.99 per suit when the store has no packs in that currency, a "Most popular" tag on Complete, and "Once per account" on Starter (hidden after it is bought). No timers, no loot boxes. `SKINS` gets a `prism` entry (`bundle:'complete'`, no `fx`, no `gem`).
