"""F4 puts every panel into the overlay after a theme has docked them.

Register 931: the light and dark themes lay the panels over the view, Classic docks
them (register 477). After Light, or Dark, and then Classic, F4 (Std_DockOverlayAll)
overlaid only the panels the theme before had not: the tree, the properties and the
Combo View stayed docked, for the rest of the session. The theme's change took them
out of the overlays and the overlay manager went on counting them as in.

Claims, for Light and for Dark, each followed by Classic:
  - the theme lays the tree, the properties and the Combo View over the view, and
    Classic docks every panel;
  - F4 then overlays every panel that is shown, those three among them;
  - F4 again docks them all, and once more overlays them all.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NAMED = {"Tree view", "Property view", "Combo View"}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=2000):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec_()


def docks():
    """The names of the panels that are open: laid over the view, and docked"""
    over, docked = set(), set()
    for dock in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        if not dock.toggleViewAction().isChecked():
            continue
        parent = dock.parentWidget()
        while parent and parent.metaObject().className() != "Gui::OverlayTabWidget":
            parent = parent.parentWidget()
        (over if parent else docked).add(dock.objectName())
    return over, docked


def scenario():
    FreeCADGui.getMainWindow().resize(1400, 1000)
    FreeCAD.newDocument("OverlayF4")
    settle()
    for theme in ("Light", "Dark"):
        FreeCADGui.applyTheme(theme)
        settle()
        over, docked = docks()
        check(f"{theme}: lays the tree, the properties and the Combo View over the view",
              NAMED <= over, (sorted(over), sorted(docked)))
        FreeCADGui.applyTheme("Classic")
        settle()
        over, docked = docks()
        check(f"{theme}, then Classic: every panel is docked", not over and NAMED <= docked,
              (sorted(over), sorted(docked)))
        for time, want in (("F4", True), ("F4 again", False), ("F4 once more", True)):
            FreeCADGui.runCommand("Std_DockOverlayAll")
            settle()
            over, docked = docks()
            if want:
                check(f"{theme}, then Classic, {time}: every open panel is laid over the view",
                      NAMED <= over and not docked, (sorted(over), sorted(docked)))
            else:
                check(f"{theme}, then Classic, {time}: every panel is docked",
                      not over and NAMED <= docked, (sorted(over), sorted(docked)))


def run():
    try:
        scenario()
    except Exception:
        note("FAIL ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
