# SPDX-License-Identifier: LGPL-2.1-or-later
"""File > Save a Copy leaves the document as it was, saved or not.

Register 1291. With the transaction log on (the default) a saved copy stamped
its version and its history on the document it was a copy of, and that counted
as a change: the title got its mark, and closing asked to save a document
nobody had touched since its last save.

Claims, with the program's own command and dialog, for a document just saved,
one just opened and one with a change that is not saved:
  - the copy is written, and is a document with the same object;
  - the title's mark, the undo list and the document's version, branch and
    history are what they were;
  - the one with nothing unsaved closes without a question, and its file is
    as it was; the one with a change is asked about.
"""
import os
import shutil
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FOLDER = os.path.join(OUT, "docs")
STAMPS = ("Version", "Branch", "History")
questions = []
other = []  # what the file dialog is to be answered with


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def answer():
    """The file dialog gets the name, a question is noted and discarded"""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QFileDialog):
        if other:
            box.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(other.pop())
            box.accept()
        else:
            box.reject()
    elif isinstance(box, QtWidgets.QMessageBox):
        questions.append(box.text())
        (box.button(QtWidgets.QMessageBox.Discard) or box.buttons()[0]).click()


def marked():
    """The mark in the title of the document's window"""
    return FreeCADGui.getMainWindow().getActiveWindow() is not None and any(
        w.isWindowModified()
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QMdiSubWindow))


def stamps(doc):
    return [getattr(doc, n) if n in doc.PropertiesList else None for n in STAMPS]


def content(path):
    with open(path, "rb") as f:
        return f.read()


def saved(name):
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    doc.openTransaction("a box")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    doc.commitTransaction()
    doc.saveAs(os.path.join(FOLDER, name + ".TStd"))
    settle(0.6)
    return doc


def opened(name):
    path = saved(name).FileName
    FreeCAD.closeDocument(name)
    settle(0.3)
    doc = FreeCAD.openDocument(path)
    settle(1.0)
    return doc


def changed(name):
    doc = saved(name)
    doc.openTransaction("longer")
    doc.Box.Length = 17
    doc.recompute()
    doc.commitTransaction()
    settle(0.4)
    return doc


def one(what, name, make, unsaved):
    doc = make(name)
    gdoc = FreeCADGui.getDocument(doc.Name)
    path, copy = doc.FileName, os.path.join(FOLDER, name + "Copy.TStd")
    length = doc.Box.Length.Value
    check(what + ": set up, the mark is %s" % ("there" if unsaved else "not there"),
          gdoc.Modified == unsaved and marked() == unsaved, (gdoc.Modified, marked()))
    before = (stamps(doc), doc.UndoNames, content(path))
    for turn in ("a copy", "a second copy"):
        other[:] = [copy]
        questions.clear()
        if os.path.exists(copy):
            os.remove(copy)
        FreeCADGui.runCommand("Std_SaveCopy")
        settle(1.0)
        check("%s, %s: it is written" % (what, turn), os.path.exists(copy) and not questions,
              questions)
        check("%s, %s: the title's mark is as it was" % (what, turn),
              gdoc.Modified == unsaved and marked() == unsaved, (gdoc.Modified, marked()))
        check("%s, %s: the document's version, branch and history are its own" % (what, turn),
              stamps(doc) == before[0], (stamps(doc), before[0]))
        check("%s, %s: the undo list is as it was" % (what, turn), doc.UndoNames == before[1],
              doc.UndoNames)
    questions.clear()
    FreeCADGui.runCommand("Std_CloseActiveWindow")
    settle(1.0)
    check("%s, closed: %s" % (what, "it is asked about" if unsaved else "no question"),
          bool(questions) == unsaved and name not in FreeCAD.listDocuments(), questions)
    check(what + ": its file is as it was", content(path) == before[2])
    doc = FreeCAD.openDocument(copy)
    settle(0.5)
    check(what + ": the copy opens with what the document had, and its history",
          doc.Box.Length.Value == length and "a box" in [t["name"]
                                                         for t in doc.getTransactionLog()],
          doc.Box.Length)
    FreeCAD.closeDocument(doc.Name)
    settle(0.3)


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog")
    had = general.GetBool("DontUseNativeDialog", True)
    general.SetBool("DontUseNativeDialog", True)
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        shutil.rmtree(FOLDER, ignore_errors=True)
        os.makedirs(FOLDER)
        one("a document just saved", "Saved", saved, False)
        one("a document just opened", "Opened", opened, False)
        one("a document with a change", "Changed", changed, True)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    timer.stop()
    general.SetBool("DontUseNativeDialog", had)
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
