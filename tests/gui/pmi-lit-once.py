"""An annotation under the pointer is lit in one colour, its panel up or not (register 1211)

The user, 2026-12-26, a panel up: "right now, Dimension has red preselection color, but
Dimension001 still has blue", and "it can still switch to blue under some condition".
Their highlight is blue. An annotation in edit lit itself and the view lit it as well:
finding the highlight's colour there already, the view made another of it, red.

A box with two lengths, a note, a tolerance and a datum, the highlight the user's blue.
Each is looked at under the pointer in the view, pointed at in the tree, and pointed at
there with the pointer on its strokes in the view just before: with no panel up, with the
panel opened on it, on another one, and gone on from one to the other by a press in the
view, by a click in the tree, and back; and selected.
Claims: no pixel of the other colour in any look; what is under the pointer is lit, one
selected in the selection's colour.
"""

import os
import re
import sys
import time
import traceback

import numpy as np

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


def frame_panel():
    """A tolerance's frame builder, while it is up"""
    return shown("PMITaskGeometricTolerance")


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


def pixel(at, view=None):
    """`view`: the view's widget, where many points are asked for: port() looks
    through every widget of the window for it"""
    ratio = (view or port()).devicePixelRatioF()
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




def shows(obj):
    """Whether the panel is up and is this annotation's"""
    p = panel()
    if p is None or p.property("annotation") != obj.Name:
        return False
    name = p.findChild(QtWidgets.QLabel, "annotationLabel")
    return name is not None and name.isVisible() and name.toolTip() == obj.Label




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


BLUE = QtGui.QColor(0, 4, 255)
RED = QtGui.QColor(255, 0, 55)
GREEN = QtGui.QColor(0, 255, 0)


def surface():
    """The widget the 3D view draws in"""
    return max((w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
                if w.isVisible() and w.inherits("QOpenGLWidget")), key=lambda w: w.width())


def count(image, colour):
    """Its pixels near a colour"""
    image = image.convertToFormat(QtGui.QImage.Format_RGBA8888)
    data = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), -1)
    data = data[:, : image.width() * 4].reshape(image.height(), image.width(), 4).astype(int)
    off = np.abs(data[:, :, :3] - [colour.red(), colour.green(), colour.blue()]).sum(axis=2)
    return int((off < 90).sum())


def around(image, obj):
    """The part of the picture an annotation is in"""
    view = port()
    ratio = view.devicePixelRatioF()
    at = [pixel(p, view) for p in strokes(obj)]
    box = QtCore.QRect(QtCore.QPoint(min(p.x() for p in at), min(p.y() for p in at)),
                       QtCore.QPoint(max(p.x() for p in at), max(p.y() for p in at)))
    box.adjust(-4, -4, 4, 4)
    return image.copy(QtCore.QRect(int(box.x() * ratio), int(box.y() * ratio),
                                   int(box.width() * ratio), int(box.height() * ratio)))


def look(name, obj, colour=BLUE):
    """The annotation as it is lit now: in this colour, and nothing in the other one"""
    image = surface().grab().toImage()
    red, lit = count(image, RED), count(around(image, obj), colour)
    if not check(name, red == 0 and lit > 20, "red %d, %s %d" % (red, colour.name(), lit)):
        image.save(os.path.join(OUT, re.sub(r"\W+", "-", name) + ".png"))


def dark():
    """The pointer beside everything, nothing pointed at"""
    corner = port().rect().topLeft() + QtCore.QPoint(6, 6)
    QtTest.QTest.mouseMove(*window(corner))
    settle(0.2)
    Gui.Selection.clearPreselection()
    settle(0.2)


def leave():
    """The pointer goes out of the view, as it does on the way to the tree"""
    w = surface()
    while w is not None and w is not Gui.getMainWindow():
        QtWidgets.QApplication.sendEvent(w, QtCore.QEvent(QtCore.QEvent.Leave))
        w = w.parentWidget()


def looks(name, body, obj, at, colour=BLUE):
    """Pointed at in each way"""
    way = obj.Name + "."
    dark()
    hover(at)
    look(name + ", in the view", obj, colour)
    leave()
    Gui.Selection.setPreselection(body, way)
    settle(0.2)
    look(name + ", in the tree after its strokes", obj, colour)
    dark()
    leave()
    Gui.Selection.setPreselection(body, way)
    settle(0.2)
    look(name + ", in the tree", obj, colour)
    hover(at)
    look(name + ", in the view after the tree", obj, colour)
    dark()


def run():
    try:
        App.Console.AttachObserver(observe)
        VIEW.SetUnsigned("HighlightColor", 0x0004FFFF)
        VIEW.SetUnsigned("SelectionColor", 0x00FF00FF)
        doc = App.newDocument("PMILitOnce")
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
        flat = add("GeometricTolerance", "Flatness", [V(5, 5, 10)],
                   Characteristic="Flatness", Value=0.05)
        datum = add("Datum", "Datum", [V(40, 5, 5)], Letter="A")
        doc.recompute()
        view = Gui.ActiveDocument.ActiveView
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        settle(0.5)
        everyone = [width, deep, text, flat, datum]
        spots = {}
        for obj in everyone:
            dark()
            spots[obj.Name] = spot(obj)
        if not check("precondition: each is found under the pointer", all(spots.values()), spots):
            return

        for obj in everyone:
            looks("no panel: " + obj.Name, body, obj, spots[obj.Name])

        # The panel opened on each: that one, and one beside it
        for obj, beside in ((width, deep), (deep, text), (text, width), (datum, width)):
            double_click_object(obj)
            check("precondition: the panel is up on " + obj.Name, shows(obj))
            looks("panel on %s: itself" % obj.Name, body, obj, spots[obj.Name])
            looks("panel on %s: %s" % (obj.Name, beside.Name), body, beside, spots[beside.Name])
            press(QtWidgets.QDialogButtonBox.Cancel)
            settle(0.3)
        double_click_object(flat)
        check("precondition: the frame's panel is up", frame_panel() is not None)
        looks("panel on Flatness: itself", body, flat, spots["Flatness"])
        looks("panel on Flatness: Width", body, width, spots["Width"])
        press(QtWidgets.QDialogButtonBox.Cancel)
        settle(0.3)

        # Gone on from one to the other, and back
        def by_press(obj):
            hover(spots[obj.Name])
            tap(spots[obj.Name])

        for how, go in (("a press", by_press), ("the tree", click_line)):
            double_click_object(width)
            for obj, other in ((deep, width), (width, deep), (text, width)):
                go(obj)
                # the one panel goes and the other comes, a moment after the click
                end = time.monotonic() + 10
                while not shows(obj) and time.monotonic() < end:
                    settle(0.1)
                check("precondition: by %s the panel went on to %s" % (how, obj.Name), shows(obj),
                      panel() is not None and panel().property("annotation"))
                Gui.Selection.clearSelection()
                settle(0.2)
                looks("on by %s to %s: itself" % (how, obj.Name), body, obj, spots[obj.Name])
                looks("on by %s to %s: %s" % (how, obj.Name, other.Name), body, other,
                      spots[other.Name])
            press(QtWidgets.QDialogButtonBox.Cancel)
            settle(0.3)

        # A selected one keeps the selection's colour under the pointer, panel or not
        click_line(deep)
        looks("selected, no panel: Depth", body, deep, spots["Depth"], GREEN)
        double_click_object(width)
        click_line(deep)
        looks("selected and in the panel: Depth", body, deep, spots["Depth"], GREEN)
        press(QtWidgets.QDialogButtonBox.Cancel)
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
