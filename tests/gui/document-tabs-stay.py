# SPDX-License-Identifier: LGPL-2.1-or-later
"""Another document's tab does not come to the front by itself (register 1543).

A widget that has the keyboard and is hidden gives it to the next one Tab would come to in
the whole window, and the MDI area takes the sub window that one is in for the active one.
On macOS, where Tab passes over buttons and tabs, that was a view of another document, or
the Start page: with a click on the Tasks tab from the tree, or the tree's dock closed.
The row gives Qt the Mac's way with Tab on every system (QStyleHints).

Three documents are open, with a drawing page as one more tab the second time. For each:
  - an edit begun by the tree and by command, ended by OK and Cancel, the keyboard in a
    field of its panel;
  - from Model to Tasks and back, with the keyboard in the tree and in a field;
  - the dock that has the keyboard closed by its menu entry (its own button asks the real
    pointer which dock it is of, and gives the view the keyboard first), a field that has it
    disabled and hidden, Tab pressed in the panel;
  - a field hidden by its panel, which gives the keyboard to another one itself;
  - another tab chosen by the user, which comes to the front and stays.
No tab, no view and no document is activated on the way but the one asked for. The panel is
in the Combo View with the tree, and then in the 3D view.

And what is to go on as it was: a double click in the 3D view, which selects the whole object
and begins no edit; Tab pressed from one view to the other beside it; the active document
closed, where the next one comes to the front with the keyboard; a view in a window of its
own; no view at all.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
Qt = QtCore.Qt
BOX = QtWidgets.QDialogButtonBox
PREF = "User parameter:BaseApp/Preferences/"
VIEW = FreeCAD.ParamGet(PREF + "View")
MW = FreeCADGui.getMainWindow()
AREA = MW.findChild(QtWidgets.QMdiArea)
TABS = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def title(sub):
    return sub.windowTitle().replace("[*]", "").strip() if sub else ""


def in_front():
    """The tab, and the document that is active"""
    doc = FreeCAD.ActiveDocument
    return title(AREA.activeSubWindow()), doc.Name if doc else None


def view_of(doc):
    return FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")[0]


def bring(doc):
    MW.setActiveWindow(view_of(doc))
    settle(0.4)


def send(widget, at, double=False):
    """A click as the system gives it, by the window"""
    top = widget.window()
    place = top.mapFromGlobal(widget.mapToGlobal(at))
    act = QtTest.QTest.mouseDClick if double else QtTest.QTest.mouseClick
    act(top.windowHandle(), Qt.LeftButton, Qt.NoModifier, place)


def tree():
    return next(t for t in MW.findChildren(QtWidgets.QTreeWidget)
                if t.metaObject().className() == "Gui::TreeWidget")


def line_of(label):
    t = tree()
    if model_and_tasks():
        # a panel that has just gone gives back the tab from before it, late
        settle(0.3)
        model_and_tasks().setCurrentIndex(0)
    t.expandAll()
    settle(0.2)
    stop, before = time.monotonic() + 10, None
    while time.monotonic() < stop:
        item = t.findItems(label, Qt.MatchExactly | Qt.MatchRecursive)[0]
        t.scrollToItem(item)
        settle(0.2)
        # the tree may be filled still: where it was a moment ago
        at = t.visualItemRect(item).center()
        if at == before and t.itemAt(at) is item:
            break
        before = at
    return t, at


def in_tree(doc):
    t, at = line_of("Pad" + doc.Name)
    send(t.viewport(), at)
    settle(0.2)
    t.setFocus(Qt.MouseFocusReason)


def model_and_tasks():
    tabs = MW.findChild(QtWidgets.QTabWidget, "combiTab")
    return tabs if tabs and tabs.count() > 1 else None


def to_tab(index):
    bar = model_and_tasks().tabBar()
    send(bar, bar.tabRect(index).center())


def button(which):
    for box in MW.findChildren(BOX):
        found = box.button(which)
        if found and found.isVisible():
            return found
    return None


def in_field():
    field, stop = None, time.monotonic() + 10
    while field is None and time.monotonic() < stop:
        field = next((w for w in MW.findChildren(QtWidgets.QAbstractSpinBox, "lengthEdit")
                      if w.isVisible()), None)
        settle(0.1)
    if field is None:
        raise RuntimeError("the pad's panel is not there: in edit %s, in front %s, dialog %s" % (
            [n for n in FreeCAD.listDocuments() if FreeCADGui.getDocument(n).getInEdit()],
            in_front(), FreeCADGui.Control.activeDialog()))
    field.setFocus(Qt.MouseFocusReason)
    settle(0.2)
    return field


def edit(doc):
    FreeCADGui.getDocument(doc.Name).setEdit(doc.Pad)
    settle(0.8)
    return in_field()


def stays(name, doc, prepare, act, other=None):
    """`act` with the document's tab in front: nothing else comes there, or `other` alone"""
    for each in FreeCAD.listDocuments():
        FreeCADGui.getDocument(each).resetEdit()
    settle(0.3)
    bring(doc)
    if model_and_tasks():
        model_and_tasks().setCurrentIndex(0)
    ready = prepare(doc) if prepare else None
    settle(0.3)
    before = in_front()
    del TABS[:]
    act(ready) if prepare is edit else act()
    settle(1.0)
    now = in_front()
    # chosen by hand or not, a tab comes to the front as large as the one before
    small = [title(s) for s in AREA.subWindowList()
             if s is AREA.activeSubWindow() and not s.isMaximized()]
    if small:
        check("%s, %s: it is as large as the tab before" % (doc.Name, name), False, small)
    wanted = (title(next(s for s in AREA.subWindowList() if title(s).startswith(other.Name))),
              other.Name) if other else before
    check("%s, %s" % (doc.Name, name),
          now == wanted and all(t == wanted[0] for t in TABS) and before[1] == doc.Name,
          (before, TABS, now))


def begin_by_tree(doc):
    t, at = line_of("Pad" + doc.Name)
    send(t.viewport(), at, True)
    settle(0.8)
    in_field()


def ended(doc, begin, which):
    def act():
        begin(doc)
        send(button(which), button(which).rect().center())

    return act


def begin_by_command(doc):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Pad)
    FreeCADGui.runCommand("Std_Edit")
    settle(0.8)
    in_field()


def dock_of_tree():
    return next(d for d in MW.findChildren(QtWidgets.QDockWidget) if d.isAncestorOf(tree()))


def close_dock():
    dock_of_tree().toggleViewAction().trigger()


def given_by_the_panel(field):
    """The panel's own way: another field has the keyboard, then this one goes"""
    others = [w for name in ("changeMode", "directionCB", "sidesMode")
              for w in MW.findChildren(QtWidgets.QComboBox, name)
              if w.isVisible() and w.isEnabled()]
    other = others[0]
    field.hide()
    other.setFocus(Qt.OtherFocusReason)
    settle(0.3)
    check("a field hidden by its panel, the keyboard given to another: that one has it",
          QtWidgets.QApplication.focusWidget() is other, who())


def tab_key():
    for _ in range(12):
        QtTest.QTest.keyClick(MW.windowHandle(), Qt.Key_Tab)
        settle(0.03)


def make(name):
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Outline")
    corners = [V(0, 0, 0), V(20, 0, 0), V(20, 20, 0), V(0, 20, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10
    pad.Label = "Pad" + name
    doc.recompute()
    settle(0.3)
    return doc


def page_of(doc):
    VIEW.GetGroup("OpenView").SetString("DocViewTarget", "Tab")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    doc.recompute()
    page.ViewObject.show()
    settle(1.5)


def claims(docs, where, of=None):
    for doc in of or docs:
        other = docs[(docs.index(doc) + 1) % len(docs)]
        for begin, how in ((begin_by_tree, "the tree"), (begin_by_command, "a command")):
            for which, end in ((BOX.Ok, "OK"), (BOX.Cancel, "Cancel")):
                stays("%s: an edit by %s, %s" % (where, how, end), doc, None,
                      ended(doc, begin, which))
        if where != "in the view":
            stays(where + ": from the tree to the Tasks tab", doc, in_tree, lambda: to_tab(1))
            stays(where + ": from a field to the Model tab", doc, edit, lambda _f: to_tab(0))

            def there_and_back(_field):
                to_tab(0)
                settle(0.4)
                in_tree(doc)
                settle(0.2)
                to_tab(1)

            stays(where + ": in an edit, to the Model tab, the tree, and back", doc, edit,
                  there_and_back)
        stays(where + ": a field is disabled", doc, edit, lambda f: f.setEnabled(False))
        stays(where + ": a field is hidden", doc, edit, lambda f: f.hide())
        stays(where + ": a field gone, another given the keyboard", doc, edit, given_by_the_panel)
        stays(where + ": Tab in the panel", doc, edit, lambda _f: tab_key())
        stays(where + ": the tree's dock is closed", doc, in_tree, close_dock)
        close_dock()
        settle(0.4)
        stays(where + ": another tab chosen", doc, in_tree,
              lambda: MW.setActiveWindow(view_of(other)), other)
        stays(where + ": another tab chosen from a field", doc, edit,
              lambda _f: MW.setActiveWindow(view_of(other)), other)


def next_is_a_view(docs):
    """A field of a dock, the next after it another document's view: how that comes about by
    itself is of the window's making, and of the platform"""
    dock = QtWidgets.QDockWidget("Fields", MW)
    box = QtWidgets.QWidget()
    fields = QtWidgets.QVBoxLayout(box)
    dock.setWidget(box)
    MW.addDockWidget(Qt.RightDockWidgetArea, dock)
    for doc in docs:
        other = docs[(docs.index(doc) + 1) % len(docs)]
        for gone, go in (("hidden", lambda w: w.hide()),
                         ("disabled", lambda w: w.setEnabled(False))):
            field = QtWidgets.QLineEdit()
            fields.addWidget(field)
            settle(0.3)
            QtWidgets.QWidget.setTabOrder(field, viewer(view_of(other)))
            after = field.nextInFocusChain()

            def with_keyboard(_doc):
                field.setFocus(Qt.MouseFocusReason)

            stays("a field whose next is another document's view is " + gone, doc, with_keyboard,
                  lambda: go(field))
            check("... that view was the next, and the keyboard is in the front one's",
                  viewer(view_of(other)) in (after, after.focusProxy()) and has_keyboard(doc),
                  (after.metaObject().className(), who()))
    MW.removeDockWidget(dock)
    dock.deleteLater()
    settle(0.3)


def viewer(view):
    return view.graphicsView()


def has_keyboard(doc):
    focus = QtWidgets.QApplication.focusWidget()
    views = FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")
    return focus is not None and any(
        focus is viewer(v) or viewer(v).isAncestorOf(focus) for v in views)


def who():
    focus = QtWidgets.QApplication.focusWidget()
    return focus.metaObject().className() if focus else None


def double_click_in_3d(doc):
    """A double click on the pad's upper face"""
    view = view_of(doc)
    view.viewTop()
    view.fitAll()
    settle(0.5)
    widget = viewer(view)
    x, y = view.getPointOnViewport(V(10, 10, 10))
    ratio = widget.devicePixelRatioF()
    at = QtCore.QPoint(round(x / ratio), round(widget.height() - 1 - y / ratio))
    left, none = Qt.LeftButton, Qt.NoButton
    kinds = QtCore.QEvent
    for kind, held, button_ in ((kinds.MouseMove, none, none),
                                (kinds.MouseButtonPress, left, left),
                                (kinds.MouseButtonRelease, none, left),
                                (kinds.MouseButtonDblClick, left, left),
                                (kinds.MouseButtonRelease, none, left)):
        QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(
            kind, QtCore.QPointF(at), QtCore.QPointF(widget.mapToGlobal(at)), button_, held,
            Qt.NoModifier))
        settle(0.3 if kind == kinds.MouseMove else 0.05)
    settle(1.0)


def goes_on(docs):
    first, second, third = docs
    VIEW.SetBool("TaskPanelInView", False)
    bring(first)
    del TABS[:]
    double_click_in_3d(first)
    whole = [(s.ObjectName, s.SubElementNames) for s in FreeCADGui.Selection.getSelectionEx()]
    check("a double click in the 3D view selects the whole object, its document stays",
          whole == [("Pad", ())] and in_front()[1] == first.Name and not TABS,
          (whole, TABS, in_front()))

    # Two views side by side in one tab
    bring(first)
    FreeCADGui.runCommand("Std_ViewSplitRight")
    settle(1.0)
    cells = FreeCADGui.getDocument(first.Name).mdiViewsOfType("Gui::View3DInventor")
    if check("two views are side by side", len(cells) == 2, len(cells)):
        viewer(cells[0]).setFocus(Qt.MouseFocusReason)
        settle(0.3)
        reached = set()
        for _ in range(40):
            QtTest.QTest.keyClick(MW.windowHandle(), Qt.Key_Tab)
            settle(0.03)
            for i, cell in enumerate(cells):
                focus = QtWidgets.QApplication.focusWidget()
                if focus and (focus is viewer(cell) or viewer(cell).isAncestorOf(focus)):
                    reached.add(i)
        note("INFO Tab pressed forty times came to the views %s" % sorted(reached))
        VIEW.SetBool("TaskPanelInView", True)
        for cell in cells:
            MW.setActiveWindow(cell)
            settle(0.4)
            edit(first)
            send(button(BOX.Ok), button(BOX.Ok).rect().center())
            settle(1.0)
            check("the panel in one of two views closed: the keyboard goes to no other view",
                  MW.getActiveWindow() == cell, who())
        VIEW.SetBool("TaskPanelInView", False)

    # A window of its own is the active view
    bring(second)
    view = view_of(second)
    FreeCADGui.runCommand("Std_ViewUndock")
    settle(1.0)
    viewer(view).setFocus(Qt.MouseFocusReason)
    MW.activateWindow()
    settle(0.5)
    in_tree(second)
    settle(0.3)
    # the main window forward for the click makes its own view the active one
    before = in_front()
    del TABS[:]
    to_tab(1)
    settle(1.0)
    check("a view in a window of its own is there: from the tree to the Tasks tab, all stays",
          in_front() == before and not TABS, (before, TABS, in_front()))
    model_and_tasks().setCurrentIndex(0)
    FreeCADGui.runCommand("Std_ViewDock")
    settle(1.0)

    # The active document closed, then all of them
    bring(third)
    viewer(view_of(third)).setFocus(Qt.MouseFocusReason)
    settle(0.3)
    FreeCAD.closeDocument(third.Name)
    settle(1.0)
    left = FreeCAD.ActiveDocument
    check("the active document closed: another comes to the front, with the keyboard",
          left is not None and left.Name in (first.Name, second.Name)
          and in_front()[0] != "" and has_keyboard(left), (in_front(), who()))
    for name in (first.Name, second.Name):
        FreeCAD.closeDocument(name)
    settle(1.0)
    tree().setFocus(Qt.MouseFocusReason)
    to_tab(1)
    settle(0.5)
    check("no view is left: from the tree to the Tasks tab, and the program goes on",
          not FreeCAD.listDocuments(), (in_front(), who()))


def run():
    hints = QtGui.QGuiApplication.styleHints()
    note("INFO Tab goes to %s here" % hints.tabFocusBehavior())
    hints.setTabFocusBehavior(Qt.TabFocusBehavior(
        Qt.TabFocusTextControls.value | Qt.TabFocusListControls.value))
    try:
        AREA.subWindowActivated.connect(lambda sub: TABS.append(title(sub)))
        VIEW.SetBool("TaskPanelInView", False)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle()
        docs = [make(name) for name in ("Aa", "Bb", "Cc")]
        check("the tree and the panel are tabs of one dock", model_and_tasks() is not None)
        claims(docs, "three documents")
        next_is_a_view(docs)
        # The Start page is the first tab: without it, it is another document's
        start = next((s for s in AREA.subWindowList() if title(s) == "Start"), None)
        if start:
            start.close()
            settle()
        claims(docs, "without the Start page", docs[2:])
        page_of(docs[1])
        claims(docs, "with a page", docs[:1])
        VIEW.SetBool("TaskPanelInView", True)
        claims(docs, "in the view", docs[1:])
        goes_on(docs)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    os._exit(0)


QtCore.QTimer.singleShot(2500, run)
