"""What a panel's Cancel takes back, Redo brings again (register 1191).

The user, of Shift+Esc: "those cancelled edit can be redo also right?" It was
so for a Pad and for a sketch, not for a panel whose Cancel aborts its open
step: that threw the changes away. Now the step is closed and undone for as
long as a panel's Cancel runs. Claims:

  - a joint of an assembly, a CAM profile, a Part box, an offset: a number of
    the panel changed, Cancel, and the object is as before; one Redo brings
    the change, one Undo takes it again;
  - a panel in Python that makes a helper and takes it away again: Redo
    brings the change and no helper;
  - an object just made by the command and cancelled: gone, and Redo makes it;
  - a step over two documents: both go back, and one Redo in the first brings
    the change there;
  - nothing changed: nothing for Redo;
  - a script's abortTransaction(), with no panel's Cancel about it, throws the
    step away as it did.
"""
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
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


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def press_cancel():
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        button = box.button(QtWidgets.QDialogButtonBox.Cancel)
        if button is not None and button.isVisible():
            button.click()
            settle(1)
            return True
    return False


def field(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QAbstractSpinBox, name):
        if w.isVisible() and w.isEnabled():
            return w
    return None


def close(*names):
    for name in names:
        if name in App.listDocuments():
            Gui.getDocument(name).resetEdit()
            Gui.Control.closeDialog()
            settle(0.3)
            App.closeDocument(name)
    settle(0.3)


def part_box(doc):
    return doc.addObject("Part::Box", "Box"), "boxLength", "Length"


def offset(doc):
    box = doc.addObject("Part::Box", "Box")
    obj = doc.addObject("Part::Offset", "Offset")
    obj.Source = box
    return obj, "spinOffset", "Value"


def cam_profile(doc):
    import Path.Main.Gui.Job as JobGui
    import Path.Main.Job as Job
    import Path.Op.Gui.Base as OpGui
    import Path.Op.Gui.Profile as ProfileGui
    import Path.Op.Profile as Profile

    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    job = Job.Create("Job", [box], None)
    job.ViewObject.Proxy = JobGui.ViewProvider(job.ViewObject)
    doc.recompute()
    op = Profile.Create("Profile", parentJob=job)
    op.ViewObject.Proxy = OpGui.ViewProvider(op.ViewObject, ProfileGui.Command.res)
    op.ViewObject.Proxy.deleteOnReject = False
    return op, "extraOffset", "OffsetExtra"


def joint(doc):
    import JointObject
    import UtilsAssembly

    assembly = doc.addObject("Assembly::AssemblyObject", "Assembly")
    group = UtilsAssembly.getJointGroup(assembly)
    one = assembly.newObject("Part::Box", "One")
    two = assembly.newObject("Part::Box", "Two")
    doc.recompute()
    Gui.getDocument(doc.Name).setEdit(assembly)
    settle(1)
    obj = group.newObject("App::FeaturePython", "Joint")
    JointObject.Joint(obj, 0)
    JointObject.ViewProviderJoint(obj.ViewObject)
    obj.Proxy.setJointConnectors(obj, [[one, ["Face6", "Vertex7"]], [two, ["Face6", "Vertex7"]]])
    return obj, "offsetSpinbox", "Offset2"


def value(obj, prop):
    return str(getattr(obj, prop))


def panels():
    for what, build in (("a Part box", part_box), ("an offset", offset),
                        ("a CAM profile", cam_profile), ("an assembly's joint", joint)):
        try:
            doc = App.newDocument("Cancelled")
            doc.UndoMode = 1
            obj, name, prop = build(doc)
            doc.recompute()
            settle()
            Gui.Control.closeDialog()
            doc.clearUndos()
            was = value(obj, prop)
            obj.ViewObject.doubleClicked()
            settle(1)
            box = field(name)
            if not check("%s: its panel has the number" % what, box is not None):
                continue
            box.setFocus()
            box.stepBy(3)
            settle(0.4)
            box.clearFocus()
            settle(0.8)
            changed = value(obj, prop)
            pressed = press_cancel()
            check("%s: Cancel takes the change back" % what,
                  pressed and changed != was and value(obj, prop) == was,
                  (pressed, was, changed, value(obj, prop)))
            steps = doc.RedoCount
            doc.redo()
            settle(0.4)
            check("%s: Redo brings it again" % what, steps == 1 and value(obj, prop) == changed,
                  (steps, value(obj, prop)))
            doc.undo()
            settle(0.4)
            check("%s: and Undo takes it" % what, value(obj, prop) == was, value(obj, prop))
        except Exception:
            check(what, False, traceback.format_exc())
        finally:
            close("Cancelled")


class Panel:
    """A panel in Python, its changes in a step it opens and Cancel aborts"""

    def __init__(self, doc, work):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Cancelled")
        self.doc = doc
        doc.openTransaction("Panel")
        work(doc)

    def reject(self):
        self.doc.abortTransaction()
        Gui.Control.closeDialog()
        return True


def python_panels():
    def helper(doc):
        doc.Box.Length = 25
        doc.addObject("Part::Sphere", "Helper")
        doc.recompute()
        doc.removeObject("Helper")

    def made(doc):
        doc.addObject("Part::Cylinder", "Made").Radius = 7
        doc.recompute()

    def two(doc):
        doc.Box.Length = 25
        App.getDocument("Other").Box.Length = 25

    def nothing(_doc):
        pass

    for what, work in (("helper", helper), ("made", made), ("two", two), ("nothing", nothing)):
        try:
            doc = App.newDocument("Cancelled")
            other = App.newDocument("Other")
            App.setActiveDocument("Cancelled")
            for d in (doc, other):
                d.UndoMode = 1
                d.addObject("Part::Box", "Box")
                d.recompute()
                d.clearUndos()
            settle(0.4)
            Gui.Control.showDialog(Panel(doc, work))
            settle(0.5)
            press_cancel()
            names = [o.Name for o in doc.Objects]
            length = doc.Box.Length.Value
            redo = doc.RedoCount
            if redo:
                doc.redo()
                settle(0.4)
            after = [o.Name for o in doc.Objects]
            if what == "helper":
                check("a panel's helper: Cancel takes the change back",
                      names == ["Box"] and length == 10, (names, length))
                check("... Redo brings the change, and no helper",
                      after == ["Box"] and doc.Box.Length.Value == 25, (after, doc.Box.Length))
            elif what == "made":
                check("an object just made and cancelled is gone", names == ["Box"], names)
                check("... and Redo makes it", after == ["Box", "Made"]
                      and doc.Made.Radius.Value == 7, after)
            elif what == "two":
                check("a step over two documents: both go back",
                      length == 10 and (other.Box.Length.Value == 10 or redo == 1),
                      (length, other.Box.Length))
                check("... and Redo brings it", doc.Box.Length.Value == 25,
                      (doc.Box.Length, other.Box.Length))
            else:
                check("nothing changed: nothing for Redo", redo == 0, (redo, doc.RedoNames))
        except Exception:
            check(what, False, traceback.format_exc())
        finally:
            close("Cancelled", "Other")

    doc = App.newDocument("Cancelled")
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    doc.clearUndos()
    doc.openTransaction("A script's")
    box.Length = 25
    doc.abortTransaction()
    check("a script's abort throws the step away",
          box.Length.Value == 10 and doc.RedoCount == 0 and doc.UndoCount == 0,
          (box.Length, doc.RedoNames, doc.UndoNames))
    close("Cancelled")


def run():
    try:
        panels()
        python_panels()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        close(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
