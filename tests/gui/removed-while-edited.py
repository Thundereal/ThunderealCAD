"""An object a script removes while it is edited (register 1383).

removeObject() on it waits, as the edit stands on the object. It waited past the
edit too: an object kept with OK went without a word at the next recompute,
whatever that one was for.

Claims, of a sketch, a PartDesign Pad, a FEM constraint, a Surface filling and a script's own
object:
  - while it is edited it stays, also through a recompute, and one line in the
    report names it, however often it is asked for;
  - it goes as the edit ends, after OK as after Cancel;
  - that is an undo step of its own: undo brings the object back with what OK
    gave it, and redo takes it again;
And:
  - another edit starting ends the first: gone once, the other goes on;
  - with a step opened right after the edit, it goes when that is committed, and
    not with that step; removed in that step, or its document closed, while it
    waits: nothing more happens to it;
  - the document closed, the object's making undone meanwhile: no crash, and an
    object made later stays.

GT_ONLY names the scenarios to run.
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
SAYS = "is being edited. It is removed when the edit ends."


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


class Report:
    """The lines of the report that tell of a removal put off"""

    def __init__(self):
        # Every line shown: it holds a repeat of an earlier one back
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/OutputWindow").SetInt(
            "DuplicateWindow", 0
        )
        self.view = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")

    def start(self):
        self.view.clear()

    def said(self):
        settle(0.1)
        return [line for line in self.view.toPlainText().splitlines() if SAYS in line]


class Data:
    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, _obj):
        pass

    def dumps(self):
        return None

    def loads(self, _state):
        return None


class Look:
    def __init__(self, vobj):
        vobj.Proxy = self

    def doubleClicked(self, vobj):
        return vobj.Document.setEdit(vobj.Object.Name)

    def setEdit(self, _vobj, _mode=0):
        return True

    def unsetEdit(self, _vobj, _mode=0):
        return True

    def dumps(self):
        return None

    def loads(self, _state):
        return None


def in_edit(doc):
    vp = FreeCADGui.getDocument(doc.Name).getInEdit()
    return vp.Object.Name if vp else None


def new_document():
    doc = FreeCAD.newDocument("Removed")
    doc.UndoMode = 1
    return doc


def close():
    if "Removed" in FreeCAD.listDocuments():
        FreeCADGui.getDocument("Removed").resetEdit()
        FreeCAD.closeDocument("Removed")
    settle(0.3)


def edit(doc, obj):
    """As a double click on its row does"""
    FreeCADGui.getDocument(doc.Name).ActiveView  # the edit's view
    obj.ViewObject.doubleClicked()
    settle(0.5)


def press(which):
    """The panel's button, or the edit's end where the panel has none"""
    role = getattr(QtWidgets.QDialogButtonBox, which)
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        button = box.button(role)
        if button is not None and button.isVisible():
            button.click()
            settle(0.6)
            return
    FreeCADGui.ActiveDocument.resetEdit()
    settle(0.6)


def own_object(doc, name="Thing"):
    obj = doc.addObject("App::FeaturePython", name)
    Data(obj)
    Look(obj.ViewObject)
    return obj


def make_own(doc):
    return own_object(doc)


def make_sketch(doc):
    import Part

    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(9, 4, 0)))
    return sketch


def make_pad(doc):
    import Part

    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Outline")
    sketch.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 5))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10
    return pad


def make_constraint(doc):
    import ObjectsFem

    box = doc.addObject("Part::Box", "Block")
    analysis = ObjectsFem.makeAnalysis(doc, "Analysis")
    fixed = ObjectsFem.makeConstraintFixed(doc, "Fixed")
    analysis.addObject(fixed)
    fixed.References = [(box, "Face1")]
    return fixed


def make_surface(doc):
    import Surface  # noqa: F401

    box = doc.addObject("Part::Box", "Block")
    filling = doc.addObject("Surface::Filling", "Filling")
    doc.recompute()
    filling.BoundaryEdges = [(box, "Edge%d" % i) for i in range(1, 5)]
    return filling


def with_steps(make):
    doc = new_document()
    doc.openTransaction("make")
    name = make(doc).Name
    doc.commitTransaction()
    doc.recompute()
    settle(0.3)
    return doc, name


def ways(make):
    kind = make.__name__[5:]
    for button in ("Ok", "Cancel"):
        doc, name = with_steps(make)
        said = "%s, %s: " % (kind, button)
        edit(doc, doc.getObject(name))
        if not check(said + "in edit first", in_edit(doc) == name, in_edit(doc)):
            close()
            continue
        REPORT.start()
        doc.removeObject(name)
        doc.removeObject(name)
        doc.recompute()
        settle(0.3)
        check(
            said + "it stays while it is edited",
            doc.getObject(name) is not None and in_edit(doc) == name,
            in_edit(doc),
        )
        lines = REPORT.said()
        check(
            said + "one line names it",
            len(lines) == 1 and doc.getObject(name).Label in lines[0],
            lines,
        )
        press(button)
        check(
            said + "it goes as the edit ends",
            doc.getObject(name) is None and in_edit(doc) is None,
            (doc.getObject(name) is not None, in_edit(doc)),
        )
        steps = list(doc.UndoNames)
        check(said + "by a step of its own", steps[:1] == ["Delete"], steps)
        doc.undo()
        settle(0.3)
        check(
            said + "undo brings it back, and nothing else with it",
            doc.getObject(name) is not None and list(doc.UndoNames) == steps[1:],
            list(doc.UndoNames),
        )
        doc.recompute()
        settle(0.3)
        check(said + "it stays then", doc.getObject(name) is not None)
        doc.redo()
        settle(0.3)
        check(said + "redo takes it again", doc.getObject(name) is None)
        close()


def another_edit():
    doc = new_document()
    own_object(doc, "First")
    own_object(doc, "Second")
    doc.recompute()
    edit(doc, doc.First)
    doc.removeObject("First")
    edit(doc, doc.Second)
    check(
        "another edit starts: the first is gone, the other goes on",
        doc.getObject("First") is None and in_edit(doc) == "Second",
        (doc.getObject("First") is not None, in_edit(doc)),
    )
    names = list(doc.UndoNames)
    check("another edit starts: removed once", names.count("Delete") == 1, names)
    close()


def step_open():
    doc, name = with_steps(make_own)
    edit(doc, doc.getObject(name))
    doc.removeObject(name)
    # The edit's end closes a step open then: this one is opened right after
    FreeCADGui.ActiveDocument.resetEdit()
    doc.openTransaction("work")
    doc.addObject("App::FeaturePython", "Other")
    settle(0.6)
    check("a step open: it waits for that", doc.getObject(name) is not None)
    doc.commitTransaction()
    settle(0.8)
    names = list(doc.UndoNames)
    check(
        "a step open: it goes after that, by its own step",
        doc.getObject(name) is None and names[:2] == ["Delete", "work"],
        names,
    )
    close()


def other_ways():
    """It waits for a step, and goes with that by a removal in it"""
    doc, name = with_steps(make_own)
    edit(doc, doc.getObject(name))
    doc.removeObject(name)
    FreeCADGui.ActiveDocument.resetEdit()
    doc.openTransaction("work")
    doc.addObject("App::FeaturePython", "Other")
    settle(0.6)
    doc.removeObject(name)
    check("removed in the step: it is gone at once", doc.getObject(name) is None)
    doc.commitTransaction()
    settle(0.8)
    names = list(doc.UndoNames)
    check("removed in the step: no removal besides", names == ["work", "make"], names)
    doc.undo()
    settle(0.8)
    check(
        "removed in the step: undo brings it back, and it stays",
        doc.getObject(name) is not None and list(doc.UndoNames) == ["make"],
        list(doc.UndoNames),
    )
    close()
    # and the document closed with the step open
    doc, name = with_steps(make_own)
    edit(doc, doc.getObject(name))
    doc.removeObject(name)
    FreeCADGui.ActiveDocument.resetEdit()
    doc.openTransaction("work")
    doc.addObject("App::FeaturePython", "Other")
    settle(0.6)
    check("closed as it waits: it waits", doc.getObject(name) is not None)
    FreeCAD.closeDocument(doc.Name)
    settle(0.8)
    check("closed as it waits: the program goes on", not FreeCAD.listDocuments())


def closed():
    doc, name = with_steps(make_own)
    edit(doc, doc.getObject(name))
    doc.removeObject(name)
    FreeCAD.closeDocument(doc.Name)
    settle(0.6)
    check("the document closed: the program goes on", not FreeCAD.listDocuments())
    # and closed between the edit's end and the removal
    doc, name = with_steps(make_own)
    edit(doc, doc.getObject(name))
    doc.removeObject(name)
    FreeCADGui.ActiveDocument.resetEdit()
    FreeCAD.closeDocument(doc.Name)
    settle(0.6)
    check("the document closed after the edit: it goes on too", not FreeCAD.listDocuments())


def making_undone():
    doc, name = with_steps(make_own)
    edit(doc, doc.getObject(name))
    doc.removeObject(name)
    doc.undo()
    settle(0.6)
    check(
        "its making undone: it is gone, nothing is in edit",
        doc.getObject(name) is None and in_edit(doc) is None,
        in_edit(doc),
    )
    check("its making undone: no removal besides", "Delete" not in doc.UndoNames, doc.UndoNames)
    # Under a name of its own where the undone one still holds that
    name = own_object(doc, name).Name
    edit(doc, doc.getObject(name))
    FreeCADGui.ActiveDocument.resetEdit()
    settle(0.5)
    doc.recompute()
    settle(0.3)
    check("its making undone: one made later stays", doc.getObject(name) is not None)
    close()


SCENARIOS = (
    ("own", lambda: ways(make_own)),
    ("sketch", lambda: ways(make_sketch)),
    ("pad", lambda: ways(make_pad)),
    ("fem", lambda: ways(make_constraint)),
    ("surface", lambda: ways(make_surface)),
    ("another", another_edit),
    ("step", step_open),
    ("other", other_ways),
    ("closed", closed),
    ("undone", making_undone),
)
REPORT = None


def run():
    global REPORT
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        REPORT = Report()
        for name, scenario in SCENARIOS:
            if ONLY and name not in ONLY:
                continue
            note("INFO now " + name)
            try:
                scenario()
            except Exception:
                check(name + ": ran to its end", False, traceback.format_exc())
                for each in list(FreeCAD.listDocuments()):
                    FreeCAD.closeDocument(each)
        check("all scenarios done", True)
    except Exception:
        check("ran", False, traceback.format_exc())
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
