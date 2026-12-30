# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document whose folder is gone can still be saved, without what was there alone (1451).

docs/TransactionLogJournal.md sec 38.25. A document opened from a folder reads its files
there. Where they cannot be read any more every save was refused. Claims, with the
program's own commands and dialogs, for a folder that was taken away:
  - Save: one question names the objects whose files cannot be read, and how many files
    of older states there are, with No as its default;
  - No: nothing is written, no other box follows, the document stays marked as changed;
  - closing the window with Save, and No: the document stays open;
  - Save a Copy asks the same, and with No there is no copy;
  - Yes: the document is saved in its place, the mark goes, the report view names what is
    left out; the document still has its files' names;
  - opened again the rest is there, and what is missing is said;
  - with the folder in its place Save asks nothing.
"""
import os
import shutil
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
dialogs = []
answers = []  # to our question, in turn; else its default
copy_to = []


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
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QFileDialog):
        if copy_to:
            box.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(copy_to.pop())
            box.accept()
        else:
            box.reject()
        return
    if not isinstance(box, QtWidgets.QMessageBox):
        return
    default = box.defaultButton()
    kind = box.standardButton(default) if default else None
    dialogs.append((box.text(), kind))
    if "cannot be read now" in box.text():
        button = answers.pop(0) if answers else kind
        box.button(button).click()
        return
    save = box.button(QtWidgets.QMessageBox.Save)
    (save or default or box.buttons()[0]).click()


def asked():
    return [d for d in dialogs if "cannot be read now" in d[0]]


def write(path, content):
    with open(path, "wb") as f:
        f.write(content)
    return path


class Report:
    def __init__(self):
        self.heard = []

    def __call__(self, _notifier, message, level):
        if str(level) == "Warning":
            self.heard.append(message)


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog")
    had = general.GetBool("DontUseNativeDialog", True)
    general.SetBool("DontUseNativeDialog", True)
    top = tempfile.mkdtemp(prefix="fc-without-")
    report = Report()
    try:
        folder = os.path.join(top, "Doc")
        os.makedirs(folder)
        doc = FreeCAD.newDocument("Doc")
        for name in ("First", "Second"):
            doc.addObject("App::DocumentObjectFileIncluded", name).File = write(
                os.path.join(top, name + ".txt"), name.encode())
        doc.saveAs(folder)
        doc.First.File = write(os.path.join(top, "new.txt"), b"newer")
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(folder)
        settle(1.0)
        gui = FreeCADGui.getDocument(doc.Name)
        doc.UndoMode = 1
        doc.openTransaction("More")
        doc.addObject("App::FeatureTest", "More").String = "mine"
        doc.commitTransaction()
        settle(0.5)
        FreeCADGui.runCommand("Std_Save")
        settle(1.0)
        check("with the folder in its place Save asks nothing", not dialogs and not gui.Modified,
              dialogs)
        doc.More.String = "mine, later"
        settle(0.3)
        shutil.move(folder, folder + "-away")

        dialogs.clear()
        FreeCADGui.runCommand("Std_Save")
        settle(1.0)
        question = asked()
        check("Save asks once", len(dialogs) == 1 and len(question) == 1, dialogs)
        text = question[0][0] if question else ""
        check("... it names both objects", "First" in text and "Second" in text, text)
        check("... and that there are files of older states", "older states" in text)
        check("... No is its default",
              bool(question) and question[0][1] == QtWidgets.QMessageBox.No)
        check("No: nothing is written, and the document stays marked as changed",
              not os.path.exists(folder) and gui.Modified)

        dialogs.clear()
        FreeCADGui.runCommand("Std_CloseActiveWindow")
        settle(1.0)
        check("closed with Save, and No: the document stays open",
              "Doc" in FreeCAD.listDocuments() and len(asked()) == 1, dialogs)

        dialogs.clear()
        copy = os.path.join(top, "copy.TStd")
        copy_to[:] = [copy]
        FreeCADGui.runCommand("Std_SaveCopy")
        settle(1.5)
        check("Save a Copy, and No: asked, and there is no copy",
              len(asked()) == 1 and not os.path.exists(copy), dialogs)

        dialogs.clear()
        answers[:] = [QtWidgets.QMessageBox.Yes]
        FreeCAD.Console.AttachObserver(report)
        FreeCADGui.runCommand("Std_Save")
        settle(1.5)
        FreeCAD.Console.DetachObserver(report)
        check("Yes: it is saved in its place, asked once",
              len(dialogs) == 1 and os.path.isfile(os.path.join(folder, "Document.xml")), dialogs)
        check("... the mark goes", not gui.Modified)
        said = [m for m in report.heard if "not in what is saved" in m]
        check("... the report view names what is left out",
              any("First" in m for m in said) and any("Second" in m for m in said)
              and any("older states" in m for m in said), said)
        check("... the document still has its files' names",
              bool(doc.First.File) and bool(doc.Second.File))
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(folder)
        settle(1.0)
        check("opened again the rest is there", doc.More.String == "mine, later")
        check("... and what is missing is said",
              "missing" in doc.First.getStatusString()
              and "missing" in doc.Second.getStatusString(),
              (doc.First.getStatusString(), doc.Second.getStatusString()))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        timer.stop()
        general.SetBool("DontUseNativeDialog", had)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        shutil.rmtree(top, ignore_errors=True)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
