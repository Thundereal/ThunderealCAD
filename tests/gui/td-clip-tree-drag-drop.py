"""Dragging a view onto a clip in the tree puts it in the clip; dragging it out
takes it out (register 539).

The clip's view provider had no dragObject or dropObject of its own: a drop
on the clip was accepted and went to the page's drop, so the view was only
re-added to the page, and a drag out of the clip left the view in it.
Upstream has both since dfb4afb3af ("Enable drag and drop to and from clip
groups", 2024-03-20), which never reached this tree.

The tree's own drag and drop cannot be driven on the hidden desktop (a QDrag
runs its own event loop), so this does what the tree does: one transaction
named as the tree names it ("Drop object"), and the view providers' calls
inside it -- dropObject on the clip for a drop onto it; dragObject on the clip,
then dropObject on the page, for a drag out of it onto the page.

Claims, a part's view and a clip on a default page:
  - the clip accepts the view (canDropObject);
  - a drop onto the clip: the view is in the clip's Views, one undo step;
    Undo empties the clip and puts the view's X/Y back;
  - a drag out onto the page: the clip is empty, the view still on the page,
    one undo step; Undo puts it back in the clip;
  - the dragged-out view is where Remove from Clip Group puts it.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def where(tag, view, clip):
    note("  at %s: view %s, %s; clip %s, %s; clip.Views %s" % (
        tag, view.X.Value, view.Y.Value, clip.X.Value, clip.Y.Value, [o.Name for o in clip.Views]))


def as_tree(doc, calls):
    """the calls in one transaction, as the tree's drop opens one"""
    doc.openTransaction("Drop object")
    try:
        for c in calls:
            c()
    finally:
        doc.commitTransaction()
    doc.recompute()
    settle(1.0)


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("ClipDrag")
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        FreeCADGui.runCommand("TechDraw_PageDefault")
        settle(1.0)
        page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
        doc.openTransaction("Setup")
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.X, view.Y = 60, 60
        clip = doc.addObject("TechDraw::DrawViewClip", "Clip")
        page.addView(clip)
        doc.commitTransaction()
        doc.recompute()
        settle(1.0)
        cvp, pvp = clip.ViewObject, page.ViewObject
        check("setup: the view on the page at 60, 60; the clip empty, on the page",
              view in page.Views and clip in page.Views and not clip.Views,
              ([o.Name for o in page.Views], [o.Name for o in clip.Views]))

        check("the clip accepts the view", cvp.canDropObject(view) is True,
              cvp.canDropObject(view))
        where("before the drop", view, clip)
        undo0 = len(doc.UndoNames)
        as_tree(doc, [lambda: cvp.dropObject(view)])
        where("after the drop", view, clip)
        check("a drop onto the clip: the view is in the clip",
              [o.Name for o in clip.Views] == ["View"], [o.Name for o in clip.Views])
        check("and still on the page", view in page.Views, [o.Name for o in page.Views])
        added = doc.UndoNames[:len(doc.UndoNames) - undo0]
        check("one undo step", added == ["Drop object"], added)
        where("before Undo of the drop", view, clip)
        FreeCADGui.runCommand("Std_Undo")
        settle(1.0)
        where("after Undo of the drop", view, clip)
        check("Undo: the clip is empty and the view back at 60, 60",
              not clip.Views and (view.X.Value, view.Y.Value) == (60.0, 60.0),
              ([o.Name for o in clip.Views], view.X.Value, view.Y.Value))

        FreeCADGui.runCommand("Std_Redo")
        settle(1.0)
        check("Redo: in the clip again", [o.Name for o in clip.Views] == ["View"],
              [o.Name for o in clip.Views])
        where("before the drag out", view, clip)
        undo0 = len(doc.UndoNames)
        as_tree(doc, [lambda: cvp.dragObject(view), lambda: pvp.dropObject(view)])
        check("a drag out of the clip onto the page: the clip is empty",
              not clip.Views, [o.Name for o in clip.Views])
        check("and the view is on the page", view in page.Views, [o.Name for o in page.Views])
        added = doc.UndoNames[:len(doc.UndoNames) - undo0]
        check("one undo step", added == ["Drop object"], added)
        dragged = (view.X.Value, view.Y.Value)
        FreeCADGui.runCommand("Std_Undo")
        settle(1.0)
        check("Undo: the view is in the clip again", [o.Name for o in clip.Views] == ["View"],
              [o.Name for o in clip.Views])

        # the menu's way out, for comparison: the view should land in the same place
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(view)
        where("before Remove", view, clip)
        FreeCADGui.runCommand("TechDraw_ClipGroupRemove")
        settle(1.0)
        removed = (view.X.Value, view.Y.Value)
        check("dragged out, the view is where Remove from Clip Group puts it",
              not clip.Views and dragged == removed, (dragged, removed))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
