'use strict';
/*
 * Tests for the gems shop server (server/shop.js, docs/SHOP.md section 1).
 * Runs the server in-process against a mock of the Steam Web API (plain HTTP on 127.0.0.1),
 * with a temp data folder, background timers off (one section runs them for real at 100 ms) and a fake clock.
 *
 *   node tests/shop_server.js     -> "NO ERRORS" as the last line when everything passed, exit code 1 otherwise
 */
const http = require('http');
const https = require('https');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync, spawnSync } = require('child_process');
const { createServer, forgetPlayer, rateKeyOf, loadCatalog } = require('../server/shop.js');
// macOS has only 127.0.0.1 on the loopback, so the checks that bind 127.0.0.2-6 are skipped there.
const MULTI_LOOPBACK = process.platform !== 'darwin';
// Windows reports file modes as 0666: the POSIX permission checks only run elsewhere.
const POSIX_MODES = process.platform !== 'win32';

const KEY = 'MOCKKEY' + crypto.randomBytes(12).toString('hex').toUpperCase(); // fake publisher key
const APPID = '480';
const IDENTITY = 'burrowlight-shop';
let T = Date.parse('2026-12-04T10:00:00Z'); // fake clock
const iso = (ms) => new Date(ms).toISOString().replace(/\.\d{3}Z$/, 'Z');

// Fake players. The SteamIDs are below the range Steam uses for real accounts.
const P = {};
[['id', 'IDR', 'ID'], ['gb', 'GBP', 'GB'], ['eu', 'EUR', 'DE'], ['lock', 'USD', 'US', { status: 'Locked' }], ['nfo', '', '', { userinfo: 'fail' }],
  ['ban', 'USD', 'US', { banned: true }], ['un', 'USD', 'US'], ['ref', 'USD', 'US'], ['ref2', 'USD', 'US'], ['ref3', 'USD', 'US'], ['sw', 'USD', 'US'], ['many', 'USD', 'US'],
  ['day', 'USD', 'US'], ['cb', 'USD', 'US'], ['rf', 'USD', 'US'], ['tm', 'USD', 'US'], ['two', 'USD', 'US'],
  ['bd', 'IDR', 'ID'], ['bdp', 'USD', 'US'], ['bdr', 'USD', 'US'], ['bdc', 'USD', 'US'], ['bds', 'USD', 'US'], ['bdw', 'USD', 'US'], ['bdf', 'USD', 'US']]
  .forEach(([name, currency, country, extra], i) => {
    const n = String(i + 1).padStart(2, '0');
    P[name] = Object.assign({ steamid: '765611900000000' + n, ticket: '140000000a0b0c' + n + crypto.randomBytes(8).toString('hex'), currency, country }, extra || {});
  });

/* ----- checks ----- */
let passes = 0, fails = 0;
const failed = [];
function ok(cond, name, info) {
  if (cond) { passes++; return true; }
  fails++;
  failed.push(name);
  let s = '';
  if (info !== undefined) { try { s = ' -> ' + JSON.stringify(info).slice(0, 600); } catch (e) { s = ' -> ' + String(info); } }
  console.log('FAIL: ' + name + s);
  return false;
}

/* ----- mock Steam Web API ----- */
function startMock() {
  const m = {
    sandbox: true, calls: [], violations: [], txns: new Map(), tickets: new Map(), users: new Map(),
    finalize: 'ok', init: 'ok', query: new Map(), report: [], nextTrans: 9000000000000000001n, timers: new Set(),
  };
  const SPEC = {
    AuthenticateUserTicket: ['ISteamUserAuth', 'v1', 'GET'], GetUserInfo: ['micro', 'v2', 'GET'], InitTxn: ['micro', 'v3', 'POST'],
    FinalizeTxn: ['micro', 'v2', 'POST'], QueryTxn: ['micro', 'v3', 'GET'], GetReport: ['micro', 'v5', 'GET'],
  };
  function handle(req, res, body) {
    const u = new URL(req.url, 'http://127.0.0.1');
    const [iface, method, ver] = u.pathname.split('/').filter(Boolean);
    const post = req.method === 'POST';
    const params = Object.fromEntries(post ? new URLSearchParams(body) : u.searchParams);
    const call = { iface, method, ver, http: req.method, ct: String(req.headers['content-type'] || ''), params, search: u.search };
    m.calls.push(call);
    const send = (code, text) => { try { if (!res.destroyed && !res.writableEnded) { res.writeHead(code, { 'content-type': 'application/json' }); res.end(text); } } catch (e) { /* client gone */ } };
    const json = (obj) => send(200, JSON.stringify(obj));
    const okp = (p) => json({ response: { result: 'OK', params: p } });
    const failure = (code, desc) => json({ response: { result: 'Failure', error: { errorcode: code, errordesc: desc } } });
    const spec = SPEC[method];
    if (!spec) { m.violations.push('unknown path ' + u.pathname); return send(404, '{}'); }
    const wantIface = spec[0] === 'micro' ? (m.sandbox ? 'ISteamMicroTxnSandbox' : 'ISteamMicroTxn') : spec[0];
    if (iface !== wantIface || ver !== spec[1] || u.pathname !== '/' + iface + '/' + method + '/' + ver + '/') {
      m.violations.push(method + ' called at ' + u.pathname);
      return send(404, '{}');
    }
    if (req.method !== spec[2]) m.violations.push(method + ' sent as ' + req.method);
    if (post && !/^application\/x-www-form-urlencoded/.test(call.ct)) m.violations.push(method + ' content-type ' + call.ct);
    if (post && u.search) m.violations.push(method + ' has a query string');
    if (params.key !== KEY) { m.violations.push(method + ' without the key'); return send(403, '<html>Forbidden</html>'); }
    if (params.appid !== APPID) m.violations.push(method + ' appid ' + params.appid);

    if (method === 'AuthenticateUserTicket') {
      if (params.identity !== IDENTITY) return json({ response: { error: { errorcode: 3, errordesc: 'Invalid identity' } } });
      const t = m.tickets.get(params.ticket);
      if (!t) return json({ response: { error: { errorcode: 101, errordesc: 'Invalid ticket' } } });
      return json({ response: { params: { result: 'OK', steamid: t.steamid, ownersteamid: t.steamid, vacbanned: false, publisherbanned: !!t.banned } } });
    }
    if (method === 'GetUserInfo') {
      const p = m.users.get(params.steamid);
      if (!p || p.fail) return failure(10, 'User not found');
      return okp({ state: '', country: p.country || 'US', currency: p.currency || 'USD', status: p.status || 'Active' });
    }
    if (method === 'InitTxn') {
      if (m.init === 'fail') return failure(7, 'Insufficient funds');
      if (m.init === 'drop') return req.socket.destroy();
      const oid = params.orderid;
      if (!/^\d{1,20}$/.test(oid || '')) m.violations.push('InitTxn orderid ' + oid);
      if (m.txns.has(oid)) return failure(8, 'Duplicate order');
      const transid = String(m.nextTrans++);
      m.txns.set(oid, { orderid: oid, transid, steamid: params.steamid, status: 'Init', itemid: params['itemid[0]'], amount: params['amount[0]'], currency: params.currency, finalizes: 0, queries: 0 });
      const extra = params.usersession === 'web' ? ',"steamurl":"https://127.0.0.1/checkout/approvetxn/' + transid + '/"' : '';
      // uint64 values as bare JSON numbers, as some Steam replies have them: the server must keep every digit
      return send(200, '{"response":{"result":"OK","params":{"orderid":' + oid + ',"transid":' + transid + extra + '}}}');
    }
    if (method === 'FinalizeTxn') {
      const t = m.txns.get(params.orderid);
      if (t) t.finalizes++;
      const approve = () => { if (t && t.status === 'Approved') { t.status = 'Succeeded'; return true; } return false; };
      switch (m.finalize) {
        case 'ok': return approve() ? okp({ orderid: t.orderid, transid: t.transid }) : failure(100, 'Order not approved');
        case 'fail': return failure(100, 'Internal error');
        case 'drop': approve(); return req.socket.destroy();
        case 'hang': { approve(); const h = setTimeout(() => { m.timers.delete(h); okp({ orderid: t.orderid, transid: t.transid }); }, 2500); m.timers.add(h); return; }
        case 'http500': return send(500, 'oops');
        default: return failure(1, 'bad mode');
      }
    }
    if (method === 'QueryTxn') {
      const t = m.txns.get(params.orderid);
      if (t) t.queries++;
      const ov = m.query.get(params.orderid);
      if (ov === 'fail') return failure(100, 'Internal error');
      if (ov === 'http500') return send(500, 'oops');
      if (ov === 'drop') return req.socket.destroy();
      if (!t) return failure(100, 'Order not found');
      const sid = ov === 'otherplayer' ? '76561190000000099' : t.steamid;
      const item = ov === 'otheritem' ? '3' : t.itemid;
      return send(200, '{"response":{"result":"OK","params":{"orderid":' + t.orderid + ',"transid":' + t.transid + ',"steamid":"' + sid +
        '","status":"' + t.status + '","currency":"' + t.currency + '","time":"2026-12-04T10:00:00Z","country":"US","usstate":"","items":[{"itemid":' +
        item + ',"qty":1,"amount":' + t.amount + ',"vat":0,"itemstatus":"' + t.status + '"}]}}}');
    }
    if (method === 'GetReport') {
      const from = Date.parse(params.time);
      if (isNaN(from) || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(params.time)) m.violations.push('GetReport time ' + params.time);
      if (params.type !== 'GAMESALES' && params.type !== 'CHARGEBACK') m.violations.push('GetReport type ' + params.type);
      // A report line belongs to GAMESALES unless it says otherwise (rtype); rtype 'both' is in both reports.
      const orders = m.report.filter((o) => Date.parse(o.time) >= from && ((o.rtype || 'GAMESALES') === params.type || o.rtype === 'both'))
        .slice(0, Number(params.maxresults) || 1000).map((o) => { const x = Object.assign({}, o); delete x.rtype; return x; });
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

/* ----- client ----- */
let PORT = 0;
function req(method, p, o = {}) {
  return new Promise((resolve, reject) => {
    const h = Object.assign({}, o.headers || {});
    let data = null;
    if (o.body !== undefined) {
      data = typeof o.body === 'string' ? o.body : JSON.stringify(o.body);
      if (!('content-type' in h)) h['content-type'] = 'application/json';
      if (!o.chunked) h['content-length'] = Buffer.byteLength(data);
    }
    if (o.token) h.authorization = 'Bearer ' + o.token;
    const mod = o.tls ? https : http;
    const r = mod.request({ host: o.host || '127.0.0.1', port: o.port || PORT, method, path: p, headers: h, agent: false, localAddress: o.local, ca: o.ca }, (res) => {
      let t = '';
      res.setEncoding('utf8');
      res.on('data', (c) => { t += c; });
      res.on('end', () => { let j = null; try { j = JSON.parse(t); } catch (e) { /* not json */ } resolve({ status: res.statusCode, body: j, text: t }); });
    });
    r.on('error', reject);
    r.setTimeout(15000, () => r.destroy(new Error('client timeout')));
    if (data !== null) r.write(data);
    r.end();
  });
}

async function main() {
  const mock = await startMock();
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'bl-shop-test-'));
  const dataDir = path.join(tmp, 'data');
  const logs = [];
  const tokens = [];
  let failNext = null; // (db draft) -> true makes that db write fail (opts.failWrite)
  const opts = (extra) => Object.assign({
    steamKey: KEY, appid: APPID, sandbox: true, dataDir, steamApi: 'http://127.0.0.1:' + mock.port, identity: IDENTITY,
    now: () => T, timers: false, steamTimeout: 1000, log: (s) => logs.push(String(s)), failWrite: (d) => !!(failNext && failNext(d)),
  }, extra || {});
  let shop = createServer(opts());
  PORT = await shop.listen(0);
  const T0 = T;
  try {
    for (const pl of Object.values(P)) {
      mock.tickets.set(pl.ticket, { steamid: pl.steamid, banned: !!pl.banned });
      mock.users.set(pl.steamid, pl.userinfo === 'fail' ? { fail: true } : { currency: pl.currency, country: pl.country, status: pl.status });
    }
    const sess = async (pl, port) => {
      const r = await req('POST', '/v1/session', { body: { ticket: pl.ticket, lang: 'en' }, port });
      if (r.body && r.body.token) tokens.push(r.body.token);
      return r;
    };
    const tok = async (pl) => {
      const r = await sess(pl);
      if (r.status !== 200) throw new Error('session failed for ' + pl.steamid + ': ' + r.status + ' ' + r.text);
      return r.body.token;
    };
    const buy = (t, pack, web) => req('POST', '/v1/buy', { token: t, body: web === undefined ? { pack } : { pack, web } });
    const confirm = (t, orderid, authorized = true) => req('POST', '/v1/confirm', { token: t, body: { orderid, authorized } });
    const status = (t, orderid) => req('POST', '/v1/status', { token: t, body: { orderid } });
    const unlock = (t, skin) => req('POST', '/v1/unlock', { token: t, body: { skin } });
    const wallet = (t) => req('GET', '/v1/wallet', { token: t });
    const gems = async (t) => { const r = await wallet(t); return r.body && r.body.wallet ? r.body.wallet.gems : NaN; };
    const owned = async (t) => { const r = await wallet(t); return r.body && r.body.wallet ? r.body.wallet.owned.join(',') : '?'; };
    const approve = (oid) => { mock.txns.get(oid).status = 'Approved'; };
    const calls = (method) => mock.calls.filter((c) => c.method === method);
    const lastCall = (method) => calls(method).pop();
    const fin = (oid) => (mock.txns.get(oid) || {}).finalizes;
    const readDb = () => JSON.parse(fs.readFileSync(path.join(dataDir, 'db.json'), 'utf8'));
    const ledger = () => fs.readFileSync(path.join(dataDir, 'ledger.jsonl'), 'utf8').trim().split('\n').filter(Boolean).map((l) => JSON.parse(l));
    const section = (name) => { T += 61e3; console.log('--- ' + name); }; // a new rate-limit window per section
    const paid = async (t, pack) => {
      const b = await buy(t, pack);
      if (b.status !== 200) throw new Error('buy failed: ' + b.text);
      approve(b.body.orderid);
      const c = await confirm(t, b.body.orderid, true);
      if (c.status !== 200) throw new Error('confirm failed: ' + c.text);
      return b.body.orderid;
    };
    const sorted = (o) => JSON.stringify(Object.keys(o).sort().map((k) => [k, o[k]]));

    /* ---------------- session ---------------- */
    section('session');
    let rs = [];
    let r = await sess(P.id);
    ok(r.status === 200, 'session with a valid ticket', r);
    const tId = r.body.token;
    ok(/^[0-9a-f]{64}$/.test(tId), 'token is 32 random bytes as hex');
    ok(r.body.steamid === P.id.steamid, 'steamid comes from the verified ticket', r.body.steamid);
    ok(r.body.currency === 'IDR' && r.body.canBuy === true, 'Indonesian player: currency IDR, canBuy', r.body);
    ok(JSON.stringify(r.body.store.packs) === JSON.stringify([
      { id: 'g500', gems: 500, amount: 4499900, currency: 'IDR' }, { id: 'g1000', gems: 1000, amount: 7999900, currency: 'IDR' }]), 'store in IDR', r.body.store);
    ok(JSON.stringify(r.body.store.skins) === JSON.stringify(['aurora', 'quartz', 'bastion', 'comet', 'circuit', 'aegis'].map((id) => ({ id, gems: 500 })).concat(['starfall', 'phoenix', 'void'].map((id) => ({ id, gems: 400 })))), 'six suits at 500 gems and the three v1.8.2 costumes at 400', r.body.store.skins);
    ok(r.body.wallet && r.body.wallet.gems === 0 && Array.isArray(r.body.wallet.owned) && !r.body.wallet.owned.length && r.body.wallet.ent && r.body.wallet.ent.p && r.body.wallet.ent.s, 'new player has an empty signed wallet', r.body.wallet);
    ok(!JSON.parse(fs.readFileSync(path.join(dataDir, 'db.json'), 'utf8')).players[P.id.steamid], 'signing in leaves no player record (made on the first buy or unlock)');
    let c = lastCall('AuthenticateUserTicket');
    ok(c.http === 'GET' && c.params.ticket === P.id.ticket && c.params.identity === IDENTITY && c.params.appid === APPID && c.params.key === KEY, 'AuthenticateUserTicket: GET with key, appid, ticket, identity', c);
    c = lastCall('GetUserInfo');
    ok(c.http === 'GET' && c.params.steamid === P.id.steamid && c.iface === 'ISteamMicroTxnSandbox', 'GetUserInfo: GET on the sandbox interface', c);
    r = await sess(P.gb);
    ok(r.status === 200 && r.body.currency === 'USD' && r.body.canBuy === true && JSON.stringify(r.body.store.packs.map((p) => [p.amount, p.currency])) === '[[499,"USD"],[899,"USD"]]',
      'currency not in the table (GBP): USD prices', r.body);
    r = await sess(P.eu);
    ok(r.status === 200 && r.body.currency === 'EUR' && JSON.stringify(r.body.store.packs.map((p) => [p.amount, p.currency])) === '[[499,"EUR"],[899,"EUR"]]', 'EUR player: EUR prices', r.body);
    r = await req('POST', '/v1/session', { body: { ticket: 'deadbeef', lang: 'en' } });
    ok(r.status === 401 && r.text === '{"error":"auth"}', 'unknown ticket -> auth', r);
    const nAuth = calls('AuthenticateUserTicket').length;
    for (const [what, body] of [['non-hex ticket', { ticket: 'zz12', lang: 'en' }], ['odd-length ticket', { ticket: 'abc', lang: 'en' }], ['missing ticket', { lang: 'en' }],
      ['numeric ticket', { ticket: 1234, lang: 'en' }], ['too long ticket', { ticket: 'ab'.repeat(2561), lang: 'en' }], ['unknown lang', { ticket: P.id.ticket, lang: 'fr' }],
      ['lang not a string', { ticket: P.id.ticket, lang: 5 }]]) {
      r = await req('POST', '/v1/session', { body });
      ok(r.status === 400 && r.text === '{"error":"badreq"}', 'session ' + what + ' -> badreq', r);
    }
    ok(calls('AuthenticateUserTicket').length === nAuth, 'bad session input never reaches Steam');
    r = await sess(P.ban);
    ok(r.status === 403 && r.body.error === 'auth' && !r.body.token, 'publisherbanned ticket is rejected', r);
    r = await sess(P.lock);
    ok(r.status === 200 && r.body.canBuy === false && r.body.currency === 'USD', 'Locked player: signs in with canBuy false', r.body);
    const tLock = r.body.token;
    r = await sess(P.nfo);
    ok(r.status === 200 && r.body.canBuy === false && r.body.currency === 'USD', 'failing GetUserInfo: canBuy false, USD', r.body);
    r = await req('GET', '/v1/session');
    ok(r.status === 405 && r.body.error === 'badreq', 'GET /v1/session -> badreq', r);
    const two1 = (await sess(P.two)).body.token, two2 = (await sess(P.two)).body.token;
    const w1 = await req('GET', '/v1/wallet', { token: two1 }), w2 = await req('GET', '/v1/wallet', { token: two2 });
    ok(two1 && two2 && two1 !== two2 && w1.status === 401 && w2.status === 200, 'one live session per SteamID: a new sign-in replaces the old token', [w1.status, w2.status]);
    ok(rateKeyOf('203.0.113.7') === '203.0.113.7' && rateKeyOf('2001:db8:0:5::1') === rateKeyOf('2001:0db8:0000:0005:ffff:1:2:3') && rateKeyOf('2001:db8:0:5::1') !== rateKeyOf('2001:db8:0:6::1'),
      'rate limits key IPv4 by address and IPv6 by its /64 prefix', [rateKeyOf('2001:db8:0:5::1'), rateKeyOf('2001:0db8:0000:0005:ffff:1:2:3')]);

    /* ---------------- buy ---------------- */
    section('buy');
    const nInit = calls('InitTxn').length;
    r = await buy(tId, 'g500');
    ok(r.status === 200 && /^\d{1,20}$/.test(r.body.orderid) && !('steamurl' in r.body), 'buy returns a decimal orderid and no steamurl', r);
    const oidA = r.body.orderid;
    ok(BigInt(oidA) > 0n && BigInt(oidA) < 2n ** 63n, 'orderid fits in 63 bits', oidA);
    c = lastCall('InitTxn');
    ok(c.http === 'POST' && /x-www-form-urlencoded/.test(c.ct) && sorted(c.params) === sorted({
      key: KEY, orderid: oidA, steamid: P.id.steamid, appid: APPID, itemcount: '1', language: 'en', currency: 'IDR',
      'itemid[0]': '1', 'qty[0]': '1', 'amount[0]': '4499900', 'description[0]': '500 Gems' }), 'InitTxn: POST form with exactly the contract params (IDR, no web)', c);
    let db = readDb();
    let o = db.orders[oidA];
    ok(o && o.status === 'pending' && o.steamid === P.id.steamid && o.pack === 'g500' && o.amount === 4499900 && o.currency === 'IDR' && o.transid === mock.txns.get(oidA).transid && o.created === T,
      'order saved as pending with Steam transid (bare-number uint64 kept exact)', o);
    const tEu = await tok(P.eu);
    r = await buy(tEu, 'g1000', true);
    const oidEuWeb = r.body && r.body.orderid;
    ok(r.status === 200 && r.body.steamurl === 'https://127.0.0.1/checkout/approvetxn/' + mock.txns.get(oidEuWeb).transid + '/', 'web buy returns steamurl', r);
    c = lastCall('InitTxn');
    ok(c.params.usersession === 'web' && c.params.ipaddress === '127.0.0.1' && c.params['amount[0]'] === '899' && c.params.currency === 'EUR' && c.params['itemid[0]'] === '2' && c.params['description[0]'] === '1000 Gems',
      'InitTxn web: usersession=web, ipaddress, EUR amount', c.params);
    r = await buy(tId, 'g1000', false);
    const oidBig = r.body && r.body.orderid;
    c = lastCall('InitTxn');
    ok(r.status === 200 && !('usersession' in c.params) && !('ipaddress' in c.params) && c.params['amount[0]'] === '7999900' && c.params['itemid[0]'] === '2' && c.params['description[0]'] === '1000 Gems',
      'InitTxn g1000 IDR, web:false sends no usersession/ipaddress', c.params);
    const tGb = await tok(P.gb);
    r = await buy(tGb, 'g500');
    c = lastCall('InitTxn');
    ok(r.status === 200 && c.params.currency === 'USD' && c.params['amount[0]'] === '499', 'GBP player is charged the USD price', c.params);
    const nInit2 = calls('InitTxn').length;
    for (const [what, body, code] of [['unknown pack', { pack: 'g999' }, 'pack'], ['pack not a string', { pack: 5 }, 'badreq'], ['web not a boolean', { pack: 'g500', web: 'yes' }, 'badreq'],
      ['long pack id', { pack: 'x'.repeat(100) }, 'badreq'], ['missing pack', {}, 'badreq'], ['html in pack', { pack: '<b>EVIL</b>' }, 'pack']]) {
      r = await req('POST', '/v1/buy', { token: tId, body });
      ok(r.status === 400 && r.text === JSON.stringify({ error: code }), 'buy ' + what + ' -> ' + code + ' (input never echoed)', r);
    }
    r = await buy(tLock, 'g500');
    ok(r.status === 403 && r.body.error === 'locked', 'Locked player cannot buy', r);
    ok(calls('InitTxn').length === nInit2, 'rejected buys never reach Steam');
    ok(nInit2 - nInit === 4, 'four InitTxn calls so far');
    mock.init = 'fail';
    r = await buy(tId, 'g500');
    const oidInitFail = lastCall('InitTxn').params.orderid;
    ok(r.status === 502 && r.body.error === 'steam' && readDb().orders[oidInitFail].status === 'canceled', 'InitTxn Failure -> steam error, order canceled', r);
    mock.init = 'drop';
    r = await buy(tId, 'g500');
    const oidDrop = lastCall('InitTxn').params.orderid;
    ok(r.status === 502 && r.body.error === 'steam' && readDb().orders[oidDrop].status === 'pending', 'InitTxn lost -> steam error, order stays pending for the sweep', r);
    mock.init = 'ok';
    const ids = Object.keys(readDb().orders);
    ok(new Set(ids).size === ids.length && ids.every((x) => /^[1-9]\d{0,19}$/.test(x)), 'order ids unique decimal strings');
    const tMany = await tok(P.many);
    rs = [];
    for (let i = 0; i < 10; i++) rs.push(await buy(tMany, 'g500'));
    r = await buy(tMany, 'g500');
    ok(rs.every((x) => x.status === 200) && r.status === 429 && r.body.error === 'rate', 'at most 10 open orders per player', [rs.map((x) => x.status), r]);
    r = await confirm(tMany, rs[0].body.orderid, false);
    r = await buy(tMany, 'g500');
    ok(r.status === 200, 'closing an order frees a slot', r);
    const tDay = await tok(P.day);
    const dayOrders = [];
    for (let i = 0; i < 30; i++) {
      if (i === 15) T += 61e3; // stay under the 60 requests a minute per player
      const b = await buy(tDay, 'g500');
      if (b.status === 200) { dayOrders.push(b.body.orderid); await confirm(tDay, b.body.orderid, false); }
    }
    r = await buy(tDay, 'g500');
    ok(dayOrders.length === 30 && r.status === 429 && r.body.error === 'rate', 'at most 30 orders per player in 24 hours, canceled ones included', [dayOrders.length, r]);
    ok(!readDb().players[P.lock.steamid] && !readDb().players[P.nfo.steamid], 'players who only looked at the shop have no record');
    ok(readDb().players[P.day.steamid] && readDb().players[P.day.steamid].gems === 0, 'the first buy makes the player record');

    /* ---------------- confirm ---------------- */
    section('confirm');
    ok(await gems(tId) === 0, 'IDR player starts at 0 gems');
    approve(oidA);
    r = await confirm(tId, oidA, true);
    ok(r.status === 200 && r.body.wallet.gems === 500 && r.body.status === 'done', 'confirm authorized -> FinalizeTxn -> +500 gems', r);
    c = lastCall('FinalizeTxn');
    ok(c.http === 'POST' && /x-www-form-urlencoded/.test(c.ct) && sorted(c.params) === sorted({ key: KEY, orderid: oidA, appid: APPID }), 'FinalizeTxn: POST form with key, orderid, appid', c);
    ok(fin(oidA) === 1 && mock.txns.get(oidA).status === 'Succeeded', 'Steam finalized once');
    db = readDb();
    ok(db.orders[oidA].status === 'done' && db.players[P.id.steamid].gems === 500 && db.orders[oidA].credited, 'status and credit saved together', db.orders[oidA]);
    r = await confirm(tId, oidA, true);
    ok(r.status === 200 && r.body.wallet.gems === 500 && fin(oidA) === 1, 'confirming the same order again: no second credit, no second FinalizeTxn', r);
    r = await confirm(tId, oidA, false);
    ok(r.status === 200 && r.body.wallet.gems === 500 && readDb().orders[oidA].status === 'done', 'a late "declined" does not cancel a paid order', r);
    r = await buy(tId, 'g500');
    const oidB = r.body.orderid;
    approve(oidB);
    rs = await Promise.all(Array.from({ length: 5 }, () => confirm(tId, oidB, true)));
    ok(rs.every((x) => x.status === 200 && x.body.wallet.gems === 1000), '5 concurrent confirms all answer 1000 gems', rs.map((x) => [x.status, x.body]));
    ok(fin(oidB) === 1, '5 concurrent confirms -> FinalizeTxn once', fin(oidB));
    ok(await gems(tId) === 1000, '5 concurrent confirms -> +500 once');
    ok(ledger().filter((l) => l.orderid === oidB && l.kind === 'credit').length === 1, 'one ledger credit line for the order');
    // declined
    r = await buy(tId, 'g500');
    const oidC = r.body.orderid;
    r = await confirm(tId, oidC, false);
    ok(r.status === 200 && r.body.wallet.gems === 1000 && r.body.status === 'canceled' && readDb().orders[oidC].status === 'canceled' && fin(oidC) === 0, 'confirm declined -> canceled, no gems, no FinalizeTxn', r);
    approve(oidC);
    r = await confirm(tId, oidC, true);
    ok(r.status === 200 && r.body.status === 'canceled' && r.body.wallet.gems === 1000 && fin(oidC) === 0 && await gems(tId) === 1000 && readDb().orders[oidC].status === 'canceled',
      'a canceled order cannot be confirmed later (final answer: 200, status canceled, no FinalizeTxn)', r);
    // FinalizeTxn reply lost, Steam did finalize -> QueryTxn Succeeded -> credited
    mock.finalize = 'drop';
    r = await buy(tId, 'g500');
    const oidD = r.body.orderid;
    approve(oidD);
    r = await confirm(tId, oidD, true);
    ok(r.status === 200 && r.body.wallet.gems === 1500 && mock.txns.get(oidD).queries === 1, 'FinalizeTxn connection lost -> QueryTxn Succeeded -> credited', r);
    c = lastCall('QueryTxn');
    ok(c.http === 'GET' && sorted(c.params) === sorted({ key: KEY, appid: APPID, orderid: oidD }), 'QueryTxn: GET with key, appid, orderid', c);
    // FinalizeTxn Failure and the player never paid (Init) -> no gems
    mock.finalize = 'fail';
    r = await buy(tId, 'g500');
    const oidE = r.body.orderid;
    r = await confirm(tId, oidE, true);
    ok(r.status === 502 && r.body.error === 'steam' && await gems(tId) === 1500 && readDb().orders[oidE].status === 'pending', 'FinalizeTxn fails, QueryTxn Init -> not credited, still pending', r);
    // FinalizeTxn Failure and Steam ended the order unpaid (QueryTxn Failed) -> canceled, a final 200 answer the app does not retry
    r = await buy(tId, 'g500');
    const oidE2 = r.body.orderid;
    mock.txns.get(oidE2).status = 'Failed';
    r = await confirm(tId, oidE2, true);
    ok(r.status === 200 && r.body.status === 'canceled' && r.body.wallet.gems === 1500 && readDb().orders[oidE2].status === 'canceled',
      'FinalizeTxn fails, QueryTxn Failed -> canceled (200, status canceled), no gems', r);
    // FinalizeTxn Failure and QueryTxn also fails -> no gems
    r = await buy(tId, 'g500');
    const oidF = r.body.orderid;
    approve(oidF);
    mock.query.set(oidF, 'fail');
    r = await confirm(tId, oidF, true);
    ok(r.status === 502 && await gems(tId) === 1500 && readDb().orders[oidF].status === 'pending', 'FinalizeTxn and QueryTxn fail -> not credited', r);
    mock.query.delete(oidF); // stays Approved: the sweep finalizes it later
    // FinalizeTxn HTTP 500 (Steam still Approved) -> pending; a retried confirm finalizes and credits once
    mock.finalize = 'http500';
    r = await buy(tId, 'g500');
    const oidG = r.body.orderid;
    approve(oidG);
    r = await confirm(tId, oidG, true);
    ok(r.status === 502 && await gems(tId) === 1500 && readDb().orders[oidG].status === 'pending', 'FinalizeTxn HTTP 500, QueryTxn Approved -> pending, not credited', r);
    mock.finalize = 'ok';
    r = await confirm(tId, oidG, true);
    ok(r.status === 200 && r.body.wallet.gems === 2000 && fin(oidG) === 2, 'retried FinalizeTxn -> credited once', r);
    // FinalizeTxn times out (10 s in production, 1 s here) but Steam finalized -> QueryTxn Succeeded -> credited
    mock.finalize = 'hang';
    r = await buy(tId, 'g500');
    const oidH = r.body.orderid;
    approve(oidH);
    const t0 = Date.now();
    r = await confirm(tId, oidH, true);
    ok(r.status === 200 && r.body.wallet.gems === 2500 && Date.now() - t0 >= 900, 'FinalizeTxn timeout -> QueryTxn Succeeded -> credited', [r, Date.now() - t0]);
    mock.finalize = 'ok';

    /* ---------------- status (web flow) ---------------- */
    section('status');
    ok(await gems(tEu) === 0, 'EUR player starts at 0 gems');
    r = await buy(tEu, 'g500', true);
    const oidS1 = r.body.orderid;
    r = await status(tEu, oidS1);
    ok(r.status === 200 && r.body.status === 'pending' && r.body.wallet.gems === 0, 'status: Init -> pending', r);
    approve(oidS1);
    r = await status(tEu, oidS1);
    ok(r.status === 200 && r.body.status === 'done' && r.body.wallet.gems === 500 && fin(oidS1) === 1, 'status: Approved -> FinalizeTxn -> done, +500', r);
    r = await status(tEu, oidS1);
    ok(r.status === 200 && r.body.status === 'done' && r.body.wallet.gems === 500 && fin(oidS1) === 1, 'status again: no second credit', r);
    r = await buy(tEu, 'g1000', true);
    const oidS2 = r.body.orderid;
    mock.txns.get(oidS2).status = 'Succeeded';
    r = await status(tEu, oidS2);
    ok(r.status === 200 && r.body.status === 'done' && r.body.wallet.gems === 1500 && fin(oidS2) === 0, 'status: Succeeded -> credited without FinalizeTxn', r);
    r = await buy(tEu, 'g500', true);
    const oidS3 = r.body.orderid;
    mock.txns.get(oidS3).status = 'Failed';
    r = await status(tEu, oidS3);
    ok(r.status === 200 && r.body.status === 'canceled' && r.body.wallet.gems === 1500 && readDb().orders[oidS3].status === 'canceled', 'status: Failed -> canceled', r);
    mock.txns.get(oidS3).status = 'Succeeded';
    r = await status(tEu, oidS3);
    ok(r.status === 200 && r.body.status === 'canceled' && r.body.wallet.gems === 1500, 'a canceled order stays canceled', r);
    r = await buy(tEu, 'g500', true);
    const oidS4 = r.body.orderid;
    mock.query.set(oidS4, 'http500');
    r = await status(tEu, oidS4);
    ok(r.status === 200 && r.body.status === 'pending' && r.body.wallet.gems === 1500, 'status: Steam unreachable -> pending', r);
    r = await buy(tEu, 'g500', true);
    const oidS7 = r.body.orderid;
    approve(oidS7);
    mock.query.set(oidS7, 'drop');
    r = await status(tEu, oidS7);
    ok(r.status === 200 && r.body.status === 'pending' && r.body.wallet.gems === 1500 && fin(oidS7) === 0, 'status: QueryTxn connection lost -> pending', r);
    mock.query.delete(oidS7);
    r = await status(tEu, oidS7);
    ok(r.status === 200 && r.body.status === 'done' && r.body.wallet.gems === 2000, 'status asked again once Steam answers -> done', r);
    r = await buy(tEu, 'g500', true);
    const oidS5 = r.body.orderid;
    mock.txns.get(oidS5).status = 'Refunded';
    r = await status(tEu, oidS5);
    ok(r.status === 200 && r.body.status === 'canceled' && r.body.wallet.gems === 2000, 'status: Refunded before credit -> canceled', r);
    for (const ov of ['otherplayer', 'otheritem']) {
      r = await buy(tEu, 'g500', true);
      const oidW = r.body.orderid;
      mock.txns.get(oidW).status = 'Succeeded';
      mock.query.set(oidW, ov);
      r = await status(tEu, oidW);
      ok(r.status === 200 && r.body.status === 'pending' && r.body.wallet.gems === 2000, 'QueryTxn reply for another ' + (ov === 'otherplayer' ? 'player' : 'item') + ' is not trusted', r);
      mock.query.delete(oidW);
      mock.txns.get(oidW).status = 'Failed';
      await status(tEu, oidW);
    }
    r = await buy(tEu, 'g500', true);
    const oidS6 = r.body.orderid;
    approve(oidS6);
    rs = await Promise.all([status(tEu, oidS6), confirm(tEu, oidS6, true), status(tEu, oidS6), confirm(tEu, oidS6, true)]);
    ok(rs.every((x) => x.status === 200) && await gems(tEu) === 2500 && fin(oidS6) === 1, 'concurrent status + confirm -> credited once', rs.map((x) => [x.status, x.body]));

    /* ---------------- whose order ---------------- */
    section('ownership');
    r = await confirm(tGb, oidA, true);
    ok(r.status === 404 && r.text === '{"error":"notfound"}', "confirm someone else's order -> notfound", r);
    r = await status(tGb, oidS1);
    ok(r.status === 404 && r.body.error === 'notfound', "status of someone else's order -> notfound", r);
    r = await buy(tId, 'g500');
    const oidX = r.body.orderid;
    approve(oidX);
    r = await confirm(tGb, oidX, true);
    ok(r.status === 404 && fin(oidX) === 0 && await gems(tGb) === 0 && await gems(tId) === 2500, "another player cannot finalize or take an approved order's gems", r);
    r = await confirm(tGb, oidX, false);
    ok(r.status === 404 && readDb().orders[oidX].status === 'pending', "another player cannot cancel an order", r);
    r = await confirm(tId, oidX, true);
    ok(r.status === 200 && r.body.wallet.gems === 3000, 'the owner can', r);
    r = await confirm(tGb, '123456', true);
    ok(r.status === 404 && r.body.error === 'notfound', 'unknown orderid -> notfound', r);
    r = await status(tGb, '99999999999999999999');
    ok(r.status === 404 && r.body.error === 'notfound', 'unknown 20-digit orderid -> notfound', r);
    mock.txns.set('4242424242', { orderid: '4242424242', transid: '1', steamid: P.gb.steamid, status: 'Approved', itemid: '2', amount: '899', currency: 'USD', finalizes: 0, queries: 0 });
    r = await confirm(tGb, '4242424242', true);
    const r2 = await status(tGb, '4242424242');
    ok(r.status === 404 && r2.status === 404 && fin('4242424242') === 0 && await gems(tGb) === 0, 'an order Steam knows but this server never created is never credited', [r, r2]);
    for (const [what, body] of [['numeric orderid', { orderid: 123, authorized: true }], ['orderid with letters', { orderid: '12a', authorized: true }],
      ['21-digit orderid', { orderid: '1'.repeat(21), authorized: true }], ['empty orderid', { orderid: '', authorized: true }],
      ['authorized not boolean', { orderid: oidA, authorized: 'yes' }], ['missing authorized', { orderid: oidA }], ['negative orderid', { orderid: '-5', authorized: true }]]) {
      r = await req('POST', '/v1/confirm', { token: tId, body });
      ok(r.status === 400 && r.text === '{"error":"badreq"}', 'confirm ' + what + ' -> badreq', r);
    }
    r = await req('POST', '/v1/status', { token: tId, body: { orderid: null } });
    ok(r.status === 400 && r.body.error === 'badreq', 'status with null orderid -> badreq', r);

    /* ---------------- unlock ---------------- */
    section('unlock');
    const tUn = await tok(P.un);
    await paid(tUn, 'g500');
    ok(await gems(tUn) === 500, 'player has 500 gems');
    r = await unlock(tUn, 'aurora');
    ok(r.status === 200 && r.body.wallet.gems === 0 && r.body.wallet.owned.join() === 'aurora', 'unlock with enough gems: -500, skin owned', r);
    r = await unlock(tUn, 'aurora');
    ok(r.status === 200 && r.body.wallet.gems === 0 && r.body.wallet.owned.join() === 'aurora', 'unlock an owned skin: no charge, no error', r);
    r = await unlock(tUn, 'quartz');
    ok(r.status === 409 && r.text === '{"error":"gems"}' && await owned(tUn) === 'aurora', 'not enough gems -> gems error', r);
    r = await unlock(tUn, 'zzz');
    ok(r.status === 400 && r.text === '{"error":"skin"}', 'unknown skin -> skin', r);
    r = await unlock(tUn, '<b>EVIL</b>');
    ok(r.status === 400 && r.text === '{"error":"skin"}', 'markup in skin id is not echoed', r);
    r = await unlock(tUn, 7);
    ok(r.status === 400 && r.text === '{"error":"badreq"}', 'skin not a string -> badreq', r);
    r = await unlock(tLock, 'aurora');
    ok(r.status === 409 && r.body.error === 'gems', 'a Locked player may still use gems (no locked error)', r);
    const un = ledger().filter((l) => l.steamid === P.un.steamid && l.kind === 'unlock');
    ok(un.length === 1 && un[0].skin === 'aurora' && un[0].gems === -500 && un[0].balance === 0, 'one ledger line for the unlock', un);

    /* ---------------- signed entitlement ---------------- */
    section('signature');
    r = await wallet(tUn);
    const ent = r.body.wallet.ent;
    ok(crypto.verify(null, Buffer.from(ent.p), shop.publicKeyPem, Buffer.from(ent.s, 'base64')), 'ent signature verifies with the public key');
    const payload = JSON.parse(Buffer.from(ent.p, 'base64').toString('utf8'));
    ok(Object.keys(payload).join() === 'steamid,owned,gems,t' && payload.steamid === P.un.steamid && JSON.stringify(payload.owned) === '["aurora"]' && payload.gems === 0 && payload.t === T,
      'ent payload has steamid, owned, gems, t', payload);
    const forged = Buffer.from(JSON.stringify(Object.assign({}, payload, { owned: ['aurora', 'quartz'] }))).toString('base64');
    ok(!crypto.verify(null, Buffer.from(forged), shop.publicKeyPem, Buffer.from(ent.s, 'base64')), 'an edited entitlement fails verification');
    ok(/^-----BEGIN PUBLIC KEY-----\n[\s\S]+\n-----END PUBLIC KEY-----\n?$/.test(shop.publicKeyPem) && crypto.createPublicKey(shop.publicKeyPem).asymmetricKeyType === 'ed25519', 'publicKeyPem is an Ed25519 SPKI PEM');
    ok(logs.join('\n').includes(shop.publicKeyPem.trim()), 'public key printed on start');

    /* ---------------- refunds (GetReport) ---------------- */
    section('refunds');
    const tRef = await tok(P.ref), tRef2 = await tok(P.ref2), tRef3 = await tok(P.ref3);
    const oRef = await paid(tRef, 'g500');
    await unlock(tRef, 'aurora');
    const o1 = await paid(tRef2, 'g500');
    const o2 = await paid(tRef2, 'g500');
    const o3 = await paid(tRef3, 'g500');
    const o4 = await paid(tRef3, 'g1000');
    for (const s of ['aurora', 'quartz', 'comet']) await unlock(tRef3, s);
    ok(await gems(tRef) === 0 && await owned(tRef) === 'aurora' && await gems(tRef2) === 1000 && await gems(tRef3) === 0 && await owned(tRef3) === 'aurora,quartz,comet', 'refund players set up');
    const rt0 = readDb().reportTime;
    ok(rt0 === iso(T0), 'reportTime starts at the db creation time', rt0);
    const ro = (orderid, steamid, st, time) => ({ orderid, transid: (mock.txns.get(orderid) || {}).transid || '1', steamid, status: st, currency: 'USD', time, timecreated: time, country: 'US', usstate: '', items: [] });
    mock.report = [
      ro(oRef, P.ref.steamid, 'Refunded', iso(T)),
      ro(o1, P.ref2.steamid, 'Chargedback', iso(T)),
      ro(o2, P.ref2.steamid, 'Succeeded', iso(T)),
      ro(o3, P.ref3.steamid, 'PartialRefund', iso(T + 1000)),
      ro(o4, P.ref.steamid, 'Refunded', iso(T)), // steamid does not match the order: ignored
      ro('777777', P.ref.steamid, 'Refunded', iso(T)), // not our order: ignored
      ro(oidA, P.id.steamid, 'Refunded', iso(T0 - 3600e3)), // older than reportTime: not returned by Steam
    ];
    const nRep = calls('GetReport').length;
    let rep = await shop.runReport();
    const repCalls = calls('GetReport').slice(nRep);
    c = repCalls[0];
    ok(c && c.http === 'GET' && sorted(c.params) === sorted({ key: KEY, appid: APPID, type: 'GAMESALES', time: rt0, maxresults: '1000' }), 'GetReport: GET with key, appid, type GAMESALES, time, maxresults 1000', c);
    ok(repCalls.length === 2 && repCalls[1].params.type === 'CHARGEBACK' && repCalls[1].params.time === rt0 && repCalls[1].params.maxresults === '1000', 'GetReport type CHARGEBACK is polled too, with its own cursor', repCalls.map((x) => x.params));
    ok(await gems(tRef) === 0 && await owned(tRef) === '', 'refund with the gems spent: -500, skin removed (+500) -> 0, no skins');
    ok(await gems(tRef2) === 500, 'chargeback: -500 from 1000 -> 500');
    ok(await gems(tRef3) === 0 && await owned(tRef3) === 'aurora,quartz', 'partial refund: the latest skin (comet) is removed', await owned(tRef3));
    db = readDb();
    ok(db.orders[oRef].status === 'refunded' && db.orders[oRef].refund && db.orders[oRef].refund.gems === 500 && db.orders[oRef].refund.skins.join() === 'aurora', 'refund recorded on the order', db.orders[oRef]);
    ok(db.orders[o4].status === 'done' && !db.orders[o4].refund, 'report line with the wrong steamid is ignored', db.orders[o4]);
    ok(db.orders[o2].status === 'done' && !db.orders[o2].refund, 'Succeeded line changes nothing');
    ok(db.reportTime === iso(T + 1000), 'reportTime moves to the newest report line', db.reportTime);
    ok(rep && rep.refunds === 3, 'three refunds applied', rep);
    rep = await shop.runReport();
    ok(calls('GetReport').filter((x) => x.params.type === 'GAMESALES').pop().params.time === iso(T + 1000), 'next report starts at the saved time');
    ok(await gems(tRef) === 0 && await owned(tRef) === '' && await gems(tRef2) === 500 && await gems(tRef3) === 0 && await owned(tRef3) === 'aurora,quartz' && rep.refunds === 0,
      'running the report again does not take gems twice', rep);
    const refundLines = ledger().filter((l) => l.kind === 'refund');
    ok(refundLines.length === 3 && new Set(refundLines.map((l) => l.orderid)).size === 3, 'one ledger refund line per order', refundLines);
    ok(readDb().players[P.id.steamid].gems === 3000, 'orders older than reportTime are not touched');
    ok(readDb().reportTimeCb === rt0, 'an empty CHARGEBACK report leaves its cursor where it was', readDb().reportTimeCb);
    // A chargeback listed only in the CHARGEBACK report, and a refund listed in both: each taken back once.
    const tCb = await tok(P.cb);
    const oCb1 = await paid(tCb, 'g500'), oCb2 = await paid(tCb, 'g1000');
    ok(await gems(tCb) === 1500, 'chargeback player has 1500 gems');
    mock.report.push(Object.assign(ro(oCb1, P.cb.steamid, 'Chargedback', iso(T + 3000)), { rtype: 'CHARGEBACK' }));
    mock.report.push(Object.assign(ro(oCb2, P.cb.steamid, 'Refunded', iso(T + 2000)), { rtype: 'both' }));
    rep = await shop.runReport();
    db = readDb();
    ok(await gems(tCb) === 0 && db.orders[oCb1].status === 'refunded' && db.orders[oCb2].status === 'refunded' && rep.refunds === 2,
      'a chargeback only in the CHARGEBACK report is taken back; a refund in both reports only once', [rep, db.orders[oCb1].status, db.orders[oCb2].status]);
    ok(db.reportTimeCb === iso(T + 3000) && db.reportTime === iso(T + 2000), 'each report moves its own cursor', [db.reportTime, db.reportTimeCb]);
    ok(ledger().filter((l) => l.kind === 'refund' && (l.orderid === oCb1 || l.orderid === oCb2)).length === 2, 'one ledger refund line per charged-back order');
    // A refund that fails to save: the cursor stops at it, and the next run applies it.
    const tRf = await tok(P.rf);
    const oRf = await paid(tRf, 'g500');
    const oRfOk = await paid(tRf, 'g500');
    const cur0 = readDb().reportTime;
    mock.report.push(ro(oRf, P.rf.steamid, 'Refunded', iso(T + 10e3)));
    mock.report.push(ro(oRfOk, P.rf.steamid, 'Succeeded', iso(T + 20e3))); // a later line in the same page
    failNext = (d) => !!(d.orders[oRf] && d.orders[oRf].refund);
    rep = await shop.runReport();
    failNext = null;
    db = readDb();
    ok(db.orders[oRf].status === 'done' && !db.orders[oRf].refund && db.players[P.rf.steamid].gems === 1000 && logs.some((l) => l === 'report error on ' + oRf + ': EIO'), 'a refund whose db write fails changes nothing', [db.orders[oRf], db.players[P.rf.steamid]]);
    ok(db.reportTime === iso(T + 10e3) && Date.parse(db.reportTime) > Date.parse(cur0), 'the report cursor stops at the refund that failed to save (not at the later line)', db.reportTime);
    rep = await shop.runReport();
    db = readDb();
    ok(db.orders[oRf].status === 'refunded' && db.players[P.rf.steamid].gems === 500 && rep.refunds === 1 && db.reportTime === iso(T + 20e3), 'the next report run applies it once and moves on', [rep, db.reportTime, db.players[P.rf.steamid]]);

    /* ---------------- bundles (v1.6.1) ---------------- */
    section('bundles');
    const idErr = (edit) => { const c2 = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'server', 'catalog.json'), 'utf8')); edit(c2); try { loadCatalog(c2); return null; } catch (e) { return e.message; } };
    const SIX = ['aurora', 'quartz', 'bastion', 'comet', 'circuit', 'aegis'];
    r = await sess(P.bd);
    const tBd = r.body.token;
    ok(JSON.stringify(r.body.store.bundles) === JSON.stringify([
      { id: 'starter', gems: 500, skins: [], amount: 2799900, currency: 'IDR', once: true, bought: false },
      { id: 'fighter', gems: 0, skins: ['aurora', 'circuit', 'bastion'], amount: 11299900, currency: 'IDR', once: false, bought: false },
      { id: 'explorer', gems: 0, skins: ['quartz', 'comet', 'aegis'], amount: 11299900, currency: 'IDR', once: false, bought: false },
      { id: 'complete', gems: 0, skins: SIX.concat('prism'), amount: 20699900, currency: 'IDR', once: false, bought: false }]), 'store.bundles in IDR with the approved prices', r.body.store.bundles);
    ok(!r.body.store.skins.some((x) => x.id === 'prism'), 'store.skins lists only skins with a gem price (no prism)', r.body.store.skins);
    r = await sess(P.gb);
    ok(r.body.store.bundles.map((b) => [b.id, b.amount, b.currency].join(':')).join() === 'starter:299:USD,fighter:1249:USD,explorer:1249:USD,complete:2299:USD', 'bundles in USD for a currency not in the table', r.body.store.bundles);
    // the Starter: item 4, once per account
    r = await buy(tBd, 'starter');
    const oSt = r.body && r.body.orderid;
    c = lastCall('InitTxn');
    ok(r.status === 200 && c.params.orderid === oSt && c.params['itemid[0]'] === '4' && c.params['amount[0]'] === '2799900' && c.params.currency === 'IDR' && c.params['qty[0]'] === '1'
      && c.params['description[0]'] === 'Starter Bundle: 500 Gems', 'InitTxn for a bundle: its itemid, amount and description', c && c.params);
    db = readDb();
    ok(db.orders[oSt] && db.orders[oSt].pack === 'starter' && db.orders[oSt].bundle === true && db.orders[oSt].gems === 500 && db.orders[oSt].amount === 2799900, 'bundle order saved as pending', db.orders[oSt]);
    r = await buy(tBd, 'starter');
    ok(r.status === 200, 'a second Starter order while the first is unpaid is allowed (only a done one counts)', r);
    const oSt2 = r.body && r.body.orderid;
    await confirm(tBd, oSt2, false);
    approve(oSt);
    r = await confirm(tBd, oSt, true);
    ok(r.status === 200 && r.body.status === 'done' && r.body.wallet.gems === 500 && !r.body.wallet.owned.length, 'Starter credited: 500 gems', r.body);
    let nI = calls('InitTxn').length;
    r = await buy(tBd, 'starter');
    ok(r.status === 409 && r.text === '{"error":"once"}' && calls('InitTxn').length === nI, 'Starter again -> 409 once, Steam never asked', r);
    r = await sess(P.bd);
    const tBd2 = r.body.token;
    ok(r.body.store.bundles[0].bought === true && r.body.store.bundles.slice(1).every((b) => b.bought === false), 'store: Starter bought:true after it is done', r.body.store.bundles);
    r = await confirm(tBd2, oSt, true);
    ok(r.status === 200 && r.body.wallet.gems === 500, 'confirming the Starter again credits nothing', r.body);
    // Two Starter orders opened before either was paid: only one is ever finalized (charged) and credited.
    const tBs = await tok(P.bds);
    const sA = (await buy(tBs, 'starter')).body.orderid, sB = (await buy(tBs, 'starter')).body.orderid;
    approve(sA); approve(sB);
    rs = await Promise.all([confirm(tBs, sA, true), confirm(tBs, sB, true)]);
    db = readDb();
    ok(rs.every((x) => x.status === 200) && [db.orders[sA].status, db.orders[sB].status].sort().join() === 'canceled,done' && (fin(sA) || 0) + (fin(sB) || 0) === 1
      && db.players[P.bds.steamid].gems === 500, 'two approved Starter orders confirmed at once: one finalized and credited, the other canceled without FinalizeTxn', [rs.map((x) => x.body), db.orders[sA], db.orders[sB]]);
    const sLate = [sA, sB].find((x) => db.orders[x].status === 'canceled');
    ok(db.orders[sLate].why === 'once' && !db.orders[sLate].fin && mock.txns.get(sLate).status === 'Approved', 'the second Starter stays unfinalized at Steam (no money moves)', db.orders[sLate]);
    ok(ledger().filter((l) => (l.orderid === sA || l.orderid === sB) && l.kind === 'credit').length === 1, 'one ledger credit for the two Starter orders');
    // the web flow: a Starter paid on the Steam page after another Starter was done is not finalized either (status and sweep)
    const tBw = await tok(P.bdw);
    const wA = (await buy(tBw, 'starter', true)).body.orderid, wB = (await buy(tBw, 'starter', true)).body.orderid;
    approve(wA);
    r = await status(tBw, wA);
    ok(r.body.status === 'done' && r.body.wallet.gems === 500, 'web Starter: paid and credited through status', r.body);
    approve(wB);
    r = await status(tBw, wB);
    ok(r.body.status === 'canceled' && r.body.wallet.gems === 500 && !fin(wB), 'web Starter paid later: canceled, never finalized, nothing credited', [r.body, fin(wB)]);
    // a Starter whose finalize was already sent (money may have moved) blocks a second one and is still finished and credited
    const tBf = await tok(P.bdf);
    const fA = (await buy(tBf, 'starter')).body.orderid, fB = (await buy(tBf, 'starter')).body.orderid;
    approve(fA); approve(fB);
    mock.finalize = 'drop'; mock.query.set(fA, 'fail');
    r = await confirm(tBf, fA, true);
    mock.finalize = 'ok'; mock.query.delete(fA);
    ok(r.status === 502 && readDb().orders[fA].status === 'pending' && readDb().orders[fA].fin === 1, 'Starter A: finalize sent, reply lost, still pending', [r, readDb().orders[fA]]);
    r = await confirm(tBf, fB, true);
    ok(r.status === 200 && r.body.status === 'canceled' && !fin(fB) && r.body.wallet.gems === 0, 'Starter B while A may be charged: canceled without FinalizeTxn', [r.body, fin(fB)]);
    r = await status(tBf, fA);
    ok(r.body.status === 'done' && r.body.wallet.gems === 500, 'Starter A settled by status: credited once (500 gems)', r.body);
    r = await unlock(tBd2, 'prism');
    ok(r.status === 400 && r.text === '{"error":"skin"}', '/v1/unlock prism -> skin (only in the Complete Bundle)', r);
    ok(await gems(tBd2) === 500 && await owned(tBd2) === '', 'nothing taken for prism');
    r = await buy(tBd2, 'nosuchbundle');
    ok(r.status === 400 && r.body.error === 'pack', 'unknown bundle id -> pack', r);
    // partial ownership: suits already owned are paid back as 500 gems each
    const tBp = await tok(P.bdp);
    await paid(tBp, 'g1000');
    await unlock(tBp, 'aurora'); await unlock(tBp, 'quartz');
    ok(await gems(tBp) === 0 && await owned(tBp) === 'aurora,quartz', 'partial player set up');
    const oFi = await paid(tBp, 'fighter');
    ok(await gems(tBp) === 500 && await owned(tBp) === 'aurora,quartz,circuit,bastion', 'Fighter with Aurora owned: Circuit and Bastion added, Aurora paid back (500 gems)', [await gems(tBp), await owned(tBp)]);
    db = readDb();
    ok(JSON.stringify(db.orders[oFi].grant) === JSON.stringify({ skins: ['circuit', 'bastion'], back: 500 }) && db.orders[oFi].status === 'done', 'the order records what it granted', db.orders[oFi]);
    let ln = ledger().filter((l) => l.kind === 'credit' && l.orderid === oFi);
    ok(ln.length === 1 && ln[0].gems === 500 && ln[0].back === 500 && ln[0].skins.join() === 'circuit,bastion' && ln[0].balance === 500 && ln[0].pack === 'fighter', 'one ledger credit line with the suits and the gems paid back', ln);
    r = await confirm(tBp, oFi, true);
    ok(r.status === 200 && r.body.wallet.gems === 500 && ledger().filter((l) => l.orderid === oFi && l.kind === 'credit').length === 1, 'a bundle is credited once per orderid', r.body);
    const oCo = await paid(tBp, 'complete');
    ok(await gems(tBp) === 2500 && await owned(tBp) === 'aurora,quartz,circuit,bastion,comet,aegis,prism', 'Complete with 4 suits owned: 2 suits + Prism added, 4 x 500 gems paid back', [await gems(tBp), await owned(tBp)]);
    ok(JSON.stringify(readDb().orders[oCo].grant) === JSON.stringify({ skins: ['comet', 'aegis', 'prism'], back: 2000 }), 'Complete grant recorded', readDb().orders[oCo].grant);
    nI = calls('InitTxn').length;
    rs = [await buy(tBp, 'complete'), await buy(tBp, 'fighter'), await buy(tBp, 'explorer')];
    ok(rs.every((x) => x.status === 409 && x.text === '{"error":"owned"}') && calls('InitTxn').length === nI, 'a bundle whose suits are all owned -> 409 owned', rs);
    r = await buy(tBp, 'starter');
    ok(r.status === 200, 'the Starter (no suits) is never refused as owned', r);
    await confirm(tBp, r.body.orderid, false);
    // QueryTxn item checks work for bundle items (status / web flow)
    const tBc = await tok(P.bdc);
    await paid(tBc, 'g500');
    r = await buy(tBc, 'complete', true);
    const oCw = r.body && r.body.orderid;
    ok(r.status === 200 && /^https:/.test(r.body.steamurl) && lastCall('InitTxn').params['itemid[0]'] === '7' && lastCall('InitTxn').params['amount[0]'] === '2299', 'web purchase of the Complete Bundle (item 7, USD 22.99)', r.body);
    approve(oCw);
    mock.query.set(oCw, 'otheritem');
    r = await status(tBc, oCw);
    ok(r.status === 200 && r.body.status === 'pending' && readDb().orders[oCw].status === 'pending', 'QueryTxn naming another item: the bundle order stays pending', r.body);
    mock.query.delete(oCw);
    r = await status(tBc, oCw);
    ok(r.status === 200 && r.body.status === 'done' && r.body.wallet.gems === 500 && r.body.wallet.owned.join() === SIX.concat('prism').join(), 'QueryTxn with the bundle item: finalized and credited (7 suits)', r.body);
    // refunds take back exactly what the order granted
    const tBr = await tok(P.bdr);
    await paid(tBr, 'g500');
    await unlock(tBr, 'aurora');
    const oRf2 = await paid(tBr, 'fighter');
    await unlock(tBr, 'comet');
    ok(await gems(tBr) === 0 && await owned(tBr) === 'aurora,circuit,bastion,comet', 'refund player set up (Aurora owned before the Fighter, Comet unlocked with the paid-back gems)');
    mock.report.push(ro(oRf2, P.bdr.steamid, 'Refunded', iso(T)));
    rep = await shop.runReport();
    db = readDb();
    ok(await gems(tBr) === 0 && await owned(tBr) === 'aurora', 'bundle refund: 500 paid-back gems and Circuit + Bastion taken; below 0 -> Comet removed (+500) -> 0; Aurora (owned before) kept', [await gems(tBr), await owned(tBr)]);
    ok(db.orders[oRf2].status === 'refunded' && db.orders[oRf2].refund.gems === 500 && db.orders[oRf2].refund.granted.join() === 'circuit,bastion' && db.orders[oRf2].refund.skins.join() === 'comet', 'bundle refund recorded on the order', db.orders[oRf2].refund);
    ln = ledger().filter((l) => l.kind === 'refund' && l.orderid === oRf2);
    ok(ln.length === 1 && ln[0].gems === -500 && ln[0].skins.join() === 'circuit,bastion', 'ledger refund line of the bundle', ln);
    mock.report.push(ro(oCw, P.bdc.steamid, 'Chargedback', iso(T + 1)));
    rep = await shop.runReport();
    ok(await gems(tBc) === 500 && await owned(tBc) === '' && readDb().orders[oCw].refund.granted.join() === SIX.concat('prism').join() && readDb().orders[oCw].refund.gems === 0, 'Complete charge-back: every suit it granted is taken, Prism too; the gems from the pack stay', [await owned(tBc), readDb().orders[oCw].refund]);
    const before = JSON.stringify(readDb().players);
    rep = await shop.runReport();
    ok(JSON.stringify(readDb().players) === before && rep.refunds === 0 && ledger().filter((l) => l.kind === 'refund' && l.orderid === oCw).length === 1, 'running the report again changes nothing (bundle refunds are idempotent)', rep);
    // owning the Prism already is paid back as nothing: Fighter, then Complete, then the Fighter is refunded, then Complete again
    const oFc = await paid(tBc, 'fighter');
    await paid(tBc, 'complete');
    ok(await gems(tBc) === 2000, 'Complete after Fighter: 3 x 500 gems paid back', await gems(tBc));
    mock.report.push(ro(oFc, P.bdc.steamid, 'Refunded', iso(T + 2)));
    await shop.runReport();
    ok(await gems(tBc) === 2000 && await owned(tBc) === 'quartz,comet,aegis,prism', 'Fighter refunded after Complete: its 3 suits go, the rest stays', [await gems(tBc), await owned(tBc)]);
    const oCo2 = await paid(tBc, 'complete');
    ok(await gems(tBc) === 3500 && JSON.stringify(readDb().orders[oCo2].grant) === JSON.stringify({ skins: ['aurora', 'bastion', 'circuit'], back: 1500 }), 'Complete again: Prism owned pays back 0, 3 owned suits 1500', readDb().orders[oCo2].grant);
    // catalog checks for bundles
    ok(/bundle id/.test(idErr((c2) => { c2.bundles[0].id = 'g500'; }) || ''), 'catalog check: a bundle id may not repeat a pack id');
    ok(/itemid/.test(idErr((c2) => { c2.bundles[1].itemid = 2; }) || ''), 'catalog check: itemids are unique across packs and bundles');
    ok(/whole rupiah/.test(idErr((c2) => { c2.bundles[2].prices.IDR = 11299950; }) || ''), 'catalog check: bundle IDR must be whole rupiah');
    ok(/not in the catalog skins/.test(idErr((c2) => { c2.bundles[1].skins.push('ghost'); }) || ''), 'catalog check: bundle skins must be catalog skins');
    ok(/bundle id/.test(idErr((c2) => { c2.bundles[3].id = 'Complete'; }) || ''), 'catalog check: bundle ids are a-z and 0-9 only');
    ok(/must be in a bundle/.test(idErr((c2) => { c2.bundles.pop(); }) || ''), 'catalog check: a skin without a gem price must come in a bundle');
    ok(/gems must be/.test(idErr((c2) => { c2.bundles[0].gems = 250; }) || ''), 'catalog check: bundle gems in steps of 500');
    ok(idErr((c2) => { delete c2.bundles; c2.skins = c2.skins.filter((x) => x.id !== 'prism'); }) === null, 'a catalog without bundles still loads');
    ok(/multiple of 100/.test(idErr((c2) => { c2.skins[0].gems = 450; }) || '') && idErr((c2) => { c2.skins[0].gems = 400; }) === null, 'catalog check: skin gem prices in steps of 100 (the v1.8.2 costumes cost 400)');

    /* ---------------- pending sweep ---------------- */
    section('sweep');
    const tSw = await tok(P.sw);
    const idGemsBefore = await gems(tId);
    const sa = (await buy(tSw, 'g500')).body.orderid; approve(sa); // paid, the game never confirms
    const sb = (await buy(tSw, 'g1000')).body.orderid;             // never paid (Init)
    const sc = (await buy(tSw, 'g500')).body.orderid; mock.txns.get(sc).status = 'Failed';
    const sd = (await buy(tSw, 'g500')).body.orderid; mock.query.set(sd, 'http500'); approve(sd); // Steam unreachable
    const se = (await buy(tSw, 'g500')).body.orderid; approve(se);
    const sf = (await buy(tSw, 'g500')).body.orderid; approve(sf);
    const tBdS = await tok(P.bd);
    const sx = (await buy(tBdS, 'explorer')).body.orderid; approve(sx); // a paid bundle, the game never confirms
    mock.finalize = 'drop'; mock.query.set(sf, 'fail');
    r = await confirm(tSw, sf, true);
    mock.finalize = 'ok';
    ok(r.status === 502 && mock.txns.get(sf).status === 'Succeeded' && readDb().orders[sf].status === 'pending' && readDb().orders[sf].fin === 1,
      'Steam finalized but both replies were lost: order pending, finalize attempt recorded', [r, readDb().orders[sf]]);
    let sw = await shop.runSweep();
    db = readDb();
    ok([sa, sb, sc, sd, se].every((x) => db.orders[x].status === 'pending' && !mock.txns.get(x).queries), 'orders younger than 1 minute are left alone', sw);
    ok(db.orders[oidF].status === 'done' && db.players[P.id.steamid].gems === idGemsBefore + 500 && fin(oidF) === 2, 'sweep finalizes an older Approved order (earlier finalize failed)', db.orders[oidF]);
    ok(db.orders[oidE].status === 'pending' && db.orders[oidDrop].status === 'pending' && db.orders[oidS4].status === 'pending' && db.orders[oidBig].status === 'pending', 'unpaid or unknown orders stay pending for now');
    T += 61e3;
    rs = await Promise.all([shop.runSweep(), confirm(tSw, se, true), status(tSw, se), shop.runSweep(), status(tSw, sa)]);
    db = readDb();
    ok(db.orders[sa].status === 'done' && fin(sa) === 1, 'sweep credits an order whose player never called confirm', db.orders[sa]);
    ok(db.orders[se].status === 'done' && fin(se) === 1, 'sweep + confirm + status at once: finalized once', [db.orders[se], fin(se)]);
    ok(db.players[P.sw.steamid].gems === 1000 && await gems(tSw) === 1000, 'sweep player: +500 +500, each once', db.players[P.sw.steamid]);
    ok(db.orders[sb].status === 'pending' && db.orders[sc].status === 'canceled' && db.orders[sd].status === 'pending', 'sweep: Init stays pending, Failed -> canceled, unreachable stays pending',
      [db.orders[sb].status, db.orders[sc].status, db.orders[sd].status]);
    ok(ledger().filter((l) => (l.orderid === sa || l.orderid === se) && l.kind === 'credit').length === 2, 'one ledger credit per swept order');
    ok(db.orders[sx].status === 'done' && JSON.stringify(db.orders[sx].grant) === JSON.stringify({ skins: ['quartz', 'comet', 'aegis'], back: 0 }) && db.players[P.bd.steamid].owned.join() === 'quartz,comet,aegis',
      'the sweep credits a paid bundle order (QueryTxn item 6) with its suits', db.orders[sx]);
    T += 24 * 3600e3 + 1000;
    sw = await shop.runSweep();
    db = readDb();
    ok(db.orders[sb].status === 'expired' && db.orders[oidE].status === 'expired' && db.orders[oidBig].status === 'expired' && db.orders[oidEuWeb].status === 'expired',
      'orders still Init after 24 hours expire', [db.orders[sb].status, db.orders[oidE].status, db.orders[oidBig].status, db.orders[oidEuWeb].status]);
    ok(db.orders[oidDrop].status === 'expired', 'an order Steam never saw expires after 24 hours', db.orders[oidDrop]);
    ok(db.orders[sd].status === 'pending' && db.orders[oidS4].status === 'pending', 'an order Steam cannot be asked about never expires (it may be paid)');
    ok(db.orders[sf].status === 'pending', 'a finalized order is never expired on Steam Failure replies, even after a day', db.orders[sf]);
    ok(db.players[P.sw.steamid].gems === 1000, 'expiring credits nothing');
    mock.query.delete(sd);
    mock.query.delete(sf);
    sw = await shop.runSweep();
    db = readDb();
    ok(db.orders[sd].status === 'done', 'once Steam answers again, the Approved order is finalized and credited', db.orders[sd]);
    ok(db.orders[sf].status === 'done' && fin(sf) === 1 && db.players[P.sw.steamid].gems === 2000, 'the lost finalized order is credited once Steam answers (no second FinalizeTxn)', [db.orders[sf], fin(sf)]);
    ok(sw.purged === 0 && db.orders[oidC] && db.orders[sb], 'ended orders younger than 7 days are kept', sw);
    const tDay2 = await tok(P.day);
    r = await buy(tDay2, 'g500');
    ok(r.status === 200, 'a day later the player may buy again', r);
    await confirm(tDay2, r.body.orderid, false);

    /* ---------------- purge of orders that ended without money ---------------- */
    section('purge');
    T += 7 * 24 * 3600e3 + 3600e3;
    const nOrders = Object.keys(readDb().orders).length;
    sw = await shop.runSweep();
    db = readDb();
    const gone = (x) => !db.orders[x];
    ok(gone(oidC) && gone(oidInitFail) && gone(sb) && gone(sc) && dayOrders.every(gone), 'canceled and expired orders with no finalize attempt and no credit are deleted after 7 days',
      [db.orders[oidC], db.orders[sb], dayOrders.filter((x) => !gone(x)).length]);
    ok(db.orders[oidE2] && db.orders[oidE2].status === 'canceled' && db.orders[oidE2].fin === 1, 'a canceled order with a finalize attempt is kept (money may have moved)', db.orders[oidE2]);
    ok(db.orders[oidA] && db.orders[oidA].status === 'done' && db.orders[oRef].status === 'refunded' && db.orders[oidS4].status === 'pending', 'done, refunded and pending orders are kept');
    ok(sw.purged > 30 && sw.purged === nOrders - Object.keys(db.orders).length, 'the sweep reports how many it deleted', [sw, nOrders]);

    /* ---------------- auth on every endpoint ---------------- */
    section('auth');
    const eps = [['GET', '/v1/wallet'], ['POST', '/v1/buy', { pack: 'g500' }], ['POST', '/v1/confirm', { orderid: oidA, authorized: true }],
      ['POST', '/v1/status', { orderid: oidA }], ['POST', '/v1/unlock', { skin: 'aurora' }]];
    for (const [m, p, body] of eps) {
      r = await req(m, p, { body });
      ok(r.status === 401 && r.text === '{"error":"auth"}', p + ' without a token -> auth', r);
      r = await req(m, p, { body, token: '0'.repeat(64) });
      ok(r.status === 401 && r.body.error === 'auth', p + ' with an unknown token -> auth', r);
      r = await req(m, p, { body, headers: { authorization: 'Basic abc' } });
      ok(r.status === 401 && r.body.error === 'auth', p + ' with a malformed header -> auth', r);
    }
    r = await wallet(tId);
    ok(r.status === 401, 'tokens from before the 24-hour jump have expired', r);
    const tA = await tok(P.gb);
    T += 2 * 3600e3 - 1000;
    r = await wallet(tA);
    ok(r.status === 200, 'token still valid just before 2 hours', r);
    T += 2000;
    r = await wallet(tA);
    ok(r.status === 401 && r.body.error === 'auth', 'expired token (2 hours) -> auth', r);
    r = await req('GET', '/v1/nope');
    ok(r.status === 404 && r.text === '{"error":"notfound"}', 'unknown path -> notfound', r);
    r = await req('POST', '/v1/wallet', { body: {} });
    ok(r.status === 405 && r.body.error === 'badreq', 'wrong method -> badreq', r);

    /* ---------------- body checks ---------------- */
    section('body');
    const tB = await tok(P.gb);
    r = await req('POST', '/v1/unlock', { token: tB, body: JSON.stringify({ skin: 'aurora', pad: 'x'.repeat(9000) }) });
    ok(r.status === 413 && r.text === '{"error":"badreq"}', 'body over 8 KB -> 413 badreq', r);
    r = await req('POST', '/v1/unlock', { token: tB, body: JSON.stringify({ skin: 'aurora', pad: 'x'.repeat(9000) }), chunked: true });
    ok(r.status === 413 && r.body.error === 'badreq', 'chunked body over 8 KB -> 413 badreq', r);
    const exact = JSON.stringify({ skin: 'aurora', pad: '' });
    const body8k = exact.replace('"pad":""', '"pad":"' + 'x'.repeat(8192 - exact.length) + '"');
    r = await req('POST', '/v1/unlock', { token: tB, body: body8k });
    ok(body8k.length === 8192 && r.status === 409 && r.body.error === 'gems', 'an 8192-byte body is accepted', r);
    for (const [what, body, ct, code] of [['bad JSON', '{"skin":', null, 400], ['JSON array', '[1,2]', null, 400], ['JSON null', 'null', null, 400], ['JSON string', '"aurora"', null, 400],
      ['empty body', '', null, 400], ['text/plain', '{"skin":"aurora"}', 'text/plain', 415], ['form body', 'skin=aurora', 'application/x-www-form-urlencoded', 415]]) {
      r = await req('POST', '/v1/unlock', { token: tB, body, headers: ct ? { 'content-type': ct } : {} });
      ok(r.status === code && r.text === '{"error":"badreq"}', what + ' -> badreq', r);
    }
    r = await req('POST', '/v1/session', { body: '{bad json' });
    ok(r.status === 400 && r.body.error === 'badreq', 'session bad JSON -> badreq', r);

    /* ---------------- rate limits ---------------- */
    section('rate');
    let tR = await tok(P.gb);
    T += 61e3;
    const lip = (n) => (MULTI_LOOPBACK ? '127.0.0.' + n : undefined);
    rs = [];
    for (let i = 0; i < 60; i++) rs.push(await req('GET', '/v1/wallet', { token: tR, local: lip(i < 30 ? 2 : 3) }));
    ok(rs.every((x) => x.status === 200), '60 requests a minute with one token are fine', rs.filter((x) => x.status !== 200));
    r = await req('GET', '/v1/wallet', { token: tR, local: lip(4) });
    ok(r.status === 429 && r.text === '{"error":"rate"}', '61st request with the same token (from a fresh IP) -> rate', r);
    tR = await tok(P.gb);
    r = await req('GET', '/v1/wallet', { token: tR, local: lip(4) });
    ok(r.status === 429 && r.body.error === 'rate', 'signing in again does not reset the per-player limit', r);
    if (!MULTI_LOOPBACK) console.log('skipped: per-IP limit checks (they bind 127.0.0.5 and 127.0.0.6, which macOS does not have)');
    else {
      rs = [];
      for (let i = 0; i < 30; i++) rs.push(await req('POST', '/v1/session', { body: { ticket: P.eu.ticket, lang: 'en' }, local: '127.0.0.5' }));
      ok(rs.every((x) => x.status === 200), '30 sign-ins a minute from one IP (players behind one NAT) are fine', rs.filter((x) => x.status !== 200));
      r = await req('POST', '/v1/session', { body: { ticket: P.eu.ticket, lang: 'en' }, local: '127.0.0.5' });
      ok(r.status === 429 && r.body.error === 'rate', '31st sign-in from the same IP -> rate', r);
      rs = [];
      for (let i = 0; i < 569; i++) rs.push(await req('GET', '/v1/wallet', { local: '127.0.0.5' }));
      ok(rs.every((x) => x.status === 401), '600 requests a minute from one IP get through to auth', rs.filter((x) => x.status !== 401).slice(0, 3));
      r = await req('GET', '/v1/wallet', { local: '127.0.0.5' });
      ok(r.status === 429 && r.text === '{"error":"rate"}', '601st request from the same IP -> rate', r);
      r = await req('GET', '/v1/wallet', { local: '127.0.0.6' });
      ok(r.status === 401, 'another IP is not limited', r);
    }
    T += 61e3;
    r = await req('GET', '/v1/wallet', { token: tR, local: lip(5) });
    ok(r.status === 200, 'limits reset after a minute', r);
    T += 3 * 61e3;
    r = await req('GET', '/v1/wallet', { token: tR, local: lip(5) });
    ok(r.status === 200, 'limits still work after minutes without requests (old keys dropped)', r);

    /* ---------------- restart ---------------- */
    section('startup checks');
    const bad = (name, want, setup, extra) => {
      const d = path.join(tmp, 'bad-' + name);
      fs.mkdirSync(d);
      setup(d);
      let err = null;
      try { createServer(opts(Object.assign({ dataDir: d }, extra || {}))); } catch (e) { err = e; }
      ok(err && want.test(String(err.message)) && !String(err.message).includes(KEY), 'refuses to start: ' + name, err && err.message);
      return err;
    };
    const keyTo = (d) => fs.copyFileSync(path.join(dataDir, 'sign_key.pem'), path.join(d, 'sign_key.pem'));
    bad('damaged db.json', /db\.json .* is damaged; restore it from a backup/, (d) => { keyTo(d); fs.writeFileSync(path.join(d, 'db.json'), '{"players":{'); });
    bad('db.json missing but ledger has entries', /db\.json is missing .* ledger\.jsonl has entries/, (d) => { keyTo(d); fs.writeFileSync(path.join(d, 'ledger.jsonl'), '{"kind":"credit"}\n'); });
    bad('sign_key.pem missing but db.json exists', /sign_key\.pem is missing .* restore sign_key\.pem/, (d) => { fs.copyFileSync(path.join(dataDir, 'db.json'), path.join(d, 'db.json')); });
    ok(readDb().sandbox === true, 'db.json records that it belongs to the sandbox shop', readDb().sandbox);
    bad('sandbox data with SHOP_SANDBOX=0', /belongs to the sandbox \(SHOP_SANDBOX=1\) shop.*separate SHOP_DATA folder for live/, (d) => { keyTo(d); fs.copyFileSync(path.join(dataDir, 'db.json'), path.join(d, 'db.json')); }, { sandbox: false });
    bad('live data with SHOP_SANDBOX=1', /belongs to the live \(SHOP_SANDBOX=0\) shop/, (d) => {
      keyTo(d); fs.writeFileSync(path.join(d, 'db.json'), JSON.stringify(Object.assign(readDb(), { sandbox: false })));
    }, { sandbox: true });
    {
      // A db.json from before the field existed is marked with the mode it is started in.
      const d = path.join(tmp, 'old-db');
      fs.mkdirSync(d);
      keyTo(d);
      const old = readDb();
      delete old.sandbox; delete old.reportTimeCb;
      fs.writeFileSync(path.join(d, 'db.json'), JSON.stringify(old));
      let e2 = null;
      try { createServer(opts({ dataDir: d, sandbox: false })); } catch (e) { e2 = e; }
      const nd = JSON.parse(fs.readFileSync(path.join(d, 'db.json'), 'utf8'));
      ok(!e2 && nd.sandbox === false && nd.reportTimeCb === old.reportTime && Object.keys(nd.orders).length === Object.keys(old.orders).length,
        'an older db.json without the mode is marked on start; the CHARGEBACK cursor starts at the GAMESALES one', [e2 && e2.message, nd.sandbox, nd.reportTimeCb]);
    }
    let cerr = null;
    const cat = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'server', 'catalog.json'), 'utf8'));
    cat.packs[0].prices.IDR = 4499950;
    try { createServer(opts({ dataDir: path.join(tmp, 'bad-catalog'), catalog: cat })); } catch (e) { cerr = e; }
    ok(cerr && /whole rupiah/.test(cerr.message) && !fs.existsSync(path.join(tmp, 'bad-catalog')), 'catalog check: IDR must be whole rupiah (checked before anything is written)', cerr && cerr.message);
    // Ids the app can use (shop_client.js and main.js take only a-z and 0-9): anything else stops the server at start.
    const idErr2 = (edit) => { const c = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'server', 'catalog.json'), 'utf8')); edit(c); try { loadCatalog(c); return null; } catch (e) { return e.message; } };
    ok(idErr2(() => {}) === null && /pack id/.test(idErr2((c) => { c.packs[0].id = 'g_500'; }) || '') && /skin id/.test(idErr2((c) => { c.skins[0].id = 'rift_suit'; }) || '')
      && /skin id/.test(idErr2((c) => { c.skins[0].id = 'Aurora'; }) || ''), 'catalog check: pack and skin ids are a-z and 0-9 only (as the app requires)');
    ok(fs.readdirSync(path.join(tmp, 'bad-sign_key.pem missing but db.json exists')).join() === 'db.json', 'no new key is made next to existing data');

    section('restart');
    const pubBefore = shop.publicKeyPem;
    const keyBefore = fs.readFileSync(path.join(dataDir, 'sign_key.pem'), 'utf8');
    const dbBefore = readDb();
    await shop.close();
    shop = createServer(opts());
    PORT = await shop.listen(0);
    ok(shop.publicKeyPem === pubBefore && fs.readFileSync(path.join(dataDir, 'sign_key.pem'), 'utf8') === keyBefore, 'same signing key after a restart');
    r = await wallet(tR);
    ok(r.status === 401, 'tokens live in memory only', r);
    const tId2 = await tok(P.id);
    ok(await gems(tId2) === dbBefore.players[P.id.steamid].gems && dbBefore.players[P.id.steamid].gems === 3500, 'gems survive a restart', dbBefore.players[P.id.steamid]);
    const tRef3b = await tok(P.ref3);
    ok(await owned(tRef3b) === 'aurora,quartz', 'skins survive a restart');
    const nFin = fin(oidA);
    r = await confirm(tId2, oidA, true);
    ok(r.status === 200 && r.body.wallet.gems === 3500 && fin(oidA) === nFin, 'a done order stays done after a restart (no second credit)', r);
    db = readDb();
    ok(Object.keys(db.orders).length === Object.keys(dbBefore.orders).length && db.reportTime === dbBefore.reportTime, 'orders and reportTime survive a restart');
    r = await buy(tId2, 'g500');
    ok(r.status === 200 && !dbBefore.orders[r.body.orderid], 'new orders get new ids after a restart', r);
    const wEnt = (await wallet(tId2)).body.wallet.ent;
    ok(crypto.verify(null, Buffer.from(wEnt.p), pubBefore, Buffer.from(wEnt.s, 'base64')), 'entitlements after a restart verify with the old public key');

    /* ---------------- forget a player (admin, service stopped) ---------------- */
    section('forget');
    await shop.close();
    const ledN = ledger().length;
    const dbF0 = readDb();
    let fr = forgetPlayer({ dataDir, steamid: P.ref2.steamid, now: () => T });
    ok(!fr.ok && /still has 500 gems and 0 skin\(s\).*--force.*Nothing changed/.test(fr.msg) && readDb().players[P.ref2.steamid], 'forget refuses while the player has gems', fr);
    fr = forgetPlayer({ dataDir, steamid: P.ref3.steamid, now: () => T });
    ok(!fr.ok && /0 gems and 2 skin\(s\).*--force/.test(fr.msg), 'forget refuses while the player has skins', fr);
    fr = forgetPlayer({ dataDir, steamid: P.id.steamid, force: true, now: () => T });
    ok(!fr.ok && /1 open order\(s\) that may still be paid/.test(fr.msg) && readDb().players[P.id.steamid], 'forget refuses while the player has an open order, even with --force', fr);
    fr = forgetPlayer({ dataDir, steamid: 'abc' });
    ok(!fr.ok && /^usage: node server\/shop\.js --forget <steamid>/.test(fr.msg), 'forget with a bad steamid prints the usage', fr);
    fr = forgetPlayer({ dataDir, steamid: P.lock.steamid });
    ok(fr.ok && /has no record/.test(fr.msg), 'forget of a player with no record changes nothing', fr);
    ok(ledger().length === ledN && JSON.stringify(readDb()) === JSON.stringify(dbF0), 'refused forgets change neither db.json nor the ledger');
    const cli = spawnSync(process.execPath, [path.join(__dirname, '..', 'server', 'shop.js'), '--forget', P.ref2.steamid], { env: Object.assign({}, process.env, { SHOP_DATA: dataDir }), encoding: 'utf8' });
    ok(cli.status === 1 && /^shop: player \d+ still has 500 gems/.test(cli.stderr), 'node server/shop.js --forget refuses with exit code 1', [cli.status, cli.stderr, cli.stdout]);
    const refOrders = Object.keys(dbF0.orders).filter((k) => dbF0.orders[k].steamid === P.ref.steamid);
    fr = forgetPlayer({ dataDir, steamid: P.ref.steamid, now: () => T });
    db = readDb();
    ok(fr.ok && !db.players[P.ref.steamid] && refOrders.length === 1 && refOrders.every((k) => !db.orders[k]), 'forget deletes a player with nothing left and their finished orders', [fr, refOrders]);
    const cli2 = spawnSync(process.execPath, [path.join(__dirname, '..', 'server', 'shop.js'), '--forget', P.ref2.steamid, '--force'], { env: Object.assign({}, process.env, { SHOP_DATA: dataDir }), encoding: 'utf8' });
    db = readDb();
    const fl = ledger().filter((l) => l.kind === 'forget');
    ok(cli2.status === 0 && /deleted/.test(cli2.stdout) && !db.players[P.ref2.steamid] && !Object.values(db.orders).some((x) => x.steamid === P.ref2.steamid), '--force deletes a player who still has gems', [cli2.status, cli2.stdout, cli2.stderr]);
    ok(fl.length === 2 && fl[0].steamid === P.ref.steamid && fl[0].gems === 0 && fl[1].steamid === P.ref2.steamid && fl[1].gems === -500 && fl[1].force === true && fl[1].orders === 2,
      'each forget writes one {kind:"forget"} ledger line (gems taken to 0)', fl);
    ok(db.reportTime === dbF0.reportTime && Object.keys(db.players).length === Object.keys(dbF0.players).length - 2, 'forget touches nothing else');
    shop = createServer(opts());
    PORT = await shop.listen(0);
    r = await sess(P.ref);
    ok(r.status === 200 && r.body.wallet.gems === 0 && r.body.wallet.owned.length === 0 && !readDb().players[P.ref.steamid], 'a forgotten player who signs in again gets an empty wallet and no record', r.body && r.body.wallet);

    /* ---------------- live interface ---------------- */
    section('live interface');
    mock.sandbox = false;
    const live = createServer(opts({ sandbox: false, dataDir: path.join(tmp, 'data-live') }));
    const livePort = await live.listen(0);
    r = await sess(P.id, livePort);
    c = lastCall('GetUserInfo');
    ok(r.status === 200 && r.body.canBuy === true && c.iface === 'ISteamMicroTxn', 'SHOP_SANDBOX=0 uses ISteamMicroTxn', c);
    await live.close();
    mock.sandbox = true;

    /* ---------------- TLS ---------------- */
    section('tls');
    let haveSsl = true;
    try { execFileSync('openssl', ['version'], { stdio: 'ignore' }); } catch (e) { haveSsl = false; }
    if (!haveSsl) console.log('skipped: TLS checks (openssl is not on PATH, so no test certificate can be made)');
    else {
      const tdir = path.join(tmp, 'tls');
      fs.mkdirSync(tdir);
      execFileSync('openssl', ['req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-days', '3650', '-subj', '/CN=burrowlight-shop',
        '-addext', 'subjectAltName=IP:127.0.0.1', '-keyout', 'key.pem', '-out', 'cert.pem'], { cwd: tdir, stdio: 'ignore' });
      const cert = fs.readFileSync(path.join(tdir, 'cert.pem'), 'utf8');
      const ts = createServer(opts({ dataDir: path.join(tmp, 'data-tls'), tlsCert: path.join(tdir, 'cert.pem'), tlsKey: path.join(tdir, 'key.pem'), host: '127.0.0.1' }));
      const tp = await ts.listen(0);
      r = await req('GET', '/v1/wallet', { port: tp, tls: true, ca: [cert] });
      ok(r.status === 401 && r.body.error === 'auth', 'HTTPS with the self-signed certificate', r);
      r = await req('POST', '/v1/session', { port: tp, tls: true, ca: [cert], body: { ticket: P.eu.ticket, lang: 'es' } });
      ok(r.status === 200 && r.body.currency === 'EUR', 'session over HTTPS', r);
      let plain = null;
      try { plain = await req('GET', '/v1/wallet', { port: tp }); } catch (e) { plain = null; }
      ok(!plain || !(plain.body && plain.body.error), 'plain HTTP on the TLS port gets no API answer', plain);
      await ts.close();
    }

    /* ---------------- plain HTTP stays on 127.0.0.1 ---------------- */
    section('loopback only');
    if (!MULTI_LOOPBACK) console.log('skipped: loopback-only check (it connects to 127.0.0.2, which macOS does not have)');
    else {
      const lo = createServer(opts({ dataDir: path.join(tmp, 'data-lo'), host: '0.0.0.0' }));
      const loPort = await lo.listen(0);
      r = await req('GET', '/v1/wallet', { port: loPort });
      let other = null;
      try { other = await req('GET', '/v1/wallet', { port: loPort, host: '127.0.0.2' }); } catch (e) { other = e.code || 'error'; }
      ok(r.status === 401 && typeof other === 'string', 'without TLS the server listens on 127.0.0.1 only (even if asked for 0.0.0.0)', other);
      await lo.close();
    }

    /* ---------------- without STEAM_KEY / STEAM_APPID ---------------- */
    section('unconfigured');
    const nLogs = logs.length;
    const unc = createServer(opts({ dataDir: path.join(tmp, 'data-unconf'), steamKey: '', appid: '' }));
    const unPort = await unc.listen(0);
    const nCalls = mock.calls.length;
    for (const [m, p, body, token] of [['POST', '/v1/session', { ticket: P.gb.ticket, lang: 'en' }], ['GET', '/v1/session'], ['GET', '/v1/wallet'], ['GET', '/v1/wallet', undefined, '0'.repeat(64)],
      ['POST', '/v1/buy', { pack: 'g500' }], ['POST', '/v1/confirm', { orderid: '1', authorized: true }], ['POST', '/v1/status', { orderid: '1' }], ['POST', '/v1/unlock', { skin: 'aurora' }]]) {
      r = await req(m, p, { port: unPort, body, token });
      ok(r.status === 503 && r.text === '{"error":"steam"}', 'unconfigured: ' + m + ' ' + p + (token ? ' (with a token)' : '') + ' -> 503 steam', r);
    }
    r = await req('GET', '/v1/nope', { port: unPort });
    ok(r.status === 404 && r.body.error === 'notfound', 'unconfigured: unknown path is still notfound', r);
    ok(mock.calls.length === nCalls, 'unconfigured: nothing reaches Steam');
    ok(logs.slice(nLogs).some((l) => /^WARNING: STEAM_KEY or STEAM_APPID is not set/.test(l)), 'unconfigured: a warning is logged at start');
    const us = await unc.runSweep(), ur = await unc.runReport();
    ok(us.checked === 0 && ur.orders === 0 && mock.calls.length === nCalls, 'unconfigured: the sweep and the report do nothing', [us, ur]);
    await unc.close();

    /* ---------------- background timers (real, 100 ms) ---------------- */
    section('timers');
    const tdir = path.join(tmp, 'data-timers');
    const tsrv = createServer(opts({ dataDir: tdir, timers: true, sweepMs: 100, reportMs: 100 }));
    const tport = await tsrv.listen(0);
    const ts1 = await req('POST', '/v1/session', { port: tport, body: { ticket: P.tm.ticket, lang: 'en' } });
    const tb = await req('POST', '/v1/buy', { port: tport, token: ts1.body && ts1.body.token, body: { pack: 'g500' } });
    const toid = tb.body && tb.body.orderid;
    if (toid) approve(toid); // paid; the game never confirms
    T += 61e3;               // older than the sweep's 1 minute
    const nGr = calls('GetReport').length;
    const tStart = Date.now();
    let swept = false, reported = false;
    while (Date.now() - tStart < 3000 && !(swept && reported)) {
      await new Promise((res) => setTimeout(res, 50));
      swept = !!(toid && JSON.parse(fs.readFileSync(path.join(tdir, 'db.json'), 'utf8')).orders[toid].status === 'done');
      reported = calls('GetReport').length - nGr >= 4; // GAMESALES + CHARGEBACK, at least twice
    }
    ok(ts1.status === 200 && tb.status === 200 && swept && fin(toid) === 1 && mock.txns.get(toid).queries >= 1, 'the sweep timer finds and credits a paid order by itself', [ts1.status, tb.status, toid && mock.txns.get(toid)]);
    ok(reported, 'the report timer polls GetReport by itself (every 100 ms here)', calls('GetReport').length - nGr);
    await tsrv.close();
    const afterClose = calls('GetReport').length;
    await new Promise((res) => setTimeout(res, 300));
    ok(calls('GetReport').length === afterClose, 'close() stops the timers');

    /* ---------------- secrets and files ---------------- */
    section('secrets');
    const all = logs.join('\n');
    const dbText = fs.readFileSync(path.join(dataDir, 'db.json'), 'utf8');
    const ledText = fs.readFileSync(path.join(dataDir, 'ledger.jsonl'), 'utf8');
    ok(!all.includes(KEY) && !dbText.includes(KEY) && !ledText.includes(KEY), 'the Steam key is never in the log, db.json or ledger.jsonl');
    ok(Object.values(P).every((pl) => !all.includes(pl.ticket) && !dbText.includes(pl.ticket)), 'tickets are never logged or stored');
    ok(tokens.length > 10 && tokens.every((t) => !all.includes(t) && !dbText.includes(t)), 'tokens are never logged or stored');
    ok(logs.some((l) => new RegExp('^\\d{4}-\\d\\d-\\d\\dT\\d\\d:\\d\\d:\\d\\dZ POST /v1/buy 200 \\d+ms ' + P.id.steamid + '$').test(l)), 'one log line per request: time method path status ms steamid');
    ok(logs.some((l) => / GET \/v1\/wallet 401 \d+ms -$/.test(l)), 'log line without a known steamid');
    if (!POSIX_MODES) console.log('skipped: file mode checks (Windows has no POSIX file modes)');
    else {
      ok((fs.statSync(path.join(dataDir, 'sign_key.pem')).mode & 0o777) === 0o600, 'sign_key.pem is mode 0600');
      ok((fs.statSync(path.join(tmp, 'data-live')).mode & 0o777) === 0o700, 'a new data folder is mode 0700');
      ok((fs.statSync(path.join(dataDir, 'db.json')).mode & 0o077) === 0, 'db.json is private to the service user');
    }
    ok(!fs.existsSync(path.join(dataDir, 'db.json.tmp')), 'no temp file left after atomic writes');
    db = readDb();
    const sums = {};
    for (const l of ledger()) sums[l.steamid] = (sums[l.steamid] || 0) + l.gems;
    ok(Object.keys(db.players).every((id) => (sums[id] || 0) === db.players[id].gems), 'ledger adds up to every balance', { sums, players: db.players });
    ok(Object.values(db.orders).every((x) => (x.status === 'done' || x.status === 'refunded') === !!x.credited), 'only done (or later refunded) orders are credited');
    ok(mock.violations.length === 0, 'every Steam call used the right path, method, encoding and key', mock.violations);
  } finally {
    await shop.close().catch(() => {});
    for (const h of mock.timers) clearTimeout(h);
    await new Promise((resolve) => { mock.srv.close(() => resolve()); mock.srv.closeAllConnections(); });
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

const guard = setTimeout(() => { console.log('FAIL: test run timed out'); process.exit(1); }, 120e3);
guard.unref();
main().then(() => {
  // The names of failed checks go on the last lines, where tests/run_all.py shows them.
  if (failed.length) console.log('FAILED: ' + failed.join(' | '));
  console.log(passes + ' checks passed, ' + fails + ' failed');
  if (fails) process.exit(1);
  console.log('NO ERRORS');
}, (e) => {
  console.log('FAIL: ' + (e && e.stack || e));
  if (failed.length) console.log('FAILED: ' + failed.join(' | '));
  process.exit(1);
});
