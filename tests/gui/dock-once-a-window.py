"""A panel that was a window of its own once does not push the 3D view away
(register 1122).

The Transaction log taken out as a window, docked again, every panel laid over
the 3D view, then the Light look: it lays most panels over the view and gives
the log back to the main window. The view had 74 of the window's 971 px left,
the log 695, and the window was 1454 high for a moment on a screen of 1080. Qt
marks a widget that becomes a window as one that keeps clear of the screen's
unsafe area (the title bar the look draws itself, on macOS), and leaves the mark
when it is docked again. As a tab that is not the chosen one a dock is parked
outside of the window, at (-1435, -793), and was given a margin of 821 px there,
which the main window's layout adds to its least height.

Claims, for the log and for a panel an addon makes with addDockWidget(), taken
out and docked again twice, closed as a window and opened docked, and docked
after a saved layout had it as a window:
  - the mark is on the panel while it is a window, which is what it is for, and
    off it, and off all it carries, when it is docked;
and the look laid then:
  - no panel of the main window has margins of its own, at any moment;
  - the main window is never higher than the screen;
  - the 3D view keeps a quarter of the window's height or more.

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
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def docks():
    return mw().findChildren(QtWidgets.QDockWidget)


def is_over(dock):
    w = dock.parentWidget()
    while w is not None:
        if w.metaObject().className() == "Gui::OverlayTabWidget":
            return True
        w = w.parentWidget()
    return False


# Qt 6.9 and later; before that there is no such mark
MARK = getattr(QtCore.Qt, "WA_ContentsMarginsRespectsSafeArea", None)


def marked(dock):
    """The names of the panel and of what it carries that have the mark, windows
    of their own inside of it (menus, popups) left out"""
    return [w.objectName() or w.metaObject().className()
            for w in [dock] + dock.findChildren(QtWidgets.QWidget)
            if (w is dock or not w.isWindow()) and w.testAttribute(MARK)]


def out(dock, when, take=True):
    if take:
        dock.setFloating(True)
        dock.show()
    settle(0.8)
    ok = check("%s: %s is a window of its own" % (dock.objectName(), when),
               dock.isFloating() and dock.isWindow())
    if MARK is not None and ok:
        check("%s: ... and has the mark" % dock.objectName(), dock.testAttribute(MARK))


def back(dock, when):
    dock.setFloating(False)
    dock.show()
    settle(0.8)
    ok = check("%s: %s is docked" % (dock.objectName(), when),
               dock.parentWidget() is mw() and not dock.isFloating() and dock.isVisible())
    if MARK is not None and ok:
        check("%s: ... and nothing of it has the mark" % dock.objectName(), not marked(dock),
              marked(dock)[:4])


def out_and_back(dock):
    for time_ in ("once", "twice"):
        out(dock, time_ + " out, it")
        back(dock, time_ + " back, it")
    out(dock, "out to be closed, it")
    dock.close()
    settle(0.5)
    back(dock, "closed as a window and opened again, it")
    out(dock, "out for a saved layout, it")
    layout = mw().saveState()
    back(dock, "back before the layout is restored, it")
    mw().restoreState(layout)
    out(dock, "by the saved layout, it", take=False)
    back(dock, "after the saved layout, it")


class Watch(QtCore.QObject):
    """The highest the main window was, and the largest margin of a panel in it"""

    def __init__(self):
        super().__init__()
        self.high, self.margin, self.whose = 0, 0, ""

    def eventFilter(self, obj, ev):
        if ev.type() in (QtCore.QEvent.Resize, QtCore.QEvent.Move, QtCore.QEvent.Show,
                         QtCore.QEvent.ParentChange):
            self.high = max(self.high, mw().height())
            for dock in docks():
                if dock.parentWidget() is not mw() or dock.isFloating():
                    continue
                m = dock.contentsMargins()
                most = max(m.left(), m.top(), m.right(), m.bottom())
                if most > self.margin:
                    self.margin, self.whose = most, dock.objectName()
        return False


def run():
    app = QtWidgets.QApplication.instance()
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        doc = FreeCAD.newDocument("OnceAWindow")
        doc.addObject("App::FeatureTest", "Obj")
        doc.recompute()
        FreeCADGui.applyTheme("Classic")
        settle(2)
        log = next((d for d in docks() if d.objectName() == "Transaction log"), None)
        if not check("the Transaction log is there", log is not None):
            return
        log.toggleViewAction().setChecked(True)
        log.show()
        log.raise_()
        settle(1.5)
        if MARK is None:
            note("INFO Qt %s has no such mark" % QtCore.qVersion())
        out_and_back(log)
        # an addon's panel, on the screen as a window before it is docked
        addon = QtWidgets.QDockWidget("An addon's")
        addon.setObjectName("AddonPanel1122")
        addon.setWidget(QtWidgets.QTextEdit())
        addon.show()
        settle(0.8)
        mw().addDockWidget(QtCore.Qt.BottomDockWidgetArea, addon)
        back(addon, "shown before it is docked, it")
        out_and_back(addon)
        for _ in range(3):
            if is_over(log):
                break
            FreeCADGui.runCommand("Std_DockOverlayAll")
            settle(2)
        if not check("the log is over the 3D view", is_over(log)):
            return

        watch = Watch()
        app.installEventFilter(watch)
        FreeCADGui.applyTheme("Light")
        settle(3)
        app.removeEventFilter(watch)
        mw().grab().save(os.path.join(OUT, "light.png"))

        screen = mw().screen().geometry().height()
        view, window = mw().centralWidget().height(), mw().height()
        note("INFO the window %d high, the view %d, the screen %d; %s" % (
            window, view, screen, "; ".join(
                "%s %d%s" % (d.objectName(), d.height(), " over the view" if is_over(d) else "")
                for d in docks() if d.isVisible())))
        check("Light: the log is given back to the main window", not is_over(log))
        check("Light: no panel of the main window has margins of its own", watch.margin == 0,
              "%d px, %s" % (watch.margin, watch.whose))
        check("Light: the window was never higher than the screen", watch.high <= screen,
              "%d of %d" % (watch.high, screen))
        check("Light: the 3D view keeps a quarter of the window's height",
              view >= window / 4, "%d of %d" % (view, window))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
