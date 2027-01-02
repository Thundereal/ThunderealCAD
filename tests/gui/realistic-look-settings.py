"""Choosing the realistic shading gives a view its standard look (1655).

The user, 2027-01-01: "let's change the default settings for 'realistic'
rendering mode so that once user switch to it, they will get a 'realistic' view
instead of requiring several tweaks here and their to get it."

Claims:
  - a view that is never switched has no list of the user's values;
  - Realistic gives the photo studio, its light, the lamp and the shadow;
  - back in Classic every setting is what it was;
  - a value set by hand before or while Realistic is on stays, both ways, also
    one set by hand to what the program comes with;
  - External keeps the look, as it stands in the same room;
  - a file keeps its values and the list;
  - a file from before the look, saved in Realistic, keeps its picture, and one
    saved in Classic gets the look for what nobody had changed;
  - Render_PBR by a macro gives the look as ShadingType does;
  - a preference the user has changed goes before the look, also one changed
    while a realistic view is open, and is what Classic goes back to;
  - a saved view made in the one type and applied in the other brings the values
    the user had set, and the rest is that of the type the view has;
  - two views of one document, one of each type, come back each as it was;
  - to Realistic and back and there again marks nothing as the user's, and the
    file says the same.
"""

import os
import re
import time
import traceback
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LIST = "Render_SetByUser"

# The values of the look the user chose; a literal here on purpose
LOOK = {
    "Render_PBREnvPreset": "Photo studio",
    "Render_PBREnvIntensity": 1.11,
    "Render_PBREnvBackground": True,
    "Render_PBREnvBackgroundBrightness": 1.0,
    "Render_PBREnvBlur": 0.6,
    "Render_EdgeLines": False,
    "Render_PlainPartLook": True,
    "Render_PBRHighlightKnee": 0.7,
    "Render_AO": True,
    "Render_AOMethod": "GTAO",
    "Render_TemporalAccum": True,
    "Render_Light": True,
    "Render_LightIntensity": 0.9,
    "Render_LightColor": (1.0, 1.0, 1.0),
    "Render_LightDirection": (-0.1162, 0.659, -0.7431),
    "RenderShadow_ShowGround": True,
    "RenderShadow_GroundTransparency": 1.0,
    "RenderShadow_Transparency": 0.6,
    "RenderShadow_SmoothBorder": 100,
}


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


def plain(value):
    if isinstance(value, App.Vector):
        return tuple(round(v, 4) for v in value)
    if isinstance(value, tuple):
        return tuple(round(v, 4) for v in value[:3])
    return round(value, 4) if isinstance(value, float) else value


def values(view):
    return {name: plain(getattr(view, name, None)) for name in LOOK}


def differ(a, b):
    return {k: (a[k], b[k]) for k in a if a[k] != b[k]}


def users(view):
    return sorted(getattr(view, LIST)) if hasattr(view, LIST) else None


def new_view(name):
    doc = App.newDocument(name)
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    turn(0.5)
    return doc, Gui.getDocument(doc.Name).ActiveView


def reopened(doc, path):
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    turn(0.3)
    doc = App.openDocument(path)
    while Gui.isBuildingVisuals():
        QtWidgets.QApplication.processEvents()
    turn(0.5)
    return doc, Gui.getDocument(doc.Name).ActiveView


def run():
    doc, view = new_view("Look")
    plainly = values(view)
    check("the engine made every setting", None not in plainly.values(), plainly)
    check("a view never switched has no list", users(view) is None, users(view))

    view.ShadingType = "Realistic"
    off = differ(values(view), LOOK)
    check("Realistic gives the whole look", not off, off)
    check("and none of it is the user's", users(view) == [], users(view))
    view.ShadingType = "External"
    off = differ(values(view), LOOK)
    check("External keeps it", not off, off)
    view.ShadingType = "Classic"
    off = differ(values(view), plainly)
    check("Classic has back what it had", not off, off)

    view.Render_PBREnvBlur = 0.1
    view.Render_Light = True
    view.Render_Light = False
    view.ShadingType = "Realistic"
    mine = dict(LOOK, Render_PBREnvBlur=0.1, Render_Light=False)
    off = differ(values(view), mine)
    check("what was set by hand before stays", not off, off)
    view.Render_LightIntensity = 3.0
    view.ShadingType = "Classic"
    check(
        "what was set by hand in Realistic stays too",
        plain(view.Render_LightIntensity) == 3.0,
        view.Render_LightIntensity,
    )
    names = ["Render_Light", "Render_LightIntensity", "Render_PBREnvBlur"]
    check("the list names the three", users(view) == names, users(view))

    view.Render_PBR = True
    mine["Render_LightIntensity"] = 3.0
    off = differ(values(view), mine)
    check("the switch of a macro does the same", view.ShadingType == "Realistic" and not off, off)

    doc, view = reopened(doc, os.path.join(OUT, "look.FCStd"))
    off = differ(values(view), mine)
    check("a file keeps the values", not off, off)
    check("and the list", users(view) == names, users(view))
    check("and the shading", view.ShadingType == "Realistic", view.ShadingType)

    # A file from before: realistic, its own values, no list
    for name, value in plainly.items():
        setattr(view, name, value)
    if hasattr(view, LIST):
        view.removeProperty(LIST)
    doc, view = reopened(doc, os.path.join(OUT, "before-realistic.FCStd"))
    check(
        "a realistic file from before keeps its picture",
        view.ShadingType == "Realistic" and values(view) == plainly,
        differ(values(view), plainly),
    )
    view.ShadingType = "Classic"
    view.ShadingType = "Realistic"
    off = differ(values(view), plainly)
    check("also after a change to and fro", not off, off)
    App.closeDocument(doc.Name)

    # The same in Classic, with one value somebody had changed
    doc, view = new_view("Before")
    view.Render_AOMethod = "GTAO"
    view.Render_LightIntensity = 1.5
    if hasattr(view, LIST):
        view.removeProperty(LIST)
    doc, view = reopened(doc, os.path.join(OUT, "before-classic.FCStd"))
    check("a classic file from before gets no list by opening", users(view) is None, users(view))
    view.ShadingType = "Realistic"
    mine = dict(LOOK, Render_LightIntensity=1.5)
    off = differ(values(view), mine)
    check("and the look but for what was changed", not off, off)
    App.closeDocument(doc.Name)


def render_text(path):
    """What the file says of the render settings of its views"""
    with zipfile.ZipFile(path) as z:
        text = z.read("GuiDocument.xml").decode("utf-8")
    return re.findall(r'<Property name="Render.*?</Property>', text, re.S)


def preferences():
    param = App.ParamGet("User parameter:BaseApp/Preferences/View/Render")
    doc, view = new_view("Preferred")
    view.ShadingType = "Realistic"
    param.SetFloat("PBREnvBlur", 0.9)
    param.SetFloat("LightIntensity", 1.2)
    try:
        view.ShadingType = "Classic"
        got = (plain(view.Render_PBREnvBlur), plain(view.Render_LightIntensity))
        check("Classic goes back to the preference of now", got == (0.9, 1.2), got)
        view.ShadingType = "Realistic"
        mine = dict(LOOK, Render_PBREnvBlur=0.9, Render_LightIntensity=1.2)
        off = differ(values(view), mine)
        check("a changed preference goes before the look", not off, off)
        doc2, view2 = new_view("PreferredToo")
        view2.ShadingType = "Realistic"
        off = differ(values(view2), mine)
        check("in a new document as well", not off, off)
        App.closeDocument(doc2.Name)
    finally:
        param.RemFloat("PBREnvBlur")
        param.RemFloat("LightIntensity")
    App.closeDocument(doc.Name)


def saved_views():
    doc, view = new_view("Saved")
    plainly = values(view)
    view.Render_PBREnvBlur = 0.1
    classic = doc.addObject("App::SavedView", "InClassic")
    classic.ViewObject.capture("RenderSettings")
    view.ShadingType = "Realistic"
    view.Render_PBREnvBlur = 0.35
    view.Render_LightIntensity = 3.0
    realistic = doc.addObject("App::SavedView", "InRealistic")
    realistic.ViewObject.capture("RenderSettings")

    classic.ViewObject.apply("RenderSettings")
    off = differ(values(view), dict(LOOK, Render_PBREnvBlur=0.1))
    check("one made in Classic brings its one value into Realistic", not off, off)
    check("and it is the user's", users(view) == ["Render_PBREnvBlur"], users(view))
    view.ShadingType = "Classic"
    off = differ(values(view), dict(plainly, Render_PBREnvBlur=0.1))
    check("the rest goes back", not off, off)

    realistic.ViewObject.apply("RenderSettings")
    mine = dict(plainly, Render_PBREnvBlur=0.35, Render_LightIntensity=3.0)
    off = differ(values(view), mine)
    check("one made in Realistic gives Classic no half look", not off, off)

    # As one made before the list was there
    realistic.removeProperty(LIST)
    view.ShadingType = "Realistic"
    classic.removeProperty(LIST)
    classic.ViewObject.apply("RenderSettings")
    off = differ(values(view), dict(LOOK, Render_PBREnvBlur=0.1))
    check("an older one in Realistic does the same", not off, off)
    App.closeDocument(doc.Name)


def two_views():
    doc, view = new_view("Two")
    plainly = values(view)
    Gui.runCommand("Std_ViewCreate", 0)
    turn(1.0)
    kind = "Gui::View3DInventor"
    views = Gui.getDocument(doc.Name).mdiViewsOfType(kind)
    if not check("there are two views", len(views) == 2, len(views)):
        return
    views[1].ShadingType = "Realistic"
    views[1].Render_LightIntensity = 3.0
    mine = dict(LOOK, Render_LightIntensity=3.0)
    off = differ(values(views[0]), plainly)
    check("the other view is left alone", not off and users(views[0]) is None, off)
    doc, view = reopened(doc, os.path.join(OUT, "two.FCStd"))
    views = {v.ShadingType: v for v in Gui.getDocument(doc.Name).mdiViewsOfType(kind)}
    if check("each has its type again", sorted(views) == ["Classic", "Realistic"], list(views)):
        off = differ(values(views["Realistic"]), mine)
        check("the realistic one as it was", not off, off)
        off = differ(values(views["Classic"]), plainly)
        check("the classic one as it was", not off and users(views["Classic"]) is None, off)
    App.closeDocument(doc.Name)


def to_and_fro():
    doc, view = new_view("Again")
    texts = []
    for turnover in ("first", "second"):
        view.ShadingType = "Realistic"
        path = os.path.join(OUT, turnover + ".FCStd")
        doc.saveCopy(path)
        texts.append(render_text(path))
        view.ShadingType = "Classic"
    check("nothing is marked as the user's", users(view) == [], users(view))
    same = texts[0] == texts[1]
    check("and the file says the same", bool(texts[0]) and same, len(texts[0]))
    App.closeDocument(doc.Name)


def main():
    try:
        run()
        preferences()
        saved_views()
        two_views()
        to_and_fro()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
