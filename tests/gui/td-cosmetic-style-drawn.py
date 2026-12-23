# SPDX-License-Identifier: LGPL-2.1-or-later
"""A line a script asks for in a style is drawn in that style (register 859).

makeCosmeticLine and the other scripted makers took a pen style, stored it and
did not draw it: a line is drawn by its line number in the line standard, and
the style set none, so every scripted line kept a new line's number -- Hidden
before 618, Continuous since. A Format set from Python did the same, on a
cosmetic edge and on a centre line, and so did a second formatGeometricEdge on
an edge. 26.3 takes a line number as well, which these take too now; a style
given alone is drawn solid there.

Styles are Qt's pen styles: 1 solid, 2 dashed, 3 dotted, 4 dash-dot, 5
dash-dot-dot; the ISO line standard, whose lines tell them apart. Each line is
read off the page as Qt draws it, along its own path: the lengths of its
pieces, long or short, name its pattern. The reference is a model edge given
the style for the first time (formatGeometricEdge), drawn right all along.
Claims, for each style:
  - makeCosmeticLine, makeCosmeticLine3D, makeCosmeticCircle, its Arc, its 3d
    and its Arc3d draw it, as the reference does;
  - a Format set on a cosmetic edge, and on a centre line, draws it; and
    formatGeometricEdge called again on an edge draws the new one.
And:
  - no style given: the line it has, a new one's dashed (618);
  - a line number given wins over the style, in a maker and in a Format;
  - Format read, its weight changed, set again: the pattern stays; its style
    changed, set again: the new style is drawn;
  - saved and opened again, each line keeps its pattern;
  - a file whose lines have a style and no number (saved before 618) draws the
    style, and one whose lines have a style and the number of a solid line
    (a script's, saved since 618) draws them solid: neither looks other than
    before.
"""
import math
import os
import re
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import numpy
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STANDARDS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Standards")
GENERAL = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
V = FreeCAD.Vector
RED = (1.0, 0.0, 0.0, 1.0)
WEIGHT = 0.5
WORDS = {1: "solid", 2: "dashed", 3: "dotted", 4: "dash-dot", 5: "dash-dot-dot"}
DASH_DOT_LINE = 10  # ISO 128's long dashed dotted line
# the view stands here on the page; its model is centred, so a place on the
# page is the view's coordinates and this
AT = (148.0, 105.0)
HALF = (142.0, 98.0)
PPM = 20
RADII = (12.0, 16.0, 20.0, 24.0, 28.0)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def page_view():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def picture(tag=None):
    """where the page is red, in the view's coordinates at PPM"""
    w, h = int(2 * HALF[0] * PPM), int(2 * HALF[1] * PPM)
    img = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    img.fill(QtCore.Qt.white)
    p = QtGui.QPainter(img)
    src = QtCore.QRectF((AT[0] - HALF[0]) * 10, -(AT[1] + HALF[1]) * 10,
                        20 * HALF[0], 20 * HALF[1])
    page_view().scene().render(p, QtCore.QRectF(0, 0, w, h), src)
    p.end()
    if tag:
        img.scaledToWidth(w // 4, QtCore.Qt.SmoothTransformation).save(
            os.path.join(OUT, tag + ".png"))
    a = numpy.frombuffer(bytes(img.constBits()), numpy.uint8).reshape(h, img.bytesPerLine(), -1)
    a = a.reshape(h, -1, 4)[:, :w]
    return (a[:, :, 2] > 180) & (a[:, :, 1] < 110)


def pattern(red, path):
    """the pattern drawn along path, [(x, y, nx, ny)] in the view's coordinates
    a pixel apart, and the lengths of its pieces in mm"""
    hit = []
    for x, y, nx, ny in path:
        on = False
        for k in (-3, 0, 3):
            i = int((HALF[1] - y) * PPM - ny * k)
            j = int((x + HALF[0]) * PPM + nx * k)
            on = on or bool(red[i, j])
        hit.append(on)
    runs, start = [], None
    for i, on in enumerate(hit + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            runs.append((i - start) / float(PPM))
            start = None
    if not runs:
        return "nothing", runs
    if len(runs) == 1 and sum(hit) > 0.95 * len(hit):
        return "solid", runs
    word = "".join("L" if r > 3.0 else "s" for r in runs[1:-1])
    if "L" not in word:
        return "dotted", runs
    between = set(word.strip("s").split("L")[1:-1])
    return {frozenset([""]): "dashed", frozenset(["s"]): "dash-dot",
            frozenset(["ss"]): "dash-dot-dot"}.get(frozenset(between), word), runs


def along(x0, x1, y):
    n = int((x1 - x0) * PPM)
    return [(x0 + i / float(PPM), y, 0.0, 1.0) for i in range(n)]


def around(cx, cy, r, a0=0.0, a1=360.0):
    n = int(math.radians(a1 - a0) * r * PPM)
    out = []
    for i in range(n):
        a = math.radians(a0 + (a1 - a0) * i / n)
        out.append((cx + r * math.cos(a), cy + r * math.sin(a), math.cos(a), math.sin(a)))
    return out


def half_drawn(red, cx, cy, r):
    """the pattern of a half circle, the half it is drawn in (3 deg in from its ends)"""
    both = [pattern(red, around(cx, cy, r, a, a + 174)) for a in (3, 183)]
    return max(both, key=lambda p: sum(p[1]))


def model():
    """five long bars, whose edges take a format, and a corner either end that
    centres the view on the origin"""
    shapes = [Part.makeBox(60, 8, 2, V(-130, 70 - 20 * i, 0)) for i in range(5)]
    shapes += [Part.makeBox(1, 1, 2, V(-139, -94, 0)), Part.makeBox(1, 1, 2, V(138, 93, 0))]
    return Part.makeCompound(shapes)


def bar_edges(view):
    """the lower long edge of each bar, by its number, from the top bar down"""
    out = {}
    for i in range(len(view.getEdgeNames())):
        try:
            b = view.getEdgeByIndex(i).BoundBox
        except Exception:
            continue
        for k in range(5):
            if abs(b.XLength - 60) < 1e-3 and abs(b.YMin - (70 - 20 * k)) < 1e-3 \
                    and b.YLength < 1e-3:
                out[k] = i
    return out


def shown(doc):
    """what was changed, drawn: a format changed in place repaints nothing by
    itself, and a script asks for it (requestPaint)"""
    doc.recompute()
    doc.getObject("View").requestPaint()
    settle(1.5)


def makers(view):
    """each maker's five lines, a style each: {maker: [(tag, how to read it)]}"""
    out = {}
    for i in range(5):
        s, r = i + 1, RADII[i]
        y = 84 - 6 * i
        out.setdefault("makeCosmeticLine", []).append(
            (view.makeCosmeticLine(V(-50, y, 0), V(10, y, 0), s, WEIGHT, RED),
             lambda red, y=y: pattern(red, along(-50, 10, y))))
        y3 = 50 - 6 * i
        out.setdefault("makeCosmeticLine3D", []).append(
            (view.makeCosmeticLine3D(V(-50, y3, 1), V(10, y3, 1), s, WEIGHT, RED),
             lambda red, y=y3: pattern(red, along(-50, 10, y))))
        out.setdefault("makeCosmeticCircle", []).append(
            (view.makeCosmeticCircle(V(50, 60, 0), r, s, WEIGHT, RED),
             lambda red, r=r: pattern(red, around(50, 60, r))))
        out.setdefault("makeCosmeticCircle3d", []).append(
            (view.makeCosmeticCircle3d(V(109, 60, 1), r, s, WEIGHT, RED),
             lambda red, r=r: pattern(red, around(109, 60, r))))
        out.setdefault("makeCosmeticCircleArc", []).append(
            (view.makeCosmeticCircleArc(V(50, -30, 0), r, 0.0, 180.0, s, WEIGHT, RED),
             lambda red, r=r: half_drawn(red, 50, -30, r)))
        out.setdefault("makeCosmeticCircleArc3d", []).append(
            (view.makeCosmeticCircleArc3d(V(109, -30, 1), r, 0.0, 180.0, s, WEIGHT, RED),
             lambda red, r=r: half_drawn(red, 109, -30, r)))
    return out


def read_all(red, made):
    return {name: [how(red)[0] for _tag, how in lines] for name, lines in made.items()}


def fmt(style, **more):
    d = {"style": style, "weight": WEIGHT, "color": RED, "visible": True}
    d.update(more)
    return d


def reopened(path, doc_name):
    doc = FreeCAD.openDocument(path)
    settle(2)
    page = doc.getObject("Page")
    page.ViewObject.show()
    settle(3)
    return doc


def rewritten(path, new, sub):
    """the file at path again at new, sub done on its document"""
    with zipfile.ZipFile(path) as z, zipfile.ZipFile(new, "w", zipfile.ZIP_DEFLATED) as o:
        for item in z.infolist():
            data = z.read(item.filename)
            if item.filename == "Document.xml":
                text, n = sub(data.decode("utf-8"))
                data = text.encode("utf-8")
            o.writestr(item, data)
    return n


def run():
    try:
        GENERAL.SetBool("PageRendererVg", False)
        STANDARDS.SetInt("LineStandard", 2)  # ANSI, ASME, ISO
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("StyleDrawn")
        src = doc.addObject("Part::Feature", "Shape")
        src.Shape = model()
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [src]
        view.Direction = (0.0, 0.0, 1.0)
        view.XDirection = (1.0, 0.0, 0.0)
        view.ScaleType = "Custom"
        view.Scale = 1.0
        view.X, view.Y = AT
        doc.recompute()
        page.ViewObject.show()
        settle(4)
        edges = bar_edges(view)
        if not check("the model's five edges are in the view", len(edges) == 5, edges):
            return
        for k in range(5):
            view.formatGeometricEdge(edges[k], k + 1, WEIGHT, RED, True)
        shown(doc)
        red = picture("reference")
        reference = [pattern(red, along(-129, -71, 70 - 20 * k))[0] for k in range(5)]
        wanted = [WORDS[s] for s in range(1, 6)]
        if not check("a model edge given each style is drawn in it (the reference)",
                     reference == wanted, reference):
            return

        made = makers(view)
        shown(doc)
        red = picture("makers")
        for name, got in read_all(red, made).items():
            check("%s draws the style it is given, 1 to 5" % name, got == wanted, got)

        # a Format, set on a line made plain
        plain = view.makeCosmeticLine(V(-50, 14, 0), V(10, 14, 0))
        edge = view.getCosmeticEdge(plain)
        edge.Format = {"weight": WEIGHT, "color": RED}
        shown(doc)
        check("a line made with no style, its Format set with none, keeps its line: dashed",
              pattern(picture(), along(-50, 10, 14))[0] == "dashed", edge.Format)
        got = []
        for s in range(1, 6):
            view.getCosmeticEdge(plain).Format = fmt(s)
            shown(doc)
            got.append(pattern(picture(), along(-50, 10, 14))[0])
        check("a Format's style set on a cosmetic edge is drawn, 1 to 5", got == wanted, got)

        # read, changed, set again
        f = view.getCosmeticEdge(plain).Format
        f["weight"] = 0.6
        view.getCosmeticEdge(plain).Format = f
        shown(doc)
        got = pattern(picture(), along(-50, 10, 14))[0]
        check("Format read, its weight changed, set again: the pattern stays",
              got == wanted[-1], got)
        f = view.getCosmeticEdge(plain).Format
        f["style"] = 2
        view.getCosmeticEdge(plain).Format = f
        shown(doc)
        got = pattern(picture(), along(-50, 10, 14))[0]
        check("Format read, its style changed to dashed, set again: dashed", got == "dashed", got)

        # a model edge formatted again
        got = []
        for s in (2, 3, 4, 5, 1):
            view.formatGeometricEdge(edges[0], s, WEIGHT, RED, True)
            shown(doc)
            got.append(pattern(picture(), along(-129, -71, 70))[0])
        check("formatGeometricEdge again on an edge draws the new style",
              got == [WORDS[s] for s in (2, 3, 4, 5, 1)], got)

        # a centre line across the third bar, level with its middle
        end = time.time() + 30
        face = None
        while face is None and time.time() < end:
            for i in range(20):
                try:
                    b = view.getFaceByIndex(i).BoundBox
                except Exception:
                    continue
                if abs(b.XLength - 60) < 0.1 and abs(b.YMin - 30) < 0.1:
                    face = i
            settle(0.3)
        if check("the third bar's face is in the view", face is not None):
            centre = view.makeCenterLine(["Face%d" % face], 1)
            got = []
            for s in range(1, 6):
                view.getCenterLine(centre).Format = fmt(s)
                shown(doc)
                got.append(pattern(picture(), along(-128, -72, 34))[0])
            check("a Format's style set on a centre line is drawn, 1 to 5", got == wanted, got)

        # a line number
        try:
            numbered = view.makeCosmeticLine(V(-50, -20, 0), V(10, -20, 0), 1, WEIGHT, RED,
                                             DASH_DOT_LINE)
            view.getCosmeticEdge(plain).Format = fmt(1, lineNumber=DASH_DOT_LINE)
            shown(doc)
            red = picture()
            got = [pattern(red, along(-50, 10, y))[0] for y in (-20, 14)]
            check("a line number given wins over the style, in a maker and in a Format",
                  got == ["dash-dot"] * 2, got)
            check("... and Format tells it",
                  view.getCosmeticEdge(numbered).Format.get("lineNumber") == DASH_DOT_LINE,
                  view.getCosmeticEdge(numbered).Format)
        except (TypeError, ValueError) as e:
            check("a line number given wins over the style, in a maker and in a Format", False, e)

        # files
        doc.BlobCompression = "Deflate"  # what Python's zipfile reads
        path = os.path.join(OUT, "styles.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        settle(1)
        doc = reopened(path, "styles")
        got = read_all(picture("reopened"), made)
        check("saved and opened again, each scripted line keeps its pattern",
              all(p == wanted for p in got.values()), got)
        FreeCAD.closeDocument(doc.Name)
        settle(1)

        def cosmetic_only(change):
            """change done on the line number elements of the cosmetic edges' property"""
            def sub(text):
                m = re.search(r'<Property name="CosmeticEdges".*?</Property>', text, re.S)
                part, n = re.subn(r'<LineNumber value="\d+"/>', change, m.group(0))
                return text[:m.start()] + part + text[m.end():], n
            return sub

        old = os.path.join(OUT, "before618.FCStd")
        n = rewritten(path, old, cosmetic_only(""))
        doc = reopened(old, "before618")
        got = read_all(picture(), made)
        check("a file with styles and no line numbers (before 618) draws the styles, as before",
              n >= 30 and all(p == wanted for p in got.values()), (n, got))
        FreeCAD.closeDocument(doc.Name)
        settle(1)
        since = os.path.join(OUT, "since618.FCStd")
        n = rewritten(path, since, cosmetic_only('<LineNumber value="1"/>'))
        doc = reopened(since, "since618")
        got = read_all(picture(), made)
        check("a file with styles and a solid line's number (a script's, since 618) draws them "
              "solid, as before", n >= 30 and all(set(p) == {"solid"} for p in got.values()),
              (n, got))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
