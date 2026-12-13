"""An assembly's solve books no step to its edit and changes no file (314).

Every solve of an assembly writes its status properties (SolverDoF,
SolverStatus, ...): a recompute's, a drag's, a joint task's. They are never
saved (Prop_WorkerResult), so the log takes no op of them, and a change the
log takes no op of books no step to an edit (Gui::Document::
slotChangedObject) -- or an edit would count as its own a step it did not
make (the sketch's two-view hang, GuiSketchEditOwnsNoStepOfItsStart).

The scene, with PerViewEdit on and the log on: a sketch in edit in a second
3D view; the assembly put in edit in the first. Claims:
  - the assembly's edit runs alone in its document (it holds a transaction
    across the user's work, ViewProvider::editHoldsTransaction): entering
    it ends the sketch's, so no other edit there can count the assembly's
    solves as its own;
  - the edit's start (its recompute solves) books none of its rows;
  - a solve that changes the status, with a step pending, books no step;
  - a drag -- the step "Move part", preDrag / doDragStep / postDrag as the
    3D view runs them, and the solve a rigid drag runs on each move --
    books no step to the assembly's edit, and the status written by its
    solve is what getSolveStatus() says;
  - the assembly's edit ends asking nothing, and the drag stays;
  - saved, then a solve alone, which writes the status again: the document
    is not modified, and the file holds none of the status.
"""
import os
import tempfile
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
asked = []
STATUS = ("SolverDoF", "SolverStatus", "SolverConflicting", "SolverRedundant",
          "SolverPartiallyRedundant", "SolverMalformed")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def watch_boxes():
    """A message box no row expects is noted and closed, so it fails the
    row instead of hanging the run"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            asked.append((w.objectName(), w.text()))
            w.reject()
    QtCore.QTimer.singleShot(200, watch_boxes)


def activate(view):
    FreeCADGui.getMainWindow().setActiveWindow(view)
    pump(0.2)


def last_seq(doc):
    rows = doc.getTransactionLog()
    return max(r["seq"] for r in rows) if rows else 0


def rows_after(doc, seq):
    return [(r["seq"], r["kind"], r["name"], r["id"]) for r in doc.getTransactionLog()
            if r["seq"] > seq]


def make(doc):
    import JointObject

    asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
    joints = asm.newObject("Assembly::JointGroup", "Joints")
    box = asm.newObject("Part::Box", "Box")
    box2 = asm.newObject("Part::Box", "Box2")
    box.Placement = FreeCAD.Placement(V(10, 20, 30), FreeCAD.Rotation(15, 25, 35))
    box2.Placement = FreeCAD.Placement(V(40, 50, 60), FreeCAD.Rotation(45, 55, 65))
    doc.recompute()
    ground = joints.newObject("App::FeaturePython", "Ground")
    JointObject.GroundedJoint(ground, box2)
    fixed = joints.newObject("App::FeaturePython", "Fixed")
    JointObject.Joint(fixed, 0)
    fixed.Proxy.setJointConnectors(
        fixed, [[box2, ["Face6", "Vertex7"]], [box, ["Face6", "Vertex7"]]])
    doc.recompute()
    return asm, box, fixed


def status(asm):
    s = asm.getSolveStatus()
    return (s["DoF"], s["SolverStatus"]), (asm.SolverDoF, asm.SolverStatus)


def run():
    try:
        import Part

        watch_boxes()
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly").SetBool(
            "SolveInJointCreation", False)
        VIEW.SetBool("PerViewEdit", True)
        doc = FreeCAD.newDocument("SolveBooksNothing")
        doc.UndoMode = 1
        asm, box, fixed = make(doc)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)), False)
        doc.recompute()
        check("the log is on", bool(doc.getTransactionLog()))
        gdoc = FreeCADGui.getDocument(doc.Name)
        pump(0.5)

        v1 = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
        activate(v1)
        FreeCADGui.runCommand("Std_ViewCreate")
        pump(0.5)
        views = gdoc.mdiViewsOfType("Gui::View3DInventor")
        if len(views) != 2:
            note("ABORT no second 3D view")
            return
        v2 = views[1]
        activate(v2)
        gdoc.setEdit(sk, 0)
        pump(1.0)
        check("the sketch is in edit in the second view",
              FreeCADGui.Control.activeTaskDialog(view=v2) is not None)

        activate(v1)
        before = last_seq(doc)
        gdoc.setEdit(asm, 0)
        pump(1.5)
        check("the assembly is in edit in the first view", gdoc.getInEdit() is not None
              and gdoc.getInEdit().TypeId == "AssemblyGui::ViewProviderAssembly")
        check("it runs alone in its document: the sketch's edit has ended",
              FreeCADGui.Control.activeTaskDialog(view=v2) is None
              and gdoc.getInEdit().TypeId == "AssemblyGui::ViewProviderAssembly")
        start = rows_after(doc, before)
        steps = gdoc._editStepsOf(asm)
        check("its start books none of its rows",
              not ({r[3] for r in start} & set(steps)), (start, steps))

        # the fixed joint made revolute, not recomputed: the next solve
        # changes the status
        doc.openTransaction("Revolute")
        fixed.JointType = "Revolute"
        doc.commitTransaction()
        pump(0.3)
        steps = gdoc._editStepsOf(asm)
        # a step pending: one the status writes could be booked to
        doc.openTransaction("Solve")
        doc.getObject("Box2").Label = "Base"
        pending = doc.HasPendingTransaction
        asm.solve()
        after = gdoc._editStepsOf(asm)
        doc.commitTransaction()
        check("a step pending at the solve", pending)
        check("a solve that changes the status books no step", after == steps, (steps, after))
        check("the solve's status, read and kept alike", status(asm) == ((1, 0), (1, 0)),
              status(asm))

        # the drag
        doc.openTransaction("Revolute back")
        fixed.JointType = "Fixed"
        doc.commitTransaction()
        pump(0.3)
        steps = gdoc._editStepsOf(asm)
        start = box.Placement
        doc.openTransaction("Move part")
        asm.preDrag([box])
        dragged = status(asm)
        box.Placement = FreeCAD.Placement(V(0, 0, 5), FreeCAD.Rotation()).multiply(box.Placement)
        asm.doDragStep()
        # a rigid drag's move solves whole, the step "Move part" pending
        # (ViewProviderAssembly, forceSolveOnMoveForRigid)
        pending = doc.HasPendingTransaction
        asm.solve()
        asm.postDrag()
        after = gdoc._editStepsOf(asm)
        doc.commitTransaction()
        pump(0.3)
        check("the drag's solve: fully constrained, read and kept alike",
              dragged == ((0, 0), (0, 0)), dragged)
        check("the move's solve: a step pending", pending)
        check("the drag books no step to the assembly's edit", after == steps, (steps, after))
        moved = box.Placement

        del asked[:]
        activate(v1)
        gdoc.resetEdit()
        pump(1.0)
        check("the assembly's edit ended asking nothing", asked == [], asked)
        check("and the drag stays", box.Placement.isSame(moved, 1e-6),
              (box.Placement, moved, start))
        check("no edit left", gdoc.getInEdit() is None)

        # saved; then a solve alone. A change to a joint touches the
        # assembly, whose recompute solves, and a touched object keeps the
        # document modified past a save: so with nothing touched the status
        # is the joints' own, and the solve writes it again unchanged
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "SolveBooksNothing.FCStd")
        doc.openTransaction("Suppress")
        fixed.Suppressed = True
        doc.recompute()
        doc.commitTransaction()
        touched = [o.Name for o in doc.Objects if "Touched" in o.State]
        check("nothing touched", touched == [], touched)
        # Saved through the Gui document: App's save leaves its flag alone
        doc.saveAs(path)
        gdoc.save()
        pump(0.5)
        check("saved: not modified", gdoc.Modified is False, gdoc.Modified)

        class Writes:
            seen = []

            def slotChangedObject(self, obj, prop):
                if obj.Name == "Assembly" and prop in STATUS:
                    self.seen.append(prop)

        writes = Writes()
        FreeCAD.addDocumentObserver(writes)
        try:
            asm.solve()
        finally:
            FreeCAD.removeDocumentObserver(writes)
        pump(0.5)
        check("a solve alone wrote the status", set(writes.seen) == set(STATUS)
              and status(asm) == ((6, 0), (6, 0)), (writes.seen, status(asm)))
        check("and left the document not modified", gdoc.Modified is False, gdoc.Modified)
        doc.save()
        with zipfile.ZipFile(path) as z:
            xml = z.read("Document.xml").decode("utf-8")
        held = [name for name in STATUS if '"%s"' % name in xml]
        check("the file holds none of the status", 'name="Assembly"' in xml and held == [], held)
        check("nothing asked", asked == [], asked)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            try:
                FreeCADGui.getDocument(name).resetEdit()
            except Exception:
                pass
            FreeCAD.closeDocument(name)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly").RemBool(
            "SolveInJointCreation")
        VIEW.RemBool("PerViewEdit")
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
