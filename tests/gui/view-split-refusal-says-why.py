# SPDX-License-Identifier: LGPL-2.1-or-later
"""A split refused for the minimum view cell size says why, each time, where
the one who asked looks (register 413).

oplab's script: Split view right did nothing, no message -- a tiled
sub-window too narrow to split in two cells of 300 x 300. The refusal was
one line in the report view, once in five seconds, and the menu entry
enabled. The user's rule for a refused action (register 405, Delete in an
edit): not greyed, but said, in the status bar and the report view.

Claims, the minimum set above what the view can give:
  - Split view right, twice, and Split view down: no second view, and each
    one says it -- one message per attempt (counted as they are sent: the
    report view folds repeats) -- in the user's words, with the minimum's
    real size; the status bar says the same;
  - the same through the menu entry, which stays enabled;
  - a corner drag refused the same way says it in the status bar only --
    the user (419): a split drag often starts refused, and a report line
    for it is intrusive -- and the release splits nothing;
  - the minimum back down: the split is made, and nothing is said.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SplitRefusal"
Qt = QtCore.Qt
BORDER = 3
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
HEARD = []


def listen(notifier, message, level):
    if "too small to split" in message:
        HEARD.append((level, message.strip()))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.4):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def area():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        if shiboken6.isValid(w) and w.metaObject().className() == "Gui::ViewArea" \
                and w.isVisible():
            return w
    return None


def place(widget):
    """The widget's rectangle in the view area's coordinates"""
    return QtCore.QRect(widget.mapTo(area(), QtCore.QPoint(0, 0)), widget.size())


def cells():
    """The cells on screen, left to right then top to bottom"""
    res = []
    for button in area().findChildren(QtWidgets.QWidget, "ViewAreaMenuButton"):
        cell = button.parentWidget()
        if cell is not None and cell.isVisible():
            res.append(cell)
    res.sort(key=lambda c: (place(c).left(), place(c).top()))
    return res


def rects():
    return [place(c) for c in cells()]


def show(rs):
    return ["%d,%d %dx%d" % (r.left(), r.top(), r.width(), r.height()) for r in rs]


def frames():
    """(operation, frames, kinds) of the drag shown now"""
    for w in area().findChildren(QtWidgets.QWidget, "ViewAreaDragFrames"):
        if w.isVisible():
            return (w.property("operation"), list(w.property("frames") or []),
                    list(w.property("kinds") or []))
    return ("", [], [])


def zone(cell, top_right=True):
    zones = [w for w in cell.findChildren(QtWidgets.QWidget)
             if w.metaObject().className() == "Gui::ViewAreaZone" and w.parentWidget() is cell]
    zones.sort(key=lambda w: w.x())
    return zones[-1] if top_right else zones[0]


def handles():
    """The borders between cells on screen, the longest first"""
    res = [h for h in area().findChildren(QtWidgets.QSplitterHandle)
           if h.isVisible() and h.width() > 0 and h.height() > 0]
    res.sort(key=lambda h: -max(h.width(), h.height()))
    return res


def send(widget, kind, where, button, buttons):
    local = widget.mapFromGlobal(where)
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(local), QtCore.QPointF(where), button, buttons,
                           Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, ev)


class Drag:
    """A drag of a widget, by offsets from the point it was pressed at"""

    def __init__(self, widget):
        self.widget = widget
        self.start = widget.mapToGlobal(widget.rect().center())
        send(widget, QtCore.QEvent.MouseButtonPress, self.start, Qt.LeftButton, Qt.LeftButton)
        self.last = self.start

    def to(self, dx, dy):
        self.last = self.start + QtCore.QPoint(dx, dy)
        send(self.widget, QtCore.QEvent.MouseMove, self.last, Qt.NoButton, Qt.LeftButton)
        settle(0.15)
        return self

    def release(self):
        send(self.widget, QtCore.QEvent.MouseButtonRelease, self.last, Qt.LeftButton,
             Qt.NoButton)
        settle(0.6)


def activate_3d():
    view3d = FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor")[0]
    FreeCADGui.getMainWindow().setActiveWindow(view3d)
    settle(0.1)


def status():
    """what the status bar shows: MainWindow::showMessage writes its own label"""
    bar = FreeCADGui.getMainWindow().statusBar()
    texts = [w.text() for w in bar.findChildren(QtWidgets.QLabel) if w.isVisible() and w.text()]
    return " | ".join(texts + ([bar.currentMessage()] if bar.currentMessage() else []))


def menu_action(name):
    for a in FreeCADGui.getMainWindow().findChildren(QtGui.QAction):
        if a.objectName() == name or a.data() == name:
            return a
    return None


def run():
    FreeCAD.Console.AttachObserver(listen)
    try:
        import Part  # noqa: F401

        doc = FreeCAD.newDocument(DOC)
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        settle(1.0)
        least = 2000
        OPEN_VIEW.SetInt("MinimumCellSize", least)
        settle()
        words = ("The view is too small to split: each part would be under %d x %d "
                 "(Minimum size of a split view, in the preferences)." % (least, least))
        n = len(HEARD)
        for command in ("Std_ViewSplitRight", "Std_ViewSplitRight", "Std_ViewSplitDown"):
            activate_3d()
            FreeCADGui.runCommand(command)
            settle()
        check("three split commands, the view too small: no second view", len(cells()) == 1,
              show(rects()))
        check("... each one said, in the user's words: three messages",
              len(HEARD) - n == 3 and all(m == words for _, m in HEARD[n:]), HEARD[n:])
        check("... and the status bar says it", words in status(), status())
        act = menu_action("Std_ViewSplitRight")
        activate_3d()
        n = len(HEARD)
        enabled = act.isEnabled() if act else None
        if act is not None:
            act.trigger()
        settle()
        check("the menu entry, enabled, refused the same way: one message, no second view",
              enabled is True and len(HEARD) - n == 1 and len(cells()) == 1,
              (enabled, HEARD[n:], len(cells())))
        n = len(HEARD)
        cell = cells()[0]
        drag = Drag(zone(cell)).to(-150, 10)
        bar = status()
        drag.release()
        check("a corner drag refused: said in the status bar only, nothing in the report view, "
              "the release splits nothing (the user, register 419)",
              words in bar and len(HEARD) == n and len(cells()) == 1,
              (bar, HEARD[n:], len(cells())))
        OPEN_VIEW.RemInt("MinimumCellSize")
        settle(5.5)
        n = len(HEARD)
        activate_3d()
        FreeCADGui.runCommand("Std_ViewSplitRight")
        settle()
        check("the minimum back down: the split is made, and nothing is said",
              len(cells()) == 2 and len(HEARD) == n and words not in status(),
              (len(cells()), HEARD[n:], status()))
    except Exception:
        note("ABORT " + traceback.format_exc().replace(chr(10), " | "))
    finally:
        FreeCAD.Console.DetachObserver(listen)
        OPEN_VIEW.RemInt("MinimumCellSize")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
