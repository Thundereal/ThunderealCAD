"""The Pick button of an annotation's panel gives way before the name of what it is on
(register 1238; the user: "the 'Pick' button does not shrink when resize panel, leave little space
for the reference content").

The panel of a dimension, docked, is made narrower in steps, to its least width, and wide again.
Classic and Dark. Claims, at every step:
  - the name is whole, or the button has given up its text for its icon;
  - the button is there, no wider than it needs to be, and nothing lies over the next;
  - where both have room, the button says "Pick";
  - the panel's least width is the same whichever the button shows, and does not grow;
and at the least width:
  - the button still arms the pick, and says what it does in its tooltip;
  - its icon reads as a text would: many a pixel stands out of the button by 4.5 to 1;
  - the name's tooltip is the whole of it.
"""
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.003)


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


def width_of_a_part():
    """A box with a hole, and the box' length as a dimension; its panel is up"""
    doc = App.newDocument("Panel")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    hole = body.newObjectAt("PartDesign::SubtractiveCylinder", "ThroughHoleOfTheBracket")
    hole.Radius, hole.Height = 3, 10
    hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
    doc.recompute()
    Gui.activateWorkbench("PMIWorkbench")
    settle(0.5)
    Gui.Selection.clearSelection()
    for p in (V(0, 5, 5), V(40, 5, 5)):
        Gui.Selection.addSelection(doc.Name, body.Name,
                                   "%s.%s" % (hole.Name, face_at(hole.Shape, p)))
    Gui.runCommand("PMI_Dimension")
    settle(0.5)
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
        settle(0.3)
    made = [o for o in doc.Objects if o.TypeId == "PMI::Dimension"]
    Gui.Selection.clearSelection()
    made[-1].ViewObject.doubleClicked()
    settle(1.0)
    return shown("PMITaskCallout")


def name_of(widget):
    return widget.metaObject().className()


def holder(widget, of):
    while widget is not None and name_of(widget) != of:
        widget = widget.parentWidget()
    return widget


def lay(over):
    """The docks laid over the view, or docked"""
    for _ in range(4):
        tab = holder(shown("PMITaskCallout"), "Gui::OverlayTabWidget")
        if (tab is not None) == over:
            return True
        Gui.runCommand("Std_DockOverlayAll")
        settle(2.0)
    return False


def look(panel, i):
    """How a reference's row is shared out"""
    label = panel.findChild(QtWidgets.QLabel, "reference%d" % i)
    pick = panel.findChild(QtWidgets.QPushButton, "pick%d" % i)
    row = pick.parentWidget()
    others = [w for w in row.findChildren(QtWidgets.QToolButton) if w.isVisible()]
    # what ElideLabel keeps free on either side, and a pixel
    needs = label.fontMetrics().horizontalAdvance(label.text()) + 2 * 4
    return {"row": row.width(), "name": label.width(), "needs": needs, "text": pick.text(),
            "pick": pick.width(), "high": pick.height(), "up": pick.isVisible(),
            "icon": not pick.icon().isNull(), "add": sum(w.width() for w in others),
            "over": (label.geometry().intersects(pick.geometry())
                     or any(w.geometry().intersects(pick.geometry()) for w in others)
                     or not row.rect().contains(pick.geometry()))}


def light_of(colour):
    """The relative luminance of WCAG 2"""
    def part(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return (0.2126 * part(colour.redF()) + 0.7152 * part(colour.greenF())
            + 0.0722 * part(colour.blueF()))


def reads(button):
    """How many of the pixels in the middle of the button stand out of its ground, 4.5 to 1"""
    image = button.grab().toImage()
    ratio = image.devicePixelRatio()
    edge = int(4 * ratio)
    ground = light_of(image.pixelColor(edge, edge))
    count = 0
    for x in range(edge, image.width() - edge):
        for y in range(edge, image.height() - edge):
            a, b = sorted((ground, light_of(image.pixelColor(x, y))))
            count += (b + 0.05) / (a + 0.05) >= 4.5
    return int(count / ratio / ratio)


def sweep(panel, dock, where):
    main = Gui.getMainWindow()
    seen = []
    least = set()
    for width in list(range(460, 150, -14)) + list(range(150, 460, 14)):
        main.resizeDocks([dock], [width], Qt.Horizontal)
        settle(0.08)
        least.add(panel.minimumSizeHint().width())
        seen += [look(panel, i) for i in (0, 1)
                 if panel.findChild(QtWidgets.QLabel, "reference%d" % i).isVisible()]
    narrow = min(seen, key=lambda s: s["row"])
    wide = max(seen, key=lambda s: s["row"])
    note("INFO %s: narrowest %s, widest %s, least %s" % (where, narrow, wide, sorted(least)))
    cut = [s for s in seen if s["name"] < s["needs"]]
    check("%s: a name is whole or the button has given up its text" % where,
          bool(cut) and not [s for s in cut if s["text"] or not s["icon"]],
          "%d cut, %s" % (len(cut), [s for s in cut if s["text"]][:1]))
    check("%s: the button is there, small, and over nothing" % where,
          not [s for s in seen if not s["up"] or s["over"]
               or (not s["text"] and s["pick"] > s["high"] + 14)],
          [s for s in seen if not s["up"] or s["over"]][:1])
    early = [s for s in seen if not s["text"]
             and s["row"] >= s["needs"] + s["add"] + 80 + 3 * 12]
    check("%s: with room for both the button says Pick" % where,
          "Pick" in wide["text"] and not early, early[:1])
    check("%s: the least width is one" % where, len(least) == 1, sorted(least))


def run():
    try:
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        settle(0.5)
        for theme in ("Classic", "Dark"):
            Gui.applyTheme(theme)
            settle(1.0)
            panel = width_of_a_part()
            if not check("%s: the panel is up" % theme, panel is not None):
                continue
            check("%s: docked" % theme, lay(False))
            panel = shown("PMITaskCallout")
            dock = panel
            while not isinstance(dock, QtWidgets.QDockWidget):
                dock = dock.parentWidget()
            sweep(panel, dock, theme)
            main.resizeDocks([dock], [150], Qt.Horizontal)
            settle(0.4)
            label = panel.findChild(QtWidgets.QLabel, "reference0")
            pick = panel.findChild(QtWidgets.QPushButton, "pick0")
            check("%s: the name's tooltip is the whole of it" % theme,
                  label.text() and label.text() in label.toolTip(), label.toolTip())
            main.grab().save(os.path.join(OUT, "narrow-%s.png" % theme))
            check("%s: the button says what it does" % theme,
                  "Pick" in pick.toolTip() and "Pick" in (pick.accessibleName() or pick.text()),
                  (pick.toolTip(), pick.accessibleName()))
            clear = reads(pick)
            check("%s: its icon reads" % theme, not pick.text() and clear >= 40,
                  "%d pixels stand out" % clear)
            pick.click()
            settle(0.2)
            check("%s: and does it" % theme, pick.isChecked())
            pick.click()
            settle(0.2)
            Gui.Control.closeDialog()
            settle(0.3)
            App.closeDocument(App.ActiveDocument.Name)
            settle(0.3)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
