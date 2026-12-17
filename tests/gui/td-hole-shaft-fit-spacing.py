# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hole/Shaft Fit writes the fit after the size with a space, "16 c11", as upstream 26.3 does
(register 548): ours wrote "16c11". A document made before keeps the text it stored.

A cylinder of diameter 16 drawn from the top, a diameter dimension on its circle. Claims:
  - the dimension selected, Hole/Shaft Fit, OK (the panel's first field, c11 on a hole basis):
    the FormatSpec is the one before, a space, then c11; the dimension reads "16 c11";
  - a document whose dimension stored a fit with no space ("...H7") opens with that text as
    it was: nothing rewrites what an existing document stored.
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


def press_ok():
    for b in mw().findChildren(QtWidgets.QPushButton):
        if b.isVisible() and b.text().replace("&", "") == "OK":
            b.click()
            settle(1)
            return True
    return False


def run():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc, dim = make()
        before = dim.FormatSpec
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, dim.Name)
        FreeCADGui.runCommand("TechDraw_HoleShaftFit")
        settle(1)
        check("Hole/Shaft Fit's panel open, OK pressed", press_ok())
        doc.recompute()
        settle(0.5)
        check("the FormatSpec: the one before, a space, then the fit c11",
              dim.FormatSpec == before + " c11", (before, dim.FormatSpec))
        text = dim.getText()
        check("the dimension reads 16, a space, c11", "16" in text and " c11" in text, text)

        # a document from before: its stored text as it was
        dim.FormatSpec = before + "H7"
        path = os.path.join(OUT, "old-fit.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        settle(0.5)
        old = FreeCAD.openDocument(path)
        settle(1)
        old.recompute()
        stored = old.getObject("Diameter").FormatSpec
        check("a document stored with no space opens with its text as it was",
              stored == before + "H7", (before + "H7", stored))
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
