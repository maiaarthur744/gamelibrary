// Folding the filter sections, adding and editing statuses and platforms, and renaming tags:
// the real page (jsdom) talking to the real Python server.
//
//   cd tests/ui && npm install && npm test
const { tick, ok, failures, servers, startServer, openPage, api } = require('./helpers');

(async () => {
  const mac = await startServer('defs', true);
  try {
    const P = await openPage(mac.base);
    const { d, w } = P;
    const $ = id => P.$(id);
    const chips = id => [...d.querySelectorAll(`#${id} .chip`)].map(c => c.textContent.replace(/\s+/g, ' ').trim());
    const config = async () => (await fetch(mac.base + '/api/config')).json();
    const games = async () => (await fetch(mac.base + '/api/games')).json();
    const post = (u) => P.calls.filter(c => c[0] === u).length;
    const chip = (id, attr, value) => d.querySelector(`#${id} [${attr}="${value}"]`);
    const click = async el => { el.click(); await tick(120); };
    const swatch = color => d.querySelector(`#defSwatches [data-color="${color}"]`);
    const save = async () => { await P.submit($('defForm')); };
    const root = w.document.documentElement.style;

    // ============================================================ folding
    const sections = ['platforms', 'statuses', 'tags'];
    ok('every section starts open', sections.every(s => d.querySelector(`[data-fold="${s}"]`).getAttribute('aria-expanded') === 'true' && !d.querySelector(`[data-body="${s}"]`).hidden));
    await click(chip('statusChips', 'data-s', 'backlog'));
    await click(d.querySelector('[data-fold="statuses"]'));
    ok('folding hides the chips and says so on the button', d.querySelector('[data-body="statuses"]').hidden && d.querySelector('[data-fold="statuses"]').getAttribute('aria-expanded') === 'false');
    ok('a folded section with a filter on tells you ("1 filtro ativo")', !d.querySelector('[data-summary="statuses"]').hidden && d.querySelector('[data-summary="statuses"]').textContent === '1 filtro ativo');
    ok('...and the filter keeps working while folded', P.titles().every(t => ['Fallout', 'Alan Wake'].includes(t)) && P.titles().length === 2, P.titles().join());
    ok('the other sections are untouched', !d.querySelector('[data-body="platforms"]').hidden && !d.querySelector('[data-body="tags"]').hidden);
    ok('the choice is remembered in the browser', (() => { try { return JSON.parse(w.localStorage.getItem('foldedSections')).join() === 'statuses'; } catch { return false; } })());
    await click(d.querySelector('[data-fold="statuses"]'));
    ok('opening it again shows the chips and drops the note', !d.querySelector('[data-body="statuses"]').hidden && d.querySelector('[data-summary="statuses"]').hidden);
    await click(chip('statusChips', 'data-s', 'backlog'));
    await click(d.querySelector('[data-fold="platforms"]')); await click(d.querySelector('[data-fold="tags"]'));
    const again = await openPage(mac.base, { foldedSections: w.localStorage.getItem('foldedSections') });
    ok('a new visit starts with the same sections folded', again.d.querySelector('[data-body="platforms"]').hidden && again.d.querySelector('[data-body="tags"]').hidden && !again.d.querySelector('[data-body="statuses"]').hidden);
    await click(d.querySelector('[data-fold="platforms"]')); await click(d.querySelector('[data-fold="tags"]'));

    // ============================================================ a new status
    await click(d.querySelector('[data-add="statuses"]'));
    ok('"+" opens the dialog for a new status, with colors to pick', $('defDlg').open && $('defTitle').textContent === 'Novo status' && d.querySelectorAll('#defSwatches .swatch').length === 10 && !$('defColorWrap').hidden);
    ok('...and nothing to delete or reset yet', $('defDelete').hidden && !d.querySelector('#defSwatches .default'));
    $('defName').value = '   '; await save();
    ok('an empty name is refused with the server message, and the dialog stays open', $('defError').textContent === 'Digite um nome.' && $('defDlg').open, $('defError').textContent);
    $('defName').value = 'Platinado'; await click(swatch('#10b981')); await save();
    ok('saving closes the dialog and the new status shows among the filters', !$('defDlg').open && chips('statusChips').includes('Platinado 0'), chips('statusChips').join('|'));
    ok('it comes after the built-in statuses', chips('statusChips').slice(-2)[0].startsWith('Platinado') && chips('statusChips').at(-1).startsWith('Sem status') && chips('statusChips').indexOf('Platinado 0') === 8);
    ok('its color is applied to the page', root.getPropertyValue('--st-platinado') === '#10b981');
    ok('the server has it', (await config()).statuses.some(s => s.key === 'platinado' && s.color === '#10b981' && !s.builtin));

    await click(d.querySelector('.card[data-key="hades"]'));
    const pick = () => d.querySelector('#dlg [data-action="status"][data-status="platinado"]');
    ok('it is in the status buttons of every game panel', !!pick() && pick().textContent.trim() === 'Platinado');
    await click(pick());
    ok('and can be put on a game', (await games()).find(g => g.key === 'hades').statuses.join() === 'platinado');
    d.getElementById('dlg').close(); await tick(100);
    ok('the game shows it, and the filter chip counts it', /Platinado/.test(d.querySelector('.card[data-key="hades"]').textContent) && chips('statusChips').includes('Platinado 1'));
    await click(chip('statusChips', 'data-s', 'platinado'));
    ok('filtering by it lists only that game', P.titles().join() === 'Hades', P.titles().join());
    await click(chip('statusChips', 'data-s', 'platinado'));

    await click(d.querySelector('[data-add="statuses"]'));
    $('defName').value = 'platinado'; await save();
    ok('a repeated name is refused', $('defError').textContent === 'Já existe um status chamado “platinado”.' && $('defDlg').open, $('defError').textContent);
    $('defName').value = 'JOGADO'; await save();
    ok('a built-in name counts as taken too', /Já existe um status/.test($('defError').textContent));
    await click($('defCancel'));

    // ============================================================ editing statuses
    await click(d.querySelector('[data-edit="statuses"]'));
    ok('edit mode: button pressed, hint shown, chips outlined', d.querySelector('[data-edit="statuses"]').getAttribute('aria-pressed') === 'true' && !d.querySelector('[data-hint="statuses"]').hidden && d.querySelector('[data-section="statuses"]').classList.contains('is-editing'));
    const posts0 = P.calls.length;
    await click(chip('statusChips', 'data-s', 'none'));
    ok('"Sem status" cannot be edited', !$('defDlg').open);
    await click(chip('statusChips', 'data-s', 'played'));
    ok('in edit mode a click opens the editor instead of filtering', $('defDlg').open && $('defTitle').textContent === 'Editar status' && $('defName').value === 'Jogado' && chip('statusChips', 'data-s', 'played').getAttribute('aria-pressed') === 'false');
    ok('a built-in one offers the default color and has nothing to restore yet', !!d.querySelector('#defSwatches .default') && d.querySelector('#defSwatches .default').getAttribute('aria-pressed') === 'true' && $('defDelete').hidden);
    $('defName').value = 'Zerado'; await click(swatch('#ef4444')); await save();
    ok('renamed and recolored: the chip, the page color and the server agree', chips('statusChips').some(c => c.startsWith('Zerado')) && !chips('statusChips').some(c => c.startsWith('Jogado')) && root.getPropertyValue('--st-played') === '#ef4444' && (await config()).statuses.find(s => s.key === 'played').label === 'Zerado');
    ok('games that had it now show the new name', /Zerado/.test(d.querySelector('.card[data-key="portal2"]').textContent));
    await click(chip('statusChips', 'data-s', 'played'));
    ok('it now offers to restore the default', $('defDelete').textContent === 'Restaurar padrão' && !$('defDelete').hidden && $('defName').value === 'Zerado');
    await click($('defDelete'));
    ok('restored: the original name and color are back', chips('statusChips').some(c => c.startsWith('Jogado')) && root.getPropertyValue('--st-played') === '' && (await config()).statuses.find(s => s.key === 'played').label === 'Jogado');
    ok('the games kept the status the whole time', (await games()).find(g => g.key === 'portal2').statuses.includes('played'));

    await click(chip('statusChips', 'data-s', 'platinado'));
    ok('one of your own: offers to delete it', $('defDelete').textContent === 'Excluir');
    P.setConfirm(true);
    await click($('defDelete'));
    ok('it is in use, so the server refuses and the dialog explains', $('defDlg').open && $('defError').textContent === 'Este status está em 1 jogo(s). Tire-o desses jogos antes de excluir.', $('defError').textContent);
    ok('...and nothing was deleted', (await config()).statuses.some(s => s.key === 'platinado'));
    await click($('defCancel'));
    await click(d.querySelector('[data-edit="statuses"]'));
    await click(d.querySelector('.card[data-key="hades"]'));
    await click(pick());
    d.getElementById('dlg').close(); await tick(100);
    await click(d.querySelector('[data-edit="statuses"]'));
    await click(chip('statusChips', 'data-s', 'platinado'));
    P.confirms.length = 0;
    await click($('defDelete'));
    ok('once no game uses it, it can be deleted (after a confirmation)', P.confirms.length === 1 && /Excluir o status “Platinado”\?/.test(P.confirms[0]) && !chips('statusChips').some(c => c.startsWith('Platinado')) && !(await config()).statuses.some(s => s.key === 'platinado'));
    await click(d.querySelector('[data-edit="statuses"]'));
    ok('edit mode off: chips filter again', d.querySelector('[data-edit="statuses"]').getAttribute('aria-pressed') === 'false' && (await click(chip('statusChips', 'data-s', 'backlog')), chip('statusChips', 'data-s', 'backlog').getAttribute('aria-pressed') === 'true'));
    await click(chip('statusChips', 'data-s', 'backlog'));

    // ============================================================ platforms
    ok('built-in platforms with no games stay out of the way', !chips('platformChips').some(c => /^Amazon/.test(c)), chips('platformChips').join('|'));
    await click(d.querySelector('[data-add="platforms"]'));
    ok('"+" opens the dialog for a new platform', $('defTitle').textContent === 'Nova plataforma');
    $('defName').value = 'Xbox'; await click(swatch('#8b5cf6')); await save();
    ok('a new platform is listed even with no games yet', chips('platformChips').includes('Xbox 0'), chips('platformChips').join('|'));
    const order = [...d.querySelectorAll('#platformChips [data-p]')].map(c => c.dataset.p);
    ok('...in alphabetical place, like the others', order.join() === [...order].sort().join() && order.includes('xbox'), order.join());
    await click(d.querySelector('[data-add="platforms"]'));
    $('defName').value = 'xbox'; await save();
    ok('a repeated platform name is refused', $('defError').textContent === 'Já existe uma plataforma chamada “xbox”.', $('defError').textContent);
    $('defName').value = 'Battle Net'; await save();
    ok('so is another way of writing a known one', /Já existe uma plataforma/.test($('defError').textContent));
    await click($('defCancel'));

    await click($('addBtn'));
    const options = [...d.querySelectorAll('#addPlatform option')].map(o => o.textContent);
    ok('it is offered when adding a game by hand, by its name', options.includes('Xbox') && options.includes('Steam'), options.join('|'));
    d.getElementById('addPlatform').value = 'xbox';
    d.getElementById('addTitle').value = 'Halo Infinite';
    await P.submit($('addForm')); await tick(200);
    ok('a game added there counts under it, with its color on the badges', chips('platformChips').includes('Xbox 1') && d.querySelector('.badge[style*="#8b5cf6"]'), chips('platformChips').join('|'));

    await click(d.querySelector('[data-edit="platforms"]'));
    await click(chip('platformChips', 'data-p', 'steam'));
    ok('a built-in platform can be edited too', $('defTitle').textContent === 'Editar plataforma' && $('defName').value === 'Steam' && !!d.querySelector('#defSwatches .default'));
    $('defName').value = 'Steam PC'; await save();
    ok('renamed: the chip, the game panel and the filters use the new name', chips('platformChips').some(c => c.startsWith('Steam PC')) && [...d.querySelectorAll('.card[data-key="portal2"] .badge')].some(b => /Steam PC/.test(b.textContent)));
    await click(chip('platformChips', 'data-p', 'steam'));
    await click($('defDelete'));
    ok('restoring the default brings "Steam" back', chips('platformChips').some(c => c.startsWith('Steam ')) && !chips('platformChips').some(c => c.startsWith('Steam PC')));
    await click(chip('platformChips', 'data-p', 'xbox'));
    ok('a platform with games says deleting only drops its name and color', $('defDelete').textContent === 'Remover nome e cor');
    await click($('defDelete'));
    ok('...and its games stay, with the plain look', chips('platformChips').some(c => /^Xbox 1/.test(c)) && (await games()).some(g => g.title === 'Halo Infinite'));
    await click(d.querySelector('[data-edit="platforms"]'));
    await click(d.querySelector('[data-add="platforms"]'));
    $('defName').value = 'Atari'; await save();
    await click(d.querySelector('[data-edit="platforms"]'));
    await click(chip('platformChips', 'data-p', 'atari'));
    ok('a platform of yours with no games can be deleted outright', $('defDelete').textContent === 'Excluir');
    await click($('defDelete'));
    ok('...and it disappears', !chips('platformChips').some(c => c.startsWith('Atari')) && !(await config()).platforms.some(p => p.key === 'atari'));
    await click(d.querySelector('[data-edit="platforms"]'));

    // ============================================================ tags
    await click(d.querySelector('[data-edit="tags"]'));
    ok('tags have edit but no "+" (they are created on the games)', !d.querySelector('[data-add="tags"]') && d.querySelector('[data-section="tags"]').classList.contains('is-editing'));
    ok('the tags are there', chips('tagChips').join('|') === 'coop 1|horror 1|puzzle 1', chips('tagChips').join('|'));
    await click(chip('tagChips', 'data-t', 'coop'));
    ok('clicking a tag in edit mode opens the rename dialog (no colors, no filter)', $('defTitle').textContent === 'Renomear tag' && $('defName').value === 'coop' && $('defColorWrap').hidden && $('defName').maxLength === 40 && chip('tagChips', 'data-t', 'coop').getAttribute('aria-pressed') === 'false');
    $('defName').value = '  cooperativo  '; await save();
    ok('renamed everywhere: the chip and the games', chips('tagChips').includes('cooperativo 1') && !chips('tagChips').some(c => c.startsWith('coop ')) && (await games()).find(g => g.key === 'portal2').tags.includes('cooperativo'));
    P.setConfirm(false);
    await click(chip('tagChips', 'data-t', 'horror'));
    $('defName').value = 'Puzzle'; await save();
    ok('a name that already exists (any capitals) asks before joining the two', P.confirms.at(-1) === 'Já existe uma tag “Puzzle”. As duas serão unidas numa só. Continuar?', P.confirms.at(-1));
    ok('refusing changes nothing', $('defError').textContent === 'Nada foi alterado.' && (await games()).find(g => g.key === 'alanwake').tags.join() === 'horror');
    P.setConfirm(true);
    await save();
    ok('accepting joins them under the spelling you typed', chips('tagChips').join('|') === 'cooperativo 1|Puzzle 2' || chips('tagChips').join('|') === 'Puzzle 2|cooperativo 1', chips('tagChips').join('|'));
    ok('both games now carry the one tag', (await games()).filter(g => g.tags.includes('Puzzle')).length === 2);
    const before = post('/api/tags/rename');
    await click(chip('tagChips', 'data-t', 'cooperativo'));
    await save();
    ok('saving without changing the name sends nothing', post('/api/tags/rename') === before && !$('defDlg').open);
    await click(d.querySelector('[data-edit="tags"]'));

    // ============================================================ a folded section stays truthful when the data changes under it
    await click(chip('tagChips', 'data-t', 'Puzzle'));
    await click(d.querySelector('[data-fold="tags"]'));
    ok('folded tags with a filter on: the note counts it', !d.querySelector('[data-summary="tags"]').hidden && d.querySelector('[data-summary="tags"]').textContent === '1 filtro ativo');
    await api(mac.base, '/api/tags/rename', { from: 'Puzzle', to: 'Enigma' });
    await w.load(); await tick(100);
    ok('when that tag stops existing, the filter goes away and so does the note', d.querySelector('[data-summary="tags"]').hidden && P.titles().length > 2, P.titles().join());
    await click(d.querySelector('[data-fold="tags"]'));

    // ============================================================ it travels with the export
    await click(d.querySelector('[data-add="statuses"]'));
    $('defName').value = 'Pausado'; await save();
    await click(d.querySelector('[data-add="platforms"]'));
    $('defName').value = 'Nintendo Switch'; await save();
    $('exportBtn').click();
    ok('the export dialog offers the new status and platform as filters', !!d.querySelector('input[name="expStatus"][value="pausado"]') && !!d.querySelector('input[name="expPlatform"][value="nintendo switch"]'));
    await P.submit($('exportForm'));
    const exported = await P.lastExport();
    ok('and the file carries their names and colors', exported.status_defs.some(s => s.key === 'pausado' && s.label === 'Pausado') && exported.platform_defs.some(p => p.key === 'nintendo switch'), JSON.stringify(exported.status_defs));
    ok('no script errors', P.errors.length === 0, P.errors.join('; '));
  } finally {
    servers.forEach(s => s.kill());
  }
  console.log(failures() ? `\n${failures()} FAILED` : '\nall passed');
  process.exit(failures() ? 1 : 0);
})().catch(e => { console.error(e); servers.forEach(s => s.kill()); process.exit(1); });
