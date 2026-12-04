// Burrowlight — gems shop client (the desktop app side of docs/SHOP.md, section 2).
// Signs in to the shop server with a Steam auth ticket, buys gem packs through the Steam overlay
// (or the Steam web page on Steam Deck and macOS), unlocks paid skins, and keeps the last signed
// entitlement in userData/saves/shop_ent.json so owned skins work offline. A player who already has a
// cache gets one background refresh after start (refresh()), so a refund or charge-back reaches the game.
//
// Every request goes over pinned TLS: only the certificate in shop.json is trusted, and nothing is
// written to the connection before the server's certificate has been checked against the pinned
// SHA-256 fingerprint. Plain http is refused, except for 127.0.0.1/localhost when a test asks for it.
//
// No Electron import here: main.js injects shell.openExternal, so the tests run this under plain node.
// Nothing here logs session tokens or auth tickets.
'use strict';
const https = require('https');
const http = require('http');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const LANGS = ['en', 'id', 'es', 'zh'];
const ID_RE = /^[a-z0-9]{1,32}$/;
// Error codes the game knows (docs/SHOP.md plus 'busy' for a second purchase while one is running).
// v1.6.1 bundles: 'once' (the Starter Bundle was already bought), 'owned' (every suit in the bundle is owned).
const ERRS = ['off', 'nosteam', 'offline', 'auth', 'canceled', 'timeout', 'gems', 'locked', 'steam', 'bad', 'busy', 'once', 'owned'];
const TIMING = {
  reqMs: 15000,             // one HTTPS request (and getting a Steam auth ticket)
  waitMs: 10 * 60 * 1000,   // waiting for the player in the Steam overlay or on the Steam web page
  pollMs: 3000,             // web flow: /v1/status every 3 s
  tickMs: 1000,             // how often a wait looks at the clock (now())
  retryMs: [1000, 3000, 8000] // /v1/confirm retries after the player paid (network errors, 5xx)
};
const MAX_REPLY = 256 * 1024;
const LOOPBACK = ['127.0.0.1', 'localhost'];
const ENT_FILE = 'shop_ent.json';

class ShopError extends Error {
  constructor(code, why, extra) { super(why || code); this.code = code; if (extra) Object.assign(this, extra); }
}
const fail = (error) => ({ ok: false, error });
const isId = (v) => typeof v === 'string' && ID_RE.test(v);
// Network trouble, a server error or a rate limit: worth asking again.
const retryable = (e) => e instanceof ShopError && (e.net === true || e.status >= 500 || e.status === 429);

// shop.json -> {ok, why} plus what the client needs. Never throws.
function readConfig(config, testHttp) {
  if (!config || typeof config !== 'object') return { ok: false, why: 'no shop.json' };
  if (typeof config.url !== 'string' || !config.url.trim()) return { ok: false, why: 'url is empty' };
  let u;
  try { u = new URL(config.url.trim()); } catch { return { ok: false, why: 'url is not a URL' }; }
  if (u.username || u.password || u.search || u.hash) return { ok: false, why: 'url must look like https://<ip>:<port>' };
  let pubKey;
  try { pubKey = crypto.createPublicKey(String(config.pub || '')); } catch { return { ok: false, why: 'pub is not a public key' }; }
  if (pubKey.asymmetricKeyType !== 'ed25519') return { ok: false, why: 'pub is not an Ed25519 key' };
  const identity = config.identity === undefined || config.identity === '' ? 'burrowlight-shop' : config.identity;
  if (typeof identity !== 'string' || !/^[A-Za-z0-9._-]{1,64}$/.test(identity)) return { ok: false, why: 'identity is invalid' };
  const base = u.origin + u.pathname.replace(/\/+$/, '');
  if (u.protocol === 'http:') {
    // Plain http only for a local test server, and only when the caller says it is a test.
    if (testHttp !== true || !LOOPBACK.includes(u.hostname)) return { ok: false, why: 'plain http is refused' };
    return { ok: true, secure: false, base, pubKey, identity };
  }
  if (u.protocol !== 'https:') return { ok: false, why: 'url must be https' };
  const pin = typeof config.fingerprint === 'string' ? config.fingerprint.trim().toUpperCase() : '';
  if (!/^[0-9A-F]{2}(:[0-9A-F]{2}){31}$/.test(pin)) return { ok: false, why: 'fingerprint is not a SHA-256 fingerprint' };
  let x509;
  try { x509 = new crypto.X509Certificate(String(config.cert || '')); } catch { return { ok: false, why: 'cert is not a PEM certificate' }; }
  if (x509.fingerprint256.toUpperCase() !== pin) return { ok: false, why: 'cert does not match fingerprint' };
  return { ok: true, secure: true, base, pubKey, identity, cert: String(config.cert), pin };
}

// Server error code -> the game's error code.
function mapServer(status, code, where) {
  switch (code) {
    case 'auth': return 'auth';
    case 'gems': return 'gems';
    case 'locked': return 'locked';
    case 'once': return 'once';
    case 'owned': return 'owned';
    case 'steam': return 'steam';
    case 'rate': return where === 'buy' ? 'busy' : 'offline';   // on /v1/buy: too many open orders
    case 'badreq': case 'pack': case 'skin': case 'notfound': return 'bad';
  }
  if (status === 401 || status === 403) return 'auth';
  if (status === 429) return where === 'buy' ? 'busy' : 'offline';
  if (status >= 500) return 'steam';
  return 'bad';
}

/**
 * createShop({steam, config, userData, fetchImpl?, openExternal?, now?, log?})
 *   steam        the steamworks.js client (or null: shop off)
 *   config       the parsed shop.json {url, cert, fingerprint, pub, identity}
 *   userData     folder for saves/shop_ent.json (the signed entitlement cache)
 *   fetchImpl    optional fetch-like transport used instead of the pinned https request (tests only; it bypasses the pin)
 *   openExternal opens the Steam web purchase page in the player's browser (main.js passes shell.openExternal)
 *   now          clock in ms (tests pass a fake one); log(text) gets error lines (main.js: logError)
 * Test-only options: testHttp (allow http://127.0.0.1 or localhost), timing (shorter waits), platform.
 * Returns {info(), open(lang), buy(packId or bundleId), unlock(skinId), cancel(), onUpdate(cb), refresh(), dispose()};
 * every call resolves, never rejects.
 */
function createShop(opts) {
  const o = opts || {};
  const steam = o.steam || null;
  const fetchImpl = typeof o.fetchImpl === 'function' ? o.fetchImpl : null;
  const openExternal = typeof o.openExternal === 'function' ? o.openExternal : null;
  const now = typeof o.now === 'function' ? o.now : Date.now;
  const log = typeof o.log === 'function' ? (m) => { try { o.log(String(m)); } catch {} } : (m) => console.warn('[shop] ' + m);
  const T = { ...TIMING, ...(o.timing || {}) };
  const platform = o.platform || process.platform;
  const cfg = readConfig(o.config, o.testHttp);
  const entFile = typeof o.userData === 'string' && o.userData ? path.join(o.userData, 'saves', ENT_FILE) : null;
  if (!cfg.ok && o.config && typeof o.config === 'object' && typeof o.config.url === 'string' && o.config.url.trim()) log('shop off: ' + cfg.why);

  let disposed = false;
  let sess = null;        // {token, steamid, currency, canBuy, store, lang}; in memory only
  let signing = null;     // a sign-in in progress (shared by calls that need a session)
  let lastLang = 'en';
  let buying = false;     // one purchase at a time
  let pend = null;        // the purchase waiting for Steam's MicroTxnAuthorizationResponse
  let job = null;         // the running purchase {canceled, wake}: cancel() sets canceled and calls wake()
  let gaveUp = [];        // order ids whose wait ended (timeout, cancel): a late authorized answer is still confirmed
  let refreshing = null;  // the one background refresh (refresh())
  const listeners = [];   // onUpdate(cb)
  let memEnt = null;      // the newest verified entitlement {raw, data} seen in this process
  let cbHandle = null;
  const sleepers = new Set();

  const pinError = () => new ShopError('offline', 'the shop certificate does not match shop.json', { net: true, pin: true });
  const agent = cfg.ok && cfg.secure ? new https.Agent({
    ca: [cfg.cert],               // the pinned certificate is the only one trusted
    rejectUnauthorized: true,
    minVersion: 'TLSv1.2',
    maxCachedSessions: 0,         // no TLS session resumption: every connection checks the certificate again
    keepAlive: false,
    checkServerIdentity: (_host, cert) => (cert && typeof cert.fingerprint256 === 'string' && cert.fingerprint256.toUpperCase() === cfg.pin
      ? undefined : Object.assign(new Error('the shop certificate does not match shop.json'), { code: 'ERR_SHOP_PIN' }))
  }) : null;

  /* ----- Steam ----- */
  function localId() {
    try {
      const id = String(steam.localplayer.getSteamId().steamId64);
      if (/^\d{1,20}$/.test(id) && !/^0+$/.test(id)) return id;
    } catch {}
    throw new ShopError('nosteam', 'no SteamID from Steam');
  }
  const cancelTicket = (t) => { try { if (t && typeof t.cancel === 'function') t.cancel(); } catch {} };
  async function getTicket() {
    let timer = null, late = false;
    const p = Promise.resolve().then(() => steam.auth.getAuthTicketForWebApi(cfg.identity));
    try {
      const t = await Promise.race([p, new Promise((_res, rej) => { timer = setTimeout(() => { late = true; rej(new ShopError('nosteam', 'no auth ticket from Steam (timeout)')); }, T.reqMs); })]);
      let bytes = null;
      try { bytes = t && typeof t.getBytes === 'function' ? t.getBytes() : null; } catch {}
      if (!bytes || !bytes.length) { cancelTicket(t); throw new ShopError('nosteam', 'empty auth ticket from Steam'); }
      return { t, hex: Buffer.from(bytes).toString('hex') };
    } catch (e) {
      if (late) p.then(cancelTicket, () => {});   // a ticket that arrives after the timeout is canceled too
      if (e instanceof ShopError) throw e;
      throw new ShopError('nosteam', 'no auth ticket from Steam');
    } finally { clearTimeout(timer); }
  }
  // Steam Deck and macOS: the Steam overlay does not show in Electron there (steamworks.js issue #160).
  function isDeck() { try { return !!(steam.utils && steam.utils.isSteamRunningOnSteamDeck()); } catch { return false; } }

  /* ----- transport ----- */
  function httpsRequest(url, method, headers, body) {
    return new Promise((resolve, reject) => {
      let done = false, timer = null, req = null;
      const finish = (err, val) => { if (done) return; done = true; clearTimeout(timer); if (err) reject(err); else resolve(val); };
      const netErr = (e) => (e instanceof ShopError ? e : e && e.code === 'ERR_SHOP_PIN' ? pinError()
        : new ShopError('offline', 'network ' + ((e && (e.code || e.message)) || 'error'), { net: true }));
      try {
        req = (cfg.secure ? https : http).request(url, { method, headers, agent: agent || undefined }, (res) => {
          const chunks = []; let size = 0;
          res.on('data', (c) => { size += c.length; if (size > MAX_REPLY) req.destroy(new Error('reply too large')); else chunks.push(c); });
          res.on('end', () => finish(null, { status: res.statusCode, text: Buffer.concat(chunks).toString('utf8') }));
          res.on('error', (e) => finish(netErr(e)));
          res.on('close', () => { if (!res.complete) finish(netErr(new Error('connection closed mid-reply'))); });
        });
      } catch (e) { finish(netErr(e)); return; }
      req.on('error', (e) => finish(netErr(e)));
      timer = setTimeout(() => { finish(new ShopError('offline', 'network timeout', { net: true })); req.destroy(); }, T.reqMs);
      const send = () => { if (!done) req.end(body || undefined); };
      if (!cfg.secure) { send(); return; }
      // Headers and body are written only after the handshake: the agent's checkServerIdentity has accepted
      // the pinned fingerprint ('secureConnect' fires only then), and it is checked here once more.
      const pinned = (sock) => {
        let fp = '';
        try { fp = String(sock.getPeerCertificate().fingerprint256 || ''); } catch {}
        return sock.authorized === true && fp.toUpperCase() === cfg.pin;
      };
      req.on('socket', (sock) => {
        if (sock.authorized === true) { if (pinned(sock)) send(); else { req.destroy(); finish(pinError()); } return; }
        sock.once('secureConnect', () => { if (pinned(sock)) send(); else { req.destroy(); finish(pinError()); } });
      });
    });
  }
  async function viaFetch(url, method, headers, body) {
    const ac = new AbortController();
    const timer = setTimeout(() => ac.abort(), T.reqMs);
    const h = { ...headers }; delete h['content-length'];
    try {
      const res = await fetchImpl(url.href, { method, headers: h, body: body || undefined, signal: ac.signal });
      const text = await res.text();
      return { status: res.status, text: String(text).slice(0, MAX_REPLY) };
    } catch (e) { throw new ShopError('offline', 'network ' + ((e && (e.code || e.name)) || 'error'), { net: true }); }
    finally { clearTimeout(timer); }
  }
  async function send(method, p, body, token) {
    if (disposed) throw new ShopError('off', 'shop closed');
    const url = new URL(cfg.base + p);
    const headers = { accept: 'application/json' };
    let data = null;
    if (body !== undefined) {
      data = Buffer.from(JSON.stringify(body));
      headers['content-type'] = 'application/json';
      headers['content-length'] = String(data.length);
    }
    if (token) headers.authorization = 'Bearer ' + token;
    const r = fetchImpl ? await viaFetch(url, method, headers, data) : await httpsRequest(url, method, headers, data);
    let json = null;
    try { json = r.text ? JSON.parse(r.text) : null; } catch {}
    return { status: r.status, data: json && typeof json === 'object' && !Array.isArray(json) ? json : {} };
  }
  const serverErr = (r, where) => new ShopError(mapServer(r.status, r.data.error, where),
    where + ': http ' + r.status + (typeof r.data.error === 'string' ? ' ' + r.data.error.slice(0, 20) : ''), { status: r.status });

  /* ----- session ----- */
  // Sign-ins run one at a time: the server keeps one session per SteamID, so two at once (the background
  // refresh and the Top up screen) would end each other's token. A call that then gets a 401 reuses the newer one.
  let signQ = Promise.resolve();
  function signIn(lang) {
    const run = signQ.then(() => signInNow(lang));
    signQ = run.catch(() => {});
    return run;
  }
  async function signInNow(lang) {
    const me = localId();
    const { t, hex } = await getTicket();
    try {
      const r = await send('POST', '/v1/session', { ticket: hex, lang }, null);
      if (r.status !== 200) throw serverErr(r, 'session');
      const d = r.data;
      if (typeof d.token !== 'string' || !/^[A-Za-z0-9._~-]{16,512}$/.test(d.token)) throw new ShopError('bad', 'session: no token');
      if (d.steamid !== me) throw new ShopError('auth', 'session: the shop signed in another SteamID');
      const store = cleanStore(d.store);
      const wallet = takeWallet(d.wallet);
      const s = { token: d.token, steamid: me, currency: typeof d.currency === 'string' && /^[A-Z]{3}$/.test(d.currency) ? d.currency : 'USD', canBuy: d.canBuy === true, store, lang };
      sess = s;
      return { s, wallet };
    } catch (e) {
      sess = null;
      throw e;
    } finally { cancelTicket(t); }   // the server has checked the ticket (or failed); it is not needed again
  }
  function session() {
    if (sess) return Promise.resolve(sess);
    if (!signing) signing = signIn(lastLang).then((x) => x.s).finally(() => { signing = null; });
    return signing;
  }
  // An authenticated call. A 401 (token expired, server restarted) signs in again with a new ticket, once.
  async function api(method, p, body, where) {
    let s = await session();
    let r = await send(method, p, body, s.token);
    if (r.status === 401) {
      if (sess === s) sess = null;
      s = await session();
      r = await send(method, p, body, s.token);
    }
    if (r.status >= 200 && r.status < 300) return r.data;
    if (r.status === 401 && sess === s) sess = null;
    throw serverErr(r, where);
  }

  /* ----- replies ----- */
  function cleanStore(st) {
    if (!st || typeof st !== 'object' || !Array.isArray(st.packs) || !Array.isArray(st.skins)) throw new ShopError('bad', 'session: no store');
    const packs = st.packs.filter((p) => p && isId(p.id) && Number.isSafeInteger(p.gems) && p.gems > 0 && Number.isSafeInteger(p.amount) && p.amount >= 0
      && typeof p.currency === 'string' && /^[A-Z]{3}$/.test(p.currency)).slice(0, 16).map((p) => ({ id: p.id, gems: p.gems, amount: p.amount, currency: p.currency }));
    const skins = st.skins.filter((k) => k && isId(k.id) && Number.isSafeInteger(k.gems) && k.gems >= 0).slice(0, 64).map((k) => ({ id: k.id, gems: k.gems }));
    // Bundles (v1.6.1): optional (an older server sends none); a bundle with anything odd is dropped.
    const bundles = (Array.isArray(st.bundles) ? st.bundles : []).filter((b) => b && isId(b.id) && Number.isSafeInteger(b.gems) && b.gems >= 0
      && Array.isArray(b.skins) && b.skins.length <= 32 && b.skins.every(isId) && new Set(b.skins).size === b.skins.length && (b.gems > 0 || b.skins.length > 0)
      && Number.isSafeInteger(b.amount) && b.amount >= 0 && typeof b.currency === 'string' && /^[A-Z]{3}$/.test(b.currency)
      && (b.once === undefined || typeof b.once === 'boolean') && (b.bought === undefined || typeof b.bought === 'boolean'))
      .slice(0, 16).map((b) => ({ id: b.id, gems: b.gems, skins: b.skins.slice(), amount: b.amount, currency: b.currency, once: b.once === true, bought: b.bought === true }));
    return { packs, skins, bundles };
  }
  // A wallet from the server: checked, and its signed entitlement cached when it verifies.
  function takeWallet(w) {
    if (!w || typeof w !== 'object' || !Number.isSafeInteger(w.gems) || w.gems < 0 || !Array.isArray(w.owned)) throw new ShopError('bad', 'no wallet in the reply');
    const out = { gems: w.gems, owned: [...new Set(w.owned.filter(isId))] };
    if (w.ent && typeof w.ent === 'object' && typeof w.ent.p === 'string' && typeof w.ent.s === 'string') {
      out.ent = { p: w.ent.p, s: w.ent.s };
      const data = verifyEnt(out.ent);
      if (!data) log('the entitlement from the shop does not verify (is pub in shop.json right?)');
      else if (!memEnt || data.t >= memEnt.data.t) { memEnt = { raw: out.ent, data }; writeEnt(out.ent); }
    }
    return out;
  }
  function orderIdOf(r) {
    if (!r || typeof r.orderid !== 'string' || !/^\d{1,20}$/.test(r.orderid)) throw new ShopError('bad', 'buy: no order id');
    return r.orderid;
  }

  /* ----- entitlement cache (userData/saves/shop_ent.json) ----- */
  // {p, s} -> {owned, gems, t} when the signature checks out with pub and the SteamID is this Steam user, else null.
  function verifyEnt(ent) {
    if (!ent || typeof ent !== 'object' || typeof ent.p !== 'string' || typeof ent.s !== 'string' || ent.p.length > 16384 || ent.s.length > 512) return null;
    let ok = false;
    try { ok = crypto.verify(null, Buffer.from(ent.p), cfg.pubKey, Buffer.from(ent.s, 'base64')); } catch { ok = false; }
    if (!ok) return null;
    let d = null;
    try { d = JSON.parse(Buffer.from(ent.p, 'base64').toString('utf8')); } catch { return null; }
    if (!d || typeof d !== 'object') return null;
    let me;
    try { me = localId(); } catch { return null; }
    if (typeof d.steamid !== 'string' || d.steamid !== me) return null;
    if (!Number.isSafeInteger(d.gems) || d.gems < 0 || !Array.isArray(d.owned)) return null;
    return { owned: [...new Set(d.owned.filter(isId))], gems: d.gems, t: Number.isFinite(d.t) ? d.t : 0 };
  }
  function readEnt() {
    if (!entFile) return null;
    try {
      if (fs.statSync(entFile).size > 65536) return null;
      return verifyEnt(JSON.parse(fs.readFileSync(entFile, 'utf8')));
    } catch { return null; }
  }
  function writeEnt(raw) {
    if (!entFile) return false;
    const tmp = entFile + '.tmp', json = JSON.stringify({ p: raw.p, s: raw.s });
    try {
      fs.mkdirSync(path.dirname(entFile), { recursive: true });
      // Temp file + rename, so a crash mid-write never leaves a half-written cache.
      fs.writeFileSync(tmp, json);
      try { fs.renameSync(tmp, entFile); } catch { fs.writeFileSync(entFile, json); try { fs.unlinkSync(tmp); } catch {} }
      return true;
    } catch (e) { log('could not write ' + ENT_FILE + ': ' + ((e && e.code) || 'error')); return false; }
  }

  /* ----- purchase answers from the Steam overlay ----- */
  // order_id comes as a bigint or a number. Matched as strings. If steamworks.js hands the uint64 over as a JS
  // number above Number.MAX_SAFE_INTEGER, its last digits are lost and it can not be compared; as only one
  // purchase runs at a time, such an answer is taken as the answer to the order this client is waiting for.
  function matches(oid, id) {
    if (typeof id === 'bigint') return id.toString() === oid;
    if (typeof id === 'string') return id === oid;
    if (typeof id === 'number' && Number.isInteger(id) && id >= 0) return id <= Number.MAX_SAFE_INTEGER ? String(id) === oid : true;
    return false;
  }
  function onTxn(p) {
    try {
      if (!p || typeof p !== 'object' || disposed) return;
      if (pend && pend.orderid === null) { if (pend.early.length < 16) pend.early.push(p); return; }   // /v1/buy has not answered yet
      if (pend && !pend.answer && matches(pend.orderid, p.order_id)) {
        pend.answer = p;
        if (pend.wake) pend.wake();
        return;
      }
      lateAnswer(p);
    } catch (e) { log('purchase answer: ' + ((e && e.message) || e)); }
  }
  const authorized = (p) => p.authorized === true || p.authorized === 1;
  function gaveUpOn(oid) { gaveUp = gaveUp.filter((x) => x !== oid).concat(oid).slice(-8); }
  // An authorized answer for an order whose wait already ended (timeout or cancel): confirm it in the background,
  // and tell the game (onUpdate) when the gems arrive. A late 'not authorized' is left to the server's sweep.
  function lateAnswer(p) {
    if (!authorized(p) || !gaveUp.length) return;
    let oid = null;
    if (typeof p.order_id === 'number' && p.order_id > Number.MAX_SAFE_INTEGER) oid = gaveUp[gaveUp.length - 1];   // lost digits: the latest
    else oid = gaveUp.find((x) => matches(x, p.order_id)) || null;
    if (!oid) return;
    gaveUp = gaveUp.filter((x) => x !== oid);
    background('late confirm of order ' + oid, () => confirm(oid));
  }
  // Runs fn (which takes a wallet in) outside a game call; a newer verified entitlement -> onUpdate listeners.
  async function background(what, fn) {
    const before = memEnt;
    try { await fn(); } catch (e) { log(what + ' failed: ' + ((e && e.code) || 'error') + (e && e.message && e.message !== e.code ? ' (' + String(e.message).slice(0, 200) + ')' : '')); }
    if (!disposed && memEnt && memEnt !== before && memEnt.raw) { await emit(); return true; }
    return false;
  }
  async function emit() {
    const i = await publicInfo();
    for (const cb of listeners.slice()) { try { cb({ enabled: i.enabled, owned: i.owned.slice(), gems: i.gems }); } catch (e) { log('onUpdate listener: ' + ((e && e.message) || e)); } }
  }
  // Resolves with the answer, or null after waitMs (by now()) or on dispose().
  function waitAnswer(pd) {
    const start = now();
    return new Promise((resolve) => {
      let timer = null;
      const end = (v) => { clearTimeout(timer); pd.wake = pd.stop = null; if (job) job.wake = null; resolve(v); };
      pd.wake = () => end(pd.answer);
      pd.stop = () => end(null);
      if (job) job.wake = pd.stop;   // cancel() ends the wait
      const tick = () => {
        const left = T.waitMs - (now() - start);
        if (left <= 0) return end(null);
        timer = setTimeout(tick, Math.max(1, Math.min(T.tickMs, left)));
      };
      tick();
    });
  }
  // j: the purchase whose cancel() also ends this sleep.
  function sleep(ms, j) {
    return new Promise((resolve) => {
      const s = { done: () => { clearTimeout(s.timer); sleepers.delete(s); if (j && j.wake === s.done) j.wake = null; resolve(); } };
      s.timer = setTimeout(s.done, ms);
      sleepers.add(s);
      if (j) j.wake = s.done;
    });
  }
  async function withRetry(fn, retries) {
    for (let i = 0; ; i++) {
      try { return await fn(); } catch (e) {
        if (!retryable(e) || i >= retries || disposed) throw e;
        log('retrying (' + e.message + ')');
        await sleep(T.retryMs[Math.min(i, T.retryMs.length - 1)]);
      }
    }
  }
  // After the player paid: /v1/confirm, retried with backoff. If it still fails, the server's pending sweep
  // credits the gems later and the next open() shows them ('offline' tells the game so).
  async function confirm(oid) {
    const d = await withRetry(() => api('POST', '/v1/confirm', { orderid: oid, authorized: true }, 'confirm'), T.retryMs.length);
    if (d.status === 'canceled') return fail('canceled');
    return { ok: true, wallet: takeWallet(d.wallet) };
  }
  // No answer from the overlay in time: ask the server once, it asks Steam (QueryTxn) and credits a paid order.
  async function afterTimeout(oid) {
    if (!disposed) {
      try {
        const d = await api('POST', '/v1/status', { orderid: oid }, 'status');
        if (d.status === 'done') return { ok: true, wallet: takeWallet(d.wallet) };
        if (d.status === 'canceled') return fail('canceled');
      } catch (e) { log('status after the wait: ' + e.message); }
    }
    gaveUpOn(oid);
    return fail('timeout');
  }
  // The player pressed Cancel (cancel()): ask the server once. Paid -> ok; otherwise 'canceled'. The order is never
  // canceled on the server, so the sweep (or a late overlay answer) can still credit a late payment.
  async function afterCancel(oid) {
    if (!disposed) {
      try {
        const d = await api('POST', '/v1/status', { orderid: oid }, 'status');
        if (d.status === 'done') return { ok: true, wallet: takeWallet(d.wallet) };
        if (d.status === 'canceled') return fail('canceled');
      } catch (e) { log('status after cancel: ' + e.message); }
    }
    gaveUpOn(oid);
    return disposed ? fail('timeout') : fail('canceled');
  }
  const stopped = (j) => j.canceled && !disposed;
  // pack: a gem pack id or a bundle id (the server sells both through /v1/buy {pack}).
  async function buyOverlay(pack, j) {
    const pd = pend = { orderid: null, early: [], answer: null, wake: null, stop: null };
    const r = await api('POST', '/v1/buy', { pack, web: false }, 'buy');
    const oid = orderIdOf(r);
    pd.orderid = oid;
    pd.answer = pd.early.find((p) => matches(oid, p.order_id)) || null;   // Steam may answer before /v1/buy does
    pd.early = [];
    const ans = pd.answer || (disposed || j.canceled ? null : await waitAnswer(pd));
    if (!ans) return stopped(j) ? afterCancel(oid) : afterTimeout(oid);
    if (!authorized(ans)) {
      try { await withRetry(() => api('POST', '/v1/confirm', { orderid: oid, authorized: false }, 'confirm'), 1); }
      catch (e) { log('confirm (canceled) order ' + oid + ': ' + e.message); }
      return fail('canceled');
    }
    try { return await confirm(oid); }
    catch (e) { log('order ' + oid + ' paid but not confirmed yet; the shop server credits it later'); throw e; }
  }
  // Steam Deck: steam://openurl/<url> asks the Steam client to show the page (in Game Mode too); the overlay's
  // activateToWebPage is not used, it returns without an error even when nothing shows. If the steam:// link
  // fails, the browser. macOS: the browser.
  async function openPage(url, deck) {
    if (!openExternal) throw new ShopError('steam', 'no way to open the Steam purchase page');
    if (deck && platform !== 'darwin') {
      try { await openExternal('steam://openurl/' + url); return; } catch (e) { log('steam://openurl failed, opening the browser: ' + ((e && e.message) || e)); }
    }
    try { await openExternal(url); } catch { throw new ShopError('steam', 'could not open the Steam purchase page'); }
  }
  async function buyWeb(pack, deck, j) {
    const r = await api('POST', '/v1/buy', { pack, web: true }, 'buy');
    const oid = orderIdOf(r);
    const url = typeof r.steamurl === 'string' && r.steamurl.length <= 2048 && /^https:\/\/[^\s]+$/.test(r.steamurl) ? r.steamurl : null;
    if (!url) throw new ShopError('steam', 'buy: no Steam purchase page');
    await openPage(url, deck);
    const start = now();
    let last = null;
    while (!disposed) {
      if (j.canceled) return afterCancel(oid);
      await sleep(T.pollMs, j);
      if (disposed) break;
      if (j.canceled) return afterCancel(oid);
      try {
        const d = await api('POST', '/v1/status', { orderid: oid }, 'status');
        last = null;
        if (d.status === 'done') return { ok: true, wallet: takeWallet(d.wallet) };
        if (d.status === 'canceled') return fail('canceled');
      } catch (e) {
        if (!retryable(e)) throw e;
        last = e;
      }
      if (now() - start >= T.waitMs) break;
    }
    gaveUpOn(oid);
    return fail(last && !disposed ? last.code : 'timeout');
  }

  /* ----- public API ----- */
  const offCode = () => (disposed || !cfg.ok ? 'off' : !steam ? 'nosteam' : null);
  function failFrom(where, e) {
    const code = e instanceof ShopError && ERRS.includes(e.code) ? e.code : 'bad';
    if (!['canceled', 'gems', 'once', 'owned'].includes(code)) log(where + ' failed: ' + code + (e && e.message && e.message !== code ? ' (' + String(e.message).slice(0, 300) + ')' : ''));
    return fail(code);
  }

  if (cfg.ok && steam) {
    memEnt = (() => { const d = readEnt(); return d ? { raw: null, data: d } : null; })();
    try {
      const cb = steam.callback;
      const kind = cb.SteamCallback && cb.SteamCallback.MicroTxnAuthorizationResponse !== undefined ? cb.SteamCallback.MicroTxnAuthorizationResponse : 9;
      cbHandle = cb.register(kind, onTxn);
    } catch (e) { log('can not hear Steam purchase answers: ' + ((e && e.message) || e)); }
  }

  // Offline: the newest verified entitlement (cache file, verified again on every read, or this process's last one).
  async function publicInfo() {
    if (offCode()) return { enabled: false, owned: [], gems: 0 };
    let best = readEnt();
    if (memEnt && memEnt.raw) { const m = verifyEnt(memEnt.raw); if (m && (!best || m.t > best.t)) best = m; }
    return { enabled: true, owned: best ? best.owned : [], gems: best ? best.gems : 0 };
  }

  return {
    info: publicInfo,
    // Signs in with a new auth ticket every time the Top up screen opens (fresh currency, canBuy and wallet).
    async open(lang) {
      if (lang === undefined) lang = 'en';
      if (typeof lang !== 'string' || !LANGS.includes(lang)) return fail('bad');
      const off = offCode(); if (off) return fail(off);
      lastLang = lang;
      try {
        const { s, wallet } = await signIn(lang);
        return { ok: true, store: s.store, wallet, currency: s.currency, canBuy: s.canBuy };
      } catch (e) { return failFrom('open', e); }
    },
    async buy(packId) {
      if (!isId(packId)) return fail('bad');
      const off = offCode(); if (off) return fail(off);
      if (buying) return fail('busy');
      buying = true;
      const j = job = { canceled: false, wake: null };
      try {
        const deck = isDeck();
        return deck || platform === 'darwin' ? await buyWeb(packId, deck, j) : await buyOverlay(packId, j);
      } catch (e) { return disposed ? fail('timeout') : failFrom('buy', e); }   // dispose() can cut a request mid-way
      finally { buying = false; pend = null; if (job === j) job = null; }
    },
    // Ends the wait of the running purchase (overlay or web page). buy() then asks /v1/status once and answers
    // {ok:true, wallet} if it was paid, else 'canceled'. The order itself is never canceled on the server.
    async cancel() {
      const j = job;
      if (j && !j.canceled) { j.canceled = true; const w = j.wake; j.wake = null; if (w) w(); }
      return { ok: true };
    },
    // cb({enabled, owned, gems}) whenever a newer verified wallet arrives outside a game call
    // (the background refresh, a late overlay answer confirmed after the wait ended).
    onUpdate(cb) { if (typeof cb === 'function') listeners.push(cb); },
    // Once per process, in the background: only when the shop is on and a verified cache exists (the player already
    // uses the shop). Signs in, reads GET /v1/wallet, writes the newer entitlement and calls the onUpdate listeners.
    // -> {ok:true, updated} or {ok:false, error}; never rejects.
    refresh() {
      if (refreshing) return refreshing;
      const off = offCode();
      if (off) return Promise.resolve(fail(off));
      if (!readEnt()) return Promise.resolve(fail('nocache'));
      let err = null;
      refreshing = background('background refresh', async () => {
        try { const d = await api('GET', '/v1/wallet', undefined, 'wallet'); takeWallet(d.wallet); } catch (e) { err = e; throw e; }
      }).then((updated) => (err ? fail(err instanceof ShopError && ERRS.includes(err.code) ? err.code : 'bad') : { ok: true, updated }));
      return refreshing;
    },
    async unlock(skinId) {
      if (!isId(skinId)) return fail('bad');
      const off = offCode(); if (off) return fail(off);
      try {
        const d = await api('POST', '/v1/unlock', { skin: skinId }, 'unlock');
        return { ok: true, wallet: takeWallet(d.wallet) };
      } catch (e) { return failFrom('unlock', e); }
    },
    // Stops listening to Steam and ends waits (a purchase in progress then answers 'timeout').
    dispose() {
      if (disposed) return;
      disposed = true;
      sess = null;
      try { if (cbHandle) cbHandle.disconnect(); } catch {}
      cbHandle = null;
      if (pend && pend.stop) pend.stop();
      for (const s of [...sleepers]) s.done();
      listeners.length = 0;
      gaveUp = [];
      try { if (agent) agent.destroy(); } catch {}
    }
  };
}

module.exports = { createShop, readConfig, ERRS };
