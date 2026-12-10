"""The visual drain of an open meshes nothing itself.

A progressive load builds its Part visuals in slices on the GUI thread, and
hands their shapes to the pre-mesh first: workers mesh private twins, in a
mesh helper when MeshInWorker is on (docs/DocumentLoad.md sec 18). A visual
the pre-mesh did not take is meshed by the drain itself, whole, on the GUI
thread, which waits for as long as the helper takes.

The pre-mesh left every compound to the instanced build while shape
instancing was active, but the instanced build takes only a compound in
which some part repeats. A compound of distinct parts -- an imported
assembly in one feature -- was taken by neither (register 298): a 972-face
compound held the GUI thread for 0.8 to 1.0 s at each open, the whole of the
open's longest gap.

What is done: three files are made by a headless FreeCADCmd, so that no view
has meshed anything they hold, of four plates -- one face with GT_HOLES
round holes, extruded, 486 faces and about a second to mesh, under the face
count at which a shape takes the stand-in path instead -- "Pair", a
Part::Feature holding a compound of two more such plates, and ten spheres.
They are opened one after another in one process, the first to warm up;
fresh files every time, because a parse is kept for a while under the hash
of a file's bytes (docs/TransactionLogJournal.md sec 27.25). The test runs
with the defaults that matter: progressive load, the pre-mesh, render cache
mode 3 with the bgfx renderer, shape instancing on.

What is asserted of each load after the first, from the mesh service's
count of calls by what was meshed and the drain's own lines:
  - the drain meshed nothing itself: no call "a shape a view shows" between
    the open and the drain's end;
  - the pre-mesh meshed Pair: a call "a shape pre-meshed at an open" for
    each of the document's distinct shapes;
  - every visual is built at the end.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change: see the commit
message.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "drain-meshes-%d.FCStd")
PLATES = 4
HOLES = int(os.environ.get("GT_HOLES", "480"))
SPHERES = 10
LOADS = 3
# The plates, Pair and the spheres
COUNT = PLATES + 1 + SPHERES
# What the pre-mesh has to mesh: each plate, Pair, each sphere
DISTINCT = PLATES + 1 + SPHERES
VIEW = "a shape a view shows"
PREMESH = "a shape pre-meshed at an open"

VISUAL = re.compile(r"progressive load (\S+): (\d+) of (\d+) visuals in (\d+) slices")

MAKER = r'''
import math, sys
import FreeCAD, Part

HOLES = %d


def plate(index, load):
    side = int(math.ceil(math.sqrt(HOLES)))
    pitch = 10.0 + 0.01 * index + 0.001 * load
    size = pitch * (side + 1)
    wires = [Part.makePolygon([FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(size, 0, 0),
                               FreeCAD.Vector(size, size, 0), FreeCAD.Vector(0, size, 0),
                               FreeCAD.Vector(0, 0, 0)])]
    for k in range(HOLES):
        circle = Part.Circle(FreeCAD.Vector(pitch * (k %% side + 1), pitch * (k // side + 1), 0),
                             FreeCAD.Vector(0, 0, 1), 3.0)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(FreeCAD.Vector(0, 0, 2))


for load in range(%d):
    doc = FreeCAD.newDocument("DrainMeshes")
    for i in range(%d):
        obj = doc.addObject("Part::Feature", "Plate%%d" %% i)
        obj.Shape = plate(i, load)
        obj.Placement.Base = FreeCAD.Vector(0, 0, 40 * (i + 1))
    pair = doc.addObject("Part::Feature", "Pair")
    pair.Shape = Part.makeCompound([plate(10, load), plate(11, load)])
    pair.Placement.Base = FreeCAD.Vector(-500, 0, 0)
    for i in range(%d):
        obj = doc.addObject("Part::Sphere", "S%%d" %% i)
        obj.Radius = 8 + 0.01 * i + 0.001 * load
        obj.Placement.Base = FreeCAD.Vector(30 * i, -40, 0)
    doc.recompute()
    doc.saveAs(%r %% load)
    FreeCAD.closeDocument(doc.Name)
print("MADE")
'''

state = {"done": False, "load": -1, "cur": None, "runs": []}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def calls():
    return dict(Part.meshServiceInfo().get("Calls", {}))


def observe(notifier, msg, level):
    """The drain's closing line, read on the GUI thread that says it"""
    cur = state["cur"]
    if cur is None or "t_end" in cur:
        return
    m = VISUAL.search(msg)
    if m and m.group(1) == cur.get("name"):
        cur["t_end"] = time.monotonic()
        cur["built"], cur["popped"] = int(m.group(2)), int(m.group(3))
        QtCore.QTimer.singleShot(0, loaded)


def next_load():
    if state["done"]:
        return
    try:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        state["load"] += 1
        if state["load"] >= LOADS:
            verdict()
            return
        cur = {"before": calls()}
        state["cur"] = cur
        doc = FreeCAD.openDocument(PATH % state["load"])
        cur["name"] = doc.Name
        load = state["load"]
        QtCore.QTimer.singleShot(120000, lambda: unfinished(load))
    except Exception:
        note("ABORT load %d:\n%s" % (state["load"], traceback.format_exc()))
        finish()


def unfinished(load):
    if state["load"] == load and state["cur"] is not None and not state["done"]:
        note("ABORT load %d: the drain's line did not come: %s" % (load, state["cur"]))
        finish()


def loaded():
    cur = state["cur"]
    if cur is None or state["done"]:
        return
    state["cur"] = None
    try:
        after = calls()
        cur["calls"] = {k: after.get(k, 0) - cur["before"].get(k, 0) for k in after}
        doc = FreeCAD.getDocument(cur["name"])
        made = 0
        for obj in doc.Objects:
            box = obj.ViewObject.getBoundingBox()
            if box.isValid() and box.DiagonalLength > 0:
                made += 1
        cur["made"] = made
        cur["objects"] = len(doc.Objects)
        state["runs"].append(cur)
        note("INFO load %d: %d built of %d popped | mesh calls %s"
             % (state["load"], cur["built"], cur["popped"],
                {k: v for k, v in cur["calls"].items() if v}))
    except Exception:
        note("ABORT after load %d:\n%s" % (state["load"], traceback.format_exc()))
        finish()
        return
    QtCore.QTimer.singleShot(700, next_load)


def verdict():
    try:
        for index, run in enumerate(state["runs"]):
            if index == 0:
                continue
            tag = "load %d: " % index
            check(tag + "the drain meshed nothing itself", run["calls"].get(VIEW, 0) == 0,
                  "%d calls '%s'" % (run["calls"].get(VIEW, 0), VIEW))
            check(tag + "the pre-mesh meshed every distinct shape, Pair too",
                  run["calls"].get(PREMESH, 0) >= DISTINCT,
                  "%d calls '%s' for %d shapes" % (run["calls"].get(PREMESH, 0), PREMESH,
                                                   DISTINCT))
            check(tag + "every visual is built",
                  run["objects"] == COUNT and run["made"] == COUNT,
                  "%d of %d objects, %d built" % (run["objects"], COUNT, run["made"]))
        check("every load was measured", len(state["runs"]) == LOADS, len(state["runs"]))
    except Exception:
        note("ABORT verdict:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def build():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetBool("ShowNaviCube", False)
        view.SetBool("UseNavigationAnimations", False)
        render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
        render.SetBool("ProgressiveLoad", True)
        render.SetBool("PreMeshOnLoad", True)
        # The drain's closing line is a log line of the Part module
        FreeCAD.setLogLevel("Part", "Log")
        FreeCAD.Console.AttachObserver(observe)
        # Made by a headless FreeCADCmd: a view in this process would mesh
        # the shapes as they were made, and the file would hold the meshes.
        # Named after the program (src/Main/CMakeLists.txt): ThunderealCmd
        # on a Thundereal build.
        from freecad import hiddenprocess
        script = os.path.join(OUT, "make_drain_files.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(MAKER % (HOLES, LOADS, PLATES, SPHERES, PATH))
        cmd = FreeCAD.ConfigGet("ExeName") + "Cmd"
        exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd + ".exe")
        if not os.path.exists(exe):
            exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd)
        proc = hiddenprocess.run([exe, script], capture_output=True, text=True, timeout=300)
        made = all(os.path.exists(PATH % load) for load in range(LOADS))
        if not check("the files were made headless", made,
                     "rc %s %s" % (proc.returncode, proc.stderr[-500:])):
            finish()
            return
        note("INFO %d plates of %d holes, Pair and %d spheres, %d files"
             % (PLATES, HOLES, SPHERES, LOADS))
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()
        return
    QtCore.QTimer.singleShot(1000, next_load)


QtCore.QTimer.singleShot(1500, build)
