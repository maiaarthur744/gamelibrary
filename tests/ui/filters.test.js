// The three ways of combining the options marked in a section: all of them (as it always was), any of them, none of them.
const { tick, ok, failures, servers, startServer, openPage } = require('./helpers');

(async () => {
  const mac = await startServer('filters', true);
  try {
    const P = await openPage(mac.base);
    const { d, w } = P;
    const chip = (attr, v) => d.querySelector(`[${attr}="${v}"]`);
    const click = async el => { el.click(); await tick(40); };
    const plat = v => click(chip('data-p', v));
    const stat = v => click(chip('data-s', v));
    const tag = v => click(chip('data-t', v));
    const mode = (section, m) => click(d.querySelector(`[data-modes="${section}"] [data-mode="${m}"]`));
    const is = (name, expected) => ok(name, P.titles().join(' | ') === expected.join(' | '), `got: ${P.titles().join(' | ')}`);
    const reset = async () => {
      // the status chips are drawn again after each click, so look for the next marked one every time
      const marked = '.chip[aria-pressed="true"][data-p], .chip[aria-pressed="true"][data-s], .chip[aria-pressed="true"][data-t]';
      for (let i = 0; i < 20 && d.querySelector(marked); i++) await click(d.querySelector(marked));
      ok('(cleanup) nothing is left marked', !d.querySelector(marked));
      for (const s of ['platforms', 'statuses', 'tags']) await mode(s, 'all');
    };

    const all = P.titles();
    ok('starts with every visible game and each section on "Todas"', all.length === 6 && ['platforms', 'statuses', 'tags'].every(s => d.querySelector(`[data-modes="${s}"] [aria-pressed="true"]`).dataset.mode === 'all'), all.join());

    // 1. "Todas": exactly what it did before
    await plat('steam'); await plat('gog');
    is('Todas: Steam + GOG together finds nothing (no game is on both)', []);
    await reset();
    await stat('backlog'); await stat('unplayed');
    is('Todas: two statuses need both', ['Alan Wake']);
    await reset();
    await stat('none');
    is('Todas: "Sem status" shows games with no status', ['Gothic', 'Hades']);
    await stat('playing');
    is('Todas: "Sem status" cannot be mixed with another status (picking one replaces it)', ['Diablo IV']);
    await reset();

    // 2. "Qualquer uma"
    await mode('platforms', 'any');
    is('Qualquer uma, nothing marked: nothing is filtered', all);
    await plat('steam'); await plat('gog');
    is('Qualquer uma: Steam or GOG', ['Fallout', 'Gothic', 'Hades', 'Portal 2']);
    await reset();
    await mode('statuses', 'any');
    await stat('played'); await stat('backlog');
    is('Qualquer uma: Jogado or Para jogar', ['Alan Wake', 'Fallout', 'Portal 2']);
    await stat('none');
    is('Qualquer uma: "Sem status" can be mixed with others', ['Alan Wake', 'Fallout', 'Gothic', 'Hades', 'Portal 2']);
    await reset();
    await mode('tags', 'any');
    await tag('puzzle'); await tag('horror');
    is('Qualquer uma works for tags too', ['Alan Wake', 'Portal 2']);
    await reset();

    // 3. "Excluir"
    await mode('platforms', 'none');
    await plat('steam');
    is('Excluir: everything except Steam', ['Alan Wake', 'Diablo IV', 'Fallout', 'Gothic']);
    await plat('gog');
    is('Excluir: a second one removes more', ['Alan Wake', 'Diablo IV']);
    await reset();
    await mode('statuses', 'none');
    await stat('backlog');
    is('Excluir a status', ['Diablo IV', 'Gothic', 'Hades', 'Portal 2']);
    await stat('none');
    is('Excluir "Sem status" too: only games that have some status stay', ['Diablo IV', 'Portal 2']);
    await reset();
    await mode('tags', 'none');
    await tag('puzzle');
    is('Excluir a tag', ['Alan Wake', 'Diablo IV', 'Fallout', 'Gothic', 'Hades']);
    await reset();

    // sections still combine with "and"
    await mode('platforms', 'any'); await plat('steam'); await plat('gog');
    await mode('statuses', 'none'); await stat('backlog');
    is('Different sections combine: (Steam or GOG) and not "Para jogar"', ['Gothic', 'Hades', 'Portal 2']);
    await stat('none');
    is('...and without the games that have no status at all', ['Portal 2']);
    await reset();

    // changing the mode with options already marked re-filters at once
    await plat('steam'); await plat('gog');
    is('(before) two platforms in "Todas"', []);
    await mode('platforms', 'any');
    is('switching to "Qualquer uma" updates the list straight away', ['Fallout', 'Gothic', 'Hades', 'Portal 2']);
    await mode('platforms', 'none');
    is('...and to "Excluir"', ['Alan Wake', 'Diablo IV']);
    await mode('platforms', 'all');
    is('...and back to "Todas"', []);
    await reset();
    await mode('statuses', 'any'); await stat('none'); await stat('playing');
    await mode('statuses', 'all');
    ok('going back to "Todas" drops "Sem status" when other statuses are marked', chip('data-s', 'none').getAttribute('aria-pressed') !== 'true' && chip('data-s', 'playing').getAttribute('aria-pressed') === 'true');
    is('...so the list shows the status that stayed', ['Diablo IV']);
    await reset();

    // how it looks and what is remembered
    await mode('platforms', 'none');
    ok('"Excluir" marks the section so the options read as removed', d.querySelector('[data-section="platforms"]').classList.contains('mode-none') && !d.querySelector('[data-section="statuses"]').classList.contains('mode-none'));
    ok('only the chosen mode looks pressed', ['all', 'any', 'none'].map(m => d.querySelector(`[data-modes="platforms"] [data-mode="${m}"]`).getAttribute('aria-pressed')).join() === 'false,false,true');
    await plat('steam');
    await click(d.querySelector('[data-fold="platforms"]'));
    ok('a folded section in "Excluir" says how many are excluded', d.querySelector('[data-summary="platforms"]').textContent === '1 excluído' && !d.querySelector('[data-summary="platforms"]').hidden, d.querySelector('[data-summary="platforms"]').textContent);
    await click(d.querySelector('[data-fold="platforms"]'));
    ok('the mode is remembered in the browser', JSON.parse(w.localStorage.getItem('filterModes')).platforms === 'none');
    const next = await openPage(mac.base, { filterModes: JSON.stringify({ platforms: 'none', statuses: 'any', tags: 'bogus' }) });
    const pressed = s => next.d.querySelector(`[data-modes="${s}"] [aria-pressed="true"]`).dataset.mode;
    ok('a new visit starts with the remembered modes (a broken value falls back to "Todas")', pressed('platforms') === 'none' && pressed('statuses') === 'any' && pressed('tags') === 'all');
    const broken = await openPage(mac.base, { filterModes: '{not json' });
    ok('an unreadable remembered value does not break the page', broken.errors.length === 0 && broken.titles().length === all.length);
    ok('no script errors', P.errors.length === 0 && next.errors.length === 0, P.errors.concat(next.errors).join('; '));
  } finally {
    servers.forEach(s => s.kill());
  }
  console.log(failures() ? `\n${failures()} FAILED` : '\nall passed');
  process.exit(failures() ? 1 : 0);
})().catch(e => { console.error(e); servers.forEach(s => s.kill()); process.exit(1); });
