"""What an annotation is on, as a list in its panel (register 1143).

A PartDesign Body -- a 60 x 20 x 10 box with three through holes of one size --
with the diameter of the first and a flatness on the top. Real clicks in the
3D view, with Ctrl and without. What is checked:

  - on one element the panel has its row and no list, and the kinds of
    dimension a hole has;
  - with Pick pressed, a click with Ctrl adds a hole: one diameter for both,
    "2X", with its deviations; the list has a line for each;
  - with "+" pressed, each plain click adds one;
  - a click with Ctrl on one that is in takes it out;
  - with a line selected, Pick puts what is clicked in that line's place;
  - "-" takes the selected line out; the last one stays, and that is said;
  - a plain click takes the place of all of them;
  - of two holes the distance can be chosen, which has a row for each side,
    and the diameter again;
  - two faces picked, the first alone refused and the second with Ctrl, make
    an angle: the length's deviations are off, which is said, and are back
    with a length;
  - all of it is one undo step;
  - a tolerance has the list too, and no kinds.

  scripts/gui-test.sh tests/gui/pmi-reference-list.py /tmp/pmi-reference-list
"""

import math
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
    if not pre or not pre.Object:
        return ""
    # the object itself, or the last object of the way to it through its part
    subs = pre.SubElementNames
    way = [n for n in (subs[0].split(".") if subs else []) if n]
    return way[-1] if way and pre.Object.Document.getObject(way[-1]) else pre.Object.Name


def near(a, b):
    return abs(a - b) < 1e-6


def part(kind, name):
    w = field(kind, name)
    return w if w is not None and w.isVisible() else None


def lines():
    box = part(QtWidgets.QListWidget, "elements")
    return [box.item(i).text() for i in range(box.count())] if box is not None else None


def kinds():
    box = part(QtWidgets.QComboBox, "kind")
    return [box.itemText(i) for i in range(box.count())] if box is not None else []


def choose(text):
    box = part(QtWidgets.QComboBox, "kind")
    i = box.findText(text)
    box.setCurrentIndex(i)
    box.activated.emit(i)
    settle(0.3)


def pick_button():
    return field(QtWidgets.QPushButton, "pick0")


def said():
    w = part(QtWidgets.QLabel, "pickNote")
    return w.text() if w is not None else ""


def lit():
    pre = Gui.Selection.getPreselection()
    subs = pre.SubElementNames if pre and pre.Object else []
    return subs[0].split(".")[-1] if subs else ""


def click_face(name, points, modifier=Qt.NoModifier):
    """A click on the face, at the first of the points where the pointer
    lights it"""
    for at in points:
        hover(at)
        if lit() != name:
            continue
        w, p = window(pixel(at))
        QtTest.QTest.mousePress(w, Qt.LeftButton, modifier, p)
        settle(0.1)
        QtTest.QTest.mouseRelease(w, Qt.LeftButton, modifier, p)
        settle(0.4)
        return True
    note("  %s was lit at none of its points, %s" % (name, lit()))
    return False


def run():
    try:
        App.Console.AttachObserver(observe)
        doc = App.newDocument("PMIReferenceList")
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 60, 20, 10
        for x in (10, 30, 50):
            hole = body.newObjectAt("PartDesign::SubtractiveCylinder", "Hole")
            hole.Radius, hole.Height = 4, 10
            hole.Placement = App.Placement(V(x, 10, 0), App.Rotation())
        pmi = doc.addObject("PMI::AnnotationSet", "PMI")
        body.addObject(pmi)
        doc.recompute()
        # The holes are to be seen: what comes before the tip is hidden, as the
        # commands leave it
        for obj in body.Group:
            if obj.isDerivedFrom("PartDesign::Feature"):
                obj.Visibility = obj == body.Tip
        solid = body.SolidBodies[0]

        def face(point):
            return face_at(solid.Shape, point)

        # the wall of a hole, near its top: whichever side the view sees
        walls = []
        for x in (10, 30, 50):
            points = [V(x + 4 * math.cos(a), 10 + 4 * math.sin(a), z)
                      for z in (8.5, 7.0) for a in [math.radians(d) for d in range(0, 360, 30)]]
            walls.append((face(V(x + 4, 10, 5)), points))
        a, b, c = (w[0] for w in walls)
        top = (face(V(3, 3, 10)), [V(20, 3, 10), V(3, 3, 10), V(40, 17, 10)])
        front = (face(V(5, 0, 5)), [V(20, 0, 3), V(40, 0, 3), V(55, 0, 7)])

        def add(kind, name, sub, **props):
            obj = doc.addObject("PMI::" + kind, name)
            pmi.addObject(obj)
            for key, value in props.items():
                setattr(obj, key, value)
            obj.References = [(solid, [sub])]
            return obj

        dia = add("Dimension", "Diameter", a, Type="Diameter", Upper=0.1, Lower=-0.05)
        flat = add("GeometricTolerance", "Flatness", top[0], Characteristic="Flatness",
                   Value=0.05)
        doc.recompute()
        doc.clearUndos()
        view = Gui.ActiveDocument.ActiveView
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        settle(0.5)

        def on():
            return list(dia.References[0][1]) if dia.References else []

        def deviations():
            return (round(dia.Upper.Value, 6), round(dia.Lower.Value, 6))

        double_click_object(dia)
        check("on one hole there is no list, and the kinds a hole has",
              panel() is not None and lines() is None and kinds() == ["Diameter", "Radius"],
              (lines(), kinds()))
        # The user: "what's the difference between this and the + button beside" (1258)
        tip = " ".join(pick_button().toolTip().split())
        check("Pick's tooltip has its name and says that it replaces",
              tip.startswith("Pick Put it on") and "takes the place" in tip, tip)
        tip = " ".join(field(QtWidgets.QToolButton, "addElement").toolTip().split())
        check("the plus's says that it adds, and names Pick for the other",
              "is added" in tip and "use Pick" in tip, tip)
        pick_button().click()
        pump(10)
        click_face(*walls[1], modifier=Qt.ControlModifier)
        check("a click with Ctrl adds a hole: one diameter for both",
              on() == [a, b] and dia.Type == "Diameter" and dia.EquivalentText.startswith("2X")
              and deviations() == (0.1, -0.05), (on(), dia.EquivalentText, deviations(), said()))
        check("the list has a line for each", lines() == [a, b], lines())
        check("of two the distance can be had too",
              kinds() == ["Distance", "Diameter", "Radius"], kinds())
        pick_button().click()
        plus = part(QtWidgets.QToolButton, "addElement")
        plus.click()
        pump(10)
        check("the plus waits too", plus.isChecked() and pick_button().isChecked())
        click_face(*walls[2])
        check("with it a plain click adds one", on() == [a, b, c]
              and dia.EquivalentText.startswith("3X") and lines() == [a, b, c],
              (on(), dia.EquivalentText, said()))
        click_face(*walls[1], modifier=Qt.ControlModifier)
        check("a click with Ctrl on one that is in takes it out", on() == [a, c],
              (on(), said()))
        plus.click()
        pump(10)
        check("pressed again it waits no more",
              not plus.isChecked() and not pick_button().isChecked())
        field(QtWidgets.QListWidget, "elements").setCurrentRow(1)
        pick_button().click()
        pump(10)
        click_face(*walls[1])
        check("with a line selected the click takes that line's place", on() == [a, b],
              (on(), said()))
        pick_button().click()
        field(QtWidgets.QListWidget, "elements").setCurrentRow(0)
        part(QtWidgets.QToolButton, "removeElement").click()
        settle(0.2)
        check("the minus takes the selected line out", on() == [b] and lines() is None,
              (on(), lines(), said()))
        pick_button().click()
        pump(10)
        click_face(*walls[1], modifier=Qt.ControlModifier)
        check("the last one stays, and that is said", on() == [b] and bool(said()),
              (on(), said()))
        click_face(*walls[0])
        check("a plain click takes the place of all", on() == [a] and not said(), (on(), said()))
        click_face(*walls[2], modifier=Qt.ControlModifier)
        choose("Distance")
        check("the distance of two holes chosen, a row for each",
              dia.Type == "Distance" and near(round(dia.Nominal.Value, 6), 40)
              and part(QtWidgets.QLabel, "reference1") is not None and lines() is None,
              (dia.Type, dia.Nominal, said()))
        choose("Diameter")
        check("and the diameter again", dia.Type == "Diameter" and on() == [a, c]
              and part(QtWidgets.QLabel, "reference1") is None and not dia.SecondReferences
              and deviations() == (0.1, -0.05), (dia.Type, on(), deviations(), said()))
        click_face(*top)
        check("a flat face alone is refused, and nothing changes",
              dia.Type == "Diameter" and on() == [a, c] and bool(said()), (on(), said()))
        click_face(*front, modifier=Qt.ControlModifier)
        check("the second with Ctrl makes an angle of the two",
              dia.Type == "Angle" and near(round(dia.Nominal.Value, 6), 90),
              (dia.Type, dia.Nominal, said()))
        check("the length's deviations are off, and that is said",
              deviations() == (0.0, 0.0) and bool(said()), (deviations(), said()))
        pick_button().click()
        pick_button().click()
        pump(10)
        click_face(*walls[0])
        check("one side put on a hole makes a distance, and the deviations are back",
              dia.Type == "Distance" and dia.Condition == "Ok"
              and deviations() == (0.1, -0.05), (dia.Type, dia.Condition, deviations(), said()))
        press(QtWidgets.QDialogButtonBox.Ok)
        settle(0.3)
        check("OK is one undo step for all of it", doc.UndoCount == 1, doc.UndoNames)
        doc.undo()
        settle(0.2)
        check("one undo puts back the hole, the kind and the deviations",
              dia.Type == "Diameter" and on() == [a] and deviations() == (0.1, -0.05),
              (dia.Type, on(), deviations()))
        doc.recompute()

        double_click_object(flat)
        check("a tolerance has no kinds to choose of", panel() is not None and kinds() == [],
              kinds())
        pick_button().click()
        pump(10)
        click_face(*front, modifier=Qt.ControlModifier)
        check("it has the list", lines() == [top[0], front[0]]
              and list(flat.References[0][1]) == [top[0], front[0]], (lines(), said()))
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.2)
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
