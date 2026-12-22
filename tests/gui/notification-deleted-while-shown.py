"""A notification deleted while its bubble is up is left alone when the bubble's time is over.

Register 907. For each message a bubble shows, a timer marks it as told when the bubble's
time (NotificationTime) is over. The timer held the message by a bare pointer, and the
message could be deleted before then: with more than MaxWidgetMessages of them the oldest go,
and the user can delete them. The timer then wrote into memory given back, whoever had it by
then, and the program died later, anywhere.

Seen here without waiting for that: once the messages are deleted their memory is taken by
blocks of the same size, each with a known content, and after the bubble's time every block
has to read as it was written. (sizeof(NotificationItem) is 216 with a 64 bit Qt 6; its flags
are in the last 8 bytes.)

Claims, the bubbles shown whatever window is active, two seconds each:
  - ten warnings shown in a bubble, then too many more: the ten are deleted, and nothing is
    written into their memory;
  - ten shown, then "Delete All" in the button's menu: the same;
  - ten user notifications shown, then "Delete user notifications" there: the same;
  - a bubble's messages are marked as told when its time is over: the next bubble does not
    say them again;
  - the list open, messages selected in it, its menu open, and too many messages arriving
    before Delete is chosen there: the selected ones still in the list are deleted, once;
  - the notification area switched off in the preferences while a bubble is up: nothing
    happens to its messages, and switched on again a new message gets its bubble;
  - and the program closed with a bubble up whose messages are deleted ends well.
"""
import ctypes
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
AREA = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/NotificationArea")
SIZE = 216
PATTERN = b"\0" * (SIZE - 8) + b"\1" * 8
LIMIT = 40
SHOWN = 2  # seconds
LIBC = ctypes.CDLL("ucrtbase" if os.name == "nt" else None)
LIBC.malloc.restype = ctypes.c_void_p
LIBC.malloc.argtypes = [ctypes.c_size_t]
LIBC.free.argtypes = [ctypes.c_void_p]


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds, until=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        if until is not None and until():
            return True
        time.sleep(0.005)
    return until is None


def word(n):
    """a word of letters: messages that differ in their numbers only are folded into one"""
    text = ""
    while True:
        n, r = divmod(n, 26)
        text += chr(ord("a") + r)
        if not n:
            return text * 3


def warn(kind, count, say=FreeCAD.Console.PrintWarning):
    for i in range(count):
        say("%s %s\n" % (kind, word(i)))


def bubble():
    """the text of the bubble up now, empty with none"""
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() == "NotificationBox_label" and w.isVisible():
            return " ".join(re.sub("<[^>]+>", " ", w.text()).split())
    return ""


def button():
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QPushButton, "notificationArea")


def choose(text, before=None):
    """in the menu that opens next, chooses the action of this text"""
    done = []

    def poll():
        menu = QtWidgets.QApplication.activePopupWidget()
        found = [a for a in menu.actions() if a.text() == text] \
            if isinstance(menu, QtWidgets.QMenu) else []
        if not found:
            return
        timer.stop()
        if before is not None:
            before()
        done.append(found[0].isEnabled())
        found[0].trigger()
        menu.close()

    timer = QtCore.QTimer()
    timer.timeout.connect(poll)
    timer.start(50)
    return timer, done


def delete_all(text="Delete All"):
    """An entry of the menu a right click on the button opens"""
    b = button()
    at = QtCore.QPointF(b.rect().center())
    timer, done = choose(text)
    QtWidgets.QApplication.sendEvent(b, QtGui.QMouseEvent(
        QtCore.QEvent.MouseButtonPress, at, QtCore.QPointF(b.mapToGlobal(b.rect().center())),
        QtCore.Qt.RightButton, QtCore.Qt.RightButton, QtCore.Qt.NoModifier))
    timer.stop()
    return bool(done and done[0])


def take_blocks(count=20000):
    blocks = [LIBC.malloc(SIZE) for _ in range(count)]
    for b in blocks:
        ctypes.memmove(b, PATTERN, SIZE)
    return blocks


def changed(blocks):
    out = [(i, ctypes.string_at(b, SIZE)[-8:].hex()) for i, b in enumerate(blocks)
           if ctypes.string_at(b, SIZE) != PATTERN]
    for b in blocks:
        LIBC.free(b)
    return out


def show_ten(kind, say=FreeCAD.Console.PrintWarning):
    warn(kind, 10, say)
    return pump(5, lambda: kind in bubble())


def too_many():
    if not check("too many: ten warnings are shown in a bubble", show_ten("Evicted"), bubble()):
        return
    # counted from here on, not shown: these have no timers of their own
    AREA.SetBool("NonIntrusiveNotificationsEnabled", False)
    warn("Later", LIMIT + 15)
    pump(0.2)
    # what is left goes too, and with it the memory of the ten that it was given
    gone = delete_all()
    blocks = take_blocks()
    AREA.SetBool("NonIntrusiveNotificationsEnabled", True)
    pump(SHOWN + 1.5)
    wrong = changed(blocks)
    check("too many: nothing is written into the memory of the deleted ones",
          gone and not wrong, "%d blocks changed %s" % (len(wrong), wrong[:3]))


def deleted(entry, kind, say):
    if not check("%s: ten messages are shown in a bubble" % entry, show_ten(kind, say), bubble()):
        return
    gone = delete_all(entry)
    blocks = take_blocks()
    pump(SHOWN + 1.5)
    wrong = changed(blocks)
    check("%s: nothing is written into the memory of the deleted ones" % entry,
          gone and not wrong, "%d blocks changed %s" % (len(wrong), wrong[:3]))


def all_deleted():
    deleted("Delete All", "Cleared", FreeCAD.Console.PrintWarning)


def user_ones_deleted():
    deleted("Delete user notifications", "Noticed", FreeCAD.Console.PrintNotification)


def told_once():
    show_ten("Told")
    pump(SHOWN + 1.5)
    check("a bubble goes when its time is over", not bubble(), bubble())
    FreeCAD.Console.PrintWarning("Afterwards\n")
    pump(5, lambda: "Afterwards" in bubble())
    text = bubble()
    check("the next bubble does not say the messages of the last one again",
          "Afterwards" in text and "Told" not in text, text)
    pump(SHOWN + 1.5)


def rows(tree):
    return [tree.topLevelItem(i).text(2) for i in range(tree.topLevelItemCount())]


def list_menu():
    AREA.SetBool("NonIntrusiveNotificationsEnabled", False)
    delete_all()
    warn("Listed", LIMIT)
    pump(0.3)
    menu = button().menu()
    menu.popup(button().mapToGlobal(QtCore.QPoint(0, 0)))
    pump(0.5)
    tree = [t for t in menu.findChildren(QtWidgets.QTreeWidget) if t.isVisible()][0]
    count = tree.topLevelItemCount()
    old = [tree.topLevelItem(i) for i in range(count - 5, count)]
    new = [tree.topLevelItem(i) for i in range(5)]
    names = [i.text(2) for i in new]
    for item in old + new:
        item.setSelected(True)
    del old, new
    if not check("the list: its messages are there and ten are selected",
                 count >= LIMIT and len(tree.selectedItems()) == 10,
                 (count, len(tree.selectedItems()))):
        return

    def arrive():
        warn("Arriving", 15)
        pump(0.3)

    timer, done = choose("Delete", arrive)
    tree.customContextMenuRequested.emit(QtCore.QPoint(5, 5))
    timer.stop()
    pump(0.3)
    left = rows(tree)
    check("the list: Delete, chosen after some of the selected ones went, deletes the others",
          bool(done and done[0]) and left and not any(n in left for n in names),
          "%d left" % len(left))
    menu.close()
    pump(0.3)
    check("the list: it closes, and all can be deleted", delete_all())


def switched_off():
    AREA.SetBool("NonIntrusiveNotificationsEnabled", True)
    pump(0.2)
    if not check("switched off: ten warnings are shown in a bubble", show_ten("Off"), bubble()):
        return
    AREA.SetBool("NotificationAreaEnabled", False)
    pump(0.2)
    warn("Unheard", 5)
    pump(SHOWN + 1.5)
    AREA.SetBool("NotificationAreaEnabled", True)
    pump(0.2)
    FreeCAD.Console.PrintWarning("Back again\n")
    pump(5, lambda: "Back again" in bubble())
    text = bubble()
    check("switched on again: a new message gets its bubble, of its own alone",
          "Back again" in text and "Off" not in text and "Unheard" not in text, text)
    pump(SHOWN + 1.5)


def at_the_end():
    """the window is closed right after this, the timers still to come"""
    check("at the end: ten warnings are shown in a bubble", show_ten("Last"), bubble())
    AREA.SetBool("NotificationAreaEnabled", False)
    check("at the end: they are deleted", delete_all())


def run():
    try:
        AREA.SetBool("PreventNonIntrusiveNotificationsWhenWindowNotActive", False)
        AREA.SetBool("HideNonIntrusiveNotificationsWhenWindowDeactivated", False)
        AREA.SetInt("NotificationTime", SHOWN)
        AREA.SetInt("MaxWidgetMessages", LIMIT)
        pump(1.0)
        delete_all()
        for step in (too_many, all_deleted, user_ones_deleted, told_once, list_menu,
                     switched_off, at_the_end):
            step()
    except Exception:
        note("FAIL ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
