'use strict';
/*
 * End-to-end test of the gems shop (docs/SHOP.md): the REAL desktop client (shop_client.js createShop) talks
 * over pinned TLS to the REAL shop server (server/shop.js createServer), which talks to an in-process mock of
 * the Steam Web API (sandbox paths, plain HTTP on 127.0.0.1). Steam itself is a fake steamworks.js object.
 *
 *   node tests/shop_e2e.js     -> "NO ERRORS" as the last line when everything passed, exit code 1 otherwise
 *
 * Flow: info() with no cache -> open('id') with IDR prices -> overlay purchase of g1000 (callback authorized)
 * -> unlock aurora and quartz -> a new client instance on the same userData answers info() offline from the
 * verified cache -> overlay purchase canceled -> web purchase on a (fake) Steam Deck, approved after a few polls
 * -> refund report claws the gems back and the next open() shows it -> a client pinned to another certificate
 * (or with a fingerprint that does not match its cert) fails and the server sees no request.
 * Also: a paid order Steam then fails (canceled, not retried), a second account (USD fallback, cache of another
 * SteamID ignored), the web flow on macOS (openExternal), a lost overlay answer (/v1/status after the wait), a game
 * closed after paying (the server's pending sweep credits it), an expired session token (one new sign-in), and the
 * ledger adding up to every balance.
 * v1.6 review additions: the Steam Deck page opens as steam://openurl/<steamurl>; after the refund, a restarted
 * client's background refresh() writes the claw-back and calls onUpdate; cancel() during the overlay wait (one
 * /v1/status, the order stays pending) and the late overlay answer confirmed in the background (onUpdate).
 * v1.6.1 bundles: store.bundles in USD, Starter bought once ('once' the second time, bought:true), Complete bought with
 * 3 suits owned (paid back as gems, Prism added), 'owned' for a bundle whose suits are all owned, unlock(prism) refused,
 * and a refund of the Complete Bundle taking back exactly what it granted (once).
 * Needs openssl (the certificate command from docs/SHOP.md, with IP:127.0.0.1); skipped with a reason without it.
 */
const http = require('http');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync, spawnSync } = require('child_process');
const { createServer } = require('../server/shop.js');
const { createShop } = require('../shop_client.js');

const ROOT = path.resolve(__dirname, '..');
const KEY = 'E2EMOCKKEY' + crypto.randomBytes(12).toString('hex').toUpperCase(); // fake publisher key
const APPID = '480';
const IDENTITY = 'burrowlight-shop';
// Fake players, below the range Steam uses for real accounts.
const SID = '76561190000000042';      // Indonesian wallet (IDR)
const SID2 = '76561190000000043';     // wallet currency not in the table (GBP) -> USD
const CATALOG = JSON.parse(fs.readFileSync(path.join(ROOT, 'server', 'catalog.json'), 'utf8'));
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'burrowlight-shope2e-'));

/* ----- checks ----- */
let passes = 0;
const failures = [];
const show = (v) => { try { return JSON.stringify(v, (_k, x) => (typeof x === 'bigint' ? x.toString() : x)).slice(0, 700); } catch { return String(v); } };
function check(name, cond, detail) {
  if (cond) { passes++; console.log('ok   ' + name); return true; }
  failures.push(name);
  console.log('FAIL ' + name + (detail !== undefined ? ' -> ' + show(detail) : ''));
  return false;
}
const keys = (o) => (o && typeof o === 'object' ? Object.keys(o).sort().join(',') : '<' + typeof o + '>');
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
const iso = (ms) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z');
// The server's clock (and Steam's): real time plus a skew the test moves forward (sweep after 1 minute, tokens after 2 hours).
let skew = 0;
const clock = () => Date.now() + skew;
{
  const v = spawnSync('openssl', ['version'], { stdio: 'ignore' });
  if (v.error || v.status !== 0) { console.log('skipped: openssl not found (it makes the test certificates)'); console.log('NO ERRORS'); process.exit(0); }
}
const watchdog = setTimeout(() => { console.log('FAIL the end-to-end test did not finish within 120 s'); process.exit(1); }, 120e3);
watchdog.unref();

/* ----- certificates (the openssl command from docs/SHOP.md / deploy/shop.sh, with IP:127.0.0.1) ----- */
function selfSigned(name) {
  const dir = path.join(tmp, name);
  fs.mkdirSync(dir);
  execFileSync('openssl', ['req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-days', '3650',
    '-subj', '/CN=burrowlight-shop', '-addext', 'subjectAltName=IP:127.0.0.1', '-keyout', 'key.pem', '-out', 'cert.pem'], { cwd: dir, stdio: 'pipe' });
  const certFile = path.join(dir, 'cert.pem'), keyFile = path.join(dir, 'key.pem');
  const cert = fs.readFileSync(certFile, 'utf8');
  return { certFile, keyFile, cert, fp: new crypto.X509Certificate(cert).fingerprint256 };
}

/* ----- mock Steam Web API (sandbox) ----- */
// Each method: [interface, version, HTTP method]. 'micro' is ISteamMicroTxnSandbox (the server runs with sandbox on).
const SPEC = {
  AuthenticateUserTicket: ['ISteamUserAuth', 'v1', 'GET'], GetUserInfo: ['micro', 'v2', 'GET'], InitTxn: ['micro', 'v3', 'POST'],
  FinalizeTxn: ['micro', 'v2', 'POST'], QueryTxn: ['micro', 'v3', 'GET'], GetReport: ['micro', 'v5', 'GET'],
};
function startMock() {
  const m = { calls: [], violations: [], tickets: new Map(), users: new Map(), txns: new Map(), report: [], chargebacks: [], onInit: null, nextTrans: 7100000000000000001n };
  m.callsOf = (method, oid) => m.calls.filter((c) => c.method === method && (!oid || c.params.orderid === oid));
  function handle(req, res, body) {
    const u = new URL(req.url, 'http://127.0.0.1');
    const [iface, method, ver] = u.pathname.split('/').filter(Boolean);
    const post = req.method === 'POST';
    const params = Object.fromEntries(post ? new URLSearchParams(body) : u.searchParams);
    m.calls.push({ iface, method, ver, http: req.method, params });
    const send = (code, text) => { if (!res.writableEnded) { res.writeHead(code, { 'content-type': 'application/json' }); res.end(text); } };
    const okp = (p) => send(200, JSON.stringify({ response: { result: 'OK', params: p } }));
    const failure = (code, desc) => send(200, JSON.stringify({ response: { result: 'Failure', error: { errorcode: code, errordesc: desc } } }));
    const spec = SPEC[method];
    if (!spec) { m.violations.push('unknown path ' + u.pathname); return send(404, '{}'); }
    const want = spec[0] === 'micro' ? 'ISteamMicroTxnSandbox' : spec[0];
    if (u.pathname !== '/' + want + '/' + method + '/' + spec[1] + '/') { m.violations.push(method + ' called at ' + u.pathname); return send(404, '{}'); }
    if (req.method !== spec[2]) m.violations.push(method + ' sent as ' + req.method);
    if (post && !/^application\/x-www-form-urlencoded/.test(String(req.headers['content-type'] || ''))) m.violations.push(method + ' is not form-encoded');
    if (post && u.search) m.violations.push(method + ' has a query string');
    if (params.key !== KEY) { m.violations.push(method + ' without the key'); return send(403, '<html>Forbidden</html>'); }
    if (params.appid !== APPID) m.violations.push(method + ' appid ' + params.appid);

    if (method === 'AuthenticateUserTicket') {
      const t = m.tickets.get(params.ticket);
      if (params.identity !== IDENTITY || !t || t.identity !== IDENTITY) return send(200, JSON.stringify({ response: { error: { errorcode: 101, errordesc: 'Invalid ticket' } } }));
      return send(200, JSON.stringify({ response: { params: { result: 'OK', steamid: t.steamid, ownersteamid: t.steamid, vacbanned: false, publisherbanned: false } } }));
    }
    if (method === 'GetUserInfo') {
      const p = m.users.get(params.steamid);
      if (!p) return failure(10, 'User not found');
      return okp({ state: '', country: p.country, currency: p.currency, status: 'Active' });
    }
    if (method === 'InitTxn') {
      const oid = params.orderid;
      if (!/^\d{1,20}$/.test(oid || '') || oid === '0' || BigInt(oid) >= 2n ** 63n) m.violations.push('InitTxn orderid ' + oid);
      if (m.txns.has(oid)) return failure(8, 'Duplicate order');
      const transid = String(m.nextTrans++);
      const t = { orderid: oid, transid, steamid: params.steamid, status: 'Init', itemid: params['itemid[0]'], amount: params['amount[0]'], currency: params.currency, web: params.usersession === 'web', approveAfter: 0, queries: 0, finalizes: 0 };
      m.txns.set(oid, t);
      const extra = t.web ? ',"steamurl":"https://127.0.0.1:1/checkout/approvetxn/' + transid + '/"' : '';
      if (t.web) t.steamurl = 'https://127.0.0.1:1/checkout/approvetxn/' + transid + '/';
      // uint64 values as bare JSON numbers, as Steam sends them: the server must keep every digit.
      res.on('finish', () => { if (m.onInit) { const fn = m.onInit; setTimeout(() => fn(t), 25); } });
      return send(200, '{"response":{"result":"OK","params":{"orderid":' + oid + ',"transid":' + transid + extra + '}}}');
    }
    if (method === 'FinalizeTxn') {
      const t = m.txns.get(params.orderid);
      if (!t) return failure(100, 'Order not found');
      t.finalizes++;
      if (t.failFinalize) { t.status = 'Failed'; return failure(100, 'Transaction failed'); }   // Steam ends the order unpaid
      if (t.status !== 'Approved') return failure(100, 'Order not approved');
      t.status = 'Succeeded';
      return send(200, '{"response":{"result":"OK","params":{"orderid":' + t.orderid + ',"transid":' + t.transid + '}}}');
    }
    if (method === 'QueryTxn') {
      const t = m.txns.get(params.orderid);
      if (!t) return failure(100, 'Order not found');
      t.queries++;
      // The web flow: the player approves on the Steam page after a couple of polls.
      if (t.status === 'Init' && t.approveAfter && t.queries > t.approveAfter) t.status = 'Approved';
      return send(200, '{"response":{"result":"OK","params":{"orderid":' + t.orderid + ',"transid":' + t.transid + ',"steamid":"' + t.steamid +
        '","status":"' + t.status + '","currency":"' + t.currency + '","time":"' + iso(clock()) + '","country":"ID","usstate":"","items":[{"itemid":' +
        t.itemid + ',"qty":1,"amount":' + t.amount + ',"vat":0,"itemstatus":"' + t.status + '"}]}}}');
    }
    if (method === 'GetReport') {
      // GAMESALES lists the InitTxn transactions (refunds among them), CHARGEBACK the revoked ones.
      if (!['GAMESALES', 'CHARGEBACK'].includes(params.type) || params.maxresults !== '1000' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(params.time || '')) m.violations.push('GetReport params ' + show(params));
      const from = Date.parse(params.time);
      const orders = (params.type === 'CHARGEBACK' ? m.chargebacks : m.report).filter((o) => Date.parse(o.time) >= from);
      return okp({ count: orders.length, orders });
    }
    return send(404, '{}');
  }
  m.srv = http.createServer((req, res) => {
    let body = '';
    req.setEncoding('utf8');
    req.on('data', (c) => { body += c; });
    req.on('end', () => handle(req, res, body));
  });
  return new Promise((resolve) => m.srv.listen(0, '127.0.0.1', () => { m.port = m.srv.address().port; resolve(m); }));
}

/* ----- fake Steam (steamworks.js shape) ----- */
const allTickets = [];
function fakeSteam(mock, steamid, o = {}) {
  const s = { handlers: [], deck: !!o.deck, pages: [], issued: 0, canceled: 0, fired: 0 };
  s.auth = {
    getAuthTicketForWebApi: async (identity) => {
      const bytes = Buffer.concat([Buffer.from([0x14, 0, 0, 0]), crypto.randomBytes(28)]);
      const hex = bytes.toString('hex');
      mock.tickets.set(hex, { steamid, identity });
      allTickets.push(hex);
      s.issued++;
      return { getBytes: () => bytes, cancel: () => { s.canceled++; } };
    },
  };
  s.callback = {
    SteamCallback: { MicroTxnAuthorizationResponse: 9 },
    register: (kind, fn) => { const h = { kind, fn }; s.handlers.push(h); return { disconnect: () => { s.handlers = s.handlers.filter((x) => x !== h); } }; },
  };
  s.localplayer = { getSteamId: () => ({ steamId64: BigInt(steamid), steamId32: 'STEAM_0:0:21', accountId: 21 }) };
  s.utils = { isSteamRunningOnSteamDeck: () => s.deck };
  s.overlay = { activateToWebPage: (url) => { s.pages.push(url); } };
  // MicroTxnAuthorizationResponse, as steamworks.js hands it over (order_id as a bigint)
  s.fire = (orderid, authorized) => { s.fired++; for (const h of s.handlers) if (h.kind === 9) h.fn({ app_id: Number(APPID), order_id: BigInt(orderid), authorized }); };
  return s;
}

(async () => {
  const mock = await startMock();
  mock.users.set(SID, { currency: 'IDR', country: 'ID' });
  mock.users.set(SID2, { currency: 'GBP', country: 'GB' });
  const cert = selfSigned('server'), other = selfSigned('other');
  const dataDir = path.join(tmp, 'data');
  const srvLogs = [];
  const server = createServer({
    steamKey: KEY, appid: APPID, sandbox: true, tlsCert: cert.certFile, tlsKey: cert.keyFile, host: '127.0.0.1',
    dataDir, steamApi: 'http://127.0.0.1:' + mock.port, identity: IDENTITY, timers: false, now: clock, log: (s) => srvLogs.push(String(s)),
  });
  const port = await server.listen(0);
  // One log line per request: "<time> <METHOD> <path> <status> <ms>ms <steamid|->"
  const reqLines = () => srvLogs.filter((l) => /^\d{4}-\d\d-\d\dT\S+Z [A-Z]+ \S+ \d{3} \d+ms \S+$/.test(l));
  const db = () => JSON.parse(fs.readFileSync(path.join(dataDir, 'db.json'), 'utf8'));
  const ledger = () => fs.readFileSync(path.join(dataDir, 'ledger.jsonl'), 'utf8').trim().split('\n').filter(Boolean).map((l) => JSON.parse(l));

  // shop.json as deploy/shop.sh prints it: the server's certificate, its SHA-256 fingerprint and the signing key.
  const shopJson = path.join(tmp, 'shop.json');
  fs.writeFileSync(shopJson, JSON.stringify({ url: 'https://127.0.0.1:' + port, cert: cert.cert, fingerprint: cert.fp, pub: server.publicKeyPem, identity: IDENTITY }, null, 2));
  const cfg = JSON.parse(fs.readFileSync(shopJson, 'utf8'));
  check('shop.json: fingerprint is AA:BB:... (Node fingerprint256) and pub is the server key', /^[0-9A-F]{2}(:[0-9A-F]{2}){31}$/.test(cfg.fingerprint) && cfg.pub === server.publicKeyPem
    && crypto.createPublicKey(cfg.pub).asymmetricKeyType === 'ed25519', cfg.fingerprint);

  const userData = path.join(tmp, 'userData');
  fs.mkdirSync(userData);
  const entFile = path.join(userData, 'saves', 'shop_ent.json');
  const cliLogs = [];
  const TIMING = { reqMs: 8000, waitMs: 15000, pollMs: 40, tickMs: 10, retryMs: [50, 100, 200] };
  const clients = [];
  const external = [];
  const mkClient = (steam, o = {}) => {
    const c = createShop({ steam, config: cfg, userData, log: (t) => cliLogs.push(String(t)), timing: TIMING, platform: 'linux', openExternal: async (u) => { external.push(u); }, ...o });
    clients.push(c);
    return c;
  };
  const verifyEnt = (ent) => {
    if (!ent || keys(ent) !== 'p,s' || typeof ent.p !== 'string' || typeof ent.s !== 'string') return null;
    if (!crypto.verify(null, Buffer.from(ent.p), crypto.createPublicKey(server.publicKeyPem), Buffer.from(ent.s, 'base64'))) return null;
    return JSON.parse(Buffer.from(ent.p, 'base64').toString('utf8'));
  };
  // wallet = {gems, owned:[skin ids], ent:{p, s}} with p = base64(JSON {steamid, owned, gems, t}) signed by the server key
  const walletIs = (w, gems, owned, steamid = SID) => {
    if (!w || keys(w) !== 'ent,gems,owned' || w.gems !== gems || !same(w.owned, owned)) return false;
    const d = verifyEnt(w.ent);
    return !!d && keys(d) === 'gems,owned,steamid,t' && d.steamid === steamid && d.gems === gems && same(d.owned, owned) && Number.isFinite(d.t);
  };
  const cacheIs = (gems, owned) => {
    try { const d = verifyEnt(JSON.parse(fs.readFileSync(entFile, 'utf8'))); return !!d && d.steamid === SID && d.gems === gems && same(d.owned, owned); } catch { return false; }
  };
  const expectStore = (cur, bought) => ({
    packs: CATALOG.packs.map((p) => ({ id: p.id, gems: p.gems, amount: p.prices[cur], currency: cur })),
    skins: CATALOG.skins.filter((s) => s.gems).map((s) => ({ id: s.id, gems: s.gems })),
    bundles: CATALOG.bundles.map((b) => ({ id: b.id, gems: b.gems, skins: b.skins, amount: b.prices[cur], currency: cur, once: b.once === true, bought: !!(bought && b.once) })),
  });

  try {
    /* ---------- 1. info() before anything: no cache ---------- */
    console.log('--- info() with no cache');
    const steamA = fakeSteam(mock, SID);
    const A = mkClient(steamA);
    let n0 = reqLines().length;
    let i = await A.info();
    check('info() before anything: {enabled:true, owned:[], gems:0}', same(i, { enabled: true, owned: [], gems: 0 }), i);
    check('info() sent nothing and wrote no cache', reqLines().length === n0 && mock.calls.length === 0 && !fs.existsSync(entFile), [reqLines().length, mock.calls.length]);
    check('the client registered MicroTxnAuthorizationResponse (9) once', steamA.handlers.length === 1 && steamA.handlers[0].kind === 9, steamA.handlers.length);

    /* ---------- 2. open('id'): IDR prices ---------- */
    console.log('--- open(id)');
    let r = await A.open('id');
    check('open(): {ok, store, wallet, currency, canBuy}', r && r.ok === true && keys(r) === 'canBuy,currency,ok,store,wallet', r);
    check('open(): Indonesian player gets currency IDR and canBuy', r.currency === 'IDR' && r.canBuy === true, [r.currency, r.canBuy]);
    check('open(): store packs in IDR hundredths (44.999 / 89.999 / 206.999) and 6 skins at 500 gems', same(r.store, expectStore('IDR'))
      && same(r.store.packs.map((p) => p.amount), [4499900, 8999900, 20699900]) && r.store.skins.length === 6 && r.store.skins.every((s) => s.gems === 500), r.store);
    check('open(): wallet {gems:0, owned:[], ent} signed for this SteamID', walletIs(r.wallet, 0, []), r.wallet);
    const auth = mock.callsOf('AuthenticateUserTicket');
    check('session: AuthenticateUserTicket with key, appid, the hex ticket from Steam and identity', auth.length === 1 && keys(auth[0].params) === 'appid,identity,key,ticket'
      && auth[0].params.identity === IDENTITY && mock.tickets.get(auth[0].params.ticket) && /^[0-9a-f]+$/.test(auth[0].params.ticket) && steamA.issued === 1, auth.map((c) => c.params.identity));
    const gui = mock.callsOf('GetUserInfo');
    check('session: GetUserInfo v2 for the verified steamid (sandbox)', gui.length === 1 && gui[0].params.steamid === SID && gui[0].iface === 'ISteamMicroTxnSandbox', gui.map((c) => c.params));
    check('open(): the verified entitlement is cached in saves/shop_ent.json', cacheIs(0, []));
    check('open(): server logged the session request with the steamid', reqLines().some((l) => / POST \/v1\/session 200 \d+ms 76561190000000042$/.test(l)), reqLines());

    /* ---------- 3. buy('g1000') through the overlay, authorized ---------- */
    console.log('--- buy(g1000) authorized');
    mock.onInit = (t) => { t.status = 'Approved'; steamA.fire(t.orderid, true); };   // the player pays in the overlay
    r = await A.buy('g1000');
    mock.onInit = null;
    check('buy(): {ok:true, wallet} with 1000 gems', r && r.ok === true && keys(r) === 'ok,wallet' && walletIs(r.wallet, 1000, []), r);
    const init1 = mock.callsOf('InitTxn');
    const oid1 = init1.length === 1 ? init1[0].params.orderid : null;
    const ip1 = init1.length === 1 ? init1[0].params : {};
    check('InitTxn: exactly key, orderid, steamid, appid, itemcount, language, currency, itemid[0], qty[0], amount[0], description[0]',
      keys(ip1) === 'amount[0],appid,currency,description[0],itemcount,itemid[0],key,language,orderid,qty[0],steamid', keys(ip1));
    check('InitTxn: 1000 Gems, item 2, IDR 8999900, language en, itemcount 1, qty 1, this steamid', ip1.steamid === SID && ip1.itemcount === '1' && ip1.language === 'en'
      && ip1.currency === 'IDR' && ip1['itemid[0]'] === '2' && ip1['qty[0]'] === '1' && ip1['amount[0]'] === '8999900' && ip1['description[0]'] === '1000 Gems', ip1);
    check('InitTxn: orderid is a decimal uint64 from 63 bits', /^\d{1,19}$/.test(oid1 || '') && BigInt(oid1) > 0n && BigInt(oid1) < 2n ** 63n, oid1);
    const fin1 = mock.callsOf('FinalizeTxn', oid1);
    check('FinalizeTxn v2 once with key, orderid, appid', fin1.length === 1 && keys(fin1[0].params) === 'appid,key,orderid', fin1.map((c) => c.params));
    let d = db();
    const o1 = d.orders[oid1];
    check('db: order {steamid, pack, currency, amount, status done, transid, created, updated}', o1 && o1.steamid === SID && o1.pack === 'g1000' && o1.currency === 'IDR'
      && o1.amount === 8999900 && o1.status === 'done' && o1.transid === mock.txns.get(oid1).transid && Number.isFinite(o1.created) && Number.isFinite(o1.updated), o1);
    check('db: player has 1000 gems', d.players[SID] && d.players[SID].gems === 1000 && same(d.players[SID].owned, []), d.players[SID]);
    check('ledger: one credit line for the order', ledger().filter((l) => l.kind === 'credit' && l.orderid === oid1 && l.gems === 1000).length === 1, ledger());
    check('server: /v1/buy and /v1/confirm answered 200', reqLines().some((l) => / POST \/v1\/buy 200 /.test(l)) && reqLines().some((l) => / POST \/v1\/confirm 200 /.test(l)));
    i = await A.info();
    check('info() after the purchase: 1000 gems from the cache', same(i, { enabled: true, owned: [], gems: 1000 }) && cacheIs(1000, []), i);

    /* ---------- 4. unlock aurora and quartz ---------- */
    console.log('--- unlock');
    r = await A.unlock('aurora');
    check('unlock(aurora): {ok:true, wallet} 500 gems, owns aurora', r && r.ok === true && keys(r) === 'ok,wallet' && walletIs(r.wallet, 500, ['aurora']), r);
    r = await A.unlock('quartz');
    check('unlock(quartz): 0 gems, owns aurora and quartz', r && r.ok === true && walletIs(r.wallet, 0, ['aurora', 'quartz']), r);
    r = await A.unlock('bastion');
    check('unlock(bastion) with 0 gems: {ok:false, error:"gems"}', same(r, { ok: false, error: 'gems' }), r);
    r = await A.unlock('aurora');
    check('unlock(aurora) again: owned, nothing taken', r && r.ok === true && walletIs(r.wallet, 0, ['aurora', 'quartz']), r);
    d = db();
    check('db: 0 gems, owned [aurora, quartz]', d.players[SID].gems === 0 && same(d.players[SID].owned, ['aurora', 'quartz']), d.players[SID]);
    check('ledger: two unlock lines of -500', ledger().filter((l) => l.kind === 'unlock' && l.gems === -500).length === 2);
    check('cache: 0 gems, aurora and quartz', cacheIs(0, ['aurora', 'quartz']));

    /* ---------- 5. a new client instance (app restarted) answers info() offline from the verified cache ---------- */
    console.log('--- restart: info() from the cache');
    A.dispose();
    check('dispose() disconnected the purchase callback', steamA.handlers.length === 0);
    const steamB = fakeSteam(mock, SID);
    n0 = reqLines().length;
    const m0 = mock.calls.length;
    const B = mkClient(steamB);
    i = await B.info();
    check('new createShop, same userData: info() {enabled:true, owned:[aurora, quartz], gems:0}', same(i, { enabled: true, owned: ['aurora', 'quartz'], gems: 0 }), i);
    check('info() on the new instance sent nothing (no server request, no Steam ticket)', reqLines().length === n0 && mock.calls.length === m0 && steamB.issued === 0);
    const dead = mkClient(fakeSteam(mock, SID), { config: { ...cfg, url: 'https://127.0.0.1:1' } });
    i = await dead.info();
    check('info() with the server unreachable: the same, from the cache', same(i, { enabled: true, owned: ['aurora', 'quartz'], gems: 0 }), i);
    r = await dead.open('id');
    check('open() with the server unreachable: {ok:false, error:"offline"}', same(r, { ok: false, error: 'offline' }), r);
    dead.dispose();

    /* ---------- 6. buy canceled in the overlay ---------- */
    console.log('--- buy(g500) canceled');
    r = await B.open('id');
    check('open() on the new instance: wallet 0 gems, aurora and quartz', r.ok === true && walletIs(r.wallet, 0, ['aurora', 'quartz']), r);
    const nInit = mock.callsOf('InitTxn').length;
    mock.onInit = (t) => { steamB.fire(t.orderid, false); };   // the player closes the overlay without paying
    r = await B.buy('g500');
    mock.onInit = null;
    check('buy() canceled: {ok:false, error:"canceled"}', same(r, { ok: false, error: 'canceled' }), r);
    const init2 = mock.callsOf('InitTxn');
    const oid2 = init2.length === nInit + 1 ? init2[nInit].params.orderid : null;
    check('canceled: InitTxn for g500 (item 1, IDR 4499900, "500 Gems")', oid2 && init2[nInit].params['itemid[0]'] === '1' && init2[nInit].params['amount[0]'] === '4499900'
      && init2[nInit].params['description[0]'] === '500 Gems', init2.map((c) => c.params['itemid[0]']));
    check('canceled: no FinalizeTxn for the order', oid2 && mock.callsOf('FinalizeTxn', oid2).length === 0);
    check('canceled: a new order id', oid2 && oid2 !== oid1);
    d = db();
    check('db: canceled order is "canceled", gems unchanged', d.orders[oid2] && d.orders[oid2].status === 'canceled' && d.players[SID].gems === 0, [d.orders[oid2], d.players[SID]]);
    i = await B.info();
    check('info() after the cancel: unchanged', same(i, { enabled: true, owned: ['aurora', 'quartz'], gems: 0 }), i);

    // The player authorized, but Steam ends the transaction unpaid (FinalizeTxn fails, QueryTxn says Failed):
    // a final answer, so the client reports canceled at once instead of retrying /v1/confirm.
    console.log('--- buy(g500) authorized, Steam fails the transaction');
    const nInitF = mock.callsOf('InitTxn').length;
    const nConfirm = reqLines().filter((l) => / POST \/v1\/confirm /.test(l)).length;
    mock.onInit = (t) => { t.status = 'Approved'; t.failFinalize = true; steamB.fire(t.orderid, true); };
    r = await B.buy('g500');
    mock.onInit = null;
    const initF = mock.callsOf('InitTxn');
    const oidF = initF.length === nInitF + 1 ? initF[nInitF].params.orderid : null;
    check('Steam failed the paid order: {ok:false, error:"canceled"}', same(r, { ok: false, error: 'canceled' }), r);
    check('Steam failed the paid order: /v1/confirm sent once (a final answer is not retried)', reqLines().filter((l) => / POST \/v1\/confirm /.test(l)).length - nConfirm === 1,
      reqLines().filter((l) => / POST \/v1\/confirm /.test(l)).slice(nConfirm));
    d = db();
    check('db: the failed order is canceled, no gems', oidF && d.orders[oidF] && d.orders[oidF].status === 'canceled' && d.players[SID].gems === 0 && mock.callsOf('QueryTxn', oidF).length === 1,
      oidF && d.orders[oidF]);

    /* ---------- 7. web purchase on a Steam Deck (overlay does not show in Electron there) ---------- */
    console.log('--- buy(g500) web flow (Steam Deck)');
    B.dispose();
    const steamC = fakeSteam(mock, SID, { deck: true });
    const C = mkClient(steamC);
    r = await C.open('id');
    check('Steam Deck client: open() ok', r.ok === true && walletIs(r.wallet, 0, ['aurora', 'quartz']), r);
    const nInit3 = mock.callsOf('InitTxn').length, nExt3 = external.length;
    const nStatus = reqLines().filter((l) => / POST \/v1\/status /.test(l)).length;
    mock.onInit = (t) => { t.approveAfter = 2; };   // Init for two QueryTxn calls, then Approved
    r = await C.buy('g500');
    mock.onInit = null;
    check('web buy(): {ok:true, wallet} with 500 gems', r && r.ok === true && keys(r) === 'ok,wallet' && walletIs(r.wallet, 500, ['aurora', 'quartz']), r);
    const init3 = mock.callsOf('InitTxn');
    const ip3 = init3.length === nInit3 + 1 ? init3[nInit3].params : {};
    const oid3 = ip3.orderid;
    check('web InitTxn: usersession=web and ipaddress of the request (127.0.0.1)', ip3.usersession === 'web' && ip3.ipaddress === '127.0.0.1'
      && keys(ip3) === 'amount[0],appid,currency,description[0],ipaddress,itemcount,itemid[0],key,language,orderid,qty[0],steamid,usersession', ip3);
    const t3 = oid3 && mock.txns.get(oid3);
    check('web: the steamurl from InitTxn was opened as steam://openurl/<steamurl> (not activateToWebPage)', t3 && same(external.slice(nExt3), ['steam://openurl/' + t3.steamurl]) && steamC.pages.length === 0, [steamC.pages, external]);
    check('web: finished without any MicroTxnAuthorizationResponse callback', steamC.fired === 0 && steamC.handlers.length === 1, steamC.fired);
    const polls = reqLines().filter((l) => / POST \/v1\/status 200 /.test(l)).length - nStatus;
    check('web: /v1/status polled until Steam approved (>= 3 polls), QueryTxn each time', polls >= 3 && t3.queries === polls, [polls, t3 && t3.queries]);
    check('web: FinalizeTxn once after Approved, Steam says Succeeded', mock.callsOf('FinalizeTxn', oid3).length === 1 && t3.status === 'Succeeded');
    d = db();
    check('db: web order done, 500 gems', d.orders[oid3] && d.orders[oid3].status === 'done' && d.orders[oid3].pack === 'g500' && d.players[SID].gems === 500, d.orders[oid3]);
    check('cache after the web purchase: 500 gems', cacheIs(500, ['aurora', 'quartz']));

    /* ---------- 8. refund report claws the gems back ---------- */
    console.log('--- refund report');
    const t1 = mock.txns.get(oid1);
    const now = iso(clock());
    mock.report.push({ orderid: oid1, transid: t1.transid, steamid: SID, status: 'Refunded', currency: 'IDR', time: now, country: 'ID', usstate: '',
      items: [{ itemid: 2, qty: 1, amount: 8999900, vat: 0, itemstatus: 'Refunded' }] });
    mock.report.push({ orderid: oid3, transid: t3.transid, steamid: SID, status: 'Succeeded', currency: 'IDR', time: now, country: 'ID', usstate: '',
      items: [{ itemid: 1, qty: 1, amount: 4499900, vat: 0, itemstatus: 'Succeeded' }] });
    const rep = await server.runReport();
    check('runReport(): 2 orders read, 1 refund applied', rep && rep.orders === 2 && rep.refunds === 1, rep);
    const gr = mock.callsOf('GetReport');
    check('GetReport v5: key, appid, type GAMESALES and CHARGEBACK, time, maxresults 1000', gr.length >= 2 && gr.every((c) => keys(c.params) === 'appid,key,maxresults,time,type')
      && gr.some((c) => c.params.type === 'GAMESALES') && gr.some((c) => c.params.type === 'CHARGEBACK'), gr.map((c) => c.params));
    d = db();
    check('db: 500 - 1000 < 0 -> the last unlocked skin (quartz) is taken back, 0 gems, owns aurora', d.players[SID].gems === 0 && same(d.players[SID].owned, ['aurora']), d.players[SID]);
    check('db: the refunded order is marked, the web order is not', d.orders[oid1].status === 'refunded' && d.orders[oid1].refund && d.orders[oid3].status === 'done', [d.orders[oid1].status, d.orders[oid3].status]);
    check('ledger: refund -1000 and skin_removed quartz +500', ledger().some((l) => l.kind === 'refund' && l.orderid === oid1 && l.gems === -1000)
      && ledger().some((l) => l.kind === 'skin_removed' && l.skin === 'quartz' && l.gems === 500));
    i = await C.info();
    check('info() before the next open(): still the cached wallet (offline view)', same(i, { enabled: true, owned: ['aurora', 'quartz'], gems: 500 }), i);
    r = await C.open('id');
    check('next open(): wallet 0 gems, owned [aurora]', r.ok === true && walletIs(r.wallet, 0, ['aurora']), r.wallet);
    i = await C.info();
    check('info() after open(): the refund is in the cache', same(i, { enabled: true, owned: ['aurora'], gems: 0 }) && cacheIs(0, ['aurora']), i);
    // A restarted game with the old cache: the background refresh at start writes the claw-back and tells the game.
    {
      const steamR = fakeSteam(mock, SID);
      const R = mkClient(steamR);
      const ups = [];
      R.onUpdate((x) => ups.push(x));
      r = await R.refresh();
      check('background refresh(): GET /v1/wallet, onUpdate({enabled:true, owned:[aurora], gems:0})', r.ok === true && ups.length === 1
        && same(ups[0], { enabled: true, owned: ['aurora'], gems: 0 }) && reqLines().some((l) => / GET \/v1\/wallet 200 /.test(l)), [r, ups]);
      R.dispose();
    }
    const rep2 = await server.runReport();
    check('runReport() again: the refund is applied only once', rep2 && rep2.refunds === 0 && db().players[SID].gems === 0 && same(db().players[SID].owned, ['aurora']), [rep2, db().players[SID]]);

    /* ---------- 9. wrong pin: no request reaches the server ---------- */
    console.log('--- wrong certificate pin');
    n0 = reqLines().length;
    const m9 = mock.calls.length;
    const W = mkClient(fakeSteam(mock, SID), { config: { ...cfg, cert: other.cert, fingerprint: other.fp } });
    r = await W.open('id');
    check('pinned to another certificate: open() {ok:false, error:"offline"}', same(r, { ok: false, error: 'offline' }), r);
    r = await W.unlock('comet');
    check('pinned to another certificate: unlock() {ok:false, error:"offline"}', same(r, { ok: false, error: 'offline' }), r);
    r = await W.buy('g500');
    check('pinned to another certificate: buy() {ok:false, error:"offline"}', same(r, { ok: false, error: 'offline' }), r);
    const W2 = mkClient(fakeSteam(mock, SID), { config: { ...cfg, fingerprint: other.fp } });
    r = await W2.open('id');
    check('fingerprint that does not match the cert: open() {ok:false, error:"off"}', same(r, { ok: false, error: 'off' }), r);
    i = await W2.info();
    check('fingerprint that does not match the cert: info() enabled:false', same(i, { enabled: false, owned: [], gems: 0 }), i);
    await delay(50);
    check('wrong pin: the server saw no request and Steam no call', reqLines().length === n0 && mock.calls.length === m9, reqLines().slice(n0));
    check('wrong pin: the server is still fine for the right pin', (await C.open('id')).ok === true);

    /* ---------- 10. another Steam account on the same PC, currency not in the table ---------- */
    console.log('--- another SteamID, USD fallback');
    const steamD = fakeSteam(mock, SID2);
    const D2 = mkClient(steamD);
    i = await D2.info();
    check('a cache of another SteamID is ignored: info() owned [] gems 0', same(i, { enabled: true, owned: [], gems: 0 }), i);
    r = await D2.open('en');
    check('GBP wallet: charged the USD prices (4.99 / 9.99 / 24.99)', r.ok === true && r.currency === 'USD' && same(r.store, expectStore('USD'))
      && same(r.store.packs.map((p) => p.amount), [499, 999, 2499]) && walletIs(r.wallet, 0, [], SID2), r);
    r = await D2.unlock('aurora');
    check('the other account owns nothing: unlock -> gems', same(r, { ok: false, error: 'gems' }), r);
    D2.dispose();

    /* ---------- 11. web purchase on macOS (steamurl opened in the browser), USD ---------- */
    console.log('--- buy(g500) web flow (macOS), USD');
    const steamM = fakeSteam(mock, SID2);
    const M = mkClient(steamM, { platform: 'darwin' });
    r = await M.open('en');
    check('macOS client: open() ok, USD', r.ok === true && r.currency === 'USD', r);
    const nInitM = mock.callsOf('InitTxn').length, nExt = external.length;
    mock.onInit = (t) => { t.approveAfter = 1; };
    r = await M.buy('g500');
    mock.onInit = null;
    const initM = mock.callsOf('InitTxn');
    const ipM = initM.length === nInitM + 1 ? initM[nInitM].params : {};
    const tM = ipM.orderid && mock.txns.get(ipM.orderid);
    check('macOS web buy(): {ok:true, wallet} with 500 gems', r && r.ok === true && walletIs(r.wallet, 500, [], SID2), r);
    check('macOS web InitTxn: USD 499, usersession=web', ipM.currency === 'USD' && ipM['amount[0]'] === '499' && ipM.usersession === 'web' && ipM.steamid === SID2, ipM);
    check('macOS: the steamurl was opened with openExternal, not the overlay', tM && same(external.slice(nExt), [tM.steamurl]) && steamM.pages.length === 0, [external, steamM.pages]);
    r = await M.unlock('aurora');
    check('the other account unlocks aurora with its own gems', r && r.ok === true && walletIs(r.wallet, 0, ['aurora'], SID2), r);
    check('db: the first account is untouched', db().players[SID].gems === 0 && same(db().players[SID].owned, ['aurora']), db().players[SID]);
    M.dispose();

    /* ---------- 12. the overlay answer never arrives, but the player paid: /v1/status after the wait credits it ---------- */
    console.log('--- overlay answer lost: status after the wait');
    const steamL = fakeSteam(mock, SID2);
    const Lc = mkClient(steamL, { timing: { ...TIMING, waitMs: 300 } });
    const nInitL = mock.callsOf('InitTxn').length;
    mock.onInit = (t) => { t.status = 'Approved'; };   // paid in the overlay, MicroTxnAuthorizationResponse lost
    r = await Lc.buy('g500');
    mock.onInit = null;
    const oidL = mock.callsOf('InitTxn').length === nInitL + 1 ? mock.callsOf('InitTxn')[nInitL].params.orderid : null;
    check('lost answer: buy() signs in by itself and ends {ok:true, wallet} 500 gems', r && r.ok === true && walletIs(r.wallet, 500, ['aurora'], SID2), r);
    check('lost answer: no /v1/confirm, the server finalized it from /v1/status (QueryTxn Approved)', oidL && mock.callsOf('FinalizeTxn', oidL).length === 1 && mock.callsOf('QueryTxn', oidL).length === 1
      && db().orders[oidL].status === 'done', oidL && db().orders[oidL]);
    Lc.dispose();

    /* ---------- 13. the game is closed after paying: the server's pending sweep credits the order ---------- */
    console.log('--- game closed after paying: sweep');
    const steamX = fakeSteam(mock, SID2);
    const X = mkClient(steamX);
    r = await X.open('en');
    check('open() before the purchase: 500 gems', r.ok === true && walletIs(r.wallet, 500, ['aurora'], SID2), r.wallet);
    const nInitX = mock.callsOf('InitTxn').length;
    mock.onInit = (t) => { t.status = 'Approved'; setTimeout(() => X.dispose(), 20); };   // paid, then the game quits before the answer
    r = await X.buy('g500');
    mock.onInit = null;
    const oidX = mock.callsOf('InitTxn').length === nInitX + 1 ? mock.callsOf('InitTxn')[nInitX].params.orderid : null;
    check('game closed during the purchase: buy() {ok:false, error:"timeout"}, order still pending', same(r, { ok: false, error: 'timeout' }) && oidX && db().orders[oidX].status === 'pending', [r, oidX && db().orders[oidX]]);
    let sw = await server.runSweep();
    check('sweep leaves an order younger than 1 minute alone', sw.checked === 0 && db().orders[oidX].status === 'pending', sw);
    skew += 61e3;
    sw = await server.runSweep();
    check('sweep after 1 minute: QueryTxn Approved -> FinalizeTxn -> credited once', sw.checked === 1 && sw.done === 1 && db().orders[oidX].status === 'done'
      && mock.callsOf('FinalizeTxn', oidX).length === 1 && db().players[SID2].gems === 1000, [sw, db().orders[oidX]]);
    const steamY = fakeSteam(mock, SID2);
    const Y = mkClient(steamY);
    i = await Y.info();
    check('restarted game, before open(): the cache still shows 500 (offline view)', same(i, { enabled: true, owned: ['aurora'], gems: 500 }), i);
    r = await Y.open('en');
    check('restarted game: open() shows the swept gems (1000)', r.ok === true && walletIs(r.wallet, 1000, ['aurora'], SID2), r.wallet);
    r = await Y.unlock('quartz');
    check('unlock(quartz) with the swept gems', r.ok === true && walletIs(r.wallet, 500, ['aurora', 'quartz'], SID2), r);

    /* ---------- 14. the session token expires (2 hours): one new sign-in, then the call goes through ---------- */
    console.log('--- expired session');
    skew += 2 * 3600e3 + 1000;
    const issued = steamY.issued, nLines = reqLines().length;
    r = await Y.unlock('bastion');
    const seq = reqLines().slice(nLines).map((l) => l.split(' ').slice(1, 4).join(' '));
    check('expired token: unlock() still works {ok:true, wallet} 0 gems, 3 suits', r.ok === true && walletIs(r.wallet, 0, ['aurora', 'quartz', 'bastion'], SID2), r);
    check('expired token: 401, a new auth ticket and /v1/session, then the unlock again', same(seq, ['POST /v1/unlock 401', 'POST /v1/session 200', 'POST /v1/unlock 200']) && steamY.issued === issued + 1, seq);

    /* ---------- 15. cancel() during the overlay wait, then the player pays late ---------- */
    console.log('--- cancel, then a late overlay answer');
    {
      const ups = [];
      Y.onUpdate((x) => ups.push(x));
      const nInitC = mock.callsOf('InitTxn').length, nSt = reqLines().filter((l) => / POST \/v1\/status /.test(l)).length;
      let txn = null;
      mock.onInit = (t) => { txn = t; Y.cancel(); };   // the overlay never shows; the player presses Cancel
      r = await Y.buy('g500');
      mock.onInit = null;
      const oidC = mock.callsOf('InitTxn').length === nInitC + 1 ? mock.callsOf('InitTxn')[nInitC].params.orderid : null;
      check('cancel(): buy() {ok:false, error:"canceled"} after one /v1/status, order still pending on the server', same(r, { ok: false, error: 'canceled' })
        && reqLines().filter((l) => / POST \/v1\/status /.test(l)).length - nSt === 1 && oidC && db().orders[oidC].status === 'pending', [r, oidC && db().orders[oidC]]);
      txn.status = 'Approved';
      steamY.fire(oidC, true);   // the overlay showed up late and the player paid
      for (let k = 0; k < 200 && !ups.length; k++) await delay(10);
      check('late answer: confirmed in the background, onUpdate({owned, gems:500})', ups.length === 1 && same(ups[0], { enabled: true, owned: ['aurora', 'quartz', 'bastion'], gems: 500 })
        && db().orders[oidC].status === 'done' && db().players[SID2].gems === 500, [ups, db().orders[oidC]]);
      check('cancel() with nothing running -> {ok:true}', same(await Y.cancel(), { ok: true }));
    }

    /* ---------- 16. bundles (v1.6.1): Starter once, Complete with suits already owned, refund of a bundle ---------- */
    console.log('--- bundles');
    {
      r = await Y.open('en');
      check('open(): store.bundles in USD (2.99 / 12.49 / 12.49 / 22.99), Starter not bought yet', r.ok === true && same(r.store, expectStore('USD', false))
        && same(r.store.bundles.map((b) => b.amount), [299, 1249, 1249, 2299]), r.store);
      const nI = mock.callsOf('InitTxn').length;
      mock.onInit = (t) => { t.status = 'Approved'; steamY.fire(t.orderid, true); };
      r = await Y.buy('starter');
      check('buy(starter): {ok:true, wallet} +500 gems', r.ok === true && walletIs(r.wallet, 1000, ['aurora', 'quartz', 'bastion'], SID2), r);
      const ipS = mock.callsOf('InitTxn')[nI] ? mock.callsOf('InitTxn')[nI].params : {};
      check('Starter InitTxn: item 4, USD 299, "Starter Bundle: 500 Gems"', ipS['itemid[0]'] === '4' && ipS['amount[0]'] === '299' && ipS.currency === 'USD' && ipS['description[0]'] === 'Starter Bundle: 500 Gems', ipS);
      r = await Y.buy('starter');
      check('buy(starter) again: {ok:false, error:"once"}, no new InitTxn', same(r, { ok: false, error: 'once' }) && mock.callsOf('InitTxn').length === nI + 1, r);
      r = await Y.open('en');
      check('open() after the Starter: bought:true', r.ok === true && same(r.store, expectStore('USD', true)), r.store && r.store.bundles);
      r = await Y.buy('complete');
      const ipC = mock.callsOf('InitTxn')[nI + 1] ? mock.callsOf('InitTxn')[nI + 1].params : {};
      const oidCo = ipC.orderid;
      check('buy(complete) with 3 suits owned: 7 suits incl. Prism, 3 x 500 gems paid back (1000 -> 2500)',
        r.ok === true && walletIs(r.wallet, 2500, ['aurora', 'quartz', 'bastion', 'comet', 'circuit', 'aegis', 'prism'], SID2), r);
      check('Complete InitTxn: item 7, USD 2299', ipC['itemid[0]'] === '7' && ipC['amount[0]'] === '2299', ipC);
      mock.onInit = null;
      check('db: the Complete order records what it granted', oidCo && same(db().orders[oidCo].grant, { skins: ['comet', 'circuit', 'aegis', 'prism'], back: 1500 }), oidCo && db().orders[oidCo]);
      r = await Y.buy('explorer');
      check('buy(explorer) with every suit owned: {ok:false, error:"owned"}', same(r, { ok: false, error: 'owned' }) && mock.callsOf('InitTxn').length === nI + 2, r);
      r = await Y.unlock('prism');
      check('unlock(prism): refused (only in the Complete Bundle) -> bad', same(r, { ok: false, error: 'bad' }), r);
      i = await Y.info();
      check('info(): the cache shows the Prism Suit', i.enabled === true && i.owned.includes('prism') && i.gems === 2500, i);
      const tC = mock.txns.get(oidCo);
      mock.report.push({ orderid: oidCo, transid: tC.transid, steamid: SID2, status: 'Refunded', currency: 'USD', time: iso(clock()), country: 'GB', usstate: '',
        items: [{ itemid: 7, qty: 1, amount: 2299, vat: 0, itemstatus: 'Refunded' }] });
      const repB = await server.runReport();
      check('Complete refunded: its 4 suits and the 1500 paid-back gems are taken, the 3 suits owned before stay', repB.refunds === 1 && db().players[SID2].gems === 1000
        && same(db().players[SID2].owned, ['aurora', 'quartz', 'bastion']) && db().orders[oidCo].status === 'refunded', [repB, db().players[SID2]]);
      r = await Y.open('en');
      check('next open(): wallet 1000 gems, 3 suits', r.ok === true && walletIs(r.wallet, 1000, ['aurora', 'quartz', 'bastion'], SID2), r.wallet);
      const repB2 = await server.runReport();
      check('runReport() again: the bundle refund is applied only once', repB2.refunds === 0 && db().players[SID2].gems === 1000, repB2);
    }

    /* ---------- contract hygiene ---------- */
    console.log('--- hygiene');
    check('mock Steam: only sandbox paths, right methods, key and appid on every call', mock.violations.length === 0, mock.violations);
    check('mock Steam: no call to the live ISteamMicroTxn interface', mock.calls.every((c) => c.iface !== 'ISteamMicroTxn'));
    const fin = db();
    for (const sid of [SID, SID2]) {
      const lines = ledger().filter((l) => l.steamid === sid);
      const sum = lines.reduce((a, l) => a + l.gems, 0);   // credit, unlock, refund, skin_removed and floor lines all carry the change
      check('ledger: the gem changes of ' + sid + ' add up to the balance (' + fin.players[sid].gems + ')', sum === fin.players[sid].gems && lines.every((l) => Number.isSafeInteger(l.gems)), [sum, lines.map((l) => l.kind + ' ' + l.gems)]);
    }
    const credits = ledger().filter((l) => l.kind === 'credit');
    check('ledger: every credited order once', new Set(credits.map((l) => l.orderid)).size === credits.length && credits.every((l) => fin.orders[l.orderid] && ['done', 'refunded'].includes(fin.orders[l.orderid].status)), credits.length);
    const logs = srvLogs.concat(cliLogs).join('\n');
    check('the publisher key never appears in a log', !logs.includes(KEY));
    check('no auth ticket appears in a log', allTickets.length > 0 && allTickets.every((t) => !logs.includes(t)));
  } catch (e) {
    check('no exception', false, (e && e.stack) || String(e));
  }

  for (const c of clients) { try { c.dispose(); } catch { /* already */ } }
  await server.close();
  await new Promise((r) => mock.srv.close(() => r()));
  try { fs.rmSync(tmp, { recursive: true, force: true }); } catch { /* left behind */ }
  if (failures.length || process.env.SHOP_LOG) {
    console.log('server log:\n  ' + srvLogs.join('\n  '));
    console.log('client log:\n  ' + cliLogs.join('\n  '));
  }
  console.log(passes + ' checks passed, ' + failures.length + ' failed');
  if (failures.length) { console.log('FAILED: ' + failures.join(' | ')); process.exit(1); }
  console.log('NO ERRORS');
  process.exit(0);
})().catch((e) => { console.log('FAIL ' + ((e && e.stack) || e)); try { fs.rmSync(tmp, { recursive: true, force: true }); } catch { /* left behind */ } process.exit(1); });
