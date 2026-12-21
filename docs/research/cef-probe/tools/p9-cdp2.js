// node p9-cdp2.js <port> <url>: drive the existing page (goto, title), then try newPage again.
const { chromium } = require('playwright');
(async () => {
  const [port, url] = process.argv.slice(2);
  const browser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`);
  const ctx = browser.contexts()[0];
  console.log('pages=' + ctx.pages().map(p => p.url()).join(' | '));
  const page = ctx.pages().find(p => p.url().startsWith('http://127.0.0.1'));
  await page.goto(url);
  console.log('goto on existing page: title=' + await page.title());
  await page.goBack();
  console.log('back: title=' + await page.title());
  const t = await page.evaluate(() => 1 + 1);
  console.log('evaluate=' + t);
  try {
    const p2 = await ctx.newPage();
    console.log('newPage ok url=' + p2.url());
  } catch (e) { console.log('newPage failed: ' + e.message.split('\n')[0]); }
  await browser.close();
})().catch(e => { console.log('ERROR ' + e.message); process.exit(1); });
