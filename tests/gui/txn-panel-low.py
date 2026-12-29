# SPDX-License-Identifier: LGPL-2.1-or-later
"""The transaction panel docked can be made as low as its lists allow (register 1426).

With its tabs left of the lists the panel asked for the length of all of them, one after the
other, where a style has no scroll buttons: 450 on macOS, taken from the panels beside and above
it, the Property view left with 120.

The panel docked at the bottom, the Report view beside it, in the Classic, Light and Dark themes,
at 100 % and at 200 % (GT_RATIO). Claims:
  1. the tabs ask for no more height than their lists and one row of tabs, as they would above
     the lists; those there is no room for are scrolled to;
  2. made as low as it goes, the panel is its least height, and the Report view beside it no
     higher;
  3. ... and the lists' headers are level still;
  4. at an ordinary height every tab is whole, none behind an arrow. Floating, where the window
     has no such height for it: a screen of 1080 at 200 %.
Pictures <theme>-low.png and <theme>-ordinary.png of the panel go to notes.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RATIO = float(os.environ.get("GT_RATIO", "0"))
Qt = QtCore.Qt
NAMES = ("TransactionTabs", "TransactionVersionTabs")
ORDINARY = 420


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


def docks():
    """The dock of the transaction panel, the panel, and the dock of the Report view"""
    ours, panel, report = None, None, None
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            ours, panel = d, w
        elif d.objectName() == "Report view":
            report = d
    return ours, panel, report


def dock_all():
    """The Light and Dark themes come with the overlay on: every panel emptied"""
    for name in ("OverlayLeft", "OverlayRight", "OverlayTop", "OverlayBottom"):
        group = FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/" + name)
        group.SetBool("Transparent", False)
        group.SetString("Widgets", "")


def least(w):
    return w.minimumSizeHint().expandedTo(w.minimumSize()).height()


def level(what, panel):
    split = next(s for s in panel.findChildren(QtWidgets.QSplitter) if s.parentWidget() is panel)
    seen = {}
    for v in split.findChildren(QtWidgets.QTreeView):
        h = v.header()
        if v.isVisible() and h.isVisible() and v.height() > h.height():
            at = h.mapToGlobal(QtCore.QPoint(0, 0))
            seen[at.x()] = (at.y(), at.y() + h.height())
    check(what, len(seen) > 1 and len(set(seen.values())) == 1, seen)


def whole(what, tabs):
    bar = tabs.tabBar()
    out = [tabs.tabText(i) for i in range(tabs.count())
           if not bar.rect().adjusted(-1, -1, 1, 1).contains(bar.tabRect(i))]
    arrows = [b for b in bar.findChildren(QtWidgets.QToolButton) if b.isVisible()]
    check(what, not out and not arrows,
          (out, len(arrows), bar.height(), [bar.tabRect(i).height() for i in range(bar.count())]))


def high(dock, height):
    mw().resizeDocks([dock], [height], Qt.Vertical)
    pump(600)
    return dock.height()


def in_theme(theme, dock, panel, report):
    if not check("the %s theme applies" % theme, FreeCADGui.applyTheme(theme)):
        return
    dock_all()
    pump(1500)
    for d in (report, dock):
        d.setFloating(False)
        mw().addDockWidget(Qt.BottomDockWidgetArea, d)
        d.show()
    mw().splitDockWidget(report, dock, Qt.Horizontal)
    mw().resizeDocks([report, dock], [300, 1500], Qt.Horizontal)
    pump(800)
    main, detail = (panel.findChild(QtWidgets.QTabWidget, name) for name in NAMES)
    if not check("%s: the two rows of tabs are there" % theme, main and detail):
        return
    for index, what in ((0, "transactions"), (1, "versions")):
        main.setCurrentIndex(index)
        pump(300)
        for tabs in (main, detail):
            lists = max(least(tabs.widget(i)) for i in range(tabs.count()))
            row = max(tabs.tabBar().tabRect(i).width() for i in range(tabs.count()))
            check("1. %s, %s: %s asks for its lists and a row of tabs at most"
                  % (theme, what, tabs.objectName()),
                  least(tabs) <= lists + row + 4 and tabs.usesScrollButtons(),
                  (least(tabs), lists, row, least(tabs.tabBar()), tabs.usesScrollButtons()))
        got = high(dock, 1)
        check("2. %s, %s: as low as it goes it is its least height" % (theme, what),
              abs(got - least(dock)) <= 4, (got, least(dock), least(panel)))
        check("2. %s, %s: the Report view beside it is no higher" % (theme, what),
              report.isVisible() and report.height() <= got + 4, (report.height(), got))
        level("3. %s, %s: the headers are level" % (theme, what), panel)
        panel.grab().save(os.path.join(OUT, "%s-%s-low.png" % (theme.lower(), what)))
        got = high(dock, ORDINARY)
        if got < ORDINARY - 10:
            dock.setFloating(True)
            dock.resize(900, ORDINARY)
            pump(600)
            got = dock.height()
        check("4. %s, %s: the panel has an ordinary height" % (theme, what),
              got >= ORDINARY - 10, got)
        whole("4. %s, %s: at %d every tab of the lists is whole" % (theme, what, got), main)
        if index:
            whole("4. %s: at %d every tab of a version's detail is whole" % (theme, got), detail)
        panel.grab().save(os.path.join(OUT, "%s-%s-ordinary.png" % (theme.lower(), what)))
        if dock.isFloating():
            dock.setFloating(False)
            pump(600)


def run():
    doc = None
    try:
        if RATIO:
            now = mw().devicePixelRatioF()
            own = now / float(os.environ.get("QT_SCALE_FACTOR", "1"))
            if own != 1 and now != RATIO:
                note("SKIP the screen has a scale of %g of its own, which QT_SCALE_FACTOR "
                     "multiplies: %g here, not %g" % (own, now, RATIO))
                return
            check("the screen's ratio is %g" % RATIO, now == RATIO, now)
        mw().showMaximized()
        doc = FreeCAD.newDocument("PanelLow")
        doc.UndoMode = 1
        for i in range(8):
            doc.openTransaction("Step %d" % i)
            doc.addObject("Part::Box", "Box%d" % i).Length = 10 + i
            doc.recompute()
            doc.commitTransaction()
            if i == 4:
                doc.snapshotTransactionLog()
        dock, panel, report = docks()
        if not check("the panels are there", panel is not None and report is not None):
            return
        dock.show()
        until = time.time() + 20
        lists = [v for v in panel.findChildren(QtWidgets.QTreeView) if v.model() is not None]
        while time.time() < until and max(v.model().rowCount() for v in lists) < 8:
            pump(200)
        for theme in ("Classic", "Light", "Dark"):
            in_theme(theme, dock, panel, report)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if doc is not None:
            FreeCAD.closeDocument(doc.Name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
