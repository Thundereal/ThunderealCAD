"""A PartDesign::Split's solids in the GUI, by events, once its solids depend on
it (the Split no longer on them).

What the tree and the commands do with them was the same as before that turn
in every way but one, measured on both builds; this holds it. Claims:
  - a solid dragged by mouse events in the tree onto another Body is refused
    (ViewProviderSplit::canDragObject: a solid is never dragged out), and
    nothing moves or is left touched;
  - the other solid made active as well: the Body is the whole block (1000);
  - one solid deleted through Std_Delete is made again by the next recompute,
    without the "referencing objects might break" question (the Split no
    longer depends on it), and nothing is left invalid;
  - the Split deleted through Std_Delete takes its solids with it, and the
    Body goes back to the block.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part  # noqa: F401
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


BOXES = []


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def sweep():
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        BOXES.append(w.text()[:160].replace("\n", " "))
        note("INFO   box: %s" % BOXES[-1])
        b = w.button(QtWidgets.QMessageBox.Yes) or w.button(QtWidgets.QMessageBox.Ok)
        (b.click() if b else w.reject())


SWEEPER = QtCore.QTimer()
SWEEPER.timeout.connect(sweep)
SWEEPER.start(100)


def tree():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if w.metaObject().className() == "Gui::TreeWidget" and w.isVisible():
            return w
    return None


def rect_of(label):
    """the item's rectangle, taken while the items walked are held: a wrapper
    let go of loses its C++ item (PySide)"""
    w = tree()
    held = []
    pending = [w.topLevelItem(i) for i in range(w.topLevelItemCount())]
    held.extend(pending)
    while pending:
        it = pending.pop()
        if it.text(0) == label:
            return w.visualItemRect(it)
        kids = [it.child(i) for i in range(it.childCount())]
        held.extend(kids)
        pending.extend(kids)
    return None


def expand_all():
    tree().expandAll()
    pump(0.3)


def mouse(kind, pos, buttons, button=Qt.NoButton):
    vp = tree().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)
    pump(0.05)


def drag(source_label, target_label):
    expand_all()
    w = tree()
    ra, rb = rect_of(source_label), rect_of(target_label)
    if ra is None or rb is None:
        return "no item for %s or %s" % (source_label, target_label)
    a, b = ra.center(), rb.center()
    mouse(QtCore.QEvent.MouseButtonPress, a, Qt.LeftButton, Qt.LeftButton)
    step = QtCore.QPoint(0, QtWidgets.QApplication.startDragDistance() + 4)
    mouse(QtCore.QEvent.MouseMove, a + step, Qt.LeftButton)
    mouse(QtCore.QEvent.MouseMove, b, Qt.LeftButton)
    mouse(QtCore.QEvent.MouseButtonRelease, b, Qt.NoButton, Qt.LeftButton)
    pump(1.0)
    return "dragged"


def state(doc, tag):
    body, other, split = doc.getObject("Body"), doc.getObject("Other"), doc.getObject("Split")
    out = {"tip": body.Tip.Name if body.Tip else None,
           "vol": round(body.Shape.Volume, 3) if not body.Shape.isNull() else None,
           "other": [o.Name for o in other.Group],
           "solids": [(s.Name, s.Active, round(s.Shape.Volume, 3)) for s in split.Solids] if split else None,
           "invalid": [o.Name for o in doc.Objects if "Invalid" in o.State],
           "touched": [o.Name for o in doc.Objects if "Touched" in o.State]}
    note("INFO %s: Body Tip %s vol %s; Other group %s vol %s; Split %s; invalid %s; touched %s" % (
        tag, body.Tip.Name if body.Tip else None,
        round(body.Shape.Volume, 3) if not body.Shape.isNull() else None,
        [o.Name for o in other.Group], round(other.Shape.Volume, 3) if not other.Shape.isNull() else None,
        ([(s.Name, s.Active, round(s.Shape.Volume, 3)) for s in split.Solids] if split else "gone"),
        [o.Name for o in doc.Objects if "Invalid" in o.State],
        [o.Name for o in doc.Objects if "Touched" in o.State]))
    return out


def build():
    doc = FreeCAD.newDocument("SplitEvents")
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
    other = doc.addObject("PartDesign::Body", "Other")
    doc.recompute()
    pump(0.5)
    return doc


def run():
    try:
        doc = build()
        built = state(doc, "built")
        check("two solids, the first active", [x[1] for x in built["solids"]] == [True, False],
              built["solids"])
        note("INFO drag Split_i1 onto Other: %s" % drag("Split_i1", "Other"))
        doc.recompute()
        pump(0.3)
        dragged = state(doc, "after the drag")
        check("a solid dragged onto another Body is refused: nothing moves",
              dragged["other"] == [] and dragged["solids"] == built["solids"], dragged)
        check("... and nothing is left touched or invalid",
              dragged["touched"] == [] and dragged["invalid"] == [], dragged)
        split = doc.getObject("Split")
        other_solid = [x for x in split.Solids if not x.Active]
        other_solid[0].Active = True
        doc.recompute()
        pump(0.3)
        both = state(doc, "after switching the active solid")
        check("both solids active: the Body is the whole block",
              both["vol"] == 1000.0 and both["tip"] == "Split", both)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, "Body", "Split.Split_i0.")
        pump(0.2)
        BOXES[:] = []
        FreeCADGui.runCommand("Std_Delete")
        pump(0.8)
        doc.recompute()
        pump(0.3)
        one = state(doc, "after Std_Delete of Split_i0, recomputed")
        check("a solid deleted is made again by the next recompute",
              one["solids"] is not None and len(one["solids"]) == 2
              and sorted(x[2] for x in one["solids"]) == [400.0, 600.0], one)
        check("... without the 'referencing objects might break' question",
              not [b for b in BOXES if "might break" in b], BOXES)
        check("... and nothing invalid", one["invalid"] == [], one)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, "Body", "Split.")
        pump(0.2)
        FreeCADGui.runCommand("Std_Delete")
        pump(0.8)
        doc.recompute()
        pump(0.3)
        gone = state(doc, "after Std_Delete of the Split, recomputed")
        check("the Split deleted takes its solids: the Body is the block again",
              gone["solids"] is None and gone["tip"] == "Block" and gone["vol"] == 1000.0
              and not [o for o in doc.Objects if o.TypeId == "PartDesign::Solid"], gone)
        check("... and nothing invalid or touched", gone["invalid"] == [] and gone["touched"] == [], gone)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
