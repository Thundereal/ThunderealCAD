"""The launcher's GT_ADDONS: a Mod folder linked into the run's own home.

scripts/gui-test.cmd links the folder GT_ADDONS names as the Mod folder of the
test's profile; scripts/gui-test.sh did not read the variable, and a test
that needs an addon (GuiAddonGuiByWorker's OpticsWorkbench part) skipped on
Linux. Now both launchers link it, and only into the run's made home.

Run with GT_ADDONS naming tests/gui/addons-fixture (tests/gui/CMakeLists.txt),
which holds one addon, GuiTestAddon: its Init.py marks that it ran, and its
InitGui.py adds a workbench. Claims:
  - the run's Mod folder is the folder GT_ADDONS names, and the run's data
    folder is its made home, none of the user's profile folders;
  - the addon's Init.py ran at the start;
  - its workbench is listed, and activating it initializes it.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def run():
    try:
        named = os.environ.get("GT_ADDONS", "")
        if not check("GT_ADDONS names a folder", bool(named) and os.path.isdir(named), named):
            return
        data = os.path.realpath(FreeCAD.getUserAppDataDir())
        home = os.path.realpath(os.environ.get("FREECAD_USER_HOME", ""))
        mod = os.path.join(FreeCAD.getUserAppDataDir(), "Mod")
        check("the run's data folder is its made home", data == home, (data, home))
        users = [os.path.realpath(os.path.expanduser(p))
                 for p in ("~/.local/share", "~/.config", "~/.FreeCAD", "~/Library")]
        check("... and none of the user's profile folders",
              not any(data == u or data.startswith(u + os.sep) for u in users), data)
        check("the run's Mod folder is the folder GT_ADDONS names",
              os.path.realpath(mod) == os.path.realpath(named), (os.path.realpath(mod), named))
        check("the addon's Init.py ran at the start",
              getattr(FreeCAD, "GuiTestAddonInitRan", False) is True)
        listed = "GuiTestAddonWorkbench" in FreeCADGui.listWorkbenches()
        check("its workbench is listed", listed)
        if listed:
            FreeCADGui.activateWorkbench("GuiTestAddonWorkbench")
            check("activating it initializes it",
                  getattr(FreeCAD, "GuiTestAddonInitialized", False) is True)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
