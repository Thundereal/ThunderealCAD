# SPDX-License-Identifier: LGPL-2.1-or-later
"""Showing a hidden line in the Change Appearance of Lines panel is an undo step, and an
undo hides the line again.

Register 462. The panel's Restore Invisible Lines buttons set the lines visible where they
stood and then set the view's list with the same lines: the step, if one was open at all,
copied lines already changed, and an undo put back nothing. Register 594 (the user's
design) made the panel its list: a row's eye shows or hides its line, Show all shows every
one, and the panel's one step on OK holds them.

A box seen from the top; one of its edges, a centre line on its face and a cosmetic line,
each made invisible. For each kind -- geometry, cosmetic, centre -- the panel opened on the
view, the eye of that kind's hidden row clicked, OK: the panel's count of that kind's hidden
lines goes from 1 to 0, one undo step is added, and one undo makes the count 1 again. Then
Show all, OK: all three shown, one step, one undo hides all three again.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "RestoreLinesUndo"
STATE = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()



KINDS = ("Geometry", "Cosmetic", "Center")
VALUE_ROLE = QtCore.Qt.UserRole + 1     # the eye cell: the line shown
TAG_ROLE = QtCore.Qt.UserRole + 3       # the Line cell: hidden, cosmetic, center line


def make():
    doc = FreeCAD.newDocument(DOC)
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.makeBox(40, 20, 10)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 120, 120
    doc.recompute()
    # the view's geometry is made off the main thread: wait for it
    settle(4)
    doc.recompute()
    settle(1)
    view.makeCenterLine(["Face0"], 0)
    view.makeCosmeticLine(FreeCAD.Vector(-10, -15, 0), FreeCAD.Vector(10, -15, 0))
    view.formatGeometricEdge(0, 1, 0.5, (0.0, 0.0, 0.0, 0.0), False)
    for prop in ("CenterLines", "CosmeticEdges"):
        lines = getattr(view, prop)
        for line in lines:
            fmt = line.Format
            fmt["visible"] = False
            line.Format = fmt
        setattr(view, prop, lines)
    doc.recompute()
    settle(2)
    page.ViewObject.doubleClicked()
    settle(3)
    doc.clearUndos()
    doc.UndoMode = 1
    return doc, view


def tree():
    for t in mw().findChildren(QtWidgets.QTreeWidget, "tw_Lines"):
        if t.isVisible():
            return t
    return None


def ok_button():
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(QtWidgets.QDialogButtonBox.Ok)
        if b is not None and b.isVisible():
            return b
    return None


def open_panel(doc, view):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name)
    settle(0.3)
    FreeCADGui.runCommand("TechDraw_DecorateLine", 0)
    settle(1)
    return tree()


def close_panel(ok):
    b = ok_button()
    if ok and b is not None:
        b.click()
    else:
        FreeCADGui.Control.closeDialog()
    settle(1)


def kind_of(item):
    tag = item.data(1, TAG_ROLE) or ""
    return {"cosmetic": "Cosmetic", "center line": "Center"}.get(tag, "Geometry")


def hidden_rows(t):
    """{kind: [row names]} of the lines whose eye is shut"""
    out = {k: [] for k in KINDS}
    for i in range(t.topLevelItemCount()):
        it = t.topLevelItem(i)
        if not it.data(0, VALUE_ROLE):
            out[kind_of(it)].append(it.text(1))
    return out


def counts(doc, view):
    t = open_panel(doc, view)
    if t is None:
        return None
    out = {k: str(len(v)) for k, v in hidden_rows(t).items()}
    close_panel(False)
    return out


def click_eye(t, name):
    for i in range(t.topLevelItemCount()):
        it = t.topLevelItem(i)
        if it.text(1) != name:
            continue
        t.scrollToItem(it)
        settle(0.2)
        r = t.visualItemRect(it)
        pos = QtCore.QPoint(t.header().sectionViewportPosition(0) + t.columnWidth(0) // 2,
                            r.center().y())
        for kind, buttons in ((QtCore.QEvent.MouseButtonPress, QtCore.Qt.LeftButton),
                              (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton)):
            ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos),
                                   QtCore.QPointF(t.viewport().mapToGlobal(pos)),
                                   QtCore.Qt.LeftButton, buttons, QtCore.Qt.NoModifier)
            QtWidgets.QApplication.sendEvent(t.viewport(), ev)
        settle(0.5)
        return True
    return False


def run():
    try:
        doc, view = make()
        start = counts(doc, view)
        note("INFO hidden lines the panel shows at the start: %s" % start)
        if not check("the panel opens and shows the hidden lines", start is not None, start):
            return
        for kind in KINDS:
            before = counts(doc, view)[kind]
            undos = doc.UndoCount
            t = open_panel(doc, view)
            name = hidden_rows(t)[kind][0] if hidden_rows(t)[kind] else None
            click_eye(t, name)
            close_panel(True)
            after = counts(doc, view)[kind]
            added = doc.UndoCount - undos
            names = list(doc.UndoNames[:max(added, 0)])
            undone = None
            if added > 0:
                doc.undo()
                settle(1)
                undone = counts(doc, view)[kind]
            note("INFO %s line %s shown by its eye: hidden %s -> %s, undo steps +%d %s, "
                 "after undo %s" % (kind, name, before, after, added, names, undone))
            check("%s: its eye showed the line" % kind, before == "1" and after == "0",
                  (before, after))
            check("%s: one undo step" % kind, added == 1, (added, names))
            check("%s: one undo hides the line again" % kind, undone == "1", (before, undone))
        # Show all: every kind at once, one step, one undo
        before = counts(doc, view)
        undos = doc.UndoCount
        t = open_panel(doc, view)
        for b in mw().findChildren(QtWidgets.QPushButton, "pb_ShowAll"):
            if b.isVisible():
                b.click()
        settle(0.5)
        close_panel(True)
        after = counts(doc, view)
        added = doc.UndoCount - undos
        undone = None
        if added > 0:
            doc.undo()
            settle(1)
            undone = counts(doc, view)
        note("INFO Show all: %s -> %s, +%d, after undo %s" % (before, after, added, undone))
        check("Show all: every hidden line shown",
              before == {k: "1" for k in KINDS} and after == {k: "0" for k in KINDS},
              (before, after))
        check("Show all: one undo step", added == 1, added)
        check("Show all: one undo hides them again", undone == before, undone)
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
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
