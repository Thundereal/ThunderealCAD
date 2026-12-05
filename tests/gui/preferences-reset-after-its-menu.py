"""The preferences dialog acts on its Reset menu after the menu is gone.

The Reset button's menu is a QMenu on the stack of showResetOptions, with the
dialog as its parent, run by exec(). Its entries used to do their work from
their triggered() inside the menu's event loop, and "Reset all" ends in
reject(): the dialog deletes itself on close (WA_DeleteOnClose), so the
deletion was posted while the menu was still executing. Where the platform
delivered it before the menu's loop unwound -- the Mac mini's whole GUI set,
Qt 6.11.1 -- the dialog was destroyed under QMenu::exec(), the stack menu
with it as its child: SIGABRT in find_zone_and_free from ~DlgPreferencesImp.
Linux and Windows happened to wait. Now exec() returns the entry chosen and
the dialog acts on it after, so the deletion is posted at the level of the
button's click and no event loop of the menu is left to deliver it early.

How that is seen on every platform: QThread.loopLevel() when the dialog's
rejected() is emitted. A deletion posted there can be delivered only by an
event loop at or below that level. Before the change it was one level above
the click, inside the menu's loop; now it is the click's own.

Claims, on a session with no document, a marker setting written first:
  - "Reset all" and No in its question: the dialog stays open and the marker
    is still there;
  - "Reset page": the dialog stays open and the page shown is a new one;
  - the same when the entry is triggered by QAction.trigger() and the menu
    closed, as an accessibility client or a script does: exec() returns
    null then, and the dialog learns the entry from the menu's triggered();
  - "Reset all" and Yes: the marker is gone, the dialog closes and is
    destroyed;
  - and the dialog closed itself at the event loop level of the click, with
    no loop of its menu running (one level deeper before the change).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MARK = "User parameter:BaseApp/Preferences/GtResetMarker"
STEPS = []
SEEN = {}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def level():
    return QtCore.QThread.currentThread().loopLevel()


def dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp" and w.isVisible():
            return w
    return None


def on_screen(kind):
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, kind) and w.isVisible():
            return w
    return None


def shown_page(dlg):
    stack = dlg.findChild(QtWidgets.QStackedWidget, "groupWidgetStack")
    group = stack.currentWidget() if stack else None
    return group.currentWidget() if isinstance(group, QtWidgets.QStackedWidget) else None


def marker():
    return FreeCAD.ParamGet(MARK).GetString("Mark", "")


def choose(entry, answer=None):
    """Click Reset, pick the entry whose text starts with `entry`, and answer
    the question that follows with `answer` (a QMessageBox button), if any"""
    def reply():
        box = on_screen(QtWidgets.QMessageBox)
        if box is None:
            note("FAIL the entry asked its question")
            return
        SEEN["asked"] = True
        box.button(answer).click()

    def pick():
        menu = on_screen(QtWidgets.QMenu)
        if menu is None:
            note("FAIL the Reset button opened its menu")
            return
        for act in menu.actions():
            if act.text().replace("&", "").startswith(entry):
                if answer is not None:
                    QtCore.QTimer.singleShot(500, reply)
                menu.setActiveAction(act)
                QTest.keyClick(menu, QtCore.Qt.Key_Return)
                return
        note("FAIL the menu has '%s'" % entry)
        menu.close()

    SEEN.pop("asked", None)
    # the dialog is held: PySide lets a child's wrapper go with its parent's
    dlg = dialog()
    button = dlg.findChild(QtWidgets.QPushButton, "buttonReset")
    QtCore.QTimer.singleShot(500, pick)
    button.click()


def open_dialog():
    assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
    FreeCAD.ParamGet(MARK).SetString("Mark", "kept")
    FreeCADGui.runCommand("Std_DlgPreferences")
    settle(1.0)
    if dialog() is None:
        raise RuntimeError("no preferences dialog")


def reset_all_no():
    choose("Reset all", QtWidgets.QMessageBox.No)
    settle(0.5)
    check("\"Reset all\" and No: the question was asked", SEEN.get("asked"))
    check("the dialog stays open and the marker is still there",
          dialog() is not None and marker() == "kept", (dialog() is not None, marker()))


def reset_page():
    dlg = dialog()
    before = shown_page(dlg)
    before_id = before.objectName() if before else None
    choose("Reset page")
    settle(0.5)
    still = dialog()
    after = shown_page(still) if still else None
    check("\"Reset page\": the dialog stays open and shows a new page",
          still is not None and after is not None and after is not before,
          (before_id, after.objectName() if after else None))


def reset_page_by_trigger():
    """The entry triggered by QAction.trigger() and the menu closed, as an
    accessibility client or a script does: exec() returns null for it"""
    dlg = dialog()
    before = shown_page(dlg)

    def pick():
        menu = on_screen(QtWidgets.QMenu)
        if menu is None:
            note("FAIL the Reset button opened its menu")
            return
        for act in menu.actions():
            if act.text().replace("&", "").startswith("Reset page"):
                act.trigger()
                break
        menu.close()

    button = dlg.findChild(QtWidgets.QPushButton, "buttonReset")
    QtCore.QTimer.singleShot(500, pick)
    button.click()
    settle(0.5)
    still = dialog()
    after = shown_page(still) if still else None
    check("\"Reset page\" by QAction.trigger(): acted on too, the dialog open, a new page",
          still is not None and after is not None and after is not before,
          after.objectName() if after else None)


def reset_all_yes():
    dlg = dialog()

    def rejected():
        SEEN["rejected"] = level()

    def destroyed():
        SEEN["destroyed"] = True

    dlg.rejected.connect(rejected)
    dlg.destroyed.connect(destroyed)
    SEEN["click"] = level()
    choose("Reset all", QtWidgets.QMessageBox.Yes)
    settle(1.0)
    check("\"Reset all\" and Yes: the marker is gone", marker() == "", marker())
    check("the dialog closes and is destroyed",
          dialog() is None and SEEN.get("destroyed", False),
          (dialog() is not None, SEEN.get("destroyed", False)))
    check("it closed itself at the event loop level of the click, no loop of its menu running",
          SEEN.get("rejected") == SEEN["click"],
          "click at level %s, rejected() at level %s" % (SEEN["click"], SEEN.get("rejected")))


def finish():
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences").RemGroup("GtResetMarker")
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("FAIL the step %s ran | %s" % (
                fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(int(delay), run)


STEPS.append((3000, open_dialog))
STEPS.append((500, reset_all_no))
STEPS.append((500, reset_page))
STEPS.append((500, reset_page_by_trigger))
STEPS.append((500, reset_all_yes))
advance()
