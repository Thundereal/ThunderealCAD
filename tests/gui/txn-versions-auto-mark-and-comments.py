"""The transaction panel's versions: the automatic ones marked, one tooltip
for a row, and a comment on a version (registers 342 and 344).

The user, 342: "how about prefix with a *" -- a version the cadence took
(every N commits, or the autosave interval) read like a save; "show tooltip
to combine all the column informations to spare the user for scrolling, and
show 'Auto saved' for those * versions. watch out for the tooltip length".
344: "is there anyway to add user comments to each version" -- a comment,
which keeps an unnamed version from eviction as a name does, and the
version's own size in its tooltip.

An unsaved document, the cadence at 3 commits: three edits take a version,
the Snapshot button one more. Claims, state only:
  - the cadence's version reads "*N" in the Num column, the snapshot "N";
  - the auto row's tooltip, the same on every column: "Auto saved" first,
    then one line per field (Version, Kind, Branch, Seq, Created,
    Document.xml, Entries, Size), no line longer than 80 characters; the
    snapshot's has no "Auto saved";
  - the list has a Comment column;
  - "Edit comment..." from the row's menu, a two-line comment typed in its
    dialog: the version's comment (getTransactionVersions), the column
    shows the first line, the tooltip both;
  - a comment of 12 long lines: the tooltip holds a few of them, each
    clipped to 80 characters, and says there is more.
Pictures for the guide (widget renders, never the screen): the versions
list, and the tooltip of the auto row.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "VersionsMarked"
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


def headers(tree):
    h = tree.headerItem()
    return [h.text(i) for i in range(h.columnCount())]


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


def by_num(doc):
    return {v["num"]: v for v in doc.getTransactionVersions()}


def answer_later(find, act, wait=300):
    """act(w) on the first visible widget find() gives, from a timer"""
    def go():
        w = find()
        if w is None:
            QtCore.QTimer.singleShot(100, go)
            return
        try:
            act(w)
        except Exception:
            note("ABORT in answer " + traceback.format_exc().replace("\n", " | "))
    QtCore.QTimer.singleShot(wait, go)


def shown_menu():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMenu) and w.isVisible():
            return w
    return None


def shown_dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QInputDialog) and w.isVisible():
            return w
    return None


def edit_comment(tree, item, text):
    """the row's menu, "Edit comment...", `text` typed into the dialog and
    OK; the menu's entries"""
    seen = {}

    def on_menu(menu):
        seen["menu"] = [a.text().replace("&", "") for a in menu.actions() if a.text()]
        for a in menu.actions():
            if a.text().replace("&", "").startswith("Edit comment"):
                answer_later(shown_dialog, on_dialog)
                # chosen as a user chooses it: exec() returns it
                menu.setActiveAction(a)
                QtTest.QTest.keyClick(menu, QtCore.Qt.Key_Return)
                return
        menu.close()

    def on_dialog(dialog):
        seen["dialog"] = dialog.labelText()
        dialog.setTextValue(text)
        dialog.accept()

    answer_later(shown_menu, on_menu)
    rect = tree.visualItemRect(item)
    tree.customContextMenuRequested.emit(rect.center())
    pump(1.5)
    return seen


def lines(tip):
    return tip.split("\n") if tip else []


def run():
    try:
        FreeCAD.ParamGet(DOCGROUP).SetInt("TransactionLog", 2)
        FreeCAD.ParamGet(DOCGROUP).SetInt("TransactionLogSnapshotTransactions", 3)
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        made = {}
        step(doc, "Make", lambda: made.setdefault("box", doc.addObject("Part::Box", "Box")))
        box = made["box"]
        for i in range(3):
            step(doc, "Taller %d" % i, lambda i=i: setattr(box, "Height", 11 + i))
        FreeCAD.ParamGet(DOCGROUP).SetInt("TransactionLogSnapshotTransactions", 200)
        snap = doc.snapshotTransactionLog()
        held = by_num(doc)
        note("INFO versions %s" % {n: (v.get("cause"), v["kind"]) for n, v in held.items()})
        # the cadence's: the one before the snapshot
        before = [n for n in held if n < snap]
        if not check("the cadence took a version before the snapshot", len(before) == 1,
                     sorted(held)):
            return
        auto = before[0]
        check("... marked auto in the store, the snapshot not",
              held[auto].get("cause") == "auto" and held[snap].get("cause") == "user",
              (held[auto].get("cause"), held[snap].get("cause")))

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
        end = time.time() + 15
        while time.time() < end and (row_of(tree, auto) is None or row_of(tree, snap) is None):
            pump(0.3)
        a, s = row_of(tree, auto), row_of(tree, snap)
        if not check("both versions are listed", a is not None and s is not None):
            return
        check("the auto version reads '*%d', the snapshot '%d'" % (auto, snap),
              a.text(0) == "*%d" % auto and s.text(0) == str(snap), (a.text(0), s.text(0)))

        tips = {a.toolTip(c) for c in range(tree.columnCount())}
        tip = a.toolTip(0)
        note("INFO the auto row's tooltip:\n" + tip)
        fields = ("Version", "Kind", "Branch", "Seq", "Created", "Document.xml", "Entries",
                  "Size")
        # the first line says what took it (655): "Auto saved: ..."
        check("the auto row's tooltip: 'Auto saved' first, a line for each field, the same "
              "on every column",
              len(tips) == 1 and lines(tip)[:1] and lines(tip)[0].startswith("Auto saved")
              and all(any(l.startswith(f + ":") for l in lines(tip)) for f in fields),
              (len(tips), lines(tip)))
        check("... no line longer than 80 characters",
              bool(tip) and max(len(l) for l in lines(tip)) <= 80,
              max((len(l) for l in lines(tip)), default=0))
        check("the snapshot's tooltip has no 'Auto saved'",
              bool(s.toolTip(0)) and "Auto saved" not in s.toolTip(0), s.toolTip(0))
        check("the list has a Comment column", "Comment" in headers(tree), headers(tree))

        seen = edit_comment(tree, a, "before the fillets\nthe second line")
        note("INFO the menu %s; the dialog said %r" % (seen.get("menu"), seen.get("dialog")))
        pump(1.0)
        a = row_of(tree, auto)
        col = headers(tree).index("Comment") if "Comment" in headers(tree) else -1
        check("'Edit comment...' writes the version's comment",
              by_num(doc).get(auto, {}).get("comment") == "before the fillets\nthe second line",
              by_num(doc).get(auto, {}).get("comment"))
        check("... the column shows its first line, the tooltip both",
              a is not None and col >= 0 and a.text(col) == "before the fillets"
              and "before the fillets" in a.toolTip(0) and "the second line" in a.toolTip(0),
              (a and col >= 0 and a.text(col), a and a.toolTip(0)))

        long_text = "\n".join(("line %d " % i) + "x" * 200 for i in range(12))
        if hasattr(doc, "commentTransactionVersion"):
            doc.commentTransactionVersion(snap, long_text)
        pump(1.5)
        s = row_of(tree, snap)
        tip = s.toolTip(0) if s is not None else ""
        shown = [l for l in lines(tip) if l.lstrip().startswith("line ")]
        check("a long comment: a few of its lines in the tooltip, each clipped to 80, and "
              "more said",
              0 < len(shown) <= 4 and max(len(l) for l in lines(tip)) <= 80 and "..." in tip,
              (len(shown), max((len(l) for l in lines(tip)), default=0)))

        pics = os.path.join(OUT, "pics")
        os.makedirs(pics, exist_ok=True)
        tree.grab().save(os.path.join(pics, "versions-list.png"))
        a = row_of(tree, auto)
        if a is not None:
            at = tree.viewport().mapToGlobal(tree.visualItemRect(a).center())
            QtWidgets.QToolTip.showText(at, a.toolTip(0), tree.viewport())
            pump(0.5)
            for w in QtWidgets.QApplication.topLevelWidgets():
                if w.isVisible() and w.metaObject().className() == "QTipLabel":
                    w.grab().save(os.path.join(pics, "versions-tooltip.png"))
            QtWidgets.QToolTip.hideText()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    FreeCAD.ParamGet(DOCGROUP).RemInt("TransactionLogSnapshotTransactions")
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
