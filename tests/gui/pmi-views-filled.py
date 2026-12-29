"""A PMI view comes with its annotations, and so does the page made of it.

Reported from stage 32: "what does pmi view do? why page from pmi views in
techdraw does not show the 3d annotation as dimension in techdraw". With
annotations made first, a PMI view had none of them, there was no way in the
window to put one in, and the page said the model had no annotations
(register 1124). A PartDesign Body -- a box with a hole -- with a width, a
flatness on its top and a note on its front. What is checked:

  - the PMI view command takes the annotations selected and no other, one undo
    step, and says how many of the part's; also one that does not face the reader
    or is in another view; with none selected the view is empty, from wherever it
    is made, and how annotations get into it is said. It took those that faced the
    reader before; the user: "it is not intuitive at least to my when testing.
    maybe just do not auto group without selection" (1388);
    no annotation turns by any of it;
  - the annotation's right-click menu lists every PMI view of its part,
    ticked where it is in; a click puts it in, another takes it out, each one
    undo step; with two selected, both go;
  - Page From PMI Views asks before it draws a PMI view that is empty though
    annotations face it: they are put in and are on the page, one undo step;
    drawn without, it says that the view is empty, not the model; cancelled,
    there is no page;
  - what the page does not show is said in a box that stays until it is
    closed: how many of how many, the reasons, and what helps;
  - with no annotation in the document the command makes the view for the part
    picked, or for the only one; of two parts it asks for a pick;
  - TechDraw's Pages tool bar has both commands, each with a picture of its
    own.

  scripts/gui-test.sh tests/gui/pmi-views-filled.py /tmp/pmi-views-filled
"""

import os
import shutil
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector
state = {"done": False}
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def pick(doc, body, tip, *points):
    Gui.Selection.clearSelection()
    for p in points:
        Gui.Selection.addSelection(doc.Name, body.Name, "%s.%s" % (tip.Name, face_at(tip.Shape, p)))
    pump(5)


def newest(doc, type_id):
    objs = [o for o in doc.Objects if o.TypeId == type_id]
    return objs[-1] if objs else None


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(20)
            return True
    return False


def tree_item(obj):
    """The tree's item of an object: its tree and the item's middle"""
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if tree.metaObject().className() != "Gui::TreeWidget" or not tree.isVisible():
            continue
        # an item is made when what it is in is opened
        for _ in range(3):
            tree.expandAll()
            pump(20)
        found = tree.findItems(obj.Label, Qt.MatchExactly | Qt.MatchRecursive, 0)
        if found:
            # an annotation has a line under each PMI view it is in (1127): the
            # selected one of them, as the hand goes to that
            item = next((i for i in found if i.isSelected()), found[0])
            tree.scrollToItem(item)
            pump(10)
            return tree, tree.visualItemRect(item).center()
    return None, None


said = []


def hear(notifier, msg, level):
    observe(notifier, msg, level)
    if "PMI" in str(notifier) or "PMI view" in msg:
        said.append((level, msg.strip()))


def told():
    return "\n".join(text for level, text in said)


def answer(button):
    """The message box that comes up is answered: its button of that object name,
    or with "" its first. What it said is in state["box"]"""
    state["box"] = None
    state["asked"] = True

    def look(left=40):
        w = QtWidgets.QApplication.activeModalWidget()
        if isinstance(w, QtWidgets.QMessageBox):
            state["box"] = w.text()
            state["asked"] = False
            b = w.findChild(QtWidgets.QAbstractButton, button) if button else w.buttons()[0]
            if button == "cancel":
                b = w.button(QtWidgets.QMessageBox.Cancel)
            b.click()
        elif left:
            QtCore.QTimer.singleShot(50, lambda: look(left - 1))
        else:
            state["asked"] = False
    QtCore.QTimer.singleShot(50, look)


def views_menu(obj, choose=None):
    """The right-click menu of an annotation in the tree: its PMI views, as
    {name: ticked}; one chosen if asked"""
    tree, where = tree_item(obj)
    state["views"] = None
    # as the press of the right button does: what is under it is selected,
    # unless it is one of those selected
    item = tree.itemAt(where)
    among = item.isSelected()
    tree.setCurrentItem(item, 0, QtCore.QItemSelectionModel.NoUpdate if among
                        else QtCore.QItemSelectionModel.ClearAndSelect)
    pump(10)

    def look():
        menu = QtWidgets.QApplication.activePopupWidget()
        if not isinstance(menu, QtWidgets.QMenu):
            return
        chosen = None
        for action in menu.actions():
            if action.menu() is not None and action.menu().objectName() == "PMIViews":
                entries = action.menu().actions()
                state["views"] = {a.text(): a.isChecked() for a in entries}
                chosen = next((a for a in entries if a.text() == choose), None)
        menu.close()
        if chosen is not None:
            chosen.trigger()
    QtCore.QTimer.singleShot(500, look)
    QtWidgets.QApplication.sendEvent(
        tree.viewport(),
        QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, where,
                                tree.viewport().mapToGlobal(where)))
    settle(1.0)
    if not among:
        Gui.Selection.clearSelection()
        pump(5)
    return state["views"]


def members(view):
    return sorted(o.Name for o in view.Document.Objects if view in getattr(o, "Views", [])
                  and o.TypeId.startswith("PMI::"))


def make_part(doc, name):
    body = doc.addObject("PartDesign::Body", name)
    box = body.newObjectAt("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    hole = body.newObjectAt("PartDesign::SubtractiveCylinder", name + "Hole")
    hole.Radius, hole.Height = 3, 10
    hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
    doc.recompute()
    return body, hole


def new_view(doc, turn):
    """The command, the 3D view turned so; the PMI view it made"""
    view = Gui.getDocument(doc.Name).ActiveView
    getattr(view, "view" + turn)()
    settle(0.6)
    del said[:]
    had = [o.Name for o in doc.Objects if o.TypeId == "PMI::View"]
    Gui.runCommand("PMI_View")
    pump(20)
    made = [o for o in doc.Objects if o.TypeId == "PMI::View" and o.Name not in had]
    # let go again: every annotation shows, and the next one is made outside it
    view.setActiveObject("pmiview", None)
    pump(10)
    return made[0] if made else None


def drawn(doc):
    """What is on the document's pages: the annotations' names"""
    return sorted(o.Source.Name for o in doc.Objects
                  if (o.isDerivedFrom("TechDraw::DrawPMICallout")
                      or o.isDerivedFrom("TechDraw::DrawViewDimension"))
                  and getattr(o, "Source", None))


def pages(doc):
    return [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawPage")]


def result_box():
    boxes = [w for w in QtWidgets.QApplication.topLevelWidgets()
             if w.objectName() == "TechDrawNotShown" and w.isVisible()]
    return boxes[0] if boxes else None


def not_shown():
    """What the box at the end of a page command says, while it is up"""
    box = result_box()
    return box.text() if box is not None else None


def close_box():
    if result_box() is not None:
        result_box().button(QtWidgets.QMessageBox.Ok).click()
        settle(0.3)


def a_new_page(tries=40):
    """Where a page is there already the command asks on which: a new one"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None and box.objectName() == "PMIViewsPage":
        box.findChild(QtWidgets.QComboBox).setCurrentIndex(0)
        box.accept()
    elif tries:
        QtCore.QTimer.singleShot(100, lambda: a_new_page(tries - 1))


def page_from(doc, view, button):
    """Page From PMI Views, its question answered; waits for the views to be
    projected and the step to close"""
    del said[:]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(view)
    pump(5)
    a_new_page()
    answer(button)
    Gui.runCommand("TechDraw_PageFromPMIViews")
    end = time.monotonic() + 40
    while time.monotonic() < end and (state["asked"] or App.getActiveTransaction()
                                      or doc.HasPendingTransaction):
        settle(0.1)
    settle(0.5)
    Gui.Selection.clearSelection()


def run():
    try:
        App.Console.AttachObserver(hear)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        pump(30)
        doc = App.newDocument("PMIViewsFilled")
        doc.UndoMode = 1
        body, tip = make_part(doc, "Body")
        Gui.activateWorkbench("PMIWorkbench")
        view = Gui.ActiveDocument.ActiveView
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        pump(30)

        def make(command, kind, *points):
            pick(doc, body, tip, *points)
            Gui.runCommand(command)
            pump(20)
            made = newest(doc, kind)
            if Gui.Control.activeDialog():
                press(QtWidgets.QDialogButtonBox.Ok)
            Gui.Selection.clearSelection()
            return made

        width = make("PMI_Dimension", "PMI::Dimension", V(0, 5, 5), V(40, 5, 5))
        flat = make("PMI_GeometricTolerance", "PMI::GeometricTolerance", V(5, 5, 10))
        front = make("PMI_Note", "PMI::Note", V(5, 0, 5))
        if not check("the part has its three annotations", None not in (width, flat, front)):
            return

        # ---- a new view takes what is selected, and nothing else (1388) ----
        steps = doc.UndoCount
        bare_view = new_view(doc, "Top")
        check("with none selected a new view is empty, though two annotations face it",
              bare_view is not None and members(bare_view) == [], bare_view and members(bare_view))
        check("one undo step", doc.UndoCount == steps + 1, (steps, doc.UndoCount))
        check("and it is said how to fill it: annotate, drag, or the menu",
              "is empty" in told() and "annotate now" in told() and "Drag" in told()
              and "right-click" in told(), said)
        doc.undo()
        pump(20)
        slanted = new_view(doc, "Isometric")
        check("nor does one made from a slant take any",
              slanted is not None and members(slanted) == [], slanted and members(slanted))
        doc.undo()
        pump(20)
        Gui.Selection.addSelection(front)
        pump(5)
        chosen = new_view(doc, "Top")
        check("with an annotation selected it has that one, also one that does not face it",
              chosen is not None and members(chosen) == [front.Name],
              chosen and members(chosen))
        check("and says so", "the 1 selected of the part's 3 annotations" in told(), said)
        Gui.Selection.clearSelection()
        doc.undo()
        pump(20)
        Gui.Selection.addSelection(width)
        Gui.Selection.addSelection(flat)
        pump(5)
        top = new_view(doc, "Top")
        check("with two selected it has the two",
              top is not None and members(top) == sorted([width.Name, flat.Name])
              and "the 2 selected of the part's 3 annotations" in told(),
              (top and members(top), said))
        Gui.Selection.clearSelection()
        stood = {o.Name: o.Plane for o in (width, flat, front)}

        def turned():
            return [n for n, p in stood.items()
                    if not doc.getObject(n).Plane.isSame(p, 1e-9)]

        # The user: "when create a second pmi view, it will add existing dimension from
        # the first pmi view under its group" (1256)
        second = new_view(doc, "Top")
        check("a second view after the first takes none of the first's",
              second is not None and members(second) == []
              and members(top) == sorted([width.Name, flat.Name]),
              (second and members(second), members(top)))
        doc.undo()
        pump(20)
        Gui.Selection.addSelection(width)
        pump(5)
        second = new_view(doc, "Top")
        check("one selected it takes, though it is in another view",
              second is not None and members(second) == [width.Name]
              and width.Name in members(top), second and members(second))
        Gui.Selection.clearSelection()
        doc.undo()
        pump(20)

        Gui.Selection.addSelection(width)
        Gui.Selection.addSelection(flat)
        Gui.Selection.addSelection(front)
        pump(5)
        iso = new_view(doc, "Isometric")
        Gui.Selection.clearSelection()
        check("from a slant it has all three selected",
              iso is not None and members(iso) == sorted(stood), iso and members(iso))
        check("and none of them turned", turned() == [], turned())
        slant = new_view(doc, "Rear")
        check("from the back too it is empty with none selected",
              slant is not None and members(slant) == [] and "is empty" in told(),
              (slant and members(slant), said))

        check("they are named PMIView, and shown so with a space, numbered alike (1323)",
              all(v.Name.startswith("PMIView")
                  and v.Label == "PMI View" + v.Name[len("PMIView"):]
                  for v in (iso, slant)), [(v.Name, v.Label) for v in (iso, slant)])

        # ---- the annotation's menu ----
        steps = doc.UndoCount
        entries = views_menu(front)
        check("the annotation's menu lists every PMI view of its part, ticked where it is in",
              entries == {top.Label: False, iso.Label: True, slant.Label: False}, entries)
        check("and another's says it is in two",
              views_menu(width) == {top.Label: True, iso.Label: True, slant.Label: False},
              state["views"])
        views_menu(front, slant.Label)
        check("a click puts it in, one undo step",
              members(slant) == [front.Name] and doc.UndoCount == steps + 1,
              (members(slant), steps, doc.UndoCount))
        check("and it did not turn into that view", turned() == [], turned())
        check("ticked from then on", views_menu(front)[slant.Label] is True, state["views"])
        views_menu(front, slant.Label)
        check("another click takes it out, one undo step",
              members(slant) == [] and doc.UndoCount == steps + 2,
              (members(slant), steps, doc.UndoCount))
        Gui.Selection.addSelection(width)
        Gui.Selection.addSelection(flat)
        pump(5)
        views_menu(flat, slant.Label)
        check("with two selected, both go in, one undo step",
              members(slant) == sorted([width.Name, flat.Name]) and doc.UndoCount == steps + 3,
              (members(slant), steps, doc.UndoCount))
        Gui.Selection.clearSelection()
        doc.undo()
        doc.undo()
        doc.undo()
        pump(20)
        check("undone, it is empty again", members(slant) == [], members(slant))

        # ---- the page ----
        Gui.activateWorkbench("TechDrawWorkbench")
        pump(20)
        empty = doc.addObject("PMI::View", "Plan")
        width.getParentGroup().addObject(empty)
        empty.Standard = "Top"
        doc.recompute()
        pump(10)
        steps = doc.UndoCount
        page_from(doc, empty, "cancel")
        check("an empty PMI view that annotations face: the page command asks",
              state["box"] is not None and "'Plan' is empty" in state["box"], state["box"])
        check("cancelled, there is no page and no undo step",
              pages(doc) == [] and members(empty) == [] and doc.UndoCount == steps,
              (len(pages(doc)), members(empty), steps, doc.UndoCount))
        page_from(doc, empty, "drawWithout")
        check("drawn without them: a page, and it says the PMI view is empty, not the model",
              len(pages(doc)) == 1 and drawn(doc) == [] and not_shown() is not None
              and "'Plan' is empty" in not_shown()
              and "no annotations for this drawing" not in not_shown(),
              (len(pages(doc)), drawn(doc), not_shown()))
        close_box()
        doc.undo()
        pump(20)
        page_from(doc, empty, "putIn")
        check("put in, they are in the PMI view and on the page",
              members(empty) == sorted([width.Name, flat.Name])
              and drawn(doc) == sorted([width.Name, flat.Name]), (members(empty), drawn(doc)))
        check("all one undo step", doc.UndoCount == steps + 1, (steps, doc.UndoCount))
        doc.undo()
        pump(20)
        check("undone, no page, and the PMI view is empty as it was",
              pages(doc) == [] and members(empty) == [], (len(pages(doc)), members(empty)))

        # ---- what a page does not show ----
        check("a page that shows everything says nothing", not_shown() is None, not_shown())
        from_top = V(5, 5, 0)
        under = make("PMI_Datum", "PMI::Datum", from_top)
        empty.Document.openTransaction("Fill")
        for o in (width, flat, under):
            o.Views = o.Views + [empty]
        doc.recompute()
        doc.commitTransaction()
        page_from(doc, empty, "none")
        text = not_shown()
        check("what is left out is said in a box, how many of how many, why, and what helps",
              text is not None and "2 of 3 annotations" in text
              and "on a face the view does not show: 1" in text
              and "make a PMI view there" in text, text)
        settle(6.0)
        check("which stays until it is closed", not_shown() is not None)
        close_box()
        check("closed, it is gone", not_shown() is None)

        # ---- the tool bar ----
        bars = main.findChildren(QtWidgets.QToolBar, "TechDraw Pages")
        buttons = {a.data() or a.objectName(): a for a in bars[0].actions()} if bars else {}
        images = {name: a.icon().pixmap(32, 32).toImage() for name, a in buttons.items()}
        both = ("TechDraw_PageFromPMIViews", "TechDraw_SyncPMIViews")
        got = [n for n in both if n in buttons]
        check("the Pages tool bar has both commands", got == list(both), sorted(buttons))
        check("each with a picture of its own", bool(got) and all(
            not images[n].isNull() and all(images[n] != images[m] for m in images if m != n)
            for n in got), got)

        # ---- no annotation yet ----
        bare = App.newDocument("PMIViewsBare")
        bare.UndoMode = 1
        one, one_tip = make_part(bare, "One")
        Gui.activateWorkbench("PMIWorkbench")
        Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", None)
        Gui.Selection.clearSelection()
        pump(20)
        answer("")
        made = new_view(bare, "Top")
        check("with no annotation yet the view is the only part's, and nothing is asked",
              made is not None and made in made.getParentGroup().Group
              and made.getParentGroup().Part == one and state["box"] is None
              and "no annotation yet" in told(), (made and made.Name, state["box"], said))
        settle(2.2)
        bare.undo()
        two, two_tip = make_part(bare, "Two")
        Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", None)
        Gui.Selection.clearSelection()
        pump(10)
        answer("")
        made = new_view(bare, "Top")
        check("of two parts it asks for a pick", made is None and state["box"] is not None
              and "Select the part" in state["box"], (made and made.Name, state["box"]))
        pick(bare, two, two_tip, V(5, 5, 10))
        made = new_view(bare, "Top")
        check("one picked by a face, it is that one's",
              made is not None and made.getParentGroup().Part == two,
              made and made.getParentGroup().Part.Name)
        check("nothing was reported as an error", not reported, reported[:3])
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        App.Console.DetachObserver(hear)
    except Exception:
        pass
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def close_modals():
    # A command that refuses shows a message box, which would hang the run:
    # it is closed and said
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None and not state.get("asked"):
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
