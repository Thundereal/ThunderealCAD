# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view's label is what the pointer on it is on: it lights the view and takes
the press for it, not an edge or a line that only passes near (register 1410).

The label under a view's frame is a handle to drag the view by. An edge is picked
within a band of screen pixels (602), and 631's rule keeps a band from what the
pointer is directly on, but the label was not among the things that rule counts:
with a large page shown whole, half of a view's label went to the bottom edge of
its own view. Beside a dimension's line the hover and the press were two things:
the line lit up, and the view was taken.

A page with frames shown and a view above another, at three zooms forced small,
the same everywhere. A row of points a pixel apart, from the bottom of the label
to its top:
  - where the view can take the pointer, the label lights the view as a whole and
    the press takes the view. The box of the label reaches a little out of the
    frame, and there it is no handle, as before;
  - at every point, what lights up is what the press takes;
  - all of it again with a dimension's line right below the label;
  - with another view's edge under the label, the edge's own ink is the edge's,
    and its band is not;
  - a click on the label selects the view, and a drag from its top moves it.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
UT = 65536
VIEW, EDGE, VERTEX, DIMENSION = UT + 102, UT + 103, UT + 105, UT + 106
DATUM_LABEL, LABEL, BORDER, DIM_LINES = UT + 107, UT + 135, UT + 136, UT + 175
NAMES = {VIEW: "the view", EDGE: "an edge", VERTEX: "a corner", DIMENSION: "the dimension",
         DATUM_LABEL: "the dimension", DIM_LINES: "the dimension", None: "nothing"}
DOC = "LabelBand"
# scene units, ten to the millimetre, y down: the lower view is a square of 40 mm
# about 120, 110
LOWER_TOP = -1300.0
LEFT, NONE = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
# about an A1 page shown whole, an A4 page shown whole, and nearer
ZOOMS = (0.14, 0.35, 0.5)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while True:
        QtWidgets.QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def items(kind):
    return [it for it in page_view().scene().items() if it.type() == kind and it.isVisible()]


def label():
    """the upper view's: the topmost on the page"""
    found = [it for it in items(LABEL) if it.sceneBoundingRect().width() > 2.0]
    return min(found, key=lambda it: it.sceneBoundingRect().top())


def mouse(kind, pos, button=NONE, buttons=NONE):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def zoom_to(zoom, where):
    gv = page_view()
    gv.resetTransform()
    gv.scale(zoom, zoom)
    gv.centerOn(where)
    # the bands follow the zoom once it has settled
    settle(0.4)


def lights(pos):
    """what lights up with the pointer there: the kind, and the object's name and element"""
    mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(2, 2))
    settle(0.03)
    FreeCADGui.Selection.clearPreselection()
    mouse(QtCore.QEvent.MouseMove, pos)
    settle(0.05)
    pre = FreeCADGui.Selection.getPreselection()
    if not pre.ObjectName:
        return "nothing", ("", "")
    sub = (list(pre.SubElementNames) or [""])[0]
    kind = ("the dimension" if pre.ObjectName.startswith("Near") else
            "an edge" if sub.startswith("Edge") else
            "a corner" if sub.startswith("Vertex") else "the view" if not sub else sub)
    return kind, (pre.ObjectName, sub)


def takes(pos):
    """the kind of the item a press there goes to; released where it was"""
    mouse(QtCore.QEvent.MouseMove, pos)
    mouse(QtCore.QEvent.MouseButtonPress, pos, LEFT, LEFT)
    took = page_view().scene().mouseGrabberItem()
    kind = took.type() if took is not None else None
    mouse(QtCore.QEvent.MouseButtonRelease, pos, LEFT, NONE)
    return NAMES.get(kind, kind)


def runs(seq):
    out = []
    for s in seq:
        if out and out[-1][0] == s:
            out[-1][1] += 1
        else:
            out.append([s, 1])
    return ", ".join("%s x%d" % (a, n) for a, n in out)


def column(box):
    """points a pixel apart up the middle of the label, from its bottom to its top"""
    gv = page_view()
    x = gv.mapFromScene(box.center()).x()
    low = gv.viewportTransform().map(QtCore.QPointF(box.center().x(), box.bottom())).y()
    high = gv.viewportTransform().map(QtCore.QPointF(box.center().x(), box.top())).y()
    # whole pixels inside the box
    return [QtCore.QPoint(x, y) for y in range(int(low) - 1, int(high), -1)]


def up_the_label(what):
    for zoom in ZOOMS:
        box = label().sceneBoundingRect()
        zoom_to(zoom, box.center())
        FreeCADGui.Selection.clearSelection()
        points = column(box)
        gv = page_view()
        handle = [any(it.type() == VIEW for it in gv.items(p)) for p in points]
        lit = [lights(p) for p in points]
        took = [takes(p) for p in points]
        FreeCADGui.Selection.clearSelection()
        tag = "%s, at %s px a unit: " % (what, zoom)
        n = sum(handle)
        note("INFO %s%d points, the view under %d; light %s; take %s"
             % (tag, len(points), n, runs([a for a, _ in lit]), runs(took)))
        if not check(tag + "the view is under most of its label", n * 10 >= len(points) * 7,
                     (n, len(points))):
            continue
        lost = [t for t, h in zip(took, handle) if h and t != "the view"]
        check(tag + "a press on the label takes the view", not lost,
              "%d of %d lost: %s" % (len(lost), n, runs(lost)))
        dark = [w for (_, w), h in zip(lit, handle) if h and w != ("Upper", "")]
        check(tag + "the label lights the view as a whole", not dark,
              "%d of %d: %s" % (len(dark), n, runs(dark)))
        two = [(a, t) for (a, _), t in zip(lit, took) if a != t]
        check(tag + "what lights up is what the press takes", not two,
              "%d of %d: %s" % (len(two), len(points), runs(two)))


def line_across(x):
    """the height at which the dimension's line crosses a column, close up"""
    rects = [it.sceneBoundingRect() for it in items(DIM_LINES)]
    top, bottom = min(r.top() for r in rects), max(r.bottom() for r in rects)
    zoom_to(6.0, QtCore.QPointF(x, (top + bottom) / 2.0))
    lines = items(DIM_LINES)
    hits = []
    for i in range(int(top * 2), int(bottom * 2) + 1):
        p = QtCore.QPointF(x, i / 2.0)
        if any(it.shape().contains(it.mapFromScene(p)) for it in lines):
            hits.append(i / 2.0)
    run = hits[:1]
    for h in hits[1:]:
        if h - run[-1] > 1.0:
            break
        run.append(h)
    return (run[0] + run[-1]) / 2.0 if run else None


def dimension_below(gap):
    """a dimension of the lower view, its line `gap` units below the label"""
    doc = FreeCAD.getDocument(DOC)
    for other in ("Vertex1", "Vertex2", "Vertex3"):
        dim = doc.addObject("TechDraw::DrawViewDimension", "Near")
        dim.Type = "DistanceX"
        dim.References2D = [(doc.Lower, ["Vertex0", other])]
        doc.Page.addView(dim)
        doc.recompute()
        if abs(dim.getRawValue() - 20.0) < 0.01:
            break
        doc.removeObject(dim.Name)
    dim.X, dim.Y = 0.0, 35.0
    doc.recompute()
    settle(1.0)
    box = label().sceneBoundingRect()
    at = None
    for _ in range(3):
        at = line_across(box.center().x())
        if at is None:
            break
        if abs(at - box.bottom() - gap) < 0.6:
            break
        dim.Y = dim.Y.Value - (box.bottom() + gap - at) / 10.0
        doc.recompute()
        settle(0.6)
    return check("set up: a dimension's line runs %s units below the label" % gap,
                 at is not None and abs(at - box.bottom() - gap) < 1.0, (at, box.bottom()))


def put_label(x, bottom=None, middle=None):
    """the upper view moved until its label's middle is at x and its bottom, or its
    middle, at that height"""
    doc = FreeCAD.getDocument(DOC)
    off = None
    for _ in range(3):
        r = label().sceneBoundingRect()
        off = QtCore.QPointF(x - r.center().x(),
                             bottom - r.bottom() if middle is None else middle - r.center().y())
        if abs(off.x()) < 0.2 and abs(off.y()) < 0.2:
            break
        doc.Upper.X = doc.Upper.X.Value + off.x() / 10.0
        doc.Upper.Y = doc.Upper.Y.Value - off.y() / 10.0
        doc.recompute()
        settle(0.6)
    r = label().sceneBoundingRect()
    note("INFO the label's box %.1f, %.1f .. %.1f, %.1f" % (r.left(), r.top(), r.right(),
                                                            r.bottom()))
    return check("set up: the label stands where it is to be", abs(off.x()) < 1.0
                 and abs(off.y()) < 1.0, (off.x(), off.y()))


def an_edge_under_it():
    """the lower view's top edge through the middle of the label"""
    if not put_label(1310.0, middle=LOWER_TOP):
        return
    zoom_to(0.5, QtCore.QPointF(1310.0, LOWER_TOP))
    gv = page_view()
    ink = gv.mapFromScene(QtCore.QPointF(1310.0, LOWER_TOP))
    near = {it.type() for it in gv.items(ink)}
    if not check("another view's edge under the label: both are there",
                 EDGE in near and LABEL in near, sorted(near)):
        return
    lit, took = lights(ink), takes(ink)
    check("on that edge's own ink: the edge lights up and takes the press",
          (lit[0], lit[1][0], took) == ("an edge", "Lower", "an edge"), (lit, took))
    beside = QtCore.QPoint(ink.x(), ink.y() - 4)
    near = {it.type() for it in gv.items(beside)}
    check("4 px off it: still within the edge's band", EDGE in near, sorted(near))
    lit, took = lights(beside), takes(beside)
    check("there the view lights up and takes the press",
          (lit, took) == (("the view", ("Upper", "")), "the view"), (lit, took))
    FreeCADGui.Selection.clearSelection()


def click_and_drag():
    doc = FreeCAD.getDocument(DOC)
    box = label().sceneBoundingRect()
    zoom_to(0.14, box.center())
    # the pixel next to the view's own edge
    p = column(box)[-1]
    FreeCADGui.Selection.clearSelection()
    takes(p)
    settle(0.3)
    got = [(s.ObjectName, tuple(s.SubElementNames)) for s in FreeCADGui.Selection.getSelectionEx()]
    check("a click at the top of the label selects the view, not its edge",
          got == [("Upper", ())], got)
    FreeCADGui.Selection.clearSelection()
    was = (doc.Upper.X.Value, doc.Upper.Y.Value)
    mouse(QtCore.QEvent.MouseMove, p)
    mouse(QtCore.QEvent.MouseButtonPress, p, LEFT, LEFT)
    settle(0.6)
    q = p
    for i in range(1, 11):
        q = QtCore.QPoint(p.x() + 3 * i, p.y())
        mouse(QtCore.QEvent.MouseMove, q, NONE, LEFT)
        QtWidgets.QApplication.processEvents()
    mouse(QtCore.QEvent.MouseButtonRelease, q, LEFT, NONE)
    settle(0.8)
    moved = (doc.Upper.X.Value - was[0], doc.Upper.Y.Value - was[1])
    # 30 px at this zoom are 21 mm
    check("a drag from there moves the view", 15.0 < moved[0] < 25.0 and abs(moved[1]) < 2.0,
          moved)


def frames():
    """the frame shows and is what it was: 683's row has the rest"""
    box = label().sceneBoundingRect()
    zoom_to(0.5, box.center())
    shown = len(items(BORDER))
    mouse(QtCore.QEvent.MouseMove, page_view().mapFromScene(box.center()))
    settle(0.3)
    check("the pointer on the label leaves the frames shown", len(items(BORDER)) == shown >= 2,
          (shown, len(items(BORDER))))


def wait_for(*views):
    end = time.monotonic() + 30
    while any(v.waitingForResult() for v in views) and time.monotonic() < end:
        settle(0.1)
    settle(1.0)


def add_view(doc, name, x, y, scale):
    view = doc.addObject("TechDraw::DrawViewPart", name)
    doc.Page.addView(view)
    view.Source = [doc.Box]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.XDirection = FreeCAD.Vector(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = scale
    view.X, view.Y = x, y
    return view


def make():
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 20
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                 "A4_Landscape_blank.svg")
    page.Template = tmpl
    lower = add_view(doc, "Lower", 120, 110, 2.0)
    upper = add_view(doc, "Upper", 131, 172, 1.0)
    doc.recompute()
    wait_for(lower, upper)
    page.ViewObject.ShowFrames = True
    page.ViewObject.show()
    settle(2.0)


def run():
    try:
        import TechDrawGui  # noqa: F401
        GEN.SetBool("PageRendererVg", False)
        make()
        if not check("the page is shown", page_view() is not None):
            return
        if not check("both views have their labels and frames",
                     len(items(LABEL)) == 2 and len(items(BORDER)) == 2,
                     (len(items(LABEL)), len(items(BORDER)))):
            return
        if not put_label(1310.0, bottom=-1455.0):
            return
        frames()
        up_the_label("the label by itself")
        if dimension_below(5.0):
            up_the_label("a dimension's line below it")
        doc = FreeCAD.getDocument(DOC)
        for obj in [o for o in doc.Objects if o.Name.startswith("Near")]:
            doc.removeObject(obj.Name)
        doc.recompute()
        settle(0.5)
        an_edge_under_it()
        if put_label(1310.0, bottom=-1455.0):
            click_and_drag()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        GEN.RemBool("PageRendererVg")
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
