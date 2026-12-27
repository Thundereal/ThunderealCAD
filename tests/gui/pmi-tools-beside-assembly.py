"""An annotation made while an assembly is in edit gives the assembly its edit back
(register 1254)

An assembly in edit has no panel of its own, so the PMI tools are on beside it, and a new
annotation opens in edit: that interrupts the assembly's. In an assembly in edit, a
cylinder's face selected, for a dimension and for a datum:

  - the tool makes it, and its panel comes up;
  - OK: it is there, and the assembly is in edit again;
  - Cancel: nothing is made, no undo step, and the assembly is in edit again;
  - nothing is reported as an error.

  scripts/gui-test.sh tests/gui/pmi-tools-beside-assembly.py /tmp/pmi-tools-assembly
"""
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
state = {"done": False}
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def in_edit():
    vp = Gui.ActiveDocument.getInEdit()
    if vp is None:
        return None
    # an assembly's view provider does not say its object
    return next((o.Name for o in App.ActiveDocument.Objects if o.ViewObject == vp), "?")


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(which) is not None:
            box.button(which).click()
            return True
    return False


def steps():
    """One claim after the other, each in a turn of the event loop of its own"""
    main = Gui.getMainWindow()
    main.showNormal()
    main.resize(1280, 800)
    Gui.activateWorkbench("AssemblyWorkbench")
    import UtilsAssembly

    doc = App.newDocument("Beside")
    yield 0.5
    Gui.runCommand("Assembly_CreateAssembly")
    yield 0.5
    asm = UtilsAssembly.activeAssembly()
    cyl = asm.newObject("Part::Cylinder", "Cyl")
    other = asm.newObject("Part::Cylinder", "Other")
    other.Placement.Base = App.Vector(30, 0, 0)
    doc.recompute()
    Gui.SendMsgToActiveView("ViewFit")
    yield 0.5
    if not check("precondition, the assembly is in edit", in_edit() == asm.Name, in_edit()):
        return
    Gui.activateWorkbench("PMIWorkbench")
    yield 0.5
    check("another workbench chosen, it still is", in_edit() == asm.Name, in_edit())
    reported.clear()
    for command, kind, face in (("PMI_Dimension", "PMI::Dimension", "Face1"),
                                ("PMI_Datum", "PMI::Datum", "Face3")):
        for which, name in ((QtWidgets.QDialogButtonBox.Ok, "OK"),
                            (QtWidgets.QDialogButtonBox.Cancel, "Cancel")):
            had, undos = {o.Name for o in doc.Objects}, doc.UndoCount
            said = "%s, %s" % (command, name)

            def made():
                return [o for o in doc.Objects if o.Name not in had and o.TypeId == kind]

            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(doc.Name, asm.Name, "Cyl." + face)
            yield 0.5
            action = Gui.Command.get(command).getAction()[0]
            if not check("%s: the tool is on" % said, action.isEnabled()):
                continue
            action.trigger()
            yield 1.0
            check("%s: it makes one, in edit with its panel" % said,
                  len(made()) == 1 and in_edit() == made()[0].Name
                  and Gui.Control.activeDialog(), (made(), in_edit()))
            if not check("%s: its button is there" % said, press(which)):
                return
            yield 1.0
            if name == "OK":
                check("%s: it is there, one undo step" % said,
                      len(made()) == 1 and doc.UndoCount == undos + 1, (made(), doc.UndoNames))
            else:
                check("%s: nothing is made, and no undo step" % said,
                      {o.Name for o in doc.Objects} == had and doc.UndoCount == undos,
                      ({o.Name for o in doc.Objects} - had, undos, doc.UndoNames))
            check("%s: the panel is gone" % said, not Gui.Control.activeDialog())
            check("%s: the assembly is in edit again" % said, in_edit() == asm.Name, in_edit())
            if in_edit() != asm.Name:
                Gui.ActiveDocument.setEdit(asm)
                yield 0.5
    check("nothing was reported as an error", not reported, reported[:3])


def finish():
    if state["done"]:
        return
    state["done"] = True
    App.Console.DetachObserver(observe)
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def step():
    try:
        QtCore.QTimer.singleShot(int(1000 * next(claims)), step)
    except StopIteration:
        finish()
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
        finish()


def close_modals():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        note("FAIL a modal dialog came up | " + str(getattr(w, "text", lambda: "")()))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
App.Console.AttachObserver(observe)
claims = steps()
QtCore.QTimer.singleShot(1500, step)
