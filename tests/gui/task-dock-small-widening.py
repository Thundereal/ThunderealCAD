"""A panel a few pixels wider than the dock gives those pixels back (945).

A FEM result panel whose least width is 300 px took a Combo View of 292 to 300,
and the dock stayed there after the panel was closed; after a sketch's edit, 384
px, it went back. The task view allows the main window's layout 8 px of
rounding, and a widening no larger than that passed for the rounding: it was
not recorded as one to go back from, and at the close the wider width was taken
for the user's.

A dialog with a form of a given least width is shown in the docked task view, a
fresh profile, and closed again. For panels 1, 3, 8, 9 and 40 px wider than the
dock, claims:
  - the dock is as wide as the panel needs while it is shown (precondition);
  - closed, the dock is back at the width it had;
  - shown and closed three times over, it has not crept wider;
and the 3 and 8 px again in a dock the user dragged. And:
  - a dock the user drags 6 px wider while such a panel is open, 5 or 40 px
    wider than the dock was, has the user's width: it stays after the close,
    and is the one the next panel's widening goes back to;
  - the window made small and large again, which leaves a never dragged dock
    narrower than its idle page needs, has the dock at that need again before
    a panel comes, not after it (register 954: 232 px, then 291 kept after a
    FEM panel on macOS). One the user dragged is not widened by the window.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def combo_dock():
    return next((d for d in mw().findChildren(QtWidgets.QDockWidget)
                 if d.objectName() == "Combo View"), None)


def drag_edge(dx):
    """The dock's edge toward the 3D view dragged by dx away from the dock, as
    the mouse does it (task-box-fits-fresh-width.py)"""
    w = mw()
    dock = combo_dock()
    ext = w.style().pixelMetric(QtWidgets.QStyle.PM_DockWidgetSeparatorExtent, None, w)
    g = dock.geometry()
    if w.dockWidgetArea(dock) == Qt.LeftDockWidgetArea:
        start = QtCore.QPoint(g.right() + max(ext, 2) // 2 + 1, g.center().y())
        dx = -dx
    else:
        start = QtCore.QPoint(g.left() - max(ext, 2) // 2 - 1, g.center().y())

    def send(kind, pos, buttons):
        QtWidgets.QApplication.sendEvent(w, QtGui.QMouseEvent(
            kind, QtCore.QPointF(pos), QtCore.QPointF(w.mapToGlobal(pos)),
            Qt.LeftButton, buttons, Qt.NoModifier))

    send(QtCore.QEvent.MouseMove, start, Qt.NoButton)
    settle(0.1)
    send(QtCore.QEvent.MouseButtonPress, start, Qt.LeftButton)
    for i in range(1, 11):
        send(QtCore.QEvent.MouseMove, start + QtCore.QPoint(-dx * i // 10, 0), Qt.LeftButton)
        settle(0.03)
    send(QtCore.QEvent.MouseButtonRelease, start + QtCore.QPoint(-dx, 0), Qt.NoButton)
    settle(1.5)


class Panel:
    def __init__(self, width):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Panel")
        lay = QtWidgets.QVBoxLayout(self.form)
        lay.setContentsMargins(0, 0, 0, 0)
        self.inner = QtWidgets.QFrame()
        self.inner.setMinimumSize(width, 40)
        lay.addWidget(self.inner)

    def reject(self):
        FreeCADGui.Control.closeDialog()
        return True


def shown(width):
    """The dock's width with a panel of that least width shown, then closed"""
    FreeCADGui.Control.showDialog(Panel(width))
    settle(1.2)
    wide = combo_dock().width()
    FreeCADGui.Control.closeDialog()
    settle(1.2)
    return wide, combo_dock().width()


def dragged_while_open(gain):
    own = combo_dock().width()
    wide, back = shown(own + 100)
    around = wide - own - 100
    name = "dragged 6 px while a panel %d px wider is open" % gain
    FreeCADGui.Control.showDialog(Panel(own + gain - around))
    settle(1.2)
    wide = combo_dock().width()
    drag_edge(6)
    user = combo_dock().width()
    check("%s: precondition, the drag took" % name, 3 <= user - wide <= 8, (own, wide, user))
    FreeCADGui.Control.closeDialog()
    settle(1.2)
    check("%s: closed, the user's width stays" % name, combo_dock().width() == user,
          (own, wide, user, combo_dock().width()))
    seen = shown(user + 40 - around)
    check("%s: the next panel's widening goes back to it" % name, seen[1] == user, (user, seen))


def window_small_and_large(tag, dragged):
    w = mw()
    w.showNormal()
    w.resize(1400, 800)
    settle(1.5)
    own = combo_dock().width()
    w.resize(640, 800)
    settle(1.5)
    small, narrow = combo_dock().width(), w.width()
    w.resize(1400, 800)
    settle(1.5)
    again = combo_dock().width()
    note("INFO %s, window 1400, %d, 1400: the dock %d, %d, %d" % (tag, narrow, own, small, again))
    if dragged:
        check("%s: the window large again widens it no further than it was" % tag, again <= own,
              (own, small, again))
        return
    check("%s: precondition, the small window took the dock below its need" % tag, small < own - 8,
          (own, small))
    check("%s: the window large again, the dock is at its need" % tag, again == own,
          (own, small, again))
    seen = shown(own + 100)
    check("%s: a panel opened and closed leaves it as it was before" % tag, seen[1] == again,
          (again, seen))


def gains(tag, gs):
    own = combo_dock().width()
    # what the dock and the task box add around a form
    wide, back = shown(own + 100)
    around = wide - own - 100
    note("INFO %s: the dock %d, %d around a form, back at %d" % (tag, own, around, back))
    if not check("%s: a panel much wider: the dock is back after it" % tag, abs(back - own) <= 2,
                 (own, wide, back)):
        return
    for gain in gs:
        name = "%s: a panel %d px wider than the dock" % (tag, gain)
        before = combo_dock().width()
        seen = [shown(own + gain - around) for _ in range(3)]
        check("%s: precondition, it is given its width" % name,
              abs(seen[0][0] - (own + gain)) <= 1, (own, seen))
        check("%s: closed, the dock is back" % name, seen[0][1] == before, (before, seen))
        check("%s: three times over, no wider" % name, seen[-1][1] == before, (before, seen))


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(2)
        FreeCAD.newDocument("SmallWidening")
        settle(2.5)
        d = combo_dock()
        if not check("the Combo View is docked", d is not None and d.parentWidget() is mw()):
            return
        window_small_and_large("never dragged", False)
        gains("never dragged", (1, 3, 8, 9, 40))
        drag_edge(35)
        window_small_and_large("dragged", True)
        gains("dragged", (3, 8))
        dragged_while_open(5)
        dragged_while_open(40)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
