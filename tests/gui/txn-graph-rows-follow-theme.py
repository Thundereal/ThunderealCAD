# SPDX-License-Identifier: LGPL-2.1-or-later
"""The transaction panel's graph keeps its rows level with the list's when the theme changes (1373).

A row of the list is 18 px high in Classic and 16 in Light and Dark on Windows; elsewhere the three
may have one height. The graph beside it measured its rows once for a font and the themes' font is
one, so a theme changed while the program ran left its rows as they were: each stood 2 px further
from its row of the list, a whole row off by the eighth.

A document of a dozen steps, the panel floated, the themes one after the other. Claims:
  1. in each theme every row of the graph shown has the top and the height of the list's;
  2. the same where the theme changed with the panel hidden, shown again after;
  3. the same with the style sheet alone taken off and put on again, and with a larger font;
  4. the same with a sheet of this test's own on top, which makes every row 9 px higher, and off
     again: whatever the themes do, the height changes here, and that is claimed of the list alone.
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
STEPS = 12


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


def the_two(log):
    """The graph's view and the list: two views over one model, the graph's own column shown in
    the one and hidden in the other"""
    graph = rows = None
    for v in log.findChildren(QtWidgets.QTreeView):
        m = v.model()
        if m is None or m.columnCount() < 5:
            continue
        titles = [str(m.headerData(c, QtCore.Qt.Horizontal)) for c in range(m.columnCount())]
        if "Graph" not in titles or "Objects" not in titles:
            continue
        if v.isColumnHidden(titles.index("Graph")):
            rows = v
        else:
            graph = v
    return graph, rows


def places(view):
    """The top on the screen and the height of each row shown whole"""
    m = view.model()
    column = next(c for c in range(m.columnCount()) if not view.isColumnHidden(c))
    port, found = view.viewport(), []
    for r in range(m.rowCount()):
        rect = view.visualRect(m.index(r, column))
        if rect.isValid() and rect.top() >= 0 and rect.bottom() < port.height():
            found.append((port.mapToGlobal(rect.topLeft()).y(), rect.height()))
    return found


def level(what, graph, rows):
    a, b = places(graph), places(rows)
    n = min(len(a), len(b))
    off = [(i, a[i], b[i]) for i in range(n) if a[i] != b[i]]
    check("%s: the graph's rows are level with the list's" % what, n >= 8 and not off,
          "%d rows, %d px and %d px high, %d off%s"
          % (n, a[0][1] if a else 0, b[0][1] if b else 0, len(off),
             ", the last by %d px" % (off[-1][1][0] - off[-1][2][0]) if off else ""))
    return b[0][1] if b else 0


def themed(theme):
    ok = FreeCADGui.applyTheme(theme)
    dock_all()
    pump(1500)
    return check("the %s theme applies" % theme, ok)


def run():
    doc = None
    try:
        doc = FreeCAD.newDocument("GraphRowsTheme")
        doc.UndoMode = 1
        for i in range(STEPS):
            doc.openTransaction("Step %d" % i)
            box = doc.addObject("Part::Box", "Box%d" % i)
            box.Length = 10 + i
            doc.recompute()
            doc.commitTransaction()
        dock, log = panel()
        if not check("the transaction panel is there", log is not None):
            return

        def shown():
            dock.show()
            dock.setFloating(True)
            dock.resize(1300, 620)
            pump(500)

        shown()
        graph, rows = the_two(log)
        if not check("the graph and the list are there", graph is not None and rows is not None):
            return
        until = time.time() + 20
        while time.time() < until and rows.model().rowCount() < STEPS:
            pump(200)
        heights = {}
        for theme in ("Classic", "Light", "Dark", "Classic"):
            if themed(theme):
                shown()
                heights[theme] = level("1. %s" % theme, graph, rows)
        for theme in ("Dark", "Classic"):
            dock.hide()
            if themed(theme):
                shown()
                level("2. %s, changed while the panel was hidden" % theme, graph, rows)
        themed("Dark")
        shown()
        window = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
        sheet = window.GetString("StyleSheet", "")
        for name, what in (("", "off"), (sheet, "on again")):
            window.SetString("StyleSheet", name)
            pump(1500)
            level("3. Dark, its sheet %s" % what, graph, rows)
        for theme in ("Dark", "Classic"):
            themed(theme)
            shown()
            # on the two themselves: on Windows a list has a font of its own, which neither the
            # program's nor the panel's replaces
            larger = QtGui.QFont(rows.font())
            larger.setPointSizeF(larger.pointSizeF() * 1.5)
            for v in (graph, rows):
                v.setFont(larger)
            pump(1000)
            high = level("3. %s, a larger font" % theme, graph, rows)
            check("... which makes the list's rows higher", high > heights[theme],
                  (heights[theme], high))
            for v in (graph, rows):
                v.setFont(QtGui.QFont())
            pump(1000)
            level("3. %s, the font as it was" % theme, graph, rows)
        note("INFO the list's rows in each theme: %s" % heights)
        app = QtWidgets.QApplication.instance()
        own = app.styleSheet()
        plain = heights["Classic"]
        app.setStyleSheet(own + "\nQTreeView::item { height: %dpx; }" % (plain + 9))
        pump(1000)
        high = level("4. Classic, a sheet with higher rows", graph, rows)
        check("... which makes the list's rows higher", high > plain, (plain, high))
        app.setStyleSheet(own)
        pump(1000)
        low = level("4. Classic, that sheet off again", graph, rows)
        check("... and as high as before", low == plain, (plain, low))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if doc is not None:
            FreeCAD.closeDocument(doc.Name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
