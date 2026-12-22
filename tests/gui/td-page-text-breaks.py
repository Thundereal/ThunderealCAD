# SPDX-License-Identifier: LGPL-2.1-or-later
"""A line break or a tab in a page's text is not drawn as a box by the 3D
renderer (register 884).

With "Draw Pages with the 3D Renderer" on, the first line of a two-line note
ended in an empty box, and so did a rich text's with a break in a paragraph: the
break is a character of the text, and the font has a box for what it has no
glyph for.

Notes and rich texts with breaks, a trailing one, an empty line between, and
tabs; the page drawn by the renderer and by Qt. Claims, for each text:
  - the renderer draws it as wide and as high as Qt does, on the same place;
  - line by line it ends where Qt ends it: nothing stands after the text.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# The sheet is 297 x 210 mm; pixels per mm of the pictures
WIDTH, HEIGHT, DOTS = 297, 210, 6
# How far, in pixels, the two may be apart: they draw a glyph's edge each its way
SAME = 4


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def lines_of(img, box):
    """The ink within \a box, (left, top, right, bottom) in pixels, line by line:
    [(first column, last column, first row, last row)]"""
    x0, y0, x1, y1 = box
    rows = []
    for y in range(y0, y1):
        ink = [x for x in range(x0, x1) if QtGui.qGray(img.pixel(x, y)) < 128]
        rows.append((min(ink), max(ink)) if ink else None)
    out, start = [], None
    for i, r in enumerate(rows + [None]):
        if r and start is None:
            start = i
        elif not r and start is not None:
            part = [q for q in rows[start:i] if q]
            out.append((min(q[0] for q in part), max(q[1] for q in part), y0 + start, y0 + i - 1))
            start = None
    return out


PLAIN = {
    "two lines": ["Hardened", "and tempered"],
    "a trailing break": ["Hardened", ""],
    "an empty line between": ["Hardened", "", "tempered"],
}
# In the notes' font, which both have, and in pixels: another font or a size in
# points the two draw each its way, and that is not what is asked here
P = "<p style='font-family:osifont; font-size:40px; white-space:pre-wrap'>%s</p>"
RICH = {
    "a break in a rich text": P % "Deburr<br/>all edges",
    "a trailing break in a rich text": P % "Deburr<br/>",
    "an empty line in a rich text": P % "Deburr<br/><br/>all edges",
    "two paragraphs": P % "Deburr" + P % "all edges",
    "a tab in a rich text": P % "Hardness\t58\tHRC",
}


def body():
    import TechDrawGui

    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    doc = FreeCAD.newDocument("Breaks")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = (FreeCAD.getResourceDir()
                         + "Mod/TechDraw/Templates/A4_Landscape_blank.svg")
    page.Template = template
    places = {}
    for i, (name, text) in enumerate(PLAIN.items()):
        o = doc.addObject("TechDraw::DrawViewAnnotation", "Note")
        o.Text, o.TextSize = text, 5
        page.addView(o)
        o.X, o.Y = places.setdefault(name, (70, 180 - 40 * i))
    for i, (name, text) in enumerate(RICH.items()):
        o = doc.addObject("TechDraw::DrawRichAnno", "Rich")
        o.AnnoText, o.ShowFrame = text, False
        page.addView(o)
        o.X, o.Y = places.setdefault(name, (200, 185 - 38 * i))
    doc.recompute()
    page.ViewObject.show()
    settle(2)

    w, h = WIDTH * DOTS, HEIGHT * DOTS
    path = os.path.join(OUT, "renderer.png")
    TechDrawGui.renderPageVg(page, path, w, h)
    renderer = QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGB32)
    scene = next(v for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView)
                 if v.metaObject().className() == "TechDrawGui::QGVPage").scene()
    qt = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    qt.fill(QtCore.Qt.white)
    p = QtGui.QPainter(qt)
    scene.render(p, QtCore.QRectF(0, 0, w, h),
                 QtCore.QRectF(0, -HEIGHT * 10, WIDTH * 10, HEIGHT * 10))
    p.end()
    qt.save(os.path.join(OUT, "qt.png"))

    for name, (x, y) in places.items():
        cx, cy = x * DOTS, (HEIGHT - y) * DOTS
        box = (cx - 60 * DOTS, cy - 18 * DOTS, cx + 60 * DOTS, cy + 18 * DOTS)
        ours, theirs = lines_of(renderer, box), lines_of(qt, box)
        note("%s: renderer %s, qt %s" % (name, ours, theirs))
        check("%s: as many lines as Qt draws" % name, len(theirs) > 0
              and len(ours) == len(theirs), (len(ours), len(theirs)))
        check("%s: each ends where Qt ends it" % name, bool(ours) and len(ours) == len(theirs)
              and all(abs(a - b) <= SAME for m, n in zip(ours, theirs) for a, b in zip(m, n)),
              [tuple(a - b for a, b in zip(m, n)) for m, n in zip(ours, theirs)])


def run():
    try:
        body()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
