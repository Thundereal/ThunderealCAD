"""Every frame's near and far planes hold what that frame's camera sees (register 472).

The render backend draws first, from the camera's near and far planes as they stand;
Coin's auto clipping fits them only later, inside its own pass over the backend's frame.
So while the camera moves, the backend draws each frame with the planes fitted to the
camera of the frame before: a quick turn cuts the model away for that frame, and the user
sees it flicker -- at the start of a sketch edit, which turns the camera to the sketch.

And the fit itself takes the whole scene's box, projected on the view axis and never cut
to what the view sees: one large object out of view to the side widens the depth range,
and the depth buffer's steps with it, for everything in view.

GT_RENDER_TYPE picks the renderer: unset, the platform's own backend; "Legacy", Coin
alone, the control (it fits before it draws, so claims 1 and 3 hold there today).

Claims, each in orthographic and in perspective where it says so:
  1. an animated quarter turn about a long box (40 x 4 x 4, front view to right view):
     the turn took several frames, and on every one of them the planes each drawer used
     -- the backend's projection, and the Coin pass's -- hold the box's depth extent for
     that frame's camera;
  2. a 10 mm box in view and a 100 m one far off to the side, out of view: the depth
     range is within a few times the small box (far - near at most five box diagonals in
     orthographic, ten in perspective), and in perspective near is above zero;
  3. a sketch on the box's bottom face taken into edit, with the camera animation on,
     from an isometric view, both ways the edit can move the camera: by default
     (Sketcher FitSketchOnEdit) it takes the sketch's orientation at once and animates the
     fit to it; with that off it animates the turn. Either way the move took several
     frames, and on every one of them the planes hold the box.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = "User parameter:BaseApp/Preferences/View"
KIND = os.environ.get("GT_RENDER_TYPE") or ""
state = {"done": False}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def corners(bb):
    return [FreeCAD.Vector(x, y, z) for x in (bb.XMin, bb.XMax)
            for y in (bb.YMin, bb.YMax) for z in (bb.ZMin, bb.ZMax)]


def off_one_side(view, kind, pts):
    """(whether every point lies outside one and the same side plane of the view's
    frustum, the points' worst margin per plane) -- in doubles, from the camera's own
    numbers: getPointOnViewport() answers in 16 bits and wraps for a point 1e6 away.
    The frustum is taken wide, half the larger of the two adjusted heights each way,
    so a point outside it is outside whatever the viewport mapping makes of it."""
    cam = view.getCameraNode()
    rot = view.getCameraOrientation()
    eye = FreeCAD.Vector(*cam.position.getValue().getValue())
    right = rot.multVec(FreeCAD.Vector(1, 0, 0))
    up = rot.multVec(FreeCAD.Vector(0, 1, 0))
    axis = rot.multVec(FreeCAD.Vector(0, 0, -1))
    w, h = view.getSize()
    wide = max(float(w) / h, float(h) / w)
    if kind == "Perspective":
        half, slope = 0.0, math.tan(cam.heightAngle.getValue() / 2) * wide
    else:
        half, slope = cam.height.getValue() / 2 * wide, 0.0
    margins = []
    for side, sign in ((right, 1), (right, -1), (up, 1), (up, -1)):
        # outside this side plane: beyond the edge at that depth
        margins.append(min(sign * (p - eye).dot(side) - (half + slope * (p - eye).dot(axis))
                           for p in pts))
    return any(m > 0 for m in margins), margins


def depth_extent(frame, pts):
    """(nearest, farthest) depth of pts along that frame's view axis"""
    x, y, z, w = frame["orientation"]
    axis = FreeCAD.Rotation(x, y, z, w).multVec(FreeCAD.Vector(0, 0, -1))
    eye = FreeCAD.Vector(*frame["position"])
    d = [(p - eye).dot(axis) for p in pts]
    return min(d), max(d)


def turned(frames):
    """the angle in degrees between the first and last frame's view axes"""
    a = [FreeCAD.Rotation(*f["orientation"]).multVec(FreeCAD.Vector(0, 0, -1))
         for f in (frames[0], frames[-1])]
    return math.degrees(a[0].getAngle(a[1]))


def clipped(frames, pts, diag):
    """the frames whose planes cut into what of pts can be seen: (index, drawer, near, far,
    lo, hi). A perspective camera sees nothing behind its eye, whatever its planes: a box
    wholly behind it asks nothing of them, and one reaching behind it only that the far
    plane hold it -- its near plane is above zero by construction."""
    eps = 1e-4 * diag
    bad = []
    for i, f in enumerate(frames):
        lo, hi = depth_extent(f, pts)
        if not f["orthographic"] and hi <= 0:
            continue
        behind = not f["orthographic"] and lo <= 0
        drawers = [("coin", f["coinNear"], f["coinFar"])]
        if f["backend"]:
            drawers.append(("backend", f["backendNear"], f["backendFar"]))
        for who, near, far in drawers:
            if (not behind and near > lo + eps) or far < hi - eps:
                bad.append((i, who, round(near, 4), round(far, 4), round(lo, 4), round(hi, 4),
                            f.get("fitLevel")))
    return bad


def animated(view, step, seconds=3.0):
    """the frames of the camera move step starts, logged until it has settled"""
    view._frameClipLog(True)
    step()
    settle(seconds)
    frames = view._frameClipLog()
    view._frameClipLog(False)
    return frames


def report_frames(tag, frames, bad, pts):
    backend = sum(1 for f in frames if f["backend"])
    note("INFO %s: %d frames, %d drawn by the backend, turned %.1f deg, %d cut"
         % (tag, len(frames), backend, turned(frames) if frames else 0.0, len(bad)))
    for b in bad[:6]:
        note("INFO   cut: frame %d %s planes %s..%s, box depth %s..%s, fit level %s" % b)


def view_of(doc):
    return FreeCADGui.getDocument(doc.Name).activeView()


def turn_case(kind):
    doc = FreeCAD.newDocument("ClipTurn" + kind)
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 4, 4
    doc.recompute()
    settle(1.0)
    view = view_of(doc)
    view.setCameraType(kind)
    view.viewFront()
    view.fitAll()
    settle(1.0)
    bb = box.Shape.BoundBox
    pts = corners(bb)
    frames = animated(view, view.viewRight)
    bad = clipped(frames, pts, bb.DiagonalLength)
    report_frames("1. %s quarter turn" % kind, frames, bad, pts)
    check("1. %s: the quarter turn took several frames" % kind,
          len(frames) >= 5 and turned(frames) > 80,
          "%d frames, %.1f deg" % (len(frames), turned(frames) if frames else 0.0))
    check("1. %s: on every frame of the turn, every drawer's planes hold the box" % kind,
          frames and not bad, "%d of %d frames cut" % (len({b[0] for b in bad}), len(frames)))
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def off_side_case(kind):
    doc = FreeCAD.newDocument("ClipOffSide" + kind)
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 10
    huge = doc.addObject("Part::Box", "Huge")
    huge.Length = huge.Width = huge.Height = 1e5
    huge.Placement.Base = FreeCAD.Vector(1e6, 0, 0)
    doc.recompute()
    settle(1.0)
    view = view_of(doc)
    view.setCameraType(kind)
    view.viewIsometric()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Box")
    FreeCADGui.SendMsgToActiveView("ViewSelection")
    FreeCADGui.Selection.clearSelection()
    settle(1.0)
    out, margins = off_one_side(view, kind, corners(huge.Shape.BoundBox))
    check("2. %s: the instrument -- the large box is out of view, off one side" % kind,
          out, "margin past right, left, top, bottom: %s"
          % ", ".join("%.6g" % m for m in margins))
    view._frameClipLog(True)
    view.redraw()
    settle(0.6)
    frames = view._frameClipLog()
    view._frameClipLog(False)
    diag = box.Shape.BoundBox.DiagonalLength
    limit = (10 if kind == "Perspective" else 5) * diag
    if not frames:
        check("2. %s: a frame was drawn" % kind, False)
    else:
        f = frames[-1]
        drawers = [("coin", f["coinNear"], f["coinFar"])]
        if f["backend"]:
            drawers.append(("backend", f["backendNear"], f["backendFar"]))
        for who, near, far in drawers:
            ok = far - near <= limit and (kind != "Perspective" or near > 0)
            check("2. %s: the %s's depth range stays near the box in view" % (kind, who), ok,
                  "near %.6g far %.6g, range %.6g, limit %.6g" % (near, far, far - near, limit))
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def moved(frames, diag):
    """whether the camera moved between the first and last frame: turned, or shifted by a
    tenth of the box"""
    if not frames:
        return False
    a = FreeCAD.Vector(*frames[0]["position"])
    b = FreeCAD.Vector(*frames[-1]["position"])
    return turned(frames) > 1 or (a - b).Length > 0.1 * diag


def sketch_case(fit):
    import Part

    V = FreeCAD.Vector
    how = "fit on edit" if fit else "turn on edit"
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/General").SetBool(
        "FitSketchOnEdit", fit)
    doc = FreeCAD.newDocument("ClipSketchEdit")
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 10
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    sk.AttachmentSupport = [(box, "Face5")]
    sk.MapMode = "FlatFace"
    doc.recompute()
    sk.addGeometry(Part.LineSegment(V(1, 1, 0), V(8, 1, 0)), False)
    doc.recompute()
    settle(1.0)
    view = view_of(doc)
    view.setCameraType("Perspective")
    view.viewIsometric()
    view.fitAll()
    settle(1.0)
    bb = box.Shape.BoundBox
    pts = corners(bb)
    frames = animated(view, lambda: FreeCADGui.getDocument(doc.Name).setEdit(sk), 4.0)
    bad = clipped(frames, pts, bb.DiagonalLength)
    report_frames("3. sketch edit start, %s" % how, frames, bad, pts)
    check("3. %s: the edit's camera move took several frames" % how,
          len(frames) >= 5 and moved(frames, bb.DiagonalLength)
          and (fit or turned(frames) > 30),
          "%d frames, turned %.1f deg" % (len(frames), turned(frames) if frames else 0.0))
    check("3. %s: on every frame of the edit's camera move, every drawer's planes hold "
          "the box" % how,
          frames and not bad, "%d of %d frames cut" % (len({b[0] for b in bad}), len(frames)))
    FreeCADGui.getDocument(doc.Name).resetEdit()
    settle(0.5)
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def run():
    try:
        FreeCADGui.getMainWindow().showMaximized()
        prefs = FreeCAD.ParamGet(VIEW)
        if KIND:
            prefs.GetGroup("Render").SetString("Type", KIND)
        # The turns are the point: the test profile turns the animation off.
        prefs.SetBool("UseNavigationAnimations", True)
        prefs.SetInt("AnimationDuration", 1200)
        note("INFO render type %s" % (KIND or "the platform's default"))
        for kind in ("Orthographic", "Perspective"):
            turn_case(kind)
        for kind in ("Orthographic", "Perspective"):
            off_side_case(kind)
        sketch_case(True)
        sketch_case(False)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
