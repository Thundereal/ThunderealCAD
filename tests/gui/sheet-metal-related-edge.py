"""A sheet metal panel and an edge that is only related to the lost one (register 1048).

A flange stands on one half of a plate's edge that a notch cut in two. The
half is then taken away by a cut before the flange. Nothing came of that
half; the other half is still there, and it is not the same edge: both came
of the plate's one edge.

  - the flange's panel takes the other half, the one edge related to the
    lost one: listed, marked, its tip and the panel's line saying that it
    is related and not the same element, lit in the view, the flange made
    and in error as guessed until OK, the error naming the guess the same
    way;
  - Cancel leaves the reference as it was, missing;
  - where two edges are related to the lost one -- the middle piece of
    three is taken away -- none is taken: the row stays missing, its tip
    and the panel's line say that several could be meant, the flange is in
    error as before and not as guessed.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SheetMetalRelatedEdge"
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


def wait(seconds):
    """Events for that long: a panel that rebuilds on a timer"""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def panel():
    """The open task panel's widgets by object name"""
    dlg = FreeCADGui.Control.activeDialog()
    if not dlg:
        return None
    view = FreeCADGui.getMainWindow().findChild(QtWidgets.QWidget, "TaskView")
    found = {}
    # the open panel's only: a closed one's widgets may not be gone yet
    for w in (view or FreeCADGui.getMainWindow()).findChildren(QtWidgets.QWidget):
        if w.objectName() and w.isVisible():
            found.setdefault(w.objectName(), w)
    return found


def press(which):
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = w.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(60)
            return True
    return False


def wall(doc, body, name, corners):
    """A plate of the body's on the XY plane"""
    sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
    for i in range(len(corners)):
        a, b = corners[i], corners[(i + 1) % len(corners)]
        sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    made = body.newObject("PartDesign::SheetMetalBaseWall", name)
    made.Profile = sketch
    doc.recompute()
    return made


def cut(doc, body, name, boxes):
    """A pocket of rectangles through the plate, from above it"""
    sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
    sketch.MapMode = "Deactivated"
    sketch.Placement = FreeCAD.Placement(V(0, 0, 5), FreeCAD.Rotation())
    for x0, y0, x1, y1 in boxes:
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for i in range(4):
            a, b = pts[i], pts[(i + 1) % 4]
            sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    made = body.newObject("PartDesign::Pocket", name)
    made.Profile = sketch
    made.Length = 10
    doc.recompute()
    return made


def top(shape):
    """The height of the plate's upper side"""
    return max(v.Point.z for v in shape.Vertexes)


def piece(shape, x, y0, y1):
    """The straight edge of the plate's upper side at x that runs from y0 to y1, as
    "EdgeN"; None where there is none"""
    z = top(shape)
    want = sorted([(x, y0, z), (x, y1, z)])
    for i, e in enumerate(shape.Edges):
        if len(e.Vertexes) != 2:
            continue
        got = sorted(tuple(v.Point) for v in e.Vertexes)
        if all(abs(g - w) < 1e-6 for p, q in zip(got, want) for g, w in zip(p, q)):
            return "Edge%d" % (i + 1)
    return None


def lit():
    return [(o.ObjectName, list(o.SubElementNames)) for o in FreeCADGui.Selection.getSelectionEx()]


def run():
    try:
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        doc = FreeCAD.newDocument(DOC)
        view = FreeCADGui.ActiveDocument.ActiveView

        # -- one related edge: taken in the panel, and marked as that --------
        body = doc.addObject("PartDesign::Body", "Body")
        view.setActiveObject("pdbody", body)
        plate = wall(doc, body, "Plate", [(0, 0), (40, 0), (40, 20), (0, 20)])
        # the left edge in two halves: 0..8 and 12..20
        notch = cut(doc, body, "Notch", [(-5, 8, 5, 12)])
        # what takes the upper half away, not yet
        away = cut(doc, body, "Away", [(-5, 12, 5, 25)])
        away.Suppress = True
        doc.recompute()
        upper = piece(away.Shape, 0, 12, 20)
        flange = body.newObject("PartDesign::SheetMetalFlange", "Flange")
        flange.Edges = (away, [upper] if upper else [])
        doc.recompute()
        made = upper is not None and "Invalid" not in flange.State
        away.Suppress = False
        doc.recompute()
        pump(10)
        lower = piece(away.Shape, 0, 0, 8)
        if not check(
            "the upper half of the edge taken away, the flange on it is in error, its "
            "reference missing; the lower half is there",
            made
            and lower is not None
            and piece(away.Shape, 0, 12, 20) is None
            and "Invalid" in flange.State
            and flange.Edges[1][0].startswith("?"),
            (plate.State, notch.State, upper, made, lower, flange.State, flange.Edges[1]),
        ):
            return finish()

        FreeCADGui.Selection.clearSelection()
        FreeCADGui.ActiveDocument.setEdit(flange.Name)
        pump()
        wait(0.3)
        w = panel() or {}
        edges = w.get("listEdges")
        said = w.get("labelRefound")
        row = edges.item(0) if edges is not None and edges.count() == 1 else None
        check(
            "its panel takes the lower half, the one edge related to the lost one: listed, "
            "the flange made, in error as guessed until OK, the edge lit in the view",
            row is not None
            and row.text() == lower
            and flange.Edges[1] == [lower]
            and guessed(flange)
            and not flange.Shape.isNull()
            and lit() == [(away.Name, [lower])],
            (row and row.text(), lower, flange.Edges[1], flange.State,
             flange.getStatusString(), lit()),
        )
        check(
            "the row's tip says it is related to the lost edge and not the same element",
            row is not None
            and upper in row.toolTip()
            and "related" in row.toolTip()
            and "not the same element" in row.toolTip()
            and "found again" not in row.toolTip(),
            row and row.toolTip(),
        )
        check(
            "the panel's line says so: the lower half in place of the upper, related, not "
            "the same element",
            said is not None
            and said.isVisible()
            and "related, not the same element" in said.text()
            and upper in said.text()
            and (lower or "?") in said.text(),
            said and said.text(),
        )
        check(
            "and the feature's error names the guess the same way",
            "related, not the same element" in flange.getStatusString(),
            flange.getStatusString(),
        )
        press(QtWidgets.QDialogButtonBox.Cancel)
        pump(20)
        doc.recompute()
        check(
            "Cancel leaves the reference as it was, missing",
            flange.Edges[1][0].startswith("?") and "Invalid" in flange.State,
            (flange.Edges[1], flange.State),
        )

        # -- two related edges: none is taken ---------------------------------
        body2 = doc.addObject("PartDesign::Body", "Body2")
        view.setActiveObject("pdbody", body2)
        wall(doc, body2, "Plate2", [(100, 0), (140, 0), (140, 30), (100, 30)])
        # the left edge in three pieces: 0..6, 10..20 and 24..30
        cut(doc, body2, "Twin", [(95, 6, 105, 10), (95, 20, 105, 24)])
        # what takes the middle piece away, not yet
        away2 = cut(doc, body2, "Away2", [(95, 10, 105, 20)])
        away2.Suppress = True
        doc.recompute()
        middle = piece(away2.Shape, 100, 10, 20)
        second = body2.newObject("PartDesign::SheetMetalFlange", "Second")
        second.Edges = (away2, [middle] if middle else [])
        doc.recompute()
        made = middle is not None and "Invalid" not in second.State
        away2.Suppress = False
        doc.recompute()
        pump(10)
        if not check(
            "the middle piece of three taken away, the flange on it is in error, its "
            "reference missing; the two outer pieces are there",
            made
            and piece(away2.Shape, 100, 0, 6) is not None
            and piece(away2.Shape, 100, 24, 30) is not None
            and piece(away2.Shape, 100, 10, 20) is None
            and "Invalid" in second.State
            and second.Edges[1][0].startswith("?"),
            (middle, made, second.State, second.Edges[1]),
        ):
            return finish()
        before = (list(second.Edges[1]), second.getStatusString())

        FreeCADGui.Selection.clearSelection()
        FreeCADGui.ActiveDocument.setEdit(second.Name)
        pump()
        wait(0.3)
        w = panel() or {}
        edges = w.get("listEdges")
        said = w.get("labelRefound")
        row = edges.item(0) if edges is not None and edges.count() == 1 else None
        check(
            "its panel takes neither: the one row still the missing reference, the flange "
            "in error as before and not as guessed, nothing lit",
            row is not None
            and row.text().startswith("?")
            and list(second.Edges[1]) == before[0]
            and "Invalid" in second.State
            and not guessed(second)
            and lit() == [],
            (row and row.text(), second.Edges[1], before, second.State,
             second.getStatusString(), lit()),
        )
        check(
            "the row's tip says that two edges are related to it and none is taken",
            row is not None
            and "2 elements are related" in row.toolTip()
            and "None is taken" in row.toolTip(),
            row and row.toolTip(),
        )
        check(
            "the panel's line says that several could be meant and nothing is taken",
            said is not None
            and said.isVisible()
            and "several could be meant" in said.text()
            and "Nothing is taken" in said.text()
            and "2 related elements" in said.text(),
            said and said.text(),
        )
        press(QtWidgets.QDialogButtonBox.Cancel)
        pump(20)
        doc.recompute()
        check(
            "Cancel leaves it so",
            list(second.Edges[1]) == before[0] and "Invalid" in second.State,
            (second.Edges[1], second.State),
        )
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
