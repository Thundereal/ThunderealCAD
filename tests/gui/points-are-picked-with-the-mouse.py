# SPDX-License-Identifier: LGPL-2.1-or-later
"""Points are picked in the 3D view with the mouse (register 1514).

The tools that ask Coin's event for the pointer's place took it by
event.getPosition().getValue(). The pivy that SWIG 4.5 makes gives a bare
pointer there and not two numbers: every move of the pointer raised a
TypeError, and no point was taken. The events go to the window, so they take
the way of the real ones:

  - BIM's Wall: two clicks make a wall between them; Structure, Window and Box.
  - Draft Edit: a wire's end is taken, moved and let go; the menu's place.
  - Draft's polar and circular array: the centre is the pointer's; Draft's point.
  - CAM's point picking, on a model and on a path.
  - BIM's selection of what lies behind, with Tab.

What the run's own pivy gives is said first; the claims are to hold with any.

Usage: Thundereal points-are-picked-with-the-mouse.py
Env: GT_OUT (required), GT_RESULT (default GT_OUT/result.txt)
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from pivy import coin
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
LEFT = QtCore.Qt.LeftButton
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def step(name, workbench, fn):
    try:
        FreeCADGui.activateWorkbench(workbench)
        FreeCAD.newDocument("Mouse")
        view().setCameraType("Orthographic")
        view().viewTop()
        settle()
        fn(FreeCAD.ActiveDocument)
    except Exception:
        note("FAIL " + name + " | " + traceback.format_exc()[-900:].replace("\n", " / "))
    try:
        tool = getattr(FreeCAD, "activeDraftCommand", None)
        if tool:
            tool.finish()
    except Exception:
        pass
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    settle()
    for doc in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(doc)
    settle()


def view():
    return FreeCADGui.activeDocument().activeView()


def show(centre, height):
    """The view from the top, so many millimetres high"""
    camera = view().getCameraNode()
    camera.height.setValue(height)
    camera.position.setValue(centre.x, centre.y, 1000)
    camera.nearDistance.setValue(1)
    camera.farDistance.setValue(2000)
    settle()


def at(point):
    """Where the point is, in the main window"""
    x, y = view().getPointOnViewport(point)
    shown = view().graphicsView().viewport()
    ratio = shown.devicePixelRatioF()
    place = QtCore.QPoint(round(x / ratio), round(shown.height() - 1 - y / ratio))
    return FreeCADGui.getMainWindow().mapFromGlobal(shown.mapToGlobal(place))


def move(point):
    # to the window's handle: the desktop's own pointer never moves
    window = FreeCADGui.getMainWindow().windowHandle()
    QtTest.QTest.mouseMove(window, at(point) - QtCore.QPoint(3, 0))
    settle(0.1)
    QtTest.QTest.mouseMove(window, at(point))
    settle()


def click(point):
    move(point)
    window = FreeCADGui.getMainWindow().windowHandle()
    QtTest.QTest.mouseClick(window, LEFT, QtCore.Qt.NoModifier, at(point))
    settle()


def near(a, b, by=1.0):
    return a is not None and b is not None and (V(a.x, a.y, 0) - V(b.x, b.y, 0)).Length < by


def wall(doc):
    import Draft

    show(V(50, 20, 0), 200)
    FreeCADGui.runCommand("Arch_Wall")
    settle()
    click(V(10, 20, 0))
    click(V(90, 20, 0))
    settle(1)
    walls = [o for o in doc.Objects if Draft.getType(o) == "Wall"]
    if check("Wall: two clicks make a wall", len(walls) == 1, walls):
        length = walls[0].Shape.BoundBox.XLength
        check("Wall: it is as long as they are apart", abs(length - 80) < 2, length)


def onePoint(doc):
    import Draft

    show(V(50, 20, 0), 5000)
    for command, kind in (("BIM_Column", "Structure"), ("Arch_Window", "Window")):
        FreeCADGui.runCommand(command)
        settle(0.5)
        place = V(600, 400, 0)
        click(place)
        settle(1)
        made = [o for o in doc.Objects if Draft.getType(o) == kind]
        box = made[0].Shape.BoundBox if len(made) == 1 else None
        check(kind + ": a click makes one, there",
              box is not None and box.isValid() and box.XMin - 10 < 600 < box.XMax + 10
              and box.YMin - 10 < 400 < box.YMax + 10, box or made)
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()


def box(doc):
    from bimcommands.BimBox import BIM_Box

    show(V(50, 20, 0), 200)
    tools = []
    real = BIM_Box.PointCallback

    def callback(self, point, snapinfo):  # the snapper counts its arguments
        tools.append(self)
        real(self, point, snapinfo)

    BIM_Box.PointCallback = callback
    try:
        FreeCADGui.runCommand("BIM_Box")
        settle()
        click(V(10, 20, 0))
        move(V(70, 20, 0))
    finally:
        BIM_Box.PointCallback = real
    length = FreeCAD.Units.Quantity(tools[0].Length.text()).Value if tools else None
    check("Box: a click takes its corner, the pointer its length",
          len(tools) == 1 and near(tools[0].points[0], V(10, 20, 0)) and abs(length - 60) < 2,
          length)
    if tools:
        tools[0]._finish()


def draftEdit(doc):
    import Draft

    line = Draft.make_wire([V(0, 0, 0), V(40, 0, 0)])
    doc.recompute()
    show(V(30, 10, 0), 100)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(line)
    FreeCADGui.runCommand("Draft_Edit")
    settle()
    tool = FreeCAD.activeDraftCommand
    click(V(40, 0, 0))
    check("Draft Edit: a click takes the end", tool.editing == 1, tool.editing)
    click(V(50, 20, 0))
    check("Draft Edit: the end goes to the next click", near(line.Points[1], V(50, 20, 0)),
          line.Points[1])
    window = FreeCADGui.getMainWindow().windowHandle()
    asked = []
    tool.get_selected_obj_at_position = lambda pos: asked.append(tuple(pos))
    try:
        QtTest.QTest.mouseClick(window, LEFT, QtCore.Qt.AltModifier, at(V(10, 30, 0)))
        settle()
    finally:
        del tool.get_selected_obj_at_position
    check("Draft Edit: its menu has the pointer's place", asked and len(asked[0]) == 2, asked)


def arrays(doc):
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    show(V(20, 20, 0), 100)
    for command in ("Draft_PolarArray", "Draft_CircularArray"):
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(box)
        FreeCADGui.runCommand(command)
        settle()
        source = FreeCADGui.Snapper.pointConstraintProvider.source_command
        move(V(30, 40, 0))
        check(command + ": its centre is where the pointer is", near(source.point, V(30, 40, 0)),
              source.point)
        source.ui.reject()
        settle()


def draftPoint(doc):
    show(V(20, 20, 0), 100)
    FreeCADGui.runCommand("Draft_Point")
    settle()
    click(V(30, 40, 0))
    settle(1)
    points = [o for o in doc.Objects if hasattr(o, "X") or o.Name.startswith("Point")]
    base = points[0].Shape.Vertexes[0].Point if points else None
    check("Draft's point: a click makes it there", near(base, V(30, 40, 0)), base)


def camPoint(doc):
    from Path.Base.Gui import GetPoint
    import Path

    doc.addObject("Part::Box", "Box")
    path = doc.addObject("Path::Feature", "Way")
    path.Path = Path.Path([Path.Command("G0", {"X": 30, "Y": 30, "Z": 0}),
                           Path.Command("G1", {"X": 60, "Y": 30, "Z": 0, "F": 1})])
    doc.recompute()
    show(V(30, 20, 0), 80)
    holder = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(holder)
    for onPath, point, obj in ((False, V(4, 5, 10), doc.Box), (True, V(45, 30, 0), path)):
        form = QtWidgets.QWidget()
        layout.addWidget(form)
        holder.show()
        got = []
        panel = GetPoint.TaskPanel(form, onPath)
        panel.getPoint(lambda p, o: got.append((p, o)))
        settle()
        move(V(20, -10, 0))
        check("CAM, on a path %s: nothing under the pointer, no object" % onPath,
              panel.obj is None, panel.obj)
        click(point)
        check("CAM, on a path %s: a click gives the point and its object" % onPath,
              len(got) == 1 and got[0][1] == obj and near(got[0][0], point), got)
        panel.pointReject()
        settle()


def behind(doc):
    for name, z in (("Low", 0), ("High", 20)):
        doc.addObject("Part::Box", name).Placement.Base.z = z
    doc.recompute()
    show(V(5, 5, 0), 40)
    main = FreeCADGui.getMainWindow()

    def tab(places):
        """What Tab goes on to, pressed at one place after the other"""
        seen = []
        for place in places:
            move(place)
            view().graphicsView().setFocus()
            QtTest.QTest.keyClick(main.windowHandle(), QtCore.Qt.Key_Tab)
            settle(0.1)
            now = FreeCADGui.Selection.getPreselection()
            seen.append((getattr(now.Object, "Name", None), *now.SubElementNames))
        return seen

    # The upper box's two faces, then the lower one's: the middle of a face is on
    # the line its two triangles share, where a pick has it twice (register 1518)
    wanted = ["High", "High", "Low", "Low", "High"]
    seen = tab([V(5, 5, 0)] * 5)
    check("BIM: Tab goes on to what lies behind", [n[0] for n in seen] == wanted
          and len(set(seen)) == 4, seen)
    seen = tab([V(2 + 0.1 * i, 7, 0) for i in range(5)])
    check("BIM: and goes on though the pointer moves a little over the same things",
          len(set(seen[:4])) == 4 and seen[4] == seen[0], seen)


def run():
    try:
        settle(0.5)
        value = coin.SbVec2s(3, 4)
        note("INFO pivy's getValue(): %s; as a sequence: %s" % (value.getValue(), tuple(value)))
        step("Wall", "BIMWorkbench", wall)
        step("Structure, Window", "BIMWorkbench", onePoint)
        step("Box", "BIMWorkbench", box)
        step("Draft Edit", "DraftWorkbench", draftEdit)
        step("arrays", "DraftWorkbench", arrays)
        step("Draft's point", "DraftWorkbench", draftPoint)
        step("CAM's point", "CAMWorkbench", camPoint)
        step("BIM's Tab", "BIMWorkbench", behind)
    finally:
        note("DONE")
        os._exit(0)


QtCore.QTimer.singleShot(1500, run)
