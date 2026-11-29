# SPDX-License-Identifier: LGPL-2.1-or-later
"""An object shown in several places in the tree is found under the parent its
selection names.

DocumentItem::findItem() and findItemInList() found an object's item among a
parent's children by walking them; they now look it up among the object's own
items (childItemsOf(), through ObjectMap) when the parent has more children
than there are candidates. An object has one item per place it shows, so the
lookup has to pick the one under the right parent. Claims, with sync on:
  - X in a group G1, and G1 linked twice from a Part P (L1, L2), shows three
    items of X: under G1, under L1 and under L2;
  - a selection of G1.X. selects exactly one item of X, under G1;
  - P.L1.X. exactly one, under L1; P.L2.X. exactly one, under L2;
  - both link paths at once select those two, no third.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def tree():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if w.metaObject().className() == "Gui::TreeWidget" and w.isVisible():
            return w
    return None


def items_of(w, label):
    """(its parent's label, whether it is selected) for every item labelled so,
    read during the walk, while the walked items are held (a PySide wrapper let
    go of loses its item); a link's item reads "L1(G1)", its own label first"""
    out = []
    held = []
    pending = [w.topLevelItem(i) for i in range(w.topLevelItemCount())]
    held.extend(pending)
    while pending:
        it = pending.pop()
        if it.text(0) == label:
            parent = it.parent().text(0).split("(")[0] if it.parent() else None
            out.append((parent, it.isSelected()))
        kids = [it.child(i) for i in range(it.childCount())]
        held.extend(kids)
        pending.extend(kids)
    return out


def select(doc, pairs):
    FreeCADGui.Selection.clearSelection()
    pump(0.3)
    for root, sub in pairs:
        FreeCADGui.Selection.addSelection(doc.Name, root, sub)
    pump(0.8)


def run():
    try:
        tp = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TreeView")
        tp.SetBool("SyncSelection", True)
        tp.SetInt("SelectionTimeout", 1)
        doc = FreeCAD.newDocument("TreeFindUnderParent")
        g1 = doc.addObject("App::DocumentObjectGroup", "G1")
        x = doc.addObject("Part::Box", "X")
        g1.addObject(x)
        part = doc.addObject("App::Part", "P")
        for name in ("L1", "L2"):
            link = doc.addObject("App::Link", name)
            link.LinkedObject = g1
            part.addObject(link)
        doc.recompute()
        pump(1.0)
        w = tree()
        if not check("the tree is shown", w is not None):
            return
        w.expandAll()
        pump(0.5)
        where = sorted(p for p, _ in items_of(w, "X"))
        check("X shows under G1, L1 and L2", where == ["G1", "L1", "L2"], where)

        for pairs, want, name in (
            ([("G1", "X.")], ["G1"], "G1.X. selects one item of X, under G1"),
            ([("P", "L1.X.")], ["L1"], "P.L1.X. selects one item of X, under L1"),
            ([("P", "L2.X.")], ["L2"], "P.L2.X. selects one item of X, under L2"),
            (
                [("P", "L1.X."), ("P", "L2.X.")],
                ["L1", "L2"],
                "both link paths select those two items of X, no third",
            ),
        ):
            select(doc, pairs)
            got = sorted(p for p, selected in items_of(w, "X") if selected)
            check(name, got == want, got)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
