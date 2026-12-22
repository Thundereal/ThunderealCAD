# SPDX-License-Identifier: LGPL-2.1-or-later
"""A save the disk has no room for says so in a dialog, and loses nothing.

Register 933. A save on a full disk left a cut-off file, took the old one's
place with it and said nothing: the document counted as saved, and closing it
threw the work away. The room is taken away with a limit on the size of a
file this process writes (RLIMIT_FSIZE), which stops a write as a full disk
does.

Claims, with the program's own commands and dialogs:
  - Save: a dialog names the file and says that it was not saved; the file is
    as it was, nothing is left beside it, the document stays modified;
  - closing it and answering Save: it is said again, the question whether to
    cancel the closing has Cancel as its default, and with that the document
    stays open with its changes;
  - Save As and Save a Copy, under another name: the same, no part of a file
    is left there, and the document is still the first file's;
  - with room again Save writes the file, whole, and the mark goes.
"""
import os
import shutil
import signal
import sys
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ROOM = 65536
counts = {"pass": 0, "fail": 0}
dialogs = []
other = []  # what the file dialog is to be answered with
asked_for = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def answer():
    """Notes a message box and answers it: Save where that is offered, else by
    its default button."""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QFileDialog):
        if other:
            path = other.pop()
            box.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(path)
            asked_for.append(path)
            box.accept()
        else:
            box.reject()
        return
    if not isinstance(box, QtWidgets.QMessageBox):
        return
    default = box.defaultButton()
    kind = box.standardButton(default) if default else None
    dialogs.append((box.text(), kind))
    save = box.button(QtWidgets.QMessageBox.Save)
    no = box.button(QtWidgets.QMessageBox.No)
    # "save it under another name?": no
    (save or no or default or box.buttons()[0]).click()


class Room:
    """No file this process writes grows past `ROOM`."""

    def __enter__(self):
        import resource

        self.kind = resource.RLIMIT_FSIZE
        self.set = resource.setrlimit
        self.had = resource.getrlimit(self.kind)
        self.handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        self.set(self.kind, (ROOM, self.had[1]))

    def __exit__(self, *_):
        self.set(self.kind, self.had)
        signal.signal(signal.SIGXFSZ, self.handler)


def content(path):
    with open(path, "rb") as f:
        return f.read()


def beside(folder):
    # not what is kept beside an open document
    return sorted(n for n in os.listdir(folder) if not n.startswith(".~"))


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog")
    had = general.GetBool("DontUseNativeDialog", True)
    general.SetBool("DontUseNativeDialog", True)
    try:
        folder = os.path.join(OUT, "docs")
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        path = os.path.join(folder, "part.FCStd")
        doc = FreeCAD.newDocument("Full")
        gdoc = FreeCADGui.getDocument(doc.Name)
        holder = doc.addObject("App::FeaturePython", "Holder")
        holder.addProperty("App::PropertyString", "Text")
        holder.Text = "small"
        doc.saveAs(path)
        settle(0.5)
        old, files = content(path), beside(folder)
        holder.Text = os.urandom(400000).hex()
        settle(0.5)
        check("the document is modified", gdoc.Modified)

        dialogs.clear()
        with Room():
            FreeCADGui.runCommand("Std_Save")
            settle(1.0)
        said = [d for d in dialogs if "part.FCStd" in d[0]]
        check("Save without room: a dialog names the file", bool(said), dialogs)
        check("Save without room: it says that it was not saved, and why",
              any("Not saved" in d[0] and "disk" in d[0] for d in said), dialogs)
        check("Save without room: the file is as it was", content(path) == old,
              "%d bytes, had %d" % (len(content(path)), len(old)))
        check("Save without room: nothing is left beside it", beside(folder) == files,
              beside(folder))
        check("Save without room: the document stays modified", gdoc.Modified)

        dialogs.clear()
        with Room():
            FreeCADGui.runCommand("Std_CloseActiveWindow")
            settle(1.0)
        check("closed and Save answered: it is said again",
              any("Not saved" in d[0] for d in dialogs), dialogs)
        asked = [d for d in dialogs if "cancel closing" in d[0]]
        check("closed and Save answered: the question's default is Cancel",
              len(asked) == 1 and asked[0][1] == QtWidgets.QMessageBox.Cancel, asked)
        still = "Full" in FreeCAD.listDocuments()
        check("closed and Save answered: the document stays open with its changes",
              still and gdoc.Modified and len(holder.Text) == 800000)
        check("closed and Save answered: the file is as it was", content(path) == old)

        for command, name in (("Std_SaveAs", "another.TStd"), ("Std_SaveCopy", "copy.TStd")):
            dialogs.clear()
            asked_for.clear()
            other[:] = [os.path.join(folder, name)]
            with Room():
                FreeCADGui.runCommand(command)
                settle(1.0)
            check("%s without room: a dialog says that it was not saved" % command,
                  len(asked_for) == 1 and any("Not saved" in d[0] and name in d[0]
                                              for d in dialogs), (asked_for, dialogs))
            check("%s without room: no part of a file is left" % command,
                  beside(folder) == files, beside(folder))
            check("%s without room: the document is still the first file's, and modified" % command,
                  doc.FileName == path and gdoc.Modified, doc.FileName)

        if still:
            dialogs.clear()
            FreeCADGui.runCommand("Std_Save")
            settle(1.0)
            with zipfile.ZipFile(path) as z:
                bad = z.testzip() if all(i.compress_type in (0, 8) for i in z.infolist()) else None
                names = z.namelist()
            check("with room again Save writes it whole, without a dialog",
                  bad is None and "Document.xml" in names and len(content(path)) > ROOM
                  and not dialogs, (bad, len(content(path)), dialogs))
            check("with room again the mark goes", not gdoc.Modified)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    timer.stop()
    general.SetBool("DontUseNativeDialog", had)
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


if sys.platform == "win32":
    note("SKIP no limit on the size of a file on Windows")
    note("DONE")
    QtCore.QTimer.singleShot(3000, FreeCADGui.getMainWindow().close)
else:
    QtCore.QTimer.singleShot(3000, run)
