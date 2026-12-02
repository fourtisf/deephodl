// DEEPHOLD — Electron shell for Steam.
// Loads game/index.html, connects Steam achievements, and mirrors saves to a file
// so Steam Auto-Cloud can sync them.
const { app, BrowserWindow, ipcMain, Menu } = require('electron');
const path = require('path');
const fs = require('fs');

let steam = null;
try {
  // Uses steam_appid.txt during development. When launched from the Steam client the App ID comes from Steam.
  steam = require('steamworks.js').init();
} catch (err) {
  console.warn('[steam] not available, running without Steam:', err.message);
}

const saveFile = () => path.join(app.getPath('userData'), 'saves', 'deephold.json');

ipcMain.on('store:load', (e) => {
  try { e.returnValue = JSON.parse(fs.readFileSync(saveFile(), 'utf8')); }
  catch { e.returnValue = {}; }
});
ipcMain.on('store:save', (_e, data) => {
  try {
    fs.mkdirSync(path.dirname(saveFile()), { recursive: true });
    fs.writeFileSync(saveFile(), JSON.stringify(data));
  } catch (err) { console.error('[save] failed', err); }
});
ipcMain.on('steam:ok', (e) => { e.returnValue = !!steam; });
ipcMain.handle('steam:achieve', (_e, id) => {
  if (!steam) return false;
  try { return steam.achievement.activate(id); } catch { return false; }
});

function createWindow() {
  const win = new BrowserWindow({
    width: 1600, height: 900, minWidth: 960, minHeight: 600,
    backgroundColor: '#0a0d20', title: 'DEEPHOLD', autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true, nodeIntegration: false, backgroundThrottling: false
    }
  });
  Menu.setApplicationMenu(null);
  win.loadFile(path.join(__dirname, 'game', 'index.html'));
  // F11 or Alt+Enter toggles fullscreen
  win.webContents.on('before-input-event', (ev, input) => {
    if (input.type === 'keyDown' && (input.key === 'F11' || (input.alt && input.key === 'Enter'))) {
      win.setFullScreen(!win.isFullScreen());
      ev.preventDefault();
    }
  });
}

app.whenReady().then(createWindow);
app.on('window-all-closed', () => app.quit());

// Must be called at the end of main.js (steamworks.js README)
try { require('steamworks.js').electronEnableSteamOverlay(); } catch {}
