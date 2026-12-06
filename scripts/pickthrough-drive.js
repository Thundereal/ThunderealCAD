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
// What it claims nothing on, rather than guess:
//  - a frame that is not one scene. The screenshot, the canvas, its buffer,
//    the GL drawing buffer and what the renderer itself drew at
//    (window.fcviewerOverlays(), the renderer's own record of the frame)
//    must all agree in size, the viewport must be the whole canvas, and the
//    record must not change while the picture is taken. Otherwise the
//    result says "notOneScene" with every size, and nothing is searched or
//    clicked: a canvas whose buffer the renderer was not told about can
//    show the top of the scene again further down, navigation cube and
//    all, and every colour in that band would be a false target.
//  - a colour outside the scene. The search covers the viewport only, and
//    skips every corner overlay the renderer drew that frame (the
//    navigation cube, its buttons, the axis cross) by the rect it drew it
//    in -- their red and green are the viewer's, not a datum's.
//  - an aim that is not one mark. A "point" aim must find exactly "count"
//    groups of its colour (1 unless the spec says), or it is "ambiguous",
//    every group named, and not clicked.
//
// Usage:  node scripts/pickthrough-drive.js <url> <settle_ms> <spec.json> <result.json>
// spec: {"aims": [{"name", "colour", "kind": "point"|"points"|"line",
//                  "near": [x, y] (a line: the pixel of it nearest this
//                  point at "from" px or more from it), "from", "dx", "dy",
//                  "count" (a point: the groups expected, default 1),
//                  "which": "left"|"right" (of those, the one to click)}],
//        "at": [{"name", "x", "y"}]}   (fixed pixels, from an earlier leg)
// The result: the frame's sizes ("scene"), the colours found, each aim's
// pixel (or "missing" / "ambiguous"), and the two answers.
//
// PUPPETEER_PATH names a puppeteer-core install, CHROME the browser, and
// CHROME_LIBS is prepended to its LD_LIBRARY_PATH, as scripts/request-drive.js.
const ppPath = process.env.PUPPETEER_PATH || 'puppeteer-core';
const puppeteer = require(ppPath);
const fs = require('fs');
const oneScene = require('./browser-capture');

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
  // The frame's sizes, every one that has to agree for a screenshot to be
  // one scene: the canvas's CSS box, its buffer, the GL drawing buffer, the
  // page's pixel ratio, and the viewer's own record (fcviewerOverlays: what
  // the renderer drew the last frame at, and its chrome rects).
  window.__fcGeometry = () => {
    const c = document.getElementById('canvas');
    const r = c.getBoundingClientRect();
    const gl = c.getContext('webgl2') || c.getContext('webgl');
    return {
      css: [r.width, r.height],
      buffer: [c.width, c.height],
      drawing: gl ? [gl.drawingBufferWidth, gl.drawingBufferHeight] : null,
      dpr: window.devicePixelRatio,
      inner: [window.innerWidth, window.innerHeight],
      viewer: window.fcviewerOverlays ? window.fcviewerOverlays() : null};
  };
  // The pixels of each colour class, by hue: saturated and bright enough
  // that a shaded grey face or the background is none of them. "keep" says
  // which screenshot pixels are the scene: inside the viewport and outside
  // every corner overlay's rect, both in canvas buffer pixels.
  window.__fcFind = async (b64, keep) => {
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
    const sx = keep.scale[0], sy = keep.scale[1];
    const vp = keep.viewport;
    let outside = 0;
    for (let i = 0, p = 0; i < s.data.length; i += 4, ++p) {
      // Only the scene: inside the viewport, and not under the navigation
      // cube, its buttons or the axis cross -- their red and green are the
      // viewer's, not a datum's -- by the rects the renderer drew them in
      const x = p % s.width, y = Math.floor(p / s.width);
      const bx = (x + 0.5) * sx, by = (y + 0.5) * sy;
      if (bx < vp[0] || by < vp[1] || bx >= vp[0] + vp[2] || by >= vp[1] + vp[3]) {
        ++outside;
        continue;
      }
      let chrome = false;
      for (const o of keep.overlays) {
        const q = o.rect;
        if (bx >= q[0] && by >= q[1] && bx < q[0] + q[2] && by < q[1] + q[3]) {
          chrome = true;
          break;
        }
      }
      if (chrome) {
        ++outside;
        continue;
      }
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
    return {w: s.width, h: s.height, outside: outside, pixels: out};
  };
};

// Whether a screenshot of w x h is one scene, by every size that has to
// agree (geo: __fcGeometry before the screenshot, geo2 after it). The
// problems, each naming its sizes; none when it is.
function sceneProblems(w, h, geo, geo2) {
  const p = [];
  const same = (a, b) => !!a && !!b && a[0] === b[0] && a[1] === b[1];
  const css = [Math.round(geo.css[0]), Math.round(geo.css[1])];
  const want = [Math.round(geo.css[0] * geo.dpr), Math.round(geo.css[1] * geo.dpr)];
  if (w !== css[0] || h !== css[1])
    p.push('the screenshot is ' + w + 'x' + h + ', the canvas ' + css.join('x') + ' CSS px');
  if (!same(geo.buffer, want))
    p.push('the canvas buffer is ' + geo.buffer.join('x') + ', its CSS size at DPR '
           + geo.dpr + ' is ' + want.join('x'));
  if (!same(geo.drawing, geo.buffer))
    p.push('the GL drawing buffer is ' + (geo.drawing ? geo.drawing.join('x') : 'none')
           + ', the canvas buffer ' + geo.buffer.join('x'));
  const v = geo.viewer;
  if (!v || !v.valid) {
    p.push('the viewer has no record of a frame (fcviewerOverlays '
           + (v ? 'valid false' : 'missing') + ')');
    return p;
  }
  if (!same(v.canvas, geo.buffer))
    p.push('the viewer believes the canvas is ' + v.canvas.join('x') + ', it is '
           + geo.buffer.join('x'));
  if (!same(v.target, geo.buffer))
    p.push('the renderer drew the scene at ' + v.target.join('x') + ', the canvas is '
           + geo.buffer.join('x'));
  if (!same(v.output, geo.buffer))
    p.push('the renderer\'s backbuffer was reset to ' + v.output.join('x')
           + ', the canvas is ' + geo.buffer.join('x'));
  if (v.viewport[0] !== 0 || v.viewport[1] !== 0
      || v.viewport[2] !== geo.buffer[0] || v.viewport[3] !== geo.buffer[1])
    p.push('the viewport is ' + v.viewport.join(',') + ', not the whole canvas '
           + geo.buffer.join('x'));
  if (v.dropped)
    p.push(v.dropped + ' corner overlays past the record\'s room');
  const v2 = geo2 && geo2.viewer;
  if (!v2 || !v2.valid || !same(v2.target, v.target) || !same(v2.output, v.output)
      || JSON.stringify(v2.overlays) !== JSON.stringify(v.overlays)
      || !same(geo2.buffer, geo.buffer))
    p.push('the frame changed while the picture was taken: before '
           + JSON.stringify(v) + ', after ' + JSON.stringify(v2));
  return p;
}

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
  // A point is exactly as many marks as the spec expects, or it is not
  // clicked: which one would be is a guess, and a pick on a guess passes
  // or fails for the wrong reason
  const want = aim.count || 1;
  if (groups.length !== want) {
    const single = clusters(px).length - groups.length;
    return [{name: aim.name, ambiguous: aim.colour, want: want,
             groups: groups.map(g => {
               const c = centroid(g);
               return {n: g.length, at: [Math.round(c[0]), Math.round(c[1])]};
             }),
             singlePixels: single}];
  }
  // the one, or of two the one further right or left ("which")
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
           '--use-angle=swiftshader', oneScene.windowArg({width: 900, height: 760}),
           '--disable-background-timer-throttling',
           '--disable-backgrounding-occluded-windows',
           '--disable-renderer-backgrounding'],
    env,
  });
  try {
    const page = (await browser.pages())[0] || await browser.newPage();
    page.setDefaultTimeout(60000);
    await oneScene.setViewport(page, {width: 900, height: 760});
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
    const geo = await page.evaluate(() => window.__fcGeometry());
    const b64 = await oneScene.screenshot(page, {
      encoding: 'base64',
      clip: {x: Math.round(rect.x), y: Math.round(rect.y),
             width: Math.round(rect.w), height: Math.round(rect.h)}});
    const geo2 = await page.evaluate(() => window.__fcGeometry());
    await hide.evaluate(n => n.remove());
    fs.writeFileSync(resultPath.replace(/\.json$/, '') + '.png', Buffer.from(b64, 'base64'));
    const size = await page.evaluate(async d => {
      const img = new Image();
      img.src = 'data:image/png;base64,' + d;
      await img.decode();
      return [img.width, img.height];
    }, b64);
    out.scene = {screenshot: size, css: geo.css, buffer: geo.buffer, drawing: geo.drawing,
                 dpr: geo.dpr, inner: geo.inner, viewer: geo.viewer};
    const problems = sceneProblems(size[0], size[1], geo, geo2);
    if (problems.length) {
      // Not one scene: nothing in it is a target, and no click on it says
      // anything about picking
      out.notOneScene = problems;
      throw null;
    }
    const v = geo.viewer;
    const keep = {scale: [geo.buffer[0] / size[0], geo.buffer[1] / size[1]],
                  viewport: v.viewport, overlays: v.overlays};
    const found = await page.evaluate((d, k) => window.__fcFind(d, k), b64, keep);
    out.found = {};
    for (const k in found.pixels)
      out.found[k] = found.pixels[k].length;
    out.outsideScene = found.outside;
    for (const aim of spec.aims || []) {
      if (aim.nearAim) {
        const ref = out.aims.find(a => a.name === aim.nearAim);
        if (ref && ref.x !== undefined)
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
      if (a.missing || a.ambiguous)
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
    // null: the frame was refused (out.notOneScene), not an error
    if (e !== null) {
      out.error = (e && e.stack) || String(e);
      console.error(out.error);
    }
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
