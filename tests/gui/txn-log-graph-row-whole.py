"""A transaction row is one row across the graph pane and the list (register 649, item 9).

The user, verbatim: "small problem with transaction panel, make the graph view whole row
selection, i.e. extend to the row selection zone and highlight to the entire list view
widget length". The graph column is a pane of its own beside the list: a click in it
past the lanes selected nothing, and the selected row's highlight stopped at the pane,
with the splitter's handle between.

A document of a few steps, the panel open and wide. Claims:
  - a click in the graph pane, on the lanes or past them, selects that row in the list;
  - the selected row, grabbed across the two panes with the list's window inactive and
    active: the lanes, the band past them and the seam between the panes each the list's
    own selected colour, within a few steps (register 732: on Windows 10 the band and the
    seam were the plain row colour, #ececec, beside the list's #d0d0d0);
  - the pointer over a row of the graph pane: its highlight across the whole pane (the
    same colour at its left and its right).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TxnGraphRow"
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


def panel():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def step(doc, name, fn):
    doc.openTransaction(name)
    fn()
    doc.recompute()
    doc.commitTransaction()


def mouse(widget, kind, pos, button=QtCore.Qt.NoButton, buttons=QtCore.Qt.NoButton):
    p = QtCore.QPointF(pos)
    ev = QtGui.QMouseEvent(kind, p, QtCore.QPointF(widget.mapToGlobal(p.toPoint())), button,
                           buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, ev)


def click(widget, pos):
    L = QtCore.Qt.LeftButton
    mouse(widget, QtCore.QEvent.MouseButtonPress, pos, L, L)
    mouse(widget, QtCore.QEvent.MouseButtonRelease, pos, L, QtCore.Qt.NoButton)
    pump(0.3)


def colour_at(img, widget, splitter, x, y):
    """the colour of the splitter's grab at a point of `widget`"""
    p = widget.mapTo(splitter, QtCore.QPoint(x, y))
    return QtGui.QColor(img.pixel(p.x(), p.y())).name()


# How far, in any of red, green and blue, a part of the selected row may be from the
# list's own selected colour. A style draws a selection as its theme's picture, at the
# item's size in the list and stretched across the band past the lanes and the seam,
# and the two can land a few steps apart (Windows 10: the list #d0d0d0 inactive).
TOLERANCE = 6


def apart(a, b):
    ca, cb = QtGui.QColor(a), QtGui.QColor(b)
    return max(abs(ca.red() - cb.red()), abs(ca.green() - cb.green()),
               abs(ca.blue() - cb.blue()))


def selected_row(leg, splitter, graph, rows, model, it12):
    """the selected row grabbed across the two panes: the lanes, the band past them and
    the seam each the list's own selected colour"""
    # two pixels into the row from its top: clear of its text and of the lanes'
    # dots, which a colour picked at the middle could land on
    y = rows.visualRect(model.index(it12, 4)).top() + 2
    img = splitter.grab().toImage()
    img.save(os.path.join(OUT, "selected-row-%s.png" % leg))
    gy = y + rows.viewport().mapTo(splitter, QtCore.QPoint(0, 0)).y() \
        - graph.viewport().mapTo(splitter, QtCore.QPoint(0, 0)).y()
    # a few pixels in from the pane's edge: Windows 11 draws an item's selection
    # inset by a margin, which x 1 fell in on that style (g1pro)
    left = colour_at(img, graph.viewport(), splitter, 12, gy)
    band = colour_at(img, graph.viewport(), splitter, graph.viewport().width() - 4, gy)
    handle = splitter.handle(1)
    seam_x = handle.mapTo(splitter, QtCore.QPoint(handle.width() // 2, 0)).x()
    seam_y = rows.viewport().mapTo(splitter, QtCore.QPoint(0, y)).y()
    seam = QtGui.QColor(img.pixel(seam_x, seam_y)).name()
    # as far in at the list's right, where its last column ends (register 1301)
    right = colour_at(img, rows.viewport(), splitter, rows.viewport().width() - 12, y)
    note("INFO %s, the selected row: the lanes %s, the band past them %s, seam %s, "
         "list's right %s" % (leg, left, band, seam, right))
    far = max(apart(c, right) for c in (left, band, seam))
    check("%s: the selected row is the list's own selected colour from the graph pane's "
          "left across the seam, within %d" % (leg, TOLERANCE), far <= TOLERANCE,
          (left, band, seam, right, "apart %d" % far))


def run():
    try:
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        made = {}
        step(doc, "Make", lambda: made.update(box=doc.addObject("Part::Box", "Box")))
        box = made["box"]
        for i, h in enumerate((12, 14, 16)):
            step(doc, "Height %d" % h, lambda h=h: setattr(box, "Height", h))
        dock, log = panel()
        if not check("the transaction panel is there", log is not None):
            return
        dock.show()
        dock.setFloating(True)
        dock.resize(1300, 600)
        pump(1.5)
        rows = None
        graph = None
        # the list and the graph pane: two views over the list's model
        # (register 343), the list the one showing its Seq column
        for t in log.findChildren(QtWidgets.QTreeView):
            m = t.model()
            if m is not None and m.columnCount() > 1 \
                    and m.headerData(1, QtCore.Qt.Horizontal) == "Seq" \
                    and not t.isColumnHidden(4):
                rows = t
        for t in log.findChildren(QtWidgets.QTreeView):
            if rows is not None and t is not rows and t.model() is rows.model():
                graph = t
        if not check("the list and its graph pane are there", None not in (rows, graph)):
            return
        splitter = graph.parentWidget()
        model = rows.model() if rows is not None else None

        def name_at(i):
            return model.index(i, 4).data()

        names = [name_at(i) for i in range(model.rowCount())]
        note("INFO rows %s; graph pane %dx%d" % (names, graph.width(), graph.height()))

        def row_y(name):
            for i in range(model.rowCount()):
                if name_at(i) == name:
                    return rows.visualRect(model.index(i, 4)).center().y()
            return None

        def chosen():
            return [name_at(i.row()) for i in rows.selectionModel().selectedRows(4)]

        # a click in the graph pane, past the lanes and on them
        rows.clearSelection()
        y = row_y("Height 14")
        click(graph.viewport(), QtCore.QPoint(graph.viewport().width() - 4, y))
        check("a click in the graph pane past the lanes selects that row", chosen() == ["Height 14"],
              chosen())
        rows.clearSelection()
        y = row_y("Height 12")
        click(graph.viewport(), QtCore.QPoint(6, y))
        check("a click on the lanes selects that row", chosen() == ["Height 12"], chosen())

        # the selected row across the two panes, with the list's window active and not:
        # a style draws a selection in each state its own way (Windows 10's draws its
        # theme's grey without the focus and its blue with it)
        it12 = [i for i in range(model.rowCount()) if name_at(i) == "Height 12"][0]
        for leg in ("inactive", "active"):
            if leg == "active":
                dock.raise_()
                dock.activateWindow()
                rows.setFocus()
            else:
                # a small window of its own takes the activation from the dock's: on the
                # Mac the main window activated did not, the dock floating (register 732)
                rows.setFocus()
                other = QtWidgets.QWidget(None, QtCore.Qt.Window)
                other.setWindowTitle("txn-log-graph-row-whole: elsewhere")
                other.resize(240, 80)
                other.show()
                other.raise_()
                other.activateWindow()
                state["other"] = other
            pump(0.5)
            note("INFO %s: the list's window active %s, the list has the focus %s"
                 % (leg, rows.isActiveWindow(), rows.hasFocus()))
            if check("%s: the list's window is %s" % (leg, leg),
                     rows.isActiveWindow() == (leg == "active")):
                selected_row(leg, splitter, graph, rows, model, it12)
            close_other()

        # the pointer over a row of the graph pane
        rows.clearSelection()
        y = row_y("Height 16")
        mouse(graph.viewport(), QtCore.QEvent.MouseMove, QtCore.QPoint(graph.viewport().width() - 4, y))
        pump(0.4)
        img = splitter.grab().toImage()
        img.save(os.path.join(OUT, "hovered-row.png"))
        a = colour_at(img, graph.viewport(), splitter, 1, y)
        b = colour_at(img, graph.viewport(), splitter, graph.viewport().width() - 3, y)
        note("INFO the hovered row in the graph pane: left %s, right %s" % (a, b))
        check("the pointer over a row of the graph pane: its highlight across the pane",
              a == b, (a, b))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def close_other():
    other = state.pop("other", None)
    if other is not None:
        other.close()
        other.deleteLater()
        pump(0.3)


def finish():
    if state["done"]:
        return
    state["done"] = True
    close_other()
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
