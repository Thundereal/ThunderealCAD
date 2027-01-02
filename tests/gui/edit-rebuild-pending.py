"""An edit's slow rebuild keeps the old picture, washed and unpickable, until its mesh lands.

A Part view rebuilds its visual on the GUI thread when the object's shape
changes, and a shape that takes long to mesh held the GUI thread for as long
as the mesh took: about a second for a plate of 3000 round holes, after every
edit of it. The load's drain stopped doing that (register 298 step 1b: a
build that would mesh claims its shape for the pre-mesh and parks); an edit
did not. Now an edit's rebuild whose mesh is expected to take longer than the
'Pending rebuild claim' setting claims it too and keeps the old picture; if
the mesh has not landed within the 'Pending rebuild wash' setting, the old
picture is washed -- toward grey and see-through -- and it cannot be picked:
no click, preselection or box selection reaches it (forced, register 298
step 2). The tree still selects the object. When the mesh lands, the new
picture is built in one go, pickable and unwashed.

What is done: a file made by a headless FreeCADCmd holds "Plate" (3000 round
holes, red), "Mid" (a plate just under the claim threshold) and "Box"; it is
opened and drained. Then, each from a shape read off a file beforehand so
that making it is not timed:
  - Mid is given a new shape (the baseline: meshed in place as today);
  - Box is given a new shape;
  - Plate is given a new shape, with a second 3D view of the document open
    beside the first. While its rebuild is pending: the picture before the
    wash delay, after it in both views, a click on it, the mouse over it, a
    box selection over the whole view, the object selected from the tree;
  - after it lands: the picture, a pick, the tree selection;
  - Plate again, the edit undone while pending;
  - Plate again, given another shape while the first claim is out
    (superseded: what lands is the last shape);
  - Plate again, saved while pending: the file's thumbnail;
  - Plate again, deleted while pending.

What is asserted:
  - the edit's rebuild made no mesh on the GUI thread (no call "a shape a view
    shows" from the edit to the landing) and claimed one;
  - the GUI thread's longest gap over the edit -- watched until every view
    has painted after it, at most 1 s, so the first frame is always inside
    what is judged -- is under 1.5 times one forced recapture of the old
    picture plus the same run's in-place Box edit. The edit's turns are the
    hand-off (the assignment: the claim's twin of the shape, its bounds)
    and the first frame, which recaptures the old plate in every view
    under the forced unpickable style the render cache bakes in (the
    vertex caches rebuilt and uploaded again): the step's ruled price,
    about 0.2 s on this plate in two views. The reference is that same
    recapture, timed on the same views beforehand by turning the plate
    root's forceUnpickable on and off, the plate resident, settled until
    both views have painted (claimed). (A Selectable toggle, reported
    beside it, is not the same work: it rebuilds no vertex cache.) That
    every view painted within the watch, or the rebuild landed, is claimed
    too: a pass whose frame came late measured nothing. Beside it, plainly,
    the turn is under CEILING (0.40 s): the ruled 0.2 s recapture and the
    hand-off with half again as room. A mesh made on the GUI thread (4.4 s
    and 8.8 s before this step) fails both more than tenfold. The landing's
    own turn and the time to land are reported, not asserted;
  - before the wash delay the picture is the old one, unwashed; after it, the
    old picture is washed (greyer, and moved off its colour: see-through over the
    background, lighter or darker as the background is) in both views;
  - while pending: the click picks nothing and selects nothing, the mouse
    over it preselects nothing, the box selection takes Mid's and Box's
    elements and none of Plate's; the tree selects Plate, and no selection
    colour is drawn on it;
  - after landing, and after an undo while pending, an edge and a vertex of
    the plate are as dark (opaque) as before the edits: the wash's
    see-through edges are not left behind;
  - after landing: the picture is red again and of the new shape, a pick at
    it names a face of Plate, and the still-selected Plate shows its
    selection;
  - Box and Mid never washed and never went pending (no claim made for them);
    the setting stands just over what Mid's mesh is expected to take, and with
    it just under that, the same edit does go pending;
  - an undo of the edit while pending gives the old picture back at once:
    nothing pending, nothing washed;
  - a second edit during the pending supersedes the first;
  - the thumbnail of a save while pending has no wash;
  - a selection made in the tree and removed again while pending is not
    shown at the landing;
  - an ELEMENT of the pending object (Plate.Face3, and PairLink.Face3
    through a Link) is refused where it enters the selection, whatever
    asks: its name is of the old mesh; the whole object is taken; once
    landed the same element is taken;
  - a secondary view (a custom feature's own view of its shape) edited to a
    slow shape builds in place as before: meshed there, no claim, drawn;
  - a picture saved while pending (Save Picture's call) waits for the mesh,
    the event loop running meanwhile, and shows the new shape unwashed --
    or, its wait run out first, the old picture unwashed: a file has no cue;
  - a colour written while pending, by the user or a script: the whole
    object's (ShapeAppearance) shows at once on the old picture, washed
    with it; per-face colours, whose count is the new shape's, wait for the
    landing -- the old face set is not touched (no turn over the edit's
    bound) and the old picture keeps the whole-object colour; after the
    landing the picture has the per-face colour;
  - deleting while pending leaves nothing pending and the process lives;
  - idle for a second while pending: no visual build is entered, nothing is
    painted, and no event-loop turn is longer than Box's in-place edit (the
    bounding-box traversals had re-entered the build, whose prologue touched
    the old picture's nodes: a redraw loop, 0.27 s a turn);
  - a claim that ends without its mesh (the helper killed,
    FC_TEST_PREMESH_CRASH_FACES) lands: nothing pending, red, unwashed;
  - an instanced compound [[P, S], [P moved]] edited to a new P keeps its old
    picture, washed, while the new leaf is pending, and lands instanced; a
    Link to it selected while pending shows no selection colour on its copy,
    and shows it once the compound lands.
A row about a pending rebuild is asserted only with the plate pending at its
probe and still pending after it; otherwise it is a FAIL of the setup ("FAIL
setup: ..."), never a claim about a landed picture. Colours are the mean of a
13-pixel square: one pixel of a plate of holes is as often an edge or a wall.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change: see the commit message.
"""
import os
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

# The row's clock. time.monotonic() ticks at 15.6 ms on Windows under Python
# 3.12: the edit's gap and its bound came out one tick apart, and the
# reference recapture as 0.000 s, so the claim was decided by where a tick
# fell (994)
clock = time.perf_counter

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "pending.FCStd")
VIEW = "a shape a view shows"
PREMESH = "a shape pre-meshed at an open"
RENDER = "User parameter:BaseApp/Preferences/View/Render"
HOLES = int(os.environ.get("GT_HOLES", "3000"))
MID_HOLES = int(os.environ.get("GT_MID_HOLES", "120"))
SMALL_HOLES = 30
CRASH = "FC_TEST_PREMESH_CRASH_FACES"
RED = (0.8, 0.1, 0.1)
BLUE = (0.1, 0.1, 0.8)
GREEN = (0.1, 0.8, 0.1)
GREEN2 = (0.2, 0.9, 0.2)
CAPTURE_ROOM = 1.5
# what the small box's edit in place counts for at least in the bound, seconds
BOX_LEAST = 0.06
# the turn's absolute ceiling, seconds: the ruled price of the forced
# recapture (0.2 s on this plate in two views) plus the hand-off (0.05 to
# 0.06 s profiled), with half again as room for load
CEILING = 0.40
# how long the edit's turns are watched for every view's first frame
FRAME_WATCH = 1.0

MAKER = r'''
import math
import FreeCAD, Part

HOLES = %d
MID_HOLES = %d
SMALL_HOLES = %d


def plate(holes, pitch, x=0.0):
    side = int(math.ceil(math.sqrt(holes)))
    size = pitch * (side + 1)
    # the first rows are left out: a strip of the face without holes, 80 mm high, where
    # the pictures are read. A tiled view of a small screen has 0.16 px a mm, and there
    # the holes' edges, once drawn, are all that is seen of the rest
    bare = 80.0
    V = FreeCAD.Vector
    wires = [Part.makePolygon([V(x, 0, 0), V(x + size, 0, 0), V(x + size, bare + size, 0),
                               V(x, bare + size, 0), V(x, 0, 0)])]
    for k in range(holes):
        circle = Part.Circle(V(x + pitch * (k %% side + 1),
                               bare + pitch * (k // side + 1), 0),
                             V(0, 0, 1), pitch * 0.3)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, 2))


doc = FreeCAD.newDocument("Pending")
p = doc.addObject("Part::Feature", "Plate")
p.Shape = plate(HOLES, 10.0)
m = doc.addObject("Part::Feature", "Mid")
m.Shape = plate(MID_HOLES, 10.0, -300.0)
b = doc.addObject("Part::Feature", "Box")
b.Shape = Part.makeBox(40, 40, 40, FreeCAD.Vector(-150, -150, 0))
doc.recompute()
doc.saveAs(%r)
# the new shapes the edits give, read in the GUI before anything is timed
for k, pitch in enumerate((10.01, 10.02, 10.03, 10.04, 10.05)):
    plate(HOLES, pitch).exportBrep(%r %% k)
# moved off the old one's place, so a picture can tell old from new
plate(HOLES, 10.06, 150.0).exportBrep(%r %% 5)
# the killed row's, and the instanced compound's old and new big leaves
for k, pitch in ((6, 10.07), (7, 10.08), (8, 10.09), (9, 10.10)):
    plate(HOLES, pitch).exportBrep(%r %% k)
plate(SMALL_HOLES, 10.0, -400.0).exportBrep(%r)
plate(MID_HOLES, 10.01, -300.0).exportBrep(%r)
Part.makeBox(41, 41, 41, FreeCAD.Vector(-150, -150, 0)).exportBrep(%r)
print("MADE")
'''

state = {"done": False}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = clock() + seconds
    while clock() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def calls():
    return dict(Part.meshServiceInfo().get("Calls", {}))


def brep(name):
    return os.path.join(OUT, name)


def make():
    script = os.path.join(OUT, "make_pending.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(MAKER % (HOLES, MID_HOLES, SMALL_HOLES, PATH, brep("plate-%d.brep"),
                         brep("plate-%d.brep"), brep("plate-%d.brep"), brep("small.brep"),
                         brep("mid.brep"),
                         brep("box.brep")))
    from freecad import hiddenprocess
    cmd = FreeCAD.ConfigGet("ExeName") + "Cmd"
    exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd + ".exe")
    if not os.path.exists(exe):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", cmd)
    proc = hiddenprocess.run([exe, script], capture_output=True, text=True, timeout=600)
    if not os.path.exists(PATH):
        raise RuntimeError("not made: rc %s %s" % (proc.returncode, proc.stderr[-400:]))


def edit(obj, shape, watch=1.5, stop=None):
    """Give the object a shape; the GUI thread's longest gap from the
    assignment over the next \\a watch seconds (or until \\a stop says so),
    and the mesh calls made meanwhile."""
    before = calls()
    t0 = clock()
    obj.Shape = shape
    longest = clock() - t0
    last = clock()
    end = last + watch
    while clock() < end and not (stop and stop()):
        QtWidgets.QApplication.processEvents()
        now = clock()
        longest = max(longest, now - last)
        last = now
        time.sleep(0.005)
    after = calls()
    return longest, {k: after.get(k, 0) - before.get(k, 0) for k in set(after) | set(before)}


class MeshRate:
    """What the program has learned a face takes to mesh, in ms, between two
    bounds. It is asked for by no script, but the rule is known
    (ViewProviderExt.cpp, noteMeshRate): of each mesh made in place for a
    view three tenths, of what it knew seven, held between 0.02 and 5; and
    meshServiceInfo() counts the time of the meshes. So whatever it knew
    before, some edits in place bring the two bounds together."""

    LEAST, MOST = 0.02, 5.0

    def __init__(self):
        self.low, self.high = self.LEAST, self.MOST

    def edit(self, obj, shape):
        """Give the object a shape, the mesh made in the assignment; False if
        it was not."""
        faces = len(shape.Faces)
        # a level's copy of the last shape may be meshing still, on a thread of its own:
        # a call is counted as it begins and its time as it ends
        def ended(info):
            return info["Here"] + info["Worker"]

        end = clock() + 5.0
        while clock() < end:
            before = Part.meshServiceInfo()
            if sum(before["Calls"].values()) <= ended(before):
                break
            pump(0.02)
        before = Part.meshServiceInfo()
        obj.Shape = shape
        after = Part.meshServiceInfo()

        if after["Calls"].get(VIEW, 0) - before["Calls"].get(VIEW, 0) != 1:
            return False
        ms = 1000.0 / faces * sum(after[k] - before[k] for k in ("Seconds", "HereSeconds"))
        # with the time of another mesh in it, it is an upper bound only
        alone = ended(after) - ended(before) == 1
        for name, rate in (("low", ms if alone else self.LEAST), ("high", ms)):
            rate = 0.7 * getattr(self, name) + 0.3 * rate
            setattr(self, name, min(max(rate, self.LEAST), self.MOST))
        return True

    def expected(self, faces):
        return self.low * faces, self.high * faces


def edit_timed(obj, shape, widgets, watch=FRAME_WATCH):
    """Give the object a shape and pump until every one of \\a widgets has
    painted after it (its first frame), the rebuild lands, or \\a watch
    seconds pass. The GUI thread's longest gap while the rebuild was still
    pending (the edit's own cost: the assignment -- the claim -- and the
    first frame's recapture) is kept apart from the gap of the turn in which
    it landed (the landing's build). Returns a dict: gap, assign (the
    assignment's own time), frame (the longest turn after it), painted
    (every widget painted), frame_after (when the last first paint came),
    landing_gap, landed_after (None if still pending), calls."""
    vp = obj.ViewObject
    counts = [PaintCount() for _ in widgets]
    for x, c in zip(widgets, counts):
        x.installEventFilter(c)
    before = calls()
    t0 = clock()
    obj.Shape = shape
    assign = clock() - t0
    out = {"gap": assign, "assign": assign, "frame": 0.0, "painted": False,
           "frame_after": None, "landing_gap": None, "landed_after": None}
    if not pending(vp):
        out["landing_gap"], out["landed_after"] = out["gap"], 0.0
    last = clock()
    end = last + watch
    while (out["landed_after"] is None and not out["painted"]
           and clock() < end):
        QtWidgets.QApplication.processEvents()
        now = clock()
        if widgets and all(c.n > 0 for c in counts):
            out["painted"], out["frame_after"] = True, now - t0
        if pending(vp):
            out["gap"] = max(out["gap"], now - last)
            out["frame"] = max(out["frame"], now - last)
        else:
            out["landing_gap"], out["landed_after"] = now - last, now - t0
        last = now
        time.sleep(0.005)
    for x, c in zip(widgets, counts):
        x.removeEventFilter(c)
    after = calls()
    out["calls"] = {k: after.get(k, 0) - before.get(k, 0) for k in set(after) | set(before)}
    return out


def settle_painted(widgets, watch=FRAME_WATCH):
    """The GUI thread's longest gap until every one of \\a widgets has
    painted (at most \\a watch seconds), and whether they all did."""
    counts = [PaintCount() for _ in widgets]
    for x, c in zip(widgets, counts):
        x.installEventFilter(c)
    longest = 0.0
    last = clock()
    end = last + watch
    painted = False
    while clock() < end and not painted:
        QtWidgets.QApplication.processEvents()
        now = clock()
        longest = max(longest, now - last)
        last = now
        painted = bool(widgets) and all(c.n > 0 for c in counts)
        time.sleep(0.005)
    for x, c in zip(widgets, counts):
        x.removeEventFilter(c)
    return longest, painted


def settle_gap(seconds):
    """The GUI thread's longest gap over the next \\a seconds."""
    longest = 0.0
    last = clock()
    end = last + seconds
    while clock() < end:
        QtWidgets.QApplication.processEvents()
        now = clock()
        longest = max(longest, now - last)
        last = now
        time.sleep(0.005)
    return longest


def land(obj, t0, limit=60.0):
    """Pump until the object's rebuild lands: (seconds from \\a t0, the
    longest gap of the turn it landed in)."""
    vp = obj.ViewObject
    last = clock()
    end = last + limit
    while pending(vp) and clock() < end:
        QtWidgets.QApplication.processEvents()
        now = clock()
        if not pending(vp):
            return now - t0, now - last
        last = now
        time.sleep(0.005)
    return (None, None) if pending(vp) else (clock() - t0, 0.0)


def need(obj, row, t0):
    """A row that is about a pending rebuild says so when there is none:
    a FAIL of the setup, not a claim about a landed picture."""
    if pending(obj.ViewObject):
        return True
    note("FAIL setup: %s -- %s was not pending %.3f s after its edit"
         % (row, obj.Name, clock() - t0))
    return False


class PaintCount(QtCore.QObject):
    """Paint events of the widgets it is installed on."""

    def __init__(self):
        super().__init__()
        self.n = 0

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Paint:
            self.n += 1
        return False


def gl_widget(view):
    """The widget the view draws in and takes the mouse on: its
    QGraphicsView's viewport."""
    try:
        return view.graphicsView().viewport()
    except Exception:
        return None


def image(view, path):
    """The frame on screen: the composited framebuffer, as it stands
    (wait=False -- waiting would wait for the pending rebuild itself). Not
    saveImage: a saved picture is a file, drawn without the cue."""
    view.saveRenderDump(path, source="framebuffer", wait=False)
    return QtGui.QImage(path)


def at(view, point):
    """The pixel position of a 3D point in a picture of the view, and in
    the view's own pick coordinates."""
    x, y = view.getPointOnViewport(point)
    return int(x), int(y)


def colour(img, xy, flip, r=3):
    """The mean colour of a (2r+1)-pixel square about xy, which lies in the plate's strip
    without holes: elsewhere a pixel is an edge or a wall as often as a face."""
    x, y = xy
    if flip:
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


def reddest(img, xy, flip, r=6):
    """The pixel most red over green in colour()'s square: a face's own colour,
    whatever share of the square is holes or edges."""
    x, y = xy
    if flip:
        y = img.height() - 1 - y
    if x - r < 0 or y - r < 0 or x + r >= img.width() or y + r >= img.height():
        return None
    square = (QtGui.QColor(img.pixel(i, j)) for j in range(y - r, y + r + 1)
              for i in range(x - r, x + r + 1))
    return max(((c.red(), c.green(), c.blue()) for c in square), key=lambda c: c[0] - c[1])


def darkest(img, xy, flip, r=3):
    """The darkest pixel's brightness within r of xy: an edge or a vertex
    drawn there is the darkest thing near it."""
    x, y = xy
    if flip:
        y = img.height() - 1 - y
    best = None
    for j in range(y - r, y + r + 1):
        for i in range(x - r, x + r + 1):
            if 0 <= i < img.width() and 0 <= j < img.height():
                c = QtGui.QColor(img.pixel(i, j))
                b = (c.red() + c.green() + c.blue()) / 3.0
                best = b if best is None else min(best, b)
    return best


def same(a, b, room=20):
    """Whether two colours are one: no channel further off than that"""
    return a is not None and b is not None and all(abs(p - q) <= room for p, q in zip(a, b))


def spread(c):
    return max(c) - min(c) if c else None


def brightness(c):
    return sum(c) / 3.0 if c else None


def pending(vp):
    try:
        return bool(vp.isRebuildPending())
    except AttributeError:
        return False


def viewport(view):
    widget = gl_widget(view)
    if widget is not None:
        return widget
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        name = w.metaObject().className()
        if ("Quarter" in name or "View3DInventorViewer" in name) and w.isVisible():
            return w
    return None


def mouse(w, typ, pos, button, buttons):
    p = QtCore.QPointF(pos[0], pos[1])
    QtWidgets.QApplication.sendEvent(
        w, QtGui.QMouseEvent(typ, p, w.mapToGlobal(p), button, buttons, QtCore.Qt.NoModifier))
    QtWidgets.QApplication.processEvents()


def box_select(w):
    FreeCADGui.runCommand("Std_BoxElementSelection")
    pump(0.2)
    a, b = (5, 5), (w.width() - 5, w.height() - 5)
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
    mouse(w, QtCore.QEvent.MouseMove, a, none, none)
    mouse(w, QtCore.QEvent.MouseButtonPress, a, left, left)
    mouse(w, QtCore.QEvent.MouseMove, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), none, left)
    mouse(w, QtCore.QEvent.MouseMove, b, none, left)
    mouse(w, QtCore.QEvent.MouseButtonRelease, b, left, none)
    pump(0.3)


def instanced_children(vp):
    """The children of the instanced face root next to the flat face set:
    more than 0 when the picture is the instanced build's."""
    from pivy import coin
    sa = coin.SoSearchAction()
    sa.setType(coin.SoType.fromName("SoBrepFaceSet"))
    sa.setInterest(coin.SoSearchAction.FIRST)
    sa.setSearchingAll(True)
    sa.apply(vp.RootNode)
    path = sa.getPath()
    if path is None:
        return -1
    parent = path.getNodeFromTail(1)
    index = parent.findChild(path.getTail())
    if index + 1 >= parent.getNumChildren():
        return -1
    return parent.getChild(index + 1).getNumChildren()


def selected_objects():
    out = {}
    for s in FreeCADGui.Selection.getSelectionEx("*"):
        out.setdefault(s.ObjectName, []).extend(s.SubElementNames)
    return out


def run():
    make()
    doc = FreeCAD.openDocument(PATH)
    pump(3.0)
    plate, mid, box = (doc.getObject(n) for n in ("Plate", "Mid", "Box"))
    plate.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=RED)
    gdoc = FreeCADGui.getDocument(doc.Name)
    view = gdoc.activeView()
    view.setAnimationEnabled(False)
    view.viewTop()
    view.fitAll()
    pump(1.0)
    shapes = [Part.read(brep("plate-%d.brep" % k)) for k in range(10)]
    small = Part.read(brep("small.brep"))
    mid_shape, box_shape = Part.read(brep("mid.brep")), Part.read(brep("box.brep"))
    # where the plate's face is looked at, picked and clicked: the middle of its strip
    # without holes
    centre = FreeCAD.Vector(plate.Shape.BoundBox.Center.x, 40.0, 2)
    xy = at(view, centre)

    # which way up: getPointOnViewport counts rows from the bottom (Coin's
    # viewport), a picture and a widget from the top. Not guessed from the
    # plate's colour: the plate lies across the view's middle, where a point
    # and its mirror are both plate, and the guess came out the other way --
    # every sample and every mouse position was mirrored, which the plate's
    # rows could not show and the instanced view (Pair above, its Link
    # mirror-placed below) did: the Link's selection colour was read off
    # Pair. Saved pictures (saveImage) the same way up.
    img0 = image(view, os.path.join(OUT, "before.png"))
    flip = True
    flip_file = True
    c0 = colour(img0, xy, flip)
    note("INFO plate pixel %s before any edit (flip %s)" % (c0, flip))
    # by its reddest pixel: the load may stand at the coarse level (no holes) or at
    # the exact mesh, whose holes show the background in a third of the square and
    # took the mean under the bound
    red0 = reddest(img0, xy, flip)
    check("the plate is drawn red before the edits", red0 and red0[0] > red0[1] + 60,
          "reddest %s, mean %s" % (red0, c0))

    # the baseline and the two that must look as today. What Mid's mesh is expected to
    # take is the program's own figure, learned from the meshes before it: 120 holes were
    # just under the setting's 100 ms on one computer, and over them beside a build. So
    # the setting is put by the figure, just over it and just under it
    render = FreeCAD.ParamGet(RENDER)
    render.SetInt("PendingRebuildClaimMs", 100000)
    rate = MeshRate()
    in_place = 0
    for _ in range(16):
        in_place += rate.edit(mid, Part.read(brep("mid.brep")))
        pump(0.1)
    check("below the setting every edit of Mid is meshed in place", in_place == 16,
          "%d of 16" % in_place)
    faces = len(mid_shape.Faces)
    low, high = rate.expected(faces)
    over = int(high * 1.1) + 2
    render.SetInt("PendingRebuildClaimMs", over)
    mid_gap, mid_calls = edit(mid, mid_shape)
    box_gap, box_calls = edit(box, box_shape)
    note("INFO Mid's edit: gap %.3f s, calls %s; Box's: gap %.3f s, calls %s"
         % (mid_gap, mid_calls, box_gap, box_calls))
    check("Mid's edit (just under the claim threshold) meshed in place, as today",
          mid_calls.get(VIEW, 0) >= 1 and mid_calls.get(PREMESH, 0) == 0,
          "%d faces expected to take %.0f to %.0f ms, the setting %d; %s"
          % (faces, low, high, over, mid_calls))
    check("Box's edit meshed in place, as today",
          box_calls.get(PREMESH, 0) == 0, box_calls)
    check("neither went pending", not pending(mid.ViewObject) and not pending(box.ViewObject))

    # and the same edit just over the threshold is handed over. The last one in place has
    # moved the figure, not followed: after eight more it is 2 % of it
    render.SetInt("PendingRebuildClaimMs", 100000)
    for _ in range(8):
        rate.edit(mid, Part.read(brep("mid.brep")))
        pump(0.1)
    low, high = rate.expected(faces)
    under = max(1, int(low * 0.9) - 2)
    render.SetInt("PendingRebuildClaimMs", under)
    before = calls()
    t_mid = clock()
    mid.Shape = Part.read(brep("mid.brep"))
    went = pending(mid.ViewObject)
    land(mid, t_mid)
    after = calls()
    check("Mid's edit just over the claim threshold goes pending, meshed by the workers",
          went and after.get(PREMESH, 0) > before.get(PREMESH, 0)
          and after.get(VIEW, 0) == before.get(VIEW, 0),
          "%d faces expected to take %.0f to %.0f ms, the setting %d; pending %s, before %s, "
          "after %s" % (faces, low, high, under, went, before, after))
    render.RemInt("PendingRebuildClaimMs")

    # a second view of the document, tiled beside the first
    area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
    FreeCADGui.runCommand("Std_ViewCreate", 0)
    pump(0.5)
    area.setViewMode(QtWidgets.QMdiArea.SubWindowView)
    area.tileSubWindows()
    pump(0.5)
    views = gdoc.mdiViewsOfType("Gui::View3DInventor")
    for v in views:
        v.setAnimationEnabled(False)
        v.viewTop()
        v.fitAll()
    pump(1.0)
    view = gdoc.activeView()
    xy = at(view, centre)
    img_t = image(view, os.path.join(OUT, "before-tiled.png"))
    c0 = colour(img_t, xy, flip)
    note("INFO each view %d x %d, 100 mm are %d px" % (img_t.width(), img_t.height(),
         at(view, centre + FreeCAD.Vector(100, 0, 0))[0] - xy[0]))
    check("setup: beside its holes the plate is seen red before the edits",
          c0 and c0[0] > c0[1] + 60, c0)
    # an edge (the middle of the plate's outer top edge) and a vertex (its
    # corner), judged after a pending round as the faces are: the wash makes
    # them see-through, and the landing must make them opaque again
    pb = plate.Shape.BoundBox
    exy = at(view, FreeCAD.Vector(pb.XMin + pb.XLength / 2, pb.YMin, pb.ZMax))
    vxy = at(view, FreeCAD.Vector(pb.XMin, pb.YMin, pb.ZMax))
    e0, v0 = darkest(img_t, exy, flip), darkest(img_t, vxy, flip)
    note("INFO edge and vertex before the edits: darkest %.0f and %.0f" % (e0, v0))

    # one forced recapture of the old picture, timed: the edit's first
    # frame redraws the old plate under the forced unpickable style, which
    # the render cache bakes into what it captured, so it rebuilds the
    # plate's vertex caches and uploads them in every view -- the same work
    # as the root's forceUnpickable turned on here, the plate resident and
    # nothing meshed, settled until both views have painted
    widgets = [x for x in (gl_widget(v) for v in views) if x is not None]
    # the Selectable toggle, for comparison only: it rebuilds no vertex
    # cache, so it is not the edit's work
    plate.ViewObject.Selectable = False
    sel_gap = settle_gap(0.5)
    plate.ViewObject.Selectable = True
    sel_back = settle_gap(0.5)
    force = plate.ViewObject.RootNode.getField("forceUnpickable")
    if force is not None:
        force.set("TRUE")
        capture_gap, capture_painted = settle_painted(widgets)
        force.set("FALSE")
        capture_back, back_painted = settle_painted(widgets)
    else:
        # a build before the step has no forced style: the toggle stands in
        note("INFO no forceUnpickable field: the Selectable toggle stands in for the reference")
        capture_gap, capture_back, capture_painted, back_painted = sel_gap, sel_back, False, False
    note("INFO one forced recapture of the resident plate in %d views (forceUnpickable on,"
         " then off): %.3f s, %.3f s, painted %s %s; the Selectable toggle (no vertex"
         " rebuild): %.3f s, %.3f s"
         % (len(widgets), capture_gap, capture_back, capture_painted, back_painted,
            sel_gap, sel_back))
    check("the reference recapture painted every view", capture_painted and len(widgets) == 2,
          "%d views, painted %s" % (len(widgets), capture_painted))

    # the slow edit
    FreeCADGui.Selection.clearSelection()
    t_edit = clock()
    timed = edit_timed(plate, shapes[0], widgets)
    made = timed["calls"]
    early = None
    if need(plate, "the picture before the wash delay", t_edit):
        early = colour(image(view, os.path.join(OUT, "early.png")), xy, flip)
    pump(max(0.0, 0.45 - (clock() - t_edit)))
    washed = None

    def is_washed(w):
        return (w is not None and spread(w) < 0.5 * spread(c0)
                and sum(abs(x - y) for x, y in zip(w, c0)) > 30)

    if need(plate, "the picture after the wash delay", t_edit):
        # each view washes in a paint of its own, which beside other work comes later: two
        # seconds are waited for both, and the idle watch below begins after them
        while True:
            washed = [colour(image(v, os.path.join(OUT, "washed-%d.png" % k)), at(v, centre), flip)
                      for k, v in enumerate(views)]
            looked = clock() - t_edit
            if (all(is_washed(w) for w in washed) or looked > 2.45
                    or not pending(plate.ViewObject)):
                break
            pump(0.05)
        note("INFO the wash was looked for until %.3f s after the edit" % looked)
    still = pending(plate.ViewObject)
    note("INFO plate pixel %s before, %s early, %s after the wash delay; pending then %s"
         % (c0, early, washed, still))
    # what was handed off holds the GUI thread for one forced recapture of
    # the old picture (the forced unpickable style, baked by the render
    # cache: the price of a browser that picks from the stream knowing it
    # at once) and the edit's own work, which an in-place edit of Box
    # bounds -- both measured in this run, so load moves the bound with
    # them -- with half again as room. A mesh made here is seconds (4.4 s
    # and 8.8 s before this step on this plate) and fails it by more than
    # ten times.
    # Box's part has a floor: it went from 0.061 s to 0.038 as its edit got
    # faster (2026-12-26), and the bound fell with it on what had not changed.
    bound = CAPTURE_ROOM * (capture_gap + max(BOX_LEAST, box_gap))
    note("INFO the edit's gap while pending %.3f s (Mid's in-place edit %.3f s, Box's %.3f s);"
         " landed %s s after the edit%s"
         % (timed["gap"], mid_gap, box_gap,
            "%.3f" % timed["landed_after"] if timed["landed_after"] is not None else "not yet",
            ", landing gap %.3f s" % timed["landing_gap"] if timed["landing_gap"] is not None
            else ""))
    note("INFO the edit's turn %.3f s: the hand-off (assignment) %.3f s, the longest turn"
         " after it %.3f s; every view painted %s%s; reference: forced recapture %.3f s,"
         " Box's in-place edit %.3f s"
         % (timed["gap"], timed["assign"], timed["frame"], timed["painted"],
            " at %.3f s" % timed["frame_after"] if timed["frame_after"] is not None else "",
            capture_gap, box_gap))
    check("the edit's first frame was judged: every view painted within the watch, or it"
          " landed", timed["painted"] or timed["landed_after"] is not None,
          "painted %s, landed %s" % (timed["painted"], timed["landed_after"]))
    held = [(timed["gap"], bound)]  # judged once it has landed, by the best of three
    check("the edit's turn is under the ruled price with room (%.2f s: the 0.2 s recapture"
          " and the hand-off, half again)" % CEILING, timed["gap"] < CEILING,
          "gap %.3f s" % timed["gap"])
    check("the edit claimed its mesh and made none on the GUI thread",
          made.get(VIEW, 0) == 0 and made.get(PREMESH, 0) >= 1, "calls %s" % made)
    if early is not None:
        check("before the wash delay the old picture is shown unwashed",
              c0 is not None and abs(spread(early) - spread(c0)) < 25,
              "%s against %s" % (early, c0))
    if washed is not None:
        img_w = QtGui.QImage(os.path.join(OUT, "washed-0.png"))
        note("INFO edge and vertex while washed: darkest %.0f and %.0f"
             % (darkest(img_w, exy, flip), darkest(img_w, vxy, flip)))
        check("after the wash delay the old picture is washed in both views",
              len(washed) == 2 and all(is_washed(w) for w in washed),
              "%s against %s" % (washed, c0))

    def edges_again(name, limit=10.0):
        """The darkest at the edge and at the vertex, once they are as dark as before or
        after 10 s: a picture just landed has the edges paler for a second or two, until
        its finer level is there"""
        end = clock() + limit
        while True:
            img = image(view, os.path.join(OUT, name))
            now = darkest(img, exy, flip), darkest(img, vxy, flip)
            if clock() > end or (now[0] <= e0 + 10 and now[1] <= v0 + 10):
                return now
            pump(0.3)

    # idle while pending: no rebuild is re-entered, nothing is painted, and
    # no turn is long -- the bounding-box traversals asked the build again
    # and its prologue touched the old picture's nodes, a redraw loop
    # a settle first: the wash's own frame and the pictures' are not idle
    pump(0.3)

    # The rows below need the plate still pending, and how long it stays so
    # is the machine's: where the GUI thread is not held its pooled fill
    # lands sooner (4.6-5.0 s on an Intel laptop with nothing blocking it,
    # against the 5-6.5 s the rows were written on), and the probes came
    # after the landing ("FAIL setup: ... was not pending 4.6 s after its
    # edit"). A plate found landed is given a fresh copy of its shape -- a
    # new TShape, no mesh -- and is pending again, past its wash delay,
    # before the row runs. Four times at most: a plate that lands every time is a
    # setup to report, not to chase.
    rearmed = []

    def armed(row):
        nonlocal t_edit
        if pending(plate.ViewObject) or len(rearmed) >= 4:
            return
        rearmed.append(row)
        t_edit = clock()
        edit(plate, shapes[0].copy(), watch=0.05)
        pump(0.6)
        note("INFO %s: the plate had landed; given a fresh copy of its shape, pending %s"
             % (row, pending(plate.ViewObject)))

    # looked at again and again while it is pending, and by no precise timer: on Windows
    # each start and end of one asks for the resolution of the computer's timer, and with
    # other programs asking too that call held the window for half a second (register 1230)
    armed("the tick while pending")
    if need(plate, "the tick while pending", t_edit):
        ticks_by = [t for t in QtWidgets.QApplication.instance().findChildren(QtCore.QTimer)
                    if t.objectName() == "PendingRebuildTick"]
        check("one timer looks whether the rebuild can land, and it is there",
              len(ticks_by) == 1, len(ticks_by))
        check("it is a coarse one", ticks_by
              and ticks_by[0].timerType() == QtCore.Qt.TimerType.CoarseTimer,
              [t.timerType() for t in ticks_by])

    # A redraw loop shows in some 40 turns. The plate may land before them, so
    # they are gathered over as many fresh copies of its shape as it takes.
    longest, watched, turns, paints, builds, seen = 0.0, 0.0, 0, 0, 0, 0
    for _ in range(6):
        armed("idle while pending")
        if not need(plate, "idle while pending", t_edit):
            break
        painted = PaintCount()
        widgets = [x for x in (gl_widget(v) for v in views) if x is not None]
        seen = len(widgets)
        for x in widgets:
            x.installEventFilter(painted)
        builds0 = FreeCADGui.visualBuildStats()["count"]
        here, counted = 0.0, 0
        entered = []  # when each visual build was
        begun = last = clock()
        while clock() < begun + 1.0:
            QtWidgets.QApplication.processEvents()
            now = clock()
            if not pending(plate.ViewObject):
                # landed, and that turn was the landing's; so is the one build
                # it is filled by, on the pool for 0.05 to 0.15 s before it
                if entered and entered[-1] > here - 0.3:
                    entered.pop()
                break
            longest = max(longest, now - last)
            here = now - begun
            turns += 1
            entered += [here] * (FreeCADGui.visualBuildStats()["count"] - builds0
                                 - len(entered))
            counted = painted.n
            last = now
            time.sleep(0.005)
        for x in widgets:
            x.removeEventFilter(painted)
        watched += here
        builds += len(entered)
        paints += counted
        if turns >= 40:
            break
    if turns < 40:
        note("FAIL setup: idle while pending -- %d turns only, in %.3f s" % (turns, watched))
    else:
        note("INFO idle for %.2f s while pending, %d turns: %d visual builds entered, %d paints"
             " over %d views, longest turn %.3f s (Box's in-place edit %.3f s)"
             % (watched, turns, builds, paints, seen, longest, box_gap))
        check("idle while pending: no visual build is entered", builds == 0, "%d builds" % builds)
        check("idle while pending: nothing is painted", paints == 0 and seen > 0,
              "%d paints, %d views watched" % (paints, seen))
        check("idle while pending: no turn longer than Box's in-place edit",
              longest <= max(0.05, box_gap), "longest %.3f s, Box's %.3f s" % (longest, box_gap))

    # unpickable while pending: each row is asserted only with the plate
    # pending at its probe and still pending after it
    def probe(row, act, cond, detail):
        armed(row)
        if not need(plate, row, t_edit):
            return
        got = act()
        if not pending(plate.ViewObject) and len(rearmed) < 4:
            # landed during the probe: what it saw may be the landed
            # picture's, so it is run again on a plate pending throughout
            note("INFO %s: the plate landed during the probe; run again" % row)
            armed(row + " (again)")
            if not need(plate, row, t_edit):
                return
            got = act()
        if need(plate, row + " (after the probe)", t_edit):
            check(row, cond(got), detail(got))

    w = viewport(view)
    probe("a pick on the pending picture finds nothing",
          lambda: view.getObjectInfo(xy),
          lambda info: not info or info.get("Object") != "Plate", lambda info: info)
    if w is not None:
        # the view's pixel in Qt's units, which the pointer goes by
        ratio = w.devicePixelRatioF()
        wx = xy[0] / ratio
        wy = xy[1] / ratio if not flip else w.height() - (1 + xy[1]) / ratio

        def hover():
            mouse(w, QtCore.QEvent.MouseMove, (wx, wy), QtCore.Qt.NoButton,
                  QtCore.Qt.NoButton)
            pump(0.2)
            return FreeCADGui.Selection.getPreselection().ObjectName

        def click():
            mouse(w, QtCore.QEvent.MouseButtonPress, (wx, wy), QtCore.Qt.LeftButton,
                  QtCore.Qt.LeftButton)
            mouse(w, QtCore.QEvent.MouseButtonRelease, (wx, wy), QtCore.Qt.LeftButton,
                  QtCore.Qt.NoButton)
            pump(0.2)
            return selected_objects()

        def boxed():
            FreeCADGui.Selection.clearSelection()
            box_select(w)
            return selected_objects()

        probe("the mouse over it preselects nothing", hover, lambda n: not n, lambda n: n)
        probe("a click on it selects nothing", click, lambda sel: "Plate" not in sel,
              lambda sel: sel)
        probe("a box selection takes the others' elements and none of Plate's", boxed,
              lambda sel: "Plate" not in sel and ("Box" in sel or "Mid" in sel),
              lambda sel: "selected %s" % sorted(sel))
        # the pointer off the plate, so no preselection is in the pictures after
        mouse(w, QtCore.QEvent.MouseMove, (2, 2), QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    else:
        check("the viewer widget was found", False)
    FreeCADGui.Selection.clearSelection()

    def from_tree():
        FreeCADGui.Selection.addSelection(doc.Name, "Plate")
        pump(0.2)
        return (selected_objects(),
                colour(image(view, os.path.join(OUT, "tree-selected.png")), xy, flip))

    def element():
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, "Plate", "Face3")
        pump(0.1)
        got = selected_objects()
        FreeCADGui.Selection.clearSelection()
        return got

    # an element named while pending -- a remote viewer's pick, a script --
    # is of the old mesh: refused where it enters the selection
    probe("an element of the pending Plate (Face3) is refused by the selection", element,
          lambda got: "Plate" not in got, lambda got: "selection %s" % got)

    tree = {}
    probe("the tree selects Plate while pending, and no selection colour is drawn on it",
          lambda: tree.update(got=from_tree()) or tree["got"],
          lambda got: "Plate" in got[0] and got[1] is not None
          and spread(got[1]) < 0.5 * spread(c0),
          lambda got: "%s, pixel %s" % got)
    tree_col = tree["got"][1] if "got" in tree else None

    # landing
    landed_after, landing_gap = land(plate, t_edit)
    note("INFO the plate landed %s s after its edit%s"
         % ("%.3f" % landed_after if landed_after is not None else "never",
            ", the landing's turn %.3f s" % landing_gap if landing_gap is not None else ""))
    pump(0.5)
    landed = colour(image(view, os.path.join(OUT, "landed.png")), xy, flip)
    info = view.getObjectInfo(xy)
    check("the mesh landed", not pending(plate.ViewObject))
    check("after landing a pick names a face of Plate",
          bool(info) and info.get("Object") == "Plate"
          and str(info.get("Component", "")).startswith("Face"), info)
    if tree_col is None:
        note("FAIL setup: after landing the still-selected Plate shows its selection"
             " -- it was never selected while pending")
    else:
        check("after landing the still-selected Plate shows its selection",
              landed is not None and "Plate" in selected_objects()
              and spread(landed) > spread(tree_col) + 25 and landed[1] > landed[0],
              "%s (pending %s)" % (landed, tree_col))
    # and the same element once landed is taken
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Plate", "Face3")
    pump(0.1)
    taken = selected_objects()
    check("after landing an element of Plate (Face3) is taken by the selection",
          "Face3" in taken.get("Plate", []), "selection %s" % taken)
    FreeCADGui.Selection.clearSelection()

    # the control for the mouse rows: the same hover and click on the landed
    # plate do reach it, so their "nothing" while pending is the cue's
    FreeCADGui.Selection.clearSelection()
    if w is not None:
        mouse(w, QtCore.QEvent.MouseMove, (2, 2), QtCore.Qt.NoButton, QtCore.Qt.NoButton)
        pump(0.1)
        hovered = hover()
        clicked = click()
        check("control: after landing the same hover preselects Plate and the click selects it",
              hovered == "Plate" and "Plate" in clicked, "preselected %r, selected %s"
              % (hovered, clicked))
        mouse(w, QtCore.QEvent.MouseMove, (2, 2), QtCore.Qt.NoButton, QtCore.Qt.NoButton)
        FreeCADGui.Selection.clearSelection()
    pump(0.3)
    img_l = image(view, os.path.join(OUT, "landed-plain.png"))
    plain = colour(img_l, xy, flip)
    check("after landing the picture is red again", plain and plain[0] > plain[1] + 60, plain)
    e1, v1 = edges_again("landed-plain.png")
    check("after landing the edges and vertices are as opaque as before",
          abs(e1 - e0) <= 25 and abs(v1 - v0) <= 25,
          "edge %.0f (before %.0f), vertex %.0f (before %.0f)" % (e1, e0, v1, v0))

    # The edit's gap against its bound, both a few hundredths of a second: one
    # pair is the neighbours' as much as the program's. The best of three before
    # it says no
    while held[-1][0] >= held[-1][1] and len(held) < 3 and force is not None:
        pump(1.0)
        box_again, _made = edit(box, box.Shape.copy())
        force.set("TRUE")
        capture_again, _painted = settle_painted(widgets)
        force.set("FALSE")
        settle_painted(widgets)
        t_edit = clock()
        again = edit_timed(plate, shapes[0].copy(), widgets)
        held.append((again["gap"], CAPTURE_ROOM * (capture_again + max(BOX_LEAST, box_again))))
        land(plate, t_edit)
    check("the GUI thread was not held by the edit (its gap before the landing under 1.5 x"
          " one forced recapture of the old picture plus Box's in-place edit)",
          any(gap < limit for gap, limit in held),
          ", ".join("gap %.3f s, bound %.3f s" % pair for pair in held)
          + "; first %.1f x (forced recapture %.3f s + Box's %.3f s)"
          % (CAPTURE_ROOM, capture_gap, box_gap))

    # undone while pending: the old picture is the right one again
    doc.openTransaction("edit")
    t_edit = clock()
    edit(plate, shapes[1], watch=0.05)
    doc.commitTransaction()
    if need(plate, "an undo while pending", t_edit):
        doc.undo()
        pump(0.45)
        img_u = image(view, os.path.join(OUT, "undone.png"))
        undone = colour(img_u, xy, flip)
        while not same(undone, c0) and clock() - t_edit < 10.0:  # a paint late beside other work
            pump(0.2)
            undone = colour(image(view, os.path.join(OUT, "undone.png")), xy, flip)
        e2, v2 = edges_again("undone.png")
        check("after an undo while pending the edges and vertices are as opaque as before",
              abs(e2 - e0) <= 25 and abs(v2 - v0) <= 25,
              "edge %.0f (before %.0f), vertex %.0f (before %.0f)" % (e2, e0, v2, v0))
        check("an undo while pending: the old shape back, nothing pending, nothing washed",
              not pending(plate.ViewObject) and same(undone, c0),
              "pending %s, pixel %s, before the edits %s"
              % (pending(plate.ViewObject), undone, c0))
    land(plate, t_edit)

    # superseded
    t_edit = clock()
    edit(plate, shapes[1].copy(), watch=0.1)  # (its own may be meshed by now)
    if need(plate, "a second edit during the pending", t_edit):
        edit(plate, shapes[2], watch=0.1)
        land(plate, t_edit)
        pump(0.5)
        vb = (plate.ViewObject.getBoundingBox()
              if hasattr(plate.ViewObject, "getBoundingBox") else None)
        sb = shapes[2].BoundBox
        check("a second edit during the pending supersedes the first",
              vb is not None and abs(vb.XLength - sb.XLength) < 0.5
              and not pending(plate.ViewObject), "visual %s, shape %s" % (vb, sb))
    land(plate, t_edit)

    # saved while pending: the thumbnail
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("SaveThumbnail", True)
    t_edit = clock()
    edit(plate, shapes[3], watch=0.45)
    saving = need(plate, "the thumbnail of a save while pending", t_edit)
    path2 = os.path.join(OUT, "saved-pending.FCStd")
    doc.saveAs(path2)
    thumb = None
    with zipfile.ZipFile(path2) as z:
        names = [n for n in z.namelist() if n.lower().startswith("thumbnails/")]
        if names:
            data = z.read(names[0])
            thumb = QtGui.QImage.fromData(data)
            thumb.save(os.path.join(OUT, "thumbnail.png"))
    reds = 0
    if thumb is not None and not thumb.isNull():
        for y in range(0, thumb.height(), 2):
            for x in range(0, thumb.width(), 2):
                c = QtGui.QColor(thumb.pixel(x, y))
                if c.red() > c.green() + 60 and c.red() > c.blue() + 60:
                    reds += 1
    if saving:
        check("the thumbnail of a save while pending has no wash (the plate drawn red)",
              reds > 50, "red pixels %d" % reds)

    # selected in the tree and the selection removed again, both while
    # pending: nothing of it is shown at the landing. By an edit of its own: the save above
    # may have taken longer than its plate was pending
    land(plate, t_edit)
    t_edit = clock()
    edit(plate, shapes[3].copy(), watch=0.1)
    if need(plate, "a selection removed in the tree while pending", t_edit):
        FreeCADGui.Selection.addSelection(doc.Name, "Plate")
        pump(0.1)
        FreeCADGui.Selection.removeSelection(doc.Name, "Plate")
        pump(0.1)
        if need(plate, "a selection removed in the tree while pending (after it)", t_edit):
            land(plate, t_edit)
            pump(0.5)
            gone = colour(image(view, os.path.join(OUT, "removed-landed.png")), xy, flip)
            check("a selection removed in the tree while pending is not shown at the landing",
                  not pending(plate.ViewObject) and gone and gone[0] > gone[1] + 60
                  and "Plate" not in selected_objects(), "pixel %s, selection %s"
                  % (gone, selected_objects()))

    # Save Picture while pending: it waits for the mesh, the window
    # responsive meanwhile, and pictures the new shape unwashed
    land(plate, t_edit)
    old_only = at(view, FreeCAD.Vector(75.0, 40.0, 2))
    pump(0.5)
    path3 = os.path.join(OUT, "saved-before.png")
    view.saveImage(path3, 0, 0, "#ffffff")
    pic = QtGui.QImage(path3)
    face, was = colour(pic, xy, flip_file), colour(pic, old_only, flip_file)
    check("setup: a picture saved before the edit shows the plate at both places",
          same(face, was) and face[0] > face[1] + 60, "%s and %s" % (face, was))
    t_edit = clock()
    edit(plate, shapes[5], watch=0.45)
    if need(plate, "a picture saved while pending", t_edit):
        ticks = []
        beat = QtCore.QTimer()
        beat.timeout.connect(lambda: ticks.append(clock()))
        beat.start(50)
        t_save = clock()
        path3 = os.path.join(OUT, "saved-picture.png")
        view.saveImage(path3, 0, 0, "#ffffff")
        took = clock() - t_save
        beat.stop()
        pic = QtGui.QImage(path3)
        new_c = colour(pic, xy, flip_file)
        old_c = colour(pic, old_only, flip_file)
        longest = max([b - a for a, b in zip([t_save] + ticks, ticks + [t_save + took])])
        note("INFO the picture saved while pending took %.3f s, %d beats, longest beat gap"
             " %.3f s; centre %s, old-only place %s" % (took, len(ticks), longest, new_c, old_c))
        if not pending(plate.ViewObject):
            check("a picture saved while pending shows the new shape, unwashed",
                  same(new_c, face) and same(old_c, (255, 255, 255)),
                  "the plate's face %s, before the edit %s; where the old shape alone was %s"
                  % (new_c, face, old_c))
        else:
            # the wait ran out before the mesh landed (a loaded box): the
            # file still has no cue -- the old picture, unwashed
            check("a picture saved while pending, its wait run out, shows the old picture"
                  " unwashed", same(new_c, face) and same(old_c, face),
                  "%s and %s, before the edit %s" % (new_c, old_c, face))
        # 1 s, not 0.5: where the picture's own frame is read back, the window waits for the
        # card, on an Intel UHD 770 with Direct3D 11 for 0.5 s in one save of three (register
        # 1690, after the release); a window that stands still for the mesh waits seconds
        check("the window stays responsive while the picture waits",
              took < 1.0 or longest < 1.0, "took %.3f s, longest beat gap %.3f s"
              % (took, longest))

    # a claim that ends without its mesh (the helper killed): the build
    # goes on, in place as before step 2, nothing left pending or washed
    land(plate, t_edit)
    died0 = Part.meshServiceInfo().get("Died", 0)
    os.environ[CRASH] = str(len(shapes[6].Faces))
    t_edit = clock()
    try:
        # pending asked at once: the helper dies within a turn or two
        plate.Shape = shapes[6]
        went = pending(plate.ViewObject)
        landed_after, _ = land(plate, t_edit)
    finally:
        os.environ.pop(CRASH, None)
    pump(0.5)
    died = Part.meshServiceInfo().get("Died", 0) - died0
    # judged Shaded: at this scale the plate's hole edges are under two
    # pixels apart, and a mesh made by the level builds (this one's: its
    # helper died) draws them where the view's own mesh does not -- the
    # patch reads near black with edges and red without (diag10: 116 vs 190
    # red at a third of the scale)
    plate.ViewObject.DisplayMode = "Shaded"
    pump(0.5)
    killed = colour(image(view, os.path.join(OUT, "killed.png")), xy, flip)
    plate.ViewObject.DisplayMode = "Flat Lines"
    pump(0.3)
    if not went:
        note("FAIL setup: a claim that ends without its mesh -- Plate was not pending after"
             " its edit")
    else:
        # One at least: a second helper may take up a level's copy of the same
        # shape before the edit has landed, and dies of the same variable
        check("a claim that ends without its mesh (helper killed) lands: nothing pending,"
              " the picture red and unwashed", died >= 1 and landed_after is not None
              and not pending(plate.ViewObject) and killed and killed[0] > killed[1] + 60,
              "died %d, landed after %s s, pixel %s" % (died, landed_after, killed))

    # a colour written while pending, by the user or a script: a whole-object
    # colour shows at once on the old picture, washed with it (the cue
    # kept); per-face colours, whose count is the new shape's, wait for the
    # landing -- the old face set is not touched, which made the render
    # cache rebuild every triangle of the old picture; after the landing the
    # picture has them
    land(plate, t_edit)
    # judged Shaded, as the killed claim above is: the hole edges drawn in
    # Flat Lines read the patch near black
    plate.ViewObject.DisplayMode = "Shaded"
    pump(0.5)
    # the same blue on the resident plate, unwashed: what the washed one is
    # judged against
    plate.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=BLUE)
    pump(0.5)
    blue0 = colour(image(view, os.path.join(OUT, "blue-resident.png")), xy, flip)
    plate.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=RED)
    pump(0.5)
    t_edit = clock()
    # a copy: no mesh on it, so the edit claims one and goes pending; washed
    # by the time it returns
    edit(plate, shapes[3].copy(), watch=0.45)
    if need(plate, "a colour written while pending", t_edit):
        plate.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=BLUE)
        pump(0.2)
        blue = colour(image(view, os.path.join(OUT, "blue-pending.png")), xy, flip)
        nfaces = len(plate.Shape.Faces)
        t_w = clock()
        # per face, and not one colour for all (which is the whole object's)
        plate.ViewObject.DiffuseColor = [GREEN if k % 2 else GREEN2 for k in range(nfaces)]
        face_gap = max(clock() - t_w, settle_gap(0.3))
        still = pending(plate.ViewObject)
        green_early = colour(image(view, os.path.join(OUT, "green-pending.png")), xy, flip)
        landed_after, _ = land(plate, t_edit)
        pump(0.5)
        green = colour(image(view, os.path.join(OUT, "green-landed.png")), xy, flip)
        note("INFO colour written while pending: whole-object blue %s (resident, unwashed %s),"
             " after per-face greens (%d faces, write turn %.3f s) %s, still pending %s;"
             " landed after %s s: %s"
             % (blue, blue0, nfaces, face_gap, green_early, still, landed_after, green))
        check("a whole-object colour written while pending shows at once on the old picture,"
              " washed", blue is not None and blue0 is not None and blue[2] > blue[0] + 10
              and spread(blue) < 0.5 * spread(blue0), "%s (unwashed %s)" % (blue, blue0))
        check("per-face colours written while pending wait for the landing: no long turn, the"
              " old picture keeps the whole-object colour", still and face_gap < bound
              and green_early is not None and green_early[2] > green_early[1],
              "turn %.3f s (bound %.3f s), pixel %s, pending %s"
              % (face_gap, bound, green_early, still))
        check("after the landing the picture has the per-face colour written while pending",
              landed_after is not None and green is not None and green[1] > green[0] + 40
              and green[1] > green[2] + 40, "landed %s, pixel %s" % (landed_after, green))
        # back to red for what follows
        plate.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=RED)
        pump(0.3)
    plate.ViewObject.DisplayMode = "Flat Lines"
    pump(0.3)

    # deleted while pending
    land(plate, t_edit)
    t_edit = clock()
    # a shape not meshed before: shapes[0]'s mesh is resident and would land at once
    edit(plate, shapes[4], watch=0.45)
    if need(plate, "deleting while pending", t_edit):
        doc.removeObject("Plate")
        pump(2.0)
        check("deleting while pending leaves the process alive and the other views as they"
              " were", not pending(mid.ViewObject) and not pending(box.ViewObject))

    # an instanced compound, [[P, S], [P moved]], edited to a new P: its old
    # picture is kept, washed, until the new leaf lands
    idoc = FreeCAD.newDocument("Instanced")
    pair = idoc.addObject("Part::Feature", "Pair")

    def compound(big):
        return Part.makeCompound([Part.makeCompound([big, small]),
                                  Part.makeCompound([big.translated(FreeCAD.Vector(0, 0, 10))])])

    pair.Shape = compound(shapes[7])
    # a Link to it beside it: the Link draws the compound's own nodes
    link = idoc.addObject("App::Link", "PairLink")
    link.LinkedObject = pair
    link.Placement.Base = FreeCAD.Vector(0, -800, 0)
    idoc.recompute()
    pump(0.5)
    land(pair, clock())
    iview = FreeCADGui.getDocument(idoc.Name).activeView()
    iview.setAnimationEnabled(False)
    iview.viewTop()
    iview.fitAll()
    pump(1.0)
    pair.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=RED)
    # colours judged Shaded: the instanced leaves draw their hole edges at
    # this scale, the flat build does not -- the faces the same, the patch
    # read near black with edges (both before and after this step)
    pair.ViewObject.DisplayMode = "Shaded"
    pump(0.5)
    ixy = at(iview, FreeCAD.Vector(shapes[7].BoundBox.Center.x, 40.0, 12))
    lxy = at(iview, FreeCAD.Vector(shapes[7].BoundBox.Center.x, 40.0 - 800, 12))
    i0 = colour(image(iview, os.path.join(OUT, "instanced-before.png")), ixy, flip)
    ibg = colour(image(iview, os.path.join(OUT, "instanced-bg.png")), (8, ixy[1]), flip)
    roots = instanced_children(pair.ViewObject)
    note("INFO instanced compound before its edit: pixel %s, instanced children %s"
         % (i0, roots))
    if roots <= 0:
        note("FAIL setup: an instanced compound's old picture -- it was not built instanced")
    else:
        t_edit = clock()
        edit(pair, compound(shapes[8]), watch=0.45)
        if need(pair, "an instanced compound's old picture kept while pending", t_edit):
            # its wash too is waited for, two seconds at most
            while True:
                ip = colour(image(iview, os.path.join(OUT, "instanced-pending.png")), ixy, flip)
                if (ip is None or i0 is None or sum(abs(a - b) for a, b in zip(ip, i0)) > 30
                        or clock() - t_edit > 2.45 or not pending(pair.ViewObject)):
                    break
                pump(0.05)
            if need(pair, "an instanced compound's old picture (after the probe)", t_edit):
                # kept: not the background; washed: greyer and moved off its colour
                check("an instanced compound's old picture is kept, washed, while its new"
                      " leaf is pending", i0 is not None and ip is not None and ibg is not None
                      and sum(abs(a - b) for a, b in zip(ip, ibg)) > 30
                      and sum(abs(a - b) for a, b in zip(ip, i0)) > 30
                      and spread(ip) < spread(i0),
                      "pending %s, before %s, background %s" % (ip, i0, ibg))
            # an element through the Link's sub-path while pending: refused
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(idoc.Name, "PairLink", "Face3")
            pump(0.1)
            via_link = selected_objects()
            if need(pair, "an element through a Link to the pending compound (after it)", t_edit):
                check("an element through a Link to the pending compound (PairLink.Face3) is"
                      " refused by the selection", "PairLink" not in via_link,
                      "selection %s" % via_link)
            # selected through the Link while pending: no selection colour on
            # the Link's copy, which is the compound's own picture
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(idoc.Name, "PairLink")
            pump(0.2)
            lsel = colour(image(iview, os.path.join(OUT, "link-selected.png")), lxy, flip)
            if need(pair, "a Link to the pending compound selected (after it)", t_edit):
                check("a Link to the pending compound, selected while pending, shows no"
                      " selection colour", lsel is not None and not (lsel[1] > lsel[0] + 60),
                      "pixel %s on the Link's copy" % (lsel,))
        landed_after, _ = land(pair, t_edit)
        pump(0.5)
        if "PairLink" in selected_objects():
            lland = colour(image(iview, os.path.join(OUT, "link-landed.png")), lxy, flip)
            check("the Link still selected shows its selection once the compound lands",
                  lland is not None and lland[1] > lland[0] + 60, "pixel %s" % (lland,))
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(idoc.Name, "PairLink", "Face3")
        pump(0.1)
        via_link = selected_objects()
        check("after landing an element through the Link (PairLink.Face3) is taken",
              "Face3" in via_link.get("PairLink", []), "selection %s" % via_link)
        FreeCADGui.Selection.clearSelection()
        pump(0.3)
        il = colour(image(iview, os.path.join(OUT, "instanced-landed.png")), ixy, flip)
        check("an instanced compound lands drawn (instanced again) and unwashed",
              landed_after is not None and instanced_children(pair.ViewObject) > 0
              and il is not None and i0 is not None and abs(spread(il) - spread(i0)) < 25
              and abs(brightness(il) - brightness(i0)) < 30,
              "landed after %s s, pixel %s against %s, instanced children %s"
              % (landed_after, il, i0, instanced_children(pair.ViewObject)))

    # a secondary view -- a custom feature draws its shape through a view
    # provider of its own -- builds in place as before: no claim, no pending
    cdoc = FreeCAD.newDocument("Secondary")
    custom = cdoc.addObject("Part::CustomFeature", "Custom")
    custom.Shape = small
    cdoc.recompute()
    pump(1.0)
    cview = FreeCADGui.getDocument(cdoc.Name).activeView()
    cview.setAnimationEnabled(False)
    cview.viewTop()
    custom.ViewObject.ShapeAppearance = FreeCAD.Material(DiffuseColor=RED)
    before = calls()
    custom.Shape = shapes[9]
    cdoc.recompute()
    pump(1.0)
    made = {k: calls().get(k, 0) - before.get(k, 0) for k in (VIEW, PREMESH)}
    cview.fitAll()
    pump(0.5)
    cxy = at(cview, FreeCAD.Vector(shapes[9].BoundBox.Center.x + 5,
                                   shapes[9].BoundBox.Center.y + 5, 2))
    cimg = image(cview, os.path.join(OUT, "secondary.png"))
    cc = colour(cimg, cxy, flip)
    cbg = colour(cimg, (8, cxy[1]), flip)
    # drawn: not the background on the same row (the custom view keeps its
    # own colour; the appearance set on the feature does not reach it, as
    # on main)
    check("a secondary view (a custom feature's shape) builds in place as before: meshed"
          " there, no claim, drawn", made[VIEW] >= 1 and made[PREMESH] == 0
          and cc is not None and cbg is not None
          and sum(abs(a - b) for a, b in zip(cc, cbg)) > 30,
          "calls %s, pixel %s, background %s" % (made, cc, cbg))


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
