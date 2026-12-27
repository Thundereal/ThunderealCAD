"""A closed task panel takes away no selection gate set after it (registers 1213, 1236 c)

A gate says what may be selected. Panels set one for a pick, and take away whatever gate there is
as they are deleted, a turn of the event loop after they are closed: by then it may be another's,
of the panel opened next or of a filter command, and that one's picks took anything.

Four panels: a Draft, a pattern, a Thickness and an Extrusion of Part. Each is opened, closed, and
in the same callback a gate is set that lets vertices through only. Claims for each, some turns
later:
  - an edge is refused and a vertex taken;
  - with that gate removed the edge is taken: nothing of the closed panel's is left.
And closed with nothing set after it, an edge is taken.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
V = App.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def taken(obj, sub):
    """Whether a selection of it goes through the gate there is"""
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(obj.Document.Name, obj.Name, sub)
    got = [s for x in Gui.Selection.getSelectionEx(obj.Document.Name) for s in x.SubElementNames]
    Gui.Selection.clearSelection()
    return got == [sub]


def draft(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Block")
    made = body.newObjectAt("PartDesign::Draft", "Draft")
    made.Base = (box, ["Face1"])
    made.Angle = 5
    return made


def pattern(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    body.newObjectAt("PartDesign::AdditiveBox", "Block")
    pin = body.newObjectAt("PartDesign::AdditiveCylinder", "Pin")
    pin.Radius, pin.Height = 1, 15
    pin.Placement.Base = V(2, 2, 0)
    made = body.newObjectAt("PartDesign::LinearPattern", "LinearPattern")
    made.Originals = [pin]
    made.Direction = (body.Origin.OriginFeatures[0], [""])
    made.Length, made.Occurrences = 6, 2
    return made


def thickness(doc):
    box = doc.addObject("Part::Box", "Block")
    made = doc.addObject("Part::Thickness", "Thickness")
    made.Faces = (box, ["Face6"])
    made.Value = 1
    return made


def extrusion(doc):
    wire = doc.addObject("Part::Circle", "Circle")
    made = doc.addObject("Part::Extrusion", "Extrusion")
    made.Base = wire
    made.Dir = V(0, 0, 5)
    made.LengthFwd = 5
    return made


def steps():
    for make in (draft, pattern, thickness, extrusion):
        kind = make.__name__
        doc = App.newDocument("Gate" + kind.capitalize())
        made = make(doc)
        other = doc.addObject("Part::Box", "Other")
        other.Placement.Base = V(40, 0, 0)
        doc.recompute()
        yield 400
        check(kind + ": precondition, an edge is taken with no panel", taken(other, "Edge1"))
        for after in (True, False):
            Gui.ActiveDocument.setEdit(made)
            yield 500
            if not check(kind + ": precondition, its panel is up", bool(Gui.Control.activeDialog())):
                break
            Gui.ActiveDocument.resetEdit()
            if Gui.Control.activeDialog():
                Gui.Control.closeDialog()
            if after:
                Gui.Selection.addSelectionGate("SELECT Part::Feature SUBELEMENT Vertex")
            yield 500
            check(kind + ": precondition, its panel is gone", not Gui.Control.activeDialog())
            if after:
                check(kind + ": the gate set after it refuses an edge", not taken(other, "Edge1"))
                check(kind + ": and takes a vertex", taken(other, "Vertex1"))
                Gui.Selection.removeSelectionGate()
                check(kind + ": removed, an edge is taken", taken(other, "Edge1"))
            else:
                check(kind + ": none set after it, an edge is taken", taken(other, "Edge1"))
        App.closeDocument(doc.Name)
        yield 300


def finish():
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


running = steps()


def step():
    try:
        wait = next(running)
    except StopIteration:
        finish()
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
        finish()
        return
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(1500, step)
