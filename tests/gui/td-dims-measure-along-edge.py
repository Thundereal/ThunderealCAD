# SPDX-License-Identifier: LGPL-2.1-or-later
"""Arc Length and Axonometric length dimensions measure the model, and the
extension dimension commands say what to select.

Register 502: Create Arc Length Dimension made two cosmetic vertices and a
Distance with its length typed into the text (Arbitrary): it stayed at the
old length when the arc changed, a sweep past 180 deg came out wrong, and
its decimals were not the preference's. Register 504: the Axonometric length
dimension typed its value the same way. Now a dimension can measure one edge
along its curve (MeasureAlongEdge), projected or, with the edge's element of
the model as its 3D reference, True. Registers 503, 505, 507: the extension
commands that could not use the selection did nothing and said nothing, or
said it under an internal name; they now show "Incorrect Selection" and what
to select.

A cylinder sector (radius 20) seen from its top, a box seen isometric, each
on its own page. Claims:
  - Arc Length on the sector's 120 deg arc: 41.888 (2 pi 20 / 3), the arc
    symbol before it, the preference's decimals as a Length dimension of
    the same view has them; the sector made 90 deg and recomputed: 31.416;
    270 deg: 94.248, a sweep past 180 measured right;
  - on a cosmetic arc (no element of the model): measured as drawn;
  - saved and opened again: still live -- not Arbitrary, the value follows
    a change made after the open;
  - Axonometric length on the box's isometric edge along x and one along
    y: the box's length, 60, measured True; the box made 80 long: 80;
  - refused, each with "Incorrect Selection" and what to select: Arc Length
    on a straight edge; Axonometric with two parallel edges, and with one
    edge; a horizontal chain and a horizontal chamfer with one vertex.
"""
import math
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
ARC = "\u25e0"
counts = {"pass": 0, "fail": 0}
boxes = []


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
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def close_boxes():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            boxes.append((w.windowTitle(), w.text()))
            w.done(0)


def recompute(doc):
    doc.recompute()
    end = time.time() + 60
    while time.time() < end:
        settle(0.2)
        if not any(hasattr(o, "waitingForResult") and o.waitingForResult()
                   for o in doc.Objects):
            break
    settle(0.5)


def page_with(doc, name, source, direction, scale=2.0):
    page = doc.addObject("TechDraw::DrawPage", "Page" + name)
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template" + name)
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                "A4_LandscapeTD.svg")
    page.Template = tpl
    view = doc.addObject("TechDraw::DrawViewPart", "View" + name)
    page.addView(view)
    view.Source = [source]
    view.Direction = direction
    view.ScaleType = "Custom"
    view.Scale = scale
    recompute(doc)
    page.ViewObject.doubleClicked()
    settle(1.0)
    return page, view


def edges(view):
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


def arc_edge(view):
    for i, e in enumerate(edges(view)):
        if "Circle" in type(e.Curve).__name__ and not e.isClosed():
            return "Edge%d" % i
    return None


def straight_edge(view):
    for i, e in enumerate(edges(view)):
        if "Line" in type(e.Curve).__name__:
            return "Edge%d" % i
    return None


def run_on(cmd, doc, view, subs):
    FreeCADGui.Selection.clearSelection()
    for s in subs:
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, s)
    settle(0.2)
    before = set(o.Name for o in doc.Objects)
    mark = len(boxes)
    FreeCADGui.runCommand(cmd, 0)
    settle(1.0)
    made = [o for o in doc.Objects if o.Name not in before
            and o.TypeId == "TechDraw::DrawViewDimension"]
    return (made[0] if made else None), boxes[mark:]


def source_edge(obj, source):
    """the edge of obj a projected edge's source name names: the mapped name,
    without the projection's own tag after it"""
    if not source:
        return None
    tag = source.rfind(";:H")
    mapped = source[:tag] if tag >= 0 else source
    for i in range(1, len(obj.Shape.Edges) + 1):
        if obj.Shape.getElementMappedName("Edge%d" % i) == mapped:
            return obj.Shape.Edges[i - 1]
    return None


def value(dim):
    try:
        return dim.getRawValue()
    except Exception:
        return None


def decimals(text):
    m = re.search(r"\d+\.(\d+)", text or "")
    return len(m.group(1)) if m else 0


def refused(said, words):
    """a box saying what to select. macOS draws no title on a message box,
    and Qt's static ones leave it empty there: the title is read elsewhere"""
    import sys
    titled = (lambda t: t in ("Incorrect Selection", "")) if sys.platform == "darwin" else (
        lambda t: t == "Incorrect Selection")
    return any(titled(t) and words in x for t, x in said)


def run():
    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(close_boxes)
    watchdog.start(200)
    try:
        import TechDrawGui  # noqa: F401
        # the workbench registers its Python commands (Axonometric length)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(1.0)
        doc = FreeCAD.newDocument("AlongEdge")
        sector = doc.addObject("Part::Cylinder", "Sector")
        sector.Radius = 20
        sector.Height = 5
        sector.Angle = 120
        page, view = page_with(doc, "Arc", sector, V(0, 0, 1))
        arc = arc_edge(view)
        dim, said = run_on("TechDraw_ExtensionCreateLengthArc", doc, view, [arc])
        recompute(doc)
        check("Arc Length on a 120 deg arc of R20: 2 pi 20 / 3, measured along it, the "
              "arc of the model (True)",
              dim is not None and abs(value(dim) - 2 * math.pi * 20 / 3) < 1e-3
              and getattr(dim, "MeasureAlongEdge", False) and not dim.Arbitrary and dim.MeasureType == "True",
              (arc, dim and value(dim), dim and dim.MeasureType, said))
        text = dim.getText() if dim else ""
        length = None
        straight = straight_edge(view)
        if straight:
            FreeCADGui.Selection.clearSelection()
            length = doc.addObject("TechDraw::DrawViewDimension", "Length")
            length.Type = "Distance"
            length.References2D = [(view, straight)]
            page.addView(length)
            recompute(doc)
        check("... the arc symbol before it, the preference's decimals as a Length "
              "dimension's", text.startswith(ARC) and length is not None
              and decimals(text) == decimals(length.getText()),
              (text, length and length.getText()))
        sector.Angle = 90
        recompute(doc)
        check("the sector made 90 deg: the dimension follows, 2 pi 20 / 4",
              dim is not None and abs(value(dim) - 2 * math.pi * 20 / 4) < 1e-3,
              dim and value(dim))
        sector.Angle = 270
        recompute(doc)
        check("270 deg: a sweep past 180 measured right, 3 pi 20 / 2",
              dim is not None and abs(value(dim) - 3 * math.pi * 20 / 2) < 1e-3,
              dim and value(dim))
        # a cosmetic arc: nothing of the model under it
        view.makeCosmeticCircleArc(V(40, 0, 0), 10, 0, 90)
        recompute(doc)
        cos = None
        expect = None
        for i, e in enumerate(edges(view)):
            if ("Circle" in type(e.Curve).__name__ and not e.isClosed()
                    and "Edge%d" % i != arc):
                cos, expect = "Edge%d" % i, e.Length
        note("INFO the cosmetic arc: %s, %s long as the view gives it" % (cos, expect))
        cdim, said = run_on("TechDraw_ExtensionCreateLengthArc", doc, view, [cos] if cos else [])
        recompute(doc)
        check("on a cosmetic arc (R10, 90 deg): measured as drawn, its length along it",
              cdim is not None and cdim.MeasureType == "Projected" and expect is not None
              and abs(value(cdim) - expect) < 1e-3,
              (cos, cdim and cdim.MeasureType, cdim and value(cdim), said))
        check("... and it is no error (972)", cdim is not None and "Invalid" not in cdim.State,
              cdim and (cdim.State, cdim.getStatusString()))
        # saved and opened again: still live
        path = os.path.join(OUT, "along-edge.FCStd")
        name = dim.Name if dim else ""
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        settle(0.5)
        doc = FreeCAD.openDocument(path)
        recompute(doc)
        dim = doc.getObject(name)
        doc.getObject("Sector").Angle = 120
        recompute(doc)
        check("saved and opened again: not Arbitrary, and it follows a change after "
              "the open (back to 120 deg)",
              dim is not None and getattr(dim, "MeasureAlongEdge", False) and not dim.Arbitrary
              and abs(value(dim) - 2 * math.pi * 20 / 3) < 1e-3,
              dim and (getattr(dim, "MeasureAlongEdge", False), dim.Arbitrary, value(dim)))
        view = doc.getObject("ViewArc")
        # refused: a straight edge
        _, said = run_on("TechDraw_ExtensionCreateLengthArc", doc, view, [straight_edge(view)])
        check("Arc Length on a straight edge: refused, saying to select an arc",
              refused(said, "arc"), said)

        # Axonometric
        box = doc.addObject("Part::Box", "Block")
        box.Length, box.Width, box.Height = 60, 30, 20
        recompute(doc)
        apage, aview = page_with(doc, "Iso", box, V(1, 1, 1), 1.0)
        es = edges(aview)
        # the box's edges along x and along y, by their 3D source
        names = aview.getEdgeNames()
        along = {}
        for i, (nm, src, idx) in enumerate(names):
            e3 = source_edge(box, src)
            if e3 is None:
                continue
            d = e3.Vertexes[1].Point.sub(e3.Vertexes[0].Point)
            key = "x" if abs(abs(d.x) - d.Length) < 1e-6 else (
                "y" if abs(abs(d.y) - d.Length) < 1e-6 else None)
            if key and key not in along:
                along[key] = "Edge%d" % i
        note("INFO isometric edges along x and y: %s" % along)
        adim, said = run_on("TechDraw_AxoLengthDimension", doc, aview,
                            [along.get("x", ""), along.get("y", "")])
        recompute(doc)
        check("Axonometric length on the box's x edge: 60, measured True, not typed",
              adim is not None and adim.MeasureType == "True" and not adim.Arbitrary
              and abs(value(adim) - 60) < 1e-6,
              (adim and adim.MeasureType, adim and value(adim), said))
        box.Length = 80
        recompute(doc)
        check("... the box made 80 long: it follows", adim is not None
              and abs(value(adim) - 80) < 1e-6, adim and value(adim))
        # two parallel edges: the x edge and another of the box's x edges
        xs = []
        for i, (nm, src, idx) in enumerate(aview.getEdgeNames()):
            e3 = source_edge(box, src)
            if e3 is None:
                continue
            d = e3.Vertexes[1].Point.sub(e3.Vertexes[0].Point)
            if abs(abs(d.x) - d.Length) < 1e-6:
                xs.append("Edge%d" % i)
        _, said = run_on("TechDraw_AxoLengthDimension", doc, aview, xs[:2])
        check("Axonometric with two parallel edges: refused, saying they must not be "
              "parallel", refused(said, "not parallel"), (xs[:2], said))
        _, said = run_on("TechDraw_AxoLengthDimension", doc, aview, xs[:1])
        check("... with one edge: refused under Incorrect Selection", refused(said, "edges"),
              said)
        # chain and chamfer with one vertex
        _, said = run_on("TechDraw_ExtensionCreateHorizChainDimension", doc, aview, ["Vertex0"])
        check("a horizontal chain with one vertex: refused, saying how many",
              refused(said, "two vertices"), said)
        _, said = run_on("TechDraw_ExtensionCreateHorizChamferDimension", doc, aview,
                         ["Vertex0"])
        check("a horizontal chamfer with one vertex: refused, saying which",
              refused(said, "two vertices"), said)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
