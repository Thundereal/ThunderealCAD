"""A pending rebuild's landing does not capture the old picture again before its fill applies (register 740 (a)).

An edit's slow rebuild lands on the pooled fill (register 740 (a), A1-lite):
the GUI thread captures, a pool thread fills, and the apply hands the
render cache the fill's vertex arrays to adopt. Before that, the landing
ran the flat build's preparation at queue time -- the selection and
highlight clears, the seam reset, the shape info -- which touched the OLD
picture's nodes: the next frame captured that old picture again by
traversal, with nothing to adopt ("no entry"), 86-131 ms on a 2306-3006
face plate (dell; a Windows laptop), only for the fill's arrays to replace
it a moment later. The preparation now runs at the apply, where the
fill's arrays come with it.

What is done: a plate of GT_HOLES round holes (red); each edit gives it a
new shape, so its rebuild goes pending and lands on the pooled fill. The
render cache's own report (Render/LevelDebug: "capture budget: N captured
..., A adopted of O offered, K no entry") is read over each edit, from the
edit to just after the landing.

What is asserted, over GT_EDITS edits:
  - the rebuild went pending and was seen waiting for its fill;
  - from the edit to the landing, no capture found nothing to adopt (no
    "no entry"), and the landing's arrays were adopted;
and once, while the fill is out (the old picture still shown, register
298 step 2):
  - an element of the plate named by a script is refused by the selection,
    as it is all through the pending rebuild (it is of the old mesh); what
    the preselection does with it is reported;
  - the plate selected as the tree selects it is kept, and after the
    landing drawn in the selection colour on the new picture; the view is
    pickable again and shows the new shape.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Before the change: one capture of 1 shape with 2 deferred, "3 no
entry", then "2 no entry", before each landing's adoption.
"""
import ctypes
import math
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HOLES = int(os.environ.get("GT_HOLES", "2300"))
EDITS = int(os.environ.get("GT_EDITS", "2"))
PITCH = 10.0
RED = (0.8, 0.1, 0.1)
RENDER = "User parameter:BaseApp/Preferences/View/Render"
FreeCAD.ParamGet(RENDER).SetBool("LevelDebug", True)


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


def top_face(shape):
    """The name of the plate's top face"""
    for i, f in enumerate(shape.Faces):
        if f.BoundBox.ZMin > 1.9 and f.BoundBox.XLength > 50:
            return "Face%d" % (i + 1)
    return None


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


def wait_landed(vp, limit=90.0):
    end = time.monotonic() + limit
    while pending(vp) and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.001)
    return not pending(vp)


def flush_stdio():
    try:
        ctypes.CDLL(None).fflush(None)
    except Exception:
        pass


def log_text():
    """The console as the run wrote it: FreeCAD.log (the --log-file) on
    Windows, whose GUI build has no stdout; run.log elsewhere"""
    flush_stdio()
    name = "FreeCAD.log" if sys.platform == "win32" else "run.log"
    try:
        with open(os.path.join(OUT, name), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


BUDGET = re.compile(r"capture budget: (\d+) captured in (\d+)ms, (\d+) deferred, (\d+) adopted"
                    r" of (\d+) offered([^\n]*)")


def budget(text):
    """[(captured, ms, adopted, no entry)] of the render cache's report lines"""
    out = []
    for m in BUDGET.finditer(text):
        missing = re.search(r"(\d+) no entry", m.group(6))
        out.append((int(m.group(1)), int(m.group(2)), int(m.group(4)),
                    int(missing.group(1)) if missing else 0))
    return out


def image(view, path):
    view.saveRenderDump(path, source="framebuffer", wait=False)
    return QtGui.QImage(path)


def green(c):
    """Whether a mean colour is a green, the selection's: by its hue. How far
    green stands over red goes with how much light the face has in the view"""
    q = QtGui.QColor(*c)
    return q.hsvSaturation() >= 40 and 80 <= q.hsvHue() <= 170


def colour(img, xy, r=4):
    x, y = xy
    y = img.height() - 1 - y
    if x - r < 0 or y - r < 0 or x + r >= img.width() or y + r >= img.height():
        return None
    total = [0, 0, 0]
    for j in range(y - r, y + r + 1):
        for i in range(x - r, x + r + 1):
            c = QtGui.QColor(img.pixel(i, j))
            total[0] += c.red()
            total[1] += c.green()
            total[2] += c.blue()
    n = (2 * r + 1) ** 2
    return tuple(t // n for t in total)


def selected():
    out = {}
    for s in FreeCADGui.Selection.getSelectionEx("*"):
        out.setdefault(s.ObjectName, []).extend(s.SubElementNames)
    return out


def edit_until_fill(obj):
    """Give the plate its next shape; pump until its rebuild waits for the
    fill. (seen pending, seen in the fill stage)"""
    vp = obj.ViewObject
    went = pending(vp)
    fill = False
    end = time.monotonic() + 90
    while time.monotonic() < end and pending(vp):
        QtWidgets.QApplication.processEvents()
        if stage(vp) == "fill":
            fill = True
            break
        time.sleep(0.0005)
    return went, fill


def run():
    shapes = [plate(PITCH + 0.01 * (k + 1)) for k in range(EDITS + 1)]
    doc = FreeCAD.newDocument("Adopt")
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = plate(PITCH)
    doc.recompute()
    obj.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=RED)
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    view.viewTop()
    view.fitAll()
    vp = obj.ViewObject
    wait_landed(vp)
    pump(2.0)

    for k in range(EDITS):
        pump(1.0)
        before = len(log_text())
        obj.Shape = shapes[k]
        went, fill = edit_until_fill(obj)
        landed = wait_landed(vp)
        pump(0.5)
        lines = budget(log_text()[before:])
        missing = sum(m for _, _, _, m in lines)
        adopted = sum(a for _, _, a, _ in lines)
        note("INFO edit %d: pending %s, fill seen %s, landed %s; captures %s"
             % (k, went, fill, landed, ["%d in %dms, %d adopted, %d no entry" % l
                                        for l in lines]))
        if not (went and fill and landed):
            note("FAIL setup: edit %d did not go pending, wait for its fill and land"
                 " (%s, %s, %s)" % (k, went, fill, landed))
            continue
        check("edit %d: no capture before the landing found nothing to adopt, and the"
              " landing's arrays were adopted" % k, missing == 0 and adopted >= 1,
              "%d no entry, %d adopted" % (missing, adopted))

    # a face selected and preselected while the fill is out
    obj.Shape = shapes[EDITS]
    face = top_face(shapes[EDITS])
    went, fill = edit_until_fill(obj)
    if not (went and fill and face):
        note("FAIL setup: the selection row's edit did not wait for its fill (%s, %s, %s)"
             % (went, fill, face))
        return
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.clearPreselection()
    FreeCADGui.Selection.addSelection(doc.Name, "Plate", face)
    FreeCADGui.Selection.setPreselection(obj, face)
    element = (selected(), FreeCADGui.Selection.getPreselection().ObjectName)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.clearPreselection()
    FreeCADGui.Selection.addSelection(doc.Name, "Plate")
    during = (selected(), stage(vp))
    landed = wait_landed(vp)
    pump(1.0)
    note("INFO while the fill was out (stage %r): the element named gave selection %s,"
         " preselection %r; the tree's selection %s; after the landing %s"
         % (during[1], element[0], element[1], during[0], selected()))
    check("an element named while the fill is out is refused by the selection",
          "Plate" not in element[0], "selection %s, preselection %r" % element)
    xy = tuple(int(c) for c in view.getPointOnViewport(
        FreeCAD.Vector(PITCH * 1.5 + 0.06, PITCH * 1.5 + 0.06, 2.0)))
    c = colour(image(view, os.path.join(OUT, "selected.png")), xy)
    check("the plate selected as the tree does while the fill is out is kept, and drawn in"
          " the selection colour after the landing",
          "Plate" in during[0] and landed and "Plate" in selected()
          and c is not None and green(c), "selection %s, pixel %s" % (selected(), c))
    picked = view.getObjectInfo(xy)
    check("after the landing the plate is pickable again",
          picked is not None and picked.get("Object") == "Plate", picked)
    vb = vp.getBoundingBox() if hasattr(vp, "getBoundingBox") else None
    sb = shapes[EDITS].BoundBox
    check("the landed picture is the new shape",
          vb is not None and abs(vb.XLength - sb.XLength) < 0.5, "visual %s, shape %s"
          % (vb, sb))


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
