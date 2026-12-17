"""The Stacking group's four entries read as the commands' own menu texts and
tool tips (register 610).

The group listed them as "Stack Top / Stack Bottom / Stack Up / Stack Down"
while the menu said "Move view to top of stack" and so on: two names for one
command.

Claims, the TechDraw workbench active: for each of TechDraw_StackTop, _Bottom,
_Up and _Down, the group's entry has the command's menu text and its tool tip.
"""
import os
import time
import traceback

import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def run():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(1.0)
        group = FreeCADGui.Command.get("TechDraw_StackGroup").getAction()
        entries = {a.objectName(): a for a in group}
        for name in ("TechDraw_StackTop", "TechDraw_StackBottom", "TechDraw_StackUp",
                     "TechDraw_StackDown"):
            own = FreeCADGui.Command.get(name).getAction()[0]
            entry = entries.get(name)
            if not check("%s is in the group" % name, entry is not None, sorted(entries)):
                continue
            check("%s: the group's text is the menu's" % name,
                  entry.text() == own.text(), (entry.text(), own.text()))
            check("%s: and its tool tip" % name,
                  entry.toolTip() == own.toolTip(), (entry.toolTip(), own.toolTip()))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
