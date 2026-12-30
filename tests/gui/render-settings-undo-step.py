"""Render settings' OK is one undo step, named as the panel is (1513).

The settings went into the step before: Undo took both back. Claims, with two objects:
  - nothing is written while the panel is open, and Cancel leaves no step;
  - OK is one step, on top of the step before; Undo takes the settings from both objects and
    leaves the step before alone; Redo brings them back;
  - OK with nothing set leaves no step;
  - the step's row in the transaction panel has its name and both objects.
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


def tick(text):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QCheckBox):
        if box.isVisible() and box.text() == text:
            QtCore.QTimer.singleShot(0, box.click)
            return True
    return False


def settings(doc):
    return [[p for p in o.ViewObject.PropertiesList if p.startswith("Render_")]
            for o in (doc.First, doc.Second)]


def history():
    """the rows of the transaction panel, newest or oldest first: name -> objects"""
    for dock in Gui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        log = dock.widget()
        if log is None or log.metaObject().className() != "Gui::DockWnd::TransactionLogView":
            continue
        dock.show()
        for tree in log.findChildren(QtWidgets.QTreeView):
            model = tree.model()
            heads = [str(model.headerData(c, QtCore.Qt.Horizontal))
                     for c in range(model.columnCount())]
            if "Name" in heads and "Objects" in heads:
                name, objects = heads.index("Name"), heads.index("Objects")
                return {str(model.index(r, name).data()): str(model.index(r, objects).data())
                        for r in range(model.rowCount())}
    return {}


def opened(doc):
    Gui.Selection.clearSelection()
    for name in ("First", "Second"):
        Gui.Selection.addSelection(doc.Name, name)
    QtCore.QTimer.singleShot(0, lambda: Gui.runCommand("Std_RenderSettings"))
    yield 900
    check("the panel is open", panel())


def steps():
    Gui.activateWorkbench("PartWorkbench")
    history()  # shown from the start
    doc = App.newDocument("Steps")
    doc.UndoMode = 1
    doc.addObject("Part::Box", "First")
    doc.addObject("Part::Box", "Second")
    doc.recompute()
    doc.clearUndos()
    doc.openTransaction("Longer")
    doc.First.Length = 12
    doc.commitTransaction()
    yield 500

    yield from opened(doc)
    check("Water body is ticked", tick("Water body"))
    yield 400
    check("nothing is written while the panel is open",
          settings(doc) == [[], []] and not doc.HasPendingTransaction, settings(doc))
    check("Cancel is pressed", press(Box.Cancel))
    yield 700
    closed(doc, "Cancel")
    check("Cancel leaves no step", settings(doc) == [[], []] and doc.UndoNames == ["Longer"],
          (settings(doc), doc.UndoNames))

    yield from opened(doc)
    check("OK is pressed, with nothing set", press(Box.Ok))
    yield 700
    check("OK with nothing set leaves no step", doc.UndoNames == ["Longer"], doc.UndoNames)

    yield from opened(doc)
    check("Water body is ticked again", tick("Water body"))
    yield 400
    check("OK is pressed", press(Box.Ok))
    yield 700
    closed(doc, "OK")
    check("both objects have the setting", settings(doc) == [["Render_Water"]] * 2, settings(doc))
    check("one step, named as the panel is", doc.UndoNames == ["Render settings", "Longer"],
          doc.UndoNames)
    rows = history()
    check("the transaction panel has the step before, and its object",
          "First" in rows.get("Longer", ""), rows)
    check("the transaction panel has the step's name and both objects",
          all(o in rows.get("Render settings", "") for o in ("First", "Second")), rows)
    Gui.runCommand("Std_Undo")
    yield 500
    check("Undo takes the settings, and leaves the step before",
          settings(doc) == [[], []] and doc.First.Length.Value == 12
          and doc.UndoNames == ["Longer"], (settings(doc), str(doc.First.Length), doc.UndoNames))
    Gui.runCommand("Std_Redo")
    yield 500
    check("Redo brings them back", settings(doc) == [["Render_Water"]] * 2, settings(doc))
    yield from leave(doc)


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
