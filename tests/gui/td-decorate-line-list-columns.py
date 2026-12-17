# SPDX-License-Identifier: LGPL-2.1-or-later
"""Change Appearance of Lines: the list stretches with the panel and says the
style a hidden edge is drawn in (register 568, found writing the Decorate Line
page on stage 17).

A box with a hole drawn from the front with its hidden lines. Claims:
  - the panel and its list widen with a wider task view, so no column sits
    behind a sideways scroll when there is room for all;
  - a hidden edge's Style is the hidden line style the page draws it in (the
    preference), not the visible style of its format.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TdLineColumns"
V = FreeCAD.Vector
STATE = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def recompute(d):
    d.recompute()
    end = time.time() + 90
    settle(0.3)
    while time.time() < end:
        if not [o for o in d.Objects
                if hasattr(o, "waitingForResult") and o.waitingForResult()]:
            settle(1.0)
            return
        settle(0.05)


def build():
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = 40, 20, 10
    hole = d.addObject("Part::Cylinder", "Hole")
    hole.Radius = 4
    hole.Height = 30
    hole.Placement.Base = V(20, 10, -10)
    body = d.addObject("Part::Cut", "Body")
    body.Base = box
    body.Tool = hole
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_LandscapeTD.svg")
    page.Template = template
    front = d.addObject("TechDraw::DrawViewPart", "Front")
    page.addView(front)
    front.Source = [body]
    front.Direction = V(0, -1, 0)
    front.HardHidden = True
    front.X, front.Y = 150, 150
    recompute(d)
    page.ViewObject.doubleClicked()
    settle(2.0)
    return d, front


def tree():
    for t in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget, "tw_Lines"):
        if t.isVisible():
            return t
    return None


def task_dock():
    w = tree()
    while w is not None and not isinstance(w, QtWidgets.QDockWidget):
        w = w.parentWidget()
    return w


def run():
    try:
        import TechDrawGui  # noqa: F401
        d, front = build()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(DOC, front.Name)
        FreeCADGui.runCommand("TechDraw_DecorateLine", 0)
        settle(1.5)
        lines = tree()
        if not check("the panel opens with its list of lines", lines is not None):
            return
        dock = task_dock()
        if not check("the panel is in a dock", dock is not None):
            return
        mw = FreeCADGui.getMainWindow()
        mw.resize(1600, 900)
        settle(0.5)
        widths = {}
        for want in (420, 900):
            mw.resizeDocks([dock], [want], QtCore.Qt.Horizontal)
            settle(1.0)
            bar = lines.horizontalScrollBar()
            content = sum(lines.columnWidth(c) for c in range(lines.columnCount()))
            widths[want] = (dock.width(), lines.viewport().width(), content, bar.maximum())
        note("INFO dock, list viewport, columns, scroll range: %s" % widths)
        dock_w, view_w, content, scroll = widths[900]
        check("a wide task view: the list widens with it",
              view_w > widths[420][1] + 200, "%s -> %s" % (widths[420][1], view_w))
        check("a wide task view: every column in sight, no sideways scroll",
              scroll == 0, "scroll range %d, columns %d, list %d, dock %d"
              % (scroll, content, view_w, dock_w))

        # the style names as the Style cell's dropdown lists them (register
        # 594: the cell is the editor), opened on a visible edge and closed
        # with nothing chosen
        tag = QtCore.Qt.UserRole + 3
        visible = [lines.topLevelItem(r) for r in range(lines.topLevelItemCount())
                   if not lines.topLevelItem(r).data(1, tag)]
        names = []
        if visible:
            lines.scrollToItem(visible[0])
            settle(0.2)
            rect = lines.visualItemRect(visible[0])
            pos = QtCore.QPoint(lines.header().sectionViewportPosition(2)
                                + lines.columnWidth(2) // 2, rect.center().y())
            for kind, buttons in ((QtCore.QEvent.MouseButtonPress, QtCore.Qt.LeftButton),
                                  (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton)):
                ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos),
                                       QtCore.QPointF(lines.viewport().mapToGlobal(pos)),
                                       QtCore.Qt.LeftButton, buttons, QtCore.Qt.NoModifier)
                QtWidgets.QApplication.sendEvent(lines.viewport(), ev)
            settle(0.5)
            for cb in lines.viewport().findChildren(QtWidgets.QComboBox, "cb_Style"):
                if cb.isVisible():
                    names = [cb.itemText(i) for i in range(cb.count())]
                    cb.hidePopup()
                    QtWidgets.QApplication.sendEvent(cb, QtGui.QKeyEvent(
                        QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
            settle(0.4)
        hidden_number = FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations").GetInt(
            "LineStyleHidden", 1) + 1
        want = names[hidden_number - 1] if len(names) >= hidden_number else None
        hidden = [lines.topLevelItem(r) for r in range(lines.topLevelItemCount())
                  if lines.topLevelItem(r).data(1, tag) == "hidden"]
        if check("the list has hidden edges", bool(hidden), lines.topLevelItemCount()):
            styles = sorted(set(item.text(2) for item in hidden))
            check("a hidden edge's Style is the hidden line style it is drawn in (%r)" % want,
                  styles == [want], styles)
        check("a visible edge's Style is still its own (the first style)",
              visible and names and set(item.text(2) for item in visible) == {names[0]},
              sorted(set(item.text(2) for item in visible)))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    settle(0.5)
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
