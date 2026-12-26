"""An edit's new picture does not wait for the level builds to be through (register 1179).

An edit's slow rebuild keeps the old picture while the mesh is made, and then
hands the new picture's arrays to the workers that also make the finer meshes
of the levels of detail (register 740 (a)). That fill is a tenth of a second
of work and first in their line, but there are few of them -- a quarter of the
cores -- and none gives way: with each in a finer mesh of a large shape the
edited object kept its old, washed picture until one was done, once 79 s
after its mesh was there. Now a fill that finds no worker free has one of its
own.

What is done: one worker is allowed (Render/LevelThreads 1). A plate of
GT_HOLES round holes is shown. Then a ball is made whose finer mesh the
worker takes and is kept in (FC_TEST_LEVEL_HOLD: a build waits as long as that
file is there), so no luck is needed for all workers to be out. With it out:

  - the plate is edited three times: each rebuild goes pending, gets its mesh
    and lands within LAND seconds of standing in the stage "fill";
  - two plates are edited together: both land within that;
  - the ball's build is out all the while: none has landed.
Then the file goes: the ball's finer mesh lands, and nothing is pending.

Run through scripts/gui-test.sh (isolated configuration, external timeout).
Before the change the first edit stands in "fill" until the file goes.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HOLES = int(os.environ.get("GT_HOLES", "800"))
HOLD = os.path.join(OUT, "hold")
# The fill of such a plate and its landing are a tenth of a second; the rest is
# room for a loaded computer. The wait it guards against ends with the file
LAND = 5.0
PITCH = 10.0


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def until(what, limit):
    """Whether it came true within so many seconds"""
    end = time.monotonic() + limit
    while not what() and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.002)
    return bool(what())


def plate(pitch, x=0.0):
    n = int(math.ceil(math.sqrt(HOLES)))
    s = pitch * (n + 1)
    V = FreeCAD.Vector
    wires = [Part.makePolygon([V(x, 0, 0), V(x + s, 0, 0), V(x + s, s, 0), V(x, s, 0),
                               V(x, 0, 0)])]
    for k in range(HOLES):
        circle = Part.Circle(V(x + pitch * (k % n + 1), pitch * (k // n + 1), 0),
                             V(0, 0, 1), pitch * 0.3)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, 2))


def shown(doc, name, shape):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    doc.recompute()
    until(lambda: not obj.ViewObject.isRebuildPending(), 90)
    return obj


def edited(tag, pairs):
    """Each object given its shape at once: whether each went pending, and how
    long it stood in the stage "fill" before it landed (None: it has not)"""
    for obj, shape in pairs:
        obj.Shape = shape
    views = [obj.ViewObject for obj, _shape in pairs]
    if not check("%s: precondition, the rebuild waits for its mesh" % tag,
                 all(vp.isRebuildPending() for vp in views)):
        return False
    since, took = {}, {}
    end = time.monotonic() + 120
    while len(took) < len(views) and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        now = time.monotonic()
        for i, vp in enumerate(views):
            if i in took:
                continue
            if not vp.isRebuildPending():
                took[i] = now - since.get(i, now)
            elif vp.getRebuildPendingStage() == "fill":
                since.setdefault(i, now)
                if now - since[i] > LAND:
                    took[i] = None
        time.sleep(0.002)
    note("INFO %s: %.3f s to the end, in the stage 'fill' %s"
         % (tag, time.monotonic() - end + 120,
            ["%.3f s" % took[i] if took.get(i) is not None else "still" for i in range(len(views))]))
    check("%s: precondition, it was seen in the stage 'fill'" % tag, len(since) == len(views),
          since)
    return check("%s: lands within %.0f s of its mesh, no worker free" % (tag, LAND),
                 len(took) == len(views) and None not in took.values(),
                 [took.get(i) for i in range(len(views))])


def run():
    render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
    render.SetInt("LevelThreads", 1)
    # every shape asks for its exact mesh, however small it is in the view
    render.SetFloat("LevelTolerance", 0.0)
    # before the first level build, which is when it is asked for
    os.environ["FC_TEST_LEVEL_HOLD"] = HOLD
    doc = FreeCAD.newDocument("Fills")
    one = shown(doc, "One", plate(PITCH))
    two = shown(doc, "Two", plate(PITCH, 600.0))
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    view.viewIsometric()
    view.fitAll()
    pump(2)
    shapes = [plate(PITCH + 0.01 * (k + 1)) for k in range(4)]
    other = plate(PITCH + 0.05, 600.0)

    def climbs():
        return one.ViewObject.getLevelJobStats()

    # what the plates themselves asked for, out of the way: none more is asked for
    # and none is out. On a loaded computer one was still out after 2 s at rest, and
    # its landing in the middle of the edits was taken for the ball's
    def out(stats):
        return stats["started"] - stats["landed"] - stats["dropped"] - stats["refused"]

    before = None
    end = time.monotonic() + 90
    while time.monotonic() < end and (before != climbs() or out(before) > 0):
        before = climbs()
        pump(2)
    if not check("precondition: the plates' own finer meshes have landed", out(before) <= 0,
                 before):
        return
    with open(HOLD, "w", encoding="utf-8") as f:
        f.write("a level build waits while this file is here\n")
    try:
        shown(doc, "Ball", Part.makeSphere(60, FreeCAD.Vector(-150, 100, 0)))
        view.fitAll()
        if not check("precondition: the one worker is out in the ball's finer mesh",
                     until(lambda: climbs()["started"] > before["started"], 60),
                     (before, climbs())):
            return
        ok = True
        for k in range(3):
            ok = ok and edited("edit %d" % (k + 1), [(one, shapes[k])])
            pump(0.3)
        if ok:
            edited("two at once", [(one, shapes[3]), (two, other)])
        check("the ball's finer mesh was out all the while",
              climbs()["landed"] == before["landed"], (before, climbs()))
    finally:
        os.remove(HOLD)
    check("the file gone, the finer mesh lands and nothing is pending",
          until(lambda: climbs()["landed"] > before["landed"]
                and FreeCADGui.pendingVisuals()["count"] == 0, 90),
          (climbs(), FreeCADGui.pendingVisuals()))


def main():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
