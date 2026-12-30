"""An annotation dragged with its panel up: where to press, and where its value goes.

A PartDesign Body -- a 40 x 20 x 10 box with two through holes -- and its
width, a dimension with a line from side to side. What is checked:

  - with the panel up the pointer over the annotation's strokes is the one
    that moves things, and an arrow beside them, over the part, before the
    panel is up and after it is closed: the annotation is not lit under the
    pointer while it is edited, so the pointer says where to press;
  - dragged along its own line, the dimension's value goes along the line
    under the pointer; its line and the lines to the sides stay;
  - dragged past an arrow, the value stands beside the sides and the line
    is drawn on to under it;
  - its automatic position ticked again, the value is back in the middle;
    Cancel puts all back;
  - let go over a face, an edge, another annotation or the view's border,
    the drag is over: the annotation does not go on following the pointer
    with no button down, and nothing is selected by the release (register
    1111); the same after a click, and after Esc or a right click in the
    middle of a drag; one undo step; a click on a face selects it after;
  - a right click opens the view's menu on the strokes as beside them;
  - in the Gesture navigation style, where a left drag turns the view, one
    that starts on the annotation's strokes moves the annotation and the
    view stays; beside them the view turns as ever;
  - an annotation of a STEP file, drawn as the file drew it: a click leaves
    it so; dragged, it is drawn from what it says with the middle of its
    text under the pointer, not a frame's width aside; Cancel puts the
    file's drawing back.

  scripts/gui-test.sh tests/gui/pmi-drag.py /tmp/pmi-drag
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector
state = {"done": False}
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def pick(doc, body, tip, *points):
    Gui.Selection.clearSelection()
    for p in points:
        Gui.Selection.addSelection(doc.Name, body.Name, "%s.%s" % (tip.Name, face_at(tip.Shape, p)))
    pump(5)


def newest(doc, type_id):
    objs = [o for o in doc.Objects if o.TypeId == type_id]
    return objs[-1] if objs else None


def shown(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def panel():
    """The annotation's panel, while it is up"""
    return shown("PMITaskCallout")


def field(kind, name):
    p = panel()
    return p.findChild(kind, name) if p is not None else None


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(20)
            return True
    return False


def escape(target, modifier=Qt.NoModifier):
    """Esc, or Shift+Esc, typed with the keys going to target"""
    target.setFocus()
    if modifier == Qt.NoModifier:
        for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                     QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(
                target, QtGui.QKeyEvent(kind, Qt.Key_Escape, Qt.NoModifier))
    else:
        QtTest.QTest.keyClick(target, Qt.Key_Escape, modifier)
    pump(40)


def double_click_object(obj):
    """What the tree does on a double click"""
    done = obj.ViewObject.doubleClicked()
    pump(20)
    return done


def port():
    return [
        w
        for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
        if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()
    ][0]


def pixel(at):
    ratio = port().devicePixelRatioF()
    return QtCore.QPoint(*viewport_point(Gui.ActiveDocument.ActiveView, at, ratio))


def window(p):
    main = Gui.getMainWindow()
    # the desktop's own pointer stays where it is
    return main.windowHandle(), main.mapFromGlobal(port().mapToGlobal(p))


def hover(at):
    """The pointer comes to the point; the object lit there"""
    p = pixel(at)
    QtTest.QTest.mouseMove(*window(p + QtCore.QPoint(3, 0)))
    settle(0.3)
    QtTest.QTest.mouseMove(*window(p))
    settle(0.3)
    pre = Gui.Selection.getPreselection()
    if not pre or not pre.Object:
        return ""
    # the object itself, or the last object of the way to it through its part
    subs = pre.SubElementNames
    way = [n for n in (subs[0].split(".") if subs else []) if n]
    return way[-1] if way and pre.Object.Document.getObject(way[-1]) else pre.Object.Name


def near(a, b):
    return abs(a - b) < 1e-9


def off_by(a, b):
    """How many pixels two points of the view are apart"""
    return max(abs(a.x() - b.x()), abs(a.y() - b.y()))


def move_to(p):
    """The pointer comes to a pixel of the 3D view"""
    QtTest.QTest.mouseMove(*window(p + QtCore.QPoint(3, 0)))
    settle(0.2)
    QtTest.QTest.mouseMove(*window(p))
    settle(0.3)


def cursor():
    """The shape of the pointer over the 3D view"""
    return port().cursor().shape()


def drag_from(start, by, parts=6):
    """The left button pressed on a pixel of the 3D view, the pointer taken by so
    many pixels in parts, the button let go"""
    QtTest.QTest.mouseMove(*window(start + QtCore.QPoint(2, 0)))
    settle(0.2)
    w, p = window(start)
    QtTest.QTest.mouseMove(w, p)
    settle(0.2)
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.1)
    for i in range(1, parts + 1):
        w, p = window(start + QtCore.QPoint(by.x() * i // parts, by.y() * i // parts))
        QtTest.QTest.mouseMove(w, p)
        settle(0.1)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.5)


def value_strokes(dim):
    """Points on the strokes of a dimension's value: their middles"""
    pts = []
    for edge in dim.Presentation.childShapes()[1].Edges:
        try:
            pts.append(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        except Exception:
            pass
    return pts


def value_at(dim):
    """Where along x the middle of a dimension's value is drawn"""
    pts = [v.Point for v in dim.Presentation.childShapes()[1].Vertexes]
    return (min(p.x for p in pts) + max(p.x for p in pts)) / 2


def line_of(dim):
    """From where to where along x a dimension's line is drawn: the longest of its
    strokes along x"""
    best = None
    for edge in dim.Presentation.childShapes()[0].Edges:
        if len(edge.Vertexes) != 2:
            continue
        a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
        if abs(a.y - b.y) > 1e-6 or abs(a.z - b.z) > 1e-6:
            continue
        if best is None or abs(a.x - b.x) > best[1] - best[0]:
            best = (round(min(a.x, b.x), 6), round(max(a.x, b.x), 6))
    return best


def answer_menu(text, tries=50):
    """The entry of that text in the context menu that is up is chosen; the
    menu is closed if it has none. What was found is in state["menu"]. A menu
    may be slow to come, and one that nobody closes would hold the run"""
    menu = QtWidgets.QApplication.activePopupWidget()
    if not isinstance(menu, QtWidgets.QMenu):
        state["menu"] = "no menu"
        if tries:
            QtCore.QTimer.singleShot(200, lambda: answer_menu(text, tries - 1))
        return
    chosen = None
    for action in menu.actions():
        if action.text().replace("&", "").split("\t")[0] == text:
            chosen = action
    if chosen is not None and chosen.isVisible() and chosen.isEnabled():
        state["menu"] = "chosen"
        menu.setActiveAction(chosen)
        QtTest.QTest.keyClick(menu, Qt.Key_Return)
    else:
        state["menu"] = "no entry: %s" % [a.text() for a in menu.actions()][:12]
        menu.close()


def right_click(p):
    """The right button pressed and let go on a pixel of the 3D view"""
    move_to(p)
    w, at = window(p)
    QtTest.QTest.mousePress(w, Qt.RightButton, Qt.NoModifier, at)
    settle(0.1)
    QtTest.QTest.mouseRelease(w, Qt.RightButton, Qt.NoModifier, at)
    settle(1.2)


def inside(p):
    """Whether a pixel is well inside the 3D view"""
    return port().rect().adjusted(20, 20, -20, -20).contains(p)


def strokes(obj):
    """Points on what is drawn of an annotation: the middles of its strokes"""
    pts = []
    for edge in obj.Presentation.Edges:
        try:
            pts.append(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        except Exception:
            pass
    return pts


def run():
    try:
        App.Console.AttachObserver(observe)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        pump(30)
        doc = App.newDocument("PMIDrag")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        holes = []
        for name, x, r in (("HoleA", 10, 3), ("HoleB", 30, 4)):
            hole = body.newObjectAt("PartDesign::SubtractiveCylinder", name)
            hole.Radius, hole.Height = r, 10
            hole.Placement = App.Placement(V(x, 10, 0), App.Rotation())
            holes.append(hole)
        tip = holes[-1]
        doc.recompute()
        # as the commands leave a body: its last feature shown, the ones before not
        for feature in (box, holes[0]):
            feature.Visibility = False
        Gui.activateWorkbench("PMIWorkbench")
        pump(30)
        pick(doc, body, tip, V(0, 5, 5), V(40, 5, 5))
        Gui.runCommand("PMI_Dimension")
        pump(20)
        width = newest(doc, "PMI::Dimension")
        press(QtWidgets.QDialogButtonBox.Ok)
        pick(doc, body, tip, V(2, 2, 10))
        Gui.runCommand("PMI_GeometricTolerance")
        pump(20)
        flat = newest(doc, "PMI::GeometricTolerance")
        press(QtWidgets.QDialogButtonBox.Ok)
        Gui.Selection.clearSelection()
        view = Gui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewTop()
        view.fitAll()
        # room beside the part for a value taken past an arrow
        camera = view.getCameraNode()
        camera.height.setValue(camera.height.getValue() * 1.8)
        settle(0.8)
        ok = check("the part has its width, the value in the middle of its line",
                   width is not None and flat is not None and width.Type == "Width"
                   and near(width.Nominal.Value, 40)
                   and width.AutoPlace and abs(value_at(width) - 20) < 0.5
                   and line_of(width) == (0.0, 40.0),
                   width and (width.Type, width.Nominal, width.AutoPlace, value_at(width),
                              line_of(width)))
        if not ok:
            return
        along = width.Plane.Rotation.multVec(V(1, 0, 0))
        first = (width.Plane, value_at(width))
        steps = doc.UndoCount

        # ---- where to press: the pointer's shape ----
        at = value_strokes(width)[0]
        beside = QtCore.QPoint(60, port().height() - 80)
        move_to(pixel(at))
        check("before its panel is up the pointer over it is an arrow",
              cursor() == Qt.ArrowCursor, cursor())
        double_click_object(width)
        check("its panel is up", panel() is not None)
        move_to(pixel(at))
        check("with its panel up, the pointer over its strokes is the one that moves things",
              cursor() == Qt.SizeAllCursor, cursor())
        move_to(beside)
        check("beside them it is an arrow", cursor() == Qt.ArrowCursor, cursor())
        move_to(pixel(V(20, 3, 10)))
        check("and over the part", cursor() == Qt.ArrowCursor, cursor())

        # ---- the right button stays the menu's ----
        for where, name in ((beside, "beside it"), (pixel(at), "on its strokes")):
            state["menu"] = "not asked"
            QtCore.QTimer.singleShot(700, lambda: answer_menu("no such entry"))
            right_click(where)
            check("a right click %s opens the view's menu" % name,
                  state["menu"].startswith("no entry"), state["menu"])
        move_to(pixel(at))
        check("and after it the pointer over the strokes moves things again",
              panel() is not None and cursor() == Qt.SizeAllCursor, cursor())

        # ---- along its own line ----
        there = pixel(at)
        by = pixel(at + along * 8) - there
        drag_from(there, by)
        moved = width.Plane.Base - first[0].Base
        check("dragged along its own line, its place goes along the line",
              abs(moved.dot(along) - 8) < 0.5 and (moved - along * moved.dot(along)).Length < 0.3,
              (moved, width.Plane))
        check("and its value with it, under the pointer",
              moved.Length > 1 and abs(value_at(width) - first[1] - moved.x) < 1e-6
              and off_by(pixel(at + moved), there + by) <= 2,
              (value_at(width), first[1], moved, pixel(at + moved), there + by))
        check("its line stays from side to side", line_of(width) == (0.0, 40.0), line_of(width))
        box_ = field(QtWidgets.QCheckBox, "autoPlace")
        check("its automatic position is off, as after any drag",
              not width.AutoPlace and box_ is not None and not box_.isChecked(),
              (width.AutoPlace, box_ is not None and box_.isChecked()))

        # ---- past an arrow ----
        grip = value_strokes(width)[0]
        there = pixel(grip)
        by = pixel(grip + along * 22) - there
        if check("there is room in the view beside the part", inside(there + by), there + by):
            was = width.Plane
            drag_from(there, by)
            moved = width.Plane.Base - was.Base
            span = line_of(width)
            check("dragged on past an arrow, its value stands beside the sides",
                  moved.Length > 1 and value_at(width) > 44
                  and abs(value_at(width) - first[1] - (width.Plane.Base.x - first[0].Base.x))
                  < 1e-6,
                  (value_at(width), moved, width.Plane.Base))
            check("and its line is drawn on to under it",
                  span is not None and span[0] == 0.0 and span[1] >= value_at(width), span)

        # ---- automatic again, and Cancel ----
        if box_ is not None:
            box_.click()
            pump(20)
        check("its automatic position ticked again, the value is back in the middle",
              width.AutoPlace and abs(value_at(width) - first[1]) < 1e-6
              and line_of(width) == (0.0, 40.0),
              (width.AutoPlace, value_at(width), line_of(width)))
        grip = value_strokes(width)[0]
        there = pixel(grip)
        drag_from(there, pixel(grip + along * 6) - there)
        check("dragged once more it is where the pointer took it",
              abs(value_at(width) - first[1] - 6) < 0.5, value_at(width))
        move_to(pixel(value_strokes(width)[0]))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)
        check("Cancel puts it back where it was, automatic, no undo step",
              panel() is None and width.Plane.isSame(first[0], 1e-9) and width.AutoPlace
              and abs(value_at(width) - first[1]) < 1e-6 and doc.UndoCount == steps,
              (width.Plane, width.AutoPlace, value_at(width), steps, doc.UndoCount))
        move_to(pixel(value_strokes(width)[0]) + QtCore.QPoint(1, 0))
        check("its panel closed, the pointer over it is an arrow again",
              cursor() == Qt.ArrowCursor, cursor())

        # ---- let go over what the view would select (1111) ----
        def selected():
            return [(x.ObjectName, x.SubElementNames) for x in Gui.Selection.getSelectionEx("", 0)]

        def follows(there):
            """Whether the width goes on with the pointer, no button down"""
            was = width.Plane
            move_to(there + QtCore.QPoint(30, 45))
            move_to(there + QtCore.QPoint(-25, 70))
            return not width.Plane.isSame(was, 1e-9)

        Gui.Selection.clearSelection()
        steps = doc.UndoCount
        double_click_object(width)
        check("its panel is up again", panel() is not None)
        for name, target in (("a face", pixel(V(20, 6, 10))), ("an edge", pixel(V(22, 0, 10))),
                             ("another annotation", pixel(strokes(flat)[0])),
                             ("the view's border", QtCore.QPoint(port().width() + 25, 150))):
            grip = value_strokes(width)[0]
            there = pixel(grip)
            was = width.Plane
            Gui.Selection.clearSelection()
            drag_from(there, target - there)
            moved = not width.Plane.isSame(was, 1e-6)
            picked = selected()
            check("let go over %s, the drag is over: nothing follows the pointer" % name,
                  moved and not follows(target), (moved, was.Base, width.Plane.Base))
            check("and nothing is selected by it", not picked and not selected(),
                  (picked, selected()))
        box_ = field(QtWidgets.QCheckBox, "autoPlace")
        check("the panel shows its automatic position off",
              not width.AutoPlace and box_ is not None and not box_.isChecked(),
              (width.AutoPlace, box_ is not None and box_.isChecked()))
        dropped = width.Plane
        press(QtWidgets.QDialogButtonBox.Ok)
        settle(0.3)
        check("OK keeps where it was let go, one undo step for all of it",
              panel() is None and width.Plane.isSame(dropped, 1e-9)
              and doc.UndoCount == steps + 1, (width.Plane.Base, steps, doc.UndoCount))
        doc.undo()
        pump(20)
        check("undone, it is back", width.Plane.isSame(first[0], 1e-9) and width.AutoPlace,
              (width.Plane.Base, width.AutoPlace))

        # a click on its strokes, Esc and the right button in the middle of a drag
        double_click_object(width)
        grip = value_strokes(width)[0]
        there = pixel(grip)
        w, p = window(there)
        QtTest.QTest.mouseMove(w, p)
        settle(0.2)
        QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
        QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
        settle(0.4)
        check("a click on its strokes: nothing follows the pointer after it",
              panel() is not None and not follows(there), width.Plane.Base)
        for name, key in (("the right button pressed and let go", None), ("Esc typed", "esc")):
            if panel() is None:
                double_click_object(width)
            grip = value_strokes(width)[0]
            there = pixel(grip)
            was = width.Plane
            w, p = window(there)
            QtTest.QTest.mouseMove(w, p)
            settle(0.2)
            QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
            for i in (1, 2, 3):
                w, p = window(there + QtCore.QPoint(12 * i, 9 * i))
                QtTest.QTest.mouseMove(w, p)
                settle(0.1)
            if key:
                escape(port())
            else:
                state["menu"] = "not asked"
                QtCore.QTimer.singleShot(500, lambda: answer_menu("no such entry"))
                QtTest.QTest.mousePress(w, Qt.RightButton, Qt.NoModifier, p)
                settle(0.1)
                QtTest.QTest.mouseRelease(w, Qt.RightButton, Qt.NoModifier, p)
                settle(0.9)
            w, p = window(there + QtCore.QPoint(48, 36))
            QtTest.QTest.mouseMove(w, p)
            settle(0.1)
            QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
            settle(0.5)
            check("%s in the middle of a drag: nothing follows the pointer after it" % name,
                  not follows(there + QtCore.QPoint(48, 36)),
                  (was.Base, width.Plane.Base, panel() is not None, state.get("menu")))
        if panel() is not None:
            press(QtWidgets.QDialogButtonBox.Cancel)
            settle(0.3)
        Gui.Selection.clearSelection()
        w, p = window(pixel(V(20, 6, 10)))
        QtTest.QTest.mouseMove(w, p)
        settle(0.4)
        QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
        settle(0.1)
        QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
        settle(0.5)
        check("after all that a click on a face selects it as before",
              len(selected()) == 1 and "Face" in str(selected()), selected())
        Gui.Selection.clearSelection()
        if not width.Plane.isSame(first[0], 1e-9):
            width.AutoPlace = True
            doc.recompute()
            pump(10)

        # ---- the Gesture style: a left drag turns the view ----
        style = view.getNavigationType()
        view.setNavigationType("Gui::GestureNavigationStyle")
        settle(0.5)
        Gui.Selection.clearSelection()
        double_click_object(width)
        check("in the Gesture style its panel is up", panel() is not None,
              view.getNavigationType())
        grip = value_strokes(width)[0]
        there = pixel(grip)
        move_to(there)
        check("there too the pointer over its strokes is the one that moves things",
              cursor() == Qt.SizeAllCursor, cursor())
        was, turned = width.Plane, view.getCameraOrientation()
        drag_from(there, QtCore.QPoint(40, -30))
        moved = width.Plane.Base - was.Base
        check("a left drag that starts on its strokes moves it",
              moved.Length > 1 and off_by(pixel(grip + moved), there + QtCore.QPoint(40, -30)) <= 2,
              (moved, pixel(grip + moved), there))
        check("and the view is not turned",
              view.getCameraOrientation().isSame(turned, 1e-9),
              (view.getCameraOrientation(), turned))
        was = width.Plane
        drag_from(beside, QtCore.QPoint(90, -50))
        check("a left drag beside them turns the view as ever, and moves nothing",
              not view.getCameraOrientation().isSame(turned, 1e-6)
              and width.Plane.isSame(was, 1e-9),
              (view.getCameraOrientation(), turned, width.Plane))
        press(QtWidgets.QDialogButtonBox.Ok)
        settle(0.3)
        check("OK keeps the place, one undo step",
              panel() is None and not width.Plane.isSame(first[0], 1e-6) and not width.AutoPlace
              and doc.UndoCount == steps + 1,
              (width.Plane, width.AutoPlace, steps, doc.UndoCount))
        view.setNavigationType(style)
        view.viewTop()
        settle(0.5)
        move_to(pixel(value_strokes(width)[0]))
        check("and the pointer over it is an arrow, its panel closed",
              cursor() == Qt.ArrowCursor, cursor())
        App.closeDocument(doc.Name)
        pump(20)

        # ---- an annotation of a STEP file, drawn as the file drew it ----
        import ImportGui
        import PMI
        import PMITests

        ok, why = PMI.stepExchange()
        path = os.path.join(os.path.dirname(PMITests.__file__), "data",
                            "nist_ctc_01_asme1_ap242-e1.stp")
        if check("the STEP file and its reader are there", ok and os.path.exists(path),
                 (ok, why, path)):
            doc = App.newDocument("PMIDragStep")
            ImportGui.insert(path, doc.Name)
            doc.recompute()
            pump(30)
            frames = [o for o in doc.Objects if o.TypeId == "PMI::GeometricTolerance"
                      and o.UseImported and not o.ImportedGraphic.isNull()]
            frame = frames[0] if frames else None
            if check("it has a tolerance drawn as the file drew it", frame is not None,
                     [o.Name for o in doc.Objects if o.TypeId.startswith("PMI::")][:6]):
                view = Gui.ActiveDocument.ActiveView
                view.setCameraType("Orthographic")
                view.setCameraOrientation(frame.Plane.Rotation)
                Gui.Selection.clearSelection()
                Gui.Selection.addSelection(frame)
                pump(10)
                Gui.SendMsgToActiveView("ViewSelection")
                camera = view.getCameraNode()
                camera.height.setValue(camera.height.getValue() * 4)
                Gui.Selection.clearSelection()
                settle(0.8)
                steps = doc.UndoCount
                first = (frame.Plane, frame.Presentation.BoundBox)
                grip = None
                for p in strokes(frame):
                    if hover(p) == frame.Name:
                        grip = p
                        break
                double_click_object(frame)
                check("its panel is up, a stroke of it found",
                      panel() is not None and grip is not None, grip)
                if grip is not None:
                    there = pixel(grip)
                    w, p = window(there)
                    QtTest.QTest.mouseMove(w, p)
                    settle(0.2)
                    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
                    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
                    settle(0.4)
                    check("a click on it without a drag leaves the file's drawing",
                          frame.UseImported and frame.Plane.isSame(first[0], 1e-9),
                          (frame.UseImported, frame.Plane))
                    by = QtCore.QPoint(50, 30)
                    drag_from(there, by)
                    text = frame.UprightAt[0] if frame.UprightAt else None
                    check("dragged, it is drawn from what it says",
                          not frame.UseImported and text is not None, frame.UseImported)
                    if text is not None:
                        check("with the middle of its text under the pointer: no jump aside",
                              off_by(pixel(frame.Plane.multVec(text)), there + by) <= 2,
                              (pixel(frame.Plane.multVec(text)), there + by,
                               pixel(frame.Plane.Base)))
                    press(QtWidgets.QDialogButtonBox.Cancel)
                    settle(0.3)
                    now = frame.Presentation.BoundBox
                    check("Cancel puts the file's drawing back where it was, no undo step",
                          frame.UseImported and frame.Plane.isSame(first[0], 1e-9)
                          and abs(now.XMin - first[1].XMin) < 1e-6
                          and abs(now.YMax - first[1].YMax) < 1e-6
                          and doc.UndoCount == steps,
                          (frame.UseImported, frame.Plane, now, steps, doc.UndoCount))
        check("nothing reported as an error", not reported, reported[:3])
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        App.Console.DetachObserver(observe)
    except Exception:
        pass
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def close_modals():
    # A command that refuses shows a message box, which would hang the run:
    # it is closed and said
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
