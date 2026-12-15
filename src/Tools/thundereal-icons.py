#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Draw the Thundereal icon set from one description of the mark.

The mark is the T-strike: a bar seen a little from below, struck through by
a two-pointed bolt. Everything that shows it is written from the geometry
here, so a change to the mark is made once and the files follow:

    src/Gui/Icons/thundereal.svg            the application icon, on no ground
    src/Gui/Icons/thundereal-16.svg         the same, fitted to 16 px
    src/Gui/Icons/thundereal-mark.svg       the mark alone, for other grounds
    src/Gui/Icons/thundereal-doc*.svg       the .TStd document icon
    src/Gui/Icons/*.png, thundereal.xpm     rasters for XDG and Qt resources
    src/Main/thundereal.ico, the installer's Thundereal.ico
                                            Windows
    src/MacAppBundle/.../thundereal*.icns   macOS
    src/Gui/Stylesheets/images_*/background_thundereal*.svg, .png
                                            the empty-window watermark
    src/Gui/Icons/thundereal-package.svg    the package box, the mark going in
    src/Gui/Renderer/wasm/thundereal-favicon.html
                                            the browser viewer's tab icon
    src/Mod/TechDraw/Branding/thundereal-logo.svg
                                            the drawing templates' title-block logo

FreeCAD's own artwork stays beside each of these under its own name, and the
build switch THUNDEREAL_IDENTITY picks one set; this script only reads
upstream's package box, to dress it.

Run it with the conda environment's Python, which has PySide6 and Pillow:

    QT_QPA_PLATFORM=offscreen .conda/run.sh python src/Tools/thundereal-icons.py

The document icon's "TStd" is set in DejaVu Sans Bold and written as outlines,
so the font is needed here and nowhere the icon is shown.
"""

import io
import os
import re
import sys

from PIL import Image
from PySide6 import QtCore, QtGui, QtSvg

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ICONS = os.path.join(ROOT, "src", "Gui", "Icons")
SHEETS = os.path.join(ROOT, "src", "Gui", "Stylesheets")
MAC = os.path.join(ROOT, "src", "MacAppBundle", "FreeCAD.app", "Contents", "Resources")

K = dict(
    tile="#1B2744",
    # The bar: its bottom face is the lit one, it catches the strike's light.
    barBottom="#9CC0FF",
    barFront="#4F86F0",
    barSide="#2552C4",
    hole="#0F1730",
    strike="#FFB21E",
    strikeSide="#C26F00",
    page="#F5F7FC",
    pageEdge="#8E9AB8",
    fold="#D6DDEC",
    ink="#16203A",
    # The application icon's thin edge, which holds it on a light ground and
    # all but vanishes on a dark one
    edge="#16203A",
)
# The application icon's bar bottom face, lit by the strike where it comes
# out: warm at the strike, brightening to near-white, its own blue at the ends
# (a radial gradient's stops; None is the face's own colour). The light
# brightens the face: mixed into the blue, the amber would go grey.
LIT = [(0, "#FFC85A"), (0.3, "#FFD98C"), (0.62, "#EEF0F8"), (1, None)]

# All in a 64-unit square. The bar is a box whose depth runs along (5, 3): a
# front face, and the bottom and right side that a view from a little below
# shows.
BAR_FRONT = [(10, 7), (48, 7), (48, 19), (10, 19)]
BAR_BOTTOM = [(10, 19), (48, 19), (53, 22), (15, 22)]
BAR_SIDE = [(48, 7), (53, 10), (53, 22), (48, 19)]
# One strike with two points, drawn as if there were no bar; the bar is put
# over it, and the strike comes out of a hole in the bar's bottom face.
STRIKE = [(37, 0.5), (33, 33), (44, 33), (24, 59), (28, 43), (15, 43)]
STRIKE_DEPTH = (2, 1.2)
HOLE = [(25.5, 19.6), (36.2, 19.6), (39.2, 21.4), (28.5, 21.4)]
EXIT = 19.9

# The application icon's mark is wider (docs/HandsOnQueue.md entry 175, the
# user's "C", 2026-10-19): with no tile, the mark above is narrow beside other
# programs' icons, and it reaches the top and the bottom already, so it cannot
# grow. The bar runs to nearly the full width and the strike is a fifth wider
# about its axis. Only the application icon takes it (the window, the task bar,
# the title bar's logo, the .ico, .icns and .xpm, the browser's tab); the mark
# alone, the document icons, the package box, the watermark, the TechDraw logo
# and the splash keep the mark above.
AXIS = 31.5
APP_WIDEN = 1.2
APP_MARK = dict(
    front=[(3.5, 7), (55.5, 7), (55.5, 19), (3.5, 19)],
    bottom=[(3.5, 19), (55.5, 19), (60.5, 22), (8.5, 22)],
    side=[(55.5, 7), (60.5, 10), (60.5, 22), (55.5, 19)],
    strike=[(AXIS + (x - AXIS) * APP_WIDEN, y) for x, y in STRIKE],
    hole=[(AXIS + (x - AXIS) * APP_WIDEN, y) for x, y in HOLE],
)

DESC = (
    "  <desc>Thundereal application mark: the T-strike. A bar seen a little from below,\n"
    "  struck through by a two-pointed bolt. Written by src/Tools/thundereal-icons.py.</desc>\n"
)


def poly(pts):
    p = QtGui.QPainterPath()
    p.addPolygon(QtGui.QPolygonF([QtCore.QPointF(*q) for q in pts]))
    p.closeSubpath()
    return p


def extrude_side(path, d):
    """The faces a prism shows behind its front: the back cap and each edge
    swept along d, as one outline."""
    out = path.translated(*d)
    for sub in path.toSubpathPolygons():
        pts = [(q.x(), q.y()) for q in sub]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            if a != b:
                out = out.united(
                    poly([a, b, (b[0] + d[0], b[1] + d[1]), (a[0] + d[0], a[1] + d[1])])
                )
    return out.simplified()


def below(path, y):
    r = QtGui.QPainterPath()
    r.addRect(-100, y, 300, 300)
    return path.intersected(r).simplified()


def mark_layers(shape=None):
    """The mark in paint order, as (name, outline, colour); `shape` is
    APP_MARK for the application icon's, else the mark's own."""
    g = shape or dict(front=BAR_FRONT, bottom=BAR_BOTTOM, side=BAR_SIDE, strike=STRIKE, hole=HOLE)
    s = poly(g["strike"])
    low = below(s, EXIT)
    return [
        ("strikeSide", extrude_side(s, STRIKE_DEPTH), K["strikeSide"]),
        ("strike", s, K["strike"]),
        ("barBottom", poly(g["bottom"]), K["barBottom"]),
        ("barSide", poly(g["side"]), K["barSide"]),
        ("barFront", poly(g["front"]), K["barFront"]),
        ("hole", poly(g["hole"]), K["hole"]),
        ("lowSide", extrude_side(low, STRIKE_DEPTH), K["strikeSide"]),
        ("lowStrike", low, K["strike"]),
    ]


def partition(layers):
    """What of each layer is seen: the layer less everything painted over it.
    The pieces do not overlap, so they can be drawn translucent."""
    out = []
    for i, (n, p, c) in enumerate(layers):
        for _, q, _ in layers[i + 1 :]:
            p = p.subtracted(q)
        out.append((n, p.simplified(), c))
    return out


# The 16 px drawings. There the 64-unit mark is a smudge: the bar's three
# faces and the hole fall between pixels. So the mark is redrawn on the pixel
# grid -- larger than its inset on the tile, the bar's edges on whole pixels,
# the hole left out, and the bar's bottom face one lit row.
def strike16(cx, top, s, strike=None):
    return [(cx + (x - AXIS) * s, top + (y - 0.5) * s) for x, y in (strike or STRIKE)]


def mark16(bar, side, bottom, strike, exit_y, depth=None):
    s = poly(strike)
    low = below(s, exit_y)

    def edge(name, q):
        return [(name, extrude_side(q, depth), K["strikeSide"])] if depth else []

    return (
        edge("strikeSide", s)
        + [("strike", s, K["strike"])]
        + ([("barBottom", poly(bottom), K["barBottom"])] if bottom else [])
        + ([("barSide", poly(side), K["barSide"])] if side else [])
        + [("barFront", poly(bar), K["barFront"])]
        + edge("lowSide", low)
        + [("lowStrike", low, K["strike"])]
    )


def union(layers):
    u = QtGui.QPainterPath()
    for _, p, _ in layers:
        u = u.united(p)
    return u.simplified()


# The mark's dark edge, in the 64-unit frame: a stroke of the whole outline
# behind the faces, half of it showing. It holds the mark on a light ground and
# all but vanishes on a dark one. Every drawing of the mark in colour carries
# it but the 16 px document icon, where it would fill the strike (user,
# 2026-10-19); the watermark is a silhouette and the TechDraw logo line art.
EDGE_WIDTH = 64 / 24


def edge_path(layers, xf=None, width=EDGE_WIDTH):
    """The edge of a drawing of the mark, `width` in the layers' own units."""
    scale = xf.m11() if xf is not None else 1.0
    return '  <path id="edge" fill="%s" stroke="%s" stroke-width="%s" stroke-linejoin="round" d="%s"/>\n' % (
        K["edge"], K["edge"], num(width * scale), path_data(union(layers), xf))


def edged(layers, xf=None, width=EDGE_WIDTH):
    """The mark with its edge."""
    return edge_path(layers, xf, width) + paths(layers, xf)


def app_fit(shape):
    """Where the application icon's mark goes in its 64-unit square: as large
    as its strike, edge and all, fits the square's height, centred on it
    (user, 2026-10-19, after 7, 8 and 10% larger cropped the strike's points:
    2.6% larger than at full size). Across, the mark is centred; its bar fits
    with room to spare."""
    layers = mark_layers(shape)
    half = EDGE_WIDTH / 2
    strike = union([l for l in layers if l[0] in ("strike", "strikeSide", "lowStrike", "lowSide")])
    whole = union(layers).boundingRect()
    top = strike.boundingRect().top() - half
    bottom = strike.boundingRect().bottom() + half
    scale = 64 / (bottom - top)
    xf = QtGui.QTransform()
    xf.translate(32, 32)
    xf.scale(scale, scale)
    xf.translate(-(whole.left() + whole.right()) / 2, -(top + bottom) / 2)
    return xf


def app_body(layers, edge, centre, radius, xf=None):
    """The application icon's drawing: the lit bottom face's gradient, the
    edge -- a stroke of the whole outline behind the faces, half of it
    showing -- and the faces."""
    stops = "".join(
        '<stop offset="%s" stop-color="%s"/>' % (num(o), c or K["barBottom"]) for o, c in LIT
    )
    lit = (
        '  <defs><radialGradient id="lit" gradientUnits="userSpaceOnUse" cx="%s" cy="%s" r="%s">'
        "%s</radialGradient></defs>\n" % (num(centre[0]), num(centre[1]), num(radius), stops)
    )
    outline = edge_path(layers, xf, edge / (xf.m11() if xf is not None else 1.0))
    faces = paths(layers, xf).replace(
        'id="barBottom" fill="%s"' % K["barBottom"], 'id="barBottom" fill="url(#lit)"'
    )
    return lit + outline + faces


def num(v):
    s = ("%.2f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def path_data(path, xf=None):
    if xf:
        path = xf.map(path)
    parts = []
    i, n = 0, path.elementCount()
    E = QtGui.QPainterPath.ElementType
    while i < n:
        e = path.elementAt(i)
        if e.type == E.MoveToElement:
            if parts:
                parts.append("Z")
            parts.append("M%s %s" % (num(e.x), num(e.y)))
            i += 1
        elif e.type == E.LineToElement:
            parts.append("L%s %s" % (num(e.x), num(e.y)))
            i += 1
        else:
            c1, c2 = path.elementAt(i + 1), path.elementAt(i + 2)
            parts.append(
                "C%s %s %s %s %s %s"
                % (num(e.x), num(e.y), num(c1.x), num(c1.y), num(c2.x), num(c2.y))
            )
            i += 3
    if parts:
        parts.append("Z")
    return "".join(parts)


def paths(layers, xf=None, indent="  ", fill=None, opacity=None):
    out = []
    for n, p, c in layers:
        d = path_data(p, xf)
        if not d:
            continue
        attrs = 'fill="%s"' % (fill or c)
        if opacity is not None:
            o = opacity[n] if isinstance(opacity, dict) else opacity
            if not o:
                continue
            attrs += ' fill-opacity="%s"' % o
        out.append('%s<path id="%s" %s d="%s"/>\n' % (indent, n, attrs, d))
    return "".join(out)


def svg(w, h, body, title):
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" width="%s" height="%s" viewBox="0 0 %s %s">\n'
        "  <title>%s</title>\n%s</svg>\n" % (w, h, w, h, title, body)
    )


def inset(s, tx=32, ty=32):
    t = QtGui.QTransform()
    t.translate(tx, ty)
    t.scale(s, s)
    t.translate(-32, -32)
    return t


def text_path(text, px, cx, baseline):
    f = QtGui.QFont("DejaVu Sans")
    f.setBold(True)
    f.setPixelSize(100)
    if not QtGui.QFontInfo(f).family().startswith("DejaVu Sans"):
        sys.exit("DejaVu Sans Bold is needed for the document icon's label")
    p = QtGui.QPainterPath()
    p.addText(0, 0, f, text)
    s = px / 100.0
    t = QtGui.QTransform()
    t.translate(cx - p.boundingRect().center().x() * s, baseline)
    t.scale(s, s)
    return t.map(p)


def write(path, text):
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write(text)
    print("wrote", os.path.relpath(path, ROOT))


PAGE = (
    '  <path d="M13 3H40L53 16V61H13Z" fill="%s" stroke="%s" stroke-width="1.5"'
    ' stroke-linejoin="round"/>\n'
    '  <path d="M40 3V16H53" fill="%s" stroke="%s" stroke-width="1.5" stroke-linejoin="round"/>\n'
    % (K["page"], K["pageEdge"], K["fold"], K["pageEdge"])
)
PAGE16 = (
    '  <path d="M3.5 0.5H10L13.5 4V15.5H3.5Z" fill="%s" stroke="%s" stroke-linejoin="round"/>\n'
    '  <path d="M10 0.5V4H13.5" fill="%s" stroke="%s" stroke-linejoin="round"/>\n'
    % (K["page"], K["pageEdge"], K["fold"], K["pageEdge"])
)


def write_svgs():
    # The application icon has no ground of its own (docs/HandsOnQueue.md
    # entry 175): it is drawn on title bars, task bars and desktops, light
    # and dark, the pinned icon and the running one the same picture. The
    # mark -- the application icon's wider one, APP_MARK -- as large as its
    # strike fits the square (app_fit).
    fit = app_fit(APP_MARK)
    lit = fit.map(QtCore.QPointF(32.4, 20.5))
    write(
        os.path.join(ICONS, "thundereal.svg"),
        svg(
            64,
            64,
            DESC + app_body(mark_layers(APP_MARK), EDGE_WIDTH * fit.m11(), (lit.x(), lit.y()), 36 * fit.m11(), fit),
            "Thundereal",
        ),
    )
    write(
        os.path.join(ICONS, "thundereal-mark.svg"),
        svg(64, 64, DESC + edged(mark_layers(), QtGui.QTransform.fromTranslate(0, 1.6)), "Thundereal mark"),
    )
    # With no tile to sit inside, the 16 px drawing takes the whole square:
    # the strike 15 px tall, the bar's edges on whole pixels, the edge half a
    # pixel outside -- the application icon's wider mark, as above.
    app16 = mark16(
        [(1, 2), (13, 2), (13, 5), (1, 5)],
        [(13, 2), (14, 2.8), (14, 6), (13, 5)],
        [(1, 5), (13, 5), (14, 6), (2, 6)],
        strike16(7.7, 0.5, 15 / 58.5, APP_MARK["strike"]),
        6,
    )
    write(
        os.path.join(ICONS, "thundereal-16.svg"),
        svg(16, 16, app_body(app16, 1, (7.4, 5.5), 9), "Thundereal"),
    )

    # The .TStd document: a page with its corner folded, the mark, and a band
    # naming the extension, which reads from 48 px up. Below that the band is
    # a smudge, so the smaller drawings carry the page and a larger mark only.
    title = "Thundereal document (.TStd)"
    band = (
        '  <rect x="13" y="45" width="40" height="12" fill="%s"/>\n' % K["ink"]
        + '  <path fill="#FFFFFF" d="%s"/>\n' % path_data(text_path("TStd", 8.5, 33, 54))
    )
    write(
        os.path.join(ICONS, "thundereal-doc.svg"),
        svg(64, 64, PAGE + edged(mark_layers(), inset(0.42, 33, 27)) + band, title),
    )
    write(
        os.path.join(ICONS, "thundereal-doc-small.svg"),
        svg(64, 64, PAGE + edged(mark_layers(), inset(0.56, 33, 37)), title),
    )
    doc16 = mark16(
        [(5, 5), (11, 5), (11, 7), (5, 7)],
        [(11, 5), (12, 5.6), (12, 7.6), (11, 7)],
        None,
        strike16(8.2, 3.5, 10 / 58.5),
        7,
        # On the white page the strike needs its dark side to hold.
        (0.8, 0.5),
    )
    write(os.path.join(ICONS, "thundereal-doc-16.svg"), svg(16, 16, PAGE16 + paths(doc16), title))

    # The empty-window watermark, in the old one's 200 x 187 frame: in colour
    # for the light theme, and as a black or white silhouette for the others.
    # The pieces are cut apart so translucent faces do not darken where they
    # would overlap.
    parts = partition(mark_layers())
    wm = inset(2.6, 100, 93.5)
    shade = {
        "strike": 0.12,
        "lowStrike": 0.12,
        "barFront": 0.12,
        "barBottom": 0.06,
        "barSide": 0.09,
        "strikeSide": 0.09,
        "lowSide": 0.09,
        "hole": 0,
    }
    for folder in ("images_dark-light", "images_classic"):
        d = os.path.join(SHEETS, folder)
        write(
            os.path.join(d, "background_thundereal.svg"),
            svg(200, 187, paths(parts, wm, opacity=0.22), "Thundereal"),
        )
        for name, ink in (("dark", "#000000"), ("light", "#FFFFFF")):
            write(
                os.path.join(d, "background_thundereal_%s.svg" % name),
                svg(200, 187, paths(parts, wm, fill=ink, opacity=shade), "Thundereal"),
            )

    # The package box: upstream's page, its closed box replaced by a smaller
    # one, opened and at the bottom of the page, and the mark going into it
    # -- its lower point already inside, behind the front walls (entry 175,
    # the user's "K2", 2026-10-19). A label on a closed box was lost at the
    # small sizes; this reads as "goes into the box" there too.
    with open(os.path.join(ICONS, "document-package.svg"), encoding="utf-8", newline="") as f:
        text = replace_group_content(f.read(), "g3851", package_drawing())
    if not text:
        sys.exit("no box group in document-package.svg")
    p = os.path.join(ICONS, "thundereal-package.svg")
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    print("wrote", os.path.relpath(p, ROOT))


# The opened box, in the frame of upstream's closed one (group g3851 of
# document-package.svg, whose box spans x 3..61, y 7..55), so that its face
# gradients still fit: corners of the top, and the walls 32 deep.
BOX_TOP = dict(left=(3, 15), back=(27, 7), right=(61, 15), front=(37, 23))
BOX_DEPTH = 32
BOX_INK = "#3b2508"  # upstream's outline of the box
BOX_PLACE = (0.66, 11, 26)  # scale, then moved by: two thirds the size, low on the page
BOX_MARK = (0.62, 33.5, 22, 6)  # the mark: scale, centre x, y, its edge's width


def package_drawing():
    tl, bk, tr, tf = (BOX_TOP[k] for k in ("left", "back", "right", "front"))
    down = lambda p: (p[0], p[1] + BOX_DEPTH)
    opening = poly([tl, bk, tr, tf])
    s, dx, dy = BOX_PLACE
    xf = QtGui.QTransform()
    xf.translate(dx, dy)
    xf.scale(s, s)

    def face(pts, fill):
        path = pts if isinstance(pts, QtGui.QPainterPath) else poly(pts)
        return '<path fill="%s" stroke="%s" stroke-width="1.6" stroke-linejoin="round" d="%s"/>' % (
            fill, BOX_INK, path_data(path, xf))

    def fill(path, colour):
        return '<path fill="%s" d="%s"/>' % (colour, path_data(path, xf))

    # Behind the mark: the back flaps standing up, the floor, and the back
    # walls seen through the opening
    back = (
        face([tl, bk, (24, -3), (0, 5)], "url(#linearGradient3881)")
        + face([bk, tr, (64, 5), (30, -3)], "url(#linearGradient3835)")
        + face(opening, "#5a3a10")
        + fill(poly([tl, bk, down(bk), down(tl)]).intersected(opening), "#8a5a1c")
        + fill(poly([bk, tr, down(tr), down(bk)]).intersected(opening), "#6d4614")
    )
    # In front of it: the walls, and the front flaps folded out
    front = (
        face([tf, tl, down(tl), down(tf)], "url(#linearGradient3835)")
        + face([tf, tr, down(tr), down(tf)], "url(#linearGradient3881)")
        + face([tl, tf, (31, 32), (-4, 24)], "#e9b96e")
        + face([tf, tr, (68, 24), (43, 32)], "#c88a3a")
    )
    # The mark, with a dark edge around the whole of it, as the application
    # icon has, a little thicker: it holds against the box's amber
    ms, cx, cy, edge = BOX_MARK
    mx = QtGui.QTransform()
    mx.translate(cx, cy)
    mx.scale(ms, ms)
    mx.translate(-AXIS, -30)
    layers = mark_layers()
    outline = QtGui.QPainterPath()
    for _, p, _ in layers:
        outline = outline.united(p)
    mark = '<path fill="%s" stroke="%s" stroke-width="%s" stroke-linejoin="round" d="%s"/>' % (
        K["edge"], K["edge"], num(edge * ms), path_data(outline.simplified(), mx))
    mark += paths(layers, mx, indent="")
    return back + mark.replace("\n", "") + front


def replace_group_content(text, gid, new):
    """The group's children replaced by `new`; its own tag kept."""
    m = re.search(r'<g\b[^>]*\bid="%s"[^>]*>' % re.escape(gid), text)
    if not m:
        return None
    depth, pos = 1, m.end()
    for t in re.finditer(r"<g\b|</g>", text[pos:]):
        depth += 1 if t.group(0) == "<g" else -1
        if depth == 0:
            return text[: m.end()] + new + text[pos + t.start() :]
    return None




app = None


def render(name, size, scale=1.0):
    """The SVG at size x size px, the drawing scaled about the centre."""
    r = QtSvg.QSvgRenderer(os.path.join(ICONS, name))
    img = QtGui.QImage(size, size, QtGui.QImage.Format_ARGB32)
    img.fill(0)
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    w = size * scale
    r.render(p, QtCore.QRectF((size - w) / 2, (size - w) / 2, w, w))
    p.end()
    buf = QtCore.QBuffer()
    buf.open(QtCore.QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(buf.data()))).convert("RGBA")


def app_image(size, scale=1.0):
    return render("thundereal-16.svg" if size == 16 else "thundereal.svg", size, scale)


def doc_image(size):
    if size == 16:
        return render("thundereal-doc-16.svg", 16)
    return render("thundereal-doc.svg" if size >= 48 else "thundereal-doc-small.svg", size)


def save_png(img, path):
    img.save(path, optimize=True)
    print("wrote", os.path.relpath(path, ROOT))


def save_multi(path, fmt, images):
    big = images[-1]
    big.save(path, fmt, sizes=[i.size for i in images], append_images=images[:-1])
    print("wrote", os.path.relpath(path, ROOT))


# The ICNS entries, each a PNG, by pixel size and scale. Pillow's writer leaves
# out the 1x 16 and 32 px entries, so a 1x screen would shrink the 32 px
# drawing in place of the one fitted to 16 px.
ICNS_TYPES = [
    (b"icp4", 16, 1),
    (b"icp5", 32, 1),
    (b"icp6", 64, 1),
    (b"ic07", 128, 1),
    (b"ic08", 256, 1),
    (b"ic09", 512, 1),
    (b"ic11", 16, 2),
    (b"ic12", 32, 2),
    (b"ic13", 128, 2),
    (b"ic14", 256, 2),
    (b"ic10", 512, 2),
]


def save_icns(path, image_of):
    chunks = b""
    for tag, size, scale in ICNS_TYPES:
        buf = io.BytesIO()
        image_of(size * scale, scale).save(buf, "PNG", optimize=True)
        data = buf.getvalue()
        chunks += tag + (len(data) + 8).to_bytes(4, "big") + data
    with open(path, "wb") as f:
        f.write(b"icns" + (len(chunks) + 8).to_bytes(4, "big") + chunks)
    print("wrote", os.path.relpath(path, ROOT))


def save_xpm(img, path, name):
    """XPM keeps one transparent colour: a pixel is in or out."""
    px = img.load()
    w, h = img.size
    colours, rows = {}, []
    for y in range(h):
        row = []
        for x in range(w):
            r, g, b, a = px[x, y]
            key = None if a < 128 else "#%02X%02X%02X" % (r, g, b)
            row.append(colours.setdefault(key, len(colours)))
        rows.append(row)
    chars = "".join(chr(c) for c in range(35, 127) if chr(c) not in '"\\')
    code = lambda i: chars[i // len(chars)] + chars[i % len(chars)]
    keys = sorted(colours, key=colours.get)
    lines = ['"%d %d %d 2",' % (w, h, len(keys))]
    lines += ['"%s\tc %s",' % (code(colours[k]), k or "None") for k in keys]
    lines += ['"%s",' % "".join(code(i) for i in row) for row in rows]
    lines[-1] = lines[-1].rstrip(",")
    write(path, "/* XPM */\nstatic char * %s_xpm[] = {\n%s};\n" % (name, "\n".join(lines)))


def write_rasters():
    for s in (16, 32, 48, 64):
        save_png(app_image(s), os.path.join(ICONS, "thundereal-icon-%d.png" % s))
    for s in (16, 24, 32):
        save_png(doc_image(s), os.path.join(ICONS, "thundereal-doc-%d.png" % s))
    save_png(doc_image(64), os.path.join(ICONS, "thundereal-doc.png"))
    save_xpm(app_image(32), os.path.join(ICONS, "thundereal.xpm"), "thundereal")

    ico = [app_image(s) for s in (16, 24, 32, 48, 64, 128, 256)]
    save_multi(os.path.join(ROOT, "src", "Main", "thundereal.ico"), "ICO", ico)
    save_multi(
        os.path.join(ROOT, "tools", "build", "WindowsInstaller", "icons", "Thundereal.ico"),
        "ICO",
        ico,
    )

    # macOS draws an application icon inside the grid's 824 of 1024 units;
    # a mark to the edge stands larger than every other icon in the Dock.
    # The 16 px drawing is fitted to the pixel grid and keeps its full
    # square: shrunk into the grid it would land between pixels again.
    def mac_app(px, scale):
        return app_image(16) if px == 16 and scale == 1 else app_image(px, 824 / 1024)

    save_icns(os.path.join(MAC, "thundereal.icns"), mac_app)
    # A @2x entry takes the drawing for the size it stands for: 16 pt at 32 px
    # is the page without its band.
    def mac_doc(px, scale):
        if px == 16:
            return render("thundereal-doc-16.svg", 16)
        return render("thundereal-doc.svg" if px // scale >= 48 else "thundereal-doc-small.svg", px)

    save_icns(os.path.join(MAC, "thundereal-doc.icns"), mac_doc)

    for folder in ("images_classic",):
        for variant in ("", "_dark", "_light"):
            name = "background_thundereal" + variant
            r = QtSvg.QSvgRenderer(os.path.join(SHEETS, folder, name + ".svg"))
            img = QtGui.QImage(320, 299, QtGui.QImage.Format_ARGB32)
            img.fill(0)
            p = QtGui.QPainter(img)
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            r.render(p)
            p.end()
            out = os.path.join(SHEETS, folder, name + ".png")
            img.save(out)
            print("wrote", os.path.relpath(out, ROOT))


# Where TechDraw's ISO 7200 title blocks draw FreeCAD's logo, in the frame of
# that logo's group: its outline spans x 0.15-10.53 and y 0.15-9.84 mm.
TD_LOGO_CENTRE = (5.34, 5.0)
TD_LOGO_HEIGHT = 9.4


def write_techdraw_logo():
    """The title block's logo: line art, like the rest of the block, in black
    on the page. The faces are painted white in order, so an edge behind a
    face is hidden without cutting the drawing into slivers that would print
    as smears at 9 mm. A 0.25 mm line keeps the bar's bottom face, half a
    millimetre deep, open. TechDraw's build swaps these paths into each
    template's freecad-logo group, and in place of the F and the gear the
    other templates draw, when THUNDEREAL_IDENTITY is on
    (src/Mod/TechDraw/Branding/BrandTemplates.cmake)."""
    s = TD_LOGO_HEIGHT / 58.5
    t = QtGui.QTransform()
    t.translate(*TD_LOGO_CENTRE)
    t.scale(s, s)
    t.translate(-31.5, -29.75)
    strike = poly(STRIKE)
    faces = [
        ("strike", strike),
        ("barBottom", poly(BAR_BOTTOM)),
        ("barSide", poly(BAR_SIDE)),
        ("barFront", poly(BAR_FRONT)),
        ("lowStrike", below(strike, EXIT)),
    ]
    body = '  <g id="thundereal-logo" fill="none" stroke="#000" stroke-width=".35">\n'
    for n, p in faces:
        body += (
            '    <path id="thundereal-logo-%s" fill="#fff" stroke-width=".25"'
            ' stroke-linejoin="round" d="%s"/>\n' % (n, path_data(p, t))
        )
    body += "  </g>\n"
    out = os.path.join(ROOT, "src", "Mod", "TechDraw", "Branding", "thundereal-logo.svg")
    write(out, svg(10.7, 10, body, "Thundereal title-block logo"))


def write_favicon():
    """The browser viewer's tab icon, inline in its page: the page is served
    alone, with no folder of assets beside it. The viewer's build writes the
    link into its shell when THUNDEREAL_IDENTITY is on."""
    out = os.path.join(ROOT, "src", "Gui", "Renderer", "wasm", "thundereal-favicon.html")
    with open(os.path.join(ICONS, "thundereal.svg"), encoding="ascii") as f:
        body = f.read()
    drop = r"<\?xml[^>]*>\s*|<title>.*?</title>\s*|<desc>.*?</desc>\s*"
    body = re.sub(drop, "", body, flags=re.S)
    # the ids go, but the bottom face's gradient, which is named by its id
    body = re.sub(r' id="(?!lit")[^"]*"', "", re.sub(r"\s*\n\s*", "", body)).replace('"', "'")
    data = body.replace("%", "%25").replace("#", "%23").replace("<", "%3C").replace(">", "%3E")
    link = '<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%s">' % data
    write(out, link + "\n")


def wordmark_path(text, px, x, baseline):
    """Text as outlines, left aligned at x, in the wordmark's face."""
    f = QtGui.QFont("Ubuntu Sans")
    f.setWeight(QtGui.QFont.Weight.Bold)
    f.setPixelSize(100)
    if not QtGui.QFontInfo(f).family().startswith("Ubuntu Sans"):
        sys.exit("Ubuntu Sans Bold is needed for the splash wordmark")
    p = QtGui.QPainterPath()
    p.addText(0, 0, f, text)
    s = px / 100.0
    t = QtGui.QTransform()
    t.translate(x - p.boundingRect().left() * s, baseline)
    t.scale(s, s)
    return t.map(p)


# The splash and About pictures, 400 x 245 like upstream's, so the splash's
# messages and version land where Gui expects them. The left holds the
# wordmark, and under it, at SplashInfoPosition (src/Main/MainGui.cpp), the
# version Gui writes; the right holds the mark, large, on a drafting grid,
# dimensioned the way a drawing would be.
SPLASH_W, SPLASH_H = 400, 245
SPLASH_MARK = (3.0, 314, 130)  # scale, and where the mark's centre goes
SPLASH = dict(
    ground0="#0B1228",
    ground1="#1B2744",
    grid="#8AADF4",
    glow="#FFB21E",
    ink="#EEF3FF",
    note="#8AADF4",
)


def splash_svg(tagline=None):
    s, cx, cy = SPLASH_MARK
    xf = QtGui.QTransform()
    xf.translate(cx, cy)
    xf.scale(s, s)
    xf.translate(-32, -30)
    k = SPLASH
    w, h = SPLASH_W, SPLASH_H
    body = [
        "  <defs>\n"
        '    <linearGradient id="ground" x1="0" y1="0" x2="1" y2="1">\n'
        '      <stop offset="0" stop-color="%s"/><stop offset="1" stop-color="%s"/>\n'
        "    </linearGradient>\n"
        '    <radialGradient id="glow" cx="%s" cy="%s" r="150" gradientUnits="userSpaceOnUse">\n'
        '      <stop offset="0" stop-color="%s" stop-opacity="0.22"/>\n'
        '      <stop offset="1" stop-color="%s" stop-opacity="0"/>\n'
        "    </radialGradient>\n"
        "  </defs>\n" % (k["ground0"], k["ground1"], cx, cy, k["glow"], k["glow"]),
        '  <rect width="%d" height="%d" rx="10" fill="url(#ground)"/>\n' % (w, h),
    ]
    # The drafting grid: 10 px squares, every fifth line heavier
    minor, major = [], []
    for x in range(10, w, 10):
        (major if x % 50 == 0 else minor).append("M%d 0V%d" % (x, h))
    for y in range(10, h, 10):
        (major if y % 50 == 0 else minor).append("M0 %dH%d" % (y, w))
    body.append(
        '  <path d="%s" stroke="%s" stroke-opacity="0.05" stroke-width="0.6" fill="none"/>\n'
        % ("".join(minor), k["grid"])
    )
    body.append(
        '  <path d="%s" stroke="%s" stroke-opacity="0.11" stroke-width="0.8" fill="none"/>\n'
        % ("".join(major), k["grid"])
    )
    body.append('  <rect width="%d" height="%d" rx="10" fill="url(#glow)"/>\n' % (w, h))

    # Centre lines through the mark, dash-dot as a drawing has them
    body.append(
        '  <path d="M%s 6V%dM%s %sH%d" stroke="%s" stroke-opacity="0.35" stroke-width="0.8"'
        ' stroke-dasharray="14 3 2 3" fill="none"/>\n'
        % (num(cx), h - 6, num(cx - 120), num(cy), w - 4, k["grid"])
    )
    # The bar's length, dimensioned above it
    left, right = xf.map(QtCore.QPointF(10, 7)), xf.map(QtCore.QPointF(48, 7))
    dy = left.y() - 9
    ext = "M%s %sV%sM%s %sV%s" % (
        num(left.x()),
        num(left.y() - 3),
        num(dy - 4),
        num(right.x()),
        num(right.y() - 3),
        num(dy - 4),
    )
    a = 5
    arrows = "M%s %sL%s %sL%s %sZM%s %sL%s %sL%s %sZ" % (
        num(left.x()),
        num(dy),
        num(left.x() + a),
        num(dy - 1.8),
        num(left.x() + a),
        num(dy + 1.8),
        num(right.x()),
        num(dy),
        num(right.x() - a),
        num(dy - 1.8),
        num(right.x() - a),
        num(dy + 1.8),
    )
    body.append(
        '  <path d="%sM%s %sH%s" stroke="%s" stroke-opacity="0.6" stroke-width="0.8" fill="none"/>\n'
        % (ext, num(left.x()), num(dy), num(right.x()), k["grid"])
    )
    body.append('  <path d="%s" fill="%s" fill-opacity="0.6"/>\n' % (arrows, k["grid"]))
    # Clear of the strike, which crosses the dimension line right of centre
    label = text_path("38.00", 7.5, left.x() + (right.x() - left.x()) * 0.3, dy - 2.5)
    body.append('  <path d="%s" fill="%s" fill-opacity="0.75"/>\n' % (path_data(label), k["grid"]))

    body.append(edged(mark_layers(), xf))

    body.append(
        '  <path id="wordmark" fill="%s" d="%s"/>\n'
        % (k["ink"], path_data(wordmark_path("Thundereal", 34, 18, 52)))
    )
    if tagline:
        body.append(
            '  <path id="tagline" fill="%s" d="%s"/>\n'
            % (k["note"], path_data(wordmark_path(tagline, 11.5, 19, 72)))
        )
    return svg(w, h, "".join(body), "Thundereal")


def render_rect(svg_text, w, h):
    r = QtSvg.QSvgRenderer(QtCore.QByteArray(svg_text.encode("ascii")))
    img = QtGui.QImage(w, h, QtGui.QImage.Format_ARGB32)
    img.fill(0)
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    r.render(p, QtCore.QRectF(0, 0, w, h))
    p.end()
    buf = QtCore.QBuffer()
    buf.open(QtCore.QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(buf.data()))).convert("RGBA")


def write_splash():
    """The splash (1x and 2x) and the About picture, beside upstream's
    freecadsplash*.png and freecadabout.png; MainGui names one pair by the
    switch. The SVG sources are kept, so the art can be edited as a drawing."""
    splash = splash_svg()
    about = splash_svg("Parametric 3D CAD, based on FreeCAD")
    write(os.path.join(ICONS, "thunderealsplash.svg"), splash)
    write(os.path.join(ICONS, "thunderealabout.svg"), about)
    save_png(render_rect(splash, SPLASH_W, SPLASH_H), os.path.join(ICONS, "thunderealsplash.png"))
    save_png(
        render_rect(splash, 2 * SPLASH_W, 2 * SPLASH_H),
        os.path.join(ICONS, "thunderealsplash2x.png"),
    )
    save_png(render_rect(about, SPLASH_W, SPLASH_H), os.path.join(ICONS, "thunderealabout.png"))


if __name__ == "__main__":
    app = QtGui.QGuiApplication(sys.argv)
    if sys.argv[1:] == ["splash"]:
        write_splash()
        sys.exit(0)
    write_svgs()
    write_rasters()
    write_favicon()
    write_techdraw_logo()
    write_splash()
