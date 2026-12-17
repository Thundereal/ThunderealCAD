# SPDX-License-Identifier: LGPL-2.1-or-later
"""A weld symbol made with the welding panel is named WeldSymbol, as upstream 26.3 names it
(register 597): ours named it from "SectionView" -- SectionView, SectionView001 in the tree.

A box drawn from the top, two leader lines from it. Claims:
  - a weld made on each leader with the panel (OK): named WeldSymbol and WeldSymbol001, and
    labelled so;
  - a document whose weld was made before, named SectionView, opens with that name and label:
    nothing renames what a document stored.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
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


def press_panel(text):
    for b in mw().findChildren(QtWidgets.QPushButton):
        if b.isVisible() and b.text().replace("&", "") == text:
            b.click()
            settle(1.5)
            return True
    return False


def setup():
    doc = FreeCAD.newDocument("Weld")
    doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = TEMPLATE
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [doc.Box]
    view.Direction = V(0, 0, 1)
    leaders = []
    for i, x in enumerate((20, 80)):
        ld = doc.addObject("TechDraw::DrawLeaderLine", "Leader%d" % i)
        page.addView(ld)
        ld.LeaderParent = view
        ld.WayPoints = [V(0, 0, 0), V(30, 20, 0)]
        ld.X, ld.Y = x, 20
        leaders.append(ld)
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2)
    return doc, leaders


def make_weld(doc, leader):
    before = {o.Name for o in doc.Objects if o.TypeId == "TechDraw::DrawWeldSymbol"}
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, leader.Name)
    FreeCADGui.runCommand("TechDraw_WeldSymbol")
    settle(1)
    press_panel("OK")
    doc.recompute()
    settle(1)
    made = [o for o in doc.Objects
            if o.TypeId == "TechDraw::DrawWeldSymbol" and o.Name not in before]
    return made[0] if made else None


def run():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc, leaders = setup()
        welds = [make_weld(doc, ld) for ld in leaders]
        got = [(w.Name, w.Label) if w else None for w in welds]
        check("a weld made on each leader with the panel: named WeldSymbol and WeldSymbol001, "
              "and labelled so",
              got == [("WeldSymbol", "WeldSymbol"), ("WeldSymbol001", "WeldSymbol001")], got)

        # a document from before: its weld named SectionView keeps its name and label
        old = doc.addObject("TechDraw::DrawWeldSymbol", "SectionView")
        old.Label = "SectionView"
        old.Leader = leaders[0]
        doc.Page.addView(old)
        doc.recompute()
        path = os.path.join(OUT, "old-weld.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        settle(0.5)
        reopened = FreeCAD.openDocument(path)
        settle(1)
        kept = reopened.getObject("SectionView")
        check("a document whose weld was named SectionView opens with that name and label",
              kept is not None and kept.TypeId == "TechDraw::DrawWeldSymbol"
              and kept.Label == "SectionView",
              (kept.Name, kept.Label) if kept else None)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(n).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
