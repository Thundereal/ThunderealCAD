"""The status bar's worker button: the master switch of the worker
processes (Preferences/Workers: Enabled, docs/WorkerProcess.md sec 106).

Workers are not yet as reliable as hoped, so the user wants them off in
one click. Off, no work goes to a worker -- each kind keeps its own
switch -- and the pool lets go of the workers standing by and of their
copies at once; a job already running finishes and is put in. Claims:
  - the button is in the status bar beside the sandbox indicator, lit
    (checked) with workers on, its tooltip naming the preference page;
  - (control) with it on, Refresh recomputes in a worker;
  - a click: the parameter off, the button unlit; the pool has no worker,
    no copy, and no standby is left; Refresh then recomputes here, with no
    worker started and the result equal to a worker's;
  - a click again: on, and the next Refresh goes to a worker again, the
    result equal to the one made here;
  - the parameter set from Python: the button follows, both ways;
  - switched off while a recompute is with a worker: it finishes and is
    put in, and then the pool is empty;
  - the switch survives a restart: a second program reading the same
    user.cfg reads it off.
"""
import os
import subprocess
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

import TestWorkerPool

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def until(cond, seconds):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        pump(0.05)
    return cond()


def button(name):
    return FreeCADGui.getMainWindow().findChild(QtWidgets.QToolButton, name)


def click(b):
    QtTest.QTest.mouseClick(b, QtCore.Qt.LeftButton)
    pump(0.3)


def refresh(doc, obj, value):
    """Touch the object by a new Input and run the Refresh command"""
    obj.Input = value
    FreeCADGui.runCommand("Std_Refresh")
    pump(0.2)


def settled(pool):
    return until(lambda: not pool.recomputing(), 60)


def empty(pool):
    i = pool.info()
    return i["Workers"] == 0 and not i["Pids"] and not i["Copy"]


def restarted_reads():
    """What a second program reading the same user.cfg finds"""
    FreeCAD.saveParameter()
    cfg = FreeCAD.ConfigGet("UserParameter")
    out = os.path.join(OUT, "restart.txt")
    # The console beside this build, named after the running program -- a
    # branded build renames it (ThunderealCmd) -- else FreeCADCmd, as
    # TestWorkerPool._consoleExe finds it. Every build has one: none found
    # is a broken build or a wrong lookup, and the claim fails with the
    # paths it tried
    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    tried = [os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
             for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd")]
    cmd = next((path for path in tried if os.path.isfile(path)), None)
    if not cmd:
        return "no console program, tried %s" % tried
    code = ("import FreeCAD\n"
            "g = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Workers')\n"
            "open(%r, 'w').write(str(g.GetBool('Enabled', True)))\n" % out)
    script = os.path.join(OUT, "restart.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(code)
    # Through freecad.hiddenprocess, which keeps a console program's window
    # off the user's screen on Windows (TestHiddenProcess checks every start)
    from freecad import hiddenprocess

    hiddenprocess.run([cmd, "--user-cfg", cfg, script], timeout=120,
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        return open(out, encoding="utf-8").read().strip()
    except OSError as e:
        return "nothing read: %s" % e


def run():
    try:
        WORKERS.RemBool("Enabled")
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        pump(0.5)
        ind = button("SB_WorkerIndicator")
        sandbox = button("SB_SandboxIndicator")
        check("the worker button is in the status bar", ind is not None and ind.isVisible())
        if ind is None:
            return
        check("beside the sandbox indicator",
              sandbox is not None and ind.parent() is sandbox.parent()
              and abs(ind.geometry().center().y() - sandbox.geometry().center().y()) <= 2
              and min(abs(ind.geometry().left() - sandbox.geometry().right()),
                      abs(sandbox.geometry().left() - ind.geometry().right())) <= 12,
              (ind.geometry(), sandbox.geometry() if sandbox else None))
        check("the same size as it", sandbox is not None
              and abs(ind.height() - sandbox.height()) <= 2, (ind.size(), sandbox.size()))
        check("lit with workers on", ind.isChecked())
        check("its tooltip names the preference page",
              "Preferences" in ind.toolTip() and "Document" in ind.toolTip(), ind.toolTip())

        doc = FreeCAD.newDocument("WorkerToggle")
        obj = doc.addObject("App::FeaturePython", "Counted")
        TestWorkerPool._Counted(obj)
        obj.Input = 1
        doc.recompute()
        pool = FreeCAD.workerPool(doc)

        refresh(doc, obj, 3)
        check("(on: Refresh recomputes in a worker)", pool.recomputing() or (
            obj.MadeBy not in (0, os.getpid())), pool.recomputeInfo())
        settled(pool)
        check("(the worker's result)", obj.Result == 6 and obj.MadeBy not in (0, os.getpid()),
              (obj.Result, obj.MadeBy))
        before = pool.info()
        check("(a worker stands, its copy with it)", before["Workers"] >= 1 and before["Copy"],
              (before["Workers"], before["Copy"]))

        click(ind)
        check("a click: the switch off", WORKERS.GetBool("Enabled", True) is False)
        check("the button unlit", not ind.isChecked())
        gone = until(lambda: empty(pool), 10)
        i = pool.info()
        check("the pool let its workers and its copy go", gone,
              (i["Workers"], i["Pids"], i["Copy"]))
        sb = pool.standby()
        check("no standby left", not sb.get("Pid"), sb)
        i = pool.info()
        started = i["Spawned"] + i["Adopted"]  # workers started, or taken standing
        refresh(doc, obj, 4)
        check("Refresh then recomputes here", not pool.recomputing()
              and obj.MadeBy == os.getpid() and obj.Result == 8, (obj.MadeBy, obj.Result))
        pump(1.0)
        i = pool.info()
        check("no worker started", i["Spawned"] + i["Adopted"] == started and i["Workers"] == 0,
              (started, i["Spawned"] + i["Adopted"], i["Workers"]))
        check("and no copy taken for one", not i["Copy"], i["Copy"])

        click(ind)
        check("a click again: on", WORKERS.GetBool("Enabled", False) is True and ind.isChecked())
        refresh(doc, obj, 5)
        settled(pool)
        check("the next Refresh goes to a worker again",
              obj.MadeBy not in (0, os.getpid()) and obj.Result == 10, (obj.MadeBy, obj.Result))

        WORKERS.SetBool("Enabled", False)
        pump(0.3)
        check("set off from Python: the button follows", not ind.isChecked())
        WORKERS.SetBool("Enabled", True)
        pump(0.3)
        check("set on from Python: the button follows", ind.isChecked())

        obj.Sleep = 2.0
        refresh(doc, obj, 6)
        busy = pool.recomputing()
        check("(a slow recompute with a worker)", busy, pool.recomputeInfo())
        click(ind)
        settled(pool)
        check("switched off during it: it is put in",
              obj.Result == 12 and obj.MadeBy not in (0, os.getpid()), (obj.Result, obj.MadeBy))
        gone = until(lambda: empty(pool), 10)
        i = pool.info()
        check("then the pool is empty", gone, (i["Workers"], i["Pids"], i["Copy"]))
        obj.Sleep = 0

        read = restarted_reads()
        check("off survives a restart (the same user.cfg read again)", read == "False", read)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemBool("Enabled")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
