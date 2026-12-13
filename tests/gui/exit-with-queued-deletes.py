r"""A process ended while widgets wait to be deleted ends with its own code
(register 455).

Found in GuiTdPageTextSnapped's runs that ran past their time: the guard
ends such a run with os._exit(3), right after the test closed its document.
The page's window, its MDIViewPage and QMdiSubWindow, had been handed to
deleteLater and were still waiting. On Windows os._exit is ExitProcess: the
other threads are ended, then every DLL is told the process is going,
newest first. shiboken6 went before Qt6Core, its table of Python wrappers
with it, and Qt6Core's own cleanup of the main thread then delivered the
waiting deletes: the page's view released a Python connection into the
table that was gone (Shiboken::BindingManager::hasWrapper), or, with no
wrapper held, the window's platform half was destroyed after the platform
plugin had gone (Qt6Gui, QWindowPrivate::destroy). Either was an access
violation in an event's delivery, and the run ended 0xC0000005 with a crash
log instead of its own code. A script's os._exit in the console with a page
open did the same.

Each leg starts the program once more, on a made home of its own, with a
script that shows a TechDraw page, closes its document and pumps events:
  - a Python wrapper of the page's view held, then os._exit(3) with the
    deletes still waiting (the wrapper still valid says they wait): the
    program ends with 3, says nothing of a crash log, and leaves none;
  - the same with no wrapper held.
    In either, shiboken6, told before FreeCADGui, may fault in its own
    teardown (its table of wrappers destroying the ones left): the process
    still ends with 3, the fault one line of teardown-faults.log naming
    shiboken6 and the code asked; with no fault, no line;
  - a normal close: back to the event loop after the document is closed,
    the deletes run there (the wrapper no longer valid), then the main
    window is closed: the program ends with 0, no document open at its
    quit, no crash log, no teardown-faults.log line, and none of the
    "destroyed before end of thread" lines an ended process prints.
On Linux os._exit leaves the process at once, with nothing delivered: the
legs hold there as well.
"""
import glob
import json
import os
import shutil
import subprocess
import time
import traceback

import FreeCAD
import FreeCADGui
from freecad import hiddenprocess
from PySide import QtCore

OUT = os.environ.get("GT_OUT", ".")
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NAME = FreeCAD.ConfigGet("ExeName")
MOST = 180


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


# What each start runs: a page shown, its document closed, events pumped,
# then the end its leg asks for.
CHILD = r'''
import glob, json, os, time, traceback
import FreeCAD, FreeCADGui
from PySide import QtCore, QtWidgets
import shiboken6

MODE = os.environ["XQ_MODE"]
REPORT = os.environ["XQ_REPORT"]
R = {"mode": MODE}
held = []


def write():
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(R, f)


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def at_quit():
    R["documents_at_quit"] = sorted(FreeCAD.listDocuments().keys())
    write()


def after_loop():
    R["deleted_after_loop"] = not shiboken6.isValid(held[0]) if held else None
    write()
    FreeCADGui.getMainWindow().close()


def run():
    try:
        doc = FreeCAD.newDocument("Queued")
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        found = sorted(glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                              "Templates", "**", "*A4*Landscape*blank*.svg"),
                                 recursive=True))
        if found:
            tmpl.Template = found[0]
        page.Template = tmpl
        box = doc.addObject("Part::Box", "Box")
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = FreeCAD.Vector(0, 0, 1)
        ann = doc.addObject("TechDraw::DrawViewAnnotation", "Ann")
        page.addView(ann)
        ann.Text = ["ABC 123"]
        doc.recompute()
        pump(2)
        page.ViewObject.doubleClicked()
        pump(3)
        views = [v for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView)
                 if v.metaObject().className() == "TechDrawGui::QGVPage"]
        R["page_shown"] = bool(views)
        if MODE != "bare":
            held.extend(views)
        del views
        FreeCAD.closeDocument(doc.Name)
        pump(1)
        R["waiting_at_exit"] = shiboken6.isValid(held[0]) if held else None
        if MODE == "quit":
            QtWidgets.QApplication.instance().aboutToQuit.connect(at_quit)
            QtCore.QTimer.singleShot(1000, after_loop)
            write()
            return
    except Exception:
        R["error"] = traceback.format_exc()[-800:]
    write()
    os._exit(3)


QtCore.QTimer.singleShot(2000, run)
'''


def program():
    for name in (NAME, "FreeCAD"):
        for ext in ("", ".exe"):
            path = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
            if os.path.isfile(path):
                return path
    return None


def start(mode):
    work = os.path.join(OUT, "child-" + mode)
    home = os.path.join(OUT, "home-" + mode)
    for folder in (work, home):
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
    script = os.path.join(work, "child.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(CHILD)
    env = dict(os.environ)
    for key in ("FREECAD_USER_DATA", "FREECAD_USER_TEMP"):
        env.pop(key, None)
    env["FREECAD_USER_HOME"] = home
    env["XQ_MODE"] = mode
    env["XQ_REPORT"] = os.path.join(work, "report.json")
    began = time.monotonic()
    proc = hiddenprocess.Popen([program(), script], env=env, cwd=work,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        out = proc.communicate(timeout=MOST)[0] or b""
        timed_out = False
    except subprocess.TimeoutExpired:
        proc.kill()
        out = proc.communicate(timeout=30)[0] or b""
        timed_out = True
    with open(os.path.join(work, "child.log"), "wb") as f:
        f.write(out)
    text = out.decode(errors="replace")
    try:
        with open(env["XQ_REPORT"], encoding="utf-8") as f:
            report = json.load(f)
    except (OSError, ValueError):
        report = {}
    crash = sorted(os.path.relpath(p, OUT) for folder in (work, home)
                   for p in glob.glob(os.path.join(folder, "**", "crash-*.log"), recursive=True))
    teardown = []
    for folder in (work, home):
        for p in glob.glob(os.path.join(folder, "**", "teardown-faults.log"), recursive=True):
            with open(p, encoding="utf-8", errors="replace") as f:
                teardown += [ln.strip() for ln in f if ln.strip()]
    code = proc.returncode
    if code is not None and code < 0:
        code &= 0xFFFFFFFF
    note("INFO %s: exit %s after %.1f s%s, report %s" % (
        mode, code, time.monotonic() - began, " (killed)" if timed_out else "",
        json.dumps(report)[:600]))
    return code, report, crash, text, timed_out, teardown


def ended(mode, label, want, waiting):
    code, report, crash, text, timed_out, teardown = start(mode)
    check("%s: the page was shown" % label, report.get("page_shown") is True,
          report.get("error", report))
    if waiting is not None:
        check("%s: the page's view still waited for its delete after the pump" % label,
              report.get("waiting_at_exit") is waiting, report)
    check("%s: the program ended with its own code, %d" % (label, want),
          not timed_out and code == want,
          "exit %s%s" % (hex(code) if isinstance(code, int) else code,
                         ", killed at %d s" % MOST if timed_out else ""))
    check("%s: no crash log left" % label, not crash, crash)
    said = [ln for ln in text.splitlines() if "crash log" in ln.lower() or "FATAL" in ln]
    check("%s: nothing said of a crash" % label, not said, said[:4])
    if want == 0:
        check("%s: no teardown-faults.log line" % label, not teardown, teardown)
    else:
        # shiboken6's own teardown may fault, or not: a fault is one line,
        # naming it and the code asked; none, no line
        note("INFO %s: %s" % (label, "a teardown fault recorded: %s" % teardown
                               if teardown else "no teardown fault"))
        check("%s: a teardown fault is one line, naming shiboken6 and the code asked, %d"
              % (label, want),
              len(teardown) <= 1 and all("shiboken6" in ln and ln.endswith(
                  "exit code asked %d" % want) for ln in teardown), teardown)
    return report, text


def run():
    ended("wrapper", "os._exit with the page's deletes waiting, a wrapper held", 3, True)
    ended("bare", "os._exit with the page's deletes waiting, no wrapper held", 3, None)
    report, text = ended("quit", "a normal close", 0, True)
    check("a normal close: the page's deletes ran in the event loop",
          report.get("deleted_after_loop") is True, report)
    check("a normal close: no document open at its quit",
          report.get("documents_at_quit") == [], report)
    ended_lines = [ln for ln in text.splitlines() if "destroyed before end of thread" in ln]
    check("a normal close: no 'destroyed before end of thread' line", not ended_lines,
          ended_lines[:3])


def after():
    try:
        run()
    except Exception:
        note("FAIL the test did not finish | " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1000, after)
