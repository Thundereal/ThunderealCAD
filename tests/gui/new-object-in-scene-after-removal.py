"""A new object is put into the 3D scene though a deleted one had its address.

Found 2026-12-04, as a datum point that in one run of five was never picked:
after a child had left a body -- a datum line made in it and deleted -- an
object made next could stay out of the 3D view for good. Not drawn, not
picked, its Visibility true, its root node nowhere in the view's scene graph;
hiding and showing it, a recompute, a redraw, moving it did not bring it.

Gui::Document keeps which view providers a parent claims in a map keyed by
the view provider's address, and a view provider that went with its object
stayed in it. A view provider made next at the same address -- the
allocator's choice, on Linux about one new object in 30 to 60 after such a
deletion -- was taken for claimed, and the viewer did not hang its root into
the scene. The entry is taken out now when the view provider leaves the
document.

Which address a new view provider gets cannot be asked for from here, so the
claim is over many rounds. One round: a datum line of PartDesign into the
body and deleted again, then a datum point of Part made in the document; its
root node is looked for in the view's scene graph; the point is deleted.
ROUNDS of them, and none may be missing. On the code before the fix a round
missed in 1 of 30, 1 of 60, 1 of 60 and 2 of 60 (2026-12-04, Linux): at one
in 40 a run of 200 rounds misses at least once with odds of 99 in 100. A
pass does not prove the fix by itself; a failure proves the defect.

Claims:
  - the scene graph is searched right: a point made with no deletion before
    it is found in it, and deleted it is not;
  - not by the allocator's luck: a child of a body deleted and brought back
    by an undo is under its body once, in the scene graph and in the model
    tree; taken out of the body then, it hangs in the scene once, not under
    the body (before the fix it was nowhere: counted as claimed twice); put
    back, it is under the body once;
  - a body deleted alone: its children, left in the document, hang in the
    scene once each; deleted with its children: none of their roots is in
    the scene;
  - ROUNDS rounds, the document's undo off: every new point's root is in the
    scene graph;
  - the same with undo on, the deletions in transactions.

Needs a view, so a screen: under QT_QPA_PLATFORM=offscreen it says SKIP.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
DOC = "NewObjectInScene"
V = FreeCAD.Vector
S = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def doc():
    return FreeCAD.getDocument(DOC)


ROUNDS = 200


def scene_path(node):
    """How long the path to a node is in the view's scene graph; 0 if the
    node is not in it."""
    from pivy import coin
    search = coin.SoSearchAction()
    search.setNode(node)
    search.setSearchingAll(True)
    search.apply(view().getSceneGraph())
    path = search.getPath()
    return path.getLength() if path else 0


def below(node, parent):
    from pivy import coin
    search = coin.SoSearchAction()
    search.setNode(node)
    search.setSearchingAll(True)
    search.apply(parent)
    return search.getPath() is not None


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note("SKIP a new object is put into the 3D scene | the platform is offscreen; run on a "
             "screen (xvfb is one)")
        STEPS[:] = []
        return
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    mw().showNormal()
    mw().setGeometry(QtCore.QRect(40, 40, 1000, 700))
    pump(30)
    d = FreeCAD.newDocument(DOC)
    body = d.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 100
    d.recompute()
    pump(60)
    view().viewIsometric()
    view().fitAll()
    pump(60)


def control():
    d = doc()
    d.UndoMode = 0
    point = d.addObject("Part::DatumPoint", "Control")
    d.recompute()
    pump(30)
    root = point.ViewObject.RootNode
    length = scene_path(root)
    check("a datum point made with no deletion before it: its root is in the view's scene "
          "graph", length > 0, "path length %d" % length)
    d.removeObject("Control")
    d.recompute()
    pump(30)
    length = scene_path(root)
    check("deleted, its root is not in the scene graph", length == 0, "path length %d" % length)


def rounds(undo):
    d = doc()
    body = d.getObject("Body")
    d.UndoMode = 1 if undo else 0
    missing = []
    for k in range(1, ROUNDS + 1):
        if undo:
            d.openTransaction("a line")
        line = body.newObject("PartDesign::Line", "Line")
        d.recompute()
        if undo:
            d.commitTransaction()
            d.openTransaction("delete it")
        pump(3)
        d.removeObject(line.Name)
        d.recompute()
        if undo:
            d.commitTransaction()
        pump(3)
        point = d.addObject("Part::DatumPoint", "Point")
        d.recompute()
        pump(3)
        if scene_path(point.ViewObject.RootNode) == 0:
            missing.append(k)
        d.removeObject(point.Name)
        d.recompute()
        pump(3)
    check("%d rounds of a datum line into the body and deleted, then a datum point made, the "
          "document's undo %s: every new point's root is in the view's scene graph"
          % (ROUNDS, "on" if undo else "off"), not missing,
          "missing in rounds %s" % missing if missing else "none missing")


def paths_to(node):
    from pivy import coin
    search = coin.SoSearchAction()
    search.setNode(node)
    search.setSearchingAll(True)
    search.setInterest(coin.SoSearchAction.ALL)
    search.apply(view().getSceneGraph())
    return search.getPaths().getLength()


def tree_rows(label):
    """The rows of the model tree with a label: the label of the row above
    each. None where the tree cannot be read."""
    rows = []
    try:
        for tree in mw().findChildren(QtWidgets.QTreeWidget):
            if not tree.isVisible():
                continue
            root = tree.invisibleRootItem()
            stack = [(root.child(i), None) for i in range(root.childCount())]
            while stack:
                item, above = stack.pop()
                text = item.text(0)
                if text == label:
                    rows.append(above)
                stack.extend((item.child(i), text) for i in range(item.childCount()))
    except RuntimeError:
        return None
    return rows


def undone():
    """A child deleted and brought back by an undo: under its body once; and
    taken out of the body after that, at the scene's root. This one does not
    wait for the allocator: before the fix the child brought back was counted
    as claimed twice, and stayed out of the scene when it left the body."""
    d = doc()
    body = d.getObject("Body")
    d.UndoMode = 1
    d.openTransaction("a line")
    line = body.newObject("PartDesign::Line", "Kept")
    d.recompute()
    d.commitTransaction()
    pump(30)
    d.openTransaction("delete it")
    d.removeObject("Kept")
    d.recompute()
    d.commitTransaction()
    pump(30)
    d.undo()
    d.recompute()
    pump(60)
    line = d.getObject("Kept")
    if line is None:
        note("SKIP an undo of a child's deletion | the undo did not bring the line back")
        return
    root = line.ViewObject.RootNode
    under = below(root, body.ViewObject.RootNode)
    count = paths_to(root)
    check("an undo of a child's deletion puts the child back under its body in the scene "
          "graph, once", under and count == 1 and line in body.Group,
          "below the body's root %s, %d paths to it in the scene, in the body's Group %s"
          % (under, count, line in body.Group))
    pump(60)
    rows = tree_rows("Kept")
    if rows is None:
        note("SKIP and in the model tree it is one row, under the body | the tree's rows could "
             "not be read")
    else:
        check("and in the model tree it is one row, under the body", rows == ["Body"], rows)
    body.removeObject(line)
    d.recompute()
    pump(60)
    under = below(root, body.ViewObject.RootNode)
    count = paths_to(root)
    check("taken out of its body then, the child hangs in the scene, once and not under the "
          "body", count == 1 and not under and line not in body.Group,
          "%d paths to it in the scene, below the body's root %s, in the body's Group %s"
          % (count, under, line in body.Group))
    body.addObject(line)
    d.recompute()
    pump(60)
    under = below(root, body.ViewObject.RootNode)
    count = paths_to(root)
    check("put back into the body, it is under the body once", under and count == 1,
          "below the body's root %s, %d paths to it in the scene" % (under, count))


def body_deleted():
    """A body deleted alone leaves its children in the document: they hang
    in the scene themselves then. Deleted with them, nothing of them does."""
    d = doc()
    d.UndoMode = 0
    for with_children in (False, True):
        body = d.addObject("PartDesign::Body", "Other")
        box = body.newObject("PartDesign::AdditiveBox", "OtherBox")
        line = body.newObject("PartDesign::Line", "OtherLine")
        d.recompute()
        pump(40)
        roots = [box.ViewObject.RootNode, line.ViewObject.RootNode]
        if with_children:
            body.removeObjectsFromDocument()
        d.removeObject(body.Name)
        d.recompute()
        pump(60)
        counts = [paths_to(r) for r in roots]
        if with_children:
            check("a body deleted with its children: none of their roots is in the scene graph",
                  counts == [0, 0], "paths to the box's and the line's root: %s" % counts)
        else:
            left = [o.Name for o in (d.getObject("OtherBox"), d.getObject("OtherLine")) if o]
            check("a body deleted alone: its children, left in the document, hang in the scene "
                  "graph once each", counts == [1, 1] and len(left) == 2,
                  "paths to the box's and the line's root: %s; left in the document %s" % (counts, left))
            for name in left:
                d.removeObject(name)
            d.recompute()
            pump(40)


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, control, undone, body_deleted, lambda: rounds(False), lambda: rounds(True)]


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (getattr(step, "__name__", "step"),
                                  traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(500, advance)


QtCore.QTimer.singleShot(2500, advance)
