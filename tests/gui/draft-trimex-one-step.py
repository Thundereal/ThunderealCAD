# SPDX-License-Identifier: LGPL-2.1-or-later
"""Trimex cancelled leaves nothing behind; done, it is one undo step (1292).

With a face of a solid selected Trimex put a "Face" object into the document
as soon as it began, to show what it extrudes. Cancelled, the object stayed,
with a step "Trimex" in the undo list; done, the document had two steps, and
one Undo took the extrusion away and left the Face.

On a document with a box, a line and a rectangle face, each time from the
start: a face of the box, a face object and a line, cancelled and done:
  - cancelled: the objects and the undo list are what they were before;
  - done: one step more, and one Undo brings the objects back as they were.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def names(doc):
    return sorted(o.Name for o in doc.Objects)


def colour(obj):
    return tuple(round(c, 3) for c in obj.ViewObject.LineColor[:3]), obj.ViewObject.LineWidth


def make():
    import Draft
    import Part

    doc = FreeCAD.newDocument("Trimex")
    doc.UndoMode = 1
    doc.openTransaction("Objects")
    doc.addObject("Part::Box", "Box")
    Draft.make_wire([V(20, 0, 0), V(30, 0, 0)]).Label = "Edge"
    sheet = doc.addObject("Part::Feature", "Sheet")
    sheet.Shape = Part.Face(Part.makePolygon([V(0, 20, 0), V(10, 20, 0), V(10, 30, 0),
                                              V(0, 30, 0), V(0, 20, 0)]))
    doc.recompute()
    doc.commitTransaction()
    doc.saveAs(os.path.join(OUT, "Trimex.FCStd"))
    pump(0.4)
    return doc


# what is worked on, its element, where the pointer is taken to be, the
# objects one more when done
CASES = [
    ("a face of a box", "Box", "Face6", V(5, 5, 17), ["Extrusion", "Face"]),
    ("a face of its own", "Sheet", "Face1", V(5, 25, 7), ["Extrusion"]),
    ("a line", "Line", "Edge1", V(36, 0, 0), []),
]


def begin(doc, name, element):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, name, element)
    FreeCADGui.runCommand("Draft_Trimex", 0)
    pump(0.5)
    tool = getattr(FreeCAD, "activeDraftCommand", None)
    return tool if type(tool).__name__ == "Trimex" else None


def one(what, name, element, point, more):
    doc = make()
    before, steps = names(doc), doc.UndoNames
    looks = colour(doc.getObject(name))
    length = doc.getObject(name).Shape.Length
    check(what + ": before it, the document is saved",
          not FreeCADGui.getDocument(doc.Name).Modified)
    tool = begin(doc, name, element)
    if not check(what + ": the tool runs", tool is not None):
        return
    check(what + ": running, no object is added", names(doc) == before, names(doc))
    tool.finish()
    pump(0.6)
    check(what + ", cancelled: the objects are those before", names(doc) == before, names(doc))
    check(what + ", cancelled: no step is added", doc.UndoNames == steps, doc.UndoNames)
    check(what + ", cancelled: the document is still saved",
          not FreeCADGui.getDocument(doc.Name).Modified)
    check(what + ", cancelled: it looks as before", colour(doc.getObject(name)) == looks,
          (looks, colour(doc.getObject(name))))
    tool = begin(doc, name, element)
    if not check(what + ": the tool runs again", tool is not None):
        return
    tool.point = point
    tool.snapped = None
    tool.trimObject()   # as a click in the view does
    tool.finish()
    pump(0.6)
    want = sorted(before + more)
    check(what + ", done: %s" % (" and ".join(more) + " are added" if more
                                 else "the line is longer, no object is added"),
          names(doc) == want
          and (bool(more) or abs(doc.getObject(name).Shape.Length - 16.0) < 1e-6),
          (names(doc), doc.getObject(name).Shape.Length))
    check(what + ", done: one step is added", len(doc.UndoNames) == len(steps) + 1,
          doc.UndoNames)
    if more:
        solid = doc.getObject("Extrusion")
        check(what + ", done: the extrusion is a solid, 7 high",
              solid is not None and len(solid.Shape.Solids) == 1
              and abs(solid.Shape.BoundBox.ZLength - 7.0) < 1e-6,
              solid and solid.Shape.BoundBox)
    doc.undo()
    pump(0.4)
    check(what + ", one Undo: the objects are those before", names(doc) == before, names(doc))
    check(what + ", one Undo: as long and as visible as before",
          abs(doc.getObject(name).Shape.Length - length) < 1e-6
          and doc.getObject(name).ViewObject.Visibility
          and colour(doc.getObject(name)) == looks,
          (doc.getObject(name).Shape.Length, doc.getObject(name).ViewObject.Visibility,
           colour(doc.getObject(name))))
    doc.redo()
    pump(0.4)
    check(what + ", one Redo: done again", names(doc) == want, names(doc))


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Draft").SetBool(
            "ContinueMode", False)
        FreeCADGui.activateWorkbench("DraftWorkbench")
        pump(1.0)
        for case in CASES:
            try:
                one(*case)
            except Exception:
                check(case[0] + ": runs", False, repr(traceback.format_exc()))
            for name in list(FreeCAD.listDocuments()):
                FreeCAD.closeDocument(name)
            pump(0.3)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
