"""No Esc cancels a TechDraw view's making; Edit > Stop does (563, 567).

Esc while a part view was being made in the background -- the second or so
after a recompute -- cancelled the making through the progress bar, and the
view stayed blank, frame and label only, until it was made again: its
drawing was taken away when the making began and nothing put it back. An
Esc that aborted a drag of another view in that second cancelled it too.
The user, 2026-12-16: "I don't think ESC should cancel techdraw background
calculation [...] Let's add a command to cancel the job", and then "agree
ctrl+shift+r is good, ctrl+z cancel and undo, esc no longer cancels": the
one command Std_Stop stops it.

Part views of a box, View (80, 150) and Other (220, 150). Claims:
  - Box longer, recompute, Esc at once: nothing is cancelled -- View is
    drawn anew (wider), not touched, no warning;
  - Box longer, recompute, then Other dragged and the drag aborted by Esc at
    once: Other is back at its place, and View's making ran on (drawn anew,
    no warning);
  - Box longer, recompute: Edit > Stop is enabled while View is being
    made, and run at once it stops the making: View is drawn with
    its drawing from before (its width unchanged, not blank), says the
    update was cancelled (its warning, the tool tip's), and is touched; the
    next recompute draws it anew, the warning gone; with nothing being made
    the command is disabled.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "MakingCancel"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
REZ = 10.0
UT = QtWidgets.QGraphicsItem.UserType
VIEW_TYPES = (UT + 101, UT + 102, UT + 110, UT + 113, UT + 120)
L = QtCore.Qt.LeftButton
STEPS = []
STATE = {}


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def doc():
    return FreeCAD.getDocument(DOC)


def gdoc():
    return FreeCADGui.getDocument(DOC)


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def ptr(it):
    return shiboken6.getCppPointer(it)[0]


def xy(name):
    o = doc().getObject(name)
    return (round(o.X.Value, 6), round(o.Y.Value, 6))


def scene_origin(name):
    o = doc().getObject(name)
    x, y = o.X.Value, o.Y.Value
    if o.isDerivedFrom("TechDraw::DrawProjGroupItem"):
        for p in o.InList:
            if p.isDerivedFrom("TechDraw::DrawProjGroup"):
                x, y = x + p.X.Value, y + p.Y.Value
    return QtCore.QPointF(x * REZ, -y * REZ)


def view_item(name):
    o = doc().getObject(name)
    if o.isDerivedFrom("TechDraw::DrawProjGroupItem"):
        # its group's part view child: the front at the group's origin, the
        # top off it. Found by the group, not by X/Y: the group places its
        # items itself on a recompute (seen: the top drawn 4 mm off its Y)
        groups = [it for it in page_view().scene().items() if it.type() == UT + 113]
        if len(groups) != 1:
            return None
        kids = [c for c in groups[0].childItems() if c.type() == UT + 102]
        at_origin = [c for c in kids if abs(c.pos().x()) + abs(c.pos().y()) < 1.0]
        off = [c for c in kids if abs(c.pos().x()) + abs(c.pos().y()) >= 1.0]
        pick = at_origin if o.Type == "Front" else off
        return pick[0] if len(pick) == 1 else None
    want = scene_origin(name)
    kinds = VIEW_TYPES
    best = None
    for it in page_view().scene().items():
        if it.type() not in kinds:
            continue
        d = it.scenePos() - want
        dist = abs(d.x()) + abs(d.y())
        if dist < 1.0 and (best is None or best[0] > dist):
            best = (dist, it)
    return best[1] if best else None


def presses(p):
    """the item a press at scene point p goes to: the topmost selectable
    one the page view's own hit test finds there"""
    gv = page_view()
    for it in gv.items(gv.mapFromScene(p)):
        try:
            if it.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable:
                return it
        except RuntimeError:
            continue
    return None


def press_point(item):
    """a point where a press goes to the item: on its frame's line first,
    then anywhere inside"""
    r = item.sceneBoundingRect()
    n = 24
    inset = 4.0
    cands = []
    for i in range(1, n):
        x = r.left() + r.width() * i / n
        y = r.top() + r.height() * i / n
        cands += [QtCore.QPointF(x, r.top() + inset), QtCore.QPointF(x, r.bottom() - inset),
                  QtCore.QPointF(r.left() + inset, y), QtCore.QPointF(r.right() - inset, y)]
    for i in range(1, n):
        for j in range(1, n):
            cands.append(QtCore.QPointF(r.left() + r.width() * i / n,
                                        r.top() + r.height() * j / n))
    for p in cands:
        hit = presses(p)
        if hit is not None and ptr(hit) == ptr(item):
            return p
    return None


def mouse(kind, pos, button, buttons):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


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
    return over.isAccepted(), w.metaObject().className()


def close_popup():
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        STATE["menu_shown"] = True
        popup.close()


def select_only(names):
    FreeCADGui.Selection.clearSelection()
    for n in names:
        FreeCADGui.Selection.addSelection(doc().getObject(n))


def box_view(d, page, box, name, x, y):
    v = d.addObject("TechDraw::DrawViewPart", name)
    page.addView(v)
    v.Source = [box]
    v.Direction = FreeCAD.Vector(0, 0, 1)
    v.ScaleType = "Custom"
    v.Scale = 1.5
    v.X, v.Y = x, y
    return v


def drawn(name):
    """the view's item: its child count and width -- a blank one has its
    frame and label alone"""
    it = view_item(name)
    if it is None:
        return None
    return {"children": len(it.childItems()), "width": round(it.boundingRect().width(), 1)}


def warnings(name):
    return list(doc().getObject(name).LateWarnings)


def touched(name):
    return "Touched" in doc().getObject(name).State


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 20
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    box_view(d, page, box, "View", 80, 150)
    box_view(d, page, box, "Other", 220, 150)
    d.recompute()
    gdoc().getObject("Page").ShowFrames = True
    gdoc().getObject("Page").show()


@step(5000)
def ready():
    gv = page_view()
    if not check("the page has its view", gv is not None):
        raise RuntimeError("no page view")
    gv.resetTransform()
    gv.scale(1.0, 1.0)
    gv.centerOn(QtCore.QPointF(150 * REZ, -150 * REZ))
    d = drawn("View")
    check("View is drawn", d is not None and d["children"] > 3, d)
    check("Other is drawn", drawn("Other") is not None and drawn("Other")["children"] > 3,
          drawn("Other"))


# 1. Esc during the making: nothing cancelled
@step(500)
def esc_during_making():
    select_only([])
    STATE["before"] = drawn("View")
    doc().getObject("Box").Length = 26
    doc().recompute()
    STATE["running"] = stop_active()
    esc()


@step(3000)
def judge_esc():
    d = drawn("View")
    w = warnings("View")
    note("INFO View before %s, now %s; a making ran at the Esc: %s"
         % (STATE["before"], d, STATE["running"]))
    check("a making ran when Esc came (Stop enabled)", STATE["running"],
          STATE["running"])
    check("Esc cancelled nothing: View is drawn anew (wider)",
          d is not None and d["children"] > 3 and d["width"] > STATE["before"]["width"] + 10,
          (STATE["before"], d))
    check("... with no warning, and not touched",
          not any("cancelled" in x for x in w) and not touched("View"), (w, touched("View")))


# 2. an Esc a drag abort takes, during the making
@step(500)
def drag_esc_during_making():
    select_only([])
    STATE["before"] = drawn("View")
    STATE["other"] = xy("Other")
    doc().getObject("Box").Length = 32
    doc().recompute()
    it = view_item("Other")
    p = page_view().mapFromScene(press_point(it))
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    for i in range(1, 6):
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x() - 6 * i, p.y()), QtCore.Qt.NoButton, L)
    STATE["moved"] = xy("Other")
    esc()
    mouse(QtCore.QEvent.MouseButtonRelease, QtCore.QPoint(p.x() - 30, p.y()), L,
          QtCore.Qt.NoButton)


@step(3000)
def judge_drag_esc():
    d = drawn("View")
    w = warnings("View")
    check("the drag had moved Other", STATE["moved"] != STATE["other"],
          (STATE["other"], STATE["moved"]))
    check("Esc aborted the drag: Other back at its place", xy("Other") == STATE["other"],
          (STATE["other"], xy("Other")))
    check("the Esc did nothing else: View's making ran on, drawn anew (wider), no warning",
          d is not None and d["children"] > 3 and d["width"] > STATE["before"]["width"] + 10
          and not any("cancelled" in x for x in w), (STATE["before"], d, w))


# 3. Edit > Stop during the making
def stop_command():
    """the command, or None where it does not exist"""
    try:
        return FreeCADGui.Command.get("Std_Stop")
    except Exception:
        return None


def stop_active():
    cmd = stop_command()
    return cmd.isActive() if cmd is not None else None


@step(500)
def stop_during_making():
    select_only([])
    STATE["idle"] = stop_active()
    STATE["before"] = drawn("View")
    doc().getObject("Box").Length = 38
    doc().recompute()
    STATE["running"] = stop_active()
    if stop_command() is not None:
        FreeCADGui.runCommand("Std_Stop")
    STATE["after_stop"] = stop_active()


@step(3000)
def judge_stop():
    d = drawn("View")
    w = warnings("View")
    note("INFO View before %s, now %s" % (STATE["before"], d))
    check("there is the command Stop (Std_Stop)", stop_command() is not None)
    check("Stop is disabled with nothing being made", STATE["idle"] is False,
          STATE["idle"])
    check("... enabled while View is being made", STATE["running"])
    check("... and disabled once it has stopped it", STATE["after_stop"] is False,
          STATE["after_stop"])
    check("View says the update was cancelled (%s)" % w, any("cancelled" in x for x in w), w)
    check("View is drawn, not blank, with its drawing from before (width unchanged)",
          d is not None and d["children"] > 3
          and abs(d["width"] - STATE["before"]["width"]) < 0.5, (STATE["before"], d))
    check("View is touched, for the next recompute to make it", touched("View"))


@step(500)
def recompute_after_stop():
    doc().recompute()


@step(3000)
def judge_recompute_after_stop():
    d = drawn("View")
    check("the next recompute draws View anew (wider), and the warning is gone",
          d is not None and d["children"] > 3 and d["width"] > STATE["before"]["width"] + 10
          and not warnings("View"), (d, warnings("View")))
    check("... and View is no longer touched", not touched("View"))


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
