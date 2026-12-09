// Electron shell test: the game loads in Electron, saves survive restarts (including a
// "fresh machine" restore from the Steam Cloud file, and a save deleted in the cloud file staying deleted), the Settings fullscreen toggle drives
// win.setFullScreen, the window.__DH test hook is hidden unless debugging, the Quit button
// closes the app, game errors are written to userData/logs/errors.log, and the gems shop bridge is there but off
// (no Steam, shop.json url empty), and the Steam Deck bridge (isDeck, textInput; a SteamDeck=1 start goes fullscreen).
//
//   npm run test:electron                          # dev run (electron .)
//   node tests/electron_app.js --exe <path-to-exe> # packaged build, __DH must be hidden
//   node tests/electron_app.js --exe <path> --dh-debug  # packaged build with the --dh-debug launch option
//
// Uses a throwaway userData folder (DEEPHOLD_USER_DATA), so real saves are never touched.
// On Linux without a display, run it under xvfb-run.
const { _electron } = require('playwright-core');
const fs = require('fs');
const os = require('os');
const path = require('path');

const root = path.resolve(__dirname, '..');
const argv = process.argv.slice(2);
const exeAt = argv.indexOf('--exe');
const exe = exeAt >= 0 ? path.resolve(argv[exeAt + 1]) : null;
const debugFlag = argv.includes('--dh-debug');
const expectHook = !exe || debugFlag;
const userData = fs.mkdtempSync(path.join(os.tmpdir(), 'deephold-test-'));
const sandboxArgs = process.platform === 'linux' && process.getuid && process.getuid() === 0 ? ['--no-sandbox'] : [];

const failures = [];
const errors = [];
function check(name, ok, detail) {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${detail !== undefined ? ' -> ' + JSON.stringify(detail) : ''}`);
  if (!ok) failures.push(name);
}

async function launch(label, opt = {}) {
  const args = [...(exe ? [] : [root]), ...sandboxArgs, ...(debugFlag ? ['--dh-debug'] : []), ...(opt.args || [])];
  const app = await _electron.launch({
    executablePath: exe || require('electron'),
    args,
    cwd: exe ? path.dirname(exe) : root,
    env: { ...process.env, SteamDeck: '', DEEPHOLD_USER_DATA: opt.userData || userData, ...(opt.env || {}) },
    timeout: 60000
  });
  const win = await app.firstWindow();
  win.on('pageerror', (e) => errors.push(`[${label}] PAGEERROR: ${e.message}`));
  win.on('console', (m) => { if (m.type() === 'error' && !m.text().includes('elec-err-test')) errors.push(`[${label}] CONSOLE: ${m.text()}`); });
  await win.waitForLoadState('load');
  await win.waitForTimeout(1000);
  return { app, win };
}
const isFull = (app) => app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].isFullScreen());
const hasClass = (win, sel, c) => win.$eval(sel, (el, c) => el.classList.contains(c), c);
const readFile = (f) => { try { return JSON.parse(fs.readFileSync(path.join(userData, f), 'utf8')); } catch { return null; } };

async function openSettings(win) { await win.click('#setBtn'); await win.waitForTimeout(300); }
async function closeSettings(win) { await win.click('#setClose'); await win.waitForTimeout(200); }

(async () => {
  console.log(`mode: ${exe ? 'packaged ' + exe : 'dev (electron .)'}${debugFlag ? ' --dh-debug' : ''}`);
  console.log(`userData: ${userData}`);

  // ---------- Run 1: fresh install ----------
  let { app, win } = await launch('run1');
  check('title', /Burrowlight/.test(await win.title()), await win.title());
  check('steamBridge exposed', await win.evaluate(() => typeof window.steamBridge === 'object'));
  // Gems shop bridge (docs/SHOP.md): exposed, and off in the test run (no Steam, shop.json url empty).
  check('steamBridge.shop has info/open/buy/unlock/cancel/onUpdate', await win.evaluate(() => !!window.steamBridge.shop && ['info', 'open', 'buy', 'unlock', 'cancel', 'onUpdate'].every((k) => typeof window.steamBridge.shop[k] === 'function')));
  check('steamBridge.openStore refuses links that are not https', await win.evaluate(async () => typeof window.steamBridge.openStore === 'function' && (await window.steamBridge.openStore('javascript:alert(1)')) === false && (await window.steamBridge.openStore('http://example.com/')) === false && (await window.steamBridge.openStore('')) === false));
  const shopCancel = await win.evaluate(() => window.steamBridge.shop.cancel());
  check('steamBridge.shop.cancel() with no purchase -> {ok:true}', !!shopCancel && shopCancel.ok === true && Object.keys(shopCancel).length === 1, shopCancel);
  check('steamBridge.shop.onUpdate(cb) accepts a callback', await win.evaluate(() => { try { window.steamBridge.shop.onUpdate(() => {}); return true; } catch (e) { return false; } }));
  const shopInfo = await win.evaluate(() => window.steamBridge.shop.info());
  check('steamBridge.shop.info() -> enabled:false', !!shopInfo && shopInfo.enabled === false && Array.isArray(shopInfo.owned) && shopInfo.owned.length === 0 && shopInfo.gems === 0, shopInfo);
  const shopOpen = await win.evaluate(() => window.steamBridge.shop.open('en'));
  check('steamBridge.shop.open() -> off (the game window is accepted, the shop is off)', !!shopOpen && shopOpen.ok === false && shopOpen.error === 'off', shopOpen);
  const shopBad = await win.evaluate(async () => [await window.steamBridge.shop.buy('../g500'), await window.steamBridge.shop.unlock({ id: 'aurora' }), await window.steamBridge.shop.open('fr')]);
  check('steamBridge.shop rejects bad arguments', shopBad.every((x) => x && x.ok === false && x.error === 'bad'), shopBad);
  // Steam Deck bridge: not a Deck here, and with no Steam the on-screen keyboard answers null (the field keeps its text).
  check('steamBridge.isDeck() -> false off the Deck', (await win.evaluate(() => window.steamBridge.isDeck())) === false);
  check('steamBridge.textInput() without Steam -> null', (await win.evaluate(() => window.steamBridge.textInput('World code', 14, 'abc', { x: 1, y: 2, w: 3, h: 4 }))) === null);
  // Online co-op bridge (docs/NETCOOP.md) without Steam: not available, every call answers nosteam, oversized messages refused,
  // and the game hides the Online button and the invite button.
  const net = await win.evaluate(async () => { const n = window.steamBridge.net; if (!n) return null;
    return { keys: ['available', 'host', 'invite', 'join', 'leave', 'send', 'onMsg', 'onPeer', 'onJoinReq', 'pending', 'name'].every((k) => typeof n[k] === 'function'),
      av: n.available(), host: await n.host('1.8.2'), join: await n.join('123'), inv: await n.invite(), leave: await n.leave(), pend: await n.pending(),
      big: n.send(new Uint8Array(1300), false), bigR: n.send(new Uint8Array(1048577), true), bad: n.send('x', true), name: n.name() }; });
  check('steamBridge.net exists and available() -> false without Steam', !!net && net.keys && net.av === false, net && net.av);
  check('steamBridge.net host/join/invite/leave -> nosteam, pending -> null', !!net && [net.host, net.join, net.inv, net.leave].every((x) => x && x.ok === false && x.error === 'nosteam') && net.pend === null && net.name === '', net);
  check('steamBridge.net.send refuses oversized and non-binary messages', !!net && net.big === false && net.bigR === false && net.bad === false);
  check('Online button and invite button hidden without Steam', await win.evaluate(() => document.getElementById('coNet').classList.contains('hidden') && document.getElementById('pInvBtn').classList.contains('hidden')));
  check(`__DH ${expectHook ? 'available' : 'hidden'}`, (await win.evaluate(() => typeof window.__DH)) === (expectHook ? 'object' : 'undefined'));
  check('menu visible', await win.isVisible('#startBtn'));
  check('Quit button shown in the app', await win.isVisible('#mQuitBtn'));

  await openSettings(win);
  check('fullscreen off at first launch', !(await isFull(app)));
  await win.click('#tFull'); await win.waitForTimeout(800);
  check('Settings toggle -> window fullscreen', await isFull(app));
  check('toggle shows On', await hasClass(win, '#tFull', 'on'));
  const shake0 = await hasClass(win, '#tShake', 'on');
  await win.click('#tShake'); await win.waitForTimeout(200);
  const shake1 = await hasClass(win, '#tShake', 'on');
  check('screen shake toggled', shake1 !== shake0);
  await closeSettings(win);

  if (expectHook) {
    // Start a Cozy run and save it on day 3.
    await win.evaluate(() => localStorage.setItem('deephold_tut', '1'));
    await win.click('#startBtn'); await win.waitForTimeout(300);
    await win.click('#mdCozy'); await win.waitForTimeout(600);
    if (await win.isVisible('#introSkip')) { await win.click('#introSkip'); await win.waitForTimeout(300); }
    check('run started', (await win.evaluate(() => window.__DH.mode)) === 'play', await win.evaluate(() => window.__DH.mode));
    await win.evaluate(() => { window.__DH.S.day = 3; window.__DH.S.ore.c = 123; window.__DH.save(); });
  }
  // Written right before quitting: must still reach the save file (synchronous flush on quit).
  const probe = String(Date.now());
  await win.evaluate((p) => localStorage.setItem('deephold_probe', p), probe);
  await app.close();

  let file = readFile('saves/deephold.json');
  check('save file written', !!file);
  check('last-second change flushed on quit', file && file.deephold_probe === probe);
  check('settings in save file', file && !!file.deephold_set);
  if (expectHook) check('run in save file (day 3)', file && file.deephold_save && JSON.parse(file.deephold_save).S.day === 3);
  check('window.json remembers fullscreen', (readFile('window.json') || {}).fullscreen === true);

  // ---------- Run 2: normal restart ----------
  ({ app, win } = await launch('run2'));
  check('fullscreen restored on restart', await isFull(app));
  if (expectHook) {
    check('Continue button shown', await win.isVisible('#contBtn'));
    await win.click('#contBtn'); await win.waitForTimeout(600);
    check('continued run on day 3', (await win.evaluate(() => window.__DH.S.day)) === 3);
    check('copper kept', (await win.evaluate(() => window.__DH.S.ore.c)) === 123);
    await win.evaluate(() => { window.__DH.S.ore.c = 456; });   // pausing must save this and push it to the save file
    await win.keyboard.press('Escape'); await win.waitForTimeout(300);
    check('pause wrote the save file', JSON.parse((readFile('saves/deephold.json') || {}).deephold_save || '{"S":{"ore":{}}}').S.ore.c === 456);
    await win.click('#pSetBtn'); await win.waitForTimeout(300);
  } else {
    await openSettings(win);
  }
  check('screen shake setting kept', (await hasClass(win, '#tShake', 'on')) === shake1);
  check('toggle shows On after restart', await hasClass(win, '#tFull', 'on'));
  await win.click('#tFull'); await win.waitForTimeout(800);
  check('Settings toggle -> leave fullscreen', !(await isFull(app)));
  check('toggle shows Off', !(await hasClass(win, '#tFull', 'on')));
  await app.close();
  check('window.json remembers windowed', (readFile('window.json') || {}).fullscreen === false);

  // ---------- Run 3: fresh machine, only the Steam Cloud file is there ----------
  fs.rmSync(path.join(userData, 'Local Storage'), { recursive: true, force: true });
  ({ app, win } = await launch('run3'));
  check('localStorage restored from save file', (await win.evaluate(() => localStorage.getItem('deephold_probe'))) === probe);
  const closed = new Promise((res) => app.on('close', () => res(true)));
  const boom = () => window.dispatchEvent(new ErrorEvent('error', { message: 'elec-err-test', error: new Error('elec-err-test') }));
  if (expectHook) {
    check('Continue button shown after cloud restore', await win.isVisible('#contBtn'));
    await win.click('#contBtn'); await win.waitForTimeout(600);
    check('paused game restored from the save file', (await win.evaluate(() => window.__DH.S.ore.c)) === 456);
    await win.evaluate(boom); await win.waitForTimeout(300);
    check('error box shown', await win.isVisible('#errBox'));
    await win.evaluate(() => { window.__DH.S.ore.c = 789; });
    await win.keyboard.press('Escape'); await win.waitForTimeout(300);
    await win.click('#pSetBtn'); await win.waitForTimeout(300);
    check('settings restored from save file', (await hasClass(win, '#tShake', 'on')) === shake1);
    await win.click('#setClose'); await win.waitForTimeout(300);
    check('Quit button on the pause screen', await win.isVisible('#pQuitBtn'));
    await win.click('#pQuitBtn');
  } else {
    await openSettings(win);
    check('settings restored from save file', (await hasClass(win, '#tShake', 'on')) === shake1);
    await closeSettings(win);
    await win.evaluate(boom); await win.waitForTimeout(300);
    check('error box shown', await win.isVisible('#errBox'));
    await win.click('#mQuitBtn');
  }
  check('Quit button closes the app', await Promise.race([closed, new Promise((res) => setTimeout(() => res(false), 8000))]));
  await app.close().catch(() => {});
  let log = ''; try { log = fs.readFileSync(path.join(userData, 'logs', 'errors.log'), 'utf8'); } catch {}
  check('error written to logs/errors.log', log.includes('elec-err-test'));
  if (expectHook) check('quitting saved the game', JSON.parse((readFile('saves/deephold.json') || {}).deephold_save || '{"S":{"ore":{}}}').S.ore.c === 789);

  // ---------- Run 4: Steam Cloud brings a file where a game was finished on another PC ----------
  // Keys missing from the file must disappear here too, or a finished game would come back.
  const cloud = readFile('saves/deephold.json') || {};
  delete cloud.deephold_probe; delete cloud.deephold_save;
  fs.writeFileSync(path.join(userData, 'saves', 'deephold.json'), JSON.stringify(cloud));
  ({ app, win } = await launch('run4'));
  const left = await win.evaluate(() => ({ probe: localStorage.getItem('deephold_probe'), save: localStorage.getItem('deephold_save'), set: !!localStorage.getItem('deephold_set') }));
  check('a save removed from the cloud file is removed on start', left.probe === null && left.save === null && left.set, left);
  check('no Continue button for the finished game', !(await win.isVisible('#contBtn')));
  // The game never navigates: a navigation inside the window is blocked (another page would get the bridge).
  // Last in the run: Playwright keeps waiting for the canceled navigation before its next click.
  const navUrl = await win.evaluate(() => location.href);
  const otherPage = path.join(userData, 'other.html');
  fs.writeFileSync(otherPage, '<!doctype html><title>other</title><h1>other</h1>');
  await win.evaluate((u) => { try { location.href = u; } catch (e) {} }, require('url').pathToFileURL(otherPage).href);
  await new Promise((res) => setTimeout(res, 800));
  const mainUrl = await app.evaluate(({ BrowserWindow }) => BrowserWindow.getAllWindows()[0].webContents.getURL());
  check('navigation away from the game is blocked', mainUrl === navUrl, mainUrl);
  await app.close().catch(() => {});

  // ---------- Run 4b: launched by a Steam "Join Game" link (+connect_lobby <id>) without Steam: reaches the menu, no errors ----------
  ({ app, win } = await launch('lobby', { args: ['+connect_lobby', '123'] }));
  await win.waitForTimeout(800);
  check('+connect_lobby without Steam: menu shows, no join started', await win.evaluate(() => !document.getElementById('menu').classList.contains('hidden') && document.getElementById('netWait').classList.contains('hidden')));
  await app.close().catch(() => {});

  // ---------- Run 5: Steam Deck (SteamDeck=1, as Steam sets it there), first start on this machine ----------
  const deckData = fs.mkdtempSync(path.join(os.tmpdir(), 'deephold-deck-'));
  ({ app, win } = await launch('deck', { userData: deckData, env: { SteamDeck: '1' } }));
  check('Deck: steamBridge.isDeck() -> true', (await win.evaluate(() => window.steamBridge.isDeck())) === true);
  check('Deck: starts fullscreen', await isFull(app));
  if (expectHook) check('Deck: prompts start on controller buttons', (await win.evaluate(() => window.__DH.INDEV)) === 'pad');
  await app.close().catch(() => {});
  fs.rmSync(deckData, { recursive: true, force: true });

  fs.rmSync(userData, { recursive: true, force: true });
  if (errors.length) console.log(errors.join('\n'));
  if (failures.length || errors.length) { console.log(`FAILED: ${failures.length} check(s), ${errors.length} page error(s)` + (failures.length ? ': ' + failures.join(' | ') : '')); process.exit(1); }
  console.log('NO ERRORS');
})().catch((e) => { console.error(e); process.exit(1); });
