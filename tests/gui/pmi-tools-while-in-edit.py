"""Annotations made while one is in edit (register 1254)

The user: "check if it is possible to enable pmi toolbar while editing pmi feature, so
the user can not only remove but also add. ... let's turn on edit for any new dmi
feature, so that the user can immediate drag pmi feature after creation". On a box in
a Body, faces and edges picked by clicks in the 3D view:

  - a new dimension opens in edit, one undo step; dragged at once it moves; Cancel takes
    it away and leaves no step;
  - with a panel up the five tools are on; a click on an edge selects that, and the one
    in edit and its panel stay as they are;
  - the tool pressed then makes a new one, one undo step, and the panel goes on to it;
    what was typed for the one before and not yet confirmed is that one's;
  - the other four do the same;
  - nothing picked: that is said, nothing is made, no step, and the panel stays;
  - Cancel takes back all that was made since the panel opened, and one Redo brings it
    all back;
  - made in the PMI view that is active it is in that one;
  - beside a sketch or a Part Design feature in edit the five are off; an annotation of
    another document in edit is left alone, and the new one is made in the active one;
  - what the macro records of making one makes it again, and opens no panel;
  - a document closed with the panel up asks nothing of steps it can not take back;
  - ten dimensions in a row: two clicks each, and one for OK.

  scripts/gui-test.sh tests/gui/pmi-tools-while-in-edit.py /tmp/pmi-tools-while-in-edit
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
    if kind == "a Body":
        # Known, register 1243: the view comes to it by another way than the edit
        # there, and does not know it for the one in edit
        check("while a pick waits it is lit itself (1243)", over(at)[0] == "Length", lit())
    else:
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


TOOLS = ("PMI_Datum", "PMI_DatumTarget", "PMI_GeometricTolerance", "PMI_Dimension",
         "PMI_Note")
clicks = [0]
boxes = []


def action(name):
    return Gui.Command.get(name).getAction()[0]


def tool(name):
    """A press of the tool's button: its action, on once the program has looked"""
    end = time.monotonic() + 2
    while time.monotonic() < end and not action(name).isEnabled():
        settle(0.1)
    clicks[0] += 1
    if not action(name).isEnabled():
        note("  %s is off" % name)
        return
    action(name).trigger()
    settle(0.6)


def tools_on():
    settle(1.0)
    return [n for n in TOOLS if action(n).isEnabled()]


def click(at, modifier=Qt.NoModifier):
    hover(at)
    clicks[0] += 1
    tap(at, modifier=modifier)


def click_clear(*at, kind=("Face", "Edge")):
    """A click on the first of the points where the pointer is over the part itself: the
    annotations made here are drawn over it, and a click takes one of them"""
    for p in at:
        hover(p)
        pre = Gui.Selection.getPreselection()
        last = (pre.SubElementNames or [""])[0].split(".")[-1] if pre else ""
        if last.startswith(kind):
            click(p)
            return
    note("  none of %d points is clear" % len(at))


def made_of(doc, had):
    return [o for o in doc.Objects if o.Name not in had and o.isDerivedFrom("PMI::Callout")]


def names(doc):
    return {o.Name for o in doc.Objects}


def run():
    try:
        App.Console.AttachObserver(observe)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        pump(30)
        doc = App.newDocument("Tools")
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        doc.recompute()
        pmi = PMI.getSet(body)
        doc.recompute()
        Gui.activateWorkbench("PMIWorkbench")
        view = Gui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        settle(0.5)
        cam = view.getCameraNode()
        cam.height.setValue(cam.height.getValue() * 1.8)
        settle(0.5)
        doc.clearUndos()
        # elements an isometric view shows: edges of the top, the front and right faces
        front_edge, right_edge = V(12, 0, 10), V(40, 14, 10)
        top = [V(x, y, 10) for x in (25, 8, 16, 32) for y in (14, 6, 17)]
        front = [V(x, 0, z) for x in (8, 20, 32, 4, 36) for z in (4, 2, 7, 1)]
        right = [V(40, y, z) for y in (6, 10, 15, 3, 18) for z in (4, 2, 7, 1)]

        # ---- the first one ----
        had = names(doc)
        click(front_edge)
        tool("PMI_Dimension")
        new = made_of(doc, had)
        check("a new dimension opens in edit", len(new) == 1 and shows(new[0]), new)
        check("one undo step", doc.UndoCount == 1, doc.UndoNames)
        dim = new[0]
        at, was = spot(dim), dim.Plane
        check("its strokes are found in the view", at is not None)
        drag(at, QtCore.QPoint(0, -40))
        check("dragged at once it moves", moved(dim.Plane, was), (was, dim.Plane))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.5)
        check("Cancel takes it away, and leaves no step",
              made_of(doc, had) == [] and doc.UndoCount == 0, (made_of(doc, had), doc.UndoNames))

        # ---- beside the one in edit ----
        Gui.Selection.clearSelection()
        click(front_edge)
        tool("PMI_Dimension")
        dim = made_of(doc, had)[0]
        before = (dim.References, dim.Plane, doc.UndoCount)
        check("with its panel up the five tools are on", tools_on() == list(TOOLS), tools_on())
        click(right_edge)
        sel = [n for s in Gui.Selection.getSelectionEx() for n in s.SubElementNames]
        check("a click on an edge selects it, the one in edit and its panel stay",
              len(sel) == 1 and "Edge" in sel[0] and shows(dim)
              and (dim.References, dim.Plane, doc.UndoCount) == before, (sel, shows(dim)))
        upper = field(QtWidgets.QDoubleSpinBox, "upper")
        upper.setFocus()
        upper.lineEdit().selectAll()
        QtTest.QTest.keyClicks(upper.lineEdit(), upper.locale().toString(0.25, "f", 2))
        settle(0.2)
        steps, there = doc.UndoCount, names(doc)
        tool("PMI_Dimension")
        new = made_of(doc, there)
        check("the tool makes a new one, and the panel goes on to it",
              len(new) == 1 and shows(new[0]), new)
        check("what was typed and not confirmed is the one before's",
              abs(dim.Upper.Value - 0.25) < 1e-9 and new[0].Upper.Value == 0,
              (dim.Upper, new[0].Upper))
        # what is typed is counted before the tool ends its step
        check("one step for what was typed, one for the new one",
              doc.UndoCount == steps + 1 and doc.UndoNames[0] == "PMI dimension"
              and doc.UndoNames[1] != "PMI dimension", (steps, doc.UndoNames))
        second = new[0]
        at, was = spot(second), second.Plane
        drag(at, QtCore.QPoint(30, 30))
        check("it is dragged at once too", moved(second.Plane, was) and shows(second),
              (was, second.Plane))
        for name, where, kind in (("PMI_Datum", top, "PMI::Datum"),
                                  ("PMI_GeometricTolerance", front, "PMI::GeometricTolerance"),
                                  ("PMI_Note", right, "PMI::Note"),
                                  ("PMI_DatumTarget", top, "PMI::DatumTarget")):
            there = names(doc)
            click_clear(*where)
            tool(name)
            new = [o for o in made_of(doc, there) if o.TypeId == kind]
            check("%s makes one, and the panel goes on to it" % name,
                  len(new) == 1 and shows(new[0]), new)

        # ---- nothing picked ----
        Gui.Selection.clearSelection()
        settle(0.3)
        steps, there, now = doc.UndoCount, names(doc), panel().property("annotation")
        state["asked"] = True
        del boxes[:]
        QtCore.QTimer.singleShot(400, read_box)
        tool("PMI_Dimension")
        state["asked"] = False
        check("nothing picked: that is said, nothing made, no step, the panel stays",
              boxes and "pick a face" in boxes[0] and names(doc) == there
              and doc.UndoCount == steps and panel() is not None
              and panel().property("annotation") == now,
              (boxes, steps, doc.UndoNames[:2]))

        # ---- Cancel, Redo ----
        all_made = names(doc) - had
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.6)
        check("Cancel takes back all that was made", names(doc) == had and panel() is None,
              names(doc) - had)
        check("and leaves no step", doc.UndoCount == 0, doc.UndoNames)
        doc.redo()
        settle(0.5)
        check("one Redo brings it all back", names(doc) - had == all_made,
              (sorted(all_made), sorted(names(doc) - had)))
        doc.undo()
        settle(0.5)
        check("and one Undo takes it away again", names(doc) == had, names(doc) - had)

        # ---- the PMI view that is active ----
        shown_in = doc.addObject("PMI::View", "Look")
        pmi.addObject(shown_in)
        doc.recompute()
        shown_in.Camera = App.Placement(V(20, 10, 5), view.getCameraOrientation())
        shown_in.Height = cam.height.getValue()
        shown_in.AnnotationPlane = False
        view.setActiveObject("pmiview", shown_in)
        settle(0.8)
        there = names(doc)
        for at in (front_edge, right_edge):
            click(at)
            tool("PMI_Dimension")
        new = made_of(doc, there)
        check("made in the active PMI view, both are in it",
              len(new) == 2 and all(o.Views == [shown_in] for o in new), new)
        press(QtWidgets.QDialogButtonBox.Ok)
        view.setActiveObject("pmiview", None)
        settle(0.5)

        # ---- the macro: what the console is told of a command is what it records ----
        console = next(w for w in main.findChildren(QtWidgets.QWidget)
                       if w.metaObject().className() == "Gui::PythonConsole")
        view.viewIsometric()
        settle(0.8)
        edges = [[V(40, y, 10) for y in (14, 6, 17, 3, 10)],
                 [V(x, 0, 10) for x in (12, 20, 28, 36, 5)],
                 [V(40, 0, z) for z in (5, 3, 7)]]
        click_clear(*edges[0], *edges[1], *edges[2], kind="Edge")
        told = len(console.toPlainText())
        tool("PMI_Dimension")
        recorded = [t[4:] for t in console.toPlainText()[told:].splitlines()
                    if t.startswith(">>> ") and not t[4:].lstrip().startswith("#")]
        press(QtWidgets.QDialogButtonBox.Ok)
        settle(0.5)
        there = names(doc)
        exec("\n".join(recorded), {"App": App, "FreeCAD": App, "Gui": Gui, "FreeCADGui": Gui})
        settle(0.5)
        check("what the macro records makes one again, and opens no panel",
              len(made_of(doc, there)) == 1 and not Gui.Control.activeDialog(), recorded)

        # ---- ten in a row ----
        for o in doc.Objects:
            if o.isDerivedFrom("PMI::Callout"):
                o.ViewObject.Visibility = False  # out of the clicks' way
        there = names(doc)
        view.viewIsometric()
        settle(0.8)
        clicks[0] = 0
        for i in range(10):
            click_clear(*edges[i % 3], *edges[(i + 1) % 3], *edges[(i + 2) % 3], kind="Edge")
            tool("PMI_Dimension")
        press(QtWidgets.QDialogButtonBox.Ok)
        clicks[0] += 1
        check("ten dimensions in a row take two clicks each, and one for OK",
              len(made_of(doc, there)) == 10 and clicks[0] == 21,
              (len(made_of(doc, there)), clicks[0]))

        # ---- what they stay off beside ----
        sketch = body.newObjectAt("Sketcher::SketchObject", "Sketch")
        doc.recompute()
        Gui.ActiveDocument.setEdit(sketch)
        settle(1.0)
        check("beside a sketch in edit they are off", tools_on() == [], tools_on())
        Gui.ActiveDocument.resetEdit()
        settle(0.5)
        Gui.ActiveDocument.setEdit(box)
        settle(1.0)
        check("beside a Part Design feature in edit too",
              Gui.Control.activeDialog() and tools_on() == [], tools_on())
        Gui.ActiveDocument.resetEdit()
        settle(0.5)
        check("with nothing in edit they are on", tools_on() == list(TOOLS), tools_on())
        double_click_object(made_of(doc, there)[0])
        # the panels closed before are gone, as they are once a user's click is over
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        settle(0.3)
        edited, there = panel().property("annotation"), names(doc)
        other = App.newDocument("Other")
        plate = other.addObject("Part::Box", "Plate")
        other.recompute()
        Gui.Selection.addSelection(other.Name, plate.Name, "Edge1")
        settle(1.0)
        tool("PMI_Dimension")
        check("beside an annotation of another document in edit they work on their own",
              len(made_of(other, {plate.Name})) == 1 and names(doc) == there
              and Gui.getDocument(doc.Name).getInEdit() is not None,
              (made_of(other, {plate.Name}), names(doc) - there, edited))
        check("nothing was reported as an error", not reported, reported[:3])

        # ---- closed with the panel up, and a step on the annotation that is not its own ----
        Gui.runCommand("Std_ViewCreate")
        settle(0.5)
        new = made_of(other, {plate.Name})[0]
        check("precondition, the new one is in edit in the other document",
              Gui.getDocument(other.Name).getInEdit() is not None)
        other.openTransaction("Of a script")
        new.TextHeight = 7
        other.addObject("App::FeaturePython", "Reader").addProperty(
            "App::PropertyLink", "Reads", "", "", locked=True)
        other.Reader.Reads = new
        other.commitTransaction()
        settle(0.3)
        state["asked"] = True
        del boxes[:]
        QtCore.QTimer.singleShot(400, read_box)
        App.closeDocument(other.Name)
        for turn in range(5):
            settle(0.3)
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        state["asked"] = False
        check("a document closed under its panel asks nothing", boxes == [], boxes)
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        finish()


def read_box():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        boxes.append(getattr(w, "text", lambda: "")())
        w.close()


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
    if w is not None and not state.get("asked"):
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
