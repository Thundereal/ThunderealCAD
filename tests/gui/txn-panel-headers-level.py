# SPDX-License-Identifier: LGPL-2.1-or-later
"""The transaction panel's lists and their detail have their headers at one height.

The user: "the transaction panel uses a tab widget to allow switching transactions, versions,
and kept. make the tab show at the left side instead of top so that the list view header align
with the detail list view". A row of tabs above a list put its header, and every row, a tab's
height below the ones beside it; a version's detail has tabs of its own, "Changed since" and
"Entries", which did the same the other way.

The panel floated wide, its panes side by side, in the Classic, Light and Dark themes. Claims:
  1. on "Transactions" the headers of the graph, the list and the operations are level, top and
     bottom;
  2. on "Versions" the versions' header is level with "Changed since" and with "Entries";
  3. the tabs of both stand left of their lists, every one whole and none behind an arrow, in
     the wide panel and in a tall one;
  4. a click on a tab shows its list.
Pictures <theme>-<tab>.png of the panel, its own drawing, go to notes.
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
Qt = QtCore.Qt
STEPS = 8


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


def panel():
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


def tabs_of(log, first):
    for t in log.findChildren(QtWidgets.QTabWidget):
        if t.count() and t.tabText(0) == first:
            return t
    return None


def heads(root):
    """The header of each list shown in `root`, left to right: its top and bottom on the screen"""
    found = []
    for v in root.findChildren(QtWidgets.QTreeView):
        h = v.header()
        if v.isVisible() and h.isVisible():
            at = h.mapToGlobal(QtCore.QPoint(0, 0))
            found.append((at.x(), at.y(), at.y() + h.height()))
    return [(top, bottom) for _x, top, bottom in sorted(found)]


def level(what, log, lists):
    """`lists` headers are shown in the panel's panes, all at one height"""
    split = next(s for s in log.findChildren(QtWidgets.QSplitter) if s.parentWidget() is log)
    seen = heads(split)
    check(what, len(seen) == lists and len(set(seen)) == 1, seen)


def at_the_left(what, tabs):
    bar, page = tabs.tabBar(), tabs.currentWidget()
    right = bar.mapTo(tabs, QtCore.QPoint(bar.width(), 0)).x()
    left = page.mapTo(tabs, QtCore.QPoint(0, 0)).x()
    top = page.mapTo(tabs, QtCore.QPoint(0, 0)).y()
    check("3. %s: the tabs stand left of the list" % what, right <= left + 2 and top <= 4,
          "the bar ends at %d, the list begins at %d, %d down" % (right, left, top))
    out = [tabs.tabText(i) for i in range(tabs.count())
           if not bar.rect().adjusted(-1, -1, 1, 1).contains(bar.tabRect(i))]
    arrows = [b for b in bar.findChildren(QtWidgets.QToolButton) if b.isVisible()]
    check("3. %s: every tab is whole, none behind an arrow" % what, not out and not arrows,
          (out, len(arrows), bar.height(), [bar.tabRect(i).height() for i in range(bar.count())]))


def choose(tabs, index):
    bar = tabs.tabBar()
    QTest.mouseClick(bar, Qt.LeftButton, Qt.NoModifier, bar.tabRect(index).center())
    pump(300)
    return tabs.currentIndex() == index


def picture(log, name):
    """The status names the log's file in the run's own folder: not in a picture"""
    status = log.findChild(QtWidgets.QLabel, "logStatus")
    note("PICTURE %s, the status: %s" % (name, status.text() if status else None))
    log.grab().save(os.path.join(OUT, name))


def in_theme(theme, dock, log):
    if not check("the %s theme applies" % theme, FreeCADGui.applyTheme(theme)):
        return
    dock_all()
    pump(1500)
    dock.show()
    dock.setFloating(True)
    dock.resize(1500, 450)
    pump(500)
    main, detail = tabs_of(log, "Transactions"), tabs_of(log, "Changed since")
    if not check("%s: the two rows of tabs are there" % theme, main and detail):
        return
    check("4. %s: a click shows the transactions" % theme, choose(main, 0))
    level("1. %s: the graph's, the list's and the operations' headers are level" % theme, log, 3)
    at_the_left("%s, transactions" % theme, main)
    picture(log, "%s-transactions.png" % theme.lower())

    check("4. %s: a click shows the versions" % theme, choose(main, 1))
    rows = main.currentWidget()
    if rows.topLevelItemCount():
        rows.setCurrentItem(rows.topLevelItem(0))
    pump(500)
    for index, name in enumerate(("Changed since", "Entries")):
        check("4. %s: a click shows '%s'" % (theme, name), choose(detail, index))
        level("2. %s: the versions' header is level with that of '%s'" % (theme, name), log, 2)
    at_the_left("%s, a version's detail" % theme, detail)
    picture(log, "%s-versions.png" % theme.lower())
    check("4. %s: a click shows the kept" % theme, choose(main, 2))
    picture(log, "%s-kept.png" % theme.lower())

    dock.resize(480, 900)
    pump(500)
    choose(main, 1)
    at_the_left("%s, tall" % theme, main)
    at_the_left("%s, tall, a version's detail" % theme, detail)
    choose(main, 0)
    picture(log, "%s-tall.png" % theme.lower())


def run():
    doc = None
    try:
        doc = FreeCAD.newDocument("HeadersLevel")
        doc.UndoMode = 1
        for i in range(STEPS):
            doc.openTransaction("Step %d" % i)
            box = doc.addObject("Part::Box", "Box%d" % i)
            box.Length = 10 + i
            doc.recompute()
            doc.commitTransaction()
            if i == STEPS // 2:
                doc.snapshotTransactionLog()
        dock, log = panel()
        if not check("the transaction panel is there", log is not None):
            return
        dock.show()
        until = time.time() + 20
        lists = [v for v in log.findChildren(QtWidgets.QTreeView) if v.model() is not None]
        while time.time() < until and max(v.model().rowCount() for v in lists) < STEPS:
            pump(200)
        for theme in ("Classic", "Light", "Dark"):
            in_theme(theme, dock, log)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if doc is not None:
            FreeCAD.closeDocument(doc.Name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
