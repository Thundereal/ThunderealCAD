"""A colour bar is drawn in front of the model it lies over (register 768).

The colour bars are drawn in the view's foreground, after the scene. Drawn by
Coin (Render/Type "Legacy"), the foreground was tested against the scene's
depth: the bar sits half-way into the foreground camera's depth, and every part
of a model nearer than that covered it. At its place at the view's right edge
the bar seldom lay over a model; slid clear of a panel laid over the view (768)
it lay over the result it scales, and was drawn only above the result's top
edge (oplab, Linux, the 827 row). Under the renderer the foreground is drawn on
top.

A FEM result pipeline coloured by a field, its 100 x 40 x 20 block seen from
the front and zoomed in until it fills the 3D view, so that the colour bar at
the view's right edge lies over it. The block's colour runs from left to right,
each column one colour; the bar's runs from red at its top to blue at its
bottom. Claims:
  - the bar's columns are found: a tall run of colour red at its top and blue at
    its bottom, in the view's right quarter;
  - the run is the bar's whole height, as tall as with the block zoomed out, off
    the bar (within 4 px).

GT_RENDER_TYPE picks the drawing: unset, the platform's renderer; "Legacy",
Coin alone.
"""
import os
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KIND = os.environ.get("GT_RENDER_TYPE", "")
DOC = "ColorBarFront"
# The most a colour may change from one row to the next and still be the bar's
# gradient (its steepest step is about 25 a channel); a jump starts another run
STEP = 80
# The bar's height over the block within this many pixels of its height off it
SAME_HEIGHT = 4


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def settle(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def view_rect():
    """The 3D view's rectangle in the main window"""
    best = None
    for w in mw().findChildren(QtWidgets.QWidget):
        try:
            if not w.isVisible() or "QOpenGLWidget" not in w.metaObject().className() \
                    and w.metaObject().className() != "QuarterWidget":
                continue
        except RuntimeError:
            continue
        r = QtCore.QRect(w.mapTo(mw(), QtCore.QPoint(0, 0)), w.size())
        if best is None or r.width() * r.height() > best.width() * best.height():
            best = r
    return best


def saturated(c):
    return max(c) - min(c) > 150


def bar_box(view, img):
    """The colour bar drawn in the view: the columns with a tall smooth run of
    saturated colour, red near its top and blue near its bottom, and that run's
    rows. (left, right, top, bottom), or None"""
    cols, tops, bottoms = [], [], []
    top, bottom = view.top() + 10, view.bottom() - 10
    for x in range(view.left() + view.width() // 2, view.right()):
        run, best, first, last, start, span = 0, 0, None, None, 0, None
        for y in range(top, bottom):
            p = img.pixelColor(x, y)
            c = (p.red(), p.green(), p.blue())
            if saturated(c):
                if run and max(abs(a - b) for a, b in zip(c, last)) > STEP:
                    run = 0
                if run == 0:
                    first, start = c, y
                run += 1
                last = c
                if run > best:
                    best = run
                    span = (first, last, start, y)
            else:
                run = 0
        if best >= min(120, 0.4 * view.height()):
            head, tail, y0, y1 = span
            if head[0] > 200 and head[2] < 90 and tail[2] > 200 and tail[0] < 90:
                cols.append(x)
                tops.append(y0)
                bottoms.append(y1)
    if not cols:
        return None
    return (cols[0], cols[-1], min(tops), max(bottoms))


def run():
    try:
        from vtkmodules.vtkCommonCore import vtkDoubleArray, vtkPoints
        from vtkmodules.vtkCommonDataModel import VTK_HEXAHEDRON, vtkUnstructuredGrid
        note("INFO drawn by %s" % (KIND or "the platform's renderer"))
        doc = FreeCAD.newDocument(DOC)
        grid = vtkUnstructuredGrid()
        points = vtkPoints()
        corners = [(0, 0, 0), (100, 0, 0), (100, 40, 0), (0, 40, 0),
                   (0, 0, 20), (100, 0, 20), (100, 40, 20), (0, 40, 20)]
        for p in corners:
            points.InsertNextPoint(*p)
        grid.SetPoints(points)
        grid.InsertNextCell(VTK_HEXAHEDRON, 8, list(range(8)))
        field = vtkDoubleArray()
        field.SetName("Temperature")
        for p in corners:
            field.InsertNextValue(p[0])
        grid.GetPointData().AddArray(field)
        pipeline = doc.addObject("Fem::FemPostPipeline", "Result")
        pipeline.Data = grid
        doc.recompute()
        pipeline.ViewObject.DisplayMode = "Surface"
        pipeline.ViewObject.Field = "Temperature"
        view = FreeCADGui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewFront()
        view.fitAll()
        settle(2000)
        rect = view_rect()
        if not check("a result coloured by a field, in a 3D view", rect is not None):
            return
        img = per_point(mw().grab().toImage())
        off = bar_box(rect, img)
        if off is None:
            img.save(os.path.join(OUT, "zoomed-out.png"))
        if not check("zoomed out, the colour bar is drawn", off is not None, off):
            return
        # zoomed in until the block fills the view: the bar lies over it
        cam = view.getCameraNode()
        cam.height.setValue(cam.height.getValue() * 0.25)
        settle(2000)
        img = per_point(mw().grab().toImage())
        img.save(os.path.join(OUT, "zoomed-in.png"))
        mid = img.pixelColor(rect.left() + rect.width() * 3 // 4,
                             rect.top() + rect.height() // 2)
        # the block's colours against the view's grey-blue background, whose
        # channels lie within 60 of each other
        covered = max(mid.red(), mid.green(), mid.blue()) \
            - min(mid.red(), mid.green(), mid.blue()) > 90
        if not check("zoomed in, the block fills the view where the bar is", covered,
                     (mid.red(), mid.green(), mid.blue())):
            return
        on = bar_box(rect, img)
        check("over the block, the colour bar is drawn in front of it", on is not None,
              "zoomed out %s, over the block %s" % (off, on))
        if on is not None:
            # not cut short; more is no fault: the block may be of the bar's own
            # red above it, and those rows then count with the bar's
            check("... its whole height",
                  on[2] <= off[2] + SAME_HEIGHT and on[3] >= off[3] - SAME_HEIGHT,
                  "rows %d to %d over the block, %d to %d off it"
                  % (on[2], on[3], off[2], off[3]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


if KIND:
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString("Type", KIND)
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
QtCore.QTimer.singleShot(2000, run)
