"""The Assembly workbench's tests, in the GUI.

src/Mod/Assembly/TestAssemblyWorkbench.py lists every Assembly test module;
run headless, the GUI ones skip. Here the whole list runs with the
workbench active, so the panels, the tree and the 3D view are there.
GT_ASSEMBLY_TESTS names one module or case instead (a dotted name, e.g.
AssemblyTests.TestGuiCommands).

GT_ASSEMBLY_PART ("k/n") runs part k of n of the whole list: its test modules
(AssemblyTests.TestX) in name order, cut where PART_STARTS says. Every module
is in exactly one part, so a module added to the list later lands in a part
by its name, and the parts together run every case the whole list does.
The whole list took 1666 s alone on a Windows box (2026-12-07), 134 s under
the one test's 1800 s guard, and the work grows; tests/gui/CMakeLists.txt
registers one test per part instead.

Each unittest case is written as a PASS or FAIL line, a skipped one as SKIP
with its reason: some need a sample file that is not given. Deferred deletes
are flushed after each case, as a long run of task panels otherwise piles
up widgets to Windows' cap of GDI objects.
"""
import os
import traceback
import unittest

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

# Where each part's modules start, in name order; part 1 starts at the first.
# Cut by the modules' times alone on 2026-12-07 (Windows): A..E 473 s,
# TestFlexible* 589 s (TestFlexibleBody alone 584 s), TestFreeze.. 569 s.
PART_STARTS = ("", "AssemblyTests.TestFlexible", "AssemblyTests.TestFreeze")


# One handle for the run, a flush per line: the launcher, and a crash, need
# each line on disk at once. Not opened again per line: on a box whose file
# agent rescans a file each time it is closed, every line cost more as the
# file grew (register 411).
_result = None


def note(msg):
    global _result
    if _result is None:
        _result = open(RESULT, "a", encoding="utf-8")
    _result.write(str(msg) + "\n")
    _result.flush()


class Result(unittest.TextTestResult):
    def stopTest(self, test):
        super().stopTest(test)
        app = QtCore.QCoreApplication.instance()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        app.processEvents()

    def addSuccess(self, test):
        super().addSuccess(test)
        note("PASS " + test.id())

    def addFailure(self, test, err):
        super().addFailure(test, err)
        note("FAIL " + test.id() + " | " + str(err[1])[:2000])

    def addError(self, test, err):
        super().addError(test, err)
        note("FAIL " + test.id() + " | " + "".join(traceback.format_exception(*err))[-2000:])

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        note("SKIP " + test.id() + " | " + reason)


def cases(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from cases(t)
        else:
            yield t


def part_of(suite, part):
    """Part k of n ("k/n") of the whole list, or None (a FAIL said) when n is
    not the number of parts PART_STARTS cuts."""
    try:
        k, n = (int(x) for x in part.split("/"))
    except ValueError:
        k = n = 0
    if n != len(PART_STARTS) or not 1 <= k <= n:
        note("FAIL GT_ASSEMBLY_PART %r is not k/%d" % (part, len(PART_STARTS)))
        return None
    lo = PART_STARTS[k - 1]
    hi = PART_STARTS[k] if k < n else None
    mods = set()
    out = unittest.TestSuite()
    for t in cases(suite):
        mod = type(t).__module__
        if mod >= lo and (hi is None or mod < hi):
            out.addTest(t)
            mods.add(mod)
    note("INFO part %d/%d: %d cases of %d modules: %s"
         % (k, n, out.countTestCases(), len(mods), " ".join(sorted(mods))))
    return out


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
            "AutoSaveEnabled", False
        )
        FreeCADGui.activateWorkbench("AssemblyWorkbench")
        name = os.environ.get("GT_ASSEMBLY_TESTS")
        if name:
            import TestAssemblyWorkbench  # noqa: F401, the modules it imports

            suite = unittest.defaultTestLoader.loadTestsFromName(name)
        else:
            import TestAssemblyWorkbench

            suite = unittest.defaultTestLoader.loadTestsFromModule(TestAssemblyWorkbench)
            part = os.environ.get("GT_ASSEMBLY_PART")
            if part:
                # a bad part runs nothing: its FAIL is said, then "no test ran"
                suite = part_of(suite, part) or unittest.TestSuite()
        with open(os.path.join(OUT, "unittest.txt"), "w", encoding="utf-8") as stream:
            result = unittest.TextTestRunner(
                stream=stream, resultclass=Result, verbosity=2
            ).run(suite)
        note(
            "RAN %d, %d failures, %d errors, %d skipped"
            % (result.testsRun, len(result.failures), len(result.errors), len(result.skipped))
        )
        if result.testsRun == 0:
            note("FAIL no test ran")
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
