r"""exit() called inside the event loop ends the program at once (register 1182).

The X library calls exit() when the display goes away: a session that is closed
under the program, a lost "ssh -X", WSL's own display restarted. All of the
program's teardown then ran inside an event, the documents and their views open:
it waited for ever for the graphics driver's lock, with the display gone, or it
crashed in one of the tables destroyed on the way.

Each leg starts the program once more, on a made home of its own:
  - asked: exit(7) is called from a timer's slot, right after a change;
  - display: the program is on a display of its own, which is ended right after a
    change;
  - idle, busy: the same with worker processes, waiting for work, or in the middle
    of a recompute of two minutes;
  - quit: the documents are closed, then the main window.
The first two have two documents open: "Fresh", never saved, a spreadsheet its
only view, and "Saved", changed since. The program is then started again.
Claims: the program ends by itself, in time; with its code (7; 1, the X
library's; 0); it leaves no crash log and says nothing of a crash; its lock file,
by which the next start finds a session that did not end well, is left, and not
by "quit"; the next start offers both documents, and both come back with their
last change; no worker process is left ten seconds after.
"""

import glob
import json
import os
import shutil
import signal
import socket
import subprocess
import time
import traceback

import FreeCAD
import FreeCADGui
from freecad import hiddenprocess
from PySide import QtCore

OUT = os.environ.get("GT_OUT", ".")
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ONLY = [p for p in os.environ.get("GT_ONLY", "").split(",") if p]
MOST = 60


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


CHILD = r"""
import ctypes, json, os
import FreeCAD, FreeCADGui
from PySide import QtCore, QtWidgets

MODE = os.environ["XL_MODE"]


def say(**what):
    with open(os.environ["XL_SAID"] + ".part", "w") as f:
        json.dump(what, f)
    os.replace(os.environ["XL_SAID"] + ".part", os.environ["XL_SAID"])


def later(ms, what):
    QtCore.QTimer.singleShot(ms, what)


def change(name, value):
    doc = FreeCAD.getDocument(name)
    doc.openTransaction("Change")
    doc.Box.Length = value
    doc.commitTransaction()


def begin():
    for name in ("Fresh", "Saved"):
        doc = FreeCAD.newDocument(name)
        doc.UndoMode = 1
        doc.openTransaction("Make")
        doc.addObject("Part::Box", "Box")
        doc.addObject("Spreadsheet::Sheet", "Sheet").set("A1", name)
        doc.commitTransaction()
        doc.recompute()
        FreeCADGui.SendMsgToActiveView("ViewFit")
    doc.saveAs(os.path.join(os.getcwd(), "Saved.FCStd"))
    FreeCADGui.Selection.addSelection("Saved", "Box", "Face1")
    # as a workbench does: the program keeps the wrappers of what is asked for
    window = FreeCADGui.getMainWindow()
    window.findChildren(QtWidgets.QDockWidget)
    FreeCADGui.ActiveDocument.ActiveView.graphicsView()
    later(1000, workers if MODE in ("idle", "busy") else a_sheet_alone)


def a_sheet_alone():
    fresh = FreeCADGui.getDocument("Fresh")
    fresh.Document.Sheet.ViewObject.doubleClicked()
    area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
    for each in area.subWindowList():
        if each.windowTitle().startswith("Fresh :"):
            each.close()
    change("Fresh", 21)
    change("Saved", 22)
    later(1500, end)


def workers():
    import TestWorkerPool
    doc = FreeCAD.getDocument("Saved")
    made = doc.addObject("App::FeaturePython", "Made")
    TestWorkerPool._Counted(made)
    made.Input = 2
    FreeCADGui.runCommand("Std_Refresh")
    later(500, made_once)


def made_once():
    doc = FreeCAD.getDocument("Saved")
    pool = FreeCAD.workerPool(doc)
    if pool.recomputing() or not doc.Made.MadeBy:
        later(200, made_once)
        return
    if MODE == "busy":
        doc.Made.Sleep = 120
        FreeCADGui.runCommand("Std_Refresh")
    later(3000, lambda: say(by=doc.Made.MadeBy, pids=pool.info()["Pids"],
                            busy=bool(pool.recomputing())))


def end():
    if MODE == "quit":
        say(shown=True)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        FreeCADGui.getMainWindow().close()
        return
    titles = [w.windowTitle() for w in
              FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea).subWindowList()]
    # more than is written by the time the last one is made
    for i in range(40):
        change("Saved", 100 + i)
    change("Fresh", 31)
    change("Saved", 32)
    say(views=titles)
    if MODE == "asked":
        ctypes.CDLL(None).exit(7)


later(1500, begin)
"""

# The next start: the recovery dialog's rows, all of them taken
AGAIN = r"""
import json, os
import FreeCAD, FreeCADGui
from PySide import QtCore, QtWidgets

R = {"offered": None, "found": {}}
tries = [0]


def dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.isVisible() and w.metaObject().className() == "Gui::Dialog::DocumentRecovery":
            return w


def poll():
    tries[0] += 1
    dlg = dialog()
    if dlg is None:
        QtCore.QTimer.singleShot(200, poll if tries[0] < 60 else done)
        return
    tree = dlg.findChild(QtWidgets.QTreeWidget)
    items = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    R["offered"] = sorted(i.text(0) for i in items)
    R["ticked"] = sorted(i.text(0) for i in items if i.checkState(0) == QtCore.Qt.Checked)
    dlg.accept()
    R["status"] = [i.text(1) for i in items]
    if dlg.isVisible():
        dlg.accept()
    QtCore.QTimer.singleShot(1000, done)


def in_time():
    R["late"] = True
    done()


QtCore.QTimer.singleShot(45000, in_time)


def done():
    for doc in FreeCAD.listDocuments().values():
        box, sheet = doc.getObject("Box"), doc.getObject("Sheet")
        R["found"][doc.Label] = [box and box.Length.Value, sheet and sheet.getContents("A1")]
    with open(os.environ["XL_SAID"], "w") as f:
        json.dump(R, f)
    os._exit(0)


QtCore.QTimer.singleShot(1500, poll)
"""


def answers(number):
    """Whether an X server listens there, on the abstract socket or in /tmp"""
    for path in ("\0/tmp/.X11-unix/X%d", "/tmp/.X11-unix/X%d"):
        with socket.socket(socket.AF_UNIX) as s:
            try:
                s.connect(path % number)
                return True
            except OSError:
                pass
    return False


def a_display():
    """An X server of the leg's own, and its number. Tried one by one, as
    xvfb-run does: where /tmp/.X11-unix is root's, WSL, -displayfd never ends"""
    for number in range(200 + os.getpid() % 300, 600):
        if answers(number) or os.path.exists("/tmp/.X%d-lock" % number):
            continue
        server = hiddenprocess.Popen(
            ["Xvfb", ":%d" % number, "-screen", "0", "1280x1024x24", "-nolisten", "tcp"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(100):
            if server.poll() is not None or answers(number):
                break
            time.sleep(0.1)
        if server.poll() is None and answers(number):
            return server, ":%d" % number
        server.kill()
        server.wait(30)
    raise RuntimeError("no X server started")


def environment(home, **more):
    env = dict(os.environ)
    for key in ("FREECAD_USER_DATA", "FREECAD_USER_TEMP"):
        env.pop(key, None)
    env.update(FREECAD_USER_HOME=home, **more)
    return env


def launch(code, name, work, env):
    script = os.path.join(work, name + ".py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(code)
    program = os.path.join(FreeCAD.getHomePath(), "bin", "FreeCAD")
    with open(os.path.join(work, name + ".log"), "wb") as f:
        return hiddenprocess.Popen(
            [program, script], env=env, cwd=work, stdout=f, stderr=subprocess.STDOUT
        )


def ended(proc, till):
    """Whether it ended by itself by then; it is ended if not"""
    try:
        proc.wait(max(1, till - time.monotonic()))
        return True
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(30)
        return False


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def lives(pid):
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


def children(pid):
    """The processes started by it: a worker waiting for its first job is one"""
    out = []
    for each in os.listdir("/proc"):
        if each.isdigit():
            try:
                with open("/proc/%s/stat" % each) as f:
                    if int(f.read().rsplit(")", 1)[1].split()[1]) == pid:
                        out.append(int(each))
            except OSError:
                pass
    return out


def leg(mode, want):
    work = os.path.join(OUT, "child-" + mode)
    home = os.path.join(OUT, "home-" + mode)
    for folder in (work, home):
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
    said = os.path.join(work, "said.json")
    env = environment(home, XL_MODE=mode, XL_SAID=said)
    server, started = None, []
    if mode in ("display", "idle", "busy"):
        server, env["DISPLAY"] = a_display()
    till = time.monotonic() + MOST
    try:
        proc = launch(CHILD, "child", work, env)
        if server:
            while time.monotonic() < till and not os.path.exists(said) and proc.poll() is None:
                time.sleep(0.02)
            started = children(proc.pid)
            server.terminate()
            server.wait(30)
        began = time.monotonic()
        by_itself = ended(proc, till)
    finally:
        if server and server.poll() is None:
            server.kill()
    took = time.monotonic() - began
    what = read(said)
    note("INFO %s: exit %s, waited %.1f s; it said %s" % (mode, proc.returncode, took, what))
    check(mode + ": it came to its end", bool(what), what)
    check(mode + ": the program ends by itself", by_itself, "" if by_itself else MOST)
    check(mode + ": with its code, %d" % want, proc.returncode == want, proc.returncode)
    with open(os.path.join(work, "child.log"), encoding="utf-8", errors="replace") as f:
        text = f.read()
    logs = [
        os.path.basename(p)
        for folder in (work, home)
        for p in glob.glob(os.path.join(folder, "**", "crash-*.log"), recursive=True)
    ]
    check(mode + ": it leaves no crash log", not logs, logs)
    told = [ln for ln in text.splitlines() if "crash log" in ln or "FATAL " in ln]
    check(mode + ": it says nothing of a crash", not told, told[:3])
    known = {"child.py", "child.log", "said.json", "Saved.FCStd"}
    others = [
        n for n in os.listdir(work) if n not in known and not n.startswith((".~Saved", "__pycache"))
    ]
    check(mode + ": it leaves no other file in its folder", not others, others)
    locks = [
        os.path.basename(p)
        for p in glob.glob(os.path.join(home, "**", "*_%d.lock" % proc.pid), recursive=True)
    ]
    left = mode != "quit"
    check(mode + ": its lock file is " + ("left" if left else "gone"), bool(locks) == left, locks)

    if mode in ("idle", "busy"):
        check(mode + ": a worker made the object", what.get("by") in started, (what, started))
        check(mode + ": a recompute runs or not", what.get("busy") is (mode == "busy"), what)
        till = began + took + 10
        while time.monotonic() < till and any(map(lives, started)):
            time.sleep(0.2)
        still = [p for p in started if lives(p)]
        note(
            "INFO %s: %d processes, %.1f s" % (mode, len(started), time.monotonic() - began - took)
        )
        check(mode + ": no worker process is left after ten seconds", not still, still)
        for pid in still:
            os.kill(pid, signal.SIGKILL)

    if mode in ("asked", "display"):
        back = os.path.join(work, "again.json")
        proc = launch(AGAIN, "again", work, environment(home, XL_SAID=back))
        check(mode + ": the next start goes on", ended(proc, time.monotonic() + MOST))
        found = read(back)
        note("INFO %s: the next start: %s" % (mode, found))
        offered = found.get("offered") or []
        check(
            mode + ": it offers both documents, ticked",
            len(offered) == 2 and found.get("ticked") == offered,
            (offered, found.get("ticked")),
        )
        docs = found.get("found", {})
        for name, length in (("Fresh", 31), ("Saved", 32)):
            check(
                "%s: %s comes back with its last change" % (mode, name),
                docs.get(name) == [length, name],
                docs.get(name),
            )


def run():
    try:
        for mode, want in (("asked", 7), ("display", 1), ("idle", 1), ("busy", 1), ("quit", 0)):
            if not ONLY or mode in ONLY:
                leg(mode, want)
    except Exception:
        note("FAIL the test did not finish | " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1000, run)
