// node p9-goback.js <port|launch>: goto two pages, then goBack, reporting how the back navigation came.
const { chromium } = require('playwright');
(async () => {
  const mode = process.argv[2];
  const browser = mode === 'launch' ? await chromium.launch() : await chromium.connectOverCDP(`http://127.0.0.1:${mode}`);
  const ctx = browser.contexts()[0] || await browser.newContext();
  const page = ctx.pages().find(p => p.url().includes('p5.html')) || await ctx.newPage();
  await page.goto('http://127.0.0.1:8765/p5.html');
  await page.goto('http://127.0.0.1:8765/profile.html');
  page.on('load', () => console.log('event load'));
  page.on('domcontentloaded', () => console.log('event domcontentloaded'));
  const t0 = Date.now();
  try { await page.goBack({ timeout: 8000 }); console.log('goBack (load) ok ms=' + (Date.now() - t0)); }
  catch (e) { console.log('goBack (load) timeout after ' + (Date.now() - t0) + ' ms'); }
  console.log('url=' + page.url() + ' navType=' + await page.evaluate(() => performance.getEntriesByType('navigation')[0].type)
    + ' restoredFromBfcache=' + await page.evaluate(() => performance.getEntriesByType('navigation')[0].notRestoredReasons === undefined ? 'n/a' : 'see reasons'));
  await page.goto('http://127.0.0.1:8765/profile.html');
  const t1 = Date.now();
  try { await page.goBack({ waitUntil: 'commit', timeout: 8000 }); console.log('goBack (commit) ok ms=' + (Date.now() - t1)); }
  catch (e) { console.log('goBack (commit) failed: ' + e.message.split('\n')[0]); }
  await browser.close();
})().catch(e => { console.log('ERROR ' + e.message.split('\n')[0]); process.exit(1); });
