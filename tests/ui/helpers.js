// Shared setup for the browser-side tests: two data folders, real Python servers, the real page in jsdom.
const { JSDOM } = require('jsdom');
const { spawn, spawnSync } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

const ROOT = path.resolve(__dirname, '..', '..');
const PYTHON = process.env.PYTHON || [path.join(ROOT, '.venv', 'bin', 'python'), path.join(ROOT, '.venv', 'Scripts', 'python.exe')].find(fs.existsSync) || 'python3';
const tick = (ms = 30) => new Promise(r => setTimeout(r, ms));
let failures = 0;
const ok = (name, cond, extra = '') => { if (!cond) failures++; console.log((cond ? 'PASS  ' : 'FAIL  ') + name + (cond ? '' : '   ' + extra)); };

const servers = [];
async function startServer(label, organized) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), `gl-ui-${label}-`));
  const env = { ...process.env, GAMELIBRARY_DATA_DIR: dir, PYTHONUTF8: '1' };
  const seeded = spawnSync(PYTHON, [path.join(__dirname, 'seed.py'), ...(organized ? ['--organized'] : [])], { env, encoding: 'utf8' });
  if (seeded.status !== 0) throw new Error('seed failed: ' + seeded.stderr);
  const port = 20000 + Math.floor(Math.random() * 30000);
  const child = spawn(PYTHON, ['-m', 'gamelibrary.cli', 'serve', '--no-browser', '--port', String(port)], { env, cwd: ROOT, stdio: 'ignore' });
  servers.push(child);
  const base = `http://127.0.0.1:${port}`;
  for (let i = 0; i < 100; i++) { try { if ((await fetch(base + '/api/games')).ok) return { base, dir }; } catch {} await tick(100); }
  throw new Error('server did not start');
}

async function openPage(base, storage = {}) {
  const calls = [], downloads = [], blobs = [], alerts = [], confirms = [], errors = [];
  let confirmAnswer = true;
  const dom = await JSDOM.fromURL(base + '/', {
    runScripts: 'dangerously', resources: 'usable', pretendToBeVisual: true,
    beforeParse(w) {
      for (const [k, v] of Object.entries(storage)) w.localStorage.setItem(k, v);
      w.fetch = (u, o) => { calls.push([String(u), o && o.body ? JSON.parse(o.body) : null]); return fetch(new URL(u, base), o); };
      w.CSS = { escape: s => s };
      w.HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', ''); };
      w.HTMLDialogElement.prototype.close = function () { if (this.hasAttribute('open')) { this.removeAttribute('open'); this.dispatchEvent(new w.Event('close')); } };
      w.URL.createObjectURL = b => { blobs.push(b); return 'blob:test'; };
      w.URL.revokeObjectURL = () => {};
      w.HTMLAnchorElement.prototype.click = function () { downloads.push(this.download); };
      w.alert = m => alerts.push(m);
      w.confirm = m => { confirms.push(m); return confirmAnswer; };
      w.addEventListener('error', e => errors.push(e.message));
    },
  });
  const w = dom.window, d = w.document;
  for (let i = 0; i < 100 && !d.querySelector('#list li, #list .card'); i++) await tick(50);
  const page = {
    w, d, calls, downloads, blobs, alerts, confirms, errors,
    setConfirm: v => { confirmAnswer = v; },
    $: id => d.getElementById(id),
    titles: () => [...d.querySelectorAll('#list .title')].map(e => e.textContent.trim()).sort(),
    text: blob => new Promise((resolve, reject) => { const r = new w.FileReader(); r.onload = () => resolve(r.result); r.onerror = reject; r.readAsText(blob); }),
    lastExport: async () => JSON.parse(await page.text(blobs.at(-1))),
    check: (name, value, on = true) => { const el = d.querySelector(`input[name="${name}"][value="${value}"]`); el.checked = on; el.dispatchEvent(new w.Event('change', { bubbles: true })); },
    chooseFile: async (text, name = 'export.json') => {
      const input = page.$('importFile');
      Object.defineProperty(input, 'files', { value: [new w.File([text], name, { type: 'application/json' })], configurable: true });
      input.dispatchEvent(new w.Event('change', { bubbles: true }));
      for (let i = 0; i < 40; i++) { await tick(25); if (!page.$('importApply').disabled || !page.$('importError').hidden) break; }
      await tick(50);
    },
    submit: async form => { form.dispatchEvent(new w.Event('submit', { cancelable: true })); await tick(200); },
  };
  return page;
}

const api = async (base, p, body) => (await fetch(base + p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) })).json();
const organization = async base => {
  const groups = await (await fetch(base + '/api/games')).json();
  return Object.fromEntries(groups.filter(g => g.statuses.length || g.tags.length || g.rating || g.note || g.developer_custom || g.release_year_custom || g.playtime_custom || g.started || g.finished || g.custom_cover || g.hidden)
    .map(g => [g.key, { s: g.statuses, t: g.tags, r: g.rating, n: g.note, dc: g.developer_custom && g.developer, y: g.release_year_custom && g.release_year, p: g.playtime_custom && g.playtime_minutes, d: [g.started, g.finished], c: g.custom_cover, h: g.hidden }]));
};


module.exports = { ROOT, PYTHON, tick, ok, failures: () => failures, servers, startServer, openPage, api, organization };
