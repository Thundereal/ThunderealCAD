"""TechDraw's default line group is FC 0.50mm (register 642).

The user (2026-12-18), on dimension lines 0.35 wide: "resetting the line
group is enough ... make default fc 0.5". Their own setting had been
FC 0.25mm and was lost with their user.cfg; a profile without it took
FC 0.70mm (index 3): thin 0.35, graphic 0.50, thick 0.70. Now FC 0.50mm
(index 2): thin 0.25, graphic 0.35, thick 0.50.

Claims, a box's view and a dimension on it:
  - a profile with no line group stored: the view's visible lines 0.50 wide,
    its hidden lines 0.25, its iso lines 0.35, the dimension's lines 0.25;
  - a line group stored, FC 0.70mm: it is kept -- 0.70, 0.35, 0.50 and 0.35
    for the next view and dimension;
  - the ones made before keep their widths.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "LineGroup642"
DECO = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mm(prop):
    return round(prop.Value, 4)


def make(doc, page, src, n):
    view = doc.addObject("TechDraw::DrawViewPart", "View%d" % n)
    page.addView(view)
    view.Source = [src]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 80 + 100 * n, 120
    doc.recompute()
    settle(3)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim%d" % n)
    dim.Type = "Distance"
    dim.References2D = [(view, ["Edge0"])]
    page.addView(dim)
    doc.recompute()
    settle(2)
    return view, dim


def widths(view, dim):
    v = view.ViewObject
    return (mm(v.LineWidth), mm(v.HiddenWidth), mm(v.IsoWidth), mm(dim.ViewObject.LineWidth))


def run():
    try:
        stored = "LineGroup" in [name for name in DECO.GetInts()]
        note("INFO the profile stores a line group: %s" % stored)
        DECO.RemInt("LineGroup")
        doc = FreeCAD.newDocument(DOC)
        src = doc.addObject("Part::Feature", "Shape")
        src.Shape = Part.makeBox(30, 20, 10)
        templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                           "Templates", "**", "*A4*Landscape*.svg"),
                              recursive=True)
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        if templates:
            tmpl.Template = templates[0]
        page.Template = tmpl
        doc.recompute()
        settle(1)

        first = make(doc, page, src, 0)
        got = widths(*first)
        check("no line group stored: FC 0.50mm -- visible 0.50, hidden 0.25, iso 0.35, "
              "dimension 0.25", got == (0.5, 0.25, 0.35, 0.25),
              "visible, hidden, iso, dimension: %s" % (got,))

        DECO.SetInt("LineGroup", 3)
        second = make(doc, page, src, 1)
        got = widths(*second)
        check("FC 0.70mm stored: kept -- visible 0.70, hidden 0.35, iso 0.50, dimension 0.35",
              got == (0.7, 0.35, 0.5, 0.35), "visible, hidden, iso, dimension: %s" % (got,))
        got = widths(*first)
        check("the view and dimension made before keep their widths",
              got == (0.5, 0.25, 0.35, 0.25), "visible, hidden, iso, dimension: %s" % (got,))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        DECO.RemInt("LineGroup")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
