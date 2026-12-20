"""Flatten and the undo list (docs/SheetMetal.md sec 12; register 738).

Flatten only shows the sheet's flat object in place of the folded part, and
back again: visibility, which is no undo step (ruled 2026-11-04).
  - Flatten on, off and on again leaves the undo list as it was, its count
    and its names;
  - and still toggles: the flat shown and the folded part hidden, and back;
  - Undo right after a Flatten undoes the last real step, the flange, not a
    toggle.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SheetMetalFlattenUndo"
V = FreeCAD.Vector
state = {"done": False}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()


def step(doc, name, make):
    """One undo step of the given name, as a command makes it"""
    doc.openTransaction(name)
    obj = make()
    doc.recompute()
    doc.commitTransaction()
    pump()
    return obj


def run():
    try:
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        pump()
        body = step(doc, "Body", lambda: doc.addObject("PartDesign::Body", "Body"))
        FreeCADGui.activeDocument().activeView().setActiveObject("pdbody", body)

        def plate():
            sk = body.newObject("Sketcher::SketchObject", "Sketch")
            pts = [(0, 0), (40, 0), (40, 20), (0, 20)]
            for i in range(4):
                a, b = pts[i], pts[(i + 1) % 4]
                sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
            wall = body.newObject("PartDesign::SheetMetalBaseWall", "Plate")
            wall.Profile = sk
            return wall

        wall = step(doc, "Plate", plate)

        def flange():
            # the plate's far edge, on its skin
            t = wall.Rule.Thickness.Value
            for i, e in enumerate(wall.Shape.Edges):
                if all(abs(v.Point.y - 20) < 1e-7 and abs(v.Point.z - t) < 1e-7 for v in e.Vertexes):
                    if abs(e.Length - 40) < 1e-7:
                        f = body.newObject("PartDesign::SheetMetalFlange", "Flange")
                        f.Edges = (wall, ["Edge%d" % (i + 1)])
                        return f
            raise RuntimeError("no far edge on the plate's skin")

        fl = step(doc, "Flange", flange)
        solid = body.getSolidBody(fl)
        flats = [
            o
            for o in (solid.InList if solid else [])
            if o.isDerivedFrom("PartDesign::SheetMetalFlatPattern") and o.Sheet == solid
        ]
        flat = flats[0] if flats else None
        if not check("a flanged sheet, its flat object", fl.isValid() and flat is not None,
                     (fl.State, flat)):
            return
        undo = (doc.UndoCount, list(doc.UndoNames))
        check("the undo list ends with the flange", undo[1][:1] == ["Flange"], undo)

        flatten = FreeCADGui.Command.get("PartDesign_SheetMetalFlatten")
        check("Flatten is offered", flatten.isActive())
        seen = []
        for on in (1, 0, 1):
            FreeCADGui.runCommand("PartDesign_SheetMetalFlatten", on)
            pump(20)
            seen.append((on, flat.Visibility, fl.Visibility, doc.UndoCount, list(doc.UndoNames)))
        check(
            "Flatten on, off and on toggles the flat and the folded part",
            [(s[1], s[2]) for s in seen] == [(True, False), (False, True), (True, False)],
            [s[:3] for s in seen],
        )
        check(
            "and leaves the undo list as it was, its count and its names",
            all((s[3], s[4]) == undo for s in seen),
            [(s[3], s[4][:3]) for s in seen],
        )
        FreeCADGui.runCommand("Std_Undo", 0)
        pump(20)
        check(
            "Undo right after a Flatten undoes the flange",
            doc.getObject("Flange") is None
            and doc.RedoNames[:1] == ["Flange"]
            and doc.UndoNames == undo[1][1:],
            (doc.getObject("Flange") is not None, doc.RedoNames[:1], doc.UndoNames[:3]),
        )
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
