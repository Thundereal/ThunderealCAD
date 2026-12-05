// Drive one real browser viewer through clicks on datums drawn through a
// solid (tests/gui/serve-datum-pick-through-browser.py).
//
// The test serves the document and sets it up for one leg; this opens the
// viewer, lets it settle, finds each target on the canvas by its colour (the
// test gives every datum a colour of its own), clicks it, and records two
// answers per click: the browser's own selection (the 'fc:selection' event,
// what the viewer picked and paints) and the host's (the 'selection' push,
// relayed as an 'fc:control' event: what the host picked and what the
// user's next command acts on). A click on empty canvas between targets
// clears both.
//
// Usage:  node scripts/pickthrough-drive.js <url> <settle_ms> <spec.json> <result.json>
// spec: {"aims": [{"name", "colour", "kind": "point"|"points"|"line",
//                  "near": [x, y] (a line: the pixel of it nearest this
//                  point at "from" px or more from it), "from", "dx", "dy"}],
//        "at": [{"name", "x", "y"}]}   (fixed pixels, from an earlier leg)
// The result: the colours found, each aim's pixel, and the two answers.
//
// PUPPETEER_PATH names a puppeteer-core install, CHROME the browser, and
// CHROME_LIBS is prepended to its LD_LIBRARY_PATH, as scripts/request-drive.js.
const ppPath = process.env.PUPPETEER_PATH || 'puppeteer-core';
const puppeteer = require(ppPath);
const fs = require('fs');

const sleep = ms => new Promise(r => setTimeout(r, ms));

const HELPERS = () => {
  window.__fcSel = [];
  window.addEventListener('fc:selection',
                          e => window.__fcSel.push(e.detail || []));
  window.__fcHost = [];
  window.addEventListener('fc:control', e => {
    const d = e.detail;
    if (d && d.cmd === 'selection')
      window.__fcHost.push(d.items || []);
  });
  window.__fcRect = () => {
    const c = document.getElementById('canvas');
    const r = c.getBoundingClientRect();
    return {x: r.left, y: r.top, w: r.width, h: r.height};
  };
  window.__fcMouse = (type, x, y, buttons, button) => {
    const c = document.getElementById('canvas');
    const target = type === 'mousedown' ? c : document;
    target.dispatchEvent(new MouseEvent(type, {
      bubbles: true, cancelable: true, view: window,
      clientX: x, clientY: y, buttons: buttons, button: button || 0}));
  };
  window.__fcClick = (x, y) => {
    window.__fcMouse('mousemove', x, y, 0, 0);
    window.__fcMouse('mousedown', x, y, 1, 0);
    window.__fcMouse('mouseup', x, y, 0, 0);
  };
  // The pixels of each colour class, by hue: saturated and bright enough
  // that a shaded grey face or the background is none of them.
  window.__fcFind = async (b64) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + b64;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.width;
    c.height = img.height;
    const g = c.getContext('2d', {willReadFrequently: true});
    g.drawImage(img, 0, 0);
    const s = g.getImageData(0, 0, c.width, c.height);
    // A datum's copy drawn through a face is blended with it, pale: the
    // hues are far apart and the saturation asked for is low. The face
    // and the background are bluish (about 240), which no class takes.
    const classes = {red: [345, 15], yellow: [50, 68], green: [100, 135],
                     spring: [140, 165], cyan: [170, 200], magenta: [280, 320]};
    const out = {};
    for (const k in classes)
      out[k] = [];
    for (let i = 0, p = 0; i < s.data.length; i += 4, ++p) {
      // Not the navigation cube's corner or the axis cross's: their red
      // and green are the viewer's, not a datum's
      const x = p % s.width, y = Math.floor(p / s.width);
      if ((x > s.width - 200 && y < 200) || (x < 160 && y > s.height - 160))
        continue;
      const r = s.data[i], gg = s.data[i + 1], b = s.data[i + 2];
      const mx = Math.max(r, gg, b), mn = Math.min(r, gg, b);
      if (mx < 100 || (mx - mn) < 0.2 * mx)
        continue;
      let h;
      if (mx === r)
        h = 60 * (((gg - b) / (mx - mn)) % 6);
      else if (mx === gg)
        h = 60 * ((b - r) / (mx - mn) + 2);
      else
        h = 60 * ((r - gg) / (mx - mn) + 4);
      if (h < 0)
        h += 360;
      for (const k in classes) {
        const [lo, hi] = classes[k];
        if (lo > hi ? (h >= lo || h <= hi) : (h >= lo && h <= hi)) {
          out[k].push([p % s.width, Math.floor(p / s.width)]);
          break;
        }
      }
    }
    return {w: s.width, h: s.height, pixels: out};
  };
};

// Connected groups of pixels (8-neighbours), largest first
function clusters(pixels) {
  const key = (x, y) => x + ',' + y;
  const left = new Map(pixels.map(p => [key(p[0], p[1]), p]));
  const groups = [];
  for (const p of pixels) {
    if (!left.has(key(p[0], p[1])))
      continue;
    const group = [];
    const stack = [p];
    left.delete(key(p[0], p[1]));
    while (stack.length) {
      const [x, y] = stack.pop();
      group.push([x, y]);
      for (let dx = -1; dx <= 1; ++dx)
        for (let dy = -1; dy <= 1; ++dy) {
          const k = key(x + dx, y + dy);
          if (left.has(k)) {
            stack.push(left.get(k));
            left.delete(k);
          }
        }
    }
    groups.push(group);
  }
  return groups.sort((a, b) => b.length - a.length);
}

function centroid(group) {
  let x = 0, y = 0;
  for (const p of group) {
    x += p[0];
    y += p[1];
  }
  return [x / group.length, y / group.length];
}

function nearest(group, to, from) {
  let best = null, bestd = 1e30;
  for (const p of group) {
    const d = Math.hypot(p[0] - to[0], p[1] - to[1]);
    const off = from ? Math.abs(d - from) : d;
    if (off < bestd) {
      bestd = off;
      best = p;
    }
  }
  return best;
}

// The canvas pixels to click for one aim, in canvas coordinates
function aimAt(aim, found) {
  const px = found.pixels[aim.colour] || [];
  const groups = clusters(px).filter(g => g.length >= 2);
  if (!groups.length)
    return [];
  const dx = aim.dx || 0, dy = aim.dy || 0;
  if (aim.kind === 'points') {
    return groups.map((g, i) => {
      const p = nearest(g, centroid(g));
      return {name: aim.name + '#' + i, x: p[0] + dx, y: p[1] + dy, n: g.length};
    });
  }
  if (aim.kind === 'line') {
    // A dashed line is many groups: all its pixels together
    const all = [].concat(...groups);
    const at = aim.near || centroid(all);
    const p = nearest(all, at, aim.from || 0);
    return [{name: aim.name, x: p[0] + dx, y: p[1] + dy, n: all.length}];
  }
  // the largest, or the one furthest right or left ("which")
  const side = aim.which === 'right' ? 1 : aim.which === 'left' ? -1 : 0;
  const g = side
    ? groups.reduce((a, b) => side * centroid(b)[0] > side * centroid(a)[0] ? b : a)
    : groups[0];
  const p = nearest(g, centroid(g));
  return [{name: aim.name, x: p[0] + dx, y: p[1] + dy, n: g.length}];
}

(async () => {
  const [url, settleArg, specPath, resultPath] = process.argv.slice(2);
  const settleMs = parseInt(settleArg || '12000', 10);
  const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
  const out = {aims: [], picks: []};
  const env = Object.assign({}, process.env);
  if (process.env.CHROME_LIBS)
    env.LD_LIBRARY_PATH = process.env.CHROME_LIBS
      + (env.LD_LIBRARY_PATH ? ':' + env.LD_LIBRARY_PATH : '');
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME,
    headless: true,
    protocolTimeout: 240000,
    args: ['--no-sandbox', '--enable-unsafe-swiftshader',
           '--use-angle=swiftshader', '--window-size=900,760',
           '--disable-background-timer-throttling',
           '--disable-backgrounding-occluded-windows',
           '--disable-renderer-backgrounding'],
    env,
  });
  try {
    const page = (await browser.pages())[0] || await browser.newPage();
    page.setDefaultTimeout(60000);
    await page.setViewport({width: 900, height: 760});
    page.on('pageerror', e => console.log('ERROR: ' + e.message));
    await page.goto(url, {waitUntil: 'domcontentloaded'});
    await page.evaluate(HELPERS);
    await sleep(settleMs);
    const rect = await page.evaluate(() => window.__fcRect());
    const corner = {x: Math.round(rect.x + 8), y: Math.round(rect.y + 8)};
    // A click on empty canvas states the camera (a pick needs one)
    await page.evaluate(p => window.__fcClick(p.x, p.y), corner);
    await sleep(2500);
    // The canvas alone: the page's own panels and buttons over it have
    // colours of their own, and are hidden for the picture
    const hide = await page.addStyleTag({content:
      'body * { visibility: hidden !important; } ' +
      '#canvas { visibility: visible !important; }'});
    await sleep(500);
    const b64 = await page.screenshot({
      encoding: 'base64',
      clip: {x: Math.round(rect.x), y: Math.round(rect.y),
             width: Math.round(rect.w), height: Math.round(rect.h)}});
    await hide.evaluate(n => n.remove());
    fs.writeFileSync(resultPath.replace(/\.json$/, '') + '.png', Buffer.from(b64, 'base64'));
    const found = await page.evaluate(d => window.__fcFind(d), b64);
    out.found = {};
    for (const k in found.pixels)
      out.found[k] = found.pixels[k].length;
    for (const aim of spec.aims || []) {
      if (aim.nearAim) {
        const ref = out.aims.find(a => a.name === aim.nearAim);
        if (ref)
          aim.near = [ref.x, ref.y];
      }
      const got = aimAt(aim, found);
      if (!got.length)
        out.aims.push({name: aim.name, missing: aim.colour});
      out.aims.push(...got);
    }
    for (const a of spec.at || [])
      out.aims.push({name: a.name, x: a.x, y: a.y, fixed: true});
    for (const a of out.aims) {
      if (a.missing)
        continue;
      const n0 = await page.evaluate(() => [window.__fcSel.length,
                                            window.__fcHost.length]);
      await page.evaluate((x, y) => window.__fcClick(x, y),
                          Math.round(rect.x + a.x), Math.round(rect.y + a.y));
      await sleep(3000);
      const got = await page.evaluate(n => ({
        local: window.__fcSel.slice(n[0]),
        host: window.__fcHost.slice(n[1])}), n0);
      out.picks.push({name: a.name, x: a.x, y: a.y,
                      local: got.local.length ? got.local[got.local.length - 1] : null,
                      host: got.host.length ? got.host[got.host.length - 1] : null});
      await page.evaluate(p => window.__fcClick(p.x, p.y), corner);
      await sleep(2000);
    }
  }
  catch (e) {
    out.error = (e && e.stack) || String(e);
    console.error(out.error);
  }
  finally {
    try { await browser.close(); } catch (e) { /* best effort */ }
  }
  try {
    fs.writeFileSync(resultPath, JSON.stringify(out, null, 1));
  }
  catch (e) {
    console.error('result file:', e.message);
  }
  process.exit(out.error ? 1 : 0);
})();
