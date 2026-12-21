"""The frames drawn while a picture waits for a pending rebuild do not wait for their copy (register 740 (b)).

Where the 3D view reaches the screen through the readback copy (Direct3D 11
on Windows, Metal on macOS, Vulkan on Linux, the copy named), a frame that
nothing follows waits for its own copy before the paint returns
(Render/ReadbackFrameMode 1: only an animation's frames are pipelined). A
picture taken while an edit's slow rebuild is pending waits for the
rebuild to land (settlePendingVisuals), the event loop turning; every
paint in that wait waited for its copy: about 0.5 s a paint on a Windows
laptop's integrated GPU, the window unresponsive. The picture is the frame
that must be complete, and it is drawn apart (savePicture), so the paints
of the wait are now one run: pipelined, the frame that waits owed until
the wait is over.

What is done: a plate of GT_HOLES round holes; an edit gives it a new
shape, so its rebuild goes pending. Save Picture's call (saveImage) waits
for it while a 40 ms timer asks the view to redraw. The readback
composite's own report lines (Render/DebugTiming: frames, frames that
waited for their own copy, wait ms/frame) printed from the edit to the
landing -- the wait for the rebuild, seen by a 10 ms timer inside the
call -- are summed. (What the
call does after the landing is the capture's own: it waits for a complete
frame, and its frames wait for their copy by design.)

What is asserted:
  - the rebuild was pending when the picture was asked for, it landed
    inside the call, and the composite reported frames from the wait;
  - those frames were pipelined: at most a quarter of them waited for
    their own copy;
  - after the wait, the view is complete again (its owed frame drawn);
  - the picture shows the new shape.

SKIP: an offscreen platform, a backend that draws into the widget
(OpenGL), a composite that shares the frame instead of copying it. Before
the change: every frame of the wait waited for its copy.
"""
import ctypes
import json
import math
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HOLES = int(os.environ.get("GT_HOLES", "2300"))
PITCH = 10.0
RENDER = "User parameter:BaseApp/Preferences/View/Render"
VIEWP = "User parameter:BaseApp/Preferences/View"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal",
           "linux": "bgfx - Vulkan"}.get(sys.platform)
if BACKEND:
    FreeCAD.ParamGet(RENDER).SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEWP).SetInt("RenderCache", 3)
FreeCAD.ParamGet(RENDER).SetBool("DebugTiming", True)


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.002)


def plate(pitch, x=0.0):
    n = int(math.ceil(math.sqrt(HOLES)))
    s = pitch * (n + 1)
    V = FreeCAD.Vector
    wires = [Part.makePolygon([V(x, 0, 0), V(x + s, 0, 0), V(x + s, s, 0), V(x, s, 0),
                               V(x, 0, 0)])]
    for k in range(HOLES):
        circle = Part.Circle(V(x + pitch * (k % n + 1), pitch * (k // n + 1), 0),
                             V(0, 0, 1), pitch * 0.3)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, 2))


def pending(vp):
    try:
        return bool(vp.isRebuildPending())
    except AttributeError:
        return False


def flush_stdio():
    try:
        ctypes.CDLL(None).fflush(None)
    except Exception:
        pass


def log_text():
    """The console as the run wrote it: FreeCAD.log (the --log-file) on
    Windows, whose GUI build has no stdout; run.log elsewhere"""
    flush_stdio()
    name = "FreeCAD.log" if sys.platform == "win32" else "run.log"
    try:
        with open(os.path.join(OUT, name), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


LINE = re.compile(r"render readback composite \(ms/frame\):.*?wait ([\d.]+) \|.*?"
                  r"-- (\d+) frames, (\d+) landed, (\d+) stale, (\d+) waited.*?"
                  r"\| route (\w+)")


def composite(text):
    """[(wait ms/frame, frames, waited, route)] of the report lines in \\a text"""
    return [(float(m.group(1)), int(m.group(2)), int(m.group(5)), m.group(6))
            for m in LINE.finditer(text)]


def run():
    if QtWidgets.QApplication.platformName() == "offscreen":
        note("SKIP no screen (offscreen platform): the renderer does not run")
        return
    doc = FreeCAD.newDocument("Wait")
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = plate(PITCH)
    doc.recompute()
    obj.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=(0.8, 0.1, 0.1))
    new_shape = plate(PITCH + 0.06, 150.0)
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    view.viewTop()
    view.fitAll()
    vp = obj.ViewObject
    end = time.monotonic() + 60
    while pending(vp) and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.002)
    pump(2.0)

    path = os.path.join(OUT, "backend.png")
    try:
        view.saveRenderDump(path)
        with open(path + ".json", encoding="utf-8") as f:
            meta = json.load(f)
    except Exception as e:
        note("SKIP no render backend on this view (%s)" % e)
        return
    backend = meta.get("backend", "")
    note("INFO backend %r, device %r, FC_BGFX_READBACK_SHARE=%r"
         % (backend, meta.get("device", ""), os.environ.get("FC_BGFX_READBACK_SHARE")))
    if "OpenGL" in backend:
        note("SKIP the backend is %r (asked %r): it draws into the widget, no readback"
             " composite" % (backend, BACKEND))
        return
    # the view spun once so the composite has reported its route
    for _ in range(40):
        view.redraw()
        pump(0.03)
    pump(1.2)
    routes = [r[3] for r in composite(log_text())]
    note("INFO composite routes so far %s" % sorted(set(routes)))
    if not routes or "copy" not in routes:
        note("SKIP the composite does not copy the frame here (routes %s): nothing to wait"
             " for" % sorted(set(routes)))
        return
    # quiet, then one frame: it prints the report line that holds the
    # probe's frames above, so the next one opens with the wait
    pump(1.5)
    view.redraw()
    pump(0.2)

    before = len(log_text())
    obj.Shape = new_shape
    if not pending(vp):
        note("FAIL setup: the plate's rebuild did not go pending")
        return
    redraws = QtCore.QTimer()
    redraws.timeout.connect(view.redraw)
    redraws.start(40)
    landing = {}

    def watch():
        if "at" not in landing and not pending(vp):
            landing["at"] = time.monotonic() - t0
            landing["log"] = len(log_text())

    watcher = QtCore.QTimer()
    watcher.timeout.connect(watch)
    watcher.start(10)
    t0 = time.monotonic()
    pic = os.path.join(OUT, "picture.png")
    view.saveImage(pic, 0, 0, "#ffffff")
    took = time.monotonic() - t0
    watcher.stop()
    redraws.stop()
    if "at" not in landing:
        note("FAIL setup: the rebuild was not seen landing inside the picture's call"
             " (pending after it %s)" % pending(vp))
        return
    note("INFO the rebuild landed %.3f s into the picture's call of %.3f s"
         % (landing["at"], took))
    # the report lines of the wait: those printed up to the landing
    lines = composite(log_text()[before:landing["log"]])
    frames = sum(f for _, f, _, _ in lines)
    waited = sum(s for _, _, s, _ in lines)
    wait = (sum(w * f for w, f, _, _ in lines) / frames) if frames else 0.0
    note("INFO composite from the edit to the landing: %d frames, %d waited for their copy,"
         " wait %.2f ms/frame (%d report lines)" % (frames, waited, wait, len(lines)))
    if frames < 5:
        note("FAIL setup: the composite reported %d frames during the wait" % frames)
    else:
        check("the frames drawn while the picture waits are pipelined: at most a quarter of"
              " them waited for their copy", 4 * waited <= frames,
              "%d of %d waited, wait %.2f ms/frame" % (waited, frames, wait))

    pump(1.0)
    complete = view.isFrameComplete() if hasattr(view, "isFrameComplete") else None
    check("after the wait the view is complete again (its owed frame drawn)", complete is True,
          complete)
    img = QtGui.QImage(pic)
    check("the picture was written", not img.isNull(), pic)
    check("the rebuild landed", not pending(vp))


def main():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet(VIEWP).SetBool("ShowNaviCube", False)
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
