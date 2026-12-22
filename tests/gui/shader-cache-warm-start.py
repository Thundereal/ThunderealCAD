"""A second start does not compile the shaders the first one did (register 847).

The first selection of a start draws the selection highlight with shaders
and pipelines the graphics driver compiles on first use: 0.4-0.6 s in one
paint, the window held, on an RTX 3060 under Vulkan with the driver's own
cache cold. The render engine hands what the driver compiled to its cache
callback (bgfx's cacheWrite) to keep, and asks for it back on the next start
(cacheReadSize/cacheRead); the callback kept nothing, so a driver without a
disk cache of its own -- or with it cold -- compiled again every start.

What is done: the program is started twice, one after the other, on the
same made home (FREECAD_USER_HOME) and with the drivers' own shader caches
switched off (__GL_SHADER_DISK_CACHE=0 for NVIDIA, MESA_SHADER_CACHE_DISABLE
for Mesa), so that only the program's cache can carry anything over. Each
start makes a box, settles, selects it once, and reports that selection's
longest paint and the event loop's longest gap, and its user cache folder.
SC_RENDERER, when set, names the renderer type the two starts use (the
made home they share has no preferences of the test's own), e.g.
"bgfx - OpenGL".

What is asserted:
  - after the first start, the shader cache folder holds entries;
  - the second start's first selection paint is fast: at most a quarter of
    the first start's and under 150 ms.
Where the first start's selection is fast already (under 150 ms: a
software renderer, or a driver that compiles fast), there is nothing to
carry over, and the row says SKIP for the second claim.
On a backend that never calls the cache (bgfx's Direct3D 11, the default on
Windows, and Metal) the folder stays empty by design, and the row says SKIP
for both. That is decided by the backend that drew, not by the speed or by
the empty folder: no entries on OpenGL or Vulkan is a failure (register 866).

Run through scripts/gui-test.sh (isolated configuration, external timeout);
on the GPU desk (--vdesk) for a real driver. Before the change: no entries,
and the second start as slow as the first.
"""
import json
import os
import shutil
import subprocess
import time
import traceback

import FreeCAD
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NAME = FreeCAD.ConfigGet("ExeName") or "FreeCAD"
SLOW = 0.150
# The renderer types whose bgfx backend has no cacheRead()/cacheWrite() call
NO_CACHE = ("bgfx - Direct3D11", "bgfx - Metal")

CHILD = r'''
import json, os, time, traceback
import FreeCAD, FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6 import QtOpenGLWidgets
REPORT = os.environ["SC_REPORT"]


def pump(s):
    end = time.monotonic() + s
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.002)


class Paints(QtCore.QObject):
    def __init__(self):
        super().__init__()
        self.start = None
        self.longest = 0.0

    def eventFilter(self, o, e):
        if e.type() == QtCore.QEvent.Paint:
            self.start = time.monotonic()
            QtCore.QTimer.singleShot(0, self.done)
        return False

    def done(self):
        if self.start is not None:
            self.longest = max(self.longest, time.monotonic() - self.start)
            self.start = None


def run():
    out = {}
    if os.environ.get("SC_RENDERER"):
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString(
            "Type", os.environ["SC_RENDERER"])
    view_params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    view_params.SetBool("ShowNaviCube", False)
    view_params.SetBool("UseNavigationAnimations", False)
    doc = FreeCAD.newDocument("Warm")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    view.viewIsometric()
    view.fitAll()
    try:
        view.waitFrameComplete(20000)
    except Exception:
        pass
    pump(2.0)
    widgets = [w for w in FreeCADGui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget)
               if w.isVisible()]
    w = max(widgets, key=lambda x: x.width() * x.height())
    paints = Paints()
    w.installEventFilter(paints)
    ticks = []
    timer = QtCore.QTimer()
    timer.setTimerType(QtCore.Qt.PreciseTimer)
    timer.timeout.connect(lambda: ticks.append(time.monotonic()))
    ticks.append(time.monotonic())
    timer.start(2)
    FreeCADGui.Selection.addSelection(doc.Name, "Box")
    pump(1.5)
    timer.stop()
    w.removeEventFilter(paints)
    out["paint"] = paints.longest
    out["gap"] = max(b - a for a, b in zip(ticks, ticks[1:]))
    out["cache"] = FreeCAD.getUserCachePath()
    out["renderer"] = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").GetString(
        "Type", "Default")
    # The backend that drew, not the preference, which is unset by default;
    # after the measuring, which it must not disturb
    try:
        dump = os.path.join(os.path.dirname(REPORT), "backend.png")
        view.saveRenderDump(dump)
        with open(dump + ".json", encoding="utf-8") as f:
            out["backend"] = json.load(f).get("backend", "")
    except Exception as e:
        out["backend"] = "unknown: %s" % e
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)
    return out


def main():
    try:
        out = run()
    except Exception:
        out = {"error": traceback.format_exc()}
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(out, f)
    QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
'''


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def program():
    for name in (NAME, "FreeCAD"):
        for ext in ("", ".exe"):
            path = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
            if os.path.isfile(path):
                return path
    return None


def entries(cache):
    folder = os.path.join(cache, "shader-cache")
    if not os.path.isdir(folder):
        return 0
    return sum(1 for n in os.listdir(folder) if n.endswith(".bin"))


def start(label, made):
    from freecad import hiddenprocess
    work = os.path.join(OUT, "start-" + label)
    os.makedirs(work, exist_ok=True)
    script = os.path.join(work, "child.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(CHILD)
    env = dict(os.environ)
    for key in ("FREECAD_USER_DATA", "FREECAD_USER_TEMP"):
        env.pop(key, None)
    env["FREECAD_USER_HOME"] = made
    env["__GL_SHADER_DISK_CACHE"] = "0"
    env["MESA_SHADER_CACHE_DISABLE"] = "true"
    env["SC_REPORT"] = os.path.join(work, "report.json")
    proc = hiddenprocess.Popen([program(), script], env=env, cwd=work,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        log = proc.communicate(timeout=240)[0] or b""
    except subprocess.TimeoutExpired:
        proc.kill()
        log = proc.communicate()[0] or b""
    with open(os.path.join(work, "child.log"), "wb") as f:
        f.write(log)
    try:
        with open(env["SC_REPORT"], encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        return {"error": "no report (rc %s): %s" % (proc.returncode, e)}


def run():
    if not program():
        check("the program is found", False, FreeCAD.getHomePath())
        return
    made = os.path.join(OUT, "made")
    shutil.rmtree(made, ignore_errors=True)
    os.makedirs(made)
    first = start("first", made)
    if "error" in first:
        check("the first start reports", False, first["error"][-400:])
        return
    stored = entries(first["cache"])
    backend = first.get("backend", "")
    note("INFO the first start (renderer %s, backend %s): the selection's longest paint %.3f s,"
         " the event loop's longest gap %.3f s; %d shader cache entries in %s"
         % (first.get("renderer"), backend, first["paint"], first["gap"], stored, first["cache"]))
    if stored == 0 and backend in NO_CACHE:
        note("SKIP the shader cache carries the first start's shaders over: the backend is %r,"
             " which never calls the cache" % backend)
        return
    check("after the first start the shader cache folder holds entries", stored > 0,
          "%d entries, backend %r" % (stored, backend))
    second = start("second", made)
    if "error" in second:
        check("the second start reports", False, second["error"][-400:])
        return
    note("INFO the second start: the selection's longest paint %.3f s, the event loop's"
         " longest gap %.3f s" % (second["paint"], second["gap"]))
    if first["paint"] < SLOW:
        note("SKIP the second start's first selection is fast: the first start's was %.3f s"
             " already, nothing to carry over here" % first["paint"])
        return
    check("the second start's first selection paint is fast (at most a quarter of the first"
          " start's, under %d ms)" % (SLOW * 1e3),
          second["paint"] <= min(first["paint"] / 4, SLOW),
          "%.3f s against %.3f s" % (second["paint"], first["paint"]))


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
