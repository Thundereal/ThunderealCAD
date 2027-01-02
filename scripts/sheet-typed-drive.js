// Type into the cells of a sheet in a viewer page, as a user does (register
// 1730): numbers and formulas by the number setting of the program, a comma.
//
// Usage:  node scripts/sheet-typed-drive.js <url> <out dir> [timeout_ms]
//   the url wants `?doc=<name>&token=<secret>&client=<name>&sheet`.
//
// Prints one line `REPORT <json>` and writes refused.png and taken.png into
// <out dir>. Exits 0 when every step ran. PUPPETEER_PATH, CHROME and
// CHROME_LIBS as scripts/panel-two-users-drive.js has them.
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
  /// The sheet as the page shows it: a cell's text, the open editor's, what is
  /// said, and what the line over the sheet has
  const cellOf = (row, column) =>
    `.fc-sheet-grid tbody tr:nth-child(${row}) td:nth-child(${column + 1})`;
  const look = (row, column) => page.evaluate((sel) => {
    const cell = document.querySelector(sel);
    const editor = cell && cell.querySelector('input.fc-sheet-cellinput');
    const text = (q) => (document.querySelector(q)?.textContent || '').trim();
    return cell && { text: cell.textContent.trim(), typed: editor ? editor.value : null,
                     says: text('.fc-sheet-error'), line: document
                       .querySelector('.fc-sheet-input')?.value,
                     preview: text('.fc-sheet-formula .fc-sheet-preview') };
  }, cellOf(row, column));
  const until = async (row, column, test, what) => {
    const t0 = Date.now();
    let last = null;
    while (Date.now() - t0 < timeout / 3) {
      last = await look(row, column);
      if (last && test(last)) return last;
      await sleep(100);
    }
    throw new Error(what + ': not seen, last ' + JSON.stringify(last));
  };
  const open = async (row, column) => {
    await (await page.$(cellOf(row, column))).click({ count: 2 });
    return until(row, column, (c) => c.typed !== null, 'the editor of a cell');
  };
  const type = async (text, key) => {
    await page.$eval('input.fc-sheet-cellinput', (el) => { el.focus(); el.select(); });
    await page.keyboard.type(text);
    if (key) await page.keyboard.press(key);
  };
  try {
    page = await browser.newPage();
    await page.setViewport({ width: W, height: H });
    page.on('pageerror', (e) => console.log('[pageerror] ' + e.message));
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout });
    await page.waitForSelector(cellOf(3, 3), { timeout });
    report.before = await until(1, 1, (c) => c.text === '7', "the sheet's first cell");
    await open(1, 1);
    await type('1.5', 'Enter');
    report.refused = await until(1, 1, (c) => c.says && c.typed !== null, 'what is said of 1.5');
    await page.screenshot({ path: path.join(outDir, 'refused.png') });
    await page.keyboard.press('Escape');
    report.givenUp = await until(1, 1, (c) => c.typed === null, 'the editor closed by Esc');
    await open(1, 1);
    await type('1,5', 'Enter');
    report.taken = await until(1, 1, (c) => c.typed === null && c.text === '1,50', '1,5 taken');
    await open(2, 1);
    await type('=min(A1 * 2; 2,75)');
    // where the page has the formula engine it answers before the program does
    await sleep(3000);
    report.typing = await look(2, 1);
    await page.keyboard.press('Enter');
    report.formula = await until(2, 1, (c) => c.typed === null && c.text === '2,75',
                                 'the formula taken');
    report.again = await open(2, 1);
    await page.screenshot({ path: path.join(outDir, 'taken.png') });
    await page.keyboard.press('Enter');
    await until(2, 1, (c) => c.typed === null, 'the editor closed');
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
