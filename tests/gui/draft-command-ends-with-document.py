"""A Draft command ends when the document it works in closes (1447).

It went on: its panel stayed in the task view, and the next click or the next
Draft command had an error box, its view being gone.

Claims, for each command, with two of its points given and a second document
open: the document closed, no Draft command runs, its panel is gone, there was
no error, and the other document has nothing new and no undo step. A command
in the other document goes on when the first one closes.

Run through scripts/gui-test.cmd (Windows) or scripts/gui-test.sh (xvfb).
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
POINTS = [App.Vector(0, 0, 0), App.Vector(10, 0, 0)]
# the command, what is selected for it, how many points it is given
COMMANDS = [
    ("Draft_Line", "", 1),
    ("Draft_Wire", "", 2),
    ("Draft_BSpline", "", 2),
    ("Draft_BezCurve", "", 2),
    ("Draft_Circle", "", 1),
    ("Draft_Rectangle", "", 1),
    ("Draft_Dimension", "", 2),
    ("Draft_Text", "", 0),
    ("Draft_Move", "Box", 1),
    ("Draft_Rotate", "Box", 1),
    ("Draft_Edit", "Wire", 0),
    ("Draft_SelectPlane", "", 0),
]
# Those of BIM take a place at the Draft command's, and have the Snapper ask for their points
BIM = [
    ("Arch_Wall", "", 0),
    ("Arch_Wall", "", 1),
    ("BIM_Column", "", 0),
    ("Arch_Panel", "", 0),
    ("Arch_Profile", "", 0),
    ("Arch_Window", "", 0),
    ("Arch_CurtainWall", "", 1),
    ("Arch_Truss", "", 1),
    ("BIM_Box", "", 1),
]
boxes = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def error_box():
    """An error box stops everything behind it: noted, and closed"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        texts = [w.text()[:120] for w in box.findChildren(QtWidgets.QLabel) if w.text()]
        boxes.append(texts)
        box.close()


def plane():
    """The working plane's directions, to a few digits"""
    import WorkingPlane

    wp = WorkingPlane.get_working_plane(update=False)
    return [round(c, 3) for v in (wp.u, wp.v, wp.axis) for c in v]


def click(doc):
    """In the middle of the document's view"""
    view = Gui.getDocument(doc.Name).ActiveView.graphicsView().viewport()
    at = QtCore.QPointF(view.rect().center())
    for kind, buttons in ((QtCore.QEvent.MouseMove, QtCore.Qt.NoButton),
                          (QtCore.QEvent.MouseButtonPress, QtCore.Qt.LeftButton),
                          (QtCore.QEvent.MouseButtonRelease, QtCore.Qt.NoButton)):
        button = QtCore.Qt.NoButton if kind == QtCore.QEvent.MouseMove else QtCore.Qt.LeftButton
        event = QtGui.QMouseEvent(kind, at, QtCore.QPointF(view.mapToGlobal(at.toPoint())), button,
                                  buttons, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(view, event)
        settle(0.1)


def running():
    return getattr(App, "activeDraftCommand", None)


def begin(command, selected, points):
    doc = App.newDocument("Closes")
    doc.addObject("Part::Box", "Box")
    import Draft

    wire = Draft.make_wire([App.Vector(0, 0, 0), App.Vector(5, 0, 0), App.Vector(5, 5, 0)])
    doc.recompute()
    settle(0.2)
    Gui.Selection.clearSelection()
    if selected:
        Gui.Selection.addSelection(wire if selected == "Wire" else doc.getObject(selected))
    Gui.runCommand(command)
    settle(0.4)
    for p in POINTS[:points]:
        if hasattr(running(), "numericInput"):
            running().numericInput(p.x, p.y, p.z)
        elif running() is not None:
            Gui.draftToolBar.pointcallback(p, True, False)
        settle(0.1)
    return doc


def of(command, selected, points):
    other = App.newDocument("Stays")
    other.addObject("Part::Box", "Box")
    other.recompute()
    other.clearUndos()
    before = [o.Name for o in other.Objects]
    level = plane()
    doc = begin(command, selected, points)
    if not check(command + ": it runs", running() is not None):
        App.closeDocument(doc.Name)
        App.closeDocument(other.Name)
        return
    del boxes[:]
    tool = running()
    App.closeDocument(doc.Name)
    settle(0.5)
    ended = running() is None
    if hasattr(tool, "wp"):
        check(command + ": the working plane is as it was", plane() == level, plane())
    check(command + ": it ended with its document", ended)
    check(command + ": its panel is gone", not Gui.Control.activeDialog())
    check(command + ": nothing waits for a point", Gui.Snapper.callbackClick is None)
    # what the user does next, in the other document
    Gui.setActiveDocument(other.Name)
    settle(0.1)
    click(other)
    check(command + ": a click there makes nothing", not boxes and not App.activeDraftCommand
          and [o.Name for o in other.Objects] == before, boxes)
    Gui.runCommand("Draft_Line")
    settle(0.3)
    # each is one object for the whole session: told by the document it works in
    new = running() is not None and getattr(running(), "doc", None) == other
    check(command + ": no error, and the next command runs", new and not boxes, boxes)
    if running() is not None:
        try:
            running().finish()
        except Exception as err:
            note("INFO ended by the test: %s" % err)
            App.activeDraftCommand = None
    settle(0.3)
    names = [o.Name for o in other.Objects]
    check(command + ": the other document has nothing new", names == before, names)
    check(command + ": and no undo step", other.UndoCount == 0, other.UndoNames)
    Gui.Control.closeDialog()
    App.closeDocument(other.Name)
    settle(0.1)


def in_the_other():
    first = App.newDocument("First")
    settle(0.1)
    doc = begin("Draft_Wire", "", 2)
    App.closeDocument(first.Name)
    settle(0.3)
    check("a command of another document goes on", running() is not None)
    if running() is not None:
        running().finish()
    settle(0.3)
    check("and makes its object", len(doc.Objects) == 3, [o.Name for o in doc.Objects])
    App.closeDocument(doc.Name)


def run():
    watch = QtCore.QTimer()
    watch.timeout.connect(error_box)
    watch.start(200)
    try:
        Gui.activateWorkbench("DraftWorkbench")
        settle(0.5)
        for command, selected, points in COMMANDS:
            of(command, selected, points)
        in_the_other()
        if any(name == "BIMWorkbench" for name in Gui.listWorkbenches()):
            Gui.activateWorkbench("BIMWorkbench")
            settle(1)
            for command, selected, points in BIM:
                of(command, selected, points)
        else:
            note("INFO BIM is not built")
    except Exception:
        note("FAIL " + traceback.format_exc())
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
