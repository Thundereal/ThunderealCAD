"""PROBE for register 727, a copy of animation-workers.py: not a row.

Under load on Linux an export of this row's Animation wrote frames 0 and 1
with the pose of the step before the export (dell's stage 25 gate, -j6),
and the row's own reference shots held frame 0's. This copy runs the row's
claims unchanged, so a failing run is recognisable, and writes a STEP line
at every picture -- the export's frames through a proxy of the view:
  - App truth: Time, Plate.Height, the fillet's Z;
  - the fillet's view provider (getVisualState): VisualTouched,
    VisualDeferred, whether the visual was made of the object's shape now
    (Current, with the two TShapes);
  - the scene root's node id (a change anywhere under it gives it a new
    one), and the backend's rendered and complete frame counts
    (getFrameCounts) before and after the picture;
  - exact detail held, and visuals being built.
One frame whose picture fails names the step that lagged: an App value not
yet written, a visual not made of the new shape, a node id unchanged, or a
dump of a frame from before the change.

  scripts/gui-test.sh tests/gui/probe-727-steps.py /tmp/probe-727

---- the row's own description ----

Frames of an Animation made by worker processes, in the GUI.

docs/Animation.md sec 4.2. A plate whose thickness the Animation drives,
64 holes cut through it and every edge filleted: a frame is a boolean and
a fillet, a quarter of a second here. With Cache on, worker processes --
each a ThunderealCmd holding a copy of the document -- make the frames
not kept yet and write them as the cache writes a frame to disk; the cache
takes them in as frames on disk. What is asserted:

  - the workers start, and their frames come in through the event loop,
    with nothing asking: no change of Time, no wait;
  - the timeline marks a frame a worker is making, in amber, and the
    frames they made as frames on disk, in blue;
  - every frame after the first is a worker's, none made here;
  - a worker's frame is the picture of the frame recomputed here;
  - an export of the Animation hands its frames to workers and saves the
    same pictures;
  - an edit of the design stops them, and leaves none of their files.

Skips the pictures when the view has no renderer.

  scripts/gui-test.sh tests/gui/animation-workers.py /tmp/anim-workers
"""
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
W, H = 480, 360
N = 8
now = time.perf_counter


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = now() + seconds
    while now() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def differing(a, b, tolerance=6):
    a = a.convertToFormat(QtGui.QImage.Format_RGB32)
    b = b.convertToFormat(QtGui.QImage.Format_RGB32)
    if a.size() != b.size():
        return -1
    pa, pb = bytes(a.constBits()), bytes(b.constBits())
    count = 0
    for i in range(0, len(pa), 4):
        if (abs(pa[i] - pb[i]) > tolerance or abs(pa[i + 1] - pb[i + 1]) > tolerance
                or abs(pa[i + 2] - pb[i + 2]) > tolerance):
            count += 1
    return count


PROBE = {}


def counts(view):
    try:
        return tuple(view.getFrameCounts())
    except Exception as e:
        return ("?", str(e))


def step(tag, view, waited=None, before=None):
    anim, box, top = PROBE.get("anim"), PROBE.get("box"), PROBE.get("top")
    try:
        z = "%.4f" % top.Shape.BoundBox.ZLength
    except Exception as e:
        z = "?%s" % e
    try:
        vs = top.ViewObject.getVisualState()
        visual = "touched %s deferred %s current %s made %x now %x" % (
            vs["VisualTouched"], vs["VisualDeferred"], vs["Current"], vs["MadeOf"],
            vs["ObjectShape"])
    except Exception as e:
        visual = "?%s" % e
    try:
        root = view.getSceneGraph().getNodeId()
    except Exception as e:
        root = "?%s" % e
    exact = Gui.exactDetail() if hasattr(Gui, "exactDetail") else "?"
    building = Gui.isBuildingVisuals() if hasattr(Gui, "isBuildingVisuals") else "?"
    note("STEP %s: Time %.4f Height %.4f Z %s | %s | root %s | frames %s%s | waited %s "
         "exact %s building %s" % (
             tag, anim.Time, box.Height.Value, z, visual, root,
             ("%s -> " % (before,)) if before is not None else "", counts(view), waited,
             exact, building))


def shot(view, name, waited=None):
    step("shot " + name, view, waited)
    path = os.path.join(OUT, name)
    view.saveImage(path, W, H, "Current")
    step("shot " + name + " taken", view)
    return QtGui.QImage(path)


class ViewProxy:
    """The view, with each of an export's pictures noted"""

    def __init__(self, view):
        self._view = view

    def __getattr__(self, name):
        return getattr(self._view, name)

    def saveImage(self, path, *args):
        before = counts(self._view)
        step("export %s before" % os.path.basename(path), self._view)
        res = self._view.saveImage(path, *args)
        step("export %s taken" % os.path.basename(path), self._view, before=before)
        return res


def colours(image):
    """Pixels of the cache line's three colours: in memory, on disk, being
    made. Only in runs of three or more along a row: the line is drawn in
    pieces a frame wide, and a lone pixel of the colour is text's -- the
    ruler's labels in ClearType's fringes on Windows"""
    counts = [0, 0, 0]
    for y in range(image.height()):
        run, length = -1, 0
        for x in range(image.width() + 1):
            kind = -1
            if x < image.width():
                c = image.pixelColor(x, y)
                r, g, b = c.red(), c.green(), c.blue()
                if abs(r - 0x3C) < 24 and abs(g - 0xA8) < 24 and abs(b - 0x54) < 24:
                    kind = 0
                elif abs(r - 0x40) < 24 and abs(g - 0x80) < 24 and abs(b - 0xD0) < 24:
                    kind = 1
                elif abs(r - 0xE0) < 24 and abs(g - 0x9A) < 24 and abs(b - 0x20) < 24:
                    kind = 2
            if kind == run:
                length += 1
                continue
            if run >= 0 and length >= 3:
                counts[run] += length
            run, length = kind, 1
    return counts[0], counts[1], counts[2]


def build(doc):
    box = doc.addObject("Part::Box", "Plate")
    box.Length = box.Width = 20.0 * N
    box.Height = 10
    holes = []
    for i in range(N):
        for j in range(N):
            c = doc.addObject("Part::Cylinder", "Hole")
            c.Radius = 5
            c.Height = 60
            c.Placement.Base = App.Vector(10 + 20 * i, 10 + 20 * j, -10)
            holes.append(c)
    tool = doc.addObject("Part::Compound", "Tool")
    tool.Links = holes
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base = box
    cut.Tool = tool
    doc.recompute()
    top = doc.addObject("Part::Fillet", "Fillet")
    top.Base = cut
    top.Edges = [(i + 1, 1.0, 1.0) for i in range(len(cut.Shape.Edges))]
    doc.recompute()
    cut.ViewObject.Visibility = False
    return box, top


def run():
    try:
        App.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        App.ParamGet("User parameter:BaseApp/Preferences/View").SetInt("RenderCache", 3)
        App.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString(
            "Type", "Default")
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 2)  # a test's share of the machine
        group.SetFloat("IdleSeconds", 0)
        mw = Gui.getMainWindow()
        mw.resize(1300, 900)
        doc = App.newDocument("AnimationWorkers")
        box, top = build(doc)
        PROBE["box"], PROBE["top"] = box, top
        Gui.runCommand("Std_AnimationNew")
        pump(0.5)
        anim = next(o for o in doc.Objects if o.TypeId == "App::Animation")
        PROBE["anim"] = anim
        anim.FrameRate = 10
        anim.addKey("Plate.Height", 0.0, 10.0)
        anim.addKey("Plate.Height", 2.0, 20.0)
        anim.stop()
        doc.recompute()
        view = Gui.ActiveDocument.ActiveView
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        pump(1.0)
        times = anim.frames()
        rendered = view.waitFrameComplete(20000)
        note("renderer complete at rest: %s, %d faces" % (rendered, len(top.Shape.Faces)))

        # --- pictures of frames recomputed here, the cache off
        plain = {}
        anim.activate()
        for k in (5, 15):
            anim.Time = times[k]
            w = view.waitFrameComplete(20000)
            plain[k] = shot(view, "plain-%d.png" % k, w)
        anim.Time = times[0]
        view.waitFrameComplete(20000)
        plain[0] = shot(view, "plain-0.png")

        # --- the cache on, the workers on the rest
        anim.Cache = True
        anim.Time = times[0]
        stored = anim.cacheInfo()["Stored"]
        started = anim.prepareFrames(force=True)
        info = anim.workerInfo()
        check("the workers start", started > 0 and info["Running"], info)
        dock = next((d for d in mw.findChildren(QtWidgets.QDockWidget)
                     if d.objectName() == "Animation"), None)
        keys = dock.findChild(QtWidgets.QWidget, "AnimationKeys") if dock else None
        check("the timeline is shown", keys is not None and keys.isVisible())
        # Nothing asks: the frames come in through the event loop
        amber = 0
        arrivals = []
        peak = 0
        end = now() + 180
        while now() < end and anim.workerInfo()["Running"]:
            pump(0.1)
            arrivals.append(anim.cacheInfo()["Prepared"])
            peak = max(peak, anim.workerInfo()["Workers"])
            if keys is not None and not amber and anim.workerInfo()["Busy"]:
                image = keys.grab().toImage()
                amber = colours(image)[2]
                if amber:
                    image.save(os.path.join(OUT, "timeline-busy.png"))
        info = anim.workerInfo()
        cache = anim.cacheInfo()
        check("they finish", not info["Running"] and info["Failed"] == 0, info)
        check("as many as were let", peak == 2, peak)
        # Every frame, the one on show too: the copy is a version of the log,
        # which puts nothing back and makes nothing again here
        # (docs/WorkerProcess.md sec 11)
        check("their frames come in with nothing asking, one by one",
              cache["Prepared"] == len(times) and len(set(arrivals)) > 3,
              (cache["Prepared"], sorted(set(arrivals))))
        check("none of them made here", cache["Stored"] == stored,
              (stored, cache["Stored"]))
        check("the timeline marks a frame being made", amber > 0, amber)
        if keys is not None:
            keys.update()
            pump(0.3)
            image = keys.grab().toImage()
            image.save(os.path.join(OUT, "timeline-prepared.png"))
            green, blue, amber = colours(image)
            check("and the frames made, as frames on disk", blue > 50 and amber == 0,
                  (green, blue, amber))

        # --- a worker's frame is the frame recomputed here
        if plain[5].width() == W:
            for k in (5, 15):
                anim.Time = times[k]
                w = view.waitFrameComplete(20000)
                img = shot(view, "worker-%d.png" % k, w)
                note("STEP worker-%d against plain-0 %d, plain-5 %d, plain-15 %d" % (
                    k, differing(img, plain[0]), differing(img, plain[5]),
                    differing(img, plain[15])))
                d = differing(img, plain[k])
                check("frame %d of a worker is the picture of the frame made here" % k,
                      0 <= d <= W * H // 500, d)
        else:
            note("SKIP the pictures: the view gives none")
        check("put back, not made again", anim.cacheInfo()["Stored"] - stored <= 1,
              anim.cacheInfo()["Stored"])

        # --- an export hands its frames to workers
        from freecad import videoexport

        anim.clearCache()
        anim.stop()
        before = anim.cacheInfo()
        step("export begins (after clearCache, stop)", view)
        done = videoexport.exportAnimation(anim, os.path.join(OUT, "export.png"),
                                           view=ViewProxy(view), size=(W, H))
        after = anim.cacheInfo()
        check("an export saves every frame", done["Frames"] == len(times), done)
        check("with frames the workers made",
              after["Prepared"] > before["Prepared"],
              (after["Prepared"] - before["Prepared"], after["Stored"] - before["Stored"]))
        check("and leaves none running", not anim.workerInfo()["Running"], anim.workerInfo())
        if plain[5].width() == W:
            for k in range(len(times)):
                image = QtGui.QImage(videoexport.frameName(os.path.join(OUT, "export.png"), k))
                note("STEP export frame %d against plain-0 %d, plain-5 %d, plain-15 %d" % (
                    k, differing(image, plain[0]), differing(image, plain[5]),
                    differing(image, plain[15])))
        if plain[5].width() == W:
            for k in (5, 15):
                image = QtGui.QImage(videoexport.frameName(os.path.join(OUT, "export.png"), k))
                d = differing(image, plain[k])
                check("its frame %d is the picture of the frame made here" % k,
                      0 <= d <= W * H // 500, d)

        # --- an edit drops the frames it reaches; the workers stay, and move
        # to the edited design along the log (docs/WorkerProcess.md sec 4)
        group.SetFloat("IdleSeconds", 60)
        anim.clearCache()
        anim.activate()
        anim.Time = times[0]
        pool = App.workerPool(doc)
        done = pool.info()["Done"]
        check("started again", anim.prepareFrames(force=True) > 0, anim.workerInfo())
        end = time.time() + 60
        while pool.info()["Done"] == done and time.time() < end:
            pump(0.1)  # a frame made: a worker holds the copy
        doc.openTransaction("Edit")
        box.Length = 20.0 * N + 5
        doc.commitTransaction()
        doc.recompute()
        info = anim.workerInfo()
        check("an edit of the design drops their frames",
              not info["Running"] and info["Reason"] == "the design changed", info)
        frames = os.path.join(doc.TransientDir, "AnimationCache", anim.Name)
        left = [n for n in os.listdir(frames)] if os.path.isdir(frames) else []
        check("and leaves none of their files", not [n for n in left if "wframe" in n], left)
        check("the workers stay", pool.info()["Workers"] > 0, pool.info())
        prepared = anim.cacheInfo()["Prepared"]
        check("a pass after it", anim.prepareFrames(force=True) > 0, anim.workerInfo())
        anim.waitWorkers(300)
        info = pool.info()
        check("made by the workers moved to the edited design",
              info["Moves"] >= 1 and info["Reopens"] == 0
              and anim.cacheInfo()["Prepared"] > prepared, info)
        anim.Time = times[len(times) // 2]
        pump(0.3)
        bound = top.Shape.BoundBox
        check("whose frames are the edited design",
              abs(bound.XLength - (20.0 * N + 5)) < 1e-6 and top.Shape.isValid(),
              bound)

        # --- a worker meshes a frame as this view meshes it, and the view
        # finds the mesh made (docs/WorkerProcess.md sec 14): its file holds
        # the mesh, so is far larger than the same frame written here, which
        # is told nothing of the view
        k = 7
        theirs = os.path.join(frames, "%d.wframe" % k)
        tables = os.path.join(OUT, "tables")
        os.makedirs(tables, exist_ok=True)
        here = os.path.join(OUT, "here.wframe")
        mine = anim.writeFrame(k, here, tables)["Bytes"]
        size = os.path.getsize(theirs) if os.path.exists(theirs) else 0
        check("a worker's frame holds the view's mesh", size > 2 * mine, (size, mine))
        group.RemInt("Workers")
        group.RemFloat("IdleSeconds")
    except Exception:
        note("FAIL the script:\n" + traceback.format_exc())
    finish()


def finish():
    try:
        Gui.runCommand("Std_AnimationStop")
    except Exception:
        pass
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
