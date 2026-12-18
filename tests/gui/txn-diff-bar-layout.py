"""The transaction panel's 3D-view comparison is one line docked at the bottom, two at a
side, and says its one pair instead of offering a combo of one (register 649 item 13).

The user, verbatim: "since we've added checkbox 'Show in the 3D view', why do we still
keep the combobox with just one item 'Before against after'? also, change the title
'Objects:' to let user understand this section is for showing diff in 3d view. Also
think of a better layout for the relvant widgets. right now when docked in bottom, it's
wasting vertical space."

A document with a step; the Transaction log panel docked at the bottom of a wide main
window, then at its right side. Judged by where the bar's parts are laid out and the
bar's own height (and pictures of it, its own drawing, never the screen). Claims:
  1. the box is the section's title, "Compare in the 3D view:"; the objects are "Of:",
     after the compare controls;
  2. with one pair there is no combo: the pair's name is said after the box;
  3. docked at the bottom, the bar is one line: the compare controls, the objects and
     the status side by side, the bar no higher than its highest part;
  4. the status ends the objects' line, taking the rest of it;
  5. docked at a side, the bar is two lines at most: the objects under the compare
     controls, the bar no higher than the two.
The merge dialog keeps its combo of pairs (save-merges-another-process).
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DiffBarLayout"
state = {"done": False}


def note(msg):
    with open(RESULT, "a") as f:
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


def at(widget, bar):
    """`widget`'s rectangle in the bar's coordinates"""
    return QtCore.QRect(widget.mapTo(bar, QtCore.QPoint(0, 0)), widget.size())


def parts(bar):
    box = bar.findChild(QtWidgets.QCheckBox, "diffInView")
    add = bar.findChild(QtWidgets.QPushButton, "diffAdd")
    status = bar.findChild(QtWidgets.QLabel, "diffStatus")
    return box, add, status


def run():
    try:
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        doc.openTransaction("A box")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        dock, log = panel()
        if not check("the transaction panel is there", log is not None):
            return
        mw().showNormal()
        mw().resize(1500, 950)
        dock.setFloating(False)
        mw().addDockWidget(QtCore.Qt.BottomDockWidgetArea, dock)
        dock.show()
        # the bottom's width, as the user's: the other docks there tabbed
        # with it, not beside it
        for d in mw().findChildren(QtWidgets.QDockWidget):
            if d is not dock and d.isVisible() and not d.isFloating() \
                    and mw().dockWidgetArea(d) == QtCore.Qt.BottomDockWidgetArea:
                mw().tabifyDockWidget(dock, d)
        dock.raise_()
        pump(1.5)
        bar = log.findChild(QtWidgets.QWidget, "TransactionDiffBar")
        if not check("its diff bar is there", bar is not None):
            return
        box, add, status = parts(bar)
        of = [l for l in bar.findChildren(QtWidgets.QLabel) if l.text() == "Of:"]
        pair = bar.findChild(QtWidgets.QComboBox, "diffPair")
        said = bar.findChild(QtWidgets.QLabel, "diffPairText")

        # 1. the titles
        check("1. the box is the section's title, 'Compare in the 3D view:'",
              box is not None and box.text() == "Compare in the 3D view:",
              box.text() if box else None)
        check("1. the objects are 'Of:', after the compare controls", bool(of)
              and (at(of[0], bar).left() > at(box, bar).left() or at(of[0], bar).top()
                   > at(box, bar).top()), [l.text() for l in bar.findChildren(QtWidgets.QLabel)])

        # 2. one pair, said
        check("2. with one pair, no combo", pair is not None and not pair.isVisible(),
              pair.isVisible() if pair else None)
        check("2. ... the pair's name said after the box", said is not None
              and said.isVisible() and bool(said.text()) and said.width() > 20,
              (said.text(), said.width()) if said else None)

        # 3, 4. docked at the bottom
        note("INFO the parts ask for %d and %d at least, the bar is %d wide"
             % (box.parentWidget().sizeHint().width(),
                add.parentWidget().minimumSizeHint().width(), bar.width()))
        b, a, s = at(box, bar), at(add, bar), at(status, bar)
        highest = max(box.parentWidget().height(), add.parentWidget().height())
        note("INFO bottom: bar %dx%d; box %s, Add %s, status %s; parts %d/%d high"
             % (bar.width(), bar.height(), b, a, s, box.parentWidget().height(),
                add.parentWidget().height()))
        bar.grab().save(os.path.join(OUT, "bar-bottom.png"))
        check("3. docked at the bottom, one line: the objects beside the compare controls",
              abs(a.center().y() - b.center().y()) <= 4 and a.left() > b.right(), (b, a))
        check("3. ... the bar no higher than its highest part", bar.height() <= highest + 2,
              (bar.height(), highest))
        check("4. the status ends the objects' line, taking the rest of it",
              abs(s.center().y() - a.center().y()) <= 4 and s.left() > a.right()
              and s.right() >= bar.width() - 12, (s, a, bar.width()))

        # 5. docked at a side
        mw().addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
        mw().resizeDocks([dock], [480], QtCore.Qt.Horizontal)
        pump(1.5)
        b, a, s = at(box, bar), at(add, bar), at(status, bar)
        two = box.parentWidget().height() + add.parentWidget().height()
        note("INFO side: bar %dx%d; box %s, Add %s, status %s" % (bar.width(), bar.height(),
                                                                  b, a, s))
        bar.grab().save(os.path.join(OUT, "bar-side.png"))
        check("5. docked at a side, two lines: the objects under the compare controls",
              a.top() >= b.bottom(), (b, a))
        check("5. ... the bar no higher than the two", bar.height() <= two + 10,
              (bar.height(), two))
        check("5. ... the status still on the objects' line",
              abs(s.center().y() - a.center().y()) <= 4, (s, a))
        check("5. ... the pair's name still said", said.isVisible() and said.width() > 20,
              said.width())
        mw().addDockWidget(QtCore.Qt.BottomDockWidgetArea, dock)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
