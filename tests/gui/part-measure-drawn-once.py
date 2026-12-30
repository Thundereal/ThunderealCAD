# SPDX-License-Identifier: LGPL-2.1-or-later
"""The number of a Part measurement is drawn once (register 1486).

A measurement stands beside the scene and goes to the render engine as an overlay of its own, the
number as a picture of the text. Coin, which composites what the engine does not draw, drew the
number again on top of that, in its own letters and a little beside.

Claims, for a distance (four numbers) and for an angle (one):
  1. the instrument: two pictures of the window with nothing changed are the same, and one without
     the measurement is another;
  2. Coin's text taken out of the scene changes nothing of the picture: it was not drawn;
  3. without a render engine, where Coin draws all, taking it out does;
  4. its lines are drawn, in either: the engine had left out those of a distance, whose shape has
     its points of its own, and only Coin's drawing on top had them.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from pivy import coin

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
VIEW.SetBool("ShowNaviCube", False)
VIEW.SetBool("ShowFPS", False)
V = FreeCAD.Vector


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
        time.sleep(0.005)


def view():
    return FreeCADGui.ActiveDocument.ActiveView


def picture(name=None):
    """The 3D view as the window shows it"""
    view().redraw()
    settle(0.6)
    main = FreeCADGui.getMainWindow()
    port = next(w for w in main.findChildren(QtWidgets.QWidget)
                if "View3DInventorViewer" in w.metaObject().className() and w.isVisible())
    image = main.grab(QtCore.QRect(port.mapTo(main, QtCore.QPoint(0, 0)), port.size())).toImage()
    image = image.convertToFormat(QtGui.QImage.Format_RGB32)
    if name:
        image.save(os.path.join(OUT, name + ".png"))
    return image


def differ(a, b):
    """How many pixels of the two are not the same"""
    if a.size() != b.size():
        return -1
    x, y = bytes(a.constBits()), bytes(b.constBits())
    return 0 if x == y else sum(x[i:i + 4] != y[i:i + 4] for i in range(0, len(x), 4))


def by_engine():
    """Whether the view draws by a render engine"""
    try:
        view().getRenderStats()
    except RuntimeError:
        return False
    return True


def kits():
    """The measurement's nodes, each with the name of the part that is its line"""
    found = []
    for kind, line in (("DimensionLinear", "line"), ("DimensionAngular", "arcSep")):
        search = coin.SoSearchAction()
        search.setType(coin.SoType.fromName(kind))
        search.setInterest(coin.SoSearchAction.ALL)
        search.setSearchingAll(True)
        search.apply(view().getAuxSceneGraph())
        paths = search.getPaths()
        found += [(paths[i].getTail(), line) for i in range(paths.getLength())]
    return found


def texts():
    """Coin's own texts of the measurement, each with what it hangs under"""
    found = []
    for kit, _line in kits():
        under = kit.getPart("textSep", False)
        found += [(under, under.getChild(k)) for k in range(under.getNumChildren())
                  if under.getChild(k).isOfType(coin.SoText2.getClassTypeId())]
    return found


def measure(command, picks, wanted, name, engine):
    check("1. %s: the view draws %s a render engine" % (name, "by" if engine else "without"),
          by_engine() == engine)
    FreeCADGui.runCommand("Part_Measure_Clear_All")
    FreeCADGui.Selection.clearSelection()
    settle(0.5)
    without = picture()
    for obj, sub in picks:
        at = obj.Shape.getElement(sub).CenterOfMass if "Face" in sub else V()
        FreeCADGui.Selection.addSelection(obj, sub, at.x, at.y, at.z)
    settle(0.3)
    FreeCADGui.runCommand(command)
    settle(0.5)
    FreeCADGui.Selection.clearSelection()
    settle(1)
    found = texts()
    check("1. %s: it is in the scene with its numbers" % name, len(found) == wanted, len(found))
    first, again = picture(name.replace(" ", "-")), picture()
    check("1. %s: two pictures of the same are the same" % name, differ(first, again) == 0,
          differ(first, again))
    check("1. %s: and one without it is another" % name, differ(first, without) > 100,
          differ(first, without))
    for parent, text in found:
        parent.removeChild(text)
    gone = differ(first, picture(name.replace(" ", "-") + "-without-text"))
    if engine:
        check("2. %s: Coin's text was not drawn over the engine's" % name, gone == 0, gone)
    else:
        check("3. %s: without an engine Coin's text is what is drawn" % name, gone > 20, gone)
    rest = picture()
    for kit, line in kits():
        kit.setPart(line, None)
    gone = differ(rest, picture(name.replace(" ", "-") + "-without-lines"))
    check("4. %s: its lines were drawn" % name, gone > 50, gone)


def run():
    try:
        import PartGui  # noqa: F401 -- the commands

        FreeCADGui.activateWorkbench("PartWorkbench")
        doc = FreeCAD.newDocument("MeasureOnce")
        a, b = doc.addObject("Part::Box", "A"), doc.addObject("Part::Box", "B")
        b.Placement = FreeCAD.Placement(V(40, 25, 15), FreeCAD.Rotation(V(0, 0, 1), 30))
        doc.recompute()
        view().viewIsometric()
        view().fitAll()
        settle(2)
        distance = ("Part_Measure_Linear", [(a, "Vertex1"), (b, "Vertex1")], 4)
        angle = ("Part_Measure_Angular", [(a, "Face1"), (b, "Face1")], 1)
        measure(*distance, "a distance", True)
        measure(*angle, "an angle", True)
        RENDER.SetString("Type", "Legacy")  # the type is what switches the engine off
        VIEW.SetInt("RenderCache", 0)
        settle(1.5)
        measure(*distance, "a distance by Coin", False)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        RENDER.RemString("Type")
        VIEW.SetInt("RenderCache", 3)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
