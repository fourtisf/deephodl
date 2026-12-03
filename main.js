// Burrowlight — Electron shell for Steam.
// Loads game/index.html, connects Steam achievements, and mirrors saves to a file
// so Steam Auto-Cloud can sync them.
const { app, BrowserWindow, ipcMain, Menu, shell } = require('electron');
const path = require('path');
const fs = require('fs');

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
    fullscreen: !!st.fullscreen,
    backgroundColor: '#0a0d20', title: 'Burrowlight', autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true, nodeIntegration: false, backgroundThrottling: false,
      additionalArguments: DEMO ? ['--dh-demo'] : []
    }
  });
  Menu.setApplicationMenu(null);
  win.loadFile(path.join(__dirname, 'game', 'index.html'), DEBUG ? { query: { debug: '1' } } : undefined);
  // Links (Steam page, Discord) open in the player's browser, never in a game window.
  win.webContents.setWindowOpenHandler(({ url }) => { if (/^https:\/\//.test(url)) shell.openExternal(url); return { action: 'deny' }; });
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
