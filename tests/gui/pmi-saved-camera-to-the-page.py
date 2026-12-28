"""A PMI view's camera saved again, and the page drawn from it brought after it

The user: "when pmi view re-saved camera angle, why techdraw sync pmi views command does
not work". It was greyed but for a selected page or a drawing view on it (register 1322).
A box, two PMI views of it, a page of each:
  - the camera turned and saved by the tree's menu, Sync PMI Views is offered with nothing
    selected, the 3D view in front: both pages' views look as saved;
  - with a PMI view selected: its own only;
  - with a page in front, nothing selected: that page's only;
  - with nothing to sync in the document it is grey;
  - a PMI view cut open after: its drawing is a section in the same place, and the user is
    asked before a balloon of theirs on the old one goes, which No leaves as it is;

  scripts/gui-test.sh tests/gui/pmi-saved-camera-to-the-page.py /tmp/pmi-saved-camera
"""
import os
import runpy

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

V = App.Vector
SYNC = "TechDraw_SyncPMIViews"
shared = runpy.run_path(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "pmi-save-camera-while-active.py"),
    {"HELPERS_ONLY": True})
check, pump, three, turned, box_with_views, SLANT, FRONT = (
    shared[name] for name in (
        "check", "pump", "three", "turned", "box_with_views", "SLANT", "FRONT"))


def own_label(text):
    return "Own" in text


def follows(drawing):
    r = drawing.PMIView.Camera.Rotation
    return (drawing.Direction.isEqual(r.multVec(V(0, 0, 1)), 1e-5)
            and drawing.XDirection.isEqual(r.multVec(V(1, 0, 0)), 1e-5))


def sync():
    command = Gui.Command.get(SYNC)
    offered = command.isActive()
    if offered:
        Gui.runCommand(SYNC)
        pump(80)
    return offered


def run():
    import TechDrawPMI

    Gui.activateWorkbench("TechDrawWorkbench")
    doc, pviews = box_with_views("One", "Two")
    check("with nothing to sync the command is grey", not Gui.Command.get(SYNC).isActive())
    pages, drawings = zip(*[(p, d) for p, (d,) in
                            (TechDrawPMI.pageFromViews([v]) for v in pviews)])
    pump(60)
    if not check("precondition: a page of each, looking as it does",
                 all(follows(d) for d in drawings)):
        return

    check("precondition: saved by the tree's menu",
          all([turned(doc, v, SLANT) for v in pviews]), [v.Camera for v in pviews])
    check("the pages' views do not follow by themselves", not any(follows(d) for d in drawings))
    check("nothing selected, the 3D view in front: it is offered and all follow",
          sync() and all(follows(d) for d in drawings), [d.Direction for d in drawings])

    for v in pviews:
        turned(doc, v, FRONT)
    Gui.Selection.addSelection(pviews[0])
    check("a PMI view selected: its own drawing follows, the other not",
          sync() and [follows(d) for d in drawings] == [True, False],
          [d.Direction for d in drawings])
    Gui.Selection.clearSelection()

    turned(doc, pviews[0], SLANT)
    pages[1].ViewObject.show()
    pump()
    check("a page in front, nothing selected: its own follows, the other not",
          sync() and [follows(d) for d in drawings] == [False, True],
          [d.Direction for d in drawings])

    page, old, name = pages[1], drawings[1], drawings[1].Name
    place, label = (old.X.Value, old.Y.Value), old.Label
    own = doc.addObject("TechDraw::DrawViewBalloon", "Own")
    own.SourceView = old
    page.addView(own)
    pviews[1].Clip = True
    pviews[1].ClipPlane = App.Placement(V(30, 20, 10), FRONT)
    doc.recompute()
    pump()
    for answer in ("No", "Yes"):
        asked = []

        def reply():
            box = QtWidgets.QApplication.activeModalWidget()
            if isinstance(box, QtWidgets.QMessageBox):
                asked.append(box.text())
                box.button(getattr(QtWidgets.QMessageBox, answer)).click()

        steps = doc.UndoCount
        QtCore.QTimer.singleShot(700, reply)
        sync()
        pump(150)
        views = [v for v in page.Views if getattr(v, "PMIView", None) == pviews[1]]
        check("%s: it asked, naming the balloon" % answer, len(asked) == 1 and own_label(asked[0]),
              asked)
        if answer == "No":
            check("No: all is as it was", views == [old] and doc.getObject("Own") is not None
                  and doc.UndoCount == steps, (views, doc.UndoCount - steps))
    check("Yes: a section in the old one's place, by its name",
          len(views) == 1 and views[0].isDerivedFrom("TechDraw::DrawViewSection")
          and (views[0].X.Value, views[0].Y.Value) == place and views[0].Label == label
          and views[0].BaseView in page.Views and views[0].isValid()
          and doc.getObject(name) is None and doc.getObject("Own") is None,
          [(v.TypeId, v.Label, v.X, v.Y, v.getStatusString()) for v in views])
    base = views[0].BaseView
    low, high = (base.Y.Value + side * 40 * base.getScale() / 2 for side in (-1, 1))
    check("its base view beside it, on the sheet",
          0 < low and high < page.Template.Height.Value
          and abs(base.Y.Value - views[0].Y.Value) > 30 * base.getScale(),
          (low, high, page.Template.Height, base.getScale()))
    check("in one undo step", doc.UndoCount == steps + 1, doc.UndoNames[:3])
    Gui.getMainWindow().grab().save(os.path.join(os.environ["GT_OUT"], "section.png"))
    doc.undo()
    pump(100)
    check("undone, the old one is back with the balloon",
          doc.getObject(name) is not None and doc.getObject("Own") is not None
          and doc.getObject("Own").SourceView == doc.getObject(name))


QtCore.QTimer.singleShot(1500, lambda: shared["start"](run))
