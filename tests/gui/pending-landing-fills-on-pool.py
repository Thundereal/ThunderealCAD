"""A pending rebuild lands its new picture off the GUI thread (register 740 (a)).

An edit's slow rebuild keeps the old picture while the mesh helpers make the
new shape's mesh (register 298 step 2). When the mesh came, the landing built
the new picture on the GUI thread in one turn: 0.11-0.16 s on dell for a
plate of 2306 faces (0.53-0.70 s on a Windows laptop), of which the array
fill and the vertex-cache emit were three quarters. The landing now hands
that build to the pooled fill the load already uses (Render/VisualFillOnPool):
the GUI thread keeps the capture and the apply, and the view stays pending --
the old picture, unpickable, a picture's wait settling on it -- until the
fill applies.

What is done: a plate of GT_HOLES round holes (red); each edit gives it a new
shape (a new TShape, no mesh resident), so its rebuild goes pending at the
default claim threshold. A 2 ms heartbeat records every turn of the event
loop and the view's pending stage.

What is asserted, over GT_EDITS edits:
  - the rebuild went pending, and was seen waiting for its fill ("fill"
    stage) before it landed: the view stays pending until the new picture
    is built;
  - the visual build done in the turn the rebuild landed in (the heartbeat
    gap in which the view stopped being pending; FreeCADGui.
    visualBuildStats across it) is under 60 ms, and that turn as a whole,
    the first paint of the new picture included, under 100 ms;
  - the GUI thread's visual build time over the edit (its own claim turn,
    the landing's capture and apply) is under 90 ms;
  - after it nothing is pending (FreeCADGui.pendingVisuals);
and once:
  - a document closed while its plate's fill is on the pool leaves nothing
    pending.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Before the change (an inline landing): the landing turn 0.11-0.16
s and the build in it most of that, no "fill" stage.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HOLES = int(os.environ.get("GT_HOLES", "2300"))
EDITS = int(os.environ.get("GT_EDITS", "3"))
BOUND = 0.060
# the landing turn as the heartbeat sees it holds the first paint of the new
# picture too: 25-45 ms of llvmpipe on dell, not the landing's own work
TURN = 0.100
# the edit's whole visual build: its own claim turn (about 20 ms) and the
# landing's capture (18-32 ms) and apply
EDIT_BUILD = 0.090
PITCH = 10.0


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.002)


def plate(pitch):
    n = int(math.ceil(math.sqrt(HOLES)))
    s = pitch * (n + 1)
    V = FreeCAD.Vector
    wires = [Part.makePolygon([V(0, 0, 0), V(s, 0, 0), V(s, s, 0), V(0, s, 0), V(0, 0, 0)])]
    for k in range(HOLES):
        circle = Part.Circle(V(pitch * (k % n + 1), pitch * (k // n + 1), 0), V(0, 0, 1),
                             pitch * 0.3)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, 2))


def pending(vp):
    try:
        return bool(vp.isRebuildPending())
    except AttributeError:
        return False


def stage(vp):
    try:
        return vp.getRebuildPendingStage()
    except AttributeError:
        return "?"


def visuals():
    try:
        return FreeCADGui.pendingVisuals()
    except AttributeError:
        return None


def build_seconds():
    return FreeCADGui.visualBuildStats()["seconds"]


class Heart:
    """Every turn of the event loop, with the view's pending state and
    stage: a 2 ms timer."""

    def __init__(self, vp):
        self.vp = vp
        self.ticks = []
        self.timer = QtCore.QTimer()
        self.timer.setTimerType(QtCore.Qt.PreciseTimer)
        self.timer.timeout.connect(self.beat)

    def beat(self):
        self.ticks.append((time.monotonic(), pending(self.vp), stage(self.vp),
                           build_seconds()))

    def start(self):
        self.ticks = []
        self.beat()
        self.timer.start(2)

    def stop(self):
        self.timer.stop()
        self.beat()
        return self.ticks


def wait_landed(vp, limit=90.0):
    end = time.monotonic() + limit
    while pending(vp) and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.001)
    return not pending(vp)


def new_plate_document(name):
    doc = FreeCAD.newDocument(name)
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = plate(PITCH)
    doc.recompute()
    obj.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=(0.8, 0.1, 0.1))
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    view.viewIsometric()
    view.fitAll()
    wait_landed(obj.ViewObject)
    pump(1.5)
    return doc, obj


def run():
    shapes = [plate(PITCH + 0.01 * (k + 1)) for k in range(EDITS + 1)]
    doc, obj = new_plate_document("Landing")
    vp = obj.ViewObject
    note("INFO plate: %d faces; pooled fill %s, min faces %d"
         % (len(obj.Shape.Faces),
            FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
            .GetBool("VisualFillOnPool", True),
            FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
            .GetInt("VisualFillMinFaces", 2000)))
    heart = Heart(vp)
    for k in range(EDITS):
        pump(1.0)
        b0 = build_seconds()
        heart.start()
        t0 = time.monotonic()
        obj.Shape = shapes[k]
        went = pending(vp)
        landed = wait_landed(vp)
        pump(1.0)
        ticks = heart.stop()
        built = build_seconds() - b0
        landing = None
        fill_seen = False
        for (ta, pa, sa, ba), (tb, pb, sb, bb) in zip(ticks, ticks[1:]):
            if sa == "fill" or sb == "fill":
                fill_seen = True
            if pa and not pb:
                landing = (ta - t0, tb - ta, bb - ba)
        after = visuals()
        note("INFO edit %d: went pending %s, landed %s, landing turn %s, build %.3f s, fill"
             " stage seen %s, pending visuals after %s"
             % (k, went, landed, ("at %+.3f s, %.3f s, of it build %.3f s" % landing) if landing else None,
                built, fill_seen, after))
        if not went:
            note("FAIL setup: edit %d -- the plate's rebuild did not go pending" % k)
            continue
        check("edit %d: the view stays pending until its new picture is built (seen waiting"
              " for the fill)" % k, fill_seen and landed)
        check("edit %d: the build done in the turn the rebuild landed in is under %d ms"
              % (k, BOUND * 1e3), landing is not None and landing[2] < BOUND,
              ("%.3f s" % landing[2]) if landing else "no landing seen")
        check("edit %d: that turn, its first paint of the new picture included, is under %d"
              " ms" % (k, TURN * 1e3), landing is not None and landing[1] < TURN,
              ("%.3f s" % landing[1]) if landing else "no landing seen")
        check("edit %d: the GUI thread's visual build over the edit is under %d ms"
              % (k, EDIT_BUILD * 1e3), built < EDIT_BUILD, "%.3f s" % built)
        check("edit %d: nothing is pending after it" % k,
              after is not None and after.get("count") == 0 and not pending(vp), after)

    # a document closed while its plate's fill is on the pool
    doc2, obj2 = new_plate_document("Closed")
    pump(1.0)
    obj2.Shape = shapes[EDITS]
    caught = False
    end = time.monotonic() + 60
    while time.monotonic() < end and pending(obj2.ViewObject):
        QtWidgets.QApplication.processEvents()
        if stage(obj2.ViewObject) == "fill":
            caught = True
            break
        time.sleep(0.0005)
    if not caught:
        note("FAIL setup: the closed document's plate was never seen waiting for its fill"
             " (stage %r, pending %s)" % (stage(obj2.ViewObject), pending(obj2.ViewObject)))
    name = doc2.Name
    FreeCAD.closeDocument(name)
    pump(1.0)
    left = visuals()
    check("a document closed while its plate's fill is on the pool leaves nothing pending",
          caught and left is not None and left.get("count") == 0, left)


def main():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool(
            "ShowNaviCube", False)
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
