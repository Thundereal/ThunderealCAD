"""A dialog's form is never squeezed below what its layout needs (register 854).

g1pro, in the Classic look: the docked task panel starts 262 px wide, the
Welding Symbol form needs 297 there (274 to 297 on Windows, by its fonts), and
the task view squeezed the form below that instead of widening the dock or
scrolling -- every widget cut, the check boxes too ("Field Welc", "All
Aroun"). The form's .ui sets a minimum width of its
own, 250: an explicit minimum stands in for the form's least width in the
layout above it, so the task view read 250 and the dock stayed narrow. 18
task forms set such a floor (200 or 250), each squeezed the same way in a
look whose fonts need more.

As ruled (notes, 2026-12-22): a dialog's minimum width is honoured by the
dock, or the view scrolls.

The default docked layout, the Classic look, TechDraw: a page, a view of a
box, a leader on the view, the leader selected, Add Welding Information.
Claims:
  - preconditions: the form's layout needs more than the form's own minimum
    width, and more than the dock's room before the dialog -- else this row
    proves nothing;
  - the form is as wide as its layout needs, and every check box, button and
    label in it shows its text whole: a button's within what the style leaves
    inside its frame, and a button made narrower than that is told;
  - the task panel's least width holds the form's need: a dock that cannot
    widen that far scrolls rather than cuts;
  - the dialog cancelled, the dock is back at its width before it (501);
  - the dock dragged wider than the form needs: the dialog leaves the user's
    width as it is, the form whole, and so does Cancel (notes: a width the
    user dragged wider stays theirs);
  - every dock overlaid (Std_DockOverlayAll): the Combo View in the right
    overlay, the form whole -- or, where the overlay cannot hold it, the
    panel scrolls -- and after Cancel the overlay is back at its width.
Pictures of the form, weld-panel-<phase>.png, go to notes.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "WeldPanelWidth"
# TaskWeldingSymbol.ui: the form's own minimumSize width
UI_FLOOR = 250
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    cond = bool(cond)
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def combo_dock():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.objectName() == "Combo View":
            return d
    return None


def task_area(d):
    """The shown scroll area holding a task panel"""
    for a in d.findChildren(QtWidgets.QScrollArea):
        w = a.widget()
        if a.isVisible() and w is not None and cls(w) == "Gui::TaskView::TaskPanel":
            return a
    return None


def holder(d):
    """What holds the task view and decides its width: the overlay, or the dock"""
    w = d
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return d


def drag_edge(dock, dx):
    """The dock's edge toward the 3D view dragged by dx away from the dock, as
    the mouse does it (task-box-fits-fresh-width.py)"""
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
    settle(0.1)
    send(QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton)
    steps = 10
    for i in range(1, steps + 1):
        send(QtCore.QEvent.MouseMove, start + QtCore.QPoint(-dx * i // steps, 0),
             QtCore.Qt.LeftButton)
        settle(0.03)
    send(QtCore.QEvent.MouseButtonRelease, start + QtCore.QPoint(-dx, 0), QtCore.Qt.NoButton)
    settle(0.8)


def make():
    import TechDrawGui  # noqa: F401
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 20
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.X, view.Y = 120.0, 110.0
    lead = doc.addObject("TechDraw::DrawLeaderLine", "Leader")
    page.addView(lead)
    lead.LeaderParent = view
    lead.X, lead.Y = -30.0, -30.0
    # way points in page units (a tenth of a mm), with a kink for the symbol
    lead.WayPoints = [FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(-200, 0, 0),
                      FreeCAD.Vector(-300, 100, 0)]
    doc.recompute()
    settle(1.5)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc


def whole(form):
    """Every check box, button and one-line label of the form that has less
    room than its text needs"""
    cut = []
    kinds = (QtWidgets.QCheckBox, QtWidgets.QPushButton, QtWidgets.QRadioButton,
             QtWidgets.QLabel)
    for w in form.findChildren(QtWidgets.QWidget):
        if not isinstance(w, kinds) or not w.isVisible() or not w.text():
            continue
        if isinstance(w, QtWidgets.QLabel) and w.wordWrap():
            continue
        room, needs = w.width(), w.minimumSizeHint().width() - 1
        if isinstance(w, QtWidgets.QPushButton):
            room, needs = contents(w), text_width(w)
        if room < needs:
            cut.append("%s %r %d<%d" % (cls(w), w.text()[:16], room, needs))
    return cut


def text_width(button):
    return button.fontMetrics().horizontalAdvance(button.text().replace("&", ""))


def contents(button):
    """The width the style leaves for a button's text inside its frame. Not
    the button's size hint, which is the style's nominal 75 px or more for
    any text; not a guess of the frame, which took a cut "Flip Sides" for
    whole (6 px, where the frame takes more)"""
    opt = QtWidgets.QStyleOptionButton()
    opt.initFrom(button)
    opt.text = button.text()
    if button.autoDefault():
        opt.features |= QtWidgets.QStyleOptionButton.AutoDefaultButton
    return button.style().subElementRect(
        QtWidgets.QStyle.SE_PushButtonContents, opt, button).width()


def judges_buttons(form, tag):
    """whole() tells a button a little too narrow for its text and frame"""
    b = next((w for w in form.findChildren(QtWidgets.QPushButton)
              if w.isVisible() and w.text().replace("&", "") == "Flip Sides"), None)
    if not check("%s: the form has its Flip Sides button" % tag, b is not None):
        return
    frame = b.width() - contents(b)
    # judged at once: the panel gives a button that is too narrow its room back
    size, least = b.size(), b.minimumWidth()
    b.setMinimumWidth(0)
    b.resize(text_width(b) + frame - 1, size.height())
    told = whole(form)
    check("%s: Flip Sides a pixel narrower than its text and frame is told" % tag,
          any("Flip Sides" in c for c in told), (b.width(), text_width(b), frame, told))
    b.setMinimumWidth(least)
    b.resize(size)
    settle(0.3)


def weld_dialog(doc, tag, docked):
    """The leader selected, Add Welding Information: the form judged, then
    Cancel. Returns (holder width before, during, after, the form's need)"""
    d = combo_dock()
    hold = holder(d)
    before = hold.width()
    a = task_area(d)
    room = a.viewport().width() if a is not None else hold.width()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Leader")
    settle(1)
    FreeCADGui.runCommand("TechDraw_WeldSymbol")
    settle(3)
    during = need = None
    try:
        if not check("%s: the Welding Symbol dialog is shown" % tag,
                     FreeCADGui.Control.activeDialog()):
            return before, None, None, None
        forms = [w for w in d.findChildren(QtWidgets.QWidget)
                 if w.objectName() == "TaskWeldingSymbol" and w.isVisible()]
        if not check("%s: its form is shown in the Combo View" % tag, forms, len(forms)):
            return before, None, None, None
        form = forms[0]
        need = form.layout().totalMinimumSize().width()
        a = task_area(d)
        panel = a.widget() if a is not None else None
        hold = holder(d)
        during = hold.width()
        note("INFO %s: %s before the dialog %d, room %d; the form: own minimum %d, its "
             "layout needs %d, width %d; %s %d; panel least %s, viewport %s" % (
                 tag, cls(hold), before, room, form.minimumWidth(), need, form.width(),
                 cls(hold), during, panel.minimumSizeHint().width() if panel else None,
                 a.viewport().width() if a else None))
        hold.grab().save(os.path.join(OUT, "weld-panel-%s.png" % tag.split()[0]))
        check("%s: precondition, the form's layout needs more than the minimum width its "
              ".ui gives it" % tag, need > UI_FLOOR, (need, UI_FLOOR))
        # the margins of the box and the panel around the form count too
        around = panel.width() - form.width() if panel is not None else 0
        check("%s: the task panel's least width holds the form's need and the margins "
              "around it" % tag,
              panel is not None and panel.minimumSizeHint().width() >= need + around - 1,
              (panel.minimumSizeHint().width() if panel else None, need, around))
        scrolls = a is not None and a.horizontalScrollBar().isVisible()
        if a is not None and a.viewport().width() < need and not docked:
            note("INFO %s: the overlay holds less than the form needs: it scrolls" % tag)
            check("%s: narrower than the form, the panel scrolls" % tag, scrolls,
                  (a.viewport().width(), need))
            return before, during, None, need
        check("%s: the form is as wide as its layout needs" % tag, form.width() >= need - 1,
              (form.width(), need))
        cut = whole(form)
        check("%s: every check box, button and label of the form shows its text whole" % tag,
              not cut, cut)
        judges_buttons(form, tag)
        return before, during, None, need
    finally:
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        settle(2.5)


def closed(tag, before):
    after = holder(combo_dock()).width()
    note("INFO %s, the dialog closed: %d before, %d after" % (tag, before, after))
    check("%s: after the dialog the width is back at its width before it" % tag,
          abs(after - before) <= 4, (before, after))
    return after


def overlay_all():
    """Every dock overlaid; True once the Combo View is in an overlay. A toggle,
    so at most twice (task-panel-content-width.py)"""
    for _ in range(2):
        if cls(holder(combo_dock())) == "Gui::OverlayTabWidget":
            return True
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2.5)
    return cls(holder(combo_dock())) == "Gui::OverlayTabWidget"


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        ok = FreeCADGui.applyTheme("Classic")
        settle(2.5)
        check("the Classic look is applied", ok, ok)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(2)
        doc = make()
        d = combo_dock()
        if not check("the Combo View is docked", d is not None and not d.isFloating()):
            return
        # A: the fresh profile's width
        a = task_area(d)
        room = a.viewport().width() if a is not None else d.width()
        before, during, _, need = weld_dialog(doc, "docked", True)
        if need is not None:
            check("docked: precondition, the form needs more than the dock's room before "
                  "the dialog", need > room, (need, room))
        closed("docked", before)
        # B: dragged wider than the form needs
        if need is not None:
            d = combo_dock()
            want = before + (need - room) + 120
            drag_edge(d, want - d.width())
            settle(1)
            wide = d.width()
            note("INFO the dock dragged to %d: %d" % (want, wide))
            if check("the dock is dragged wider than the form needs", wide >= want - 4,
                     (want, wide)):
                b2, during2, _, _ = weld_dialog(doc, "dragged wider", True)
                check("dragged wider: the dialog leaves the user's width as it is",
                      during2 is not None and abs(during2 - wide) <= 4, (wide, during2))
                closed("dragged wider", wide)
        # C: every dock overlaid
        if check("every dock overlaid: the Combo View is in an overlay", overlay_all(),
                 cls(holder(combo_dock()))):
            b3, _, _, _ = weld_dialog(doc, "overlay", False)
            closed("overlay", b3)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
