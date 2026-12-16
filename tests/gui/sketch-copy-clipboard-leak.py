"""Copying sketch elements to the clipboard gives back what it allocates.

Copy (and Cut) write the selected geometry and its constraints out as Python
text. To do that the command cloned every selected geometry and every
constraint among them -- and never deleted a clone (upstream `5268aa43db`,
in the form of `fe8d2845ea`). Each Copy of a selection left a copy of it on
the heap for the life of the process.

Measured as the growth of the process's resident memory over repeated copies
of one large selection: 3000 lines, each with a constraint. The clipboard
text itself is replaced by every copy and does not accumulate.

Claims:

  - the copy puts the sketch's text on the clipboard (the control: the
    command ran);
  - after a warm-up, 30 more copies grow the process by less than 16 MB.

Scored against the tree before the change: see the commit message.
"""
# gui-test: offscreen
# (scripts/gui-test.cmd: the copy goes through the system clipboard, which a
# desktop may refuse a process -- offscreen, Qt's clipboard is the process's
# own; nothing here reads pixels)
import os
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SketchCopyClipboardLeak"
OBJ = "Sketch"
V = FreeCAD.Vector
LINES = 3000
WARMUP = 5
COPIES = 30
LIMIT_MB = 16.0


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle():
    for _ in range(5):
        QtWidgets.QApplication.processEvents()


def resident_mb():
    if os.name == "nt":
        # The working set: what /proc/self/statm calls resident
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (name, ctypes.c_size_t) for name in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                    "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        process = ctypes.windll.kernel32.GetCurrentProcess
        process.restype = wintypes.HANDLE
        info = ctypes.windll.psapi.GetProcessMemoryInfo
        info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        if not info(process(), ctypes.byref(counters), counters.cb):
            raise ctypes.WinError()
        return counters.WorkingSetSize / (1024.0 * 1024.0)
    if sys.platform == "darwin":
        # The physical footprint (task_info, TASK_VM_INFO), what Activity
        # Monitor's Memory column and vmmap show -- not ps's RSS, which
        # counts shared and compressed pages differently
        import ctypes

        class VmInfo(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in (
                "virtual_size", "region_count_and_page_size", "resident_size",
                "resident_size_peak", "device", "device_peak", "internal",
                "internal_peak", "external", "external_peak", "reusable",
                "reusable_peak", "purgeable_volatile_pmap", "purgeable_volatile_resident",
                "purgeable_volatile_virtual", "compressed", "compressed_peak",
                "compressed_lifetime", "phys_footprint")]

        libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        task = ctypes.c_uint.in_dll(libc, "mach_task_self_")
        info = VmInfo()
        count = ctypes.c_uint(ctypes.sizeof(info) // 4)
        TASK_VM_INFO = 22
        if libc.task_info(task, TASK_VM_INFO, ctypes.byref(info), ctypes.byref(count)) != 0:
            raise OSError("task_info failed")
        return info.phys_footprint / (1024.0 * 1024.0)
    with open("/proc/self/statm", encoding="utf-8") as f:
        pages = int(f.read().split()[1])
    return pages * os.sysconf("SC_PAGE_SIZE") / (1024.0 * 1024.0)


def run():
    try:
        import Part
        import Sketcher
        import SketcherGui  # noqa: F401  -- registers the commands

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", OBJ)
        sk.addGeometry([Part.LineSegment(V(0, i, 0), V(10, i, 0)) for i in range(LINES)], False)
        sk.addConstraint([Sketcher.Constraint("Horizontal", i) for i in range(LINES)])
        doc.recompute()
        FreeCADGui.ActiveDocument.setEdit(sk, 0)
        settle()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(sk, ["Edge%d" % (i + 1) for i in range(LINES)])
        settle()

        clipboard = QtGui.QGuiApplication.clipboard()
        clipboard.setText("")
        FreeCADGui.runCommand("Sketcher_CopyClipboard", 0)
        settle()
        text = clipboard.text()
        if not text:
            note("SKIP: the clipboard refused the copy; run offscreen, "
                 "where Qt's clipboard is the process's own")
        else:
            check("the copy puts the sketch's text on the clipboard",
                  text.startswith("# Copied from sketcher.") and text.count("LineSegment") >= LINES,
                  (len(text), text.count("LineSegment")))

            for _ in range(WARMUP):
                FreeCADGui.runCommand("Sketcher_CopyClipboard", 0)
            settle()
            before = resident_mb()
            for _ in range(COPIES):
                FreeCADGui.runCommand("Sketcher_CopyClipboard", 0)
            settle()
            grown = resident_mb() - before
            check("%d more copies grow the process by less than %g MB" % (COPIES, LIMIT_MB),
                  grown < LIMIT_MB, "%.1f MB" % grown)

        FreeCADGui.Selection.clearSelection()
        FreeCADGui.ActiveDocument.resetEdit()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())

    try:
        FreeCADGui.Selection.clearSelection()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)



def clipboard_is_the_runs():
    """This test writes the clipboard. Only a run's own may be written: Qt's
    offscreen platform keeps a clipboard of the process's own, and
    gui-test.sh's Xvfb or headless compositor is the run's own
    (GT_PRIVATE_DISPLAY=1). A real window anywhere else -- a Windows hidden
    desktop shares its window station's clipboard, a Mac account has one --
    has the user's, and what the user copied is not overwritten."""
    return (QtWidgets.QApplication.platformName() == "offscreen"
            or os.environ.get("GT_PRIVATE_DISPLAY") == "1")


def guarded(entry):
    def start():
        if not clipboard_is_the_runs():
            note("SKIP this test writes the clipboard, and this run's clipboard is the user's "
                 "own (platform %s)" % QtWidgets.QApplication.platformName())
            note("DONE")
            QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)
            return
        platform = QtWidgets.QApplication.platformName()
        note("INFO the clipboard is this run's own: %s" % (
            "platform offscreen" if platform == "offscreen"
            else "GT_PRIVATE_DISPLAY=1 (platform %s)" % platform))
        entry()
    return start


# Deferred: a script handed to FreeCAD runs before the event loop is up.
QtCore.QTimer.singleShot(1500, guarded(run))
