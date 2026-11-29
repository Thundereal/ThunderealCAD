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
// it points TEMP at the outdir) \ fcgt-<pid>, removed when node exits -- or,
// when node was killed and ran no exit handler, by the next node started.
// puppeteer removes its profile inside it on browser.close(). The browser is
// started with this process's environment, so it takes the folder too. The
// user's own profile is never involved: puppeteer always makes a fresh one.
'use strict';
const fs = require('fs');
const path = require('path');

/// Whether process `pid` is still running. Signal 0 delivers nothing: node
/// on Windows opens the process (OpenProcess) and reports ESRCH when there is
/// none by that id, EPERM when there is one it may not touch -- alive too. A
/// pid reused by an unrelated process reads as alive, which only leaves a
/// folder for a later sweep; it can never remove a folder in use.
function alive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  }
  catch (e) {
    return e.code === 'EPERM';
  }
}

const host = process.env.GT_HOST_TEMP;
if (host && process.platform === 'win32') {
  // A node that was killed -- the launcher's timeout ends the run hard --
  // runs no exit handler, and its folder stays. The next one removes every
  // folder of a process that is gone; a live one's (tests run in parallel)
  // is left alone, as is one a browser still holds a file in. Only entries
  // named exactly fcgt-<digits> are looked at: nothing else in the box's
  // temporary folder is ever touched.
  try {
    for (const name of fs.readdirSync(host)) {
      const m = /^fcgt-(\d+)$/.exec(name);
      if (m && Number(m[1]) !== process.pid && !alive(Number(m[1]))) {
        try {
          fs.rmSync(path.join(host, name), {recursive: true, force: true});
        }
        catch (e) {
        }
      }
    }
  }
  catch (e) {
  }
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
