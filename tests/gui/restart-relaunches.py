"""Std_Restart closes the program and starts it again (register 547).

The restart is the program starting itself at its end (Application::checkRestart): a
detached QProcess since register 547, which gives a child its own pipes and nothing
else -- the one launch a user meets that no other row covers.

A test cannot watch its own restart: the program it runs in ends by design. So this
one starts a second program, in a home of its own, and watches that: the second runs
this same script, which there asks for Std_Restart; the program started again runs it
a third time and writes a file saying which process it is, then quits. Which run is
which goes in the environment, which a child inherits: GT_RESTART_STAGE, 1 for the
second program, set to 2 by it before it restarts.

Claims:
  1. the second program ended (the restart closes it);
  2. a program started again wrote the file -- a process other than the second.
"""
import os
import subprocess
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from freecad import hiddenprocess

STAGE = os.environ.get("GT_RESTART_STAGE", "")
MARK = os.environ.get("GT_RESTART_MARK", "")


def stage_one():
    """The second program: restart, saying the next run is the third"""
    os.environ["GT_RESTART_STAGE"] = "2"
    FreeCADGui.runCommand("Std_Restart")


def stage_two():
    """The program started again: say so, and quit"""
    with open(MARK, "w") as f:
        f.write("%d\n" % os.getpid())
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


if STAGE == "1":
    QtCore.QTimer.singleShot(3000, stage_one)
elif STAGE == "2":
    QtCore.QTimer.singleShot(1000, stage_two)
else:
    OUT = os.environ["GT_OUT"]
    RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
    state = {"done": False}

    def note(msg):
        with open(RESULT, "a") as f:
            f.write(str(msg) + "\n")
            f.flush()

    def check(name, cond, detail=""):
        note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
        return cond

    def settle(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QtWidgets.QApplication.processEvents()
            time.sleep(0.05)

    def run():
        try:
            home = os.path.join(OUT, "second-home")
            os.makedirs(home, exist_ok=True)
            mark = os.path.join(OUT, "restarted.txt")
            # an earlier run in this folder left its mark: the wait below would end at
            # once, and its pid would stand in for this run's (752)
            if os.path.exists(mark):
                os.remove(mark)
                note("INFO an earlier run's mark removed")
            env = dict(os.environ)
            env.update(GT_RESTART_STAGE="1", GT_RESTART_MARK=mark, FREECAD_USER_HOME=home)
            exe = QtCore.QCoreApplication.applicationFilePath()
            # gui-test.cmd names the script; gui-test.sh runs it as it is
            script = os.environ.get("GT_SCRIPT") or os.path.abspath(__file__)
            second = hiddenprocess.Popen(
                [exe, "--user-cfg", os.path.join(home, "user.cfg"),
                 "--system-cfg", os.path.join(home, "system.cfg"), script],
                env=env, cwd=OUT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            note("INFO second program %d: %s" % (second.pid, exe))
            end = time.monotonic() + 180
            while time.monotonic() < end and not os.path.exists(mark):
                settle(0.5)
            settle(1.0)
            ended = second.poll() is not None
            check("1. the second program ended", ended,
                  "exit %s" % second.returncode if ended else "still running")
            pid = 0
            if os.path.exists(mark):
                with open(mark) as f:
                    pid = int(f.read().split()[0] or 0)
            check("2. a program started again wrote its file", pid > 0 and pid != second.pid,
                  "pid %d, the second's %d" % (pid, second.pid))
            if not ended:
                second.kill()
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
        finally:
            finish()

    def finish():
        if state["done"]:
            return
        state["done"] = True
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)

    QtCore.QTimer.singleShot(2000, run)
