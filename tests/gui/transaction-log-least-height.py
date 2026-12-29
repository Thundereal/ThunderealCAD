"""The Transaction log panel's least height holds one of its panes, not all
three (register 484, part 2).

The panel's panes -- the transactions or versions, their detail, the value
-- share a splitter whose panes fold. QSplitter's least size is the sum of its
panes' least sizes, so the panel asked for all three at once: 444 docked
(278 of it the panes, each list 70 with its scroll bars), and a bottom overlay
210 high could not hold it (g1pro: 445 in a 210 overlay).

Claims, the default (docked) layout, the panel shown:
  - its least height is what its other rows need plus ONE pane's least
    height, not the three together;
  - with room, every pane still has some: nothing is folded at the start;
  - the tabs left of the lists ask for no more height than they did above them:
    the length of all of them, one after the other, was asked for where a style
    has no scroll buttons (450 on macOS, from the room of the panels beside it);
and every dock overlaid (Std_DockOverlayAll):
  - the log's dock asks no more height than the panel's least, as docked
    (a docked least carried into the overlay is how g1pro read 445).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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


def dock():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.objectName() == "Transaction log":
            return d
    return None


def least(w):
    return w.minimumSizeHint().expandedTo(w.minimumSize())


def panes_splitter(panel):
    lay = panel.layout()
    for i in range(lay.count()):
        w = lay.itemAt(i).widget()
        if isinstance(w, QtWidgets.QSplitter):
            return w
    return None


def expected(panel):
    """The rows other than the panes' splitter, and one pane: the panel's
    least height as it should be"""
    lay = panel.layout()
    m = lay.contentsMargins()
    total = m.top() + m.bottom()
    shown = 0
    for i in range(lay.count()):
        it = lay.itemAt(i)
        w = it.widget()
        if w is not None and w.isHidden():
            continue
        shown += 1
        if isinstance(w, QtWidgets.QSplitter):
            one = max(least(w.widget(j)).height() for j in range(w.count())
                      if not w.widget(j).isHidden())
            total += one
        elif w is not None:
            total += least(w).height()
        else:
            total += it.minimumSize().height()
    total += lay.spacing() * max(shown - 1, 0)
    return total


def pages_least(tabs):
    return max(least(tabs.widget(i)).height() for i in range(tabs.count()))


def run():
    try:
        mw().showNormal()
        mw().resize(1600, 1000)
        FreeCAD.newDocument("LogLeastHeight")
        d = dock()
        if not check("the Transaction log panel is there", d is not None):
            return
        if not d.toggleViewAction().isChecked():
            d.toggleViewAction().trigger()
        settle(1500)
        panel = d.widget()
        sp = panes_splitter(panel)
        if not check("the panel has its panes' splitter", sp is not None):
            return
        got = least(panel).height()
        want = expected(panel)
        note("INFO docked: panel least %r, panes %r, splitter least %r, its sizes %r" % (
            least(panel), [least(sp.widget(j)).height() for j in range(sp.count())],
            least(sp), sp.sizes()))
        check("docked, the panel's least height holds one pane, not all three",
              got <= want + 2, (got, want))
        check("with room, every pane has some", all(s > 0 for s in sp.sizes()), sp.sizes())
        for name in ("TransactionTabs", "TransactionVersionTabs"):
            tabs = panel.findChild(QtWidgets.QTabWidget, name)
            if not check("%s is there" % name, tabs is not None):
                continue
            check("%s: tabs with no room are scrolled to" % name, tabs.usesScrollButtons())
            row = least(tabs.tabBar()).width()
            check("%s asks for its lists and a row of tabs, not for all its tabs' length" % name,
                  least(tabs).height() <= pages_least(tabs) + row + 4,
                  (least(tabs).height(), pages_least(tabs), row, least(tabs.tabBar()).height()))

        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2500)
        note("INFO overlaid: dock least %r min %r, panel least %r" % (
            d.minimumSizeHint(), d.minimumSize(), least(panel)))
        check("overlaid, the log's dock asks no more height than the panel's least",
              d.minimumSizeHint().height() <= least(panel).height() + 40,
              (d.minimumSizeHint().height(), least(panel).height()))
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1500)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
