"""A Python selection gate still set when its edit ends is let go of safely.

An edit's view selects into an instance of its own, and a gate the edit set is
on that instance. An edit that leaves it there -- its panel closed without OK or
Cancel, which is what took it off -- has the gate go with the instance as the
edit ends. That end comes from the event queue, with no Python call around it,
and the gate, a Python object, was let go of without Python's lock: SIGSEGV
(register 1176), at times for a plain gate, always for one with a __del__, which
runs then.

Claims, for an edit with a panel and a gate that nobody else holds, its panel
closed by Control.closeDialog(), by its Cancel, and the edit ended by its command:
  - the edit ends and the program goes on;
  - the gate is gone, once, and a pick is taken.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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


GONE = []


class Gate:
    def allow(self, _doc, _obj, _sub):
        return False

    def __del__(self):
        GONE.append(self.__class__.__name__)


class Panel:
    def __init__(self):
        self.form = QtWidgets.QLabel("a panel")


class Look:
    def __init__(self, vobj):
        vobj.Proxy = self

    def setEdit(self, _vobj, _mode=0):
        FreeCADGui.Control.showDialog(Panel())
        FreeCADGui.Selection.addSelectionGate(Gate())
        return True

    def dumps(self):
        return None

    def loads(self, _state):
        return None


def cancel():
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        button = box.button(QtWidgets.QDialogButtonBox.Cancel)
        if button is not None and button.isVisible():
            button.click()
            return


def reset_edit():
    FreeCADGui.runCommand("Std_ResetEdit", 0)


def run():
    try:
        for what, end in (
            ("its panel closed", FreeCADGui.Control.closeDialog),
            ("Cancel", cancel),
            ("ended by the command", reset_edit),
        ):
            doc = FreeCAD.newDocument("Gate")
            obj = doc.addObject("App::FeaturePython", "Thing")
            Look(obj.ViewObject)
            box = doc.addObject("Part::Box", "Box")
            doc.recompute()
            settle(0.2)
            gdoc = FreeCADGui.getDocument("Gate")
            for i in range(3):
                name = "an edit with a gate, %s, %d" % (what, i)
                gdoc.setEdit(obj, 0)
                settle(0.1)
                check(name + ": in edit first", gdoc.getInEdit() is not None)
                FreeCADGui.Selection.clearSelection()
                GONE.clear()
                note("INFO now " + name)
                end()
                settle(0.3)
                FreeCADGui.Control.closeDialog()
                check(name + ": the edit has ended", gdoc.getInEdit() is None)
                check(name + ": the gate is gone, once", len(GONE) == 1, len(GONE))
                FreeCADGui.Selection.addSelection(box, "Face1")
                picked = len(FreeCADGui.Selection.getSelection())
                check(name + ": a pick is taken", picked == 1, picked)
                FreeCADGui.Selection.clearSelection()
            FreeCAD.closeDocument("Gate")
        check("all done", True)
    except Exception:
        check("ran", False, traceback.format_exc())
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
