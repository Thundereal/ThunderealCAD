# SPDX-License-Identifier: LGPL-2.1-or-later
"""Upstream's scale and placement fixes, ported (543).

  - port of upstream 28ff03a081 and 23297f5045 (edi271, johndoe2323): an axonometric
    length dimension on a view drawn at 1:2 reads the edge's own length, and its line
    spans the edge as drawn, as they do at 1:1;
  - port of upstream 02c6a90c16 (wandererfan): the bolt circle centre lines of three
    holes on a view drawn at 1:2 and turned 30 degrees run through the holes.
"""
import math
import os
import re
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


def edges_of(view):
    out = []
    i = 0
    while True:
        try:
            e = view.getEdgeByIndex(i)
        except Exception:
            break
        if e is None:
            break
        out.append(e)
        i += 1
    return out


def new_page(doc):
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(),
                                "Mod/TechDraw/Templates/A4_Landscape_blank.svg")
    page.Template = tpl
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(1.5)
    return page


def axo_row(doc, page, box, scale):
    view = doc.addObject("TechDraw::DrawViewPart", "Axo")
    page.addView(view)
    view.Source = [box]
    view.Direction = FreeCAD.Vector(1, -1, 1)
    view.ScaleType = "Custom"
    view.Scale = scale
    doc.recompute()
    settle(1.5)
    edges = edges_of(view)
    # the vertical edge is the box's Height (10 mm); a second edge not parallel to it
    # gives the extension lines' direction
    first = None
    second = None
    for i, e in enumerate(edges):
        d = e.Vertexes[1].Point - e.Vertexes[0].Point
        if d.Length < 1e-6:
            continue
        if first is None and abs(d.x) < 1e-6:
            first = i
        elif second is None and abs(d.x) > 1e-3:
            second = i
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, "Edge%d" % first)
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, "Edge%d" % second)
    before = set(o.Name for o in doc.Objects)
    FreeCADGui.runCommand("TechDraw_AxoLengthDimension")
    settle(1.5)
    dims = [o for o in doc.Objects
            if o.Name not in before and o.TypeId == "TechDraw::DrawViewDimension"]
    if not check("1:%g axonometric: one dimension made" % (1 / scale), len(dims) == 1,
                 [o.Name for o in dims]):
        return
    dim = dims[0]
    # the text it draws: measured in the model (MeasureType True), or worked
    # out from the view and written into FormatSpec when nothing in the model is
    # picked
    text = dim.getText()
    note("INFO 1:%g axonometric: MeasureType %s, FormatSpec %r, raw %.4f, text %r"
         % (1 / scale, dim.MeasureType, dim.FormatSpec, dim.getRawValue(), text))
    number = re.match(r"\s*(-?[0-9]+(?:\.[0-9]*)?)", text or "")
    check("1:%g axonometric: the 10 mm edge reads 10" % (1 / scale),
          number is not None and abs(float(number.group(1)) - 10.0) < 1e-6, text)
    # the dimension line runs between the edge's ends as drawn, at the view's scale
    span = (dim.getLinearPoints()[1] - dim.getLinearPoints()[0]).Length
    drawn = (edges[first].Vertexes[1].Point - edges[first].Vertexes[0].Point).Length * scale
    check("1:%g axonometric: the dimension line spans the edge as drawn" % (1 / scale),
          abs(span - drawn) < 1e-6, "line %.3f, edge as drawn %.3f" % (span, drawn))
    # the arrow tips are kept at 1:1
    tips = dim.getArrowPositions()
    mid = (tips[0] + tips[1]) * (0.5 * scale)
    off = math.hypot(dim.X - mid.x, dim.Y - mid.y)
    check("1:%g axonometric: the text sits by its dimension line (within 4 mm)" % (1 / scale),
          off < 4.0, "text (%.2f, %.2f), line middle (%.2f, %.2f)" % (dim.X, dim.Y, mid.x, mid.y))


def bolt_row(doc, page):
    import Part
    plate = Part.makeBox(100, 100, 5, FreeCAD.Vector(-50, -50, 0))
    centres = []
    for k in range(3):
        a = math.radians(20 + 120 * k)
        centres.append(FreeCAD.Vector(30 * math.cos(a) + 10, 30 * math.sin(a) - 5, 0))
    for c in centres:
        plate = plate.cut(Part.makeCylinder(4, 5, c))
    feat = doc.addObject("Part::Feature", "Plate")
    feat.Shape = plate
    view = doc.addObject("TechDraw::DrawViewPart", "Bolts")
    page.addView(view)
    view.Source = [feat]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.ScaleType = "Custom"
    view.Scale = 0.5
    view.Rotation = 30
    view.X = 200
    view.Y = 100
    doc.recompute()
    settle(1.5)
    holes = []
    for i, e in enumerate(edges_of(view)):
        if isinstance(e.Curve, Part.Circle):
            holes.append((i, e.Curve.Center, e.Curve.Radius))
    if not check("bolt circle: the three holes are drawn", len(holes) == 3, len(holes)):
        return
    count = len(edges_of(view))
    FreeCADGui.Selection.clearSelection()
    for i, _c, _r in holes:
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, "Edge%d" % i)
    FreeCADGui.runCommand("TechDraw_ExtensionHoleCircle")
    settle(1.5)
    added = edges_of(view)[count:]
    big = [e for e in added if isinstance(e.Curve, Part.Circle)]
    lines = [e for e in added if isinstance(e.Curve, Part.Line)
             or e.Curve.TypeId == "Part::GeomLine"]
    if not check("bolt circle: one circle and three centre lines made",
                 len(big) == 1 and len(lines) == 3, (len(big), len(lines))):
        return
    worst = 0.0
    for _i, c, _r in holes:
        worst = max(worst, abs((c - big[0].Curve.Center).Length - big[0].Curve.Radius))
    check("bolt circle: the circle runs through the three hole centres (within 0.01 mm)",
          worst < 0.01, "worst %.4f" % worst)
    worst = 0.0
    for _i, c, _r in holes:
        worst = max(worst, min(line.distToShape(Part.Vertex(c))[0] for line in lines))
    check("bolt circle: a centre line runs through each hole centre (within 0.01 mm)",
          worst < 0.01, "worst %.4f" % worst)


def run():
    try:
        import TechDrawGui  # noqa: F401
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(1.0)
        doc = FreeCAD.newDocument("ScalePlace")
        box = doc.addObject("Part::Box", "Block")
        box.Length = 40
        box.Width = 20
        box.Height = 10
        page = new_page(doc)
        for scale in (1.0, 0.5):
            axo_row(doc, page, box, scale)
        bolt_row(doc, page)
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
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
