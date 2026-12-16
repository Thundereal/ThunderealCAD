"""Gui.Selection.addSelection(obj, [subnames]) adds the list as one batch.

The list form added its names one at a time, and every selection observer was
told of each in its turn. Selecting 3000 edges of a sketch in edit that way
took 41 s, where addSelections() of the same edges takes 0.68 s.

Now the names are added with the notifications held, as addSelections() holds
them, and observers are told once all are in: each name as an addSelection()
call, or from MaxSelectionNotification names on (100) as one setSelection()
in place of all of them. Two things stay as the list form had them, unlike
addSelections(): a selection gate that refuses a name shows its message (the
others are added), and the selection stack is left as adding the names one
at a time leaves it -- the batch's flush overwrites the stack's last entry,
which would make Std_SelBack after Assembly3's
pushSelStack / clearSelection / addSelection(obj, subs) / pushSelStack
land on the new selection instead of the old.

Claims, on a sketch of 3000 lines in edit and a box:

  - a list of 3000 edges reaches an observer as one setSelection and no
    addSelection (it was 3000 addSelection calls);
  - and takes less than twice the time of addSelections() of the same edges,
    plus half a second (it was sixty times);
  - the selection it makes is the one addSelections() makes, name for name
    and in order;
  - a list of 20 reaches an observer as 20 addSelection calls, in order,
    each made when all 20 are in (each was made when its own name was in);
  - a list with a name repeated and a name the sketch does not have selects
    what the same names given one at a time select, in the same order;
  - a gate refusing one face of a list: the message is shown, the other
    faces are in;
  - the stack, with RecordSelection on (the default) and off: after
    select / pushSelStack / clear / addSelection(box, list) / pushSelStack,
    Std_SelBack returns to the first selection, and the stack holds what the
    same names one at a time leave there.

Scored against the tree before the change: the first, second and fourth
claims fail, the others pass.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
N = 3000
SMALL = 20
TREE = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TreeView")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle():
    for _ in range(5):
        QtWidgets.QApplication.processEvents()


class Counter:
    """What a selection observer is told, and how much of the selection is in
    when it is told of an addition"""

    def __init__(self, doc):
        self.doc = doc
        self.reset()

    def reset(self):
        self.adds = []
        self.sets = 0
        self.clears = 0

    def addSelection(self, doc, obj, sub, pnt):
        if doc != self.doc:
            return
        held = sum(len(s.SubElementNames)
                   for s in FreeCADGui.Selection.getSelectionEx(self.doc, 0))
        self.adds.append((sub, held))

    def setSelection(self, doc):
        self.sets += 1

    def clearSelection(self, doc):
        self.clears += 1


def elem(sub):
    """A subname's element: ';Left.Face1' is Face1"""
    return sub.rsplit(".", 1)[-1] if sub.startswith(";") else sub


def names(doc):
    """The selection, (object, subname) in order"""
    return [(s.ObjectName, sub) for s in FreeCADGui.Selection.getSelectionEx(doc, 0)
            for sub in s.SubElementNames]


def stack(doc, depth=4):
    """The back stack's last entries, newest first"""
    got = []
    for i in range(depth):
        try:
            sel = FreeCADGui.Selection.getSelectionFromStack(doc, 0, i)
        except Exception:
            break
        got.append([(s.ObjectName, sub) for s in sel for sub in s.SubElementNames])
    return got


def sketch_claims():
    import Part

    doc = FreeCAD.newDocument("ListBatch")
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    sk.addGeometry([Part.LineSegment(V(0, i, 0), V(10, i, 0)) for i in range(N)], False)
    doc.recompute()
    FreeCADGui.ActiveDocument.setEdit(sk, 0)
    settle()
    edges = ["Edge%d" % (i + 1) for i in range(N)]
    counter = Counter(doc.Name)
    FreeCADGui.Selection.addObserver(counter)
    try:
        # the list form, timed and counted
        FreeCADGui.Selection.clearSelection()
        settle()
        counter.reset()
        start = time.perf_counter()
        FreeCADGui.Selection.addSelection(sk, edges)
        listed = time.perf_counter() - start
        settle()
        by_list = names(doc.Name)
        check("a list of %d edges reaches an observer as one setSelection and no "
              "addSelection" % N, counter.sets == 1 and not counter.adds,
              "%d setSelection, %d addSelection" % (counter.sets, len(counter.adds)))

        # addSelections() of the same edges
        FreeCADGui.Selection.clearSelection()
        settle()
        start = time.perf_counter()
        FreeCADGui.Selection.addSelections([(sk, e) for e in edges])
        batched = time.perf_counter() - start
        settle()
        by_batch = names(doc.Name)
        check("and takes less than twice the time of addSelections() of the same "
              "edges, plus half a second", listed < 2 * batched + 0.5,
              "%.3f s and %.3f s" % (listed, batched))
        check("the selection it makes is the one addSelections() makes, name for "
              "name and in order", by_list == by_batch and len(by_list) == N,
              "%d and %d names, first differing at %s" % (
                  len(by_list), len(by_batch),
                  next((i for i, (a, b) in enumerate(zip(by_list, by_batch)) if a != b),
                       None)))

        # under the limit
        FreeCADGui.Selection.clearSelection()
        settle()
        counter.reset()
        FreeCADGui.Selection.addSelection(sk, edges[:SMALL])
        settle()
        check("a list of %d reaches an observer as %d addSelection calls, in order, "
              "each made when all %d are in" % (SMALL, SMALL, SMALL),
              [s for s, _ in counter.adds] == edges[:SMALL] and counter.sets == 0
              and all(held == SMALL for _, held in counter.adds),
              "%d calls, %d setSelection, selection held at each: %s" % (
                  len(counter.adds), counter.sets, [h for _, h in counter.adds]))

        # repeats and a name the sketch does not have
        odd = ["Edge3", "Edge1", "Edge3", "Edge%d" % (N + 50), "Edge2", "Edge1"]
        FreeCADGui.Selection.clearSelection()
        settle()
        for e in odd:
            FreeCADGui.Selection.addSelection(sk, e)
        settle()
        one_by_one = names(doc.Name)
        FreeCADGui.Selection.clearSelection()
        settle()
        FreeCADGui.Selection.addSelection(sk, odd)
        settle()
        check("a list with a name repeated and one the sketch does not have selects "
              "what they select one at a time, in the same order",
              names(doc.Name) == one_by_one, "%s and %s" % (names(doc.Name), one_by_one))
    finally:
        FreeCADGui.Selection.removeObserver(counter)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.ActiveDocument.resetEdit()
        settle()
        FreeCAD.closeDocument(doc.Name)


class RefuseFace3:
    def allow(self, doc, obj, sub):
        return sub != "Face3"


def gate_claim():
    doc = FreeCAD.newDocument("ListGate")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    settle()
    # MainWindow::showMessage() writes the status bar's action label
    # (SB_ActionLabel, named actionLabel once addStatusBarItem() has it)
    label = next((w for w in FreeCADGui.getMainWindow().statusBar().findChildren(
        QtWidgets.QLabel) if w.objectName() in ("actionLabel", "SB_ActionLabel")), None)
    if label is None:
        note("ABORT no status bar action label")
        FreeCAD.closeDocument(doc.Name)
        return
    label.setText("")
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelectionGate(RefuseFace3())
    try:
        FreeCADGui.Selection.addSelection(box, ["Face%d" % i for i in range(1, 7)])
        shown = label.text()
    finally:
        FreeCADGui.Selection.removeSelectionGate()
    got = [elem(sub) for _, sub in names(doc.Name)]
    check("a gate refusing one face of a list: the message is shown, the other "
          "faces are in", bool(shown) and got == ["Face1", "Face2", "Face4", "Face5", "Face6"],
          "message %r, selected %s" % (shown, got))
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)


def stack_claim(record):
    TREE.SetBool("RecordSelection", record)
    results = []
    for listed in (False, True):
        doc = FreeCAD.newDocument("ListStack")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        settle()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(box, "Face1")
        # Assembly3's sequence (asm3/assembly.py, "remember last selection")
        FreeCADGui.Selection.pushSelStack()
        FreeCADGui.Selection.clearSelection()
        subs = ["Face2", "Face4", "Face5"]
        if listed:
            FreeCADGui.Selection.addSelection(box, subs)
        else:
            for s in subs:
                FreeCADGui.Selection.addSelection(box, s)
        FreeCADGui.Selection.pushSelStack()
        settle()
        held = stack(doc.Name)
        FreeCADGui.runCommand("Std_SelBack", 0)
        settle()
        results.append((held, [elem(sub) for _, sub in names(doc.Name)]))
        FreeCADGui.Selection.clearSelection()
        FreeCAD.closeDocument(doc.Name)
    (held_one, back_one), (held_list, back_list) = results
    check("RecordSelection %s: after select / pushSelStack / clear / addSelection(box, "
          "list) / pushSelStack, Std_SelBack returns to the first selection, and the "
          "stack holds what the names one at a time leave there"
          % ("on" if record else "off"),
          back_list == ["Face1"] and held_list == held_one,
          "back to %s (one at a time: %s); stack %s (one at a time: %s)"
          % (back_list, back_one, held_list, held_one))


def run():
    try:
        import SketcherGui  # noqa: F401
        import PartGui  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        note("INFO MaxSelectionNotification %d" % FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/View").GetInt("MaxSelectionNotification", 100))
        sketch_claims()
        gate_claim()
        stack_claim(True)
        stack_claim(False)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())

    TREE.RemBool("RecordSelection")
    try:
        FreeCADGui.Selection.clearSelection()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


# Deferred: a script handed to FreeCAD runs before the event loop is up.
QtCore.QTimer.singleShot(1500, run)
