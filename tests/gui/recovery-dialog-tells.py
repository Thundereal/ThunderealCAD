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

A second session is left with one of its two attached files damaged, and was
recovered already, as far as it goes: its folder is kept, and the dialog
offered it at every start like one nobody had looked at. Now it is marked.

A third folder is what a recovery leaves whose process ended while it was
taking the old folder away: the log renamed, some of the files still there.

Claims:
  - that third folder is not offered, and is cleaned away;
  - the dialog comes up with the session, ticked, and with the one recovered
    in part, not ticked, which says so, and when, and which file was missing;
  - "Start Recovery" brings a box that says nothing was lost and names the
    folder;
  - the row says "Failed to recover", its tool tip the same;
  - the folder has every file it had, and no document is left open;
  - with nothing in the way, that folder gives the document back.
"""
import hashlib
import os
import random
import shutil
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"tries": 0, "box": None}
DEAD = 99999001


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


def content(i):
    """1.2 MB that do not compress: a segment of the blob store for each"""
    return random.Random(i).randbytes(1200000)


def crashed(label, count):
    """The folder a session of `label` with `count` attached files left"""
    cache = FreeCAD.getUserCachePath()
    exe = FreeCAD.ConfigGet("ExeName") or "FreeCAD"
    doc = FreeCAD.newDocument(label)
    doc.UndoMode = 1
    for i in range(count):
        attached = os.path.join(OUT, "attached%d.bin" % i)
        with open(attached, "wb") as f:
            f.write(content(i))
        doc.openTransaction("make %d" % i)
        obj = doc.addObject("App::FeaturePython", "Holder%d" % i)
        obj.addProperty("App::PropertyString", "Note")
        obj.addProperty("App::PropertyFileIncluded", "File")
        obj.Note = "unsaved"
        obj.File = attached
        doc.commitTransaction()
        time.sleep(1.5)   # the log's worker writes what was committed, a segment each
    home = os.path.join(cache, "%s_Doc_crashed%s_abcdef_%d" % (exe, label.lower(), DEAD))
    os.makedirs(home)
    for sub in ("history", "blobs"):
        if os.path.isdir(os.path.join(doc.TransientDir, sub)):
            shutil.copytree(os.path.join(doc.TransientDir, sub), os.path.join(home, sub))
    FreeCAD.closeDocument(doc.Name)
    with open(os.path.join(cache, "%s_%d.lock" % (exe, DEAD)), "w", encoding="utf-8"):
        pass
    return home


def leave_behind():
    part = crashed("Housing", 2)
    blobs = os.path.join(part, "blobs")
    want = hashlib.sha1(content(1)).hexdigest().encode()
    for name in os.listdir(blobs):
        with open(os.path.join(blobs, name), "r+b") as f:
            if want in f.read():
                f.truncate(1000)
    doc = FreeCAD.recoverDocument(part)
    STATE["lost"] = [o.Name for o in doc.Objects if not (o.File and os.path.exists(o.File))]
    FreeCAD.closeDocument(doc.Name)
    STATE["part"] = part
    half = os.path.join(FreeCAD.getUserCachePath(), "%s_Doc_retired_abcdef_%d"
                        % (FreeCAD.ConfigGet("ExeName") or "FreeCAD", DEAD))
    os.makedirs(os.path.join(half, "history"))
    os.makedirs(os.path.join(half, "blobs"))
    for name in ("history/log.db.recovered", "history/log.db-wal", "blobs/seg-3.1"):
        with open(os.path.join(half, name), "wb") as f:
            f.write(b"left")
    STATE["half"] = half
    home = crashed("Bracket", 1)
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
            STATE["plain"] = w.textFormat() == QtCore.Qt.PlainText
            w.grab().save(os.path.join(OUT, "box.png"))
            w.accept()
            return
    if STATE["tries"] < 400:
        STATE["tries"] += 1
        QtCore.QTimer.singleShot(100, answer_box)


def run(dlg):
    tree = dlg.findChild(QtWidgets.QTreeWidget)
    rows = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    rows.sort(key=lambda r: r.text(0))
    names = [r.text(0) for r in rows]
    if not check("the dialog lists the session, and the one recovered in part",
                 names == ["Bracket", "Housing"], names):
        return
    for _ in range(50):
        if not os.path.exists(STATE["half"]):
            break
        settle(100)
    check("what a recovery left of a folder it was taking away is cleaned away",
          not os.path.exists(STATE["half"]))
    check("the session is ticked", rows[0].checkState(0) == QtCore.Qt.Checked)
    lost = STATE["lost"]
    check("the case arose: one of the other's two files was missing", len(lost) == 1, lost)
    text, tip = rows[1].text(1), rows[1].toolTip(1)
    check("the one recovered in part is not ticked, and says so",
          rows[1].checkState(0) == QtCore.Qt.Unchecked and "in part" in text, text)
    when = QtCore.QLocale().toString(QtCore.QDate.currentDate(), QtCore.QLocale.ShortFormat)
    check("and when", when in text or when in tip, (when, text, tip[:200]))
    check("and which file was missing", bool(lost) and lost[0] in tip, tip[:300])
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
    check("as plain text: the names in it are the user's", STATE.get("plain"))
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
        obj = doc.getObject("Holder0")
        check("with nothing in the way the session comes back",
              obj is not None and obj.Note == "unsaved" and os.path.getsize(obj.File) == 1200000,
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
