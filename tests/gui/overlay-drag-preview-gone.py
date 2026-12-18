"""No panel without content is left behind by a drag of an overlaid panel
(register 654).

The user's stage 22 test: a bare dock window titled "Transaction log" -- no
object name, no widget, none of our title bar -- stood shown beside the real
panel, which was hidden, and took its place in View > Panels. While an
overlaid panel is dragged out past the main window, the overlay shows where
it would float with a stand-in: a QDockWidget of the main window, the
dragged panel's title copied onto it (OverlayManager's dragDockWidget,
OverlayTabWidget::_DragFloating). A drag that ends other than by a release
-- the release lost outside the window and the next move without the
button, Escape, the panels toggled with F4 meanwhile -- went through
OverlayTitleBar::endDrag(), which hid the drag frame twice and the
stand-in never. And a stand-in hidden at the end of a drag was kept for the
next one, a dock window of the main window like any other.

Each leg overlays every panel (Std_DockOverlayAll), takes an overlay's
title bar and drags it out past the main window's right edge (the events
sent to the title bar, as the windowing system's would come), then ends the
drag its own way:

  lost      a move without the button, the release having gone elsewhere;
  escape    Escape on the title bar;
  toggle    F4 (Std_DockOverlayAll) during the drag, then the lost release;
  dropped   a release out there: the panel floats, as it always did.

Claims, each leg:
  - the instrument: while dragged out, a stand-in shows;
  - after the drag, no dock window without content is shown;
  - nor is any left among the main window's dock windows;
  - each dock window's title belongs to one dock window only (View > Panels
    lists them by title);
and after all legs, a theme applied (Light) and the panels toggled twice
still leave none.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=400):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def docks():
    return mw().findChildren(QtWidgets.QDockWidget)


def bare():
    """dock windows of the main window with no content"""
    return [d for d in docks() if d.widget() is None]


def describe(ds):
    return [(d.objectName(), d.windowTitle(), d.isVisible(), d.isFloating()) for d in ds]


def overlay_all():
    tree = [w for w in mw().findChildren(QtWidgets.QWidget) if cls(w) == "Gui::TreeWidget"]
    in_overlay = False
    for t in tree:
        p = t
        while p is not None:
            if cls(p) == "Gui::OverlayTabWidget":
                in_overlay = True
            p = p.parentWidget()
    if not in_overlay:
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1500)


def title_bar():
    """an overlay's own title bar, of an overlay holding a panel, shown"""
    found = []
    for w in mw().findChildren(QtWidgets.QWidget):
        if cls(w) == "Gui::OverlayTitleBar":
            tab = w.parentWidget()
            if tab is not None and cls(tab) == "Gui::OverlayTabWidget" and tab.count():
                found.append((not tab.isVisible(), w))
    found.sort(key=lambda t: t[0])
    return found[0][1] if found else None


def mouse(w, kind, local, global_, buttons):
    button = QtCore.Qt.LeftButton if kind != QtCore.QEvent.MouseMove else QtCore.Qt.NoButton
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(local), QtCore.QPointF(global_),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(w, ev)


def drag_out(bar):
    """press on the title bar and move out past the main window's right
    edge, the button held; returns the point it is out at"""
    local = QtCore.QPoint(min(20, max(1, bar.width() // 2)), max(1, bar.height() // 2))
    start = bar.mapToGlobal(local)
    mouse(bar, QtCore.QEvent.MouseButtonPress, local, start, QtCore.Qt.LeftButton)
    settle(100)
    frame = mw().frameGeometry()
    out = QtCore.QPoint(frame.right() + 300, frame.center().y())
    for f in (0.25, 0.5, 0.75, 1.0):
        p = QtCore.QPoint(int(start.x() + (out.x() - start.x()) * f),
                          int(start.y() + (out.y() - start.y()) * f))
        mouse(bar, QtCore.QEvent.MouseMove, bar.mapFromGlobal(p), p, QtCore.Qt.LeftButton)
        settle(80)
    settle(300)
    return out


def leg(name, end):
    overlay_all()
    bar = title_bar()
    if not check("%s: an overlay's title bar to drag" % name, bar is not None):
        return
    out = drag_out(bar)
    shown = [d for d in bare() if d.isVisible()]
    check("%s: the instrument: dragged out, a stand-in shows" % name, bool(shown),
          describe(bare()))
    end(bar, out)
    settle(800)
    left = bare()
    check("%s: after the drag, no dock window without content is shown" % name,
          not [d for d in left if d.isVisible()], describe(left))
    check("%s: nor is one left among the main window's dock windows" % name,
          not left, describe(left))
    titles = {}
    for d in docks():
        titles.setdefault(d.windowTitle(), []).append(d.objectName())
    twice = {t: n for t, n in titles.items() if len(n) > 1}
    check("%s: each title belongs to one dock window" % name, not twice, twice)


def end_lost(bar, out):
    # the release went elsewhere; the next move comes without the button
    mouse(bar, QtCore.QEvent.MouseMove, bar.mapFromGlobal(out + QtCore.QPoint(5, 5)),
          out + QtCore.QPoint(5, 5), QtCore.Qt.NoButton)


def end_escape(bar, out):
    ev = QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(bar, ev)


def end_toggle(bar, out):
    FreeCADGui.runCommand("Std_DockOverlayAll")
    settle(1200)
    end_lost(bar, out)


def end_dropped(bar, out):
    mouse(bar, QtCore.QEvent.MouseButtonRelease, bar.mapFromGlobal(out), out,
          QtCore.Qt.NoButton)
    settle(800)


def run():
    try:
        mw().showNormal()
        mw().resize(1200, 860)
        mw().move(0, 0)
        settle(1000)
        FreeCAD.newDocument("DragPreview")
        settle(500)
        note("INFO dock windows at the start: %s" % describe(docks()))
        for name, end in (("lost", end_lost), ("escape", end_escape),
                          ("toggle", end_toggle), ("dropped", end_dropped)):
            leg(name, end)
            # a panel the drop floated goes back to the overlays
            for d in docks():
                if d.isFloating() and d.widget() is not None:
                    d.setFloating(False)
            settle(500)
        check("the Light theme applies", FreeCADGui.applyTheme("Light"))
        settle(3000)
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1200)
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1200)
        left = bare()
        check("after a theme and two toggles, no dock window without content is shown",
              not [d for d in left if d.isVisible()], describe(left))
        check("nor left among the main window's", not left, describe(left))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
