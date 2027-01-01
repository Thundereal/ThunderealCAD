"""A picture taken while an edit's rebuild is pending shows the new shape (register 740).

An edit's slow rebuild keeps the old picture until the mesh helpers deliver
the new shape's mesh (register 298 step 2). A picture taken meanwhile -- Save
Picture, View.saveImage(), each frame of a video export, a render dump --
waited for a COMPLETE frame, and a frame of the old picture is complete: the
file got the old shape (register 727: an animation's export wrote frames 0
and 1 with the pose of the step before, under load). A capture now waits
for every pending rebuild to land, the window responsive meanwhile, and then
for a frame drawn after the landing.

What is done: a plate of holes (red) at the left, with a thin bar under the
two places so the view is fitted to both; Render/PendingRebuildClaimMs is 0,
so every edit's rebuild claims its mesh and goes pending. Each row gives the
plate a new shape, moved between the left and the right place, and captures
at once, in the same turn as the edit:
  - View.saveImage();
  - View.saveRenderDump(source='renderer', wait=True);
  - View.waitFrameComplete(settle=True), and then nothing is pending;
  - with exact detail held (an export holds it), the edit does not go
    pending at all;
  - a document save: it does NOT wait -- its thumbnail is a preview of the
    view as it stands, and a save never waits for meshing. So the rebuild
    is still pending when the save returns, or it landed in passing: a save
    looks at the event loop for Esc, once in 500 ms at most
    (SequencerBar::checkAbort), and in a slow one the mesh lands in such a
    look. A wait is told from that by the loop running on and on, as
    settlePendingVisuals() runs it. How long the save took says nothing of
    it: on a slow disk it takes longer than the mesh does (register 828);
  - a mid-sized object -- the plate, 1506 faces -- builds its new picture
    on the pool when its rebuild lands (the view seen waiting for its fill),
    and the build done in the turn it lands in is under 60 ms (register
    800 (A)).

What is asserted, per capture: the picture has the plate at the place it was
moved to and none at the place it left. A row whose edit did not go pending
is a FAIL of the setup ("FAIL setup: ..."), not a claim about a capture.
And: the window stays responsive while a capture waits (a 50 ms timer's
longest gap under GAP_BOUND, 1 s), and nothing is left pending after a
capture.

Why 1 s (register 1626): the wait for the rebuild runs the event loop, but a
picture's own pixels are read back inside its paint, and that read is waited
for (register 800 leaves pictures out). On a GPU that is late the window
stands still for it: 0.63 s at the most was seen, on an Intel GPU under
Windows, two runs in sixteen over the 0.5 s asked before. What the bound is
there for, a wait for the mesh that blocks the window, has to stand clear of
it: with 1500 holes such a wait gave 0.61 to 0.73 s, so the plate of the
captures has 4000, and the same fault gives 2.4 to 3.0 s.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Before the change: the three capture rows read the old place.
Before register 800 (A), with 'Minimum faces for a pooled fill' at 2000:
the plate landed inline, no "fill" stage, its build in the landing turn
0.07 s on dell (Linux, xvfb), several times that on a laptop.
"""
import math
import os
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# the plate of the captures: so many holes that a wait for its mesh that
# blocked the window would be well over GAP_BOUND
HOLES = int(os.environ.get("GT_HOLES", "4000"))
# the mid-sized plate of the pooled landing row
MID_HOLES = 1500
PITCH = 10.0
# the build done in the turn a pooled landing lands in, as the pooled
# landing row (GuiPendingLandingFillsOnPool) bounds it
POOL_BOUND = 0.060
# the longest the window may stand still while a capture waits
GAP_BOUND = 1.0
RENDER = "User parameter:BaseApp/Preferences/View/Render"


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
        time.sleep(0.005)


def side(holes=HOLES):
    return int(math.ceil(math.sqrt(holes)))


def size():
    return PITCH * (side() + 1)


def plate(pitch, x, holes=HOLES):
    """A plate of round holes, its lower left corner at (x, 0)."""
    n = side(holes)
    s = pitch * (n + 1)
    V = FreeCAD.Vector
    wires = [Part.makePolygon([V(x, 0, 0), V(x + s, 0, 0), V(x + s, s, 0), V(x, s, 0),
                               V(x, 0, 0)])]
    for k in range(holes):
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


def land(obj, limit=60.0):
    end = time.monotonic() + limit
    while pending(obj.ViewObject) and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)
    pump(0.3)
    return not pending(obj.ViewObject)


def at(view, point):
    x, y = view.getPointOnViewport(point)
    return int(x), int(y)


def colour(img, xy, r=6):
    """The mean colour of a (2r+1)-pixel square about xy, rows counted from
    the bottom as getPointOnViewport counts them."""
    x, y = xy
    y = img.height() - 1 - y
    if x - r < 0 or y - r < 0 or x + r >= img.width() or y + r >= img.height():
        return None
    total = [0, 0, 0]
    for j in range(y - r, y + r + 1):
        for i in range(x - r, x + r + 1):
            c = QtGui.QColor(img.pixel(i, j))
            total[0] += c.red()
            total[1] += c.green()
            total[2] += c.blue()
    n = (2 * r + 1) ** 2
    return tuple(int(round(t / n)) for t in total)


def red(c):
    """The plate: red, its holes showing the white ground through about a
    quarter of the square -- (131, 84, 85) measured -- against the ground's
    (255, 255, 255)."""
    return bool(c) and c[0] > c[1] + 25 and c[0] > c[2] + 25


class Beat:
    """The longest gap between the ticks of a 50 ms timer over a call: how
    long the window could not answer."""

    def __init__(self):
        self.ticks = []
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(lambda: self.ticks.append(time.monotonic()))

    def run(self, fn):
        self.ticks = []
        self.timer.start(50)
        t0 = time.monotonic()
        try:
            result = fn()
        finally:
            t1 = time.monotonic()
            self.timer.stop()
        stamps = [t0] + self.ticks + [t1]
        return result, t1 - t0, max(b - a for a, b in zip(stamps, stamps[1:]))


def loop_stretch(ticks):
    """The longest time the event loop ran without a break, by the 50 ms
    timer's ticks: a look at it gives one tick, 500 ms from the next."""
    longest = stretch = 0.0
    for a, b in zip(ticks, ticks[1:]):
        stretch = stretch + b - a if b - a < 0.2 else 0.0
        longest = max(longest, stretch)
    return longest


def picture_row(name, obj, view, places, moved_to, capture):
    """Give the plate its next shape and capture at once. places: the
    pixel positions of the left and the right place's centres."""
    shape = SHAPES.pop(0)
    obj.Shape = shape
    went = pending(obj.ViewObject)
    if not went:
        note("FAIL setup: %s -- the plate was not pending right after its edit" % name)
        land(obj)
        return
    img, took, gap = BEAT.run(capture)
    left, right = colour(img, places[0]), colour(img, places[1])
    new, old = (right, left) if moved_to == 1 else (left, right)
    note("INFO %s: took %.3f s, longest gap %.3f s; left %s, right %s, pending after %s"
         % (name, took, gap, left, right, pending(obj.ViewObject)))
    check("%s: the picture has the plate where it was moved to, none where it was" % name,
          red(new) and old is not None and not red(old), "new place %s, old place %s"
          % (new, old))
    check("%s: nothing is left pending after it" % name, not pending(obj.ViewObject))
    check("%s: the window stays responsive while it waits" % name, gap < GAP_BOUND,
          "longest gap %.3f s over %.3f s" % (gap, took))
    land(obj)


SHAPES = []
BEAT = None


def run():
    global BEAT
    FreeCAD.ParamGet(RENDER).SetInt("PendingRebuildClaimMs", 0)
    BEAT = Beat()
    s = size()
    gap = s * 0.5
    right_x = s + gap
    # the shapes the edits give, made before anything is captured; each a
    # new TShape, so no mesh of it is resident
    for k, x in enumerate((right_x, 0.0, right_x, 0.0, right_x)):
        SHAPES.append(plate(PITCH + 0.01 * (k + 1), x))
    SHAPES.append(plate(PITCH + 0.06, 0.0, MID_HOLES))

    doc = FreeCAD.newDocument("Capture")
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = plate(PITCH, 0.0)
    bar = doc.addObject("Part::Feature", "Bar")
    bar.Shape = Part.makeBox(right_x + s, 2.0, 0.5, FreeCAD.Vector(0, -12.0, 0))
    doc.recompute()
    obj.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=(0.8, 0.1, 0.1))
    # without its edges: so many, they would darken the plate past red()
    obj.ViewObject.DisplayMode = "Shaded"
    view = FreeCADGui.getDocument(doc.Name).activeView()
    view.setAnimationEnabled(False)
    view.viewTop()
    view.fitAll()
    land(obj)
    pump(1.0)
    places = (at(view, FreeCAD.Vector(s * 0.5 + 5, s * 0.5 + 5, 2)),
              at(view, FreeCAD.Vector(right_x + s * 0.5 + 5, s * 0.5 + 5, 2)))
    path0 = os.path.join(OUT, "start.png")
    view.saveImage(path0, 0, 0, "#ffffff")
    img0 = QtGui.QImage(path0)
    c0 = (colour(img0, places[0]), colour(img0, places[1]))
    note("INFO the start: left %s, right %s, places %s" % (c0[0], c0[1], places))
    if not check("the plate is drawn red at the left place, none at the right, at the start",
                 red(c0[0]) and c0[1] is not None and not red(c0[1]), c0):
        return

    def save_image(name):
        def capture():
            path = os.path.join(OUT, name)
            view.saveImage(path, 0, 0, "#ffffff")
            return QtGui.QImage(path)
        return capture

    def render_dump(name):
        def capture():
            path = os.path.join(OUT, name)
            view.saveRenderDump(path, source="renderer", wait=True)
            return QtGui.QImage(path)
        return capture

    picture_row("saveImage at once", obj, view, places, 1, save_image("save-image.png"))
    picture_row("saveRenderDump(wait=True) at once", obj, view, places, 0,
                render_dump("render-dump.png"))

    # waitFrameComplete(settle=True): returns with nothing pending
    shape = SHAPES.pop(0)
    obj.Shape = shape
    if pending(obj.ViewObject):
        try:
            done, took, gap = BEAT.run(lambda: view.waitFrameComplete(settle=True))
            check("waitFrameComplete(settle=True) returns True with nothing pending",
                  done is True and not pending(obj.ViewObject),
                  "returned %s after %.3f s, pending %s" % (done, took,
                                                            pending(obj.ViewObject)))
            check("the window stays responsive while waitFrameComplete settles", gap < GAP_BOUND,
                  "longest gap %.3f s" % gap)
        except TypeError as e:
            check("waitFrameComplete(settle=True) returns True with nothing pending", False,
                  "TypeError: %s" % e)
    else:
        note("FAIL setup: waitFrameComplete(settle=True) -- the plate was not pending")
    land(obj)

    # exact detail held: an edit rebuilds in place, nothing goes pending
    held = FreeCADGui.setExactDetail(True)
    try:
        shape = SHAPES.pop(0)
        obj.Shape = shape
        went = pending(obj.ViewObject)
        check("with exact detail held (as an export holds it), an edit does not go pending",
              not went, "pending %s" % went)
        land(obj)
        img = save_image("exact.png")()
        left, right = colour(img, places[0]), colour(img, places[1])
        check("with exact detail held, a picture after the edit has the plate at the left"
              " place only", red(left) and right is not None and not red(right),
              "left %s, right %s" % (left, right))
    finally:
        FreeCADGui.setExactDetail(held)

    # a document save while a rebuild is pending does not wait for the
    # mesh: its thumbnail is a preview, drawn as the view stands
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
        "SaveThumbnail", True)
    shape = SHAPES.pop(0)
    obj.Shape = shape
    if pending(obj.ViewObject):
        path = os.path.join(OUT, "saved-while-pending.FCStd")
        _, took, _ = BEAT.run(lambda: doc.saveAs(path))
        still = pending(obj.ViewObject)
        turns, stretch = len(BEAT.ticks), loop_stretch(BEAT.ticks)
        t1 = time.monotonic()
        landed = land(obj)
        rest = time.monotonic() - t1
        thumb = False
        with zipfile.ZipFile(path) as z:
            thumb = any(n.lower().startswith("thumbnails/") for n in z.namelist())
        note("INFO the save while pending took %.3f s, %d timer ticks in it, the event loop"
             " run %.3f s at a stretch; still pending after it %s; nothing pending %.3f s"
             " later" % (took, turns, stretch, still, rest))
        check("a document save while a rebuild is pending returns without waiting for the"
              " mesh: still pending after it, or landed in passing", still or stretch < 0.25,
              "pending %s, the event loop run %.3f s at a stretch" % (still, stretch))
        check("and the mesh lands", landed)
        check("and writes its thumbnail", thumb)
    else:
        note("FAIL setup: a document save while pending -- the plate was not pending")
        land(obj)
    note("INFO the pending rebuild's settings: claim %d ms"
         % FreeCAD.ParamGet(RENDER).GetInt("PendingRebuildClaimMs"))

    # a mid-sized object's landing builds its new picture on the pool
    pooled_landing_row(obj)


def stage(vp):
    try:
        return vp.getRebuildPendingStage()
    except AttributeError:
        return "?"


def build_seconds():
    try:
        return FreeCADGui.visualBuildStats()["seconds"]
    except AttributeError:
        return 0.0


def min_faces():
    """'Minimum faces for a pooled fill' as it applies: the value set, or
    the setting's default where none is (an isolated home sets none)."""
    params = FreeCAD.ParamGet(RENDER)
    if "VisualFillMinFaces" in params.GetInts():
        return "%d" % params.GetInt("VisualFillMinFaces")
    rows = [r for r in FreeCAD.listParams("VisualFillMinFaces")
            if r.get("entry") == "VisualFillMinFaces"]
    return "%s (the default)" % (rows[0].get("default") if rows else "?")


def pooled_landing_row(obj):
    """Every turn of the event loop (a 2 ms timer) records the view's
    pending state and stage and the GUI thread's visual build time; the
    turn the view stops being pending in is the landing's."""
    vp = obj.ViewObject
    faces = len(SHAPES[0].Faces)
    note("INFO the pooled landing row: %d faces, 'Minimum faces for a pooled fill' %s"
         % (faces, min_faces()))
    ticks = []

    def beat():
        ticks.append((time.monotonic(), pending(vp), stage(vp), build_seconds()))

    timer = QtCore.QTimer()
    timer.setTimerType(QtCore.Qt.PreciseTimer)
    timer.timeout.connect(beat)
    pump(1.0)
    beat()
    timer.start(2)
    obj.Shape = SHAPES.pop(0)
    went = pending(vp)
    landed = land(obj)
    timer.stop()
    beat()
    if not went:
        note("FAIL setup: the pooled landing row -- the plate was not pending")
        return
    fill_seen = any(t[2] == "fill" for t in ticks)
    landing = None
    for (ta, pa, sa, ba), (tb, pb, sb, bb) in zip(ticks, ticks[1:]):
        if pa and not pb:
            landing = (tb - ta, bb - ba)
    note("INFO the pooled landing row: landed %s, fill stage seen %s, landing turn %s"
         % (landed, fill_seen,
            ("%.3f s, of it build %.3f s" % landing) if landing else None))
    check("a mid-sized object (the plate, %d faces): its landing builds the new picture on"
          " the pool (seen waiting for the fill)" % faces, fill_seen and landed)
    check("and the build done in the turn it lands in is under %d ms" % (POOL_BOUND * 1e3),
          landing is not None and landing[1] < POOL_BOUND,
          ("%.3f s" % landing[1]) if landing else "no landing seen")


def main():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool(
            "ShowNaviCube", False)
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
