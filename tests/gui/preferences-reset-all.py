""""Reset all" in the preferences leaves the session whole.

docs/HandsOnQueue.md entries 49 and 50, one trigger: Preferences > Reset >
"Reset all...", which clears every user parameter of the running session.

Entry 49: "I choose 'reset all' in preference dialog. and then select light
theme [...] The theme changed, but the workbench toolbar got somehow hidden."
On a MAXIMIZED window. The reset drops the custom title bar, and the toolbar
manager, told that the title bar areas' entries are gone, took the workbench
toolbar out of the title bar itself -- a move that hides a toolbar -- and
then asked the toolbar whether it was visible, to know whether to show it.
A window that is not maximized swaps its title bar at once and moves the
toolbar properly before that runs; a maximized one first leaves the maximized
state, a tenth of a second, and lost the race every time.

Entry 50: "After reset all preference [...] the edge rendering is jagged".
The render type fell back to its definition's default, "Default", which
meant no render engine; the engine was only ever chosen at startup. "Default"
now MEANS the render engine on the platform's backend (the reporter's
decision), so a session with no type stored draws with it.

Entry 59: "check why now the startup workbench become the PartDesign. I
don't remember setting it. It used to load the 'Start' workbench where I can
select the recent file to open". The reset also cleared the record that the
profile has been through the Start workbench's migration of 2024
(Mod/Start/Migration2024Complete), so the next start ran the migration
again; it found a startup workbench other than "StartWorkbench" -- the
PartDesign the preferences' OK had stored back -- and switched the Start
page off. The reset keeps the record (the reporter's decision).

Claims, on a maximized window under the Light theme with a document open,
"Reset all" driven through the dialog itself:
  - before: the workbench toolbar is shown, in the title bar, and the 3D
    view has a render backend (the test stands on what it means to test);
  - after the reset: the workbench toolbar is shown, and the 3D view still
    has its backend; the record of the Start migration is still stored,
    and the migration, run as the next start runs it with the startup
    workbench stored as the preferences' OK stores it, leaves the Start
    page switched on;
  - after the Light theme is applied again: the window is maximized again
    (its title bar switch over), the workbench toolbar is shown, in the
    title bar; the view has its backend.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ResetAll"
START = "User parameter:BaseApp/Preferences/Mod/Start"
STEPS = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def toolbar():
    # the window can hold a second, empty one of the name: a toolbar that was
    # recorded is made ahead of its workbench (an empty one has its extension
    # button and nothing else)
    for tb in mw().findChildren(QtWidgets.QToolBar):
        if tb.objectName() == "Workbench" and len(tb.findChildren(QtWidgets.QWidget)) > 1:
            return tb
    return None


def where(tb):
    p = tb.parentWidget()
    return p.objectName() or p.metaObject().className()


def backend():
    """The 3D view's render backend, as its statistics name it; None without one"""
    views = FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor")
    if not views:
        return None
    try:
        views[0].getRenderStats()
    except RuntimeError as e:
        return None if "No external renderer" in str(e) else "a backend (%s)" % e
    return "a backend"


def start():
    mw().showMaximized()
    doc = FreeCAD.newDocument(DOC)
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    FreeCADGui.getDocument(DOC).activeView().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")


def theme():
    if not FreeCADGui.applyTheme("Light"):
        raise RuntimeError("the Light theme was refused")
    THEMED[0] = time.monotonic()


# How long the steps after a theme wait for the window to be maximized again.
# The theme switches the title bar, and a maximized window is first put in the
# normal state for the switch and maximized again after it (MainWindow::
# applyTitleBarParams()); the toolbar takes its place in the title bar at the
# end of the same switch. That took 1.7 s here alone or beside two TechDraw
# page tests, and 4.4-5.3 s with every core busy as well: the steps' fixed 6 s
# was all but used up, and a slower machine went past it ("not maximized").
SWITCH_BOUND = 30.0
THEMED = [None]  # when the last theme() returned


def switched(step):
    """Wait, events running, until the window is maximized again after a
    theme's title bar switch. Returns (maximized, what was measured), and
    says the same in a NOTE line. The step starts some seconds after the
    theme, so a window already maximized then says only that the switch was
    over by that time, not how long it took."""
    t0 = time.monotonic()
    while not mw().isMaximized() and time.monotonic() - t0 < SWITCH_BOUND:
        QTest.qWait(50)
    waited = time.monotonic() - t0
    since = time.monotonic() - THEMED[0]
    ok = mw().isMaximized()
    if not ok:
        what = ("not maximized within %.0f s of the step, %.1f s after the theme was applied"
                % (SWITCH_BOUND, since))
    elif waited < 0.1:
        what = ("already maximized when the step ran, %.1f s after the theme was applied"
                " (waited 0.0 s here, bound %.0f s)" % (since, SWITCH_BOUND))
    else:
        what = ("maximized %.1f s after the theme was applied (waited %.1f s here, bound %.0f s)"
                % (since, waited, SWITCH_BOUND))
    note("NOTE %s: the window was %s" % (step, what))
    return ok, what


def before():
    ok, what = switched("before")
    if not check("the window is maximized", ok, what):
        raise RuntimeError("not maximized")
    tb = toolbar()
    check("before: the workbench toolbar is shown, in the title bar",
          tb is not None and tb.isVisible() and where(tb) == "MenuBarLeftArea",
          "visible %s in %s" % (tb.isVisible(), where(tb)) if tb else "no toolbar")
    check("before: the 3D view has a render backend", backend() is not None)
    check("before: the profile has been through the Start migration",
          FreeCAD.ParamGet(START).GetBool("Migration2024Complete", False))


def open_prefs():
    FreeCADGui.runCommand("Std_DlgPreferences")


def on_screen(kind):
    """The widget of this kind that is up. Not asked of the application's
    active popup or modal widget: those are None while another program's
    window has the keyboard, which a test run beside other work meets."""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, kind) and w.isVisible():
            return w
    return None


def answer_yes():
    box = on_screen(QtWidgets.QMessageBox)
    if box is not None:
        box.button(QtWidgets.QMessageBox.Yes).click()
    else:
        note("FAIL the reset asked its question")


def pick_reset_all():
    menu = on_screen(QtWidgets.QMenu)
    if menu is None:
        note("FAIL the Reset button opened its menu")
        return
    for act in menu.actions():
        if act.text().replace("&", "").startswith("Reset all"):
            QtCore.QTimer.singleShot(800, answer_yes)
            menu.setActiveAction(act)
            QTest.keyClick(menu, QtCore.Qt.Key_Return)
            return
    note("FAIL the menu has 'Reset all' | %s" % [a.text() for a in menu.actions()])
    menu.close()


def reset_all():
    dlg = None
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp" and w.isVisible():
            dlg = w
    if dlg is None:
        raise RuntimeError("no preferences dialog")
    button = dlg.findChild(QtWidgets.QPushButton, "buttonReset")
    if button is None:
        raise RuntimeError("no Reset button")
    QtCore.QTimer.singleShot(800, pick_reset_all)
    button.click()
    check("the reset closed the dialog", not dlg.isVisible())
    stored = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow").GetBools()
    if not check("the reset cleared the settings", "TitleBarToolBars" not in stored, stored):
        # nothing after this would be a claim about a reset
        raise RuntimeError("the reset was not carried out")


def after_reset():
    tb = toolbar()
    check("after the reset: the workbench toolbar is shown",
          tb is not None and tb.isVisible(),
          "visible %s, hidden in its own right %s, in %s" % (
              tb.isVisible(), tb.isHidden(), where(tb)) if tb else "no toolbar")
    check("after the reset: the 3D view still has its render backend", backend() is not None,
          "render type stored: %r" % FreeCAD.ParamGet(
              "User parameter:BaseApp/Preferences/View/Render").GetString("Type", "(none)"))


def next_start():
    start = FreeCAD.ParamGet(START)
    check("after the reset: the record of the Start migration is still stored",
          start.GetBool("Migration2024Complete", False))
    # what the preferences' OK stores back, and what the migration reads
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General").SetString(
        "AutoloadModule", "PartDesignWorkbench")
    import StartMigrator
    StartMigrator.StartMigrator2024().run_migration()
    check("the next start's migration leaves the Start page switched on",
          start.GetBool("ShowOnStartup", True), "stored: %s" % start.GetBools())


def after_theme():
    ok, what = switched("after the theme")
    check("after the theme: the window is maximized again", ok, what)
    tb = toolbar()
    check("after the theme: the workbench toolbar is shown, in the title bar",
          tb is not None and tb.isVisible() and where(tb) == "MenuBarLeftArea",
          "visible %s, hidden in its own right %s, in %s" % (
              tb.isVisible(), tb.isHidden(), where(tb)) if tb else "no toolbar")
    check("after the theme: the 3D view has its render backend", backend() is not None)


def finish():
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("FAIL the step %s ran | %s" % (
                fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(int(delay), run)


STEPS.append((3000, start))
STEPS.append((2000, theme))
STEPS.append((6000, before))
STEPS.append((500, open_prefs))
STEPS.append((2500, reset_all))
STEPS.append((4000, after_reset))
STEPS.append((300, next_start))
STEPS.append((500, theme))
STEPS.append((6000, after_theme))
advance()
