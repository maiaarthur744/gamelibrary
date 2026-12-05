// Where things sit now that the menu can live on the left, and that the switch works and is remembered.
// (jsdom does not lay anything out, so what the page LOOKS like is checked by eye: this checks the structure.)
const { tick, ok, failures, servers, startServer, openPage } = require('./helpers');

(async () => {
  const mac = await startServer('layout', true);
  try {
    const P = await openPage(mac.base);
    const { d, w } = P;
    const inside = (parent, sel) => !!d.querySelector(`${parent} ${sel}`);
    const body = () => d.body.classList;

    ok('the search box is in its own bar, outside the menu', inside('.searchbar', '#search') && !inside('#menu', '#search'));
    ok('the menu holds sorting, "só repetidos", hidden, list/grid and the layout switch', ['#sort', '#dupOnly', '#showHidden', '#viewList', '#viewGrid', '#layoutBtn'].every(s => inside('#menu', s)));
    ok('...and the three filter sections', ['platforms', 'statuses', 'tags'].every(s => inside('#menu', `[data-section="${s}"]`)) && ['#platformChips', '#statusChips', '#tagChips'].every(s => inside('#menu', s)));
    ok('the games and their count are not in the menu', !inside('#menu', '#list') && !inside('#menu', '#count'));
    const layout = d.querySelector('.layout');
    ok('search bar, menu, count and list share one layout', layout.contains(d.querySelector('.toolbar')) && layout.contains(d.getElementById('count')) && layout.contains(d.getElementById('list')) && d.querySelector('.toolbar').contains(d.querySelector('#menu')));
    ok('the header with Exportar / Importar / Adicionar stays above everything', !layout.contains(d.querySelector('header')));

    ok('the side menu is on by default (it is the experiment)', body().contains('side-menu') && d.getElementById('layoutBtn').getAttribute('aria-pressed') === 'true');
    d.getElementById('layoutBtn').click(); await tick(50);
    ok('the switch turns it off, back to the menu on top', !body().contains('side-menu') && d.getElementById('layoutBtn').getAttribute('aria-pressed') === 'false');
    ok('...and the choice is remembered', w.localStorage.getItem('sideMenu') === '0');
    const topVisit = await openPage(mac.base, { sideMenu: '0' });
    ok('a new visit keeps the menu on top', !topVisit.d.body.classList.contains('side-menu'));
    const freshVisit = await openPage(mac.base);
    ok('a visit with nothing remembered shows the side menu', freshVisit.d.body.classList.contains('side-menu'));
    d.getElementById('layoutBtn').click(); await tick(50);
    ok('turning it on again works and is remembered', body().contains('side-menu') && w.localStorage.getItem('sideMenu') === '1');

    // nothing stopped working because it moved
    const total = P.titles().length;
    const search = P.$('search'); search.value = 'hades'; search.dispatchEvent(new w.Event('input'));
    ok('searching still filters', P.titles().join() === 'Hades', P.titles().join());
    search.value = ''; search.dispatchEvent(new w.Event('input'));
    d.querySelector('#statusChips [data-s="backlog"]').click(); await tick(50);
    ok('the filters in the menu still filter', P.titles().length > 0 && P.titles().length < total, `${P.titles().length} of ${total}`);
    d.querySelector('#statusChips [data-s="backlog"]').click(); await tick(50);
    d.getElementById('viewList').click(); await tick(100);
    ok('Lista / Grade still switch the view', !!d.querySelector('#list details') && !d.querySelector('#list .card'));
    ok('the Editar buttons have readable names', [...d.querySelectorAll('[data-edit]')].map(b => b.getAttribute('aria-label')).join() === 'Editar plataformas,Editar status,Editar tags');
    ok('no script errors', P.errors.length === 0, P.errors.join('; '));
  } finally {
    servers.forEach(s => s.kill());
  }
  console.log(failures() ? `\n${failures()} FAILED` : '\nall passed');
  process.exit(failures() ? 1 : 0);
})().catch(e => { console.error(e); servers.forEach(s => s.kill()); process.exit(1); });
