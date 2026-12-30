"""The panel of an annotation follows the selection (register 1150)

While it is up, an annotation selected in the tree or clicked in the view is the one
it shows; several selected, or a face, leave it as it is, and so does a selection while
a pick waits. Another annotation pressed on in the view is taken at once, and dragged
once the pointer went the platform's drag distance: a press that only shook a little
moves nothing. Each one is an undo step of its own, one only looked at is none. The tree
marks the one the panel shows, and none once it is closed.
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
PMIP = App.ParamGet("User parameter:BaseApp/Preferences/Mod/PMI")
PMIP.SetInt("TextHeightDivisor", 13)   # 3.5 on the part here (1393)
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


def until(what, seconds=10):
    """Wait till it is so, however slow the machine; what it is in the end. One that came late, or
    not at all, is said, with what the panel is hidden by"""
    start = time.monotonic()
    while True:
        value = what()
        if value or time.monotonic() - start > seconds:
            break
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)
    took = time.monotonic() - start
    if took > 0.5:
        note("%s after %.1f s | %s" % ("late," if value else "NOT", took, hidden_by()))
    return value


def hidden_by():
    """Each panel of an annotation there is, and on its way up what is not shown"""
    said = []
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, "PMITaskCallout"):
        way, at = [], w
        while at is not None:
            if at.isHidden() or not at.isVisible() or not at.updatesEnabled():
                way.append("%s '%s' hidden=%s visible=%s" % (
                    at.metaObject().className(), at.objectName(), at.isHidden(), at.isVisible()))
            at = at.parentWidget()
        said.append((w.property("annotation"), way))
    edit = Gui.ActiveDocument.getInEdit() if Gui.ActiveDocument else None
    return "panels %s, in edit %s, pointer %s, focus %s" % (
        said, edit and edit.Object.Name, QtGui.QCursor.pos(),
        QtWidgets.QApplication.focusWidget())


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def shown(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def panel():
    """The annotation's panel, while it is up"""
    return shown("PMITaskCallout")


def frame_panel():
    """A tolerance's frame builder, while it is up"""
    return shown("PMITaskGeometricTolerance")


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
    if not pre or not pre.ObjectName:
        return ""
    # the object itself, or the last object of the way to it through its part
    subs = pre.SubElementNames
    way = [n for n in (subs[0].split(".") if subs else []) if n]
    return way[-1] if way and pre.Object.Document.getObject(way[-1]) else pre.Object.Name


def drag(at, by, parts=6):
    """The left button pressed on the point, the pointer taken by so many pixels in
    parts, the button let go"""
    start = pixel(at)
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


def strokes(obj):
    """Points on what is drawn of an annotation: the middles of its strokes"""
    pts = []
    for edge in obj.Presentation.Edges:
        try:
            pts.append(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        except Exception:
            pass
    return pts


def near(a, b):
    return abs(a - b) < 1e-9


class Resets:
    """How often an edit ended"""

    count = 0

    def slotResetEdit(self, vp):
        Resets.count += 1


def shows(obj):
    """Whether the panel is up and is this annotation's"""
    p = panel()
    if p is None or p.property("annotation") != obj.Name:
        return False
    name = p.findChild(QtWidgets.QLabel, "annotationLabel")
    return name is not None and name.isVisible() and name.toolTip() == obj.Label


def upper():
    return until(lambda: field(QtWidgets.QDoubleSpinBox, "upper"))


def comes(obj):
    """Whether the panel goes to this annotation"""
    return until(lambda: shows(obj))


def marks(*labels):
    """Whether the tree comes to mark these"""
    return until(lambda: marked() == sorted(labels))


def moved(a, b):
    return a.Base.distanceToPoint(b.Base) > 0.5


def tree():
    return next(t for t in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget)
                if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible())


def click_line(obj, modifier=Qt.NoModifier, double=False):
    """A click on the object's line in the tree"""
    t = tree()
    found = t.findItems(obj.Label, Qt.MatchExactly | Qt.MatchRecursive, 0)
    if not found:
        t.expandAll()
        pump(20)
        found = t.findItems(obj.Label, Qt.MatchExactly | Qt.MatchRecursive, 0)
    t.scrollToItem(found[0])
    pump(10)
    at = t.visualItemRect(found[0]).center()
    QtTest.QTest.mouseClick(t.viewport(), Qt.LeftButton, modifier, at)
    if double:
        QtTest.QTest.mouseDClick(t.viewport(), Qt.LeftButton, modifier, at)
    settle(0.4)


def marked():
    """The lines the tree marks as in edit, by their background"""
    out = []
    it = QtWidgets.QTreeWidgetItemIterator(tree())
    while it.value():
        item = it.value()
        if item.background(0).style() != Qt.NoBrush and item.text(0) not in ("Body", "PMI"):
            out.append(item.text(0))
        it += 1
    return sorted(out)


def selected():
    return sorted(s.Object.Name for s in Gui.Selection.getSelectionEx())


def spot(obj):
    """A point on the drawing of an annotation where the pointer lights it"""
    for at in strokes(obj):
        if hover(at) == obj.Name:
            return at
    return None


def tap(at, by=0, modifier=Qt.NoModifier):
    """The left button pressed on the point and let go, so many pixels on"""
    w, p = window(pixel(at))
    QtTest.QTest.mousePress(w, Qt.LeftButton, modifier, p)
    settle(0.1)
    if by:
        w, p = window(pixel(at) + QtCore.QPoint(by, 0))
        QtTest.QTest.mouseMove(w, p)
        settle(0.1)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, modifier, p)
    settle(0.5)


def camera_now():
    """Where the view looks from: without its clipping, which follows the scene"""
    node = Gui.ActiveDocument.ActiveView.getCameraNode()
    return (node.position.getValue().getValue(), node.orientation.getValue().getValue(),
            node.height.getValue())


class Pointer(QtCore.QObject):
    """Where the 3D view is told that the pointer is: at a scale that is no
    whole number the way there rounds what was sent"""

    def __init__(self, widget):
        super().__init__()
        self.at, self.widget = None, widget
        widget.installEventFilter(self)

    def eventFilter(self, _widget, event):
        if event.type() in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseMove):
            self.at = event.position()
        return False

    def close(self):
        self.widget.removeEventFilter(self)


def creep(obj, at, modifier=Qt.NoModifier):
    """Pressed on the point and taken along by single pixels: for each the way
    of the pointer, across and down, as the view is told it, and that of the
    annotation on the screen; and whether the view stood still. Quick enough
    for no long press, which the Gesture style has for its own"""
    start, was = pixel(at), pixel(obj.Plane.Base)
    camera = camera_now()
    w, p = window(start)
    pointer = Pointer(Gui.ActiveDocument.ActiveView.graphicsView().viewport())
    QtTest.QTest.mousePress(w, Qt.LeftButton, modifier, p)
    settle(0.02)
    pressed = pointer.at
    way = []
    for i in range(1, 2 * QtWidgets.QApplication.startDragDistance() + 1):
        w, p = window(start + QtCore.QPoint(i, 0))
        QtTest.QTest.mouseMove(w, p)
        settle(0.015)
        now = pixel(obj.Plane.Base)
        gone = (pointer.at - pressed).toPoint()
        way.append(((gone.x(), gone.y()), now.x() - was.x(), now.y() - was.y()))
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, modifier, p)
    settle(0.4)
    pointer.close()
    return way, camera == camera_now()


def run():
    try:
        App.Console.AttachObserver(observe)
        resets = Resets()
        Gui.addDocumentObserver(resets)
        doc = App.newDocument("PMIPanelFollows")
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        pmi = doc.addObject("PMI::AnnotationSet", "PMI")
        body.addObject(pmi)
        doc.recompute()
        solid = body.SolidBodies[0]

        def add(kind, name, points, **props):
            obj = doc.addObject("PMI::" + kind, name)
            pmi.addObject(obj)
            for key, value in props.items():
                setattr(obj, key, value)
            obj.References = [(solid, [face_at(solid.Shape, p) for p in points])]
            return obj

        width = add("Dimension", "Width", [V(0, 5, 5), V(40, 5, 5)], Type="Width")
        deep = add("Dimension", "Depth", [V(5, 0, 5), V(5, 20, 5)], Type="Width")
        text = add("Note", "Note", [V(35, 0, 5)], Text=["DEBURR"])
        doc.recompute()
        doc.clearUndos()
        view = Gui.ActiveDocument.ActiveView
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        settle(0.5)

        # ---- by the tree ----
        click_line(width)
        check("with no panel up a click opens none", panel() is None)
        double_click_object(width)
        ended = Resets.count
        check("the tree marks the one in edit", marks("Width"), marked())
        click_line(deep)
        check("the mark goes with the panel", marks("Depth"), marked())
        check("one selected in the tree is the panel's", comes(deep) and selected() == ["Depth"],
              (panel() is not None and panel().property("annotation"), selected()))
        check("the edit goes on", Resets.count == ended, Resets.count - ended)
        box_ = upper()
        box_.setFocus()
        box_.selectAll()
        QtTest.QTest.keyClicks(box_, "0.2")
        click_line(text)
        check("the next: a value typed and not confirmed is taken",
              comes(text) and near(deep.Upper.Value, 0.2), deep.Upper)
        click_line(width, Qt.ControlModifier)
        check("two selected: the panel stays", comes(text) and len(selected()) == 2, selected())
        check("and the mark with it", marks("Note"), marked())
        click_line(box)
        check("something else selected: it stays", comes(text), selected())
        click_line(deep, double=True)
        check("a double click on one is the same, and the edit goes on",
              comes(deep) and Resets.count == ended and near(upper().value(), 0.2),
              (panel() is not None and panel().property("annotation"), Resets.count - ended))
        double_click_object(deep)
        check("on the one it shows already too", comes(deep) and Resets.count == ended,
              Resets.count - ended)
        check("those only looked at are no undo step", doc.UndoCount == 1, doc.UndoNames)

        # ---- while a pick waits ----
        pick = field(QtWidgets.QPushButton, "pick0")
        pick.click()
        pump(10)
        click_line(width)
        check("while a pick waits it stays", comes(deep) and pick.isChecked())
        pick.click()
        pump(10)
        Gui.Selection.clearSelection()
        settle(0.2)

        # ---- in the view ----
        was = {o.Name: App.Placement(o.Plane) for o in (width, deep, text)}
        far = QtWidgets.QApplication.startDragDistance()
        at = spot(text)
        check("another annotation is lit under the pointer", at is not None)
        tap(at, modifier=Qt.ControlModifier)
        check("a click with Ctrl selects one: the panel is its", comes(text), selected())
        click_line(deep)
        at = spot(text)
        tap(at)
        check("a click on one: the panel is its, and it stands where it stood",
              comes(text) and not moved(text.Plane, was["Note"]),
              panel() is not None and panel().property("annotation"))
        at = strokes(width)
        for p in at:
            hover(p)
            tap(p, by=far - 3)
            if shows(width):
                break
        check("the one the edit began on is taken as well", comes(width),
              panel() is not None and panel().property("annotation"))
        check("a press that shook a little moves nothing", not moved(width.Plane, was["Width"]),
              (width.Plane.Base, was["Width"].Base))
        steps = doc.UndoCount
        at = spot(text)
        drag(at, QtCore.QPoint(30, 20))
        check("another pressed and dragged: the panel is its, and it moves",
              comes(text) and moved(text.Plane, was["Note"]),
              (text.Plane.Base, was["Note"].Base))
        check("the one before did not", not moved(width.Plane, was["Width"]))
        check("the tree marks the one taken in the view", marks("Note"), marked())
        check("the edit never ended", Resets.count == ended, Resets.count - ended)
        press(QtWidgets.QDialogButtonBox.Ok)
        settle(0.3)
        check("OK: the tree marks none", marks(), marked())
        check("OK: the drag is one undo step", doc.UndoCount == steps + 1, doc.UndoNames)
        Gui.runCommand("Std_Undo")
        settle(0.2)
        check("undone, the one dragged is back, the other keeps its value",
              not moved(text.Plane, was["Note"]) and near(deep.Upper.Value, 0.2),
              (text.Plane.Base, deep.Upper))
        click_line(width)
        check("closed, it follows nothing", panel() is None)

        # ---- Cancel ----
        doc.clearUndos()
        double_click_object(width)
        upper().setValue(0.3)
        click_line(deep)
        upper().setValue(0.4)
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)
        check("Cancel: the tree marks none", marks(), marked())
        check("Cancel takes back everything since it opened",
              near(width.Upper.Value, 0.0) and near(deep.Upper.Value, 0.2)
              and doc.UndoCount == 0, (width.Upper, deep.Upper, doc.UndoNames))

        # ---- a new one made in the panel ----
        def line_of(name):
            return tree().findItems(name, Qt.MatchExactly | Qt.MatchRecursive, 0)[0]

        fonts = {n: line_of(n).font(0).toString() for n in ("Body", "PMI", "Width")}
        double_click_object(width)
        had = set(doc.Objects)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(solid, face_at(solid.Shape, V(5, 5, 10)))
        Gui.runCommand("PMI_Note")
        settle(0.4)
        new = [o for o in doc.Objects if o not in had]
        check("a new one is the panel's, and the tree marks it",
              len(new) == 1 and comes(new[0]) and marks(new[0].Label),
              ([o.Name for o in new], marked()))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)
        check("cancelled, the tree marks none, and the lines look as before",
              marks() and fonts == {n: line_of(n).font(0).toString() for n in fonts},
              (marked(), fonts))

        # ---- how a drag begins ----
        doc.recompute()
        Gui.Selection.clearSelection()
        far = QtWidgets.QApplication.startDragDistance()
        for style in ("Gui::CADNavigationStyle", "Gui::GestureNavigationStyle"):
            view.setNavigationType(style)
            for obj, first, how in ((text, text, "the one shown"),
                                    (text, deep, "another one"),
                                    (width, width, "the one shown, a width")):
                double_click_object(first)
                Gui.Selection.clearSelection()
                settle(0.2)
                at = None
                for at in strokes(obj):
                    lit = hover(at)
                    if first is obj or lit == obj.Name:
                        break
                way, still = creep(obj, at)
                stood = [w for w in way if (w[1], w[2]) == (0, 0)]
                went = [w for w in way if (w[1], w[2]) != (0, 0)]
                name = "%s: %s" % (style[5:-15], how)
                # Gesture has a number of its own before it lets a press go on
                check(name + ": it stands for the first pixels, the platform's number",
                      stood and went
                      and all(abs(px) + abs(py) <= far + 1 for (px, py), _x, _y in stood)
                      and all(abs(px) + abs(py) >= far - 1 for (px, py), _x, _y in went),
                      (far, way))
                check(name + ": then it is under the pointer at once, and stays there",
                      went and all(abs(x - px) <= 1 and abs(y - py) <= 1
                                   for (px, py), x, y in went), went[:3])
                check(name + ": the view stands still", still)
                press(QtWidgets.QDialogButtonBox.Cancel)
                settle(0.3)
        check("nothing was reported as an error", not reported, reported[:3])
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
