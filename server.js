'use strict';
// Serves the sheet app and stores each sheet as one JSON file. No dependencies.
const http = require('http'), fs = require('fs'), path = require('path'), net = require('net'), zlib = require('zlib');
const DATA = process.env.DATA_DIR || path.join(__dirname, 'data');
const PORT = +process.env.PORT || 3240, HOST = process.env.HOST || '127.0.0.1';
const PROXY = process.env.TRUSTED_PROXY || '';               // only this address may say who the visitor is
const ORIGIN = process.env.ORIGIN || '';                     // for example https://sheets.example.com
const MAX = 5e6, KEEP_DAYS = 30;
const allowed = new net.BlockList();
for (const n of (process.env.ALLOWED_NETWORKS || '127.0.0.0/8').split(',')) { const [a, b] = n.trim().split('/'); allowed.addSubnet(a, +(b ?? 32), 'ipv4'); }
const dirs = {sheets: path.join(DATA, 'sheets'), history: path.join(DATA, 'history'), deleted: path.join(DATA, 'deleted')};
Object.values(dirs).forEach(d => fs.mkdirSync(d, {recursive: true}));

const FILES = {'/': ['index.html', 'text/html; charset=utf-8'], '/sw.js': ['sw.js', 'text/javascript'], '/manifest.webmanifest': ['manifest.webmanifest', 'application/manifest+json']};
// Rules text for the library, kept compressed in memory.
const LIB = path.join(__dirname, 'public', 'lib'), lib = new Map();
if (fs.existsSync(LIB)) for (const f of fs.readdirSync(LIB)) if (/^[a-z0-9]+\.json$/.test(f)) lib.set('/lib/' + f, zlib.gzipSync(fs.readFileSync(path.join(LIB, f))));
const file = id => path.join(dirs.sheets, id + '.json');
const read = id => { try { return JSON.parse(fs.readFileSync(file(id), 'utf8')); } catch (e) { if (e.code === 'ENOENT') return null; throw e; } };
function write(to, text) {
  const tmp = to + '.tmp', fd = fs.openSync(tmp, 'w');
  try { fs.writeFileSync(fd, text); fs.fsyncSync(fd); } // writeSync alone can stop partway on a full disk
  finally { fs.closeSync(fd); }
  fs.renameSync(tmp, to);
}
// The first change each day keeps a copy of how the sheet was before it.
function keepHistory(id) {
  const dir = path.join(dirs.history, id), to = path.join(dir, new Date().toISOString().slice(0, 10) + '.json');
  if (fs.existsSync(to)) return;
  fs.mkdirSync(dir, {recursive: true}); fs.copyFileSync(file(id), to);
  fs.readdirSync(dir).sort().slice(0, -KEEP_DAYS).forEach(f => fs.unlinkSync(path.join(dir, f)));
}
function send(res, code, body, type = 'application/json') {
  res.writeHead(code, {'Content-Type': type, 'Cache-Control': 'no-cache', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
    'Content-Security-Policy': "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"});
  res.end(type === 'application/json' ? JSON.stringify(body) : body);
}
async function body(req) {
  const parts = []; let size = 0;
  for await (const c of req) { size += c.length; if (size > MAX) throw Object.assign(Error('Too large'), {status: 413}); parts.push(c); }
  try { return JSON.parse(Buffer.concat(parts).toString('utf8')); } catch (e) { throw Object.assign(Error('Not JSON'), {status: 400}); }
}
async function handle(req, res) {
  let ip = (req.socket.remoteAddress || '').replace(/^::ffff:/, '');
  if (PROXY && ip === PROXY) ip = String(req.headers['x-real-ip'] || '');
  if (net.isIP(ip) !== 4 || !allowed.check(ip, 'ipv4')) return send(res, 403, {error: 'Home network only'});
  const url = new URL(req.url, 'http://x').pathname;
  if (FILES[url] && (req.method === 'GET' || req.method === 'HEAD')) return send(res, 200, fs.readFileSync(path.join(__dirname, 'public', FILES[url][0])), FILES[url][1]);
  if (lib.has(url) && req.method === 'GET') {
    const zip = /\bgzip\b/.test(req.headers['accept-encoding'] || ''), data = lib.get(url);
    res.writeHead(200, {'Content-Type': 'application/json', 'Cache-Control': 'max-age=3600', 'Vary': 'Accept-Encoding', 'X-Content-Type-Options': 'nosniff', ...(zip && {'Content-Encoding': 'gzip'})});
    return res.end(zip ? data : zlib.gunzipSync(data));
  }
  if (!url.startsWith('/api/')) return send(res, 404, {error: 'Not found'});
  // Other websites can't send this header, so they can't read or change sheets through a visitor's browser.
  if (req.headers['x-sheets'] !== '1' || (ORIGIN && req.headers.origin && req.headers.origin !== ORIGIN)) return send(res, 403, {error: 'Not allowed'});
  if (url === '/api/sheets' && req.method === 'GET') {
    const out = [];
    for (const f of fs.readdirSync(dirs.sheets)) if (f.endsWith('.json')) {
      try { const d = read(f.slice(0, -5)); if (d) out.push({id: f.slice(0, -5), rev: d.rev}); } catch (e) { console.error('Unreadable sheet', f); out.push({id: f.slice(0, -5), rev: -1}); }
    }
    return send(res, 200, out);
  }
  const m = /^\/api\/sheets\/([a-z0-9]{6,40})$/.exec(url);
  if (!m) return send(res, 404, {error: 'Not found'});
  const id = m[1];
  if (req.method === 'GET') { const d = read(id); return d ? send(res, 200, d) : send(res, 404, {error: 'Not found'}); }
  if (req.method === 'PUT') {
    const b = await body(req);
    if (!b || !Number.isInteger(b.rev) || !b.sheet || typeof b.sheet !== 'object' || !Array.isArray(b.sheet.pages)) return send(res, 400, {error: 'Not a sheet'});
    const now = read(id);
    if ((now ? now.rev : 0) !== b.rev) return send(res, 409, now || {rev: 0});
    if (now) keepHistory(id);
    // Time-based, so a number is never reused after a sheet is deleted and restored.
    const rev = Math.max(Date.now(), b.rev + 1);
    write(file(id), JSON.stringify({rev, save: typeof b.save === 'string' ? b.save.slice(0, 60) : '', sheet: b.sheet}));
    return send(res, 200, {rev});
  }
  if (req.method === 'DELETE') {
    if (read(id)) fs.renameSync(file(id), path.join(dirs.deleted, id + '-' + Date.now() + '.json'));
    return send(res, 200, {});
  }
  send(res, 405, {error: 'Not allowed'});
}
http.createServer((req, res) => handle(req, res).catch(e => {
  if (!e.status) console.error(e);
  if (!res.headersSent) send(res, e.status || 500, {error: e.status ? e.message : 'Server error'});
})).listen(PORT, HOST, () => console.log('Sheets on ' + HOST + ':' + PORT));
process.on('SIGTERM', () => process.exit(0));
