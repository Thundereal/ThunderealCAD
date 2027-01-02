"""Points snap to the grid's lines only while the grid is shown (register 1631).

With "Snap to grid" on, a point went to the nearest grid line whether the
sketch's grid was drawn or not: pulled to lines nobody sees. Two views of one
edit, looking down on the sketch, in each of them a point placed a seventh of
the grid's step off a node:

  1. the instrument: with the grid shown, the point goes to the node;
  2. with the grid hidden it stays where it is put, in both views;
  3. ... and so does a point that is dragged there;
  4. what is no grid goes on: a point on the X axis is held on the axis, and
     is not moved along it;
  5. the grid shown again while the tool runs: the next point goes to the node.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout); registered in ctest by tests/gui/CMakeLists.txt.
"""
import math
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:
    from PySide2 import QtTest
    from PySide2.QtWidgets import QOpenGLWidget

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import move_pointer, view_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SketchSnapShownGrid"
V = FreeCAD.Vector

GENERAL = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/General")
SNAP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/Snap")
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
# A wide grid, so that a fifth of its step is some pixels: what a point is moved by
# The grid counts the screen's pixels, the pointer goes by points: on a screen of 2x
# the lines stand as many points apart only with twice the pixels.
THRESHOLD = round(40 * FreeCADGui.getMainWindow().devicePixelRatioF())
SET = {
    (GENERAL, "Int"): {"GridSizePixelThreshold": THRESHOLD},
    (SNAP, "Bool"): {"Snap": True, "SnapToGrid": True, "SnapToObjects": False},
    (VIEW, "Bool"): {"PerViewEdit": False},
}
HEIGHTS = {"A": 100.0, "B": 1000.0}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=500):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def set_prefs():
    kept = []
    for (grp, kind), values in SET.items():
        for k, v in values.items():
            had = getattr(grp, "Get" + kind)(k, *((0,) if kind != "Bool" else (False,)))
            # a key not stored before is removed after, never written back
            probe = getattr(grp, "Get" + kind)(k, *((12345,) if kind != "Bool" else (True,)))
            stored = probe == had
            kept.append((grp, kind, k, had if stored else None))
            getattr(grp, "Set" + kind)(k, v)
    return kept


def restore_prefs(kept):
    for grp, kind, k, v in kept:
        if v is None:
            getattr(grp, "Rem" + kind)(k)
        else:
            getattr(grp, "Set" + kind)(k, v)


def activate(view):
    FreeCADGui.getMainWindow().setActiveWindow(view)
    settle(150)


def views3d(gdoc):
    return gdoc.mdiViewsOfType("Gui::View3DInventor")


def gl_widget(view):
    w = view.graphicsView()
    found = w.findChildren(QOpenGLWidget)
    return found[0] if found else (w if isinstance(w, QOpenGLWidget) else None)


def look(view, height):
    view.setCameraType("Orthographic")
    view.viewTop()
    cam = view.getCameraNode()
    cam.position.setValue(0, 0, 100)
    cam.height.setValue(height)
    view.redraw()


def visible(view):
    """the view volume's width and height in model units: an orthographic
    camera's height is the volume's height in a wide view; in a tall one
    (Coin's ADJUST_CAMERA) it is the width, and the height is that over the
    aspect"""
    w, h = view.getSize()
    height = view.getCameraNode().height.getValue()
    aspect = w / float(h)
    return (height * aspect, height) if aspect >= 1 else (height, height / aspect)


def one_two_five(finest, spacing=10.0):
    """automatic spacing (1374): the smallest of the spacing times 1, 2 or 5 and a
    power of ten that is not finer than the finest step the view allows"""
    power = spacing * 10.0 ** (math.floor(math.log10(finest / spacing)) - 1)
    return next(s for e in range(4) for s in (m * 10 ** e * power for m in (1, 2, 5))
                if s >= finest * (1 - 1e-4))


def expected_step(view, grid=10.0, threshold=THRESHOLD):
    """the Sketcher's auto spacing for this view's camera: from the view
    volume's larger side over the lines its larger pixel side holds"""
    w, h = view.getSize()
    # ViewerContext::getMaxDimension(): the camera's height, times the
    # aspect in a wide view (in a tall one it stays the camera's height)
    height = view.getCameraNode().height.getValue()
    size = height * max(1.0, w / float(h))
    lines = max(w, h) // threshold
    return one_two_five(size / lines, grid)


def pixel(view, p):
    return view_point(view, *view.getPointOnViewport(p))


def per_pixel(view):
    """a pixel in model units"""
    return 100.0 / (pixel(view, V(100, 0, 0)).x() - pixel(view, V(0, 0, 0)).x())


def model(view, pos):
    """the sketch point under a pixel, to a pixel"""
    here, per = pixel(view, V(0, 0, 0)), per_pixel(view)
    return (round((pos.x() - here.x()) * per, 3), round((here.y() - pos.y()) * per, 3))


def under_pointer():
    """the element that is preselected, by its name"""
    picked = FreeCADGui.Selection.getPreselection()
    names = picked.SubElementNames if picked else ()
    return names[0].split(".")[-1] if names else ""


def point_to(view, pos, element=None):
    """The pointer goes to pos; where an element is to be under it, until it is"""
    gl = gl_widget(view)
    move_pointer(gl, pos - QtCore.QPoint(3, 3))
    settle(100)
    move_pointer(gl, pos)
    settle(200)
    if element:
        end = time.monotonic() + 5
        while under_pointer() != element and time.monotonic() < end:
            move_pointer(gl, pos)
            settle(100)
        check("the instrument: the pointer finds %s" % element, under_pointer() == element,
              repr(under_pointer()))
    return gl


def place(view, sk, p, element=None):
    """a click of the running point tool at model point p: where the point is,
    and where the pointer was"""
    n = len(sk.Geometry)
    pos = pixel(view, p)
    gl = point_to(view, pos, element)
    QtTest.QTest.mouseClick(gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    settle(500)
    if len(sk.Geometry) <= n:
        return None, model(view, pos)
    g = sk.Geometry[n]
    return (round(g.X, 3), round(g.Y, 3)), model(view, pos)


def tool(view, on):
    if on:
        activate(view)
        FreeCADGui.runCommand("Sketcher_CreatePoint")
    else:
        QtTest.QTest.keyClick(gl_widget(view), QtCore.Qt.Key_Escape)
    settle(300)


def drag(view, sk, index, p):
    """point `index` pulled to model point p by the pointer"""
    activate(view)
    g = sk.Geometry[index]
    start, pos = pixel(view, V(g.X, g.Y, 0)), pixel(view, p)
    gl = point_to(view, start, "vertex%d" % (index + 1))  # points only; small: in edit
    QtTest.QTest.mousePress(gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, start)
    settle(100)
    for k in range(1, 9):
        move_pointer(gl, start + (pos - start) * k / 8, QtCore.Qt.LeftButton)
        settle(60)
    QtTest.QTest.mouseRelease(gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    settle(400)
    g = sk.Geometry[index]
    return (round(g.X, 3), round(g.Y, 3)), model(view, pos)


def near(a, b, tol):
    return a is not None and abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol


def run():
    kept = set_prefs()
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1400, 900)
        settle(1000)
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        settle(500)
        a = views3d(gdoc)[0]
        activate(a)
        FreeCADGui.runCommand("Std_ViewCreate")
        settle(800)
        if len(views3d(gdoc)) != 2:
            note("ABORT no second 3D view")
            return
        b = views3d(gdoc)[1]
        FreeCADGui.runCommand("Std_TileWindows")
        settle(800)
        GENERAL.SetBool("ShowGrid", True)
        GENERAL.SetBool("GridAuto", True)
        sk.ViewObject.GridSize = 10
        gdoc.setEdit(sk.Name)
        settle(2000)
        look(a, HEIGHTS["A"])
        look(b, HEIGHTS["B"])
        settle(800)
        step = {"A": expected_step(a), "B": expected_step(b)}
        # the pointer's place is known to a pixel; the grid moves a point by more
        tol = {k: 1.6 * per_pixel(v) for k, v in (("A", a), ("B", b))}
        note("INFO the grid's steps: %r; a point's place is known to %r" % (step, tol))
        if not all(tol[k] < 0.1 * step[k] for k in step):
            note("ABORT the views are too small to tell a snapped point from another")
            return
        views = {"A": a, "B": b}
        # a node of each view's grid, clear of the other points and the axes, and not
        # far from the middle up and down: the views are wide
        node = {k: (2 * step[k], step[k]) for k in views}
        for shown in (True, False):
            GENERAL.SetBool("ShowGrid", shown)
            settle(300)
            for tag, view in views.items():
                off, sign = step[tag] * 0.14, 1 if shown else -1
                x, y = sign * node[tag][0], sign * node[tag][1]
                tool(view, True)
                got, asked = place(view, sk, V(x + off, y - off, 0))
                tool(view, False)
                if shown:
                    check("the instrument: with the grid shown a point in view %s goes to "
                          "the grid" % tag, near(got, (x, y), 1e-6), (got, "pointer", asked))
                else:
                    check("with the grid hidden a point in view %s stays where it is put" % tag,
                          near(got, asked, tol[tag]), (got, "pointer", asked))
        off = step["A"] * 0.14
        last = len(sk.Geometry) - 2
        x, y = -3 * step["A"], step["A"]
        got, asked = drag(a, sk, last, V(x + off, y - off, 0))
        check("with the grid hidden a point that is dragged stays where it is let go",
              near(got, asked, tol["A"]), (got, "pointer", asked))
        GENERAL.SetBool("ShowGrid", True)
        settle(300)
        got, asked = drag(a, sk, last, V(x - step["A"] + off, y - off, 0))
        check("the instrument: with the grid shown a dragged point goes to the grid",
              near(got, (x - step["A"], y), 1e-6), (got, "pointer", asked))

        GENERAL.SetBool("ShowGrid", False)
        SNAP.SetBool("SnapToObjects", True)
        settle(300)
        x = 3 * step["A"]
        tool(a, True)
        got, asked = place(a, sk, V(x + off, 0, 0), "H_Axis")
        check("with the grid hidden the X axis still holds a point", got is not None
              and abs(got[1]) < 1e-9, (got, "pointer", asked))
        check("... and does not move it along", got is not None
              and abs(got[0] - asked[0]) <= tol["A"], (got, "pointer", asked))
        # the tool goes on
        GENERAL.SetBool("ShowGrid", True)
        settle(300)
        y = step["A"]
        got, asked = place(a, sk, V(x + off, y - off, 0))
        check("the grid shown while the tool runs: the next point goes to the grid",
              near(got, (x, y), 1e-6), (got, "pointer", asked))
        tool(a, False)
        gdoc.resetEdit()
        settle(500)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        restore_prefs(kept)
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
