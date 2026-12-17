"""The Area dimension in the page (register 542, upstream e33c983614).

A plate of 40 x 20 with a hole of radius 5 in its middle, seen from above
at 2:1.
  - TechDraw_AreaDimension on a face makes one dimension of type Area on
    it, its value the net area (800 - 25 pi), its text a squared unit, in
    exactly one step, "Create Dimension"; one undo takes it away, one redo
    brings it back. Its leader ends on the face, not in the hole the face's
    centre is in, at the handle shown while it is selected.
  - Two faces picked: it measures the first picked, one step.
  - An edge picked: a message, no dimension, no step.
  - Its label dragged, then Esc, the right button (with the context menu
    the press brings) or the middle button, then more moves and the left
    button's release: X and Y, the drawn label and the undo list as at the
    press (docs/DragAbort.md). Released: one step, "Drag Dimension".
  - Its leader's end, the handle, dragged the same way: aborted, nothing
    changed; released on the face, one step "Move area leader point" with
    UseAreaLeaderPoint on and AreaLeaderPoint where the handle was let go
    of; one undo puts both back. Dragged into the hole and let go of there:
    the end stays on the face, at the last point on it.
  - Repair: an edge refused with a message; a face taken, one step
    "Repair Dimension", undone. Reattach in its panel: an edge not taken,
    a face taken, kept after OK.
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
DOC = "AreaDimensionPage"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
VIEW_X, VIEW_Y, SCALE = 120.0, 110.0, 2.0
NET = 800.0 - 25.0 * math.pi
DIMENSION, LABEL, HANDLE = 65536 + 106, 65536 + 107, 65536 + 181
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
    return [it for it in page_view().scene().items() if it.type() == kind]


def visible(kind):
    return [it for it in items(kind) if it.isVisible()]


def dims():
    return [o for o in doc().Objects if o.TypeId == "TechDraw::DrawViewDimension"]


def area_dim():
    return doc().getObject(STATE["dim"])


def rect_of(it):
    r = it.sceneBoundingRect()
    return (round(r.x(), 1), round(r.y(), 1), round(r.width(), 1), round(r.height(), 1))


def to_view(scene_pt):
    return page_view().mapFromScene(scene_pt)


def handle_local():
    """the handle's place in the dimension's own frame, in mm of the drawing"""
    handle = items(HANDLE)[0]
    local = items(DIMENSION)[0].mapFromScene(handle.sceneBoundingRect().center())
    return (local.x() / 10.0, local.y() / 10.0)


def hole_centre():
    """the face's centre, the hole's, in the frame of the handle"""
    centre = area_dim().getAreaPoints()[0]
    return (centre.x, centre.y)


def snapshot():
    dim = area_dim()
    return {
        "undo": list(doc().UndoNames),
        "XY": (round(dim.X, 6), round(dim.Y, 6)),
        "leader": (dim.UseAreaLeaderPoint, tuple(round(v, 6) for v in dim.AreaLeaderPoint)),
        "label drawn": rect_of(visible(LABEL)[0]) if visible(LABEL) else None,
        "handle drawn": rect_of(items(HANDLE)[0]) if items(HANDLE) else None,
    }


def mouse(kind, pos, button, buttons):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


L, R, M = QtCore.Qt.LeftButton, QtCore.Qt.RightButton, QtCore.Qt.MiddleButton


def esc():
    """as the shortcut map sends it: the override, then the key, to the
    widget with the focus. Answers whether the override was taken."""
    w = QtWidgets.QApplication.focusWidget() or page_view()
    over = QtGui.QKeyEvent(QtCore.QEvent.ShortcutOverride, QtCore.Qt.Key_Escape,
                           QtCore.Qt.NoModifier)
    over.ignore()
    QtWidgets.QApplication.sendEvent(w, over)
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    return over.isAccepted()


def close_popup():
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        STATE["menu_shown"] = True
        popup.close()


def close_modal():
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        STATE["modal"] = box.windowTitle()
        box.close()


def select_dim():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, STATE["dim"])


def path(start, direction, count, first=1):
    """points from start along direction (a unit QPointF), 5 px apart"""
    return [QtCore.QPoint(round(start.x() + direction.x() * 5 * i),
                          round(start.y() + direction.y() * 5 * i))
            for i in range(first, first + count)]


def gesture(where, direction, how, more=None):
    """press `where` with the left button, move along `direction`, abort
    `how` (or none), go on moving, release the left button"""
    STATE["before"] = snapshot()
    p = where()
    STATE["how"] = how
    STATE["extra"] = ""
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    pts = path(p, direction, 10)
    for q in pts:
        mouse(QtCore.QEvent.MouseMove, q, QtCore.Qt.NoButton, L)
    STATE["moved"] = snapshot()
    if how == "Esc":
        STATE["override"] = esc()
    elif how in ("right", "middle"):
        b = R if how == "right" else M
        q = pts[-1]
        mouse(QtCore.QEvent.MouseButtonPress, q, b, L | b)
        if how == "right":
            QtCore.QTimer.singleShot(400, close_popup)
            menu = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, q,
                                           page_view().viewport().mapToGlobal(q))
            QtWidgets.QApplication.sendEvent(page_view().viewport(), menu)
        for r in path(p, direction, 4, 11):
            mouse(QtCore.QEvent.MouseMove, r, QtCore.Qt.NoButton, L | b)
        mouse(QtCore.QEvent.MouseButtonRelease, q, b, L)
    last = pts[-1]
    if how or more:
        for r in (more or path(p, direction, 4, 15)):
            mouse(QtCore.QEvent.MouseMove, r, QtCore.Qt.NoButton, L)
            last = r
    mouse(QtCore.QEvent.MouseButtonRelease, last, L, QtCore.Qt.NoButton)


def judge(name, drawn, prop, undo_name):
    before, after = STATE["before"], snapshot()
    how = STATE["how"]
    if not check("%s: the drag moved it before the %s" % (name, how or "release"),
                 STATE["moved"][drawn] != before[drawn],
                 "%s -> %s" % (before[drawn], STATE["moved"][drawn])):
        return
    if how:
        changed = [k for k in before if before[k] != after[k]]
        check("%s: %s aborts -- as at the press, drawn there, nothing to undo"
              % (name, how), not changed,
              "changed %s" % [(k, before[k], after[k]) for k in changed])
        if how == "Esc":
            check("%s: Esc's shortcut override is taken" % name, STATE.get("override"))
        if how == "right":
            check("%s: no menu after the right button" % name,
                  QtWidgets.QApplication.activePopupWidget() is None
                  and not STATE.pop("menu_shown", False))
        return
    new = len(after["undo"]) - len(before["undo"])
    check("%s: a drag released leaves exactly one step, '%s', and moves it"
          % (name, undo_name),
          before[prop] != after[prop] and new == 1 and after["undo"][:1] == [undo_name],
          "%s -> %s; %d new steps, newest %s" % (before[prop], after[prop], new,
                                                 after["undo"][:3]))
    STATE["released"] = (before, after)


def judge_undo(name, prop):
    if "released" not in STATE:
        check("%s: one undo puts it back" % name, False, "no released drag to undo")
        return
    before, after = STATE.pop("released")
    if len(after["undo"]) > len(before["undo"]):
        doc().undo()
    now = snapshot()[prop]
    check("%s: one undo puts it back" % name, now == before[prop],
          "%s, was %s" % (now, before[prop]))


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
        "TransactionLogCoalesceSeconds", 0)
    d = FreeCAD.newDocument(DOC)
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makeBox(40, 20, 5).cut(
        Part.makeCylinder(5, 5, FreeCAD.Vector(20, 10, 0)))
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
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(5000)
def zoom():
    v = page_view()
    if not check("the page has its view", v is not None):
        raise RuntimeError("no page view")
    v.scale(3.0, 3.0)
    v.centerOn(QtCore.QPointF(VIEW_X * 10.0, -VIEW_Y * 10.0))
    names = doc().getObject("View").getFaceNames()
    check("the view has the plate's face and the hole's", len(names) == 2, len(names))
    doc().clearUndos()


@step(500)
def command_one_face():
    STATE["undo0"] = list(doc().UndoNames)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", "Face0")
    FreeCADGui.runCommand("TechDraw_AreaDimension")


@step(2500)
def judge_one_face():
    made = dims()
    if not check("the command makes one dimension", len(made) == 1, [o.Name for o in made]):
        raise RuntimeError("no area dimension")
    dim = made[0]
    STATE["dim"] = dim.Name
    check("of type Area, on Face0", dim.Type == "Area"
          and [(o.Name, list(s)) for o, s in dim.References2D] == [("View", ["Face0"])],
          (dim.Type, dim.References2D))
    check("its value is the net area", abs(dim.getRawValue() - NET) < 0.01, dim.getRawValue())
    text = dim.getText()
    check("its text has a squared unit", text.endswith(chr(0xB2)) or text.endswith("^2"),
          repr(text))
    undo = list(doc().UndoNames)
    check("exactly one step, 'Create Dimension'",
          undo[:1] == ["Create Dimension"] and len(undo) == len(STATE["undo0"]) + 1, undo[:3])
    check("its label is drawn", len(visible(LABEL)) == 1, len(visible(LABEL)))
    sel = [o.Name for o in FreeCADGui.Selection.getSelection(DOC)]
    note("INFO after the command: selected %s; the dimension item selected %s, its label %s"
         % (sel, items(DIMENSION)[0].isSelected(), visible(LABEL)[0].isSelected()))
    check("selected, its leader's end is shown", len(visible(HANDLE)) == 1,
          len(visible(HANDLE)))
    hx, hy = handle_local()
    cx, cy = hole_centre()
    gap = math.hypot(hx - cx, hy - cy)
    # a little inside the face, near the hole: at least 1 mm off its edge
    # (register 591: it was on the edge itself)
    check("the leader ends on the face, a little inside it, not in the hole its centre "
          "is in",
          gap >= 5.0 * SCALE + 1.0 and gap < 5.0 * SCALE + 6.0,
          "%.3f mm from the centre, the hole's radius %.1f" % (gap, 5.0 * SCALE))


@step(500)
def undo_create():
    doc().undo()


@step(1500)
def judge_undo_create():
    check("one undo takes the dimension away", dims() == [], [o.Name for o in dims()])
    doc().redo()


@step(1500)
def judge_redo_create():
    check("one redo brings it back", doc().getObject(STATE["dim"]) is not None
          and abs(area_dim().getRawValue() - NET) < 0.01)


@step(500)
def command_two_faces():
    STATE["undo0"] = list(doc().UndoNames)
    STATE["dims0"] = [o.Name for o in dims()]
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", "Face1")
    FreeCADGui.Selection.addSelection(DOC, "View", "Face0")
    FreeCADGui.runCommand("TechDraw_AreaDimension")


@step(2500)
def judge_two_faces():
    new = [o for o in dims() if o.Name not in STATE["dims0"]]
    undo = list(doc().UndoNames)
    ok = check("two faces: one dimension, on the first picked",
               len(new) == 1 and [list(s) for _o, s in new[0].References2D] == [["Face1"]],
               [(o.Name, o.References2D) for o in new])
    check("two faces: exactly one step", len(undo) == len(STATE["undo0"]) + 1, undo[:3])
    if ok:
        check("two faces: the hole's area", abs(new[0].getRawValue() - 25.0 * math.pi) < 0.01,
              new[0].getRawValue())
        doc().undo()


@step(1500)
def command_edge():
    STATE["undo0"] = list(doc().UndoNames)
    STATE["dims0"] = [o.Name for o in dims()]
    STATE.pop("modal", None)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", "Edge0")
    QtCore.QTimer.singleShot(700, close_modal)
    FreeCADGui.runCommand("TechDraw_AreaDimension")


@step(2000)
def judge_edge():
    check("an edge: a message", "modal" in STATE, STATE.get("modal"))
    check("an edge: no dimension, no step",
          [o.Name for o in dims()] == STATE["dims0"]
          and list(doc().UndoNames) == STATE["undo0"],
          ([o.Name for o in dims()], list(doc().UndoNames)[:3]))
    select_dim()


def label_point():
    return to_view(visible(LABEL)[0].sceneBoundingRect().center())


def handle_point():
    return to_view(items(HANDLE)[0].sceneBoundingRect().center())


def outward():
    """from the hole's centre to the handle, in the page view"""
    hx, hy = handle_local()
    cx, cy = hole_centre()
    d = math.hypot(hx - cx, hy - cy) or 1.0
    return QtCore.QPointF((hx - cx) / d, (hy - cy) / d)


UP = QtCore.QPointF(0.0, -1.0)
for _how in ("Esc", "right", "middle", None):
    def _go(how=_how):
        select_dim()
        gesture(label_point, UP, how)

    def _judge(how=_how):
        judge("the label", "label drawn", "XY", "Drag Dimension")

    _go.__name__ = "drag the label %s" % _how
    _judge.__name__ = "judge the label %s" % _how
    STEPS.append((800, _go))
    STEPS.append((2500, _judge))
    if _how is None:
        def _undone():
            judge_undo("the label", "XY")
        _undone.__name__ = "undo the label"
        STEPS.append((1500, _undone))

for _how in ("Esc", "right", "middle", None):
    def _go(how=_how):
        select_dim()
        gesture(handle_point, outward(), how)

    def _judge(how=_how):
        check("the handle shown for the drag", len(visible(HANDLE)) == 1)
        judge("the leader's end", "handle drawn", "leader", "Move area leader point")

    _go.__name__ = "drag the handle %s" % _how
    _judge.__name__ = "judge the handle %s" % _how
    STEPS.append((800, _go))
    STEPS.append((2500, _judge))
    if _how is None:
        def _undone():
            judge_undo("the leader's end", "leader")
        _undone.__name__ = "undo the handle"
        STEPS.append((1500, _undone))


@step(800)
def drag_into_hole():
    select_dim()
    start = handle_point()
    centre = items(DIMENSION)[0].mapToScene(
        QtCore.QPointF(hole_centre()[0] * 10.0, hole_centre()[1] * 10.0))
    target = to_view(centre)
    steps = 12
    into = [QtCore.QPoint(round(start.x() + (target.x() - start.x()) * i / steps),
                          round(start.y() + (target.y() - start.y()) * i / steps))
            for i in range(1, steps + 1)]
    away = outward()
    gesture(handle_point, away, None, more=into)


@step(2500)
def judge_into_hole():
    dim = area_dim()
    p = dim.AreaLeaderPoint
    cx, cy = hole_centre()
    gap = math.hypot(p.x - cx, p.y - cy)
    check("let go of in the hole: the end stays on the face, at the last point on it",
          dim.UseAreaLeaderPoint and gap >= 5.0 * SCALE - 0.05,
          "UseAreaLeaderPoint %s, %.3f mm from the hole's centre" % (dim.UseAreaLeaderPoint,
                                                                     gap))
    hx, hy = handle_local()
    check("and the handle drawn there", math.hypot(hx - p.x, hy - p.y) < 0.05,
          ((hx, hy), (p.x, p.y)))



def task_panel(cls):
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        if w.isVisible() and w.metaObject().className() == cls:
            return w
    return None


def press(role):
    """the task dialog's OK or Cancel, as the user presses it"""
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        button = box.button(role)
        if button is not None and button.isVisible():
            button.click()
            return True
    return False


def face_of(dim):
    return [list(s) for _o, s in dim.References2D]


@step(1500)
def repair_open():
    STATE["undo0"] = list(doc().UndoNames)
    select_dim()
    FreeCADGui.runCommand("TechDraw_DimensionRepair")


@step(2000)
def repair_with_edge():
    p = task_panel("TechDrawGui::TaskDimRepair")
    if not check("the repair panel opens", p is not None):
        raise RuntimeError("no repair panel")
    STATE.pop("modal", None)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", "Edge0")
    QtCore.QTimer.singleShot(700, close_modal)
    p.findChild(QtWidgets.QPushButton, "pbSelection").click()


@step(1500)
def repair_with_face():
    check("repair: an edge is refused, with a message", "modal" in STATE, STATE.get("modal"))
    p = task_panel("TechDrawGui::TaskDimRepair")
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", "Face1")
    p.findChild(QtWidgets.QPushButton, "pbSelection").click()
    check("repair: OK pressed", press(QtWidgets.QDialogButtonBox.Ok))


@step(2500)
def judge_repair():
    dim = area_dim()
    undo = list(doc().UndoNames)
    check("repair: on the face picked, still an area, the hole's area",
          face_of(dim) == [["Face1"]] and dim.Type == "Area"
          and abs(dim.getRawValue() - 25.0 * math.pi) < 0.01,
          (face_of(dim), dim.Type, dim.getRawValue()))
    check("repair: exactly one step, 'Repair Dimension'",
          undo[:1] == ["Repair Dimension"] and len(undo) == len(STATE["undo0"]) + 1, undo[:3])
    doc().undo()


@step(2000)
def judge_repair_undone():
    dim = area_dim()
    check("repair: one undo puts it back on Face0",
          face_of(dim) == [["Face0"]] and abs(dim.getRawValue() - NET) < 0.01,
          (face_of(dim), dim.getRawValue()))
    area_dim().ViewObject.doubleClicked()


@step(2500)
def reattach_edge():
    p = task_panel("TechDrawGui::TaskDimension")
    if not check("the dimension's panel opens", p is not None):
        raise RuntimeError("no dimension panel")
    lw = p.findChild(QtWidgets.QListWidget, "lwReferences")
    lw.setCurrentRow(0)
    button = p.findChild(QtWidgets.QPushButton, "pbReattach")
    button.click()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", "Edge0")


@step(1500)
def reattach_face():
    p = task_panel("TechDrawGui::TaskDimension")
    button = p.findChild(QtWidgets.QPushButton, "pbReattach")
    check("reattach: an edge is not taken, Reattach still down",
          face_of(area_dim()) == [["Face0"]] and button.isChecked(),
          (face_of(area_dim()), button.isChecked()))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(DOC, "View", "Face1")


@step(2000)
def reattach_ok():
    p = task_panel("TechDrawGui::TaskDimension")
    button = p.findChild(QtWidgets.QPushButton, "pbReattach")
    dim = area_dim()
    check("reattach: the face picked is taken, Reattach up again",
          face_of(dim) == [["Face1"]] and not button.isChecked(),
          (face_of(dim), button.isChecked()))
    check("reattach: OK pressed", press(QtWidgets.QDialogButtonBox.Ok))


@step(2500)
def judge_reattach():
    doc().recompute()
    dim = area_dim()
    check("reattach: kept after OK, the hole's area",
          face_of(dim) == [["Face1"]] and abs(dim.getRawValue() - 25.0 * math.pi) < 0.01,
          (face_of(dim), dim.getRawValue()))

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
                mouse(QtCore.QEvent.MouseButtonRelease, QtCore.QPoint(5, 5), L,
                      QtCore.Qt.NoButton)
            except Exception:
                pass
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
