"""The Realistic look on this computer: pictures, colors at named points, time.

Not registered as a test. It lies in tests/gui beside window_picture.py, which
takes the pictures, and runs from there with the GUI test script of the platform:
    scripts/gui-test.sh tests/gui/realistic-look.py OUTDIR --timeout 170
It writes into GT_OUT:
    <scene>.png        the 3D view, always 1000 x 700 points of the screen
    numbers.txt        one line a value: scene, name, value; first what drew it
    result.txt         PASS / FAIL / INFO lines and DONE

LOOK=by-hand (the default until the look is in the program) sets its values
here: those of the view, metallic and roughness of each part, and no edge lines
by the draw style Shaded. LOOK=program only switches the view to Realistic.

Beside this file may lie realistic-look.expected.txt, the numbers.txt of the
computer compared with. Then each color is held against it, and one that is off
by more than 6 of 255, or a point that lies elsewhere, is a FAIL. The times are
only printed side by side. YARDSTICK=1 compares nothing: that computer's own run.
"""

import math
import os
import statistics
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vdesk_screen  # noqa: E402
from window_picture import per_point, view_point, widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LOOK = os.environ.get("LOOK", "by-hand")
WIDTH, HEIGHT = 1000, 700
V = App.Vector
VALUES = {
    "Render_PBREnvPreset": 0,
    "Render_PBREnvIntensity": 0.6,
    "Render_PBREnvBackground": True,
    "Render_PBREnvBlur": 0.6,
    "Render_PBREnvBackgroundBrightness": 2.08,
    "Render_Light": True,
    "Render_LightIntensity": 2.0,
    "Render_LightColor": (1.0, 1.0, 1.0),
    "Render_AO": True,
    "Render_AOMethod": 1,
    "Render_TemporalAccum": True,
    "RenderShadow_ShowGround": True,
    "RenderShadow_GroundTransparency": 1.0,
    "RenderShadow_Transparency": 0.45,
    "RenderShadow_SmoothBorder": 90,
}


def expected():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "realistic-look.expected.txt")
    if os.environ.get("YARDSTICK") or not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        rows = [line.rstrip("\n").split(" | ") for line in f if line.count(" | ") == 2]
    return {(row[0], row[1]): row[2].split() for row in rows}


EXPECTED = expected()
OFF = 6  # of 255


def number(scene, name, *values):
    """One line of numbers.txt, held against the yardstick's"""
    with open(os.path.join(OUT, "numbers.txt"), "a", encoding="utf-8") as f:
        f.write("%s | %s | %s\n" % (scene, name, " ".join(str(v) for v in values)))
    if not EXPECTED or name in ("drawn by", "kind of drawing"):
        return
    want = EXPECTED.get((scene, name))
    if want is None:
        check("%s, %s: the yardstick has it" % (scene, name), False)
    elif name.startswith("ms"):
        note("INFO %s, %s: %s here, %s there" % (scene, name, values[0], want[0]))
    else:
        color = max(abs(int(a) - int(b)) for a, b in zip(values[:3], want[:3]))
        place = max((abs(float(a) - float(b)) for a, b in zip(values[3:], want[3:])), default=0)
        check(
            "%s, %s: as on the yardstick" % (scene, name),
            color <= OFF and place <= 0.01,
            "off by %d of 255, %s here, %s there" % (color, values, tuple(want)),
        )


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(text + "\n")


def check(name, good, detail=""):
    note("%s %s | %s" % ("PASS" if good else "FAIL", name, detail))
    return good


def turn(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        time.sleep(0.004)


def add(doc, name, shape, color, metallic=None, roughness=None):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    obj.ViewObject.ShapeColor = color
    if LOOK == "by-hand":
        grey = max(color) - min(color) < 0.12
        for prop, value in (
            ("Render_Metallic", (0.7 if grey else 0.0) if metallic is None else metallic),
            ("Render_Roughness", (0.38 if grey else 0.42) if roughness is None else roughness),
        ):
            if prop not in obj.ViewObject.PropertiesList:
                obj.ViewObject.addProperty("App::PropertyFloat", prop, "Render")
            setattr(obj.ViewObject, prop, value)
    return obj


def assembly(doc, plate=(0.8, 0.8, 0.8), metallic=None):
    """A housing on a plate; the named points lie in the middle of faces"""

    if LOOK == "by-hand":
        note("INFO parts by hand: grey metallic 0.7 rough 0.38, colored 0 and 0.42")

    def soft(shape, r):
        return shape.makeFillet(r, shape.Edges)

    add(doc, "Plate", soft(Part.makeBox(120, 80, 10), 2), plate, metallic)
    add(doc, "Housing", soft(Part.makeBox(60, 50, 40, V(25, 15, 10)), 5), (0.10, 0.30, 0.62))
    add(doc, "Knob", Part.makeTorus(13, 5, V(92, 40, 32), V(1, 0, 0)), (0.85, 0.27, 0.05))
    return {
        "plate top": V(100, 8, 10),
        "plate in the knob's shadow": V(88, 75, 10),
        "plate front": V(60, 0, 5),
        "housing top": V(55, 40, 50),
        "housing front": V(55, 15, 30),
    }


def white(doc):
    points = assembly(doc, (1.0, 1.0, 1.0), 0.0)
    return points


def many(doc):
    """A thousand small parts and six tall ones, which throw long shadows"""
    kinds = [
        Part.makeBox(16, 10, 8),
        Part.makeCylinder(5, 14),
        Part.makeTorus(6, 2),
        Part.makeCone(6, 2, 12),
    ]
    colors = [
        (0.8, 0.8, 0.9), (0.1, 0.3, 0.7), (0.85, 0.25, 0.1), (0.8, 0.8, 0.9), (0.75, 0.6, 0.2)
    ]
    add(doc, "Plate", Part.makeBox(900, 600, 10), (0.8, 0.8, 0.9))
    for i in range(40):
        for j in range(25):
            part = add(doc, "Part", kinds[(i * 25 + j) % 4], colors[(i // 5 + j // 4) % 5])
            part.Placement.Base = V(12 + i * 22, 12 + j * 23, 12)
    for k in range(6):
        tall = add(doc, "Tall", Part.makeBox(60, 60, 160 + 20 * k), colors[k % 5])
        tall.Placement.Base = V(60 + k * 140, 250, 10)
    return {"tall one, top": V(790, 280, 270), "tall one, front": V(790, 250, 150)}


def style(view):
    view.ShadingType = "Realistic"
    # the room the numbers are of; the look has started with another since 1720
    view.Render_PBREnvPreset = 0
    turn(0.3)
    if LOOK != "by-hand":
        return
    view.DrawStyle = "Shaded"
    az, el = math.radians(-80), math.radians(48)
    view.Render_LightDirection = V(
        -math.cos(el) * math.cos(az), -math.cos(el) * math.sin(az), -math.sin(el)
    )
    missing = []
    note("INFO the look is set by hand: %s, edge lines off by DrawStyle Shaded" % VALUES)
    for name, value in VALUES.items():
        if name in view.PropertiesList:
            setattr(view, name, value)
        else:
            missing.append(name)
    check("this program has each value of the look", not missing, missing)


def size(view):
    """Bring the 3D view to one size, whatever the window around it takes"""
    window = Gui.getMainWindow()
    window.showNormal()
    for dock in window.findChildren(QtWidgets.QDockWidget):
        dock.hide()
    port = view.graphicsView().viewport()
    for _ in range(6):
        turn(0.25)
        dx, dy = WIDTH - port.width(), HEIGHT - port.height()
        if not dx and not dy:
            break
        window.resize(window.width() + dx, window.height() + dy)
    return port


def picture(port):
    """What the screen shows of the view, one pixel a point."""
    if vdesk_screen.available():
        image = vdesk_screen.widget_image(port)
        if image is None:
            raise RuntimeError("no picture from the private desktop: %s" % vdesk_screen.WHY)
        return per_point(image)
    return per_point(widget_image(port))


def drawn_anew(port):
    """The view drawn and read back: what is timed. On Windows a grab of the
    view alone has come back empty, so the picture is never taken from here."""
    return port.grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)


SOFTWARE = (
    "llvmpipe", "softpipe", "lavapipe", "swiftshader", "swrast", "warp",
    "basic render", "gdi generic", "software",
)  # fmt: skip


def drawn_by(name, view):
    info = view.getRenderInfo()
    words = ["%s: %s" % (key, info[key]) for key in sorted(info) if info[key]]
    number(name, "drawn by", ", ".join(words).replace(" | ", " / "))
    card = " ".join(str(info.get(key, "")) for key in ("adapter", "device")).lower()
    soft = any(word in card for word in SOFTWARE)
    number(name, "kind of drawing", "SOFTWARE DRAWING, no card" if soft else "a graphics card")


def scene(name, build):
    doc = App.newDocument(name)
    points = build(doc)
    doc.recompute()
    view = Gui.ActiveDocument.ActiveView
    view.viewIsometric()
    port = size(view)
    style(view)
    view.fitAll()
    turn(2.5)
    image = picture(port)
    image.save(os.path.join(OUT, name + ".png"))
    sizes = ((port.width(), port.height()), (image.width(), image.height()))
    if not check(
        "%s: the view and its picture are %d x %d" % (name, WIDTH, HEIGHT),
        sizes == ((WIDTH, HEIGHT), (WIDTH, HEIGHT)),
        sizes + ("pixels a point %.2f" % port.devicePixelRatioF(),),
    ):
        App.closeDocument(doc.Name)
        return
    drawn_by(name, view)
    # the background, and a light and a dark corner of it
    for what, x, y in (("left", 0.03, 0.5), ("top", 0.35, 0.03), ("bottom", 0.35, 0.97)):
        color = image.pixelColor(int(x * image.width()), int(y * image.height()))
        number(name, "background " + what, *color.getRgb()[:3])
    seen = []
    for what, point in points.items():
        at = view_point(view, *view.getPointOnViewport(point))
        x, y = at.x(), at.y()
        # the middle of 5 x 5 pixels, so that one of them does not decide
        around = [
            image.pixelColor(x + i, y + j).getRgb()[:3] for i in range(-2, 3) for j in range(-2, 3)
        ]
        color = tuple(int(statistics.median(c[k] for c in around)) for k in range(3))
        seen.append(color)
        place = ("%.3f" % (x / image.width()), "%.3f" % (y / image.height()))
        number(name, what, *(color + place))
    check("%s: the parts are drawn" % name, len(set(seen)) > 1, seen)
    # time: the camera turns a little for each picture, so that each is drawn anew
    camera = view.getCameraNode()
    start = App.Rotation(*camera.orientation.getValue().getValue())
    times = []
    for i in range(25):
        camera.orientation.setValue(*(App.Rotation(V(0, 0, 1), 0.5 * (i + 1)) * start).Q)
        begin = time.perf_counter()
        drawn_anew(port)
        times.append((time.perf_counter() - begin) * 1000)
    times = sorted(times[5:])
    number(name, "ms a picture, by grab() of the view, median", "%.1f" % statistics.median(times))
    number(name, "ms a picture, by grab() of the view, best", "%.1f" % times[0])
    App.closeDocument(doc.Name)


def run():
    try:
        prefs = App.ParamGet("User parameter:BaseApp/Preferences/View")
        prefs.SetBool("ShowNaviCube", False)
        App.ParamGet("User parameter:BaseApp/Preferences/NotificationArea").SetBool(
            "NotificationAreaEnabled", False
        )
        for name, build in (("assembly", assembly), ("white", white), ("many", many)):
            scene(name, build)
        check("through", True)
    except Exception:
        note("FAIL stopped | " + traceback.format_exc()[-900:])
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
