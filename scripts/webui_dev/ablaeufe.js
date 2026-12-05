// Playwright (scripts/webui_dev/README.md): Abläufe prüfen (Stufe, Alarm, Autopilot, Bericht, Abmelden, PIN-freies Öffnen) + dunkles Design
const { chromium } = require('playwright');
const fs = require('fs');
const out = process.argv[2];
const urlFile = process.argv[3];
(async () => {
  let url = '';
  for (let i = 0; i < 200 && !url; i++) { try { url = fs.readFileSync(urlFile, 'utf8'); } catch (e) {} if (!url) await new Promise(r => setTimeout(r, 200)); }
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1366, height: 860 }, colorScheme: 'dark', locale: 'de-DE' });
  const errors = [];
  const log = (m) => { console.log(m); };
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(url);
  await page.waitForSelector('.account', { timeout: 20000 });
  // neues Konto anlegen
  await page.fill('input[aria-label="Name"]', 'Web-Test');
  await page.fill('input[aria-label="Startgeld"]', '2.500');
  await page.selectOption('select[aria-label="Stufe"]', 'ruhig');
  await page.click('text=Anlegen und öffnen');
  await page.waitForSelector('#page-title', { timeout: 30000 });
  log('Konto angelegt: ' + await page.textContent('.acct .name'));
  await page.waitForTimeout(3000);
  await page.screenshot({ path: `${out}-dark-overview.png` });
  // Autopilot anhalten / starten
  const btn = await page.textContent('#btn-auto');
  log('Knopf: ' + btn.trim());
  await page.click('#btn-auto');
  await page.waitForTimeout(2500);
  log('Knopf danach: ' + (await page.textContent('#btn-auto')).trim() + ' / ' + (await page.textContent('#top-text')));
  await page.click('#btn-auto');
  await page.waitForTimeout(2500);
  log('Knopf wieder: ' + (await page.textContent('#btn-auto')).trim() + ' / ' + (await page.textContent('#top-text')));
  // Einstellungen: Stufe wechseln, Alarm anlegen
  await page.click('.nav button[data-page="settings"]');
  await page.waitForSelector('table.levels');
  await page.click('table.levels tr:has-text("Mutig")');
  await page.click('text=Wechseln …');                       // Version 4.1: Dialog mit Vorschau
  await page.waitForSelector('.dialog.wide .plan .line', { timeout: 15000 });
  await page.click('.dialog.wide .actions .btn.primary');
  await page.waitForTimeout(1500);
  log('Toast: ' + (await page.textContent('#toasts').catch(() => '')));
  await page.selectOption('select[aria-label="Art"]', 'depot_unter');
  await page.fill('input[aria-label="Grenze"]', '2.000');
  await page.click('text=Alarm hinzufügen');
  await page.waitForTimeout(1500);
  log('Alarme: ' + (await page.textContent('.alerts')).slice(0, 200));
  await page.screenshot({ path: `${out}-dark-settings.png`, fullPage: true });
  // Seitenleiste zeigt neue Stufe
  await page.waitForTimeout(2500);
  log('Stufe in Seitenleiste: ' + await page.textContent('#side-level'));
  // Bericht erstellen
  await page.click('.nav button[data-page="reports"]');
  await page.waitForTimeout(800);
  await page.click('text=Bericht für heute');
  await page.waitForTimeout(3000);
  const items = await page.$$eval('.reports .list button', els => els.length);
  log('Berichte in der Liste: ' + items);
  await page.screenshot({ path: `${out}-dark-reports.png` });
  // Analyse
  await page.click('.nav button[data-page="analysis"]');
  await page.waitForTimeout(2000);
  await page.screenshot({ path: `${out}-dark-analysis.png` });
  // Abmelden
  await page.click('text=Konto wechseln');
  await page.waitForSelector('.dialog');
  await page.click('.dialog .btn.primary');
  await page.waitForSelector('.account', { timeout: 20000 });
  const n = await page.$$eval('.account', els => els.length);
  log('Zurück in der Kontenauswahl, Konten: ' + n);
  await page.screenshot({ path: `${out}-dark-login.png` });
  fs.writeFileSync(`${out}-errors.txt`, errors.join('\n'));
  log('Fehler in der Konsole: ' + errors.length);
  await browser.close();
  fs.writeFileSync(urlFile + '.stop', '1');
})().catch(e => { console.error(e); fs.writeFileSync(urlFile + '.stop', '1'); process.exit(1); });
