"""A request for a part of the model that breaks on the way is made again.

Register 916. A viewer asks for the meshes and materials of a scene with
requests of their own. One such request reset by the network was taken for the
server's answer that it has no such part: it was never asked for again, and the
object stayed away until the page was loaded anew, with nothing said.

Claims, on a scene of 60 boxes, the requests broken by the test's browser:
  - with every request breaking twice the boxes are drawn all the same, and
    nothing says that parts are missing;
  - where they always break the viewer gives up after a few tries and says so
    in the page; loaded anew, with the network back, it draws the boxes;
  - a part the server itself says it does not have is asked for no more than
    once for each scene message: with a new one the viewer tries again, on
    purpose (a Linux box had two of them in the row's time, and 2 asks).

Needs the built viewer (build/wasm/fcviewer.html; `cmake --build
build/wasm`), node, a puppeteer-core install named by PUPPETEER_PATH, and
a Chrome named by CHROME. Skips rather than fails when any is missing.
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

import FreeCAD
import FreeCADGui
from PySide import QtCore

from wsclient import free_port

# The platform's backend, as a user gets it: Direct3D 11 on Windows, Metal
# on macOS, OpenGL elsewhere (RenderParams::engineType, docs/Testing.md).
ENGINE = "Default"

clock = time.perf_counter

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
REPO = os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))))
WASM = os.path.join(REPO, "build", "wasm")
DRIVER = os.path.join(REPO, "scripts", "broken-request-drive.js")
DOC = "ServeBrokenRequest"
BOXES = 60
RUN_WAIT_S = 300

state = {"doc": None, "done": False, "run": None, "t0": clock()}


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
    note(("PASS " if cond else "FAIL ")
         + name + (" | " + str(detail) if detail else ""))
    return cond


def skip(why):
    note("SKIP " + why)
    finish()


class Run(threading.Thread):
    """The browsers, driven from off the GUI thread. The log goes to a file:
    node buffers stdout to a pipe."""

    def __init__(self, url):
        super().__init__(daemon=True)
        self.url = url
        self.error = None
        self.log_path = os.path.join(OUT, "drive.log")
        self.result_path = os.path.join(OUT, "drive-result.json")

    def run(self):
        try:
            env = dict(os.environ)
            env["LD_LIBRARY_PATH"] = (
                os.path.join(REPO, ".conda", "freecad", "lib")
                + os.pathsep + env.get("LD_LIBRARY_PATH", ""))
            with open(self.log_path, "w", encoding="utf-8") as log:
                proc = hiddenprocess.Popen(
                    ["node", DRIVER, self.url, self.result_path],
                    stdout=log, stderr=subprocess.STDOUT, env=env)
                proc.wait()
            if proc.returncode != 0:
                self.error = "node exited %d:\n%s" % (proc.returncode,
                                                      self.tail())
        except Exception:
            self.error = traceback.format_exc()

    def tail(self, lines=25):
        try:
            with open(self.log_path, encoding="utf-8") as f:
                return "".join(f.readlines()[-lines:])
        except OSError:
            return "(no driver log)"

    def result(self):
        try:
            with open(self.result_path, encoding="utf-8") as f:
                return jsonlib.load(f)
        except Exception:
            return {}


def serve_viewer():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler,
                                directory=WASM)
    handler.log_message = lambda *a, **k: None
    port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["httpd"] = server
    return port


def build():
    try:
        if not os.path.exists(os.path.join(WASM, "fcviewer.html")):
            skip("no built viewer at %s (cmake --build build/wasm)" % WASM)
            return
        stale = viewer_stale()
        if stale:
            note(stale)
            finish()
            return
        if not os.environ.get("PUPPETEER_PATH"):
            skip("PUPPETEER_PATH is unset (a puppeteer-core install)")
            return
        if not os.environ.get("CHROME"):
            skip("CHROME is unset (a Chrome executable)")
            return

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetInt(
            "RenderCache", 3)
        FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/View/Render").SetString(
                "Type", ENGINE)
        doc = FreeCAD.newDocument(DOC, hidden=True)
        state["doc"] = doc
        for n in range(BOXES):
            # each of its own size: a mesh, and so a request, of its own
            box = doc.addObject("Part::Box", "Box%d" % n)
            box.Length = box.Width = 8
            box.Height = 8 + 0.1 * n
            box.Placement.Base = FreeCAD.Vector(10 * (n % 10), 10 * (n // 10), 0)
        doc.recompute()
        for obj in doc.Objects:
            for name in ("ShapeColor", "LineColor", "PointColor"):
                setattr(obj.ViewObject, name, (1.0, 0.0, 0.0))

        port = free_port()
        if not check("the document is served headless",
                     FreeCADGui.serveDocument(doc, port), "port %d" % port):
            finish()
            return
        http_port = serve_viewer()
        note("viewer on %d, scene on %d" % (http_port, port))
        url = ("http://127.0.0.1:%d/fcviewer.html?scene=http://127.0.0.1:%d"
               % (http_port, port))
        state["run"] = Run(url)
        state["t0"] = clock()
        state["run"].start()
        QtCore.QTimer.singleShot(50, poll)
    except Exception:
        note("FAIL build:\n" + traceback.format_exc())
        finish()


def poll():
    run = state["run"]
    if run.is_alive():
        if clock() - state["t0"] > RUN_WAIT_S:
            check("the browsers finished", False,
                  "still running after %ds\n%s" % (RUN_WAIT_S, run.tail()))
            finish()
            return
        QtCore.QTimer.singleShot(100, poll)
        return
    QtCore.QTimer.singleShot(700, verify)


def verify():
    run = state["run"]
    out = run.result()
    try:
        if not check("the browsers ran without error", run.error is None and not out.get("error"),
                     run.error or out.get("error", "")):
            note(run.tail())
        whole, twice, always, absent, reloaded = (
            out.get(k) or {} for k in ("whole", "twice", "always", "absent", "reloaded"))
        for key in ("whole", "twice", "always", "absent", "reloaded"):
            note("INFO %s: %s" % (key, jsonlib.dumps(out.get(key))))
        full = whole.get("boxes", 0)
        check("the boxes are drawn", full > 2000 and whole.get("asks") == 1, full)
        check("with every request breaking twice they are drawn all the same",
              twice.get("boxes", 0) > 0.98 * full and twice.get("asks", 0) == 3,
              (twice.get("boxes"), full, twice.get("asks")))
        check("and nothing says that parts are missing",
              twice.get("status") == "" and twice.get("lost") == 0,
              (twice.get("status"), twice.get("lost")))
        check("where requests always break it gives up after a few tries",
              2 < always.get("asks", 0) < 10, always.get("asks"))
        check("and says so in the page", "did not arrive" in always.get("status", ""),
              always.get("status"))
        check("loaded anew, with the network back, the boxes are drawn",
              reloaded.get("boxes", 0) > 0.98 * full, (reloaded.get("boxes"), full))
        check("a part the server does not have is asked for once, for each scene message",
              1 <= absent.get("asks", 0) <= absent.get("scenes", 0) and absent.get("lost", 0) > 0,
              "asks %s, scene messages %s, answers without it %s"
              % (absent.get("asks"), absent.get("scenes"), absent.get("lost")))
    except Exception:
        note("ABORT verify:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        state["httpd"].shutdown()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


# Deferred: a script handed to FreeCAD runs before the event loop is up.
QtCore.QTimer.singleShot(1500, build)
