"""Each view of a sketch edit draws the grid for its own camera, and a point
snaps to the grid of the view it is placed in (register 474, ShaderGrid.md
sec 4.1 and 10).

The grid was one lattice for the whole session, sized for ONE camera: a
camera sensor on the view the edit started in, and createGrid() reading that
view. A second view of the edit, zoomed differently, drew the first view's
grid -- too dense or too sparse for it, and only over the part of it the
first view's lattice reached -- and grid snapping used that view's step
whatever view the pointer was in.

Two views of one edit (the edit shared, PerViewEdit off), both orthographic,
looking down on the sketch: A at a height of 100 mm, B at 1000, so B's step is
ten times A's by the Sketcher's rule (register 1374: GridSize 10 times 1, 2 or
5 and a power of ten, the smallest not finer than view size / lines, lines =
the view's larger side in pixels / 15): 5 and 50 mm in views of 700 pixels. The grid drawn solid
red and opaque, so its lines are found in the view's own frame: along a row
of pixels clear of the sketch and its axes, the gap between grid lines, in
model units.

  1. the instrument: view A's step is read from its frame (before the change
     too: A is the view the grid was made for);
  2. A draws A's step;
  3. B draws B's step, along a row of its frame away from the middle (before:
     A's lattice, a patch 1.5 times A's view, at B's middle);
  4. a point placed in B, a tenth of B's step off a node of its grid in x and y,
     snaps to that node: B's step. On A's step it would go to a node of its own
     near by, or stay where it was put.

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
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:
    from PySide2 import QtTest
    from PySide2.QtWidgets import QOpenGLWidget

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SketchGridPerView"
V = FreeCAD.Vector

GENERAL = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/General")
SNAP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/Snap")
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
SET = {
    (GENERAL, "Int"): {"GridLinePattern": 0xFFFF, "GridDivLinePattern": 0xFFFF,
                       "GridLineWidth": 1, "GridDivLineWidth": 1,
                       "GridNumberSubdivision": 10, "GridTransparency": 0,
                       "GridSizePixelThreshold": 15},
    (GENERAL, "Unsigned"): {"GridLineColor": 0xFF0000FF, "GridDivLineColor": 0xFF0000FF},
    (SNAP, "Bool"): {"Snap": True, "SnapToGrid": True, "SnapToObjects": False},
    (VIEW, "Bool"): {"PerViewEdit": False},
}
HEIGHTS = {"A": 100.0, "B": 1000.0}
STATE = {"shot": 0}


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


def expected_step(view, grid=10.0, threshold=15):
    """the Sketcher's auto spacing for this view's camera: from the view
    volume's larger side over the lines its larger pixel side holds"""
    w, h = view.getSize()
    # ViewerContext::getMaxDimension(): the camera's height, times the
    # aspect in a wide view (in a tall one it stays the camera's height)
    height = view.getCameraNode().height.getValue()
    size = height * max(1.0, w / float(h))
    lines = max(w, h) // threshold
    return one_two_five(size / lines, grid)


def frame(view, tag):
    activate(view)
    view.redraw()
    settle(300)
    STATE["shot"] += 1
    path = os.path.join(OUT, "%02d-%s.png" % (STATE["shot"], tag))
    view.saveRenderDump(path, "renderer")
    return QtGui.QImage(path)


def drawn_step(view, tag):
    """the gap between the grid's red lines along a row of the view's frame,
    in model units; None if fewer than four lines are found"""
    img = frame(view, tag)
    if img.isNull():
        return None, "no frame"
    w, h = img.width(), img.height()
    # a row of pixels that crosses the vertical lines without running along
    # a horizontal one: the first, from a fifth of the way down, whose red
    # covers less than half of it
    xs = []
    for row in range(int(h * 0.2), int(h * 0.45), 3):
        found, run, reds = [], None, 0
        for x in range(w):
            c = QtGui.QColor(img.pixel(x, row))
            # red over the background: the backend's antialiased lines blend
            red = c.red() > 150 and c.red() - max(c.green(), c.blue()) > 80
            reds += red
            if red and run is None:
                run = x
            elif not red and run is not None:
                found.append((run + x - 1) / 2.0)
                run = None
        if reds < w / 2 and len(found) >= 4:
            xs = found
            break
    if len(xs) < 4:
        return None, "%d lines" % len(xs)
    gaps = sorted(b - a for a, b in zip(xs, xs[1:]))
    gap = gaps[len(gaps) // 2]
    per_px = visible(view)[1] / float(h)
    return gap * per_px, "%d lines, %.1f px apart" % (len(xs), gap)


def place_point(view, sk, p):
    """a point placed with the pointer in view, at model point p; where it
    landed"""
    activate(view)
    gl = gl_widget(view)
    n = len(sk.Geometry)
    FreeCADGui.runCommand("Sketcher_CreatePoint")
    settle(300)
    pos = view_point(view, *view.getPointOnViewport(p))
    QtTest.QTest.mouseMove(gl, pos - QtCore.QPoint(3, 3))
    settle(100)
    QtTest.QTest.mouseMove(gl, pos)
    settle(200)
    QtTest.QTest.mouseClick(gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    settle(500)
    QtTest.QTest.keyClick(gl, QtCore.Qt.Key_Escape)
    settle(300)
    sk.Document.recompute()
    if len(sk.Geometry) <= n:
        return None
    g = sk.Geometry[n]
    return (round(g.X, 3), round(g.Y, 3))


def run():
    kept = set_prefs()
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1400, 900)
        settle(1000)
        import Part
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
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
        look(a, HEIGHTS["A"])
        look(b, HEIGHTS["B"])
        activate(a)
        GENERAL.SetBool("ShowGrid", True)
        GENERAL.SetBool("GridAuto", True)
        sk.ViewObject.GridSize = 10
        gdoc.setEdit(sk.Name)
        settle(2000)
        # the edit may set its own camera: put the two back
        look(a, HEIGHTS["A"])
        look(b, HEIGHTS["B"])
        settle(800)
        want = {"A": expected_step(a), "B": expected_step(b)}
        note("INFO view sizes A %r B %r, expected steps %r" % (a.getSize(), b.getSize(), want))
        got = {}
        for tag, v in (("A", a), ("B", b)):
            got[tag] = drawn_step(v, "view-" + tag)
            note("INFO view %s drawn: %r" % (tag, got[tag]))
        # the edit's own view draws its grid across its frame, before the
        # change too: the instrument
        check("the instrument: view A's grid step is read from its frame",
              got["A"][0] is not None, got["A"])
        if got["A"][0] is not None:
            check("view A draws its own camera's step (%g mm)" % want["A"],
                  abs(got["A"][0] - want["A"]) <= 0.15 * want["A"], (want["A"], got["A"]))
        check("view B draws its own camera's step (%g mm) across its frame" % want["B"],
              got["B"][0] is not None and abs(got["B"][0] - want["B"]) <= 0.15 * want["B"],
              (want["B"], got["B"]))
        # snap: a tenth of the step off B's node (100, 200), be the step 20, 50 or 100. A
        # fifth of it is what snaps, and in a small view a pixel is 2 mm of that
        off = want["B"] / 10
        landed = place_point(b, sk, V(100 + off, 200 - off, 0))
        note("INFO the point placed in view B landed at %r" % (landed,))
        check("a point placed in view B snaps to B's grid: (100, 200)",
              landed == (100.0, 200.0), landed)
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
