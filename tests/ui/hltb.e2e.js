// The "tempo para zerar" block in a game's panel, end to end: the real page (jsdom) -> the real server -> a fake
// copy of the HowLongToBeat site. Nothing goes to the real internet.
const http = require('http');
const { tick, ok, failures, servers, startServer, openPage } = require('./helpers');

const H = 3600;
const entry = (id, name, main, plus, full, kind = 'game', year = 2011) => ({ game_id: id, game_name: name, game_alias: '', game_type: kind, comp_main: main, comp_plus: plus, comp_100: full, release_world: year });
const CATALOG = {
  'portal 2': [entry(7231, 'Portal 2', 30900, 49560, 82800), entry(7232, 'Portal 2: Peer Review', 11760, 11940, 12000, 'dlc')],
  hades: [entry(40, 'Hades', 22 * H, 45 * H, 95 * H, 'game', 2020), entry(41, 'Hades', 20 * H, 40 * H, 80 * H, 'game', 2018)],
  'fallout classic': [entry(50, 'Fallout', 12 * H, 0, 0, 'game', 1997)],
  gothic: [entry(60, 'Gothic', 0, 0, 0, 'game', 2001)],
};

function startFake() {
  const seen = [];
  let broken = false;
  const server = http.createServer((req, res) => {
    const path = req.url.split('?')[0];
    seen.push(`${req.method} ${path}`);
    const send = (status, body, type = 'application/json') => { res.writeHead(status, { 'Content-Type': type }); res.end(typeof body === 'string' ? body : JSON.stringify(body)); };
    if (broken && path.endsWith('/init')) return send(500, 'boom', 'text/plain');
    if (req.method === 'GET' && path === '/') return send(200, '<script src="/_next/static/chunks/a.js"></script>', 'text/html');
    if (path === '/_next/static/chunks/a.js') return send(200, 'fetch("/api/search/site",{method:"POST"})', 'application/javascript');
    if (path === '/api/search/site/init') return send(200, { token: 't', hpKey: 'k1', hpVal: 'v1' });
    if (req.method === 'POST' && path === '/api/search/site') {
      let raw = '';
      req.on('data', c => (raw += c));
      req.on('end', () => { const body = JSON.parse(raw); send(200, { data: CATALOG[body.searchTerms.join(' ').toLowerCase()] || [] }); });
      return;
    }
    send(404, 'no', 'text/plain');
  });
  return new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve({ server, seen, url: `http://127.0.0.1:${server.address().port}`, breakIt: () => (broken = true) })));
}

(async () => {
  const fake = await startFake();
  process.env.GAMELIBRARY_HLTB_URL = fake.url; // the Python server started below reads this
  const mac = await startServer('hltb', true);
  try {
    const P = await openPage(mac.base);
    const { d, w } = P;
    const open = async key => { const dlg = d.getElementById('dlg'); if (dlg.open) dlg.close(); d.querySelector(`.card[data-key="${key}"]`).click(); await tick(30); };
    const box = () => d.querySelector('#dlg .hltb');
    const text = () => box().textContent.replace(/\s+/g, ' ').trim();
    // the server spaces its requests 0.3 s apart, so a first lookup takes a couple of seconds: wait until it is over
    const click = async sel => {
      box().querySelector(sel).click();
      await tick(50);
      for (let i = 0; i < 400 && /Buscando/.test(box().textContent); i++) await tick(25);
      await tick(50);
    };
    const games = async () => (await (await fetch(mac.base + '/api/games')).json());
    const saved = async key => (await games()).find(g => g.key === key).hltb;

    // before anything: a button, nothing fetched
    await open('portal2');
    ok('a game with no times shows the search button and nothing else', !!box().querySelector('[data-action="hltb-search"]') && !box().querySelector('.times'));
    ok('opening the page and the panel did not go to the internet', fake.seen.length === 0, fake.seen.join());

    // a clear match is saved by the click alone
    await click('[data-action="hltb-search"]');
    ok('clicking looked the game up', fake.seen.includes('POST /api/search/site'), fake.seen.join());
    ok('a clear match is saved without asking, and shown', text().includes('Portal 2') && text().includes('História 8 h 35 min') && text().includes('+ Extras 13 h 46 min') && text().includes('100% 23 h'), text());
    ok('...with a link to the game on the site', box().querySelector('a').href === 'https://howlongtobeat.com/game/7231' && box().querySelector('a').target === '_blank' && box().querySelector('a').rel.includes('noopener'));
    ok('...and the date of the lookup', /consultado em \d\d\/\d\d\/\d{4}/.test(text()), text());
    ok('it is saved on the server', (await saved('portal2'))?.main === 515);
    ok('there are now buttons to search again and to remove', !!box().querySelector('[data-action="hltb-search"][data-again="1"]') && !!box().querySelector('[data-action="hltb-clear"]'));

    // it stays after reloading
    const again = await openPage(mac.base);
    again.d.querySelector('.card[data-key="portal2"]').click(); await tick(30);
    ok('after reloading the page the times are still there without another lookup', again.d.querySelector('#dlg .hltb').textContent.includes('História 8 h 35 min'));

    // two games with the same name: asks
    await open('hades');
    const before = fake.seen.length;
    await click('[data-action="hltb-search"]');
    const options = [...box().querySelectorAll('.hltb-option')];
    ok('an unclear match lists the options and saves nothing yet', options.length === 2 && (await saved('hades')) === null && text().includes('Qual destes é o jogo?'), text());
    ok('each option shows its year and times', options[0].textContent.includes('(2020)') && options[0].textContent.includes('História 22 h') && options[1].textContent.includes('(2018)'));
    ok('the search box is there, filled with the title', box().querySelector('.hltb-query').value === 'Hades');
    box().querySelectorAll('[data-action="hltb-pick"]')[1].click(); await tick(300);
    ok('picking one saves it and shows it', text().includes('História 20 h') && (await saved('hades'))?.id === 41, text());
    ok('picking did not go to the internet again', fake.seen.length === before + 2, `${fake.seen.length - before} new requests`);

    // nothing found, then another name with the box
    await open('fallout');
    await click('[data-action="hltb-search"]');
    ok('nothing found says so and offers another name', text().includes('Nada encontrado') && !!box().querySelector('.hltb-query'), text());
    const query = box().querySelector('.hltb-query');
    query.value = 'Fallout Classic';
    query.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })); await tick(50);
    for (let i = 0; i < 400 && /Buscando/.test(box().textContent); i++) await tick(25);
    await tick(50);
    ok('typing another name and pressing Enter searches again and lists it', box().querySelectorAll('.hltb-option').length === 1 && text().includes('História 12 h'), text());
    box().querySelector('[data-action="hltb-pick"]').click(); await tick(300);
    ok('a game with only one time reports only that one', box().querySelector('.times').children.length === 1 && text().includes('História 12 h') && !text().includes('Extras'), text());

    // a game nobody timed
    await open('gothic');
    await click('[data-action="hltb-search"]');
    ok('a match with no times says so', text().includes('sem tempos informados') && (await saved('gothic'))?.id === 60, text());

    // search again asks even though it is clear; remove
    await open('portal2');
    await click('[data-again="1"]');
    ok('"Buscar de novo" lists the options instead of replacing silently', box().querySelectorAll('.hltb-option').length === 2, text());
    ok('...and the saved one is untouched until you pick', (await saved('portal2'))?.id === 7231);
    await open('portal2');
    box().querySelector('[data-action="hltb-clear"]').click(); await tick(300);
    ok('Remover takes the times away', !!box().querySelector('[data-action="hltb-search"]') && (await saved('portal2')) === null);

    // when the site is broken
    fake.breakIt();
    await open('hades');
    ok('(the other game still has its times)', text().includes('História 20 h'));
    await open('portal2');
    await click('[data-action="hltb-search"]');
    ok('a failing lookup shows a clear message and keeps the button', text().includes('HowLongToBeat') && box().querySelector('.hltb-msg.error') && !!box().querySelector('[data-action="hltb-search"]'), text());
    ok('...and saved nothing', (await saved('portal2')) === null);
    ok('the buttons work again after a failure', ![...box().querySelectorAll('button')].some(b => b.disabled));

    ok('no script errors', P.errors.length === 0, P.errors.join('; '));
  } finally {
    servers.forEach(s => s.kill());
    fake.server.close();
  }
  console.log(failures() ? `\n${failures()} FAILED` : '\nall passed');
  process.exit(failures() ? 1 : 0);
})().catch(e => { console.error(e); servers.forEach(s => s.kill()); process.exit(1); });
