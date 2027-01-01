"""The DAG view is told of an object in any order, and the program lives.

Register 1653. With the view switched on, making a sketch ended the program: the
view provider gives the object the look of its kind while it is attached, which is
before the view is told of the object, and the view took the object's record for
there. It is off in a fresh profile; the run starts with it on (GT_SEED_CFG).

Claims, each with the view showing every object of the document once, by label,
and a line for every link:
  - a body, a box, a sketch, a datum plane, a shape binder, a sub-shape binder made;
  - each step undone, then redone;
  - a sketch in edit and out again; one deleted while it is in edit;
  - an object selected while it is being made; a document selected alone;
  - the file saved, closed and opened;
  - a label changed;
  - the view switched on with a document open, and that document taken in while
    an object is being added to it.
"""

import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH, TEXT = 2, 8  # QGraphicsItem.type()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def shown():
    """The labels and the number of lines of the scene the view shows now"""
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        scene = view.scene()
        if scene is None or scene.metaObject().className() != "Gui::DAG::Model":
            continue
        items = scene.items()
        words = [i.toGraphicsObject() for i in items if i.type() == TEXT]
        texts = sorted(w.toPlainText() for w in words)
        lines = sum(1 for i in items if i.type() == PATH)
        # Let go without the items going with them, and not kept either: one kept
        # for an item since deleted is given again for the next at its address
        for wrapper in words + items:
            shiboken6.invalidate(wrapper)
        return texts, lines
    return None, None


def whole(doc, what):
    settle()
    FreeCAD.setActiveDocument(doc.Name)
    settle(100)
    labels, lines = shown()
    links = sum(len(set(o.OutList)) for o in doc.Objects)
    check(
        what,
        labels == sorted(o.Label for o in doc.Objects) and lines == links,
        (labels, lines, links),
    )


def step(doc, name, make):
    doc.openTransaction(name)
    try:
        return make()
    finally:
        doc.commitTransaction()


class SelectsWhatIsMade:
    """Selects an object when its look is written by its view provider, which is
    while that is being attached and the object not announced yet"""

    def __init__(self):
        self.seen = []

    def slotChangedObject(self, obj, prop):
        if self.seen or prop != "ElementAppearance":
            return
        if FreeCADGui.getDocument(obj.Document.Name).getObject(obj.Name):
            self.seen.append(obj.Name)
            FreeCADGui.Selection.addSelection(obj.Document.Name, obj.Name)


def made_and_undone(doc):
    body = step(doc, "Body", lambda: doc.addObject("PartDesign::Body", "Body"))
    box = step(doc, "Box", lambda: body.newObject("PartDesign::AdditiveBox", "Box"))
    doc.recompute()
    whole(doc, "a body and a box")
    for type_, name in (
        ("Sketcher::SketchObject", "Sketch"),
        ("PartDesign::Plane", "Plane"),
        ("PartDesign::ShapeBinder", "Binder"),
        ("PartDesign::SubShapeBinder", "SubBinder"),
    ):
        note("INFO making " + name)
        obj = step(doc, name, lambda: body.newObject(type_, name))
        if name == "Binder":
            obj.Support = (box, ["Face1"])
        doc.recompute()
        whole(doc, "one more: " + name)
    names = [o.Name for o in doc.Objects]
    count = doc.UndoCount
    for _ in range(count):
        doc.undo()
        settle(50)
    whole(doc, "all undone")
    for _ in range(count):
        doc.redo()
        settle(50)
    check(
        "redo gave every object back",
        [o.Name for o in doc.Objects] == names,
        [o.Name for o in doc.Objects],
    )
    whole(doc, "all redone")


def edited(doc):
    gui = FreeCADGui.getDocument(doc.Name)
    gui.setEdit("Sketch")
    settle(600)
    gui.resetEdit()
    whole(doc, "a sketch in edit and out again")
    sketch = doc.Body.newObject("Sketcher::SketchObject", "Going")
    gui.setEdit(sketch.Name)
    settle(600)
    doc.removeObject(sketch.Name)
    settle(300)
    gui.resetEdit()
    whole(doc, "a sketch deleted while in edit")


def selected(doc):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Box")
    settle(100)
    watch = SelectsWhatIsMade()
    FreeCAD.addDocumentObserver(watch)
    try:
        doc.addObject("Sketcher::SketchObject", "Chosen")
    finally:
        FreeCAD.removeDocumentObserver(watch)
    check("it was selected while it was made", watch.seen == ["Chosen"], watch.seen)
    whole(doc, "an object selected while it is made")

    FreeCADGui.Selection.addSelection(doc.Name, "")
    FreeCADGui.Selection.clearSelection()
    whole(doc, "a document selected alone")


def opened(doc):
    path = os.path.join(OUT, "dag.FCStd")
    labels = sorted(o.Label for o in doc.Objects)
    doc.recompute()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    settle()
    doc = FreeCAD.openDocument(path)
    settle(1000)
    check("the file has them all", sorted(o.Label for o in doc.Objects) == labels)
    whole(doc, "the file opened")
    doc.Box.Label = "Another name"
    whole(doc, "a label changed")


def switched_on_late():
    """A view switched on has no document until one is activated or something in it
    selected: here it takes one in while an object is being added to it"""
    group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/DockWindows/DAGView")
    group.SetBool("Enabled", False)
    settle(1500)
    check("switched off, the view is gone", shown() == (None, None))
    doc = FreeCAD.newDocument("Late")
    group.SetBool("Enabled", True)
    settle(1500)
    watch = SelectsWhatIsMade()
    FreeCAD.addDocumentObserver(watch)
    try:
        doc.addObject("Sketcher::SketchObject", "First")
    finally:
        FreeCAD.removeDocumentObserver(watch)
    check("its first object was selected while it was made", watch.seen == ["First"], watch.seen)
    FreeCADGui.Selection.clearSelection()
    whole(doc, "the view switched on late has it once")


def run():
    if not check(
        "the DAG view is there (GT_SEED_CFG)",
        any(
            w.metaObject().className() == "Gui::DAG::View"
            for w in QtWidgets.QApplication.allWidgets()
        ),
    ):
        return
    doc = FreeCAD.newDocument("Dag")
    doc.UndoMode = 1
    made_and_undone(doc)
    edited(doc)
    selected(doc)
    opened(doc)
    switched_on_late()


def start():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, start)
