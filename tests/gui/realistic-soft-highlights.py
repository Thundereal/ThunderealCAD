"""Light parts stay apart in Realistic where they mirror a lamp (1721).

A screen ends at white, light does not. Seen from some sides the flat top of a
grey part, of a steel one and of a white one were the same white sheet, without
edges between them. Two things are done about it: the Studio's main light is
wider and weaker where parts mirror it (EnvRooms, the C++ tests), and what is
lit brighter than 0.7 is softened towards white instead of being cut off there.

Claims, for plates of plain grey, of steel and of plain white:
  - turned by 250 and by 270 degrees grey and steel are below 245 of 255, and
    the white one is lighter than both; it stays white, above 235;
  - of three white blocks the two that are alike, and so are drawn in one go,
    look as the third does, to a level;
  - what is darker is not touched, nor the background, to the last bit;
  - the see-through part is softened as well;
  - a selected part has the selection's color either way;
  - the value belongs to the look: Classic has none of it, and there it changes
    nothing when it is set; a view where the user has set it keeps it.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Materials
import Part
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STEEL = "4b849c55-6b3a-4f75-a055-40c0d0324596"
KNEE = "Render_PBRHighlightKnee"
V = App.Vector


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return good


def turn(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def picture(view, name):
    turn(1.0)
    img = widget_image(view.graphicsView().viewport())
    img.save(os.path.join(OUT, name + ".png"))
    return img


def at(view, img, point):
    """The color the picture has where a point of the scene is"""
    widget = view.graphicsView().viewport()
    scale = img.width() / (widget.width() * widget.devicePixelRatioF())
    x, y = view.getPointOnViewport(point)
    c = img.pixelColor(int(x * scale), int(img.height() - 1 - y * scale))
    return (c.red(), c.green(), c.blue())


def unlike(a, b):
    """How many pixels of two pictures are not the same"""
    return sum(
        1
        for y in range(a.height())
        for x in range(a.width())
        if a.pixel(x, y) != b.pixel(x, y)
    )


def setup():
    doc = App.newDocument("Soft")
    parts = {
        "grey": (Part.makeBox(60, 40, 10), (0.8, 0.8, 0.8)),
        # its color comes with its material: one set by hand would stay
        "steel": (Part.makeBox(60, 40, 10, V(0, 50, 0)), None),
        "white": (Part.makeBox(60, 40, 10, V(0, 100, 0)), (1.0, 1.0, 1.0)),
        "alike1": (Part.makeBox(15, 15, 10), (1.0, 1.0, 1.0)),
        "alike2": (Part.makeBox(15, 15, 10), (1.0, 1.0, 1.0)),
        "single": (Part.makeBox(15, 16, 10, V(70, 50, 0)), (1.0, 1.0, 1.0)),
        "glassy": (Part.makeBox(15, 15, 10, V(70, 100, 0)), (1.0, 1.0, 1.0)),
    }
    objects = {}
    for name, (shape, color) in parts.items():
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = shape
        if color:
            obj.ViewObject.ShapeColor = color
        objects[name] = obj
    doc.recompute()
    objects["steel"].ShapeMaterial = Materials.MaterialManager().getMaterial(STEEL)
    objects["alike1"].Placement.Base = V(70, 0, 0)
    objects["alike2"].Placement.Base = V(70, 25, 0)
    objects["glassy"].ViewObject.Transparency = 40
    doc.recompute()
    Gui.Selection.clearSelection()
    view = Gui.getDocument(doc.Name).ActiveView
    view.ShowNaviCube = False
    view.setAxisCross(False)
    view.setAnimationEnabled(False)
    view.viewIsometric()
    turn(1.0)
    tops = {
        "grey": V(30, 20, 10),
        "steel": V(30, 70, 10),
        "white": V(30, 120, 10),
        "alike1": V(77, 8, 10),
        "alike2": V(77, 33, 10),
        "single": V(77, 58, 10),
        "glassy": V(77, 108, 10),
    }
    return doc, view, tops


def tops_of(view, tops, angle, first, name):
    view.setCameraOrientation(App.Rotation(V(0, 0, 1), angle).multiply(first))
    view.fitAll()
    img = picture(view, name)
    return img, {k: at(view, img, p) for k, p in tops.items()}


def run():
    try:
        doc, view, tops = setup()
        first = view.getCameraOrientation()
        view.ShadingType = "Classic"
        check("Classic does not have it", getattr(view, KNEE, None) == 1.0)
        view.ShadingType = "Realistic"
        check("Realistic has it", abs(getattr(view, KNEE, 0) - 0.7) < 1e-6)
        hidden = KNEE in view.PropertiesList and "Hidden" in view.getEditorMode(KNEE)
        check("and does not show it in the property editor", hidden)
        # the room with the strongest light where a part mirrors it
        view.Render_PBREnvPreset = "Studio"
        view.Render_TemporalAccum = False

        def soft(value):
            if KNEE in view.PropertiesList:
                setattr(view, KNEE, value)

        for angle in (250, 270):
            img, seen = tops_of(view, tops, angle, first, "turned-%d" % angle)
            level = {k: min(c) for k, c in seen.items()}
            check(
                "turned %d: grey, steel and white are three" % angle,
                max(seen["grey"]) < 245
                and max(seen["steel"]) < 245
                and seen["steel"] != seen["grey"]
                and level["white"] > max(max(seen["grey"]), max(seen["steel"]))
                and level["white"] > 235,
                seen,
            )
            apart = max(
                abs(a - b)
                for one in ("alike1", "alike2")
                for a, b in zip(seen[one], seen["single"])
            )
            check("turned %d: drawn together or alone, white is the same" % angle, apart <= 1, apart)
            soft(1.0)
            hard, cut = tops_of(view, tops, angle, first, "turned-%d-hard" % angle)
            check("turned %d: without, white is cut off" % angle, min(cut["white"]) == 255, cut)
            check(
                "turned %d: a see-through part is softened too" % angle,
                max(seen["glassy"]) < max(cut["glassy"]),
                (seen["glassy"], cut["glassy"]),
            )
            places = [
                (x, y)
                for x in (5, img.width() // 2, img.width() - 6)
                for y in (30, img.height() - 6)
            ]
            check(
                "turned %d: the background is the same" % angle,
                all(img.pixel(*p) == hard.pixel(*p) for p in places),
                [img.pixelColor(*p).getRgb()[:3] for p in places],
            )
            soft(0.7)
        img, seen = tops_of(view, tops, 0, first, "turned-0")
        soft(1.0)
        hard, cut = tops_of(view, tops, 0, first, "turned-0-hard")
        check(
            "what is darker is not touched",
            seen["grey"] == cut["grey"] and seen["steel"] == cut["steel"],
            (seen, cut),
        )
        soft(0.7)

        Gui.Selection.addSelection(doc.getObject("white"))
        one = at(view, picture(view, "selected"), tops["white"])
        soft(1.0)
        two = at(view, picture(view, "selected-hard"), tops["white"])
        Gui.Selection.clearSelection()
        check("a selected part has the selection's color either way", one == two, (one, two))

        # the one the user has set stays
        view.ShadingType = "Classic"
        view.ShadingType = "Realistic"
        check("set by the user it is kept", getattr(view, KNEE, None) == 1.0)

        view.ShadingType = "Classic"
        before = picture(view, "classic")
        soft(0.5)
        after = picture(view, "classic-set")
        check("set in Classic it changes nothing", unlike(before, after) == 0)
    except Exception:
        note("FAIL an error | " + traceback.format_exc().replace("\n", " | "))
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
