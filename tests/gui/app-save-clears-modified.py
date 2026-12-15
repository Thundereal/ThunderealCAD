# SPDX-License-Identifier: LGPL-2.1-or-later
"""A save of the document's own file through App clears the modified mark;
nothing else that writes it does.

Register 520. The GUI cleared a document's modified mark only in its own
Save, Save As and Save All. App's save() -- from Python, a macro, an addon --
wrote the file and left the mark: the tab still said there were unsaved
changes, and a close asked to save them. Now the mark goes when App reports
the document's own file written (signalFinishSave with its FileName), and
only then.

A document with a box, its mark read through FreeCADGui's Document.Modified.
Claims:
  - changed, then saveAs() through App: the mark goes;
  - changed again: the mark is back; saveCopy() to another file: it stays;
  - snapshotTransactionLog() (a version into the log, as the worker's
    snapshot takes one): it stays;
  - an auto-save (recovery on, every minute, the transaction log off while
    it waits -- with the log on the log is the auto-save, and writes no
    file): the recovery file is written and the mark stays;
  - save() through App: the mark goes; a change after it: back.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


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


def recovery_files(doc):
    found = []
    for root, _dirs, files in os.walk(doc.TransientDir):
        for f in files:
            if "recovery" in f.lower():
                found.append(os.path.join(root, f))
    return found


def run():
    had = (DOCP.GetBool("AutoSaveEnabled", True), DOCP.GetInt("AutoSaveTimeout", 15),
           DOCP.GetInt("TransactionLog", 2))
    try:
        doc = FreeCAD.newDocument("Marked")
        gdoc = FreeCADGui.getDocument(doc.Name)
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        settle(0.5)
        check("a new document with a box is marked modified", gdoc.Modified, gdoc.Modified)
        doc.saveAs(os.path.join(OUT, "marked.FCStd"))
        settle(0.5)
        check("saveAs through App: the mark goes", not gdoc.Modified, gdoc.Modified)

        box.Length = 12
        doc.recompute()
        settle(0.5)
        check("changed again: the mark is back", gdoc.Modified, gdoc.Modified)
        doc.saveCopy(os.path.join(OUT, "copy.FCStd"))
        settle(0.5)
        check("saveCopy to another file: the mark stays", gdoc.Modified
              and os.path.exists(os.path.join(OUT, "copy.FCStd")), gdoc.Modified)

        version = doc.snapshotTransactionLog()
        settle(0.5)
        check("a snapshot into the transaction log: the mark stays", gdoc.Modified,
              (version, gdoc.Modified))

        # an auto-save: recovery on, every minute. With the transaction log
        # on the log is the auto-save and no recovery file is written
        # (AutoSaver::saveDocument): it is off while this row waits
        before = set(recovery_files(doc))
        DOCP.SetInt("TransactionLog", 0)
        DOCP.SetBool("AutoSaveEnabled", True)
        DOCP.SetInt("AutoSaveTimeout", 1)
        box.Width = 13
        doc.recompute()
        end = time.time() + 90
        while time.time() < end and not (set(recovery_files(doc)) - before):
            settle(1.0)
        written = sorted(set(recovery_files(doc)) - before)
        DOCP.SetInt("TransactionLog", had[2])
        check("an auto-save: the recovery file written, the mark stays",
              bool(written) and gdoc.Modified, (written[:1], gdoc.Modified))

        doc.save()
        settle(0.5)
        check("save through App: the mark goes", not gdoc.Modified, gdoc.Modified)
        box.Height = 14
        doc.recompute()
        settle(0.5)
        check("a change after it: the mark is back", gdoc.Modified, gdoc.Modified)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    DOCP.SetBool("AutoSaveEnabled", had[0])
    DOCP.SetInt("AutoSaveTimeout", had[1])
    DOCP.SetInt("TransactionLog", had[2])
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
