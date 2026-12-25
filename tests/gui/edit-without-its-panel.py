"""An edit whose task panel is closed some other way than by its buttons (register 1123).

It stayed open: the object in edit in the tree, its document's Delete refused,
and nothing on the screen to end it by.

Claims, for an annotation, a thickness, a Part Design box, a sketch and the
Transform of a box:
  - the panel closed (Gui.Control.closeDialog(), what a macro, a tool and other
    panels do): the edit is over, the change made in it is kept, and it is said
    once, naming the object;
  - the panel closed and the edit asked for again at once: in edit, with its
    panel, and nothing said;
  - OK and Cancel say nothing.
And for an assembly, whose edit opens no panel: a panel shown in its view and
closed again leaves it in edit.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SAID = []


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


def heard(_notifier, msg, _level):
    if "task panel" in msg:
        SAID.append(msg.strip())


def press(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            settle(0.8)
            return True
    return False


def annotation(doc):
    import PMI
    body = doc.addObject("PartDesign::Body", "Body")
    body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    pmi = PMI.getSet(body)
    doc.recompute()
    n = doc.addObject("PMI::Note", "Note")
    pmi.addObject(n)
    n.References = [(body.SolidBodies[0], ["Face1"])]
    n.Text = ["note"]
    return n, 0, lambda: setattr(n, "Text", ["changed"]), lambda: list(n.Text) == ["changed"]


def thickness(doc):
    b = doc.addObject("Part::Box", "Block")
    doc.recompute()
    t = doc.addObject("Part::Thickness", "Thickness")
    t.Faces = (b, ["Face6"])
    t.Value = 1
    return t, 0, lambda: setattr(t, "Value", 2), lambda: t.Value.Value == 2


def design_box(doc):
    body = doc.addObject("PartDesign::Body", "DesignBody")
    b = body.newObject("PartDesign::AdditiveBox", "DesignBox")
    return b, 0, lambda: setattr(b, "Length", 17), lambda: b.Length.Value == 17


def sketch(doc):
    import Part
    s = doc.addObject("Sketcher::SketchObject", "Sketch")
    line = Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(5, 3, 0))
    return s, 0, lambda: s.addGeometry(line), lambda: len(s.Geometry) == 1


def transform(doc):
    b = doc.addObject("Part::Box", "Moved")

    def move():
        b.Placement = FreeCAD.Placement(FreeCAD.Vector(3, 0, 0), FreeCAD.Rotation())
    return b, 1, move, lambda: abs(b.Placement.Base.x - 3) < 1e-9


def in_edit(doc):
    vp = FreeCADGui.getDocument(doc.Name).getInEdit()
    if vp is None:
        return None
    # an assembly's view provider names no object
    return vp.Object.Name if hasattr(vp, "Object") else "some"


def open_panel():
    return bool(FreeCADGui.Control.activeDialog())


def one(name, make):
    doc = FreeCAD.newDocument("Doc" + name.replace(" ", ""))
    doc.UndoMode = 1
    try:
        obj, mode, change, changed = make(doc)
        doc.recompute()
        settle(0.3)
        gdoc = FreeCADGui.getDocument(doc.Name)
        gdoc.setEdit(obj, mode)
        settle(0.6)
        if not check("%s: in edit with its panel" % name, in_edit(doc) == obj.Name and open_panel(),
                     (in_edit(doc), open_panel())):
            return
        del SAID[:]
        FreeCADGui.Control.closeDialog()
        gdoc.setEdit(obj, mode)
        settle(0.6)
        check("%s: closed and asked for again: in edit with its panel, nothing said" % name,
              in_edit(doc) == obj.Name and open_panel() and not SAID,
              (in_edit(doc), open_panel(), SAID))
        change()
        FreeCADGui.Control.closeDialog()
        settle(0.6)
        check("%s: its panel closed: the edit is over, the change kept" % name,
              in_edit(doc) is None and not open_panel() and changed(),
              (in_edit(doc), open_panel(), changed()))
        check("%s: and it is said once, by name" % name,
              len(SAID) == 1 and obj.Label in SAID[0], SAID)
        for which in (QtWidgets.QDialogButtonBox.Ok, QtWidgets.QDialogButtonBox.Cancel,
                      QtWidgets.QDialogButtonBox.Close):
            gdoc.setEdit(obj, mode)
            settle(0.6)
            del SAID[:]
            if press(which):
                check("%s: %s ends it, nothing said" % (name, which),
                      in_edit(doc) is None and not SAID, (in_edit(doc), SAID))
            gdoc.resetEdit()
            settle(0.3)
    finally:
        FreeCADGui.getDocument(doc.Name).resetEdit()
        FreeCAD.closeDocument(doc.Name)
        settle(0.3)


def without_a_panel():
    import AssemblyApp  # noqa: F401
    import AssemblyGui  # noqa: F401
    doc = FreeCAD.newDocument("Asm")
    try:
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        asm.Type = "Assembly"
        doc.recompute()
        FreeCADGui.getDocument(doc.Name).setEdit(asm)
        settle(0.6)
        if not check("an assembly: in edit, no panel", in_edit(doc) == "some"
                     and not open_panel(), (in_edit(doc), open_panel())):
            return

        class Panel:
            def __init__(self):
                self.form = QtWidgets.QLabel("a tool")

        del SAID[:]
        FreeCADGui.Control.showDialog(Panel())
        settle(0.4)
        FreeCADGui.Control.closeDialog()
        settle(0.6)
        check("an assembly: a tool's panel come and gone leaves it in edit",
              in_edit(doc) == "some" and not SAID, (in_edit(doc), SAID))
    finally:
        FreeCADGui.getDocument(doc.Name).resetEdit()
        FreeCAD.closeDocument(doc.Name)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.Console.AttachObserver(heard)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1)
        for name, make in (("annotation", annotation), ("thickness", thickness),
                           ("design box", design_box), ("sketch", sketch),
                           ("transform", transform)):
            one(name, make)
        without_a_panel()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
