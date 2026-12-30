"""Delete on the annotation in edit: the panel goes on to the next one (register 1241)

The user: "allow deleting a dimension while in edit. when deleted, select the next
dimension in the same pmi view for editing if there is one, or else, select the next one
in the same pmi group. if none, then close the panel"; "just switch to the next candidate
dimension and setup its edit before deleting". A box with seven annotations: three in the
view Plan, one in the view Front, three in none. What is checked, by clicks on the lines
of the tree and in the 3D view, and the Delete key:

  - deleted, the panel is the next one's of the same PMI view, in the tree's order, and
    that one is selected, so that Delete goes on; the camera stays;
  - the last one of a view: the one before it; none left in the view: the next one of
    the group; none left in the group: the panel closes, and what was changed is kept;
  - the one the panel was opened on, and one it went on to, are the same in this;
  - the deletion is an undo step of its own, beside what the panel changed;
  - Undo in the edit brings the deleted one back, and the panel stays where it is;
  - Cancel brings back all that was deleted and changed since the panel opened; one
    Redo does all of it again, one Undo takes it back;
  - several selected, the one in edit among them: all go;
  - with the part selected too, nothing goes, and that is said;
  - Cancel after a refused Delete takes back what was changed before it and after it;
  - the next one is one the active PMI view hides: the panel says so, as long as it is;
  - in a number field the key is the field's.

  scripts/gui-test.sh tests/gui/pmi-delete-in-edit.py /tmp/pmi-delete-in-edit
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
# the key a Mac's keyboard calls delete is Backspace, and the program's Delete goes by it
DELETE = Qt.Key_Backspace if sys.platform == "darwin" else Qt.Key_Delete
V = App.Vector
state = {"done": False}
reported = []
warned = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level == "Warning":
        warned.append(msg.strip()[-300:])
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


def shows(obj):
    """Whether the panel is up and is this annotation's"""
    p = panel()
    if p is None or p.property("annotation") != obj.Name:
        return False
    name = p.findChild(QtWidgets.QLabel, "annotationLabel")
    return name is not None and name.isVisible() and name.toolTip() == obj.Label


def upper():
    return field(QtWidgets.QDoubleSpinBox, "upper")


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


def key_delete():
    """The Delete key where the keyboard is"""
    w = QtWidgets.QApplication.focusWidget() or Gui.getMainWindow()
    QtTest.QTest.keyClick(w, DELETE)
    settle(0.6)


def edited():
    """The object the document has in edit"""
    vp = Gui.ActiveDocument.getInEdit()
    return vp.Object.Name if vp else ""


def whose():
    return panel().property("annotation") if panel() is not None else ""


def look():
    node = Gui.ActiveDocument.ActiveView.getCameraNode()
    return (node.position.getValue().getValue(), node.orientation.getValue().getValue())


def run():
    try:
        App.Console.AttachObserver(observe)
        doc = App.newDocument("PMIDeleteInEdit")
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        pmi = doc.addObject("PMI::AnnotationSet", "PMI")
        body.addObject(pmi)
        doc.recompute()
        solid = body.SolidBodies[0]
        views = {}
        for name in ("Plan", "Front"):
            views[name] = doc.addObject("PMI::View", name)
            pmi.addObject(views[name])

        def add(kind, name, points, view=None, **props):
            obj = doc.addObject("PMI::" + kind, name)
            pmi.addObject(obj)
            for key, value in props.items():
                setattr(obj, key, value)
            obj.References = [(solid, [face_at(solid.Shape, p) for p in points])]
            if view:
                obj.Views = [views[view]]
            return obj

        ends, sides = [V(0, 5, 5), V(40, 5, 5)], [V(5, 0, 5), V(5, 20, 5)]
        add("Dimension", "Loose1", ends, Type="Width")
        add("Dimension", "Plan1", ends, "Plan", Type="Width")
        add("Dimension", "Front1", [V(5, 5, 0), V(5, 5, 10)], "Front", Type="Width")
        add("Dimension", "Plan2", sides, "Plan", Type="Width")
        add("Note", "Loose2", [V(35, 0, 5)], Text=["DEBURR"])
        add("Note", "Plan3", [V(5, 5, 10)], "Plan", Text=["TOP"])
        add("Dimension", "Loose3", sides, Type="Width")
        every = ["Loose1", "Plan1", "Front1", "Plan2", "Loose2", "Plan3", "Loose3"]
        doc.recompute()
        doc.clearUndos()
        view = Gui.ActiveDocument.ActiveView
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        settle(0.5)

        def left():
            return [n for n in every if doc.getObject(n) is not None]

        def but(*gone):
            return [n for n in every if n not in gone]

        def on(name):
            """The panel is up on it, it is selected, and an edit is open"""
            return whose() == name and selected() == [name] and edited() != ""

        def now():
            return (whose(), selected(), edited(), left(), doc.UndoNames)

        def open_on(name):
            """Opened, and its line clicked: the keyboard is the tree's"""
            Gui.Selection.clearSelection()
            double_click_object(doc.getObject(name))
            click_line(doc.getObject(name))

        # ---- the one the panel was opened on ----
        open_on("Plan1")
        check("the panel is up on the first of the view", on("Plan1"), now())
        upper().setValue(0.1)
        pump(5)
        at = look()
        key_delete()
        check("deleted with the key, it is gone and nothing else", left() == but("Plan1"), now())
        check("the panel is the next one's of the same view, which is selected",
              on("Plan2"), now())
        check("the camera stays", look() == at)
        check("what was changed and the deletion are a step each", doc.UndoCount == 2,
              doc.UndoNames)
        upper().setValue(0.2)
        pump(5)
        key_delete()
        check("Delete again: on to the next", left() == but("Plan1", "Plan2") and on("Plan3"),
              now())
        Gui.runCommand("Std_Undo")
        settle(0.4)
        check("Undo brings back the last one, as it was changed; the panel stays",
              left() == but("Plan1") and whose() == "Plan3"
              and near(doc.Plan2.Upper.Value, 0.2), now())
        check("it is there to press for what the panel did before",
              Gui.Command.get("Std_Undo").isActive(), now())
        for _ in range(3):
            Gui.runCommand("Std_Undo")
            settle(0.4)
        check("Undo on, back past where the panel went on: all is as it was, and the panel whole",
              left() == every and near(doc.Plan1.Upper.Value, 0.0)
              and near(doc.Plan2.Upper.Value, 0.0) and shows(doc.Plan3) and edited() == "Plan3",
              (now(), doc.Plan1.Upper, doc.Plan2.Upper))
        for _ in range(3):
            Gui.runCommand("Std_Redo")
            settle(0.4)
        check("Redo as many: the first one deleted again, the second changed",
              left() == but("Plan1") and near(doc.Plan2.Upper.Value, 0.2) and shows(doc.Plan3),
              (now(), doc.Plan2.Upper, doc.RedoNames))
        lines = field(QtWidgets.QPlainTextEdit, "text")
        lines.setPlainText("CHANGED")
        pump(5)
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.4)
        check("Cancel brings back all, as it was before the panel",
              left() == every and panel() is None and doc.UndoCount == 0
              and near(doc.Plan1.Upper.Value, 0.0) and near(doc.Plan2.Upper.Value, 0.0)
              and doc.Plan3.Text == ["TOP"],
              (now(), doc.Plan1.Upper, doc.Plan2.Upper, doc.Plan3.Text))
        check("in the views they were in, in the tree's order",
              [o.Name for o in pmi.Group if o.Name in every] == every
              and doc.Plan1.Views == [views["Plan"]] == doc.Plan2.Views,
              [o.Name for o in pmi.Group])

        # ---- Cancel and one Redo ----
        doc.clearUndos()
        open_on("Plan1")
        upper().setValue(0.3)
        pump(5)
        key_delete()
        upper().setValue(0.4)
        pump(5)
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.4)
        check("cancelled, all is back", left() == every
              and near(doc.Plan2.Upper.Value, 0.0) and doc.UndoCount == 0, now())
        Gui.runCommand("Std_Redo")
        settle(0.4)
        check("one Redo does all of it again", left() == but("Plan1")
              and near(doc.Plan2.Upper.Value, 0.4) and doc.RedoCount == 0,
              (now(), doc.Plan2.Upper, doc.RedoNames))
        Gui.runCommand("Std_Undo")
        settle(0.4)
        check("and one Undo takes all of it back", left() == every
              and near(doc.Plan1.Upper.Value, 0.0) and near(doc.Plan2.Upper.Value, 0.0),
              now())

        # ---- Undo in the view, with the panel up on another than it was opened on ----
        doc.recompute()
        doc.clearUndos()
        open_on("Plan1")
        click_line(doc.Plan3)
        key_delete()
        check("the one it went on to deleted: Undo is there to press",
              on("Plan2") and Gui.Command.get("Std_Undo").isActive(), now())
        Gui.runCommand("Std_Undo")
        settle(0.4)
        check("and brings it back", left() == every and whose() == "Plan2", now())
        upper().setValue(0.7)
        pump(5)
        check("what is changed there: Undo is there to press",
              Gui.Command.get("Std_Undo").isActive(), now())
        Gui.runCommand("Std_Undo")
        settle(0.4)
        check("and takes it back, and no more", near(doc.Plan2.Upper.Value, 0.0)
              and whose() == "Plan2" and left() == every, (now(), doc.Plan2.Upper))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.4)
        check("nothing is left of it", left() == every and panel() is None, now())

        # ---- the last of a view, and on to the group ----
        doc.recompute()  # what Undo left touched is not the first step's
        doc.clearUndos()
        open_on("Plan1")
        click_line(doc.Plan3)
        check("the panel went on to the last of the view", on("Plan3"), now())
        key_delete()
        check("the last of the view deleted: the one before it",
              left() == but("Plan3") and on("Plan2"), now())
        key_delete()
        check("and again", left() == but("Plan3", "Plan2") and on("Plan1"), now())
        key_delete()
        check("none left in the view: the next one of the group",
              left() == but("Plan3", "Plan2", "Plan1") and on("Front1"), now())
        key_delete()
        check("nor in that one: the next of the group", on("Loose2"), now())
        press(QtWidgets.QDialogButtonBox.Ok)
        settle(0.4)
        check("OK keeps it: four gone, a step each",
              left() == ["Loose1", "Loose2", "Loose3"] and panel() is None
              and doc.UndoCount == 4, now())
        for _ in range(4):
            Gui.runCommand("Std_Undo")
            settle(0.2)
        check("four times Undo, all are back", left() == every, now())

        # ---- by a click in the view, and several ----
        doc.clearUndos()
        open_on("Loose3")
        at = spot(doc.Loose2)
        if check("another one is found in the view", at is not None):
            tap(at)
            check("clicked, the panel is its", on("Loose2"), now())
            key_delete()
            check("the key in the view deletes it: the next of the group",
                  left() == but("Loose2") and on("Plan3"), now())
        click_line(doc.Loose1, Qt.ControlModifier)
        check("two selected, the one in edit among them",
              selected() == ["Loose1", "Plan3"] and whose() == "Plan3", now())
        key_delete()
        check("both go, the panel goes on to the one before it in its view",
              left() == but("Loose1", "Loose2", "Plan3") and on("Plan2"), now())
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.4)
        check("Cancel brings back all three", left() == every and doc.UndoCount == 0, now())

        # ---- the next one hidden by the PMI view that is active ----
        def hidden():
            """What the panel says of it, or nothing"""
            w = field(QtWidgets.QLabel, "hiddenNote")
            return w.text() if w is not None and w.isVisible() else ""

        doc.clearUndos()
        open_on("Front1")
        check("no PMI view is active: the panel says nothing", hidden() == "", hidden())
        view.setActiveObject("pmiview", views["Front"])
        settle(0.5)
        check("its own view active: nothing either", on("Front1") and hidden() == "",
              (hidden(), now()))
        key_delete()
        check("the only one of the active view deleted: the next of the group",
              left() == but("Front1") and on("Plan2"), now())
        check("which that view hides, and the panel says so", "Front" in hidden(), hidden())
        view.setActiveObject("pmiview", None)
        settle(0.5)
        check("the view let go, the panel says it no more", on("Plan2") and hidden() == "",
              (hidden(), now()))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.4)
        check("Cancel brings that one back too", left() == every, now())

        # ---- what is not deleted ----
        open_on("Plan1")
        upper().setValue(0.5)
        pump(5)
        click_line(box, Qt.ControlModifier)
        check("the part selected with it", len(selected()) == 2 and whose() == "Plan1", now())
        key_delete()
        said = Gui.getMainWindow().statusBar().currentMessage()
        check("with it nothing goes", left() == every and doc.getObject("Box") is not None
              and whose() == "Plan1", now())
        check("and that is said", any("Delete is not available" in m for m in warned)
              or "Delete is not available" in said, (said, warned[-2:]))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.4)
        check("Cancel after a refused Delete takes back what was changed before it",
              near(doc.Plan1.Upper.Value, 0.0) and doc.UndoCount == 0,
              (doc.Plan1.Upper, doc.UndoNames))
        open_on("Plan1")
        click_line(box, Qt.ControlModifier)
        key_delete()
        upper().setValue(0.6)
        pump(5)
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.4)
        check("and what was changed after it",
              near(doc.Plan1.Upper.Value, 0.0) and doc.UndoCount == 0,
              (doc.Plan1.Upper, doc.UndoNames))
        open_on("Plan1")
        box_ = upper()
        box_.setFocus()
        box_.selectAll()
        key_delete()
        check("in a number field the key is the field's",
              left() == every and whose() == "Plan1" and box_.lineEdit().selectedText() == "",
              (now(), box_.text()))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)

        # ---- none left ----
        doc.recompute()
        for name in every[1:]:
            doc.removeObject(name)
        doc.recompute()
        doc.clearUndos()
        open_on("Loose1")
        check("the only one is in edit", on("Loose1") and left() == ["Loose1"], now())
        key_delete()
        check("deleted, the panel closes and no edit is open",
              left() == [] and panel() is None and edited() == "", now())
        check("the group and the part stay", doc.getObject("PMI") is not None
              and doc.getObject("Box") is not None)
        Gui.runCommand("Std_Undo")
        settle(0.4)
        check("Undo brings it back", left() == ["Loose1"] and panel() is None, now())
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
