// One scene per picture, for the browser drivers (scripts/*-drive.js).
//
// On macOS, Chrome's new headless gives a window's page area the window's
// height less its chrome (143 px measured on the mini, 2026-12-06). A driver
// that launched with --window-size equal to its viewport and then called
// page.setViewport() to that size got a page taller than the area that is
// really drawn, and page.screenshot() filled the overhang with a wrapped
// copy of the top: rows [617, 760) of a 900x760 picture were rows [0, 143),
// 0 of 128700 pixels differing. A mark in the top band showed twice; a
// mark in the bottom band was never seen. Windows and Linux give the page
// the whole window, so the same drivers were green there for that reason.
//
// Three things, and every driver that judges pixels takes all three:
//   windowArg(viewport)    the --window-size launch argument: the viewport
//                          plus MARGIN in both directions, so the window is
//                          never the page's own size;
//   setViewport(page, vp)  page.setViewport, then the page's inner size read
//                          back: it throws, naming both, if it is not vp;
//   screenshot(page, opts) page.screenshot as base64, the page's size checked
//                          again, and the picture refused -- it throws "the
//                          picture repeats its top (k rows)" -- when
//                          repeatsItsTop finds a band, before any caller
//                          reads a pixel of it.
'use strict';

// The one margin, in CSS px, between a viewport and the window holding it.
// Larger than any window chrome measured (143 px on macOS).
const MARGIN = 240;

// The narrowest band reported. A real overhang is a window's chrome high;
// a few equal rows at both edges happen in ordinary pictures.
const MIN_BAND = 24;

function windowArg(viewport) {
  return '--window-size=' + (viewport.width + MARGIN) + ','
      + (viewport.height + MARGIN);
}

async function innerSize(page) {
  return page.evaluate(() => [window.innerWidth, window.innerHeight]);
}

async function checkSize(page, viewport, when) {
  const [w, h] = await innerSize(page);
  if (w !== viewport.width || h !== viewport.height) {
    throw new Error('the page is ' + w + 'x' + h + ' ' + when + ', not the viewport asked for ('
                    + viewport.width + 'x' + viewport.height + ')');
  }
}

async function setViewport(page, viewport) {
  await page.setViewport(viewport);
  page.__fcViewport = Object.assign({}, viewport);
  await checkSize(page, viewport, 'after setViewport');
}

// rgba: a Uint8ClampedArray / Uint8Array of w*h*4 bytes, rows top down.
// Returns null, or {axis: 'rows' | 'columns', band: k} for the first band
// found: rows [h-k, h) equal rows [0, k) byte for byte (or the same for
// columns), with k at least MIN_BAND and the band's lines not all one line
// -- a featureless band cannot show a mark, and a plain or gradient
// background would match.
// Self-contained: it is also run inside the page (see screenshot()).
function repeatsItsTop(rgba, w, h, minBand) {
  const MIN = minBand || 24;
  const hashLine = (n, len, at) => {
    let x = 2166136261 >>> 0;
    for (let i = 0; i < len; ++i) {
      const o = at(n, i);
      x = Math.imul(x ^ rgba[o], 16777619) >>> 0;
      x = Math.imul(x ^ rgba[o + 1], 16777619) >>> 0;
      x = Math.imul(x ^ rgba[o + 2], 16777619) >>> 0;
      x = Math.imul(x ^ rgba[o + 3], 16777619) >>> 0;
    }
    return x;
  };
  const rowAt = (r, i) => (r * w + i) * 4;
  const colAt = (c, i) => (i * w + c) * 4;
  const scan = (axis, count, len, at) => {
    const hs = new Uint32Array(count);
    for (let n = 0; n < count; ++n)
      hs[n] = hashLine(n, len, at);
    for (let k = MIN; k <= count - MIN; ++k) {
      let same = true;
      for (let i = 0; i < k && same; ++i)
        same = hs[count - k + i] === hs[i];
      if (!same)
        continue;
      // A band whose lines are all one line holds no feature: a flat
      // background, or the columns of a top-to-bottom gradient, are equal
      // at both edges of any picture and show no mark.
      let featureless = true;
      for (let i = 1; i < k && featureless; ++i)
        featureless = hs[i] === hs[0];
      if (featureless)
        continue;
      // the hashes agree: the bytes must too
      for (let i = 0; i < k && same; ++i) {
        for (let j = 0; j < len && same; ++j) {
          const a = at(i, j), b = at(count - k + i, j);
          for (let c = 0; c < 4; ++c) {
            if (rgba[a + c] !== rgba[b + c]) { same = false; break; }
          }
        }
      }
      if (same)
        return {axis, band: k};
    }
    return null;
  };
  return scan('rows', h, w, rowAt) || scan('columns', w, h, colAt);
}

// page.screenshot, base64, refused if it is not one scene. opts as
// page.screenshot's (encoding is forced to base64; a path is still written,
// by puppeteer, before the check -- a refused picture is kept to look at).
// target: what is taken, the page by default or an element of it (a
// canvas); the page's size is checked and the picture decoded either way.
async function screenshot(page, opts, target) {
  const vp = page.__fcViewport;
  if (vp)
    await checkSize(page, vp, 'at the screenshot');
  const b64 = await (target || page).screenshot(
      Object.assign({}, opts || {}, {encoding: 'base64'}));
  const found = await page.evaluate(async (data, src, minBand) => {
    const img = new Image();
    img.src = 'data:image/png;base64,' + data;
    await img.decode();
    const c = document.createElement('canvas');
    c.width = img.naturalWidth;
    c.height = img.naturalHeight;
    const g = c.getContext('2d', {willReadFrequently: true});
    g.drawImage(img, 0, 0);
    const px = g.getImageData(0, 0, c.width, c.height).data;
    const fn = (0, eval)('(' + src + ')');
    return fn(px, c.width, c.height, minBand);
  }, b64, repeatsItsTop.toString(), MIN_BAND);
  if (found) {
    throw new Error('the picture repeats its top (' + found.band + ' ' + found.axis
                    + '): not one scene; the page is taller than what the window draws');
  }
  return b64;
}

module.exports = {MARGIN, MIN_BAND, windowArg, setViewport, screenshot, repeatsItsTop};
