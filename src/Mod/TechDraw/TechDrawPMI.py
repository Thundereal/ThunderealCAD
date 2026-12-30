# SPDX-License-Identifier: LGPL-2.1-or-later
# ***************************************************************************
# *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
# *                                                                         *
# *   This file is part of the FreeCAD CAx development system.              *
# *                                                                         *
# *   This library is free software; you can redistribute it and/or         *
# *   modify it under the terms of the GNU Library General Public           *
# *   License as published by the Free Software Foundation; either          *
# *   version 2 of the License, or (at your option) any later version.      *
# *                                                                         *
# ***************************************************************************
"""The 3D model's PMI in a drawing (docs/GDandT.md sec 9): Import Model
Annotations. For a part view, each PMI callout of its source -- a feature
control frame, a datum, a datum target, a note -- whose plane faces the view
and whose feature the view shows becomes a TechDraw::DrawPMICallout linked to
it: its leader ends on the feature -- on a face seen edge-on on its line, on
a hole's rim, on a face seen straight on inside it, with a dot, where the
view shows it (register 871) -- and it stands where the 3D view shows it,
outside the part's outline where there is room, or, where that is on another
frame or on the view's lines on paper, the nearest place clear of them. Each
PMI dimension
whose features the view shows true -- a hole end-on, two faces edge-on --
becomes a TechDraw dimension on those edges, linked: its tolerance, basic
flag and decimals are the 3D one's. Run again, it follows the model: a
callout the user moved stays where they put it, one whose feature the view
no longer shows, or whose 3D object is gone, goes; a dimension keeps where
the user put it. Headless: no GUI needed."""

import heapq
import math

import FreeCAD as App
import Part

KINDS = ("PMI::GeometricTolerance", "PMI::Datum", "PMI::DatumTarget", "PMI::Note")
# How square to the view a callout's plane must be to be shown in it: 1 deg
PARALLEL = math.cos(math.radians(1.0))
# Where a callout whose plane is not the view's stands: off its leader's end
STAND_OFF = 12.0
# The lettering's height where none is set, in mm: TechDraw's own default for
# dimensions and labels (TechDrawParams), which the marks are drawn at
LETTERING = 2.5
# On paper, in mm: the space kept between a frame and another or a line
GAP = 1.0
# How many places are tried for a frame before it stands where it is asked
TRIES = 200
# On paper, in mm: how far a leader's dot on a face keeps from the lines round
# it, and the least it is content with on a face too narrow for that
DOT_CLEAR = 2.0
DOT_LEAST = 0.4
# On paper, in mm: how far out of the part the frame of a mark on a face's line
# stands at least
OUTSIDE = 8.0
# On paper, in mm: how far a frame outside keeps from the part's outline, and
# from a dimension's line
FRAME_CLEAR = OUTSIDE / 2
# On paper, in mm: the longest leader a frame is given to stand outside the
# part's outline; one that needs a longer stands inside
LEADER_LONG = 40.0
# On paper, in mm: how far aside of a frame its leader's dot is at least
LEADER_LEAST = 4.0
# How many places along a face's longer side a leader's dot is looked for
DOT_PLACES = 24
# How far short of its tip a leader is tested for crossing the view's lines
# (_leader): the tip is on one
LEADER_SHORT = 0.5
# How far, in mm on paper, a dimension is moved out at a time from what it
# measures, for its lines to clear the frames
DIMENSION_STEP = 2.0
# How far, in mm on paper, the frames keep a dimension's extension lines
# clear past where it is first meant to stand: it may move out
DIMENSION_REACH = 12.0
# How far a dimension's line is drawn under its text's middle, in heights
# of its text: a DistanceX's, and a DistanceY's to the right. Measured on
# the page (QGIViewDimension puts it half the label's height and a line
# spacing off, the label taller than its lettering): 1.45 and 0.77; a
# little more kept
LINE_UNDER_TEXT = (1.6, 0.9)
# Where the page draws the text of a diameter or a radius, as TechDrawGui.
# dimensionTextPlace gives it, near enough to keep room for it, in heights of the
# text: its middle under its place, and its line under that, in the ISO styles
TEXT_UNDER_PLACE = 0.6
LINE_UNDER_MIDDLE = 0.95
# How far, in degrees, the line of an arc's radius keeps from the arc's ends
ARC_IN = 15.0
# An angle's: from its text's middle to its arc, in heights of its text, measured
# on the page; and how far its text's middle is from the apex at least, and how much further it is
# tried, in mm on paper
ARC_UNDER_TEXT = 1.2
ANGLE_NEAR = 12.0
ANGLE_FAR = 90.0
# How far, in degrees, a drawn angle may be from the 3D one and still be it: a
# view may be turned from the faces by as much as PARALLEL lets it
ANGLE_SAME = 0.05
# The sheet's border, in mm: left, bottom, right, top (ISO 5457, and room
# for the grid's letters)
BORDER = (22.0, 12.0, 12.0, 12.0)
# Between a section and its base view drawn beside it, mm
BASE_APART = 25.0
# and where the sheet has no room for that
BASE_NEAR = 10.0
# The height of the band at the bottom of the sheet the title block is in, mm
TITLE_BLOCK = 65.0
# Round a view put on a page that has some already, mm kept free: for its
# annotations, or where there is no such place at least so much; and how far
# from one another the places tried are
SPOT_ROOM = (25.0, 6.0)
SPOT_STEP = 4.0
# Of a page cell, the share a view takes: the rest is for its annotations
FILL = 0.65


def _height(c=None):
    """The lettering height a callout is drawn at on paper: its own, or the
    TechDraw default a new one gets"""
    vo = getattr(c, "ViewObject", None) if c is not None else None
    if vo is not None and hasattr(vo, "Fontsize"):
        return vo.Fontsize.Value
    grp = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions")
    return grp.GetFloat("FontSize", LETTERING)


def _centre3d(callout):
    """The middle of its frame or symbol as the 3D view lays it out, in its
    plane's coordinates"""
    import PMI

    h = callout.TextHeight.Value if callout.TextHeight.Value > 0 else 3.5
    box = PMI.extent(callout, h)
    if box is None:
        return App.Vector()
    return App.Vector((box[0] + box[2]) / 2, (box[1] + box[3]) / 2, 0)


def _text3d(dim):
    """Where a dimension's text stands as the 3D view lays it out, in its plane's
    coordinates. Not the middle of all it draws: from a hole its extension lines
    come from inside the part"""
    edge = _edge_of(dim)
    if dim.Type in ("Width", "Distance") or edge and isinstance(edge.Curve, Part.Line):
        # Its line along the plane's x axis from side to side, the text on it:
        # in the middle, or where it was taken along the line (also past an
        # arrow, where the middle of all it draws is neither)
        h = dim.TextHeight.Value if dim.TextHeight.Value > 0 else 3.5
        x = _centre3d(dim).x
        drawn = dim.UprightAt
        if drawn and abs(drawn[0].x - x) > h / 2:
            x = drawn[0].x
        return App.Vector(x, h, 0)
    if dim.Type in ("Angle", "AngularSize"):
        return App.Vector()
    return _centre3d(dim)


def _size(callout, height):
    """Its frame's width and height on paper at lettering \a height"""
    import PMI

    box = PMI.extent(callout, height)
    if box is None:
        return 0.0, 0.0
    return box[2] - box[0], box[3] - box[1]


def _clip(rect, a, b):
    """Whether the segment a-b crosses the rectangle (x0, y0, x1, y1):
    Liang-Barsky"""
    x0, y0, x1, y1 = rect
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def _overlap(r, s):
    return r[0] < s[2] and s[0] < r[2] and r[1] < s[3] and s[1] < r[3]


def _foot(edge, toward, half):
    """On a line \a edge, where a leader square to it from the middle of
    the side nearer it of a frame \a half wide at \a toward meets it: as far
    along it as the line goes, and where it would were the line longer; or
    None when \a edge is not a line"""
    if not isinstance(edge.Curve, (Part.Line, Part.LineSegment)) or len(edge.Vertexes) != 2:
        return None
    a, b = edge.Vertexes[0].Point, edge.Vertexes[1].Point
    d = b - a
    n = d.Length
    if n < 1e-9:
        return None
    d = d * (1.0 / n)

    def foot(x, y):
        t = (x - a.x) * d.x + (y - a.y) * d.y
        # Not on its very end, where it meets the next line
        c = min(max(t, 0.05 * n), 0.95 * n)
        return (a.x + d.x * c, a.y + d.y * c), (a.x + d.x * t, a.y + d.y * t)

    # The side as the drawing picks it: nearer the end
    f, _u = foot(toward[0], toward[1])
    x = toward[0] + (half if toward[0] < f[0] else -half)
    return foot(x, toward[1])


def _square(edge, at, half):
    """The place nearest \a at for a frame \a half wide whose leader to the
    line \a edge is square to it: moved along it, as far as it must for the
    leader to meet the line"""
    got = _foot(edge, at, half)
    if got is None:
        return at
    f, u = got
    return (at[0] + f[0] - u[0], at[1] + f[1] - u[1])


def _end(edge, mid, toward, half=None):
    """Where a leader to \a edge ends, unscaled and y up as the view's
    edges: \a mid, its middle; on a circle, where the line from its centre
    to \a toward, the frame, meets it -- pointed at the centre, as a hole's
    is, from the near side -- if that is on the edge.
    Given \a half, the frame's half width -- a datum's, its triangle flat on
    the feature -- on a line, square to it (_foot)"""
    curve = edge.Curve
    if half is not None:
        got = _foot(edge, toward, half)
        if got is not None:
            return got[0]
    if not isinstance(curve, Part.Circle):
        return mid
    cx, cy = curve.Center.x, curve.Center.y
    dx, dy = toward[0] - cx, toward[1] - cy
    n = math.hypot(dx, dy)
    if n < 1e-9:
        return mid
    p = App.Vector(cx + dx / n * curve.Radius, cy + dy / n * curve.Radius, 0)
    if edge.distToShape(Part.Vertex(p))[0] > 1e-6:
        return mid
    return (p.x, p.y)


def _leader(at, size, tip):
    """A frame's leader on paper, the frame of \a size at \a at: from the
    middle of its side nearer \a tip, as QGIViewBalloon draws it from a
    symbol, to just short of the tip, which is on a line itself; or None
    when it is that short"""
    x = at[0] + (size[0] / 2 if at[0] < tip[0] else -size[0] / 2)
    lx, ly = tip[0] - x, tip[1] - at[1]
    n = math.hypot(lx, ly)
    if n <= LEADER_SHORT:
        return None
    return (x, at[1]), (tip[0] - lx / n * LEADER_SHORT, tip[1] - ly / n * LEADER_SHORT)


def _crosses(a, b, c, d):
    """Whether the segments a-b and c-d cross"""
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    d1, d2 = side(c, d, a), side(c, d, b)
    d3, d4 = side(a, b, c), side(a, b, d)
    return d1 * d2 < 0 and d3 * d4 < 0


def _place(wanted, size, boxes, segments, bounds=None, level=False, tip=None, square=None,
           hard=(), only=None):
    """The place nearest \a wanted, (x, y) on paper, where a frame of \a size
    is clear of \a boxes and of the lines \a segments, and within \a bounds
    if given -- and, given its leader's \a tip (or a function of the place
    giving it), where the leader crosses none
    of the lines nor of the boxes; failing that, none of the boxes; failing
    that, none of the lines; failing that, where it crosses some; failing that, clear
    of the boxes; failing that, \a wanted.
    With \a level, only left or right of it. Given \a square, a function of
    a place giving the nearest where the leader is square to its line,
    first where it is, of those clear in every way.
    \a hard: lines not of the part, a dimension's or another leader, which a
    leader that has to cross the part's still does not. \a only: that one way of
    being clear, or None"""
    w, h = size[0] / 2 + GAP, size[1] / 2 + GAP
    # Just clear, not touching: a place on the edge of what it clears is
    # in the way of it again
    e = 1e-6
    # Its leader clear of the lines and the boxes; of the lines; then not
    passes = [(segments, None, False), ([], None, False)]
    if tip is not None:
        # Across the lines if it must -- into a hole inside the view it
        # does -- before across a frame, whose text it would strike through
        passes[:0] = [(segments, "all", False), (segments, "boxes", False),
                      (segments, "lines", False)]
        if square is not None:
            passes[:0] = [(segments, "all", True)]
    if only:
        passes = [(segments, only, False)]
    for lines, leader, squared in passes:
        heap = [(0.0, wanted)]
        seen = set()
        while heap and len(seen) < TRIES:
            _d, (x, y) = heapq.heappop(heap)
            key = (round(x, 6), round(y, 6))
            if key in seen:
                continue
            seen.add(key)
            if bounds is not None:
                # Off the sheet: the nearest place on it instead
                cx = min(max(x, bounds[0] + w), bounds[2] - w)
                cy = min(max(y, bounds[1] + h), bounds[3] - h)
                if (cx, cy) != (x, y):
                    d = math.hypot(cx - wanted[0], cy - wanted[1])
                    heapq.heappush(heap, (d, (cx, cy)))
                    continue
            rect = (x - w, y - h, x + w, y + h)
            hit = [b for b in boxes if _overlap(rect, b)]
            for a, b in lines:
                if _clip(rect, a, b):
                    hit.append((min(a[0], b[0]), min(a[1], b[1]),
                                max(a[0], b[0]), max(a[1], b[1])))
            if leader and not hit:
                seg = _leader((x, y), size, tip(x, y) if callable(tip) else tip)
                if seg is not None:
                    for a, b in lines if leader != "boxes" else hard:
                        if _crosses(seg[0], seg[1], a, b):
                            hit.append((min(a[0], b[0]), min(a[1], b[1]),
                                        max(a[0], b[0]), max(a[1], b[1])))
                    # Nor across a frame
                    if leader != "lines":
                        hit += [b for b in boxes if _clip(b, seg[0], seg[1])]
            if not hit and squared:
                to = square(x, y)
                if math.hypot(to[0] - x, to[1] - y) > 1e-6:
                    # Along its line to where its leader is square
                    heapq.heappush(heap, (math.hypot(to[0] - wanted[0], to[1] - wanted[1]),
                                          to))
                    continue
            if not hit:
                return x, y
            # Just clear of each in the way: left, right, below, above
            for b in hit:
                tos = [(b[0] - w - e, y), (b[2] + w + e, y)]
                if not level:
                    tos += [(x, b[1] - h - e), (x, b[3] + h + e)]
                for to in tos:
                    d = math.hypot(to[0] - wanted[0], to[1] - wanted[1])
                    heapq.heappush(heap, (d, to))
    return None if only else wanted


def _stands(at, size, boxes, segments, bounds, end, hard):
    """Whether a frame of \a size made before, at \a at with its leader's end at
    \a end, still stands well: on the sheet, on no line nor box, its leader
    across neither the lines \a hard nor a box"""
    rect = (at[0] - size[0] / 2, at[1] - size[1] / 2, at[0] + size[0] / 2, at[1] + size[1] / 2)
    if bounds is not None and not (bounds[0] <= rect[0] and bounds[1] <= rect[1]
                                   and rect[2] <= bounds[2] and rect[3] <= bounds[3]):
        return False
    if any(_overlap(rect, b) for b in boxes) or any(_clip(rect, a, b) for a, b in segments):
        return False
    seg = _leader(at, size, end)
    return seg is None or not (any(_crosses(*seg, a, b) for a, b in hard)
                               or any(_clip(b, *seg) for b in boxes))


def _outside(extent, asked, tip, size, boxes, segments, bounds, end, hard):
    """A place outside the view's outline, \a extent on paper, for a frame of
    \a size whose leader ends about \a tip, inside: near where it is \a asked,
    if that is outside; else above, below, left or right, the one with the
    shortest leader; or None where none is clear, or each needs a leader longer
    than LEADER_LONG"""
    x0, y0, x1, y1 = extent
    w, h = size[0] / 2 + FRAME_CLEAR, size[1] / 2 + FRAME_CLEAR
    aside = size[0] / 2 + LEADER_LEAST
    tries = [(tip[0] + s * aside, y) for s in (-1, 1) for y in (y1 + h, y0 - h)]
    tries += [(x0 - w, tip[1]), (x1 + w, tip[1])]
    best = None
    for wanted in [asked] + tries:
        at = _place(wanted, size, boxes, segments, bounds, tip=end, hard=hard, only="boxes")
        if at is None:
            continue
        rect = (at[0] - size[0] / 2, at[1] - size[1] / 2, at[0] + size[0] / 2, at[1] + size[1] / 2)
        seg = _leader(at, size, end(*at))
        if seg is None or _overlap(rect, extent):
            continue
        long = math.hypot(seg[1][0] - seg[0][0], seg[1][1] - seg[0][1])
        if long <= LEADER_LONG and (best is None or long < best[0] - 1e-6):
            best = (long, at)
        if best and wanted is asked:
            break
    return best[1] if best else None


def _caption(text, x, bottom):
    """Where TechDraw writes a view's caption on paper: centred under the
    view's lines, whose \a bottom is given, in the label font (QGIView::
    drawCaption; under the label instead when the view's frame is shown)"""
    size = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Labels").GetFloat(
        "LabelSize", LETTERING)
    w = 0.7 * size * len(text) + size
    return (x - w / 2, bottom - 1.8 * size, x + w / 2, bottom)


def _taken(view):
    """What the user's own items on the page -- the dimensions made there, the
    balloons, leaders, texts, symbols, pictures -- take on paper, in the view's
    frame: (boxes, lines). As the page has them drawn; where nothing has drawn
    it, without a GUI or with the page not opened yet, nothing is known"""
    page = _page(view)
    if page is None or not App.GuiUp:
        return [], []
    import TechDrawGui

    vx, vy = _on_sheet(view)
    boxes, lines = [], []
    for name, rects, segments in TechDrawGui.itemsOnPaper(page) or ():
        o = page.Document.getObject(name)
        if o is None or o.isDerivedFrom("TechDraw::DrawPMICallout"):
            continue
        dimension = o.isDerivedFrom("TechDraw::DrawViewDimension")
        if dimension and o.Source is not None:
            continue
        boxes += [(b[0] - vx, b[1] - vy, b[2] - vx, b[3] - vy) for b in rects]
        for p, q in segments:
            p, q = (p[0] - vx, p[1] - vy), (q[0] - vx, q[1] - vy)
            lines.append((p, q))
            if dimension and math.hypot(p[0] - q[0], p[1] - q[1]) > FRAME_CLEAR:
                boxes += _line_boxes(p, q)
    return boxes, lines


class _Line(tuple):
    """The box round a dimension's line: another's extension lines may cross it, as
    those of the outer one of two run past the inner one's ends"""


def _line_box(p, q):
    """The room a dimension's line keeps from the frames, which keep GAP of
    their own"""
    return _Line(_grown((min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1])),
                        FRAME_CLEAR - GAP - 1e-3))


def _line_boxes(p, q):
    """The same for a line of any slant: piece by piece"""
    if min(abs(p[0] - q[0]), abs(p[1] - q[1])) < 1e-3:
        return [_line_box(p, q)]
    n = max(int(math.hypot(p[0] - q[0], p[1] - q[1]) / FRAME_CLEAR), 1)
    pts = [(p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n) for i in range(n + 1)]
    return [_line_box(a, b) for a, b in zip(pts, pts[1:])]


def _sheet(view):
    """What the page holds around \a view, on paper in the view's frame (its
    middle the origin, y up): (the sheet inside its border, or None; boxes in
    the way -- the title block, the views' captions, the other views' lines,
    frames and dimensions)"""
    page = _page(view)
    tpl = page.Template if page is not None else None
    vx, vy = _on_sheet(view)
    bounds, boxes = None, []
    if tpl is not None and tpl.Width.Value > 0 and tpl.Height.Value > 0:
        width, height = tpl.Width.Value, tpl.Height.Value
        bounds = (BORDER[0] - vx, BORDER[1] - vy, width - BORDER[2] - vx,
                  height - BORDER[3] - vy)
        # ISO 7200's title block: 180 wide, bottom right
        boxes.append((width - BORDER[2] - 180.0 - vx, BORDER[1] - vy, width - vx,
                      TITLE_BLOCK - vy))
    holder = _holder(view)
    if holder is not None and holder.isDerivedFrom("TechDraw::DrawViewClip"):
        # Nothing of it is seen outside its clip group's frame
        cx, cy = _on_sheet(holder)
        w, h = holder.Width.Value / 2 - GAP, holder.Height.Value / 2 - GAP
        clip = (cx - w - vx, cy - h - vy, cx + w - vx, cy + h - vy)
        bounds = clip if bounds is None else (
            max(bounds[0], clip[0]), max(bounds[1], clip[1]),
            min(bounds[2], clip[2]), min(bounds[3], clip[3]))
    for other in _part_views(page) if page is not None else [view]:
        names = other.getEdgeNames()
        if not names:
            continue
        ox, oy = _on_sheet(other)
        dx, dy = ox - vx, oy - vy
        pts = [p for seg in _lines(other, names, other.getScale()) for p in seg]
        if pts:
            x0, y0 = min(p[0] for p in pts) + dx, min(p[1] for p in pts) + dy
            x1, y1 = max(p[0] for p in pts) + dx, max(p[1] for p in pts) + dy
            if other != view:
                boxes.append((x0, y0, x1, y1))
            if other.Caption:
                boxes.append(_caption(other.Caption, (x0 + x1) / 2, y0))
        if other == view:
            continue
        for c in other.InList:
            if c.isDerivedFrom("TechDraw::DrawPMICallout") and c.SourceView == other:
                b = _box(c, other.getScale())
                boxes.append((b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy))
            elif c.isDerivedFrom("TechDraw::DrawViewDimension") and c.Source \
                    and c.References2D and c.References2D[0][0] == other:
                # All of it: from what it measures out to its text
                size = _text_size(c.Source, c.Type)
                at = (c.X.Value, c.Y.Value)
                pts = [p for seg in _dimension_lines(other, _subs(c), _kind(c),
                                                     at, size, other.getScale())
                       for p in seg]
                pts += [(at[0] - size[0] / 2, at[1] - size[1] / 2),
                        (at[0] + size[0] / 2, at[1] + size[1] / 2)]
                boxes.append((min(p[0] for p in pts) + dx, min(p[1] for p in pts) + dy,
                              max(p[0] for p in pts) + dx, max(p[1] for p in pts) + dy))
    return bounds, boxes


def _lines(view, names, scale):
    """The view's visible lines on paper, y up, as segments"""
    out = []
    for i, (name, _source, _index) in enumerate(names):
        if ";HLR:V" not in name:
            continue
        edge = view.getEdgeByIndex(i)
        pts = [(p.x * scale, p.y * scale) for p in edge.discretize(Deflection=0.05)]
        out += list(zip(pts, pts[1:]))
    return out


def _text_size(dim, kind):
    """A dimension's text on paper, (w, h): standing up for a DistanceY"""
    h = _height()
    w = 0.6 * h * (len(dim.EquivalentText) + 2)
    return (h, w) if kind == "DistanceY" else (w, h)


def _across(view, subs, scale, kind=""):
    """The way a distance between two of the view's elements is measured: square
    to a line of them, or from point to point; one drawn aslant along its line"""
    if isinstance(kind, _Aslant):
        return kind.along()
    pts = []
    for sub in subs:
        if sub.startswith("Edge"):
            d = view.getEdgeByIndex(int(sub[4:])).Curve.Direction
            return -d.y, d.x
        pts.append(_paper(view, scale, view.getVertexByIndex(int(sub[6:])).Point))
    dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
    n = math.hypot(dx, dy)
    return (dx / n, dy / n) if n > 1e-9 else (1.0, 0.0)


# How an angle is drawn, both TechDraw's Type Angle: between its two lines, or
# between the first and the other one's extension (its Supplement)
ANGLES = ("Angle", "AngleBeside")
# The dimensions of one circle or arc
SIZES = ("Diameter", "Radius")
# Those with a line between two extension lines (_Aslant too)
LINEAR = ("DistanceX", "DistanceY", "Distance", "Aslant")
# Aslant, what is measured is shown at least this part of its length, and its
# line and its extension lines at least this far apart (the sine of the angle)
SHORTEST = 0.1
LEAST_LEAN = 0.17


# How the length of a curved edge is drawn: a Distance on it that MeasureAlongEdge
ALONG = "Along"


class _Aslant(str):
    """How a length a view shows aslant is drawn, axonometric: a Distance whose
    line goes as what it measures does in the view, its extension lines as the
    3D dimension's own do. With the two angles, in degrees from the view's
    right, counter-clockwise"""

    def __new__(cls, line, extension):
        self = str.__new__(cls, "Aslant")
        self.line, self.extension = line % 180.0, extension % 180.0
        return self

    @staticmethod
    def _way(angle):
        return math.cos(math.radians(angle)), math.sin(math.radians(angle))

    def along(self):
        return self._way(self.line)

    def out(self):
        return self._way(self.extension)


def _kind(d):
    """How the dimension \a d is drawn: its Type, AngleBeside, ALONG or aslant"""
    if d.Type == "Distance" and d.AngleOverride:
        return _Aslant(d.LineAngle, d.ExtensionAngle)
    if d.Type == "Distance" and d.MeasureAlongEdge:
        return ALONG
    return "AngleBeside" if d.Type == "Angle" and d.Supplement else d.Type


def _type(kind):
    """TechDraw's Type of a dimension drawn as \a kind"""
    return "Distance" if kind == ALONG or isinstance(kind, _Aslant) \
        else kind.replace("Beside", "")


def _turned(d, kind):
    """The angles of \a d as \a kind has them now: the view may look another way
    than when it was made"""
    aslant = isinstance(kind, _Aslant)
    if d.AngleOverride != aslant:
        d.AngleOverride = aslant
    if aslant and (abs(d.LineAngle - kind.line) > 1e-9
                   or abs(d.ExtensionAngle - kind.extension) > 1e-9):
        d.LineAngle, d.ExtensionAngle = kind.line, kind.extension


def _text_place(size, d=None):
    """Where the page draws the text of a size, as TechDrawGui.dimensionTextPlace
    has it: of the dimension \a d, or about, of one of \a size to be made"""
    if d is not None and App.GuiUp:
        import TechDrawGui

        return TechDrawGui.dimensionTextPlace(d)
    grp = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions")
    style = grp.GetInt("StandardAndStyle", 0)  # ISO along, ISO level, ASME along, ASME level
    h = _height()
    return (0.0, -TEXT_UNDER_PLACE * h, LINE_UNDER_MIDDLE * h if style < 2 else 0.0,
            size[0] / 2 + 2.0 if style in (1, 3) else 0.0)


def _aim(edge, right):
    """The direction from its circle's centre, in radians, the line of an edge's size
    goes in to a text to its \a right or left: level; an arc's that a level line
    misses, or meets by its end, leaning until it meets it ARC_IN from that"""
    level = 0.0 if right else math.pi
    if edge.isClosed():
        return level
    c = edge.Curve.Center
    p = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2)
    middle = math.atan2(p.y - c.y, p.x - c.x)
    half = edge.Length / edge.Curve.Radius / 2
    room = half - min(math.radians(ARC_IN), half / 2)
    # To the arc, or away from it, through the centre
    off, back = (math.remainder(a - middle, 2 * math.pi) for a in (level, level + math.pi))
    if min(abs(off), abs(back)) <= room:
        return level
    if abs(off) <= abs(back):
        return middle + math.copysign(room, off)
    return middle + math.copysign(room, back) + math.pi


def _size_height(edge, scale, x, place):
    """How high on paper a size's text at \a x is to be given for its line to go as
    \a _aim has it, its text drawn as \a place says (_text_place); None where that is
    steeper than it goes aside, the text then not to be moved along it"""
    cx, cy = _paper(None, scale, edge.Curve.Center)
    lean = math.tan(_aim(edge, x >= cx))
    if abs(lean) > 1.0:
        return None
    mx, my, above, reach = place
    dx = x + mx - cx
    if reach:
        # The leader's end, from which the text's line goes on level
        dx = math.copysign(max(abs(dx) - reach, 0.0), dx)
        return cy + lean * dx + above - my
    return cy + lean * dx + above * math.hypot(1.0, lean) - my


def _dimension_lines(view, subs, kind, at, size, scale, reach=0.0):
    """A dimension's lines on paper with its text at \a at, of \a size: its
    extension lines from each edge of \a subs it measures, where nearest the
    text, and its dimension line -- the text above it, or left of a
    DistanceY's, as far as LINE_UNDER_TEXT has it; for the rest, a line from
    each to the text. \a reach more of the extension lines past it"""
    if kind in ANGLES:
        return _Wedge(view, subs, scale, kind == "AngleBeside").lines(at, size, reach)
    if kind in SIZES:
        _x, y, above, _reach = _text_place(size)
        at = at[0], at[1] + y - above
    near = []
    for sub in subs:
        if sub.startswith("Edge"):
            pts = [(p.x * scale, p.y * scale) for p in
                   view.getEdgeByIndex(int(sub[4:])).discretize(Deflection=0.05)]
            near.append(min(pts, key=lambda p: math.hypot(p[0] - at[0], p[1] - at[1])))
        elif sub.startswith("Vertex"):
            near.append(_paper(view, scale, view.getVertexByIndex(int(sub[6:])).Point))
    out = []
    if isinstance(kind, _Aslant) and len(near) == 2:
        # Its line at its own angle under its text, met by the extension lines
        # at theirs
        (ux, uy), (ex, ey) = kind.along(), kind.out()
        nx, ny = -uy, ux
        if ny < -1e-9 or (abs(ny) <= 1e-9 and nx > 0):
            nx, ny = -nx, -ny
        under = ARC_UNDER_TEXT * _height()
        lx, ly = at[0] - under * nx, at[1] - under * ny
        lean = ex * nx + ey * ny
        ends = []
        for p in near:
            t = ((lx - p[0]) * nx + (ly - p[1]) * ny) / lean
            ends.append((p[0] + t * ex, p[1] + t * ey))
            far = t + math.copysign(reach, t)
            out.append((p, (p[0] + far * ex, p[1] + far * ey)))
        return out + [(ends[0], ends[1])]
    if kind == "Distance" and len(near) == 2:
        # Its line along what it measures, under its text, which is turned with it
        ux, uy = _across(view, subs, scale)
        nx, ny = -uy, ux
        if ny < -1e-9 or (abs(ny) <= 1e-9 and nx > 0):
            nx, ny = -nx, -ny
        under = ARC_UNDER_TEXT * _height()
        lx, ly = at[0] - under * nx, at[1] - under * ny
        ends = []
        for p in near:
            t = (lx - p[0]) * nx + (ly - p[1]) * ny
            ends.append((p[0] + t * nx, p[1] + t * ny))
            far = t + math.copysign(reach, t)
            out.append((p, (p[0] + far * nx, p[1] + far * ny)))
        return out + [(ends[0], ends[1])]
    if kind == "DistanceX" and len(near) == 2:
        y = at[1] - LINE_UNDER_TEXT[0] * size[1]
        for p in near:
            out.append((p, (p[0], y + math.copysign(reach, y - p[1]))))
        out.append(((near[0][0], y), (near[1][0], y)))
    elif kind == "DistanceY" and len(near) == 2:
        x = at[0] + LINE_UNDER_TEXT[1] * size[0]
        for p in near:
            out.append((p, (x + math.copysign(reach, x - p[0]), p[1])))
        out.append(((x, near[0][1]), (x, near[1][1])))
    else:
        out = [(p, at) for p in near]
    return out


class _Wedge:
    """An angle on paper between two of the view's lines as TechDraw draws it:
    from the apex, along the first line's far end to the second one's -- or, with
    \a beside, to that one's extension past the apex, the angle's supplement"""

    def __init__(self, view, subs, scale, beside=False):
        ends = []
        for sub in subs:
            e = view.getEdgeByIndex(int(sub[4:]))
            ends.append([_paper(view, scale, e.valueAt(t))
                         for t in (e.FirstParameter, e.LastParameter)])
        (p, q), (r, s) = ends
        dx, dy, ex, ey = q[0] - p[0], q[1] - p[1], s[0] - r[0], s[1] - r[1]
        det = dx * ey - dy * ex
        self.apex = None
        if abs(det) < 1e-9 * math.hypot(dx, dy) * math.hypot(ex, ey):
            return  # no apex: the lines are parallel
        t = ((r[0] - p[0]) * ey - (r[1] - p[1]) * ex) / det
        self.apex = ax, ay = p[0] + t * dx, p[1] + t * dy
        self.legs = []  # (direction, from, to): where along it the line is
        for i, pair in enumerate(ends):
            near, far = sorted(math.hypot(x - ax, y - ay) for x, y in pair)
            x, y = max(pair, key=lambda e: math.hypot(e[0] - ax, e[1] - ay))
            at = math.atan2(y - ay, x - ax)
            if beside and i == 1:
                at, near, far = at + math.pi, 0.0, 0.0
            # The apex on the line itself, not beyond its end
            if min(pair[0][0], pair[1][0]) - 1e-6 <= ax <= max(pair[0][0], pair[1][0]) + 1e-6 \
                    and min(pair[0][1], pair[1][1]) - 1e-6 <= ay \
                    <= max(pair[0][1], pair[1][1]) + 1e-6:
                near = 0.0
            self.legs.append((at, near, far))
        self.start = self.legs[0][0]
        self.sweep = math.remainder(self.legs[1][0] - self.start, 2 * math.pi)

    def degrees(self):
        return abs(math.degrees(self.sweep))

    def at(self, radius, part=0.5):
        """The place \a part of the way round, \a radius from the apex"""
        a = self.start + part * self.sweep
        return self.apex[0] + radius * math.cos(a), self.apex[1] + radius * math.sin(a)

    def text(self, at, size):
        """The room its text of \a size takes at \a at: turned along the arc"""
        a = math.atan2(at[1] - self.apex[1], at[0] - self.apex[0]) + math.pi / 2
        c, s = abs(math.cos(a)), abs(math.sin(a))
        w, h = (size[0] * c + size[1] * s) / 2, (size[0] * s + size[1] * c) / 2
        return at[0] - w, at[1] - h, at[0] + w, at[1] + h

    def lines(self, at, size, reach=0.0):
        """Its lines with the text at \a at: an extension line out from each of
        the view's to the arc, and the arc, on to a text beside it"""
        x, y = at[0] - self.apex[0], at[1] - self.apex[1]
        # The text stands above the arc
        r = max(math.hypot(x, y) - math.copysign(ARC_UNDER_TEXT * size[1], y), 1.0)
        out = []
        for a, near, far in self.legs:
            begin = near if r < near else min(far, r)
            out.append(tuple((self.apex[0] + d * math.cos(a), self.apex[1] + d * math.sin(a))
                             for d in (begin, r + reach)))
        first, last = 0.0, 1.0
        part = math.remainder(math.atan2(y, x) - self.start - self.sweep / 2, 2 * math.pi) \
            / self.sweep + 0.5
        first, last = min(first, part), max(last, part)
        n = max(int(abs(self.sweep) * (last - first) / math.radians(7.5)), 4)
        pts = [self.at(r, first + (last - first) * i / n) for i in range(n + 1)]
        return out + list(zip(pts, pts[1:]))


def _place_angle(view, subs, beside, at, size, boxes, segments, others, bounds, scale):
    """Where an angle's text stands on paper, and its lines in the order it is
    measured in: ([subs], (x, y)). Between its two lines, at \a at if that is
    clear, else as near the apex as it is: the text and the arc clear of \a boxes
    and of \a others, lines not of the part, and of the part's \a segments, or,
    with no such place, across these"""
    # Beside, it is from either line to the other's extension: the same angle
    # on either side of the apex
    sides = [(s, _Wedge(view, s, scale, beside))
             for s in ([subs, subs[::-1]] if beside else [subs])]

    def clear(wedge, place, lines, part=0.5):
        box = _grown(wedge.text(place, size), GAP)
        if bounds is not None and not (bounds[0] <= box[0] and box[2] <= bounds[2]
                                       and bounds[1] <= box[1] and box[3] <= bounds[3]):
            return False
        drawn = wedge.lines(place, size)
        # The arc ends on the lines it is of: all but its ends
        arc = drawn[3:-1]
        return not (any(_overlap(box, b) for b in boxes)
                    or any(_clip(box, *s) for s in lines + others)
                    or any(_clip(b, *s) for b in boxes for s in drawn)
                    or any(_crosses(*s, *o) for s in arc for o in lines + others))

    best = None
    for lines in (segments, []):
        for order, wedge in sides:
            if at is not None:
                part = math.remainder(math.atan2(at[1] - wedge.apex[1], at[0] - wedge.apex[0])
                                      - wedge.start, 2 * math.pi) / wedge.sweep
                if 0.1 < part < 0.9 and clear(wedge, at, lines):
                    return order, at
            # Far enough out for the text to stand between the two lines
            near = max(ANGLE_NEAR, (size[0] + 6.0) / max(abs(wedge.sweep), 1e-3))
            for i in range(int(ANGLE_FAR / DIMENSION_STEP)):
                r = near + i * DIMENSION_STEP
                if best is not None and best[0] <= r:
                    break
                place = next((p for p in (wedge.at(r), wedge.at(r, 0.3), wedge.at(r, 0.7))
                              if clear(wedge, p, lines)), None)
                if place is not None:
                    best = (r, order, place)
                    break
        if best is not None:
            return best[1], best[2]
    order, wedge = sides[0]
    return order, wedge.at(max(ANGLE_NEAR, (size[0] + 6.0) / max(abs(wedge.sweep), 1e-3)))


def _angle_room(lines, text):
    """What the frames keep off: an angle's text and its arc"""
    return [text] + [_line_box(*s) for s in lines[2:]]


def _grown(box, by):
    return box[0] - by, box[1] - by, box[2] + by, box[3] + by


def _within(bounds, p):
    return bounds is None or (bounds[0] <= p[0] <= bounds[2] and bounds[1] <= p[1] <= bounds[3])


def _level(view, d, kind, scale):
    """A size's text put where its line goes as \a _aim has it, by how the page draws
    that text: it is measured, and drawn, for that"""
    if kind not in SIZES or not App.GuiUp:
        return
    d.recompute()
    y = _size_height(view.getEdgeByIndex(int(_subs(d)[0][4:])), scale, d.X.Value,
                     _text_place(None, d))
    if y is not None:
        d.Y = y


def _place_dimension(view, subs, kind, wanted, size, boxes, segments, bounds, scale, frames=()):
    """Where a dimension's text of \a size stands on paper: nearest
    \a wanted, the text clear (\a _place), and its lines clear of \a boxes
    (\a _dimension_lines), moved out further from what it measures as far as
    it must; failing that, the same on the other side of what it measures; failing
    that, moved in towards it, on either side.
    From \a frames, the callouts', which are in \a boxes too, its line keeps
    FRAME_CLEAR, or, with no room on that side, is just clear.
    A diameter's or radius's text stays as high as it is wanted, for its line to be
    level (\a _size_height): moved up or down, it would be aslant and its text turned
    along it"""
    level = kind in SIZES and _size_height(view.getEdgeByIndex(int(subs[0][4:])), scale,
                                           wanted[0], _text_place(size)) is not None
    xs, ys = [], []
    for sub in subs:
        if sub.startswith("Edge"):
            bb = view.getEdgeByIndex(int(sub[4:])).BoundBox
            xs += [bb.XMin * scale, bb.XMax * scale]
            ys += [bb.YMin * scale, bb.YMax * scale]
        elif sub.startswith("Vertex"):
            p = _paper(view, scale, view.getVertexByIndex(int(sub[6:])).Point)
            xs.append(p[0])
            ys.append(p[1])
    # The middle of what it measures
    mx = (min(xs) + max(xs)) / 2 if xs else 0.0
    my = (min(ys) + max(ys)) / 2 if ys else 0.0
    sides = [wanted]
    if kind == "DistanceX" or level:
        sides.append((wanted[0] if kind == "DistanceX" else 2 * mx - wanted[0],
                      2 * my - wanted[1] if kind == "DistanceX" else wanted[1]))
    elif kind == "DistanceY":
        sides.append((2 * mx - wanted[0], wanted[1]))
    elif kind == ALONG or kind in SIZES:
        sides.append((2 * mx - wanted[0], 2 * my - wanted[1]))
    else:
        sides.append((2 * mx - wanted[0], 2 * my - wanted[1]))
        # and close by, on either side, going out from there: its slant takes the
        # far ends off the sheet, or into the title block, before its text
        ux, uy = _across(view, subs, scale, kind)
        side = math.copysign(10.0, -(wanted[0] - mx) * uy + (wanted[1] - my) * ux)
        sides += [(mx - uy * s, my + ux * s) for s in (side, -side)]
    off = [_grown(b, FRAME_CLEAR) for b in frames]
    # Its lines too keep the room its text does: where they come is reckoned
    around = [_grown(b, GAP) for b in boxes]
    solid = [_grown(b, GAP) for b in boxes if not isinstance(b, _Line)]
    ways = [(want, clear, 1.0) for want in sides for clear in (off, [])]
    for want, clear, way in ways + [(want, [], -1.0) for want in sides[:2]]:
        # Out: from the middle of what it measures, where nearest, to its text
        near = [p for p, _q in _dimension_lines(view, subs, "", want, size, scale)]
        nx = sum(p[0] for p in near) / len(near) if near else mx
        ny = sum(p[1] for p in near) / len(near) if near else my
        ox, oy = want[0] - nx, want[1] - ny
        if kind == "DistanceX":
            ox = 0.0
        elif kind == "DistanceY" or level:
            oy = 0.0
        elif kind == "Distance":
            # square to what it measures
            ux, uy = _across(view, subs, scale)
            out = -ox * uy + oy * ux
            ox, oy = -uy * out, ux * out
        elif isinstance(kind, _Aslant):
            # along its extension lines
            ex, ey = kind.out()
            out = 1.0 if ox * ex + oy * ey >= 0 else -1.0
            ox, oy = ex * out, ey * out
        n = math.hypot(ox, oy)
        ox, oy = (ox / n, oy / n) if n > 1e-9 else (0.0, 1.0)
        ox, oy = ox * way, oy * way
        at, last = want, None
        for _ in range(TRIES // 4 if way > 0 else int(n / DIMENSION_STEP)):
            x, y = _place(at, size, boxes, segments, bounds, level=level)
            lines = _dimension_lines(view, subs, kind, (x, y), size, scale)
            # The last is its line, the others reach out to it; all on the sheet
            if all(_within(bounds, p) for line in lines for p in line) \
                    and not any(_clip(b, p, q) for b in solid for p, q in lines[:-1]) \
                    and not any(_clip(b, *lines[-1]) for b in around if lines) \
                    and not any(_clip(b, *lines[-1]) for b in clear if lines):
                return x, y
            if last is not None and math.hypot(x - last[0], y - last[1]) < 1e-9 \
                    and (at[0] - x) * ox + (at[1] - y) * oy > 1e-6 \
                    and not (_within(bounds, (at[0] - size[0] / 2, at[1] - size[1] / 2))
                             and _within(bounds, (at[0] + size[0] / 2, at[1] + size[1] / 2))):
                # At the sheet's edge: no further out, though it was asked for.
                # What is in its way puts it further out than it was asked for,
                # or not as far, and more than one step may ask for it
                break
            last = (x, y)
            at = (at[0] + ox * DIMENSION_STEP, at[1] + oy * DIMENSION_STEP)
    return _place(wanted, size, boxes, segments, bounds, level=level)


def _box(c, scale):
    """Where a callout's frame stands on paper now"""
    w, h = _size(c.Source, _height(c))
    x, y = c.X.Value * scale, c.Y.Value * scale
    return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)


def _holder(view):
    """The projection group, or the clip group, \a view is in, or None"""
    for o in view.InList:
        if (o.isDerivedFrom("TechDraw::DrawViewCollection")
                or o.isDerivedFrom("TechDraw::DrawViewClip")) and view in o.Views:
            return o
    return None


def _page(view):
    """The page \a view is on, itself or in a group on it"""
    for o in view.InList:
        if o.isDerivedFrom("TechDraw::DrawPage"):
            return o
    holder = _holder(view)
    return _page(holder) if holder is not None else None


def _on_sheet(view):
    """Where \a view stands on its page: in a projection group, or a clip
    group, its place is told from the group's"""
    x, y = view.X.Value, view.Y.Value
    holder = _holder(view)
    if holder is not None:
        at = _on_sheet(holder)
        x, y = x + at[0], y + at[1]
    return x, y


def _part_views(page):
    """The part views on \a page, those in its groups too"""
    out = []
    todo = list(page.Views)
    while todo:
        o = todo.pop(0)
        if o.isDerivedFrom("TechDraw::DrawViewCollection") \
                or o.isDerivedFrom("TechDraw::DrawViewClip"):
            todo += o.Views
        elif o.isDerivedFrom("TechDraw::DrawViewPart") and o not in out:
            out.append(o)
    return out


def _sources(view):
    out = list(view.Source)
    out += [o for o in getattr(view, "XSource", [])]
    return out


def _callouts(sources):
    """The PMI callouts of the sets whose part is one of the view's sources,
    or a solid of one (a Body's)"""
    out = []
    for s in sources:
        doc = s.Document
        for o in doc.Objects:
            if o.TypeId != "PMI::AnnotationSet" or not o.Part:
                continue
            part = o.Part
            if part is s or s in part.InListRecursive or part in s.OutListRecursive:
                for c in o.Group:
                    if c.TypeId in KINDS and c not in out:
                        out.append(c)
    return out


def _set_of(callout):
    for o in callout.InList:
        if o.TypeId == "PMI::AnnotationSet":
            return o
    return None


def _container(obj):
    """The placement of what \a obj is in, which a drawing view of it leaves out:
    it draws its source by the source's own Placement alone (ShapeExtractor)"""
    try:
        return obj.getGlobalPlacement() * obj.Placement.inverse()
    except AttributeError:
        return App.Placement()  # a group, whose members are drawn where they stand


class _Drawn:
    """Whatever is said "in the document's coordinates" here, while a view's
    annotations are imported, is in those its sources are drawn in: the
    document's, but for sources in a moved container (register 1134)"""

    now = None

    def __init__(self, sources):
        self.sources = [(s, _container(s).inverse()) for s in sources]
        first = self.sources[0][1] if self.sources else App.Placement()
        self.one = first if all(p.isSame(first, 1e-9) for _s, p in self.sources) else None

    def __enter__(self):
        self.before, _Drawn.now = _Drawn.now, self
        return self

    def __exit__(self, *args):
        _Drawn.now = self.before

    def of(self, obj):
        """What takes \a obj from where it stands to where it is drawn"""
        if self.one is not None:
            return self.one
        for s, to_drawn in self.sources:
            if obj is s or s in obj.InListRecursive or obj in s.OutListRecursive:
                return to_drawn
        return App.Placement()


def _placement(obj):
    """Where \a obj stands in the document's coordinates (_Drawn)"""
    if obj is None:
        return App.Placement()
    at = obj.getGlobalPlacement()
    return _Drawn.now.of(obj) * at if _Drawn.now is not None else at


def _global(obj, sub=""):
    """\a obj's shape, or its element \a sub, in the document's coordinates (_Drawn):
    a Body's solid is placed by the Body, which its own Placement is not"""
    shape = Part.getShape(obj, sub, needSubElement=bool(sub), transform=False).copy()
    shape.transformShape(_placement(obj).toMatrix())
    return shape


def _refs(obj):
    """What an annotation is on, one for each side that is on something: its
    References, as [(object, [element, ...]), ...], and after them a distance's or
    an angle's SecondReferences"""
    found = []
    for name in ("References", "SecondReferences"):
        refs = getattr(obj, name, None)
        if refs:
            found.append(refs)
    return found


def _faces_of(refs, kind="Face"):
    """The faces one side of an annotation is on (_refs), or its elements of
    another \a kind, in the document's coordinates"""
    found = []
    for obj, subs in refs:
        for sub in subs:
            if sub.startswith(kind):
                try:
                    found.append(_global(obj, sub))
                except Exception:
                    pass
    return found


def _feature_faces(callout):
    """The faces it is on, in the document's coordinates"""
    refs = _refs(callout)
    return _faces_of(refs[0]) if refs else []


def _on(faces, edge):
    """Whether a 3D edge lies on one of \a faces: its ends and its middle"""
    t0, t1 = edge.FirstParameter, edge.LastParameter
    pts = [Part.Vertex(edge.valueAt(t)) for t in (t0, (t0 + t1) / 2, t1)]
    return any(all(f.distToShape(p)[0] <= 1e-6 for p in pts) for f in faces)


class _Spots:
    """Where a leader ending in a dot may end on the faces of a feature seen
    straight on: places on paper on what the view shows of them, clear of its
    lines, none where the part in front covers the face. The one nearest a
    place is asked for: only it is looked at from the reader's side, which on
    a big part takes a while"""

    def __init__(self, view, shape, direction, offset, scale, segments, points, faces=()):
        """\a points: places on \a faces, 3D"""
        self.faces, self.scale = faces, scale
        self.paper = lambda p: (view.projectPoint(p, False) + offset) * scale
        self.shape, self.direction = shape, direction
        self.far = max(shape.BoundBox.DiagonalLength, 1.0) * 2
        self.seen = {}
        self.places = []
        on_paper = []
        for p in points:
            q = view.projectPoint(p, False) + offset
            on_paper.append(((q.x * scale, q.y * scale), p))
        # the lines near the face alone
        xs, ys = [at[0] for at, _p in on_paper], [at[1] for at, _p in on_paper]
        near = (min(xs) - DOT_CLEAR, min(ys) - DOT_CLEAR, max(xs) + DOT_CLEAR, max(ys) + DOT_CLEAR)
        segments = [(a, b) for a, b in segments if _clip(near, a, b)]
        placed = [(min([_distance(at, a, b) for a, b in segments] or [DOT_CLEAR]), at, p)
                  for at, p in on_paper]
        for clear in (DOT_CLEAR, DOT_CLEAR / 2, DOT_LEAST):
            self.places = [(at, p) for room, at, p in placed if room >= clear]
            if self.nearest(0, 0) is not None:
                return
        self.places = []

    def covered(self, point):
        """Whether something of the part is between a place and the reader, or
        the place is not there: of a section, cut away"""
        key = (round(point.x, 6), round(point.y, 6), round(point.z, 6))
        if key not in self.seen:
            off = 1e-3
            ray = Part.makeLine(point + self.direction * off,
                                point + self.direction * self.far)
            self.seen[key] = (ray.distToShape(self.shape)[0] < off / 2
                              or Part.Vertex(point).distToShape(self.shape)[0] > 1e-6)
        return self.seen[key]

    def holds(self, x, y):
        """Whether the place (x, y) on paper is on one of the faces, off its
        outline, and seen"""
        for f in self.faces:
            o, n = f.Surface.Position, f.Surface.Axis
            a = n.cross(App.Vector(1, 0, 0) if abs(n.x) < 0.9 else App.Vector(0, 1, 0)).normalize()
            b = n.cross(a)
            at = self.paper(o)
            u, v = self.paper(o + a) - at, self.paper(o + b) - at
            det = u.x * v.y - u.y * v.x
            if abs(det) < 1e-12:
                continue
            dx, dy = x - at.x, y - at.y
            p = o + a * ((dx * v.y - dy * v.x) / det) + b * ((dy * u.x - dx * u.y) / det)
            if not f.isInside(p, 1e-6, False):
                continue
            rim = min(w.distToShape(Part.Vertex(p))[0] for w in f.Wires)
            if rim * self.scale >= DOT_LEAST and not self.covered(p):
                return True
        return False

    def nearest(self, x, y, boxes=(), size=None):
        """The place nearest (x, y) on paper; None where the view shows nothing
        of the faces. For a frame of \a size there, one to its left or right,
        where there is one: a leader starts from the middle of a side, and to a
        place above or below runs through the frame's own text. And none under
        \a boxes, where there is another"""
        beside = size[0] / 2 + LEADER_LEAST if size else 0.0
        best = None
        for at, p in sorted(self.places, key=lambda s: math.hypot(s[0][0] - x, s[0][1] - y)):
            aside = abs(at[0] - x) >= beside
            free = not any(b[0] < at[0] < b[2] and b[1] < at[1] < b[3] for b in boxes)
            good = 2 * aside + free
            if (best is None or good > best[0]) and not self.covered(p):
                best = (good, at)
                if good == 3:
                    break
        return best[1] if best else None


def _distance(p, a, b):
    """From a point to a segment"""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0.0 if n < 1e-18 else min(max(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n, 0.0), 1.0)
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _towards(face, direction):
    """How a plane face stands to the reader: 1 seen straight on, -1 from
    behind, 0 edge-on; the cosine between for one aslant; None for one that is
    no plane"""
    if not isinstance(face.Surface, Part.Plane):
        return None
    u0, u1, v0, v1 = face.ParameterRange
    c = face.normalAt((u0 + u1) / 2, (v0 + v1) / 2).normalize().dot(direction)
    if abs(c) >= PARALLEL:
        return 1 if c > 0 else -1
    return 0 if abs(c) <= math.sqrt(1 - PARALLEL * PARALLEL) else c


def _points_on(face):
    """Places on a plane face, spread evenly, none in a hole of it"""
    turned = face.copy()
    axis = face.Surface.Axis
    turn = App.Placement(App.Vector(), App.Rotation(axis, App.Vector(0, 0, 1)))
    turned.transformShape((turn * App.Placement(-face.Surface.Position, App.Rotation())).toMatrix())
    box = turned.BoundBox
    step = max(box.XLength, box.YLength) / DOT_PLACES
    if step < 1e-9:
        return []
    out = []
    nx, ny = max(int(box.XLength / step), 1), max(int(box.YLength / step), 1)
    for half in (0.5, 0.0):
        if len(out) > DOT_PLACES:
            break  # the places between only for a narrow ring
        for i in range(nx + 1):
            for j in range(ny + 1):
                at = App.Vector(box.XMin + (i + half) * box.XLength / nx,
                                box.YMin + (j + half) * box.YLength / ny, box.ZMin)
                p = turn.inverse().multVec(at) + face.Surface.Position
                if face.isInside(p, 1e-7, False):
                    out.append(p)
    return out


def _visible(names):
    """(i, n): the view's visible edge i, projected from its source's Edge n"""
    return [(i, index) for i, (name, _source, index) in enumerate(names)
            if index > 0 and ";HLR:V" in name]


def _offset(view, names, shape):
    """What takes a point the view projects (projectPoint, about the
    document's origin) to its lines (about the middle of what it shows):
    a vector, unscaled and y up, from a visible edge whose ends agree, or,
    of a round part, that shows none with two ends, a circle's centre; or
    None"""
    centre = None
    for i, index in _visible(names):
        e3 = shape.Edges[index - 1]
        e2 = view.getEdgeByIndex(i)
        a3 = view.projectPoint(e3.valueAt(e3.FirstParameter), False)
        b3 = view.projectPoint(e3.valueAt(e3.LastParameter), False)
        a2, b2 = e2.valueAt(e2.FirstParameter), e2.valueAt(e2.LastParameter)
        for p3, q3 in ((a3, b3), (b3, a3)):
            off = a2 - p3
            if (q3 + off - b2).Length < 1e-6 and (a3 - b3).Length > 1e-6:
                return App.Vector(off.x, off.y, 0)
        if centre is None and isinstance(e3.Curve, Part.Circle) \
                and isinstance(e2.Curve, (Part.Circle, Part.Ellipse)):
            off = e2.Curve.Center - view.projectPoint(e3.Curve.Center, False)
            centre = App.Vector(off.x, off.y, 0)
    return centre


def _paper(view, scale, p):
    """A point of the view's edges (unscaled, y up) on paper"""
    return (p.x * scale, p.y * scale)


def _same_circle(edges, edge, direction):
    """Whether a 3D circle or arc shows, looked at along \a direction, where one of
    \a edges does: that edge, or the one in front of it at the other end of its hole"""
    def flat(p):
        return p - direction * p.dot(direction)

    def middle(e):
        return flat(e.valueAt((e.FirstParameter + e.LastParameter) / 2))

    for e in edges:
        if isinstance(e.Curve, Part.Circle) \
                and abs(e.Curve.Radius - edge.Curve.Radius) < 1e-6 \
                and (flat(e.Curve.Center) - flat(edge.Curve.Center)).Length < 1e-6 \
                and (e.isClosed() or edge.isClosed()
                     or (middle(e) - middle(edge)).Length < 1e-6):
            return True
    return False


def _end_on(view, names, shape, faces, direction, edges=()):
    """The view's longest circle of \a faces, or of the picked \a edges, whose
    axis is the view's: a cylinder seen end-on -- (i, its 2D edge) or None"""
    best = None
    for i, index in _visible(names):
        e = shape.Edges[index - 1]
        if not isinstance(e.Curve, Part.Circle):
            continue
        if abs(App.Vector(e.Curve.Axis).normalize().dot(direction)) < PARALLEL:
            continue
        if not _on(faces, e) and not _same_circle(edges, e, direction):
            continue
        e2 = view.getEdgeByIndex(i)
        if best is None or e2.Length > best[1].Length:
            best = (i, e2)
    return best


def _edge_on(view, names, shape, faces, direction):
    """The view's longest straight edge of a plane of \a faces seen edge-on:
    (i, its 2D edge) or None"""
    flat = [f for f in faces if isinstance(f.Surface, Part.Plane)
            and abs(f.Surface.Axis.dot(direction)) <= math.sqrt(1 - PARALLEL * PARALLEL)]
    best = None
    for i, index in _visible(names):
        e = shape.Edges[index - 1]
        if not isinstance(e.Curve, Part.Line) or not _on(flat, e):
            continue
        e2 = view.getEdgeByIndex(i)
        if e2.Length > 1e-6 and (best is None or e2.Length > best[1].Length):
            best = (i, e2)
    return best


def _unknown(dim):
    """Why no view gets \a dim: its kind is one _dimension does not draw; or None"""
    if dim.Type in ("Diameter", "Radius", "Width"):
        return None
    if dim.Type == "CurveLength":
        edge = _edge_of(dim)
        if edge is None:
            return KIND
        return CLOSED if edge.isClosed() else None
    if dim.Type not in ("Distance", "Angle", "AngularSize"):
        return KIND
    sides = _sides(dim)
    if len(sides) == 2 and all(any(isinstance(f.Surface, Part.Plane) for f in side)
                               for side in sides):
        return None
    if dim.Type == "AngularSize":
        return ANGLE
    if dim.Type == "Distance" and len(sides) == 2:
        # A hole's or a pin's rim stands for it as its face does
        axes = [_axis_of(refs) or _corner_of(refs) for refs in _refs(dim)]
        if all(axis or any(isinstance(f.Surface, Part.Plane) for f in side)
               for axis, side in zip(axes, sides)):
            return None
        return POINT
    # Of features that are gone there is nothing to say but that
    return AXIS if len(sides) == 2 and all(sides) else NO_FACE


def _sides(dim):
    """The faces of each of the two things \a dim is between"""
    refs = _refs(dim)
    if dim.Type in ("Width", "AngularSize"):
        return [[f] for f in (_faces_of(refs[0]) if refs else [])]
    return [_faces_of(side) for side in refs]


def _edge_of(dim):
    """The one edge a length along an edge is of, in the document's coordinates; or
    None: a file's may be of several, or along faces"""
    refs = _refs(dim)
    if dim.Type != "CurveLength" or len(refs) != 1:
        return None
    subs = [(obj, sub) for obj, names in refs[0] for sub in names]
    if len(subs) != 1 or not subs[0][1].startswith("Edge"):
        return None
    try:
        return _global(*subs[0])
    except Exception:
        return None


def _length_plan(view, names, shape, dim, scale, extent, at):
    """_dimension's for the length of an edge: where the view shows it whole and
    true, a straight one's between its ends, a curved one's along it"""
    edge = _edge_of(dim)

    def places(e):
        t0, t1 = e.FirstParameter, e.LastParameter
        return [e.valueAt(t) for t in (t0, (t0 + t1) / 2, t1)]

    for i, index in _visible(names):
        e3 = shape.Edges[index - 1]
        if abs(e3.Length - edge.Length) > 1e-6 * max(1.0, edge.Length) \
                or any(edge.distToShape(Part.Vertex(p))[0] > 1e-6 for p in places(e3)):
            continue
        e2 = view.getEdgeByIndex(i)
        if abs(e2.Length - dim.Nominal.Value) > 1e-4 * max(1.0, dim.Nominal.Value):
            continue  # seen aslant
        first, middle, last = places(e2)
        if isinstance(edge.Curve, Part.Line):
            found = []
            for p in (first, last):
                for n in range(len(view.getVertexNames())):
                    if (view.getVertexByIndex(n).Point - p).Length < 1e-4:
                        found.append(("Vertex%d" % n, None, p))
                        break
            return _distance_plan(dim, found, scale, extent, at) if len(found) == 2 else None
        if at is None:
            # Off its middle, to the side it bulges to
            out = middle - (first + last) / 2
            out = out.normalize() if out.Length > 1e-6 else App.Vector(0, 1, 0)
            at = (middle.x * scale + 10 * out.x, middle.y * scale + 10 * out.y)
        return ALONG, ["Edge%d" % i], at
    return None


def _axis_of(refs):
    """The axis of the hole or the pin one side of an annotation is on (_refs), or
    of its rim: (a point, its direction) in the document's coordinates, or None"""
    for obj, subs in refs:
        for sub in subs:
            try:
                e = _global(obj, sub)
            except Exception:
                continue
            c = e.Surface if sub.startswith("Face") else getattr(e, "Curve", None)
            if isinstance(c, (Part.Cylinder, Part.Circle)):
                return c.Center, App.Vector(c.Axis).normalize()
    return None


def _corner_of(refs):
    """The corner one side of an annotation is on (_refs), a vertex in the document's
    coordinates; or None: it is on something else, or on more"""
    corners = _faces_of(refs, "Vertex")
    return corners[0] if len(corners) == 1 and sum(len(subs) for _o, subs in refs) == 1 else None


def _point_in(view, p, offset):
    """The view's vertex where it shows the 3D point \\a p: (its name, the place), or
    None"""
    at = view.projectPoint(p, False) + offset
    for i in range(len(view.getVertexNames())):
        q = view.getVertexByIndex(i).Point
        if abs(q.x - at.x) < 1e-4 and abs(q.y - at.y) < 1e-4:
            return "Vertex%d" % i, q
    return None


def _hold(view, names, shape, refs, faces, direction, offset):
    """What a distance holds on to in the view for one of its two sides: (the
    view's element, its line's direction or None, a point of it) -- the line of a
    plane seen edge-on, a corner's point, or, looking along a hole's or a pin's
    axis, the view's own point at its centre; or None"""
    corner = _corner_of(refs)
    if corner is not None:
        found = _point_in(view, corner.Point, offset) if offset is not None else None
        return found and (found[0], None, found[1])
    axis = _axis_of(refs)
    if axis is None:
        found = _edge_on(view, names, shape, faces, direction)
        if found is None:
            return None
        i, e = found
        return "Edge%d" % i, e.Curve.Direction, e.valueAt((e.FirstParameter + e.LastParameter) / 2)
    if offset is None or abs(axis[1].dot(direction)) < PARALLEL:
        return None
    found = _point_in(view, axis[0], offset)
    return found and (found[0], None, found[1])


def _dimension(view, names, shape, dim, direction, scale, extent, at=None, offset=None):
    """How a PMI dimension is drawn in the view, measured from what the view
    shows: (TechDraw Type, [the view's elements], where its text wants to stand
    on paper -- \a at, where the 3D view has it, if given; a diameter's or
    radius's beside its circle all the same, its line level), or None when the view does
    not show it true"""
    if dim.Type in ("Diameter", "Radius"):
        faces = [f for refs in _refs(dim) for f in _faces_of(refs)]
        edges = [e for refs in _refs(dim) for e in _faces_of(refs, "Edge")]
        found = _end_on(view, names, shape, faces, direction, edges)
        if found is None:
            return None
        i, e2 = found
        cx, cy = _paper(view, scale, e2.Curve.Center)
        # To the right, its line level across the circle, its text as wide
        # as the place it is cleared for (an aslant one is turned along it).
        # An arc's to the side the arc is on, and its line where that is
        out = e2.Curve.Radius * scale + 10.0
        t = (e2.FirstParameter + e2.LastParameter) / 2
        right = e2.isClosed() or e2.valueAt(t).x >= e2.Curve.Center.x - 1e-6
        x = cx + (out if right else -out)
        place = _text_place(_text_size(dim, dim.Type))
        y = _size_height(e2, scale, x, place)
        if y is None:
            a = _aim(e2, right)
            x, y = cx + out * math.cos(a), cy + out * math.sin(a) - place[1]
        return dim.Type, ["Edge%d" % i], (x, y)
    if dim.Type == "CurveLength":
        return _length_plan(view, names, shape, dim, scale, extent, at)
    sides = _sides(dim)
    if len(sides) != 2:
        return None
    if dim.Type == "Distance":
        found = [_hold(view, names, shape, refs, side, direction, offset)
                 for refs, side in zip(_refs(dim), sides)]
        if None in found:
            return None
        return _distance_plan(dim, found, scale, extent, at)
    found = [_edge_on(view, names, shape, side, direction) for side in sides]
    if None in found:
        return None
    (i0, a), (i1, b) = found
    if dim.Type in ("Angle", "AngularSize"):
        # The side the 3D one measures, or none: never its supplement's number
        subs = ["Edge%d" % i0, "Edge%d" % i1]
        for kind in ANGLES:
            wedge = _Wedge(view, subs, scale, kind == "AngleBeside")
            if wedge.apex and abs(wedge.degrees() - dim.Nominal.Value) < ANGLE_SAME:
                return kind, subs, at
        return None
    return _distance_plan(dim, [("Edge%d" % i, e.Curve.Direction,
                                 e.valueAt((e.FirstParameter + e.LastParameter) / 2))
                                for i, e in found], scale, extent, at)


def _distance_plan(dim, found, scale, extent, at):
    """_dimension's for a distance between two of the view's lines or points,
    each (element, a line's direction or None, a point of it)"""
    (sub0, da, a), (sub1, db, b) = found
    if da is not None and db is not None and abs(abs(da.dot(db)) - 1) > 1e-9:
        return None
    # Measured along `across`: square to the lines, or from point to point
    line = da if da is not None else db
    across = App.Vector(-line.y, line.x, 0) if line is not None else b - a
    if across.Length < 1e-9:
        return None
    across.normalize()
    # The 3D one's own number, or none
    if abs(abs((b - a).dot(across)) - dim.Nominal.Value) > 1e-4 * max(1.0, dim.Nominal.Value):
        return None
    mid = ((a.x + b.x) * scale / 2, (a.y + b.y) * scale / 2)
    _x0, _y0, x1, y1 = extent
    if abs(across.y) < 1e-9:
        # Measured across, the text above the view
        return "DistanceX", [sub0, sub1], at or (mid[0], y1 + 10.0)
    if abs(across.x) < 1e-9:
        return "DistanceY", [sub0, sub1], at or (x1 + 10.0, mid[1])
    # Askew: off the middle, beside what is measured
    return "Distance", [sub0, sub1], \
        at or (mid[0] - 10 * across.y, mid[1] + 10 * across.x)


def _corners(view, names, shape, offset):
    """The corners the view shows: [(its vertex, the point in the document)]"""
    at = [view.getVertexByIndex(n).Point for n in range(len(view.getVertexNames()))]
    out = {}
    for _i, index in _visible(names):
        for v in shape.Edges[index - 1].Vertexes:
            p = view.projectPoint(v.Point, False) + offset
            for n, q in enumerate(at):
                if n not in out and abs(p.x - q.x) < 1e-4 and abs(p.y - q.y) < 1e-4:
                    out[n] = v.Point
                    break
    return sorted(out.items())


def _aslant_plan(view, names, shape, dim, to_doc, scale, offset):
    """_dimension's for a length the view shows aslant -- of a straight edge, or
    between two planes or corners: axonometric, its line and its extension lines as the 3D
    dimension's go, between two corners the view shows, one of each side and as
    high over the 3D one's plane as each other, for its line to be as long in the
    view as what it measures is. None where there are none, or the view looks
    along what is measured"""
    if offset is None:
        return None
    edge = _edge_of(dim)
    if edge is not None:
        if not isinstance(edge.Curve, Part.Line):
            return None
        sides = [[edge.Vertexes[0]], [edge.Vertexes[-1]]]
    elif dim.Type in ("Width", "Distance"):
        sides = _sides(dim)
        if dim.Type == "Distance" and len(sides) == 2:
            corners = [_corner_of(refs) for refs in _refs(dim)]
            sides = [[c] if c is not None else side for c, side in zip(corners, sides)]
        if len(sides) != 2 or not all(
                side and all(isinstance(s, Part.Vertex) or isinstance(s.Surface, Part.Plane)
                             for s in side) for side in sides):
            return None
    else:
        return None
    corners = _corners(view, names, shape, offset)
    found = [[(n, p) for n, p in corners
              if any(s.distToShape(Part.Vertex(p))[0] < 1e-6 for s in side)] for side in sides]
    rot = to_doc.Rotation.multiply(dim.Plane.Rotation)
    x, y, z = (rot.multVec(App.Vector(*v)) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
    text = to_doc.multVec(dim.Plane.multVec(_text3d(dim)))
    size = dim.Nominal.Value
    near = 1e-4 * max(1.0, size)

    def shown(v):
        p = view.projectPoint(v, False) - view.projectPoint(App.Vector(), False)
        return App.Vector(p.x, p.y, 0)

    line = shown(x)
    if line.Length < SHORTEST:
        return None  # looked at along it
    # Its extension lines lie in the 3D one's plane; that seen on edge, they
    # stand square to it
    for out, level in ((y, z), (z, y)):
        way = shown(out)
        if way.Length < SHORTEST or abs(line.cross(way).z) < LEAST_LEAN * line.Length * way.Length:
            continue
        pairs = []
        for a, p in found[0]:
            for b, q in found[1]:
                d = q - p
                if a != b and abs(abs(d.dot(x)) - size) < near and abs(d.dot(level)) < near:
                    pairs.append((round((p - text).Length + (q - text).Length, 6), a, b))
        if pairs:
            _far, a, b = min(pairs)
            at = view.projectPoint(text, False) + offset
            kind = _Aslant(math.degrees(math.atan2(line.y, line.x)),
                           math.degrees(math.atan2(way.y, way.x)))
            return kind, ["Vertex%d" % a, "Vertex%d" % b], (at.x * scale, at.y * scale)
    return None


def _dimensions(sources):
    """The PMI dimensions of the sets whose part is one of the view's sources"""
    out = []
    for s in sources:
        for o in s.Document.Objects:
            if o.TypeId != "PMI::AnnotationSet" or not o.Part:
                continue
            part = o.Part
            if part is s or s in part.InListRecursive or part in s.OutListRecursive:
                out += [c for c in o.Group if c.TypeId == "PMI::Dimension" and c not in out]
    return out


def _old_dimensions(view):
    """The dimensions of the view linked to a PMI dimension, by it. One whose
    3D dimension is gone has no link left: it stays, a plain dimension that
    still measures the drawing"""
    out = {}
    for o in view.Document.Objects:
        if not o.isDerivedFrom("TechDraw::DrawViewDimension") or o.Source is None:
            continue
        refs = o.References2D
        if refs and refs[0][0] == view:
            out.setdefault(o.Source.Name, []).append(o)
    return out


def _subs(d):
    out = []
    for obj, sub in d.References2D:
        out += list(sub) if isinstance(sub, (list, tuple)) else [sub]
    return out


def _old(view):
    """The callouts imported into the view before, by the PMI object each shows"""
    out = {}
    for o in view.Document.Objects:
        if o.isDerivedFrom("TechDraw::DrawPMICallout") and o.SourceView == view:
            out.setdefault(o.Source.Name if o.Source else None, []).append(o)
    return out


def _ending(c, callout, on_face, made=False):
    """The leader's end: a dot on a face, else a datum's triangle or an arrow on
    a line. One the user gave it of another kind is theirs, unless it is \a made
    just now"""
    ends = ("Filled Triangle", "Filled Arrow", "Dot")
    want = "Dot" if on_face else ends[0 if callout.TypeId == "PMI::Datum" else 1]
    if c.EndType != want and (made or c.EndType in ends):
        c.EndType = want


def _middle(places):
    return (sum(p[0] for p in places) / len(places), sum(p[1] for p in places) / len(places))


def _moved(c):
    at = c.ImportOffset
    if len(at) != 2:
        return True
    return (abs(c.X.Value - c.OriginX.Value - at[0]) > 1e-6
            or abs(c.Y.Value - c.OriginY.Value - at[1]) > 1e-6)


# Not in the view any more, but the user moved its mark: that stays as it is
KEPT = "you moved its mark, which stays as it is"


class Imported(tuple):
    """What an import did: (made, updated, removed), and `left`: the 3D ones it
    did not bring over, each with why -- [(callout or dimension, reason)]; `news`:
    whether one of those was not left out at the last import already"""

    left = ()
    news = True


# Why an annotation is not brought over
FACES_ELSEWHERE = "it faces another way"
NOT_SEEN = "its face is not seen in this view"
NO_FACE = "it is on no face"
NOT_TRUE = "the view does not show its true size"
ANGLE = "the angle of a cone is not brought over yet"
AXIS = "an angle to a hole or a pin is not brought over yet"
POINT = "a distance to an edge or a curved face is not brought over yet"
KIND = "dimensions of its kind are not brought over yet"
CLOSED = "the length of a closed edge is not brought over yet"
NO_PAGE = "the view is on no page"
DETAIL = "a detail view cannot take them yet"
NOT_DRAWN = "it was made, and is not on the page"


def importAnnotations(view, every=False, replace=False, sync=False):
    """Import or refresh the PMI callouts and dimensions of \\a view's source;
    with \\a every, those whose plane is not the view's too. With \\a replace
    -- the view looking another way than when they were placed -- the
    dimensions kept are placed again as new ones are (the callouts no one
    moved always are). With \\a sync, of a view drawn from a PMI view: one the
    user deleted from the page stays away, one taken out of the PMI view goes
    also where the user had moved it. Returns Imported -- (made, updated, removed), and what was
    left out with why -- or None when the
    view has no projection yet (nothing changes then: run it once the view
    is computed)"""
    with _Drawn(_sources(view)):
        return _import(view, every, replace, sync)


def _import(view, every, replace, sync=False):
    """importAnnotations, in the coordinates the view's sources are drawn in"""
    page = _page(view)
    sources = _sources(view)
    # Where it could not be seen nothing is made. A detail's lines do not tell
    # the edges of the part they are, so nothing says where a face is in it
    why = NO_PAGE if page is None else \
        DETAIL if view.isDerivedFrom("TechDraw::DrawViewDetail") else None
    if why:
        result = Imported(([], [], []))
        result.left = [(o, why) for o in _callouts(sources) + _dimensions(sources)]
        return result
    names = view.getEdgeNames()
    if not names:
        return None
    # The shape the view projected: its Edge n is a projected edge's
    # sourceIndex n (the same order: the projection works on a copy)
    if view.isDerivedFrom("TechDraw::DrawViewSection"):
        # A section projects what is left of the cut, in the document's
        # coordinates, edge for edge
        shape = view.getCutPieces()
    else:
        shape = Part.makeCompound([_global(o) for o in sources])
    if len(shape.Edges) != len(view.getProjectionShape().Edges):
        App.Console.PrintWarning("Import model annotations: %s's source is not the shape it "
                                 "projected; nothing imported\n" % view.Label)
        return None
    direction = App.Vector(view.Direction).normalize()
    # A view drawn from a PMI view shows what that one shows, whatever its plane
    pview = getattr(view, "PMIView", None)
    only = _members(pview) if pview is not None else None
    old = _old(view)
    known = _record(view) if pview is not None else {}
    if sync and only is not None:
        # Drawn at the last import and gone from the page since: by hand
        there = _on_page(view)
        deleted = [o for o in only if known.get(_key(o)) and _key(o) not in there]
        only = [o for o in only if o not in deleted]
    else:
        deleted = []
    scale = view.getScale()
    segments = _lines(view, names, scale)
    offset = _offset(view, names, shape)
    made, updated, keep, plans, left = [], [], set(), [], []
    for callout in _callouts(sources):
        pset = _set_of(callout)
        if pset is None:
            continue
        to_doc = _placement(pset.Part)
        normal = to_doc.Rotation.multVec(callout.Plane.Rotation.multVec(App.Vector(0, 0, 1)))
        square = abs(normal.dot(direction)) >= PARALLEL
        if only is not None:
            if callout not in only:
                continue
        elif not square and not every:
            left.append((callout, FACES_ELSEWHERE))
            continue
        faces = _feature_faces(callout)
        if not faces:
            left.append((callout, NO_FACE))
            continue
        at = to_doc.multVec(callout.Plane.multVec(_centre3d(callout)))
        spots, edge2d = None, None
        plane = [_towards(f, direction) for f in faces]
        if callout.TypeId == "PMI::DatumTarget":
            # On the target itself, wherever on the face that is
            facing = [f for f, c in zip(faces, plane) if c is not None and c > 1e-9]
            points = [to_doc.multVec(callout.Target.Base)] if facing else []
        elif None in plane:
            points = []  # a hole, a pin: on its rim or its outline, below
        else:
            points = [p for f, c in zip(faces, plane) if c > 1e-9 for p in _points_on(f)]
        if points and offset is not None:
            # A plane seen from in front: on it. On its outline a mark is the
            # next face's, seen edge-on there (register 871)
            spots = _Spots(view, shape, direction, offset, scale,
                           [] if callout.TypeId == "PMI::DatumTarget" else segments, points,
                           [f for f, c in zip(faces, plane) if c is not None and c > 1e-9])
            if not spots.places:
                spots = None
        if spots is None:
            # Its feature's longest visible edge: the leader's end, at its
            # middle; of edges as long, the one nearest where the frame stands
            # in 3D. Of a plane only where it is seen edge-on: the outline of
            # one seen from behind, or covered, is what is in front of it
            edged = [f for f, c in zip(faces, plane) if c is None or c == 0]
            found = []
            for i, (name, _source, index) in enumerate(names if edged else []):
                if index <= 0 or ";HLR:V" not in name:
                    continue
                edge3d = shape.Edges[index - 1]
                mid3d = edge3d.valueAt((edge3d.FirstParameter + edge3d.LastParameter) / 2)
                if min(f.distToShape(Part.Vertex(mid3d))[0] for f in edged) > 1e-6:
                    continue
                e2 = view.getEdgeByIndex(i)
                mid2d = e2.valueAt((e2.FirstParameter + e2.LastParameter) / 2)
                found.append((e2.Length, mid2d, mid3d, e2))
            if not found:
                left.append((callout, NOT_SEEN))
                continue
            longest = max(f[0] for f in found)
            _length, mid2d, mid3d, edge2d = min(
                (f for f in found if f[0] >= longest * (1 - 1e-6)),
                key=lambda f: (f[2] - at).Length)
            # The view's frame, a balloon's Origin and X/Y: unscaled, y up, as
            # getEdgeByIndex gives the edges (whatever its comment says)
            tip = (mid2d.x, mid2d.y)
            if square:
                # Where the 3D view shows it: the middle of its frame, projected
                away = view.projectPoint(at - mid3d, False)
                stand = (away.x, away.y)
            else:
                stand = (STAND_OFF, STAND_OFF)
            on = [f for f, c in zip(faces, plane) if c == 0
                  and f.distToShape(Part.Vertex(mid3d))[0] < 1e-6]
            if on:
                # On a plane's line: out of the part, where the plane looks to
                u0, u1, v0, v1 = on[0].ParameterRange
                out = view.projectPoint(on[0].normalAt((u0 + u1) / 2, (v0 + v1) / 2), False)
                out = App.Vector(out.x, out.y, 0).normalize()
                short = OUTSIDE / scale - (stand[0] * out.x + stand[1] * out.y)
                if short > 0:
                    stand = (stand[0] + short * out.x, stand[1] + short * out.y)
        else:
            stands = view.projectPoint(at, False) + offset
            wanted = (stands.x * scale, stands.y * scale)
            if not square:
                middle = spots.nearest(*_middle([p[0] for p in spots.places]))
                wanted = (middle[0] + STAND_OFF * scale, middle[1] + STAND_OFF * scale)
            tip = spots.nearest(*wanted)
            tip = (tip[0] / scale, tip[1] / scale)
            stand = (wanted[0] / scale - tip[0], wanted[1] / scale - tip[1])
        olds = old.get(callout.Name, [])
        c = olds[0] if olds else None
        for extra in olds[1:]:
            view.Document.removeObject(extra.Name)
        plans.append((callout, c, tip, stand, c is not None and _moved(c), edge2d, spots))
        if c is not None:
            keep.add(c.Name)
    # On paper: the moved ones where the user put them, and the ones kept;
    # each other nearest where the 3D view shows it, clear of those, of the
    # ones placed before it, of the view's lines and of the dimensions'
    bounds, boxes = _sheet(view)
    for callout, c, tip, _stand, moved, edge2d, spots in plans:
        if moved and spots is not None:
            # The frame where the user put it. Its end stays where it is if
            # that is on the face, as the user may have moved it too; an older
            # drawing's, on the face's outline, goes onto it
            if not spots.holds(c.OriginX.Value * scale, c.OriginY.Value * scale):
                near = spots.nearest(c.X.Value * scale, c.Y.Value * scale)
                c.OriginX, c.OriginY = near[0] / scale, near[1] / scale
                c.ImportOffset = []
            _ending(c, callout, True)
            updated.append(c)
            boxes.append(_box(c, scale))
        elif moved:
            # Its leader to the feature as it is now, the frame where it was
            # against it
            dx, dy = c.X.Value - c.OriginX.Value, c.Y.Value - c.OriginY.Value
            was = App.Vector(c.OriginX.Value, c.OriginY.Value, 0)
            half = None
            if callout.TypeId == "PMI::Datum":
                half = _size(callout, _height(c))[0] / 2 / scale
            got = _foot(edge2d, (c.X.Value, c.Y.Value), half) if half else None
            if got is not None:
                # Square to its line from where the frame is, the frame
                # moved only as the line has across itself: where it was
                # while the line stays
                f = got[0]
                a, b = edge2d.Vertexes[0].Point, edge2d.Vertexes[1].Point
                n = App.Vector(a.y - b.y, b.x - a.x, 0).normalize()
                across = (f[0] - c.OriginX.Value) * n.x + (f[1] - c.OriginY.Value) * n.y
                tip = f
                dx, dy = c.X.Value + across * n.x - f[0], c.Y.Value + across * n.y - f[1]
                # Its end slides with it along the line: placed by the user,
                # which no offset from it would tell any more
                c.ImportOffset = []
            elif edge2d.distToShape(Part.Vertex(was))[0] < 1e-3:
                # What it points at is where it was: so is the frame, to a hair,
                # its end alone aimed anew from there
                tip = _end(edge2d, tip, (c.X.Value, c.Y.Value))
                dx, dy = c.X.Value - tip[0], c.Y.Value - tip[1]
                c.ImportOffset = []
            else:
                tip = _end(edge2d, tip, (tip[0] + dx, tip[1] + dy))
            c.OriginX, c.OriginY = tip
            c.X, c.Y = tip[0] + dx, tip[1] + dy
            _ending(c, callout, False)
            updated.append(c)
            boxes.append(_box(c, scale))
    for source, olds in old.items():
        for c in olds:
            if c.Name not in keep and source is not None and c.Source is not None \
                    and _moved(c):
                boxes.append(_box(c, scale))
    # The dimensions: where the view shows what they measure true, linked
    # TechDraw dimensions on those edges. Planned first, for the frames to
    # keep clear of their extension lines -- out to where each is meant to
    # stand and a little further; made after, each moved out as far as its
    # text and lines must to clear the frames
    xs = [p[0] for seg in segments for p in seg] or [0.0]
    ys = [p[1] for seg in segments for p in seg] or [0.0]
    extent = (min(xs), min(ys), max(xs), max(ys))
    olddims = _old_dimensions(view)
    keepdims = set()
    dimplans = []
    # The user's own items stay where they are; what comes makes way
    taken, own = _taken(view)
    boxes += taken
    dimlines = list(own)
    for dim in _dimensions(sources):
        pset = _set_of(dim)
        if pset is None:
            continue
        to_doc = _placement(pset.Part)
        normal = to_doc.Rotation.multVec(dim.Plane.Rotation.multVec(App.Vector(0, 0, 1)))
        if only is not None:
            if dim not in only:
                continue
        if _unknown(dim):
            left.append((dim, _unknown(dim)))
            continue
        if only is None and abs(normal.dot(direction)) < PARALLEL and not every:
            left.append((dim, FACES_ELSEWHERE))
            continue
        at = None
        if abs(normal.dot(direction)) >= PARALLEL and offset is not None:
            # Where the 3D view has its text
            p = view.projectPoint(to_doc.multVec(dim.Plane.multVec(_text3d(dim))), False)
            at = ((p.x + offset.x) * scale, (p.y + offset.y) * scale)
        plan = _dimension(view, names, shape, dim, direction, scale, extent, at, offset)
        if plan is None and abs(normal.dot(direction)) < PARALLEL:
            plan = _aslant_plan(view, names, shape, dim, to_doc, scale, offset)
        if plan is None:
            left.append((dim, NOT_TRUE))
            continue
        kind, subs, wanted = plan
        ds = olddims.get(dim.Name, [])
        d = ds[0] if ds else None
        for extra in ds[1:]:
            view.Document.removeObject(extra.Name)
        size = _text_size(dim, kind)
        if kind == "Distance" or isinstance(kind, _Aslant):
            # turned along its line
            ux, uy = (abs(u) for u in _across(view, subs, scale, kind))
            size = size[0] * ux + size[1] * uy, size[0] * uy + size[1] * ux
        if kind in ANGLES:
            if d is not None and sorted(_subs(d)) == sorted(subs):
                subs = _subs(d)  # in the order it is drawn in
            if d is None or replace or _subs(d) != subs:
                subs, wanted = _place_angle(view, subs, kind == "AngleBeside", wanted, size,
                                            boxes, segments, dimlines, bounds, scale)
                # The frames are placed after, and make way for it
                lines = _dimension_lines(view, subs, kind, wanted, size, scale)
                dimlines += lines
                boxes += _angle_room(lines, _Wedge(view, subs, scale,
                                                   kind == "AngleBeside").text(wanted, size))
        if d is not None:
            # Where the user has it; on what the view shows now
            if d.Type != _type(kind):
                d.Type = _type(kind)
            if _subs(d) != subs:
                d.References2D = [(view, sub) for sub in subs]
            if d.MeasureAlongEdge != (kind == ALONG):
                d.MeasureAlongEdge = kind == ALONG
            _turned(d, kind)
            updated.append(d)
            keepdims.add(d.Name)
            if replace:
                # Where it stood says nothing of where it goes now
                dimplans.append((dim, kind, subs, wanted, size, d))
            else:
                # It stays: the frames keep off its line and its text
                at = (d.X.Value, d.Y.Value)
                stays = _dimension_lines(view, subs, kind, at, size, scale)
                dimlines += stays
                if kind in ANGLES:
                    boxes += _angle_room(stays, _Wedge(view, subs, scale, kind == "AngleBeside")
                                         .text(at, size))
                    continue
                if stays and kind in LINEAR:
                    boxes += _line_boxes(*stays[-1])
                boxes.append((at[0] - size[0] / 2, at[1] - size[1] / 2,
                              at[0] + size[0] / 2, at[1] + size[1] / 2))
        else:
            dimplans.append((dim, kind, subs, wanted, size, None))
        # Its extension lines, where what it measures puts them: its
        # dimension line moves out past the frames instead. The same for one
        # made before, for a frame to stand where it stood then
        if kind in LINEAR:
            dimlines += _dimension_lines(view, subs, kind, wanted, size, scale,
                                         DIMENSION_REACH)[:2]
    leaders = []
    # Those whose leader ends on a line first: a dot on a face finds another
    # place for itself, out of their way
    plans.sort(key=lambda p: p[6] is not None)
    for callout, c, tip, stand, moved, edge2d, spots in plans:
        if moved:
            continue
        size = _size(callout, _height(c))
        half = size[0] / 2 / scale if callout.TypeId == "PMI::Datum" and spots is None else None

        def end(x, y, edge2d=edge2d, mid=tip, half=half, spots=spots, size=size):
            """Its leader's end on paper for the frame at (x, y)"""
            if spots is not None:
                return spots.nearest(x, y, boxes, size)
            t = _end(edge2d, mid, (x / scale, y / scale), half)
            return (t[0] * scale, t[1] * scale)

        squared = None
        if half is not None:
            def squared(x, y, edge2d=edge2d, half=half):
                p = _square(edge2d, (x / scale, y / scale), half)
                return (p[0] * scale, p[1] * scale)

        wanted = ((tip[0] + stand[0]) * scale, (tip[1] + stand[1]) * scale)
        lines, hard = segments + dimlines + leaders, dimlines + leaders
        at = None
        if c is not None and not replace:
            # Made before and moved by no one: it stays where it points right
            # and is still clear, whatever has come round it since
            at = (c.X.Value * scale, c.Y.Value * scale)
            was = (c.OriginX.Value * scale, c.OriginY.Value * scale)
            if spots is not None:
                right = c.EndType == "Dot" and spots.holds(*was)
            else:
                to = end(*at)
                right = math.hypot(to[0] - was[0], to[1] - was[1]) < 1e-3
            if right and _stands(at, size, boxes, lines, bounds, was, hard):
                def end(_x, _y, was=was):
                    return was
            else:
                at = None
        if at is None and (spots is not None or isinstance(edge2d.Curve, Part.Circle)):
            # On a face, or a hole: outside the part's outline, where there is
            # room for it and its leader, across that, need not be long
            at = _outside(extent, wanted, (tip[0] * scale, tip[1] * scale), size, boxes, lines,
                          bounds, end, hard)
        x, y = at or _place(wanted, size, boxes, lines, bounds, tip=end, square=squared, hard=hard)
        boxes.append((x - size[0] / 2, y - size[1] / 2, x + size[0] / 2, y + size[1] / 2))
        # Its leader, for the next frames to keep off
        seg = _leader((x, y), size, end(x, y))
        if seg is not None:
            leaders.append(seg)
        if spots is not None:
            dot = end(x, y)
            tip = (dot[0] / scale, dot[1] / scale)
            # and no frame over it
            boxes.append((dot[0] - DOT_CLEAR, dot[1] - DOT_CLEAR,
                          dot[0] + DOT_CLEAR, dot[1] + DOT_CLEAR))
        else:
            to = end(x, y)
            tip = (to[0] / scale, to[1] / scale)
        stand = (x / scale - tip[0], y / scale - tip[1])
        if c is not None:
            _ending(c, callout, spots is not None)
            c.OriginX, c.OriginY = tip
            c.X, c.Y = tip[0] + stand[0], tip[1] + stand[1]
            c.ImportOffset = [stand[0], stand[1]]
            updated.append(c)
            continue
        c = view.Document.addObject("TechDraw::DrawPMICallout", "PMICallout")
        # Its view and place first: the page makes its item when it is
        # added, a child of the view it then knows
        c.SourceView = view
        c.Source = callout
        c.Label = callout.Label
        _ending(c, callout, spots is not None, made=True)
        c.OriginX, c.OriginY = tip
        c.X, c.Y = tip[0] + stand[0], tip[1] + stand[1]
        c.ImportOffset = [stand[0], stand[1]]
        if page is not None:
            page.addView(c)
        made.append(c)
        keep.add(c.Name)
    frames = [_box(c, scale) for c in made + updated
              if c.isDerivedFrom("TechDraw::DrawPMICallout")]
    # Of the distances the shortest first: a longer one makes way for it, out
    # from the part
    dimplans.sort(key=lambda p: p[0].Nominal.Value if p[1] in LINEAR else 0.0)
    for dim, kind, subs, wanted, size, d in dimplans:
        if kind in ANGLES:
            x, y = wanted  # its room was kept before the frames took theirs
        else:
            # A circle's size comes where the frames' leaders do, and keeps its text
            # off them: they would make way for it at the next import
            x, y = _place_dimension(view, subs, kind, wanted, size, boxes,
                                    segments + own + (leaders if kind in SIZES else []), bounds,
                                    scale, frames)
            if kind in SIZES:
                y = _size_height(view.getEdgeByIndex(int(subs[0][4:])), scale, x,
                                 _text_place(size)) or y
            boxes.append((x - size[0] / 2, y - size[1] / 2, x + size[0] / 2, y + size[1] / 2))
            lines = _dimension_lines(view, subs, kind, (x, y), size, scale)
            if lines and kind in LINEAR:
                # The next one's is not drawn on it
                boxes += _line_boxes(*lines[-1])
        if d is not None:
            d.X, d.Y = x, y
            _level(view, d, kind, scale)
            continue
        d = view.Document.addObject("TechDraw::DrawViewDimension", "Dimension")
        d.Type = _type(kind)
        d.MeasureType = "Projected"
        d.References2D = [(view, sub) for sub in subs]
        d.MeasureAlongEdge = kind == ALONG
        _turned(d, kind)
        d.Source = dim
        d.Label = dim.Label
        d.X, d.Y = x, y
        if page is not None:
            page.addView(d)
        _level(view, d, kind, scale)
        made.append(d)
        keepdims.add(d.Name)
    removed = []
    for olds in olddims.values():
        for d in olds:
            if d.Name not in keepdims:
                # What it measures not shown true in the view any more
                removed.append(d.Label)
                view.Document.removeObject(d.Name)
    for source, olds in old.items():
        for c in olds:
            if c.Name in keep:
                continue
            # Its 3D object gone, or its feature not shown: gone, unless
            # the user placed it where they want it. Taken out of the PMI
            # view it goes with a sync all the same
            taken_out = sync and only is not None and c.Source not in only
            if source is not None and c.Source is not None and _moved(c) and not taken_out:
                left = [(o, KEPT if o == c.Source else why) for o, why in left]
                continue
            removed.append(c.Label)
            view.Document.removeObject(c.Name)
    if page is not None:
        # One of an import that did not know the view's page, for the view was
        # in a projection group: on no page, and not seen
        there = set(o.Name for o in page.Views)
        for o in updated:
            if o.Name not in there:
                page.addView(o)
        # What counts is what is on the page
        there = set(o.Name for o in page.Views)
        left += [(o.Source, NOT_DRAWN) for o in made + updated if o.Name not in there]
        made = [o for o in made if o.Name in there]
        updated = [o for o in updated if o.Name in there]
    if only is not None:
        _remember(view, only + deleted, deleted)
    result = Imported((made, updated, removed))
    result.left = left
    result.news = any(_key(o) not in known for o, _why in left)
    return result


# Which annotations a drawing view's PMI view held when they were last imported
# (register 1162): its `PMIHeld`, for each "name#id" and "+" where it was drawn,
# "-" where it was left out. One the user deletes from the page is still "+", so
# a sync knows it from one that came into the PMI view since.


def _key(o):
    # the id too: a name is free again once its object is deleted
    return "%s#%d" % (o.Name, o.ID)


def _on_page(view):
    """The 3D annotations the page has of \\a view, by _key()"""
    out = set()
    for olds in list(_old(view).values()) + list(_old_dimensions(view).values()):
        out |= {_key(o.Source) for o in olds if o.Source is not None}
    return out


def _record(view):
    """{_key(): whether it was drawn} at the last import into \\a view. A page
    from before there was a record: what is on it"""
    if not hasattr(view, "PMIHeld"):
        return dict.fromkeys(_on_page(view), True)
    return {entry[:-1]: entry[-1:] == "+" for entry in view.PMIHeld}


def missing(view):
    """The annotations in the PMI view \\a view draws that its last import left
    out: they are on no page of it"""
    known = _record(view)
    return [o for o in _members(view.PMIView) if known.get(_key(o)) is False]


def _remember(view, members, deleted):
    """Record \\a members, those \\a deleted taken from the page by hand"""
    if not hasattr(view, "PMIHeld"):
        # Hidden, and an output: it asks for no recompute
        view.addProperty("App::PropertyStringList", "PMIHeld", "PMI",
                         "The annotations its PMI view had when they were last imported",
                         4 | 8 | 16)
    there = _on_page(view) | {_key(o) for o in deleted}
    now = sorted(_key(o) + ("+" if _key(o) in there else "-") for o in members)
    if list(view.PMIHeld) != now:
        view.PMIHeld = now


def leftOut(results):
    """What imports into views did not bring over, to tell the user once:
    [(reason, [the 3D annotations])], the most first. \a results: [(view, what
    importAnnotations returned)]. One another view of the page draws is not left
    out, nor one another of these views took -- but where nothing came at all,
    each is told of, for the user asked and sees nothing"""
    drawn, pages = set(), set()
    came = any(got is not None and (got[0] or got[1]) for _view, got in results)
    for view, _got in results if came else ():
        page = _page(view)
        if page is None or page.Name in pages:
            continue
        pages.add(page.Name)
        for o in view.Document.Objects:
            if o.isDerivedFrom("TechDraw::DrawPMICallout") \
                    or o.isDerivedFrom("TechDraw::DrawViewDimension"):
                source = getattr(o, "Source", None)
                if source is not None and _page(o) == page:
                    drawn.add((source.Document.Name, source.Name))
    why = {}
    for _view, got in results:
        for o, reason in got.left if got is not None else ():
            key = (o.Document.Name, o.Name)
            # The view that shows most of it says why
            if (reason == KEPT or key not in drawn) \
                    and why.get(key, (None, FACES_ELSEWHERE))[1] in (FACES_ELSEWHERE, reason):
                why[key] = (o, reason)
    reasons = {}
    for o, reason in why.values():
        reasons.setdefault(reason, []).append(o)
    return sorted(reasons.items(), key=lambda r: (-len(r[1]), r[0]))


# Pages from PMI views (docs/GDandT.md sec 9 item 6)



def _members(pview):
    """The callouts and dimensions \\a pview shows"""
    pset = _set_of(pview)
    return [o for o in (pset.Group if pset else []) if pview in getattr(o, "Views", [])]


def emptyViews(pviews):
    """The PMI views among \\a pviews that no annotation is in: [(view, how many
    annotations its part has, those of them that face its camera)]"""
    import PMI

    out = []
    for pv in pviews:
        if _members(pv):
            continue
        pset = _set_of(pv)
        all_ = [o for o in (pset.Group if pset else []) if hasattr(o, "Views")]
        out.append((pv, len(all_), PMI.facing(pv)))
    return out


def _template():
    """The template a new page gets: TechDraw's preference, else A4"""
    import os

    default = App.getResourceDir() + "Mod/TechDraw/Templates/A4_LandscapeTD.svg"
    pref = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Files").GetString(
        "TemplateFile", "")
    return pref if pref and os.path.isfile(pref) else default


def _standard_scale(s):
    """The largest of 1, 2, 5 times a power of ten that is no more than \\a s"""
    best = 1e-4
    for e in range(-4, 4):
        for k in (1.0, 2.0, 5.0):
            v = k * 10.0**e
            if v <= s * (1 + 1e-9):
                best = v
    return best


def _camera(pview):
    """\\a pview's camera, which is the document's: (rotation, the set's placement,
    its clipping plane). Of a part seen through a link, which is drawn where it
    stands itself, taken there with it (register 1276); a link that the view names
    itself is drawn as it stands"""
    import PMI

    pset = _set_of(pview)
    to_doc = pset.Part.getGlobalPlacement() if pset and pset.Part else App.Placement()
    named = [o for o in pview.Objects if not o.TypeId.startswith("PMI::")]
    own = App.Placement() if named else PMI.toOwnPlace(pview)
    return own.Rotation * pview.Camera.Rotation, to_doc, own * pview.ClipPlane


def _shown(pview):
    """What \\a pview shows of the model: its Objects, else its set's part"""
    objs = [o for o in pview.Objects if not o.TypeId.startswith("PMI::")]
    if not objs:
        pset = _set_of(pview)
        objs = [pset.Part] if pset and pset.Part else []
    return [o for o in objs if hasattr(o, "Shape")]


def _extent(objs, rot):
    """The size of \\a objs seen through a camera turned by \\a rot: (w, h)"""
    shape = Part.makeCompound([_global(o) for o in objs])
    shape.transformShape(App.Placement(App.Vector(), rot).inverse().toMatrix())
    box = shape.BoundBox
    return box.XLength, box.YLength


def _base_direction(normal, to_doc):
    """For a section across \\a normal: the direction of a base view that sees
    the cut edge-on, the front, the top or the right, whichever is square to
    it, in the set's frame turned by \\a to_doc; and its x direction"""
    for d, x in ((App.Vector(0, -1, 0), App.Vector(1, 0, 0)),
                 (App.Vector(0, 0, 1), App.Vector(1, 0, 0)),
                 (App.Vector(1, 0, 0), App.Vector(0, 1, 0))):
        d, x = to_doc.Rotation.multVec(d), to_doc.Rotation.multVec(x)
        if abs(d.dot(normal)) < 1e-6:
            return d, x
    # Askew: any direction square to it
    d = normal.cross(App.Vector(0, 0, 1))
    if d.Length < 1e-6:
        d = normal.cross(App.Vector(1, 0, 0))
    d.normalize()
    return d, normal.cross(d).normalize()


def _plan(pv):
    """How a drawing view draws the PMI view \\a pv: {"pview", "objs", "dir",
    "x", "size"}, and "section": (the base view's plan, the cut's normal, a
    point on it) when it is clipped square to its camera, "askew" when it is
    clipped otherwise. None when it shows no part"""
    objs = _shown(pv)
    if not objs:
        return None
    rot, to_doc, clip = _camera(pv)
    # The camera is the document's, the drawing its sources' container's
    drawn = _container(objs[0]).inverse()
    to_doc = drawn * to_doc
    z = (drawn.Rotation * rot).multVec(App.Vector(0, 0, 1))
    x = (drawn.Rotation * rot).multVec(App.Vector(1, 0, 0))
    plan = {"pview": pv, "objs": objs, "dir": z, "x": x, "size": _extent(objs, rot)}
    if pv.Clip:
        normal = (drawn.Rotation * clip.Rotation).multVec(App.Vector(0, 0, 1))
        if abs(normal.dot(z)) >= PARALLEL:
            bd, bx = _base_direction(normal, to_doc)
            brot = drawn.Rotation.inverted() * App.Rotation(bx, bd.cross(bx), bd, "ZXY")
            base = {"pview": None, "objs": objs, "dir": bd, "x": bx,
                    "size": _extent(objs, brot)}
            plan["section"] = (base, normal, drawn.multVec(clip.Base))
        else:
            plan["askew"] = True
    return plan


def drawnWhole(views):
    """Those of \a views drawn whole though their PMI view is cut open: its cut is
    tilted against its camera, and a section looks along its cut (register 1481)"""
    return [v for v in views if getattr(v, "PMIView", None) is not None
            and (_plan(v.PMIView) or {}).get("askew")]


# A section's symbols, those easily misread left out
LETTERS = "ABCDEFGHJKLMNPRSTUVWXYZ"


def _draw(doc, plan, letters):
    """The drawing view of a \\a plan, on no page yet; a section's symbol the
    next of \\a letters, its base view drawn before it"""
    pv = plan["pview"]
    if "section" in plan:
        base, normal, origin = plan["section"]
        dv = doc.addObject("TechDraw::DrawViewSection", "PMIDrawing")
        dv.BaseView = base["view"]
        dv.SectionNormal = normal
        dv.SectionOrigin = origin
        dv.SectionSymbol = next(letters, "A")
    else:
        dv = doc.addObject("TechDraw::DrawViewPart",
                           "PMIDrawing" if pv is not None else "PMIDrawingBase")
    plan["view"] = dv
    # Numbered as its name is
    dv.Label = dv.Name.replace("PMIDrawing", "PMI Drawing").replace("Base", " Base")
    dv.Source = plan["objs"]
    dv.Direction = plan["dir"]
    dv.XDirection = plan["x"]
    dv.ScaleType = "Page"
    if pv is not None:
        dv.addProperty("App::PropertyLinkGlobal", "PMIView", "PMI",
                       "The PMI view it draws: its annotations are the ones imported")
        dv.PMIView = pv
        # What it has now is what the import to come is of: the page is
        # not out of date meanwhile
        _remember(dv, _members(pv), [])
        dv.Caption = pv.Label
    return dv


def _spot(bounds, boxes, w, h):
    """The middle of a free place \\a w by \\a h within \\a bounds and clear of
    \\a boxes, looked for from the top left, with room for annotations round it
    if there is any such; None where there is none"""
    if bounds is None:
        return None
    for room in SPOT_ROOM:
        half = (w / 2 + room, h / 2 + room)
        y = bounds[3] - half[1]
        while y - half[1] >= bounds[1]:
            x = bounds[0] + half[0]
            while x + half[0] <= bounds[2]:
                if not any(b[0] < x + half[0] and b[2] > x - half[0]
                           and b[1] < y + half[1] and b[3] > y - half[1] for b in boxes):
                    return x, y
                x += SPOT_STEP
            y -= SPOT_STEP
    return None


def _put_on(page, plans):
    """Draw \\a plans on a \\a page that has views already, which stay as they
    are, and its scale: each in a free place of the sheet, a section with its
    base view under it, or beside the sheet where it has no room"""
    doc, scale = page.Document, page.Scale
    used = {getattr(o, "SectionSymbol", "") for o in page.Views}
    letters = iter([c for c in LETTERS if c not in used])
    beside = page.PageHeight - BORDER[3]
    for plan in plans:
        if plan["pview"] is None:
            continue  # with the section on it
        group = [plan] + ([plan["section"][0]] if "section" in plan else [])
        for p in reversed(group):
            page.addView(_draw(doc, p, letters))
        dv = plan["view"]
        w = max(p["size"][0] for p in group) * scale
        high = [p["size"][1] * scale for p in group]
        h = sum(high) + BASE_APART * (len(group) - 1)
        # _sheet() is of the sheet itself then, and without the base view
        dv.X = dv.Y = 0
        for p in group[1:]:
            p["view"].X = p["view"].Y = -1e4
        bounds, boxes = _sheet(dv)
        at = _spot(bounds, boxes + plan.get("others", []), w, h)
        if at is None:
            at = page.PageWidth + BORDER[2] + w / 2, beside - h / 2
            beside -= h + BASE_APART
        top = at[1] + h / 2
        for p, tall in zip(group, high):
            p["view"].X, p["view"].Y = at[0], top - tall / 2
            top -= tall + BASE_APART
        # Those to come keep off it, though it is not projected yet
        for other in plans:
            other.setdefault("others", []).append(
                (at[0] - w / 2, at[1] - h / 2, at[0] + w / 2, at[1] + h / 2))


def _lay_out(page, plans):
    """Draw \\a plans on an empty \\a page, in a grid, at a scale for them"""
    doc = page.Document
    tpl = page.Template
    width = tpl.Width.Value if tpl else 297.0
    height = tpl.Height.Value if tpl else 210.0
    # A grid over the sheet above the title block, filled down the columns
    # -- a view from above over the one from the front, as third angle has
    # them -- each row as tall as its tallest view, each column as wide as
    # its widest, what is left shared out evenly between them and the edges
    # for the annotations
    rows = int(math.ceil(math.sqrt(len(plans))))
    cols = int(math.ceil(len(plans) / float(rows)))
    left, _bottom, right, top = BORDER
    bottom = min(TITLE_BLOCK, height / 3)
    aw, ah = width - left - right, height - top - bottom
    colw, rowh = [0.0] * cols, [0.0] * rows
    for i, plan in enumerate(plans):
        c, r = divmod(i, rows)
        colw[c] = max(colw[c], plan["size"][0])
        rowh[r] = max(rowh[r], plan["size"][1])
    fit = min(aw * FILL / sum(colw) if sum(colw) > 1e-9 else 1e9,
              ah * FILL / sum(rowh) if sum(rowh) > 1e-9 else 1e9)
    page.Scale = scale = _standard_scale(fit if fit < 1e9 else 1.0)

    def spans(sizes, avail):
        """Each row's or column's middle, from the start: what is left shared
        out evenly between them and the sheet's edges, for the annotations
        around each"""
        extra = (avail - sum(sizes) * scale) / (len(sizes) + 1)
        out, at = [], extra
        for sz in sizes:
            out.append(at + sz * scale / 2)
            at += sz * scale + extra
        return out

    xs, ys = spans(colw, aw), spans(rowh, ah)
    letters = iter(LETTERS)
    # A section's base made first, for the section to cut it
    order = sorted(range(len(plans)), key=lambda i: "section" in plans[i])
    for i in order:
        plan = plans[i]
        c, r = divmod(i, rows)
        dv = _draw(doc, plan, letters)
        # Placed once on the page: adding it puts it at the middle
        page.addView(dv)
        dv.X = left + xs[c]
        dv.Y = height - top - ys[r]


def pageFromViews(pviews, page=None, annotate=True):
    """A TechDraw page drawing \\a pviews, PMI views: for each, a part view
    looking as its camera does at what it shows, named "PMI Drawing", the PMI
    view's name its caption, linked to it (`PMIView`). A view clipped square to
    its camera is a section view, cut where it is clipped, the material in
    front taken away, on a base view seeing the cut edge-on. Laid out in a
    grid above the title block at one standard scale; on a \\a page that has
    views already in its free places (_put_on). With \\a annotate,
    each view's callouts and dimensions are imported -- at once headless,
    where a view projects in place; in the GUI the command imports them once
    the projections are back. Returns (page, [the views drawing them])."""
    plans = []
    for pv in pviews:
        plan = _plan(pv)
        if plan is None:
            App.Console.PrintWarning("Page from PMI views: %s shows no part; left out\n"
                                     % pv.Label)
            continue
        # The command tells it with what else there is to tell
        if plan.get("askew") and annotate:
            App.Console.PrintWarning(
                "Page from PMI views: %s is clipped askew to its camera, which a "
                "section cannot show; drawn whole\n" % pv.Label)
        plans.append(plan)
        if "section" in plan:
            # Under it, as a view from above sits over the front one
            plans.append(plan["section"][0])
    if not plans:
        return page, []
    doc = plans[0]["objs"][0].Document
    if page is None:
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tpl.Template = _template()
        page.Template = tpl
    if page.Views:
        _put_on(page, plans)
    else:
        _lay_out(page, plans)
    doc.recompute()
    views = [plan["view"] for plan in plans if plan["pview"] is not None]
    if annotate:
        for dv in views:
            # In the GUI a projection is not back yet and imports nothing:
            # the command imports each once it is
            importAnnotations(dv)
    return page, views


# A page's views following their PMI views' cameras changed later


def pmiViews(objs):
    """The drawing views among \\a objs drawn from a PMI view (their
    `PMIView`), a page standing for those on it"""
    out = []
    for o in objs:
        views = o.Views if o.isDerivedFrom("TechDraw::DrawPage") else [o]
        for v in views:
            if getattr(v, "PMIView", None) is not None and v not in out:
                out.append(v)
    return out


def _differs(a, b):
    return not App.Vector(a).isEqual(App.Vector(b), 1e-9)


def _changes(dv, plan):
    """What \\a dv, drawing \\a plan's PMI view, would have set to look as
    it does now: [(object, property, value)]"""
    out = []
    if set(dv.Source) != set(plan["objs"]):
        out.append((dv, "Source", plan["objs"]))
    for prop, key in (("Direction", "dir"), ("XDirection", "x")):
        if _differs(getattr(dv, prop), plan[key]):
            out.append((dv, prop, plan[key]))
    if "section" in plan:
        base, normal, origin = plan["section"]
        bv = dv.BaseView
        if set(bv.Source) != set(base["objs"]):
            out.append((bv, "Source", base["objs"]))
        for prop, key in (("Direction", "dir"), ("XDirection", "x")):
            if _differs(getattr(bv, prop), base[key]):
                out.append((bv, prop, base[key]))
        if _differs(dv.SectionNormal, normal):
            out.append((dv, "SectionNormal", normal))
        if _differs(dv.SectionOrigin, origin):
            out.append((dv, "SectionOrigin", origin))
    return out


def _other_kind(dv, plan):
    """Whether \\a dv is a section and \\a plan's PMI view is not cut now, or the
    other way round: another view has to take its place"""
    return dv.isDerivedFrom("TechDraw::DrawViewSection") != ("section" in plan)


def _imported(dv):
    """What the import made in \\a dv: its callouts and its dimensions"""
    return [o for olds in list(_old(dv).values()) + list(_old_dimensions(dv).values())
            for o in olds]


def _own_base(dv):
    """The base view of \\a dv, a section, where it is there for that alone"""
    base = dv.BaseView if dv.isDerivedFrom("TechDraw::DrawViewSection") else None
    if base is None or getattr(base, "PMIView", None) is not None:
        return None
    others = [o for o in base.InList if o != dv and not o.isDerivedFrom("TechDraw::DrawPage")]
    return None if others else base


def lostBySync(views):
    """What syncViews() takes off the page with those of \\a views it has to draw
    as another kind of view, a section or none: the user's own dimensions, notes
    and views on them, which hold on to lines that are not there then"""
    out = []
    for dv in pmiViews(views):
        plan = _plan(dv.PMIView)
        if plan is None or not _other_kind(dv, plan):
            continue
        made = _imported(dv)
        out += [o for o in dv.InList if o not in made and o not in out
                and o.isDerivedFrom("TechDraw::DrawView")]
    return out


# What of how the user set the view up goes to the one that takes its place
_KEPT_OF_VIEW = ("ScaleType", "Scale", "Rotation", "LockPosition", "Caption", "CoarseView",
                 "HardHidden", "SmoothVisible", "SeamVisible", "IsoVisible", "SmoothHidden",
                 "SeamHidden", "IsoHidden", "IsoCount")
_KEPT_OF_LOOK = ("LineWidth", "HiddenWidth", "IsoWidth", "ExtraWidth", "ArcCenterMarks",
                 "CenterScale", "ShowSectionLine", "KeepLabel")


def _beside(page, y, high, base):
    """The height on \a page of a base view \a base high, for a section \a high
    at \a y: under it, or over it, nearer where the sheet ends, or on whichever
    side it runs off the sheet least"""
    tpl = page.Template
    top = (tpl.Height.Value if tpl is not None else 210.0) - BORDER[3]
    places = [y + side * ((high + base) / 2 + apart)
              for apart in (BASE_APART, BASE_NEAR) for side in (-1, 1)]
    return min(places, key=lambda at: max(0.0, BORDER[1] - (at - base / 2),
                                          at + base / 2 - top))


def _redraw(dv, plan):
    """A view drawing \\a plan in the place of \\a dv, which draws the same PMI
    view and is of the other kind, a section or none. It has its place on the
    page, its scale and its name, and what was imported into it"""
    doc, page = dv.Document, _page(dv)
    used = {getattr(o, "SectionSymbol", "") for o in page.Views}
    letters = iter([c for c in LETTERS if c not in used])
    x, y = dv.X.Value, dv.Y.Value
    if "section" in plan:
        base = plan["section"][0]
        bv = _draw(doc, base, letters)
        page.addView(bv)
        bv.ScaleType, bv.Scale = dv.ScaleType, dv.Scale
        bv.X, bv.Y = x, _beside(page, y, plan["size"][1] * dv.getScale(),
                                base["size"][1] * dv.getScale())
    new = _draw(doc, plan, letters)
    page.addView(new)
    for prop in _KEPT_OF_VIEW:
        if hasattr(dv, prop) and hasattr(new, prop) and getattr(new, prop) != getattr(dv, prop):
            setattr(new, prop, getattr(dv, prop))
    if App.GuiUp:
        for prop in _KEPT_OF_LOOK:
            if hasattr(dv.ViewObject, prop) and hasattr(new.ViewObject, prop):
                setattr(new.ViewObject, prop, getattr(dv.ViewObject, prop))
    new.X, new.Y = x, y
    if hasattr(dv, "PMIHeld"):
        new.PMIHeld = dv.PMIHeld
    for o in _imported(dv):
        if o.isDerivedFrom("TechDraw::DrawPMICallout"):
            o.SourceView = new
        else:
            # The lines it holds on to the import finds
            o.References2D = [(new, sub) for sub in _subs(o)]
    label, base = dv.Label, _own_base(dv)
    for o in lostBySync([dv]) + [dv] + ([base] if base is not None else []):
        if o in doc.Objects:
            doc.removeObject(o.Name)
    new.Label = label
    return new


def outOfSync(dv):
    """Whether \\a dv, drawn from a PMI view, no longer looks as its camera
    does or at what it shows, or that view has other annotations than when they
    were last imported: what would change, [(object, property, value)] -- empty
    when nothing -- or a str saying why it cannot follow"""
    plan = _plan(dv.PMIView)
    if plan is None:
        return "its PMI view shows no part"
    if _other_kind(dv, plan):
        out = [(dv, "Section", "section" in plan)]
    else:
        out = _changes(dv, plan)
    now = {_key(o) for o in _members(dv.PMIView)}
    if now != set(_record(dv)):
        # Written by the import that brings them
        out.append((dv, "PMIHeld", sorted(now)))
    return out


def looksOtherwise(got):
    """Whether what outOfSync() returned changes how the view looks, and not
    only which annotations it has"""
    return any(prop != "PMIHeld" for _obj, prop, _value in got)


def syncViews(views, annotate=True, lose=False):
    """Make each drawing view of \\a views (a page standing for those on it)
    drawn from a PMI view look again as that one's camera does, at what it
    shows -- its direction, its x direction, its source, a section's cut and
    its base view -- and, with \\a annotate, import its annotations again: the
    dimensions and the callouts no one moved placed anew where it looks another
    way now, else left where they are; those that came into the PMI view since
    come, those taken out go, and one the user deleted from the page stays away
    (register 1162). Headless a view
    projects in place; in the GUI the command imports them once the
    projections are back. The page's scale and the views' places stay.
    One whose PMI view is cut now and was not, or the other way round, another
    view takes the place of, which is the one returned; where that takes
    something of the user's own off the page (lostBySync()) only with \\a lose.
    Returns (synced, [(view, why) for those that cannot follow])"""
    synced, left, turned = [], [], []
    for dv in pmiViews(views):
        got = outOfSync(dv)
        redraw = not isinstance(got, str) and any(prop == "Section" for _o, prop, _v in got)
        if redraw and not lose:
            lost = lostBySync([dv])
            if lost:
                got = "it would lose %s" % ", ".join(o.Label for o in lost)
        if isinstance(got, str):
            App.Console.PrintWarning("Sync PMI views: %s cannot follow: %s\n"
                                     % (dv.Label, got))
            left.append((dv, got))
            continue
        if not got:
            continue
        if redraw:
            new = _redraw(dv, _plan(dv.PMIView))
            synced.append(new)
            turned.append(new)
            continue
        for obj, prop, value in got:
            if prop != "PMIHeld":
                setattr(obj, prop, value)
        synced.append(dv)
        if looksOtherwise(got):
            turned.append(dv)
    if synced:
        synced[0].Document.recompute()
        if annotate:
            for dv in synced:
                importAnnotations(dv, replace=dv in turned, sync=True)
            synced[0].Document.recompute()
    return synced, left


# A page out of sync, said (docs/GDandT.md sec 10.29): after a recompute a
# page with drawing views a PMI view's camera no longer matches, or that lack
# annotations it has now, is marked --
# `PMIOutOfSync` on it, which its tree icon shows as a page not kept up to
# date -- and the Report view names each such view once for what changed.
# Nothing is drawn again but by Sync PMI Views.

_said = {}


# What changed, as a user calls it
_CHANGED = {"Source": "the parts it shows",
            "Direction": "the direction it looks in",
            "XDirection": "the direction it looks in",
            "SectionNormal": "where it is cut",
            "SectionOrigin": "where it is cut",
            "Section": "whether it is cut open",
            "PMIHeld": "the annotations in it"}


def markOutOfSync(doc):
    """Mark each page of \a doc whose views drawn from PMI views no longer
    look as those do (outOfSync), and say so once per change. Returns the
    pages marked"""
    marked = []
    for page in doc.findObjects("TechDraw::DrawPage"):
        views = pmiViews([page])
        if not views and not hasattr(page, "PMIOutOfSync"):
            continue
        stale = False
        for dv in views:
            try:
                got = outOfSync(dv)
            except Exception:
                continue
            key = doc.Name + "#" + dv.Name
            if not got:
                _said.pop(key, None)
                continue
            stale = True
            what = got if isinstance(got, str) else ", ".join(
                sorted({_CHANGED.get(prop, prop) for _, prop, _ in got}))
            if _said.get(key) != what:
                _said[key] = what
                # One that cannot follow, Sync PMI Views leaves too
                cure = ("" if isinstance(got, str)
                        else "; Sync PMI Views (Page menu) draws it again")
                App.Console.PrintWarning(
                    "%s: %s no longer looks as its PMI view %s does (%s)%s\n"
                    % (page.Label, dv.Label, dv.PMIView.Label, what, cure))
        if not hasattr(page, "PMIOutOfSync"):
            if not stale:
                continue
            # Not saved, not recomputed for: what the views are now decides it
            page.addProperty("App::PropertyBool", "PMIOutOfSync", "PMI",
                             "Its views drawn from PMI views no longer look as those do: "
                             "Sync PMI Views draws them again", 8 | 16 | 32)
            page.setEditorMode("PMIOutOfSync", 1)
        if page.PMIOutOfSync != stale:
            page.PMIOutOfSync = stale
        if stale:
            marked.append(page)
    return marked
