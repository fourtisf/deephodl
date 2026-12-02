// Bridges the game page to Steam, to on-disk saves, to the window (fullscreen, quit) and to the error log.
const { contextBridge, ipcRenderer } = require('electron');

// 1) Restore saved progress into localStorage before the game boots.
try {
  const data = ipcRenderer.sendSync('store:load') || {};
  for (const [k, v] of Object.entries(data)) if (k.startsWith('deephold_')) localStorage.setItem(k, v);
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
  demo: process.argv.includes('--dh-demo'),
  logError: (text) => ipcRenderer.send('log:error', String(text).slice(0, 4000))
});
