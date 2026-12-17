"""The Stacking, Section and Extent groups' entries read as the commands' own
menu texts and tool tips (register 610).

The group listed them as "Stack Top / Stack Bottom / Stack Up / Stack Down"
while the menu said "Move view to top of stack" and so on: two names for one
command.

The Section group said "Section View" for "Insert Section View", the Extent
group "Horizontal Extent" for "Insert Horizontal Extent Dimension", the same way.

The Extent group is on a toolbar only with the dimension tools separated
(dimensioning/SeparatedDimensioningTools, 541/596): with the one
Dimension button, the default there, it is placed nowhere and has no
action to read. The row separates them, as a user who chose that sees
the group, and puts the preference back at the end.

Claims, the TechDraw workbench active: in each of the three groups, every
entry has its command's menu text and its tool tip. The other TechDraw
groups are noted (INFO), not claimed.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


GROUPS = ("TechDraw_StackGroup", "TechDraw_SectionGroup", "TechDraw_ExtentGroup")
OTHERS = ("TechDraw_CosmeticVertexGroup", "TechDraw_CenterLineGroup",
          "TechDraw_ExtensionCircleCenterLinesGroup", "TechDraw_ExtensionThreadsGroup",
          "TechDraw_ExtensionDrawCirclesGroup", "TechDraw_ExtensionLinePPGroup",
          "TechDraw_ExtensionExtendShortenLineGroup", "TechDraw_ExtensionInsertPrefixGroup",
          "TechDraw_ExtensionIncreaseDecreaseGroup", "TechDraw_ExtensionPosChainDimensionGroup",
          "TechDraw_ExtensionCascadeDimensionGroup",
          "TechDraw_ExtensionCreateChainDimensionGroup",
          "TechDraw_ExtensionCreateCoordDimensionGroup",
          "TechDraw_ExtensionChamferDimensionGroup")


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
        for gname in GROUPS:
            group = FreeCADGui.Command.get(gname).getAction()
            entries = [a for a in group if FreeCADGui.Command.get(a.objectName())]
            check("%s has its entries" % gname, len(entries) >= 2,
                  [a.objectName() for a in group])
            for entry in entries:
                name = entry.objectName()
                own = FreeCADGui.Command.get(name).getAction()[0]
                check("%s %s: the group's text is the menu's" % (gname, name),
                      entry.text() == own.text(), (entry.text(), own.text()))
                check("%s %s: and its tool tip" % (gname, name),
                      entry.toolTip() == own.toolTip(), (entry.toolTip()[:60], own.toolTip()[:60]))
        # the other groups: noted, not claimed
        for gname in OTHERS:
            cmd = FreeCADGui.Command.get(gname)
            group = cmd.getAction() if cmd else []
            for entry in [a for a in group if FreeCADGui.Command.get(a.objectName())]:
                own = FreeCADGui.Command.get(entry.objectName()).getAction()[0]
                note("INFO %s %s: text %s, tool tip %s" % (
                    gname, entry.objectName(),
                    "same" if entry.text() == own.text() else repr((entry.text(), own.text())),
                    "same" if entry.toolTip() == own.toolTip() else "differs"))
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
