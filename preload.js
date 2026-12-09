// Bridges the game page to Steam, to on-disk saves, to the window (fullscreen, quit) and to the error log.
const { contextBridge, ipcRenderer } = require('electron');

// 1) Restore saved progress into localStorage before the game boots.
//    The file is the master copy (Steam Cloud may have replaced it with the one from another PC or a Steam Deck),
//    so a save that is gone from the file (a finished game) is removed here too instead of coming back.
try {
  const data = ipcRenderer.sendSync('store:load');
  if (data && typeof data === 'object') {
    for (const [k, v] of Object.entries(data)) if (k.startsWith('deephold_') && typeof v === 'string') localStorage.setItem(k, v);
    const stale = [];
    for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (k && k.startsWith('deephold_') && !(k in data)) stale.push(k); }
    stale.forEach((k) => localStorage.removeItem(k));
  }
} catch (e) { /* first launch */ }

// 2) Mirror all deephold_* keys to disk (Steam Auto-Cloud syncs that folder).
function collect() {
  const out = {};
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    if (k && k.startsWith('deephold_')) out[k] = localStorage.getItem(k);
  }
  return out;
}
setInterval(() => ipcRenderer.send('store:save', collect()), 10000);
// Synchronous on quit: an async message can be dropped while the app is shutting down.
window.addEventListener('beforeunload', () => { try { ipcRenderer.sendSync('store:saveSync', collect()); } catch (e) {} });

// Gems shop updates from main.js (background refresh, late purchase answer). Listened to from the start, so an
// update that arrives before the game calls onUpdate() is handed over when it does.
let shopLast = null;
const shopCbs = [];
ipcRenderer.on('shop:update', (_e, info) => {
  if (!info || typeof info !== 'object') return;
  shopLast = { enabled: info.enabled === true, owned: Array.isArray(info.owned) ? info.owned.filter((x) => typeof x === 'string') : [], gems: Number.isSafeInteger(info.gems) ? info.gems : 0 };
  for (const cb of shopCbs) { try { cb({ ...shopLast, owned: shopLast.owned.slice() }); } catch (e) {} }
});

// Online co-op (docs/NETCOOP.md): Steam lobby and P2P messages from main.js. Callbacks registered late still get a join
// request that came first. Without Steam, available() is false and every call answers { ok: false, error: 'nosteam' }.
const netOk = (() => { try { return ipcRenderer.sendSync('net:ok') === true; } catch (e) { return false; } })();
const netCbs = { msg: [], peer: [], join: [] };
let netJoinLast = null;
ipcRenderer.on('net:msg', (_e, list) => { if (!Array.isArray(list)) return; for (const cb of netCbs.msg) { try { cb(list); } catch (e) {} } });
ipcRenderer.on('net:peer', (_e, ev) => { if (!ev || typeof ev !== 'object') return; const v = { t: String(ev.t || ''), owner: ev.owner === true }; for (const cb of netCbs.peer) { try { cb(v); } catch (e) {} } });
ipcRenderer.on('net:joinReq', (_e, id) => { const s = String(id || ''); if (!/^\d{1,20}$/.test(s)) return; if (!netCbs.join.length) { netJoinLast = s; return; } for (const cb of netCbs.join) { try { cb(s); } catch (e) {} } });
const netNone = () => Promise.resolve({ ok: false, error: 'nosteam' });

// 3) The game calls window.steamBridge.achieve(id) whenever an achievement unlocks.
//    Fullscreen goes through Electron's win.setFullScreen so it works in the packaged app.
contextBridge.exposeInMainWorld('steamBridge', {
  achieve: (id) => ipcRenderer.invoke('steam:achieve', id),
  isSteam: () => ipcRenderer.sendSync('steam:ok'),
  isFullscreen: () => ipcRenderer.sendSync('win:isFullscreen'),
  setFullscreen: (on) => ipcRenderer.invoke('win:setFullscreen', !!on),
  onFullscreen: (cb) => { ipcRenderer.on('win:fullscreen', (_e, on) => { try { cb(!!on); } catch (e) {} }); },
  // The game calls flush() right after it saves (pause, leaving, quitting), so the file never lags behind.
  flush: () => { try { return ipcRenderer.sendSync('store:saveSync', collect()); } catch (e) { return false; } },
  quit: () => ipcRenderer.send('app:quit'),
  // Wishlist on Steam: a store page link opens in the Steam overlay; any other https link opens in the browser.
  openStore: (url) => ipcRenderer.invoke('link:store', String(url || '')),
  demo: process.argv.includes('--dh-demo'),
  // Steam Deck (main.js IS_DECK): the game then starts with controller button labels.
  isDeck: () => { try { return ipcRenderer.sendSync('steam:deck') === true; } catch (e) { return false; } },
  // Steam's on-screen keyboard for a text field: resolves with the entered text, or null (cancelled, or no Steam keyboard).
  // rect = the field in physical pixels {x,y,w,h}, for the floating keyboard when the full-screen one cannot open.
  textInput: (desc, max, text, rect) => ipcRenderer.invoke('steam:textInput', { desc: String(desc || ''), max: Number(max) || 32, text: String(text || ''), rect: rect && typeof rect === 'object' ? { x: +rect.x, y: +rect.y, w: +rect.w, h: +rect.h } : null }).catch(() => null),
  logError: (text) => ipcRenderer.send('log:error', String(text).slice(0, 4000)),
  // Online co-op: send(u8, reliable) answers false for a message it refuses (unreliable over 1200 bytes, reliable over 1 MB,
  // no Steam); onMsg(cb) gets batches of { d: Uint8Array } from the other player only.
  net: {
    available: () => netOk,
    host: (v) => (netOk ? ipcRenderer.invoke('net:host', String(v || '').slice(0, 16)) : netNone()),
    invite: () => (netOk ? ipcRenderer.invoke('net:invite') : netNone()),
    join: (id) => (netOk ? ipcRenderer.invoke('net:join', String(id || '')) : netNone()),
    leave: () => (netOk ? ipcRenderer.invoke('net:leave') : netNone()),
    send: (u8, rel) => {
      if (!netOk || !(u8 instanceof Uint8Array) || !u8.length || u8.length > (rel ? 1048576 : 1200)) return false;
      ipcRenderer.send('net:send', u8, !!rel); return true;
    },
    onMsg: (cb) => { if (typeof cb === 'function') netCbs.msg.push(cb); },
    onPeer: (cb) => { if (typeof cb === 'function') netCbs.peer.push(cb); },
    onJoinReq: (cb) => { if (typeof cb !== 'function') return; netCbs.join.push(cb); if (netJoinLast) { const s = netJoinLast; netJoinLast = null; try { cb(s); } catch (e) {} } },
    pending: () => (netOk ? ipcRenderer.invoke('net:pending') : Promise.resolve(null)),
    name: () => { if (!netOk) return ''; try { return String(ipcRenderer.sendSync('net:name') || ''); } catch (e) { return ''; } }
  },
  // Gems shop (v1.6, docs/SHOP.md). Steam and the shop server are reached from main.js; every call resolves
  // with a result ({enabled, owned, gems} for info, {ok:true, ...} or {ok:false, error} for the others).
  shop: {
    info: () => ipcRenderer.invoke('shop:info'),
    open: (lang) => ipcRenderer.invoke('shop:open', lang),
    buy: (packId) => ipcRenderer.invoke('shop:buy', packId),
    unlock: (skinId) => ipcRenderer.invoke('shop:unlock', skinId),
    // Ends the wait of a running purchase; buy() then answers (ok if it was paid after all, else 'canceled').
    cancel: () => ipcRenderer.invoke('shop:cancel'),
    // cb({enabled, owned, gems}) when a newer verified wallet arrives outside a game call.
    onUpdate: (cb) => {
      if (typeof cb !== 'function') return;
      shopCbs.push(cb);
      if (shopLast) { try { cb({ ...shopLast, owned: shopLast.owned.slice() }); } catch (e) {} }
    }
  }
});
