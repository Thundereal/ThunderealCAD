"""A dress-up's reference whose element is gone takes a related element only as that, shown.

Register 1048. What came of an element is that element; what only came of
the same element as it did -- the other half of an edge that was split -- is
another one. A recompute takes neither. A panel, opened to edit, takes what
came of the lost element as before; where nothing did and ONE element is
related to it, the panel takes that one too, under the user's eyes, and its
mark says what it is: "related, not the same element"; OK is the user's yes.
Where SEVERAL are related and none is the element for certain, none is
taken: the row stays missing and says that there are several.

A box 40 x 20 x 10. A pocket notches the middle of its top back edge: two
halves. A fillet on the right half. Then a pocket put in before the fillet
takes the right half away: nothing came of it, the left half is related.

A second box; one pocket of two notches cuts its top front edge in three. A
fillet on the middle piece; then a pocket takes the middle piece away: the
two outer pieces are related to it, and neither is taken.

Claims:
  - the right half gone, the fillet is in error, its reference missing;
  - opened, its panel takes the left half: one row, the fillet made, in
    error as guessed until OK;
  - the row's tip says it is related and not the same element;
  - the panel's line says so too;
  - Cancel leaves the reference missing;
  - with two related pieces none is taken: the one row stays missing, its
    tip says two are related, the panel's line says several could be meant,
    and the fillet is in error as missing, not as guessed.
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
DOC = "DressUpRelated"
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


def selection():
    return [
        (s.ObjectName, list(s.SubElementNames)) for s in FreeCADGui.Selection.getSelectionEx("", 0)
    ]


def tree():
    for w in mw().findChildren(QtWidgets.QTreeWidget):
        if w.objectName() == "treeWidgetReferences" and w.isVisible():
            return w
    return None


def message():
    for w in mw().findChildren(QtWidgets.QLabel):
        if w.objectName() == "message" and w.isVisible():
            return w.text()
    return ""


def rows(widget):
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
        got = sorted(tuple(round(c, 6) for c in v.Point) for v in e.Vertexes)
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


def rects(body, name, boxes, z):
    """One sketch of several rectangles"""
    sketch = body.newObject("Sketcher::SketchObject", name)
    sketch.MapMode = "Deactivated"
    sketch.Placement = FreeCAD.Placement(V(0, 0, z), FreeCAD.Rotation())
    for x0, y0, x1, y1 in boxes:
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        for i in range(4):
            a, b = pts[i], pts[(i + 1) % 4]
            sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    return sketch


def missing_row(items):
    """The one row of a reference that is missing, or None"""
    return items[0] if len(items) == 1 and items[0].text(0).startswith("?") else None


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0
        )
        mw().showNormal()
        mw().setGeometry(QtGui.QGuiApplication.primaryScreen().availableGeometry())
        pump(30)
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        gdoc = FreeCADGui.getDocument(DOC)

        # one related element: taken, and marked as that
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        doc.recompute()
        notch = body.newObject("PartDesign::Pocket", "Notch")
        notch.Profile = rect(body, "Middle", 15, 15, 25, 25, 10)
        notch.Length = 3
        doc.recompute()
        right = edge_from_to(notch.Shape, (25, 20, 10), (40, 20, 10))
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (notch, [right])
        fillet.Radius = 1
        doc.recompute()
        made = "Invalid" not in fillet.State and right is not None
        gone = doc.addObject("PartDesign::Pocket", "Gone")
        away = rect(body, "Away", 25, 15, 45, 25, 10)
        body.insertObject(gone, notch, True)
        gone.Profile = away
        gone.Length = 3
        doc.recompute()
        pump(20)
        left = edge_from_to(gone.Shape, (0, 20, 10), (15, 20, 10))
        if not check(
            "the right half of the edge taken away, the fillet on it is in error, its "
            "reference missing; the left half is there",
            made
            and left is not None
            and edge_from_to(gone.Shape, (25, 20, 10), (40, 20, 10)) is None
            and "Invalid" in fillet.State
            and fillet.Base[1][0].startswith("?"),
            (made, left, fillet.State, fillet.Base[1]),
        ):
            return finish()

        FreeCADGui.Selection.clearSelection()
        gdoc.setEdit(fillet.Name)
        pump(120)
        items = rows(tree())
        row = items[0] if len(items) == 1 else None
        check(
            "its panel takes the left half, the one element related to the lost one: one "
            "row, the fillet made, in error as guessed until OK",
            row is not None
            and row.text(0) == left
            and fillet.Base[1] == [left]
            and guessed(fillet)
            and not fillet.Shape.isNull(),
            ([i.text(0) for i in items], left, fillet.Base[1], fillet.State,
             fillet.getStatusString()),
        )
        check(
            "the row's tip says it is related to the lost edge and not the same element",
            row is not None
            and right in row.toolTip(0)
            and "related" in row.toolTip(0)
            and "not the same element" in row.toolTip(0)
            and "found again" not in row.toolTip(0),
            row and row.toolTip(0),
        )
        said = message()
        check(
            "the panel's line says so: the left half in place of the right, related, not "
            "the same element",
            "related, not the same element" in said and right in said and (left or "?") in said,
            said,
        )
        check(
            "and the feature's error names the guess the same way",
            "related, not the same element" in fillet.getStatusString(),
            fillet.getStatusString(),
        )
        press(QtWidgets.QDialogButtonBox.Cancel)
        pump(60)
        doc.recompute()
        check(
            "Cancel leaves the reference as it was, missing",
            fillet.Base[1][0].startswith("?") and "Invalid" in fillet.State,
            (fillet.Base[1], fillet.State),
        )

        # two related elements: none is taken
        body2 = doc.addObject("PartDesign::Body", "Body2")
        box2 = body2.newObject("PartDesign::AdditiveBox", "Box2")
        box2.Length, box2.Width, box2.Height = 40, 20, 10
        doc.recompute()
        twin = body2.newObject("PartDesign::Pocket", "Twin")
        twin.Profile = rects(body2, "Two", [(8, -5, 12, 5), (28, -5, 32, 5)], 10)
        twin.Length = 3
        doc.recompute()
        middle = edge_from_to(twin.Shape, (12, 0, 10), (28, 0, 10))
        second = body2.newObject("PartDesign::Fillet", "Second")
        second.Base = (twin, [middle])
        second.Radius = 1
        doc.recompute()
        made = "Invalid" not in second.State and middle is not None
        gone2 = doc.addObject("PartDesign::Pocket", "Gone2")
        away2 = rect(body2, "Away2", 12, -5, 28, 5, 10)
        body2.insertObject(gone2, twin, True)
        gone2.Profile = away2
        gone2.Length = 3
        doc.recompute()
        pump(20)
        outer = [
            edge_from_to(gone2.Shape, (0, 0, 10), (8, 0, 10)),
            edge_from_to(gone2.Shape, (32, 0, 10), (40, 0, 10)),
        ]
        if not check(
            "the middle one of three pieces taken away, the fillet on it is in error, its "
            "reference missing; the two outer pieces are there",
            made
            and None not in outer
            and "Invalid" in second.State
            and second.Base[1][0].startswith("?"),
            (made, outer, second.State, second.Base[1]),
        ):
            return finish()
        FreeCADGui.Selection.clearSelection()
        gdoc.setEdit(second.Name)
        pump(120)
        items = rows(tree())
        row = missing_row(items)
        check(
            "two pieces are related to the lost one and neither is it for certain: none is "
            "taken, the one row stays missing",
            row is not None and len(second.Base[1]) == 1 and second.Base[1][0].startswith("?"),
            ([i.text(0) for i in items], second.Base[1]),
        )
        check(
            "the row says that two elements are related to it and none is taken",
            row is not None
            and "2 elements are related" in row.toolTip(0)
            and "None is taken" in row.toolTip(0),
            row and row.toolTip(0),
        )
        said = message()
        check(
            "the panel's line says several could be meant and nothing is taken",
            "several could be meant" in said and "Nothing is taken" in said,
            said,
        )
        check(
            "the fillet is in error as missing, not as guessed",
            "Invalid" in second.State and not guessed(second),
            (second.State, second.getStatusString()),
        )
        press(QtWidgets.QDialogButtonBox.Cancel)
        pump(60)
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
