// One browser page kept open for tests/gui/serve-measure-browser.py, which
// tells it on stdin what to do next, a line each, and reads the answers on
// stdout:
//
//   shot <file> <0|1>    a picture once the page stands still; with 1 only
//                        after a scene has arrived since the last picture
//   drag <x0> <y0> <x1> <y1>   the left button held from one to the other
//   quit
//
// Answers: "ready" when the page is up, then "ok ..." or "error ..." to each.
//
// Usage:  node scripts/measure-drive.js <url>
'use strict';
const puppeteer = require(process.env.PUPPETEER_PATH || 'puppeteer-core');
const fs = require('fs');
const oneScene = require('./browser-capture');

const VIEWPORT = {width: 1100, height: 900};
const sleep = ms => new Promise(r => setTimeout(r, ms));

(async () => {
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME || undefined,
    headless: 'new',
    args: ['--no-sandbox', '--enable-unsafe-swiftshader', '--use-angle=swiftshader',
           oneScene.windowArg(VIEWPORT)],
    env: Object.assign({}, process.env, {
      LD_LIBRARY_PATH: [process.env.CHROME_LIBS, process.env.LD_LIBRARY_PATH]
        .filter(Boolean).join(':')}),
  });
  try {
    const page = await browser.newPage();
    await oneScene.setViewport(page, VIEWPORT);
    let scenes = 0, seen = 0;
    page.on('console', m => {
      const text = m.text();
      if (text.indexOf('scene update') >= 0)
        ++scenes;
      console.error(text);
    });
    page.on('pageerror', e => console.error('PAGEERROR ' + (e.stack || e.message)));

    // The last of the pictures, half a second apart, that is like the one before
    const still = async fresh => {
      const end = Date.now() + 25000;
      let last = null;
      while (Date.now() < end) {
        await sleep(500);
        if (fresh && scenes === seen)
          continue;
        const now = await oneScene.screenshot(page);
        if (now === last) {
          seen = scenes;
          return now;
        }
        last = now;
      }
      throw new Error(fresh && scenes === seen ? 'no scene arrived'
                                               : 'the page does not stand still');
    };

    await page.goto(process.argv[2], {waitUntil: 'networkidle0', timeout: 60000});
    for (let i = 0; i < 120 && !scenes; ++i)
      await sleep(500);
    console.log(scenes ? 'ready' : 'error no scene arrived');

    for await (const line of require('readline').createInterface({input: process.stdin})) {
      const words = line.split(' ');
      try {
        if (words[0] === 'quit')
          break;
        if (words[0] === 'shot') {
          fs.writeFileSync(words[1], Buffer.from(await still(words[2] === '1'), 'base64'));
        }
        else if (words[0] === 'drag') {
          const [x0, y0, x1, y1] = words.slice(1).map(Number);
          await page.mouse.move(x0, y0);
          await page.mouse.down();
          for (let i = 1; i <= 10; ++i) {
            await page.mouse.move(x0 + (x1 - x0) * i / 10, y0 + (y1 - y0) * i / 10);
            await sleep(40);
          }
          await page.mouse.up();
        }
        console.log('ok');
      }
      catch (e) {
        console.log('error ' + String(e.message).split('\n')[0]);
      }
    }
  }
  finally {
    await browser.close();
  }
})().catch(e => {
  console.log('error ' + String(e.message).split('\n')[0]);
  process.exit(1);
});
