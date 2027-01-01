"""A double-click on a page item opens its edit panel; hover names what the
double-click edits (register 608, the audit table's rows).

One script run as one row per changed line of the table (GT_608_ROW). The
page: a part with a hole (a Cut) in a view, a section of it, a complex
section, a detail, a projection group, a balloon, a leader with a weld
symbol, a hatch and a geometric hatch, a cosmetic line and circle and a
centre line. Every item is reached at a point where it is the item on top
(the probe's lesson: overlapping items take the click), the views spread
apart. The mouse is sent to the page's viewport: hover is a move,
click a press and release, double-click press, release, double-click,
release.
  02  a projection group's view: its group's panel (TaskProjGroup)
  03  a section view's frame label and a face: TaskSectionView
  04  a complex section's frame label: TaskComplexSection
  05  a detail view's frame label: TaskDetail
  07  the section line: hover names the Section; double-click its panel
  08  its arrows, the flip's (658; 608 ruled under it): hovered, the Section
      is named (685) and its hint says the flip; a click flips the section,
      one step; a double-click flips it once and opens no panel
  09  its letters: hover lights the line and names the Section; panel
  10  a complex section's change marks: hover names it; its panel
  11  the detail highlight's shape: hover names the Detail; TaskDetail
  12  its letter: hover lights the shape and names the Detail; TaskDetail
  14  a balloon's leader line: TaskBalloon
  15  a leader's line: TaskLeaderLine
  16  a weld symbol's tile: TaskWeldingSymbol
  24  a hatched face: TaskHatch; a geometric hatch's face: TaskGeomHatch
  27  a template's editable field: hover lights its area; a click still
      opens its dialog
  b   a geometry edge double-clicked with the detail's panel open: that
      panel is closed (kept) and the line's panel opens, found by its class
      TaskLineDecor (its title names the view since 594)
Rows 21 and 22 of the table were dropped (notes, 12-18): a cosmetic line or
circle and a centre line keep opening the line's panel on a double-click,
as the user hides one (371).
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ROW = os.environ.get("GT_608_ROW", "")
V = FreeCAD.Vector
UT = 65536
VIEW, PART, SECTION_VIEW = UT + 101, UT + 102, UT + 108
EDGE, FACE, ARROW, TEXT, LABEL = UT + 103, UT + 104, UT + 109, UT + 130, UT + 135
SECTION_LINE, HIGHLIGHT, BALLOON, DIMLINES = UT + 172, UT + 176, UT + 140, UT + 175
LEADER, TILE, FIELD = UT + 232, UT + 325, UT + 160
COLORS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Colors")
# The page drawn by Qt for the run (restored after), as the rows that read it by a widget
# grab pin it: lit() and lit_near() read the viewport, which with PageRendererVg on and its
# composite on a GL viewport holds no page layer (register 731: rows 09 and 12 found no
# magenta in 3 of 4 runs with the renderer on)
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
PRE = (255, 0, 255)
STATE = {"modal": []}


def note(msg):
    msg = str(msg).encode("ascii", "backslashreplace").decode("ascii")
    with open(RESULT, "a") as f:
        f.write(msg + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = QtCore.QTime.currentTime().addMSecs(int(seconds * 1000))
    while QtCore.QTime.currentTime() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)


def mw():
    return FreeCADGui.getMainWindow()


def gv():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible():
            return w
    return None


def watch():
    """a modal box: noted and closed"""
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        STATE["modal"].append("%s %r" % (w.metaObject().className(), w.windowTitle()))
        if hasattr(w, "reject"):
            w.reject()
        else:
            w.close()
    QtCore.QTimer.singleShot(150, watch)


def panel():
    """the TechDraw task panels open, by class"""
    if not FreeCADGui.Control.activeDialog():
        return []
    names = []
    for t in mw().findChildren(QtWidgets.QWidget):
        if t.metaObject().className() != "Gui::TaskView::TaskView":
            continue
        for c in t.findChildren(QtWidgets.QWidget):
            n = c.metaObject().className()
            if c.isVisible() and n.startswith("TechDrawGui::Task") and n not in names:
                names.append(n)
    return names or ["(a dialog)"]


def close_panel():
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
        settle(0.4)
    try:
        FreeCADGui.ActiveDocument.resetEdit()
    except Exception:
        pass
    settle(0.3)


# -- items, found by type and ancestry (no parentItem()/childItems() walks)

def items(kind):
    return [it for it in gv().scene().items() if it.type() == kind and it.isVisible()]


def under(owner, kind):
    return [it for it in items(kind) if owner.isAncestorOf(it)]


def own_edges(view_item):
    """a view's own edges: not those of a section line or a detail
    highlight it holds"""
    decos = items(SECTION_LINE) + items(HIGHLIGHT)
    return [e for e in under(view_item, EDGE)
            if not any(d.isAncestorOf(e) for d in decos)]


def line_edges(line):
    """a section line's own edges: not its arrows' stems, edges of their
    own since 658 -- a stem is its arrow's, which a double-click flips (row
    08), and an arrow's parts say so"""
    return [e for e in under(line, EDGE) if "flip" not in e.toolTip()]


def owns(it, top):
    return top is not None and (top is it or it.isAncestorOf(top))


def point_on(it):
    """a scene point where \\a it, or a part of it, is the item on top"""
    cands = []
    if hasattr(it, "path"):
        try:
            path = it.path()
            if not path.isEmpty():
                cands += [it.mapToScene(path.pointAtPercent(f / 20.0)) for f in range(1, 20)]
        except Exception:
            pass
    r = it.sceneBoundingRect()
    cands += [QtCore.QPointF(r.left() + r.width() * i / 6.0, r.top() + r.height() * j / 6.0)
              for i in range(1, 6) for j in range(1, 6)]
    for pt in cands:
        if owns(it, gv().itemAt(gv().mapFromScene(pt))):
            return pt
    return None


L, N = QtCore.Qt.LeftButton, QtCore.Qt.NoButton


def mouse(kind, pt, button, buttons):
    vp = gv().viewport()
    p = gv().mapFromScene(pt)
    QtWidgets.QApplication.sendEvent(
        vp, QtGui.QMouseEvent(kind, QtCore.QPointF(p), QtCore.QPointF(vp.mapToGlobal(p)),
                              button, buttons, QtCore.Qt.NoModifier))


def hover(pt):
    """the mouse moved onto \a pt, as a hand does it: a pixel short, then
    there (a template field heard the move onto it only at the second)"""
    near = gv().mapToScene(gv().mapFromScene(pt) + QtCore.QPoint(1, 0))
    mouse(QtCore.QEvent.MouseMove, near, N, N)
    settle(0.1)
    mouse(QtCore.QEvent.MouseMove, pt, N, N)
    settle(0.3)


def away():
    hover(gv().mapToScene(QtCore.QPoint(3, 3)))


def click(pt):
    hover(pt)
    mouse(QtCore.QEvent.MouseButtonPress, pt, L, L)
    mouse(QtCore.QEvent.MouseButtonRelease, pt, L, N)
    settle(0.3)


def double_click(pt):
    hover(pt)
    mouse(QtCore.QEvent.MouseButtonPress, pt, L, L)
    mouse(QtCore.QEvent.MouseButtonRelease, pt, L, N)
    mouse(QtCore.QEvent.MouseButtonDblClick, pt, L, L)
    mouse(QtCore.QEvent.MouseButtonRelease, pt, L, N)
    settle(1.0)


def preselected():
    try:
        pre = FreeCADGui.Selection.getPreselection()
        return pre.ObjectName if pre and pre.ObjectName else None
    except Exception as e:
        return "err:%s" % e


def selected():
    return [x.ObjectName for x in FreeCADGui.Selection.getSelectionEx("", 0)]


def lit_near(pt, radius=6):
    """whether the page draws the preselection colour within \a radius
    pixels of \a pt: the viewport widget grabbed (a widget grab, not the
    screen)"""
    view = gv()
    view.viewport().repaint()
    vpt = view.mapFromScene(pt)
    img = view.viewport().grab(QtCore.QRect(vpt.x() - radius, vpt.y() - radius,
                                            2 * radius, 2 * radius)).toImage()
    for y in range(img.height()):
        for x in range(img.width()):
            c = QtGui.QColor(img.pixel(x, y))
            # the preselection's magenta, anti-aliased on white or not
            if c.red() >= 230 and c.blue() >= 230 and c.green() <= 200:
                return True
    return False


def lit(item):
    """whether \a item is drawn in the preselection colour where the view
    shows it: the viewport widget grabbed (a widget grab, not the screen).
    The view is not moved -- Qt replays the last mouse event when it is,
    and what was hovered would be no more. None where it is out of view."""
    view = gv()
    view.viewport().repaint()
    settle(0.2)
    box = view.mapFromScene(item.sceneBoundingRect()).boundingRect().intersected(
        view.viewport().rect())
    if box.isEmpty():
        return None
    img = view.viewport().grab(box).toImage()
    for y in range(img.height()):
        for x in range(img.width()):
            col = QtGui.QColor(img.pixel(x, y))
            # the preselection's magenta, pure or anti-aliased on white --
            # not the template's dark purple editable texts
            if col.red() >= 230 and col.blue() >= 230 and col.green() <= 200:
                return True
    return False


def opens(name, pt, want):
    close_panel()
    STATE["modal"] = []
    double_click(pt)
    # a heavy panel (a complex section's) can take a moment to show
    got = panel()
    for _ in range(10):
        if want in got:
            break
        settle(0.3)
        got = panel()
    check("%s: a double-click opens %s" % (name, want), want in got, (got, STATE["modal"]))
    close_panel()


def zoom_to(it, margin=3.0):
    """the view on \a it, a few times its size round it: a user aims at an
    item at a zoom where it is bigger than the pick band of what is near"""
    r = it.sceneBoundingRect()
    side = max(r.width(), r.height(), 40.0) * margin
    c = r.center()
    gv().fitInView(QtCore.QRectF(c.x() - side / 2, c.y() - side / 2, side, side),
                   QtCore.Qt.KeepAspectRatio)
    settle(0.3)
    # the page sizes its pick bands at the next mouse event
    mouse(QtCore.QEvent.MouseMove, gv().mapToScene(QtCore.QPoint(2, 2)), N, N)
    settle(0.3)


def view_of(it):
    """the smallest view item holding \a it"""
    views = [v for v in gv().scene().items()
             if v.type() in (VIEW, PART, SECTION_VIEW) and v.isAncestorOf(it)]
    return min(views, key=lambda v: v.sceneBoundingRect().width() * v.sceneBoundingRect().height(),
               default=None)


def label_point(name, lab):
    """a point on a view's frame label where that view is on top: its
    label, or its frame's border drawn round the label"""
    if lab is None:
        return None
    zoom_to(lab)
    view = view_of(lab)
    r = lab.sceneBoundingRect()
    for i in range(1, 6):
        for j in range(1, 6):
            pt = QtCore.QPointF(r.left() + r.width() * i / 6.0, r.top() + r.height() * j / 6.0)
            top = gv().itemAt(gv().mapFromScene(pt))
            if top is not None and (owns(lab, top) or (view is not None and owns(view, top)
                                                       and view_of(top) is view)):
                return pt
    check("%s: a point where its view is on top" % name, False)
    return None


def first_point(name, cands, zoom=True):
    for it in cands:
        if zoom:
            zoom_to(it)
        pt = point_on(it)
        if pt is not None:
            return pt
    check("%s: a point where it is the item on top" % name, False, len(cands))
    return None


def picked_edge():
    """(where, its name) of a scene point at which the page itself picks the
    upper edge of View, told by what the hover preselects there; the name None
    where no point does. The item on top is not it: near the line the view's
    frame may win over the edge, and the press then goes to the view"""
    v = STATE["doc"].getObject("View")
    place = QtCore.QPointF(float(v.X) * 10, -float(v.Y) * 10)
    view = min(items(PART), key=lambda p: (p.scenePos() - place).manhattanLength())
    edge = min(own_edges(view), key=lambda e: (
        round(e.sceneBoundingRect().center().y()), -e.sceneBoundingRect().width()))
    zoom_to(edge)
    r = edge.sceneBoundingRect()
    heard = []
    for down in (0.5, 0.4, 0.6, 0.25, 0.75):
        for along in (0.3, 0.5, 0.7):
            pt = QtCore.QPointF(r.left() + r.width() * along, r.top() + r.height() * down)
            hover(pt)
            pre = FreeCADGui.Selection.getPreselection()
            says = (pre.ObjectName, tuple(pre.SubElementNames)) if pre else None
            heard.append(says)
            if says and says[0] == "View" and says[1] and says[1][0].startswith("Edge"):
                return pt, says[1][0]
    return heard, None


# -- the document

def make():
    import TechDrawGui  # noqa: F401
    # magenta, opaque (the low byte is the alpha): what lighting is told by
    COLORS.SetUnsigned("PreSelectColor", 0xFF00FFFF)
    # before the page is made: its view is drawn by Qt then
    GEN.SetBool("PageRendererVg", False)
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    doc = FreeCAD.newDocument("D")
    STATE["doc"] = doc
    b = doc.addObject("Part::Box", "Box")
    b.Length, b.Width, b.Height = 60, 40, 20
    c = doc.addObject("Part::Cylinder", "Cyl")
    c.Radius, c.Height = 8, 40
    c.Placement.Base = V(30, 20, -10)
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base, cut.Tool = b, c
    FreeCADGui.runCommand("TechDraw_PageDefault")
    settle(2)
    page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
    page.ViewObject.ShowFrames = True
    v = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [cut]
    v.Direction = V(0, 0, 1)
    v.X, v.Y = 70, 150
    s = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(s)
    s.BaseView = v
    s.Source = [cut]
    s.SectionNormal = V(0, 1, 0)
    s.Direction = V(0, 1, 0)
    s.SectionOrigin = V(30, 20, 10)
    s.SectionSymbol = "A"
    s.X, s.Y = 70, 60
    d = doc.addObject("TechDraw::DrawViewDetail", "Detail")
    page.addView(d)
    d.BaseView = v
    d.Source = [cut]
    d.AnchorPoint = V(-15, -10, 0)
    d.Radius = 8
    d.Reference = "B"
    d.X, d.Y = 150, 105
    if ROW in ("04", "10"):
        # a complex section on a second view of its own, its profile a bent
        # line across the part
        v2 = doc.addObject("TechDraw::DrawViewPart", "View2")
        page.addView(v2)
        v2.Source = [cut]
        v2.Direction = V(0, 0, 1)
        v2.X, v2.Y = 200, 150
        prof = doc.addObject("Part::Feature", "Profile")
        prof.Shape = Part.makePolygon([V(-5, 10, 30), V(30, 10, 30), V(30, 30, 30),
                                       V(65, 30, 30)])
        cs = doc.addObject("TechDraw::DrawComplexSection", "Complex")
        page.addView(cs)
        cs.BaseView = v2
        cs.Source = [cut]
        cs.CuttingToolWireObject = prof
        cs.Direction = V(0, -1, 0)
        cs.SectionNormal = V(0, -1, 0)
        cs.SectionOrigin = V(30, 20, 10)
        cs.SectionSymbol = "C"
        cs.ProjectionStrategy = "Offset"
        cs.X, cs.Y = 300, 150
    if ROW == "02":
        grp = doc.addObject("TechDraw::DrawProjGroup", "Group")
        page.addView(grp)
        grp.Source = [cut]
        grp.addProjection("Front")
        grp.addProjection("Top")
        grp.X, grp.Y = 245, 135
    if ROW in ("14",):
        bal = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
        bal.SourceView = v
        bal.OriginX, bal.OriginY = 10, 10
        page.addView(bal)
        bal.X, bal.Y = 140, 185
    if ROW in ("15", "16"):
        ld = doc.addObject("TechDraw::DrawLeaderLine", "Leader")
        page.addView(ld)
        ld.LeaderParent = v
        ld.WayPoints = [V(0, 0, 0), V(30, 20, 0)]
        ld.X, ld.Y = -45, -40
        if ROW == "16":
            ws = doc.addObject("TechDraw::DrawWeldSymbol", "Weld")
            page.addView(ws)
            ws.Leader = ld
            tile = doc.addObject("TechDraw::DrawTileWeld", "Tile")
            tile.TileParent = ws
            tile.LeftText = "5"
    if ROW == "24":
        # a hatch on the part view's face, a geometric hatch on a second view's
        h = doc.addObject("TechDraw::DrawHatch", "Hatch")
        # the plate and the hole's disc, both faces of the top view: either
        # can be the one under the double-click
        h.Source = (v, ["Face0", "Face1"])
        v3 = doc.addObject("TechDraw::DrawViewPart", "View3")
        page.addView(v3)
        v3.Source = [cut]
        v3.Direction = V(0, 0, 1)
        v3.X, v3.Y = 200, 150
        doc.recompute()
        gh = doc.addObject("TechDraw::DrawGeomHatch", "GeomHatch")
        gh.Source = (v3, ["Face0", "Face1"])
    doc.recompute()
    # the views' lines are made off the main thread: there by now
    page.ViewObject.doubleClicked()
    settle(3)
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(3)
    view = gv()
    view.resetTransform()
    view.fitInView(view.scene().itemsBoundingRect(), QtCore.Qt.KeepAspectRatio)
    settle(1)
    STATE.update(page=page, v=v, s=s, d=d)


def by_feature_line(name):
    """the section line drawn for the section called \\a name: its letters
    are the section's symbol"""
    sym = STATE["doc"].getObject(name).SectionSymbol
    for line in items(SECTION_LINE):
        texts = under(line, TEXT)
        if any(plain_text(t) == sym for t in texts):
            return line
    lines = items(SECTION_LINE)
    return lines[0] if len(lines) == 1 else None


def plain_text(item):
    """a text item's text: PySide wraps it as a plain QGraphicsItem; as its
    QGraphicsObject it is a QGraphicsTextItem at the same address"""
    obj = item.toGraphicsObject()
    if obj is None:
        return None
    if not isinstance(obj, QtWidgets.QGraphicsTextItem):
        import shiboken6
        obj = shiboken6.wrapInstance(shiboken6.getCppPointer(obj)[0],
                                     QtWidgets.QGraphicsTextItem)
    return obj.toPlainText()


def label_of(view_name):
    """the frame label of a view: the QGCustomLabel showing its Label (a
    section's is written "Section A - A" and the like: the label taken that
    begins with it)"""
    label = STATE["doc"].getObject(view_name).Label
    texts = [(it, plain_text(it) or "") for it in items(LABEL)]
    for it, t in texts:
        if t == label:
            return it
    for it, t in texts:
        if t.startswith(label):
            return it
    note("INFO labels on the page: %s" % [t for _it, t in texts])
    return None


def along(e, fractions=(0.2, 0.4, 0.5, 0.6, 0.8)):
    """points along a line item: its bounding rectangle's long middle line"""
    r = e.sceneBoundingRect()
    if r.width() >= r.height():
        return [QtCore.QPointF(r.left() + f * r.width(), r.center().y()) for f in fractions]
    return [QtCore.QPointF(r.center().x(), r.top() + f * r.height()) for f in fractions]


# -- the rows

def row02():
    grp = STATE["doc"].getObject("Group")
    front = [o for o in grp.Views if o.Type == "Front"][0]
    lab = label_of(front.Name)
    pt = label_point("02 the Front view\'s label", lab)
    if check("02 the group's Front view has its frame label on top", pt is not None):
        opens("02 a projection group's view", pt, "TechDrawGui::TaskProjGroup")


def row03():
    lab = label_of("Section")
    pt = label_point("03 the section view\'s label", lab)
    if check("03 the section view's label is on top somewhere", pt is not None):
        opens("03 the section view's label", pt, "TechDrawGui::TaskSectionView")
    view = [it for it in items(SECTION_VIEW)]
    faces = under(view[0], FACE) if view else []
    pt = first_point("03 a face of the section view", faces)
    if pt is not None:
        opens("03 a face of the section view", pt, "TechDrawGui::TaskSectionView")


def row04():
    lab = label_of("Complex")
    pt = label_point("04 the complex section\'s label", lab)
    if check("04 the complex section's label is on top somewhere", pt is not None):
        opens("04 the complex section's label", pt, "TechDrawGui::TaskComplexSection")


def row05():
    lab = label_of("Detail")
    pt = label_point("05 the detail view\'s label", lab)
    if check("05 the detail view's label is on top somewhere", pt is not None):
        opens("05 the detail view's label", pt, "TechDrawGui::TaskDetail")


def hover_names(name, pt, want):
    away()
    hover(pt)
    got = preselected()
    check("%s: hover names %s" % (name, want), got == want, got)
    return got


def row07():
    line = by_feature_line("Section")
    edges = line_edges(line) if line else []
    pt = first_point("07 the section line", edges)
    if pt is None:
        return
    hover_names("07 the section line", pt, "Section")
    opens("07 the section line", pt, "TechDrawGui::TaskSectionView")


def row08():
    # A section line's arrow is the flip's, not the line's (658, the ruled
    # merge of 608 under it): hovered, its hint says the flip; a click flips
    # the section; a double-click flips it once and opens no panel.
    # Editing is the line's double-click (row 07) and its menu.
    line = by_feature_line("Section")
    arrows = under(line, ARROW) if line else []
    pt = None
    for a in arrows:
        zoom_to(a, 8.0)
        pt = point_on(a)
        if pt is not None:
            break
    check("08 an arrow of the section line: a point where it is the item on top",
          pt is not None)
    if pt is None:
        return
    doc = STATE["doc"]
    section = doc.getObject("Section")
    away()
    # what is drawn under the pointer is named (685): the section, not the view
    hover_names("08 an arrow", pt, "Section")
    # the hint the arrow shows (658): the input hint's widget
    said = next((w.text() for w in mw().findChildren(QtWidgets.QLabel)
                 if w.metaObject().className() == "Gui::InputHintWidget" and w.isVisible()), "")
    check("08 an arrow hovered: the hint says the flip", "flip the section" in said, said)
    away()
    before = FreeCAD.Vector(section.SectionNormal)
    steps = len(doc.UndoNames)
    click(pt)
    settle(0.5)
    flipped = FreeCAD.Vector(section.SectionNormal)
    check("08 a click on an arrow flips the section, one step",
          (flipped + before).Length < 1e-6 and len(doc.UndoNames) == steps + 1,
          (tuple(before), tuple(flipped), doc.UndoNames[:2]))
    # back as it was, the arrow where it was aimed at: a flip turns it round
    doc.undo()
    settle(0.5)
    close_panel()
    STATE["modal"] = []
    double_click(pt)
    settle(0.5)
    got = panel()
    check("08 a double-click on an arrow flips the section once and opens no panel",
          (FreeCAD.Vector(section.SectionNormal) + before).Length < 1e-6
          and len(doc.UndoNames) == steps + 1 and not got,
          (tuple(section.SectionNormal), doc.UndoNames[:3], got))
    close_panel()


def row09():
    line = by_feature_line("Section")
    letters = under(line, TEXT) if line else []
    pt = first_point("09 a letter of the section line", letters)
    if pt is None:
        return
    hover_names("09 a letter", pt, "Section")
    gv().viewport().repaint()
    settle(0.3)
    seen = [lit(e) for e in under(line, EDGE)]
    check("09 a letter hovered: the line lit too", True in seen, seen)
    opens("09 a letter", pt, "TechDrawGui::TaskSectionView")


def row10():
    line = by_feature_line("Complex")
    marks = []
    if line:
        # the change marks: the line's edges that are short bends
        sizes = [(round(e.sceneBoundingRect().width()), round(e.sceneBoundingRect().height()))
                 for e in under(line, EDGE)]
        note("INFO the complex section line's edges: %s" % sizes)
        marks = [e for e in line_edges(line)
                 if e.sceneBoundingRect().width() < 150 and e.sceneBoundingRect().height() < 150]
        note("INFO change marks: %d of them" % len(marks))
    pt = first_point("10 a change mark of the complex section line", marks)
    if pt is None:
        return
    hover_names("10 a change mark", pt, "Complex")
    opens("10 a change mark", pt, "TechDrawGui::TaskComplexSection")


def row11():
    lights = items(HIGHLIGHT)
    shape = under(lights[0], EDGE) if lights else []
    pt = first_point("11 the detail highlight's shape", shape)
    if pt is None:
        return
    hover_names("11 the detail highlight", pt, "Detail")
    opens("11 the detail highlight", pt, "TechDrawGui::TaskDetail")


def row12():
    lights = items(HIGHLIGHT)
    letters = under(lights[0], TEXT) if lights else []
    pt = first_point("12 the detail highlight's letter", letters)
    if pt is None:
        return
    hover_names("12 the highlight's letter", pt, "Detail")
    gv().viewport().repaint()
    settle(0.3)
    shape_lit = []
    for e in under(lights[0], EDGE):
        r = e.sceneBoundingRect()
        for p in (QtCore.QPointF(r.center().x(), r.top()), QtCore.QPointF(r.center().x(), r.bottom()),
                  QtCore.QPointF(r.left(), r.center().y()), QtCore.QPointF(r.right(), r.center().y())):
            shape_lit.append(lit_near(p, 10))
    check("12 the letter hovered: the shape lit too", any(shape_lit), shape_lit)
    opens("12 the highlight's letter", pt, "TechDrawGui::TaskDetail")


def row14():
    balloons = items(BALLOON)
    lines = under(balloons[0], DIMLINES) if balloons else []
    pt = first_point("14 the balloon's leader line", lines)
    if pt is not None:
        opens("14 the balloon's leader line", pt, "TechDrawGui::TaskBalloon")


def row15():
    leaders = items(LEADER)
    parts = [it for it in gv().scene().items()
             if leaders and leaders[0].isAncestorOf(it) and it.isVisible()]
    pt = first_point("15 the leader's line", parts)
    if pt is not None:
        opens("15 the leader's line", pt, "TechDrawGui::TaskLeaderLine")


def row16():
    tiles = items(TILE)
    pt = first_point("16 the weld symbol's tile", tiles)
    if pt is not None:
        opens("16 the weld symbol's tile", pt, "TechDrawGui::TaskWeldingSymbol")


def view_item_of(view_obj):
    """the QGIViewPart drawing \a view_obj: the one centred nearest its X, Y"""
    best = None
    for it in items(PART):
        c = it.sceneBoundingRect().center()
        d = abs(c.x() - view_obj.X.Value * 10) + abs(-c.y() - view_obj.Y.Value * 10)
        if best is None or d < best[0]:
            best = (d, it)
    return best[1] if best else None


def row24():
    doc = STATE["doc"]
    for name, view_name, want in (("24 the view's hatched face", "View", "TechDrawGui::TaskHatch"),
                                  ("24 a geometric hatch's face", "View3",
                                   "TechDrawGui::TaskGeomHatch")):
        item = view_item_of(doc.getObject(view_name))
        faces = under(item, FACE) if item is not None else []
        pt = first_point(name, faces)
        if pt is not None:
            opens(name, pt, want)


def row27():
    fields = items(FIELD)
    if not check("27 the template has editable fields", bool(fields), len(fields)):
        return
    # a field's area is its rectangle child: the widest one
    rect_type = QtWidgets.QGraphicsRectItem().type()
    rects = [it for it in gv().scene().items()
             if it.type() == rect_type and any(f.isAncestorOf(it) for f in fields)]
    if not check("27 the fields' areas", bool(rects), len(rects)):
        return
    area = max(rects, key=lambda r: r.sceneBoundingRect().width())
    zoom_to(area, 2.0)
    pt = area.sceneBoundingRect().center()
    field = next((f for f in fields if f.isAncestorOf(area)), None)
    # the field's rectangle drawn in the preselection colour: its pen
    def lit_pen():
        rgb = area.pen().color().getRgb()
        return rgb[0] >= 230 and rgb[2] >= 230 and rgb[1] <= 60 and rgb[3] > 0
    away()
    check("27 off the field: its area not lit", not lit_pen(), area.pen().color().getRgb())
    hover(pt)
    top = gv().itemAt(gv().mapFromScene(pt))
    check("27 the field is what is under the mouse", field is not None and owns(field, top),
          top.type() - UT if top else None)
    check("27 the mouse over the field: its area lit", lit_pen(), area.pen().color().getRgb())
    STATE["modal"] = []
    click(pt)
    settle(0.6)
    check("27 a click still opens the field's dialog", bool(STATE["modal"]), STATE["modal"])


def rowb():
    # the detail's panel open, then a geometry edge of the part view
    FreeCADGui.ActiveDocument.setEdit(STATE["d"].Name)
    settle(1.0)
    before = panel()
    check("b the detail's panel is open", "TechDrawGui::TaskDetail" in before, before)
    pt, edge = picked_edge()
    if not check("b a point where the page picks the upper edge of View", edge is not None,
                 edge or pt):
        return
    double_click(pt)
    got = panel()
    check("b a double-click on an edge: the detail's panel closed, the line's opened",
          "TechDrawGui::TaskLineDecor" in got and "TechDrawGui::TaskDetail" not in got,
          (edge, got, STATE["modal"]))
    close_panel()


ROWS = {"02": row02, "03": row03, "04": row04, "05": row05, "07": row07, "08": row08,
        "09": row09, "10": row10, "11": row11, "12": row12, "14": row14, "15": row15,
        "16": row16, "24": row24, "27": row27, "b": rowb}


def run():
    try:
        watch()
        if not check("the row is one of the table's", ROW in ROWS, ROW):
            return
        make()
        ROWS[ROW]()
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            close_panel()
        except Exception:
            pass
        COLORS.RemUnsigned("PreSelectColor")
        GEN.SetBool("PageRendererVg", HAD)
        for dd in list(FreeCAD.listDocuments()):
            try:
                FreeCAD.closeDocument(dd)
            except Exception:
                pass
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(1000, run)
