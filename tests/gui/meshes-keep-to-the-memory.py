"""Meshes finer than the memory allows: the helpers keep to it, the picture stays.

A plate of 3000 holes at a fine deviation, and four more, grew three mesh
helpers to 20 GB; the system ended the user's session with everything in it
(register 1201). The program has a floor for a finer mesh -- none is started
with less memory free -- and had none for what a helper grows to.

What is done: three plates of 320 round holes are made and drawn. Then the
helpers are given a made machine with 1500 MB free (FC_TEST_HELPER_ROOM_MB) of
which 512 are to be left (LevelMemoryFloorMB), and each plate gets a Deviation of
0.02 and an AngularDeflection of 2, the least that is allowed set to that too:
a mesh of some 3.6 GB. The view is turned for
40 s, so that the levels of detail ask as often as they do.

What is asserted:
  - setup: a helper was ended for the memory;
  - the helpers together never held more than the machine had free, looked at
    fifty times a second from a thread;
  - each plate is still drawn, with triangles;
  - no shape is asked for again and again: no helper was ended in the last 15 s,
    with the view turned all the while, and none more than twice a plate in all;
  - nothing was meshed in this process, and no shape is held for one that
    crashes the mesher;
  - the report view says once that shapes are shown in less detail.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Linux: the helpers' memory is read from /proc.
"""
import os
import math
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HOLES = int(os.environ.get("GT_HOLES", "320"))
PLATES = int(os.environ.get("GT_PLATES", "3"))
ROOM = int(os.environ.get("GT_ROOM", "1500"))
FLOOR = 512
SAID = "Not enough free memory to draw some shapes in full detail"
lines = []


def heard(notifier, msg, level):
    if SAID in msg:
        lines.append(msg)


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


def plate(holes, pitch=10.0):
    side = int(math.ceil(math.sqrt(holes)))
    size = pitch * (side + 1)
    V = FreeCAD.Vector
    wires = [Part.makePolygon([V(0, 0, 0), V(size, 0, 0), V(size, size, 0),
                               V(0, size, 0), V(0, 0, 0)])]
    for k in range(holes):
        circle = Part.Circle(V(pitch * (k % side + 1), pitch * (k // side + 1), 0),
                             V(0, 0, 1), pitch * 0.3)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, 2))


class Watch(threading.Thread):
    """What the helpers hold together, fifty times a second: the most, in MB"""

    def __init__(self):
        super().__init__(daemon=True)
        self.most = 0.0
        self.end = False

    def run(self):
        while not self.end:
            kb = 0
            for pid in info()["Pids"]:
                try:
                    with open("/proc/%d/status" % pid) as f:
                        kb += sum(int(l.split()[1]) for l in f
                                  if l.startswith(("RssAnon", "VmSwap")))
                except OSError:
                    pass
            self.most = max(self.most, kb / 1024.0)
            time.sleep(0.02)


def turn(view, seconds):
    end = time.monotonic() + seconds
    n = 0
    while time.monotonic() < end:
        n += 1
        (view.viewTop if n % 2 else view.viewBottom)()
        view.fitAll()
        pump(1.0)


def run():
    render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
    render.SetInt("LevelMemoryFloorMB", FLOOR)
    # 5 degrees by default, which would make the finest mesh a third of the size
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part").SetFloat(
        "MinimumAngularDeflection", 2.0)
    FreeCAD.Console.AttachObserver(heard)
    doc = FreeCAD.newDocument("Plates")
    plates = []
    for i in range(PLATES):
        p = doc.addObject("Part::Feature", "Plate%d" % i)
        # its own geometry each: nothing shared between them
        p.Shape = plate(HOLES + i)
        p.Placement.Base = FreeCAD.Vector(i * 230.0, 0, 0)
        plates.append(p)
    doc.recompute()
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    turn(view, 5.0)
    before = [drawn(p.ViewObject)["faces"] for p in plates]
    note("INFO drawn before: %s" % before)
    os.environ["FC_TEST_HELPER_ROOM_MB"] = str(ROOM)
    watch = Watch()
    watch.start()
    began = time.monotonic()
    for p in plates:
        p.ViewObject.AngularDeflection = 2.0
        p.ViewObject.Deviation = 0.02
    note("INFO the edit of the deviations took %.1f s" % (time.monotonic() - began))
    turn(view, 25.0)
    i1 = info()
    turn(view, 15.0)
    i2 = info()
    watch.end = True
    watch.join()
    after = [drawn(p.ViewObject)["faces"] for p in plates]
    note("INFO drawn after: %s; service %s" % (after, {k: i2.get(k) for k in (
        "Worker", "Here", "Died", "NoMemory", "TooFine", "MemoryEnded", "Waited", "Spawned",
        "Calls")}))
    ended = i2.get("MemoryEnded", 0)
    note("INFO the helpers held at most %.0f MB together" % watch.most)
    check("the helpers held no more than was free", watch.most <= ROOM,
          "%.0f MB of %d" % (watch.most, ROOM))
    if not check("setup: a helper was ended for the memory", ended >= 1, "ended %d" % ended):
        return
    check("every plate is drawn", all(f and f[0][1] > 0 for f in after), after)
    check("nothing is asked for again and again", ended <= 2 * PLATES
          and ended == i1.get("MemoryEnded", 0),
          "ended %d after 25 s, %d after 40 s" % (i1.get("MemoryEnded", 0), ended))
    check("nothing meshed here, no shape held for one that crashes the mesher",
          i2["Here"] == 0 and i2["Died"] == 0 and i2["Refused"] == 0,
          "here %d, died %d, refused %d" % (i2["Here"], i2["Died"], i2["Refused"]))
    check("the report view says it once", len(lines) == 1, lines)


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
        os.environ.pop("FC_TEST_HELPER_ROOM_MB", None)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
