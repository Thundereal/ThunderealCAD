# SPDX-License-Identifier: LGPL-2.1-or-later
"""A copy is written in the format its name says.

Register 1345. "copy.TStd" typed in Save a Copy of a document in the standard
format was written as copy.FCStd, and "copy.FCStd" of one in the compact format
as copy.TStd, without a word.

Claims, with the program's own command and dialogs, the format read from the
file's content:
  - a copy of a compact document named .FCStd is a standard file, one of a
    standard document named .TStd is a compact one, and each opens with what
    the document had; a name without an ending gets the document's own format;
  - a standard copy of a document with a history asks what Save As asks;
    Cancel writes nothing, Save anyway writes it, Save as .TStd writes that
    file instead, and asks before it replaces one that is there;
  - the answer is the copy's alone: the next copy asks again, and so does the
    document's own Save As;
  - where the user asked not to be asked again for the document, the copy is
    written without the question, and the Report view says what it does not
    hold;
  - after each of these, and after a copy the disk has no room for, the
    document has its own format, file, mark and undo list, and its file is as
    it was.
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
FOLDER = os.path.join(OUT, "docs")
ROOM = 65536
counts = {"pass": 0, "fail": 0}
names = []    # what the file dialog is answered with
answers = []  # the buttons the questions are answered with, + with the box ticked
said = []     # the texts of the questions
ticks = []    # the check boxes in them


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def answer():
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QFileDialog):
        if names:
            box.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(names.pop(0))
            box.accept()
        else:
            box.reject()
        return
    if not isinstance(box, QtWidgets.QMessageBox):
        return
    said.append(box.text() + " " + box.informativeText())
    if box.checkBox():
        ticks.append(box.checkBox().text())
    want = answers.pop(0) if answers else None
    if want and want.startswith("+"):
        want = want[1:]
        box.checkBox().setChecked(True)
    for button in box.buttons():
        if button.text().replace("&", "") == want:
            button.click()
            return
    box.reject()


def path(name):
    return os.path.join(FOLDER, name)


def give(command, name, *presses):
    """The command with `name` typed; the texts of the questions it brought"""
    said.clear()
    ticks.clear()
    names[:] = [path(name)]
    answers[:] = list(presses)
    FreeCADGui.runCommand(command)
    settle(1.0)
    return list(said)


def kind(name):
    if not os.path.isfile(path(name)):
        return "no file"
    with zipfile.ZipFile(path(name)) as archive:
        head = archive.read("Document.xml")[:1000]
    return "compact" if b"<FCDocument " in head else "standard" if b"<Document " in head else "?"


def files():
    return sorted(n for n in os.listdir(FOLDER) if not n.startswith(".~"))


def content(file):
    with open(file, "rb") as f:
        return f.read()


def state(doc):
    return {"file": os.path.basename(doc.FileName), "format": doc.SaveSchemaVersion,
            "modified": FreeCADGui.getDocument(doc.Name).Modified, "undo": doc.UndoNames,
            "redo": doc.RedoNames, "length": doc.Box.Length.Value,
            "its file": hash(content(doc.FileName))}


def same(what, doc, before):
    now = state(doc)
    check(what + ": the document is as it was", now == before,
          {k: (before[k], now[k]) for k in now if now[k] != before[k]} or "")


def opens(what, name, length):
    doc = FreeCAD.openDocument(path(name))
    settle()
    check(what + ": it opens with what the document had", doc.Box.Length.Value == length,
          doc.Box.Length)
    FreeCAD.closeDocument(doc.Name)
    settle(0.2)


def made(name, file):
    """A document with a box, saved and changed since. A compact one is opened
    again in between; a standard one is not: opened, a standard file goes on
    as a compact document (docs/TransactionLogJournal.md 27.62), and only the session that saved it
    so has one"""
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    doc.openTransaction("a box")
    doc.addObject("Part::Box", "Box")
    holder = doc.addObject("App::FeaturePython", "Holder")
    holder.addProperty("App::PropertyString", "Text")
    # more than the room a failed write gets, in either format
    holder.Text = os.urandom(200000).hex()
    doc.commitTransaction()
    doc.recompute()
    doc.saveAs(path(file))
    if not file.endswith(".FCStd"):
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(path(file))
    settle()
    doc.UndoMode = 1
    doc.openTransaction("longer")
    doc.Box.Length = 17
    doc.commitTransaction()
    doc.recompute()
    settle()
    return doc


def without_room(what, doc, name, *presses):
    if sys.platform == "win32":
        note("SKIP " + what + " without room | no limit on the size of a file on Windows")
        return
    import resource

    before, had = state(doc), files()
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (ROOM, limits[1]))
    try:
        give("Std_SaveCopy", name, *presses)
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, limits)
        signal.signal(signal.SIGXFSZ, handler)
    check(what + " without room: a dialog says that %s was not saved" % name,
          any("Not saved" in s and name in s for s in said), said)
    check(what + " without room: no part of a file is left", files() == had, files())
    same(what + " without room", doc, before)


def question(asked, *parts):
    """One question for each of `parts`, which it holds. By its text: a
    message box has no title on macOS"""
    return len(asked) == len(parts) and all(p in a for p, a in zip(parts, asked))


ASKED = "The standard format cannot store everything this document holds."


def report():
    """The Report view's text"""
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view").toPlainText()


def not_to_be_asked():
    """The user asked not to be asked again for this document"""
    doc = made("Ticked", "ticked.TStd")
    asked = give("Std_SaveAs", "lowered.FCStd", "+Save anyway")
    check("ticked: Save As asked, and the box was there to tick",
          question(asked, ASKED) and len(ticks) == 1, (asked, ticks))
    asked = give("Std_SaveAs", "raised.TStd", "Save compact")
    check("ticked: set up, the document is a compact file again, with a history",
          kind("raised.TStd") == "compact" and doc.SaveSchemaVersion >= 5 and bool(doc.History),
          (asked, files()))
    before, had, told = state(doc), files(), report()
    asked = give("Std_SaveCopy", "quiet.FCStd")
    check("ticked, quiet.FCStd typed: a standard file, no question",
          kind("quiet.FCStd") == "standard" and not asked
          and files() == sorted(had + ["quiet.FCStd"]), (files(), asked))
    new = report()[len(told):]
    check("... the Report view says that the copy does not hold the history",
          "quiet.FCStd" in new and "history" in new, new[-400:])
    same("... ticked", doc, before)
    told = report()
    give("Std_SaveCopy", "loud.TStd")
    new = report()[len(told):]
    check("... and nothing of a compact copy", kind("loud.TStd") == "compact"
          and "loud.TStd" not in new, new[-400:])
    FreeCAD.closeDocument(doc.Name)
    settle(0.3)


def of_compact():
    doc = made("Past", "past.TStd")
    before = state(doc)
    check("the compact document: set up, changed since its save, with a history",
          before["format"] >= 5 and before["modified"] and bool(doc.History)
          and "longer" in before["undo"], before)

    asked = give("Std_SaveCopy", "one.TStd")
    check("compact, one.TStd typed: a compact file, no question",
          kind("one.TStd") == "compact" and not asked, (files(), asked))
    same("compact, one.TStd typed", doc, before)
    asked = give("Std_SaveCopy", "bare")
    check("compact, a name without an ending: a compact file, no question",
          kind("bare.TStd") == "compact" and not asked, (files(), asked))

    had = files()
    asked = give("Std_SaveCopy", "two.FCStd", "Cancel")
    check("compact, two.FCStd typed: Save As's question, the history named",
          question(asked, ASKED) and "history" in said[0], said)
    check("... it does not offer to be remembered", not ticks, ticks)
    check("... Cancel writes nothing", files() == had, files())
    same("... Cancel", doc, before)

    asked = give("Std_SaveCopy", "two.FCStd", "Save anyway")
    check("compact, two.FCStd typed, asked again, Save anyway: a standard file, and no other",
          question(asked, ASKED) and kind("two.FCStd") == "standard"
          and files() == sorted(had + ["two.FCStd"]), (asked, files()))
    same("... Save anyway", doc, before)
    opens("... Save anyway", "two.FCStd", 17)

    asked = give("Std_SaveAs", "own.FCStd", "Cancel")
    check("the document's own Save As in the standard format asks still",
          question(asked, ASKED) and kind("own.FCStd") == "no file", (asked, files()))
    same("... its Cancel", doc, before)

    had = files()
    asked = give("Std_SaveCopy", "three.FCStd", "Save as .TStd")
    check("compact, three.FCStd typed, Save as .TStd: three.TStd, a compact file, and no other",
          question(asked, ASKED) and kind("three.TStd") == "compact"
          and files() == sorted(had + ["three.TStd"]), (asked, files()))
    same("... Save as .TStd", doc, before)
    third = content(path("three.TStd"))
    asked = give("Std_SaveCopy", "three.FCStd", "Save as .TStd", "No")
    check("... once more: it asks before it replaces three.TStd, and No leaves it",
          question(asked, ASKED, "three.TStd") and content(path("three.TStd")) == third
          and kind("three.FCStd") == "no file", (asked, files()))

    without_room("compact, a standard copy", doc, "full.FCStd", "Save anyway")
    FreeCAD.closeDocument(doc.Name)
    settle(0.3)


def of_standard():
    doc = made("Plain", "plain.FCStd")
    before = state(doc)
    check("the standard document: set up, changed since its save",
          before["format"] < 5 and before["modified"], before)
    had = files()
    give("Std_SaveCopy", "four.TStd")
    check("standard, four.TStd typed: a compact file, and no other",
          kind("four.TStd") == "compact" and files() == sorted(had + ["four.TStd"]),
          (files(), said))
    same("standard, four.TStd typed", doc, before)
    opens("standard, four.TStd typed", "four.TStd", 17)
    asked = give("Std_SaveCopy", "five.FCStd")
    check("standard, five.FCStd typed: a standard file, no question",
          kind("five.FCStd") == "standard" and not asked, (files(), asked))
    asked = give("Std_SaveCopy", "plainbare")
    check("standard, a name without an ending: a standard file, no question",
          kind("plainbare.FCStd") == "standard" and not asked, (files(), asked))
    same("standard, a name without an ending", doc, before)
    without_room("standard, a compact copy", doc, "full.TStd")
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
        of_compact()
        of_standard()
        not_to_be_asked()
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
