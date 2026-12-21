"""The idle task panel fits the Combo View at its fresh width (register 771).

mini, on the Mac: after a Draft tool the docked Combo View was back at its
150 px floor and Draft's idle "Modify Objects" box was cut ("Modify Ob...")
with a horizontal scroll bar under it. The box asked for 216 px: 200 of it a
fixed floor every task box took from QSint::ActionGroup, whatever it held,
the rest the panel's margins; what it holds needs about 139. The idle page
asks the dock for no room (501's ruling), and its titles and entries,
QToolButtons, neither wrap nor elide: the panel was scrolled and cut.

As ruled (notes, 2026-12-21): a box asks only for what its layout needs; a
title or an entry narrower than its text elides it with "..."; the Combo
View's least width is what the idle page's command boxes need, measured,
not a fixed 150. The jump while a dialog is shown stays (501).

The default docked layout, a fresh profile, Draft, a new document. Claims:
  - idle, nothing selected (Create Objects): the idle page has no horizontal
    scroll bar, and every title and entry in it shows its text whole;
  - a Line typed (two points), the line selected (Modify Objects): the same;
  - a title made narrower than its text ends in an ellipsis, not in a cut
    letter: the last ellipsis-wide stretch of its ink is no taller than half
    the font's x-height (the three dots), where a cut letter is as tall as
    the x-height or more;
  - unchanged from 501: the Line's panel widens the dock while it is shown,
    and the dock is back at its idle width after;
  - a command box whose title is wider than a quarter of the window (a long
    translated label): the Combo View is no wider than that quarter, the
    idle page has no horizontal scroll bar, and the title ends in an
    ellipsis (notes' cap, 2026-12-21).
Only command boxes count -- titles and command entries, the text a box
elides; a watcher holding other widgets keeps the user's width as 501 ruled
(GuiTaskPanelWidth*'s 560 px watcher).

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    cond = bool(cond)
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def combo_dock():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.objectName() == "Combo View":
            return d
    return None


def idle_area(d):
    """The task view's watchers' page: the shown scroll area holding the task panel"""
    for a in d.findChildren(QtWidgets.QScrollArea):
        w = a.widget()
        if a.isVisible() and w is not None and cls(w) == "Gui::TaskView::TaskPanel":
            return a
    return None


def labels(area):
    return [lab for lab in area.widget().findChildren(QtWidgets.QToolButton)
            if cls(lab) == "QSint::ActionLabel" and lab.isVisible() and lab.text()]


def fits(tag):
    d = combo_dock()
    a = idle_area(d)
    if not check("%s: the idle page is shown" % tag, a is not None):
        return
    hb = a.horizontalScrollBar()
    note("INFO %s: dock %d, viewport %d, panel %d (least %d)" % (
        tag, d.width(), a.viewport().width(), a.widget().width(),
        a.widget().minimumSizeHint().width()))
    check("%s: no horizontal scroll bar" % tag, not hb.isVisible(),
          "range 0..%d" % hb.maximum())
    labs = labels(a)
    check("%s: titles and entries are shown" % tag, len(labs) >= 2, len(labs))
    cut = ["%s %d<%d" % (lab.text(), lab.width(), lab.sizeHint().width()) for lab in labs
           if lab.width() < lab.sizeHint().width()]
    check("%s: every title and entry shows its text whole" % tag, not cut, cut)


def title_of(area, text):
    for lab in labels(area):
        if lab.text() == text:
            return lab
    return None


def ink(img, bg):
    """Columns -> (top, bottom) rows where img differs from bg"""
    cols = {}
    for x in range(img.width()):
        for y in range(img.height()):
            a = QtGui.QColor(img.pixel(x, y))
            b = QtGui.QColor(bg.pixel(x, y))
            if (abs(a.red() - b.red()) + abs(a.green() - b.green())
                    + abs(a.blue() - b.blue())) > 90:
                top, bot = cols.get(x, (y, y))
                cols[x] = (min(top, y), max(bot, y))
    return cols


def ends_in_ellipsis(tag, lab, text):
    """The label's drawn text ends in an ellipsis: the last ellipsis-wide stretch
    of its ink (against the label drawn with no text) is no taller than half
    the x-height"""
    width = lab.width()
    lab.setFixedWidth(width)
    shot = lab.grab().toImage()
    lab.setText("")
    settle(0.3)
    bg = lab.grab().toImage()
    lab.setText(text)
    lab.setMinimumWidth(0)
    lab.setMaximumWidth(16777215)
    settle(0.5)
    if not check("%s: the two pictures match in size" % tag, shot.size() == bg.size(),
                 (shot.size(), bg.size())):
        return
    cols = ink(shot, bg)
    fm = QtGui.QFontMetrics(lab.font())
    dots = fm.horizontalAdvance(chr(0x2026))
    if not check("%s: the title draws text" % tag, bool(cols), width):
        return
    last = max(cols)
    tail = [cols[x] for x in cols if x > last - dots]
    height = max(b for _, b in tail) - min(t for t, _ in tail) + 1
    note("INFO %s: %d of %d px, ink to x=%d of %d, last %d px of ink %d px tall, "
         "x-height %d" % (tag, width, lab.sizeHint().width(), last, shot.width(), dots, height,
                          fm.xHeight()))
    check("%s: the title ends in an ellipsis, not a cut letter" % tag,
          height <= max(2, fm.xHeight() // 2), (height, fm.xHeight()))


def elided_title(text):
    a = idle_area(combo_dock())
    lab = title_of(a, text) if a is not None else None
    if not check("the title %r is found" % text, lab is not None):
        return
    lab.setFixedWidth(max(40, lab.sizeHint().width() // 2))
    settle(0.5)
    ends_in_ellipsis("%r narrower than its text" % text, lab, text)


LONG = ("A command box title as long as a translated label can be, much wider than a "
        "quarter of the window")


class LongTitleWatcher:
    """An idle command box whose title is wider than a quarter of the window"""
    def __init__(self):
        self.commands = ["Draft_Line", "Draft_Wire"]
        self.title = LONG

    def shouldShow(self):
        return True


def capped():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Control.addTaskWatcher([LongTitleWatcher()])
    settle(2)
    d = combo_dock()
    a = idle_area(d)
    quarter = mw().width() // 4
    lab = title_of(a, LONG) if a is not None else None
    if not check("a long title: its box is shown", lab is not None):
        return
    note("INFO a long title: dock %d, a quarter of the window %d, the title's text needs %d" % (
        d.width(), quarter, lab.sizeHint().width()))
    check("a long title: the title is wider than a quarter of the window",
          lab.sizeHint().width() > quarter, (lab.sizeHint().width(), quarter))
    check("a long title: the Combo View is no wider than a quarter of the window",
          d.width() <= quarter + 4, (d.width(), quarter))
    check("a long title: no horizontal scroll bar", not a.horizontalScrollBar().isVisible(),
          "range 0..%d" % a.horizontalScrollBar().maximum())
    ends_in_ellipsis("a long title", lab, LONG)
    FreeCADGui.Control.clearTaskWatcher()
    settle(1)


def typed_line():
    FreeCADGui.runCommand("Draft_Line")
    settle(2)
    wide = combo_dock().width()
    tb = FreeCADGui.draftToolBar
    tb.x, tb.y, tb.z = 0.0, 0.0, 0.0
    tb.validatePoint()
    settle(1)
    tb.x, tb.y, tb.z = 100.0, 0.0, 0.0
    tb.validatePoint()
    settle(2.5)
    return wide


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCADGui.activateWorkbench("DraftWorkbench")
        settle(2)
        FreeCAD.newDocument("FreshWidth")
        settle(2.5)
        d = combo_dock()
        if not check("the Combo View is docked", d is not None and not d.isFloating()):
            return
        idle = d.width()
        fits("idle, nothing selected (Create Objects)")
        elided_title("Create Objects")
        wide = typed_line()
        after = combo_dock().width()
        note("INFO dock idle %d, the Line's panel %d, after %d" % (idle, wide, after))
        check("501: the Line's panel widens the dock while shown", wide > idle + 8,
              (idle, wide))
        check("501: after the Line the dock is back at its idle width",
              abs(after - idle) <= 4, (idle, after))
        check("a Line typed: the line is selected",
              len(FreeCADGui.Selection.getSelection()) == 1)
        fits("the line selected (Modify Objects)")
        elided_title("Modify Objects")
        capped()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        cmd = getattr(FreeCAD, "activeDraftCommand", None)
        if cmd is not None:
            try:
                cmd.finish()
            except Exception:
                pass
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
