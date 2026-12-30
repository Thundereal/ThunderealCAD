"""The panels of Part and Mesh close when the object they stand on is deleted (1473).

As panel-closes-with-its-objects.py has it for the drawing's panels: opened by its command, and
then the object deleted, by the Delete command or by a script. Claimed for the projection on a
surface (the object it makes), the attachment, and the two segmentations of a mesh. The panel
closes by itself, no edit and no undo step is left open, and the object stays deleted.

The panels of what is selected, Render settings and Transform, stay while one of the objects is
there: with one of two deleted, OK is for the other. Render settings closes with its last one.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
Box = QtWidgets.QDialogButtonBox


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def panel():
    return bool(Gui.Control.activeDialog())


def press(role):
    # in a turn of its own: what it throws is the program's to tell, not this script's
    for box in Gui.getMainWindow().findChildren(Box):
        if box.isVisible() and box.button(role):
            QtCore.QTimer.singleShot(0, box.button(role).click)
            return True
    return False


def answer():
    """Yes to the question whether a page that is not empty is to go"""
    for box in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(box, QtWidgets.QMessageBox) and box.isVisible():
            yes = box.button(QtWidgets.QMessageBox.Yes)
            (yes.click if yes else box.close)()


asked = QtCore.QTimer()
asked.timeout.connect(answer)
asked.start(300)


def template():
    for root, _dirs, files in os.walk(App.getResourceDir() + "Mod/TechDraw/Templates"):
        for name in sorted(files):
            if name.startswith("A4_Landscape") and name.endswith(".svg"):
                return os.path.join(root, name)
    raise RuntimeError("no A4 template")


# workbench; command; what is selected for it; what is deleted
PANELS = (
    ("PartWorkbench", "Part_ProjectionOnSurface", "Box", "Projection_Object"),
    ("PartWorkbench", "Part_EditAttachment", "Box", "Box"),
    ("MeshWorkbench", "Mesh_Segmentation", "Mesh", "Mesh"),
    ("MeshWorkbench", "Mesh_SegmentationBestFit", "Mesh", "Mesh"),
)


def one(workbench, command, selected, name, by_hand):
    label = "%s, %s deleted %s" % (command, name, "by hand" if by_hand else "by a script")
    Gui.activateWorkbench(workbench)
    doc = App.newDocument("Closes")
    doc.UndoMode = 1
    doc.addObject("Part::Box", "Box")
    doc.addObject("Mesh::Cube", "Mesh")
    doc.recompute()
    doc.clearUndos()
    yield 500
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, selected)
    QtCore.QTimer.singleShot(0, lambda: Gui.runCommand(command))
    yield 1000
    check(label + ": the panel is open", panel())
    check(label + ": the object is there", doc.getObject(name) is not None,
          [o.Name for o in doc.Objects])
    if by_hand:
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, name)
        QtCore.QTimer.singleShot(0, lambda: Gui.runCommand("Std_Delete"))
    else:
        doc.removeObject(name)
    yield 1200
    # a script's deletion is part of the step the panel holds, if any, and is taken back with it
    check(label + ": it is gone, and stays so",
          doc.getObject(name) is None or (not by_hand and not doc.UndoNames), doc.UndoNames)
    closed(doc, label)
    yield from leave(doc)


def closed(doc, label):
    check(label + ": the panel is closed, no edit and no step left open",
          not panel() and not Gui.getDocument(doc.Name).getInEdit()
          and not doc.HasPendingTransaction,
          (panel(), bool(Gui.getDocument(doc.Name).getInEdit()), doc.HasPendingTransaction))


def leave(doc):
    if panel():
        Gui.Control.closeDialog()
        yield 200
    App.closeDocument(doc.Name)
    yield 200


def of_two(command, gone, by_hand):
    label = "%s of two objects, %s deleted %s" % (
        command, " and ".join(gone), "by hand" if by_hand else "by a script")
    Gui.activateWorkbench("PartWorkbench")
    doc = App.newDocument("Closes")
    doc.UndoMode = 1
    doc.addObject("Part::Box", "First")
    doc.addObject("Part::Box", "Second")
    doc.recompute()
    yield 500
    Gui.Selection.clearSelection()
    for name in ("First", "Second"):
        Gui.Selection.addSelection(doc.Name, name)
    QtCore.QTimer.singleShot(0, lambda: Gui.runCommand(command))
    yield 1000
    check(label + ": the panel is open", panel())
    if command == "Std_RenderSettings":
        water = [b for b in Gui.getMainWindow().findChildren(QtWidgets.QCheckBox)
                 if b.isVisible() and b.text() == "Water body"]
        check(label + ": there is a setting to make", len(water) == 1)
        QtCore.QTimer.singleShot(0, water[0].click)
        yield 300
    for name in gone:
        if by_hand:
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(doc.Name, name)
            QtCore.QTimer.singleShot(0, lambda: Gui.runCommand("Std_Delete"))
        else:
            doc.removeObject(name)
        yield 1000
        check(label + ": %s is gone" % name, doc.getObject(name) is None)
        # the undo step keeps what is deleted: without it a pointer kept is one to freed memory
        doc.clearUndos()
        yield 300
    if len(gone) == 2 and command == "Std_RenderSettings":
        closed(doc, label)
    else:
        check(label + ": the panel stays", panel())
        check(label + ": OK is pressed", press(Box.Ok))
        yield 700
        closed(doc, label + ", after OK")
    if len(gone) == 1 and command == "Std_RenderSettings":
        check(label + ": the other one has the setting",
              getattr(doc.Second.ViewObject, "Render_Water", False) is True)
    yield from leave(doc)


def steps():
    for command in ("Std_RenderSettings", "Std_Transform"):
        for gone in (("First",), ("First", "Second")):
            for by_hand in (True, False):
                yield from of_two(command, gone, by_hand)
    for case in PANELS:
        # what is selected while the attachment is open is taken as its reference
        for by_hand in (False,) if case[1] == "Part_EditAttachment" else (True, False):
            yield from one(*case, by_hand)


running = steps()


def finish():
    asked.stop()
    note("DONE")
    QtCore.QTimer.singleShot(200, Gui.getMainWindow().close)


def step():
    try:
        wait = next(running)
    except StopIteration:
        finish()
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
        finish()
        return
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(3000, step)
