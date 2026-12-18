"""The Panels menu lists every panel, two with the same title included.

The user, 2026-12-18: after the Transaction log was closed, the Panels
menu brought back an empty panel. A second, empty dock titled "Transaction
log" had been made, and the menu listed the panels in a map keyed by their
title (MainWindow.cpp, populateMenu), so the later of the two replaced the
real one: its entry showed the empty dock, and nothing in the menu reached
the real panel again.

Claims, two docks titled the same, the first shown with a widget in it, the
second empty and hidden:
  - the window's right-click panel menu (createPopupMenu) has an entry for
    each, checked as each dock is shown;
  - the View > Panels menu (Std_DockViewMenu) has the toggle of each;
  - the first dock's own entry brings it back after it is closed.

Runs on the hidden desktop (scripts/gui-test.cmd).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TITLE = "Same title panel"
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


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


def entry_text(action):
    """The text an entry shows: a check box entry's box, else the action's"""
    if isinstance(action, QtWidgets.QWidgetAction):
        box = action.defaultWidget()
        if isinstance(box, QtWidgets.QCheckBox):
            return box.text()
    return action.text()


def entries(menu):
    return [a for a in menu.actions() if entry_text(a).startswith(TITLE)]


def panels_menu():
    for act in mw().findChildren(QtGui.QAction):
        if act.objectName() == "Std_DockViewMenu" and act.menu():
            return act.menu()
    return None


def run():
    try:
        first = QtWidgets.QDockWidget(TITLE, mw())
        first.setObjectName("SameTitleFirst")
        first.setWidget(QtWidgets.QLabel("the real one"))
        mw().addDockWidget(QtCore.Qt.RightDockWidgetArea, first)
        first.show()
        second = QtWidgets.QDockWidget(TITLE, mw())   # empty, no name, as the user's
        mw().addDockWidget(QtCore.Qt.RightDockWidgetArea, second)
        second.hide()
        settle(1)
        docks = [d for d in mw().findChildren(QtWidgets.QDockWidget) if d.windowTitle() == TITLE]
        note("INFO docks titled the same, in the window's order: %r"
             % [(d.objectName(), d.isVisible()) for d in docks])

        popup = mw().createPopupMenu()
        got = entries(popup)
        check("the right-click panel menu has an entry for each", len(got) == 2,
              [entry_text(a) for a in got])
        check("each entry is checked as its dock is shown",
              sorted(a.isChecked() for a in got) == [False, True],
              [(entry_text(a), a.isChecked()) for a in got])
        popup.deleteLater()

        menu = panels_menu()
        if not check("the View > Panels menu is found", menu is not None):
            return
        menu.aboutToShow.emit()
        got = entries(menu)
        check("the View > Panels menu has an entry for each", len(got) == 2,
              [entry_text(a) for a in got])

        first.close()
        settle(0.5)
        check("the first panel is closed", not first.isVisible())
        popup = mw().createPopupMenu()
        off = [a for a in entries(popup) if not a.isChecked()]
        for a in off:
            a.trigger()
            settle(0.3)
            if first.isVisible():
                break
            a.trigger()   # it was the empty one: put it back
            settle(0.3)
        popup.deleteLater()
        check("its own entry brings the first panel back", first.isVisible(),
              "%d unchecked entries" % len(off))
        check("the empty one stays hidden", not second.isVisible())
        first.deleteLater()
        second.deleteLater()
    except Exception:
        note("FAIL exception: " + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
