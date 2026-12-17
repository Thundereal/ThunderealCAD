"""A section line is as long after a stored projection is put back as after
the base view is projected (docs/TechDrawStoredGeometry.md sec 9).

A section line's length is the base view's extent along it
(DrawViewPart::getSizeAlongVector), measured on the compounds the
projection extracted its edges from. A stored projection put back had its
edges and not those compounds, and the extent fell back to 1 mm: after a
recompute a worker made, after an undo and after an open that reused the
stored projection, every section line on the view was drawn 1 mm long plus
its two end extensions (the user, 2026-12-09: "after recompute, Section003's
section line length is shrinked. In fact, all section line length is
reduced"). The SVG of such a view (TechDraw.viewPartAsSvg) had no edges.

A plate with holes, a top view of it and two sections on it, one across X
and one across Y: two lines, two directions. Claims, each against the
lengths drawn after the view was projected here:
  - a Std_Refresh a worker takes, its result put in: both lines as long,
    and the view's SVG has as many paths;
  - an undo of that change: as long;
  - saved and opened again, the view put back from its stored projection
    and not projected again: as long. The page is set not to keep its views
    updated for that: a page that does projects every view again at the open
    (its views are touched by their own restore when it asks), which draws
    the line from a projection and does not reach the stored one.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SectionLinePutIn"
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
SECTION_LINE = 65536 + 172  # QGISectionLine::Type (QGIUserTypes.h)
TOLERANCE = 0.05  # mm on the page


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def settle(doc, pool, most=120):
    pump(0.3)
    end = time.time() + most
    while (pool.recomputing() or doc.Recomputing) and time.time() < end:
        pump(0.05)
    pump(3.0)


class Made:
    """The objects recomputed here"""

    def __init__(self):
        self.names = []

    def slotRecomputedObject(self, obj):
        if obj.Document.Name == DOC:
            self.names.append(obj.Name)


MADE = Made()


def lines():
    """(across X, across Y): the drawn length of each section line in mm,
    the long side of its bounding box -- the line across Y runs along the
    page's X, the one across X along its Y. Measured at one zoom, one pixel
    a page unit: the box carries the line's pick band, which is in screen
    pixels (602), and a page opened again is shown at a zoom of its own"""
    across_x = across_y = None
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() != "TechDrawGui::QGVPage":
            continue
        v.setTransform(QtGui.QTransform())
        v.viewport().update()
        pump(0.5)
        for it in v.scene().items():
            if it.type() != SECTION_LINE:
                continue
            r = it.sceneBoundingRect()
            if r.width() > r.height():
                across_y = r.width() / 10.0
            else:
                across_x = r.height() / 10.0
    return across_x, across_y


def svg_paths(view):
    import TechDraw
    return len(re.findall(r"<path", TechDraw.viewPartAsSvg(view)))


def same(got, want):
    return (got[0] is not None and got[1] is not None
            and abs(got[0] - want[0]) < TOLERANCE and abs(got[1] - want[1]) < TOLERANCE)


def fmt(pair):
    return tuple(None if x is None else round(x, 2) for x in pair)


def make():
    import Part
    import TechDraw  # noqa: F401
    doc = FreeCAD.newDocument(DOC)
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length = 200
    plate.Width = 120
    plate.Height = 10
    holes = doc.addObject("Part::Feature", "Holes")
    holes.Shape = Part.makeCompound([
        Part.makeCylinder(3, 30, FreeCAD.Vector(10 + 15 * i, 10 + 15 * j, -10))
        for i in range(12) for j in range(7)])
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base = plate
    cut.Tool = holes
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A3_Landscape_blank.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [cut]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.XDirection = FreeCAD.Vector(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X = 140
    view.Y = 180
    doc.recompute()
    for name, normal, x, y in (("SectionY", FreeCAD.Vector(0, 1, 0), 140, 80),
                               ("SectionX", FreeCAD.Vector(1, 0, 0), 330, 180)):
        sec = doc.addObject("TechDraw::DrawViewSection", name)
        page.addView(sec)
        sec.Source = [cut]
        sec.BaseView = view
        sec.ScaleType = "Custom"
        sec.Scale = 1.0
        sec.Direction = normal
        sec.SectionNormal = normal
        sec.SectionOrigin = FreeCAD.Vector(100, 50, 5)
        sec.X = x
        sec.Y = y
    doc.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    return doc


def run():
    path = os.path.join(OUT, DOC + ".FCStd")
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "TransactionLogCoalesceSeconds", 0)
        WORKERS.RemBool("RecomputeCommand")
        FreeCAD.addDocumentObserver(MADE)
        doc = make()
        pool = FreeCAD.workerPool(doc)
        pool.expectedRecompute()  # starts noting the times
        settle(doc, pool)
        here = lines()
        view = doc.getObject("View")
        paths_here = svg_paths(view)
        note("INFO projected here: lines %s mm, SVG paths %d" % (fmt(here), paths_here))
        if not check("both section lines drawn, longer than the plate is wide",
                     here[0] is not None and here[1] is not None
                     and here[0] > 120 and here[1] > 200, fmt(here)):
            raise RuntimeError("no lines to compare")

        # a change the top view does not show, recomputed by a worker
        doc.openTransaction("Plate height")
        doc.getObject("Plate").Height = 14
        doc.commitTransaction()
        before = dict(pool.recomputeInfo())
        FreeCADGui.runCommand("Std_Refresh")
        settle(doc, pool)
        info = pool.recomputeInfo()
        # put in, nothing made here by its type (the put-in still says each
        # object recomputed)
        if not check("the Std_Refresh is taken by a worker and its result put in",
                     info["Applied"] == before["Applied"] + 1
                     and info["MadeHere"] == 0 and info["ExecutedHere"] == 0,
                     dict((k, info[k]) for k in ("Started", "Applied", "MadeHere",
                                                 "ExecutedHere", "Unfit"))):
            raise RuntimeError("not the put-in route")
        got = lines()
        check("after a worker's put-in the section lines are as long as projected here",
              same(got, here), "%s against %s" % (fmt(got), fmt(here)))
        paths = svg_paths(view)
        check("after a worker's put-in the view's SVG has its edges",
              paths == paths_here, "%d paths against %d" % (paths, paths_here))

        MADE.names = []
        undos = list(doc.UndoNames)
        doc.undo()
        settle(doc, pool)
        if not check("the undo puts the plate back, the view not projected again",
                     "Plate height" in undos and doc.getObject("Plate").Height == 10
                     and "View" not in MADE.names, (undos[:3], MADE.names)):
            raise RuntimeError("not the undo route")
        got = lines()
        check("after an undo the section lines are as long as projected here",
              same(got, here), "%s against %s" % (fmt(got), fmt(here)))

        # recomputed here, clean, then saved and opened, the page not
        # updating its views: they are put back from the store and nothing
        # projects them
        WORKERS.SetBool("RecomputeCommand", False)
        doc.recompute()
        settle(doc, pool)
        WORKERS.RemBool("RecomputeCommand")
        doc.getObject("Page").KeepUpdated = False
        doc.saveAs(path)
        FreeCAD.closeDocument(DOC)
        pump(1.0)
        MADE.names = []
        doc = FreeCAD.openDocument(path)
        pool = FreeCAD.workerPool(doc)
        FreeCADGui.getDocument(DOC).getObject("Page").show()
        settle(doc, pool)
        if not check("the open puts the stored projection back, the view not projected",
                     "View" not in MADE.names, MADE.names):
            raise RuntimeError("not the open route")
        got = lines()
        check("after an open the section lines are as long as projected here",
              same(got, here), "%s against %s" % (fmt(got), fmt(here)))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemBool("RecomputeCommand")
        FreeCAD.removeDocumentObserver(MADE)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
