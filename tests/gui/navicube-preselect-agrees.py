"""What the highlight shows under the navigation cube is what a click there
does (register 693).

A press on one of the cube's faces or buttons goes to the cube
(NaviCubeImplementation::mousePressed takes it), but a plain move there went
on to the scene, which preselected what lies under the cube: a sketch vertex
showed as preselected while a click on it turned the view instead (found in
register 689, where a wider task panel put a sketch point under the cube).
Ruled: where a cube face or button would take the press, the cube is what is
highlighted and no scene item is preselected under it; elsewhere in the
cube's square the scene picks as before.

Claims, on a box that fills the view (seen from the top) and on a sketch in
edit with a point under the middle of the cube:
  - (control) the cube is shown, and the view's middle is clear of it;
  - (control) hovering the view's middle preselects the box;
  - moving from there onto the middle of the cube (its top face): nothing
    in the scene is preselected;
  - (control) a click there selects nothing in the scene;
  - the square's points off the faces and buttons still pick the scene: on
    a 12 px grid over the square some hover to the box, not all (before the
    fix all of them did: 121 of 121; after, 77);
  - (control) in the sketch, hovering a point at the view's middle
    preselects it;
  - moving from there onto the point under the cube: no sketch element is
    preselected;
  - (control) a click there selects nothing in the sketch.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import cube_box, in_view_clear_of_cube  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "CubePreselect"
V = FreeCAD.Vector
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def view3d():
    return FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor")[0]


def gl():
    return view3d().graphicsView().viewport()


def win():
    return FreeCADGui.getMainWindow().windowHandle()


def to_window(x, y):
    """A viewport point (origin top left) in the main window's coordinates"""
    g = gl().mapToGlobal(QtCore.QPoint(int(x), int(y)))
    return FreeCADGui.getMainWindow().mapFromGlobal(g)


def move(x, y):
    QtTest.QTest.mouseMove(win(), to_window(x, y))
    settle(0.05)


def glide(a, b, steps=12):
    """The pointer from viewport point a to b in small moves, as a hand
    moves it"""
    for i in range(steps + 1):
        move(a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)
    settle(0.4)


def click(x, y):
    p = to_window(x, y)
    settle(0.8)  # past the double-click interval
    QtTest.QTest.mousePress(win(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, p)
    settle(0.1)
    QtTest.QTest.mouseRelease(win(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, p)
    settle(0.8)


def preselected():
    """(object name, sub-element names); ("", []) when nothing is"""
    p = FreeCADGui.Selection.getPreselection()
    if p is None or not p.ObjectName:
        return ("", [])
    return (p.ObjectName, list(p.SubElementNames))


def selected():
    return [(s.ObjectName, list(s.SubElementNames)) for s in FreeCADGui.Selection.getSelectionEx("*")]


def middles():
    """The view's middle and the cube's middle, viewport points"""
    box = cube_box(view3d())
    mid = (gl().width() // 2, gl().height() // 2)
    if box is None:
        return mid, None, None
    return mid, ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2), box


def world_at(x, y):
    """The world point on the view's focal plane under viewport point (x, y)"""
    r = gl().devicePixelRatioF() or 1.0
    h = view3d().getSize()[1]
    return view3d().getPoint(int(round(x * r)), int(round(h - 1 - y * r)))


def count_square(box, name):
    """INFO: how many points of the cube's square, on a 12 px grid, hover to
    a preselection of name"""
    hits = total = 0
    for y in range(box[1] + 2, box[3] - 1, 12):
        for x in range(box[0] + 2, box[2] - 1, 12):
            move(x, y)
            settle(0.03)
            total += 1
            if preselected()[0] == name:
                hits += 1
    return hits, total


def run():
    try:
        import Part

        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument(DOC)
        box = doc.addObject("Part::Box", "Box")
        box.Length = box.Width = 100
        box.Height = 1
        box.Placement.Base = V(-50, -50, -1)
        doc.recompute()
        settle(1.0)
        view3d().viewTop()
        view3d().fitAll()
        # the box past every edge of the view, in a wide one too
        w, h = gl().width(), gl().height()
        view3d().getCameraNode().height.setValue(80.0 * min(1.0, h / w))
        settle(1.0)
        gl().setFocus()
        mid, cube, sq = middles()
        if not check("(control) the cube is shown, the view's middle clear of it",
                     cube is not None and in_view_clear_of_cube(view3d(), [mid])[0],
                     (mid, sq)):
            finish()
            return
        note("INFO the view %dx%d, its middle %s, the cube's square %s, its middle %s"
             % (gl().width(), gl().height(), mid, sq, cube))
        glide((mid[0] - 20, mid[1] + 20), mid)
        check("(control) hovering the view's middle preselects the box",
              preselected()[0] == "Box", preselected())
        glide(mid, cube, steps=30)
        check("moving from there onto the cube's middle (a face): nothing in the scene "
              "is preselected", preselected()[0] == "", preselected())
        FreeCADGui.Selection.clearSelection()
        click(*cube)
        check("(control) a click there selects nothing in the scene", selected() == [],
              selected())
        hits, total = count_square(sq, "Box")
        check("the cube's square off its faces and buttons still picks the scene: some of "
              "its points preselect the box, not all", 0 < hits < total,
              "%d of %d" % (hits, total))
        glide(cube, mid, steps=30)
        doc.removeObject("Box")
        doc.recompute()
        settle(0.5)

        # a sketch in edit, a point at the view's middle and one under the cube
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        doc.recompute()
        FreeCADGui.getDocument(DOC).setEdit(sk)
        settle(1.5)
        view3d().viewTop()
        settle(0.5)
        gl().setFocus()
        mid, cube, sq = middles()
        a = world_at(*mid)
        b = world_at(*cube)
        sk.addGeometry(Part.Point(V(a.x, a.y, 0)), False)
        sk.addGeometry(Part.Point(V(b.x, b.y, 0)), False)
        doc.recompute()
        settle(1.0)
        note("INFO the sketch points at %s (the view's middle %s) and %s (the cube's "
             "middle %s)" % (tuple(round(c, 3) for c in (a.x, a.y)), mid,
                             tuple(round(c, 3) for c in (b.x, b.y)), cube))
        glide((mid[0] - 20, mid[1] + 20), mid)
        pre = preselected()
        check("(control) in the sketch, hovering the point at the view's middle "
              "preselects it", pre[0] == "Sketch" and any("vertex" in s.lower() for s in pre[1]),
              pre)
        glide(mid, cube, steps=30)
        check("moving from there onto the point under the cube: no sketch element is "
              "preselected", preselected()[0] == "", preselected())
        FreeCADGui.Selection.clearSelection()
        click(*cube)
        check("(control) a click there selects nothing in the sketch", selected() == [],
              selected())
        FreeCADGui.getDocument(DOC).resetEdit()
        settle(0.5)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        gd = FreeCADGui.getDocument(DOC)
        if gd and gd.getInEdit() is not None:
            gd.resetEdit()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
