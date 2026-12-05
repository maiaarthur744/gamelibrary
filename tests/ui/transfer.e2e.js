// End to end: the real page (jsdom) -> the real Python server -> real SQLite files.
// Two data folders: "mac" (organized) and "new" (only the games a sync would bring). Export on one, import on the other.
//
//   cd tests/ui && npm install && npm test
const { tick, ok, failures: failureCount, servers, startServer, openPage, api, organization } = require('./helpers');
const fs = require('fs');
const path = require('path');

(async () => {
  const mac = await startServer('mac', true);
  const fresh = await startServer('new', false);
  try {
    // ===================================================== export (on the organized computer)
    const A = await openPage(mac.base);
    const header = [...A.d.querySelectorAll('.header-actions button')].map(b => b.textContent.trim());
    ok('header has Exportar, Importar and + Adicionar jogo', header.join('|') === 'Exportar|Importar|+ Adicionar jogo', header.join('|'));

    A.$('exportBtn').click();
    ok('export dialog opens with "Tudo" selected and the filters hidden', A.$('exportDlg').open && A.d.querySelector('input[name="expScope"]:checked').value === 'all' && A.$('expFilters').hidden);
    ok('screen count matches what is listed', A.$('expScreenCount').textContent === String(A.titles().length));
    ok('store checkboxes list the stores of the library', [...A.d.querySelectorAll('input[name="expPlatform"]')].map(i => i.value).join() === 'battlenet,epic,gog,steam');
    ok('status checkboxes list all 8 statuses', A.d.querySelectorAll('input[name="expStatus"]').length === 8);
    ok('tag checkboxes list the existing tags', [...A.d.querySelectorAll('input[name="expTag"]')].map(i => i.value).join() === 'coop,horror,puzzle');

    await A.submit(A.$('exportForm'));
    ok('export all: one file named game-library-tudo-DATE.json', A.downloads.length === 1 && /^game-library-tudo-\d{4}-\d{2}-\d{2}\.json$/.test(A.downloads[0]), A.downloads.join());
    const all = await A.lastExport();
    ok('the file is a Game Library export with the organization', all.format === 'gamelibrary-export' && all.version === 1 && all.groups.length === 7, String(all.groups?.length));
    ok('...including the manual game and the alias', all.manual_games.length === 1 && all.manual_games[0].title === 'Diablo IV' && all.aliases.length === 1);
    ok('the page tells what was exported', /Arquivo gerado: \d+ jogos com organização, 1 jogos manuais/.test(A.$('exportOk').textContent), A.$('exportOk').textContent);
    ok('nothing secret or from the stores is in the file', !JSON.stringify(all).match(/token|STEAM_API|Remedy/i));

    A.check('expScope', 'filters');
    ok('choosing "filters" shows them', !A.$('expFilters').hidden);
    A.check('expPlatform', 'steam');
    await A.submit(A.$('exportForm'));
    const steamOnly = await A.lastExport();
    ok('export by store: only the Steam games', steamOnly.groups.map(g => g.title).sort().join() === 'Hades,Hollow Knight,Portal 2' && steamOnly.manual_games.length === 0, steamOnly.groups.map(g => g.title).join());
    ok('...and the file name says it was filtered', /filtrado/.test(A.downloads.at(-1)));

    A.check('expPlatform', 'steam', false); A.check('expStatus', 'backlog');
    await A.submit(A.$('exportForm'));
    ok('export by status: only "Para jogar"', (await A.lastExport()).groups.map(g => g.title).sort().join() === 'Alan Wake,Fallout');

    A.check('expStatus', 'backlog', false); A.check('expPlatform', 'steam'); A.check('expStatus', 'dropped');
    const n = A.downloads.length;
    await A.submit(A.$('exportForm'));
    ok('filters that match nothing: a message, and no file', A.downloads.length === n && /nada para exportar/i.test(A.$('exportError').textContent), A.$('exportError').textContent);

    A.check('expScope', 'all'); A.$('expAliases').checked = false;
    await A.submit(A.$('exportForm'));
    ok('"include aliases" unchecked leaves them out', (await A.lastExport()).aliases.length === 0);
    A.$('exportClose').click();

    const search = A.$('search'); search.value = 'hades'; search.dispatchEvent(new A.w.Event('input')); 
    A.$('exportBtn').click();
    ok('"what is on screen" counts the searched games', A.$('expScreenCount').textContent === '1');
    A.check('expScope', 'screen');
    await A.submit(A.$('exportForm'));
    const onScreen = await A.lastExport();
    ok('export what is on screen: only Hades', onScreen.groups.map(g => g.title).join() === 'Hades' && /tela/.test(A.downloads.at(-1)), onScreen.groups.map(g => g.title).join());
    ok('no script errors on the exporting side', A.errors.length === 0, A.errors.join('; '));

    // ===================================================== import (on the new computer)
    const exportText = JSON.stringify(all);
    const B = await openPage(fresh.base);
    ok('the new computer starts with no organization', Object.keys(await organization(fresh.base)).length === 0);
    B.$('importBtn').click();
    ok('import dialog: apply disabled, modes and report hidden', B.$('importDlg').open && B.$('importApply').disabled && B.$('importModes').hidden && B.$('importReport').hidden);

    await B.chooseFile('this is not json');
    ok('a file that is not JSON: clear message, nothing offered', /não é um JSON válido/.test(B.$('importError').textContent) && B.$('importApply').disabled);
    await B.chooseFile(JSON.stringify({ hello: 'world' }));
    ok('JSON that is not an export: the server message is shown', B.$('importError').textContent === 'Este arquivo não é uma exportação do Game Library.' && B.$('importApply').disabled, B.$('importError').textContent);
    await B.chooseFile(JSON.stringify({ format: 'gamelibrary-export', version: 2 }));
    ok('a newer file version: tells to update the program', /Atualize o programa/.test(B.$('importError').textContent), B.$('importError').textContent);

    await B.chooseFile(exportText);
    const preview = B.$('importReport').textContent;
    ok('a valid file: preview shown, apply enabled, modes offered', !B.$('importApply').disabled && !B.$('importModes').hidden && /Prévia: nada foi gravado/.test(preview), preview.slice(0, 80));
    ok('preview counts the games found here and the manual game', /Jogos encontrados aqui: \d+/.test(preview) && /Jogos manuais: 1 novos/.test(preview), preview);
    ok('"Preencher lacunas" is the default mode', B.d.querySelector('input[name="impMode"]:checked').value === 'fill');
    ok('a preview writes nothing', Object.keys(await organization(fresh.base)).length === 0 && B.calls.filter(c => c[0] === '/api/import/apply').length === 0);

    const before = B.calls.filter(c => c[0] === '/api/import/preview').length;
    B.check('impMode', 'merge');
    await tick(300);
    const previews = B.calls.filter(c => c[0] === '/api/import/preview');
    ok('changing the mode asks for a new preview with that mode', previews.length === before + 1 && previews.at(-1)[1].mode === 'merge');
    B.check('impMode', 'fill'); await tick(300);

    await B.submit(B.$('importForm'));
    const done = B.$('importReport').textContent;
    ok('apply: "Importação concluída" with the backup location', /Importação concluída/.test(done) && /Backup feito em: .*before-import-/.test(done), done.slice(0, 120));
    ok('apply button turns into a disabled "Importado" (no double import)', B.$('importApply').textContent === 'Importado' && B.$('importApply').disabled);
    const backupDir = fs.readdirSync(path.join(fresh.dir, 'backups'));
    ok('a backup folder really exists on disk with the database', backupDir.length === 1 && fs.existsSync(path.join(fresh.dir, 'backups', backupDir[0], 'library.db')));

    const orgA = await organization(mac.base), orgB = await organization(fresh.base);
    ok('THE NEW COMPUTER NOW HAS EXACTLY THE ORGANIZATION OF THE MAC', JSON.stringify(orgA) === JSON.stringify(orgB), JSON.stringify(orgA).slice(0, 150) + ' !== ' + JSON.stringify(orgB).slice(0, 150));
    ok('...including the manual game on its own platform', (await (await fetch(fresh.base + '/api/games')).json()).some(g => g.title === 'Diablo IV' && g.entries[0].manual && g.platforms.join() === 'battlenet'));
    ok('the open page already shows it (a status pill on Portal 2)', [...B.d.querySelectorAll('.card')].find(c => c.dataset.key === 'portal2')?.textContent.includes('Jogado'));

    // importing the same file again
    B.$('importBtn').click();
    await B.chooseFile(exportText);
    ok('the same file again: preview says nothing is new', /Campos: <b>0<\/b>|Campos: 0 novos/.test(B.$('importReport').innerHTML.replace(/<[^>]+>/g, m => m.includes('b>') ? m : '')) || /Campos: 0 novos/.test(B.$('importReport').textContent), B.$('importReport').textContent.match(/Campos:[^.]*\./)?.[0]);

    // conflicts and overwrite
    await api(fresh.base, '/api/rating', { key: 'portal2', rating: 4 });
    B.$('importBtn').click();
    await B.chooseFile(exportText);
    const report = B.$('importReport');
    ok('fill mode: the conflict is listed and the local value is kept', /Conflitos/.test(report.textContent) && /Nota/.test(report.textContent) && /mantido o daqui/.test(report.textContent) && /2 ★/.test(report.textContent), report.textContent.slice(0, 300));
    B.check('impMode', 'overwrite'); await tick(300);
    B.setConfirm(false);
    const applies = () => B.calls.filter(c => c[0] === '/api/import/apply').length;
    const a0 = applies();
    await B.submit(B.$('importForm'));
    ok('overwrite asks for confirmation, and "cancel" imports nothing', B.confirms.length === 1 && applies() === a0 && (await organization(fresh.base)).portal2.r === 4);
    B.setConfirm(true);
    await B.submit(B.$('importForm'));
    ok('confirmed: the file wins for that field, and nothing was deleted', applies() === a0 + 1 && (await organization(fresh.base)).portal2.r === 9 && Object.keys(await organization(fresh.base)).length === Object.keys(orgA).length);
    ok('each import made its own backup', fs.readdirSync(path.join(fresh.dir, 'backups')).length === 2);
    ok('no script errors on the importing side', B.errors.length === 0, B.errors.join('; '));
  } finally {
    servers.forEach(s => s.kill());
  }
  console.log(failureCount() ? `\n${failureCount()} FAILED` : '\nall passed');
  process.exit(failureCount() ? 1 : 0);
})().catch(e => { console.error(e); servers.forEach(s => s.kill()); process.exit(1); });
