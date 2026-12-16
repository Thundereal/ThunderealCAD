"""A shape that killed its mesh helper is not meshed in this process by the mesh levels, nor kills another helper.

A shape whose meshing kills a mesh helper is remembered and is not sent to
a helper again, nor meshed in this process (Part::meshShape, docs/
WorkerProcess.md sec 65): one death per shape, and the application never
runs the mesher on it. The mesh levels broke both (register 425):
  - MeshLevelBuild.cpp tested OCC_VERSION_HEX without including
    Standard_Version.hxx, so every version test there was false and
    meshForLevel took the old call: BRepMesh_IncrementalMesh in this
    process, never Part::meshShape. A shape that had just killed its
    helper was meshed here by its level twin -- a real crasher takes the
    application down there. Found by gdb, a breakpoint on the mesher in
    the GUI process: the level runner's thread, meshLevelTwin ->
    meshForLevel -> BRepMesh_IncrementalMesh.
  - meshLevelTwin passed no standsFor, so once it does reach meshShape,
    the twin's fresh TShapes match no memory of the death, and the twin
    goes to a new helper, which dies the same way.

What is done: a file made by a headless FreeCADCmd holds "Plate", a plate
of 320 round holes (326 faces, under CoarseDeferFaces, so the open's
pre-mesh takes it). It is opened with the pre-mesh on and the crash hook
set to the plate's face count (FC_TEST_PREMESH_CRASH_FACES, which reaches
the pre-mesh's twins and the mesh levels' twins alike): the open's
pre-mesh twin kills its helper. The view is fitted from the top, and the
next forty seconds are watched.

What is asserted:
  - setup: the plate is under CoarseDeferFaces, and the helper died on its
    pre-mesh twin -- else the case did not arise;
  - the mesh levels asked for the plate through Part::meshShape (a call "a
    level's copy");
  - no mesh of the plate is made in this process: after the watch the
    plate carries no triangulation, or a helper made it (the service's
    Worker count), and the service meshed nothing here;
  - no other helper died: one death in all;
  - helper starts over the watch: at most two -- the one that replaces the
    helper that died, and the pool's normal idle one.
What the view draws of such a shape is reported, not asserted: its faces
and triangles, edge indices and vertex points (what the user sees of a
shape that cannot be meshed is theirs to decide; register 432).

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change: see the commit
message.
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
PATH = os.path.join(OUT, "killer.FCStd")
# under CoarseDeferFaces (1000): a shape with more faces is drawn as a box
# stand-in and never pre-meshed, so no pre-mesh twin would reach the hook
HOLES = int(os.environ.get("GT_HOLES", "320"))
# the faces the crash hook counts: top, bottom, four sides and a wall per hole
FACES = HOLES + 6
CRASH = "FC_TEST_PREMESH_CRASH_FACES"
PREMESH = "a shape pre-meshed at an open"
LEVEL = "a level's copy"
WATCH = 40.0

MAKER = r'''
import math
import FreeCAD, Part

HOLES = %d


def plate(holes, pitch):
    side = int(math.ceil(math.sqrt(holes)))
    size = pitch * (side + 1)
    V = FreeCAD.Vector
    wires = [Part.makePolygon([V(0, 0, 0), V(size, 0, 0), V(size, size, 0),
                               V(0, size, 0), V(0, 0, 0)])]
    for k in range(holes):
        circle = Part.Circle(V(pitch * (k %% side + 1), pitch * (k // side + 1), 0),
                             V(0, 0, 1), pitch * 0.3)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, 2))


doc = FreeCAD.newDocument("Killer")
p = doc.addObject("Part::Feature", "Plate")
p.Shape = plate(HOLES, 10.0)
doc.recompute()
doc.saveAs(%r)
print("MADE")
'''


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def info():
    return Part.meshServiceInfo()


def calls(i, what):
    return i.get("Calls", {}).get(what, 0)


def drawn(vp):
    """What the view draws: (faces, triangles) of each face set, the edge
    indices of each line set and the points of each point set"""
    from pivy import coin

    def find(type_name):
        sa = coin.SoSearchAction()
        sa.setType(coin.SoType.fromName(type_name))
        sa.setInterest(coin.SoSearchAction.ALL)
        sa.setSearchingAll(True)
        sa.apply(vp.RootNode)
        return [sa.getPaths().get(i).getTail() for i in range(sa.getPaths().getLength())]

    out = {"faces": [], "edges": [], "points": []}
    for node in find("SoBrepFaceSet"):
        parts = node.getField("partIndex")
        out["faces"].append((parts.getNum(), sum(parts.getValues(0)) if parts.getNum() else 0))
    for node in find("SoBrepEdgeSet"):
        out["edges"].append(node.getField("coordIndex").getNum())
    for node in find("SoBrepPointSet"):
        out["points"].append(node.getField("numPoints").getValue())
    return out


def make():
    script = os.path.join(OUT, "make_killer.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(MAKER % (HOLES, PATH))
    from freecad import hiddenprocess
    cmd = FreeCAD.ConfigGet("ExeName") + "Cmd"
    exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd + ".exe")
    if not os.path.exists(exe):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd)
    proc = hiddenprocess.run([exe, script], capture_output=True, text=True, timeout=600)
    if not os.path.exists(PATH):
        raise RuntimeError("not made: rc %s %s" % (proc.returncode, proc.stderr[-400:]))


def run():
    render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
    render.SetBool("ProgressiveLoad", True)
    render.SetBool("PreMeshOnLoad", True)
    defer = render.GetInt("CoarseDeferFaces", 1000)
    if not check("setup: the plate is pre-meshed, not a box stand-in (%d faces, CoarseDeferFaces"
                 " %d)" % (FACES, defer), defer < 0 or FACES <= defer):
        return
    make()
    os.environ[CRASH] = str(FACES)
    try:
        i0 = info()
        doc = FreeCAD.openDocument(PATH)
        view = FreeCADGui.getDocument(doc.Name).activeView()
        view.setAnimationEnabled(False)
        view.viewTop()
        view.fitAll()
        # the open's pre-mesh twin kills its helper
        end = time.monotonic() + 60.0
        while info().get("Died", 0) == i0.get("Died", 0) and time.monotonic() < end:
            pump(0.05)
        i1 = info()
        if not check("setup: the helper died on the plate's pre-mesh twin",
                     i1.get("Died", 0) - i0.get("Died", 0) == 1
                     and calls(i1, PREMESH) > calls(i0, PREMESH),
                     "died %d, pre-mesh calls %d" % (i1.get("Died", 0) - i0.get("Died", 0),
                                                     calls(i1, PREMESH) - calls(i0, PREMESH))):
            return
        # the next forty seconds: the drain ends, the view is drawn, and the
        # mesh levels ask for the plate
        view.fitAll()
        pump(WATCH)
        i2 = info()
    finally:
        os.environ.pop(CRASH, None)
    died = i2.get("Died", 0) - i0.get("Died", 0)
    starts = i2.get("Spawned", 0) - i1.get("Spawned", 0)
    levels = calls(i2, LEVEL) - calls(i1, LEVEL)
    plate = doc.getObject("Plate")
    seen = drawn(plate.ViewObject)
    note("INFO over the %.0f s after the death: deaths in all %d, helper starts %d, calls %r %d,"
         " refused %d, helpers now %d" % (WATCH, died, starts, LEVEL, levels,
                                         i2.get("Refused", 0) - i1.get("Refused", 0),
                                         i2.get("Helpers", 0)))
    note("INFO what the view draws of the plate (%d faces, %d edges, %d vertices): face sets"
         " (faces, triangles) %s, edge indices %s, points %s"
         % (len(plate.Shape.Faces), len(plate.Shape.Edges), len(plate.Shape.Vertexes),
            seen["faces"], seen["edges"], seen["points"]))
    # the plate's own triangulation after the watch, and who could have
    # made it: a helper (Worker) or this process through the service (Here);
    # a mesh with neither was made in this process outside the service
    digest = Part.meshDigest(plate.Shape)
    meshed = not digest.startswith("faces 0 ")
    worker = i2.get("Worker", 0) - i1.get("Worker", 0)
    here = i2.get("Here", 0) - i1.get("Here", 0)
    note("INFO the plate after the watch: %s; meshed by a helper %d, here through the service %d"
         % (digest, worker, here))
    check("the mesh levels asked for the plate through Part::meshShape: %r calls at least one"
          % LEVEL, levels >= 1, "%r calls %d" % (LEVEL, levels))
    check("no mesh of the plate is made in this process after its helper died",
          here == 0 and (not meshed or worker > 0),
          "meshed %s, by a helper %d, here %d" % (meshed, worker, here))
    check("no other helper died on it: one death in all", died == 1, "deaths %d" % died)
    check("helper starts over the %.0f s after the death: at most two (the replacement and"
          " the pool's idle one)" % WATCH, starts <= 2, "starts %d" % starts)


def main():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool(
            "ShowNaviCube", False)
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        os.environ.pop(CRASH, None)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
