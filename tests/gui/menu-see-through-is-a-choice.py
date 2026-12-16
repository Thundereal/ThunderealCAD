"""A menu is see-through only when a menu sheet was chosen.

The menus that pop up over the 3D view -- the pick menus, the command
history, select-up, the tool bar menu, the camera binding -- take the "menu
style sheet" of the Theme preferences. With none chosen they took a
see-through sheet whenever a theme with a stylesheet was active, and
because the same menu object also hangs in the main menu, Tools > Command
history came up see-through there, its text in the palette's bright-text
colour (the desktop's accent, blue, under a dark scheme). Asked by hand
(docs/HandsOnQueue.md entry 32): find out why, and see-through menus off
unless asked for.

Claims, with the Dark theme applied and no menu sheet chosen:

  - Tools > Command history exists as a sub menu;
  - about to be shown, it is not see-through, and its own sheet sets no
    background;
  - with Dark.qss chosen as the menu sheet it is see-through, and its text
    is not the palette's bright text;
  - with the choice taken away again it is not.

Scored against the tree before the change: see the commit message.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MAIN = "User parameter:BaseApp/Preferences/MainWindow"
Qt = QtCore.Qt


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
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def history_menu():
    """The main menu's "Command history" entry -- its QAction, not its menu --
    and the entries looked at.

    The action is kept and its menu() asked for right where it is used: on
    PySide 6.11.1 (the Mac mini) a QMenu wrapper -- one from allWidgets(), or
    one that QAction.menu() returned -- reads "already deleted" once menu()
    is called again or events run, though the C++ menu lives (CmdHistoryAction
    keeps it for its whole life). A menu whose wrapper is gone is skipped
    and counted."""
    import shiboken6

    # Walked from the menu bar, QAction to QAction, each menu read as it is
    # fetched: going through allWidgets() instead, the dead wrappers there
    # (13 in one run) were the Tools menu's own, and the entry was not found.
    seen = []
    skipped = 0
    level = list(FreeCADGui.getMainWindow().menuBar().actions())
    for _ in range(3):
        below = []
        for action in level:
            text = action.text().replace("&", "")
            menu = action.menu()
            if menu is None:
                continue
            if not shiboken6.isValid(menu):
                skipped += 1
                continue
            seen.append(text)
            if text.lower().startswith("command history"):
                if skipped:
                    note("INFO %d menu wrappers were gone when looked at, and skipped" % skipped)
                return action, seen
            below.extend(menu.actions())
        level = below
    if skipped:
        note("INFO %d menu wrappers were gone when looked at, and skipped" % skipped)
    return None, seen


def state(action):
    action.menu().aboutToShow.emit()
    settle(0.3)
    menu = action.menu()
    # See-through is what setupMenuStyle() does for a sheet with a
    # background: frameless, and a translucent background. The attribute
    # alone does not tell it on macOS, where Qt's own style gives every
    # polished QMenu WA_TranslucentBackground and WA_NoSystemBackground (its
    # rounded corners; a bare PySide QMenu has both, the mini, 2026-12-01);
    # the frameless hint is the program's own.
    frameless = bool(menu.windowFlags() & Qt.FramelessWindowHint)
    through = frameless and menu.testAttribute(Qt.WA_TranslucentBackground)
    return through, "background" in menu.styleSheet()


def sheet(action):
    return action.menu().styleSheet()


def run():
    try:
        themes = FreeCADGui.listThemes()
        dark = [t for t in themes if t == "Dark"] or [t for t in themes if "dark" in t.lower()]
        if not check("there is a dark theme to apply", bool(dark), themes):
            return
        FreeCADGui.applyTheme(dark[0])
        settle(2.0)
        main = FreeCAD.ParamGet(MAIN)
        note("stylesheet %r, menu sheet %r; the palette's bright text is %s, its text %s" % (
            main.GetString("StyleSheet", ""), main.GetString("MenuStyleSheet", ""),
            QtWidgets.QApplication.palette().brightText().color().name(),
            QtWidgets.QApplication.palette().text().color().name()))
        action, seen = history_menu()
        if not check("Tools > Command history is a sub menu", action is not None,
                     "sub menus found: %s" % sorted(set(seen))[:80]):
            return
        through, background = state(action)
        check("with no menu sheet chosen it is not see-through", not through)
        check("and its own sheet sets no background", not background,
              " ".join(sheet(action).split())[:120])

        main.SetString("MenuStyleSheet", "Dark.qss")
        through, background = state(action)
        check("with Dark.qss chosen it is see-through", through and background)
        check("and its text is not the palette's bright text", "bright-text" not in sheet(action))

        main.SetString("MenuStyleSheet", "")
        through, background = state(action)
        check("with the choice taken away it is not", not through and not background)
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
