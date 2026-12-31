# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document saved at once after a change stays as saved when the picture comes (register 1546).

The picture of a big shape is made beside the program and lands a moment after the change. The
colours held for it are put on it then, none of them a new one; the document was marked as changed
by that, and asked at its close whether to save what had just been saved.

Claims:
  1. a new big plate, saved at once: the document is as saved when its picture has come;
  2. so for the plate made anew with coloured faces, which are drawn in their colours;
  3. a colour set after that marks the document each time: a face's, an edge's, the shape's;
  4. the coming of the picture makes no undo step and opens none, the transaction log on and off;
  5. a link that keeps its colours in its view, and a compound of it that takes them: with the
     picture come each has its colours as before and the document is as saved, and a colour given
     to the link reaches the compound and marks the document.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from pivy import coin
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
RED, GREEN = (1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds, until=None):
    """Runs the event loop so long, or until that holds: how long it took"""
    began = time.monotonic()
    while time.monotonic() - began < seconds:
        QtWidgets.QApplication.processEvents()
        if until and until():
            break
        time.sleep(0.005)
    return round(time.monotonic() - began, 2)


def plate(height, side=30, pitch=10.0):
    size = pitch * (side + 1)
    wires = [
        Part.makePolygon([V(0, 0, 0), V(size, 0, 0), V(size, size, 0), V(0, size, 0), V(0, 0, 0)])
    ]
    for k in range(side * side):
        at = V(pitch * (k % side + 1), pitch * (k // side + 1), 0)
        hole = Part.Wire([Part.Circle(at, V(0, 0, 1), pitch * 0.3).toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, height))


def faceset(obj):
    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("SoBrepFaceSet"))
    search.setSearchingAll(True)
    search.apply(obj.ViewObject.RootNode)
    return search.getPath().getTail()


def drawn(obj):
    """How high the picture that is there reaches"""
    action = coin.SoGetBoundingBoxAction(coin.SbViewportRegion(100, 100))
    action.apply(obj.ViewObject.RootNode)
    # held: getMax() points into it, and reads 0 on macOS once it is let go
    box = action.getBoundingBox()
    return round(box.getMax()[2] - obj.Placement.Base.z, 2)


def triangles(obj):
    parts = faceset(obj).getField("partIndex")
    return sum(parts.getValues(0)) if parts.getNum() else 0


def steps(doc):
    return doc.UndoCount, doc.HasPendingTransaction


def colors(view):
    """What its faces are drawn in, the first one and the rest"""
    shown = [c[:3] for c in view.getDrawnColors().get("Face", [])]
    return shown[:1], set(shown[1:]), len(shown)


def through_a_link():
    doc = FreeCAD.newDocument("Through")
    gui = FreeCADGui.getDocument("Through")
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = plate(2)
    link = doc.addObject("App::Link", "Link")
    link.LinkedObject = obj
    doc.recompute()
    link.ViewObject.ChildViewProvider = "PartGui::ViewProviderPartExt"
    link.ViewObject.DefaultMode = 1
    child = link.ViewObject.ChildViewProvider
    over = doc.addObject("Part::Compound", "Over")
    over.Links = [link]
    doc.recompute()
    over.ViewObject.MapFaceColor = True
    pump(3)
    count = len(obj.Shape.Faces)
    child.DiffuseColor = [RED] + [GREEN] * (count - 1)
    want = ([RED[:3]], {GREEN[:3]}, count)
    pump(1)
    check("setup: the compound takes the link's colours", colors(over.ViewObject) == want)
    obj.Shape = plate(5)
    doc.recompute()
    doc.saveAs(os.path.join(OUT, "through.FCStd"))
    saved = not gui.Modified
    pump(60, lambda: drawn(over) == 5)
    pump(4)
    check(
        "5. link and compound have their colours as before",
        colors(child) == want and colors(over.ViewObject) == want and drawn(over) == 5,
        (colors(child), colors(over.ViewObject), drawn(over)),
    )
    check("5. and the document is as saved", saved and not gui.Modified, (saved, gui.Modified))
    child.DiffuseColor = [GREEN] + [RED] * (count - 1)
    pump(1)
    check(
        "5. a colour given to the link reaches the compound and marks the document",
        colors(over.ViewObject) == ([GREEN[:3]], {RED[:3]}, count) and gui.Modified,
        (colors(over.ViewObject), gui.Modified),
    )


def no_step(log):
    prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
    before = prefs.GetInt("TransactionLog", 2)
    prefs.SetInt("TransactionLog", log)
    try:
        doc = FreeCAD.newDocument("Steps%d" % log)
        doc.UndoMode = 1
        obj = doc.addObject("Part::Feature", "Plate")
        obj.Shape = plate(2)
        doc.recompute()
        pump(3)
        doc.openTransaction("Another height")
        obj.Shape = plate(5)
        doc.recompute()
        doc.commitTransaction()
        made = steps(doc)
        old = drawn(obj)
        pump(60, lambda: drawn(obj) == 5)
        pump(3)
        check(
            "4. the picture makes no undo step, the log %s" % ("on" if log else "off"),
            old == 2 and drawn(obj) == 5 and made[0] > 0 and steps(doc) == made,
            (old, drawn(obj), made, steps(doc), doc.UndoNames[:3]),
        )
    finally:
        prefs.SetInt("TransactionLog", before)


def run():
    path = os.path.join(OUT, "plate.FCStd")
    doc = FreeCAD.newDocument("Plate")
    gui = FreeCADGui.getDocument("Plate")
    gui.activeView().setAnimationEnabled(False)
    obj = doc.addObject("Part::Feature", "Plate")
    obj.ViewObject.Deviation = 0.05
    obj.Shape = plate(2)
    doc.recompute()
    doc.saveAs(path)
    check("setup: just saved", not gui.Modified, gui.Modified)
    check("setup: its picture is not there yet", triangles(obj) == 0, triangles(obj))
    took = pump(60, lambda: triangles(obj) > 0)
    pump(3)
    check(
        "setup: the picture has come", triangles(obj) > 0, "%d, after %s s" % (triangles(obj), took)
    )
    check("1. a new plate: the document is as saved", not gui.Modified, gui.Modified)

    count = len(obj.Shape.Faces)
    obj.ViewObject.DiffuseColor = [RED] + [GREEN] * (count - 1)
    pump(1)
    obj.Shape = plate(5)
    doc.recompute()
    doc.save()
    check("setup: saved again", not gui.Modified, gui.Modified)
    took = pump(60, lambda: drawn(obj) == 5)
    pump(3)
    check(
        "setup: the new picture has come",
        drawn(obj) == 5,
        "%s high, after %s s" % (drawn(obj), took),
    )
    check("2. the plate made anew: the document is as saved", not gui.Modified, gui.Modified)
    held = [c[:3] for c in obj.ViewObject.DiffuseColor]
    shown = [c[:3] for c in obj.ViewObject.getDrawnColors().get("Face", [])]
    check(
        "2. its faces are drawn in the colours held for them",
        shown == held and set(held) == {RED[:3], GREEN[:3]},
        (len(shown), len(held), set(held), set(shown)),
    )

    for name, value in (
        ("a face's", ("DiffuseColor", [GREEN] + [RED] * (count - 1))),
        ("an edge's", ("LineColorArray", [RED] + [GREEN] * (len(obj.Shape.Edges) - 1))),
        ("the shape's", ("ShapeColor", (0.1, 0.2, 0.9))),
    ):
        doc.save()
        pump(1)
        clean = not gui.Modified
        setattr(obj.ViewObject, *value)
        check(
            "3. %s colour set marks the document" % name,
            clean and gui.Modified,
            (clean, gui.Modified),
        )


def main():
    try:
        run()
        no_step(2)
        no_step(0)
        through_a_link()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, main)
