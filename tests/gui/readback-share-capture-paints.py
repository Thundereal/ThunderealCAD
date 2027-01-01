"""A capture on the direct-sharing route lands in the paint that draws it,
as on the copy (799).

saveImage on the bgfx backend asks the backend for a frame dump and pumps
paints until the dump's readback has landed (pumpFrameDump). On the copy
route the paint that draws the frame also spins bgfx until the
composite's copy is back, and that spin lands the dump's readback with
it. On a direct-sharing route there is no copy to wait for, so the dump
landed a paint later: one more paint for every picture taken. On the
hidden desktop, where a paint is paced at 100-250 ms, that doubled the
time of a PNG export (18 s -> 35 s for 90 frames at 720p, bisected to
04a0c0147f, which made sharing the Direct3D 11 default again).

What is counted is the paints that draw (getRenderedFrames). Since 800 a
paint on the copy route need not wait for its copy: a later paint shows
it then and draws nothing. Such a paint costs next to nothing and comes
by how busy the computer is, not by the route (register 1630).

One script, a row per route (FC_BGFX_READBACK_SHARE): 0 (the copy), unset
(the platform's default: Direct3D 11's sharing on Windows, Vulkan's on
Linux, Metal's on macOS), nvdx and memobj (Direct3D 11's two, Windows
only). Both are counts, not times, so the hidden desktop's pacing does not
move them; all the paints are counted on the 3D view's GL widget with an
event filter. Claims:
  - the console names the route the row asked for;
  - 20 pictures of a still, settled view: none draws more than 2 frames,
    which is what each takes on the copy route (20 of 20, measured):
    the frame it is taken from, and the one that puts back the chrome
    the picture leaves out. The first one counts too, and it is the one
    that makes the capture's targets at 640x480;
  - and none takes more than 3 paints in all, one that only shows a copy
    that came late being the third;
  - a 20-frame PNG export, the camera turning: no more than 2.3 drawn a
    frame on average (the copy route: 1.55 on NVIDIA, 1.00 and 1.95 on
    Intel; sharing before the fix: 2.55-2.70). Its time a frame is noted
    (INFO) for the rows to be read
    side by side: the route is fixed per process, so the comparison with
    the copy route's time is across rows, not within one.

Settled means settled before the first picture, explicitly: a complete
frame (waitFrameComplete), then the view not painting for QUIET_S. A
picture waits for the scene's mesh refines to land, which the level plan
asks for a while after the camera stops, and every frame drawn while it
waits is a paint. On an Intel UHD 770 that took 0.8-2.4 s after the
scene appeared, the first picture taking 12-37 paints after a fixed 0.6 s
settle -- the same with the polled reads off (FC_BGFX_READBACK_POLL=0),
and 1 paint after 3 s (register 800). The claim is about the route, not
about the scene's arrival.

Needs the bgfx backend; a row whose route this box cannot take says SKIP
with the console's reason -- its route line, or the line a route that
fell back at its import writes instead ("direct sharing: ...; the
composite copies instead").
"""

import collections
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import console_lines  # before the first view, whose route line it is to hear
from PySide import QtCore, QtWidgets
from PySide6 import QtOpenGLWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RENDER = "User parameter:BaseApp/Preferences/View/Render"
VIEW = "User parameter:BaseApp/Preferences/View"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(sys.platform,
                                                                    "bgfx - Vulkan")
NAMED = os.environ.get("FC_BGFX_READBACK_SHARE", "")

# Where the pair is not the proven one the renderer says so in its narration,
# which is silent unless asked for (register 1018)
FreeCAD.setLogLevel("Renderer", "Log")
CAPTURES = 20
FRAMES = 20
# Frames drawn for an exported one, at most on average (the claim's comment)
EXPORT_BOUND = 2.3
# The view is settled once it has not painted for this long (the
# docstring), and given up on, the run going on, after SETTLE_MAX_S
QUIET_S = 1.5
SETTLE_MAX_S = 15.0

FreeCAD.ParamGet(RENDER).SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def tally(numbers):
    return sorted(collections.Counter(numbers).items())


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


class PaintCount(QtCore.QObject):
    """Paint events reaching the widgets it filters"""

    count = 0

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Paint:
            PaintCount.count += 1
        return False


class CountedView:
    """The view, the paints during each saveImage counted, and the frames drawn"""

    def __init__(self, view):
        self.__dict__["_view"] = view
        self.__dict__["paints"] = []
        self.__dict__["drawn"] = []

    def __getattr__(self, name):
        return getattr(self._view, name)

    def saveImage(self, *args, **kwargs):
        before, frames = PaintCount.count, self._view.getRenderedFrames()
        done = self._view.saveImage(*args, **kwargs)
        self.paints.append(PaintCount.count - before)
        self.drawn.append(self._view.getRenderedFrames() - frames)
        return done


def run():
    if NAMED in ("nvdx", "memobj") and sys.platform != "win32":
        note("SKIP a Direct3D 11 route (FC_BGFX_READBACK_SHARE=%s)" % NAMED)
        return
    if FreeCAD.ParamGet(RENDER).GetString("Type") != BACKEND:
        note("SKIP the %s backend is not available here" % BACKEND)
        return
    from freecad import videoexport

    doc = FreeCAD.newDocument("CapturePaints")
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 10
    cyl = doc.addObject("Part::Cylinder", "Cylinder")
    cyl.Radius = 4
    cyl.Height = 18
    cyl.Placement.Base = FreeCAD.Vector(15, 5, 0)
    doc.recompute()
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewIsometric()
    view.fitAll()
    settle(2.0)

    # The route first, before any PASS line: a route this box cannot take
    # is a SKIP and nothing else, which the runner counts as skipped (exit
    # 77) -- a PASS ahead of it made the row a pass. The view's first
    # composite has run by now and said which route it took; waited for,
    # a little, all the same.
    route, fell = "", []
    end = time.monotonic() + 10.0
    while True:
        text = console_lines.text()
        said = re.findall(r"render readback composite: (.*)", text)
        route = said[0].strip() if said else ""
        # A route that cannot share here falls back at its import and says
        # so in a line of its own, with no route line (an Intel GL refusing
        # the memory object, a pair 714 keeps to the copy): that route is
        # not this box's to test (GuiReadbackShare reads the same lines).
        fell = re.findall(r"direct sharing: (.*); the composite copies instead", text)
        if route or fell or time.monotonic() > end:
            break
        settle(0.2)
    note("INFO route: %s" % (route or "(no route line)"))
    if NAMED != "0":
        if route and "direct sharing" not in route:
            note("SKIP this box does not share the frame: %s" % route)
            return
        if fell and "direct sharing" not in route:
            note("SKIP the route asked for is not available here: %s" % fell[0].strip())
            return
    if NAMED == "0":
        if not check("the composite copies, as asked", "the copy" in route, route):
            return
    else:
        want = {"nvdx": "WGL_NV_DX_interop2", "memobj": "GL_EXT_memory_object_win32"}.get(NAMED)
        if not check("the composite shares the frame%s" % (" by " + want if want else ""),
                     "direct sharing" in route and (not want or want in route), route):
            return

    counter = PaintCount()
    widgets = [w for w in FreeCADGui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget)
               if w.isVisible()]
    if not check("the 3D view's GL widget is found", bool(widgets)):
        return
    for w in widgets:
        w.installEventFilter(counter)

    # Settled before the first picture (the docstring): a complete frame,
    # then no paint for QUIET_S
    start = time.monotonic()
    complete = view.waitFrameComplete(20000)
    last, seen = time.monotonic(), PaintCount.count
    while time.monotonic() - last < QUIET_S and time.monotonic() - start < SETTLE_MAX_S:
        settle(0.1)
        if PaintCount.count != seen:
            last, seen = time.monotonic(), PaintCount.count
    note("INFO settled in %.1f s (a complete frame: %s; quiet for %.1f s: %s)"
         % (time.monotonic() - start, complete, QUIET_S,
            time.monotonic() - last >= QUIET_S))

    counted = CountedView(view)
    still = os.path.join(OUT, "still.png")
    for i in range(CAPTURES):
        if i:
            settle(0.6)
        counted.saveImage(still, 640, 480, "Current")
    stills, drawn = list(counted.paints), list(counted.drawn)

    # A count that stands still would pass the bound below
    check("each still picture is drawn", min(drawn) >= 1, "frames %s" % tally(drawn))
    check("no still picture draws more frames than on the copy route (2)",
          max(drawn) <= 2, "frames %s, paints %s" % (tally(drawn), tally(stills)))
    check("no still picture takes more than 3 paints in all",
          max(stills) <= 3, "paints %s" % tally(stills))

    counted.paints.clear()
    counted.drawn.clear()
    turn = view.getCameraOrientation()

    def show(index, _time):
        view.setCameraOrientation(
            FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 360.0 * index / FRAMES).multiply(turn))
        view.fitAll()

    seq = os.path.join(OUT, "seq", "f.png")
    os.makedirs(os.path.dirname(seq), exist_ok=True)
    start = time.perf_counter()
    videoexport.export(seq, [i / 30.0 for i in range(FRAMES)], show, view=counted,
                       size=(640, 480), fps=30)
    perFrame = 1000.0 * (time.perf_counter() - start) / FRAMES
    frames = list(counted.drawn)
    mean = sum(frames) / float(len(frames)) if frames else 0.0
    note("INFO export: %.1f ms a frame (route %s)" % (perFrame, NAMED or "default"))
    # 2.3: the copy route measured 1.55 here (NVIDIA, 2026-12-21) and
    # 1.00 and 1.95 on Intel's box (opwin, batch-p), so 2 would flake;
    # the bug read 2.55-2.70 a frame on all three sharing routes.
    check("an export's frames are drawn no more than 2.3 times each on average",
          len(frames) == FRAMES and mean <= EXPORT_BOUND,
          "mean %.2f, frames %s, paints %s" % (mean, tally(frames), tally(counted.paints)))


def main():
    try:
        run()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
