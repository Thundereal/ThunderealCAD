# SPDX-License-Identifier: LGPL-2.1-or-later
"""A page served to a browser has the same lines on every screen (1347).

The browser's viewer gives the page's renderer its canvas, zoom and pan in the
device's pixels, and gave it the screen's ratio besides, which it took for a
further scale: on a screen of 2x a line thinner than a pixel came out half as
dark, and the dashes counted in pixels half as long.

A page with a box and a hidden pocket, its hidden line under a pixel wide at
the fitted zoom, is served, and looked at in the WASM viewer twice, on a canvas
of 1200 by 900 device pixels each time: with one of them to the CSS pixel, and
with two. Claims:
  - both canvases have that size, and the page is drawn in both;
  - around the view, away from what the viewer lays over its canvas in CSS
    pixels, the two pictures are the same.

Needs what the other browser rows need (sketch-grid-browser.py): the built
viewer, node, PUPPETEER_PATH and CHROME; skips without.
"""
import functools
import http.server
import json as jsonlib
import os
import runpy
import subprocess
from freecad import hiddenprocess
import threading
import time
import traceback
from urllib.parse import quote

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui

import wsclient
from wsclient import free_port

TOKEN = "serve-page-lines-invite"
CLIENT = "serve-page-lines"
clock = time.perf_counter
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
WASM = os.path.join(REPO, "build", "wasm")
DRIVER = os.path.join(REPO, "scripts", "page-lines-drive.js")
SETTLE_MS = 9000
RUN_WAIT_S = 150
state = {"done": False, "run": None, "t0": clock()}


def viewer_stale():
    """The one FAIL line when the viewer in build/wasm was built from other
    sources than the tree's (scripts/wasm-viewer-source.py), else None"""
    path = os.path.join(REPO, "scripts", "wasm-viewer-source.py")
    return runpy.run_path(path)["stale"](WASM)


def note(msg):
    with open(RESULT, "a") as f:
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
        self.log_path = os.path.join(OUT, "drive.log")
        self.result_path = os.path.join(OUT, "drive-result.json")

    def run(self):
        try:
            env = dict(os.environ)
            env["LD_LIBRARY_PATH"] = os.pathsep.join(
                p for p in (env.get("CHROME_LIBS", ""),
                            os.path.join(REPO, ".conda", "freecad", "lib"),
                            env.get("LD_LIBRARY_PATH", "")) if p)
            env["PAGE_RESULT"] = self.result_path
            env["PAGE_SHOTS"] = OUT
            with open(self.log_path, "w", encoding="utf-8") as log:
                proc = hiddenprocess.Popen(["node", DRIVER, self.url, str(SETTLE_MS)],
                                           stdout=log, stderr=subprocess.STDOUT, env=env)
                proc.wait()
            if proc.returncode != 0:
                self.error = "node exited %d" % proc.returncode
        except Exception:
            self.error = traceback.format_exc()

    def result(self):
        try:
            with open(self.result_path, encoding="utf-8") as f:
                return jsonlib.load(f)
        except Exception:
            return {}


def serve_dir(path):
    """A directory over HTTP, in this process"""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=path)
    handler.log_message = lambda *a, **k: None
    port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.setdefault("httpd", []).append(server)
    return port


def drawing():
    """A page with one view: a box with a pocket behind its front, and its
    hidden lines"""
    import TechDrawGui  # noqa: F401  the view providers

    doc = FreeCAD.newDocument("PageLines")
    box = doc.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = 100, 40, 60
    pocket = doc.addObject("Part::Box", "Pocket")
    pocket.Length, pocket.Width, pocket.Height = 60, 30, 30
    pocket.Placement.Base = FreeCAD.Vector(20, 10, 15)
    part = doc.addObject("Part::Cut", "Part")
    part.Base, part.Tool = box, pocket
    doc.recompute()
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [part]
    view.Direction = FreeCAD.Vector(0, -1, 0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.HardHidden = True
    view.X, view.Y = 148.5, 105
    doc.recompute()
    return doc, page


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
        doc, page = drawing()
        FreeCADGui.getDocument(doc.Name).getObject(page.Name).show()
        QtCore.QTimer.singleShot(4000, lambda: serve(page))
    except Exception:
        note("ABORT build: " + traceback.format_exc().replace("\n", " | "))
        finish()


def serve(page):
    try:
        import TechDrawGui

        port = free_port()
        group = TechDrawGui.servePage(page, port)
        FreeCADGui.serveSetGrants(wsclient.invitation(TOKEN, CLIENT))
        url = ("http://127.0.0.1:%d/fcviewer.html?scene=http://127.0.0.1:%d&token=%s&client=%s"
               "&stream&doc=%s" % (serve_dir(WASM), port, TOKEN, CLIENT, quote(group, safe="")))
        note("INFO the page is served as %s" % group)
        state["run"] = Run(url)
        state["t0"] = clock()
        state["run"].start()
        QtCore.QTimer.singleShot(100, poll)
    except Exception:
        note("ABORT serve: " + traceback.format_exc().replace("\n", " | "))
        finish()


def poll():
    if state["run"].is_alive():
        if clock() - state["t0"] > RUN_WAIT_S:
            check("the browser run finished", False, "still running after %d s" % RUN_WAIT_S)
            finish()
            return
        QtCore.QTimer.singleShot(100, poll)
        return
    try:
        verify()
    except Exception:
        note("ABORT verify: " + traceback.format_exc().replace("\n", " | "))
    finish()


def shot(name):
    img = QtGui.QImage(os.path.join(OUT, name))
    return img.convertToFormat(QtGui.QImage.Format_RGB32)


def grey(img, x, y):
    return QtGui.qGray(img.pixel(x, y))


def verify():
    run = state["run"]
    got = run.result()
    if not check("the browser run finished", not run.error and "error" not in got,
                 run.error or got.get("error", "")):
        return
    check("both canvases have 1200 by 900 of the device's pixels, one and two a CSS pixel",
          [got["at%d" % r]["buffer"] + [got["at%d" % r]["ratio"]] for r in (1, 2)]
          == [[1200, 900, 1], [1200, 900, 2]], got)
    one, two = shot("page-1.png"), shot("page-2.png")
    if not check("... and so have the pictures", one.size() == two.size()
                 == QtCore.QSize(1200, 900), (one.size(), two.size())):
        return
    # around the view: 120 by 80 mm of the 297 by 210 of the sheet, which is
    # fitted into the canvas, in its middle
    w, h = 480, 320
    x0, y0 = (1200 - w) // 2, (900 - h) // 2
    ink = [0, 0]
    differ = worst = 0
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            a, b = grey(one, x, y), grey(two, x, y)
            ink[0] += a < 200
            ink[1] += b < 200
            differ += abs(a - b) > 24
            worst = max(worst, abs(a - b))
    check("the page's view is drawn in both", min(ink) > 1000, ink)
    check("around the view the two pictures are the same", differ <= 20,
          "%d of %d pixels differ by more than 24 of 255, the most by %d; pixels with ink %s"
          % (differ, w * h, worst, ink))


def finish():
    if state["done"]:
        return
    state["done"] = True
    for server in state.get("httpd", []):
        try:
            server.shutdown()
        except Exception:
            pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


# Deferred: a script handed to FreeCAD runs before the event loop is up.
QtCore.QTimer.singleShot(1500, build)
