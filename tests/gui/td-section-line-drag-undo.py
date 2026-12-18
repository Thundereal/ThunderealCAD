# SPDX-License-Identifier: LGPL-2.1-or-later
"""A section line dragged on the page is one undo step, and Undo puts it back (668).

A section line dragged across its view cut the section again where it was let go, but
left no undo step: the drag's "Move section line" was an App::AutoTransaction alone,
run later from a timer, and the change went into no step of its own (seen writing the
manual on stage 24; main has the same code).

A box's top view and a section of it made as a user makes it -- Insert Section View,
identifier A, looking right, OK: the line stands across the view. The line pressed at
its middle and dragged onto the box's top edge, 10 mm left of the middle. Claims: the
cut moved (SectionOrigin's X); one undo step, "Move section line"; Undo puts the cut
back where it was, and Redo moves it again.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SectionDragUndo"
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
    undo0 = len(d.UndoNames)
    note("INFO before: SectionOrigin %s; undo %s" % (tuple(sec.SectionOrigin), list(d.UndoNames)[:3]))
    start = line_middle()
    # the box's top edge, 10 mm left of its middle: model (10, 30), the view's middle
    # at (20, 15)
    onto = page_view().mapFromScene(scene_of(view, -10, 15))
    drag(start, onto)
    x1 = sec.SectionOrigin.x
    note("INFO after: SectionOrigin %s; undo %s" % (tuple(sec.SectionOrigin), list(d.UndoNames)[:3]))
    check("the line dragged onto the box's top edge: the cut moved", abs(x1 - x0) > 5.0,
          (round(x0, 2), round(x1, 2)))
    steps = list(d.UndoNames)[:len(d.UndoNames) - undo0]
    check("one undo step, Move section line", steps == ["Move section line"], steps)
    d.undo()
    pump(1.0)
    check("Undo: the cut back where it was", abs(sec.SectionOrigin.x - x0) < 1e-6,
          round(sec.SectionOrigin.x, 3))
    d.redo()
    pump(1.0)
    check("Redo: moved again", abs(sec.SectionOrigin.x - x1) < 1e-6,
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
