"""A frame of a big scene does not pay for the element-dependency gate's sets when nothing changed (register 851).

The render engine's element-dependency gate decides which edge and vertex
draws are shown: an object's edges wait while its faces are a coarse rung,
its vertex dots while its edges are gated (docs/RenderDebug.md, the element
contract). To decide, it walked the whole draw list EVERY frame and filled
five sorted sets of object keys -- allocation-heavy work over every draw of
the scene, whatever had changed: on an 18,000-object scene ~40% of a
frame's GUI-thread time during the post-load climb, and the same on every
frame of an orbit.

What is done: GT_OBJECTS Part features (boxes, cylinders and spheres, a
third each) are made and settled, with Render_DebugTiming on, which makes
the engine report its CPU phases once a second, the gate's walk among them
("gate"). The camera then orbits for GT_SECONDS with nothing else changing.

What is asserted:
  - during the orbit the gate costs under GT_BOUND_MS ms a frame (the
    median of the reports);
  - the picture is the same before and after the scene is published
    anew (which makes the gate's facts be worked out again): the gate
    decides what is drawn, and caching its facts must not change it.

Run through scripts/gui-test.sh (isolated configuration, external timeout);
on the GPU desk (--vdesk) for a real GPU. Before the change the gate's walk
costs every frame in proportion to the scene.
"""
import os
import re
import statistics
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
OBJECTS = int(os.environ.get("GT_OBJECTS", "6000"))
SECONDS = float(os.environ.get("GT_SECONDS", "6"))
BOUND_MS = float(os.environ.get("GT_BOUND_MS", "0.5"))
RENDER = "User parameter:BaseApp/Preferences/View/Render"
PHASES = re.compile(r"render cpu phases \(ms/frame\):.*?\| gate ([0-9.]+) \|")


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.003)


def settle(view):
    end = time.monotonic() + 120
    while time.monotonic() < end:
        try:
            if not FreeCADGui.isBuildingVisuals():
                break
        except AttributeError:
            break
        pump(0.1)
    try:
        view.waitFrameComplete(20000)
    except Exception:
        pass
    pump(1.0)


def differing(a, b):
    if a.size() != b.size():
        return 1.0
    n = d = 0
    for y in range(0, a.height(), 2):
        for x in range(0, a.width(), 2):
            n += 1
            if a.pixel(x, y) != b.pixel(x, y):
                d += 1
    return d / max(n, 1)


def run():
    FreeCAD.ParamGet(RENDER).SetBool("DebugTiming", True)
    view_params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    view_params.SetBool("ShowNaviCube", False)
    view_params.SetBool("UseNavigationAnimations", False)
    gates = []
    state = {"on": False}

    def observe(notifier, msg, level):
        if state["on"]:
            m = PHASES.search(msg)
            if m:
                gates.append(float(m.group(1)))

    FreeCAD.Console.AttachObserver(observe)
    try:
        doc = FreeCAD.newDocument("Gate")
        side = int(OBJECTS ** 0.5) + 1
        V = FreeCAD.Vector
        for i in range(OBJECTS):
            kind = i % 3
            if kind == 0:
                o = doc.addObject("Part::Box", "Box")
                o.Length = o.Width = o.Height = 6
            elif kind == 1:
                o = doc.addObject("Part::Cylinder", "Cylinder")
                o.Radius, o.Height = 3, 8
            else:
                o = doc.addObject("Part::Sphere", "Sphere")
                o.Radius = 3
            o.Placement.Base = V((i % side) * 12.0, (i // side) * 12.0, 0)
        doc.recompute()
        view = FreeCADGui.getDocument(doc.Name).activeView()
        view.setAnimationEnabled(False)
        view.viewIsometric()
        view.fitAll()
        settle(view)

        before = os.path.join(OUT, "before.png")
        view.saveImage(before, 800, 600, "#ffffff")

        # the scene published anew: the gate's facts are worked out again
        extra = doc.addObject("Part::Box", "Extra")
        extra.Placement.Base = V(-1e4, -1e4, 0)
        doc.recompute()
        extra.ViewObject.Visibility = False
        settle(view)
        doc.removeObject("Extra")
        settle(view)
        after = os.path.join(OUT, "after.png")
        view.saveImage(after, 800, 600, "#ffffff")
        share = differing(QtGui.QImage(before), QtGui.QImage(after))
        check("the picture is the same after the scene is published anew", share == 0.0,
              "%.4f%% of the samples differ" % (100.0 * share))
        # the orbit: the camera turned a little each frame, nothing else
        start = view.getCameraOrientation()
        axis = FreeCAD.Rotation(V(0, 0, 1), 1.0)
        state["on"] = True
        end = time.monotonic() + SECONDS
        frames = 0
        while time.monotonic() < end:
            view.setCameraOrientation(view.getCameraOrientation().multiply(axis))
            view.redraw()
            pump(0.02)
            frames += 1
        pump(1.2)
        state["on"] = False
        view.setCameraOrientation(start)
        settle(view)
        note("INFO %d objects; %d orbit steps; gate ms/frame reports %s"
             % (OBJECTS, frames, [round(g, 3) for g in gates]))
        if not gates:
            check("the engine reported its CPU phases during the orbit", False,
                  "no 'render cpu phases' line")
        else:
            median = statistics.median(gates)
            check("during an orbit of %d objects the element-dependency gate costs under %.2f"
                  " ms a frame" % (OBJECTS, BOUND_MS), median < BOUND_MS,
                  "median %.3f ms" % median)

    finally:
        FreeCAD.Console.DetachObserver(observe)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
