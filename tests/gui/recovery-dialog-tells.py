"""A recovery that fails says so in words, and the session stays to recover.

Register 857. The Document Recovery dialog wrote "Failed to recover" in the
row and the reason in its tool tip, read only by who points at it; and the
session was gone with the failure (src/Mod/Test/CrashRecovery.py has that
half). Now what the recovery says is shown: that nothing was lost, and which
folder has it.

The dialog comes up by itself at start-up when a session left documents
behind. This script runs before that check and leaves one: a document made
here, its transient folder copied as a dead process's, with that process's
lock file. FC_RECOVERY_TEST makes the recovery fail once the document is
rebuilt.

Claims:
  - the dialog comes up with the session, ticked;
  - "Start Recovery" brings a box that says nothing was lost and names the
    folder;
  - the row says "Failed to recover", its tool tip the same;
  - the folder has every file it had, and no document is left open;
  - with nothing in the way, that folder gives the document back.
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
STATE = {"tries": 0, "box": None}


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
    return sorted(os.path.relpath(os.path.join(r, n), path)
                  for r, _d, names in os.walk(path) for n in names
                  if not n.startswith("log.db-"))   # SQLite's own, folded in when looked at


def leave_behind():
    cache = FreeCAD.getUserCachePath()
    exe = FreeCAD.ConfigGet("ExeName") or "FreeCAD"
    attached = os.path.join(OUT, "attached.bin")
    with open(attached, "wb") as f:
        f.write(bytes(range(256)) * 1200)
    doc = FreeCAD.newDocument("Bracket")
    doc.UndoMode = 1
    doc.openTransaction("make")
    obj = doc.addObject("App::FeaturePython", "Holder")
    obj.addProperty("App::PropertyString", "Note")
    obj.addProperty("App::PropertyFileIncluded", "File")
    obj.Note = "unsaved"
    obj.File = attached
    doc.commitTransaction()
    time.sleep(1.5)   # the log's worker writes what was committed
    dead = 99999001
    home = os.path.join(cache, "%s_Doc_crashedbracket_abcdef_%d" % (exe, dead))
    os.makedirs(home)
    for sub in ("history", "blobs"):
        if os.path.isdir(os.path.join(doc.TransientDir, sub)):
            shutil.copytree(os.path.join(doc.TransientDir, sub), os.path.join(home, sub))
    FreeCAD.closeDocument(doc.Name)
    with open(os.path.join(cache, "%s_%d.lock" % (exe, dead)), "w", encoding="utf-8"):
        pass
    STATE["home"] = home
    STATE["had"] = files(home)
    os.environ["FC_RECOVERY_TEST"] = "fail:rebuilt"


def dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.isVisible() and w.metaObject().className() == "Gui::Dialog::DocumentRecovery":
            return w
    return None


def answer_box():
    """What the box says, and its OK"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            STATE["box"] = w.text()
            w.grab().save(os.path.join(OUT, "box.png"))
            w.accept()
            return
    if STATE["tries"] < 400:
        STATE["tries"] += 1
        QtCore.QTimer.singleShot(100, answer_box)


def run(dlg):
    tree = dlg.findChild(QtWidgets.QTreeWidget)
    rows = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    check("the dialog lists the session, ticked",
          len(rows) == 1 and rows[0].text(0) == "Bracket"
          and rows[0].checkState(0) == QtCore.Qt.Checked, [r.text(0) for r in rows])
    start = [b for b in dlg.findChildren(QtWidgets.QPushButton)
             if b.text().replace("&", "") == "Start Recovery"][0]
    STATE["tries"] = 0
    QtCore.QTimer.singleShot(100, answer_box)
    start.click()
    settle(300)
    dlg.grab().save(os.path.join(OUT, "dialog.png"))
    said = STATE["box"] or ""
    home = STATE["home"]
    check("a box says that nothing was lost", "Nothing was lost" in said, said)
    check("and names the folder", os.path.basename(home) in said)
    check("the row says it failed, and its tool tip why",
          rows[0].text(1) == "Failed to recover" and "Nothing was lost" in rows[0].toolTip(1),
          (rows[0].text(1), rows[0].toolTip(1)[:80]))
    left = files(home) if os.path.isdir(home) else None
    check("the folder has every file it had", left == STATE["had"] and len(left) >= 2,
          (left, STATE["had"]))
    check("no document is left open", not FreeCAD.listDocuments(), list(FreeCAD.listDocuments()))
    del os.environ["FC_RECOVERY_TEST"]
    if os.path.isdir(home):
        doc = FreeCAD.recoverDocument(home)
        obj = doc.getObject("Holder")
        check("with nothing in the way the session comes back",
              obj is not None and obj.Note == "unsaved" and os.path.getsize(obj.File) == 307200,
              obj and (obj.Note, obj.File))
        check("and the folder is gone", not os.path.exists(home))
    else:
        check("with nothing in the way the session comes back", False, "no folder")


def poll():
    dlg = dialog()
    if dlg is None:
        STATE["tries"] += 1
        if STATE["tries"] > 100:
            check("the recovery dialog comes up at start-up", False, "not in 20 s")
            finish()
            return
        QtCore.QTimer.singleShot(200, poll)
        return
    try:
        run(dlg)
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    dlg.reject()
    QtCore.QTimer.singleShot(500, finish)


def finish():
    # a box of any kind left up would wait on the screen
    for _ in range(3):
        w = QtWidgets.QApplication.activeModalWidget()
        if w is None:
            break
        w.reject() if hasattr(w, "reject") else w.close()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


try:
    leave_behind()
except Exception:
    note("ABORT in leave_behind: " + traceback.format_exc().replace("\n", " | "))
QtCore.QTimer.singleShot(1500, poll)
