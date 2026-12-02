// Bridges the game page to Steam and to on-disk saves.
const { contextBridge, ipcRenderer } = require('electron');

// 1) Restore saved progress into localStorage before the game boots.
try {
  const data = ipcRenderer.sendSync('store:load') || {};
  for (const [k, v] of Object.entries(data)) if (k.startsWith('deephold_')) localStorage.setItem(k, v);
} catch (e) { /* first launch */ }

// 2) Mirror all deephold_* keys to disk (Steam Auto-Cloud syncs that folder).
function flush() {
  const out = {};
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    if (k && k.startsWith('deephold_')) out[k] = localStorage.getItem(k);
  }
  ipcRenderer.send('store:save', out);
}
setInterval(flush, 10000);
window.addEventListener('beforeunload', flush);

// 3) The game calls window.steamBridge.achieve(id) whenever an achievement unlocks.
contextBridge.exposeInMainWorld('steamBridge', {
  achieve: (id) => ipcRenderer.invoke('steam:achieve', id),
  isSteam: () => ipcRenderer.sendSync('steam:ok')
});
