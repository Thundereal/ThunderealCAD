"""What PMI_Dimension makes of what is picked: an edge, equal holes, and too much.

The user, 2026-12-23, their first dimension: "at first, I select an edge, it says edge length
dimension is not supported. We should support that" (register 972). And three holes picked made
a distance between the first two, the third dropped without a word.

A 60 x 40 x 10 Body with four holes of 6 and one of 10. Claims:

  - one straight edge: its length, 60, no message;
  - the four holes: one diameter, "4X", no message;
  - two holes: the distance between them, as before; two rims of one hole: its diameter;
  - three holes not of one size: a message, and nothing made, the undo list as it was;
  - each is one undo step;
  - an arc of a circle: its radius (the user, 2026-12-23: "radius"), several of one size one
    radius, "4X"; a whole rim its diameter, and so do the two arcs of a rim in halves; two
    arcs of two circles the distance between them, as before.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = App.Vector
state = {"done": False}
boxes = []
SPOTS = ((10, 10), (50, 10), (10, 30), (50, 30))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def sweep():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            boxes.append(w.text())
            w.close()


SWEEPER = QtCore.QTimer()
SWEEPER.timeout.connect(sweep)
SWEEPER.start(200)


def face(shape, x, y, r):
    for i, f in enumerate(shape.Faces):
        if f.isInside(V(x + r, y, 5), 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no hole at %s" % ((x, y),))


def edge(shape, *points):
    import Part

    for i, e in enumerate(shape.Edges):
        if all(e.distToShape(Part.Vertex(p))[0] < 1e-6 for p in points):
            return "Edge%d" % (i + 1)
    raise AssertionError("no edge at %s" % (points,))


def picker(doc, part):
    """dimension(*subs): what the command makes of the picks on the part's tip, the new
    dimension or None; what it says is in boxes"""
    tip = part.Tip

    def dimension(*subs):
        del boxes[:]
        before = [o.Name for o in doc.Objects]
        Gui.Selection.clearSelection()
        for sub in subs:
            Gui.Selection.addSelection(doc.Name, part.Name, "%s.%s" % (tip.Name, sub))
        Gui.runCommand("PMI_Dimension")
        settle(1)
        sweep()
        new = [o for o in doc.Objects
               if o.Name not in before and o.TypeId == "PMI::Dimension"]
        return new[0] if new else None

    return dimension


def claim(what, dim, kind, value, text):
    check("%s: no message" % what, not boxes, boxes)
    if check("%s: a dimension" % what, dim is not None):
        check("%s: %s %s" % (what, kind, value),
              dim.Type == kind and abs(dim.Nominal.Value - value) < 1e-6,
              (dim.Type, dim.Nominal))
        check("%s: says it" % what, dim.EquivalentText == text,
              dim.EquivalentText.encode("unicode_escape"))
        check("%s: right" % what, dim.Condition == "Ok", dim.ConditionMessage)


def arcs():
    """A 60 x 40 x 10 Body, its corners round, 5; a hole of 8 in its middle, a slot over it"""
    doc = App.newDocument("PMIDimensionArcs")
    doc.UndoMode = 1
    part = doc.addObject("PartDesign::Body", "Body")
    box = part.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 60, 40, 10
    doc.recompute()
    fillet = part.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, [edge(box.Shape, V(x, y, 1), V(x, y, 9)) for x in (0, 60) for y in (0, 40)])
    fillet.Radius = 5
    hole = part.newObject("PartDesign::SubtractiveCylinder", "Hole")
    hole.Radius, hole.Height = 4, 10
    hole.Placement = App.Placement(V(30, 20, 0), App.Rotation())
    slot = part.newObject("PartDesign::SubtractiveBox", "Slot")
    slot.Length, slot.Width, slot.Height = 30, 4, 3
    slot.Placement = App.Placement(V(15, 18, 7), App.Rotation())
    doc.recompute()
    settle(1)
    shape = part.Tip.Shape
    dimension = picker(doc, part)
    s = 5 * 0.5 ** 0.5
    corners = [edge(shape, V(abs(x - 5 + s), abs(y - 5 + s), 10), V(x, abs(y - 5), 10))
               for x in (0, 60) for y in (0, 40)]
    undo = doc.UndoCount
    claim("an arc", dimension(corners[0]), "Radius", 5, "R5.00")
    check("an arc: one undo step", doc.UndoCount == undo + 1, (undo, doc.UndoCount))
    claim("four arcs", dimension(*corners), "Radius", 5, "4X R5.00")
    claim("two arcs", dimension(*corners[:2]), "Distance", 30, "30.00")
    claim("a whole rim", dimension(edge(shape, V(34, 20, 0), V(26, 20, 0))), "Diameter", 8,
          "\u23008.00")
    halves = [edge(shape, V(30, y, 10)) for y in (16, 24)]
    claim("one half of a rim", dimension(halves[0]), "Radius", 4, "R4.00")
    claim("a rim in halves", dimension(*halves), "Diameter", 8, "\u23008.00")
    Gui.Selection.clearSelection()
    Gui.ActiveDocument.ActiveView.viewIsometric()
    Gui.SendMsgToActiveView("ViewFit")
    settle(1)
    Gui.ActiveDocument.ActiveView.saveImage(os.path.join(OUT, "arcs.png"), 1200, 800, "#FFFFFF")


def body():
    Gui.activateWorkbench("PartDesignWorkbench")
    doc = App.newDocument("PMIDimensionPicks")
    doc.UndoMode = 1
    part = doc.addObject("PartDesign::Body", "Body")
    box = part.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 60, 40, 10
    for x, y, r in [(x, y, 3) for x, y in SPOTS] + [(30, 20, 5)]:
        hole = part.newObject("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height = r, 10
        hole.Placement = App.Placement(V(x, y, 0), App.Rotation())
    doc.recompute()
    settle(1)
    shape = part.Tip.Shape
    dimension = picker(doc, part)

    holes = [face(shape, x, y, 3) for x, y in SPOTS]
    big = face(shape, 30, 20, 5)
    undo = doc.UndoCount
    claim("one edge", dimension(edge(shape, V(5, 0, 10), V(55, 0, 10))),
          "CurveLength", 60, "60.00")
    check("one edge: one undo step", doc.UndoCount == undo + 1, (undo, doc.UndoCount))
    undo = doc.UndoCount
    claim("four holes", dimension(*holes), "Diameter", 6, "4X \u23006.00")
    check("four holes: one undo step", doc.UndoCount == undo + 1, (undo, doc.UndoCount))
    claim("two holes", dimension(*holes[:2]), "Distance", 40, "40.00")
    rims = [edge(shape, V(13, 10, z), V(7, 10, z)) for z in (0, 10)]
    claim("two rims of one hole", dimension(*rims), "Diameter", 6, "\u23006.00")

    undo, objects = doc.UndoCount, [o.Name for o in doc.Objects]
    made = dimension(holes[0], holes[1], big)
    check("three holes not of one size: no dimension", made is None)
    check("... a message says so", len(boxes) == 1 and "3 elements" in boxes[0], boxes)
    check("... and nothing is left of it",
          doc.UndoCount == undo and [o.Name for o in doc.Objects] == objects,
          (undo, doc.UndoCount, [o.Name for o in doc.Objects if o.Name not in objects]))
    Gui.Selection.clearSelection()
    Gui.ActiveDocument.ActiveView.viewIsometric()
    Gui.SendMsgToActiveView("ViewFit")
    settle(1)
    Gui.ActiveDocument.ActiveView.saveImage(os.path.join(OUT, "dimensions.png"), 1200, 800,
                                            "#FFFFFF")


def run():
    try:
        body()
        arcs()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
