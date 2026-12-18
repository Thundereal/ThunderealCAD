"""A message the notification area folds into an earlier one gets a real bubble, and none
while the bubbles are off (register 641).

The area folds a message into a recent one that reads the same but for its numbers
("(2 times)"). A message folded into one that had arrived while the bubbles were off, or
into one further down the list than the newest, got a bubble with the table's header
and no line; and with the bubbles off, a folded message still put one up.

The bubbles shown whatever window is active, two seconds each; every bubble seen is
read. Claims:
  - the bubbles off: a warning, then one that folds into it: no bubble at all;
  - on again: a warning that folds into those gets a bubble that says it;
  - a warning A, another B, then A again: A's bubble says A;
  - no bubble that comes up is empty: each has a line.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
AREA = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/NotificationArea")
state = {"done": False, "seen": []}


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


def bubbles():
    """the text of each bubble up now, without its table's header"""
    out = []
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() == "NotificationBox_label" and w.isVisible():
            text = " ".join(re.sub("<[^>]+>", " ", w.text()).split())
            text = re.sub(r"^.*?Type Notifier Message ?", "", text)
            out.append(text)
    return out


def watch(seconds=3.0):
    """every bubble seen for a while, kept for the last claim too"""
    seen = []
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        pump(0.05)
        for t in bubbles():
            if t not in seen:
                seen.append(t)
    state["seen"] += seen
    return seen


def run():
    try:
        AREA.SetBool("PreventNonIntrusiveNotificationsWhenWindowNotActive", False)
        AREA.SetBool("HideNonIntrusiveNotificationsWhenWindowDeactivated", False)
        AREA.SetInt("NotificationTime", 2)
        pump(1.0)
        AREA.SetBool("NonIntrusiveNotificationsEnabled", False)
        pump(0.5)
        FreeCAD.Console.PrintWarning("Quiet warning 1\n")
        watch(1.5)
        FreeCAD.Console.PrintWarning("Quiet warning 2\n")
        seen = watch(3.0)
        check("the bubbles off: a warning folded into another puts no bubble up", not seen, seen)
        AREA.SetBool("NonIntrusiveNotificationsEnabled", True)
        pump(0.5)
        FreeCAD.Console.PrintWarning("Quiet warning 3\n")
        seen = watch(3.0)
        check("on again: a warning folded into those gets a bubble that says it",
              any("Quiet warning" in t for t in seen), seen)
        FreeCAD.Console.PrintWarning("Alpha warning 1\n")
        watch(3.0)
        FreeCAD.Console.PrintWarning("Bravo warning\n")
        watch(3.0)
        FreeCAD.Console.PrintWarning("Alpha warning 2\n")
        seen = watch(3.0)
        check("A, B, then A again: A's bubble says A", any("Alpha warning" in t for t in seen),
              seen)
        empty = [t for t in state["seen"] if not t.strip()]
        check("no bubble that came up was empty", not empty,
              "%d empty of %d" % (len(empty), len(state["seen"])))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
