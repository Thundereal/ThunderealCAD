"""SoFCGrid, drawn by Coin, is each view's own grid (register 474,
docs/ShaderGrid.md sec 5.1).

The node holds only camera-free fields; its GLRender reads the view
volume and draws the lattice Render::GridLevels gives for that camera. So
one node seen by two views zoomed one level apart draws a different step
in each, and nothing in the scene changes as a camera moves.

The Legacy render type at render cache 0 (Coin draws), one SoFCGrid under the scene's root: the
Sketcher's settings (spacing 10, levels on, 15 px), drawn solid and opaque,
its minor lines red and its major ones blue. Two views, orthographic, looking
down, 100 and 1000 mm high. The step each draws is worked out here from its
own camera (register 1374: 10 times 1, 2 or 5 and a power of ten, the smallest
not finer than 15 px), the same in Coin's draw and the render engine's, which
runs this row too:

  1. view A draws its step across its frame (the gap between its lines along
     a row, in model units), and its major lines ten, five or two steps apart,
     at a power of ten;
  2. view B draws its own, ten times A's;
  3. zooming view B in by ten draws A's step there -- with no field of the
     node changed;
  4. view B at five more zooms, each 2.5 times the one before, so that every
     one has another step: that step, and its major lines;
  5. the node adds nothing to the scene's bounding box;
  6. a pick at a grid line finds nothing.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout); registered in ctest by tests/gui/CMakeLists.txt.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from pivy import coin

try:
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:
    from PySide2.QtWidgets import QOpenGLWidget

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SoFCGridCoin"
RED = 0xFF0000FF
BLUE = 0x0000FFFF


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


def views3d(gdoc):
    return gdoc.mdiViewsOfType("Gui::View3DInventor")


def activate(view):
    FreeCADGui.getMainWindow().setActiveWindow(view)
    settle(150)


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


def visible_height(view):
    w, h = view.getSize()
    height = view.getCameraNode().height.getValue()
    aspect = w / float(h)
    return height if aspect >= 1 else height / aspect


def one_two_five(finest, spacing=10.0):
    """automatic spacing (1374): the smallest of the spacing times 1, 2 or 5 and a
    power of ten that is not finer than the finest step the view allows"""
    power = spacing * 10.0 ** (math.floor(math.log10(finest / spacing)) - 1)
    return next(s for e in range(4) for s in (m * 10 ** e * power for m in (1, 2, 5))
                if s >= finest * (1 - 1e-4))


def expected(view, threshold=15):
    """the step, and that of the major lines, for this view's camera"""
    w, h = view.getSize()
    size = view.getCameraNode().height.getValue() * max(1.0, w / float(h))
    step = one_two_five(size / (max(w, h) // threshold))
    return step, 10.0 ** (math.floor(math.log10(step) + 1e-6) + 1)


def lines_along(img, row, colours):
    """where the lines of these colours cross a row of pixels, and how much of
    the row they cover"""
    found, run, covered = [], None, 0
    for x in range(img.width()):
        c = img.pixelColor(x, row)
        r, g, b = c.red(), c.green(), c.blue()
        # over the background: the backend's antialiased lines blend
        hit = ("red" in colours and r > 150 and r - max(g, b) > 80) \
            or ("blue" in colours and b > 150 and b - max(r, g) > 80)
        covered += hit
        if hit and run is None:
            run = x
        elif not hit and run is not None:
            found.append((run + x - 1) / 2.0)
            run = None
    return found, covered


def drawn(view, tag):
    """(the step drawn, the gap between major lines, in model units; the
    detail) from a row of the view's frame"""
    activate(view)
    view.redraw()
    settle(300)
    img = gl_widget(view).grabFramebuffer()
    img.save(os.path.join(OUT, "%s.png" % tag))
    w, h = img.width(), img.height()
    per_px = visible_height(view) / float(h)
    # a row of pixels that crosses the vertical lines without running along
    # a horizontal one: the first, from a fifth of the way down, whose lines
    # cover less than half of it
    for row in range(int(h * 0.2), int(h * 0.45), 3):
        xs, covered = lines_along(img, row, ("red", "blue"))
        if covered < w / 2 and len(xs) >= 4:
            break
    else:
        return None, None, "no row of lines"

    def gap(at):
        gaps = sorted(q - p for p, q in zip(at, at[1:]))
        return gaps[len(gaps) // 2] * per_px if gaps else None

    # the axis at 0 has no line of the grid's: its place counts for the major
    # lines, in the middle of the frame
    majors = sorted(lines_along(img, row, ("blue",))[0] + [(w - 1) / 2.0])
    return gap(xs), gap(majors), "%d lines, %d major" % (len(xs), len(majors) - 1)


def looks_right(name, view, tag):
    step, thick = expected(view)
    got = drawn(view, tag)
    check("%s draws its own camera's step (%g mm)" % (name, step), near(got[0], step), got)
    w, h = view.getSize()
    if thick * 2 < visible_height(view) * w / float(h) * 0.95:
        check("%s: a major line every %g mm" % (name, thick), near(got[1], thick), got)
    return step


def near(got, want):
    return got is not None and abs(got - want) <= 0.15 * want


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1400, 900)
        settle(800)
        doc = FreeCAD.newDocument(DOC)
        # something at the grid's plane: the near and far planes come from the
        # scene's bounds, which the grid stays out of
        box = doc.addObject("Part::Box", "Box")
        box.Length = box.Width = box.Height = 1
        box.Placement.Base = FreeCAD.Vector(-0.5, -0.5, -0.5)
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        settle(500)
        a = views3d(gdoc)[0]
        activate(a)
        FreeCADGui.runCommand("Std_ViewCreate")
        settle(800)
        b = views3d(gdoc)[1]
        FreeCADGui.runCommand("Std_TileWindows")
        settle(800)
        grid = coin.SoType.fromName("SoFCGrid").createInstance()
        if not check("the node type is registered", grid is not None):
            return
        grid.minorColor = RED
        grid.majorColor = BLUE
        grid.minorPattern = 0xFFFF
        root = a.getSceneGraph()
        b.getSceneGraph().addChild(grid)
        before = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(400, 400))
        before.apply(root)
        box0 = before.getBoundingBox()
        root.addChild(grid)
        after = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(400, 400))
        after.apply(root)
        box1 = after.getBoundingBox()
        look(a, 100.0)
        look(b, 1000.0)
        settle(800)
        sa = looks_right("view A", a, "A")
        sb = looks_right("view B", b, "B")
        check("precondition: the two are ten times apart", near(sb, 10 * sa), (sa, sb))
        look(b, 100.0)
        settle(500)
        looks_right("view B zoomed in by ten, the node unchanged,", b, "B-zoomed")
        seen = set()
        for height in (150.0, 375.0, 940.0, 2350.0, 5900.0):
            look(b, height)
            settle(300)
            seen.add(looks_right("view B %g mm high" % height, b, "B-%g" % height))
        check("precondition: those are five different steps", len(seen) == 5, sorted(seen))
        check("the node adds nothing to the scene's bounding box",
              box0.isEmpty() == box1.isEmpty()
              and (box0.isEmpty() or (box0.getMin() == box1.getMin()
                                      and box0.getMax() == box1.getMax())),
              (box0.isEmpty(), box1.isEmpty()))
        # a pick on a grid line (x = 30, one of A's step)
        x, y = a.getPointOnViewport(FreeCAD.Vector(30, 20, 0))
        info = a.getObjectInfo((int(x), int(y)))
        pick = coin.SoRayPickAction(a.getViewer().getSoRenderManager().getViewportRegion())
        pick.setPoint(coin.SbVec2s(int(x), int(y)))
        pick.setRadius(4)
        pick.apply(root)
        check("a pick on a grid line finds nothing", pick.getPickedPoint() is None and not info,
              (info, pick.getPickedPoint() is not None))
        root.removeChild(grid)
        b.getSceneGraph().removeChild(grid)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


# GT_KIND=coin (the default): Coin alone -- the Legacy render type, which the
# render cache setting counts under, at 0 (automatic Coin caching).
# GT_KIND=renderer: the platform's render engine (cache 3), where the node's
# capture companion carries the spec and the backend draws each view's grid.
KIND = os.environ.get("GT_KIND", "coin")
if KIND == "coin":
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString("Type", "Legacy")
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetInt("RenderCache", 0)
QtCore.QTimer.singleShot(1500, run)
