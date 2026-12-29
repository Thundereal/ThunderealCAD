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

And whatever the pre-mesh did not take for any reason, the drain meshed
itself. "Nest" is such a shape: a compound of plates, one repeated, and one
face of the repeated plate. It qualifies for the instanced build by its
shape, so the pre-mesh leaves it, but the build refuses it (the loose face
is numbered inside its plate already, so the leaves' numbering is not
contiguous) and builds it flat. With GT_NEST=nested (its own row) Nest is
the same plates in two sub-compounds, [[first, 21], [first moved, 22]]: 4
leaves, 3 distinct. The instanced build refused that too until register
300; since, it takes it and meshes its leaves on the GUI thread until they
are claimed as well, so that row states the drain's truth for such a shape. Now a drain build that would mesh hands its shape to the
pre-mesh as a claim of its own and parks until the mesh has landed.

What is done: three files are made by a headless FreeCADCmd, so that no view
has meshed anything they hold, of four plates -- one face with GT_HOLES
round holes, extruded, 486 faces and about a second to mesh, under the face
count at which a shape takes the stand-in path instead -- "Pair", a
Part::Feature holding a compound of two more such plates, "Nest" (five
leaves: three smaller plates, one twice, and a face of it; 624 faces) and ten spheres. They are
opened one after another in one process, the first to warm up, the last
with Workers/MeshInWorker off; fresh files every time, because a parse is
kept for a while under the hash of a file's bytes
(docs/TransactionLogJournal.md sec 27.25). The last file has the same
shapes as the one before it, each in a compound of its own (the same bytes
would be the same parse, meshed already), so their meshes can be compared. The test runs
with the defaults that matter: progressive load, the pre-mesh, render cache
mode 3 with the bgfx renderer, shape instancing on.

What is asserted of each load after the first, from the mesh service's
count of calls by what was meshed and the drain's own lines:
  - the drain meshed nothing itself: no call "a shape a view shows" between
    the open and the drain's end;
  - the pre-mesh meshed Pair and Nest: a call "a shape pre-meshed at an
    open" for each of the document's distinct shapes;
  - the GUI thread was not held: a 5 ms timer, from openDocument's return
    to the drain's end, saw no gap longer than GAP_RATIO times the same
    load's open (the open is the GUI thread's own work, and says how loaded
    the box is), or GAP_FLOOR, whichever is longer: the GUI thread's own
    gaps do not shrink with a fast open (batch-p: 0.238 s after a 0.094 s
    open). Measured: the longest gap is 1.1 to 1.6 times the open
    when the drain meshes nothing, a load whose open was slow included
    (0.331 / 0.261 s), and 4.0 to 7.6 times when the drain meshes on the GUI
    thread (the nested Nest on register 300's build: 1.15-1.19 s against
    opens of 0.15-0.30 s);
  - every visual is built at the end;
  - the meshes are the same with MeshInWorker on and off (Part.meshDigest
    of each object's shape, the last two loads), once the view has done with
    refining them.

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
PATH = os.path.join(OUT, "drain-meshes-%d.TStd")
PLATES = 4
HOLES = int(os.environ.get("GT_HOLES", "480"))
SPHERES = 10
NEST_HOLES = int(os.environ.get("GT_NEST_HOLES", "150"))
# "loose-face": Nest's plates and a loose face of the repeated one, which the
# instanced build refuses (the drain claims it); "nested": the same plates
# in two sub-compounds, [[first, 21], [first moved, 22]], which the
# instanced build takes since register 300 and meshes on the GUI thread
# until its leaves are claimed too (step 3)
NEST = os.environ.get("GT_NEST", "loose-face")
LOADS = 4
# The plates, Pair, Nest and the spheres
COUNT = PLATES + 2 + SPHERES
# What the pre-mesh has to mesh: each plate, Pair, Nest, each sphere
DISTINCT = PLATES + 2 + SPHERES
# the longest gap allowed, in the same load's opens, and never below the
# floor (see the docstring)
GAP_RATIO = 2.5
GAP_FLOOR = 0.3
VIEW = "a shape a view shows"
PREMESH = "a shape pre-meshed at an open"

VISUAL = re.compile(r"progressive load (\S+): (\d+) of (\d+) visuals in (\d+) slices")

MAKER = r'''
import math, sys
import FreeCAD, Part

HOLES = %d
NEST_HOLES = %d
NEST = %r


def plate(index, load, holes=HOLES):
    side = int(math.ceil(math.sqrt(holes)))
    pitch = 10.0 + 0.01 * index + 0.001 * load
    size = pitch * (side + 1)
    wires = [Part.makePolygon([FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(size, 0, 0),
                               FreeCAD.Vector(size, size, 0), FreeCAD.Vector(0, size, 0),
                               FreeCAD.Vector(0, 0, 0)])]
    for k in range(holes):
        circle = Part.Circle(FreeCAD.Vector(pitch * (k %% side + 1), pitch * (k // side + 1), 0),
                             FreeCAD.Vector(0, 0, 1), 3.0)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(FreeCAD.Vector(0, 0, 2))


for load in range(%d):
    # the last file: the shapes of the one before it, each in a compound of
    # its own. Wrapped, because a parse is shared by the bytes of a shape --
    # the same bytes in another file are the same TShape, meshed already
    # (moving the object does not do it: the placement is not in the
    # shape's bytes) -- and a compound of one is meshed as its one shape is
    shapes = min(load, %d)
    wrap = (lambda shape: Part.makeCompound([shape])) if load > shapes else (lambda shape: shape)
    doc = FreeCAD.newDocument("DrainMeshes")
    doc.Comment = "load %%d" %% load
    for i in range(%d):
        obj = doc.addObject("Part::Feature", "Plate%%d" %% i)
        obj.Shape = wrap(plate(i, shapes))
        obj.Placement.Base = FreeCAD.Vector(0, 0, 40 * (i + 1))
    pair = doc.addObject("Part::Feature", "Pair")
    pair.Shape = wrap(Part.makeCompound([plate(10, shapes), plate(11, shapes)]))
    pair.Placement.Base = FreeCAD.Vector(-500, 0, 0)
    # a plate repeated (one TShape, two placements), and one face of it
    # loose: the instanced build's predicate takes it, its contiguity
    # check refuses it (the face is numbered inside the plate already)
    first = plate(20, shapes, NEST_HOLES)
    nest = doc.addObject("Part::Feature", "Nest")
    if NEST == "nested":
        nest.Shape = wrap(Part.makeCompound([
            Part.makeCompound([first, plate(21, shapes, NEST_HOLES)]),
            Part.makeCompound([first.translated(FreeCAD.Vector(0, 0, 10)),
                               plate(22, shapes, NEST_HOLES)])]))
    else:
        nest.Shape = wrap(Part.makeCompound([
            first, plate(21, shapes, NEST_HOLES),
            first.translated(FreeCAD.Vector(0, 0, 10)), plate(22, shapes, NEST_HOLES),
            first.Faces[0]]))
    nest.Placement.Base = FreeCAD.Vector(-1000, 0, 0)
    for i in range(%d):
        obj = doc.addObject("Part::Feature", "S%%d" %% i)
        obj.Shape = wrap(Part.makeSphere(8 + 0.01 * i + 0.001 * shapes))
        obj.Placement.Base = FreeCAD.Vector(30 * i, -40, 0)
    doc.recompute()
    doc.saveAs(%r %% load)
    FreeCAD.closeDocument(doc.Name)
print("MADE")
'''

state = {"done": False, "load": -1, "cur": None, "runs": []}
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")


class Beat:
    """The GUI thread's gaps: a 5 ms timer, and the longest wait between two
    of its turns"""

    def __init__(self):
        self.timer = QtCore.QTimer()
        self.timer.setInterval(5)
        self.timer.timeout.connect(self.tick)
        self.last = None
        self.longest = 0.0

    def start(self):
        self.last = time.monotonic()
        self.timer.start()

    def tick(self):
        now = time.monotonic()
        self.longest = max(self.longest, now - self.last)
        self.last = now

    def stop(self):
        self.timer.stop()
        self.tick()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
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
        last = state["load"] == LOADS - 1
        if last:
            WORKERS.SetBool("MeshInWorker", False)
        cur = {"before": calls(), "worker": not last, "beat": Beat()}
        state["cur"] = cur
        t0 = time.monotonic()
        doc = FreeCAD.openDocument(PATH % state["load"])
        cur["open"] = time.monotonic() - t0
        cur["beat"].start()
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
    cur["beat"].stop()
    try:
        cur["gap"] = cur["beat"].longest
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
        note("INFO load %d (MeshInWorker %s): %d built of %d popped | open %.3f s, longest "
             "gap after it %.3f s | mesh calls %s"
             % (state["load"], cur["worker"], cur["built"], cur["popped"], cur["open"],
                cur["gap"], {k: v for k, v in cur["calls"].items() if v}))
    except Exception:
        note("ABORT after load %d:\n%s" % (state["load"], traceback.format_exc()))
        finish()
        return
    cur["digests"], cur["same"], cur["until"] = None, 0, time.monotonic() + 60
    QtCore.QTimer.singleShot(700, lambda: digest(cur))


def going():
    """How many meshes asked for are not there yet, nor given up"""
    info = Part.meshServiceInfo()
    return sum(info["Calls"].values()) - sum(info[k] for k in (
        "Worker", "Here", "Died", "Refused", "NoMemory", "TooFine", "FellBack"))


def digest(cur):
    """The meshes, once none is being made and they have not changed for a second
    and a half: after the drain a view asks for finer ones of what is large in it,
    and on a screen of two pixels per point that lands a moment before this looks
    or a moment after. On a busy box the second and a half passed while four were
    still being made, and Pair was compared before its finer mesh came"""
    if state["done"]:
        return
    try:
        doc = FreeCAD.getDocument(cur["name"])
        now = {obj.Name: Part.meshDigest(obj.Shape) for obj in doc.Objects}
    except Exception:
        note("ABORT after load %d:\n%s" % (state["load"], traceback.format_exc()))
        finish()
        return
    left = going()
    cur["same"] = cur["same"] + 1 if now == cur["digests"] and not left else 0
    cur["digests"] = now
    if cur["same"] < 3 and time.monotonic() < cur["until"]:
        QtCore.QTimer.singleShot(500, lambda: digest(cur))
        return
    note("INFO load %d: Plate0 at the end %s, meshes still being made %d"
         % (state["load"], now.get("Plate0"), left))
    next_load()


def gap_bound(open_s):
    """the longest GUI-thread gap allowed after an open of open_s seconds"""
    return max(GAP_FLOOR, GAP_RATIO * open_s)


# Measured loads the bound has to judge right (register 835): a clean load
# whose open was fast (batch-p: gap 0.238 s after a 0.094 s open, failed
# at 2.5 x the open alone), and the drain meshing on the GUI thread
# (register 300's build: gaps 1.152-1.193 s after opens of 0.15-0.30 s;
# the shortest gap with the slowest open, the hardest pair to catch).
REPLAY_CLEAN = (0.238, 0.094)
REPLAY_MESHING = (1.152, 0.300)


def verdict():
    try:
        gap, open_s = REPLAY_CLEAN
        check("replay: a clean load after a fast open is within the bound",
              gap <= gap_bound(open_s),
              "gap %.3f s, bound %.3f s (the open %.3f s)" % (gap, gap_bound(open_s), open_s))
        gap, open_s = REPLAY_MESHING
        check("replay: the drain meshing on the GUI thread is over the bound",
              gap > gap_bound(open_s),
              "gap %.3f s, bound %.3f s (the open %.3f s)" % (gap, gap_bound(open_s), open_s))
        for index, run in enumerate(state["runs"]):
            if index == 0:
                continue
            tag = "load %d: " % index
            check(tag + "the drain meshed nothing itself", run["calls"].get(VIEW, 0) == 0,
                  "%d calls '%s'" % (run["calls"].get(VIEW, 0), VIEW))
            check(tag + "the pre-mesh meshed every distinct shape, Pair and Nest too",
                  run["calls"].get(PREMESH, 0) >= DISTINCT,
                  "%d calls '%s' for %d shapes" % (run["calls"].get(PREMESH, 0), PREMESH,
                                                   DISTINCT))
            bound = gap_bound(run["open"])
            check(tag + "the GUI thread was not held", run["gap"] <= bound,
                  "longest gap %.3f s, bound %.3f s (the open %.3f s)"
                  % (run["gap"], bound, run["open"]))
            check(tag + "every visual is built",
                  run["objects"] == COUNT and run["made"] == COUNT,
                  "%d of %d objects, %d built" % (run["objects"], COUNT, run["made"]))
        check("every load was measured", len(state["runs"]) == LOADS, len(state["runs"]))
        if len(state["runs"]) == LOADS:
            on, off = state["runs"][-2]["digests"], state["runs"][-1]["digests"]
            differ = sorted(k for k in on if on[k] != off.get(k))
            check("the meshes are the same with MeshInWorker on and off",
                  len(on) == COUNT and not differ, "differ: %s" % differ)
    except Exception:
        note("ABORT verdict:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    WORKERS.RemBool("MeshInWorker")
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
            f.write(MAKER % (HOLES, NEST_HOLES, NEST, LOADS, LOADS - 2, PLATES, SPHERES, PATH))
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
        note("INFO %d plates of %d holes, Pair, Nest and %d spheres, %d files"
             % (PLATES, HOLES, SPHERES, LOADS))
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()
        return
    QtCore.QTimer.singleShot(1000, next_load)


QtCore.QTimer.singleShot(1500, build)
