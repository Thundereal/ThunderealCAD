// Preloaded into every node a Windows GUI test starts (scripts/gui-test.cmd
// puts it in NODE_OPTIONS): the browser drivers' temporary folder moved off
// the test's <outdir>\tmp to a short one of the box's own.
//
// Why: puppeteer makes its browser profile in the temporary folder, and the
// test's is <outdir>\tmp. Under a deep <outdir> the profile's IndexedDB files
// passed 260 characters, the store failed to open or never answered, and the
// browser viewer drew nothing for 30 s (Chrome for Testing 158, 2026-11-29).
// Every driver launches the browser its own way (28 of them call
// puppeteer.launch); the temporary folder is the one thing they share.
//
// The folder is GT_HOST_TEMP (the caller's TEMP, saved by gui-test.cmd before
// it points TEMP at the outdir) \ fcgt-<pid>, removed when node exits.
// puppeteer removes its profile inside it on browser.close(). The browser is
// started with this process's environment, so it takes the folder too. The
// user's own profile is never involved: puppeteer always makes a fresh one.
'use strict';
const fs = require('fs');
const path = require('path');

const host = process.env.GT_HOST_TEMP;
if (host && process.platform === 'win32') {
  const dir = path.join(host, 'fcgt-' + process.pid);
  try {
    fs.mkdirSync(dir, {recursive: true});
    process.env.TMP = dir;
    process.env.TEMP = dir;
    process.on('exit', () => {
      try {
        fs.rmSync(dir, {recursive: true, force: true});
      }
      catch (e) {
        // a browser still holding a file: the next run's folder is another
      }
    });
  }
  catch (e) {
    // the outdir's folder it is, then
  }
}
