"""Each room of the realistic shading comes with its own lamp (1720).

The user, 2027-01-02: "What should also improve other environments to make them
looks better in realistic mode", and yes to Photo studio, Light tent, Overcast,
Interior and a brighter Sunset, with Gradient out of the list and Realistic
starting in Photo studio.

Claims:
  - choosing a room of a realistic view brings its brightness, lamp and shadow;
  - what the user set by hand stays from room to room;
  - Classic goes back to what it had, but for the room that was chosen;
  - an earlier room keeps its number, and has the lamp the look had with it;
  - a file made in Realistic when that started with the Studio stays there, also
    after Realistic was switched off and on, and so does a saved view;
  - the standard look brings Photo studio;
  - the shading panel offers six rooms in their order, each with a line of help,
    and an earlier one only while the view has it; so does the property editor;
  - choosing in the panel sets the room that was named.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ROOM = "Render_PBREnvPreset"
LIST = "Render_SetByUser"
KEY = (-0.1162, 0.659, -0.7431)
WHITE = (1.0, 1.0, 1.0)
NAMES = (
    "Render_PBREnvIntensity",
    "Render_PBREnvBackgroundBrightness",
    "Render_LightIntensity",
    "Render_LightColor",
    "Render_LightDirection",
    "RenderShadow_Transparency",
    "RenderShadow_SmoothBorder",
)
# In the order the panel offers them; literals here on purpose
ROOMS = {
    "Photo studio": (1.11, 1.0, 0.9, WHITE, KEY, 0.6, 100),
    "Studio": (0.6, 2.08, 2.0, WHITE, KEY, 0.45, 90),
    "Light tent": (0.77, 1.0, 1.1, WHITE, KEY, 0.82, 100),
    "Overcast": (0.78, 1.0, 0.9, WHITE, (-0.1, 0.3, -0.95), 0.75, 100),
    "Interior": (0.57, 1.0, 1.1, (0.949, 0.9686, 1.0), (0.2, 0.75, -0.62), 0.5, 100),
    "Sunset": (0.6, 1.0, 2.0, (1.0, 0.851, 0.6784), (-0.724, -0.338, -0.602), 0.5, 90),
}
EARLIER = (
    "Gradient",
    "Overcast (earlier)",
    "Sunset (earlier)",
    "Interior (earlier)",
    "Light tent (earlier)",
)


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


def lamp(view):
    return tuple(plain(getattr(view, name)) for name in NAMES)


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


def rooms():
    doc, view = new_view("Rooms")
    was = lamp(view)
    view.ShadingType = "Realistic"
    check(
        "Realistic starts in Photo studio",
        getattr(view, ROOM) == "Photo studio",
        getattr(view, ROOM),
    )
    for name, values in ROOMS.items():
        setattr(view, ROOM, name)
        check("%s brings its lamp" % name, lamp(view) == values, lamp(view))
    check(
        "the room is the user's, the lamp is not",
        getattr(view, LIST) == [ROOM],
        getattr(view, LIST),
    )
    view.ShadingType = "Classic"
    check("Classic has back what it had", lamp(view) == was, lamp(view))
    setattr(view, ROOM, "Interior")
    check("a room chosen in Classic brings nothing", lamp(view) == was, lamp(view))
    view.ShadingType = "Realistic"
    check("but does in Realistic", lamp(view) == ROOMS["Interior"], lamp(view))

    view.Render_LightIntensity = 3.0
    setattr(view, ROOM, "Overcast")
    mine = ROOMS["Overcast"][:2] + (3.0,) + ROOMS["Overcast"][3:]
    check("what was set by hand stays from room to room", lamp(view) == mine, lamp(view))
    for number, name in enumerate(EARLIER, 1):
        setattr(view, ROOM, number)
        good = getattr(view, ROOM) == name
        check("number %d is %s" % (number, name), good, getattr(view, ROOM))
    mine = ROOMS["Studio"][:2] + (3.0,) + ROOMS["Studio"][3:]
    check("an earlier room has the lamp it had", lamp(view) == mine, lamp(view))
    App.closeDocument(doc.Name)


def as_before(view):
    """As Realistic left a view when it started with the Studio"""
    view.ShadingType = "Realistic"
    setattr(view, ROOM, "Studio")
    setattr(view, LIST, [])
    check("nobody chose the room", getattr(view, ROOM) == "Studio" and getattr(view, LIST) == [])


def files():
    doc, view = new_view("Before")
    as_before(view)
    doc, view = reopened(doc, os.path.join(OUT, "studio.FCStd"))
    got = getattr(view, ROOM), lamp(view)
    check("a file keeps the Studio", got == ("Studio", ROOMS["Studio"]), got)
    view.ShadingType = "Classic"
    view.ShadingType = "Realistic"
    got = getattr(view, ROOM), lamp(view)
    check("also after Realistic off and on", got == ("Studio", ROOMS["Studio"]), got)

    as_before(view)
    saved = doc.addObject("App::SavedView", "InStudio")
    saved.ViewObject.capture("RenderSettings")
    setattr(view, ROOM, "Interior")
    saved.ViewObject.apply("RenderSettings")
    got = getattr(view, ROOM), lamp(view)
    check("a saved view keeps it", got == ("Studio", ROOMS["Studio"]), got)
    view.ShadingType = "Classic"
    view.ShadingType = "Realistic"
    got = getattr(view, ROOM), lamp(view)
    check("and after off and on", got == ("Studio", ROOMS["Studio"]), got)
    App.closeDocument(doc.Name)


def panel():
    menu = Gui.getMainWindow().findChild(QtWidgets.QMenu, "DisplayStyleMenu")
    menu.aboutToShow.emit()
    turn(0.3)
    return menu


def room_combo(menu):
    for combo in menu.findChildren(QtWidgets.QComboBox):
        if combo.findText("Photo studio") >= 0:
            return combo
    raise RuntimeError("no list of rooms")


def offered(combo):
    texts = [combo.itemText(i) for i in range(combo.count())]
    return [t for t in texts if t and not t.startswith("Image")]


def choose(combo, name):
    index = combo.findText(name)
    combo.setCurrentIndex(index)
    combo.activated.emit(index)
    turn(0.2)


def row_of(model, parent=QtCore.QModelIndex()):
    """The place of the room in a property editor's model"""
    for row in range(model.rowCount(parent)):
        index = model.index(row, 0, parent)
        if str(index.data() or "").replace(" ", "").endswith("PBREnvPreset"):
            return index
        found = row_of(model, index)
        if found:
            return found
    return None


def editor_offers():
    """What the property editor offers for the view's room. It has the settings
    of the view while the document is selected in the tree."""
    Gui.Selection.clearSelection()
    label = App.ActiveDocument.Label
    how = QtCore.Qt.MatchStartsWith | QtCore.Qt.MatchRecursive
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if tree.metaObject().className() == "Gui::TreeWidget":
            for item in tree.findItems(label, how, 0):
                tree.setCurrentItem(item)
    turn(1.0)
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeView):
        if tree.metaObject().className() != "Gui::PropertyEditor::PropertyEditor":
            continue
        index = row_of(tree.model())
        if not index:
            continue
        cell = index.sibling(index.row(), 1)
        parent = tree.viewport()
        option = QtWidgets.QStyleOptionViewItem()
        combo = tree.itemDelegate().createEditor(parent, option, cell)
        names = [combo.itemText(i) for i in range(combo.count())]
        combo.deleteLater()
        return names
    return None


def lists():
    doc, view = new_view("Lists")
    view.ShadingType = "Realistic"
    combo = room_combo(panel())
    check("the panel offers the six in their order", offered(combo) == list(ROOMS), offered(combo))
    check(
        "and shows the one the view has",
        combo.currentText() == "Photo studio",
        combo.currentText(),
    )
    tips = [combo.itemData(combo.findText(n), QtCore.Qt.ToolTipRole) or "" for n in ROOMS]
    check(
        "each with a line of its own",
        len(set(tips)) == 6 and all(20 < len(t) <= 80 for t in tips),
        tips,
    )
    for name in ("Sunset", "Studio", "Interior"):
        choose(combo, name)
        got = getattr(view, ROOM), lamp(view)
        check("%s chosen there" % name, got == (name, ROOMS[name]), got)
    setattr(view, ROOM, 4)
    combo = room_combo(panel())
    check(
        "an earlier one is offered where the view has it",
        offered(combo) == list(ROOMS) + ["Interior (earlier)"],
        offered(combo),
    )
    check("and shown", combo.currentText() == "Interior (earlier)", combo.currentText())
    setattr(view, ROOM, 1)
    combo = room_combo(panel())
    check(
        "another in its place",
        offered(combo) == list(ROOMS) + ["Gradient (earlier)"],
        offered(combo),
    )
    image = [i for i in range(combo.count()) if combo.itemText(i).startswith("Image")]
    check("the picture is still last", image == [combo.count() - 1], image)
    choose(combo, "Light tent")
    combo = room_combo(panel())
    check("and gone once the view has left it", offered(combo) == list(ROOMS), offered(combo))
    check(
        "with the one chosen shown",
        combo.currentText() == "Light tent" == getattr(view, ROOM),
        combo.currentText(),
    )
    got = editor_offers()
    check("the property editor offers the six in their order", got == list(ROOMS), got)
    setattr(view, ROOM, 3)
    got = editor_offers()
    wanted = list(ROOMS) + ["Sunset (earlier)"]
    check("and an earlier one where the view has it", got == wanted, got)
    button = panel().findChild(QtWidgets.QPushButton, "standardRealisticLook")
    button.click()
    turn(0.2)
    got = getattr(view, ROOM), lamp(view)
    check(
        "the standard look brings Photo studio",
        got == ("Photo studio", ROOMS["Photo studio"]),
        got,
    )
    App.closeDocument(doc.Name)


def main():
    param = App.ParamGet("User parameter:BaseApp/Preferences/View/Render")
    try:
        rooms()
        files()
        lists()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    param.RemInt("PBREnvPreset")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
