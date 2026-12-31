"""A dimension in error keeps its last good drawing on the page, drawn in the
error colour, and stays the user's to operate on (304; the reporter: "the old
wrong dimension label and arrow should be kept and selectable, so the user
can operate on it. make it shown red to indicate error").
A page with four views of four boxes and a dimension on each:
  - Good, a Distance on a box's long edge: valid, drawn as ever;
  - Lost, a DistanceX on the long edge of a view since rotated by 30 deg and
    scaled by 1.5, whose source is then swapped for a cylinder about the
    same centre: its reference is on no edge of the view now;
  - Flat, a DistanceY on a horizontal edge: no extent in Y (83a87a20b3);
  - Blank, on the other long edge of Lost's view, its saved geometry
    emptied as a file older than saved geometry has it: nothing to draw it
    from once its edge is gone.
Claims (with the page drawn by Qt, and by the backend when the family is run
with PageRendererVg on):
  - Lost and Flat are in error, said in their status, and drawn: their value
    text the last good one (Lost's 34.64 as drawn before the swap, Flat's
    0), its lines and arrows where the valid drawing had them -- the
    view's frame of now -- in the error colour, no reference error flag;
    the status as the label's tooltip;
  - Blank, with nothing to draw it from, is a "?" in the error colour;
  - selected, the error colour gives way to the selection's;
  - exported as SVG, the page carries the error colour, as shown;
  - the label is dragged by the mouse, the dimension's Y follows, still red;
  - a double click on the label opens the dimension's task panel;
  - saved, opened and recomputed: the same;
  - the reference repointed (Flat onto a vertical edge): valid in that one
    recompute, measured, drawn in the normal colour with its number.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ErrorDrawnRed"
REZ = 10.0
ZOOM = 0.35
V = FreeCAD.Vector
COLORS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Colors")
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
# QGraphicsItem types (TechDrawGui): the dimension, its label, the label's
# text, its lines, the reference error flag
DIMENSION = QtWidgets.QGraphicsItem.UserType + 106
LABEL = QtWidgets.QGraphicsItem.UserType + 107
TEXT = QtWidgets.QGraphicsItem.UserType + 130
FLAG = QtWidgets.QGraphicsItem.UserType + 131
LINES = QtWidgets.QGraphicsItem.UserType + 175

state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    """a loop of its own for `seconds`: the page's backend layer paints from
    events a bare processEvents() leaves queued, and a picture taken after
    one is of the frame before"""
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def busy(doc):
    try:
        if FreeCAD.workerPool(doc).recomputing():
            return True
    except Exception:
        pass
    return doc.Recomputing or any(
        o.waitingForResult() for o in doc.Objects if hasattr(o, "waitingForResult"))


def settle(doc, most=60):
    end = time.time() + most
    quiet = 0
    pump(0.3)
    while time.time() < end and quiet < 3:
        pump(0.3)
        quiet = 0 if busy(doc) else quiet + 1


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def error_rgb():
    c = COLORS.GetUnsigned("DimensionErrorColor", 0xE01B1BFF)
    return ((c >> 24) & 0xFF, (c >> 16) & 0xFF, (c >> 8) & 0xFF)


def is_red(p):
    """the error colour, or text in it blended with the background: the
    page's backend layer draws a small label's glyphs thinner than Qt does"""
    return p.red() > 120 and p.red() - max(p.green(), p.blue()) > 60


def is_black(p):
    """black, of any hue: the core of a glyph"""
    return max(p.red(), p.green(), p.blue()) < 60


def is_dark(p):
    """black or grey, as the normal colour's text is drawn, blended or not
    (the backend layer draws a small label's glyphs thinner than Qt); not
    the background's blue, nor red blended into it"""
    return (max(p.red(), p.green(), p.blue()) < 110 and abs(p.red() - p.green()) < 20
            and abs(p.green() - p.blue()) < 20)


def picture(gv):
    """the page's viewport as drawn now, the widget's own grab -- never the
    screen's pixels, which are the user's display. With the backend layer,
    run() has it read back into a raster viewport (PageRendererVgComposite
    off, as the techdraw-page-backend tests do), which a grab reads"""
    port = gv.viewport()
    if port.metaObject().className() == "QOpenGLWidget":
        note("INFO the viewport is a GL one a grab cannot read: the picture is not the page")
    port.repaint()
    pump(0.3)
    # Into a picture of three bytes a pixel, where Qt smooths a letter's edges in
    # greys. The grab's own has Windows' colours at them on a white sheet, and a page
    # without a template is one (1470): red to the left of each black stroke
    ratio = port.devicePixelRatioF()
    img = QtGui.QImage((QtCore.QSizeF(port.size()) * ratio).toSize(), QtGui.QImage.Format_RGB888)
    img.setDevicePixelRatio(ratio)
    img.fill(QtCore.Qt.white)
    port.render(img)
    return img


def count(img, gv, rect, test):
    """pixels passing `test` in a scene rectangle of the page's view"""
    tl = gv.mapFromScene(rect.topLeft())
    br = gv.mapFromScene(rect.bottomRight())
    ratio = img.devicePixelRatio()
    n = 0
    for y in range(int(min(tl.y(), br.y()) * ratio), int(max(tl.y(), br.y()) * ratio) + 1):
        for x in range(int(min(tl.x(), br.x()) * ratio), int(max(tl.x(), br.x()) * ratio) + 1):
            if 0 <= x < img.width() and 0 <= y < img.height():
                if test(QtGui.QColor(img.pixel(x, y))):
                    n += 1
    return n


def item_of(doc, name):
    """the page's item of dimension `name`: the one whose label is at its
    X and Y from its view -- found without selecting it, which would light
    it. (With the backend layer, a page opened from a file keeps a
    selection's light after it is cleared: its view's frame stays shown,
    on main as well -- 304's report.)"""
    gv = page_view()
    dim = doc.getObject(name)
    view = dim.References2D[0][0]
    at = QtCore.QPointF(REZ * (float(view.X) + float(dim.X)), -REZ * (float(view.Y) + float(dim.Y)))
    found, best = None, None
    for it in gv.scene().items():
        if it.type() != DIMENSION:
            continue
        for c in it.childItems():
            if c.type() == LABEL:
                d = c.sceneBoundingRect().center() - at
                far = abs(d.x()) + abs(d.y())
                if best is None or far < best:
                    found, best = it, far
    return found if best is not None and best < 5 * REZ else None


def plain_text(item):
    """the text of a QGCustomText: a QGraphicsTextItem, reached through its
    QObject, which PySide types by its meta-object"""
    obj = item.toGraphicsObject()
    if obj is not None and hasattr(obj, "toPlainText"):
        return obj.toPlainText()
    obj = shiboken6.wrapInstance(shiboken6.getCppPointer(obj)[0], QtWidgets.QGraphicsTextItem)
    return obj.toPlainText()


def look(doc, name, shot):
    """how the page draws dimension `name`: its text, tooltip, flag shown,
    the lines' scene rectangle, and the error-coloured and dark pixels over
    its label and at the two ends of its lines"""
    gv = page_view()
    it = item_of(doc, name)
    if it is None:
        return None
    got = {"shown": it.isVisible(), "text": "", "tip": "", "flag": False, "lines": None}
    label = None
    for child in it.childItems():
        if child.type() == LABEL:
            label = child
            got["tip"] = child.toolTip()
            texts = []
            for t in child.childItems():
                if t.type() == TEXT and t.isVisible():
                    texts.append(plain_text(t))
            got["text"] = " ".join(s for s in texts if s)
        elif child.type() == FLAG:
            got["flag"] = child.isVisible()
        elif child.type() == LINES:
            r = child.sceneBoundingRect()
            if child.isVisible() and max(r.width(), r.height()) > 12:
                got["lines"] = r
    if label is not None:
        # the label in the middle of the picture, clear of its edges
        lr = label.sceneBoundingRect()
        gv.centerOn(lr.center())
        pump(1.0)
        img = picture(gv)
        img.save(os.path.join(OUT, shot + "-label.png"))
        got["label_red"] = count(img, gv, lr, is_red)
        got["label_dark"] = count(img, gv, lr, is_dark)
        got["label_black"] = count(img, gv, lr, is_black)
        got["label_ink"] = count(img, gv, lr, lambda p: is_dark(p) or is_black(p))
    gv.centerOn(it.sceneBoundingRect().center())
    pump(1.0)
    img = picture(gv)
    img.save(os.path.join(OUT, shot + ".png"))
    if got["lines"] is not None:
        r = got["lines"]
        ends = 0
        for x in (r.left(), r.right()):
            box = QtCore.QRectF(x - 30, r.top() - 5, 60, r.height() + 10)
            ends += 1 if count(img, gv, box, is_red) > 10 else 0
        got["ends_red"] = ends
        got["lines_red"] = count(img, gv, r, is_red)
    return got


#: the Good label as this run draws it: what another label's ink is judged
#: against (dark_enough)
GOOD = {}


def glyphs(got):
    return max(1, len("".join((got or {}).get("text", "").split())))


def dark_enough(got, against=None):
    """the normal colour's text drawn dark: its ink, the pixels dark or black
    together -- how the antialiasing splits a glyph between the two differs
    by platform (the "40": dark 24 black 33 on macOS, dark 16 black 27
    under xvfb on Linux), and the two as one set hold at least the larger,
    27 or more on both. Read with
    Qt drawing the page: the backend layer's thin glyphs blend into the
    background's blue, and what 304 changes is the error colour, which is
    read either way.

    The Good label is the reference, held to that bound. Any other label is
    held to Good as this run drew it, ink per glyph (356): a fixed bound
    cannot hold across platforms and texts -- on Windows the repointed "20"
    has 15 (dark 8, black 13), 0.45 of the "40"'s 33 per glyph, its glyphs
    thinner. At least a third of Good's ink per glyph: the dark "20" there
    is 7.5 a glyph against 5.5, a red label's antialiased fringe 2.6 (the
    "34.64": ink 13 under 61 red), so the bound sits between the two"""
    if TDGEN.GetBool("PageRendererVg", False):
        return True
    if not against or not against.get("label_ink"):
        # no Good drawn to judge by: the reference's own bound
        return got.get("label_ink", 0) > 15
    per_glyph = against.get("label_ink", 0) / glyphs(against)
    return got.get("label_ink", 0) / glyphs(got) >= per_glyph / 3.0


def same_rect(a, b, tol=2.0):
    return (a is not None and b is not None and abs(a.left() - b.left()) < tol
            and abs(a.right() - b.right()) < tol and abs(a.top() - b.top()) < tol
            and abs(a.bottom() - b.bottom()) < tol)


def show(got):
    if not got:
        return got
    g = dict(got)
    if g.get("lines") is not None:
        r = g["lines"]
        g["lines"] = "(%.1f,%.1f %.1fx%.1f)" % (r.left(), r.top(), r.width(), r.height())
    g["tip"] = g.get("tip", "")[:60]
    return g


def edges(view):
    out = []
    while True:
        try:
            edge = view.getEdgeByIndex(len(out))
        except Exception:
            break
        if edge is None:
            break
        out.append(edge)
    return out


def straight(view, horizontal, which=0):
    """the index of the view's `which`th long horizontal (or vertical) edge"""
    found = []
    for i, e in enumerate(edges(view)):
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if horizontal and abs(a.y - b.y) < 1e-6 and abs(a.x - b.x) > 30:
            found.append(i)
        if not horizontal and abs(a.x - b.x) < 1e-6 and abs(a.y - b.y) > 10:
            found.append(i)
    return found[which] if which < len(found) else None


def in_error(dim):
    return "Invalid" in dim.State


def build(doc):
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    page.Template = tmpl
    views = {}
    for i, (name, x, y) in enumerate((("View", 60, 160), ("View2", 200, 160),
                                      ("View3", 60, 60))):
        box = doc.addObject("Part::Box", "Box%d" % i)
        box.Length, box.Width, box.Height = 40, 20, 10
        view = doc.addObject("TechDraw::DrawViewPart", name)
        page.addView(view)
        view.Source = [box]
        view.Direction = V(0, 0, 1)
        view.ScaleType = "Custom"
        view.Scale = 1.0
        view.X, view.Y = x, y
        views[name] = view
    doc.recompute()
    settle(doc)
    dims = {}
    for name, vname, kind, which, at in (("Good", "View", "Distance", 0, (0, 25)),
                                         ("Lost", "View2", "DistanceX", 0, (0, 30)),
                                         ("Flat", "View3", "DistanceY", 0, (-35, 0)),
                                         ("Blank", "View2", "Distance", 1, (0, -30))):
        view = views[vname]
        dim = doc.addObject("TechDraw::DrawViewDimension", name)
        dim.Type = kind
        dim.References2D = [(view, "Edge%d" % straight(view, True, which))]
        page.addView(dim)
        dim.X, dim.Y = at
        dims[name] = dim
    doc.recompute()
    settle(doc)
    return page, views, dims


def show_page(page):
    page.ViewObject.doubleClicked()
    pump(2)
    gv = page_view()
    if gv is not None:
        gv.resetTransform()
        gv.scale(ZOOM, ZOOM)
        gv.centerOn(QtCore.QPointF(130 * REZ, -145 * REZ))
        pump(1)
    return gv


def mouse(gv, kind, pos, button=QtCore.Qt.NoButton, buttons=QtCore.Qt.NoButton):
    vp = gv.viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def label_pos(doc, name):
    gv = page_view()
    it = item_of(doc, name)
    for child in it.childItems():
        if child.type() == LABEL:
            return gv.mapFromScene(child.sceneBoundingRect().center())
    return None


def drawn_red(tag, got, text, ends=True):
    """drawn in the error colour with `text`; `ends`: arrows at both ends of
    its lines (not for a distance of 0, whose arrows meet)"""
    check("%s: shown, its value text the last good one %r" % (tag, text),
          got is not None and got["shown"] and got["text"].startswith(text), show(got))
    if got is None:
        return
    check("... no reference error flag", not got["flag"], show(got))
    check("... the label in the error colour, nothing dark",
          got.get("label_red", 0) > 8 and got.get("label_black", 0) < 5, show(got))
    check("... its lines drawn, in the error colour" + (", arrows at both ends" if ends else ""),
          got["lines"] is not None and got.get("lines_red", 0) > 20
          and (not ends or got.get("ends_red", 0) == 2), show(got))


def scenario(doc, page, views, dims, made):
    lost, flat, blank, good = dims["Lost"], dims["Flat"], dims["Blank"], dims["Good"]
    gv = show_page(page)
    if not check("the page's view is shown", gv is not None):
        return
    note("INFO error colour %s, page renderer %s" % (error_rgb(), TDGEN.GetBool("PageRendererVg", False)))
    if TDGEN.GetBool("PageRendererVg", False):
        picture(gv)
        covered = gv.property("vgItemsCovered")
        check("with the backend layer on, the layer draws the page's items (read back)",
              covered and covered > 0, (covered, gv.property("vgItemsPainted")))

    port = gv.viewport()
    note("INFO cursor %s, viewport on screen %s" % (QtGui.QCursor.pos().toTuple(), (
        port.mapToGlobal(QtCore.QPoint(0, 0)).toTuple(), port.width(), port.height())))
    got = look(doc, "Good", "good")
    check("Good: valid, drawn dark with its number, not red",
          not in_error(good) and got and got["text"].startswith("40")
          and got.get("label_red", 1) < 5 and dark_enough(got), show(got))
    if got:
        GOOD.update(got)

    for tag, dim in (("Lost", lost), ("Flat", flat), ("Blank", blank)):
        check("%s: in error, said in its status" % tag,
              in_error(dim) and bool(dim.getStatusString()), (dim.State, dim.getStatusString()))

    got = look(doc, "Lost", "lost")
    drawn_red("Lost", got, made["text"])
    if got is not None:
        check("... its lines where the valid drawing had them, the view's frame of now "
              "(rotated, scaled)", same_rect(got["lines"], made["lines"]),
              (show(got)["lines"], show(made)["lines"]))
        check("... its status the label's tooltip",
              got["tip"] and got["tip"] == lost.getStatusString(), (got["tip"],))

    got = look(doc, "Flat", "flat")
    drawn_red("Flat", got, "0", ends=False)

    got = look(doc, "Blank", "blank")
    check("Blank: nothing to draw it from -- a '?' in the error colour, no flag, no lines",
          got is not None and got["shown"] and got["text"] == "?" and not got["flag"]
          and got["lines"] is None and got.get("label_red", 0) > 5, show(got))

    # exported as shown: the error colour is in the SVG
    import TechDrawGui
    svg = os.path.join(OUT, "page.svg")
    TechDrawGui.exportPageAsSvg(page, svg)
    pump(1)
    with open(svg, encoding="utf-8", errors="replace") as f:
        text = f.read().lower()
    red = "#%02x%02x%02x" % error_rgb()
    check("exported as SVG, the page carries the error colour %s" % red,
          red in text, (os.path.getsize(svg), text.count(red)))

    # selected: the selection's colour, not the error's
    unsel = look(doc, "Lost", "lost-again")
    it = item_of(doc, "Lost")
    lr = [c for c in it.childItems() if c.type() == LABEL][0].sceneBoundingRect()
    gv.centerOn(lr.center())
    FreeCADGui.Selection.addSelection(doc.Name, "Lost")
    pump(0.5)
    img = picture(gv)
    img.save(os.path.join(OUT, "lost-selected.png"))
    sel_red = count(img, gv, lr, is_red)
    check("selected, the label in the selection colour: the error colour gives way",
          unsel and sel_red <= max(3, unsel.get("label_red", 0) // 10),
          (unsel and unsel.get("label_red"), sel_red))
    FreeCADGui.Selection.clearSelection()
    pump(0.5)
    return gv


def drag_and_edit(doc, gv):
    lost = doc.getObject("Lost")
    y = float(lost.Y)
    p = label_pos(doc, "Lost")
    one_mm = REZ * gv.transform().m11()
    mouse(gv, QtCore.QEvent.MouseMove, p)
    mouse(gv, QtCore.QEvent.MouseButtonPress, p, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    q = p
    for i in range(1, 11):
        q = QtCore.QPoint(p.x(), int(round(p.y() - i * one_mm)))
        mouse(gv, QtCore.QEvent.MouseMove, q, QtCore.Qt.NoButton, QtCore.Qt.LeftButton)
    mouse(gv, QtCore.QEvent.MouseButtonRelease, q, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    settle(doc)
    FreeCADGui.Selection.clearSelection()
    gone = (p.y() - q.y()) / one_mm
    check("Lost: its label dragged %.1f mm up the page, its Y follows" % gone,
          gone > 8 and abs(float(lost.Y) - y - gone) < 0.5, (y, float(lost.Y)))
    got = look(doc, "Lost", "lost-dragged")
    check("... still in error, still drawn red with its text",
          in_error(lost) and got and got.get("label_red", 0) > 20 and not got["flag"], show(got))

    FreeCADGui.Selection.clearSelection()
    p = label_pos(doc, "Lost")
    mouse(gv, QtCore.QEvent.MouseMove, p)
    mouse(gv, QtCore.QEvent.MouseButtonPress, p, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    mouse(gv, QtCore.QEvent.MouseButtonRelease, p, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    mouse(gv, QtCore.QEvent.MouseButtonDblClick, p, QtCore.Qt.LeftButton, QtCore.Qt.LeftButton)
    mouse(gv, QtCore.QEvent.MouseButtonRelease, p, QtCore.Qt.LeftButton, QtCore.Qt.NoButton)
    pump(1.5)
    dialog = FreeCADGui.Control.activeDialog()
    editing = FreeCADGui.ActiveDocument.getInEdit() if FreeCADGui.ActiveDocument else None
    check("a double click on its label opens the dimension's task panel",
          dialog and editing is not None and editing.Object.Name == "Lost",
          (dialog, editing and editing.Object.Name))
    if dialog:
        FreeCADGui.Control.closeDialog()
        FreeCADGui.ActiveDocument.resetEdit()
        pump(1)


def run():
    try:
        # with the backend layer, its picture read back into a raster
        # viewport, which the widget's grab reads (this run's profile only)
        TDGEN.SetBool("PageRendererVgComposite", False)
        TDGEN.SetBool("PageRendererVgVerify", False)
        doc = FreeCAD.newDocument(DOC)
        page, views, dims = build(doc)
        lost = dims["Lost"]
        # rotated and scaled after it was made: its saved geometry is of the
        # view as it was
        views["View2"].Rotation = 30
        views["View2"].Scale = 1.5
        doc.recompute()
        settle(doc)
        show_page(page)
        made = look(doc, "Lost", "lost-valid")
        check("Lost: valid on the rotated, scaled view, drawn with its number",
              not in_error(lost) and made and made["text"].startswith("34.64")
              and made["lines"] is not None, (lost.State, show(made)))
        if not made:
            return
        # the edges they are on gone from the view; Blank as a file older
        # than saved geometry has it
        # about the box's centre, so the view is centred where it was
        cyl = doc.addObject("Part::Cylinder", "Cylinder")
        cyl.Radius, cyl.Height = 8, 10
        cyl.Placement.Base = V(20, 10, 0)
        dims["Blank"].SavedGeometry = []
        note("INFO Blank's saved geometry emptied: %d entries" % len(dims["Blank"].SavedGeometry))
        views["View2"].Source = [cyl]
        doc.recompute()
        settle(doc)
        note("INFO Lost %s | Flat %s | Blank %s" % tuple(
            dims[n].getStatusString() for n in ("Lost", "Flat", "Blank")))

        gv = scenario(doc, page, views, dims, made)
        if gv is None:
            return
        drag_and_edit(doc, gv)

        path = os.path.join(OUT, DOC + ".FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        pump(1)
        doc = FreeCAD.openDocument(path)
        doc.recompute()
        settle(doc)
        page = doc.getObject("Page")
        dims = {n: doc.getObject(n) for n in ("Good", "Lost", "Flat", "Blank")}
        views = {n: doc.getObject(n) for n in ("View", "View2", "View3")}
        note("INFO saved, opened and recomputed")
        gv = show_page(page)
        got = look(doc, "Lost", "reopened-lost")
        drawn_red("saved and opened: Lost", got, made["text"])
        got = look(doc, "Flat", "reopened-flat")
        drawn_red("saved and opened: Flat", got, "0", ends=False)
        got = look(doc, "Blank", "reopened-blank")
        check("saved and opened: Blank a '?' in the error colour",
              got is not None and got["text"] == "?" and got.get("label_red", 0) > 5, show(got))

        # repaired: the reference repointed onto a vertical edge
        flat = dims["Flat"]
        vertical = straight(views["View3"], False)
        doc.openTransaction("Repair Flat")
        flat.References2D = [(views["View3"], "Edge%d" % vertical)]
        doc.commitTransaction()
        doc.recompute()
        settle(doc)
        got = look(doc, "Flat", "repaired-flat")
        check("Flat repointed onto a vertical edge: valid in that recompute, 20, drawn dark "
              "with its number, nothing red, no flag",
              not in_error(flat) and abs(flat.getRawValue() - 20.0) < 1e-6 and got
              and got["text"].startswith("20") and got.get("label_red", 1) < 5
              and dark_enough(got, GOOD) and not got["flag"] and got["lines"] is not None,
              (flat.State, show(got), "Good's ink %s" % GOOD.get("label_ink")))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
