# SPDX-License-Identifier: LGPL-2.1-or-later
"""Save pressed while the document is computed, with a file of its folder changed (1097).

docs/TransactionLogJournal.md sec 38.24. The document cannot take in then what another
program made of the file, and a save without it lost the value. Claims, with the
program's own command, menu and dialogs, while an object is computed and the event loop
turns, as it does for a recompute by a worker:
  - Save: a dialog says that it was not saved, why, and when to save again; every file of
    the folder is as it was and none is added; the document stays marked as changed;
  - closing the window and answering Save: it is said again, and the document stays open;
  - after the recompute Save writes it, without a dialog, the mark goes, and opened again
    the document has what the other program wrote;
  - with no file changed Save goes through in the middle of a recompute as well.
"""
import os
import shutil
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
dialogs = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.01)


def answer():
    """Notes a message box and answers it: Save where that is offered, else its default"""
    box = QtWidgets.QApplication.activeModalWidget()
    if not isinstance(box, QtWidgets.QMessageBox):
        return
    dialogs.append(box.text())
    save = box.button(QtWidgets.QMessageBox.Save)
    (save or box.defaultButton() or box.buttons()[0]).click()


def files(folder):
    found = {}
    for where, _dirs, names in os.walk(folder):
        for name in names:
            path = os.path.join(where, name)
            if not name.startswith(".~"):
                with open(path, "rb") as f:
                    found[os.path.relpath(path, folder)] = f.read()
    return found


def press(command):
    """The command's own entry in the menu, if it is not grey"""
    for action in FreeCADGui.getMainWindow().findChildren(QtGui.QAction):
        if action.objectName() == command:
            if action.isEnabled():
                action.trigger()
                return True
            return False
    return None


class Computes:
    """An object whose computing turns the event loop, and does `act` in it"""

    def __init__(self, obj):
        self.act = None
        self.failed = ""
        obj.Proxy = self

    def execute(self, _obj):
        act, self.act = self.act, None
        if act:
            try:
                settle(0.2)
                act()
                settle(0.5)
            except Exception:
                self.failed = traceback.format_exc().replace("\n", " | ")

    def dumps(self):
        return None

    def loads(self, _state):
        return None


def content(doc):
    if not doc.F.File or not os.path.isfile(doc.F.File):
        return None
    with open(doc.F.File, "rb") as f:
        return f.read()


def make(top, name):
    folder = os.path.join(top, name)
    os.makedirs(folder)
    source = os.path.join(top, "one.txt")
    with open(source, "wb") as f:
        f.write(b"one")
    doc = FreeCAD.newDocument(name)
    doc.addObject("App::DocumentObjectFileIncluded", "F").File = source
    doc.saveAs(folder)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(folder)
    computes = Computes(doc.addObject("App::FeaturePython", "X"))
    doc.recompute()
    doc.save()
    settle(1.0)
    doc.F.Label = "Changed"
    settle(0.2)
    return doc, folder, computes


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    top = tempfile.mkdtemp(prefix="fc-refused-")
    try:
        doc, folder, computes = make(top, "Refused")
        gui = FreeCADGui.getDocument(doc.Name)
        check("the document is marked as changed", gui.Modified)
        at = os.path.realpath(doc.F.File)
        check("its file is read in the folder", at.startswith(os.path.realpath(folder)), at)
        with open(at, "wb") as f:
            f.write(b"by another program")
        os.utime(at, (time.time() + 5, time.time() + 5))
        before = files(folder)
        seen = {}

        def save():
            seen["pressed"] = press("Std_Save")
            settle(0.5)
            seen["dialogs"] = list(dialogs)
            seen["files"] = files(folder)
            seen["modified"] = gui.Modified

        dialogs.clear()
        computes.act = save
        doc.X.touch()
        doc.recompute()
        check("Save is pressed while an object is computed", seen.get("pressed"),
              (seen.get("pressed"), computes.failed))
        said = [d for d in seen.get("dialogs", []) if "Not saved" in d]
        check("... one dialog says that it was not saved, and why",
              len(seen.get("dialogs", [])) == 1 and len(said) == 1
              and "by another program" in said[0], seen.get("dialogs"))
        check("... and when to save again", bool(said) and "after that" in said[0])
        check("... every file is as it was, and none is added", seen.get("files") == before,
              sorted(seen.get("files", {})))
        check("... the document stays marked as changed", seen.get("modified"))

        def close():
            FreeCADGui.runCommand("Std_CloseActiveWindow")
            settle(1.0)
            seen["dialogs"] = list(dialogs)

        dialogs.clear()
        computes.act = close
        doc.X.touch()
        doc.recompute()
        open_still = "Refused" in FreeCAD.listDocuments()
        check("closed in one and Save answered: the document stays open", open_still,
              (seen.get("dialogs"), computes.failed))
        check("... and is marked as changed", open_still and gui.Modified)
        check("... every file is as it was", files(folder) == before)
        note("INFO dialogs of the closing: %r" % (seen.get("dialogs"),))

        if open_still:
            settle(0.5)
            dialogs.clear()
            press("Std_Save")
            settle(1.0)
            check("after the recompute Save writes it, without a dialog", not dialogs, dialogs)
            check("... and the mark goes", not gui.Modified)
            FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(folder)
        check("... opened again it has what the other program wrote",
              content(doc) == b"by another program", content(doc))
        FreeCAD.closeDocument(doc.Name)

        doc, folder, computes = make(top, "Goes")
        gui = FreeCADGui.getDocument(doc.Name)
        dialogs.clear()
        computes.act = lambda: seen.update(pressed=press("Std_Save"))
        doc.X.touch()
        doc.recompute()
        settle(0.5)
        check("with no file changed Save goes through in a recompute",
              seen["pressed"] and not dialogs, (dialogs, computes.failed))
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(folder)
        check("... and opened again it is what was saved",
              doc.F.Label == "Changed" and content(doc) == b"one", (doc.F.Label, content(doc)))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        timer.stop()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        shutil.rmtree(top, ignore_errors=True)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
