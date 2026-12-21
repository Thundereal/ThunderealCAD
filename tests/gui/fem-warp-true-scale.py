"""A FEM warp filter moves the model by Factor times its displacement, whichever
solver made the result.

Register 764. The warp filter scaled its factor by 1000, since the result
object's writer puts the displacement into a pipeline in metres while the
model is in mm. The CalculiX solver's own pipeline reads its result file,
which is in mm, so its warp at factor 1 bent a 100 mm bar by a thousand times
its displacement. Each writer now says in the data which unit the
displacement is in, and the filter scales by that.

Claims, on a steel bar fixed at one end and loaded at the other:
  - the CalculiX solver's result (a pipeline read from its result file),
    warped with factor 1, moves its furthest node by the largest displacement
    in mm;
  - saved and reopened, that warp at factor 2 moves it by twice that;
  - the result object of the CalculiX ccx-tools solver, put into a pipeline
    and warped with factor 1, moves its furthest node by its displacement too;
  - that data, saying no unit, as every file saved before it did, still
    warps as metres, as it always did.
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
DOC = "FemWarpScale"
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


def leaves(data):
    """The datasets of a VTK data object, a multiblock's leaves"""
    if data is None:
        return []
    if hasattr(data, "GetNumberOfBlocks"):
        out = []
        for i in range(data.GetNumberOfBlocks()):
            out += leaves(data.GetBlock(i))
        return out
    return [data]


def largest_move(before, after):
    """The furthest any point of `after` is from the same point of `before`"""
    a = [g for g in leaves(before) if g.GetNumberOfPoints()]
    b = [g for g in leaves(after) if g.GetNumberOfPoints()]
    if not a or not b or a[0].GetNumberOfPoints() != b[0].GetNumberOfPoints():
        return None
    pa, pb = a[0].GetPoints(), b[0].GetPoints()
    best = 0.0
    for i in range(pa.GetNumberOfPoints()):
        p, q = pa.GetPoint(i), pb.GetPoint(i)
        best = max(best, ((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2) ** 0.5)
    return best


def largest_displacement(data):
    best = None
    for g in leaves(data):
        arr = g.GetPointData().GetArray("Displacement")
        if arr is not None:
            hi = arr.GetRange(-1)[1]
            best = hi if best is None else max(best, hi)
    return best


def face_at_x(shape, x):
    for i, f in enumerate(shape.Faces):
        if abs(f.CenterOfMass.x - x) < 1e-6:
            return "Face%d" % (i + 1)
    return None


def warp(pipeline, factor):
    doc = pipeline.Document
    w = doc.addObject("Fem::FemPostWarpVectorFilter", pipeline.Name + "Warp")
    pipeline.addObject(w)
    doc.recompute()
    w.Vector = "Displacement"
    w.Factor = factor
    doc.recompute()
    return w


def close(a, b, rel=0.02):
    return a is not None and b is not None and abs(a - b) <= rel * max(abs(b), 1e-12)


@step(1500)
def the_bar():
    import vtkmodules.vtkCommonDataModel  # noqa: F401 -- the pipelines' data as VTK objects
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
    fixed.References = [(bar, face_at_x(bar.Shape, 0))]
    analysis.addObject(fixed)
    force = ObjectsFem.makeConstraintForce(doc, "Force")
    force.References = [(bar, face_at_x(bar.Shape, 100))]
    force.Force = "200 N"
    # across the bar, along the top face's normal: a bending of some tenths of a mm
    top = [("Face%d" % (i + 1)) for i, f in enumerate(bar.Shape.Faces)
           if abs(f.CenterOfMass.z - 10) < 1e-6]
    force.Direction = (bar, top)
    analysis.addObject(force)
    mesh = ObjectsFem.makeMeshNetgenLegacy(doc, "Mesh")
    mesh.Shape = bar
    analysis.addObject(mesh)
    doc.recompute()
    STATE.update(doc=doc, analysis=analysis, mesh=mesh)
    check("a steel bar, fixed at one end and loaded at the other, meshed",
          mesh.FemMesh.NodeCount > 0 and "YoungsModulus" in material.Material,
          "%d nodes" % mesh.FemMesh.NodeCount)


@step(500)
def calculix_result():
    import ObjectsFem
    from femsolver.run import run_fem_solver
    doc, analysis = STATE["doc"], STATE["analysis"]
    solver = ObjectsFem.makeSolverCalculiX(doc, "CalculiX")
    analysis.addObject(solver)
    doc.recompute()
    run_fem_solver(solver)
    t = time.monotonic()
    pipeline = None
    while time.monotonic() - t < 120:
        settle(500)
        found = [r for r in solver.Results if r.isDerivedFrom("Fem::FemPostPipeline")]
        if found and leaves(found[0].Data):
            pipeline = found[0]
            settle(1000)
            break
    if not check("the CalculiX solver makes its result pipeline", pipeline is not None):
        return
    disp = largest_displacement(pipeline.Data)
    w = warp(pipeline, 1.0)
    moved = largest_move(pipeline.Data, w.Data)
    STATE.update(pipeline=pipeline.Name, warp=w.Name, disp=disp)
    check("the CalculiX result warped with factor 1 moves its furthest node by its "
          "displacement in mm", close(moved, disp),
          "moved %s mm, largest displacement %s mm" % (moved, disp))


@step(500)
def saved_and_reopened():
    doc = STATE["doc"]
    if "warp" not in STATE:
        check("a CalculiX warp to save", False)
        return
    path = os.path.join(OUT, DOC + ".FCStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    settle(500)
    doc = FreeCAD.openDocument(path)
    STATE["doc"] = doc
    pipeline, w = doc.getObject(STATE["pipeline"]), doc.getObject(STATE["warp"])
    w.Factor = 2.0
    doc.recompute()
    moved = largest_move(pipeline.Data, w.Data)
    check("reopened, the CalculiX warp at factor 2 moves its furthest node by twice "
          "its displacement", close(moved, 2 * STATE["disp"]),
          "moved %s mm, displacement %s mm" % (moved, STATE["disp"]))


@step(500)
def result_object():
    import ObjectsFem
    from femtools import ccxtools
    doc = STATE["doc"]
    analysis = doc.getObject("Analysis")
    solver = ObjectsFem.makeSolverCalculiXCcxTools(doc, "CcxTools")
    analysis.addObject(solver)
    doc.recompute()
    fea = ccxtools.FemToolsCcx(analysis, solver)
    fea.update_objects()
    fea.setup_working_dir()
    fea.setup_ccx()
    message = fea.check_prerequisites()
    if not check("the ccx-tools solver has what it needs", not message, message):
        return
    # (purging would remove the CalculiX solver's pipeline as well; the ccx
    # tools write their result object beside it)
    fea.write_inp_file()
    fea.ccx_run()
    fea.load_results()
    results = [o for o in doc.Objects if o.isDerivedFrom("Fem::FemResultObject")]
    if not check("the ccx-tools solver makes a result object", bool(results)):
        return
    res = results[0]
    pipeline = doc.addObject("Fem::FemPostPipeline", "ResultPipeline")
    analysis.addObject(pipeline)
    pipeline.load(res)
    doc.recompute()
    disp = max(res.DisplacementLengths)
    w = warp(pipeline, 1.0)
    moved = largest_move(pipeline.Data, w.Data)
    check("the result object warped with factor 1 moves its furthest node by its "
          "displacement in mm", close(moved, disp),
          "moved %s mm, largest displacement %s mm" % (moved, disp))

    # data that does not say its unit -- what every file saved before it did
    # holds -- is read as the result object's metres, so such a file warps
    # as it always did
    data = pipeline.Data
    for g in leaves(data):
        g.GetFieldData().RemoveArray("DisplacementUnit")
    pipeline.Data = data
    w.touch()
    doc.recompute()
    untagged = largest_move(pipeline.Data, w.Data)
    check("the same data saying no unit warps as before: as metres", close(untagged, disp),
          "moved %s mm, largest displacement %s mm" % (untagged, disp))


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
