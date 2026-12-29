"""An object's label goes into the commands made of it whole.

A label is any text, a file's too, and a new object's is made of it by a
command. With a quote, a double quote, a backslash or a line's end in it the
command was another than meant, or none (register 1354):

  - a shell made a solid, a shape reversed, a shape meshed: the new object is
    named after it;
  - an object dragged on the tree to make a link of it: the same.

  scripts/gui-test.sh tests/gui/labels-whole-in-commands.py /tmp/labels
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
App.ParamGet("User parameter:BaseApp/Preferences/Macro").SetBool("ScriptToPyConsole", True)
Qt = QtCore.Qt
TEXTS = {
    "a quote": "Bob's plate",
    "a double quote": 'the 3" plate',
    "a backslash at its end": "plate\\",
    "a new line": "plate\nof two lines",
}
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "SyntaxError" in msg:
        reported.append(msg.strip()[-160:])


def settle(ms=250):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms or Gui.isBuildingVisuals():
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def boxes_away():
    """A message box a failed command puts up is closed, and told"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        reported.append("a box: " + (box.text() if hasattr(box, "text") else box.windowTitle()))
        box.close()


def okay():
    """OK of the open panel; whether there was one"""
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        ok = box.button(QtWidgets.QDialogButtonBox.Ok)
        if box.isVisible() and ok is not None:
            # as an event of its own, as a user's: what it raises ends there
            QtCore.QMetaObject.invokeMethod(ok, "click", Qt.QueuedConnection)
            settle()
            return True
    return False


def shut():
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
    if Gui.ActiveDocument:
        Gui.ActiveDocument.resetEdit()
    settle()


def labels():
    for label in ("Plate one", "Bob's shell", 'a 3" shell', "shell\\", "two\nlines"):
        doc = App.newDocument("Labels")
        shell = doc.addObject("Part::Feature", "Shell")
        shell.Shape = Part.makeBox(10, 10, 10).Shells[0]
        shell.Label = label
        doc.recompute()
        for workbench, command, panel, suffix in (
                ("PartWorkbench", "Part_MakeSolid", False, " (Solid)"),
                ("PartWorkbench", "Part_ReverseShape", False, " (Rev)"),
                ("MeshWorkbench", "MeshPart_Mesher", True, " (Meshed)")):
            Gui.activateWorkbench(workbench)
            settle()
            before = set(doc.Objects)
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(doc.Name, shell.Name)
            settle()
            reported.clear()
            Gui.runCommand(command)
            settle()
            if panel:
                okay()
            made = [o.Label for o in doc.Objects if o not in before]
            check("%s of %r: named after it" % (command, label), made == [label + suffix], made)
            check("%s of %r: nothing is reported" % (command, label), not reported, reported[:2])
            shut()
        App.closeDocument(doc.Name)
        settle()


def tree():
    return next(t for t in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget)
                if t.isVisible() and t.metaObject().className() == "Gui::TreeWidget")


def line_of(label):
    """The tree's line of a label, as the model's index"""
    m = tree().model()
    found = m.match(m.index(0, 0), Qt.DisplayRole, label, 1, Qt.MatchExactly | Qt.MatchRecursive)
    return QtCore.QPersistentModelIndex(found[0]) if found else None


def drags():
    for why, text in TEXTS.items():
        doc = App.newDocument("Dragged")
        part = doc.addObject("Part::Box", "Plate")
        part.Label = text
        doc.recompute()
        settle()
        t = tree()
        t.expandAll()
        settle()
        item = line_of(text)
        # the document's line, which has a mark after the name while unsaved
        target = item.parent() if item else None
        if not check("dragged, %s: both lines are in the tree" % why,
                     target is not None and target.isValid()):
            App.closeDocument(doc.Name)
            continue
        reported.clear()
        t.clearSelection()
        t.selectionModel().select(QtCore.QModelIndex(item), QtCore.QItemSelectionModel.Select
                                  | QtCore.QItemSelectionModel.Rows)
        settle(100)
        data = QtCore.QMimeData()
        data.setData("application/x-qabstractitemmodeldatalist", QtCore.QByteArray(b"x"))
        at = QtCore.QPointF(t.visualRect(QtCore.QModelIndex(target)).center())
        acts = Qt.MoveAction | Qt.CopyAction | Qt.LinkAction
        action = Qt.LinkAction
        for kind in (QtGui.QDragEnterEvent, QtGui.QDragMoveEvent):
            e = kind(at.toPoint(), acts, data, Qt.LeftButton, Qt.AltModifier)
            QtWidgets.QApplication.sendEvent(t.viewport(), e)
            if e.isAccepted():
                action = e.dropAction()
        e = QtGui.QDropEvent(at, acts, data, Qt.LeftButton, Qt.AltModifier)
        e.setDropAction(action)
        QtWidgets.QApplication.sendEvent(t.viewport(), e)
        QtWidgets.QApplication.sendEvent(t.viewport(), QtGui.QDragLeaveEvent())
        settle()
        got = [o.Label for o in doc.Objects if o.isDerivedFrom("App::Link")]
        check("dragged, %s: the link has the object's label" % why,
              len(got) == 1 and got[0].startswith(text), got)
        check("dragged, %s: nothing is reported" % why, not reported, reported[:2])
        App.closeDocument(doc.Name)
        settle()


def run():
    App.Console.AttachObserver(observe)
    watch = QtCore.QTimer()
    watch.timeout.connect(boxes_away)
    watch.start(300)
    Gui.activateWorkbench("PartDesignWorkbench")
    settle()
    for case in (labels, drags):
        try:
            case()
        except Exception:
            check("%s: the case ran" % case.__name__, False, traceback.format_exc()[-600:])
            shut()
    watch.stop()


def finish():
    note("DONE")
    App.Console.DetachObserver(observe)
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    Gui.getMainWindow().close()
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


def start():
    try:
        run()
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc())
    finish()


QtCore.QTimer.singleShot(2500, start)
