"""Clearing the cache keeps the sessions a crash left to recover.

Register 860. Preferences > General > Cache, "Check now", and the check at
start-up, offer to clear the cache directory when it is over its limit. A
"Yes" deleted everything in it but the open documents' folders: with them the
folder of a crashed session, which is the only place its unsaved work is, and
nothing said so -- the question speaks of other running instances and open
documents.

What is done, in the run's own cache: a crashed session is left there (a
document made here, its transient folder copied as a dead process's), a
folder of a dead process with nothing to recover, a document's folder of a
process that runs, and a file that takes the cache over its limit. The page's "Check now" is pressed, "Yes" answered.

Claims:
  - the page asks;
  - after "Yes" the big file and the folder with nothing to recover are gone,
    and so is a folder beside the documents' ones;
  - the crashed session's folder has every file it had;
  - the open document's folder is there, and that of the other process, which
    the box says too;
  - a box says that one crashed session was kept, and that it can be
    recovered or deleted when the program starts next;
  - the session can be recovered.
"""
import os
import shutil
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DEAD = 99999001
STATE = {"asked": None, "told": None, "error": None}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=150):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def files(path):
    if not os.path.isdir(path):
        return None
    return sorted(os.path.relpath(os.path.join(r, n), path).replace(os.sep, "/")
                  for r, _d, names in os.walk(path) for n in names)


def document(label):
    doc = FreeCAD.newDocument(label)
    doc.UndoMode = 1
    doc.openTransaction("make")
    obj = doc.addObject("App::FeaturePython", "Holder")
    obj.addProperty("App::PropertyString", "Note")
    obj.Note = "unsaved in " + label
    doc.commitTransaction()
    return doc


def boxes():
    return [w for w in QtWidgets.QApplication.topLevelWidgets()
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible()]


def answer():
    """The question answered with Yes, what is said after it read and closed"""
    for box in boxes():
        yes = box.button(QtWidgets.QMessageBox.Yes)
        if yes is not None:
            STATE["asked"] = box.text()
            yes.click()
        else:
            STATE["told"] = box.text()
            box.grab().save(os.path.join(OUT, "told.png"))
            box.accept()
        return


def press():
    """On the page the preferences open at: its "Check now", then Cancel"""
    dlg = None
    try:
        for w in QtWidgets.QApplication.topLevelWidgets():
            if w.isVisible() and w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp":
                dlg = w
        page = [w for w in dlg.findChildren(QtWidgets.QWidget)
                if w.metaObject().className() == "Gui::Dialog::DlgSettingsCacheDirectory"][0]
        limit = page.findChild(QtWidgets.QComboBox, "comboBoxLimit")
        limit.setCurrentIndex(limit.findData(100))
        poller = QtCore.QTimer()
        poller.timeout.connect(answer)
        poller.start(200)
        page.findChild(QtWidgets.QPushButton, "pushButtonCheck").click()
        settle(1000)
        poller.stop()
    except Exception:
        STATE["error"] = traceback.format_exc().replace("\n", " | ")
    if dlg is not None:
        dlg.reject()


def run():
    try:
        cache = FreeCAD.getUserCachePath()
        exe = FreeCAD.ConfigGet("ExeName") or "FreeCAD"
        made = document("Bracket")
        time.sleep(1.5)   # the log's worker writes what was committed
        crashed = os.path.join(cache, "%s_Doc_crashed_abcdef_%d" % (exe, DEAD))
        shutil.copytree(made.TransientDir, crashed)
        FreeCAD.closeDocument(made.Name)
        had = files(crashed)
        # this script's launcher runs as long as it does
        running = os.path.join(cache, "%s_Doc_running_abcdef_%d" % (exe, os.getppid()))
        shutil.copytree(crashed, running)
        empty = os.path.join(cache, "%s_Doc_nothing_abcdef_%d" % (exe, DEAD))
        other = os.path.join(cache, "thumbnails-of-something")
        for folder in (os.path.join(empty, "blobs"), other):
            os.makedirs(folder)
            with open(os.path.join(folder, "seg-1.1"), "w", encoding="utf-8") as f:
                f.write("nothing")
        big = os.path.join(cache, "big.bin")
        with open(big, "wb") as f:
            f.truncate(200 * 1024 * 1024)
        doc = document("Open")
        settle(500)

        QtCore.QTimer.singleShot(1500, press)
        FreeCADGui.showPreferences("General", page_index())
        settle(500)
        if STATE["error"]:
            note("ABORT in the preferences: " + STATE["error"])
        check("the page asks whether to clear the cache",
              "clear it now" in (STATE["asked"] or ""), STATE["asked"])
        check("the big file is gone", not os.path.exists(big))
        check("a folder with nothing to recover is gone, and one that is no document's",
              not os.path.exists(empty) and not os.path.exists(other),
              (files(empty), files(other)))
        check("the crashed session has every file it had",
              files(crashed) == had and "history/log.db" in had, (files(crashed), had))
        check("the open document's folder is there", bool(files(doc.TransientDir)))
        check("and so is another running program's", files(running) == had, files(running))
        told = STATE["told"] or ""
        check("which the box says", "1 document that another running program has open" in told, told)
        check("a box says that one crashed session was kept", "1 crashed session" in told, told)
        check("and that it can be recovered or deleted at the next start",
              "recover" in told and "delete" in told and "start" in told)
        back = None
        if os.path.isdir(crashed):
            back = FreeCAD.recoverDocument(crashed).getObject("Holder")
        check("the session can be recovered",
              back is not None and back.Note == "unsaved in Bracket")
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    finally:
        for box in boxes():
            box.reject()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def page_index():
    """Where the Cache page stands in the General group"""
    return int(os.environ.get("GT_PAGE", "4"))


QtCore.QTimer.singleShot(1500, run)
