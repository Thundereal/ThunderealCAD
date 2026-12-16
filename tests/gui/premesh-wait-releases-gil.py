"""The GUI thread's wait on a pre-mesh worker lets the GIL go.

With ProgressiveLoad off a load builds every visual inside the open, and a
build whose shape a pre-mesh worker is meshing waits for the worker instead
of meshing it again (waitPreMesh, capped at 120 s; docs/DocumentLoad.md
sec 18.6). An open called from Python reaches that wait holding the GIL. A
worker that has something to say -- its mesh helper died, a call was
stopped -- says it through the console, and the console hands every message
to the Python observers too (FreeCAD.Console.AttachObserver), taking the GIL
to do it. The worker waited for the GUI thread, which waited for the worker:
the open hung for the whole 120 s cap, and a quit (stopPreMesh, which has no
cap past its helpers' bound) never ended (register 298). Now every GUI
thread wait on the pre-mesh, and the mesh levels' wait at the quit, let the
GIL go while they wait.

What is done: a file made by a headless FreeCADCmd holds a box and then one
plate of GT_HOLES round holes, which the open's pre-mesh claims at the box's
restore. It is opened once and saved from the GUI (a file written headless
leaves its views hidden at the moment the batch is taken, so nothing is
claimed), closed, and opened again with shape values not frozen (or the
parse of the first open, meshed, is handed out again). the maker writes its
face count beside it. A Python console observer is attached, the helper is
told to crash on a shape of that face count (FC_TEST_PREMESH_CRASH_FACES, the
pre-mesh's test hook), and the file is opened from Python with
ProgressiveLoad off. Render/CoarseDeferFaces is raised for the run, or a
shape of this size is drawn as a box and meshed elsewhere.

What is asserted:
  - the open returned within 30 s (the wait's cap is 120 s);
  - the helper died on the claim (Part.meshServiceInfo's Died grew);
  - the observer heard the worker's message about it.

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
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "wait-gil.FCStd")
FACES = PATH + ".faces"
HOLES = int(os.environ.get("GT_HOLES", "1500"))
BOUND = 30.0
CRASH = "FC_TEST_PREMESH_CRASH_FACES"

MAKER = r"""
import math
import FreeCAD, Part

HOLES = %d
side = int(math.ceil(math.sqrt(HOLES)))
pitch = 10.0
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
shape = Part.Face(wires).extrude(FreeCAD.Vector(0, 0, 2))
doc = FreeCAD.newDocument("WaitGil")
# restored first: the batch goes out at the first object's restore, and
# takes every shape but that object's own
doc.addObject("Part::Feature", "First").Shape = Part.makeBox(1, 1, 1)
doc.addObject("Part::Feature", "Plate").Shape = shape
doc.recompute()
doc.saveAs(%r)
with open(%r, "w") as f:
    f.write(str(len(shape.Faces)))
print("MADE")
"""

heard = []
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
PART = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if "meshing" in msg and "helper" in msg or "not meshed" in msg:
        heard.append(msg.strip()[:200])


def finish():
    os.environ.pop(CRASH, None)
    RENDER.RemBool("ProgressiveLoad")
    RENDER.RemBool("PreMeshOnLoad")
    RENDER.RemInt("CoarseDeferFaces")
    # no key at all, never a value written back (the default holds)
    PART.RemBool("ImmutableShapeValues")
    note("DONE")
    QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetBool("ShowNaviCube", False)
        view.SetBool("UseNavigationAnimations", False)
        RENDER.SetBool("PreMeshOnLoad", True)
        # or a shape of this size is drawn as a box and meshed elsewhere
        RENDER.SetInt("CoarseDeferFaces", 100000)
        from freecad import hiddenprocess
        script = os.path.join(OUT, "make_wait_gil.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(MAKER % (HOLES, PATH, FACES))
        cmd = FreeCAD.ConfigGet("ExeName") + "Cmd"
        exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd + ".exe")
        if not os.path.exists(exe):
            exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd)
        proc = hiddenprocess.run([exe, script], capture_output=True, text=True, timeout=300)
        if not check("the file was made headless", os.path.exists(PATH) and os.path.exists(FACES),
                     "rc %s %s" % (proc.returncode, proc.stderr[-500:])):
            finish()
            return
        with open(FACES, encoding="utf-8") as f:
            faces = f.read().strip()
        # Saved from here, so the file says its views are shown: the batch
        # takes only shapes whose views are, and a view is hidden from its
        # restore's start until its own finishRestoring reads the object's
        # flag -- which is where a file written headless keeps it.
        doc = FreeCAD.openDocument(PATH)
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        # And parsed afresh at the reopen: with shape values frozen the
        # parse of these bytes, meshed by the open above, is kept a while
        # after its file closes, and a shape already meshed is claimed by
        # nobody.
        PART.SetBool("ImmutableShapeValues", False)
        RENDER.SetBool("ProgressiveLoad", False)
        os.environ[CRASH] = faces
        FreeCAD.setLogLevel("Part", "Log")
        FreeCAD.Console.AttachObserver(observe)
        died = Part.meshServiceInfo().get("Died", 0)
        began = time.monotonic()
        FreeCAD.openDocument(PATH)
        took = time.monotonic() - began
        check("the open returned within %.0f s" % BOUND, took <= BOUND, "%.2f s" % took)
        info = Part.meshServiceInfo()
        note("INFO mesh service: Calls %s, Died %s, FellBack %s"
             % (info.get("Calls"), info.get("Died"), info.get("FellBack")))
        now = info.get("Died", 0)
        check("the helper died on the claim", now > died, "Died %s -> %s (faces %s)"
              % (died, now, faces))
        # what the worker said may still be on its way to the observer
        QtCore.QTimer.singleShot(500, lambda: (
            check("the observer heard the worker", bool(heard), heard[:2]), finish()))
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
        finish()


QtCore.QTimer.singleShot(1500, run)
