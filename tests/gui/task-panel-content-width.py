"""A task panel is as wide as its content needs, docked or overlaid, for as
long as it needs it (registers 480, 501).

The task view's least width was its scroll area's fixed 200, whatever the
panel in it held, and the Combo View's a fixed 150: a dimension's task panel
docked at about 200 px cut its labels and showed its Reattach button with no
text (501, dell); the right overlay at a stored 150 cut the panels' OK and
Cancel (480, g1pro). As ruled: wider while the content needs it, no more than
half the window, never saved, and back to the user's width after.

GT_KIND=overlay (GuiTaskPanelWidthOverlay, seed task-panel-width-overlay.user.cfg):
the Combo View alone in the right overlay, its stored Width 150.
GT_KIND=docked (GuiTaskPanelWidthDocked): the default, docked layout.
For a sketch's edit, a Pad's, a TechDraw dimension's and the Dimension
Repair panel's (TechDraw_DimensionRepair), claims:
  - every push button of the panel shows its text whole: as wide as its text
    and the style's button margins -- the Reattach button too;
  - every line edit with text shows it: the Repair panel's Name field, which
    holds "Dimension", looked empty at the default docked width, its
    right-aligned text past the panel's edge (dell);
  - the OK / Cancel box lies across inside what holds the panel, as wide as
    it asks;
  - overlay: the Width stored stays 150, whatever is shown;
and after the edits:
  - the panel is no wider than before the first edit: the user's width, or
    what the task view's own page needs when that is more (overlaid, the
    stored 150 is less than the empty Tasks page needs).
docked, then: the dock's edge dragged during an edit (the sketch's, which
widens the panel), as the user drags it, 100 px wider:
  - the drag widens the dock;
  - after the edit the dock keeps the dragged width: a width the user drags
    to is the user's (as ruled for 501, only a real drag makes one).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KIND = os.environ.get("GT_KIND", "overlay")
RIGHT = "User parameter:BaseApp/MainWindow/DockWindows/OverlayRight"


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


def cls(w):
    return w.metaObject().className()


def combo():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.objectName() == "Combo View":
            return d
    return None


def holder():
    """What holds the panel and decides its width: the right overlay, or the
    dock"""
    d = combo()
    w = d
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return d


def grect(w):
    return QtCore.QRect(w.mapToGlobal(QtCore.QPoint(0, 0)), w.size())


def task_view():
    for w in QtWidgets.QApplication.allWidgets():
        if cls(w) == "Gui::TaskView::TaskView" and w.isVisible():
            return w
    return None


def look(tag):
    tv = task_view()
    hold = holder()
    if not check("%s: the task view is shown" % tag, tv is not None and hold is not None):
        return
    note("INFO %s: %s %s, task view %s least %d" % (
        tag, cls(hold), grect(hold).getRect(), grect(tv).getRect(), tv.minimumSizeHint().width()))
    cut = []
    for b in tv.findChildren(QtWidgets.QPushButton):
        if not b.isVisible() or not b.text():
            continue
        # the text and the style's margins either side: what it takes to show
        # it whole (a button at its least width with its text whole is fine)
        margin = b.style().pixelMetric(QtWidgets.QStyle.PM_ButtonMargin, None, b)
        need = b.fontMetrics().horizontalAdvance(b.text().replace("&", "")) + margin
        if b.width() < need:
            cut.append((b.text(), b.width(), need))
    check("%s: every push button shows its text whole" % tag, not cut, cut)
    hidden = []
    for e in tv.findChildren(QtWidgets.QLineEdit):
        if not e.isVisible() or not e.text():
            continue
        room = e.contentsRect().width() - 8   # the frame's and text margins
        need = e.fontMetrics().horizontalAdvance(e.text())
        # across only: a field below the panel's fold is scrolled to, not cut
        r, h = grect(e), grect(hold)
        inside = r.left() >= h.left() and r.right() <= h.right()
        if need > room or not inside:
            hidden.append((e.objectName(), e.text(), need, room, inside))
    check("%s: every line edit with text shows it" % tag, not hidden, hidden)
    boxes = [b for b in tv.findChildren(QtWidgets.QDialogButtonBox) if b.isVisible()]
    bad = [(grect(b).getRect(), b.sizeHint().width()) for b in boxes
           if grect(b).left() < grect(hold).left() or grect(b).right() > grect(hold).right()
           or b.width() < b.sizeHint().width()]
    check("%s: the OK / Cancel box lies inside, as wide as it asks" % tag,
          bool(boxes) and not bad, bad if boxes else "no box")
    if KIND == "overlay":
        stored = FreeCAD.ParamGet(RIGHT).GetInt("Width", -1)
        check("%s: the Width stored stays 150" % tag, stored == 150, stored)


def drag_edge(dock, dx):
    """the dock's edge toward the 3D view dragged by dx, as the mouse does it:
    a press on the main window's separator left of a right dock, moves, a
    release (the main window moves its separators itself)"""
    w = mw()
    ext = w.style().pixelMetric(QtWidgets.QStyle.PM_DockWidgetSeparatorExtent, None, w)
    g = dock.geometry()
    start = QtCore.QPoint(g.left() - max(ext, 2) // 2 - 1, g.center().y())

    def send(kind, pos, buttons):
        ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(w.mapToGlobal(pos)),
                               QtCore.Qt.LeftButton, buttons, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(w, ev)

    send(QtCore.QEvent.MouseMove, start, QtCore.Qt.NoButton)
    settle(100)
    send(QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton)
    steps = 10
    for i in range(1, steps + 1):
        send(QtCore.QEvent.MouseMove, start + QtCore.QPoint(-dx * i // steps, 0),
             QtCore.Qt.LeftButton)
        settle(30)
    send(QtCore.QEvent.MouseButtonRelease, start + QtCore.QPoint(-dx, 0), QtCore.Qt.NoButton)
    settle(800)


def drag_during_an_edit(gdoc, sk):
    gdoc.setEdit(sk, 0)
    settle(2000)
    dock = holder()
    widened = dock.width()
    drag_edge(dock, 100)
    dragged = holder().width()
    note("INFO the edge dragged during the sketch's edit: %d -> %d" % (widened, dragged))
    if not check("the drag widens the dock", dragged >= widened + 60, (widened, dragged)):
        gdoc.resetEdit()
        settle(1500)
        return
    gdoc.resetEdit()
    settle(2000)
    kept = holder().width()
    check("after the edit the dock keeps the dragged width", abs(kept - dragged) <= 4,
          (dragged, kept))


def run():
    try:
        mw().showNormal()
        mw().resize(1600, 1000)
        settle(1500)
        doc = FreeCAD.newDocument("TaskPanelWidth")
        gdoc = FreeCADGui.getDocument(doc.Name)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 0, 0)))
        box = doc.addObject("Part::Box", "Box")
        body = doc.addObject("PartDesign::Body", "Body")
        psk = body.newObject("Sketcher::SketchObject", "PadSketch")
        pts = [(0, 0), (10, 0), (10, 10)]
        for i in range(3):
            a, b = pts[i], pts[(i + 1) % 3]
            psk.addGeometry(Part.LineSegment(FreeCAD.Vector(a[0], a[1], 0),
                                             FreeCAD.Vector(b[0], b[1], 0)))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = psk
        pad.Length = 5
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                    "A4_Landscape_blank.svg")
        page.Template = tpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        doc.recompute()
        dim = doc.addObject("TechDraw::DrawViewDimension", "Dimension")
        dim.Type = "Distance"
        dim.References2D = [(view, "Edge0")]
        page.addView(dim)
        doc.recompute()
        settle(1000)

        hold = holder()
        if not check("the Combo View is %s" % ("in an overlay" if KIND == "overlay" else "docked"),
                     hold is not None and (cls(hold) == "Gui::OverlayTabWidget")
                     == (KIND == "overlay"), cls(hold) if hold else None):
            return
        before = hold.width()
        note("INFO before any edit: %s width %d" % (cls(hold), before))
        for obj in (sk, pad, dim):
            gdoc.setEdit(obj, 0)
            settle(2000)
            look(obj.Name)
            gdoc.resetEdit()
            settle(1500)
        # the Dimension Repair panel, the dimension selected
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, dim.Name)
        settle(300)
        FreeCADGui.runCommand("TechDraw_DimensionRepair", 0)
        settle(2000)
        look("Repair")
        FreeCADGui.Control.closeDialog()
        FreeCADGui.Selection.clearSelection()
        settle(1500)
        after = holder().width()
        tvs = [w for w in QtWidgets.QApplication.allWidgets()
               if cls(w) == "Gui::TaskView::TaskView"]
        d = combo()
        note("INFO after the edits: %s width %d, dock least %d hint %d; Combo View least %d "
             "tab %s; task views %r" % (
                 cls(holder()), after, d.minimumSizeHint().width(), d.sizeHint().width(),
                 d.widget().minimumSizeHint().width(),
                 d.widget().getTabPanel().currentIndex() if hasattr(d.widget(), "getTabPanel")
                 else "?",
                 [(t.isVisible(), t.width(), t.minimumSizeHint().width()) for t in tvs]))
        check("after the edits the panel is no wider than before them",
              after <= before + 2, (before, after))
        if KIND == "docked":
            drag_during_an_edit(gdoc, sk)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
