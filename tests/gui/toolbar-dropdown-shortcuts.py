"""A tool bar's drop-down says each entry's shortcut, on macOS too; a context menu keeps
the platform's way (register 650).

The user's ruling: "toolbar group drop-downs show their shortcuts on mac; context menus
keep the mac convention". QMenu takes a menu no menu bar or other menu opened for a
context menu, and on macOS (Qt::AA_DontShowShortcutsInContextMenus) leaves out a context
menu's shortcuts: the View selection button's drop-down had no "V, S" beside Fit
selection.

What is judged is what the menus draw: each popped up beside the main window, a picture
of the menu taken (QWidget.grab, never the screen), and the ink in the right part of the
Fit selection row, where a shortcut is drawn and the entry's own text does not reach.
Claims:
  1. the View selection button's drop-down draws a shortcut beside Fit selection;
  2. once it is closed, the entry is as it was: its action's "shortcut in a context
     menu" is the platform's again;
  3. a context menu with the same entry draws one only where the platform shows them
     (not on macOS). Fit selection is in the 3D view's context menu, under View
     selection, as this same action; it is in no tree context menu.
"""
import os
import sys
import traceback

import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def ink_right(menu, action, tag):
    """the pixels unlike the row's ground in the right third of the row of
    `action`, in a picture of `menu` popped up beside the main window"""
    pos = mw().mapToGlobal(QtCore.QPoint(60, 60))
    menu.popup(pos)
    pump(0.4)
    img = menu.grab().toImage()
    img.save(os.path.join(OUT, tag + ".png"))
    r = menu.actionGeometry(action)
    menu.hide()
    pump(0.2)
    if r.isEmpty():
        return -1, r
    # the ground: the colour the row has most of
    counts = {}
    for y in range(r.top() + 1, r.bottom()):
        for x in range(r.left() + 2, r.right() - 2):
            c = img.pixel(x, y)
            counts[c] = counts.get(c, 0) + 1
    ground = QtGui.QColor(max(counts, key=counts.get))
    ink = 0
    start = r.left() + (2 * r.width()) // 3
    for y in range(r.top() + 1, r.bottom()):
        for x in range(start, r.right() - 2):
            c = QtGui.QColor(img.pixel(x, y))
            # the entries are greyed with no document open: faint ink counts
            if abs(c.lightness() - ground.lightness()) > 25:
                ink += 1
    return ink, r


def run():
    try:
        pump(1.0)
        # the button whose drop-down lists Fit selection: View selection's,
        # whose face is the entry used last
        def fits(menu):
            return [a for a in menu.actions() if a.text().replace("&", "") == "Fit selection"]

        buttons = [b for b in mw().findChildren(QtWidgets.QToolButton)
                   if b.menu() is not None and b.isVisible() and fits(b.menu())]
        if not check("the View selection button and its drop-down are there", bool(buttons),
                     [b.toolTip() for b in mw().findChildren(QtWidgets.QToolButton)
                      if b.menu() is not None][:8]):
            return
        drop = buttons[0].menu()
        fit = fits(drop)
        if not check("Fit selection is in it, with a shortcut", bool(fit)
                     and not fit[0].shortcut().isEmpty(),
                     fit and fit[0].shortcut().toString()):
            return
        fit = fit[0]
        hidden = QtWidgets.QApplication.testAttribute(
            QtCore.Qt.AA_DontShowShortcutsInContextMenus)
        before = fit.isShortcutVisibleInContextMenu()
        note("INFO %s; context menus hide shortcuts: %s; the entry's own setting: %s; "
             "its shortcut %s" % (sys.platform, hidden, before,
                                  fit.shortcut().toString(QtGui.QKeySequence.NativeText)))

        # 1. the drop-down
        ink, r = ink_right(drop, fit, "drop-down")
        note("INFO the drop-down's Fit selection row %s: %d ink pixels right" % (r, ink))
        check("1. the drop-down draws a shortcut beside Fit selection", ink > 10, ink)

        # 2. back as it was
        check("2. closed, the entry's setting is as it was",
              fit.isShortcutVisibleInContextMenu() == before,
              (fit.isShortcutVisibleInContextMenu(), before))

        # 3. a context menu with the same entry
        ctx = QtWidgets.QMenu(mw())
        ctx.addAction(fit)
        ctx.addAction("A wide entry, wider than Fit selection and its shortcut together")
        ink, r = ink_right(ctx, fit, "context-menu")
        note("INFO the context menu's Fit selection row %s: %d ink pixels right" % (r, ink))
        if hidden:
            check("3. a context menu draws no shortcut, as the platform has it", ink == 0, ink)
        else:
            check("3. a context menu draws the shortcut, as the platform has it", ink > 10,
                  ink)
        ctx.deleteLater()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
