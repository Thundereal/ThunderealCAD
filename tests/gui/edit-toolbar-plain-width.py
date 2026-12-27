"""A button of the Edit tool bar that has no menu is as wide as any plain button.

The user, hands-on: "why there is noticable margin at the right side of
Refresh and Share button". Under the Light and Dark themes (FreeCAD.qss),
Refresh and Share document were 45 px wide where every other plain icon
button was 33: a rule written when the Edit tool bar held only Undo and
Redo gave every button put there 14 px of right padding, menu or not.
Undo and Redo, menu buttons, get their room from the rule every menu
button has.

Claims, under each theme that uses FreeCAD.qss (Light, Dark):
  - the Edit tool bar shows Undo, Redo, Refresh and Share document;
  - Refresh and Share document are as wide as Std_ViewFitAll's button in
    the View tool bar, a plain button;
  - Undo and Redo are menu buttons as wide as Std_SelBack's, a menu button
    of the View tool bar: icon and strip, their width as it was.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MENU_BUTTON = QtWidgets.QToolButton.MenuButtonPopup


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def button_of(command):
    """The visible tool bar button of a command, and its tool bar"""
    actions = FreeCADGui.Command.get(command).getAction()
    # Undo and Redo put an action of their own in a tool bar, its menu
    # the undo history (UndoAction::addTo): known by its text
    texts = [a.text() for a in actions]
    for bar in mw().findChildren(QtWidgets.QToolBar):
        if not bar.isVisible():
            continue
        for action in bar.actions():
            widget = bar.widgetForAction(action)
            if not isinstance(widget, QtWidgets.QToolButton) or not widget.isVisible():
                continue
            shown = widget.defaultAction()
            if shown in actions or (shown is not None and shown.menu() is not None
                                    and shown.text() in texts):
                return bar, widget
    return None, None


COMMANDS = ("Std_ViewFitAll", "Std_SelBack", "Std_Undo", "Std_Redo", "Std_Refresh",
            "Std_ShareDocument")


def settled(seconds=10):
    """The bars are laid out for a theme one after the other, over some turns of the
    event loop: waits till the buttons' widths have been the same for half a second"""
    def widths():
        buttons = [button_of(command)[1] for command in COMMANDS]
        return [button and button.width() for button in buttons]

    end = time.monotonic() + seconds
    seen, since = widths(), time.monotonic()
    while time.monotonic() < end and time.monotonic() - since < 0.5:
        settle(50)
        now = widths()
        if now != seen:
            seen, since = now, time.monotonic()


def save_image(button, name):
    image = QtGui.QImage(button.size(), QtGui.QImage.Format_ARGB32)
    image.fill(0)
    button.render(image)
    image.save(os.path.join(OUT, name + ".png"))


def look(theme):
    sheet = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow").GetString(
        "StyleSheet", "")
    check("%s: the style sheet is FreeCAD.qss" % theme, sheet == "FreeCAD.qss", sheet)

    _, plain = button_of("Std_ViewFitAll")
    _, menu = button_of("Std_SelBack")
    if not check("%s: the View tool bar shows Std_ViewFitAll and Std_SelBack" % theme,
                 plain is not None and menu is not None):
        return
    note("INFO %s: Std_ViewFitAll %d px wide, Std_SelBack %d px" % (theme, plain.width(),
                                                                    menu.width()))
    for command in ("Std_Undo", "Std_Redo", "Std_Refresh", "Std_ShareDocument"):
        bar, button = button_of(command)
        if not check("%s: %s has a button in the Edit tool bar" % (theme, command),
                     button is not None and bar.objectName() == "Edit",
                     bar.objectName() if bar is not None else None):
            continue
        note("INFO %s: %s %d px wide" % (theme, command, button.width()))
        save_image(button, "%s-%s" % (theme, command))
        if command in ("Std_Undo", "Std_Redo"):
            check("%s: %s is a menu button as wide as Std_SelBack's" % (theme, command),
                  button.popupMode() == MENU_BUTTON and button.width() == menu.width(),
                  "%s, %d against %d" % (button.popupMode(), button.width(), menu.width()))
        else:
            check("%s: %s, with no menu, is as wide as Std_ViewFitAll's" % (theme, command),
                  button.width() == plain.width(),
                  "%d against %d" % (button.width(), plain.width()))


def run():
    for theme in ("Light", "Dark"):
        if not check("%s applies" % theme, FreeCADGui.applyTheme(theme)):
            continue
        settle(800)
        settled()
        look(theme)


def start():
    try:
        run()
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, start)
