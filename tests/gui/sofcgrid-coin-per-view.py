"""SoFCGrid, drawn by Coin, is each view's own grid (register 474,
docs/ShaderGrid.md sec 5.1).

The node holds only camera-free fields; its GLRender reads the view
volume and draws the lattice Render::GridLevels gives for that camera. So
one node seen by two views zoomed one level apart draws a different step
in each, and nothing in the scene changes as a camera moves.

The Legacy render type at render cache 0 (Coin draws), one SoFCGrid under the scene's root: the
Sketcher's settings (spacing 10, a major every 10 minor lines, levels on,
15 px), drawn solid and opaque red. Two views, orthographic, looking down,
100 and 1000 mm high (steps 10 and 100 by the Sketcher's rule):

  1. view A draws step 10 across its frame (the gap between its lines
     along a row, in model units);
  2. view B draws step 100 across its frame;
  3. zooming view B in by ten draws step 10 there -- with no field of the
     node changed;
  4. the node adds nothing to the scene's bounding box;
  5. a pick at a grid line finds nothing.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout); registered in ctest by tests/gui/CMakeLists.txt.
"""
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


def drawn_step(view, tag):
    activate(view)
    view.redraw()
    settle(300)
    img = gl_widget(view).grabFramebuffer()
    img.save(os.path.join(OUT, "%s.png" % tag))
    w, h = img.width(), img.height()
    # a row of pixels that crosses the vertical lines without running along
    # a horizontal one: the first, from a fifth of the way down, whose red
    # covers less than half of it
    xs = []
    for row in range(int(h * 0.2), int(h * 0.45), 3):
        found, run, reds = [], None, 0
        for x in range(w):
            c = img.pixelColor(x, row)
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
    return gap * visible_height(view) / float(h), "%d lines, %.1f px apart" % (len(xs), gap)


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
        grid.majorColor = RED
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
        sa = drawn_step(a, "A")
        sb = drawn_step(b, "B")
        note("INFO A %r B %r" % (sa, sb))
        check("view A draws step 10", near(sa[0], 10.0), sa)
        check("view B draws step 100", near(sb[0], 100.0), sb)
        look(b, 100.0)
        settle(500)
        sb2 = drawn_step(b, "B-zoomed")
        check("view B zoomed in by ten draws step 10, the node unchanged",
              near(sb2[0], 10.0), sb2)
        check("the node adds nothing to the scene's bounding box",
              box0.isEmpty() == box1.isEmpty()
              and (box0.isEmpty() or (box0.getMin() == box1.getMin()
                                      and box0.getMax() == box1.getMax())),
              (box0.isEmpty(), box1.isEmpty()))
        # a pick on a grid line (x = 30, a minor line of A's step)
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
