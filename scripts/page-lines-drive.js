// A served TechDraw page in the WASM viewer, on a canvas of the same size in
// the device's pixels with one of them to the CSS pixel and with two
// (register 1347). tests/gui/serve-page-lines-browser.py serves the page and
// compares the two pictures.
//
// Usage:  node scripts/page-lines-drive.js <url> <settle_ms>
// PAGE_RESULT names the result file, PAGE_SHOTS the directory of page-1.png
// and page-2.png.
const puppeteer = require(process.env.PUPPETEER_PATH || 'puppeteer-core');
const fs = require('fs');
const oneScene = require('./browser-capture');

const sleep = ms => new Promise(r => setTimeout(r, ms));
const WIDTH = 1200, HEIGHT = 900;  // of the canvas, in the device's pixels

async function look(browser, url, settleMs, ratio, out) {
  const page = await browser.newPage();
  page.on('pageerror', e => out.errors.push(String(e.message || e).slice(0, 200)));
  page.on('console', m => {
    const t = m.text();
    if (/page|refused|FAILED/i.test(t))
      console.log('  page ' + ratio + ': ' + t.slice(0, 200));
  });
  await oneScene.setViewport(page, {width: WIDTH / ratio, height: HEIGHT / ratio,
                                    deviceScaleFactor: ratio});
  await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 60000});
  await sleep(settleMs);
  const seen = await page.evaluate(() => {
    const c = document.getElementById('canvas');
    const r = c.getBoundingClientRect();
    return {x: r.left, y: r.top, w: r.width, h: r.height, buffer: [c.width, c.height],
            ratio: window.devicePixelRatio};
  });
  const b64 = await oneScene.screenshot(
      page, {clip: {x: seen.x, y: seen.y, width: seen.w, height: seen.h}});
  fs.writeFileSync(process.env.PAGE_SHOTS + '/page-' + ratio + '.png',
                   Buffer.from(b64, 'base64'));
  await page.close();
  return seen;
}

(async () => {
  const url = process.argv[2];
  const settleMs = parseInt(process.argv[3] || '8000', 10);
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME,
    headless: true,
    protocolTimeout: 180000,
    args: ['--no-sandbox', '--enable-unsafe-swiftshader', '--use-angle=swiftshader',
           oneScene.windowArg({width: WIDTH, height: HEIGHT}),
           '--disable-background-timer-throttling',
           '--disable-backgrounding-occluded-windows',
           '--disable-renderer-backgrounding'],
  });
  const out = {errors: []};
  try {
    for (const ratio of [1, 2])
      out['at' + ratio] = await look(browser, url, settleMs, ratio, out);
  }
  catch (e) {
    out.error = String((e && e.stack) || e);
    console.log('drive failed: ' + out.error);
  }
  fs.writeFileSync(process.env.PAGE_RESULT, JSON.stringify(out));
  await browser.close();
})();
