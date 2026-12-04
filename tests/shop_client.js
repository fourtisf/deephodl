// Shop client test (plain node, no Electron, no Steam): shop_client.js against a fake shop server over
// pinned TLS, with a fake steamworks.js object (auth tickets, the MicroTxnAuthorizationResponse callback).
//
//   node tests/shop_client.js
//
// Covers: pinned TLS works; another certificate is refused (a different self-signed one, and one issued with the
// pinned certificate's key where only the fingerprint pin refuses it) and nothing reaches that server; plain http
// refused; info() off without shop.json, with an empty url, without Steam, with a bad config, and with the shipped
// shop.json; open() gives store, wallet, currency; overlay purchase (callback -> /v1/confirm -> wallet), an answer for
// another order ignored, an answer that arrives before /v1/buy replies, an order id that lost precision as a JS number;
// authorized=false -> canceled; no answer within 10 minutes (fake clock) -> status -> timeout, or done when the server
// says it was paid; the web flow on Steam Deck and macOS (steamurl opened, /v1/status polled until done or canceled);
// /v1/confirm retried after network errors and a server error, and 'offline' when it keeps failing; 401 -> new auth
// ticket once; the entitlement cache (written atomically, verified on a fresh createShop without the network, refused
// when edited, signed by another key or for another SteamID); unlock ok, gems error, unknown skin; a second purchase
// while one runs -> busy; locked account; Steam ticket failure; another SteamID from the server; bad arguments;
// dispose() during a purchase; a pluggable fetchImpl; no token or ticket ever in the log.
// Also: cancel() during the overlay wait, the web wait and while /v1/buy is in flight (one /v1/status, the order stays
// pending), cancel() of a purchase that was paid after all, a late overlay answer after the wait ended (confirmed in
// the background, onUpdate), and refresh() (only with a verified cache, once, onUpdate with the server's wallet).
// v1.6.1 bundles: store.bundles passed through (odd entries dropped, [] from an older server), buy(bundleId), the
// errors 'once' (Starter again) and 'owned' (every suit owned), Complete with a suit owned (paid back), Prism in the cache.
// Needs openssl (the same command as deploy/shop.sh, with IP:127.0.0.1); skipped with a reason without it.
'use strict';
const { execFileSync, spawnSync } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const http = require('http');
const https = require('https');
const tls = require('tls');
const { createShop } = require('../shop_client');

const root = path.resolve(__dirname, '..');
// A hang (a wait that never ends) fails the test instead of blocking the suite.
const watchdog = setTimeout(() => { console.log('FAILED: the shop client test did not finish within 120 s'); process.exit(1); }, 120e3);
watchdog.unref();
{
  const v = spawnSync('openssl', ['version'], { stdio: 'ignore' });
  if (v.error || v.status !== 0) { console.log('skipped: openssl not found (it makes the test certificates)'); console.log('NO ERRORS'); process.exit(0); }
}
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'burrowlight-shopclient-'));
const failures = [];
function check(name, ok, detail) {
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}${!ok && detail !== undefined ? ' -> ' + JSON.stringify(detail, (_k, v) => (typeof v === 'bigint' ? v.toString() : v)) : ''}`);
  if (!ok) failures.push(name);
}
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
async function waitFor(fn, ms = 4000) {
  const end = Date.now() + ms;
  for (;;) { const v = fn(); if (v) return v; if (Date.now() > end) return null; await delay(5); }
}
const track = (p) => { const t = { done: false, v: undefined }; t.p = p.then((v) => { t.done = true; t.v = v; return v; }); return t; };
let dirN = 0;
const userDir = () => { const d = path.join(tmp, 'ud' + (++dirN)); fs.mkdirSync(d); return d; };

/* ----- certificates (openssl, as in deploy/shop.sh) ----- */
const EC = ['-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes'];
function selfSigned(name) {
  const key = path.join(tmp, name + '.key'), cert = path.join(tmp, name + '.pem');
  execFileSync('openssl', ['req', '-x509', ...EC, '-days', '3650', '-subj', '/CN=burrowlight-shop', '-addext', 'subjectAltName=IP:127.0.0.1', '-keyout', key, '-out', cert], { stdio: 'pipe' });
  const pem = fs.readFileSync(cert, 'utf8');
  return { key: fs.readFileSync(key, 'utf8'), cert: pem, fp: new crypto.X509Certificate(pem).fingerprint256 };
}
// A certificate issued with another certificate's key: its chain checks out against that certificate.
function issuedBy(name, ca) {
  const key = path.join(tmp, name + '.key'), csr = path.join(tmp, name + '.csr'), cert = path.join(tmp, name + '.pem'), ext = path.join(tmp, name + '.ext');
  fs.writeFileSync(ext, 'subjectAltName=IP:127.0.0.1\n');
  execFileSync('openssl', ['req', '-new', ...EC, '-subj', '/CN=burrowlight-shop-other', '-keyout', key, '-out', csr], { stdio: 'pipe' });
  execFileSync('openssl', ['x509', '-req', '-in', csr, '-CA', ca.certFile, '-CAkey', ca.keyFile, '-set_serial', '2', '-days', '30', '-extfile', ext, '-out', cert], { stdio: 'pipe' });
  const pem = fs.readFileSync(cert, 'utf8');
  return { key: fs.readFileSync(key, 'utf8'), cert: pem, fp: new crypto.X509Certificate(pem).fingerprint256 };
}

/* ----- fake Steam (steamworks.js shape) ----- */
function fakeSteam(steamid, o = {}) {
  const s = { handlers: {}, issued: 0, canceled: 0, identities: [], hexes: [], pages: [], deck: !!o.deck, disconnected: false };
  s.auth = {
    getAuthTicketForWebApi: async (identity) => {
      if (o.ticketFails) throw new Error('Steam is not logged on');
      s.identities.push(identity);
      const bytes = Buffer.from('ticket:' + steamid + ':' + (++s.issued) + ':' + crypto.randomBytes(4).toString('hex'));
      s.hexes.push(bytes.toString('hex'));
      return { getBytes: () => bytes, cancel: () => { s.canceled++; } };
    }
  };
  s.callback = {
    SteamCallback: { MicroTxnAuthorizationResponse: 9 },
    register: (k, fn) => { s.handlers[k] = fn; return { disconnect: () => { delete s.handlers[k]; s.disconnected = true; } }; }
  };
  s.localplayer = { getSteamId: () => ({ steamId64: BigInt(steamid), steamId32: 'STEAM_0:1:1', accountId: 1 }) };
  s.utils = { isSteamRunningOnSteamDeck: () => s.deck };
  // Like steamworks.js: returns nothing and never throws, whether or not anything shows.
  s.overlay = { activateToWebPage: (u) => { s.pages.push(u); } };
  s.fire = (p) => { if (s.handlers[9]) s.handlers[9](p); };
  return s;
}

/* ----- fake shop server (docs/SHOP.md endpoints, real Ed25519 signatures) ----- */
const PACKS = { g500: 500, g1000: 1000, g3000: 3000 };
const SKINS = ['aurora', 'quartz', 'bastion', 'comet', 'circuit', 'aegis'];
const PRICES = { USD: [499, 999, 2499], IDR: [4499900, 8999900, 20699900] };
// Bundles (v1.6.1), as server/catalog.json has them; prism comes only with complete.
const BUNDLES = {
  starter: { gems: 500, skins: [], once: true, IDR: 2799900, USD: 299 },
  fighter: { gems: 0, skins: ['aurora', 'circuit', 'bastion'], IDR: 11299900, USD: 1249 },
  explorer: { gems: 0, skins: ['quartz', 'comet', 'aegis'], IDR: 11299900, USD: 1249 },
  complete: { gems: 0, skins: [...SKINS, 'prism'], IDR: 20699900, USD: 2299 }
};
function listen(srv) { return new Promise((res) => srv.listen(0, '127.0.0.1', () => res(srv.address().port))); }
async function fakeShop(tlsOpts, privateKey) {
  const st = {
    players: {}, orders: {}, list: [], sessions: new Map(), tokens: [], reqs: [], tick: 0,
    currency: 'IDR', canBuy: true, nextOid: null, onBuy: null, statusPlan: {},
    dropConfirm: 0, failConfirm: 0, reject401: false, forceSteamid: null, noBundles: false
  };
  const boughtOnce = (sid, id) => Object.values(st.orders).some((o) => o.steamid === sid && o.pack === id && o.status === 'done');
  const wallet = (sid) => {
    const p = st.players[sid] || (st.players[sid] = { gems: 0, owned: [] });
    const pStr = Buffer.from(JSON.stringify({ steamid: sid, owned: p.owned.slice(), gems: p.gems, t: Date.now() * 1000 + (++st.tick) })).toString('base64');
    return { gems: p.gems, owned: p.owned.slice(), ent: { p: pStr, s: crypto.sign(null, Buffer.from(pStr), privateKey).toString('base64') } };
  };
  const credit = (o) => {
    if (o.status !== 'pending') return;
    o.status = 'done';
    const p = st.players[o.steamid];
    p.gems += o.gems;
    for (const id of (BUNDLES[o.pack] ? BUNDLES[o.pack].skins : [])) { if (p.owned.includes(id)) p.gems += id === 'prism' ? 0 : 500; else p.owned.push(id); }
  };
  const handler = (req, res) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => {
      const raw = Buffer.concat(chunks).toString('utf8');
      const u = new URL(req.url, 'http://127.0.0.1');
      st.reqs.push({ method: req.method, path: u.pathname, auth: req.headers.authorization || '', body: raw });
      let body = {};
      try { body = raw ? JSON.parse(raw) : {}; } catch { body = null; }
      const send = (code, obj) => { const b = JSON.stringify(obj); res.writeHead(code, { 'content-type': 'application/json', 'content-length': Buffer.byteLength(b) }); res.end(b); };
      if (!body) return send(400, { error: 'badreq' });
      if (u.pathname === '/v1/session') {
        if (req.method !== 'POST' || typeof body.ticket !== 'string' || !/^[0-9a-f]+$/.test(body.ticket)) return send(400, { error: 'badreq' });
        const m = /^ticket:(\d+):/.exec(Buffer.from(body.ticket, 'hex').toString('utf8'));
        if (!m) return send(401, { error: 'auth' });
        const sid = st.forceSteamid || m[1];
        const token = crypto.randomBytes(32).toString('hex');
        st.sessions.set(token, { sid, lang: body.lang });
        st.tokens.push(token);
        const cur = st.currency;
        return send(200, {
          token, steamid: sid, currency: cur, canBuy: st.canBuy,
          store: Object.assign({ packs: Object.keys(PACKS).map((id, i) => ({ id, gems: PACKS[id], amount: PRICES[cur][i], currency: cur })), skins: SKINS.map((id) => ({ id, gems: 500 })) },
            st.noBundles ? {} : { bundles: Object.keys(BUNDLES).map((id) => ({ id, gems: BUNDLES[id].gems, skins: BUNDLES[id].skins.slice(), amount: BUNDLES[id][cur], currency: cur,
              once: BUNDLES[id].once === true, bought: BUNDLES[id].once === true && boughtOnce(sid, id) })).concat([
              // odd entries the client must drop
              { id: 'Bad_Id', gems: 500, skins: [], amount: 1, currency: cur, once: false, bought: false },
              { id: 'empty', gems: 0, skins: [], amount: 1, currency: cur, once: false, bought: false },
              { id: 'badskin', gems: 0, skins: ['aurora', 'x/y'], amount: 1, currency: cur, once: false, bought: false },
              { id: 'dupskin', gems: 0, skins: ['aurora', 'aurora'], amount: 1, currency: cur, once: false, bought: false },
              { id: 'noprice', gems: 500, skins: [], currency: cur, once: false, bought: false },
              { id: 'badonce', gems: 500, skins: [], amount: 1, currency: cur, once: 'yes', bought: false },
              null]) }),
          wallet: wallet(sid)
        });
      }
      const mm = /^Bearer ([0-9a-f]{64})$/.exec(req.headers.authorization || '');
      const sess = mm && !st.reject401 && st.sessions.get(mm[1]);
      if (!sess) return send(401, { error: 'auth' });
      const sid = sess.sid;
      const own = () => { const o = st.orders[body.orderid]; return o && o.steamid === sid ? o : null; };
      switch (u.pathname) {
        case '/v1/wallet': return send(200, { wallet: wallet(sid) });
        case '/v1/buy': {
          const bun = BUNDLES[body.pack];
          if (!PACKS[body.pack] && !bun) return send(400, { error: 'pack' });
          if (!st.canBuy) return send(403, { error: 'locked' });
          if (bun) {
            const p = st.players[sid] || (st.players[sid] = { gems: 0, owned: [] });
            if (bun.once && boughtOnce(sid, body.pack)) return send(409, { error: 'once' });
            if (bun.skins.length && bun.skins.every((x) => p.owned.includes(x))) return send(409, { error: 'owned' });
          }
          const oid = st.nextOid || (crypto.randomBytes(8).readBigUInt64BE() & 0x7fffffffffffffffn).toString();
          st.nextOid = null;
          const o = st.orders[oid] = { steamid: sid, pack: body.pack, gems: bun ? bun.gems : PACKS[body.pack], status: 'pending', web: body.web === true };
          st.list.push(oid);
          const out = { orderid: oid };
          if (o.web) out.steamurl = o.steamurl = 'https://127.0.0.1:1/checkout/' + oid;
          if (st.onBuy) st.onBuy(oid);
          return send(200, out);
        }
        case '/v1/confirm': {
          const o = own();
          if (!o) return send(404, { error: 'notfound' });
          if (st.dropConfirm > 0) { st.dropConfirm--; req.socket.destroy(); return; }
          if (st.failConfirm > 0) { st.failConfirm--; return send(502, { error: 'steam' }); }
          if (body.authorized !== true) { if (o.status === 'pending') o.status = 'canceled'; return send(200, { wallet: wallet(sid), status: o.status === 'done' ? 'done' : 'canceled' }); }
          credit(o);
          if (o.status !== 'done') return send(502, { error: 'steam' });
          return send(200, { wallet: wallet(sid), status: 'done' });
        }
        case '/v1/status': {
          const o = own();
          if (!o) return send(404, { error: 'notfound' });
          const plan = st.statusPlan[body.orderid];
          const next = plan && plan.length ? plan.shift() : null;
          if (next === 'done') credit(o);
          if (next === 'canceled' && o.status === 'pending') o.status = 'canceled';
          return send(200, { status: o.status, wallet: wallet(sid) });
        }
        case '/v1/unlock': {
          if (!SKINS.includes(body.skin)) return send(400, { error: 'skin' });
          const p = st.players[sid];
          if (!p.owned.includes(body.skin)) {
            if (p.gems < 500) return send(409, { error: 'gems' });
            p.gems -= 500; p.owned.push(body.skin);
          }
          return send(200, { wallet: wallet(sid) });
        }
      }
      return send(404, { error: 'notfound' });
    });
  };
  const srv = tlsOpts ? https.createServer(tlsOpts, handler) : http.createServer(handler);
  st.port = await listen(srv);
  st.close = () => new Promise((r) => { srv.closeAllConnections && srv.closeAllConnections(); srv.close(() => r()); });
  st.reqsTo = (p, oid) => st.reqs.filter((r) => r.path === p && (!oid || r.body.includes('"' + oid + '"')));
  st.newOrder = (n) => waitFor(() => (st.list.length > n ? st.list[st.list.length - 1] : null));
  return st;
}
// A TLS server that records every decrypted byte a client sends after the handshake.
async function rawTls(opts) {
  const st = { conns: 0, secure: 0, bytes: 0 };
  const srv = tls.createServer(opts, (sock) => { st.secure++; sock.on('data', (d) => { st.bytes += d.length; }); sock.on('error', () => {}); });
  srv.on('connection', () => st.conns++);
  srv.on('tlsClientError', () => {});
  st.port = await listen(srv);
  st.close = () => new Promise((r) => srv.close(() => r()));
  return st;
}

(async () => {
  const A = selfSigned('a'), B = selfSigned('b');
  const C = issuedBy('c', { certFile: path.join(tmp, 'a.pem'), keyFile: path.join(tmp, 'a.key') });
  const kp = crypto.generateKeyPairSync('ed25519');
  const pub = kp.publicKey.export({ type: 'spki', format: 'pem' });
  const srv = await fakeShop({ key: A.key, cert: A.cert }, kp.privateKey);
  const plain = await fakeShop(null, kp.privateKey);
  const cfg = { url: `https://127.0.0.1:${srv.port}`, cert: A.cert, fingerprint: A.fp, pub, identity: 'burrowlight-shop' };
  const FAST = { reqMs: 4000, waitMs: 4000, pollMs: 20, tickMs: 10, retryMs: [20, 40, 60] };
  const logs = [];
  const log = (m) => logs.push(m);
  const steams = [];
  let sidN = 0;
  const nextSid = () => String(76561198000000000n + BigInt(++sidN));
  const shops = [];
  const mk = (o = {}) => {
    const steam = o.steam === undefined ? fakeSteam(o.sid || nextSid(), o.steamOpts) : o.steam;
    if (steam) steams.push(steam);
    const s = createShop({ steam, config: cfg, userData: userDir(), log, timing: FAST, ...o });
    shops.push(s);
    s.steam = steam;
    return s;
  };

  // ---------- shop off ----------
  const shipped = JSON.parse(fs.readFileSync(path.join(root, 'shop.json'), 'utf8'));
  check('shipped shop.json has an empty url and the identity', shipped.url === '' && shipped.identity === 'burrowlight-shop' && 'cert' in shipped && 'fingerprint' in shipped && 'pub' in shipped, shipped);
  const offCases = [
    ['no shop.json', { config: null }],
    ['the shipped shop.json (empty url)', { config: shipped }],
    ['empty url', { config: { ...cfg, url: '' } }],
    ['no Steam', { steam: null }],
    ['fingerprint of another certificate', { config: { ...cfg, fingerprint: B.fp } }],
    ['cert does not match the fingerprint', { config: { ...cfg, cert: B.cert } }],
    ['pub is not an Ed25519 key', { config: { ...cfg, pub: crypto.generateKeyPairSync('ec', { namedCurve: 'prime256v1' }).publicKey.export({ type: 'spki', format: 'pem' }) } }],
    ['not an https url', { config: { ...cfg, url: `ftp://127.0.0.1:${srv.port}` } }]
  ];
  for (const [name, o] of offCases) {
    const i = await mk(o).info();
    check(`info() enabled:false: ${name}`, i.enabled === false && Array.isArray(i.owned) && i.owned.length === 0 && i.gems === 0, i);
  }
  let r = await mk({ config: null }).open('en');
  check('open() without shop.json -> off', r.ok === false && r.error === 'off', r);
  r = await mk({ steam: null }).open('en');
  check('open() without Steam -> nosteam', r.ok === false && r.error === 'nosteam', r);
  r = await mk({ steam: null }).buy('g500');
  check('buy() without Steam -> nosteam', r.ok === false && r.error === 'nosteam', r);
  r = await mk({ config: { ...cfg, url: '' } }).unlock('aurora');
  check('unlock() with an empty url -> off', r.ok === false && r.error === 'off', r);
  check('nothing reached the shop while it was off', srv.reqs.length === 0, srv.reqs.length);

  // ---------- plain http ----------
  const hcfg = { ...cfg, url: `http://127.0.0.1:${plain.port}` };
  let s = mk({ config: hcfg });
  check('plain http refused: info() enabled:false', (await s.info()).enabled === false);
  r = await s.open('en');
  check('plain http refused: open() -> off, nothing sent', r.error === 'off' && plain.reqs.length === 0, [r, plain.reqs.length]);
  s = mk({ config: { ...hcfg, url: `http://127.0.0.2:${plain.port}` }, testHttp: true });
  check('plain http to a host other than 127.0.0.1/localhost refused even with the test flag', (await s.info()).enabled === false);
  s = mk({ config: hcfg, testHttp: true });
  r = await s.open('en');
  check('plain http to 127.0.0.1 only with the explicit test flag', r.ok === true && plain.reqs.length === 1, r);

  // ---------- pinned TLS ----------
  const SID = nextSid();
  const ud1 = userDir();
  const st1 = fakeSteam(SID);
  steams.push(st1);
  const shop1 = createShop({ steam: st1, config: cfg, userData: ud1, log, timing: FAST });
  shops.push(shop1);
  r = await shop1.open('id');
  check('open() over pinned TLS: store, wallet, currency, canBuy', r.ok === true && r.currency === 'IDR' && r.canBuy === true && r.store.packs.length === 3
    && r.store.packs[0].id === 'g500' && r.store.packs[0].amount === 4499900 && r.store.packs[0].currency === 'IDR' && r.store.skins.length === 6
    && r.wallet.gems === 0 && Array.isArray(r.wallet.owned), r);
  const sreq = srv.reqsTo('/v1/session').pop();
  const sbody = JSON.parse(sreq.body);
  check('session: ticket as hex, the language, no Authorization header', sbody.lang === 'id' && Buffer.from(sbody.ticket, 'hex').toString().startsWith('ticket:' + SID + ':') && sreq.auth === '', sbody);
  check('auth ticket for identity "burrowlight-shop", canceled after use', st1.identities[0] === 'burrowlight-shop' && st1.issued === 1 && st1.canceled === 1, st1);
  let i1 = await shop1.info();
  check('info() after open: enabled, from the verified cache', i1.enabled === true && i1.gems === 0 && i1.owned.length === 0, i1);

  // ---------- another certificate ----------
  const evil = await rawTls({ key: B.key, cert: B.cert });
  s = mk({ config: { ...cfg, url: `https://127.0.0.1:${evil.port}` } });
  r = await s.open('en');
  check('a server with another self-signed certificate is refused (offline)', r.ok === false && r.error === 'offline', r);
  check('... the client did connect, and no byte (no body, no Authorization header) reached that server', evil.conns >= 1 && evil.bytes === 0, evil);
  const evil2 = await rawTls({ key: C.key, cert: C.cert });
  const nlog = logs.length;
  s = mk({ config: { ...cfg, url: `https://127.0.0.1:${evil2.port}` } });
  r = await s.open('en');
  check('a certificate whose chain checks out against the pinned one is refused by the fingerprint pin', r.ok === false && r.error === 'offline'
    && logs.slice(nlog).some((l) => l.includes('does not match shop.json')), [r, logs.slice(nlog)]);
  check('... and no byte reached that server either', evil2.conns >= 1 && evil2.bytes === 0, evil2);
  await evil.close(); await evil2.close();

  // ---------- overlay purchase ----------
  let n = srv.list.length;
  let t = track(shop1.buy('g500'));
  let oid = await srv.newOrder(n);
  check('buy sends web:false on Windows/Linux', JSON.parse(srv.reqsTo('/v1/buy').pop().body).web === false);
  st1.fire({ app_id: 480, order_id: BigInt(oid) + 1n, authorized: false });
  st1.fire({ app_id: 480, order_id: String(BigInt(oid) + 2n), authorized: true });
  await delay(80);
  check('answers for other orders are ignored', !t.done && srv.reqsTo('/v1/confirm', oid).length === 0, t);
  st1.fire({ app_id: 480, order_id: BigInt(oid), authorized: true });
  r = await t.p;
  check('overlay purchase: callback -> /v1/confirm -> wallet', r.ok === true && r.wallet.gems === 500, r);
  const creq = srv.reqsTo('/v1/confirm', oid);
  check('confirm sent once with authorized:true and the order id as a string', creq.length === 1 && JSON.parse(creq[0].body).authorized === true && JSON.parse(creq[0].body).orderid === oid, creq);
  check('info() shows the new balance (cache)', (await shop1.info()).gems === 500);

  // a second purchase while one runs, then authorized=false
  n = srv.list.length;
  t = track(shop1.buy('g1000'));
  oid = await srv.newOrder(n);
  r = await shop1.buy('g500');
  check('a second purchase while one runs -> busy', r.ok === false && r.error === 'busy' && srv.list.length === n + 1, r);
  st1.fire({ app_id: 480, order_id: BigInt(oid), authorized: false });
  r = await t.p;
  const cc = srv.reqsTo('/v1/confirm', oid);
  check('authorized=false -> /v1/confirm authorized:false -> canceled', r.ok === false && r.error === 'canceled' && cc.length === 1 && JSON.parse(cc[0].body).authorized === false && srv.orders[oid].status === 'canceled', [r, cc]);
  check('nothing credited for the canceled order', (await shop1.info()).gems === 500);

  // Steam answers before /v1/buy replies; the order id lost precision as a JS number
  srv.nextOid = '9007199254740993';
  srv.onBuy = (id) => st1.fire({ app_id: 480, order_id: Number(id), authorized: true });
  r = await shop1.buy('g500');
  check('an answer before /v1/buy replies, with order_id as a number above MAX_SAFE_INTEGER, still completes the purchase', r.ok === true && r.wallet.gems === 1000 && srv.orders['9007199254740993'].status === 'done', r);
  srv.nextOid = '123456789';
  srv.onBuy = (id) => setTimeout(() => st1.fire({ app_id: 480, order_id: Number(id), authorized: true }), 30);
  r = await shop1.buy('g500');
  check('order_id as a safe JS number is matched as a string', r.ok === true && r.wallet.gems === 1500, r);
  srv.onBuy = null;

  // ---------- no answer from the overlay: timeout (fake clock) ----------
  let clock = 1.7e12;
  const sT = mk({ now: () => clock, timing: { ...FAST, waitMs: 10 * 60 * 1000, tickMs: 10 } });
  n = srv.list.length;
  t = track(sT.buy('g500'));
  oid = await srv.newOrder(n);
  await delay(80);
  check('still waiting while the clock stands still', !t.done);
  // The wait takes its start time only after /v1/buy has answered: move the clock until it ends.
  while (!t.done) { clock += 10 * 60 * 1000 + 1; await delay(20); }
  r = await t.p;
  check('no answer within 10 minutes -> one /v1/status -> timeout', r.ok === false && r.error === 'timeout' && srv.reqsTo('/v1/status', oid).length === 1 && srv.reqsTo('/v1/confirm', oid).length === 0, r);
  check('the order is not canceled on a timeout (the server sweep can still credit it)', srv.orders[oid].status === 'pending');
  n = srv.list.length;
  t = track(sT.buy('g500'));
  oid = await srv.newOrder(n);
  srv.statusPlan[oid] = ['done'];
  await delay(30);
  while (!t.done) { clock += 10 * 60 * 1000 + 1; await delay(20); }
  r = await t.p;
  check('missed overlay answer but the server says it was paid -> ok with the gems', r.ok === true && r.wallet.gems === 500, r);
  // a short configurable timeout works too
  const sT2 = mk({ timing: { ...FAST, waitMs: 120 } });
  const t0 = Date.now();
  r = await sT2.buy('g500');
  check('short configured wait -> timeout', r.error === 'timeout' && Date.now() - t0 < 3000, [r, Date.now() - t0]);

  // ---------- web flow (Steam Deck, macOS) ----------
  const opened = [];
  const openExternal = async (u) => { opened.push(u); };
  // The overlay mock shows nothing and reports nothing (like activateToWebPage when the overlay does not work).
  const sW = mk({ steamOpts: { deck: true }, openExternal });
  srv.onBuy = (id) => { srv.statusPlan[id] = ['pending', 'pending', 'done']; };
  n = srv.list.length;
  r = await sW.buy('g1000');
  oid = srv.list[n];
  check('Steam Deck: buy sends web:true', JSON.parse(srv.reqsTo('/v1/buy', '').pop().body).web === true);
  check('Steam Deck: steamurl opened as steam://openurl/<steamurl> with openExternal, activateToWebPage not relied on', opened.length === 1
    && opened[0] === 'steam://openurl/' + srv.orders[oid].steamurl && sW.steam.pages.length === 0, [opened, sW.steam.pages]);
  check('web flow: /v1/status polled until done -> wallet', r.ok === true && r.wallet.gems === 1000 && srv.reqsTo('/v1/status', oid).length === 3, [r, srv.reqsTo('/v1/status', oid).length]);
  for (const [name, bad] of [['rejects', async (u) => { if (u.startsWith('steam:')) throw new Error('no handler'); opened.push(u); }],
    ['throws', (u) => { if (u.startsWith('steam:')) throw new Error('no handler'); opened.push(u); return Promise.resolve(); }]]) {
    const n1 = opened.length;
    const sW2 = mk({ steamOpts: { deck: true }, openExternal: bad });
    n = srv.list.length;
    r = await sW2.buy('g500');
    oid = srv.list[n];
    check(`Steam Deck, steam://openurl ${name}: the browser gets the steamurl itself`, r.ok === true && opened.length === n1 + 1 && opened[n1] === srv.orders[oid].steamurl && sW2.steam.pages.length === 0, [r, opened.slice(n1)]);
  }
  const sW3 = mk({ platform: 'darwin', openExternal });
  const n3 = opened.length;
  r = await sW3.buy('g500');
  check('macOS: web flow, browser opened directly with the steamurl (overlay not tried)', r.ok === true && sW3.steam.pages.length === 0 && opened.length === n3 + 1 && /^https:/.test(opened[n3]), [r, opened]);
  const sWx = mk({ platform: 'darwin', openExternal: async () => { throw new Error('no browser'); } });
  r = await sWx.buy('g500');
  check('macOS: the browser can not be opened -> steam', r.ok === false && r.error === 'steam', r);
  srv.onBuy = (id) => { srv.statusPlan[id] = ['pending', 'canceled']; };
  r = await sW3.buy('g500');
  check('web flow: canceled on Steam -> canceled', r.ok === false && r.error === 'canceled', r);
  srv.onBuy = null;
  const sW4 = mk({ platform: 'darwin', openExternal, timing: { ...FAST, waitMs: 150 } });
  r = await sW4.buy('g500');
  check('web flow: never paid -> timeout after the wait', r.ok === false && r.error === 'timeout', r);

  // ---------- confirm retried ----------
  const fire = (st) => (id) => setTimeout(() => st.fire({ app_id: 480, order_id: BigInt(id), authorized: true }), 10);
  srv.onBuy = fire(st1);
  srv.dropConfirm = 2;
  n = srv.list.length;
  r = await shop1.buy('g500');
  oid = srv.list[n];
  check('/v1/confirm retried after 2 dropped connections -> ok', r.ok === true && r.wallet.gems === 2000 && srv.reqsTo('/v1/confirm', oid).length === 3, [r, srv.reqsTo('/v1/confirm', oid).length]);
  srv.failConfirm = 1;
  n = srv.list.length;
  r = await shop1.buy('g500');
  oid = srv.list[n];
  check('/v1/confirm retried after a server error (502 steam) -> ok', r.ok === true && r.wallet.gems === 2500 && srv.reqsTo('/v1/confirm', oid).length === 2, r);
  srv.dropConfirm = 99;
  n = srv.list.length;
  r = await shop1.buy('g500');
  oid = srv.list[n];
  srv.dropConfirm = 0;
  check('/v1/confirm keeps failing -> offline after 1 try + 3 retries', r.ok === false && r.error === 'offline' && srv.reqsTo('/v1/confirm', oid).length === 4, [r, srv.reqsTo('/v1/confirm', oid).length]);
  check('... the order stays pending for the server sweep, every confirm said authorized:true', srv.orders[oid].status === 'pending'
    && srv.reqsTo('/v1/confirm', oid).every((x) => JSON.parse(x.body).authorized === true), srv.reqsTo('/v1/confirm', oid).map((x) => x.body));
  srv.onBuy = null;

  // ---------- cancel() ----------
  {
    const sC = mk({ timing: { ...FAST, waitMs: 60000 } });
    const ups = [];
    sC.onUpdate((x) => ups.push(x));
    r = await sC.cancel();
    check('cancel() with no purchase running -> {ok:true}', r && r.ok === true && Object.keys(r).length === 1, r);
    n = srv.list.length;
    t = track(sC.buy('g500'));
    oid = await srv.newOrder(n);
    await delay(40);
    check('overlay purchase waits for the answer', !t.done);
    r = await sC.cancel();
    check('cancel() during the overlay wait -> {ok:true}', r && r.ok === true, r);
    r = await Promise.race([t.p, delay(2000).then(() => 'hang')]);
    check('... buy() ends canceled after one /v1/status, no /v1/confirm', r !== 'hang' && r.ok === false && r.error === 'canceled'
      && srv.reqsTo('/v1/status', oid).length === 1 && srv.reqsTo('/v1/confirm', oid).length === 0, r);
    check('... the order is not canceled on the server (the sweep can still credit it)', srv.orders[oid].status === 'pending');
    // The player paid after all: the overlay answer arrives after the wait ended -> confirmed in the background.
    const g0 = srv.players[sC.steam.localplayer.getSteamId().steamId64.toString()].gems;
    sC.steam.fire({ app_id: 480, order_id: BigInt(oid), authorized: true });
    await waitFor(() => ups.length > 0, 3000);
    check('a late authorized answer: /v1/confirm authorized:true, gems credited, onUpdate({enabled, owned, gems})', ups.length === 1 && ups[0].enabled === true && ups[0].gems === g0 + 500
      && Array.isArray(ups[0].owned) && srv.orders[oid].status === 'done' && srv.reqsTo('/v1/confirm', oid).length === 1 && JSON.parse(srv.reqsTo('/v1/confirm', oid)[0].body).authorized === true, [ups, srv.orders[oid]]);
    check('... and info() shows it', (await sC.info()).gems === g0 + 500);
    sC.steam.fire({ app_id: 480, order_id: BigInt(oid), authorized: true });
    await delay(60);
    check('the same late answer again is ignored', srv.reqsTo('/v1/confirm', oid).length === 1 && ups.length === 1);
    // cancel() while /v1/buy is still in flight
    srv.onBuy = () => { sC.cancel(); };
    n = srv.list.length;
    r = await sC.buy('g500');
    srv.onBuy = null;
    oid = srv.list[n];
    check('cancel() while /v1/buy is in flight: canceled after one /v1/status, no wait', r.ok === false && r.error === 'canceled' && srv.reqsTo('/v1/status', oid).length === 1 && srv.orders[oid].status === 'pending', r);
    // canceled, but the server says it was paid
    n = srv.list.length;
    t = track(sC.buy('g500'));
    oid = await srv.newOrder(n);
    srv.statusPlan[oid] = ['done'];
    await delay(30);
    await sC.cancel();
    r = await t.p;
    check('cancel() of a purchase that was paid after all -> ok with the gems', r.ok === true && r.wallet.gems === g0 + 1000, r);
    const notAuth = srv.reqsTo('/v1/confirm').length;
    sC.steam.fire({ app_id: 480, order_id: BigInt(srv.list[n - 1]), authorized: false });
    await delay(40);
    check('a late answer "not authorized" sends nothing (left to the server sweep)', srv.reqsTo('/v1/confirm').length === notAuth);
    // web flow (macOS): cancel while polling
    const sCW = mk({ platform: 'darwin', openExternal: async () => {}, timing: { ...FAST, waitMs: 60000 } });
    n = srv.list.length;
    t = track(sCW.buy('g500'));
    oid = await srv.newOrder(n);
    await waitFor(() => srv.reqsTo('/v1/status', oid).length >= 2, 3000);
    await sCW.cancel();
    const polls = srv.reqsTo('/v1/status', oid).length;
    r = await Promise.race([t.p, delay(2000).then(() => 'hang')]);
    check('cancel() during the web wait: canceled at once, one more /v1/status, order pending', r !== 'hang' && r.ok === false && r.error === 'canceled'
      && srv.reqsTo('/v1/status', oid).length <= polls + 2 && srv.orders[oid].status === 'pending', [r, polls, srv.reqsTo('/v1/status', oid).length]);
    r = await sCW.buy('g9999');
    check('after a cancel the next purchase is not busy', r.ok === false && r.error === 'bad', r);
    // a purchase that timed out, then the late answer
    const sTL = mk({ timing: { ...FAST, waitMs: 100 } });
    const ups2 = [];
    sTL.onUpdate((x) => ups2.push(x));
    n = srv.list.length;
    r = await sTL.buy('g500');
    oid = srv.list[n];
    check('a timed-out purchase -> timeout', r.ok === false && r.error === 'timeout', r);
    sTL.steam.fire({ app_id: 480, order_id: BigInt(oid), authorized: true });
    await waitFor(() => ups2.length > 0, 3000);
    check('... its late authorized answer is confirmed in the background (onUpdate with 500 gems)', ups2.length === 1 && ups2[0].gems === 500 && srv.orders[oid].status === 'done', ups2);
  }

  // ---------- 401 -> sign in again once ----------
  const issued0 = st1.issued;
  srv.sessions.clear();   // the server restarted: every token is gone
  r = await shop1.unlock('aurora');
  check('401 -> new auth ticket -> unlock goes through', r.ok === true && r.wallet.owned.includes('aurora') && r.wallet.gems === 2000 && st1.issued === issued0 + 1, [r, st1.issued - issued0]);
  srv.reject401 = true;
  r = await shop1.unlock('quartz');
  srv.reject401 = false;
  check('still 401 after a new sign-in -> auth (only one new ticket)', r.ok === false && r.error === 'auth' && st1.issued === issued0 + 2, [r, st1.issued - issued0]);
  check('every ticket was canceled after use', st1.canceled === st1.issued, st1);

  // ---------- unlock ----------
  r = await shop1.unlock('aurora');
  check('unlock an owned skin: ok, no gems taken', r.ok === true && r.wallet.gems === 2000, r);
  r = await shop1.unlock('nosuchskin');
  check('unlock an unknown skin -> bad', r.ok === false && r.error === 'bad', r);
  const sU = mk();
  await sU.open('en');
  r = await sU.unlock('comet');
  check('unlock without enough gems -> gems', r.ok === false && r.error === 'gems', r);
  const sU2 = mk();
  r = await sU2.unlock('comet');
  check('unlock without open() signs in by itself first', r.error === 'gems' && sU2.steam.issued === 1, [r, sU2.steam.issued]);

  // ---------- bundles (v1.6.1) ----------
  {
    const sBd = mk();
    r = await sBd.open('en');
    const bs = r.ok ? r.store.bundles : null;
    check('open(): store.bundles passes the four valid bundles through, odd ones dropped', Array.isArray(bs) && bs.map((b) => b.id).join() === 'starter,fighter,explorer,complete', bs);
    check('a bundle has exactly {id, gems, skins, amount, currency, once, bought}', bs && JSON.stringify(bs[0]) === JSON.stringify({ id: 'starter', gems: 500, skins: [], amount: 2799900, currency: 'IDR', once: true, bought: false })
      && JSON.stringify(bs[3]) === JSON.stringify({ id: 'complete', gems: 0, skins: [...SKINS, 'prism'], amount: 20699900, currency: 'IDR', once: false, bought: false }), bs);
    srv.onBuy = (id) => setTimeout(() => sBd.steam.fire({ app_id: 480, order_id: BigInt(id), authorized: true }), 10);
    r = await sBd.buy('starter');
    check('buy(starter): bundle bought like a pack (overlay -> confirm -> wallet)', r.ok === true && r.wallet.gems === 500 && JSON.parse(srv.reqsTo('/v1/buy').pop().body).pack === 'starter', r);
    const nb = srv.list.length;
    r = await sBd.buy('starter');
    check('buy(starter) a second time -> once (no order made)', r.ok === false && r.error === 'once' && srv.list.length === nb, r);
    r = await sBd.open('en');
    check('open() after the Starter: bought:true', r.ok && r.store.bundles[0].bought === true, r.store && r.store.bundles[0]);
    r = await sBd.unlock('aurora');
    check('unlock aurora with the starter gems', r.ok === true && r.wallet.gems === 0, r);
    r = await sBd.buy('complete');
    check('buy(complete) with aurora owned: all 7 suits, aurora paid back as 500 gems', r.ok === true && r.wallet.gems === 500 && r.wallet.owned.length === 7 && r.wallet.owned.includes('prism'), r);
    check('info() (cache) shows prism after the bundle', (await sBd.info()).owned.includes('prism'));
    const nb2 = srv.list.length;
    r = await sBd.buy('fighter');
    check('buy(fighter) with every suit owned -> owned (no order made)', r.ok === false && r.error === 'owned' && srv.list.length === nb2, r);
    srv.onBuy = null;
    check('once and owned are not logged as failures', !logs.some((l) => /buy failed: (once|owned)/.test(l)));
    srv.noBundles = true;
    r = await mk().open('en');
    srv.noBundles = false;
    check('a server without bundles: store.bundles is []', r.ok === true && Array.isArray(r.store.bundles) && r.store.bundles.length === 0, r);
  }

  // ---------- entitlement cache ----------
  const entPath = path.join(ud1, 'saves', 'shop_ent.json');
  check('cache written to userData/saves/shop_ent.json, no temp file left', fs.existsSync(entPath) && !fs.existsSync(entPath + '.tmp'));
  const n0 = srv.reqs.length;
  const fresh = (steam, ud = ud1) => { const x = createShop({ steam, config: cfg, userData: ud, log, timing: FAST }); shops.push(x); return x; };
  let fi = await fresh(fakeSteam(SID)).info();
  check('a fresh createShop reads the verified cache, offline', fi.enabled === true && fi.gems === 2000 && fi.owned.join() === 'aurora' && srv.reqs.length === n0, fi);
  const good = fs.readFileSync(entPath, 'utf8');
  const ent = JSON.parse(good);
  const d = JSON.parse(Buffer.from(ent.p, 'base64').toString('utf8'));
  fs.writeFileSync(entPath, JSON.stringify({ p: Buffer.from(JSON.stringify({ ...d, owned: SKINS })).toString('base64'), s: ent.s }));
  fi = await fresh(fakeSteam(SID)).info();
  check('a cache with edited owned skins is ignored', fi.enabled === true && fi.owned.length === 0 && fi.gems === 0, fi);
  const flipped = Buffer.from(ent.s, 'base64'); flipped[10] ^= 1;
  fs.writeFileSync(entPath, JSON.stringify({ p: ent.p, s: flipped.toString('base64') }));
  check('a cache with a broken signature is ignored', (await fresh(fakeSteam(SID)).info()).owned.length === 0);
  const other = crypto.generateKeyPairSync('ed25519');
  const fakeP = Buffer.from(JSON.stringify({ ...d, owned: SKINS, gems: 99999 })).toString('base64');
  fs.writeFileSync(entPath, JSON.stringify({ p: fakeP, s: crypto.sign(null, Buffer.from(fakeP), other.privateKey).toString('base64') }));
  check('a cache signed by another key is ignored', (await fresh(fakeSteam(SID)).info()).owned.length === 0);
  fs.writeFileSync(entPath, 'not json');
  check('a damaged cache file is ignored', (await fresh(fakeSteam(SID)).info()).gems === 0);
  fs.writeFileSync(entPath, good);
  fi = await fresh(fakeSteam(nextSid())).info();
  check('a cache of another SteamID is ignored', fi.enabled === true && fi.owned.length === 0 && fi.gems === 0, fi);
  fi = await fresh(fakeSteam(SID)).info();
  check('the original cache verifies again', fi.owned.join() === 'aurora');
  check('info() never touched the network', srv.reqs.length === n0, srv.reqs.length - n0);

  // ---------- refresh() (background, at app start) ----------
  {
    const stN = fakeSteam(nextSid());
    r = await fresh(stN, userDir()).refresh();
    check('refresh() without a cache: nothing sent, no ticket', r.ok === false && srv.reqs.length === n0 && stN.issued === 0, r);
    // the server took the suit back (refund / charge-back) while the game was closed
    srv.players[SID].owned = [];
    srv.players[SID].gems = 100;
    const stR = fakeSteam(SID);
    const sR = fresh(stR);
    const ups = [];
    sR.onUpdate((x) => ups.push(x));
    check('before refresh(): info() is the old cache', (await sR.info()).owned.join() === 'aurora');
    const p1 = sR.refresh(), p2 = sR.refresh();
    r = await p1;
    const r2 = await p2;
    check('refresh(): signs in once and reads GET /v1/wallet', r.ok === true && r.updated === true && r2 === r && stR.issued === 1
      && srv.reqs.slice(n0).filter((x) => x.path === '/v1/wallet' && x.method === 'GET').length === 1, [r, stR.issued]);
    check('refresh(): onUpdate({enabled:true, owned:[], gems:100}) once', ups.length === 1 && JSON.stringify(ups[0]) === JSON.stringify({ enabled: true, owned: [], gems: 100 }), ups);
    check('refresh(): the cache file now has the server wallet', (await fresh(fakeSteam(SID)).info()).gems === 100);
    r = await sR.refresh();
    check('refresh() runs once per process', stR.issued === 1, stR.issued);
    const sO = createShop({ steam: fakeSteam(SID), config: { ...cfg, url: 'https://127.0.0.1:1' }, userData: ud1, log, timing: FAST });
    shops.push(sO);
    const upsO = [];
    sO.onUpdate((x) => upsO.push(x));
    r = await sO.refresh();
    check('refresh() with the shop unreachable: {ok:false, error:"offline"}, no onUpdate, cache kept', r.ok === false && r.error === 'offline' && upsO.length === 0 && (await sO.info()).gems === 100, [r, upsO]);
    srv.players[SID].owned = ['aurora'];
    srv.players[SID].gems = 2000;
  }

  // ---------- other errors ----------
  srv.canBuy = false;
  const sL = mk();
  r = await sL.open('es');
  check('open() reports canBuy:false', r.ok === true && r.canBuy === false && r.currency === 'IDR', r);
  r = await sL.buy('g500');
  check('locked account -> locked', r.ok === false && r.error === 'locked', r);
  srv.canBuy = true;
  r = await mk({ steamOpts: { ticketFails: true } }).open('en');
  check('Steam gives no auth ticket -> nosteam', r.ok === false && r.error === 'nosteam', r);
  srv.forceSteamid = nextSid();
  r = await mk().open('en');
  srv.forceSteamid = null;
  check('the server signs in another SteamID -> auth', r.ok === false && r.error === 'auth', r);
  const sB = mk();
  const bad = [await sB.open('fr'), await sB.open(5), await sB.buy('G500'), await sB.buy('g5/0'), await sB.buy(500), await sB.buy('a'.repeat(33)), await sB.unlock(''), await sB.unlock({})];
  check('bad arguments -> bad, nothing sent', bad.every((x) => x.ok === false && x.error === 'bad') && sB.steam.issued === 0, bad);
  r = await sB.buy('g9999');
  check('unknown pack (server: pack) -> bad', r.ok === false && r.error === 'bad', r);

  // ---------- dispose ----------
  const sD = mk();
  n = srv.list.length;
  t = track(sD.buy('g500'));
  await srv.newOrder(n);
  sD.dispose();
  r = await Promise.race([t.p, delay(2000).then(() => 'hang')]);
  check('dispose() during a purchase: it ends (timeout), the callback is disconnected', r !== 'hang' && r.error === 'timeout' && sD.steam.disconnected === true, r);
  check('after dispose(): info() off, calls -> off', (await sD.info()).enabled === false && (await sD.open('en')).error === 'off');

  // ---------- pluggable transport (fetchImpl) ----------
  const sF = mk({ fetchImpl: (url, init) => fetch(url.replace(`https://127.0.0.1:${srv.port}`, `http://127.0.0.1:${plain.port}`), init) });
  const np = plain.reqs.length;
  r = await sF.open('zh');
  check('fetchImpl is used as the transport when given', r.ok === true && plain.reqs.length === np + 1, r);

  // ---------- secrets never logged ----------
  const all = logs.join('\n');
  const leaked = [...srv.tokens, ...plain.tokens].filter((x) => all.includes(x)).length + steams.flatMap((x) => x.hexes).filter((x) => all.includes(x)).length;
  check('no session token or auth ticket in the log', leaked === 0 && logs.length > 0, leaked);

  for (const x of shops) x.dispose();
  await srv.close(); await plain.close();
  fs.rmSync(tmp, { recursive: true, force: true });
  if (failures.length || process.env.SHOP_LOG) console.log('client log:\n  ' + logs.join('\n  '));
  if (failures.length) { console.log(`FAILED: ${failures.length} check(s): ` + failures.join(' | ')); process.exit(1); }
  console.log('NO ERRORS');
  process.exit(0);
})().catch((e) => { console.error(e); try { fs.rmSync(tmp, { recursive: true, force: true }); } catch {} process.exit(1); });
