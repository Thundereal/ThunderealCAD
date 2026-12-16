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

Driven as a user drives it: the mouse clicks the entry's row in the shown
menu. A synthetic Return to the menu (setActiveAction and QTest.keyClick)
did not take on the Mac mini (Qt 6.11.1), and the test hung inside the
menu's exec() until its timeout; nothing in QMenu's key handling is
Cocoa-only, and why is not known. Every wait has a deadline: a menu or a
box still up after it is closed with a FAIL line, so a failure ends in DONE.
On a box where the old code aborts (the Mac), the abort itself is the
fail-before: the dialog is destroyed inside the menu's loop before the loop
level is read, and the run ends with no DONE.

Claims, on a session with no document, a marker setting written first:
  - the Reset menu opens at the Reset button -- in its column, from its top
    to a little under its foot, as the platform's style may lay it over the
    button -- and not at the pointer, put far away first: it used to open at
    the pointer, which a key, an accessibility client or a script leaves
    anywhere -- on the Mac mini one pixel below the screen, where Cocoa gave
    the menu no height and never showed it. Where the pointer cannot be moved
    (Cocoa without the Accessibility permission) an INFO line says so, and
    the second half is claimed only when the pointer is away from the button;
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
import shiboken6
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MARK = "User parameter:BaseApp/Preferences/GtResetMarker"
STEPS = []
SEEN = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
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


STEP = [0]


def close_popups(why):
    """A menu or a box still up is closed, so a step that failed ends in a
    FAIL line and goes on, never in a hang: the Reset menu's exec() and the
    question's are what a step waits on"""
    left = []
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.isVisible() and isinstance(w, (QtWidgets.QMenu, QtWidgets.QMessageBox)):
            left.append(w.metaObject().className())
            if isinstance(w, QtWidgets.QMessageBox):
                w.reject()
            else:
                w.close()
    if left:
        note("FAIL %s: still up, closed -- %s" % (why, left))


def deadline(ms, why):
    """close_popups after `ms`, unless the step that set it is over"""
    step = STEP[0]
    QtCore.QTimer.singleShot(ms, lambda: STEP[0] == step and close_popups(why))


def entry_of(menu, entry):
    for act in menu.actions():
        if act.text().replace("&", "").startswith(entry):
            return act
    return None


def choose(entry, answer=None):
    """Click Reset, click the entry whose text starts with `entry` as a user
    does -- the mouse on its row -- and answer the question that follows
    with `answer` (a QMessageBox button), if any"""
    STEP[0] += 1

    def reply():
        box = on_screen(QtWidgets.QMessageBox)
        if box is None:
            note("FAIL the entry asked its question")
            return
        SEEN["asked"] = True
        button = box.button(answer)
        if button is not None:
            button.click()
        else:
            box.reject()

    def taken(menu):
        if shiboken6.isValid(menu) and menu.isVisible():
            note("FAIL a click on the entry took it (the menu is still up)")
            menu.close()

    def pick():
        menu = on_screen(QtWidgets.QMenu)
        if menu is None:
            note("FAIL the Reset button opened its menu")
            return
        act = entry_of(menu, entry)
        if act is None:
            note("FAIL the menu has '%s'" % entry)
            menu.close()
            return
        if answer is not None:
            QtCore.QTimer.singleShot(1000, reply)
        at = menu.actionGeometry(act).center()
        QTest.mouseMove(menu, at)
        QTest.mouseClick(menu, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
        QtCore.QTimer.singleShot(800, lambda: taken(menu))

    SEEN.pop("asked", None)
    # the dialog is held: PySide lets a child's wrapper go with its parent's
    dlg = dialog()
    button = dlg.findChild(QtWidgets.QPushButton, "buttonReset")
    QtCore.QTimer.singleShot(500, pick)
    deadline(5000, "the step's deadline")
    button.click()


def menu_at_button():
    """The Reset menu opens at the Reset button, wherever the pointer is"""
    STEP[0] += 1
    dlg = dialog()
    button = dlg.findChild(QtWidgets.QPushButton, "buttonReset")
    screen = QtGui.QGuiApplication.primaryScreen().geometry()
    asked = QtCore.QPoint(screen.right() - 5, screen.top() + 5)
    QtGui.QCursor.setPos(asked)
    settle(0.2)
    pointer = QtGui.QCursor.pos()
    if (pointer - asked).manhattanLength() > 2:
        # Cocoa moves the pointer only with the Accessibility permission
        note("INFO the pointer could not be moved: asked for %s, it reads %s; "
             "the menu is looked at with the pointer where it was"
             % (asked.toTuple(), pointer.toTuple()))
    rect = QtCore.QRect(button.mapToGlobal(QtCore.QPoint(0, 0)), button.size())

    def look():
        menu = on_screen(QtWidgets.QMenu)
        if menu is None:
            note("FAIL the Reset button opened its menu")
            return
        got = menu.geometry().topLeft()
        where = ("menu %s, button %s, pointer %s"
                 % (menu.geometry().getRect(), rect.getRect(), pointer.toTuple()))
        # The button's column, and from its top to a little under its foot:
        # the platform's style may lay the menu over the button (macOS:
        # 12 px above the foot, the mini, 2026-12-06)
        check("the Reset menu opens at the Reset button",
              abs(got.x() - rect.left()) <= 8
              and rect.top() <= got.y() <= rect.bottom() + 1 + 8, where)
        # A menu opened at the pointer has the pointer on or by it, the
        # platform having moved it onto the screen or not (xcb puts its
        # corner a menu's width left of a pointer at the screen's right) --
        # told apart only when the pointer is away from the button
        if rect.adjusted(-24, -24, 24, 24).contains(pointer):
            note("INFO the pointer is by the button: 'not at the pointer' is not "
                 "told apart here | " + where)
        else:
            check("the Reset menu does not open at the pointer",
                  not menu.geometry().adjusted(-24, -24, 24, 24).contains(pointer), where)
        menu.close()

    QtCore.QTimer.singleShot(500, look)
    deadline(5000, "the step's deadline")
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
        act = entry_of(menu, "Reset page")
        if act is not None:
            act.trigger()
        menu.close()

    STEP[0] += 1
    button = dlg.findChild(QtWidgets.QPushButton, "buttonReset")
    QtCore.QTimer.singleShot(500, pick)
    deadline(5000, "the step's deadline")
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
STEPS.append((500, menu_at_button))
STEPS.append((500, reset_all_no))
STEPS.append((500, reset_page))
STEPS.append((500, reset_page_by_trigger))
STEPS.append((500, reset_all_yes))
advance()
