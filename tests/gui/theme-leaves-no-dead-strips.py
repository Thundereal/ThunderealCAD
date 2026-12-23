"""After a change of theme a click goes to what is seen there, not to a strip left behind.

Register 984. Where the style's separator between the docks is one pixel wide
-- macOS -- Qt lays a strip of five over each, a widget of its own that nobody
sees, to grab it by, and moves the strips with the docks. The Dark and Light
themes choose FreeCAD's own style, where the separator is six pixels wide. Qt
then neither moves the strips nor takes them away: they stayed where the
separators had been until the program was started again. A click on one went
nowhere: 5 pixels across a panel opened later, or, once the panel beside it was
closed, from the top to the bottom of the 3D view.

Claims, a box shown larger than the view:
  - at the start the 3D view is clicked beside the left separator, and the box
    is selected: how the row clicks is sound;
  - the Dark theme applied: no strip is shown while the separator is wider than
    a pixel, and none after a panel is opened and the window resized;
  - with the panels at the left and right closed, clicks in the 3D view where
    the strips were select the box as the ones beside them do;
  - in the platform's style again, where the separator is as it was, the strips
    are back, each on a panel's edge.
Where the style's own separator is wider there are no strips, and the claims
hold of themselves; the line INFO says which it is.

The clicks are given to the window as Qt gives it one; the pointer of the
machine is not moved.

Run through scripts/gui-test.sh.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part  # noqa: F401
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STRIP = "qt_qmainwindow_extended_splitter"
PANEL = "Transaction log"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return bool(cond)


def settle(ms):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        time.sleep(0.005)


def mw():
    return FreeCADGui.getMainWindow()


def rect(g):
    return (g.x(), g.y(), g.width(), g.height())


def strips(shown=True):
    return [w for w in mw().findChildren(QtWidgets.QWidget, STRIP) if w.isVisible() or not shown]


def extent():
    """The width of a separator between docks, in the style now in force"""
    return mw().style().pixelMetric(
        QtWidgets.QStyle.PM_DockWidgetSeparatorExtent, None, mw())


def view_widget():
    for w in mw().findChildren(QtWidgets.QWidget):
        if "View3DInventorViewer" in w.metaObject().className() and w.isVisible():
            return w
    return None


def click(at):
    """What a click at this place of the main window selects"""
    FreeCADGui.Selection.clearSelection()
    settle(100)
    win = mw().windowHandle()
    QtTest.QTest.mouseMove(win, at)
    settle(150)
    QtTest.QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, at)
    settle(400)
    return [s.ObjectName for s in FreeCADGui.Selection.getSelectionEx()]


def fill_view():
    """The box from the front, larger than the view"""
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewFront()
    view.fitAll()
    settle(300)
    camera = view.getCameraNode()
    camera.height.setValue(camera.height.getValue() / 12.0)
    settle(700)


def close_panels(but):
    for dock in mw().findChildren(QtWidgets.QDockWidget):
        action = dock.toggleViewAction()
        if action.isChecked() and dock.objectName() not in but:
            action.trigger()
    settle(1200)


def view_rect():
    w = view_widget()
    return QtCore.QRect(w.mapTo(mw(), QtCore.QPoint(0, 0)), w.size())


def run():
    doc = FreeCAD.newDocument("Strips")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    settle(1000)
    first = [QtCore.QRect(w.geometry()) for w in strips()]
    thin = extent()
    note("INFO at the start: the separator is %d wide, the strips %s"
         % (thin, [rect(g) for g in first]))
    fill_view()
    at = view_rect().topLeft() + QtCore.QPoint(40, view_rect().height() // 2)
    check("at the start a click in the 3D view selects the box", click(at) == ["Box"],
          (at.x(), at.y()))

    if not check("the Dark theme applies", FreeCADGui.applyTheme("Dark")):
        return
    settle(2500)
    wide = extent()
    left = [rect(w.geometry()) for w in strips()]
    check("Dark: no strip is shown beside separators wider than a pixel",
          wide == 1 or not left, "separator %d wide, strips %s" % (wide, left))
    panel = [d for d in mw().findChildren(QtWidgets.QDockWidget) if d.objectName() == PANEL][0]
    if not panel.toggleViewAction().isChecked():
        panel.toggleViewAction().trigger()
    settle(1500)
    mw().resize(mw().width() - 40, mw().height() - 40)
    settle(800)
    left = [rect(w.geometry()) for w in strips()]
    check("Dark: ... nor with a panel opened and the window resized", extent() == 1 or not left,
          "strips %s" % left)

    # The Python console stays, at the bottom: with it the view keeps its place
    close_panels(("Python console",))
    fill_view()
    area = view_rect()
    # Where they were as the style changed, shown or not
    places = [QtCore.QRect(w.geometry()) for w in strips(shown=False)]
    seen = 0
    for g in places:
        upright = g.height() > g.width()
        beside = QtCore.QPoint(14, 0) if upright else QtCore.QPoint(0, 14)
        # On the strip, inside the view, clear of the view's corners and its cube
        if upright:
            on = QtCore.QPoint(g.center().x(), area.center().y())
        else:
            on = QtCore.QPoint(area.center().x() + 30, g.center().y())
        on_view = QtWidgets.QApplication.widgetAt(mw().mapToGlobal(on + beside))
        if not area.adjusted(4, 4, -20, -20).contains(on) or not g.contains(on) \
                or on_view is None or not view_widget().isAncestorOf(on_view):
            continue
        seen += 1
        got = (click(on), click(on + beside))
        check("Dark, the panels closed: a click where a strip was selects the box, as one beside",
              got == (["Box"], ["Box"]), "%s at %s: on it %s, beside it %s"
              % ("upright" if upright else "level", (on.x(), on.y()), got[0], got[1]))
    note("INFO %d of %d strips' places are in the 3D view now, %s"
         % (seen, len(places), rect(area)))
    check("the row clicked where a strip was, if there were any", seen > 0 or not places, seen)

    if not first:
        return
    # The platform's style again, and its separator: what Qt keeps for it is still there.
    # Classic docks the panels; the style is set by hand, as Classic leaves it as it is
    FreeCADGui.applyTheme("Classic")
    settle(2500)
    for dock in mw().findChildren(QtWidgets.QDockWidget):
        if dock.objectName() == "Tree view" and not dock.toggleViewAction().isChecked():
            dock.toggleViewAction().trigger()
    QtWidgets.QApplication.setStyle(QtWidgets.QStyleFactory.keys()[0])
    settle(1500)
    mw().resize(mw().width() + 20, mw().height() + 20)
    settle(800)
    docked = [d for d in mw().findChildren(QtWidgets.QDockWidget)
              if d.parentWidget() is mw() and d.isVisible() and not d.isFloating() and d.x() >= 0]
    left = [QtCore.QRect(w.geometry()) for w in strips()]
    note("INFO style %s: the separator is %d wide, strips %s, docks %s"
         % (QtWidgets.QStyleFactory.keys()[0], extent(), [rect(g) for g in left],
            [(d.objectName(), rect(d.geometry())) for d in docked]))
    if check("the platform's style again: the separator is as it was, a panel docked",
             extent() == thin and docked, (extent(), thin, len(docked))):
        def on_edge(g):
            """Its middle line on an edge of a panel"""
            for d in docked:
                p = d.geometry().adjusted(-2, -2, 2, 2)
                inner = d.geometry().adjusted(3, 3, -3, -3)
                if p.intersects(g) and not inner.contains(g.center()):
                    return True
            return False
        check("... and the strips are back, each on a panel's edge",
              left and all(on_edge(g) for g in left), [rect(g) for g in left])


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(2500, main)
