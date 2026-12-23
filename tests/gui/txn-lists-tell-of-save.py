# SPDX-License-Identifier: LGPL-2.1-or-later
"""The transaction panel shows a save as soon as it is done (966).

A save writes a row and a version into the log, but the panel's lists took them in only with
the next step: after Save the list ended with the step before it. Claims, for a save as and a
snapshot from Python and for the Save command: with no step after it, its row is the newest in
the Transactions tab, and the Versions tab has one version more.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def lists(log):
    """The kinds in the Transactions tab, newest first, and the Versions tab's rows"""
    kinds, versions = None, None
    for t in log.findChildren(QtWidgets.QTreeView):
        m = t.model()
        heads = [str(m.headerData(c, Qt.Horizontal)) for c in range(m.columnCount())]
        if "Inverts" in heads and not t.isColumnHidden(heads.index("Kind")):
            kinds = [m.index(r, heads.index("Kind")).data() for r in range(m.rowCount())]
        elif "Schema" in heads:
            versions = m.rowCount()
    return kinds, versions


def run():
    doc = None
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        mw = FreeCADGui.getMainWindow()
        dock = next(d for d in mw.findChildren(QtWidgets.QDockWidget) if d.widget() is not None
                    and d.widget().metaObject().className() == "Gui::DockWnd::TransactionLogView")
        dock.show()
        dock.raise_()
        doc = FreeCAD.newDocument("Saves")
        doc.UndoMode = 1
        QTest.qWait(800)
        box = None
        for what, kind, act in (
                ("save as", "save", lambda: doc.saveAs(os.path.join(OUT, "Saves.FCStd"))),
                ("the Save command", "save", lambda: FreeCADGui.runCommand("Std_Save")),
                ("a snapshot", "snapshot", lambda: doc.snapshotTransactionLog())):
            doc.openTransaction("Before " + what)
            box = box or doc.addObject("Part::Box", "Box")
            box.Length = box.Length.Value + 1
            doc.commitTransaction()
            doc.recompute()
            QTest.qWait(1000)
            _kinds, before = lists(dock.widget())
            act()
            QTest.qWait(1500)
            kinds, after = lists(dock.widget())
            logged = [r["kind"] for r in doc.getTransactionLog()]
            check("%s: the log has its row" % what, logged[-1] == kind, logged)
            check("%s: the panel shows it" % what, kinds and kinds[0] == kind, kinds)
            check("%s: and its version" % what,
                  before is not None and after == before + 1, (before, after))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if doc is not None:
            FreeCAD.closeDocument(doc.Name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
