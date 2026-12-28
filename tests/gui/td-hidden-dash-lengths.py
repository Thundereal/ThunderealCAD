"""A hidden line's dashes and gaps are as long as its line standard asks, at
the width the hidden line is drawn.

Register 360: a hidden edge's pen pattern was made for the visible line's
width (QGIViewPart::drawAllEdges and PageFeed's edge stroke handed
LineGenerator::getLinePen lineWidthScaled(), the thick width) and drawn at
the hidden width. Under a standard whose elements are multiples of the pen
width (ISO 128, ASME Y14.2, the default) that changes nothing: the pattern
is counted in pen widths and follows the width drawn. Under one whose
elements are lengths (ANSI Y14.2M), the pattern is those lengths divided by
the width given, so every dash and gap came out at hidden / thick of its
length -- half, at the 0.35 and 0.7 a view starts with.

Register 368: the element lengths were read as whole numbers
(LineGenerator::loadElements, std::stoi), so ANSI's "Gap,1.5" was a 1 mm
gap and the dash to gap ratio 3:1, where the standard asks 2:1.

One standard per run, TD_DASH_STANDARD its index among the line standards
shipped (0 ANSI, 1 ASME -- the default, 2 ISO; set before anything is
drawn: the page renderer reads the standard's elements once). Flat line
ends, the only ones whose dashes are their pattern's length (round and
square ends add a width to each dash and take it from each gap).

The model and page of techdraw-page-backend-line-widths.py: a box with a
pocket, seen from above, drawn at 20 pixels to the millimetre; the pocket's
top outline, 5 mm above the view's middle, is a hidden edge 16 mm long,
0.35 mm wide (the view's HiddenWidth). Its ink across, pixel by pixel along
15 mm of it, is read off the page renderer's picture; a dash is where the
ink is above half the line's most, and only whole dashes and gaps -- not
the first and last run, cut by the ends of the stretch read -- are measured.

  - ANSI: a dash is 3 mm, as the standard asks whatever the width (360),
    within a pixel; dash to gap is 2:1, as Dash 3 and Gap 1.5 are (368),
    within five per cent; a gap is 1.5 mm, within a pixel;
  - ASME, ISO: a dash is 12 widths, 4.2 mm, a gap 3 widths, 1.05 mm, within
    a pixel -- as on main before either fix.
Qt's page is read the same way and printed, not judged: its pen is a whole
number of tenths of a millimetre (QGIPrimPath::setTools), 0.3 for 0.35,
and its pattern follows that.
"""
import os
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "HiddenDashLengths"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
DEC = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations")
STD = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Standards")
STANDARD = int(os.environ.get("TD_DASH_STANDARD", "1"))
VIEW_X, VIEW_Y = 100.0, 150.0
ZOOM = 20.0  # pixels to the millimetre
LINE_Y = 5.0
SPAN = (-7.5, 7.5)
HIDDEN_MM = 0.35
STEPS = []
SEEN = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def line_dir():
    return os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "LineGroup")


def standard_name():
    names = sorted(f[: -len(".LineDef.csv")] for f in os.listdir(line_dir())
                   if f.endswith(".LineDef.csv"))
    return names[STANDARD]


def records(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                out.append([t.strip() for t in line.split(",")])
    return out


def asked():
    """The hidden line's dash and gap as the standard's files have them, in
    mm, and whether its elements are lengths (ANSI) or widths"""
    name = standard_name()
    elements = {r[0]: float(r[1]) for r in records(
        os.path.join(line_dir(), name + ".ElementDef.csv")) if len(r) >= 2}
    number = DEC.GetInt("LineStyleHidden", 1) + 1
    line = [r for r in records(os.path.join(line_dir(), name + ".LineDef.csv"))
            if r[0] == str(number)][0]
    pattern = [e for e in line[2:] if e]
    if pattern[0] in ("Gap", "Space"):
        pattern = pattern[1:]
    lengths = name.startswith("ANSI")
    unit = 1.0 if lengths else HIDDEN_MM
    return name, elements[pattern[0]] * unit, elements[pattern[1]] * unit, lengths


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def switch(on):
    # read back into a raster viewport: a widget grab cannot read a GL one
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVgRoundLineWidth", False)
    GEN.SetBool("PageRendererVg", on)


def at(mm_x, mm_y):
    return page_view().mapFromScene(
        QtCore.QPointF((VIEW_X + mm_x) * 10.0, -(VIEW_Y + mm_y) * 10.0))


def rgb(img, x, y):
    p = img.pixel(x, y)
    return ((p >> 16) & 255, (p >> 8) & 255, p & 255)


def away(p, paper):
    return max(abs(paper[c] - p[c]) for c in range(3)) / 255.0


def look():
    v = page_view()
    v.resetTransform()
    v.scale(ZOOM / 10.0, ZOOM / 10.0)
    v.centerOn(QtCore.QPointF(VIEW_X * 10.0, -(VIEW_Y + LINE_Y) * 10.0))
    for _ in range(3):
        QtWidgets.QApplication.processEvents()


def profile(tag):
    """The ink across the line (8 px either side; the floor's outline is
    20 px away) at each pixel along SPAN, grabbed in pieces centred on the
    line, so a small page view reads it as a large one does"""
    v = page_view()
    half = 8
    out = []
    paper = None
    x_mm = SPAN[0]
    piece = 0
    while x_mm < SPAN[1]:
        stop = min(SPAN[1], x_mm + 8.0)
        v.centerOn(QtCore.QPointF((VIEW_X + (x_mm + stop) / 2) * 10.0,
                                  -(VIEW_Y + LINE_Y) * 10.0))
        for _ in range(3):
            QtWidgets.QApplication.processEvents()
        img = per_point(v.grab().toImage())
        img.save(os.path.join(OUT, "%s-%d.png" % (tag, piece)))
        piece += 1
        if paper is None:
            # 2.5 mm below the line, inside the box, where nothing is drawn
            b = at((x_mm + stop) / 2, LINE_Y - 2.5)
            paper = rgb(img, b.x(), b.y())
        a, b = at(x_mm, LINE_Y), at(stop, LINE_Y)
        y = a.y()
        for x in range(a.x(), b.x()):
            if not (half <= y < img.height() - half and 0 <= x < img.width()):
                raise RuntimeError("the line is read outside the picture, at %d, %d of %d x %d"
                                   % (x, y, img.width(), img.height()))
            out.append(sum(away(rgb(img, x, y + d), paper) for d in range(-half, half + 1)))
        x_mm = stop
    return out


def runs(prof):
    top = max(prof)
    on = [p > top / 2 for p in prof]
    out = []
    start = 0
    for i in range(1, len(on) + 1):
        if i == len(on) or on[i] != on[start]:
            out.append(("dash" if on[start] else "gap", i - start))
            start = i
    return out, top


def measure(tag):
    def fn():
        look()
        prof = profile(tag)
        r, top = runs(prof)
        whole = r[1:-1]
        dashes = [n for k, n in whole if k == "dash"]
        gaps = [n for k, n in whole if k == "gap"]
        with open(os.path.join(OUT, tag + "-profile.txt"), "w", encoding="utf-8") as f:
            f.write(" ".join("%.2f" % p for p in prof) + "\n")
        note("NOTE %s: most ink across %.2f px; runs (px) %s" % (
            tag, top, " ".join("%s%d" % (k[0], n) for k, n in r)))
        SEEN[tag] = (top, dashes, gaps)
    fn.__name__ = "measure_" + tag
    return fn


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def judge():
    name, dash_mm, gap_mm, lengths = asked()
    note("INFO standard %d %s, hidden line %d: dash %.3f mm, gap %.3f mm asked (%s)" % (
        STANDARD, name, DEC.GetInt("LineStyleHidden", 1) + 1, dash_mm, gap_mm,
        "lengths" if lengths else "widths of %.2f mm" % HIDDEN_MM))
    if "qt" in SEEN:
        top, dashes, gaps = SEEN["qt"]
        note("NOTE Qt, not judged: dash %.3f mm, gap %.3f mm (whole dashes %s, gaps %s px)"
             % (mean(dashes) / ZOOM, mean(gaps) / ZOOM, dashes, gaps))
    if not check("the page renderer drew the hidden line, dashed", "vg" in SEEN
                 and SEEN["vg"][0] > 3.0 and len(SEEN["vg"][1]) >= 1
                 and len(SEEN["vg"][2]) >= 1, SEEN.get("vg")):
        return
    top, dashes, gaps = SEEN["vg"]
    d, g = mean(dashes) / ZOOM, mean(gaps) / ZOOM
    px = 1.0 / ZOOM
    detail = "dash %.3f mm, gap %.3f mm (whole dashes %s, gaps %s px)" % (d, g, dashes, gaps)
    check("%s: a dash is %.2f mm, as asked, within a pixel" % (name, dash_mm),
          all(abs(n / ZOOM - dash_mm) <= px for n in dashes), detail)
    if lengths:
        check("%s: dash to gap is %.2f, as the standard's elements are, within 5%%"
              % (name, dash_mm / gap_mm),
              abs((d / g) / (dash_mm / gap_mm) - 1.0) <= 0.05, detail)
    check("%s: a gap is %.2f mm, as asked, within a pixel" % (name, gap_mm),
          all(abs(n / ZOOM - gap_mm) <= px for n in gaps), detail)


def make():
    import TechDrawGui  # noqa: F401  the view providers
    import Part
    switch(False)
    STD.SetInt("LineStandard", STANDARD)
    GEN.SetInt("EdgeCapStyle", 2)
    doc = FreeCAD.newDocument(DOC)
    outer = doc.addObject("Part::Box", "Outer")
    outer.Length, outer.Width, outer.Height = 30, 20, 10

    def rect(y0, y1, z):
        pts = [FreeCAD.Vector(7, y0, z), FreeCAD.Vector(23, y0, z),
               FreeCAD.Vector(23, y1, z), FreeCAD.Vector(7, y1, z)]
        return Part.makePolygon(pts + pts[:1])

    inner = doc.addObject("Part::Feature", "Inner")
    inner.Shape = Part.makeLoft([rect(6, 14, 0), rect(5, 15, 5)], True, True)
    cut_ = doc.addObject("Part::Cut", "Cut")
    cut_.Base, cut_.Tool = outer, inner
    doc.recompute()
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [cut_]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.XDirection = FreeCAD.Vector(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.HardHidden = True
    view.X, view.Y = VIEW_X, VIEW_Y
    doc.recompute()
    FreeCADGui.getDocument(DOC).getObject("View").HiddenWidth = HIDDEN_MM
    FreeCADGui.getDocument(DOC).getObject("Page").show()


def to_backend():
    switch(True)


def finish():
    try:
        judge()
    except Exception:
        note("ABORT judging: " + traceback.format_exc().replace("\n", " | "))
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


STEPS += [(1000, make), (6000, look), (1500, measure("qt")),
          (500, to_backend), (4000, look), (1500, measure("vg"))]
advance()
