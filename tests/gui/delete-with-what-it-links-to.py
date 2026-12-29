"""An object with links to a part's elements deleted, alone and with the part
(register 1399).

A removal empties the object's own links first, in the same undo step. The step
keeps a copy of the list as it was and asks that copy for its status: that read
past the end of an empty list, and the program was gone.

Claims, for a FEM material and a beam section, a Draft dimension and facebinder
and a BIM space, deleted alone and with the part, whichever of the two was
selected first:
  - Delete removes what was selected;
  - undo brings it back, the object with the links it had, and redo removes it
    again.

GT_ONLY names the kinds to run.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ONLY = [s for s in os.environ.get("GT_ONLY", "").split(",") if s]


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def say_yes():
    """Delete asks before it breaks a reference"""
    asked = QtWidgets.QApplication.activeModalWidget()
    if not isinstance(asked, QtWidgets.QMessageBox):
        return
    button = asked.button(QtWidgets.QMessageBox.Yes) or asked.button(QtWidgets.QMessageBox.Ok)
    if button:
        button.click()


def material(doc, box):
    import ObjectsFem

    obj = ObjectsFem.makeMaterialSolid(doc, "Material")
    obj.References = [(box, "Solid1")]
    return obj, "References"


def beam(doc, box):
    import ObjectsFem

    obj = ObjectsFem.makeElementGeometry1D(doc)
    obj.References = [(box, "Edge1")]
    return obj, "References"


def dimension(_doc, box):
    import Draft

    return Draft.make_linear_dimension_obj(box, 1, 2, FreeCAD.Vector(0, -5, 0)), "LinkedGeometry"


def facebinder(doc, box):
    import Draft

    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, box.Name, "Face1")
    return Draft.make_facebinder(FreeCADGui.Selection.getSelectionEx()), "Faces"


def space(_doc, box):
    import Arch

    obj = Arch.makeSpace(box)
    obj.Boundaries = [(box, "Face1")]
    return obj, "Boundaries"


def links(doc, name, prop):
    obj = doc.getObject(name)
    return obj and [(o.Name, tuple(subs)) for o, subs in getattr(obj, prop)]


def deleted(kind, make, selected):
    what = "%s, %s selected" % (kind, " and ".join(selected))
    note("INFO now " + what)
    doc = FreeCAD.newDocument("Deleted")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    obj, prop = make(doc, box)
    name = obj.Name
    doc.recompute()
    settle(0.3)
    stored = links(doc, name, prop)
    check(what + ": it links to the part", stored and stored[0][0] == "Box", stored)
    FreeCADGui.Selection.clearSelection()
    names = ["Box" if each == "part" else name for each in selected]
    for each in names:
        FreeCADGui.Selection.addSelection(doc.Name, each)
    FreeCADGui.runCommand("Std_Delete")
    settle(0.5)

    def gone():
        return not any(doc.getObject(each) for each in names)

    check(what + ": Delete removes", gone(), [o.Name for o in doc.Objects])
    doc.undo()
    settle(0.3)
    there = links(doc, name, prop)
    check(what + ": undo brings back", doc.getObject("Box") and there == stored, there)
    doc.redo()
    settle(0.3)
    check(what + ": redo removes", gone(), [o.Name for o in doc.Objects])
    FreeCAD.closeDocument(doc.Name)
    settle(0.2)


KINDS = (material, beam, dimension, facebinder, space)


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(say_yes)
    timer.start(200)
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        for make in KINDS:
            kind = make.__name__
            if ONLY and kind not in ONLY:
                continue
            for selected in (("object",), ("part", "object"), ("object", "part")):
                try:
                    deleted(kind, make, selected)
                except Exception:
                    check(kind + ": ran to its end", False, traceback.format_exc())
                    for each in list(FreeCAD.listDocuments()):
                        FreeCAD.closeDocument(each)
        check("all kinds done", True)
    except Exception:
        check("ran", False, traceback.format_exc())
    finally:
        timer.stop()
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
