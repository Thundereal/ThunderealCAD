"""Unbind replaces the bound cells with their current values (register 812).

The Bind dialog's Unbind removed the binding rule but left the cells as
live formulas (=Src.A1 ...) that kept following the source. The user's
ruling: Unbind replaces each bound cell with its current value, as a plain
value with its unit, in one undo step; formats are kept; binding again
works as before.

Checks, for a binding and for its hiddenref variant (Dst.B1:B3 bound to
Src.A1:A3, B2 bold):

  - after Unbind, B1:B3 hold values equal to what they showed, no longer
    refer to Src or follow it, and can be set;
  - B2 is still bold;
  - one Undo brings back the binding and the formulas;
  - binding again makes the cells follow Src again.

Scored against main 9c0f9a8732: the cells stay =Src.A1 ... and follow.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + ("" if detail == "" else " (%s)" % (detail,)))


def settle(n=10):
    for _ in range(n):
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.02)


def run():
    try:
        import Spreadsheet  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()

        for kind, path, expr in (
            ("Bind", ".cells.Bind.B1.B3", "tuple(Src.cells, <<A1>>, <<A3>>)"),
            (
                "hiddenref",
                ".cells.BindHiddenRef.B1.B3",
                "hiddenref(tuple(Src.cells, <<A1>>, <<A3>>))",
            ),
        ):
            doc = FreeCAD.newDocument("SheetUnbind")
            doc.UndoMode = 1
            src = doc.addObject("Spreadsheet::Sheet", "Src")
            for i, v in enumerate(("10 mm", "=1/3 mm", "text here"), 1):
                src.set("A%d" % i, v)
            dst = doc.addObject("Spreadsheet::Sheet", "Dst")
            dst.setStyle("B2", "bold")
            dst.setExpression(path, expr)
            doc.recompute()
            doc.clearUndos()
            before = [str(getattr(dst, c)) for c in ("B1", "B2", "B3")]
            bound = [dst.getContents(c) for c in ("B1", "B2", "B3")]
            dst.ViewObject.doubleClicked()
            settle(20)
            table = None
            for w in mw.findChildren(QtWidgets.QTableView):
                if w.isVisible() and w.metaObject().className().endswith("SheetTableView"):
                    table = w
            model = table.model()
            sm = table.selectionModel()
            sm.setCurrentIndex(model.index(0, 1), QtCore.QItemSelectionModel.NoUpdate)
            sm.select(
                QtCore.QItemSelection(model.index(0, 1), model.index(2, 1)),
                QtCore.QItemSelectionModel.ClearAndSelect,
            )
            settle()
            pressed = []

            def unbind():
                w = QtWidgets.QApplication.activeModalWidget()
                if w is None:
                    QtCore.QTimer.singleShot(100, unbind)
                    return
                for b in w.findChildren(QtWidgets.QAbstractButton):
                    if b.text().replace("&", "") == "Unbind":
                        pressed.append(b.text())
                        b.click()
                        return
                w.reject()

            QtCore.QTimer.singleShot(300, unbind)
            for a in table.findChildren(QtGui.QAction):
                if a.text().replace("&", "") == "Bind...":
                    a.trigger()
                    break
            settle(30)
            doc.recompute()
            after = [str(getattr(dst, c)) for c in ("B1", "B2", "B3")]
            contents = [dst.getContents(c) for c in ("B1", "B2", "B3")]
            check("%s: Unbind pressed" % kind, bool(pressed), pressed)
            check("%s: the cells hold what they showed" % kind, after == before, (before, after))
            check(
                "%s: they no longer refer to Src" % kind,
                not any("Src" in c for c in contents),
                contents,
            )
            check(
                "%s: a compound unit's value reads back exactly" % kind,
                dst.B2.Value == src.A2.Value and dst.B2.Unit == src.A2.Unit,
                (repr(dst.B2.Value), repr(src.A2.Value), contents[1]),
            )
            src.set("A1", "99 mm")
            doc.recompute()
            check("%s: they no longer follow Src" % kind, str(dst.B1) == before[0], str(dst.B1))
            check(
                "%s: B2 is still bold" % kind,
                "bold" in (dst.getStyle("B2") or set()),
                dst.getStyle("B2"),
            )
            try:
                dst.set("B3", "editable")
                doc.recompute()
                check("%s: they can be set" % kind, dst.B3 == "editable", dst.B3)
            except Exception as e:
                check("%s: they can be set" % kind, False, e)
            # the edits above go, then the Unbind itself
            names = list(doc.UndoNames)
            while doc.UndoCount and doc.UndoNames[0] != "Unbind cells":
                doc.undo()
            doc.undo()
            doc.recompute()
            check(
                "%s: one Undo brings back the binding and the formulas" % kind,
                [dst.getContents(c) for c in ("B1", "B2", "B3")] == bound
                and path in [p for p, _ in dst.ExpressionEngine],
                ([dst.getContents(c) for c in ("B1", "B2", "B3")], names),
            )
            dst.setExpression(path, None)
            dst.setExpression(path, expr)
            src.set("A1", "42 mm")
            doc.recompute()
            check("%s: bound again, B1 follows Src" % kind, str(dst.B1) == "42.0 mm", str(dst.B1))
            FreeCAD.closeDocument(doc.Name)
            settle()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
