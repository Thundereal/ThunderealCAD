"""A double click anywhere on a dimension starts its edit, not only on its label.

The user, from tonight's stage (register 322): double-clicking dimensions "stopped
starting the edit after working for a while". dell's logger in the user's
session: every failing double click landed on the dimension's lines
(QGIDimLines) or an arrow (QGIArrow), the press and the double click going
to the dimension (QGIViewDimension); only the label (QGIDatumLabel) took a
double click. The whole dimension lights on hover, so either is expected to
work.

A box's view on a page, dimensions A and B. Each part is
double-clicked at a point found from the part's own geometry, and checked to
be the topmost item there (never a pixel guess). State only:
  - A's dimension line, both arrows and an extension line: A in edit, its
    panel open (before: nothing in edit);
  - A's label still;
  - B in edit, then a double click on A's line: A in edit, one panel (315);
  - an empty spot of the page: nothing in edit.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DoubleClickAnywhere"
REZ = 10.0
UT = QtWidgets.QGraphicsItem.UserType
DIMENSION, LABEL, ARROW, LINES = UT + 106, UT + 107, UT + 109, UT + 175

state = {"done": False}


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
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def panels(cls):
    return [w for w in mw().findChildren(QtWidgets.QWidget)
            if w.isVisible() and w.metaObject().className() == cls]


def in_edit(doc):
    vp = FreeCADGui.getDocument(doc.Name).getInEdit()
    return vp.Object.Name if vp is not None else None


def clear(doc):
    for _ in range(3):
        try:
            FreeCADGui.Control.closeDialog()
        except Exception:
            pass
        FreeCADGui.getDocument(doc.Name).resetEdit()
        settle(0.5)
    if doc.HasPendingTransaction:
        doc.commitTransaction()


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def group_of(gv, kind, at):
    """the item of type `kind` whose label is nearest the scene point `at`"""
    best, found = None, None
    for it in gv.scene().items():
        if it.type() != kind:
            continue
        for c in it.childItems():
            if c.type() == LABEL:
                d = c.sceneBoundingRect().center() - at
                far = abs(d.x()) + abs(d.y())
                if best is None or far < best:
                    best, found = far, it
    return found


def topmost(gv, pt):
    items = gv.scene().items(pt, QtCore.Qt.IntersectsItemShape, QtCore.Qt.DescendingOrder,
                             gv.transform())
    return items[0] if items else None


def points_on(item, n=600):
    """scene points along a path item's stroke: its shape(), the outline of
    the stroke for a path item (a TechDraw path item is handed out as a bare
    QGraphicsItem, which has no path())"""
    path = item.shape()
    return [item.mapToScene(path.pointAtPercent(i / float(n))) for i in range(n + 1)]


def points_in(item, step=1.0):
    """scene points over an item's bounding rectangle"""
    r = item.sceneBoundingRect()
    pts = []
    y = r.top()
    while y <= r.bottom():
        x = r.left()
        while x <= r.right():
            pts.append(QtCore.QPointF(x, y))
            x += step
        y += step
    return pts


def alone(gv, group, item, p):
    """at `p`, nothing else that takes a press: every item there is `item`,
    its group, or a part of its group, or is no selectable item (the page,
    its template). A point where the item lies over a view's edge belongs to
    that edge too, whose press wins over a part that takes none. The group
    is passed in and its parts asked for by isAncestorOf: climbing from an
    item by parentItem() from Python can delete a page item (register 398)."""
    for it in gv.scene().items(p, QtCore.Qt.IntersectsItemShape,
                               QtCore.Qt.DescendingOrder, gv.transform()):
        if it is item or it is group or group.isAncestorOf(it):
            continue
        try:
            selectable = bool(it.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable)
        except RuntimeError:
            # a wrapper PySide holds for an item since gone
            continue
        if selectable:
            return False
    return True


def hit(gv, group, item, candidates, keep=lambda p: True):
    """a candidate point where `item` is the topmost item, with nothing else
    there that takes a press; None if none"""
    for p in candidates:
        if keep(p) and topmost(gv, p) is item and alone(gv, group, item, p):
            return p
    return None


def double_click_at(gv, scene_pt):
    gv.centerOn(scene_pt)
    settle(0.5)
    pos = QtCore.QPointF(gv.mapFromScene(scene_pt))
    port = gv.viewport()
    glob_ = QtCore.QPointF(port.mapToGlobal(pos.toPoint()))
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoButton
    for kind, buttons in ((QtCore.QEvent.MouseButtonPress, left),
                          (QtCore.QEvent.MouseButtonRelease, none),
                          (QtCore.QEvent.MouseButtonDblClick, left),
                          (QtCore.QEvent.MouseButtonRelease, none)):
        ev = QtGui.QMouseEvent(kind, pos, glob_, left, buttons, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(port, ev)
        settle(0.05)
    settle(2)


def setup():
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                       "Templates", "**", "*A4*Landscape*.svg"), recursive=True)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    if templates:
        tmpl.Template = templates[0]
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = (0.0, 0.0, 1.0)
    view.ScaleType = "Custom"
    view.Scale = 2.0
    view.X, view.Y = 110, 140
    doc.recompute()
    settle(3)
    flat = []
    n = 0
    while True:
        try:
            e = view.getEdgeByIndex(n)
        except Exception:
            break
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if abs(a.y - b.y) < 1e-6 and e.Length > 1e-6:
            flat.append("Edge%d" % n)
        n += 1
    dims = {}
    for name, edge, y in (("A", flat[0], 40), ("B", flat[1], -40)):
        d = doc.addObject("TechDraw::DrawViewDimension", name)
        d.Type = "Distance"
        d.References2D = [(view, edge)]
        d.X, d.Y = 0, y
        page.addView(d)
        dims[name] = d
    doc.recompute()
    settle(3)
    page.ViewObject.doubleClicked()
    settle(3)
    gv = page_view()
    if gv is not None:
        gv.resetTransform()
        gv.scale(1.0, 1.0)
        settle(1)
    return doc, view, dims


def dim_parts(gv, dim, view):
    at = QtCore.QPointF(REZ * (float(view.X) + float(dim.X)),
                        -REZ * (float(view.Y) + float(dim.Y)))
    group = group_of(gv, DIMENSION, at)
    if group is None:
        return None
    parts = {"group": group}
    for c in group.childItems():
        if c.type() == LABEL:
            parts["label"] = c
        elif c.type() == LINES:
            parts["lines"] = c
        elif c.type() == ARROW:
            parts.setdefault("arrows", []).append(c)
    return parts


def label_free(label, margin=40.0):
    r = label.sceneBoundingRect().adjusted(-margin, -margin, margin, margin)
    return lambda p: not r.contains(p)


def run():
    try:
        doc, view, dims = setup()
        gv = page_view()
        if not check("the page is shown", gv is not None):
            return
        a = dim_parts(gv, dims["A"], view)
        if not check("A's label, lines and two arrows found",
                     a is not None and "label" in a and "lines" in a
                     and len(a.get("arrows", [])) == 2, a):
            return
        ly = a["label"].sceneBoundingRect().center().y()
        lines_pts = points_on(a["lines"])
        free = label_free(a["label"])
        arrow_rects = [x.sceneBoundingRect().adjusted(-15, -15, 15, 15) for x in a["arrows"]]
        clear_of_arrows = lambda p: not any(r.contains(p) for r in arrow_rects)  # noqa: E731
        # the dimension line runs near the label's height; an extension line
        # runs from the view's edge up to it, far below the label
        dim_line = hit(gv, a["group"], a["lines"], lines_pts,
                       lambda p: free(p) and clear_of_arrows(p) and abs(p.y() - ly) < 60)
        # an extension line: the middle of the points on it clear of the
        # label, the arrows and anything else (its ends meet the view's edge
        # and the dimension line)
        ext = [p for p in lines_pts if free(p) and clear_of_arrows(p) and abs(p.y() - ly) > 60
               and topmost(gv, p) is a["lines"] and alone(gv, a["group"], a["lines"], p)]
        ext_line = sorted(ext, key=lambda p: p.y())[len(ext) // 2] if ext else None
        arrows = [hit(gv, a["group"], x, points_in(x)) for x in a["arrows"]]
        note("INFO A: label %s, dimension line at %s, extension line at %s, arrows at %s"
             % (a["label"].sceneBoundingRect().center(), dim_line, ext_line, arrows))
        for what, pt in (("dimension line", dim_line), ("first arrow", arrows[0]),
                         ("second arrow", arrows[1]), ("extension line", ext_line)):
            clear(doc)
            if not check("A's %s: a point on it, topmost there" % what, pt is not None):
                continue
            double_click_at(gv, pt)
            check("a double click on A's %s: A in edit, its panel open" % what,
                  in_edit(doc) == "A" and len(panels("TechDrawGui::TaskDimension")) == 1,
                  (in_edit(doc), len(panels("TechDrawGui::TaskDimension"))))

        clear(doc)
        double_click_at(gv, a["label"].sceneBoundingRect().center())
        check("a double click on A's label: A in edit, as before",
              in_edit(doc) == "A" and len(panels("TechDrawGui::TaskDimension")) == 1,
              (in_edit(doc), len(panels("TechDrawGui::TaskDimension"))))

        # 315's rule from a line: B in edit, then A's line
        clear(doc)
        dims["B"].ViewObject.doubleClicked()
        settle(2)
        if check("B in edit first", in_edit(doc) == "B", in_edit(doc)) and dim_line is not None:
            double_click_at(gv, dim_line)
            check("with B in edit, a double click on A's line: A in edit, one panel",
                  in_edit(doc) == "A" and len(panels("TechDrawGui::TaskDimension")) == 1,
                  (in_edit(doc), len(panels("TechDrawGui::TaskDimension"))))

        # not to change: an empty spot of the page
        clear(doc)
        empty = QtCore.QPointF(REZ * 250, -REZ * 40)
        check("an empty spot of the page: nothing there", topmost(gv, empty) is None
              or topmost(gv, empty).type() not in (DIMENSION, LABEL, ARROW, LINES),
              topmost(gv, empty))
        double_click_at(gv, empty)
        check("a double click on an empty spot of the page: nothing in edit",
              in_edit(doc) is None, in_edit(doc))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
