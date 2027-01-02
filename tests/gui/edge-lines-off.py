"""The edges of parts that have faces can be left out, and nothing else (1655).

A part of the realistic look: with its edges drawn a part looks like a drawing.
The display style Shaded takes the lines from every object, also from a sketch
and from one the user shows as wireframe on purpose.

Claims:
  - without edge lines a shaded part shows none, and no corner points;
  - an object that has no faces keeps its line;
  - a part shown as wireframe keeps its lines;
  - an edge that is not drawn can still be found under the pointer, lit and
    selected, and then it shows;
  - a display style chosen for the whole view says itself what is drawn;
  - switched on again everything is as before.
"""

import os
import time
import traceback
import sys

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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


def move(widget, point):
    """The pointer moved by an event to the window: QTest's move of a widget sets the system's
    pointer instead, which does nothing on a desktop that is not shown"""
    window = widget.window()
    QTest.mouseMove(window.windowHandle(), window.mapFromGlobal(widget.mapToGlobal(point)))


def count(view, name):
    """How many pixels are red, green, blue, and yellow, by their hue"""
    turn(1.0)
    img = widget_image(view.graphicsView().viewport())
    img.save(os.path.join(OUT, name + ".png"))
    seen = {"red": 0, "green": 0, "blue": 0, "yellow": 0}
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            r, g, b = c.red(), c.green(), c.blue()
            if r > 150 and g < 90 and b < 90:
                seen["red"] += 1
            elif g > 150 and r < 90 and b < 90:
                seen["green"] += 1
            elif b > 150 and r < 90 and g < 90:
                seen["blue"] += 1
            elif r > 150 and g > 150 and b < 90:
                seen["yellow"] += 1
    return seen


def thing(doc, name, shape, color, mode):
    obj = doc.addObject("Part::Feature", name)
    obj.Shape = shape
    obj.ViewObject.LineColor = color
    obj.ViewObject.PointColor = color
    obj.ViewObject.LineWidth = 4
    obj.ViewObject.PointSize = 8
    obj.ViewObject.ShapeColor = (0.7, 0.7, 0.7)
    obj.ViewObject.DisplayMode = mode
    return obj


def run():
    view_param = App.ParamGet("User parameter:BaseApp/Preferences/View")
    # Two colours that none of the lines has
    view_param.SetUnsigned("HighlightColor", 0xFFFF00FF)
    view_param.SetUnsigned("SelectionColor", 0xFFFF00FF)
    view_param.SetBool("ShowNaviCube", False)
    view_param.SetBool("CornerCoordSystem", False)
    doc = App.newDocument("Edges")
    V = App.Vector
    box = thing(doc, "Faced", Part.makeBox(10, 10, 10), (1.0, 0.0, 0.0), "Flat Lines")
    thing(doc, "Line", Part.makeLine(V(15, 0, 0), V(15, 0, 10)), (0.0, 1.0, 0.0), "Flat Lines")
    thing(doc, "Wire", Part.makeBox(8, 8, 8, V(20, 0, 0)), (0.0, 0.0, 1.0), "Wireframe")
    doc.recompute()
    view = Gui.getDocument(doc.Name).ActiveView
    view.ShowNaviCube = False
    view.viewFront()
    view.fitAll()
    before = count(view, "on")
    least = min(before[c] for c in ("red", "green", "blue"))
    if not check("all three are drawn at first", least > 100, before):
        return

    view.Render_EdgeLines = False
    off = count(view, "off")
    check("the shaded part has no edges", off["red"] == 0, off)
    check("the line without faces stays", off["green"] > 0.9 * before["green"], off)
    check("the wireframe part stays", off["blue"] > 0.9 * before["blue"], off)

    # The box's right edge in the front view, half way up
    widget = view.graphicsView().viewport()
    x, y = view.getPointOnScreen(V(10, 0, 5))
    ratio = widget.devicePixelRatioF()
    point = QtCore.QPoint(round(x / ratio), round(widget.height() - 1 - y / ratio))
    for step in (20, 10, 4, 0):
        move(widget, point + QtCore.QPoint(-step, 0))
        turn(0.3)
    pre = Gui.Selection.getPreselection()
    names = list(pre.SubElementNames) if pre else []
    check("the edge is found under the pointer", names and names[0].startswith("Edge"), names)
    lit = count(view, "hover")
    check("and it is lit", lit["yellow"] > 100, lit)
    QTest.mouseClick(widget, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, point)
    turn(0.5)
    move(widget, QtCore.QPoint(widget.width() // 2, 60))  # nothing there, no button either
    turn(0.5)
    got = [(s.ObjectName, list(s.SubElementNames)) for s in Gui.Selection.getSelectionEx()]
    check("a click selects it", got == [(box.Name, names[:1])], got)
    chosen = count(view, "selected")
    check("and the selected edge shows", chosen["yellow"] > 100, chosen)
    check("but none of the others", chosen["red"] == 0, chosen)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(box)
    whole = count(view, "whole")
    check("the whole part selected shows all of them", whole["yellow"] > 2000, whole)
    Gui.Selection.clearSelection()

    view.DrawStyle = "Flat Lines"
    asked = count(view, "style")
    check("the display style Flat Lines brings the edges", asked["red"] > 0.9 * before["red"], asked)
    view.DrawStyle = "As Is"
    again = count(view, "as-is")
    check("and As Is leaves them out again", again["red"] == 0, again)
    view.Render_EdgeLines = True
    back = count(view, "back")
    check("switched on they are as before", back == before, (before, back))


def main():
    try:
        run()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
