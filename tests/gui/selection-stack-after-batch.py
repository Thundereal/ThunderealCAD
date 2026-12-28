"""A batch of selection changes leaves the selection history (the stack
Std_SelBack and Std_SelForward walk) as the same changes made one at a time.

One at a time, under TreeView/RecordSelection (on by default): the first
element added to an empty selection starts an entry, an element added to a
non-empty selection grows the newest entry (a Ctrl-click), and a removal that
leaves something selected edits it. A batch -- a box selection, a click in
the tree, addSelections(), anything under SelectionPauseNotification --
ended with an unconditional push that overwrote the newest entry whatever
RecordSelection said (607e9d387f moved it into flushNotifications() from the
setSelection() of its day, which pushed under the setting, and overwrote
only a selection that was there before). So the selection made just before
a box or a tree click was lost: click a face, drag a box, Std_SelBack, and
the selection is empty, not the face.

Now the first push a batch asks for decides, a new entry or the newest
grown, and is made once when the batch ends, with the selection it ends on
-- only if one was asked for, so RecordSelection and the stack's own lock
hold for a batch as for a click. One difference from one change at a time,
on purpose: a new entry equal to the newest is not made, and one at a time
that check runs against the selection so far -- a box whose first element is
the face just clicked would find the face's entry and grow it, and the face
would be lost all the same (claim a). A batch checks against the selection
it ends on.

Claims, on Part boxes, with real mouse events on the viewer and the tree
(a to d, g to i) and through Python (e, f):

  a) click a face, drag a box element selection: the two newest entries are
     the box's and the face, and Std_SelBack returns to the face;
  b) RecordSelection off: the box leaves the stack as it was;
  c) in the tree, click A, click B: Std_SelBack returns to A;
  d) click a face, drag a box with Ctrl held: the newest entry grows to the
     face and the box, the entries below it are as they were;
  e) addSelection(Face1), clearSelection(), addSelections([Face2, Face3]):
     Std_SelBack returns to Face1;
  f) a batch made by an observer while it is told of an addition (the
     selection is being notified when the batch ends) still lands: the
     newest entry is the whole selection;
  g) in the tree, click A, then a Shift range A..C (through the selection
     model: the tree reads Shift from the real keyboard): the stack is what
     the same changes one at a time leave, and Std_SelBack returns there. The
     range keeps A and adds B and C, so it grows A's entry, as Ctrl-clicks
     on B and C would;
  h) after the box of a), Std_SelBack then Std_SelForward ends on the box's
     selection, and the stack is as the box left it;
  i) after a box, a click on empty space clears the selection and leaves
     the stack as it was, as clearSelection() one at a time does.

Scored against the tree before the change: a, b, c, e, f fail, the others
pass. With the old flush push put back, the same five fail.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_point, view_ratio  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TREE = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TreeView")
LEFT, NONE = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
CTRL, SHIFT, NOMOD = QtCore.Qt.ControlModifier, QtCore.Qt.ShiftModifier, QtCore.Qt.NoModifier


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.0):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def viewport():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        name = w.metaObject().className()
        if ("Quarter" in name or "View3DInventorViewer" in name) and w.isVisible():
            return w
    return None


def mouse(w, typ, pos, button, buttons, mods=NOMOD):
    p = QtCore.QPointF(pos[0], pos[1])
    QtWidgets.QApplication.sendEvent(
        w, QtGui.QMouseEvent(typ, p, w.mapToGlobal(p), button, buttons, mods))
    settle()


def click(w, pos, mods=NOMOD):
    mouse(w, QtCore.QEvent.MouseMove, pos, NONE, NONE, mods)
    mouse(w, QtCore.QEvent.MouseButtonPress, pos, LEFT, LEFT, mods)
    mouse(w, QtCore.QEvent.MouseButtonRelease, pos, LEFT, NONE, mods)
    settle(0.3)


def element_box(w, mods=NOMOD):
    """Std_BoxElementSelection over the whole view, left to right"""
    settle(0.5)
    FreeCADGui.runCommand("Std_BoxElementSelection")
    settle(0.2)
    a = (5, 5)
    b = (w.width() - 5, w.height() - 5)
    mouse(w, QtCore.QEvent.MouseMove, a, NONE, NONE, mods)
    mouse(w, QtCore.QEvent.MouseButtonPress, a, LEFT, LEFT, mods)
    mouse(w, QtCore.QEvent.MouseMove, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), NONE, LEFT, mods)
    mouse(w, QtCore.QEvent.MouseMove, b, NONE, LEFT, mods)
    mouse(w, QtCore.QEvent.MouseButtonRelease, b, LEFT, NONE, mods)
    settle(0.3)


def elem(sub):
    return sub.rsplit(".", 1)[-1] if sub.startswith(";") else sub


def sel(doc):
    """The selection, (object, element) in order"""
    return [(s.ObjectName, elem(sub)) if sub else (s.ObjectName, "")
            for s in FreeCADGui.Selection.getSelectionEx(doc, 0)
            for sub in (s.SubElementNames or [""])]


def stack(doc, depth=4):
    """The back stack's newest entries, newest first"""
    out = []
    for i in range(depth):
        out.append([(s.ObjectName, elem(sub)) if sub else (s.ObjectName, "")
                    for s in FreeCADGui.Selection.getSelectionFromStack(doc, 0, i)
                    for sub in (s.SubElementNames or [""])])
    return out


def short(entries):
    def one(e):
        return "%d: %s%s" % (len(e), ", ".join("%s.%s" % x for x in e[:3]),
                             ", ..." if len(e) > 3 else "")
    return " | ".join("[%s]" % one(e) for e in entries)


def back():
    FreeCADGui.runCommand("Std_SelBack", 0)
    settle(0.3)


def forward():
    FreeCADGui.runCommand("Std_SelForward", 0)
    settle(0.3)


def box_doc(name):
    doc = FreeCAD.newDocument(name)
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    view = FreeCADGui.getDocument(doc.Name).ActiveView
    view.viewIsometric()
    view.fitAll()
    settle(0.5)
    return doc, box, view


def face_pixel(view, w, box):
    """A point of the widget (Qt, y down) whose pick is a face of the box, and the face"""
    for i, f in enumerate(box.Shape.Faces):
        x, y = view.getPointOnScreen(f.CenterOfMass)
        info = view.getObjectInfo((int(x), int(y)))
        if info and str(info.get("Component", "")).endswith("Face%d" % (i + 1)):
            at = view_point(view, int(x), int(y))
            return (at.x(), at.y()), "Face%d" % (i + 1)
    return None, None


def empty_pixel(view, w):
    ratio = view_ratio(view)
    for x, y in ((8, 8), (w.width() - 8, 8), (8, w.height() - 8)):
        if not view.getObjectInfo((int(x * ratio), int((w.height() - y) * ratio))):
            return (x, y)
    return None


def close(doc):
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)
    settle(0.3)


def box_claims(record):
    """a, h, i with RecordSelection on; b with it off; d with Ctrl"""
    TREE.SetBool("RecordSelection", record)
    # a name of its own: the stack keeps entries by document name, and a
    # document reopened under a closed one's name would find them
    doc, box, view = box_doc("StackBoxOn" if record else "StackBoxOff")
    w = viewport()
    FreeCADGui.Selection.clearSelection()
    pos, face = face_pixel(view, w, box)
    if pos is None:
        note("ABORT no pixel of the box picks a face")
        close(doc)
        return
    click(w, pos)
    clicked = sel(doc.Name)
    after_click = stack(doc.Name)
    element_box(w)
    boxed = sel(doc.Name)
    after_box = stack(doc.Name)
    if record:
        check("a) click %s, box element selection: the two newest entries are the box's "
              "and the face" % face,
              clicked == [("Box", face)] and after_box[0] == boxed and len(boxed) > 1
              and after_box[1] == clicked,
              "box %d elements; stack %s" % (len(boxed), short(after_box)))
        back()
        check("a) and Std_SelBack returns to the face", sel(doc.Name) == clicked,
              "%s (clicked %s)" % (sel(doc.Name), clicked))
        forward()
        check("h) Std_SelBack then Std_SelForward ends on the box's selection, the stack "
              "as the box left it", sel(doc.Name) == boxed and stack(doc.Name) == after_box,
              "%d elements; stack %s (after the box: %s)" % (
                  len(sel(doc.Name)), short(stack(doc.Name)), short(after_box)))
        empty = empty_pixel(view, w)
        before_clear = stack(doc.Name)
        click(w, empty)
        check("i) a click on empty space after a box clears the selection and leaves the "
              "stack as it was", sel(doc.Name) == [] and stack(doc.Name) == before_clear,
              "selection %s; stack before %s, after %s" % (
                  sel(doc.Name), short(before_clear), short(stack(doc.Name))))
        # d) Ctrl: the box extends the face's entry
        FreeCADGui.Selection.clearSelection()
        settle(0.2)
        click(w, pos)
        under = stack(doc.Name)
        element_box(w, CTRL)
        grown = stack(doc.Name)
        check("d) click %s, box with Ctrl: the newest entry grows to the face and the box, "
              "the entries below it as they were" % face,
              grown[0] == sel(doc.Name) and ("Box", face) in grown[0] and len(grown[0]) > 1
              and grown[1:] == under[1:],
              "before the box %s; after %s" % (short(under), short(grown)))
    else:
        check("b) RecordSelection off: click %s, box element selection: the box leaves "
              "the stack as it was" % face, after_box == after_click and len(boxed) > 1,
              "after the click %s; after the box %s" % (short(after_click), short(after_box)))
    close(doc)


def tree_widget():
    for t in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible():
            return t
    return None


def tree_click(tree, label, mods=NOMOD):
    it = tree.findItems(label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)[0]
    tree.scrollToItem(it)
    r = tree.visualItemRect(it)
    pos = (r.center().x(), r.center().y())
    vp = tree.viewport()
    mouse(vp, QtCore.QEvent.MouseButtonPress, pos, LEFT, LEFT, mods)
    mouse(vp, QtCore.QEvent.MouseButtonRelease, pos, LEFT, NONE, mods)
    settle(0.3)


def shift_range(tree, first, last):
    """What a Shift-click from `first` to `last` asks of the tree's selection
    model: the rows between, in place of the selection. (The tree reads
    Shift from the keyboard's real state, QApplication::
    queryKeyboardModifiers(), which no synthetic event sets; pressing the
    real key would reach the user's desktop.) The tree answers it as it
    answers the click, in TreeWidget::onItemSelectionChanged()."""
    a = tree.findItems(first, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)[0]
    c = tree.findItems(last, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)[0]
    model = tree.selectionModel()
    flags = QtCore.QItemSelectionModel.ClearAndSelect | QtCore.QItemSelectionModel.Rows
    model.select(QtCore.QItemSelection(tree.indexFromItem(a), tree.indexFromItem(c)), flags)
    settle(0.3)


def tree_claims():
    """c and g"""
    TREE.SetBool("RecordSelection", True)
    doc = FreeCAD.newDocument("StackTree")
    for n in ("A", "B", "C"):
        doc.addObject("Part::Box", n)
    doc.recompute()
    settle(0.5)
    tree = tree_widget()
    if tree is None:
        note("ABORT no tree view")
        close(doc)
        return
    FreeCADGui.Selection.clearSelection()
    tree_click(tree, "A")
    a = sel(doc.Name)
    tree_click(tree, "B")
    b_stack = stack(doc.Name)
    back()
    check("c) in the tree, click A, click B: Std_SelBack returns to A",
          a == [("A", "")] and sel(doc.Name) == a,
          "back to %s; stack after B %s" % (sel(doc.Name), short(b_stack)))

    # g) a Shift range, against the same changes one at a time: what the tree
    # tells an observer is replayed as single calls from the same start
    class Recorder:
        def __init__(self):
            self.ops = []

        def addSelection(self, d, o, s, p):
            self.ops.append(("add", o))

        def removeSelection(self, d, o, s):
            self.ops.append(("rmv", o))

        def setSelection(self, d):
            self.ops.append(("set", None))

        def clearSelection(self, d):
            self.ops.append(("clr", None))

    FreeCADGui.Selection.clearSelection()
    settle(0.2)
    tree_click(tree, "A")
    rec = Recorder()
    FreeCADGui.Selection.addObserver(rec)
    try:
        shift_range(tree, "A", "C")
    finally:
        FreeCADGui.Selection.removeObserver(rec)
    ranged = sel(doc.Name)
    after_range = stack(doc.Name)
    note("INFO g) the Shift range told an observer %s and selected %s" % (
        rec.ops, [n for n, _ in ranged]))
    # step back from the range itself
    back()
    stepped = sel(doc.Name)
    # the same changes one at a time, from the same start (A clicked)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.A)
    replayable = all(op in ("add", "rmv", "clr") for op, _ in rec.ops)
    for op, name in rec.ops:
        if op == "add":
            FreeCADGui.Selection.addSelection(doc.getObject(name))
        elif op == "rmv":
            FreeCADGui.Selection.removeSelection(doc.getObject(name))
        elif op == "clr":
            FreeCADGui.Selection.clearSelection()
    single = stack(doc.Name)
    check("g) in the tree, click A, Shift-click C: the stack's two newest entries are "
          "what the same changes one at a time leave, and Std_SelBack returns to the "
          "second", replayable and sel(doc.Name) == ranged
          and after_range[:2] == single[:2] and stepped == after_range[1],
          "range %s; stack %s; one at a time %s; back to %s" % (
              [n for n, _ in ranged], short(after_range), short(single), stepped))
    close(doc)


def python_claims():
    """e and f"""
    TREE.SetBool("RecordSelection", True)
    doc = FreeCAD.newDocument("StackPy")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    settle(0.3)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(box, "Face1")
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelections([(box, "Face2"), (box, "Face3")])
    settle(0.2)
    held = stack(doc.Name)
    back()
    check("e) addSelection(Face1), clearSelection(), addSelections([Face2, Face3]): "
          "Std_SelBack returns to Face1", sel(doc.Name) == [("Box", "Face1")],
          "back to %s; stack %s" % (sel(doc.Name), short(held)))

    class Batcher:
        """On the first Face1 added, add Face2 and Face3 as a batch"""
        done = False

        def addSelection(self, d, o, s, p):
            if not self.done and elem(s) == "Face1":
                self.done = True
                FreeCADGui.Selection.addSelections([(box, "Face2"), (box, "Face3")])

    FreeCADGui.Selection.clearSelection()
    settle(0.2)
    batcher = Batcher()
    FreeCADGui.Selection.addObserver(batcher)
    try:
        FreeCADGui.Selection.addSelection(box, "Face1")
        settle(0.2)
    finally:
        FreeCADGui.Selection.removeObserver(batcher)
    held = stack(doc.Name)
    check("f) a batch an observer makes while it is told of an addition lands: the "
          "newest entry is the whole selection",
          batcher.done and held[0] == sel(doc.Name) and len(held[0]) == 3,
          "selection %s; stack %s" % (sel(doc.Name), short(held)))
    close(doc)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool(
            "ShowNaviCube", False)
        import PartGui  # noqa: F401

        box_claims(True)
        box_claims(False)
        tree_claims()
        python_claims()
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
