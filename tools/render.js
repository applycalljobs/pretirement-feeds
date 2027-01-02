// Reads adverts on sites that only build the page in the browser. Usage: node tools/render.js < urls > json lines {url, ld}
// Opens three pages at a time and skips pictures and trackers.
const {chromium} = require('playwright');
const urls = require('fs').readFileSync(0, 'utf8').split('\n').filter(Boolean);
(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext();
  await context.route('**/*', r => /image|font|media/.test(r.request().resourceType()) || /google-analytics|gtm|pixel/.test(r.request().url()) ? r.abort() : r.continue());
  let next = 0;
  await Promise.all([0, 1, 2].map(async () => {
    const page = await context.newPage();
    while (next < urls.length) {
      const url = urls[next++];
      try {
        await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 30000});
        await page.waitForFunction(() => [...document.querySelectorAll('script[type="application/ld+json"]')].some(s => s.textContent.includes('JobPosting')), {timeout: 12000});
        const ld = await page.evaluate(() => [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => s.textContent).find(t => t.includes('JobPosting')));
        console.log(JSON.stringify({url, ld}));
      } catch (e) { console.error('skipped', url, e.message.split('\n')[0]); }
    }
  }));
  await browser.close();
})();
