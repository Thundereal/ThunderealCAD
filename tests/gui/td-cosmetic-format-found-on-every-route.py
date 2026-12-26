"""A cosmetic edge and a centre line keep their format on every route that
puts a stored projection back (371).

The user, on a TechDraw page of the Windows stage: "there is an edge
selected in Techdraw. two problems. 1, the selected edge is rendered
thinner than the unselected state. 2, I cannot hide this edge, even though
I double click and set it to invisible. Other edges can."

Read from the code (dwin): CosmeticEdge and CenterLine are given a new tag
at each restore, CosmeticVertex keeps its own; the stored projection keeps
each edge's cosmetic tag. A projection put back from the store -- an open
that reuses it, an undo or a redo, a worker's result put in -- then names
records that are not there: the page draws the edge with no format, and
the line-decor dialog has none to change.

A box seen from above, a diagonal cosmetic line and a centre line on its
face. Per route, read off the page and the view:
  - the cosmetic edge, and the centre line, are found by selection
    (getCosmeticEdgeBySelection, getCenterLineBySelection);
  - its page item is drawn at its format's width, and the same width when
    selected -- on both layers: Qt's items, and the page renderer's (read
    back with its compositor off, as a grab of a GL viewport reads nothing);
  - double-clicked, "Visible" set to False in the line-decor dialog, OK:
    its page item is hidden.
  - an edge saved hidden stays off the page.
And once: a cosmetic edge and a centre line made in the same second have
ids of their own (each class seeds its random tags by the second).
Routes: as made (the control); saved and opened again; an older file
(no ids saved, the edge and the centre line sharing a tag) and one whose
stored projection names tags no record has (the stored
projection reused); an undo and a redo of a change of the view's scale; a worker's
recompute put in.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
V = FreeCAD.Vector
EDGE = QtWidgets.QGraphicsItem.UserType + 103
KEEP = []
WEIGHT = 0.7  # the cosmetic edge's own width, mm: unlike the view's lines
#: two strokes are drawn the same width when they measure within this, in
#: device pixels (width): the same pen measures within 0.05 here, and a
#: 0.5 mm pen in place of the cosmetic edge's 0.7 mm one over 1 px narrower
SAME_WIDTH = 0.4
#: the page's zoom while a width is measured: the centre line's 0.5 mm pen
#: measures some 3 device pixels, the slanted cosmetic edge's 0.7 mm some 4.7
ZOOM = 4


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def making(doc):
    return any(getattr(o, "waitingForResult", lambda: False)() for o in doc.Objects
               if hasattr(o, "waitingForResult"))


def settle(doc, seconds=60):
    end = time.time() + seconds
    pump(0.5)
    while (making(doc) or doc.Recomputing) and time.time() < end:
        pump(0.1)
    pump(1.0)


def page_view():
    for gv in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if gv.isVisible() and gv.metaObject().className() == "TechDrawGui::QGVPage":
            return gv
    return None


def items_raw(gv):
    """the page's edge items: (item, scene rect with the pick band)"""
    found = []
    its = gv.scene().items()
    KEEP.append(its)
    for it in its:
        if it.type() == EDGE and it.isVisible():
            found.append((it, it.sceneBoundingRect()))
    return found


def items(gv):
    """the page's edge items: (item, scene rect of the line). An edge's box
    carries its pick band, which is in screen pixels and so as wide as the
    zoom makes it (602), the same on every edge: the thinnest box across, a
    straight edge's, is that band, and it is taken off every box"""
    found = items_raw(gv)
    if found:
        half = min(min(r.width(), r.height()) for _, r in found) / 2.0
        found = [(it, r.adjusted(half, half, -half, -half)) for it, r in found]
    return found


def line_rect(gv, item):
    """`item`'s scene rect without its pick band, as items() has it"""
    r = item.sceneBoundingRect()
    widths = [min(q.width(), q.height()) for _, q in items_raw(gv)]
    half = min(widths) / 2.0 if widths else 0.0
    return r.adjusted(half, half, -half, -half)


def diagonals(gv):
    return [(p, r) for p, r in items(gv) if r.width() > 20 and r.height() > 20]


def diagonal(gv):
    """the cosmetic line: the largest edge neither horizontal nor vertical"""
    found = diagonals(gv)
    return max(found, key=lambda pr: pr[1].width())[0] if found else None


def centre(gv):
    """the centre line: the vertical edge midway between the box's two
    vertical sides -- where it was found as made (cl_x)"""
    verticals = [(p, r) for p, r in items(gv) if r.width() < 15 and r.height() > 50]
    want = STATE.get("cl_x")
    if want is None:
        if len(verticals) < 3:
            return None
        verticals.sort(key=lambda pr: pr[1].center().x())
        return verticals[len(verticals) // 2][0]
    for p, r in verticals:
        if abs(r.center().x() - want) < 2:
            return p
    return None


def width(item):
    """how wide the page draws `item`'s stroke, in device pixels, by scans
    across it: one per pixel of the middle third of its scene rectangle's
    longer side (a row across a line that runs more down than across, a
    column across one that runs more across). A scan counts the pixels at
    least half as unlike the page's paper as the stroke's core in that scan
    -- half covered or more, whatever the stroke's colour, so the selection
    colour is measured as black is. The result is the median of the scans
    the stroke crosses, refined to the mean of the scans within a pixel of
    it: a dash's gap, a scan through another line or through the frame a
    selected view shows do not count. (A slanted line measures wider than
    its pen, by the same factor every time.) The pen is not reachable from
    Python (a QGraphicsPathItem is not a QObject). Measured with the page
    zoomed in ZOOM times, for pixels enough to tell a pen from another, and
    the zoom put back after. The scan window is the line's own box, its
    pick band taken off (line_rect), and half a millimetre round it, as the
    band on the paper gave it before 602: the band is in screen pixels now,
    as wide at the page's fit as the zoom makes it, and the paper read
    beside a box that wide fell off a small viewport -- every pixel then
    "unlike" and a scan as long as its window (g1pro, 424 x 582)"""
    gv = page_view()
    rect = line_rect(gv, item).adjusted(-5.0, -5.0, 5.0, 5.0)
    was = gv.transform()
    gv.scale(ZOOM, ZOOM)
    gv.centerOn(rect.center())
    pump(1.0)
    port = gv.viewport()
    port.repaint()
    pump(0.3)
    img = port.grab().toImage()
    tl = gv.mapFromScene(rect.topLeft())
    br = gv.mapFromScene(rect.bottomRight())
    gv.setTransform(was)
    pump(0.3)
    ratio = img.devicePixelRatio()
    x0, x1 = int(min(tl.x(), br.x()) * ratio), int(max(tl.x(), br.x()) * ratio)
    y0, y1 = int(min(tl.y(), br.y()) * ratio), int(max(tl.y(), br.y()) * ratio)
    paper = QtGui.QColor(img.pixel(max(0, x0 - 9), max(0, y0 - 9)))

    def unlike(x, y):
        if x < 0 or y < 0 or x >= img.width() or y >= img.height():
            return 0
        c = QtGui.QColor(img.pixel(x, y))
        return (abs(c.red() - paper.red()) + abs(c.green() - paper.green())
                + abs(c.blue() - paper.blue()))

    if y1 - y0 >= x1 - x0:
        third = (y1 - y0) // 3
        scans = [[unlike(x, y) for x in range(x0 - 3, x1 + 4)]
                 for y in range(y0 + third, y1 - third + 1)]
    else:
        third = (x1 - x0) // 3
        scans = [[unlike(x, y) for y in range(y0 - 3, y1 + 4)]
                 for x in range(x0 + third, x1 - third + 1)]
    runs = []
    for scan in scans:
        core = max(scan) if scan else 0
        if core < 60:
            continue  # a dash's gap
        runs.append(sum(1 for d in scan if 2 * d >= core))
    if not runs:
        return 0.0
    median = sorted(runs)[len(runs) // 2]
    near = [r for r in runs if abs(r - median) <= 1]
    return round(sum(near) / len(near), 2)


def double_click(gv, item):
    """a double click on the line itself, clear of any other: a fifth of the
    way along the diagonal (its middle is where it crosses the centre line),
    and near the end of a vertical one, past the box it runs through. On the
    line, not on its pick shape's outline: that is the edge of the pick band,
    in screen pixels (602), where a press may as well miss"""
    r = line_rect(gv, item)
    if r.width() < 15:
        point = QtCore.QPointF(r.center().x(), r.top() + min(10.0, 0.02 * r.height()))
    else:
        # the diagonal runs one of the two ways across its rect: the one whose
        # point is on the item
        point = None
        for a, b in ((r.topLeft(), r.bottomRight()), (r.bottomLeft(), r.topRight())):
            p = a + (b - a) * 0.2
            if item.contains(item.mapFromScene(p)):
                point = p
                break
        if point is None:
            point = r.topLeft() + (r.bottomRight() - r.topLeft()) * 0.2
    QtTest.QTest.mouseDClick(gv.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                             gv.mapFromScene(point))
    pump(1.0)


def decor_panel():
    """the line-decor panel open: its Visible combo, or -- the panel as its
    list of lines (594) -- that list"""
    for cls, name in ((QtWidgets.QComboBox, "cb_Visible"), (QtWidgets.QTreeWidget, "tw_Lines")):
        for w in FreeCADGui.getMainWindow().findChildren(cls, name):
            if w.isVisible():
                return w
    return None


def hide_in_panel(panel, name):
    """the line set invisible in the panel, as a hand does: the combo's
    False, or a click on the eye of its row in the list (594). What was
    done, for the log"""
    if isinstance(panel, QtWidgets.QComboBox):
        panel.setCurrentIndex(panel.findText("False"))
        return "the dialog's Visible %r (items %s)" % (
            panel.currentText(), [panel.itemText(i) for i in range(panel.count())])
    found = [panel.topLevelItem(i) for i in range(panel.topLevelItemCount())
             if panel.topLevelItem(i).text(1) == name]
    if not found:
        return "no row %s in the list" % name
    it = found[0]
    panel.scrollToItem(it)
    pump(0.1)
    pos = QtCore.QPointF(panel.header().sectionViewportPosition(0) + panel.columnWidth(0) // 2,
                         panel.visualItemRect(it).center().y())
    port = panel.viewport()
    for kind, button, buttons in ((QtCore.QEvent.MouseButtonPress, QtCore.Qt.LeftButton,
                                   QtCore.Qt.LeftButton),
                                  (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.LeftButton,
                                   QtCore.Qt.NoButton)):
        ev = QtGui.QMouseEvent(kind, pos, QtCore.QPointF(port.mapToGlobal(pos.toPoint())),
                               button, buttons, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(port, ev)
    pump(0.4)
    return "the eye of row %s clicked: shown %s" % (
        name, it.data(0, QtCore.Qt.UserRole + 2))


def accept_panel():
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        ok = box.button(QtWidgets.QDialogButtonBox.Ok)
        if ok is not None and ok.isVisible():
            ok.click()
            pump(1.5)
            return True
    return False


def index_of(view, finder):
    for i in range(400):
        try:
            if finder("Edge%d" % i) is not None:
                return "Edge%d" % i
        except Exception:
            pass
    return None


def make_scratch():
    doc = FreeCAD.newDocument("Same371")
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    settle(doc)
    return doc


def make(path):
    doc = FreeCAD.newDocument("Format371")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 30, 20
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = V(0, 0, 1)
    view.X, view.Y = 120, 120
    doc.recompute()
    settle(doc)
    # each made a second after the other: their tags are seeded by the
    # second (the collision row is its own, below)
    tag = view.makeCosmeticLine(V(-15, -10, 0), V(15, 10, 0))
    ce = view.getCosmeticEdge(tag)
    fmt = dict(ce.Format)
    fmt["weight"] = WEIGHT
    ce.Format = fmt
    pump(1.2)
    cl_tag = view.makeCenterLine(["Face0"], 0)
    pump(1.2)
    # a short one, saved hidden: it stays off the page on every route
    hidden = view.makeCosmeticLine(V(-18, -13, 0), V(-12, -8, 0))
    hf = view.getCosmeticEdge(hidden)
    fmt = dict(hf.Format)
    fmt["visible"] = False
    hf.Format = fmt
    # a cosmetic vertex: saved and opened again on every route, it is there,
    # where it was made
    STATE["vertex"] = (view.makeCosmeticVertex(V(10, -8, 0)), None)
    doc.recompute()
    settle(doc)
    STATE["vertex"] = (STATE["vertex"][0], view.getCosmeticVertex(STATE["vertex"][0]).Point)
    STATE["tags"] = (tag, cl_tag, hidden)
    note("INFO tags: %s" % (STATE["tags"],))
    # deflate, which zipfile reads, for the older files made from it
    doc.BlobCompression = "Deflate"
    doc.saveAs(path)
    return doc


def look(doc, route):
    """the route's claims, on the document as it is"""
    view = doc.getObject("View")
    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
    pump(2.0)
    # on a loaded computer 2 s were once too short
    end = time.monotonic() + 20
    while page_view() is None and time.monotonic() < end:
        pump(0.2)
    gv = page_view()
    if not check(route + ": the page is open", gv is not None):
        return
    ce_name = index_of(view, view.getCosmeticEdgeBySelection)
    cl_name = index_of(view, view.getCenterLineBySelection)
    check(route + ": the cosmetic edge is found by selection", ce_name is not None, ce_name)
    check(route + ": the edge saved hidden stays hidden", len(diagonals(gv)) == 1,
          [r for _, r in diagonals(gv)])
    check(route + ": the centre line is found by selection", cl_name is not None, cl_name)
    cv_tag, cv_point = STATE["vertex"]
    cvs = list(view.CosmeticVertexes)
    check(route + ": the cosmetic vertex is still there, where it was made",
          len(cvs) == 1 and cvs[0].Point.isEqual(cv_point, 1e-6),
          [(c.Tag, c.Point) for c in cvs])
    if not route.startswith("an older file"):
        # an older file's vertex has the uuid its record saved for its id
        check(route + ": the cosmetic vertex keeps its id", [c.Tag for c in cvs] == [cv_tag],
              [c.Tag for c in cvs])
    cv_name = None
    for i in range(400):
        try:
            if view.getCosmeticVertexBySelection("Vertex%d" % i) is not None:
                cv_name = "Vertex%d" % i
                break
        except Exception:
            pass
    check(route + ": the cosmetic vertex is found by selection", cv_name is not None, cv_name)
    for what, find in (("the cosmetic edge", diagonal), ("the centre line", centre)):
        item = find(gv)
        if not check(route + ": " + what + " is on the page", item is not None):
            continue
        for layer in LAYERS:
            use_layer(layer)
            item = find(page_view())
            if item is None:
                check(route + ": " + what + " is on the page, " + layer, False)
                continue
            before = width(item)
            FreeCADGui.Selection.clearSelection()
            item.setSelected(True)
            pump(0.5)
            selected = width(item)
            item.setSelected(False)
            FreeCADGui.Selection.clearSelection()
            pump(0.3)
            note("INFO %s: %s width %.2f, selected %.2f, %s" % (route, what, before, selected,
                                                                layer))
            if what == "the cosmetic edge":
                made = STATE.get("made", {}).get(layer) or before
                check(route + ": " + what + " is drawn at its own width, as made, " + layer,
                      before > 0 and abs(before - made) <= SAME_WIDTH, (before, made))
            check(route + ": " + what + " is as wide selected as not, " + layer,
                  before > 0 and abs(before - selected) <= SAME_WIDTH, (before, selected))
        use_layer(LAYERS[0])
        gv = page_view()
        item = find(gv)
        double_click(gv, item)
        panel = decor_panel()
        if not check(route + ": " + what + ": the line-decor dialog opens", panel is not None):
            FreeCADGui.Control.closeDialog()
            pump(0.5)
            continue
        name = ce_name if what == "the cosmetic edge" else cl_name
        note("INFO %s: %s: %s" % (route, what, hide_in_panel(panel, name)))
        accepted = accept_panel()
        rec = None
        try:
            if name:
                rec = (view.getCosmeticEdgeBySelection(name) if what == "the cosmetic edge"
                       else view.getCenterLineBySelection(name))
        except Exception:
            rec = None
        note("INFO %s: %s: OK pressed %s, dialog open after %s, record's format %s" % (
            route, what, accepted, decor_panel() is not None,
            dict(rec.Format) if rec is not None else None))
        doc.recompute()
        settle(doc)
        again = find(page_view())
        check(route + ": " + what + ": set invisible, it is hidden on the page",
              again is None or not again.isVisible(),
              None if again is None else again.isVisible())


STATE = {}

#: what draws the page: Qt's items, or the page renderer's layer -- read back
#: into a raster viewport (its compositor off), as a widget grab reads it; a
#: composited, GL viewport grabs as nothing
LAYERS = ("drawn by Qt", "drawn by the page renderer")
HAD = {}


def use_layer(layer):
    if not HAD:
        HAD["vg"] = (TDGEN.GetBool("PageRendererVg", False), "PageRendererVg" in TDGEN.GetBools())
        HAD["comp"] = (TDGEN.GetBool("PageRendererVgComposite", True),
                       "PageRendererVgComposite" in TDGEN.GetBools())
    TDGEN.SetBool("PageRendererVgComposite", False)
    TDGEN.SetBool("PageRendererVg", layer == LAYERS[1])
    pump(2.0)


def put_back_layers():
    for key, name in (("vg", "PageRendererVg"), ("comp", "PageRendererVgComposite")):
        if key in HAD:
            value, there = HAD[key]
            if there:
                TDGEN.SetBool(name, value)
            else:
                TDGEN.RemBool(name)


OLD_EDGE = "6a1f0c2e-1111-4a5b-9c3d-0e1f2a3b4c5d"
OLD_HIDDEN = "6a1f0c2e-3333-4a5b-9c3d-0e1f2a3b4c5d"
OLD_STALE = "6a1f0c2e-9999-4a5b-9c3d-0e1f2a3b4c5d"


def older(path, out, stale):
    """The file as a build before 371 wrote it: no <Tag> in a cosmetic edge
    or a centre line, each record's geometry and the stored projection
    naming it by a random tag -- the edge and the centre line by the SAME
    one, as two classes first used in the same second gave them. `stale`:
    the stored projection names tags no record has, as one made in a later
    session did (each open gave the records new tags)."""
    import re
    import shutil
    import zipfile as zf

    with zf.ZipFile(path) as z:
        items_ = [(i, z.read(i.filename)) for i in z.infolist()]
    files = {i.filename: d for i, d in items_}
    text = files["Document.xml"].decode("utf-8")
    edge, line, hidden = STATE["tags"]
    text = re.sub(r'\n\s*<Tag value="[0-9]+"/>', "", text)
    # a cosmetic vertex's id after its uuids: an older build wrote none
    text = re.sub(r'\n\s*<CosmeticId value="[^"]*"/>', "", text)
    cut = text.find('name="ProjectedGeometry"')
    head, tail = text[:cut], text[cut:]
    names = {edge: OLD_EDGE, line: OLD_EDGE, hidden: OLD_HIDDEN}
    for new, old in names.items():
        head = head.replace('CosmeticTag value="%s"' % new, 'CosmeticTag value="%s"' % old)
        tail = tail.replace('CosmeticTag value="%s"' % new, 'CosmeticTag value="%s"' % (
            OLD_STALE if stale else old))
    files["Document.xml"] = (head + tail).encode("utf-8")
    with zf.ZipFile(out, "w", zf.ZIP_DEFLATED) as z:
        for i, _ in items_:
            z.writestr(i, files[i.filename])




def run():
    try:
        TDGEN.SetBool("StoreProjectedGeometry", True)
        # made in the same second: a cosmetic edge and a centre line of one view
        scratch = make_scratch()
        view = scratch.getObject("View")
        a = view.makeCosmeticLine(V(-15, -10, 0), V(15, 10, 0))
        b = view.makeCenterLine(["Face0"], 0)
        check("made in the same second, a cosmetic edge and a centre line have ids of their own",
              a != b, (a, b))
        FreeCAD.closeDocument(scratch.Name)
        pump(0.5)
        path = os.path.join(OUT, "format371.FCStd")
        doc = make(path)
        # the control, as made; its own width, to judge the others by
        FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
        pump(2.0)
        gv = page_view()
        STATE["made"] = {}
        for layer in LAYERS:
            use_layer(layer)
            item = diagonal(page_view())
            STATE["made"][layer] = width(item) if item else None
        use_layer(LAYERS[0])
        gv = page_view()
        note("INFO as made: the cosmetic edge's width %s" % (STATE["made"],))
        cl = centre(gv) if gv else None
        STATE["cl_x"] = cl.sceneBoundingRect().center().x() if cl else None
        note("INFO as made: the centre line at x %s, %s long" % (
            STATE["cl_x"], cl.sceneBoundingRect().height() if cl else None))
        look(doc, "as made")
        FreeCAD.closeDocument(doc.Name)
        pump(1.0)

        # saved and opened again: the stored projection reused
        doc = FreeCAD.openDocument(path)
        settle(doc)
        look(doc, "opened again")
        FreeCAD.closeDocument(doc.Name)
        pump(1.0)

        # older files: the stored projection put back over records that had
        # no ids saved -- one whose tags the records share, and one whose
        # projection names tags no record has (the first open makes the
        # view's cosmetics again from the records)
        for name, stale in (("an older file", False),
                            ("an older file, its projection a later session's", True)):
            out = os.path.join(OUT, "older-%d.FCStd" % stale)
            older(path, out, stale)
            doc = FreeCAD.openDocument(out)
            settle(doc)
            view = doc.getObject("View")
            ids = ([e.Tag for e in view.CosmeticEdges] if hasattr(view, "CosmeticEdges") else [])
            note("INFO %s: the edges' ids after the open %s" % (name, ids))
            look(doc, name)
            FreeCAD.closeDocument(doc.Name)
            pump(1.0)

        # an undo and a redo of a change of the view's scale
        doc = FreeCAD.openDocument(path)
        settle(doc)
        view = doc.getObject("View")
        # a change that projects again: the undo puts the stored projection
        # back (onUndoRedoFinished), and so does the redo
        doc.openTransaction("Scale View")
        view.Scale = 1.5
        doc.commitTransaction()
        doc.recompute()
        settle(doc)
        doc.undo()
        settle(doc)
        doc.redo()
        settle(doc)
        look(doc, "undone and redone")
        FreeCAD.closeDocument(doc.Name)
        pump(1.0)

        # a worker's recompute put in
        WORKERS.SetBool("RecomputeCommand", True)
        doc = FreeCAD.openDocument(path)
        settle(doc)
        box = doc.getObject("Box")
        box.Height = 25
        pool = FreeCAD.workerPool(doc)
        # the GUI's recompute, which goes to a worker (the console's does not)
        FreeCADGui.runCommand("Std_Refresh")
        pump(0.5)
        end = time.time() + 120
        while (pool.recomputing() or making(doc)) and time.time() < end:
            pump(0.1)
        settle(doc)
        info = pool.recomputeInfo()
        check("by a worker: made there and put in", info.get("Applied", 0) >= 1,
              {k: info.get(k) for k in ("Applied", "Cancelled", "Failed", "Reason")})
        look(doc, "by a worker")
        FreeCAD.closeDocument(doc.Name)
        pump(1.0)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemBool("RecomputeCommand")
        TDGEN.RemBool("StoreProjectedGeometry")
        put_back_layers()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
