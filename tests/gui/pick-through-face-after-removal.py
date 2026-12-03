"""The pick through a face outlives an object leaving the body.

Found 2026-12-04 while a datum point of PartDesign was given the pick through
a face: once an object had left a body -- deleted, the undo of its creation,
moved to another body -- no datum of that body was picked through a face any
more, to the end of the session; hiding and showing the datum brought it
back. Adding an object, a recompute, hiding and showing the body, an object
outside the body coming and going did not lose it. Measured on the pick code
of 04af8fb001 with the body's origin point behind the face of a 100 box.

The render cache keeps the path to each node picked through what is in front
(and to each picked late, a datum plane's face) and asks them by themselves.
A body takes its other children out and puts them back when one leaves; Coin
cuts a kept path at a node taken out, and a path cut short was taken for
dead. Nothing captured it again, the datum being drawn from caches that were
whole. A path cut short is walked on now along the nodes it was captured
with (SoFCRenderCacheManager.cpp, livePickPaths()).

Claims, by the user's steps -- the pointer moved and clicked through the
window (QTest), preselection read before the click, selection after. A body,
its origin's point and X axis shown, inside its 100 box:
  - fresh, the point and the axis are picked through the box's face;
  - and after each of: a datum line added to the body and removed; one added
    in a transaction and undone, redone, undone again; a feature added and
    removed; a datum line moved to another body. Before each the datum is
    hidden and shown, which put the pick right on the old code too: each
    claim fails by itself there, not by the one before;
  - a datum plane of the origin is picked by its face, the box hidden, after
    a removal too (the paths picked late are kept the same way);
  - a datum point of Part behind the face, deleted with an undo to bring it
    back: the face is picked on its place; undone: the point again; moved
    into a group (App::Part) and out again: the point; deleted for good: the
    face;
  - a second view opened beside the first: picked in the first as before.

Not seen from here, so not claimed: that the cache lets go of a deleted
object's nodes at the next pick through a face.

Needs the renderer, so a screen: under QT_QPA_PLATFORM=offscreen it says
SKIP.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
DOC = "PickAfterRemoval"
V = FreeCAD.Vector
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


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def doc():
    return FreeCAD.getDocument(DOC)


def to_window(x, y):
    height = view().getSize()[1]
    w = view().graphicsView()
    local = QtCore.QPoint(int(round(x)), int(round(height - 1 - y)))
    g = w.viewport().mapToGlobal(local) if hasattr(w, "viewport") else w.mapToGlobal(local)
    return mw().mapFromGlobal(g)


def move(x, y):
    win = mw().windowHandle()
    QtTest.QTest.mouseMove(win, to_window(x + 40, y + 40))
    pump(10)
    QtTest.QTest.mouseMove(win, to_window(x + 1, y))
    pump(10)
    QtTest.QTest.mouseMove(win, to_window(x, y))
    pump(30)


def click(x, y):
    win = mw().windowHandle()
    p = to_window(x, y)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(10)
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(60)


def preselection():
    sel = FreeCADGui.Selection.getPreselection()
    try:
        if not sel.Object:
            return ""
        return "%s.%s" % (sel.ObjectName, ".".join(sel.SubElementNames))
    except Exception:
        return ""


def selection():
    return ["%s.%s" % (s.ObjectName, ".".join(s.SubElementNames))
            for s in FreeCADGui.Selection.getSelectionEx("", 0)]


def pick(point, dx=0, dy=0):
    """Move to a point of the model (and so many pixels beside it), read the
    preselection, click, read the selection; the selection cleared first."""
    FreeCADGui.Selection.clearSelection()
    pump(10)
    x, y = view().getPointOnViewport(point)
    x, y = int(round(x)) + dx, int(round(y)) + dy
    move(x, y)
    pre = preselection()
    click(x, y)
    sel = selection()
    FreeCADGui.Selection.clearSelection()
    pump(10)
    return pre, sel, (x, y)


def is_object(text, name):
    return ("." + name + ".") in ("." + text + ".")


def both(pre, sel, name):
    return is_object(pre, name) and len(sel) == 1 and is_object(sel[0], name)


AXIS_AT = V(25, 0, 0)
PLANE_AT = V(6, 6, 0)


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note("SKIP the pick through a face outlives an object leaving the body | the platform "
             "is offscreen: no render engine draws there, and the pick goes along paths it "
             "keeps; run on a screen (xvfb is one)")
        STEPS[:] = []
        return
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    VIEW.SetBool("EnablePreselection", True)
    mw().showNormal()
    mw().setGeometry(QtCore.QRect(40, 40, 1000, 700))
    pump(30)
    mw().activateWindow()
    for dock in mw().findChildren(QtWidgets.QDockWidget):
        dock.hide()
    pump(30)
    d = FreeCAD.newDocument(DOC)
    d.UndoMode = 1
    body = d.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 100
    box.Placement.Base = V(-40, -65, -50)
    d.recompute()
    body.Origin.ViewObject.Visibility = True
    for feature in body.Origin.OriginFeatures:
        feature.ViewObject.Visibility = feature.Role in ("Origin", "X_Axis")
        S[feature.Role] = feature.Name
    d.recompute()
    pump(30)
    view().setCameraType("Orthographic")
    pump(30)
    view().viewIsometric()
    view().fitAll()
    pump(120)
    size = view().getSize()
    note("INFO view %dx%d, PickRadius %s" % (size[0], size[1], VIEW.GetFloat("PickRadius", 5.0)))


def datums():
    """What a move and a click give on the origin's point and on its X axis."""
    p = pick(V(0, 0, 0))
    a = pick(AXIS_AT)
    ok = both(p[0], p[1], S["Origin"]) and both(a[0], a[1], S["X_Axis"])
    return ok, "point: pre %s, sel %s at %s; axis: pre %s, sel %s at %s" % (p + a)


def heal():
    for role in ("Origin", "X_Axis"):
        doc().getObject(S[role]).ViewObject.Visibility = False
    pump(60)
    for role in ("Origin", "X_Axis"):
        doc().getObject(S[role]).ViewObject.Visibility = True
    pump(60)


def after(what, fn):
    heal()
    ok, detail = datums()
    if not ok:
        note("SKIP after %s | the point and the axis are not picked through the face before it "
             "(%s)" % (what, detail))
        return
    fn()
    doc().recompute()
    pump(80)
    ok, detail = datums()
    check("after %s the origin's point and axis are picked through the box's face" % what,
          ok, detail)


def fresh():
    ok, detail = datums()
    check("fresh, the origin's point and axis are picked through the box's face", ok, detail)


def leaving():
    d = doc()
    body = d.getObject("Body")

    def add_remove():
        o = body.newObject("PartDesign::Line", "Line")
        d.recompute()
        pump(60)
        d.removeObject(o.Name)
    after("a datum line is added to the body and removed", add_remove)

    def add_undo():
        d.openTransaction("a line")
        body.newObject("PartDesign::Line", "Undone")
        d.recompute()
        d.commitTransaction()
        pump(60)
        d.undo()
    after("a datum line is added and that undone", add_undo)
    after("that is redone", d.redo)
    after("it is undone again", d.undo)

    def feature():
        o = body.newObject("PartDesign::AdditiveCylinder", "Cylinder")
        o.Radius = 5
        o.Height = 5
        o.Placement.Base = V(40, 0, 50)
        d.recompute()
        pump(60)
        d.removeObject(o.Name)
    after("a feature is added to the body and removed", feature)

    def between():
        other = d.addObject("PartDesign::Body", "Body2")
        o = body.newObject("PartDesign::Line", "Moved")
        d.recompute()
        pump(60)
        body.removeObject(o)
        other.addObject(o)
    after("a datum line is moved to another body", between)


def late():
    """A datum plane is picked by its face after everything else: late."""
    d = doc()
    body = d.getObject("Body")
    plane = d.getObject(S["XY_Plane"])
    plane.ViewObject.Visibility = True
    d.getObject("Box").ViewObject.Visibility = False
    pump(80)
    try:
        pre, sel, pos = pick(PLANE_AT)
        if not both(pre, sel, plane.Name):
            note("SKIP a datum plane picked by its face after a removal | it is not picked by "
                 "its face before (pre %s, sel %s at %s)" % (pre, sel, pos))
            return
        o = body.newObject("PartDesign::Line", "LateLine")
        d.recompute()
        pump(60)
        d.removeObject(o.Name)
        d.recompute()
        pump(80)
        pre, sel, pos = pick(PLANE_AT)
        check("after a datum line is added to the body and removed, a datum plane of the "
              "origin is picked by its face", both(pre, sel, plane.Name),
              "pre %s, sel %s at %s" % (pre, sel, pos))
    finally:
        plane.ViewObject.Visibility = False
        d.getObject("Box").ViewObject.Visibility = True
        pump(60)


def second_view():
    """Last: the second view stays open to the end."""
    views = lambda: len(FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor"))
    area = mw().findChild(QtWidgets.QMdiArea)
    first = area.activeSubWindow()
    heal()
    ok, detail = datums()
    if not ok:
        note("SKIP a second view | the point and the axis are not picked before it (%s)" % detail)
        return
    FreeCADGui.runCommand("Std_ViewCreate")
    pump(150)
    if views() != 2 or first is None:
        note("SKIP a second view | it was not opened (%d views)" % views())
        return
    area.setActiveSubWindow(first)
    pump(100)
    view().viewIsometric()
    view().fitAll()
    pump(120)
    size = view().getSize()
    ok, detail = datums()
    check("with a second view opened beside it, the origin's point and axis are picked through "
          "the box's face in the first", ok, detail + "; the first view %dx%d" % (size[0], size[1]))


def gone():
    """A datum point of Part behind the face: deleted, undone, moved, deleted."""
    d = doc()
    at = V(15, -22, 12)
    d.openTransaction("a point")
    point = d.addObject("Part::DatumPoint", "PartPoint")
    point.Placement.Base = at
    d.recompute()
    d.commitTransaction()
    pump(80)
    # A point made at this place of the test is, in about one run of five on
    # Linux, not picked through the face at all -- not at once and not in 20
    # tries, with this fix and on the code before it alike (2026-12-04). In
    # such a run nothing captures the new point's path for the pick through
    # a face; why is not known, and it is another defect than the one
    # claimed here. So the point is asked up to 20 times, a tenth of a second
    # apart, how often is written every run, and its claims SKIP when it is
    # never picked. The day that defect is fixed the SKIP is to become a
    # claim: a point just made is picked through the face.
    first = None
    for tries in range(1, 21):
        pre, sel, pos = pick(at)
        if first is None:
            first = "pre %s, sel %s" % (pre, sel)
        if both(pre, sel, "PartPoint"):
            break
        pump(10)
    note("INFO a datum point of Part just made behind the face: picked through it at try %d of "
         "20; the first answer was %s" % (tries, first))
    if not both(pre, sel, "PartPoint"):
        note("SKIP a datum point of Part deleted and brought back | the point just made is not "
             "picked through the face in 20 tries (pre %s, sel %s at %s): another defect than "
             "the one claimed here, on the code before this fix too, about one run in five on "
             "Linux, being traced" % (pre, sel, pos))
        return
    face = lambda pre, sel: (".Box.Face" in pre and len(sel) == 1 and "Face" in sel[0]
                             and ".Box." in sel[0])
    d.openTransaction("delete")
    d.removeObject("PartPoint")
    d.commitTransaction()
    d.recompute()
    pump(80)
    pre, sel, pos = pick(at)
    check("a datum point of Part deleted, an undo to bring it back: the box's face is picked "
          "on its place", face(pre, sel), "pre %s, sel %s at %s" % (pre, sel, pos))
    d.undo()
    d.recompute()
    pump(80)
    pre, sel, pos = pick(at)
    check("the deletion undone: the point is picked through the box's face again",
          both(pre, sel, "PartPoint"), "pre %s, sel %s at %s" % (pre, sel, pos))
    group = d.addObject("App::Part", "Group")
    d.recompute()
    pump(60)
    group.addObject(d.getObject("PartPoint"))
    d.recompute()
    pump(80)
    pre, sel, pos = pick(at)
    check("moved into a group: the point is picked through the box's face",
          both(pre, sel, "PartPoint"), "pre %s, sel %s at %s" % (pre, sel, pos))
    group.removeObject(d.getObject("PartPoint"))
    d.recompute()
    pump(80)
    pre, sel, pos = pick(at)
    check("moved out of the group again: the point is picked through the box's face",
          both(pre, sel, "PartPoint"), "pre %s, sel %s at %s" % (pre, sel, pos))
    d.UndoMode = 0
    d.removeObject("PartPoint")
    d.recompute()
    pump(80)
    pre, sel, pos = pick(at)
    check("deleted for good: the box's face is picked on its place", face(pre, sel),
          "pre %s, sel %s at %s" % (pre, sel, pos))
    ok, detail = datums()
    check("and the origin's point and axis are picked through the box's face still", ok, detail)


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, fresh, leaving, late, gone, second_view]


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
