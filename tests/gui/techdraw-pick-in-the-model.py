# SPDX-License-Identifier: LGPL-2.1-or-later
"""A tool that needs a pick in the model asks for it, in place of a message box (1477).

docs/ViewPlacement.md, "Picking for a command". Claims:
  - Insert View, Projection Group, Broken View, Draft and Arch view clicked with nothing
    selected: no box; the button stays pressed, the 3D views show the tool's cursor, the
    status bar says what to pick;
  - a click on a face makes the view, looking at that face; a pick in the tree does as well;
  - Ctrl and click takes several, Enter ends them;
  - Broken View asks for the object and then for the break, and only for what is missing;
  - what the tool cannot take is not picked;
  - an edit that starts ends it, with nothing made; a double click on a sketch in the tree,
    whose first click is the pick, makes one view and opens the sketch, and leaves neither
    the tool's cursor nor what it lets through behind; one in the 3D view, which opens no
    edit, makes one view as well;
  - Esc, the button once more, another tool, the document closed end it, with nothing made;
    a click beside everything, the wheel and a standard view do not;
  - the page worked on is the one it goes on, and the workbench stays while it is picked for;
  - an object of another document is taken by Insert View, as an external source, and not by
    a tool that cannot use it;
  - Complex Section with only its base view says that the profile is missing;
  - with something selected all is as before; run by a script it has its message as before.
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
OPEN_VIEW = FreeCAD.ParamGet(PREF + "View/OpenView")
PART, DRAW = "PartWorkbench", "TechDrawWorkbench"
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


MESSAGES = []


def answer():
    """Notes a message box and closes it"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box:
        MESSAGES.append(getattr(box, "text", lambda: type(box).__name__)())
        box.close()


def action(command):
    return FreeCADGui.Command.get(command).getAction()[0]


def trigger(command):
    """As the user does, with its button"""
    FreeCADGui.Command.get(command)
    action(command).trigger()
    settle(0.3)


def viewport(doc):
    """The 3D view, and what the mouse works on in it"""
    view = views(doc, "Gui::View3DInventor")[0]
    for w in MW.findChildren(QtWidgets.QWidget):
        try:
            if w.metaObject().className() == "Gui::View3DInventorViewer" and w.isVisible():
                return view, w
        except RuntimeError:
            continue
    return view, None


def cursor_shape(doc):
    return viewport(doc)[1].cursor().shape()


def mouse(widget, kind, at, button, buttons, modifiers=QtCore.Qt.NoModifier):
    QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(
        kind, QtCore.QPointF(at), QtCore.QPointF(widget.mapToGlobal(at)), button, buttons,
        modifiers))


def click_at(doc, point, modifiers=QtCore.Qt.NoModifier):
    """A click in the 3D view on a point of the model, or on a corner with None"""
    view, widget = viewport(doc)
    if point is None:
        at = QtCore.QPoint(5, 5)
    else:
        x, y = view.getPointOnViewport(FreeCAD.Vector(*point))
        # pixels of the screen, two and more to a widget's own on some
        r = widget.devicePixelRatioF()
        at = QtCore.QPoint(round(x / r), round(widget.height() - 1 - y / r))
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
    mouse(widget, QtCore.QEvent.MouseMove, at, none, none, modifiers)
    settle(0.3)
    mouse(widget, QtCore.QEvent.MouseButtonPress, at, left, left, modifiers)
    mouse(widget, QtCore.QEvent.MouseButtonRelease, at, left, none, modifiers)
    settle(0.8)


def key(code):
    widget = QtWidgets.QApplication.focusWidget() or MW
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            widget, QtGui.QKeyEvent(kind, code, QtCore.Qt.NoModifier))
    settle(0.6)


def status():
    """What the status bar says: the program's own label of it"""
    return " | ".join(label.text() for label in MW.statusBar().findChildren(QtWidgets.QLabel)
                      if label.text() and "<" not in label.text())


def on(doc, page="P1"):
    return [v.TypeId.split("::")[1] for v in doc.getObject(page).Views]


def fresh(name, pages=("P1",), target="Split"):
    """A document with two boxes in the 3D view and its page beside it, the 3D view active"""
    doc = make(name, pages, target)
    doc.addObject("Part::Feature", "Other").Shape = Part.makeBox(
        10, 10, 10, FreeCAD.Vector(30, 0, 0))
    doc.recompute()
    for page in pages:
        show(doc, page)
    front(doc)
    view = views(doc, "Gui::View3DInventor")[0]
    view.viewIsometric()
    view.fitAll()
    settle(1.0)
    FreeCADGui.Selection.clearSelection()
    del MESSAGES[:]
    return doc


def close(doc):
    FreeCADGui.Control.closeDialog()
    FreeCAD.closeDocument(doc.Name)
    settle(0.6)


def picked_in_the_view():
    doc = fresh("Face")
    plain = cursor_shape(doc)
    steps = doc.UndoCount
    trigger("TechDraw_View")
    check("Insert View with nothing selected: no message box", not MESSAGES, MESSAGES)
    check("... its button stays pressed", action("TechDraw_View").isChecked())
    check("... the 3D view has a cursor of its own",
          plain == QtCore.Qt.ArrowCursor and cursor_shape(doc) == QtCore.Qt.BitmapCursor,
          (plain, cursor_shape(doc)))
    check("... and the status bar says what to pick", "click the object" in status(), status())
    check("... nothing is made yet", on(doc) == [], on(doc))

    click_at(doc, None)
    check("a click beside everything does not end it", action("TechDraw_View").isChecked())
    FreeCADGui.runCommand("Std_ViewIsometric")
    action("Std_ViewIsometric").trigger()
    settle(0.8)
    check("... nor does a standard view", action("TechDraw_View").isChecked())

    click_at(doc, (10, 5, 5))  # the face to the right
    check("a click on a face makes the view", on(doc) == ["DrawViewPart"], on(doc))
    if on(doc):
        view = doc.P1.Views[0]
        check("... of that object", view.Source == [doc.Box], [o.Name for o in view.Source])
        check("... looking at that face", (view.Direction - FreeCAD.Vector(1, 0, 0)).Length < 1e-6,
              view.Direction)
    check("... in one undo step", doc.UndoCount == steps + 1, (steps, doc.UndoNames))
    check("... the button is up again", not action("TechDraw_View").isChecked()
          and not action("TechDraw_View").isCheckable())
    check("... the plain cursor is back", cursor_shape(doc) == plain, cursor_shape(doc))
    check("... and no message box came", not MESSAGES, MESSAGES)
    close(doc)


def several():
    doc = fresh("Several")
    trigger("TechDraw_ProjectionGroup")
    check("Projection Group asks too", action("TechDraw_ProjectionGroup").isChecked()
          and not MESSAGES, MESSAGES)
    # The program reads the keys that are down from the events
    control = QtCore.Qt.ControlModifier
    click_at(doc, (5, 5, 10), control)
    click_at(doc, (35, 5, 10), control)
    chosen = [s.ObjectName for s in FreeCADGui.Selection.getSelectionEx()]
    check("Ctrl and click: both are selected and nothing is made yet",
          sorted(chosen) == ["Box", "Other"] and on(doc) == [], (chosen, on(doc)))
    key(QtCore.Qt.Key_Return)
    settle(0.8)
    check("... Enter makes the group", on(doc) == ["DrawProjGroup"], on(doc))
    if on(doc):
        names = sorted(o.Name for o in doc.P1.Views[0].Source)
        check("... of both", names == ["Box", "Other"], names)
    close(doc)


def broken():
    doc = fresh("Broken")
    line = doc.addObject("Part::Feature", "Break")
    line.Shape = Part.makeLine((3, 0, 12), (6, 0, 12))
    doc.recompute()
    settle()
    trigger("TechDraw_BrokenView")
    check("Broken View asks for the object", "object to break" in status(), status())
    FreeCADGui.Selection.addSelection(doc.Name, "Break")
    settle(0.4)
    check("... the break is not picked for it, and it says why",
          not FreeCADGui.Selection.getSelection() and "cannot use" in status(), status())
    until = time.monotonic() + 12
    while "object to break" not in status() and time.monotonic() < until:
        settle(0.2)
    check("... what to pick is said again after that", "object to break" in status(), status())
    FreeCADGui.Selection.addSelection(doc.Name, "Box", "Face1")
    settle(0.4)
    check("... then for the break", "marks the break" in status(), status())
    FreeCADGui.Selection.addSelection(doc.Name, "Break", "Edge1")
    settle(1.2)
    check("... and makes the view", on(doc) == ["DrawBrokenView"] and not MESSAGES,
          (on(doc), MESSAGES))
    if on(doc):
        view = doc.P1.Views[0]
        check("... of the one with the other", view.Source == [doc.Box]
              and view.Breaks == [doc.Break], (view.Source, view.Breaks))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Box")
    trigger("TechDraw_BrokenView")
    check("the object selected before: only the break is asked for",
          "marks the break" in status(), status())
    key(QtCore.Qt.Key_Escape)
    close(doc)


def others():
    doc = fresh("Others")
    import Draft

    wire = Draft.make_wire([FreeCAD.Vector(0, -20, 0), FreeCAD.Vector(20, -20, 0)])
    doc.recompute()
    settle()
    FreeCADGui.Selection.clearSelection()  # Draft selects what it makes
    trigger("TechDraw_DraftView")
    check("Draft view asks", "Draft object" in status() and not MESSAGES, (status(), MESSAGES))
    FreeCADGui.Selection.addSelection(doc.Name, "Box")
    settle(0.4)
    check("... takes no other object", on(doc) == [], on(doc))
    FreeCADGui.Selection.addSelection(doc.Name, wire.Name)
    settle(1.0)
    check("... and makes the view", on(doc) == ["DrawViewDraft"], on(doc))
    trigger("TechDraw_ArchView")
    check("Arch view asks", "section plane" in status() and not MESSAGES, (status(), MESSAGES))
    key(QtCore.Qt.Key_Escape)
    close(doc)


def ends():
    doc = fresh("Ends")
    shape = cursor_shape(doc)

    def over(name):
        FreeCADGui.Selection.clearSelection()
        settle(0.2)
        FreeCADGui.Selection.addSelection(doc.Name, "Box")
        settle(0.6)
        check(name, not action("TechDraw_View").isChecked() and cursor_shape(doc) == shape
              and on(doc) == [], (cursor_shape(doc), on(doc)))
        FreeCADGui.Selection.clearSelection()

    trigger("TechDraw_View")
    key(QtCore.Qt.Key_Escape)
    over("Esc ends it, nothing made")
    trigger("TechDraw_View")
    trigger("TechDraw_View")
    over("the button once more ends it")
    trigger("TechDraw_View")
    trigger("TechDraw_ProjectionGroup")
    check("another tool that asks takes its place", action("TechDraw_ProjectionGroup").isChecked()
          and not action("TechDraw_View").isChecked())
    key(QtCore.Qt.Key_Escape)
    over("... and is ended in turn")
    trigger("TechDraw_View")
    close(doc)
    check("the document closed ends it", not action("TechDraw_View").isChecked())


def double_click_at(doc, point):
    view, widget = viewport(doc)
    x, y = view.getPointOnViewport(FreeCAD.Vector(*point))
    r = widget.devicePixelRatioF()
    at = QtCore.QPoint(round(x / r), round(widget.height() - 1 - y / r))
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
    mouse(widget, QtCore.QEvent.MouseMove, at, none, none)
    settle(0.3)
    for kind, held in ((QtCore.QEvent.MouseButtonPress, left),
                       (QtCore.QEvent.MouseButtonRelease, none),
                       (QtCore.QEvent.MouseButtonDblClick, left),
                       (QtCore.QEvent.MouseButtonRelease, none)):
        mouse(widget, kind, at, left, held)
        # As fast as a hand is, the program at work in between
        settle(0.06)
    settle(1.2)


def double_click_in_the_tree(name):
    tree = next(t for t in MW.findChildren(QtWidgets.QTreeWidget)
                if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible())
    item = tree.findItems(name, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)[0]
    tree.scrollToItem(item)
    settle(0.2)
    at, port = tree.visualItemRect(item).center(), tree.viewport()
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
    for kind, held in ((QtCore.QEvent.MouseButtonPress, left),
                       (QtCore.QEvent.MouseButtonRelease, none),
                       (QtCore.QEvent.MouseButtonDblClick, left),
                       (QtCore.QEvent.MouseButtonRelease, none)):
        mouse(port, kind, at, left, held)
        settle(0.06)
    settle(1.2)


def edits():
    """An edit that starts while a tool waits for its pick"""
    for way in ("a script", "a double click in the tree", "a double click in the 3D view"):
        for command, steps in (("TechDraw_View", 1), ("TechDraw_BrokenView", 2)):
            doc = fresh("Edits")
            sketch = doc.addObject("Sketcher::SketchObject", "Lines")
            sketch.Placement.Base = FreeCAD.Vector(0, 0, 20)
            for a, b in (((0, 0), (30, 0)), ((30, 0), (30, 20)), ((30, 20), (0, 20)),
                         ((0, 20), (0, 0))):
                sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(*a, 0),
                                                    FreeCAD.Vector(*b, 0)), False)
            plain = doc.addObject("App::FeaturePython", "Plain")
            doc.recompute()
            gdoc = FreeCADGui.getDocument(doc.Name)
            views(doc, "Gui::View3DInventor")[0].viewTop()
            views(doc, "Gui::View3DInventor")[0].fitAll()
            settle(0.8)
            arrow = cursor_shape(doc)
            FreeCADGui.Selection.clearSelection()
            undo = doc.UndoCount
            trigger(command)
            what = "%s, %s: " % (command[9:], way)
            check(what + "it waits for the pick", action(command).isChecked()
                  and cursor_shape(doc) == QtCore.Qt.BitmapCursor)
            if way == "a script":
                gdoc.setEdit("Lines")
                settle(1.0)
            elif "view" in way:
                double_click_at(doc, (15, 0, 20))
            else:
                double_click_in_the_tree("Lines")
            # The first of the two clicks is the whole pick, or the first half of it
            most = 0 if way == "a script" or steps > 1 else 1
            if "3D view" in way:
                check(what + "%d made, and no edit" % most, len(on(doc)) == most
                      and doc.UndoCount - undo <= most and gdoc.getInEdit() is None,
                      (on(doc), doc.UndoNames, gdoc.getInEdit()))
                if steps > 1:
                    check(what + "the break is still asked for", "marks the break" in status(),
                          status())
                    key(QtCore.Qt.Key_Escape)
                check(what + "the tool waits no longer, the plain cursor is there",
                      not action(command).isChecked() and cursor_shape(doc) == arrow,
                      cursor_shape(doc))
                close(doc)
                continue
            inside = gdoc.getInEdit()
            check(what + "the sketch is in edit", inside and inside.Object == sketch, inside)
            check(what + "the tool waits no longer", not action(command).isChecked()
                  and "Esc cancels" not in status(), status())
            check(what + "%d made" % most, len(on(doc)) == most
                  and doc.UndoCount - undo <= most, (on(doc), doc.UndoNames))
            settle(0.5)
            check(what + "the tool's cursor is gone",
                  viewport(doc)[1].cursor().pixmap().size() != QtCore.QSize(40, 40)
                  or viewport(doc)[1].cursor().shape() == arrow, cursor_shape(doc))
            FreeCADGui.Selection.addSelection(doc.Name, "Lines", "Edge1")
            settle(0.6)
            check(what + "a line picked in the edit is picked, and makes nothing",
                  len(on(doc)) == most, on(doc))
            gdoc.resetEdit()
            settle(0.8)
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(doc.Name, "Plain")
            settle(0.6)
            check(what + "after it, what the tool did not take can be selected",
                  [s.Object for s in FreeCADGui.Selection.getSelectionEx()] == [plain]
                  and len(on(doc)) == most, on(doc))
            check(what + "and the plain cursor is there", cursor_shape(doc) == arrow,
                  cursor_shape(doc))
            FreeCADGui.Selection.clearSelection()
            close(doc)


def pages_and_workbench():
    doc = fresh("Pages", ("P1", "P2", "P3"), "Tab")
    front(doc, "P2")
    check("on the page: TechDraw", bench() == DRAW, bench())
    trigger("TechDraw_View")
    front(doc)
    check("the way to the 3D view keeps the workbench", bench() == DRAW, bench())
    click_at(doc, (5, 5, 10))
    check("the page it was started on is the one", (on(doc, "P1"), on(doc, "P2"), on(doc, "P3"))
          == ([], ["DrawViewPart"], []), [on(doc, p) for p in ("P1", "P2", "P3")])
    settle()
    check("... and the workbench goes by the view that is active then", bench() == PART, bench())
    close(doc)


def two_documents():
    folder = os.path.join(OUT, "files")
    os.makedirs(folder, exist_ok=True)
    away = make("Away")
    away.addObject("Part::Feature", "Line").Shape = Part.makeLine((3, 0, 12), (6, 0, 12))
    import Draft

    foreign = Draft.make_wire([FreeCAD.Vector(0, -20, 0), FreeCAD.Vector(20, -20, 0)])
    away.recompute()
    away.saveAs(os.path.join(folder, "Away.FCStd"))
    settle()
    FreeCADGui.Selection.clearSelection()  # Draft selects what it makes
    doc = fresh("Home", target="Tab")
    doc.saveAs(os.path.join(folder, "Home.FCStd"))
    front(doc, "P1")

    trigger("TechDraw_DraftView")
    front(away)
    FreeCADGui.Selection.addSelection(away.Name, foreign.Name)
    settle(0.6)
    check("Draft view takes nothing from another document",
          not FreeCADGui.Selection.getCompleteSelection() and on(doc) == []
          and action("TechDraw_DraftView").isChecked() and not MESSAGES,
          (on(doc), MESSAGES))
    check("... and the workbench is held in that document's view as well", bench() == DRAW,
          bench())
    key(QtCore.Qt.Key_Escape)
    check("... until it ends", bench() == PART, bench())

    front(doc, "P1")
    trigger("TechDraw_View")
    front(away)
    FreeCADGui.Selection.addSelection(away.Name, "Box", "Face1")
    settle(1.0)
    check("Insert View takes one, onto the page it was started on",
          on(doc) == ["DrawViewPart"] and not MESSAGES, (on(doc), MESSAGES))
    if on(doc):
        view = doc.P1.Views[0]
        check("... as an external source", view.XSource == [away.Box] and not view.Source,
              (view.XSource, view.Source))
    close(doc)
    close(away)


def profile():
    doc = fresh("Profile")
    view = doc.addObject("TechDraw::DrawViewPart", "Base")
    doc.P1.addView(view)
    view.Source = [doc.Box]
    line = doc.addObject("Part::Feature", "Line")
    line.Shape = Part.makeLine((-5, 5, 0), (15, 5, 0))
    doc.recompute()
    settle(1.0)
    FreeCADGui.Selection.addSelection(doc.Name, "Base")
    trigger("TechDraw_ComplexSection")
    check("Complex Section with its base view only: the profile is missing",
          "profile is missing" in status() and not MESSAGES, (status(), MESSAGES))
    FreeCADGui.Selection.addSelection(doc.Name, "Box")
    settle(0.4)
    check("... it takes no other object", not FreeCADGui.Control.activeDialog())
    FreeCADGui.Selection.addSelection(doc.Name, "Line")
    settle(1.0)
    check("... and opens its panel with one", bool(FreeCADGui.Control.activeDialog())
          and not MESSAGES, MESSAGES)
    close(doc)


def as_before():
    doc = fresh("Before")
    FreeCADGui.Selection.addSelection(doc.Name, "Box")
    trigger("TechDraw_View")
    settle(0.8)
    check("with an object selected it is made at once", on(doc) == ["DrawViewPart"]
          and not action("TechDraw_View").isChecked(), on(doc))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_View")
    settle(0.6)
    check("a script has the message", len(MESSAGES) == 1 and "selection" in MESSAGES[0], MESSAGES)
    check("... and nothing waits", not action("TechDraw_View").isChecked())
    close(doc)


def run():
    had = OPEN_VIEW.GetString("DocViewTarget", "")
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    try:
        for name in (DRAW, PART):
            FreeCADGui.activateWorkbench(name)
        settle()
        for part in (picked_in_the_view, several, broken, others, ends, edits,
                     pages_and_workbench, two_documents, profile, as_before):
            part()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        timer.stop()
        OPEN_VIEW.SetString("DocViewTarget", had)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, MW.close)


QtCore.QTimer.singleShot(3000, run)
