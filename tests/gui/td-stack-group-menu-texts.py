"""Every TechDraw group's entries read as the commands' own menu texts, tool
tips and status tips (registers 610 and 615).

The group listed them as "Stack Top / Stack Bottom / Stack Up / Stack Down"
while the menu said "Move view to top of stack" and so on: two names for one
command.

The Section group said "Section View" for "Insert Section View", the Extent
group "Horizontal Extent" for "Insert Horizontal Extent Dimension", the same way.

The other groups (615) wrote their own texts too, and plain one-line tool tips
where the command's own entry shows the rich tool tip (its title, shortcut and
text).

The Extent group is on a toolbar only with the dimension tools separated
(dimensioning/SeparatedDimensioningTools, 541/596): with the one
Dimension button, the default there, it is placed nowhere and has no
action to read. The row separates them, as a user who chose that sees
the group, and puts the preference back at the end.

Claims, the TechDraw workbench active: every TechDraw command whose action
holds two or more command entries is found, the three of 610 among them; in
each, every entry has its command's menu text, tool tip and status tip.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


# the three groups of 610, which must be found among the rest
FIRST = ("TechDraw_StackGroup", "TechDraw_SectionGroup", "TechDraw_ExtentGroup")


def td_groups():
    """every TechDraw command whose action holds two or more entries that are commands"""
    found = []
    for name in sorted(FreeCADGui.listCommands()):
        if not name.startswith("TechDraw_"):
            continue
        try:
            acts = FreeCADGui.Command.get(name).getAction()
        except Exception:
            continue
        entries = [x for x in acts if x.objectName() and x.objectName() != name
                   and FreeCADGui.Command.get(x.objectName())]
        if len(entries) >= 2:
            found.append((name, entries))
    return found


DIMENSIONING = FreeCAD.ParamGet(
    "User parameter:BaseApp/Preferences/Mod/TechDraw/dimensioning")
SEPARATED = "SeparatedDimensioningTools"
HAD_SEPARATED = SEPARATED in DIMENSIONING.GetBools()
WAS_SEPARATED = DIMENSIONING.GetBool(SEPARATED, False)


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
        DIMENSIONING.SetBool(SEPARATED, True)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(1.0)
        groups = td_groups()
        names = [g for g, _ in groups]
        check("the three groups of 610 are among them", all(g in names for g in FIRST), names)
        note("INFO %d groups: %s" % (len(names), ", ".join(names)))
        for gname, entries in groups:
            for entry in entries:
                name = entry.objectName()
                own = FreeCADGui.Command.get(name).getAction()[0]
                check("%s %s: the group's text is the menu's" % (gname, name),
                      entry.text() == own.text(), (entry.text(), own.text()))
                check("%s %s: its tool tip" % (gname, name),
                      entry.toolTip() == own.toolTip(),
                      (entry.toolTip()[:70], own.toolTip()[:70]))
                check("%s %s: and its status tip" % (gname, name),
                      entry.statusTip() == own.statusTip(),
                      (entry.statusTip()[:70], own.statusTip()[:70]))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if HAD_SEPARATED:
            DIMENSIONING.SetBool(SEPARATED, WAS_SEPARATED)
        else:
            DIMENSIONING.RemBool(SEPARATED)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
