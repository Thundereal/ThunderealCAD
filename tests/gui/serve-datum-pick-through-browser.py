"""A datum behind a solid's face is picked through it from a browser.

On the desktop a datum's lines and points are drawn through whatever is in
front of them and picked through it: a pick that has ended on a face asks
them by themselves (SoFCUnifiedSelection pickThroughFace), a datum point
answers within the pick radius as a vertex does (SoFCDatumPointMark), and a
datum point gives way to a solid's own vertex. In a browser all of them were
drawn through the face and none was picked through it (found 2026-12-04):
the host resolved a browser's click as a plain ray pick, the nearest hit
along the ray, and the viewer picked for its own highlight by a raycast
that knows nothing of either rule. The user: "fix both now".

So every click here has two answers, and both are claimed: the HOST's (the
selection it resolves and tells the client back, which the user's next
command acts on) and the BROWSER's own (what the viewer picked and paints,
its 'fc:selection' event). Each datum has a colour of its own; the driver
(scripts/pickthrough-drive.js) finds it on the canvas, clicks it, and
clears with a click on empty canvas.

A PartDesign body with a box of 100, centred on the origin, and inside it:
the body's origin point and X axis, a PartDesign point, line and plane, and
a datum point of Part. The legs, each a fresh page:
  1. through the box's faces: each of the six is picked (the plane by its
     border);
  2. the box hidden: the same six;
  3. a datum point of Part outside the box, nothing in front, clicked 3
     pixels off its centre: picked (the pick radius);
  4. datum points of Part on the box's eight corners: where the box's
     corner is seen, its vertex is picked, not the datum point (a datum
     point gives way to a solid's vertex);
  5. DatumShowThrough off: the PartDesign datums are not drawn through and
     not picked through -- at leg 1's pixels the box's face is; the origin
     (not under that setting) still is;
  6. a link to the body beside it: the linked copy's point through the
     linked box's face;
  7. a feature taken out of the body (the line): the point through the face
     again.

What is not claimed, and FAILS instead of passing or failing on a guess
(the driver's header has the detail):
  - a leg whose screenshot is not one scene -- the screenshot, the canvas,
    its buffer, the GL drawing buffer and the size the renderer itself drew
    at (window.fcviewerOverlays(), the renderer's own record) disagree, or
    the viewport is not the whole canvas: "the frame is not one scene",
    every size named, and none of its picks is judged. A buffer the
    renderer was not told about can draw the top of the scene again lower
    down, navigation cube and all, and every colour there is a false target.
  - colours outside the scene: the search skips every corner overlay the
    renderer drew (navigation cube, its buttons, axis cross) by the rect it
    drew it in, and everything outside the viewport.
  - an aim that is not one mark: a point must be exactly as many groups of
    its colour as the leg expects (one, two for leg 6's original and copy),
    or "is one mark on the canvas" FAILS naming every group, unclicked.
  - leg 5 clicks at leg 1's pixels; when leg 1 did not place one of them,
    leg 5 is not run, and says so as a FAIL.

Needs the built viewer (build/wasm/fcviewer.html), node, PUPPETEER_PATH and
CHROME. Skips rather than fails without them.

  PUPPETEER_PATH=/path/to/node_modules/puppeteer-core \
  CHROME=~/.cache/puppeteer/chrome/*/chrome-linux64/chrome \
  scripts/gui-test.sh tests/gui/serve-datum-pick-through-browser.py \
      /tmp/pick-through-web --timeout 900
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

import wsclient
from wsclient import free_port

ENGINE = "Default"
clock = time.perf_counter
V = FreeCAD.Vector

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WASM = os.path.join(REPO, "build", "wasm")
DRIVER = os.path.join(REPO, "scripts", "pickthrough-drive.js")
DOC = "ServeDatumPickThrough"
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
SETTLE_MS = 12000
# The browser picks, so it is someone: the holder of an invitation issued to
# its name -- a connection nobody knows is view-only, and its picks are
# dropped (docs/TransactionLogJournal.md sec 30.6 U4).
TOKEN = "pick-through-invite"
CLIENT = "pick-through"
LEG_WAIT_S = 300

# Colours by datum, as the driver's classes name them (packed RGBA)
COLOURS = {
    "origin": ("green", (0.0, 1.0, 0.0)),
    "axis": ("red", None),          # the origin's X axis keeps its own red
    "PdPoint": ("magenta", (1.0, 0.0, 1.0)),
    "PdLine": ("cyan", (0.0, 1.0, 1.0)),
    "PdPlane": ("spring", (0.0, 1.0, 0.5)),
    "PartPoint": ("yellow", (1.0, 1.0, 0.0)),
}

state = {"done": False, "legs": [], "names": {}, "leg1": {}}


def viewer_stale():
    path = os.path.join(REPO, "scripts", "wasm-viewer-source.py")
    return runpy.run_path(path)["stale"](WASM)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def skip(why):
    note("SKIP " + why)
    finish()


def doc():
    return FreeCAD.getDocument(DOC)


class Run(threading.Thread):
    """One leg's browser, off the GUI thread"""

    def __init__(self, url, leg, spec):
        super().__init__(daemon=True)
        self.url = url
        self.error = None
        self.log_path = os.path.join(OUT, "drive-%s.log" % leg)
        self.spec_path = os.path.join(OUT, "spec-%s.json" % leg)
        self.result_path = os.path.join(OUT, "result-%s.json" % leg)
        with open(self.spec_path, "w", encoding="utf-8") as f:
            jsonlib.dump(spec, f)

    def run(self):
        try:
            with open(self.log_path, "w", encoding="utf-8") as log:
                proc = hiddenprocess.Popen(
                    ["node", DRIVER, self.url, str(SETTLE_MS), self.spec_path, self.result_path],
                    stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ))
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


def serve_viewer():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=WASM)
    handler.log_message = lambda *a, **k: None
    port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state["httpd"] = server
    return port


def colour(name, rgb):
    vo = doc().getObject(name).ViewObject
    for prop in ("ShapeColor", "LineColor", "PointColor"):
        if hasattr(vo, prop):
            setattr(vo, prop, rgb)


def make():
    d = FreeCAD.newDocument(DOC, hidden=True)
    body = d.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 100
    box.Placement.Base = V(-50, -50, -50)
    point = body.newObject("PartDesign::Point", "PdPoint")
    point.Placement.Base = V(-25, 20, 25)
    line = body.newObject("PartDesign::Line", "PdLine")
    # Each where the opening view (from +X +Y +Z) shows it clear of the
    # box's edges: off the column the box's near vertical edge is drawn in,
    # x = y, and off the X axis
    line.ResizeMode = 1
    line.Length = 30
    line.Placement = FreeCAD.Placement(V(20, -30, 0), FreeCAD.Rotation(V(0, 1, 0), 90))
    plane = body.newObject("PartDesign::Plane", "PdPlane")
    plane.ResizeMode = 1
    plane.Length = plane.Width = 30
    plane.Placement.Base = V(-25, 20, -10)
    part = d.addObject("Part::DatumPoint", "PartPoint")
    part.Placement.Base = V(25, -25, 20)
    free = d.addObject("Part::DatumPoint", "FreePoint")
    free.Placement.Base = V(-20, 20, 90)
    corners = []
    for i in range(8):
        c = d.addObject("Part::DatumPoint", "Corner%d" % i)
        c.Placement.Base = V(50 if i & 1 else -50, 50 if i & 2 else -50, 50 if i & 4 else -50)
        corners.append(c.Name)
    link = d.addObject("App::Link", "BodyLink")
    link.LinkedObject = body
    link.Placement.Base = V(200, 0, 0)
    d.recompute()
    body.Origin.ViewObject.Visibility = True
    for f in body.Origin.OriginFeatures:
        f.ViewObject.Visibility = f.Role in ("Origin", "X_Axis")
        if f.Role == "Origin":
            state["names"]["origin"] = f.Name
        if f.Role == "X_Axis":
            state["names"]["axis"] = f.Name
    for name in ("PdPoint", "PdLine", "PdPlane", "PartPoint"):
        colour(name, COLOURS[name][1])
    colour(state["names"]["origin"], COLOURS["origin"][1])
    for name in ["FreePoint"] + corners:
        colour(name, COLOURS["PartPoint"][1])
    state["corners"] = corners
    show(link=False, free=False, corners=False)
    d.recompute()


def show(link=False, free=False, corners=False, part=True, body=True, box=True):
    d = doc()
    d.getObject("BodyLink").ViewObject.Visibility = link
    d.getObject("FreePoint").ViewObject.Visibility = free
    for name in state.get("corners", []):
        d.getObject(name).ViewObject.Visibility = corners
    d.getObject("PartPoint").ViewObject.Visibility = part
    d.getObject("Body").ViewObject.Visibility = body
    d.getObject("Box").ViewObject.Visibility = box


SIX = [
    {"name": "origin", "colour": "green", "kind": "point"},
    {"name": "axis", "colour": "red", "kind": "line", "nearAim": "origin", "from": 15},
    {"name": "PdPoint", "colour": "magenta", "kind": "point"},
    {"name": "PdLine", "colour": "cyan", "kind": "line", "from": 10},
    {"name": "PdPlane", "colour": "spring", "kind": "line"},
    {"name": "PartPoint", "colour": "yellow", "kind": "point"},
]


# Leg 5 clicks at leg 1's pixels of these
LEG5 = ("PdPoint", "PdLine", "PdPlane", "origin")


def names(items):
    return " ".join("%s.%s" % (i.get("obj", ""), i.get("sub", "")) for i in (items or []))


def expected_name(key):
    return state["names"].get(key, key)


def leg_setup(leg):
    d = doc()
    if leg == 1:
        show()
        return {"aims": SIX}
    if leg == 2:
        show(box=False)
        return {"aims": SIX}
    if leg == 3:
        show(part=False, free=True)
        return {"aims": [{"name": "FreePoint", "colour": "yellow", "kind": "point", "dx": 3}]}
    if leg == 4:
        show(part=False, corners=True)
        return {"aims": [{"name": "corner", "colour": "yellow", "kind": "points"}]}
    if leg == 5:
        # leg 1's pixels or nothing: a leg that clicks where leg 1 never
        # looked would judge the box's face at a guess
        unplaced = [k for k in LEG5 if k not in state["leg1"]]
        if unplaced:
            return {"notRun": "leg 1 did not place %s" % ", ".join(unplaced)}
        show()
        VIEW.SetBool("DatumShowThrough", False)
        at = [{"name": k, "x": v[0], "y": v[1]} for k, v in state["leg1"].items()
              if k in LEG5]
        return {"at": at}
    if leg == 6:
        VIEW.SetBool("DatumShowThrough", True)
        show(link=True)
        # the link's copy is the one on the left: the link stands at +200
        # along X, which the viewer's opening view draws nearer and to the
        # left (the body, with the datum point of Part beside it, to the right)
        return {"aims": [{"name": "PdPoint", "colour": "magenta", "kind": "point",
                          "count": 2, "which": "left"}]}
    if leg == 7:
        show()
        body = d.getObject("Body")
        line = d.getObject("PdLine")
        body.removeObject(line)
        d.removeObject("PdLine")
        return {"aims": [{"name": "PdPoint", "colour": "magenta", "kind": "point"}]}
    return None


def leg_verify(leg, out):
    scene = out.get("scene") or {}
    viewer = scene.get("viewer") or {}
    note("INFO leg %d: screenshot %s, canvas %s CSS px, buffer %s, GL %s, DPR %s; the renderer "
         "drew at %s, backbuffer %s, frame %s; corner overlays %s"
         % (leg, scene.get("screenshot"), scene.get("css"), scene.get("buffer"),
            scene.get("drawing"), scene.get("dpr"), viewer.get("target"), viewer.get("output"),
            viewer.get("frame"),
            [(o.get("id"), o.get("rect")) for o in viewer.get("overlays") or []]))
    if out.get("notOneScene"):
        # nothing on such a frame is a target: no pick of it is judged
        check("leg %d: the frame is not one scene" % leg, False,
              "; ".join(out["notOneScene"]))
        return
    note("INFO leg %d: colours found %s (%s screenshot px outside the scene skipped)"
         % (leg, out.get("found"), out.get("outsideScene")))
    picks = out.get("picks") or []
    for a in out.get("aims") or []:
        if a.get("missing"):
            check("leg %d: %s is drawn on the canvas" % (leg, a["name"]), False,
                  "no %s pixels" % a["missing"])
        if a.get("ambiguous"):
            check("leg %d: %s is %d mark(s) on the canvas" % (leg, a["name"], a.get("want", 1)),
                  False, "%d groups of %s: %s (and %s single pixels)"
                  % (len(a.get("groups") or []), a["ambiguous"],
                     ", ".join("%d px at %s" % (g["n"], g["at"]) for g in a.get("groups") or []),
                     a.get("singlePixels")))
    for p in picks:
        note("INFO leg %d %s at (%s, %s): host %s, browser %s"
             % (leg, p["name"], p["x"], p["y"], names(p.get("host")), names(p.get("local"))))
        if leg == 1:
            state["leg1"][p["name"]] = (p["x"], p["y"])
    by = {p["name"]: p for p in picks}

    def both(what, p, ok):
        host, local = names(p.get("host")), names(p.get("local"))
        check("leg %d host: %s" % (leg, what), p.get("host") is not None and ok(host), host)
        check("leg %d browser: %s" % (leg, what), p.get("local") is not None and ok(local), local)

    if leg in (1, 2):
        where = "through the box's face" if leg == 1 else "with the box hidden"
        for key in ("origin", "axis", "PdPoint", "PdLine", "PdPlane", "PartPoint"):
            p = by.get(key)
            if not p:
                check("leg %d: %s was clicked" % (leg, key), False)
                continue
            want = expected_name(key)
            # with nothing in front a plane is picked by its face as well
            face_ok = leg == 2 and key == "PdPlane"
            both("%s is picked %s" % (key, where), p,
                 lambda t, w=want, f=face_ok: w in t and (f or "Face" not in t))
    elif leg == 3:
        p = by.get("FreePoint")
        if check("leg 3: the free datum point was clicked", p is not None):
            both("a datum point of Part, nothing in front, 3 px off its centre is picked", p,
                 lambda t: "FreePoint" in t)
    elif leg == 4:
        corners = [p for p in picks if p["name"].startswith("corner")]
        check("leg 4: the eight corner marks are seen", len(corners) >= 7, len(corners))
        for side in ("host", "local"):
            vertex = [p for p in corners if "Vertex" in names(p.get(side)) and "Box" in names(p.get(side))]
            check("leg 4 %s: on the corners the box's vertex is picked, not the datum point"
                  % ("host" if side == "host" else "browser"),
                  len(vertex) >= len(corners) - 1 and corners,
                  "%d of %d: %s" % (len(vertex), len(corners),
                                    [names(p.get(side)) for p in corners]))
    elif leg == 5:
        for key in ("PdPoint", "PdLine", "PdPlane"):
            p = by.get(key)
            if not p:
                check("leg 5: %s from leg 1" % key, False)
                continue
            both("DatumShowThrough off: at %s the box's face is picked" % key, p,
                 lambda t: "Box" in t and "Face" in t)
        p = by.get("origin")
        if p:
            both("DatumShowThrough off: the origin's point is still picked through", p,
                 lambda t, w=expected_name("origin"): w in t)
    elif leg == 6:
        p = by.get("PdPoint")
        if check("leg 6: the linked copy's point was clicked", p is not None):
            host, local = names(p.get("host")), names(p.get("local"))
            check("leg 6 host: the linked copy's point through the linked box's face",
                  "BodyLink" in host and "PdPoint" in host and "Face" not in host, host)
            # the browser names a draw by the object it shows, not by the
            # link it is shown through: the clicked pixel is the copy's
            check("leg 6 browser: the linked copy's point through the linked box's face",
                  "PdPoint" in local and "Face" not in local, local)
    elif leg == 7:
        p = by.get("PdPoint")
        if check("leg 7: the point was clicked", p is not None):
            both("after a feature left the body, the point through the face", p,
                 lambda t: "PdPoint" in t and "Face" not in t)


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
        try:
            hiddenprocess.run(["node", "--version"], capture_output=True, timeout=30, check=True)
        except Exception:
            skip("node is not on PATH")
            return
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        VIEW.SetInt("RenderCache", 3)
        VIEW.SetBool("DatumShowThrough", True)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString("Type", ENGINE)
        make()
        port = free_port()
        if not check("the document is served headless", FreeCADGui.serveDocument(doc(), port),
                     "port %d" % port):
            finish()
            return
        http_port = serve_viewer()
        FreeCADGui.serveSetGrants(wsclient.invitation(TOKEN, CLIENT))
        state["url"] = ("http://127.0.0.1:%d/fcviewer.html?scene=http://127.0.0.1:%d"
                        "&token=%s&client=%s" % (http_port, port, TOKEN, CLIENT))
        state["legs"] = [1, 2, 3, 4, 5, 6, 7]
        QtCore.QTimer.singleShot(500, next_leg)
    except Exception:
        note("FAIL build:\n" + traceback.format_exc())
        finish()


def next_leg():
    if not state["legs"]:
        finish()
        return
    leg = state["legs"].pop(0)
    try:
        spec = leg_setup(leg)
        doc().recompute()
    except Exception:
        note("FAIL leg %d set-up:\n%s" % (leg, traceback.format_exc()))
        QtCore.QTimer.singleShot(0, next_leg)
        return
    if spec and spec.get("notRun"):
        check("leg %d not run" % leg, False, spec["notRun"])
        QtCore.QTimer.singleShot(0, next_leg)
        return
    state["leg"] = leg
    state["run"] = Run(state["url"], leg, spec)
    state["t0"] = clock()
    # the document's change published before the page asks for it
    QtCore.QTimer.singleShot(1500, lambda: (state["run"].start(), poll()))


def poll():
    run = state["run"]
    if run.is_alive():
        if clock() - state["t0"] > LEG_WAIT_S:
            check("leg %d: the browser finished" % state["leg"], False,
                  "still running after %ds" % LEG_WAIT_S)
            finish()
            return
        QtCore.QTimer.singleShot(200, poll)
        return
    try:
        out = run.result()
        check("leg %d: the browser ran without error" % state["leg"],
              run.error is None and not out.get("error"), run.error or out.get("error", ""))
        leg_verify(state["leg"], out)
    except Exception:
        note("FAIL leg %d verify:\n%s" % (state["leg"], traceback.format_exc()))
    QtCore.QTimer.singleShot(200, next_leg)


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
