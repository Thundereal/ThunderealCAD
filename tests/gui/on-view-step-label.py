"""The step label in the view's top row (docs/OnViewValueEditing.md 8.9,
register 340).

A plain drag of a handle snaps to a step N, the fine snap modifier held to
N/10. The step is shown and typed in the top row, after the edit's menu
button: "Step 1 mm (zoom)" while a length step follows the zoom, "Step 2 mm"
once typed, "Step 5 deg" for an angle; a handle with a step of its own (a
surface's weight) shows it, greyed, and takes no typing. It replaces the
coarse/fine model: the two coarse multipliers and "Default drag" are gone
from the edit's Settings.

A Pad, Length 10.3, in edit:
  - no value active: no step label;
  - Tab, the length active: "Step N mm (zoom)", N a power of ten, in the
    top row right of the menu button;
  - the view zoomed 10x out: the step is 10x;
  - a click on the label, "2", Enter: LinearDragStep is 2 and the label
    reads "Step 2 mm" (pinned);
  - "1 in" typed: LinearDragStep is 25.4, base units;
  - "0" and "-3" are refused: nothing written, the label still open; Escape
    closes it, and the edit does not take it for an Escape that cancelled
    nothing (338's status message); one that cancels nothing gets it;
  - its right click's "Follow zoom": LinearDragStep 0, "(zoom)" again;
  - emptied and Enter: the same;
  - the step pinned at 2, the length arrow dragged: every length written is
    a multiple of 2; dragged again with Shift held: every one a multiple of
    0.2, and some not of 2;
  - the edit's Settings: "Snap to the step" and the modifier are there; the
    default drag and the two coarse multipliers are not.
A Revolution, Angle 60, in edit, Tab: "Step 5" in degrees, no "(zoom)"; its
angle dragged: every angle written a multiple of 5.
A Surface network in edit, Tab, its weight active: "Step 0.05", and a click
on it opens nothing.

The test home is a throwaway one: the preferences it writes are its own.
"""
import math
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "OnViewStepLabel"
GIZMOS = "User parameter:BaseApp/Preferences/Gui/Gizmos"
V = FreeCAD.Vector

state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def viewer_widget():
    return view().graphicsView()


def gizmos():
    return FreeCAD.ParamGet(GIZMOS)


def field_text(node, name):
    value = node.getField(name).get()
    return value.getString() if hasattr(value, "getString") else str(value)


def anchored_point(root):
    """Where a label stands, in world coordinates, from its root (register
    470): its screen anchor -- the AutoZoom node after its transform --
    resolved against the view as it is now; for a label placed by its
    transform, that transform's point"""
    from pivy import coin

    transform = None
    for i in range(root.getNumChildren()):
        child = root.getChild(i)
        if transform is None and child.isOfType(coin.SoTransform.getClassTypeId()):
            transform = child
            continue
        field = child.getField("anchor") if transform is not None else None
        if field is None:
            continue
        kind = str(field.get()).strip()
        if kind == "PIXEL":
            v = child.getField("anchorPixel").getValue()
            px = (v[0], v[1])
            height = view().getSize()[1]
            x, y = int(round(px[0])), int(round(height - 1 - px[1]))
        elif kind == "POINT":
            v = child.getField("anchorPoint").getValue()
            pt = (v[0], v[1], v[2])
            v = child.getField("anchorOffset").getValue()
            off = (v[0], v[1])
            sx, sy = view().getPointOnViewport(FreeCAD.Vector(*pt))[:2]
            x, y = int(round(sx + off[0])), int(round(sy + off[1]))
        else:
            break
        return view().getPoint(x, y)
    if transform is not None:
        return FreeCAD.Vector(*transform.translation.getValue().getValue())
    return None


def step_label():
    """(text, world point) of the step label shown in the view, or None"""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setName(coin.SbName("OnViewRoot"))
    search.setInterest(coin.SoSearchAction.FIRST)
    search.apply(view().getAuxSceneGraph())
    path = search.getPath()
    if not path:
        return None
    labels = coin.SoSearchAction()
    labels.setType(coin.SoType.fromName("SoDatumLabel"))
    labels.setInterest(coin.SoSearchAction.ALL)
    labels.setSearchingAll(True)
    labels.apply(path.getTail())
    for p in labels.getPaths():
        node = p.getTail()
        if field_text(node, "datumtype") != "TEXT":
            continue
        text = field_text(node, "string").strip().strip('"')
        if not text.startswith("Step "):
            continue
        # where it stands: its anchor, or its transform's point
        return text, anchored_point(p.getNodeFromTail(1))
    return None


def step_text():
    got = step_label()
    return got[0] if got else None


def to_window(x, y):
    """A pixel of the view, y up, in the main window's coordinates: Qt's units,
    of which one is two pixels on a screen of twice the resolution"""
    width, height = view().getSize()
    w = viewer_widget()
    ratio = w.devicePixelRatioF()
    local = QtCore.QPoint(int(round(x / ratio)), int(round((height - 1 - y) / ratio)))
    g = w.viewport().mapToGlobal(local) if hasattr(w, "viewport") else w.mapToGlobal(local)
    return mw().mapFromGlobal(g)


def label_pixel():
    got = step_label()
    if not got or got[1] is None:
        return None
    return view().getPointOnViewport(got[1])


def click_label(button=Qt.LeftButton):
    at = label_pixel()
    if at is None:
        return False
    win = mw().windowHandle()
    p = to_window(*at)
    QtTest.QTest.mouseMove(win, p)
    pump(10)
    QtTest.QTest.mousePress(win, button, Qt.NoModifier, p)
    pump(5)
    QtTest.QTest.mouseRelease(win, button, Qt.NoModifier, p)
    pump(30)
    return True


def right_click_label():
    """Its menu opened by posted mouse events, which with_menu()'s loop brings."""
    at = label_pixel()
    if at is None:
        return False
    win = mw().windowHandle()
    p = to_window(*at)
    for kind, button, held in ((QtCore.QEvent.MouseMove, Qt.NoButton, Qt.NoButton),
                               (QtCore.QEvent.MouseButtonPress, Qt.RightButton, Qt.RightButton),
                               (QtCore.QEvent.MouseButtonRelease, Qt.RightButton, Qt.NoButton)):
        QtCore.QCoreApplication.postEvent(win, QtGui.QMouseEvent(
            kind, QtCore.QPointF(p), QtCore.QPointF(p), QtCore.QPointF(win.mapToGlobal(p)),
            button, held, Qt.NoModifier))
    return True


def open_box():
    w = QtWidgets.QApplication.focusWidget()
    return w if w is not None and w.metaObject().className() == "Gui::QuantitySpinBox" else None


def type_step(text):
    """Into the open step label: all of it replaced by `text`, then Enter.
    The box, or None when none was open."""
    box = open_box()
    if box is None:
        return None
    QtTest.QTest.keyClick(box, Qt.Key_A, Qt.ControlModifier)
    pump(3)
    if text:
        QtTest.QTest.keyClicks(box, text)
    else:
        QtTest.QTest.keyClick(box, Qt.Key_Backspace)
    pump(5)
    note("INFO typed %r: the box reads %r" % (text, box.text()))
    QtTest.QTest.keyClick(box, Qt.Key_Return)
    pump(30)
    return box


def real_key(widget, k):
    QtTest.QTest.keyPress(widget, k, Qt.NoModifier)
    pump(5)
    target = QtWidgets.QApplication.focusWidget() or widget
    QtTest.QTest.keyRelease(target, k, Qt.NoModifier)
    pump(10)


def key(k):
    viewer_widget().setFocus()
    pump(3)
    real_key(viewer_widget(), k)


def shown_menu():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMenu) and w.isVisible():
            return w
    return None


def with_menu(open_it, handler):
    """open_it() opens the menu; handler(menu) runs on it from a timer and
    closes it unless it returns False. Returns what handler returned.

    Waited for in a loop of Qt's and not in pump(): on the Mac a menu's own loop
    entered from beneath processEvents() at times runs no timers, so that the
    answer never came and the row stood (1198). A user's click has no such call
    beneath it."""
    seen = {"result": None, "done": False, "over": False}
    loop = QtCore.QEventLoop()

    def answer():
        if seen["over"]:
            return
        w = shown_menu()
        if w is None:
            QtCore.QTimer.singleShot(100, answer)
            return
        try:
            seen["result"] = handler(w)
        except Exception:
            note("ABORT in menu " + traceback.format_exc().replace("\n", " | "))
        seen["done"] = True
        if w.isVisible():
            w.close()
        loop.quit()

    limit = QtCore.QTimer()
    limit.setSingleShot(True)
    limit.timeout.connect(loop.quit)
    limit.start(6000)
    QtCore.QTimer.singleShot(300, answer)
    open_it()
    if not seen["done"]:
        loop.exec()
    seen["over"] = True
    limit.stop()
    pump(40)
    return seen["result"]


def action(menu, text):
    for a in menu.actions():
        if a.text().replace("&", "") == text:
            return a
    return None


def menu_button():
    for w in mw().findChildren(QtWidgets.QWidget, "OnViewMenuButton"):
        if w.isVisible():
            return w
    return None


def step_number(text):
    """The number of "Step 2 mm (zoom)"; None if there is none"""
    got = re.match(r"Step (-?[0-9.,]+)", text or "")
    return float(got.group(1).replace(",", "")) if got else None


def multiple(value, step):
    return abs(value / step - round(value / step)) < 1e-6


def move(win, q, modifiers):
    """A move of the pointer with `modifiers` held: QTest's move carries none"""
    if modifiers == Qt.NoModifier:
        QtTest.QTest.mouseMove(win, q)
        return
    local = QtCore.QPointF(q)
    glob = QtCore.QPointF(mw().mapToGlobal(q))
    ev = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, local, local, glob, Qt.NoButton,
                           Qt.LeftButton, modifiers)
    QtWidgets.QApplication.sendEvent(win, ev)


def dragger_at(x, y, kind):
    from pivy import coin

    rm = view().getViewer().getSoRenderManager()
    a = coin.SoRayPickAction(rm.getViewportRegion())
    a.setPoint(coin.SbVec2s(int(x), int(y)))
    a.setRadius(1)
    a.apply(rm.getSceneGraph())
    picked = a.getPickedPoint()
    if picked is None:
        return False
    path = picked.getPath()
    return any(path.getNode(i).getTypeId().getName().getString().endswith(kind)
               for i in range(path.getLength()))


def arrow_pixel(top):
    """A pixel of the pad's length arrow on its axis (x 5, y 5), above `top`"""
    for z in [top + 0.5 + 0.25 * k for k in range(60)]:
        x, y = view().getPointOnViewport(V(5, 5, z))
        for dx in (0, -1, 1, -2, 2):
            if dragger_at(x + dx, y, "LinearDraggerContainer"):
                return (x + dx, y)
    return None


def axis_point_under(pixel):
    best = None
    z = -20.0
    while z <= 60.0:
        x, y = view().getPointOnViewport(V(5, 5, z))
        d = (x - pixel[0]) ** 2 + (y - pixel[1]) ** 2
        if best is None or d < best[0]:
            best = (d, z)
        z += 0.01
    return best[1]


def drag_length(pad, modifiers, travel=5.0, moves=15):
    """The pad's arrow pulled up its axis by `travel` mm in `moves` moves;
    the lengths written after each move"""
    arrow = arrow_pixel(pad.Length.Value)
    if arrow is None:
        return None
    z0 = axis_point_under(arrow)
    win = mw().windowHandle()
    p = to_window(*arrow)
    QtTest.QTest.mouseMove(win, p)
    pump(5)
    QtTest.QTest.mousePress(win, Qt.LeftButton, modifiers, p)
    pump(5)
    lengths = []
    q = p
    for k in range(1, moves + 1):
        x, y = view().getPointOnViewport(V(5, 5, z0 + travel * k / moves))
        q = to_window(x, y)
        move(win, q, modifiers)
        pump(8)
        lengths.append(round(pad.Length.Value, 6))
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, modifiers, q)
    pump(60)
    QtTest.QTest.mouseMove(win, to_window(5, 5))
    pump(20)
    return lengths


def no_active():
    key(Qt.Key_Tab)
    key(Qt.Key_Escape)


def pad_part():
    doc = FreeCAD.newDocument(DOC)
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    pts = [V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0)]
    sk.addGeometry([Part.LineSegment(pts[i], pts[(i + 1) % 4]) for i in range(4)], False)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sk
    pad.Length = 10.3
    doc.recompute()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    view().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump()
    gdoc = FreeCADGui.getDocument(DOC)
    gdoc.setEdit(pad, 0)
    pump(100)
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(40)

    no_active()
    check("no value active: no step label", step_text() is None, step_text())

    key(Qt.Key_Tab)
    pump(20)
    text = step_text()
    n = step_number(text) if text else None
    note("INFO the length active: %r" % text)
    check("the length active: 'Step N mm (zoom)', N a power of ten",
          bool(text) and text.endswith("mm (zoom)") and n is not None and n > 0
          and multiple(math.log10(n), 1.0), text)

    btn = menu_button()
    at = label_pixel()
    if btn is not None and at is not None:
        centre = btn.mapToGlobal(QtCore.QPoint(btn.width() // 2, btn.height() // 2))
        label = mw().mapToGlobal(to_window(*at))
        check("... in the top row, right of the menu button",
              label.x() > centre.x() + btn.width() // 2
              and abs(label.y() - centre.y()) <= btn.height(),
              ((label.x(), label.y()), (centre.x(), centre.y()), btn.width()))
    else:
        check("... in the top row, right of the menu button", False, (btn, at))

    cam = view().getCameraNode()
    cam.scaleHeight(10.0)
    pump(40)
    far = step_number(step_text() or "")
    cam.scaleHeight(0.1)
    pump(40)
    back = step_number(step_text() or "")
    check("following the zoom: 10x further out the step is 10x, and back again",
          n is not None and far is not None and abs(far - 10 * n) < 1e-9 * max(1, far)
          and back == n, (n, far, back))

    # typed: pinned, in base units
    click_label()
    typed = type_step("2") is not None
    check("a click on it, '2', Enter: LinearDragStep 2, 'Step 2 mm', pinned",
          typed is not None and gizmos().GetFloat("LinearDragStep", -1) == 2.0
          and step_text() == "Step 2 mm", (typed, gizmos().GetFloat("LinearDragStep", -1),
                                           step_text()))
    click_label()
    type_step("1 in")
    check("'1 in' typed: LinearDragStep is 25.4, in mm",
          abs(gizmos().GetFloat("LinearDragStep", -1) - 25.4) < 1e-9,
          (gizmos().GetFloat("LinearDragStep", -1), step_text()))

    click_label()
    refused = []
    for bad in ("0", "-3"):
        type_step(bad)
        refused.append((bad, gizmos().GetFloat("LinearDragStep", -1), open_box() is not None))
    check("'0' and '-3' refused: nothing written, the label still open",
          all(abs(v - 25.4) < 1e-9 and still for _, v, still in refused), refused)
    box = open_box()
    said = []
    mw().statusBar().messageChanged.connect(said.append)
    if box is not None:
        QtTest.QTest.keyClick(box, Qt.Key_Escape)
        pump(30)
    check("... Escape closes it", open_box() is None and step_text() is not None
          and "25.4" in step_text(), step_text())
    check("... and that Escape cancelled something: the edit does not say Esc ends nothing "
          "(338)", not [m for m in said if "Esc does not end" in m], said)
    # the control: an Escape that cancels nothing does say so -- the first
    # puts the active value down
    del said[:]
    for _ in range(3):
        key(Qt.Key_Escape)
        if [m for m in said if "Esc does not end" in m]:
            break
    mw().statusBar().messageChanged.disconnect(said.append)
    check("... where an Escape cancels nothing, the edit says so",
          bool([m for m in said if "Esc does not end" in m]), said)
    key(Qt.Key_Tab)  # the length active again

    def follow(menu):
        a = action(menu, "Follow zoom")
        names = [x.text().replace("&", "") for x in menu.actions() if x.text()]
        if a is not None and a.isEnabled():
            a.trigger()
        return names

    names = with_menu(right_click_label, follow)
    check("its right click offers 'Follow zoom', which unpins it",
          names is not None and "Follow zoom" in names
          and gizmos().GetFloat("LinearDragStep", -1) == 0.0
          and (step_text() or "").endswith("(zoom)"),
          (names, gizmos().GetFloat("LinearDragStep", -1), step_text()))

    click_label()
    type_step("2")
    click_label()
    type_step("")
    check("emptied and Enter: following the zoom again",
          gizmos().GetFloat("LinearDragStep", -1) == 0.0
          and (step_text() or "").endswith("(zoom)"),
          (gizmos().GetFloat("LinearDragStep", -1), step_text()))

    click_label()
    type_step("2")
    plain = drag_length(pad, Qt.NoModifier)
    note("INFO plain drag from 10.3, step 2: %s" % plain)
    moved = [v for v in (plain or []) if abs(v - 10.3) > 1e-6]
    check("the step pinned at 2, a plain drag writes multiples of 2",
          bool(moved) and all(multiple(v, 2.0) for v in moved), plain)
    fine = drag_length(pad, Qt.ShiftModifier)
    note("INFO Shift drag: %s" % fine)
    check("... with Shift held, multiples of 0.2, not all of 2",
          bool(fine) and all(multiple(v, 0.2) for v in fine)
          and any(not multiple(v, 2.0) for v in fine), fine)

    def settings(menu):
        sub = None
        for a in menu.actions():
            if a.menu() is not None and a.text().replace("&", "") == "Settings":
                sub = a.menu()
        if sub is None:
            return None
        found = {}
        for name in ("OnViewSettingEnableCoarseSnap", "OnViewSettingFineSnapModifier",
                     "OnViewSettingDefaultCoarseDragBehavior",
                     "OnViewSettingCoarseLinearSnapMultiplier",
                     "OnViewSettingCoarseRotationSnapMultiplier"):
            w = sub.findChild(QtWidgets.QWidget, name)
            found[name] = None if w is None else (w.text() if hasattr(w, "text") else True)
        return found

    found = with_menu(lambda: QtTest.QTest.mouseClick(menu_button(), Qt.LeftButton),
                      settings) if menu_button() else None
    check("the edit's Settings: 'Snap to the step' and the modifier; no default drag, no "
          "coarse multipliers",
          found is not None
          and found["OnViewSettingEnableCoarseSnap"] == "Snap to the step"
          and found["OnViewSettingFineSnapModifier"] is not None
          and found["OnViewSettingDefaultCoarseDragBehavior"] is None
          and found["OnViewSettingCoarseLinearSnapMultiplier"] is None
          and found["OnViewSettingCoarseRotationSnapMultiplier"] is None, found)

    gdoc.resetEdit()
    pump(40)
    FreeCAD.closeDocument(DOC)
    pump(20)


def rotation_handle_pixel():
    # Coarse first, then closely about what that found: every other pixel of a
    # large view is a million picks, a quarter of an hour
    def scan(x0, x1, y0, y1, step):
        return [(x, y) for y in range(max(0, y0), min(h, y1), step)
                for x in range(max(0, x0), min(w, x1), step)
                if dragger_at(x, y, "RotationDraggerContainer")]

    w, h = view().getSize()
    step = int(8 * viewer_widget().devicePixelRatioF())
    hits = scan(0, w, 0, h, step)
    if hits:
        xs, ys = [p[0] for p in hits], [p[1] for p in hits]
        hits = scan(min(xs) - step, max(xs) + step, min(ys) - step, max(ys) + step, 2)
    return (hits[len(hits) // 2] if hits else None), len(hits)


def revolution_part():
    doc = FreeCAD.newDocument(DOC)
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    pts = [V(5, 0, 0), V(10, 0, 0), V(10, 10, 0), V(5, 10, 0)]
    sk.addGeometry([Part.LineSegment(pts[i], pts[(i + 1) % 4]) for i in range(4)], False)
    rev = body.newObject("PartDesign::Revolution", "Revolution")
    rev.Profile = sk
    rev.ReferenceAxis = (sk, ["V_Axis"])
    rev.Angle = 60
    doc.recompute()
    v = FreeCADGui.activeDocument().activeView()
    v.setCameraType("Orthographic")
    v.viewFront()
    gdoc = FreeCADGui.getDocument(DOC)
    gdoc.setEdit(rev, 0)
    pump(100)
    cam = view().getCameraNode()
    cam.position.setValue(0, -100, 0)
    cam.height.setValue(25.0)
    pump(40)
    no_active()
    key(Qt.Key_Tab)
    pump(20)
    text = step_text() or ""
    note("INFO the angle active: %r" % text)
    check("the angle active: 'Step 5' in degrees, not following the zoom",
          text.startswith("Step 5") and step_number(text) == 5.0 and "(zoom)" not in text
          and "mm" not in text, text)

    handle, found = rotation_handle_pixel()
    if not check("the angle's handle is found", handle is not None, found):
        gdoc.resetEdit()
        FreeCAD.closeDocument(DOC)
        return
    cx, cy = view().getPointOnViewport(V(0, 0, 0))
    radius = math.hypot(handle[0] - cx, handle[1] - cy)
    start = math.atan2(handle[1] - cy, handle[0] - cx)
    profile = view().getPointOnViewport(V(10, 5, 0))
    toward = 1.0 if math.atan2(profile[1] - cy, profile[0] - cx) > start else -1.0
    win = mw().windowHandle()
    p = to_window(*handle)
    QtTest.QTest.mouseMove(win, p)
    pump(5)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(5)
    angles = []
    q = p
    for k in range(1, 6):
        a = start + toward * math.radians(3 * k)
        q = to_window(cx + radius * math.cos(a), cy + radius * math.sin(a))
        QtTest.QTest.mouseMove(win, q)
        pump(8)
        angles.append(round(rev.Angle.Value, 6))
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, q)
    pump(60)
    note("INFO angle drag from 60: %s" % angles)
    check("its angle dragged: every angle written a multiple of 5, and it moved",
          any(abs(a - 60) > 1e-6 for a in angles) and all(multiple(a, 5.0) for a in angles),
          angles)
    gdoc.resetEdit()
    pump(40)
    FreeCAD.closeDocument(DOC)
    pump(20)


def f(u, v):
    return V(10 * u, 10 * v, 2 * math.sin(math.pi * u) * math.sin(math.pi * v) + u)


def curve(alongU, fixed):
    c = Part.BSplineCurve()
    c.interpolate([f(t / 4, fixed) if alongU else f(fixed, t / 4) for t in range(5)])
    return c


def surface_part():
    FreeCADGui.activateWorkbench("SurfaceWorkbench")
    pump(50)
    doc = FreeCAD.newDocument(DOC)
    feats = []
    for prefix, alongU in (("p", True), ("g", False)):
        for i, fixed in enumerate((0, 0.5, 1)):
            o = doc.addObject("Part::Feature", "%s%d" % (prefix, i))
            o.Shape = curve(alongU, fixed).toShape()
            feats.append(o)
    n = doc.addObject("Surface::Network", "Net")
    n.Profiles = [(o, "Edge1") for o in feats[:3]]
    n.Guides = [(o, "Edge1") for o in feats[3:]]
    doc.recompute()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    view().viewIsometric()
    pump(30)
    gdoc = FreeCADGui.getDocument(DOC)
    gdoc.setEdit(n, 0)
    pump(80)
    no_active()
    key(Qt.Key_Tab)
    pump(20)
    text = step_text() or ""
    note("INFO a surface's weight active: %r" % text)
    check("a surface's weight active: its own step, 'Step 0.05'",
          step_number(text) == 0.05 and "(zoom)" not in text, text)
    before = gizmos().GetFloat("LinearDragStep", -1)
    click_label()
    check("... a click on it opens nothing and writes nothing",
          open_box() is None and gizmos().GetFloat("LinearDragStep", -1) == before,
          (open_box(), before, gizmos().GetFloat("LinearDragStep", -1)))
    gdoc.resetEdit()
    pump(40)
    FreeCAD.closeDocument(DOC)
    pump(20)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        g = gizmos()
        g.SetBool("EnableCoarseSnap", True)
        g.SetBool("DelayedGizmoUpdate", False)
        g.SetInt("FineSnapModifier", 0x02000000)
        g.RemFloat("LinearDragStep")
        g.RemFloat("AngularDragStep")
        mw().showMaximized()
        mw().activateWindow()
        pump(20)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        pump(30)
        for part in (pad_part, revolution_part, surface_part):
            try:
                part()
            except Exception:
                note("ABORT %s: %s" % (part.__name__,
                                       traceback.format_exc().replace("\n", " | ")))
                for name in list(FreeCAD.listDocuments().keys()):
                    try:
                        FreeCADGui.getDocument(name).resetEdit()
                    except Exception:
                        pass
                    FreeCAD.closeDocument(name)
                pump(20)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
            pump()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


class Starter(QtCore.QObject):
    """Calls run() from a posted event, so that the row stands in no timer's
    callback while its menus are open: with_menu() answers from timers (1198)."""

    def event(self, e):
        if e.type() != QtCore.QEvent.User:
            return QtCore.QObject.event(self, e)
        run()
        return True


STARTER = Starter()
QtCore.QTimer.singleShot(
    3000, lambda: QtCore.QCoreApplication.postEvent(STARTER, QtCore.QEvent(QtCore.QEvent.User)))
