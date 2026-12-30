"""An annotation in edit is lit and selected as any other (register 1240)

The user: "when a pmi dimension is in edit, it cannot be selected"; "when not in
edit, select or preselect it will highlight the dimension togenter with the associated
edge. but when in edit, it highlights a face together with the dimension". The view
passed over the one in edit and took what lies behind it. What is checked, on a length
dimension on one edge of a box, drawn over the box's face, for a box that is a part of
its own, as the user's was, and for one in a Body:

  - out of edit the pointer on its strokes lights it, and a click selects it;
  - with its panel up the same: it is lit and no face behind it, a click selects it,
    moves nothing, and is no undo step;
  - with Ctrl it is added to what is selected, and taken out;
  - its line in the tree selects it, and the panel stays;
  - pressed and dragged it moves, and that selects nothing;
  - while a Pick button waits the pointer on its strokes lights the face behind, in a
    Body too, where the view comes to it by another way than the edit (register 1243);
  - the panel gone on to another one, both are lit and selected in the view.

Then the Body linked twice in a part, the annotation of one of the two in edit:

  - while its Pick waits the face behind that one is lit, and the other instance's
    annotation is lit itself as before: the same object, and not the one in edit.

  scripts/gui-test.sh tests/gui/pmi-select-in-edit.py /tmp/pmi-select-in-edit
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
import PMI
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


def shows(obj):
    """Whether the panel is up and is this annotation's"""
    p = panel()
    if p is None or p.property("annotation") != obj.Name:
        return False
    name = p.findChild(QtWidgets.QLabel, "annotationLabel")
    return name is not None and name.isVisible() and name.toolTip() == obj.Label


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


def lit():
    """The object lit in the view, the last of the way to it, and the element"""
    pre = Gui.Selection.getPreselection()
    if not pre or not pre.ObjectName:
        return "", ""
    subs = pre.SubElementNames
    way = subs[0].split(".") if subs else [""]
    names = [n for n in way[:-1] if n]
    return (names[-1] if names else pre.ObjectName), way[-1]


def over(at):
    """What the pointer on the point lights"""
    hover(at)
    return lit()


def claims(kind):
    """On a PartDesign Body, which has the annotations in it, or on a part, beside
    which they stand: the view comes to them by another way there"""

    def check(name, cond, detail=""):
        return globals()["check"](kind + ": " + name, cond, detail)

    doc = App.newDocument("PMISelectInEdit")
    doc.UndoMode = 1
    if kind == "a Body":
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    else:
        body = box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    pmi = PMI.getSet(body)
    doc.recompute()
    solid = body.SolidBodies[0] if kind == "a Body" else box

    def edge_at(point):
        for i, edge in enumerate(solid.Shape.Edges):
            if edge.distToShape(Part.Vertex(point))[0] < 1e-6:
                return "Edge%d" % (i + 1)
        raise AssertionError("no edge at %s" % point)

    def add(name, elements, **props):
        obj = doc.addObject("PMI::Dimension", name)
        pmi.addObject(obj)
        for key, value in props.items():
            setattr(obj, key, value)
        obj.References = [(solid, elements)]
        return obj

    # One on an edge at the back of the top face, laid in front of that face by
    # hand; the other beside the box
    length = add("Length", [edge_at(V(20, 20, 10))], Type="CurveLength")
    deep = add("Depth", [face_at(solid.Shape, V(5, 0, 5)), face_at(solid.Shape, V(5, 20, 5))],
               Type="Width")
    doc.recompute()
    length.Plane = App.Placement(V(20, 8, 12), App.Rotation())
    length.AutoPlace = False
    doc.recompute()
    doc.clearUndos()
    view = Gui.ActiveDocument.ActiveView
    view.viewTop()
    Gui.SendMsgToActiveView("ViewFit")
    settle(0.5)

    # ---- out of edit ----
    inside = [p for p in strokes(length) if 1 < p.x < 39 and 1 < p.y < 19]
    at = next((p for p in inside if over(p)[0] == "Length"), None)
    if not check("out of edit the pointer on its strokes, over the box, lights it",
                 at is not None, (len(inside), [over(p) for p in inside[:3]])):
        App.closeDocument(doc.Name)
        return
    beside = next((V(x, y, 10) for x in (4, 36) for y in (3, 17)
                   if over(V(x, y, 10))[1].startswith("Face")), None)
    check("and beside them the face is", beside is not None)
    tap_at = lambda p, **k: (hover(p), tap(p, **k))
    tap_at(at)
    check("a click selects it", selected() == ["Length"], selected())
    Gui.Selection.clearSelection()
    settle(0.2)

    # ---- with its panel up ----
    double_click_object(length)
    Gui.Selection.clearSelection()
    settle(0.2)
    was = App.Placement(length.Plane)
    check("its panel is up", shows(length))
    check("in edit the pointer on its strokes lights it, and no face behind",
          over(at)[0] == "Length", lit())
    check("beside them the face is lit, as ever",
          beside is not None and over(beside)[1].startswith("Face"), lit())
    tap_at(at)
    check("in edit a click selects it", selected() == ["Length"], selected())
    check("the panel stays, nothing moved, no undo step",
          shows(length) and length.Plane.isSame(was, 1e-9) and doc.UndoCount == 0,
          (length.Plane, doc.UndoNames))
    tap_at(at, modifier=Qt.ControlModifier)
    check("with Ctrl it is taken out", selected() == [], selected())
    tap_at(at, modifier=Qt.ControlModifier)
    check("and with Ctrl put in", selected() == ["Length"], selected())
    far = QtWidgets.QApplication.startDragDistance()
    Gui.Selection.clearSelection()
    tap_at(at, by=far - 3)
    check("a press that shook a little is a click",
          selected() == ["Length"] and length.Plane.isSame(was, 1e-9),
          (selected(), length.Plane))
    if beside is not None:
        tap_at(beside)
        check("a click beside it selects the part, and the panel stays",
              selected() != ["Length"] and selected() != [] and shows(length), selected())
    Gui.Selection.clearSelection()
    click_line(length)
    check("its line in the tree selects it", selected() == ["Length"] and shows(length),
          selected())

    # ---- while a pick waits ----
    pick = field(QtWidgets.QPushButton, "pick0")
    pick.click()
    pump(10)
    check("while a pick waits the face behind is lit", over(at)[1].startswith("Face"), lit())
    pick.click()
    pump(10)
    Gui.Selection.clearSelection()
    check("the pick over, it is lit again", over(at)[0] == "Length", lit())

    # ---- dragged ----
    drag(at, QtCore.QPoint(0, 25))
    check("pressed and dragged it moves", moved(length.Plane, was), length.Plane.Base)
    check("and nothing is selected by it", selected() == [], selected())

    # ---- the panel gone on ----
    click_line(deep)
    check("the panel is another one's", shows(deep))
    other = spot(deep)
    check("that is lit", other is not None)
    Gui.Selection.clearSelection()
    if other is not None:
        tap_at(other)
        check("and a click selects it", selected() == ["Depth"] and shows(deep), selected())
    here = next((p for p in strokes(length) if over(p)[0] == "Length"), None)
    check("the one the edit began on is lit", here is not None)
    if here is not None:
        tap_at(here)
        check("a click on it selects it, and the panel is its",
              selected() == ["Length"] and shows(length), selected())
    press(QtWidgets.QDialogButtonBox.Cancel)
    settle(0.3)
    check("Cancel puts it back", not moved(length.Plane, was) and panel() is None,
          length.Plane.Base)
    App.closeDocument(doc.Name)
    settle(0.3)


def linked():
    """The same annotation in two instances of a Body, one of them in edit"""
    doc = App.newDocument("PMISelectLinked")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    pmi = PMI.getSet(body)
    doc.recompute()
    solid = body.SolidBodies[0]
    edge = next("Edge%d" % (i + 1) for i, e in enumerate(solid.Shape.Edges)
                if e.distToShape(Part.Vertex(V(20, 20, 10)))[0] < 1e-6)
    length = doc.addObject("PMI::Dimension", "Length")
    pmi.addObject(length)
    length.Type = "CurveLength"
    length.References = [(solid, [edge])]
    doc.recompute()
    length.Plane = App.Placement(V(20, 8, 12), App.Rotation())
    length.AutoPlace = False
    part = doc.addObject("App::Part", "Part")
    links = [doc.addObject("App::Link", name) for name in ("One", "Two")]
    for i, link in enumerate(links):
        link.LinkedObject = body
        link.Placement.Base = V(0, 60 * i, 0)
        part.addObject(link)
    body.Visibility = False
    doc.recompute()
    Gui.ActiveDocument.ActiveView.viewTop()
    Gui.SendMsgToActiveView("ViewFit")
    settle(0.5)

    def way():
        pre = Gui.Selection.getPreselection()
        return list(pre.SubElementNames) if pre and pre.ObjectName else []

    def found(i):
        """A point of the instance's annotation over its box, where it is lit"""
        for p in strokes(length):
            if 1 < p.x < 39 and 1 < p.y < 19:
                p = p + V(0, 60 * i, 0)
                if over(p)[0] == "Length" and any(links[i].Name + "." in w for w in way()):
                    return p
        return None

    at = [found(0), found(1)]
    if check("linked twice: the annotation of each is lit", None not in at, at):
        Gui.Selection.clearSelection()
        Gui.ActiveDocument.setEdit(part, 0, "One.%s.Length." % pmi.Name)
        settle(0.5)
        check("linked twice: the panel is up", panel() is not None)
        pick = field(QtWidgets.QPushButton, "pick0")
        pick.click()
        pump(10)
        check("linked twice: while a pick waits the face behind the one in edit is lit",
              over(at[0])[1].startswith("Face"), (lit(), way()))
        check("linked twice: the other instance's is lit itself",
              over(at[1])[0] == "Length", (lit(), way()))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)
    App.closeDocument(doc.Name)
    settle(0.3)


def run():
    try:
        App.Console.AttachObserver(observe)
        for kind in ("a Body", "a part"):
            claims(kind)
        linked()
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
