"""A finer mesh that could not be made leaves the picture as it is.

A shape drawn at a coarse mesh is climbed to its exact one when the camera
asks (docs/SceneStreaming.md sec 13): a worker has a private copy of it, with
no mesh on it, meshed by a helper process. When the helper dies the copy has
no mesh. The level's build said "meshed" all the same -- Part::meshShape's
answer was dropped (MeshLevelBuild.cpp) -- and the bare copy landed as the
exact mesh of the shape: the view took what it drew for exact, and the plan
was not told that the build had failed (register 1201).

What is done: a file with "Plate", a plate of 320 round holes, is opened
with Render_LevelTolerance so high that nothing climbs, and is drawn at its
coarse mesh. Then the crash hook is set to the plate's face count
(FC_TEST_PREMESH_CRASH_FACES), so that whichever helper meshes the plate dies,
and the tolerance is lowered: the climb kills its helper.

What is asserted:
  - setup: the plate was drawn, coarse, and the climb's helper died;
  - no level build landed: the climb is counted as refused, not as landed;
  - the plate draws the triangles and edges it drew before;
  - the shape holds the mesh it held before.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout).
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
# under CoarseDeferFaces (1000): a shape with more faces is drawn as a box first
HOLES = int(os.environ.get("GT_HOLES", "320"))
# the faces the crash hook counts: top, bottom, four sides and a wall per hole
FACES = HOLES + 6
CRASH = "FC_TEST_PREMESH_CRASH_FACES"
LEVEL = "a level's copy"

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
    render.SetInt("CoarseTessellation", 0)
    render.SetFloat("LevelTolerance", 1e6)
    make()
    doc = FreeCAD.openDocument(PATH)
    plate = doc.getObject("Plate")
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    view.viewTop()
    view.fitAll()
    end = time.monotonic() + 60.0
    while time.monotonic() < end:
        pump(0.2)
        faces = drawn(plate.ViewObject)["faces"]
        if faces and faces[0][1]:
            break
    pump(3.0)
    before = drawn(plate.ViewObject)
    held = Part.meshDigest(plate.Shape)
    i0 = info()
    s0 = plate.ViewObject.getLevelJobStats()
    if not check("setup: the plate is drawn, and nothing climbed",
                 before["faces"] and before["faces"][0][1] > 0
                 and calls(i0, LEVEL) == 0,
                 "%s, level calls %d" % (before, calls(i0, LEVEL))):
        return
    os.environ[CRASH] = str(FACES)
    try:
        # the view took its own from the preference as it was made
        view.Render_LevelTolerance = 0.01
        end = time.monotonic() + 60.0
        turn = 0
        while info().get("Died", 0) == i0.get("Died", 0) and time.monotonic() < end:
            # the plan runs as the camera settles
            turn += 1
            (view.viewTop if turn % 2 else view.viewBottom)()
            view.fitAll()
            pump(1.0)
        # what would land has landed
        pump(3.0)
    finally:
        os.environ.pop(CRASH, None)
    i1 = info()
    after = drawn(plate.ViewObject)
    if not check("setup: the climb's helper died",
                 i1.get("Died", 0) - i0.get("Died", 0) == 1 and calls(i1, LEVEL) > 0,
                 "died %d, level calls %d" % (i1.get("Died", 0) - i0.get("Died", 0),
                                              calls(i1, LEVEL))):
        return
    check("the plate draws what it drew", after == before, "%s -> %s" % (before, after))
    check("the shape holds the mesh it held", Part.meshDigest(plate.Shape) == held,
          "%s -> %s" % (held, Part.meshDigest(plate.Shape)))
    s1 = plate.ViewObject.getLevelJobStats()
    check("no climb landed: it was refused", s1["landed"] == s0["landed"]
          and s1["refused"] > s0["refused"], "%s -> %s" % (s0, s1))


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
