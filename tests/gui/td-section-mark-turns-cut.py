# SPDX-License-Identifier: LGPL-2.1-or-later
"""A section line's end mark dragged aside turns the cut by the angle it is dragged (669).

With Section Line Marks on, a simple section line has a mark at each end, and dragging
one turns the line about its middle, its length kept. On stage 24 a short drag of the
top mark aside, a quarter of the line's length, turned the cut a quarter turn -- the
normal from (-1, 0, 0) to (0, 0, 1), out of the view's plane -- the line came out far
longer, and no undo step was made (seen writing the manual).

A box's top view and a section of it made as a user makes it -- Insert Section View,
identifier A, looking right, OK: the line stands across the view, its marks at its
ends. A drag of the line cancelled with Esc first -- after one, the turn went wrong; without,
it was right. Section Line Marks on. The top mark dragged right by a quarter of the
line's half length. Claims: the normal stays in the
view's plane (its Z 0); it turns by the angle the drag asks -- atan(1/4), 14 degrees --
within 3; the plane stays through the line's middle; one undo step, "Rotate section
line"; Undo turns it back. Then the line clicked, which selects it, and the mark dragged
the same: it turns as much. The cause: a selected movable ancestor is what Qt moves
when a movable child is dragged -- the whole section line went, the mark did not.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SectionMarkTurn"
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


def end_marks():
    """the scene centres of the marks at the line's ends: the movable edges among its
    items but the line itself, the longest; top first"""
    line = the_line()
    movable = [c.sceneBoundingRect() for c in line.childItems()
               if c.type() == EDGE and c.flags() & QtWidgets.QGraphicsItem.ItemIsMovable]
    if len(movable) > 2:
        longest = max(movable, key=lambda r: max(r.width(), r.height()))
        movable = [r for r in movable if r is not longest]
    return sorted((r.center() for r in movable), key=lambda p: p.y())


def run():
    import math
    d, view, sec = make()
    # a drag of the line cancelled with Esc first: what the mark drag then went by
    # (the manual's run, and only after one)
    start = line_middle()
    end = page_view().mapFromScene(scene_of(view, 10, 0))
    mouse(QtCore.QEvent.MouseMove, start)
    pump(0.3)
    mouse(QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    for k in range(1, 9):
        p = QtCore.QPoint(start.x() + (end.x() - start.x()) * k // 8,
                          start.y() + (end.y() - start.y()) * k // 8)
        mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.LeftButton)
        pump(0.05)
    QtWidgets.QApplication.sendEvent(page_view().viewport(), QtGui.QKeyEvent(
        QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    pump(0.3)
    mouse(QtCore.QEvent.MouseButtonRelease, end, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    pump(1.5)
    check("a drag of the line cancelled with Esc: the cut as it was",
          (FreeCAD.Vector(sec.SectionOrigin) - FreeCAD.Vector(20, 15, 5)).Length < 1e-6,
          tuple(round(c, 2) for c in sec.SectionOrigin))
    view.ViewObject.SectionLineMarks = True
    d.recompute()
    pump(1.5)
    marks = end_marks()
    if not check("Section Line Marks on: a mark at each end of the line", len(marks) == 2,
                 len(marks)):
        return
    n0 = FreeCAD.Vector(sec.SectionNormal)
    o0 = FreeCAD.Vector(sec.SectionOrigin)
    gv = page_view()
    top, bottom = gv.mapFromScene(marks[0]), gv.mapFromScene(marks[1])
    half = (bottom.y() - top.y()) / 2.0
    aside = QtCore.QPoint(top.x() + int(round(half / 4.0)), top.y())
    note("INFO marks at %s and %s (viewport); the top one dragged to %s" % (
        (top.x(), top.y()), (bottom.x(), bottom.y()), (aside.x(), aside.y())))
    undo0 = len(d.UndoNames)
    drag(top, aside)
    n1 = FreeCAD.Vector(sec.SectionNormal)
    note("INFO normal %s -> %s; origin %s -> %s; undo %s" % (
        tuple(round(c, 3) for c in n0), tuple(round(c, 3) for c in n1),
        tuple(round(c, 2) for c in o0), tuple(round(c, 2) for c in sec.SectionOrigin),
        list(d.UndoNames)[:3]))
    check("the normal stays in the view's plane", abs(n1.z) < 1e-6, tuple(round(c, 3) for c in n1))
    turned = math.degrees(n0.getAngle(n1)) if n1.Length > 0 else None
    want = math.degrees(math.atan(0.25))
    check("it turns by the angle the drag asks, %.0f degrees, within 3" % want,
          turned is not None and abs(turned - want) <= 3.0,
          None if turned is None else round(turned, 1))
    check("the plane stays through the line's middle", (sec.SectionOrigin - o0).Length < 0.5,
          tuple(round(c, 2) for c in sec.SectionOrigin))
    steps = list(d.UndoNames)[:len(d.UndoNames) - undo0]
    check("one undo step, Rotate section line", steps == ["Rotate section line"], steps)
    d.undo()
    pump(1.0)
    check("Undo turns it back", (FreeCAD.Vector(sec.SectionNormal) - n0).Length < 1e-6,
          tuple(round(c, 3) for c in sec.SectionNormal))

    # the line clicked first, which selects it, then the mark dragged: a selected
    # section line went with the mark, the whole of it moved by Qt instead
    pump(1.0)
    mid = line_middle()
    mouse(QtCore.QEvent.MouseMove, mid)
    pump(0.3)
    mouse(QtCore.QEvent.MouseButtonPress, mid, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    mouse(QtCore.QEvent.MouseButtonRelease, mid, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    pump(1.0)
    check("a click on the line selects it", the_line().isSelected())
    marks = end_marks()
    top, bottom = gv.mapFromScene(marks[0]), gv.mapFromScene(marks[1])
    half = (bottom.y() - top.y()) / 2.0
    aside = QtCore.QPoint(top.x() + int(round(half / 4.0)), top.y())
    n0 = FreeCAD.Vector(sec.SectionNormal)
    drag(top, aside)
    n1 = FreeCAD.Vector(sec.SectionNormal)
    turned = math.degrees(n0.getAngle(n1))
    check("the line selected, the top mark dragged the same: it turns %.0f degrees, within 3"
          % want, abs(turned - want) <= 3.0, round(turned, 1))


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
