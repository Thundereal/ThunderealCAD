"""The panels a theme moves out of the overlays stay the user's, whenever that is saved.

Register 991. The light and dark themes lay the panels over the view, Classic docks
them (register 477). Moved from an overlay to the dock a panel is hidden for a moment.
The program's window settings saved in that moment had every panel down as closed;
the next theme closed them all, and struck them from its own overlay layout. They
stayed away, after a restart too, till the user opened them again.

Claims, for Light and for Dark, each followed by Classic with the window settings
saved while the panels are moved:
  - no turn of the event loop ends with one of them closed;
  - every panel that was open is down as open, and is open, docked;
  - so it is after Classic once more, and the next light or dark theme has its panels
    laid over the view;
  - a program started afterwards in the same user home has them open as well.
And a panel the user closed in Classic is not opened by the next theme, nor one
closed in the overlay by Classic and the theme after it. As soon as Classic has docked
the panels another workbench, which has them saved at once, loses none, now or with
the next theme, and a task panel leaves the Combo View open: it closed it.

The second program is this same script again, told so by GT_SECOND.
"""
import json
import os
import shutil
import subprocess
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SECOND = os.environ.get("GT_SECOND", "")
NAMED = {"Tree view", "Property view", "Combo View"}
gone = []  # what was closed at the end of a turn, while Classic was laid on


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def settle(seconds, limit=60):
    """So long with nothing of weight done: a theme laid on holds the program for
    seconds on a slow or busy computer, and what it leads to comes after"""
    begun = time.monotonic()
    end = begun + seconds
    while time.monotonic() < end:
        turn = time.monotonic()
        QtWidgets.QApplication.processEvents()
        now = time.monotonic()
        if now - turn > 0.2 and now - begun < limit:
            end = now + seconds
        time.sleep(0.01)


def panels():
    """The names of the panels that are open, laid over the view and docked"""
    over, docked = set(), set()
    for dock in mw().findChildren(QtWidgets.QDockWidget):
        if not dock.toggleViewAction().isChecked():
            continue
        parent = dock.parentWidget()
        while parent and parent.metaObject().className() != "Gui::OverlayTabWidget":
            parent = parent.parentWidget()
        (over if parent else docked).add(dock.objectName())
    return over, docked


def closed_by_hand(name):
    """The user unticks the panel in View > Panels"""
    action = next(d for d in mw().findChildren(QtWidgets.QDockWidget)
                  if d.objectName() == name).toggleViewAction()
    if action.isChecked():
        action.trigger()
    settle(1.5)


def classic_and_a_save(expected=NAMED):
    """Classic, and the window settings saved while the panels are on their way:
    the program's own timer for that, 100 ms like the one that moves the panels,
    is started right behind it, and both are due before either has its turn"""
    FreeCADGui.applyTheme("Classic")
    for _ in range(2):  # the status bar off and on: that has them saved
        FreeCADGui.runCommand("Std_ViewStatusBar", 0)
    time.sleep(0.4)
    gone.clear()
    end = time.monotonic() + 1.5
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        over, docked = panels()
        if not expected <= over | docked:
            gone.append(sorted(expected - over - docked))
        time.sleep(0.01)
    settle(1.5)


def restart(name):
    """The panels open in a program started now with this one's settings"""
    from freecad import hiddenprocess

    home = os.path.join(OUT, "home-" + name)
    os.makedirs(home, exist_ok=True)
    FreeCAD.saveParameter()
    shutil.copyfile(FreeCAD.ConfigGet("UserParameter"), os.path.join(home, "user.cfg"))
    told = os.path.join(OUT, name + ".json")
    env = dict(os.environ, GT_SECOND=told, FREECAD_USER_HOME=home)
    script = os.environ.get("GT_SCRIPT") or os.path.abspath(__file__)
    program = hiddenprocess.Popen(
        [QtCore.QCoreApplication.applicationFilePath(),
         "--user-cfg", os.path.join(home, "user.cfg"),
         "--system-cfg", os.path.join(home, "system.cfg"), script],
        env=env, cwd=OUT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + 120
    while time.monotonic() < end and program.poll() is None:
        settle(0.3)
    if program.poll() is None:
        program.kill()
    if not os.path.exists(told):
        return None
    with open(told, encoding="utf-8") as f:
        return set(json.load(f))


def second():
    FreeCAD.newDocument("Second")
    settle(2)
    over, docked = panels()
    with open(SECOND, "w", encoding="utf-8") as f:
        json.dump(sorted(over | docked), f)


class Panel:
    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("A plain panel")


def classic_just_there():
    """Classic, up to the turn in which the Combo View has left its overlay"""
    combo = next(d for d in mw().findChildren(QtWidgets.QDockWidget)
                 if d.objectName() == "Combo View")
    FreeCADGui.applyTheme("Classic")
    end = time.monotonic() + 60
    while time.monotonic() < end and combo.parentWidget() is not mw():
        QtWidgets.QApplication.processEvents()
    return combo


def a_workbench_at_once(left):
    classic_just_there()
    here = FreeCADGui.activeWorkbench().name()
    FreeCADGui.activateWorkbench(
        "PartWorkbench" if here != "PartWorkbench" else "PartDesignWorkbench")
    settle(1.5)
    over, docked = panels()
    check("another workbench as soon as Classic is there: the panels are open, docked",
          left == docked and not over, (sorted(over), sorted(docked)))
    FreeCADGui.applyTheme("Dark")
    settle(1.5)
    over, docked = panels()
    check("and laid over the view in Dark after that", left == over and not docked,
          (sorted(over), sorted(docked)))


def a_task_panel_at_once():
    combo = classic_just_there()
    FreeCADGui.Control.showDialog(Panel())
    settle(1.5)
    check("a task panel opened as soon as Classic is there: the Combo View is open",
          combo.parentWidget() is mw() and combo.isVisible(),
          (combo.parentWidget().metaObject().className(), combo.isVisible()))
    FreeCADGui.Control.closeDialog()
    settle(0.5)


def scenario():
    mw().resize(1400, 1000)
    FreeCAD.newDocument("Panels")
    settle(2)
    for theme, other in (("Light", "Dark"), ("Dark", "Light")):
        FreeCADGui.applyTheme(theme)
        settle(1.5)
        over, docked = panels()
        check(f"{theme}: precondition, the three panels are laid over the view", NAMED <= over,
              (sorted(over), sorted(docked)))
        classic_and_a_save()
        check(f"{theme}, then Classic: no panel is closed in between", not gone,
              gone and (len(gone), gone[0]))
        over, docked = panels()
        check(f"{theme}, then Classic, saved meanwhile: the panels are open, docked",
              NAMED <= docked and not over, (sorted(over), sorted(docked)))
        if theme == "Light":
            found = restart("after-classic")
            check("a program started then has them open", found is not None and NAMED <= found,
                  found and sorted(found))
        FreeCADGui.applyTheme("Classic")
        settle(1.5)
        over, docked = panels()
        check(f"{theme}, then Classic twice: they are open still", NAMED <= docked,
              (sorted(over), sorted(docked)))
        if theme == "Dark":
            closed_by_hand("Python console")
        FreeCADGui.applyTheme(other)
        settle(1.5)
        over, docked = panels()
        check(f"{theme}, Classic, then {other}: they are laid over the view", NAMED <= over,
              (sorted(over), sorted(docked)))
        if theme == "Dark":
            check("a panel the user closed in Classic is closed still",
                  "Python console" not in over | docked, (sorted(over), sorted(docked)))
    # closed where it lies over the view, in Light, before the theme changes
    closed_by_hand("Property view")
    left = NAMED - {"Property view"}
    over, docked = panels()
    check("Light: precondition, a panel closed in the overlay, the others open",
          left == over and not docked, (sorted(over), sorted(docked)))
    classic_and_a_save(left)
    over, docked = panels()
    check("a panel closed in the overlay is closed still in Classic, the others are open",
          left == docked and not over, (sorted(over), sorted(docked)))
    FreeCADGui.applyTheme("Dark")
    settle(1.5)
    over, docked = panels()
    check("and in Dark after that", left == over and not docked,
          (sorted(over), sorted(docked)))
    a_workbench_at_once(left)
    a_task_panel_at_once()


def run():
    try:
        if SECOND:
            second()
        else:
            scenario()
    except Exception:
        note("FAIL ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        if not SECOND:
            note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
