# SPDX-License-Identifier: LGPL-2.1-or-later
"""Link Dimension to 3D Geometry is one undo step, and its panel names the edge plainly.

Registers 508 and 509. The Link Dimension panel's OK set the dimensions' 3D references
and measure type with no transaction open: the link was in no undo step, and could not
be undone. And its Geometry field showed the edge's internal mapped name
(";FrontB;:H350,E.Edge5") where the user picked "Edge5".

A block seen from a corner, a length dimension on a 60 mm edge (48.99 as drawn), a 60 mm
edge of the block selected, Link Dimension. Claims:
  - the panel's Geometry field reads the edge's plain name, such as "Edge5";
  - Cancel: the dimension as it was, and no undo step;
  - the dimension moved to Selected, OK: it reads 60.00 mm, measured on the model, in
    one undo step named after the command;
  - that step undone: the dimension as drawn again, 48.99 mm.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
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


def panel_button(which):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(which):
            box.button(which).click()
            settle(1.0)
            return True
    return False


def open_link(doc, part):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, part.Name, STATE["edge"])
    FreeCADGui.runCommand("TechDraw_LinkDimension", 0)
    settle(1.5)
    return next((w for w in mw().findChildren(QtWidgets.QWidget)
                 if w.metaObject().className() == "Gui::ActionSelector" and w.isVisible()), None)


def run():
    try:
        import TechDrawGui  # noqa: F401
        doc = FreeCAD.newDocument("LinkDim")
        box = doc.addObject("Part::Box", "Block")
        box.Length, box.Width, box.Height = 60, 40, 20
        doc.recompute()
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = FreeCAD.Vector(1, -1, 1)
        view.XDirection = FreeCAD.Vector(1, 1, 0)
        doc.recompute()
        settle(3)
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(2)
        edges = []
        for i in range(30):
            try:
                edge = view.getEdgeBySelection("Edge%d" % i)
            except Exception:
                break
            if edge is not None and round(edge.Length, 2) == 48.99:
                edges.append("Edge%d" % i)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, edges[0])
        FreeCADGui.runCommand("TechDraw_LengthDimension", 0)
        settle(1.5)
        doc.recompute()
        dim = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDimension")][0]
        note("INFO the dimension: %s %s on %s" % (dim.getText(), dim.MeasureType, edges[0]))
        long_edge = "Edge%d" % (1 + next(i for i, e in enumerate(box.Shape.Edges)
                                         if round(e.Length, 2) == 60.0))
        STATE["edge"] = long_edge
        note("INFO a 60 mm edge of the block: %s" % long_edge)

        doc.clearUndos()
        sel = open_link(doc, box)
        geometry = next((w for w in mw().findChildren(QtWidgets.QLineEdit)
                         if w.isVisible() and w.objectName() == "leGeometry1"), None)
        check("the panel's Geometry field reads the edge's plain name",
              geometry is not None and geometry.text() == STATE["edge"],
              (geometry and geometry.text(), STATE["edge"]))
        panel_button(QtWidgets.QDialogButtonBox.Cancel)
        doc.recompute()
        settle(0.5)
        check("Cancel: the dimension as it was, and no undo step",
              dim.MeasureType == "Projected" and doc.UndoCount == 0,
              (dim.MeasureType, list(doc.UndoNames)))

        sel = open_link(doc, box)
        avail = sel.findChild(QtWidgets.QTreeWidget, "availableTreeWidget")
        avail.setCurrentItem(avail.topLevelItem(0))
        settle(0.3)
        next(b for b in sel.findChildren(QtWidgets.QAbstractButton)
             if b.objectName() == "addButton").click()
        settle(0.5)
        doc.clearUndos()
        panel_button(QtWidgets.QDialogButtonBox.Ok)
        doc.recompute()
        settle(1.0)
        note("INFO after OK: %s %s, undo %s" % (dim.getText(), dim.MeasureType, list(doc.UndoNames)))
        check("OK: 60.00 mm, measured on the model",
              dim.getText() == "60.00 mm" and dim.MeasureType == "True",
              (dim.getText(), dim.MeasureType))
        check("... in one undo step named after the command",
              list(doc.UndoNames) == ["Link Dimension to 3D Geometry"], list(doc.UndoNames))
        if doc.UndoCount:
            doc.undo()
            doc.recompute()
            settle(1.0)
        check("that step undone: the dimension as drawn again",
              dim.MeasureType == "Projected" and dim.getText() == "48.99 mm",
              (dim.getText(), dim.MeasureType))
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
