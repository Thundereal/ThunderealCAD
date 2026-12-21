"""A climb takes the resident mesh exactly when that mesh answers its ask.

A progressive load builds every shape at a coarse rung first and climbs it
to its exact mesh when the camera asks (docs/SceneStreaming.md sec 13,
docs/DocumentLoad.md sec 18.11). A climb whose exact mesh is already on the
shape needs no mesher: it activates that mesh and rebuilds, a paced hook
body in the landing pump. Otherwise a worker meshes a copy at the exact ask
and the landing transfers it.

Which way a climb went was decided by meshLevelFinerResident -- does a face
hold TWO or more triangulations -- and that is not the question (register
840). A face holding ONE triangulation that already answers the exact ask
went to a worker anyway. A pre-meshed box is the case: planar faces and
straight edges mesh the same at every deflection, so its coarse rung IS its
exact mesh. Some 4200 of the 18000 objects of the document measured were
meshed again for nothing, in the order of the load where every climb went to
a worker.

The count does not say either that the finer of two answers the ask. No case
of one that did not was found; the claim below is a guard.

Now a climb takes the resident mesh when it answers the exact ask
(meshLevelExactResident) whatever the number of triangulations, and the
worker otherwise.

What is done: a document of boxes, cylinders and spheres is made and saved,
then opened with progressive load and Render/LevelTolerance at 0.01, so that
every source climbs. The level narration names each climb: its document, its
face count, which way it went, and whether the resident mesh answered the
exact ask. Once the load has settled, a picture of the view is taken. The
document is closed and opened once more with Render/CoarseTessellation at
-1 -- every shape built exact up front, no ladder -- and the same view is
taken again.

What is asserted:
  - the case arose: every shape climbed, the boxes and the curved shapes
    alike;
  - no climb went to the worker while the resident mesh answered its exact
    ask;
  - no climb took the resident mesh while it did not answer it (a guard: it
    holds on the tree before the change too);
  - the settled view is the view of an exact build: a shape left at a
    coarser mesh shows on a sphere's or a cylinder's outline (a guard too);
  - every visual was built, both times.

The order a load takes is not the test's to choose (register 840: in some
loads most shapes hold their exact mesh as a second triangulation by the time
they climb, in others none does). The tree before the change fails where the
boxes hold one.

Run through scripts/gui-test.sh (isolated configuration, external timeout).
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "climb-reuse.FCStd")
EACH = int(os.environ.get("GT_EACH", "150"))
COUNT = 3 * EACH
QUIET = 5.0
MAX_WAIT = 240.0
W, H = 960, 640
# A pixel differs when a channel moves by more than this
CHANNEL = 24

CLIMB = re.compile(r"level climb \((\S+), (\d+) faces\): (from the resident mesh|by the worker); "
                   r"the resident mesh answers the exact ask: (yes|no)")
VISUAL = re.compile(r"progressive load (\S+): (\d+) of (\d+) visuals in (\d+) slices")

state = {"climbs": [], "drain": None, "lines": 0, "last": 0.0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    m = CLIMB.search(msg)
    if m:
        state["climbs"].append((int(m.group(2)), m.group(3), m.group(4)))
        state["last"] = time.monotonic()
        return
    m = VISUAL.search(msg)
    if m:
        state["drain"] = (int(m.group(2)), int(m.group(3)))
        state["last"] = time.monotonic()


def pump(seconds):
    end = time.monotonic() + seconds
    app = QtCore.QCoreApplication.instance()
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)


def settle():
    """Until the drain has said it is through and nothing climbed for QUIET s."""
    start = time.monotonic()
    state["last"] = start
    while time.monotonic() - start < MAX_WAIT:
        pump(0.25)
        if (state["drain"] is not None and not FreeCADGui.isBuildingVisuals()
                and time.monotonic() - state["last"] > QUIET):
            return True
    return False


def picture(name):
    view = FreeCADGui.ActiveDocument.ActiveView
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(1.0)
    path = os.path.join(OUT, name + ".png")
    view.saveImage(path, W, H, "White")
    return path


def differing(a, b):
    """The share of pixels where a channel moves by more than CHANNEL."""
    ia, ib = QtGui.QImage(a), QtGui.QImage(b)
    if ia.isNull() or ib.isNull() or ia.size() != ib.size():
        return None, 0
    ia = ia.convertToFormat(QtGui.QImage.Format_RGB32)
    ib = ib.convertToFormat(QtGui.QImage.Format_RGB32)
    diff = 0
    drawn = 0
    for y in range(ia.height()):
        for x in range(ia.width()):
            pa, pb = ia.pixel(x, y), ib.pixel(x, y)
            if pa != 0xFFFFFFFF or pb != 0xFFFFFFFF:
                drawn += 1
            if pa == pb:
                continue
            if (abs(((pa >> 16) & 255) - ((pb >> 16) & 255)) > CHANNEL
                    or abs(((pa >> 8) & 255) - ((pb >> 8) & 255)) > CHANNEL
                    or abs((pa & 255) - (pb & 255)) > CHANNEL):
                diff += 1
    return diff / float(ia.width() * ia.height()), drawn


def load(tag):
    state["climbs"] = []
    state["drain"] = None
    doc = FreeCAD.openDocument(PATH)
    ok = settle()
    built = sum(1 for o in doc.Objects if o.ViewObject is not None)
    shot = picture(tag)
    note("INFO %s: settled %s, drain %s, %d climbs" % (tag, ok, state["drain"], len(state["climbs"])))
    return doc, ok, built, shot


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetBool("ShowNaviCube", False)
        view.SetBool("UseNavigationAnimations", False)
        render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
        render.SetBool("ProgressiveLoad", True)
        # Every source asks for its exact mesh, as with the camera close
        render.SetFloat("LevelTolerance", 0.01)
        render.SetBool("LevelDebug", True)
        render.SetInt("CoarseTessellation", 2)
        FreeCAD.setLogLevel("Part", "Log")
        FreeCAD.Console.AttachObserver(observe)

        doc = FreeCAD.newDocument("ClimbReuse")
        side = int((COUNT) ** 0.5) + 1
        for i in range(COUNT):
            kind = i % 3
            if kind == 0:
                shape = Part.makeBox(4, 4, 4)
            elif kind == 1:
                shape = Part.makeCylinder(2, 5)
            else:
                shape = Part.makeSphere(2.2)
            shape.translate(FreeCAD.Vector(7 * (i % side), 7 * (i // side), 0))
            obj = doc.addObject("Part::Feature", "P%d" % i)
            obj.Shape = shape
        doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        pump(0.5)
        doc.saveAs(PATH)
        FreeCAD.closeDocument(doc.Name)
        note("INFO %d boxes, %d cylinders, %d spheres saved" % (EACH, EACH, EACH))

        doc, ok1, built1, ladder = load("ladder")
        climbs = list(state["climbs"])
        FreeCAD.closeDocument(doc.Name)
        pump(1.0)

        render.SetInt("CoarseTessellation", -1)
        doc, ok2, built2, exact = load("exact")
        FreeCAD.closeDocument(doc.Name)
        render.SetInt("CoarseTessellation", 2)

        boxes = [c for c in climbs if c[0] == 6]
        curved = [c for c in climbs if c[0] != 6]
        wasted = [c for c in climbs if c[1] == "by the worker" and c[2] == "yes"]
        wrong = [c for c in climbs if c[1] == "from the resident mesh" and c[2] == "no"]
        tally = {}
        for faces, way, answers in climbs:
            key = "%d faces, %s, answers %s" % (faces, way, answers)
            tally[key] = tally.get(key, 0) + 1
        note("INFO climbs by kind: %s" % sorted(tally.items()))

        check("both loads settled", ok1 and ok2, "ladder %s, exact %s" % (ok1, ok2))
        check("the case arose: the boxes and the curved shapes climbed",
              len(boxes) >= EACH and len(curved) >= 2 * EACH,
              "%d box climbs, %d curved, for %d of each kind" % (len(boxes), len(curved), EACH))
        check("no climb went to the worker while the resident mesh answered its exact ask",
              not wasted, "%d did" % len(wasted))
        check("no climb took the resident mesh while it did not answer its exact ask",
              not wrong, "%d did" % len(wrong))
        share, drawn = differing(ladder, exact)
        check("the settled view is the view of an exact build",
              share is not None and drawn > 0 and share <= 0.0005,
              "%s of the pixels differ by more than %d in a channel (%d drawn)"
              % ("none" if share is None else "%.4f%%" % (100 * share), CHANNEL, drawn))
        check("every visual was built, both times", built1 == COUNT and built2 == COUNT,
              "%d and %d of %d" % (built1, built2, COUNT))
    except Exception:
        note("ABORT\n" + traceback.format_exc())
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
