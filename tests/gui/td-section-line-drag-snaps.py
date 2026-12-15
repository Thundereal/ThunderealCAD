# SPDX-License-Identifier: LGPL-2.1-or-later
"""A section line dragged shows its base view's dots and snaps to them.

Register 428, the user's design. With the page's frames hidden, a section
line being dragged has its base view show its vertex dots and centre marks
-- the same items shown and hidden, never made again or freed (register
415). Since register 469 that is the page's own rule, with nothing of the
line's: a view shows its dots while the pointer is in it, and a drag keeps
the view it began in, wherever the pointer goes; the pointer moved out of
the view after the drag, they are hidden. The drag snaps to what the page highlights under the
pointer: the line is put across, along the section's normal, so the
section's plane passes exactly through the highlighted vertex (an edge: its
point nearest the pointer); Alt held, it moves freely, as before. A drag
holds the mouse, so the page's hover does not reach the dots: the line
highlights what is under the pointer itself. While it is dragged the
status bar's hints say so.

Since register 489 the drag does not snap where the section's plane would
only touch the part -- a vertex or an edge on the base view's outline across
the line: the section there cut nothing and failed, and the Report view it
popped up resized the page under the pointer. There the line stays where
the pointer puts it.

Claims, the top view at 2:1 of a box with a notch cut from its front (so
the notch's back corners are vertices inside the outline), a section across
it, frames hidden, with the page renderer off and then on, by mouse events
through the view:
  - at rest, the pointer outside the base view, its dots are hidden;
  - during a drag they are shown, and they are the items made before;
  - a drag that ends on a vertex inside the outline (the notch's): the
    vertex highlighted during the drag, the hints there; released, the
    section's origin lies on the vertex (across the line, within 1e-6 mm);
  - a drag that ends on a vertex of the outline (a front corner), and one on
    an edge of it (the front edge): nothing highlighted, the line ends at
    the pointer, and the section is made, not failed;
  - after the release: the hints gone; the pointer moved out of the base
    view, the dots hidden and nothing highlighted (until it leaves, a
    vertex shown under it may be hovered, as any shown vertex is);
  - the same motion with Alt held: the line ends at the pointer, not at the
    vertex;
  - both drags go sideways as well (from the line's middle to a corner):
    the line moves across only, along the section's normal -- the origin's
    x and z as before, so the line is drawn across the middle of the view
    as it was, not slid along itself (its ends are the origin +- half the
    view's size);
  - Esc during a drag: the origin as before, the hints gone; the pointer
    moved out, the dots hidden;
  - with the page's frames shown, a drag changes no dot's visibility.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
V = FreeCAD.Vector
UT = QtWidgets.QGraphicsItem.UserType
DOT = UT + 105
EDGE = UT + 103
VIEWPART = UT + 102
SECTION_LINE = UT + 172
MARK_KEY = 0x428
SCALE = 2.0
counts = {"pass": 0, "fail": 0}
L = Qt.LeftButton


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


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.scene() is not None and v.isVisible() and "QGVPage" in v.metaObject().className():
            return v
    return None


def base_item(view):
    want = QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0)
    for it in page_view().scene().items():
        d = it.scenePos() - want
        if it.type() == VIEWPART and abs(d.x()) + abs(d.y()) < 1.0:
            return it
    return None


def dots(view):
    it = base_item(view)
    return [c for c in it.childItems() if c.type() == DOT] if it is not None else []


def shown(view):
    return sum(1 for d in dots(view) if d.isVisible())


def hint_text():
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() in ("hintLabel", "SB_HintLabel"):
            return re.sub(r"<[^>]*>", " ", w.text())
    return ""


def preselected():
    pre = FreeCADGui.Selection.getPreselection()
    try:
        return (pre.ObjectName, pre.SubElementNames[0] if pre.SubElementNames else "")
    except Exception:
        return ("", "")


def line_point():
    """a point on the section line, in the scene: the line runs across the
    base view at the origin's y (the view's centre is the box's (10, 10))"""
    sec = FreeCAD.ActiveDocument.getObject("Section")
    view = FreeCAD.ActiveDocument.getObject("View")
    it = base_item(view)
    if it is None:
        return None
    return it.mapToScene(QtCore.QPointF(30.0, -(sec.SectionOrigin.y - 10.0) * SCALE * 10.0))


def to_view(scene_pt):
    return page_view().mapFromScene(scene_pt)


def mouse(kind, pos, button, buttons, mods=Qt.NoModifier):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, mods)
    QtWidgets.QApplication.sendEvent(vp, ev)


def esc():
    w = QtWidgets.QApplication.focusWidget() or page_view()
    over = QtGui.QKeyEvent(QtCore.QEvent.ShortcutOverride, Qt.Key_Escape, Qt.NoModifier)
    over.ignore()
    QtWidgets.QApplication.sendEvent(w, over)
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(w, QtGui.QKeyEvent(kind, Qt.Key_Escape, Qt.NoModifier))


def away():
    """the pointer out of the page (zoomed in, the base view fills it):
    register 469, its dots show while the pointer is in it"""
    QtWidgets.QApplication.sendEvent(page_view(), QtCore.QEvent(QtCore.QEvent.Leave))
    settle(1.0)


def drag(to_scene, mods=Qt.NoModifier, abort=False, during=None):
    """press the line, move in steps to `to_scene`, call `during`, release
    (or Esc)"""
    start = to_view(line_point())
    end = to_view(to_scene)
    mouse(QtCore.QEvent.MouseMove, start, Qt.NoButton, Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, start, L, L, mods)
    settle(0.1)
    steps = 12
    for i in range(1, steps + 1):
        p = QtCore.QPoint(start.x() + (end.x() - start.x()) * i // steps,
                          start.y() + (end.y() - start.y()) * i // steps)
        mouse(QtCore.QEvent.MouseMove, p, Qt.NoButton, L, mods)
        settle(0.04)
    settle(0.6)
    seen = during() if during else None
    if abort:
        esc()
        settle(0.3)
        mouse(QtCore.QEvent.MouseButtonRelease, end, L, Qt.NoButton, mods)
    else:
        mouse(QtCore.QEvent.MouseButtonRelease, end, L, Qt.NoButton, mods)
    settle(2.5)
    return seen, page_view().mapToScene(end)


def make():
    import TechDrawGui  # noqa: F401
    doc = FreeCAD.newDocument("SectionSnap")
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 20
    # a notch from the front, through: its back corners (y 6) lie inside the
    # outline across the section line, its front ones (y 0) on it
    notch = doc.addObject("Part::Box", "Notch")
    notch.Length, notch.Width, notch.Height = 8, 7, 30
    notch.Placement.Base = V(6, -1, -5)
    body = doc.addObject("Part::Cut", "Body")
    body.Base = box
    body.Tool = notch
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                "A4_Landscape_blank.svg")
    page.Template = tpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [body]
    view.Direction = V(0, 0, 1)
    view.XDirection = V(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = SCALE
    view.X, view.Y = 100, 150
    doc.recompute()
    sec = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(sec)
    sec.Source = [body]
    sec.BaseView = view
    sec.ScaleType = "Custom"
    sec.Scale = SCALE
    sec.Direction = V(0, 1, 0)
    sec.SectionNormal = V(0, 1, 0)
    sec.SectionOrigin = V(10, 14, 10)
    sec.SectionSymbol = "A"
    sec.X, sec.Y = 230, 150
    doc.recompute()
    t = time.time()
    while time.time() - t < 60:
        settle(0.5)
        if all(not v.waitingForResult() and v.getVisibleEdges() for v in (view, sec)):
            break
    page.ViewObject.doubleClicked()
    settle(2)
    page.ViewObject.ShowFrames = False
    doc.recompute()
    settle(2)
    gv = page_view()
    gv.resetTransform()
    gv.scale(3.0, 3.0)
    gv.centerOn(QtCore.QPointF(view.X.Value * 10.0, -view.Y.Value * 10.0))
    settle(1)
    return doc, page, view, sec


def renderer(on):
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVg", on)
    settle(2.0)


def leg(tag, doc, page, view, sec):
    FreeCADGui.Selection.clearSelection()
    sec.SectionOrigin = V(10, 14, 10)
    doc.recompute()
    settle(2.5)
    if line_point() is None or base_item(view) is None:
        note("ABORT %s: the section line or the base view's item was not found" % tag)
        return
    for d in dots(view):
        d.setData(MARK_KEY, "made before")
    made = len(dots(view))
    away()
    check("%s: frames hidden, at rest: the base view's dots are hidden" % tag,
          made > 0 and shown(view) == 0, "%d made, %d shown" % (made, shown(view)))

    # the model's y of a dot: the view's centre is the box's (10, 10)
    def model_y(d):
        return 10.0 - d.pos().y() / (10.0 * SCALE)

    # the vertex to snap to: inside the outline across the line (a back
    # corner of the notch), the one farthest down the page
    inner = [d for d in dots(view) if 0.5 < model_y(d) < 19.5]
    corner = max(inner, key=lambda d: d.pos().y() + d.pos().x() * 0.01)
    corner_scene = corner.scenePos()
    want_y = model_y(corner)
    corner = None
    target = corner_scene + QtCore.QPointF(2.0, 1.5)
    # a vertex of the outline: the front corner farthest right, aimed at
    # from inside the part
    outline = max(dots(view), key=lambda d: d.pos().y() * 100.0 + d.pos().x())
    outline_y = model_y(outline)
    outline_target = outline.scenePos() + QtCore.QPointF(-2.0, -1.5)
    outline = None
    # a point of the outline's front edge, left of the notch: model (3, 0),
    # aimed at from inside the part
    edge_target = base_item(view).mapToScene(
        QtCore.QPointF((3.0 - 10.0) * 10.0 * SCALE, -(0.0 - 10.0) * 10.0 * SCALE)) \
        + QtCore.QPointF(0.0, -1.0)

    def during():
        return (shown(view), len([d for d in dots(view) if d.data(MARK_KEY) == "made before"]),
                preselected(), hint_text())

    seen, _ = drag(target, during=during)
    o = sec.SectionOrigin
    check("%s: during a drag the base view's dots show, the same items" % tag,
          seen[0] > 0 and seen[1] == made, "shown %d, marked %d of %d" % (
              seen[0], seen[1], made))
    check("%s: a drag ending on a vertex highlights it, and the hints say so" % tag,
          seen[2][0] == view.Name and seen[2][1].startswith("Vertex")
          and "snapped" in seen[3], "preselected %s, hint %r" % (seen[2], seen[3][:80]))
    check("%s: released, the section's plane passes through that vertex" % tag,
          abs(o.y - want_y) < 1e-6, "origin %s, the vertex's y %s" % (o, want_y))
    check("%s: a snapped drag that goes sideways too moves the line across only" % tag,
          abs(o.x - 10.0) < 1e-6 and abs(o.z - 10.0) < 1e-6, "origin %s" % o)
    hints = hint_text()
    away()
    # read once the pointer has left: until then a vertex shown under it
    # may take the hover again, as any shown vertex does (469: Qt re-hovers
    # the topmost item under a still pointer when the release redraws the
    # page around it)
    pre = preselected()
    check("%s: after the release: dots hidden, hints gone, nothing highlighted" % tag,
          shown(view) == 0 and "snapped" not in hints and pre[1] == "",
          "shown %d, hint %r, preselected %s" % (shown(view), hints[:40], pre))

    # the outline: no snap, the section made
    for what, aim in (("a vertex of the outline", outline_target),
                      ("an edge of the outline", edge_target)):
        sec.SectionOrigin = V(10, 14, 10)
        doc.recompute()
        settle(2.5)
        seen, end_scene = drag(aim, during=during)
        settle(1.0)
        o = sec.SectionOrigin
        local = base_item(view).mapFromScene(end_scene)
        at_pointer = 10.0 - local.y() / (10.0 * SCALE)
        made = "Invalid" not in sec.State and len(sec.getVisibleEdges()) > 0
        check("%s: a drag onto %s does not snap: nothing highlighted, the line at "
              "the pointer, the section made" % (tag, what),
              seen[2][1] == "" and abs(o.y - at_pointer) < 0.01
              and abs(o.y - outline_y) > 0.04 and made,
              "preselected %s, origin y %.4f, pointer %.4f, outline %.4f, state %s, "
              "edges %d" % (seen[2], o.y, at_pointer, outline_y, sec.State,
                            len(sec.getVisibleEdges())))
        away()

    # Alt held: free, at the pointer
    sec.SectionOrigin = V(10, 14, 10)
    doc.recompute()
    settle(2.5)
    seen, end_scene = drag(target, mods=Qt.AltModifier, during=during)
    o = sec.SectionOrigin
    local = base_item(view).mapFromScene(end_scene)
    at_pointer = 10.0 - local.y() / (10.0 * SCALE)
    check("%s: with Alt held, the line ends at the pointer, not at the vertex" % tag,
          abs(o.y - at_pointer) < 0.01 and abs(o.y - want_y) > 0.04 and seen[2][1] == "",
          "origin y %.4f, pointer %.4f, vertex %.4f, preselected %s" % (
              o.y, at_pointer, want_y, seen[2]))
    check("%s: a free drag that goes sideways too moves the line across only" % tag,
          abs(o.x - 10.0) < 1e-6 and abs(o.z - 10.0) < 1e-6, "origin %s" % o)

    # Esc during a drag
    sec.SectionOrigin = V(10, 14, 10)
    doc.recompute()
    settle(2.5)
    before = V(sec.SectionOrigin)
    seen, _ = drag(target, abort=True, during=during)
    away()
    check("%s: Esc during a drag: the origin as before, dots hidden, hints gone" % tag,
          (sec.SectionOrigin - before).Length < 1e-9 and shown(view) == 0
          and "snapped" not in hint_text() and seen[0] > 0,
          "origin %s, shown %d (%d during), hint %r" % (sec.SectionOrigin, shown(view), seen[0],
                                                        hint_text()[:40]))


def frames_on_leg(doc, page, view, sec):
    page.ViewObject.ShowFrames = True
    doc.recompute()
    settle(2.0)
    sec.SectionOrigin = V(10, 14, 10)
    doc.recompute()
    settle(2.5)
    before = shown(view)
    seen, _ = drag(line_point() + QtCore.QPointF(0, 40),
                   during=lambda: (shown(view), 0, preselected(), hint_text()))
    check("frames shown: a drag changes no dot's visibility",
          before > 0 and seen[0] == before and shown(view) == before,
          "shown %d before, %d during, %d after" % (before, seen[0], shown(view)))
    page.ViewObject.ShowFrames = False
    doc.recompute()
    settle(1.5)


def run():
    try:
        doc, page, view, sec = make()
        for on in (False, True):
            renderer(on)
            leg("renderer %s" % ("on" if on else "off"), doc, page, view, sec)
        renderer(False)
        frames_on_leg(doc, page, view, sec)
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
