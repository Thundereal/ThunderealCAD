"""An origin's axis is picked where it is seen dashed through a solid.

docs/HandsOnQueue.md entry 99: "change the picking strategy to prioritize on
axis and plan border picking. actually there is special handling to lower
picking priority for original plane. but with this samll size of origin, they
are all blocked by object, hence non-pickable practically. so make the axis
and border picking normal would be enought, because they are in on-top show
group"; and as answered: the dashed, hidden parts of the axes and of the
planes' borders are picked through a face in front of them; a plane's face
keeps its lowered priority.

A datum draws what is hidden of it dashed, over the scene. The pick did not
follow: the face in front was nearer and took it. The edges and vertices under
that dashed part are picked through what is in front now; a face never is.

A body holding a box that encloses its origin, the origin shown. Claims, the
pointer at a point of the X axis inside the box. The axis is not drawn from
the origin: it starts some way out (19.4 of the model in the view here, 14
to 15 pixels), and before that start there is no axis under the pointer --
the nearest drawn line has the pick there, which may be a plane's border
(under a perspective camera, 12 pixels from the origin, it was: borders 3.2
pixels off, the axis's end 3.5; traced on Windows 2026-12-02). So where
the axis starts is read off the scene, and the four points are taken beyond
it:
  - the X axis is what is under the pointer, not the box -- and not a plane
    of the origin either. A plane is drawn as a quarter set off from the
    axes, and the border of the XZ plane runs beside the X axis, 3.7 pixels
    from it in this view and in front of it; the pick through a face took
    the first line along the view, so with the planes shown the answer at
    every point of the axis was the plane (2026-12-02, 4 of 4 points). It
    takes the line nearest to the pointer now -- measured on the screen,
    the hit projected with the view's camera -- a vertex before a line (no
    claim on a vertex here; a datum point picked through a face, and before
    a line, is datum-point-picked-through-a-face.py's);
  - on that border the plane is picked, and between the axis and the
    border the nearer of the two: the plane three quarters of the way to
    the border, the axis a quarter of the way;
  - the same three under a perspective camera;
  - the same three with HiddenLineSelectionOnTop off. The pick action then
    keeps one hit, the nearest along the view, and the pick through a face
    was handed that one alone -- the border, 4 of 4 points again -- with
    nothing to choose from; it asks for every hit itself now;
  - a second body, unselectable, its X axis 2 pixels beside the first
    one's and the pointer on it: the first body's axis is picked, not the
    face in front. (An unselectable object's lines are not among those
    offered through a face, so this does not reach the pick's retry -- the
    line chosen first refused, the next by the same rule taken. Nothing
    here does: a refusal needs a hit with no view provider or one kept out
    by an object in edit, and no run of this test met one, traced
    2026-12-02. A sketch in edit does not give one either: it takes the
    pointer itself, and the pick through a face is not entered at all --
    with the pointer on a border of the origin there, none of 104 entries
    of that pick in a run was made with an object in edit.)
  - beside it, on the box's face and off every line of the origin, the box is
    -- although a plane of the origin lies behind that point too;
  - the box hidden: inside a plane of the origin, off its lines, the plane is
    picked by its face (the late pick, which under the renderer found nothing:
    its paths, like the dashed lines', start below the camera).

Needs the renderer, so a screen: both picks go along paths the render cache
manager keeps, and offscreen there is no render engine to make it capture
any. The pointer is not moved: a move is sent to the view as an event of the
scene. Under QT_QPA_PLATFORM=offscreen it says SKIP.

Not exercised here: a view-less root (the headless serve source), where the
client's view places a hit in whole pixels.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
STEPS = []
S = {}
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def preselected():
    try:
        pre = FreeCADGui.Selection.getPreselection()
        if not pre or not pre.Object:
            return None
        # the top object and the path below it: an origin's axis in a body
        # reads "Body" and "Origin.X_Axis..."
        return pre.Object.Name + "." + ".".join(pre.SubElementNames)
    except Exception:
        return None


def at(point):
    """A pointer move to where the view shows a point of the model, sent to
    the view as events of the scene -- the real pointer stays where it is --
    coming from away and with a small move at the end: a view preselects on a
    move. Returns what is preselected."""
    from pivy import coin
    view = S["view"]
    manager = view.getViewer().getSoEventManager()
    x, y = view.getPointOnViewport(point)
    for dx, wait in ((60, 300), (6, 250), (2, 250), (0, 900)):
        event = coin.SoLocation2Event()
        event.setPosition(coin.SbVec2s(int(x) + dx, int(y) + dx))
        manager.processEvent(event)
        settle(wait)
    return preselected(), (int(x), int(y))


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note("SKIP a datum's dashed lines are picked through a face | the platform is "
             "offscreen: no render engine draws there, and the pick goes along paths it "
             "keeps; run on a screen (xvfb is one)")
        STEPS[:] = []
        return
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    VIEW.SetBool("EnablePreselection", True)
    doc = FreeCAD.newDocument("DatumPick")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 400, 400, 400
    box.Placement.Base = V(-200, -200, -200)
    doc.recompute()
    body.Origin.ViewObject.Visibility = True
    for feature in body.Origin.OriginFeatures:
        feature.ViewObject.Visibility = True
    S["x"] = [f for f in body.Origin.OriginFeatures if f.Role == "X_Axis"][0].Name
    S["origin"] = set(f.Name for f in body.Origin.OriginFeatures)
    view = FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")[0]
    S["view"] = view
    view.setCameraType("Orthographic")
    view.viewIsometric()
    settle(800)
    view.fitAll()
    settle(2000)
    FreeCADGui.Selection.clearSelection()


def axis(camera, tag=None):
    """The claims at the X axis and at the XZ plane's border beside it, under
    the camera the view has; returns the pixels 150 along x take."""
    view = S["view"]
    name = camera.lower() if tag is None else "merged"
    if tag is None:
        tag = "" if camera == "Orthographic" else "under a perspective camera: "
    # where the axis is drawn: its length on the screen is the datum's, not
    # the model's, so a point of it is found from the screen -- a tenth of
    # the way from the origin towards a point far along x
    x0, y0 = view.getPointOnViewport(V(0, 0, 0))
    x1, y1 = view.getPointOnViewport(V(150, 0, 0))
    length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    note(tag + "the origin at (%.0f, %.0f), 150 along x at (%.0f, %.0f): %.0f pixels"
         % (x0, y0, x1, y1, length))
    # Where the drawn axis starts. A pointer before the start has the
    # axis's end within the pick radius, and that hit's x is the start.
    start = None
    for step in range(2, 30):
        px, py = view.getPointOnViewport(V(150.0 * step / max(length, 1.0), 0, 0))
        ends = [d for d in (view.getObjectsInfo((int(px), int(py))) or [])
                if d.get("Object") == S["x"]]
        if ends:
            start = float(ends[0]["x"]) * length / 150.0
            note(tag + "the X axis is drawn from %.3f along x, %.1f pixels from the origin "
                 "(first met %d pixels out)" % (float(ends[0]["x"]), start, step))
            break
    if start is None or start + 2.0 > 30.0:
        note("SKIP " + tag + "the X axis picked through the box | where the axis starts was "
             "not found within 30 pixels of the origin (%s)" % start)
        return length
    first = int(start + 2.0) + 1
    hits = []
    for step in (first, first + (36 - first) // 3, first + 2 * (36 - first) // 3, 36):
        point = V(150.0 * step / max(length, 1.0), 0, 0)
        got, pos = at(point)
        hits.append((step, got, pos))
    note(tag + "along the x axis, by pixels from the origin: %s" % hits)
    on_axis = [h for h in hits if h[1] and ("." + S["x"] + ".") in ("." + h[1] + ".")]
    check(tag + "the X axis is picked through the box, where it is seen dashed, at each "
          "of four points beyond its drawn start", len(on_axis) == len(hits), [(h[0], h[1]) for h in hits])
    FreeCADGui.getMainWindow().grab().save(os.path.join(OUT, "on-the-axis-%s.png" % name))

    # The XZ plane's border beside the axis. How far from the axis it runs
    # is the datum's doing (a size on the screen), so it is read off the
    # scene: of everything along the view at a point of the axis, the XZ
    # plane's hit is on that border, and its z is the border's.
    # Looked for at the axis's pixel first and then up to 8 pixels above
    # and below it: under a perspective camera the border can run farther
    # from the axis than the pick radius reaches (Windows, 2026-12-02).
    x = 150.0 * 28 / max(length, 1.0)
    px, py = view.getPointOnViewport(V(x, 0, 0))
    border = []
    for k in (0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6, -6, 7, -7, 8, -8):
        border = [d for d in (view.getObjectsInfo((int(px), int(py) + k)) or [])
                  if d.get("Object") == "XZ_Plane"]
        if border:
            if k:
                note(tag + "the XZ plane is first met %d pixels %s the axis's pixel"
                     % (abs(k), "above" if k > 0 else "below"))
            break
    if not border:
        note("SKIP " + tag + "the border of the XZ plane beside the axis | nothing of the XZ plane is "
             "along the view within 8 pixels above or below (%d, %d)" % (px, py))
    else:
        off = float(border[0]["z"])
        bx, by = view.getPointOnViewport(V(x, 0, off))
        gap = ((bx - px) ** 2 + (by - py) ** 2) ** 0.5
        note(tag + "the XZ plane's border runs %.3f beside the axis, %.1f pixels" % (off, gap))
        got, pos = at(V(x, 0, off))
        check(tag + "on the XZ plane's border the plane is picked",
              got is not None and ".XZ_Plane." in ("." + got + "."), (got, pos))
        if gap < 3.0:
            note("SKIP " + tag + "between the axis and the border | they are %.1f pixels apart in this "
                 "view, too few to stand between" % gap)
        else:
            got, pos = at(V(x, 0, 0.75 * off))
            check(tag + "three quarters of the way from the axis to the border the plane is picked",
                  got is not None and ".XZ_Plane." in ("." + got + "."), (got, pos))
            got, pos = at(V(x, 0, 0.25 * off))
            check(tag + "a quarter of the way from the axis to the border the axis is picked",
                  got is not None and ("." + S["x"] + ".") in ("." + got + "."), (got, pos))
    return length


def look():
    view = S["view"]
    length = axis("Orthographic")

    # The pick that keeps one hit: the preference is on by default
    VIEW.SetBool("HiddenLineSelectionOnTop", False)
    settle(500)
    try:
        axis("Orthographic", "with HiddenLineSelectionOnTop off: ")
    finally:
        VIEW.SetBool("HiddenLineSelectionOnTop", True)
        settle(500)

    # A line that may not be picked nearest to the pointer: a second body,
    # unselectable, with its X axis alone shown 2 pixels beside the first
    # one's. Its line is not offered through the face, and the first body's
    # axis has the pick.
    doc = FreeCAD.getDocument("DatumPick")
    shy = doc.addObject("PartDesign::Body", "Shy")
    drop = 2.0 * 150.0 / max(length, 1.0)
    shy.Placement.Base = V(0, 0, -drop)
    doc.recompute()
    shy.Origin.ViewObject.Visibility = True
    for feature in shy.Origin.OriginFeatures:
        feature.ViewObject.Visibility = feature.Role == "X_Axis"
    settle(1200)
    try:
        point = V(150.0 * 29 / max(length, 1.0), 0, -drop)
        got, pos = at(point)
        note("the second body selectable, the pointer on its X axis: %s at %s" % (got, pos))
        if not (got and got.startswith("Shy.")):
            note("SKIP the nearest line an unselectable body's | the second body's axis is not what is "
                 "picked there while it is selectable (%s)" % got)
        else:
            shy.ViewObject.Selectable = False
            settle(500)
            got, pos = at(point)
            check("the nearest line being an unselectable body's, the first body's axis is "
                  "picked, not the face in front", got is not None and got.startswith("Body.Origin."),
                  (got, pos))
    finally:
        shy.removeObjectsFromDocument()
        doc.removeObject("Shy")
        doc.recompute()
        settle(800)

    # off every line of the origin: a point of the box's top face above the
    # XY plane's inside, well away from the axes and from the plane's border
    got, pos = at(V(9.0 * 150.0 / max(length, 1.0), 9.0 * 150.0 / max(length, 1.0), 200))
    check("beside the lines, on the box's face, the box is picked",
          got is not None and ".Box.Face" in ("." + got)
          and not any(("." + name + ".") in ("." + got + ".") for name in S["origin"]),
          (got, pos))

    # The box out of the way: inside a plane of the origin, off its lines,
    # the plane is picked by its face. That pick is made late, after
    # everything else, along paths the render cache manager keeps -- which
    # start below the camera, and applied by themselves found nothing.
    FreeCAD.getDocument("DatumPick").getObject("Box").ViewObject.Visibility = False
    settle(1200)
    unit = 150.0 / max(length, 1.0)
    got, pos = at(V(14 * unit, 14 * unit, 0))
    # (whichever plane the ray meets first there: two of them lie behind
    # that point of the screen)
    check("with the box hidden, inside a plane of the origin and off its lines, a plane is picked",
          got is not None and "_Plane" in got, (got, pos))

    # The same axis and border under a perspective camera: which line is
    # nearest to the pointer is measured where the lines are drawn, with the
    # view's camera, whichever it is.
    FreeCAD.getDocument("DatumPick").getObject("Box").ViewObject.Visibility = True
    view.setCameraType("Perspective")
    settle(800)
    view.fitAll()
    settle(2000)
    FreeCADGui.Selection.clearSelection()
    axis("Perspective")


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(800, advance)


STEPS[:] = [start, look]
QtCore.QTimer.singleShot(2500, advance)
