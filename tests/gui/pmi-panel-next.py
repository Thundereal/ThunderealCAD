"""An annotation's panel goes on to the next one (register 1150, first part).

A PartDesign Body -- a 40 x 20 x 10 box with a through hole -- with a width
and a diameter dimension, a note, a datum and a flatness on it. The panel of
one of them up, another one is double clicked:

  - the panel stays and shows the other: whose it is stands at its head, the
    fields are the other's own and have its values -- a note's text, a
    tolerance's frame builder, a datum's letter; the edit has not ended;
  - the first one is done with then: what it was given is one undo step; one
    looked at and left as it was is none;
  - a value typed and not yet confirmed is the first one's, not lost;
  - after OK one undo takes back the last annotation only, the next undo the
    one before it;
  - Cancel takes back everything since the panel opened, on every annotation
    it was on; one redo brings back all of it, never a part;
  - Cancel after the panel went on from an annotation its command had just
    made takes that one away too;
  - pressed on its strokes and dragged, the one shown in the panel moves; the
    one the panel was opened on does not any more;
  - the one shown deleted, the panel closes, and what the others were given
    stays.

  scripts/gui-test.sh tests/gui/pmi-panel-next.py /tmp/pmi-panel-next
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
PMIP = App.ParamGet("User parameter:BaseApp/Preferences/Mod/PMI")
PMIP.RemFloat("TextHeight")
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
    at = port().mapToGlobal(p)
    QtGui.QCursor.setPos(at)
    return main.windowHandle(), main.mapFromGlobal(at)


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
    return field(QtWidgets.QDoubleSpinBox, "upper")


def moved(a, b):
    return a.Base.distanceToPoint(b.Base) > 0.5


def run():
    try:
        App.Console.AttachObserver(observe)
        resets = Resets()
        Gui.addDocumentObserver(resets)
        doc = App.newDocument("PMIPanelNext")
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        hole = body.newObjectAt("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height = 3, 10
        hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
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
        dia = add("Dimension", "Diameter", [V(23, 10, 5)], Type="Diameter")
        text = add("Note", "Note", [V(5, 0, 5)], Text=["DEBURR"])
        datum = add("Datum", "Datum", [V(5, 5, 0)], Letter="A")
        flat = add("GeometricTolerance", "Flatness", [V(5, 5, 10)], Characteristic="Flatness",
                   Value=0.05)
        width.Label = "Overall width"
        doc.recompute()
        doc.clearUndos()
        old = round(datum.TextHeight.Value, 6)
        view = Gui.ActiveDocument.ActiveView
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        settle(0.5)

        # ---- from one to the next ----
        double_click_object(width)
        check("the panel says at its head whose it is", shows(width),
              panel() is not None and panel().property("annotation"))
        upper().setValue(0.1)
        pump(5)
        ended = Resets.count
        double_click_object(dia)
        check("the next one double clicked, the panel is its", shows(dia),
              panel() is not None and panel().property("annotation"))
        check("the edit goes on: nothing closed and opened", Resets.count == ended,
              Resets.count - ended)
        check("its fields have its values", upper() is not None and near(upper().value(), 0.0),
              upper() is not None and upper().value())
        check("the first one keeps what it was given, one undo step",
              near(width.Upper.Value, 0.1) and doc.UndoCount == 1,
              (width.Upper, doc.UndoNames))

        box_ = upper()
        box_.setFocus()
        box_.selectAll()
        QtTest.QTest.keyClicks(box_, "0.2")
        double_click_object(text)
        lines = field(QtWidgets.QPlainTextEdit, "text")
        check("a value typed and not confirmed is taken", near(dia.Upper.Value, 0.2), dia.Upper)
        check("a note's text, no deviations",
              shows(text) and lines is not None and lines.toPlainText() == "DEBURR"
              and upper() is None, (lines is not None, upper() is None))
        double_click_object(flat)
        check("a tolerance's frame builder, no text",
              shows(flat) and frame_panel() is not None
              and field(QtWidgets.QPlainTextEdit, "text") is None, frame_panel() is not None)
        double_click_object(datum)
        check("a datum's letter, no frame builder",
              shows(datum) and frame_panel() is None
              and field(QtWidgets.QLineEdit, "letter") is not None, frame_panel() is None)
        check("one looked at and left as it was is no undo step", doc.UndoCount == 2,
              doc.UndoNames)
        field(QtWidgets.QDoubleSpinBox, "textHeight").setValue(5.0)
        pump(5)
        press(QtWidgets.QDialogButtonBox.Ok)
        settle(0.3)

        def state_():
            return (round(width.Upper.Value, 6), round(dia.Upper.Value, 6),
                    round(datum.TextHeight.Value, 6))

        check("OK keeps all three", state_() == (0.1, 0.2, 5.0) and doc.UndoCount == 3,
              (state_(), doc.UndoNames))
        Gui.runCommand("Std_Undo")
        settle(0.2)
        check("one undo takes back the last one only", state_() == (0.1, 0.2, old)
              and doc.UndoCount == 2, (state_(), doc.UndoNames))
        Gui.runCommand("Std_Undo")
        settle(0.2)
        check("the next undo the one before it", state_() == (0.1, 0.0, old), state_())
        Gui.runCommand("Std_Undo")
        settle(0.2)
        check("and the next the first", state_() == (0.0, 0.0, old) and doc.UndoCount == 0,
              (state_(), doc.UndoNames))

        # ---- Cancel ----
        doc.recompute()
        double_click_object(width)
        upper().setValue(0.3)
        double_click_object(dia)
        upper().setValue(0.4)
        double_click_object(width)
        check("back on the first, what it was given is there", near(upper().value(), 0.3),
              upper().value())
        field(QtWidgets.QDoubleSpinBox, "textHeight").setValue(6.0)
        pump(5)
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)
        check("Cancel takes back everything, on every one",
              state_() == (0.0, 0.0, old) and near(width.TextHeight.Value, old)
              and doc.UndoCount == 0 and panel() is None,
              (state_(), width.TextHeight, doc.UndoNames))
        Gui.runCommand("Std_Redo")
        settle(0.2)
        check("one redo brings back all of it",
              state_() == (0.3, 0.4, old) and near(width.TextHeight.Value, 6.0)
              and doc.RedoCount == 0, (state_(), width.TextHeight, doc.RedoNames))
        Gui.runCommand("Std_Undo")
        settle(0.2)
        check("and one undo takes all of it again", state_() == (0.0, 0.0, old)
              and doc.UndoCount == 0, (state_(), doc.UndoNames))
        doc.recompute()
        doc.clearUndos()

        # ---- from one its command has just made ----
        before = len(doc.Objects)
        Gui.activateWorkbench("PMIWorkbench")
        pump(20)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, body.Name,
                                   "%s.%s" % (hole.Name, face_at(hole.Shape, V(5, 20, 5))))
        Gui.runCommand("PMI_Note")
        pump(30)
        check("a new note opens its panel", panel() is not None and len(doc.Objects) > before)
        double_click_object(dia)
        upper().setValue(0.5)
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)
        check("Cancel after going on from it takes the new note away too",
              len(doc.Objects) == before and near(dia.Upper.Value, 0.0) and doc.UndoCount == 0,
              (len(doc.Objects) - before, dia.Upper, doc.UndoNames))
        Gui.Selection.clearSelection()

        # ---- the drag ----
        double_click_object(width)
        double_click_object(dia)
        settle(0.3)
        was = [App.Placement(o.Plane) for o in (width, dia)]
        for at in strokes(width)[:3]:
            drag(at, QtCore.QPoint(30, 20))
        check("the one left does not move any more", not moved(width.Plane, was[0]),
              (width.Plane.Base, was[0].Base))
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        settle(0.5)
        grip = strokes(dia)
        for at in grip:
            drag(at, QtCore.QPoint(30, 20))
            if moved(dia.Plane, was[1]):
                break
        check("the one shown moves, pressed on its strokes", moved(dia.Plane, was[1]),
              (dia.Plane.Base, was[1].Base, len(grip)))
        auto = field(QtWidgets.QCheckBox, "autoPlace")
        check("and the panel shows that it did", auto is not None and not auto.isChecked())
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)
        check("Cancel puts it back", not moved(dia.Plane, was[1]), dia.Plane.Base)

        # ---- deleted ----
        double_click_object(width)
        upper().setValue(0.7)
        double_click_object(text)
        doc.openTransaction("Delete")
        doc.removeObject(text.Name)
        doc.commitTransaction()
        settle(0.5)
        check("the one shown deleted, the panel closes, the other keeps its value",
              panel() is None and not Gui.ActiveDocument.getInEdit()
              and near(width.Upper.Value, 0.7), (panel() is None, width.Upper))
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
