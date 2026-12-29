# SPDX-License-Identifier: LGPL-2.1-or-later
"""Datum targets stand under their datum in the tree, and are dragged from one to another (1387).

The user, on targets listed beside the datums: "does that mean it make more sense to group datum
target under a datum", "support drag and drop datum target in and out of datum", "1, A1. 2, new
datum" -- how a target reads, and what one dragged out becomes -- and "targets go with their datum",
into PMI views and out. A box with datum A on three spots and B on two. Claims:
  1. each target stands under its datum alone, read "A1"; the datum reads "Datum A"; one the user
     named reads as it is named, and no Label is written;
  2. a target dropped on the other datum is that one's, with a number free there, one step; two
     dropped together are one step; undone, all is as it was;
  3. dropped on its own datum nothing happens; a datum takes nothing but targets of its part;
  4. dropped on the PMI set, out of its datum, a target is of a new datum, two of one;
  5. a datum dropped on a PMI view brings its targets, which stand under it there too, and dropped
     back on the set takes them along; a target made in an active view shows in it with its datum;
  6. renamed in the tree to what it reads, its Label stays; the letter changed, the lines follow;
  7. saved and opened, the tree is the same, and the document is not changed by it.
Picture tree.png goes to notes.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def tree():
    for t in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible():
            return t
    return None


def branch(index):
    m = tree().model()
    out = {}
    for r in range(m.rowCount(index)):
        child = m.index(r, 0, index)
        out[child.data()] = branch(child)
    return out


def find(*path):
    """The line at the end of `path`, the texts of lines one under the other"""
    m = tree().model()
    found = m.match(m.index(0, 0), Qt.DisplayRole, path[0], -1,
                    Qt.MatchExactly | Qt.MatchRecursive)
    for text in path[1:]:
        found = [m.index(r, 0, i) for i in found for r in range(m.rowCount(i))
                 if m.index(r, 0, i).data() == text]
    return QtCore.QPersistentModelIndex(found[0]) if found else None


def shown(*path):
    """What stands under the line `path`"""
    tree().expandAll()
    pump()
    at = find(*path)
    return branch(QtCore.QModelIndex(at)) if at is not None else None


def drop(lines, target):
    """The lines dragged and let go on another, as the tree's own drag does; whether it was taken"""
    t = tree()
    t.clearSelection()
    for i in lines:
        t.selectionModel().select(QtCore.QModelIndex(i), QtCore.QItemSelectionModel.Select
                                  | QtCore.QItemSelectionModel.Rows)
    pump(0.1)
    t.scrollTo(QtCore.QModelIndex(target))
    pump(0.1)
    data = QtCore.QMimeData()
    data.setData("application/x-qabstractitemmodeldatalist", QtCore.QByteArray(b"x"))
    at = QtCore.QPointF(t.visualRect(QtCore.QModelIndex(target)).center())
    action, taken = Qt.MoveAction, False
    for kind in (QtGui.QDragEnterEvent, QtGui.QDragMoveEvent):
        e = kind(at.toPoint(), Qt.MoveAction | Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(t.viewport(), e)
        taken = e.isAccepted()
        if taken:
            action = e.dropAction()
    if taken:
        e = QtGui.QDropEvent(at, Qt.MoveAction | Qt.CopyAction, data, Qt.LeftButton,
                             Qt.NoModifier)
        e.setDropAction(action)
        QtWidgets.QApplication.sendEvent(t.viewport(), e)
    QtWidgets.QApplication.sendEvent(t.viewport(), QtGui.QDragLeaveEvent())
    pump(0.4)
    return taken


def status():
    return " | ".join(w.text() for w in Gui.getMainWindow().statusBar().findChildren(
        QtWidgets.QLabel) if w.text()) + Gui.getMainWindow().statusBar().currentMessage()


def spot(doc, x, y, also=()):
    Gui.Selection.clearSelection()
    for obj in also:
        Gui.Selection.addSelection(obj)
    Gui.Selection.addSelection(doc.Name, "Box", "Face6", x, y, 10)
    pump(0.1)
    Gui.runCommand("PMI_DatumTarget")
    pump()


def close_panel():
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(QtWidgets.QDialogButtonBox.Ok)
        if b is not None and b.isVisible():
            b.click()
            pump()
            return


def datum(doc, letter):
    return next((o for o in doc.Objects if o.TypeId == "PMI::Datum" and o.Letter == letter), None)


def texts(doc):
    return {o.Letter: [t.EquivalentText for t in o.Targets] for o in doc.Objects
            if o.TypeId == "PMI::Datum"}


A = {"A1": {}, "A2": {}, "A3": {}}
B = {"B1": {}, "B2": {}}


def grouped(doc):
    check("1. each target under its datum, read by letter and number",
          shown("PMI") == {"Datum A": A, "Datum B": B}, shown("PMI"))
    labels = {o.Label for o in doc.Objects if o.TypeId.startswith("PMI::Datum")}
    check("1. no Label was written", all(o.Label == o.Name for o in doc.Objects
                                         if o.TypeId.startswith("PMI::Datum")), labels)
    one = datum(doc, "A").Targets[1]
    one.Label = "Front pad"
    check("1. one the user named reads as named",
          shown("PMI", "Datum A") == {"A1": {}, "Front pad": {}, "A3": {}},
          shown("PMI", "Datum A"))
    one.Label = one.Name
    tree().grab().save(os.path.join(OUT, "tree.png"))
    note("PICTURE tree.png")


def dragged(doc):
    steps = doc.UndoCount
    taken = drop([find("Datum A", "A3")], find("Datum B"))
    check("2. dropped on B, A3 is B3", taken and texts(doc) == {"A": ["A1", "A2"],
                                                               "B": ["B1", "B2", "B3"]},
          texts(doc))
    check("2. ... and stands there", shown("PMI") == {"Datum A": {"A1": {}, "A2": {}},
                                                      "Datum B": {"B1": {}, "B2": {}, "B3": {}}},
          shown("PMI"))
    check("2. one step", doc.UndoCount == steps + 1, (steps, doc.UndoCount))
    doc.undo()
    pump()
    check("2. undone, all is as it was", shown("PMI") == {"Datum A": A, "Datum B": B}
          and texts(doc)["A"] == ["A1", "A2", "A3"], (shown("PMI"), texts(doc)))
    steps = doc.UndoCount
    drop([find("Datum A", "A2"), find("Datum A", "A1")], find("Datum B"))
    check("2. two together, by their numbers, one step",
          texts(doc) == {"A": ["A3"], "B": ["B1", "B2", "B3", "B4"]}
          and doc.UndoCount == steps + 1, (texts(doc), steps, doc.UndoCount))
    doc.undo()
    pump()
    steps = doc.UndoCount
    check("3. its own datum does not take it", not drop([find("Datum A", "A1")], find("Datum A"))
          and doc.UndoCount == steps, (texts(doc), doc.UndoCount - steps))
    check("3. nor does a datum take a datum", not drop([find("Datum B")], find("Datum A")))
    # another part, with a datum of its own
    other = doc.addObject("Part::Box", "Other")
    other.Placement.Base.x = 100
    doc.recompute()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, "Other", "Face6", 105, 5, 10)
    Gui.runCommand("PMI_DatumTarget")
    pump()
    close_panel()
    theirs = next(o for o in doc.Objects if o.TypeId == "PMI::AnnotationSet"
                  and o.Part == other)
    theirs.Label = "Other PMI"
    steps = doc.UndoCount
    check("3. a datum of another part does not take it, and why is said",
          not drop([find("PMI", "Datum A", "A1")], find("Other PMI", "Datum A"))
          and doc.UndoCount == steps and "another part" in status(), (doc.UndoCount, status()))
    # its target goes, the box, made in no step of its own, stays
    doc.undo()
    pump()


def out_of_it(doc):
    steps = doc.UndoCount
    drop([find("Datum A", "A2")], find("PMI"))
    check("4. dropped on the set A2 is the first of a new datum, C", texts(doc) == {
        "A": ["A1", "A3"], "B": ["B1", "B2"], "C": ["C1"]}, texts(doc))
    check("4. ... which the tree shows", shown("PMI", "Datum C") == {"C1": {}}, shown("PMI"))
    check("4. one step", doc.UndoCount == steps + 1, (steps, doc.UndoCount))
    doc.undo()
    pump()
    drop([find("Datum A", "A2"), find("Datum A", "A3")], find("PMI"))
    check("4. two are of one new datum", texts(doc) == {
        "A": ["A1"], "B": ["B1", "B2"], "C": ["C1", "C2"]}, texts(doc))
    doc.undo()
    pump()


def in_views(doc):
    pmi = next(o for o in doc.Objects if o.TypeId == "PMI::AnnotationSet")
    view = doc.addObject("PMI::View", "PMIView")
    view.Label = "Top view"
    pmi.addObject(view)
    view.Standard = "Top"
    doc.recompute()
    pump()
    drop([find("Datum A")], find("Top view"))
    check("5. a datum dropped on a view brings its targets",
          shown("Top view") == {"Datum A": A} and shown("PMI") == {
              "Top view": {"Datum A": A}, "Datum B": B}, shown("PMI"))
    drop([find("Datum B", "B2")], find("Top view", "Datum A"))
    check("5. one moved to it shows in the view", "A4" not in texts(doc)["B"]
          and datum(doc, "A").Targets[-1].Views == [view],
          (texts(doc), [t.Views for t in datum(doc, "A").Targets]))
    doc.undo()
    pump()
    drop([find("Top view", "Datum A")], find("PMI"))
    check("5. dropped back on the set it takes them along", shown("PMI") == {
        "Top view": {}, "Datum A": A, "Datum B": B}, shown("PMI"))
    Gui.ActiveDocument.ActiveView.setActiveObject("pmiview", view)
    pump()
    spot(doc, 30, 10, also=[datum(doc, "B")])
    close_panel()
    b = datum(doc, "B")
    check("5. a target made in an active view shows there with its datum",
          [x.Views for x in [b] + b.Targets] == [[view]] * 4,
          [x.Views for x in [b] + b.Targets])
    check("5. ... under it", shown("Top view") == {"Datum B": {"B1": {}, "B2": {}, "B3": {}}},
          shown("PMI"))
    Gui.ActiveDocument.ActiveView.setActiveObject("pmiview", None)
    doc.undo()
    pump()


def renamed(doc):
    t = tree()
    one = datum(doc, "A").Targets[0]
    index = QtCore.QModelIndex(find("Datum A", "A1"))
    t.model().setData(index, "A1", Qt.EditRole)
    pump()
    check("6. renamed to what it reads the Label stays", one.Label == one.Name, one.Label)
    datum(doc, "A").Letter = "K"
    doc.recompute()
    check("6. another letter, and the lines follow",
          shown("PMI", "Datum K") == {"K1": {}, "K2": {}, "K3": {}}, shown("PMI"))
    datum(doc, "K").Letter = "A"
    doc.recompute()


def opened_again(doc):
    path = os.path.join(OUT, "grouped.TStd")
    before = shown("PMI")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    pump()
    doc = App.openDocument(path)
    until = time.monotonic() + 30
    while doc.Loading and time.monotonic() < until:
        pump(0.1)
    pump(0.5)
    check("7. opened again the tree is the same", shown("PMI") == before, (before, shown("PMI")))
    check("7. ... and nothing is changed", not Gui.ActiveDocument.Modified
          and not [o.Name for o in doc.Objects if "Touched" in o.State],
          (Gui.ActiveDocument.Modified, [o.Name for o in doc.Objects if "Touched" in o.State]))


def run():
    try:
        doc = App.newDocument("PMIGrouped")
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        doc.recompute()
        Gui.activateWorkbench("PMIWorkbench")
        pump()
        Gui.ActiveDocument.ActiveView.viewTop()
        Gui.SendMsgToActiveView("ViewFit")
        for x, y in ((5, 5), (35, 5), (20, 15)):
            spot(doc, x, y)
        close_panel()
        for x, y in ((5, 15), (35, 15)):
            spot(doc, x, y)
        close_panel()
        Gui.Selection.clearSelection()
        grouped(doc)
        dragged(doc)
        out_of_it(doc)
        in_views(doc)
        renamed(doc)
        opened_again(doc)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


def close_modals():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        note("FAIL a modal dialog came up | " + str(getattr(w, "text", lambda: "")()))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(3000, run)
