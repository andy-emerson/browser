// node p10-cdp.js <port>: read p10.html's JSON from the page already loaded in the probe, over CDP.
const { chromium } = require('playwright');
(async () => {
  const browser = await chromium.connectOverCDP(`http://127.0.0.1:${process.argv[2]}`);
  const page = browser.contexts()[0].pages().find(p => p.url().includes('p10.html'));
  await page.waitForSelector('#p10[data-done="true"]', { timeout: 30000 });
  const json = await page.textContent('#p10');
  console.log(JSON.stringify({ browserVersion: browser.version(), url: page.url(), result: JSON.parse(json) }, null, 2));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
