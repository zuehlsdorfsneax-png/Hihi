// Playwright (scripts/webui_dev/README.md): Expertenansicht (Version 4.2) – Schalter, Handel von Hand mit Suche,
// Positionen, Signale, Risiko, „Was der Autopilot kaufen darf“ mit Vorschau. Bilder: <out>-e*.png
const { chromium } = require('playwright');
const fs = require('fs');
const out = process.argv[2];
const urlFile = process.argv[3];
const theme = process.argv[4] || 'light';
(async () => {
  let url = '';
  for (let i = 0; i < 200 && !url; i++) { try { url = fs.readFileSync(urlFile, 'utf8'); } catch (e) {} if (!url) await new Promise(r => setTimeout(r, 200)); }
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: Number(process.env.SKALA || 1), colorScheme: theme, locale: 'de-DE' });
  const errors = [];
  const log = (m) => console.log(m);
  // Hinweise (Toasts) vor Bildern wegräumen, damit sie keine Tabellen verdecken
  const clearToasts = () => page.evaluate(() => { const t = document.getElementById('toasts'); if (t) t.replaceChildren(); });
  // abgelehnte Aufträge (HTTP 409) meldet der Browser als „Failed to load resource“ – das ist gewollt, kein Fehler
  page.on('console', m => { if (m.type() === 'error' && !/status of 409/.test(m.text())) errors.push(m.text()); });
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(url);
  await page.waitForSelector('.account', { timeout: 20000 });
  await page.click('.account >> nth=0');
  await page.waitForSelector('#page-title', { timeout: 30000 });
  for (let i = 0; i < 60; i++) {
    const n = await page.$$eval('table.t tbody tr', els => els.length).catch(() => 0);
    if (n > 0) break;
    await page.waitForTimeout(1000);
  }
  // Expertenansicht einschalten
  await page.click('text=Expertenansicht');
  await page.waitForSelector('.nav button[data-page="trade"]', { timeout: 10000 });
  log('Navigation: ' + (await page.$$eval('.nav button[data-page]', els => els.map(e => e.textContent.trim()))).join(' | '));
  // Handel: Suche nach Apple, Kauf von 500 €
  await page.click('.nav button[data-page="trade"]');
  await page.fill('input[aria-label="Wert suchen"]', process.env.SUCHE || 'Bitcoin');
  await page.waitForSelector('.hit', { timeout: 20000 }).catch(() => {});
  log('Treffer: ' + (await page.$$eval('.hit', els => els.slice(0, 3).map(e => e.innerText.replace(/\s+/g, ' ').trim()))).join(' | '));
  const first = await page.$('.hit');
  if (first) await first.click(); else await page.click('.chip >> nth=0');
  await page.waitForSelector('.order:not(.hidden)', { timeout: 20000 });
  await page.waitForTimeout(1200);
  log('Wert: ' + (await page.textContent('.asset-head')).replace(/\s+/g, ' '));
  log('Vorschau: ' + await page.textContent('.preview'));
  await clearToasts();
  await page.screenshot({ path: `${out}-e1-handel.png` });
  await page.click('text=Prüfen und senden …');
  await page.waitForSelector('.dialog', { timeout: 5000 });
  log('Rückfrage: ' + (await page.textContent('.dialog')).replace(/\s+/g, ' ').slice(0, 300));
  await page.click('.dialog .actions .btn:last-child');      // Senden (bei „Short“ rot)
  await page.waitForTimeout(2500);
  log('Hinweis: ' + (await page.textContent('#toasts').catch(() => '')).replace(/\s+/g, ' ').slice(-200));
  // Positionen
  await page.click('.nav button[data-page="positions"]');
  await page.waitForTimeout(2500);
  log('Positionen: ' + (await page.$$eval('section.card >> nth=0', els => els.map(e => e.innerText.replace(/\s+/g, ' ')).join(''))).slice(0, 400));
  await clearToasts();
  await page.screenshot({ path: `${out}-e2-positionen.png`, fullPage: true });
  // Signale
  await page.click('.nav button[data-page="signals"]');
  await page.waitForTimeout(2500);
  await clearToasts();
  await page.screenshot({ path: `${out}-e3-signale.png`, fullPage: true });
  log('Signale: ' + (await page.textContent('#page')).replace(/\s+/g, ' ').slice(0, 300));
  // Risiko
  await page.click('.nav button[data-page="risk"]');
  await page.waitForTimeout(2500);
  await clearToasts();
  await page.screenshot({ path: `${out}-e4-risiko.png`, fullPage: true });
  // Einstellungen: Auswahl, was der Autopilot kaufen darf
  await page.click('.nav button[data-page="settings"]');
  await page.waitForSelector('text=Was der Autopilot kaufen darf', { timeout: 10000 });
  await page.click('label.check:has-text("Einzelaktien")');
  await page.click('button:has-text("Übernehmen")');   // nicht text=…: der Hinweistext enthält es auch
  await page.waitForSelector('.dialog', { timeout: 10000 });
  log('Auswahl-Vorschau: ' + (await page.textContent('.dialog')).replace(/\s+/g, ' ').slice(0, 500));
  await page.screenshot({ path: `${out}-e5-auswahl.png` });
  await page.click('.dialog .actions .btn:last-child');
  await page.waitForTimeout(2500);
  log('Hinweis: ' + (await page.textContent('#toasts').catch(() => '')).replace(/\s+/g, ' ').slice(-220));
  // Ausschalten
  await page.click('text=Expertenansicht aus');
  await page.waitForTimeout(800);
  log('Navigation danach: ' + (await page.$$eval('.nav button[data-page]', els => els.map(e => e.textContent.trim()))).join(' | '));
  fs.writeFileSync(`${out}-errors.txt`, errors.join('\n'));
  log('Konsolenfehler: ' + errors.length + (errors.length ? ' – ' + errors.slice(0, 3).join(' / ') : ''));
  await browser.close();
  fs.writeFileSync(urlFile + '.stop', '1');
})().catch(e => { console.error(e); fs.writeFileSync(urlFile + '.stop', '1'); process.exit(1); });
