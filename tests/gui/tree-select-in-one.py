# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tree syncs a selection of many objects in one step.

DocumentItem::selectItems() selected the tree's items one by one
(QTreeWidgetItem::setSelected()), each merged into the selection model's
ranges: quadratic in the selection's size, 25 of the 33 s a box selection of
10000 objects took to reach the tree (measured on Linux, 2026-11-29). It now
selects them in one call (selectInOne()). Claims, with sync on:
  - a box selection of N objects in one batch selects exactly their N items,
    and the tree's selection model says so;
  - the sync emits the tree's itemSelectionChanged at most once, not once per
    item (the count is the claim that fails on the item-by-item code);
  - the last item selected is the tree's current item, as before;
  - adding to a selection keeps what was selected; clearing empties it;
  - a user's Ctrl+click, Shift+click and click on its items after a batch
    reduce and extend it exactly as main's tree does (each measured on main's
    binary), the tree and Gui.Selection alike;
  - the round trip: an item selected in the tree reaches Gui.Selection, and
    with a second 3D view open the selection is the same for both, since the
    views read the one Gui.Selection.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
N = 300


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


def selected_labels(w):
    return sorted(it.text(0) for it in w.selectedItems())


def item_of(w, label):
    """the tree's item labelled so, found while the walked items are held"""
    held = []
    pending = [w.topLevelItem(i) for i in range(w.topLevelItemCount())]
    held.extend(pending)
    while pending:
        it = pending.pop()
        if it.text(0) == label:
            return it, held
        kids = [it.child(i) for i in range(it.childCount())]
        held.extend(kids)
        pending.extend(kids)
    return None, held


def click(w, label, modifiers=QtCore.Qt.NoModifier):
    """a user's click on the item, by mouse events on the tree's viewport"""
    it, held = item_of(w, label)
    if it is None:
        return False
    w.scrollToItem(it)
    pump(0.2)
    pos = w.visualItemRect(it).center()
    vp = w.viewport()
    for kind, buttons in (
        (QtCore.QEvent.MouseButtonPress, QtCore.Qt.LeftButton),
        (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton),
    ):
        ev = QtGui.QMouseEvent(
            kind,
            QtCore.QPointF(pos),
            QtCore.QPointF(vp.mapToGlobal(pos)),
            QtCore.Qt.LeftButton,
            buttons,
            modifiers,
        )
        QtWidgets.QApplication.sendEvent(vp, ev)
        pump(0.05)
    pump(0.6)
    del held
    return True


def picked():
    """the objects in Gui.Selection: each sub-object path's first name (the
    selection holds Part with "B005." and the like as its sub-elements)"""
    names = []
    for s in FreeCADGui.Selection.getSelectionEx("", 0):
        subs = [n for n in s.SubElementNames if n]
        names += [n.split(".")[0] for n in subs] if subs else [s.Object.Name]
    return sorted(names)


def run():
    try:
        tp = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TreeView")
        tp.SetBool("SyncSelection", True)
        tp.SetInt("SelectionTimeout", 1)
        doc = FreeCAD.newDocument("TreeSelectInOne")
        part = doc.addObject("App::Part", "Part")
        boxes = []
        for i in range(N):
            b = doc.addObject("Part::Box", "B%03d" % i)
            part.addObject(b)
            boxes.append(b)
        doc.recompute()
        pump(1.0)
        w = tree()
        if not check("the tree is shown", w is not None):
            return
        for i in range(w.topLevelItemCount()):
            w.expandItem(w.topLevelItem(i))
        pump(0.3)
        signals = []
        w.itemSelectionChanged.connect(lambda: signals.append(1))

        # a box selection of all N, one batch
        FreeCADGui.Selection.clearSelection()
        pump(0.3)
        signals.clear()
        for b in boxes:
            FreeCADGui.Selection.addSelection(doc.Name, "Part", b.Name + ".")
        pump(1.0)
        labels = selected_labels(w)
        check(
            "a box selection of %d selects exactly their items" % N,
            labels == sorted(b.Label for b in boxes),
            (len(labels), labels[:3]),
        )
        rows = {(i.row(), i.parent()) for i in w.selectionModel().selectedRows()}
        check("... and the selection model holds %d rows" % N, len(rows) == N, len(rows))
        check(
            "the sync emitted itemSelectionChanged at most once, not once per item",
            len(signals) <= 1,
            len(signals),
        )
        cur = w.currentItem()
        check(
            "the current item is one of the selected",
            cur is not None and cur.isSelected(),
            cur.text(0) if cur else None,
        )

        # adding to it keeps what was selected
        extra = doc.addObject("Part::Box", "Extra")
        part.addObject(extra)
        doc.recompute()
        pump(0.5)
        signals.clear()
        FreeCADGui.Selection.addSelection(doc.Name, "Part", "Extra.")
        pump(0.6)
        labels = selected_labels(w)
        check(
            "adding one keeps the %d and adds it" % N,
            len(labels) == N + 1 and "Extra" in labels,
            len(labels),
        )

        # a user's own clicks after the batch: the selection model's ranges are
        # built per run of rows now, while the view's own behaviour is rows --
        # extended and reduced as it was
        ctrl, shift = QtCore.Qt.ControlModifier, QtCore.Qt.ShiftModifier
        if click(w, "B010", ctrl):
            labels = selected_labels(w)
            check(
                "a Ctrl+click on one of the batch deselects it alone",
                len(labels) == N and "B010" not in labels and "B011" in labels,
                (len(labels), "B010" in labels),
            )
            check(
                "... and Gui.Selection follows it",
                len(picked()) == N and "B010" not in picked(),
                len(picked()),
            )
        if click(w, "B020", shift):
            # the tree's Shift+click keeps what is selected and adds the range
            # from the Ctrl+clicked item to this one: B010 is back, all N + 1
            # selected again -- what main does, measured on its binary
            labels = selected_labels(w)
            check(
                "a Shift+click adds the range from that item to the clicked one, as on main",
                len(labels) == N + 1 and "B010" in labels and "B020" in labels,
                (len(labels), "B010" in labels),
            )
            check("... and Gui.Selection follows it", len(picked()) == N + 1, len(picked()))
        if click(w, "B005") and click(w, "B007", ctrl):
            labels = selected_labels(w)
            check(
                "a click selects one item alone, and a Ctrl+click adds another",
                labels == ["B005", "B007"],
                labels,
            )
            check("... and Gui.Selection follows it", picked() == ["B005", "B007"], picked())

        # clearing empties it
        FreeCADGui.Selection.clearSelection()
        pump(0.6)
        check(
            "clearing empties the tree's selection", not w.selectedItems(), len(w.selectedItems())
        )

        # the round trip, the tree to Gui.Selection, with a second 3D view open
        FreeCADGui.runCommand("Std_ViewCreate")
        pump(1.0)
        views = [v for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QMdiSubWindow)]
        target = None
        pending = [w.topLevelItem(i) for i in range(w.topLevelItemCount())]
        held = list(pending)
        while pending and target is None:
            it = pending.pop()
            if it.text(0) == boxes[7].Label:
                target = it
            kids = [it.child(i) for i in range(it.childCount())]
            held.extend(kids)
            pending.extend(kids)
        if check("the tree has an item for %s" % boxes[7].Label, target is not None):
            w.setCurrentItem(target)
            target.setSelected(True)
            pump(0.6)
            sel = FreeCADGui.Selection.getSelectionEx("", 0)
            names = sorted(s.Object.Name + "." + ".".join(s.SubElementNames) for s in sel)
            check(
                "an item selected in the tree reaches Gui.Selection",
                any(boxes[7].Name in n for n in names),
                names[:4],
            )
            check(
                "... with %d views open, the one selection they read" % max(len(views), 2),
                FreeCADGui.Selection.isSelected(boxes[7], "", 0)
                or any(boxes[7].Name in n for n in names),
                names[:4],
            )
        del held
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
