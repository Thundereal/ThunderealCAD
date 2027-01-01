"""A sketch's grid in a browser: drawn for the page's own camera (register
474, docs/ShaderGrid.md sec 4.1 and 10).

The grid crosses the wire as a spec (SceneDump 94, chunk 28), not as lines
sized for the server's camera: the WASM viewer works out the level for its
own view, as the desktop's views each do. A sketch -- a 100 mm square, its
edited edges magenta -- is served with its grid solid red and opaque, and a
page in headless Chrome (scripts/sketch-grid-drive.js) asks for its edit,
looks down on it and reads its canvas at two zooms of its own, a grid level
apart: the square's width in pixels gives pixels per mm, the gap between red
lines along a row the step drawn. The step the page's camera asks for is the
Sketcher's rule (GridSize 10 x 10^(1 + floor(log10(view size / lines /
10))), lines = the view's larger side in pixels / 15): with the view size its
width in pixels over the pixels per mm, that is 10 x 10^(1 + floor(log10(15
/ ppm / 10))). Claims:

  - the page asked for the sketch's edit and is in it;
  - near (the square fitted): the square and the grid are drawn, and the
    step drawn is the page's camera's;
  - far (zoomed out by the page's wheel, a level up): the same, at the
    other step;
  - the page's zoom asks the server for nothing (INFO: the scene updates
    while it zoomed);
  - an old server's publish loads in the page: tests/gui/sketch-grid-v93.
    zip is what a server built before the grid crossed the wire (an
    integration build at cd59d96c61, SceneDump 93) gave a page for the same
    square, its lines magenta, not in edit -- GET /scene (the publish
    version, 8 bytes, then the snapshot: 1415 bytes) and GET /blob for
    each payload it names, one at a time or POST /blobs in batches (34 KB
    zipped). Answered here as that server
    would (the page tries a WebSocket, is refused, and polls): the square
    drawn, no page error, and no grid drawn for the page's camera -- the
    old format's materials have no grid, and none is read into them.
    Before the fix the page's parse of every publish failed: each chunk
    says its layout revision, and the reader took only its own.

Needs the built viewer (build/wasm/fcviewer.html), node, a puppeteer-core
install named by PUPPETEER_PATH, and a Chrome named by CHROME (CHROME_LIBS
for its libraries, docs/Testing.md). Skips rather than fails when any is
missing.
"""
import functools
import http.server
import json as jsonlib
import math
import os
import runpy
import struct
import subprocess
from freecad import hiddenprocess
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

import wsclient
from wsclient import free_port

# The platform's backend, as a user gets it (RenderParams::engineType)
ENGINE = "Default"

TOKEN = "sketch-grid-browser-invite"
CLIENT = "sketch-grid-browser"

clock = time.perf_counter

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
WASM = os.path.join(REPO, "build", "wasm")
DRIVER = os.path.join(REPO, "scripts", "sketch-grid-drive.js")
OLD = os.path.join(HERE, "sketch-grid-v93.zip")
DOC = "SketchGridBrowser"
OBJ = "Sketch"
SIDE = 100.0
SETTLE_MS = 10000
RUN_WAIT_S = 400

state = {"doc": None, "done": False, "run": None, "t0": clock()}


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
    """The browser, driven from off the GUI thread. Log, phases and result
    are files: node buffers stdout to a pipe."""

    def __init__(self, args):
        super().__init__(daemon=True)
        self.args = args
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
            env["GRID_PHASES"] = os.path.join(OUT, "phases.txt")
            env["GRID_RESULT"] = self.result_path
            env["GRID_SHOTS"] = OUT
            with open(self.log_path, "w") as log:
                proc = hiddenprocess.Popen(["node", DRIVER] + self.args,
                                           stdout=log, stderr=subprocess.STDOUT, env=env)
                proc.wait()
            if proc.returncode != 0:
                self.error = "node exited %d:\n%s" % (proc.returncode, self.tail())
        except Exception:
            self.error = traceback.format_exc()

    def tail(self, lines=25):
        try:
            with open(self.log_path) as f:
                return "".join(f.readlines()[-lines:])
        except OSError:
            return "(no driver log)"

    def result(self):
        try:
            with open(self.result_path) as f:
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


def serve_old(path):
    """An old server's answers, from a recording: the polling transport's
    GET /scene with the bytes a server from before 474 sent (the 8-byte
    publish version, then the SceneDump 93 snapshot), and GET /blob?key=
    with each payload that publish names, to the page's origin too. The
    page tries a WebSocket first; refused here, it polls."""
    import zipfile
    from urllib.parse import parse_qs, urlparse
    with zipfile.ZipFile(path) as z:
        body = z.read("scene")
        blobs = {n[len("blob/"):]: z.read(n) for n in z.namelist() if n.startswith("blob/")}

    class Old(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass

        def cors(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

        def do_OPTIONS(self):
            self.send_response(204)
            self.cors()
            self.end_headers()

        def do_POST(self):
            # a batch of payloads (POST /blobs, the keys one a line): the
            # reply "FCBB", their count, then each key, its length (all
            # ones for one not held) and its bytes, as SceneServer answers
            if urlparse(self.path).path != "/blobs":
                self.send_response(404)
                self.cors()
                self.end_headers()
                return
            n = int(self.headers.get("Content-Length") or 0)
            keys = [k for k in self.rfile.read(n).decode("ascii", "replace").split("\n") if k]
            out = [b"FCBB", struct.pack("<I", len(keys))]
            for k in keys:
                data = blobs.get(k)
                out.append(k.encode("ascii")[:40].ljust(40, b"0"))
                if data is None:
                    out.append(struct.pack("<I", 0xFFFFFFFF))
                else:
                    state["old_blobs"] = state.get("old_blobs", 0) + 1
                    out.append(struct.pack("<I", len(data)))
                    out.append(data)
            reply = b"".join(out)
            self.send_response(200)
            self.cors()
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def do_GET(self):
            url = urlparse(self.path)
            data = None
            if url.path == "/scene" and not self.headers.get("Upgrade"):
                data = body
                state["old_gets"] = state.get("old_gets", 0) + 1
            elif url.path == "/blob":
                data = blobs.get((parse_qs(url.query).get("key") or [""])[0])
                state["old_blobs"] = state.get("old_blobs", 0) + (data is not None)
            if data is None:
                self.send_response(404)
                self.cors()
                self.end_headers()
                return
            self.send_response(200)
            self.cors()
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Old)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.setdefault("httpd", []).append(server)
    return port


def build():
    try:
        import Part

        if not os.path.exists(os.path.join(WASM, "fcviewer.html")):
            skip("no built viewer at %s (ninja -C build/wasm)" % WASM)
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
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetInt("RenderCache", 3)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString(
            "Type", ENGINE)
        # the colours the page reads: the square magenta, the grid solid red
        view.SetUnsigned("EditedEdgeColor", 0xFF00FFFF)
        general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/General")
        for k, v in {"GridLinePattern": 0xFFFF, "GridDivLinePattern": 0xFFFF,
                     "GridLineWidth": 1, "GridDivLineWidth": 1,
                     "GridNumberSubdivision": 10, "GridTransparency": 0,
                     "GridSizePixelThreshold": 15}.items():
            general.SetInt(k, v)
        general.SetUnsigned("GridLineColor", 0xFF0000FF)
        general.SetUnsigned("GridDivLineColor", 0xFF0000FF)

        doc = FreeCAD.newDocument(DOC, hidden=True)
        state["doc"] = doc
        sk = doc.addObject("Sketcher::SketchObject", OBJ)
        h = SIDE / 2
        corners = [FreeCAD.Vector(-h, -h, 0), FreeCAD.Vector(h, -h, 0),
                   FreeCAD.Vector(h, h, 0), FreeCAD.Vector(-h, h, 0)]
        for i in range(4):
            sk.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
        doc.recompute()
        general.SetBool("ShowGrid", True)
        general.SetBool("GridAuto", True)
        sk.ViewObject.GridSize = 10

        port = free_port()
        if not check("the document is served headless",
                     FreeCADGui.serveDocument(doc, port), "port %d" % port):
            finish()
            return
        http_port = serve_dir(WASM)
        FreeCADGui.serveSetGrants(wsclient.invitation(TOKEN, CLIENT))
        url = ("http://127.0.0.1:%d/fcviewer.html?scene=http://127.0.0.1:%d"
               "&token=%s&client=%s&stream" % (http_port, port, TOKEN, CLIENT))
        args = [url, OBJ, str(SETTLE_MS)]
        if os.path.exists(OLD):
            args.append("http://127.0.0.1:%d/fcviewer.html?scene=http://127.0.0.1:%d&stream"
                        % (http_port, serve_old(OLD)))
        else:
            note("INFO no old snapshot at %s" % OLD)
        note("INFO viewer on %d, scene on %d" % (http_port, port))
        state["run"] = Run(args)
        state["t0"] = clock()
        state["run"].start()
        QtCore.QTimer.singleShot(50, poll)
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()


def poll():
    run = state["run"]
    if run.is_alive():
        if clock() - state["t0"] > RUN_WAIT_S:
            check("the browser run finished", False, "still running after %ds" % RUN_WAIT_S)
            note("---- driver log")
            note(run.tail(25))
            finish()
            return
        QtCore.QTimer.singleShot(100, poll)
        return
    QtCore.QTimer.singleShot(500, verify)


def one_two_five(finest, spacing=10.0):
    """automatic spacing (1374): the smallest of the spacing times 1, 2 or 5 and a
    power of ten that is not finer than the finest step the view allows"""
    power = spacing * 10.0 ** (math.floor(math.log10(finest / spacing)) - 1)
    return next(s for e in range(4) for s in (m * 10 ** e * power for m in (1, 2, 5))
                if s >= finest * (1 - 1e-4))


def expected(ppm):
    """the Sketcher's auto spacing for a view at ppm pixels per mm: its size
    over its lines is 15 / ppm, whatever its width"""
    return one_two_five(15.0 / ppm)


def reading(tag, r):
    """(ppm, step drawn, detail) from a canvas read"""
    sq = r.get("square")
    lines = r.get("lines") or []
    if not sq or len(lines) < 4:
        return None, None, "square %r, %d lines" % (sq, len(lines))
    ppm = sq.get("width", sq["x1"] - sq["x0"]) / SIDE
    gaps = sorted(b - a for a, b in zip(lines, lines[1:]))
    gap = gaps[len(gaps) // 2]
    note("INFO %s: square %r, %.3f px per mm, %d lines along row %s, %.1f px apart"
         % (tag, sq, ppm, len(lines), r.get("row"), gap))
    return ppm, gap / ppm if ppm > 0 else None, "%.1f px apart at %.3f px/mm" % (gap, ppm)


def verify():
    run = state["run"]
    out = run.result()
    try:
        if not check("the driver ran without error", run.error is None and "error" not in out,
                     run.error or out.get("error", "")):
            note("---- driver log")
            note(run.tail(40))
        live = out.get("live", {})
        check("the page asked for the sketch's edit", out.get("editCall") is True,
              out.get("editCall"))
        check("and is in it", out.get("entered") is True, out.get("entered"))
        check("no page error", not live.get("errors"), live.get("errors"))
        steps = {}
        for tag in ("near", "far"):
            ppm, step, detail = reading(tag, out.get(tag) or {})
            if not check("%s: the square and the grid are drawn" % tag, step is not None, detail):
                continue
            want = expected(ppm)
            steps[tag] = (step, want)
            check("%s: the step drawn is the page's camera's (%g mm)" % (tag, want),
                  abs(step - want) <= 0.05 * want, "%.3f mm, %s" % (step, detail))
        if len(steps) == 2:
            check("the two zooms are grid levels apart",
                  steps["far"][1] >= 4 * steps["near"][1],
                  "near %g mm, far %g mm" % (steps["near"][1], steps["far"][1]))
        note("INFO scene updates while the page zoomed: %s" % out.get("zoomUpdates"))
        check("the page leaves the edit", out.get("left") is True, out.get("left"))

        if os.path.exists(OLD):
            old = out.get("old") or {}
            r = out.get("oldRead") or {}
            note("INFO old server: %d publishes and %d payloads answered, %d draws, %r; read %s" % (
                state.get("old_gets", 0), state.get("old_blobs", 0), old.get("draws", 0),
                old.get("errors"),
                {k: r.get(k) for k in ("red", "magenta", "square", "row")}))
            check("an old snapshot loads in the page", old.get("draws", 0) > 0 and r.get("magenta", 0) > 0,
                  "%d draws, %d magenta pixels" % (old.get("draws", 0), r.get("magenta", 0)))
            check("with no page error", not old.get("errors"), old.get("errors"))
            sq = r.get("square") or {}
            check("and no grid drawn for the page's camera",
                  bool(sq) and r.get("redInSquare", 1) == 0 and not r.get("lines"),
                  "%s red pixels across the square, %d lines along a row (%d red in all: "
                  "the navigation cube's x axis)" % (r.get("redInSquare"),
                                                     len(r.get("lines") or []), r.get("red", 0)))
    except Exception:
        note("ABORT verify:\n" + traceback.format_exc())
    finish()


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
