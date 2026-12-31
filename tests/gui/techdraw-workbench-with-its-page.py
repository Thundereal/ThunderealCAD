# SPDX-License-Identifier: LGPL-2.1-or-later
"""The workbench goes with the active view: TechDraw's with a drawing page (1477).

docs/ViewPlacement.md, "The workbench of a view". Claims:
  - a page active: TechDraw; a 3D view or a spreadsheet active: the workbench last used
    outside a page, side by side in one tab, in tabs and in windows of their own alike;
  - from page to page nothing changes; the same goes back with a page closed, its object
    deleted, its document closed;
  - another workbench picked by hand stays on the pages, and is not what comes back;
  - TechDraw active before: it stays, either way;
  - the focus Qt gives back to a view, as a window comes forward, changes nothing until the
    user works in that view;
  - nothing changes while a sketch is edited, a task panel is open or a tool runs, not even
    for the tool that brings the page forward itself; once over, by the view active then,
    in one change;
  - the 3D view beside a page has the page's tools that work on the model in a small tool
    bar, whichever the workbench; not without a page there, nor during an edit;
  - with several pages in the document, the one on show beside the 3D view is the one a
    tool run there works on; with two on show it waits for one to be clicked;
  - all of it with two documents open, a page of one and the 3D view of the other;
  - "Remember active workbench by tab": a page and the 3D view each have what was left there;
  - an edit begun by a double click in the tree with a page in front, as a tab, beside the
    model and in a window of its own, the sketch in the page's document or another: one
    change to its workbench and one back, no tab but the sketch's;
  - with the setting off, or TechDraw's workbench switched off, nothing happens, nor where it
    is switched off with the page in front;
  - the workbench the program starts with next is the user's, not the page's.
The time the change takes is noted.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PREF = "User parameter:BaseApp/Preferences/"
VIEW = FreeCAD.ParamGet(PREF + "View")
OPEN_VIEW = FreeCAD.ParamGet(PREF + "View/OpenView")
GENERAL = FreeCAD.ParamGet(PREF + "Mod/TechDraw/General")
BENCHES = FreeCAD.ParamGet(PREF + "Workbenches")
PART, DRAW, DRAFT = "PartWorkbench", "TechDrawWorkbench", "DraftWorkbench"
MW = FreeCADGui.getMainWindow()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.01)


def bench():
    return FreeCADGui.activeWorkbench().name()


def is_(name, want):
    return check(name, bench() == want, bench())


def make(name, pages=("P1",), target="Tab"):
    OPEN_VIEW.SetString("DocViewTarget", target)
    doc = FreeCAD.newDocument(name)
    doc.addObject("Part::Feature", "Box").Shape = Part.makeBox(10, 10, 10)
    for p in pages:
        page = doc.addObject("TechDraw::DrawPage", p)
        template = doc.addObject("TechDraw::DrawSVGTemplate", p + "T")
        template.Template = os.path.join(
            FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
        page.Template = template
    doc.recompute()
    settle()
    return doc


def views(doc, kind):
    return FreeCADGui.getDocument(doc.Name).mdiViewsOfType(kind)


def page_view(doc, page):
    for view in views(doc, "TechDrawGui::MDIViewPage"):
        if view.getPage().Name == page:
            return view
    return None


def front(doc, page=None):
    """The page's tab, or the 3D view's, brought to the front"""
    view = page_view(doc, page) if page else views(doc, "Gui::View3DInventor")[0]
    MW.setActiveWindow(view)
    settle()


def show(doc, page):
    doc.getObject(page).ViewObject.show()
    settle(1.0)


def split(name, pages=("P1",), shown=None):
    """A document with its pages beside its 3D view, in one tab"""
    doc = make(name, pages, "Split")
    front(doc)
    FreeCADGui.activateWorkbench(PART)
    settle()
    for page in shown or pages:
        show(doc, page)
    return doc


def bar():
    """The commands of the small tool bar, None while it is not on show"""
    for tool_bar in MW.findChildren(QtWidgets.QToolBar):
        if tool_bar.objectName() == "Drawing Page Tools" and tool_bar.isVisible():
            return [a.objectName() or a.text() for a in tool_bar.actions() if not a.isSeparator()]
    return None


class Changes:
    """The workbenches activated while it is there"""

    def __enter__(self):
        self.names = []
        MW.workbenchActivated.connect(self.names.append)
        return self

    def __exit__(self, *_):
        MW.workbenchActivated.disconnect(self.names.append)


def page_widget():
    """What the keys of a page on show go to"""
    for w in MW.findChildren(QtWidgets.QGraphicsView):
        if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible():
            return w
    return None


def status():
    """What the status bar says: the program's own label of it"""
    return " | ".join(label.text() for label in MW.statusBar().findChildren(QtWidgets.QLabel)
                      if label.text())


def click(widget):
    """A press and a release, and the focus as a real press gives it"""
    takes = widget
    while takes.focusPolicy() == QtCore.Qt.NoFocus and takes.parentWidget():
        takes = takes.parentWidget()
    at = QtCore.QPoint(widget.width() // 2, widget.height() // 2)
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
    for kind, buttons in ((QtCore.QEvent.MouseButtonPress, left),
                          (QtCore.QEvent.MouseButtonRelease, none)):
        QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(
            kind, QtCore.QPointF(at), QtCore.QPointF(widget.mapToGlobal(at)), left, buttons,
            QtCore.Qt.NoModifier))
        takes.setFocus(QtCore.Qt.MouseFocusReason)
    settle()


def view_3d_widget():
    """What a click into the 3D view lands on"""
    for w in MW.findChildren(QtWidgets.QWidget):
        try:
            if w.metaObject().className() == "Gui::View3DInventor" and w.isVisible():
                centre = QtCore.QPoint(w.width() // 2, w.height() // 2)
                return w.childAt(centre) or w
        except RuntimeError:
            continue
    return None


class Panel:
    def __init__(self):
        self.form = QtWidgets.QLabel("half filled")

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Close

    def reject(self):
        FreeCADGui.Control.closeDialog()
        return True


def tabs():
    doc = make("Tabs", ("P1", "P2"))
    FreeCADGui.activateWorkbench(PART)
    settle()
    show(doc, "P1")
    is_("a page's tab opened: TechDraw", DRAW)
    front(doc)
    is_("the 3D view's tab: the workbench before", PART)
    front(doc, "P1")
    is_("the page's tab again: TechDraw", DRAW)
    show(doc, "P2")
    is_("a second page: TechDraw still", DRAW)
    front(doc)
    is_("the 3D view after two pages: the one before the first", PART)

    front(doc, "P1")
    FreeCADGui.activateWorkbench(DRAFT)
    settle()
    is_("another one picked by hand on a page stays", DRAFT)
    front(doc, "P2")
    is_("... on the next page as well", DRAFT)
    front(doc)
    is_("... and the 3D view has the one from before the pages", PART)
    front(doc, "P1")
    is_("... the page has TechDraw again", DRAW)

    MW.findChild(QtWidgets.QMdiArea).activeSubWindow().close()
    settle(1.0)
    front(doc)
    is_("the page's tab closed, the 3D view in front: the one before", PART)
    front(doc, "P2")
    doc.removeObject("P2")
    settle(1.0)
    front(doc)
    is_("a page in front deleted: the one before", PART)
    FreeCAD.closeDocument(doc.Name)
    settle()

    doc = make("Closed")
    show(doc, "P1")
    is_("a page in front in another document", DRAW)
    FreeCAD.closeDocument(doc.Name)
    settle(1.0)
    is_("its document closed, no tab left: the one before", PART)

    doc = make("Already")
    FreeCADGui.activateWorkbench(DRAW)
    settle()
    show(doc, "P1")
    is_("TechDraw active before: on the page", DRAW)
    front(doc)
    is_("... and after it", DRAW)
    FreeCAD.closeDocument(doc.Name)
    FreeCADGui.activateWorkbench(PART)
    settle()


def side_by_side():
    doc = split("Split")
    is_("a page beside the 3D view in one tab: TechDraw", DRAW)
    check("... no small tool bar on the page", bar() is None, bar())
    target = view_3d_widget()
    if check("the 3D view is beside it", target is not None):
        with Changes() as changes:
            click(target)
        is_("the 3D cell clicked: the one before", PART)
        check("... in one change", len(changes.names) == 1, changes.names)
        check("... with the page's tools in a small tool bar", bar() and len(bar()) == 5, bar())
    front(doc, "P1")
    is_("the page's cell again: TechDraw", DRAW)

    sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
    sheet.ViewObject.doubleClicked()
    settle(1.0)
    is_("a spreadsheet active: the one before", PART)
    show(doc, "P1")  # the sheet has taken its cell
    is_("... and the page once more", DRAW)
    front(doc)
    FreeCADGui.activateWorkbench(DRAFT)
    settle()
    check("the small tool bar in another workbench", bar() and len(bar()) == 5, bar())
    front(doc, "P1")
    front(doc)
    is_("what comes back is the one last used outside a page", DRAFT)
    FreeCADGui.activateWorkbench(PART)
    settle()

    # The page gone from the tab
    doc.removeObject("P1")
    settle(1.0)
    is_("the page beside deleted: still the user's", PART)
    check("... and no small tool bar any more", bar() is None, bar())
    FreeCAD.closeDocument(doc.Name)
    settle()


def focus_back(widget):
    """The focus as Qt gives it with a window that comes forward"""
    while widget.focusPolicy() == QtCore.Qt.NoFocus and widget.parentWidget():
        widget = widget.parentWidget()
    if widget.hasFocus():
        widget.clearFocus()
    widget.setFocus(QtCore.Qt.ActiveWindowFocusReason)
    settle()


TOPS = []


def page_window_widget():
    """What draws the page, in a window of its own"""
    for top in QtWidgets.QApplication.topLevelWidgets():
        if top is MW or not top.isVisible():
            continue
        for w in top.findChildren(QtWidgets.QGraphicsView):
            if w.metaObject().className() == "TechDrawGui::QGVPage":
                TOPS[:] = [top]  # PySide takes the page's widget with its window's wrapper
                return w
    return None


def windows():
    doc = make("Window", target="Floating")
    front(doc)
    FreeCADGui.activateWorkbench(PART)
    settle()
    show(doc, "P1")
    is_("a page in a window of its own: TechDraw", DRAW)
    front(doc)
    is_("the main window's 3D view: the one before", PART)
    check("... no small tool bar, the page is not beside it", bar() is None, bar())
    front(doc, "P1")
    is_("the page's window again: TechDraw", DRAW)
    # As the focus comes back with another program or a dialog left
    MW.activateWindow()
    settle()
    focus_back(view_3d_widget())
    is_("the focus given back beside the page's window changes nothing", DRAW)
    front(doc, "P1")
    is_("... nor does the page's own", DRAW)
    FreeCADGui.activateWorkbench(PART)
    settle()
    focus_back(view_3d_widget())
    is_("another workbench chosen on the page: the focus given back keeps it", PART)
    sheet = page_window_widget()
    if check("the page's window has its drawing", sheet is not None):
        sheet.window().activateWindow()
        settle()
        focus_back(sheet)
        is_("... and the page's own as well", PART)
    front(doc)
    front(doc, "P1")
    is_("left and come back to: TechDraw", DRAW)
    doc.P1.ViewObject.hide()
    settle(0.5)
    if QtWidgets.QApplication.activeWindow() is not MW:
        # as a window manager does: a bare test display has none, and no window is active
        MW.activateWindow()
    settle(1.0)
    is_("the page's window hidden: the one before", PART)
    show(doc, "P1")
    front(doc, "P1")
    is_("shown again: TechDraw", DRAW)
    FreeCAD.closeDocument(doc.Name)
    settle(1.0)
    is_("the page's window closed: the one before", PART)


def given_back():
    doc = split("GivenBack")
    is_("on the page", DRAW)
    target = view_3d_widget()
    if not check("the 3D view is beside it", target is not None):
        return
    while target.focusPolicy() == QtCore.Qt.NoFocus and target.parentWidget():
        target = target.parentWidget()
    target.setFocus(QtCore.Qt.ActiveWindowFocusReason)
    settle()
    active = MW.getActiveWindow()
    check("the 3D view is active by the focus given back", not hasattr(active, "getPage"),
          type(active).__name__)
    is_("the focus Qt gives back changes nothing", DRAW)
    click(view_3d_widget())
    is_("... a click into the view does", PART)
    FreeCAD.closeDocument(doc.Name)
    settle()


def not_during():
    doc = split("Busy")
    doc.addObject("Sketcher::SketchObject", "Sketch")
    doc.recompute()
    front(doc)
    is_("the 3D view, before an edit", PART)
    FreeCADGui.Control.showDialog(Panel())
    settle()
    front(doc, "P1")
    is_("a page active with a task panel open: nothing is changed", PART)
    FreeCADGui.Control.closeDialog()
    settle(1.0)
    is_("... the panel closed: TechDraw", DRAW)
    FreeCADGui.Control.showDialog(Panel())
    settle()
    front(doc)
    is_("the page left with a panel open: nothing is changed", DRAW)
    front(doc, "P1")
    FreeCADGui.Control.closeDialog()
    settle(1.0)
    is_("... back on the page before it closed: TechDraw still", DRAW)
    front(doc)
    is_("... and the 3D view has the one before", PART)

    FreeCADGui.getDocument(doc.Name).setEdit("Sketch")
    settle(1.5)
    editing = bench()
    check("no small tool bar while a sketch is edited", bar() is None, bar())
    front(doc, "P1")
    is_("a page active while a sketch is edited: nothing is changed", editing)
    front(doc)
    with Changes() as changes:
        FreeCADGui.getDocument(doc.Name).resetEdit()
        settle(1.5)
    is_("... the edit over with the 3D view active: as before it", PART)
    check("... in one change", len(changes.names) == 1, changes.names)
    check("... the small tool bar is back", bar() is not None)

    FreeCADGui.getDocument(doc.Name).setEdit("Sketch")
    settle(1.5)
    front(doc, "P1")
    FreeCADGui.getDocument(doc.Name).resetEdit()
    settle(1.5)
    is_("... over with the page active: TechDraw", DRAW)
    front(doc)
    is_("... and the 3D view has the one from before the edit", PART)
    FreeCAD.closeDocument(doc.Name)
    settle()


def double_click_in_the_tree(label):
    tree = next(t for t in MW.findChildren(QtWidgets.QTreeWidget)
                if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible())
    item = tree.findItems(label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)[0]
    tree.scrollToItem(item)
    settle(0.2)
    port, at = tree.viewport(), tree.visualItemRect(item).center()
    left, none, kinds = QtCore.Qt.LeftButton, QtCore.Qt.NoButton, QtCore.QEvent
    # A busy machine may take longer between the two presses than its own limit for a
    # double click, and the program then takes the first for a click: longer for this one,
    # and over before this returns
    limit = QtWidgets.QApplication.doubleClickInterval()
    QtWidgets.QApplication.setDoubleClickInterval(2000)
    for kind, held, after in ((kinds.MouseButtonPress, left, 0.07),
                              (kinds.MouseButtonRelease, none, 0.2),
                              (kinds.MouseButtonDblClick, left, 0.07),
                              (kinds.MouseButtonRelease, none, 2)):
        QtWidgets.QApplication.sendEvent(port, QtGui.QMouseEvent(
            kind, QtCore.QPointF(at), QtCore.QPointF(port.mapToGlobal(at)), left, held,
            QtCore.Qt.NoModifier))
        settle(after)
    QtWidgets.QApplication.setDoubleClickInterval(limit)


def one_edit(target, another, setting):
    where = "%s, a sketch of %s document%s: " % (
        target, "another" if another else "the page's", "" if setting else ", the setting off")
    if not setting:
        GENERAL.SetBool("PageActivatesWorkbench", False)
    tabs_seen = []
    area = MW.findChild(QtWidgets.QMdiArea)

    def seen(sub):
        tabs_seen.append(sub.windowTitle() if sub else None)

    try:
        holder = make("Holder", (), "Tab") if another else None
        doc = make("Paged", ("P1",), target)
        front(doc)
        FreeCADGui.activateWorkbench(PART)
        home = holder or doc
        sketch = home.addObject("Sketcher::SketchObject", "Lines")
        sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(5, 5, 0)))
        home.recompute()
        show(doc, "P1")
        front(doc, "P1")
        settle(1.0)
        is_(where + "on the page", DRAW if setting else PART)
        area.subWindowActivated.connect(seen)
        with Changes() as begun:
            double_click_in_the_tree("Lines")
        gdoc = FreeCADGui.getDocument(home.Name)
        check(where + "the edit begins in one change",
              gdoc.getInEdit() is not None and begun.names == ["SketcherWorkbench"], begun.names)
        # as the user works in it
        click(gdoc.activeView().graphicsView().viewport())
        with Changes() as ended:
            gdoc.resetEdit()
            settle(1.5)
        check(where + "... and ends in one", ended.names == [PART], ended.names)
        area.subWindowActivated.disconnect(seen)
        check(where + "... no tab but the sketch's", FreeCAD.ActiveDocument.Name == home.Name
              and all(t and t.startswith(home.Label) for t in tabs_seen), tabs_seen)
        for each in (doc, holder):
            if each:
                FreeCAD.closeDocument(each.Name)
        settle(1.0)
    finally:
        GENERAL.RemBool("PageActivatesWorkbench")


def edits():
    for setting in (True, False):
        for target in ("Tab", "Split", "Floating"):
            for another in (False, True):
                one_edit(target, another, setting)


def tree_pressed_long_ago():
    """A press in the tree is waited for as long as a second may follow, and no longer"""
    doc = make("Pressed")
    front(doc)
    FreeCADGui.activateWorkbench(PART)
    show(doc, "P1")
    front(doc)
    is_("the 3D view, a page in another tab", PART)
    tree = next(t for t in MW.findChildren(QtWidgets.QTreeWidget)
                if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible())
    item = tree.findItems("Box", QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)[0]
    tree.scrollToItem(item)
    settle(0.2)
    port, at = tree.viewport(), tree.visualItemRect(item).center()
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
    for kind, held in ((QtCore.QEvent.MouseButtonPress, left),
                       (QtCore.QEvent.MouseButtonRelease, none)):
        QtWidgets.QApplication.sendEvent(port, QtGui.QMouseEvent(
            kind, QtCore.QPointF(at), QtCore.QPointF(port.mapToGlobal(at)), left, held,
            QtCore.Qt.NoModifier))
    settle(QtWidgets.QApplication.doubleClickInterval() / 1000 + 0.3)
    began = time.monotonic()
    MW.setActiveWindow(page_view(doc, "P1"))
    while bench() != DRAW and time.monotonic() < began + 2:
        QtCore.QCoreApplication.processEvents()
    took = round((time.monotonic() - began) * 1000)
    check("a press in the tree a while ago: the page chosen now is followed at once",
          bench() == DRAW and took < QtWidgets.QApplication.doubleClickInterval(), took)
    FreeCAD.closeDocument(doc.Name)
    settle()


def switched_off_on_the_page():
    for target in ("Tab", "Split", "Floating"):
        where = target + ", the setting switched off with the page in front: "
        FreeCADGui.activateWorkbench(PART)
        doc = make("Switched", target=target)
        front(doc)
        FreeCADGui.activateWorkbench(PART)
        settle()
        show(doc, "P1")
        front(doc, "P1")
        is_(where + "TechDraw before", DRAW)
        GENERAL.SetBool("PageActivatesWorkbench", False)
        try:
            settle(1.0)
            is_(where + "the workbench stays", DRAW)
            front(doc)
            is_(where + "... and nothing brings the other back", DRAW)
            check(where + "... no small tool bar", bar() is None, bar())
            FreeCADGui.activateWorkbench(PART)
            settle()
            front(doc, "P1")
            is_(where + "... nor is TechDraw brought again", PART)
            FreeCAD.closeDocument(doc.Name)
            settle(1.0)
        finally:
            GENERAL.RemBool("PageActivatesWorkbench")
        for how in ("the page deleted", "its document closed, another open"):
            stay = make("Stays", ())
            front(stay)
            FreeCADGui.activateWorkbench(PART)
            doc = make("Closed", target=target)
            front(doc)
            show(doc, "P1")
            front(doc, "P1")
            on_page = bench()
            GENERAL.SetBool("PageActivatesWorkbench", False)
            try:
                settle(0.5)
                if how == "the page deleted":
                    doc.removeObject("P1")
                    settle(1.5)
                else:
                    FreeCAD.closeDocument(doc.Name)
                    settle(1.5)
                check(where + how + ": the workbench stays", on_page == DRAW and bench() == DRAW,
                      (on_page, bench()))
            finally:
                GENERAL.RemBool("PageActivatesWorkbench")
            for name in list(FreeCAD.listDocuments()):
                FreeCAD.closeDocument(name)
            settle(1.0)


def tool_that_runs():
    doc = split("Tool")
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    doc.P1.addView(view)
    view.Source = [doc.Box]
    view.Direction = (0, 0, 1)
    doc.recompute()
    settle(1.0)
    front(doc)
    is_("the 3D view, before a tool", PART)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Box", "Edge1")
    with Changes() as changes:
        FreeCADGui.runCommand("TechDraw_Dimension")
        settle(1.0)
        check("Dimension brings its page forward", hasattr(MW.getActiveWindow(), "getPage"))
        check("... and changes nothing while it runs", not changes.names, changes.names)
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(page_widget(), QtGui.QKeyEvent(
                kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
        settle(1.0)
        check("... over: TechDraw, in one change", changes.names == [DRAW], str(changes.names))
    FreeCAD.closeDocument(doc.Name)
    settle()


def edit_ends_under_a_tool():
    doc = split("Tool")
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    doc.P1.addView(view)
    view.Source = [doc.Box]
    view.Direction = (0, 0, 1)
    doc.recompute()
    settle(1.0)
    other = make("Other", ())
    sketch = other.addObject("Sketcher::SketchObject", "Lines")
    sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(5, 5, 0)))
    other.recompute()
    front(other)
    FreeCADGui.activateWorkbench(PART)
    settle()
    FreeCADGui.getDocument(other.Name).setEdit(sketch)
    settle(1.5)
    front(doc)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Box", "Edge1")
    with Changes() as changes:
        FreeCADGui.runCommand("TechDraw_Dimension")
        settle(1.0)
        check("Dimension runs on its page, a sketch of another document in edit",
              hasattr(MW.getActiveWindow(), "getPage") and not changes.names, changes.names)
        FreeCADGui.getDocument(other.Name).resetEdit()
        settle(1.0)
        check("... the edit over under the tool: the workbench from before it, not the page's",
              changes.names == [PART], changes.names)
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(page_widget(), QtGui.QKeyEvent(
                kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
        settle(1.0)
        check("... the tool over: TechDraw", changes.names == [PART, DRAW], changes.names)
    for each in (doc, other):
        FreeCAD.closeDocument(each.Name)
    settle()


def two_documents():
    pages = make("Drawing")
    model = make("Model")
    model.addObject("Sketcher::SketchObject", "Sketch")
    model.recompute()
    front(model)
    FreeCADGui.activateWorkbench(PART)
    settle()
    show(pages, "P1")
    is_("two documents: a page of one has TechDraw", DRAW)
    front(model)
    is_("... the 3D view of the other the one before", PART)
    check("... with no small tool bar, no page is beside it", bar() is None, bar())
    FreeCADGui.Control.showDialog(Panel())
    settle()
    front(pages, "P1")
    is_("a panel opened with the model: the other document's page changes nothing", PART)
    FreeCADGui.Control.closeDialog()
    settle(1.0)
    is_("... until it is closed", DRAW)
    front(model)
    FreeCADGui.getDocument(model.Name).setEdit("Sketch")
    settle(1.5)
    editing = bench()
    front(pages, "P1")
    is_("a sketch of the model edited: nor does it then", editing)
    with Changes() as changes:
        front(model)
        FreeCADGui.getDocument(model.Name).resetEdit()
        settle(1.5)
    is_("... and after the edit the model has what it had", PART)
    check("... in one change", len(changes.names) == 1, changes.names)
    front(pages, "P1")
    is_("... the page TechDraw again", DRAW)
    FreeCAD.closeDocument(pages.Name)
    FreeCAD.closeDocument(model.Name)
    settle()
    FreeCADGui.activateWorkbench(PART)


def which_page():
    doc = split("Which", ("P1", "P2", "P3"), ("P2",))
    front(doc)

    def insert():
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, "Box")
        FreeCADGui.runCommand("TechDraw_View")
        settle(1.0)
        FreeCADGui.Control.closeDialog()
        settle(0.5)
        return [len(doc.getObject(p).Views) for p in ("P1", "P2", "P3")]

    counts = insert()
    check("a view goes onto the page on show beside, of three", counts == [0, 1, 0], counts)
    OPEN_VIEW.SetString("DocViewTarget", "NewSplit")  # or it takes the other's cell
    show(doc, "P3")
    front(doc)
    counts = insert()
    check("two on show: the tool waits for one", counts == [0, 1, 0], counts)
    check("... and says so", "click a drawing page" in status(), status())
    front(doc, "P3")
    settle(1.0)
    FreeCADGui.Control.closeDialog()
    settle(0.5)
    counts = [len(doc.getObject(p).Views) for p in ("P1", "P2", "P3")]
    check("... the page made active is it", counts == [0, 1, 1], counts)
    is_("... and has TechDraw", DRAW)
    FreeCAD.closeDocument(doc.Name)
    settle()


def settings():
    VIEW.SetBool("SaveWBbyTab", True)
    try:
        doc = make("ByTab")
        front(doc)
        FreeCADGui.activateWorkbench(PART)
        settle()
        show(doc, "P1")
        is_("by tab: a page's first time is TechDraw", DRAW)
        FreeCADGui.activateWorkbench(DRAFT)
        settle()
        front(doc)
        is_("by tab: the 3D view has its own", PART)
        front(doc, "P1")
        is_("by tab: the page has what was left there", DRAFT)
        FreeCAD.closeDocument(doc.Name)
        settle(1.0)
    finally:
        VIEW.RemBool("SaveWBbyTab")
    FreeCADGui.activateWorkbench(PART)
    settle()

    GENERAL.SetBool("PageActivatesWorkbench", False)
    try:
        doc = split("Off")
        is_("the setting off: a page changes nothing", PART)
        front(doc)
        check("... and there is no small tool bar", bar() is None, bar())
        FreeCAD.closeDocument(doc.Name)
        settle(1.0)
    finally:
        GENERAL.RemBool("PageActivatesWorkbench")

    had = BENCHES.GetString("Disabled", "")
    BENCHES.SetString("Disabled", ",".join(filter(None, [had, DRAW])))
    try:
        doc = make("NoBench")
        show(doc, "P1")
        is_("TechDraw's workbench switched off: a page changes nothing", PART)
        FreeCAD.closeDocument(doc.Name)
        settle(1.0)
    finally:
        BENCHES.SetString("Disabled", had)


def last_module():
    general = FreeCAD.ParamGet(PREF + "General")
    doc = make("Last")
    front(doc)
    FreeCADGui.activateWorkbench(DRAFT)
    FreeCADGui.activateWorkbench(PART)
    settle()
    show(doc, "P1")
    is_("a page in front once more", DRAW)
    check("... the last workbench used is the user's", general.GetString("LastModule") == PART,
          general.GetString("LastModule"))
    times = []
    for _ in range(5):
        front(doc)
        began = time.monotonic()
        MW.setActiveWindow(page_view(doc, "P1"))
        while bench() != DRAW and time.monotonic() - began < 5:
            QtCore.QCoreApplication.processEvents()
        times.append(round((time.monotonic() - began) * 1000))
    note("INFO the change takes, in ms: %s" % times)
    check("the change takes less than half a second", max(times) < 500, times)
    FreeCAD.closeDocument(doc.Name)
    settle()


def run():
    had = OPEN_VIEW.GetString("DocViewTarget", "")
    try:
        began = time.monotonic()
        FreeCADGui.activateWorkbench(DRAW)
        note("INFO TechDraw's workbench the first time: %d ms"
             % round((time.monotonic() - began) * 1000))
        for name in (DRAFT, PART):
            FreeCADGui.activateWorkbench(name)
        settle()
        for part in (tabs, side_by_side, windows, given_back, not_during, edits,
                     tree_pressed_long_ago, switched_off_on_the_page, tool_that_runs,
                     edit_ends_under_a_tool,
                     two_documents, which_page, settings, last_module):
            part()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        OPEN_VIEW.SetString("DocViewTarget", had)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, MW.close)


QtCore.QTimer.singleShot(3000, run)
