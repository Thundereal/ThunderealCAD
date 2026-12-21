"""The tree makes the items of many new objects in slices, not in one turn (register 840).

The tree view makes the items of new objects when its update runs, every
object announced since the last one. After a progressive load that was the
whole document in one turn: 0.46 s for 18,000 objects on dell, 0.6-0.77 s
on a Mac.

What is done: GT_OBJECTS empty Part features are made, then 200 more and a
group made last that holds them, so that the children come before their
parent; the document is saved, closed and opened again. The open is what
this measures: a progressive load makes no transaction, and when its drain
ends the tree has every object to make, through its own timer. (A script
making them would not do: the transaction a script's edits close -- an
implicit one too -- makes the tree settle its structure synchronously, on
purpose, docs/TransactionLogJournal.md sec 30.8.) Then, on the open
document:
  - a further batch made with one object selected, then a link command
    asked whether it is active, which makes the tree catch up there and
    then (TreeWidget::getSelection) -- a synchronous flush.
The Tree log (Log level) says when each update pass begins and ends.

What is asserted:
  - no tree update pass takes 100 ms or more;
  - in the end the tree has an item for every object: the features at the
    document's top level, the group's 200 children under it and not at the
    top level;
  - right after the synchronous flush, every object of that batch has its
    item.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Before the change, on dell: one pass makes most of the items, 0.136 s for
8000 objects.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
OBJECTS = int(os.environ.get("GT_OBJECTS", "8000"))
CHILDREN = 200
LATER = 2000
BOUND = 0.100


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.003)


class Passes:
    """The tree's update passes, timed from its log lines."""

    def __init__(self):
        self.begin = None
        self.spans = []

    def __call__(self, notifier, msg, level):
        if "begin update status" in msg:
            self.begin = time.monotonic()
        elif "done update status" in msg and self.begin is not None:
            self.spans.append(time.monotonic() - self.begin)
            self.begin = None


def counts(doc, group):
    """The document's top-level row count and the group's child row count,
    read through the tree's model: QModelIndex values, not item wrappers --
    PySide reuses a QTreeWidgetItem wrapper by address, and one kept or
    looked up across the tree's changes names an item already deleted."""
    tree = tree_widget()
    if tree is None:
        return -1, -1
    model = tree.model()
    root = QtCore.QModelIndex()
    for i in range(model.rowCount(root)):
        app = model.index(i, 0, root)
        for j in range(model.rowCount(app)):
            d = model.index(j, 0, app)
            text = str(model.data(d) or "")
            # the label, with " *" after it while the document is modified
            if text == doc.Label or text.startswith(doc.Label + " "):
                kids = -1
                if group is not None:
                    for k in range(model.rowCount(d)):
                        g = model.index(k, 0, d)
                        if str(model.data(g) or "") == group.Label:
                            kids = model.rowCount(g)
                return model.rowCount(d), kids
    return -1, -1


def tree_widget():
    trees = [t for t in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget)
             if t.metaObject().className() == "Gui::TreeWidget"]
    return trees[0] if trees else None


def run():
    FreeCAD.setLogLevel("Tree", "Log")
    passes = Passes()
    FreeCAD.Console.AttachObserver(passes)
    try:
        doc = FreeCAD.newDocument("Slices")
        pump(1.0)
        tree = tree_widget()
        if not check("the tree is found", tree is not None):
            return
        for i in range(OBJECTS):
            doc.addObject("Part::Feature", "F")
        children = [doc.addObject("Part::Feature", "Child") for i in range(CHILDREN)]
        group = doc.addObject("App::DocumentObjectGroup", "Group")
        group.Group = children
        doc.recompute()
        path = os.path.join(OUT, "slices.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        pump(2.0)
        passes.spans = []
        doc = FreeCAD.openDocument(path)
        group = doc.getObject("Group")
        children = group.Group
        end = time.monotonic() + 120
        while time.monotonic() < end:
            pump(0.2)
            if counts(doc, None)[0] >= OBJECTS + 1:
                break
        pump(1.0)
        longest = max(passes.spans) if passes.spans else 0.0
        note("INFO %d objects and a group of %d opened: %d update passes, longest %.3f s"
             % (OBJECTS, CHILDREN, len(passes.spans), longest))
        check("no tree update pass takes %d ms or more" % (BOUND * 1e3), longest < BOUND,
              "longest %.3f s" % longest)
        tops, kids = counts(doc, group)
        check("every feature has its item at the document's top level, the group's children"
              " none", tops == OBJECTS + 1, "%d top-level items, %d expected" % (tops, OBJECTS + 1))
        check("the group holds its %d children" % CHILDREN, kids == CHILDREN, kids)

        # a synchronous flush: a selection, a batch pending, a link command asked
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, children[0].Name)
        before = counts(doc, None)[0]
        for i in range(LATER):
            doc.addObject("Part::Feature", "L")
        FreeCADGui.Command.get("Std_LinkReplace").isActive()
        after = counts(doc, None)[0]
        check("right after a synchronous flush every object of the batch has its item",
              after == before + LATER, "%d items, %d expected" % (after, before + LATER))
        FreeCADGui.Selection.clearSelection()
    finally:
        FreeCAD.Console.DetachObserver(passes)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
