# SPDX-License-Identifier: LGPL-2.1-or-later
"""A tool of BIM that waits for a point gives way to what is started next (1519).

BIM's Wall, Window, Column and others are the active tool while they wait for a
point in the view, as Draft's own are, but had not the finish() that Draft and
the change of the workbench end such a tool with. With Wall waiting, Line did
not start, and another workbench was refused with an error, and left BIM half.
Claims, for each such tool:

  - Draft's Line started meanwhile runs, and two clicks make its line;
  - another workbench is entered, no box asks or tells anything, and nothing of
    the tool is left: no panel, no callback in the view, no preview.

Covering picks the origin of its tiles from its own panel: what ends the active
tool ends the picking, and leaves the panel open.

And another workbench has the program's own File > Save, with its Ctrl+S, where
BIM had IFC's for a locked document; back in BIM, the document has IFC's again.

Usage: Thundereal bim-tools-give-way.py
Env: GT_OUT (required), GT_RESULT (default GT_OUT/result.txt)
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
V = FreeCAD.Vector
TOOLS = (
    "Arch_Wall",
    "Arch_Window",
    "BIM_Column",
    "BIM_Beam",
    "BIM_Box",
    "Arch_Panel",
    "Arch_CurtainWall",
    "Arch_Profile",
    "Arch_Truss",
    "BIM_ImagePlane",
)
boxes = []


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


def closeBoxes():
    """A box that asks or tells is closed, and what it said kept"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box:
        said = box.text() if isinstance(box, QtWidgets.QMessageBox) else box.windowTitle()
        boxes.append(said[:300])
        box.close()


def view():
    return FreeCADGui.activeDocument().activeView()


def steady():
    """Wait until the view keeps its place: one panel goes and another comes"""
    was, since, end = None, time.monotonic(), time.monotonic() + 10
    while time.monotonic() - since < 0.7 and time.monotonic() < end:
        settle(0.05)
        shown = view().graphicsView().viewport()
        now = (shown.mapToGlobal(QtCore.QPoint(0, 0)), shown.size())
        if now != was:
            was, since = now, time.monotonic()


def click(point):
    # events to the window's handle: the desktop's own pointer never moves
    main = FreeCADGui.getMainWindow()
    shown = view().graphicsView().viewport()
    x, y = view().getPointOnViewport(point)
    ratio = shown.devicePixelRatioF()
    place = QtCore.QPoint(round(x / ratio), round(shown.height() - 1 - y / ratio))
    place = main.mapFromGlobal(shown.mapToGlobal(place))
    QtTest.QTest.mouseMove(main.windowHandle(), place - QtCore.QPoint(3, 0))
    settle(0.1)
    QtTest.QTest.mouseMove(main.windowHandle(), place)
    settle(0.2)
    left = QtCore.Qt.LeftButton
    QtTest.QTest.mouseClick(main.windowHandle(), left, QtCore.Qt.NoModifier, place)
    settle()


def begin(tool):
    """The tool waits for its point, in a new document seen from the top"""
    FreeCADGui.activateWorkbench("BIMWorkbench")
    doc = FreeCAD.newDocument("GiveWay")
    view().setCameraType("Orthographic")
    view().viewTop()
    camera = view().getCameraNode()
    camera.height.setValue(200)
    camera.position.setValue(50, 20, 1000)
    camera.nearDistance.setValue(1)
    camera.farDistance.setValue(2000)
    settle()
    before = view().getSceneGraph().getNumChildren()
    FreeCADGui.runCommand(tool)
    settle()
    waits = FreeCAD.activeDraftCommand is not None and FreeCADGui.Snapper.callbackMove is not None
    check(tool + " waits for a point", waits, FreeCAD.activeDraftCommand)
    return doc, before


def end():
    FreeCAD.activeDraftCommand = None
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle()


def toLine(tool):
    doc, _ = begin(tool)
    try:
        FreeCADGui.runCommand("Draft_Line")
    except Exception as e:
        note("INFO Line raised: " + str(e)[-150:].replace("\n", " / "))
    steady()
    click(V(10, 20, 0))
    click(V(90, 20, 0))
    settle(0.5)
    lines = [o for o in doc.Objects if o.Name.startswith("Line")]
    long = lines[0].Shape.Length if len(lines) == 1 else None
    check(tool + ": Line started meanwhile draws its line", long and abs(long - 80) < 2,
          (long, [o.Name for o in doc.Objects]))
    end()


def toWorkbench(tool):
    doc, before = begin(tool)
    del boxes[:]
    try:
        FreeCADGui.activateWorkbench("PartWorkbench")
    except Exception as e:
        note("INFO the workbench raised: " + str(e)[-150:].replace("\n", " / "))
    settle(0.5)
    check(tool + ": another workbench is entered, and no box comes up",
          FreeCADGui.activeWorkbench().name() == "PartWorkbench" and not boxes, boxes)
    left = [FreeCAD.activeDraftCommand, FreeCADGui.Snapper.callbackMove,
            FreeCADGui.Snapper.callbackClick]
    check(tool + ": nothing waits any more", left == [None] * 3, left)
    check(tool + ": its panel is gone", not FreeCADGui.Control.activeDialog())
    count = view().getSceneGraph().getNumChildren()
    check(tool + ": nothing of it is left in the view", count == before, (before, count))
    check(tool + ": and no object is made", not doc.Objects, [o.Name for o in doc.Objects])
    end()


def covering():
    import ArchCoveringGui

    FreeCADGui.activateWorkbench("BIMWorkbench")
    doc = FreeCAD.newDocument("Tiles")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    view().viewTop()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle()
    height = box.Height.Value
    top = next(i for i, f in enumerate(box.Shape.Faces, 1) if f.CenterOfMass.z > height - 1e-6)
    panel = ArchCoveringGui.ArchCoveringTaskPanel(selection=[(box, ["Face%d" % top])])
    FreeCADGui.Control.showDialog(panel)
    settle()
    panel.radio_custom.click()
    from draftutils import gui_utils

    left = []
    for time_ in ("once", "again"):
        panel.btn_pick.click()
        settle()
        tool = FreeCAD.activeDraftCommand
        check("Covering picks the origin " + time_, tool is panel, tool)
        gui_utils.finish_active_command()
        settle()
        check("Covering: the picking is ended, and its panel is open and whole",
              FreeCAD.activeDraftCommand is None and not panel.btn_pick.isChecked()
              and FreeCADGui.Control.activeDialog() and panel.geo_widget.isEnabled())
        # the snapping's own marks, made with its first use in a view, stay
        left.append(view().getSceneGraph().getNumChildren())
    check("Covering: nothing of the picking is left in the view", left[0] == left[1], left)
    FreeCADGui.Control.closeDialog()
    end()


def saveOfTheProgram():
    main = FreeCADGui.getMainWindow()

    def saves():
        """What File has to save with, and the keys of the program's own"""
        found = [a.objectName() for m in main.menuBar().actions()
                 if m.menu() and m.menu().objectName() == "&File" for a in m.menu().actions()]
        own = main.findChild(QtGui.QAction, "Std_Save")
        return sorted(set(found) & {"Std_Save", "IFC_Save"}), own.shortcut().toString()

    FreeCADGui.activateWorkbench("PartWorkbench")
    settle(0.5)
    plain = saves()
    check("another workbench has the program's own Save", plain == (["Std_Save"], "Ctrl+S"), plain)
    FreeCADGui.activateWorkbench("BIMWorkbench")
    settle(1)
    doc = FreeCAD.newDocument("Locked")
    settle()
    # as a document that is an IFC file has it
    doc.addProperty("App::PropertyString", "IfcFilePath", "IFC", "")
    from nativeifc import ifc_status

    ifc_status.on_activate()
    settle(0.5)
    locked = saves()
    check("BIM has IFC's Save for a locked document", locked == (["IFC_Save"], ""), locked)
    FreeCADGui.activateWorkbench("PartWorkbench")
    settle(1)
    check("the other workbench then has the program's own again", saves() == plain, saves())
    FreeCADGui.activateWorkbench("BIMWorkbench")
    settle(1)
    check("and back in BIM the document has IFC's", saves() == locked, saves())
    FreeCADGui.activateWorkbench("PartWorkbench")
    end()


def run():
    image = QtGui.QImage(40, 20, QtGui.QImage.Format_RGB32)
    image.save(os.path.join(OUT, "image.png"))
    # what Image plane asks for
    QtGui.QFileDialog.getOpenFileName = staticmethod(
        lambda *args, **kwargs: (os.path.join(OUT, "image.png"), ""))
    timer = QtCore.QTimer()
    timer.timeout.connect(closeBoxes)
    timer.start(500)
    try:
        for tool in TOOLS:
            for way in (toLine, toWorkbench):
                try:
                    way(tool)
                except Exception:
                    said = traceback.format_exc()[-700:].replace("\n", " / ")
                    note("FAIL %s | %s" % (tool, said))
                    end()
        for way in (covering, saveOfTheProgram):
            try:
                way()
            except Exception:
                said = traceback.format_exc()[-700:].replace("\n", " / ")
                note("FAIL %s | %s" % (way.__name__, said))
                end()
    finally:
        note("DONE")
        os._exit(0)


QtCore.QTimer.singleShot(1500, run)
