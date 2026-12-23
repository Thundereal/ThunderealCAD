# SPDX-License-Identifier: LGPL-2.1-or-later
"""A centre line crosses its circle on both sides: its dashes are laid out from its
middle, on the screen, in a PDF and by the renderer alike.

Register 946. A line's pattern began at the line's end and stopped where the line
did: the cross on a 9 mm hole reached past the circle on two sides, and on the other
two a dot stood alone outside it. Add Bolt Circle Centerlines drew plain solid lines,
and so did a centre line made by a script. And Add Circle Centerlines took no notice
of a style chosen in Select Line Attributes, where its own page says to choose it.

A plate 100 x 60 with a 20 mm bore and four 9 mm holes, not evenly spaced on their
circle, seen from above. The page is drawn twice, by its Qt scene and by the renderer
off the screen, and the ink is read along each line. Claims, in both:
  - a small hole's cross is plain: ink from one end to the other;
  - the bore's lines have the pattern: a long mark at both ends, one in the middle,
    gaps between, and the same read from either end;
  - the bolt circle has a mark through each hole's centre, and gaps;
  - a centre line between two edges, made by a script with no format, has the pattern
    and is even too;
  - a dashed line is left as it was: its pattern begins at its end.
And:
  - what a line is does not change: a cosmetic line stored solid stays solid;
  - a style chosen in Select Line Attributes is taken by both commands.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DECOR = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations")
V = FreeCAD.Vector
HOLES = [(-38, -18), (38, -18), (-38, 18), (38, 18)]
PITCH = math.hypot(38, 18)
WIDE, HIGH = 5940, 4200     # an A4 sheet at 20 pixels a mm
PPM = 20.0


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
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible():
            return w
    return None


def qt_image(page):
    """the sheet as the page's scene draws it, 20 pixels a mm"""
    img = QtGui.QImage(WIDE, HIGH, QtGui.QImage.Format_RGB32)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing, True)
    page_view().scene().render(p, QtCore.QRectF(0, 0, WIDE, HIGH),
                               QtCore.QRectF(0, -2100, 2970, 2100))
    p.end()
    return img


def vg_image(page):
    """and as the renderer does"""
    import TechDrawGui
    path = os.path.join(OUT, "vg.png")
    TechDrawGui.renderPageVg(page, path, WIDE, HIGH)
    return QtGui.QImage(path)


class Ink:
    """the ink of a picture at places of the view, mm from its middle, y up"""

    def __init__(self, img, view):
        self.img, self.x, self.y = img, view.X.Value, view.Y.Value

    def at(self, x, y):
        cx, cy = (self.x + x) * PPM, HIGH - (self.y + y) * PPM
        # the darkest within half a line's width: a pixel off is no gap
        return max(255 - QtGui.qGray(self.img.pixel(int(cx) + i, int(cy) + j))
                   for i in range(-2, 3) for j in range(-2, 3)) > 110

    def along(self, a, b, step=0.1):
        n = int(round(math.dist(a, b) / step))
        return [self.at(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
                for i in range(n + 1)]

    def round(self, radius, step=0.1):
        n = int(round(2 * math.pi * radius / step))
        return [self.at(radius * math.cos(2 * math.pi * i / n),
                        radius * math.sin(2 * math.pi * i / n)) for i in range(n)]


def gaps(run):
    return sum(1 for i in range(1, len(run)) if run[i - 1] and not run[i])


def even(run):
    """the same read from either end, but for the edges of the marks"""
    return sum(a != b for a, b in zip(run, reversed(run))) <= 0.08 * len(run)


def make():
    doc = FreeCAD.newDocument("CentreLines")
    plate = Part.makeBox(100, 60, 10, V(-50, -30, 0))
    for x, y, r in [(0, 0, 10)] + [(x, y, 4.5) for x, y in HOLES]:
        plate = plate.cut(Part.makeCylinder(r, 30, V(x, y, -10)))
    part = doc.addObject("Part::Feature", "Plate")
    part.Shape = plate
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [part]
    view.Direction = (0.0, 0.0, 1.0)
    view.XDirection = (1.0, 0.0, 0.0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X, view.Y = 150, 110
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(4)
    return doc, page, view


def circles(view, radius):
    out = []
    for i in range(len(view.getEdgeNames())):
        e = view.getEdgeByIndex(i)
        if e is not None and e.Curve.TypeId == "Part::GeomCircle" \
                and abs(e.Curve.Radius - radius) < 1e-3:
            out.append("Edge%d" % i)
    return out


def sides(view):
    """the plate's left and right edges"""
    out = []
    for i in range(len(view.getEdgeNames())):
        e = view.getEdgeByIndex(i)
        b = e.BoundBox
        if b.XLength < 1e-6 and abs(b.YLength - 60) < 1e-3:
            out.append("Edge%d" % i)
    return out


def run_on(doc, view, command, names):
    before = set(tags(view))
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, n)
    FreeCADGui.runCommand(command, 0)
    settle(1.5)
    FreeCADGui.Selection.clearSelection()
    return [t for t in tags(view) if t not in before]


def tags(view):
    return [e.Tag for e in view.CosmeticEdges]


def numbers(view, made):
    return [view.getCosmeticEdge(t).Format["lineNumber"] for t in made]


def drawn(tier, ink):
    for x, y in HOLES:
        runs = [ink.along((x - 6.3, y), (x + 6.3, y)), ink.along((x, y - 6.3), (x, y + 6.3))]
        check("%s: the hole at (%d, %d): its cross is plain, from end to end" % (tier, x, y),
              all(all(r) for r in runs), [sum(r) / len(r) for r in runs])
    for name, a, b in (("across", (-11.9, 0), (11.9, 0)), ("up", (0, -11.9), (0, 11.9))):
        r = ink.along(a, b)
        mid = len(r) // 2
        check("%s: the bore's line %s: a mark at both ends and in the middle, gaps between"
              % (tier, name),
              all(r[:18]) and all(r[-18:]) and all(r[mid - 12:mid + 13]) and gaps(r) >= 2,
              (gaps(r), "".join("#" if i else "." for i in r[::3])))
        check("%s: ... even" % tier, even(r))
    r = ink.round(PITCH)
    n = len(r)
    for x, y in HOLES:
        i = int(round(math.atan2(y, x) % (2 * math.pi) / (2 * math.pi) * n))
        check("%s: the bolt circle: a mark through the hole at (%d, %d)" % (tier, x, y),
              all(r[(i + j) % n] for j in range(-13, 14)))
    check("%s: ... and gaps all round" % tier, 12 <= gaps(r) <= 60, gaps(r))
    r = ink.along((0, -29.9), (0, -11))
    check("%s: a script's centre line has a mark at its end, then a gap" % tier,
          all(r[:40]) and gaps(r) >= 1, "".join("#" if i else "." for i in r[::3]))
    r = ink.along((-48, 45), (48, 45))
    check("%s: a cosmetic line stored solid is solid" % tier, all(r), sum(r) / len(r))
    r = ink.along((-49.9, 50), (48, 50))
    first = r.index(False) if False in r else 0
    again = r.index(False, r.index(True, first)) - r.index(True, first) if gaps(r) > 1 else 0
    check("%s: a dashed line begins with a whole dash and is not fitted" % tier,
          gaps(r) > 3 and first and abs(first - again) <= 6, (first, again, gaps(r)))


def run():
    try:
        import TechDrawGui  # noqa: F401
        centre = DECOR.GetInt("LineStyleCenter", 4) + 1
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(0.5)
        doc, page, view = make()
        holes, bore = circles(view, 4.5), circles(view, 10)
        check("the view's four holes and its bore", (len(holes), len(bore)) == (4, 1),
              (holes, bore))
        solid = view.makeCosmeticLine(V(-50, 45, 0), V(50, 45, 0), 1)
        dashed = view.makeCosmeticLine(V(-50, 50, 0), V(50, 50, 0), 2)
        made = run_on(doc, view, "TechDraw_ExtensionCircleCenterLines", holes + bore)
        check("Add Circle Centerlines: ten lines in the centre line style (line %d)" % centre,
              numbers(view, made) == [centre] * 10, numbers(view, made))
        made = run_on(doc, view, "TechDraw_ExtensionHoleCircle", holes)
        check("Add Bolt Circle Centerlines: the circle and four lines in the same style",
              numbers(view, made) == [centre] * 5, numbers(view, made))
        tag = view.makeCenterLine(sides(view), 0)
        got = view.getCenterLine(tag).Format["lineNumber"]
        check("makeCenterLine with no format: the same style", got == centre, got)
        doc.recompute()
        settle(2)
        check("the cosmetic lines made in a style keep theirs",
              numbers(view, [solid])[0] == 1 and numbers(view, [dashed])[0] not in (1, centre),
              numbers(view, [solid, dashed]))
        for tier, image in (("Qt", qt_image), ("renderer", vg_image)):
            img = image(page)
            img.copy(1900, 700, 2300, 2300).save(os.path.join(OUT, "page-%s.png" % tier))
            drawn(tier, Ink(img, view))

        FreeCADGui.runCommand("TechDraw_ExtensionSelectLineAttributes", 0)
        settle(1.5)
        box = [w for w in mw().findChildren(QtWidgets.QComboBox, "cbLineStyle")
               if w.isVisible()][0]
        box.setCurrentIndex(3)
        settle(0.3)
        for b in mw().findChildren(QtWidgets.QDialogButtonBox):
            if b.isVisible() and b.button(QtWidgets.QDialogButtonBox.Ok):
                b.button(QtWidgets.QDialogButtonBox.Ok).click()
                break
        settle(1)
        made = run_on(doc, view, "TechDraw_ExtensionCircleCenterLines", bore)
        check("a style chosen in Select Line Attributes: Add Circle Centerlines takes it",
              numbers(view, made) == [4, 4], numbers(view, made))
        made = run_on(doc, view, "TechDraw_ExtensionHoleCircle", holes)
        check("... and Add Bolt Circle Centerlines", numbers(view, made) == [4] * 5,
              numbers(view, made))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
