"""A cut part is filled where it is cut in a real browser's view (register 1305).

A cut face is no face of the scene: the viewer fills it itself, by the stencil,
and on Vulkan it did not for a while. This reads the page's own picture: two
like boxes side by side, one with a clipping plane through its middle, looked
at straight on the cut.

  - the one cut shows its fill there: hardly anything of its inside, and
    neither the ground;
  - with hatch lines over it: two colours, each a good part of it;
  - the whole one beside it shows its own colour, so the first is not that of
    a front face.

Needs the built viewer (build/wasm/fcviewer.html; `ninja -C build/wasm`),
node, a puppeteer-core install named by PUPPETEER_PATH, and a Chrome named
by CHROME. Skips rather than fails when any is missing.

  PUPPETEER_PATH=/path/to/node_modules/puppeteer-core \\
  CHROME=~/.cache/puppeteer/chrome/*/chrome-linux64/chrome \\
  scripts/gui-test.sh tests/gui/serve-cut-browser.py /tmp/cut-web --timeout 300
"""
import functools
import http.server
import math
import os
import runpy
import subprocess
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
from freecad import hiddenprocess
from PySide import QtCore, QtGui

from wsclient import free_port

clock = time.perf_counter

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WASM = os.path.join(REPO, "build", "wasm")
DRIVER = os.path.join(REPO, "scripts", "wasm-shot.js")
DOC = "ServeCutBrowser"
SHOT = os.path.join(OUT, "page.png")
RUN_WAIT_S = 200
# Pixels to a millimetre in the picture, 900 high, from 160 mm: the viewer looks
# with 45 degrees. A little out does nothing, the faces are read well inside
SCALE = 900 / (2 * 160 * math.tan(math.radians(22.5)))

state = {"done": False, "run": None, "t0": clock()}


def viewer_stale():
    """The one FAIL line when the viewer in build/wasm was built from other
    sources than the tree's (scripts/wasm-viewer-source.py), else None"""
    path = os.path.join(REPO, "scripts", "wasm-viewer-source.py")
    return runpy.run_path(path)["stale"](WASM)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def skip(why):
    note("SKIP " + why)
    finish()


class Run(threading.Thread):
    """The browser, driven from off the GUI thread"""

    def __init__(self, url):
        super().__init__(daemon=True)
        self.url = url
        self.error = None

    def run(self):
        try:
            env = dict(os.environ)
            env["LD_LIBRARY_PATH"] = (os.path.join(REPO, ".conda", "freecad", "lib")
                                      + os.pathsep + env.get("LD_LIBRARY_PATH", ""))
            log_path = os.path.join(OUT, "drive.log")
            with open(log_path, "w", encoding="utf-8") as log:
                proc = hiddenprocess.Popen(["node", DRIVER, self.url, SHOT], stdout=log,
                                           stderr=subprocess.STDOUT, env=env)
                proc.wait()
            if proc.returncode != 0:
                with open(log_path, encoding="utf-8") as f:
                    self.error = "node exited %d: %s" % (proc.returncode, f.read()[-800:])
        except Exception:
            self.error = traceback.format_exc()


def serve_viewer():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WASM)
    handler.log_message = lambda *a, **k: None
    port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["httpd"] = server
    return port


def build():
    try:
        if not os.path.exists(os.path.join(WASM, "fcviewer.html")):
            skip("no built viewer at %s (ninja -C build/wasm)" % WASM)
            return
        stale = viewer_stale()
        if stale:
            note(stale)
            finish()
            return
        for name, what in (("PUPPETEER_PATH", "a puppeteer-core install"),
                           ("CHROME", "a Chrome executable")):
            if not os.environ.get(name):
                skip("%s is unset (%s)" % (name, what))
                return
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetInt("RenderCache", 3)
        from pivy import coin

        doc = FreeCAD.newDocument(DOC, hidden=True)
        for name, x in (("Cut", 0), ("Whole", 60)):
            box = doc.addObject("Part::Box", name)
            box.Length, box.Width, box.Height = 40, 20, 10
            box.Placement.Base.x = x
            box.ViewObject.ShapeColor = (0.85, 0.1, 0.1)
        doc.recompute()
        # What is behind y = 8 stays: the page looks from the front
        clip = coin.SoClipPlane()
        clip.plane = coin.SbPlane(coin.SbVec3f(0, 1, 0), 8)
        doc.getObject("Cut").ViewObject.RootNode.insertChild(clip, 0)

        port = free_port()
        if not check("the document is served headless", FreeCADGui.serveDocument(doc, port),
                     "port %d" % port):
            finish()
            return
        # From the front, on the middle between the two
        url = ("http://127.0.0.1:%d/fcviewer.html?scene=http://127.0.0.1:%d&cam=%g,0,160,50,0,5,0,0"
               % (serve_viewer(), port, -0.5 * math.pi))
        state["run"] = Run(url)
        state["t0"] = clock()
        state["run"].start()
        QtCore.QTimer.singleShot(50, poll)
    except Exception:
        note("FAIL build: " + traceback.format_exc().replace("\n", " | "))
        finish()


def poll():
    if state["run"].is_alive():
        if clock() - state["t0"] > RUN_WAIT_S:
            check("the browser run finished", False, "still running after %ds" % RUN_WAIT_S)
            finish()
            return
        QtCore.QTimer.singleShot(50, poll)
        return
    QtCore.QTimer.singleShot(100, verify)


def patch(img, x):
    """The colours of the picture 12 mm to either side of \\a x, 3 up and down"""
    mid, high = img.width() / 2 + (x - 50) * SCALE, img.height() / 2
    out = []
    for i in range(int(mid - 12 * SCALE), int(mid + 12 * SCALE)):
        for j in range(int(high - 3 * SCALE), int(high + 3 * SCALE)):
            c = img.pixelColor(i, j)
            out.append((c.red(), c.green(), c.blue()))
    return out


def share(pixels, test):
    return round(sum(1 for p in pixels if test(p)) / len(pixels), 3)


def verify():
    try:
        run = state["run"]
        if not check("the browser ran without error", run.error is None, run.error):
            return
        img = QtGui.QImage(SHOT)
        cut, whole = patch(img, 20), patch(img, 80)
        c = img.pixelColor(img.width() // 2, img.height() // 2)
        ground = (c.red(), c.green(), c.blue())

        def red(p):
            return p[0] > p[1] + 40 and p[0] > p[2] + 40

        def is_ground(p):
            return max(abs(a - b) for a, b in zip(p, ground)) < 12

        check("the whole one shows its own colour", share(whole, red) > 0.95, share(whole, red))
        check("the cut one shows none of its inside", share(cut, red) < 0.05, share(cut, red))
        check("nor the ground", share(cut, is_ground) < 0.05, (share(cut, is_ground), ground))
        light = sorted(sum(p) for p in cut)
        low, high = light[len(light) // 20], light[-len(light) // 20]
        dark = share(cut, lambda p: sum(p) < (low + high) / 2)
        check("its fill is hatched: two colours", high - low > 60 and 0.1 < dark < 0.9,
              (low, high, dark))
    except Exception:
        note("FAIL verify: " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


# Deferred: a script handed to FreeCAD runs before the event loop is up.
QtCore.QTimer.singleShot(1500, build)
