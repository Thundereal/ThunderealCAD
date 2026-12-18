"""The Report view does not pop up for a warning or an error the notification area shows
a bubble for (register 640).

The user, verbatim: "currently, when report view got any warning or error message, the
panel will auto show if it is hidden. make it so that if non-intrusive notification
popup is enabled, do not auto show the task panel, as it is duplicated". The ruling: it
stays hidden only for a message that gets a bubble -- the area on, its non-intrusive
notifications on, the message's kind one the area takes (a developer's or an
untranslatable one only with its subscription on), and the main window active where
the bubbles wait for that. Anything with no bubble still pops it, or it would go
silent.

Each case: the Report view hidden, the settings as said, one message sent through the
console, then settled. Claims:
  - a warning and an error, bubbles on: the Report view stays hidden, a bubble shows
    the message, and the Report view has it written all the same;
  - a warning, the non-intrusive notifications off: the Report view pops;
  - a developer's warning, its subscription off: the Report view pops, no bubble;
    with the subscription on: hidden, a bubble;
  - a warning, the notification area off: the Report view pops;
  - a warning with the bubbles waiting for an active window: the Report view pops
    exactly when the window is not active (no bubble then).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
AREA = "User parameter:BaseApp/Preferences/NotificationArea"
OUTPUT = "User parameter:BaseApp/Preferences/OutputWindow"
state = {"done": False, "n": 0}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def report():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.objectName() == "Report view":
            return d
    return None


def report_text():
    d = report()
    for w in d.findChildren(QtWidgets.QTextEdit):
        return w.toPlainText()
    return ""


def bubble_with(text):
    for w in QtWidgets.QApplication.allWidgets():
        if (w.objectName() == "NotificationBox_label" and w.isVisible()
                and text in (w.text() if hasattr(w, "text") else "")):
            return True
    return False


def settings(area=True, bubbles=True, wait_active=False, developer=False):
    p = FreeCAD.ParamGet(AREA)
    p.SetBool("NotificationAreaEnabled", area)
    p.SetBool("NonIntrusiveNotificationsEnabled", bubbles)
    p.SetBool("PreventNonIntrusiveNotificationsWhenWindowNotActive", wait_active)
    p.SetBool("HideNonIntrusiveNotificationsWhenWindowDeactivated", False)
    p.SetBool("DeveloperWarningSubscriptionEnabled", developer)
    p.SetBool("DeveloperErrorSubscriptionEnabled", developer)
    p.SetInt("NotificationTime", 2)


def send(kind, **how):
    """the Report view hidden, the settings, one message: (popped, bubbled, written)"""
    # a bubble still up from the case before holds the next one back until
    # it times out: the bubbles last two seconds here, and the case waits them out
    end = time.monotonic() + 5.0
    while time.monotonic() < end and any(
            w.objectName() == "NotificationBox_label" and w.isVisible()
            for w in QtWidgets.QApplication.allWidgets()):
        pump(0.1)
    settings(**how)
    d = report()
    d.hide()
    mw().activateWindow()
    pump(0.6)
    # each case its own words, first: the area folds messages that differ
    # only in their numbers into one, and a fold of one that arrived with
    # the bubbles off never gets a bubble again
    words = ("Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot", "Golf", "Hotel")
    text = "%s case of register 640's test" % words[state["n"] % len(words)]
    state["n"] += 1
    getattr(FreeCAD.Console, kind)(text + "\n")
    # watched the while: the bubble comes a moment after, and goes
    bubbled = False
    end = time.monotonic() + 1.5
    while time.monotonic() < end:
        pump(0.05)
        bubbled = bubbled or bubble_with(text)
    return d.isVisible(), bubbled, text in report_text()


def run():
    try:
        mw().showMaximized()
        out = FreeCAD.ParamGet(OUTPUT)
        out.SetBool("checkShowReportViewOnWarning", True)
        out.SetBool("checkShowReportViewOnError", True)
        pump(1.0)
        if not check("the Report view is there", report() is not None):
            return
        for kind, what in (("PrintWarning", "a warning"), ("PrintError", "an error")):
            popped, bubbled, written = send(kind)
            check("%s, bubbles on: the Report view stays hidden" % what, not popped)
            check("%s, bubbles on: a bubble shows it" % what, bubbled)
            check("%s, bubbles on: the Report view has it written all the same" % what, written)
        popped, bubbled, written = send("PrintWarning", bubbles=False)
        check("a warning, the non-intrusive notifications off: the Report view pops",
              popped and not bubbled, (popped, bubbled))
        popped, bubbled, written = send("PrintDeveloperWarning")
        check("a developer's warning, its subscription off: the Report view pops, no bubble",
              popped and not bubbled, (popped, bubbled))
        popped, bubbled, written = send("PrintDeveloperWarning", developer=True)
        check("a developer's warning, its subscription on: hidden, a bubble",
              not popped and bubbled, (popped, bubbled))
        popped, bubbled, written = send("PrintWarning", area=False)
        check("a warning, the notification area off: the Report view pops",
              popped and not bubbled, (popped, bubbled))
        active = mw().isActiveWindow()
        popped, bubbled, written = send("PrintWarning", wait_active=True)
        active = active and mw().isActiveWindow()
        note("INFO the main window active: %s" % active)
        check("a warning, the bubbles waiting for an active window: the Report view pops "
              "exactly when the window is not active", popped == (not active) and bubbled == active,
              "active %s, popped %s, bubbled %s" % (active, popped, bubbled))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
