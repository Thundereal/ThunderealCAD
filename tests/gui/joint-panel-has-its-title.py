"""The panel of an assembly joint has a title (register 1432).

Its title bar held an icon and nothing beside it: the panel's form was put in
another widget, for the panel of a new part to add to, and the title stayed
with the form inside. Now it is the name of the command the panel was opened
by. Claims, each by the text the title bar shows:
  - a joint made by its command: "Fixed Joint", "Slider Joint", "Rack and
    Pinion Joint" -- the command's own text, whatever it is;
  - one that is there, opened again: "Edit Joint";
  - a new part put in the assembly: "New Part".
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return good


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def titles():
    """The texts of the title bars in sight"""
    return [
        b.text()
        for b in Gui.getMainWindow().findChildren(QtWidgets.QToolButton)
        if b.isVisible() and b.text() and b.metaObject().className() == "QSint::ActionLabel"
    ]


def shows(what, title):
    settle(1)
    check("%s: a panel is open" % what, Gui.Control.activeDialog())
    seen = titles()
    check('%s: its title is "%s"' % (what, title), title in seen, seen)
    Gui.Control.closeDialog()
    settle(0.5)


def run():
    try:
        Gui.activateWorkbench("AssemblyWorkbench")
        doc = App.newDocument("JointTitle")
        assembly = doc.addObject("Assembly::AssemblyObject", "Assembly")
        for name, x in (("A", 0), ("B", 30)):
            assembly.newObject("Part::Box", name).Placement.Base.x = x
        doc.recompute()
        Gui.ActiveDocument.setEdit(assembly)
        settle(1)
        for kind in ("Fixed", "Slider", "RackPinion"):
            name = "Assembly_CreateJoint" + kind
            text = Gui.Command.get(name).getInfo()["menuText"].replace("&", "")
            check("control: %s has a text" % name, text.endswith("Joint"), text)
            Gui.runCommand(name)
            shows(kind, text)
        import JointObject
        import UtilsAssembly

        joint = UtilsAssembly.getJointGroup(assembly).newObject("App::FeaturePython", "Joint")
        JointObject.Joint(joint, 0)
        JointObject.ViewProviderJoint(joint.ViewObject)
        settle(0.5)
        Gui.Control.showDialog(JointObject.TaskAssemblyCreateJoint(0, joint))
        shows("a joint that is there", "Edit Joint")
        # its command takes a saved document only, and asks for that in a box
        doc.saveAs(os.path.join(os.environ["GT_OUT"], "JointTitle.FCStd"))
        Gui.runCommand("Assembly_InsertNewPart")
        shows("a new part", "New Part")
    except Exception:
        note("ABORT " + traceback.format_exc())
    finally:
        # closing the window with one changed asks whether to save it
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
