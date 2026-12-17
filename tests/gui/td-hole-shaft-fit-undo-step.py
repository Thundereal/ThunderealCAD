# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hole/Shaft Fit's OK is one undo step, named for the command; Cancel makes none (register
524: its OK wrote the dimension's FormatSpec and tolerances with no transaction open, so it
left no undo step, and the next Undo took back the step before it).

A cylinder of diameter 16 drawn from the top, a diameter dimension on its circle. Claims:
  - the dimension selected, Hole/Shaft Fit, Cancel: no undo step, the dimension as it was;
  - again, OK: one undo step, "Add hole or shaft fit", the fit written;
  - one Undo: the FormatSpec, the tolerances and their format as before the fit.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TEMPLATE = FreeCAD.getResourceDir() + "Mod/TechDraw/Templates/A4_LandscapeTD.svg"
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtWidgets.QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def make():
    doc = FreeCAD.newDocument("Fit")
    cyl = doc.addObject("Part::Cylinder", "Bore")
    cyl.Radius, cyl.Height = 8, 10
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = TEMPLATE
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [cyl]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    doc.recompute()
    circle = None
    end = time.monotonic() + 20
    while circle is None and time.monotonic() < end:
        settle(0.2)  # the view's lines are made in the background
        i = 0
        while circle is None:
            try:
                e = view.getEdgeByIndex(i)
            except ValueError:
                break
            if isinstance(e.Curve, Part.Circle):
                circle = "Edge%d" % i
            i += 1
    if circle is None:
        raise RuntimeError("the view has no circle")
    dim = doc.addObject("TechDraw::DrawViewDimension", "Diameter")
    dim.Type = "Diameter"
    dim.References2D = [(view, circle)]
    page.addView(dim)
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2)
    return doc, dim


PROPS = ("FormatSpec", "EqualTolerance", "FormatSpecOverTolerance", "OverTolerance",
         "UnderTolerance")


def props(dim):
    """the properties, a quantity by its value: with EqualTolerance on, an undo writes
    UnderTolerance as -OverTolerance, so 0 mm comes back as -0 mm, the same value"""
    out = {}
    for p in PROPS:
        v = getattr(dim, p)
        out[p] = round(v.Value, 9) + 0.0 if hasattr(v, "Value") else v
    return out


def press(text):
    for b in mw().findChildren(QtWidgets.QPushButton):
        if b.isVisible() and b.text().replace("&", "") == text:
            b.click()
            settle(1)
            return True
    return False


def open_panel(doc, dim):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, dim.Name)
    FreeCADGui.runCommand("TechDraw_HoleShaftFit")
    settle(1)


def run():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc, dim = make()
        doc.UndoMode = 1
        before = props(dim)
        undo = doc.UndoCount
        open_panel(doc, dim)
        check("Hole/Shaft Fit's panel open, Cancel pressed", press("Cancel"))
        check("Cancel: no undo step, the dimension as it was",
              doc.UndoCount == undo and props(dim) == before,
              (undo, doc.UndoCount, props(dim)))
        open_panel(doc, dim)
        check("Hole/Shaft Fit's panel open again, OK pressed", press("OK"))
        doc.recompute()
        settle(0.5)
        names = list(doc.UndoNames)[:2]
        check("OK: one undo step, named Add hole or shaft fit, the fit written",
              doc.UndoCount == undo + 1 and names[:1] == ["Add hole or shaft fit"]
              and dim.FormatSpec.endswith("c11") and props(dim) != before,
              (undo, doc.UndoCount, names, props(dim)))
        doc.undo()
        doc.recompute()
        settle(0.5)
        check("one Undo: the FormatSpec, the tolerances and their format as before",
              props(dim) == before, (before, props(dim)))
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
