// Runs p10.html in Playwright's bundled Chromium (headless) and prints the page's JSON,
// plus every request the page made (expected: only the file itself).
const { chromium } = require('playwright');
(async () => {
  const file = process.argv[2];
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const requests = [];
  page.on('request', r => requests.push(r.url()));
  const consoleMsgs = [];
  page.on('console', m => consoleMsgs.push(m.type() + ': ' + m.text()));
  await page.goto('file://' + file);
  await page.waitForSelector('#p10[data-done="true"]', { timeout: 30000 });
  const json = await page.textContent('#p10');
  console.log(JSON.stringify({ browserVersion: browser.version(), executable: chromium.executablePath(), requests, console: consoleMsgs, result: JSON.parse(json) }, null, 2));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
