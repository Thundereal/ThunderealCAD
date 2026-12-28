"""A notice is wholly on one screen wherever the main window hangs (register 1313).

The bell is at the main window's lower right. With the window pushed over the lower right
edge of the screen the bell was on no screen, and the notice was put beside it, where
nobody sees it; the system's word on that ("Window position ... outside any known screen",
macOS) then opened the Report view in its place. With the window pushed over another edge
the notice kept to the window, not to what of it is on the screen.

Cases, one warning each, the main window
  - hanging over the lower right corner, the bell off the screen;
  - the same with a sliver of its upper left left on the screen;
  - hanging over the left edge, a sliver with the bell left on the screen;
  - wholly on the screen, as usual.
Claims, in each: the case arose; the notice shows; it is wholly in the free area of one
screen; the Report view stays shut. In the usual case also: the notice is within the
window. Two screens beside each other are tests/src/Gui/NotificationPlace.cpp's.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
AREA = "User parameter:BaseApp/Preferences/NotificationArea"
OUTPUT = "User parameter:BaseApp/Preferences/OutputWindow"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return bool(cond)


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def show(rect):
    return "%d,%d %dx%d" % (rect.x(), rect.y(), rect.width(), rect.height())


def free_areas():
    return [s.availableGeometry() for s in QtGui.QGuiApplication.screens()]


def notices():
    return [w for w in QtWidgets.QApplication.allWidgets()
            if w.objectName() == "NotificationBox_label" and w.isVisible()]


def bell():
    """The bell's upper left corner on the desktop, which a notice is placed by"""
    w = mw().findChild(QtWidgets.QPushButton, "notificationArea")
    return w.mapToGlobal(QtCore.QPoint(0, 0)) if w is not None else None


def report():
    return mw().findChild(QtWidgets.QDockWidget, "Report view")


def on_a_screen(point):
    return any(s.geometry().contains(point) for s in QtGui.QGuiApplication.screens())


def window():
    w = mw()
    return QtCore.QRect(w.mapToGlobal(QtCore.QPoint(0, 0)), w.size())


def case(name, words, at, arose):
    # the notice of the case before is waited out: one is shown at a time
    end = time.monotonic() + 8.0
    while notices() and time.monotonic() < end:
        pump(0.1)
    mw().move(at)
    report().hide()
    pump(0.8)
    where = "window %s, bell %s, free %s" % (
        show(window()), bell().toTuple(), [show(r) for r in free_areas()])
    if not check("%s: the case arose" % name, arose() and not notices(), where):
        return
    FreeCAD.Console.PrintWarning("%s, a warning of register 1313's test\n" % words)
    place = None
    popped = False
    end = time.monotonic() + 1.5
    while time.monotonic() < end:
        pump(0.05)
        for n in notices():
            place = QtCore.QRect(n.geometry())
        popped = popped or report().isVisible()
    if check("%s: the notice shows" % name, place is not None):
        check("%s: the notice is wholly in the free area of one screen" % name,
              any(r.contains(place) for r in free_areas()), "notice %s; %s" % (show(place), where))
        if name == "wholly on the screen":
            check("%s: the notice is within the window" % name, window().contains(place),
                  "notice %s; %s" % (show(place), where))
    check("%s: the Report view stays shut" % name, not popped)


def run():
    try:
        p = FreeCAD.ParamGet(AREA)
        p.SetBool("NotificationAreaEnabled", True)
        p.SetBool("NonIntrusiveNotificationsEnabled", True)
        p.SetBool("PreventNonIntrusiveNotificationsWhenWindowNotActive", False)
        p.SetBool("HideNonIntrusiveNotificationsWhenWindowDeactivated", False)
        p.SetInt("NotificationTime", 2)
        out = FreeCAD.ParamGet(OUTPUT)
        out.SetBool("checkShowReportViewOnWarning", True)
        out.SetBool("checkShowReportViewOnError", True)
        mw().showNormal()
        free = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        mw().resize(min(1200, free.width() - 60), min(700, free.height() - 80))
        pump(1.0)
        if not check("the bell and the Report view are there",
                     bell() is not None and report() is not None):
            return
        w, h = mw().frameGeometry().width(), mw().frameGeometry().height()
        case("over the lower right corner", "Alpha",
             QtCore.QPoint(free.right() - w * 6 // 10, free.bottom() - h * 6 // 10),
             lambda: not on_a_screen(bell()))
        case("a sliver of the upper left", "Bravo",
             QtCore.QPoint(free.right() - 60, free.bottom() - 60),
             lambda: not on_a_screen(bell()))
        case("a sliver of the right with the bell", "Charlie",
             QtCore.QPoint(free.left() + 60 - (bell().x() - mw().x()), free.top() + 30),
             lambda: on_a_screen(bell()) and not on_a_screen(window().topLeft()))
        case("wholly on the screen", "Delta",
             QtCore.QPoint(free.left() + (free.width() - w) // 2, free.top() + 30),
             lambda: free.contains(window()))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(1500, run)
