"""Panels of Assembly, BIM and CAM give their observers back however they go
(register 1159).

Four panels took their observer off as OK or Cancel was pressed, one of them at
OK alone: Assembly's mass properties and Insert component, the structure panel's
"Extend Nodes" and "Connect Nodes", the dogbone dress-up. A panel also goes
without either -- the edit ended as such, a macro's closeDialog(), another
panel in its place -- and what the document or the user did next was then told
to a panel that is gone.

Claims, for each, ended by OK, Cancel, the edit's own end where it is an edit
and Control.closeDialog():
  - no observer of the panel's is left and no step of its is open;
  - no selection gate of its is left: a face can be picked;
  - "Extend Nodes" pressed twice leaves none either.

GT_ONLY names the parts to run: insert, mass, structure, dogbone.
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
WAYS = ("OK", "Cancel", "the edit's end", "closeDialog()")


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


class Observers:
    """Who is on the lists of observers, told by the two calls that change them"""

    def __init__(self):
        self.held = []
        self.watch(FreeCADGui.Selection, "addObserver", "removeObserver")
        self.watch(FreeCAD, "addDocumentObserver", "removeDocumentObserver")

    def watch(self, where, add, remove):
        really_add, really_remove = getattr(where, add), getattr(where, remove)

        def added(observer, *args):
            self.held.append(observer)
            return really_add(observer, *args)

        def removed(observer, *args):
            self.held = [o for o in self.held if o is not observer]
            return really_remove(observer, *args)

        setattr(where, add, added)
        setattr(where, remove, removed)

    def names(self):
        return [type(o).__name__ for o in self.held]


def press(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        button = box.button(which)
        if button is not None and button.isVisible():
            button.click()
            return True
    return False


def assembly():
    import UtilsAssembly

    FreeCADGui.activateWorkbench("AssemblyWorkbench")
    doc = FreeCAD.newDocument("OthersLetGo")
    settle(0.3)
    FreeCADGui.runCommand("Assembly_CreateAssembly")
    settle(0.3)
    UtilsAssembly.activeAssembly().newObject("Part::Box", "Box")
    doc.recompute()
    return doc


def insert_component():
    assembly()
    FreeCADGui.runCommand("Assembly_InsertLink")


def mass_properties():
    assembly()
    FreeCADGui.runCommand("Assembly_MassProperties")


def structure(times=1):
    import Arch

    # no welcome window
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/BIM").SetBool("FirstTime", False)
    FreeCADGui.activateWorkbench("BIMWorkbench")
    doc = FreeCAD.newDocument("OthersLetGo")
    beam = Arch.makeStructure(length=1000, width=100, height=100)
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(beam.Name)
    settle(0.3)
    for button in FreeCADGui.getMainWindow().findChildren(QtWidgets.QPushButton):
        if button.text() == "Extend Nodes" and button.isVisible():
            for _ in range(times):
                button.click()


def structure_twice():
    structure(2)


def dogbone():
    import Path.Dressup.Gui.DogboneII as DogboneGui
    import Path.Main.Gui.Job as PathJobGui
    import Path.Main.Job as PathJob
    import Path.Op.Profile as Profile

    FreeCADGui.activateWorkbench("CAMWorkbench")
    settle(0.5)
    doc = FreeCAD.newDocument("OthersLetGo")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    job = PathJob.Create("Job", [box], None)
    job.ViewObject.Proxy = PathJobGui.ViewProvider(job.ViewObject)
    base = Profile.Create("Profile", parentJob=job)
    doc.recompute()
    dress = DogboneGui.Create(base)
    doc.recompute()
    FreeCADGui.getDocument(doc.Name).setEdit(dress.Name)


# name, what opens it, whether it is an edit, its buttons
PANELS = (
    ("insert", "Insert component", insert_component, False, ("OK", "Cancel")),
    ("mass", "mass properties", mass_properties, False, ("Close",)),
    ("structure", "a structure's Extend Nodes", structure, True, ("OK", "Cancel")),
    ("structure", "Extend Nodes pressed twice", structure_twice, True, ("Cancel",)),
    ("dogbone", "a dogbone dress-up", dogbone, True, ("OK", "Cancel")),
)
BUTTONS = {
    "OK": QtWidgets.QDialogButtonBox.Ok,
    "Cancel": QtWidgets.QDialogButtonBox.Cancel,
    "Close": QtWidgets.QDialogButtonBox.Close,
}


def close_all():
    for name in list(FreeCAD.listDocuments()):
        FreeCADGui.getDocument(name).resetEdit()
        FreeCADGui.Control.closeDialog()
        FreeCAD.closeDocument(name)
    settle(0.1)


def however_they_go():
    observers = Observers()
    for part, what, opens, is_edit, buttons in PANELS:
        if ONLY and part not in ONLY:
            continue
        for way in buttons + (("the edit's end",) if is_edit else ()) + ("closeDialog()",):
            name = "%s, %s" % (what, way)
            before = list(observers.held)
            opens()
            settle(0.3)
            doc = FreeCAD.getDocument("OthersLetGo")
            # not those of the workbenches, that come as they are first used
            taken = [
                o
                for o in observers.held
                if not any(o is b for b in before)
                and type(o).__name__ not in ("_JobLoadObserver", "ifc_observer")
            ]
            if not check(
                name + ": it opens and listens", taken and FreeCADGui.Control.activeDialog()
            ):
                close_all()
                continue
            note("INFO now " + name)
            if way == "the edit's end":
                FreeCADGui.activeDocument().resetEdit()
            elif way == "closeDialog()":
                FreeCADGui.Control.closeDialog()
            else:
                check(name + ": it is pressed", press(BUTTONS[way]))
            settle(0.4)
            check(name + ": no panel is left", not FreeCADGui.Control.activeDialog())
            left = [type(o).__name__ for o in taken if any(o is h for h in observers.held)]
            check(name + ": no observer is left", not left, left)
            shapes = [o for o in doc.Objects if o.isDerivedFrom("Part::Feature")]
            if shapes:
                FreeCADGui.Selection.clearSelection()
                FreeCADGui.Selection.addSelection(shapes[0], "Face1")
                picked = len(FreeCADGui.Selection.getSelection())
                check(name + ": a face is picked", picked == 1, picked)
                FreeCADGui.Selection.clearSelection()
            if not is_edit:
                step = FreeCAD.getActiveTransaction(doc)
                check(name + ": no step is open", step is None, step)
            for observer in taken:
                if any(observer is h for h in observers.held):
                    if type(observer).__name__ in ("DocumentWatch", "InsertLinkObserver"):
                        FreeCAD.removeDocumentObserver(observer)
                    else:
                        FreeCADGui.Selection.removeObserver(observer)
            close_all()


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        however_they_go()
        check("all parts done", True)
    except Exception:
        check("ran", False, traceback.format_exc())
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
