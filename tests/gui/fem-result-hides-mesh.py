"""A CalculiX result shown after a solve is not drawn under the FEM mesh.

Register 765. The CalculiX solver loads its result into a pipeline and shows
it, coloured by a field, but left the analysis's mesh shown where it was: the
two drew in the same place and fought, the result's colours in patches
through the mesh's. A FEM panel opened on any object hides the meshes
(femviewprovider/view_base_femobject.py), so solving from the solver's panel
was spared, and Run solver from the toolbar was not.

Claims, on a meshed steel bar in an analysis, its mesh shown:
  - solved with Run solver (FEM_SolverRun), the result pipeline is shown and
    the mesh is hidden;
  - the mesh shown again by hand and the analysis solved again, the result is
    shown and the mesh hidden again.
"""
import os
import shutil
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "FemResultHidesMesh"
STEPS = []
STATE = {}


def ccx_binary():
    """The CalculiX binary the solver would run: the Ccx preferences' one, or ccx on
    PATH (as femtest's test_motionloads finds it). None if there is none."""
    binary = (
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Fem/Ccx")
        .GetString("ccxBinaryPath", "")
        .strip()
    )
    return shutil.which(binary) if binary else shutil.which("ccx")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def face_at(shape, axis, value):
    for i, f in enumerate(shape.Faces):
        if abs(getattr(f.CenterOfMass, axis) - value) < 1e-6:
            return "Face%d" % (i + 1)
    return None


@step(1500)
def the_bar():
    import Materials
    import ObjectsFem
    doc = FreeCAD.newDocument(DOC)
    bar = doc.addObject("Part::Box", "Bar")
    bar.Length, bar.Width, bar.Height = 100, 10, 10
    doc.recompute()
    analysis = ObjectsFem.makeAnalysis(doc, "Analysis")
    material = ObjectsFem.makeMaterialSolid(doc, "Steel")
    manager = Materials.MaterialManager()
    for uuid in manager.Materials:
        card = manager.getMaterial(uuid)
        if card.Name == "Steel-Generic":
            material.Material = card.Properties
            material.UUID = card.UUID
            break
    analysis.addObject(material)
    fixed = ObjectsFem.makeConstraintFixed(doc, "Fixed")
    fixed.References = [(bar, face_at(bar.Shape, "x", 0))]
    analysis.addObject(fixed)
    force = ObjectsFem.makeConstraintForce(doc, "Force")
    force.References = [(bar, face_at(bar.Shape, "x", 100))]
    force.Force = "200 N"
    force.Direction = (bar, [face_at(bar.Shape, "z", 10)])
    analysis.addObject(force)
    mesh = ObjectsFem.makeMeshNetgenLegacy(doc, "Mesh")
    mesh.Shape = bar
    analysis.addObject(mesh)
    solver = ObjectsFem.makeSolverCalculiX(doc, "CalculiX")
    analysis.addObject(solver)
    doc.recompute()
    bar.ViewObject.hide()
    mesh.ViewObject.show()
    FreeCADGui.activateWorkbench("FemWorkbench")
    import FemGui
    FemGui.setActiveAnalysis(analysis)
    STATE.update(doc=doc, mesh=mesh, solver=solver)
    check("a meshed bar in an analysis, its mesh shown",
          mesh.FemMesh.NodeCount > 0 and mesh.ViewObject.Visibility, mesh.FemMesh.NodeCount)


def solve(tag):
    """Run solver from the toolbar, on the selected solver; wait for its result"""
    doc, solver = STATE["doc"], STATE["solver"]
    output = [r for r in solver.Results if r.TypeId == "App::TextDocument"]
    # emptied: a solver may write the same text for the same model again
    if output:
        output[0].Text = ""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, solver.Name)
    FreeCADGui.runCommand("FEM_SolverRun")
    t = time.monotonic()
    pipeline = None
    while time.monotonic() - t < 120:
        settle(500)
        output = [r for r in solver.Results if r.TypeId == "App::TextDocument"]
        found = [r for r in solver.Results if r.isDerivedFrom("Fem::FemPostPipeline")]
        if found and output and output[0].Text:
            pipeline = found[0]
            settle(1500)
            break
    if not check("%s: Run solver loads its result" % tag, pipeline is not None):
        return
    mesh = STATE["mesh"]
    check("%s: the result is shown and the mesh hidden" % tag,
          pipeline.ViewObject.Visibility and not mesh.ViewObject.Visibility,
          "result shown %s, mesh shown %s" % (pipeline.ViewObject.Visibility,
                                              mesh.ViewObject.Visibility))


@step(500)
def first_solve():
    solve("solved")


@step(500)
def solved_again():
    STATE["mesh"].ViewObject.show()
    settle(300)
    solve("the mesh shown again and solved again")


def finish():
    try:
        FreeCAD.closeDocument(STATE["doc"].Name)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


# Every claim needs a solve: without ccx, say so up front instead of failing.
if ccx_binary():
    advance()
else:
    note("SKIP CalculiX (ccx) not found: set it in the FEM preferences or put ccx on PATH")
    finish()
