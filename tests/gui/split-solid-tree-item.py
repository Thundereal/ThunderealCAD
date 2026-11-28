"""A PartDesign::Split's solid is found in the tree under its Split when a
selection names it through the Body (8ce366738c, the case its dependency
direction was turned for).

The tree shows a Split's solids under the Split, while a selection path from
the Body names a solid directly: Body.Split_i1. The item is found through the
Split, which DocumentItem::findItem's fallback looked for in the solid's
in-list only -- that is, only while the Split's link to its solids is one the
graph sees. Claims:
  - Body.Split_i1. selects Split_i1's own item, and it is under the Split's
    item;
  - the same for the other solid;
  - and nothing else is selected.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part  # noqa: F401
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def tree():
    """the model tree"""
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if w.metaObject().className() == "Gui::TreeWidget" and w.isVisible():
            return w
    return None


def selected():
    """(item text, parent item text) of what the tree has selected"""
    w = tree()
    out = []
    # each parent taken once and held: a second parent() call returned a
    # wrapper whose C++ item was already gone (PySide)
    items = list(w.selectedItems()) if w else []
    for it in items:
        parent = it.parent()
        out.append((it.text(0), parent.text(0) if parent is not None else None))
    return out


def build():
    doc = FreeCAD.newDocument("SplitTree")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Block")
    box.Length = box.Width = box.Height = 10
    plane = doc.addObject("Part::Plane", "Cutter")
    plane.Length = plane.Width = 20
    plane.Placement = FreeCAD.Placement(FreeCAD.Vector(4, -5, 15),
                                        FreeCAD.Rotation(FreeCAD.Vector(0, 1, 0), 90))
    doc.recompute()
    tool = body.newObject("PartDesign::SubShapeBinder", "CutterBinder")
    tool.Support = [(plane, "")]
    doc.recompute()
    split = body.newObject("PartDesign::Split", "Split")
    split.Mode = "Split"
    split.Tools = [tool]
    doc.recompute()
    pump(0.5)
    return doc, split


def run():
    try:
        doc, split = build()
        solids = split.Solids
        check("the split made two solids", len(solids) == 2, [s.Name for s in solids])
        for solid in solids:
            FreeCADGui.Selection.clearSelection()
            pump(0.2)
            FreeCADGui.Selection.addSelection(doc.Name, "Body", solid.Name + ".")
            pump(0.5)
            got = selected()
            check("Body.%s. selects its item, under the Split's" % solid.Name,
                  (solid.Label, split.Label) in got, got)
            check("... and nothing else", len(got) == 1, got)
        # the full path, through the Split, as before
        FreeCADGui.Selection.clearSelection()
        pump(0.2)
        FreeCADGui.Selection.addSelection(doc.Name, "Body", "Split.%s." % solids[1].Name)
        pump(0.5)
        got = selected()
        check("Body.Split.%s. selects it too" % solids[1].Name,
              got == [(solids[1].Label, split.Label)], got)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCADGui.Selection.clearSelection()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
