"""What a user made by the names of an older version still works.

Register 1227. The Path workbench is CAM now and Arch is BIM, and their commands are
named so. A toolbar of the user's own lost the buttons with an old name, a shortcut
set for one lay unread, a macro ended with "No such command 'Path_Job'", and the
program that was to start in Path started elsewhere and wrote that into the settings.

The row starts from a user.cfg as such a user has it (GT_SEED_CFG). With GT_AWAY
the workbench to start in is one of an add-on that is not there today.

Claims:
  - it starts in CAM, for Path is the workbench to start in; Path stands first in
    the user's order, and what was hidden as Arch is hidden as BIM;
  - the toolbar for all workbenches has the buttons of today's commands, and that of
    Path's stands in CAM;
  - the shortcut of an old name is that of today's command, also none where the user
    took it away; one set for today's name comes before it, and today's default can
    be put back;
  - runCommand() and Command.get() find today's command by the old name, also of a
    workbench not opened yet, and the workbenches are found by theirs;
  - a name with no command of today's is refused, saying what comes nearest;
  - the user's settings are as they were;
  - a command an add-on registers by an old name is the one that name gives;
  - GT_AWAY: the program starts in the usual workbench, and the setting still names
    the add-on's, so that it is there again with the add-on.

Run through scripts/gui-test.sh.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
BASE = "User parameter:BaseApp/"
SHORTCUTS = FreeCAD.ParamGet(BASE + "Preferences/Shortcut")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return bool(cond)


def settle(quiet=1.0, limit=60):
    """Until no turn has held the program for `quiet` seconds"""
    stop = time.monotonic() + limit
    end = time.monotonic() + quiet
    while time.monotonic() < min(end, stop):
        t = time.monotonic()
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        if time.monotonic() - t > 0.05:
            end = time.monotonic() + quiet
        time.sleep(0.005)


def stored():
    """Every text of the user's settings that the row starts from"""
    kept = {}
    for path in ("Preferences/General", "Preferences/Workbenches", "Preferences/Commands",
                 "Preferences/Shortcut", "Workbench/Global/Toolbar/Custom_1",
                 "Workbench/PathWorkbench/Toolbar/Custom_1"):
        group = FreeCAD.ParamGet(BASE + path)
        for kind, name, value in group.GetContents() or []:
            if kind == "String":
                kept[path + "/" + name] = value
    return kept


OF_THE_USER = {
    "Preferences/General/AutoloadModule": "PathWorkbench",
    "Preferences/Workbenches/Ordered": "PathWorkbench,PartWorkbench",
    "Preferences/Workbenches/Disabled": "NoneWorkbench,TestWorkbench,ArchWorkbench",
    "Preferences/Commands/Path_Job": "PathWorkbench",
    "Preferences/Shortcut/Path_Job": "Ctrl+Alt+J",
    "Preferences/Shortcut/Path_Profile": "Ctrl+Alt+K",
    "Preferences/Shortcut/Path_Post": "",
    "Workbench/Global/Toolbar/Custom_1/Path_Job": "Path",
    "Workbench/Global/Toolbar/Custom_1/Path_Pocket_Shape": "Path",
    "Workbench/Global/Toolbar/Custom_1/Arch_Structure": "Arch",
    "Workbench/PathWorkbench/Toolbar/Custom_1/Path_Drilling": "Path",
}


def buttons(title):
    """The commands of the toolbar of this title, None if there is none"""
    bars = [b for b in FreeCADGui.getMainWindow().findChildren(QtWidgets.QToolBar)
            if b.windowTitle() == title]
    if not bars:
        return None
    return [a.data() or a.text() for bar in bars for a in bar.actions() if not a.isSeparator()]


def said(call, *args):
    try:
        call(*args)
    except Exception as err:
        return "%s: %s" % (type(err).__name__, err)
    return ""


def shortcut(name):
    command = FreeCADGui.Command.get(name)
    return command.getShortcut() if command else None


class OfAnAddon:
    ran = 0

    def GetResources(self):
        return {"MenuText": "An add-on's own", "ToolTip": "An add-on's own"}

    def Activated(self):
        OfAnAddon.ran += 1


def away():
    general = FreeCAD.ParamGet(BASE + "Preferences/General")
    check("it starts in the usual workbench",
          FreeCADGui.activeWorkbench().name() == "PartDesignWorkbench",
          FreeCADGui.activeWorkbench().name())
    check("the setting still names the add-on's",
          general.GetString("AutoloadModule") == "OfAnAddonWorkbench",
          general.GetString("AutoloadModule"))


def run():
    if os.environ.get("GT_AWAY"):
        away()
        return
    check("it starts in CAM", FreeCADGui.activeWorkbench().name() == "CAMWorkbench",
          FreeCADGui.activeWorkbench().name())
    offered = FreeCADGui.Command.get("Std_Workbench")
    texts = [a.text() for a in offered.getAction() if a.isVisible()] if offered else []
    note("INFO the workbenches offered: %s" % texts)
    check("CAM stands first, as Path did", texts[:2] == ["CAM", "Part"], texts[:3])
    check("BIM is hidden, as Arch was", texts and "BIM" not in texts, texts)

    mine = buttons("Mine everywhere")
    note("INFO Mine everywhere: %s" % mine)
    check("the toolbar for all has its buttons of today", mine is not None and len(mine) == 3, mine)
    path = buttons("Mine in Path")
    check("the toolbar made for Path is there in CAM", path is not None and len(path) == 1, path)

    check("the shortcut set for Path_Job is CAM_Job's", shortcut("CAM_Job") == "Ctrl+Alt+J",
          shortcut("CAM_Job"))
    check("one set for CAM_Profile comes before Path_Profile's",
          shortcut("CAM_Profile") == "Ctrl+Alt+L", shortcut("CAM_Profile"))
    check("none, where the user took Path_Post's away", shortcut("CAM_Post") == "",
          shortcut("CAM_Post"))

    for old, new in (("Path_Job", "CAM_Job"), ("Path_Pocket_Shape", "CAM_Pocket_Shape"),
                     ("Path_ToolBitDock", "CAM_ToolBitDock"), ("Arch_Floor", "Arch_Level"),
                     ("Materials_Edit", "Material_Edit"), ("Start_StartPage", "Start_Start"),
                     ("TechDraw_PrintAll", "TechDraw_Print"),
                     ("Sketcher_CompCreateCircle", "Sketcher_CompCreateConic")):
        # the old name first: it loads the workbench that brings the command
        got, want = FreeCADGui.Command.get(old), FreeCADGui.Command.get(new)
        check("Command.get('%s') is %s" % (old, new), got is not None and want is not None
              and got.getInfo() == want.getInfo(), got and got.getInfo().get("name"))
    FreeCADGui.runCommand("Std_New")
    settle(0.3)
    err = said(FreeCADGui.runCommand, "Arch_Floor")
    settle(0.5)
    made = [getattr(o, "IfcType", "") for d in FreeCAD.listDocuments().values() for o in d.Objects]
    check("runCommand('Arch_Floor') makes a level", err == "" and "Building Storey" in made,
          (err, made))

    err = said(FreeCADGui.runCommand, "Arch_Structure")
    check("Arch_Structure is refused, naming the nearest",
          "No such command 'Arch_Structure'" in err and "BIM_Column" in err, err)
    err = said(FreeCADGui.runCommand, "Path_NoSuch")
    check("so is a name that never was, with nothing to name",
          err.endswith("No such command 'Path_NoSuch'"), err)

    check("getWorkbench('PathWorkbench') is CAM's",
          said(FreeCADGui.getWorkbench, "PathWorkbench") == ""
          and FreeCADGui.getWorkbench("PathWorkbench") is FreeCADGui.getWorkbench("CAMWorkbench"),
          said(FreeCADGui.getWorkbench, "PathWorkbench"))
    err = said(FreeCADGui.activateWorkbench, "ArchWorkbench")
    settle(0.5)
    check("activateWorkbench('ArchWorkbench') opens BIM", err == ""
          and FreeCADGui.activeWorkbench().name() == "BIMWorkbench",
          (err, FreeCADGui.activeWorkbench().name()))
    FreeCADGui.activateWorkbench("PartWorkbench")
    settle(0.5)
    err = said(FreeCADGui.activateWorkbench, "NoSuchWorkbench")
    check("one that never was is refused", "No such workbench 'NoSuchWorkbench'" in err, err)

    now = stored()
    changed = {k: now.get(k) for k, v in OF_THE_USER.items() if now.get(k) != v}
    check("the user's settings are as they were", not changed, changed)

    command = FreeCADGui.Command.get("CAM_Job")
    default = command.getInfo().get("accel", "")
    command.setShortcut("Ctrl+Alt+M")
    check("another shortcut for CAM_Job is taken", shortcut("CAM_Job") == "Ctrl+Alt+M")
    command.resetShortcut()
    check("its default put back is not Path_Job's old one", shortcut("CAM_Job") not in (
        "Ctrl+Alt+J", "Ctrl+Alt+M"), (shortcut("CAM_Job"), default))

    FreeCADGui.addCommand("Path_Job", OfAnAddon())
    FreeCADGui.runCommand("Path_Job")
    settle(0.3)
    check("an add-on's own Path_Job is the one that runs", OfAnAddon.ran == 1, OfAnAddon.ran)


def main():
    try:
        run()
    except Exception:
        note("FAIL " + traceback.format_exc().replace("\n", " | "))
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, main)
