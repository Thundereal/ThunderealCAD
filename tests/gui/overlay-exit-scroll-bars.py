"""The program exits cleanly with text in overlaid views (register 500).

At exit with the overlay panels on, the program crashed in its teardown
(dell, dark look; light exited cleanly that time): Qt deleting an overlay
deletes the docks in its splitter, a report view or console going sets its
scroll bars' range as its document goes, and the overlay scroll bars placed
again then asked every overlay for its rectangles -- QTabBar::count() of a
tab bar already deleted, SIGSEGV.

The fix: the overlays say they are going as the first of them is destroyed,
and nothing asks them for rectangles after that. An overlay is destroyed
only with the main window -- a theme laying the panels out again, the
Overlay preset, a dock moved in or out move docks between the same four --
so GT_KIND=Relay checks that a theme applied and applied again leaves the
scroll bars placed as before.

The overlays as dell's runs had them: one Std_DockOverlayAll from the
default profile. A use after free crashes only when the memory freed has been
used again: dell's TechDraw page script crashed 9 runs in 10 on main (here 5
of 5), while these rows exited cleanly on main here (3 of 3). They guard the
clean exit and a theme laid out again; the red is that script's. GT_KIND names the theme applied, Dark or Light; Relay applies Light,
Classic and Light again. Then more text than either view shows, so each has
a scroll range that its document's going changes. Claims:
  - both views are in an overlay, and each has a scroll range past its
    height;
  - the report view folded none of its lines into a repeat ("(xN)"): they
    differ in letters inside its collapse key, so the range is the lines'
    own and not a fold's;
  - Relay: after the three themes, a spreadsheet's laid-over scroll bars
    show on a scroll; each is clear of every cover that counts, or, under
    an empty see-through Tasks panel (no cover, docs/HandsOnQueue.md entry
    233), drawn there and paged by a press on it; and with that panel not
    see-through, a cover that counts, they stop short of it;
  - the program exits with status 0: the driver fails a run whose process
    died after DONE (scripts/gui-test.sh).
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

QTest = QtTest.QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
THEME = os.environ.get("GT_KIND", "Dark")


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=600):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def overlay_of(w):
    while w is not None:
        if w.metaObject().className() == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def find(class_name):
    for w in QtWidgets.QApplication.allWidgets():
        if w.metaObject().className() == class_name:
            return w
    return None


def global_rect(w):
    return QtCore.QRect(w.mapToGlobal(QtCore.QPoint(0, 0)), w.size())


def cls(w):
    return w.metaObject().className()


def eye(tab):
    """An overlay's own see-through button"""
    for button in tab.findChildren(QtWidgets.QAbstractButton):
        if button.objectName() == "OBTN Transparent":
            return button
    return None


def counting(dock):
    """(rects, empty): what of a shown overlay covers the view under it, in
    screen coordinates. A see-through one that shows task views covers by
    the boxes in their panels, an empty Tasks panel by nothing (docs/
    HandsOnQueue.md entry 233, OverlayManager::coverRects); any other by
    the whole of it."""
    button = eye(dock)
    views = [t for t in dock.findChildren(QtWidgets.QWidget)
             if cls(t) == "Gui::TaskView::TaskView" and t.isVisible()]
    if views and button is not None and button.isChecked():
        boxes = []
        for t in views:
            for p in t.findChildren(QtWidgets.QWidget):
                if cls(p) == "Gui::TaskView::TaskPanel" and p.isVisible():
                    boxes += [global_rect(c) for c in p.children()
                              if isinstance(c, QtWidgets.QWidget) and c.isVisible()
                              and not c.isWindow()]
        return boxes, not boxes
    return [global_rect(dock)], False


def handle_rect(bar):
    """The bar's handle, local to the bar: a laid-over bar draws its handle
    alone, on a clear groove"""
    opt = QtWidgets.QStyleOptionSlider()
    bar.initStyleOption(opt)
    return bar.style().subControlRect(
        QtWidgets.QStyle.CC_ScrollBar, opt, QtWidgets.QStyle.SC_ScrollBarSlider, bar)


def groove_point(bar):
    """A point of the bar's groove away from its handle, local to the bar: a
    press there pages the bar, where one on the handle moves nothing"""
    handle = handle_rect(bar)
    r = bar.rect()
    if bar.orientation() == QtCore.Qt.Vertical:
        y = r.top() + r.height() // 8 if handle.center().y() > r.center().y() \
            else r.bottom() - r.height() // 8
        return QtCore.QPoint(r.center().x(), y)
    x = r.left() + r.width() // 8 if handle.center().x() > r.center().x() \
        else r.right() - r.width() // 8
    return QtCore.QPoint(x, r.center().y())


def reachable(leg, view, bar):
    """A bar under an empty Tasks panel is the user's all the same: drawn
    there, and a press on it pages the sheet"""
    handle = handle_rect(bar)
    rect = QtCore.QRect(bar.mapTo(mw(), handle.topLeft()), handle.size())
    shown = mw().grab(rect).toImage()
    bar.setVisible(False)
    hidden = mw().grab(rect).toImage()
    bar.setVisible(True)
    settle(100)
    differ = sum(1 for y in range(shown.height()) for x in range(shown.width())
                 if shown.pixel(x, y) != hidden.pixel(x, y))
    check("%s: the %s's handle under the empty Tasks panel is drawn there"
          % (leg, bar.objectName()),
          differ * 2 >= rect.width() * rect.height(),
          "%d of the handle's %d pixels are the bar's, handle %s"
          % (differ, rect.width() * rect.height(), rect.getRect()))
    own = view.verticalScrollBar() if bar.orientation() == QtCore.Qt.Vertical \
        else view.horizontalScrollBar()
    before = own.value()
    # pressed on the main window's own window, where the windowing system
    # puts a press: Qt hands it to the widget there, as a user's
    # The pointer there first, by two moves: what passes a press on through
    # a panel's clear ground reads the pointer, not the event
    # (OverlayManager's event filter, pointerPos())
    at = bar.mapTo(mw(), groove_point(bar))
    spot = mw().mapToGlobal(at)
    # a spot past the screen's edge takes no pointer: the press would land
    # where the pointer stopped, at the edge
    screen = QtGui.QGuiApplication.primaryScreen().geometry()
    if not check("%s: the press on the %s is on the screen" % (leg, bar.objectName()),
                 screen.contains(spot), (spot.toTuple(), screen.getRect())):
        return
    QtGui.QCursor.setPos(spot + QtCore.QPoint(-3, 0))
    settle(100)
    QtGui.QCursor.setPos(spot)
    settle(400)
    target = mw().childAt(at)
    QTest.mouseClick(mw().windowHandle(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    settle(500)
    check("%s: a press on the %s under the empty Tasks panel pages the sheet"
          % (leg, bar.objectName()), own.value() != before,
          "value %d -> %d of %d..%d (laid-over %d of %d, handle %s), pressed %s in the "
          "window, over %s" % (
              before, own.value(), own.minimum(), own.maximum(), bar.value(), bar.maximum(),
              handle_rect(bar).getRect(), at.toTuple(),
              "%s %r" % (cls(target), target.objectName()) if target else None))


def bars_check(leg, view):
    """The sheet's laid-over bars after a scroll: each clear of every cover
    that counts; one under an empty Tasks panel, drawn and pressed there"""
    bars = [b for b in view.findChildren(QtWidgets.QScrollBar)
            if b.objectName() in ("OverlayScrollBarV", "OverlayScrollBarH")]
    own = view.verticalScrollBar()
    own.setValue(own.maximum() // 2 + (1 if own.value() == own.maximum() // 2 else 0))
    settle(500)
    shown = [b for b in bars if b.isVisible()]
    check("%s: a scroll shows the laid-over bars" % leg, len(shown) == 2,
          [(b.objectName(), b.isVisible()) for b in bars])
    docks = [w for w in mw().findChildren(QtWidgets.QWidget)
             if cls(w) == "Gui::OverlayTabWidget" and w.isVisible() and w.count()]
    note("INFO %s: overlays shown %s, bars %s" % (
        leg, [(global_rect(d).getRect(), counting(d)[1]) for d in docks],
        [global_rect(b).getRect() for b in shown]))
    check("%s: there are overlays over the sheet" % leg, bool(docks), len(docks))
    covers = [r for d in docks for r in counting(d)[0]]
    under = [(b.objectName(), global_rect(b).getRect(), r.getRect())
             for b in shown for r in covers if global_rect(b).intersects(r)]
    check("%s: neither bar stands under a cover that counts" % leg, not under, under)
    for b in shown:
        if not under and any(counting(d)[1] and global_rect(b).intersects(global_rect(d))
                             for d in docks):
            reachable(leg, view, b)
            settle(300)
            own.setValue(own.maximum() // 2)
            settle(500)


def bars_placed():
    """A sheet's laid-over scroll bars, after a scroll, in two legs: the
    panels as the theme left them, the right one an empty see-through Tasks
    panel; and that panel not see-through, a cover that counts, which the
    bars must stop short of"""
    doc = FreeCAD.newDocument("OverlayRelay")
    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    sheet.set("A1", "1")
    sheet.set("Z300", "2")
    doc.recompute()
    sheet.ViewObject.doubleClicked()
    settle(2000)
    view = None
    for w in mw().findChildren(QtWidgets.QTableView):
        if w.isVisible() and cls(w) == "SpreadsheetGui::SheetTableView":
            view = w
    if not check("Relay: the sheet's view is open", view is not None):
        return
    # The window within the screen (Xvfb's is 1280x1024): a bar at the
    # right edge of a 1600 wide window lay past it, where no pointer goes
    screen = QtGui.QGuiApplication.primaryScreen().availableGeometry()
    if mw().frameGeometry().right() > screen.right() or mw().frameGeometry().bottom() > screen.bottom():
        mw().resize(min(mw().width(), screen.width() - 20), min(mw().height(), screen.height() - 40))
        mw().move(screen.topLeft())
        settle(1500)
    note("INFO Relay: window %s on the screen %s" % (
        mw().frameGeometry().getRect(), screen.getRect()))
    bars_check("Relay", view)
    # The Tasks panel's dock not see-through: all of it covers. The Combo
    # View here has no Model tab (the tree and the properties are docks of
    # their own), so this is the leg where the panel counts.
    right = [w for w in mw().findChildren(QtWidgets.QWidget)
             if cls(w) == "Gui::OverlayTabWidget" and w.isVisible() and w.count()
             and counting(w)[1]]
    if right:
        button = eye(right[0])
        button.click()
        settle(800)
        if check("Relay, the Tasks panel not see-through: it is not",
                 not button.isChecked()):
            bars_check("Relay, the Tasks panel not see-through", view)
        button.click()
        settle(800)
    else:
        note("INFO Relay: no empty see-through Tasks panel is shown; one leg only")


def tag(i):
    """Two letters naming line i: "Aa", "Ab", ... "Lz" for 300 lines"""
    return chr(ord("A") + i // 26) + chr(ord("a") + i % 26)


def run():
    try:
        themes = ["Light", "Classic", "Light"] if THEME == "Relay" else [THEME]
        for theme in themes:
            check("the %s theme applies" % theme, FreeCADGui.applyTheme(theme))
            settle(3500)
        mw().showNormal()
        mw().resize(1600, 1000)
        settle(500)
        # every dock overlaid, as one Std_DockOverlayAll from the default
        # profile lays them out (dell's runs)
        if find("Gui::PythonConsole") is None or overlay_of(find("Gui::PythonConsole")) is None:
            FreeCADGui.runCommand("Std_DockOverlayAll")
            settle(2500)
        for d in mw().findChildren(QtWidgets.QDockWidget):
            if d.objectName() in ("Python console", "Report view"):
                d.toggleViewAction().setChecked(True)
                d.show()
        settle(1000)
        FreeCAD.newDocument("OverlayExit")
        # Lines that differ in letters inside the report view's collapse key:
        # it skips digits, so 300 lines differing in a number alone folded
        # into a few "(xN)" lines that fit a 180 px panel, and the range was
        # 0 (ReportOutput::holdDuplicate, MessageCollapse.h)
        for i in range(300):
            FreeCAD.Console.PrintMessage("%s: a line of the report view, number %d\n"
                                         % (tag(i), i))
        for i in range(120):
            FreeCADGui.doCommand("Line%d = 'a line for the console, number %d'" % (i, i))
        settle(1500)
        for name, cls in (("the report view", "Gui::DockWnd::ReportOutput"),
                          ("the Python console", "Gui::PythonConsole")):
            w = find(cls)
            tab = overlay_of(w) if w is not None else None
            if not check("%s is in an overlay" % name, tab is not None,
                         tab.objectName() if tab is not None else None):
                continue
            bar = w.verticalScrollBar()
            if cls == "Gui::DockWnd::ReportOutput":
                doc = w.document()
                folded = [doc.findBlockByNumber(n).text()[:60] for n in range(doc.blockCount())
                          if re.search(r" \(x\d+\)$", doc.findBlockByNumber(n).text())]
                check("the report view folded none of the lines", not folded, folded[:3])
            check("%s has a scroll range past its height" % name, bar.maximum() > 0,
                  (bar.minimum(), bar.maximum()))
        if THEME == "Relay":
            bars_placed()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
