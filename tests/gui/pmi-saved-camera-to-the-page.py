"""A PMI view's camera saved again, and the page drawn from it brought after it

The user: "when pmi view re-saved camera angle, why techdraw sync pmi views command does
not work". It was greyed but for a selected page or a drawing view on it (register 1322).
A box, two PMI views of it, a page of each:
  - the camera turned and saved by the tree's menu, Sync PMI Views is offered with nothing
    selected, the 3D view in front: both pages' views look as saved;
  - with a PMI view selected: its own only;
  - with a page in front, nothing selected: that page's only;
  - with nothing to sync in the document it is grey;

  scripts/gui-test.sh tests/gui/pmi-saved-camera-to-the-page.py /tmp/pmi-saved-camera
"""
import os
import runpy

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

V = App.Vector
SYNC = "TechDraw_SyncPMIViews"
shared = runpy.run_path(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "pmi-save-camera-while-active.py"),
    {"HELPERS_ONLY": True})
check, pump, three, turned, box_with_views, SLANT, FRONT = (
    shared[name] for name in (
        "check", "pump", "three", "turned", "box_with_views", "SLANT", "FRONT"))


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


QtCore.QTimer.singleShot(1500, lambda: shared["start"](run))
