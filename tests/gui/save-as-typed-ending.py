# SPDX-License-Identifier: LGPL-2.1-or-later
"""The ending typed in Save As is the format the file is written in.

Register 1345. "another.TStd" typed while the dialog's choice was Standard was
written as another.FCStd, without a word. The choice follows the name now, in
the dialog, so that it is seen before the save.

Claims, with the program's own command and dialog:
  - a whole .TStd or .FCStd typed in the name field switches the choice to
    Compact or Standard, both ways, in capitals or not, and leaves the name as
    it was typed, the cursor behind it;
  - a half typed ending, none, and another one change nothing, with either
    choice on;
  - a file picked in the list switches it as well, both ways;
  - a choice clicked afterwards renames, once, and stays: the two do not chase
    each other;
  - saved so, the file is the one that was typed, in that format, and no other
    is written;
  - a Save As in the other format that the disk has no room for leaves the
    document the format and the file it had: Save writes that one.
"""
import os
import shutil
import signal
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FOLDER = os.path.join(OUT, "docs")
counts = {"pass": 0, "fail": 0}
todo = []     # what is done with the next file dialog
dialogs = []  # the texts of the message boxes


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


class Dialog:
    """The save dialog, as it is used by hand."""

    def __init__(self, box):
        self.box = box
        self.edit = box.findChild(QtWidgets.QLineEdit, "fileNameEdit")
        buttons = {b.text(): b for b in box.findChildren(QtWidgets.QRadioButton)}
        self.buttons = buttons
        self.names = []
        self.edit.textChanged.connect(self.names.append)

    def choice(self):
        return [t for t, b in self.buttons.items() if b.isChecked()]

    def now(self):
        return self.choice(), self.edit.text()

    def more(self, text):
        QtTest.QTest.keyClicks(self.edit, text)
        if self.edit.completer():
            self.edit.completer().popup().hide()
        settle(0.1)

    def type(self, text):
        self.edit.selectAll()
        self.more(text)

    def click(self, choice):
        self.names.clear()
        self.buttons[choice].click()
        settle(0.1)

    def pick(self, name):
        for kind, title in ((QtWidgets.QListView, "listView"),
                            (QtWidgets.QTreeView, "treeView")):
            view = self.box.findChild(kind, title)
            if view is None or not view.isVisible():
                continue
            root = view.rootIndex()
            model = view.model()
            for row in range(model.rowCount(root)):
                index = model.index(row, 0, root)
                if index.data() == name:
                    view.scrollTo(index)
                    settle(0.1)
                    QtTest.QTest.mouseClick(view.viewport(), QtCore.Qt.LeftButton,
                                            QtCore.Qt.NoModifier,
                                            view.visualRect(index).center())
                    settle(0.2)
                    return True
        return False


def answer():
    """Does the next thing with a file dialog, and agrees to a message box:
    to "Save anyway" where it has that."""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QFileDialog):
        if not todo:
            box.reject()
            return
        step = todo.pop()
        try:
            step(Dialog(box))
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
            box.reject()
    elif isinstance(box, QtWidgets.QMessageBox):
        dialogs.append(box.text())
        anyway = [b for b in box.buttons() if b.text().replace("&", "") == "Save anyway"]
        (anyway or [box.defaultButton() or box.buttons()[0]])[0].click()


def looked_at(d):
    S, C = ["Standard"], ["Compact"]
    check("a file in the standard format: the dialog opens on Standard and its name",
          d.now() == (S, "part.FCStd"), d.now())

    d.type("another.T")
    check("half an ending typed changes nothing", d.now() == (S, "another.T"), d.now())
    d.more("Std")
    check("the whole .TStd typed switches to Compact, the name as typed",
          d.now() == (C, "another.TStd"), d.now())
    check("the cursor stays behind it", d.edit.cursorPosition() == len(d.edit.text()),
          d.edit.cursorPosition())
    for name in ("another.FC", "another", "another.step", "another.TStd.txt"):
        d.type(name)
        check("with Compact on, %s changes nothing" % name, d.now() == (C, name), d.now())
    d.type("another.FCStd")
    check(".FCStd typed switches to Standard, the name as typed",
          d.now() == (S, "another.FCStd"), d.now())
    for name in ("other.TSt", "other", "other.step", "other.FCStd1"):
        d.type(name)
        check("with Standard on, %s changes nothing" % name, d.now() == (S, name), d.now())
    d.type("small.tstd")
    check(".tstd in small letters switches as well, the name as typed",
          d.now() == (C, "small.tstd"), d.now())
    d.type("small.fcstd")
    check(".fcstd in small letters switches back", d.now() == (S, "small.fcstd"), d.now())

    d.type("clicked.TStd")
    d.click("Standard")
    check("Standard clicked after .TStd was typed: the name follows, the choice stays",
          d.now() == (S, "clicked.FCStd"), d.now())
    check("... renamed once", d.names == ["clicked.FCStd"], d.names)
    d.click("Compact")
    check("Compact clicked: the name follows, the choice stays",
          d.now() == (C, "clicked.TStd"), d.now())
    check("... renamed once", d.names == ["clicked.TStd"], d.names)
    d.type("plain")
    d.click("Standard")
    check("a name without an ending is left by a click", d.now() == (S, "plain"), d.now())

    if check("a file of the list picked, in the compact format", d.pick("two.TStd")):
        check("it switches to Compact", d.now() == (C, "two.TStd"), d.now())
    if check("a file of the list picked, in the standard format", d.pick("one.FCStd")):
        check("it switches to Standard", d.now() == (S, "one.FCStd"), d.now())
    d.box.reject()


def save_as(name):
    """Save As with `name` typed, whatever the choice was"""
    def step(d):
        d.type(name)
        d.box.accept()

    todo[:] = [step]
    dialogs.clear()
    FreeCADGui.runCommand("Std_SaveAs")
    settle(0.5)


def without_room(files):
    """Save As in the other format that is not written: the document goes on in
    the one it had, and in its file"""
    if sys.platform == "win32":
        note("SKIP without room | no limit on the size of a file on Windows")
        return
    import resource

    doc = FreeCAD.newDocument("Big")
    doc.SaveSchemaVersion = 4
    holder = doc.addObject("App::FeaturePython", "Holder")
    holder.addProperty("App::PropertyString", "Text")
    holder.Text = os.urandom(200000).hex()
    doc.saveAs(os.path.join(FOLDER, "big.FCStd"))
    settle(0.5)
    holder.Text = os.urandom(200000).hex()
    before = files()
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (65536, limits[1]))
    try:
        save_as("grown.TStd")
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limits)
        signal.signal(signal.SIGXFSZ, handler)
    check("without room, grown.TStd typed: it is said, and nothing is written",
          any("grown.TStd" in d for d in dialogs) and files() == before, (files(), dialogs))
    check("... the document has the format and the file it had, and is modified",
          doc.SaveSchemaVersion == 4 and os.path.basename(doc.FileName) == "big.FCStd"
          and FreeCADGui.getDocument(doc.Name).Modified,
          (doc.SaveSchemaVersion, os.path.basename(doc.FileName)))
    dialogs.clear()
    with open(doc.FileName, "rb") as f:
        old = f.read()
    FreeCADGui.runCommand("Std_Save")
    settle(0.5)
    with open(os.path.join(FOLDER, "big.FCStd"), "rb") as f:
        written = f.read() != old
    # (the old one is kept beside it as a backup)
    now = [n for n in files() if not n.endswith(".FCBak")]
    check("... and Save writes that file, without a word", not dialogs and written
          and now == before and not FreeCADGui.getDocument(doc.Name).Modified,
          (written, files(), dialogs))


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog")
    had = general.GetBool("DontUseNativeDialog", True)
    general.SetBool("DontUseNativeDialog", True)
    try:
        shutil.rmtree(FOLDER, ignore_errors=True)
        os.makedirs(FOLDER)
        doc = FreeCAD.newDocument("Named")
        doc.addObject("App::FeaturePython", "Holder")
        for name in ("one.FCStd", "two.TStd", "part.FCStd"):
            doc.saveAs(os.path.join(FOLDER, name))
        settle(0.5)

        todo[:] = [looked_at]
        FreeCADGui.runCommand("Std_SaveAs")
        settle(0.5)
        check("the dialog was looked at", not todo)

        def files():
            return sorted(n for n in os.listdir(FOLDER) if not n.startswith(".~"))

        before = files()
        save_as("another.TStd")
        check("another.TStd typed is written, and nothing else",
              files() == sorted(before + ["another.TStd"]), (files(), dialogs))
        check("the document is that file's, in the compact format",
              os.path.basename(doc.FileName) == "another.TStd" and doc.SaveSchemaVersion >= 5,
              (os.path.basename(doc.FileName), doc.SaveSchemaVersion))
        before = files()
        save_as("back.FCStd")
        check("back.FCStd typed then is written, and nothing else",
              files() == sorted(before + ["back.FCStd"]), (files(), dialogs))
        check("the document is that file's, in the standard format",
              os.path.basename(doc.FileName) == "back.FCStd" and doc.SaveSchemaVersion < 5,
              (os.path.basename(doc.FileName), doc.SaveSchemaVersion))
        without_room(files)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    timer.stop()
    general.SetBool("DontUseNativeDialog", had)
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
