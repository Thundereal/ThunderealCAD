"""An annotation is one object: what it is on is its own (register 975, step 2).

The user, 2026-12-23: a distance between two points made three entries in the tree, the
dimension and a "Feature" for each point, and what the dimension was on could be read and
changed on those entries only.

A 60 x 40 x 10 Body with a hole of 6. Claims:

  - a distance between two corners picked: one new object, the dimension, 60; no Feature
    object; its References and SecondReferences are shown among its properties, each a corner
    of the solid; one undo step, which leaves nothing of it;
  - a datum, a tolerance, a diameter and a note by their commands: one object each;
  - the axis a position is on is drawn dashed while the tolerance is selected, and not
    before or after;
  - a document saved before (PMITests/data/before-975-kinds.FCStd, a Feature object for each
    place) opens with no Feature object in it and none in the tree, not marked changed, with
    nothing to undo; saved and opened again it reads the same.
"""

import os
import shutil
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = App.Vector
state = {"done": False}
boxes = []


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


def sweep():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            boxes.append(w.text())
            w.close()


SWEEPER = QtCore.QTimer()
SWEEPER.timeout.connect(sweep)
SWEEPER.start(200)


def element(shape, kind, *points):
    import Part

    for i, e in enumerate(getattr(shape, "Vertexes" if kind == "Vertex" else kind + "s")):
        if all(e.distToShape(Part.Vertex(p))[0] < 1e-6 for p in points):
            return "%s%d" % (kind, i + 1)
    raise AssertionError("no %s at %s" % (kind, points))


def face(shape, point):
    for i, f in enumerate(shape.Faces):
        if f.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def middle(element):
    return element.Point if element.ShapeType == "Vertex" else element.CenterOfMass


def on(refs):
    """Where references are: each element's kind and the middle of it"""
    out = []
    for obj, subs in refs:
        for sub in subs:
            c = middle(obj.Shape.getElement(sub))
            out.append((obj.Name, sub.rstrip("0123456789"), round(c.x, 4), round(c.y, 4),
                        round(c.z, 4)))
    return out


def picked(solid, shape, subs):
    """What is expected of picks on the tip: the same elements, of the solid"""
    return [
        (solid.Name, sub.rstrip("0123456789"), round(c.x, 4), round(c.y, 4), round(c.z, 4))
        for sub in subs for c in [middle(shape.getElement(sub))]]


def features(doc):
    return [o.Name for o in doc.Objects if o.TypeId == "PMI::TolerancedFeature"]


def tree_labels():
    """Every entry of the model tree"""
    out = []
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        it = QtWidgets.QTreeWidgetItemIterator(tree)
        while it.value():
            out.append(it.value().text(0))
            it += 1
    return out


def dashed_points(obj):
    """How many points of dashed lines are drawn under the object's root now"""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(coin.SoDrawStyle.getClassTypeId())
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(False)
    search.apply(obj.ViewObject.RootNode)
    points = 0
    paths = search.getPaths()
    for i in range(paths.getLength()):
        path = paths[i]
        style = path.getTail()
        if style.linePattern.getValue() == 0xFFFF:
            continue
        parent = path.getNodeFromTail(1)
        for k in range(parent.getNumChildren()):
            child = parent.getChild(k)
            if child.isOfType(coin.SoCoordinate3.getClassTypeId()):
                points += child.point.getNum()
    return points


def run_on(doc, part, command, *subs):
    """What the command makes of the picks on the part's tip: the objects new in the
    document"""
    del boxes[:]
    before = [o.Name for o in doc.Objects]
    Gui.Selection.clearSelection()
    for sub in subs:
        Gui.Selection.addSelection(doc.Name, part.Name, "%s.%s" % (part.Tip.Name, sub))
    Gui.runCommand(command)
    settle(1)
    sweep()
    if Gui.ActiveDocument.getInEdit():
        Gui.ActiveDocument.resetEdit()
        settle(0.5)
    return [o for o in doc.Objects if o.Name not in before]


def made():
    Gui.activateWorkbench("PartDesignWorkbench")
    doc = App.newDocument("PMIOwnReferences")
    doc.UndoMode = 1
    part = doc.addObject("PartDesign::Body", "Body")
    box = part.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 60, 40, 10
    hole = part.newObject("PartDesign::SubtractiveCylinder", "Hole")
    hole.Radius, hole.Height = 3, 10
    hole.Placement = App.Placement(V(30, 20, 0), App.Rotation())
    doc.recompute()
    settle(1)
    shape = part.Tip.Shape
    # The first makes the set and the solid body too: not what is counted
    first = run_on(doc, part, "PMI_Datum", face(shape, V(5, 5, 0)))
    datum = [o for o in first if o.TypeId == "PMI::Datum"]
    check("a datum: one annotation, no Feature object",
          len(datum) == 1 and not features(doc), [o.Name for o in first])
    solid = part.SolidBodies[0]

    undo, names = doc.UndoCount, [o.Name for o in doc.Objects]
    corners = [element(shape, "Vertex", V(x, 0, 10)) for x in (0, 60)]
    new = run_on(doc, part, "PMI_Dimension", *corners)
    check("two corners: no message", not boxes, boxes)
    if check("two corners: one new object, the dimension",
             [o.TypeId for o in new] == ["PMI::Dimension"], [o.Name for o in new]):
        dim = new[0]
        check("... the distance between them, 60",
              dim.Type == "Distance" and abs(dim.Nominal.Value - 60) < 1e-6
              and dim.Condition == "Ok", (dim.Type, dim.Nominal, dim.ConditionMessage))
        check("... on a corner of the solid each side",
              on(dim.References) == picked(solid, shape, corners[:1])
              and on(dim.SecondReferences) == picked(solid, shape, corners[1:]),
              (dim.References, dim.SecondReferences))
        shown = [p for p in ("References", "ReferenceKind", "SecondReferences", "SecondKind")
                 if "Hidden" not in dim.getTypeOfProperty(p)
                 and "Hidden" not in dim.getPropertyStatus(p)]
        check("... which its properties show", len(shown) == 4, shown)
        check("... and one entry more in the tree, none called Feature",
              tree_labels().count(dim.Label) == 1
              and not [t for t in tree_labels() if t.startswith("Feature")],
              [t for t in tree_labels() if t.startswith("Feature")])
        check("... one undo step", doc.UndoCount == undo + 1, (undo, doc.UndoCount))
        Gui.Selection.clearSelection()
        doc.undo()
        settle(1)
        check("... undone, nothing is left of it",
              [o.Name for o in doc.Objects] == names,
              [o.Name for o in doc.Objects if o.Name not in names])
        doc.redo()
        settle(1)
        dim = doc.getObject(dim.Name)
        check("... and done again it is as it was",
              dim is not None and on(dim.References) == picked(solid, shape, corners[:1])
              and abs(dim.Nominal.Value - 60) < 1e-6, dim and (dim.References, dim.Nominal))

    bore = face(shape, V(33, 20, 5))
    for what, command, subs, kind in (
            ("a tolerance on the hole", "PMI_GeometricTolerance", [bore],
             "PMI::GeometricTolerance"),
            ("a diameter", "PMI_Dimension", [bore], "PMI::Dimension"),
            ("a note", "PMI_Note", [face(shape, V(5, 5, 10))], "PMI::Note")):
        new = run_on(doc, part, command, *subs)
        check("%s: one new object" % what, [o.TypeId for o in new] == [kind],
              [o.Name for o in new])
        if new:
            check("%s: on the solid's own element" % what,
                  on(new[0].References) == picked(solid, shape, subs), new[0].References)
    check("no Feature object in the document", not features(doc), features(doc))

    position = [o for o in doc.Objects if o.TypeId == "PMI::GeometricTolerance"]
    if check("the tolerance on the hole is on its axis",
             len(position) == 1 and position[0].ReferenceKind == "Axis",
             [o.ReferenceKind for o in position]):
        gt = position[0]
        Gui.Selection.clearSelection()
        settle(0.5)
        check("its axis is not drawn while nothing is selected", dashed_points(gt) == 0,
              dashed_points(gt))
        Gui.Selection.addSelection(doc.Name, gt.Name)
        settle(0.5)
        check("selected, its axis is drawn dashed", dashed_points(gt) >= 2, dashed_points(gt))
        Gui.ActiveDocument.ActiveView.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        settle(1)
        Gui.ActiveDocument.ActiveView.saveImage(os.path.join(OUT, "axis.png"), 1200, 800,
                                                "#FFFFFF")
        Gui.Selection.clearSelection()
        settle(0.5)
        check("and gone when it is not", dashed_points(gt) == 0, dashed_points(gt))
    App.closeDocument(doc.Name)
    settle(0.5)


def said(doc):
    out = []
    for o in sorted(doc.Objects, key=lambda o: o.Name):
        if not o.TypeId.startswith("PMI::") or "References" not in o.PropertiesList:
            continue
        if o.TypeId == "PMI::TolerancedFeature":
            continue
        out.append((o.Name, o.Condition, getattr(o, "EquivalentText", ""),
                    [(r[0].Name, tuple(r[1])) for r in o.References], o.ReferenceKind,
                    [(r[0].Name, tuple(r[1])) for r in getattr(o, "SecondReferences", [])]))
    return out


def old():
    import PMITests

    source = os.path.join(os.path.dirname(PMITests.__file__), "data", "before-975-kinds.FCStd")
    if not check("the document of before is with the tests", os.path.exists(source), source):
        return
    path = os.path.join(OUT, "before.FCStd")
    shutil.copy(source, path)
    doc = App.openDocument(path)
    settle(2)
    was = said(doc)
    check("opened: annotations on the part", len([s for s in was if s[3]]) >= 8, len(was))
    check("opened: no Feature object, none in the tree",
          not features(doc) and not [t for t in tree_labels() if t.startswith("Feature")],
          (features(doc), [t for t in tree_labels() if t.startswith("Feature")]))
    check("opened: not marked changed", not Gui.getDocument(doc.Name).Modified)
    check("opened: nothing to undo", doc.UndoCount == 0, doc.UndoNames)
    check("opened: nothing waits for a recompute",
          not [o.Name for o in doc.Objects if "Touched" in o.State],
          [o.Name for o in doc.Objects if "Touched" in o.State])
    again = os.path.join(OUT, "after.FCStd")
    doc.saveAs(again)
    App.closeDocument(doc.Name)
    settle(0.5)
    doc = App.openDocument(again)
    settle(2)
    check("saved and opened again: the same, no Feature object",
          said(doc) == was and not features(doc),
          [(a, b) for a, b in zip(was, said(doc)) if a != b][:3])
    check("saved and opened again: not marked changed", not Gui.getDocument(doc.Name).Modified)
    check("saved and opened again: nothing waits for a recompute",
          not [o.Name for o in doc.Objects
               if "Touched" in o.State or "MigrationPending" in o.State],
          [(o.Name, o.State) for o in doc.Objects
           if "Touched" in o.State or "MigrationPending" in o.State][:4])
    App.closeDocument(doc.Name)


def run():
    try:
        made()
        old()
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
