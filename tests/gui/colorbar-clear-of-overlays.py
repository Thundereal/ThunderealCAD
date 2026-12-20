"""A colour bar stays in sight beside a panel laid over its view.

Register 768. A result's colour bar sits at the right edge of the 3D view.
A task panel shown in the overlaid dock on the right -- the FEM result's own
panel, for one -- is laid over that edge, and the bar went under it: it
looked as if the result had no colour scale. The navigation cube already
moves out of the way of what covers it (docs/HandsOnQueue.md entry 76); the
colour bars now do the same.

Claims, on a FEM result pipeline coloured by a field:
  - with no panel over the view, the colour bar is drawn at the view's right
    edge, and so with every panel overlaid (View > Overlay);
  - with the pipeline's panel open in the overlay on the right, the bar is
    drawn whole to the left of the panel;
  - with the panel closed, the bar is back at the view's right edge.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ColorBarClear"
STEPS = []
STATE = {}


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


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def view_rect():
    """The 3D view's rectangle in the main window"""
    for w in mw().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "Gui::View3DInventor" and w.isVisible():
            return QtCore.QRect(w.mapTo(mw(), QtCore.QPoint(0, 0)), w.size())
    return None


def right_panel_left(view):
    """Where the task panel laid over the view's right side begins, in the
    main window: its boxes and its buttons, which is what covers the view --
    an overlaid dock is see-through around them. None with nothing there"""
    best = None
    for w in mw().findChildren(QtWidgets.QWidget):
        if not w.isVisible() or not (w.metaObject().className() == "Gui::TaskView::TaskBox"
                                     or isinstance(w, QtWidgets.QDialogButtonBox)):
            continue
        r = QtCore.QRect(w.mapTo(mw(), QtCore.QPoint(0, 0)), w.size())
        if r.intersects(view) and r.center().x() > view.center().x():
            best = r.left() if best is None else min(best, r.left())
    return best


def saturated(c):
    return max(c) - min(c) > 150


def bar_columns(view):
    """The columns of the view, in the main window, where a colour bar is
    drawn: a tall run of saturated colour with red near its top and blue near
    its bottom"""
    img = mw().grab().toImage()
    found = []
    top, bottom = view.top() + 10, view.bottom() - 10
    for x in range(view.left(), view.right()):
        run, best, first, last = 0, 0, None, None
        for y in range(top, bottom):
            p = QtGui.QColor(img.pixel(x, y))
            c = (p.red(), p.green(), p.blue())
            if saturated(c):
                if run == 0:
                    first = c
                run += 1
                last = c
                if run > best:
                    best = run
                    span = (first, last)
            else:
                run = 0
        if best >= 120:
            head, tail = span
            if head[0] > 200 and head[2] < 90 and tail[2] > 200 and tail[0] < 90:
                found.append(x)
    return found


def at_right(bar, view):
    """A bar drawn in the right quarter of the view: where it is put"""
    return bool(bar) and max(bar) > view.left() + 0.75 * view.width()


@step(1500)
def a_coloured_result():
    from vtkmodules.vtkCommonCore import vtkDoubleArray, vtkPoints
    from vtkmodules.vtkCommonDataModel import VTK_HEXAHEDRON, vtkUnstructuredGrid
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
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(1500)
    STATE.update(doc=doc, pipeline=pipeline)
    view = view_rect()
    if not check("a result coloured by a field, in a 3D view", view is not None):
        return
    STATE["view"] = view
    bar = bar_columns(view)
    check("with no panel over the view, its colour bar is at the view's right edge",
          at_right(bar, view),
          "bar columns %s, view %d..%d" % (bar[:1] + bar[-1:], view.left(), view.right()))


@step(500)
def the_panel_open():
    if "view" not in STATE:
        return
    # every panel overlaid, as View > Overlay > Toggle overlay for all does:
    # the task view is laid over the 3D view's right side, not beside it
    FreeCADGui.runCommand("Std_DockOverlayAll")
    settle(2500)
    STATE["overlaid"] = True
    view = view_rect()
    STATE["view"] = view
    bar = bar_columns(view)
    STATE["home"] = bar
    check("every panel overlaid, the colour bar is still at the view's right edge",
          at_right(bar, view),
          "bar columns %s, view %d..%d" % (bar[:1] + bar[-1:], view.left(), view.right()))
    FreeCADGui.activeDocument().setEdit(STATE["pipeline"].Name)
    settle(2500)
    if view_rect() != view:
        note("INFO the view moved with the panel open: %s -> %s" % (view, view_rect()))
    panel = right_panel_left(view)
    if not check("the result's panel is open in the overlay over the view's right side",
                 bool(FreeCADGui.Control.activeDialog()) and panel is not None,
                 "panel from x %s, view %d..%d" % (panel, view.left(), view.right())):
        return
    bar = bar_columns(view)
    check("with the panel open, the colour bar is drawn whole to its left",
          bool(bar) and max(bar) < panel,
          "bar columns %s, panel from x %d" % (bar[:1] + bar[-1:], panel))


@step(500)
def the_panel_closed():
    if "view" not in STATE:
        return
    FreeCADGui.Control.closeDialog()
    settle(2000)
    view = STATE["view"]
    bar = bar_columns(view)
    home = STATE.get("home") or []
    check("with the panel closed, the colour bar is back where it was, at the view's right edge",
          at_right(bar, view) and bar[:1] + bar[-1:] == home[:1] + home[-1:],
          "bar columns %s, before the panel %s" % (bar[:1] + bar[-1:], home[:1] + home[-1:]))


def finish():
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    if STATE.get("overlaid"):
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1500)
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
