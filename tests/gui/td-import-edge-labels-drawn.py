# SPDX-License-Identifier: LGPL-2.1-or-later
"""Import Edge Labels draws every label it makes, at its place, at once.

Found writing the command's manual page: of the two bend notes of a sheet metal
flat the page showed one. The command put a label on the page and named its view
after: the page then had no view to hang the label's drawing on, and looks for one
only when the next is added. The last label made was left at the page's corner,
off the sheet, until the page was drawn anew.

A plate with a flange up and one down, laid flat, on a page; the command run on
its view. Claims, with nothing else done:
  - a label is made for each of the two bends;
  - the page's drawing of each is hung on the view, not left at the corner;
  - each one's text is drawn at its place: dark pixels there, none before.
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
V = FreeCAD.Vector
BALLOON = QtWidgets.QGraphicsItem.UserType + 140


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def ok():
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(QtWidgets.QDialogButtonBox.Ok):
            box.button(QtWidgets.QDialogButtonBox.Ok).click()
            settle(0.8)
            return


def tool(doc, command, name, sub=""):
    """a Sheet Metal tool on one thing picked, its panel's OK: what it made"""
    before = {o.Name for o in doc.Objects}
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, name, sub)
    FreeCADGui.runCommand(command)
    settle(0.8)
    ok()
    doc.recompute()
    kind = "PartDesign::" + command.split("_")[1]
    return next(o for o in doc.Objects if o.Name not in before and o.isDerivedFrom(kind))


def edge(shape, y, z):
    return next("Edge%d" % (i + 1) for i, e in enumerate(shape.Edges)
                if len(e.Vertexes) == 2 and all(abs(v.Point.y - y) < 1e-6
                                                and abs(v.Point.z - z) < 1e-6
                                                for v in e.Vertexes))


def flat_of_a_bracket(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    pts = [(0, 0), (80, 0), (80, 50), (0, 50)]
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        sketch.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)))
    doc.recompute()
    wall = tool(doc, "PartDesign_SheetMetalBaseWall", sketch.Name)
    up = tool(doc, "PartDesign_SheetMetalFlange", wall.Name, edge(wall.Shape, 50, 1))
    down = tool(doc, "PartDesign_SheetMetalFlange", up.Name, edge(up.Shape, 0, 0))
    solid = body.getSolidBody(down)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("PartDesign_SheetMetalFlatten", 1)
    settle(1)
    doc.recompute()
    return next(o for o in solid.InList if o.isDerivedFrom("PartDesign::SheetMetalFlatPattern"))


def page_view():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def ink(x, y):
    """dark pixels of the page round a place, in mm from the sheet's lower left: past the
    view's outline, where nothing but a label is"""
    img = QtGui.QImage(140, 60, QtGui.QImage.Format_RGB32)
    img.fill(QtCore.Qt.white)
    p = QtGui.QPainter(img)
    page_view().scene().render(p, QtCore.QRectF(0, 0, 140, 60),
                               QtCore.QRectF(x * 10 - 70, -y * 10 - 30, 140, 60))
    p.end()
    return sum(img.pixelColor(i, j).lightness() < 100 for i in range(140) for j in range(60))


def body():
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    doc = FreeCAD.newDocument("Bracket")
    flat = flat_of_a_bracket(doc)
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [flat]
    view.Direction = (0, 0, 1)
    view.XDirection = (1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X, view.Y = 130, 130
    doc.recompute()
    page.ViewObject.show()
    settle(4)
    # where the labels will stand: 12 mm past the ends of the bend lines
    places = [(130 - 56, 130 + 24.18), (130 + 56, 130 - 24.18)]
    before = [ink(*p) for p in places]
    check("nothing is there before", before == [0, 0], before)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name)
    FreeCADGui.runCommand("TechDraw_ImportEdgeLabels")
    settle(2)
    labels = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawEdgeLabel"]
    check("a label for each bend", len(labels) == 2, [o.Text for o in labels])
    at = [(round(i.scenePos().x()), round(i.scenePos().y()))
          for i in page_view().scene().items() if i.type() == BALLOON]
    check("each is hung on the view on the page", at == [(1300, -1300)] * 2, at)
    after = [ink(view.X.Value + o.X.Value + (-4 if o.X.Value < 0 else 4),
                 view.Y.Value + o.Y.Value) for o in labels]
    check("each one's text is drawn at its place", len(after) == 2 and min(after) > 50, after)


def run():
    try:
        body()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
