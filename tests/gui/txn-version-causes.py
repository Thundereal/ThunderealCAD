"""The transaction panel's versions say what took each, and every one the user
did not ask for is marked (register 655).

The user, 2026-12-18, of the cadence's mark (342): "the recompute versions
should do the same. the overall policy I gave is to give special name for
non-user initiated saves", and "include 'user save' as one of the reason".
On their stage 22 the scanner file showed four versions none of which was a
save -- the open's and three for the workers -- and none marked.

An embedded log, a document saved and opened again. Claims, state only,
each read in the Versions list and its row's tooltip:
  - the version the open took reads "*N", its tooltip first "Auto saved:
    when the file was opened";
  - the Snapshot button's, a save's, Save to History's and Python's
    snapshotTransactionLog's read "N", their tooltip first "Saved by you";
  - a saved copy's reads "N", its kind "copy", its tooltip first "A copy saved
    by you" (register 1300);
  - the one a branch switch leaves at the old tip reads "*N", "Auto saved:
    before switching branch".
(The workers' version and one from before the mark: Document.py and
TestWorkerPool.py, through the same LogVersion::takenOnItsOwn().)
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCGROUP = "User parameter:BaseApp/Preferences/Document"

state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def sweep():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            note("INFO box: " + w.text())
            w.close()


SWEEPER = QtCore.QTimer()
SWEEPER.timeout.connect(sweep)
SWEEPER.start(200)


def panel():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def versions_list(log):
    for t in log.findChildren(QtWidgets.QTreeWidget):
        h = t.headerItem()
        if h is not None and h.columnCount() > 1 and h.text(0) == "Num" \
                and h.text(1) == "Kind":
            return t
    return None


def row_of(tree, num):
    for i in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(i)
        if int(item.data(0, QtCore.Qt.UserRole) or 0) == num:
            return item
    return None


def step(doc, name, fn):
    doc.openTransaction(name)
    fn()
    doc.recompute()
    doc.commitTransaction()


def nums(doc):
    return {v["num"] for v in doc.getTransactionVersions()}


def first_line(item):
    tip = item.toolTip(0) if item is not None else ""
    return tip.split("\n")[0] if tip else ""


def shown(tree, num):
    end = time.time() + 15
    while time.time() < end and row_of(tree, num) is None:
        pump(0.3)
    return row_of(tree, num)


def claim(tree, what, num, marked, line):
    item = shown(tree, num)
    if not check("%s: version %s is listed" % (what, num), item is not None):
        return
    text = ("*%d" if marked else "%d") % num
    check("%s: it reads %r" % (what, text), item.text(0) == text, item.text(0))
    check("%s: its tooltip starts %r" % (what, line), first_line(item) == line,
          item.toolTip(0).split("\n")[:2])


def run():
    try:
        # A file with no history in it: its open takes the version of the
        # file as found (as an older format's open does, the user's case)
        FreeCAD.ParamGet(DOCGROUP).SetInt("TransactionLog", 0)
        FreeCAD.ParamGet(DOCGROUP).SetBool("WarnRecomputeOnRestore", False)
        doc = FreeCAD.newDocument("Causes")
        doc.UndoMode = 1
        step(doc, "Make", lambda: doc.addObject("App::FeatureTest", "Obj"))
        path = os.path.join(OUT, "causes.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        pump(0.5)
        FreeCAD.ParamGet(DOCGROUP).SetInt("TransactionLog", 2)
        before = set()
        doc = FreeCAD.openDocument(path)
        pump(1.0)
        step(doc, "After the open", lambda: setattr(doc.Obj, "Integer", 3))
        opened = sorted(nums(doc) - before)
        note("INFO versions %s" % [(v["num"], v.get("cause")) for v in doc.getTransactionVersions()])

        dock, log = panel()
        if not check("the transaction panel is there", log is not None):
            return
        dock.show()
        dock.setFloating(True)
        dock.resize(1300, 700)
        pump(0.5)
        tabs = log.findChild(QtWidgets.QTabWidget)
        for i in range(tabs.count()):
            if tabs.tabText(i).replace("&", "") == "Versions":
                tabs.setCurrentIndex(i)
        tree = versions_list(log)
        if not check("its versions list is there", tree is not None):
            return

        if check("the open took a version", bool(opened), opened):
            claim(tree, "the open", opened[0], True, "Auto saved: when the file was opened")

        # the Snapshot button, pressed
        button = [b for b in log.findChildren(QtWidgets.QPushButton)
                  if b.text().replace("&", "") == "Snapshot"]
        step(doc, "Edit 2", lambda: setattr(doc.Obj, "Integer", 4))
        have = nums(doc)
        if check("the Snapshot button is there", bool(button)):
            button[0].click()
            pump(1.0)
            taken = sorted(nums(doc) - have)
            if check("the Snapshot button took a version", len(taken) == 1, taken):
                claim(tree, "the Snapshot button", taken[0], False, "Saved by you")

        step(doc, "Edit 3", lambda: setattr(doc.Obj, "Integer", 5))
        have = nums(doc)
        doc.save()
        pump(0.5)
        taken = sorted(nums(doc) - have)
        if check("a save took a version", len(taken) == 1, taken):
            claim(tree, "a save", taken[0], False, "Saved by you")

        have = nums(doc)
        doc.saveCopy(os.path.join(OUT, "causes-copy.FCStd"))
        pump(0.5)
        taken = sorted(nums(doc) - have)
        if check("a saved copy took a version", len(taken) == 1, taken):
            claim(tree, "a saved copy", taken[0], False, "A copy saved by you")
            item = row_of(tree, taken[0])
            check("a saved copy: its kind is 'copy'", item is not None and item.text(1) == "copy",
                  item and item.text(1))

        step(doc, "Edit 4", lambda: setattr(doc.Obj, "Integer", 6))
        have = nums(doc)
        FreeCADGui.runCommand("Std_SaveToHistory")
        pump(1.0)
        taken = sorted(nums(doc) - have)
        if check("Save to History took a version", len(taken) == 1, taken):
            claim(tree, "Save to History", taken[0], False, "Saved by you")

        step(doc, "Edit 5", lambda: setattr(doc.Obj, "Integer", 7))
        num = doc.snapshotTransactionLog()
        pump(0.5)
        claim(tree, "Python's snapshotTransactionLog", num, False, "Saved by you")

        step(doc, "Edit 6", lambda: setattr(doc.Obj, "Integer", 8))
        have = nums(doc)
        doc.createTransactionBranch("side")
        pump(1.0)
        causes = {v["num"]: v.get("cause") for v in doc.getTransactionVersions()}
        taken = sorted(n for n in nums(doc) - have if causes.get(n) != "user")
        note("INFO the branch switch took %s" % [(n, causes.get(n)) for n in sorted(nums(doc) - have)])
        if check("the branch switch took a version at the tip it left", len(taken) >= 1, taken):
            claim(tree, "the branch switch", taken[0], True, "Auto saved: before switching branch")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    FreeCAD.ParamGet(DOCGROUP).RemBool("WarnRecomputeOnRestore")
    FreeCAD.ParamGet(DOCGROUP).RemInt("TransactionLog")
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
