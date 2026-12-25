# SPDX-License-Identifier: LGPL-2.1-or-later
"""A click for a joint's panel goes through the symbols that lie on a part.

Register 1029. A grounded part carries a padlock and a joint its axes, of one
size on the screen whatever the zoom, and picked before all that is under them.
On a part that is small in the view they took the pointer, so a joint's panel
got nothing from a click there and said nothing. The panel is to have the
symbols let the pointer through while it is open, but it looked for joints by
one exact type, which neither the padlock nor the joints made since 2026-10-25
have.

Every pick is a mouse event sent to the view, with the renderer and with the
legacy render type (View/Render Type = Legacy, render cache 0; not on macOS,
which has none):
  - with no panel open the padlock and a joint's axes are what is lit;
  - with a joint's panel open a click there gives the part under them;
  - closed by OK, by Cancel and by an undo, the symbols are lit again, and a
    double click on a joint's axes opens the joint;
  - a document closed under the panel leaves nothing behind: the next one's
    symbols are lit, and let through, as the first one's.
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
Qt = QtCore.Qt
TOP = (5, 5, 10)  # of a part: the middle of its upper face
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


def double_click(at):
    hover(at)
    w, p = window(pixel(at))
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
    QtTest.QTest.mouseDClick(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.8)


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
    """A small grounded box, two more parts beside it, all small in the view"""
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
    click(TOP)
    FreeCADGui.runCommand("Assembly_ToggleGrounded")
    FreeCADGui.Selection.clearSelection()
    settle(0.5)
    return doc


def top(part):
    return tuple(part.Placement.multVec(FreeCAD.Vector(*TOP)))


def symbols(where, doc):
    """With no panel open: the padlock, and the joint's axes where there is one"""
    joints = [o for o in doc.Objects if hasattr(o, "JointType")]
    lit = hover(TOP)
    check(where + ": the padlock is lit", lit.startswith("GroundedJoint"), lit)
    for joint in joints:
        lit = hover(place(joint))
        check(where + ": the joint's axes are lit", lit.startswith(joint.Name), lit)


def place(joint):
    """Where the joint's axes are: on its second side's part"""
    import JointObject

    part = JointObject.sideRef(joint, 2)[0]
    return tuple(part.Placement.multVec(joint.Placement2.Base))


def grounded(where, doc):
    symbols(where + ", before", doc)
    if not check(where + ": a joint's panel opens", panel()):
        return
    click(TOP)
    check(
        where + ": a click on the padlock gives the part under it",
        held() == [("Box", "Face6")],
        held(),
    )
    cancel()
    symbols(where + ", after Cancel", doc)

    # of the two others, so that its axes lie apart from the padlock
    panel()
    click(top(doc.Arm))
    click(top(doc.Third))
    button(QtWidgets.QDialogButtonBox.Ok)
    joints = [o for o in doc.Objects if hasattr(o, "JointType")]
    if not check(
        where + ": OK makes the joint of the two",
        len(joints) == 1 and not FreeCADGui.Control.activeDialog(),
        [o.Name for o in joints],
    ):
        cancel()
        return
    joint = joints[0]
    joint.Visibility = True
    settle(0.5)
    symbols(where + ", after OK", doc)
    return joint


def jointed(where, doc, joint):
    import JointObject

    panel("Revolute")
    click(place(joint))
    got = held()
    check(
        where + ": a click on a joint's axes gives the part under them",
        got is not None and len(got) == 1 and got[0][0] in ("Arm", "Third"),
        got,
    )
    # With one side nothing is solved yet: the parts are where they were
    FreeCADGui.runCommand("Std_Undo")
    settle(0.8)
    check(where + ": an undo closes the panel", not FreeCADGui.Control.activeDialog())
    cancel()
    symbols(where + ", after the undo", doc)

    double_click(place(joint))
    task = JointObject.activeTask
    check(
        where + ": a double click on the joint's axes opens it",
        task is not None and task.joint == joint,
        task and task.joint.Name,
    )
    cancel()
    symbols(where + ", opened and cancelled", doc)

    panel("Revolute")
    click(place(joint))
    click(TOP)
    got = held()
    check(
        where + ": one click on the axes and one on the padlock are the two sides",
        got is not None and len(got) == 2 and "Box" in (got[0][0], got[1][0]),
        got,
    )
    cancel()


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
    for where, kind in modes():
        set_mode(kind)
        doc = scene("Through" + (kind or "Renderer"))
        right_mode(where, kind)
        joint = grounded(where, doc)
        if joint:
            jointed(where, doc, joint)
        panel()
        FreeCAD.closeDocument(doc.Name)
        settle(0.5)
        check(where + ": the document's closing closes its panel", held() is None, held())
        doc = scene("Next" + (kind or "Renderer"))
        symbols(where + ", the next document", doc)
        panel()
        click(TOP)
        check(where + ", the next document: let through", held() == [("Box", "Face6")], held())
        cancel()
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
