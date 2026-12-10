"""A double click on a TechDraw object while another is in edit ends that edit and starts its own.

The user, 2026-12-10 (register 315): "when editing a Dimension, double click
another Dimension does not do any thing ... Most of the object editting will
just deactivate the current editing task before activate itself", and on a
dialog that is no edit's: "prompt user for decision. I remember sketcher
does that. also only prompt if the edit task will land there. It won't if
edit per view is enabled".

The rule (notes, confirmed with the user): another TechDraw object's edit is
ended as OK ends it -- its values kept, its own undo step, no question --
and the new panel opens in the same click; another workbench's edit is
ended as Gui::Document::setEdit ends one, no question; a dialog that is no
edit's is asked about (Yes closes it and the edit starts, No keeps it and
nothing is started). With PerViewEdit an edit in another view is not in the
way: both stay.

A box; a page with its view, a section of it, a balloon, two distances A and
B; a sketch. Claims:
  - A in edit, its "theoretically exact" ticked in its panel; B double
    clicked in the tree: B in edit, its panel the one open, no question, A's
    tick kept; B cancelled, the two edits one undo step, which undone takes
    A's tick back;
  - the same with B's label double clicked on the page;
  - the balloon in edit, B double clicked: the balloon's panel gone, B's open;
  - the section in edit, B double clicked: the same;
  - a command's task open (a Python task panel), B double clicked: the
    question; No keeps the task, B not in edit, no "Edit" command left
    open; Yes closes it and B is in edit;
  - the sketch in edit in the 3D view, B double clicked on the page: with
    PerViewEdit on no question, both in edit, each in its own view; with it
    off, the sketch's edit ended without a question and B in edit.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DoubleClickSwitch"
REZ = 10.0
LABEL = QtWidgets.QGraphicsItem.UserType + 107
DIMENSION = QtWidgets.QGraphicsItem.UserType + 106
VIEWPARAMS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")

state = {"done": False, "boxes": [], "answer": "No"}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def panels(cls):
    return [w for w in mw().findChildren(QtWidgets.QWidget)
            if w.isVisible() and w.metaObject().className() == cls]


def press(role):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        button = box.button(role)
        if button is not None and button.isVisible():
            button.click()
            settle(1.5)
            return True
    return False


def watch_boxes():
    """a message box that comes up is read and answered as state["answer"]
    says; what it said is kept"""
    def look():
        w = QtWidgets.QApplication.activeModalWidget()
        if isinstance(w, QtWidgets.QMessageBox):
            state["boxes"].append(w.text() + " " + w.informativeText())
            want = (QtWidgets.QMessageBox.Yes if state["answer"] == "Yes"
                    else QtWidgets.QMessageBox.No)
            button = w.button(want)
            if button is not None:
                button.click()
            else:
                w.done(QtWidgets.QMessageBox.Ok)
    timer = QtCore.QTimer(mw())
    timer.timeout.connect(look)
    timer.start(200)
    return timer


def in_edit(doc):
    vp = FreeCADGui.getDocument(doc.Name).getInEdit()
    return vp.Object.Name if vp is not None else None


def clear(doc):
    """no dialog, no edit, before the next round"""
    for _ in range(3):
        try:
            FreeCADGui.Control.closeDialog()
        except Exception:
            pass
        FreeCADGui.getDocument(doc.Name).resetEdit()
        settle(0.5)
    if doc.HasPendingTransaction:
        doc.commitTransaction()
    del state["boxes"][:]


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def label_of(gv, dim):
    view = dim.References2D[0][0]
    at = QtCore.QPointF(REZ * (float(view.X) + float(dim.X)),
                        -REZ * (float(view.Y) + float(dim.Y)))
    best, found = None, None
    for it in gv.scene().items():
        if it.type() != DIMENSION:
            continue
        for c in it.childItems():
            if c.type() == LABEL:
                d = c.sceneBoundingRect().center() - at
                far = abs(d.x()) + abs(d.y())
                if best is None or far < best:
                    best, found = far, c
    return found


def double_click_on_page(gv, item):
    centre = item.sceneBoundingRect().center()
    gv.centerOn(centre)
    settle(0.5)
    pos = QtCore.QPointF(gv.mapFromScene(centre))
    port = gv.viewport()
    glob_ = QtCore.QPointF(port.mapToGlobal(pos.toPoint()))
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
    for kind, buttons in ((QtCore.QEvent.MouseButtonPress, left),
                          (QtCore.QEvent.MouseButtonRelease, none),
                          (QtCore.QEvent.MouseButtonDblClick, left),
                          (QtCore.QEvent.MouseButtonRelease, none)):
        ev = QtGui.QMouseEvent(kind, pos, glob_, left, buttons, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(port, ev)
        settle(0.05)


def setup():
    doc = FreeCAD.newDocument(DOC)
    doc.UndoMode = 1
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 0, 0)))
    templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                       "Templates", "**", "*A4*Landscape*.svg"), recursive=True)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    if templates:
        tmpl.Template = templates[0]
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 80, 150
    doc.recompute()
    settle(3)
    flat = []
    n = 0
    while True:
        try:
            e = view.getEdgeByIndex(n)
        except Exception:
            break
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if abs(a.y - b.y) < 1e-6 and e.Length > 1e-6:
            flat.append("Edge%d" % n)
        n += 1
    dims = {}
    for name, edge, y in (("A", flat[0], 25), ("B", flat[1], -25)):
        d = doc.addObject("TechDraw::DrawViewDimension", name)
        d.Type = "Distance"
        d.References2D = [(view, edge)]
        d.X, d.Y = 0, y
        page.addView(d)
        dims[name] = d
    # named as the command names one: the section's panel makes its label
    # from a name that starts "SectionView", and OK on any other aborts the
    # process (TaskSectionView::makeSectionLabel, reported apart)
    section = doc.addObject("TechDraw::DrawViewSection", "SectionView")
    page.addView(section)
    section.Source = [box]
    section.BaseView = view
    section.Direction = (0.0, 1.0, 0.0)
    section.SectionNormal = (0.0, 1.0, 0.0)
    section.SectionOrigin = (20.0, 10.0, 5.0)
    section.X, section.Y = 200, 150
    balloon = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
    balloon.SourceView = view
    balloon.OriginX, balloon.OriginY = 10, 5
    balloon.Text = "1"
    balloon.X, balloon.Y = 40, 30
    page.addView(balloon)
    doc.recompute()
    settle(3)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, page, dims, section, balloon, sketch


def dim_to_dim(doc, dims, how):
    a, b = dims["A"], dims["B"]
    clear(doc)
    a.TheoreticalExact = False
    doc.recompute()
    undo_before = doc.UndoCount
    a.ViewObject.doubleClicked()
    settle(2)
    if not check("%s: A in edit, its panel open" % how,
                 in_edit(doc) == "A" and len(panels("TechDrawGui::TaskDimension")) == 1,
                 (in_edit(doc), len(panels("TechDrawGui::TaskDimension")))):
        return
    tick = panels("TechDrawGui::TaskDimension")[0].findChild(QtWidgets.QCheckBox,
                                                              "cbTheoreticallyExact")
    tick.click()
    settle(1)
    check("%s: A ticked theoretically exact in its panel" % how, a.TheoreticalExact)
    if how == "tree":
        b.ViewObject.doubleClicked()
    else:
        gv = page_view()
        item = label_of(gv, b) if gv is not None else None
        if not check("%s: B's label found on the page" % how, item is not None):
            return
        double_click_on_page(gv, item)
    settle(2)
    check("%s: no question" % how, not state["boxes"], state["boxes"])
    shown = panels("TechDrawGui::TaskDimension")
    check("%s: B in edit, its panel the one open" % how,
          in_edit(doc) == "B" and len(shown) == 1, (in_edit(doc), len(shown)))
    check("%s: A's panel not left open without its edit" % how,
          not (in_edit(doc) is None and shown), (in_edit(doc), len(shown)))
    check("%s: A's tick kept" % how, a.TheoreticalExact)
    press(QtWidgets.QDialogButtonBox.Cancel)
    settle(1)
    check("%s: B cancelled, A's edit one undo step" % how,
          doc.UndoCount == undo_before + 1, (undo_before, doc.UndoCount, doc.UndoNames[:3]))
    if doc.UndoCount > undo_before:
        doc.undo()
        doc.recompute()
        settle(1)
    check("%s: that one undo takes A's tick back" % how, not a.TheoreticalExact)


def other_to_dim(doc, dims, obj, cls, what):
    b = dims["B"]
    clear(doc)
    obj.ViewObject.doubleClicked()
    settle(2)
    if not check("%s in edit, its panel open" % what, len(panels(cls)) == 1,
                 (in_edit(doc), len(panels(cls)))):
        return
    b.ViewObject.doubleClicked()
    settle(2)
    check("%s -> B: no question" % what, not state["boxes"], state["boxes"])
    check("%s -> B: its panel gone, B's open, B in edit" % what,
          not panels(cls) and len(panels("TechDrawGui::TaskDimension")) == 1
          and in_edit(doc) == "B",
          (len(panels(cls)), len(panels("TechDrawGui::TaskDimension")), in_edit(doc)))


class NonEdit:
    """a command's task: a dialog that is no edit's"""

    def __init__(self):
        self.form = QtWidgets.QLabel("A command's task")
        self.form.setObjectName("R315NonEdit")

    def accept(self):
        FreeCADGui.Control.closeDialog()
        return True

    def reject(self):
        FreeCADGui.Control.closeDialog()
        return True


def non_edit(doc, dims):
    b = dims["B"]
    for answer in ("No", "Yes"):
        clear(doc)
        FreeCADGui.Control.showDialog(NonEdit())
        settle(1)
        task = [w for w in mw().findChildren(QtWidgets.QLabel, "R315NonEdit") if w.isVisible()]
        if not check("a command's task open (%s)" % answer, len(task) == 1):
            continue
        state["answer"] = answer
        b.ViewObject.doubleClicked()
        settle(2)
        asked = [t for t in state["boxes"] if "already open" in t]
        check("command's task, B double clicked: the question asked (%s)" % answer,
              len(asked) == 1, state["boxes"])
        task = [w for w in mw().findChildren(QtWidgets.QLabel, "R315NonEdit") if w.isVisible()]
        if answer == "No":
            check("No: the task kept, B not in edit, no Edit command left open",
                  len(task) == 1 and in_edit(doc) is None and not doc.HasPendingTransaction,
                  (len(task), in_edit(doc), doc.HasPendingTransaction))
        else:
            check("Yes: the task closed, B in edit",
                  not task and in_edit(doc) == "B", (len(task), in_edit(doc)))
    state["answer"] = "No"


def per_view(doc, page, dims, sketch, on):
    tag = "PerViewEdit %s" % ("on" if on else "off")
    b = dims["B"]
    clear(doc)
    VIEWPARAMS.SetBool("PerViewEdit", on)
    gdoc = FreeCADGui.getDocument(doc.Name)
    v3d = gdoc.mdiViewsOfType("Gui::View3DInventor")
    vpage = gdoc.mdiViewsOfType("TechDrawGui::MDIViewPage")
    if not check("%s: a 3D view and the page's view, two views" % tag,
                 v3d and vpage and v3d[0] != vpage[0], (len(v3d), len(vpage))):
        return
    mw().setActiveWindow(v3d[0])
    settle(1)
    gdoc.setEdit(sketch)
    settle(2)
    if not check("%s: the sketch in edit in the 3D view" % tag, in_edit(doc) == "Sketch",
                 in_edit(doc)):
        return
    mw().setActiveWindow(vpage[0])
    settle(1)
    b.ViewObject.doubleClicked()
    settle(2)
    check("%s: no question" % tag, not state["boxes"], state["boxes"])
    check("%s: B in edit on the page" % tag, in_edit(doc) == "B", in_edit(doc))
    mw().setActiveWindow(v3d[0])
    settle(1)
    sketch_on = in_edit(doc) == "Sketch"
    if on:
        check("%s: the sketch's edit goes on in its view" % tag, sketch_on, in_edit(doc))
    else:
        check("%s: the sketch's edit ended, as the next edit ends one" % tag, not sketch_on,
              in_edit(doc))
    mw().setActiveWindow(vpage[0])
    settle(0.5)


def run():
    timer = None
    had_per_view = VIEWPARAMS.GetBool("PerViewEdit", False)
    try:
        timer = watch_boxes()
        doc, page, dims, section, balloon, sketch = setup()
        note("INFO step mode %s, per-view %s" % (
            VIEWPARAMS.GetBool("EditStepEachChange", True), had_per_view))
        dim_to_dim(doc, dims, "tree")
        dim_to_dim(doc, dims, "page")
        other_to_dim(doc, dims, balloon, "TechDrawGui::TaskBalloon", "balloon")
        other_to_dim(doc, dims, section, "TechDrawGui::TaskSectionView", "section")
        non_edit(doc, dims)
        per_view(doc, page, dims, sketch, True)
        per_view(doc, page, dims, sketch, False)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        VIEWPARAMS.SetBool("PerViewEdit", had_per_view)
        if timer is not None:
            timer.stop()
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
