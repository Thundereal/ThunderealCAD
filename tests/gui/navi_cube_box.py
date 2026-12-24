"""Where the navigation cube sits in a 3D view, for a GUI test that presses in
the view: a press on the cube's square goes to the cube, not to what is drawn
under it (NaviCubeImplementation::mousePressed takes it when it picks a face or
a button), and a press outside the view is not one a user can make. A test
that presses on geometry frames it clear of both and says so in a claim, so a
layout change that moves the geometry under the cube or out of the view fails
loudly (registers 689 and 691: a wider task panel narrowed the view; a point
went under the cube, another past the right edge).

  frame_clear(view, worlds, offsets)  zooms the view out about its middle
      until every world point, and every pointer offset from it (a drag's
      path), is inside the view and clear of the cube; returns (ok, why)
      for the claim;
  path_clear(view, worlds, offsets)   the same test without the zoom;
  in_view_clear_of_cube(view, points) for viewport points;
  cube_box(view)                      the cube's square, or None.

The square is the one NaviCubeImplementation::handleResize() places through
Render::OverlayAnchor::cornerRect(): CubeSize device pixels, 5% of it kept
clear of the view's edges, at getNaviCubeShown() (0..1 of the room left).
Points here are the viewport widget's, origin top left, as QTest presses use
them: device pixels divided by the device pixel ratio.
"""
import math

import FreeCAD

CUBE_PARAMS = "User parameter:BaseApp/Preferences/NaviCube"


def _viewport(view):
    return view.graphicsView().viewport()


def _ratio(view):
    return _viewport(view).devicePixelRatioF() or 1.0


def cube_box(view):
    """(left, top, right, bottom) of the cube's square in view's viewport, or
    None when the view shows no cube"""
    viewer = view.getViewer()
    if not viewer.isEnabledNaviCube():
        return None
    shown = viewer.getNaviCubeShown()
    if shown is None:
        return None
    size = FreeCAD.ParamGet(CUBE_PARAMS).GetInt("CubeSize", 132)
    w, h = view.getSize()
    m = int(0.05 * size)
    left = m + int(math.floor(shown[0] * max(0, w - size - 2 * m) + 0.5))
    top = m + int(math.floor(shown[1] * max(0, h - size - 2 * m) + 0.5))
    r = _ratio(view)
    return (int(left / r), int(top / r), int(math.ceil((left + size) / r)),
            int(math.ceil((top + size) / r)))


def _xy(p):
    return (p.x(), p.y()) if hasattr(p, "x") else (p[0], p[1])


def clear_of_cube(view, points, margin=8):
    """True when no point (QPoint or (x, y)) is within margin pixels of the
    cube's square; also the box, for a claim's detail"""
    box = cube_box(view)
    if box is None:
        return True, None
    left, top, right, bottom = box
    for p in points:
        x, y = _xy(p)
        if left - margin <= x <= right + margin and top - margin <= y <= bottom + margin:
            return False, box
    return True, box


def in_view_clear_of_cube(view, points, margin=8):
    """True when every point (QPoint or (x, y)) is inside the view, margin
    pixels in from its edges, and clear of the cube's square; also why not,
    or what was found, for the claim's detail"""
    vp = _viewport(view)
    w, h = vp.width(), vp.height()
    pts = [_xy(p) for p in points]
    for x, y in pts:
        if not (margin <= x < w - margin and margin <= y < h - margin):
            return False, "(%d, %d) not inside the %dx%d view" % (x, y, w, h)
    clear, box = clear_of_cube(view, pts, margin)
    if not clear:
        return False, "on the navigation cube's square %s" % (box,)
    return True, "inside the %dx%d view, clear of the cube %s" % (w, h, box)


def viewport_point(view, world, ratio=None):
    """A world point's place in view's viewport widget, origin top left.

    ratio: the device pixel ratio, from a widget the caller holds. A test that
    closes its document and opens another gives it: the view's own widget is
    asked for through view.graphicsView(), whose wrapper stays known to PySide
    as deleted, and the next view's widget at the same address is then that
    one, to this and to every findChildren() after it."""
    x, y = view.getPointOnViewport(world)
    r = ratio or _ratio(view)
    h = view.getSize()[1]
    return (int(round(x / r)), int(round((h - 1 - y) / r)))


def path_clear(view, worlds, offsets=((0, 0),), margin=8):
    """in_view_clear_of_cube() for every world point and every pointer offset
    from it (a drag's path), with the point that fails named"""
    for world in worlds:
        x, y = viewport_point(view, world)
        ok, why = in_view_clear_of_cube(
            view, [(x + dx, y + dy) for dx, dy in offsets], margin)
        if not ok:
            return False, "(%g, %g, %g) at (%d, %d): %s" % (
                world[0], world[1], world[2], x, y, why)
    return True, in_view_clear_of_cube(view, [], margin)[1]


def frame_clear(view, worlds, offsets=((0, 0),), margin=8, step=1.5, tries=6):
    """Zoom the view out about its middle until every world point, and every
    pointer offset from it, is inside the view and clear of the cube. A test
    that presses on geometry calls it after its own framing and claims what
    it returns, so a layout that leaves no room fails rather than presses on
    the cube. Returns (ok, why)."""
    ok, why = path_clear(view, worlds, offsets, margin)
    for _ in range(tries):
        if ok:
            break
        view.getCameraNode().scaleHeight(step)
        ok, why = path_clear(view, worlds, offsets, margin)
    return ok, why
