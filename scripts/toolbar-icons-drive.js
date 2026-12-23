// SPDX-License-Identifier: LGPL-2.1-or-later
// The tool bars' icons over a line, or from a desktop, that answers late, for
// tests/gui/serve-toolbar-slow-icons-browser.py (register 948).
//
// Usage:  node scripts/toolbar-icons-drive.js <url> <result.json>
// One browser per case. The page's own socket is used; what is changed is
// when the answers to its icon asks reach the page:
//   late     each one LATE_MS after it came
//   silent   the first answer for every icon never does
// Read as the bars are drawn and at the end: the buttons with an icon, with
// their text and blank, and how often each icon was asked for. The page itself
// notes the most texts it showed and when: a busy browser answers a question
// from here seconds late, with the icons in by then.
const puppeteer = require(process.env.PUPPETEER_PATH || 'puppeteer-core');
const fs = require('fs');
const oneScene = require('./browser-capture');

const sleep = ms => new Promise(r => setTimeout(r, ms));
const VIEWPORT = {width: 1280, height: 800};
// Well past the ten seconds a button waits for its icon, as the page can be busy
// for some seconds as it starts, and short of the 30 an ask waits for its answer
const LATE_MS = 20000;

// Before the page's own scripts: the asks are seen as the page sends them,
// and this listener is the first one the answers meet.
const HOLD = (mode, lateMs) => {
  const icon = {};     // ask id -> what it asks for
  window.__fcAsked = {};
  window.__fcTexts = {most: 0, ms: null};
  let drawn = 0;
  setInterval(() => {
    if (!document.querySelector('.fc-tb-btn'))
      return;
    drawn = drawn || performance.now();
    const texts = document.querySelectorAll('.fc-tb-btn .fc-tb-text').length;
    if (texts > window.__fcTexts.most)
      window.__fcTexts = {most: texts, ms: Math.round(performance.now() - drawn)};
  }, 100);
  let send = null;
  Object.defineProperty(window, 'fcviewerControlSend', {
    configurable: true,
    get: () => send && (json => {
      const ask = JSON.parse(json);
      if (/^widgets\.(icon|image)$/.test(ask.op)) {
        const what = ask.op + ' ' + ask.name;
        icon[ask.id] = {what: what, first: !window.__fcAsked[what]};
        window.__fcAsked[what] = (window.__fcAsked[what] || 0) + 1;
      }
      return send(json);
    }),
    set: f => { send = f; },
  });
  window.addEventListener('fc:control', e => {
    const d = typeof e.detail === 'string' ? JSON.parse(e.detail) : e.detail;
    const ask = d && icon[d.id];
    if (!ask || e.__late)
      return;
    if (mode === 'silent' && !ask.first)
      return;
    e.stopImmediatePropagation();
    if (mode === 'silent')
      return;
    const again = new CustomEvent('fc:control', {detail: e.detail});
    again.__late = true;
    setTimeout(() => window.dispatchEvent(again), lateMs);
  }, true);
};

const READ = () => {
  const all = Array.from(document.querySelectorAll('.fc-tb-btn'));
  return {buttons: all.length,
          icons: all.filter(b => b.querySelector('img.fc-tb-icon')).length,
          texts: all.filter(b => b.querySelector('.fc-tb-text')).length,
          blank: all.filter(b => b.querySelector('.fc-tb-blank')).length,
          mostTexts: window.__fcTexts.most, textsMs: window.__fcTexts.ms,
          asks: Math.max(0, ...Object.values(window.__fcAsked))};
};

(async () => {
  const [url, file] = process.argv.slice(2);
  const out = {};
  try {
    for (const [mode, whole] of [['late', 40000], ['silent', 75000]]) {
      const browser = await puppeteer.launch({
        executablePath: process.env.CHROME, headless: true, protocolTimeout: 240000,
        args: ['--no-sandbox', '--enable-unsafe-swiftshader',
               '--use-angle=swiftshader', oneScene.windowArg(VIEWPORT)],
      });
      try {
        const page = (await browser.pages())[0] || await browser.newPage();
        await oneScene.setViewport(page, VIEWPORT);
        await page.evaluateOnNewDocument(HOLD, mode, LATE_MS);
        await page.goto(url, {waitUntil: 'domcontentloaded'});
        await page.waitForFunction(
            () => document.querySelectorAll('.fc-tb-btn').length > 0, {timeout: 60000});
        const from = Date.now();
        const read = out[mode] = {first: await page.evaluate(READ)};
        do {
          await sleep(500);
          read.end = await page.evaluate(READ);
          read.ms = Date.now() - from;
        } while (read.end.icons < 0.8 * read.end.buttons && read.ms < whole);
      }
      finally { await browser.close(); }
      console.log(mode + ' ' + JSON.stringify(out[mode]));
    }
  }
  catch (e) { out.error = String(e && e.stack || e); }
  fs.writeFileSync(file, JSON.stringify(out, null, 1));
  process.exit(out.error ? 1 : 0);
})();
