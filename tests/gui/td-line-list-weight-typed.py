# SPDX-License-Identifier: LGPL-2.1-or-later
"""A weight typed into Change Appearance of Lines' Weight cell is the weight (670).

594's list panel puts each change on the page as it is made: the Weight cell's spin
box sent every value it took to the panel at once, and the panel wrote every row
anew -- the open editor's own row with it, and the view gave the editor its row's
value back. Typing 1.4: the "1" was rewritten "1.00 mm" with the cursor after the 1,
the "." stepped over the point already there, and the "4" made three decimals and was
refused. The cell could not be given a weight by typing (seen writing the manual on
stage 24).

A box's top view on a page; an edge picked; Change Appearance of Lines. Its row's
Weight cell clicked, "1.4" typed key by key into the spin box, then Return. Claims:
after each key the editor is still open, on the same row, and its text holds what was
typed; after Return the row reads 1.40; OK makes one undo step; the panel opened again
shows 1.40 for the line. Then the Up arrow, sent to the spin box as the keyboard sends
it, steps the weight by 0.05: 1.45.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "WeightTyped"
COL_EYE, COL_LINE, COL_STYLE, COL_WEIGHT, COL_COLOR = range(5)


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


def mw():
    return FreeCADGui.getMainWindow()


def visible(cls, name):
    for w in mw().findChildren(cls, name):
        if w.isVisible():
            return w
    return None


def tree():
    return visible(QtWidgets.QTreeWidget, "tw_Lines")


def row_of(t, line):
    for i in range(t.topLevelItemCount()):
        if t.topLevelItem(i).text(COL_LINE) == line:
            return i
    return -1


def click_cell(t, line, column):
    it = t.topLevelItem(row_of(t, line))
    t.scrollToItem(it)
    pump(0.1)
    r = t.visualItemRect(it)
    pos = QtCore.QPointF(t.header().sectionViewportPosition(column) + t.columnWidth(column) / 2,
                         r.center().y())
    vp = t.viewport()
    for kind, buttons in ((QtCore.QEvent.MouseButtonPress, QtCore.Qt.LeftButton),
                          (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton)):
        QtWidgets.QApplication.sendEvent(vp, QtGui.QMouseEvent(
            kind, pos, QtCore.QPointF(vp.mapToGlobal(pos.toPoint())), QtCore.Qt.LeftButton,
            buttons, QtCore.Qt.NoModifier))
    pump(0.5)


def spin_open(t):
    for w in t.viewport().findChildren(QtWidgets.QDoubleSpinBox, "dsb_Weight"):
        if w.isVisible():
            return w
    return None


def editor_row(t, spin):
    """the row the editor stands on"""
    return t.indexAt(spin.geometry().center()).row()


def open_panel(doc, view, edge):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, edge)
    FreeCADGui.runCommand("TechDraw_DecorateLine")
    pump(2.0)
    return tree()


def press_ok():
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(QtWidgets.QDialogButtonBox.Ok)
        if box.isVisible() and b:
            b.click()
            pump(1.5)
            return True
    return False


def run():
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 60, 40, 10
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                 "A4_Landscape_blank.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    doc.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    pump(3.0)
    doc.clearUndos()

    t = open_panel(doc, view, "Edge0")
    if not check("the panel: its list of lines", t is not None):
        return
    line = next((t.topLevelItem(i).text(COL_LINE) for i in range(t.topLevelItemCount())
                 if t.topLevelItem(i).isSelected()), None)
    if not check("the picked edge's row is selected", line is not None, line):
        return
    row = row_of(t, line)
    note("INFO the row: %s (%d), weight %s" % (line, row, t.topLevelItem(row).text(COL_WEIGHT)))

    click_cell(t, line, COL_WEIGHT)
    spin = spin_open(t)
    if not check("a click on its Weight cell: a spin box", spin is not None):
        return
    edit = spin.findChild(QtWidgets.QLineEdit)
    spin.setFocus()
    pump(0.2)
    edit.selectAll()
    typed = []
    for ch in "1.4":
        QTest.keyClicks(edit, ch)
        pump(0.2)
        now = spin_open(t)
        typed.append((ch, edit.text(), now is not None and now is spin,
                      editor_row(t, spin) if now is not None else None))
    note("INFO after each key (key, text, the same editor open, its row): %s" % typed)
    check("typing 1.4: after each key the same editor is still open, on the same row",
          all(same and r == row for _, _, same, r in typed), typed)
    check("... and its text holds what was typed: 1.4", edit.text().startswith("1.4"),
          (edit.text(), spin.value()))
    QTest.keyClick(edit, QtCore.Qt.Key_Return)
    pump(0.6)
    weight = t.topLevelItem(row_of(t, line)).text(COL_WEIGHT)
    check("Return: the row reads 1.40", weight == "1.40", weight)

    undo0 = len(doc.UndoNames)
    press_ok()
    check("OK: one undo step", len(doc.UndoNames) - undo0 == 1, list(doc.UndoNames)[:2])

    t = open_panel(doc, view, "Edge0")
    weight = t.topLevelItem(row_of(t, line)).text(COL_WEIGHT) if t else None
    check("the panel opened again: the line's weight 1.40", weight == "1.40", weight)

    click_cell(t, line, COL_WEIGHT)
    spin = spin_open(t)
    if spin is None:
        check("a click on its Weight cell again: a spin box", False)
        return
    spin.setFocus()
    pump(0.2)
    QTest.keyClick(spin, QtCore.Qt.Key_Up)
    pump(0.4)
    check("the Up arrow on the spin box: 1.40 steps to 1.45", abs(spin.value() - 1.45) < 1e-6,
          (spin.value(), spin.text()))
    QTest.keyClick(spin, QtCore.Qt.Key_Return)
    pump(0.4)
    weight = t.topLevelItem(row_of(t, line)).text(COL_WEIGHT)
    check("... and the row reads 1.45", weight == "1.45", weight)


def go():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, go)
