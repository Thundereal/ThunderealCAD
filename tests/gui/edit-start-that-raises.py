"""An edit whose start raises leaves no panel, and the user is told.

Register 1252. A setEdit() in Python that raised after it had shown its task
panel left the panel open, of an object that was not in edit; the reason was in
the Report view alone. One that says no, or nothing, may have shown a panel on
purpose: nothing is changed there.

Claims:
  - it raises with its panel shown: the panel goes, without its reject();
  - it raises before it shows one: a panel that was open before stays;
  - each time nothing is in edit, one line says that the object could not be
    opened, and the object made for the edit stays; one undo takes it back;
  - it returns False, or None, with a panel shown: the panel stays, nothing is
    said;
  - the next edit starts as any other.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SAID, REJECTED = [], []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def heard(_who, text, _level):
    SAID.append(text)


def told(label):
    return [s for s in SAID if label in s and "could not be opened for editing" in s]


class Panel:
    def __init__(self, title):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(title)

    def reject(self):
        REJECTED.append(self.form.windowTitle())
        return True


class Data:
    def __init__(self, obj):
        obj.Proxy = self

    def dumps(self):
        return None

    def loads(self, _state):
        return None


class Look:
    """How its edit starts: what it shows, then what it does"""

    def __init__(self, vobj, shows, then):
        self.shows, self.then = shows, then
        vobj.Proxy = self

    def setEdit(self, vobj, _mode=0):
        if self.shows:
            FreeCADGui.Control.showDialog(Panel(vobj.Object.Name))
        if self.then == "raise":
            raise RuntimeError("the start went wrong")
        return self.then

    def unsetEdit(self, _vobj, _mode=0):
        FreeCADGui.Control.closeDialog()
        return True

    def dumps(self):
        return None

    def loads(self, _state):
        return None


def make(doc, name, shows, then):
    """As a tool does: the object in a step, then its edit"""
    doc.openTransaction("make " + name)
    obj = doc.addObject("App::FeaturePython", name)
    Data(obj)
    Look(obj.ViewObject, shows, then)
    obj.Label = "The " + name
    doc.commitTransaction()
    del SAID[:], REJECTED[:]
    try:
        FreeCADGui.getDocument(doc.Name).setEdit(obj, 0)
    except Exception as e:
        note("INFO %s: setEdit() raised here: %s" % (name, e))
    QTest.qWait(500)
    return obj


def open_panel():
    """Title of the panel shown, None without one"""
    if not FreeCADGui.Control.activeDialog():
        return None
    titles = [w.windowTitle() for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget)
              if w.isVisible() and w.windowTitle() in ("After", "Before", "Refuses", "Nothing",
                                                       "Works", "Standing")]
    return titles[0] if titles else "?"


def in_edit(doc):
    return FreeCADGui.getDocument(doc.Name).getInEdit()


def run():
    FreeCAD.Console.AttachObserver(heard)
    try:
        doc = FreeCAD.newDocument("Raises")
        doc.UndoMode = 1
        QTest.qWait(500)

        make(doc, "After", True, "raise")
        check("raised with its panel shown: no panel is left", open_panel() is None, open_panel())
        check("its reject() was not called", REJECTED == [], REJECTED)
        check("nothing is in edit", in_edit(doc) is None)
        check("the user is told, once", len(told("The After")) == 1, told("The After"))
        check("the object stays", doc.getObject("After") is not None)
        check("one step, as it was made in", doc.UndoNames == ["make After"], doc.UndoNames)
        doc.undo()
        check("one undo takes it back", doc.getObject("After") is None and doc.UndoNames == [])

        FreeCADGui.Control.showDialog(Panel("Standing"))
        QTest.qWait(300)
        make(doc, "Before", False, "raise")
        check("raised before it showed one: a panel open before stays", open_panel() == "Standing",
              open_panel())
        check("told as well", len(told("The Before")) == 1 and in_edit(doc) is None,
              told("The Before"))
        FreeCADGui.Control.closeDialog()
        QTest.qWait(300)

        for name, answer in (("Refuses", False), ("Nothing", None)):
            make(doc, name, True, answer)
            shown = open_panel()
            check("%s with a panel shown: the panel stays" % answer, shown == name, shown)
            check("%s: nothing is said of it" % answer, told("The " + name) == [],
                  told("The " + name))
            FreeCADGui.getDocument(doc.Name).resetEdit()
            FreeCADGui.Control.closeDialog()
            QTest.qWait(300)

        obj = make(doc, "Works", True, True)
        vp = in_edit(doc)
        check("the next edit starts as any", vp is not None and vp.Object == obj
              and open_panel() == "Works", open_panel())
        FreeCADGui.getDocument(doc.Name).resetEdit()
        QTest.qWait(300)
        check("and ends", in_edit(doc) is None and open_panel() is None, open_panel())
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCAD.Console.DetachObserver(heard)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
