"""An annotation lit: under the pointer, selected, and in its panel; not by its face.

A PartDesign Body -- a 40 x 20 x 10 box -- and its width, a dimension that
stands beside the part. What the 3D view shows is read from the view's own
frame (QOpenGLWidget.grabFramebuffer), at the dimension's strokes and at the
outline of its two faces. Once by the render engine and once by the old Coin
rendering, and with three pairs of colours for "under the pointer" and
"selected": the ones a user reported it with (blue and green), the
defaults, and the annotation's own colour for both. What is checked
(register 1112):

  - at rest the annotation is drawn in its own colour;
  - with the pointer over it, it and the outline of its faces are drawn in
    the colour of what the pointer is over; selected, both in the
    selection's colour; the two differ;
  - where a highlight is the annotation's own colour, the annotation lit
    is drawn in another colour, the one an edge of that colour is lit in;
  - one of its faces under the pointer, or selected, leaves it in its own
    colour (register 1156; until then it lit with the face);
  - with its panel up, the pointer over its strokes lights it the same way,
    and it is as at rest again when the pointer leaves;
  - a new annotation has the colour annotations had in the 3D view until
    stage 33, (39, 90, 209): the default of then, (26, 64, 153), drawn with
    its colour twice. A document that stored the default of then is drawn
    in the default of now when opened, and is not changed by that; a colour
    that was set is drawn as set, before and after.

  scripts/gui-test.sh tests/gui/pmi-light.py /tmp/pmi-light
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGLWidgets, QtTest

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
    if not pre or not pre.Object:
        return ""
    # the object itself, or the last object of the way to it through its part
    subs = pre.SubElementNames
    way = [n for n in (subs[0].split(".") if subs else []) if n]
    return way[-1] if way and pre.Object.Document.getObject(way[-1]) else pre.Object.Name


def move_to(p):
    """The pointer comes to a pixel of the 3D view"""
    QtTest.QTest.mouseMove(*window(p + QtCore.QPoint(3, 0)))
    settle(0.2)
    QtTest.QTest.mouseMove(*window(p))
    settle(0.3)


def value_strokes(dim):
    """Points on the strokes of a dimension's value: their middles"""
    pts = []
    for edge in dim.Presentation.childShapes()[1].Edges:
        try:
            pts.append(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        except Exception:
            pass
    return pts


def strokes(obj):
    """Points on what is drawn of an annotation: the middles of its strokes"""
    pts = []
    for edge in obj.Presentation.Edges:
        try:
            pts.append(edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter)))
        except Exception:
            pass
    return pts


RENDER = VIEW.GetGroup("Render")
OWN = (39, 90, 209)  # the colour a new annotation has
FORMER = (26, 64, 153)  # the one it had until stage 33, (0.1, 0.25, 0.6): drawn as OWN then


def packed(rgb):
    return (rgb[0] << 24) | (rgb[1] << 16) | (rgb[2] << 8) | 0xFF


def far(a, b):
    """How far two colours are apart: the most of the three channels"""
    return max(abs(x - y) for x, y in zip(a, b))


def same(a, b):
    return far(a, b) <= 48


def frame():
    """What the 3D view shows, and how a point of the model is found in it"""
    view = port()
    gl = view.findChildren(QtOpenGLWidgets.QOpenGLWidget)
    gl = gl[0] if gl else view
    img = gl.grabFramebuffer()
    ratio = img.width() / float(max(1, gl.width()))

    def at(p):
        q = gl.mapFromGlobal(view.mapToGlobal(pixel(p, view)))
        return int(q.x() * ratio), int(q.y() * ratio)

    return img, at


def colour(points, reach=3):
    """The colour drawn at points of the model: of the most coloured pixel
    near each, the one most of them agree on"""
    img, at = frame()
    found = {}
    for point in points:
        x0, y0 = at(point)
        best = None
        for y in range(y0 - reach, y0 + reach + 1):
            for x in range(x0 - reach, x0 + reach + 1):
                if not (0 <= x < img.width() and 0 <= y < img.height()):
                    continue
                c = QtGui.QColor(img.pixel(x, y))
                rgb = (c.red(), c.green(), c.blue())
                if best is None or max(rgb) - min(rgb) > max(best) - min(best):
                    best = rgb
        if best is not None:
            found.setdefault(tuple(v // 32 for v in best), []).append(best)
    if not found:
        return (0, 0, 0)
    most = max(found.values(), key=len)
    return tuple(sum(c[i] for c in most) // len(most) for i in range(3))


def away():
    """The pointer over nothing"""
    move_to(QtCore.QPoint(40, port().height() - 40))
    settle(0.3)


def look():
    """The part from the top, with room around it for what stands beside it"""
    pump(30)
    view = Gui.ActiveDocument.ActiveView
    view.viewTop()
    view.setCameraType("Orthographic")
    Gui.SendMsgToActiveView("ViewFit")
    pump(20)
    cam = view.getCameraNode()
    cam.height.setValue(cam.height.getValue() * 1.8)
    settle(0.6)


def run():
    saved = (RENDER.GetString("Type", "Default"), VIEW.GetInt("AntiAliasing", 3))
    try:
        App.Console.AttachObserver(observe)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        pump(30)
        VIEW.SetInt("AntiAliasing", 0)
        pairs = (
            ("blue and green", (0, 4, 255), (0, 255, 0)),
            ("the defaults", (225, 225, 20), (28, 173, 28)),
            ("its own colour", OWN, OWN),
        )
        for kind in ("Default", "Legacy"):
            RENDER.SetString("Type", kind)
            settle(0.5)
            doc = App.newDocument("PMILight" + kind)
            body = doc.addObject("PartDesign::Body", "Body")
            box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
            box.Length, box.Width, box.Height = 40, 20, 10
            doc.recompute()
            Gui.activateWorkbench("PMIWorkbench")
            pump(30)
            look()
            pick(doc, body, box, V(0, 10, 5), V(40, 10, 5))
            Gui.runCommand("PMI_Dimension")
            pump(20)
            width = newest(doc, "PMI::Dimension")
            press(QtWidgets.QDialogButtonBox.Ok)
            Gui.Selection.clearSelection()
            if not check("%s: the part has its width, beside it" % kind,
                         width is not None and panel() is None
                         and width.Plane.Base.y > 20, width and width.Plane.Base):
                continue
            width.ViewObject.LineWidth = 3
            # an edge of the annotation's colour, to compare with
            box.ViewObject.LineColor = tuple(v / 255.0 for v in OWN)
            box.ViewObject.LineWidth = 3
            doc.recompute()
            settle(0.5)
            label = value_strokes(width)
            sides = [V(0, y, 10) for y in (4, 8, 12, 16)] + [V(40, y, 10) for y in (4, 8, 12, 16)]
            edge = [V(x, 0, 10) for x in (8, 14, 20, 26, 32)]
            for name, lit, selected in pairs:
                where = "%s, %s" % (kind, name)
                VIEW.SetUnsigned("HighlightColor", packed(lit))
                VIEW.SetUnsigned("SelectionColor", packed(selected))
                Gui.Selection.clearSelection()
                away()
                rest = colour(label)
                check("%s: at rest it is drawn in its own colour" % where, same(rest, OWN), rest)

                # what an edge of its colour does: the highlight's colour, or
                # another where the view finds the two too close
                move_to(pixel(V(20, 0, 10)))
                pre = Gui.Selection.getPreselection()
                hovered_edge = colour(edge)
                check("%s: an edge of its colour under the pointer is not left as it was"
                      % where, bool(pre.SubElementNames) and far(hovered_edge, OWN) > 60,
                      (pre.SubElementNames, hovered_edge))

                # under the pointer
                grip = label[len(label) // 2]
                lit_object = hover(grip)
                got, outline = colour(label), colour(sides)
                check("%s: under the pointer it is drawn as an edge of its colour is, and not "
                      "as at rest" % where,
                      lit_object == width.Name and far(got, rest) > 60
                      and same(got, hovered_edge), (lit_object, got, hovered_edge, lit))
                if far(lit, OWN) > 150:
                    check("%s: which is the colour of what the pointer is over" % where,
                          same(got, lit), (got, lit))
                check("%s: and so is the outline of its faces" % where, same(outline, got),
                      (outline, got))
                hovered = got

                # selected
                away()
                Gui.Selection.addSelection(width)
                settle(0.4)
                got, outline = colour(label), colour(sides)
                if selected == OWN:
                    check("%s: selected it is drawn in another colour than its own" % where,
                          far(got, OWN) > 60, got)
                else:
                    check("%s: selected it is drawn in the selection's colour" % where,
                          same(got, selected), (got, selected))
                    check("%s: which is not the one of under the pointer" % where,
                          not same(got, hovered), (got, hovered))
                check("%s: and so is the outline of its faces, selected" % where,
                      same(outline, got), (outline, got))
                Gui.Selection.clearSelection()
                settle(0.3)

                # not by one of its faces: the pointer over the face seen edge on
                Gui.Selection.setPreselection(body, "%s.%s" % (box.Name, face_at(box.Shape,
                                                                              V(0, 10, 5))))
                settle(0.4)
                got = colour(label)
                check("%s: a face of it under the pointer leaves it in its own colour" % where,
                      same(got, OWN), (got, OWN))
                Gui.Selection.clearPreselection()
                pick(doc, body, box, V(0, 10, 5))
                settle(0.4)
                got = colour(label)
                check("%s: the face selected leaves it in its own colour" % where,
                      same(got, OWN), (got, OWN))
                Gui.Selection.clearSelection()
                settle(0.3)

                # in its panel
                double_click_object(width)
                away()
                up = panel() is not None
                rest = colour(label)
                move_to(pixel(grip))
                got = colour(label)
                check("%s: with its panel up, the pointer over it lights it the same way" % where,
                      up and same(rest, OWN) and same(got, hovered), (up, rest, got, hovered))
                away()
                got = colour(label)
                check("%s: and it is as at rest when the pointer leaves" % where, same(got, OWN),
                      got)
                press(QtWidgets.QDialogButtonBox.Cancel)
                settle(0.3)
            # a document of before: what it stored as its colour was the
            # default of then, which the 3D view drew as the default of now
            VIEW.RemUnsigned("HighlightColor")
            VIEW.RemUnsigned("SelectionColor")
            name = width.Name
            for said, stored, drawn in (
                ("the default of before", FORMER, OWN),
                ("a colour that was set", (128, 51, 51), (128, 51, 51)),
            ):
                where = "%s, %s" % (kind, said)
                width = doc.getObject(name)
                width.ViewObject.Color = tuple(v / 255.0 for v in stored)
                settle(0.3)
                away()
                got = colour(value_strokes(width))
                check("%s: set by hand it is drawn as set" % where, same(got, stored),
                      (got, stored))
                path = os.path.join(OUT, "light-%s-%d.FCStd" % (kind, stored[0]))
                doc.saveAs(path)
                App.closeDocument(doc.Name)
                settle(0.5)
                doc = App.openDocument(path)
                settle(1.0)
                look()
                away()
                width = doc.getObject(name)
                got = colour(value_strokes(width))
                check("%s: a document that stored it is drawn in %s when opened"
                      % (where, "the colour annotations had in the 3D view" if drawn == OWN
                         else "that colour"),
                      same(got, drawn) and far(got, FORMER) > 12, (got, drawn))
                check("%s: and opening it leaves the document unchanged" % where,
                      not Gui.getDocument(doc.Name).Modified)
            App.closeDocument(doc.Name)
            settle(0.5)
        VIEW.RemUnsigned("HighlightColor")
        VIEW.RemUnsigned("SelectionColor")
        check("nothing was reported as an error", not reported, reported[:3])
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        VIEW.RemUnsigned("HighlightColor")
        VIEW.RemUnsigned("SelectionColor")
        RENDER.SetString("Type", saved[0])
        VIEW.SetInt("AntiAliasing", saved[1])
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
