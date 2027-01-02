// SPDX-License-Identifier: LGPL-2.1-or-later
// Opens the served scene with the requests for its parts breaking on the
// way, for tests/gui/serve-broken-request-browser.py (register 916).
//
// Usage:  node scripts/broken-request-drive.js <url> <result.json>
// One page per case, each in a browser of its own so that nothing is kept
// from the one before:
//   whole    nothing is touched
//   twice    every request for parts breaks twice before it is let through
//   always   none is let through; then they are again, and the page reloads
//   absent   the server's answer is that it has none of them
// Per case: the pixels of the boxes, the indicator's text, how often each part
// was asked for, and of the first ones asked for again when each ask was and
// what had come in between (register 1731: one run in five, cause unknown).
const puppeteer = require(process.env.PUPPETEER_PATH || 'puppeteer-core');
const fs = require('fs');
const oneScene = require('./browser-capture');

const sleep = ms => new Promise(r => setTimeout(r, ms));
const VIEWPORT = {width: 900, height: 640};

const READ = async b64 => {
  const img = new Image();
  img.src = 'data:image/png;base64,' + b64;
  await img.decode();
  const c = document.createElement('canvas');
  c.width = img.width;
  c.height = img.height;
  const g = c.getContext('2d', {willReadFrequently: true});
  g.drawImage(img, 0, 0);
  const d = g.getImageData(0, 0, c.width, c.height).data;
  let boxes = 0;
  for (let i = 0; i < d.length; i += 4)
    boxes += d[i] > 110 && d[i] > 1.8 * d[i + 1] && d[i] > 1.8 * d[i + 2];
  const status = document.getElementById('status');
  return {boxes: boxes,
          status: status.style.display === 'none'
              ? '' : document.getElementById('statustext').textContent};
};

async function read(page) {
  return page.evaluate(READ, await oneScene.screenshot(page, {encoding: 'base64'}));
}

// The keys a request for parts names: its body's lines, or its query's
function keysOf(request) {
  if (request.method === 'POST')
    return (request.postData || '').split('\n').filter(k => k.length === 40);
  const key = new URL(request.url).searchParams.get('key');
  return key ? [key] : [];
}

// The server's own answer for parts it does not have (SceneServer, /blobs)
function noneOf(keys) {
  const head = Buffer.alloc(8);
  head.write('FCBB', 0, 'latin1');
  head.writeUInt32LE(keys.length, 4);
  return Buffer.concat([head].concat(keys.map(
      k => Buffer.concat([Buffer.from(k, 'latin1'), Buffer.from('ffffffff', 'hex')]))));
}

// Reads until `done` says so, for at most `ms`
async function until(page, ms, done) {
  const from = Date.now();
  for (;;) {
    const now = await read(page);
    now.ms = Date.now() - from;
    if (done(now) || now.ms > ms)
      return now;
    await sleep(250);
  }
}

async function open(url, mode) {
  const browser = await puppeteer.launch({
    executablePath: process.env.CHROME, headless: true,
    protocolTimeout: 240000,
    args: ['--no-sandbox', '--enable-unsafe-swiftshader',
           '--use-angle=swiftshader', oneScene.windowArg(VIEWPORT)],
  });
  const page = (await browser.pages())[0] || await browser.newPage();
  const state = {mode: mode, asked: {}, scenes: 0, log: [], trail: [], first: {}, again: []};
  const start = Date.now();
  // Everything that happens, in order, with its second
  const mark = text => state.trail.push(((Date.now() - start) / 1000).toFixed(2) + ' ' + text);
  page.on('console', m => {
    state.log.push(m.text().slice(0, 200));
    if (!/webgl/i.test(m.text()))
      mark(m.text().slice(0, 120));
  });
  await oneScene.setViewport(page, VIEWPORT);
  const cdp = await page.target().createCDPSession();
  // The scene messages, pushed on the socket or fetched: after each the viewer
  // asks once more for what the server did not have. Eight bytes of a version,
  // then 'FCSD', the lowest byte first
  cdp.on('Network.webSocketFrameReceived', e => {
    if (e.response.opcode === 2 && Buffer.from(e.response.payloadData.slice(0, 16), 'base64')
          .toString('latin1', 8, 12) === 'DSCF') {
      ++state.scenes;
      mark('a scene message');
    }
  });
  cdp.on('Network.responseReceived', e => {
    if (e.response.status === 200 && /\/scene\?/.test(e.response.url)) {
      ++state.scenes;
      mark('a scene fetched');
    }
  });
  await cdp.send('Network.enable');
  cdp.on('Fetch.requestPaused', async e => {
    const id = {requestId: e.requestId};
    try {
      const keys = e.request.method === 'OPTIONS' ? [] : keysOf(e.request);
      let most = 0;
      for (const k of keys)
        most = Math.max(most, state.asked[k] = (state.asked[k] || 0) + 1);
      if (keys.length)
        mark('asked for ' + keys.length + ' parts');
      for (const k of keys) {
        if (state.asked[k] === 1)
          state.first[k] = state.trail.length - 1;
        else if (state.again.length < 3)
          state.again.push({part: k, ask: state.asked[k],
                            since: state.trail.slice(state.first[k]).slice(-40)});
      }
      if (keys.length && (state.mode === 'always' || (state.mode === 'twice' && most <= 2)))
        await cdp.send('Fetch.failRequest', {...id, errorReason: 'ConnectionReset'});
      else if (keys.length && state.mode === 'absent')
        await cdp.send('Fetch.fulfillRequest', {...id,
          responseCode: e.request.method === 'POST' ? 200 : 404,
          responseHeaders: [{name: 'Access-Control-Allow-Origin', value: '*'}],
          body: noneOf(keys).toString('base64')});
      else
        await cdp.send('Fetch.continueRequest', id);
    }
    catch (error) { state.log.push('driver: ' + error.message); }
  });
  await cdp.send('Fetch.enable', {patterns: [{urlPattern: '*/blob?*'},
                                             {urlPattern: '*/blobs*'}]});
  await page.goto(url, {waitUntil: 'domcontentloaded'});
  return {browser, page, state};
}

(async () => {
  const [url, file] = process.argv.slice(2);
  const out = {};
  const drawn = now => now.boxes > 2000;
  const most = state => Math.max(0, ...Object.values(state.asked));
  try {
    for (const mode of ['whole', 'twice', 'always', 'absent']) {
      const {browser, page, state} = await open(url, mode);
      try {
        const lost = now => /did not arrive/.test(now.status);
        await until(page, 40000, mode === 'always' ? lost
            : mode === 'absent' ? () => state.log.some(t => /unavailable/.test(t)) : drawn);
        // what comes after: a message that goes again, or more requests
        await sleep(mode === 'absent' ? 12000 : 3000);
        const now = out[mode] = await read(page);
        now.asks = most(state);
        now.parts = Object.keys(state.asked).length;
        now.scenes = state.scenes;
        now.again = state.again;
        now.lost = state.log.filter(t => /unavailable/.test(t)).length;
        if (mode === 'always') {
          state.mode = 'whole';
          await page.reload({waitUntil: 'domcontentloaded'});
          out.reloaded = await until(page, 40000, drawn);
        }
        // the viewer's own lines apart from WebGL's, which come by the dozen
        now.log = state.log.filter(t => !/webgl/i.test(t)).slice(-24);
      }
      finally { await browser.close(); }
      console.log(mode + ' ' + JSON.stringify(out[mode]));
    }
  }
  catch (e) { out.error = String(e && e.stack || e); }
  fs.writeFileSync(file, JSON.stringify(out, null, 1));
  process.exit(out.error ? 1 : 0);
})();
