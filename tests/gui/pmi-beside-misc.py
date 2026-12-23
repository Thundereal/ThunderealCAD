"""A body's PMI group stands beside Misc in the tree, and nothing is listed twice.

The user, 2026-12-23, their first dimension: "why put pmi group under misc group. it should
along side misc group. in addition, while the three features appear under pmi group in the tree
view, they also appear under misc group as well, i.e. duplicated tree items" (register 973).

A Body with its automatic groups and a box; two of the box's corners picked and PMI_Dimension
run. Claims, read from the tree as it is shown, every item expanded:

  - the dimension, and each object the annotation set holds, has one item, under the set's;
  - the set's item is the body's own child, right below Misc's;
  - Misc's item has none of them, and still takes what is Misc's (a VarSet);
  - undo takes the annotation set out of the tree, redo puts it back in the same place.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def body_item(label):
    """The body's item in the document tree, and all below it made"""
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        found = tree.findItems(label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0)
        if found and tree.isVisible():
            for _ in range(4):
                tree.expandAll()
                settle(0.3)
            return tree.findItems(label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0)[0]
    return None


def paths(item, above=()):
    """The labels from the body down to each item below it"""
    out = []
    for i in range(item.childCount()):
        child = item.child(i)
        path = above + (child.text(0),)
        out.append(path)
        out += paths(child, path)
    return out


def tree_of(body):
    item = body_item(body.Label)
    return paths(item) if item else []


def ends(tree, label):
    return [p for p in tree if p[-1] == label]


def body():
    Gui.activateWorkbench("PartDesignWorkbench")
    doc = App.newDocument("PMIBesideMisc")
    doc.UndoMode = 1
    part = doc.addObject("PartDesign::Body", "Body")
    part.setAutoAuxGroup(True)
    box = part.newObject("PartDesign::AdditiveBox", "Box")
    part.newObject("App::VarSet", "Values")
    doc.recompute()
    settle(1)
    before = tree_of(part)
    check("the state: Misc has the variable set", ends(before, "Values") == [("Misc", "Values")],
          before)

    Gui.Selection.clearSelection()
    for vertex in ("Vertex5", "Vertex7"):
        Gui.Selection.addSelection(doc.Name, part.Name, "%s.%s" % (box.Name, vertex))
    Gui.runCommand("PMI_Dimension")
    settle(1.5)
    sets = [o for o in doc.Objects if o.TypeId == "PMI::AnnotationSet"]
    dims = [o for o in doc.Objects if o.TypeId == "PMI::Dimension"]
    if not check("a dimension is made, in one annotation set", len(sets) == len(dims) == 1,
                 [o.TypeId for o in doc.Objects]):
        return

    def claims(when):
        tree = tree_of(part)
        note("INFO %s: %s" % (when, [" > ".join(p) for p in tree]))
        label = sets[0].Label
        check("%s: the set's item is the body's own" % when, ends(tree, label) == [(label,)],
              ends(tree, label))
        top = [p[0] for p in tree if len(p) == 1]
        check("%s: ... right below Misc's" % when,
              label in top and top.index(label) == top.index("Misc") + 1, top)
        for obj in sets[0].Group:
            check("%s: %s is listed once, under it" % (when, obj.TypeId),
                  ends(tree, obj.Label) == [(label, obj.Label)], ends(tree, obj.Label))
        misc = [p[-1] for p in tree if len(p) > 1 and p[0] == "Misc"]
        check("%s: Misc has the variable set only" % when, misc == ["Values"], misc)

    claims("made")
    doc.undo()
    settle(1)
    check("undone: the tree is as before", tree_of(part) == before, tree_of(part))
    doc.redo()
    settle(1)
    sets[:] = [o for o in doc.Objects if o.TypeId == "PMI::AnnotationSet"]
    if check("redone: the set is back", len(sets) == 1):
        claims("redone")


def run():
    try:
        body()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
