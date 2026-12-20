"""The smart Dimension tool belongs to the page in front (register 577).

The tool runs in its page's widget. A page switched away from was only
hidden, and its tool lived on: once it had a pick, its selection observer
took every other view's picks out of the selection, so the tool started on
the next page never saw its circle. The page's widget, and the tool with it,
even outlived the page's document: picks in a new document were dropped, and
once that crashed on the closed page.

The tool ends when the user goes into another view -- the keyboard or a
press into it -- and when its page is put away or closed; not when the main
window comes forward for a click in its tree. Pages of one plate:
  - Floating: page D in a window of its own, the tool on it with a pick. The main window brought forward and
    its tree, property view and task panel clicked: the tool still on. D's
    window again: D the active window, the tool still on; Esc ends it.
  - The user's case, a split view (S): one cell shows page S1, the tool on
    it with a pick. The cell switched to S2 with its own menu: S1's tool
    ended, nothing open; S2's tool takes S2's circle, and it stays in the
    selection. Back to S1 and to S2 again, each tool taking its circle;
    Esc ends the last.
  - Tabs (A): the tool on page A1 with a pick; A2 brought to the front: A1's
    tool ended; A2's tool takes A2's circle. The tree, the property view and
    the task panel clicked: A2 still the active window, its tool still on
    and taking M. Esc ends it; a click then picks nothing.
  - The tool on A1 again with a pick, and document A closed under it:
    nothing crashes. In a new document B a pick added to the selection is
    kept, and B's own tool takes B's circle; Esc ends it, nothing open.
  - A split view (C) of a page and a 3D view: the tool on the page with a
    pick; its own cell made active again, the keyboard into it, the tree
    clicked: the tool still on. The keyboard put into the 3D cell the way Qt
    puts it back when a window becomes the active one
    (Qt.ActiveWindowFocusReason -- the main window's last focus, restored as
    it comes forward, register 722): the tool still on; that is no move of the
    user's. A click in the 3D cell, another view: the tool ended, nothing
    open.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC_S, DOC_A, DOC_B, DOC_C, DOC_D = ("ToolSwitchS", "ToolSwitchA", "ToolSwitchB",
                                    "ToolSwitchC", "ToolSwitchD")
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
# Each page in a tab of its own: a switch puts the other page away, as the
# user's did (docs/ViewPlacement.md sec 3.2)
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
HAD_TARGET = OPEN_VIEW.GetString("DocViewTarget", "")
VIEW_X, VIEW_Y, SCALE = 120.0, 110.0, 2.0
EDGE = 65536 + 103
L = QtCore.Qt.LeftButton
STEPS = []
STATE = {}
TOPS = {}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def page_view(page):
    """the page widget of the page object named `page` -- in the main window
    or in a window of its own; a shown one before one on its way out"""
    found = []
    for top in QtWidgets.QApplication.topLevelWidgets():
        for v in top.findChildren(QtWidgets.QGraphicsView):
            try:
                if (v.metaObject().className() == "TechDrawGui::QGVPage"
                        and v.objectName() == page + "View"):
                    found.append((not v.isVisible(), v, top))
            except RuntimeError:
                # a widget on its way out
                continue
    found.sort(key=lambda t: t[0])
    if not found:
        return None
    # PySide lets go of a child's wrapper with its parent's: the window's
    # is kept while the page's is in use
    TOPS[page] = found[0][2]
    return found[0][1]


def mdi_of(page):
    """the window the page is shown in: its MDIViewPage, which carries the
    page's name -- found among the windows, as page_view() does"""
    for top in QtWidgets.QApplication.topLevelWidgets():
        cands = [top] + top.findChildren(QtWidgets.QWidget, page)
        for w in cands:
            try:
                if (w.metaObject().className() == "TechDrawGui::MDIViewPage"
                        and w.objectName() == page):
                    TOPS["window " + page] = top
                    return w
            except RuntimeError:
                continue
    return None


def activate(page):
    """the page's window made the active one; whether it is"""
    for name in FreeCAD.listDocuments():
        for v in FreeCADGui.getDocument(name).mdiViewsOfType("TechDrawGui::MDIViewPage"):
            if v.getPage().Name == page:
                FreeCADGui.getMainWindow().setActiveWindow(v)
                active = FreeCADGui.getMainWindow().getActiveWindow()
                return active is not None and active.getPage().Name == page
    return False


def dims(name):
    return [o for o in FreeCAD.getDocument(name).Objects
            if o.TypeId == "TechDraw::DrawViewDimension"]


def make_doc(name, pages, shown=None):
    d = FreeCAD.newDocument(name)
    outline = Part.makePolygon([FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(40, 0, 0),
                                FreeCAD.Vector(40, 20, 0), FreeCAD.Vector(10, 20, 0),
                                FreeCAD.Vector(0, 0, 0)])
    solid = Part.Face(outline).extrude(FreeCAD.Vector(0, 0, 5))
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = solid.cut(Part.makeCylinder(4, 5, FreeCAD.Vector(26, 10, 0)))
    for p in pages:
        page = d.addObject("TechDraw::DrawPage", p)
        template = d.addObject("TechDraw::DrawSVGTemplate", p + "Template")
        template.Template = os.path.join(
            FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
        page.Template = template
        view = d.addObject("TechDraw::DrawViewPart", "View" + p)
        page.addView(view)
        view.Source = [plate]
        view.Direction = FreeCAD.Vector(0, 0, 1)
        view.XDirection = FreeCAD.Vector(1, 0, 0)
        view.ScaleType = "Custom"
        view.Scale = SCALE
        view.X, view.Y = VIEW_X, VIEW_Y
    d.recompute()
    d.UndoMode = 1
    for p in pages if shown is None else shown:
        FreeCADGui.getDocument(name).getObject(p).show()
    return d


def frame(page):
    v = page_view(page)
    v.resetTransform()
    v.scale(1.5, 1.5)
    # the hole: the plate's middle (20, 10) at the view's place, 2:1
    v.centerOn(QtCore.QPointF((VIEW_X + 12.0) * 10.0, -VIEW_Y * 10.0))


def circle_point(page):
    """a point of the page widget on the hole's circle, which its edge
    item takes"""
    v = page_view(page)
    for it in v.scene().items():
        if it.type() != EDGE or not it.isVisible():
            continue
        r = it.sceneBoundingRect()
        if abs(r.width() - r.height()) < 6 and r.width() > 60:
            for d in (1, 2, 3, 4, 6):
                p = v.mapFromScene(QtCore.QPointF(r.center().x(), r.top() + d))
                if any(h is it for h in v.items(p)):
                    return p
    raise RuntimeError("no circle to click on %s" % page)


def empty_point(page):
    return page_view(page).mapFromScene(
        QtCore.QPointF((VIEW_X + 58.0) * 10.0, -(VIEW_Y - 5.0) * 10.0))


def mouse(page, kind, pos, button, buttons):
    vp = page_view(page).viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def click(page, p):
    mouse(page, QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(page, QtCore.QEvent.MouseButtonPress, p, L, L)
    mouse(page, QtCore.QEvent.MouseButtonRelease, p, L, QtCore.Qt.NoButton)


def key(page, k):
    w = page_view(page)
    w.setFocus()
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(w, QtGui.QKeyEvent(kind, k, QtCore.Qt.NoModifier))


def esc(page):
    key(page, QtCore.Qt.Key_Escape)


def elsewhere():
    """a click in the tree, the property view and the task panel -- blank
    space in each, where a click picks nothing; the names of those clicked"""
    names = ("Gui::TreeWidget", "Gui::PropertyEditor::PropertyEditor",
             "Gui::TaskView::TaskView")
    done = []
    found = {}
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        name = w.metaObject().className()
        if name in names and (name not in found or w.isVisible()):
            found[name] = w
    for name in names:
        w = found.get(name)
        if w is None:
            continue
        restore = None
        if not w.isVisible():
            # the task panel in the combo view's other tab: that tab in front
            tabs = w.parentWidget()
            while tabs is not None and not isinstance(tabs, QtWidgets.QTabWidget):
                tabs = tabs.parentWidget()
            if tabs is None:
                continue
            for i in range(tabs.count()):
                if tabs.widget(i).isAncestorOf(w):
                    restore = (tabs, tabs.currentIndex())
                    tabs.setCurrentIndex(i)
            if not w.isVisible():
                continue
        vp = w.viewport() if isinstance(w, QtWidgets.QAbstractScrollArea) else w
        p = QtCore.QPoint(vp.width() - 4, vp.height() - 4)
        w.setFocus()
        for kind, b, bs in ((QtCore.QEvent.MouseButtonPress, L, L),
                            (QtCore.QEvent.MouseButtonRelease, L, QtCore.Qt.NoButton)):
            QtWidgets.QApplication.sendEvent(vp, QtGui.QMouseEvent(
                kind, QtCore.QPointF(p), QtCore.QPointF(vp.mapToGlobal(p)), b, bs,
                QtCore.Qt.NoModifier))
        done.append(name)
        if restore is not None:
            restore[0].setCurrentIndex(restore[1])
    return done


def active_page():
    v = FreeCADGui.getMainWindow().getActiveWindow()
    return v.getPage().Name if v is not None and hasattr(v, "getPage") else None


def picked():
    return [(s.DocumentName, s.ObjectName, tuple(s.SubElementNames))
            for s in FreeCADGui.Selection.getSelectionEx("*")]


def preview(name, docname, view, kind="Diameter"):
    made = dims(docname)
    refs = [r[0].Name for r in made[-1].References2D] if made else []
    check("%s: one dimension, a %s of %s" % (name, kind.lower(), view),
          len(made) == 1 and made[-1].Type == kind and refs == [view],
          [(o.Name, o.Type) for o in made] + refs)
    check("%s: a transaction open" % name,
          FreeCAD.getDocument(docname).HasPendingTransaction)


def nothing(name, docname):
    d = FreeCAD.getDocument(docname)
    check("%s: no dimension, no step, nothing open" % name,
          not dims(docname) and not d.UndoNames and not d.HasPendingTransaction,
          ([o.Name for o in dims(docname)], d.UndoNames[:3], d.HasPendingTransaction))


def cell_button(page):
    """the menu button of the split view's cell the page is shown in"""
    v = page_view(page)
    for button in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget,
                                                         "ViewAreaMenuButton"):
        cell = button.parentWidget()
        if v is not None and cell is not None and cell.isAncestorOf(v):
            return button
    return None


def show_in_cell(shown, page):
    """the cell showing page `shown` switched to `page`, as the user does it:
    the cell's menu, the page's entry picked"""
    button = cell_button(shown)
    if button is None:
        return False

    def act():
        menu = QtWidgets.QApplication.activePopupWidget()
        if not isinstance(menu, QtWidgets.QMenu):
            return
        chosen = next((a for a in menu.actions() if a.text() == page), None)
        if chosen is not None:
            # as a user picks it: the menu's exec() returns the action
            menu.setActiveAction(chosen)
            for what in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
                QtWidgets.QApplication.sendEvent(
                    menu, QtGui.QKeyEvent(what, QtCore.Qt.Key_Return, QtCore.Qt.NoModifier))
        if menu.isVisible():
            menu.close()

    QtCore.QTimer.singleShot(400, act)
    for kind, bs in ((QtCore.QEvent.MouseButtonPress, L),
                     (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton)):
        QtWidgets.QApplication.sendEvent(button, QtGui.QMouseEvent(
            kind, QtCore.QPointF(4, 4), L, bs, QtCore.Qt.NoModifier))
    return True


def shown_in_cell(page):
    v = page_view(page)
    return v is not None and v.isVisible() and cell_button(page) is not None


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
        "TransactionLogCoalesceSeconds", 0)
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    # the page in a window of its own, out of the main window
    OPEN_VIEW.SetString("DocViewTarget", "Floating")
    make_doc(DOC_D, ["PageD"])


@step(5000)
def start_d():
    if not check("page D has its widget, in a window of its own",
                 page_view("PageD") is not None and mdi_of("PageD").isWindow(),
                 page_view("PageD")):
        raise RuntimeError("no floating page D")
    frame("PageD")
    FreeCAD.getDocument(DOC_D).clearUndos()
    activate("PageD")
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(1000)
def pick_d():
    click("PageD", circle_point("PageD"))


@step(1500)
def d_main_window():
    preview("the tool on D, in a window of its own", DOC_D, "ViewPageD")
    # the main window brought forward -- the tree clicked in it -- and the
    # page's window again
    FreeCADGui.getMainWindow().activateWindow()
    STATE["clicked"] = elsewhere()


@step(1500)
def d_back():
    note("INFO the main window forward: active page %s, clicked %s"
         % (active_page(), STATE.pop("clicked")))
    preview("the main window forward, the tree clicked: D's tool still on", DOC_D,
            "ViewPageD")
    mdi_of("PageD").activateWindow()


@step(1500)
def judge_d():
    check("D's window again: D the active window", active_page() == "PageD", active_page())
    preview("D's window again: its tool still on", DOC_D, "ViewPageD")
    esc("PageD")


@step(1500)
def judge_d_esc():
    nothing("Esc on D", DOC_D)
    FreeCAD.closeDocument(DOC_D)
    # the user's case: a split view, one cell switched from page to page
    OPEN_VIEW.SetString("DocViewTarget", "Split")
    make_doc(DOC_S, ["PageS1", "PageS2"], ["PageS1"])


def start_tool(page, docname):
    frame(page)
    FreeCAD.getDocument(docname).clearUndos()
    activate(page)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(5000)
def start_s1():
    if not check("page S1 shown in a cell of a split view", shown_in_cell("PageS1"),
                 page_view("PageS1")):
        raise RuntimeError("no page S1 in a cell")
    start_tool("PageS1", DOC_S)


@step(1000)
def pick_s1():
    click("PageS1", circle_point("PageS1"))


@step(1500)
def switch_s2():
    preview("split: S1's circle picked", DOC_S, "ViewPageS1")
    STATE["s1"] = page_view("PageS1")
    check("split: S1's cell has its menu", show_in_cell("PageS1", "PageS2"))


@step(2500)
def start_s2():
    check("split: the cell switched to S2", shown_in_cell("PageS2"), page_view("PageS2"))
    old = STATE.pop("s1")
    try:
        fate = "kept, shown %s" % old.isVisible()
    except RuntimeError:
        fate = "deleted"
    note("INFO split: S1's page widget after the switch: %s; S1's widget now %s"
         % (fate, page_view("PageS1")))
    nothing("split: S1's tool ended with the switch", DOC_S)
    start_tool("PageS2", DOC_S)


@step(1000)
def pick_s2():
    click("PageS2", circle_point("PageS2"))


@step(1500)
def judge_s2():
    preview("split: the tool on S2 takes S2's circle", DOC_S, "ViewPageS2")
    sel = picked()
    check("split: S2's circle stays in the selection",
          len(sel) == 1 and sel[0][1] == "ViewPageS2" and len(sel[0][2]) == 1, sel)
    show_in_cell("PageS2", "PageS1")


@step(2500)
def back_s1():
    check("split: the cell back on S1", shown_in_cell("PageS1"), page_view("PageS1"))
    nothing("split: back on S1, S2's tool ended", DOC_S)
    start_tool("PageS1", DOC_S)


@step(1000)
def pick_s1_back():
    click("PageS1", circle_point("PageS1"))


@step(1500)
def again_s2():
    preview("split: back on S1, its tool takes S1's circle", DOC_S, "ViewPageS1")
    show_in_cell("PageS1", "PageS2")


@step(2500)
def start_s2_again():
    check("split: the cell on S2 again", shown_in_cell("PageS2"), page_view("PageS2"))
    nothing("split: on S2 again, S1's tool ended", DOC_S)
    start_tool("PageS2", DOC_S)


@step(1000)
def pick_s2_again():
    click("PageS2", circle_point("PageS2"))


@step(1500)
def judge_s2_again():
    preview("split: on S2 again, its tool takes S2's circle", DOC_S, "ViewPageS2")
    esc("PageS2")


@step(1500)
def make_a():
    nothing("split: Esc on S2", DOC_S)
    FreeCAD.closeDocument(DOC_S)
    # each page in a tab of its own
    OPEN_VIEW.SetString("DocViewTarget", "Tab")
    make_doc(DOC_A, ["PageA1", "PageA2"])


@step(5000)
def start_a1():
    ok = check("both pages have their widgets, each in a window",
               mdi_of("PageA1") is not None and mdi_of("PageA2") is not None
               and mdi_of("PageA1") is not mdi_of("PageA2"),
               (page_view("PageA1"), page_view("PageA2")))
    if not ok:
        raise RuntimeError("no page widgets")
    frame("PageA1")
    frame("PageA2")
    FreeCAD.getDocument(DOC_A).clearUndos()
    check("page A1 brought to the front", activate("PageA1"))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(1000)
def pick_a1():
    click("PageA1", circle_point("PageA1"))


@step(1500)
def switch_to_a2():
    preview("A1's circle picked", DOC_A, "ViewPageA1")
    check("page A2 brought to the front", activate("PageA2"))


@step(1500)
def start_a2():
    # hidden in a tabbed area, shown beside A2 in windows: either way not
    # the active window any more
    note("INFO A2 in front: A1 shown %s" % page_view("PageA1").isVisible())
    nothing("A2 in front: A1's tool ended", DOC_A)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(1000)
def pick_a2():
    click("PageA2", circle_point("PageA2"))


@step(1500)
def judge_a2():
    preview("the tool on A2 takes A2's circle", DOC_A, "ViewPageA2")
    sel = picked()
    check("A2's circle stays in the selection",
          len(sel) == 1 and sel[0][1] == "ViewPageA2" and len(sel[0][2]) == 1, sel)
    STATE["clicked"] = elsewhere()


@step(1500)
def judge_elsewhere():
    clicked = STATE.pop("clicked")
    check("the tree, the property view and the task panel clicked", len(clicked) == 3,
          clicked)
    check("clicked elsewhere: A2 still the active window", active_page() == "PageA2",
          active_page())
    preview("clicked elsewhere: A2's tool still on", DOC_A, "ViewPageA2")
    key("PageA2", QtCore.Qt.Key_M)


@step(1200)
def judge_elsewhere_m():
    preview("clicked elsewhere, then M: the tool takes its key", DOC_A, "ViewPageA2",
            "Radius")
    esc("PageA2")


@step(1500)
def judge_esc():
    nothing("Esc on A2", DOC_A)
    click("PageA2", circle_point("PageA2"))


@step(1500)
def start_a1_again():
    nothing("Esc ended A2's tool: a click picks nothing", DOC_A)
    FreeCADGui.Selection.clearSelection()
    check("page A1 in front again", activate("PageA1"))
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(1500)
def pick_a1_again():
    click("PageA1", circle_point("PageA1"))


@step(1500)
def close_a():
    preview("A1's circle picked again", DOC_A, "ViewPageA1")
    FreeCAD.closeDocument(DOC_A)
    check("document A closed with its tool running", DOC_A not in FreeCAD.listDocuments())


@step(1500)
def make_b():
    make_doc(DOC_B, ["PageB"])


@step(5000)
def judge_b_pick():
    if not check("page B has its widget", page_view("PageB") is not None):
        raise RuntimeError("no page B")
    frame("PageB")
    FreeCAD.getDocument(DOC_B).clearUndos()
    activate("PageB")
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC_B, "ViewPageB", "Edge0")
    sel = picked()
    check("in document B a pick is kept", sel == [(DOC_B, "ViewPageB", ("Edge0",))], sel)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(1000)
def pick_b():
    click("PageB", circle_point("PageB"))


@step(1500)
def judge_b():
    preview("the tool on B takes B's circle", DOC_B, "ViewPageB")
    esc("PageB")


@step(1500)
def judge_b_esc():
    nothing("Esc on B", DOC_B)
    FreeCAD.closeDocument(DOC_B)
    # the page in a cell of a split view, beside its document's 3D view
    OPEN_VIEW.SetString("DocViewTarget", "Split")
    make_doc(DOC_C, ["PageC"])


def area_of(page):
    """the split view the page is shown in, if it is in one"""
    v = page_view(page)
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        try:
            if w.metaObject().className() == "Gui::ViewArea" and v is not None \
                    and w.isAncestorOf(v):
                return w
        except RuntimeError:
            continue
    return None


def in_area(page):
    return area_of(page) is not None


@step(5000)
def start_c():
    if not check("page C has its widget, in a split view", page_view("PageC") is not None
                 and in_area("PageC"), page_view("PageC")):
        raise RuntimeError("no page C in a split view")
    frame("PageC")
    FreeCAD.getDocument(DOC_C).clearUndos()
    activate("PageC")
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(1000)
def pick_c():
    click("PageC", circle_point("PageC"))


@step(1500)
def c_own_cell():
    preview("the tool on C, in a split view", DOC_C, "ViewPageC")
    # its own cell made the active one again, the keyboard into it, a click
    # in the tree beside it
    activate("PageC")
    page_view("PageC").setFocus()
    mdi_of("PageC").setFocus()
    STATE["clicked"] = elsewhere()


@step(1500)
def judge_c_own_cell():
    check("C's cell again, the tree: C still the active window", active_page() == "PageC",
          (active_page(), STATE.pop("clicked")))
    preview("C's cell again, the tree: its tool still on", DOC_C, "ViewPageC")
    # the keyboard put into the 3D cell beside it as Qt puts it back when a
    # window becomes the active one: the main window's last focus, restored
    # with ActiveWindowFocusReason (722) -- the system's move, not the user's
    target = cell_3d_target()
    STATE["focus_3d"] = (False, None)
    if target is not None:
        target.setFocus(QtCore.Qt.ActiveWindowFocusReason)
        now = QtWidgets.QApplication.focusWidget()
        cell = cell_3d()
        STATE["focus_3d"] = (now is not None and cell is not None
                             and (now is cell or cell.isAncestorOf(now)),
                             now.metaObject().className() if now is not None else None)


def cell_3d():
    """C's 3D cell: the document's 3D view beside the page in the split view"""
    area = area_of("PageC")
    v3d = [w for w in area.findChildren(QtWidgets.QWidget)
           if w.metaObject().className() == "Gui::View3DInventor" and w.isVisible()]
    return v3d[0] if v3d else None


def cell_3d_target():
    """the widget at the centre of C's 3D cell, the one a click lands on"""
    target = cell_3d()
    if target is None:
        return None
    p = target.rect().center()
    while True:
        child = target.childAt(p)
        if child is None:
            break
        p = child.mapFrom(target, p)
        target = child
    return target


@step(1500)
def judge_c_activation_focus():
    inside, holder = STATE.pop("focus_3d")
    if check("the keyboard put into C's 3D cell as a window's activation puts it",
             inside, holder):
        preview("the keyboard into the 3D cell by a window's activation: C's tool still on",
                DOC_C, "ViewPageC")
    # the user goes into the 3D cell beside it: a click in it
    target = cell_3d_target()
    STATE["v3d"] = target is not None
    if target is not None:
        p = target.rect().center()
        for kind, bs in ((QtCore.QEvent.MouseButtonPress, L),
                         (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton)):
            QtWidgets.QApplication.sendEvent(target, QtGui.QMouseEvent(
                kind, QtCore.QPointF(p), QtCore.QPointF(target.mapToGlobal(p)), L, bs,
                QtCore.Qt.NoModifier))


@step(1500)
def judge_c_3d():
    if check("the split view's 3D cell clicked", STATE.pop("v3d")):
        nothing("a click in the 3D cell, another view: C's tool ended", DOC_C)
    FreeCAD.closeDocument(DOC_C)


def finish():
    GEN.SetBool("PageRendererVg", HAD)
    if HAD_TARGET:
        OPEN_VIEW.SetString("DocViewTarget", HAD_TARGET)
    else:
        OPEN_VIEW.RemString("DocViewTarget")
    for name in (DOC_S, DOC_A, DOC_B, DOC_C, DOC_D):
        try:
            FreeCAD.closeDocument(name)
        except Exception:
            pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
