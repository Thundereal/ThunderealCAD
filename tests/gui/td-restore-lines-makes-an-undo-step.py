# SPDX-License-Identifier: LGPL-2.1-or-later
"""Restore Invisible Lines, in the Change Appearance of Lines panel, is an undo step, and an
undo hides the lines again.

Register 462. Each of its buttons set the lines visible where they stood and then set the
view's list with the same lines: the step, if one was open at all, copied lines already
changed, and an undo put back nothing.

A box seen from the top; one of its edges, a centre line on its face and a cosmetic line,
each made invisible. For each kind -- geometry, cosmetic, centre -- the panel opened on the
view, its Restore button pressed, OK: the panel's count of that kind's invisible lines goes
from 1 to 0, one undo step is added, and one undo makes the count 1 again.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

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


def panel():
    for w in mw().findChildren(QtWidgets.QWidget, "pb_All"):
        if w.isVisible():
            return w.parentWidget()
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
    return panel()


def close_panel(ok):
    b = ok_button()
    if ok and b is not None:
        b.click()
    else:
        FreeCADGui.Control.closeDialog()
    settle(1)


def counts(doc, view):
    p = open_panel(doc, view)
    if p is None:
        return None
    out = {k: p.findChild(QtWidgets.QLabel, "l_" + k).text() for k in KINDS}
    close_panel(False)
    return out


def run():
    try:
        doc, view = make()
        start = counts(doc, view)
        note("INFO invisible lines the panel counts at the start: %s" % start)
        if not check("the panel opens and counts the lines", start is not None, start):
            return
        for kind in KINDS:
            before = counts(doc, view)[kind]
            undos = doc.UndoCount
            p = open_panel(doc, view)
            p.findChild(QtWidgets.QPushButton, "pb_" + kind).click()
            settle(0.5)
            close_panel(True)
            after = counts(doc, view)[kind]
            added = doc.UndoCount - undos
            names = list(doc.UndoNames[:max(added, 0)])
            undone = None
            if added > 0:
                doc.undo()
                settle(1)
                undone = counts(doc, view)[kind]
            note("INFO Restore %s: invisible %s -> %s, undo steps +%d %s, after undo %s"
                 % (kind, before, after, added, names, undone))
            check("Restore %s: it showed the line" % kind, before == "1" and after == "0",
                  (before, after))
            check("Restore %s: one undo step" % kind, added == 1, (added, names))
            check("Restore %s: one undo hides the line again" % kind, undone == "1",
                  (before, undone))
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
