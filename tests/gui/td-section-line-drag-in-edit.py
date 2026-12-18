# SPDX-License-Identifier: LGPL-2.1-or-later
"""A section line dragged while another panel's edit is open is a step of its own (675).

The drag's "Move section line" was an App::AutoTransaction alone, which joins whatever
step is active: with another object's panel open in the page -- its edit's step booked
-- the move went into that step, took its name, and that panel's Cancel took the move
back with its own work. A section symbol's drag had the same, fixed for 358/362 by
opening its own named step for the section (DragStepOwner and openCommand).

A box's top view, its section made through Insert Section View (looking right, OK);
then Detail View opened on the view, its panel open with its "Create Detail View" step.
The section line dragged onto the box's top edge, then the Detail panel's Cancel.
Claims: the cut moved; the move is a step of its own, "Move section line"; after the
Detail panel's Cancel the cut is still where it was dragged; and Undo takes the move
back.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SectionDragInEdit"
SECTION_LINE = QtWidgets.QGraphicsItem.UserType + 172
EDGE = QtWidgets.QGraphicsItem.UserType + 103
BASE = (100.0, 130.0)


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(s):
    end = time.time() + s
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def mouse(kind, pos, button=QtCore.Qt.NoButton, buttons=QtCore.Qt.NoButton):
    vp = page_view().viewport()
    QtWidgets.QApplication.sendEvent(vp, QtGui.QMouseEvent(
        kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)), button, buttons,
        QtCore.Qt.NoModifier))


def drag(start, end, steps=8):
    mouse(QtCore.QEvent.MouseMove, start)
    pump(0.3)
    mouse(QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    pump(0.05)
    for k in range(1, steps + 1):
        p = QtCore.QPoint(start.x() + (end.x() - start.x()) * k // steps,
                          start.y() + (end.y() - start.y()) * k // steps)
        mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.LeftButton)
        pump(0.05)
    pump(0.3)
    mouse(QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    pump(1.5)


def the_line():
    for it in page_view().scene().items():
        if it.type() == SECTION_LINE:
            return it
    return None


def line_middle():
    """the viewport point of the middle of the line itself: its longest edge"""
    line = the_line()
    edges = [c.sceneBoundingRect() for c in line.childItems() if c.type() == EDGE]
    r = max(edges, key=lambda r: max(r.width(), r.height()))
    return page_view().mapFromScene(r.center())


def scene_of(view, x, y):
    s = view.Scale * 10.0
    return QtCore.QPointF(view.X.Value * 10.0 + x * s, -view.Y.Value * 10.0 - y * s)


def section_by_command(d, view):
    """the section made as a user makes it: the view selected, Insert Section View,
    identifier A, looking right, OK -- its panel and its steps as they come"""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(d.Name, view.Name)
    FreeCADGui.runCommand("TechDraw_SectionView")
    pump(2.0)
    panel = next(w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget)
                 if w.metaObject().className() == "TechDrawGui::TaskSectionView" and w.isVisible())
    panel.findChild(QtWidgets.QLineEdit, "leSymbol").setText("A")
    pump(0.3)
    panel.findChild(QtWidgets.QPushButton, "pbRight").click()
    pump(2.0)
    for bb in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if bb.isVisible() and bb.button(QtWidgets.QDialogButtonBox.Ok):
            bb.button(QtWidgets.QDialogButtonBox.Ok).click()
            break
    pump(2.0)
    sec = [o for o in d.Objects if o.TypeId == "TechDraw::DrawViewSection"][0]
    sec.X, sec.Y = BASE[0] + 90, BASE[1]
    d.recompute()
    pump(1.0)
    return sec


def make():
    d = FreeCAD.newDocument(DOC)
    d.UndoMode = 1
    box = d.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 30, 10
    page = d.addObject("TechDraw::DrawPage", "Page")
    tmpl = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                 "A4_Landscape_blank.svg")
    page.Template = tmpl
    v = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [box]
    v.Direction = FreeCAD.Vector(0, 0, 1)
    v.XDirection = FreeCAD.Vector(1, 0, 0)
    v.ScaleType = "Custom"
    v.Scale = 2.0
    v.X, v.Y = BASE
    d.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    pump(3.0)
    sec = section_by_command(d, v)
    pump(3.0)
    gv = page_view()
    gv.resetTransform()
    k = gv.viewport().width() / 900.0
    gv.scale(k, k)
    gv.centerOn(scene_of(v, 0, 0))
    pump(1.0)
    return d, v, sec


def run():
    d, view, sec = make()
    x0 = sec.SectionOrigin.x
    # another panel open in the page: Detail View on the base view
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(d.Name, view.Name)
    FreeCADGui.runCommand("TechDraw_DetailView")
    pump(2.5)
    note("INFO the Detail panel open: %s; the active step %r" % (
        FreeCADGui.Control.activeDialog(), FreeCAD.getActiveTransaction()))
    start = line_middle()
    onto = page_view().mapFromScene(scene_of(view, -10, 15))
    drag(start, onto)
    x1 = sec.SectionOrigin.x
    note("INFO after the drag: the undo list %s; the active step %r" % (
        list(d.UndoNames)[:3], FreeCAD.getActiveTransaction()))
    check("with the Detail panel open, the line dragged: the cut moved", abs(x1 - x0) > 5.0,
          (round(x0, 2), round(x1, 2)))
    check("the move is a step of its own, Move section line",
          "Move section line" in list(d.UndoNames)[:2], list(d.UndoNames)[:3])
    for bb in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = bb.button(QtWidgets.QDialogButtonBox.Cancel)
        if bb.isVisible() and b and b.isEnabled():
            b.click()
            break
    pump(2.0)
    check("the Detail panel's Cancel: the cut still where it was dragged",
          abs(sec.SectionOrigin.x - x1) < 1e-6, round(sec.SectionOrigin.x, 3))
    note("INFO after Cancel: the undo list %s" % list(d.UndoNames)[:3])
    if list(d.UndoNames)[:1] == ["Move section line"]:
        d.undo()
        pump(1.0)
    check("Undo takes the move back", abs(sec.SectionOrigin.x - x0) < 1e-6,
          round(sec.SectionOrigin.x, 3))


def go():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, go)
