"""Meshes finer than the memory allows: the helpers keep to it, the picture stays.

A plate of 3000 holes at a fine deviation, and four more, grew three mesh
helpers to 20 GB; the system ended the user's session with everything in it
(register 1201). The program has a floor for a finer mesh -- none is started
with less memory free -- and had none for what a helper grows to.

What is done: the helpers are given a made machine with 1500 MB free
(FC_TEST_HELPER_ROOM_MB) of which 512 are to be left (LevelMemoryFloorMB). A
plate of round holes is looked for that one helper alone has not the room for, at
a Deviation of 0.02 and an AngularDeflection of 2: how many holes that takes is
the kernel's affair (320 were 3.6 GB before register 1366, and are under 0.9 GB
with it). The plates looked with grow from 60 holes, each by what the one before
it took, and the program ends the helper of the last. Three plates of so many
holes are made and drawn, and each is given that detail. The view is turned until
every mesh asked for is made or given up, and 15 s more, so that the levels of
detail ask as often as they do.

What is asserted:
  - setup: a helper was ended for the memory;
  - the helpers together never held more than the machine had free, looked at
    fifty times a second from a thread;
  - each plate is still drawn, with triangles;
  - no shape is asked for again and again: the log says which plate each ending
    was of. The same detail, or a finer one, is tried again for a plate only
    where there can be half as much memory again as there was; and nothing is
    ended in the last 15 s, with the view turned all the while;
  - nothing was meshed in this process, and no shape is held for one that
    crashes the mesher;
  - the report view says once that shapes are shown in less detail.

It skips on a machine with less than 4 GB free, and where a plate of 6000 holes
still has the room.

Run through scripts/gui-test.sh or gui-test.cmd (isolated configuration, external
timeout). Linux and Windows: what another process holds is read from /proc, or
asked of the system.
"""
import ctypes
import os
import math
import re
import sys
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import console_lines  # the log lines, which are not in what the program prints

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HOLES = int(os.environ.get("GT_HOLES", "0"))  # 0: looked for
PLATES = int(os.environ.get("GT_PLATES", "3"))
ROOM = int(os.environ.get("GT_ROOM", "1500"))
FLOOR = 512
MOST_HOLES = 6000
DEVIATION = 0.02
ANGLE = 2.0
ENDED = re.compile(r"meshing (.*) of (\d+) faces to (\S+) mm and (\S+) rad: the helper was ended "
                   r"at (\d+) MB.*?, (\d+) MB to be had")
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


if sys.platform == "win32":
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")]

    class Memory(ctypes.Structure):
        _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD)] + [
            (name, ctypes.c_ulonglong) for name in (
                "ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile",
                "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]

    KERNEL = ctypes.WinDLL("kernel32")
    KERNEL.OpenProcess.restype = wintypes.HANDLE
    KERNEL.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    KERNEL.CloseHandle.argtypes = [wintypes.HANDLE]
    KERNEL.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]

    def holds(pid):
        """What a process holds of its own, in MB; 0 for one that is gone"""
        handle = KERNEL.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return 0
        c = Counters()
        c.cb = ctypes.sizeof(c)
        ok = KERNEL.K32GetProcessMemoryInfo(handle, ctypes.byref(c), c.cb)
        KERNEL.CloseHandle(handle)
        return c.PrivateUsage / 1048576.0 if ok else 0

    def free():
        m = Memory()
        m.dwLength = ctypes.sizeof(m)
        KERNEL.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullAvailPhys / 1048576.0
else:
    def holds(pid):
        """What a process holds of its own, in MB; 0 for one that is gone"""
        try:
            with open("/proc/%d/status" % pid) as f:
                return sum(int(l.split()[1]) for l in f
                           if l.startswith(("RssAnon", "VmSwap"))) / 1024.0
        except OSError:
            return 0

    def free():
        with open("/proc/meminfo") as f:
            return next(int(l.split()[1]) for l in f if l.startswith("MemAvailable")) / 1024.0


class Watch(threading.Thread):
    """What the helpers hold together, fifty times a second: the most, in MB"""

    def __init__(self):
        super().__init__(daemon=True)
        self.most = 0.0
        self.end = False

    def run(self):
        while not self.end:
            self.most = max(self.most, sum(holds(pid) for pid in info()["Pids"]))
            time.sleep(0.02)


def turn(view, seconds):
    end = time.monotonic() + seconds
    n = 0
    while time.monotonic() < end:
        n += 1
        (view.viewTop if n % 2 else view.viewBottom)()
        view.fitAll()
        pump(1.0)


def going():
    """How many meshes are asked for and neither made nor given up"""
    i = info()
    return sum(i["Calls"].values()) - sum(i[k] for k in (
        "Worker", "Here", "Died", "Refused", "NoMemory", "TooFine", "FellBack"))


def endings():
    """The endings for the memory the log tells of: (what for, faces, mm, rad, the
    helper's MB, the MB there were)"""
    return [(m[1], int(m[2]), float(m[3]), float(m[4]), int(m[5]), int(m[6]))
            for m in ENDED.finditer(console_lines.text())]


def holesTooMany():
    """The holes of a plate that one helper alone has not the room for; None with
    the reason noted where there is no such plate"""
    if free() < 4096:
        note("SKIP %.0f MB free, and the plates are looked for with 4096" % free())
        return None
    holes, tried = 60, []
    while True:
        shape = plate(holes)
        box = shape.BoundBox
        # As a view asks for it
        deflection = (box.XLength + box.YLength + box.ZLength) / 300.0 * DEVIATION
        watch = Watch()
        watch.start()
        made = Part.meshShape(shape, deflection, math.radians(ANGLE), "worker")
        watch.end = True
        watch.join()
        tried.append((holes, round(watch.most)))
        if not made:
            note("INFO plates tried, holes and MB: %s; the last had not the room" % tried)
            # Beside the kernel's own chances: the program's look is at intervals
            return min(MOST_HOLES, int(holes * 1.2))
        if holes >= MOST_HOLES:
            note("SKIP no plate takes the memory, by holes and MB: %s" % tried)
            return None
        # To 1.5 times the room, by what this one took, and by no more than 4 times
        grow = (1.5 * (ROOM - FLOOR) / max(watch.most, 1.0)) ** 0.75
        holes = min(MOST_HOLES, int(holes * min(4.0, max(1.3, grow))))


def settled(view, longest):
    """The view turned until nothing is being meshed; the seconds it took"""
    began = time.monotonic()
    while time.monotonic() - began < longest:
        turn(view, 1.0)
        if going() == 0:
            return time.monotonic() - began
    return None


def ownFaces(shape):
    """How many faces a helper is given: one that stands in two places, as a plate's
    top and bottom do, once"""
    own = []
    for face in shape.Faces:
        if not any(face.isPartner(other) for other in own):
            own.append(face)
    return len(own)


def triedAgain(ended):
    """The endings of a plate at a detail no less than one it had no memory for
    before, where there cannot be half as much again as there was then"""
    out = []
    for n, late in enumerate(ended):
        had = [e[5] for e in ended[:n]
               if e[1] == late[1] and late[2] <= e[2] * 1.0001 and late[3] <= e[3] * 1.0001]
        if had and 1.5 * max(had) > ROOM - FLOOR:
            out.append((late, had))
    return out


def run():
    render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
    render.SetInt("LevelMemoryFloorMB", FLOOR)
    # 5 degrees by default, which would make the finest mesh a third of the size
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part").SetFloat(
        "MinimumAngularDeflection", ANGLE)
    FreeCAD.setLogLevel("Part", "Log")
    os.environ["FC_TEST_HELPER_ROOM_MB"] = str(ROOM)
    holes = HOLES or holesTooMany()
    os.environ.pop("FC_TEST_HELPER_ROOM_MB", None)
    if not holes:
        return
    i0 = info()
    seen = len(endings())
    FreeCAD.Console.AttachObserver(heard)
    doc = FreeCAD.newDocument("Plates")
    plates = []
    for i in range(PLATES):
        p = doc.addObject("Part::Feature", "Plate%d" % i)
        # its own geometry each: nothing shared between them
        p.Shape = plate(holes + i)
        p.Placement.Base = FreeCAD.Vector(i * 1.1 * p.Shape.BoundBox.XLength, 0, 0)
        plates.append(p)
    doc.recompute()
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    settled(view, 120.0)
    before = [drawn(p.ViewObject)["faces"] for p in plates]
    note("INFO drawn before: %s" % before)
    os.environ["FC_TEST_HELPER_ROOM_MB"] = str(ROOM)
    watch = Watch()
    watch.start()
    began = time.monotonic()
    for p in plates:
        p.ViewObject.AngularDeflection = ANGLE
        p.ViewObject.Deviation = DEVIATION
    note("INFO the edit of the deviations took %.1f s" % (time.monotonic() - began))
    took = settled(view, 300.0)
    i1 = info()
    note("INFO every mesh was made or given up %s" % (
        "after %.0f s" % took if took is not None else "not in 300 s"))
    turn(view, 15.0)
    i2 = info()
    watch.end = True
    watch.join()
    after = [drawn(p.ViewObject)["faces"] for p in plates]
    note("INFO drawn after: %s; service %s" % (after, {k: i2.get(k) for k in (
        "Worker", "Here", "Died", "NoMemory", "TooFine", "MemoryEnded", "Waited", "Spawned",
        "Calls")}))
    ended = i2["MemoryEnded"] - i0["MemoryEnded"]
    late = i2["MemoryEnded"] - i1["MemoryEnded"]
    told = endings()[seen:]
    named = {ownFaces(p.Shape): p.Name for p in plates}
    for what, faces, mm, rad, size, there in told:
        note("INFO ended: %s, %s, to %.4g mm and %.3g rad, at %d MB, %d MB to be had" % (
            named.get(faces, "a shape of %d faces" % faces), what, mm, rad, size, there))
    note("INFO the helpers held at most %.0f MB together" % watch.most)
    check("the helpers held no more than was free", watch.most <= ROOM,
          "%.0f MB of %d" % (watch.most, ROOM))
    if not check("setup: a helper was ended for the memory", ended >= 1, "ended %d" % ended):
        return
    check("every plate is drawn", all(f and f[0][1] > 0 for f in after), after)
    check("setup: the log tells of each ending", len(told) == ended,
          "%d of %d" % (len(told), ended))
    check("setup: every mesh was made or given up", took is not None, "%d going" % going())
    again = triedAgain(told)
    check("nothing is asked for again and again", not again and late == 0,
          "%d ended, %d of them in the last 15 s; without the memory for it: %s" % (
              ended, late, again))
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
