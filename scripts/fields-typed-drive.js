// Type into the length of a pad in a viewer page, as a user does (register
// 1736): the program's own field reads the text, and the page shows why it
// does not take one.
//
// Usage:  node scripts/fields-typed-drive.js <url> <out dir> [timeout_ms]
//   the url wants `?doc=<name>&token=<secret>&client=<name>&panel`; the
//   document has a PadA of length 15.
//
// Prints one line `REPORT <json>` and writes refused.png, taken while a text
// is refused, into <out dir>. Exits 0 when every step ran. PUPPETEER_PATH,
// CHROME and CHROME_LIBS as scripts/panel-two-users-drive.js has them.
const path = require('path');
const puppeteer = require(process.env.PUPPETEER_PATH || 'puppeteer-core');

(async () => {
  const [url, outDir, timeoutArg] = process.argv.slice(2);
  if (!url || !outDir) {
    console.error('usage: node fields-typed-drive.js <url> <out dir> [timeout_ms]');
    process.exit(2);
  }
  const timeout = +(timeoutArg || 60000);
  const env = Object.assign({}, process.env);
  if (process.env.CHROME_LIBS)
    env.LD_LIBRARY_PATH = process.env.CHROME_LIBS
      + (env.LD_LIBRARY_PATH ? ':' + env.LD_LIBRARY_PATH : '');
  const W = 900, H = 700;
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME,
    headless: true,
    args: ['--no-sandbox', '--window-size=1280,1000',
           '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
    env,
    protocolTimeout: timeout * 3,
  });
  const report = {};
  let code = 2;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let page;
  /// The pad's length as the page shows it, and what is said under it. The
  /// field is known by its first value, and from then on by its place: the
  /// page may draw it anew.
  let place = -1;
  const FIELDS = '.fc-panel-body input.fc-panel-field';
  const look = async () => {
    if (place < 0)
      place = await page.$$eval(FIELDS, (all) =>
        all.findIndex((el) => parseFloat(el.value) === 15));
    return place < 0 ? null : page.evaluate((sel, at) => {
      const field = document.querySelectorAll(sel)[at];
      if (!field) return null;
      const says = field.closest('.fc-panel-fieldwrap').querySelector('.fc-panel-refusal');
      const edge = (el) => el.getBoundingClientRect().right;
      return { text: field.value, says: says ? says.textContent : '',
               over: says ? edge(says) - edge(says.parentElement) : 0,
               red: field.classList.contains('fc-panel-refused') };
    }, FIELDS, place);
  };
  const until = async (test, what) => {
    const t0 = Date.now();
    let last = null;
    while (Date.now() - t0 < timeout) {
      last = await look();
      if (test(last)) return last;
      await sleep(200);
    }
    throw new Error(what + ': not seen, last ' + JSON.stringify(last));
  };
  /// Right-click across the view until the host's menu has the pad, and edit it
  const edit = async (label) => {
    const entries = () => page.$$('.fc-ctxmenu .fc-ctx-item');
    const textOf = (item) => item.evaluate((el) =>
      (el.querySelector('.fc-ctx-text')?.textContent || '').trim());
    for (const fy of [0.5, 0.45, 0.55, 0.4, 0.6]) {
      for (let fx = 0.1; fx <= 0.9; fx += 0.05) {
        await page.mouse.click(Math.round(fx * W), Math.round(fy * H), { button: 'right' });
        if (!await page.waitForSelector('.fc-ctxmenu .fc-ctx-item', { timeout: 3000 })
          .catch(() => null)) continue;
        // the object's own entries are a submenu named after it
        let inside = false;
        for (const item of await entries()) {
          if (await textOf(item) === label) {
            await item.click();
            inside = true;
            await sleep(500);
            break;
          }
        }
        for (const item of await entries()) {
          const text = await textOf(item);
          if (text.startsWith('Edit') && (inside || text.includes(label))) {
            await item.click();
            return;
          }
        }
        await page.keyboard.press('Escape');
        await page.waitForSelector('.fc-ctxmenu', { hidden: true, timeout: 3000 })
          .catch(() => {});
      }
    }
    throw new Error('no "Edit ' + label + '" in any menu');
  };
  const type = async (text) => {
    const field = (await page.$$(FIELDS))[place];
    await field.click({ clickCount: 3 });
    await field.evaluate((el) => el.select());
    await page.keyboard.type(text);
    await page.keyboard.press('Tab');
  };
  const ok = async () => {
    for (const b of await page.$$('.fc-panel-body .fc-panel-buttons button'))
      if (await b.evaluate((el) => (el.textContent || '').trim()) === 'OK') {
        await b.click();
        return true;
      }
    return false;
  };
  try {
    page = await browser.newPage();
    await page.setViewport({ width: W, height: H });
    page.on('pageerror', (e) => console.log('[pageerror] ' + e.message));
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout });
    await page.waitForSelector('canvas', { timeout });
    await page.waitForSelector('.fc-panel', { timeout });
    await sleep(+(process.env.FC_PANEL_SETTLE || 8000));
    await edit('PadA');
    report.before = await until((f) => f, "PadA's panel");
    await type('1,5');
    report.refused = await until((f) => f && f.says, 'what is said of 1,5');
    await sleep(500);
    await page.screenshot({ path: path.join(outDir, 'refused.png') });
    report.okPressed = await ok();
    await sleep(2000);
    report.afterOk = await look();
    await type('2 in');
    // the field keeps it as typed, as it does on the desktop
    report.inches = await until((f) => f && !f.says && !f.red && f.text === '2 in',
                                '2 in taken');
    await ok();
    report.closed = await until((f) => !f, 'the panel gone after OK') === null;
    code = 0;
  } catch (e) {
    console.log('[drive] ' + e.message);
    if (page) await page.screenshot({ path: path.join(outDir, 'stopped.png') }).catch(() => {});
  } finally {
    console.log('REPORT ' + JSON.stringify(report));
    await browser.close();
  }
  process.exit(code);
})();
