# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is selected stays the only thing on top when its container's children change.

Register 1047. A selected part is drawn on top, see-through with its hidden lines,
and those lines can be picked through its faces (View/HiddenLineSelectionOnTop).
The view keeps the scene path of what is on top. When the container of the part
has its children taken out and put in again -- a group added to an App::Part, the
children in another order, and every first click in a joint's panel, which adds
the joint's elements to the assembly -- that path was cut at the container and
never mended: from then on EVERY child of the container was drawn see-through,
and a click on the middle of an upper face of a part that is not selected took
the hidden edge behind it.

What is claimed, each time after the children changed:
  - by the picture: no hidden line is drawn through the upper face of the part
    that is not selected, and one is through the selected part's;
  - by the pointer: on the other part's face the face is lit, and on the selected
    part's own face its hidden edge still is.
The cases: a joint's panel by mouse (the first side clicked, the second click
takes the face it is made on); an App::Part by script (one child more, a group put
in, two children at once, another order, a child taken out); the same with the
part put on top by hand and nothing selected; the selected child itself deleted
and brought back by an undo; the selected child moved, with no regrouping; two
views of one document; a link array with one element more.

And the child that is selected, or on top by hand, deleted with no undo that
keeps it: the view's entry for it must not name its nodes once they are
destroyed, nor keep them. After the delete nothing but this row holds the
child's node, the pointer over the place lights nothing, and the selection is
emptied; the same count after the document is closed with the child selected.
"""

import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest
from PySide6.QtOpenGLWidgets import QOpenGLWidget

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
Qt = QtCore.Qt
V = FreeCAD.Vector
OWN = (5, 5, 10)  # the middle of the upper face of the part at the origin
OTHER = (45, -35, 10)  # and of the part beside it
reported = []
shots = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    if not cond and shots and "drawn" in name:
        # the picture a failed claim was read from
        shots[-1].save(os.path.join(OUT, "failed-%02d.png" % len(os.listdir(OUT))))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def view():
    return FreeCADGui.activeDocument().activeView()


def port():
    """The 3D view's widget: the active view's, where two show side by side"""
    return view().graphicsView()


def pixel(at):
    return view_point(view(), *view().getPointOnViewport(FreeCAD.Vector(*at)))


def window(p):
    """The window and the point in it. Events go in there, as the window
    system's do: the view asks the application which buttons are held"""
    main = FreeCADGui.getMainWindow()
    at = port().mapToGlobal(p)
    QtGui.QCursor.setPos(at)
    return main.windowHandle(), main.mapFromGlobal(at)


def move(p):
    QtTest.QTest.mouseMove(*window(p))


def press(p):
    w, at = window(p)
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, at)


def release(p):
    w, at = window(p)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, at)


def hover(at):
    """The pointer comes to the point; what is lit there"""
    p = pixel(at)
    move(p + QtCore.QPoint(3, 0))
    settle(0.3)
    move(p)
    settle(0.3)
    pre = FreeCADGui.Selection.getPreselection()
    return pre.SubElementNames[0] if pre and pre.SubElementNames else ""


def click(at):
    lit = hover(at)
    p = pixel(at)
    press(p)
    settle(0.1)
    release(p)
    settle(0.8)  # longer than a double click
    return lit


def button(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(which) is not None:
            box.button(which).click()
            settle(0.5)
            return True
    return False


def held():
    """The parts the open panel has, as (part, element)"""
    import JointObject

    task = JointObject.activeTask
    return [(r[0].Name, r[1][0].split(".")[-1]) for r in task.refs] if task else None


def panel(kind="Fixed"):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("Assembly_CreateJoint" + kind)
    settle(0.5)
    return bool(FreeCADGui.Control.activeDialog())


def cancel():
    if FreeCADGui.Control.activeDialog():
        button(QtWidgets.QDialogButtonBox.Cancel)
    settle(0.3)


def scene(name):
    """A small grounded box, two more parts beside it"""
    import UtilsAssembly

    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    settle()
    FreeCADGui.runCommand("Assembly_CreateAssembly")
    settle(0.5)
    assembly = UtilsAssembly.activeAssembly()
    for part, x in (("Box", 0), ("Arm", 40), ("Third", -40)):
        assembly.newObject("Part::Box", part).Placement.Base = FreeCAD.Vector(x, -x, 0)
    doc.recompute()
    view().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(1)
    camera = view().getCameraNode()
    camera.height = camera.height.getValue() * 1.8
    settle(0.5)
    click(OWN)
    FreeCADGui.runCommand("Assembly_ToggleGrounded")
    FreeCADGui.Selection.clearSelection()
    settle(0.5)
    return doc


def away():
    """The pointer off the parts, nothing lit"""
    move(QtCore.QPoint(6, 6))
    settle(0.4)


def lined(at):
    """Whether a line is drawn through the middle of a box's front face. Seen
    along the isometric view a hidden lower edge of the box lies behind it,
    slanting across the screen: drawn only when the box is see-through"""
    away()
    gl = [w for w in port().findChildren(QOpenGLWidget) if w.isVisible()][0]
    p = gl.mapFromGlobal(port().mapToGlobal(pixel(at)))
    img = gl.grabFramebuffer()
    shots[:] = [img]
    k = img.width() / float(gl.width())
    x, y = int(round(p.x() * k)), int(round(p.y() * k))

    def far(a, b):
        return max(abs(a.red() - b.red()), abs(a.green() - b.green()), abs(a.blue() - b.blue()))

    above, below = img.pixelColor(x, y - 8), img.pixelColor(x, y + 8)
    return any(
        far(img.pixelColor(x, y + d), above) > 40 and far(img.pixelColor(x, y + d), below) > 40
        for d in (-2, -1, 0, 1, 2)
    )


def front(top):
    """The middle of the front face of the box whose upper face's middle is given"""
    return (top[0], top[1] - 5, top[2] - 5)


def selected():
    return [
        (s.ObjectName, [n.split(".")[-1] for n in s.SubElementNames])
        for s in FreeCADGui.Selection.getSelectionEx("*", 0)
    ]


def element(name):
    return name.split(".")[-1]


def look_at(doc):
    doc.recompute()
    view().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(1)
    camera = view().getCameraNode()
    camera.height = camera.height.getValue() * 1.5
    settle(0.5)


def claims(where, own=OWN, other=OTHER, on_top=True):
    """The other part is not on top, the part that is on top still is"""
    check("%s: no hidden line is drawn through the other part" % where, not lined(front(other)))
    check(
        "%s: the part on top is drawn see-through, its hidden line showing" % where,
        lined(front(own)),
    )
    lit = hover(other)
    check(
        "%s: the pointer on the other part's face lights the face" % where,
        element(lit) == "Face6",
        lit,
    )
    lit = hover(own)
    check(
        "%s: the pointer on the face of the part on top lights its hidden edge" % where,
        element(lit) == "Edge3",
        lit,
    )
    away()


def box(holder, name, x):
    b = holder.newObject("Part::Box", name)
    b.Placement.Base = V(x, -x, 0)
    return b


def holder_scene(name):
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    settle()
    part = doc.addObject("App::Part", "Holder")
    box(part, "One", 0)
    box(part, "Two", 40)
    look_at(doc)
    return doc, part


def changes(doc, part):
    """The ways an App::Part's children change, each from a part of four boxes"""

    def one_more():
        box(part, "More%d" % len(part.Group), -40)

    def a_group():
        part.newObject("App::DocumentObjectGroup", "Folder")

    def two_at_once():
        a = doc.addObject("Part::Box", "A")
        b = doc.addObject("Part::Box", "B")
        a.Placement.Base = V(-80, 80, 0)
        b.Placement.Base = V(-120, 120, 0)
        part.addObjects([a, b])

    def another_order():
        part.Group = list(reversed(part.Group))

    def one_out():
        part.removeObject(doc.getObject("A"))

    return [
        ("one child more", one_more),
        ("a group put in", a_group),
        ("two children at once", two_at_once),
        ("the children in another order", another_order),
        ("a child taken out", one_out),
    ]


def in_holder(mode, by_hand):
    """A child of an App::Part selected by a click -- or put on top by hand with
    nothing selected -- and the part's children changed by script"""
    how = "on top by hand" if by_hand else "selected"
    doc, part = holder_scene("Holder%s%s" % ("Hand" if by_hand else "", mode))
    for what, change in changes(doc, part):
        where = "%s, a child of a Part %s, %s" % (mode, how, what)
        FreeCADGui.Selection.clearSelection()
        if by_hand:
            view().removeObjectOnTop()
        settle(0.3)
        if by_hand:
            view().addObjectOnTop(part, "One.")
            settle(0.5)
        else:
            click(OWN)
            if not check(
                "%s: the click selects the child's face" % where,
                selected() == [("Holder", ["Face6"])],
                selected(),
            ):
                continue
        away()
        change()
        doc.recompute()
        settle(0.6)
        if by_hand:
            check(
                "%s: no hidden line is drawn through the other part's face" % where,
                not lined(front(OTHER)),
            )
            check("%s: the part on top is drawn see-through" % where, lined(front(OWN)))
            lit = hover(OTHER)
            check(
                "%s: the pointer on the other part's face lights the face" % where,
                element(lit) == "Face6",
                lit,
            )
            away()
        else:
            check(
                "%s: the child is still selected" % where,
                selected() == [("Holder", ["Face6"])],
                selected(),
            )
            claims(where)
    FreeCADGui.Selection.clearSelection()
    if by_hand:
        view().removeObjectOnTop()
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def deleted_and_back(mode):
    """The selected child itself deleted, and brought back by an undo"""
    doc, part = holder_scene("Deleted" + mode)
    where = "%s, the selected child of a Part deleted" % mode
    click(OWN)
    away()
    doc.openTransaction("Delete")
    doc.removeObject("One")
    doc.commitTransaction()
    doc.recompute()
    settle(0.6)
    check("%s: nothing is selected" % where, selected() == [], selected())
    check("%s: no hidden line is drawn through the other part" % where, not lined(front(OTHER)))
    lit = hover(OTHER)
    check(
        "%s: the pointer on the other part's face lights the face" % where,
        element(lit) == "Face6",
        lit,
    )
    away()
    doc.undo()
    doc.recompute()
    settle(0.6)
    where = "%s, the deleted child brought back by an undo" % mode
    check("%s: the child is there again" % where, doc.getObject("One") is not None)
    check("%s: no hidden line is drawn through the other part" % where, not lined(front(OTHER)))
    check("%s: none through the child, which is not selected" % where, not lined(front(OWN)))
    lit = hover(OTHER)
    check(
        "%s: the pointer on the other part's face lights the face" % where,
        element(lit) == "Face6",
        lit,
    )
    lit = hover(OWN)
    check(
        "%s: the pointer on the child's face lights the face" % where, element(lit) == "Face6", lit
    )
    away()
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def deleted_for_good(mode, by_hand):
    """The child that is selected -- or on top by hand -- deleted with no undo
    that keeps it: its nodes are destroyed while the view still has an entry
    for it. Then the pointer over the place, and the selection emptied"""
    how = "on top by hand" if by_hand else "selected"
    doc, part = holder_scene("Gone%s%s" % ("Hand" if by_hand else "", mode))
    doc.UndoMode = 0
    where = "%s, a child of a Part %s and deleted for good" % (mode, how)
    node = doc.One.ViewObject.RootNode
    if by_hand:
        view().addObjectOnTop(part, "One.")
        settle(0.5)
    else:
        click(OWN)
        check(
            "%s: the click selects the child's face" % where,
            selected() == [("Holder", ["Face6"])],
            selected(),
        )
    away()
    doc.removeObject("One")
    doc.recompute()
    settle(0.6)
    check(
        "%s: nothing but this row holds the child's node any more" % where,
        node.getRefCount() == 1,
        node.getRefCount(),
    )
    check("%s: nothing is selected" % where, selected() == [], selected())
    check("%s: no hidden line is drawn through the other part" % where, not lined(front(OTHER)))
    lit = hover(OWN)
    check(
        "%s: the pointer over the place where the child was lights nothing" % where, lit == "", lit
    )
    lit = hover(OTHER)
    check(
        "%s: the pointer on the other part's face lights the face" % where,
        element(lit) == "Face6",
        lit,
    )
    away()
    FreeCADGui.Selection.clearSelection()
    if by_hand:
        view().removeObjectOnTop()
    settle(0.4)
    lit = hover(OTHER)
    check(
        "%s, the selection emptied: the pointer on the other part's face lights the face" % where,
        element(lit) == "Face6",
        lit,
    )
    away()
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def closed_while_selected(mode):
    """The document closed with its child still selected: what the view kept
    for the selection lets go of the child's nodes with it"""
    doc, part = holder_scene("Closed" + mode)
    where = "%s, the document closed with a child of a Part selected" % mode
    node = doc.One.ViewObject.RootNode
    click(OWN)
    away()
    part.newObject("App::DocumentObjectGroup", "Folder")
    doc.recompute()
    settle(0.6)
    check("%s: the child is selected" % where, selected() == [("Holder", ["Face6"])], selected())
    FreeCAD.closeDocument(doc.Name)
    settle(0.6)
    check(
        "%s: nothing but this row holds the child's node any more" % where,
        node.getRefCount() == 1,
        node.getRefCount(),
    )


def moved(mode):
    """The selected child moved, as a solve moves a part: no regrouping"""
    doc, part = holder_scene("Moved" + mode)
    where = "%s, the selected child of a Part moved" % mode
    click(OWN)
    away()
    by = V(0, 0, 14)
    doc.One.Placement.Base = by
    doc.recompute()
    settle(0.6)
    there = tuple(V(*OWN) + by)
    check(
        "%s: the child is still selected" % where, selected() == [("Holder", ["Face6"])], selected()
    )
    claims(where, own=there)
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def two_views(mode):
    """Two views of the one document, side by side: each view keeps paths of
    its own. The click is made in the second view; the first is looked at
    once the second is closed"""
    doc, part = holder_scene("Views" + mode)
    first = view()
    FreeCADGui.runCommand("Std_ViewCreate")
    settle(1.2)
    made = FreeCADGui.activeDocument().mdiViewsOfType("Gui::View3DInventor")
    second = [v for v in made if v is not first]
    if not check("%s, two views of the document were made" % mode, len(second) == 1, len(made)):
        FreeCAD.closeDocument(doc.Name)
        return
    look_at(doc)
    click(OWN)
    away()
    part.newObject("App::DocumentObjectGroup", "Folder")
    doc.recompute()
    settle(0.6)
    claims("%s, two views, a group put into the Part, the view clicked in" % mode)
    second[0].close()
    settle(1.0)
    left = FreeCADGui.activeDocument().mdiViewsOfType("Gui::View3DInventor")
    if check("%s, two views: the other view is left" % mode, len(left) == 1, len(left)):
        look_at(doc)
        claims("%s, two views, a group put into the Part, the other view" % mode)
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def in_array(mode):
    """An element of a link array selected, an element added"""
    doc = FreeCAD.newDocument("Row" + mode)
    settle()
    base = doc.addObject("Part::Box", "Base")
    base.Visibility = False
    link = doc.addObject("App::Link", "Row")
    link.LinkedObject = base
    link.ElementCount = 3
    doc.recompute()
    for i, one in enumerate(link.ElementList):
        one.Placement.Base = V(40 * i, -40 * i, 0)
    look_at(doc)
    where = "%s, an element of a link array selected, one element more" % mode
    click(OWN)
    check(
        "%s: the click selects the element's face" % where,
        selected() == [("Row", ["Face6"])],
        selected(),
    )
    away()
    link.ElementCount = 4
    doc.recompute()
    settle(0.6)
    claims(where)
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def in_joint_panel(mode):
    """A joint's panel by mouse: the first side clicked, which adds the joint's
    elements to the assembly; the second click on the middle of an upper face"""
    doc = scene("Joint" + mode)
    where = "%s, a joint's panel, the first side clicked" % mode
    arm = tuple(doc.Arm.Placement.multVec(V(*OWN)))
    third = tuple(doc.Third.Placement.multVec(V(*OWN)))
    ground = tuple(doc.Box.Placement.multVec(V(*OWN)))
    panel("Fixed")
    click(arm)
    check("%s: the panel has the face clicked" % where, held() == [("Arm", "Face6")], held())
    check(
        "%s: no hidden line is drawn through the second part's face" % where,
        not lined(front(third)),
    )
    check(
        "%s: no hidden line is drawn through the grounded part's face" % where,
        not lined(front(ground)),
    )
    lit = hover(third)
    check(
        "%s: the pointer on the second part's face lights the face" % where,
        element(lit) == "Face6",
        lit,
    )
    away()
    click(third)
    got = sorted(held() or [])
    check(
        "%s: the second click takes the face it is made on" % where,
        got == [("Arm", "Face6"), ("Third", "Face6")],
        got,
    )
    cancel()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.activeDocument().resetEdit()
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def run():
    FreeCADGui.getMainWindow().showMaximized()
    mode = "the renderer"
    FreeCADGui.activateWorkbench("PartWorkbench")
    in_holder(mode, False)
    in_holder(mode, True)
    deleted_and_back(mode)
    deleted_for_good(mode, False)
    deleted_for_good(mode, True)
    closed_while_selected(mode)
    moved(mode)
    in_array(mode)
    two_views(mode)
    FreeCADGui.activateWorkbench("AssemblyWorkbench")
    in_joint_panel(mode)
    check("nothing was reported as an error", not reported, reported[:3])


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
