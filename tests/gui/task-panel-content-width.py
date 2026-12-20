"""A task panel is as wide as its content needs, docked or overlaid, for as
long as it needs it (registers 480, 501, 713).

The task view's least width was its scroll area's fixed 200, whatever the
panel in it held, and the Combo View's a fixed 150: a dimension's task panel
docked at about 200 px cut its labels and showed its Reattach button with no
text (501, dell); the right overlay at a stored 150 cut the panels' OK and
Cancel (480, g1pro). As ruled: wider while the content needs it, no more than
half the window, never saved, and back to the user's width after.

GT_KIND=overlay (GuiTaskPanelWidthOverlay, seed task-panel-width-overlay.user.cfg):
the Combo View alone in the right overlay, its stored Width 150.
GT_KIND=docked (GuiTaskPanelWidthDocked): the default, docked layout -- the tree
and the properties in docks of their own, so the Combo View has no Model tab.
GT_KIND=combo (GuiTaskPanelWidthCombo, seed task-panel-width-combo.user.cfg):
docked, the tree and the properties inside the Combo View, behind its Model
tab (FreeCAD's layout, and dwin's on Windows); the claims about the Model tab
are checked in this layout only, where there is one.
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
  - the panel is no wider than before the first edit: the user's width (the
    Tasks page with no dialog in it asks for nothing, so docked and overlaid
    start at the stored or default 150 as on stage 17).
Only the Tasks page shown with a panel in it counts (notes' ruling,
2026-12-17: stage 18 started the view at 871 px in a 1400 px window on
Windows, the docked Combo View widened by the idle Tasks page behind its Model
tab):
  - no edit, a task watcher whose panel needs 560 px: the Combo View keeps the
    user's width, the Model tab shown and the Tasks tab shown alike;
  - during the sketch's edit, the Model tab shown: the user's width; the Tasks
    tab shown again: as wide as the edit's panel needs again;
  - the Pad's edit ended by its Cancel button, then by its OK button: the
    width the panel had before the edit, each time (dwin's stage-18 run kept
    the TechDraw page 30 px narrower after Cancel and OK).
docked, then: the dock made wider as a dialog's page shows, by no drag of its
edge -- what the main window's layout does when the page needs more for a
moment than it settles to, which under load stayed (register 713: the Pad's
panel at 339 px, then 256, and the dock left at 339 after the edit, its width
taken for the user's). Here the main window widens it, at once, 400 px past
the user's width, to a panel needing about 380:
  - during the edit the dock comes back to what the panel needs;
  - after the edit it is the user's width: a width the dock reaches without
    a drag never becomes the user's.
docked, then: the dock's edge dragged during an edit (the sketch's, which
widens the panel), as the user drags it, 100 px wider:
  - the drag widens the dock;
  - after the edit the dock keeps the dragged width: a width the user drags
    to is the user's (as ruled for 501, only a real drag makes one).
Last, every kind, no dialog open and every dock overlaid:
  - each overlay is the size across stored for it, the user's: no member
    but a dialog's panel asks an overlay for room (notes, 2026-12-18: the
    bottom overlay grew to the Transaction log's least height and the left
    one, the tree's, shrank by as much -- three overlay rows red on Windows).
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
    """the dock's edge toward the 3D view dragged by dx away from the dock, as
    the mouse does it: a press on the main window's separator beside the dock
    (left of a right dock, right of a left one: the combo kind's Combo View
    stands left), moves, a release (the main window moves its separators
    itself)"""
    w = mw()
    ext = w.style().pixelMetric(QtWidgets.QStyle.PM_DockWidgetSeparatorExtent, None, w)
    g = dock.geometry()
    if w.dockWidgetArea(dock) == QtCore.Qt.LeftDockWidgetArea:
        start = QtCore.QPoint(g.right() + max(ext, 2) // 2 + 1, g.center().y())
        dx = -dx
    else:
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


def combo_tabs():
    d = combo()
    return d.widget().findChild(QtWidgets.QTabWidget) if d and d.widget() else None


def has_model_tab():
    tabs = combo_tabs()
    return tabs is not None and any(tabs.tabText(i).replace("&", "") == "Model"
                                    for i in range(tabs.count()))


def show_tab(name):
    tabs = combo_tabs()
    for i in range(tabs.count()):
        if tabs.tabText(i).replace("&", "") == name:
            tabs.setCurrentIndex(i)
            settle(1200)
            return True
    return False


class WideWatcher:
    """An idle task watcher whose panel needs 560 px across"""
    def __init__(self):
        b = QtWidgets.QPushButton("A watcher's wide button")
        b.setMinimumWidth(560)
        self.title = "Wide watcher"
        self.widgets = [b]

    def shouldShow(self):
        return True


def idle_watcher(user):
    FreeCADGui.Control.addTaskWatcher([WideWatcher()])
    settle(1500)
    model = has_model_tab()
    for tab in ("Model", "Tasks") if model else ("Tasks",):
        if not check("idle, the %s tab: the tab is shown" % tab, show_tab(tab)):
            continue
        now = holder().width()
        check("idle, a watcher's panel needing 560 px, the %s tab shown: the user's width"
              % tab, abs(now - user) <= 4, (user, now))
    if model:
        show_tab("Model")
    FreeCADGui.Control.clearTaskWatcher()
    settle(1500)


def model_tab_during_an_edit(gdoc, sk, user):
    gdoc.setEdit(sk, 0)
    settle(2000)
    widened = holder().width()
    note("INFO the sketch's edit, the Tasks tab: %d (user %d)" % (widened, user))
    if check("the edit: the Model tab is shown", show_tab("Model")):
        now = holder().width()
        check("the edit, the Model tab shown: the user's width", abs(now - user) <= 4,
              (user, now))
    if check("the edit: the Tasks tab is shown again", show_tab("Tasks")):
        now = holder().width()
        check("the edit, the Tasks tab again: as wide as its panel needs again",
              abs(now - widened) <= 4, (widened, now))
    gdoc.resetEdit()
    settle(2000)


def press(end):
    which = QtWidgets.QDialogButtonBox.Ok if end == "OK" else QtWidgets.QDialogButtonBox.Cancel
    tv = task_view()
    for box in (tv.findChildren(QtWidgets.QDialogButtonBox) if tv else []):
        b = box.button(which)
        if box.isVisible() and b is not None and b.isVisible():
            b.click()
            return True
    return False


def ended_by_a_button(gdoc, pad, user):
    for end in ("Cancel", "OK"):
        gdoc.setEdit(pad, 0)
        settle(2000)
        during = holder().width()
        if not check("the Pad's edit: its %s button is pressed" % end, press(end)):
            gdoc.resetEdit()
            settle(1500)
            continue
        settle(2000)
        now = holder().width()
        note("INFO the Pad's edit ended by %s: %d before, %d during, %d after" % (
            end, user, during, now))
        check("the Pad's edit ended by %s: the width it had before the edit" % end,
              abs(now - user) <= 4, (user, during, now))


class PanelDialog:
    """A Python dialog whose panel needs about 380 px across: a 300 px button
    and the panel's frames"""
    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("A 300 px panel")
        lay = QtWidgets.QVBoxLayout(self.form)
        b = QtWidgets.QPushButton("A 300 px button")
        b.setMinimumWidth(300)
        lay.addWidget(b)

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def accept(self):
        return True

    def reject(self):
        return True


def widened_without_a_drag():
    user = holder().width()
    FreeCADGui.Control.showDialog(PanelDialog())
    # At once, before the task view fits its dock (100 ms after the page
    # shows): the dock made wider by no drag, and kept so -- under load the
    # main window's layout did it, for a least width the page had a moment
    mw().resizeDocks([holder()], [user + 400], QtCore.Qt.Horizontal)
    QtWidgets.QApplication.processEvents()
    widened = holder().width()
    settle(2000)
    during = holder().width()
    FreeCADGui.Control.closeDialog()
    settle(2000)
    now = holder().width()
    note("INFO the dock widened by no drag as the page showed: %d user, %d widened, %d during, "
         "%d after" % (user, widened, during, now))
    if not check("the dock widened by no drag as the page showed: widened", widened >= user + 300,
                 (user, widened)):
        return
    check("the dock widened by no drag as the page showed: during the edit, as wide as the panel "
          "needs", during <= widened - 100, (user, widened, during))
    check("the dock widened by no drag as the page showed: after the edit, the user's width",
          abs(now - user) <= 4, (user, widened, during, now))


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


def overlaid_all_idle():
    """No dialog open, every dock overlaid: each overlay is the size across
    the user gave it, the one stored (Width at the left and the right, Height
    at the top and the bottom). The bottom overlay grew from 112 to 295 px,
    its Transaction log's least height, the left one shrank by as much (447
    -> 264 px, the tree's rows 46 px), and the left one widened to its
    tree's least width, 126 -> 210 (GuiOverlayPassThrough,
    GuiOverlayItemOutlineAndHover, GuiOverlayScrollBarsHover, red on Windows
    with 501 only)."""
    FreeCADGui.Control.closeDialog()
    settle(800)

    def tree_overlaid():
        # shown or not: in the combo kind it is behind the Combo View's
        # Model tab, and the Tasks tab may be the one shown
        for t in QtWidgets.QApplication.allWidgets():
            if cls(t) == "Gui::TreeWidget":
                w = t
                while w is not None and cls(w) != "Gui::OverlayTabWidget":
                    w = w.parentWidget()
                if w is not None:
                    return True
        return False

    # a toggle: with the Combo View overlaid (GT_KIND=overlay) the first
    # docks it, the second overlays every dock -- or did nothing at all
    # there, a tab left behind with no panel (register 633)
    for _ in range(2):
        if tree_overlaid():
            break
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2500)
    docks = []
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.isVisible():
            w = d
            while w is not None and cls(w) != "Gui::OverlayTabWidget":
                w = w.parentWidget()
            docks.append((d.objectName(), w.objectName() if w is not None else "docked"))
    note("INFO no dialog, all docks overlaid: tree overlaid %s; docks shown %s"
         % (tree_overlaid(), docks))
    seen = 0
    for w in mw().findChildren(QtWidgets.QTabWidget):
        if cls(w) != "Gui::OverlayTabWidget" or not w.count() or not w.isVisible():
            continue
        name = w.objectName()
        sideways = name in ("OverlayLeft", "OverlayRight")
        key = "Width" if sideways else "Height"
        stored = FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/"
                                  + name).GetInt(key)
        shown = w.width() if sideways else w.height()
        seen += 1
        check("no dialog, all docks overlaid: %s is %s %d as stored" % (name, key.lower(),
                                                                         stored),
              abs(shown - stored) <= 2,
              (shown, stored, [w.widget(i).objectName() for i in range(w.count())]))
    check("no dialog, all docks overlaid: the tree is in an overlay", tree_overlaid())
    check("no dialog, all docks overlaid: two overlays or more are shown", seen >= 2, seen)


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
        if not check("the Combo View %s Model tab" % ("has a" if KIND == "combo" else "has no"),
                     has_model_tab() == (KIND == "combo")):
            return
        before = hold.width()
        note("INFO before any edit: %s width %d" % (cls(hold), before))
        idle_watcher(before)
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
        if KIND == "combo":
            model_tab_during_an_edit(gdoc, sk, before)
        ended_by_a_button(gdoc, pad, before)
        if KIND in ("docked", "combo"):
            widened_without_a_drag()
            drag_during_an_edit(gdoc, sk)
        overlaid_all_idle()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
