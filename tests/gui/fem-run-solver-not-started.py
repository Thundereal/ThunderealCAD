"""Run Solver with a program that cannot start, or that ends in another way
than well: the wait cursor goes, and the user is told what to do.

Register 878. FEM's Run Solver set the wait cursor and took it off when the
solver's process said it had finished. A program that is not there never
starts, so it never finishes: the cursor stayed for good, and the only word
was a line in the Report view.

Needs no solver installed: the paths in the FEM preferences (the run's own
configuration) are set to a file that is not there, or to a stand-in, a small
script that writes a line to a file and then ends, or stays.

Claims, for CalculiX, Elmer and Z88, each on the box analysis of the FEM
examples:
  - its program not there: Run Solver opens a message that names the program
    and the preferences page where its path is set, and leaves no wait
    cursor; pressed again, the same;
  - Elmer with its solver there and its mesh converter not: the message names
    the converter;
  - the solver's own panel says the same words in its log, and leaves no wait
    cursor.
And with CalculiX's stand-in:
  - a program that starts and ends with an error, one that ends well with no
    result, and one that is killed: no wait cursor is left;
  - while one runs the wait cursor is there, and Run Solver pressed again
    says that it is running and starts no second one;
  - the document closed while it runs: no wait cursor is left and the program
    is not left running;
  - the same three from the solver's panel: Run pressed again says so in the
    log and starts no second one, Cancel stops the program and leaves no wait
    cursor, and so does closing the document;
  - Elmer's document closed while its mesh converter runs: the solver is not
    started after it;
  - the Gmsh panel's document closed while the mesher runs: as the solver's;
  - no Python error is reported after any of these, nor by a panel that was
    only open, when another document is worked in.
"""
import os
import stat
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FEM = "User parameter:BaseApp/Preferences/Mod/Fem/"
WINDOWS = os.name == "nt"
NOWHERE = os.path.join(OUT, "not-there")
RUNS = os.path.join(OUT, "stand-in-runs.txt")
NOT_RUNNING = QtCore.QProcess.ProcessState.NotRunning
RUNNING = QtCore.QProcess.ProcessState.Running
# solver: (the example's, its type, its preferences page, its programs' settings)
SOLVERS = {
    "CalculiX": (None, "CalculiX", [("Ccx", "ccxBinaryPath")]),
    "Elmer": ("elmer", "Elmer", [("Elmer", "gridBinaryPath"), ("Elmer", "elmerBinaryPath")]),
    "Z88": ("z88", "Z88", [("Z88", "z88BinaryPath")]),
}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def wait(seconds, until=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        if until is not None and until():
            return True
        time.sleep(0.005)
    return until is None


def cursor():
    c = QtWidgets.QApplication.overrideCursor()
    return None if c is None else c.shape().name


def clear_cursor():
    """No scenario starts with the wait cursor of the one before"""
    while QtWidgets.QApplication.overrideCursor() is not None:
        QtWidgets.QApplication.restoreOverrideCursor()


class Messages(QtCore.QObject):
    """Reads and closes any message box that opens (its exec() blocks)"""

    def __init__(self):
        super().__init__()
        self.texts = []
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.poll)
        self.timer.start()

    def poll(self):
        w = QtWidgets.QApplication.activeModalWidget()
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            self.texts.append(" ".join([w.windowTitle(), w.text(), w.informativeText()]))
            # the box is there to be read: not under a wait cursor
            self.cursor = cursor()
            w.reject()

    def take(self):
        texts, self.texts = self.texts, []
        return texts


def stand_in(name, does):
    """A program that writes a line to RUNS, then `does`: "fail" ends with
    exit code 3, "well" with 0, "short" with 0 after 3 s, "die" is killed,
    "stay" runs for a minute"""
    path = os.path.join(OUT, name + (".cmd" if WINDOWS else ""))
    if WINDOWS:
        end = {"fail": "exit /b 3", "well": "exit /b 0", "die": "exit /b 3",
               "short": "ping -n 4 127.0.0.1 >nul\r\nexit /b 0",
               "stay": "ping -n 61 127.0.0.1 >nul"}[does]
        text = '@echo off\r\necho %s>>"%s"\r\n%s\r\n' % (name, RUNS, end)
    else:
        end = {"fail": "exit 3", "well": "exit 0", "short": "exec sleep 3", "die": "kill -9 $$",
               "stay": "exec sleep 60"}[does]
        text = '#!/bin/sh\necho %s >> "%s"\n%s\n' % (name, RUNS, end)
    with open(path, "w", newline="") as f:
        f.write(text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


def runs():
    if not os.path.exists(RUNS):
        return []
    with open(RUNS, encoding="utf-8") as f:
        return f.read().split()


def set_program(group, key, path):
    FreeCAD.ParamGet(FEM + group).SetString(key, path)


def model(which):
    """The box analysis with this solver: (document, solver)"""
    import FemGui
    import ObjectsFem
    from femexamples.boxanalysis_static import setup

    example = SOLVERS[which][0]
    doc = FreeCAD.newDocument("Not" + which)
    setup(doc, example or "ccxtools", test_mode=True)
    if example:
        solver = [o for o in doc.Analysis.Group if o.isDerivedFrom("Fem::FemSolverObjectPython")][0]
    else:
        doc.removeObject("CalculiXCcxTools")
        solver = ObjectsFem.makeSolverCalculiX(doc, "CalculiX")
        doc.Analysis.addObject(solver)
    doc.recompute()
    FemGui.setActiveAnalysis(doc.Analysis)
    wait(0.5)
    return doc, solver


def press(solver):
    """Run Solver, as the toolbar does. False if it is greyed out"""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(solver)
    wait(0.3)
    if not FreeCADGui.Command.get("FEM_SolverRun").isActive():
        return False
    FreeCADGui.runCommand("FEM_SolverRun")
    return True


def close(doc):
    FreeCADGui.Control.closeDialog()
    FreeCAD.closeDocument(doc.Name)
    wait(0.5)
    clear_cursor()
    MESSAGES.take()


def said(texts, program, page):
    """Whether one message names the program and the page to set it on"""
    return len(texts) == 1 and program in texts[0] and "FEM" in texts[0] and page in texts[0]


def not_there(which):
    _, page, settings = SOLVERS[which]
    for i, (group, key) in enumerate(settings):
        set_program(group, key, "%s-%d" % (NOWHERE, i))
    doc, solver = model(which)
    try:
        for time_ in ("", ", pressed again"):
            tag = "%s not there%s" % (which, time_)
            MESSAGES.take()
            if not check("%s: Run Solver can be pressed" % tag, press(solver)):
                return
            wait(5, lambda: MESSAGES.texts and cursor() is None)
            wait(0.5)
            texts = MESSAGES.take()
            check("%s: one message names the program and the preferences page" % tag,
                  said(texts, NOWHERE + "-0", page), texts)
            check("%s: no wait cursor is left" % tag, cursor() is None, cursor())
            clear_cursor()
    finally:
        close(doc)


def converter_not_there():
    set_program("Elmer", "gridBinaryPath", NOWHERE + "-grid")
    set_program("Elmer", "elmerBinaryPath", stand_in("elmer-well", "well"))
    doc, solver = model("Elmer")
    try:
        before = len(runs())
        press(solver)
        wait(5, lambda: MESSAGES.texts and cursor() is None)
        wait(0.5)
        texts = MESSAGES.take()
        check("Elmer's mesh converter not there: one message names it and the preferences page",
              said(texts, NOWHERE + "-grid", "Elmer"), texts)
        check("Elmer's mesh converter not there: the solver is not run without its mesh",
              len(runs()) == before, runs()[before:])
        check("Elmer's mesh converter not there: no wait cursor is left", cursor() is None, cursor())
    finally:
        close(doc)


def panel_parts():
    """The open solver panel's Run, Cancel and log. Not by findChildren() of
    the main window: PySide keeps each widget that lists as the window's child
    after it is deleted, and gives it out again, dead, for a new widget at the
    same address."""
    shown = [w for w in QtWidgets.QApplication.allWidgets() if w.isVisible()]
    boxes = [w for w in shown if isinstance(w, QtWidgets.QDialogButtonBox)
             and w.button(QtWidgets.QDialogButtonBox.Apply) is not None]
    logs = [w for w in shown if isinstance(w, QtWidgets.QTextEdit)
            and w.objectName() == "te_output"]
    if len(boxes) != 1 or len(logs) != 1:
        raise RuntimeError("no one panel: %d button boxes, %d logs" % (len(boxes), len(logs)))
    return (boxes[0].button(QtWidgets.QDialogButtonBox.Apply),
            boxes[0].button(QtWidgets.QDialogButtonBox.Cancel), logs[0])


def in_the_panel(which):
    _, page, settings = SOLVERS[which]
    for i, (group, key) in enumerate(settings):
        set_program(group, key, "%s-%d" % (NOWHERE, i))
    doc, solver = model(which)
    try:
        FreeCADGui.getDocument(doc.Name).setEdit(solver)
        wait(1)
        run, _, log = panel_parts()
        check("%s's panel: its Run button and its log are there" % which, run.isEnabled())
        run.click()
        wait(5, lambda: NOWHERE in log.toPlainText())
        wait(0.5)
        text = log.toPlainText()
        check("%s's panel, not there: its log names the program and the preferences page" % which,
              NOWHERE + "-0" in text and "FEM" in text and page in text, repr(text[-300:]))
        check("%s's panel, not there: no wait cursor is left" % which, cursor() is None, cursor())
    finally:
        FreeCADGui.getDocument(doc.Name).resetEdit()
        close(doc)


def ends(does, what):
    set_program("Ccx", "ccxBinaryPath", stand_in("ccx-" + does, does))
    doc, solver = model("CalculiX")
    try:
        before = len(runs())
        press(solver)
        started = wait(5, lambda: len(runs()) > before)
        wait(5, lambda: cursor() is None)
        wait(0.5)
        check("a program that %s: it was started" % what, started, runs()[before:])
        check("a program that %s: no wait cursor is left" % what, cursor() is None, cursor())
    finally:
        close(doc)


def stays():
    set_program("Ccx", "ccxBinaryPath", stand_in("ccx-stay", "stay"))
    doc, solver = model("CalculiX")
    process = None
    closed = False
    try:
        before = len(runs())
        press(solver)
        wait(5, lambda: len(runs()) > before)
        process = solver.Tool.process
        if not check("a program that runs on: it runs, under the wait cursor",
                     process.state() != NOT_RUNNING and cursor() is not None,
                     (process.state(), cursor())):
            return
        MESSAGES.take()
        press(solver)
        wait(1.5)
        texts = MESSAGES.take()
        check("pressed again while it runs: one message says that it is already running",
              len(texts) == 1 and "already running" in texts[0], texts)
        check("pressed again while it runs: no second one is started", len(runs()) == before + 1,
              runs()[before:])
        check("pressed again while it runs: the first one runs on, under the wait cursor",
              process.state() != NOT_RUNNING and cursor() is not None, (process.state(), cursor()))
        FreeCAD.closeDocument(doc.Name)
        closed = True
        wait(5, lambda: cursor() is None and process.state() == NOT_RUNNING)
        check("the document closed while it runs: no wait cursor is left", cursor() is None, cursor())
        check("the document closed while it runs: the program is not left running",
              process.state() == NOT_RUNNING, process.state())
    finally:
        if process is not None and process.state() != NOT_RUNNING:
            process.kill()
            process.waitForFinished(5000)
        if not closed:
            FreeCAD.closeDocument(doc.Name)
        clear_cursor()


def stays_in_the_panel():
    set_program("Ccx", "ccxBinaryPath", stand_in("ccx-stay", "stay"))
    doc, solver = model("CalculiX")
    name = doc.Name
    process = None
    try:
        FreeCADGui.getDocument(name).setEdit(solver)
        wait(1)
        process = solver.Tool.process
        run, cancel, log = panel_parts()
        for again in (False, True):
            before = len(runs())
            run.click()
            started = wait(10, lambda: len(runs()) > before and process.state() == RUNNING)
            if not check("the panel, a program that runs on%s: it runs, under the wait cursor"
                         % (", run again after Cancel" if again else ""),
                         started and cursor() is not None, (process.state(), cursor())):
                return
            if again:
                break
            run.click()
            wait(1.5)
            check("the panel, Run pressed again: the log says that it is already running",
                  "already running" in log.toPlainText(), repr(log.toPlainText()[-200:]))
            check("the panel, Run pressed again: no second one is started",
                  len(runs()) == before + 1, runs()[before:])
            cancel.click()
            wait(5, lambda: cursor() is None and process.state() == NOT_RUNNING)
            check("the panel, Cancel while it runs: the program is stopped",
                  process.state() == NOT_RUNNING, process.state())
            check("the panel, Cancel while it runs: no wait cursor is left", cursor() is None,
                  cursor())
            clear_cursor()
        FreeCAD.closeDocument(name)
        wait(5, lambda: cursor() is None and process.state() == NOT_RUNNING)
        check("the panel, the document closed while it runs: no wait cursor is left",
              cursor() is None, cursor())
        check("the panel, the document closed while it runs: the program is not left running",
              process.state() == NOT_RUNNING, process.state())
    finally:
        if process is not None and process.state() != NOT_RUNNING:
            process.kill()
            process.waitForFinished(5000)
        FreeCADGui.Control.closeDialog()
        if name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(name)
        clear_cursor()


def report():
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")


def closed_in_the_panel(what, make, programs, runs_first, never, until=8):
    """The panel of what make() gives, its Run pressed (unless runs_first is
    empty), its document closed while the program runs_first is running; then
    another document is worked in"""
    for group, key, name, does in programs:
        set_program(group, key, stand_in(name, does))
    doc, obj = make()
    name = doc.Name
    process = None
    try:
        FreeCADGui.getDocument(name).setEdit(obj)
        wait(1)
        process = obj.Tool.process
        run, _, log = panel_parts()
        before = len(runs())
        if runs_first:
            run.click()
            if not check("%s: %s runs" % (what, runs_first),
                         wait(15, lambda: runs_first in runs()[before:]),
                         (runs()[before:], log.toPlainText()[-300:])):
                return
        report().clear()
        FreeCAD.closeDocument(name)
        wait(until, None if never else lambda: cursor() is None and process.state() == NOT_RUNNING)
        if runs_first:
            check("%s: no wait cursor is left" % what, cursor() is None, cursor())
            check("%s: no program is left running" % what, process.state() == NOT_RUNNING,
                  process.state())
        if never:
            check("%s: %s is not started after it" % (what, never), never not in runs()[before:],
                  runs()[before:])
        other = FreeCAD.newDocument("Other")
        other.addObject("App::FeaturePython", "Feature").Label = "changed"
        wait(0.5)
        FreeCAD.closeDocument(other.Name)
        text = report().toPlainText()
        check("%s: no error is reported after it" % what,
              not any(w in text for w in ("Traceback", "Error", "deleted")), repr(text[-400:]))
    finally:
        if process is not None and process.state() != NOT_RUNNING:
            process.kill()
            process.waitForFinished(5000)
        FreeCADGui.Control.closeDialog()
        if name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(name)
        clear_cursor()


def gmsh_mesh():
    import ObjectsFem

    doc, _ = model("CalculiX")
    mesh = ObjectsFem.makeMeshGmsh(doc, "Gmsh")
    mesh.Shape = doc.Box
    doc.Analysis.addObject(mesh)
    doc.recompute()
    return doc, mesh


CCX = [("Ccx", "ccxBinaryPath", "ccx-stay", "stay")]
ELMER = [("Elmer", "gridBinaryPath", "grid-short", "short"),
         ("Elmer", "elmerBinaryPath", "elmer-stay", "stay")]
GMSH = [("Gmsh", "gmshBinaryPath", "gmsh-stay", "stay")]


def main():
    global MESSAGES
    MESSAGES = Messages()
    # the working folders the tools make go where the run's own folder is
    tempfile.tempdir = tempfile.mkdtemp(prefix="work-", dir=OUT)
    FreeCADGui.activateWorkbench("FemWorkbench")
    wait(1)
    for name, step in [("not there: " + s, lambda s=s: not_there(s)) for s in SOLVERS] \
            + [("converter", converter_not_there)] \
            + [("panel: " + s, lambda s=s: in_the_panel(s)) for s in SOLVERS] \
            + [("fails", lambda: ends("fail", "ends with an error")),
               ("well", lambda: ends("well", "ends well with no result")),
               ("dies", lambda: ends("die", "is killed")),
               ("stays", stays),
               ("stays, in the panel", stays_in_the_panel),
               ("closed: CalculiX", lambda: closed_in_the_panel(
                   "CalculiX's document closed while it runs", lambda: model("CalculiX"), CCX,
                   "ccx-stay", "")),
               ("closed: Elmer's converter", lambda: closed_in_the_panel(
                   "Elmer's document closed while its converter runs", lambda: model("Elmer"),
                   ELMER, "grid-short", "elmer-stay")),
               ("closed: Gmsh", lambda: closed_in_the_panel(
                   "Gmsh's document closed while it runs", gmsh_mesh, GMSH, "gmsh-stay", "")),
               ("closed: only open", lambda: closed_in_the_panel(
                   "Elmer's document closed with its panel open", lambda: model("Elmer"), ELMER,
                   "", ""))]:
        try:
            step()
        except Exception:
            note("FAIL ABORT in %s: %s" % (name, traceback.format_exc().replace("\n", " | ")))
            clear_cursor()
    note("DONE")
    QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(2500, main)
