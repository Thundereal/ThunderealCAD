# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is drawn at a constant size on the screen has it on every frame of a zoom (register 1474).

The user: "the auto zoomed features are delayed be one or two frames, so one can see them jump in
size. is it possible to make them not jump?" The backend drew a frame with its camera and the
scale of the frame before: the traversal that told the scale runs after it.

Two squares of 1 x 1 under a SoAutoZoomTranslation, as an origin's axes and a coordinate system's
are, the yellow one at the world's origin, the cyan one off it, over a box that is scaled. A frame
is taken as an event loop turn draws it: the camera set, Coin's sensors run, one frame. Claims:
  0. the instrument: both are found in the settled frames, of one size at every zoom, while the
     box changes its own;
  1. on the first frame after each step of a zoom by the wheel, in and out, and with an
     orthographic and a perspective camera, both are their settled size within 1 px; how many
     frames it took is said;
  2. the same on every frame of a run of 12 steps drawn one after the other, as an animated zoom;
  3. a picture grabbed between two frames has the size of its own camera;
  4. two views of one document side by side, one zoomed far in: each has its own size, the other's
     zoom changes nothing of it. GT_CANVAS=1: this one alone, the two drawn by one canvas (the
     UnifiedCanvas preference), where all cells had the scale of one.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from pivy import coin
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KIND = os.environ.get("GT_RENDER_TYPE") or ""
CANVAS = os.environ.get("GT_CANVAS") == "1"
DOC = "AutoZoom"
SIZE = 5.0   # fifths of a tenth of the view's height: some 90 px of 900


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(ms):
    QTest.qWait(ms)


def mw():
    return FreeCADGui.getMainWindow()


def views():
    return FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor")


def gl_of(view):
    w = view.graphicsView()
    found = w.findChildren(QOpenGLWidget)
    return found[0] if found else w


def square(colour, at):
    """A square that faces the camera of the test, at a constant size on the screen"""
    root = coin.SoSeparator()
    move = coin.SoTranslation()
    move.translation.setValue(*at)
    zoom = coin.SoType.fromName("SoAutoZoomTranslation").createInstance()
    zoom.getField("scaleFactor").setValue(SIZE)
    light = coin.SoLightModel()
    light.model.setValue(coin.SoLightModel.BASE_COLOR)
    paint = coin.SoBaseColor()
    paint.rgb.setValue(*colour)
    points = coin.SoCoordinate3()
    points.point.setValues(0, 4, [(-.5, -.5, 0), (.5, -.5, 0), (.5, .5, 0), (-.5, .5, 0)])
    face = coin.SoFaceSet()
    face.numVertices.setValue(4)
    for node in (move, zoom, light, paint, points, face):
        root.addChild(node)
    return root


COLOURS = {"at the origin": (1, 1, 0), "off it": (0, 1, 1)}


def sizes(img):
    """The two squares' width and height, and the red box's, or None for one not found"""
    img = img.convertToFormat(QtGui.QImage.Format_RGB888)
    w, h, line = img.width(), img.height(), img.bytesPerLine()
    data = bytes(img.constBits())
    spans = {}
    for y in range(0, h):
        row = data[y * line:y * line + 3 * w]
        for x in range(0, w):
            r, g, b = row[3 * x], row[3 * x + 1], row[3 * x + 2]
            if r > 200 and g > 200 and b < 90:
                key = "at the origin"
            elif g > 200 and b > 200 and r < 90:
                key = "off it"
            elif r > 120 and g < 60 and b < 60:
                key = "box"
            else:
                continue
            s = spans.setdefault(key, [x, x, y, y])
            s[0] = min(s[0], x)
            s[1] = max(s[1], x)
            s[2] = min(s[2], y)
            s[3] = max(s[3], y)
    return {k: (s[1] - s[0] + 1, s[3] - s[2] + 1) for k, s in spans.items()}


def one_frame(view):
    manager = coin.SoDB.getSensorManager()
    manager.processTimerQueue()
    manager.processDelayQueue(True)
    return gl_of(view).grabFramebuffer()


def settled(view):
    for _ in range(4):
        pump(150)
        gl_of(view).update()
    pump(200)
    return sizes(gl_of(view).grabFramebuffer())


def off(a, b):
    """How far the squares' sizes in `a` are from those in `b`, px; None where one is missing"""
    if any(k not in a or k not in b for k in COLOURS):
        return None
    return max(abs(a[k][i] - b[k][i]) for k in COLOURS for i in (0, 1))


def zoom_by(view, factor):
    cam = view.getCameraNode()
    if hasattr(cam, "height"):
        cam.height.setValue(cam.height.getValue() * factor)
        return
    # a perspective camera comes nearer, as the wheel has it
    rot = cam.orientation.getValue()
    ahead = rot.multVec(coin.SbVec3f(0, 0, -1))
    d = cam.focalDistance.getValue()
    cam.position.setValue(cam.position.getValue() + ahead * (d * (1 - factor)))
    cam.focalDistance.setValue(d * factor)


def frames_until_right(view, want):
    """The sizes on the first frame, and the number of the frame that has the settled ones"""
    first = None
    for n in range(1, 7):
        got = sizes(one_frame(view))
        if first is None:
            first = got
        d = off(got, want)
        if d is not None and d <= 1:
            return first, n
    return first, None


def stepped(view, camera):
    start = settled(view)
    check("0. %s: both squares and the box are found" % camera,
          all(k in start for k in (*COLOURS, "box")), start)
    for name, factor in (("in", 0.7), ("out", 1 / 0.7), ("far in", 0.4), ("far out", 2.5)):
        # what the settled size is there, seen first; then back, and the step itself
        before = settled(view)
        zoom_by(view, factor)
        want = settled(view)
        zoom_by(view, 1 / factor)
        settled(view)
        check("0. %s, zoomed %s: the settled squares have one size, the box another"
              % (camera, name),
              off(before, want) is not None and off(before, want) <= 1
              and before.get("box") != want.get("box"), (before, want))
        zoom_by(view, factor)
        first, n = frames_until_right(view, want)
        check("1. %s, zoomed %s: the first frame has the size" % (camera, name),
              n == 1, "first %s, settled %s, right on frame %s" % (first, want, n))


def run_of_steps(view, camera):
    want = settled(view)
    worst = []
    for i in range(12):
        zoom_by(view, 0.93 if i < 6 else 1 / 0.93)
        worst.append(off(sizes(one_frame(view)), want))
    check("2. %s: every frame of a run of 12 has the size" % camera,
          all(d is not None and d <= 1 for d in worst), "off by %s px" % worst)


def grabbed(view):
    want = settled(view)
    zoom_by(view, 0.5)
    path = os.path.join(OUT, "grabbed.png")
    size = gl_of(view).grabFramebuffer().size()
    view.saveImage(path, size.width(), size.height(), "Current")
    got = sizes(QtGui.QImage(path))
    zoom_by(view, 2)
    again = settled(view)
    check("3. a picture saved between two frames has its own camera's size",
          off(got, want) is not None and off(got, want) <= 2, (got, want, again))


def add_squares(view):
    scene = view.getSceneGraph()
    for name, at in (("at the origin", (0, 0, 0)), ("off it", (9, 5, 0))):
        node = square(COLOURS[name], at)
        node.setName("AutoZoomSquare")
        scene.addChild(node)


def state_has_squares(view):
    scene = view.getSceneGraph()
    return any(scene.getChild(i).getName().getString() == "AutoZoomSquare"
               for i in range(scene.getNumChildren()))


def side_by_side():
    view = views()[0]
    alone = settled(view)
    FreeCADGui.runCommand("Std_ViewSplitRight")
    pump(1500)
    both = views()
    if not check("4. there are two views", len(both) == 2, len(both)):
        return
    for v in both:
        if v.getSceneGraph().getNumChildren() and not state_has_squares(v):
            add_squares(v)
        look(v)
    pump(800)

    def found():
        frame = mw().centralWidget().grab().toImage()
        note("INFO the picture of both %dx%d" % (frame.width(), frame.height()))
        half = frame.width() // 2
        return [sizes(frame.copy(x, 0, half, frame.height())) for x in (0, half)]

    for v in both:
        settled(v)
    before = found()
    check("4. in each view both squares are found", all(k in s for s in before for k in COLOURS),
          (before, alone))
    for i, name in enumerate(("first", "second")):
        zoom_by(both[i], 0.3)
        for v in both:
            settled(v)
        after = found()
        check("4. the %s view zoomed in: the sizes of both are as they were" % name,
              all(off(a, b) is not None and off(a, b) <= 1 for a, b in zip(after, before)),
              (before, after))
        zoom_by(both[i], 1 / 0.3)
        for v in both:
            settled(v)


def look(view):
    """From above, the squares in the picture at every zoom of the test"""
    view.viewTop()
    pump(300)
    cam = view.getCameraNode()
    cam.position.setValue(4, 2, 200)
    cam.focalDistance.setValue(200)
    if hasattr(cam, "height"):
        cam.height.setValue(100)
    pump(200)


def run():
    try:
        mw().resize(1200, 900)
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        if KIND:
            prefs.GetGroup("Render").SetString("Type", KIND)
        prefs.SetBool("UseNavigationAnimations", False)
        prefs.SetBool("ShowNaviCube", False)
        prefs.SetBool("CornerCoordSystem", False)
        prefs.SetBool("UnifiedCanvas", CANVAS)
        note("INFO render type %s, share %s" % (KIND or "the platform's default",
                                                os.environ.get("FC_BGFX_READBACK_SHARE", "on")))
        doc = FreeCAD.newDocument(DOC)
        box = doc.addObject("Part::Box", "Box")
        box.Placement.Base = FreeCAD.Vector(-4, -22, -5)
        box.Length, box.Width, box.Height = 8, 8, 1
        doc.recompute()
        box.ViewObject.ShapeColor = (0.8, 0.0, 0.0)
        box.ViewObject.DisplayMode = "Shaded"
        view = views()[0]
        add_squares(view)
        for camera in () if CANVAS else ("Orthographic", "Perspective"):
            view.setCameraType(camera)
            look(view)
            stepped(view, camera)
            run_of_steps(view, camera)
        view.setCameraType("Orthographic")
        look(view)
        if not CANVAS:
            grabbed(view)
        look(view)
        side_by_side()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if DOC in FreeCAD.listDocuments():
            FreeCAD.closeDocument(DOC)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
