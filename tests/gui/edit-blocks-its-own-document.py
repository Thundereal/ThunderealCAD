"""What an edit open in one document keeps from being done in another (register 1123).

The user, 2026-12-25: "the editing object in the other document interfere with
deletion in another document, and there is no obvious hint on what's blocking
the deletion". Any edit open anywhere refused every Delete.

A sketch in edit in the first document; the second one in front. Claims:
  - an object of the second that has nothing to do with the sketch: Delete
    deletes it, one undo there brings it back, and the sketch is still in edit
    with its panel;
  - one the sketch reads, and one that reads the sketch: refused, nothing
    deleted, and the line names the sketch and its document;
  - objects of both documents selected: nothing goes, and it is said;
  - a line of the sketch picked with the second in front: the sketch takes it;
  - a value box open in the sketch, an undo asked for in the second document
    before the box is left (a script's; two users' of served documents): done
    there, not taken by the box. An undo in the first is the box's still.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
SAID = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def heard(_notifier, msg, _level):
    if "Delete is not available" in msg:
        SAID.append(msg.strip())


def answer():
    """The question about what refers to a deleted object, and any other box"""
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        b = w.button(QtWidgets.QMessageBox.Yes)
        b.click() if b else w.accept()


def gui(doc):
    return FreeCADGui.getDocument(doc.Name)


def front(doc):
    FreeCADGui.getMainWindow().setActiveWindow(
        gui(doc).mdiViewsOfType("Gui::View3DInventor")[0])
    FreeCAD.setActiveDocument(doc.Name)
    settle(0.5)


def delete(*picks):
    del SAID[:]
    FreeCADGui.Selection.clearSelection()
    for obj, sub in picks:
        FreeCADGui.Selection.addSelection(obj.Document.Name, obj.Name, sub)
    settle(0.3)
    FreeCADGui.runCommand("Std_Delete", 0)
    settle(0.6)


def boxes():
    return [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QLineEdit,
                                                               "DatumValueEditorLine")
            if w.isVisible()]


def claims(A, B, sk):
    def in_edit():
        vp = gui(A).getInEdit()
        return vp is not None and vp.Object == sk

    front(A)
    gui(A).setEdit(sk)
    settle(0.8)
    if not check("the sketch is in edit", in_edit()):
        return
    front(B)
    undos = B.UndoCount
    delete((B.Free, ""))
    check("an object of the second document that has nothing to do with it is deleted",
          B.getObject("Free") is None and not SAID, (B.getObject("Free") is None, SAID))
    check("... in one step of that document", B.UndoCount == undos + 1, (undos, B.UndoCount))
    if B.getObject("Free") is None:
        FreeCADGui.runCommand("Std_Undo", 0)
        settle(0.5)
    check("... one undo there brings it back", B.getObject("Free") is not None)
    front(A)
    check("... and the sketch is in edit with its panel",
          in_edit() and bool(FreeCADGui.Control.activeDialog()),
          (in_edit(), bool(FreeCADGui.Control.activeDialog())))
    front(B)
    for name, what in (("Read", "that the sketch reads"), ("Reads", "that reads the sketch")):
        delete((B.getObject(name), ""))
        check("one %s is refused, by the sketch's name and its document's" % what,
              B.getObject(name) is not None and len(SAID) == 1
              and "Outline" in SAID[0] and A.Label in SAID[0], SAID)
    delete((B.Free, ""), (A.Block, ""))
    check("objects of both documents: nothing goes, and it is said once",
          B.getObject("Free") is not None and A.getObject("Block") is not None
          and len(SAID) == 1 and "Outline" in SAID[0], SAID)
    n = len(sk.Geometry)
    delete((sk, "Edge3"))
    check("a line of the sketch picked: the sketch takes it",
          len(sk.Geometry) == n - 1 and not SAID, (n, len(sk.Geometry), SAID))

    front(A)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(A.Name, sk.Name, "Edge2")
    settle(0.3)
    FreeCADGui.runCommand("Sketcher_ConstrainDistance", 0)
    settle(0.5)
    if not check("a value box open in the sketch", len(boxes()) == 1 and sk.ConstraintCount == 1,
                 (len(boxes()), sk.ConstraintCount)):
        return
    # In one go: the box closes itself, its value kept, once it sees the focus
    # gone, and it is the undo that must not close it
    FreeCAD.setActiveDocument(B.Name)
    B.openTransaction("Length")
    B.Free.Length = 33
    B.commitTransaction()
    FreeCADGui.runCommand("Std_Undo", 0)
    done, box, dims = B.Free.Length.Value == 10, len(boxes()), sk.ConstraintCount
    check("an undo in the second is done there, not taken by the box", done and dims == 1,
          (B.Free.Length, box, dims))
    settle(0.5)
    front(A)
    if not boxes():
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(A.Name, sk.Name, "Edge1")
        settle(0.3)
        FreeCADGui.runCommand("Sketcher_ConstrainDistance", 0)
        settle(0.5)
    n = sk.ConstraintCount
    FreeCADGui.runCommand("Std_Undo", 0)
    settle(0.5)
    check("an undo in the first is the box's: it closes, its dimension gone",
          not boxes() and sk.ConstraintCount == n - 1 and in_edit(),
          (len(boxes()), n, sk.ConstraintCount, in_edit()))


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.Console.AttachObserver(heard)
        timer = QtCore.QTimer()
        timer.timeout.connect(answer)
        timer.start(200)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1)
        A = FreeCAD.newDocument("First")
        B = FreeCAD.newDocument("Second")
        A.UndoMode = B.UndoMode = 1
        # a link between documents wants both on disk
        A.saveAs(os.path.join(OUT, "First.FCStd"))
        B.saveAs(os.path.join(OUT, "Second.FCStd"))
        for name in ("Free", "Read"):
            B.addObject("Part::Box", name)
        A.addObject("Part::Box", "Block")
        sk = A.addObject("Sketcher::SketchObject", "Sketch")
        sk.Label = "Outline"
        for k in range(3):
            sk.addGeometry(Part.LineSegment(V(-30, 10 * k, 0), V(20 + k, 12 * k + 3, 0)), False)
        sk.addProperty("App::PropertyXLink", "From")
        sk.From = B.Read
        reads = B.addObject("App::Link", "Reads")
        reads.LinkedObject = sk
        for d in (B, A):
            d.recompute()
            d.clearUndos()
        settle(0.5)
        claims(A, B, sk)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            gui(FreeCAD.getDocument(name)).resetEdit()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
