"""The Light theme's active object is not magenta, and a stored magenta goes once (register 917).

The user, 2026-12-22: "what's with the magenta tree item background in light
theme. That's not looking good with the black text." Light and Light modern
stored #dd00ff for the active object's row, and a theme applied is stored: a
profile that has it would keep it whatever the theme says now.

The run starts from a user.cfg with the old magenta stored. Claims:
  - GT_CHECKED not set: the colour is #f3c99f after the start, and the profile
    says that it has been looked at;
  - GT_CHECKED=1, the profile has been looked at before: the magenta is one the
    user chose since, and stays;
  - the Light and the Light modern pack, applied, give #f3c99f; Classic its own.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb), GT_SEED_CFG a light-active-row-*.user.cfg.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TREE = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TreeView")
OLD, NEW, CLASSIC = 0xdd00ffff, 0xf3c99fff, 0xe6e6ffff


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def stored():
    return TREE.GetUnsigned("TreeActiveColor", 0)


def run():
    try:
        before = os.environ.get("GT_CHECKED") == "1"
        want = OLD if before else NEW
        check("after the start the active object's colour is %s" % (
            "still the magenta chosen since" if before else "the new one"),
            stored() == want, "#%08x" % stored())
        check("the profile says that it has been looked at",
              TREE.GetBool("TreeActiveColorChecked", False))
        for pack, colour in (("Light", NEW), ("Classic", CLASSIC), ("Light modern", NEW)):
            if pack == "Light modern" and pack not in FreeCADGui.listThemes():
                note("INFO no Light modern pack here")
                continue
            check("%s is applied" % pack, FreeCADGui.applyTheme(pack))
            settle(1.5)
            check("%s: the active object's colour" % pack, stored() == colour, "#%08x" % stored())
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
