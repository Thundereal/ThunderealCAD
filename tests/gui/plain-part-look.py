"""A part without a material is drawn with a look that stands for one (1655).

The user, 2027-01-01: "I think the material is the most important part to make
the model actually look realistic. But the question is how do we make it look
real without user change it before hand". Agreed: a grey part as aluminium, a
coloured one as satin plastic, drawn so and never written to the part.

Claims, with the whole look off but for this switch:
  - a grey plain part changes, and so does a coloured one;
  - each then looks as the same part does with the values set by hand;
  - a part with a material, with one value set by hand, with several face
    colours, or transparent stays as it was;
  - the appearance of no part has changed;
  - with an edge of it pointed at or selected the part keeps that look;
  - the path tracer changes the same parts, and no others;
  - white and black parts are plastic too, from 235 up and from 35 down, and
    the greys between them aluminium, the color of a new part among them (1714).
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

GREY = (0.6, 0.6, 0.6)
RED = (0.7, 0.15, 0.1)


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


NAMES = (
    "Grey",
    "Red",
    "ByHand",
    "Steel",
    "Shiny",
    "Faces",
    "Clear",
)


ENDS = {
    "White": (255, 255, 255),
    "NearlyWhite": (235, 240, 235),
    "LightGrey": (234, 234, 234),
    "NewPart": None,
    "DarkGrey": (36, 36, 36),
    "NearlyBlack": (35, 30, 35),
    "Black": (0, 0, 0),
}
PLASTIC = ("White", "NearlyWhite", "NearlyBlack", "Black")


def picture(view, name, names=NAMES):
    """The colours over the width of every part

    The parts are cylinders: a flat face shows one spot of the studio only,
    and there the looks can be alike.
    """
    turn(1.5)
    img = widget_image(view.graphicsView().viewport())
    img.save(os.path.join(OUT, name + ".png"))
    widget = view.graphicsView().viewport()
    scale = img.width() / (widget.width() * widget.devicePixelRatioF())
    seen = {}
    for i, part in enumerate(names):
        strip = []
        for step in range(-4, 5):
            x, y = view.getPointOnScreen(App.Vector(14 * i + 5 + step, 0, 5))
            x, y = int(x * scale), int(img.height() - 1 - y * scale)
            total = [0, 0, 0]
            for dy in range(-6, 7):
                for dx in range(-1, 2):
                    c = img.pixelColor(x + dx, y + dy)
                    for k, v in enumerate((c.red(), c.green(), c.blue())):
                        total[k] += v
            strip.append(tuple(round(v / 39.0) for v in total))
        seen[part] = strip
    return seen


def far(a, b):
    """The greatest difference of two strips"""
    return max(abs(p - q) for s, t in zip(a, b) for p, q in zip(s, t))


def looks(doc):
    return {n: str(doc.getObject(n).ViewObject.ShapeAppearance) for n in NAMES}


def by_hand(obj, metallic, roughness):
    vp = obj.ViewObject
    for prop, value in (("Render_Metallic", metallic), ("Render_Roughness", roughness)):
        vp.addProperty("App::PropertyFloat", prop, "Render")
        setattr(vp, prop, value)


def selection(doc, view, name):
    Gui.Selection.addSelection(doc.Grey, "Edge1")
    seen = picture(view, name)
    Gui.Selection.clearSelection()
    return seen["Grey"]


def cycles(view):
    def frame(name):
        # "complete" can still be said of the frame before the change, so the
        # picture has to stand still as well
        end = time.monotonic() + 30
        last = None
        while time.monotonic() < end:
            got = picture(view, name)
            if view.cyclesViewportStatus().get("complete") and got == last:
                return got
            last = got
        raise RuntimeError("%s: the Cycles view does not come to rest" % name)

    view.Render_PlainPartLook = False
    try:
        view.cyclesViewport(True, device="CPU", samples=16, denoise=False)
    except Exception as e:
        note("SKIP no live Cycles view here: %s" % str(e)[:160])
        return
    off = frame("cycles-off")
    view.Render_PlainPartLook = True
    on = frame("cycles-on")
    view.cyclesViewport(False)
    by = {n: far(off[n], on[n]) for n in NAMES}
    check("Cycles: the plain parts change", by["Grey"] >= 20 and by["Red"] >= 1, by)
    check("Cycles: no other does", max(by[n] for n in NAMES[2:]) <= 1, by)


def studio(doc):
    """Nothing but the light of the studio, so that parts far apart are lit alike"""
    view = Gui.getDocument(doc.Name).ActiveView
    view.ShowNaviCube = False
    view.viewFront()
    view.fitAll()
    view.ShadingType = "Realistic"
    view.Render_AO = False
    view.Render_Light = False
    view.Render_TemporalAccum = False
    view.Render_PlainPartLook = False
    return view


def ends():
    """Where white and black begin"""
    doc = App.newDocument("Ends")
    for i, (name, level) in enumerate(ENDS.items()):
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = Part.makeCylinder(5, 10, App.Vector(14 * i + 5, 0, 0))
        obj.ViewObject.DisplayMode = "Shaded"
        if level:
            obj.ViewObject.ShapeColor = tuple(v / 255.0 for v in level)
    doc.recompute()
    Gui.Selection.clearSelection()
    view = studio(doc)
    new = [round(v * 255) for v in doc.NewPart.ViewObject.ShapeColor[:3]]
    note("INFO a new part is %s" % new)
    view.Render_PlainPartLook = True
    on = picture(view, "ends-on", ENDS)
    view.Render_PlainPartLook = False
    for i, kind in enumerate(("plastic", "aluminium")):
        for name in ENDS:
            if i == 0:
                by_hand(doc.getObject(name), 0.0, 0.42)
            else:
                doc.getObject(name).ViewObject.Render_Metallic = 0.7
                doc.getObject(name).ViewObject.Render_Roughness = 0.38
        hand = picture(view, "ends-" + kind, ENDS)
        for name in ENDS:
            by, wanted = far(on[name], hand[name]), (name in PLASTIC) == (kind == "plastic")
            check("%s is %s%s" % (name, "" if wanted else "not ", kind),
                  by == 0 if wanted else by >= 3, by)


def run():
    doc = App.newDocument("Plain")
    for i, name in enumerate(NAMES):
        obj = doc.addObject("Part::Feature", name)
        obj.Shape = Part.makeCylinder(5, 10, App.Vector(14 * i + 5, 0, 0))
        obj.ViewObject.DisplayMode = "Shaded"
        obj.ViewObject.ShapeColor = RED if name.startswith("Red") else GREY
    doc.recompute()
    by_hand(doc.ByHand, 0.2, 0.3)
    steel = App.Material()
    steel.set("Steel")
    doc.Steel.ViewObject.ShapeAppearance = steel
    shiny = doc.Shiny.ViewObject.ShapeAppearance[0]
    shiny.Shininess = 0.6
    doc.Shiny.ViewObject.ShapeAppearance = shiny
    doc.Faces.ViewObject.DiffuseColor = [GREY, RED, RED]
    doc.Clear.ViewObject.Transparency = 40
    Gui.Selection.clearSelection()

    view = studio(doc)
    was = looks(doc)
    off = picture(view, "off")
    view.Render_PlainPartLook = True
    on = picture(view, "on")
    note("INFO off %s" % off)
    note("INFO on %s" % on)
    # Satin plastic is near to what a colored part is without it
    for name, least in (("Grey", 20), ("Red", 1)):
        by = far(off[name], on[name])
        check("the plain %s part changes" % name.lower(), by >= least, by)
    for name in ("ByHand", "Steel", "Shiny", "Faces", "Clear"):
        check("%s stays as it was" % name, far(off[name], on[name]) <= 1, far(off[name], on[name]))
    check("no appearance has changed", looks(doc) == was)
    Gui.Selection.setPreselection(doc.Grey, "Edge1")
    lit = picture(view, "pointed-at")
    Gui.Selection.clearPreselection()
    by = far(on["Grey"], lit["Grey"])
    check("an edge pointed at leaves the look", by <= 1, by)
    # A selected part is drawn again on top and half transparent, so this one
    # is compared with the other way to the same look
    selected = selection(doc, view, "selected")
    cycles(view)
    view.Render_PlainPartLook = False
    by_hand(doc.Grey, 0.7, 0.38)
    by_hand(doc.Red, 0.0, 0.42)
    hand = picture(view, "hand")
    for name in ("Grey", "Red"):
        by = far(on[name], hand[name])
        check("%s looks as with the values set by hand" % name, by == 0, by)
    by = far(selected, selection(doc, view, "selected-hand"))
    check("and so it does with an edge selected", by <= 1, by)


def main():
    try:
        run()
        ends()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
