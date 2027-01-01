"""A sketch in edit is read on a light face and on a dark background alike (1635).

Its white lines are 1.6 to 1 against a face's light grey, and no one colour reads on both that
and the dark background the face lies on. So the lines and points have an outline: dark where
they are light, light where they are dark.

Claims, on a box's face with the lines white and then black:
  - each kind of line (normal, construction, internal, external) and each point has an outline
    of the opposite lightness, wider than the line by the same at each side, with its pattern;
  - on the screen the pixels at both sides of a line stand out from the face;
  - what is picked on a line is the line, never its outline;
  - the line a tool is drawing has one too;
  - the origin's hollow marker and a point that is not drawn have none.
"""
import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from pivy import coin
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point, view_point, widget_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
V = App.Vector
KINDS = ("", "Construction", "Internal", "External")


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def settle(ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def node(name):
    view = Gui.activeDocument().activeView()
    for root in (view.getSceneGraph(), view.getAuxSceneGraph()):
        if root is None:
            continue
        search = coin.SoSearchAction()
        search.setName(name)
        search.setSearchingAll(True)
        search.setInterest(coin.SoSearchAction.FIRST)
        search.apply(root)
        if search.getPath():
            return search.getPath().getTail()
    return None


def lightness(colour):
    def channel(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in colour)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def colours(name):
    material = node(name)
    return [lightness(c.getValue()) for c in material.diffuseColor.getValues()] if material else []


def opposite(drawn, outline):
    """each outline is on the other side of what stands out alike against black and white"""
    return len(drawn) == len(outline) > 0 and all(
        (a > 0.18) != (b > 0.18) and (max(a, b) + 0.05) / (min(a, b) + 0.05) > 2.5
        for a, b in zip(drawn, outline)
    )


def on_screen(x, y):
    view = Gui.activeDocument().activeView()
    return view.graphicsView().viewport(), view_point(view, *view.getPointOnViewport(V(x, y, 20)))


def hover(widget, at):
    """the pointer over `at`, as an event of its own: with no button held, QTest's move brings
    none on Windows (1634)"""
    move = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(at),
                             QtCore.QPointF(widget.mapToGlobal(at)), QtCore.Qt.NoButton,
                             QtCore.Qt.NoButton, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(widget, move)


def across(x, y):
    """the lightness of the pixels up and down across a horizontal line at x, y"""
    widget, at = on_screen(x, y)
    image = per_point(widget_image(widget))
    return [
        round(lightness(QtGui.QColor(image.pixel(at.x(), at.y() + i)).getRgbF()[:3]), 3)
        for i in range(-9, 10)
    ]


def outlines(what):
    for kind in KINDS:
        drawn, outline = node("Curves%sDrawStyle" % kind), node("Curves%sOutlineDrawStyle" % kind)
        if outline is None:
            check("%s: %s lines have an outline" % (what, kind or "Normal"), False)
            continue
        beyond = (outline.lineWidth.getValue() - drawn.lineWidth.getValue()) / 2
        check("%s: the outline of %s lines stands out at each side" % (what, kind or "Normal"),
              beyond >= 1 and outline.linePattern.getValue() == drawn.linePattern.getValue(), beyond)
    for name in ("Curves", "Points"):
        drawn, outline = colours(name + "Materials"), colours(name + "OutlineMaterials")
        check("%s: every outline is the opposite, %s" % (what, name), opposite(drawn, outline),
              "%d and %d" % (len(drawn), len(outline)))


def sides(what, x, y, light_line):
    settle(600)
    seen = across(x, y)
    face = seen[0]
    line = max(seen) if light_line else min(seen)
    at = seen.index(line)
    before, after = seen[max(0, at - 4):at], seen[at + 1:at + 6]

    def strong(part):
        wanted = min(part) if light_line else max(part)
        return (max(wanted, line) + 0.05) / (min(wanted, line) + 0.05) > 3

    check("%s: on the screen both sides stand out from the line" % what,
          0 < at < len(seen) - 1 and strong(before) and strong(after), "face %s: %s" % (face, seen))


def run():
    window = Gui.getMainWindow()
    window.showNormal()
    window.resize(1240, 860)
    window.move(0, 0)
    VIEW.SetUnsigned("EditedEdgeColor", 0xFFFFFFFF)
    settle(1500)
    doc = App.newDocument("LineOutline")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 120, 80, 20
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.Placement.Base = V(0, 0, 20)
    doc.recompute()
    sketch.addExternal("Box", "Edge6")
    sketch.addGeometry(Part.LineSegment(V(20, 20, 0), V(80, 20, 0)))
    dashed = sketch.addGeometry(Part.LineSegment(V(20, 60, 0), V(80, 60, 0)))
    sketch.toggleConstruction(dashed)
    ellipse = sketch.addGeometry(Part.Ellipse(V(60, 40, 0), 12, 7))
    sketch.exposeInternalGeometry(ellipse)
    doc.recompute()
    Gui.activeDocument().setEdit(sketch)
    settle(1500)
    Gui.SendMsgToActiveView("ViewFit")
    settle(600)

    outlines("white lines")
    sides("a white line", 35, 20, True)

    hollow = node("PointSet"), node("PointOutlineSet")
    if hollow[1] is not None:
        check("each point has an outline marker of its own or the one for all",
              hollow[0].markerIndex.getNum() == hollow[1].markerIndex.getNum())

    widget, at = on_screen(35, 20)
    hover(widget, at + QtCore.QPoint(3, 3))
    settle(200)
    hover(widget, at)
    settle(400)
    QtTest.QTest.mouseClick(widget, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    settle(600)
    picked = [n for s in Gui.Selection.getSelectionEx("", 0) for n in s.SubElementNames]
    check("a click on the line selects it", len(picked) == 1 and picked[0].lower().endswith("edge1"), picked)
    outline = node("CurvesOutlineMaterials")
    check("the selected line keeps its outline",
          outline is not None and opposite(colours("CurvesMaterials"), colours("CurvesOutlineMaterials")))
    Gui.Selection.clearSelection()
    settle(300)

    Gui.runCommand("Sketcher_CreateLine")
    settle(600)
    origin = node("PointSet"), node("PointOutlineSet")
    if origin[1] is not None:
        check("the origin's hollow marker has no outline",
              origin[1].markerIndex[0] == coin.SoMarkerSet.NONE
              and origin[1].markerIndex.getNum() == origin[0].markerIndex.getNum(),
              origin[1].markerIndex[0])
    widget, at = on_screen(30, 30)
    hover(widget, at - QtCore.QPoint(3, 3))
    settle(200)
    hover(widget, at)
    settle(200)
    QtTest.QTest.mouseClick(widget, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    settle(900)
    for step in (20, 60, 90):
        hover(widget, at + QtCore.QPoint(step, 7))
        settle(200)
    drawn, outline = colours("EditCurvesMaterials"), colours("EditCurvesOutlineMaterials")
    check("the line being drawn has an outline", opposite(drawn, outline), (drawn, outline))
    styles = node("EditCurvesDrawStyle"), node("EditCurvesOutlineDrawStyle")
    check("and it is wider than the line", None not in styles
          and styles[1].lineWidth.getValue() >= styles[0].lineWidth.getValue() + 2)
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Escape)
    settle(300)
    QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Escape)
    settle(300)

    if Gui.activeDocument().getInEdit() is None:
        Gui.activeDocument().setEdit(sketch)
        settle(800)
    VIEW.SetUnsigned("EditedEdgeColor", 0x000000FF)
    settle(800)
    outlines("black lines")
    sides("a black line", 35, 20, False)
    Gui.activeDocument().resetEdit()
    settle(300)


def main():
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
