# SPDX-License-Identifier: LGPL-2.1-or-later
"""The transaction panel docked at a side can be made narrow, and grows no line for it (957).

The user, verbatim: "right now transaction panel is docked on right side and this is the
minimum size, which is too wide. check what stops it to get narrower". Its line "Compare
in the 3D view" laid its five controls side by side and was the panel's least width, 566 px.
A line more was no way out: the panel has no scroll bar of its own, so the panes above would
pay for it ("less desired").

A document with steps, the panel docked at the right of a wide window. Claims:
  1. its least width is no more than LEAST;
  2. docked 566, 300 and at its least, the bar at the bottom is in two lines at most (docked
     700 it is in one or in two, by the machine's font): no line more;
  3. what has no room is under the row's ">>" button, the controls themselves, by a click
     and by Tab and Space, and works there: "Differences only" is set, the slider moves,
     Escape closes and everything is back when the panel is wider;
  4. the comparison on, with its box out of sight: the button is drawn pressed and its
     tooltip says so; off, neither;
  5. the filter and "Snapshot" stay at every width; "Resolve pending" is gone, and "pending"
     from the status with it: every commit's values are stored with it since the log's phase 7,
     so it had nothing to do (the user, asked: "yes to both");
  6. the status is one line at every width -- it wrapped into four, and the panes paid -- cut
     short, all of it in its tooltip and to be copied from its menu. The log's file, which
     had a line of its own below it, ends the tooltip.
Pictures narrow-<width>.png of the panel, its own drawing, go to notes.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt
# dell measured 566 before, and reckoned with some 200 after; the Mac's own style and fonts
# are wider than Windows' and Linux'
LEAST = 260


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(ms):
    QTest.qWait(ms)


def mw():
    return FreeCADGui.getMainWindow()


def panel():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def row(log, name):
    return log.findChild(QtWidgets.QWidget, name)


def more(r):
    return r.findChild(QtWidgets.QToolButton, "ControlRowMore")


def popup():
    w = QtWidgets.QApplication.activePopupWidget()
    return w if w is not None and w.objectName() == "ControlRowPopup" else None


def whole(w, r):
    """`w` is shown in the row `r`, whole"""
    if not w.isVisible() or not r.isAncestorOf(w):
        return False
    x = w.mapTo(r, QtCore.QPoint(0, 0)).x()
    return x >= 0 and x + w.width() <= r.width() + 1


def wide(dock, width):
    mw().resizeDocks([dock], [width], Qt.Horizontal)
    pump(700)
    return dock.width()


def close_popup():
    p = popup()
    if p is not None:
        QTest.keyClick(p, Qt.Key_Escape)
        pump(400)


def edit(doc, length):
    doc.openTransaction("Length %g" % length)
    doc.Box.Length = length
    doc.recompute()
    doc.commitTransaction()
    pump(600)


def narrow(dock, log):
    least = log.minimumSizeHint().width()
    check("1. docked at a side its least width is no more than %d" % LEAST, least <= LEAST, least)
    buttons = [b.text() for b in log.findChildren(QtWidgets.QPushButton)]
    check("5. 'Resolve pending' is gone", "Resolve pending" not in buttons, buttons)
    compare, status = row(log, "diffCompareRow"), log.findChild(QtWidgets.QLabel, "logStatus")
    bar = row(log, "TransactionDiffBar")
    if not check("the comparison's row and the status are there",
                 compare is not None and status is not None, (compare, status)):
        return
    check("5. and nothing is said of pending", "pending" not in status.text(), status.text())
    names = ("diffInView", "diffPairText", "diffMode", "diffPosition", "diffOnly")
    controls = [log.findChild(QtWidgets.QWidget, n) for n in names]
    snapshot = next(b for b in log.findChildren(QtWidgets.QPushButton) if b.text() == "Snapshot")
    field = log.findChild(QtWidgets.QLineEdit)
    got = wide(dock, 700)
    one = status.height()
    line = log.findChild(QtWidgets.QPushButton, "diffAdd").height()
    check("3. docked %d: every control in its row, no button" % got,
          all(whole(c, compare) for c in controls) and not more(compare).isVisible(),
          [n for n, c in zip(names, controls) if not whole(c, compare)])
    log.grab().save(os.path.join(OUT, "narrow-700.png"))
    for asked in (566, 300, 1):
        got = wide(dock, asked)
        what = "%d" % got if asked > 1 else "at its least, %d" % got
        out = [n for n, c in zip(names, controls) if not whole(c, compare)]
        note("INFO docked %s: bar %dx%d; under the button: %s; the filter %d wide, the status "
             "%dx%d" % (what, bar.width(), bar.height(), out, field.width(), status.width(),
                        status.height()))
        # Two lines and the gap between them; a third would make it three and more
        check("2. docked %s: no line more" % what, bar.height() < 2.5 * line,
              (bar.height(), line))
        check("6. docked %s: the status is one line, all of it in its tooltip" % what,
              status.height() == one and status.toolTip().split("\n")[0] == status.text(),
              (status.height(), one, status.toolTip()))
        check("3. docked %s: what has no room is under the button, and only then" % what,
              bool(out) == more(compare).isVisible(), (out, more(compare).isVisible()))
        check("5. docked %s: the filter and Snapshot are whole" % what,
              whole(snapshot, log) and whole(field, log) and field.width() >= 40,
              (snapshot.geometry(), field.geometry()))
        log.grab().save(os.path.join(OUT, "narrow-%s.png" % ("least" if asked == 1 else asked)))
    copy = [a for a in status.actions() if a.objectName() == "copyLogStatus"]
    check("6. its text is copied from its menu", len(copy) == 1 and copy[0].isEnabled(),
          [a.text() for a in status.actions()])
    check("6. the log's file has no line of its own, and ends the tooltip",
          status.toolTip().endswith("log.db")
          and not [w.text() for w in log.findChildren(QtWidgets.QLabel) if "log.db" in w.text()],
          status.toolTip())
    check("6. one version is '1 version'", ", 1 version," in status.text(), status.text())
    in_the_popup(dock, log, compare, controls)
    told(log, compare)
    got = wide(dock, 700)
    check("3. docked %d again: every control is back, no button" % got,
          all(whole(c, compare) for c in controls) and not more(compare).isVisible(),
          [n for n, c in zip(names, controls) if not whole(c, compare)])


def in_the_popup(dock, log, compare, controls):
    _box, _said, _mode, slider, only = controls
    wide(dock, 300)
    QTest.mouseClick(more(compare), Qt.LeftButton)
    pump(400)
    p = popup()
    if not check("3. a click opens the button's popup", p is not None):
        return
    p.grab().save(os.path.join(OUT, "popup-compare.png"))
    check("3. ... with the controls themselves", p.isAncestorOf(only) and p.isAncestorOf(slider),
          [c.objectName() for c in controls if p.isAncestorOf(c)])
    was = only.isChecked()
    QTest.mouseClick(only, Qt.LeftButton, Qt.NoModifier, QtCore.QPoint(8, only.height() // 2))
    slider.setFocus()
    at = slider.value()
    QTest.keyClick(slider, Qt.Key_Left)
    pump(300)
    check("3. ... and they work: Differences only by a click, the slider by a key",
          only.isChecked() != was and slider.value() < at, (only.isChecked(), slider.value(), at))
    close_popup()
    check("3. Escape closes it", popup() is None)
    b = more(compare)
    check("3. the button is in the tab order", bool(b.focusPolicy() & Qt.TabFocus))
    b.setFocus()
    QTest.keyClick(b, Qt.Key_Space)
    pump(400)
    p = popup()
    focus = QtWidgets.QApplication.focusWidget()
    check("3. Space opens it, the focus on a control in it",
          p is not None and focus is not None and p.isAncestorOf(focus),
          focus.objectName() if focus else None)
    close_popup()


def told(log, compare):
    box = log.findChild(QtWidgets.QCheckBox, "diffInView")
    b = more(compare)
    was = box.isChecked()
    compare.setMaximumWidth(120)
    pump(500)
    try:
        if not check("4. the row 120 wide: the box itself is under the button",
                     not whole(box, compare) and b.isVisible(), compare.width()):
            return
        for on in (True, False):
            box.setChecked(on)
            pump(400)
            check("4. the comparison %s, its box out of sight: the button %s" % (
                      "on" if on else "off", "is pressed and says so" if on else "is not"),
                  b.isChecked() == on and ("Compare in the 3D view is on" in b.toolTip()) == on,
                  (b.isChecked(), b.toolTip()))
            compare.grab().save(os.path.join(OUT, "told-%s.png" % ("on" if on else "off")))
        box.setChecked(True)
        QTest.mouseClick(b, Qt.LeftButton)
        pump(400)
        opened = popup() is not None
        close_popup()
        check("4. a click still opens the popup, and the button is pressed as before",
              opened and b.isChecked(), (opened, b.isChecked()))
    finally:
        box.setChecked(was)
        compare.setMaximumWidth(16777215)
        pump(500)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        doc = FreeCAD.newDocument("Narrow")
        doc.UndoMode = 1
        doc.openTransaction("A box")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        doc.snapshotTransactionLog()
        dock, log = panel()
        if not check("the transaction panel is there", log is not None):
            return
        mw().showNormal()
        pump(800)
        mw().resize(1600, 950)
        dock.setFloating(False)
        mw().addDockWidget(Qt.RightDockWidgetArea, dock)
        for d in mw().findChildren(QtWidgets.QDockWidget):
            if d is not dock and mw().dockWidgetArea(d) == Qt.RightDockWidgetArea:
                d.hide()
        dock.show()
        pump(1200)
        edit(doc, 12)
        narrow(dock, log)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        close_popup()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
