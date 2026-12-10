'use strict';
/*
 * Burrowlight gems shop server (v1.6). The contract is docs/SHOP.md, section 1.
 * Node 22, no npm packages. Players top up gems through Steam Microtransactions and
 * spend them on paid skins. The publisher Web API key lives only here.
 *
 *   node server/shop.js            # reads STEAM_KEY, STEAM_APPID, SHOP_SANDBOX, SHOP_PORT,
 *                                  # SHOP_TLS_CERT, SHOP_TLS_KEY, SHOP_DATA, SHOP_STEAM_API, SHOP_IDENTITY
 *   node server/shop.js --forget <steamid> [--force]
 *                                  # admin, with the service stopped: deletes a player's record (reads SHOP_DATA)
 *
 * Money safety rules (do not weaken):
 *  - Gems are credited only for orders this server created, only after Steam says the
 *    transaction is finalized (FinalizeTxn OK, or QueryTxn "Succeeded"), and exactly once per
 *    orderid: the order status and the credit are saved in the same db write.
 *  - Every db change goes through one promise queue (mutate()); every Steam flow on one order
 *    goes through that order's lock (withOrder()), so concurrent confirm/status/sweep calls
 *    cannot finalize or credit twice.
 *  - A failed or ambiguous Steam reply never credits and never cancels a paid order.
 *  - Bundles (v1.6.1, catalog "bundles") are sold like packs. Their credit adds the gems and the suits and pays
 *    already-owned suits back as gems; what it granted is saved on the order (order.grant) in the same write, and a
 *    refund takes back exactly that.
 *  - The key, tickets and session tokens are never logged.
 */
const http = require('http');
const https = require('https');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

const LANGS = ['en', 'id', 'es', 'zh'];
// QueryTxn statuses that end a pending (not yet credited) order without gems.
const ENDED = new Set(['Failed', 'Refunded', 'PartialRefund', 'Chargedback', 'RefundedSuspectedFraud', 'RefundedFriendlyFraud']);
// GetReport statuses that take the gems of a credited order back.
const REFUNDS = new Set(['Refunded', 'PartialRefund', 'Chargedback', 'RefundedSuspectedFraud', 'RefundedFriendlyFraud']);
const MAX_BODY = 8192;             // a Steam web API ticket can be 2560 bytes (5120 hex characters)
const TOKEN_MS = 2 * 3600e3;
const RATE_MS = 60e3;
const PENDING_MS = 60e3;          // the sweep looks at orders pending for longer than this
const EXPIRE_MS = 24 * 3600e3;    // an order Steam still calls Init after this becomes expired
const MAX_PENDING = 10;           // open orders per player (keeps the db and the sweep small)
const MAX_DAY = 30;               // orders per player in 24 hours, whatever happened to them
const PURGE_MS = 7 * 24 * 3600e3; // orders that ended without money are deleted after this
// Refund reports: GAMESALES lists InitTxn transactions; CHARGEBACK also lists revoked ones. Each has its own cursor.
const REPORTS = [['GAMESALES', 'reportTime'], ['CHARGEBACK', 'reportTimeCb']];
const ERR_STATUS = { auth: 401, badreq: 400, pack: 400, skin: 400, gems: 409, once: 409, owned: 409, steam: 502, locked: 403, rate: 429, notfound: 404 };

class ApiError extends Error {
  constructor(code, status) { super(code); this.code = code; this.status = status || ERR_STATUS[code] || 400; }
}

/* ----- catalog ----- */
function loadCatalog(src) {
  const c = src && typeof src === 'object' ? JSON.parse(JSON.stringify(src)) : JSON.parse(fs.readFileSync(src, 'utf8'));
  const bad = (m) => { throw new Error('catalog.json: ' + m); };
  if (!c || !Array.isArray(c.packs) || !Array.isArray(c.skins) || !c.packs.length || !c.skins.length) bad('needs non-empty "packs" and "skins" arrays');
  const ids = new Set(), items = new Set();
  for (const p of c.packs) {
    // Ids are lowercase letters and digits only: the app (shop_client.js, main.js) drops any other id.
    if (!p || typeof p.id !== 'string' || !/^[a-z0-9]{1,16}$/.test(p.id) || ids.has(p.id)) bad('bad or repeated pack id (a-z, 0-9, at most 16)');
    ids.add(p.id);
    if (!Number.isSafeInteger(p.itemid) || p.itemid < 1 || items.has(p.itemid)) bad('pack ' + p.id + ': bad or repeated itemid');
    items.add(p.itemid);
    if (!Number.isSafeInteger(p.gems) || p.gems <= 0 || p.gems % 500) bad('pack ' + p.id + ': gems must be a positive multiple of 500');
    if (typeof p.description !== 'string' || !p.description || p.description.length > 128) bad('pack ' + p.id + ': description must be 1-128 characters');
    if (!p.prices || typeof p.prices !== 'object' || !Number.isSafeInteger(p.prices.USD)) bad('pack ' + p.id + ': needs a USD price');
    for (const [cur, amt] of Object.entries(p.prices)) {
      if (!/^[A-Z]{3}$/.test(cur) || !Number.isSafeInteger(amt) || amt <= 0) bad('pack ' + p.id + ': prices are {CUR: hundredths}');
      if (cur === 'IDR' && amt % 100) bad('pack ' + p.id + ': IDR must be whole rupiah');
    }
  }
  const sk = new Set();
  for (const s of c.skins) {
    if (!s || typeof s.id !== 'string' || !/^[a-z0-9]{1,32}$/.test(s.id) || sk.has(s.id)) bad('bad or repeated skin id (a-z, 0-9, at most 32)');
    sk.add(s.id);
    // A skin without a gem price (the Prism Suit) cannot be unlocked with gems: it comes only in a bundle.
    if (s.gems === undefined) continue;
    if (!Number.isSafeInteger(s.gems) || s.gems <= 0 || s.gems % 100) bad('skin ' + s.id + ': gems must be a positive multiple of 100');
  }
  // Bundles (v1.6.1): bought with real money like packs, Steam items of their own.
  if (c.bundles === undefined) c.bundles = [];
  if (!Array.isArray(c.bundles)) bad('"bundles" must be an array');
  const inBundle = new Set();
  for (const b of c.bundles) {
    if (!b || typeof b.id !== 'string' || !/^[a-z0-9]{1,16}$/.test(b.id) || ids.has(b.id)) bad('bad or repeated bundle id (a-z, 0-9, at most 16, not a pack id)');
    ids.add(b.id);
    if (!Number.isSafeInteger(b.itemid) || b.itemid < 1 || items.has(b.itemid)) bad('bundle ' + b.id + ': bad or repeated itemid (also across packs)');
    items.add(b.itemid);
    if (!Number.isSafeInteger(b.gems) || b.gems < 0 || b.gems % 500) bad('bundle ' + b.id + ': gems must be 0 or a positive multiple of 500');
    if (!Array.isArray(b.skins) || b.skins.length > 32 || new Set(b.skins).size !== b.skins.length) bad('bundle ' + b.id + ': skins must be a list of different skin ids');
    for (const id of b.skins) {
      if (typeof id !== 'string' || !sk.has(id)) bad('bundle ' + b.id + ': skin ' + id + ' is not in the catalog skins');
      inBundle.add(id);
    }
    if (!b.gems && !b.skins.length) bad('bundle ' + b.id + ': needs gems or skins');
    if (b.once !== undefined && typeof b.once !== 'boolean') bad('bundle ' + b.id + ': once must be true or false');
    if (typeof b.description !== 'string' || !b.description || b.description.length > 128) bad('bundle ' + b.id + ': description must be 1-128 characters');
    if (!b.prices || typeof b.prices !== 'object' || !Number.isSafeInteger(b.prices.USD)) bad('bundle ' + b.id + ': needs a USD price');
    for (const [cur, amt] of Object.entries(b.prices)) {
      if (!/^[A-Z]{3}$/.test(cur) || !Number.isSafeInteger(amt) || amt <= 0) bad('bundle ' + b.id + ': prices are {CUR: hundredths}');
      if (cur === 'IDR' && amt % 100) bad('bundle ' + b.id + ': IDR must be whole rupiah');
    }
  }
  for (const s of c.skins) if (s.gems === undefined && !inBundle.has(s.id)) bad('skin ' + s.id + ': without a gem price it must be in a bundle');
  return c;
}

/* ----- helpers ----- */
const iso = (ms) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z'); // RFC 3339 UTC, as GetReport takes it
const isObj = (v) => !!v && typeof v === 'object' && !Array.isArray(v);
const sameId = (a, b) => a === undefined || a === null || String(a) === String(b);
// Steam ids are uint64: quote bare numbers before JSON.parse so they keep every digit.
const quoteIds = (txt) => txt.replace(/"(orderid|transid|steamid|ownersteamid)"\s*:\s*(\d+)/g, '"$1":"$2"');
function parseBool(v, d) {
  if (v === undefined || v === null || v === '') return d;
  if (typeof v === 'boolean') return v;
  return !/^(0|false|no|off)$/i.test(String(v).trim());
}
function readPem(v) {
  if (!v) return null;
  if (Buffer.isBuffer(v)) return v;
  const s = String(v);
  return s.includes('-----BEGIN') ? s : fs.readFileSync(s);
}

// Make a rename or a new file in dir survive a power loss (not possible on Windows, where it is skipped).
function syncDir(dir) {
  if (process.platform === 'win32') return;
  const fd = fs.openSync(dir, 'r');
  try { fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
}
function writeFileSynced(file, data, mode, flag) {
  const fd = fs.openSync(file, flag || 'w', mode);
  try { fs.writeFileSync(fd, data); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
}
function writeJsonAtomic(file, obj) {
  const tmp = file + '.tmp';
  writeFileSynced(tmp, JSON.stringify(obj), 0o600);
  fs.renameSync(tmp, file);
  syncDir(path.dirname(file));
}
// Rate-limit key of an address: IPv4 as is, IPv6 by its /64 prefix (one customer usually gets a whole /64).
function rateKeyOf(ip) {
  if (!ip.includes(':')) return ip;
  let a = ip.split('%')[0];
  const dbl = a.indexOf('::');
  let parts;
  if (dbl >= 0) {
    const head = a.slice(0, dbl) ? a.slice(0, dbl).split(':') : [];
    const tail = a.slice(dbl + 2) ? a.slice(dbl + 2).split(':') : [];
    parts = head.concat(Array(Math.max(0, 8 - head.length - tail.length)).fill('0'), tail);
  } else parts = a.split(':');
  return parts.slice(0, 4).map((x) => (parseInt(x, 16) || 0).toString(16)).join(':') + '::/64';
}

/* ----- server ----- */
function createServer(opts = {}) {
  const env = process.env;
  const pick = (k, e, d) => (opts[k] !== undefined && opts[k] !== null ? opts[k] : (env[e] !== undefined && env[e] !== '' ? env[e] : d));
  const steamKey = String(pick('steamKey', 'STEAM_KEY', '')).trim();
  const appid = String(pick('appid', 'STEAM_APPID', '')).trim();
  if (appid && !/^\d{1,10}$/.test(appid)) throw new Error('STEAM_APPID must be a number');
  const sandbox = parseBool(pick('sandbox', 'SHOP_SANDBOX', true), true);
  const port = Number(pick('port', 'SHOP_PORT', 8443));
  const certPem = readPem(pick('tlsCert', 'SHOP_TLS_CERT', ''));
  const keyPem = readPem(pick('tlsKey', 'SHOP_TLS_KEY', ''));
  if (!!certPem !== !!keyPem) throw new Error('SHOP_TLS_CERT and SHOP_TLS_KEY must be set together');
  const tls = !!certPem;
  const dataDir = path.resolve(String(pick('dataDir', 'SHOP_DATA', path.join(__dirname, 'data'))));
  const steamApi = String(pick('steamApi', 'SHOP_STEAM_API', 'https://partner.steam-api.com')).replace(/\/+$/, '');
  if (!/^https?:\/\/[^\s/]+$/.test(steamApi)) throw new Error('SHOP_STEAM_API must be a base URL like https://partner.steam-api.com');
  const identity = String(pick('identity', 'SHOP_IDENTITY', 'burrowlight-shop'));
  const now = typeof opts.now === 'function' ? () => Number(opts.now()) : Date.now;
  const timers = opts.timers !== false && !opts.noTimers;
  const sweepMs = Number(opts.sweepMs ?? opts.sweepInterval ?? 120e3);
  const reportMs = Number(opts.reportMs ?? opts.reportInterval ?? 600e3);
  const steamTimeout = Number(opts.steamTimeout ?? 10e3);
  // Per session token: 60 a minute. Per IP: much higher, because many players can share one address
  // (mobile carrier NAT, internet cafes). Signing in costs two Steam calls, so it has its own per-IP limit.
  const rateLimit = Number(opts.rateLimit ?? 60);
  const ipRateLimit = Number(opts.ipRateLimit ?? 600);
  const sessionRateLimit = Number(opts.sessionRateLimit ?? 30);
  // Plain HTTP (tests, no certificate) only ever listens on 127.0.0.1.
  const host = tls ? (opts.host !== undefined ? opts.host : undefined) : '127.0.0.1';
  const catalog = loadCatalog(opts.catalog || path.join(__dirname, 'catalog.json'));
  const micro = sandbox ? 'ISteamMicroTxnSandbox' : 'ISteamMicroTxn';
  // What an order is for: a gem pack or a bundle (both are Steam items, bought the same way).
  const offerOf = (id) => catalog.packs.find((x) => x.id === id) || catalog.bundles.find((x) => x.id === id) || null;
  const bundleOf = (id) => catalog.bundles.find((x) => x.id === id) || null;
  // Gem price of a skin (0 for a bundle-only skin such as the Prism Suit).
  const skinPrice = (id) => { const s = catalog.skins.find((x) => x.id === id); return s && Number.isSafeInteger(s.gems) ? s.gems : 0; };
  const configured = !!(steamKey && appid);

  const sink = typeof opts.log === 'function' ? opts.log : (opts.quiet ? () => {} : (s) => console.log(s));
  // Belt and braces: the key is never passed to log(), and is cut out if it ever were.
  const log = (s) => { let t = String(s); if (steamKey.length >= 4) t = t.split(steamKey).join('[key]'); sink(t); };

  /* data folder, signing key, db */
  // opts.failWrite (tests only): return true to make this db write fail like a full disk would.
  const failWrite = typeof opts.failWrite === 'function' ? opts.failWrite : null;
  fs.mkdirSync(dataDir, { recursive: true, mode: 0o700 });
  const keyFile = path.join(dataDir, 'sign_key.pem');
  const dbFile = path.join(dataDir, 'db.json');
  const ledgerFile = path.join(dataDir, 'ledger.jsonl');
  let privateKey;
  if (!fs.existsSync(keyFile)) {
    // A lost key would make every shipped app reject new entitlements: never replace it silently.
    if (fs.existsSync(dbFile) || (fs.existsSync(ledgerFile) && fs.statSync(ledgerFile).size > 0)) {
      throw new Error('sign_key.pem is missing in ' + dataDir + ' but the shop has data; restore sign_key.pem from a backup');
    }
    const pem = crypto.generateKeyPairSync('ed25519').privateKey.export({ type: 'pkcs8', format: 'pem' });
    try { writeFileSynced(keyFile, pem, 0o600, 'wx'); syncDir(dataDir); } catch (e) { if (e.code !== 'EEXIST') throw e; }
  }
  privateKey = crypto.createPrivateKey(fs.readFileSync(keyFile));
  if (privateKey.asymmetricKeyType !== 'ed25519') throw new Error('sign_key.pem is not an Ed25519 key');
  const publicKeyPem = crypto.createPublicKey(privateKey).export({ type: 'spki', format: 'pem' });

  let db;
  if (fs.existsSync(dbFile)) {
    try { db = JSON.parse(fs.readFileSync(dbFile, 'utf8')); } catch (e) {
      throw new Error('db.json in ' + dataDir + ' is damaged; restore it from a backup (refusing to start with an empty shop)');
    }
  } else if (fs.existsSync(ledgerFile) && fs.statSync(ledgerFile).size > 0) {
    throw new Error('db.json is missing in ' + dataDir + ' but ledger.jsonl has entries; restore db.json (refusing to reset players)');
  }
  const fresh = !db;
  // Sandbox and live never share a data folder: sandbox gems were never paid for.
  if (!fresh && isObj(db) && typeof db.sandbox === 'boolean' && db.sandbox !== sandbox) {
    const m = (b) => (b ? 'sandbox (SHOP_SANDBOX=1)' : 'live (SHOP_SANDBOX=0)');
    throw new Error('db.json in ' + dataDir + ' belongs to the ' + m(db.sandbox) + ' shop, but this server is set to ' + m(sandbox) +
      '. Sandbox and live must never share data: use a separate SHOP_DATA folder for live (it gets its own sign_key.pem; put its public key in shop.json)');
  }
  const unmarked = !fresh && !(isObj(db) && typeof db.sandbox === 'boolean');
  db = normalizeDb(db);
  if (fresh || unmarked) writeDb(db);
  try { fs.unlinkSync(dbFile + '.tmp'); } catch (e) { /* none left over */ }

  function normalizeDb(d) {
    if (!isObj(d)) d = {};
    if (!isObj(d.players)) d.players = {};
    for (const id of Object.keys(d.players)) {
      const p = d.players[id];
      if (!isObj(p)) { d.players[id] = { gems: 0, owned: [], since: now() }; continue; }
      if (!Number.isSafeInteger(p.gems)) p.gems = 0;
      if (!Array.isArray(p.owned)) p.owned = [];
      if (!Number.isFinite(p.since)) p.since = now();
    }
    if (!isObj(d.orders)) d.orders = {};
    if (typeof d.reportTime !== 'string' || isNaN(Date.parse(d.reportTime))) d.reportTime = iso(now());
    if (typeof d.reportTimeCb !== 'string' || isNaN(Date.parse(d.reportTimeCb))) d.reportTimeCb = d.reportTime;
    if (typeof d.sandbox !== 'boolean') d.sandbox = sandbox;
    return d;
  }
  function writeDb(obj) {
    if (failWrite && failWrite(obj)) throw Object.assign(new Error('write failed (test)'), { code: 'EIO' });
    writeJsonAtomic(dbFile, obj);
  }

  /* One queue for every db change. fn(draft, tx) edits a copy; it is saved (one atomic write)
     and swapped in only if fn finishes and sets tx.dirty, so a failed write changes nothing. */
  let chain = Promise.resolve();
  function mutate(fn) {
    const run = () => {
      const draft = structuredClone(db);
      const lines = [];
      const tx = { dirty: false, ledger: (e) => lines.push(Object.assign({ t: iso(now()) }, e)) };
      const value = fn(draft, tx);
      if (tx.dirty) {
        writeDb(draft);
        db = draft;
        if (lines.length) {
          try { fs.appendFileSync(ledgerFile, lines.map((l) => JSON.stringify(l)).join('\n') + '\n', { mode: 0o600 }); }
          catch (e) { log('ledger write failed: ' + (e.code || e.name)); }
        }
      }
      return value;
    };
    const p = chain.then(run);
    chain = p.catch(() => {});
    return p;
  }

  /* One lock per order for the Steam flow (finalize, query), shared by confirm, status, sweep, report. */
  const locks = new Map();
  function withOrder(id, fn) {
    const prev = locks.get(id) || Promise.resolve();
    const p = prev.then(() => fn());
    const tail = p.catch(() => {});
    locks.set(id, tail);
    tail.then(() => { if (locks.get(id) === tail) locks.delete(id); });
    return p;
  }

  /* ----- Steam Web API ----- */
  // -> {kind:'ok', params} | {kind:'fail', code} (Steam said no) | {kind:'error', why} (no usable answer)
  async function steam(iface, method, ver, params, post) {
    const url = steamApi + '/' + iface + '/' + method + '/v' + ver + '/';
    const form = new URLSearchParams();
    for (const [k, v] of Object.entries(params)) form.append(k, String(v));
    let res, text;
    try {
      const init = { signal: AbortSignal.timeout(steamTimeout), headers: { accept: 'application/json' } };
      if (post) {
        init.method = 'POST';
        init.headers['content-type'] = 'application/x-www-form-urlencoded';
        init.body = form.toString();
        res = await fetch(url, init);
      } else {
        res = await fetch(url + '?' + form.toString(), init);
      }
      text = await res.text();
    } catch (e) {
      const why = e && (e.name === 'TimeoutError' || e.name === 'AbortError') ? 'timeout' : 'network';
      log('steam ' + method + ' ' + why);
      return { kind: 'error', why };
    }
    if (!res.ok) { log('steam ' + method + ' http ' + res.status); return { kind: 'error', why: 'http' }; }
    let j;
    try { j = JSON.parse(quoteIds(text)); } catch (e) { log('steam ' + method + ' bad json'); return { kind: 'error', why: 'json' }; }
    const r = j && j.response;
    if (!isObj(r)) { log('steam ' + method + ' bad reply'); return { kind: 'error', why: 'shape' }; }
    const fail = (err) => {
      const code = err && Number.isFinite(Number(err.errorcode)) ? Number(err.errorcode) : 0;
      log('steam ' + method + ' failure ' + code);
      return { kind: 'fail', code };
    };
    if (method === 'AuthenticateUserTicket') {
      if (r.error) return fail(r.error);
      if (isObj(r.params) && r.params.result === 'OK') return { kind: 'ok', params: r.params };
      if (isObj(r.params) && r.params.error) return fail(r.params.error);
      log('steam ' + method + ' bad reply');
      return { kind: 'error', why: 'shape' };
    }
    if (r.result === 'OK' && isObj(r.params)) return { kind: 'ok', params: r.params };
    if (r.result === 'Failure' || r.error) return fail(r.error);
    log('steam ' + method + ' bad reply');
    return { kind: 'error', why: 'shape' };
  }

  // QueryTxn, checked against our own order: anything that does not match is no answer.
  async function queryTxn(oid, order) {
    const q = await steam(micro, 'QueryTxn', 3, { key: steamKey, appid, orderid: oid }, false);
    if (q.kind !== 'ok') return q;
    const p = q.params;
    if (!sameId(p.orderid, oid) || !sameId(p.steamid, order.steamid) || typeof p.status !== 'string') {
      log('steam QueryTxn reply does not match order ' + oid);
      return { kind: 'error', why: 'mismatch' };
    }
    const pack = offerOf(order.pack);
    const it = Array.isArray(p.items) && p.items[0];
    if (it && pack && it.itemid !== undefined && String(it.itemid) !== String(pack.itemid)) {
      log('steam QueryTxn item does not match order ' + oid);
      return { kind: 'error', why: 'mismatch' };
    }
    return { kind: 'ok', status: p.status, params: p };
  }

  /* ----- order state changes (all through mutate) ----- */
  function credit(oid, transid, via) {
    return mutate((d, tx) => {
      const o = d.orders[oid];
      if (!o) return null;
      if (o.credited || o.status !== 'pending') return o.status;
      const t = now();
      const p = d.players[o.steamid] || (d.players[o.steamid] = { gems: 0, owned: [], since: t });
      p.gems += o.gems;
      // A bundle also brings its suits; one the player already owns is paid back as its gem price.
      // What the order granted is saved on it in this same write, so a refund takes back exactly that.
      let grant = null;
      if (o.bundle) {
        const b = bundleOf(o.pack);
        grant = { skins: [], back: 0 };
        for (const id of (b ? b.skins : [])) {
          if (p.owned.includes(id)) grant.back += skinPrice(id);
          else { p.owned.push(id); grant.skins.push(id); }
        }
        p.gems += grant.back;
        o.grant = grant;
      }
      o.status = 'done';
      o.credited = t;
      o.updated = t;
      if (transid !== undefined && transid !== null && String(transid).length <= 24) o.transid = String(transid);
      tx.dirty = true;
      const line = { steamid: o.steamid, kind: 'credit', orderid: oid, pack: o.pack, gems: o.gems + (grant ? grant.back : 0), balance: p.gems, via };
      if (grant) { line.skins = grant.skins; line.back = grant.back; }
      tx.ledger(line);
      return 'done';
    }).then((st) => { if (st === 'done') log('order ' + oid + ' credited (' + via + ')'); return st; });
  }
  function endOrder(oid, status, why) {
    return mutate((d, tx) => {
      const o = d.orders[oid];
      if (!o) return null;
      if (o.status !== 'pending') return o.status;
      o.status = status;
      o.updated = now();
      if (why) o.why = why;
      tx.dirty = true;
      return status;
    });
  }

  // Finalize an order Steam says the player authorized, then credit it once.
  // Must run inside withOrder(oid).
  async function finalize(oid, via) {
    const o = db.orders[oid];
    if (!o || o.status !== 'pending') return o ? o.status : null;
    // Remember that money may have moved: such an order is never expired on an unclear reply.
    // A once-per-account bundle (Starter) is never finalized when the player already has one done, or another one whose
    // finalize already started: no money moves for an approved but unfinalized order, so two Starter orders opened at the
    // same time cannot both be charged. Checked and marked in one serialized step. An order that was already sent to
    // FinalizeTxn (fin) is always finished normally, because its money may have moved.
    const go = await mutate((d, tx) => {
      const x = d.orders[oid];
      if (!x || x.status !== 'pending') return x ? x.status : null;
      const b = x.bundle ? bundleOf(x.pack) : null;
      if (b && b.once && !x.fin && Object.keys(d.orders).some((k) => {
        const y = d.orders[k];
        return k !== oid && y.steamid === x.steamid && y.pack === x.pack && (y.status === 'done' || (y.status === 'pending' && y.fin));
      })) {
        x.status = 'canceled'; x.why = 'once'; x.updated = now(); tx.dirty = true;
        return 'canceled';
      }
      x.fin = (x.fin || 0) + 1; x.updated = now(); tx.dirty = true;
      return true;
    });
    if (go !== true) { if (go === 'canceled') log('order ' + oid + ' canceled: ' + o.pack + ' is once per account'); return go; }
    const f = await steam(micro, 'FinalizeTxn', 2, { key: steamKey, orderid: oid, appid }, true);
    if (f.kind === 'ok' && sameId(f.params.orderid, oid)) return credit(oid, f.params.transid, via);
    // Failed, timed out or odd reply: only Steam's own record decides.
    const q = await queryTxn(oid, o);
    if (q.kind !== 'ok') return 'pending';
    if (q.status === 'Succeeded') return credit(oid, q.params.transid, via + '/query');
    if (ENDED.has(q.status)) return endOrder(oid, 'canceled', q.status);
    return 'pending'; // Init or Approved: not paid yet; the sweep tries again
  }

  // Check a pending order with QueryTxn (web flow, sweep). Must run inside withOrder(oid).
  async function resolvePending(oid, via) {
    const o = db.orders[oid];
    if (!o || o.status !== 'pending') return o ? o.status : null;
    const q = await queryTxn(oid, o);
    const old = now() - o.created > EXPIRE_MS;
    if (q.kind !== 'ok') {
      // Steam still does not know the order after a day (InitTxn never reached it) and we never
      // sent FinalizeTxn for it: expire it. Anything else stays pending and is asked again.
      if (q.kind === 'fail' && old && !o.fin) return endOrder(oid, 'expired', 'unknown');
      return 'pending';
    }
    if (q.status === 'Approved') return finalize(oid, via);
    if (q.status === 'Succeeded') return credit(oid, q.params.transid, via);
    if (ENDED.has(q.status)) return endOrder(oid, 'canceled', q.status);
    if (q.status === 'Init' && old) return endOrder(oid, 'expired', 'Init');
    return 'pending';
  }

  /* ----- wallet, store ----- */
  function wallet(steamid) {
    const p = db.players[steamid];
    const gems = p ? p.gems : 0;
    const owned = p ? p.owned.slice() : [];
    const pStr = Buffer.from(JSON.stringify({ steamid, owned, gems, t: now() }), 'utf8').toString('base64');
    const s = crypto.sign(null, Buffer.from(pStr), privateKey).toString('base64');
    return { gems, owned, ent: { p: pStr, s } };
  }
  function currencyOf(c) {
    const cur = typeof c === 'string' ? c.trim().toUpperCase() : '';
    return /^[A-Z]{3}$/.test(cur) && catalog.packs.concat(catalog.bundles).every((p) => Number.isSafeInteger(p.prices[cur])) ? cur : 'USD';
  }
  // A 'once' bundle (Starter) the player already bought: a done order for it (a refunded one does not count).
  const boughtOnce = (d, steamid, id) => Object.values(d.orders).some((x) => x.steamid === steamid && x.pack === id && x.status === 'done');
  function store(cur, steamid) {
    const p = db.players[steamid];
    return {
      packs: catalog.packs.map((x) => ({ id: x.id, gems: x.gems, amount: x.prices[cur], currency: cur })),
      // Only skins with a gem price: a bundle-only skin (Prism) is listed in its bundle.
      skins: catalog.skins.filter((x) => Number.isSafeInteger(x.gems)).map((x) => ({ id: x.id, gems: x.gems })),
      bundles: catalog.bundles.map((b) => ({ id: b.id, gems: b.gems, skins: b.skins.slice(), amount: b.prices[cur], currency: cur,
        once: b.once === true, bought: b.once === true && !!p && boughtOnce(db, steamid, b.id) })),
    };
  }

  /* ----- sessions and rate limits (memory only) ----- */
  const sessions = new Map();     // token -> session
  const bySteamId = new Map();    // steamid -> token: one live session per player
  // Two maps swapped once a minute: a key not used for two minutes is dropped without scanning.
  let hits = new Map(), oldHits = new Map(), swapAt = now();
  function limited(key, max) {
    const t = now();
    if (t - swapAt >= RATE_MS || t < swapAt) { oldHits = t - swapAt >= 2 * RATE_MS || t < swapAt ? new Map() : hits; hits = new Map(); swapAt = t; }
    let h = hits.get(key);
    if (!h) { h = oldHits.get(key); if (h) { oldHits.delete(key); hits.set(key, h); } }
    if (!h || t - h.start >= RATE_MS || t < h.start) { h = { start: t, n: 0 }; hits.set(key, h); }
    h.n++;
    return h.n > max;
  }
  function sessionOf(req) {
    const h = req.headers.authorization;
    const m = typeof h === 'string' && /^Bearer ([0-9a-f]{64})$/.exec(h);
    if (!m) return null;
    const s = sessions.get(m[1]);
    if (!s) return null;
    if (now() >= s.exp) { dropSession(m[1]); return null; }
    return s;
  }
  function dropSession(token) {
    const s = sessions.get(token);
    sessions.delete(token);
    if (s && bySteamId.get(s.steamid) === token) bySteamId.delete(s.steamid);
  }
  function addSession(s) {
    const t = now();
    // A new sign-in replaces the player's old token, so the table is bounded by the number of players.
    const old = bySteamId.get(s.steamid);
    if (old) dropSession(old);
    if (sessions.size > 50000) for (const [k, v] of sessions) if (t >= v.exp) dropSession(k);
    if (sessions.size > 100000) throw new ApiError('rate');
    const token = crypto.randomBytes(32).toString('hex');
    sessions.set(token, Object.assign(s, { token, exp: t + TOKEN_MS }));
    bySteamId.set(s.steamid, token);
    return token;
  }

  /* ----- input checks ----- */
  const orderIdOf = (b) => {
    if (typeof b.orderid !== 'string' || !/^\d{1,20}$/.test(b.orderid)) throw new ApiError('badreq');
    return b.orderid;
  };
  function ownOrder(oid, sess) {
    const o = db.orders[oid];
    if (!o || o.steamid !== sess.steamid) throw new ApiError('notfound');
    return o;
  }
  const needSteam = () => { if (!configured) throw new ApiError('steam', 503); };
  const pubStatus = (st) => (st === 'done' ? 'done' : st === 'pending' ? 'pending' : 'canceled');

  /* ----- endpoints ----- */
  const routes = {
    '/v1/session': { method: 'POST', auth: false, async fn({ body, ip }) {
      const ticket = body.ticket;
      if (typeof ticket !== 'string' || ticket.length < 2 || ticket.length > 5120 || ticket.length % 2 || !/^[0-9a-fA-F]+$/.test(ticket)) throw new ApiError('badreq');
      if (body.lang !== undefined && (typeof body.lang !== 'string' || !LANGS.includes(body.lang))) throw new ApiError('badreq');
      needSteam();
      const a = await steam('ISteamUserAuth', 'AuthenticateUserTicket', 1, { key: steamKey, appid, ticket, identity }, false);
      if (a.kind === 'error') throw new ApiError('steam');
      if (a.kind === 'fail') throw new ApiError('auth');
      const steamid = a.params.steamid;
      if (typeof steamid !== 'string' || !/^\d{1,20}$/.test(steamid) || /^0+$/.test(steamid)) throw new ApiError('auth');
      if (a.params.publisherbanned === true || a.params.publisherbanned === 'true') throw new ApiError('auth', 403);
      const u = await steam(micro, 'GetUserInfo', 2, { key: steamKey, steamid, appid }, false);
      const canBuy = u.kind === 'ok' && u.params.status !== 'Locked';
      const currency = currencyOf(u.kind === 'ok' ? u.params.currency : '');
      // No player record yet: it is made on the first buy or unlock (looking at the shop leaves no trace).
      const token = addSession({ steamid, currency, canBuy, lang: body.lang || 'en', ip });
      return { steamid, body: { token, steamid, currency, canBuy, store: store(currency, steamid), wallet: wallet(steamid) } };
    } },

    '/v1/wallet': { method: 'GET', auth: true, async fn({ sess }) {
      return { body: { wallet: wallet(sess.steamid) } };
    } },

    '/v1/buy': { method: 'POST', auth: true, async fn({ body, sess, ip }) {
      if (typeof body.pack !== 'string' || body.pack.length > 16) throw new ApiError('badreq');
      if (body.web !== undefined && typeof body.web !== 'boolean') throw new ApiError('badreq');
      const pack = offerOf(body.pack);
      if (!pack) throw new ApiError('pack');
      const isBundle = !!bundleOf(pack.id);
      if (!sess.canBuy) throw new ApiError('locked');
      needSteam();
      const web = body.web === true;
      const cur = sess.currency;
      const amount = pack.prices[cur];
      // New order id: 63 random bits, never one the db has seen. Saved as pending before Steam hears of it.
      const oid = await mutate((d, tx) => {
        const t = now();
        let open = 0, day = 0;
        for (const k in d.orders) {
          const x = d.orders[k];
          if (x.steamid !== sess.steamid) continue;
          if (x.status === 'pending') open++;
          if (t - x.created < 24 * 3600e3) day++;
        }
        if (isBundle) {
          const pl = d.players[sess.steamid];
          if (pack.once && boughtOnce(d, sess.steamid, pack.id)) return { err: 'once' };
          if (pack.skins.length && pl && pack.skins.every((s) => pl.owned.includes(s))) return { err: 'owned' };
        }
        if (open >= MAX_PENDING || day >= MAX_DAY) return null;
        let id;
        do { id = (crypto.randomBytes(8).readBigUInt64BE() & 0x7fffffffffffffffn).toString(); } while (id === '0' || d.orders[id]);
        if (!d.players[sess.steamid]) d.players[sess.steamid] = { gems: 0, owned: [], since: t };
        d.orders[id] = { steamid: sess.steamid, pack: pack.id, gems: pack.gems, currency: cur, amount, status: 'pending', transid: null, created: t, updated: t, web };
        if (isBundle) d.orders[id].bundle = true;
        tx.dirty = true;
        return id;
      });
      if (oid && oid.err) throw new ApiError(oid.err);
      if (!oid) throw new ApiError('rate');
      const params = {
        key: steamKey, orderid: oid, steamid: sess.steamid, appid, itemcount: 1, language: 'en', currency: cur,
        'itemid[0]': pack.itemid, 'qty[0]': 1, 'amount[0]': amount, 'description[0]': pack.description.slice(0, 128),
      };
      if (web) { params.usersession = 'web'; params.ipaddress = ip; }
      const r = await withOrder(oid, async () => {
        const x = await steam(micro, 'InitTxn', 3, params, true);
        if (x.kind === 'fail') await endOrder(oid, 'canceled', 'init'); // Steam said no: no transaction exists
        const transid = x.kind === 'ok' ? x.params.transid : null;
        if (transid !== undefined && transid !== null && String(transid).length <= 24 && sameId(x.params.orderid, oid)) {
          await mutate((d, tx) => { const o = d.orders[oid]; if (o && !o.transid) { o.transid = String(transid); o.updated = now(); tx.dirty = true; } });
        }
        return x;
      });
      if (r.kind !== 'ok' || !sameId(r.params.orderid, oid)) throw new ApiError('steam'); // a lost reply stays pending; the sweep settles it
      const out = { orderid: oid };
      if (web) {
        const u = r.params.steamurl;
        if (typeof u !== 'string' || u.length > 2048 || !/^https:\/\/[^\s]+$/.test(u)) throw new ApiError('steam');
        out.steamurl = u;
      }
      log('order ' + oid + ' created (' + pack.id + ', ' + cur + (web ? ', web' : '') + ')');
      return { body: out };
    } },

    '/v1/confirm': { method: 'POST', auth: true, async fn({ body, sess }) {
      const oid = orderIdOf(body);
      if (typeof body.authorized !== 'boolean') throw new ApiError('badreq');
      ownOrder(oid, sess);
      const st = await withOrder(oid, async () => {
        const o = db.orders[oid];
        if (o.status !== 'pending') return o.status;
        if (!body.authorized) return endOrder(oid, 'canceled', 'declined');
        needSteam();
        return finalize(oid, 'confirm');
      });
      // Done, or ended without gems (declined, Steam said Failed, expired, refunded): a final answer, so 200 with
      // status (the app then reports 'canceled'). Only a still-pending order (Steam unclear) is a 5xx the app retries.
      if (!body.authorized || (st && st !== 'pending')) return { body: { wallet: wallet(sess.steamid), status: pubStatus(st) } };
      throw new ApiError('steam');
    } },

    '/v1/status': { method: 'POST', auth: true, async fn({ body, sess }) {
      const oid = orderIdOf(body);
      ownOrder(oid, sess);
      const st = await withOrder(oid, async () => {
        if (db.orders[oid].status !== 'pending' || !configured) return db.orders[oid].status;
        return resolvePending(oid, 'status');
      });
      return { body: { status: pubStatus(st), wallet: wallet(sess.steamid) } };
    } },

    '/v1/unlock': { method: 'POST', auth: true, async fn({ body, sess }) {
      if (typeof body.skin !== 'string' || body.skin.length > 32) throw new ApiError('badreq');
      const skin = catalog.skins.find((s) => s.id === body.skin);
      if (!skin || !Number.isSafeInteger(skin.gems)) throw new ApiError('skin'); // no gem price (Prism): only in its bundle
      const r = await mutate((d, tx) => {
        const p = d.players[sess.steamid] || (d.players[sess.steamid] = { gems: 0, owned: [], since: now() });
        if (p.owned.includes(skin.id)) return 'owned';
        if (p.gems < skin.gems) return 'gems';
        p.gems -= skin.gems;
        p.owned.push(skin.id);
        tx.dirty = true;
        tx.ledger({ steamid: sess.steamid, kind: 'unlock', skin: skin.id, gems: -skin.gems, balance: p.gems });
        return 'ok';
      });
      if (r === 'gems') throw new ApiError('gems');
      return { body: { wallet: wallet(sess.steamid) } };
    } },
  };

  /* ----- HTTP ----- */
  function readJson(req) {
    return new Promise((resolve, reject) => {
      const ct = String(req.headers['content-type'] || '');
      if (ct && !/^application\/json\s*(;|$)/i.test(ct)) { req.resume(); return reject(new ApiError('badreq', 415)); }
      const len = req.headers['content-length'];
      if (len !== undefined && !(Number(len) <= MAX_BODY)) { req.resume(); return reject(new ApiError('badreq', 413)); }
      const chunks = [];
      let size = 0, done = false;
      req.on('data', (c) => {
        if (done) return;
        size += c.length;
        if (size > MAX_BODY) { done = true; chunks.length = 0; reject(new ApiError('badreq', 413)); } else chunks.push(c);
      });
      req.on('end', () => {
        if (done) return;
        done = true;
        let j;
        try { j = JSON.parse(Buffer.concat(chunks).toString('utf8')); } catch (e) { return reject(new ApiError('badreq')); }
        if (!isObj(j)) return reject(new ApiError('badreq'));
        resolve(j);
      });
      req.on('error', () => { if (!done) { done = true; reject(new ApiError('badreq')); } });
    });
  }
  const ipOf = (req) => String(req.socket.remoteAddress || '').replace(/^::ffff:/, '');

  async function handle(req, res) {
    const t0 = process.hrtime.bigint();
    const p = String(req.url || '').split('?')[0];
    const route = Object.prototype.hasOwnProperty.call(routes, p) ? routes[p] : null;
    let steamid = null;
    const send = (status, obj) => {
      if (res.headersSent) return;
      const body = JSON.stringify(obj);
      // An unread rest of a too-large body is drained by Node (bounded by requestTimeout).
      const h = { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', 'content-length': Buffer.byteLength(body) };
      res.writeHead(status, h);
      res.end(body);
      const ms = Number(process.hrtime.bigint() - t0) / 1e6;
      log(iso(now()) + ' ' + req.method + ' ' + (route ? p : '-') + ' ' + status + ' ' + ms.toFixed(0) + 'ms ' + (steamid || '-'));
    };
    try {
      const ip = ipOf(req);
      const rk = rateKeyOf(ip);
      if (limited('ip:' + rk, ipRateLimit)) { req.resume(); return send(429, { error: 'rate' }); }
      if (!route) { req.resume(); return send(404, { error: 'notfound' }); }
      // Without the Steam key nothing can work: every endpoint says so (deploy/shop.sh leaves the service like this at first).
      if (!configured) { req.resume(); return send(503, { error: 'steam' }); }
      if (route.method === req.method && !route.auth && limited('sip:' + rk, sessionRateLimit)) { req.resume(); return send(429, { error: 'rate' }); }
      if (req.method !== route.method) { req.resume(); return send(405, { error: 'badreq' }); }
      let sess = null;
      if (route.auth) {
        sess = sessionOf(req);
        if (!sess) { req.resume(); return send(401, { error: 'auth' }); }
        steamid = sess.steamid;
        if (limited('sid:' + sess.steamid, rateLimit)) { req.resume(); return send(429, { error: 'rate' }); }
      }
      let body = {};
      if (route.method === 'POST') body = await readJson(req); else req.resume();
      const out = await route.fn({ req, body, sess, ip });
      if (out.steamid) steamid = out.steamid;
      send(200, out.body);
    } catch (e) {
      if (e instanceof ApiError) return send(e.status, { error: e.code });
      log('error in ' + (route ? p : '-') + ': ' + (e && (e.code || e.name)));
      send(500, { error: 'steam' });
    }
  }

  const srv = tls
    ? https.createServer({ cert: certPem, key: keyPem, minVersion: 'TLSv1.2' }, handle)
    : http.createServer(handle);
  srv.headersTimeout = 10e3;
  srv.requestTimeout = 15e3;
  srv.keepAliveTimeout = 5e3;
  srv.on('clientError', (err, socket) => { try { socket.destroy(); } catch (e) { /* gone */ } });

  /* ----- background jobs ----- */
  let sweeping = null, reporting = null;
  const tmr = [];
  function runSweep() {
    if (!configured) return Promise.resolve({ checked: 0 });
    if (sweeping) return sweeping;
    sweeping = (async () => {
      const t = now();
      const ids = Object.keys(db.orders).filter((id) => db.orders[id].status === 'pending' && t - db.orders[id].created > PENDING_MS);
      const out = { checked: ids.length, done: 0, canceled: 0, expired: 0 };
      for (const id of ids) {
        try {
          const st = await withOrder(id, () => resolvePending(id, 'sweep'));
          if (out[st] !== undefined) out[st]++;
        } catch (e) { log('sweep error on ' + id + ': ' + (e && (e.code || e.name))); }
      }
      // Orders that ended without money (never finalized, never credited) are deleted after 7 days.
      const stale = (o, t2) => (o.status === 'canceled' || o.status === 'expired') && !o.fin && !o.credited && t2 - (o.updated || o.created || 0) > PURGE_MS;
      out.purged = 0;
      if (Object.keys(db.orders).some((id) => stale(db.orders[id], now()))) {
        out.purged = await mutate((d, tx) => {
          const t2 = now();
          let n = 0;
          for (const id of Object.keys(d.orders)) if (stale(d.orders[id], t2) && !locks.has(id)) { delete d.orders[id]; n++; }
          if (n) tx.dirty = true;
          return n;
        });
      }
      return out;
    })().finally(() => { sweeping = null; });
    return sweeping;
  }

  // Take the gems of a refunded or charged-back order back, once (recorded in order.refund).
  function refundOrder(oid, ro) {
    return withOrder(oid, () => mutate((d, tx) => {
      const o = d.orders[oid];
      if (!o || o.refund) return false;
      if (ro.steamid !== undefined && String(ro.steamid) !== o.steamid) { log('report: steamid does not match order ' + oid); return false; }
      const t = now();
      if (!o.credited) {
        o.refund = { status: ro.status, time: t, gems: 0, skins: [] };
        if (o.status === 'pending') o.status = 'canceled';
        o.updated = t;
        tx.dirty = true;
        return true;
      }
      const p = d.players[o.steamid] || (d.players[o.steamid] = { gems: 0, owned: [], since: t });
      // Exactly what the order granted: its gems, the gems a bundle paid back for suits already owned,
      // and the suits a bundle added (not suits the player had before).
      const g = isObj(o.grant) ? o.grant : null;
      const taken = o.gems + (g && Number.isSafeInteger(g.back) ? g.back : 0);
      const granted = g && Array.isArray(g.skins) ? g.skins.filter((sk) => p.owned.includes(sk)) : [];
      p.gems -= taken;
      const line = { steamid: o.steamid, kind: 'refund', orderid: oid, status: ro.status, gems: -taken, balance: p.gems };
      if (g) { p.owned = p.owned.filter((sk) => !granted.includes(sk)); line.skins = granted; }
      tx.ledger(line);
      // Below 0: the most recently unlocked suits go, each giving its gem price back (a suit with no price is kept: it gives nothing).
      const removed = [];
      for (let i = p.owned.length - 1; p.gems < 0 && i >= 0; i--) {
        const sk = p.owned[i];
        const back = skinPrice(sk);
        if (!back) continue;
        p.owned.splice(i, 1);
        p.gems += back;
        removed.push(sk);
        tx.ledger({ steamid: o.steamid, kind: 'skin_removed', orderid: oid, skin: sk, gems: back, balance: p.gems });
      }
      if (p.gems < 0) { tx.ledger({ steamid: o.steamid, kind: 'floor', orderid: oid, gems: -p.gems, balance: 0 }); p.gems = 0; }
      o.refund = { status: ro.status, time: t, gems: taken, skins: removed };
      if (g) o.refund.granted = granted;
      o.status = 'refunded';
      o.updated = t;
      tx.dirty = true;
      return true;
    })).then((did) => { if (did) log('order ' + oid + ' refund applied (' + ro.status + ')'); return did; });
  }

  function runReport() {
    if (!configured) return Promise.resolve({ orders: 0, refunds: 0 });
    if (reporting) return reporting;
    reporting = (async () => {
      const out = { orders: 0, refunds: 0 };
      for (const [type, field] of REPORTS) {
        let time = db[field];
        for (let page = 0; page < 50; page++) {
          const r = await steam(micro, 'GetReport', 5, { key: steamKey, appid, type, time, maxresults: 1000 }, false);
          if (r.kind !== 'ok') break;
          const list = Array.isArray(r.params.orders) ? r.params.orders : [];
          let newest = Date.parse(time);
          let failedAt = null; // a refund that could not be saved: the cursor must not pass it
          for (const ro of list) {
            if (!isObj(ro)) continue;
            out.orders++;
            const t = Date.parse(ro.time);
            if (Number.isFinite(t) && t > newest) newest = t;
            const oid = ro.orderid === undefined || ro.orderid === null ? '' : String(ro.orderid);
            if (!/^\d{1,20}$/.test(oid) || !db.orders[oid] || !REFUNDS.has(ro.status)) continue;
            try { if (await refundOrder(oid, ro)) out.refunds++; } catch (e) {
              log('report error on ' + oid + ': ' + (e && (e.code || e.name)));
              const at = Number.isFinite(t) ? t : Date.parse(time);
              failedAt = failedAt === null ? at : Math.min(failedAt, at);
            }
          }
          // GetReport's time is inclusive: stopping at the failed line reads it again next time (refundOrder is idempotent).
          const next = iso(failedAt === null ? newest : Math.min(newest, failedAt));
          if (Date.parse(next) > Date.parse(db[field])) {
            await mutate((d, tx) => { if (Date.parse(next) > Date.parse(d[field])) { d[field] = next; tx.dirty = true; } });
          }
          if (failedAt !== null || list.length < 1000 || next === time) break;
          time = next;
        }
      }
      return out;
    })().finally(() => { reporting = null; });
    return reporting;
  }

  function startTimers() {
    if (!timers || tmr.length) return;
    const safe = (fn, name) => () => { fn().catch((e) => log(name + ' error: ' + (e && (e.code || e.name)))); };
    if (sweepMs > 0) {
      tmr.push(setTimeout(safe(runSweep, 'sweep'), Math.min(15e3, sweepMs)));
      tmr.push(setInterval(safe(runSweep, 'sweep'), sweepMs));
    }
    if (reportMs > 0) {
      tmr.push(setTimeout(safe(runReport, 'report'), Math.min(20e3, reportMs)));
      tmr.push(setInterval(safe(runReport, 'report'), reportMs));
    }
    for (const t of tmr) if (t.unref) t.unref();
  }

  return {
    publicKeyPem,
    listen(p = port) {
      return new Promise((resolve, reject) => {
        const onErr = (e) => reject(e);
        srv.once('error', onErr);
        srv.listen(p, host, () => {
          srv.off('error', onErr);
          const a = srv.address();
          log('Burrowlight shop listening on ' + (tls ? 'https' : 'http') + '://' + (host || '0.0.0.0') + ':' + a.port +
            (sandbox ? ' (Steam sandbox: no money moves)' : ' (LIVE: real money)'));
          if (!configured) log('WARNING: STEAM_KEY or STEAM_APPID is not set; sign-in and purchases are off until they are.');
          log('Signing public key (shop.json "pub"):\n' + publicKeyPem.trim());
          startTimers();
          resolve(a.port);
        });
      });
    },
    async close() {
      for (const t of tmr) { clearTimeout(t); clearInterval(t); }
      tmr.length = 0;
      await new Promise((resolve) => {
        if (!srv.listening) return resolve();
        srv.close(() => resolve());
        if (srv.closeAllConnections) srv.closeAllConnections();
      });
      await Promise.allSettled([sweeping, reporting, ...locks.values()]);
      await chain;
    },
    runSweep,
    runReport,
  };
}

/* ----- admin: forget a player (run with the service stopped) ----- */
// Deletes the player's record and their finished orders from db.json and writes a {kind:'forget'} ledger line.
// Refuses while the player has gems or skins (unless force) and always while they have an open order
// (money may still move). The ledger keeps its earlier lines: it is the money record.
// -> {ok:true, msg} | {ok:false, msg}
function forgetPlayer({ dataDir, steamid, force = false, now = Date.now } = {}) {
  const dir = path.resolve(String(dataDir || path.join(__dirname, 'data')));
  const id = String(steamid || '');
  if (!/^\d{1,20}$/.test(id)) return { ok: false, msg: 'usage: node server/shop.js --forget <steamid> [--force] (steamid is the 17-digit number)' };
  const dbFile = path.join(dir, 'db.json');
  if (!fs.existsSync(dbFile)) return { ok: false, msg: 'no db.json in ' + dir + ' (set SHOP_DATA to the shop data folder)' };
  let db;
  try { db = JSON.parse(fs.readFileSync(dbFile, 'utf8')); } catch (e) { return { ok: false, msg: 'db.json in ' + dir + ' is damaged; nothing changed' }; }
  if (!isObj(db) || !isObj(db.players) || !isObj(db.orders)) return { ok: false, msg: 'db.json in ' + dir + ' is not a shop database; nothing changed' };
  const p = isObj(db.players[id]) ? db.players[id] : null;
  const mine = Object.keys(db.orders).filter((k) => isObj(db.orders[k]) && db.orders[k].steamid === id);
  const open = mine.filter((k) => db.orders[k].status === 'pending');
  if (!p && !mine.length) return { ok: true, msg: 'player ' + id + ' has no record; nothing to delete' };
  if (open.length) return { ok: false, msg: 'player ' + id + ' has ' + open.length + ' open order(s) that may still be paid; try again after the sweep settles them (at most 24 hours). Nothing changed' };
  const gems = p && Number.isSafeInteger(p.gems) ? p.gems : 0;
  const owned = p && Array.isArray(p.owned) ? p.owned.slice() : [];
  if ((gems > 0 || owned.length) && !force) {
    return { ok: false, msg: 'player ' + id + ' still has ' + gems + ' gems and ' + owned.length + ' skin(s); they would lose them. Run again with --force to delete anyway. Nothing changed' };
  }
  delete db.players[id];
  for (const k of mine) delete db.orders[k];
  writeJsonAtomic(dbFile, db);
  const line = { t: iso(now()), steamid: id, kind: 'forget', gems: -gems, skins: owned, orders: mine.length, force: !!force };
  fs.appendFileSync(path.join(dir, 'ledger.jsonl'), JSON.stringify(line) + '\n', { mode: 0o600 });
  return { ok: true, msg: 'player ' + id + ' deleted (' + mine.length + ' order(s), ' + gems + ' gems, ' + owned.length + ' skin(s)); start the service again' };
}

module.exports = { createServer, loadCatalog, forgetPlayer, rateKeyOf };

if (require.main === module && process.argv.includes('--forget')) {
  const a = process.argv.slice(2);
  const i = a.indexOf('--forget');
  const r = forgetPlayer({ dataDir: process.env.SHOP_DATA || undefined, steamid: a[i + 1], force: a.includes('--force') });
  (r.ok ? console.log : console.error)('shop: ' + r.msg);
  process.exit(r.ok ? 0 : 1);
} else if (require.main === module) {
  let shop;
  try { shop = createServer(); } catch (e) { console.error('shop: ' + e.message); process.exit(1); }
  shop.listen().catch((e) => { console.error('shop: cannot listen: ' + (e.code || e.name)); process.exit(1); });
  let stopping = false;
  const stop = () => {
    if (stopping) return;
    stopping = true;
    shop.close().then(() => process.exit(0), () => process.exit(1));
  };
  process.on('SIGTERM', stop);
  process.on('SIGINT', stop);
}
