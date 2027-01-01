# SPDX-License-Identifier: LGPL-2.1-or-later
"""A 3D view closed while something waits for its picture (register 1640).

What waits for a view's frame or picture runs the event loop meanwhile, and one of the
events may close the view: a script's timer, the user's click on the tab. The wait and its
caller went on with the view that was gone: an access fault and a crash log, or worse.

A second view of a document is closed by a timer in the first turn of each wait:
  - waitFrameComplete();
  - waitFrameComplete(settle=True), saveImage() and saveRenderDump() while an edit's new
    mesh is still being made, so that they wait for that first;
  - saveImage(), plain and on a transparent background (two frames);
  - saveRenderDump() of the backend's frame and of the window's;
  - getRenderStats();
  - cyclesRender(), and a video export of two frames, drawn and path traced.
With GT_BACKEND=none no render backend draws: waitFrameComplete(), which draws one frame
itself then.

Claims, for each: the view is gone when the call is over; the call raises an error that says
the view was closed; the program writes no crash log. What an export sets for its frames --
the exact detail, the renderer's clock -- is put back after the error too. And at the end: the first view can
still be waited for and saved.
"""
import glob
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
NO_BACKEND = os.environ.get("GT_BACKEND") == "none"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(
    sys.platform, "bgfx - Vulkan"
)
FreeCAD.ParamGet(VIEW + "/Render").SetString("Type", "" if NO_BACKEND else BACKEND)
# every edit's rebuild keeps the old picture until its mesh is made
FreeCAD.ParamGet(VIEW + "/Render").SetInt("PendingRebuildClaimMs", 0)
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)
FreeCAD.ParamGet(VIEW).SetBool("UseNavigationAnimations", False)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 5)


def crash_logs():
    return sorted(glob.glob(os.path.join(FreeCAD.getUserConfigDir(), "crash-*"))
                  + glob.glob(os.path.join(FreeCAD.getUserAppDataDir(), "crash-*")))


def plate(radius):
    """A plate of holes, whose mesh takes a while"""
    face = [Part.makePolygon([(0, 0, 0), (400, 0, 0), (400, 400, 0), (0, 400, 0), (0, 0, 0)])]
    for k in range(1500):
        circle = Part.Circle(FreeCAD.Vector(10 * (k % 39 + 1), 10 * (k // 39 + 1), 0),
                             FreeCAD.Vector(0, 0, 1), radius)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        face.append(hole)
    return Part.Face(face).extrude(FreeCAD.Vector(0, 0, 2))


def run():
    try:
        doc = FreeCAD.newDocument("ViewClosed")
        obj = doc.addObject("Part::Feature", "Plate")
        obj.Shape = plate(3.0)
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        first = gdoc.ActiveView
        first.viewIsometric()
        first.fitAll()
        settle(2.0)

        def views():
            return len(gdoc.mdiViewsOfType("Gui::View3DInventor"))

        # made before the calls: each a new shape, so that no mesh of it is there
        shapes = [plate(3.0 + 0.05 * (k + 1)) for k in range(3)]

        def path(name):
            return os.path.join(OUT, name + ".png")

        def closed(what, call, edit=False):
            """a second view, closed in the first turn of `call`'s wait"""
            FreeCADGui.runCommand("Std_ViewCreate")
            settle(1.5)
            second = gdoc.ActiveView
            if not check("setup: a second view is there (%s)" % what, views() == 2, views()):
                return
            left = []

            def close():
                w = second.graphicsView()
                while w and w.metaObject().className() != "Gui::View3DInventor":
                    w = w.parentWidget()
                w.close()
                left.append(views())

            logs = crash_logs()
            if edit:
                obj.Shape = shapes.pop()
                doc.recompute()
                check("setup: the edit's mesh is still being made (%s)" % what,
                      obj.ViewObject.isRebuildPending())
            QtCore.QTimer.singleShot(0, close)
            try:
                said = "returned %r" % (call(second),)
                raised = False
            except Exception as e:
                said = "%s: %s" % (type(e).__name__, e)
                raised = "view was closed" in str(e)
            gone = views() == 1 and bool(left)
            settle(1.0)
            check("%s: the view is closed meanwhile" % what, gone, (left, views()))
            check("%s: an error says so" % what, raised, said[:300])
            new = [os.path.basename(p) for p in crash_logs() if p not in logs]
            check("%s: no crash log" % what, not new, new)

        closed("waitFrameComplete", lambda v: v.waitFrameComplete(20000))
        if not NO_BACKEND:
            closed("saveImage", lambda v: v.saveImage(path("image"), 400, 300))
            closed("saveImage, transparent",
                   lambda v: v.saveImage(path("clear"), 400, 300, "Transparent"))
            closed("saveRenderDump of the backend", lambda v: v.saveRenderDump(path("dump")))
            closed("saveRenderDump of the window",
                   lambda v: v.saveRenderDump(path("window"), source="framebuffer"))
            closed("getRenderStats", lambda v: v.getRenderStats())
            from freecad import videoexport

            def export(renderer):
                def call(v):
                    return videoexport.export(
                        os.path.join(OUT, "frame-%s.png" % renderer), [0.0, 0.5],
                        lambda i, t: None, view=v, size=(160, 120), renderer=renderer,
                        cycles={"Samples": 1, "Device": "CPU", "Denoise": False})
                return call

            renderers = ["Raster"] + (["Cycles"] if videoexport.cyclesDevices() else [])
            if len(renderers) == 2:
                closed("cyclesRender",
                       lambda v: v.cyclesRender(path("traced"), 160, 120, samples=1))
            else:
                note("INFO no Cycles in this build: cyclesRender() and its export not run")
            for renderer in renderers:
                what = "video export, %s" % renderer
                before = FreeCADGui.renderClock()
                closed(what, export(renderer))
                after = FreeCADGui.renderClock()
                FreeCADGui.setRenderClock(before)
                exact = FreeCADGui.setExactDetail(False)
                check("%s: what it set is put back" % what, not exact and after == before,
                      "exact detail held: %s, the clock %s, before it %s" % (exact, after, before))
            closed("waitFrameComplete for an edit",
                   lambda v: v.waitFrameComplete(20000, settle=True), edit=True)
            closed("saveImage of an edit",
                   lambda v: v.saveImage(path("image-edit"), 400, 300), edit=True)
            closed("saveRenderDump of an edit",
                   lambda v: v.saveRenderDump(path("dump-edit")), edit=True)
        check("the first view is waited for as before", first.waitFrameComplete(20000) is True)
        first.saveImage(path("first"), 400, 300)
        img = QtGui.QImage(path("first"))
        check("and saved", img.width() == 400 and img.height() == 300, img.size())
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
