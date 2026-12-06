"""A module of GUI-only unit tests (a FreeCAD.__unit_test__ entry the console
run, FreeCADCmd -t, never sees), run in the GUI.

The workbench and the module come from the registration in
tests/gui/CMakeLists.txt: GT_UT_WB activates the workbench the module's tests
expect (empty: none), GT_UT_MOD is the dotted name unittest loads (a module,
a class or a case). The shape is fem-workbench-suite.py's. Each case is
written as a PASS or FAIL line, a skipped one as SKIP with its reason.
Deferred deletes are flushed after each case, as in
assembly-workbench-suite.py.

A modal box nobody answers would stop the run until the timeout, so a
sweeper closes one and says so in a SWEPT line -- but only after GRACE
seconds: a test that answers its own dialog from a timer must get there
first. TestPartDesignGui.testMoveSingleFeature answers its "Select body"
box from a 500 ms timer, and a sweeper that closed boxes at once beat it
and failed it (g1pro, 2026-12-05).

A first start's own boxes are not the tests': the made home is a first
start, so the BIM workbench showed its Welcome box on activation (its
FirstTime preference, src/Mod/BIM/InitGui.py) and the sweeper closed it.
The preference is set as a user who has seen it has it, before any
workbench is activated, so no box appears.

Not registered through this wrapper, and why:
  - TestSketcherGui: every case in it is commented out; it loads nothing.
  - TestAddonManagerGui: TestInstallerGui's setUp makes an AddonInstaller,
    whose constructor fetches the allowed packages list from GitHub
    (addonmanager_installer.py, _update_allowed_packages_list); a test must
    not reach the network.
  - nativeifc.ifc_selftest: not in FreeCAD.__unit_test__ (src/Mod/BIM/
    InitGui.py, commented out since the BIM workbench came from upstream),
    and the process crashes in it on Windows.
"""

import os
import time
import traceback
import unittest

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WB = os.environ.get("GT_UT_WB", "")
MOD = os.environ.get("GT_UT_MOD", "")
GRACE = 5.0  # seconds a modal box is left to the test that raised it

SEEN = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def sweep():
    try:
        app = QtWidgets.QApplication
        now = time.monotonic()
        for w in [app.activeModalWidget()] + list(app.topLevelWidgets()):
            if w is None or not w.isVisible() or not isinstance(w, QtWidgets.QDialog):
                continue
            if not (w.isModal() or w is app.activeModalWidget()):
                continue
            first = SEEN.setdefault(id(w), now)
            if now - first < GRACE:
                continue
            SEEN.pop(id(w), None)
            text = w.windowTitle()
            if isinstance(w, QtWidgets.QMessageBox):
                text += ": " + w.text()
            note("SWEPT %s %s" % (type(w).__name__, text.replace("\n", " ")[:200]))
            w.reject()
    except Exception:
        note("SWEEP-ERROR " + traceback.format_exc().replace("\n", " | ")[:500])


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
        note("FAIL " + test.id() + " | " + str(err[1]).replace("\n", " | ")[:2000])

    def addError(self, test, err):
        super().addError(test, err)
        note("FAIL " + test.id() + " | "
             + "".join(traceback.format_exception(*err)).replace("\n", " | ")[-2000:])

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        note("SKIP " + test.id() + " | " + reason)


def run():
    t0 = time.monotonic()
    try:
        if not MOD:
            note("FAIL GT_UT_MOD names no module")
            raise SystemExit
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
            "AutoSaveEnabled", False)
        # BIM's first-start Welcome box (see the docstring)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/BIM").SetBool(
            "FirstTime", False)
        if WB:
            FreeCADGui.activateWorkbench(WB)
            active = FreeCADGui.activeWorkbench().name()
            if active != WB:
                note("FAIL the workbench %s is active | %s is" % (WB, active))
        suite = unittest.defaultTestLoader.loadTestsFromName(MOD)
        with open(os.path.join(OUT, "unittest.txt"), "w", encoding="utf-8") as stream:
            result = unittest.TextTestRunner(
                stream=stream, resultclass=Result, verbosity=2).run(suite)
        note("RAN %d, %d failures, %d errors, %d skipped, %.1f s"
             % (result.testsRun, len(result.failures), len(result.errors),
                len(result.skipped), time.monotonic() - t0))
        if result.testsRun == 0:
            note("FAIL no test ran")
    except SystemExit:
        pass
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCAD.closeDocument(name)
        except Exception:
            pass
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


SWEEPER = QtCore.QTimer()
SWEEPER.timeout.connect(sweep)
SWEEPER.start(500)
QtCore.QTimer.singleShot(1500, run)
