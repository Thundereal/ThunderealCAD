# SPDX-License-Identifier: LGPL-2.1-or-later
"""Add Cosmetic Vertex is a point mode on the page, without a task panel.

Register 427, the user's design: the command opens no task panel and needs
no view selected. It turns a mode on -- a cross for the pointer, hints in
the status bar -- in which each left click adds a cosmetic vertex to the
view under it, snapped to what the page highlights there: a vertex or a
centre mark exactly, an edge at its point nearest the click; with Alt held,
or nothing highlighted, exactly at the click. Each point is one undo step.
The view under the pointer shows its vertex dots and centre marks (the
page's frames hidden) -- the same items, shown and hidden, never made or
freed (register 415); since register 469 that is the page's rule, the mode
on or not. The mode ends
on Esc, a right click (no context menu), the command again, or another
command that changes the document. Register 464, the user: a right or a
middle button ends it only as a click; pressed, dragged past Qt's drag
distance and let go, it pans, and the mode stays.

Claims, by real clicks and moves through the window, with the page's frames
off, with the page renderer off and then on:
  - the command, nothing selected: no message box; the hints say what a
    click does; the pointer is a cross;
  - a script or macro that runs the command (Gui.runCommand, as one that
    used the old task panel did) gets control back at once, with the mode
    on, no task panel and no modal window: nothing waits for the user;
  - the view under the pointer shows its dots, the other view not; the
    dots are the items made before (marked), none made or freed;
  - a click on a view's empty area adds a point there; on a highlighted
    vertex, exactly on it; on a circle's highlighted centre mark, exactly
    at the centre; on a highlighted circle, on the circle;
  - with Alt held over a highlighted vertex, exactly at the click instead;
  - three clicks in two views: three points in those views, three undo
    steps;
  - a click outside every view adds nothing, and the status bar says so;
  - the preselection's own status text does not wipe the hints;
  - Esc ends the mode: the hints go; the pointer moved out of the views,
    the dots hide (register 469: they show while it is in one); so do a
    right click (and no context menu opens) and the command pressed again;
  - a right and a middle press, dragged and let go: the mode stays, no
    context menu opens; a middle click without moving ends it;
  - another command that changes the document (a length dimension of a
    selected edge) ends it, and the dimension is made;
  - with the mode on, a vertex of the aimed view selected and the selection
    cleared: nothing crashes, the dots are the same items;
  - no message box at any point.
"""
import math
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
V = FreeCAD.Vector
UT = QtWidgets.QGraphicsItem.UserType
DOT = UT + 105  # QGIVertex, and QGICMark which is one
MARK_KEY = 0x427
counts = {"pass": 0, "fail": 0}
STATE = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def close_boxes():
    """a message box shown is noted and closed, so the run goes on: a modal
    one would otherwise hold it (the watchdog calls this every 300 ms)"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            STATE.setdefault("boxes", []).append(w.text())
            w.reject()


def boxes():
    """the message boxes shown since the last call"""
    close_boxes()
    found = STATE.get("boxes", [])
    STATE["boxes"] = []
    return found


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.scene() is not None and v.isVisible() and "QGVPage" in v.metaObject().className():
            return v
    return None


def view_item(view):
    want = QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)
    for it in page_view().scene().items():
        d = it.scenePos() - want
        if it.type() == UT + 102 and abs(d.x()) + abs(d.y()) < 1.0:  # QGIViewPart
            return it
    return None


def dots(view):
    it = view_item(view)
    return [c for c in it.childItems() if c.type() == DOT] if it is not None else []


def shown(view):
    return sum(1 for d in dots(view) if d.isVisible())


def hint_label():
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() in ("hintLabel", "SB_HintLabel"):
            return w
    return None


def hint_text():
    lab = hint_label()
    return re.sub(r"<[^>]*>", " ", lab.text()) if lab is not None else ""


def win():
    return mw().windowHandle()


def snapped(scene_pt):
    """the page point a click at scene_pt really lands on: the pointer is on
    whole pixels of the viewport"""
    gv = page_view()
    return gv.mapToScene(gv.mapFromScene(scene_pt))


def mark_aim(view, centre_scene):
    """A page point to aim at the view's centre mark (its dot at the view's
    origin): the corner of a viewport pixel whose square overlaps the mark's
    shape -- what the page hovers, as QGraphicsView::items(QPoint) takes a
    pixel's square -- preferring one whose corner, where the click lands, is
    off the shape: the mark highlighted from the pixel's square, the click
    still has to snap to it (dell's Linux run did not). The nearest such
    corner to the middle; and what was found, for the log. No item is kept
    past the call."""
    gv = page_view()
    mark = None
    for d in dots(view):
        if abs(d.pos().x()) < 1e-6 and abs(d.pos().y()) < 1e-6:
            mark = d
    per_px = 1.0 / gv.transform().m11()
    if mark is None:
        return centre_scene + QtCore.QPointF(1.0, 1.5), (
            "NOT FOUND among %d dots; %.3f scene units a pixel" % (len(dots(view)), per_px))
    rect = mark.sceneBoundingRect()
    shown = mark.isVisible()
    shape = mark.shape()
    mid = gv.mapFromScene(centre_scene)
    best = None
    for dy in range(-6, 7):
        for dx in range(-6, 7):
            px = mid + QtCore.QPoint(dx, dy)
            sp = gv.mapToScene(px)
            off = sp - centre_scene
            dist = math.hypot(off.x(), off.y())
            square = mark.mapFromScene(
                gv.mapToScene(QtCore.QRect(px, QtCore.QSize(1, 1)))).boundingRect()
            if dist < 0.5 or not shape.intersects(square):
                continue
            rank = (shape.contains(mark.mapFromScene(sp)), dist)
            if best is None or rank < best[0]:
                best = (rank, sp)
    mark = None
    found = "shown %s, scene rect (%.2f, %.2f) %.2f x %.2f, %.3f scene units a pixel, " % (
        shown, rect.x(), rect.y(), rect.width(), rect.height(), per_px)
    if best is None:
        return centre_scene + QtCore.QPointF(1.0, 1.5), found + "no pixel within 6 overlaps it"
    off = best[1] - centre_scene
    return best[1], found + "aimed (%.2f, %.2f) from its middle, the click's point %s the shape" % (
        off.x(), off.y(), "on" if best[0][0] else "off")


def vertex_aim(dot):
    """A page point to aim at a vertex dot off its centre: the corner of a
    viewport pixel -- where a click lands -- whose square overlaps the dot,
    so the page highlights it, preferring a corner on the dot itself, and
    of those the one farthest from the centre, at least 0.5 scene units
    from it. Not a fixed offset in scene units: at a page's zoom a pixel can
    be several scene units, and a click aimed under a pixel from the dot
    lands wherever its pixel is (stage 18 on Windows: 0.03 mm from the
    vertex at Scale 2). The point and what was found, for the log."""
    gv = page_view()
    centre = dot.scenePos()
    shape = dot.shape()
    mid = gv.mapFromScene(centre)
    best = None
    for dy in range(-6, 7):
        for dx in range(-6, 7):
            px = mid + QtCore.QPoint(dx, dy)
            sp = gv.mapToScene(px)
            off = sp - centre
            dist = math.hypot(off.x(), off.y())
            square = dot.mapFromScene(
                gv.mapToScene(QtCore.QRect(px, QtCore.QSize(1, 1)))).boundingRect()
            if dist < 0.5 or not shape.intersects(square):
                continue
            rank = (not shape.contains(dot.mapFromScene(sp)), -dist)
            if best is None or rank < best[0]:
                best = (rank, sp)
    found = "dot %.2f x %.2f scene units, %.3f a pixel" % (
        dot.sceneBoundingRect().width(), dot.sceneBoundingRect().height(),
        1.0 / gv.transform().m11())
    if best is None:
        return centre + QtCore.QPointF(1.5, 1.0), found + ", no pixel within 6 overlaps it"
    off = best[1] - centre
    return best[1], found + ", aimed (%.2f, %.2f) from its centre, the click's point %s the dot" % (
        off.x(), off.y(), "off" if best[0][0] else "on")


def under(scene_pt):
    """What the page has under a page point: each item's type and position in
    its parent, topmost first, read at once and kept as text only"""
    gv = page_view()
    return ["%d@(%.1f,%.1f)%s" % (it.type() - UT, it.pos().x(), it.pos().y(),
                                  "" if it.isVisible() else " hidden")
            for it in gv.items(gv.mapFromScene(scene_pt))][:8]


def at_window(scene_pt):
    gv = page_view()
    return mw().mapFromGlobal(gv.viewport().mapToGlobal(gv.mapFromScene(scene_pt)))


def away(gv):
    """the pointer out of the page: since register 469 a view shows its
    dots while the pointer is in it, the mode on or not"""
    QtWidgets.QApplication.sendEvent(gv, QtCore.QEvent(QtCore.QEvent.Leave))
    settle(0.6)


def move(scene_pt):
    """the pointer onto a point of the page, in two steps as a hand moves,
    so the item under it takes the hover"""
    p = at_window(scene_pt)
    QtTest.QTest.mouseMove(win(), p + QtCore.QPoint(6, 6))
    settle(0.2)
    QtTest.QTest.mouseMove(win(), p)
    settle(0.4)


def status_text():
    said = mw().statusBar().currentMessage()
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() in ("actionLabel", "SB_ActionLabel") and hasattr(w, "text"):
            said += " | " + w.text()
    return said


def click(scene_pt, mods=Qt.NoModifier, button=Qt.LeftButton, wait=0.8):
    p = at_window(scene_pt)
    QtTest.QTest.mousePress(win(), button, mods, p)
    settle(0.05)
    STATE["said"] = status_text()
    QtTest.QTest.mouseRelease(win(), button, mods, p)
    settle(wait)


def drag(scene_pt, button, dx=60, dy=40):
    """press, move in steps past the drag distance with the button held,
    let go there"""
    p = at_window(scene_pt)
    QtTest.QTest.mousePress(win(), button, Qt.NoModifier, p)
    settle(0.05)
    steps = 6
    for i in range(1, steps + 1):
        QtTest.QTest.mouseMove(win(), p + QtCore.QPoint(dx * i // steps, dy * i // steps))
        settle(0.05)
    QtTest.QTest.mouseRelease(win(), button, Qt.NoModifier, p + QtCore.QPoint(dx, dy))
    settle(0.8)


def no_popup():
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        popup.close()
    return popup


def preselected():
    pre = FreeCADGui.Selection.getPreselection()
    try:
        return (pre.ObjectName, pre.SubElementNames[0] if pre.SubElementNames else "")
    except Exception:
        return ("", "")


def cvs(view):
    return [cv.Point for cv in view.CosmeticVertexes]


def new_point(view, before):
    after = cvs(view)
    return after[-1] if len(after) == len(before) + 1 else None


def stored_from_scene(view, scene_pt):
    """what a free click at scene_pt stores (rotation 0): the view's own
    coordinates, Y up, unscaled"""
    local = view_item(view).mapFromScene(scene_pt)
    s = view.Scale
    return V(local.x() / 10.0 / s, -local.y() / 10.0 / s, 0)


def stored_from_dot(view, p):
    """p: a dot's position in its view, read while the dot was alive (a
    recompute makes the view's dots again: never keep an item across one)"""
    s = view.Scale
    return V(p.x() / 10.0 / s, -p.y() / 10.0 / s, 0)


def mode_on():
    return "add a point" in hint_text()


def cross():
    gv = page_view()
    return gv is not None and gv.viewport().cursor().shape() == Qt.CrossCursor


def make():
    doc = FreeCAD.newDocument("PointMode")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    cyl = doc.addObject("Part::Cylinder", "Cyl")
    cyl.Radius, cyl.Height = 8, 10
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                "A4_LandscapeTD.svg")
    page.Template = tpl
    front = doc.addObject("TechDraw::DrawViewPart", "Front")
    page.addView(front)
    front.Source = [box]
    front.Direction = V(0, -1, 0)
    front.ScaleType = "Custom"
    front.Scale = 2.0
    front.X, front.Y = 90, 140
    top = doc.addObject("TechDraw::DrawViewPart", "Top")
    page.addView(top)
    top.Source = [cyl]
    top.Direction = V(0, 0, 1)
    top.ScaleType = "Custom"
    top.Scale = 2.0
    top.X, top.Y = 210, 140
    doc.recompute()
    t = time.time()
    while time.time() - t < 60:
        settle(0.5)
        if all(not v.waitingForResult() and v.getVisibleEdges() for v in (front, top)):
            break
    page.ViewObject.doubleClicked()
    settle(2)
    page.ViewObject.ShowFrames = False
    top.ViewObject.ArcCenterMarks = True
    doc.recompute()
    settle(2)
    return doc, page, front, top


def renderer(on):
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVg", on)
    settle(2.0)


def run_cmd(name):
    FreeCADGui.runCommand(name, 0)
    settle(0.5)


def leg(tag, doc, page, front, top):
    # no cosmetic points of a leg before: one there would be the dot under
    # this leg's clicks
    for v in (front, top):
        for cv in list(v.CosmeticVertexes):
            v.removeCosmeticVertex(cv.Tag)
    doc.recompute()
    settle(1.5)
    FreeCADGui.Selection.clearSelection()
    settle(0.5)
    gv = page_view()
    fi, ti = view_item(front), view_item(top)  # read now, not kept
    if fi is None or ti is None:
        note("ABORT %s: the views' items were not found" % tag)
        return
    # mark every dot made before the mode: the same items after
    for d in dots(front) + dots(top):
        d.setData(MARK_KEY, "made before")
    made = (len(dots(front)), len(dots(top)))
    away(gv)
    check("%s: frames hidden, nothing selected, the pointer out of the views: "
          "no dots shown" % tag,
          shown(front) == 0 and shown(top) == 0, "shown %d, %d of %s" % (
              shown(front), shown(top), made))

    if cross():
        note("INFO %s: the mode was left on by the leg before; ended" % tag)
        QtTest.QTest.keyClick(gv, Qt.Key_Escape)
        settle(0.8)
    # as a script or macro runs it: control back at once, the mode on as it
    # returns, nothing open that waits for the user
    t0 = time.time()
    FreeCADGui.runCommand("TechDraw_CosmeticVertex", 0)
    took = time.time() - t0
    on, modal = mode_on(), QtWidgets.QApplication.activeModalWidget()
    panel = FreeCADGui.Control.activeDialog()
    check("%s: Gui.runCommand from a script returns at once with the mode on, "
          "no task panel, no modal window" % tag,
          took < 1.0 and on and not panel and modal is None,
          "%.3f s, mode on %s, task panel %s, modal %r" % (
              took, on, panel, modal.windowTitle() if modal else None))
    settle(0.5)
    lab = hint_label()
    note("INFO %s: hint label %s, visible %s, text %r" % (
        tag, lab is not None, lab.isVisible() if lab else None,
        (lab.text()[:120] + " ... " + lab.text()[-200:]) if lab else None))
    said = boxes()
    check("%s: the command with nothing selected: no message box" % tag, not said, said)
    check("%s: the hints say what a click does" % tag, mode_on(), hint_text()[:160])
    check("%s: the pointer is a cross" % tag,
          gv.viewport().cursor().shape() == Qt.CrossCursor, gv.viewport().cursor().shape())

    # aiming: the view under the pointer shows its dots
    fr = fi.sceneBoundingRect()
    inside_front = QtCore.QPointF(fr.center().x() - fr.width() * 0.15, fr.center().y())
    move(inside_front)
    settle(0.5)
    check("%s: over the front view its dots show, the top view's not" % tag,
          shown(front) > 0 and shown(top) == 0, "shown %d, %d" % (shown(front), shown(top)))
    tr = ti.sceneBoundingRect()
    move(QtCore.QPointF(tr.center().x() + tr.width() * 0.05, tr.center().y() + tr.height() * 0.3))
    settle(0.5)
    check("%s: over the top view its dots show, the front view's hide" % tag,
          shown(top) > 0 and shown(front) == 0, "shown %d, %d" % (shown(front), shown(top)))
    marked = [d for d in dots(front) + dots(top) if d.data(MARK_KEY) == "made before"]
    check("%s: the dots shown and hidden by aiming are the ones made before" % tag,
          len(marked) == made[0] + made[1] and len(dots(front)) + len(dots(top)) == sum(made),
          "%d marked of %d, %d now" % (len(marked), sum(made), len(dots(front)) + len(dots(top))))

    # a free click on the front view's empty area
    move(inside_front)
    before = cvs(front)
    pre = preselected()
    click(inside_front)
    p = new_point(front, before)
    want = stored_from_scene(front, snapped(inside_front))
    check("%s: a click on a view's empty area adds a point there" % tag,
          p is not None and (p - want).Length < 1e-6,
          "preselected %s, stored %s, expected %s" % (pre, p, want))

    # a highlighted vertex: exactly on it
    corner = None
    for d in dots(front):
        if d.isVisible() and (corner is None or abs(d.pos().x()) + abs(d.pos().y())
                              > abs(corner.pos().x()) + abs(corner.pos().y())):
            corner = d
    if corner is None:
        settle(2.0)
        move(inside_front)
        settle(1.0)
        note("INFO %s: no dot shown yet after the click: %d dots, %d shown, aimed by %s; "
             "after a wait %d shown" % (tag, len(dots(front)), shown(front), preselected(),
                                        shown(front)))
        for d in dots(front):
            if d.isVisible() and (corner is None or abs(d.pos().x()) + abs(d.pos().y())
                                  > abs(corner.pos().x()) + abs(corner.pos().y())):
                corner = d
    if corner is None:
        note("ABORT %s: no vertex dot of the front view to aim at: %d dots, %d shown"
             % (tag, len(dots(front)), shown(front)))
        return
    corner_pos = QtCore.QPointF(corner.pos())
    target, aimed = vertex_aim(corner)
    corner = None
    note("INFO %s: the vertex aimed at: %s" % (tag, aimed))
    move(target)
    pre = preselected()
    before = cvs(front)
    click(target)
    p = new_point(front, before)
    want = stored_from_dot(front, corner_pos)
    check("%s: a click on a highlighted vertex lands exactly on it" % tag,
          pre[1].startswith("Vertex") and p is not None and (p - want).Length < 1e-6,
          "preselected %s, stored %s, the vertex %s" % (pre, p, want))

    # the same with Alt held: exactly at the click
    move(target)
    pre = preselected()
    before = cvs(front)
    click(target, Qt.AltModifier)
    p = new_point(front, before)
    want = stored_from_scene(front, snapped(target))
    vert = stored_from_dot(front, corner_pos)
    # the click is off the vertex by what its pixel gives, which the aim
    # made more than nothing: stored exactly there, not snapped to the vertex
    check("%s: with Alt held, exactly at the click though a vertex is highlighted" % tag,
          pre[1].startswith("Vertex") and p is not None and (p - want).Length < 1e-6
          and (want - vert).Length > 1e-3,
          "preselected %s, stored %s, the click %s (%.4f from the vertex), the vertex %s" % (
              pre, p, want, (want - vert).Length, vert))

    # the circle's centre mark: exactly at the centre. Aimed at a pixel whose
    # square overlaps the mark, near its middle but not on it: the pointer
    # lands on whole pixels, and the page hovers what a pixel's square
    # overlaps. A fixed offset from the centre put the pixel's square in the
    # empty corner between the cross's arms where a pixel is some 7 scene
    # units (dell's Linux run: Face0, stored 0.3 mm off on the page); and a
    # pixel whose square reaches the mark but whose corner is off it had the
    # mark highlighted and the point put in at the click
    centre_scene = view_item(top).mapToScene(QtCore.QPointF(0, 0))
    move(centre_scene + QtCore.QPointF(1.0, 1.5))  # the top view aimed: its dots show
    settle(0.5)
    target, found = mark_aim(top, centre_scene)
    note("INFO %s: centre mark %s" % (tag, found))
    move(target)
    pre = preselected()
    note("INFO %s: under the pointer at the centre mark: %s, preselected %s"
         % (tag, under(target), pre))
    before = cvs(top)
    click(target)
    p = new_point(top, before)
    check("%s: a click on a highlighted centre mark lands exactly at the centre" % tag,
          pre[1].startswith("Vertex") and p is not None and p.Length < 1e-6,
          "preselected %s, stored %s" % (pre, p))

    # the circle: on the circle, where the click is
    r_scene = 8 * 2.0 * 10.0
    ang = math.radians(35)
    on_circle = centre_scene + QtCore.QPointF(r_scene * math.cos(ang) + 1.5,
                                              -r_scene * math.sin(ang) - 1.0)
    move(on_circle)
    pre = preselected()
    before = cvs(top)
    click(on_circle)
    p = new_point(top, before)
    ok = p is not None and abs(p.Length - 8.0) < 1e-6 and abs(
        math.degrees(math.atan2(p.y, p.x)) - 35.0) < 2.0
    check("%s: a click near a highlighted circle lands on the circle" % tag,
          pre[1].startswith("Edge") and ok,
          "preselected %s, stored %s (radius %s)" % (pre, p, p.Length if p else None))

    # the preselection's status text leaves the hints
    check("%s: the hints are still there after highlighting" % tag, mode_on(), hint_text()[:80])

    # three clicks in two views, three undo steps
    u0 = doc.UndoCount
    nf, nt = len(cvs(front)), len(cvs(top))
    a = QtCore.QPointF(fr.center().x() + fr.width() * 0.1, fr.center().y() - fr.height() * 0.1)
    b = QtCore.QPointF(fr.center().x() - fr.width() * 0.05, fr.center().y() + fr.height() * 0.1)
    c = centre_scene + QtCore.QPointF(r_scene * 0.4, r_scene * 0.3)
    steps = []
    for pt in (a, b, c):
        move(pt)
        click(pt)
        steps.append(doc.UndoCount)
    note("INFO %s: undo counts after each click %s from %d; newest names %s" % (
        tag, steps, u0, doc.UndoNames[:5]))
    check("%s: three clicks in two views: three points where clicked, three undo steps" % tag,
          len(cvs(front)) == nf + 2 and len(cvs(top)) == nt + 1 and doc.UndoCount == u0 + 3,
          "front +%d, top +%d, undo steps +%d" % (len(cvs(front)) - nf, len(cvs(top)) - nt,
                                                   doc.UndoCount - u0))

    # outside every view: nothing, said
    outside = QtCore.QPointF(fr.left() - 300, fr.top() - 200)
    nf, nt, u0 = len(cvs(front)), len(cvs(top)), doc.UndoCount
    move(outside)
    click(outside)
    said = STATE.get("said", "")
    check("%s: a click outside every view adds nothing, and says so" % tag,
          len(cvs(front)) == nf and len(cvs(top)) == nt and doc.UndoCount == u0
          and "No view" in said, "said %r; front +%d, top +%d, undo steps +%d" % (
              said, len(cvs(front)) - nf, len(cvs(top)) - nt, doc.UndoCount - u0))

    # the 415 guard: a vertex of the aimed view selected, then cleared
    move(inside_front)
    settle(0.5)
    for d in dots(front):
        d.setData(MARK_KEY, "made before")
    made = (len(dots(front)), made[1])
    FreeCADGui.Selection.addSelection(doc.Name, front.Name, "Vertex0")
    settle(0.5)
    FreeCADGui.Selection.clearSelection()
    settle(0.8)
    kept = all(d.data(MARK_KEY) == "made before" for d in dots(front)
               if d.data(MARK_KEY) is not None)
    check("%s: mode on, a vertex selected and the selection cleared: alive, the same dots" % tag,
          kept and len([d for d in dots(front) if d.data(MARK_KEY) == "made before"]) == made[0],
          "marked dots now %d of %d" % (
              len([d for d in dots(front) if d.data(MARK_KEY) == "made before"]), made[0]))

    # Esc ends it
    QtTest.QTest.keyClick(gv, Qt.Key_Escape)
    settle(0.8)
    ended, cursor = not mode_on(), gv.viewport().cursor().shape()
    away(gv)
    check("%s: Esc ends the mode: the hints go, the pointer is an arrow; moved out of the "
          "views, the dots hide" % tag,
          ended and shown(front) == 0 and shown(top) == 0 and cursor != Qt.CrossCursor,
          "hint %r, shown %d, %d" % (hint_text()[:40], shown(front), shown(top)))

    # a right click ends it, with no context menu
    run_cmd("TechDraw_CosmeticVertex")
    move(inside_front)
    click(inside_front, button=Qt.RightButton)
    settle(0.5)
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        popup.close()
    ended = not mode_on()
    away(gv)
    check("%s: a right click ends the mode, and opens no menu" % tag,
          ended and popup is None and shown(front) == 0,
          "hint %r, popup %s" % (hint_text()[:40], popup))

    # a pan by the right or the middle button keeps it; a middle click
    # without moving ends it (464)
    for name, button in (("right", Qt.RightButton), ("middle", Qt.MiddleButton)):
        run_cmd("TechDraw_CosmeticVertex")
        move(inside_front)
        on = mode_on()
        drag(inside_front, button)
        popup = no_popup()
        check("%s: a %s press dragged and let go keeps the mode, and opens no menu"
              % (tag, name), on and mode_on() and popup is None,
              "on before %s, after %s, popup %s" % (on, mode_on(), popup))
        if mode_on():
            QtTest.QTest.keyClick(gv, Qt.Key_Escape)
            settle(0.5)
    run_cmd("TechDraw_CosmeticVertex")
    move(inside_front)
    click(inside_front, button=Qt.MiddleButton)
    settle(0.5)
    popup = no_popup()
    ended = not mode_on()
    away(gv)
    check("%s: a middle click without moving ends the mode" % tag,
          ended and popup is None and shown(front) == 0,
          "hint %r, popup %s, shown %d" % (hint_text()[:40], popup, shown(front)))
    if mode_on():
        QtTest.QTest.keyClick(gv, Qt.Key_Escape)
        settle(0.5)

    # the command again ends it
    run_cmd("TechDraw_CosmeticVertex")
    on = mode_on()
    run_cmd("TechDraw_CosmeticVertex")
    check("%s: the command pressed again ends the mode" % tag, on and not mode_on())

    # another command that changes the document ends it, and works
    run_cmd("TechDraw_CosmeticVertex")
    move(inside_front)
    ndim = len([o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDimension")])
    FreeCADGui.Selection.addSelection(doc.Name, front.Name, "Edge0")
    settle(0.3)
    run_cmd("TechDraw_LengthDimension")
    settle(1.0)
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
        settle(0.5)
    dims = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDimension")]
    made_dim = len(dims) == ndim + 1
    FreeCADGui.Selection.clearSelection()
    settle(0.8)
    check("%s: another command ends the mode cleanly and works" % tag,
          not mode_on() and made_dim and shown(top) == 0
          and gv.viewport().cursor().shape() != Qt.CrossCursor,
          "hint %r, dimension made %s, shown %d, %d" % (hint_text()[:40], made_dim,
                                                        shown(front), shown(top)))
    # the dimension goes: it would sit over the vertex the next leg aims at
    for o in dims:
        doc.removeObject(o.Name)
    doc.recompute()
    settle(1.5)

    said = boxes()
    check("%s: no message box at any point" % tag, not said, said)


def run():
    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(close_boxes)
    watchdog.start(300)
    STATE["watchdog"] = watchdog
    try:
        doc, page, front, top = make()
        for on in (False, True):
            renderer(on)
            leg("renderer %s" % ("on" if on else "off"), doc, page, front, top)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for b in boxes():
        note("INFO a message box was closed: %r" % b)
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
