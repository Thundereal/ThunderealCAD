"""A pending rebuild's polls take its shape's parts once (register 740 (c)).

While an edit's slow rebuild waits for the mesh helpers (register 298 step
2), every poll asked whether the new shape was still being meshed by
walking the shape's faces and edges (PreMesh's preMeshInFlight): each tick
of the pending rebuild and each poll of a picture's wait
(settlePendingVisuals, through FreeCADGui.pendingVisuals). On a Windows
laptop those walks were 15-30% of the samples of a picture's wait. The
pending entry now keeps the parts it took, and walks a shape again only
when the shape changes (a second edit while pending).

What is done: a plate of GT_HOLES round holes; each edit gives it a new
shape (a new TShape, no mesh resident), so its rebuild goes pending at the
default claim threshold. While the rebuild waits for its mesh ("mesh"
stage), FreeCADGui.pendingVisuals() is polled GT_POLLS times, the event
loop turning between polls, and the shape walks are counted
(getPreMeshPartsWalks).

What is asserted:
  - the rebuild went pending, and the polls were made while it waited for
    its mesh;
  - the second half of the polls walked the shape at most once (the new
    shape's claim, which a tick submits, may fall there), and all of them
    at most WALKS times (the entry's first ask, the claim): the walks do
    not grow with the polls;
  - the same for a second edit while pending, whose new shape is walked
    again; the view lands the second shape, nothing pending after it.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Before the change: one walk per poll and per tick, 39 over 30
polls on dell, about half of them in the second half.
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
POLLS = int(os.environ.get("GT_POLLS", "30"))
WALKS = 4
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


def walks(vp):
    try:
        return vp.getPreMeshPartsWalks()
    except AttributeError:
        return None


def wait_landed(vp, limit=90.0):
    end = time.monotonic() + limit
    while pending(vp) and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.001)
    return not pending(vp)


def poll_while_meshing(vp):
    """POLLS polls of the picture's wait while the rebuild waits for its
    mesh: (polls made in the "mesh" stage, walks over them, walks over the
    second half of them, seconds per poll)."""
    w0 = walks(vp)
    wh = None
    made = 0
    spent = 0.0
    for k in range(POLLS):
        if stage(vp) != "mesh":
            break
        if k == POLLS // 2:
            wh = walks(vp)
        t = time.perf_counter()
        FreeCADGui.pendingVisuals()
        spent += time.perf_counter() - t
        made += 1
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)
    w1 = walks(vp)
    if w0 is None or w1 is None or wh is None:
        return made, None, None, spent / max(made, 1)
    return made, w1 - w0, w1 - wh, spent / max(made, 1)


def run():
    shapes = [plate(PITCH + 0.01 * (k + 1)) for k in range(3)]
    doc = FreeCAD.newDocument("Polls")
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = plate(PITCH)
    doc.recompute()
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    view.viewIsometric()
    view.fitAll()
    vp = obj.ViewObject
    wait_landed(vp)
    pump(1.5)
    note("INFO plate: %d faces, %d edges; walks so far %s"
         % (len(obj.Shape.Faces), len(obj.Shape.Edges), walks(vp)))

    obj.Shape = shapes[0]
    went = pending(vp)
    made, walked, late, per = poll_while_meshing(vp)
    note("INFO first edit: pending %s, %d polls in the mesh stage, %s walks (%s in the second"
         " half), %.2f ms a poll" % (went, made, walked, late, per * 1e3))
    if not went or made < POLLS // 2:
        note("FAIL setup: the first edit's rebuild did not wait long enough for its mesh"
             " (pending %s, %d polls)" % (went, made))
    else:
        check("the polls of a pending rebuild do not walk its shape once a poll: at most"
              " one in their second half, at most %d in all" % WALKS,
              late is not None and late <= 1 and walked is not None and walked <= WALKS,
              "%s walks over %d polls, %s in the second half" % (walked, made, late))
    wait_landed(vp)
    pump(1.0)

    # a second edit while pending: its new shape is walked again, and lands
    obj.Shape = shapes[1]
    first = pending(vp)
    pump(0.05)
    obj.Shape = shapes[2]
    went = pending(vp)
    made, walked, late, per = poll_while_meshing(vp)
    note("INFO second edit while pending: pending %s then %s, %d polls in the mesh stage,"
         " %s walks (%s in the second half), %.2f ms a poll"
         % (first, went, made, walked, late, per * 1e3))
    if not (first and went) or made < POLLS // 2:
        note("FAIL setup: the superseding edit's rebuild did not wait long enough for its mesh"
             " (pending %s/%s, %d polls)" % (first, went, made))
    else:
        check("a second edit while pending: its polls do not walk the new shape once a poll:"
              " at most one in their second half, at most %d in all" % WALKS,
              late is not None and late <= 1 and walked is not None and walked <= WALKS,
              "%s walks over %d polls, %s in the second half" % (walked, made, late))
    landed = wait_landed(vp)
    pump(1.0)
    vb = vp.getBoundingBox() if hasattr(vp, "getBoundingBox") else None
    sb = shapes[2].BoundBox
    check("the second edit's shape lands, nothing pending after it",
          landed and not pending(vp) and vb is not None
          and abs(vb.XLength - sb.XLength) < 0.5 and FreeCADGui.pendingVisuals()["count"] == 0,
          "landed %s, visual %s, shape %s" % (landed, vb, sb))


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
