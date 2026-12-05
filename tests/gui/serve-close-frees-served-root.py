"""A served document closed lets go of its served scene's root.

A served document has a scene of its own beside its views': the source's
root (Gui::SoFCUnifiedSelection, SceneServeSource), under which every view
provider's root hangs, as under a view's. With a datum shown, that root held
itself the way a view's did (tests/gui/close-frees-view-root.py): its render
cache manager walks the datum's pick-through node and keeps the path to it,
which starts at the root, and holds the root as the scene root of those
paths. So it was never destroyed, and kept the document's caches after the
document was closed. The source now has the root let go of its scene before
dropping it (SoFCUnifiedSelection::releaseScene, 2f00d6fe04).

The served root has no handle of its own from Python. What tells of it is
what it holds: an SoPath holds every node on it, and the kept path runs
through the datum's own root, so while the served root lives the datum's
root carries that reference. (Its children do not tell: closing the
document takes each object's root off it as the object goes, whether it
lives on or not.) The test holds each object's RootNode (pivy takes a
reference of its own for the handle) and reads its reference count. Two
documents alike, a Part::Box and a Part::DatumPoint inside it, behind its
top face; one served, one never. Measured 2026-12-05 with the release taken
out: the served document's datum root came to 3 and its box root to 2 after
the close, the never-served document's to 1 and 1; with it, 1 and 1. Claims:
  - served, and a wire client sent the scene: the datum's root holds more
    references than the same root in the document never served -- the
    served scene's, so the handle sees the served root;
  - the client clicks the box's top face with no camera stated, so the pick
    goes through the served root itself (not a per-connection mirror), and
    is told the face;
  - both documents closed: each object's root is held by the test's handle
    only (count 1) -- every scene root, the served one included, let go of
    it. The document never served is the baseline: what the view alone
    comes to.

How it is, not a claim: Gui.serveStop() closes the listener and drops the
clients only; the served source and its root live until the document is
closed or the share panel stops sharing it (ShareDocumentManager::
stopSharing -> SceneServeSource::unserve -> the same teardown as a close).
That stop is covered by reading, not by a claim here: the panel stops only
what the manager shared, a share starts only through Std_ShareDocument's
modal start dialog (which a script reaches with a timer that finds and
accepts it), and its default door listens on every address. A serve from
Gui.serveDocument is not the manager's, so the panel's stop never reaches
it.

Needs the renderer, so a screen: under QT_QPA_PLATFORM=offscreen it says
SKIP.
"""
import json as jsonlib
import os
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

import wsclient
from wsclient import WS, free_port

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
SERVED = "ServedRoot"
NEVER = "NeverServed"
CLIENT_WAIT_S = 60
S = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def datum_doc(name):
    """A box of 10 at the origin and a datum point inside it, behind its top
    face; the objects' roots by name"""
    d = FreeCAD.newDocument(name)
    d.UndoMode = 0
    d.addObject("Part::Box", "Box")
    point = d.addObject("Part::DatumPoint", "Point")
    point.Placement.Base = V(5, 5, 5)
    d.recompute()
    pump(30)
    v = FreeCADGui.getDocument(name).mdiViewsOfType("Gui::View3DInventor")[0]
    v.viewIsometric()
    v.fitAll()
    pump(60)
    return {o.Name: o.ViewObject.RootNode for o in d.Objects}


def counts(key):
    return {name: node.getRefCount() for name, node in sorted(S[key].items())}


class Client(threading.Thread):
    """One wire client: joins, clicks the top face with no camera, leaves."""

    def __init__(self, port):
        super().__init__(daemon=True)
        self.port = port
        self.error = None
        self.snapshot = False
        self.told = None

    def run(self):
        try:
            ws = WS(self.port)
            ws.send(1, b'{"cmd":"hello","client":"serve-close-frees-served-root","snapshot":0}')
            self.snapshot = ws.next_binary(20.0) is not None
            if not self.snapshot:
                return
            ws.next_binary(0.5)
            # straight down onto the top face (z = 10), clear of the datum
            # point behind it
            since = len(ws.pushes)
            ws.send(2, wsclient.pick_frame((2.0, 2.0, 100.0), (0.0, 0.0, -1.0), 0))
            raw = ws.next_push("selection", 10.0, since=since)
            if raw is not None:
                items = jsonlib.loads(raw.decode("utf-8")).get("items", [])
                self.told = sorted((it["obj"], it["sub"]) for it in items)
            ws.drain(0.3)
            ws.close()
        except Exception:
            self.error = traceback.format_exc()


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note("SKIP a served document closed lets go of its served root | the platform is "
             "offscreen: no render engine draws there; run on a screen (xvfb is one)")
        STEPS[:] = []
        return
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    mw = FreeCADGui.getMainWindow()
    mw.showNormal()
    mw.setGeometry(QtCore.QRect(40, 40, 1000, 700))
    pump(30)
    S["never"] = datum_doc(NEVER)
    S["served"] = datum_doc(SERVED)
    note("INFO the roots' reference counts with their views open: served %s, never served %s"
         % (counts("served"), counts("never")))


def serve():
    port = free_port()
    ok = FreeCADGui.serveDocument(FreeCAD.getDocument(SERVED), port)
    if not check("the document is served", ok, "port %d" % port):
        STEPS[:] = []
        return
    pump(60)
    S["client"] = Client(port)
    S["client"].start()
    S["t0"] = time.time()


def client_done():
    """Waits on the client from the main loop, then checks what it was told"""
    client = S["client"]
    while client.is_alive() and time.time() - S["t0"] < CLIENT_WAIT_S:
        pump(5)
    check("the client finished", not client.is_alive(), "%d s" % (time.time() - S["t0"]))
    check("the client ran without error", client.error is None, client.error or "")
    check("the client was sent the scene", client.snapshot)
    check("a click on the top face with no camera picks it through the served root",
          client.told == [("Box", "Face6")], client.told)
    FreeCADGui.Selection.clearSelection()
    pump(30)
    served, never = counts("served"), counts("never")
    check("served and its scene sent: the datum's root holds more references than in the "
          "document never served -- the served scene's", served["Point"] > never["Point"],
          "served %s, never served %s" % (served, never))


def close():
    FreeCAD.closeDocument(SERVED)
    FreeCAD.closeDocument(NEVER)


def closed():
    for key, what in (("never", "the document never served closed"),
                      ("served", "the served document closed")):
        now = counts(key)
        check("%s: each object's root is held by the test's handle only -- every scene root "
              "let go of it" % what, all(c == 1 for c in now.values()),
              "reference counts %s" % now)


def finish():
    try:
        FreeCADGui.serveStop()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    S.clear()
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


STEPS = [start, serve, client_done, close, closed]


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(500, advance)


QtCore.QTimer.singleShot(2500, advance)
