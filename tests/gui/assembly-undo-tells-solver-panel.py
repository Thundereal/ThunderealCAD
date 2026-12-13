"""An undo or a redo during an assembly's edit shows the status it put back (314).

The assembly's solve status is kept in properties (SolverDoF, SolverStatus,
...) that a step's recompute writes, so an undo or a redo puts back the
status of the step it lands on, and the values the solver messages panel
reads follow them. The panel is told by the assembly's signal, which a
write made during an undo or a redo does not send: the panel kept showing
the status from before the undo.

The case, with the Assembly workbench active and PerViewEdit on: two boxes,
the second grounded, a fixed joint between them and a second one,
suppressed; the assembly in edit in one 3D view, a second 3D view beside it.
The joint is changed by a script, as from the tree or the property editor:
that step is no step of the edit's, so the edit's view does not list it
(docs/MultiViewEdit.md sec 12.9) -- the user takes it back in the other 3D
view, which does. Claims:
  - in the assembly's edit, the panel says "Fully constrained";
  - a step suppressing the fixed joint (recomputed): 6 degrees of freedom;
  - its undo, in the other view: back in the edit's view the panel says
    "Fully constrained" again, told once (AssemblyApp._solverUpdates);
  - its redo there: 6 degrees of freedom again, told once;
  - an undo made with the edit ended, and then the edit entered again: the
    panel shows the status the undo put back.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
asked = []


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


def activate(view):
    FreeCADGui.getMainWindow().setActiveWindow(view)
    pump(0.3)


def command(view, name):
    """A command as the user runs it, in `view` made the active one: Std_Undo
    and Std_Redo go to the active view, and take what it lists"""
    activate(view)
    FreeCADGui.runCommand(name)


def watch_boxes():
    """A message box no row expects is noted and closed, so it fails the
    row instead of hanging the run"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            asked.append((w.objectName(), w.text()))
            w.reject()
    QtCore.QTimer.singleShot(200, watch_boxes)


def panel():
    """What the solver messages panel says: its status and its link. A
    panel let go of is deleted later, which a nested loop does not run"""
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    mw = FreeCADGui.getMainWindow()
    texts = []
    for name in ("labelStatus", "labelStatusLink"):
        shown = [w.text() for w in mw.findChildren(QtWidgets.QLabel, name) if w.isVisible()]
        texts.append(shown[0] if len(shown) == 1 else shown)
    return tuple(texts)


def says(dof):
    p = panel()
    if dof == 0:
        return p[0] == "Fully constrained", p
    return p[1] == "%d Degrees of Freedom" % dof, p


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
    second = joints.newObject("App::FeaturePython", "Fixed2")
    JointObject.Joint(second, 0)
    second.Proxy.setJointConnectors(
        second, [[box2, ["Face1", "Vertex1"]], [box, ["Face2", "Vertex5"]]])
    second.Suppressed = True
    doc.recompute()
    return asm, fixed


def run():
    try:
        import AssemblyApp

        watch_boxes()
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        prefs.SetBool("SolveInJointCreation", False)
        VIEW.SetBool("PerViewEdit", True)
        FreeCADGui.activateWorkbench("AssemblyWorkbench")
        doc = FreeCAD.newDocument("UndoPanel")
        doc.UndoMode = 1
        asm, fixed = make(doc)
        doc.clearUndos()
        gdoc = FreeCADGui.getDocument(doc.Name)
        v1 = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
        activate(v1)
        FreeCADGui.runCommand("Std_ViewCreate")
        pump(0.5)
        views = gdoc.mdiViewsOfType("Gui::View3DInventor")
        if not check("a second 3D view", len(views) == 2, views):
            return
        v2 = views[1]
        activate(v1)
        gdoc.setEdit(asm.Name)
        pump(1.5)
        check("the assembly is in edit", gdoc.getInEdit() is not None)
        ok, p = says(0)
        check("on entry the panel says it is fully constrained", ok, p)

        doc.openTransaction("Suppress")
        fixed.Suppressed = True
        doc.recompute()
        doc.commitTransaction()
        pump(0.5)
        ok, p = says(6)
        check("the step: 6 degrees of freedom", ok, p)

        for what, cmd, suppressed, dof in (("undo", "Std_Undo", False, 0),
                                           ("redo", "Std_Redo", True, 6)):
            told = AssemblyApp._solverUpdates()
            command(v2, cmd)
            pump(0.5)
            activate(v1)
            told = AssemblyApp._solverUpdates() - told
            if not check("the %s ran (the fixed joint's suppression %s)" % (what, suppressed),
                         fixed.Suppressed is suppressed,
                         (fixed.Suppressed, doc.UndoNames, doc.RedoNames)):
                return
            check("the %s: the assembly still in edit" % what,
                  gdoc.getInEdit() is not None
                  and gdoc.getInEdit().TypeId == "AssemblyGui::ViewProviderAssembly")
            status = asm.getSolveStatus()
            note("INFO after the %s: getSolveStatus DoF %s, SolverStatus %s; properties %s, %s"
                 % (what, status["DoF"], status["SolverStatus"], asm.SolverDoF, asm.SolverStatus))
            ok, p = says(dof)
            check("the %s: the panel shows the status it put back" % what, ok, p)
            check("the %s: told once" % what, told == 1, told)

        activate(v1)
        gdoc.resetEdit()
        pump(0.5)
        command(v1, "Std_Undo")
        pump(0.5)
        check("an undo with the edit ended ran", fixed.Suppressed is False,
              (fixed.Suppressed, doc.UndoNames, doc.RedoNames))
        activate(v1)
        gdoc.setEdit(asm.Name)
        pump(1.5)
        ok, p = says(0)
        check("the edit entered after it: the panel shows the status the undo put back", ok, p)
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
