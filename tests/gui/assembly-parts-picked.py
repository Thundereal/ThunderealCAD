# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part of an active assembly is picked by the mouse in the 3D view.

Register 1021. An assembly that is active is in edit, and the view passes over
the object in edit, which picks its own elements itself (a sketch,
2026-10-02). Every part of an assembly is picked by a path that starts at the
assembly: none could be hovered, clicked or dragged while it was active, and a
joint's panel got nothing. Our rows select by addSelection(), which goes past
the view.

Here every pick is a mouse event sent to the view, with the renderer and with
the legacy render type (View/Render Type = Legacy, render cache 0; not on
macOS, which has none):
  - a face and an edge of a part, a part behind a link: lit under the pointer
    and selected by a click; a click beside everything clears;
  - the fixed joint's panel takes its two sides from two clicks, though the axes
    it shows under the pointer are between, and another side when opened again;
  - a part is dragged by the mouse, from the part itself, and the other parts
    stay;
  - the same picks in an assembly active inside another one, named by the
    outer.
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
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
FREE = (15, -30, 40)  # over no part
Qt = QtCore.Qt
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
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
    return [
        w
        for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget)
        if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()
    ][0]


def pixel(at):
    """The place of a point of the scene in the view's widget, in the widget's
    own points: the view counts the screen's pixels, two a point at 2x"""
    ratio = port().devicePixelRatioF()
    return QtCore.QPoint(*viewport_point(view(), FreeCAD.Vector(*at), ratio))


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


def selected():
    """(top object, path with the element's plain name) of each"""
    out = []
    for s in FreeCADGui.Selection.getSelectionEx("*", 0):
        for sub in s.SubElementNames or ("",):
            path = [n for n in sub.split(".") if not n.startswith(";")]
            out.append((s.ObjectName, ".".join(path)))
    return out


def drag(at, to):
    p, q = pixel(at), pixel(to)
    hover(at)
    press(p)
    settle(0.1)
    for i in range(1, 11):
        move(p + (q - p) * i / 10)
        settle(0.06)
    release(q)
    settle(0.8)


def picks(where, top, prefix):
    """The parts of the active assembly, by the names `top` gives them"""
    for what, at, name in (
        ("a face", (4, 4, 10), "Box.Face6"),
        ("an edge", (5, 0, 10), "Box.Edge10"),
        ("another part's edge", (30, -2, 10), "Cylinder.Edge3"),
        ("a face of a part behind a link", (4, 54, 10), "Linked.Face6"),
    ):
        FreeCADGui.Selection.clearSelection()
        settle()
        lit = click(at)
        check("%s: %s is lit" % (where, what), lit == prefix + name, (lit, prefix + name))
        check("%s: a click selects it" % where, selected() == [(top, prefix + name)], selected())
    click(FREE)
    check("%s: a click beside everything clears" % where, not selected(), selected())


def button(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(which) is not None:
            box.button(which).click()
            settle(0.5)
            return True
    return False


def sides(joint):
    """The part and the element of each of a joint's two sides"""
    import JointObject

    refs = [JointObject.sideRef(joint, i) for i in (1, 2)]
    return [r and (r[0].Name, r[1][0].split(".")[-1]) for r in refs]


def on(part, *local):
    """The point of the part, where the part is now"""
    return tuple(part.Placement.multVec(FreeCAD.Vector(*local)))


def closer(at):
    """The view so near that 2 mm of a part are far more than the pointer
    reaches, `at` in its middle; what puts it back"""
    camera = view().getCameraNode()
    height, position = camera.height.getValue(), camera.position.getValue().getValue()
    camera.height = port().height() / 10.0  # ten points to the millimetre
    back = view().getViewDirection() * camera.focalDistance.getValue()
    camera.position.setValue(*(FreeCAD.Vector(*at) - back))
    settle(0.3)

    def restore():
        camera.height = height
        camera.position.setValue(*position)
        settle(0.3)

    return restore


def joint(where, assembly):
    """Made, and changed, by clicks on the parts"""
    doc = assembly.Document
    before = {o.Name for o in doc.Objects}
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("Assembly_CreateJointFixed")
    settle(0.5)
    if not check(
        "%s: the fixed joint's panel opens" % where, bool(FreeCADGui.Control.activeDialog())
    ):
        return
    click((4, 4, 10))
    click((30, -2, 10))
    made = [o for o in doc.Objects if o.Name not in before and hasattr(o, "JointType")]
    button(QtWidgets.QDialogButtonBox.Ok)
    got = sides(made[0]) if made else None
    if not check(
        "%s: two clicks and OK make the joint of the two" % where,
        not FreeCADGui.Control.activeDialog() and got == [("Box", "Face6"), ("Cylinder", "Edge3")],
        got,
    ):
        button(QtWidgets.QDialogButtonBox.Cancel)
        return
    settle(0.5)
    made = made[0]
    made.ViewObject.Proxy.editJoint(made.ViewObject)
    settle(0.8)
    restore = closer(on(doc.Box, 5, 5, 10))
    click(on(doc.Box, 2, 2, 10))  # a side it has: both are given up
    click(on(doc.Box, 10, 8, 2))
    click(on(doc.Cylinder, 0, -2, 10))
    restore()
    button(QtWidgets.QDialogButtonBox.Ok)
    got = sides(made)
    check(
        "%s: opened again, three clicks and OK change a side" % where,
        not FreeCADGui.Control.activeDialog() and got == [("Box", "Face2"), ("Cylinder", "Edge3")],
        got,
    )
    if FreeCADGui.Control.activeDialog():
        button(QtWidgets.QDialogButtonBox.Cancel)
    settle(0.3)
    doc.removeObject(made.Name)
    doc.Box.Placement = FreeCAD.Placement()
    doc.Cylinder.Placement = FreeCAD.Placement(FreeCAD.Vector(30, 0, 0), FreeCAD.Rotation())
    doc.recompute()
    settle(0.5)


def modes():
    """The renderer, and the legacy render type -- which "render cache 0" alone
    is not: the type is what switches the backend off. macOS has no legacy
    type; there the pass is left out"""
    if sys.platform == "darwin":
        note("INFO macOS has no legacy render type: that pass is left out")
        return [("the renderer", None)]
    return [("the renderer", None), ("the legacy render type", "Legacy")]


def set_mode(kind):
    if kind:
        RENDER.SetString("Type", kind)
        VIEW.SetInt("RenderCache", 0)
    else:
        RENDER.RemString("Type")
        VIEW.SetInt("RenderCache", 3)
    settle(0.5)


def backend():
    """Whether the active view draws by a backend of the renderer"""
    try:
        FreeCADGui.activeDocument().activeView().getRenderStats()
    except RuntimeError as e:
        if "No external renderer" in str(e):
            return False
    return True


def right_mode(where, kind):
    check(
        where + ": the view draws " + ("the legacy way, by no backend" if kind else "by a backend"),
        backend() == (kind is None),
        "render type %r, render cache %d"
        % (RENDER.GetString("Type", "(default)"), VIEW.GetInt("RenderCache", -1)),
    )


def run():
    FreeCADGui.getMainWindow().showMaximized()
    FreeCADGui.activateWorkbench("AssemblyWorkbench")
    import UtilsAssembly

    for where, kind in modes():
        set_mode(kind)
        doc = FreeCAD.newDocument("Picked" + (kind or "Renderer"))
        settle()
        right_mode(where, kind)
        FreeCADGui.runCommand("Assembly_CreateAssembly")
        settle(0.5)
        assembly = UtilsAssembly.activeAssembly()
        assembly.newObject("Part::Box", "Box")
        cylinder = assembly.newObject("Part::Cylinder", "Cylinder")
        cylinder.Placement.Base = FreeCAD.Vector(30, 0, 0)
        source = doc.addObject("Part::Box", "Source")
        source.Visibility = False
        link = assembly.newObject("App::Link", "Linked")
        link.LinkedObject = source
        link.Placement.Base = FreeCAD.Vector(0, 50, 0)
        link.ViewObject.Visibility = True
        doc.recompute()
        view().viewIsometric()
        FreeCADGui.SendMsgToActiveView("ViewFit")
        settle(1)
        # smaller, and to the right: panels float over the view's left
        camera = view().getCameraNode()
        camera.height = camera.height.getValue() * 2.2
        x, y, z = camera.position.getValue().getValue()
        aside = camera.height.getValue() * 0.18
        camera.position = (x - aside * 0.7071, y - aside * 0.7071, z)
        settle(0.5)
        check(
            where + ": the assembly is active",
            FreeCADGui.activeDocument().getInEdit() is not None
            and UtilsAssembly.activeAssembly() == assembly,
        )
        picks(where, "Assembly", "")
        joint(where, assembly)

        stay = [doc.Box.Placement.copy(), link.Placement.copy()]
        start = cylinder.Placement.Base
        drag((30, -2, 10), (30, -14, 10))
        moved = cylinder.Placement.Base - start
        check(where + ": a part is dragged by the mouse, from the part", moved.Length > 3, moved)
        check(
            where + ": the other parts stay",
            all(a.isSame(b, 1e-6) for a, b in zip(stay, (doc.Box.Placement, link.Placement))),
        )
        cylinder.Placement.Base = start
        doc.recompute()

        # the same assembly inside another one, opened in it
        FreeCADGui.activeDocument().resetEdit()
        settle(0.5)
        outer = doc.addObject("Assembly::AssemblyObject", "Outer")
        outer.addObject(assembly)
        doc.recompute()
        FreeCADGui.activeDocument().setEdit(outer, 0, assembly.Name + ".")
        settle(0.5)
        check(
            where + ": the inner assembly is the one in edit",
            FreeCADGui.activeDocument().getInEdit() == assembly.ViewObject,
            FreeCADGui.activeDocument().getInEdit(),
        )
        picks(where + ", inside another", "Outer", assembly.Name + ".")
        FreeCADGui.activeDocument().resetEdit()
        FreeCAD.closeDocument(doc.Name)
        settle(0.5)
    set_mode(None)
    check("nothing is reported", not reported, reported[:3])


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
