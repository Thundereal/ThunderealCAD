"""The transaction panel's three panes follow its shape (334; the user:
"rearrage the split panels in the transaction panel. If it is meant to be
docked up or down, then I think horizontal splits are better. maybe make it
aware of the docking positions").

The panel's main splitter -- the transactions and versions, the detail of a
row, the value -- stacked its three panes whatever the panel's shape:
docked at the bottom each was a few rows high, most of the width unused.
Now they stand side by side when the panel is wider than 1.6 times its
height, stacked again below 1.3, as they are between the two; judged by the
panel's own shape, docked on any side, floating or an overlay alike. The
sizes the user leaves are kept for each orientation
(Gui::TransactionLogViewParams, PanesSideBySide and PanesStacked).

A document of a dozen undo steps; the panel floated, so its shape is set
exactly. Claims, state only:
  - wide: side by side, the three panes shown, each of some width;
  - tall: stacked;
  - between the two margins, from either side: as it was;
  - sizes dragged side by side, then stacked, come back as they were left after
    the panel goes tall and wide again, and the other way; and after it is
    closed and shown again; and they are what the table holds;
  - a flip keeps the row selected, the list's scroll and the tab shown;
  - every list of the panel stripes its rows (335).
Pictures for the user (widget renders, never the screen): the panel docked
at the bottom and docked on the right, and frames of a resize across the
margin.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "TxnPanes"
STEPS = 12
GROUP = "User parameter:BaseApp/Preferences/TransactionLogView"
Qt = QtCore.Qt

state = {"done": False}


def txn_list(log):
    """the transactions list: a view over the panel's model whose column 1,
    Seq, is shown (the graph beside it shares the model, Seq hidden)"""
    for v in log.findChildren(QtWidgets.QTreeView):
        m = v.model()
        if m is None or m.columnCount() < 2 or v.isColumnHidden(1):
            continue
        if m.headerData(1, QtCore.Qt.Horizontal) == "Seq":
            return v
    return None


def current_seq(view):
    i = view.currentIndex()
    return i.sibling(i.row(), 1).data() if i.isValid() else None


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


def panes(log):
    for s in log.findChildren(QtWidgets.QSplitter):
        if s.parentWidget() is log:
            return s
    return None


def side(split):
    return split.orientation() == Qt.Horizontal


def shape(dock, log, w, h):
    dock.resize(w, h)
    pump(0.4)
    return round(log.width() / float(max(1, log.height())), 3)


def near(a, b, tol=3):
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def drag(split, handle, by):
    """the splitter's handle dragged by the mouse, `by` pixels along it"""
    h = split.handle(handle)
    start = QtCore.QPointF(h.rect().center())
    step = QtCore.QPointF(by, 0) if side(split) else QtCore.QPointF(0, by)

    def send(kind, at, button, buttons):
        ev = QtGui.QMouseEvent(kind, at, QtCore.QPointF(h.mapToGlobal(at.toPoint())), button,
                               buttons, Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(h, ev)

    send(QtCore.QEvent.MouseButtonPress, start, Qt.LeftButton, Qt.LeftButton)
    for k in range(1, 5):
        send(QtCore.QEvent.MouseMove, start + step * (k / 4.0), Qt.NoButton, Qt.LeftButton)
    send(QtCore.QEvent.MouseButtonRelease, start + step, Qt.LeftButton, Qt.NoButton)
    pump(0.2)


def alone(dock):
    """the other dock windows hidden, so a picture's dock area is its own"""
    hidden = []
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d is not dock and d.isVisible():
            d.hide()
            hidden.append(d)
    return hidden


def unplace(log):
    """The status line names the log's file, in this run's made home: for the
    pictures, which go into the guide, that prefix is said as '...' -- a
    picture names no folder of the box it was taken on"""
    home = os.path.realpath(os.environ.get("FREECAD_USER_HOME", OUT))
    for label in log.findChildren(QtWidgets.QLabel):
        text = label.text()
        for form in (home, home.replace("\\", "/")):
            if form and form.lower() in text.lower():
                at = text.lower().index(form.lower())
                text = text[:at] + "..." + text[at + len(form):]
        if text != label.text():
            label.setText(text)


def render(widget, name):
    unplace(widget)
    path = os.path.join(OUT, name)
    widget.grab().save(path)
    return path


def run():
    try:
        group = FreeCAD.ParamGet(GROUP)
        doc = FreeCAD.newDocument(DOC)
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
        dock.show()
        dock.setFloating(True)
        pump(0.5)
        split = panes(log)
        if not check("its panes' splitter is there", split is not None and split.count() == 3,
                     split.count() if split else None):
            return
        lst = txn_list(log)
        end = time.time() + 20
        while lst is not None and time.time() < end and lst.model().rowCount() < STEPS:
            pump(0.2)
        check("the list has the steps", lst is not None and lst.model().rowCount() >= STEPS,
              lst.model().rowCount() if lst else None)

        # every list of the panel stripes its rows (335, the user: "also use
        # alternative item background for the lists in the transaction panel")
        trees = [t for t in log.findChildren(QtWidgets.QTreeView)]
        plain = [t.objectName() or t.metaObject().className() for t in trees
                 if not t.alternatingRowColors()]
        check("every list of the panel stripes its rows", bool(trees) and not plain,
              (len(trees), plain))

        # wide, tall
        r = shape(dock, log, 1500, 450)
        sizes = split.sizes()
        check("wide: side by side", side(split), r)
        check("wide: the three panes shown, each of some width",
              all(s > 40 for s in sizes) and all(split.widget(i).isVisible() for i in range(3)),
              sizes)
        r = shape(dock, log, 520, 900)
        check("tall: stacked", not side(split), r)

        # between the margins: as it was, from either side
        r = shape(dock, log, 880, 620)
        check("between, from tall: still stacked", 1.3 < r < 1.6 and not side(split), r)
        r = shape(dock, log, 1200, 620)
        check("past the upper margin: side by side", r > 1.6 and side(split), r)
        r = shape(dock, log, 880, 620)
        check("between, from wide: still side by side", 1.3 < r < 1.6 and side(split), r)
        r = shape(dock, log, 700, 620)
        check("below the lower margin: stacked", r < 1.3 and not side(split), r)

        # sizes kept per orientation, as the user drags them
        shape(dock, log, 1500, 450)
        first = split.sizes()
        drag(split, 1, 200)
        drag(split, 2, -100)
        wide = split.sizes()
        check("side by side: the drag moved the panes", wide != first, (first, wide))
        shape(dock, log, 520, 900)
        first = split.sizes()
        drag(split, 1, 80)
        tall = split.sizes()
        check("stacked: the drag moved the panes", tall != first, (first, tall))
        shape(dock, log, 1500, 450)
        back = split.sizes()
        check("side by side again: the sizes set before", side(split) and near(back, wide),
              (wide, back))
        shape(dock, log, 520, 900)
        again = split.sizes()
        check("stacked again: the sizes set before", not side(split) and near(again, tall),
              (tall, again))
        said = (group.GetString("PanesSideBySide"), group.GetString("PanesStacked"))
        check("the table holds them", said[0] == ",".join(map(str, wide))
              and said[1] == ",".join(map(str, tall)), (said, wide, tall))
        dock.hide()
        pump(0.3)
        dock.show()
        pump(0.5)
        check("closed and shown again: stacked, the sizes as they were",
              not side(split) and near(split.sizes(), tall), split.sizes())

        # a flip keeps the selection, the scroll and the tab
        if lst is not None:
            lst.setCurrentIndex(lst.model().index(5, 1))
            lst.verticalScrollBar().setValue(lst.verticalScrollBar().maximum())
            pump(0.2)
            seq = current_seq(lst)
            scroll = lst.verticalScrollBar().value()
            shape(dock, log, 1500, 450)
            now = lst.currentIndex()
            check("flipped: the row still selected", now.isValid()
                  and current_seq(lst) == seq
                  and lst.selectionModel().isRowSelected(now.row(), now.parent()),
                  (seq, current_seq(lst)))
            check("flipped: the list's scroll kept",
                  lst.verticalScrollBar().value() == min(scroll, lst.verticalScrollBar().maximum()),
                  (scroll, lst.verticalScrollBar().value()))
        tabs = log.findChildren(QtWidgets.QTabWidget)
        tabs = [t for t in tabs if t.count() >= 2 and t.tabText(0) == "Transactions"]
        if check("the tabs are there", bool(tabs)):
            tabs[0].setCurrentIndex(1)
            pump(0.2)
            shape(dock, log, 520, 900)
            check("flipped: the tab shown kept", tabs[0].currentIndex() == 1,
                  tabs[0].currentIndex())
            tabs[0].setCurrentIndex(0)

        # pictures: docked at the bottom, docked on the right, a resize across
        # the margin, frame by frame
        group.RemString("PanesSideBySide")
        group.RemString("PanesStacked")
        if lst is not None:
            lst.setCurrentIndex(lst.model().index(3, 1))
            lst.scrollToTop()
        dock.setFloating(False)
        hidden = alone(dock)
        mw().addDockWidget(Qt.BottomDockWidgetArea, dock)
        mw().resize(1600, 1000)
        mw().resizeDocks([dock], [330], Qt.Vertical)
        pump(1.0)
        note("PICTURE docked-bottom.png %dx%d side by side %s"
             % (log.width(), log.height(), side(split)))
        check("docked at the bottom: side by side", side(split),
              (log.width(), log.height()))
        render(log, "docked-bottom.png")
        mw().addDockWidget(Qt.RightDockWidgetArea, dock)
        mw().resizeDocks([dock], [480], Qt.Horizontal)
        pump(1.0)
        note("PICTURE docked-right.png %dx%d side by side %s"
             % (log.width(), log.height(), side(split)))
        check("docked on the right: stacked", not side(split), (log.width(), log.height()))
        render(log, "docked-right.png")
        for d in hidden:
            d.show()
        dock.setFloating(True)
        frames = 0
        for i, w in enumerate(range(700, 1301, 50)):
            shape(dock, log, w, 620)
            render(log, "flip-%02d.png" % i)
            frames += 1
        note("PICTURE flip-NN.png %d frames, 700 to 1300 wide at 620" % frames)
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
