"""A tool button keeps one connection to its action, however often the action
changes.

Qt 6.11.2's QToolButton answers every ActionChanged of its own action with
setDefaultAction() of that same action, which connects QAction::changed to
the button once more and never drops the old one (QTBUG-147826, fixed
upstream in qtbase 4b30fc623b). Every enable/disable flip MainWindow's
_updateActions made added one connection per button showing the action, for
the whole session: on 6.11.2 a box selected and cleared 1000 times left
Std_Copy's changed() with 1006 receivers, and with 10000 of them one flip
cost 202 us instead of 1 us. GUIApplication drops the connection before Qt
makes it again (GuiApplication.cpp, keepOneDefaultActionConnection).

No version check: on a Qt that carries the upstream fix the count stays flat
with or without the workaround, and this test passes either way.

Claims, for a button a QToolBar made for an action of this script's own, for
Std_Copy's button in the application's tool bars, and for one of FreeCAD's own
buttons that set their default action by hand (an overlay panel's title
button, Gui::OverlayToolButton):
  - 100 enable/disable flips of the action leave the receivers of its
    changed() where they were, and not at none;
  - afterwards the button still follows the action: its text, icon, enabled
    state, checked state and tool tip, each changed once;
  - the overlay title button still follows its action's visibility, which a
    connection of FreeCAD's own from the action's changed() carries: the
    workaround drops every connection from changed() to the button, and this
    one had the button as its context, so it went too.

The overlay button is the first by its object names, from the main window
down, among those whose action is visible. QApplication.allWidgets() has no
fixed order, and some title buttons' actions are hidden while they have
nothing to do: OBTN TaskHost's, while no task panel can be sent to a view.
Qt reports an invisible QAction as disabled whatever setEnabled() says, so
for such a button the enabled claim would fail whether or not the button
follows its action.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STEPS = []
S = {}
SIG = QtCore.SIGNAL("changed()")
FLIPS = 100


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


def cls(w):
    return w.metaObject().className()


def plain(button):
    """A button Qt connects again on every change of its action: its default
    action and the button itself have no menu, and it shows no other action."""
    a = button.defaultAction()
    return (a is not None and a.menu() is None and button.menu() is None
            and len(button.actions()) <= 1)


def path(w):
    """The object names from the top widget down to w: a title button's name
    repeats in every overlay panel, the path does not."""
    names = []
    while w is not None:
        names.append(w.objectName())
        w = w.parentWidget()
    return "/".join(reversed(names))


def tool_buttons():
    # the button is kept with its action: PySide lets the action's wrapper
    # go with the button's
    out = []
    for w in QtWidgets.QApplication.allWidgets():
        if isinstance(w, QtWidgets.QToolButton) and shiboken6.isValid(w) \
                and w.defaultAction() is not None:
            out.append(w)
    return out


def start():
    assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
    buttons = tool_buttons()
    top = sorted(((b.defaultAction().receivers(SIG),
                   b.defaultAction().objectName() or b.defaultAction().text(), cls(b))
                  for b in buttons), reverse=True)[:6]
    note("INFO %d tool buttons with an action; most receivers at start: %s" % (len(buttons), top))
    cases = []
    # a button a QToolBar makes, for an action of this script's own
    bar = QtWidgets.QToolBar("GtOneConnection", mw())
    bar.setObjectName("GtOneConnection")
    mw().addToolBar(bar)
    act = QtGui.QAction("GtAction", mw())
    act.setObjectName("GtAction")
    bar.addAction(act)
    S["keep"] = [bar, act]
    settle(200)
    b = bar.widgetForAction(act)
    cases.append(("a QToolBar's button", b))
    # Std_Copy's button in the application's own tool bars
    for w in buttons:
        if (w.defaultAction().objectName() == "Std_Copy" and plain(w)
                and isinstance(w.parentWidget(), QtWidgets.QToolBar)):
            cases.append(("Std_Copy's tool-bar button", w))
            break
    else:
        note("FAIL no tool-bar button for Std_Copy")
    # one of FreeCAD's own buttons that sets its default action by hand: the
    # first by name whose action is visible (see the header)
    overlay = sorted((w for w in buttons
                      if cls(w) == "Gui::OverlayToolButton" and plain(w)
                      and w.defaultAction().isVisible()), key=path)
    if overlay:
        w = overlay[0]
        note("INFO the overlay title button: %s (of %d with a plain, visible action)"
             % (path(w), len(overlay)))
        cases.append(("an overlay title button (%s)" % w.objectName(), w))
    else:
        note("FAIL no Gui::OverlayToolButton with a plain, visible action")
    S["cases"] = cases


def flips():
    for label, b in S["cases"]:
        a = b.defaultAction()
        was = a.isEnabled()
        before = a.receivers(SIG)
        for _ in range(FLIPS):
            a.setEnabled(not a.isEnabled())
        if a.isEnabled() != was:
            a.setEnabled(was)
        settle(50)
        after = a.receivers(SIG)
        check("%s: %d flips leave changed() with the receivers it had" % (label, FLIPS),
              after == before and after > 0, "before %d, after %d" % (before, after))


def follows():
    pix = QtGui.QPixmap(16, 16)
    pix.fill(QtGui.QColor(200, 30, 30))
    icon = QtGui.QIcon(pix)
    for label, b in S["cases"]:
        a = b.defaultAction()
        old = (a.text(), a.icon(), a.isEnabled(), a.isCheckable(), a.isChecked(), a.toolTip())
        res = []
        a.setText("GtText")
        res.append(("text", b.text() == "GtText", b.text()))
        a.setIcon(icon)
        res.append(("icon", b.icon().cacheKey() == a.icon().cacheKey(), ""))
        a.setEnabled(False)
        res.append(("disabled", not b.isEnabled(), b.isEnabled()))
        a.setEnabled(True)
        res.append(("enabled", b.isEnabled(), b.isEnabled()))
        a.setCheckable(True)
        a.setChecked(True)
        res.append(("checked", b.isCheckable() and b.isChecked(), (b.isCheckable(), b.isChecked())))
        a.setToolTip("GtTip")
        res.append(("tool tip", b.toolTip() == "GtTip", b.toolTip()))
        bad = [(n, d) for n, ok, d in res if not ok]
        check("%s: still follows its action (text, icon, enabled, checked, tool tip)" % label,
              not bad, bad)
        a.setText(old[0])
        a.setIcon(old[1])
        a.setChecked(old[4])
        a.setCheckable(old[3])
        a.setEnabled(old[2])
        a.setToolTip(old[5])
        if "overlay" in label:
            vis = a.isVisible()
            a.setVisible(False)
            hidden = b.isHidden()
            a.setVisible(True)
            shown = not b.isHidden()
            a.setVisible(vis)
            check("%s: still follows its action's visibility" % label,
                  hidden and shown, "hidden %s, shown again %s" % (hidden, shown))


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(500, advance)


STEPS[:] = [start, flips, follows]
QtCore.QTimer.singleShot(3000, advance)
