"""The application quits while a progressive load's drain runs.

A progressive load's build that would mesh hands its shape to the pre-mesh
as a claim and parks; a worker meshes a twin of the shape in a mesh helper
(register 298, docs/DocumentLoad.md sec 18.21). The drain can therefore
stay "loading" for as long as a helper takes. What a quit then meets:

  - stopPreMesh waits, at the quit, for what the workers have out (a
    process must not leave with a thread inside OCCT, sec 18.8). It waited
    with no bound; now, past 5 s, the helpers are stopped, and a stopped
    call comes back at once, unmeshed, and is not meshed here instead.
    It waited holding the GIL, too, for a worker that logs (and the console
    takes the GIL for the Python observers): reached from a script's exit
    the quit never ended.
  - the user's quit was refused for the whole drain: the main window's
    close silently, by the progress bar's input filter, which the file
    read's blocking sequence installs and the drain's sliced one kept alive
    (and which swallowed every key with it); File > Exit and Ctrl+Q by the
    command gate, which refused Std_Quit for as long as the document was
    loading. Now the filter acts only while a sequence owns the GUI thread,
    and Std_Quit is refused only while objects are still arriving: once
    every object is in, a quit closes the documents (asking about a modified
    one as ever -- a loading one is not), drops their claims and stops the
    helpers within the bound.

GT_QUIT_HOW picks the case, one per process:
  exit   -- QCoreApplication.exit, as a script's exit;
  quit   -- Std_Quit (File > Exit);
  close  -- the main window's close (its X);
  ctrlq  -- Ctrl+Q into the main window, through the shortcut map; a skip
            on Windows, where Std_Quit has no key;
  none  -- Std_Quit during a drain with no claim (PreMeshOnLoad off: the
            drain meshes on the GUI thread, between its slices the quit
            comes).

What is done: a file made by a headless FreeCADCmd holds "Nest", a compound
of two plates of GT_HOLES round holes, the first again, moved, and one face
of the first -- which the open's pre-mesh leaves to the instanced build (a
part repeats) and the build refuses (the loose face is numbered inside the
first plate already, so the leaves' numbering is not contiguous), so the
drain claims it (with GT_NEST=nested, its own row, Nest is [[A, B], [A
moved]], which the instanced build takes: the drain claims its leaves); for "none", also 200 small boxes, so
the drain has slices to quit between. Render/CoarseDeferFaces is raised for
the run, or a shape of this size is drawn as a box and meshed elsewhere.

What is asserted (from a slot on aboutToQuit connected after the
pre-mesh's own, so it runs once stopPreMesh has returned):
  - the claim was out when the quit came (none: no claim was made, and the
    document was still loading);
  - the document was not modified by its load;
  - the quit closed every document, and the application left its loop;
  - the quit's waits ended within 10 s of it;
  - no mesh helper process is left.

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

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "claim-quit.FCStd")
HOLES = int(os.environ.get("GT_HOLES", "3000"))
HOW = os.environ.get("GT_QUIT_HOW", "exit")
# "nested" (its own row): Nest is [[A, B], [A moved]], which the instanced
# build takes, so the drain claims its distinct leaves (register 298 step 3)
NEST = os.environ.get("GT_NEST", "loose-face")
BOXES = 200 if HOW == "none" else 0
BOUND = 10.0
# how long a refused quit is given to show it was refused
REFUSED_AFTER = 3.0
PREMESH = "a shape pre-meshed at an open"
VISUAL = re.compile(r"progressive load (\S+): (\d+) of (\d+) visuals")
GATE = re.compile(r"Std_Quit was not run: (.*)")

MAKER = r"""
import math
import FreeCAD, Part

HOLES = %d
BOXES = %d
NEST = %r


def plate(index):
    side = int(math.ceil(math.sqrt(HOLES)))
    pitch = 10.0 + 0.01 * index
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


doc = FreeCAD.newDocument("ClaimQuit")
obj = doc.addObject("Part::Feature", "Nest")
first = plate(0)
if NEST == "nested":
    obj.Shape = Part.makeCompound([Part.makeCompound([first, plate(1)]),
                                   Part.makeCompound([first.translated(FreeCAD.Vector(0, 0, 10))])])
else:
    obj.Shape = Part.makeCompound([first, plate(1), first.translated(FreeCAD.Vector(0, 0, 10)),
                                   first.Faces[0]])
for k in range(BOXES):
    box = doc.addObject("Part::Feature", "Box%%d" %% k)
    box.Shape = Part.makeCylinder(2 + 0.001 * k, 5, FreeCAD.Vector(30 * (k %% 20), -40 - 30 * (k // 20), 0))
doc.recompute()
doc.saveAs(%r)
print("MADE")
"""

state = {"done": False, "drained": False, "quit": None, "out": False, "gate": None,
         "helpers": None, "modified": None, "loading": None}
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if VISUAL.search(msg):
        state["drained"] = True
    m = GATE.search(msg)
    if m:
        state["gate"] = m.group(1).strip()


def calls():
    return Part.meshServiceInfo().get("Calls", {}).get(PREMESH, 0)


def windows_helpers():
    """helpers() on Windows, which has no /proc: the processes whose parent
    is this one, from a snapshot of the running processes (one that has
    ended is not in it), made after this one (a parent id is not cleared
    when the parent ends, and ids are reused)"""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", wintypes.WCHAR * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    k32.CloseHandle.argtypes = [wintypes.HANDLE]

    def made(pid):
        """when `pid` was made, or None if it cannot be asked (gone)"""
        handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None
        try:
            times = [wintypes.FILETIME() for _ in range(4)]
            if not k32.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
                return None
            return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
        finally:
            k32.CloseHandle(handle)

    me = os.getpid()
    mine = made(me)
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if snap in (None, wintypes.HANDLE(-1).value):
        raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot")
    children = []
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.th32ParentProcessID == me and entry.th32ProcessID != me:
                children.append(entry.th32ProcessID)
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k32.CloseHandle(snap)
    live = []
    for pid in children:
        when = made(pid)
        if when is not None and mine is not None and when >= mine:
            live.append(pid)
    return live


def helpers():
    """The live child processes of this one: the mesh helpers, once the
    file's maker is gone. On Windows from a process snapshot
    (windows_helpers); from /proc where there is one (Linux), else from the
    process table (macOS, register 531)."""
    if os.name == "nt":
        return windows_helpers()
    task = "/proc/%d/task" % os.getpid()
    if not os.path.isdir(task):
        import subprocess
        from freecad import hiddenprocess
        # ps is a child of this process too while it lists: not a helper
        proc = hiddenprocess.Popen(["ps", "-A", "-o", "pid=,ppid=,stat="],
                                   stdout=subprocess.PIPE, text=True)
        out = proc.communicate()[0]
        me = os.getpid()
        live = []
        for line in out.splitlines():
            parts = line.split()
            if (len(parts) >= 3 and parts[1] == str(me) and int(parts[0]) != proc.pid
                    and not parts[2].startswith("Z")):
                live.append(int(parts[0]))
        return live
    pids = []
    for tid in os.listdir(task):
        try:
            with open(os.path.join(task, tid, "children"), encoding="utf-8") as f:
                pids += [int(x) for x in f.read().split()]
        except OSError:
            pass
    live = []
    for pid in pids:
        try:
            with open("/proc/%d/stat" % pid, encoding="utf-8") as f:
                if f.read().rsplit(")", 1)[1].split()[0] != "Z":
                    live.append(pid)
        except OSError:
            pass
    return live


def watch(before, began):
    if state["done"]:
        return
    if state["drained"]:
        check("the quit came during the drain", False, "the drain ended first")
        finish()
        return
    if HOW == "none":
        # between the drain's slices, the first turn after the open
        quit_now()
        return
    if calls() <= before:
        if time.monotonic() - began < 30:
            QtCore.QTimer.singleShot(10, lambda: watch(before, began))
        else:
            check("the claim was out when the quit came", False, "no call in 30 s")
            finish()
        return
    # out to the helper: let it be in the mesher, then quit
    QtCore.QTimer.singleShot(300, quit_now)


def quit_now():
    try:
        doc = FreeCAD.ActiveDocument
        state["out"] = not state["drained"]
        state["loading"] = bool(doc and doc.LiveImport)
        state["helpers"] = helpers()
        state["modified"] = [(n, FreeCADGui.getDocument(n).Modified)
                             for n in FreeCAD.listDocuments()]
        # after the pre-mesh's own slot (connected at its first claim), so
        # this runs once stopPreMesh has returned
        QtCore.QCoreApplication.instance().aboutToQuit.connect(after_waits)
        state["quit"] = time.monotonic()
        note("INFO quitting (%s); helpers %s" % (HOW, state["helpers"]))
        if HOW == "exit":
            QtCore.QCoreApplication.exit(0)
            return
        # a quit refused leaves the loop running: say so, then leave
        QtCore.QTimer.singleShot(int(REFUSED_AFTER * 1000), refused)
        if HOW == "quit" or HOW == "none":
            FreeCADGui.runCommand("Std_Quit")
        elif HOW == "close":
            FreeCADGui.getMainWindow().close()
        elif HOW == "ctrlq":
            mw = FreeCADGui.getMainWindow()
            mw.activateWindow()
            QtTest.QTest.keyClick(mw.windowHandle(), QtCore.Qt.Key_Q,
                                  QtCore.Qt.ControlModifier)
    except Exception:
        note("ABORT quit:\n" + traceback.format_exc())
        finish()


def claims_common():
    if HOW == "none":
        check("no claim was made, and the document was still loading",
              calls() == 0 and state["loading"] and state["out"],
              "calls %d, loading %s" % (calls(), state["loading"]))
    else:
        check("the claim was out when the quit came", state["out"])
        check("a mesh helper was running when the quit came", bool(state["helpers"]),
              state["helpers"])
    check("the document was not modified by its load",
          state["modified"] and not any(m for _, m in state["modified"]), state["modified"])


def refused():
    if state["done"]:
        return
    state["done"] = True
    claims_common()
    check("the quit closed the documents and left the loop", False,
          "refused; documents %s; the gate said: %s"
          % (list(FreeCAD.listDocuments().keys()), state["gate"]))
    RENDER.RemInt("CoarseDeferFaces")
    RENDER.RemBool("PreMeshOnLoad")
    note("DONE")
    QtCore.QCoreApplication.exit(0)


def after_waits():
    if state["done"]:
        return
    state["done"] = True
    took = time.monotonic() - state["quit"]
    claims_common()
    if HOW != "exit":
        check("the quit closed the documents and left the loop",
              not FreeCAD.listDocuments(), list(FreeCAD.listDocuments().keys()))
    check("the quit's waits ended within %.0f s" % BOUND, took <= BOUND, "%.2f s" % took)
    left = helpers()
    check("no mesh helper is left", not left, left)
    RENDER.RemInt("CoarseDeferFaces")
    RENDER.RemBool("PreMeshOnLoad")
    note("DONE")


def finish():
    if state["done"]:
        return
    state["done"] = True
    RENDER.RemInt("CoarseDeferFaces")
    RENDER.RemBool("PreMeshOnLoad")
    note("DONE")
    QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


def build():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetBool("ShowNaviCube", False)
        view.SetBool("UseNavigationAnimations", False)
        RENDER.SetBool("ProgressiveLoad", True)
        RENDER.SetBool("PreMeshOnLoad", HOW != "none")
        RENDER.SetInt("CoarseDeferFaces", 100000)
        FreeCAD.setLogLevel("Part", "Log")
        FreeCAD.Console.AttachObserver(observe)
        from freecad import hiddenprocess
        script = os.path.join(OUT, "make_claim_quit.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(MAKER % (HOLES, BOXES, NEST, PATH))
        cmd = FreeCAD.ConfigGet("ExeName") + "Cmd"
        exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd + ".exe")
        if not os.path.exists(exe):
            exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd)
        proc = hiddenprocess.run([exe, script], capture_output=True, text=True, timeout=300)
        if not check("the file was made headless", os.path.exists(PATH),
                     "rc %s %s" % (proc.returncode, proc.stderr[-500:])):
            finish()
            return
        before = calls()
        FreeCAD.openDocument(PATH)
        QtCore.QTimer.singleShot(0, lambda: watch(before, time.monotonic()))
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()


if HOW == "ctrlq" and os.name == "nt":
    # Std_Quit's key is QKeySequence::Quit, which Qt leaves empty on
    # Windows: Ctrl+Q quits nothing there, and Alt+F4, its quit, is the
    # window's close, which the "close" row claims
    note("SKIP Std_Quit has no key on Windows (QKeySequence::Quit is empty there); "
         "the window close is GuiDrainClaimQuitClose's")
    QtCore.QTimer.singleShot(0, finish)
else:
    QtCore.QTimer.singleShot(1500, build)
