// Burrowlight — Electron shell for Steam.
// Loads game/index.html, connects Steam achievements, and mirrors saves to a file
// so Steam Auto-Cloud can sync them.
const { app, BrowserWindow, ipcMain, Menu, shell } = require('electron');
const path = require('path');
const fs = require('fs');
const { fileURLToPath } = require('url');

// Automated tests point userData at a throwaway folder so they never touch real saves.
if (process.env.DEEPHOLD_USER_DATA) app.setPath('userData', path.resolve(process.env.DEEPHOLD_USER_DATA));
else {
  // The game was called DEEPHOLD before. Its saves lived in <appData>/DEEPHOLD; bring them over once.
  try {
    const now = app.getPath('userData'), old = path.join(app.getPath('appData'), 'DEEPHOLD');
    if (path.resolve(now) !== path.resolve(old)) {
      for (const f of [path.join('saves', 'deephold.json'), 'window.json']) {
        const from = path.join(old, f), to = path.join(now, f);
        if (fs.existsSync(from) && !fs.existsSync(to)) { fs.mkdirSync(path.dirname(to), { recursive: true }); fs.copyFileSync(from, to); }
      }
    }
  } catch (err) { console.warn('[saves] could not copy saves from the old DEEPHOLD folder:', err.message); }
}
// Only one copy of the game may run: two copies would overwrite each other's saves.
// Starting it a second time brings the open window to the front instead.
const FIRST = app.requestSingleInstanceLock();
if (!FIRST) app.quit();
app.on('second-instance', () => {
  const w = BrowserWindow.getAllWindows()[0];
  if (w) { if (w.isMinimized()) w.restore(); w.focus(); }
});

// The test hook window.__DH is exposed in dev runs (`npm start`) and with the --dh-debug launch option.
// Packaged builds hide it by default.
const DEBUG = !app.isPackaged || process.argv.includes('--dh-debug');
// Demo build: launch with --demo (set it as the launch option of the Steam demo app). The game then stops after 3 nights.
const DEMO = process.argv.includes('--demo');

let steam = null;
try {
  // Uses steam_appid.txt during development. When launched from the Steam client the App ID comes from Steam.
  steam = require('steamworks.js').init();
} catch (err) {
  console.warn('[steam] not available, running without Steam:', err.message);
}

// Steam Deck: Steam says so (steamworks.js utils), and Steam also sets SteamDeck=1 for games it starts on the Deck.
// On the Deck the window starts fullscreen (unless the player turned that off there) and the game shows controller buttons.
let IS_DECK = process.env.SteamDeck === '1';
try { if (steam && steam.utils && steam.utils.isSteamRunningOnSteamDeck()) IS_DECK = true; } catch {}

// ---------- Saves (userData/saves/deephold.json, synced by Steam Auto-Cloud) ----------
const saveFile = () => path.join(app.getPath('userData'), 'saves', 'deephold.json');
let lastWritten = null;
function writeSaves(data) {
  const json = JSON.stringify(data || {});
  if (json === lastWritten) return true;
  const file = saveFile(), tmp = file + '.tmp';
  try {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    // Write to a temp file, then rename, so a crash mid-write never leaves a half-written save.
    fs.writeFileSync(tmp, json);
    try { fs.renameSync(tmp, file); } catch { fs.writeFileSync(file, json); try { fs.unlinkSync(tmp); } catch {} }
    lastWritten = json;
    return true;
  } catch (err) { console.error('[save] failed', err); return false; }
}
ipcMain.on('store:load', (e) => {
  // null = no readable save file (first launch, or a damaged file): the page then keeps what it has.
  try { const json = fs.readFileSync(saveFile(), 'utf8'), data = JSON.parse(json); e.returnValue = data && typeof data === 'object' ? data : null; lastWritten = json; }
  catch { e.returnValue = null; }
});
ipcMain.on('store:save', (_e, data) => { writeSaves(data); });
// Synchronous variant for the final flush on quit, so the last seconds of progress are not lost.
ipcMain.on('store:saveSync', (e, data) => { e.returnValue = writeSaves(data); });

// ---------- Error log (userData/logs/errors.log) ----------
// Nothing is sent anywhere. The player can attach this file, or use "Copy error report" in Settings.
const logFile = () => path.join(app.getPath('userData'), 'logs', 'errors.log');
function logError(text) {
  try {
    const f = logFile();
    fs.mkdirSync(path.dirname(f), { recursive: true });
    try { if (fs.statSync(f).size > 512 * 1024) fs.renameSync(f, f + '.old'); } catch {}
    fs.appendFileSync(f, `[${new Date().toISOString()}] v${app.getVersion()} ${String(text).slice(0, 4000)}\n`);
  } catch {}
}
ipcMain.on('log:error', (_e, text) => logError('game: ' + text));
process.on('uncaughtException', (err) => { console.error(err); logError('main: ' + (err && err.stack || err)); });
app.on('render-process-gone', (_e, _wc, details) => logError('renderer gone: ' + (details && details.reason)));
ipcMain.on('app:quit', () => app.quit());

// ---------- Steam ----------
ipcMain.on('steam:ok', (e) => { e.returnValue = !!steam; });
ipcMain.handle('steam:achieve', (_e, id) => {
  if (!steam) return false;
  try { return steam.achievement.activate(id); } catch { return false; }
});

ipcMain.on('steam:deck', (e) => { e.returnValue = IS_DECK; });
// Text fields with a controller (the world code): Steam's on-screen keyboard. Answers the entered text, or null when the
// player cancelled or Steam could not show it (no Steam, not in Big Picture / on the Deck). When the full-screen keyboard
// could not open at all (an instant null), the floating keyboard is tried over the field (rect in physical pixels: the
// renderer multiplies by devicePixelRatio, which already holds the display scale and the page zoom); it types into the focused field itself and stays open after it is shown, so the answer is
// { floating: true } (the game keeps its pad input off until the field loses focus). A keyboard that never answers frees the
// call after TEXT_WAIT ms, so the keyboard can be opened again.
let textBusy = false;
const TEXT_WAIT = 5 * 60 * 1000;
const textWait = (p) => { let t; return Promise.race([p, new Promise((res) => { t = setTimeout(() => res(undefined), TEXT_WAIT); })]).finally(() => clearTimeout(t)); };
ipcMain.handle('steam:textInput', async (e, arg) => {
  if (gameWin && e.sender !== gameWin.webContents) return null;
  if (!steam || !steam.utils || textBusy || !arg || typeof arg !== 'object') return null;
  const desc = String(arg.desc || '').slice(0, 100), max = Math.max(1, Math.min(200, Number(arg.max) | 0 || 32)), text = String(arg.text || '').slice(0, max);
  textBusy = true;
  try {
    const t0 = Date.now();
    let v = null;
    try { v = await textWait(steam.utils.showGamepadTextInput(0, 0, desc, max, text)); } catch { v = null; }
    if (typeof v === 'string') return v.slice(0, max);
    const r = arg.rect;
    if (v === null && Date.now() - t0 < 250 && r && [r.x, r.y, r.w, r.h].every(Number.isFinite)) {
      let shown = false;
      try { shown = (await textWait(steam.utils.showFloatingGamepadTextInput(0, Math.round(r.x), Math.round(r.y), Math.round(r.w), Math.round(r.h)))) === true; } catch {}
      if (shown) return { floating: true };
    }
    return null;
  } finally { textBusy = false; }
});

// Store links (the demo's Wishlist on Steam button): a store.steampowered.com/app/<id>/ link opens in the Steam overlay
// (Steam shows the store in the Steam client when the player turned the overlay off). Without Steam, or for any other
// https link, it opens in the player's browser. Only the game window may ask; anything that is not https is refused.
ipcMain.handle('link:store', (e, url) => {
  if (gameWin && e.sender !== gameWin.webContents) return false;
  const u = String(url || '');
  if (!/^https:\/\/[^\s]+$/.test(u) || u.length > 500) return false;
  const m = /^https:\/\/store\.steampowered\.com\/app\/(\d+)/.exec(u);
  if (steam && m) { try { steam.overlay.activateToStore(Number(m[1]), 0); return true; } catch (err) { logError('store link: ' + err.message); } }
  shell.openExternal(u);
  return true;
});

// ---------- Gems shop (v1.6, docs/SHOP.md) ----------
// shop.json next to main.js (inside the app when packaged) holds the shop server's address, its pinned TLS
// certificate and the key that signs entitlements. A missing or invalid file, or an empty url, turns the shop off.
// All network and Steam work happens here (shop_client.js); the game page only gets results.
let gameWin = null;   // the game window (createWindow); the shop answers only its page
function readShopConfig() {
  try { const c = JSON.parse(fs.readFileSync(path.join(__dirname, 'shop.json'), 'utf8')); return c && typeof c === 'object' ? c : null; }
  catch (err) { if (err.code !== 'ENOENT') logError('shop: shop.json is not readable: ' + err.message); return null; }
}
let shop = null;
try {
  shop = require('./shop_client').createShop({
    steam, config: readShopConfig(), userData: app.getPath('userData'),
    openExternal: (url) => shell.openExternal(url),
    log: (text) => logError('shop: ' + text)   // shop_client never puts tokens or tickets in these lines
  });
} catch (err) { logError('shop: could not start: ' + (err && err.message)); }
const SHOP_ID = /^[a-z0-9]{1,32}$/, SHOP_LANGS = ['en', 'id', 'es', 'zh'];
const shopNone = () => ({ enabled: false, owned: [], gems: 0 });
const GAME_FILE = path.join(__dirname, 'game', 'index.html');
const samePath = (a, b) => (process.platform === 'win32' || process.platform === 'darwin' ? a.toLowerCase() === b.toLowerCase() : a === b);
// The caller must be the top frame of the game window, showing game/index.html (any other page that ends up in
// the window gets no shop answers).
function isGameUrl(u) {
  try {
    const x = new URL(String(u));
    return x.protocol === 'file:' && samePath(path.resolve(fileURLToPath(x)), path.resolve(GAME_FILE));
  } catch { return false; }
}
function fromGame(e) {
  if (!gameWin || gameWin.isDestroyed() || e.sender !== gameWin.webContents) return false;
  const f = e.senderFrame, top = gameWin.webContents.mainFrame;
  return !!(f && top && f.processId === top.processId && f.routingId === top.routingId && isGameUrl(f.url));
}
// Each handler checks the caller and its argument, and always answers ({ok:false, error} instead of throwing).
function shopHandle(name, argOk, run) {
  const none = () => (name === 'info' ? shopNone() : name === 'cancel' ? { ok: true } : { ok: false, error: 'off' });
  ipcMain.handle('shop:' + name, async (e, arg) => {
    if (!fromGame(e)) return name === 'info' ? shopNone() : { ok: false, error: 'bad' };
    if (!argOk(arg)) return { ok: false, error: 'bad' };
    if (!shop) return none();
    try { return await run(arg); }
    catch (err) { logError('shop: ' + name + ' failed: ' + (err && err.message)); return name === 'info' ? shopNone() : { ok: false, error: 'bad' }; }
  });
}
shopHandle('info', () => true, () => shop.info());
shopHandle('open', (lang) => typeof lang === 'string' && SHOP_LANGS.includes(lang), (lang) => shop.open(lang));
shopHandle('buy', (id) => typeof id === 'string' && SHOP_ID.test(id), (id) => shop.buy(id));
shopHandle('unlock', (id) => typeof id === 'string' && SHOP_ID.test(id), (id) => shop.unlock(id));
shopHandle('cancel', (arg) => arg === undefined || arg === null, () => shop.cancel());
// A newer verified wallet outside a game call (the background refresh, a late purchase answer) -> the game page.
if (shop) shop.onUpdate((info) => { try { if (gameWin && !gameWin.isDestroyed()) gameWin.webContents.send('shop:update', info); } catch {} });
app.on('will-quit', () => { try { if (shop) shop.dispose(); } catch {} });

// ---------- Online co-op (docs/NETCOOP.md) ----------
// A friends-only Steam lobby of 2 and Steam P2P packets: Valve's relay carries everything, nothing goes to our servers.
// The host creates the lobby (lobby data v = game version) and opens Steam's invite dialog; the guest joins from the
// invite, from "Join Game" in the Steam overlay (GameLobbyJoinRequested) or from a +connect_lobby <id> launch option.
// Packets are read every 8 ms while a lobby is open and only those from the other player are passed on, in batches.
// Without Steam every call answers { ok: false, error: 'nosteam' }. Steam ids cross IPC as strings.
const NET_MAX_U = 1200, NET_MAX_R = 1024 * 1024;
const NETCB = { LobbyChatUpdate: 5, P2PSessionRequest: 6, P2PSessionConnectFail: 7, GameLobbyJoinRequested: 8 };
let netLobby = null, netPeer = null, netPoll = null, netHost = false, netGen = 0;
// P2P session requests from users who are not lobby members yet (the guest can send before our member list has it)
const netAsk = new Set();
const netArg = (argv) => { const a = Array.isArray(argv) ? argv : [], i = a.indexOf('+connect_lobby'), id = i >= 0 ? String(a[i + 1] || '') : ''; return /^\d{1,20}$/.test(id) ? id : null; };
let netPending = netArg(process.argv);
const netOk = () => !!(steam && steam.matchmaking && steam.networking);
const netNo = () => ({ ok: false, error: 'nosteam' });
const netSid = (p) => { try { return p && typeof p.steamId64 === 'bigint' ? p.steamId64 : null; } catch { return null; } };
const netMe = () => { try { return netSid(steam.localplayer.getSteamId()); } catch { return null; } };
function netMember(id) { try { return !!netLobby && netLobby.getMembers().some((m) => netSid(m) === id); } catch { return false; } }
function netOwner() { try { return netLobby ? netSid(netLobby.getOwner()) : null; } catch { return null; } }
// a join request: a loaded game gets it at once (net:joinReq); only a game that is still loading reads it later (net:pending),
// so an old request never auto-joins after a reload
function netReq(id) { let live = false; try { live = !!gameWin && !gameWin.isDestroyed() && !gameWin.webContents.isLoading(); } catch {} if (live) { netPending = null; netToGame('net:joinReq', id); } else netPending = id; }
function netToGame(ch, v) { try { if (gameWin && !gameWin.isDestroyed()) gameWin.webContents.send(ch, v); } catch {} }
function netRead() {
  if (!netOk()) return;
  const out = [];
  try {
    let n, guard = 0;
    while ((n = steam.networking.isP2PPacketAvailable()) > 0 && guard++ < 1024) {
      const p = steam.networking.readP2PPacket(n), from = netSid(p && p.steamId);
      if (from === null) continue;
      if (netPeer === null && netHost && netMember(from) && from !== netMe()) netPeer = from;
      if (from === netPeer && p.data) out.push({ d: new Uint8Array(p.data) });
    }
  } catch (err) { logError('net: read failed: ' + (err && err.message)); }
  if (out.length) netToGame('net:msg', out);
}
function netStart() { if (!netPoll) netPoll = setInterval(netRead, 8); }
function netLeave() {
  netGen++; netAsk.clear();
  if (netPoll) { clearInterval(netPoll); netPoll = null; }
  try { if (netLobby) netLobby.leave(); } catch {}
  netLobby = null; netPeer = null; netHost = false;
}
if (steam && steam.callback) {
  const on = (k, fn) => { try { steam.callback.register(NETCB[k], (v) => { try { fn(v || {}); } catch (err) { logError('net: ' + k + ': ' + (err && err.message)); } }); } catch {} };
  // only lobby members may open a P2P session with us
  on('P2PSessionRequest', (v) => { if (netLobby && netMember(v.remote)) { steam.networking.acceptP2PSession(v.remote); if (netHost && netPeer === null) netPeer = v.remote; } else if (netLobby && netHost && typeof v.remote === 'bigint' && netAsk.size < 16) netAsk.add(v.remote); });
  on('LobbyChatUpdate', (v) => {
    if (!netLobby || v.lobby !== netLobby.id) return;
    const who = v.user_changed, st = v.member_state_change;
    if (st === 0 || st === 'Entered') { if (netHost && who !== netMe()) { netPeer = who; try { steam.networking.acceptP2PSession(who); } catch {} netAsk.delete(who); netToGame('net:peer', { t: 'entered' }); } }
    else if (who === netPeer || who === netOwner()) { const owner = !netHost; if (who === netPeer && netHost) netPeer = null; netToGame('net:peer', { t: 'left', owner }); }
  });
  on('P2PSessionConnectFail', (v) => { if (netPeer !== null && v.remote === netPeer) netToGame('net:peer', { t: 'fail', owner: !netHost }); });
  on('GameLobbyJoinRequested', (v) => { const id = String(v.lobby_steam_id || ''); if (/^\d{1,20}$/.test(id)) { netReq(id); } });
}
app.on('second-instance', (_e, argv) => { const id = netArg(argv); if (id) netReq(id); });
ipcMain.on('net:ok', (e) => { e.returnValue = fromGame(e) && netOk(); });
ipcMain.on('net:name', (e) => { let n = ''; try { if (fromGame(e) && steam) n = String(steam.localplayer.getName() || '').slice(0, 32); } catch {} e.returnValue = n; });
ipcMain.handle('net:host', async (e, v) => {
  if (!fromGame(e)) return { ok: false, error: 'bad' };
  if (!netOk()) return netNo();
  netLeave();
  const gen = netGen;
  try {
    const lob = await steam.matchmaking.createLobby(1 /* FriendsOnly */, 2);
    // the game left (or asked again) while Steam was creating the lobby: close it, never poll it
    if (gen !== netGen) { try { lob.leave(); } catch {} return { ok: false, error: 'stale' }; }
    netLobby = lob; netHost = true;
    try { netLobby.setData('v', String(v || '').slice(0, 16)); } catch {}
    netStart();
    return { ok: true, id: String(netLobby.id) };
  } catch (err) { logError('net: host failed: ' + (err && err.message)); netLeave(); return { ok: false, error: 'fail' }; }
});
ipcMain.handle('net:invite', (e) => {
  if (!fromGame(e)) return { ok: false, error: 'bad' };
  if (!netOk()) return netNo();
  if (!netLobby || !netHost) return { ok: false, error: 'nolobby' };
  try { netLobby.openInviteDialog(); return { ok: true }; } catch { return { ok: false, error: 'fail' }; }
});
ipcMain.handle('net:join', async (e, id) => {
  if (!fromGame(e)) return { ok: false, error: 'bad' };
  if (typeof id !== 'string' || !/^\d{1,20}$/.test(id)) return { ok: false, error: 'bad' };
  if (!netOk()) return netNo();
  netLeave(); netPending = null;
  const gen = netGen;
  try {
    const lob = await steam.matchmaking.joinLobby(BigInt(id));
    if (gen !== netGen) { try { lob.leave(); } catch {} return { ok: false, error: 'stale' }; }
    netLobby = lob; netHost = false;
    netPeer = netOwner();
    if (netPeer === null || netPeer === netMe()) { netLeave(); return { ok: false, error: 'fail' }; }
    steam.networking.acceptP2PSession(netPeer);
    netStart();
    let v = ''; try { v = String(netLobby.getData('v') || ''); } catch {}
    return { ok: true, v };
  } catch (err) { logError('net: join failed: ' + (err && err.message)); netLeave(); return { ok: false, error: 'fail' }; }
});
ipcMain.handle('net:leave', (e) => { if (!fromGame(e)) return { ok: false, error: 'bad' }; if (!netOk()) return netNo(); netLeave(); return { ok: true }; });
ipcMain.handle('net:pending', (e) => { if (!fromGame(e)) return null; const id = netPending; netPending = null; return netOk() ? id : null; });
ipcMain.on('net:send', (e, data, rel) => {
  if (!netOk() || netPeer === null || !fromGame(e)) return;
  if (!(data instanceof Uint8Array) || !data.length) return;
  if (data.length > (rel ? NET_MAX_R : NET_MAX_U)) { logError('net: dropped a ' + (rel ? 'reliable' : 'unreliable') + ' message of ' + data.length + ' bytes'); return; }
  try { steam.networking.sendP2PPacket(netPeer, rel ? 2 /* Reliable */ : 1 /* UnreliableNoDelay */, Buffer.from(data.buffer, data.byteOffset, data.byteLength)); } catch (err) { logError('net: send failed: ' + (err && err.message)); }
});
app.on('will-quit', () => { try { netLeave(); } catch {} });

// ---------- Fullscreen (shared by F11, Alt+Enter and the in-game Settings toggle) ----------
// Remembered per machine in userData/window.json (outside saves/, so Steam Cloud does not
// carry a desktop's fullscreen choice over to a Steam Deck or the other way round).
const winStateFile = () => path.join(app.getPath('userData'), 'window.json');
function readWinState() { try { return JSON.parse(fs.readFileSync(winStateFile(), 'utf8')) || {}; } catch { return {}; } }
function writeWinState(st) { try { fs.writeFileSync(winStateFile(), JSON.stringify(st)); } catch {} }
const winOf = (e) => BrowserWindow.fromWebContents(e.sender);
ipcMain.on('win:isFullscreen', (e) => { const w = winOf(e); e.returnValue = !!(w && w.isFullScreen()); });
ipcMain.handle('win:setFullscreen', (e, on) => {
  const w = winOf(e);
  if (!w) return false;
  w.setFullScreen(!!on);
  return !!on;
});

function createWindow() {
  const st = readWinState();
  const win = new BrowserWindow({
    width: 1600, height: 900, minWidth: 960, minHeight: 600,
    // A saved choice wins; with none (first start on this machine) the Steam Deck starts fullscreen, other PCs windowed.
    fullscreen: typeof st.fullscreen === 'boolean' ? st.fullscreen : IS_DECK,
    backgroundColor: '#0a0d20', title: 'Burrowlight', autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true, nodeIntegration: false, backgroundThrottling: false,
      additionalArguments: DEMO ? ['--dh-demo'] : []
    }
  });
  gameWin = win;
  Menu.setApplicationMenu(null);
  win.loadFile(path.join(__dirname, 'game', 'index.html'), DEBUG ? { query: { debug: '1' } } : undefined);
  // Links (Steam page, Discord) open in the player's browser, never in a game window.
  win.webContents.setWindowOpenHandler(({ url }) => { if (/^https:\/\//.test(url)) shell.openExternal(url); return { action: 'deny' }; });
  // The game never navigates itself: a dropped file or a stray link must not replace it (and get the bridge).
  win.webContents.on('will-navigate', (ev) => ev.preventDefault());
  // Once the game has loaded: one background refresh of the gems wallet (only for a player who already has a
  // verified cache), so a refund or charge-back reaches the game (docs/SHOP.md).
  win.webContents.once('did-finish-load', () => { try { if (shop) shop.refresh(); } catch {} });
  // F11 or Alt+Enter toggles fullscreen
  win.webContents.on('before-input-event', (ev, input) => {
    if (input.type === 'keyDown' && (input.key === 'F11' || (input.alt && input.key === 'Enter'))) {
      win.setFullScreen(!win.isFullScreen());
      ev.preventDefault();
    }
  });
  const onFull = (on) => {
    writeWinState({ ...readWinState(), fullscreen: on });
    if (!win.isDestroyed()) win.webContents.send('win:fullscreen', on);
  };
  win.on('enter-full-screen', () => onFull(true));
  win.on('leave-full-screen', () => onFull(false));
}

app.whenReady().then(() => { if (FIRST) createWindow(); });
app.on('window-all-closed', () => app.quit());

// Must be called at the end of main.js (steamworks.js README)
try { require('steamworks.js').electronEnableSteamOverlay(); } catch {}
