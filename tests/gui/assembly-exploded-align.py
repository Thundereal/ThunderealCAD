# SPDX-License-Identifier: LGPL-2.1-or-later
"""The exploded view's dragger goes to the element under the pointer.

Register 1017. "Align to..." in the panel lets a point of the assembly be
picked for the dragger. At each move of the pointer over an element the panel
asked for its nearest vertex with an argument too many: a TypeError each time,
and the dragger stayed where it was, out of sight.

A box and a cylinder in an assembly, the box selected in the panel, its
dragger at the box's centre. "Align to..." is chosen from the menu, and the
pointer moved over a face near a corner, over an edge near its end, and over
the round edge of the cylinder:
  - the dragger is shown, at the corner, the end, and the circle's centre;
  - nothing is reported;
  - over no part it is hidden.
"""

import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg or "TypeError" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def port():
    return [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget)
        if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()
    ][0]


def go(at):
    """The pointer moved to the pixel of the view, from beside it, as the
    window system moves it"""
    main = FreeCADGui.getMainWindow()
    for p in (at + QtCore.QPoint(3, 0), at):
        glob = port().mapToGlobal(p)
        QtGui.QCursor.setPos(glob)
        try:
            QtTest.QTest.mouseMove(main.windowHandle(), main.mapFromGlobal(glob))
        except Exception as e:  # what the panel raised at the move
            reported.append("%s: %s" % (type(e).__name__, e))
        settle(0.3)


def point_at(view, *xyz):
    # in the widget's own points: the view counts the screen's pixels, two a
    # point at 2x
    ratio = port().devicePixelRatioF()
    go(QtCore.QPoint(*viewport_point(view, FreeCAD.Vector(*xyz), ratio)))


def run():
    FreeCADGui.getMainWindow().showMaximized()
    FreeCADGui.activateWorkbench("AssemblyWorkbench")
    import UtilsAssembly

    doc = FreeCAD.newDocument("ExplodedAlign")
    settle()
    FreeCADGui.runCommand("Assembly_CreateAssembly")
    settle()
    assembly = UtilsAssembly.activeAssembly()
    box = assembly.newObject("Part::Box", "Box")
    cylinder = assembly.newObject("Part::Cylinder", "Cylinder")
    cylinder.Placement.Base = FreeCAD.Vector(30, 0, 0)
    doc.recompute()
    view = FreeCADGui.activeDocument().activeView()
    view.viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(1)
    FreeCADGui.runCommand("Assembly_CreateView")
    settle(0.5)
    if not check("the exploded view's panel opens", FreeCADGui.Control.activeDialog()):
        return
    FreeCADGui.Selection.addSelection(doc.Name, assembly.Name, box.Name + ".")
    settle(0.5)
    dragger = assembly.ViewObject
    check(
        "the box selected, the dragger is at its centre",
        dragger.DraggerVisibility
        and (dragger.DraggerPlacement.Base - FreeCAD.Vector(5, 5, 5)).Length < 1e-6,
        (dragger.DraggerVisibility, dragger.DraggerPlacement.Base),
    )
    button = [
        b
        for b in FreeCADGui.getMainWindow().findChildren(QtWidgets.QAbstractButton)
        if b.objectName() == "btnAlignDragger"
    ][0]
    menu = button.menu()
    [a for a in menu.actions() if a.text() == "Align to..."][0].trigger()
    settle(0.5)
    reported.clear()
    for what, at, wanted in (
        ("a face near a corner", (9, 9, 10), (10, 10, 10)),
        ("an edge near its end", (9, 0, 10), (10, 0, 10)),
        ("the cylinder's round edge", (30, -2, 10), (30, 0, 10)),
    ):
        point_at(view, *at)
        base = dragger.DraggerPlacement.Base
        check(
            what + ": the dragger is shown at its point",
            dragger.DraggerVisibility and (base - FreeCAD.Vector(*wanted)).Length < 1e-6,
            (dragger.DraggerVisibility, base),
        )
    check("nothing is reported", not reported, reported[:2])
    go(QtCore.QPoint(40, port().height() - 40))
    check("over no part the dragger is hidden", not dragger.DraggerVisibility)


def main():
    FreeCAD.Console.AttachObserver(observe)
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    FreeCAD.Console.DetachObserver(observe)
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
