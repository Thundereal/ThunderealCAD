"""Over the clear part of a see-through overlay, the pointer shows the cursor
of the view the mouse passes through to (register 588).

The user's words: "there is this old problem that the mouse cursor override,
like the smart dimension and many sketcher tool one, does not work over
overlaid window." A tool sets its cursor on its view, but Qt shows the cursor
of the widget under the pointer, which over a panel is the panel, even where
the panel passes the mouse on to the view.

What is shown is read the way Qt picks it: the cursor of the nearest widget,
from the one under the pointer up, that has a cursor of its own.

Runs only with QT_QPA_PLATFORM=offscreen: it moves the pointer.

Claims, all docks overlaid, the tree's panel see-through:
  - 3D view, a sketch in edit: the line tool started, then the pointer moved
    over a clear spot of the tree's panel: the tool's cursor is shown;
  - the tool ended and started again (Sketcher_CreateLine, as its key does)
    while the pointer rests there: the shown cursor follows at once, with no
    move;
  - a painted row of the same panel shows the panel's own cursor;
  - a TechDraw page under the panel: a cursor set on the page's viewport
    (QGVPage::activateCursor does this for its tools; the Dimension tool sets
    none on this tree) is shown over the clear spot, set while the pointer
    rests there too;
  - a text area of a panel keeps its I-beam and a splitter handle its resize
    cursor while a tool's cursor is shown over the clear spot.
"""
# gui-test: offscreen-only
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STEPS = []
STATE = {}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=400):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def visible(classname):
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if cls(w) == classname and w.isVisible():
                return w
        except RuntimeError:
            pass
    return None


def overlay_of(w):
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def eye(tab, on):
    for button in tab.findChildren(QtWidgets.QAbstractButton):
        if button.objectName() == "OBTN Transparent":
            if button.isChecked() != on:
                button.click()
                settle(800)
            return button.isChecked() == on
    return False


def pointer(gpos):
    QtGui.QCursor.setPos(gpos + QtCore.QPoint(3, 3))
    settle(150)
    QtGui.QCursor.setPos(gpos)
    settle(500)


def own_cursor(w):
    """The cursor Qt shows over a widget: its own, else its nearest parent's"""
    while w is not None:
        if w.testAttribute(QtCore.Qt.WA_SetCursor):
            return w.cursor()
        w = w.parentWidget()
    return QtGui.QCursor(QtCore.Qt.ArrowCursor)


def desc(c):
    shape = c.shape()
    name = shape.name if hasattr(shape, "name") else str(shape)
    if shape == QtCore.Qt.BitmapCursor:
        return "%s %s hot %s" % (name, c.pixmap().size().toTuple(), c.hotSpot().toTuple())
    return name


def same(a, b):
    if a.shape() != b.shape():
        return False
    if a.shape() == QtCore.Qt.BitmapCursor:
        return a.hotSpot() == b.hotSpot() and a.pixmap().toImage() == b.pixmap().toImage()
    return True


def shown(gpos):
    under = QtWidgets.QApplication.widgetAt(gpos)
    return own_cursor(under), (cls(under) if under is not None else None)


def clear_spot(tab, first, within, reach=6):
    image = tab.grab().toImage().convertToFormat(QtGui.QImage.Format_ARGB32)

    def painted(p):
        at = tab.mapFromGlobal(p)
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                q = at + QtCore.QPoint(dx, dy)
                if image.rect().contains(q) and (image.pixel(q) >> 24) & 255:
                    return True
        return False

    inside = QtCore.QRect(tab.mapToGlobal(QtCore.QPoint(0, 0)), tab.size()).adjusted(
        reach, reach, -reach, -reach).intersected(within)
    points = [QtCore.QPoint(x, y) for y in range(inside.top(), inside.bottom() + 1, 2)
              for x in range(inside.left(), inside.right() + 1, 2)]
    points.sort(key=lambda p: (p - first).manhattanLength())
    for p in points:
        if not painted(p):
            return p
    return None


def tasks_panel():
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if cls(w) != "Gui::OverlayTabWidget" or not w.isVisible():
                continue
        except RuntimeError:
            continue
        for i in range(w.count()):
            if w.tabText(i).replace("&", "").startswith(("Task", "Combo")):
                if w.currentIndex() != i:
                    w.setCurrentIndex(i)
                    settle(600)
                return w
    return None


def away():
    graphics = FreeCADGui.ActiveDocument.ActiveView.graphicsView()
    pointer(graphics.mapToGlobal(graphics.rect().center()))


def start():
    platform = QtGui.QGuiApplication.platformName()
    if platform != "offscreen":
        note("SKIP the platform is %r; this script moves the pointer and runs only with "
             "QT_QPA_PLATFORM=offscreen" % platform)
        STEPS[:] = []
        return
    doc = FreeCAD.newDocument("ThroughCursor")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    doc.recompute()
    STATE["doc"] = doc
    STATE["sketch"] = sketch
    tree = visible("Gui::TreeWidget")
    if tree is None or overlay_of(tree) is None:
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1500)


def find_spot():
    tree = visible("Gui::TreeWidget")
    tab = overlay_of(tree) if tree is not None else None
    if not check("the tree view is in an overlay", tab is not None):
        return False
    if not check("the tree's overlay is see-through", eye(tab, True)):
        return False
    area = tree.viewport()
    band = QtCore.QRect(area.mapToGlobal(QtCore.QPoint(0, area.height() // 2)),
                        area.mapToGlobal(QtCore.QPoint(area.width() - 1, area.height() - 1)))
    spot = clear_spot(tab, band.center(), band)
    if not check("a clear spot of the tree's panel", spot is not None, band.getRect()):
        return False
    first = tree.indexAt(QtCore.QPoint(4, 4))
    row = None
    if first.isValid():
        r = tree.visualRect(first)
        row = area.mapToGlobal(QtCore.QPoint(r.left() + 20, r.center().y()))
    STATE.update(tab=tab, spot=spot, row=row, tree=tree)
    note("INFO the clear spot %s over %s; a painted row at %s"
         % (spot.toTuple(), shown(spot)[1], row.toTuple() if row is not None else None))
    return True


def sketcher():
    FreeCADGui.ActiveDocument.setEdit(STATE["sketch"].Name)
    settle(1500)
    view = FreeCADGui.ActiveDocument.ActiveView
    gl = view.graphicsView().viewport()
    plain = own_cursor(gl)
    away()
    FreeCADGui.runCommand("Sketcher_CreateLine")
    settle(800)
    tool = own_cursor(gl)
    note("INFO the view's cursor without a tool %s, with the line tool %s"
         % (desc(plain), desc(tool)))
    if not check("the line tool sets a cursor of its own on the 3D view", not same(tool, plain),
                 desc(tool)):
        return
    # the spot found in edit mode, the tool running: the panel paints more
    # in edit mode than outside it
    if not find_spot():
        return
    spot, tab = STATE["spot"], STATE["tab"]
    pointer(spot)
    c, under = shown(spot)
    check("3D view, line tool started, pointer moved over the clear spot: the tool's cursor",
          same(c, tool), "shown %s over %s" % (desc(c), under))
    grabber = QtWidgets.QWidget.mouseGrabber()
    note("INFO at the spot: mouse grabber %s; the panel has a cursor of its own %s (%s); "
         "preselected %s" % (cls(grabber) if grabber is not None else None,
                             tab.testAttribute(QtCore.Qt.WA_SetCursor), desc(tab.cursor()),
                             FreeCADGui.Selection.getPreselection().ObjectName))
    # ended and started again while the pointer rests there
    FreeCADGui.ActiveDocument.resetEdit()
    settle(800)
    FreeCADGui.ActiveDocument.setEdit(STATE["sketch"].Name)
    settle(1500)
    QtGui.QCursor.setPos(spot)
    settle(300)
    pointer(spot)
    c, under = shown(spot)
    check("3D view, no tool, pointer resting over the clear spot: the view's own cursor",
          same(c, own_cursor(gl)), "shown %s, the view's %s" % (desc(c), desc(own_cursor(gl))))
    FreeCADGui.runCommand("Sketcher_CreateLine")
    settle(800)
    c, under = shown(spot)
    check("3D view, line tool started while the pointer rests over the clear spot: "
          "the tool's cursor at once", same(c, own_cursor(gl)) and same(c, tool),
          "shown %s, the view's %s" % (desc(c), desc(own_cursor(gl))))
    if STATE["row"] is not None:
        pointer(STATE["row"])
        c, under = shown(STATE["row"])
        check("a painted row of the panel: the panel's own cursor, not the tool's",
              not same(c, tool), "shown %s over %s" % (desc(c), under))
    text_and_handle(tool)
    pointer(spot)
    FreeCADGui.ActiveDocument.resetEdit()
    settle(800)


def text_and_handle(tool):
    """A text area keeps its I-beam, a splitter handle its resize cursor"""
    report = visible("Gui::DockWnd::ReportOutput")
    if report is None:
        dock = mw().findChild(QtWidgets.QDockWidget, "Report view")
        if dock is not None:
            dock.show()
            settle(1000)
        report = visible("Gui::DockWnd::ReportOutput")
    if check("the Report view is shown in an overlay",
             report is not None and overlay_of(report) is not None):
        area = report.viewport()
        at = area.mapToGlobal(QtCore.QPoint(area.width() // 2, area.height() // 2))
        pointer(at)
        c, under = shown(at)
        check("a text area of a panel keeps its I-beam", c.shape() == QtCore.Qt.IBeamCursor,
              "shown %s over %s" % (desc(c), under))
    handle = None
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if cls(w) == "Gui::OverlaySplitterHandle" and w.isVisible() and w.width() > 4 \
                    and w.height() > 4:
                handle = w
                break
        except RuntimeError:
            pass
    if check("a splitter handle shown in an overlay", handle is not None):
        at = handle.mapToGlobal(handle.rect().center())
        pointer(at)
        c, under = shown(at)
        check("a splitter handle keeps its resize cursor",
              c.shape() in (QtCore.Qt.SizeHorCursor, QtCore.Qt.SizeVerCursor,
                            QtCore.Qt.SplitHCursor, QtCore.Qt.SplitVCursor)
              and not same(c, tool),
              "shown %s over %s" % (desc(c), under))


def techdraw():
    import TechDraw  # noqa: F401
    doc = STATE["doc"]
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                     "A4_Landscape_blank.svg")
    page.Template = template
    doc.recompute()
    page.ViewObject.show()
    settle(2500)
    graphics = None
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if cls(w) == "TechDrawGui::QGVPage" and w.isVisible():
                graphics = w
        except RuntimeError:
            pass
    if not check("a TechDraw page is shown", graphics is not None):
        return
    settle(1000)
    port = graphics.viewport()
    rect = QtCore.QRect(port.mapToGlobal(QtCore.QPoint(0, 0)), port.size())
    tab = tasks_panel()
    if not check("the Tasks panel is in an overlay, see-through", tab is not None and eye(tab, True)):
        return
    within = QtCore.QRect(tab.mapToGlobal(QtCore.QPoint(0, 0)), tab.size()).intersected(rect)
    spot = clear_spot(tab, within.center(), within)
    note("INFO the page's viewport at %s; the Tasks panel at %s; the spot %s"
         % (rect.getRect(), QtCore.QRect(tab.mapToGlobal(QtCore.QPoint(0, 0)),
                                         tab.size()).getRect(),
            spot.toTuple() if spot is not None else None))
    if not check("a clear spot of the Tasks panel over the page", spot is not None
                 and rect.contains(spot)):
        return
    cross = QtGui.QCursor(QtCore.Qt.CrossCursor)
    port.setCursor(cross)
    pointer(spot)
    c, under = shown(spot)
    check("TechDraw page, a tool cursor on its viewport, pointer moved over the clear spot: "
          "that cursor", same(c, cross), "shown %s over %s" % (desc(c), under))
    port.setCursor(QtGui.QCursor(QtCore.Qt.ArrowCursor))
    pointer(spot)
    pointing = QtGui.QCursor(QtCore.Qt.PointingHandCursor)
    port.setCursor(pointing)
    settle(500)
    c, under = shown(spot)
    check("TechDraw page, the cursor set while the pointer rests over the clear spot: "
          "shown at once", same(c, pointing), "shown %s over %s" % (desc(c), under))
    port.setCursor(QtGui.QCursor(QtCore.Qt.ArrowCursor))


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(1500, advance)


STEPS[:] = [start, sketcher, techdraw]
QtCore.QTimer.singleShot(3000, advance)
