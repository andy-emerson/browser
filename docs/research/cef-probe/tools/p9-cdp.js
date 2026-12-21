// node p9-cdp.js <port> <url>: connect Playwright over CDP, open a page, read its title.
let chromium; try { ({ chromium } = require('playwright')); } catch { ({ chromium } = require('playwright-core')); }
(async () => {
  const [port, url] = process.argv.slice(2);
  const t0 = Date.now();
  const browser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`);
  console.log('connected version=' + browser.version() + ' contexts=' + browser.contexts().length);
  for (const c of browser.contexts()) for (const p of c.pages()) console.log('existing page: ' + p.url() + ' title=' + await p.title());
  const ctx = browser.contexts()[0];
  try {
    const page = await ctx.newPage();
    await page.goto(url);
    console.log('newPage title=' + await page.title() + ' url=' + page.url());
  } catch (e) { console.log('newPage failed: ' + e.message.split('\n')[0]); }
  // Also drive an existing page.
  const existing = ctx.pages().find(p => p.url().startsWith('http://127.0.0.1'));
  if (existing) console.log('evaluate on existing: ' + await existing.evaluate(() => document.title + ' ' + navigator.userAgent));
  console.log('elapsed_ms=' + (Date.now() - t0));
  await browser.close();
})().catch(e => { console.log('ERROR ' + e.message); process.exit(1); });
