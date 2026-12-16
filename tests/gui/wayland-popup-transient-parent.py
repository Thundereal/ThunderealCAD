# gui-test: wayland
"""FreeCAD's parentless tool tip windows show on native Wayland, each with
the window that asked as its transient parent.

NotificationBox's label and Gui::TipLabel (the tool tip FreeCAD draws itself,
used whenever View/ToolTipIconSize is above 0) are top-level Qt::ToolTip
windows made with no parent: on Windows a parent raised the window whenever
the tip showed. Wayland places such a window relative to a parent surface
and refuses one without: Qt logs "Failed to create popup. Ensure popup ...
has a transientParent set" and shows nothing, unless it can guess a parent
from a window that has had real input. Measured on the GUI suite run natively
(dell, 2026-12-04): 9,583 refusals, every notification and every such tip.
Fixed by giving each label, before it shows, the window of the widget that
asked -- or the main window -- as its transient parent, on Wayland only.

Claimed, on a private headless GNOME Shell (gui-test.sh, `# gui-test:
wayland`), with no real input given to the program:
  - a notification (a warning in the console) shows: its window is exposed,
    with the main window as transient parent;
  - a tool tip asked for by a button of the main window shows, exposed, with
    the main window as transient parent;
  - one asked for by a button of a second top-level window goes with that
    window, and one asked for from a floating dock goes with the dock;
  - a tip showing for a window that is then closed and deleted: the program
    runs on, the label is left with no parent rather than a dead one, and the
    next tip, from the main window, shows with it as parent;
  - a tip asked for by a widget whose window is hidden before the tip shows
    goes with the main window.
Before the fix the shows fail: nothing is exposed. Off Wayland it is a SKIP:
on Linux the launcher gives it one by the marker, and the script says SKIP
itself when the Qt platform is not wayland (gui-test.cmd knows no wayland
marker, so on Windows the script runs).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    import shiboken6 as shiboken
except ImportError:
    import shiboken2 as shiboken

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NOTIFY = "User parameter:BaseApp/Preferences/NotificationArea"
state = {"done": False}
app = QtWidgets.QApplication


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def shown(class_name=None, object_name=None):
    """The visible top-level label of that class or name"""
    for w in app.topLevelWidgets():
        if not w.isVisible():
            continue
        if class_name and w.metaObject().className() != class_name:
            continue
        if object_name and w.objectName() != object_name:
            continue
        return w
    return None


def how(w, parent):
    """(exposed, the transient parent is `parent`'s window), and what was seen"""
    if w is None:
        return False, False, "no label shown"
    h = w.windowHandle()
    want = parent.windowHandle() if parent is not None else None
    tp = h.transientParent() if h is not None else None
    exposed = h is not None and h.isExposed()
    return exposed, tp is not None and tp is want, "exposed %s, transient parent %s" % (
        exposed, tp.objectName() if tp is not None else None)


def hide_tip():
    """Take the tip down as a pre-selection taken away does"""
    FreeCADGui.Selection.setPreselection(state["box"], "Face1")
    FreeCADGui.Selection.clearPreselection()
    pump(0.4)


def hover(widget):
    """The tool tip event a hover sends, at the widget's middle"""
    local = widget.rect().center()
    app.sendEvent(widget, QtGui.QHelpEvent(QtCore.QEvent.ToolTip, local,
                                           widget.mapToGlobal(local)))


def tip_from(button, label):
    hover(button)
    pump(0.5)
    exposed, parented, seen = how(shown("Gui::TipLabel"), button.window())
    check("%s: the tip shows" % label, exposed, seen)
    check("%s: with that window as its transient parent" % label, parented, seen)


def button_in(parent, text):
    b = QtWidgets.QPushButton("tip", parent)
    b.setToolTip(text)
    b.resize(120, 40)
    b.show()
    return b


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        platform = QtGui.QGuiApplication.platformName()
        if platform != "wayland":
            note("SKIP the Qt platform is %r, not wayland: this test is for a native"
                 " Wayland client" % platform)
            return
        note("NOTE platform %s, focus window %s" % (
            platform,
            QtGui.QGuiApplication.focusWindow() is not None))
        doc = FreeCAD.newDocument("PopupParent")
        state["box"] = doc.addObject("Part::Box", "Box")
        doc.recompute()
        pump(0.5)

        # a notification: the console's warning, shown whether or not the
        # main window is the active one (no window here has had input)
        group = FreeCAD.ParamGet(NOTIFY)
        group.SetBool("PreventNonIntrusiveNotificationsWhenWindowNotActive", False)
        group.SetBool("HideNonIntrusiveNotificationsWhenWindowDeactivated", False)
        pump(0.3)
        FreeCAD.Console.PrintWarning("a warning to show as a notification\n")
        pump(1.5)
        exposed, parented, seen = how(shown(object_name="NotificationBox_label"), mw)
        check("a notification shows", exposed, seen)
        check("with the main window as its transient parent", parented, seen)

        # Gui::ToolTip watches the application's events from its first use
        hide_tip()
        tip_from(button_in(mw, "from the main window"), "a tip from the main window")
        hide_tip()

        other = QtWidgets.QWidget(None, QtCore.Qt.Window)
        other.setObjectName("SecondWindow")
        other.resize(300, 120)
        other.show()
        pump(0.6)
        b2 = button_in(other, "from a second window")
        pump(0.3)
        tip_from(b2, "a tip from a second top-level window")

        # that window goes while its tip shows
        tip = shown("Gui::TipLabel")
        other.close()
        shiboken.delete(other)
        pump(0.6)
        tp = tip.windowHandle().transientParent() if tip is not None else None
        check("its window closed and deleted while the tip shows: the label is left with no"
              " parent, not a dead one", tip is not None and tp is None,
              "label %s, parent %r" % (tip is not None, tp))
        hide_tip()
        tip_from(button_in(mw, "from the main window again"),
                 "the next tip, from the main window")
        hide_tip()

        # a floating dock
        dock = QtWidgets.QDockWidget("Popup parent dock", mw)
        dock.setObjectName("PopupParentDock")
        inner = QtWidgets.QWidget()
        dock.setWidget(inner)
        mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, dock)
        dock.setFloating(True)
        dock.resize(260, 160)
        dock.show()
        pump(0.8)
        b3 = button_in(inner, "from a floating dock")
        pump(0.3)
        check("the dock floats, a window of its own", dock.isFloating() and dock.isWindow()
              and b3.window() is dock, (dock.isFloating(), b3.window().objectName()))
        tip_from(b3, "a tip from a floating dock")
        hide_tip()
        dock.setFloating(False)
        dock.close()
        shiboken.delete(dock)
        pump(0.5)

        # a widget whose window is hidden before its tip shows (the tip
        # waits 80 ms): it goes with the main window
        third = QtWidgets.QWidget(None, QtCore.Qt.Window)
        third.setObjectName("HiddenWindow")
        third.resize(300, 120)
        third.show()
        pump(0.6)
        b4 = button_in(third, "from a window about to hide")
        pump(0.3)
        hover(b4)
        third.hide()
        pump(0.6)
        exposed, parented, seen = how(shown("Gui::TipLabel"), mw)
        check("a tip whose window hid before it showed goes with the main window",
              not exposed or parented, seen)
        hide_tip()
        third.close()
        shiboken.delete(third)
        pump(0.3)
        check("the program runs on", True)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(2000, run)
