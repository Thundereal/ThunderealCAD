"""The smart Dimension tool in the page (register 541, upstream 26.3's
TDHandlerDimension on our Gui::ToolHandler).

A plate seen from above at 2:1: a bottom edge, a right edge, a top edge, a
slanted edge, and a round hole -- its plate face and the hole's face.

The tool is a click mode (docs/DragAbort.md sec 2): picks are clicks, the
dimension made of them follows the mouse with no button held, a click on
empty paper places it, and the tool's own Esc ends it.
  - The Dimensions toolbar has the dimension tools' button first, holding the
    tool and the separate ones (register 596).
  - Started with nothing picked: no dimension, no transaction open.
  - The slanted edge clicked: one dimension, a preview, a transaction open
    and no step made before it (this fork lists an open step on top). Moved above the edge it measures
    along X, beside it along Y, off a corner the edge's length; still one
    dimension, its label following the mouse.
  - A click on empty paper off the corner places it: exactly one step, nothing left open,
    the label where the click was; the tool stays on for the next.
  - The hole's circle clicked: a diameter; M makes it a radius, M again
    its extent (register 604), M a third time a diameter. M is the key of a command, TechDraw_NextToolMode: rebound to
    N, N gives the radius and M changes nothing.
  - Esc: the tool ends, its preview gone, no step, nothing open, no menu.
  - The plate's face clicked: an area. The right button opens the tool's
    menu (register 924): Clear Picks clears it -- the tool still on, nothing
    open; Exit ends the tool.
  - Started with two parallel edges picked: their distance, placed by a
    click beside them vertical (register 604); with the bottom edge and the
    slanted one: their angle; placed, one step each.
"""
import math
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SmartDimensionPage"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
VIEW_X, VIEW_Y, SCALE = 120.0, 110.0, 2.0
EDGE, FACE, LABEL = 65536 + 103, 65536 + 104, 65536 + 107
STEPS = []
STATE = {}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def doc():
    return FreeCAD.getDocument(DOC)


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def items(kind):
    return [it for it in page_view().scene().items() if it.type() == kind and it.isVisible()]


def dims():
    return [o for o in doc().Objects if o.TypeId == "TechDraw::DrawViewDimension"]


def undo():
    return list(doc().UndoNames)


def to_view(scene_pt):
    return page_view().mapFromScene(scene_pt)


def hits(view_pt, item):
    return any(h is item for h in page_view().items(view_pt))


def edge_point(kind):
    """a point of the page view on the edge of that kind, which the edge
    item takes"""
    for it in items(EDGE):
        r = it.sceneBoundingRect()
        w, h = r.width(), r.height()
        if kind == "circle" and abs(w - h) < 6 and w > 60:
            cands = [QtCore.QPointF(r.center().x(), r.top() + d) for d in (1, 2, 3, 4, 6)]
        elif kind == "slanted" and w > 60 and h > 60 and abs(w - h) > 40:
            cands = [r.center()]
        elif kind in ("bottom", "top") and h < 20 and w > 100:
            cands = [r.center()]
        else:
            continue
        for c in cands:
            p = to_view(c)
            if hits(p, it):
                if kind in ("bottom", "top"):
                    STATE.setdefault("horizontal", []).append((r.center().y(), p))
                    continue
                return p
    if kind in ("bottom", "top"):
        found = sorted(STATE.pop("horizontal", []), key=lambda t: t[0])
        if len(found) >= 2:
            # the scene's y grows downwards: the bottom edge is the larger y
            return found[-1][1] if kind == "bottom" else found[0][1]
    raise RuntimeError("no %s edge to click" % kind)


def face_point():
    """inside the plate's face, clear of the hole and the edges"""
    faces = sorted(items(FACE), key=lambda it: -it.sceneBoundingRect().width())
    r = faces[0].sceneBoundingRect()
    return to_view(QtCore.QPointF(r.left() + 0.9 * r.width(), r.top() + 0.75 * r.height()))


def empty_point():
    """paper, right of the view"""
    return to_view(QtCore.QPointF((VIEW_X + 58.0) * 10.0, -(VIEW_Y - 5.0) * 10.0))


def slanted_rect():
    for it in items(EDGE):
        r = it.sceneBoundingRect()
        if r.width() > 60 and r.height() > 60 and abs(r.width() - r.height()) > 40:
            return r
    raise RuntimeError("no slanted edge")


L, R = QtCore.Qt.LeftButton, QtCore.Qt.RightButton


def mouse(kind, pos, button, buttons):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def move(p):
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)


def click(p, button=L):
    move(p)
    mouse(QtCore.QEvent.MouseButtonPress, p, button, button)
    mouse(QtCore.QEvent.MouseButtonRelease, p, button, QtCore.Qt.NoButton)
    if button == R:
        menu = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, p,
                                       page_view().viewport().mapToGlobal(p))
        QtWidgets.QApplication.sendEvent(page_view().viewport(), menu)


def key(k):
    # the page, as a click on it focuses it (a sent click does not)
    page_view().setFocus()
    w = page_view()
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(w, QtGui.QKeyEvent(kind, k, QtCore.Qt.NoModifier))


def esc():
    # Qt offers a sent key press to the shortcuts first, as a typed one
    key(QtCore.Qt.Key_Escape)


def close_popup():
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        STATE["menu_shown"] = True
        popup.close()


def menu_take(name):
    """an entry of the tool's menu, which the right click opened"""
    popup = QtWidgets.QApplication.activePopupWidget()
    found = [a for a in (popup.actions() if popup is not None else [])
             if a.objectName() == name]
    check("the right button: the tool's menu has %s" % name, len(found) == 1)
    if popup is not None:
        popup.close()
    if found:
        found[0].trigger()


def no_menu(name):
    check("%s: no context menu" % name,
          QtWidgets.QApplication.activePopupWidget() is None
          and not STATE.pop("menu_shown", False))


def label_centre():
    labels = items(LABEL)
    return labels[0].sceneBoundingRect().center() if len(labels) == 1 else None


def preview(name, kind):
    made = dims()
    check("%s: one dimension, a %s" % (name, kind),
          len(made) == 1 + STATE["placed"] and made[-1].Type == kind,
          [(o.Name, o.Type) for o in made])
    # an open step is listed on top of the undo list already
    check("%s: a transaction open, no step before it made" % name,
          doc().HasPendingTransaction and undo()[1:] == STATE["undo"],
          (doc().HasPendingTransaction, undo()[:3]))


def placed(name, kind):
    made = dims()
    new = undo()
    ok = check("%s: placed -- one dimension more, a %s" % (name, kind),
               len(made) == 1 + STATE["placed"] and made[-1].Type == kind,
               [(o.Name, o.Type) for o in made])
    check("%s: exactly one step, nothing left open" % name,
          len(new) == len(STATE["undo"]) + 1 and not doc().HasPendingTransaction,
          (new[:3], doc().HasPendingTransaction))
    if ok:
        STATE["placed"] += 1
    STATE["undo"] = new


def gone(name):
    check("%s: no dimension more, no step, nothing open" % name,
          len(dims()) == STATE["placed"] and undo() == STATE["undo"]
          and not doc().HasPendingTransaction,
          ([o.Name for o in dims()], undo()[:3], doc().HasPendingTransaction))


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
        "TransactionLogCoalesceSeconds", 0)
    d = FreeCAD.newDocument(DOC)
    outline = Part.makePolygon([FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(40, 0, 0),
                                FreeCAD.Vector(40, 20, 0), FreeCAD.Vector(10, 20, 0),
                                FreeCAD.Vector(0, 0, 0)])
    solid = Part.Face(outline).extrude(FreeCAD.Vector(0, 0, 5))
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = solid.cut(Part.makeCylinder(4, 5, FreeCAD.Vector(26, 10, 0)))
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [plate]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.XDirection = FreeCAD.Vector(1, 0, 0)
    view.ScaleType = "Custom"
    view.Scale = SCALE
    view.X, view.Y = VIEW_X, VIEW_Y
    d.recompute()
    d.UndoMode = 1
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(5000)
def zoom():
    v = page_view()
    if not check("the page has its view", v is not None):
        raise RuntimeError("no page view")
    v.scale(3.0, 3.0)
    v.centerOn(QtCore.QPointF((VIEW_X + 10.0) * 10.0, -VIEW_Y * 10.0))
    doc().clearUndos()
    STATE["placed"] = 0
    STATE["undo"] = undo()
    check("the edges and faces drawn", len(items(EDGE)) >= 5 and len(items(FACE)) >= 1,
          (len(items(EDGE)), len(items(FACE))))
    check("the Dimension command is there", "TechDraw_Dimension" in FreeCADGui.listCommands())
    # by default one button holding the dimension tools, first on the toolbar
    # (register 596; GuiTdDimensionToolsGroup tells the rest)
    bar = next((b for b in FreeCADGui.getMainWindow().findChildren(QtWidgets.QToolBar)
                if b.windowTitle() == "TechDraw Dimensions"), None)
    acts = list(bar.actions()) if bar is not None else []

    def at(command):
        mine = FreeCADGui.Command.get(command).getAction()
        return next((i for i, a in enumerate(acts) if any(a is m for m in mine)), -1)
    def listed(action):
        # a group's list is the menu of the tool button made for its action
        button = bar.widgetForAction(action) if bar is not None else None
        menu = button.menu() if isinstance(button, QtWidgets.QToolButton) else None
        return [x.text().replace("&", "") for x in menu.actions()
                if not x.isSeparator()] if menu is not None else []
    group = next((i for i, a in enumerate(acts) if listed(a)[:1] == ["Insert Dimension"]), -1)
    length = at("TechDraw_LengthDimension")
    check("the Dimensions toolbar: the dimension tools' button first, no separate ones",
          group == 0 and length == -1, (bar is not None, group, length))


@step(500)
def start_empty():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(1000)
def judge_start_empty():
    gone("started with nothing picked")
    STATE["slanted"] = edge_point("slanted")
    click(STATE["slanted"])


@step(1500)
def judge_slanted():
    preview("the slanted edge clicked", "Distance")
    r = slanted_rect()
    STATE["above"] = to_view(QtCore.QPointF(r.center().x(), r.top() - 150.0))
    move(STATE["above"])


@step(1200)
def judge_above():
    preview("moved above it", "DistanceX")
    c = label_centre()
    want = page_view().mapToScene(STATE["above"])
    check("moved above it: the label follows the mouse",
          c is not None and math.hypot(c.x() - want.x(), c.y() - want.y()) < 60.0,
          (c, want))
    r = slanted_rect()
    move(to_view(QtCore.QPointF(r.right() + 150.0, r.center().y())))


@step(1200)
def judge_beside():
    preview("moved beside it", "DistanceY")
    r = slanted_rect()
    STATE["corner"] = to_view(QtCore.QPointF(r.right() + 150.0, r.top() - 150.0))
    move(STATE["corner"])


@step(1200)
def judge_corner():
    preview("moved off a corner", "Distance")
    # placed where it is: a click on the paper off the corner
    STATE["at"] = page_view().mapToScene(STATE["corner"])
    click(STATE["corner"])


@step(1500)
def judge_placed():
    placed("the slanted edge", "Distance")
    c = label_centre()
    want = STATE["at"]
    check("the slanted edge: the label where the click was",
          c is not None and math.hypot(c.x() - want.x(), c.y() - want.y()) < 60.0,
          (c, want))
    click(edge_point("circle"))


@step(1500)
def judge_circle():
    preview("the hole's circle clicked, the tool still on", "Diameter")
    key(QtCore.Qt.Key_M)


@step(1200)
def judge_m1():
    preview("M", "Radius")
    key(QtCore.Qt.Key_M)


@step(1200)
def judge_m2():
    # the circle's extent after its radius (register 604)
    ext = [o for o in doc().Objects if o.TypeId == "TechDraw::DrawViewDimExtent"]
    check("M again: the circle's extent, nothing else previewed",
          len(ext) == 1 and len(dims()) == STATE["placed"]
          and doc().HasPendingTransaction, ([o.Name for o in ext], len(dims())))
    key(QtCore.Qt.Key_M)


@step(1200)
def judge_m3():
    preview("M a third time", "Diameter")
    cmd = FreeCADGui.Command.get("TechDraw_NextToolMode")
    check("M is Next Tool Mode's key, a command's, rebindable",
          cmd is not None and cmd.getShortcut() == "M", cmd.getShortcut() if cmd else None)
    cmd.setShortcut("N")
    key(QtCore.Qt.Key_N)


@step(1200)
def judge_rebound_n():
    preview("rebound to N: N gives the radius", "Radius")
    key(QtCore.Qt.Key_M)


@step(1200)
def judge_rebound_m():
    preview("rebound to N: M changes nothing", "Radius")
    # M is then the start of "M, M" for Qt: an unbound key ends that wait
    key(QtCore.Qt.Key_F24)
    FreeCADGui.Command.get("TechDraw_NextToolMode").resetShortcut()
    QtCore.QTimer.singleShot(400, close_popup)
    esc()


@step(1500)
def judge_esc():
    gone("Esc")
    no_menu("Esc")
    STATE["menus"] = 0
    move(empty_point())
    check("Esc: the tool ended -- a move makes nothing", len(dims()) == STATE["placed"])
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(1000)
def area():
    click(face_point())


@step(1500)
def judge_area():
    preview("the plate's face clicked", "Area")
    click(empty_point(), R)


@step(700)
def clear_right():
    menu_take("ToolClear")


@step(1500)
def judge_right():
    gone("Clear Picks")
    click(edge_point("slanted"))


@step(1500)
def judge_still_on():
    preview("Clear Picks: the tool still on, a pick", "Distance")
    click(empty_point(), R)


@step(700)
def exit_right():
    menu_take("ToolExit")


@step(1500)
def judge_exit():
    gone("Exit")
    click(edge_point("slanted"))


@step(1200)
def judge_ended():
    gone("Exit: the tool ended -- a click picks nothing")
    FreeCADGui.Selection.clearSelection()
    view = "View"
    bottom = top = slanted = None
    names = doc().getObject(view).getEdgeNames()
    for i in range(len(names)):
        e = doc().getObject(view).getEdgeByIndex(i)
        a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
        if len(e.Vertexes) < 2 or abs(e.Length - math.hypot(b.x - a.x, b.y - a.y)) > 1e-6:
            continue
        if abs(a.y - b.y) < 1e-6 and abs(b.x - a.x) > 20:
            bottom = bottom or ("Edge%d" % i, a.y)
            if bottom and abs(a.y - bottom[1]) > 1e-6:
                top = ("Edge%d" % i, a.y)
        elif abs(a.x - b.x) > 1e-6 and abs(a.y - b.y) > 1e-6:
            slanted = "Edge%d" % i
    STATE["edges"] = (bottom, top, slanted)
    note("INFO edges %s" % (STATE["edges"],))
    FreeCADGui.Selection.addSelection(DOC, view, bottom[0])
    FreeCADGui.Selection.addSelection(DOC, view, top[0])
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(1500)
def judge_parallel():
    preview("started with two parallel edges", "Distance")
    click(empty_point())


@step(1500)
def judge_parallel_placed():
    # the click right of them: their distance turned vertical (register 604)
    placed("two parallel edges", "DistanceY")
    esc()
    bottom, _top, slanted = STATE["edges"]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", bottom[0])
    FreeCADGui.Selection.addSelection(DOC, "View", slanted)
    FreeCADGui.runCommand("TechDraw_Dimension")


@step(1500)
def judge_angle():
    preview("started with the bottom and the slanted edge", "Angle")
    click(empty_point())


@step(1500)
def judge_angle_placed():
    placed("the bottom and the slanted edge", "Angle")
    esc()


@step(1000)
def judge_end():
    check("at the end nothing is left open", not doc().HasPendingTransaction)


def finish():
    GEN.SetBool("PageRendererVg", HAD)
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
            try:
                esc()
            except Exception:
                pass
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
