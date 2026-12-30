"""A line of the panel's list lights its element, and Delete takes it out (register 1143).

A Body with two holes, by itself and in a Part that stands elsewhere; a diameter
on both holes, a distance between the holes, a flatness on the top. The panel up:

  - the pointer on a line of the list lights that element in the 3D view, the next
    line the other one; off the list nothing is lit;
  - so do the rows From and To of a distance, and Reference where it is one
    element;
  - a line pointed at while the panel goes on to another annotation, or closes,
    leaves nothing lit;
  - Delete with the list in hand takes the selected line out, as "-" does; the
    annotation, which is selected in the tree, is not deleted by it; the last line
    stays, and with no line selected nothing happens.

  scripts/gui-test.sh tests/gui/pmi-list-lights.py /tmp/pmi-list-lights
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGLWidgets, QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
# the key a Mac's keyboard calls delete is Backspace, and the program's Delete goes by it
DELETE = Qt.Key_Backspace if sys.platform == "darwin" else Qt.Key_Delete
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


def field(kind, name):
    for w in Gui.getMainWindow().findChildren(kind, name):
        if w.isVisible():
            return w
    return None


def elements():
    return field(QtWidgets.QListWidget, "elements")


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            settle(0.3)
            return


def lit():
    """The element lit in the 3D view, by its name in the part"""
    pre = Gui.Selection.getPreselection()
    if not pre or not pre.ObjectName or not pre.SubElementNames:
        return ""
    return pre.SubElementNames[0].split(".")[-1]


def picture():
    """What the 3D view shows"""
    for w in Gui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget):
        if w.isVisible() and w.width() > 200:
            return w.grabFramebuffer().convertToFormat(QtGui.QImage.Format_RGB32)
    raise AssertionError("no 3D view")


def differ(a, b):
    """How many of the pixels looked at are drawn otherwise"""
    return sum(1 for x in range(0, a.width(), 3) for y in range(0, a.height(), 3)
               if a.pixel(x, y) != b.pixel(x, y))


def point_at(widget, pos=None):
    """The pointer onto a widget of the panel, as it comes there: by a move"""
    pos = pos if pos is not None else widget.rect().center()
    at = QtCore.QPointF(pos)
    if not isinstance(widget.parent(), QtWidgets.QAbstractItemView):
        QtWidgets.QApplication.sendEvent(
            widget, QtGui.QEnterEvent(at, at, QtCore.QPointF(widget.mapToGlobal(pos))))
    QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(
        QtCore.QEvent.MouseMove, at, QtCore.QPointF(widget.mapToGlobal(pos)),
        Qt.NoButton, Qt.NoButton, Qt.NoModifier))
    settle(0.3)


def leave(widget):
    QtWidgets.QApplication.sendEvent(widget, QtCore.QEvent(QtCore.QEvent.Leave))
    settle(0.3)


def point_at_line(row):
    box = elements()
    point_at(box.viewport(), box.visualItemRect(box.item(row)).center())


def run_in(where, moved):
    doc = App.newDocument("PMIListLights")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 60, 20, 10
    for x in (15, 45):
        hole = body.newObjectAt("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height = 6, 10
        hole.Placement = App.Placement(V(x, 10, 0), App.Rotation())
    if moved:
        part = doc.addObject("App::Part", "Part")
        part.addObject(body)
        part.Placement = App.Placement(V(200, 50, 0), App.Rotation(V(0, 0, 1), 20))
    pmi = doc.addObject("PMI::AnnotationSet", "PMI")
    body.addObject(pmi)
    doc.recompute()
    for obj in body.Group:
        if obj.isDerivedFrom("PartDesign::Feature"):
            obj.Visibility = obj == body.Tip
    solid = body.SolidBodies[0]
    one, two = (face_at(solid.Shape, V(x + 6, 10, 5)) for x in (15, 45))
    top = face_at(solid.Shape, V(3, 3, 10))

    def add(kind, name, first, second=None, **props):
        obj = doc.addObject("PMI::" + kind, name)
        pmi.addObject(obj)
        for key, value in props.items():
            setattr(obj, key, value)
        obj.References = [(solid, first)]
        if second:
            obj.SecondReferences = [(solid, second)]
        return obj

    both = add("Dimension", "Both", [one, two], Type="Diameter")
    apart = add("Dimension", "Apart", [one], [two], Type="Distance", SecondKind="Axis",
                ReferenceKind="Axis")
    flat = add("GeometricTolerance", "Flat", [top], Characteristic="Flatness", Value=0.05)
    doc.recompute()
    doc.clearUndos()
    Gui.ActiveDocument.ActiveView.viewIsometric()
    Gui.SendMsgToActiveView("ViewFit")
    settle(0.6)

    # ---- the list ----
    both.ViewObject.doubleClicked()
    settle(0.5)
    box = elements()
    if not check(where + "the panel has the list", box is not None and box.count() == 2):
        return
    rest = picture()
    point_at_line(0)
    first = picture()
    check(where + "a line pointed at lights its element", lit() == one and differ(rest, first) > 20,
          (lit(), one, differ(rest, first)))
    point_at_line(1)
    second = picture()
    check(where + "the next line the other one",
          lit() == two and differ(first, second) > 20 and differ(rest, second) > 20,
          (lit(), two, differ(first, second)))
    leave(box.viewport())
    check(where + "off the list nothing is lit", lit() == "" and differ(rest, picture()) == 0,
          (lit(), differ(rest, picture())))

    # ---- the panel goes on, and closes, with a line pointed at ----
    point_at_line(0)
    held = lit()
    apart.ViewObject.doubleClicked()
    settle(0.5)
    check(where + "the panel gone on, nothing is left lit", held == one and lit() == "",
          (held, lit()))
    for i, face in ((0, one), (1, two)):
        label = field(QtWidgets.QLabel, "reference%d" % i)
        point_at(label)
        on = lit()
        leave(label)
        check(where + ("From", "To")[i] + " lights its element, and off again",
              on == face and lit() == "", (on, face, lit()))
    flat.ViewObject.doubleClicked()
    settle(0.5)
    label = field(QtWidgets.QLabel, "reference0")
    point_at(label)
    check(where + "Reference too, where it is one element", lit() == top, (lit(), top))
    press(QtWidgets.QDialogButtonBox.Cancel)
    check(where + "the panel closed, nothing is left lit", held == one and lit() == "", lit())

    # ---- Delete ----
    both.ViewObject.doubleClicked()
    settle(0.3)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(both)
    settle(0.3)
    box = elements()
    box.setFocus()
    QtTest.QTest.keyClick(box, DELETE)
    settle(0.3)
    there = doc.getObject("Both") is not None
    check(where + "Delete with no line selected does nothing",
          there and list(both.References[0][1]) == [one, two], there)
    if there and elements() is not None:
        box = elements()
        box.setFocus()
        box.setCurrentRow(0)
        QtTest.QTest.keyClick(box, DELETE)
        settle(0.3)
        there = doc.getObject("Both") is not None
        check(where + "Delete takes the selected line out, and not the annotation",
              there and list(both.References[0][1]) == [two],
              there and both.References)
    press(QtWidgets.QDialogButtonBox.Cancel)
    check(where + "Cancel puts it back", doc.getObject("Both") is not None
          and list(both.References[0][1]) == [one, two])
    App.closeDocument(doc.Name)
    settle(0.3)


def run():
    try:
        App.Console.AttachObserver(observe)
        run_in("a Body: ", False)
        run_in("in a moved Part: ", True)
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
    # A Delete that reached the program's command may ask: closed and said
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        note("FAIL a modal dialog came up | " + str(getattr(w, "text", lambda: "")()))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
