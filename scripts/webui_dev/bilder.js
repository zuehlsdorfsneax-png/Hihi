// Playwright (scripts/webui_dev/README.md): neue Oberfläche durchklicken und Bildschirmfotos machen
const { chromium } = require('playwright');
const fs = require('fs');
const out = process.argv[2];
const urlFile = process.argv[3];
const theme = process.argv[4] || 'light';
(async () => {
  let url = '';
  for (let i = 0; i < 200 && !url; i++) { try { url = fs.readFileSync(urlFile, 'utf8'); } catch (e) {} if (!url) await new Promise(r => setTimeout(r, 200)); }
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1, colorScheme: theme });
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(url);
  await page.waitForSelector('.account', { timeout: 20000 });
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${out}-login.png` });
  await page.click('.account >> nth=0');
  await page.waitForSelector('#page-title', { timeout: 30000 });
  // warten bis Kurse und erste Käufe da sind
  for (let i = 0; i < 60; i++) {
    const n = await page.$$eval('.feed .item', els => els.length).catch(() => 0);
    if (n > 0) break;
    await page.waitForTimeout(1000);
  }
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${out}-overview.png` });
  for (const p of ['charts', 'analysis', 'activity', 'reports', 'settings']) {
    await page.click(`.nav button[data-page="${p}"]`);
    await page.waitForTimeout(2500);
    await page.screenshot({ path: `${out}-${p}.png` });
  }
  // Zeitreise
  await page.click('.nav button[data-page="timetravel"]');
  await page.waitForTimeout(800);
  await page.fill('input[aria-label="Start"]', '2023-01-02');
  await page.click('button[type="submit"]');
  await page.waitForTimeout(3000);
  await page.screenshot({ path: `${out}-tt-running.png` });
  await page.waitForSelector('#tt-result', { timeout: 120000 });
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${out}-tt-done.png` });
  // Not-Aus-Dialog (nur anzeigen, abbrechen)
  await page.click('#btn-notaus');
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${out}-notaus.png` });
  await page.keyboard.press('Escape');
  fs.writeFileSync(`${out}-errors.txt`, errors.join('\n'));
  await browser.close();
  fs.writeFileSync(urlFile + '.stop', '1');
})().catch(e => { console.error(e); fs.writeFileSync(urlFile + '.stop', '1'); process.exit(1); });
