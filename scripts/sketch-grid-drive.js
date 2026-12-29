// Drive the WASM viewer through a sketch's grid (register 474,
// docs/ShaderGrid.md sec 4.1 and 10): the grid crosses the wire as a spec
// (SceneDump 94) and each viewer draws it for its own camera.
//
// tests/gui/sketch-grid-browser.py serves a sketch -- a 100 mm square, its
// edited edges magenta -- with its grid solid red and opaque. Here the page
// asks for the sketch's edit, looks down on it, and reads its canvas at two
// zooms of its own, a grid level apart: the square's width in pixels gives
// the pixels per mm, the gap between red lines along a row the step drawn.
// The test works out the step the viewer's own camera asks for and
// compares. Then, in a second page, an old snapshot (SceneDump 93, written
// before grids crossed the wire) is loaded from a file and read the same
// way.
//
// Usage:  node scripts/sketch-grid-drive.js <url> <object> <settle_ms> [old_url]
// GRID_PHASES and GRID_RESULT name files (node buffers stdout to a pipe);
// GRID_SHOTS a directory each read canvas is written to.
const puppeteer = require(process.env.PUPPETEER_PATH || 'puppeteer-core');
const fs = require('fs');
const oneScene = require('./browser-capture');

const sleep = ms => new Promise(r => setTimeout(r, ms));

const phaseFile = process.env.GRID_PHASES;
function phase(name) {
  console.log('PHASE ' + name);
  if (phaseFile) {
    try { fs.appendFileSync(phaseFile, name + '\n'); }
    catch (e) { console.error('phase file:', e.message); }
  }
}

const HELPERS = () => {
  window.__fcRect = () => {
    const c = document.getElementById('canvas');
    const r = c.getBoundingClientRect();
    return {c, cx: r.left + r.width / 2, cy: r.top + r.height / 2,
            w: r.width, h: r.height};
  };
  // A notch of the wheel over the middle of the view, as a user's: a
  // dispatched event reaches exactly the code a real one would
  // (scripts/edit-drive.js says why it is not page.mouse)
  window.__fcWheel = (dy) => {
    const {c, cx, cy} = window.__fcRect();
    c.dispatchEvent(new WheelEvent('wheel', {
      bubbles: true, cancelable: true, view: window,
      clientX: cx, clientY: cy, deltaY: dy, deltaMode: 0}));
  };
  // The canvas read: the magenta square's extent along the middle row and
  // column, and the red grid's lines along rows away from the middle
  window.__fcGrid = async (b64) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + b64;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width;
    c.height = img.height;
    const g = c.getContext('2d', {willReadFrequently: true});
    g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, c.width, c.height).data;
    const W = c.width, H = c.height;
    const px = (x, y) => {
      const i = 4 * (y * W + x);
      return [d[i], d[i + 1], d[i + 2]];
    };
    const magenta = ([r, gr, b]) => r > 150 && b > 150 && gr < 0.5 * Math.min(r, b);
    // red over the background: antialiased lines blend
    const red = ([r, gr, b]) => r > 150 && r - Math.max(gr, b) > 80;
    const out = {width: W, height: H, red: 0, magenta: 0};
    let x0 = W, x1 = -1, y0 = H, y1 = -1;
    for (let y = 0; y < H; ++y) {
      for (let x = 0; x < W; ++x) {
        const p = px(x, y);
        if (magenta(p)) {
          ++out.magenta;
          x0 = Math.min(x0, x); x1 = Math.max(x1, x);
          y0 = Math.min(y0, y); y1 = Math.max(y1, y);
        }
        else if (red(p))
          ++out.red;
      }
    }
    out.square = x1 >= 0 ? {x0, x1, y0, y1} : null;
    // its width between the centres of its left and right edges, along its
    // middle row: the outer extent counts the lines' own width, which at a
    // square 80 px wide is several per cent
    if (out.square) {
      const y = Math.floor((y0 + y1) / 2);
      const runs = [];
      let run = -1;
      for (let x = 0; x <= W; ++x) {
        const m = x < W && magenta(px(x, y));
        if (m && run < 0) run = x;
        else if (!m && run >= 0) { runs.push((run + x - 1) / 2); run = -1; }
      }
      if (runs.length >= 2)
        out.square.width = runs[runs.length - 1] - runs[0];
      // red inside the square: a grid would cross it; the navigation
      // cube's red x axis, in its corner of the view, does not
      out.redInSquare = 0;
      for (let yy = y0; yy <= y1; ++yy)
        for (let xx = x0; xx <= x1; ++xx)
          out.redInSquare += red(px(xx, yy));
    }
    // A row that crosses the vertical lines without running along a
    // horizontal one: from a fifth of the way down, off the square's own
    // top and bottom edges, the first whose red covers less than half of it
    out.lines = [];
    for (let y = Math.floor(H * 0.2); y < Math.floor(H * 0.8); y += 3) {
      if (out.square && (Math.abs(y - out.square.y0) < 3 || Math.abs(y - out.square.y1) < 3))
        continue;
      const found = [];
      let run = -1, reds = 0;
      for (let x = 0; x < W; ++x) {
        const r = red(px(x, y));
        reds += r;
        if (r && run < 0) run = x;
        else if (!r && run >= 0) { found.push((run + x - 1) / 2); run = -1; }
      }
      if (reds < W / 2 && found.length >= 4) {
        out.row = y;
        out.lines = found;
        break;
      }
    }
    return out;
  };
};

async function read(page, label) {
  const r = await page.evaluate(() => {
    const b = document.getElementById('canvas').getBoundingClientRect();
    return {x: b.left, y: b.top, w: b.width, h: b.height};
  });
  const b64 = await oneScene.screenshot(page, {
    encoding: 'base64',
    clip: {x: Math.round(r.x), y: Math.round(r.y),
           width: Math.round(r.w), height: Math.round(r.h)},
  });
  if (process.env.GRID_SHOTS && label) {
    try {
      fs.writeFileSync(process.env.GRID_SHOTS + '/' + label + '.png',
                       Buffer.from(b64, 'base64'));
    }
    catch (e) { console.error('shot file:', e.message); }
  }
  return page.evaluate(d => window.__fcGrid(d), b64);
}

async function waitFor(page, fn, ms, arg) {
  const t0 = Date.now();
  while (Date.now() - t0 < ms) {
    try {
      if (await page.evaluate(fn, arg))
        return true;
    }
    catch (e) { /* the page between frames */ }
    await sleep(200);
  }
  return false;
}

async function openPage(browser, url, account) {
  const page = await browser.newPage();
  page.setDefaultTimeout(60000);
  await oneScene.setViewport(page, {width: 1100, height: 900});
  page.on('pageerror', e => {
    account.errors.push(String(e.message || e).slice(0, 200));
    console.log('  PAGEERROR: ' + (e.stack || e.message));
  });
  page.on('console', m => {
    const t = m.text();
    if (/scene update/i.test(t))
      ++account.updates;
    const d = /scene at (\d+) draws, (\d+) of them coarse/.exec(t);
    if (d) {
      account.draws = Math.max(account.draws, parseInt(d[1], 10));
      if (parseInt(d[2], 10) === 0)
        account.whole = Math.max(account.whole, parseInt(d[1], 10));
    }
    if (/scene update|scene at|edit mode|edit refused|refused|version|snapshot|grid/i.test(t))
      console.log('  page: ' + t.slice(0, 200));
  });
  await page.goto(url, {waitUntil: 'domcontentloaded', timeout: 60000});
  await page.evaluate(HELPERS);
  return page;
}

(async () => {
  const url = process.argv[2];
  const obj = process.argv[3] || 'Sketch';
  const settleMs = parseInt(process.argv[4] || '12000', 10);
  const oldUrl = process.argv[5] || '';
  if (!url) {
    console.error('usage: node sketch-grid-drive.js <url> [object] [settle_ms] [old_url]');
    process.exit(2);
  }
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME,
    headless: true,
    protocolTimeout: 180000,
    args: ['--no-sandbox', '--enable-unsafe-swiftshader',
           '--use-angle=swiftshader', oneScene.windowArg({width: 1100, height: 900}),
           '--disable-background-timer-throttling',
           '--disable-backgrounding-occluded-windows',
           '--disable-renderer-backgrounding'],
  });
  const out = {};
  try {
    const live = {updates: 0, draws: 0, whole: 0, errors: []};
    out.live = live;
    const page = await openPage(browser, url, live);
    await sleep(settleMs);
    out.view = await read(page, 'view');
    phase('settled');

    // 1. Into the sketch's edit, on the page's own ask; looking down on it,
    // the whole of it in the view
    out.editCall = await page.evaluate((o) => !!window.fcviewerEdit(o, 0, ''), obj);
    out.entered = await waitFor(page, (o) => window.fcviewerEditing === o, 20000, obj);
    await sleep(3000);
    await page.evaluate(() => { window.fcviewerNaviAction(5); });
    await sleep(800);
    await page.evaluate(() => { window.fcviewerNaviAction(3); });
    await sleep(3000);
    phase('entered');
    out.near = await read(page, 'near');

    // 2. Out by the wheel, the page's own camera alone, until the square is
    // under 110 px wide: some grid levels up from the fitted view (a step of
    // 5 mm at 3 to 7.5 px per mm, of 20 mm at 0.75 to 1.5)
    const before = live.updates;
    out.notches = 0;
    let far = null;
    for (let round = 0; round < 15; ++round) {
      for (let i = 0; i < 4; ++i) {
        await page.evaluate(() => window.__fcWheel(120));
        ++out.notches;
        await sleep(120);
      }
      await sleep(1200);
      far = await read(page, '');
      if (far.square && far.square.x1 - far.square.x0 < 110)
        break;
    }
    await sleep(2000);
    out.zoomUpdates = live.updates - before;
    out.far = await read(page, 'far');
    phase('zoomed');

    await page.evaluate(() => { window.fcviewerResetEdit(); });
    out.left = await waitFor(page, () => !window.fcviewerEditing, 20000);
    phase('left');

    // 3. An old snapshot, from a file
    if (oldUrl) {
      const old = {updates: 0, draws: 0, whole: 0, errors: []};
      out.old = old;
      const page2 = await openPage(browser, oldUrl, old);
      await sleep(settleMs);
      await page2.evaluate(() => { window.fcviewerNaviAction(5); });
      await sleep(800);
      await page2.evaluate(() => { window.fcviewerNaviAction(3); });
      await sleep(3000);
      out.oldRead = await read(page2, 'old');
      phase('old');
    }
  }
  catch (e) {
    out.error = String((e && e.stack) || e);
    console.log('drive failed: ' + out.error);
  }
  if (process.env.GRID_RESULT) {
    try { fs.writeFileSync(process.env.GRID_RESULT, JSON.stringify(out)); }
    catch (e) { console.error('result file:', e.message); }
  }
  console.log(JSON.stringify(out).slice(0, 2000));
  phase('done');
  await browser.close();
})();
