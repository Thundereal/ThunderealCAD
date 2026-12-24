"""Two references that became one element: a panel lists it once (register 1048).

A notch cuts an edge in two and a feature stands on both halves. Then the
notch no longer reaches the edge: it is whole again, and both halves' names
are answered by it, the element they came of. The panel that is opened took
it for the first half and left the second one missing -- what came of it was
listed already -- so the feature stayed in error over an edge it had.

  - a fillet on both halves: opened, its panel lists the whole edge once,
    the fillet made on it and in error as guessed until OK; the row's tip
    names both halves and says that it is listed once; the panel's line
    names both; OK keeps the one reference and the fillet is valid;
  - a fillet whose reference to a half, held by its name, is missing beside
    a reference to the whole edge itself: one row too (it was listed
    twice);
  - a sheet metal flange on both halves of a plate's edge: its panel lists
    the whole edge once, marked, the flange in error as guessed until OK.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "PanelWholeTakenOnce"
V = FreeCAD.Vector
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def guessed(obj):
    """In error as a panel's guess leaves it until OK (the user, 2026-12-13):
    made with what was guessed, and saying so"""
    return "Invalid" in obj.State and obj.getStatusString().startswith(
        "Guessed when this edit opened:"
    )


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def shown(kind, name):
    for w in mw().findChildren(kind):
        if w.objectName() == name and w.isVisible():
            return w
    return None


def tree_rows():
    widget = shown(QtWidgets.QTreeWidget, "treeWidgetReferences")
    return [widget.topLevelItem(i) for i in range(widget.topLevelItemCount())] if widget else []


def press(which):
    for w in mw().findChildren(QtWidgets.QDialogButtonBox):
        b = w.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(60)
            return True
    return False


def edge_from_to(shape, a, b):
    """The straight edge of shape that runs from a to b, as "EdgeN"; None where there is none"""
    ends = sorted([tuple(a), tuple(b)])
    for i, e in enumerate(shape.Edges):
        if len(e.Vertexes) != 2:
            continue
        got = sorted(tuple(v.Point) for v in e.Vertexes)
        if all(abs(g - w) < 1e-6 for p, q in zip(got, ends) for g, w in zip(p, q)):
            return "Edge%d" % (i + 1)
    return None


def rect(body, name, x0, y0, x1, y1, z):
    sketch = body.newObject("Sketcher::SketchObject", name)
    sketch.MapMode = "Deactivated"
    sketch.Placement = FreeCAD.Placement(V(0, 0, z), FreeCAD.Rotation())
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    return sketch


def notched_box(doc, name):
    """A body: a box 40 x 20 x 10, a pocket notching the middle of its top back
    edge; the pocket, its sketch, the two halves of the edge"""
    body = doc.addObject("PartDesign::Body", name)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    notch = body.newObject("PartDesign::Pocket", name + "Notch")
    middle = rect(body, name + "Middle", 15, 15, 25, 25, 10)
    notch.Profile = middle
    notch.Length = 3
    doc.recompute()
    left = edge_from_to(notch.Shape, (0, 20, 10), (15, 20, 10))
    right = edge_from_to(notch.Shape, (25, 20, 10), (40, 20, 10))
    return body, notch, middle, left, right


def whole_again(doc, notch, middle):
    """The notch moved off the edge; the edge, whole"""
    middle.Placement = FreeCAD.Placement(V(0, -10, 10), FreeCAD.Rotation())
    doc.recompute()
    pump(20)
    return edge_from_to(notch.Shape, (0, 20, 10), (40, 20, 10))


def fillets():
    doc = FreeCAD.ActiveDocument
    gdoc = FreeCADGui.getDocument(DOC)

    # both halves, then the whole
    body, notch, middle, left, right = notched_box(doc, "Both")
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (notch, [left, right])
    fillet.Radius = 1
    doc.recompute()
    made = None not in (left, right) and "Invalid" not in fillet.State
    whole = whole_again(doc, notch, middle)
    if not check(
        "a fillet on both halves of an edge; the notch moved off it, the edge is whole, the "
        "fillet in error, both references missing",
        made
        and whole is not None
        and "Invalid" in fillet.State
        and len(fillet.Base[1]) == 2
        and all(sub.startswith("?") for sub in fillet.Base[1]),
        (left, right, made, whole, fillet.State, fillet.Base[1]),
    ):
        return False
    FreeCADGui.Selection.clearSelection()
    gdoc.setEdit(fillet.Name)
    pump(120)
    items = tree_rows()
    row = items[0] if len(items) == 1 else None
    once = check(
        "its panel lists the whole edge once: one row, one reference, the fillet made on "
        "it and in error as guessed until OK",
        row is not None
        and row.text(0) == whole
        and fillet.Base[1] == [whole]
        and guessed(fillet)
        and not fillet.Shape.isNull(),
        ([i.text(0) for i in items], whole, fillet.Base[1], fillet.State,
         fillet.getStatusString()),
    )
    tip = items[0].toolTip(0) if items else ""
    check(
        "the row's tip names both halves and says that it is listed once",
        left in tip and right in tip and "listed once" in tip,
        tip,
    )
    line = shown(QtWidgets.QLabel, "message")
    said = line.text() if line else ""
    check(
        "the panel's line says of each half that it is the whole edge now",
        "%s is now %s" % (left, whole) in said and "%s is now %s" % (right, whole) in said,
        said,
    )
    # OK asks about a feature in error with a reference missing: only where
    # the panel left none
    press(QtWidgets.QDialogButtonBox.Ok if once else QtWidgets.QDialogButtonBox.Cancel)
    pump(60)
    doc.recompute()
    # the box, less the pocket 10 x 10 x 3, less a fillet of radius 1 along 40
    want = 40 * 20 * 10 - 300 - (1 - math.pi / 4) * 40
    check(
        "OK keeps the one reference: the fillet is valid, made along the whole edge",
        once
        and fillet.Base[1] == [whole]
        and "Invalid" not in fillet.State
        and abs(fillet.Shape.Volume - want) < 1e-6,
        (fillet.Base[1], fillet.State, fillet.Shape.Volume, want),
    )

    # one half missing beside the whole edge, held as it is
    body, notch, middle, left, right = notched_box(doc, "Beside")
    name = notch.Shape.getElementMappedName(left)
    second = body.newObject("PartDesign::Fillet", "Second")
    second.Base = (notch, [left])
    second.Radius = 1
    doc.recompute()
    whole = whole_again(doc, notch, middle)
    # the half by its name, which no element has now
    lost = ";" + name
    second.Base = (notch, [lost, whole])
    doc.recompute()
    if not check(
        "a fillet whose reference to a half, by its name, is missing beside one to the "
        "whole edge",
        whole is not None and "Invalid" in second.State and second.Base[1] == [lost, whole],
        (left, whole, second.State, second.Base[1]),
    ):
        return False
    FreeCADGui.Selection.clearSelection()
    gdoc.setEdit(second.Name)
    pump(120)
    items = tree_rows()
    check(
        "its panel lists the whole edge once: the half is that edge, which is listed",
        len(items) == 1
        and items[0].text(0) == whole
        and second.Base[1] == [whole]
        and guessed(second)
        and not second.Shape.isNull(),
        ([i.text(0) for i in items], whole, second.Base[1], second.State,
         second.getStatusString()),
    )
    tip = items[0].toolTip(0) if items else ""
    check(
        "the row's tip names the half and says that it is listed once",
        name in tip and "listed once" in tip,
        tip,
    )
    press(QtWidgets.QDialogButtonBox.Cancel)
    pump(60)
    doc.recompute()
    check(
        "Cancel leaves the references as they were, one missing",
        second.Base[1] == [lost, whole],
        second.Base[1],
    )
    return True


def flange():
    doc = FreeCAD.ActiveDocument
    body = doc.addObject("PartDesign::Body", "Sheet")
    FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
    outline = body.newObject("Sketcher::SketchObject", "PlateSketch")
    corners = [(0, 0), (40, 0), (40, 20), (0, 20)]
    for i in range(4):
        a, b = corners[i], corners[(i + 1) % 4]
        outline.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    plate = body.newObject("PartDesign::SheetMetalBaseWall", "Plate")
    plate.Profile = outline
    doc.recompute()
    # the left edge in two halves: 0..8 and 12..20
    notch = body.newObject("PartDesign::Pocket", "SheetNotch")
    notch.Profile = rect(body, "SheetMiddle", -5, 8, 5, 12, 5)
    notch.Length = 10
    doc.recompute()
    z = max(v.Point.z for v in notch.Shape.Vertexes)
    lower = edge_from_to(notch.Shape, (0, 0, z), (0, 8, z))
    upper = edge_from_to(notch.Shape, (0, 12, z), (0, 20, z))
    made = body.newObject("PartDesign::SheetMetalFlange", "Flange")
    made.Edges = (notch, [e for e in (lower, upper) if e])
    doc.recompute()
    was = None not in (lower, upper) and "Invalid" not in made.State
    notch.Suppress = True
    doc.recompute()
    pump(10)
    whole = edge_from_to(notch.Shape, (0, 0, z), (0, 20, z))
    if not check(
        "a flange on both halves of a plate's edge; the notch suppressed, the edge is "
        "whole, the flange in error, both references missing",
        was
        and whole is not None
        and "Invalid" in made.State
        and len(made.Edges[1]) == 2
        and all(sub.startswith("?") for sub in made.Edges[1]),
        (plate.State, lower, upper, was, whole, made.State, made.Edges[1]),
    ):
        return False
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.ActiveDocument.setEdit(made.Name)
    pump(60)
    edges = shown(QtWidgets.QListWidget, "listEdges")
    texts = [edges.item(i).text() for i in range(edges.count())] if edges else None
    check(
        "its panel lists the whole edge once: one row, one reference, the flange made on "
        "it and in error as guessed until OK",
        texts == [whole]
        and made.Edges[1] == [whole]
        and guessed(made)
        and not made.Shape.isNull(),
        (texts, whole, made.Edges[1], made.State, made.getStatusString()),
    )
    tip = edges.item(0).toolTip() if edges and edges.count() else ""
    check(
        "the row's tip names both halves and says that it is listed once",
        lower in tip and upper in tip and "listed once" in tip,
        tip,
    )
    line = shown(QtWidgets.QLabel, "labelRefound")
    said = line.text() if line else ""
    check(
        "the panel's line says of each half that it is the whole edge now",
        "%s is now %s" % (lower, whole) in said and "%s is now %s" % (upper, whole) in said,
        said,
    )
    press(QtWidgets.QDialogButtonBox.Cancel)
    pump(60)
    doc.recompute()
    check(
        "Cancel leaves the references as they were, both missing",
        len(made.Edges[1]) == 2 and all(sub.startswith("?") for sub in made.Edges[1]),
        made.Edges[1],
    )
    return True


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0
        )
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        pump(30)
        if fillets():
            flange()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
            pump()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
