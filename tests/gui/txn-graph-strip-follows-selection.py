"""The transaction panel's graph pane repaints the band past its lanes with
the row (333; the user: "There seem to be a frameless widget there that
updates slower than the rest. once I move my mouse out of the list view,
it is updated").

The graph pane (GraphView in src/Gui/TransactionLogView.cpp) is a tree
view showing only the graph column, sharing the list's selection; its
drawRow paints a row's band on past the column to the pane's edge, with the
row's alternate colour and its selection. A selection change repainted only
QTreeView::visualRegionForSelection, the column's part of each row: the
band kept the old selection until the whole viewport was painted again.

What is judged is what the pane asks to be painted -- the regions of the
paint events its viewport gets -- since a picture of the widget
(QWidget.grab) paints all of it anew and cannot show a part left stale; the
screen is never read. A document with 40 undo steps, the panel shown, the
graph pane wide enough to have a band, rows A, B and C (A and C of the same
alternate colour). Claims:
  - selecting B after A through the list, with one processEvents and no
    mouse: the paint asked for covers the bands of A and B whole;
  - and as painted (a grab of the viewport, the pane in the Fusion style,
    which marks a row's selection across it as the user's style does --
    Windows' own leaves the band unmarked): A's band is as C's, the
    unselected colour of its parity, and B's band is the colour A's had
    while it was selected;
  - hovering from A to B (hover events on the viewport): whatever the
    hover repaints of a row's column, it repaints of its band too;
  - scrolled by two rows: a row's band keeps its alternate colour.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TxnGraphStrip"
STEPS = 40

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


class Painted(QtCore.QObject):
    """the regions of the paint events a widget gets"""

    def __init__(self):
        super().__init__()
        self.region = QtGui.QRegion()

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Paint:
            self.region = self.region.united(ev.region())
        return False


def covered(region, rect):
    return QtGui.QRegion(rect).subtracted(region).isEmpty()


def views(log):
    """the transactions list and the graph pane over its model"""
    lst = None
    for v in log.findChildren(QtWidgets.QTreeView):
        m = v.model()
        if m is not None and m.columnCount() > 1 and not v.isColumnHidden(1) \
                and m.headerData(1, QtCore.Qt.Horizontal) == "Seq":
            lst = v
    if lst is None:
        return None, None
    for v in log.findChildren(QtWidgets.QTreeView):
        if v is not lst and v.model() is lst.model():
            return lst, v
    return lst, None


def column_rect(graph, row):
    return graph.visualRect(graph.model().index(row, 0))


def band(graph, row):
    r = column_rect(graph, row)
    start = graph.header().length() - graph.header().offset()
    return QtCore.QRect(start, r.y(), graph.viewport().width() - start, r.height())


def band_pixel(img, graph, row):
    b = band(graph, row)
    dpr = img.devicePixelRatio()
    x = int((b.x() + b.width() * 0.6) * dpr)
    y = int((b.y() + b.height() // 2) * dpr)
    return QtGui.QColor(img.pixel(x, y)).name()


def grab(graph):
    return graph.viewport().grab().toImage()


def run():
    try:
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        for i in range(STEPS):
            doc.openTransaction("Step %d" % i)
            doc.addObject("App::FeatureTest", "F%d" % i)
            doc.commitTransaction()
        d, log = panel()
        if not check("the transaction panel is there", log is not None):
            return
        d.setFloating(False)
        d.show()
        d.raise_()
        pump(1.0)
        lst, graph = views(log)
        if not check("its list and graph pane are there", lst is not None and graph is not None,
                     (lst, graph)):
            return
        end = time.time() + 20
        while time.time() < end and lst.model().rowCount() < STEPS:
            pump(0.2)
        rows = lst.model().rowCount()
        if not check("the list has the document's steps", rows >= STEPS, rows):
            return
        # the graph pane wider than its lanes: a band to paint
        split = graph.parentWidget()
        if isinstance(split, QtWidgets.QSplitter):
            split.setSizes([500, 500])
        d.resize(1000, 500)
        pump(0.5)
        width = band(graph, 1).width()
        if not check("the graph pane has a band past its lanes", width > 20,
                     (width, graph.viewport().width(), graph.header().length())):
            return
        # A style that draws a row's selection across it, as the user's
        # does: Windows' own leaves the band unmarked selected or not, and
        # a colour could not say which row is
        fusion = QtWidgets.QStyleFactory.create("Fusion")
        state["style"] = fusion
        graph.setStyle(fusion)
        pump(0.3)
        a, b, c = 1, 2, 3
        lst.scrollToTop()
        pump(0.3)
        lst.setCurrentIndex(lst.model().index(a, 1))
        pump(0.5)
        before = grab(graph)
        selected_colour = band_pixel(before, graph, a)

        painted = Painted()
        graph.viewport().installEventFilter(painted)
        lst.setCurrentIndex(lst.model().index(b, 1))
        QtWidgets.QApplication.processEvents()
        region = painted.region
        graph.viewport().removeEventFilter(painted)
        detail = "painted %s; band A %s, band B %s" % (
            [r for r in region], band(graph, a), band(graph, b))
        check("selected B after A: the band of A is repainted", covered(region, band(graph, a)),
              detail)
        check("selected B after A: the band of B is repainted", covered(region, band(graph, b)),
              detail)
        after = grab(graph)
        colours = (band_pixel(after, graph, a), band_pixel(after, graph, b),
                   band_pixel(after, graph, c), selected_colour)
        check("as painted: A's band is unselected, as C's", colours[0] == colours[2], colours)
        check("as painted: B's band has the selection's colour", colours[1] == colours[3]
              and colours[1] != colours[2], colours)

        # hover, from A to B
        vp = graph.viewport()
        mid = lambda row: QtCore.QPointF(column_rect(graph, row).center())  # noqa: E731
        glob = lambda p: QtCore.QPointF(vp.mapToGlobal(p.toPoint()))  # noqa: E731
        QtWidgets.QApplication.sendEvent(
            vp, QtGui.QHoverEvent(QtCore.QEvent.HoverEnter, mid(a), glob(mid(a)),
                                  QtCore.QPointF(-1, -1)))
        QtWidgets.QApplication.sendEvent(
            vp, QtGui.QHoverEvent(QtCore.QEvent.HoverMove, mid(a), glob(mid(a)), mid(a)))
        pump(0.3)
        painted = Painted()
        vp.installEventFilter(painted)
        QtWidgets.QApplication.sendEvent(
            vp, QtGui.QHoverEvent(QtCore.QEvent.HoverMove, mid(b), glob(mid(b)), mid(a)))
        QtWidgets.QApplication.processEvents()
        vp.removeEventFilter(painted)
        region = painted.region
        bad = [row for row in (a, b) if region.intersects(column_rect(graph, row))
               and not covered(region, band(graph, row))]
        check("hovered from A to B: a row's band repainted with its column",
              not bad, "painted %s; rows short %s" % ([r for r in region], bad))
        QtWidgets.QApplication.sendEvent(
            vp, QtGui.QHoverEvent(QtCore.QEvent.HoverLeave, QtCore.QPointF(-1, -1),
                                  QtCore.QPointF(-1, -1), mid(b)))
        pump(0.3)

        # scrolled by two rows: a row keeps its alternate colour
        lst.clearSelection()
        lst.scrollToTop()
        pump(0.3)
        # Two rows the pane shows, before and after: how many it does follows
        # the docks' sizes (a wider Combo View, register 771), and a pixel read
        # below the picture is of no row
        shows = graph.viewport().height() // column_rect(graph, 1).height()
        row = min(6, shows - 2)
        if not check("scrolled: the pane shows enough rows", row >= 2, shows):
            return
        first = band_pixel(grab(graph), graph, row)
        bar = lst.verticalScrollBar()
        step = 2 if lst.verticalScrollMode() == QtWidgets.QAbstractItemView.ScrollPerItem \
            else 2 * column_rect(graph, row).height()
        bar.setValue(bar.value() + step)
        pump(0.5)
        second = band_pixel(grab(graph), graph, row)
        neighbour = band_pixel(grab(graph), graph, row + 1)
        check("scrolled: the list did scroll", bar.value() > 0, bar.value())
        check("scrolled: a row's band keeps its colour", first == second,
              (first, second))
        check("scrolled: its neighbour's band is the other colour", neighbour != second,
              (second, neighbour))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
