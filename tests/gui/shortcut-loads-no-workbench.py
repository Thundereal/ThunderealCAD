# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shortcut stored for a command that is not here yet loads no workbench.

A saved theme carries every shortcut there is, those of an older version too.
As it was applied each was told of, and the command looked for: one by an old
name in the workbench that has it today, one the settings place in a workbench
in that. So BIM and CAM were loaded for a change of colours, 100 s where it had
been 10 on a computer that opens files slowly.

The settings this starts with hold such shortcuts already, and the start loads
nothing for them, nor does a preference file with them imported.

Stored for a command of a workbench not loaded, by its old name or by today's,
a shortcut loads nothing, and is the command's once the workbench is there; for
a command that is here it counts at once, by the old name as well.

  scripts/gui-test.sh tests/gui/shortcut-loads-no-workbench.py /tmp/shortcut-loads
"""
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PREFERENCES = "User parameter:BaseApp/Preferences/"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def here(start):
    """How many commands with such a name there are; asks for none by its name"""
    return sum(name.startswith(start) for name in Gui.Command.listAll())


def shortcut(name):
    return Gui.Command.get(name).getShortcut().replace(" ", "")


def run():
    try:
        shortcuts = App.ParamGet(PREFERENCES + "Shortcut")
        records = App.ParamGet(PREFERENCES + "Commands")
        if not all(name in Gui.listWorkbenches() for name in ("CAMWorkbench", "BIMWorkbench")):
            note("SKIP built without CAM or BIM\nDONE")
            QtCore.QTimer.singleShot(0, QtCore.QCoreApplication.quit)
            return
        check("the case: neither CAM's commands nor BIM's are here",
              here("CAM_") == 0 and here("BIM_") == 0, (here("CAM_"), here("BIM_")))

        # CAM by the settings' record, then BIM and CAM by old names: a load by one
        # does not hide the next one's
        for claim, record, names in (
                ("one by today's, of a command the settings place in a workbench",
                 "CAM_Profile", (("CAM_Profile", "Q, 7"),)),
                ("one by an old name", None, (("Arch_Floor", "Q, 8"), ("Path_Job", "Q, 9"))),
                ("one of no command there is", None, (("No_SuchCommand", "Q, 6"),))):
            if record:
                # as a session with CAM loaded leaves it
                records.SetString(record, "CAMWorkbench")
            before, begun = here(""), time.monotonic()
            for name, key in names:
                shortcuts.SetString(name, key)
            check("a shortcut loads no workbench: " + claim, here("") == before,
                  "%d commands, %d before, %.2f s" % (here(""), before, time.monotonic() - begun))

        # An old name and today's: the user's newer one, by today's, is the command's
        shortcuts.SetString("Path_Pocket_Shape", "Q, 3")
        shortcuts.SetString("CAM_Pocket_Shape", "Q, 2")
        before = here("")
        look = os.path.join(OUT, "look.FCParam")
        with open(look, "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0" encoding="UTF-8" standalone="no" ?>\n<FCParameters>'
                    '<FCParamGroup Name="Root"><FCParamGroup Name="Shortcut">'
                    '<FCText Name="Path_Post">Q, 1</FCText><FCText Name="CAM_Simulator"/>'
                    '</FCParamGroup></FCParamGroup></FCParameters>\n')
        App.ParamGet("User parameter:BaseApp/Preferences").Insert(look)
        check("nor a file of preferences with shortcuts, inserted",
              here("") == before and shortcuts.GetString("Path_Post") == "Q, 1",
              "%d commands, %d before" % (here(""), before))

        shortcuts.SetString("Std_ViewFitAll", "Q, 5")
        check("of a command that is here it counts at once",
              shortcut("Std_ViewFitAll") == "Q,5", shortcut("Std_ViewFitAll"))

        Gui.activateWorkbench("CAMWorkbench")
        check("CAM's commands are here with their workbench", here("CAM_") > 20, here("CAM_"))
        check("by the old name, it is the command's then", shortcut("CAM_Job") == "Q,9",
              shortcut("CAM_Job"))
        check("and by today's", shortcut("CAM_Profile") == "Q,7", shortcut("CAM_Profile"))
        check("by both, today's counts", shortcut("CAM_Pocket_Shape") == "Q,2",
              shortcut("CAM_Pocket_Shape"))
        check("one stored at the start by the old name is the command's",
              shortcut("CAM_Sanity") == "Q,0", shortcut("CAM_Sanity"))
        taken = {name: shortcut(name) for name in ("CAM_Inspect", "CAM_Simulator")}
        check("those taken away stay away, at the start and by the file",
              not any(taken.values()), taken)
        shortcuts.RemString("CAM_Inspect")
        check("the case: that command has one of its own", shortcut("CAM_Inspect") == "P,I",
              shortcut("CAM_Inspect"))
        shortcuts.SetString("Path_Drilling", "Q, 4")
        check("by the old name of a command that is here it counts at once",
              shortcut("CAM_Drilling") == "Q,4", shortcut("CAM_Drilling"))
    except Exception:
        note("ABORT\n" + traceback.format_exc())
    note("DONE")
    QtCore.QTimer.singleShot(0, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
