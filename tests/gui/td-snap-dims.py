"""A dragged dimension text snaps to its line's middle and into line with parallel dimensions (540).

A port of upstream's dimension snapping (ebd237ea9c and before): the text
of a straight dimension (Distance, X, Y) dragged near the line through its
dimension's middle lands on it, within 40 percent of the stacking distance
(7 mm); then, against a parallel straight dimension of the same view, in
line with its text (within 20 percent) or exactly one stacking distance
from it. Each dimension has Allow Snap, set from the preference Snap
Dimensions when it is made; Alt places freely; only a mouse drag snaps.
Esc and a right press put it back at the press (docs/DragAbort.md); a
release is one "Drag Dimension" step.

A box 20 mm a side, its top view at (150, 120), scale 1.5; DimA, a
horizontal distance over the top edge, DimB over the bottom edge, both
20 mm (30 on the page): their middle is X 0. State only:
  - DimA's text at X 2, dragged 2 mm up: X lands on 0, Y 2 mm higher; one
    "Drag Dimension" step; one undo puts it back;
  - the same with Alt held, and with DimA's Allow Snap off: X stays 2;
  - DimB's text 1 mm off DimA's line, dragged sideways: its Y lands on
    DimA's; 0.8 mm beyond one stacking distance: lands exactly 7 mm away;
  - DimA's X set to 2 by a script: stays 2;
  - Snap Dimensions off: a new dimension's Allow Snap is off; on: on;
  - Esc, and a right press, after a snap: X/Y and the drawn place as at
    the press, nothing to undo, no menu;
  - Allow Snap off, saved and opened again: still off.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SnapDims"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
HAD = GEN.GetBool("PageRendererVg", False)
DIMS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions")
HAD_SNAPDIMS = DIMS.GetBool("SnapDimensions", True)
ALT = QtCore.Qt.AltModifier
NOMOD = QtCore.Qt.NoModifier
REZ = 10.0
UT = QtWidgets.QGraphicsItem.UserType
LABEL = UT + 107
VIEW_TYPES = (UT + 101, UT + 102, UT + 108, UT + 110, UT + 113, UT + 120, UT + 121)
STEPS = []
STATE = {}
L = QtCore.Qt.LeftButton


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


def mouse(kind, pos, button, buttons, mods=QtCore.Qt.NoModifier):
    vp = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(vp.mapToGlobal(pos)),
                           button, buttons, mods)
    QtWidgets.QApplication.sendEvent(vp, ev)


def esc():
    """as the shortcut map sends it: the override, then the key, to the
    widget with the focus"""
    w = QtWidgets.QApplication.focusWidget() or page_view()
    over = QtGui.QKeyEvent(QtCore.QEvent.ShortcutOverride, QtCore.Qt.Key_Escape,
                           QtCore.Qt.NoModifier)
    over.ignore()
    QtWidgets.QApplication.sendEvent(w, over)
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))


def close_popup():
    popup = QtWidgets.QApplication.activePopupWidget()
    if popup is not None:
        STATE["menu_shown"] = True
        popup.close()




def settle(seconds):
    end = QtCore.QDeadlineTimer(int(seconds * 1000))
    while not end.hasExpired():
        QtWidgets.QApplication.processEvents()


def allow(name):
    return getattr(dim(name).ViewObject, "AllowSnap", None)


def set_allow(name, value):
    try:
        dim(name).ViewObject.AllowSnap = value
    except Exception as e:
        note("INFO no Allow Snap on %s: %s" % (name, e))


def dim(name):
    return doc().getObject(name)


def dxy(name):
    o = dim(name)
    return (round(float(o.X.Value), 3), round(float(o.Y.Value), 3))


def label_of(name):
    """the dimension's text item: the label nearest where its X/Y put it"""
    v, o = dim("View"), dim(name)
    want = QtCore.QPointF((v.X.Value + o.X.Value) * REZ, -(v.Y.Value + o.Y.Value) * REZ)
    best = None
    for it in page_view().scene().items():
        if it.type() != LABEL:
            continue
        c = it.sceneBoundingRect().center()
        d = abs(c.x() - want.x()) + abs(c.y() - want.y())
        if best is None or d < best[0]:
            best = (d, it)
    return best[1] if best else None


def drawn(name):
    it = label_of(name)
    return (round(it.scenePos().x(), 1), round(it.scenePos().y(), 1))


def press_on(name):
    it = label_of(name)
    c = it.sceneBoundingRect().center()
    page_view().centerOn(c)
    QtWidgets.QApplication.processEvents()
    return it, page_view().mapFromScene(c)


def drag_label(name, dx_px, dy_px, mods=NOMOD, count=10):
    FreeCADGui.Selection.clearSelection()
    it, p = press_on(name)
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L, mods)
    g = page_view().scene().mouseGrabberItem()
    q = p
    for i in range(1, count + 1):
        q = QtCore.QPoint(p.x() + dx_px * i // count, p.y() + dy_px * i // count)
        mouse(QtCore.QEvent.MouseMove, q, QtCore.Qt.NoButton, L, mods)
    note("INFO grabber %s (the label: %s)" % (g.type() - UT if g is not None else None,
                                              g is not None and ptr(g) == ptr(it)))
    mouse(QtCore.QEvent.MouseButtonRelease, q, L, QtCore.Qt.NoButton, mods)


def put(name, x, y):
    o = dim(name)
    o.X, o.Y = x, y
    doc().recompute()


def undo_names():
    return list(doc().UndoNames)


@step(1000)
def make():
    import TechDrawGui  # noqa: F401
    GEN.SetBool("PageRendererVg", False)
    DIMS.SetBool("SnapDimensions", True)
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
        "TransactionLogCoalesceSeconds", 0)
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 20
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    v = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [box]
    v.Direction = FreeCAD.Vector(0, 0, 1)
    v.ScaleType = "Custom"
    v.Scale = 1.5
    v.X, v.Y = 150, 120
    d.recompute()
    gdoc().getObject("Page").show()


@step(4000)
def make_dims():
    d = doc()
    v = dim("View")
    pts = []
    i = 0
    while True:
        try:
            p = v.getVertexByIndex(i).Point
        except Exception:
            break
        pts.append((i, round(p.x, 3), round(p.y, 3)))
        i += 1
    note("INFO vertices %s" % pts)
    ys = sorted({y for _, _, y in pts})
    top = [n for n, _, y in pts if y == ys[-1]][:2]
    bottom = [n for n, _, y in pts if y == ys[0]][:2]
    for name, pair, y in (("DimA", top, 25.0), ("DimB", bottom, -26.0)):
        o = d.addObject("TechDraw::DrawViewDimension", name)
        o.Type = "DistanceX"
        o.References2D = [(v, ["Vertex%d" % pair[0], "Vertex%d" % pair[1]])]
        dim("Page").addView(o)
        o.X, o.Y = 2.0, y
    d.recompute()
    d.UndoMode = 1


@step(3000)
def ready():
    gv = page_view()
    if not check("the page has its view", gv is not None):
        raise RuntimeError("no page view")
    gv.resetTransform()
    gv.scale(1.0, 1.0)
    gv.centerOn(QtCore.QPointF(150 * REZ, -120 * REZ))
    doc().clearUndos()
    check("both dimensions measure the box's 20 mm and have their text on the page",
          all(abs(dim(n).getRawValue() - 20.0) < 1e-6 for n in ("DimA", "DimB"))
          and label_of("DimA") is not None and label_of("DimB") is not None,
          [dim(n).getRawValue() for n in ("DimA", "DimB")])
    check("a new dimension snaps: Allow Snap on (Snap Dimensions on)",
          allow("DimA") is True, allow("DimA"))


# 1. to the middle
@step(500)
def drag_mid():
    STATE["b"] = (dxy("DimA"), undo_names())
    drag_label("DimA", 0, -20)


@step(1500)
def judge_mid():
    (x0, y0), u0 = STATE["b"]
    x1, y1 = dxy("DimA")
    check("DimA's text dragged 2 mm up from X 2: X lands on the middle (0)",
          abs(x1) < 0.01 and abs((y1 - y0) - 2.0) < 0.05, "%s -> %s" % ((x0, y0), (x1, y1)))
    u = undo_names()
    check("one undo step, 'Drag Dimension'",
          len(u) == len(u0) + 1 and u[:1] == ["Drag Dimension"], u[:2])
    doc().undo()


@step(1500)
def judge_mid_undo():
    check("one undo puts DimA back exactly", dxy("DimA") == STATE["b"][0],
          "%s, was %s" % (dxy("DimA"), STATE["b"][0]))


@step(500)
def drag_alt():
    drag_label("DimA", 0, -20, mods=ALT)


@step(1500)
def judge_alt():
    check("with Alt held: X stays 2", abs(dxy("DimA")[0] - 2.0) < 0.01, dxy("DimA"))
    doc().undo()


@step(1000)
def drag_no_allow():
    set_allow("DimA", False)
    drag_label("DimA", 0, -20)


@step(1500)
def judge_no_allow():
    check("DimA's Allow Snap off: X stays 2", abs(dxy("DimA")[0] - 2.0) < 0.01, dxy("DimA"))
    doc().undo()
    set_allow("DimA", True)


# 2. against a parallel dimension
@step(1000)
def drag_chain():
    put("DimB", 0.0, 26.0)


@step(1000)
def drag_chain2():
    drag_label("DimB", 10, 0)


@step(1500)
def judge_chain():
    check("DimB's text 1 mm off DimA's line, dragged sideways: Y lands on DimA's (25)",
          abs(dxy("DimB")[1] - dxy("DimA")[1]) < 0.01, (dxy("DimA"), dxy("DimB")))
    put("DimB", 0.0, 32.8)


@step(1000)
def drag_stack():
    drag_label("DimB", 10, 0)


@step(1500)
def judge_stack():
    check("DimB's text 0.8 mm beyond one stacking distance: lands exactly 7 mm from "
          "DimA's (32)", abs(dxy("DimB")[1] - (dxy("DimA")[1] + 7.0)) < 0.01,
          (dxy("DimA"), dxy("DimB")))
    put("DimB", 0.0, -26.0)


# 3. typed
@step(1000)
def typed():
    put("DimA", 1.5, 25.0)


@step(1500)
def judge_typed():
    check("DimA's X set to 1.5 by a script: stays 1.5", dxy("DimA") == (1.5, 25.0), dxy("DimA"))
    put("DimA", 2.0, 25.0)


# 4. the preference
@step(1000)
def pref_off():
    DIMS.SetBool("SnapDimensions", False)
    o = doc().addObject("TechDraw::DrawViewDimension", "DimC")
    o.Type = "DistanceX"
    o.References2D = dim("DimA").References2D
    dim("Page").addView(o)
    DIMS.SetBool("SnapDimensions", True)
    p = doc().addObject("TechDraw::DrawViewDimension", "DimD")
    p.Type = "DistanceX"
    p.References2D = dim("DimA").References2D
    dim("Page").addView(p)
    doc().recompute()


@step(2000)
def judge_pref():
    check("Snap Dimensions off: a new dimension's Allow Snap is off; on: on",
          allow("DimC") is False and allow("DimD") is True, (allow("DimC"), allow("DimD")))
    for n in ("DimC", "DimD"):
        doc().removeObject(n)
    doc().recompute()


# 5. abort after a snap
def abort_after_snap(how):
    doc().recompute()
    path = os.path.join(OUT, DOC + ".FCStd")
    if not doc().FileName:
        doc().saveAs(path)
    gdoc().save()
    STATE["before"] = {"xy": dxy("DimA"), "drawn": drawn("DimA"), "undo": undo_names(),
                       "touched": sorted(o.Name for o in doc().Objects if "Touched" in o.State),
                       "modified": gdoc().Modified}
    FreeCADGui.Selection.clearSelection()
    it, p = press_on("DimA")
    x0 = it.scenePos().x()
    mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
    mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
    for i in range(1, 11):
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x(), p.y() - 2 * i), QtCore.Qt.NoButton, L)
    STATE["mid"] = round((it.scenePos().x() - x0) / REZ, 2)
    q = QtCore.QPoint(p.x(), p.y() - 20)
    if how == "Esc":
        esc()
    else:
        R = QtCore.Qt.RightButton
        mouse(QtCore.QEvent.MouseButtonPress, q, R, L | R)
        QtCore.QTimer.singleShot(400, close_popup)
        menu = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, q,
                                       page_view().viewport().mapToGlobal(q))
        QtWidgets.QApplication.sendEvent(page_view().viewport(), menu)
        mouse(QtCore.QEvent.MouseButtonRelease, q, R, L)
    for i in range(11, 15):
        mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(p.x(), p.y() - 2 * i), QtCore.Qt.NoButton, L)
    mouse(QtCore.QEvent.MouseButtonRelease, QtCore.QPoint(p.x(), p.y() - 28), L,
          QtCore.Qt.NoButton)


def judge_abort(how):
    before = STATE["before"]
    after = {"xy": dxy("DimA"), "drawn": drawn("DimA"), "undo": undo_names(),
             "touched": sorted(o.Name for o in doc().Objects if "Touched" in o.State),
             "modified": gdoc().Modified}
    check("%s after a snap: the drag had moved the text 2 mm left, onto the middle" % how,
          abs(STATE["mid"] + 2.0) < 0.3, STATE["mid"])
    changed = [(k, before[k], after[k]) for k in before if before[k] != after[k]]
    check("%s after a snap aborts: X/Y and the drawn place as at the press, nothing to "
          "undo, nothing touched, not modified" % how, not changed, changed)
    if how == "right":
        check("no menu after the right button",
              QtWidgets.QApplication.activePopupWidget() is None
              and not STATE.pop("menu_shown", False))


@step(1000)
def esc_after_snap():
    abort_after_snap("Esc")


@step(1500)
def judge_esc_after_snap():
    judge_abort("Esc")


@step(1000)
def right_after_snap():
    abort_after_snap("right")


@step(1500)
def judge_right_after_snap():
    judge_abort("right")


# 6. saved
@step(1000)
def save_reopen():
    set_allow("DimB", False)
    doc().save()
    path = doc().FileName
    FreeCAD.closeDocument(DOC)
    STATE["path"] = path


@step(1500)
def reopen():
    FreeCAD.openDocument(STATE["path"])


@step(3000)
def judge_reopen():
    check("Allow Snap off, saved and opened again: still off; DimA's still on",
          allow("DimB") is False and allow("DimA") is True, (allow("DimA"), allow("DimB")))


def finish():
    GEN.SetBool("PageRendererVg", HAD)
    DIMS.SetBool("SnapDimensions", HAD_SNAPDIMS)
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
