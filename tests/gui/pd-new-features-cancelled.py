"""New PartDesign features cancelled one after the other.

Cancel of a feature that was just made takes the feature away with its edit.
Claims, in each round: each command opens its feature's panel; Cancel by its button
ends the edit, takes the feature away and leaves the body's tip as it was; and the
feature made after the cancelled ones is made by OK and valid.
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
Box = QtWidgets.QDialogButtonBox


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def press(which):
    for box in FreeCADGui.getMainWindow().findChildren(Box):
        b = box.button(which)
        if b is not None and b.isVisible() and b.isEnabled():
            b.click()
            settle(0.8)
            return True
    return False


def begin(doc, command, picks):
    FreeCADGui.Selection.clearSelection()
    for obj, sub in picks:
        FreeCADGui.Selection.addSelection(doc.Name, "Body", obj.Name + "." + sub)
    settle(0.2)
    before = {o.Name for o in doc.Objects}
    FreeCADGui.runCommand(command, 0)
    settle(1.2)
    return [o for o in doc.Objects if o.Name not in before]


def cancelled(tag, doc, body, command, picks):
    tip, count = body.Tip.Name, len(doc.Objects)
    made = begin(doc, command, picks)
    names = [o.Name for o in made]
    opened = FreeCADGui.getDocument(doc.Name).getInEdit() is not None
    check("%s: opens its panel" % tag, names and opened, (names, opened))
    del made
    pressed = press(Box.Cancel)
    check("%s: Cancel ends it and leaves nothing" % tag,
          pressed and FreeCADGui.getDocument(doc.Name).getInEdit() is None
          and len(doc.Objects) == count and body.Tip.Name == tip,
          (pressed, count, [o.Name for o in doc.Objects], body.Tip.Name))


def run():
    try:
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1.5)
        doc = FreeCAD.newDocument("Cancelled")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = box.Height = 20
        sk = body.newObject("Sketcher::SketchObject", "Sketch")
        sk.Support = (box, ["Face6"])
        sk.MapMode = "FlatFace"
        sk.addGeometry(Part.Circle(FreeCAD.Vector(8, 8, 0), FreeCAD.Vector(0, 0, 1), 3))
        doc.recompute()
        FreeCADGui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle(1)
        s, edge = [(sk, "")], [(box, "Edge1")]
        for n in range(4):
            tag = "round %d, " % (n + 1)
            cancelled(tag + "Pad", doc, body, "PartDesign_Pad", s)
            cancelled(tag + "Pocket", doc, body, "PartDesign_Pocket", s)
            if n % 2:
                cancelled(tag + "Revolution", doc, body, "PartDesign_Revolution", s)
                cancelled(tag + "Hole", doc, body, "PartDesign_Hole", s)
                cancelled(tag + "Fillet", doc, body, "PartDesign_Fillet", edge)
                cancelled(tag + "Fillet again", doc, body, "PartDesign_Fillet", edge)
            made = begin(doc, "PartDesign_Fillet", edge)
            name = made[0].Name if made else None
            del made
            ok = press(Box.Ok)
            f = doc.getObject(name) if name else None
            check(tag + "Fillet by OK is made and valid", ok and f is not None and f.isValid()
                  and body.Tip.Name == name, (ok, name, f and f.State, body.Tip.Name))
            if f is not None:
                FreeCADGui.getDocument(doc.Name).setEdit(f, 0)
                settle(0.8)
                check(tag + "an edit of what stands is cancelled", press(Box.Cancel)
                      and doc.getObject(name) is not None)
                doc.undo()
                settle(0.5)
                if doc.getObject(name) is not None:
                    doc.removeObject(name)
                    body.Tip = box
                    doc.recompute()
                settle(0.3)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCADGui.getDocument(name).resetEdit()
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
