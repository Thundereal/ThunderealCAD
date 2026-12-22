# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extend edge puts no constraint between the edge and its own point.

Register 928. With auto-constraints on, a line extended along its own
direction got its end constrained onto itself, as the pointer lay on the
extension of a line, its own. Nothing showed it until a dimension was added:
then the sketch had a redundant constraint, was invalid, and the line did not
move.

The tool is run with the mouse, each time on one edge in a new sketch.
Claims:
  - a line extended along itself has no constraint with itself, and takes a
    length after that: the sketch solves and the line has it;
  - an arc whose centre is clicked for the new end has none with its centre;
  - another line is still found: an end put on its extension is constrained
    to it, and one on its end point to that point;
  - a suggestion goes when the pointer leaves it: from another line's end
    back over the edge itself, a click there constrains nothing;
  - with Continuous Creation Mode off the tool ends with its one edge, the
    program running on (it crashed: the tool, deleted, showed its hints).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
import Sketcher
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.15):
    end = time.monotonic() + seconds
    while True:
        QtWidgets.QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mouse(view, kind, pt, button, buttons):
    gv = view.graphicsView()
    vp = gv.viewport()
    x, y = view.getPointOnViewport(pt)
    dpr = vp.devicePixelRatioF()
    pos = QtCore.QPointF(x / dpr, vp.height() - 1 - y / dpr)
    QtWidgets.QApplication.sendEvent(
        vp, QtGui.QMouseEvent(kind, pos, gv.mapToGlobal(pos.toPoint()), button, buttons,
                              QtCore.Qt.NoModifier))


def move(view, pt):
    none = QtCore.Qt.NoButton
    mouse(view, QtCore.QEvent.MouseMove, pt, none, none)
    settle()
    mouse(view, QtCore.QEvent.MouseMove, pt, none, none)
    settle(0.05)


def click(view, pt):
    none, left = QtCore.Qt.NoButton, QtCore.Qt.LeftButton
    move(view, pt)
    mouse(view, QtCore.QEvent.MouseButtonPress, pt, left, left)
    mouse(view, QtCore.QEvent.MouseButtonRelease, pt, left, none)
    settle()


def extended(name, geometry, pick, target, over=()):
    """A sketch of `geometry`, its first edge picked at `pick` and extended to
    `target`, the pointer led over the points `over` between the two; with
    the constraints it got"""
    doc = FreeCAD.newDocument(name)
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    for geo in geometry:
        sk.addGeometry(geo)
    doc.recompute()
    FreeCADGui.ActiveDocument.setEdit(sk.Name)
    settle(1)
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewTop()
    view.fitAll()
    settle(0.5)
    FreeCADGui.runCommand("Sketcher_Extend")
    settle(0.5)
    click(view, pick)
    for pt in over:
        move(view, pt)
    click(view, target)
    settle(0.3)
    FreeCADGui.ActiveDocument.resetEdit()
    settle(0.3)
    made = [(c.Type, c.First, c.FirstPos, c.Second, c.SecondPos) for c in sk.Constraints]
    note("INFO %s: constraints %s" % (name, made))
    return doc, sk, made


def run():
    FreeCADGui.activateWorkbench("SketcherWorkbench")
    prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher")
    prefs.SetBool("ContinuousCreationMode", True)
    prefs.GetGroup("General").SetBool("AutoConstraints", True)

    # off the axes, which are lines too; the second line sets the view's size
    line = Part.LineSegment(V(-20, 10, 0), V(0, 14, 0))
    far = Part.LineSegment(V(-30, -25, 0), V(35, -28, 0))
    along = V(12, 16.4, 0)
    doc, sk, made = extended("AlongItself", (line, far), V(-3, 13.4, 0), along)
    end = sk.Geometry[0].EndPoint
    check("the line is extended", end.distanceToPoint(along) < 0.5, end)
    check("a line extended along itself has no constraint with itself",
          not [c for c in made if c[1] == c[3]], made)
    sk.addConstraint(Sketcher.Constraint("Distance", 0, 40.0))
    doc.recompute()
    check("and takes a length after that: the sketch solves", sk.solve() == 0 and sk.isValid(),
          (sk.solve(), sk.State, sk.RedundantConstraints))
    check("and the line has it", abs(sk.Geometry[0].length() - 40) < 1e-6,
          sk.Geometry[0].length())
    FreeCAD.closeDocument(doc.Name)

    centre = V(-10, 8, 0)
    arc = Part.ArcOfCircle(Part.Circle(centre, V(0, 0, 1), 12), 0.4, 2.0)
    doc, sk, made = extended("OwnCentre", (arc, far), arc.value(0.6), centre)
    check("an arc whose centre is clicked has no constraint with it",
          not [c for c in made if c[1] == c[3]], made)
    FreeCAD.closeDocument(doc.Name)

    # its extension upwards crosses the first line's, at (12, 16.4). The far
    # line keeps that place out of the view's corner: there the navigation cube
    # took the click where the side panel leaves the view narrow
    other = Part.LineSegment(V(9, -20, 0), V(10, -8, 0))
    along = V(10 + 24.4 / 12, 16.4, 0)
    doc, sk, made = extended("OtherExtension", (line, other, far), V(-3, 13.4, 0), along)
    end = sk.Geometry[0].EndPoint
    check("the line is extended to another line's extension", end.distanceToPoint(along) < 0.5,
          end)
    check("an end on another line's extension is constrained to that line",
          ("PointOnObject", 0, 2, 1, 0) in made and len(made) == 1, made)
    FreeCAD.closeDocument(doc.Name)

    tip = V(12, 16.4, 0)
    other = Part.LineSegment(tip, V(16, -20, 0))
    doc, sk, made = extended("OtherEnd", (line, other), V(-3, 13.4, 0), tip)
    check("and one on its end point to that point",
          [c[0] for c in made] == ["Coincident"] and {made[0][1], made[0][3]} == {0, 1}, made)
    FreeCAD.closeDocument(doc.Name)

    back = V(-5, 13, 0)
    doc, sk, made = extended("LeftAgain", (line, other), V(-3, 13.4, 0), back, over=(tip,))
    check("a suggestion the pointer has left is not made", not made, made)
    FreeCAD.closeDocument(doc.Name)

    # last: where it fails the program is gone
    prefs.SetBool("ContinuousCreationMode", False)
    note("INFO Continuous Creation Mode off")
    doc, sk, made = extended("Once", (line, far), V(-3, 13.4, 0), V(12, 16.4, 0))
    check("with Continuous Creation Mode off the edge is extended and the program runs on",
          sk.Geometry[0].EndPoint.x > 11, sk.Geometry[0].EndPoint)
    FreeCAD.closeDocument(doc.Name)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc())
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, main)
