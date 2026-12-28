# SPDX-License-Identifier: LGPL-2.1-or-later
"""An object the tree shows at several places, none nearer to the root than another, is taken at
the first of them from the top (register 1336).

With nothing selected, an edit of such an object, and a selection of it by its name alone, take
one of its places in the tree. It was the one whose item had the lowest address: another one from
one start of the program to the next.
Claims, for boxes that eight groups show, in DOCS documents, the groups made in an order that is
not the tree's:
  1. checkTopParent() takes the group that stands first in the tree;
  2. so does an edit;
  3. so does a selection by the box's name alone: its row there is the one lit;
  4. an object in a part, the part itself in all the groups: the first group too;
  5. a place nearer to the root goes before all of those;
  6. the current item goes before the first, and a selected one too;
  7. the groups put in another order in the tree, no item made anew: the first is the new first.

Usage: scripts/gui-test.sh tests/gui/tree-first-of-equals.py <outdir>
"""

import os
import random
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GROUPS = 8
DOCS = 6
random.seed(1336)


def note(text):
    with open(RESULT, "a", encoding="utf-8") as out:
        out.write(text + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | %s" % (detail,) if detail != "" else ""))
    return good


def settle(seconds=0.2):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec_()


def tree():
    for one in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if one.metaObject().className() == "Gui::TreeWidget":
            return one
    raise RuntimeError("no tree")


def nothing():
    """Nothing selected, and no item the current one"""
    FreeCADGui.Selection.clearSelection()
    settle()
    tree().setCurrentItem(None)


def at(doc, *labels):
    """The row reached by these labels from a document's; by the model, as an item held
    in Python may be gone when the tree has filled another"""
    model = tree().model()
    index = model.index(0, 0)
    for label in (doc.Label,) + labels:
        tree().expand(index)
        settle(0.05)
        texts = [model.index(i, 0, index).data() for i in range(model.rowCount(index))]
        row = next((i for i, text in enumerate(texts)
                    if text == label or (label == doc.Label and text.startswith(label))), None)
        if row is None:
            raise RuntimeError("no row %s among %s" % (label, texts))
        index = model.index(row, 0, index)
    return index


def groups_from_the_top(doc):
    index = at(doc, "Holder")
    tree().expand(index)
    settle(0.05)
    return [tree().model().index(i, 0, index).data()
            for i in range(tree().model().rowCount(index))]


def taken(obj):
    """The group an object is taken in"""
    parent, sub = FreeCADGui.Selection.checkTopParent(obj)
    names = [parent.Name] + sub.split(".")
    return next((n for n in names if n.startswith("G")), None)


def model(index):
    """Eight groups in a holder, with a box and a part with a box in it"""
    doc = FreeCAD.newDocument("Equals%d" % index)
    box = doc.addObject("Part::Box", "Box")
    part = doc.addObject("App::Part", "Holds")
    inner = doc.addObject("Part::Box", "Inner")
    part.addObject(inner)
    groups = []
    for i in range(GROUPS):
        group = doc.addObject("App::LinkGroup", "G%d" % i)
        group.ElementList = [box, part]
        groups.append(group)
        if index % 2:
            settle(0.05)  # Each one's items made by themselves
    order = list(groups)
    if index == 0:
        order.reverse()
    elif index > 1:
        random.shuffle(order)
    holder = doc.addObject("App::LinkGroup", "Holder")
    holder.ElementList = order
    doc.recompute()
    settle(0.5)
    return doc, box, inner, groups, holder


def edited(doc, box):
    gdoc = FreeCADGui.getDocument(doc.Name)
    gdoc.setEdit(box.Name)
    settle()
    info = gdoc.InEditInfo
    gdoc.resetEdit()
    settle()
    if not info:
        return None
    names = [info[0].Name] + info[1].split(".")
    return next((n for n in names if n.startswith("G")), None)


def lit():
    """The groups with a selected row right under them"""
    return sorted(i.parent().data() for i in tree().selectionModel().selectedRows())


def run(index):
    doc, box, inner, groups, holder = model(index)
    tag = "%s: " % doc.Name
    names = groups_from_the_top(doc)
    if not check(tag + "the instrument: the tree has the groups in the holder's order",
                 names == [g.Label for g in holder.ElementList] and len(names) == GROUPS, names):
        return
    for name in names:
        tree().expand(at(doc, "Holder", name, "Holds"))
    settle()
    first = names[0]
    nothing()
    check(tag + "1 the first in the tree", taken(box) == first, (taken(box), names))
    nothing()
    check(tag + "2 an edit too", edited(doc, box) == first, (edited(doc, box), first))
    nothing()
    FreeCADGui.Selection.addSelection(doc.Name, box.Name)
    settle()
    check(tag + "3 a selection by its name too", lit() == [first], (lit(), first))
    nothing()
    check(tag + "4 a box in a part in all of them too", taken(inner) == first,
          (taken(inner), first))
    # the current one, and a selected one
    fifth = names[5]
    nothing()
    tree().selectionModel().setCurrentIndex(at(doc, "Holder", fifth, "Box"),
                                            QtCore.QItemSelectionModel.NoUpdate)
    check(tag + "6 the current one goes before it", taken(box) == fifth,
          (taken(box), fifth))
    nothing()
    FreeCADGui.Selection.addSelection(doc.Name, holder.Name, names[3] + ".Box.")
    settle()
    tree().setCurrentItem(None, 0, QtCore.QItemSelectionModel.NoUpdate)
    check(tag + "6 a selected one goes before it", taken(box) == names[3], (taken(box), names[3]))
    # another order, the same items
    nothing()
    holder.ElementList = list(reversed(holder.ElementList))
    doc.recompute()
    settle(0.5)
    again = groups_from_the_top(doc)
    check(tag + "7 the instrument: the tree has the new order", again == names[::-1], again)
    nothing()
    check(tag + "7 the new first", taken(box) == again[0], (taken(box), again))
    # a group beside the holder: nearer to the root
    beside = doc.addObject("App::LinkGroup", "GNear")
    beside.ElementList = [box]
    doc.recompute()
    settle(0.5)
    at(doc, "GNear", "Box")  # Its row is made when the group is opened
    nothing()
    check(tag + "5 a place nearer to the root goes before", taken(box) == "GNear", taken(box))
    FreeCAD.closeDocument(doc.Name)


def main():
    try:
        for index in range(DOCS):
            run(index)
    except Exception:
        note("FAIL no exception | " + traceback.format_exc().replace("\n", " / "))
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    FreeCADGui.getMainWindow().close()


QtCore.QTimer.singleShot(1000, main)
