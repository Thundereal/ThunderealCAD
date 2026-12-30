# SPDX-License-Identifier: LGPL-2.1-or-later
"""The transaction panel keeps no room for a line its compare row does not have (1471).

The user, the panel docked at the bottom of a wide window: "the transaction panel is at its minimum
height when docked at bottom, but it can obviously be shorter". The row "Compare in the 3D view"
stood in one line and asked for two at any width: 30 px of 281.

In the Classic, Light and Dark themes, and in Classic with a larger font. Claims:
  1. docked at the bottom, wide: the row is one line and asks for one; the panel at its lowest is
     its rows and the lists at their least, nothing over;
  2. docked at the right, narrow: the row is two lines, asks for two, and nothing of it is cut or
     lies over another;
  3. from one to the other and back in one session: the same both ways, and the low panel moved to
     the side has the room of its second line;
  4. floating, at its lowest and wide, made narrow: it grows by the line, nothing cut; wide again
     it can be made as low as before.
Pictures <look>-bottom.png, -right.png and -floating.png of the panel go to notes.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt
NARROW = 280


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(ms):
    QTest.qWait(ms)


def mw():
    return FreeCADGui.getMainWindow()


def panel_dock():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def dock_all():
    """The Light and Dark themes come with the overlay on: every panel emptied"""
    for name in ("OverlayLeft", "OverlayRight", "OverlayTop", "OverlayBottom"):
        group = FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/" + name)
        group.SetBool("Transparent", False)
        group.SetString("Widgets", "")


def least(w):
    return w.minimumSizeHint().expandedTo(w.minimumSize()).height()


def bar_of(panel):
    return panel.findChild(QtWidgets.QWidget, "TransactionDiffBar")


def parts(bar):
    """The row's two parts as they stand in it, by height above"""
    return sorted((w.geometry() for w in bar.children()
                   if isinstance(w, QtWidgets.QWidget) and w.isVisible()),
                  key=lambda r: (r.top(), r.left()))


def lines(bar):
    a, b = parts(bar)
    return 1 if a.bottom() >= b.top() else 2


def whole(what, bar):
    a, b = parts(bar)
    tall = [w.minimumSizeHint().height() for w in bar.children()
            if isinstance(w, QtWidgets.QWidget) and w.isVisible()]
    check(what + ": nothing of the row is cut, no part over the other",
          bar.rect().contains(a) and bar.rect().contains(b) and not a.intersects(b)
          and min(a.height(), b.height()) >= min(tall),
          (bar.rect(), a, b, tall))


def slack(panel):
    """How much higher than its least the lists' splitter is"""
    split = next(s for s in panel.findChildren(QtWidgets.QSplitter) if s.parentWidget() is panel)
    return split.height() - least(split)


def at_the_bottom(look, dock, panel):
    # alone there: how the width is shared with others is not this test's
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d is not dock and d.isVisible() and not d.isFloating() \
                and mw().dockWidgetArea(d) == Qt.BottomDockWidgetArea:
            d.hide()
    mw().addDockWidget(Qt.BottomDockWidgetArea, dock)
    dock.show()
    pump(500)
    mw().resizeDocks([dock], [1], Qt.Vertical)
    pump(700)
    bar = bar_of(panel)
    check("1. %s, at the bottom: the row is one line" % look, lines(bar) == 1, parts(bar))
    check("1. %s, at the bottom: and asks for one" % look, least(bar) <= bar.height(),
          (least(bar), bar.height(), bar.width()))
    check("1. %s, at the bottom: at its lowest nothing is over" % look,
          slack(panel) <= 2 and abs(dock.height() - least(dock)) <= 2,
          (slack(panel), dock.height(), least(dock)))
    whole("1. %s, at the bottom" % look, bar)
    return dock.height()


def at_the_right(look, dock, panel):
    mw().addDockWidget(Qt.RightDockWidgetArea, dock)
    pump(500)
    mw().resizeDocks([dock], [NARROW], Qt.Horizontal)
    pump(700)
    bar = bar_of(panel)
    check("2. %s, at the right: the row is two lines" % look, lines(bar) == 2,
          (dock.width(), parts(bar)))
    check("2. %s, at the right: and asks for two" % look,
          least(bar) >= parts(bar)[1].bottom() + 1, (least(bar), parts(bar)))
    whole("2. %s, at the right, %d wide" % (look, dock.width()), bar)
    check("2. %s, at the right: the lists have their least" % look, slack(panel) >= 0,
          slack(panel))


def wide_and_low(dock):
    """As a user drags it: wide first, then the least height it has when it is wide"""
    dock.resize(1400, dock.height())
    pump(700)
    dock.resize(1400, 100)
    pump(700)


def floating(look, dock, panel):
    dock.setFloating(True)
    pump(400)
    wide_and_low(dock)
    bar = bar_of(panel)
    low = dock.height()
    check("4. %s, floating wide: one line, nothing over" % look,
          lines(bar) == 1 and slack(panel) <= 2, (lines(bar), slack(panel), low))
    dock.resize(NARROW, low)
    pump(900)
    check("4. %s, floating, made narrow: two lines, and higher by one" % look,
          lines(bar) == 2 and dock.height() > low, (dock.size(), low, parts(bar)))
    whole("4. %s, floating narrow" % look, bar)
    check("4. %s, floating narrow: the lists have their least" % look, slack(panel) >= 0,
          slack(panel))
    panel.grab().save(os.path.join(OUT, "%s-floating.png" % look.lower().replace(" ", "-")))
    wide_and_low(dock)
    check("4. %s, floating, wide again: as low as before" % look,
          lines(bar) == 1 and abs(dock.height() - low) <= 2, (dock.size(), low))
    dock.setFloating(False)
    pump(400)


def in_look(look, dock, panel):
    pump(1200)
    name = look.lower().replace(" ", "-")
    low = at_the_bottom(look, dock, panel)
    panel.grab().save(os.path.join(OUT, name + "-bottom.png"))
    at_the_right(look, dock, panel)
    panel.grab().save(os.path.join(OUT, name + "-right.png"))
    again = at_the_bottom(look + ", back again", dock, panel)
    check("3. %s: at the bottom again it is as low as before" % look, abs(again - low) <= 2,
          (again, low))
    at_the_right(look + ", once more", dock, panel)
    floating(look, dock, panel)
    note("INFO %s: the lowest at the bottom %d" % (look, low))


def run():
    doc = None
    try:
        mw().showNormal()
        mw().resize(1900, 1000)
        doc = FreeCAD.newDocument("CompareRow")
        doc.UndoMode = 1
        for i in range(8):
            doc.openTransaction("Step %d" % i)
            doc.addObject("Part::Box", "Box%d" % i).Length = 10 + i
            doc.recompute()
            doc.commitTransaction()
        dock, panel = panel_dock()
        if not check("the panel is there", panel is not None):
            return
        dock.setFloating(False)
        dock.show()
        until = time.time() + 20
        lists = [v for v in panel.findChildren(QtWidgets.QTreeView) if v.model() is not None]
        while time.time() < until and max(v.model().rowCount() for v in lists) < 8:
            pump(200)
        for theme in ("Light", "Dark", "Classic"):
            if check("the %s theme applies" % theme, FreeCADGui.applyTheme(theme)):
                dock_all()
                in_look(theme, dock, panel)
        at_the_bottom("Classic, before the larger font", dock, panel)
        high = bar_of(panel).height()
        # on each of them: on Windows a button has a font of its own, not its parent's
        for w in panel.findChildren(QtWidgets.QWidget):
            font = QtGui.QFont(w.font())
            font.setPointSizeF(max(font.pointSizeF(), 8) + 5)
            w.setFont(font)
        in_look("Classic larger font", dock, panel)
        at_the_bottom("Classic larger font, the last", dock, panel)
        check("the larger font is the row's", bar_of(panel).height() > high,
              (bar_of(panel).height(), high))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if doc is not None:
            FreeCAD.closeDocument(doc.Name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
