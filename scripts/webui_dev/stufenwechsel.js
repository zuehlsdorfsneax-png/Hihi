// Playwright (scripts/webui_dev/README.md): Stufe wechseln ohne Ausverkauf (Version 4.1) – Vorschau, Wechsel, Bestand danach
const { chromium } = require('playwright');
const fs = require('fs');
const out = process.argv[2];
const urlFile = process.argv[3];
const theme = process.argv[4] || 'light';
(async () => {
  let url = '';
  for (let i = 0; i < 200 && !url; i++) { try { url = fs.readFileSync(urlFile, 'utf8'); } catch (e) {} if (!url) await new Promise(r => setTimeout(r, 200)); }
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, colorScheme: theme, locale: 'de-DE' });
  const errors = [];
  const log = (m) => console.log(m);
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(url);
  await page.waitForSelector('.account', { timeout: 20000 });
  await page.click('.account >> nth=0');
  await page.waitForSelector('#page-title', { timeout: 30000 });
  for (let i = 0; i < 90; i++) {
    const n = await page.$$eval('table.t tbody tr', els => els.length).catch(() => 0);
    if (n > 0) break;
    await page.waitForTimeout(1000);
  }
  await page.waitForTimeout(2000);
  const holdings = async () => (await page.$$eval('table.t tbody tr', els => els.map(e => e.innerText.replace(/\s+/g, ' ').trim()))).join(' | ');
  log('Bestand vorher: ' + await holdings());
  log('Stufen-Knopf: ' + await page.textContent('button.tag.link'));
  await page.screenshot({ path: `${out}-1-overview.png` });
  await page.click('button.tag.link');
  await page.waitForSelector('.dialog.wide .plan .line', { timeout: 15000 });
  log('Vorschau (aktuell): ' + (await page.textContent('.dialog.wide .plan')).slice(0, 300));
  await page.click('.pick[data-key="sicher"]');
  await page.waitForTimeout(1500);
  log('Vorschau Sicher: ' + (await page.textContent('.dialog.wide .plan')));
  await page.screenshot({ path: `${out}-2-plan-sicher.png` });
  await page.click('.pick[data-key="maximal"]');
  await page.waitForTimeout(1500);
  log('Vorschau Maximal: ' + (await page.textContent('.dialog.wide .plan')));
  await page.screenshot({ path: `${out}-3-plan-maximal.png` });
  await page.click('.pick[data-key="sicher"]');
  await page.waitForTimeout(1500);
  log('OK-Knopf: ' + await page.textContent('.dialog.wide .actions .btn.primary'));
  await page.click('.dialog.wide .actions .btn.primary');
  await page.waitForTimeout(1500);
  log('Toast: ' + (await page.textContent('#toasts').catch(() => '')));
  for (let i = 0; i < 40; i++) {
    await page.waitForTimeout(1000);
    const t = await page.textContent('button.tag.link');
    if (t.includes('Sicher')) break;
  }
  await page.waitForTimeout(8000);
  log('Stufen-Knopf danach: ' + await page.textContent('button.tag.link'));
  log('Bestand danach: ' + await holdings());
  await page.screenshot({ path: `${out}-4-after.png` });
  await page.click('.nav button[data-page="activity"]');
  await page.waitForTimeout(2500);
  const ev = (await page.$$eval('.events .ev', els => els.slice(0, 14).map(e => e.innerText.replace(/\s+/g, ' ').trim()))).join('\n   ');
  log('Ereignisse:\n   ' + ev);
  await page.screenshot({ path: `${out}-5-activity.png` });
  fs.writeFileSync(`${out}-errors.txt`, errors.join('\n'));
  log('Konsolenfehler: ' + errors.length);
  await browser.close();
})();
